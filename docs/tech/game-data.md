# キャラクター・セーブ・更新の監視・BGM

| モジュール | 役割 | 節 |
|---|---|---|
| `npcs` | キャラクターの状態と人生の記録を取得する | §5.15 |
| `saves` | ディスク上のセーブと `world_data.json` を読む | §5.16 |
| `sounds` | BGM のフォルダとファイルを判別する | §5.10 |
| `drift` / `title_version` | ローダが自動で実行する。MOD が呼ぶ関数は無い | §5.13 / §5.14 |

## 5.15 キャラクターの情報の取得（`instantale_modloader.npcs`）

NPC の作成（`make_npc`）は GAME.md [§2.23](../game/npc.md#223-npc-を作る)、好感度の読み書き（`affinity_value` / `affinity_of` / `set_affinity`）は GAME.md [§2.25](../game/conversation.md#225-会話の記憶current_log--relationship--life_log)、LLM が書いた項目を整形する `clean_*` は [§3.2.3](shared-code.md) を参照。

```python
from instantale_modloader import npcs

npcs.is_dead(character)                     # 死亡しているか。取得できなければ False
npcs.player_row(holder)                     # relationship["player"] の辞書（コピーではない）。無ければ None
npcs.hit_points(character)                  # (現在の体力, 最大)。取得できなければ None
npcs.status_names(character)                # 付いている状態（Character.status）の名前の一覧。良い効果も含む
npcs.relationship_marks(holder)             # 主人公との関係（「同行中」など）の一覧。画面に表示する用。重複は除く
npcs.life_log(app, character)               # 人生の記録の辞書（{"460日前-416日前": 文, …}）。取得できなければ {}
npcs.life_log_text(app, character, limit=None)   # 同じ記録を、プロンプトに載せる文字列にしたもの。取得できなければ空文字列
npcs.LIFE_LOG_MODULE                        # 記録を組み立てるゲームの関数があるモジュール（scripts.llm.context_manager）
npcs.add_life_record(app, character, text, mark="〈労働の記録〉")   # 人生の記録に1件追加する。追加したら True
```

| 関数 | 仕様 |
|---|---|
| `is_dead` | ゲームのキャラクターの `config['is_dead']`（GAME.md [§2.22](../game/npc.md#222-npc-の退場は-configis_dead)）と、modnpc のキャラクター（[§5.7](modnpc.md)）の属性 `is_dead` の両方を調べる。セーブの辞書も渡せる。引数が None（キャラクターを取得できなかった）のときも False を返すので、死亡とみなすかは呼び出し側が決める |
| `player_row` | 実行時のキャラクターとセーブの辞書のどちらも渡せる。辞書そのものを返すので、書き換えるとキャラクターのデータが変わる。無いときに辞書を作ることはしない |
| `life_log` | ゲームの `get_life_log_text(app, character)` を呼ぶ。関数名に反して戻り値は辞書（GAME.md [§2.25](../game/conversation.md#225-会話の記憶current_log--relationship--life_log)）。例外はログに記録しない |
| `life_log_text` | `life_log` の戻り値を `str()` で文字列にする。`limit` 文字を超えたら切り詰めて「…」を付ける |
| `add_life_record` | `character.life_log` に、ゲームと同じ形式の `{"day_start", "day_end", "summarized_count": 0, "content": mark + text + 改行}` を1件追加する。`start` / `end` を省略すると今日の日付（`ui.game_day`）になる。`life_log` を持たないキャラクター・取得できない日付・空の文では、追加せずに False を返す |

`add_life_record` の `text` と `mark` は、世界の言語（`i18n.context().world`）で書く。
ゲームは、この記録を翻訳せずに LLM へ渡す。

この節のテストは `test_parts_misc.py`。

## 5.16 セーブと `world_data.json`（`instantale_modloader.saves`）

`world_data.json` は世界ごとに1つあり、実行時の `app.world_dict` の元になる（検証の記録では「骨格」と呼ぶ）。
`saves` は、ゲームのプロセスの外（`tool.py`・`tools\`）でも中でも使える。

```python
from instantale_modloader import saves

saves.save_path(world)          # saves\<world>\savedata.json のパス
saves.read_save(world)          # そのファイルの内容の辞書。読めなければ None
saves.world_data_path(world)    # worlds\<world>\world_data.json のパス（save_path に対応する）
saves.read_world(world)         # そのファイルの内容の辞書（app.world_dict の元）。読めなければ None（read_save に対応する）
```

| 関数 | 動作 |
|---|---|
| `data_dir()` | ゲームのデータのフォルダ（`saves\` と `worlds\` の親）を返す |
| `list_worlds()` | セーブのあるフォルダ名の一覧を返す。セーブは読まない |
| `world_names()` | `[(世界名, フォルダ名), …]` を返す |
| `decode(raw)` | 難読化されたファイルの内容を辞書に変換する。読めなければ None を返す |

- `world` はフォルダ名で、世界名と異なることがある。対応は `world_names()` で調べる
- データのフォルダを変えるときは `base` を渡す。省略すると `data_dir()` を使う
- 呼ぶたびにディスクから読む。読み直しを省くには、呼び出し側でキャッシュする
- `world_data.json` は読み取り専用とする。MOD からは書き換えない（[§6.4](../TECH.md#64-ゲームのデータと状態)）

この節のテストは `test_parts_misc.py`。

## 5.10 BGM（`instantale_modloader.sounds`）

```python
from instantale_modloader import sounds

root = sounds.game_root(("Assets", "sounds", "musics", "battle"))   # ゲーム本体のフォルダ。無ければ None
sounds.is_battle_track(src)     # `/musics/battle/` の下のファイルか。パスの区切り文字と、大文字と小文字は区別しない
sounds.coerce_weight(value)     # 重みを 0 以上の数値に変換する。変換できない値は 0、True は 100
sounds.audible(sound)           # その Sound が再生中か（再生中のチャンネル数で判定する）
sounds.EXTENSIONS / sounds.MUSIC_SUBDIR / sounds.BATTLE_DIR_MARK
```

- `game_root` は、カレントディレクトリ → 実行ファイルのフォルダ → `sys.prefix` の順に調べ、引数で渡したフォルダを含む最初の場所を返す
- BGM の一覧を作る関数は無い。読み込むフォルダが MOD ごとに異なるため
- 設定画面（`tool.py`）はローダを import できないことがあるので、拡張子の一覧（`EXTENSIONS`）を自分で定義する

## 5.13 ゲームの更新の監視（`instantale_modloader.drift`）

ゲームが更新されると、フック対象の名前は残っているのに、MOD が機能しなくなることがある。
この種の変化は、起動時のレジストリの `UNRESOLVED`（[§3.7](lifecycle.md#37-どの-mod-がどこをフックしたかレジストリ)）には出ない。
ローダは、`boot()` の終わりからこれを監視する。

| 監視の対象 | 間隔 | 検出の条件 | 検出したときの動作 |
|---|---|---|---|
| ゲームの更新 | `boot()` のたび | recon が、前のバージョンとの差分を書いている（`changes.json`。GAME.md [§1.1](../game/recon.md#11-リコンの一覧outrecon)） | 7日間（`REPORT_DAYS`）報告する。引数の変化が無くても報告する |
| 引数の変化・対象の消失 | `boot()` のたび | recon が書いた関数の変化に、MOD がフックした対象が含まれる | 7日間報告する。直接フックした MOD は `mods`、連携 API に登録した MOD は `gates` に入る（[§3.7.2](lifecycle.md#372-プロセスの中から問い合わせる)） |
| ラッパーの消失 | 5秒（`AUDIT_SECONDS`） | この世代で適用したラッパーが、対象の現在の値に含まれていない | 2回続けて検出したら適用し直す（`patch.reapply`。対象ごとに `HEAL_LIMIT` 回まで） |
| 書き換えの不一致 | 60秒（`FLUSH_SECONDS`） | `llm.wrap_outgoing` の書き換えが、前のバージョンでは3回以上一致し、今のバージョンでも5回以上一致する見込みなのに、1回も一致していない | 報告する |

- 報告先は `modloader.log` の `drift:` の行と、`status.json` の `drift`（`update` / `lost` / `signatures` / `rewrites`）。GUI の警告欄には、デバッグモードのときだけ表示する
- `unload`（[§3.10](lifecycle.md#310-パッチを解除するunload)）は、ラッパーを解除する前に監視を停止する
- 監視を無効にするには、`settings/loader.json` を `{"drift_watch": false}` にする。ラッパーの適用し直しだけを無効にするには、`{"drift_heal": false}` にする（次の注入から有効）

| 実装 | 理由 |
|---|---|
| ラッパーの消失は、1回目は記録するだけにする | ゲームが関数を差し替えている途中の可能性がある |
| ゲームのラッパーは、`__wrapped__` とクロージャのセルもたどる | その中に MOD のラッパーが残っていれば、機能している |
| ラッパーの記録（`patch.placements()`）は、対象・MOD・フックのモジュール・フックの名前をキーにする | 適用し直しても重複しない。`watch_aliases`（[§5.3](llm.md#53-llm-の共通モジュールllm)）がラップし直した分とも重複しない |
| ゲーム側の情報（バージョンのキー `recon.build_key`、関数の変化）は recon が保持する | `drift` は MOD との照合だけを担当する |
| 報告の期限 `until`（`report_until`）を `update` と `signatures` に含め、期限を過ぎた行は GUI が除く | ローダが期限を確認するのは注入のときだけ |
| 書き換えの回数は `recon_history/drift/rewrites.json` に、MOD・リクエストの種類（クラウドは `manager_name`、ローカルは `*`）・バージョンごとに保存する | 比較には前のバージョンの回数が必要 |
| 今のキーの先頭に `<そのキー>\|` として含まれるキーは、前のバージョンとして選ばない | キーに要素を追加すると、同じバージョンが別のバージョンに見え、不一致を誤って報告する（VERIFICATION.md [§3.175](../verification/3.175.md)） |

この節のテストは `test_drift.py` と `test_recon_archive.py`。
検証の記録は VERIFICATION.md [§3.101](../verification/3.101.md)。

## 5.14 タイトル画面のバージョン表示（`instantale_modloader.title_version`）

タイトル画面の右上に `modloader vX.Y.Z` を1行で表示する。
ローダはゲームの見た目をほかに変えないので、注入に成功したかをこの表示で確認できる（README.md [§1](../README.md#1-導入)）。

- 表示には `ui.on_title_screen` / `ui.corner_label`（[§5.1.3](ui.md#513-用途別の一覧)）を使い、`order` は 0。同じ隅に表示する MOD は、より大きい `order` を指定して内側に配置する（`136_`）
- 内蔵の llama.cpp か任意の OpenAI 互換サーバーを使っているときは、その下に `LLM: <モデル名>` を表示する。モデル名は注入時に `llm.local_model_name()`（[§5.3](llm.md#53-llm-の共通モジュールllm)）で1回だけ取得する。クラウドのモデル名は `136_` が同じ位置に表示する
- 注入の成否を確認するための表示なので、無効にする設定は無い

この節のテストは `test_title_version.py`。
