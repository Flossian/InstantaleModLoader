# バックグラウンド処理と待機

MOD が呼び出すのは `jobs`（§5.5）だけ。
`stalls`（§5.12）はローダが自動で実行する。

## 5.5 バックグラウンドのワーカー（`instantale_modloader.jobs`）

LLM の応答を待つような時間のかかる処理を、1つのバックグラウンドスレッドで順番に実行する。

```python
from instantale_modloader import jobs

worker = store["worker"] = jobs.rebind(
    store["worker"]
    or jobs.Worker(ctx, compile_area, name="area_chronicle",
                   label="area chronicle", key=job_key,
                   max_pending=MAX_PENDING, on_drop=note_dropped),
    ctx, compile_area, write, on_drop=note_dropped)

if worker.enqueue(job):
    write("編纂を予約: ...")
```

`jobs.Worker(ctx, run, name=…, …)`

| 引数 | 内容 |
|---|---|
| `run` | ジョブを1件処理する関数 `run(job)`。バックグラウンドスレッドで呼ばれる |
| `name` / `label` | スレッドの名前（MOD ごとに固有にする）/ 例外をログに記録するときの見出し |
| `key` | ジョブからキーを作る関数。同じキーのジョブは、待機中も処理中も重複して追加されない |
| `max_pending` | キューの上限（既定 8）。超えたら古いジョブから破棄する |
| `on_drop` / `on_done` | 破棄したジョブ / 終了したジョブ（失敗したものを含む）を受け取る関数 |

| 関数 | 動作 |
|---|---|
| `worker.enqueue(job)` | ジョブをキューに追加する。追加したら `True`、同じキーのジョブがあれば `False` を返す |
| `jobs.rebind(worker, ctx, run, write, on_drop=…, on_done=…)` | ワーカーが使う関数を現在の世代のものに差し替えて、ワーカーを返す |

