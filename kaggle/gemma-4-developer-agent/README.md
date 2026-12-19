[![状態：wip（作りかけ。安定して使える版はまだ無い）](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)

# Gemma 4 Developer Agent

- コンペのページ：<https://www.kaggle.com/competitions/gemma-4-developer-agent>
- 期間：2026-09-23 〜 2026-12-02（最終提出の締切は 23:59 UTC）
- 結果：1,966 位 / 7,142 チーム（非公開の点 0.15）。メダルなし

このフォルダには、Kaggle のコンペ「Google - The Gemma 4 Developer Agent Competition」に提出した
エージェントの設定と、それを提出するための部品を置く。部品は作った順に追加している途中で、
いまは README・LICENSE・pyproject.toml と、中身の無いパッケージだけがある。入っていないものは
「まだ入っていないもの」の節に書いた。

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

## 結果

最終順位は 1,966 位 / 7,142 チーム、非公開の点は 0.15 で、メダルには届かなかった。
点は、前の節の採点の方法で、検証のテストに通った問題の割合である。

## 出典とライセンス

元にした Kaggle の公開ノートは次の3本である。

| | 作者 | ページ |
|---|---|---|
| 提出した設定の元 | Wilmer E. Henao「Gemma 4 Agent: Budget-Fit Single Agent」の版5（Version 5） | <https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent> |
| 設定を Kaggle の GPU で動かして比べるノートの元 | Zbigniew Kirchner「Gemma 4 Agent: Run Your Agent Locally」の版4 | <https://www.kaggle.com/code/zbigniewkirchner/gemma-4-agent-run-your-agent-locally> |
| LoRA（低ランク適応）の学習のノートの元 | Ayush Barai「LoRA, step 2」 | <https://www.kaggle.com/code/ayush04barai/lora-step-2> |

- 3本とも、ページの License の欄に Apache License 2.0 と書いてある。このフォルダ
  （`kaggle/gemma-4-developer-agent/`）のコードと文書は、Apache License 2.0 で公開する。
  元にした公開ノート3本と同じライセンスである。全文は [LICENSE](LICENSE) に置いた
- コンペのデータ（データのページの License の欄は Apache 2.0）は、リポジトリに入れない

## 構成

```text
README.md       この説明
LICENSE         このフォルダのライセンス（Apache License 2.0）の全文
pyproject.toml  プロジェクトの定義（いまは依存なし）
src/            部品のパッケージ gemma_4_developer_agent（いまは中身が無い）
tests/          部品の検査（いまは中身が無い）
data/           手元だけで使うファイルの置き場（リポジトリには入らない）
```

雛形（`_template/`）にある `notebooks/` は置いていない。考えた順番を残すノートは作っておらず、
Kaggle に送るノートは `src/` の部品で組み立てるためである。

## まだ入っていないもの（2026年12月の時点）

いまは README・LICENSE・pyproject.toml と、中身の無いパッケージだけがある。次の順で部品を
追加する。

1. 提出した設定の元にした公開ノートの、設定4ファイルの控えと、設定一式のハッシュを求める部品
2. 提出用の zip を作成して検査する部品
3. Kaggle のコマンドラインツール（CLI）を呼んで提出し、採点の結果を記録に取り込む部品
4. 設定に1行を追加する関数と、2つの設定を Kaggle の GPU で同じ問題に解かせて比べるノートを
   作る部品

手元評価の結果を集計する部品、LoRA の学習の部品、論文の部（paper track）の分析の部品は、
その後に追加する予定である。
