# 持ち物とアイテム

店の品揃えは [§2.13.1](shops.md)。

## 2.13 インベントリのグリッド

所持品と売買の画面は、どちらも `scripts.hud.new_hud:InventoryGrid` を使う。

```text
InventoryGrid   cols=4  rows=6  len(slots)=24  size=[259, 389]  spacing=[1, 1]
                situation=None（所持品） / 'shop'（売買）
アイテム        width_slots / height_slots / size=[64,64]（1マス）/ [129,129]（2x2）
                current_slots=[17, 21, 18, 22]   ← 占有しているマスの添字の配列
```

`InventoryGrid(cols, rows, item_dict, obtainer, place_item_callback=None, situation=None)` で生成する。
マス（`InventorySlot`）だけを子に持つ `GridLayout` で、アイテムのウィジェット（`InventoryItem`）はグリッドの親（ウィンドウの `FloatLayout`）に追加する。

- アイテムのウィジェットをグリッドの子にすると `GridLayoutException` になる
- `item_dict` を渡しただけでは、アイテムのウィジェットは配置されない。配置するのは HUD の `toggle_…`
- アイテムのウィジェットに `grid_x` / `grid_y` / `slot_size` は無い。位置は `current_slots` の添字とピクセル座標で保持される
- 1マスは 64px、隙間は 1px。アイテムの位置は「グリッドの x ＋ 列 × 65」の固定値で計算され、マスやグリッドの大きさを変えても追随しない
- `InventoryItem.get_all_inventories()` は、HUD の `FloatLayout` の中にある `InventoryGrid` を、MOD が追加したものも含めてすべて返す

### アイテムを配置する関数

| 関数 | 動作 |
| --- | --- |
| `is_valid_placement(grid_x, grid_y, w, h)` | 配置できるかを返す。`grid_y` は下から数える |
| `find_placement_position(w, h)` | 空いている位置を探す |
| `place_new_item(item)` | 空いている位置に配置する |
| `place_existing_item(widget)` | `widget.item_instance.grid_pos`（`[x, 下から y]`）に配置する。配置できるかは検査しない。ウィジェットの座標は参照しない |
| `occupy_slots` | マスを占有済みにする。範囲外の位置では `IndexError` になる |
| `item.clear_current_slots()` | 占有しているマスを解放する |

- `current_slots` の添字は `grid_y * cols + grid_x`
- グリッドの寸法は画面ごとに違うので、保存しておいた位置に収まるとは限らない。はみ出す場合は `find_placement_position` → `place_new_item` で配置する
- グリッドを生成したフレームでは、マスの座標がまだ決まっていない。アイテムの配置は次のフレーム以降に行う

### ドロップの処理順

`InventoryItem.on_touch_up` は次の順に処理する。

1. ドロップ先の `is_valid_placement` を呼ぶ。配置できなければ `try_place_item` を呼ばず、アイテムを元の位置へ戻す
2. `target.try_place_item(self, pos)` を呼ぶ
3. 手順 2 の結果に関わらず `self.change_inventory(target)` を呼ぶ。移動元の `item_dict` からキーを削除し、移動先へ追加する（移動元にキーが無ければ `KeyError`）

この処理の途中で `ItemUnequipManager.unequip_item` と `ItemEquipManager.equip_item` が呼ばれる。
手順 2 で拒否されたドロップの後、`equipments` に `healing_item` のような不要なキーが残ることがある。

### 例外が発生しやすい処理

- `toggle_twin_inventory_visibility` は Kivy の `Clock` のコールバックの中で実行される。この中で例外が発生すると、ゲームのプロセスが異常終了する
- ゲームは、持ち物の辞書をループで処理している最中に `save_game` を呼ぶことがある（戦利品のウィンドウを構築する途中）。保存のフックの中で持ち物の辞書に要素を追加・削除すると `RuntimeError` になる

### レア度の色

アイテムの絵の背景色は `InventoryItem.define_image_color(self, rarity)`、説明欄の名前の色は `ItemDetailBox.define_text_color(self, rarity)` が返す。
どちらも `self` を使わないので、`self` に `None` を渡して呼べる。
未定義のレア度を渡すと `KeyError` になる。

