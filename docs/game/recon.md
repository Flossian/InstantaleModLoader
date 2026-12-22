# ゲームの調査方法

ゲームのソースコードは読めないので、実行中のゲームから書き出した一覧と記録を使って調査する。

## 1.1 リコンの一覧（`out/recon/`）

`000_recon` が注入のたびに書き出す。
フックする対象の名前は `targets.txt` で検索する。

| ファイル | 内容 |
| --- | --- |
| `targets.txt` | `module:qualname(signature)` 形式の一覧。`module:qualname` の部分を `@ctx.wrap` の引数に使う |
| `game_modules.txt` | ゲーム自身のモジュールの全属性 |
| `modules.json` | 全モジュールの一覧（`bases` / `mro` を含む） |
| `signatures.json` | ゲーム自身の関数の `{"module:qualname": "(引数)"}` |
| `build.json` | 一覧を書き出したゲームのビルド（バージョンと sha256） |
| `summary.txt` | 環境・`sys.path`・モジュールの件数 |
| `bug_sites.txt` | `crash_log.txt` のクラッシュに関わるモジュールの関数とクラス、キーワード検索の結果 |

起動直後の一覧には、まだ import されていないモジュールが含まれない。
一覧に無い関数が削除されたかどうかは、しばらくプレイした後の一覧で判断する。

### バージョンごとの履歴（`recon_history/`）

ゲームの更新の前後を比較するための記録で、配布フォルダの直下にある。

| パス | 内容 |
| --- | --- |
| `current/` | 基準の一覧。今のビルドで、読み込み済みのモジュールが最も多かったもの |
| `current/changes.json` | 前のバージョンからの関数の変化。`since` / `identity` / `functions`（`kind` / `key` / `before` / `now`）/ `detected_at` |
| `<バージョン>_<日付>.zip` | 退避した以前の基準。退避の理由は zip の中の `archive_reason.txt` にある |
| `drift/` | `drift` の記録。recon は読み書きしない |

基準を退避する条件は2つ。

| 理由 | 条件 |
| --- | --- |
| `build changed` | 識別情報（`IDENTITY_KEYS`）が1つでも異なる。Epic のバージョン・`game_version`・exe のサイズと sha256・同梱の llama-server・Python・Kivy |
| `functions changed (N)` | 識別情報は同じで、基準に含まれるモジュールの関数が削除・追加されたか、引数が変わった |

