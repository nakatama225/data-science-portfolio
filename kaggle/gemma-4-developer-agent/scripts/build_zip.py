"""公開ノートの版5の設定から、提出用の zip を作って検査するスクリプト。

実行（リポジトリの最上位で）:
    uv run python kaggle/gemma-4-developer-agent/scripts/build_zip.py
    uv run python kaggle/gemma-4-developer-agent/scripts/build_zip.py --out <zip のパス>

既定の出力先は dist/submission.zip で、dist/ はリポジトリの管理の対象から外している。
zip の中の名前・大きさ・files_sha256 と、中身が版5のままかどうかを表示する。
処理はパッケージの部品にあり、このスクリプトは引数を受けて部品をつなぐだけにしている。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from gemma_4_developer_agent.archive import build_zip
from gemma_4_developer_agent.bundle import V5_FILES_SHA256, read_bundle
from gemma_4_developer_agent.config import DIST_DIR, V5_DIR


def main(argv: list[str] | None = None) -> None:
    """引数を読み、版5の設定から zip を作って検査し、その結果を表示する。

    zip を作る処理と検査は archive.build_zip にあり、ここでは引数を受けて部品をつなぐ
    だけにしている。処理を部品の側に置くと、部品のテストで処理を確認でき、スクリプトの
    テストはつなぎ方だけを確認すれば済むためである。

    Args:
        argv: コマンドラインの引数の列。省くと、実行したときの引数を読む。テストから
            引数を渡して呼べるように、引数にしている。
    """
    parser = argparse.ArgumentParser(description="版5の設定から提出用の zip を作る")
    parser.add_argument(
        "--out",
        type=Path,
        default=DIST_DIR / "submission.zip",
        help="書き出す zip のパス（既定は dist/submission.zip）",
    )
    args = parser.parse_args(argv)

    report = build_zip(read_bundle(V5_DIR), args.out)
    print("files:", ", ".join(report.names))
    print("zip:", report.path, report.size_bytes, "bytes")
    print("files_sha256:", report.files_sha256)
    if report.files_sha256 == V5_FILES_SHA256:
        print("公開ノートの版5と同じ中身")
    else:
        print("公開ノートの版5から変えた中身")


if __name__ == "__main__":
    main()
