# 店・宿・街の出来事

`shop_lineup`・`shop_info`・`town_events`・`factions` への登録は `apply()` の中で行い、登録元（`owner`）ごとに1つ。
無効になった ctx の登録では `fn` は呼ばれない。`fn` が例外を送出した場合は、値を返さなかったものとして処理する（例外は `errors` に記録される）。
`shopping` と `stays` の `before` / `after` の共通の仕様は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)。

## 3.3.34 店での売買の開始と商品の陳列（`shopping`）

売買を選択したときの処理と、テンプレートから棚に商品を並べる処理の前後に、MOD の処理を追加する。

```python
shopping.on(owner, ctx, (shopping.ENTER,), before=fn, after=fn, always=True, write=write)
shopping.on(owner, ctx, (shopping.LAY,), before=fn, after=fn, write=write)
```

| 種類 | フックする関数 | `call` に追加される属性（`orig` の前に取得する。取得できなければ None） |
|---|---|---|
| `ENTER` | `ShoppingStartManagerRemake.execute` | `facility`（主人公が現在いる施設。`ui.current_facility`） |
| `LAY` | `ShoppingStartManagerRemake.set_item_from_world_data` | `facility`・`owner`（店の所有者）・`tier`（引数の `next_tier`） |

`call.obj` はマネージャ、`call.app` は実行中の app。
種類ごとに別の登録になる。`enter` / `leave` は指定できない。

