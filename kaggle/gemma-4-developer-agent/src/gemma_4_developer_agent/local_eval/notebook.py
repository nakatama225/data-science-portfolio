"""手元評価のノートを組み立てて書き出す。

元のノートの控え（upstream/）を読み、説明・設定・実行・集計の4つのセルを
notebook_cells の本文に差し替えて、Kaggle に送るノートと、送るときの設定
（kernel-metadata.json）を書き出す。

書き出したものはリポジトリに置かない（dist/ に書く）。置くと、部品とノートの2か所に同じ
コードが並び、片方だけを修正すると一致しなくなるためである。作ったノートのコードが、
Kaggle に送ったノートのコードと同じことは、テストで構文木のハッシュを比べて確認する。
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from gemma_4_developer_agent.bundle import read_bundle, with_retry_line
from gemma_4_developer_agent.config import COMPETITION, LOCAL_EVAL_UPSTREAM, V5_DIR
from gemma_4_developer_agent.local_eval import trace_stats
from gemma_4_developer_agent.local_eval.notebook_cells import (
    HEADER,
    RESULTS_CELL,
    RUN_CELL,
    settings_cell,
)

TITLE: Final = "gemma4 local eval v5 vs retry line"
"""Kaggle のノートの題。"""

SLUG: Final = "gemma4-local-eval-v5-vs-retry-line"
"""Kaggle のノートの名前（URL の末尾）。題を小文字にし、空白をハイフンにしたもの。"""

MARKERS: Final = {
    "header": "# Gemma 4 Agent: run your agent locally",
    "settings": "N_TASKS = 12",
    "run": "EVALUATORS = {name: make_evaluator",
    "results": "df = pd.DataFrame(rows)",
}
"""差し替えるセルを元のノートの中で探す目印（セルの本文に含まれる文字列）。

セルの番号で指定しないのは、元のノートの版が変わってセルの並びが変わったときに、
別のセルを差し替えるのを防ぐためである。
"""

DATASET_SOURCES: Final = (
    "zbigniewkirchner/gemma-4-agent-local-eval-pythons",
    "zbigniewkirchner/gemma-4-agent-local-eval-wheels",
    "metric/gemma-4-developer-agent-wheelhouse",
)
"""ノートが入力に使う Kaggle のデータセット。名前で参照するだけで、中身は持たない。

