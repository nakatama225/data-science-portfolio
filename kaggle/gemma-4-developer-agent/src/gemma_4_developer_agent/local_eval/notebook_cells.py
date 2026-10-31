"""手元評価のノートで、元のノートから差し替えるセルの本文。

元のノートは、Zbigniew Kirchner の公開ノート「Gemma 4 Agent: Run Your Agent Locally」の版4
（Apache License 2.0。控えは upstream/gemma-4-agent-run-your-agent-locally.ipynb）である。
2つの設定に、Kaggle の GPU で同じ問題を解かせて、問題ごとに比べる。差し替えるのは説明・設定・
実行・集計の4つのセルで、ほかのセルは元のまま使う。

設定・実行・集計のセルのコードの構文木は、Kaggle に送ったノートと同じにしてある。この一致は、
コードの構文木のハッシュ（code_digest）で確認する。送ったノートから変えたのは、説明のセルの
文、設定のセルのコメント、そこに貼る数え方のモジュール（local_eval/trace_stats.py）の
docstring・コメント・引用符の種類・行の折り返しだけである。実行と集計のセルは、送ったノートと
同じ文字列である。セルの本文の行の長さは、送ったノートと同じ形を保つため、書き方の検査
（E501）から外した。
"""

from __future__ import annotations

import json
from typing import Final

from gemma_4_developer_agent.bundle import files_sha256

N_TASKS: Final = 50
"""2つの設定に解かせる問題の数。元のノートは 12 である。"""

SEED: Final = 42
"""問題を選ぶ乱数の種。同じ値なら同じ問題を選ぶ。元のノートと同じ値である。"""

TIME_LIMIT_HOURS: Final = 10.5
"""ノートを始めてから、この時間を過ぎたら次の問題に進まない。

時間で打ち切っても、それまでに解いた問題の結果は CSV に残る。
"""

HEADER: Final = """# 手元評価：版5の設定と、1行を追加した設定（4×L4、採点に近い環境）

- 元のノート：Zbigniew Kirchner「Gemma 4 Agent: Run Your Agent Locally」の版4（Apache License 2.0） https://www.kaggle.com/code/zbigniewkirchner/gemma-4-agent-run-your-agent-locally
- 比べる設定の元：Wilmer E. Henao「Gemma 4 Agent: Budget-Fit Single Agent」の版5（Version 5、Apache License 2.0） https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent

元のノートから変えた所：
- 設定のセル：比べる2つの設定を、A_v5（版5の4ファイル）と B_retry_line（版5の system.md の「### 2.」の節の最後の行の直後に、拒否された edit_file・write_file の呼び出しを同じまま送り直さないよう指示する1行を追加したもの）にした。問題数を 50 にし、10.5 時間を過ぎたら次の問題に進まないようにした。記録から拒否された呼び出しの数・拒否が続いた数の最大・同じ呼び出しの送り直し・編集の回数を数える関数を置いた
- 実行のセル：1回ごとに、上の関数で数えた値を CSV に追加する。1回の失敗でノートの実行を中断しない
- 集計のセル：拒否の数を集計し、記録の読み取りとファイルの文字列で数えた拒否の数を照合する。最後に、採点用に作った環境のフォルダを削除して出力を小さくする（記録と CSV は残す）
- ほかのセルは元のノートのままである。最後の「What I learned using this」のセルは、元の作者の記述である

手元の点では設定を選ばない。見るのは、実行が途中で失敗しないか・かかる時間・拒否の数である。"""
"""説明のセル（markdown）の本文。元のノートと、元のノートから変えた所を書く。"""


