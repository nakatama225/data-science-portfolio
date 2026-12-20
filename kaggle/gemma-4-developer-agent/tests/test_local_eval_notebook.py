"""`local_eval.notebook` のテスト。手元評価のノートの組み立てと書き出しを検査する。

手元評価のノートは、元のノートの4つのセルを差し替えて作る。守るものは3つある。

1. 作ったノートのコードが、Kaggle に送ったノートのコードと同じこと。構文木のハッシュで
   比べるので、コメントと docstring の書き直しでは変わらず、コードを1か所でも変えると
   一致しなくなる
2. 元のノートの控えと、元のノートから引き継ぐセルを変えないこと
3. 送るときの設定（非公開・インターネットを使わない・GPU は L4）を変えないこと

書き出し先は、すべて一時フォルダを指定する（リポジトリの dist/ には書かない）。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from gemma_4_developer_agent.bundle import files_sha256
from gemma_4_developer_agent.code_digest import code_digest, notebook_code
from gemma_4_developer_agent.config import LOCAL_EVAL_UPSTREAM
from gemma_4_developer_agent.local_eval.notebook import (
    MARKERS,
    assemble,
    bundles,
    find_cell,
    metadata,
    read_upstream,
    write,
)

SENT_VERSION_1_DIGEST = (
    "7513c3ce9b1de25990f11beafc71229f45d913a4d52cf21b3bfebab86a651aa2"
)
"""Kaggle に送った版1のノートの、コードのセルをつないだコードから code_digest で求めた値。

