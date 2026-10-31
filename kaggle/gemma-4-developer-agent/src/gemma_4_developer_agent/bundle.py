"""エージェントの設定一式（提出する zip の中身）の読み込みと、中身のハッシュ。

設定一式は「zip の中のパス → ファイルの本文」の辞書で扱う。ファイルのまま扱わずに辞書に
するのは、公開ノートの設定と、それに手を加えた設定を、同じ形で比べたり zip にしたり
するためである。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Final

V5_FILES_SHA256: Final = (
    "c9829b6ac7093a028a7001fe180a41c6d0dd24beb04b7edfeb75575c55003364"
)
"""公開ノート「Gemma 4 Agent: Budget-Fit Single Agent」の版5の
設定4ファイルの files_sha256。

upstream/budget-fit-single-agent-v5/ の控えから求めた値と、版5をそのまま
zip にして提出したときの zip の中身から求めた値が、どちらもこの値になる。
設定が版5のままかどうかを、この値と比べて判定する。
"""

SKIPPED_NAMES: Final = frozenset({".DS_Store"})
"""設定一式に入れないファイルの名前。

`.DS_Store` は macOS の Finder がフォルダを開くと作るファイルで、
エージェントの設定ではない。
"""


def read_bundle(folder: Path) -> dict[str, str]:
    """フォルダの中のファイルを、設定一式の辞書として読む。

    Args:
        folder: 設定一式を置いたフォルダ。直下に agent.yaml を置く形を想定する。

    Returns:
        フォルダからの相対パス（区切りは "/"）→ ファイルの本文の辞書。本文は UTF-8 の
        文字列として読むので、改行の CRLF は LF になる。キーはパスの順に並べる。
        zip に書く順をこの順にして、同じ設定から作った zip の中の並びを毎回同じにする
        ためである。

    Raises:
        FileNotFoundError: folder がフォルダでない。パスの書き誤りで空の設定一式を
            作らないため、空の辞書を返さずに例外にする。
        ValueError: シンボリックリンクがある。コンペの規則は、提出物の外をシンボリック
            リンクで指すことを認めていない。リンク先を読んで中身を入れると、手元の設定と
            提出物が一致しなくなるので、読まずに例外にする。
        UnicodeDecodeError: UTF-8 で読めないファイルがある。読めない字を置き換えると
            別の中身の設定になるので、そのまま送出する。
    """
    if not folder.is_dir():
        raise FileNotFoundError(f"設定一式のフォルダが無い: {folder}")

    entries = sorted(folder.rglob("*"), key=lambda path: _relative_name(folder, path))
    links = [_relative_name(folder, path) for path in entries if path.is_symlink()]
    if links:
        raise ValueError(f"設定一式の中にシンボリックリンクがある: {', '.join(links)}")

    return {
        _relative_name(folder, path): path.read_text(encoding="utf-8")
        for path in entries
        if path.is_file() and path.name not in SKIPPED_NAMES
    }


def files_sha256(files: Mapping[str, str]) -> str:
    """設定一式の中身のハッシュ（files_sha256）を求める。

    辞書を JSON の文字列にし（キーはパスの順。そのほかは json.dumps の既定のまま）、
    そのバイト列の sha256 を16進の文字列で返す。公開ノート「Gemma 4 public submissions
    census」と同じ求め方なので、公開されている設定と値で比べられる。zip のファイルの
    sha256 にしないのは、zip には書いた時刻が入り、中身が同じでも値が変わるためである。

    Args:
        files: パス → 本文の辞書（read_bundle の返り値と同じ形）。

    Returns:
        64桁の16進の文字列。
    """
    text = json.dumps(dict(files), sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _relative_name(folder: Path, path: Path) -> str:
    """zip の中のパスとして使う、フォルダからの相対パス（区切りは "/"）。"""
    return path.relative_to(folder).as_posix()
