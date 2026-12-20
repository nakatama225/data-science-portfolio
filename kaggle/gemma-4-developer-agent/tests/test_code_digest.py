"""`code_digest` のテスト。コードの構文木から求めるハッシュを検査する。

このハッシュは、Kaggle に送ったノートのコードと、部品から作り直したノートのコードが
同じかを確認するのに使う。守るものは2つある。

1. 説明（コメント・docstring・引数と返り値の型注釈）を書き直しても値が変わらないこと。
   変わると、説明を修正するたびに、送ったノートと一致しなくなる
2. 実行の結果に影響するもの（数値・文字列の定数・式）を1つでも変えたら値が変わること。
   変わらないと、送ったものと違うコードを作っても、一致と判定される
"""

from __future__ import annotations

import ast
import hashlib

import pytest

from gemma_4_developer_agent.code_digest import canonical, code_digest, notebook_code

SOURCE = '''\
"""拒否を数える。"""

LIMIT = 10


def count(entries, word):
    """entries の中で word を含むものを数える。"""
    total = 0
    for entry in entries:
        if word in entry:
            total += 1
    return min(total, LIMIT)


print("数えた:", count(["a", "b"], "a"))
'''
"""比べる元のコード。docstring・定数・関数・表示の文字列を1つずつ含む。"""


def changed_from(old: str, new: str) -> str:
    """SOURCE の old をちょうど1か所 new に置き換えたコードを返す。"""
    assert SOURCE.count(old) == 1
    return SOURCE.replace(old, new)


def test_コメントと空行を追加しても同じ値になる() -> None:
    """説明を書き足すたびに、送ったノートと一致しなくなるのを防ぐ。"""
    changed = (
        "# 先頭の説明\n\n"
        + changed_from("    total = 0\n", "    total = 0  # 数えた数\n\n")
        + "\n# 末尾の説明\n"
    )

    # 前提：文字列としては違うコードである。
    assert changed != SOURCE
    assert code_digest(changed) == code_digest(SOURCE)


def test_docstringを書き換えても同じ値になる() -> None:
    """docstring を書き直すたびに、送ったノートと一致しなくなるのを防ぐ。"""
    changed = changed_from('"""拒否を数える。"""', '"""Count rejections."""')
    changed = changed.replace(
        '"""entries の中で word を含むものを数える。"""',
        '"""Count the entries that contain word."""',
    )

    # 前提：2つの docstring は、どちらも書き換わっている。
    assert "拒否を数える" not in changed
    assert "含むものを数える" not in changed
    assert code_digest(changed) == code_digest(SOURCE)


def test_途中に置いた文字列の文を追加しても同じ値になる() -> None:
    """モジュールの本文をセルの途中に貼ったときに、その docstring で値が変わるのを防ぐ。

    手元評価のノートは、数え方のモジュールの本文を設定のセルの途中に貼る。そのモジュールの
    docstring は、セルの先頭ではなく途中の文字列の文になる。
    """
    changed = changed_from("LIMIT = 10\n", 'LIMIT = 10\n"""ここから貼った本文。"""\n')
    changed = changed.replace(
        "    total = 0\n", "    total = 0\n    '''途中の説明。'''\n"
    )

    # 前提：足した2つの文字列の文は、モジュールと関数の先頭ではない。
    assert changed.index("ここから貼った本文") > changed.index("LIMIT = 10")
    assert changed.index("途中の説明") > changed.index("total = 0")
    assert code_digest(changed) == code_digest(SOURCE)
    # 対照：文字列でない式の文（数値）は除かないので、値が変わる。
    numeric = changed_from("LIMIT = 10\n", "LIMIT = 10\n10\n")
    assert code_digest(numeric) != code_digest(SOURCE)
    # 対照：f 文字列の文は、実行すると埋め込んだ式が評価されるので除かず、値が変わる。
    formatted = changed_from("LIMIT = 10\n", 'LIMIT = 10\nf"{print(LIMIT)}"\n')
    assert code_digest(formatted) != code_digest(SOURCE)


def test_引数と返り値の型注釈を追加しても同じ値になる() -> None:
    """部品に型注釈を足したときに、送ったノートと一致しなくなるのを防ぐ。"""
    changed = changed_from(
        "def count(entries, word):",
        "def count(entries: list[str], word: str) -> int:",
    )
    plain = "async def fetch(url):\n    return url\n"
    annotated = "async def fetch(url: str) -> str:\n    return url\n"

    assert code_digest(changed) == code_digest(SOURCE)
    # async def の関数も、引数と返り値の型注釈を除く。
    assert code_digest(annotated) == code_digest(plain)


