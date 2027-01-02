# TECH: MOD 開発リファレンス

Instantale（Epic版 / Nuitka standalone / CPython 3.10）に外から Python を注入し、実行中のゲームの関数をフックするローダの仕組みと、MOD の実装方法。

## 0. 関連文書

| 内容 | 文書 |
|---|---|
| ゲームの内部仕様 | [GAME.md](GAME.md) |
| 導入と使い方 | [README.md](README.md) |
| 自作の MOD の同梱を希望する場合 | [CONTRIBUTING.md](CONTRIBUTING.md) |
| 同梱の MOD の説明 | [MODS.md](MODS.md)（MOD ごとの詳細）・[MODLIST.md](MODLIST.md)（一覧） |
| 動作確認の範囲と結果 | [VERIFICATION.md](VERIFICATION.md)・[VERIFICATION_LOG.md](VERIFICATION_LOG.md) |
| 文書の構成と記述の規約 | [§2.7](tech/mod-docs.md) |

### 目的別の索引

| 目的 | 参照先 |
|---|---|
| 最初の MOD を作成する | §3.0 → [§3.1](tech/mod-basics.md) → §6 |
| 同じ手法を使う MOD の実装例を探す | §7 |
| ゲームの関数の前後に処理を追加する | [§3.1.4](tech/mod-basics.md#314-ctxpatch--ctxwrap-の引数)・[§3.1.5](tech/mod-basics.md#315-safetrue-のフォールバック)、複数の MOD が同じ関数をフックするときは [§3.3.1](tech/load-order.md#331-同じ値を2つの-mod-が書き込むとき) |
| 未 import のモジュールの関数をフックする | [§3.4](tech/lifecycle.md#34-まだ存在しない対象を待つ保留と再適用) |
| 初期化を1回だけ実行する・監視を開始する | [§3.6](tech/lifecycle.md#36-1回だけの初期化ctxon_ready) |
| 選択肢のボタンを追加する | [§3.3.14](tech/choices.md) |
| 画面・会話・地の文・待機表示を操作する | [§5.1](tech/ui.md#51-画面と会話の共通モジュールui) |
| 引数やフレームから値を安全に取得する | [§5.2](tech/frames.md) |
| ウィンドウを表示する | [§3.3.17](tech/panels.md#3317-ウィンドウのコンポーネントpanels) |
| HUD のアイコン・人物欄の項目を追加する | [§3.3.15](tech/hud.md#3315-画面左下の一覧hudicons)・[§3.3.43](tech/hud.md#3343-人物欄のボックスの項目sheet_text) |
| LLM を呼び出す・リクエストを書き換える | [§5.3](tech/llm.md#53-llm-の共通モジュールllm)・[§3.3.42](tech/llm.md#3342-リクエストの書き換えllmon_request) |
| ゲームのプロンプトを書き換える | [§5.18](tech/prompts.md) |
| 世界と主人公ごとに値を保存する | [§5.4](tech/state.md) |
| 価格・期間・能力値・戦闘の数値を変更する | [§3.3.4](tech/prices.md#334-宿代prices-の-inn_room)・[§3.3.2](tech/durations.md#332-ゲームが決めている期間durations)・[§3.3.27](tech/combat.md#3327-能力値の補正abilities)・[§3.3.28](tech/combat.md#3328-戦闘の効果battle_effects) |
| NPC・施設を世界に追加する | [§5.7](tech/modnpc.md)・[§5.8](tech/modfacility.md) |
| 世界に居るキャラクターを敵として登場させる | [§3.3.50](tech/people.md#3350-対決の進行showdown) |
| 依頼を追加する・制限する | [§3.3.12](tech/quests.md#3312-掲示板に表示しない依頼と依頼の付加情報board)・[§3.3.30](tech/quests.md#3330-依頼の生成への指示の追加と難易度の差し替えquest_generation) |
| アイテムの生成時に処理する・属性を読み書きする・キャラクターの間で渡す | [§3.3.40](tech/items.md) |
| アイテムを使う・捨てる、装備を変更する | [§3.3.54](tech/item-use.md)・[§3.3.6](tech/equipment.md) |
| ロード・日数経過・保存・戦闘・会話のイベントで処理を実行する | [§3.3.21](tech/loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)・[§3.3.33](tech/battle.md#3333-戦闘のイベントのフックbattles)・[§3.3.36](tech/talk.md#3336-会話のイベントの前後に処理を追加するtalks) |
| プレイヤーが変更できる設定を追加する | [§3.8](tech/settings.md#38-gui-から変えられる設定ctxconfig)、専用の画面が必要なら [§3.12](tech/settings.md#312-mod-同梱の設定画面tool) |
| 表示する文を多言語に対応させる | [§5.17](tech/i18n.md) |
| 画像を生成する・立ち絵の表情や服装を切り替える | [§5.11](tech/images.md#511-画像生成imagegen)・[§3.3.29](tech/images.md#3329-会話の立ち絵の表情expressions)・[§3.3.46](tech/images.md#3346-状況ごとの服装outfits) |
| 検査と注入のコマンド | [§2.1](tech/workflow.md#21-手順)・[§2.3](tech/workflow.md#23-静的検査toolscheck_modspy) |

## 3.0 最初の MOD を作る

### 手順1. 対象の関数名を調べる

フックする関数の名前は推測せず、実行中のゲームから出力した一覧で確認する。
`InstantaleModLoader.bat` からゲームを起動して注入すると、同梱の `000_recon` が `out/recon/` に一覧を出力する。

| ファイル | 内容 |
|---|---|
| `targets.txt` | `module:qualname(signature)` の一覧。約1,600件。通常はこれを検索する |
| `game_modules.txt` | ゲームのモジュールの全属性。ソースコードの代わりに参照する |
| `modules.json` | プログラムで処理するための JSON 形式の一覧 |
| `build.json` | 出力元のゲームのビルド情報 |

一覧に含まれないもの（ネストした関数など）と、ゲームの更新時に行う旧バージョンの一覧の退避は GAME.md [§1](GAME.md#1-調査方法とバージョン)。

### 手順2. テンプレートをコピーする

```powershell
xcopy /e /i runtime\mods\_template runtime\mods\900_my_mod
```

- `_` で始まるフォルダは読み込まれない。コピーして `_` で始まらない名前に変えると、MOD として認識される
- `900`〜`999` は開発中の MOD の番号帯。適用順ファイルに名前があり、GUI の `実行` → `デバッグモード` がオンのときだけ読み込まれる。`load_order.json` を `load_order.local.json` にコピーし、その `"order"` にフォルダ名を追加する（[§2.6](tech/workflow.md#26-開発中の-mod900番台)）。`load_order.json` は配布物の構成を定めるファイルなので変更しない
- 画面に表示する文やプロンプトの原文を英語などで書く場合は、`mod.json` に `"source_lang": "en"` を追加する（[§5.17](tech/i18n.md)）

### 手順3. 対象をフックする

```powershell
findstr /i "employ_price" out\recon\targets.txt
```

該当する行の `(` より前（`module:qualname`）を `@ctx.wrap` に指定する。

```text
scripts.functions:get_npc_employ_price(npc_difficulty_level)
        ↓
@ctx.wrap("scripts.functions:get_npc_employ_price")
```

最初の実装ではログの出力だけを行い、想定した時点で呼ばれるかと、渡される引数を確認する。
検索する語が決まらない場合は、`game_modules.txt` でモジュールごとの属性を確認する。

### 手順4. 静的検査を実行する

```powershell
python -m compileall -q runtime
python tools\check_mods.py
```

`MISMATCH` が報告されたら修正する。
対象名の誤りや、設定の宣言と定数の不一致は構文エラーにならないため、`compileall` では検出できない（[§2.3](tech/workflow.md#23-静的検査toolscheck_modspy)）。

### 手順5. 注入して動作を確認する

```powershell
python tools\injector.py       # ゲームが起動している状態で
type out\status.json           # mods[フォルダ名] が "ok" か
type out\modloader.log         # applied / wrapped の行、失敗のトレースバック
```

修正後は `injector.py` を再実行する。
ゲームを再起動する必要は無い（[§2.2](tech/workflow.md#22-編集ループ)）。

### 問題が起きたとき

| 症状 | 確認する内容 |
|---|---|
| GUI の一覧に表示されない | フォルダ名が `_` / `.` で始まっていないか。`mod.json` が存在するか（[§3.1.1](tech/mod-basics.md#311-フォルダと入口)） |
| `no-entry` | `mod.json` の `"entry"` と入口ファイルの名前が一致していない |
| `load-error` / `apply-error` | `modloader.log` のトレースバック。ほかの MOD の適用は続行される |
| `UNRESOLVED` | 対象の名前の誤りか、ゲームの更新による削除・改名。`targets.txt` で現在の名前を確認する（[§3.7](tech/lifecycle.md#37-どの-mod-がどこをフックしたかレジストリ)） |
| `DEFERRED` | 対象のモジュールが未 import。import された後に自動で適用されるので、対処は不要（[§3.4](tech/lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)） |
| MOD が動作せず、ログも出力されない | 注入に失敗している。`status.json` の `boot_count` を確認する |
| フックしても元の関数が呼ばれる | 呼び出し側が、`from x import y` で束縛した別の参照を使っている（[§4.1](tech/architecture.md#41-フックが適用される呼び出し適用されない呼び出し)） |
| 1回だけの初期化が実行されない | 実行済みマークがプロセスに残っている（[§3.6](tech/lifecycle.md#36-1回だけの初期化ctxon_ready)） |

## 6. 規約

いずれも、実際に発生した不具合を基に定めた。

### 6.1 MOD とローダの実装

| 規約 | 理由 |
|---|---|
| `apply()` を冪等にする（何度実行しても結果を同じにする） | 再適用（[§3.4](tech/lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)）と再注入のたびに `apply()` が実行される |
| ゲームに既存の処理がある場合は、再実装せずに呼び出す | 複製した処理は、ゲームの更新で本体と差が生じて不具合になる。代替の実装は、ゲームが処理しないことを計測で確認した部分に限る |
| 同じ処理や同じ事実の記述を重複させない | 片方だけが更新され、内容が食い違う。処理はローダの共通モジュール（[§3.2.3](tech/shared-code.md)）、ゲームの仕様は GAME.md にまとめる |
| 適用順の前提は `after` / `before` で宣言する | 文書に書くだけでは、GUI で適用順を変更されたときに検出できない（[§3.2.4](tech/load-order.md#324-適用順の前提を宣言する)） |
| プレイヤーが変更する値は `"settings"` に宣言する | コードの定数は GUI に表示されず、直接書き換えても MOD の更新で上書きされる（[§3.8](tech/settings.md#38-gui-から変えられる設定ctxconfig)） |
| 受け取った引数は、同じ形のまま `orig` へ渡す | 名前付きの仮引数で受け取って位置引数で渡すと、`TypeError`（`got multiple values`）になることがある。値を参照するだけなら `*args, **kwargs` で受け取る |
| `ctx` の属性は `apply()` の中でローカル変数に代入しておく | `ctx.mod_dir` などは、フックの実行時には `None` になる（[§3.1.3](tech/mod-basics.md#313-ctx-の-api)） |
| 例外を無視する目的で `safe=True` を使わない | `safe hook failed` がログに出力されたら、原因を修正する（[§3.1.5](tech/mod-basics.md#315-safetrue-のフォールバック)） |
| `safe=True` のフックの中で、本来と異なる引数で `orig` を試行しない | フックが例外を送出すると、`orig` が最後に返した値が呼び出し元へ返る。それが試行の戻り値になる。試行には `patch.unwrap()` で取得した元の関数を使う |
| 配布する MOD の `on_ready` に `force=True` を指定しない | 再適用のたびに実行される（[§3.6](tech/lifecycle.md#36-1回だけの初期化ctxon_ready)） |
| 固定の入力で検証できる計算は `tools/tests` のテストにする | 結果が実行環境に依存しないので、注入のたびに検証する必要が無い |
| 設定や適用順のファイルを解析できないときは、既定値で動作を続ける | 例外にすると、1つのファイルの破損ですべての MOD が適用されなくなる |
| 処理を適用せずに `return` するときは、判定に使った値をログに出力する | 適用されなかった原因を後から特定できなくなる |
| 乱数は MOD 専用の `random.Random` インスタンスで生成する | `random` モジュールの関数を使うと、ゲームと共有する乱数生成器の状態が変わる |
| 単調に増加するカウンタで動作を切り替えない | 上限に達した後は、判定の結果が変わらなくなる。`try` / `finally` で設定・解除するフラグを使うか、判定のたびに上限を適用する |
| ゲームの仕様を前提にするコードには出典（`GAME.md §…`）を書く | 出典の無い記述は、確認済みの事実か仮説かを区別できない |
| 配布するフォルダに、検証の経過とプレイデータを残さない | ソースと `DOC.md` は配布物に含まれる。世界・キャラクターの名前や個人のパスは書かない。仕様は GAME.md、検証の記録は VERIFICATION.md に書く |

### 6.2 ゲームの画面と選択肢

| 規約 | 理由 |
|---|---|
| MOD で定義したクラスの名前を `PhaseSpec` に指定しない | クラス名がセーブに書き込まれ、MOD なしで起動したときに `__main__` から取得できずエラーになる |
| `PhaseSpec` を自分で生成するときは、引数の値まで実機で確認する | 押下時にゲームのコードから実行されるので、MOD の `try` では例外を捕捉できない |
| 引数の取りうる値を推測しない。その値を指定せずに呼び出せる上位の関数を探す | 上位の関数を使えば、値の決定をゲームに任せられる |
| 会話を終了してから画面を切り替え、`end_text` に終了の理由を渡す | 終了しないと立ち絵が表示されたままになる。`end_text` は会話の要約と記録に含まれる |
| ゲームの終了処理が完了する前に次の処理を始めない | `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` で判定する（GAME.md [§2.6](game/ui.md#26-割り込みのタイミング)） |
| 時間のかかる処理の間は待機表示を出す | 表示しないと、入力を受け付けているように見える（GAME.md [§2.4](game/ui.md#24-待機表示のアニメーション)） |
| UI と pygame の操作は `Clock` 経由（メインスレッド）で行う | `execute` は別スレッドで実行される |
| 寸法と座標をハードコードしない | ゲームが設定した値を下限とし、不足する分だけ広げる・移動する |
| 生成直後のウィジェットの座標を参照しない | 子ウィジェットのレイアウトが完了していない。`pos_hint` と親のサイズから計算する |
| `texture_update()` を自分で呼ばない | Kivy が次のフレームでの更新を予約済み。テクスチャの生成が2回になり、フレームの処理時間が延びる。大きさが必要なら `panels.measure` か `panels.draw_now` を使う（[tech/panels.md](tech/panels.md)） |
| `children` の先頭の要素を前提にしない | Kivy の `children` は追加の新しい順に並ぶ。HUD への追加先は `ui.overlay_host` で取得する（[§5.1.3](tech/ui.md#513-用途別の一覧)） |
| 表示中の文字列でウィジェットを検索しない | ほかの MOD が文字列を変更すると一致しなくなる。属性名が分かっていれば属性で取得する |
| 画面に表示する文に、cp932 に無い文字と `①` などの機種依存文字を使わない | 表示されないか、文字化けする。`charset_verdict()`（`test_battle_damage_display.py`）で判定できる |
| `"choice"` の候補に空文字列と、末尾が空白の文字列を含めない | 空欄は「未指定」と解釈され、一度選ぶと元に戻せない。「無し」は `"なし"` のような値にする |
| 自分のマークが無いことだけを条件にボタンを削除しない | ほかの MOD のボタンまで削除される。選択肢の管理は `choices` に任せる（[§3.3.14](tech/choices.md)）。自分で判定する場合は `marked_by_a_mod` を使う |
| ロード後に残った無効なボタンを文言で判定する場合は、その MOD に固有の文言を使う | `やめておく` のような語は、ゲームやほかの MOD も使う |

### 6.3 計測と観測

| 規約 | 理由 |
|---|---|
| `process_choice` の前後で所要時間や状態の変化を計測しない | 呼び出しはすぐに返り、処理は別スレッドで続く |
| 実行中のフレームの `f_locals` に依存しない | Nuitka でコンパイルされた関数では空になる。値を取得できるのは、トレースバックに含まれるフレームだけ。必要な値を引数で受け取る関数をフックする |
| `f_locals` を `isinstance(…, dict)` で判定しない | Python 3.13 以降は `dict` ではない型を返す。`dict(frame.f_locals)` でコピーする |
| モジュールレベルのフレームからオブジェクトを取得しない | `f_locals` がモジュールのグローバル変数なので、同じ型の無関係なオブジェクトを取得することがある |
| 呼び出し元をフレームの段数で特定しない | 間に入るラッパーの数で段数が変わる。`frames.owner_of` でクラスを指定して検索する |
| 自分でフックしている関数に `MethodWatch` を使わない | 自分のラッパーでフラグを設定するほうが処理が軽い |
| ゲームのオブジェクトの属性を `hasattr` で調べない | `__getattr__` や property が実行され、`AttributeError` 以外の例外はそのまま送出される。例外を捕捉する `frames.attr` を使う |
| `app` を受け取る関数でも、渡された値が app かを確認する | 別のオブジェクトが渡される呼び出し経路がある |
| 属性名を推測せず、`vars()` の全項目を出力して確認する | 推測した名前の属性は、存在しないことが多い |
| 状態を MOD の変数で管理せず、ゲームの現在の値を参照する | MOD の変数は実際の状態と食い違うことがある。音は `get_num_channels()`、画面は `hud.buttons[i].text` で取得できる |
| 観測で確認できた範囲だけを修正する | 解除の条件を確認していないフラグを `False` にすると、別の不具合の原因になる |

### 6.4 ゲームのデータと状態

| 規約 | 理由 |
|---|---|
| セーブのデータ構造と実行時のデータ構造を同一とみなさない | キャラクターの一覧・現在地・関数の戻り値は、実行時には異なる型になる（GAME.md [§2.7](game/world-save.md#27-世界のデータ構造)） |
| フラグの意味を名前から判断しない | `in_shopping` は売買の終了後も `True` のまま変わらない。参照すると `check_mods.py` がエラーにする |
| 名前や id をファイルパスに使う処理では、使用できない文字を考慮する | パスに使えない文字が含まれていると、エラーを報告せずに失敗する（GAME.md [§2.15](game/world-save.md#215-キャラクター名はそのままファイルパスに使われる)） |
| 同じ値の正規化は、値を受け取る1か所で行う | 書き込みと削除で正規化の結果が異なると、対象が一致しなくなる |
| ゲームのデータに独自の項目を追加しない | セーブに書き込まれ、ロード後に保持される保証も無い。`state\` に保存する（[§5.4](tech/state.md)） |
| セーブに書く項目は、ゲームと同じ順に並べる | 順序が異なると、セーブを編集するツールの表示が崩れる。全項目を含む雛形を作り、値を上書きする（GAME.md [§2.23](game/npc.md#223-npc-を作る)） |
| `world_data.json`（`app.world_dict`）に MOD から書き込まない | 新しい主人公のセーブの生成元なので、書き込んだ値が引き継がれる。世界の値の変更は、実行時の差し替えと `state\` への保存で行う。ゲームがこのデータを参照する機能には `save_lookup` を使う（[§3.3.20](tech/loads.md#3320-セーブにしか無い施設やキャラクターを参照できるようにするsave_lookup)） |
| キャラクターの名前を世界の中で重複させない | 立ち絵の保存先が名前のフォルダなので、同名のキャラクターが同じ画像を使う（GAME.md [§2.31](game/images.md#231-画像とセーブの保存先)）。名前を決める前に `modnpc.names_in_use` で確認する（[§5.7](tech/modnpc.md)） |

## 節番号順の目次

### 1. 仕組みと構成

<!-- section-index: 1 -->
- [1.1 注入方式を使う理由](tech/architecture.md#11-注入方式を使う理由)
- [1.2 ファイル構成](tech/architecture.md#12-ファイル構成)
- [1.3 探索と適用順は `discover()` が決める](tech/architecture.md#13-探索と適用順は-discover-が決める)
- [1.4 注入のタイミング](tech/architecture.md#14-注入のタイミング)
- [1.5 ログの世代管理](tech/architecture.md#15-ログの世代管理)
<!-- section-index: end -->

### 2. 開発の流れ

<!-- section-index: 2 -->
- [2.1 手順](tech/workflow.md#21-手順)
- [2.2 編集ループ](tech/workflow.md#22-編集ループ)
- [2.3 静的検査（`tools/check_mods.py`）](tech/workflow.md#23-静的検査toolscheck_modspy)
- [2.4 実行環境の制約](tech/workflow.md#24-実行環境の制約)
- [2.5 CI（`.github/workflows/ci.yml`）](tech/workflow.md#25-cigithubworkflowsciyml)
- [2.6 開発中の MOD（900番台）](tech/workflow.md#26-開発中の-mod900番台)
  - [2.6.1 開発を終了した MOD（`discontinued/`）](tech/workflow.md#261-開発を終了した-moddiscontinued)
  - [2.6.2 配布する予定の無い MOD（`local/`）](tech/workflow.md#262-配布する予定の無い-modlocal)
- [2.7 文書（`DOC.md` と `docs/`）](tech/mod-docs.md)
<!-- section-index: end -->

### 3. MOD の書き方

[§3.3](tech/load-order.md#33-同じ処理を複数の-mod-が変更するとき) 以下は、複数の MOD が同じ画面や値を変更するときに使うローダの連携 API。

<!-- section-index: 3 -->
- [3.1 MOD の最小構成](tech/mod-basics.md)
  - [3.1.1 フォルダと入口](tech/mod-basics.md#311-フォルダと入口)
  - [3.1.2 入口ファイル](tech/mod-basics.md#312-入口ファイル)
  - [3.1.3 `ctx` の API](tech/mod-basics.md#313-ctx-の-api)
  - [3.1.4 `@ctx.patch` / `@ctx.wrap` の引数](tech/mod-basics.md#314-ctxpatch--ctxwrap-の引数)
  - [3.1.5 `safe=True` のフォールバック](tech/mod-basics.md#315-safetrue-のフォールバック)
  - [3.1.6 メタデータ（`mod.json`）](tech/mod-basics.md#316-メタデータmodjson)
- [3.2 適用順](tech/load-order.md#32-適用順)
  - [3.2.1 `load_order.json`](tech/load-order.md#321-load_orderjson)
  - [3.2.2 同梱 MOD の番号帯](tech/load-order.md#322-同梱-mod-の番号帯)
  - [3.2.3 MOD どうしは import しない。ローダの共通モジュールを使う](tech/shared-code.md)
  - [3.2.4 適用順の前提を宣言する](tech/load-order.md#324-適用順の前提を宣言する)
  - [3.2.5 通常は読み込まない MOD（デバッグモード）](tech/load-order.md#325-通常は読み込まない-modデバッグモード)
- [3.3 同じ処理を複数の MOD が変更するとき](tech/load-order.md#33-同じ処理を複数の-mod-が変更するとき)
  - [3.3.1 同じ値を2つの MOD が書き込むとき](tech/load-order.md#331-同じ値を2つの-mod-が書き込むとき)
  - [3.3.2 ゲームが決めている期間（`durations`）](tech/durations.md#332-ゲームが決めている期間durations)
  - [3.3.3 日数の経過と、その前後の処理](tech/durations.md#333-日数の経過とその前後の処理)
  - [3.3.4 宿代（`prices` の `INN_ROOM`）](tech/prices.md#334-宿代prices-の-inn_room)
  - [3.3.5 装備の数値と敵の倍率（`combat`）](tech/combat.md#335-装備の数値と敵の倍率combat)
  - [3.3.6 装備欄（`equipment`）](tech/equipment.md)
  - [3.3.7 会話を開始する MOD の選択（`arrivals.offer`）](tech/arrivals.md#337-会話を開始する-mod-の選択arrivalsoffer)
  - [3.3.8 会話で上がる好感度の上限（`talk_affinity`）](tech/talk.md#338-会話で上がる好感度の上限talk_affinity)
  - [3.3.9 手配の重さと追手（`wanted`）](tech/crime.md#339-手配の重さと追手wanted)
  - [3.3.10 衛兵の戦闘を開始する（`guards`）](tech/crime.md#3310-衛兵の戦闘を開始するguards)
  - [3.3.11 敗北してもゲームオーバーにしない戦闘（`defeat`）](tech/battle.md#3311-敗北してもゲームオーバーにしない戦闘defeat)
  - [3.3.12 掲示板に表示しない依頼と、依頼の付加情報（`board`）](tech/quests.md#3312-掲示板に表示しない依頼と依頼の付加情報board)
  - [3.3.13 拘束中かどうかの判定（`confinement`）](tech/crime.md#3313-拘束中かどうかの判定confinement)
  - [3.3.14 選択肢のボタン（`choices`）](tech/choices.md)
  - [3.3.15 画面左下の一覧（`hudicons`）](tech/hud.md#3315-画面左下の一覧hudicons)
  - [3.3.16 会話の要約リクエストに判定を追加する（`talk_summary`）](tech/talk.md#3316-会話の要約リクエストに判定を追加するtalk_summary)
  - [3.3.17 ウィンドウのコンポーネント（`panels`）](tech/panels.md#3317-ウィンドウのコンポーネントpanels)
  - [3.3.18 主人公以外が対象にする・達成する依頼（`quest_claims`）](tech/quests.md#3318-主人公以外が対象にする達成する依頼quest_claims)
  - [3.3.19 家と施設のウィンドウ（`holdings`）](tech/panels.md#3319-家と施設のウィンドウholdings)
  - [3.3.20 セーブにしか無い施設やキャラクターを参照できるようにする（`save_lookup`）](tech/loads.md#3320-セーブにしか無い施設やキャラクターを参照できるようにするsave_lookup)
  - [3.3.21 ゲームのイベントの前後に処理を追加する（`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving`）](tech/loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)
  - [3.3.22 店の品揃えの傾向（`shop_lineup`）](tech/shops.md#3322-店の品揃えの傾向shop_lineup)
  - [3.3.23 依頼人（`quest_clients`）](tech/quests.md#3323-依頼人quest_clients)
  - [3.3.24 画像の生成方法の選択（`imagegen.methods`）](tech/images.md#3324-画像の生成方法の選択imagegenmethods)
  - [3.3.25 街ごとの難易度の範囲（`quest_bands`）](tech/quests.md#3325-街ごとの難易度の範囲quest_bands)
  - [3.3.26 価値と難易度の上限値（`value_limits`）](tech/combat.md#3326-価値と難易度の上限値value_limits)
  - [3.3.27 能力値の補正（`abilities`）](tech/combat.md#3327-能力値の補正abilities)
  - [3.3.28 戦闘の効果（`battle_effects`）](tech/combat.md#3328-戦闘の効果battle_effects)
  - [3.3.29 会話の立ち絵の表情（`expressions`）](tech/images.md#3329-会話の立ち絵の表情expressions)
  - [3.3.30 依頼の生成への指示の追加と難易度の差し替え（`quest_generation`）](tech/quests.md#3330-依頼の生成への指示の追加と難易度の差し替えquest_generation)
  - [3.3.31 本文の1行の書き換え（`text_filters`）](tech/llm.md#3331-本文の1行の書き換えtext_filters)
  - [3.3.32 街で起きている出来事（`town_events`）](tech/shops.md#3332-街で起きている出来事town_events)
  - [3.3.33 戦闘のイベントのフック（`battles`）](tech/battle.md#3333-戦闘のイベントのフックbattles)
  - [3.3.34 店での売買の開始と商品の陳列（`shopping`）](tech/shops.md#3334-店での売買の開始と商品の陳列shopping)
  - [3.3.35 宿泊の開始・休養・終了（`stays`）](tech/shops.md#3335-宿泊の開始休養終了stays)
  - [3.3.36 会話のイベントの前後に処理を追加する（`talks`）](tech/talk.md#3336-会話のイベントの前後に処理を追加するtalks)
  - [3.3.37 HUD の再描画後の処理（`hud`）](tech/hud.md#3337-hud-の再描画後の処理hud)
  - [3.3.38 能力値の欄の書き換え（`status_text`）](tech/hud.md#3338-能力値の欄の書き換えstatus_text)
  - [3.3.39 2列の持ち物の画面（`twin_windows`）](tech/panels.md#3339-2列の持ち物の画面twin_windows)
  - [3.3.40 アイテム（`items`）](tech/items.md)
  - [3.3.41 MOD が開始する会話の第一声（`arrivals.opening`）](tech/arrivals.md#3341-mod-が開始する会話の第一声arrivalsopening)
  - [3.3.42 リクエストの書き換え（`llm.on_request`）](tech/llm.md#3342-リクエストの書き換えllmon_request)
  - [3.3.43 人物欄のボックスの項目（`sheet_text`）](tech/hud.md#3343-人物欄のボックスの項目sheet_text)
  - [3.3.44 店の情報を売買画面へ渡す（`shop_info`）](tech/shops.md#3344-店の情報を売買画面へ渡すshop_info)
  - [3.3.45 証拠の無い行いの噂（`rumors`）](tech/crime.md#3345-証拠の無い行いの噂rumors)
  - [3.3.46 状況ごとの服装（`outfits`）](tech/images.md#3346-状況ごとの服装outfits)
  - [3.3.47 主人公が犯した罪の記録（`crimes`）](tech/crime.md#3347-主人公が犯した罪の記録crimes)
  - [3.3.48 一定の日数だけ登場させない（`absences`）](tech/people.md#3348-一定の日数だけ登場させないabsences)
  - [3.3.49 仲間の気持ちと決別（`bonds`）](tech/people.md#3349-仲間の気持ちと決別bonds)
  - [3.3.50 対決の進行（`showdown`）](tech/people.md#3350-対決の進行showdown)
  - [3.3.51 街の勢力（`factions`）](tech/shops.md#3351-街の勢力factions)
  - [3.3.52 仲間の画面を別の MOD から開く（`companions`）](tech/panels.md#3352-仲間の画面を別の-mod-から開くcompanions)
  - [3.3.53 経過日数を日付の文にする（`dates`）](tech/durations.md#3353-経過日数を日付の文にするdates)
  - [3.3.54 アイテムの使用と破棄（`item_use`）](tech/item-use.md)
- [3.4 まだ存在しない対象を待つ（保留と再適用）](tech/lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)
- [3.5 注入し直してもラッパーが重複しない（世代管理）](tech/lifecycle.md#35-注入し直してもラッパーが重複しない世代管理)
- [3.6 1回だけの初期化（`ctx.on_ready`）](tech/lifecycle.md#36-1回だけの初期化ctxon_ready)
  - [3.6.1 監視とスレッドの書き方](tech/lifecycle.md#361-監視とスレッドの書き方)
- [3.7 どの MOD がどこをフックしたか（レジストリ）](tech/lifecycle.md#37-どの-mod-がどこをフックしたかレジストリ)
  - [3.7.1 `boot()` の最後に出る報告](tech/lifecycle.md#371-boot-の最後に出る報告)
  - [3.7.2 プロセスの中から問い合わせる](tech/lifecycle.md#372-プロセスの中から問い合わせる)
  - [3.7.3 `out/status.json`](tech/lifecycle.md#373-outstatusjson)
- [3.8 GUI から変えられる設定（`ctx.config`）](tech/settings.md#38-gui-から変えられる設定ctxconfig)
  - [3.8.1 宣言の方法](tech/settings.md#381-宣言の方法)
  - [3.8.2 宣言できない設定](tech/settings.md#382-宣言できない設定)
  - [3.8.3 既定値は2か所に書く](tech/settings.md#383-既定値は2か所に書く)
- [3.9 ローダ API の契約（`"api"`）](tech/api-contract.md)
- [3.10 パッチを解除する（`unload`）](tech/lifecycle.md#310-パッチを解除するunload)
- [3.11 書き込み先とログ（`out/` と `state/`）](tech/files.md)
  - [3.11.1 データの読み書き](tech/files.md#3111-データの読み書き)
  - [3.11.2 ログ](tech/files.md#3112-ログ)
- [3.12 MOD 同梱の設定画面（`"tool"`）](tech/settings.md#312-mod-同梱の設定画面tool)
  - [3.12.1 設定の2段階化（一括とワールド個別）](tech/settings.md#3121-設定の2段階化一括とワールド個別)
<!-- section-index: end -->

### 4. Nuitka の制約

<!-- section-index: 4 -->
- [4.1 フックが適用される呼び出し・適用されない呼び出し](tech/architecture.md#41-フックが適用される呼び出し適用されない呼び出し)
- [4.2 テストで identity 比較を使わない](tech/architecture.md#42-テストで-identity-比較を使わない)
- [4.3 テストのクラスをグローバル名から派生させない](tech/architecture.md#43-テストのクラスをグローバル名から派生させない)
<!-- section-index: end -->

### 5. 共通モジュール

ゲームの内部仕様に依存する処理は、MOD ごとに実装せず、次のモジュールを使う。

<!-- section-index: 5 -->
- [5.1 画面と会話の共通モジュール（`ui`）](tech/ui.md#51-画面と会話の共通モジュールui)
  - [5.1.1 `Screen` の作成](tech/ui.md#511-screen-の作成)
  - [5.1.2 ボタンの表示と押下の処理](tech/ui.md#512-ボタンの表示と押下の処理)
  - [5.1.3 用途別の一覧](tech/ui.md#513-用途別の一覧)
- [5.2 値と引数の取得（`frames`）](tech/frames.md)
- [5.3 LLM の共通モジュール（`llm`）](tech/llm.md#53-llm-の共通モジュールllm)
- [5.4 世界ごとの保存データ（`instantale_modloader.state`）](tech/state.md)
- [5.5 バックグラウンドのワーカー（`instantale_modloader.jobs`）](tech/jobs.md#55-バックグラウンドのワーカーinstantale_modloaderjobs)
- [5.6 ゲーム内の日付（`ui.game_day`）](tech/durations.md#56-ゲーム内の日付uigame_day)
- [5.7 MOD が持つ NPC（`modnpc`）](tech/modnpc.md)
- [5.8 MOD が追加する施設（`modfacility`）](tech/modfacility.md)
- [5.9 アイテムの値段（`prices`）](tech/prices.md#59-アイテムの値段prices)
- [5.10 BGM（`instantale_modloader.sounds`）](tech/game-data.md#510-bgminstantale_modloadersounds)
- [5.11 画像生成（`imagegen`）](tech/images.md#511-画像生成imagegen)
- [5.12 ワーカースレッドが異常終了したときの待機（`instantale_modloader.stalls`）](tech/jobs.md#512-ワーカースレッドが異常終了したときの待機instantale_modloaderstalls)
- [5.13 ゲームの更新の監視（`instantale_modloader.drift`）](tech/game-data.md#513-ゲームの更新の監視instantale_modloaderdrift)
- [5.14 タイトル画面のバージョン表示（`instantale_modloader.title_version`）](tech/game-data.md#514-タイトル画面のバージョン表示instantale_modloadertitle_version)
- [5.15 キャラクターの情報の取得（`instantale_modloader.npcs`）](tech/game-data.md#515-キャラクターの情報の取得instantale_modloadernpcs)
- [5.16 セーブと `world_data.json`（`instantale_modloader.saves`）](tech/game-data.md#516-セーブと-world_datajsoninstantale_modloadersaves)
- [5.17 MOD の文の翻訳（`i18n`）](tech/i18n.md)
- [5.18 ゲームのプロンプトの書き換え（`prompts`）](tech/prompts.md)
- [5.19 フル GC による停止の短縮（`instantale_modloader.gctuning`）](tech/jobs.md#519-フル-gc-による停止の短縮instantale_modloadergctuning)
<!-- section-index: end -->

### 7. 実装例

<!-- section-index: 7 -->
- [7.1 修正方法（パッチの適用方法）](tech/examples.md#71-修正方法パッチの適用方法)
- [7.2 プロンプトと LLM](tech/examples.md#72-プロンプトと-llm)
- [7.3 UI・選択肢・会話](tech/examples.md#73-ui選択肢会話)
- [7.4 状態とクリーンアップ](tech/examples.md#74-状態とクリーンアップ)
- [7.5 計測・調査](tech/examples.md#75-計測調査)
<!-- section-index: end -->

### 制限

このローダで実現できないことは [§8](tech/architecture.md#8-制限)。
