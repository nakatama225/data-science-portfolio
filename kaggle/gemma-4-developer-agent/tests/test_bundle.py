"""`bundle` のテスト。設定一式の読み込みと、中身のハッシュ（files_sha256）を検査する。

守るものは3つある。

1. 公開ノートの版5の4ファイルの控えから求めた値が、版5をそのまま zip にして提出した
   ときの値と一致すること。控えが1バイトでも変わっても、ハッシュの求め方が変わっても、
   この一致が崩れる
2. 設定一式に入れてはいけないもの（.DS_Store、シンボリックリンク、UTF-8 で読めない
   ファイル）を、黙って入れたり読み飛ばしたりしないこと
3. 版5に1行を追加して作った設定が、その設定を zip にして提出したときの中身と一致する
   こと。追加する文・位置・改行が1つでも違えば、この一致が崩れる
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from gemma_4_developer_agent.bundle import (
    ANCHOR,
    RETRY_LINE,
    V5_FILES_SHA256,
    files_sha256,
    read_bundle,
    with_retry_line,
)
from gemma_4_developer_agent.config import V5_DIR

SUBMITTED_V5_SHA256 = "c9829b6ac7093a028a7001fe180a41c6d0dd24beb04b7edfeb75575c55003364"
"""公開ノートの版5の4ファイルを、そのまま zip にして Kaggle に提出したときの files_sha256。

提出した zip から取り出した中身で求めた値で、upstream/ の控えとは別の出典である。
モジュールの定数を import して期待値にすると、定数と実装が同じ誤りを持っても通るので、
テストの側に値を書いている。
"""

SUBMITTED_RETRY_LINE_SHA256 = (
    "e80d2651b8651facd664026245d21848470cccd85f16889b9741c894396046a8"
)
"""版5の system.md に1行を追加した設定を、zip にして Kaggle に提出したときの files_sha256。

