[![状態：wip（作りかけ。安定して使える版はまだ無い）](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)

# Gemma 4 Developer Agent

- コンペのページ：<https://www.kaggle.com/competitions/gemma-4-developer-agent>
- 期間：2026-09-23 〜 2026-12-02（最終提出の締切は 23:59 UTC）
- 結果：1,966 位 / 7,142 チーム（非公開の点 0.15）。メダルなし

このフォルダには、Kaggle のコンペ「Google - The Gemma 4 Developer Agent Competition」に提出した
エージェントの設定と、それを提出するための部品を置く。部品は作った順に追加している途中で、
いまは次のものがある。入っていないものは「まだ入っていないもの」の節に書いた。

- 提出した設定の元の4ファイルの控えと、それに1行を追加した設定を作る関数
- 版5の設定を zip にして検査し、kaggle のコマンドラインツール（CLI）で提出して、採点の結果を
  提出の記録に取り込むまでの部品
- 手元評価（2つの設定に Kaggle の GPU で同じ問題を解かせて比べること）のノートを作る部品と、
  その記録から拒否された呼び出しと編集の回数を数える関数
- コードの構文木から、説明の書き方によらないハッシュを求める関数

---

## 何を解くコンペか

いま最も能力の高いコーディング用のエージェント（coding agent）は、クラウド上の大きなモデルを
API で呼び出して動く。このコンペは、公開されているモデル（open model）の Gemma 4 を追加で
学習させて（post-train）、インターネットに接続しない手元の機械でも動き、大きなコードベースを
読み進めて、実際のソフトウェアの不具合や要望（issue）の修正案を作るエージェントを作ることを
求める。主催は Google DeepMind。こうしたエージェントができれば、高価な計算環境を持たない
開発者も、修正の下書きをエージェントに任せられるようになる。

提出するのは、エージェントの設定一式を入れた zip（submission.zip）である。zip の直下に
`agent.yaml` を置き、システムプロンプト・生成の設定・独自のツール・スキル・LoRA のアダプタを
入れられる。設定の書き方は Google ADK の Agent Config の仕様に従い、サンドボックスの外で
コードを実行させないための制限が加わる。採点の側では、提出した設定を ADK のエージェントに
組み立てて動かす。

採点は SWE-Bench と同じく、問題ごとの合否（PASS/FAIL）で行う。エージェントが出した修正
（パッチ）をその問題のリポジトリに当て、その問題の検証用のテストを実行する。点は、検証の
テストに通った問題の割合である。エージェントには、全部の問題に修正を出すまでに 12 時間の上限が
ある（サンドボックスの準備の時間を含み、修正の検証の時間は含まない）。

## 方針と、その理由

- 提出した設定の元にした公開ノートの4ファイル（`agent.yaml`・`eval_config.yaml`・
  `configs/sampling.yaml`・`prompts/system.md`）は、`upstream/budget-fit-single-agent-v5/` に
  バイト列を変えずに置き、書き方の検査（ruff）からも外した。控えが、版5をそのまま zip にして
  提出した設定と同じ中身であることは、次の設定一式のハッシュで確認する
- 設定一式は「zip の中のパス → ファイルの本文」の辞書で扱う。中身のハッシュ（files_sha256）は、
  公開ノート「Gemma 4 public submissions census」と同じ求め方（辞書をキーの順に並べた JSON
  （データを文字で書き表す書式の1つ）の文字列の sha256）にした。同じ求め方にしておけば、
  公開されている設定と値で比べられる。
  zip のファイルそのものの sha256 にしなかったのは、zip には書いた時刻が入り、中身が同じでも
  値が変わるためである
- 4ファイルの控えから求めた値は `c9829b6a…` で、版5をそのまま zip にして提出したときの値と
  一致する。この一致は `tests/test_bundle.py` で確認する
- 提出した設定には版5の `prompts/system.md` に1行を追加したものもある（追加した1行の全文は
  「出典とライセンス」の節にある）。この設定はファイルとして置かず、`bundle.py` の
  `with_retry_line` が版5の控えから作る。ファイルとして置くと、版5と同じ中身の3ファイルが
  2か所に並び、版5から変えた所が読み取りにくくなるためである。作った設定の値が、その設定を
  zip にして提出したときの値（`e80d2651…`）と一致することも `tests/test_bundle.py` で
  確認する
- 1行を追加する位置は `system.md` の「### 2.」の節の最後の行の直後である。目印にするその行が
  ちょうど1つでなければ、追加せずに例外を送出する。別の位置に追加すると、提出した設定と違う
  中身になるためである
- 提出用の zip は、書いた後に読み直して検査する。確認するのは、zip の直下に `agent.yaml` が
  あること、絶対パスや `..` で提出物の外を指す名前が無いこと（どちらもコンペの決まり）、中身が
  壊れていないかを示す検査の値（CRC）が合うこと、UTF-8 で読めること、大きさが上限
  （20480 MiB）以下であることで、最後に zip の中身のハッシュが元の設定一式と同じことを確認する。書く処理と検査を別の関数に分けたのは、
  ほかの方法で作った zip にも同じ検査をかけられるようにするためである
- kaggle の CLI は Python のライブラリとして読み込まず、別のプロセスとして呼ぶ。CLI の終了
  コードは成否を正しく表さないことがあるので、成否は表示の文字列で判定する。今日の残りの提出の
  回数・提出の一覧・採点の状態を表示から読めないときは、既定値で埋めずに例外を送出する。
  提出の一覧は、見出しの行（`fileName` と `status` の欄を含む行）も、提出が1件も無いときの
  表示（`No submissions found`）も無ければ、読めないものとみなす。提出は表示に
  「Submission ref: <番号>」が出たときだけ受け付けられたとみなす
- CLI を呼ぶ部品は引数で差し替えられる形にした。CLI を呼ぶ部品のテストでは、CLI の代わりに
  Python の処理系を呼ぶ。提出の手続きのテストでは、決まった表示を返す偽の実装
  （`tests/conftest.py`）を渡す。どちらの場合も、検査は kaggle の CLI にもネットワークにも
  依存しない
- 提出の記録は人が読むファイルなので Markdown の表にした。列は番号・提出日（UTC）・設定の
  ハッシュ（files_sha256 の先頭8桁）・変更点・公開スコア・正解数・提出の番号・メモで、この並びは
  `log_table.py` で決めた。書式をコードに持たせたので、表の読み書きをテストで確認できる
- 記録の表を読み書きする関数は、渡された文字列から新しい文字列を返し、ファイルには書かない。
  見出しの違う表と列の数が合わない行は、読み飛ばさずに例外を送出する。読み飛ばすと、行の数から
  付ける番号がずれるためである
- 提出の前に、今日あと1回以上提出できることと、採点を待っている提出が無いことを確認し、
  どちらかに外れれば提出しない。同じ中身の設定を過去に何件提出したかも、記録から数えて
  表示する
- 提出のコマンドは確認の指定（`--yes`）を付けたときだけ送る。付けなければ、送るコマンドを
  表示して終了する。提出の回数には1日ごとの上限があるので、確認せずに回数を使わない
  ようにしている
- 表示に提出の番号が出たときだけ、送った zip の控えを残し、記録に1行を追加する。番号が
  出なければ、終了コードが 0 でも受け付けられていないものとして扱い、どちらも書かない
- 採点の結果の取り込みでは、公開スコアがまだ空で採点エラーでもない提出を問い合わせる。採点が
  終わっていれば公開スコアを、採点エラーならその理由をメモに書く
- 提出の記録には提出ごとの点が入るので、記録と zip の控えは `data/` に置き、リポジトリには
  入れない
- 版5の設定と1行を追加した設定は、提出のほかに、手元評価で比べた。手元評価は
  「出典とライセンス」の節の2本目のノートの方法で、2つの設定に Kaggle の GPU（L4×4）で
  同じ問題を解かせ、問題ごとに比べる。そのノートの作者は、提出が1日1回で、同じ設定の
  提出どうしでも点がばらつくので、提出の点では2つの設定を比べられないと書いている。手元の点
  では設定を選ばない。見るのは、実行が途中で失敗しないか・かかる時間・拒否の数である
- 手元評価のノートは元のノートの控えのうち、説明・設定・実行・集計の4つのセルを差し替えて
  作る（`local_eval/notebook.py`。セルの本文は `local_eval/notebook_cells.py`）。差し替える
  セルは、セルの番号ではなく本文に含まれる目印の文字列で探し、目印を含むセルがちょうど1つで
  なければ例外を送出する。元のノートの版が変わってセルの並びが変わったときに、別のセルを
  差し替えないためである
- 作ったノートと送るときの設定（kernel-metadata.json）は `dist/` に書き出し、リポジトリには
  置かない。置くと、部品とノートの2か所に同じコードが並び、片方だけを修正すると一致しなく
  なるためである。作ったノートのコードが Kaggle に送ったノートのコードと同じことは、
  構文木のハッシュ（下の `code_digest.py`）で確認する
- 送るときの設定は、非公開・GPU は L4・インターネットを使わない、とした。L4 を使うノートで
  インターネットを使わないのは、コンペの決まりである。ノートの持ち主（Kaggle のアカウント
  名）は、スクリプトの引数で受ける
- 手元評価の1回分の記録からは、拒否された呼び出しの回数、拒否が続いた数の最大、拒否の直後に
  同じ呼び出しを送り直した数、編集の回数、最初の編集が何番目の呼び出しかを数える
  （`local_eval/trace_stats.py`）。拒否は、google-adk が必須の引数の欠けた呼び出しに返す
  エラーで、その文の前半（failed as the following mandatory input parameters are not
  present）で数える。後半は設定に追加した1行にも含まれるので、後半で数えると、拒否が無くても
  数が増える
- このモジュール（`local_eval/trace_stats.py`）の本文は、手元評価のノートの設定のセルに
  そのまま貼る。ノートと手元のテストで同じ数え方を使うためである。構文木は Kaggle に送った
  ノートに貼った版から変えておらず、変えたのは先頭に置く説明の文字列（docstring）・
  コメントと、書き方の検査に合わせた引用符の種類と行の折り返しだけである。
  そのため、ほかのモジュールと違って型注釈と import が無い
- 作り直したノートのコードが送ったノートと同じかは、コードの構文木（abstract syntax tree）
  から求めたハッシュで比べる（`code_digest.py`）。部品ではコメントと docstring を書き直した
  ので、ファイルのバイト列では比べられない。そこで、構文木から、式の文として置いた文字列
  （docstring を含む）を除いて比べる。関数の引数と返り値の型注釈も除く。実行のときに検査
  されず、追加しても実行の結果が変わらないためである。数値や文字列の定数を1つでも変えると、
  値は変わる。送ったノートから求めた値（`7513c3ce…`）と一致することを
  `tests/test_local_eval_notebook.py` で確認する
- 構文木は欄の名前と値を並べた入れ子の組にしてから sha256 を求める。Python の版によって
  構文木の欄が増えることがあるので、値が空の欄と、新しい版で追加された欄が既定値のときは
  省いた

## 結果

最終順位は 1,966 位 / 7,142 チーム、非公開の点は 0.15 で、メダルには届かなかった。
点は、「何を解くコンペか」の節の採点の方法で、検証のテストに通った問題の割合である。

## 既知の限界

- 設定一式は UTF-8 の文字列として読むので、LoRA のアダプタのように UTF-8 で読めないファイルを
  含む設定は、まだ扱えない（読むと例外を送出する）
- 文字列として読むときに改行の CRLF は LF になるので、CRLF のファイルを含む設定では、
  ハッシュはディスクの上のバイト列ではなく、LF にそろえた中身から求めた値になる
- zip には書いた時刻が入るので、同じ設定から作っても zip のファイルのバイト列は毎回変わる。
  同じ中身かどうかは files_sha256 で比べる
- 採点を待っている提出は、提出の一覧の表示に pending の字を含む行があるかで判定する。提出の
  説明の文に pending の字があると、採点を待っている提出があると判定する
- 表示の読み取りは表示の文字列の形に依存する。kaggle の CLI の版が変わって表示の形が
  変わると読めなくなる（読めないときは例外を送出する）
- 記録の表の正解数の列は、公開スコアから正解数を求める部品がまだ無いので、空のままになる
- 提出の手続き（`build_zip.py`・`submit.py`）が zip にする設定は、いまは公開ノートの版5の
  4ファイルだけで、1行を追加した設定はまだ選べない
- 採点の結果の取り込みは、採点の状態を読めない表示が1件でもあると、そこで例外を送出し、
  ほかの提出の結果も記録に書かない
- 拒否の判定は google-adk のエラーの文の字句に依存する。google-adk の版が変わって文が
  変わると、拒否を0回と数える
- 拒否された直後に同じ呼び出しを送り直した数は、呼び出しと返り値が記録の中で同じ順に並ぶ
  前提で数える
- 構文木のハッシュは変数の型注釈（`x: int = 1`）を除かない。比べる2つのコードの片方に
  だけ書くと、値が変わる
- 構文木のハッシュが同じ値になることを確認したのは Python 3.11〜3.15 である。これより
  新しい版で構文木の欄が増えると、値が変わることがある
- 手元評価のノートのテストで確認するのは、組み立てたノートの形、コードのセルが構文として
  正しいこと、設定のセルが動くことまでである。実行と集計のセルは Kaggle の GPU とデータセット
  が要るので、テストでは実行しない
- 送ったノートとの照合はコードのセルだけを比べる。説明のセル（markdown）の違いは見ない
- 差し替えるセルは目印の文字列で探すので、元のノートの控えを別の版に替えて目印の文字列が
  変わると、例外を送出してノートを作らない

## 出典とライセンス

元にした Kaggle の公開ノートは次の3本である。

| | 作者 | ページ |
|---|---|---|
| 提出した設定の元 | Wilmer E. Henao「Gemma 4 Agent: Budget-Fit Single Agent」の版5（Version 5） | <https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent> |
| 設定を Kaggle の GPU で動かして比べるノートの元 | Zbigniew Kirchner「Gemma 4 Agent: Run Your Agent Locally」の版4 | <https://www.kaggle.com/code/zbigniewkirchner/gemma-4-agent-run-your-agent-locally> |
| LoRA（低ランク適応）の学習のノートの元 | Ayush Barai「LoRA, step 2」 | <https://www.kaggle.com/code/ayush04barai/lora-step-2> |

- 3本とも、ページの License の欄に Apache License 2.0 と書いてある。このフォルダ
  （`kaggle/gemma-4-developer-agent/`）のコードと文書は、Apache License 2.0 で公開する。
  元にした公開ノートの控え（`upstream/`）と、それを元に作った部分も同じライセンスである。
  全文は [LICENSE](LICENSE) に置いた
- 1本目のノートの設定4ファイルは、`upstream/budget-fit-single-agent-v5/` に手を加えずに置いた
- 提出した設定のうち1つは、この4ファイルに手を加えたものである。変えたのは
  `prompts/system.md` の「### 2.」の節の最後の行の直後に、次の1行（英語）を追加したこと
  だけで、ほかの3ファイルは変えていない。この1行は、ファイルを編集するツール（`edit_file`・
  `write_file`）の呼び出しが「mandatory input parameters are not present」というエラーで
  拒否されたときに、同じ呼び出しを送り直さず、短い呼び出しを新しく送るよう指示する。
  Kaggle のコンペの掲示板に寄せられた報告を元に書いた

  ```text
  - If `edit_file` or `write_file` returns "mandatory input parameters are not present", the call was split at a backtick or triple quotes inside a string argument, so sending the same call again will fail the same way. Send a new, shorter call instead; for `edit_file`, use an `old_string` of one to three lines that contains no backticks and no triple quotes.
  ```

- 2本目のノートは `upstream/gemma-4-agent-run-your-agent-locally.ipynb` に手を加えずに
  置いた。手元評価のノートは、この控えのうち4つのセルを差し替えて作る。説明のセルは日本語で
  書き直し、設定のセルは比べる2つの設定と数え方の関数に替えた。実行のセルには、時間の上限、
  1回の失敗でノートの実行を中断しないこと、拒否の数の記録を加え、集計のセルには、拒否の数の
  集計と照合、採点用に作った環境のフォルダの削除を加えた。ほかのセルは元のままで、最後の
  「What I learned using this」のセルは元の作者の記述である。変えた所は作るノートの説明の
  セルにも書いた
- 手元評価のノートが入力に使う Kaggle のデータセット
  （`zbigniewkirchner/gemma-4-agent-local-eval-pythons`・
  `zbigniewkirchner/gemma-4-agent-local-eval-wheels`・
  `metric/gemma-4-developer-agent-wheelhouse`）とモデルは、送るときの設定で名前を参照する
  だけで、リポジトリには入れない
- 拒否の判定に使う文字列と、テストの例に使うエラーの文は、google-adk が返すエラーの文の
  一部である
- コンペのデータ（データのページの License の欄は Apache 2.0）は、リポジトリに入れない

## 動かし方

リポジトリの最上位で、環境を作ってから検査を実行する。

```sh
uv sync
uv run pytest kaggle/gemma-4-developer-agent/tests
```

提出用の zip を作る。公開ノートの版5の設定から `dist/submission.zip` を作って検査し、
zip の中の名前・大きさ・files_sha256 と、中身が版5のままかどうかを表示する。
出力先は `--out` で変えられる。

```sh
uv run python kaggle/gemma-4-developer-agent/scripts/build_zip.py
```

Kaggle に提出するには、kaggle の CLI をインストールする。認証の設定は kaggle の CLI の文書に
従う。

```sh
uv tool install kaggle==2.2.5
```

空の提出の記録を作り、提出できるかを確認してから提出する。採点が終わったら、結果を記録に
取り込む。check と submit は公開ノートの版5の設定から `dist/submission.zip` を作り直して
使う。submit は `--yes` を付けたときだけ提出する。

```sh
uv run python kaggle/gemma-4-developer-agent/scripts/submit.py init
uv run python kaggle/gemma-4-developer-agent/scripts/submit.py check
uv run python kaggle/gemma-4-developer-agent/scripts/submit.py submit -m "変更点" --yes
uv run python kaggle/gemma-4-developer-agent/scripts/submit.py status
```

記録は `data/submissions.md`、送った zip の控えは `data/submitted_zips/` に置かれる（どちらも
リポジトリには入らない）。置き場は `--log` と `--archive-dir` で、作る zip のパスは `--out` で
変えられる。この3つはサブコマンドの前に付ける（例：`submit.py --log <パス> init`）。status に
提出の番号を渡すと、その提出だけを問い合わせる。

手元評価のノートを作って Kaggle に送る。`--owner` には、ノートを送る Kaggle のアカウント名を
渡す。ノートと送るときの設定は `dist/kernels/gemma4-local-eval-v5-vs-retry-line/` に書き出され、
送るコマンドが表示される。出力先は `--out` で変えられる。

```sh
uv run python kaggle/gemma-4-developer-agent/scripts/make_local_eval_notebook.py --owner <アカウント名>
kaggle kernels push -p kaggle/gemma-4-developer-agent/dist/kernels/gemma4-local-eval-v5-vs-retry-line
```

送ったノートはそのアカウントの GPU の枠を使う。コンペの説明によれば、L4×4 の機械は古い
GPU（T4×2・P100）の2倍の速さで枠を減らす。

## 構成

```text
README.md        この説明
LICENSE          このフォルダのライセンス（Apache License 2.0）の全文
pyproject.toml   プロジェクトの定義（いまは依存なし）
upstream/        元にした公開ノートの控え（手を加えない）
  budget-fit-single-agent-v5/  提出した設定の元の4ファイル
  gemma-4-agent-run-your-agent-locally.ipynb  手元評価のノートの元
src/gemma_4_developer_agent/
  config.py      ファイルの置き場所
  bundle.py      設定一式の読み込み、中身のハッシュ（files_sha256）、1行を追加した設定の作成
  archive.py     提出用の zip の作成と検査
  code_digest.py コードの構文木のハッシュ（コメント・docstring・型注釈を除いて比べる）
  submission/    Kaggle への提出
    kaggle_cli.py  kaggle の CLI を呼ぶ部品と、表示の読み取り
    log_table.py   提出の記録の表（Markdown）の読み書き
    pipeline.py    提出の前の確認・提出・採点の結果の取り込み
  local_eval/    手元評価
    trace_stats.py     手元評価の記録から、拒否された呼び出しと編集の回数を数える
    notebook.py        元のノートのセルを差し替えて、手元評価のノートを書き出す
    notebook_cells.py  差し替えるセルの本文
scripts/
  build_zip.py   版5の設定から提出用の zip を作る
  submit.py      提出の記録の作成・提出の前の確認・提出・採点の結果の取り込み
  make_local_eval_notebook.py  手元評価のノートと、送るときの設定を書き出す
tests/           部品の検査（conftest.py に偽の kaggle の CLI）
data/            手元だけで使うファイルの置き場（提出の記録と zip の控え。リポジトリには入らない）
dist/            作った zip と Kaggle のノートの置き場（リポジトリには入らない）
```

雛形（`_template/`）にある `notebooks/` は置いていない。考えた順番を残すノートは作っておらず、
Kaggle に送るノートは `src/` の部品で組み立てるためである。

## まだ入っていないもの（2026年12月の時点）

いまあるものは冒頭に挙げた。次に、手元評価の結果を集計する部品を追加する。

LoRA の学習の部品、論文の部（paper track）の分析の部品は、その後に追加する予定である。
