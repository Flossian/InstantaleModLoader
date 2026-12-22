# 更新履歴と、起動時点・LLM の接続先による違い

## 1.5 ゲームの更新履歴

更新のたびに変わるのは Epic の `AppVersion` だけで、`game_version` は main_023 から `014` のまま。
`python310.dll` は変わっておらず、注入の仕組みに影響は無い。

| バージョン | MOD の開発に関わる変更 | 影響した MOD |
| --- | --- | --- |
| main_023 | 自由生成施設（[§2.21](facility.md)）、`scripts.save_codec`、Steam の認証、装備の強化が追加された。`crash_log.txt` が削除された | 無し |
| main_024 | 賭博2種（ハイアンドロー / ロシアンルーレット）が追加され、起動時間が短くなった | MOD と同じ修正がゲームに取り込まれた（§1.6） |
| main_025 | 新しいキャラクターの初期レベルが 60 から 1 に修正された（`InstantaleApp.start_game`） | `123_` が不要になった（VERIFICATION_LOG.md [§2.36](../verification/2.36.md)） |
| main_026（2026-10-14） | 下の表 | `127_` を修正した（VERIFICATION.md [§3.100](../verification/3.100.md)） |

main_026 の変更:

| 変更 | 内容 |
| --- | --- |
| 雇用の交渉 | `ConversationPhaseManager.resolve_employment` へ移動した。`ConversationEmployManager` / `EmployEndManager` には `__init__` だけが残っている |
| 送信関数 | LLM のモジュール（`llm_manager` など）ごとに別の関数になり、「開始する」のたびに作り直される（[§2.12](llm.md)）。引数の `max_tokens` の前に `model=None` が追加された |
| 省略可能な引数の追加 | `master_ai_facilitator` 系の `area_difficulty=`、`conversation_facilitator` の `reply_only=` など。ラッパーは `*args` / `**kwargs` で受け取る |
| 追加された機能 | 仲間の成長（`award_companion_growth`）、世界の一括生成（`scripts.llm.batch_worker`）、ロシア語（`scripts.llm.output_language`）、LLM の提供元 Jev（`scripts.jev`） |
| 同梱の llama-server | b7054 から b10642 に更新された。`--checkpoint-every-n-tokens` が廃止され、指定すると llama-server が起動しない |

追加・削除された関数は、`recon_history/` の一覧で比較する（[§1.1](recon.md#11-リコンの一覧outrecon)）。
プレイの進行度が同程度の一覧どうしで比較しないと、まだ import されていない関数が削除されたように見える。

## 1.6 公式の修正と MOD の重複

ゲームが同じ修正を取り込んだ MOD は、`mod.json` の `superseded` で無効にしてある。
MOD を削除しないのは、ゲームの修正が失われたときに検出するため（TECH.md [§3.2](../tech/load-order.md#32-適用順)）。

| MOD | 修正の対象 | 取り込んだバージョン |
| --- | --- | --- |
| `102_` | プロンプトの重複 | main_023 |
| `101_` | 難易度 76 を超える NPC の雇用価格の計算で `KeyError` になる | main_024 |
| `103_` | `quest_event_log` の要素が増え続ける | main_024 |
| `106_` | 戦闘の後に元の曲へ戻らない | main_024 |
| `110_` | キャラクターの名前がパスに使えない（[§2.15](world-save.md#215-キャラクター名はそのままファイルパスに使われる)） | main_024 |
| `123_` | 新しいキャラクターがレベル 60 で始まる | main_025 |

`108_` は、修正が取り込まれたかを確認する手段が無いまま無効にした（VERIFICATION.md [§3.8.1](../verification/3.8.md)）。
`106_` を無効にした根拠は、症状が出ないことと、MOD の修正処理が実行されていないことの2点だけ。
`107_` は、`in_battle` の修正だけが main_024 で不要になった。闘技場からの逃走の修正は今も必要（[§2.10](battle.md)）。

### 修正が取り込まれたかの確認

症状が出ないことだけでは、ゲームと MOD のどちらが修正したのか判別できない。

- その MOD のログを確認する。症状が出ていた操作を実行し、修正の記録が0件で症状も出なければ、ゲームが修正している
- 0件でも、その操作を実行していなければ根拠にならない。`103_` の対象のように、依頼を何度か進めないと現れない症状もある
- 意図して再現できない不具合は、元の関数を総当たりで呼び出して結果を記録する（[§3](recon.md#3-調査手法)）
- セーブに保存される値を書き換える MOD は、ゲームが修正されたら必ず無効にする。値を制限するだけの MOD や検出だけの MOD は、残しても害が無い

## 1.7 起動直後に注入したときの適用の進み方

ゲームのモジュールの import が終わる前に注入すると、ローダは解決できない対象を保留し、対象が現れるたびに MOD を再適用する。
途中の `patches:` の件数が少なくても、ゲームの更新で互換性が失われたとは限らない。

| 注入からの時間 | 状態（VERIFICATION.md [§3.170](../verification/3.170.md)） |
| --- | --- |
| 0秒 | `__main__` の初期化の途中。数百件が保留 |
| 約8秒 | 画像生成のモジュールの import を待つ数件だけが保留 |
| 約20秒 | すべて適用済み |

- `boot complete: N/N mod(s) applied` は、`apply()` で例外が発生しなかった MOD の数。フックできた数は、次の行の `patches: N applied on M target(s)` で確認する
- 再注入しても、ラッパーは二重に適用されない（ログに `replacing a previous patch layer` が出力される）
- `__main__` の関数は、最初の `apply()` の時点では未定義のことがある。関数を直接参照する MOD は、定義されるまで待つ（実装例は `001_`）

## 1.8 クラウドの LLM では適用されないフック

クラウドの LLM へのリクエストは `request_llm_inference_*` を通り、`LlamaCppClient` を通らない（[§2.12](llm.md)）。
`LlamaCppClient` だけをフックしたプロンプトの書き換えは、クラウドの LLM では適用されない。

- 書き換えには、ローダの `prompts` か `llm.wrap_outgoing` を使う。どちらもローカルとクラウドの両方に適用される（TECH.md [§5.18](../tech/prompts.md) / TECH.md [§5.3](../tech/llm.md#53-llm-の共通モジュールllm)）
- クラウドの LLM で参照できるのは、送信関数に渡される `messages` だけ。送信関数の中で追加されるスキーマの文と出力言語の指示は参照できない
- ゲームの更新で増えた経路のうち、未確認のものは VERIFICATION.md [§3.74](../verification/3.74.md) にある
