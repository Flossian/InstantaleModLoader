# 3.3.14 選択肢のボタン（`choices`）

選択肢にボタンを追加する・ボタンを差し替える・専用の画面を表示する MOD は、この API に登録する。
選択肢の再構築（`refresh_choice_buttons`）と押下（`on_button_press`）の関数を MOD が直接フックしない（`check_mods.py` がエラーとして報告する）。

ボタンは、選択肢が再構築されるたびに MOD の状態から作り直され、セーブには保存されない。
ロードの後の再構築と、押下の後の保存はローダが実行する。

## 使い方

```python
from instantale_modloader import choices, ui

screen = ui.Screen(ctx, write, tag="…", mark=MARK)      # MARK は MOD ごとに別の名前。`mod_` で始める

def offer(app, view):                                    # 現在の画面に追加するボタン。無ければ None
    if view.partner is None:
        return None
    return [choices.Choice("頼みごとをする", on_press=ask, place=choices.before("ConversationEndManager"))]

def ask(app):
    ...
    return True                                          # True なら、ローダがゲームの保存を呼ぶ

key = choices.provide(ctx, screen, offer=offer)
```

### `choices.provide(ctx, screen, …)`

| 引数 | 型 | 動作 |
|---|---|---|
| `offer` | `fn(app, view) -> [Choice] / None` | 現在の画面にボタンを追加する |
| `claim` | `fn(app, view) -> [Choice] / None` | 画面の選択肢を、返したボタンだけにする。ゲームとほかの MOD のボタンは表示されない |
| `priority` | 数値 | 複数の MOD の `claim` がボタンを返したとき、値が大きい MOD を採用する。同じなら先に登録した MOD |
| `screens` | `{名前: fn(app, view, data)}` | `open_screen` で開く MOD 専用の画面。None を返すと閉じる |
| `intercept` | `fn(app, entry, button_index)` | すべてのボタンの押下で、ほかの処理より先に呼ばれる。True を返すと押下をゲームに渡さず、ゲームの保存を呼び出す。ゲームのボタンの押下を拒否するときに使う |
| `refresh` | `fn(app, buttons)` | ゲームの選択肢の一覧（`app.buttons`）自体を変更するときだけ使う。MOD のボタンの追加には使わない |
| `after` | `fn(app)` | 再構築の後に呼ばれる |
| `labels` | 文字列のリスト / `fn(app)` | MOD の前のバージョンがセーブに残したボタンの文字列（前方一致したボタンを取り除く） |

`owner` を省略すると、`provide` を呼び出した MOD が登録元になる。
戻り値は登録のキーで、画面を開く関数に渡す。

旧形式の `presses`（`{マークの先頭: fn(app, action)}`。マークが付いたボタンの押下を処理する）と `trim`（`fn(app, buttons)`。ほかの MOD のボタンも含めて取り除く）は、使うとログに WARN が記録される。
v2.0.0 で削除する（[§3.9](api-contract.md)）。

### `choices.Choice(text, on_press=None, …)`

| 引数 | 動作 |
|---|---|
| `on_press(app)` | 押されたときに呼ばれる関数。None なら、押下をゲームに渡さず何もしない（`base` があれば、押下をゲームに渡す） |
| `place` | `FIRST` / `LAST`（既定）/ `before(spec のクラス名)` / `after(…)` / `at(n)` |
| `base` | ゲームのボタン。動作は変えず、文字列だけを `text` にする |
| `replace` | `True` なら `base` の位置に表示し、元のボタンを表示しない。セーブには元のボタンが残る |
| `marks` | ほかの MOD がこのボタンを識別するためのマーク（`{"mod_…": 値}`） |

### 画面と一覧