| レア度 | 絵の背景色 | 名前の色 |
| --- | --- | --- |
| common | (0.25, 0.25, 0.25) | (1, 1, 1, 1) |
| rare | (0.08, 0.24, 0.08) | (0.2, 0.6, 0.2, 1) |
| magical | (0.08, 0.16, 0.32) | (0.3, 0.4, 1, 1) |
| epic | (0.2, 0.08, 0.28) | (0.6, 0.3, 0.9, 1) |
| legendary | (0.32, 0.2, 0.08) | (0.8, 0.5, 0.2, 1) |
| mythic | (0.24, 0.04, 0.04) | (0.6, 0.1, 0.1, 1) |

アイテム欄は背景全体を着色せず、この色の帯（10px × 6本、下ほど不透明）を下端から重ねて描画し、同じ色の 2px の枠で囲む。
装備中のアイテムには、`canvas.after` に金色（0.7, 0.5, 0, 不透明度 0.6）の枠を重ねて描画する。
MOD からはローダの関数を使う。

| ローダの関数 | 動作 |
| --- | --- |
| `ui.rarity_fill(rarity)` / `ui.rarity_text_color(rarity)` | 上の2つの関数を呼んで色を返す。呼べなければ上の表の値を返す |
| `ui.paint_rarity(widget, rarity, mark=色)` | アイテム欄と同じ帯と枠を描画する。帯の高さはウィジェットの幅に比例して縮む。`mark` は重ねる枠の色 |

### 2.13.2 アイテムの値付け

- アイテムの強さと値段は、どちらも `value`（価値の段階）から決まる。レア度は値段に影響しない
- `value` は、アイテムが出た依頼の難易度と同じ値になる
- 値段（ゴールド）と能力値は `attributes` に保存され、画面も `attributes` の値を表示する

```text
scripts.items:Item.__init__(self, name, item_type, attributes, description,
                            value, size, image_src, rarity, skill, obtainer,
                            id, grid_pos=None, upgrade_level=0)
```

| 項目 | 値 |
| --- | --- |
| `item_type` | `weapon` / `wearable` / `healing_item` / `consumable` / `utility` / `material` の6種 |
| `attributes['item_detail']` | 細かい分類。`small_weapon`・`body_armor`・`magical_material` など32種 |
| `rarity` | `common` / `rare` / `magical` / `epic` / `legendary` / `mythic` の6段階 |
| `value` | 価値の段階。LLM に渡すスキーマには「最低が1で最高が70」とあるが、70 を超えるアイテムも生成される |

LLM の応答の `sub_type` とアイテムの `item_detail` は、綴りが違うことがある（`weapon` の `small` → `small_weapon`、`herb` → `plant`）。
辞書のキーには、アイテムに保存されている `item_detail` の値を使う。

| `item_type` | `item_detail` |
| --- | --- |
| `weapon` | `small_weapon` / `medium_weapon` / `long_weapon` / `large_weapon` / `throwable` |
| `wearable` | `shield` / `clothing` / `body_armor` / `accessory` / `legwear` / `leg_armor` / `gauntlets` / `headgear` |
| `healing_item` | `food` / `drink` / `plant` / `medicine` / `potion` |
| `consumable` | `healing_item` の5つと `scroll` |

#### 飲食物と薬

飲食物と薬の多くは `healing_item` だが、`consumable` になるアイテムもある（店の品揃え・キャラクターの持ち物・クラフトのどの経路でも生成される）。
どちらになるかは LLM が選ぶ。

- 右クリックの「消費」が表示されるのは `healing_item` だけ。`consumable` のアイテムには使用する手段が無い
- `consumable` のアイテムの `attributes` には `回復` と `疲労負荷` が無い
- `409_` が `consumable` を `healing_item` に変更する（VERIFICATION.md [§3.104](../verification/3.104.md)）
- 食べ物と薬は `item_detail`（`food` / `drink`）で区別する

