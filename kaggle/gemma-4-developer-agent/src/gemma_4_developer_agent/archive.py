"""提出用の zip（submission.zip）の作成と検査。

zip を書くこと（write_zip）と、書いた zip を検査すること（inspect_zip）を分けている。
検査は、自分で作った zip だけでなく、ほかの方法で作った zip にも同じようにかけたいので、
書く処理から切り離して単独で呼べるようにした。build_zip は両方を続けて呼び、
書いた zip の中身が元の設定一式と同じことも確認する。
"""

from __future__ import annotations

import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from gemma_4_developer_agent.bundle import files_sha256

MAX_BYTES: Final = 20480 * 1024 * 1024
"""zip の大きさの上限（20480 MiB）。

モデルの重みを丸ごと入れるなどして大きすぎる zip を作ったときに、
提出の前に気づくための値。
"""

ROOT_CONFIG: Final = "agent.yaml"
"""zip の直下に必ず置くファイル。

コンペの決まりで、採点の側はこのファイルから設定を読む。
"""


class ArchiveError(ValueError):
    """提出用の zip が、作り方か中身の点で提出できない状態にある。

    zipfile の例外や UnicodeDecodeError をこの1つにまとめ、呼ぶ側が「提出できない zip」
    として1か所で扱えるようにしている。
    """


@dataclass(frozen=True)
class ZipReport:
    """検査に通った zip の要約。

    Attributes:
        path: zip のパス。
        size_bytes: zip のファイルの大きさ（バイト）。
        names: zip の中の名前（zip に書かれた順）。
        files_sha256: zip の中のファイルから求めた設定一式のハッシュ。
    """

    path: Path
    size_bytes: int
    names: tuple[str, ...]
    files_sha256: str


def write_zip(files: Mapping[str, str], path: Path) -> Path:
    """設定一式を zip に書く。

    Args:
        files: パス → 本文の辞書（bundle.read_bundle の返り値と同じ形）。書き換えない。
        path: 書き出す zip のパス。親のフォルダが無ければ作る。

    Returns:
        書いた zip のパス（path と同じ）。

    名前はパスの順に書く。辞書に入れた順で並びが変わらないようにするためである。
    検査はしないので、提出する zip は build_zip で作る。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.writestr(name, files[name])
    return path


def inspect_zip(path: Path, *, max_bytes: int = MAX_BYTES) -> ZipReport:
    """zip が提出できる形かを検査し、要約を返す。

    見るのは、大きさの上限・zip として読めるか・中身の CRC・直下の agent.yaml・
    提出物の外を指す名前（絶対パスと ..）・UTF-8 で読めるか、である。大きさは中身を読む
    前に見る。大きすぎる zip の中身を全部読んでから止めるのを避けるためである。

    Args:
        path: 検査する zip のパス。
        max_bytes: 大きさの上限（バイト）。テストで境界を確認するために引数にしている。

    Returns:
        ZipReport。files_sha256 は、zip の中のファイル（フォルダの項目を除く）から
        求める。

    Raises:
        ArchiveError: 上のどれかに当たる。
    """
    size = path.stat().st_size
    if size > max_bytes:
        raise ArchiveError(f"zip の大きさが上限を超える: {size} / {max_bytes} バイト")

    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as error:
        raise ArchiveError(f"zip として読めない: {path}") from error

    with archive:
        broken = archive.testzip()
        if broken is not None:
            raise ArchiveError(f"zip の中身が壊れている（CRC が合わない）: {broken}")

        names = archive.namelist()
        if ROOT_CONFIG not in names:
            raise ArchiveError(f"zip の直下に {ROOT_CONFIG} が無い")
        outside = [name for name in names if _points_outside(name)]
        if outside:
            raise ArchiveError(f"提出物の外を指す名前がある: {', '.join(outside)}")

        members = {}
        for info in archive.infolist():
            if info.is_dir():
                continue
            try:
                members[info.filename] = archive.read(info).decode("utf-8")
            except UnicodeDecodeError as error:
                message = f"UTF-8 で読めないファイルがある: {info.filename}"
                raise ArchiveError(message) from error

    return ZipReport(
        path=path,
        size_bytes=size,
        names=tuple(names),
        files_sha256=files_sha256(members),
    )


def build_zip(
    files: Mapping[str, str], path: Path, *, max_bytes: int = MAX_BYTES
) -> ZipReport:
    """設定一式を zip に書き、検査し、中身が元の設定一式と同じことを確認する。

    Args:
        files: パス → 本文の辞書。書き換えない。
        path: 書き出す zip のパス。
        max_bytes: 大きさの上限（バイト）。

    Returns:
        書いた zip の ZipReport。

    Raises:
        ArchiveError: 検査に通らない、または zip の中身が元の設定一式と違う。
            名前が / で終わる項目はフォルダとして書かれ、ファイルとしては入らないので、
            ここで違いとして見つかる。
    """
    report = inspect_zip(write_zip(files, path), max_bytes=max_bytes)
    expected = files_sha256(files)
    if report.files_sha256 != expected:
        raise ArchiveError(
            "zip の中身が元の設定と違う: "
            f"zip {report.files_sha256} / 元の設定 {expected}"
        )
    return report


def _points_outside(name: str) -> bool:
    """zip の中の名前が、展開した先のフォルダの外を指しうるか。"""
    return name.startswith("/") or ".." in PurePosixPath(name).parts
