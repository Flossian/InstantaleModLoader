# 画面と選択肢

## 2.1 スレッド

`process_choice` はメインスレッドで呼ばれ、`execute` の実行を別スレッドに渡してすぐに返る。

- UI と pygame は Kivy の `Clock` のコールバックから操作する。`execute` の中から直接操作しない
- `Clock` のコールバックから `process_choice` を呼ぶと、ボタンを押したときと同じ経路で処理される。MOD がスレッドを作る必要は無い
- 長い処理は `execute` の中で同期的に完了させる。さらに別スレッドへ渡して `execute` から戻ると、ゲームは行動が終わったと判断して操作を再び受け付ける
- `process_choice` の前後で計測しても、処理の実行中は計測できない。`process_choice` は 2ms で返り、`execute` が終わるのは数秒後になる（VERIFICATION_LOG.md [§2.50](../verification/2.50.md)）

## 2.2 選択肢ボタン

```python
app.buttons = [{'text': '会話する', 'spec': PhaseSpec('DisplayTalkChoice', [])},
               {'text': '<NPC名>', 'spec': PhaseSpec('ConversationStartManager', ['73'])},
               {'text': '出る',     'spec': PhaseSpec('MovePhaseManager', ['20','134','7'])}]
app.to_display_buttons    # 表示中の文字列のリスト
app.display_button_map    # 表示位置 -> buttons の添字
app.choice_button_page    # ページ送りの現在ページ
app.refresh_choice_buttons(reset_page=True)
```

`PhaseSpec(cls_name, args)` はマネージャのインスタンスではなく、マネージャを生成するためのクラス名と引数を保持する。
ボタンが押されると、ゲームは `getattr(__main__, cls_name)(app, *args)` でインスタンスを生成し、ボタンの文字列とともに `app.process_choice(インスタンス, 文字列)` に渡す。

- 押されたボタンの添字は、`display_button_map` で `app.buttons` の添字に変換される。MOD では `ui.pressed_entry` が同じ変換をする
- 1ページは8枠。収まらないときは最後の枠が `次` になり、`display_button_map` のその枠には添字ではなく文字列 `'next'` が入る
- `display_button_map` の値が整数でない枠に対して、`ui.pressed_entry` は None を返す。変換前の添字で `buttons[7]` を参照すると、ページ送りの押下を MOD が誤って処理する（VERIFICATION.md [§3.50](../verification/3.50.md)）
- `app.function_correspond_to_input` は、現在の状態で自由入力を送信したときに実行される `PhaseSpec` 1個。名前と違って対応表ではない
- 2ページ目以降で、前のページに戻る枠に入る値は未確認

### MOD のボタン

MOD は連携 API `choices` に登録する（TECH.md [§3.3.14](../tech/choices.md)）。
MOD が自分でボタンを生成するときは、次の制約を守る。

| 制約 | 理由 |
| --- | --- |
| 自前のクラス名を `PhaseSpec` に書かない。副作用の無い既存クラス `JustSetButtonToNormalPhase` を使う | ボタンはセーブに書き込まれる（`PhaseSpec.to_dict()`）。MOD なしで起動すると、そのクラスを `__main__` から取得できない |
| 引数の値まで実測で確認した `PhaseSpec` だけを使う | 押した時点でゲーム側のコードが実行され、MOD の `try` / `except` では例外を捕捉できない。引数を1つ間違えると、例外でゲームが異常終了する |
| 自分のボタンは文字列ではなく、ボタンの辞書に追加した `mod_` で始まるキー（マーク）で識別する（`ui.MARK_PREFIX`） | 同じ文字列を持つゲームのボタンを誤って対象にしない |

### セーブに保存されるのは `text` と `spec` だけ

ボタンの辞書に追加したマークは、セーブに書き込まれない。
`app.buttons` に直接追加したボタンは、ロードするとマークの無い状態で復元され、押しても何も起きない無効なボタンとして残る。
`choices` に登録したボタンはセーブに書き込まれないので、この問題は起きない。

無効になって残ったボタンを MOD が自分で取り除くときは `ui.Screen.prune_stale(buttons, ラベル一覧)` を使う。
次の3つの条件をすべて満たすボタンだけを取り除く。

- 文字列が自分のラベルで始まる
- どの MOD のマークも無い（`ui.Screen.marked_by_a_mod`）。自分のマークが無いことだけを条件にすると、ほかの MOD が表示中のボタンまで取り除いてしまう
- `spec` のクラスが `JustSetButtonToNormalPhase`

ラベルには、ほかの MOD やゲームのボタンと重複しない文字列だけを渡す。

### 右の欄（`hud.right_button_layout`）

