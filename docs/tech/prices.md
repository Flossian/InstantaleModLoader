# 値段

値段をゲームに書き込むのはローダだけで、MOD は額を返す関数を登録する。
登録は `durations.forget(owner)` で解除できる。無効にした MOD の登録は、ローダが解除する。

## 3.3.4 宿代（`prices` の `INN_ROOM`）

```python
from instantale_modloader import prices

# 額と部屋の名前を決める MOD。apply() の中で呼び、共通フックも設置する
prices.declare(prices.INN_ROOM, room_price_for, owner=owner, write=write)
prices.install_inn(ctx, write)

# 額に倍率などの補正を適用する MOD。複数の MOD が登録でき、登録順に適用される
prices.adjust_inn(owner, fn, write=write)            # fn(app, quality, price) -> 新しい額 | None
prices.install_inn(ctx, write)

# 額と名前を参照する MOD
price = prices.inn_room(app, quality, write=write)   # 補正をすべて適用した額。ゲームが実際に所持金から引く額
name = prices.inn_room_name(app, quality, lang="en") # 部屋の名前
```

`INN_ROOM` に登録する関数は `fn(app, quality=…)` の形式で、`{"price": int}` を返す。
`"name"`（部屋の名前）と `"label"`（ボタンの文言の書式。既定は `{name}({price}G)`）を加えてもよい。

| `quality` | 部屋の名前 | MOD なしの額（`GAME_ROOM_PRICES`） |
|---|---|---|
| `kennel` | 犬小屋 | 0 |
| `bunk` | 簡易寝台 | 10 |
| `private_room` | 個室 | 100 |
| `luxury_suite` | 高級個室 | 1000 |

| 関数 | 動作 |
|---|---|
| `inn_room(app, quality)` | 補正後の額を返す |
| `inn_room_base(app, quality)` | 補正前の額を返す |
| `inn_room_name(app, quality, lang=None)` | MOD が付けた名前を返す。無ければゲームの名前を返す。ゲームの名前は、`lang` を省略すると日本語の原文、指定するとその言語の訳になる（表に無ければ英語。[§5.17](i18n.md)）。プロンプトに書くときはプロンプトの言語を渡す |
| `inn_price_sources()` | `(額を決めている MOD, [補正を登録している MOD])` を返す |
| `forget_inn_prices(owner)` | 宿代の補正の登録だけを解除する |

`inn_room` と `inn_room_base` は、未知の `quality` には 0 ではなく None を返す。
ゲームの更新で `quality` の値が変わったときに、推定した額で前払い調整をしないため。

### 宿代の共通フック（`install_inn`）

複数の MOD が呼んでも、設置される共通フックは1つだけ。

| 処理 | 内容 |
|---|---|
| 部屋のボタン | `text` を、決まった名前と額で書き換える。どちらも MOD なしの値と同じなら、ゲームの文言を使う。`args` は変更しない |
| 所持金の不足 | 額が MOD なしの値と異なり、所持金が足りなければ、ボタンを押した時点で断る。部屋の選択肢は残る |
| 支払い | ゲームが所持金から引く前に、「MOD なしの額 − 決めた額」を所持金に加える（前払い調整）。ゲームが引かなかったら、所持金を元に戻す |
| 部屋の判別 | `quality` で判別する。未知の値なら、ボタンの文言から読み取った額で判別する。どちらでも判別できなければ、表示も額もゲームのままにする |

前払いで調整するのは、ゲームが `player.gold` を直接書き換え、支払いの瞬間をフックできる関数が無いため。
支払いの後に差額を戻す方法では、その間にほかの MOD が増減させた所持金も、差額に含まれてしまう。

## 5.9 アイテムの値段（`prices`）

