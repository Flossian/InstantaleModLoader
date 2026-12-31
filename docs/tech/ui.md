# 画面と会話の共通モジュール

選択肢にボタンを追加するだけなら、このモジュールではなく [§3.3.14](choices.md) の `choices` を使う。

## 5.1 画面と会話の共通モジュール（`ui`）

`Screen` のメソッドとして画面を変更する関数と、`ui.` から直接呼び出す関数がある。

| 目的 | 見出し（§5.1.3） |
|---|---|
| ボタン、フェーズ、待機表示、会話の終了 | 「画面の変更」 |
| 現在の選択肢、会話の相手、現在の画面の種類 | 「選択肢と画面の参照」 |
| 次のフレームでの実行 | 「メインスレッドでの実行」 |
| エリア・施設・依頼・世界の概要 | 「エリアと施設」「依頼と世界」 |
| 所持金・保存・通貨の表記 | 「所持金と保存」「通貨の表記」 |
| 戦闘中・会話中かの判定 | 「処理中かの判定」 |
| 手配度・能力値・名前・パーティ | 「キャラクター」「パーティ」 |
| MOD が追加するウィジェット、文字列の寸法 | 「HUD に追加するボタン」「ウィジェットの検索」など |

### 5.1.1 `Screen` の作成

`Screen` は `apply()` の中で1つ作成し、クロージャで保持する。

```python
from instantale_modloader import ui

MARK = "mod_my_action"        # モジュール直下で定義する（他の MOD と別の文字列にする）

def apply(ctx):
    write  = ctx.logger("my_mod.log")
    screen = ui.Screen(ctx, write, tag="my mod", mark=MARK)
```

