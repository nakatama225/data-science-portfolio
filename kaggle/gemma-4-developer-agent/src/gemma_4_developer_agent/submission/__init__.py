"""Kaggle への提出に使う部品。

kaggle の CLI を呼ぶ部品と表示の読み取り（kaggle_cli）、提出の記録の表の読み書き
（log_table）、提出の前の確認・提出・採点の結果の取り込み（pipeline）を置く。
CLI は別のプロセスとして呼び、Python のライブラリとしては読み込まない。
"""