```python
from instantale_modloader import prices

def apply(ctx):
    prices.install(ctx, write)                   # 共通フック。複数の MOD が呼んでも1つだけ設置される

    # 値段の式を登録する MOD。有効な式は1つだけで、後の登録が優先される
    prices.declare_base(owner, base_for, on_sight=True, write=note)
    #   base_for(item) -> {prices.BUY: 額, prices.SELL: 額, "axis": ログに出す名前} か None

    # 補正を登録する MOD。登録順にすべて適用される
    prices.adjust(owner, regional_for, temporary=True, write=write, note=note_for)
    #   regional_for(item, key, price) -> 新しい額 か None（変更しない）
    #   note_for(item, key) -> (見出し, 理由)。額の内訳に表示する。省略すると登録元の名前
```

| 関数・引数 | 動作 |
|---|---|
| `on_sight` | True（既定）なら、すでにセーブにあるアイテムの値段も、画面に表示する時点で計算し直す |
| `temporary` | True なら、保存の直前にその補正を除いた額を書き、保存の後に戻す。特定のエリアだけの倍率など、セーブに残さない補正に使う |
| `refresh()` | 値段を計算し直す。街が変わったときなど、補正の関数の戻り値が変わったら MOD が呼ぶ |
| `breakdown(item, key)` | 額の内訳 `{"base", "steps", "price", "haggled"}` を返す。`steps` は、額を変えた補正だけの `[{"owner", "label", "detail", "before", "after"}]`。アイテムの額は書き換えない |
| `haggled(item)` | 値切りで決まった額を `{キー: 額}` で返す。無ければ空の辞書 |
| `item_gate()` | 共通フックの状態を返す。`["targets"]` がフックした対象 |

### 制約

- 値段の関数を MOD からフックしない。値段を書き込む時点は、`orig` の前の関数と後の関数が混在するので、別々にフックした MOD が書いた値は上書きされる（[§3.3.1](load-order.md#331-同じ値を2つの-mod-が書き込むとき)、VERIFICATION.md [§3.19](../verification/3.19.md)）
- キーは `prices.BUY` / `prices.SELL` と比較する。英語の世界のアイテムのキーは `Buy Price` / `Sell Price` だが、ローダが変換する（`items.attr_key`。[§3.3.40](items.md)）
- 補正の関数は、引数で渡された額だけから新しい額を計算する。ローダは毎回、式から計算し直すので、前に適用した倍率を保持しない

### 値段の計算手順

1. 式の戻り値を基準の額にする。式が登録されていないときと、式が None を返したアイテムでは、ゲームが付けた額を基準にする
2. 補正を登録順に適用する。例外を送出した式と補正は、ログに記録して無視する
3. アイテムがすでに持っているキーだけを、額が変わったときだけ書く

店で値切った額は固定し、式も補正も適用しない（VERIFICATION.md [§3.121](../verification/3.121.md)）。
固定した額はローダが管理するので、MOD 側の処理は不要。

| 実装 | 理由 |
|---|---|
| キーを新しく追加しない | 店の商品でないアイテムに売価が付き、セーブの形式も変わる |
| 売買で所持者が替わったアイテムは、その場で計算し直す | ゲームは `buy_item` / `sell_item` の中で額を付け、値段を書くほかの関数を通らない。計算し直さないと、売ったアイテムをゲームの額で買い戻せる |
| `ShoppingNegotiateManager.execute` の中でゲームが書いた額を、保存より先に固定する | ゲームは値切りの額をアイテムに直接書き、同じ処理の中で保存する。固定する前に計算し直すと、値切った額が失われる |
| 固定は、アイテムの額が固定した額と同じ間だけ有効 | MOD なしのゲームと同じく、所持者が替わるまで有効にするため |
| 固定した額は `state\prices\<世界×主人公>.json` の `haggled` に保存し、`loads.WORLD` の `before` で読む | ロードで作られるアイテムにも適用するため |
| 所持者の手元に無くなったアイテムの固定は、売買の画面を開いたときに破棄する（上限 200 件） | 店の商品の入れ替えで無くなったアイテムの分を溜めないため |

この節のテストは `test_prices.py`。
