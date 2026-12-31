# 会話と記憶

## 2.5 会話

会話は画面の種類ではなく `app` の状態（`app.in_conversation`）で、終了処理を実行しないと終了しない。

### 会話画面の選択肢

- 必ず「会話を終了する」が表示される。spec は `ConversationEndManager(app, in_conversation_id, finisher, end_text)` で、`args[0]` が会話相手の id
- 会話中の `app.buttons` は通常「会話を終了する」1個だけ。MOD の選択肢はその前に挿入する（TECH.md [§3.3.14](../tech/choices.md)）
- 施設の所有者と話すと、先頭に施設の機能を開くボタンが追加される。対象の施設の種類は `conversation_start_method_3` にハードコードされていて、施設の `choices` は参照されない（VERIFICATION.md [§3.105](../verification/3.105.md) / VERIFICATION.md [§3.114](../verification/3.114.md)）

| 施設の種類 | 追加されるボタンの spec |
| --- | --- |
| `general_store` / `specialty_shop` / `medical_facility` | `ShoppingStartManagerRemake`（`売買する`） |
| `blacksmith` | `EquipmentReinforcementStart` |

### 画面の判別

文字列ではなく、表示中のボタンの spec のクラス名で判別する。

| 判別に使うクラス | 意味 |
| --- | --- |
| `ConversationEndManager` がある | 会話画面 |
| `DisplayTalkChoice` がある | 会話相手を選べる。施設のルートメニュー |
| どちらも無い | それ以外。依頼の一覧（`QuestChoiceManager`）や自由生成施設（[§2.21](facility.md)）など |

どちらのクラスのボタンも無い画面を、既知の画面として処理しない。

「行動」のメニューは `app.buttons` とは別の仕組みで表示される（`toggle_to_action_in_conversation` / `toggle_from_action_in_conversation` / `start_battle_with_in_conversation` / `show_npc_item_window`）。

### 会話を始める

```python
app.process_choice(ConversationStartManager(app, npc_id), npc_name)
```

プレイヤーが NPC を選んだときと同じ経路で処理され、立ち絵・履歴・関係値・終了処理はゲームの実装がそのまま動作する。
NPC の一覧（`DisplayTalkChoice`）を経由する必要は無い。
会話の開始を表す入力の文字列は `<行動: 話しかける>`。

### 会話を閉じる

1. 「会話を終了する」のボタンの `args` のうち `end_text` だけを差し替えて `ConversationEndManager` を生成し、`process_choice` に渡す。
   `end_text` は自由記述で、書いた内容は会話の要約と人生ログに残る
2. `app.in_conversation` が `False` になるのを `Clock` で待つ。
   要約の生成で LLM を呼び出すので、最大120秒ほどかかる

- ボタンを別の画面のものに差し替えただけでは、`app.in_conversation` が解除されず、立ち絵も表示されたまま残る
- 会話を閉じると、開始時に保存された選択肢（`app.buttons_backup`）がそのまま復元される。再構築はされない
- 雇用は会話の中で成立し（`ConversationPhaseManager.resolve_employment`）、雇った後も会話が続く。ギルドで雇って会話を閉じると、雇った NPC を含んだままの一覧が復元される。一覧を開き直すと、その NPC は表示されなくなる

### 複数人に喋らせる

会話の LLM 呼び出し（`conversation_facilitator` / `_after_retrieval`）の戻り値を差し替える。
実装例は `404_`。

- ゲームが参照するのは、戻り値の `content_violation` と `action.type` / `action.statement` / `action.call_free_action` だけ。同じ項目を持つ型を `llm.create_structure` で作り、そのインスタンスを返せば、表示・履歴・終了処理はそのまま動作する
- `call_free_action=False` を返すと、自由行動の処理（`master_ai_facilitator_from_conversation`）は呼ばれない

### 会話中の立ち絵

| ウィジェット | 表示する画像 |
| --- | --- |
| `hud.character_image` | 会話の相手。1枚だけ（`center_x` 0.5 / `center_y` 0.43、`size_hint=(1, None)`）。画像は `image_src["fullbody"]` |
| `hud.character_image_right` | キャラクターシートを開いたときの主人公の立ち絵 |
| 仲間欄の枠の中 | 顔の絵（`image_src["face"]`）。街・依頼中・戦闘中のどれでも表示される |

- 会話を閉じた後も、上の2つのウィジェットは不透明度 0 で、最後に表示した画像を保持したまま残る（VERIFICATION.md [§3.167](../verification/3.167.md)）
- 依頼の中でも、仲間欄の枠を押すとその仲間との会話が始まる。戦闘中は始まらない

## 2.24 会話中の NPC に知識を持たせる