- どちらもワーカースレッドで実行される（GAME.md [§2.13.1](../game/shops.md)）。画面に1行表示するなら、`screen.schedule` でメインスレッドでの実行を予約する
- 売買画面が開く前に完了させる処理（検品・品揃えの生成）は、`ENTER` の `before` に登録する。画面は `orig` が戻る前に開くことがある
- `ENTER` の `before` の中では待機してもよい。その間、`orig` と後続の MOD の処理も待つ
- `ENTER` の `after` で、店の所有者の持ち物の辞書を変更しない。メインスレッドの値付けが同じ辞書を走査していると、`RuntimeError`（`dictionary changed size during iteration`）になる。変更するなら `before`・`LAY`・`twin_windows.OPEN`（[§3.3.39](panels.md#3339-2列の持ち物の画面twin_windows)）を使う
- `LAY` は、初めて開いた店や品揃えの入れ替えの後に、`ENTER` の `orig` の中から呼ばれる。売買を開始しても呼ばれないことがある
- `LAY` の `before` で追加したアイテムは、全 MOD の `after`（検品など）から参照できる
- 待機の間に別のセーブデータが読み込まれていたら（[§5.4](state.md) の `state.other_save`）、`ENTER` の `before` の後か `LAY` の前後で処理を打ち切り、売買画面を開かない。`always=True` の `after` は呼ばれ、`call.error` は `shopping.SaveChanged` になる。この場合、`after` では記録も表示も行わない（1.25.0）
- `ENTER` の `orig` の例外を捕捉して戻り値を変える MOD（`331_`）と、アイテムを1つ生成する処理（`generate_item_in_shopping`）を止める・再実行する MOD は、自分でフックする。`331_` が例外を捕捉した場合、`call.error` と `call.result` はどちらも None になる

検査は `test_window_c2.py`。

## 3.3.22 店の品揃えの傾向（`shop_lineup`）

ゲームは、どの店の品揃えも同じプロンプトで生成する（GAME.md [§2.13.1.2](../game/shops.md#21312-品揃えの生成経路)）。
店の種類ごとの傾向を決める MOD（`340_`）が、品揃えを生成する MOD（`312_`）へ、傾向を書いた1文を渡す。

```python
shop_lineup.provide(owner, ctx, fn, exclude=fn2)   # 傾向を決める側。fn(facility) -> 傾向の1文 / None、fn2(facility) -> 並べないアイテムの種類 / None
shop_lineup.add_note(owner, ctx, fn)               # 傾向に文を追加する側。fn(facility) -> 追加する1文 / None
text, by = shop_lineup.lineup_of(facility)         # 生成する側。by は傾向を決めた登録元。どの MOD も返さなければ (None, None)
kinds = shop_lineup.excluded_of(facility)          # 並べないアイテムの種類（小文字の item_type の tuple）。無ければ空
notes = shop_lineup.notes_of(facility, lang=None)  # 追加する文を連結した文字列。無ければ空文字列
```

- 傾向は1つだけ選ばれる。新しい登録から順に呼び出し、最初に返された文を使う。複数の傾向を混ぜると矛盾したプロンプトになる
- 傾向が無ければ、生成する側は自分の既定の文を使う
- 追加する文は、すべてを登録の古い順に連結する。文末の記号が無い文には「。」が付く（日本語以外では「.」）。`lineup_of` の戻り値には含まれないので、生成する側が傾向か既定の文の後ろに1回だけ連結する
- 追加する文は、世界の一括生成では使わない。`fn` は読み込み中の世界の設定をもとに文を返すが、それは生成対象の世界ではない
- `lang` はリクエストの言語で、省略すると日本語。文を追加する側は、`fn` の中で `shop_lineup.note_language()` を呼び、その言語の文を返す
- 並べない種類は、プロンプトの語彙・LLM が返したアイテム・テンプレートからの再作成のすべてで除外する。プロンプトで禁止しても LLM が返すことがあり、テンプレートに残すと品揃えを入れ替えるたびに再び並ぶ

検査は `test_shop_lineup.py` と `test_shop_restock.py`。

## 3.3.44 店の情報を売買画面へ渡す（`shop_info`）

店主の対応や入荷までの日数など、個々の MOD だけが持つ情報を、売買画面を作る MOD へ渡す。
登録の一覧を保持するだけで、何もフックしない。
参照側の MOD が導入されていなければ、情報はどこにも表示されない。

```python
shop_info.provide(topic, owner, ctx, fn)     # 提供側
shop_info.ask(topic, app, *args)             # 参照側。新しい登録から順に呼び出し、最初の None でない値を返す。無ければ None
shop_info.ask_all(topic, app, *args)         # 参照側。古い登録から順に呼び出し、すべての値を連結したリストを返す
shop_info.withdraw(topic, owner)
```

| 種類（`topic`） | `fn` の引数 | 戻り値（情報が無ければ None） | 提供側の MOD |
|---|---|---|---|
| `STANCE` | `app` | `{"tone": 1 主人公に有利 / 0 通常 / -1 不利, "label": 画面に表示する名前, "line": 店主の反応の1文}` | `341_` |
| `RESTOCK` | `app` | 次の入荷までの日数（過ぎていれば 0） | `312_` |
| `ACTIONS` | `app, widget` | 購入以外の操作 `[{"key", "label", "confirm": 確認の文, "run": 呼び出す関数}, …]` | `336_`（盗む） |
| `REFUSAL` | `app, item` | 主人公のアイテムをこの店に売却できない理由の文 | `336_`（その店から盗んだアイテム） |

- 文は、提供側が画面の言語に翻訳して返す
- `widget` は、売買画面のアイテムのウィジェット（`InventoryItem`）。`run()` はメインスレッドで呼ぶ
- `run()` が True を返した場合は、提供側がゲームの売買画面を閉じる。参照側は自分の画面だけを閉じる。両方が閉じると、後処理が2回実行される
- `run()` が文字列を返した場合は、参照側がその文を自分の画面に表示する。ゲームの本文は売買画面の背後に隠れている
- 未知の種類は `ValueError`、関数でない `fn` は `TypeError` になる（登録時）
- 金額の内訳は別の API で、`prices.breakdown`（[§5.9](prices.md#59-アイテムの値段prices)）が返す

検査は `test_shop_info.py`。

## 3.3.35 宿泊の開始・休養・終了（`stays`）

宿泊の処理の前後に、MOD の処理を追加する。
ゲームの `execute` は宿泊の月数と部屋を引数に取らないので、ローダが `__init__` で記録し、`call` の属性として渡す。

```python
stays.on(owner, ctx, (stays.START,), before=fn, after=fn, always=True, write=write)
stays.on(owner, ctx, (stays.REST,), before=fn)
```

| 種類 | フックする関数 | 月数と部屋 |
|---|---|---|
| `START` | `VacationStartManager.execute`（宿泊を開始する。連泊の「まだ宿泊する」も同じ） | 渡される |
| `REST` | `VacationRestManager.execute`（休養） | 渡される |
| `END` | `VacationEndManager.execute`（宿泊を終了する） | どちらも None |

| 属性 | 内容（取得できなければ None） |
|---|---|
| `call.obj` / `call.app` | マネージャ / 実行中の app |
| `call.months` | 月数（int）。部屋を選んだときに渡される値は常に 1（GAME.md [§2.17](../game/growth.md#217-経験値レベル訓練)） |
| `call.quality` | 部屋の種類の文字列（`'kennel'` / `'bunk'` / `'private_room'` / `'luxury_suite'` など） |
| `call.choice_text` | 押されたボタンの文言 |

- `before` / `after` はワーカースレッドで呼ばれる（GAME.md [§2.17](../game/growth.md#217-経験値レベル訓練)）
- `enter` / `leave` も指定できる
- マネージャから直接取得する場合、`stays.terms_of(manager)` が `(月数, 部屋)` を返す。`stays.months_of(value)` は、文字列の月数を int に変換する（小数の文字列には None を返す）
- 自分の建物での宿泊で `orig` の例外を捕捉する MOD（`330_` / `331_`）は `START` を自分でフックし、そのフックは `stays` のラッパーの外側に適用される

検査は `test_window_c4.py`。

## 3.3.32 街で起きている出来事（`town_events`）

街の出来事を管理する MOD（`338_`）と、街での行動で出来事に影響を与える MOD（`349_` の労働など）を仲介する。

```python
# 出来事を管理する側（apply() の中）
town_events.declare_current(owner, ctx, fn)   # fn(app, area_id) -> 出来事の辞書 / None
town_events.on_nudge(owner, ctx, fn)          # fn(app, area_id, steps, by) -> 結果の辞書 / None

# 利用する側
event = town_events.current(app, area_id)     # どの MOD も出来事を返さなければ None
result = town_events.nudge(app, area_id, steps, by)   # どの MOD も結果を返さなければ None
```

| 出来事の辞書のキー | 内容 |
|---|---|
| `name` | 名前（画面に表示できる文字列） |
| `kind` | 種類の英語名。値の定義は、出来事を管理する MOD の内部仕様 |
| `good` | 良い出来事か（解決の依頼が無い） |
| `stage` / `last_stage` | 現在の段階（1 から）と最後の段階 |
| `tone` | 現在の段階の傾向。`good` / `bad` / `calm` |
| `by` | 出来事を返した登録元（ローダが設定する） |

`nudge` は、出来事の段階を `steps` だけ動かすよう、出来事を管理する MOD に要求する。
負の値は収束する方向、正の値は悪化する方向。0 か整数でない値なら、どの MOD の関数も呼ばずに None を返す。
結果は `{"name", "stage", "ended", "by"}` で、`ended` は出来事が収束して終了したかを示す。

- 利用する側は `kind` で分岐しない。出来事の種類は後から追加されることがあるので、`good` と `tone` で判定する
- `current` は、欠けた値を補って返す（`stage` は 1 以上、`tone` は3つのどれか）
- 段階の変更方法の決定と、段階の変化・収束の通知は、出来事を管理する MOD が担当する。`nudge` を呼んだ側も通知を表示すると、同じ通知が2回表示される

検査は `test_town_incidents.py` と `test_labor_overhaul.py`。

## 3.3.51 街の勢力（`factions`）

勢力を管理する MOD（`339_`）の情報を、地図など街の一覧を表示する MOD へ渡す。
登録の一覧を保持するだけで、何もフックしない。

```python
factions.provide(owner, ctx, fn)     # 提供側（apply() の中）。fn(app) -> 勢力の辞書 / None
found = factions.current(app)        # 参照側。どの MOD も勢力を返さなければ None
factions.withdraw(owner)
```

| 辞書のキー | 内容 |
|---|---|
| `factions` | 勢力のリスト。要素は `{"id", "name", "stage", "label", "color"}` |
| `towns` | `{土地の id: 勢力の id}`。どの勢力にも属さない街は含まない |
| `by` | 勢力を返した登録元（ローダが設定する） |

- `stage` は、その勢力の主人公への態度の段階（-2 の敵対から +2 の盟友まで。0 が中立）。`label` は画面の言語での段階の名前、`color` はその色（0〜1 の4つの値）
- `current` は、値の形を揃えて返す。不明な `stage` と `color` は None になり、名前の無い勢力と、一覧に無い勢力を指す街は除外される
- `fn` は `current` を呼ぶたびに呼ばれる。`fn` の中では LLM へのリクエストや保存をせず、すぐに値を返す
- 複数の MOD が勢力を返す場合は、最も新しい登録の値を使う

検査は `test_factions.py` と `test_town_factions.py`。