選択肢が左の4枠に収まらないと、右の欄が表示される。
戦闘の情報欄（`hud.top_info_layout_battle`）と同じ矩形なので、表示したまま戦闘に入ると敵の HP の表示に重なる。

- 右の欄の表示・非表示を切り替えるのは HUD の `update_button_texts`。HUD の `in_battle` が `True` の間は右の欄を変更しない
- HUD の `in_battle` は `app.in_battle` とは別の Kivy のプロパティ
- 戦闘に入るときは、前の画面の右の欄を非表示にするより先に HUD の `in_battle` が `True` になる。直前の選択肢が5つ以上だと、ゲームが開始した戦闘でも右の欄が表示されたまま残る
- 非表示にするには、HUD の `in_battle` を一時的に `False` にして `update_button_texts(app, 現在の選択肢)` を呼び、呼び出しの後に元の値へ戻す。`app.in_battle` を `False` にしても非表示にならない
- 非表示になっても、変わるのは欄の `opacity`（0 になる）だけで、中のボタン（`right_buttons`）は有効のまま残る

`choices` が選択肢の再構築のたびにこの方法で非表示にするので、MOD での対処は不要（VERIFICATION.md [§3.91](../verification/3.91.md)）。

### 続けて次のフェーズを開始するとき

フェーズの終わりの `refresh_choice_buttons` は、ワーカースレッドから呼ばれる。
選択肢が描画されるのは、その後のフレームになる。
`refresh_choice_buttons` の直後に `process_choice` を呼ぶと、遅れて実行された描画処理が前のフェーズの選択肢を描画し、右の欄も表示されたまま残る。
次のフェーズを開始する前に、`ui.choices_painted(app)` が `True` を返すまで待つ。

### 選択肢の再構築（`refresh_choice_buttons`）の呼び出し元

`refresh_choice_buttons` は、画面を構築するゲームの関数の内側から呼ばれることがある。
その関数をフックして `orig` の後で文字列を書き換える MOD では、書き換えより先に再構築が実行される。

| 状況 | 呼び出し元 | 影響 |
|---|---|---|
| エリア移動の手段を選ぶ画面 | `AreaMoveCofirmation.update_button_display` の中 | 再構築の前に実行する処理は、文字列を書き換えるラッパーの後処理（`orig` の後）より先に実行される |
| 施設に到着したとき | `MovePhaseManager.move_phase` の中 | `move_phase` のフックの後処理で決めた内容は、その回の再構築には反映されず、次の再構築で反映される |
| ロードで復元された画面 | ロードの後の再構築だけ | 画面を構築する関数は呼ばれず、文字列はセーブに保存された値のまま。保存の後に設定を変えていると、変更前の金額や日数が表示される |

MOD が書き換えた文字列から、元の値（運賃など）を読み取らない。
ロードの後は、MOD が書き換えた文字列が、ゲームが生成した文字列と区別の付かない状態で復元される。
値を読み取るのは、文字列がゲームの書式と一致するとき（`馬車(1000G)`）だけにする。

## 2.3 選択肢を変える手順

次の3点のどれかを欠くと、データは正しく更新されても画面の表示が変わらない。
どれも `ui.Screen.apply_buttons` / `paint` / `start_phase` に実装済みなので、MOD で再実装しない。

1. **`process_choice` を呼ぶ**。
   `app.buttons` を書き換えて `refresh_choice_buttons()` を呼んでも、表示は変わらない。
   `execute(choice_text)` だけを持つ自前のフェーズのクラスを作り、そのインスタンスを渡す（クラス名を `PhaseSpec` には書かない）
2. **ボタンの押下と同じ呼び出しの中で選択肢を差し替えない**。
   ゲームは押下の処理の中で選択肢を描画するので、その前に差し替えても変更前の内容に戻る。
   `Clock.schedule_once(..., 0)` で次のフレームに実行する
3. **描画は HUD の関数で行う**。
   `refresh_choice_buttons` は `to_display_buttons` と `display_button_map` を構築するだけで、描画は `InstanTaleHUD.update_button_texts` がする。
   `app.to_display_buttons` は Kivy のプロパティとして監視されていないので、書き換えても描画は実行されない。
   HUD は属性名ではなく `InstanTaleHUD` の型で検索する（`ui.find_hud`）

### ロードと選択肢の再構築

