# 適用・再適用・解除

ローダは1つのプロセスの中で `apply(ctx)` を複数回呼ぶ。

| 目的 | 書き方 | 節 |
|---|---|---|
| まだ import されていない対象をフックする | `ctx.wrap` / `ctx.patch` を通常どおり書く。対象が現れるまでローダが待つ | §3.4 |
| `apply()` の中でモジュールの関数や定数を使う | `patch.await_module(…)`。戻り値が None なら `return` する | §3.4 |
| 副作用のある初期化を1回だけ実行する | `ctx.on_ready(…)` | §3.6 |
| 監視処理やスレッドを動かし続ける | キーに世代を含め、`ctx.superseded()` が `True` になったら終了する | §3.6.1 |
| 注入し直しをまたいで値を保持する | `state.process_store(…)` | [§5.4](state.md) |

## 3.4 まだ存在しない対象を待つ（保留と再適用）

ゲームは `llama_cpp_runtime_completion` と `scripts.llm.llm_manager` を最初の LLM リクエストまで import しない。
そこでローダは、まだ存在しない対象へのフックを保留し、対象が現れたら `boot()` を再実行して、すべての MOD を適用し直す。
`apply()` は再適用のたびに呼ばれるので、何回実行しても結果が同じになるように書く。

| 状況 | 動作 |
|---|---|
| モジュールが未 import、または import の実行途中 | `required` の値に関わらず保留する（ログは `defer wrap ...`） |
| `__main__` に、対象を定義するクラスがまだ無い | `required` の値に関わらず保留する。`__main__` の構築が完了した後（`InstantaleApp` のインスタンスがある）は `required` に従う |
| 上のどちらでもなく、属性が無い | `required` に従う。原因は対象の指定の誤りかゲームの更新なので、待たない |

### `apply()` の中でモジュールの内容を使う

```python
functions = patch.await_module("scripts.functions", "get_npc_employ_price")
if functions is None:
    return          # import されたらローダが再適用する
```

| 関数 | 戻り値 |
|---|---|
| `patch.await_module(名前, *必要な属性)` | 必要な属性がそろっていればモジュール。未 import か、import の実行途中で必要な属性が無ければ、保留に追加して None。import が完了していて属性が無いときは、モジュールを返す |
| `patch.still_loading(名前)` | import の実行途中なら `True`。属性が無いときの処理を MOD が決める前に呼ぶ |

- `sys.modules` を自分で確認して `return` しない。保留として登録されず、その起動中に一度も適用されないことがある
- `__main__` のクラスも同じ関数で待てる（`patch.await_module("__main__", "FreeInputStart")`）
- 画像生成の方式によって定義されない関数は、`still_loading` が `False` で、かつ属性が無いときだけ、フックを省略する（`144_`）。存在しない対象をフックすると、ゲームが更新された可能性を示す警告が GUI に出る

### 待機の間隔と上限

保留中の対象がある間、監視スレッドが5秒ごとに、対象が現れたかを確認する。
再適用は8回まで、待機は1時間まで。

| レジストリの種類 | 意味 | GUI の表示 |
|---|---|---|
| `deferred` | 監視スレッドが待っている | 「注入の途中（残り N 件）」 |
| `on_demand` | 対象のモジュールが、画面を開いたときに初めて import される。期限なしで待つ | デバッグモードのときだけ件数 |
| `skipped` | 待機をやめた。理由は detail に記録される（`not used with openai` / `gave up after 3600s`） | デバッグモードのときだけ件数 |

- クラウドの LLM を使っていると判明した時点で（`llm.is_cloud_runtime()`）、ローカル専用の対象の保留を `skipped` へ移す。ゲームは、選択されたプロバイダの送信モジュールだけを import する（GAME.md [§2.12](../game/llm.md)）
- `is_cloud_runtime()` は `is_local_runtime()` の否定ではない。最初の LLM リクエストまでは、どちらも False を返す
- `on_demand` に分類するのは、ローダの `ON_DEMAND_MODULES` に列挙したモジュール。現在は世界の一括生成の `scripts.hud.hud_world_bulk` と `scripts.world_bulk_backend`
- 再適用の上限に達したら、残りの保留は `on_demand` も含めて `skipped` へ移す

### 設計の理由

| 実装 | 理由 |
|---|---|
| import の実行途中か（`__spec__._initializing`）を別に判定する | import は、`sys.modules` に登録してからモジュールの本体を実行する。その間は、モジュールがあるのに関数が無い |
| `__main__` を別に判定する | 起動スクリプトなので `__spec__` が無い。クラスを上から順に定義するので、早い時点で注入すると `World` もまだ無い |
| モジュールは `patch.pending_modules` で、定義元のクラスは `patch.owners_ready`（`resolve()` が成功するか）で判定する | `__main__` は最初から `sys.modules` にある。import の実行途中のモジュールを準備完了とみなすと、再適用の回数の上限を無駄に消費する |
| `on_demand` を分ける（`patch_registry.mark_on_demand`） | 分けないと、正常な起動が途中で止まったように表示される。また、`DEFERRED_TIMEOUT`（1時間）の後に画面を開いたとき、フックが適用されない |

