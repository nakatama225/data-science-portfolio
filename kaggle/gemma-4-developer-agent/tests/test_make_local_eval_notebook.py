"""`scripts/make_local_eval_notebook.py` のテスト。引数の読み取りと部品のつなぎ方を確認する。

スクリプトは runpy で読み込み、main に引数の列を渡して呼ぶ。書き出し先は一時フォルダを
指定する（リポジトリの dist/ には書かない）。
"""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_local_eval_notebook.py"

OWNER = "example-owner"
"""テストで使う架空の Kaggle のアカウント名。"""

SUBMITTED_V5_SHA256 = "c9829b6ac7093a028a7001fe180a41c6d0dd24beb04b7edfeb75575c55003364"
"""版5の4ファイルをそのまま zip にして提出したときの files_sha256（test_bundle.py と同じ値）。"""

SUBMITTED_RETRY_LINE_SHA256 = (
    "e80d2651b8651facd664026245d21848470cccd85f16889b9741c894396046a8"
)
"""版5に1行を追加した設定を zip にして提出したときの files_sha256（test_bundle.py と同じ値）。"""


def test_スクリプトは指定したフォルダに書き_送るコマンドを表示する(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """スクリプトの引数と部品のつなぎ方の誤りを防ぐ。"""
    main = runpy.run_path(str(SCRIPT))["main"]
    out = tmp_path / "kernel"

    main(["--owner", OWNER, "--out", str(out)])

    shown = capsys.readouterr().out
    meta = json.loads((out / "kernel-metadata.json").read_text(encoding="utf-8"))
    assert meta["id"] == f"{OWNER}/gemma4-local-eval-v5-vs-retry-line"
    assert (out / meta["code_file"]).is_file()
    assert SUBMITTED_V5_SHA256 in shown
    assert SUBMITTED_RETRY_LINE_SHA256 in shown
    assert f"kaggle kernels push -p {out}" in shown


def test_スクリプトはアカウント名の指定が無ければ書かずに終了する(
    tmp_path: Path,
) -> None:
    """持ち主の無いノートの設定を書くのを防ぐ。"""
    main = runpy.run_path(str(SCRIPT))["main"]

    with pytest.raises(SystemExit) as raised:
        main(["--out", str(tmp_path / "kernel")])

    assert raised.value.code == 2
    assert not (tmp_path / "kernel").exists()