- ロードは `game_variables["buttons"]` の選択肢を復元するだけで、再構築しない。保存の時点で選択肢が空だった画面は、ロードしても空のままで操作できなくなる
- 主人公の現在位置を書き換える MOD は、その場所の選択肢も一緒に書き込む（TECH.md [§5.8](../tech/modfacility.md)）
- `refresh_choice_buttons` はロードの途中にも呼ばれる。この時点の `world.characters` は 0 人か、会話の相手がまだ登録されていない。パーティの一覧（`app.party`）も空
- 主人公の所持品と `world.quests` は、この時点で復元が完了している
- キャラクターや同行者の情報を条件に表示するボタンは、ロードの完了後の再構築で表示される。`choices` がこの再構築を実行する（TECH.md [§3.3.14](../tech/choices.md)）
- MOD のボタンを押しても、ゲームは保存を実行しない。`choices` の `on_press` が True を返すと、ローダが保存を呼び出す

### 仲間欄

`app.party` を書き換えただけでは、仲間欄の表示は変わらない。
`InstantaleApp.update_party_member(dt)` と `InstanTaleHUD.update_party_display(*args)` が描画する。
パーティのメンバーを増減させた MOD は、最後に `ui.Screen.paint_party` を呼ぶ。
別れの文を表示するときは、文の逐次表示が終わってから呼ぶ。

### 画面に表示されている内容の参照先

| 対象 | 参照先 |
| --- | --- |
| 選択肢の文字列 | 左の `hud.buttons[i].text`（`button_layout`）と右の `hud.right_buttons[i].text`（`right_button_layout`）。4枠ずつ。どの添字がどちらに表示されるかは未確認 |
| 自由入力の可否 | `hud.text_send_button.disabled` と `app.text_input_disabled`。選択肢だけの画面（服役・闘技場の申し込み）では、どちらも `True` になる。`process_choice` で会話を始めても戻らないので、MOD がその画面から会話を始めるときは、両方を戻してから始める |
| 本文（情景描写・LLM の応答） | `hud.text_display`（`kivy.uix.label.Label`） |

本文のラベルは `font_size=27`、`line_height=1.8`（Kivy の既定は 1.0）、`text_size=[1340.8, None]`（幅だけ固定）。
`hud.text_display.text` は `hud.display_text` と完全には一致せず、一方がもう一方の先頭または末尾を含む。
ラベルを文字列で検索するときに完全一致を条件にしない。

### 本文の逐次表示

`InstantaleApp.add_text_display(self, dt, context, index=-1)` が、1ティックに1文字ずつ本文に追加する（まれに2〜3文字）。

| 項目 | 値 |
| --- | --- |
| ティックの間隔 | `app.text_speed` 秒。設定の変更は即座に反映される |
| 日本語の既定値 | 0.07（`scripts.functions:get_default_text_speed_for_language`） |
| 丸め | フレームの境界（60fps で 16.7ms 刻み）。0.04 で約20文字/秒、0.08 で約12文字/秒 |
| 上限 | 1フレームに1文字。60文字/秒 |

ラベルの `line_height` や `text` を変えたら、`texture_update()` の後に `InstanTaleHUD.update_label_height()` を呼ぶ。
ラベルの高さはこの関数が計算する。

## 2.4 待機表示（「…」のアニメーション）

ゲームは長い処理の間、選択肢の枠に点を表示し、操作を受け付けない。
MOD は `ui.Screen.busy_on` / `busy_off` で同じ待機表示を出す。

| 要素 | 待機中の値 |
| --- | --- |
| `app.is_button_enabled` | `False` |
| `hud.buttons[i].text` | 全枠が `.` → `..` → `...`（約0.3秒ごと） |
| `hud.text_send_button.disabled` | `True`（`InstanTaleHUD.disable_text_send_button` / `enable_text_send_button`） |
| `app.text_input_disabled` | 変わらない。待機表示には使われない |
| `app.buttons` | 変わらない。表示だけが変わる |

点のアニメーションを進めるのは、ゲームの `display_button_load`。

```text
process_choice(...)                 is_button_enabled = False
display_button_load(dt)  Clock      点を1段階進めて to_display_buttons に書き込み、
    → update_ui → hud.update_button_texts   描画して、約0.3秒後の自分の呼び出しを Clock に登録する
    ...（0.3秒ごとに . → .. → ... ）
finish_button_load（ワーカースレッド） is_button_enabled = True → refresh_choice_buttons
display_button_load(dt)             is_button_enabled が True なので現在の一覧を描画し、次の呼び出しを登録しない（停止）
```

