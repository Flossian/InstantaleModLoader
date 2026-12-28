# 仕組みと構成

MOD を書くのに必要なのは §4.1 と §8 だけ。

## 1.1 注入方式を使う理由

ゲームは Nuitka standalone ビルドで、純 Python モジュールはすべてネイティブコードにコンパイルされ、`instantale.exe` に含まれている。
`.pyc` が存在しないので、逆コンパイルもファイルの差し替えもできない。

一方、CPython 本体は `python310.dll` として動的リンクされていて、C-API がエクスポートされている。
そこで、実行中のインタプリタにコードを注入して実行させる。

```c
PyGILState_STATE s = PyGILState_Ensure();
PyRun_SimpleString(bootstrap);
PyGILState_Release(s);
```

この処理を行う小さな x64 スタブを、`VirtualAllocEx` で確保したゲームのメモリに書き込み、`CreateRemoteThread` で実行する。
C コンパイラと管理者権限は不要で、ゲームのフォルダには書き込まない。
注入したコードは `instantale_modloader.boot()` を呼び、`boot()` が MOD を `load_order.json` の順に適用する。

注入するコードは、ゲームの `__main__` に名前を残さない。
`PyRun_SimpleString` はゲームの `__main__` の名前空間で実行されるので、モジュール直下の `import` や代入はゲームの名前を上書きする。
`import datetime` の1行で、ゲームのクラッシュ記録が機能しなくなる（VERIFICATION.md [§3.33](../verification/3.33.md)）。
そのため、コード全体を1つの関数に入れ、最後にその関数も `del` で削除する。
この構造は `test_injector_bootstrap.py` が検査する。

## 1.2 ファイル構成

```text
InstantaleModLoader.bat   GUI を開く（配布物で唯一の起動用ファイル）
make_dist.bat             配布物の zip を3つ（full / lite / assets）dist\<バージョン>\ に作成する
LICENSE, NOTICE           ライセンスと、提供を受けた MOD の権利表示。どの zip にも含める
runtime/instantale_modloader/   ローダ本体。ゲームのプロセス内で実行される
runtime/mods/             MOD。1フォルダに1つ
    <フォルダ>/mod.json     メタデータと入口ファイルの宣言（§3.1.6）
    <フォルダ>/DOC.md       プレイヤー向けの説明（§2.7）。英語版は DOC.en.md
    <フォルダ>/lang/        その MOD の文字列の翻訳表（§5.17）。無くてよい
    _template/              新しい MOD のテンプレート。`_` で始まるので読み込まれない
    load_order.json         適用順（"order"）と無効の一覧（"disabled"）（§3.2.1）
    load_order.local.json   開発環境専用の適用順。存在すれば load_order.json の代わりに使う（§1.3）。git 管理外
tools/                    GUI・注入・検査・文書の生成を行うツール。ゲームのプロセス外で実行する
docs/                     文書
discontinued/             開発を終了した MOD（§2.6.1）。ローダ・配布物・CI の対象外
assets/                   画像の元データ。リポジトリにだけ含める
.github/workflows/ci.yml  CI（§2.5）
```

次のフォルダは実行時に作成され、git にも配布物にも含まれない。