| 引数 | 渡す値 |
|---|---|
| `ctx` | `apply()` が受け取った値をそのまま渡す |
| `write` | この MOD のログ関数（`ctx.log` とは分ける。[§3.11.2](files.md#3112-ログ)） |
| `tag` | ログと例外の記録の先頭に付ける名前 |
| `mark` | MOD が作るボタンの辞書に追加するマークのキー |

`Screen(mark=...)` はボタン辞書のキー、`button(mark=...)` はその値になる。

```python
entry = screen.button("依頼を受ける", mark="offer")
# → {'text': '依頼を受ける', 'spec': PhaseSpec(...), 'mod_my_action': 'offer'}
screen.mark_of(entry)        # 'offer'（この Screen のボタンでなければ None）
```

- `mark` は `ui.MARK_PREFIX`（`mod_`）で始める。マークを失って残ったボタンを取り除く `prune_stale` が、ほかの MOD のボタンをこの接頭辞で判別し、除去の対象から外す
- `mark` は MOD ごとに別の文字列にする。同じ文字列だと、相手の MOD がこの MOD のボタンの押下を先に処理する。重複は `tools/check_mods.py` がエラーとして報告する。意図して共有するなら `mod.json` の `"shares"` に書く（[§3.2.3](shared-code.md)）

### 5.1.2 ボタンの表示と押下の処理

`app` は `apply()` の時点ではまだ存在しない。
フックの `self` を使うか、`ui.find_app()` で取得する。

```python
    # 1. ボタンを作る。cls_name を省略すると、押しても何も起きない JustSetButtonToNormalPhase が付く
    entry = screen.button("依頼を受ける", mark="offer")

    # 2. 選択肢を差し替えて描画する。Clock 経由なので、次のフレームにメインスレッドで実行される
    screen.apply_buttons(app, [entry, cancel], "confirm")

    # 3. 押されたボタンは、文字列ではなくマークで判別する
    @ctx.wrap("__main__:InstantaleApp.on_button_press", safe=True)
    def on_button_press(orig, self, *args, **kwargs):
        index  = args[0] if args else None
        action = screen.mark_of(ui.pressed_entry(self, index))
        if action is None:
            return orig(self, *args, **kwargs)   # この MOD のボタンでなければ元の関数を呼ぶ
        # 4. MOD のフェーズを開始するなら start_phase を使う（PhaseSpec には含めない）
        screen.start_phase(self, MyPhase(self), "依頼を受ける")
        return None
```

- 押されたボタンを文字列で判別しない。同じ文字列のゲームのボタンにも一致する
- 画面を操作する処理は、`screen.schedule` か `apply_buttons` で実行する
- Clock が呼び出すコールバックから例外が送出されると、ゲームのプロセスが異常終了する。Clock に直接登録するコールバックでは、処理を `screen.guarded(fn)` で呼び出す（例外をログに記録し、None を返す）

### 5.1.3 用途別の一覧

表の関数は、`Screen` のメソッドを除き、`ui.` を付けて呼び出す。

#### 画面の変更

`Screen` のメソッドは、ゲームのメインスレッドから呼び出す。
バックグラウンドスレッド（[§5.5](jobs.md#55-バックグラウンドのワーカーinstantale_modloaderjobs)）からは、`screen.schedule(fn)` を経由して呼び出す。
どのスレッドからでも直接呼び出せるのは、`apply_buttons` と `busy_on` / `busy_off` だけ。

```python
entry = screen.button("依頼を受ける", mark="offer")    # 押しても何も起きない既存の spec を持たせる
screen.apply_buttons(app, [entry, cancel], "confirm")   # 次のフレームで差し替えて描画する
screen.start_phase(app, MyPhase(app), "依頼を受ける")   # process_choice で開始する
screen.run_phase(app, "依頼を受ける", accept, quest_id, acting=(state, "busy"))   # 処理の関数だけを渡す
screen.end_conversation(app, end_entry, follow_up, end_text="<行動: …>")
screen.when_idle(app, then, cancel_if=..., proceed_on_timeout=True)
screen.busy_on(app) / screen.busy_off(app, restore=False)   # 「…」の待機表示
```

| 関数 | 動作 |
|---|---|
| `apply_buttons(app, entries, tag)` | 選択肢を差し替えて描画する。`entries` が None なら現在の選択肢を再描画する |
| `start_phase(app, phase, choice_text)` | `execute(choice_text)` を持つ MOD のフェーズを開始する |
| `run_phase(app, choice_text, fn, …)` | フェーズのクラスを定義せずに、関数を同じ経路で実行する（下の表） |
| `end_conversation(app, end_entry, follow_up, end_text=…, on_abort=…)` | 画面の「会話を終了する」ボタンの引数で会話を終了し、終了後に `follow_up` を呼び出す。終了できなければ `on_abort(理由)` を呼び出す。MOD が実行中フラグを `True` にしている場合は、`on_abort` の中で `False` に戻す |
| `when_idle(app, then, …)` | 本文の表示処理・選択肢の無効化・ウィンドウの表示がすべて終わるのを待って `then` を呼び出す。`cancel_if` が理由を返すと取り消す |
| `busy_on(app)` / `busy_off(app, restore=True)` | LLM の応答を待つ間の「…」を表示する / 解除する。直後に別の画面を表示するなら `restore=False` |
| `busy_leave(app)` | 待つ間に別のセーブデータが開かれた（`state.other_save`）ときの解除。開いた先の選択肢を描き直し、自由入力が無効なら送信ボタンも無効のままにする |
| `say(app, text)` | 本文に1行追加する |
| `refresh(app)` / `paint(app, texts)` | 選択肢を再構築する / HUD に描画する。通常は `apply_buttons` が両方を呼び出す |
| `paint_party(app)` | 仲間欄を再描画する。パーティのメンバーを増減したら、最後に呼び出す |

- `busy_on` は、ゲーム自身の `execute` の中で、ゲームが待機表示の点を出した後には呼び出さない。`busy_off` の後も選択肢が無効のまま残る。ゲームが点を出す前に待機するフックでは呼び出す（VERIFICATION.md [§3.114](../verification/3.114.md)）
- フェーズが終了した直後に `process_choice` で次のフェーズを開始すると、前のフェーズの選択肢が遅れて描画される（GAME.md [§2.2](../game/ui.md#22-選択肢ボタン)）。`ui.choices_painted(app)` が `True` になるまで、フレームごとに確認して待つ
- ログの `hud not found` は、HUD を取得できず選択肢を描画できなかったことを示す。HUD の構成が変わった可能性がある

`run_phase(app, choice_text, fn, *args, label=None, acting=None, busy_off_on_error=False, on_error=None)`:

| 引数・戻り値 | 内容 |
|---|---|
| `fn(app, *args)` | ゲームの別スレッドで呼び出される。`choice_text` が必要なら `args` に含める |
| `label` | ログに出す名前。省略すると `fn` の名前 |
| `acting=(dict, キー)` | `fn` の実行中だけ `dict[キー] = True` にする。連打を無視する判定は、押下のハンドラに書く |
| `busy_off_on_error` | `True` なら、例外が発生したときに待機表示を解除する |
| `on_error(app)` | 例外が発生したときに呼び出される |
| 戻り値 | `process_choice` に渡せたら `True` |

`fn` の例外はゲームへ送出されず、ログに記録される。
`process_choice` が例外を送出したときは `fn` をその場で呼び出し、`acting`・`busy_off_on_error`・`on_error` は適用されない。

#### 選択肢と画面の参照

| 関数・定数 | 戻り値 |
|---|---|
| `find_app()` / `find_hud(app)` | 実行中の app / HUD |
| `cls_of(名前)` | ゲーム本体（`__main__`）のクラス |
| `pressed_entry(app, index)` | 押されたボタン。ページ送りなら None |
| `spec_cls_name(entry)` / `spec_args(entry)` | ボタンの spec のクラス名 / 引数 |
| `find_spec_button(buttons, クラス名)` | そのクラス名の spec を持つボタン |
| `area_move_options(buttons)` | エリア移動の確認画面のボタンと引数の組 `[(entry, [target_area_id, mode]), ...]`。無ければ `[]` |
| `conversation_partner(buttons)` | 会話の相手の id と「会話を終了する」ボタンの組。会話の画面でなければ `(None, None)` |
| `guard_encounter(buttons)` | 衛兵に見つかった画面の「抵抗する！」のボタン。ほかの画面なら None |
| `screen.back_button_index(buttons)` | ゲームの「やめる」の添字。MOD のボタンは対象にしない |
| `is_facility_screen(buttons)` | 施設の選択肢の画面か（施設から出るボタン `MOVE_PHASE_CLS` を含むか） |
| `battle_on_screen(app)` | 表示中のボタンが戦闘のものか。ロード直後に戦闘が再開されたかの判定に使う |
| `in_battle(app)` | 戦闘中か。`battle_on_screen` に加えて、戦闘のフラグが立っていて敵が居るときも真。敵の居ないまま残ったフラグは数えない |
| `choice_key(choices, "売買する")` | 施設の `choices` のキーのうち、原文またはゲームの訳に一致するもの（英語の世界では `Trade` など）。無ければ None |
| `choices_painted(app)` | 現在の選択肢の HUD への描画が完了しているか。取得できなければ `True` |
| `painted_texts(texts)` | 選択肢の文字列を、ゲームが HUD に描画する文字列（ゲームの訳を適用したもの）に変換した一覧 |
| `screen_name(app=None)` | 現在の画面の名前。取得できなければ None |
| `on_character_create(app=None)` | キャラクター作成画面か（`CHARACTER_CREATE_SCREEN`） |
| `right_panel_left_open(app)` / `fold_right_panel(app)` | 右の欄が不要になった後も表示されたままか / 右の欄を閉じる。`choices`（[§3.3.14](choices.md)）が呼び出す |
| `SAFE_CLS` | 押しても何も起きない spec のクラス名 |

- 英語の世界では、施設の `choices` のキーもゲームの訳になる。施設を選択肢で判別するときは、原文のキーを直接検索せず `choice_key` を使う（検索する順は [§5.17](i18n.md)）
- キャラクター作成画面かどうかは、フラグに保持せず、必要になった時点で `on_character_create` を呼び出して判定する。この画面の「戻る」はタイトルへ戻る処理を通らず（GAME.md [§2.35](../game/world-generation.md#235-キャラクターの作成と画像プロンプトの前置き)）、MOD を再適用したときにもフラグが失われる

#### メインスレッドでの実行

ボタンを表示しない MOD は `ui.scheduler` を使う。

```python
schedule = ui.scheduler(ctx, "text expand")
schedule(fn) / schedule(fn, delay=0.5)
```

- `fn` の例外はローダのログに記録される。`ui.window_watcher`（ウィンドウの大きさの変化を監視する）のコールバックも同じ
- Kivy が無い環境（検査）では、その場で実行する

#### エリアと施設

| 関数・定数 | 戻り値 |
|---|---|
| `current_area(app)` / `world_areas(app)` | 主人公がいるエリア / 実行時のエリアの辞書（id → `Area`） |
| `nodes_of(area)` / `facilities_of(node)` | エリアの区画の一覧 / 区画の施設の辞書（id → 施設） |
| `area_name(app, エリア, fallback="", limit=40)` | エリアの名前。取得できなければ `fallback`。`limit=None` なら切り詰めない |
| `area_size(app, エリア)` | 規模（`village` / `town` / `city` など）の小文字。取得できなければ None。実行時の `Area.size` は取得できない（GAME.md [§2.7](../game/world-save.md#27-世界のデータ構造)）ので、この関数を使う |
| `current_facility(app)` | 主人公がいる施設。無ければ None |
| `find_facility(area, id)` / `find_guild(area)` | 施設とその区画の組 / ギルドとその区画の組。無ければ `(None, None)` |
| `facility_name(app, facility)` / `facility_type_of(facility)` | 名前 / 種別（ギルドは `GUILD_FACILITY_TYPE`） |
| `facility_owner(app, facility=None)` | 施設の所有者 `(id, キャラクター)`。キャラクターを取得できなければ `(id, None)`、所有者がいなければ `(None, None)` |

- `area_name` / `area_size` のエリアには、オブジェクト・セーブの dict・id のどれも渡せる
- `facility_owner` の施設にも、オブジェクト・dict・id のどれも渡せる。省略すると主人公がいる施設になる

#### 依頼と世界

| 関数・定数 | 動作 |
|---|---|
| `quest_ids(app)` / `quest_of(app, id)` | 依頼の id の一覧 / 依頼 |
| `story_quest_of(app, id)` | ストーリークエスト。街の依頼とは別の辞書にあり、id が街の依頼と重複する |
| `current_quest_id(app)` | 進行中の依頼の id。依頼中でなければ None |
| `quest_value(quest, 名前, default)` | 依頼の項目を1つ取得する |
| `quest_status(quest)` | `config['status']`。取得できなければ None。値は `QUEST_COMPLETED` / `QUEST_INCOMPLETE` |
| `quest_stores(app)` | 依頼の2つの格納先（`app.world.quests` とセーブ） |
| `set_quest_value(app, id, 名前, 値, on_error=…)` | 両方の格納先に書き込む。書き込めた格納先の数を返す |
| `remove_quest(app, id, with_area=True)` | 依頼を世界から削除する。削除した格納先の名前の一覧を返す |
| `id_sort_key` | id を数値の順に並べる `sorted` のキー。文字列のままだと `"10" < "9"` になる |
| `world_overview(app, limit=None)` | 世界の概要の文。無ければ空文字列 |

- 再ロードの後も残す値は `set_quest_value` で書き込む。現在のプレイ中だけ使う値は `app.world.quests` にだけ書き込む。`world_dict` には書き込まない（GAME.md [§2.9.1](../game/quest.md#291-データの置き場所)）
- `remove_quest` は、進行中の依頼を削除しない。ダンジョンのエリアも削除するが、ほかの依頼が参照しているエリアは残す。保存は行わないので、呼び出し側の次の保存で反映される
- `world_overview` は、`limit` を渡さなければ切り詰めない。ゲームのプロンプトにも全文が含まれる

#### 所持金と保存

| 関数 | 動作 |
|---|---|
| `gold_of(app)` / `money(値)` | 所持金 / 3桁区切りの文字列 |
| `set_gold(app, 値, on_error=…, refresh=False)` | 所持金を書き込む。新しい額を返し、書き込めなければ None |
| `add_gold(app, 増減, on_error=…, refresh=False)` | 所持金に加算する。戻り値は `set_gold` と同じ |
| `refresh_status(app, later=False)` | 画面左の所持金・年齢・日付を再描画する。`later=True` なら必ず次のフレームで描画する |
| `saver(ctx, write, tag)` | ゲームの `save_game` を短い待ち時間の後に1回呼び出す関数を返す |

- 支払いと受け取りには `refresh=True` を渡す。省略すると、画面の所持金が古い額のまま残る
- 後でゲーム自身が代金を差し引く場合に、その前に行う調整（運賃や宿代の差額）には渡さない。途中の額が一時的に表示される

所持金を変更し、`state/` の記録も更新するなら、差し引き → 記録 → 保存の順に処理する。

```python
save_soon = ui.saver(ctx, write, "real estate")   # apply() の中で1つ作る
if ui.add_gold(app, -price, on_error=...) is None:
    return False                                  # 所持金に書き込めなければ、保存データにも書き込まない
bucket["contracts"].append(record); worlds.save(key)
save_soon(app, "sign")                            # 短い待ち時間の後に、ゲーム自身の save_game を1回呼ぶ
```

- 記録はすぐにファイルへ書き込まれるが、所持金がセーブに書き込まれるのは次の保存のとき（GAME.md [§2.16](../game/world-save.md#216-セーブ)）。保存の前にゲームが異常終了すると、購入の記録だけが残り、代金は支払われていない状態になる
- 日数を進める処理の中で所持金を変更したなら、`Screen.when_idle` で処理の完了を待ってから `save_soon` を呼び出す。移動や宿泊の途中の状態を保存しないため

#### 通貨の表記

表記を決める MOD は `130_` だけで、ほかの MOD は決まった表記を参照する（GAME.md [§2.29](../game/language.md)）。

| 関数・定数 | 動作 |
|---|---|
| `rewrite_coins(text)` | 文の中の元の表記を現在の表記に置換する。MOD が生成した文は、画面に表示する直前にこの関数で変換する |
| `fill_template(template, **values)` | 設定の書式文字列に値を埋め込み、`rewrite_coins` を適用する。`values` に無い名前はそのまま残す。通貨を含まない書式には `frames.safe_format`（[§5.2](frames.md)）を使う |
| `parse_coin(text)` | ラベルから額を取得する。元の `G` と現在の表記の両方に対応する |
| `currency_names()` | 現在の `(長い形, 短い形)` |
| `set_currency(長い形, 短い形)` | 表記を設定し、確定した組を返す。新しい表記が元の表記を含む指定（`金ゴールド`）は、変換のたびに文字列が伸びるので採用しない |
| `COIN_LONG` / `COIN_SHORT` | 元の表記（`ゴールド` / `G`） |

#### 処理中かの判定

| 関数・定数 | 戻り値 |
|---|---|
| `busy_flags(app, flags=None, on_quest=False)` | 処理中を示すフラグ（`BUSY_FLAGS`。戦闘中・会話中など）のうち、`True` であるものの名前の一覧。空ならどの処理中でもない。`on_quest=True` なら、依頼中に `ON_QUEST` を追加する |
| `battle_flags(app)` | 戦闘のフラグ（`BATTLE_FLAGS`）のうち、`True` であるものの名前の一覧 |
| `busy_signals(app)` | 画面が操作を受け付けない理由の一覧（`IDLE_SIGNALS`。本文の表示処理・選択肢の無効化・ウィンドウの表示） |
| `shown_windows(app)` | 画面に見えているウィンドウの名前の一覧（ゲームのウィンドウと、MOD や確認の画面の `ModalView`）。`is_popup_window_opened` は、MOD の画面では `True` にならず、ウィンドウが消えた後に `True` のまま残ることもあるので、見えているかどうかはこちらで判定する |

- `in_shopping` は `BUSY_FLAGS` に含まれない。店を出ても `False` に戻らず、セーブにも残る（GAME.md [§2.6](../game/ui.md#26-割り込みのタイミング)）。売買のウィンドウが開いているかは `busy_signals` で判定する
- 戦闘のフラグは、戦闘の終了後も `True` のまま残ることがある。戦闘中かを確実に判定するには、`app.current_enemy_dict` も確認する

#### キャラクター

| 関数・定数 | 戻り値 |
|---|---|
| `character_of(app, id)` | キャラクター |
| `character_name(app, id, fallback=…)` | 名前。取得できなければ `fallback`。省略すると id をそのまま返す（ログ向け） |
| `player_name(app, fallback="", limit=None)` | 主人公の名前。取得できなければ `fallback` |
| `ability_score(character, "dexterity")` | 補正なしの能力値。取得できなければ None。名前は `ABILITY_KEYS`。判定に使う値は、補正を加算した `abilities.score`（[§3.3.27](combat.md#3327-能力値の補正abilities)）で取得する |
| `area_history_of(character)` / `area_record(character, area_id)` | エリアごとの記録の辞書 / そのエリアの記録 |
| `visited_area_ids(app)` | 主人公が訪れたことのあるエリアの id（文字列）の集合。滞在の記録を取得できなければ None。記録や施設の有無では判定できない（訪れていないエリアにも記録があり、新しい世界では全部の街の施設が最初から作られている） |
| `lawfulness_of(記録)` / `lawfulness_by_area(character)` | 手配度 / `{エリアの id: 手配度}`。取得できないエリアは含めない |
| `set_lawfulness(記録, 値)` | 手配度を書き込む。手配度を取得できた記録にだけ使う。項目名は `LAWFULNESS_KEY` |

手配中とみなす手配度の値は、MOD ごとに決める。
複数の MOD で共通に使う基準は、連携 API の `wanted`（[§3.3.9](crime.md#339-手配の重さと追手wanted)）にある（手配度は GAME.md [§2.20](../game/crime.md)）。

`Portrait` は、会話の外で、ゲームの会話と同じ位置にキャラクターの立ち絵を表示する。

```python
portrait = ui.Portrait(store, later)     # store は sys に保存した辞書。later は引数の関数をメインスレッドで実行する関数
portrait.show(app, character_id)         # 表示したら True。ゲームに表示する関数が無ければ False
portrait.shown                           # 表示中の id。無ければ None
portrait.hide(app)                       # show で表示した立ち絵だけを消す。会話中は画面を変更しない
```

画像が存在するかと、会話中かは、呼び出す側で確認する。

#### パーティ

| 関数 | 動作 |
|---|---|
| `party_ids(app)` / `party_member_ids(app)` | 主人公を含む id の一覧 / 仲間だけの id の一覧 |
| `pick_store(app)` | `(取得元の名前, id の一覧)`。パーティの一覧の候補のうち、主人公を含むものを採用する |
| `party_stores(app)` / `store_ids(store)` | パーティの一覧の候補すべて / 候補に含まれる id |
| `drop_from_store(store, id)` | パーティの一覧の候補から、その id を取り除く |
| `element_id(value)` / `describe_stores(app)` | 要素の id / 候補ごとの内容を表す文字列（ログ用） |
| `put_back_party(app, [(id, キャラクター)])` | `app.party` に含まれないキャラクターを戻す。`(戻した id, 取得できなかった id)` を返す。主人公は先頭に入る |
| `return_escaped(app)` | 戦闘から逃げて `app.escaped_member_in_battle` に残っているキャラクターをすべて戻す。戻り値は `put_back_party` と同じ |
| `player_to_front(app)` | 主人公を `app.party` の先頭へ移す。移したら `True` |

パーティの一覧の仕組みは GAME.md [§2.8](../game/party.md)。

#### HUD に追加するボタン

| 関数・定数 | 動作 |
|---|---|
| `overlay_host(hud)` | MOD のウィジェットを追加する親ウィジェットを返す |
| `make_icon_button(text=, size=, square=, font_name=, pos_hint=)` | ボタンを1つ作る |
| `popup_button(text, template=None)` | アイテムの右クリックメニューと同じ外観のボタンを作る |
| `icon_strokes(icon, flipped)` | 共通のアイコンの線データ（`二重山形` / `山形` / `矢印` / `枠` / `さいころ`）。未定義の名前なら空 |
| `paint_icon(button, strokes, attr=, key=, width=, alpha=, log_exc=)` | アイコンを描画する。内容・位置・大きさが変わったときだけ再描画する |
| `show_widget(widget, visible)` | 表示・非表示を切り替える。非表示の間はタッチを受け取らず、下のウィジェットに渡す。`block_touch=True` なら、下のウィジェットにも渡さない |
| `clamp_into_window(widget)` | ウィンドウの範囲内に収まる位置へ移す。配置した後に必ず呼び出す |
| `upx(値)` / `window_size()` | ゲームの表示倍率を掛けた長さ / ウィンドウの大きさ |
| `CORNERS` / `AS_TEXT` | 隅の名前と `pos_hint` の対応表 / ボタンを文字で表示する設定の値 |

```python
host = ui.overlay_host(hud)     # 追加先の親ウィジェット。HUD 自身ではない
host.add_widget(widget)         # 既定では先頭に挿入され、最前面に描画される
setattr(widget, "_instantale_<mod>_<用途>", ...)   # 接頭辞は ui.MOD_WIDGET_PREFIX に合わせる
```

- HUD の直下に追加しない。「画面の最初の子」を取得するゲームの処理が別のウィジェットを取得し、アイテムの移動と装備が動作しなくなる（GAME.md [§2.3](../game/ui.md#23-選択肢を変える手順)）
- ウィジェットに追加する属性の名前は `MOD_WIDGET_PREFIX`（`_instantale_`）で始める。`added_by_a_mod(widget)` がこの接頭辞で判定する。ボタン辞書の `mod_` とは別の接頭辞
- 1つの MOD だけが使うアイコンは MOD のフォルダに配置し、ほかは `icon_strokes` を使う

#### タイトル画面の隅の1行

```python
ui.on_title_screen(ctx, decorate, key="<MOD のフォルダ名>")   # 表示中の画面と、後で構築される画面の両方に decorate(画面) を呼ぶ
ui.corner_label(screen, attr, text, corner="右上", order=0, font_size=14, alpha=0.55)
ui.remove_corner_label(screen, attr)   # 表示しない設定に変わったとき、追加済みの行を取り除く
```

- `on_title_screen` を使う。注入の時点でタイトル画面の構築は完了している（[§1.4](architecture.md#14-注入のタイミング)）ので、`__init__` のフックだけでは表示中の画面に反映されない
- `corner_label` は同じ隅の行を縦に並べる。`order` が小さいほど画面の端に近い（ローダのバージョン表示が 0）。同じ `attr` の行は置き換える
- `title_screens()` は表示中のタイトル画面の一覧、`font_from(screen)` はその画面の日本語フォントを返す。Kivy の既定のフォントには日本語のグリフが無い

#### ウィジェットの検索

| 関数・定数 | 動作 |
|---|---|
| `children_of(widget)` | 子の一覧のコピー。追加の新しい順 |
| `choice_area(app)` | 左右の選択肢の列の間にウィジェットを置くときの、追加先と範囲 `(追加先, 左, 右, 上端)`。取得できなければ None |
| `walk_widgets(root, max_depth=None, seen=None, oldest_first=False)` | 深さ優先で走査する。`oldest_first=True` なら古い子から走査する。同じ `seen` を渡すと、2つのツリーの重複部分を二重に返さない |
| `is_label(widget, needs=LABEL_ATTRS)` / `is_scroller(widget)` | ラベルか / スクロールする欄か。型では判別できない（GAME.md [§1.3](../game/recon.md#13-一覧に含まれないもの)） |
| `rect_of(widget)` / `same_rect(rect, target, slack, ratio)` | 矩形 / 2つの矩形が許容差の範囲で一致するか |
| `numbers(value, count)` / `close_enough(value, wanted)` | 数値のタプルに変換する / ほぼ等しいか |
| `reload_image(widget)` | 同じファイル名で上書きされた画像を再読み込みする。呼び出さないと、Kivy は古い画像を表示し続ける |

#### 文字列の寸法の測定

| 関数・定数 | 戻り値 |
|---|---|
| `text_height(label, text, width=None, *, font_size=None, line_height=None)` | レイアウト後の文字列の高さ（px） |
| `text_lines(label, text, width=None, *, font_size=None, line_height=None)` | `(行数, 1行の高さ)` |
| `LABEL_STYLE_KEYS` | ラベルからコピーする書式の属性名 |

- 表示中のラベルを変更せずに測定する。測定できなければ None
- 第1引数は、ラベルか、`LABEL_STYLE_KEYS` と `text_size` をキーに持つ dict
- `width` は折り返す幅。省略するとラベルの `text_size` の幅を使い、それも無ければ折り返さない
- 行数を画面のラベルから取得することはできない。ラベルは、枠に収まらない行を破棄する（GAME.md [§2.29](../game/language.md)）

#### 設計の理由

| 設計 | 理由 |
|---|---|
| `paint` は、文字列を HUD の `button_texts` に代入して HUD に描画させる | 直接描画すると `button_texts` が古いまま残り、所持品などの画面を閉じたときに前の文字列に戻る（VERIFICATION.md [§3.134](../verification/3.134.md)） |
| 描画する文字列にゲームの訳を適用する（`painted_texts`） | 適用しないと、英語表示でも `次` / `戻る` が日本語のまま表示される（VERIFICATION.md [§3.152](../verification/3.152.md)） |
| `start_phase` は、実行中の待機表示の点のアニメーションを止めてからフェーズを開始する | `process_choice` もアニメーションを開始するので、2つが並行して点の切り替わりが速くなる（GAME.md [§2.4](../game/ui.md#24-待機表示のアニメーション)） |
| `when_idle` は、`then` を呼び出す直前に状態をもう一度確認する | 待っている間もプレイヤーはボタンを押せる。売買のウィンドウを開いたまま会話が始まると、会話を閉じられなくなる |
| 真偽値を所持金や手配度として扱わない | Python では `True` が整数の 1 として扱われる |
