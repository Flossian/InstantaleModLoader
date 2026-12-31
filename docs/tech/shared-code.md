# 3.2.3 MOD どうしは import しない。ローダの共通モジュールを使う

MOD から、ほかの MOD を import しない。
MOD が import してよい共有コードは、ローダ（`instantale_modloader.*`）だけ。
MOD は `instantale_mod_<フォルダ名>` というモジュール名で登録されるので、フォルダ名の番号を変えると、その MOD を import しているコードは失敗する。
import する相手の MOD がインストールされていないこともある。

| 共有する対象 | 使うもの |
|---|---|
| ゲームの状態の読み取り、保存、LLM の呼び出しなどの処理 | ローダの共通モジュール（下の「共通モジュールの早見表」） |
| 同じイベント・同じ数値・同じ画面に対する処理 | 連携 API（下の「連携 API の一覧」） |
| ほかの MOD の保存データ | ファイルを読む。ファイルが無ければ何もしない。名前の共有を宣言する（下の「名前の共有を宣言する」） |
| その MOD に固有の判断（表示する内容、プロンプトの変更内容） | 共有しない。その MOD の中に実装する |

同じ処理を2つの MOD にコピーする必要が生じたら、ローダの共通モジュールに移す。
コピーした処理は、片方だけが修正されて動作が食い違う。

## 実行される環境と、共有するモジュールの配置場所

