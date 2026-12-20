"""コードの構文木から、説明の書き方によらないハッシュを求める。

Kaggle に送ったノートは、このリポジトリには置かず、`src/` の部品から作り直す。作り直した
ノートのコードが、送ったノートのコードと同じかを確認するために、この値を使う。

部品では、送ったノートのコメントと docstring を書き直したので、ファイルのバイト列では
比べられない。そこで、実行の結果に影響しないものを除いた構文木（abstract syntax tree）を
比べる。除くのは次の3つである。

- コメント・空行・改行の位置：もともと構文木に現れない
- 式の文として置いた文字列（docstring を含む）：置いても実行の結果は変わらない
- 関数の引数と返り値の型注釈：実行のときに検査されない

変数の型注釈（`x: int = 1`）は除かない。注釈の無い代入と構文木の形が違うためで、
比べる2つのコードの片方だけに書くと値が変わる。文字列の定数（代入した文字列や、表示する
文字列）も除かない。実行の結果に影響するためである。
"""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Mapping
from typing import Any, Final

ADDED_FIELD_DEFAULTS: Final = {"is_lazy": 0}
"""新しい版の Python で節に追加された欄と、その欄の既定値。

Python 3.15 で、import の文の節（Import・ImportFrom）に、遅延読み込み（lazy import）
かどうかを表す欄 is_lazy が追加された。普通の import では 0 で、3.14 までの構文木には
この欄が無い。既定値のときは欄を省き、版によらず同じ値にする。
"""


def code_digest(source: str) -> str:
    """コードの構文木から、説明の書き方によらない sha256 を求める。

    Args:
        source: Python のコード。

    Returns:
        64桁の16進の文字列。式の文として置いた文字列と、関数の引数と返り値の型注釈を
        除いた構文木を canonical で入れ子の組にし、その repr を UTF-8 にしたバイト列の
        sha256 である。

    Raises:
        SyntaxError: source が Python のコードとして読めない。
    """
    tree = _DropNonRuntime().visit(ast.parse(source))
    return hashlib.sha256(repr(canonical(tree)).encode("utf-8")).hexdigest()


def canonical(node: object) -> object:
    """構文木を、Python の版で変わらない入れ子の組（tuple）にする。

    ast.dump の出力は Python の版で変わる（3.13 から、値が None や空の欄を省く）。
    版で欄が増えることもある（3.12 で関数とクラスに type_params が、3.15 で import の
    文に is_lazy が増えた）。そこで、値が None か空の並びの欄と、ADDED_FIELD_DEFAULTS の
    欄が既定値のときを省き、残りの欄を名前と一緒に並べる。行と列の位置は `_fields` に
    含まれないので、比べる対象にならない。Python 3.11〜3.15 で同じ値になることを
    確認した。

    Args:
        node: 構文木の節（ast.AST）、その並び（list）、または欄の値（文字列や数など）。

    Returns:
        節は（節の型の名前, ((欄の名前, 欄の値), ...)）の組、並びは要素の組、
        それ以外は node そのもの。
    """
    if isinstance(node, ast.AST):
        fields = []
        for name in node._fields:
            value = getattr(node, name, None)
            if value is None or value == []:
                continue
            if name in ADDED_FIELD_DEFAULTS and value == ADDED_FIELD_DEFAULTS[name]:
                continue
            fields.append((name, canonical(value)))
        return (type(node).__name__, tuple(fields))
    if isinstance(node, list):
        return tuple(canonical(item) for item in node)
    return node


def notebook_code(notebook: Mapping[str, Any]) -> str:
    """ノートのコードのセルを、上から順に空行を1行挟んでつなぐ。

    説明のセル（markdown）は入れない。セルの本文は、文字列でも文字列の並びでもよい
    （ノートの形式はどちらも認めている）。セルの間に空行を挟むのは、前のセルの最後の行と
    次のセルの最初の行がつながって、別のコードとして読まれるのを防ぐためである。

    Args:
        notebook: ノートを JSON として読んだ辞書。書き換えない。

    Returns:
        つないだコード。
    """
    return "\n\n".join(
        "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    )


class _DropNonRuntime(ast.NodeTransformer):
    """構文木から、式の文として置いた文字列と、引数と返り値の型注釈を除く。

    文字列の文は、モジュールや関数の先頭（docstring）だけでなく、途中に置いたものも除く。
    手元評価のノートでは、モジュールの本文をセルの途中に貼るので、そのモジュールの
    docstring がセルの途中に来るためである。
    """

    def generic_visit(self, node: ast.AST) -> ast.AST:
        super().generic_visit(node)
        for name, value in ast.iter_fields(node):
            if isinstance(value, list):
                setattr(node, name, [item for item in value if not _is_text(item)])
        return node

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = None
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        node.returns = None
        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        node.returns = None
        return self.generic_visit(node)


def _is_text(node: object) -> bool:
    """式の文として置いた文字列（docstring を含む）かどうか。"""
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )
