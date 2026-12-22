# 2.13.1 店の品揃え（`ShoppingStartManagerRemake`）

## 要点

- 店に並ぶアイテムは、その施設の所有者の持ち物（`npcs[<id>].inventory`）そのもの。店専用の在庫データは無い
- 品揃えは店を初めて開いたときに生成され、その後は入れ替わらない。売れた消耗品だけは、店を開くたびに再生成される（§2.13.1.3）
- アイテムの `value` は、店のあるエリアの依頼の難易度と同じ値になる（§2.13.1.1）
- 所有者の持ち物を空にしてから売買を始めると、ゲームが初回と同じ経路で品揃えを再生成する

## 売買の流れ

```text
ShoppingStartManagerRemake.execute / .shopping_start_method_1
                          .set_item_from_world_data(shop_owner_instance, next_tier)
                          .generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier)
InstantaleApp.toggle_twin_inventory_window(left, right, left_label_text, situation, *args)
InstantaleApp.buy_item / sell_item / set_shop_price_for_owner / set_shop_price_for_player
InstantaleApp.normalize_shop_inventory_prices(shop_obtainer, player_obtainer)
```

- `execute` はワーカースレッドで、画面を開く `toggle_twin_inventory_window` はメインスレッドで実行される。`toggle_twin_inventory_window` は、`execute` が戻る前に実行されることがある
- 所有者の持ち物を変更する処理は、`toggle_twin_inventory_window` の直前（同じメインスレッド）で実行する。`execute` が戻る直前に変更すると、`normalize_shop_inventory_prices` が辞書をループで処理している最中と重なり、`RuntimeError` でゲームのプロセスが異常終了することがある（VERIFICATION.md [§3.52](../verification/3.52.md)）
- 「売買する」を押してから画面が開くまでに、店主の台詞の生成を待つことがある。スクリプトで操作するときは、経過時間ではなく画面が開いたことを確認してから次の操作をする
- 主人公が売ったアイテムは所有者の持ち物に追加される。24マスが埋まると、それ以上は売れない

### 売買の確定

アイテムをドロップすると、次のフレームで確認のウィンドウ（`ConfirmationWindow`。「品名:額G」と、「買う」か「売る」・「キャンセル」）が表示される。
所持金が動くのは、「買う」か「売る」のボタンを押したとき。

```text
買う  InventoryItem.buy_item(instance)   → Item.buy（所持金と obtainer が変わる） → change_inventory
売る  InventoryItem.sell_item(instance)  → Item.sell（所持金だけが変わる）       → change_inventory（ここで obtainer が変わる）
```

| 関数 | 動作 |
| --- | --- |
| `InventoryItem.cancel_buy_item(instance)` / `cancel_trade_confirmation()` / `cancel_active_trade_confirmation()` | 確認を取り消す |
| `InventoryItem._has_pending_trade()` / `_remove_trade_window()` / `_clear_trade_state()` | 確認中の状態の判定と解除 |
| `ConfirmationWindow(title_text, button_1_text, button_2_text)` | 売買の確認のウィンドウ。MOD が生成して追加しても、ボタンが配置されず画面に表示されない。ゲームが表示したウィンドウの文言は差し替えられる |
| `ConfirmationModalView(title_text, button_1_text, button_2_text)` | MOD からも開ける確認の画面。ボタンが大きく、背後が暗くなる |
| `InstanTaleHUD.popup_confirmation_modalview(*args)` / `toggle_confirm_window_visibility(instance, value, target_window)` | HUD 側の開閉の処理 |

### ウィンドウを閉じる

ウィンドウの外側を押すと、`InstanTaleHUD._on_backdrop_touch(instance, touch)` が次の2つを順に呼ぶ。

1. `turnoff_window_visibility(instance, ウィンドウの表示の辞書)`。売買では `hud.visible_twin_inventory_data` を渡す
2. `hud.on_backdrop_callback()`（実体は `app.on_close_window`）。閉じた後の後処理

