# 5.4 世界ごとの保存データ（`instantale_modloader.state`）

世界ごと、または主人公ごとに分けたデータを `state/` に保存する MOD が使う。
保存先のファイルはキーで決まり、ファイル名は `state.world_filename(key)` が返す。

| 保存する内容 | キー | 寿命 |
|---|---|---|
| 世界ごとの設定（BGM・通貨の単位） | `state.world_key(app)` | 主人公を作り直しても残る |
| セーブと同じ寿命のデータ（建物・契約・帳簿・評判） | `state.playthrough_key(app)`。`<世界名>×<主人公名>` | その主人公でプレイしている間だけ |

主人公が死ぬと、同じ世界で新しい主人公を作れる（GAME.md [§2.32](../game/world-save.md#232-主人公が死んだ後同じ世界で新しい主人公を作れる)）。
世界名だけのキーを使うと、前の主人公の建物や契約が新しい主人公に引き継がれる。

## `WorldStore`: 読み書き

```python
from instantale_modloader import state

worlds = state.WorldStore(ctx, "npc_profiles", order=ordered_bucket, write=write)

key, bucket = worlds.of(app)      # 現在の世界の (キー, 保存データ)
bucket[npc_id] = record           # 返る辞書は、コピーではなく保存データそのもの
worlds.save(key)                  # ファイルに書く（`order=` の関数が項目の順序を固定する）
```

| 引数 | 内容 |
|---|---|
| `dirname` | `state/` の下のフォルダ名。ほかの MOD と重複しない名前にする |
| `suffix` | 拡張子。既定は `".json"` |
| `own` | 既定は True。False はほかの MOD のデータの読み取り専用で、フォルダを作らず、`save()` は `ValueError` になる |
| `normalize` | ファイルを読んだ直後に1度適用する関数。`(データ, 変更したか)` を返す。変更があれば、ファイルに書き戻す（古い形式からの移行用） |
| `order` | ファイルに書く直前に適用する関数。項目の順序を固定する |
| `write` | MOD 自身のログ関数。ファイルに書けなかったときに1行出力する |

| メソッド | 動作 |
|---|---|
| `of(app)` | 現在の世界の `(world_key, データ)` を返す |
| `playthrough(app)` | 主人公ごとのキーを返す。`load` / `save` に渡す |
| `load(key, fresh=False)` | キーのデータを返す。1度読んだデータはキャッシュする。`fresh=True` では、ファイルが変更されていれば読み直す |
| `save(key)` | ファイルに書く。成否を返す |
| `hold(key)` | 次にゲームの保存が成功するまで、`save` の内容をファイルに書かずメモリに保持する（下の節） |
| `forget(key=None)` | キャッシュと、`hold` で保持している内容を破棄する。`key` を省略するとすべてのキーが対象 |
| `lock` | `RLock`。読み取り・変更・書き込みを1つのロックで保護するときに使う |
| `rebind(ctx)` | 使用する `ctx` を、今の世代のものに切り替える |

`WorldStore` のインスタンスを、`apply()` のたびに作り直さない。
作り直すとロックが別のオブジェクトになり、同じファイルが排他制御なしで書き換えられる。
`state.process_store` で `sys` に保持し、`apply()` のたびに `rebind` を呼ぶ。

`order` の関数は `state.ordered(record, keys)` を使って書く。
`state.ordered` は、項目を `keys` の順に並べた新しい辞書を返す。`keys` に無い項目は、元の順序のまま末尾に置く。

```python
RECORD_KEYS = ("name", "kind", "since", "notes")

def ordered_bucket(bucket):
    return {key: state.ordered(record, RECORD_KEYS) for key, record in bucket.items()}
```

### ほかの MOD のデータ

読み取るだけなら、`own=False` でインスタンスを作り、`load(key, fresh=True)` で読む。
データを追加するときは、ファイルを直接書かず、相手の MOD の `WorldStore` を取得して、そのメソッドを使う。
相手の MOD は読んだデータをキャッシュしていて、次の `save` でファイルを上書きするので、ファイルに直接書いた内容は失われる。

```python
owner = state.owner_of("npc_profiles")
if owner is not None:
    with owner.lock:
        owner.load(key)[npc_id] = record
        owner.save(key)
```

`owner_of` が None を返したら、相手の MOD はこのプロセスでデータを保持していないので、ファイルを直接書いてよい。

### 前のセーブデータに合わせて記録を外すとき（`hold`）

プレイヤーがセーブファイルを控えておき、前のものに置き換えることがある。
前のセーブデータを読み込んだときに、その日付より後の記録を外す MOD は、外した内容を `save` する前に `hold` を呼ぶ。
すぐにファイルへ書くと、保存せずに元のセーブデータへ戻しても、外した記録が戻らない。

```python
def on_load(call):
    worlds.forget()                 # 保持している内容もここで破棄される

def reconcile(app):
    key = worlds.playthrough(app)
    if drop_later_records(worlds.load(key), ui.game_day(app)):
        worlds.hold(key)
        worlds.save(key)            # ファイルに書かれるのは、次にゲームの保存が成功したとき
```

- ファイルに書く処理は、ローダが `save_game` のフックで行う。MOD は何も登録しない
- `hold` の後の `save` は、どこから呼んでもメモリに保持される。書き込みが済むと、`save` は元の動作に戻る
- ほかの MOD が `own=False` で読むと、ファイルではなく、保持されている内容が返る
- ロードのたびに `forget` を呼ぶ。呼ばないと、外した後の内容が次に読み込んだセーブデータに引き継がれる
- 前のセーブデータのまま1度でもゲームが保存すると、記録も前の時点の内容で上書きされる

## `process_store`: 注入し直しをまたいで値を保持する

ローダも MOD も注入のたびに読み込み直されるので、カウンタやワーカーは、`sys` の属性に格納した辞書で保持する（[§3.5](lifecycle.md#35-注入し直してもラッパーが重複しない世代管理)）。

```python
store = state.process_store("_instantale_my_mod", {"logged": 0, "seen": set(), "lock": threading.Lock()})
```

- 属性が無いか辞書でなければ、`defaults` から作る。辞書があれば、無いキーと、値の型が `defaults` と異なるキーだけを `defaults` の値で設定し、ほかのキーは残す
- 既定値が None のキーは、キーが無いときだけ設定する。既定値が 0 のキーに入っている `True` は残る
- 注入し直しでクラスが別のオブジェクトになっても、モジュール名と `__qualname__` が同じクラスのインスタンスは残す
- dict・list・set などの既定値は浅いコピーを格納するので、`defaults` をモジュールの定数にしても共有されない。ロックや `threading.local` は、コピーせずに格納する

## 主人公ごとのキー（世界×主人公）

```python
key = worlds.playthrough(app)                   # 通常
key = worlds.playthrough(app, save_data_dict)   # `World.__init__` の中
bucket = worlds.load(key)
```

`WorldStore` を使わないときは `state.playthrough_key(app)`、`World.__init__` の中では `state.playthrough_key_of_dict(save_data_dict)` を使う。
主人公の名前は `save_data_dict["player_data"]["name"]`、無ければ `app.player.name` から取得する。
どちらからも取得できなければ、キーは世界名だけになる。

- `World.__init__` の中では、`app` の辞書と `player` が前の主人公を指していることがある。引数の `save_data_dict` からキーを決め、世界の再構築が終わるまでそのキーを使う
- 建物や雇った NPC の id（`<エリア>-<番号>`）は、主人公が替わると重複する。登録表はプロセスに1つなので、ロードのたびに登録し直す。`modfacility` で新築するときは `spawn(fresh=True)` を使う
- セーブに保存されるオブジェクトをプロセスのメモリだけに保持するなら、`World.__init__` をフックし、同じ主人公のロードでも破棄する。残すと、セーブの後に入手したアイテムが重複する
- 同じ名前で主人公を作り直すと、キーも同じになる。前の主人公のデータは、ローダが退避する（下の節）

### 世界名だけのファイルからの移行

`playthrough` は、世界名だけのファイルが残っていれば、現在の主人公のデータとして移し、元のファイルを削除する（`adopt`）。
主人公ごとのファイルか世界名だけのファイルが1度見つかったキーは、同じプロセスの中では再び確認しない。
次の場合は移さない。

- 主人公ごとのファイルがすでにある
- 主人公の名前を取得できない
- その世界の別の主人公のデータが、`state\` のどこかにある（`state.other_playthroughs`）。世界名だけのファイルが誰のデータか判別できず、別の主人公のデータを引き継ぐより、空の状態で始めるほうが損失が小さい。見つけた主人公の名前を含む1行をログに書く

## 新しい主人公を始めたときの退避

ゲームのセーブは世界に1つで、新しい主人公を始めると作り直される。
そこでローダは `start_game` の中で、その世界の前の主人公のデータを `state/_retired/<世界>/<日時>/<元の相対パス>` へ移す（`state.retire_world`）。
データは削除しない。
既存のセーブをロードするとき（`load_game_new`）は、何も移さない（VERIFICATION.md [§3.129](../verification/3.129.md)）。

| 移すファイル | 条件 |
|---|---|
| 主人公ごとのファイル（`<世界>×<主人公>…`） | すべてのフォルダが対象。主人公の名前を問わない |
| 世界名だけのファイル（`<世界>` ＋ `.json` / `.jsonl` / `.cast.json` / `.reroll.json`） | `"state_lifetime"` で `"save"` と宣言したフォルダ（[§3.11](files.md)）と、ローダのデータのフォルダ（`state.LOADER_SAVE_DIRS`）だけ |

`WorldStore` のキャッシュは、ファイルを移した後にローダが破棄する。
次の MOD は、連携 API `loads.NEW_GAME`（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）の `before` で、`call.world` の世界のデータを自分で破棄する。

- 1つのファイルに、世界や主人公のキーごとのデータを保存する MOD（`301_` / `307_`）
- `WorldStore` 以外のメモリにもデータを保持する MOD（`122_` / `336_`）

| 関数 | 動作 |
|---|---|
| `state.key_in_world(key, world)` | キーがその世界のものかを返す |
| `state.retire_entries(state_dir, world, name, payload)` | 破棄するデータを、退避先のフォルダにファイルとして書く |

## 待機の間に別のセーブデータが読み込まれたかを確認する

LLM の応答や画面が空くのを待つ処理は、待機の前に `state.other_save(app)` を呼び、返された関数を待機の後で呼ぶ。
別のセーブデータが読み込まれたか、同じセーブデータが読み込み直されていれば理由の文字列、どちらでもなければ None を返す。
読み込み直しは、読み込みのたびに作り直される `app.world` の実体で判別する。
理由が返ったときは、記録も表示も行わずに処理を終える。
売買の開始（[§3.3.34](shops.md#3334-店での売買の開始と商品の陳列shopping)）と依頼の生成（[§3.3.30](quests.md#3330-依頼の生成への指示の追加と難易度の差し替えquest_generation)）では、ローダが同じ確認を行い、ゲームの処理を打ち切る。

```python
changed = state.other_save(app)
line = ask_llm()
if changed():
    return
```

## `WorldSettings`: ワールド個別の設定を適用する

設定画面の「ワールド個別設定」（[§3.12.1](settings.md#3121-設定の2段階化一括とワールド個別)）で保存した値を、その世界をプレイしている間だけ、一括設定の値より優先して適用する。

```python
def apply(ctx):
    settings = state.WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=write)

    def enabled(app):
        settings.refresh(app, globals())   # 現在の世界の値をモジュールの定数に設定する。変わったかを返す
        return bool(ENABLED)
```

| 引数 | 内容 |
|---|---|
| `dirname` | `state\` の下のフォルダ名。設定画面の `modtool.state_dirname(MOD_DIR)` と同じ値（番号を除いた MOD の名前） |
| `names` | 世界ごとに変更できる設定の名前 |
| `base` | 一括設定の値の辞書。通常は `globals()`。インスタンスを作るときに値をコピーするので、モジュールの直下ではなく `apply()` の中で作る |
| `write` | 使えない値を無視したときに、値ごとに1度だけ WARN を書く関数 |
| `aliases` | `{旧い名前: 新しい名前}`。旧い名前で保存された値も読む |
| `check` | `check(name, value, base) -> bool`。既定の型の検査の代わりに使う。真と評価される値を返せば、`value` をそのまま使う |
| `follow_file` | True（既定）なら、呼ばれるたびに、ファイルが変更されていれば読み直す。False なら、世界が変わったときだけ読む |

| メソッド | 戻り値 |
|---|---|
| `values(app)` | 現在の世界の `{名前: 値}`。すべての項目を含む |
| `value(app, name, default=None)` | 1項目の値。`names` に無い名前なら `default` |
| `overrides(app)` | 一括設定と異なる項目だけの辞書 |
| `refresh(app, target=None)` | 値を `target` に反映し、前回から変わっていれば True。`target` は辞書（`update` を呼ぶ）か関数（`target(values)` を呼ぶ）。None なら反映せず、変わったかだけを返す。初回と、世界が変わったときは必ず True |
| `forget()` | なし。キャッシュを破棄し、次の `refresh` で必ず反映させる |
| `record(world)` / `world(app)` | その世界のファイルの内容のコピー / 現在の世界のキー |

既定の型の検査（`WorldSettings.accept`）:

- 一括設定と型が同じ値だけを使う。bool は int として受け付けない
- int と float は相互に受け付け、一括設定の型に変換する。int の設定では、整数でない float・`nan`・`inf` を受け付けない
- `null` と型の合わない値は使わず、一括設定の値を使う。一括設定が None の項目では、どの値も受け付けない

`app` が None なら、一括設定の値を返す。

## ローダのモジュールのデータ（`SysWorldStore`）

`modnpc` や `modfacility` のように、主人公ごとのデータを `sys` に保持するモジュールが使う。

```python
_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)
_stores.bind(ctx, write)     # `install` が毎回呼ぶ。2回目以降は、同じ WorldStore の `ctx` を今の世代のものに切り替える
_stores.store()              # WorldStore。`bind` をまだ呼んでいなければ None
_stores.bucket(app)          # (周回のキー, 保存データ)。周回を特定できなければ (None, None)
state.jsonable(value)        # 保存データに含めてよい値か（JSON に変換できる値だけ True）
```

MOD が `World.__init__` を直接フックし、`orig` の後で `spawn` / `place` を呼ぶときは、`with modfacility.keyed(key):` と `with modnpc.keyed(key):` で囲む。
囲んでいる間は、`bucket` がそのキーを使う。
キーは引数の `save_data_dict` から決める（実装例は `331_` の `world_loaded`）。

## 設計の理由

| 実装 | 理由 |
|---|---|
| 新しい主人公を始めている間のキーには、作成画面の名前を使う（`state.new_game_player`） | `World.__init__` に渡されるセーブにはまだ名前が無く、`app.player` は前の主人公のまま。名前は `CharacterVM.to_dict` の戻り値から取得して保持する |
| 退避した主人公も `other_playthroughs` の結果に含める | 含めないと、退避の後に残った世界名だけのファイルが、新しい主人公へ移される |
| `<キー>.cast.json` / `<キー>.reroll.json` は、別の主人公のデータとみなさない | 同じ主人公の補助ファイルであるため |
| キーの後ろの部分は、`WorldStore` が使う `suffix` と照合する | 主人公の名前には `.` が入ることがあり、キーの前方一致だけで決めると `Al` が `Al.Bob` のファイルを自分の補助ファイルとみなす |
| `WorldSettings` は `state\` にフォルダを作らず、`owner_of` でも取得できない | 読み取り専用であるため |
