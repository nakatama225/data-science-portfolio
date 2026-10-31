"""提出の記録の表（Markdown）の読み書き。

提出ごとに1行を追加し、採点が終わったらその提出の行に点やメモを書く。記録は人が読む
ファイルなので Markdown の表にし、書式（列の並び）はこのモジュールで決める。
書式をコードに持たせておくと、表の読み書きをテストで確認できる。

どの関数も、渡された文字列から新しい文字列を作って返し、ファイルには書かない。
ファイルへの書き込みは呼ぶ側の1か所にまとめ、途中で失敗したときに記録が半端に
書き換わるのを防ぐ。
"""

from __future__ import annotations

from typing import Final, NamedTuple


class LogRow(NamedTuple):
    """記録の表の1行。値はすべて表に書いた文字列のまま持つ。"""

    number: str
    """記録の中の通し番号（1から）。"""

    date: str
    """提出した日（UTC、YYYY-MM-DD）。"""

    sha8: str
    """提出した設定一式の files_sha256 の先頭8桁。"""

    change: str
    """変更点（提出のときに付けた説明の文）。"""

    score: str
    """公開スコア。採点が終わるまでは空。"""

    correct: str
    """正解数。公開スコアから求める部品はまだ無いので、いまは空のままになる。"""

    ref: str
    """kaggle の CLI が表示した提出の番号。"""

    memo: str
    """メモ。採点エラーの理由などを書く。"""


COLUMNS: Final = (
    "#",
    "提出日（UTC）",
    "設定のハッシュ（先頭8桁）",
    "変更点",
    "公開スコア",
    "正解数",
    "提出の番号",
    "メモ",
)
"""表の見出し。LogRow の項目と同じ順に並べる。"""

HEADER_LINE: Final = "| " + " | ".join(COLUMNS) + " |"
SEPARATOR_LINE: Final = "|" + "---|" * len(COLUMNS)


def new_log() -> str:
    """空の記録の表（見出しの行と区切りの行だけ）を返す。"""
    return f"{HEADER_LINE}\n{SEPARATOR_LINE}\n"


def rows(text: str) -> list[LogRow]:
    """記録の表の行を読む。見出しの行と区切りの行は行として数えない。

    縦棒（|）で始まる行を表の行とみなし、それ以外の行（題や注記）は読み飛ばす。

    Raises:
        ValueError: 表の最初の2行が、見出しの行と区切りの行でない。または、列の数が
            合わない行がある。読み飛ばすと、行の数から付ける番号がずれるので、
            例外にする。
    """
    lines = _table_lines(text)
    if lines[:2] != [HEADER_LINE, SEPARATOR_LINE]:
        raise ValueError("記録の表の見出しの行と区切りの行が、この部品の列と一致しない")
    return [_parse(line) for line in lines[2:]]


def append_row(text: str, *, date: str, sha8: str, change: str, ref: str) -> str:
    """記録の表の最後に、提出1件の行を追加する。

    Args:
        text: 記録の表の文字列。
        date: 提出した日（UTC）。
        sha8: 提出した設定一式の files_sha256 の先頭8桁。
        change: 変更点。縦棒（|）は表の区切りと混ざるので、斜線（/）に置き換える。
        ref: kaggle の CLI が表示した提出の番号。

    Returns:
        行を追加した記録の表。番号は、いまある行の数に1を加えた値にする。点・正解数・
        メモの列は空にし、採点が終わったら fill_row で書く。
    """
    number = len(rows(text)) + 1
    row = LogRow(str(number), date, sha8, _cell(change), "", "", ref, "")
    body = text.rstrip("\n")
    return f"{body}\n{_format(row)}\n"


def fill_row(
    text: str, ref: str, *, score: str = "", correct: str = "", memo: str = ""
) -> str:
    """提出の番号が ref の行に、点・正解数・メモを書く。

    空の値を渡した列は、書いてある値を残す。点を書いた後にメモだけを書くときに、
    先に書いた点を消さないためである。メモの縦棒（|）は斜線（/）に置き換える。

    Returns:
        書き換えた記録の表。表の外の行と、ほかの提出の行はそのまま残す。

    Raises:
        ValueError: 表の書式が違う（rows と同じ）。または、ref の行が無い。
    """
    rows(text)
    lines = text.splitlines()
    found = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("|") or stripped in (HEADER_LINE, SEPARATOR_LINE):
            continue
        row = _parse(stripped)
        if row.ref != ref:
            continue
        filled = row._replace(
            score=score or row.score,
            correct=correct or row.correct,
            memo=_cell(memo) or row.memo,
        )
        lines[index] = _format(filled)
        found = True
    if not found:
        raise ValueError(f"記録に提出の番号 {ref} の行が無い")
    return "\n".join(lines) + "\n"


def _table_lines(text: str) -> list[str]:
    """縦棒で始まる行（前後の空白を除いたもの）を、出てくる順に返す。"""
    stripped = (line.strip() for line in text.splitlines())
    return [line for line in stripped if line.startswith("|")]


def _parse(line: str) -> LogRow:
    """表の1行を LogRow に読む。列の数が合わなければ ValueError。

    行の両端の縦棒を1つずつ外してから区切る。最後の列が空で、行の終わりが「||」と
    詰めて書かれていても、列の数を数え誤らないようにするためである。
    """
    cells = [cell.strip() for cell in line[1:-1].split("|")]
    if not line.endswith("|") or len(cells) != len(COLUMNS):
        raise ValueError(f"記録の表に、列の数が合わない行がある: {line}")
    return LogRow(*cells)


def _format(row: LogRow) -> str:
    """LogRow を表の1行に書く。空の列は「|  |」になる。"""
    return "| " + " | ".join(row) + " |"


def _cell(value: str) -> str:
    """表の区切りと混ざる縦棒を斜線に置き換える。"""
    return value.replace("|", "/")