- 後処理を呼ばないと、ウィンドウが非表示になっても `is_popup_window_opened` が `True` のまま残る
- 後処理は、ウィンドウを開いたときの選択肢（`app.buttons_backup_for_shopping`）を復元する。ウィンドウを開いたまま戦闘を始めて後から閉じると、戦闘のボタンが店の選択肢に置き換わる
- 閉じたことを検出するには `InstanTaleHUD.turnoff_window_visibility` をラップする。`on_backdrop_callback` は HUD の生成時の関数を保持しているので、`InstantaleApp.on_close_window` のラッパーを通らないことがある

戦闘のボタンを再構築するときの `spec`:

| ボタン | spec |
| --- | --- |
| 攻撃 | `PhaseSpec('BattlePhaseManager', ('攻撃',))` |
| スキル・防御 | `SkillChoicePhaseManager()` |
| 発言する | `UtteranceChoiceInBattleManager()` |
| 逃げる | `BattlePhaseManager('逃げる')` |

### 店でない施設で売買を開く

`toggle_twin_inventory_window(相手, 主人公, 見出し, 'shop')` を直接呼ぶと、どの施設でも売買の画面を開ける。
ドラッグ・確認・支払いはゲームの処理のまま動作し、売ったアイテムは相手の持ち物に追加される。
実装例は `336_` の盗品買取商。

