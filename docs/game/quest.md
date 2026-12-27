# 2.9 依頼

## 要点

- 依頼のデータは3か所にある。プレイ中にゲームが参照するのは `app.world.quests`、セーブに保存されるのは `app.save_data_dict['quests']`（§2.9.1）
- 依頼の生成と表示には、ゲームの画面を使う。マネージャの引数を自分で組み立てて `quest_type` の値を取り違えると、`KeyError` になる
- 依頼中の1ターンの内容は、審判（依頼の進行を判定する LLM 呼び出し。`quest_referee_with_free_action`）の戻り値 `turn_resolution` で決まる
- 街の施設・住人と最初の依頼3件は、その街を初めて訪れたときに生成される

## 2.9.1 データの置き場所

| 格納場所 | 内容 | 書き出し先 |
| --- | --- | --- |
| `app.world.quests` | `{id: Quest}`。現在のプレイの全依頼 | 無し |
| `app.save_data_dict['quests']` | `{id: dict}`。現在のプレイの全依頼 | `savedata.json` |
| `app.world_dict['quests']` | `{id: dict}`。世界を生成した時点の依頼 | `world_data.json` |

ゲームは `app.world.quests` に書き込まれた値を、ほかの2か所へコピーしない。

| 目的 | 書き込み先 |
| --- | --- |
| プレイ中だけ変える | `app.world.quests`。ロードすると失われるので、ロードのたびに書き込む |
| ロードした後も保持する | `app.world.quests` と `save_data_dict['quests']`（`ui.set_quest_value` / `ui.quest_stores`） |
| 難易度を変える | 上と同じ。`random_quest_generator` に渡す難易度は、プロンプトにだけ反映される |

`world_dict` には書き込まない。
同じ世界で新しく始めた主人公にも適用されるため。
新しく追加された依頼の id を検出するときは、`app.world.quests` と `save_data_dict['quests']` の両方を調べる。