```python
llm_manager:conversation_starter(messages, ...)          # 会話の開始時の、NPC の最初の発言
llm_manager:conversation_facilitator(..., retrieved_knowledge, job_knowledge='')
llm_manager:conversation_facilitator_after_retrieval(..., retrieved_knowledge)
```

| 目的 | 書き換える対象 |
| --- | --- |
| NPC の最初の発言だけを変える | `conversation_starter` に渡す messages のコピー（実装例は `300_`） |
| 自由入力で尋ねたときの応答にも反映する | `retrieved_knowledge` に追加する |
| 相手が応じる要求を増やす | `response_list` と `response_prompt_instruction` の両方（実装例は `340_`） |

- 知識を挿入する条件は会話の相手で判定する。`character_instance`（引数の4番目）の id を比較する。MOD のボタンから始まった会話かどうかで判定すると、プレイヤーが通常の手順で話しかけたときに挿入されない
- 会話系5関数で引数の順序が共通なのは先頭の4引数だけ。引数はキーワード引数を先に調べ、無ければ位置引数から取得する
- 挿入した知識は会話の要約の一部として記憶に残り、次の会話のプロンプトにも含まれる。1回だけ使うなら、挿入する条件を限定する

### 相手が応じる要求

返答の種類のリスト `response_list` と、プロンプトの【返答の要素】に入る説明文 `response_prompt_instruction` で決まる。
引数の位置は `conversation_facilitator` で8番目と10番目、`_after_retrieval` で8番目と9番目。
内容は施設の種類ごとにハードコードされていて、`response_list` に無い要求は `casual_response` として処理される（宿屋の主に売買を頼むと断られる）。

| 相手 | 種類 |
| --- | --- |
| 店の主 | `casual_response` / `selling_response` |
| 鍛冶屋の主 | `upgrade_response`（装備の強化） |
| 宿屋の主 | `casual_response` だけ。説明文に宿泊の値段が含まれる |
| 診療所の主 | 売買と `treat_response` |

### エリアでの活躍は既にプロンプトに含まれている

`conversation_starter` / `conversation_facilitator` / `_after_retrieval` は、主人公が現在いるエリアの `area_residency` と `area_achievements`（[§2.20](crime.md)）を引数で受け取る。
依頼中の会話に使う2つの関数（`*_in_quest`）は受け取らない。

- 活躍の原文は、system メッセージの【プレイヤーキャラの情報】に「この土地での活躍: [...]」として毎回含まれる。同じ内容を言い換えて追加すると重複する
- プロンプトに含まれていても、NPC が自発的に言及することはほぼ無い（775件で0回。VERIFICATION.md [§3.170](../verification/3.170.md)）

## 2.25 会話の記憶（`current_log` / `relationship` / `life_log`）

### 要点

- 会話を終えると要約が `current_log` に追加され、日付が変わると `life_log` へ移る。どちらも毎回プロンプトに全文が含まれる
- 要約は会話の長さに関係なく短い。会話が長いほど、失われる情報の割合が大きい
- 「会話を終了する」の終了処理を実行しないと、要約は作られない

### 書き込まれるデータ

会話の終わりに `conversation_resolver` が呼ばれ、NPC の2つの項目に書き込まれる。
要約は主人公の `current_log` にも、`<会話: プレイヤーと（名前）>` で始まる1件として追加される。
依頼中の会話では、要約はどちらの `current_log` にも入らず、`app.quest_log` に `["<会話: プレイヤーと（名前）>（要約）"]` として追加される（VERIFICATION.md [§3.189](../verification/3.189.md)）。

| 項目 | 内容 |
| --- | --- |
| `current_log`（リスト） | 会話1回ごとの要約。2件目の要約が1件目の全文を含むことがある |
| `relationship`（dict） | `{"player": {affinity, affinity_text, relationship[], conversation_count}}`。好感度は `npcs.affinity_value` / `affinity_of` / `set_affinity` で読み書きする |

`conversation_resolver` を呼び出す経路は1つだけ。

```text
ConversationEndManager.execute → finish_conversation
  → resolve_conversation → llm_manager:conversation_resolver   （別スレッド）
```

会話の途中で行動の処理へ進んだ後にゲームを終了したときと、会話を閉じないままタイトルや別のセーブへ移ったときは、要約が残らない。
失ってはいけない情報は、`311_` のようにターンごとに処理する。

### 要約の内容

- 返却型は `{"summary": str}` だけ。長さの指定は無く、会話が長くても 120〜190字ほどになる（VERIFICATION.md [§3.170](../verification/3.170.md)）
- プロンプトに「一切情報を損なわない」と「簡潔に」という両立しない指示が並んでいて、モデルは短い要約を出力する
- プロンプトが求めるのは「どこで誰と誰がどういう会話をしたか」なので、会話で決まった数値や条件は要約から失われやすい
- 指示の文は `111_` の置換ルールで変えられる。要約が長くなった分は、以後のプロンプトに毎回含まれる

