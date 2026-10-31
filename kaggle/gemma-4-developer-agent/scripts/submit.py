"""提出の前の確認・提出・採点の結果の取り込みを行うスクリプト。

実行（リポジトリの最上位で）:
    uv run python kaggle/gemma-4-developer-agent/scripts/submit.py init
    uv run python kaggle/gemma-4-developer-agent/scripts/submit.py check
    uv run python kaggle/gemma-4-developer-agent/scripts/submit.py submit --yes -m 説明
    uv run python kaggle/gemma-4-developer-agent/scripts/submit.py status [提出の番号]

init は空の提出の記録を作る。check は公開ノートの版5の設定から zip を作り、
提出できるかを表示する（提出はしない）。submit は check の後に提出し、--yes が
無ければ送るコマンドを表示して終了する。status は採点の結果を記録に取り込む。
サブコマンドを省くと check を行う。

記録の既定の置き場は data/submissions.md、zip の控えは data/submitted_zips/ で、
data/ はリポジトリの管理の対象から外している。処理はパッケージの部品にあり、
このスクリプトは引数を受けて部品をつなぎ、例外を終了コード 1 に変えるだけにしている。
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from gemma_4_developer_agent.archive import ZipReport, build_zip
from gemma_4_developer_agent.bundle import V5_FILES_SHA256, read_bundle
from gemma_4_developer_agent.config import DATA_DIR, DIST_DIR, V5_DIR
from gemma_4_developer_agent.submission.kaggle_cli import (
    KaggleRunner,
    SubprocessKaggle,
)
from gemma_4_developer_agent.submission.log_table import new_log
from gemma_4_developer_agent.submission.pipeline import (
    CheckResult,
    ConfirmationRequired,
    SubmissionError,
    check,
    collect_scores,
    ensure_submittable,
    read_log,
    submit,
    utc_today,
)


def main(
    argv: list[str] | None = None,
    *,
    kaggle: KaggleRunner | None = None,
    now: datetime | None = None,
) -> int:
    """引数を読んでサブコマンドを実行し、終了コードを返す。

    kaggle と now はテストで差し替えるための引数で、省くと本物の kaggle の CLI と
    今の時刻を使う。提出した日は、now の UTC での日付にする。
    """
    args = _parser().parse_args(argv)
    runner = kaggle if kaggle is not None else SubprocessKaggle()
    try:
        if args.command == "init":
            _init(args.log)
        elif args.command == "submit":
            _submit(args, runner, utc_today(now or datetime.now(UTC)))
        elif args.command == "status":
            _status(args, runner)
        else:
            _check(args, runner)
    except ConfirmationRequired as error:
        print(f"{error}\n--yes を付けると送る", file=sys.stderr)
        return 1
    except (SubmissionError, ValueError, FileNotFoundError, FileExistsError) as error:
        # 提出できない理由・表示を読めない・記録の書式が違う・CLI や記録が無い、を
        # 例外の追跡の表示ではなく1つの文で示す。
        print(error, file=sys.stderr)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="提出の前の確認・提出・採点の結果の取り込み"
    )
    parser.add_argument(
        "--log",
        type=Path,
        default=DATA_DIR / "submissions.md",
        help="提出の記録の表（既定は data/submissions.md）",
    )
    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=DATA_DIR / "submitted_zips",
        help="送った zip の控えの置き場（既定は data/submitted_zips/）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DIST_DIR / "submission.zip",
        help="作る zip のパス（既定は dist/submission.zip）",
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("init", help="空の提出の記録を作る")
    commands.add_parser("check", help="提出できるかを確認する（提出はしない）")
    submit_parser = commands.add_parser("submit", help="確認の後に提出する")
    submit_parser.add_argument(
        "-m", "--message", required=True, help="提出の説明（記録の変更点の列にも書く）"
    )
    submit_parser.add_argument(
        "--yes", action="store_true", help="提出のコマンドを実際に送る"
    )
    status_parser = commands.add_parser("status", help="採点の結果を記録に書く")
    status_parser.add_argument("ref", nargs="?", help="問い合わせる提出の番号")
    return parser


def _init(log_path: Path) -> None:
    if log_path.exists():
        raise FileExistsError(f"提出の記録がすでにある（上書きしない）: {log_path}")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(new_log(), encoding="utf-8")
    print("空の提出の記録を作った:", log_path)


def _check(args: argparse.Namespace, runner: KaggleRunner) -> None:
    log_text = read_log(args.log)
    report = _build(args.out)
    result = check(report, kaggle=runner, log_text=log_text)
    _show_check(result)
    ensure_submittable(result)
    print("提出できる")


def _submit(args: argparse.Namespace, runner: KaggleRunner, today: date) -> None:
    report = _build(args.out)
    outcome = submit(
        report,
        args.message,
        confirmed=args.yes,
        kaggle=runner,
        log_path=args.log,
        archive_dir=args.archive_dir,
        today=today,
    )
    _show_check(outcome.check)
    print(outcome.output)
    print(f"記録に1行を追加した（提出の番号 {outcome.ref}）。控え: {outcome.archived}")


def _status(args: argparse.Namespace, runner: KaggleRunner) -> None:
    log_text = read_log(args.log)
    update = collect_scores(log_text, kaggle=runner, ref=args.ref)
    if not update.statuses:
        print("採点の結果を待っている提出は無い")
    for ref, status in update.statuses:
        print(f"提出の番号 {ref}: {status.status} {status.public}".rstrip())
    if update.text != log_text:
        args.log.write_text(update.text, encoding="utf-8")


def _build(out: Path) -> ZipReport:
    report = build_zip(read_bundle(V5_DIR), out)
    same = "公開ノートの版5と同じ中身"
    changed = "公開ノートの版5から変えた中身"
    print("zip:", report.path, "/", ", ".join(report.names))
    print("files_sha256:", report.files_sha256)
    print(same if report.files_sha256 == V5_FILES_SHA256 else changed)
    return report


def _show_check(result: CheckResult) -> None:
    print("同じ中身の過去の提出:", result.same_content, "件")
    print("今日の残り:", result.remaining, "回（UTC の0時に切り替わる）")
    for line in result.pending:
        print("採点を待っている提出:", line)


if __name__ == "__main__":
    sys.exit(main())
