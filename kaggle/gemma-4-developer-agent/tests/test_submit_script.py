"""`scripts/submit.py` のテスト。引数の読み取り・部品のつなぎ方・終了コードを確認する。

スクリプトは runpy で読み込み、main に引数の列を渡して呼ぶ。kaggle の CLI の代わりに
conftest.py の偽の実装を渡し、記録・zip の控え・作る zip の置き場は、すべて一時
フォルダを指定する（リポジトリの data/ と dist/ には書かない）。
"""

from __future__ import annotations

import runpy
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from gemma_4_developer_agent.submission.kaggle_cli import CliResult, SubprocessKaggle
from gemma_4_developer_agent.submission.log_table import new_log, rows

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "submit.py"

COMPETITION = "gemma-4-developer-agent"
LIMITS = ("competitions", "submission-limits", COMPETITION)
LISTING = ("competitions", "submissions", COMPETITION, "-v")
SUBMIT = ("competitions", "submit", COMPETITION)

# kaggle の CLI の表示の例。提出の番号と点は架空の値である。
REMAINING_1 = CliResult(0, "Remaining today: 1\n")
REMAINING_0 = CliResult(0, "Remaining today: 0\n")
NOTHING_PENDING = CliResult(0, "fileName,date,status\n")
ACCEPTED = CliResult(0, "Submission ref: 51234567\n")
COMPLETE = CliResult(
    0, "Submission Ref: 51234567\nStatus: COMPLETE\nPublic Score: 0.5\n"
)

SUBMITTED_V5_SHA256 = "c9829b6ac7093a028a7001fe180a41c6d0dd24beb04b7edfeb75575c55003364"
"""版5の4ファイルをそのまま zip にして提出したときの files_sha256（test_bundle.py と同じ値）。"""

MakeKaggle = Callable[[dict[tuple[str, ...], CliResult]], Any]


@pytest.fixture
def main() -> Callable[..., int]:
    """スクリプトの main。"""
    return runpy.run_path(str(SCRIPT))["main"]


def paths(tmp_path: Path) -> list[str]:
    """記録・zip の控え・作る zip の置き場を、一時フォルダに向ける引数。"""
    return [
        "--log",
        str(tmp_path / "submissions.md"),
        "--archive-dir",
        str(tmp_path / "zips"),
        "--out",
        str(tmp_path / "dist" / "submission.zip"),
    ]


def test_initは空の記録を作り_既にある記録は上書きしない(
    main: Callable[..., int], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """記録を作り直して、提出の記録を消すのを防ぐ。"""
    log_path = tmp_path / "data" / "submissions.md"

    assert main(["--log", str(log_path), "init"]) == 0
    assert log_path.read_text(encoding="utf-8") == new_log()

    log_path.write_text(
        new_log() + "| 1 | a | b | c |  |  | 5 |  |\n", encoding="utf-8"
    )
    before = log_path.read_text(encoding="utf-8")
    assert main(["--log", str(log_path), "init"]) == 1
    assert log_path.read_text(encoding="utf-8") == before
    assert "上書きしない" in capsys.readouterr().err


def test_checkは提出できるかを表示し_提出のコマンドは送らない(
    main: Callable[..., int],
    make_kaggle: MakeKaggle,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """確認だけのつもりで提出してしまうのを防ぐ。"""
    (tmp_path / "submissions.md").write_text(new_log(), encoding="utf-8")
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: NOTHING_PENDING})

    code = main([*paths(tmp_path), "check"], kaggle=kaggle)

    printed = capsys.readouterr().out
    assert code == 0
    assert kaggle.calls == [LIMITS, LISTING]
    assert SUBMITTED_V5_SHA256 in printed
    assert "公開ノートの版5と同じ中身" in printed
    assert "提出できる" in printed
    assert (tmp_path / "dist" / "submission.zip").is_file()


def test_サブコマンドを省くとcheckを実行する(
    main: Callable[..., int], make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """引数を付け忘れたときに、提出ではなく確認だけをする。"""
    (tmp_path / "submissions.md").write_text(new_log(), encoding="utf-8")
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: NOTHING_PENDING})

    assert main(paths(tmp_path), kaggle=kaggle) == 0
    assert kaggle.calls == [LIMITS, LISTING]


