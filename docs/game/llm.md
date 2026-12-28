# 2.12 LLM の経路とプロンプト

## 要点

- プロンプトを生成する関数と送信関数は、表示言語ごとに別のモジュールにある。英語表示では日本語用の関数は呼ばれない（§2.12.3）
- 送信関数はモジュール（`llm_manager` など）ごとに別の関数で、「開始する」を押すたびに再作成される
- プロバイダの送信モジュールは、使用する1つだけが import される
- リクエストを参照する・書き換える MOD は、ローダの `llm.on_request` を使う（TECH.md [§5.3](../tech/llm.md#53-llm-の共通モジュールllm)）。言語とモジュールによる違い、送信関数の再作成には、ローダが対応する

## 経路

```text
llama_cpp_runtime_completion:LlamaCppClient.chat                             上流
llama_cpp_runtime_completion:LlamaCppClient._apply_chat_template             messages
llama_cpp_runtime_completion:LlamaCppClient._post_with_model_loading_retry   payload
scripts.llm.request_llm_inference_llama_cpp_completion:send_request*         ローカル
scripts.llm.request_llm_inference_gemini_test_streaming:send_request*        Gemini
scripts.llm.request_llm_inference_openai:send_request*                       OpenAI
scripts.llm.request_llm_inference_claude:send_request*                       Claude
scripts.llm.request_llm_inference_any_server:send_request*                   任意の OpenAI 互換サーバー
scripts.llm.llm_manager:*                                                    プロンプトを生成する関数
```

ローカル（llama.cpp）のリクエストは、どのモジュールから送信しても `LlamaCppClient` を経由する。
クラウドと互換サーバーへのリクエストは経由しない。

## 送信関数はモジュールごとに別の関数

| リクエスト | 送信元のモジュール（`scripts.llm.…`） |
| --- | --- |
| 会話・語り・依頼の進行・売買・エピローグなど | `llm_manager` |
| 戦闘の審判（戦闘の判定をする LLM 呼び出し） | `llm_manager_battle` |
| 世界の生成（`create_world_overview` / `create_story` / `create_settlement_detail` / `settlement_quest_generator`） | `llm_manager_world_generate` |
| キャラクターの作成（`create_character` / `create_look`） | `llm_manager_character_create` |

それぞれのモジュールに `send_request` が定義されている（`llm_manager_character_create` 以外には `send_request_with_no_structure` もある）。
実体は、プロバイダの関数を `scripts.llm.output_language.localized_request`（出力言語の指示を追加するラッパー）でラップしたもの。
`__wrapped__` をたどると、どれも同じプロバイダの関数に行き着く。
`llm_manager:send_request` だけをラップしても、戦闘・世界の生成・キャラクターの作成のリクエストには適用されない（VERIFICATION.md [§3.100](../verification/3.100.md)）。

### 送信関数の再作成

`AIManager.set_ai_models` が、送信関数7つを新しいラッパーに置き換える。
タイトル画面の「開始する」を押したときと、世界の生成画面に入ったときに、毎回メインスレッドで実行される。

- それまでに適用したラッパーは失われる。ローダは `set_ai_models` の直後に再びラップする
- `set_ai_models` の実行中にラップしない。プロバイダの元の関数もラッパーに置き換わり、以後の再作成でも内側に残る
- 出力言語のラッパーは `functools.wraps` で `__dict__` をコピーする。内側にローダのラッパーがあると、ローダの管理用の属性（`__instantale_patch__` など）もコピーされ、ゲームの関数がローダのラッパーと誤認される
- ローカルでは、タイトル画面が表示された時点の送信関数はプロバイダの元の関数のまま。「開始する」を押した後に、モジュールごとのラッパーになる
- ローカルの `send_request_with_no_structure` は、「開始する」を押した後も、`llm_manager`・`llm_manager_battle`・プロバイダの属性が同じ関数を指す

起動直後は、`llm_manager` が import 済みでも `send_request` はまだ定義されていない。
ローダはこの属性を監視し、定義された時点でラップする。

## プロバイダは1つだけ import される

使用するプロバイダの `request_llm_inference_*` だけが `sys.modules` に登録される。
ローダの `llm.is_cloud_runtime()` はこれを参照して判定し、クラウドなら `LlamaCppClient` を対象とする保留中のフックを取り消す（TECH.md [§3.4](../tech/lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)）。
プロバイダ名は、ラップした元の関数の `__module__` から取得できる。

| | Gemini | OpenAI / Claude |
| --- | --- | --- |
| 送信関数 | `send_request(manager_name, message, structure, model=None, max_tokens=30000, timeout=None)` | 同じ |
| クライアント | `google.genai` の `Client` | `openai.OpenAI` / `anthropic.Anthropic` |
| 既定のモデル | `gemini-3.5-flash` | `gpt-5.4-nano` / `claude-sonnet-5` |
| 応答の受信 | ストリーミング（`_stream_and_collect`）。スキーマに合わない部分だけを最大3回まで修復する | API の構造化出力を使う。Claude だけは、検証を通らない応答を合計3回まで送り直す（「送信と待ち」） |
| スキーマの説明 | プロンプトにも追加する（`SCHEMA_IN_PROMPT = True`） | 追加しない |

- 使うモデルは、起動時に `set_ai_models` が `config.json` の `ai_setting.llm_inference` で決める。`cloud_api_key` と `cloud_subscription` 以外の値は、すべて内蔵の llama.cpp として扱われ、`local_model_setting.local_llm.name` のモデルを使う。API キーのプロバイダは、互換サーバーも含めて `cloud_model_setting.cloud_llm` のモデルを使う
- 任意の OpenAI 互換サーバー: `config.json` の `cloud_model_setting.any_server` の `base_url` と `models` へ、`openai.OpenAI` の `beta.chat.completions.parse` で送信する。既定の送信先は `http://localhost:1234/v1`。スキーマは `response_format` で渡され、プロンプトには含まれない
- 内蔵の llama.cpp でも互換サーバーでも、スキーマに件数の上限が無い配列では、LLM が要素を出力し続けることがある（`139_`。VERIFICATION.md [§3.135](../verification/3.135.md)）
- Claude では依頼の生成（`random_quest_generator`）が失敗する。スキーマから作られる文法が大きすぎるため API が 400 を返し、ゲームは再送を繰り返した後、待機状態のまま停止する。`136_` は、スキーマを小さくして送信する（VERIFICATION.md [§3.88](../verification/3.88.md)）
- openai / anthropic の SDK のリソース（`client.messages` など）は、作成時のクライアントの `post` を保持する。後からクラスの `post` をラップしても適用されない。ローダは、注入の最後に `post` を取得し直させる（TECH.md [§5.3](../tech/llm.md#53-llm-の共通モジュールllm)）

## 自分でフックするとき

- ローカルでは、`send_request` と `chat` の両方で本文を書き換えると二重に適用される。`send_request` は別スレッドで `LlamaCppClient` を呼ぶので、スレッドごとに1回だけ処理する制御では、二重の適用を防げない
- ストリーミングの経路は `_post_with_model_loading_retry` を通らない。`prompt` と `json_schema` の両方を参照できるのはこの関数だけだが、実際のリクエストは `chat` を経由する
- 1回の推論が複数のフックから記録される。件数は、ログの行数ではなく、タイムスタンプで重複を除いて数える
- `output_data/` の記録は `send_request*` の中（`save_output_log`）で保存される。`chat` で書き換えた内容は反映されない
- `manager_name` に独自の名前を渡すと、`output_data/<世界>/<PC>/<manager_name>/N.json` に記録が残る

## 本文の形式

- `message` は `[{"role": "user", "content": ...}]` のリスト。文字列をそのまま渡すと `TypeError` になるが、別スレッドで発生するので、呼び出し元では戻り値が返らないことしか分からない
- `send_request_with_no_structure` は `str` を返す
- 本文はデコード済みの文字列。改行と日本語は、そのままの文字で含まれる
- `quest_event_log` は文字列。区切り文字列（「〈プレイヤーの入力〉」）で分割する
- `messages` には、同じ内容のメッセージが連続して含まれることがある。隣り合う要素の `(role, content)` を比較して除去できる
- ローカルでは、`json_schema` と同じスキーマが Python の辞書の repr として本文にも含まれる。構造は grammar が強制するので、本文に必要なのはフィールド名・選択肢・参照先の型名だけ
- その repr は `ast.literal_eval` では切り出せない（終端の位置が分からない）。再帰下降パーサが必要

```
元:   {'$defs': {'Location': {'properties': {'name': {'title': 'Name', 'type': ...
後:   Location: name, kind:∈{shop,inn}
      Area: name, locations:Location[], atomosphere:∈{tense,normal}, note?
```

## 送信と待ち

`send_request*` は、送信を別スレッドで実行し、呼び出し元のスレッドで応答を待つ。
実装はどのプロバイダでも同じ（VERIFICATION.md [§3.92](../verification/3.92.md)）。

| 内部の関数 | 動作 |
|---|---|
| `send_request_on_id` | 送信スレッドで実行される関数（スレッド名 `Thread-N (send_request_on_id)`） |
| `send_request_on_id_main_body` | SDK を呼び出し、応答を `response_from_llm` に代入する。`backoff.on_exception(expo, Exception, max_tries=32, giveup=should_give_up, base=1, factor=1.1)` でラップされている |
| `count_request_wait` | 制限時間内に `finished_event` が設定されなければ「リクエストを再実行」のボタンを表示する |
| `show_llm_regenerate_button` / `raise_regenerate_flag` | ボタンを表示する / 押されたら再送のフラグを `True` にする |

- 待機の終了条件は `response_from_llm` だけ。値を代入すると待機はすぐに終わる。`finished_event` はボタンのタイマー用で、設定しても待機は終わらない
- 待機の終了後、`send_request*` は応答の要素を添字で参照して返す。添字で参照できないオブジェクトを代入すると `TypeError` になる
- 送信スレッドが例外で終了すると、再実行のボタンを押すまで待機が続く。ボタンは同じ内容を再送するので、再送で解消しないエラーでは再び待機したままになる
- `should_give_up` は 4xx でも `False` を返し、最大32回まで再送する。ローダの `stalls` は、4xx なら3回目で再送を打ち切り、行動を中断させる（TECH.md [§5.12](../tech/jobs.md#512-ワーカースレッドが異常終了したときの待機instantale_modloaderstalls)）
- `timeout` を渡しても待機は打ち切られない。制限時間を過ぎても、応答が完了するまで待つ（VERIFICATION.md [§3.101](../verification/3.101.md)）

Claude の構造化出力は `scripts.llm.claude_structured:request_structured` が送る。`max_tokens` は 16384（VERIFICATION.md [§3.178](../verification/3.178.md)）。

| 応答 | 動作 |
|---|---|
| `stop_reason` が `refusal` / `max_tokens` | 再送せずに `StructuredOutputError` を送出する。ワールドの生成中なら、生成ごと失敗する。`max_tokens` は `136_` が上限を広げ、1回だけ再送する（VERIFICATION.md [§3.71](../verification/3.71.md)） |
| JSON が返却型の検証を通らない（`schema_enforcement_failed` で途切れた応答を含む） | 検証の誤りをプロンプトに添えて再送する。送信は合計3回までで、3回とも通らなければ `StructuredOutputError` |

## 依頼1件に関わるリクエスト

| リクエスト | 役割 | 討伐を前提とする文 |
| --- | --- | --- |
| `random_quest_generator` / `settlement_quest_generator` | 依頼の生成 | 有 |
| `quest_starter` / `_with_party` | 開始の語りと最初の選択肢 | 無 |
| `quest_referee_with_free_action` / `quest_referee` | 毎ターンの進行 | 有 |
| `field_event_evaluator` | 入力を「確定」か「確率判定」に振り分ける（[§2.9](quest.md)） | 無 |
| `quest_referee_event_resolve` / `_event_rewrite` | 出来事の結末と効果 | 無 |
| `quest_summarizer` ほか | 帰還後の要約 | 無 |

## プロンプトの文と返却型の不一致

ゲームのプロンプトには、返却型に無い値やフィールドを要求する箇所がある。
英語のプロンプトにも、同じ誤りの多くがある。
`153_` が修正する（VERIFICATION.md [§3.155](../verification/3.155.md)）。

| リクエスト | プロンプトの文 | 返却型・実際の動作 |
| --- | --- | --- |
| `quest_referee_event_resolve` | 効果に `'miss'` / `'escaped'` を使え | damage / heal / get_item / text_status_effect / start_battle / no_effect だけ |
| `quest_referee_with_free_action` | `move_and_battle` / `move_and_event` を優先せよ | `turn_resolution` に無い。移動は `move_to` |
| アイテムを生成するもの（依頼の生成2つ・`shop_item_generator_ordinary`・`master_ai_item_generate`） | 液状の生物の一部は `liquid_material` | 素材の `sub_type` に無い |
| 難易度・価値を記載するもの | N/70、最高が 70 | ゲームの上限（`QUEST_DIFFICULTY_VALUE_MAX`）は 76 で、終盤の街では 76 まで出現する（[§2.9](quest.md)） |
| `settlement_quest_generator` | 想定段階: ゲーム序盤 | どの街でも同じ固定の文。同じリクエストの難易度・現在の段階と矛盾する |
| 敵を生成するもの（依頼の生成2つ・`colosseum_enemy_generator`） | `trait` は無いこともある | 必須 |
| スキルを生成するもの（`npc_detail_generater` / `master_ai_npc_generater` / `skill_train_manager` / `skill_learn_manager`） | `usefulness` を 1〜30 で評価 | フィールドが無い。有用性はゲームが計算する（`get_item_skill_usefulness`） |
| `create_skill` | `name`・`element`・`description`、効果にバフ/デバフ | フィールドは `effects`・`skill_type`・`max_uses`・`usefulness`。効果は instant_damage / instant_heal / text_status |
| `epilogue_pre_evaluator` | `weight` | `weights`。`difficulty` の値もプロンプトに書かれていない |
| `epilogue_generator` | （幸福度の値が書かれていない） | fulfilled / content / ordinary / unfulfilled / miserable |
| `free_facility_generate` | 「アイテムの外見は英語」と「表示される文はすべて日本語」の両方を指示している | 外見も日本語で返る。アイテムを受け取る手順が DSL に無い |
| `item_craft_generator` | `'byproduct'`、現在の場所を考慮せよ | `byproducts`。場所は渡されない。必須の `performance`・`description` の説明が無い |
| `conversation_facilitator_after_retrieval` | True のとき残りは全て無とする | `type` は必須。`new_offer` の説明が無い |
| `guard_npc_generator` | `personality`・`look_description`、`category` は老若男女 | どちらのフィールドも無い。`category` は monster / human_female / human_male。`race`・`size` の説明が無い |
| `life_detail_setter` | `npcs` は空でもよい | `npc`（1人・必須） |
| `get_sentence_sought` | 具体的な「休憩」内容 | 「求刑」の誤字。数値のフィールドは `sentencing_request` |
| ローカルのプロンプトの冒頭 | 必ず日本語で出力 | 英語で書くフィールドの指定と矛盾するが、英語のフィールドは英語で返っている |

難易度を 76 より上げても、強くなるのは敵だけ。
報酬・才能点・アイテムの値段と強さは、76 のときの値が上限になる（VERIFICATION.md [§3.112](../verification/3.112.md)）。

## 2.12.1 設定欄の起動引数のうち `--ctx-size` は反映されない

設定画面の「サーバーパラメータ」は `config.json` の `ai_setting.server_parameters.<バックエンド名>` に保存され、`llama-server` の引数に追加される。
`--ctx-size` だけは取り除かれ、ゲームが決めた値が使われる。

```text
設定欄の値     --n-gpu-layers 999 --parallel 2 --ctx-size 32768 --cache-reuse 256
実際の起動引数 ... --ctx-size 16384 ... --n-gpu-layers 999 --parallel 2 --cache-reuse 256
```

- 有効なのは、選択中のバックエンド（例 `llama-cpp-completion-cuda`）の `server_parameters` だけ。`self_server` は任意の互換サーバー用、`environment_setting` は環境変数
- ゲームが読み書きするのは `%LOCALAPPDATA%\Darmabeko\Instantale\config.json`。インストール先の `config.json` は初期値のテンプレート
- サーバーを起動する `LlamaCppSidecar.start` の `additional_params` はリスト

## 2.12.2 `--parallel` は KV キャッシュの割り当て方を変える

指定しなければ、4スロットが1つの KV キャッシュを共有する。
指定すると KV キャッシュがスロットごとに分割され、1スロットのコンテキスト長が `n_ctx ÷ parallel` になる。

| 起動引数 | `kv_unified` | `n_ctx` | `n_ctx_seq`（1リクエストのコンテキスト長） |
| --- | --- | --- | --- |
| `--ctx-size 16384`（ゲームの既定） | true | 16384 | 16384 |
| `--ctx-size 16384 --parallel 1` | false | 16384 | 16384 |
| `--ctx-size 65536 --parallel 4` | false | 65536 | 16384 |
| `--ctx-size 32768`（`--parallel` なし） | true | 32768 | 32768 |

共有に戻すには、`--parallel` の指定を削除する。
メモリの確保量への影響は VERIFICATION_LOG.md [§2.48](../verification/2.48.md)。

## 2.12.3 プロンプトのモジュールは言語ごとに別

| 言語 | パッケージ | モジュール |
| --- | --- | --- |
| 日本語 | `scripts.llm` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` / `llm_manager_free_facility` |
| 英語 | `scripts.llm.english` | `llm_manager_free_facility` を除く4つ |
| 繁体字 | `scripts.llm.traditional_chinese` | 英語と同じ4つ。プロンプトの内容は未確認 |
| ロシア語 | 無い | 英語のモジュールを使う。`localized_request` が、ロシア語で書く指示（`RUSSIAN_OUTPUT_RULE`）を追加する |

- 使用しない言語のモジュールは、import されていても `send_request*` が None のまま。import されているかどうかでは、使用中の言語を判定できない
- 日本語用の関数だけをラップすると、英語表示ではラッパーが1回も呼ばれない。ローダは `llm.MANAGER_SEND_TARGETS`（日本語用）と `llm.LANGUAGE_SEND_TARGETS`（言語別）の両方をラップする
- 英語のプロンプトは日本語の訳ではなく、別に書かれた文。日本語の文を検索して置換する MOD の処理は一致しない
- 同じ名前の関数は、引数も日本語用と同じ（確認したのは一部の関数）
- どの言語のプロンプトかを示す値は無い。呼び出し側のモジュールが import 時に束縛したモジュールで決まる
- 言語コードは `scripts.languages.language`（`ja` / `en` / `zh-Hant` / `ru`。[§2.29](language.md)）。世界は言語ごとに分かれ、世界の一覧には表示言語と一致する世界だけが表示される

### 英語に無い関数

| モジュール | 日本語の関数の数 | 英語の関数の数 | 英語に無い関数 |
| --- | --- | --- | --- |
| `llm_manager` | 85 | 79 | `beginners_hall_facilitator` / `colosseum_battle_summarizer` / `colosseum_enemy_generator` / `quest_referee` / `quest_referee敵対モデルの出力あり` / `russian_roulette_dealer` |
| `llm_manager_battle` | 9 | 6 | `referee_enemy_new` / `referee_member_new_new` / `referee_player_any_input_new` |
| `llm_manager_world_generate` | 9 | 9 | |
| `llm_manager_character_create` | 5 | 5 | |

英語表示でもゲームのコードから参照されるのは、次の3つ。

| 関数 | 呼び出される操作・時点 | 英語表示での動作 |
| --- | --- | --- |
| `colosseum_enemy_generator` | 闘技場の「試合に出る」→「申し込む」 | `AttributeError` で処理が中断し、試合が始まらない |
| `colosseum_battle_summarizer` | 闘技場の試合に勝った後 | 同じく `AttributeError` で処理が中断する |
| `russian_roulette_dealer` | 賭博場（`gambling_hall`）のロシアンルーレット | 未実装の選択肢なので呼ばれない |

`colosseum_battle_summarizer` は、リクエストを `guard_battle_summarizer` の名前で送信する（`on_request` の `req.manager_name`）。

### 未確認

- 英語に無い関数のうち上の3つ以外が、英語表示で呼ばれるか
- 繁体字のモジュールに、上の3つの関数があるか
