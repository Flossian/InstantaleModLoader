# MOD 一覧

同梱している MOD の早見表。
1本ずつの説明・設定・困ったときは [MODS.md](MODS.md)、
ローダと GUI の使い方は [README.md](README.md)。

**この表は `tools/list_mods.py` が `mod.json` から組む。**
手で書き換えても次の生成で消える。
直す先は各 MOD の `mod.json` か MODS.md の見出し。

同梱 180 本（基盤 2 / 修正 56 / 追加 70 / 計測 52）。
うち 20 本は外部の MOD 作者からの提供（下の「提供を受けた MOD」）。
ほかに 5 本は自作だが、外部からの提案を取り込んでいる（下の「提案を取り込んだ MOD」）。

並びはフォルダ名順。
適用順はこれとは別で、GUI の `順` 列（`load_order.json`）が持つ。

「GUI の名前」は GUI の一覧に出る文字（`mod.json` の名乗り）で、
「何をするか」は MODS.md の見出し。
同じ文字になっている MOD もある。

「設定」は GUI の `設定` 列から変えられる項目の数。
「状態」の空欄は、入れれば普通に効くもの。
`取込済` はゲーム本体がその版で同じ修正を取り込んだので降ろしたもので、
デバッグモードのときだけ読み込まれる（TECH.md §3.2.5）。

---

## 基盤（2本）

ゲームは変えない。他が触る前の素の状態を押さえる。