## 3.5 注入し直してもラッパーが重複しない（世代管理）

`boot()` のたびに世代の ID を割り当て、対象にフックを適用するときに、ほかの世代のラッパーだけを解除する。
同じ `boot()` の中で、後の MOD が重ねたラッパーは残る。
MOD の側で必要な処理は無い。

| ログ | 意味 |
|---|---|
| `boot #N gen=xxxxxxxx` | この `boot()` の世代の ID |
| `replacing a previous patch layer on ...` | 前の注入のラッパーを解除した（正常な動作）。同じ `boot()` の中で重ねたときは出ない |
| `dropped N layer(s) left by earlier injections: ...` | 今回適用されなかった MOD（OFF・非表示・`apply()` の失敗）の、前の世代のラッパーを解除した |
| `replaced N patch layer(s) left by the earlier boot(s) of this injection` | 再適用で置き換えた、同じ注入の前の `boot()` のラッパーの数 |
| `N line(s) same as an earlier boot of this injection were not repeated` | 前の `boot()` と同じ内容なので、再適用で省略したログの行数（INFO だけ）。ERROR・WARN・UNRESOLVED・`defer` は毎回書く |
| `skip wrap ... from a superseded boot` | 古い世代の `ctx` が遅れてフックを設置しようとしたので、設置しなかった |