### `life_log` へ移った後

`life_log` の1件は `{day_start, day_end, summarized_count, content}` で、`content` は `current_log` のリストを `str()` で変換した文字列。

`life_log` は際限なくは伸びない。
`life_log_summarizer` が古い範囲を200文字ほどの1件にまとめ、`summarized_count` を1つ増やす。
短い項目（`〈生活の記憶〉` など）は、まとめる対象にならずに残ることが多い。
3か月半遊んだ世界でも、最大は主人公の 9,500字ほどだった（VERIFICATION.md [§3.170](../verification/3.170.md)）。
`life_log_summarizer` が呼ばれる条件は未確認。

### プロンプトに含まれるもの

- `profile` / `personality` / `current_log` / `relationship` の感情の文は、NPC の最初の発言から毎回、全文が含まれる
- `master_ai_facilitator_from_conversation` は会話系5関数を経由しない。会話系の関数だけをフックしてもこの経路には適用されず、プロンプトには同じ NPC のプロフィール行が複数回含まれる
- `311_` を併用すると、同じ事実が要約・人物像・`about_player` の3か所に、異なる表現で含まれる
- `memory`（`life_log` / `memory_archive` / `session_log` / `prior_area_summary` / `brief_summary`）と `knowledge` は、会話では変わらなかった。書き込まれる条件は未確認

### 2.25.1 プレイヤーへの感情の文（`affinity_text`）と好感度

`relationship["player"]["affinity_text"]` の値は、文字列の場合と、文字列のリストの場合がある。
リストのときは、先頭が好感度の文、次が外見の魅力の文。
どちらも `scripts.functions:document_emotion_scores_new(affinity, player_charisma)` が生成する。

| 好感度 | 文 | | プレイヤーの魅力 | 文 |
| --- | --- | --- | --- | --- |
| 〜-41 | 深く憎悪している | | 〜7 | ひどく醜く思っている |
| -40〜 | 憎悪している | | 8〜10 | あまり好みではない |
| -30〜 | 強い嫌悪感を抱いている | | 11〜13 | 文が付かない（`None`） |
| -20〜 | 嫌悪している | | 14〜16 | 魅力を感じている |
| -10〜 | 多少嫌悪している | | 17〜19 | 強い魅力を感じている |
| 0〜（初対面） | 警戒心がある | | 20〜 | 耐え難いほど魅力的に見えている |
| 10〜 | 好きでも嫌いでもない | | | |
| 20〜 | 嫌いではない | | | |
| 30〜 | 興味がある | | | |
| 40〜 | 多少の好意がある | | | |
| 60〜 | 仲間だと感じている | | | |
| 100〜 | 盟友だと思っている | | | |
| 150〜 | 家族同然に感じている | | | |

