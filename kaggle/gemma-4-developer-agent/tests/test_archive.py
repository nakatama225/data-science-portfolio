"""`archive` と `scripts/build_zip.py` のテスト。提出用の zip の作成と検査を確認する。

守るものは2つある。

1. 書いた zip を読み直すと、元の設定一式と同じ中身になること
2. コンペの決まりに合わない zip（直下に agent.yaml が無い、提出物の外を指す名前がある）と、
   壊れた zip・大きすぎる zip を、提出の前に見つけて例外を送出すること

決まりに合わない zip は `write_zip` では作れないので、テストの中で zipfile を直接使って作る。
"""

from __future__ import annotations

import runpy
import zipfile
from pathlib import Path

import pytest

from gemma_4_developer_agent.archive import (
    ArchiveError,
    build_zip,
    inspect_zip,
    write_zip,
)
from gemma_4_developer_agent.bundle import read_bundle
from gemma_4_developer_agent.config import V5_DIR

SUBMITTED_V5_SHA256 = "c9829b6ac7093a028a7001fe180a41c6d0dd24beb04b7edfeb75575c55003364"
"""版5の4ファイルをそのまま zip にして提出したときの files_sha256（test_bundle.py と同じ値）。"""

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_zip.py"


def write_raw_zip(
    path: Path,
    members: dict[str, bytes],
    compression: int = zipfile.ZIP_DEFLATED,
) -> Path:
    """名前とバイト列をそのまま zip に書く。検査の対象の部品は通さない。"""
    with zipfile.ZipFile(path, "w", compression) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def test_版5の設定から作ったzipは検査に通り_中身のハッシュが提出したzipの値と同じ(
    tmp_path: Path,
) -> None:
    """zip に書く途中で中身が変わる誤り（文字コード、改行、名前）を防ぐ。"""
    report = build_zip(read_bundle(V5_DIR), tmp_path / "submission.zip")

    # 前提：zip は実際に書かれている。
    assert report.path.is_file()
    assert report.size_bytes == report.path.stat().st_size
    assert report.names == (
        "agent.yaml",
        "configs/sampling.yaml",
        "eval_config.yaml",
        "prompts/system.md",
    )
    assert report.files_sha256 == SUBMITTED_V5_SHA256


def test_zipの中の並びはパスの順になる(tmp_path: Path) -> None:
    """同じ設定から作った zip の並びが、辞書に入れた順で変わらないようにする。"""
    files = {"prompts/system.md": "prompt\n", "agent.yaml": "name: a\n"}

    # 前提：辞書の順はパスの順と違う。
    assert list(files) != sorted(files)
    report = build_zip(files, tmp_path / "submission.zip")
    assert report.names == ("agent.yaml", "prompts/system.md")


def test_書き出し先のフォルダが無ければ作る(tmp_path: Path) -> None:
    """dist/ が無い状態（リポジトリを取得した直後）でも zip を作れるようにする。"""
    out = tmp_path / "dist" / "nested" / "submission.zip"

    # 前提：書き出し先のフォルダはまだ無い。
    assert not out.parent.exists()
    assert write_zip({"agent.yaml": "name: a\n"}, out) == out
    assert out.is_file()


def test_元の辞書を書き換えない(tmp_path: Path) -> None:
    """同じ辞書から続けて zip を作ったときに、2つ目の中身が変わるのを防ぐ。"""
    files = {"prompts/system.md": "prompt\n", "agent.yaml": "name: a\n"}
    before = dict(files)

    build_zip(files, tmp_path / "submission.zip")

    assert files == before
    assert list(files) == list(before)


def test_直下にagent_yamlが無いzipは例外を送出する(tmp_path: Path) -> None:
    """コンペは agent.yaml を zip の直下に置くよう決めている。1階層下では読まれない。"""
    path = write_raw_zip(
        tmp_path / "submission.zip",
        {"bundle/agent.yaml": b"name: a\n", "bundle/prompts/system.md": b"p\n"},
    )

    # 前提：agent.yaml は zip の中にあるが、直下ではない。
    with zipfile.ZipFile(path) as archive:
        assert "bundle/agent.yaml" in archive.namelist()
    with pytest.raises(ArchiveError, match="agent.yaml"):
        inspect_zip(path)