- 注入のたびに、ローダ本体・MOD の入口・MOD の中のモジュール（`from . import panel` で import するもの）を読み込み直す
- OFF にした MOD の登録（期間・日数・値段など。[§3.3.2](durations.md#332-ゲームが決めている期間durations)〜[§3.3.4](prices.md#334-宿代prices-の-inn_room)。左下のボタンは [§3.3.15](hud.md#3315-画面左下の一覧hudicons)）は、適用の終わりに解除される
- 保存の共通フック（`modnpc` / `modfacility` / `prices`）は、使う MOD をすべて OFF にしても残る。解除すると、世界に追加した NPC や施設が、次の保存でセーブに書き込まれる

| 実装 | 理由 |
|---|---|
| 適用の終わりに `patch.drop_stale_layers` を呼ぶ | 再適用で古いラッパーが解除されるのは、今の世代が同じ対象にフックを適用したときだけ |
| 前の世代の保存の共通フックを、MOD の適用の前に設置し直す（`_keep_save_gates`） | 別の MOD が `save_game` をフックすると、前の世代のラッパーがまとめて解除され、共通フックも解除される。適用の後に設置し直すと、共通フックの無い時間が約1秒生じる |
| 共通フックには、ログを MOD のログ関数へ転送する関数を渡す（`patch.gate_writer` / `patch.note_gate_writer`） | ローダが設置し直した共通フックの行も、MOD のログに出る |
| `boot()` と `unload()` を、`sys` に保持したロックで排他制御する | 2つの `boot()` が並行して世代とレジストリを上書きし合うと、フックが二重に適用される |
| `ctx.wrap` / `ctx.patch` は、`ctx` を作った `boot()` の世代を渡す | 遅れて実行された古い `apply()` のラッパーに今の世代の ID を付けると、次の `boot()` がそのラッパーを解除できない（VERIFICATION.md [§3.65](../verification/3.65.md)）。世代を渡さない `patch.reapply` は、今の世代で適用する |

## 3.6 1回だけの初期化（`ctx.on_ready`）

ファイルの整理・状態の初期化・スレッドの起動のような副作用のある処理を、1つのプロセスで1回だけ実行する。
`apply()` に直接書くと、注入し直しと再適用のたびに実行される。

```python
def apply(ctx):
    @ctx.wrap("...")            # フックは apply() の中で適用する
    def hook(orig, *a, **kw):
        return orig(*a, **kw)

    ctx.on_ready(lambda: sweep_orphan_tracks(ctx))   # 整理は1回だけ実行する
```

| 項目 | 動作 |
|---|---|
| スレッドと時点 | メインスレッド（Kivy の `Clock`）で、すべての MOD の適用が終わってから実行する。`Clock` の無い環境では、予約せずに直接呼ぶ |
| `delay=` | 実行を遅らせる秒数（既定 0） |
| `key=` | 実行済みかを判定するキー。既定は「MOD 名 + 関数名」 |
| 例外 | 捕捉してログに書く |
| 戻り値 | キューに入れたら `True`。同じキーが実行済みか、同じ世代でキューに入っていれば `False` |
| `force=True` | 実行済みの記録を無視してキューに入れる。開発用なので、配布する MOD では使わない |
| `reset_once("300_")` | ローダの側で実行済みの記録を消す。開発用。すでに発生した副作用は元に戻らない |

実行済みの記録と予約は `sys` に保持し、キューに入れた時点で記録する。
実行前に次の `boot()` が始まると、実行されるのは新しい世代がキューに入れた処理だけで、入れ直されなかった古い予約は記録ごと削除される。
そのときのログは `was still waiting from an earlier boot; queued again` と `from an earlier boot skipped`。

### 3.6.1 監視とスレッドの書き方

注入し直すたびに新しいコードへ入れ替えたい監視処理は、キーに世代を含めて起動し、`ctx.superseded()` で古い世代の処理を終了させる。
どちらか片方だけでは入れ替わらない。

```python
def apply(ctx):
    def start_poll():
        def poll(_dt):
            if ctx.superseded():
                return False                # 新しい boot() があったので、Clock の予約を終了する
            ...
            return True
        Clock.schedule_interval(poll, 1.0)

    ctx.on_ready(start_poll,                # キーに世代を含める（含めないと、2回目以降はキューに入らない）
                 key="213_probe_npc_memory:poll:{}".format(ctx.generation))
```

- 自前のスレッドは、`while not ctx.superseded():` のループで処理を繰り返す
- 既定のキーのままだと、古い世代の監視処理が動き続ける。`Clock` の予約は `revert_all()` でも取り消せない。`force=True` は古い監視処理を止めないので、二重に動作する
- 終了の判定を、`__main__` や `sys` のフラグで自作しない。`ctx.superseded()` は、次の `boot()` と、注入し直しでローダが読み込み直されたことの両方を検出する
- 世代をまたいで使うワーカー（[§5.5](jobs.md#55-バックグラウンドのワーカーinstantale_modloaderjobs)）には、この判定を入れない。処理中のジョブが失われる

#### 再適用中の登録の引き継ぎ

再適用には数秒かかる。
その間、まだ `apply()` が呼ばれていない MOD が連携 API に登録した関数は、1つ前の世代のものが呼ばれ続ける。
呼ばないと、再適用の途中で発生したロードが、その MOD では処理されない（VERIFICATION.md [§3.144](../verification/3.144.md)）。

- モジュールの変数だけに保持した状態は、新しい世代に引き継がれない。ロードの結果をメモリに保持する MOD は、`loads.on(..., catch_up=True)` で取得し直す
- `ctx.wrap` で直接フックした関数は引き継がれず、その MOD の `apply()` が呼ばれるまでフックが無い状態になる
- 登録し直すと、その時点で新しい関数に置き換わる。登録し直さなかった登録元の関数は、適用の終わりから呼ばれなくなる
- 引き継ぐのは、適用が完了した1つ前の世代だけ。手動で注入し直してローダが読み込み直されたときは引き継がない

連携 API を実装するときは、登録された関数を呼ぶ前に、`instantale_modloader` の次の関数で確認する。

| 関数 | `True` を返す条件 | 用途 |
|---|---|---|
| `current(ctx)` | 今の世代の `ctx`（`ctx.superseded()` の逆） | フックや監視処理を設置するかの判断 |
| `graced(ctx)` | 再適用中の、1つ前の世代の `ctx` | 登録を並べる順序の決定 |
| `alive(ctx)` | 上のどちらか | 登録された関数を呼ぶ前の確認 |

登録の順序で結果が決まる API では、引き継いだ登録を、まだ `apply()` が呼ばれていない MOD の側に並べる（`window_entries` / `graced_last` / `gates.Gate.entries` / `choices.providers`）。

## 3.7 どの MOD がどこをフックしたか（レジストリ）

同じ対象に複数の MOD のフックを重ねられるので、どの MOD がどの対象にフックを適用したかをローダが記録する（`patch_registry.py`）。

### 3.7.1 `boot()` の最後に出る報告

```text
patches: 881 applied on 397 target(s) by 106 mod(s)
overlapping targets (171):
  __main__:AreaMoveCofirmation.update_button_display <- 314_area_move_custom, 307_area_move_dungeon, 217_probe_area_move
  ...
deferred (9): waiting for the module to be imported
  <待っているモジュール>: <件数> hook(s) <- <MOD>, ...
UNRESOLVED (1): target not found in the running build
  __main__:BattlePhaseManager.enemy_turn_separate <- 334_colosseum_custom (attribute not found)
```

| 節 | 意味 | 対処 |
|---|---|---|
| `overlapping targets` | 2つ以上の MOD が同じ対象にフックを適用した | 正常な場合も多い。[§3.2.2](load-order.md#322-同梱-mod-の番号帯) の番号帯の順序と照合する |
| `deferred` | モジュールが未 import。対象ごとの行は、`defer wrap <対象> (<MOD>; <理由>)` として先に出ている | 対処は不要。ローダが待つ（§3.4） |
| `UNRESOLVED` | モジュールはあるが、対象が無い。`required=True` で例外になったときも記録される | 最初にゲームの更新を確認し、`out/recon/` で現在の名前を調べる。recon のバージョンが同じなら、対象の指定の誤り（関数の中で定義された関数、打ち間違い） |

### 3.7.2 プロセスの中から問い合わせる

```python
instantale_modloader.patches()      # {対象: [MOD, ...]}
instantale_modloader.mod_patches()  # {MOD: [対象, ...]}（逆引き）
instantale_modloader.conflicts()    # 2つ以上の MOD がフックした対象だけ
instantale_modloader.status()       # 上のすべてを含む辞書
```

`apply()` の中では `ctx.patches()` を使う（含まれるのは、自分より前に適用された MOD の分だけ）。

| `status()` のキー | 内容 |
|---|---|
| `["mods"]` | MOD ごとの結果。`ok` / `no-entry` / `load-error` / `apply-error` / `no-apply` / `api-too-new` / `api-too-old` |
| `["manifests"]` / `["settings"]` / `["problems"]` / `["api"]` | `mod.json` の内容 / 適用されている設定値 / 宣言と実際の構成の不一致 / ローダ API の番号（[§3.9](api-contract.md)） |
| `["patches"]` | `by_target` / `by_mod` / `conflicts` / `deferred` / `unresolved` / `counts` / `gates` |

`by_target` と `by_mod` に含まれるのは、`ctx.wrap` などで対象を直接フックした MOD だけ。
連携 API の共通フック（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）に処理を登録した MOD は、`gates` に含まれる。
ゲームの更新で影響を受ける MOD を調べるときは、両方を参照する。

```python
status()["patches"]["gates"]
# {"__main__:InstantaleApp.elapse_days": {"durations.days": ["316_...", "317_...", ...]}, ...}
```

- 値は、登録時に渡された登録元（`owner`）の名前のリスト（登録の古い順）。フォルダ名か `<フォルダ名>:<用途>` の形式なので、MOD ごとに集計するときは `:` より前の部分を使う。ローダのモジュールの登録元は `(durations)` のような名前
- 含まれる API: `loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving` / `battles` / `shopping` / `stays` / `talks` / `hud` / `twin_windows` / `items`
- 含まれない API: `choices` / `prices` / `abilities` / `llm.on_request` など、独自の登録表を持つもの
- `patch_registry.format_report()` は、`boot()` の最後に出る報告の行のリストを返す

### 3.7.3 `out/status.json`

ローダは `boot()` の最後に、`status()` の内容をこのファイルに書き出す。
GUI はこのファイルを読み、注入の成否とは別に、MOD ごとの成否を表示する。
ファイルなので、ゲームの終了後も参照できる。

- 再適用のたびに上書きされるので、内容は常に最新の `boot()` のもの。過去の内容は保存しない
- `apply()` の終了後にフックを設置する MOD は、設置できた時点で `ctx.refresh_status()` を呼ぶ（`001_crash_recorder`）。`apply()` の中では呼ばない

## 3.10 パッチを解除する（`unload`）

```powershell
python tools/injector.py --unload      # GUI なら「MOD を外す」
```

ゲームを終了せずにパッチを解除する。
不具合の原因が MOD かどうかを切り分けるときに使う。

解除しても、完全には元の状態に戻らない。
残るのは、`on_ready` の処理で発生した副作用、MOD がゲームの状態に書き込んだ値、MOD が起動したスレッドと `Clock` の予約。
MOD なしのゲームの動作を確認するときは、ゲームを再起動し、注入しない。

1. MOD の NPC と施設を世界から取り除く（`modnpc.purge` / `modfacility.purge`）。残すと、次の保存でセーブに書き込まれる
2. 属性と、`from x import y` で複製された束縛を元の値に戻す（[§4.1](architecture.md#41-フックが適用される呼び出し適用されない呼び出し)）。元の値の記録は `sys` にあるので、ローダが読み込み直されていても戻せる
3. 期間・日数・値段など（[§3.3.2](durations.md#332-ゲームが決めている期間durations)〜[§3.3.4](prices.md#334-宿代prices-の-inn_room)）の登録をすべて削除する

1 と 2 は、メインスレッドで続けて実行する。
別スレッドから世界の辞書を書き換えると、メインスレッドがその辞書を反復している途中に変更が起きることがある（[§6.2](../TECH.md#62-ゲームの画面と選択肢)）。
メインスレッドが別の処理を実行している間は待機し、10秒ごとに、メインスレッドが実行中の関数をログに書く。
メインループが停止しているか、5分待っても実行が始まらなければ、何も解除せずに中止し、`bootstrap.log` に失敗を記録する。