魅力の文はプレイヤーの能力値（[§2.17](growth.md#217-経験値レベル訓練)）だけで決まる。
主人公が同じなら世界のすべての NPC で同じ文になり、会話を重ねても変わらない。
文は保存されて会話のプロンプトに毎回含まれるので、魅力の高い主人公にはどの NPC も友好的に応答する（`125_` が修正する）。

文は会話1回につき2度生成され、セーブに残るのは会話の終了時の値。
この文を変更する MOD は、両方の時点で変更を適用する。

```text
会話の開始 ConversationStartManager.execute -> ..._method_0 -> _1
会話の終了 ConversationEndManager.execute -> finish_conversation
           -> resolve_conversation(self, character_id)
```

- 終了時の文は、要約（`conversation_resolver`）が返った後に生成される。`conversation_resolver` が返った直後に好感度を書き込むと、新しい値に対応する文になる
- 会話相手の id は `resolve_conversation` の引数から取得する。呼び出し元のフレームからは取得できない（TECH.md [§6.3](../TECH.md#63-計測と観測)）
- 要約の返却型を差し替えると、追加した項目がスキーマの文と grammar の両方に含まれる（実装例は `337_`。VERIFICATION.md [§3.89](../verification/3.89.md)）

好感度の値が変わる処理（VERIFICATION.md [§3.170](../verification/3.170.md)）:

| 処理 | 変化 |
| --- | --- |
| 依頼のクリア（`QuestEndManager.method_1`） | 同行者の全員が一律 +20。同じ処理の中で感情の文も再生成される |
| 宿の交流の終了処理 | LLM が返す `emotion_changes`（-10〜10）だけ変わる |
| 施設の訓練（`TrainingPhaseManager.method`） | 訓練を教える NPC の好感度が上がる |
| 会話 | ほぼ変わらない。返答の返却型にも要約の返却型にも好感度の項目が無い |
| 日数の経過（`elapse_days`） | 変わらない |

### 2.25.2 関係のラベル（`relationship["player"]["relationship"]`）

関係を表す文字列（ラベル）のリストで、値は `初対面` / `同行中` / `仲間` / `家族` の4つ。
雇うと `['同行中']`、パーティを抜けると `[]`、`仲間` が追加された同行者は `['同行中', '仲間']` になる。

`仲間` が追加されるのは、宿の「他者と交流」の終了処理（`VacationSocializeResolveManager.method`）の中で、好感度が 50 を**またいで**上がったとき。
画面に「〈名前〉はいまや仲間と呼べる。」が表示される。
先に依頼のクリアで 50 を超えた NPC は、その後に交流してもこの条件を満たさないので `仲間` が追加されない。
`150_` が、交流の後に好感度が 50 以上の同行者へ `仲間` を追加する（VERIFICATION.md [§3.146](../verification/3.146.md)）。

| 好感度が変わる経路 | `仲間` を追加する判定 |
| --- | --- |
| 宿の交流の終了処理 | ある。100 をまたいで上がると「とは何よりも親密な関係だ。」が表示されるが、ラベルは追加されない |
| 会話を閉じる | exe の定数に `仲間` と表示文が並ぶ。通常は好感度が変わらず、`仲間` が追加された例は未確認 |
| 依頼のクリア・`npcs.set_affinity` | 無い |
| 施設の訓練 | 未確認 |

- 表示文は翻訳表（`scripts.languages:pattern_dict`）にあり、`tr` で翻訳される（[§2.29](language.md)）
- 宿の交流のプロンプトには「プレイヤーとの関係性」として含まれる
- エリア移動の拒否の判定は `家族` を参照する（VERIFICATION.md [§3.56](../verification/3.56.md)）。`仲間` がほかの処理で参照されるかは未確認

## 2.26 依頼の外の判定（マスターAI の `roll_the_dice`）

街・施設・会話中の自由入力は `master_ai_facilitator` と `master_ai_facilitator_from_conversation` が処理する。
成功の確率は LLM が決める。
依頼中の自由入力とフィールドイベントは別の仕組みで処理される（[§2.9](quest.md)）。

```text
プレイヤーの入力
  → master_ai_facilitator          think / narration / process[] / finished
       process の1つが roll_the_dice: {"type": "roll_the_dice", "chance_percent": 70}
  → ゲームが乱数で判定し、次のターンのプロンプトに <結果:成功> を挿入する
  → 続きを master_ai_facilitator が処理する（finished=true まで繰り返す）
```

- 次のプロンプトに挿入されるのは `<結果:成功>` / `<結果:失敗>` だけ。フィールドイベントの `<確率N%: 成功>` とは書式が違うので、判定結果の文字列を検索するコードは両方の書式に対応する
- プロンプトに能力値は含まれず、参照する能力値を指定する項目も無い。`313_` が能力値を判定に反映させる
- LLM が指定する確率は 50 / 60 / 70 に集中し、実際の成功率は指定した確率とおおむね一致する（VERIFICATION.md [§3.170](../verification/3.170.md)）
- `roll_the_dice` を含む応答は、必ず `finished=false` になる。時間の経過を伴う処理は1段階ずつ進めるよう、プロンプトで指示されている
- `master_ai_facilitator_in_quest` と `master_ai_faciltiator_from_conversation_in_quest`（綴りはゲームのまま）も同じ形で返す。呼ばれる条件は未確認。この経路を変更する MOD は4つの関数すべてを対象にする

`process` に書ける操作は14種。

`roll_the_dice` / `join_to_player_party` / `move_gold` / `get_gold` / `elapse_days` / `generate_item` / `move_item` / `deal_damage` / `add_status_effect` / `npc_say` / `start_battle` / `arrest_player` / `generate_npc` ほか

`start_battle` は `{"type": "start_battle", "player_opponents": [<NPC名>], "player_allies": [<NPC名>]}` の形で、敵は最大3人、味方は最大2人。
名前の候補は引数の `npc_list` から生成され、同行中の仲間も含まれる。
LLM が `player_opponents` に仲間の名前を書くことがある。

会話中の自由入力から始まった戦闘（`master_ai_facilitator_from_conversation` の `start_battle`）は、会話を閉じずに始まる。

- 会話の相手を攻撃しても、LLM が `generate_npc` で別のキャラクターを生成し、そちらを敵にすることがある
- `app.in_conversation` が残るので、戦闘中のセーブデータを読み込むと、会話の立ち絵が敵の画像と重なって表示される
- 戦闘の後に `original_party` から同行者が復元される。戦闘中にパーティから外した同行者も戻る
- 戦闘の後、同じ判定のリクエストが続きとして送信される。拒否などで応答が得られないと、選択肢が空のまま残る

応答から `start_battle` を取り除き、`finished` を真にして返すと、戦闘は始まらず、`FreeInputStart` が `ConversationEndManager` を実行して会話を閉じる。
