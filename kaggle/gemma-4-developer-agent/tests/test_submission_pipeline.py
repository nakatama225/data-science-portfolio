"""`submission.pipeline` のテスト。提出の前の確認と提出を確認する。

守るものは2つある。

1. 今日の残りが0回のとき、採点を待っている提出があるとき、確認の指定が無いときは、
   提出のコマンドを送らないこと
2. 提出が受け付けられた（表示に提出の番号が出た）ときだけ、zip の控えと記録の行を残し、
   受け付けられなかったときは何も書かないこと

採点の結果の取り込みのテストは test_score_collection.py にある。kaggle の CLI の代わりに、
conftest.py の偽の実装を使う。偽の実装は、用意していない呼び出しを受けたら例外を
送出するので、送るはずのない提出のコマンドが送られるとテストが失敗する。書き込みは
一時フォルダの中だけで行う。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from gemma_4_developer_agent.archive import ZipReport, build_zip
from gemma_4_developer_agent.bundle import read_bundle
from gemma_4_developer_agent.config import V5_DIR
from gemma_4_developer_agent.submission.kaggle_cli import (
    CliResult,
    UnreadableOutput,
    read_remaining,
)
from gemma_4_developer_agent.submission.log_table import append_row, new_log, rows
from gemma_4_developer_agent.submission.pipeline import (
    ConfirmationRequired,
    SubmissionBlocked,
    SubmissionNotAccepted,
    SubmitResult,
    check,
    ensure_submittable,
    read_log,
    submit,
    utc_today,
)

COMPETITION = "gemma-4-developer-agent"
LIMITS = ("competitions", "submission-limits", COMPETITION)
LISTING = ("competitions", "submissions", COMPETITION, "-v")
SUBMIT = ("competitions", "submit", COMPETITION)

# kaggle の CLI の表示の例。提出の番号と点は架空の値である。
REMAINING_1 = CliResult(0, "Submissions today: 0\nRemaining today: 1\n")
REMAINING_0 = CliResult(0, "Remaining today: 0 (limited by lifetime cap)\n")
NOTHING_PENDING = CliResult(
    0, "fileName,date,status\nsubmission.zip,2026-09-30,SubmissionStatus.COMPLETE\n"
)
ONE_PENDING = CliResult(
    0, "fileName,date,status\nsubmission.zip,2026-09-30,SubmissionStatus.PENDING\n"
)
# 一覧の代わりにエラーが出た表示。終了コードは 0 である。
UNREADABLE_LISTING = CliResult(0, "403 Forbidden: rate limited\n")
ACCEPTED = CliResult(0, "100%|####|\nSubmission ref: 51234567\n")
# 終了コードは 0 だが、提出の番号が出ていない。
NOT_ACCEPTED = CliResult(0, "Upload failed\n")

V5_SHA8 = "c9829b6a"
"""公開ノートの版5の設定の files_sha256 の先頭8桁（test_bundle.py の値と同じ）。"""

TODAY = date(2026, 10, 1)

MakeKaggle = Callable[[dict[tuple[str, ...], CliResult]], Any]


@pytest.fixture
def report(tmp_path: Path) -> ZipReport:
    """版5の設定から一時フォルダに作った zip。"""
    return build_zip(read_bundle(V5_DIR), tmp_path / "dist" / "submission.zip")


def log_with(*refs: str, sha8: str = V5_SHA8) -> str:
    """提出の番号ごとに1行を追加した記録。"""
    text = new_log()
    for ref in refs:
        text = append_row(text, date="2026-09-30", sha8=sha8, change="変更点", ref=ref)
    return text


def submit_into(
    tmp_path: Path,
    report: ZipReport,
    kaggle: Any,
    *,
    confirmed: bool = True,
    message: str = "変更点",
) -> SubmitResult:
    """一時フォルダに空の記録を置き、記録と控えをそこに書く submit を呼ぶ。"""
    log_path = tmp_path / "submissions.md"
    log_path.write_text(new_log(), encoding="utf-8")
    return submit(
        report,
        message,
        confirmed=confirmed,
        kaggle=kaggle,
        log_path=log_path,
        archive_dir=tmp_path / "zips",
        today=TODAY,
    )


def test_偽のkaggleは用意していない呼び出しで例外を送出する(
    make_kaggle: MakeKaggle,
) -> None:
    """下の「送らない」テストが、偽の実装の作りで黙って通らないことの前提。"""
    kaggle = make_kaggle({LIMITS: REMAINING_1})

    assert kaggle(*LIMITS) == REMAINING_1
    with pytest.raises(AssertionError, match="用意していない呼び出し"):
        kaggle(*SUBMIT, "-f", "x.zip", "-m", "m")


def test_残りが1回あり採点待ちが無ければ提出できると判断する(
    report: ZipReport, make_kaggle: MakeKaggle
) -> None:
    """提出できる日に、提出の前の確認が提出を妨げないようにする（対照）。"""
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: NOTHING_PENDING})

    result = check(report, kaggle=kaggle, log_text=new_log())

    assert kaggle.calls == [LIMITS, LISTING]
    assert result.remaining == 1
    assert result.pending == ()
    assert result.reasons == ()
    ensure_submittable(result)


def test_今日の残りが0回なら提出のコマンドを送らない(
    report: ZipReport, make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """残りの無い日に提出を試みて、エラーの表示を提出の失敗と取り違えないようにする。"""
    kaggle = make_kaggle({LIMITS: REMAINING_0, LISTING: NOTHING_PENDING})

    with pytest.raises(SubmissionBlocked, match="残り"):
        submit_into(tmp_path, report, kaggle)
    assert kaggle.calls == [LIMITS, LISTING]


def test_採点を待っている提出があれば提出のコマンドを送らない(
    report: ZipReport, make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """採点を待っている間は、次の提出をしない。"""
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: ONE_PENDING})

    with pytest.raises(SubmissionBlocked, match="採点を待っている"):
        submit_into(tmp_path, report, kaggle)
    assert kaggle.calls == [LIMITS, LISTING]


def test_提出の一覧が読めなければ_例外を送出して提出のコマンドを送らない(
    report: ZipReport, make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """一覧の代わりにエラーが出たときに、採点を待っている提出は無いと読んで提出するのを防ぐ。"""
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: UNREADABLE_LISTING})

    with pytest.raises(UnreadableOutput, match="403 Forbidden"):
        submit_into(tmp_path, report, kaggle)
    # 前提：残りの回数は読めている（残りが無いために止まったのではない）。
    assert read_remaining(REMAINING_1.output) == 1
    assert kaggle.calls == [LIMITS, LISTING]
    assert (tmp_path / "submissions.md").read_text(encoding="utf-8") == new_log()


def test_提出した日はUTCの日付で決める() -> None:
    """日本時間の朝（UTC では前の日）に提出したときに、記録の日付が1日ずれるのを防ぐ。

    提出の回数の上限は UTC の0時に切り替わるので、記録の日付も UTC にそろえる。
    """
    jst = timezone(timedelta(hours=9))

    assert utc_today(datetime(2026, 10, 2, 8, 30, tzinfo=jst)) == date(2026, 10, 1)
    # 対照：日本時間の9時を過ぎれば、UTC でも同じ日である。
    assert utc_today(datetime(2026, 10, 2, 9, 30, tzinfo=jst)) == date(2026, 10, 2)
    # タイムゾーンの無い時刻は、どこの時刻か分からないので例外にする。
    with pytest.raises(ValueError, match="タイムゾーン"):
        utc_today(datetime(2026, 10, 2, 8, 30))


def test_同じ中身の過去の提出の数を記録から数える(
    report: ZipReport, make_kaggle: MakeKaggle
) -> None:
    """同じ設定を何度目に出すのかを、提出の前に分かるようにする。"""
    text = log_with("51230001", "51230002")
    text = append_row(text, date="2026-09-30", sha8="0123abcd", change="別", ref="5")
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: NOTHING_PENDING})

    # 前提：zip は版5の設定から作っている。
    assert report.files_sha256.startswith(V5_SHA8)
    assert check(report, kaggle=kaggle, log_text=text).same_content == 2


def test_確認の指定が無ければ提出のコマンドを送らず_何も書かない(
    report: ZipReport, make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """確認せずに提出の回数を使うのを防ぐ。送るコマンドは例外の文に添える。"""
    # 提出のコマンドの表示は用意していない。送ると偽の実装が例外を送出する。
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: NOTHING_PENDING})

    with pytest.raises(ConfirmationRequired, match="competitions submit"):
        submit_into(tmp_path, report, kaggle, confirmed=False)
    assert kaggle.calls == [LIMITS, LISTING]
    assert (tmp_path / "submissions.md").read_text(encoding="utf-8") == new_log()
    assert not (tmp_path / "zips").exists()


def test_提出が受け付けられたら_送ったzipの控えと記録の行を残す(
    report: ZipReport, make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """どの設定をいつ提出したかを、後から照らし合わせられるようにする。"""
    kaggle = make_kaggle(
        {LIMITS: REMAINING_1, LISTING: NOTHING_PENDING, SUBMIT: ACCEPTED}
    )

    result = submit_into(tmp_path, report, kaggle, message="変更点 A")

    assert kaggle.calls[-1] == (*SUBMIT, "-f", str(report.path), "-m", "変更点 A")
    assert result.ref == "51234567"
    assert result.archived == tmp_path / "zips" / "2026-10-01_51234567_c9829b6a.zip"
    # 送った zip、控えの zip、作った zip のバイト列が同じ。
    assert kaggle.uploaded == [report.path.read_bytes()]
    assert result.archived.read_bytes() == report.path.read_bytes()
    [row] = rows((tmp_path / "submissions.md").read_text(encoding="utf-8"))
    assert (row.date, row.sha8, row.change, row.ref) == (
        "2026-10-01",
        V5_SHA8,
        "変更点 A",
        "51234567",
    )


def test_提出の番号が出なければ_記録も控えも書かない(
    report: ZipReport, make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """終了コードが 0 でも、提出の番号が出ていなければ受け付けられていない。"""
    kaggle = make_kaggle(
        {LIMITS: REMAINING_1, LISTING: NOTHING_PENDING, SUBMIT: NOT_ACCEPTED}
    )

    with pytest.raises(SubmissionNotAccepted, match="Upload failed"):
        submit_into(tmp_path, report, kaggle)

    # 前提：提出のコマンドは送られ、終了コードは 0 だった。
    assert kaggle.calls[-1][:3] == SUBMIT
    assert NOT_ACCEPTED.returncode == 0
    assert (tmp_path / "submissions.md").read_text(encoding="utf-8") == new_log()
    assert not (tmp_path / "zips").exists()


def test_記録のファイルが無ければ_作り方を添えて例外を送出する(tmp_path: Path) -> None:
    """パスの書き誤りで、空の記録として扱って同じ中身の提出を数え誤るのを防ぐ。"""
    missing = tmp_path / "missing.md"

    with pytest.raises(FileNotFoundError, match="init"):
        read_log(missing)
    # 対照：ファイルがあれば読める。
    missing.write_text(new_log(), encoding="utf-8")
    assert read_log(missing) == new_log()
