# ロード・日数・保存のイベント

## 3.3.21 ゲームのイベントの前後に処理を追加する（`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving`）

多くの MOD が前後に処理を追加する関数は、ローダだけがフックする。
MOD は、前後で実行する処理だけを `apply()` の中で登録する。
MOD がこれらの関数を直接フックすると、`check_mods.py` が指摘する。

```python
loads.on(owner, ctx, (loads.LOAD, loads.NEW_GAME), after=fn)        # ロードと新規開始の後
loads.on(owner, ctx, (loads.WORLD,), before=fn, after=fn)           # 世界の構築の前後（call.save_data）
loads.on(owner, ctx, (loads.TITLE,), after=fn)                      # タイトルへ戻った後
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,))               # ロードの後、キャラクターがそろってから1回
durations.on_days(owner, ctx, before=fn, after=fn)                  # 日数が進む前後（call.granted / call.moved）
arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)             # 施設に到着した後
arrivals.on(owner, ctx, (arrivals.AREA,), before=fn, after=fn, always=True)   # エリア間の移動の実行の前後
arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), before=fn)          # エリア間の移動を準備する前後
quest_ends.on(owner, ctx, before=fn, after=fn)                      # 依頼が終了する前後（call.quest_id / call.quest）
quest_ends.on_retire(owner, ctx, before=fn, after=fn)               # 依頼を放棄する前後（call の属性は同じ）
saving.on(owner, ctx, before=fn, after=fn, always=True)             # ゲームの保存の前後
```

### 種類

