"""プロジェクトの中のファイルの置き場所。

置き場所をモジュールごとに書くと、フォルダを移動したときに片方だけを修正して、
モジュールどうしで置き場所が一致しなくなる。そのため1か所に集めている。
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

PROJECT_ROOT: Final = Path(__file__).resolve().parents[2]
"""このファイルから見たプロジェクトの最上位のフォルダ。

`src/gemma_4_developer_agent/config.py` から2階層上がると
`kaggle/gemma-4-developer-agent/` に着く。実行時の作業フォルダに依存しないよう、
ファイル自身の位置を起点にしている。uv のワークスペースはこのパッケージを編集可能な形
（editable）で入れるので、`__file__` はリポジトリの中のこのファイルを指す。
"""

UPSTREAM_DIR: Final = PROJECT_ROOT / "upstream"
"""元にした公開ノートの控えの置き場。手を加えずに置き、書き方の検査からも外している。"""

V5_DIR: Final = UPSTREAM_DIR / "budget-fit-single-agent-v5"
"""公開ノート「Gemma 4 Agent: Budget-Fit Single Agent」の版5の設定4ファイルの控え。

提出した設定の元である。
"""

LOCAL_EVAL_UPSTREAM: Final = UPSTREAM_DIR / "gemma-4-agent-run-your-agent-locally.ipynb"
"""公開ノート「Gemma 4 Agent: Run Your Agent Locally」の版4の控え。

手元評価のノートの元である。
"""

DIST_DIR: Final = PROJECT_ROOT / "dist"
"""作った zip と Kaggle のノートの置き場。

作り直せるものなので、リポジトリの .gitignore で管理の対象から外している。
"""

KERNELS_DIR: Final = DIST_DIR / "kernels"
"""作った Kaggle のノートの置き場。

ノートごとに、ノートの名前（slug）のフォルダを作る。
"""

DATA_DIR: Final = PROJECT_ROOT / "data"
"""手元だけで使うファイルの置き場（提出の記録と、提出した zip の控え）。

提出の記録には提出ごとの点が入るので、リポジトリの .gitignore で管理の対象から
外している。
"""

COMPETITION: Final = "gemma-4-developer-agent"
"""kaggle の CLI に渡すコンペの名前（コンペのページの URL の末尾）。"""
