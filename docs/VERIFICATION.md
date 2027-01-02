# VERIFICATION: 現在地

何がどこまで確かめられているかの一覧（§1）と、未確認項目と確認手順の目次（§3）、運用上の取り決め（§4）。

- 節の本文は1節1ファイルで [verification/](verification/) に置く。
  `§3.88` は `verification/3.88.md`、`§2.50` は `verification/2.50.md`
- 実機・実データで何を見たかの記録（§2）の目次は [VERIFICATION_LOG.md](VERIFICATION_LOG.md)
- 「なぜそう実装したか」は TECH.md 側
- 節番号は §1〜§4 で通し。
  他の md とソースから `VERIFICATION.md §3.x` / `VERIFICATION_LOG.md §2.x` の形で参照されているので、欠番になっても詰めない
- §2 と §3 の目次は `tools/build_verification.py` が各ファイルの1行目から作る。
  手で書き換えても次の生成で消える。
  節を足すときは次の番号でファイルを作り、生成し直す
- 本文の `§2.x` / `§3.x` は同じツールがその節へのリンクにする。
  書くときは番号だけでよい

## 1. 一覧

> 表の `§2.x` / `§3.x` は [verification/](verification/) の同じ番号のファイル。

この一覧は実機で確かめる対象だけを載せる。
基盤（`000_` / `001_`）と計測（2xx）の大半は載せない。
同梱の全数と各 MOD の中身は [MODLIST.md](MODLIST.md)。
セルは状態と残りだけを書き、経緯は § の先に置く。

コードレビューで版を上げた MOD とローダの修正は、どれも実機で確かめていない（[§3.88](verification/3.88.md) と [§3.99](verification/3.99.md) で一部を確かめた）。
各行の「状態」はその前の版のもの。
変えたことと実機で見ることは、次の節に置く。

- [§3.75](verification/3.75.md): 36本
- [§3.80](verification/3.80.md): v1.14.0 の後、31本
- [§3.87](verification/3.87.md): v1.14.0 からの変更
- [§3.88](verification/3.88.md): 全体のレビュー、30本余り
- [§3.99](verification/3.99.md): v1.15.0 から v1.16.0
- [§3.103](verification/3.103.md): v1.16.2 から v1.17.0
- [§3.179](verification/3.179.md): 既知の不具合7件の修正
- [§3.180](verification/3.180.md): フル GC による停止の短縮と、読み直しても残る前の画面
- [§3.181](verification/3.181.md): 裏稼業の冒険者
- [§3.183](verification/3.183.md): 敵に回る冒険者・仲間の反応・罪の記録
- [§3.185](verification/3.185.md): v1.24.2 から v1.25.0 まで

### 修正（100番台）

