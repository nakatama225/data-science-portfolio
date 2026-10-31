"""`submission.kaggle_cli` のテスト。kaggle の CLI の呼び出しと、表示の読み取りを確認する。

守るものは2つある。

1. 表示から読む値（今日の残りの回数・提出の番号・採点の状態・提出の一覧）を、読めないときに
   既定値で埋めないこと。読めない表示は例外にし、提出の番号が無い表示は「提出できていない」と読む
2. CLI を呼ぶ部品が、引数を1つずつそのまま渡し、終了コードと表示を両方返すこと

テストは kaggle の CLI を使わない。CLI を探す関数を差し替え、Python の処理系を
CLI の代わりに呼ぶ。外部のネットワークには接続しない。
"""

from __future__ import annotations

import sys

import pytest

from gemma_4_developer_agent.submission.kaggle_cli import (
    CliResult,
    KaggleCliNotFound,
    SubmissionStatus,
    SubprocessKaggle,
    UnreadableOutput,
    read_pending,
    read_ref,
    read_remaining,
    read_submission,
)

# 採点が終わった提出の表示の例。点は架空の値である。
COMPLETE_OUTPUT = (
    "Submission Ref:  51234567\n"
    "Status:          COMPLETE\n"
    "Public Score:    0.5\n"
    "Private Score:   \n"
)

# 採点でエラーになった提出の表示の例。
ERROR_OUTPUT = (
    "Submission Ref: 5\n"
    "Status:         ERROR\n"
    "Error:          vLLM startup timeout\n"
    "Public Score:   \n"
)

# 採点を待っている提出の表示の例。公開スコアの行は値が空で、次の行が続く。
PENDING_OUTPUT = (
    "Submission Ref: 51234999\n"
    "Status:         PENDING\n"
    "Public Score:   \n"
    "Private Score:  \n"
)

KAGGLE_2_2_5_HEADER = "ref,fileName,date,description,status,publicScore,privateScore"
"""kaggle の CLI 2.2.5 が `competitions submissions -v` で出す一覧の見出しの行。

CLI のソースにある一覧の欄の並び（submission_fields）を、そのまま書いた。
"""


def test_今日の残りの回数を表示から読む() -> None:
    """残りの回数を読み誤ると、提出できない日に提出を試みる。"""
    text = "Submissions today: 0\nLifetime submissions: 0\nRemaining today: 1\n"

    assert read_remaining(text) == 1


def test_残りが0回の表示は0と読む() -> None:
    """0 を「読めない」と取り違えず、提出できない状態として読む。"""
    assert read_remaining("Remaining today: 0 (limited by lifetime cap)") == 0


def test_残りの回数が無い表示は_表示を添えて例外を送出する() -> None:
    """認証の失敗などで残りの回数が出ないときに、既定値で埋めて先へ進むのを防ぐ。"""
    with pytest.raises(UnreadableOutput, match="401 Unauthorized"):
        read_remaining("401 Unauthorized")


def test_提出の番号を表示から読む() -> None:
    """提出の番号が出たときだけ、提出が受け付けられたと判定する。"""
    text = "100%|####|\nSubmission ref: 51234567\n1 submissions remaining today."

    assert read_ref(text) == "51234567"


def test_提出の番号が無い表示はNoneを返す() -> None:
    """送信に失敗した表示を、提出できたと取り違えないようにする（対照）。"""
    assert read_ref("Upload failed\n") is None
    # 「Submission ref:」の後に番号が無い表示も、提出できていないと読む。
    assert read_ref("Submission ref: \n") is None


def test_採点が終わった提出の状態と公開スコアを読む() -> None:
    """採点の結果を記録に書く元になる値を、正しい行から読む。"""
    status = read_submission(COMPLETE_OUTPUT)

    assert status == SubmissionStatus(status="COMPLETE", public="0.5", error="")


def test_採点エラーの提出はエラーの理由を読む() -> None:
    """エラーの理由を記録に残し、同じ失敗を繰り返さないようにする。"""
    status = read_submission(ERROR_OUTPUT)

    assert status == SubmissionStatus(
        status="ERROR", public="", error="vLLM startup timeout"
    )