| 実行される環境 | 配置場所 |
|---|---|
| ゲームのプロセス内（フック） | `instantale_modloader.*` |
| ゲームのプロセス外（MOD 同梱の設定画面 `tool.py`、GUI） | `tools\modtool.py`（[§3.12](settings.md#312-mod-同梱の設定画面tool)）。tkinter に依存するコードはこちらに配置する |
| 両方 | `instantale_modloader.*`（例: `saves`） |

ゲームのプロセス内で実行されるコードから `tools\` を import しない。
注入時の `sys.path` に `tools\` は含まれない。

共通モジュールは、モジュールではなく関数を名前で import するほうが安全。

```python
from instantale_modloader.llm import wrap_outgoing
wrap_outgoing(ctx, rewrite, label="my mod")     # rewrite(texts, site) -> 同じ長さのリスト / None（変更しない）
```

`from instantale_modloader import state` と書いた MOD が関数の中で `state = {…}` と代入すると、`state` はその関数全体でローカル変数になり、代入より前の参照が `UnboundLocalError` になる。

## 連携 API の一覧

提供側の MOD と利用側の MOD が、互いを直接参照せずに情報を受け渡す。
どちらかがインストールされていなくても動作する。

イベントの前後に処理を追加する（実装は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）:

| イベント | API | 節 |
|---|---|---|
| ロード・新規ゲームの開始・世界の構築・タイトルへの遷移 | `loads` | [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) |
| ゲームの保存 | `saving` | [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) |
| 日数の経過 | `durations.on_days` | [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) |
| 施設・街への到着 | `arrivals.on` | [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) |
| 依頼の終了・放棄 | `quest_ends` | [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) |
| 戦闘の構築・開始・1行動・終了 | `battles` | [§3.3.33](battle.md#3333-戦闘のイベントのフックbattles) |
| 店での売買の開始・商品の陳列 | `shopping` | [§3.3.34](shops.md#3334-店での売買の開始と商品の陳列shopping) |
| 宿泊の開始・休養・終了 | `stays` | [§3.3.35](shops.md#3335-宿泊の開始休養終了stays) |
| 会話の1ターン・終了 | `talks` | [§3.3.36](talk.md#3336-会話のイベントの前後に処理を追加するtalks) |
| HUD の再描画、人物欄の開閉 | `hud` | [§3.3.37](hud.md#3337-hud-の再描画後の処理hud) |
| 持ち物を2列で表示する画面 | `twin_windows` | [§3.3.39](panels.md#3339-2列の持ち物の画面twin_windows) |
| アイテムの生成・画面への表示 | `items` | [§3.3.40](items.md) |

画面への表示:

| 共有する対象 | API | 節 |
|---|---|---|
| 選択肢のボタン | `choices` | [§3.3.14](choices.md) |
| 画面左下の、MOD の機能を開くアイコン | `hudicons` | [§3.3.15](hud.md#3315-画面左下の一覧hudicons) |
| MOD のウィンドウを構成するウィジェット | `panels` | [§3.3.17](panels.md#3317-ウィンドウのコンポーネントpanels) |
| 家と施設のウィンドウ | `holdings` | [§3.3.19](panels.md#3319-家と施設のウィンドウholdings) |
| 本文の1行の書き換え | `text_filters` | [§3.3.31](llm.md#3331-本文の1行の書き換えtext_filters) |
| 能力値の欄 | `status_text` | [§3.3.38](hud.md#3338-能力値の欄の書き換えstatus_text) |
| 人物欄の枠に追加する項目 | `sheet_text` | [§3.3.43](hud.md#3343-人物欄のボックスの項目sheet_text) |
| 店の状況（店主の対応・入荷・店に売却できないアイテム） | `shop_info` | [§3.3.44](shops.md#3344-店の情報を売買画面へ渡すshop_info) |
| 仲間の画面（ステータス・アイテムの受け渡し）を別の MOD から開く | `companions` | [§3.3.52](panels.md#3352-仲間の画面を別の-mod-から開くcompanions) |

数値と規則:

| 共有する対象 | API | 節 |
|---|---|---|
| 期間の長さ / 経過する日数 | `durations` | [§3.3.2](durations.md#332-ゲームが決めている期間durations) / [§3.3.3](durations.md#333-日数の経過とその前後の処理) |
| 経過日数を年月日の文にする | `dates` | [§3.3.53](durations.md#3353-経過日数を日付の文にするdates) |
| 宿代など、ゲームが決めている金額 / アイテムの値段 | `prices` | [§3.3.4](prices.md#334-宿代prices-の-inn_room) / [§5.9](prices.md#59-アイテムの値段prices) |
| キャラクターごとの装備の攻撃力・防御力、敵の強さ | `combat` | [§3.3.5](combat.md#335-装備の数値と敵の倍率combat) |
| アイテムの価値と難易度が数値に反映される上限 | `value_limits` | [§3.3.26](combat.md#3326-価値と難易度の上限値value_limits) |
| 能力値の補正 | `abilities` | [§3.3.27](combat.md#3327-能力値の補正abilities) |
| 会心・軽減などの戦闘の効果 | `battle_effects` | [§3.3.28](combat.md#3328-戦闘の効果battle_effects) |
| 会話で上げられる好感度の上限 | `talk_affinity` | [§3.3.8](talk.md#338-会話で上がる好感度の上限talk_affinity) |
| 街ごとの依頼の難易度の範囲 | `quest_bands` | [§3.3.25](quests.md#3325-街ごとの難易度の範囲quest_bands) |
| 店の品揃えの傾向 | `shop_lineup` | [§3.3.22](shops.md#3322-店の品揃えの傾向shop_lineup) |

キャラクター・依頼・世界:

| 共有する対象 | API | 節 |
|---|---|---|
| 装備欄へのアイテムの着脱 | `equipment` | [§3.3.6](equipment.md) |
| 施設に到着したときに話しかける NPC / 会話の最初の発言 | `arrivals`・`approach` | [§3.3.7](arrivals.md#337-会話を開始する-mod-の選択arrivalsoffer) / [§3.3.41](arrivals.md#3341-mod-が開始する会話の第一声arrivalsopening) |
| 会話の要約のリクエストに含める判定 | `talk_summary` | [§3.3.16](talk.md#3316-会話の要約リクエストに判定を追加するtalk_summary) |
| 手配の重さと、追手との戦闘 | `wanted` | [§3.3.9](crime.md#339-手配の重さと追手wanted) |
| ゲームの衛兵との戦闘の開始 | `guards` | [§3.3.10](crime.md#3310-衛兵の戦闘を開始するguards) |
| 主人公が倒れた戦闘を、ゲームオーバーにせずに終了する処理 | `defeat` | [§3.3.11](battle.md#3311-敗北してもゲームオーバーにしない戦闘defeat) |
| 主人公が拘束中かどうか | `confinement` | [§3.3.13](crime.md#3313-拘束中かどうかの判定confinement) |
| 証拠の無い行為の噂 | `rumors` | [§3.3.45](crime.md#3345-証拠の無い行いの噂rumors) |
| 主人公が犯した罪の記録 | `crimes` | [§3.3.47](crime.md#3347-主人公が犯した罪の記録crimes) |
| 一定の日数だけ登場しないキャラクター | `absences` | [§3.3.48](people.md#3348-一定の日数だけ登場させないabsences) |
| 仲間の気持ちと、決別の記録 | `bonds` | [§3.3.49](people.md#3349-仲間の気持ちと決別bonds) |
| 世界に居るキャラクターとの対決 | `showdown` | [§3.3.50](people.md#3350-対決の進行showdown) |
| 掲示板に表示しない依頼と、依頼の付加情報 | `board` | [§3.3.12](quests.md#3312-掲示板に表示しない依頼と依頼の付加情報board) |
| 主人公以外が達成する依頼、緊急の依頼 | `quest_claims` | [§3.3.18](quests.md#3318-主人公以外が対象にする達成する依頼quest_claims) |
| 依頼の依頼人 | `quest_clients` | [§3.3.23](quests.md#3323-依頼人quest_clients) |
| 依頼の生成に追加する指示と難易度 | `quest_generation` | [§3.3.30](quests.md#3330-依頼の生成への指示の追加と難易度の差し替えquest_generation) |
| 街で発生している出来事 | `town_events` | [§3.3.32](shops.md#3332-街で起きている出来事town_events) |
| 街の勢力と、主人公への態度 | `factions` | [§3.3.51](shops.md#3351-街の勢力factions) |
| `app.world_dict` に存在しない施設・キャラクターの検索 | `save_lookup` | [§3.3.20](loads.md#3320-セーブにしか無い施設やキャラクターを参照できるようにするsave_lookup) |

LLM と画像:

| 共有する対象 | API | 節 |
|---|---|---|
| LLM へのリクエストの書き換え | `llm.on_request` | [§3.3.42](llm.md#3342-リクエストの書き換えllmon_request) |
| 画像の生成方法 | `imagegen` | [§3.3.24](images.md#3324-画像の生成方法の選択imagegenmethods) |
| 会話の立ち絵の表情差分 | `expressions` | [§3.3.29](images.md#3329-会話の立ち絵の表情expressions) |
| 状況ごとの服装の画像 | `outfits` | [§3.3.46](images.md#3346-状況ごとの服装outfits) |

MOD が所有する NPC と施設は `modnpc`（[§5.7](modnpc.md)）と `modfacility`（[§5.8](modfacility.md)）で作成する。

## 共通モジュールの早見表

自分で実装する前に、この表に該当する関数が無いかを確認する。
引数と戻り値は、各表が示す節に書いてある。

ファイルとログ:

| 目的 | 使うもの | 節 |
|---|---|---|
| 書き込みの途中で終了してもファイルを破損させない読み書き | `ctx.read_json` / `ctx.write_json` | [§3.11.1](files.md#3111-データの読み書き) |
| MOD 専用のログ。行数の上限、直前と同じ行の省略、打ち切りの通知 | `ctx.logger(cap=, dedup=, unrepeated=, cap_notice=, span=)` | [§3.11.2](files.md#3112-ログ) |
| 1回だけの記録・警告 | `ctx.once` / `ctx.warner` | [§3.11.2](files.md#3112-ログ) |
| 集計用の、1行1件の JSON | `ctx.jsonl` | [§3.11.2](files.md#3112-ログ) |
| 世界ごとの保存データ | `state.WorldStore` | [§5.4](state.md) |
| 世界を識別するキーとファイル名 | `state.world_key` / `world_filename` | [§5.4](state.md) |
| ワールド個別の設定を一括設定に上書きして読む | `state.WorldSettings` | [§5.4](state.md) |
| `sys` の属性に保存する、プロセスに1つの辞書 | `state.process_store` | [§5.4](state.md) |
| JSON に変換できるかの判定、キーの順序の固定、周回ごとの保存データの管理 | `state.jsonable` / `ordered` / `SysWorldStore` | [§5.4](state.md) |
| ディスク上のセーブと `world_data.json` を読む | `saves.data_dir` / `list_worlds` / `world_names` / `read_save` / `read_world` / `world_data_path` / `decode` | [§5.16](game-data.md#516-セーブと-world_datajsoninstantale_modloadersaves) |

値の読み書き:

| 目的 | 使うもの | 節 |
|---|---|---|
| 1項目を、辞書のキーか属性かによらず読み書きする | `frames.field` / `set_field` / `attr`（存在しなければ `MISSING`） | [§5.2](frames.md) |
| 文字列として読む、指定の長さに切り詰める | `frames.text_of` / `short` | [§5.2](frames.md) |
| 数値の判定と変換 | `frames.is_number` / `to_number` | [§5.2](frames.md) |
| LLM が書いた短い事実が、保存済みの事実の言い換えかを判定する（新しい漢字・固有名詞・数を含む文は別の事実とみなす。LLM は呼び出さない） | `facts.restates(text, known)` / `facts.same(text, held)` | |
| 位置引数とキーワード引数のどちらでも渡される引数を読む・差し替える | `frames.arg` / `replace_arg` | [§5.2](frames.md) |
| 呼び出し元が MOD かの判定 | `frames.mod_caller` / `passes_to_orig` | [§5.2](frames.md) |
| 書式文字列に値を埋め込む（未定義の名前はそのまま残す） | `frames.safe_format`。通貨の表記も置き換えるなら `ui.fill_template` | [§5.2](frames.md) / [§5.1.3](ui.md#513-用途別の一覧) |
| ラッパーを取り除いて元の関数を取得する | `patch.unwrap(func)` → `(元の関数, 取り除いた層の数, ラッパーが残っているか)` / `patch.original_of(func)` → 元の関数だけ | |
| 時間のかかる処理をバックグラウンドで1件ずつ実行する | `jobs.Worker` | [§5.5](jobs.md#55-バックグラウンドのワーカーinstantale_modloaderjobs) |

ゲームの状態（`ui`。[§5.1.3](ui.md#513-用途別の一覧)）:

| 目的 | 使うもの |
|---|---|
| 実行中の `InstantaleApp` の取得 | `find_app` |
| 所持金の読み書きと、左の欄の再描画 | `gold_of` / `add_gold` / `set_gold` / `money` / `refresh_status` |
| 戦闘中・会話中などを示すフラグ | `busy_flags` / `battle_flags` / `BUSY_FLAGS` |
| キャラクターと名前の取得 | `character_of` / `character_name` / `player_name` |
| 依頼の保存先・状態・進行中の id・id の並べ替え | `quest_stores` / `quest_status` / `current_quest_id` / `id_sort_key` |
| エリアの規模と名前、世界観の文 | `area_size` / `area_name` / `world_overview` |
| 現在の施設、施設の選択肢の画面かの判定、施設の所有者 | `current_facility` / `is_facility_screen` / `facility_owner` |
| エリアのギルド | `guild_of(area)` → `(施設 id, 施設)`。存在しなければ `(None, None)` |
| ゲーム内の日付 | `game_day`（[§5.6](durations.md#56-ゲーム内の日付uigame_day)） |
| 戦闘の終了時に、逃走した仲間を `app.party` へ戻す | `put_back_party` / `return_escaped` / `player_to_front` |
| ゲームの保存を1回呼び出す（連続して呼んだ場合は、最後の1回だけ保存する） | `saver` |

画面のウィジェット（`ui`。[§5.1.3](ui.md#513-用途別の一覧)）:

| 目的 | 使うもの |
|---|---|
| 次のフレームに、メインスレッドで実行する | `scheduler` |
| MOD のボタンを持つ画面を作る | `Screen`（`back_button_index`・`run_phase`） |
| 選択肢の文字列だけを再描画する | `paint_choices(app, texts)` |
| HUD にボタンやアイコンを追加する | `overlay_host` / `make_icon_button` / `paint_icon` |
| HUD のボタンで開閉する画面 | `panels.Toggle`（[§3.3.17](panels.md#3317-ウィンドウのコンポーネントpanels)） |
| ウィンドウの大きさの変化を監視する | `window_watcher` |
| ウィジェットツリーを走査する・種類を判定する | `walk_widgets` / `children_of` / `is_label` / `is_scroller` |
| 寸法を取得する・比較する | `rect_of` / `same_rect` / `numbers` / `close_enough` |
| 文字列をレイアウトした高さと行数 | `text_height` / `text_lines` |
| 同じファイル名で上書きされた画像を読み直す | `reload_image` |
| 左右の選択肢の列の間にウィジェットを置く | `choice_area` |
| 会話の外で、キャラクターの立ち絵を表示する・消す | `Portrait` |

LLM（[§5.3](llm.md#53-llm-の共通モジュールllm)）:

| 目的 | 使うもの |
|---|---|
| 送信する文章を書き換える | `llm.wrap_outgoing` |
| LLM に質問を1件送る | `llm.ask` / `create_structure` / `as_dict` |
| 応答を解析する | `llm.parse_json` / `strip_fence` / `truthy` / `whole` |
| 後から作成される別名をフックする | `llm.watch_aliases` |

キャラクター・アイテム・画像・曲・言語:

| 目的 | 使うもの | 節 |
|---|---|---|
| NPC を作成する・エリアの冒険者の一覧（`adventurer_npcs`）に登録する・居場所を変える | `npcs.make_npc` / `enroll` / `set_location` / `save_stores` | GAME.md [§2.23](../game/npc.md#223-npc-を作る) / [§2.32](../game/world-save.md#232-主人公が死んだ後同じ世界で新しい主人公を作れる) |
| 好感度 | `npcs.affinity_value` / `affinity_of` / `set_affinity` | GAME.md [§2.25](../game/conversation.md#225-会話の記憶current_log--relationship--life_log) |
| 生死・人生の記録・好感度の項目 | `npcs.is_dead` / `life_log` / `life_log_text` / `player_row` | [§5.15](game-data.md#515-キャラクターの情報の取得instantale_modloadernpcs) |
| 体力・付いている状態の名前 | `npcs.hit_points` / `status_names` | [§5.15](game-data.md#515-キャラクターの情報の取得instantale_modloadernpcs) |
| 装備中のアイテム | `equipment.worn` | [§3.3.6](equipment.md) |
| 持ち物の一覧から除外する、装備中のアイテム | `equipment.worn_ids` | [§3.3.6](equipment.md) |
| 曲の保存場所と戦闘曲の判別 | `sounds` | [§5.10](game-data.md#510-bgminstantale_modloadersounds) |
| 画像生成の方式 | `imagegen` | [§5.11](images.md#511-画像生成imagegen) |
| 画面の言語・世界の言語に応じた文の選択 | `i18n` | [§5.17](i18n.md) |

`ui.language` は非推奨で、v2.0.0 で削除する（[§3.9](api-contract.md)）。

設定画面（`tools\modtool.py`。[§3.12](settings.md#312-mod-同梱の設定画面tool)）:

| 目的 | 使うもの |
|---|---|
| 宣言した設定の画面を構築する | `SettingsWindow` / `SettingsFooter` / `RecordsPage` |
| ワールド別の設定画面 | `world_settings_main`（[§3.12.1](settings.md#3121-設定の2段階化一括とワールド個別)） |
| 閉じるときの、未保存の変更の確認 | `close_window` / `confirm_unsaved` |
| JSON を読む | `read_json` |

## この節でだけ説明する関数

### id の採番（`ids`）

ゲームは `area` / `node` / `facility` / `npc` / `item` / `quest` の id を、セーブの `index` にある採番カウンタから連番で割り当てる。
割り当てる id が既に使われていても上書きする（GAME.md [§2.23](../game/npc.md#223-npc-を作る)）。
MOD が `max + 1` などで id を決めると、ゲームが次の生成で同じ番号を割り当て、その id のデータが上書きされる（VERIFICATION_LOG.md [§2.77](../verification/2.77.md)）。
id は必ず `ids.claim` で取得する。

```python
from instantale_modloader.ids import claim
npc_id = claim(app, "npc", write=write)        # 未使用の番号を取得し、採番カウンタを進める
item_key = claim(app, "item", write=write)     # "item_<n>" の書式で返る
```

| 関数 | 動作 |
|---|---|
| `claim(app, kind, used=(), write=None)` | id を1つ取得し、カウンタを進める。連続して呼べば連番になる。`used` には、ほかに避ける id を渡す |
| `next_id(app, kind, used=())` | 次の id を返すだけ。カウンタは進めない |
| `advance(app, kind, key, write=None)` | カウンタを `key + 1` まで進める。小さくはしない |
| `existing(app, kind)` | 使用中の番号の集合 |
| `audit(app, write=None)` | カウンタが使用中の最大の番号以下になっている種類のリスト `[(種類, カウンタ, 使用中の最大), …]`。空なら正常 |

`facility` のカウンタが使用中の番号に追いついていないセーブは、ゲームの不具合で発生する（`152_` が修正する。GAME.md [§2.28](../game/world-save.md#228-生データの辞書は2つありプレイ中に追加されたデータの一部は片方にしか入らない)）。

### LLM が生成した NPC の項目の正規化（`npcs`）

| 関数 | 動作 |
|---|---|
| `clean_text(value, limit=400)` | 連続する空白を1つにまとめ、`limit` 文字で切り詰める。文字列でなければ空文字列 |
| `clean_name(value, limit=NAME_MAX)` | 名前から、ファイル名に使えない文字を取り除く。`NAME_MAX` は 24 |
| `clean_category(value, categories=LOOK_CATEGORIES)` | 見た目の種類を `categories` のどれかに変換する。一致するものが無ければ先頭の候補 |
| `clean_look(value, category, limit=7)` | カンマ区切りの英語の語をリストにする。先頭は `category` |
| `area_notes(area)` | エリアの説明文。無ければ空文字列 |
| `exp_level(difficulty)` | 難易度に対応する経験値レベル（1〜100） |

`LOOK_CATEGORIES` は `"young man"` など8つの英語の語句。

### 周回の保存データの検索（`state`）

| 関数 | 動作 |
|---|---|
| `world_key_of_dict(world_dict, fallback=None)` | `app` を参照できないフックで、`world_dict` から世界のキーを取得する |
| `playthrough_files(folder, world)` | フォルダの中にある、その世界の保存データのファイル名のリスト。ほかの周回の分も含む |
| `retired_playthroughs(state_dir, world)` | 新しい主人公を開始したときに退避した、以前の周回のフォルダのリスト |

### ローダ専用の関数

連携 API を追加・変更するときに使う。
MOD からは呼ばない。

| 関数 | 動作 |
|---|---|
| `instantale_modloader.alive(ctx)` | 登録時の `ctx` がまだ有効かを返す。再適用の間は、1つ前の世代の `ctx` にも `True` を返す（[§3.6.1](lifecycle.md#361-監視とスレッドの書き方)） |
| `instantale_modloader.window_put` / `window_entries` / `window_call` | 登録の差し替え / 有効な登録のリスト / 登録した関数の呼び出し（例外は伝播させず、`errors` に末尾 20 件を残す） |
| `npcs.install_trace_notice` / `player_traces` | 新しい主人公の世界に、以前の主人公と関わった記録が残っていれば、ログに出力する（GAME.md [§2.32](../game/world-save.md#232-主人公が死んだ後同じ世界で新しい主人公を作れる)） |
| `saves.SAVE_KEY` | セーブの難読化に使うキー |

## 名前の共有を宣言する（`"shares"`）

次の名前がほかの MOD と重複すると、例外は発生せず、片方の機能が動作しなくなる。

| 名前 | 重複したときの動作 |
|---|---|
| ボタンのマーク（`mod_` で始まる） | ほかの MOD が、自分のボタンの押下を処理してしまう |
| ウィジェットや `sys` の属性（`_instantale` で始まる） | 2つの MOD が同じ属性を上書きし合う |
| `state\` のフォルダ名（`*_DIRNAME` の定数） | 2つの MOD が同じ保存データを上書きし合う |

ほかの MOD の名前を意図的に使うとき（保存データを読むなど）は、利用側の MOD の `mod.json` で、自分の名前ではないことを宣言する。

```json
"shares": ["npc_profiles"]
```

同じ名前を使う MOD のうち、宣言していない MOD がちょうど1つなら、その MOD を名前の所有者とみなす。
0個か2個以上なら、`check_mods.py` が問題として報告する。
検査の対象は、モジュール直下で定義した文字列の定数だけ。

## 共通モジュールを変更するとき

ローダの共通モジュールは、MOD が使い始めた時点で API の契約の対象になる（[§3.9](api-contract.md)）。
特に `state.world_filename()` の出力を変えると、全 MOD が既存の保存データを見つけられなくなる。

| 変えてよいもの | 変えてはいけないもの |
|---|---|
| 内部の実装、コメント | 同じキーに対するファイル名 |
| 既定値の付いた新しい引数 | 既定の動作（`suffix=".json"` を含む） |

`world_filename()` は、異なるキーに対して異なる名前を返す（末尾がハッシュと同じ形のキーだけは、別のキーと重複しうる）。
ファイル名に使える文字へ変換した結果がキーと異なるときだけ、キーから計算したハッシュを末尾に付ける（`"a/b"` と `"a\b"` を区別するため）。
テストは `test_state.py`。