#### `attributes` の内容

キーの並びは `item_detail` → 能力値 → 値段。

| 種別 | 能力値 |
| --- | --- |
| `weapon` | `攻撃力` |
| `wearable` | `防御力` |
| `healing_item` | `回復` と `疲労負荷` |
| その他 | 無し |

値段のキーは `買価` か `売価` のどちらか一方だけ。
店のアイテムには `買価`、売買の画面に表示された手持ちのアイテムには `売価` が付く。

#### 値段の関数

| 関数 | 戻り値 |
| --- | --- |
| `get_equipment_price(難易度)` | 装備の値段（ゴールド） |
| `get_heal_item_price(難易度)` / `get_other_item_price(難易度)` | 回復アイテム / その他のアイテムの値段 |
| `get_equipment_level_from_price` / `get_heal_item_level_from_price` / `get_other_item_level_from_price` | 値段から逆算した価値の段階 |
| `get_item_base_price(item)` / `get_randomized_item_price(item)` | アイテム1つの値段 |

- 難易度の有効範囲は 0〜76 で、それを超える値では 76 と同じ値段を返す（VERIFICATION.md [§3.118](../verification/3.118.md)）
- 値段を変える目的で `get_item_base_price` をラップしない。逆算の関数に渡る値が有効範囲を外れる（VERIFICATION.md [§3.19](../verification/3.19.md)）

実セーブの値:

| アイテム | `value` | 能力値 | 買価 | 売価 |
| --- | --- | --- | --- | --- |
| 短剣 common | 3 | 攻撃力 23 | 72 | - |
| 短剣 common | 20 | 攻撃力 96 | 463 | - |
| 短剣 magical | 48 | 攻撃力 245 | 1,831 | - |
| 魔法素材 magical | 24 | - | 128 | - |
| 魔法素材 mythic | 24 | - | - | 19 |
| 財宝 mythic | 66 | - | - | 102 |

- 能力値を持たないアイテムの売価は `value` に近い値で、買価の約6分の1
- 装備の買価は、能力値より速く上がる。攻撃力 1 あたりの買価は、攻撃力 23 で 3.1G、245 で 7.5G

#### 武器の攻撃力は難易度で決まる（`get_weapon_spec`）

武器の `攻撃力` と防具の `防御力` は、どちらも `get_weapon_spec(難易度)` が返す。
難易度ごとの中央値（VERIFICATION.md [§3.172](../verification/3.172.md)）:

| 難易度 | 4 | 7.5 | 16.5 | 27.5 | 34 | 45 | 55 | 63 | 76 | 81.5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `攻撃力` | 26 | 38.5 | 76.5 | 117 | 151 | 203 | 237 | 271 | 327.5 | 314.5 |

- 乱数を含むので、同じ難易度でも戻り値は1割ほどばらつく（難易度 76 で 292〜353）
- 76 まではほぼ直線で増える（難易度 1 あたり約 4.3）。76 を超えると増えない

#### 回復アイテムの数値

`回復` の値は `get_heal_spec(value)` が返す。

| `value` | 3 | 6 | 18 | 26 | 48 | 49 | 50 | 52 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `回復` | 9 | 13 | 59 | 115 | 204 | 211 | 237 | 237 |