| フォルダ | 内容 |
|---|---|
| `settings/` | 選択した設定。`mod_settings.json`（MOD ごと）/ `gui.json`（GUI）/ `loader.json`（ローダ全体。[§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード)） |
| `out/` | ログ、リコンの出力、`status.json`。削除してよい（[§3.11](files.md)） |
| `state/` | MOD の永続データ。削除すると、MOD の進行状況が失われる（[§3.11](files.md)） |
| `recon_history/` | ゲームのバージョンごとに保存したリコンの出力（GAME.md [§1.1](../game/recon.md#11-リコンの一覧outrecon)） |
| `local/` | 配布する予定の無い MOD（[§2.6.2](workflow.md#262-配布する予定の無い-modlocal)） |
| `dist/` | `make_dist.bat` の出力 |

### 文書（`docs/`）

| 場所 | 内容 |
|---|---|
| `TECH.md` / `GAME.md` | 概要と目次 |
| `tech/*.md` / `game/*.md` | TECH と GAME の本文。節は `TECH.md §3.9` の形で参照し、その節があるファイル名は書かない |
| `README.md` / `CONTRIBUTING.md` | プレイヤー向けの使い方 / MOD を提供する人向けの手引き |
| `MODS.md` / `MODLIST.md` | 同梱 MOD の説明と早見表。生成物（[§2.7](mod-docs.md)） |
| `VERIFICATION.md` / `VERIFICATION_LOG.md` | 検証の記録の概要と目次。本文は `verification/` に1節1ファイルで保存する |
| `en/` | 英語版。日本語版と同じ名前・同じフォルダ構成で配置する（`en/tech/`・`en/game/`）。検証の記録は日本語だけ |

### ツール（`tools/`）

「配布」の列が○のファイルだけが配布物に含まれる。

| ファイル | 役割 | 配布 |
|---|---|---|
| `gui.py` | MOD の一覧・適用順・ON/OFF・設定・更新、ゲームの起動と注入 | ○ |
| `gui_theme.py` / `gui_update.py` | `gui.py` の配色とフォント / 更新の確認・リリースノート・zip の展開 | ○ |
| `injector.py` | 注入（`--unload` で解除。[§3.10](lifecycle.md#310-パッチを解除するunload)） | ○ |
| `watcher.py` / `watch.bat` | ゲームの起動を監視して自動で注入する。GUI は無い（§1.4） | ○ |
| `logrotate.py` | ログの世代管理（§1.5） | ○ |
| `check_mods.py` | MOD の静的検査（[§2.3](workflow.md#23-静的検査toolscheck_modspy)） | ○ |
| `i18n_extract.py` | 翻訳表とソースの原文を同期する・照合する（[§5.17](i18n.md)） | ○ |
| `mods_meta.py` | `mod.json` の `author` を解析する。ほかのツールが使う | ○ |
| `modtool.py` | MOD 同梱の設定画面の共通モジュール（[§3.12](settings.md#312-mod-同梱の設定画面tool)） | ○ |
| `llm_ctx_probe.py` / `llm_ctx_probe.bat` | ローカル LLM のコンテキスト長を実測して最適値を求める（`127_` 用） | ○ |
| `lang/en.json` | GUI と設定画面の英語の表（[§5.17](i18n.md)） | ○ |
| `build_docs.py` | `TECH.md`・`GAME.md` の目次と § のリンクを生成する（[§2.7](mod-docs.md)） | |
| `build_verification.py` | 検証の記録の目次とリンクを生成する（[§2.7](mod-docs.md)） | |
| `build_mods.py` / `list_mods.py` | `MODS.md` / `MODLIST.md` を生成する（[§2.7](mod-docs.md)） | |
| `check_docs_en.py` | 英語版が日本語版の変更を反映しているかを検査する（[§2.7](mod-docs.md)） | |
| `release_body.py` | リリースノートの各言語版を結合する（[§2.7](mod-docs.md)） | |
| `prompt_map.py` | ゲームの exe からプロンプトの地図を生成する（[§5.18](prompts.md)）。ゲームのバージョンが上がったら、リコンの後に実行する | |
| `check_tool_screens.py` | 同梱の設定画面を実際に開き、スクリーンショットを撮る（[§3.12](settings.md#312-mod-同梱の設定画面tool)） | |
| `*_probe.py`（`llm_ctx_probe.py` 以外） | LLM の出力や画像の選択の偏りを、ゲームを使わずに測定する | |
| `draw_hud_icons.py` / `make_labor_icons.py` | アイコンの画像を生成する | |
| `rebalance_saved_bgm.py` | 既存のセーブの BGM の偏りを修正する（`104_` 用） | |
| `drive/` | 実行中のゲームを外部から操作する（[§2.2](workflow.md#22-編集ループ)） | |
| `tests/modkit.py` | テストが共有する関数と、`ctx` の代わりのクラス | |
| `tests/test_*.py` | ゲームを使わずに実行できるテスト（[§2.1](workflow.md#21-手順)） | |

### ローダ本体（`runtime/instantale_modloader/`）

基盤:

| ファイル | 役割 | 節 |
|---|---|---|
| `__init__.py` | `boot()` / `discover()` / `unload()`、`ctx`、`status.json`、保留した対象の再適用 | §1.3 / [§3.1.3](mod-basics.md#313-ctx-の-api) / [§3.4](lifecycle.md#34-まだ存在しない対象を待つ保留と再適用) / [§3.7](lifecycle.md#37-どの-mod-がどこをフックしたかレジストリ) |
| `patch.py` | `@patch` / `@wrap`、別名の張り替え、世代管理 | [§3.1.4](mod-basics.md#314-ctxpatch--ctxwrap-の引数) / [§3.5](lifecycle.md#35-注入し直してもラッパーが重複しない世代管理) / §4.1 |
| `patch_registry.py` | どの MOD がどの対象をフックしたかを記録するレジストリ | [§3.7](lifecycle.md#37-どの-mod-がどこをフックしたかレジストリ) |
| `config.py` | MOD の設定と、ローダ全体の設定 | [§3.8](settings.md#38-gui-から変えられる設定ctxconfig) / [§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード) |
| `migrations.py` | 更新後の移行処理。名前の変わった MOD のフォルダ・順序ファイル・設定を、現在のバージョンの形式へ移す | [§3.1.1](mod-basics.md#311-フォルダと入口) |
| `gates.py` | ゲームの関数をローダが1か所でフックし、登録された MOD の前後の処理を順に呼ぶ共通モジュール | [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) |
| `recon.py` | ゲームの関数やデータの構造を調べて、ファイルに書き出す | GAME.md [§1.1](../game/recon.md#11-リコンの一覧outrecon) |
| `drift.py` | ゲームの更新で MOD が動作しなくなったことを検出する | [§5.13](game-data.md#513-ゲームの更新の監視instantale_modloaderdrift) |
| `stalls.py` | ワーカースレッドが例外で終了したときに、ゲームの待機状態を終了する | [§5.12](jobs.md#512-ワーカースレッドが異常終了したときの待機instantale_modloaderstalls) |
| `gctuning.py` | Python のフル GC による停止を短くする | [§5.19](jobs.md#519-フル-gc-による停止の短縮instantale_modloadergctuning) |
| `title_version.py` | タイトル画面にバージョンと、ローカルの LLM のモデル名を表示する | [§5.14](game-data.md#514-タイトル画面のバージョン表示instantale_modloadertitle_version) |
| `_discovery.py` / `_lifecycle.py` | `__init__.py` の一部。MOD の検索・適用順・`mod.json` の読み取り / 起動・再適用・取り外し | |
| `_ui_screen.py` / `_ui_title.py` / `_ui_party.py` | `ui.py` の一部。`Screen` / タイトル画面 / パーティの名簿。MOD は `ui` から使う | |
| `_llm_send.py` / `_modnpc_talk.py` | `llm.py` の一部（送信関数の差し替え） / `modnpc.py` の一部（会話中のセーブ）。MOD は `llm`・`modnpc` から使う | |
| `stall_answers.py` / `stall_charamake.py` | `stalls.py` の一部。失敗したリクエストの代わりの応答 / キャラクター作成画面の復帰 | [§5.12](jobs.md#512-ワーカースレッドが異常終了したときの待機instantale_modloaderstalls) |
| `_kinds.py` / `_layered.py` / `_savecopy.py` / `_rewind.py` | 内部用。MOD は使わない | |

MOD が呼ぶモジュール（[§5](../TECH.md#5-共通モジュール)）:

| ファイル | 役割 | 節 |
|---|---|---|
| `ui.py` | 画面・選択肢・会話・依頼・所持金・施設の読み書き | [§5.1](ui.md#51-画面と会話の共通モジュールui) |
| `frames.py` | 値の要約、呼び出し元の特定、項目と引数の読み書き | [§5.2](frames.md) |
| `llm.py` | LLM のリクエストの書き換えと、LLM への質問の送信 | [§5.3](llm.md#53-llm-の共通モジュールllm) / [§3.3.42](llm.md#3342-リクエストの書き換えllmon_request) |
| `state.py` | 世界の識別と、世界ごとの保存データ | [§5.4](state.md) |
| `jobs.py` | 時間のかかる処理をバックグラウンドで1件ずつ実行する | [§5.5](jobs.md#55-バックグラウンドのワーカーinstantale_modloaderjobs) |
| `modnpc.py` / `modfacility.py` | MOD が所有する NPC / 施設 | [§5.7](modnpc.md) / [§5.8](modfacility.md) |
| `npcs.py` | NPC の作成、キャラクターの状態の取得 | [§5.15](game-data.md#515-キャラクターの情報の取得instantale_modloadernpcs)、GAME.md [§2.23](../game/npc.md#223-npc-を作る) |
| `items.py` | 持ち物の読み書き、アイテムの生成・表示のイベント、レア度の段階 | [§5.7](modnpc.md) / [§3.3.40](items.md) |
| `ids.py` | ゲームの採番カウンタを使った id の取得 | [§3.2.3](shared-code.md) |
| `saves.py` | ディスク上のセーブと `world_data.json` の読み取り | [§5.16](game-data.md#516-セーブと-world_datajsoninstantale_modloadersaves) |
| `sounds.py` | 曲の保存場所と、戦闘曲の判別 | [§5.10](game-data.md#510-bgminstantale_modloadersounds) |
| `imagegen.py` | 画像生成の方式の違いを吸収して、画像を生成する関数をフックする | [§5.11](images.md#511-画像生成imagegen) / [§3.3.24](images.md#3324-画像の生成方法の選択imagegenmethods) |
| `i18n.py` | MOD の文字列の翻訳 | [§5.17](i18n.md) |
| `prompts.py` | ゲームのプロンプトを、言語に依存せずに書き換える | [§5.18](prompts.md) |
| `panels.py` | MOD のウィンドウを、ゲームの画面と同じ構成で描画する | [§3.3.17](panels.md#3317-ウィンドウのコンポーネントpanels) |

残りは、MOD どうしが同じイベント・同じ数値を共有するための連携 API で、一覧は [§3.2.3](shared-code.md) にある。

サブフォルダは3つある。
`lang/` はローダ自身の文字列の翻訳表、`data/` はプロンプトの地図（`prompt_map.json` と、手作業で修正した `prompt_map_fixes.json`。[§5.18](prompts.md)）、`assets/` はローダが画面に表示するアイコンを格納する。

## 1.3 探索と適用順は `discover()` が決める

ローダ・GUI・静的検査の3つが、同じ関数を呼ぶ。
同じ規則をほかの場所に実装しない。
この関数はファイルを読むだけで、MOD のコードは import しない。

```python
found = instantale_modloader.discover()      # ゲームのプロセス内でもプロセス外でも同じ結果
```

| キー | 内容 |
|---|---|
| `order` | 有効な MOD。適用順（`after` / `before` も解決済み） |
| `listed` | 一覧に表示する順。無効な MOD も宣言された位置に残る |
| `installed` | インストールされている MOD のすべて（フォルダ名順）。無効・非表示の MOD も含む |
| `disabled` | 順序ファイルの `"disabled"`。GUI のチェックボックスの状態はこの値で決まる |
| `manifests` | `{フォルダ名: mod.json の内容}`。無効な MOD も含む |
| `debug` | `"debug": true` の MOD。デバッグモードが OFF なら `order` に含まれない（[§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード)） |
| `debug_mode` | デバッグモードが ON か |
| `superseded` | `{フォルダ名: 取り込んだゲームのバージョンか MOD}`。`order` から除く条件は `debug` と同じ（[§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード)） |
| `wip` | 開発中（9xx）の MOD（[§2.6](workflow.md#26-開発中の-mod900番台)） |
| `local` | `local/` から読んだ MOD（[§2.6.2](workflow.md#262-配布する予定の無い-modlocal)） |
| `dirs` | `{フォルダ名: 親フォルダのパス}`。`runtime/mods` か `local/` |
| `mods_dir` | `runtime/mods` のパス |
| `problems` | 宣言と実体の不一致を説明する文のリスト |
| `notes` | 対応の不要な通知のリスト（開発環境専用の順序ファイルを使っている、など） |

`problems` と `notes` を分けているのは、未公開の MOD を開発環境で使っている間ずっと警告が表示されると、実際の不一致を見落とすため。
`check_mods.py --strict` は `notes` も問題として数える。

### 開発環境専用の適用順（`load_order.local.json`）

公開前の MOD を開発環境で使うときに作成する。
このファイルが存在すれば、`load_order.json` の代わりにこのファイルだけを読む（2つの内容は統合しない）。
使用中の順序ファイルのパスは `instantale_modloader.order_path(mods_dir)` が返す。

開発中の MOD を `load_order.json` に書かない。
そのまま配布され、配布先では実体の無い記述になる。

| 場所 | 配布物への混入を防ぐ処理 |
|---|---|
| `.gitignore` | `load_order.local.json` を git の管理対象から除外する |
| `tools/gui.py` | `order_path()` が返すファイルに書き戻す |
| `make_dist.bat` | `load_order.json` に記載の無い MOD のフォルダを、配布物から除外する |

## 1.4 注入のタイミング

`tools/watcher.py` は新しいプロセスを検出すると、次の順に条件を待ってから注入する。

1. `Py_IsInitialized` をリモートスレッドで呼び、インタプリタの初期化が完了したことを確認する
2. 可視のウィンドウが表示されるのを待つ。Kivy が起動し、`__main__` の実行が完了したことの目安になる

これより早く注入すると、フックする対象がまだ存在しない。

ウィンドウが表示された直後は、ゲームが DLL を読み込んでいる途中で、`CreateToolhelp32Snapshot` が `ERROR_BAD_LENGTH` で失敗することがある。
Python では `PermissionError: [WinError 24]` が発生するが、権限の問題ではなく、時間をおいて再試行すれば成功する。
`injector._snapshot()` は、このエラーのときだけ 0.1 秒間隔で最大 20 回試行する（`test_injector_snapshot.py`）。

## 1.5 ログの世代管理

`tools/logrotate.py` が注入の直前に、`out/` 直下の `*.log` と `*.jsonl` を `名前.log.1` / `名前.jsonl.1` に改名する。
保存する世代の数は `KEEP_GENERATIONS`（既定 1）。

- `out/test/`・`out/recon/`・`status.json`・`state/` は対象外
- 複数回の注入にまたがって集計するときは、世代管理を OFF にする（`settings/loader.json` の `log_rotate`。GUI から切り替えられる）
- `watcher.py` は、監視の開始時点で既に実行中だったゲームには、ログを改名せずに注入だけを行う。注入済みのプレイの記録が途中で分割されるのを避けるため。`--once` のときは改名する

改名を `boot()` で実行しないのは、`boot()` が保留した対象の再適用（[§3.4](lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)）でも呼ばれ、1回のプレイの記録が途中で分割されるため。

## 4.1 フックが適用される呼び出し・適用されない呼び出し

| 書き方 | 適用されるか |
|---|---|
| `mod.func = new` | 適用される。コンパイル済みのコードも、グローバル変数はモジュールの辞書から参照する |
| `Cls.method = new` | 適用される。Nuitka のクラスは通常の `type` |
| `from x import y` でほかのモジュールに複製された名前 | そのままでは適用されない。`patch()` / `wrap()` が、元の関数と同じオブジェクトを参照しているグローバル変数を検索し、新しい関数に張り替える（`alias_scan=True` が既定） |
| 1つのコンパイル済み関数の中でローカルに解決された呼び出し | 適用されない。呼び出し元の関数全体を差し替える |

張り替えの検索範囲は、ゲーム自身のモジュールと、対象と同じトップレベルのパッケージだけ。
ゲームには約 4200 のモジュールが含まれ、全モジュールを走査すると時間がかかるうえ、同じオブジェクトを参照しているだけの無関係な名前まで張り替えてしまう。
全モジュールを走査するときは `alias_scan="all"` を渡す。

モジュールを走査するコードは `patch.loaded_modules()` を使う（[§2.3](workflow.md#23-静的検査toolscheck_modspy)）。

## 4.2 テストで identity 比較を使わない

フックの前に `before = Cls.method` をグローバル変数に保存しても、フックの後の `Cls.method is not before` は成立しない。
別名の張り替えが、テスト側の `__main__` のグローバル変数にも及ぶため（テストを直接実行したときの `__main__` はテスト自身で、`GAME_TOPLEVEL` に含まれる）。
代わりに、ラッパーの層の数と呼び出しの結果を確認する。

## 4.3 テストのクラスをグローバル名から派生させない

直接実行したときの `sys.modules['__main__']` はテスト自身なので、`main.InstantaleApp = app_cls` はテストのグローバル変数を書き換える。
`type("InstantaleApp", (InstantaleApp,), {})` と書くと、2回目以降は前回の派生クラスを継承し、前のテストのフックが積み重なる。
基底クラスは `BASES` のような辞書に保存しておく。

## 8. 制限

| できないこと | 補足 |
|---|---|
| import 時に実行されるコードへのフック | 注入はゲームの起動後。実現するには、`python310.dll` のプロキシ DLL で `Py_InitializeEx` をフックする方式が必要になる（MSVC と管理者権限が必要で、Epic Games のファイル修復で元に戻る） |
| 推論が GIL を長時間占有している間の、即時の注入 | 30 秒で待機を打ち切って「保留」を返すが、スタブは GIL を取得した後に最後まで実行される。GUI は `status.json` の更新を待ち、CLI の終了コードは 0 |
| ネイティブクラッシュの記録 | Python の例外ではないので、`crash_log.txt` にも `001_` のログにも記録されない。`%LOCALAPPDATA%\CrashDumps\instantale.exe.*.dmp` を cdb か WinDbg で解析する |
| 選択肢の2ページ目以降で、「戻る」の枠を識別すること | 未確認。「次」の枠（値は `'next'`）は確認済みで、`ui.pressed_entry` は値が整数でない枠に `None` を返す（GAME.md [§2.2](../game/ui.md#22-選択肢ボタン)） |

`choices`（[§3.3.14](choices.md)）を使わずに追加したボタンは、セーブに残ることがある。
ボタンの `spec` にゲームの既存のクラスを指定していればエラーにはならないが、MOD なしで押しても何も起きない。