上の値と同じく、提出した zip から取り出した中身で求めた値である。
"""

V5_NAMES = [
    "agent.yaml",
    "configs/sampling.yaml",
    "eval_config.yaml",
    "prompts/system.md",
]


def test_版5の控えから求めたハッシュは_提出したzipの中身の値と一致する() -> None:
    """控えのコピーの誤り（改行の変換、文字コードの変換）と、求め方の誤りを防ぐ。"""
    files = read_bundle(V5_DIR)

    # 前提：4ファイルとも読めている。読めたファイルが減ると、比べる中身も変わる。
    assert list(files) == V5_NAMES
    # 前提：ASCII 以外の字を含む。JSON での書き方（\uXXXX にするか）の違いも、この値で分かる。
    assert any(ord(char) > 127 for text in files.values() for char in text)
    assert files_sha256(files) == SUBMITTED_V5_SHA256


def test_モジュールの版5の定数は_提出したzipの中身の値と同じ() -> None:
    """定数の書き写しの誤りを防ぐ。定数は、設定が版5のままかの判定に使う。"""
    assert V5_FILES_SHA256 == SUBMITTED_V5_SHA256


def test_ハッシュはパスの順に並べたJSONの文字列から求める() -> None:
    """求め方を、公開ノート「Gemma 4 public submissions census」と同じに保つ。

    キーの並べ方や区切りの空白が変わると、同じ設定でも値が変わり、公開されている設定と
    値で比べられなくなる。期待値は、下の JSON の文字列をテストに直接書き、その sha256 を
    shasum で別に求めた値である。
    """
    # 直接書いた JSON。キーはパスの順、区切りは ", " と ": "。
    text = '{"a.txt": "1", "b.txt": "2"}'
    expected = "918e55bd8b883f2dff4f7ab52548afc90b1f5ecd8c11be89cb0916e55c17927a"

    # 前提：期待値は、上の文字列の sha256 である。
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == expected
    assert files_sha256({"b.txt": "2", "a.txt": "1"}) == expected


def test_本文を1文字変えるとハッシュが変わる() -> None:
    """ハッシュが何を渡しても同じ値を返すと、上のテストは何も見ずに通る（対照）。"""
    files = read_bundle(V5_DIR)
    changed = dict(files)
    changed["eval_config.yaml"] = files["eval_config.yaml"].replace(
        "max_tool_calls: 28", "max_tool_calls: 29"
    )

    # 前提：置き換えで本文が実際に変わっている。
    assert changed["eval_config.yaml"] != files["eval_config.yaml"]
    assert files_sha256(changed) != SUBMITTED_V5_SHA256


def test_辞書に入れた順が違っても同じハッシュになる() -> None:
    """読み込みの順が変わっただけで、別の設定と判定されないようにする。"""
    files = read_bundle(V5_DIR)
    reordered = dict(reversed(list(files.items())))

    # 前提：順は実際に違う。
    assert list(reordered) != list(files)
    assert files_sha256(reordered) == files_sha256(files)


def test_パスはフォルダからの相対パスを斜線でつなぎ_パスの順に並べる(
    tmp_path: Path,
) -> None:
    """zip の中のパスの形と、zip に書く順を決める。

    区切りが OS ごとに変わると、同じ設定でもハッシュが変わる。
    """
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "system.md").write_text("prompt\n", encoding="utf-8")
    (tmp_path / "agent.yaml").write_text("name: a\n", encoding="utf-8")
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "sampling.yaml").write_text("top_p: 1\n", encoding="utf-8")

    files = read_bundle(tmp_path)

    assert list(files) == ["agent.yaml", "configs/sampling.yaml", "prompts/system.md"]
    assert files["prompts/system.md"] == "prompt\n"


def test_DS_Storeは設定一式に入れない(tmp_path: Path) -> None:
    """macOS の Finder がフォルダを開くと作るファイルが、提出物に混ざるのを防ぐ。"""
    (tmp_path / "agent.yaml").write_text("name: a\n", encoding="utf-8")
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")

    # 前提：.DS_Store はフォルダの中に実際にある。
    assert (tmp_path / ".DS_Store").is_file()
    assert (tmp_path / "configs" / ".DS_Store").is_file()
    assert read_bundle(tmp_path) == {"agent.yaml": "name: a\n"}


def test_DS_Store以外のドットで始まるファイルは設定一式に入れる(tmp_path: Path) -> None:
    """飛ばすファイルを広げすぎて、設定の一部を黙って落とすのを防ぐ。

    飛ばすのは .DS_Store だけである。ドットで始まる名前をすべて飛ばすと、設定に置いた
    ドットで始まるファイルが、提出物から黙って消える。
    """
    (tmp_path / "agent.yaml").write_text("name: a\n", encoding="utf-8")
    (tmp_path / ".config.yaml").write_text("top_p: 1\n", encoding="utf-8")

    assert read_bundle(tmp_path) == {
        ".config.yaml": "top_p: 1\n",
        "agent.yaml": "name: a\n",
    }


def test_シンボリックリンクがあれば読まずに例外を送出する(tmp_path: Path) -> None:
    """リンク先の中身を黙って設定一式に入れるのを防ぐ。

    コンペの規則は、提出物の外をシンボリックリンクで指すことを認めていない。
    """
    outside = tmp_path / "outside.md"
    outside.write_text("outside\n", encoding="utf-8")
    folder = tmp_path / "bundle"
    (folder / "prompts").mkdir(parents=True)
    (folder / "agent.yaml").write_text("name: a\n", encoding="utf-8")
    link = folder / "prompts" / "system.md"
    link.symlink_to(outside)

    # 前提：リンクは実際に作られ、リンク先は読める。
    assert link.is_symlink()
    assert link.read_text(encoding="utf-8") == "outside\n"
    with pytest.raises(ValueError, match="シンボリックリンク"):
        read_bundle(folder)


def test_UTF8で読めないファイルがあれば例外を送出する(tmp_path: Path) -> None:
    """読めない字を置き換えたり飛ばしたりして、別の中身の設定を作るのを防ぐ。"""
    (tmp_path / "agent.yaml").write_bytes(b"name: \xff\xfe\n")

    with pytest.raises(UnicodeDecodeError):
        read_bundle(tmp_path)


def test_フォルダでなくファイルを渡したら例外を送出する(tmp_path: Path) -> None:
    """パスの書き誤りでファイルを指したときに、空の設定一式を作るのを防ぐ。"""
    file = tmp_path / "agent.yaml"
    file.write_text("name: a\n", encoding="utf-8")

    # 前提：パスは実在するが、フォルダではない。
    assert file.exists()
    assert not file.is_dir()
    with pytest.raises(FileNotFoundError, match="フォルダが無い"):
        read_bundle(file)


def test_無いフォルダを渡したら例外を送出する(tmp_path: Path) -> None:
    """パスの書き誤りで、空の設定一式を作るのを防ぐ。"""
    missing = tmp_path / "missing"

    # 前提：フォルダは無い。
    assert not missing.exists()
    with pytest.raises(FileNotFoundError):
        read_bundle(missing)


def test_1行を追加した設定のハッシュは_提出した設定の値と一致する() -> None:
    """追加する文・位置・改行の誤りで、提出した設定と違うものを作るのを防ぐ。"""
    changed = with_retry_line(read_bundle(V5_DIR))

    # 対照：追加する前の設定は、版5の値のままである。
    assert files_sha256(read_bundle(V5_DIR)) == SUBMITTED_V5_SHA256
    assert files_sha256(changed) == SUBMITTED_RETRY_LINE_SHA256


def test_追加する1行は2節の最後の行の直後に入り_ほかの行は変えない() -> None:
    """1行を追加する位置と、ほかの行を変えないことを、行の単位で確認する。

    ハッシュの一致だけでは、違ったときにどこが違うのかが分からないので、行で比べる。
    """
    files = read_bundle(V5_DIR)
    before = files["prompts/system.md"].splitlines()
    after = with_retry_line(files)["prompts/system.md"].splitlines()

    assert len(after) == len(before) + 1
    index = after.index(RETRY_LINE)
    assert after[:index] + after[index + 1 :] == before
    # 直前は2節の最後の行、直後は空行と3節の見出し。
    assert after[index - 1] == ANCHOR.rstrip("\n")
    assert after[index + 1] == ""
    assert after[index + 2].startswith("### 3.")
    # 前提：版5の system.md には、追加する1行がまだ無い。
    assert RETRY_LINE not in before


def test_system_md以外の3ファイルは変えない() -> None:
    """1行の追加が、ほかのファイルの中身に及ぶのを防ぐ。"""
    files = read_bundle(V5_DIR)
    changed = with_retry_line(files)

    assert list(changed) == list(files)
    assert [name for name in files if changed[name] != files[name]] == [
        "prompts/system.md"
    ]


def test_目印の行が無ければ追加せずに例外を送出する() -> None:
    """目印の無い system.md の末尾などに追加して、提出した設定と違うものを作るのを防ぐ。"""
    files = {"agent.yaml": "name: a\n", "prompts/system.md": "## Workflow\n"}

    with pytest.raises(ValueError, match="0 個"):
        with_retry_line(files)


def test_目印の行が2つあれば追加せずに例外を送出する() -> None:
    """2か所に追加して、提出した設定と違うものを作るのを防ぐ。"""
    files = {"agent.yaml": "name: a\n", "prompts/system.md": ANCHOR + "\n" + ANCHOR}

    # 前提：目印の行は実際に2つある。
    assert files["prompts/system.md"].count(ANCHOR) == 2
    with pytest.raises(ValueError, match="2 個"):
        with_retry_line(files)


def test_system_mdが無い設定一式は例外を送出する() -> None:
    """1行を追加できない設定一式を、黙ってそのまま返すのを防ぐ。"""
    files = {"agent.yaml": "name: a\n"}

    with pytest.raises(KeyError, match="prompts/system.md"):
        with_retry_line(files)


def test_元の辞書を書き換えない() -> None:
    """版5の設定と1行を追加した設定を並べて使うときに、版5の側が変わるのを防ぐ。"""
    files = read_bundle(V5_DIR)
    before = dict(files)

    changed = with_retry_line(files)

    assert files == before
    assert files_sha256(files) == SUBMITTED_V5_SHA256
    # 対照：返した辞書のほうは変わっている。
    assert changed != files