`疲労負荷` の値は `get_heal_physical_integrity_barden(value)` が返す。
`value` 3〜52 で観測した戻り値は 9〜11 だけ。
スタミナの上限はレベル1で 10（[§2.19](growth.md#219-体力スタミナ)）なので、低いレベルでは回復アイテムを1つ使うとスタミナが残らない。

#### 使用したときの処理

右クリックの「消費」は、`ItemPopupMenu.on_consume_item` → `Item.consume` → `ItemConsumeManager.consume_item(item_instance, usable)`（別スレッド）の順に呼ばれる。

| `usable` | 動作 |
| --- | --- |
| `True`（`physical_integrity` が `疲労負荷` 以上） | `physical_integrity` から `疲労負荷` を引く → HP に `回復` を足す → アイテムを1つ減らす → 「…を消費した。HPを N だけ回復した。」と表示する |
| `False` | 「駄目だ...体がもたない。」と表示するだけで、アイテムは減らない |

- `回復` の値は、使用時に `attributes` から読まれる
- アイテムを持ち物から削除した後、`consume_item` から戻る前に `save_game` が実行される。`consume_item` から戻った後にキャラクターの値を変更すると、アイテムだけが減ったセーブが残る
- 文が表示されてからアイテムが削除されるまで、1秒ほどかかる
- 回復アイテムの使用では、`on_use_item` / `ItemUseManager` は呼ばれない
- 右クリックのメニュー（`ItemPopupMenu`）は HUD の子で、所持品のウィンドウの子ではない
- ゲームは `Window` の `on_touch_down` に `on_global_touch` を登録している。メニューの矩形の外が押されると、押下がボタンに届く前にメニューを削除する。メニューにボタンを足すときは、矩形も広げる

#### アイテムの画像

ゲームは、`get_similar_embedding_id(外見文, item_sub_type)` が返したキーから `Assets/images/item_candidates_dark/<種類>/<キー>.png` のパスを生成し、この相対パスを `image_src` に保存する。

- 画像の選択に使うのは、LLM が書く外見文（`item_appearance`）だけ
- 埋め込みモデルは英語用で、日本語の外見文には無関係な画像が選ばれる
- 店・依頼・作成のプロンプトは、外見文を英語で書くよう指示している。イベントの判定（`field_event_evaluator` / `quest_referee_event_resolve`）の `get_item` にはこの指示が無く、外見文が日本語で返る
- 画像の寸法は、アイテムのマス数に対応する。武器は小型 32x32・中型 32x64・大型 32x96・長物 32x128、`body_armor` と `shield` は 64x64、ほかの大半は 32x32
- 画像はほぼすべて中世ファンタジーの絵で、銃・和風・現代・SF のアイテムの画像は無い。`128_` が追加する（VERIFICATION.md [§3.26](../verification/3.26.md)）

### 2.13.3 装備と装備欄

- ゲームが参照する装備は、`equipments` の `weapon` と `wearable` の2つのキーだけ
- 仲間の `equipments` はセーブに保存されない
- 部位ごとの装備欄は `333_` が追加する（VERIFICATION.md [§3.70](../verification/3.70.md)）

#### データ

- セーブでの形式は `{"wearable": "item_2", "weapon": "item_0"}`（id の文字列）。実行時の値は `Item` オブジェクト
- 書き込むのは `ItemPopupMenu` から始まる処理で、`Item.equip()` は書き込まない
- 仲間の `equipments` は、値が id の文字列でも `Item` でも、セーブでは `{}` になる。持ち物（`inventory`）は保存される。ロード後も仲間の装備を維持するには、MOD が自分の永続データから復元する
- 装備の種類は `attributes['item_detail']`（§2.13.2）で判定する。`Item` に `sub_type` の属性は無い

#### 装備と解除

- `ItemEquipManager` / `ItemUnequipManager` のインスタンスはロード時に1度だけ生成され、`execute` はそのときに束縛された参照から呼ばれる。クラスの `execute` をラップしても、ポップアップからの呼び出しはラッパーを通らない
- `execute` はワーカースレッドで実行され、所持品のウィンドウを閉じる。HUD の Atk / Def は `equip_item` / `unequip_item` が更新する
- 解除の処理は `equipments[item_type]` を無条件に削除する。装備中でないアイテムを解除しても、同じ種類の装備が解除される
- 仲間のアイテムと店のアイテムでは、`ItemPopupMenu` は生成されるが親ウィジェットに追加されず、画面に表示されない

#### HUD

- 右側の選択肢は `hud.right_buttons`、そのコンテナは `right_button_layout`
- 所持品を開くと、ゲームは左の `button_layout` の大きさを 0×0 にし、右は `right_button_layout.opacity` を 0 にする。右のボタンはそれでも描画される
- 上部の能力欄は `InstanTaleHUD.status_texts` の1つの文字列（`Atk:432(+500)`）で、括弧の中が装備の値。`update_status_texts(instance, value)` の `value` を書き換えると、表示が変わる
- `status_texts` は Kivy のプロパティで、`update_status_texts` は文字列が変わったときだけ呼ばれる

#### 戦闘の数値

次の関数はどれも `scripts.functions` のモジュール関数で、ラップすれば戦闘の計算に反映される。

| 計算 | 関数 | 渡される値 |
| --- | --- | --- |
| 主人公の攻撃 | `get_base_damage_value(能力, 武器攻撃力)` | 主人公の行動だけで呼ばれる。仲間の攻撃では呼ばれない |
| 主人公の被弾 | `get_instant_damage(素点, 防御)` | 防具の防御力をそのまま渡す |
| 仲間の被弾 | 同上 | `get_npc_defense(その仲間)`。レベルから計算した値で、防具は含まれない |
| 敵の被弾 | 同上 | 直前の `get_npc_defense()` の値（[§2.10.2](battle.md#2102-語彙から数値への変換)） |

### 2.13.4 装備の強化（鍛冶屋）

強化は1回ごとに `value` を1上げ、攻撃力・防御力を計算し直す。
上限は5回（VERIFICATION.md [§3.142](../verification/3.142.md)）。

| 段階 | 内容 |
| --- | --- |
| 入口 | 施設の「装備の強化」は、施設の所有者との会話を始めるだけ。会話の「装備の強化を」（`EquipmentReinforcementStart`）がウィンドウを開く。開いたときに保存が1回実行される。主の返答の種類が `upgrade_response` のときは、ボタンを押さなくても同じ `EquipmentReinforcementStart.execute` が実行される |
| ウィンドウ | 左が主人公の持ち物、右が「強化」の 4×4 のグリッド、下が値段のボタン。ウィジェットは `hud.reinforcement_inventory_layout` / `reinforcement_inventory`（左のグリッド）/ `reinforcement_inventory_button`。表示中かどうかは `hud.visible_reinforcement_inventory_data` の `TorF`。開閉は `InstantaleApp.toggle_reinforcement_inventory_window` で、`app.is_popup_window_opened` が True のままウィンドウが消えていると、呼んでも開かない |
| 値段 | 強化のグリッドにアイテムを置く・取り除くたびに、`try_place_item` が `InstantaleApp.get_upgrade_equipment_price` を呼ぶ。戻り値は None で、値段は `app.equipment_upgrade_price` に保存される |
| 強化 | `InstantaleApp.reinforce_equipment` → `EquipmentReinforcementManager.execute` → `method_1`（別スレッド）。支払い → アイテムの書き換え → 値段の再計算 → 保存の順に処理する。日数は進まない |

#### 1回の強化で変わる値

```text
upgrade_level  +1
value          +1（76 を超えて上がる）
攻撃力・防御力  get_weapon_spec(新しい value) × レア度の倍率
```

| レア度 | common | rare | magical | epic | legendary | mythic |
| --- | --- | --- | --- | --- | --- | --- |
| 倍率 | 1.0 | 1.05 | 1.1 | 1.2 | 1.33 | 1.44 |

magical・epic・legendary は exe の定数の並びからの推定値で、ほかは実測値。

- 前の値に加算するのではなく、新しい `value` から計算し直す。`get_weapon_spec` の戻り値は1割ほどばらつくので、強化で値が下がることがある
- `攻撃力` の無い投擲武器にも `攻撃力` が付く
- `attributes` の `売価` / `買価` は削除される。売買の画面で再び設定されるかは未確認
- 名前・レア度・スキル・能力の補正（`器用: +4` など）は変わらない
- 5回強化したアイテムでは「これ以上の強化はできない。」と表示され、所持金もアイテムも変わらない

#### 値段

`get_equipment_price(今の value) × 0.9`。
レア度・種別・強化の回数は影響しない。

- 強化のグリッドにアイテムが2つ以上あると、値段は合計になる。強化されるのは先に置いた1つだけで、そのアイテムが5回強化済みなら何も起きない
- 5回強化したアイテムにも値段は表示される

#### 強化できないアイテム

- 回復アイテムは値段が 0G で、ボタンを押しても何も起きない
- 仲間のアイテムと装備中のアイテムは、所持品のグリッドに表示されない
- `EquipmentReinforcementManager.calculate_modification` は、強化では呼ばれない

## 2.14 アイテム詳細ボックス

アイテムにカーソルを合わせると表示される `ItemDetailBox`（ウィンドウ 2560x1387 のときの値）。

```text
ItemDetailBox      size=[333, 500]  size_hint=(None, None)      ← ボックス全体の大きさは固定
  name_label       height=50   text_size=[316,  50]  pos_hint={'center_x':.5,'top':0.95}
  attributes_label height=225  text_size=[316, 225]  pos_hint={'center_x':.5,'top':0.85}
  desc_label       height=150  text_size=[300, 150]  pos_hint={'center_x':.5,'top':0.40}
                   font_size=27  halign=center  valign=top  max_lines=0
```

- 文が途中で切れる原因は、行数の制限ではなく `text_size` の高さ。説明は3行（半角72文字）までしか描画されない
- ボックスはカーソルを合わせるたびに生成し直される。`update_content` の時点でボックスの `pos` は設定済みだが、子ウィジェットはまだレイアウトされていない。余白は子の座標ではなく、`pos_hint` の比率とボックスの高さから計算する

ボックスを縦に伸ばす手順:

1. `text_size` を `(元の幅, None)` にして `texture_update()` を呼ぶ。折り返した後の高さが `texture_size[1]` に入る。幅はゲームの値のまま使う
2. ボックスの高さを変える。子ウィジェットは `pos_hint` の `top` の比率で追随するので、座標の再計算は不要
3. ボックスは上端の位置が固定されている。上端を保ったまま下へ伸ばす
4. ボックスの位置は `update_content` の後に設定される。画面内に収める処理は次のフレームで実行する

### 2.14.1 自由入力のアイテム一覧（`ToolListPopup`）

入力欄の左下のアイコン（`press_item_icon` / `press_skill_icon`）で開く一覧。
項目を選ぶと `select_item_to_action_input(btn)` が入力欄に文字列を挿入する。

```text
scripts.hud.new_hud:ToolListPopup(callback, tool_text_list=[...])
    bases = [GridLayout]                     ← 複数の列にできる

cols=1  padding=[0,0,0,0]  spacing=[0,0]
size_hint=[1,1]  pos=(0,0)  size=[926.64, 78.75]   ← 親（入力欄のコンテナ）と同じ寸法
minimum_height=1026                                 ← 内容に必要な高さ（18行。1行 173x57）
```

- 一覧は、入力欄を下端として上へ並ぶ。件数が増えると画面の上端を超え、自動では縮まない
- `cols` を増やすだけでは複数の列にならない。`rows` を解除し、ポップアップの高さを内容の高さに合わせる。それでも折り返さなければ、行の位置を MOD が設定する（`115_`。VERIFICATION_LOG.md [§2.28](../verification/2.28.md)）
- 開いた直後は、行の配置が終わっていても、コンテナの矩形が更新前のままのことがある。レイアウトの完了は行の位置と高さで判定する

### 2.14.2 クラフト画面（`craft_inventory_*`）

所持品・材料・生成先の3つのグリッドと、矢印・「作成」ボタンで構成される。
成果物の強さは、素材の値段と主人公の器用・レベルで決まる（VERIFICATION.md [§3.143](../verification/3.143.md)）。

| ウィジェット・処理 | 名前 |
| --- | --- |
| ウィンドウ全体 | `hud.craft_inventory_layout` |
| 「作成」ボタン | `hud.craft_inventory_generate_button` |
| 矢印（`Label`） | `hud.craft_inventory_generate_arrow_label` |
| 開閉 | `InstanTaleHUD.toggle_craft_inventory_visibility` / `InstantaleApp.toggle_craft_inventory_window` |
| ボタンのコールバックの登録 | `InstanTaleHUD.set_craft_generate_button_callback(callback_function)` |
| 実行中のフラグ | `app.is_crafting_item` / `app.item_craft_lock` |

#### 処理の流れ

| 段階 | 内容 |
| --- | --- |
| 入口 | 「作成」は `craft_generate_item` → `start_item_craft('特になし')`。入力欄の Enter は `on_text_input_craft` → `start_item_craft(入力文)`。入力文が渡されるのは Enter で開始したときだけ |
| 生成 | `ItemCraftManager.execute` → `method_1`（別スレッド）→ `llm_manager:item_craft_generator(material_list, prompt)` |
| LLM の応答 | `product` と `byproducts`（最大2つ）。それぞれの項目は `item_name`・`description`・`item_appearance`・`item_category`（`type` / `sub_type`）・`performance`・`rarity` |
| 後処理 | `remove_craft_materials` と `place_crafted_item`。保存は `execute` の終わりに1回。日数と所持金は変わらない |

`item_craft_generator` の戻り値の代わりに、同じ属性を持つオブジェクトを返しても、ゲームはアイテムを生成する。
MOD は、LLM を呼ばずに成果物を決められる。

#### 強さの式

```text
素材の合計   いちばん高い素材の値段 ＋ ほかの素材の値段の合計 × 0.25
倍率         器用 × (レベル + 5) ÷ 5 × 0.9 ÷ get_weapon_spec(素材の合計のレベル)
成果物       value = 値段からレベルへの換算（素材の合計 × 倍率）
副産物       value = 値段からレベルへの換算（素材の合計 × 倍率 ÷ 5）
```

- 素材の値段は、素材の `value` を値段の関数に渡して求める。装備は `get_equipment_price`、ほかは `get_other_item_price`
- 倍率は `ItemCraftManager.calculate_modification(item_type, item_price)` が返す。素材の合計のレベルは、成果物が装備なら `get_equipment_level_from_price`、ほかは `get_other_item_level_from_price` で求める
- 例: 素材の合計 30.75 で武器を作ると、倍率 24.375 → 749.53 → `value` 27・攻撃力 116。副産物の素材は倍率 9.5122 → 292.5 ÷ 5 = 58.5 → `value` 14

この式の結果:

- 素材の合計が安いほど倍率が大きい。レベル 77・器用 30 の主人公では、合計 401 の装備で 5.0〜6.2倍、装備は合計 7,000・ほかは 2,000 前後で1倍になる
- 器用かレベルが低いと、成果物の値段が素材の合計を上回らない（合計 17.75 の防具が 0.933倍になった記録がある）
- 器用以外の能力値、`attack_power` / `magic_power`、応答の出来（`performance`）は影響しない
- 同じ素材でも倍率は1割ほどばらつく（`get_weapon_spec` の乱数による）
- 成果物を素材にしてクラフトを繰り返すと、倍率が1倍に近づき、`value` の増加が止まる
- 成果物の `value` は 76 を超えることがある

#### 画面

- 素材のグリッドは 4×4。所持品のグリッドに表示されるのは主人公の持ち物だけで、装備中のアイテムも素材にできる（素材に使うと、ゲームが `equipments` から解除する）
- 売買・強化のグリッドも、同じ HUD の下に `opacity=0` で残っている。表示中のグリッドだけを対象にする（`124_` は親ウィジェットをたどって判定する）
- グリッドは名前ではなく、`place_new_item` / `try_place_item` などのメソッドの有無で判定する
- 2560x1440 では「作成」ボタンの枠が生成先のグリッドと交差し、矢印がグリッドの裏に隠れる（VERIFICATION.md [§3.22](../verification/3.22.md)）。重なりは、`Label` のウィジェットの矩形ではなく、描画された文字の矩形で判定する

#### 未確認

- 成果物のレア度の決まり方。LLM の応答のレア度とも、素材の最高のレア度とも違う結果になることがある（副産物は応答のとおり）
- 装備による器用の補正（MOD が能力値の取得時に加算する値）が倍率に含まれるか