`get_quest_difficulties(area, world)` は `app.world.quests` を参照する。
店の品揃え・価格・敵の強さはこの関数の戻り値から決まるので、`app.world.quests` に書き込んだ難易度はそれらにも反映される（[§2.13.1.1](shops.md#21311-品揃えの段階はエリアの依頼の難易度で決まる)）。

### 依頼の項目

| 項目 | 内容 |
| --- | --- |
| `quest_title` / `request_summary` / `client_statement` / `area` / `events` / `enemies` / `boss` | 依頼を生成する LLM の出力（返却型 `QuestStructure`） |
| `client_name` | 名前の文字列。世界に存在する NPC とは関連付けられていない。「役職・名前」「名前」「役職だけ」などが混ざる |
| `neighboring_settlement_id` | 依頼の終了後に帰還するエリアの id。依頼を受けたエリアと違うことがある |
| `quest_area_id` | ダンジョンのエリアの id。依頼1件ごとにエリアが1つ追加される |
| `config.status` | `incomplete` / `completed`。完了した依頼のデータも削除されない。放棄したときの値は未確認 |
| `quest_type` | `normal_quest` など。`QuestChoiceManager` に渡す `settlement_quest` / `story_quest` とは値の体系が違う |

受けている依頼（`current_quest_data`）をセーブに書き出すとき、ゲームは `quest_type` を書かない。
依頼の途中のセーブをロードすると `normal_quest` になり、ストーリークエストを達成しても `story_quests` は `incomplete` のまま残る（MOD なしで再現。`152_fix_small_bugs` が直す。VERIFICATION.md [§3.153](../verification/3.153.md)）。
ロードした後の `current_quest_data` は、`world.quests` / `story_quests` の `Quest` とは別の実体になる。

依頼のデータに独自の項目を追加しない。
MOD の記録は `state\` に保存する。

## 掲示板

掲示板の選択肢は `DisplayQuestChoice` が構築する。
表示されるのは、主人公が現在いるエリアの `quests` にある `incomplete` の依頼（`neighboring_settlement_id` は参照されない）。
「クエストを探す」は、未完了の依頼が2件より少ないときだけ表示される。

| ボタン | spec |
| --- | --- |
| 街の依頼 | `QuestChoiceManager('settlement_quest', id)`。`world.quests` を id で検索する |
| ストーリークエスト | `QuestChoiceManager('story_quest', id)`。`story_quests` を id で検索する。id は0から始まり、街の依頼の id と重複する |
| クエストを探す | `QuestSearchManager()` → `DisplayQuestChoice.generate_random_quest()` |

MOD から掲示板を開くときは、`DisplayQuestChoice` を `process_choice` に渡す。

### 掲示板で作った依頼と、それを消す

`ui.remove_quest(app, quest_id)` を使う。
`world.quests`・街の `Area.quests` のリスト・`save_data_dict['quests']`・ダンジョンのエリア（`world.areas` と `save_data_dict['areas']`）の5か所から削除する。
`save_data_dict` のデータが残っていると、ロードのときに依頼が復元される。
削除した依頼とエリアの id は再利用されない（VERIFICATION.md [§3.169](../verification/3.169.md)）。

## 街の生成と依頼の難易度

世界を生成した時点で存在するのは、街の名前・概要・接続だけ。
主人公がその街へ初めて移動したとき、`AreaMoveManager.method_1` が施設 → 住人 → 依頼3件 → BGM の順に生成し、`level_of_detail` が1になる。

依頼の難易度の範囲は街の id で決まり、プレイヤーのレベルや物語の進行段階には影響されない。

| 街の id | 0 | 1 | 4 | 2 | 5 | 7 | 3 | 6 | 8 | 9以降 |
|---|---|---|---|---|---|---|---|---|---|---|
| 難易度 | 1〜5 | 3〜10 | 11〜18 | 19〜27 | 28〜36 | 37〜46 | 47〜56 | 57〜66 | 67〜76 | 1〜76 |

最初の3件は `random.sample`、「クエストを探す」は `random.randint` で同じ範囲から難易度を選ぶ（id が9以降の街の「クエストを探す」は未確認）。

## 生成でよく起きる失敗

| 失敗 | 原因 | 対処 |
| --- | --- | --- |
| 必須の施設（宿・ギルド・役場・診療所・雑貨店）の無い街が生成される。Claude Haiku で多い | プロンプトには必須と書かれているが、返却型では強制されず、ゲームも検証しない。プロンプトが、返却型の `type` に無い値 `facility` を書くよう指示している | `153_`（VERIFICATION.md [§3.155](../verification/3.155.md)） |
| ローカル LLM で依頼の生成が終わらない（掲示板の依頼と、町を作るときの依頼） | 返却型の敵の配列に件数の上限が無く、モデルが敵を出力し続けてコンテキスト長を使い切る | `139_`（VERIFICATION.md [§3.81](../verification/3.81.md)） |
| LLM の応答に書かれた住人が世界に存在しない | ゲームが `residents` を世界のデータに追加しない（`adventurers` は追加する） | なし |

## 1つの依頼の流れ

```text
QuestChoiceManager → QuestStartManager.start_quest()     app.current_quest_data = <Quest>
  → QuestPhaseManager                                    審判が1ターンごとに次の処理を決める
       ├ BattlePhaseManager → LootPhaseManager           戦闘と戦利品
       ├ QuestEventManager                               フィールドイベント
       └ QuestEncounterFinalBoss                         最終ボスとの邂逅（「挑む」）
  → QuestEndManager                                      「帰還する」。報酬の処理まで完了する
```

- 戦利品（「漁る」）の処理は、依頼の完了より前に実行される
- 完了後、主人公は帰還先のエリアの入口に配置される。入口の選択肢は移動だけで、会話や馬車のボタンは無い。町に戻ったかどうかを、これらのボタンの有無で判定しない
- 依頼を受けたエリアと帰還先のエリアが違うと、主人公の区画（`current_node`）が移動前の値のまま残る（VERIFICATION.md [§3.150](../verification/3.150.md)）

## 審判

### 戻り値

```text
game_master_statement
  narration         地の文
  move_to           依頼のエリアの地点の名前 / None
  turn_resolution   type の値で項目が変わる
      battle / encounter_final_boss    enemies（名前のリスト）を持つ
      field_event / take_a_rest / nothing_happens / call_free_action
      retire_from_the_quest / return_after_completion
party_member_statements   [{speaker, statement}]
```

`turn_resolution` を差し替えたコピー（`model_copy(update=…)`）を返すと、ゲームは差し替えた内容で処理を進める。

### 審判が選べる候補

審判の返却型は毎ターン再構築され、敵とフィールドイベントの候補は、未消化のものだけになる。
候補が無くなると、`field_event` は返却型の選択肢から除かれる。
最終ボスが残っている間、`return_after_completion` は返却型の選択肢に含まれない（倒した後は未確認）。

未消化の敵とフィールドイベントは、引数 `quest_data`（`app.current_quest_data`）から取得できる。

| 項目 | 内容 |
| --- | --- |
| `remaining_miniboss_list` / `remaining_boss_list` / `remaining_event_list` | 未消化の敵・イベントの名前のリスト。中ボスは戦闘が始まった時点で除かれる |
| `remaining_normal_battle_count` | 雑魚敵との戦闘の残り回数 |
| `boss` | `{"type": "boss", "data": {"name": …}}`。名前は `data` の中の `name` |
| `area.locations` | 地点の名前のリスト。入口（「<エリア> - 入口」）は含まない |

### 返却型で強制されない規則

次の規則は返却型で強制されないので、審判が守らないことがある。

| 規則 | 実際の挙動 | 強制する MOD |
| --- | --- | --- |
| 中ボスを最終ボスより先に出す | 中ボスを残したまま最終ボスに到達することがある | `412_` |
| 地点を順番に進む（プロンプトにも書かれていない） | 地点を飛ばすことも、前の地点に戻ることもある | `414_` |

- `move_to` が現在地と同じなら移動しない。移動と邂逅が同じ応答で返ると、移動の後に邂逅が処理される
- 審判の応答に同じ最終ボスが2体含まれると、敵のキーは `<名前>1`・`<名前>2` になる。敵の画像は `start_battle` が返った後に描画される

### 依頼中の選択肢

押した選択肢の文字列はそのまま審判の引数 `player_action` に渡され、`quest_log` に記録されて以後のプロンプトにも含まれる。
選択肢を生成させるプロンプトは5つある: `quest_starter`・審判・`quest_battle_log_summarizer`・`field_event_evaluator`・`quest_referee_event_resolve`。

## フィールドイベントの成否判定

```text
QuestEventManager
  → field_event_evaluator            certain_success / certain_failure / roll_required
                                     roll_required なら credibility(1-10) と reference_attribute(6能力値のどれか)
  → ゲームが成功の確率に変換し、乱数で判定する
  → quest_referee_event_resolve      成功・失敗だけを受け取り、結末の文を生成する
```

- 確率の上限は `credibility × 10 + 20`（%）。約半分の判定ではこの値になり、残りは2〜40低い。低くなる条件は未確認（VERIFICATION.md [§3.17](../verification/3.17.md)）
- プロンプトに能力値は含まれず、LLM は能力値を参照せずに `reference_attribute` を選ぶ。能力値が高くても確率は上がらない（`313_` が変える）
- 9割以上の入力が `roll_required` と判定される

依頼の外の自由入力は別の仕組みで処理され、確率は LLM が決める（[§2.26](conversation.md#226-依頼の外の判定マスターai-の-roll_the_dice)）。
