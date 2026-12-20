"""`local_eval.trace_stats` のテスト。手元評価の1回分の記録から、拒否された呼び出しと
編集の回数を数える関数を検査する。

数え方を誤ると、2つの設定を比べる値（拒否の回数）がずれる。期待値は、テストの中に置いた
短い記録を手計算で数えた値で、数え方はそれぞれのテストの docstring に書いた。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gemma_4_developer_agent.bundle import RETRY_LINE
from gemma_4_developer_agent.local_eval.trace_stats import (
    REJECTED,
    count_in_file,
    trace_stats,
)

REJECTION = (
    "Invoking `edit_file()` failed as the following mandatory input parameters "
    "are not present:\nold_string\n"
    "You could retry calling this tool, but it is IMPORTANT for you to provide "
    "all the mandatory parameters."
)
"""google-adk が、必須の引数が欠けた edit_file の呼び出しに返すエラーの文。"""

EMPTY = {
    "rejected": 0,
    "max_reject_streak": 0,
    "resent_same": 0,
    "edit_calls": 0,
    "first_edit_call": None,
}


@dataclass
class Entry:
    """記録の1件。採点の部品の記録（SessionTrace の entries）と同じ属性の名前にした。"""

    event_type: str
    tool_name: str = ""
    tool_args: dict[str, Any] | None = None
    tool_result: str = ""


def call(name: str, args: dict[str, Any]) -> Entry:
    return Entry("tool_call", name, args)


def response(name: str, result: str) -> Entry:
    return Entry("tool_response", name, tool_result=result)


def rejected(name: str = "edit_file") -> Entry:
    return response(name, json.dumps({"error": REJECTION}))


def ok(name: str) -> Entry:
    return response(name, '{"status": "ok"}')


def test_拒否の回数と連続の最大と直後の同じ呼び出しの送り直しを数える() -> None:
    """拒否の数え誤りを防ぐ。

    手計算で数えた値：呼び出しは read_file・edit_file・edit_file・edit_file の4回で、
    2番目と3番目が拒否された（拒否2回、連続の最大2）。3番目は、拒否された2番目と同じ
    引数の呼び出しなので、送り直しは1回。4番目は3番目と引数が違うので数えない。
    編集の呼び出しは3回で、最初は2番目の呼び出しである。
    """
    missing = {"path": "a.py", "new_string": "x"}
    entries = [
        Entry("thinking"),
        call("read_file", {"path": "a.py"}),
        ok("read_file"),
        call("edit_file", missing),
        rejected(),
        call("edit_file", missing),
        rejected(),
        call("edit_file", {"path": "a.py", "old_string": "y", "new_string": "x"}),
        ok("edit_file"),
    ]

    # 前提：数えるのに使う文字列は、google-adk のエラーの文に含まれる。
    assert REJECTED in REJECTION
    assert trace_stats(entries) == {
        "rejected": 2,
        "max_reject_streak": 2,
        "resent_same": 1,
        "edit_calls": 3,
        "first_edit_call": 2,
    }


def test_連続の最大は_拒否でない返り値を挟むと数え直す() -> None:
    """拒否の合計を連続の最大として返す誤りを防ぐ。

    手計算で数えた値：返り値は 拒否・成功・拒否・拒否 の順で、拒否は3回、連続の最大は2回。
    """
    entries = [
        call("edit_file", {"path": "a.py"}),
        rejected(),
        call("read_file", {"path": "a.py"}),
        ok("read_file"),
        call("write_file", {"path": "b.py"}),
        rejected("write_file"),
        call("edit_file", {"path": "c.py"}),
        rejected(),
    ]

    stats = trace_stats(entries)

    assert (stats["rejected"], stats["max_reject_streak"]) == (3, 2)
    # 拒否の直後の呼び出しは、どれも前の呼び出しとツールか引数が違うので、送り直しではない。
    assert stats["resent_same"] == 0


def test_拒否されていない呼び出しを同じ引数で呼び直しても_送り直しに数えない() -> None:
    """送り直しの数に、拒否と関係の無い呼び直しが混ざるのを防ぐ。

    手計算で数えた値：同じ read_file を2回、同じ edit_file を2回呼び、どれも拒否されて
    いないので、送り直しは0回。
    """
    entries = [
        call("read_file", {"path": "a.py"}),
        ok("read_file"),
        call("read_file", {"path": "a.py"}),
        ok("read_file"),
        call("edit_file", {"path": "a.py", "old_string": "y", "new_string": "x"}),
        ok("edit_file"),
        call("edit_file", {"path": "a.py", "old_string": "y", "new_string": "x"}),
        ok("edit_file"),
    ]

    assert trace_stats(entries)["resent_same"] == 0
    # 対照：2番目の read_file の前の返り値を拒否に変えると、1回と数える。
    entries[1] = rejected("read_file")
    assert trace_stats(entries)["resent_same"] == 1


def test_最初の編集が何番目の呼び出しかを数える() -> None:
    """読むだけの呼び出しを編集として数える誤りを防ぐ。

    手計算で数えた値：呼び出しは read_file・run_command・write_file の順で、編集
    （edit_file か write_file）は3番目の1回だけ。thinking は呼び出しではない。
    """
    entries = [
        Entry("thinking"),
        call("read_file", {"path": "a.py"}),
        ok("read_file"),
        Entry("thinking"),
        call("run_command", {"command": "pytest -x"}),
        ok("run_command"),
        call("write_file", {"path": "a.py", "content": "x"}),
        ok("write_file"),
    ]

    stats = trace_stats(entries)

    assert (stats["edit_calls"], stats["first_edit_call"]) == (1, 3)
    assert stats["rejected"] == 0


def test_辞書で書いた古い形式の記録も数える() -> None:
    """記録の形式が辞書のとき（JSON から読んだ古い形式）に、0件として数える誤りを防ぐ。"""
    entries = [
        {"type": "tool_call", "tool": "write_file", "args": {"path": "b.py"}},
        {"type": "tool_response", "tool": "write_file", "result": REJECTION},
        {"type": "tool_call", "tool": "write_file", "args": {"path": "b.py"}},
        {"type": "tool_response", "tool": "write_file", "result": '{"status": "ok"}'},
    ]

    assert trace_stats(entries) == {
        "rejected": 1,
        "max_reject_streak": 1,
        "resent_same": 1,
        "edit_calls": 2,
        "first_edit_call": 1,
    }


def test_空の記録はすべて0で_最初の編集は無し() -> None:
    """記録が無い回（ノートの中で失敗した回）でも、例外を送出せずに数える。"""
    assert trace_stats([]) == EMPTY


def test_1行を追加した設定の文は_拒否として数えない() -> None:
    """設定に追加した1行が記録に入る回で、拒否を多く数える誤りを防ぐ。

    追加した1行は、拒否の文の後半（mandatory input parameters are not present）を
    含むので、後半で数えると、拒否が無くても数が増える。
    """
    entries = [
        Entry("system_instruction", tool_result=RETRY_LINE),
        response("run_command", RETRY_LINE),
    ]

    # 前提：追加した1行は拒否の文の後半を含み、数えるのに使う前半は含まない。
    assert "mandatory input parameters are not present" in RETRY_LINE
    assert REJECTED not in RETRY_LINE
    assert trace_stats(entries)["rejected"] == 0
    # 対照：google-adk のエラーの文なら数える。
    assert trace_stats([*entries, rejected()])["rejected"] == 1


def test_呼び出しの引数に拒否の文があっても数えない() -> None:
    """数えるのはツールの返り値だけで、エージェントが書いた引数の文は数えない。"""
    entries = [call("write_file", {"path": "notes.txt", "content": REJECTION})]

    assert trace_stats(entries)["rejected"] == 0
    assert trace_stats(entries)["edit_calls"] == 1


def test_保存された記録のファイルの文字列でも同じ数になる(tmp_path: Path) -> None:
    """ファイルの文字列で数えた値を、記録を読み取って数えた値と照合できるようにする。

    手計算で数えた値：拒否の文が2回、追加した1行が1回入ったファイルで、拒否は2回。
    """
    steps = [
        {"source": "system", "message": RETRY_LINE},
        {"observation": {"content": json.dumps({"error": REJECTION})}},
        {"observation": {"content": json.dumps({"error": REJECTION})}},
    ]
    path = tmp_path / "trace_x.json"
    path.write_text(json.dumps({"steps": steps}, indent=2), encoding="utf-8")

    # 前提：拒否の文の後半は、追加した1行の分も含めて3回現れる。後半で数えると3になる。
    text = path.read_text(encoding="utf-8")
    assert text.count("mandatory input parameters are not present") == 3
    assert count_in_file(path) == 2
    assert count_in_file(str(path)) == 2


def test_記録のファイルが無いときは数えずにNoneを返す(tmp_path: Path) -> None:
    """記録が保存されなかった回で、ノートの実行を例外で止めない。

    0 を返すと「拒否が無かった」と区別できないので、None を返す。
    """
    missing = tmp_path / "missing.json"

    # 前提：ファイルは無い。
    assert not missing.exists()
    assert count_in_file(missing) is None
    assert count_in_file(None) is None
