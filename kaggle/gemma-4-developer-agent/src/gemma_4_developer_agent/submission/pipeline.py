"""提出の前の確認・提出・採点の結果の取り込み。

kaggle の CLI を呼ぶ部品（KaggleRunner）は引数で受ける。テストでは決まった表示を返す
偽の実装を渡し、CLI にもネットワークにも接続しない。提出の記録の表と zip の控えの
置き場も引数で受け、どこに書くかを呼ぶ側が決める。

提出できない理由があるときは、例外（SubmissionError の子）を送出する。
終了コードへの変換は、呼ぶ側（scripts/submit.py）の1か所で行う。
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Final

from gemma_4_developer_agent.archive import ZipReport
from gemma_4_developer_agent.config import COMPETITION
from gemma_4_developer_agent.submission.kaggle_cli import (
    KaggleRunner,
    SubmissionStatus,
    read_pending,
    read_ref,
    read_remaining,
    read_submission,
)
from gemma_4_developer_agent.submission.log_table import append_row, fill_row, rows

ERROR_MEMO_PREFIX: Final = "採点エラー"
"""採点エラーの提出のメモの接頭辞。理由があれば「採点エラー: <理由>」と続ける。

この文字列で始まるメモの提出は、採点の結果を待っている提出として扱わない。理由が
空のときは「採点エラー」だけを書く。記録の表は列の値の前後の空白を落として読むので、
区切りの「: 」まで含めた文字列を目印にすると、理由が空のメモで目印が消えるためである。
"""


class SubmissionError(Exception):
    """提出の手続きを中断する理由がある。"""


class SubmissionBlocked(SubmissionError):
    """今日の残りの提出の回数が無い、または採点を待っている提出がある。"""


class ConfirmationRequired(SubmissionError):
    """確認の指定が無いので、提出のコマンドを送らない。"""


class SubmissionNotAccepted(SubmissionError):
    """提出のコマンドを送ったが、表示に提出の番号が出ない。"""


@dataclass(frozen=True)
class CheckResult:
    """提出の前の確認の結果。

    Attributes:
        remaining: 今日の残りの提出の回数。
        pending: 提出の一覧のうち、採点を待っている提出の行。
        same_content: 記録の中で、同じ中身（files_sha256 の先頭8桁が同じ）の
            設定を提出した行の数。
    """

    remaining: int
    pending: tuple[str, ...]
    same_content: int

    @property
    def reasons(self) -> tuple[str, ...]:
        """提出しない理由。提出できるときは空。"""
        found = []
        if self.remaining < 1:
            found.append("今日の残りの提出の回数が0回")
        if self.pending:
            found.append("採点を待っている提出がある")
        return tuple(found)


@dataclass(frozen=True)
class SubmitResult:
    """受け付けられた提出。

    Attributes:
        ref: 表示に出た提出の番号。
        archived: 送った zip の控えのパス。
        output: 提出のコマンドの表示。
        check: 提出の前の確認の結果。
    """

    ref: str
    archived: Path
    output: str
    check: CheckResult


@dataclass(frozen=True)
class ScoreUpdate:
    """採点の結果を取り込んだ記録。

    Attributes:
        text: 結果を書いた記録の表。書く結果が無ければ元の記録と同じ。
        statuses: 問い合わせた提出の番号と、その採点の状態（問い合わせた順）。
    """

    text: str
    statuses: tuple[tuple[str, SubmissionStatus], ...]


def utc_today(now: datetime) -> date:
    """now の時刻の、UTC での日付を返す。提出した日として記録に書く。

    提出の回数の上限は UTC の0時に切り替わるので、提出した日も UTC で決める。日本時間の
    0時〜9時は、手元の日付と UTC の日付が1日ずれる。

    Args:
        now: タイムゾーンの付いた時刻。スクリプトは datetime.now(UTC) を渡す。テストで
            時刻を決めるために、引数にしている。

    Raises:
        ValueError: now にタイムゾーンが付いていない。どこの時刻かが分からないので、
            手元の時刻とみなして変換せずに例外にする。
    """
    if now.utcoffset() is None:
        raise ValueError(f"タイムゾーンの付いていない時刻は UTC に変換できない: {now}")
    return now.astimezone(UTC).date()


def read_log(path: Path) -> str:
    """提出の記録の表をファイルから読む。

    Raises:
        FileNotFoundError: ファイルが無い。空の記録として扱うと、置き場の書き誤りに
            気づけず、同じ中身の過去の提出も数え誤るので、例外にする。
    """
    if not path.is_file():
        message = f"提出の記録が無い: {path}（空の記録は init で作る）"
        raise FileNotFoundError(message)
    return path.read_text(encoding="utf-8")


def check(report: ZipReport, *, kaggle: KaggleRunner, log_text: str) -> CheckResult:
    """提出の前に、今日の残りの回数と、採点を待っている提出の有無を確認する。

    提出はしない。提出しない理由は CheckResult.reasons に入る（例外にはしない）。
    確認だけをしたいときにも、残りの回数などを表示できるようにするためである。

    Args:
        report: 提出する zip の要約（archive.build_zip の返り値）。
        kaggle: kaggle の CLI を呼ぶ部品。
        log_text: 提出の記録の表。同じ中身の過去の提出の数を数える。
    """
    sha8 = report.files_sha256[:8]
    same = sum(1 for row in rows(log_text) if row.sha8 == sha8)
    limits = kaggle("competitions", "submission-limits", COMPETITION)
    listing = kaggle("competitions", "submissions", COMPETITION, "-v")
    return CheckResult(
        remaining=read_remaining(limits.output),
        pending=read_pending(listing.output),
        same_content=same,
    )


def ensure_submittable(result: CheckResult) -> None:
    """提出しない理由があれば SubmissionBlocked を送出する。"""
    if result.reasons:
        raise SubmissionBlocked("今は提出できない: " + "、".join(result.reasons))


def submit(
    report: ZipReport,
    message: str,
    *,
    confirmed: bool,
    kaggle: KaggleRunner,
    log_path: Path,
    archive_dir: Path,
    today: date,
) -> SubmitResult:
    """確認を通った zip を提出し、受け付けられたら控えと記録の行を残す。

    Args:
        report: 提出する zip の要約。
        message: 提出の説明の文。記録の変更点の列にも書く。
        confirmed: True のときだけ提出のコマンドを送る。提出の回数には1日ごとの
            上限があるので、確認せずに回数を使わないようにしている。
        kaggle: kaggle の CLI を呼ぶ部品。
        log_path: 提出の記録の表のファイル。
        archive_dir: 送った zip の控えを置くフォルダ。
        today: 提出した日（UTC）。テストで日付を決めるために引数にしている。

    Returns:
        受け付けられた提出。控えの名前は「提出した日_提出の番号_ハッシュの先頭8桁.zip」。

    Raises:
        SubmissionBlocked: 今日の残りが0回か、採点を待っている提出がある。
        ConfirmationRequired: confirmed が False。送るはずのコマンドを例外の文に添える。
        SubmissionNotAccepted: 表示に提出の番号が出ない。終了コードが 0 でも、
            受け付けられていないものとして扱い、記録にも控えにも何も書かない。
    """
    log_text = read_log(log_path)
    result = check(report, kaggle=kaggle, log_text=log_text)
    ensure_submittable(result)

    command = (
        "competitions",
        "submit",
        COMPETITION,
        "-f",
        str(report.path),
        "-m",
        message,
    )
    if not confirmed:
        sent = " ".join(command)
        raise ConfirmationRequired(f"確認の指定が無いので送らない: kaggle {sent}")

    output = kaggle(*command)
    ref = read_ref(output.output)
    if ref is None:
        raise SubmissionNotAccepted(
            "表示に提出の番号が無いので、受け付けられていないものとして扱う"
            f"（終了コード {output.returncode}）。表示:\n{output.output}"
        )

    day = today.isoformat()
    sha8 = report.files_sha256[:8]
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived = archive_dir / f"{day}_{ref}_{sha8}.zip"
    shutil.copy2(report.path, archived)
    log_path.write_text(
        append_row(log_text, date=day, sha8=sha8, change=message, ref=ref),
        encoding="utf-8",
    )
    return SubmitResult(ref=ref, archived=archived, output=output.output, check=result)


def collect_scores(
    log_text: str, *, kaggle: KaggleRunner, ref: str | None = None
) -> ScoreUpdate:
    """採点の結果を問い合わせ、記録の表に書く。

    ref を渡さなければ、公開スコアが空で、採点エラーのメモも無い提出を、記録の順に
    問い合わせる。採点が終わっていれば公開スコアを、採点エラーならその理由をメモに
    書く。採点を待っている提出の行は変えない。正解数の列は書かない。

    Args:
        log_text: 提出の記録の表。
        kaggle: kaggle の CLI を呼ぶ部品。
        ref: 問い合わせる提出の番号。点を書いた提出も、指定すれば問い合わせ直せる。

    Returns:
        結果を書いた記録と、問い合わせた提出の状態。ファイルには書かない。

    Raises:
        UnreadableOutput: 採点の状態を表示から読めない。
    """
    waiting = [
        row.ref
        for row in rows(log_text)
        if row.ref and not row.score and not row.memo.startswith(ERROR_MEMO_PREFIX)
    ]
    targets = [ref] if ref is not None else waiting

    text = log_text
    statuses = []
    for target in targets:
        status = read_submission(kaggle("competitions", "submission", target).output)
        if status.status == "COMPLETE" and status.public:
            text = fill_row(text, target, score=status.public)
        elif status.status == "ERROR":
            memo = ERROR_MEMO_PREFIX
            if status.error:
                memo = f"{ERROR_MEMO_PREFIX}: {status.error}"
            text = fill_row(text, target, memo=memo)
        statuses.append((target, status))
    return ScoreUpdate(text=text, statuses=tuple(statuses))
