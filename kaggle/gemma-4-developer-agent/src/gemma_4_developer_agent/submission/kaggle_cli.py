"""kaggle の CLI を別のプロセスとして呼ぶ部品と、その表示を読む関数。

kaggle の CLI の終了コードは、成否を正しく表さないことがある。そのため成否は終了コード
ではなく表示の文字列で判定する。たとえば提出は、表示に「Submission ref: <番号>」が
出たときだけ受け付けられたとみなす。

CLI を呼ぶ部品（KaggleRunner）は、提出の手続きの関数に引数で渡す。テストでは決まった
表示を返す偽の実装を渡せるので、検査が CLI にもネットワークにも依存しない。
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Protocol

INSTALL_COMMAND: Final = "uv tool install kaggle==2.2.5"
"""kaggle の CLI のインストールの方法。CLI が見つからないときの例外の文に添える。"""

NO_SUBMISSIONS: Final = "No submissions found"
"""提出が1件も無いときに、kaggle の CLI が提出の一覧の代わりに出す1行。"""


@dataclass(frozen=True)
class CliResult:
    """CLI を1回呼んだ結果。

    Attributes:
        returncode: 終了コード。成否の判定には使わず、表示を読めないときに添える。
        output: 標準出力と標準エラーをこの順につないだ文字列。kaggle の CLI は
            どちらに表示を出すかが一定しないので、両方を読む対象にする。
    """

    returncode: int
    output: str


class KaggleRunner(Protocol):
    """kaggle の CLI の引数を受け取り、CliResult を返すもの。

    実際に CLI を呼ぶ SubprocessKaggle と、テストで使う偽の実装の両方がこの形を満たす。
    """

    def __call__(self, *args: str) -> CliResult: ...


class KaggleCliNotFound(FileNotFoundError):
    """kaggle の CLI が実行ファイルの検索経路に無い。"""


class UnreadableOutput(ValueError):
    """CLI の表示から、必要な値を読めない。

    認証の失敗やコンペの名前の誤りでは、CLI は値の代わりにエラーの表示を出す。
    既定値で埋めて先へ進むと、提出できるかの判定を誤るので、例外にする。
    """


@dataclass(frozen=True)
class SubmissionStatus:
    """提出1件の採点の状態。

    Attributes:
        status: 採点の状態（COMPLETE・ERROR・PENDING など、表示の文字のまま）。
        public: 公開スコアの表示の文字列。採点が終わっていなければ空。
        error: 採点エラーの理由。エラーでなければ空。
    """

    status: str
    public: str
    error: str


class SubprocessKaggle:
    """kaggle の CLI を別のプロセスとして呼ぶ KaggleRunner。

    Args:
        which: 実行ファイルの名前からパスを探す関数（既定は shutil.which）。テストで
            CLI の代わりの実行ファイルを指すために、引数で差し替えられるようにしている。

    CLI は、作ったときではなく呼ぶたびに探す。CLI を使わない手続きでは、CLI が
    インストールされていなくても中断しないようにするためである。
    """

    def __init__(self, which: Callable[[str], str | None] = shutil.which) -> None:
        self._which = which

    def __call__(self, *args: str) -> CliResult:
        """CLI に引数を渡して実行し、終了するまで待つ。

        引数はシェルを通さず、1つずつそのまま渡す。提出の説明の文に空白や引用符が
        含まれても、途中で切れたり変わったりしないようにするためである。

        Raises:
            KaggleCliNotFound: CLI が見つからない。例外の文に、インストールの方法を
                添える。
        """
        executable = self._which("kaggle")
        if executable is None:
            message = (
                f"kaggle の CLI が見つからない（インストールの方法: {INSTALL_COMMAND}）"
            )
            raise KaggleCliNotFound(message)
        completed = subprocess.run(
            [executable, *args], capture_output=True, text=True, check=False
        )
        return CliResult(
            returncode=completed.returncode,
            output=completed.stdout + completed.stderr,
        )


def read_remaining(text: str) -> int:
    """今日の残りの提出の回数を読む。

    読む表示は `kaggle competitions submission-limits` の出力である。

    Raises:
        UnreadableOutput: 「Remaining today: <回数>」の行が無い。表示を例外の文に
            添える。
    """
    match = re.search(r"Remaining today:\s*(\d+)", text)
    if match is None:
        raise UnreadableOutput(_unreadable("今日の残りの提出の回数", text))
    return int(match.group(1))


def read_ref(text: str) -> str | None:
    """提出の番号を読む。

    読む表示は `kaggle competitions submit` の出力である。

    Returns:
        提出の番号。「Submission ref: <番号>」の行が無ければ None。None は
        「提出が受け付けられていない」の意味で、呼ぶ側は記録にも控えにも何も書かない。
    """
    match = re.search(r"Submission ref:\s*(\d+)", text)
    return match.group(1) if match else None


def read_pending(text: str) -> tuple[str, ...]:
    """提出の一覧から、採点を待っている提出の行を取り出す。

    読む表示は `kaggle competitions submissions -v` の出力である。pending の字を
    （大文字と小文字を区別せずに）含む行を返す。提出の説明の文に pending の字が
    あると、その行も含める。取り違えは「提出しない」側にだけ起こるようにしている。

    一覧として読むのは、見出しの行（欄の名前に fileName と status を含む行）がある
    表示と、提出が1件も無いときの表示（NO_SUBMISSIONS）だけである。認証の失敗などで
    一覧の代わりにエラーの表示が出たときに、「採点を待っている提出は無い」と読んで
    提出してしまわないよう、それ以外の表示は例外にする。

    Raises:
        UnreadableOutput: 見出しの行も NO_SUBMISSIONS の行も無い。表示を例外の文に
            添える。
    """
    lines = text.splitlines()
    if any(line.strip() == NO_SUBMISSIONS for line in lines):
        return ()
    if not any(_is_listing_header(line) for line in lines):
        raise UnreadableOutput(_unreadable("提出の一覧", text))
    return tuple(line for line in lines if "pending" in line.lower())


def read_submission(text: str) -> SubmissionStatus:
    """提出1件の採点の状態を読む。

    読む表示は `kaggle competitions submission <番号>` の出力である。
    「Public Score:」と「Error:」の行は、値が空のことがある（採点の前、エラーでない
    提出）。値が空でも改行を越えて次の行を読まないよう、行の中の空白だけを読み飛ばす。

    Raises:
        UnreadableOutput: 「Status:」の行が無い。表示を例外の文に添える。
    """
    status = _labelled_value(text, "Status")
    if status is None:
        raise UnreadableOutput(_unreadable("採点の状態", text))
    return SubmissionStatus(
        status=status,
        public=_labelled_value(text, "Public Score") or "",
        error=_labelled_value(text, "Error") or "",
    )


def _is_listing_header(line: str) -> bool:
    """提出の一覧の見出しの行（欄の名前に fileName と status を含む行）かどうか。"""
    names = {name.strip() for name in line.split(",")}
    return {"fileName", "status"} <= names


def _labelled_value(text: str, label: str) -> str | None:
    """「<label>: <値>」の形の行から値を読む。行が無ければ None。"""
    match = re.search(rf"^{re.escape(label)}:[ \t]*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else None


def _unreadable(what: str, text: str) -> str:
    """表示を読めなかったときの例外の文。表示をそのまま添える。"""
    return f"{what}を kaggle の CLI の表示から読めない。表示:\n{text}"