def test_checkは提出できないときに理由を表示して終了コード1を返す(
    main: Callable[..., int],
    make_kaggle: MakeKaggle,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """提出できない状態を、成功の終了コードで返さない。"""
    (tmp_path / "submissions.md").write_text(new_log(), encoding="utf-8")
    kaggle = make_kaggle({LIMITS: REMAINING_0, LISTING: NOTHING_PENDING})

    assert main([*paths(tmp_path), "check"], kaggle=kaggle) == 1
    assert "残り" in capsys.readouterr().err


def test_submitはyesが無ければ送らず_終了コード1を返す(
    main: Callable[..., int],
    make_kaggle: MakeKaggle,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """確認の指定を付け忘れたときに、提出の回数を使わない。"""
    (tmp_path / "submissions.md").write_text(new_log(), encoding="utf-8")
    kaggle = make_kaggle({LIMITS: REMAINING_1, LISTING: NOTHING_PENDING})

    assert main([*paths(tmp_path), "submit", "-m", "変更点"], kaggle=kaggle) == 1
    assert kaggle.calls == [LIMITS, LISTING]
    assert "--yes" in capsys.readouterr().err


def test_submitはyesがあれば提出して_記録と控えを残す(
    main: Callable[..., int], make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """部品のつなぎ方（記録と控えの置き場、提出した日）を確認する。

    提出した日は UTC の日付にする。日本時間の朝（UTC では前の日）の時刻を渡し、手元の
    日付を書く誤りを見つける。
    """
    (tmp_path / "submissions.md").write_text(new_log(), encoding="utf-8")
    kaggle = make_kaggle(
        {LIMITS: REMAINING_1, LISTING: NOTHING_PENDING, SUBMIT: ACCEPTED}
    )
    argv = [*paths(tmp_path), "submit", "-m", "変更点", "--yes"]
    now = datetime(2026, 10, 2, 8, 30, tzinfo=timezone(timedelta(hours=9)))

    assert main(argv, kaggle=kaggle, now=now) == 0
    [row] = rows((tmp_path / "submissions.md").read_text(encoding="utf-8"))
    assert (row.date, row.ref) == ("2026-10-01", "51234567")
    assert (tmp_path / "zips" / "2026-10-01_51234567_c9829b6a.zip").is_file()


def test_statusは採点の結果を記録に書く(
    main: Callable[..., int], make_kaggle: MakeKaggle, tmp_path: Path
) -> None:
    """取り込んだ点が、記録のファイルに保存されることを確認する。"""
    log_path = tmp_path / "submissions.md"
    log_path.write_text(
        new_log() + "| 1 | 2026-10-01 | c9829b6a | 変更点 |  |  | 51234567 |  |\n",
        encoding="utf-8",
    )
    kaggle = make_kaggle({("competitions", "submission", "51234567"): COMPLETE})

    assert main([*paths(tmp_path), "status"], kaggle=kaggle) == 0
    assert rows(log_path.read_text(encoding="utf-8"))[0].score == "0.5"


def test_kaggleのCLIが無ければ_インストールの方法を表示して終了コード1を返す(
    main: Callable[..., int], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CLI の無い環境で、例外の追跡の表示ではなく、インストールの方法を表示して終える。"""
    (tmp_path / "submissions.md").write_text(new_log(), encoding="utf-8")
    kaggle = SubprocessKaggle(which=lambda name: None)

    assert main([*paths(tmp_path), "check"], kaggle=kaggle) == 1
    assert "uv tool install kaggle==2.2.5" in capsys.readouterr().err


def test_記録のファイルが無ければ_終了コード1を返す(
    main: Callable[..., int],
    make_kaggle: MakeKaggle,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """記録の置き場の書き誤りを、空の記録として扱わない。"""
    kaggle = make_kaggle({})

    # 前提：記録のファイルは無い。
    assert not (tmp_path / "submissions.md").exists()
    assert main([*paths(tmp_path), "check"], kaggle=kaggle) == 1
    assert "init" in capsys.readouterr().err
    assert kaggle.calls == []
