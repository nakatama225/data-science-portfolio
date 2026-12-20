"""`submission.log_table` のテスト。提出の記録の表（Markdown）の読み書きを確認する。

守るものは3つある。

1. 行を追加すると番号が1から順に付き、点を書くと、その提出の番号の行だけが変わること
2. 表を壊す文字（縦棒）を、変更点とメモに入れても表が壊れないこと
3. 見出しの違う表、列の数が合わない行、記録に無い提出の番号を、黙って読み飛ばさずに
   例外を送出すること

期待する表の文字列は、実装の関数を使わずにテストの中に直接書いた。
"""

from __future__ import annotations

import pytest

from gemma_4_developer_agent.submission.log_table import (
    COLUMNS,
    LogRow,
    append_row,
    fill_row,
    new_log,
    rows,
)

HEADER = (
    "| # | 提出日（UTC） | 設定のハッシュ（先頭8桁） | 変更点 | 公開スコア | 正解数 "
    "| 提出の番号 | メモ |\n"
    "|---|---|---|---|---|---|---|---|\n"
)
"""空の記録の表。見出しの行と区切りの行だけを持つ。"""

# 提出の番号と点は架空の値である。
ROW_1 = "| 1 | 2026-10-01 | c9829b6a | 変更点 A |  |  | 51234567 |  |\n"
ROW_2 = "| 2 | 2026-10-02 | 0123abcd | 変更点 B / 区切り |  |  | 51234999 |  |\n"


def two_rows() -> str:
    """2行を追加した記録。行を追加する関数（append_row）で作る。"""
    text = append_row(
        new_log(), date="2026-10-01", sha8="c9829b6a", change="変更点 A", ref="51234567"
    )
    return append_row(
        text,
        date="2026-10-02",
        sha8="0123abcd",
        change="変更点 B | 区切り",
        ref="51234999",
    )


def test_空の記録は見出しと区切りの行だけで_行は0件() -> None:
    """記録の書式が変わると、前に作った記録を読めなくなる。書式を固定する。"""
    assert len(COLUMNS) == len(LogRow._fields) == 8
    assert new_log() == HEADER
    assert rows(new_log()) == []


def test_行を追加すると番号が1から順に付き_点とメモの列は空のまま() -> None:
    """番号の付け誤り（0から、見出しを数える）と、列の位置のずれを防ぐ。"""
    text = two_rows()

    assert text == HEADER + ROW_1 + ROW_2
    assert [row.number for row in rows(text)] == ["1", "2"]
    assert rows(text)[0] == LogRow(
        number="1",
        date="2026-10-01",
        sha8="c9829b6a",
        change="変更点 A",
        score="",
        correct="",
        ref="51234567",
        memo="",
    )


def test_変更点の縦棒は表を壊さないよう斜線に置き換える() -> None:
    """縦棒は Markdown の表の区切りなので、そのまま入れると列の数が変わる。"""
    change = "変更点 B | 区切り"

    # 前提：変更点の文に縦棒が入っている。
    assert "|" in change
    text = two_rows()
    assert rows(text)[1].change == "変更点 B / 区切り"
    assert len(rows(text)) == 2


def test_提出の番号の行だけに点を書き_ほかの行は変えない() -> None:
    """採点の結果を、別の提出の行に書くのを防ぐ。"""
    filled = fill_row(two_rows(), "51234567", score="0.5")

    assert rows(filled)[0].score == "0.5"
    assert filled.splitlines()[3] == ROW_2.rstrip("\n")
    # 対照：書く前の行とは違う。
    assert filled.splitlines()[2] != ROW_1.rstrip("\n")


def test_空の値を渡した列は_書いてある値を消さない() -> None:
    """メモだけを書くときに、先に書いた点が消えるのを防ぐ。"""
    text = fill_row(two_rows(), "51234567", score="0.5", correct="29")

    filled = fill_row(text, "51234567", memo="メモ")

    assert rows(filled)[0].score == "0.5"
    assert rows(filled)[0].correct == "29"
    assert rows(filled)[0].memo == "メモ"


def test_メモの縦棒も斜線に置き換える() -> None:
    """採点エラーの理由のように、外から来た文をメモに書いても表が壊れないようにする。"""
    filled = fill_row(two_rows(), "51234999", memo="理由 | 詳細")

    assert rows(filled)[1].memo == "理由 / 詳細"


def test_記録に無い提出の番号は例外を送出する() -> None:
    """番号の書き誤りで、採点の結果をどこにも書かずに終わるのを防ぐ。"""
    with pytest.raises(ValueError, match="999"):
        fill_row(two_rows(), "999", score="0.5")


def test_表の外の行はそのまま残す() -> None:
    """記録のファイルに書いた題や注記を、行を追加するときや点を書くときに消さない。"""
    preface = "# 提出の記録\n\n注記の行\n\n"
    text = append_row(
        preface + HEADER, date="2026-10-01", sha8="c9829b6a", change="A", ref="51234567"
    )

    filled = fill_row(text, "51234567", score="0.5")

    assert filled.startswith(preface + HEADER)
    assert rows(filled)[0].score == "0.5"


def test_列の数が合わない行があれば例外を送出する() -> None:
    """壊れた行を読み飛ばすと、行の数から付ける番号がずれる。"""
    broken = HEADER + "| 1 | 2026-10-01 | c9829b6a | 変更点 A |  | 51234567 |  |\n"

    # 前提：壊れた行の列は7つで、表の列は8つである。
    assert broken.splitlines()[2].count("|") - 1 == 7
    with pytest.raises(ValueError, match="列の数"):
        rows(broken)
    with pytest.raises(ValueError, match="列の数"):
        append_row(broken, date="2026-10-02", sha8="c9829b6a", change="B", ref="1")


def test_最後の列が空で縦棒が詰まった行も8列として読む() -> None:
    """記録を直接編集して空白が消えた行を、列の数が合わない行と取り違えない。"""
    packed = HEADER + "| 1 | 2026-10-01 | c9829b6a | 変更点 A |  |  | 51234567 ||\n"

    # 前提：行の終わりに、空白を挟まない縦棒が2つ続く。
    assert packed.endswith("||\n")
    assert rows(packed)[0].ref == "51234567"
    assert rows(packed)[0].memo == ""


def test_見出しの行が無い表は例外を送出する() -> None:
    """書式の違う表を、提出の記録として読み書きするのを防ぐ。"""
    without_header = ROW_1

    with pytest.raises(ValueError, match="見出し"):
        rows(without_header)
    # 点を書く関数も、見出しの無い表には書かない（行そのものは見つかる表である）。
    with pytest.raises(ValueError, match="見出し"):
        fill_row(without_header, "51234567", score="0.5")
    # 対照：見出しと区切りの行があれば読める。
    assert len(rows(HEADER + ROW_1)) == 1