def settings_cell(a: dict[str, str], b: dict[str, str], trace_stats_source: str) -> str:
    """設定のセルの本文を作る。

    2つの設定一式を辞書のまま埋め込み、最後に数え方のモジュールの本文をそのまま貼る。
    Kaggle のノートは、このリポジトリの部品を読み込めないので、要るものをセルの中に
    書き込んでおく。

    Args:
        a: 1つ目の設定一式（版5の4ファイル）。ノートでは A_v5 と呼ぶ。
        b: 2つ目の設定一式（版5に1行を追加したもの）。ノートでは B_retry_line と呼ぶ。
        trace_stats_source: local_eval/trace_stats.py の本文。

    Returns:
        セルの本文。コメントの files_sha256 は、どちらの設定かを読み手が確認するための
        先頭8桁である。
    """
    return f"""import json, time
NOTEBOOK_START = time.time()
N_TASKS = {N_TASKS}      # 2つの設定に同じ問題を解かせる
SEED = {SEED}         # 同じ SEED なら同じ問題を選ぶ
TIME_LIMIT_HOURS = {TIME_LIMIT_HOURS}   # これを過ぎたら次の問題に進まない（1回のノートは12時間まで）

# A_v5：公開ノートの版5の4ファイル（files_sha256 {files_sha256(a)[:8]}）
AGENT_A = {json.dumps(a, ensure_ascii=False, indent=1)}

# B_retry_line：版5の system.md に1行を追加したもの（files_sha256 {files_sha256(b)[:8]}）
AGENT_B = {json.dumps(b, ensure_ascii=False, indent=1)}

AGENTS = {{'A_v5': AGENT_A, 'B_retry_line': AGENT_B}}
assert [k for k in AGENT_A if AGENT_A[k] != AGENT_B[k]] == ['prompts/system.md']
print('B で足した行数:', len(AGENT_B['prompts/system.md'].splitlines()) - len(AGENT_A['prompts/system.md'].splitlines()))

{trace_stats_source}"""


RUN_CELL: Final = """import asyncio
from concurrent.futures import ThreadPoolExecutor
from adk_eval_core.tracing import SessionTrace


def make_evaluator(name, folder):
    budget = yaml.safe_load((folder / 'eval_config.yaml').read_text())['evaluation']
    config = EvalConfig(
        tasks_path=COMP / 'tasks.jsonl', snapshots_dir=COMP / 'snapshots', results_dir=Path(f'/kaggle/working/eval/{name}'),
        submission_dir=folder, models=models, sandbox='subprocess',
        timeout_seconds=int(budget.get('timeout_seconds', 300)), verification_timeout_seconds=300,
        max_time_minutes=float(budget.get('max_time_minutes', 60)), max_tool_calls=int(budget.get('max_tool_calls', 100)),
        max_turns=budget.get('max_turns'), limits=limits, generation_constraints=gen,
        adapter_manifest=discover_adapters(str(folder), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS),
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=15, overlap_size=2, token_threshold=14336, event_retention_size=5),
        graph_dir=str(COMP / 'graphs'), embeddings_dir=str(COMP / 'embeddings'), wheels_dir=COMP / 'wheels', display_mode='quiet')
    evaluator = Evaluator(config)
    evaluator.sandbox = evaluator.docker = SubprocessManager(timeout_seconds=int(budget.get('timeout_seconds', 300)),
                                                             system_site_packages=False)   # no Kaggle packages in the sandbox
    return evaluator


def trace_entries(result):
    '''この回の記録。結果に無ければ保存されたファイルから読む。どちらも無ければ None'''
    trace = getattr(result, 'trace', None)
    path = getattr(result, 'trace_path', None)
    if trace is None and path and Path(path).exists():
        trace = SessionTrace.from_json(path)
    return trace.entries if trace is not None else None


EVALUATORS = {name: make_evaluator(name, folder) for name, folder in BUNDLES.items()}
pool = ThreadPoolExecutor(max_workers=1)   # Jupyter already runs an event loop
rows = []
stopped_early = None
for i, task_id in enumerate(picked, 1):
    hours = (time.time() - NOTEBOOK_START) / 3600
    if hours > TIME_LIMIT_HOURS:
        stopped_early = f'{hours:.2f} 時間たったので {i - 1}/{len(picked)} 問で止めた'
        print(stopped_early)
        break
    for name, evaluator in EVALUATORS.items():
        CURRENT['task'] = task_id
        start = time.time()
        row = dict(agent=name, task=task_id)
        try:
            result = pool.submit(asyncio.run, evaluator.evaluate_task(task=tasks[task_id])).result()
            entries = trace_entries(result)
            row.update(resolved=bool(result.resolved), tool_calls=result.tool_calls, seconds=round(time.time() - start),
                       patch_chars=len(result.agent_patch or ''),
                       error=str(getattr(result, 'error_message', None) or '')[:300],
                       trace_found=entries is not None, **trace_stats(entries or []),
                       rejected_in_file=count_in_file(getattr(result, 'trace_path', None)))
        except Exception as exc:   # 1回の失敗でノートを止めない
            row.update(resolved=False, seconds=round(time.time() - start), trace_found=False,
                       error=f'notebook: {type(exc).__name__}: {exc}'[:300])
        rows.append(row)
        pd.DataFrame(rows).to_csv('/kaggle/working/agent_eval.csv', index=False)
        print(f'{i}/{len(picked)} {task_id} {name}: resolved={row["resolved"]} calls={row.get("tool_calls")} '
              f'{row["seconds"]}s rejected={row.get("rejected")} error={row.get("error", "")[:80]}')"""