- 開く前に `normalize_shop_inventory_prices(相手, 主人公)` で値段を設定する
- 見出しには短い語を渡す。長いと末尾しか表示されない
- 閉じても選択肢は復元されない。ゲームの `set_buttons_to_normal` で、現在いる施設の選択肢を再構築する
- 開いている間でも、アイテムを売ると選択肢が再描画される。右の欄（[§2.2](ui.md#22-選択肢ボタン)）が開いていると、ウィンドウの手前に再び表示される
- 選択肢を減らすときは `refresh_choice_buttons` を呼ぶ。`app.buttons` を減らしただけでは、描画に使う一覧（`to_display_buttons`）は変わらない
- 入力欄は値切りにならない（§2.13.1.4）

## 2.13.1.1 品揃えの段階はエリアの依頼の難易度で決まる

店に並ぶアイテムの `value` は、店のあるエリアの依頼の難易度のどれかと同じ値になる。
実セーブの店23軒・190アイテムのうち 186アイテムが一致した（VERIFICATION_LOG.md [§2.65](../verification/2.65.md)）。
残りの4アイテムは、プレイヤーが売ったものとみられる。

| エリアの依頼の難易度 | 施設（tier） | アイテムの `value` |
| --- | --- | --- |
| 27 / 30 / 31 | general_store（standard） | 5,5,27,27,30,30,31,31,31 |
| 〃 | medical_facility（basic） | 27,27,27,27,27,30,30,31 |
| 〃 | specialty_shop（basic） | 27,27,27,27,30,30,30,30,31 |
| 48 / 54 / 55 | specialty_shop（advanced） | 48,48,48,54,54,54,54,54,55,55 |
| 5 / 10 / 12 | general_store（basic） | 5,5,5,10,10,10,10,12 |
| 17 / 18 / 21 | medical_facility（advanced） | 17,17,17,17,18,18,21 |
| 42 / 44 / 45 | general_store（advanced） | 42,44,44,44,44,44,45,45 |

- 完了した依頼の難易度も含まれる。`get_quest_difficulties(area, world, include_completed=True)` の既定値による
- 施設の `tier`（`basic` / `standard` / `advanced`）は、アイテムの価値の段階を制限しない。`basic` の店にも、エリアの依頼の最高の難易度のアイテムが並ぶ。所有者のいない施設の `tier` は None
- エリアの物価と品揃えを変える手段は、依頼の難易度の変更だけ。`app.world.quests` の難易度を書き換えると、次に生成される品揃えから反映される（[§2.9.1](quest.md#291-データの置き場所)。`318_` がこの方法を使う）

## 2.13.1.2 品揃えの生成経路

所有者の持ち物が空の店を開いたときに、次の関数が実行される。

| 店 | 生成する関数 |
| --- | --- |
| 品揃えの表（`Facility.config['goods']`）を持つ店 | `set_item_from_world_data`。`generate_item_in_shopping` と `generate_item_from_dict` は呼ばれない（VERIFICATION.md [§3.114](../verification/3.114.md)） |
| ほかの店 | `generate_item_in_shopping`。戻り値は None で、生成したアイテムは所有者の持ち物に追加される |

```text
generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier=2)
  get_area_quest_difficulty_for_tier(area, world, 2) -> 33
  get_weapon_spec(33) -> 145
  get_equipment_price(33) -> 1021
  get_item_skill_usefulness(33, 'common') -> 10
```

`next_tier` / `item_stock_tier` は整数で、施設の `tier` とは別の値（1 と 2 を観測している）。
この整数の決まり方は未確認。
上の例の 33 は、`get_quest_difficulties` の戻り値 `[35,34,33,…]` の3番目の値と一致した。

## 2.13.1.3 店を開くたびに、売れたアイテムが再生成される

施設は品揃えの表を `Facility.config['goods']` に持つ（`stock_tier` と `stock_update_date` も同じ `config` にある）。
店を開くと、ゲームは、表にあって所有者の持ち物に無いアイテムを再生成し、所有者の持ち物に追加する（VERIFICATION.md [§3.52](../verification/3.52.md)）。

| `item_type` / `item_detail` | 再生成 |
| --- | --- |
| `weapon` / `small_weapon` | されない |
| `wearable` / `body_armor`・`accessory` | されない |
| `healing_item` / `food`・`drink`・`potion`・`medicine` | される |
| `utility` / `tool` | される |
| `material`、`utility` / `document` | 未確認 |

- アイテムを買っても表の項目は減らず、`stock_update_date` も変わらない。消耗品の在庫は尽きない
- 再生成は `shopping_start_method_1` の中で実行される。アイテムを生成する関数（`generate_item_in_shopping` / `generate_item_from_*`）も `set_item_from_world_data` も呼ばれないので、これらをラップした MOD の変更は適用されない
- 再生成されたアイテムのキーは、`item_` の付かない数字だけの文字列。番号は `index['item']` で採番され、再生成のたびに進む
- `312_` の「買った品を作り直させない」（既定はオン）は、再生成されたアイテムを、画面の構築が完了する前に持ち物から削除する

## 2.13.1.4 値切りはアイテムの値段を直接書き換える

売買のウィンドウを開いている間に入力欄へ入力した文は、値切りとして処理される。

```text
ShoppingNegotiateManager.execute(choice_text) → shopping_negotiate_method → LLM の shopping_negotiator
```

LLM に渡される値段は、その時点の `attributes` の値（店のアイテムは「価格」、手持ちのアイテムは「参考買取価格」）。
値段を変更する MOD が書いた値も、そのまま渡される。
応答の `player_attempt` は `bargaining` / `inspect_item` / `availability_inquiry` / null。
`bargaining` のときは `trade_direction`（`player_buys` / `player_sells`）・`target_item`・`decision`・`new_offer` が加わる。

### 値段の書き込み

ゲームは `new_offer` をアイテムの `attributes` に直接書き込む（VERIFICATION.md [§3.121](../verification/3.121.md)）。
店主の逆提示（`decision` が `counter`）でも書き込む。

| アイテム | 書き込むキー | 値が残る期間 |
| --- | --- | --- |
| 店のアイテム（買う） | `買価` | 期限なし。ウィンドウを閉じても、セーブを読み直しても残る |
| 手持ちのアイテム（売る） | `売価` | 次に売買のウィンドウを開くまで（`set_shop_price_for_player` が設定し直す） |

- 書き込みは `execute` の中で行われる。値段を設定する関数（`set_shop_price_for_*` / `normalize_shop_inventory_prices`）は呼ばれず、同じ処理の中でセーブも実行される
- 確認のウィンドウに表示される値段と、実際に増減する所持金は、どちらも書き込まれた値段になる
- アイテムの所持者が変わると、`buy_item` / `sell_item` の中で、新しい所持者に対応するキー（`買価` か `売価`）で値段が設定し直される。このときも値段を設定する関数は呼ばれない
- 未検品のアイテムを売ろうとすると、先に `inspect_item` で検品され、`app.inspected_item_ids` に追加される。値段は次のリクエストの応答で返る

### 入力欄が値切りになる条件

入力欄の送信先 `app.function_correspond_to_input`（`PhaseSpec`）が `ShoppingNegotiateManager` のとき、入力は値切りになる。

- 「売買する」は、ウィンドウを開くときに送信先を差し替え、元の値を `app.input_backup_for_shopping` に保存する。ウィンドウを閉じても復元せず、次の画面に移ったときに `FreeInputStart` に戻る
- `toggle_twin_inventory_window` を直接呼んだときは差し替わらず、入力は自由行動として処理される。値切りを有効にするには、MOD が送信先を差し替え、ウィンドウを閉じたときに復元する
- 値切りの相手は、現在いる施設の所有者（`Facility.owner`。文字列の id）から取得される。数値の id を設定した施設では `KeyError` になり、ワーカースレッドが終了する
- `in_shopping` は条件に使われない（[§2.6](ui.md#26-割り込みのタイミング)）

## 2.13.1.5 アイテムを生成する関数の戻り値はアイテムそのものではない

| 関数 | 戻り値 | アイテムの追加先 |
| --- | --- | --- |
| `generate_item_from_item_data(item_name, description, item_type, item_sub_type, value, item_appearance, rarity, obtainer)` | `(Item, キー)` | `obtainer` の持ち物 |
| `generate_item_from_dict(item_dict, item_id, obtainer)` | None | `obtainer` の持ち物（キーは渡した `item_id`） |
| `generate_item_from_ready_made_data(obtainer, item_data, *args)` | 未確認 | 未確認 |

- 戻り値を `Item` として扱うラッパーは、アイテムを取得できない。ローダの `items.made_item(entry, result, args, kwargs)` で取得する（TECH.md [§5.7](../tech/modnpc.md)）
- `generate_item_from_item_data` が生成したアイテムには `買価` / `売価` が無い。値段は、値段を設定する関数が後で設定する
- `generate_item_from_dict` が生成したアイテムの値段は、渡した辞書の値のまま

## 店の所有者の `job`

所有者の `job` は、施設の `facility_type` と同じ文字列になっている（実セーブの施設67件のうち66件。VERIFICATION.md [§3.172](../verification/3.172.md)）。
NPC を店の所有者にする MOD は、`job` も施設の種類に合わせる。
値は `inn` / `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` / `administrative_office` / `underworld_office` / `guild`。

後から追加した店で売買の画面が開かないときは、`world_data.json` に施設と所有者が登録されているかを確認する（[§2.28](world-save.md#228-生データの辞書は2つありプレイ中に追加されたデータの一部は片方にしか入らない)）。
`job` を修正しただけでは開かなかった。

## 2.13.1.6 アイテムの生成時に、棚の空きマスは検査されない

棚は 4×6 の24マス。
アイテムの大きさの合計が24マスを超えても、ゲームはアイテムを生成する（VERIFICATION.md [§3.172](../verification/3.172.md)）。

- アイテムは位置（`grid_pos`）を持たずに生成され、売買の画面を開いたときに空きマスへ配置される
- 先に配置されるのは、位置を持つアイテム。残りは持ち物の順に、上の段から、段の中は左から調べて、最初に収まるマスへ配置される
- 収まらないアイテムは、持ち物に残ったまま画面に表示されない。売買もできない
- 棚に収まらなくなるのは、大きいアイテムの多い初回の品揃えと、売れたアイテムの再生成（§2.13.1.3）など。主人公がアイテムを売るときは、棚が満杯ならゲームが売却を中止する
- `152_` は、画面を開く直前に新しいアイテムの配置を探し、それでも収まらないアイテムを持ち物から削除する（VERIFICATION.md [§3.158](../verification/3.158.md)）