def test_上の階層を指す名前を含むzipは例外を送出する(tmp_path: Path) -> None:
    """コンペは、../ で提出物の外を指すことを認めていない。"""
    path = write_raw_zip(
        tmp_path / "submission.zip",
        {"agent.yaml": b"name: a\n", "../outside.md": b"x\n"},
    )

    # 前提：名前は書いたまま zip に入っている（zipfile は書くときに名前を修正しない）。
    with zipfile.ZipFile(path) as archive:
        assert "../outside.md" in archive.namelist()
    with pytest.raises(ArchiveError, match="提出物の外"):
        inspect_zip(path)


def test_絶対パスの名前を含むzipは例外を送出する(tmp_path: Path) -> None:
    """展開する側の作り次第で、提出物の外にファイルが置かれるのを防ぐ。"""
    path = write_raw_zip(
        tmp_path / "submission.zip",
        {"agent.yaml": b"name: a\n", "/etc/outside.md": b"x\n"},
    )

    # 前提：名前は書いたまま zip に入っている。
    with zipfile.ZipFile(path) as archive:
        assert "/etc/outside.md" in archive.namelist()
    with pytest.raises(ArchiveError, match="提出物の外"):
        inspect_zip(path)


def test_大きさが上限を超えるzipは例外を送出し_上限ちょうどは通す(
    tmp_path: Path,
) -> None:
    """上限の境界で、通すか止めるかが1バイトずれる誤りを防ぐ。"""
    path = write_zip({"agent.yaml": "name: a\n"}, tmp_path / "submission.zip")
    size = path.stat().st_size

    assert inspect_zip(path, max_bytes=size).size_bytes == size
    with pytest.raises(ArchiveError, match="上限"):
        inspect_zip(path, max_bytes=size - 1)


def test_UTF8で読めないファイルを含むzipは例外を送出する(tmp_path: Path) -> None:
    """中身を読めないまま、ハッシュを求めずに通すのを防ぐ。"""
    path = write_raw_zip(tmp_path / "submission.zip", {"agent.yaml": b"name: \xff\n"})

    with pytest.raises(ArchiveError, match="UTF-8"):
        inspect_zip(path)


def test_CRCが合わない壊れたzipは例外を送出する(tmp_path: Path) -> None:
    """書いた後に中身が変わった zip（転送の途中で壊れたなど）を提出しない。"""
    path = write_raw_zip(
        tmp_path / "submission.zip",
        {"agent.yaml": b"name: original\n"},
        compression=zipfile.ZIP_STORED,
    )
    data = path.read_bytes()
    broken = data.replace(b"name: original", b"name: changed!")

    # 前提：中身のバイト列は実際に書き換わり、zip の大きさは変わらない。
    assert broken != data
    assert len(broken) == len(data)
    path.write_bytes(broken)
    with pytest.raises(ArchiveError, match="壊れ"):
        inspect_zip(path)


def test_zipでないファイルは例外を送出する(tmp_path: Path) -> None:
    """別のファイルを取り違えて渡したときに、zipfile の例外のまま止まらないようにする。"""
    path = tmp_path / "submission.zip"
    path.write_bytes(b"not a zip file\n")

    with pytest.raises(ArchiveError, match="zip"):
        inspect_zip(path)


def test_書いた中身が元の設定と違えば例外を送出する(tmp_path: Path) -> None:
    """名前が / で終わると、zip ではフォルダの項目になり、ファイルとしては入らない。

    書いた zip の中身が元の設定一式と一致しないことを、提出の前に見つける。
    """
    files = {"agent.yaml": "name: a\n", "adapters/": ""}
    out = tmp_path / "submission.zip"

    # 前提：書いた zip の中で、その名前はフォルダの項目になる。
    with zipfile.ZipFile(write_zip(files, tmp_path / "probe.zip")) as archive:
        assert archive.getinfo("adapters/").is_dir()
    with pytest.raises(ArchiveError, match="元の設定"):
        build_zip(files, out)


def test_スクリプトは版5の設定からzipを作りハッシュを表示する(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """スクリプトが部品を正しくつなぎ、版5と同じ中身かを表示することを確認する。"""
    out = tmp_path / "submission.zip"
    namespace = runpy.run_path(str(SCRIPT))

    namespace["main"](["--out", str(out)])

    printed = capsys.readouterr().out
    assert out.is_file()
    assert SUBMITTED_V5_SHA256 in printed
    assert "公開ノートの版5と同じ中身" in printed
    assert "公開ノートの版5から変えた中身" not in printed