| フォルダ | GUI の名前 | 何をするか | 設定 | 状態 |
|---|---|---|---|---|
| [`000_recon`](MODS.md#000_recon-ゲームの内部構造を書き出す) | モジュール調査 | ゲームの内部構造を書き出す | 1 |  |
| [`001_crash_recorder`](MODS.md#001_crash_recorder-クラッシュの全文を残す) | クラッシュ記録 | クラッシュの全文を残す | - |  |

---

## 修正（56本）

ゲームのバグ・不便を直す。

| フォルダ | GUI の名前 | 何をするか | 設定 | 状態 |
|---|---|---|---|---|
| [`100_fix_kivy_shutdown`](MODS.md#100_fix_kivy_shutdown-終了時に落ちるのを防ぐ) | 終了時クラッシュの修正 | 終了時に落ちるのを防ぐ | - |  |
| [`101_fix_npc_employ_price`](MODS.md#101_fix_npc_employ_price-npc-を雇うと落ちるのを直す) | NPC雇用時のクラッシュ修正 | NPC を雇うと落ちるのを直す | - | 取込済 main_024 |
| [`102_fix_prompt_dedup`](MODS.md#102_fix_prompt_dedup-llm-へ送る文章の重複を畳む) | プロンプト重複の除去 | LLM へ送る文章の重複を畳む | - | 取込済 main_023 |
| [`103_fix_eventlog_trim`](MODS.md#103_fix_eventlog_trim-llm-へ送るイベントログを刈り込む) | プロンプト内のイベントログの刈り込み | LLM へ送るイベントログを刈り込む | - | 取込済 main_024 |
| [`104_balance_area_bgm`](MODS.md#104_balance_area_bgm-新しいエリアのbgmの偏りを均す) | エリアBGMの偏りの均し | 新しいエリアのBGMの偏りを均す | 1 |  |
| [`105_fix_schema_compact`](MODS.md#105_fix_schema_compact-llm-へ送るスキーマ説明を圧縮する) | スキーマ説明の圧縮 | LLM へ送るスキーマ説明を圧縮する | - | 取込済 127_llm_response_speed |
| [`106_fix_battle_bgm_restore`](MODS.md#106_fix_battle_bgm_restore-戦闘後にbgmが戻らないのを直す) | 戦闘後の戦闘BGMの停止 | 戦闘後にBGMが戻らないのを直す | 1 | 取込済 main_024 |
| [`107_fix_battle_flag_stuck`](MODS.md#107_fix_battle_flag_stuck-戦闘と売買の後に残る最中の印を下ろす) | 戦闘と売買の後始末漏れの修正 | 戦闘と売買の後に残る「最中」の印を下ろす | - |  |
| [`108_fix_shop_inventory_overflow`](MODS.md#108_fix_shop_inventory_overflow-売買画面を開くと落ちるのを直す) | 売買画面クラッシュの修正 | 売買画面を開くと落ちるのを直す | - | 取込済 main_024 |
| [`109_fix_item_detail_autosize`](MODS.md#109_fix_item_detail_autosize-アイテムの説明が途中で切れるのを直す) | アイテム説明欄の拡張 | アイテムの説明が途中で切れるのを直す | 1 |  |
| [`110_fix_character_name_path`](MODS.md#110_fix_character_name_path-名前のせいでnpcの画像が作れないのを直す) | 画像生成に通らない名前の置き換え | 名前のせいでNPCの画像が作れないのを直す | - | 取込済 main_024 |
| [`111_llm_prompt_replace`](MODS.md#111_llm_prompt_replace-llm-への指示文を置換ルールで書き換える) | LLM への指示文を置換 | LLM への指示文を置換ルールで書き換える | 3 |  |
| [`112_ui_text_spacing`](MODS.md#112_ui_text_spacing-広すぎる本文の行間を詰める) | 本文の行間を詰める | 広すぎる本文の行間を詰める | 2 |  |
| [`113_ui_text_expand`](MODS.md#113_ui_text_expand-本文の表示域をボタンで広げる) | 本文の表示域を広げる | 本文の表示域をボタンで広げる | 10 |  |
| [`114_ui_input_focus`](MODS.md#114_ui_input_focus-自由入力のあと入力欄にフォーカスを戻す) | 入力欄のフォーカスを保つ | 自由入力のあと入力欄にフォーカスを戻す | 3 |  |
| [`115_ui_item_list_fit`](MODS.md#115_ui_item_list_fit-はみ出すアイテム一覧を画面内に収める) | アイテム・スキル一覧を画面に収める | はみ出すアイテム一覧を画面内に収める | 3 |  |
| [`116_ui_party_expand`](MODS.md#116_ui_party_expand-4人目以降の仲間も表示する) | パーティ欄の4人目以降を表示 | 4人目以降の仲間も表示する | 14 |  |
| [`117_message_text_integrity`](MODS.md#117_message_text_integrity-長い本文が消える件の修正) | 長い本文が消える件の修正 | 長い本文が消える件の修正 | 1 |  |
| [`118_batch_message_render`](MODS.md#118_batch_message_render-本文の出し方逐次一括と既読の色を選ぶ) | 本文の一括表示と既読の灰色化 | 本文の出し方（逐次／一括）と既読の色を選ぶ | 4 |  |
| [`119_fix_crime_attribution`](MODS.md#119_fix_crime_attribution-他人の犯罪が主人公のものになるのを直す) | 他人の犯罪で手配される件の修正 | 他人の犯罪が主人公のものになるのを直す | - |  |
| [`120_fix_npc_name_collision`](MODS.md#120_fix_npc_name_collision-npc-の名前が重複するのを直す) | NPC名の重複・類似の防止 | NPC の名前が重複するのを直す | 5 |  |
| [`121_ui_character_sheet`](MODS.md#121_ui_character_sheet-人物欄の拡張) | 人物欄の拡張 | 人物欄の拡張 | 5 |  |
| [`122_ui_conversation_log`](MODS.md#122_ui_conversation_log-流れた本文を後から読み返す) | 本文の読み返し | 流れた本文を後から読み返す | 11 |  |
| [`123_fix_new_character_level`](MODS.md#123_fix_new_character_level-新規キャラのレベルの修正) | 新規キャラのレベルの修正 | 新規キャラのレベルの修正 | 1 | 取込済 main_025 |
| [`124_ui_craft_window_fit`](MODS.md#124_ui_craft_window_fit-クラフト画面の枠の重なりを直す) | クラフト画面の枠の重なりを直す | クラフト画面の枠の重なりを直す | 3 |  |
| [`125_balance_charisma_impression`](MODS.md#125_balance_charisma_impression-魅力による第一印象の調整) | 魅力による第一印象の調整 | 魅力による第一印象の調整 | 3 |  |
| [`127_llm_response_speed`](MODS.md#127_llm_response_speed-ローカルllmの高速化) | ローカルLLMの高速化 | ローカルLLMの高速化 | 6 |  |
| [`128_item_image_variety`](MODS.md#128_item_image_variety-アイテム画像を似た候補から散らして選び素材に無い武器防具服消耗品の絵を足し素の絵を描き直した絵で見せる) | アイテム画像の拡充 | アイテム画像を似た候補から散らして選び、素材に無い武器・防具・服・消耗品の絵を足し、素の絵を描き直した絵で見せる | 77 |  |
| [`129_balance_item_price`](MODS.md#129_balance_item_price-アイテムの値段を付け直す) | アイテムの値付けの調整 | アイテムの値段を付け直す | 19 |  |
| [`130_currency_unit`](MODS.md#130_currency_unit-通貨の呼び名と所持金の表示を変える) | 通貨の表記を変更する | 通貨の呼び名と所持金の表示を変える | 4 |  |
| [`131_sharp_portrait`](MODS.md#131_sharp_portrait-生成画像の高画質化) | 生成画像の高画質化 | 生成画像の高画質化 | 10 |  |
| [`132_npc_variety`](MODS.md#132_npc_variety-npc-の多様化) | NPC の多様化 | NPC の多様化 | 17 |  |
| [`133_ui_area_difficulty`](MODS.md#133_ui_area_difficulty-移動先に適正レベル帯を出す) | 移動先の適正レベル帯の表示 | 移動先に適正レベル帯を出す | 9 |  |
| [`134_balance_item_effects`](MODS.md#134_balance_item_effects-アイテムの効果を分類ごとに作り直し仲間にも使えるようにする) | アイテム効果の調整と、仲間への使用 | アイテムの効果を分類ごとに作り直し、仲間にも使えるようにする | 21 |  |
| [`135_fix_inn_button_order`](MODS.md#135_fix_inn_button_order-宿屋の選択肢の並び順) | 宿屋の選択肢の並び順 | 宿屋の選択肢の並び順 | - |  |
| [`136_cloud_model_override`](MODS.md#136_cloud_model_override-クラウドのモデルを差し替える) | クラウドモデルの差し替え | クラウドのモデルを差し替える | 14 |  |
| [`137_fix_npc_skill_uses`](MODS.md#137_fix_npc_skill_uses-仲間と敵のスキル回数の修正) | 仲間と敵のスキル回数の修正 | 仲間と敵のスキル回数の修正 | - |  |
| [`138_fix_character_image_refresh`](MODS.md#138_fix_character_image_refresh-再生成した立ち絵の即時反映) | 再生成した立ち絵の即時反映 | 再生成した立ち絵の即時反映 | - |  |
| [`139_fix_quest_generation_runaway`](MODS.md#139_fix_quest_generation_runaway-依頼生成の暴走の修正) | 依頼生成の暴走の修正 | 依頼生成の暴走の修正 | 1 |  |
| [`140_fix_busy_dots_speed`](MODS.md#140_fix_busy_dots_speed-待機のの速さの修正) | 待機の「…」の速さの修正 | 待機の「…」の速さの修正 | - | 取込済 152_fix_small_bugs |
| [`141_ui_free_input_echo`](MODS.md#141_ui_free_input_echo-自由入力の本文表示) | 自由入力の本文表示 | 自由入力の本文表示 | - |  |
| [`142_balance_quest_stamina`](MODS.md#142_balance_quest_stamina-依頼のスタミナ消費の調整) | 依頼のスタミナ消費の調整 | 依頼のスタミナ消費の調整 | 7 |  |
| [`143_fix_random_character`](MODS.md#143_fix_random_character-ランダム作成の世界観対応) | ランダム作成の世界観対応 | ランダム作成の世界観対応 | 6 |  |
| [`144_fix_hardcoded_worldview`](MODS.md#144_fix_hardcoded_worldview-世界観の決め打ちの除去) | 世界観の決め打ちの除去 | 世界観の決め打ちの除去 | 6 |  |
| [`145_fix_world_overview`](MODS.md#145_fix_world_overview-世界の概要の保持) | 世界の概要の保持 | 世界の概要の保持 | 1 |  |
| [`146_fix_save_only_entities`](MODS.md#146_fix_save_only_entities-セーブだけの施設人物の修正) | セーブだけの施設・人物の修正 | セーブだけの施設・人物の修正 | 1 |  |
| [`147_fix_party_flee`](MODS.md#147_fix_party_flee-仲間ごとの逃走) | 仲間ごとの逃走 | 仲間ごとの逃走 | - |  |
| [`148_fix_enemy_panel_crash`](MODS.md#148_fix_enemy_panel_crash-敵の欄のクラッシュの修正) | 敵の欄のクラッシュの修正 | 敵の欄のクラッシュの修正 | - | 取込済 152_fix_small_bugs |
| [`149_fix_injury_after_load`](MODS.md#149_fix_injury_after_load-読み込み後の怪我の修正) | 読み込み後の怪我の修正 | 読み込み後の怪我の修正 | - | 取込済 152_fix_small_bugs |
| [`150_fix_companion_relationship`](MODS.md#150_fix_companion_relationship-同行者の仲間入りの修正) | 同行者の仲間入りの修正 | 同行者の仲間入りの修正 | - |  |
| [`151_fix_language_gaps`](MODS.md#151_fix_language_gaps-外国語表示の不具合と翻訳漏れの修正) | 外国語表示の不具合と翻訳漏れの修正 | 外国語表示の不具合と翻訳漏れの修正 | - |  |
| [`152_fix_small_bugs`](MODS.md#152_fix_small_bugs-細かい不具合の修正) | 細かい不具合の修正 | 細かい不具合の修正 | - |  |
| [`153_fix_prompt_errors`](MODS.md#153_fix_prompt_errors-プロンプトの誤りの修正) | プロンプトの誤りの修正 | プロンプトの誤りの修正 | - |  |
| [`406_user_role_fix`](MODS.md#406_user_role_fix-クラウド-api-の-geminiclaude-でuser-role-の無い依頼が返らない断られるのを防ぐ) | Gemini・Claudeの無応答の防止 | クラウド API の Gemini・Claude で、user role の無い依頼が返らない・断られるのを防ぐ | - | 取込済 136_cloud_model_override |
| [`409_fix_crafted_item_type`](MODS.md#409_fix_crafted_item_type-右クリックに消費が出ない飲食物薬を使えるようにする) | 右クリックに「消費」が出ない飲食物・薬を使えるようにする | 右クリックに「消費」が出ない飲食物・薬を使えるようにする | 1 |  |
| [`412_miniboss_before_boss`](MODS.md#412_miniboss_before_boss-依頼の最終ボスの前に残っている中ボスとの戦闘を起こす) | 依頼の最終ボスの前に、残っている中ボスとの戦闘を起こす | 依頼の最終ボスの前に、残っている中ボスとの戦闘を起こす | - |  |

---

## 追加（70本）

ゲームに無かった遊びを足す。

| フォルダ | GUI の名前 | 何をするか | 設定 | 状態 |
|---|---|---|---|---|
| [`300_event_facility_arrival`](MODS.md#300_event_facility_arrival-施設でnpcから話しかけてくる) | 施設でNPCが話しかける | 施設でNPCから話しかけてくる | 13 |  |
| [`301_quest_from_conversation`](MODS.md#301_quest_from_conversation-会話から依頼を受けられる) | 会話から依頼を受ける | 会話から依頼を受けられる | 11 |  |
| [`302_leave_party_in_conversation`](MODS.md#302_leave_party_in_conversation-会話から仲間と別れられる) | 会話で仲間と別れる | 会話から仲間と別れられる | 1 | 取込済 348_party_departure |
| [`303_quest_end_party_to_guild`](MODS.md#303_quest_end_party_to_guild-解散した仲間を町のギルドに残す) | 解散した仲間をいまの町に残す | 解散した仲間を町のギルドに残す | 2 | 取込済 348_party_departure |
| [`304_quest_end_keep_party`](MODS.md#304_quest_end_keep_party-クエストをクリアしても解散しない) | クエスト後も解散しない | クエストをクリアしても解散しない | 2 | 取込済 348_party_departure |
| [`306_party_train_exp`](MODS.md#306_party_train_exp-宿屋の訓練で仲間も育つ) | 仲間も訓練で育つ | 宿屋の訓練で仲間も育つ | 6 |  |
| [`307_area_move_dungeon`](MODS.md#307_area_move_dungeon-第3の移動手段危険な道を行くを足す) | ダンジョン経由のエリア移動 | 第3の移動手段「危険な道を行く」を足す | 8 |  |
| [`308_battle_damage_display`](MODS.md#308_battle_damage_display-戦闘のダメージ表示) | 戦闘のダメージ表示 | 戦闘のダメージ表示 | 8 |  |
| [`309_office_pardon`](MODS.md#309_office_pardon-役場で罰金を納めて手配を解く) | 役場で手配を解く | 役場で罰金を納めて手配を解く | 4 | 取込済 336_crime_overhaul |
| [`311_npc_profile_memory`](MODS.md#311_npc_profile_memory-npcが会話の内容を覚える) | NPCが会話を覚える | NPCが会話の内容を覚える | 5 |  |
| [`312_shop_restock`](MODS.md#312_shop_restock-日数経過で店の在庫を更新) | 店の品揃えの入れ替え | 日数経過で店の在庫を更新 | 4 |  |
| [`313_event_ability_check`](MODS.md#313_event_ability_check-行動の成否判定に能力値を効かせる) | 行動判定に能力値を効かせる | 行動の成否判定に能力値を効かせる | 9 |  |
| [`314_area_move_custom`](MODS.md#314_area_move_custom-エリア移動の日数料金文言を変える) | 街移動のカスタマイズ | エリア移動の日数・料金・文言を変える | 16 |  |
| [`315_vacation_custom`](MODS.md#315_vacation_custom-宿の宿泊期間部屋宿代を変える) | 宿泊のカスタマイズ | 宿の宿泊期間・部屋・宿代を変える | 14 |  |
| [`316_bounty_hunter`](MODS.md#316_bounty_hunter-手配されていると追手が来る) | 賞金稼ぎが襲ってくる | 手配されていると追手が来る | 17 | 取込済 336_crime_overhaul |
| [`317_reputation`](MODS.md#317_reputation-評判と二つ名) | 評判と二つ名 | 評判と二つ名 | 11 |  |
| [`318_area_difficulty_growth`](MODS.md#318_area_difficulty_growth-街ごとに依頼の難易度の範囲を決め片付けるたびに上げる) | 街ごとの依頼の難易度と上昇 | 街ごとに依頼の難易度の範囲を決め、片付けるたびに上げる | 8 |  |
| [`319_battle_tactics`](MODS.md#319_battle_tactics-戦闘を複数手の駆け引きにする) | 戦闘の数値とバフ・デバフの作り直し | 戦闘を複数手の駆け引きにする | 18 |  |
| [`320_guild_adventurer_recruit`](MODS.md#320_guild_adventurer_recruit-ギルドの冒険者の補充) | ギルドの冒険者の補充 | ギルドの冒険者の補充 | 2 |  |
| [`321_area_chronicle`](MODS.md#321_area_chronicle-エリアの状況を更新依頼クリアで案内文が変わる) | 功績による土地の案内文の書き換え | エリアの状況を更新（依頼クリアで案内文が変わる） | 3 |  |
| [`322_battle_bgm`](MODS.md#322_battle_bgm-戦闘bgmを置いた曲から選んで鳴らす) | 戦闘BGMの選曲 | 戦闘BGMを置いた曲から選んで鳴らす | 2 |  |
| [`323_npc_carryover`](MODS.md#323_npc_carryover-別の世界のnpcを連れてくる) | 別の世界のNPCを連れてくる | 別の世界のNPCを連れてくる | 4 |  |
| [`324_place_bgm`](MODS.md#324_place_bgm-施設と土地のbgmを置いた曲から選んで鳴らす) | 街・施設BGMの選曲 | 施設と土地のBGMを置いた曲から選んで鳴らす | 4 |  |
| [`325_road_opening`](MODS.md#325_road_opening-街と街を結ぶ新しい道を切り開く) | 未接続の街への道の開通 | 街と街を結ぶ新しい道を切り開く | 18 |  |
| [`326_npc_travel`](MODS.md#326_npc_travel-npcの街移動) | NPCの街移動 | NPCの街移動 | 15 |  |
| [`327_inn_quality`](MODS.md#327_inn_quality-部屋の格と宿の常連の効果) | 部屋の格と宿の常連の効果 | 部屋の格と宿の常連の効果 | 13 |  |
| [`328_quest_from_world`](MODS.md#328_quest_from_world-世界概要から依頼を生成する) | 世界概要から依頼を生成する | 世界概要から依頼を生成する | 2 |  |
| [`329_area_move_with_party`](MODS.md#329_area_move_with_party-仲間がエリア移動を拒まない) | 仲間がエリア移動を拒まない | 仲間がエリア移動を拒まない | - |  |
| [`330_real_estate`](MODS.md#330_real_estate-家を借りる買う) | 家を借りる・買う | 家を借りる・買う | 11 |  |
| [`331_facility_investment`](MODS.md#331_facility_investment-街に出資して施設を建てる) | 街に出資して施設を建てる | 街に出資して施設を建てる | 23 |  |
| [`332_training_custom`](MODS.md#332_training_custom-訓練所の代金修行の量1段の期間再訓練の可否を変える) | 訓練所のカスタマイズ | 訓練所の代金・修行の量・1段の期間・再訓練の可否を変える | 13 |  |
| [`333_equipment_slots`](MODS.md#333_equipment_slots-インベントリに装備枠を追加) | インベントリに装備枠を追加 | インベントリに装備枠を追加 | 4 |  |
| [`334_colosseum_custom`](MODS.md#334_colosseum_custom-闘技場の相手の強さと懸賞金を決める) | 闘技場のカスタマイズ | 闘技場の相手の強さと懸賞金を決める | 13 |  |
| [`335_player_portrait_regenerate`](MODS.md#335_player_portrait_regenerate-人物欄から主人公の立ち絵を描き直せる) | 人物欄から主人公の立ち絵を描き直せる | 人物欄から主人公の立ち絵を描き直せる | - |  |
| [`336_crime_overhaul`](MODS.md#336_crime_overhaul-犯罪まわりの全面改修) | 犯罪まわりの全面改修 | 犯罪まわりの全面改修 | 119 |  |
| [`337_conversation_affinity`](MODS.md#337_conversation_affinity-会話による好感度の変動) | 会話による好感度の変動 | 会話による好感度の変動 | 5 |  |
| [`338_town_incidents`](MODS.md#338_town_incidents-街に盗賊や疫病などの困り事や祝祭や豊作などの良い出来事が起き日を追って移り変わる) | 街の出来事 | 街に盗賊や疫病などの困り事や、祝祭や豊作などの良い出来事が起き、日を追って移り変わる | 20 |  |
| [`339_town_factions`](MODS.md#339_town_factions-勢力ごとに主人公の見られ方が変わりその勢力の-npc-の態度に表れる) | 街の勢力 | 勢力ごとに主人公の見られ方が変わり、その勢力の NPC の態度に表れる | 28 |  |
| [`340_shop_lineup`](MODS.md#340_shop_lineup-宿屋と鍛冶屋でも売買でき店の種類ごとに品揃えの傾向が付く) | 宿屋と鍛冶屋でも売買でき、店の種類ごとに品揃えの傾向が付く | 宿屋と鍛冶屋でも売買でき、店の種類ごとに品揃えの傾向が付く | 1 |  |
| [`341_shopkeeper_attitude`](MODS.md#341_shopkeeper_attitude-店主の人柄と主人公との関係で売買の値段が変わる) | 店主の人柄と主人公との関係で売買の値段が変わる | 店主の人柄と主人公との関係で売買の値段が変わる | 6 |  |
| [`342_attack_animations`](MODS.md#342_attack_animations-攻撃の演出が武器と属性に合ったものになる) | 攻撃の演出が武器と属性に合ったものになる | 攻撃の演出が武器と属性に合ったものになる | 1 |  |
| [`343_stable_diffusion`](MODS.md#343_stable_diffusion-stable-diffusion-の解像度サンプラーモデルプロンプトを差し替える) | Stable Diffusionの各種差し替え | Stable Diffusion の解像度・サンプラー・モデル・プロンプトを差し替える | 63 |  |
| [`344_quest_return_days`](MODS.md#344_quest_return_days-依頼から帰還すると日付が進む) | 依頼から帰還すると日付が進む | 依頼から帰還すると日付が進む | 2 |  |
| [`345_date_display`](MODS.md#345_date_display-現在地の下に日付を表示する) | 現在地の下に日付を表示する | 現在地の下に日付を表示する | 3 |  |
| [`346_player_trait_effects`](MODS.md#346_player_trait_effects-主人公の特質を能力値戦闘店の値段に効かせる) | 主人公の特質を能力値・戦闘・店の値段に効かせる | 主人公の特質を能力値・戦闘・店の値段に効かせる | 8 |  |
| [`347_conversation_expressions`](MODS.md#347_conversation_expressions-会話の相手の表情が台詞に合わせて変わる) | 会話の相手の表情が、台詞に合わせて変わる | 会話の相手の表情が、台詞に合わせて変わる | - |  |
| [`348_party_departure`](MODS.md#348_party_departure-依頼後も仲間が残り会話で別れられる) | 依頼後も仲間が残り、会話で別れられる | 依頼後も仲間が残り、会話で別れられる | 6 |  |
| [`349_labor_overhaul`](MODS.md#349_labor_overhaul-労働まわりの全面改修) | 労働まわりの全面改修 | 労働まわりの全面改修 | 66 |  |
| [`350_body_augmentation`](MODS.md#350_body_augmentation-素材を体に組み込む人体改造) | 素材を体に組み込む人体改造 | 素材を体に組み込む人体改造 | 16 |  |
| [`351_blacksmith_overhaul`](MODS.md#351_blacksmith_overhaul-鍛冶オーバーホール) | 鍛冶オーバーホール | 鍛冶オーバーホール | 10 |  |
| [`352_craft_overhaul`](MODS.md#352_craft_overhaul-クラフトオーバーホール) | クラフトオーバーホール | クラフトオーバーホール | 4 |  |
| [`353_unarmed_combat`](MODS.md#353_unarmed_combat-素手戦闘の拡張) | 素手戦闘の拡張 | 素手戦闘の拡張 | 2 |  |
| [`354_rival_adventurer`](MODS.md#354_rival_adventurer-ライバル冒険者の追加) | ライバル冒険者の追加 | ライバル冒険者の追加 | 59 |  |
| [`355_trade_overhaul`](MODS.md#355_trade_overhaul-売買オーバーホール) | 売買オーバーホール | 売買オーバーホール | 4 |  |
| [`356_quest_board`](MODS.md#356_quest_board-依頼掲示板オーバーホール) | 依頼掲示板オーバーホール | 依頼掲示板オーバーホール | 2 |  |
| [`357_world_map`](MODS.md#357_world_map-世界の地図を見られるようにする) | 世界の地図を見られるようにする | 世界の地図を見られるようにする | - |  |
| [`358_personal_requests`](MODS.md#358_personal_requests-親しくなった人が個人的な頼みごとをしてくる) | 親しくなった人が個人的な頼みごとをしてくる | 親しくなった人が個人的な頼みごとをしてくる | 1 |  |
| [`359_side_stories`](MODS.md#359_side_stories-5章つづきのサイドストーリーを遊ぶ) | 5章つづきのサイドストーリーを遊ぶ | 5章つづきのサイドストーリーを遊ぶ | - |  |
| [`401_battle_character_context`](MODS.md#401_battle_character_context-戦闘の審判へ同行者の人物と装備を見せる) | 戦闘の審判への仲間の情報補完 | 戦闘の審判へ同行者の人物と装備を見せる | - |  |
| [`402_party_inventory_transfer`](MODS.md#402_party_inventory_transfer-仲間とアイテムを受け渡しできる) | 仲間とのアイテム受け渡し | 仲間とアイテムを受け渡しできる | - |  |
| [`403_npc_social_memory`](MODS.md#403_npc_social_memory-npc同士がお互いを認知し関係を覚える) | NPC同士の認知と関係記憶 | NPC同士がお互いを認知し、関係を覚える | 5 |  |
| [`404_party_talk`](MODS.md#404_party_talk-パーティーメンバー全員と話す) | パーティーメンバーと話す | パーティーメンバー全員と話す | 7 |  |
| [`405_regional_economy`](MODS.md#405_regional_economy-街ごとの需給表示特産品) | 地域毎に物価が変動する | 街ごとの需給・表示・特産品 | 11 |  |
| [`407_npc_starting_equipment`](MODS.md#407_npc_starting_equipment-パーティーに加わった-npc-に初期装備を一度だけ持たせる) | NPC初期装備 | パーティーに加わった NPC に初期装備を一度だけ持たせる | - |  |
| [`408_visual_changes_based_on_equipment`](MODS.md#408_visual_changes_based_on_equipment-立ち絵を再生成すると装備の見た目が描き足される) | 装備品に応じた立ち絵の追加描写 | 立ち絵を再生成すると装備の見た目が描き足される | 1 |  |
| [`410_weapon_skill_chance`](MODS.md#410_weapon_skill_chance-武器にたまにスキルが付く) | 武器にたまにスキルが付く | 武器にたまにスキルが付く | 13 |  |
| [`411_equipment_bonuses`](MODS.md#411_equipment_bonuses-高品質の装備に能力値補正や武器防具の効果が付く) | 高品質の装備に能力値補正や武器・防具の効果が付く | 高品質の装備に能力値補正や武器・防具の効果が付く | 48 |  |
| [`413_quest_outfit_portraits`](MODS.md#413_quest_outfit_portraits-依頼中と戦闘中は用意した戦闘服の絵に替える) | 依頼中と戦闘中は、用意した戦闘服の絵に替える | 依頼中と戦闘中は、用意した戦闘服の絵に替える | - |  |
| [`414_quest_dungeon_route`](MODS.md#414_quest_dungeon_route-依頼の地点を順に進め最終ボスを最後の地点で出す) | 依頼の地点を順に進め、最終ボスを最後の地点で出す | 依頼の地点を順に進め、最終ボスを最後の地点で出す | 1 |  |
| [`415_party_status_outfits`](MODS.md#415_party_status_outfits-仲間のステータス画面表示と様子見主人公と仲間の衣装変更機能の追加) | 仲間のステータス画面表示と様子見、主人公と仲間の衣装変更機能の追加 | 仲間のステータス画面表示と様子見、主人公と仲間の衣装変更機能の追加 | 6 |  |

---

## 計測（52本）

ゲームは変えない。`out\` にログを残すだけ。デバッグモードのときだけ読み込まれる。

| フォルダ | 何を測るか |
|---|---|
| `200_probe_bug_sites` | 未解決のクラッシュ地点を、失敗時だけでなく毎回計測する |
| `201_probe_missing_attr` | `FreeInputStart` の欠落属性を読んでいる箇所を特定する |
| `202_probe_summarizers` | サマライザ／ファシリテータの引数を測り、空 `Literal[]` の発生源を追う |
| `203_probe_create_model` | pydantic モデル生成の瞬間に空 `Literal[]` を検出し、呼び出し元まで記録する |
| `204_probe_prompt_bloat` | EVENTLOG / DEDUP / サイドカー起動という3つのプロンプト肥大化挙動と、ローカル LLM のリクエストごとのプロンプトと出力のトークン数・コンテキスト長あふれを測る |
| `205_probe_player_events` | プレイヤーの行動をトリガーにしたイベントの差し込み場所を特定する |
| `206_probe_quest_flow` | クエストの受注経路と、選択肢ボタンの登録方法を特定する |
| `207_probe_battle_bgm` | BGM を鳴らす・止める呼び出しと、鳴っているミキサーの本数（うち曲の本数）を監視する（戦闘BGMの直しが退行していないかの監視） |
| `208_probe_item_detail` | アイテム説明欄の opacity の上げ下げを監視し、閉じた後も残る原因を測る（寸法は最初の数品だけ記録する） |
| `209_probe_free_facility` | シーン記述エンジンの中身（ステップ・フラグのスコープ・プログラムの出所）を記録し、MOD から使えるかを測る |
| `210_probe_character_state` | NPC の死亡のフラグを特定し、誰がその NPC を参照しているかを数えて、フラグだけで安全に退場させられるかを測る |
| `211_probe_text_speed` | 本文の1文字ごとの間隔・`app.text_speed`・フレームレート・ラベルのテクスチャ作り直しの重さを測る |
| `212_probe_character_sheet` | プレイヤーの人物欄の実寸と組み立てを記録し、載せられる値（手配度・スキル・特性）の在り処を確かめる |
| `213_probe_npc_memory` | ゲーム自身が NPC ごとに覚えるもの（`memory`・`life_log`・`relationship`・`knowledge`）の実体を測る |
| `214_probe_new_character` | 新規作成したキャラクタが経験値0のままレベル60で始まる経路を調べる |
| `215_probe_event_roll` | クエスト中のミニイベントの成否判定を記録する |
| `216_probe_llm_overlap` | LLM リクエストの多重送信をプロセス内で数える（`127_` の `--parallel 1` によるキュー待ちが実プレイでどれだけ起こるか） |
| `217_probe_area_move` | エリア移動の未実測部分を録る |
| `218_probe_vacation` | 宿の宿泊の未実測部分を録る |
| `219_probe_crash_log` | 本体のクラッシュ記録が壊れる退行を監視する |
| `220_probe_bounty_hunter` | 手配度に応じて追手を出す MOD（`316_`）を書くための下調べ |
| `221_probe_item_level` | 品物のレベルを誰が決めているかを録る |
| `222_probe_battle_mechanics` | 戦闘の数の作られ方を録る |
| `223_probe_party_equipment` | 本体のアイテム popup と `ItemEquipManager` / `ItemUnequipManager` の入口を観測し、MOD なしのゲームが実際に誰の `equipments` を書き換えるかを測る |
| `224_probe_npc_carryover` | ロードのどの地点から世界へ NPC を入れられるかを測る |
| `225_probe_area_quest_difficulty` | 街を初めて訪ねたとき、依頼の難易度を誰がどう決めるかを記録する |
| `226_probe_item_consume` | 回復アイテムを使ったとき、何が誰にどれだけ効くかを録る |
| `227_probe_shop_stock` | 買った品が店の棚へ戻るのはどこかを録る |
| `228_probe_area_move_reject` | エリア移動の拒否（`area_move_rejector`）が、同行者の何を読んで決めているかを録る |
| `229_probe_mod_npc` | ローダの `modnpc`（MOD だけが持つ NPC と、正規 NPC への被せ）を実機に通す |
| `230_probe_image_generation` | 画像生成のバックエンドと出口を記録する |
| `231_probe_training` | 施設での訓練の暦を録る |
| `232_probe_facility_choices` | 宿屋だけ `出る` が先頭に並ぶ原因を測る |
| `233_probe_colosseum` | 闘技場の試合を録る |
| `234_probe_busy_display` | 待機表示（選択肢の枠の「…」）を録る |
| `235_probe_sound_effects` | 効果音を記録する |
| `236_probe_enemy_stats` | 敵と味方の強さの出所を録る |
| `237_probe_affinity` | NPC のプレイヤーへの好感度（`relationship.player.affinity`）がいつ・どれだけ動くかを録る |
| `238_probe_prison` | 逮捕・裁判・服役・釈放の流れを録る |
| `239_probe_game_flags` | ゲームの「〜の最中」のフラグ 7 つ（`in_battle` / `in_boss_battle` / `in_colosseum_battle` / `in_conversation` / `in_free_input` / `in_action_in_conversation` / `in_shopping`）を録る |
| `240_probe_stamina` | 主人公と同行者のスタミナ（`physical_integrity` / `max_physical_integrity`）と疲労のフラグ（`exhausted`）が変わるたびに、呼び出し元の連鎖と、依頼や戦闘の最中かを記録する |
| `241_probe_world_bulk` | 世界の一括生成（main_026 から、世界→一括生成）で、残りの仕事の種類ごとの件数、仕事1件の時間と、そのうち画像を描いた時間（GPU）・CPU・待ち（主に LLM）を録る |
| `242_probe_world_reads` | 遊んでいる最中にゲームが世界の生データ（`app.world_dict`、`world_data.json` の内容）を引いた箇所を、呼び出し元の関数と行・呼び出しの連鎖・初めて見たときの場面とスレッド・その後の回数で録る |
| `243_probe_value_curves` | 難易度と品の価値から数を作るゲームの関数が、76 を超えたときにどう振る舞うかを録る |
| `244_probe_ability_reads` | ゲームが能力値をどこで読み、そこから作る値（攻撃力・魔力・防御・最大 HP）をいつ組み直すかを録る |
| `245_probe_shop_negotiation` | 店の売買の画面で値切ったとき、決まった額が品のどこに書かれ、いつまで残るかを録る |
| `246_probe_charamake_traits` | キャラ作成画面が特質をどこに持ち、特質のウィンドウが何でできているかを録る |
| `247_probe_labor` | 役場の労働と裏の事務所の闇労働の流れを録る |
| `248_probe_medical` | 医療施設の治療で何が起きるかを録る |
| `249_probe_reinforcement` | 鍛冶屋の装備の強化で何が起きるかを録る |
| `250_probe_craft` | クラフトで何が起きるかを録る |
| `251_probe_language` | MOD のフックに何語の文が届くかを録る |

---

## 提供を受けた MOD

外部の MOD 作者から提供を受けて同梱している 20 本。

番号の帯では数えられない。
いま提供を取り込む先は出どころの帯（`4xx`）だが、
その帯が出来る前に取り込んだものは種別どおりの帯に入っており、
番号を振り直すと遊んでいる人の `state\` と設定が行方不明になるので動かしていない。
数える先は `mod.json` の `author` で、この表もそこから組む。

権利の所在は [NOTICE](../NOTICE) が持つ。
提供者がここに居て NOTICE に居なければ `tools/check_mods.py` が止める。

| フォルダ | 提供 | 取り込み |
|---|---|---|
| [`117_message_text_integrity`](MODS.md#117_message_text_integrity-長い本文が消える件の修正) | yoshinari/tomotomo-y 様 | そのまま取り込み |
| [`118_batch_message_render`](MODS.md#118_batch_message_render-本文の出し方逐次一括と既読の色を選ぶ) | yoshinari/tomotomo-y 様 | 提供者と共同 |
| [`119_fix_crime_attribution`](MODS.md#119_fix_crime_attribution-他人の犯罪が主人公のものになるのを直す) | yoshinari/tomotomo-y 様 | そのまま取り込み |
| `223_probe_party_equipment` | MoririnJP 様 | そのまま取り込み |
| [`311_npc_profile_memory`](MODS.md#311_npc_profile_memory-npcが会話の内容を覚える) | yoshinari/tomotomo-y 様 | 提供者と共同 |
| [`401_battle_character_context`](MODS.md#401_battle_character_context-戦闘の審判へ同行者の人物と装備を見せる) | MoririnJP 様 | そのまま取り込み |
| [`402_party_inventory_transfer`](MODS.md#402_party_inventory_transfer-仲間とアイテムを受け渡しできる) | MoririnJP 様 | そのまま取り込み |
| [`403_npc_social_memory`](MODS.md#403_npc_social_memory-npc同士がお互いを認知し関係を覚える) | MoririnJP 様 | そのまま取り込み |
| [`404_party_talk`](MODS.md#404_party_talk-パーティーメンバー全員と話す) | MoririnJP 様 | 提供者と共同 |
| [`405_regional_economy`](MODS.md#405_regional_economy-街ごとの需給表示特産品) | MoririnJP 様 | 提供者と共同 |
| [`406_user_role_fix`](MODS.md#406_user_role_fix-クラウド-api-の-geminiclaude-でuser-role-の無い依頼が返らない断られるのを防ぐ) | MoririnJP 様 | 提供者と共同 |
| [`407_npc_starting_equipment`](MODS.md#407_npc_starting_equipment-パーティーに加わった-npc-に初期装備を一度だけ持たせる) | MoririnJP 様 | そのまま取り込み |
| [`408_visual_changes_based_on_equipment`](MODS.md#408_visual_changes_based_on_equipment-立ち絵を再生成すると装備の見た目が描き足される) | MoririnJP 様 | そのまま取り込み |
| [`409_fix_crafted_item_type`](MODS.md#409_fix_crafted_item_type-右クリックに消費が出ない飲食物薬を使えるようにする) | わさの 様 | 提供者と共同 |
| [`410_weapon_skill_chance`](MODS.md#410_weapon_skill_chance-武器にたまにスキルが付く) | わさの 様 | 提供者と共同 |
| [`411_equipment_bonuses`](MODS.md#411_equipment_bonuses-高品質の装備に能力値補正や武器防具の効果が付く) | わさの 様 | 提供者と共同 |
| [`412_miniboss_before_boss`](MODS.md#412_miniboss_before_boss-依頼の最終ボスの前に残っている中ボスとの戦闘を起こす) | ANDO SUMMER 様 | 提供者と共同 |
| [`413_quest_outfit_portraits`](MODS.md#413_quest_outfit_portraits-依頼中と戦闘中は用意した戦闘服の絵に替える) | ANDO SUMMER 様 | 提供者と共同 |
| [`414_quest_dungeon_route`](MODS.md#414_quest_dungeon_route-依頼の地点を順に進め最終ボスを最後の地点で出す) | ANDO SUMMER 様 | 提供者と共同 |
| [`415_party_status_outfits`](MODS.md#415_party_status_outfits-仲間のステータス画面表示と様子見主人公と仲間の衣装変更機能の追加) | サ行 様 | 提供者と共同 |

---

## 提案を取り込んだ MOD

MOD 自体はこちらの著作物で、機能の一部を外部からの提案（PR）で取り込んだ 5 本。
上の「提供を受けた MOD」とは分けてある（出どころが違う）。

権利の所在は [NOTICE](../NOTICE) が持つ。

| フォルダ | 提案 |
|---|---|
| [`130_currency_unit`](MODS.md#130_currency_unit-通貨の呼び名と所持金の表示を変える) | MoririnJP 様 |
| [`136_cloud_model_override`](MODS.md#136_cloud_model_override-クラウドのモデルを差し替える) | MoririnJP 様 |
| [`314_area_move_custom`](MODS.md#314_area_move_custom-エリア移動の日数料金文言を変える) | MoririnJP 様 |
| [`322_battle_bgm`](MODS.md#322_battle_bgm-戦闘bgmを置いた曲から選んで鳴らす) | ANDO SUMMER 様 |
| [`335_player_portrait_regenerate`](MODS.md#335_player_portrait_regenerate-人物欄から主人公の立ち絵を描き直せる) | MoririnJP 様 |
