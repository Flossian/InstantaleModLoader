# 期間と日数

`elapse_days` をフックするのはローダだけで、MOD は、希望する日数を返す関数と、日数が進む前後の処理を登録する。

## 3.3.2 ゲームが決めている期間（`durations`）

期間を変える MOD は、期間を返す関数をローダに登録する。
その期間を参照する MOD は、どの MOD が変えているかを知らなくても、ローダの関数で取得できる。

```python
from instantale_modloader import durations

# 期間を変える MOD。ゲームの値のままでよいときは None を返す
durations.declare(durations.INN_STAY, stay_for,
                  owner=ctx.mod_name, write=write)

# 期間を参照する MOD。戻り値は必ず辞書。登録が無ければゲームの式の値
plan = durations.inn_stay(app)          # {"months", "days", "length", "source"}
days = durations.inn_stay_days(app)     # days が無ければ months * 30
limit = durations.quest_deadline_days(app)   # MOD が生成した依頼を取り下げるまでの日数
```

| 種類 | 戻り値の項目 | 登録する関数 | 参照する関数 | MOD なしの値 |
|---|---|---|---|---|
| `INN_STAY` | `months` / `days` / `length` | `fn(app)` | `inn_stay(app)` | 3ヵ月＋年齢による加算、上限6ヵ月（GAME.md [§2.17](../game/growth.md#217-経験値レベル訓練)） |
| `AREA_MOVE` | `walk_days` / `coach_days` / `coach_fare` | `fn(app, target_area_id=None)` | `area_move(app, target_area_id)` | 90日 / 14日 / 1000G |
| `TRAINING` | `days_per_year` / `course_years` / `activity_years` | `fn(app)` | `training(app)` | 1年＝365日、開始時3年、活動は 1/2/2/3年（GAME.md [§2.17](../game/growth.md#217-経験値レベル訓練)） |

- `source` は、値を返した MOD の名前。ゲームの式の値なら `""`
- `quest_deadline_days` は、宿泊1回の日数に、その3分の1（7〜30日の範囲）を加えた日数を返す。宿泊の期間は年齢や設定で変わるので、依頼を生成したときの値を保存する
- `durations.ask(種類, app, **渡す値)` は、登録された関数の戻り値をそのまま返す。登録が無ければ None
- 登録された関数が例外を送出したとき、戻り値が辞書でないとき、`INN_STAY` の `months` を整数に変換できないときは、`WARN` をログに書いてゲームの式の値を使う。`AREA_MOVE` と `TRAINING` の欠けた項目と変換できない項目は、その項目だけゲームの値になる
- 同じ種類に2つの MOD が登録したら、後の登録が有効になり、そのことをログに書く（[§3.3.1](load-order.md#331-同じ値を2つの-mod-が書き込むとき)）
- 登録の解除は `durations.forget(owner)`。無効にした MOD と `apply` に失敗した MOD の登録は、ローダが `boot()` の適用の終わりに解除する

ゲームから実際に観測できる値（宿の部屋の選択肢の spec に含まれる月数など）があれば、そちらを優先する。

| 実装 | 理由 |
|---|---|
| 値ではなく関数を登録する | 値は年齢や設定で変わる。関数なら、変わるたびに登録し直す必要が無い |
| ゲームの式はローダが持つ | 期間を変える MOD が無くても値を返せる。式のコピーが複数の MOD に分散しない |

この節のテストは `test_durations.py`。

## 3.3.3 日数の経過と、その前後の処理

MOD がそれぞれ `elapse_days` をフックすると、内側の MOD には、外側の MOD が変更した後の日数が渡る。
そこで、フックはローダの1つ（共通フック）だけにし、各 MOD が希望する日数をそこで比較して決める。

### 進む日数を変える

```python
# apply() の中で
durations.install(ctx, write)          # 共通フック。複数の MOD が呼んでも1つだけ設置される
durations.claim_days(owner, days_wish, note=days_note, write=write)

def days_wish(app, days):              # この呼び出しで希望する日数を返す。希望が無ければ None
    return {"days": 14, "since": record["moving_at"]}

def days_note(app, days, granted):     # 日数が決まった後に呼ばれる。希望どおりにならなかったときも呼ばれる
    ...                                # 使った日数の累計は、ここで加算する
```

- 希望が1つなら、その値になる。日数を増やすこともできる
- 希望が複数なら、`since` が最も早い希望の値になる。残りの希望は、その値より短いときだけ適用する
- `since` は、その希望の原因になった出来事が始まった時刻（`time.time()`）。`since` の無い希望は、順序が最後になる。辞書の代わりに日数だけを返してもよい
- 例外を送出したときと、日数を数値に変換できないときは、`WARN` をログに書いて、その希望を無視する
- ゲームが 0 以下の日数を渡した呼び出しでは、`days_wish` を呼ばない
- 日数が変わったときと、希望が複数あったときは、決定の結果を、希望を出した MOD のログに1行で書く（`days: 90 -> 14 (307_… decided 14; 314_… wanted 30)`）

`since` で比較するのは、先に始まった出来事が、その日数の経過を起こしたとみなせるため。
エリア移動の到着処理は別スレッドで実行されることがあり、呼び出しの入れ子からは、どちらが先に始まったかを判定できない。

### 日数が進む前後に処理をする

`durations.on_days(owner, ctx, before=fn, after=fn)` を使う（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）。
`before` は日数を決める前、`after` は `orig` の後に呼ばれる。
`after` では、`call.granted`（`orig` に渡した日数）と `call.moved`（ゲーム内の日付が進んだ日数）を参照できる。

### 完了後にエリアを移動する依頼

依頼の完了後にプレイヤーを別のエリアへ移動させる MOD では、その移動で日数が進む。
依頼の完了後に日数を進める MOD が、二重に日数を進めないように、移動させる MOD は移動の有無を返す関数を登録し、日数を進める MOD はその結果を問い合わせる。

| 関数 | 使う MOD |
|---|---|
| `durations.declare_quest_travel(owner, fn)` | 移動させる MOD。`fn(app, quest_id)` は、移動するかを真偽値で返す |
| `durations.quest_travels(app, quest_id)` | 日数を進める MOD。依頼の完了処理の前（`QuestEndManager.execute` の前）に呼ぶ |

### 旅の記録の日数の修正

ゲームが移動の記録（`life_log` の `<旅の記録>`）に書く日数は定数で、実際に進んだ日数と一致しない。
共通フックが設置されていれば、エリア移動の後に `durations.correct_travel_records(app)` が自動で呼ばれて文を修正するので、MOD 側の処理は不要（VERIFICATION.md [§3.126](../verification/3.126.md)）。

表示言語が日本語以外なら、その言語の文に修正する（英語なら `5 months` / `20 days`）。
文の書式は `TRAVEL_RECORD_FORMS`、訳は `i18n.game_patterns` と `i18n.game_translations`（[§5.17](i18n.md)）から取得する。
表に対応する書式が無い言語（繁体字など）の文は変更しない。

計測用の MOD（200番台）のラッパーは共通フックの外側に付くので、変更前の日数を記録できる。

## 3.3.53 経過日数を日付の文にする（`dates`）

ゲームが持つのは経過日数だけで、年の始まり・月の日数・書式は `345_` の設定にある。
記録の日付などを表示する MOD は、この関数で年月日の文を取得する。

```python
dates.provide(owner, ctx, fn)       # 暦を持つ MOD が apply() の中で。fn(app, 経過日数) -> 日付の文 / None
dates.text(app, 472)                # 日付の文。暦を持つ MOD が無ければ None
```

- 戻り値の文は `Date:` のような見出しを含まない
- None のときの表示（日数のまま表示するなど）は、呼び出す側が決める
- 複数の登録があれば、新しいものから順に呼び、最初に得られた空でない文を返す
- `fn` が例外を送出したときは、その登録が無いものとして処理を続ける

検査は `test_companions_dates.py`（登録）と `test_date_display.py`（`345_` の文）。

## 5.6 ゲーム内の日付（`ui.game_day`）

```python
day = ui.game_day(app)      # 取得できなければ None
```

日付は世界に1つで（`world.days_elapsed`。GAME.md [§2.16](../game/world-save.md#216-セーブ)）、進める関数は `InstantaleApp.elapse_days`。
引数には、`app` のほかに `World` のインスタンスも渡せる。
`World.__init__` のフックの中では、`app.world` がまだ無いので、`World` のインスタンスを渡す。
ロードの途中で `app.world` が無いときは、`world_dict["world_data"]` から取得する。

世界を組み立てる前（`loads` の `before`）は、`app.world` が前の世界のままになっている。
読み込むセーブの日付は、セーブの辞書を渡して `ui.save_day(call.save_data)` で取得する。
自分のファイルに日付つきの記録を持つ MOD は、この日付より後の記録を外す（以前の日付のセーブが読み込まれた場合）。
