"""`submission.pipeline.collect_scores` のテスト。採点の結果の取り込みを確認する。

守るものは2つある。

1. 採点の結果は、その提出の行にだけ書くこと。採点が終わっていれば公開スコアを、
   採点エラーならその理由をメモに書き、採点を待っている提出の行は変えない
2. 点の書いてある提出と採点エラーの提出は問い合わせず、問い合わせる提出が無ければ
   kaggle を呼ばないこと

kaggle の CLI の代わりに、conftest.py の偽の実装を使う。表示の例の提出の番号と点は
架空の値である。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from gemma_4_developer_agent.submission.kaggle_cli import CliResult
from gemma_4_developer_agent.submission.log_table import (
    append_row,
    fill_row,
    new_log,
    rows,
)
from gemma_4_developer_agent.submission.pipeline import collect_scores

MakeKaggle = Callable[[dict[tuple[str, ...], CliResult]], Any]


def status_output(
    ref: str, status: str, public: str = "", error: str = ""
) -> CliResult:
    """`kaggle competitions submission <番号>` の表示の例を作る。"""
    lines = [f"Submission Ref: {ref}", f"Status:         {status}"]
    if error:
        lines.append(f"Error:          {error}")
    lines += [f"Public Score:   {public}", "Private Score:  "]
    return CliResult(0, "\n".join(lines) + "\n")


def log_with(*refs: str) -> str:
    """提出の番号ごとに1行を追加した記録。"""
    text = new_log()
    for ref in refs:
        text = append_row(text, date="2026-09-30", sha8="c9829b6a", change="A", ref=ref)
    return text


def test_採点が終わった提出の公開スコアを_その提出の行にだけ書く(
    make_kaggle: MakeKaggle,
) -> None:
    """採点を待っている提出の行に、別の提出の点を書くのを防ぐ。"""
    text = log_with("51230001", "51230002")
    kaggle = make_kaggle(
        {
            ("competitions", "submission", "51230001"): status_output(
                "51230001", "COMPLETE", public="0.5"
            ),
            ("competitions", "submission", "51230002"): status_output(
                "51230002", "PENDING"
            ),
        }
    )

    update = collect_scores(text, kaggle=kaggle)

    assert [ref for ref, _ in update.statuses] == ["51230001", "51230002"]
    assert [row.score for row in rows(update.text)] == ["0.5", ""]
    assert [row.correct for row in rows(update.text)] == ["", ""]
    assert [row.memo for row in rows(update.text)] == ["", ""]


def test_採点エラーの提出は理由をメモに書き_次からは問い合わせない(
    make_kaggle: MakeKaggle,
) -> None:
    """エラーの提出を毎回問い合わせ続けないようにし、理由を記録に残す。"""
    text = log_with("51230001")
    kaggle = make_kaggle(
        {
            ("competitions", "submission", "51230001"): status_output(
                "51230001", "ERROR", error="vLLM startup timeout"
            )
        }
    )

    update = collect_scores(text, kaggle=kaggle)

    assert rows(update.text)[0].memo == "採点エラー: vLLM startup timeout"
    assert rows(update.text)[0].score == ""
    # もう一度取り込むときは、問い合わせる提出が無い。
    again = make_kaggle({})
    assert collect_scores(update.text, kaggle=again).statuses == ()
    assert again.calls == []


def test_採点エラーの理由が空でも_次からは問い合わせない(
    make_kaggle: MakeKaggle,
) -> None:
    """表示に理由の行が無い採点エラーを、取り込むたびに問い合わせ続けるのを防ぐ。

    記録の表は、列の値の前後の空白を落として読む。メモの末尾の空白を目印にすると、
    書いた後に読み直したときに目印が消える。
    """
    error = status_output("51230001", "ERROR")
    kaggle = make_kaggle({("competitions", "submission", "51230001"): error})

    update = collect_scores(log_with("51230001"), kaggle=kaggle)

    # 前提：表示に「Error:」の行は無い。
    assert "Error:" not in error.output
    assert rows(update.text)[0].memo == "採点エラー"
    again = make_kaggle({})
    assert collect_scores(update.text, kaggle=again).statuses == ()
    assert again.calls == []


def test_採点エラーの表示に公開スコアの値があっても_点は書かない(
    make_kaggle: MakeKaggle,
) -> None:
    """採点が終わっていない提出の表示の値を、点として記録するのを防ぐ。"""
    error = status_output(
        "51230001", "ERROR", public="0.5", error="vLLM startup timeout"
    )
    kaggle = make_kaggle({("competitions", "submission", "51230001"): error})

    update = collect_scores(log_with("51230001"), kaggle=kaggle)

    # 前提：表示の公開スコアの欄には値がある。
    assert update.statuses[0][1].public == "0.5"
    assert rows(update.text)[0].score == ""
    assert rows(update.text)[0].memo == "採点エラー: vLLM startup timeout"


def test_採点を待っている提出が無ければkaggleを呼ばない(
    make_kaggle: MakeKaggle,
) -> None:
    """点の書いてある提出を、毎回問い合わせないようにする。"""
    text = fill_row(log_with("51230001"), "51230001", score="0.5")
    kaggle = make_kaggle({})

    update = collect_scores(text, kaggle=kaggle)

    assert update.statuses == ()
    assert update.text == text
    assert kaggle.calls == []


def test_提出の番号を指定すると_その提出だけを問い合わせる(
    make_kaggle: MakeKaggle,
) -> None:
    """点の書いてある提出も、指定すれば問い合わせ直せるようにする。"""
    text = log_with("51230001", "51230002")
    kaggle = make_kaggle(
        {
            ("competitions", "submission", "51230002"): status_output(
                "51230002", "COMPLETE", public="0.5"
            )
        }
    )

    update = collect_scores(text, kaggle=kaggle, ref="51230002")

    assert kaggle.calls == [("competitions", "submission", "51230002")]
    assert [row.score for row in rows(update.text)] == ["", "0.5"]