| mod | 直すこと | 状態 | 根拠 |
| --- | --- | --- | --- |
| `100_fix_kivy_shutdown` | Kivy 終了時の `ctypes.ArgumentError` | 決着（発火し、クラッシュにならなかった） | [§2.1](verification/2.1.md) |
| `101_fix_npc_employ_price` | `KeyError: 80`（雇用価格の定義域外） | 決着〔main_024 で本体が取込〕 | [§2.2](verification/2.2.md) |
| `102_fix_prompt_dedup` | DEDUP | 発火は確認、発生源が本体で直った〔main_023〕 | [§2.3](verification/2.3.md) |
| `103_fix_eventlog_trim` | EVENTLOG | 実経路で検証済〔main_024〕 | [§2.3](verification/2.3.md) |
| `104_balance_area_bgm` | エリア BGM の偏り | 決着（差し替え3件）。既存3世界の是正は未実行 | [§2.4](verification/2.4.md) / [§3.4](verification/3.4.md) |
| `105_fix_schema_compact` | COMPACT | 決着（2,803 件で 73.3% 減）。`127_` に取り込み済 | [§2.3](verification/2.3.md) |
| `139_fix_quest_generation_runaway` | 依頼の生成で敵の一覧がコンテキスト長を使い切る | ゲームの中で1回成立（ゲーム抜きでは上限なし 12 回中 8 回失敗、上限あり 40 回とも型どおり）。OpenAI 互換サーバーの経路もゲームの中で1回成立。町を作るときの依頼は版3 で対象に入れ、失敗していた町がゲームの中で1回で作れた（ゲーム抜きでは上限なし 6 回中 3 回失敗、上限あり 9 回とも型どおり）。残るのは LM Studio そのものと OpenAI 本家（[§3.135](verification/3.135.md)） | [§3.81](verification/3.81.md) |
| `106_fix_battle_bgm_restore` | 戦闘後に BGM が戻らない | 決着〔main_024〕。戦闘の最中のセーブの読み込みも成立（[§3.109](verification/3.109.md)） | [§2.5](verification/2.5.md) / [§3.1](verification/3.1.md) |
| `107_fix_battle_flag_stuck` | 戦闘・闘技場・売買のフラグが残る | 決着（版7 のロードの見分けまで）。残るのは窓口への移し替え（[§3.113](verification/3.113.md)） | [§3.73](verification/3.73.md) / [§3.86](verification/3.86.md) / [§3.91](verification/3.91.md) |
| `108_fix_shop_inventory_overflow` | 売買画面の `IndexError` | 修正済だが救済経路が一度も発火せず、起こせない。main_024 で直り `superseded` | [§2.16](verification/2.16.md) / [§3.8](verification/3.8.md) |
| `109_fix_item_detail_autosize` | アイテム説明欄が固定サイズ | 決着（縦 500→1300、横 324→405） | [§2.17](verification/2.17.md) / [§3.9](verification/3.9.md) |
| `110_fix_character_name_path` | 名前の `"` で画像が生成できない | 決着〔main_024〕。残るのは窓口への移し替え（[§3.113](verification/3.113.md)） | [§2.14](verification/2.14.md) / [§2.15](verification/2.15.md) / [§3.7](verification/3.7.md) |
| `111_llm_prompt_replace` | プロンプトの置換ルール | 決着（ローカル + Gemini / OpenAI / Claude の4経路で発火。同梱 26 グループ） | [§2.24](verification/2.24.md) / [§2.43](verification/2.43.md) |
| `112_ui_text_spacing` | 本文の行間が広い | 決着（1.8 → 1.44、退行2件も） | [§2.25](verification/2.25.md) / [§2.32](verification/2.32.md) |
| `113_ui_text_expand` | 本文の表示域が狭い | 成立 | [§2.26](verification/2.26.md) / [§2.33](verification/2.33.md) |
| `114_ui_input_focus` | 送信のたびにフォーカスが外れる | 成立（3系統、版3 まで） | [§2.27](verification/2.27.md) / [§3.88](verification/3.88.md) |
| `115_ui_item_list_fit` | アイテム一覧が画面の上へはみ出す | 成立（20件が2列）。残るのはウィンドウの追従とスキル一覧 | [§2.28](verification/2.28.md) |
| `116_ui_party_expand` | 4人目以降の仲間が出ない | 成立（7人まで、版3 のページ送りは3ページまで）。キャラクターシートの間は閉じておく動きも成立（[§3.191](verification/3.191.md)）。残るのは足した枠の立ち絵とウィンドウの高さの上限 | [§2.44](verification/2.44.md) / [§3.79](verification/3.79.md) |
| `117_message_text_integrity` | 長い本文で画面が空になる | 発火（溜まった本文は最大57万文字、画面は 1,043〜2,424文字）。117 抜きの見え方は未測。`prefix` の穴は10月以降の記録に兆し無し | [§2.34](verification/2.34.md) / [§3.29](verification/3.29.md) |
| `118_batch_message_render` | 本文の出し方と灰色化 | 成立 | [§2.45](verification/2.45.md) / [§3.20](verification/3.20.md) |
| `119_fix_crime_attribution` | 第三者の犯罪が主人公の扱いになる | 発火（帳消し4件、クラウド経路も） | [§2.41](verification/2.41.md) / [§2.49](verification/2.49.md) |
| `120_fix_npc_name_collision` | NPC の名前が重複する | 発火（改名10件）。`ALWAYS_RENAME`・一括生成の町での改名・改名したときの文の中の名前（版12）は実機で成立（[§3.178](verification/3.178.md)）。残るのは起動の初期登録の重なりの直し（版9）・窓口への移し替え（[§3.113](verification/3.113.md)） | [§2.35](verification/2.35.md) / [§3.30](verification/3.30.md) / [§3.109](verification/3.109.md) |
| `121_ui_character_sheet` | 人物欄の右半分が空 | 成立。残るのはウィンドウの追従・プレイヤー以外の人物欄・長い二つ名・箱を広げた後のマウスオーバーの説明・健康状態の欄でウィンドウの大きさを変えたとき | [§2.46](verification/2.46.md) / [§3.77](verification/3.77.md) / [§3.130](verification/3.130.md) / [§3.131](verification/3.131.md) |
| `122_ui_conversation_log` | 流れた本文が読み返せない | 成立（3世界・壊れ行0）。開くときの時間（版7）は [§3.157](verification/3.157.md) | [§3.21](verification/3.21.md) |
| `123_fix_new_character_level` | 新規キャラが経験値0のままレベル60 | 本体が main_025 で取込、`superseded`。既存セーブの修復は未 | [§2.36](verification/2.36.md) |
| `124_ui_craft_window_fit` | 「作成」と矢印がグリッドと重なる | ボタン側は成立、矢印側も座標では解けた。残るのは目視 | [§3.22](verification/3.22.md) |
| `125_balance_charisma_impression` | 魅力に振ると全員から最上段で見られる | 決着（確認5件。閾値 8/11/14/17/20） | [§3.23](verification/3.23.md) |
| `126_ui_title_version` | MOD が効いているか画面から分からない | 決着。ローダに取り込み済（`title_version`、TECH.md §5.14）。残るのはタイトルへ戻って組み直す経路と、互換サーバーのモデル名の行（2026-12-28 に追加。オフラインの検査だけ。ローカルの LLM は成立） | [§2.47](verification/2.47.md) / [§3.24](verification/3.24.md) |
| `127_llm_response_speed` | ローカル LLM の応答速度 | 成立（起動15回）。残るは4点 | [§2.48](verification/2.48.md) / [§3.25](verification/3.25.md) |
| `128_item_image_variety` | アイテム画像が同じ画像に集中する／素材に無い品の画像 | 選定・散り・銃の画像・45分類・ジャンルの重み・255色の作り直しはゲームの中で成立。残るのはイベントで出た品の外見文と「外見文→画像」の対応表 | [§3.26](verification/3.26.md) |
| `129_balance_item_price` | レア度が値段に反映されない | 決着（決済まで、`reconcile` 0行） | [§3.19](verification/3.19.md) |
| `130_currency_unit` | 通貨の呼び名と所持金の表示 | 成立。残るのは古いセーブの文とワールド個別（版4） | [§3.37](verification/3.37.md) / [§3.57](verification/3.57.md) / [§3.88](verification/3.88.md) |
| `131_sharp_portrait` | NPC・敵・背景の画像が荒くされ、敵が透け、顔の検出も外れる | 立ち絵・敵・背景の通し・敵の背景抜き・YuNet は成立。人間の敵の色調と戦闘画面の倍率は衛兵戦で成立。残るのは闘技場の相手・誤検出率・フラグがスレッドを跨がないこと | [§3.43](verification/3.43.md) / [§2.80](verification/2.80.md) |
| `132_npc_variety` | NPC の外見・性格・経歴が役職の型で埋まる | 決着（役職の型の語 59% → 10%）。必須施設以外の主の種（版7）は送信の試しと実機の町2つで成立。裏の顔・ワールドに合わせた句と住人の種類（版8）は実機・ローカル LLM・一括生成で成立。平穏な来歴・最初の町に付く因縁・町の人物を1人ずつ書き直す機能は実機（ローカル LLM）で成立。残るのは、1人ずつの書き直しのクラウドと英語の世界での実機。人物に合った年齢（版9）は町・単体・世界の生成・一括生成の実機で成立（クラウドは未確認） | [§3.47](verification/3.47.md) / [§3.77](verification/3.77.md) / [§3.93](verification/3.93.md) / [§3.159](verification/3.159.md) / [§3.178](verification/3.178.md) |
| `133_ui_area_difficulty` | 移動先に難易度帯を添える | 決着。残るのは町の名前の差し替え（狙って起こせない。[§3.133](verification/3.133.md)） | [§3.49](verification/3.49.md) |
| `134_balance_item_effects` | 回復アイテムが一律でスタミナを払う | 成立。仲間に使う経路（版10）も実機で成立（[§3.187](verification/3.187.md)） | [§3.51](verification/3.51.md) |
| `135_fix_inn_button_order` | 宿屋だけ `出る` が先頭（GAME.md §2.2） | 成立（6回とも並べ直し、OFF にすると戻る）。店・部屋選び・活動の並びが変わらないことはオフラインのみ | - |
| `136_cloud_model_override` | 一覧に無いクラウドのモデルを選べない | Luna・Sonnet 5.5・Haiku 5.5・キャッシュ・町の生成は成立、Opus 5.5 / Haiku 4.5 は疎通。user の補い（元の `406_`）は Claude と Gemini で成立。途中で切れた返答の送り直し（版12）は実機で成立。残るのは Astra と英語の札 | [§3.71](verification/3.71.md) |
| `137_fix_npc_skill_uses` | 使い切ったスキルを使い続ける | 使い切りを隠すのは成立。残るのは重ねがけ止めと審判の途中の保存（[§3.133](verification/3.133.md)） | [§3.77](verification/3.77.md) / [§3.88](verification/3.88.md) |
| `138_fix_character_image_refresh` | 再生成した立ち絵と顔が画面に出ない | 成立（立ち絵と顔の2枚） | [§2.94](verification/2.94.md) |
| `140_fix_busy_dots_speed` | 待機中の「…」が速く流れる | `152_` に取り込み済。成立（1本・約3.4コマ/秒。直す前は2〜7本） | [§3.88](verification/3.88.md) |
| `141_ui_free_input_echo` | 会話の外で送った文が本文に出ない | 成立（自由行動・戦闘・会話・値切り・依頼の中の行動と会話・裁判） | [§3.90](verification/3.90.md) |
| `142_balance_quest_stamina` | クリアでスタミナが上限の半分減る | 成立（10-08）。残るのは最大 HP の半分を超える被弾と保存の間の数え方（[§3.133](verification/3.133.md)） | GAME.md §2.19 |
| `143_fix_random_character` | ランダム作成が世界を渡さず、どの世界でも傭兵 | 世界と年齢は成立。才能点の目安は守られない（手当てしない）。残るのは窓口への移し替え（[§3.113](verification/3.113.md)） | [§3.93](verification/3.93.md) |
| `144_fix_hardcoded_worldview` | プロンプトと画像がダークファンタジーに決め打ち | 成立（5つの世界観で立ち絵も） | [§3.95](verification/3.95.md) |
| `145_fix_world_overview` | 入力した概要が書き直しに差し替わる | 成立 | [§3.96](verification/3.96.md) |
| `146_fix_save_only_entities` | セーブにしか無い施設や人物で、売買・人物の詳細・闘技場の試合が落ちる | 既定は OFF。ON で売買・闘技場・人物の詳細は成立。残るのは訓練場の入口 | [§3.107](verification/3.107.md) |
| `147_fix_party_flee` | 仲間を連れて逃げると主人公だけが抜け、仲間が戦い続ける | 依頼の戦闘・衛兵戦・闘技場で成立。残るのは逃げる手での勝ち（会話からの戦闘は仲間が加わらない） | [§3.110](verification/3.110.md) |
| `148_fix_enemy_panel_crash` | 戦闘の処理中に持ち物を開くと、敵の欄の更新の 0 除算でゲームが落ちる | `152_` に取り込み済。落ちなくなった（依頼の戦闘、敵の画像の生成中も） | [§3.123](verification/3.123.md) |
| `149_fix_injury_after_load` | セーブを読み込むと、怪我は残るのに能力値だけ元の値に戻る | `152_` に取り込み済。成立（題の画面からの読み直しと起動し直し） | [§3.131](verification/3.131.md) |
| `150_fix_companion_relationship` | 交流の外（依頼のクリアなど）で先に好感度50を超えた同行者は、宿で交流しても関係に「仲間」が付かない | 実機で #1 が成立。跨ぐ回・50未満・英語は未 | [§3.146](verification/3.146.md) |
| `151_fix_language_gaps` | 英語表示で闘技場の試合が始まらない・勝った後に止まる。ゲームの訳の表に無い文と、前の行に隠れる行が日本語のまま出る | 英語表示で闘技場の申し込み・勝った後の英語の要約・訳の見本は実機で成立。繁体字は未 | [§3.151](verification/3.151.md) |
| `152_fix_small_bugs` | 細かい不具合のまとめ（待機表示の速さ・戦闘中の持ち物・読み込み後の怪我・施設の採番カウンタ・読み込めない世界・店の棚・生成された街での行動が `world_data.json` に入る・エピローグの後の画面・立ち絵の無い人物・途中で読み込んだストーリークエスト・一覧の画面の「戻る」） | 9件は成立（エピローグの後の画面は [§3.92](verification/3.92.md)、立ち絵の無い人物は [§3.179](verification/3.179.md)。採番と読み込めない世界と `world_data.json` は MOD なしでの再現も）。店の棚の並べ方は実セーブの試算と検査だけで、実機は未。一覧の画面の「戻る」は、ゲームの中で組んだ画面の画像で塗りを確かめた（フックを通した表示は未） | [§3.153](verification/3.153.md)・[§3.154](verification/3.154.md)・[§3.158](verification/3.158.md)・[§3.161](verification/3.161.md)・[§3.190](verification/3.190.md) |
| `153_fix_prompt_errors` | ゲームのプロンプトが型と食い違い、街の生成で必須の5施設が欠ける（Haiku 5.5 で9街中7街） | ゲームの中で成立。Haiku 5.5 で作った日本語と英語の世界の27街が全部そろった（うち12街は再リクエストで足した）。表の27行のうち26行がゲームの中で当たった（エンディングまで）。直しの効き目の送り比べは街の生成とローカルの4種だけ。Gemini・OpenAI の経路は未 | [§3.155](verification/3.155.md) |

〔…で本体が取込〕の7本（`101_` / `103_` / `106_` / `108_` / `110_` が main_024、`102_` が main_023、`123_` が main_025）は `superseded` で既定では読み込まない。
本体が退行したときに戻せるよう一覧に残してある。
確かめ直すにはデバッグモードを入れる（TECH.md §3.2.5）。
`107_` も main_024 で一度降ろしたが、闘技場のフラグが本体に残っていたので版2で戻した。

### 機能追加（300番台）