def test_公開スコアの値が空なら_次の行を値として読まない() -> None:
    """値が空の行で改行を読み飛ばし、次の行の文字を点として記録するのを防ぐ。"""
    status = read_submission(PENDING_OUTPUT)

    # 前提：公開スコアの行の後に、別の行が続いている。
    assert "Public Score:   \nPrivate Score:" in PENDING_OUTPUT
    assert status == SubmissionStatus(status="PENDING", public="", error="")


def test_採点の状態の行が無い表示は_表示を添えて例外を送出する() -> None:
    """読めない表示を「採点を待っている」と取り違えて、黙って進むのを防ぐ。"""
    with pytest.raises(UnreadableOutput, match="404 Not Found"):
        read_submission("404 Not Found\n")


def test_ラベルは行の頭にあるものだけを読む() -> None:
    """別のラベルの中にある「Status:」を、採点の状態の行と取り違えないようにする。"""
    text = "Previous Status: ERROR\nStatus: COMPLETE\nPublic Score: 0.5\n"

    # 前提：「Status:」の字は、本来の行より前の行にも現れる。
    assert text.index("Status:") < text.index("\nStatus:")
    assert read_submission(text).status == "COMPLETE"


def test_一覧の表示からpendingの字を含む行を取り出す() -> None:
    """採点を待っている提出がある間は、次の提出をしない判定の元になる。"""
    text = (
        "fileName,date,status\n"
        "submission.zip,2026-09-30,SubmissionStatus.PENDING\n"
        "submission.zip,2026-09-29,SubmissionStatus.COMPLETE\n"
    )

    assert read_pending(text) == ("submission.zip,2026-09-30,SubmissionStatus.PENDING",)


def test_pendingの字が無い一覧は空を返す() -> None:
    """採点の終わった提出だけなら、待っている提出は無いと読む（対照）。"""
    text = "fileName,date,status\nsubmission.zip,2026-09-29,SubmissionStatus.COMPLETE\n"

    assert read_pending(text) == ()


def test_見出しの行が無い一覧は_表示を添えて例外を送出する() -> None:
    """認証の失敗などで一覧が出ないときに、採点を待っている提出は無いと読んで提出するのを防ぐ。"""
    with pytest.raises(UnreadableOutput, match="401 Unauthorized"):
        read_pending("401 Unauthorized\n")
    # 対照：kaggle 2.2.5 の見出しの行だけの一覧は読め、採点を待っている提出は無い。
    assert read_pending(KAGGLE_2_2_5_HEADER + "\n") == ()


def test_提出が1件も無いときの表示は_採点を待っている提出が無いと読む() -> None:
    """最初の提出の前に、提出が無いことを示す表示を、読めない表示と取り違えないようにする。

    kaggle の CLI は、提出が1件も無いときは見出しの行を出さず、この1行だけを出す。
    """
    assert read_pending("No submissions found\n") == ()


def test_CLIの終了コードと_標準出力と標準エラーをつないだ表示を返す() -> None:
    """成否の判定は表示の文字列で行うので、標準エラーに出た表示も落とさない。"""
    searched: list[str] = []

    def which(name: str) -> str:
        searched.append(name)
        return sys.executable

    runner = SubprocessKaggle(which=which)
    code = "import sys; print('out 1'); print('err 2', file=sys.stderr); sys.exit(3)"

    result = runner("-c", code)

    assert searched == ["kaggle"]
    assert result == CliResult(returncode=3, output="out 1\nerr 2\n")


def test_CLIには引数を1つずつそのまま渡す() -> None:
    """空白や引用符を含む提出の説明の文が、途中で切れたり変わったりしないようにする。"""
    runner = SubprocessKaggle(which=lambda name: sys.executable)
    code = "import sys; print(sys.argv[1:])"

    result = runner("-c", code, "変更点 A", "it's")

    assert result.returncode == 0
    assert result.output == "['変更点 A', \"it's\"]\n"


def test_kaggleのCLIが無ければ_インストールの方法を添えて例外を送出する() -> None:
    """CLI が無い環境で、理由を表示せずに処理が中断するのを防ぐ。"""
    runner = SubprocessKaggle(which=lambda name: None)

    with pytest.raises(KaggleCliNotFound, match="uv tool install kaggle==2.2.5"):
        runner("competitions", "submission-limits", "gemma-4-developer-agent")