- 待機中に `display_button_load` を呼ぶと、呼んだ回数だけ `Clock` への登録が増えて並行して実行され、点が速く進む。`process_choice` も1つ登録する
- ゲーム自身も `scripts.functions.button_load` で、1回の待機中に複数の `display_button_load` を登録する。`152_` が1つに減らす（VERIFICATION.md [§3.88](../verification/3.88.md)）
- 点は `to_display_buttons` に書き込まれ、一覧を再構築するまで残る。次の表示は現在の文字列から決まる（点でない文字列の次は `.`）
- 待機の終了後も待機表示を続けるときは、ゲームが一覧を構築した直後（ワーカースレッド）に `is_button_enabled` を `False` にし、`to_display_buttons` を点の文字列にする
- `Clock` は、1回だけ実行するイベントを、コールバックを呼び出す前に `Clock.get_events()` の一覧から除く。`display_button_load` の実行中にこの一覧に含まれる `display_button_load` は、別に登録されたもの（Kivy 2.3.0）

`busy_on` は、`display_button_load` が `Clock` に登録されていないときに1回だけ呼び出す。
`start_phase` は、登録済みの `display_button_load` を解除してから次のフェーズを開始する。

### 画面の切り替わりを待機表示で隠す

会話を閉じると `ConversationEndManager` が `app.buttons_backup` の選択肢を復元するので、次の画面を開くまでの間、会話相手の一覧が一瞬表示される。
次の画面を開くまで待機表示を続けると、この一覧は表示されない。

```text
押下 → busy_on() → 会話を閉じる → in_conversation が False になるのを待つ
     → busy_off(restore=False) → 次の画面を開く
```

`restore=False` を渡すと、元の選択肢を再描画しない。

## 2.6 割り込みのタイミング

MOD の処理は、移動・依頼の終了・会話の終了の後処理が完了してから開始する。
`ui.Screen.when_idle` が `ui.IDLE_SIGNALS`（`is_adding_text` / `is_button_enabled` / `is_popup_window_opened`）を監視し、ゲームが操作を受け付ける状態になってからコールバックを呼ぶ。

- 移動は `MovePhaseManager.move_phase` が返った時点で完了している
- 情景描写（`llm_manager:narrator`）は `move_phase` の内側で呼ばれる。情景描写に文を追加するなら、`move_phase` のフックで `orig` を呼ぶ前に自前のフラグを設定する。`orig` が返った後に設定すると、反映されるのは次の移動になる
- 買い物のウィンドウが開いているかは `is_popup_window_opened` で判定する
- `is_popup_window_opened` は、MOD の画面と確認の画面（`ModalView`）では `True` にならない。ウィンドウが後処理を通らずに消えると `True` のまま残る（[§2.13.1](shops.md)）

### 背景の画像（`location_image`）

`game_variables["location_image"]` には、表示中の背景のフルパスが入る。
背景を変更する関数（`change_background_image_*`）がこの値を書き込み、その後 `update_ui` が HUD の `update_image_source` で描画する。

- ロードするとこの画像がそのまま表示される。主人公の現在位置を書き換える MOD は、画像のパスも一緒に書き換える（TECH.md [§5.8](../tech/modfacility.md)）
- 保存の間だけ書き換えて元に戻すと、保存のたびに背景が切り替わって見える
- ゲームの施設では、画像は現在位置と一致している。MOD の施設（`mod:` の id）に入っても、ゲームはこの値を更新しない（VERIFICATION.md [§3.61](../verification/3.61.md)）

### フラグを設定する処理と解除する処理

どれも `app` のインスタンス属性で、セーブの `game_variables` に保存され、ロードのとき `load_game_new` が復元する。
値が名前どおりの状態を表すとは限らないので、条件に使う前に次の表で確認する（VERIFICATION_LOG.md [§2.89](../verification/2.89.md)）。

| フラグ | 設定する処理 | 解除する処理 | 条件として参照するゲームの処理 |
|---|---|---|---|
| `in_shopping` | 「売買する」（`ShoppingStartManagerRemake.shopping_start_method_1`） | 無い。一度でも売買を開くと、店を出ても True のまま残る | 無い |
| `in_conversation` | 会話の開始（`ConversationStartManager.conversation_start_method_1`）。値は真偽値ではなく会話相手の id | `ConversationEndManager.finish_conversation`。会話から戦闘に入ると、戦闘の後にゲームが会話を終了する。雇った後は会話が続く | 会話の開始と終了・自由入力の開始・売買を閉じる処理・ロード・`update_ui` |
| `in_action_in_conversation` | 会話の「行動」（`toggle_to_action_in_conversation`）。この欄は大きさが 0 で、画面に表示されない | `finish_conversation` が毎回 False を書き込む | 無い |
| `in_free_input` | `FreeInputStart.method` | `FreeInputStart.end_process`（会話の中なら `end_process_in_conversation`）。自由入力から入った戦闘の間は解除されない | 無い |
| `in_battle` | `BattleStartManager.start_battle`。値は `'normal'` のような戦闘の種類の文字列 | `BattleEndInColosseum`・`BattleEndManager`・`BattleEndInFreeAction`。解除されない経路もある（[§2.10](battle.md)） | ロード時の BGM の選択と `update_ui` |
| `in_colosseum_battle` | `ColosseumMatchStart.method` | 勝利時は `BattleEndInColosseum`。撤退時は解除されず、`107_` が解除する | `BattlePhaseManager.check_battle_end` |
| `in_boss_battle` | 未確認（[§2.10](battle.md)） | 未確認 | 戦闘の外では無い |

