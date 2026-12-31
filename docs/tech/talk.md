# 会話

## 3.3.36 会話のイベントの前後に処理を追加する（`talks`）

```python
from instantale_modloader import talks

talks.on(owner, ctx, (talks.TURN, talks.TURN_IN_QUEST), after=fn)       # プレイヤーの入力1回の処理の後（依頼中の会話も）
talks.on(owner, ctx, (talks.FINISH,), before=fn, after=fn, always=True) # 会話の終了処理の前後
```

`apply()` の中で登録する。
引数 `enter` / `leave` も使える。
登録の規則と `call` の共通の属性は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)。

| 種類 | フックする関数 | 呼び出される時点 |
|---|---|---|
| `TURN` | `ConversationPhaseManager.conversation_continued` | プレイヤーが1回入力した後（ワーカースレッド）。`orig` の中で相手の返答が表示される |
| `TURN_IN_QUEST` | `ConversationInQuestPhase.conversation_continued` | 依頼中の会話で、`TURN` と同じ時点 |
| `END` | `ConversationEndManager.execute` | 「会話を終了する」を押した直後。`orig` の中で `FINISH` の関数が呼び出される |
| `FINISH` | `ConversationEndManager.finish_conversation` | 会話の終了処理。LLM による要約を含み、最大120秒かかる（GAME.md [§2.5](../game/conversation.md#25-会話)） |

| 属性 | 内容 |
|---|---|
| `call.partner` | 会話の相手の id。取得できなければ None |
| `call.choice_text` | ゲームの関数の引数 `choice_text`。`FINISH` の場合と、取得できない場合は None |
| `call.app` / `call.obj` | app / マネージャ |

- 会話の相手は `call.partner` で取得する。`app.in_conversation` は `FINISH` の `orig` の中で解除されるので、ローダが `orig` の前に取得した値を `call.partner` に保存している
- 前後の処理の外では `talks.partner_of(app)` で取得する
- `modnpc` の `on["conversation_start"]` / `["conversation_end"]`（[§5.7](modnpc.md)）は、登録した NPC ごとに1回呼び出される別のコールバックで、`talks` とは関係しない

ローダのラッパーは、最初に登録した MOD の適用時に追加される。

### 相手がまだ主人公に気づいていない会話

離れた所から様子を見ているだけの会話も、ゲームの処理では普通の会話として始まり、終わる。
「依頼から戻って最初の会話」のように、相手と話したことを数える MOD は、そのような会話を `talks.unnoticed(app)` で除外する。

```python
talks.declare_unnoticed(owner, ctx, fn)   # 会話を作る側（apply() の中）。fn(app) -> 真偽
talks.unnoticed(app)                      # 数える側。True なら、相手はまだ気づいていない
```

- `FINISH` の `before` の中でも使用できる。`after` では会話の履歴が消去されているので、`before` で取得する
- 登録が無い場合は False を返す。`fn` が例外を送出した場合は False として扱う

検査は `test_window_c4.py`。

## 3.3.16 会話の要約リクエストに判定を追加する（`talk_summary`）

ゲームは会話を終了するときに、会話の全文を LLM に要約させる（GAME.md [§2.25](../game/conversation.md#225-会話の記憶current_log--relationship--life_log)）。
そのリクエストには、相手の人物像・プレイヤーへの感情・会話の全文が既に含まれている。
会話の内容から何かを判定する MOD は、このリクエストに項目を追加すれば、LLM を別に呼び出す必要がない。
別に呼び出すと、会話が終了するまでの待ち時間がその分だけ延びる。

```python
talk_summary.install(ctx, write)                          # apply() の中で呼び出す。複数の MOD が呼び出しても、フックは1つ
talk_summary.ride(owner, ctx, begin, settle, fields)
#   begin(talk) -> 指示文 / None（この会話の要約には項目を追加しない）
#   settle(talk, answer)   要約の応答が返った後に呼ばれる。answer はその MOD の項目だけの辞書 / None（応答を取得できなかった）
#   fields      {"項目名": 型}（int / str）
```

`talk` は1回の要約につき1つの辞書で、項目を追加したすべての MOD に同じ辞書が渡される。

| `talk` のキー | 内容 |
|---|---|
| `app` / `character` / `messages` | app・相手のキャラクター・会話の全文 |
| `npc_id` / `name` / `player` | 相手の id・相手の名前・主人公の名前 |
| `lang` | プロンプトの言語（`ja` / `en`）。指示文の言語を選ぶのに使う |
| `status` / `detail` | 結果と補足 |

| `status` | 意味 |
|---|---|
| `"answered"` | 応答を取得できた |
| `"not_sent"` | 要約のリクエストが送信されなかった |
| `"no_structure"` / `"no_system"` / `"cannot_extend"` | リクエストに項目を追加できなかった |
| `"retried"` | 項目を追加したリクエストが失敗し、元のリクエストを再送した |
| `"unreadable"` | 応答を読み取れなかった |

- 項目名は MOD 間で重複させない。先に登録した MOD の項目名と重複すると、後から登録した MOD の項目はその回の要約に追加されない（`errors` に記録される）
- `begin` が例外を送出すると、その回の要約だけ、その MOD の項目を追加しない。`settle` の例外はログに記録するだけで、どちらの場合も登録は残る
- `settle` で書き込んだ好感度は、その会話の終了時に生成される感情の文に反映される。ゲームは `settle` の後に感情の文を生成する

`talk_summary.player_engaged(messages)` は、プレイヤーが発言したか、会話の開始と終了以外の行動をしたかを返す。
会話の開始と終了の行は、日本語の記法（`TRIVIAL_ACTIONS`）と、`TRIVIAL_LINES` のゲームの翻訳（英語は `<Action: Talk>` / `<Action: End Conversation>` / `<Action: End Trade>`。[§5.17](i18n.md)）で判別する。
`action_of(文)` は `<行動: …>` の「…」の部分を返す。
日本語の記法だけに対応し、`<Action: Talk>` には None を返す。

| 実装 | 理由 |
|---|---|
| 指示文は、先頭の system の末尾に登録順で追加する | system を先頭にしか配置できないチャットテンプレートがある |
| 失敗したら、元のリクエストを1回だけ再送する | 要約が失われるのを防ぐ。再送は MOD の数によらず1回 |
| 追加した項目を取り除いた応答をゲームに返す | 要約の記録・会話の記憶・セーブに判定の結果を含めない |

検査は `test_talk_summary.py` と `test_i18n_game_match.py`。

## 3.3.8 会話で上がる好感度の上限（`talk_affinity`）

好感度を関係の進行度として使う MOD は、特定の NPC について、会話で上げられる好感度の上限を低くできる。
会話だけで好感度が最大まで上がり、MOD が用意したイベントが発生しなくなるのを防ぐ。

```python
talk_affinity.limit(owner, ctx, fn)          # NPC の好感度を制限する MOD が、apply() の中で呼び出す。fn(app, npc_id) -> 上限 / None
value, by = talk_affinity.ceiling(app, npc_id, 自分の上限)   # 好感度を上げる MOD が、上げる直前に呼び出す

talk_affinity.include(owner, ctx, fn)        # MOD の NPC を対象に加える側。fn(app, npc_id) -> 会話で好感度を変えてよいなら真
talk_affinity.included(app, npc_id)          # 好感度を変える側。対象に加えられた MOD の NPC か
```

- `ceiling` は、自分の上限と登録された上限のうち最小の値を返す。`by` はその値を指定した登録元で、自分の上限が最小なら None
- 上限を低くすることだけができる。上限を高くすることも、好感度の低下を止めることもできない
- 好感度を変える MOD（`337_`）は、仲間にできない MOD の NPC を対象にしない。`935_` の住人のように継続して会話する NPC は、登録元の MOD が `include` で対象に加える
- 登録は登録元ごとに1つ。`fn` が例外を送出した場合は、上限の指定が無いものとして扱う

検査は `test_talk_affinity.py`。
