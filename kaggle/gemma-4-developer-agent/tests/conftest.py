"""テスト全体で使う偽の kaggle の CLI。

提出の手続きのテストは、kaggle の CLI にもネットワークにも接続しない。代わりに、
決まった表示を返す偽の実装（FakeKaggle）を、CLI を呼ぶ部品として渡す。接続すると、
テストが失敗したときの原因が、自分のコードの誤り・Kaggle の障害・Kaggle の表示の
変更の3つに増える。

偽の実装は、用意していない呼び出しを受けたら例外を送出する。送るはずのない提出の
コマンドが送られたことを、テストで見つけるためである。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

from gemma_4_developer_agent.submission.kaggle_cli import CliResult


class FakeKaggle:
    """決まった表示を返す KaggleRunner の偽の実装。

    Args:
        responses: 引数の列の先頭の部分 → 返す CliResult。呼ばれた引数の列の先頭が、
            どれかと要素ごとに一致したら、その CliResult を返す。

    Attributes:
        calls: 呼ばれた引数の列（呼ばれた順）。
        uploaded: 提出のコマンドの -f で渡されたファイルのバイト列（呼ばれた時点で読む）。
            送った zip と控えに残した zip が同じ中身かを確認するために使う。
    """

    def __init__(self, responses: Mapping[tuple[str, ...], CliResult]) -> None:
        self._responses = dict(responses)
        self.calls: list[tuple[str, ...]] = []
        self.uploaded: list[bytes] = []

    def __call__(self, *args: str) -> CliResult:
        self.calls.append(args)
        for prefix, result in self._responses.items():
            if args[: len(prefix)] == prefix:
                if args[:2] == ("competitions", "submit"):
                    self.uploaded.append(Path(args[args.index("-f") + 1]).read_bytes())
                return result
        raise AssertionError(f"用意していない呼び出し: kaggle {' '.join(args)}")


@pytest.fixture
def make_kaggle() -> Callable[[Mapping[tuple[str, ...], CliResult]], FakeKaggle]:
    """FakeKaggle を作る関数を返す。テストごとに返す表示を変えるため、関数で渡す。"""
    return FakeKaggle