| mod | 状態 |
| --- | --- |
| `300_event_facility_arrival` | 成立（両モード。[§2.8](verification/2.8.md)）。残るのは到着の会話をほかの MOD に譲る形（[§3.80](verification/3.80.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・売買のウィンドウの上から会話が始まる直し（[§3.116](verification/3.116.md)）・字数切りの撤去（[§3.128](verification/3.128.md)） |
| `301_quest_from_conversation` | 成立（[§2.13](verification/2.13.md) / [§2.62](verification/2.62.md)。宣言型の API・依頼人の一覧と街の噂・依頼の窓口も）。残るのは自由入力の経路（[§3.2](verification/3.2.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・字数切りの撤去（[§3.128](verification/3.128.md)） |
| `302_leave_party_in_conversation` | 成立。`348_` に書き直して取込済（[§3.138](verification/3.138.md)） |
| `303_quest_end_party_to_guild` | 発火。置く側は未発火（[§3.3](verification/3.3.md)）。`348_` に書き直して取込済（[§3.138](verification/3.138.md)） |
| `304_quest_end_keep_party` | 成立。`348_` に書き直して取込済（[§3.138](verification/3.138.md)） |
| `306_party_train_exp` | 発火（同額 686852 exp）。6回とも同行者ゼロで、仲間のレベルアップは未観測（[§3.12](verification/3.12.md)） |
| `307_area_move_dungeon` | 成立（0 日・体力不足の断り・日数・依頼の窓口も）。残るのは放棄の経路と、暦が止まる経路を消した形（[§3.13](verification/3.13.md)） |
| `308_battle_damage_display` | 成立。残るのはコロシアムと、味方が倒れた／逃げた場合（[§3.14](verification/3.14.md)） |
| `309_office_pardon` | 成立。`336_` に取り込んで取込済（[§3.136](verification/3.136.md)）。残るのは投獄・市民権との関係（[§3.15](verification/3.15.md)） |
| `311_npc_profile_memory` | 発火（3世界）。受け答えが変わったかは未評価（[§2.38](verification/2.38.md)）。残るのは窓口への移し替え（[§3.113](verification/3.113.md)）と字数切りの撤去（[§3.128](verification/3.128.md)） |
| `312_shop_restock` | 前提・売り切れを保つ・生成が落ちた店・英語の外見文・宿屋と鍛冶屋の分岐・返答が足りない回の埋め合わせ（版15。[§3.179](verification/3.179.md)）は成立。残るのは偏り（[§3.16](verification/3.16.md) / [§3.52](verification/3.52.md) / [§3.94](verification/3.94.md)）・テンプレートの無い店の直し（版8）・字数切りの撤去（[§3.128](verification/3.128.md)） |
| `313_event_ability_check` | 自由入力は加点まで成立（[§3.18](verification/3.18.md)）、フィールドイベントも23件発火（[§3.17](verification/3.17.md)） |
| `314_area_move_custom` | 成立（往復4移動・前払い3回・所持金0・距離補正・日数・差し替えのコピー）。残るのは「設定額以上・1000G未満」の帯と開いた道を徒歩で行く1回（[§3.27](verification/3.27.md)）・ワールド個別（[§3.57](verification/3.57.md)）・無効にして読む（[§3.109](verification/3.109.md)）・窓口への移し替え（[§3.113](verification/3.113.md)） |
| `315_vacation_custom` | 成立（宿の主に渡る文・出来事で変わった宿代・年齢加算・犬小屋・交流の締めの月数も）。残るのは月単位の加算（[§3.28](verification/3.28.md)） |
| `316_bounty_hunter` | 成立。`336_` に取り込んで取込済（[§3.136](verification/3.136.md)）。残るのは既定の設定での出方（#8）と、移動で読み込みが延びた回の重なり（#9）（[§3.35](verification/3.35.md)） |
| `317_reputation` | 成立（人物欄・名声・悪名・呼び名・評判の画面・闘技場の勝ち）。残るのは編纂の質・据え置き（[§3.36](verification/3.36.md)）と字数切りの撤去（[§3.128](verification/3.128.md)） |
| `318_area_difficulty_growth` | 成立（版2・上限 100・依頼の窓口）。残るのは版4（[§3.78](verification/3.78.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・`922_` の取り込み（[§3.139](verification/3.139.md)） |
| `319_battle_tactics` | 版18 の式・回避・見切りと版20 の防御のボタンは成立。残るのはレベル相応の装備での釣り合い（[§3.77](verification/3.77.md)）と、版22 の対象の向け直し（オフラインまで。[§3.127](verification/3.127.md)） |
| `320_guild_adventurer_recruit` | 決着（[§2.73](verification/2.73.md) / [§2.74](verification/2.74.md)。宣言型の API と募集も）。版10で募集した人を雇える ModNPC にし、雇用・依頼・戦闘・読み直し・MOD を外した読み込みまで実機で済（[§3.39](verification/3.39.md)） |
| `321_area_chronicle` | 成立。残るのは言及率の前後比較（[§3.40](verification/3.40.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・字数切りの撤去（[§3.128](verification/3.128.md)） |
| `322_battle_bgm` | 成立（[§2.79](verification/2.79.md)）。ワールド別の設定（版7）は闘技場で成立（[§3.164](verification/3.164.md)）。残るのはロード直後（[§3.42](verification/3.42.md)） |
| `323_npc_carryover` | 成立（5体、死亡と同行中も）。版9で持ち込んだ人を雇える ModNPC にし、会話・雇用・読み直し・次の主人公・1人だけ世界から外すまで実機で済。残るのは `403_` の社会関係（[§3.44](verification/3.44.md)）と窓口への移し替え（[§3.113](verification/3.113.md)） |
| `324_place_bgm` | 一部成立（[§2.83](verification/2.83.md)）。残るのは施設の段階・監視・覚えた曲の再訪・戦闘後（[§3.48](verification/3.48.md)）と窓口への移し替え（[§3.113](verification/3.113.md)） |
| `325_road_opening` | 成立（3経路・委託・切り拓く・依頼の窓口）。残るのは連打の門（[§3.50](verification/3.50.md)）と窓口への移し替え（[§3.113](verification/3.113.md)） |
| `326_npc_travel` | 出発・旅先・帰還まで成立。残るのは延期・セーブとロード・片付け（[§3.53](verification/3.53.md)）・街の中の外出（[§3.109](verification/3.109.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）。版8で世界の骨格に旅を書かない形にし、残っていた分の直しは実機で済。版10の前のセーブに戻したときの記録も成立（[§3.188](verification/3.188.md)） |
| `327_inn_quality` | 活動の数・常連・交流の相手・内訳の部屋の名前・同行者との交流の場所と選択肢は成立。残るのは感情の反映・簡易寝台・#6〜#9（[§3.54](verification/3.54.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・英語の選択肢と、起動し直すと残りの活動の数が消える不具合（[§3.147](verification/3.147.md)） |
| `328_quest_from_world` | #1・#2・#4 は成立。残るのは `301_` の会話から作る依頼（#3）（[§3.55](verification/3.55.md)） |
| `329_area_move_with_party` | 成立（版3）。残るのは所持金不足と `326_` との併用（[§3.56](verification/3.56.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・移動の間の保存（[§3.133](verification/3.133.md)） |
| `330_real_estate` | 管理人まで成立。残るのは4件と別件1つ・家と施設の一覧（[§3.62](verification/3.62.md)）・窓口への移し替え（[§3.113](verification/3.113.md)） |
| `331_facility_investment` | 6種類とも成立。残るのは無料の宿泊の前払いの食い違い・#11a・#14・手放す経路・家と施設の一覧（[§3.63](verification/3.63.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・建物の説明の生成（[§3.141](verification/3.141.md)） |
| `332_training_custom` | 成立。残るのはワールド個別（#8）と #14（[§3.64](verification/3.64.md)） |
| `333_equipment_slots` | 成立（版27 まで、自由枠も。版32 の装備欄の使い回しも）。残るのは所持品が満杯のとき（[§3.70](verification/3.70.md)）と窓口への移し替え（[§3.113](verification/3.113.md)） |
| `334_colosseum_custom` | 15項目とも成立。残るのは窓口への移し替え（[§3.113](verification/3.113.md)）と本文の1行（闘技場のある世界で未。[§3.133](verification/3.133.md)） |
| `335_player_portrait_regenerate` | 一通り成立（描き方の一覧・Shift でタグを作り直すも。[§2.94](verification/2.94.md)） |
| `336_crime_overhaul` | 大半が成立。残るのは [§3.84](verification/3.84.md) の冒頭・窓口への移し替え（[§3.113](verification/3.113.md)）・脱出の依頼人（[§3.115](verification/3.115.md)）・受注期限（版4。[§3.84](verification/3.84.md) の 71）・字数切りの撤去（[§3.128](verification/3.128.md)）・脱出と同房者の窓口（[§3.133](verification/3.133.md)）・`309_` / `316_` の取り込み（[§3.136](verification/3.136.md)）・裏の事務所の衛兵と追手の停止（[§3.137](verification/3.137.md)）・件数での解禁の残り（版10。[§3.84](verification/3.84.md) の 29）・裏稼業の冒険者の一部と、盗品買取商が開く前に閉じたと判断する不具合（版11。[§3.181](verification/3.181.md)）・仲間の反応と冒険者の追手の残り（版11。[§3.183](verification/3.183.md)） |
| `337_conversation_affinity` | 10項目とも成立。版2 の連携 API `talk_summary` も成立（[§3.89](verification/3.89.md) / [§2.91](verification/2.91.md)） |
| `338_town_incidents` | 版2 まで成立。残るのは #10 の引き直しと #1 の手のマウス（[§3.97](verification/3.97.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・待つ間に別のセーブを開いた場合（[§3.185](verification/3.185.md)）。前のセーブに戻したときの記録は成立（[§3.188](verification/3.188.md)） |
| `339_town_factions` | 13項目・ウィンドウ・住人の立場 #17・刺客 #21〜#26 は成立。版12で刺客を雇えない ModNPC にし、会話・戦闘・逃げ・勝ち・読み直しまで実機で済。版13の冒険者の刺客も成立（[§3.183](verification/3.183.md)）。版14の前のセーブに戻したときの記録も成立（[§3.188](verification/3.188.md)）。残るのは #16・#18 の口ぶり（[§3.98](verification/3.98.md)）・追手を作る場面（[§3.133](verification/3.133.md)）・OpenAI 互換サーバーの件数の上限（オフラインまで。[§3.135](verification/3.135.md)） |
| `340_shop_lineup` | 宿屋と鍛冶屋の売買と、鍛冶屋・診療所・312 の入れ替えの傾向は成立。残るのは雑貨屋と専門店と一括生成（[§3.114](verification/3.114.md)）・主との会話の売買の返答（版2）・売買のたびに足す品（[§3.105](verification/3.105.md)）・字数切りの撤去（[§3.128](verification/3.128.md)）・鍛冶屋が自由に足す武器・防具を1つか2つに（版7。[§3.158](verification/3.158.md)） |
| `341_shopkeeper_attitude` | 平時の判定・値段・通知・待ち・手配中・`336_` からの受け渡しは成立。残るのは宿屋に着いた時（[§3.108](verification/3.108.md)）・窓口への移し替え（[§3.113](verification/3.113.md)）・字数切りの撤去（[§3.128](verification/3.128.md)） |
| `342_attack_animations` | 型が届く・銃撃・差し替え・効果音・自由入力の審判・ローカル LLM は成立。残るのは 10-20 夕方に足した6種・控えめの画像・`water` の画面（[§3.111](verification/3.111.md)）と、審判のプロンプトの手引き（オフラインまで。[§3.135](verification/3.135.md)） |
| `343_stable_diffusion` | 解像度・材料・サンプラー・SDXL・プロンプトの規則・img2img と続けて描く・表情差分と追加の表情は成立。残るのは skip・版20 の二重掛けの直し・`sd_upscale.ini` の移行・`131_` を OFF にした組み合わせ・通常の生成でも続けて描く・闘技場で人間の敵を縦長に描く回・下絵の渡し方を替えた後の停止の体感（[§3.65](verification/3.65.md) / [§3.132](verification/3.132.md) / [§3.186](verification/3.186.md)） |
| `344_quest_return_days` | 攻略・放棄・上限・道中は成立。残るのは Gemma と長く遊んだときの釣り合い（[§3.124](verification/3.124.md)） |
| `345_date_display` | 表示・はみ出し（16 通りの起動サイズ）・日数・ロード・設定・新規開始は成立。残るのは小さい画面での倍率（[§3.125](verification/3.125.md)） |
| `346_player_trait_effects` | 置き換え・照合・条件・売値・LLM への添え書き・人物欄・作成画面は成立。残るのは戦闘の効果と代償・ローカル LLM・買値・体力半分以下の条件。severity の扱いは未決（[§3.130](verification/3.130.md)） |
| `347_conversation_expressions` | 差分への切り替え・ふだんの顔への戻し・追加の表情は成立（ローカル LLM。[§3.132](verification/3.132.md)）。自分で置いた表情の絵は会話で成立、残るのは `343_` が置いた絵を残して描く実機（[§3.166](verification/3.166.md)） |
| `348_party_departure` | 依頼の後に仲間が残るのと「ここで別れる」は成立。残るのは設定の引き継ぎ・解散する設定での置き場所（[§3.138](verification/3.138.md)） |
| `349_labor_overhaul` | 一覧・契約・出来事・勤続・闇労働・募集のウィンドウ・賃金の基準ほかは成立。残るのはクラウドの LLM での一言・臨時の募集の効き目・段が上がったときの本文（[§3.140](verification/3.140.md)） |
| `350_body_augmentation` | 見立て・施術・取り外し・違法の施術・発覚・効果・読み直し・サイクル・主が施術を請け負うと知る文は成立。残るのは代償を重くした後の規則・禁制のアイテムと限界施術・相対する代償と特殊効果・傷が開く（規則の検査まで。[§3.134](verification/3.134.md)） |
| `351_blacksmith_overhaul` | 鍛え方3つ・選び直し・1〜4段目・主の一言と保存・ドラッグ&ドロップ・読み込み直後の装備中は実機で成立。6段目以上の素材・攻めて下がる回・防具・得意の割増・値引き・施設の画面の入口は未（[§3.148](verification/3.148.md)） |
| `352_craft_overhaul` | 19回作り、熟練の★1・到達点・ドラッグ・読み込み直後の装備中・4:3・作り方の「…」・案を出す前の帯・案を選ぶ速さは実機で成立。道具の置き場・回復の品・★2 以上・素材4つは未（[§3.148](verification/3.148.md)） |
| `353_unarmed_combat` | 素手の値・籠手・★1 の値・審判への一言（魔法を拳にしない文）は実機で成立。魔法の素手・★の1行・能力欄の括弧・装備欄の籠手・ローカルの LLM・英語表示は未（[§3.148](verification/3.148.md)） |
| `354_rival_adventurer` | 登場・期限つきの狙い・態度・声かけ・噂・依頼の勝負・止めに来るライバル・3人までの選び替えは実機で成立（[§2.95](verification/2.95.md)）。ローカルの LLM・止めに来ない場面・英語の対決・2人以上のときの狙いも成立。版8の前のセーブに戻したときの記録も成立（[§3.188](verification/3.188.md)）。残るのは、上がった Lv が戦闘の値に効くか（[§3.184](verification/3.184.md)） |
| `355_trade_overhaul` | 売り買い・交換・値切り・探し物・4:3・英語表示は実機（ローカル）で成立（[§3.192](verification/3.192.md)） |
| `356_quest_board` | ギルドと裏の掲示板・依頼を探す・行き先の絵・4:3・英語表示は実機（ローカル）で成立（[§3.192](verification/3.192.md)） |
| `357_world_map` | 地図を作る・デザインの切り替え・自分の絵・位置直し・勢力の色・4:3・英語の世界は実機（ローカル）で成立。残るのは、クラウドのモデルでの選び直し（[§3.193](verification/3.193.md)） |
| `358_personal_requests` | 頼まれる・引き受ける・断る・片付けて報告する・前のセーブに戻す・4:3・英語表示は実機（ローカル）で成立。残るのは、掲示板に出た頼みを受けることと、クラウドの LLM（[§3.194](verification/3.194.md)） |
| `359_side_stories` | 物語を作る・章の依頼・結末・旅の証・4:3は実機（ローカル）で成立。英語表示は、物語を作って1章の依頼が掲示板に出るところまで。残るのは、英語で最後まで遊ぶこととクラウドの LLM（[§3.195](verification/3.195.md)） |

### 提供（400番台）

| mod | 状態 |
| --- | --- |
| `401_battle_character_context` | 成立（版10 まで）。残るのは版13 の仲間の手番の決まり（送り直しで 26/96 → 0。[§3.149](verification/3.149.md)） |
| `402_party_inventory_transfer` | 成立（右クリックの装備・ドラッグ・宣言型の API）。残るのは会話の選択肢へ戻る（[§3.72](verification/3.72.md)） |
| `403_npc_social_memory` | オフラインのみ（33件）。実機は `404_` の回と `323_` の関係の読み返しまで（[§2.78](verification/2.78.md) / [§3.44](verification/3.44.md)）。残るのは窓口への移し替え（[§3.113](verification/3.113.md)）と字数切りの撤去（[§3.128](verification/3.128.md)） |
| `404_party_talk` | 決着（実機6回。ロードの戻り・宣言型の API・話し手ごとの表情も）。残るのはレビューで直した9点（[§3.41](verification/3.41.md)）と字数切りの撤去（[§3.128](verification/3.128.md)） |
| `405_regional_economy` | 成立（19 / 19、検品の移し替えも）。残るのは窓口への移し替え（[§3.113](verification/3.113.md)）と字数切りの撤去（[§3.128](verification/3.128.md)） |
| `406_user_role_fix` | `136_` に取り込み済。Claude の店は成立（[§3.94](verification/3.94.md)） |
| `407_npc_starting_equipment` | 成立（仲間3人・起動し直しても残る・保存の窓口も）。残るのは窓口への移し替え（[§3.113](verification/3.113.md)）と字数切りの撤去（[§3.128](verification/3.128.md)） |
| `408_visual_changes_based_on_equipment` | 一通り成立（[§2.94](verification/2.94.md)） |
| `409_fix_crafted_item_type` | 店の消費の品は成立。残るのはキーを足した品を `134_` 抜きで使うのとクラフトの経路（[§3.104](verification/3.104.md)） |
| `410_weapon_skill_chance` | クラフト・主人公・店の主・仲間・敵の経路と休養での回数の戻りは成立。残るのは敵から「漁る」経路（[§3.120](verification/3.120.md)）と、スキルを貸している間の保存（[§3.133](verification/3.133.md)） |
| `411_equipment_bonuses` | 補正と、武器・防具の効果10種類ずつは成立。残るのは店で付く経路・特効のボス戦・格上・手負い・仲間への不屈・手番が遅くなるところ（[§3.119](verification/3.119.md)）と、`battle_effects` への移し替え（[§3.130](verification/3.130.md)） |
| `412_miniboss_before_boss` | 中ボス1体の依頼で、邂逅が中ボス戦に替わり、その後に最終ボスが出るのは成立。残るのは中ボス2体以上・最終ボスを含む戦闘が先に返る回・英語の表示で替わる回（[§3.165](verification/3.165.md)） |
| `413_quest_outfit_portraits` | 依頼の開始で仲間欄の顔、依頼中の会話の立ち絵と表情、キャラクターシート、戦闘中の仲間欄が戦闘服になり、依頼の完了・放棄で戻る。依頼の外の戦闘と、依頼・戦闘の途中のセーブの読み込みも成立。残るのは闘技場の戦闘・戦闘の途中のセーブで場所の画面に戻る回・`116_` で増やした枠の4人目以降・英語の表示・元の MOD との併用（[§3.167](verification/3.167.md)） |
| `414_quest_dungeon_route` | 進むボタン・飛ばしの直し・早すぎる邂逅と撤退の保留・最後の地点での最終ボス・最終ボスの1体化・依頼の途中の読み直しは成立（版1）。版2（進むボタンの文を AI に書かせる）と、最後の地点から戻さない処理、残りの戦闘が最終ボスだけのときに居場所を審判に伝える行（クラウド・ローカル・英語の表示）も成立。残るのは中ボスの居る依頼での `412_` との組み合わせ・GM コール（[§3.168](verification/3.168.md)） |
| `415_party_status_outfits` | 仲間のカードのメニューと「様子を見る」は、街と依頼中、`116_` の4人目のカード、`348_` の「ここで別れる」、英語表示まで実機（ローカル）で成立（[§3.189](verification/3.189.md)）。ステータスの画面は、2つの入口、仲間の切り替え、経歴の開け閉め、会話の外・会話中・依頼中の受け渡し、英語表示、レベル・経験値・職業・年齢と、ふだん見えない情報の設定まで実機で成立（[§3.191](verification/3.191.md)）。2つを1つの MOD にまとめた後も、両方の入口から実機で成立。衣装は、4形式の絵、会話の立ち絵と表情、会話の途中の着替え、読み直し、`413_` の戦闘服との入れ替わり、英語表示まで実機（ローカル）で成立。主人公の衣装は、キャラクターシートの段、説明の表示、`113_`・`116_`・`122_` との重なり、`121_` を切った状態、英語表示、`413_` の戦闘服との入れ替わりまで実機で成立。`413_` を切った依頼中と、加入・雇用・家族の申し出での衣装、クラウドのモデルでの「様子を見る」と衣装の会話も成立 |

### ローダ

| 項目 | 状態 | 根拠 |
| --- | --- | --- |
| 世代管理（再注入でラッパーが積み重ならない） | 検証済 | - |
| 遅延 import の保留＋再適用 | オフライン16項目、実機（保留 175 → 再適用 145 → 置き換え 36） | [§2.7](verification/2.7.md) / [§3.5](verification/3.5.md) |
| 持ち主のクラス待ちの保留 | 決着（`apply failed:` 0件） | [§2.50](verification/2.50.md) |
| `modfacility` の背景 | 実機2回で成立。書き出しの直前に網 | [§3.61](verification/3.61.md) |
| MOD の人物との会話の続きと、MOD の建物の中の立ち位置をセーブに書かない（`modnpc` / `modfacility` / `_savecopy`） | 成立（読み直し・ローダなし・持ち主の MOD だけを外した読み込み）。残るのは `331_` の宿の無料の宿泊の途中の保存と、2つの包みの入れ子が逆になる並び | [§3.162](verification/3.162.md) / [§3.163](verification/3.163.md) |
| 選択肢の連携 API `choices` | 成立（21 本の乗せ替え・宣言型の API・`check_mods` の決まり・`intercept` の後の保存）。残るのは v2.0.0 での古い API の撤去 | [§3.85](verification/3.85.md) / [§2.90](verification/2.90.md) / [§3.109](verification/3.109.md) / [§3.145](verification/3.145.md) |
| 犯罪まわりの連携 API `wanted` / `guards` / `defeat` / `board` / `confinement` | 成立 | [§3.81](verification/3.81.md)〜[§3.84](verification/3.84.md) |
| ロード・日数・到着の前後を1枚だけラップする連携 API（`loads` / `durations.on_days` / `arrivals.on`）と、会話の相手への差し込みの `modnpc` の notes への移行 | 31 本を乗せ替え、経路は実機で成立。残るのは `338_` / `339_` / `354_` の日数と到着・新規開始 | [§3.113](verification/3.113.md) |
| 当てにならないフラグ（`in_shopping` を `ui.BUSY_FLAGS` から外した） | 7つのフラグを実機で測った。残るのはボス戦と逮捕の経路 | [§3.86](verification/3.86.md) |
| 能力値の補正の連携 API `abilities` | 素点・防御・手番・依頼の出来事・印象・表示・期限切れは成立。残るのは自由入力と闘技場の戦闘の終わり方、逃走・倒れたとき | [§3.119](verification/3.119.md) |
| 値段の共通フック `prices` の値切りの固定 | 成立（値段の MOD 5本・宿屋・鍛冶屋・盗品買取商・読み直し・起動し直し・品を作る入口。11-03） | [§3.121](verification/3.121.md) |
| 再適用の間、連携 API が1つ前の世代の登録を呼び続ける（`alive` / `graced`） | 読み込みの抜けと OFF にした MOD の外れは成立。適用の終わりにフックを立てる部品と直接フックした関数は、再適用の間まだ層が無い（前の世代の層を残す形は見送り） | [§3.144](verification/3.144.md) |

### 計測待機中（発生すれば自動で原因が確定する）

| バグ | 状態 |
| --- | --- |
| `AttributeError: 'FreeInputStart' object has no attribute 'facility_move_to'` | `201_` が待機中。発火ゼロ・ノイズゼロ |
| ~~空 `Literal[]`~~ | 原因確定。[§2.40](verification/2.40.md) |

`create_model` の alias は5モジュール（`pydantic.main` / `llm_manager_world_generate` / `llm_manager_character_create` / `save_world_json` / `llm_manager_battle`）に複製され、全て再束縛済み。

### 設計判断・原因調査のための計測

| mod | 決めたいこと | 状態 |
| --- | --- | --- |
| `204_probe_prompt_bloat` | `105_` を外してもプロンプトと出力がコンテキスト長（16,384）に収まるか | 1回目（10-30。外したローカル LLM で 126件、最大 7,090。[§2.3](verification/2.3.md)）。残るのは長く遊んだ世界と長い会話 |
| `209_probe_free_facility` | シーン記述エンジンを MOD から使えるか | 決着（[§2.29](verification/2.29.md) / [§2.30](verification/2.30.md)・GAME.md §2.21） |
| `210_probe_character_state` | NPC の退場に `is_dead` が使えるか | 決着（[§2.29](verification/2.29.md)・GAME.md §2.22） |
| `211_probe_text_speed` | 本文の表示速度の設定が届いているか | 決着（[§2.34](verification/2.34.md)・GAME.md §2.3） |
| `212_probe_character_sheet` | 人物欄に載せる値の在り処 | 決着（[§2.46](verification/2.46.md)） |
| `213_probe_npc_memory` | `311_` とゲームの記憶の重複 | 主要部は決着（[§2.38](verification/2.38.md)・GAME.md §2.25） |
| `214_probe_new_character` | 新規キャラのレベル60の経路 | 決着（[§2.36](verification/2.36.md)） |
| `215_probe_event_roll` | 確率に付く負の差の正体 | 未決。4件とも `313_` を有効のまま測ったので MOD なしの分布が無い（[§2.49](verification/2.49.md) / [§3.17](verification/3.17.md)） |
| `221_probe_item_level` | 品物のレベルを誰が決めるか | 鎖は繋がった（[§2.67](verification/2.67.md)）。残るのは `tier` と倍率の式を出す通り数 |
| `222_probe_battle_mechanics` | 戦闘の語彙が数になるところ | 主要部は決着（[§2.68](verification/2.68.md)・GAME.md §2.10）。残るのは `AttributeEffect` の実効と、自由入力の `command` の強さ（`referee_player_any_input_new_new` をラップする必要がある。§2.85） |
| `223_probe_party_equipment` | 装備の入口が誰の `equipments` を書き換えるか。所持品と MOD の画面の開閉1回ごとの時間（版7） | 決着（GAME.md §2.13.3）。時間は [§3.70](verification/3.70.md)・[§3.157](verification/3.157.md) |
| `224_probe_npc_carryover` | ロードのどこから `make_npc` を呼べるか | 決着（`load_game_new` から戻った直後） |
| `225_probe_area_quest_difficulty` | 街の依頼の難易度の決め方 | 決着（[§2.84](verification/2.84.md)・GAME.md §2.9.1。探すときの引き方も §3.117） |
| `226_probe_item_consume` | 回復アイテムが何にどれだけ効くか | 決着（GAME.md §2.13.2） |
| `227_probe_shop_stock` | 買った品が棚へ戻るところ | 決着（GAME.md §2.13.1.3）。版4 の承認のボタンを持つクラスは2回目で録る |
| `228_probe_area_move_reject` | エリア移動の拒否が読むもの | 決着（GAME.md §2.18） |
| `230_probe_image_generation` | 画像生成のバックエンドと出口 | 決着（[§3.65](verification/3.65.md) / [§2.86](verification/2.86.md)・GAME.md §2.33） |
| `231_probe_training` | 訓練の年数・代金・暦 | 主な4問は決着（GAME.md §2.17）。残るのは施設や等級で年数が変わるかと、卒業前に出て戻ったとき |
| `232_probe_facility_choices` | 宿屋だけ `出る` が先頭に来る原因 | 決着（GAME.md §2.2） |
| `233_probe_colosseum` | 闘技場の相手のランクと報酬 | ランクは決着（GAME.md §2.11）。残るのは報酬の式（ランクだけでは決まらない） |
| `234_probe_busy_display` | 待機表示の「…」 | 決着（GAME.md §2.4。§3.62 #12・#13 の裏取りにも使った） |
| `235_probe_sound_effects` | 効果音をいつ・どこから鳴らすか | 決着（GAME.md「効果音」） |
| `236_probe_enemy_stats` | HP・攻撃・防御・素点が何から決まるか | 決着（GAME.md §2.10.4）。残るのは `upgrade_level` と上限越えの品の伸び、訓練1回の上がり方 |
| `237_probe_affinity` | 好感度がいつ・どれだけ動くか | 1回目（依頼のクリアで同行者全員 +20、日数の送りでは動かない。GAME.md §2.25.1）。残るのは放棄と会話の終わり |
| `238_probe_prison` | 逮捕・裁判・服役・釈放の流れ | 1回目（GAME.md §2.20）。残るのは同行者がいるとき・獄中死の年齢・`arrest_player` の経路 |
| `239_probe_game_flags` | 「〜の最中」のフラグ 7 つ | 1回目（[§2.89](verification/2.89.md)・GAME.md §2.6）。残るのはボス戦と逮捕の経路（§3.86） |
| `240_probe_stamina` | スタミナを誰がいつ減らすか | 1回目（クリアで `round(今の値 − 上限/2)`。GAME.md §2.19）。残るのは道中の被弾と、道中で使うもの |
| `242_probe_world_reads` | 遊んでいる最中に世界の生データを引く箇所と、その要否 | 決着。落ちるのは世界側に無い施設・人物での売買・人物の詳細の生成・闘技場の試合の3つ（[§3.106](verification/3.106.md)） |
| `241_probe_world_bulk` | 世界の一括生成で何に時間が掛かるか | 1回目（ローカル。632件を89分、画像が仕事の中の73%、仕事は1件ずつ。[§3.173](verification/3.173.md)、GAME.md §2.27「一括生成」）。残るのはクラウドの LLM で流した回 |
| `243_probe_value_curves` | 難易度と品の価値が 76 を超えたときの曲線と、どこで切られるか | 曲線は1回目（10-31）。報酬・訓練・才能点・値段の段階は 76 で止まり、武器と回復の数は横ばい（[§3.112](verification/3.112.md)）。防具の出所と切りの呼び出し元は版3 から録る（[§3.122](verification/3.122.md)） |
| `244_probe_ability_reads` | ゲームが能力値を読む所と、攻撃力・防御・最大 HP を組み直す時 | 1回目（11-01）。素点は `attack_power` / `magic_power`、防御・手番・依頼の出来事・印象は `ability_scores` を読む。セーブに残るのは `original_ability_scores` だけ。残るのは `update_ability_scores` を誰がいつ呼ぶかと、`ability_scores` が元より1低かった仲間5件の経路 |
| `245_probe_shop_negotiation` | 店の値切りで決まった額の書き先と残り方 | 決着（11-02）。ゲームは値切った額を品の `attributes` へ直に書き、読み直しても残る。値段の MOD を入れると共通フックが戻していたのを直した（[§3.121](verification/3.121.md)） |
| `247_probe_labor` | 役場の労働と裏の事務所の闇労働の賃金の出どころ、満了の割増が入る時点、途中でやめたときの扱い、労働の生成関数が呼ばれるか | 役場は1回目（11-21、世界F。GAME.md「役場の労働」）。残るのは闇労働の賃金の出どころ |
| `248_probe_medical` | 医療施設の治療で何がどれだけ戻るか | 3回測った（11-21。[§3.134](verification/3.134.md)、GAME.md §2.19.1）。残るのは料金だけの差し引き |
| `249_probe_reinforcement` | 鍛冶屋の装備の強化で何が伸びるか、上限と値段の決まり方 | 1回目（11-28。[§3.142](verification/3.142.md)、GAME.md §2.13.4）。残るのは magical / epic / legendary の倍率と、強化した品の値段 |
| `250_probe_craft` | クラフトの成果物の値段の倍率と価値の決まり方 | 1回目（11-29。[§3.143](verification/3.143.md)、GAME.md §2.14.2）。残るのは成果物のレア度の決まり方、素材の数の上限、繰り返し作ったときの伸び |
| `251_probe_language` | 英語表示で MOD のフックに届く文の言語。LLM への指示文がフックの段で日本語か英語か、`scripts.languages.language`・`app.language`・世界の `language`・config.json の `ui_setting.language` の関係、ゲームの訳の表の中身（MOD の訳語を揃える用語集）、選択肢の文言と spec の引数の言語 | 未測定（12-07 に足した） |

次の3本のほかは読み取り専用。

- `228_` は、区間の間だけ同行者の属性をコピーに差し替える。手元では無効
- `229_` は、来訪者を置いている間だけ、会話の一覧の区間で名簿をコピーに差し替えて書き戻す（コピーは読みを数える）。手元では無効
- `244_` は、戦闘の開始の試しの間だけ攻撃力や能力値を差し替える。置いた値のままならすぐ戻す

決着した後も有効のまま残している。
ログの量と負荷、読み取り専用の破れは [§3.78](verification/3.78.md) で全本を見直した。
11-03 にもう一度全本を見直し、測り方の取り違え・他の計測の記録を汚す試し打ち・決まりの破れ・書く量を直した（[§3.122](verification/3.122.md)）。

### 未修正（原因の確度は行ごと）

| バグ | 状態 |
| --- | --- |
| 空 `Literal[]` でゲームが落ちる（スキル0件の敵） | 原因確定（[§2.40](verification/2.40.md)）。置き換え先の型をゲームがどう食うかは未調査 |
| `ValueError: None is not allowed for InstanTaleHUD.image_portrait` | `152_` で直した。実機で成立（[§2.42](verification/2.42.md)・[§3.179](verification/3.179.md)） |

### 対象外

crash_log.txt の 114 件のうち、35件が `llama-server` 起動失敗、40件が LLM 系（`KeyError: 'timings'` / `response_format` / 接続リセット）、6件が過去の手動データ作成時の不整合（`KeyError: '52'` 等）。
いずれも動作確認中の操作に起因し、ゲームのバグではない。
除くと実バグは 12 件 / 4 種だった。

---

## 3. 未確認項目と確認手順

優先順は [§3.6](verification/3.6.md)。
どれも「プレイしていれば片付く」ものなので、実機で通ったらログを見ること。

<!-- verification-index: begin -->
- [3.1 戦闘まわりの監視の方法（`106_` / `107_`）](verification/3.1.md)
- [3.2 会話からの依頼受注（`301_`）](verification/3.2.md)
- [3.3 パーティ関係（`302_` / `303_` / `304_`）](verification/3.3.md)
- [3.4 BGM の偏りの是正（`104_`）](verification/3.4.md)
- [3.5 遅延 import の再適用](verification/3.5.md)
- [3.6 その後の予定（優先順）](verification/3.6.md)
- [3.7 名前のサニタイズの監視（`110_`）](verification/3.7.md)
- [3.8 売買画面の救済経路（`108_`）](verification/3.8.md)
- [3.9 アイテム説明の横幅（`109_`）](verification/3.9.md)
- [3.10（欠番）](verification/3.10.md)
- [3.11 アイテム説明欄が閉じた後も残る](verification/3.11.md)
- [3.12 訓練の経験値を仲間にも（`306_`）](verification/3.12.md)
- [3.13 危険な道を行く（`307_`）](verification/3.13.md)
- [3.14 戦闘のダメージ表示（`308_`）](verification/3.14.md)
- [3.15 役場で手配を解く（`309_`）](verification/3.15.md)
- [3.16 店の品揃えの入れ替え（`312_`）](verification/3.16.md)
- [3.17 ミニイベントの判定（`215_`）](verification/3.17.md)
- [3.18 自由入力の能力値補正（`313_`）](verification/3.18.md)
- [3.19 アイテムの値付け（`129_`）](verification/3.19.md)
- [3.20 打ち切った本文の後始末（`118_`）](verification/3.20.md)
- [3.21 会話ログのウィンドウが空（`122_`）](verification/3.21.md)
- [3.22 クラフト画面の枠の重なり（`124_`）](verification/3.22.md)
- [3.23 魅力の一律反映（`125_`）](verification/3.23.md)
- [3.24 タイトル画面の版表示（`126_`）](verification/3.24.md)
- [3.25 ローカルLLMの応答速度（`127_`）](verification/3.25.md)
- [3.26 アイテム画像の偏りと拡充（`128_`）](verification/3.26.md)
- [3.27 エリア移動の日数・料金・文言（`314_`）](verification/3.27.md)
- [3.28 宿の宿泊期間・部屋・宿代（`315_`）](verification/3.28.md)
- [3.29 長い本文の載せ替えと `prefix`（`117_`）](verification/3.29.md)
- [3.30 NPC 名の誤検出（`120_`）](verification/3.30.md)
- [3.31〜3.32（欠番）](verification/3.31.md)
- [3.33 注入がゲームの `__main__` を汚していた](verification/3.33.md)
- [3.34 賞金首狩りの前提（`220_`）](verification/3.34.md)
- [3.35 賞金首狩り（`316_`）](verification/3.35.md)
- [3.36 評判と二つ名（`317_`）](verification/3.36.md)
- [3.37 通貨の呼び名と所持金の表示（`130_`）](verification/3.37.md)
- [3.38 土地が育つ（`318_` / `221_`）](verification/3.38.md)
- [3.39 ギルドの冒険者の補充（`320_`）](verification/3.39.md)
- [3.40 功績による土地の案内文の書き換え（`321_`）](verification/3.40.md)
- [3.41 パーティーメンバー全員と話す（`404_`）](verification/3.41.md)
- [3.42 戦闘BGMの選曲（`322_`）](verification/3.42.md)
- [3.43 立ち絵・敵・背景の高画質化と顔の検出（`131_`）](verification/3.43.md)
- [3.44 別の世界の NPC を連れてくる（`323_`）](verification/3.44.md)
- [3.45 戦闘の戦術（`319_`）](verification/3.45.md)
- [3.46 `safe=True` の呼び直しが 2^N 回走る（`patch.py`）](verification/3.46.md)
- [3.47 NPC の外見・性格・経歴の偏り（`132_`）](verification/3.47.md)
- [3.48 場所BGM（`324_`）](verification/3.48.md)
- [3.49 移動先の適正レベル帯（`133_`）](verification/3.49.md)
- [3.50 新たな道を探す（`325_`）](verification/3.50.md)
- [3.51 アイテム効果の調整（`134_`）](verification/3.51.md)
- [3.52 買った品が棚に戻る（`312_`）](verification/3.52.md)
- [3.53 NPCの街移動（`326_`）](verification/3.53.md)
- [3.54 部屋の格と宿の常連（`327_`）](verification/3.54.md)
- [3.55 世界概要から依頼を生成する（`328_`）](verification/3.55.md)
- [3.56 仲間がエリア移動を拒まない（`329_`）](verification/3.56.md)
- [3.57 ワールド個別設定（`130_` / `314_`）](verification/3.57.md)
- [3.58 各 MOD の `tool.py` の共通化](verification/3.58.md)
- [3.59 MOD だけが持つ NPC と正規 NPC への被せ（`modnpc`）](verification/3.59.md)
- [3.60 日数送りの共通フック（`307_` / `314_` / `315_` / `325_`）](verification/3.60.md)
- [3.61 ロードすると背景が別の場所になる（`modfacility`）](verification/3.61.md)
- [3.62 家を借りる・買う（`330_`）](verification/3.62.md)
- [3.63 街に出資して施設を建てる（`331_`）](verification/3.63.md)
- [3.64 訓練所の代金と修行（`332_`）](verification/3.64.md)
- [3.65 Stable Diffusion の設定の差し替え（`343_`）](verification/3.65.md)
- [3.66 置換ルールの編集画面（`111_`）](verification/3.66.md)
- [3.67 闘技場の試合から逃げると建物から出られない（`modfacility` / `331_`）](verification/3.67.md)
- [3.68 MOD の施設の主人と既存 NPC が立ち絵を共有する（`modnpc` / `330_` / `331_`）](verification/3.68.md)
- [3.69 闘技場の相手の強さと懸賞金（`334_`）](verification/3.69.md)
- [3.70 インベントリの装備欄（`333_`）](verification/3.70.md)
- [3.71 クラウドのモデルの差し替え（`136_`）](verification/3.71.md)
- [3.72 受け渡しのウィンドウを閉じると会話中のフラグが残る（`402_`）](verification/3.72.md)
- [3.73 戦闘の後の残骸の片付け（`107_`）](verification/3.73.md)
- [3.74 ゲームの更新で増えた未確認の経路](verification/3.74.md)
- [3.75 コードレビューの指摘を直した版](verification/3.75.md)
- [3.76 v1.13.0 の後に直した版](verification/3.76.md)
- [3.77 v1.13.1 の後に直した版](verification/3.77.md)
- [3.78 計測（2xx）の見直し](verification/3.78.md)
- [3.79 v1.14.0 で足した画面と告知](verification/3.79.md)
- [3.80 v1.14.0 の後のコードレビュー](verification/3.80.md)
- [3.81 連携 API `wanted` と依頼の生成の送り直し（`139_`）](verification/3.81.md)
- [3.82 衛兵の戦闘と倒れた戦闘の連携 API（`guards` / `defeat`）](verification/3.82.md)
- [3.83 追手・脱獄・裁判まわりの直し（`316_` / `336_` / `301_`）](verification/3.83.md)
- [3.84 犯罪まわりの全面改修（`336_`）](verification/3.84.md)
- [3.85 選択肢の連携 API `choices` と乗せ替え](verification/3.85.md)
- [3.86 ゲームのフラグ 7 つの立ち・下り（`239_` / `107_`）](verification/3.86.md)
- [3.87 v1.14.0 からの変更のコードレビュー](verification/3.87.md)
- [3.88 全体のコードレビュー（2026-10-06）](verification/3.88.md)
- [3.89 会話による好感度の変動（`337_`）](verification/3.89.md)
- [3.90 会話の外で送った文を本文に残す（`141_`）](verification/3.90.md)
- [3.91 脱獄の決行を即席の装備で戦う（`336_`・`equipment`・`choices`）](verification/3.91.md)
- [3.92 作業スレッドが死んだときに待機を終える（`stalls`）](verification/3.92.md)
- [3.93 ランダム作成のキャラを世界観に合わせる（`143_` / `132_`）](verification/3.93.md)
- [3.94 Claude で新しい店が空のまま（`406_` / `312_`）](verification/3.94.md)
- [3.95 プロンプトと画像の世界観の決め打ちを外す（`144_`）](verification/3.95.md)
- [3.96 入力した世界の概要をそのまま使う（`145_`）](verification/3.96.md)
- [3.97 街の出来事（`338_`）](verification/3.97.md)
- [3.98 街の勢力（`339_`）](verification/3.98.md)
- [3.99 v1.15.0 から v1.16.0 までのコードレビュー](verification/3.99.md)
- [3.100 ゲーム本体 main_026 の影響](verification/3.100.md)
- [3.101 ゲームの更新の監視（drift）](verification/3.101.md)
- [3.102 会話中のセーブを読むと依頼のボタンが残る（`301_`）](verification/3.102.md)
- [3.103 v1.16.2 から v1.17.0 までのコードレビュー](verification/3.103.md)
- [3.104 `409_` の取り込みとレビュー](verification/3.104.md)
- [3.105 宿屋の飲食物の売買（`340_` / `312_`）](verification/3.105.md)
- [3.106 遊んでいる最中に世界の生データを引く箇所（`242_`）](verification/3.106.md)
- [3.107 セーブにしか無い施設や人物で落ちる（`146_`・`save_lookup`）](verification/3.107.md)
- [3.108 店主の人柄と関係で値段が変わる（`341_`・`wanted`）](verification/3.108.md)
- [3.109 宣言型の選択肢の API（`choices`）](verification/3.109.md)
- [3.110 仲間ごと逃げる（`147_`）](verification/3.110.md)
- [3.111 攻撃の演出を武器と属性に合わせる（`342_`）](verification/3.111.md)
- [3.112 依頼の難易度の上限を 100 に（`318_`）](verification/3.112.md)
- [3.113 ロード・日数・到着・会話の相手を窓口へ移す（`loads` ほか）](verification/3.113.md)
- [3.114 宿屋と鍛冶屋の売買と店ごとの品揃え（`340_`・`shop_lineup`）](verification/3.114.md)
- [3.115 依頼人の一覧と街の噂（`301_` / `336_`・`quest_clients`）](verification/3.115.md)
- [3.116 到着の会話が売買のウィンドウの上から始まる（`300_`・`when_idle`）](verification/3.116.md)
- [3.117 街ごとの依頼の難易度の範囲（`922_`）](verification/3.117.md)
- [3.118 難易度と品の価値の 76 超え（`923_`・`value_limits`）](verification/3.118.md)
- [3.119 能力値の補正の窓口と装備の効果（`abilities`・`411_`）](verification/3.119.md)
- [3.120 武器にたまにスキルが付く（`410_`）](verification/3.120.md)
- [3.121 値切った額が値段の MOD で効かない（値段の共通フック）](verification/3.121.md)
- [3.122 計測（2xx）の見直し2](verification/3.122.md)
- [3.123 戦闘中に持ち物を開くと落ちる（`148_`）](verification/3.123.md)
- [3.124 依頼から帰還すると日付が進む（`344_`）](verification/3.124.md)
- [3.125 現在地の下に日付を表示する（`345_`）](verification/3.125.md)
- [3.126 v1.20.0 のリリース前の動作確認](verification/3.126.md)
- [3.127 攻撃やスキルで仲間を斬る（`319_`）](verification/3.127.md)
- [3.128 LLM に渡す材料の字数切りを外す（v1.21.0）](verification/3.128.md)
- [3.129 新しい主人公で前の周回の保存データを退避する（v1.21.0）](verification/3.129.md)
- [3.130 主人公の特質を数値に効かせる（`346_`）](verification/3.130.md)
- [3.131 怪我を部位ごとに出し、読み込み後も効かせる（`121_` / `149_`）](verification/3.131.md)
- [3.132 会話の相手の表情を台詞に合わせる（`347_` / `343_` / `404_`・`expressions`）](verification/3.132.md)
- [3.133 依頼の生成・終わり・本文・保存を窓口へ移す（`quest_generation` ほか）](verification/3.133.md)
- [3.134 人体改造と医療施設の治療（`350_` / `248_`）](verification/3.134.md)
- [3.135 OpenAI 互換サーバーでの依頼の生成の暴走（`139_`）](verification/3.135.md)
- [3.136 `309_` と `316_` を `336_` に取り込む](verification/3.136.md)
- [3.137 裏の事務所には衛兵と追手が来ない（`336_`・`arrivals`）](verification/3.137.md)
- [3.138 `302_` / `303_` / `304_` を `348_` にまとめる](verification/3.138.md)
- [3.139 `922_` を `318_` に取り込む](verification/3.139.md)
- [3.140 労働まわりの全面改修（`349_`）](verification/3.140.md)
- [3.141 出資した建物の説明の生成（`331_`）](verification/3.141.md)
- [3.142 鍛冶屋の装備の強化の実測（`249_`）](verification/3.142.md)
- [3.143 クラフトの実測（`250_`）](verification/3.143.md)
- [3.144 再適用の間の読み込みが連携 API の登録を素通りする](verification/3.144.md)
- [3.145 宿泊の内訳の部屋の名前と `intercept` の後の保存（`327_`）](verification/3.145.md)
- [3.146 好感度50以上の同行者を仲間にする（`150_`）](verification/3.146.md)
- [3.147 同行者との交流の場所と選択肢（`327_` / `315_`）](verification/3.147.md)
- [3.148 鍛冶オーバーホール・クラフトオーバーホール・素手戦闘の拡張（`351_` / `352_` / `353_`）](verification/3.148.md)
- [3.149 仲間の手番の描写が主人公の攻撃にすり替わる（`401_`）](verification/3.149.md)
- [3.150 英語表示での MOD の動き](verification/3.150.md)
- [3.151 英語表示で闘技場が止まる件とゲームの訳の抜け（`151_`）](verification/3.151.md)
- [3.152 多言語の共通基盤（窓口 `prompts`・`i18n.context`）](verification/3.152.md)
- [3.153 施設の採番カウンタの遅れと、細かい修正のまとめ（`152_`）](verification/3.153.md)
- [3.154 読み込めない世界が1つあると世界の一覧で落ちる（`152_`）](verification/3.154.md)
- [3.155 ゲームのプロンプトの誤りと街の必須施設の欠け（`153_`）](verification/3.155.md)
- [3.156 フル GC の停止と、GC の対象の固定（検討）](verification/3.156.md)
- [3.157 MOD の画面を開くときの字の描画](verification/3.157.md)
- [3.158 店の棚に入らない品の並べ方と、鍛冶屋の初めての品揃えの数（`152_`・`340_`）](verification/3.158.md)
- [3.159 必須施設以外の主に種が付かない件と、町ごと種が無視される件（`132_`）](verification/3.159.md)
- [3.160 モジュールの一覧の走査が import と重なると、フックが当たらない](verification/3.160.md)
- [3.161 遊んでいる途中に生成したものは、世界のデータとセーブで同じ実体になる](verification/3.161.md)
- [3.162 MOD の人物との会話の続きをセーブに書かない](verification/3.162.md)
- [3.163 MOD の建物の中の立ち位置をセーブに書かない](verification/3.163.md)
- [3.164 戦闘BGMのワールド別の設定（`322_` 版7）](verification/3.164.md)
- [3.165 最終ボスの前に残りの中ボスを出す（`412_`）](verification/3.165.md)
- [3.166 自分で用意した表情の絵を出す（`expressions`・`343_` 版33）](verification/3.166.md)
- [3.167 依頼中と戦闘中は戦闘服の絵に替える（`413_`・`outfits`）](verification/3.167.md)
- [3.168 依頼の地点を順に進め、最終ボスを最後の地点で出す（`414_`）](verification/3.168.md)
- [3.169 依頼を作って消す計測](verification/3.169.md)
- [3.170 会話・記憶・画面の計測](verification/3.170.md)
- [3.171 戦闘・手配・訓練・曲の計測](verification/3.171.md)
- [3.172 セーブと品の計測](verification/3.172.md)
- [3.173 世界の生成とランダム作成の計測](verification/3.173.md)
- [3.174 画像と世界の一覧の計測](verification/3.174.md)
- [3.175 ゲームの更新の監視の計測](verification/3.175.md)
- [3.176 画面の部品を `panels` へまとめた前後の比較](verification/3.176.md)
- [3.177 重複した処理の統合とローダの分割の前後の比較](verification/3.177.md)
- [3.178 裏の顔と、ワールドに合わせた句と住人の種類（`132_` 版8・`120_` 版12）](verification/3.178.md)
- [3.179 既知の不具合7件の修正（`330_` 版50・`152_` 版3・`336_` 版11・`319_` 版27・`312_` 版15・`104_` 版7・ローダ）](verification/3.179.md)
- [3.180 フル GC による停止の短縮（ローダ `gctuning`）と、読み直しても残る前の画面](verification/3.180.md)
- [3.181 裏稼業の冒険者（`336_` 版11・ローダ `imagegen.draw_portrait`）](verification/3.181.md)
- [3.182 既存の MOD の見直しで直したもの](verification/3.182.md)
- [3.183 敵に回る冒険者・仲間の反応・罪の記録](verification/3.183.md)
- [3.184 ライバル冒険者（`354_`）](verification/3.184.md)
- [3.185 v1.24.2 から v1.25.0 までのコードレビューで直したもの](verification/3.185.md)
- [3.186 会話中の停止: 下絵の渡し方（`343_`）と、本文の描画の重さ](verification/3.186.md)
- [3.187 回復アイテムを仲間に使う（`134_` 版10）](verification/3.187.md)
- [3.188 前のセーブを開いただけで、MOD の記録が巻き戻って書かれる（`326_`・`338_`・`339_`・`354_`・`358_`）](verification/3.188.md)
- [3.189 仲間のカードを押すと、話しかけるか様子を見るかを選べる（`415_`）](verification/3.189.md)
- [3.190 一覧の画面の「戻る」に後ろの一覧が透ける（`152_`）](verification/3.190.md)
- [3.191 仲間のステータスの画面と衣装（`415_`）](verification/3.191.md)
- [3.192 売買の商談台（`355_`）と依頼掲示板（`356_`）](verification/3.192.md)
- [3.193 世界の地図（`357_`）](verification/3.193.md)
- [3.194 個人の頼み（`358_`）](verification/3.194.md)
- [3.195 サイドストーリー（`359_`）](verification/3.195.md)
<!-- verification-index: end -->

---

## 4. 運用上の取り決め

### プロキシとの併用

InstantaleLLMProxy は `schema_compact` を ON のまま動かし続ける。
mod が先に圧縮するとマーカーが消えるので、正常に効いていればプロキシ側は何もしない。
裏を返すと:

> `llm_proxy.log` に `[COMPACT]` / `[DEDUP]` / `[EVENTLOG]` が出たら、
> それは mod が取りこぼした経路。

二重に適用しても結果が変わらないので無害で、漏れの検出器として使えるという判断。

多重起動抑止だけは所有者調停が競合する。
main_023 で `LlamaCppSidecar` の所有者調停が入り、ゲーム自身の修正とプロキシを合わせた三者が同じことを見る状態になっている（GAME.md §2.12）。
併用するならプロキシ側を `singleton_enabled=0` にすること。

### CI だけで落ちるもの（`test_npc_profile_memory`）

CI が赤くなったが手元では再現しない（作業ツリーでも綺麗なクローンでも、Python 3.13 / 3.14 でも、25回連続でも落ちない）。

原因は特定できていない。
**当時の CI は落ちた本の出力を捨てていた**ので、どの `check` が落ちたのか残っていなかった。

打った手は2つ。
`ci.yml` を**落ちた本のぶんだけ折り畳みで吐く**形に変えた。
`WAIT_SECONDS`（バックグラウンドスレッドの完了待ちの上限）を 2.0 → 15.0 にした。
手元では1件 1ms 未満で終わる待ちに 2 秒を割り当てていたが、ランナーはディスクもスレッドの立ち上がりも遅い。
時間切れは `ctx.errors` に積まれて「例外が記録された」として落ちるので、症状の見え方とも合う。
同じ形の待ちが他に無いことは `grep "monotonic() +\|deadline"` で確認済み。

> 上限を伸ばすことに実害は無い。
> どちらの待ちも「揃ったら即座に抜ける」作りなので、通る回の所要時間は変わらない。

時間切れのときは待った秒数と件数を残すようにした（`background extraction timed out: 15.0s 待って finished 0/1` の形）。
「本当に不発」なのか「間に合わなかっただけ」なのかが1行で分かる。

### 次回起動時の手順（忘れやすい）

配布フォルダのルートで:

```powershell
.\tools\watch.bat
```

GUI（`InstantaleModLoader.bat`）からゲームを起動すれば、この手順は要らない（起動と注入を GUI がまとめて行う）。

> 注入はプロセスと一緒に消える。
> ゲームを起動するたびに注入し直すこと。
> 一度これで 1 セッション分のデータを失っている。