| 関数 | 動作 |
|---|---|
| `open_screen(app, key, 名前, data)` | MOD 専用の画面を開く。`data` は JSON に変換できる値。保存とロードの後も、画面と `data` は維持される |
| `close_screen(app, key)` | 画面を閉じて、ゲームの選択肢の一覧に戻す |
| `opened(app)` | 開いている MOD 専用の画面を `{"owner", "name", "data"}` で返す |
| `repaint(app)` | 次のフレームで選択肢を再構築して描画する。MOD の状態を変えた後に呼び出す |
| `game_buttons(app)` | MOD のボタンを除いた、ゲームの選択肢の一覧 |
| `ready(app)` | キャラクターの読み込みが完了しているか。ロードの途中は `False` |
| `from_save()` / `refreshing()` / `pressed()` | 処理中の呼び出しの情報。ロードで復元された選択肢か、再構築の関数の `(args, kwargs)`、押されたボタンを返す。登録した関数の中で呼び出す |
| `withdraw(key)` | 登録を解除する |

`view` の属性とメソッド: `buttons` / `partner`（会話の相手）/ `end_entry`（会話を終了するボタン）/ `find(spec のクラス名)` / `from_save`（ロード直後か）/ `refreshing` / `listing`。

`view.listing`（登録した関数の外では `choices.listing()`）は、ボタンの構成が同じ2つの一覧を判別するための値。
`"talk"` は「会話する」の相手一覧、`"adventurer"` はギルドの冒険者一覧、どちらでもなければ None。
文字列の代わりに、定数 `choices.LISTING_TALK` / `choices.LISTING_ADVENTURER` も使える。

## 制約

- ボタンを表示するかどうかを決める値を、メモリだけに保持しない。ロードで失われるので、世界×主人公の保存データ（[§3.11](files.md)）に保存する
- 会話の相手や仲間の情報を条件にするボタンは、ロードの途中には表示されない。読み込みの完了後にローダが再構築するので、MOD の側で待機処理を実装しない
- ゲームの選択肢の一覧を書き換えて MOD のボタンを追加しない。ボタンの文字列がセーブに残る。`base` か `replace` を使う
- 画面の前提条件が満たされなくなったとき（相手がいなくなったなど）は、`screens` の関数が None を返すようにする

## 呼び出しの順序

1. 前回の再構築で追加した MOD のボタンを取り除き、ゲームの選択肢の一覧に戻す
2. `refresh`（後から登録した MOD が先）
3. MOD 専用の画面 → `claim` → `offer`
4. `after`（先に登録した MOD が先）

押下は `intercept`（後から登録した MOD が先）→ `on_press` の順。

## 設計の理由

ローダの `choices` を変更するときに参照する。

| 設計 | 理由 |
|---|---|
| ボタンをセーブに保存せず、再構築のたびに作り直す | マークを記録してロード後に付け直す方式では、画面の文字列が1つでも違うと復元できなかった。MOD なしで読み込んだときも、セーブに残ったボタンによって会話が途中で終了した（VERIFICATION.md [§3.109](../verification/3.109.md)） |
| 保存の間だけ、MOD のボタンをゲームの3つの一覧から取り除く | 取り除かないとセーブに保存される。再構築は別スレッドからも呼ばれるので、同じロックの取得を最大2秒待つ |
| ロードの検出に `load_game_new` のフックを使わない | ラッパーの設置前に始まったロードを検出できない。キャラクターの読み込みが完了していない状態で再構築が呼ばれたことで検出する |
| ロードの後は、パーティの一覧の読み込みも待って1回だけ再構築する（最長60秒） | キャラクターの読み込みが完了しても、パーティの一覧が空の期間があり、仲間を条件にするボタンが表示されない |
| ゲームが選択肢の一覧の構成を変えたら、MOD 専用の画面を閉じる | 受注画面などへ進むと、画面の前提条件が満たされなくなる。構成は、spec のクラス名の並びだけで比較する |
| 再適用の終わりに1回再構築する | 再適用の途中の再構築では、前の世代の登録が使われている |
| 再構築の後に、開いたまま残った右の欄を閉じる | 戦闘に入るとき、ゲームは前の画面の右の欄を閉じない（GAME.md [§2.2](../game/ui.md#22-選択肢ボタン)）。どの MOD が開始した戦闘でも発生するので、ローダが1か所で閉じる |
| 登録元が無効になったボタンの押下は、ゲームに渡さない | 無効にした MOD のボタンの押下をゲームに渡すと、元の画面へ戻る |

検査は `test_choices.py` と `test_check_choice_ways.py`。