- MOD は `in_shopping` を参照しない。`ui.BUSY_FLAGS` にも含まれず、参照すると `tools/check_mods.py` がエラーにする（TECH.md [§2.3](../tech/workflow.md#23-静的検査toolscheck_modspy)）。`True` のまま残ったフラグは `107_` が解除する
- セーブに書き込みたくない id を使う MOD は、`in_conversation` もクリーンアップする（TECH.md [§5.7](../tech/modnpc.md)）
- 逮捕で会話や自由入力が終わる経路での挙動は未確認（VERIFICATION.md [§3.86](../verification/3.86.md)）

## 2.34 画面左下のアイコンの列（`icon_button_layout`）

能力値の欄の下端に、ゲームのアイコンが4つ並ぶ。
MOD のアイコンはこのレイアウトに直接追加せず、ローダの一覧に登録する（TECH.md [§3.3.15](../tech/hud.md#3315-画面左下の一覧hudicons)）。

| 番号 | 画像（`Assets/images/icons/interface/`） | 開く画面 | `pos_hint` |
| --- | --- | --- | --- |
| 0 | `dark_icon_inventory.png`（袋） | 持ち物 | `{'x': 0.07, 'y': 0.03}` |
| 1 | `dark_icon_book.png`（本） | タイトルに戻るなどの設定 | `{'x': 0.30, 'y': 0.03}` |
| 2 | `dark_icon_scroll.png`（羊皮紙） | キャラ情報 | `{'x': 0.53, 'y': 0.03}` |
| 3 | `dark_icon_hammer.png`（ハンマー） | クラフト | `{'x': 0.76, 'y': 0.03}` |

- コンテナは `InstanTaleHUD.icon_button_layout`（FloatLayout、`size_hint` (1, 1)）。親は能力値の欄
- 位置は親に対する比率、大きさは 40×40 の固定値。ウィンドウの幅を狭めると間隔だけが狭くなる（幅 1980 で間隔 51px）
- ボタンのリストは `icon_buttons`。クラスは `scripts.hud.new_hud:HoverableButton(normal_image, hover_image, click_image, **kwargs)` で、画像の組は `icon_button_images` にもある
- 押下時のコールバックは `set_icon_button_callback(icon_index, callback)` で番号ごとに登録され、押すと `InstantaleApp.on_icon_btn_press(icon_index)` が呼ばれる
- 押下時の画像は `HoverableButton` が切り替える。ホバー時の画像は HUD の `on_mouse_pos` がゲームの4つだけを対象に切り替えるので、MOD が追加したボタンでは切り替わらない

押すと `Assets/sounds/sounds/ui/常時/` の効果音が `app.sound_manager.play_sound_from_src(app, パス)` で再生される。
持ち物は `アイコン_鞄.wav`、キャラ情報は `アイコン_キャラシート.wav`（開くときだけ）、クラフトは `アイコン_クラフト.wav`。

## 2.37 プレイ画面（`hud`）の追加と削除

プレイ画面は、`app.root`（ScreenManager）に `hud` という名前で追加される。
新しい人生の開始とセーブのロードのたびに、新しいものが作られる。

| タイトルに戻る経路 | 古い `hud` |
| --- | --- |
| 設定の「タイトルに戻る」（`return_to_title`）、ゲームオーバー | 削除される |
| 身分のエピローグの「終わる」 | 削除されない |

- 同じ名前の画面が2つあると、`root.current = 'hud'` では先に追加されたほうが表示される。エピローグの後、ゲームを閉じずに次の人生を始めると、前の主人公の画面が表示される。`152_` は、開始とロードの前に古い `hud` を削除する
- エピローグの画面の名前は `epilogue_screen`。`hud` は残っているので、`root.current` を `'hud'` に戻すと、エピローグを開始する前の選択肢から続けられる
- 「終わる」の押下はゲームの起動時に登録されるので、後から関数をフックしても呼ばれない
- MOD なしの環境での挙動は未確認（VERIFICATION.md [§3.92](../verification/3.92.md)）