前の2つは元のノートの作者が公開したもの（採点に近い環境を作るための Python と wheel）、
最後はコンペの部品の wheel をまとめたもの（wheelhouse）である。
"""

MODEL_SOURCES: Final = ("google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2",)
"""ノートが入力に使う Kaggle のモデル（エージェントを動かす Gemma 4）。"""

DOCKER_IMAGE: Final = (
    "gcr.io/kaggle-private-byod/python@sha256:"
    "37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461"
)
"""ノートを動かす実行環境のイメージ。Kaggle に送ったノートと同じ値である。"""


def bundles() -> tuple[dict[str, str], dict[str, str]]:
    """比べる2つの設定一式を返す。

    Returns:
        （版5の4ファイル, 版5の system.md に1行を追加したもの）。どちらも
        read_bundle と同じ形の辞書である。
    """
    v5 = read_bundle(V5_DIR)
    return v5, with_retry_line(v5)


def read_upstream() -> dict[str, Any]:
    """元のノートの控えを、JSON として読んだ辞書で返す。

    呼ぶたびにファイルから読み直し、新しい辞書を返す。読んだ辞書を使い回すと、呼んだ側の
    1か所で辞書を書き換えたときに、ほかの呼び出しで作るノートまで変わるためである。

    Returns:
        ノートのファイル（ipynb）の JSON を、そのまま読んだ辞書。
    """
    return json.loads(LOCAL_EVAL_UPSTREAM.read_text(encoding="utf-8"))


def find_cell(cells: Sequence[Mapping[str, Any]], marker: str) -> int:
    """本文に marker を含むセルの番号を返す。

    Raises:
        ValueError: marker を含むセルがちょうど1つでない。無いときに別のセルを
            差し替えたり、2つあるときに片方だけを差し替えたりしないため。
    """
    hits = [i for i, cell in enumerate(cells) if marker in "".join(cell["source"])]
    if len(hits) != 1:
        raise ValueError(f"「{marker}」を含むセルがちょうど1つでない: {hits}")
    return hits[0]


def assemble(
    upstream: Mapping[str, Any], a: dict[str, str], b: dict[str, str]
) -> dict[str, Any]:
    """元のノートの4つのセルを差し替えたノートを返す。

    Args:
        upstream: 元のノート（read_upstream の返り値）。書き換えない。
        a: 1つ目の設定一式。
        b: 2つ目の設定一式。

    Returns:
        新しいノートの辞書。コードのセルの実行の出力と実行の番号は空にする。元の作者が
        実行した結果を持ち込まないためである。

    Raises:
        ValueError: 差し替えるセルの目印が、元のノートにちょうど1つずつない。
    """
    notebook = copy.deepcopy(dict(upstream))
    cells = notebook["cells"]
    sources = {
        "header": HEADER,
        "settings": settings_cell(a, b, _trace_stats_source()),
        "run": RUN_CELL,
        "results": RESULTS_CELL,
    }
    # 4つの番号をすべて求めてから差し替える。差し替えた本文が後の目印を含むと、
    # 差し替えながら探す書き方では、別のセルを差し替えるおそれがあるためである。
    indexes = {name: find_cell(cells, marker) for name, marker in MARKERS.items()}
    for name, index in indexes.items():
        cells[index]["source"] = sources[name]
    for cell in cells:
        if cell["cell_type"] == "code":
            cell["outputs"], cell["execution_count"] = [], None
    return notebook


def metadata(owner: str) -> dict[str, Any]:
    """Kaggle にノートを送るときの設定（kernel-metadata.json の中身）を返す。

    非公開・GPU（L4）・インターネットを使わない設定にする。コンペの決まりで、L4 を
    使うノートはインターネットを使わない設定にしなければならない。この設定は、
    kaggle の CLI の既定値に任せずに書く。

    Args:
        owner: ノートを送る Kaggle のアカウント名。ノートの id の前半になる。

    Raises:
        ValueError: owner が空か、"/" を含む。id が別のアカウントやノートを指すのを
            防ぐ。
    """
    if not owner or "/" in owner:
        raise ValueError(f"Kaggle のアカウント名として使えない: {owner!r}")
    return {
        "id": f"{owner}/{SLUG}",
        "title": TITLE,
        "code_file": f"{SLUG}.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": False,
        "keywords": [],
        "dataset_sources": list(DATASET_SOURCES),
        "kernel_sources": [],
        "competition_sources": [COMPETITION],
        "model_sources": list(MODEL_SOURCES),
        "docker_image": DOCKER_IMAGE,
        "machine_shape": "NvidiaL4",
    }


def write(notebook: Mapping[str, Any], meta: Mapping[str, Any], out_dir: Path) -> Path:
    """ノートと送るときの設定を out_dir に書き、ノートのパスを返す。

    ノートのファイル名は meta の code_file にする。kaggle の CLI は、この名前で
    out_dir の中からノートを探すためである。JSON は字のまま（ensure_ascii=False）、
    字下げ1で書き、末尾に改行を付ける。同じ引数なら同じバイト列になる。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / meta["code_file"]
    text = json.dumps(notebook, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8")
    meta_text = json.dumps(meta, ensure_ascii=False, indent=2)
    (out_dir / "kernel-metadata.json").write_text(meta_text + "\n", encoding="utf-8")
    return path


def _trace_stats_source() -> str:
    """設定のセルに貼る、数え方のモジュールの本文。"""
    return Path(trace_stats.__file__).read_text(encoding="utf-8")
