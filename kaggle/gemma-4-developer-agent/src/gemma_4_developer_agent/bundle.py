"""エージェントの設定一式（提出する zip の中身）の読み込み、中身のハッシュ、
版5に1行を追加した設定の作成。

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

RETRY_LINE: Final = (
    '- If `edit_file` or `write_file` returns "mandatory input parameters are not '
    'present", the call was split at a backtick or triple quotes inside a string '
    "argument, so sending the same call again will fail the same way. Send a new, "
    "shorter call instead; for `edit_file`, use an `old_string` of one to three "
    "lines that contains no backticks and no triple quotes."
)
"""版5の system.md に追加する1行（英語）。

ファイルを編集するツール（edit_file・write_file）の呼び出しが拒否されたときに、
同じ呼び出しを送り直さないよう、エージェントに指示する。google-adk は、必須の
引数が欠けた呼び出しを実行せずに、"... mandatory input parameters are not present"
で終わる文のエラーを返す。この1行は、その原因を文字列の引数の中のバッククォートか
三重引用符で呼び出しが分かれたことと書き、短い呼び出しを新しく送るよう求める。
Kaggle のコンペの掲示板に寄せられた報告を元に書いた。
"""

ANCHOR: Final = (
    "- For documentation code tasks (e.g. FastAPI), edit executable code under "
    "`docs_src/`.\n"
)
"""RETRY_LINE を追加する位置の目印。版5の system.md の「### 2.」の節の最後の行。"""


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


def with_retry_line(files: Mapping[str, str]) -> dict[str, str]:
    """prompts/system.md の目印の行の直後に RETRY_LINE を1行追加した設定一式を返す。

    Kaggle に提出した設定の1つは、版5の4ファイルのうち system.md にこの1行を追加した
    ものである。ほかの3ファイルは変えない。提出した設定をファイルとして置かずに関数で
    作るのは、版5と同じ中身の3ファイルが2か所に並ぶのを避け、版5から変えた所を
    この関数の1か所で読めるようにするためである。

    Args:
        files: 設定一式（read_bundle の返り値と同じ形）。書き換えない。

    Returns:
        新しい辞書。キーの並びは files と同じ。

    Raises:
        KeyError: prompts/system.md が無い。
        ValueError: system.md に目印の行（ANCHOR）がちょうど1つでない。目印が無い
            ときに別の位置へ追加したり、2つあるときに両方へ追加したりすると、提出した
            設定と違う中身になるので、追加せずに例外を送出する。
    """
    system = files["prompts/system.md"]
    count = system.count(ANCHOR)
    if count != 1:
        raise ValueError(f"system.md に目印の行がちょうど1つでない: {count} 個")
    changed = dict(files)
    changed["prompts/system.md"] = system.replace(ANCHOR, ANCHOR + RETRY_LINE + "\n")
    return changed


def _relative_name(folder: Path, path: Path) -> str:
    """zip の中のパスとして使う、フォルダからの相対パス（区切りは "/"）。"""
    return path.relative_to(folder).as_posix()