"""実行のセルの本文。

元のノートの「7. Run both agents」のコードのセルに手を加えたもの。元から変えたのは、
ノートを始めてから TIME_LIMIT_HOURS を過ぎたら次の問題に進まないこと、1回の失敗で
ノートの実行を中断しないこと、記録から拒否と編集の回数を数えて CSV に追加すること
（記録が結果に無ければ、保存されたファイルから読む）である。
"""

RESULTS_CELL: Final = """df = pd.DataFrame(rows)
for col in ('tool_calls', 'patch_chars', 'rejected', 'max_reject_streak', 'resent_same', 'edit_calls', 'first_edit_call',
            'rejected_in_file'):
    if col not in df:
        df[col] = float('nan')
table = df.pivot(index='task', columns='agent', values='resolved').dropna().astype(int)
print(table.to_string(), end='\\n\\n')

summary = df.groupby('agent').agg(
    solved=('resolved', 'sum'), runs=('resolved', 'size'), mean_seconds=('seconds', 'mean'),
    mean_tool_calls=('tool_calls', 'mean'), rejected=('rejected', 'sum'),
    tasks_with_rejection=('rejected', lambda s: int((s > 0).sum())), max_reject_streak=('max_reject_streak', 'max'),
    resent_same=('resent_same', 'sum'), rejected_in_file=('rejected_in_file', 'sum'),
    no_trace=('trace_found', lambda s: int((~s.astype(bool)).sum())),
    notebook_errors=('error', lambda s: int(s.fillna('').astype(str).str.startswith('notebook:').sum()))).round(1)
summary['hours_for_116_tasks'] = (summary.mean_seconds * 116 / 3600).round(1)
print(summary.to_string(), end='\\n\\n')
mismatch = df[df.rejected_in_file.notna() & (df.rejected_in_file != df.rejected)]
print('記録の読み取りとファイルの文字列で拒否の数が食い違った回:', len(mismatch))
if len(mismatch):
    print(mismatch[['agent', 'task', 'rejected', 'rejected_in_file']].to_string())

a, b = list(AGENTS)
if a in table and b in table:
    print(f'tasks only {a} solved: {int((table[a] & ~table[b].astype(bool)).sum())}')
    print(f'tasks only {b} solved: {int((table[b] & ~table[a].astype(bool)).sum())}')
print(stopped_early or f'全 {len(picked)} 問を終えた。経過 {(time.time() - NOTEBOOK_START) / 3600:.2f} 時間')
server.stop()

# 出力を小さくする：採点用に作った環境のフォルダを消す（記録 eval/ と agent_eval.csv は残す）
for p in [*Path('/kaggle/working').glob('image_*'), *Path('/kaggle/working').glob('pycp*')]:
    shutil.rmtree(p, ignore_errors=True)"""
"""集計のセルの本文。

元のノートの「8. Results: what the change did」のコードのセルに手を加えたもの。元から
変えたのは、拒否の数などの集計の列、記録の読み取りとファイルの文字列で数えた拒否の数の
照合、時間で打ち切ったかの表示、採点用に作った環境のフォルダの削除である。
"""
