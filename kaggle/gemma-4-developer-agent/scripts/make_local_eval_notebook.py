"""手元評価のノートと、Kaggle に送るときの設定を書き出すスクリプト。

実行（リポジトリの最上位で）:
    uv run python kaggle/gemma-4-developer-agent/scripts/make_local_eval_notebook.py \\
        --owner <Kaggle のアカウント名>

既定の出力先は dist/kernels/gemma4-local-eval-v5-vs-retry-line/ で、dist/ はリポジトリの
管理の対象から外している。書き出した場所、2つの設定の files_sha256、送るコマンドを
表示する。
処理はパッケージの部品にあり、このスクリプトは引数を受けて部品をつなぐだけにしている。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from gemma_4_developer_agent.bundle import files_sha256
from gemma_4_developer_agent.config import KERNELS_DIR
from gemma_4_developer_agent.local_eval.notebook import (
    SLUG,
    assemble,
    bundles,
    metadata,
    read_upstream,
    write,
)


def main(argv: list[str] | None = None) -> None:
    """引数を読み、手元評価のノートと送るときの設定を書き出して、送るコマンドを表示する。

    ノートの組み立てと書き出しは local_eval.notebook にあり、ここでは引数を受けて部品を
    つなぐだけにしている。処理を部品の側に置くと、部品のテストで処理を確認でき、
    スクリプトのテストはつなぎ方だけを確認すれば済むためである。

    Args:
        argv: コマンドラインの引数の列。省くと、実行したときの引数を読む。テストから
            引数を渡して呼べるように、引数にしている。
    """
    parser = argparse.ArgumentParser(description="手元評価のノートを書き出す")
    parser.add_argument(
        "--owner",
        required=True,
        help="ノートを送る Kaggle のアカウント名（ノートの id の前半になる）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=KERNELS_DIR / SLUG,
        help=f"書き出すフォルダ（既定は dist/kernels/{SLUG}）",
    )
    args = parser.parse_args(argv)

    a, b = bundles()
    notebook = assemble(read_upstream(), a, b)
    meta = metadata(args.owner)
    path = write(notebook, meta, args.out)
    print("notebook:", path, len(notebook["cells"]), "cells")
    print("A_v5 files_sha256:", files_sha256(a))
    print("B_retry_line files_sha256:", files_sha256(b))
    print("kernel:", meta["id"], "private" if meta["is_private"] else "PUBLIC")
    print("送るコマンド: kaggle kernels push -p", args.out)


if __name__ == "__main__":
    main()
