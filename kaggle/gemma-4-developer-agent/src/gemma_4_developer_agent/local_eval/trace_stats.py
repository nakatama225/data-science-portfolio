"""手元評価の1回分の記録から、拒否された呼び出しと編集の回数を数える。

記録は、コンペの評価の部品（adk_eval_core）が1問ごとに残す SessionTrace の
entries である。拒否は、google-adk のツール（FunctionTool）が、必須の引数が
欠けた呼び出しを実行せずに返すエラーで、記録では tool_response の返り値の
文字列に、次の形で入る。

    {'error': "Invoking `edit_file()` failed as the following mandatory input
    parameters are not present: ..."}

このモジュールの本文は、手元評価のノートの設定のセルにそのまま貼る。Kaggle で
動かすノートと手元のテストで、同じ数え方を使うためである。そのため、次の書き方に
している。

- import を書かない。セルの途中に貼るので、`from __future__ import annotations`
  を書くと構文の誤りになる
- 構文木は、Kaggle に送ったノートに貼った版から変えていない。変えたのは docstring・
  コメントと、書き方の検査（ruff）に合わせた引用符の種類と行の折り返しだけである。
  ほかのモジュールと違って型注釈が無いのは、このためである
"""

# 1行を追加した設定の system.md にも "mandatory input parameters are not present"
# が入るので、google-adk のエラーの文にしか無い前半で数える。
REJECTED = "failed as the following mandatory input parameters are not present"
# 編集のツール。編集の回数と、最初の編集が何番目の呼び出しかを数えるのに使う。
EDIT_TOOLS = ("edit_file", "write_file")


def count_in_file(path):
    """保存された記録のファイルの文字列から、拒否の回数を数える。

    trace_stats が記録を読み取って数えた値と照合するために使う。読み取りに誤りが
    あっても、ファイルの文字列で数えた値と違うことで気づける。

    Args:
        path: 記録のファイルのパス（文字列か Path）。None も受ける。

    Returns:
        拒否の文が現れた回数。ファイルが無いか読めないとき、path が None のときは
        None。例外を送出しないのは、ノートの中で1回の失敗によって残りの問題の実行が
        中断されないようにするためである。0 を返さないのは、拒否が無かった回と区別
        するためである。
    """
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().count(REJECTED)
    except (OSError, TypeError):
        return None


def _field(entry, attr, key):
    """記録の1件から値を取る。

    評価の部品の記録（TraceEntry。値は属性）と、JSON から読んだ古い形式（legacy。
    辞書）の両方を読む。attr は属性の名前、key は辞書のキー。値が無ければ None を返す。
    """
    if isinstance(entry, dict):
        return entry.get(key)
    return getattr(entry, attr, None)


def trace_stats(entries):
    """1回分の記録から、拒否された呼び出しと編集の回数を数える。

    Args:
        entries: 記録の件の並び（TraceEntry か辞書）。呼び出し（tool_call）と
            返り値（tool_response）以外の件は数えない。

    Returns:
        次のキーの辞書。
        - rejected: 拒否された返り値の数
        - max_reject_streak: 拒否が続いた数の最大
        - resent_same: 拒否された呼び出しの直後に、同じツールを同じ引数で呼んだ数
        - edit_calls: 編集のツール（edit_file・write_file）の呼び出しの数
        - first_edit_call: 最初の編集が何番目の呼び出しか（1から数える）。編集が
          無ければ None

    拒否の直後の同じ呼び出しを数えるのは、設定に追加した1行が、この送り直しを
    しないよう指示しているためである。
    """
    calls, rejected = [], []
    for e in entries:
        kind = _field(e, "event_type", "type")
        if kind == "tool_call":
            calls.append(
                (_field(e, "tool_name", "tool"), _field(e, "tool_args", "args") or {})
            )
        elif kind == "tool_response":
            rejected.append(REJECTED in (_field(e, "tool_result", "result") or ""))
    streak = best = 0
    for r in rejected:
        streak = streak + 1 if r else 0
        best = max(best, streak)
    # i 番目の呼び出しと i 番目の返り値を対応させる。呼び出しと返り値が記録の中で
    # 同じ順に並ぶ前提である（1回の応答で複数のツールを呼んでも、順は保たれる）。
    resent = sum(
        1
        for i in range(min(len(calls), len(rejected)) - 1)
        if rejected[i] and calls[i + 1] == calls[i]
    )
    edits = [i for i, (name, _) in enumerate(calls, 1) if name in EDIT_TOOLS]
    return {
        "rejected": sum(rejected),
        "max_reject_streak": best,
        "resent_same": resent,
        "edit_calls": len(edits),
        "first_edit_call": edits[0] if edits else None,
    }