def test_数値を1つ変えると値が変わる() -> None:
    """何を渡しても同じ値を返す誤りで、違うコードを一致とみなすのを防ぐ。"""
    changed = changed_from("LIMIT = 10", "LIMIT = 11")

    assert code_digest(changed) != code_digest(SOURCE)


def test_文字列の定数を1つ変えると値が変わる() -> None:
    """文字列をすべて説明とみなして除き、表示や比較に使う文字列の違いを見逃すのを防ぐ。"""
    shown = changed_from('"数えた:"', '"数えた数:"')
    searched = changed_from('["a", "b"], "a"', '["a", "b"], "b"')

    assert code_digest(shown) != code_digest(SOURCE)
    assert code_digest(searched) != code_digest(SOURCE)


def test_変数の型注釈は除かないので_追加すると値が変わる() -> None:
    """除くのは引数と返り値の型注釈だけであることを記録する。

    変数の型注釈を書いた代入は、注釈の無い代入と構文木の形が違う。
    """
    changed = changed_from("LIMIT = 10", "LIMIT: int = 10")

    assert code_digest(changed) != code_digest(SOURCE)


def test_値が偽になる定数も_互いに違う値になる() -> None:
    """0・None・空の文字列・False・0.0 を同じコードとみなすのを防ぐ。

    値が偽になる定数の欄を、None や空の並びと同じく省くと、この5つが同じ値になり、
    送ったノートと違うコードを一致とみなす。
    """
    sources = ["x = 0", "x = None", 'x = ""', "x = False", "x = 0.0"]

    assert len(sources) == 5
    assert len({code_digest(source) for source in sources}) == 5


def test_値は_欄の名前と値を並べた入れ子の組のreprのsha256である() -> None:
    """Python の版によって値が変わるのを防ぐ。

    期待値は、x = 1 の構文木を入れ子の組として直接書き、その repr から求めた。値が None か
    空の並びの欄（Assign の type_comment、Constant の kind、Module の type_ignores）は
    書かない。版によって有無が変わる欄だからである。
    """
    store = ("Name", (("id", "x"), ("ctx", ("Store", ()))))
    one = ("Constant", (("value", 1),))
    assign = ("Assign", (("targets", (store,)), ("value", one)))
    tree = ("Module", (("body", (assign,)),))
    expected = hashlib.sha256(repr(tree).encode("utf-8")).hexdigest()

    assert canonical(ast.parse("x = 1")) == tree
    assert code_digest('"""説明。"""\nx = 1  # 説明\n') == expected
    # 対照：値が違えば一致しない。
    assert code_digest("x = 2") != expected


class ImportWithLazyField(ast.Import):
    """Python 3.15 の import の文と同じく、is_lazy の欄を持つ節。

    3.14 までの版でも、3.15 の構文木の形を作って検査するために使う。
    """

    _fields = ("names", "is_lazy")


def test_新しい版で追加された欄は_既定値なら省く() -> None:
    """Python 3.15 で import の文に追加された欄によって、値が変わるのを防ぐ。

    3.15 では、普通の import の文の節に is_lazy=0 の欄が付く。3.14 までは、この欄が無い。
    """
    alias = ast.alias(name="json")
    usual = ImportWithLazyField(names=[alias], is_lazy=0)
    lazy = ImportWithLazyField(names=[alias], is_lazy=1)
    names = ("names", (("alias", (("name", "json"),)),))

    assert canonical(usual) == ("ImportWithLazyField", (names,))
    # 対照：既定値でなければ、欄を残す。
    assert canonical(lazy) == ("ImportWithLazyField", (names, ("is_lazy", 1)))


def test_コードのセルだけを上から空行を挟んでつなぐ() -> None:
    """説明のセルをコードとして混ぜたり、セルの順を変えたりするのを防ぐ。"""
    notebook = {
        "cells": [
            {"cell_type": "markdown", "source": "# 説明\n"},
            {"cell_type": "code", "source": ["a = 1\n", "b = 2"]},
            {"cell_type": "markdown", "source": ["x = 3"]},
            {"cell_type": "code", "source": "print(a + b)"},
        ]
    }

    # 前提：説明のセルの1つは、Python のコードとしても読める。
    ast.parse("x = 3")
    assert notebook_code(notebook) == "a = 1\nb = 2\n\nprint(a + b)"


def test_Pythonとして読めないコードは例外を送出する() -> None:
    """読めないコードを空のコードとして扱い、空どうしで一致とみなすのを防ぐ。"""
    with pytest.raises(SyntaxError):
        code_digest("def broken(:\n")