| 種類 | ローダがフックする関数 | 補足 |
|---|---|---|
| `loads.LOAD` / `NEW_GAME` / `WORLD` | `InstantaleApp.load_game_new` / `start_game` / `World.__init__` | `loads.KINDS` はこの3つ |
| `loads.TITLE` | `InstantaleApp.return_to_title` | 周回をまたいで保持した値を破棄するのに使う。これを含めたすべての種類は `loads.ALL_KINDS` |
| 日数 | `InstantaleApp.elapse_days` | `before` は進む日数を決める前、`after` は日数が進んだ後に呼ばれる（[§3.3.3](durations.md#333-日数の経過とその前後の処理)） |
| `arrivals.FACILITY` | `MovePhaseManager.move_phase` | 到着の番号（[§3.3.7](arrivals.md#337-会話を開始する-mod-の選択arrivalsoffer)）は、`before` の時点でも `after` の時点でも加算済み |
| `arrivals.AREA` | `AreaMoveManager.execute` | `call.target_area_id` / `call.mode` も参照できる |
| `arrivals.AREA_SETUP` | `AreaMoveManager.__init__` | 移動先のエリアの id（`call.target_area_id`）と移動手段（`call.mode`。`walk` など）。どちらも文字列か None。前後の処理の外では `arrivals.move_of(manager)` で取得する。すべての種類は `arrivals.ALL_KINDS` |
| `quest_ends.on` | `QuestEndManager.execute` | 終了する依頼のデータは `orig` の中で消去されるので、ローダが `orig` の前に取得して渡す |
| `quest_ends.on_retire` | `QuestRetireManager.execute` | 依頼の終了とは別の登録。両方を処理するなら両方に登録する。`call.kind` は `"quest_retire"` |
| `saving.on` | `InstantaleApp.save_game` | 用途は2つ。保存の間だけ、MOD が変更した値を元の値に戻す。保存が成功したら、MOD 自身のデータを書く。`WorldStore.hold` で保持している内容（[§5.4](state.md)）は、登録が無くてもローダがここで書く |

登録を解除する関数は、`loads.off(owner)`・`arrivals.off(owner)`（どちらも既定ではすべての種類）・`quest_ends.off_retire(owner)`。
放棄の登録元の一覧は `quest_ends.retire_owners()` で取得できる。

### 前後の処理に共通の規則

この節の規則は、[§3.3.33](battle.md#3333-戦闘のイベントのフックbattles) から [§3.3.40](items.md) までの、同じ仕組みの API（`battles`・`shopping`・`stays`・`talks`・`hud`・`twin_windows`・`items`）にも適用される。
`status_text`（[§3.3.38](hud.md#3338-能力値の欄の書き換えstatus_text)）だけは形式が異なり、文字列を書き換える関数を `order` の順に適用する。

処理は `fn(call)` の形式で呼ばれる。

| `call` の属性 | 内容 |
|---|---|
| `call.app` / `call.obj` | 実行中の app / フックした関数の `self` |
| `call.args` | フックした関数の引数。書き換えても `orig` には渡らない |
| `call.result` / `call.error` | `orig` の戻り値 / `orig` が送出した例外（`after` で参照する） |
| `call.memo` | 同じ登録元の `before` の戻り値。`before` から `after` へ値を渡すのに使う |
| `call.kind` / `call.label` | 種類 / フックした関数の名前（ログ用） |

| 引数 | 呼ばれる時点 | 順序 |
|---|---|---|
| `before` | `orig` の前 | 登録の新しい順 |
| `after` | `orig` が値を返した後。`always=True` なら、例外が発生したときも | 登録の古い順 |
| `enter` | すべての `before` の後、`orig` の直前 | 登録の古い順 |
| `leave` | `orig` の直後、どの `after` よりも前。例外が発生したときも。`call.memo` は `enter` の戻り値 | 登録の新しい順 |

- 登録は、登録元（`owner`）ごとに1つ。登録し直すと置き換わる。登録時の `ctx` が無効になった（`ctx.superseded()`）処理は、再適用中に引き継いでいる間を除いて呼ばない
- 前後の処理では、引数も戻り値も変更できない。変更するには用途ごとの API を使う（日数は `claim_days`、値段は `prices`、依頼の生成は `quest_generation`（[§3.3.30](quests.md#3330-依頼の生成への指示の追加と難易度の差し替えquest_generation)）、本文は `text_filters`（[§3.3.31](llm.md#3331-本文の1行の書き換えtext_filters)））
- 前後の処理で発生した例外はログに記録される。ほかの MOD の処理と `orig` は実行される
- `orig` の実行中だけゲームの値を変更するには、`enter` / `leave` を使う。`after` で元に戻すと、先に適用された MOD の `after` が、変更されたままの値を参照する
- `enter` / `leave` を受け取るのは、`arrivals.on`・`battles.on`・`stays.on`・`talks.on`・`items.on` だけ
- `orig` を呼ばない、複数回呼ぶ、または引数を書き換える MOD は、この仕組みでは実装できないので、対象の関数を直接フックする
- 会話の相手の `profile` に文を追加するには、会話の関数をフックせず、`modnpc` の `notes` を使う（[§5.7](modnpc.md)）

### ロードの後、キャラクターがそろってから1回呼ぶ（`loads.on_settled`）

ロードの直後は、キャラクターの一覧（`world.characters`）がまだそろっていないことがある。
キャラクターと MOD の保存データを照合する処理は、`loads.on` の `after` ではなく `loads.on_settled` で登録する。

```python
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,), write=write, catch_up=False)   # apply() の中で
fn(call)    # call.app / call.kind（LOAD か NEW_GAME）/ call.label == "settled"
loads.off_settled(owner)
```

- ロードの後、選択肢が再構築される時点でキャラクターがそろっていれば（`choices.ready` が `True` で、キャラクターが2人以上）、再構築の前に1回呼ぶ
- `fn` はワーカースレッドから呼ばれることがある。必要なロックは MOD が取得する
- `choices.provide` の後に登録すると、その MOD の `refresh` より先に呼ばれる。前に登録すると、後に呼ばれる
- ロードの途中で注入し直しても、キャラクターがそろった後に1回呼ばれる
- 同じ登録元で、`loads.on` と `loads.on_settled` の両方に登録してよい

### 注入より前に完了したロードを処理する（`catch_up=True`）

起動直後は、ローダがフックを設置する前に世界のロードが完了することがある。
`loads.on(..., catch_up=True)` で登録すると、1秒後（`loads.CATCH_UP_DELAY`。メインスレッド）に確認する。
世界がロードされていて、登録後にフックを通ったロードが無ければ、`after` を1回呼ぶ。

- `call.label` は `"inject"`。`before` は呼ばない
- `after` が必要で、種類に `LOAD` か `NEW_GAME` を含める必要がある。条件を満たさなければ `ValueError` になる
- Kivy の無い環境（ゲームの外でのテスト）では、何もしない
- `on_settled` の `catch_up=True` は、登録の時点で世界がロードされていれば、キャラクターがそろった時点で呼ぶ

### 検査

- `check_mods.py` は、probe（200番台）以外の MOD が対象の関数を直接フックしていると note を出力し、代わりに使う API を示す（CI の `--strict` では失敗になる）。対象の一覧は `GATE_TARGETS` の表
- 前後の処理では実装できないために MOD が直接フックしている対象（`QuestEndManager.execute`、`InstantaleApp.add_text` など）は、この表に含めていない
- モックの `ctx` を作り直して `apply()` を再実行するテストでは、`apply()` の前に `gates.reset_all()` を呼ぶ。ローダのラッパーは1つの世代に1つなので、呼ばないと2回目の `ctx` にラッパーが付かない

この節のテストは `test_gates.py`・`test_quest_ends.py`・`test_saving.py`。

### ラッパーの位置

ローダを変更する開発者向け。
共通モジュールは `gates.py`。

| 位置 | API | 理由 |
|---|---|---|
| すべての MOD の適用の後に、最も外側に設置する | `quest_ends`・`saving`・`quest_generation`（[§3.3.30](quests.md#3330-依頼の生成への指示の追加と難易度の差し替えquest_generation)）・`text_filters`（[§3.3.31](llm.md#3331-本文の1行の書き換えtext_filters)）・`shopping`（[§3.3.34](shops.md#3334-店での売買の開始と商品の陳列shopping)）・`items`（[§3.3.40](items.md)）・`arrivals.opening`（[§3.3.41](arrivals.md#3341-mod-が開始する会話の第一声arrivalsopening)）・`llm.on_request`（[§3.3.42](llm.md#3342-リクエストの書き換えllmon_request)）・`choices` の一覧の種類（[§3.3.14](choices.md)） | MOD の適用の途中で設置すると、後から適用した MOD のラッパーと、ローダ自身の保存のフックより内側になる。保存の間だけ値を戻す処理が、`modnpc` の書き出しより後に実行される |
| 最初に登録した MOD の適用の時点で設置する | `loads`・`arrivals.on`・`durations.on_days`・`battles`（[§3.3.33](battle.md#3333-戦闘のイベントのフックbattles)）・`stays`（[§3.3.35](shops.md#3335-宿泊の開始休養終了stays)）・`talks`（[§3.3.36](talk.md#3336-会話のイベントの前後に処理を追加するtalks)）・`hud`（[§3.3.37](hud.md#3337-hud-の再描画後の処理hud)）・`status_text`（[§3.3.38](hud.md#3338-能力値の欄の書き換えstatus_text)）・`twin_windows`（[§3.3.39](panels.md#3339-2列の持ち物の画面twin_windows)） | 同じ関数を直接フックしている MOD との、ラッパーの重なりの順序を保つ。詳しくは各節 |

最も外側のラッパーを設置するのは、`gates.defer_outermost` と `_install_outer_windows`。
MOD の適用中に `on` / `install` を呼んでも、その時点ではラッパーを設置しない。

`before` と `after` の順序は、MOD がそれぞれ直接フックしたときのラッパーの重なり（後から適用した MOD ほど外側）と同じになる。

## 3.3.20 セーブにしか無い施設やキャラクターを参照できるようにする（`save_lookup`）

ゲームは、売買・キャラクターの詳細の生成・闘技場の試合で、施設やキャラクターを `app.world_dict` から取得する（VERIFICATION.md [§3.106](../verification/3.106.md)）。
セーブエディタで追加した施設やキャラクターは `app.save_data_dict` にしか無く、取得すると `KeyError` になる。
`save_lookup` は、その処理の間だけ `app.world_dict` をセーブ側の辞書に差し替える。
差し替えを使うのは `146_`（既定ではオフ）で、ほかの MOD は `covered` で、その処理が修正されているかを確認する。

```python
save_lookup.install(ctx, write)               # 保存の保護フックを設置する。apply() の中で
save_lookup.cover(owner, ctx, site, targets)  # 処理 site を修正していることを登録する。targets はその処理のフックの対象
with save_lookup.redirected(app, why, write): # この間だけ app.world_dict がセーブ側の辞書になる
    orig(...)
save_lookup.covered(site)                     # 修正している登録元 / None
save_lookup.in_world(app, *keys)              # 元の app.world_dict をキーの並びでたどれるか。True / False / None（辞書を取得できない）
```

`site` は `"shopping"` / `"npc_detail"` / `"colosseum"`。

- 差し替えるのは、`in_world` が False を返す対象だけにする。`app.world_dict` にある対象では、ゲームが品揃えや詳細を `world_data.json` にも書く
- 差し替える前に `covered` を確認する。保存の保護フックが無いまま差し替えると、主人公の進行状況が `world_data.json` に書き込まれる
- 修正されている処理に限って選択肢を表示する MOD（`340_` など）も、`covered` を確認する

| 実装 | 理由 |
|---|---|
| 差し替えの間に、`world_data*` へセーブ側の辞書が書き込まれるときは、元の `app.world_dict` の辞書に置き換えて書く | 差し替えはすべてのスレッドに影響し、その間に保存が実行されることがある |
| フックする名前は `save_world_json:write_obfuscated_json_file` | `scripts.save_codec` の名前は、起動直後の再適用で上書きされ、ラッパーが失われる |
| 差し替えの入れ子の深さを数え、最後の1つが終了したときに元に戻す。その間に `app.world_dict` が別の辞書に置き換わっていたら、元に戻さない | 並行する処理や、途中で実行されたロードの結果を壊さない |
| `in_world` は、差し替えの間も元の `app.world_dict` を参照する | セーブ側を参照すると、常に `True` を返すことになる |
| `covered` は呼ばれるたびに、`targets` と保存の保護フックがすべて適用されているかを `ctx.patches()` で確認する | `required=False` のラッパーは、適用できなくてもエラーにならない |

この節のテストは `test_save_only_entities.py`。
