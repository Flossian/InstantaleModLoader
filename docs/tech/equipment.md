# 3.3.6 装備欄（`equipment`）

仲間のアイテムの装備と解除、装備中のアイテムの取得、部位を指定した装備の変更と見込みの計算、特定の戦闘やイベントの間だけの別のアイテムの貸し出し、の4つの機能を持つ連携 API。
装備欄を実装する MOD が関数を登録し、仲間の装備を扱う MOD がその関数を呼び出す。
装備の攻撃力と防御力は `combat`（[§3.3.5](combat.md#335-装備の数値と敵の倍率combat)）で取得する。

## 使い方

```python
from instantale_modloader import equipment

# 提供側（装備欄を実装する MOD）
equipment.declare(equipment.TOGGLE, npc_toggle, owner=owner, write=write)
equipment.declare(equipment.EQUIP, npc_equip, owner=owner, write=write)
equipment.declare(equipment.EQUIPPED, npc_equipped, owner=owner, write=write)
equipment.declare(equipment.GEAR, worn_of, owner=owner, write=write)

# 利用側
result = equipment.equip(app, npc, item)
items = equipment.worn(app, holder)
```

利用側が呼ぶ関数は、装備欄の MOD が無いときと、登録された関数が例外を送出したときに `None` を返す。
装備欄の MOD が無いときに主人公の値を返すのは、[部位を指定した操作](#部位を指定した操作slots--preview--place--remove)の4つだけ。
`gear` は、登録された関数の戻り値の形式が正しくないときも `None` を返す。

| 種類 | 利用側が呼ぶ関数 | 動作と戻り値 |
|---|---|---|
| `TOGGLE` | `toggle(app, npc, item)` | 表示中の受け渡しの画面で、装備と解除を切り替える。`"equipped"` / `"unequipped"` / 拒否の理由 |
| `EQUIP` | `equip(app, npc, item)` | 画面を開かずに装備させる。`"equipped"` / 拒否の理由 |
| `EQUIPPED` | `equipped(app, npc, item)` | 装備欄に入っているかどうかを bool で返す |
| `GEAR` | `gear(app, holder)` | `[(部位, アイテム), ...]`。主人公を渡しても値を返す |

`equipment.source_of(種類)` は、その種類の関数を登録している MOD の名前を返す（無ければ `""`）。
「装備／外す」のボタンは、`TOGGLE` が登録されているときだけ表示する。

## 装備中のアイテムの取得（`worn`）

装備欄の MOD の有無によらず、同じ形式で取得できる。

```python
items = equipment.worn(app, holder)               # [(部位, アイテム), ...]。何も無ければ []
items = equipment.worn(app, holder, free=False)   # 自由枠（部位の名前が equipment.FREE_PREFIX で始まる）を除外する
bare = [item for _region, item in equipment.worn(app, holder)]    # アイテムだけが必要なとき
```

- `gear` が値を返せば、その部位と順序（優先順）を使う。`[]` なら `[]` を返す
- `gear` が `None` なら、ゲームの `equipments` の weapon / wearable を読む。部位は `""`。ゲームの2つの枠は装備品の種類で、部位ではない
- ロード直後の `equipments` は id の文字列なので、持ち物から該当するアイテムを検索する。見つからないものは結果に含めない
- 同じアイテムは、最初に現れた部位で1回だけ返す

装備欄の MOD があるときだけ処理を適用する場合は、`gear` を直接使う。

持ち物の一覧から装備中のアイテムを除外するときは、`equipment.worn_ids(holder)` を使う。
ゲームの `equipments` に入っているアイテムの `id()` の集合を返す。
装備欄の MOD の値は参照せず、weapon / wearable 以外のキーのアイテムも含める。

## 部位を指定した操作（`slots` / `preview` / `place` / `remove`）

ゲームの所持品の画面を開かずに、自前の画面で装備欄を表示して変更する MOD が使う。
主人公と仲間のどちらを渡しても動作する。

| 種類 | 利用側が呼ぶ関数 | 動作と戻り値 |
|---|---|---|
| `SLOTS` | `slots(app, holder)` | すべての部位の `[(部位, 表示名, アイテム / None), ...]` |
| `PREVIEW` | `preview(app, holder, item, region)` | 装備した後の攻撃力と防御力。`{"attack": (今, 後), "defense": (今, 後)}`。入らない部位なら `None` |
| `PLACE` | `place(app, holder, item, region)` | 指定した部位に装備する。`"equipped"` / 拒否の理由 |
| `REMOVE` | `remove(app, holder, item, room=True)` | 所持品の空きへ戻す。`"unequipped"` / 拒否の理由 |

- `slots` を呼ぶと、装備中のアイテムが持ち物の辞書から除外される。`items.inventory_of` に残るのは、装備していないアイテムだけ
- `preview` は何も変更しない。`item` にはほかのキャラクターのアイテムも渡せる。`item` を `None` にすると部位を空けた後の値、`region` も `None` にすると今の値だけを返す
- `place` で部位に入っていたアイテムは、装備するアイテムの元の部位に入ればそこへ移り（左右の手の持ち替え）、入らなければ所持品の空きへ戻る
- `remove` の `room` を `False` にすると、所持品に空きが無くても解除する。続けてほかのキャラクターへ渡すときに使い、`grid_pos` は呼び出し側が決める
- 拒否の理由は `REFUSALS`（`NO_ROOM` / `WRONG_REGION` / `NOT_HELD` / `ON_LOAN` / `NOT_READY`）。拒否したときは何も変更しない
- セーブは呼び出し側が行う。仲間の装備を変更したら `ui.saver` で保存する

装備欄の MOD が無いときは、ローダがゲームの2つの枠（`GAME_REGIONS` の `weapon` と `wearable`）を使って処理する。

| 関数 | 主人公 | 仲間 |
|---|---|---|
| `slots` | 武器と防具の2つの枠 | `[]` |
| `preview` / `place` / `remove` | 装備欄の MOD があるときと同じ形式の値 | `None` |

- 仲間に枠が無いのは、ゲームが仲間の `equipments` を保存しないため
- ゲームと同じく、装備中のアイテムは持ち物の辞書とマスに残る。`slots` を呼んでも除外されず、`remove` に空きは要らない
- 装備中のアイテムをほかのキャラクターへ渡すときは、先に `remove` を呼ぶ
- この場合は、主人公の装備を変更した後も `ui.saver` で保存する
- 装備欄の MOD があって、その関数が値を返せないときは `None` のまま。2つの枠での処理には切り替えない

## 制約

- 仲間に装備させる MOD は `equip` を呼ぶ。ゲームは仲間の `equipments` を保存しないので（GAME.md [§2.13.3](../game/items.md#2133-装備と装備欄)）、ロードの後に残るのは装備欄の MOD の保存データだけ
- 仲間の `equipments` を書くのは装備欄の MOD だけにする。`equipped` が `None` 以外を返す間は、ほかの MOD は書き換えもクリーンアップもしない。複数の MOD が書き込むと、同じアイテムが主人公と仲間の両方に残る（VERIFICATION.md [§3.70](../verification/3.70.md)）
- 装備欄の MOD は、`equip` を画面を開いたときと同じ処理で実装し、先に主人公の装備欄を構築する。仲間の装備欄だけを構築すると、主人公の装備が解除される

## アイテムの貸し出し

持ち物と装備欄を変更せずに、特定の戦闘やイベントの間だけ、キャラクターを別のアイテムで戦わせる。
ゲームが読む `equipments` の weapon / wearable だけを差し替える。

```python
# 貸す側
equipment.install(ctx)                                   # apply() の中で呼ぶ。セーブとロードをフックする
item = items.make_loose(app, player, アイテムの辞書, "jailbreak_weapon")   # 持ち物に入れずにアイテムを生成する
equipment.lend(app, player, {"weapon": item, ...}, owner=owner)
equipment.end_loan(app, player)                          # 戦闘やイベントが終わったら元の装備に戻す

# 参照側
equipment.loan(app, holder)      # {"weapon": アイテム, ...} / None
equipment.lender(app, holder)    # 貸した MOD の名前 / None
```

- 持ち物にあるアイテムを貸さない。`items.make_loose` で生成したアイテムを渡す
- ロードすると貸し出しは破棄される。貸し出し中の戦闘やイベントの途中からロードで再開したら、貸す側がもう一度 `lend` を呼ぶ
- 装備欄の MOD は、貸し出し中にゲームの `equipments` を再構築しない。再構築すると、次の行動から元の装備に戻る

| 設計 | 理由 |
|---|---|
| `equipments` を差し替え、`ItemEquipManager.equip_item` で画面上部の Atk/Def を再描画する | ダメージ・防御・審判（戦闘の判定をする LLM 呼び出し）に渡す文のどれも `equipments` から作られるので、数値と文が一致する |
| 貸し出し中は `gear` と `combat` が貸したアイテムの値を返す | 審判に渡す文と戦闘の数値が、装備欄のアイテムを参照しないようにする |
| セーブには元の装備の id を書く（`write_obfuscated_json_file` のフック） | 貸したアイテムは持ち物に無いので、ロードで取得できない。貸し出し中にゲームが異常終了しても、ロードすれば元の装備に戻る |
| `end_loan` が元の装備に戻すのは、貸したアイテムを参照したままの種類だけ。貸し出しを重ねても、最初に貸す前の装備に戻す | 貸し出し中の装備の変更を取り消さず、貸したアイテムも残さない |
| 貸した MOD を無効にすると、`forget` が元の装備に戻す | 無効にした MOD のアイテムで戦い続けないようにする |

検査は `test_equipment.py`（登録と貸し出し）と `test_equipment_slots.py`（装備欄の MOD の実装）。