- `run` が例外を送出しても、ログに記録して次のジョブへ進む
- 一定時間ジョブが無ければ、スレッドは自動で終了する
- ワーカーは `apply()` のローカル変数ではなく、`store`（`state.process_store` の戻り値。[§5.4](state.md)）に保持する。`apply()` は何度も呼ばれるので（[§3.5](lifecycle.md#35-注入し直してもラッパーが重複しない世代管理)）、呼ばれるたびに作るとスレッドが増える
- `apply()` のたびに `jobs.rebind` で関数を差し替える。`on_drop` / `on_done` も渡す。渡さないと、前の世代の関数が残る
- 差し替えには、メソッドの `worker.rebind(...)` ではなく、関数の `jobs.rebind(...)` を使う。前のバージョンのローダが作ったワーカーのメソッドは `on_drop` / `on_done` を受け取れず、`TypeError` で `apply()` 全体が失敗する
- 実行中のジョブは、前の世代の `run` で最後まで処理される。新しい `run` は次のジョブから使われる

## 5.12 ワーカースレッドが異常終了したときの待機（`instantale_modloader.stalls`）

ゲームのワーカースレッドが例外で終了すると、ゲームはクラッシュの記録を書くだけで、画面は「…」の待機表示のまま操作を受け付けなくなる（GAME.md [§2.12](../game/llm.md)）。
ローダは `__main__.report_crash` をフックし、理由を画面に表示して待機を終了する。
MOD が呼び出す関数は無い。

| 異常終了したスレッド | 動作 |
|---|---|
| LLM の送信（`send_request_on_id` / `send_request_with_no_structure_on_id`） | 「AI の応答を受け取れなかった（リクエストの名前）: エラーの内容」を表示し、待機中の `send_request` に例外を送出させて待機を終了する |
| 行動（`execute` / `generate_npc_detail_and_ready`）と、アイテムの消費（`consume_item`。1.25.0） | 「処理が途中で止まった: 例外（経由した MOD）」を表示し、`scripts.functions.finish_button_load(app)` で待機を終了する。送信の失敗が原因なら「この行動は中断した」を表示する |
| 依頼の開始の語り（`start_narration`。`QuestStartManager` が起動する） | 行動と同じ。ただし、残す選択肢は `QuestStartManager` を呼ぶもの（「受ける」）だけ（1.25.0）。この時点で主人公は依頼先に移動済みで、「やめとく」を押すと選択肢の無い画面になる |
| 世界の作成（`generate_world` / `check_violation_thread`） | 世界作成画面のテキスト欄に理由を表示し、「生成する」を押せる状態に戻す |
| キャラクターの作成（`generate_random_character` / `generate_look_thread` / `check_content_violation_async`） | 立ち絵の欄に理由を表示し、画面を操作できる状態に戻す（1.25.0。下の「キャラクター作成画面」） |
| それ以外（画像の生成など） | 「裏の処理が止まった: …」を表示するだけ。送信の失敗が原因なら、送信の行の表示だけで、追加の表示は無い |

- 本文の欄に表示する行は、すべて `［MOD ローダ］` で始まる
- 「経由した MOD」は、トレースバックの最も内側に現れる MOD
- 行動が書き換えたゲームの状態は元に戻らず、途中まで変更されたまま残る。例外は訓練の代金（下の節）
- 選択肢が1つも残っていないときは、「選択肢を戻した」の代わりに、入力欄に行動を書くかセーブを読み込み直すよう案内する
- エピローグの途中で行動が異常終了したときは、プレイ画面に戻す。エピローグの画面のボタンは「終わる」だけで、文の表示が終わるまで押せない

### 中断すると続けられない場面（`stall_answers`）

次のリクエストは、失敗すると操作できなくなるか、やり直すたびに損をする。
`stall_answers` は `llm_manager` の関数をフックし、`LLMRequestFailed` の代わりに決まった文の応答を返して、行動を最後まで進める（1.25.0）。
失敗の理由は、送信の行のとおり本文に表示される。

| 関数 | 中断した場合 | 代わりの応答 |
|---|---|---|
| `narrator_initial`（人生の始まりの語り） | 選択肢もセーブもまだ無く、キャラクターを失う | 空の文 |
| `narrator`（移動の語り） | 移動は済んでいるのに、移動前の選択肢が残る | 空の文 |
| `quest_battle_log_summarizer` / `quest_boss_battle_log_summarizer`（依頼中の戦闘の後） | 戦闘が終わっていて、戻す選択肢が無い | 要約は戦闘の記録の末尾 1200 字（`BATTLE_LOG_LIMIT`）。選択肢は「先へ進む」 |
| `quest_summarizer` / `quest_summarizer_story` / `quest_summarizer_story_final`（帰還） | 報酬の支払いが済んでいて、やり直すたびに再び支払われる | 「（パーティの名前）は依頼「（依頼名）」を果たした。」 |
| `conversation_resolver`（会話の終了） | 毎回失敗する会話（内容の拒否など）を終了できない | 同じ相手で2回続けて失敗したときだけ（`RESOLVER_TRIES`）、「（主人公）と言葉を交わした。」 |

- 応答は、ゲームが指定した返却型（`LLMRequestFailed.structure`）の `model_construct` で作る
- MOD が同じ関数に適用したフックには、これまでどおり `LLMRequestFailed` が届く。`stall_answers` のフックはその外側にある
- 訓練の開始（`TrainingStartManager`）は、代金を支払ってからリクエストを送る。内容を LLM が決めるので代わりの応答は作らず、中断したら所持金を支払いの前の額に戻す

### キャラクター作成画面（`stall_charamake`）

作成画面（GAME.md [§2.35](../game/world-generation.md#235-キャラクターの作成と画像プロンプトの前置き)）には本文の欄が無い。
理由は立ち絵の欄に表示し、次に何かの生成が始まったら消す（1.25.0）。

| スレッド | 戻す内容 |
|---|---|
| `generate_random_character`（ランダム作成） | 「…」になっている欄を直前の文に戻し、ランダム作成と立ち絵の欄を押せる状態にする |
| `generate_look_thread`（立ち絵） | 同上 |
| `check_content_violation_async`（「人生を始める」の審査） | 「人生を始める」を押せる状態にする。審査を通過したことにはしない |

欄の直前の文は、`StoryApp._update_loading_animation` のフックで、「…」に書き換えられる前に記録する。

### MOD から見た挙動

- 送信に失敗したリクエストでは、呼び出し元に `stalls.LLMRequestFailed` が送出される。`llm.ask` はこの例外を捕捉して None を返す（[§5.3](llm.md#53-llm-の共通モジュールllm)）
- 4xx のエラー（408 / 409 / 429 を除く）は、3回失敗すると再送を打ち切る（`CLIENT_ERROR_TRIES`）。ゲーム自身の設定では約30回再送する。5xx・タイムアウト・接続エラーの再送回数は、ゲームの設定から変えない

OFF にするには `settings/loader.json` を `{"stall_guard": false}` にする（[§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード)。次の注入から）。
検証は VERIFICATION.md [§3.92](../verification/3.92.md)、検査は `test_stalls.py` と `test_stall_recovery.py`。

### 待機中の呼び出しを終了させる手順

1. 異常終了したスレッドのトレースバックから、送信の本体（`send_request_on_id_main_body`）のフレームを取得し、そのクロージャの `response_from_llm` のセルに、失敗を示すオブジェクト（`stalls.FailedResponse`）を書き込む
2. 待機していた呼び出しは、このオブジェクトを LLM の応答として読み、`TypeError` になる。送信関数（`llm.MANAGER_SEND_TARGETS`）のラッパーが、`TypeError` を `LLMRequestFailed` に置き換えて送出する
3. 呼び出し元の `execute` がこの例外で終了し、上の表のとおり待機が終了する

| 設計 | 理由 |
|---|---|
| セルが空で、リクエストが破棄されておらず、ラップした呼び出しが待機しているときだけ書き込む | 応答を受け取り済みの呼び出しや、例外を置き換えられない呼び出しに影響を与えないため |
| メインスレッドでは `LLMRequestFailed` を送出しない | 送出すると、ゲームのプロセスが異常終了する |
| 呼び出しはリクエストの名前で照合し、同じ名前の呼び出しが複数待機していれば、すべてに失敗を記録する | 送信スレッドから呼び出し元を特定できない。1つだけに記録すると、別の呼び出しだった場合に待機が残る。記録した失敗は、呼び出しが例外で終了したときだけ参照される |
| 世界作成画面では、画面自身の `finish_button_load()` を先に呼び出し、その後に文を書き込む | この画面では `add_text` が例外になるので、テキスト欄に書き込む。先に書き込むと、文が上書きされる |
| 待機の終了処理は、`is_button_enabled` が偽と評価されるときだけ実行する | ボタンが有効なら、待機中ではない |
| `should_give_up` のフックは、リクエストのたびに適用済みかを確認する | 送信モジュールは、最初のリクエストまで import されない |