| モジュール | 役割 |
| --- | --- |
| recon（`recon.py`・`000_recon`） | ゲーム側の情報の記録。バージョンの識別（`build_identity` / `build_key`）、バージョンごとの全関数、前のバージョンからの変化 |
| drift（`drift.py`） | MOD との照合。更新の通知、フックした対象の引数の変化、ラッパーの解除、一致しなくなったプロンプトの書き換えを検出する（TECH.md [§5.13](../tech/game-data.md#513-ゲームの更新の監視instantale_modloaderdrift)） |

### 設計の理由

`recon.py` を変更するときに参照する。

| 設計 | 理由 |
| --- | --- |
| どちらか一方が None の識別情報は比較しない（`app_version` を除く） | 起動直後の注入では `game_version` などを取得できず、同じバージョンでも退避が増えた（VERIFICATION.md [§3.100](../verification/3.100.md)） |
| exe の sha256 を比較する。値は `recon_history/exe_digest.json` にキャッシュする（`recon.exe_digest`） | Epic 以外ではバージョンの名前を取得できず、サイズの変わらない更新を検出できない。exe は約700MB で、計算に0.5〜1秒かかる |
| 今回の一覧のほうが読み込み済みのモジュールが多く、変化が関数の追加だけなら退避しない（`update_current`） | 基準が、モジュールの import の途中で書き出された一覧だっただけ |
| MOD・ローダが追加した関数と、一覧に載ったモジュールの中で定義されていない関数は比較しない | プレイの開始後に代入されるものや、LLM の接続先によって変わるものがある |
| 別の記録に内容がすべて含まれる記録は残さない（`_redundant`） | 起動直後の記録が増え続ける |
| バージョンごとに1本は必ず残し、同じバージョンの2本目以降を `SNAPSHOT_KEEP = 20` 本まで残す | 古い順に削除すると、古いバージョンの記録が失われる |
| バージョン間の比較には `targets.txt` を使い、読み込まれていないモジュールは対象にしない（`build_changes` / `function_diff`） | 古い zip に `signatures.json` が無い |

## 1.2 ゲーム自身のモジュール

```python
__main__                       instantale.py。ゲーム本体のクラスの多くはここで定義されている
scripts                        scripts.hud.* / scripts.llm.* / items / functions ほか
                               scripts.save_codec, scripts.steam.server_process
Embedding, image_generation, llama_cpp_runtime_completion, sidecar_process
save_area_json, save_world_json, api_key_manager, build_type, sdcpp_cuda
```

`__main__` は `sys.stdlib_module_names` に含まれる。
標準ライブラリのモジュールをまとめて除外すると、ゲーム本体も除外される。

## 1.3 一覧に含まれないもの

| 見つからないもの | 参照先 |
| --- | --- |
| 関数の中で定義された関数（`send_request_on_id` など。トレースバックにだけ現れる） | 外側の関数（`send_request` / `send_request_with_no_structure`） |
| クラスのメソッド（`set_ai_models` / `show_world_choice` など。モジュールの属性だけを検索すると見つからない） | `game_modules.txt` |
| 名前を推測して検索した属性 | `vars(obj)` をすべて出力する。HUD の選択肢の文字列は `texts` でも `labels` でもなく `hud.buttons[i].text` にある（[§2.3](ui.md#23-選択肢を変える手順)） |

## 1.4 環境の基本値

| 項目 | 値 |
| --- | --- |
| ゲーム本体 | `<Epic のライブラリ>\Instantaleq6Ve7\instantale.exe`。フォルダ名は固定、ライブラリの既定は `C:\Program Files\Epic Games` |
| 実行環境 | CPython 3.10.11 / Kivy 2.3.0 / SDL2。Nuitka でコンパイルされている |
| `game_version` | `014`（`__main__.get_game_version()`）。Epic の `AppVersion`（`main_026` など）とは別の値 |
| Epic のバージョンとインストール先 | `%PROGRAMDATA%\Epic\EpicGamesLauncher\Data\Manifests\*.item` の `AppVersionString` と `InstallLocation`。ゲームを起動せずに取得できる |
| セーブ | `%LOCALAPPDATA%\Darmabeko\Instantale\` |
| クラッシュログ | `<ゲームdir>\crash_log.txt`。ゲームの更新で削除されることがある |
| LLM の入出力の記録 | `<ゲームdir>\output_data\<世界>\<PC>\<manager>\N.json` |

## 3. 調査手法

### 関数と引数の調査

| 手法 | 手順 |
| --- | --- |
| 純粋関数は総当たりで定義域を割り出す | 副作用の無い関数を、実行中のゲームのプロセスで、引数の値を順に変えながら直接呼ぶ。`get_npc_employ_price` の有効範囲 `0..76` は、この方法で判明した。副作用のある関数（`place_existing_item` など）には使わない |
| ゲーム自身のヘルパを探す | `targets.txt` を `clamp` / `max` / `validate` / `generate` / `get_` で検索する。ゲームが別の経路で使う関数を呼び出せば、値を独自に決めずに済む |
| ゲームが生成した `PhaseSpec` を読む | マネージャが実際に受け取る引数が入っている |
| `output_data/` の記録で検証する | ゲームが LLM へ送った `messages` が保存されている。プロンプトを書き換える処理を、ゲームを起動せずに全件へ適用して検証できる。`111_` などを導入した後の記録は、書き換え後の内容になる（VERIFICATION_LOG.md [§2.43](../verification/2.43.md)） |

### 不具合の調査

| 手法 | 手順 |
| --- | --- |
| `__getattr__` で `AttributeError` の発生箇所を特定する | 通常の属性参照が失敗した後にだけ呼ばれるので、参照元のフレームと行番号を取得できる |
| 辞書はキーとキーの型を記録する（`frames.repr_value`） | `KeyError` の原因が分かる。値を確認したいときは、値も出力する |
| 状態は変化したときだけ記録する | 毎秒20回ほど確認しても記録の量が増えず、非同期処理の途中の状態を取得できる |
| 症状をもとに判定条件を書く | どの処理が原因か分からなくても修正できる（再生中の音を pygame から取得する、など） |
| 発生頻度の低い不具合は、正常な呼び出しのデータを記録する | 再現を待たなくてよい |

### MOD がまだ必要かの判定

フックする前の元の関数を保持しておき、注入のたびに総当たりで呼び出して結果を記録する（実装例は `101_` の `upstream:` の行）。

- 記録だけにして、MOD を自動で無効にしない。判定の方法が誤っていると、修正が通知なしに無効になる
- 再注入のときに保持した関数は、前回のラッパーのことがある。`__original__` を最下層までたどってから呼び出す
- 総当たりできない対象は、修正処理が実行された回を記録する

### ゲームを起動しない検査

偽の app / `PhaseSpec` / マネージャ / Clock で構成する。
偽の `on_button_press` も、本物と同じ処理（`getattr(__main__, cls_name)(app, *args)` を `process_choice` へ渡す）にする。
コールスタックを参照する MOD は、実際のゲームと同じ呼び出し元から呼び出す。