送ったノートはリポジトリに置かないので、値だけをここに書く。Python 3.11〜3.15 で同じ値に
なることを確認した。
"""

UPSTREAM_SHA256 = "c9c77fd82d7809da9f3122db7111f040ac09e7bc4e4bd9acc059bd8372911177"
"""元のノートの控えのファイルの sha256（元のノートのファイルから求めた値）。"""

SUBMITTED_V5_SHA256 = "c9829b6ac7093a028a7001fe180a41c6d0dd24beb04b7edfeb75575c55003364"
"""版5の4ファイルをそのまま zip にして提出したときの files_sha256（test_bundle.py と同じ値）。"""

SUBMITTED_RETRY_LINE_SHA256 = (
    "e80d2651b8651facd664026245d21848470cccd85f16889b9741c894396046a8"
)
"""版5に1行を追加した設定を zip にして提出したときの files_sha256（test_bundle.py と同じ値）。"""

OWNER = "example-owner"
"""テストで使う架空の Kaggle のアカウント名。"""

REPLACED = {0, 2, 18, 20}
"""差し替えるセルの番号（説明・設定・実行・集計）。元のノートを読んで数えた値。"""


@pytest.fixture(scope="module")
def built() -> dict:
    """作ったノート。"""
    return assemble(read_upstream(), *bundles())


def test_作ったノートのコードは_Kaggleに送った版1と構文木が同じ(built: dict) -> None:
    """部品から作り直したノートが、送ったノートと違うコードになるのを防ぐ。"""
    assert code_digest(notebook_code(built)) == SENT_VERSION_1_DIGEST


def test_実行のセルの数値を1つ変えると_送った版1と一致しなくなる(built: dict) -> None:
    """何を渡しても一致とみなす誤りで、上のテストが何も見ずに通るのを防ぐ。"""
    changed = json.loads(json.dumps(built))
    run = changed["cells"][18]
    # 前提：変える数値は、実行のセルに1か所だけある。
    assert run["source"].count("max_workers=1") == 1
    run["source"] = run["source"].replace("max_workers=1", "max_workers=2")

    assert code_digest(notebook_code(changed)) != SENT_VERSION_1_DIGEST


def test_比べる2つの設定は_提出した設定の値と一致し_差はsystem_mdだけ() -> None:
    """ノートで比べる設定が、提出した設定と違うものになるのを防ぐ。"""
    a, b = bundles()

    assert files_sha256(a) == SUBMITTED_V5_SHA256
    assert files_sha256(b) == SUBMITTED_RETRY_LINE_SHA256
    assert [name for name in a if a[name] != b[name]] == ["prompts/system.md"]


def test_設定のセルはこの環境で実行でき_2つの設定と数え方を取り出せる(
    built: dict, capsys: pytest.CaptureFixture[str]
) -> None:
    """設定のセルの埋め込みの誤り（辞書の書き方、貼った本文の欠け）を、送る前に見つける。"""
    a, b = bundles()
    namespace: dict = {}

    exec(built["cells"][2]["source"], namespace)

    assert namespace["AGENT_A"] == a
    assert namespace["AGENT_B"] == b
    assert list(namespace["AGENTS"]) == ["A_v5", "B_retry_line"]
    assert (namespace["N_TASKS"], namespace["SEED"]) == (50, 42)
    assert namespace["TIME_LIMIT_HOURS"] == 10.5
    assert namespace["trace_stats"]([])["rejected"] == 0
    assert namespace["count_in_file"](None) is None
    assert "B で足した行数: 1" in capsys.readouterr().out


def test_差し替えるのは4つのセルだけで_ほかのセルは元のまま(built: dict) -> None:
    """元のノートから引き継ぐセルを、差し替えで壊すのを防ぐ。"""
    upstream = read_upstream()
    changed = {
        i
        for i, (old, new) in enumerate(
            zip(upstream["cells"], built["cells"], strict=True)
        )
        if old["source"] != new["source"]
    }

    assert len(built["cells"]) == len(upstream["cells"]) == 22
    assert changed == REPLACED
    assert [c["cell_type"] for c in built["cells"]] == [
        c["cell_type"] for c in upstream["cells"]
    ]


def test_説明のセルに_元のノートと設定の出典と_変えた所を書く(built: dict) -> None:
    """元のノートに手を加えた旨（Apache License 2.0 の 4(b)）の記載が消えるのを防ぐ。

    構文木の照合はコードのセルだけを比べるので、説明のセルの文はこのテストで確認する。
    期待する文字列は、2本の公開ノートのページの記載から直接書いた。
    """
    header = built["cells"][0]["source"]
    expected = [
        "Zbigniew Kirchner「Gemma 4 Agent: Run Your Agent Locally」の版4",
        "https://www.kaggle.com/code/zbigniewkirchner/gemma-4-agent-run-your-agent-locally",
        "Wilmer E. Henao「Gemma 4 Agent: Budget-Fit Single Agent」の版5",
        "https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent",
        "元のノートから変えた所：",
        "- 設定のセル：",
        "- 実行のセル：",
        "- 集計のセル：",
        "- ほかのセルは元のノートのままである",
    ]

    # 前提：説明のセルは markdown で、2本ともライセンスを書いている。
    assert built["cells"][0]["cell_type"] == "markdown"
    assert header.count("Apache License 2.0") == 2
    assert [text for text in expected if text not in header] == []


def test_コードのセルは構文として正しく_実行の出力と番号を持たない(built: dict) -> None:
    """Kaggle で動かすまで気づけない構文の誤りと、元の作者の実行結果の持ち込みを防ぐ。"""
    code_cells = [c for c in built["cells"] if c["cell_type"] == "code"]

    assert len(code_cells) == 11
    for i, cell in enumerate(code_cells):
        compile("".join(cell["source"]), f"cell-{i}", "exec")
        assert cell["outputs"] == []
        assert cell["execution_count"] is None


def test_元のノートに実行の出力があっても_作ったノートには持ち込まない() -> None:
    """元の作者が実行して保存し直した版を元にしたときに、その出力を送るのを防ぐ。

    元のノートの控えには出力が無いので、出力と実行の番号を加えたコピーで確認する。
    """
    upstream = read_upstream()
    for cell in upstream["cells"]:
        if cell["cell_type"] == "code":
            cell["outputs"] = [{"output_type": "stream", "name": "stdout", "text": "x"}]
            cell["execution_count"] = 3

    built = assemble(upstream, *bundles())

    code_cells = [c for c in built["cells"] if c["cell_type"] == "code"]
    # 前提：コピーのほうには出力がある。
    assert all(c["outputs"] for c in upstream["cells"] if c["cell_type"] == "code")
    assert all(c["outputs"] == [] for c in code_cells)
    assert all(c["execution_count"] is None for c in code_cells)


def test_元のノートの例の設定は残らない(built: dict) -> None:
    """元のノートの例（12問、思考を止めた設定）のまま送るのを防ぐ。"""
    old = "".join("".join(c["source"]) for c in read_upstream()["cells"])
    new = "".join("".join(c["source"]) for c in built["cells"])

    for text in ("N_TASKS = 12", "thinking_budget: 0"):
        # 前提：元のノートには、この字がある。
        assert text in old
        assert text not in new


def test_差し替えの目印は元のノートに1つずつある() -> None:
    """目印が元のノートの改版で消えたり増えたりしたときに、気づけるようにする。"""
    cells = read_upstream()["cells"]

    assert len(MARKERS) == 4
    assert {find_cell(cells, marker) for marker in MARKERS.values()} == REPLACED


def test_目印を含むセルが無いか2つあれば_例外を送出する() -> None:
    """目印の無いノートで別のセルを差し替えたり、片方だけを差し替えたりするのを防ぐ。"""
    cells = [
        {"cell_type": "code", "source": "a = 1"},
        {"cell_type": "code", "source": ["b = ", "1"]},
    ]

    assert find_cell(cells, "b = 1") == 1
    with pytest.raises(ValueError, match="ちょうど1つでない"):
        find_cell(cells, "c = 1")
    with pytest.raises(ValueError, match="ちょうど1つでない"):
        find_cell(cells, "= 1")


def test_元のノートの辞書と控えのファイルを書き換えない() -> None:
    """控えと読んだ辞書が変わり、次に作るノートが変わるのを防ぐ。"""
    upstream = read_upstream()
    before = json.dumps(upstream, sort_keys=True)

    assemble(upstream, *bundles())

    assert json.dumps(upstream, sort_keys=True) == before
    data = LOCAL_EVAL_UPSTREAM.read_bytes()
    assert hashlib.sha256(data).hexdigest() == UPSTREAM_SHA256


def test_送るときの設定は_送ったノートと持ち主のほかは同じ() -> None:
    """公開の設定やインターネットを使う設定で送るのを防ぐ。

    期待値は、Kaggle に送ったノートの設定（kernel-metadata.json）の値を写したもの。
    """
    expected = {
        "id": f"{OWNER}/gemma4-local-eval-v5-vs-retry-line",
        "title": "gemma4 local eval v5 vs retry line",
        "code_file": "gemma4-local-eval-v5-vs-retry-line.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": False,
        "keywords": [],
        "dataset_sources": [
            "zbigniewkirchner/gemma-4-agent-local-eval-pythons",
            "zbigniewkirchner/gemma-4-agent-local-eval-wheels",
            "metric/gemma-4-developer-agent-wheelhouse",
        ],
        "kernel_sources": [],
        "competition_sources": ["gemma-4-developer-agent"],
        "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"],
        "docker_image": (
            "gcr.io/kaggle-private-byod/python@sha256:"
            "37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461"
        ),
        "machine_shape": "NvidiaL4",
    }

    assert metadata(OWNER) == expected
    # Kaggle は題からノートの名前（URL の末尾）を作るので、id の後半と合わせる。
    assert expected["title"].replace(" ", "-") == expected["id"].split("/")[1]


@pytest.mark.parametrize("owner", ["", "a/b"])
def test_アカウント名が空か斜線を含めば_例外を送出する(owner: str) -> None:
    """id が別のアカウントやノートを指すのを防ぐ。"""
    with pytest.raises(ValueError, match="アカウント名"):
        metadata(owner)


def test_同じ引数なら同じバイト列を書く(built: dict, tmp_path: Path) -> None:
    """書くたびに中身が変わり、送ったものと手元のものを比べられなくなるのを防ぐ。"""
    meta = metadata(OWNER)
    first = write(built, meta, tmp_path / "first")
    second = write(built, meta, tmp_path / "second")

    assert first.name == meta["code_file"]
    assert first.read_bytes() == second.read_bytes()
    assert json.loads(first.read_text(encoding="utf-8")) == built
    # 日本語の字は \u のエスケープにせず、字のまま書く（差分を読めるようにするため）。
    assert "手元評価" in built["cells"][0]["source"]
    assert "手元評価" in first.read_text(encoding="utf-8")
    written = json.loads((first.parent / "kernel-metadata.json").read_text("utf-8"))
    assert written == meta
