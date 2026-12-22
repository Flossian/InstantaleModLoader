# GAME: Instantale 内部リファレンス

実機で確かめた「ゲームがどう動いているか」。
MOD を書くときに要る、Instantale そのものの構造・語彙・作法を集める。

- ローダの仕組みと MOD の書き方は [TECH.md](TECH.md)
- 遊ぶだけなら [README.md](README.md) と [MODS.md](MODS.md)
- 検証状況と未確認項目は [VERIFICATION.md](VERIFICATION.md)、実測の記録は [VERIFICATION_LOG.md](VERIFICATION_LOG.md)

TECH.md は「このローダで MOD をどう書くか」（他のゲームにも通じる話）、こちらは「Instantale が何をしているか」（このゲーム限定の事実）を扱う。
ゲームが更新されて食い違うのはこちらだけ。

> ここに書いてあるのはすべて実測で、ソースは読めない（Nuitka standalone）。
> 推測は書かず、確かめていないことは VERIFICATION.md の未確認項目に置く。
>
> 節番号は他の md とソースから参照されている。欠番になっても詰めない。

---

## 1. パッチ対象の見つけ方

### 1.1 リコン成果物 (`out/recon/`)

ソースが読めないので、正確なパッチ対象名はここから得る。
`000_recon` が注入のたびに書き出す。

| ファイル | 内容 |
| --- | --- |
| `targets.txt` | `module:qualname(signature)` 形式。`@ctx.wrap` にそのまま貼れる（1,635件。main_025 のダンプ） |
| `game_modules.txt` | ゲーム自身のモジュールの全属性ダンプ（擬似ソース） |
| `modules.json` | 全モジュールの機械可読インベントリ（`bases` / `mro`） |
| `build.json` | このダンプがどのビルドを見たものか（版と sha256） |
| `summary.txt` | 環境・`sys.path`・モジュール census |
| `bug_sites.txt` | crash_log.txt の各クラッシュ地点のプローブ |

`out/recon/` は毎回上書きされるが、`build.json` と突き合わせて `IDENTITY_KEYS`（`app_version` / `game_version` / `exe_size`）が1つでも違えば
上書き前に `recon_history/<版>_<日付>.zip`（`out/` の外、配布フォルダ直下）へ退避される（前の記録が無いときも「別のビルド」扱い。`recon.py` の `_same_build`）。
ビルドの識別情報には 2026-10-14 から、同梱の llama-server の版（`bin\llama-*` のフォルダ名）・Python・Kivy の版も入る。
2026-10-16 から exe の sha256（`exe_sha256`）も入る。
Epic 以外の入手経路では版の名前が取れず、大きさの変わらない更新（中身だけの直し）を `exe_size` では見分けられないため。
exe は約700MB で、ハッシュに0.5〜1秒かかるので、場所・大きさ・更新時刻が同じなら `recon_history/exe_digest.json` のキャッシュを使う（`recon.exe_digest`）。
それより前の記録にはハッシュが無いので、無い側があれば比べない。
基準（下）にハッシュが無ければ、置き換えない回でも書き足す（基準は長く遊んだ回のもので、起動直後の走査では置き換わらないため）。

退避の元は `recon_history/current/`（基準）で、今のビルドで見た中でいちばん多くのモジュールを読み込んだダンプを置く（`recon.update_current`）。
次のどれかのとき、基準を `<版>_<日付>.zip` に固めて退避する。
理由は zip の中の `archive_reason.txt` にある。

| 理由（`archive_reason.txt` の1行目） | 条件 |
| --- | --- |
| `build changed` | 識別情報のキーが1つでも違う（版の表記が同じでも、同梱の llama-server・Python・Kivy が替われば入る） |
| `functions changed (N)` | 識別情報が同じで、今回のダンプが基準と同じかそれ以上に読み込んでいて、基準にあったモジュールの中で関数が消えた・引数が変わった・増えた。今回のほうが多く読み込んでいて「増えた」だけのときは入れない（起動直後の基準は `__main__` を組み立てている途中のため） |

関数は `signatures.json`（ゲーム自身の関数の `{"module:qualname": "(引数)"}`）で比べる。
次のものは入れない。

- MOD・ローダが足した関数
- ローダが置いた名前（`_instantale…`。注入のときの `__main__._instantale_modloader_bootstrap` など）
- その場所で定義されていない関数（ゲームが遊び始めてから `Item.set_callback` で代入するもの、`llm_manager.send_request` のように LLM の接続先の部品から import したもの）

同じビルドの記録どうしで、片方の関数（`targets.txt` の名前と引数）がすべてもう片方に含まれていれば重複として扱う（`recon._redundant`）。
起動直後の読み込み途中の記録と、中身の同じ記録が該当する。
退避の前に重複なら作らず、刈り込みでも先に削除する。
LLM の接続先が違う回（ローカルとクラウド）は、読み込まれる部品と `send_request` の引数が違うので、どちらも残る。
退避は版ごとに1本（いちばん大きい zip）を残し、同じ版の2本目以降を `SNAPSHOT_KEEP = 20` 本まで残して古いものから消す。
版を問わず古い順に消すと古い版の記録が無くなる（main_024 の記録はそれで失われた。VERIFICATION.md §3.100）。
`game_version` だけはゲームに問い合わせて取るので、起動直後の注入では取れない（None）。
どちらかが None なら `game_version` は比べない（VERIFICATION.md §3.100）。
更新の前後で `targets.txt` を突き合わせれば、増えた対象・消えた対象が分かる。

版をまたいだ比較は、基準を置き換えるたびに recon が自分で行う（`recon.build_changes`。2026-10-15 から）。
相手は、別のビルドの記録のうち最も新しく退避された版の、関数をいちばん多く含む zip。
比べるのは `targets.txt`（古い zip には `signatures.json` が無いため）で、読み込まれていないモジュールの関数は「消えた」と数えない（`function_diff`）。
結果は `recon_history/current/changes.json`（`since`・`identity`・`functions` の `kind` / `key` / `before` / `now`・`detected_at`）に置く。
`detected_at` は同じ相手との比較が続くかぎり引き継ぐ。
初めて書くときは、前の版の記録のうち最後に退避した zip の更新時刻（版が替わった最初の起動）にする。
`changes.json` より前のローダで更新をまたいだときに、ローダを入れ替えた日を更新の日と取り違えないため。
main_025 → main_026 を実物で比べると、消えた10・変わった13・増えた15だった。
このうち MOD がフックしている対象は11件で、§1.5 の8件に加えて、4つの部品の送信関数の引数が変わった（`model=None` が `max_tokens` の前に入った）。

役割の分け方:

| 持ち主 | 持つもの |
| --- | --- |
| recon（`recon.py`・`000_recon`） | ゲーム側の事実。どの版か（`build_identity` / `build_key`）、版ごとの全関数の記録、前の版からの関数の変化（`changes.json`） |
| drift（`drift.py`） | MOD との突き合わせと遊んでいる間の監視。`changes.json` から更新されたこと自体と、MOD がフックした対象の引数の変化を通知する・ラッパーの外れ・プロンプトの書き換えの空振り（TECH.md §5.13） |

`recon_history/drift/` は drift の記録（版ごとの書き換えの当たり数）。
recon は zip と `current/` 以外に触らない。

### 1.2 ゲーム自身のモジュール

```python
__main__                       instantale.py、575ターゲット（main_025 のダンプ）
scripts                        scripts.hud.* / scripts.llm.* / items / functions ほか
                               scripts.save_codec, scripts.steam.server_process
Embedding, image_generation, llama_cpp_runtime_completion, sidecar_process
save_area_json, save_world_json, api_key_manager, build_type, sdcpp_cuda
```

`__main__` は `sys.stdlib_module_names` に含まれる。
単純に stdlib を除外するとゲーム本体が抜け落ちる（`recon.py` の `GAME_TOPLEVEL` はアローリスト）。

### 1.3 スキャンで見つからないもの

| 見つからないもの | 見る先 |
| --- | --- |
| ネスト関数（`send_request_on_id` はトレースバックに62回出るが `vars(module)` に無い） | 外側の関数（`send_request` / `send_request_with_no_structure`） |
| クラスのメソッド（`set_ai_models` / `show_world_choice` はモジュールレベルのキーワードスキャンで0件） | `game_modules.txt` |
| 属性名を推測して探したもの | `vars(obj)` を一度全部出す。HUD の描画先を `texts` / `labels` で探して見つからなかった実例がある（正解は `hud.buttons[i].text`。§2.3） |

### 1.4 環境の基本値

| 項目 | 値 |
| --- | --- |
| ゲーム本体 | `<Epic のライブラリ>\Instantaleq6Ve7\instantale.exe`（ライブラリの既定は `C:\Program Files\Epic Games`。フォルダ名はマニフェストの `MandatoryAppFolderName` で決まっていて、置き場所を変えても同じ） |
| ランタイム | CPython 3.10.11 / Kivy / SDL2 |
| `game_version` | `014`（`__main__.get_game_version()`）。Epic の `AppVersion`（`main_025`）は別系統 |
| ロード済みモジュール | 4226（うち 3212 が Nuitka コンパイル済み）／ゲーム自身は 67（main_025 のダンプ） |
| セーブ | `%LOCALAPPDATA%\Darmabeko\Instantale\` |
| クラッシュログ | `<ゲームdir>\crash_log.txt`。更新で消えることがある |
| LLM 入出力の記録 | `<ゲームdir>\output_data\<世界>\<PC>\<manager>\N.json` |

ゲーム内部のバージョンは実行時に問い合わせる。
Epic の `AppVersion` は `%PROGRAMDATA%\Epic\EpicGamesLauncher\Data\Manifests\*.item` の `AppVersionString` から、ゲームを起動せずに読める。
実際のインストール先も同じファイルの `InstallLocation` にある。

### 1.5 更新の記録

`game_version` は main_023 以降 `014` のまま据え置きで、上がっているのは Epic の `AppVersion` だけ（`main_023` → `024` → `025` → `026`）。
`python310.dll` は更新の前後で変わっていないので、注入の仕組みには影響が無い。

| 版 | ゲーム側の変化 | MOD 側 |
| --- | --- | --- |
| main_022 → 023 | `targets.txt` 1466 → 1585。自由生成施設（§2.21）・`scripts.save_codec`・Steam 認証・装備強化が増えた | 対応不要。28/28 適用、警告0 |
| main_023 → 024 | 賭博2種（ハイアンドロー / ロシアンルーレット）で 68 ターゲット増。起動処理の変更で全件適用までが 80秒 → 41秒 | 6件が「Reported by ModLoader」として取り込まれた（下記） |
| main_024 → 025 | `InstantaleApp.start_game` の 876 行が `experience_level=60` → `1` | `123_` が何もしなくなった（VERIFICATION_LOG.md §2.36） |
| main_025 → 026 | `targets.txt` 1644 → 1736（名前で数えて4件減・96件増）。雇用の交渉が `ConversationPhaseManager.resolve_employment` へ移り、`ConversationEmployManager` / `EmployEndManager` は `__init__` だけになった。増えたのは仲間の成長（`award_companion_growth`）・世界の一括生成（`scripts.llm.batch_worker`）・ロシア語（`scripts.llm.output_language`）・新しい提供元 Jev（`scripts.jev`）。同梱の llama-server が b7054 → b10642 で `--checkpoint-every-n-tokens` が無くなった | `127_` のフラグで llama-server が起動せずに落ちたので版4で直した。136/136 適用（VERIFICATION.md §3.100） |

#### 本体に取り込まれた修正の判定

症状が出ないだけでは、本体と MOD のどちらが直したのか区別できない。
判定はその MOD 自身のログのタグで行う。

| MOD | タグ | 判定 |
| --- | --- | --- |
| `107_fix_battle_flag_stuck` | `[FLAGFIX]` 0件で `in_battle` が下りている | 本体が直した |
| `106_fix_battle_bgm_restore` | `[BGMFIX]` 0件 | 本体が直した（但し書きあり） |
| `101_fix_npc_employ_price` | 上流プローブ＋リコン差分 | 本体が直した |
| `110_fix_character_name_path` | `[NAMEFIX]` 実ゲームで0件 | 本体が直した（§2.15） |
| `103_fix_eventlog_trim` | `[EVENTLOG]` 0件（イベント5回ぶん） | 本体が直した |
| `108_` | 無し | 判定不能。確かめる手段が無いので無効にした（VERIFICATION.md §3.8.1） |

次の3つは判定に手間が要った。

- `106_` … ログが注入のたびにローテーションするので「以前は出ていたタグが出なくなった」の形で比べられない。
  根拠は「症状が出ていない」＋「MOD が手を出していない」の2点だけ
- `101_` … 雇っただけでは確かめられない。
  clamp が0件 ＝ 難易度が有効域 0..76 に収まっていた ＝ 壊れる側の入力を通していない。
  76 超の NPC は出現を待つしかなく能動的に用意できない
- `103_` … 刈り込みの条件は `KEEP_TURNS = 3` 超えで、フィールドイベントは仕様上3ターンで決着する ＝ 1イベント単位では原理的に届かない。
  旧バグはイベントを跨いでログが育つものなので、複数回通して初めて差が出る

> **上流プローブ**（§3）。
> `101_` はフックする前の元の関数を保持しておき、注入のたびに `0..200` を総当たりして
> 上流の状態を `upstream:` 行に記録する。
> 能動的に起こせないバグはこの形でしか判定できない。
> ただし、何を測ったかをプローブ自身に確認させること。
> 再注入のときに保持した関数は、前回のラッパーのことがある（ラッパーを解除するのは `ctx.wrap` の中で、保持より後）。
> clamp 済みの関数はどの入力でも落ちないので、それを測ると誤判定する。
> `101_` は `__original__` を最下層までたどり、解除したラッパーの数と、
> 底にローダのマークが残っていないかを併せて記録する。

無効にするか残すかは、セーブに残るものを書き換えるかで決まる。
`110_` は名前を書き換えてセーブに保存するので、本体が直った後も残すと余計な書き換えになる。
`101_` のクランプや `102_` のような検出器は冪等・受動的なので、残しても害が無い（ただし `102_` / `108_` はその後どちらも `superseded` で無効にした。
§1.6 / VERIFICATION.md §3.8.1）。

> リコンの差分は、取った時点を揃えないと誤った結果になる。
> main_023 → 024 の突き合わせで85件が「消えた」ように見えたが、
> 実体はまだ import されていないだけだった（退避した main_023 は長時間プレイ後、
> main_024 は起動41秒後）。
> 増えた側だけが信用できる。減った側を読むなら同じくらい遊んだ状態で取り直す。

> `crash_log.txt` は main_023 への更新で消えた。
> 同梱されていた 114件（`100_` / `204_` が件数を根拠に挙げているもの）は `013` の記録で、
> 現物はもう無い。件数を根拠にする議論はこの境目を跨がせないこと。
> main_024 で復活したが、中身はこの環境で新しく積まれた2件だけ
> （どちらも `100_` が対象にしている終了時クラッシュで、注入前のセッションのもの）。

### 1.6 公式修正と MOD の重なり（main_023、実測）

`out/prompt_bloat.log` がローテーションしていない区間で前後を比べられた。

| MOD | タグ | 更新前 | 更新後 | 判定 |
| --- | --- | --- | --- | --- |
| `102_fix_prompt_dedup` | `[DEDUP]` | 3 | 0 | 不要（同じ操作を通して確認） |
| `103_fix_eventlog_trim` | `[EVENTLOG]` | 49 | 発火 | 引き続き必要 |
| `105_fix_schema_compact` | `[COMPACT]` | 359 | 継続 | 引き続き必要 |

`102_` は発生源で直っている。
更新前と同じメッセージ（ハッシュ一致）で、重複していた圧縮後のスキーマ system が2つ並ばなくなった。
`103_` が一時0件だったのは出番が来ていなかっただけで、`quest_event_log` が育つのはクエスト進行の後半なので町にいる間は0件のまま。
`105_` が削るのはプロンプト本文に埋め込まれたスキーマの repr（§2.12）で、ゲームが直した「再生成時の重複・増幅」とは別物。
`105_` は後に `127_` へ取り込み、コンテキスト長を共有する起動（`--parallel` 無し）のときだけ縮める形にした（VERIFICATION_LOG.md §2.3）。

`102_` は `superseded: main_023` で無効にした（`103_` は main_024 で同様）。
消さずに無効にするのは検出器として残すため。
無効にする直前の裏付けは、同じ `LlamaCppClient` 経路の `[COMPACT]` が349件出ているのに `[DEDUP]` は0件だったこと。
クラウド実行ではどちらもこの経路を通らないので、この突き合わせはローカルの記録でしか成立しない。

> 0件だけでは「不要になった」ことの証拠にならない。
> その操作を通していなければ、出番が来ていないのと区別が付かない。

### 1.7 起動直後に注入したときの見え方（更新とは無関係）

ゲームのモジュールがまだ揃っていないうちに注入すると、適用できない対象を保留にして、揃うたびに再適用する。
その途中の `patches:` の数だけを見ると、更新で壊れたように見える。

監視（`tools\watch.bat`）はウィンドウが出るのを待ってから注入する。
同じ日の起動3回とも次の3段階で、間隔も件数もほぼ同じだった（MOD 111本）:

| 注入からの時間 | patches | 保留 | 中身 |
| --- | --- | --- | --- |
| 0秒 | 288 / 210 target / 48 mod | 569 | `__main__` を組み立てている途中。保留のうち 400件が `__main__` の対象 |
| 8秒 | 881 / 397 / 106 | 9 | 残りは画像生成のモジュール（`image_generation.*` / `scripts.image_processing.*`）の import 待ち |
| 19秒 | 908 / 417 / 109 | 0 | 全件適用 |

- `boot complete: N/N mod(s) applied` は「フックできた」ことの証拠にならない（`apply()` が例外を出さなければその数になる）。
  見るのは次の行の `patches: N applied on M target(s)`
- 再注入は安全（`replacing a previous patch layer` が出て二重には掛からない）
- `__main__` の関数は、組み立ての途中だとまだ無い。
  `001_crash_recorder` が初回の `apply()` で `__main__.report_crash` を引けなかったのは 89セッション中77。
  その場で降りていた頃は、ブートが1回きりだった2つの pid で最後まで載らなかった。
  なので `001_` は現れるまで自分で待つ

### 1.8 クラウド LLM 経路ではプロンプト系 MOD が効かない

経路はプロバイダごとの `request_llm_inference_*` で、`LlamaCppClient` を通らない（§2.12）。
`111_` は v4 でプロバイダ非依存の `llm_manager` の別名をフックする形に置き換えて対処済み。
効かないことで実害があるのは `103_` だけ（`quest_event_log` の肥大はマネージャ層で起きるのでクラウドでも育つ）。
`102_` は本体が修正済み、`105_` の対象はローカル固有。
`301_` は `LlamaCppClient` を使っていないのでクラウドでも効く。
1本の MOD の中で半分だけ効く形もありうる（`llm_manager:quest_referee*` をフックした側は効く）。

ゲームの更新で増えた経路のうち、まだ通していないものは VERIFICATION.md §3.74 に置く。

---

## 2. ゲーム内部リファレンス

### 2.1 スレッド

`process_choice` はメインスレッドで呼ばれ、その中で `execute` を別スレッドへ渡して即座に返る。

- UI と pygame を触るのは Kivy の `Clock` から。
  `execute` の中から直接触らない
- Clock から押す実装が本来のボタン押下と同じ経路になる。
  自前でスレッドを立てる必要は無い
- 長い処理は `execute` の中で同期的にやりきる。
  そこからさらに別スレッドへ渡して即座に返すと、ゲームは行動が終わったと判断して操作を戻す
- 非同期に渡される処理を、呼び出しの前後で測ってはいけない。
  `process_choice` の前後は「最中」を捉えない（実測: `process_choice` は 2ms で返り、その 2ms 後に `elapse_days` が来て、`execute` が返るのは 5.7 秒後。VERIFICATION_LOG.md §2.50）

### 2.2 選択肢ボタン

```python
app.buttons = [{'text': '会話する', 'spec': PhaseSpec('DisplayTalkChoice', [])},
               {'text': '<NPC名>', 'spec': PhaseSpec('ConversationStartManager', ['73'])},
               {'text': '出る',     'spec': PhaseSpec('MovePhaseManager', ['20','134','7'])}]
app.to_display_buttons    # 表示中の文字列のリスト
app.display_button_map    # 表示位置 -> buttons の添字
app.choice_button_page    # ページ送りの現在ページ
app.refresh_choice_buttons(reset_page=True)
```

`PhaseSpec(cls_name, args)` はマネージャのインスタンスではなくその作り方。
押されると `getattr(__main__, cls_name)(app, *args)` が組み立てられ
`app.process_choice(それ, 文字列)` に渡る。
押された添字は `display_button_map` で引き直される（`ui.pressed_entry` が同じことをする）。
選択肢が1ページ（8枠）に収まらないときは最後の枠が `次` になり、`display_button_map` のその枠には添字ではなく文字列 `'next'` が入る（`206_` の記録: `['<int>'×7, 'next']`。`choice_button_page` は 0）。
整数でない枠はボタンではないので `ui.pressed_entry` は None を返し、`次` の押下はそのままゲームの処理へ渡る。
添字のまま `buttons[7]` を引くと、自前の一覧を出す MOD がページ送りを横取りする（VERIFICATION.md §3.50）。
2ページ目以降の枠の文字列（戻る側）は未実測。

> `app.function_correspond_to_input` は名前に反して対応表ではなく `PhaseSpec` 1個。
> 「いま自由入力を送ったら何を呼ぶか」を保持している。

自前のクラス名を `PhaseSpec` に書かない。
`PhaseSpec.to_dict()` が存在する ＝ ボタンはセーブに保存されうる。
自前のクラス名を書くと、MOD 無しで起動したときに `getattr(__main__, ...)` が失敗する（注入はプロセスと一緒に消えるので、これは必ず起きる）。

自前ボタンは、無害な既存クラス（`JustSetButtonToNormalPhase`）を spec に持たせて作る。
押下は `InstantaleApp.on_button_press` をフックし、ボタン辞書の独自キーで横取りする。
MOD は自分でフックせず、ローダの連携 API `choices` に預ける（TECH.md §3.3.14）。
文字列ではなく独自キー（マーク）で見るのは、同じ文字列のゲーム側ボタンを巻き込まないため。

自前で組む `PhaseSpec` は、引数の値まで実測で確かめたものに限る。
押された瞬間にゲーム側で実行されるので、こちらの `try`/`except` の外側。
引数を1つ間違えるとゲームが落ちる。

#### セーブに保存されるのは `text` と `spec` だけ

独自キー（マーク）は保存されない（実セーブ8件で確認）。
したがってタイトルへ戻る・ロード・再注入のあと、マークの無い自分のボタンが復元されている。
マークで重複を判定していると自分のものと見なせず、同じボタンが2つ並ぶ。
復元された方は spec が `JustSetButtonToNormalPhase` なので押しても無反応で、見た目は同じなのに片方だけ効かない。

ローダの連携 API `choices` は、保存の直前にマークの付いたボタンを記録し、ロードの後に同じ画面のボタンへマークを付け直す（TECH.md §3.3.14）。
付け直せなかったとき（連携 API の記録が無い・画面が違う）の備えとして、差し込む前に `ui.Screen.prune_stale(buttons, ラベル一覧)` を通す。
「自分のラベル（前方一致）」かつ「どの MOD のマークも無い」かつ「無害 spec」の3つが揃ったものだけを除く。

> 「自分のマークが無い」では足りない。
> `refresh_choice_buttons` をフックした掃除は画面が何であれ走るので、
> 他の MOD が今その場に出しているボタンも「自分のマークが無い」に見える
> （`302_` の `やめておく` が `309_` の確認画面のキャンセルを消していた）。
> 判定は「`mod_` で始まるキーが1つも無い」で行う（`ui.MARK_PREFIX` / `marked_by_a_mod`）。
> 掃除に使うラベルも、その MOD にしか無い文言だけにすること。

選択肢が左の4つに収まらないときは右の欄（`hud.right_button_layout`）が開く。
戦闘の情報欄（`hud.top_info_layout_battle`）と同じ矩形で、開いたまま戦闘に入ると敵の HP の表示に重なる。
戦闘に入った後で開いた右の欄は、戦闘の4つの選択肢を描画しても（`update_ui` → `update_button_texts`、`display_button_load(0)` でも）閉じず、戦闘の終わりまで重なったままだった（2026-10-05 の実機）。
閉じたのは、次の場面を開始したときの待機表示（`process_choice` の点送り）の始まり。
戦闘の外で `display_button_load` が右の欄を閉じた記録はある（VERIFICATION_LOG.md §2.60）。

閉じない理由は HUD 自身のフラグ（2026-10-08 の実機。VERIFICATION.md §3.91）:

- 右の欄を開け閉めするのは HUD の `update_button_texts`（`new_hud.py:2126`。戦闘の後に閉じた回の呼び出し元）。
  ただし HUD の `in_battle`（Kivy の BooleanProperty。監視は付いていない。`app.in_battle` とは別物）が立っている間は右の欄に触らない
- 戦闘に入るときはこのフラグが、前の画面の右の欄を閉じるより先に立つ。
  だから直前の選択肢が5つ以上だと、MOD が開始してもゲームが開始しても右の欄が残る（VERIFICATION_LOG.md §2.59 の「どちらでも起きる」）。
  戦闘の1手（`攻撃`）では opacity は一度も動かず、閉じたのは戦闘が終わってフラグが下りた後の `update_button_texts`
- 戦闘中に `app.in_battle` を下ろして呼んでも閉じない。
  HUD の `in_battle` をその1回だけ下ろして `update_button_texts(app, 今の選択肢)` を呼ぶと閉じ、敵の欄が元どおり見えた。
  ゲームが閉じるときも、中のボタン（`right_buttons`）は opacity 1・有効のままで、欄の `opacity` だけが 0 になる
- ローダの連携 API `choices` は、組み直しのたびに描画の終わりを待って、この形で閉じ直す（TECH.md §3.3.14）

場面の終わりの合図（`refresh_choice_buttons`）はワーカーのスレッドから来て、ゲームはその後のフレームで `update_ui` を通して選択肢を描画する。
合図の直後に MOD が `process_choice` で次の場面を開始すると、遅れて来た描画が前の場面の選択肢を描き、右の欄が開いたまま残る。
開始する前に `ui.choices_painted(app)`（HUD の `button_texts` が `to_display_buttons` と揃ったか）を待つ。

#### 組み直し（`refresh_choice_buttons`）はどこから来るか（2026-10-06 の実機）

組み直しは、画面を組むゲームの関数の内側から呼ばれることがある。
その関数をフックして `orig` の後で文言を書き換える MOD より、組み直しのほうが先に走る。

| 場面 | 組み直しが来る所 | 分かったこと |
|---|---|---|
| 土地の移動の手段の画面 | `AreaMoveCofirmation.update_button_display` の中 | 「組み直しの前」の処理は、文言付けのラッパーの後処理より先に走る（`314_`） |
| 施設に着いたとき | `MovePhaseManager.move_phase` の中 | 着いたこと（`move_phase` の後処理）で決めたことは、その回の組み直しには間に合わず、次の組み直しで出る（`316_` の追手） |
| ロードで戻った画面 | ロードの後の組み直しだけ | 文言はセーブに残っていたもののまま。`update_button_display` のような画面を組む関数は走らない。保存した後に設定を変えていると、古い額や日数が出る（`314_`） |

自分が書いた文言を読んで元の値（運賃など）を取り出さない。
ロードの後は、自分の書いた文言がゲームの文言として戻ってくる。
元の値を読むのは、文言がゲームの書式どおりのとき（`馬車(1000G)`）だけにする。

### 2.3 選択肢を変える手順

この3点を外すと、データは正しいのに画面が変わらない。

1. `process_choice` を通す。
   `app.buttons` を書き換えて `refresh_choice_buttons()` を直接呼んでも表示は変わらない。
   自前のフェーズクラス（`execute(choice_text)` だけを持つ）を作って同じ経路に乗せる（そのクラスは `PhaseSpec` には載せない）
2. 押下と同じ流れの中で差し替えない。
   ゲームは押下処理の中で描画するので、その前に差し替えると後の描画で古い内容に戻される。
   `Clock.schedule_once(..., 0)` に載せれば次のフレーム・メインスレッドの両方の条件を満たす
3. 描画するのは HUD。
   `refresh_choice_buttons` は `to_display_buttons` と `display_button_map` を組み直すところまで。
   実際に描画するのは `InstanTaleHUD.update_button_texts`（Kivy のプロパティ監視）で、監視対象は HUD 側にある（`app.to_display_buttons` は監視対象ではない）。
   HUD は属性名ではなく `InstanTaleHUD` の型で探す

いずれも `ui.Screen.apply_buttons` / `paint` に入っている。
MOD 側で書き直さないこと。

ロードも組み直さない。
`game_variables["buttons"]` に保存されている選択肢を戻すだけなので、保存の瞬間に選択肢が空だった画面はロードしても空のままで、そこから動けない。
立ち位置を書き換える MOD は、その場所の選択肢も一緒に置く（TECH.md §5.8）。

ロードの途中にも組み直し（`refresh_choice_buttons`）は走るが、その時点では人物（`world.characters`）がまだ 0 人で、名簿もまだ空（2026-10-06、裏の事務所と死刑の判決の画面で保存したセーブで実測）。
主人公の持ち物と依頼の一覧（`world.quests`）は揃っている。
0 人ではなく、会話の相手がまだ居ない形で走ることもある（2026-10-18、仲間との会話中のセーブ。VERIFICATION.md §3.102）。
人物や同行者を見て出すボタンは、この組み直しでは出ない。
揃った後に組み直すのはローダの連携 API `choices`（TECH.md §3.3.14）。
MOD のボタンを押しても、ゲームは保存しない（押下の処理を横取りしているため）。

仲間欄も同じ構図で、`app.party` を書き換えただけでは変わらない。
描画するのは `InstantaleApp.update_party_member(dt)` と `InstanTaleHUD.update_party_display(*args)` の2つ（`ui.Screen.paint_party`）。
パーティを増減させた MOD は最後にこれを呼ぶ（`348_` は会話で別れたとき、別れの文が流れ終わってから呼ぶ。文より先に消えると、まだ別れていないうちに居なくなったように見える）。

#### 画面に実際に出ているもの

| 何 | どこ |
| --- | --- |
| 選択肢の文字 | 左の `hud.buttons[i].text`（コンテナは `button_layout`）と右の `hud.right_buttons[i].text`（`right_button_layout`）。どちらも4枠で、合わせると §2.2 の1ページ8枠と数が合う（右の `right_buttons[0]` に `会話する` が入った実例がある。どの添字がどちらへ描画されるかは未実測）。`app.to_display_buttons` とは別物 |
| 自由入力の可否 | `hud.text_send_button.disabled` |
| 本文（情景描写・LLM の応答） | `hud.text_display`（`kivy.uix.label.Label`） |

本文ラベルの実測（`112_` が実行時に探し当てた）:
`font_size=27` / `line_height=1.8`（Kivy の既定は 1.0 ＝ 行間はゲームが意図的に広げている）/ `text_size=[1340.8, None]`（幅だけ固定）/ 750文字の本文で `texture_size=[1340, 3738]`。

> `hud.text_display.text` は `hud.display_text` と完全一致しない。
> 実測では「片方がもう片方の末尾（または先頭）を含む」関係だった。
> 本文のラベルを文字列で探すなら完全一致を前提にしないこと。

#### 本文の打ち出し（タイプライタ）

`InstantaleApp.add_text_display(self, dt, context, index=-1)`。
実測（`211_probe_text_speed`）:

| | 実測 |
| --- | --- |
| 1ティックで進む文字数 | 1文字（平均 1.03〜1.11。まれに 2〜3） |
| ティックの間隔 | `app.text_speed` 秒。設定を変えると即座に変わる（再起動不要） |
| `text_speed=0.04` / `0.08` | 48〜50ms ＝ 20文字/秒 / 80〜83ms ＝ 12文字/秒 |
| 言語 `ja` の既定 | 0.07（`scripts.functions:get_default_text_speed_for_language`） |

間隔はフレーム境界に丸められる（60fps ＝ 16.7ms 刻み。0.04 は3フレーム、0.08 は5フレーム）。
どれだけ小さい値を入れても最速は「1フレーム1文字」＝ 60文字/秒。

高さはゲーム自身が `InstanTaleHUD.update_label_height()` で決め直す。
ラベルの `line_height` や `text` を触ったら `texture_update()` の後にこれを呼ぶ。

### 2.4 待機表示（「…」のアニメーション）

ゲームが長い処理の間に操作を止める形。

| 要素 | 値 |
| --- | --- |
| `app.is_button_enabled` | `False` |
| `hud.buttons[i].text` | `.` → `..` → `...`（約 0.3 秒周期）。全枠に出る |
| `hud.text_send_button.disabled` | `True` |
| `app.text_input_disabled` | `False` のまま（＝これは機構ではない） |
| `app.buttons`（spec の一覧） | 触らない。表示だけ差し替えるので後始末が要らない |

点を送っているのはゲーム自身（`234_probe_busy_display` の実機、2026-09-25。宿屋の休養の待ち）。

```text
process_choice(...)                 is_button_enabled = False
display_button_load(dt)  Clock      点を1コマ進めて to_display_buttons に書き、
    → update_ui → hud.update_button_texts   描画して、約0.3秒後の自分を予約し直す
    ...（0.3秒ごとに . → .. → ... ）
finish_button_load（ワーカー）       is_button_enabled = True → refresh_choice_buttons
display_button_load(dt)             True を見て今の一覧を描画し、予約しない（止まる）
```

- 待機中に `display_button_load` を呼ぶと、その呼び出しからも予約が始まる。
  呼んだ数だけ点送りが並んで回り、1回の周期に何コマも進む（点が飛ぶ）。
  True に戻ったときは並んだ本数だけ描画して止まる（実機で4本が同じ1ミリ秒に止まった）
- 点を書く先は `to_display_buttons` なので、待機の後は一覧を組み直すまで点が残る。
  ゲームは待機の終わりに `refresh_choice_buttons` を呼んでから描画する
- 次のコマは今の一覧の文字から決まる（`.`→`..`→`...`→`.`、点でない文字の次は `.`）。
  コマ数を数えているわけではない
- `process_choice` はフラグを下ろして、自分で点送りを1本始める。
  別の点送りが回っているところで場面を開始すると2本になり、点が速く進む（実機 2026-09-25。締めの場面の間だけ 0.1 秒刻みになった）
- ゲーム自身も、1回の待機の中で点送りを何本も始める（`234_probe_busy_display` 版4の実機、2026-10-08）。
  点送りを始めているのは `scripts.functions.button_load` で、待機の処理ごとに呼ばれ、そのたびに `Clock.schedule_once(display_button_load, 0)` を1本足す。
  前の本が回っていても止めない。
  2本目以降を始めた呼び出しは39件で、どれもゲーム本体の `button_load` だった（MOD から始めたものは0件）。
  呼んでいた処理は、会話の始まり（`conversation_start_method_0` の中から `_1` がもう1本）・会話の続き（`conversation_continued`）・戦闘の始め（`start_battle` → `sb_1`）と終わり（`end_phase`）・戦闘の手番（`battle`）・審判（`quest_referee_phase`）・依頼探し（`search_quest`）など。
  戦闘の締めでは7本並び、点が1秒に約24コマ進んだ（1本なら約3.4コマ）。
  MOD なしの状態では測っていないが、呼んでいるのはゲームのコードなので同じはず。
  `152_fix_small_bugs` が余った本を止めて1本に戻す
- Clock は1回きりの予約を、呼び出す前に一覧（`Clock.get_events()`）から外す（Kivy 2.3.0 の `ClockEvent.tick`。`if not self.loop: self.cancel()` の後で呼ぶ）。
  Clock から呼ばれた `display_button_load` の中で一覧に見える `display_button_load` は、ほかの本だけ
- 待機を終えるときは、ワーカーで `is_button_enabled = True` → `refresh_choice_buttons` と進み、次のフレームで今の一覧を描画する。
  そこを覆いたいなら、組んだその場（ワーカー）でフラグを下ろし、一覧を点にしておく
- 送信ボタンの無効・有効は `scripts.functions` の中から（`disable_text_send_button` / `enable_text_send_button`）

自前の処理でも同じものを出せる（`ui.Screen.busy_on` / `busy_off`）。
ローダはフラグを下ろし、点送りが回っていなければ1回だけ回し始める（自分ではコマを送らない）。
枠に点が出ていればその点を一覧に書いておき、`start_phase` は回っている点送りを外してから開始する。

画面の繋ぎ目を隠すのにも使える。
会話を閉じてから次の画面を開くまでの間、`ConversationEndManager` の終了処理が `app.buttons_backup`（会話相手の一覧）を復元するので一瞬それが見える。
待機表示を出したまま繋げば隠せる:

```text
押下 → busy_on() → 会話を閉じる → in_conversation が落ちるのを待つ
     → busy_off(restore=False) → 次の画面を開く
```

`restore=False` を渡す（元の選択肢を描画し直さない ＝ 古い画面を出さない）。

### 2.5 会話

会話画面には必ず「会話を終了する」が並び、その spec は `ConversationEndManager(app, in_conversation_id, finisher, end_text)`。

- `args[0]` がいま話している相手の id。
  画面のボタンを読むだけで相手が分かる（`ConversationStartManager` を追跡する必要は無い）
- 店の主と話すと、会話のボタンの先頭に施設の入口が付く（店は `売買する`）。
  足す施設の種類は `conversation_start_method_3` の決め打ちで、exe の定数は `general_store` / `specialty_shop` / `medical_facility` → `ShoppingStartManagerRemake`、`blacksmith` → `EquipmentReinforcementStart`。
  施設の `choices` は見ないので、宿屋と鍛冶屋の `choices` に `売買する` を足しても会話には出ない（`340_` が自分で入れる。VERIFICATION §3.105 / §3.114）
- 会話中の `app.buttons` は「会話を終了する」1個だけ。
  会話画面も施設と同じ選択肢リストを使うので、自前の選択肢はその手前に挿す
- 会話は「状態」であって画面ではない。
  立ち絵の片付けと関係値の更新は終了処理の中にあるので、ボタンを別の画面に差し替えただけでは閉じられない（`app.in_conversation` が残り、立ち絵が付いてくる）
- 閉じるときは画面のボタンの `args` をそのままコピーし、`end_text` だけ差し替える。
  そこは自由記述なので、事情を書けば会話の要約とライフログに残る
- 閉じ終わるまで待つ（要約で LLM が回るため最大120秒程度）。
  `app.in_conversation` が下りるのを Clock で監視する
- 閉じると、会話を始めたときに保存した選択肢（`app.buttons_backup`）を戻す。
  組み直さない。
  main_026 からは雇用が会話の中で決まり（`ConversationPhaseManager.resolve_employment`）、雇った後も会話が続く。
  そのため、ギルドで雇って会話を閉じると、雇った人物が載ったままの冒険者の一覧に戻る。
  一覧に入り直すと、雇った人物は消えて組み直される（2026-10-15 の実機。MOD の作用ではなく本体の動き）

#### 画面の見分けは文字列ではなく spec のクラス名で

| 目印 | 意味 |
| --- | --- |
| `ConversationEndManager` がある | 会話画面 |
| `DisplayTalkChoice` がある | 会話相手を選べる ＝ 施設のルートメニュー |

依頼一覧（`QuestChoiceManager` が並ぶ）にはどちらも無いので入れ子にならない。

main_023 で `FreeFacilityManager` が `process_choice` を通るようになった（§2.21）。
クラス自体は `__main__` ではなく `scripts.free_facility` にあるので `getattr(__main__, cls_name)` では引けない。
上の2つの目印はどちらも立たないので「会話画面でも施設のルートメニューでもない第3の状態」として通り抜ける。
判定は目印の有無で書き、既知以外を既定側へフォールバックさせないこと。

「行動」メニューは `app.buttons` とは別系統（HUD 上部の info レイアウト）:
`toggle_to_action_in_conversation` / `toggle_from_action_in_conversation` / `start_battle_with_in_conversation` / `show_npc_item_window`。

会話フェーズを自分から開始するには、プレイヤーが NPC を選んだのと同じ経路に乗せる:

```python
app.process_choice(ConversationStartManager(app, npc_id), npc_name)
```

`DisplayTalkChoice`（NPC 一覧）は挟まなくてよい。
立ち絵・会話履歴・関係値・終了処理はすべてゲーム本来の実装が動く。
会話開始の合図は `<行動: 話しかける>` で、向きを変えたいときは `llm_manager:conversation_starter` に渡す messages のコピーだけを差し替える。

会話の LLM（`conversation_facilitator` / `_after_retrieval`）の全体を差し替えて複数人に喋らせるには `404_party_talk`。
本体が読むのは戻り値の `content_violation` と `action.type` / `action.statement` / `action.call_free_action` だけなので、`llm.create_structure` で同じ項目を持つ型を作って返せば
本体の表示・履歴・終了処理はそのまま動く。
`call_free_action=False` を返す限り自由行動 GM（`master_ai_facilitator_from_conversation`）には入らない。
会話中に見えている立ち絵は `hud.character_image` 1枚（`center_x` 0.5 / `center_y` 0.43、`size_hint=(1, None)`、クラス `NearestNeighborImage`。`212_` の実測）。
`hud.character_image_right` はキャラクターシートを開いたときだけ出る自分の立ち絵で、会話の要素ではない。
画像は各 NPC の `image_src["fullbody"]`。
依頼の中（戦闘の外）でも、仲間欄の枠を押すとその仲間との会話が同じ部品で始まる。戦闘中は始まらない。
仲間欄の枠の中の画像は顔の絵（`image_src["face"]`。`face_image.png`）で、街・依頼中・戦闘中を通して出ている。
閉じた会話の立ち絵とキャラクターシートの部品は、不透明度 0 で最後の絵を持ったまま残る（VERIFICATION.md §3.167）。
相手枠の canvas（切り抜きと画像の Rectangle）はウィジェットに追従して動く。

### 2.6 割り込みのタイミング

移動・クエスト終了・会話終了の後始末（テキストの流し込み・ボタンの張り替え・要約）の最中に割り込むと噛み合わない。
`ui.IDLE_SIGNALS` = `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` を Clock で監視し、手が空いてから実行する（`ui.Screen.when_idle`）。

戦闘・会話中かを見るフラグは6つ。
`in_battle` / `in_boss_battle` / `in_colosseum_battle` / `in_conversation` / `in_free_input` / `in_action_in_conversation`。
誰が立てて誰が下ろすかは、この節の末尾の「フラグを誰が立てて誰が下ろすか」。

いま見えている背景も保存される（`game_variables["location_image"]` に画像のフルパス。実セーブで確認）。
`location_image` は画面の背景そのもので、ゲームの背景替え（`change_background_image_*`）はこれを書き、後から `update_ui` が HUD の `update_image_source` で描画する（`234_probe_busy_display` 版2 の実機。呼び出しから描画まで約2秒）。
保存のあいだだけ書き換えて戻すと、そのたびに背景が切り替わって見える（`330_` の滞在で実機）。
ロードはそれをそのまま出すので、立ち位置を書き換える MOD は画像も一緒に替える（TECH.md §5.8）。

ゲームの施設なら、この画像は立ち位置と揃っている。
手元の7つのセーブで立ち位置の施設名と画像のフォルダ名を突き合わせたところ、ゲームの元の施設に立っている5つは全て一致した（残る2つは入口と出口の対で、移動の途中の保存）。
実行時に足した施設（`mod:` の id）では更新されない。
`331_` の道場の中で保存したセーブの画像は、繋ぎ先の区画（元の `ward`）のままだった。
（v1.24.2 からは、MOD の建物の中のセーブには入口の立ち位置と入口の画像を書く。TECH.md §5.8）
画面に何が出ているかは別に測ること（この突き合わせはセーブの中身だけを見ている）。

`in_conversation` には真偽ではなく、話している相手の id が入る（実セーブで確認。
`game_variables.in_conversation` に NPC の id が保存されていた）。真偽として読むぶんには困らないが、id が書き込まれる場所なので、セーブに出したくない id を持つ MOD はここも掃除する（TECH.md §5.7）。

移動が終わった瞬間は `MovePhaseManager.move_phase` の復帰後。
情景描写（`llm_manager:narrator`）は `move_phase` の内側で呼ばれる。
したがって「復帰後にフラグを置いて次の `narrator` で回収する」形にすると1手ずれる。
情景描写に合流したいなら、フラグは `orig` を呼ぶ前に置いて入れ子の `narrator` に拾わせる（`300_`）。

> フラグ名が意味するとおりに動いているとは限らない。条件に使う前に実測すること。
> `in_shopping` は店の外を往復しているだけの移動でも True のまま残る
> （買い物のウィンドウが開いているかは `is_popup_window_opened` で見る）。
> `in_battle` も経路によって下ろし忘れがある（§2.10）。

#### フラグを誰が立てて誰が下ろすか

`239_probe_game_flags` の実機（2026-10-06。店・会話・自由入力・移動・ロード・闘技場の勝ちと撤退・自由入力と会話からの戦闘・雇う。VERIFICATION_LOG.md §2.89）。
フラグはどれも `app` のインスタンス属性で（Kivy のプロパティではない）、7つともセーブの `game_variables` に保存され、ロードで `load_game_new` が書き戻す。

| フラグ | 立てる | 下ろす | ゲームが条件に読む |
|---|---|---|---|
| `in_shopping` | 「売買する」（`ShoppingStartManagerRemake.shopping_start_method_1`。フラグを False にしてから押すと False → True） | どこも下ろさない。ウィンドウを閉じる処理（ウィンドウの外側を押す → `close_shopping_window_process`）・店を出る・移動のどれも書き込まない（False から測った）。ウィンドウに閉じるボタンは無い。False なのは、その世界でまだ一度も売買のウィンドウを開いていない間だけ | 読まない（読むのは `save_game` が保存するときだけ） |
| `in_conversation` | 会話の開始（`ConversationStartManager.conversation_start_method_1`。相手の id） | 会話の終わり（`ConversationEndManager.finish_conversation`）。会話から戦闘に入ると、戦闘の後にゲームが自分で会話を終える。「雇う」の後は会話が続く | 会話の開始と終わり・自由入力の開始・売買のウィンドウを閉じる処理・ロード・`update_ui` |
| `in_action_in_conversation` | 会話の上の欄の「行動」（`toggle_to_action_in_conversation`）。この版ではその欄が大きさ 0 で画面に出ない | 会話の終わり（`finish_conversation` が毎回 False を書く） | 読まない |
| `in_free_input` | 自由入力の開始（`FreeInputStart.method`） | 同じ処理の終わり（`FreeInputStart.end_process`。会話の中なら `end_process_in_conversation`）。自由行動から戦闘に入ると、戦闘の間は立ったままで、戦闘の後の続きが終わるときに下りる | 読まない |
| `in_battle` | 戦闘の開始（`BattleStartManager.start_battle`。値は 'normal' のような種類） | 闘技場の勝ち（`BattleEndInColosseum`）・撤退（`BattleEndManager`）・自由行動の戦闘（`BattleEndInFreeAction`）のどれでもゲームが下ろす | ロードの曲の選び分けと `update_ui` |
| `in_colosseum_battle` | 試合の開始（`ColosseumMatchStart.method`） | 勝ちはゲーム（`BattleEndInColosseum`）。撤退では残る（§2.10。`107_` が下ろす） | 戦闘の終わり方の選び分け（`BattlePhaseManager.check_battle_end`） |
| `in_boss_battle` | 測っていない（§2.10） | 測っていない | 戦闘の外では読まない |

ゲームが `in_shopping` を条件に使っていないので、立ちっぱなしでもゲームの動きは変わらない。
変わるのはこれを読む MOD だけで、ローダは `ui.BUSY_FLAGS` に入れず、MOD が読むと `tools/check_mods.py` がエラーにする（TECH.md §2.3）。
フラグそのものは `107_fix_battle_flag_stuck` 版6が、ウィンドウを閉じた後・ロードの後・注入の時点で下ろす。
ボス戦と、逮捕で会話や自由入力が終わる経路は測っていない（VERIFICATION.md §3.86）。

### 2.7 世界のデータ構造

現在地は `app` ではなくプレイヤーのキャラクタにぶら下がっている（`app` 側の97属性に current_facility の類は無い）。

```text
app.player.location      -> Facility   app, characters, choices, config, connections,
                                       description, facility_type, id, name, owner, parent_node
app.player.current_node  -> Node       facilities(dict), entrance_facility, ...
app.player.current_area  -> Area       name, descriptions, bgm, resident_npcs, size, ...
app.world.characters     -> {id: Character}    Facility.owner はこの id（str）
```

- 施設は `areas[id].nodes[nid].facilities[fid]` の入れ子。
  `initial_location` の `node` は null のことがあるので、ノードを総当たりして探す（`ui.find_facility`）
- `Character` は自分でも `id` を持つ（`210_` の55属性ダンプ。
  `world.characters` の先頭の1体でキーと同じ `'0'` だった）。
  全件でキーと一致するかは確かめていない。
  浅い複製にもコピーされるので、複製を渡されうる場所で相手を見分けるならこれを使う（同一性で `world.characters` を走査する引き方は複製に対しては空振りする）。
  当てにするなら、同一性で引いた答えと突き合わせて食い違いを記録すること
- `Facility.characters` には重複の入ることがある（`['69', '69']`）。
  話者を選ぶときは一意化する
- ギルドは `facility_type == 'guild'`（`ui.find_guild`）
- 実在する `facility_type`: `entrance` / `exit` / `ward` / `guild` / `inn` / `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` / `administrative_office` / `underworld_office` / `colosseum` / `slave_market` / `location` / `dungeon_location`。
  うち `ward` / `location` / `entrance` / `exit` は主のいない通路（実セーブ3世界には `training_facility` も1件ずつある。`free` は §2.21）
- 施設 id は土地の中でしか一意でない（実セーブ3世界とも別の土地に同じ id がある）。
  世界単位で施設を指すなら `土地id/施設id` の組で持つ（`324_` の `worlds\<世界>.json` がその形）
- 実行時の `Area.size` は読めない（`207_` と `324_` の実機 38/38 がともに取れず。VERIFICATION_LOG.md §2.83）。
  土地の種類は `save_data_dict["areas"][id]["size"]` から取る（`324_` の `size_of`）

#### セーブの形＝実行時の形ではない

| 項目 | ロード直後 | 遊んでいる最中 |
| --- | --- | --- |
| `player.current_area` | エリア id の文字列（`"7"`） | `Area` オブジェクト |
| `player.location` | 施設 id の文字列（`'106'`） | `Facility` オブジェクト |
| `app.world.characters`（実行時の名簿） | ほぼ空（`224_` の記録で1件。VERIFICATION_LOG.md §2.81） | `{id: Character}` |

> 「新しい世界では動くのに、セーブをロードすると動かない」の原因はこれ。
> 施設の種類で出し分けるボタンがロード直後だけ出ず、
> どこかへ移動して入り直すと直るので原因が分かりにくい（実際に起きた）。
> 施設を引くときは `player.location` を直接使わず、id でも引き当てる関数を通す（エリアは `ui.current_area`、施設は `ui.current_facility`）。

フラグも同じで、セーブに保存されて下りないことがある（ロード後にギルドへ入っても `app.in_shopping` が True のままだった実測がある）。

> フラグは「別の画面が出ている」ことの推定でしかない。
> 画面そのものを見る手段があるなら画面のほうを信じること。
> フラグだけで出し分けると、一度立ちっぱなしになった世界では機能が二度と現れない。

### 2.8 パーティ

名簿の在り処と形は決めつけない。
セーブでは `game_variables['party']` が `['player', '63', ...]` の id 配列だが、実行時に `app.party` から同じものが読めるとは限らず、`list` とも限らない。
実機で見た形は、`app.party` と `app.escaped_member_in_battle` が `{id: Character}` の辞書、`app.original_party` と `app.surrendered_characters` がリスト。

ロードでは、`World.__init__` の後に `game_variables['party']` の id から仲間を組む。
並びはこの配列の順ではなく `world.characters` の順になる。
会話の途中のセーブは `in_conversation` の id を `world.characters` から引くので、その人物が居ないと `update_character_image` の `KeyError` でゲームが落ちる。
ローダは、MOD の人物との会話の続きをセーブに書かない（TECH.md §5.7、VERIFICATION.md §3.162）。
会話の始まりは、そのときの選択肢を `buttons_backup` に写し、会話の終わりは `buttons` をそこから、自由入力を `input_backup` から戻す（実セーブの前後で確かめた）。
雇用の申し出の間は `pending_employment` に `{"npc_id", "price"}` が入る。
パーティの id に当たる人物が `npcs` に居ない場合は試していない。

`ui.party_stores` / `pick_store`（`302_` が作り、`348_` が使う）が採っている手順:

1. 候補を全部集める（`app.party` / `game_variables['party']` / `world_dict[...]` / `world.party` / `player.party`、加えて名前に `party` が入る属性のスキャン）
2. 中身を見て本物を選ぶ（名簿には必ず `'player'` が入る）
3. `list` と `dict` の両方を受ける
4. 要素が id の文字列でも `Character` のインスタンスでも読む
5. 書くときは同じ id を持つコンテナすべてから除く
6. 1つも見つからなければ app の持ち物を全部書き出す（`dump_census`）

関連する `game_variables`: `original_party`（一時的な差し替えのバックアップ）/ `quest_party_accompany_backgrounds` / `escaped_member_in_battle` / `is_party_member_talk_enabled`。

#### 画面のパーティ欄は3枠で固定（`instantale.exe` の定数表）

名簿に何人入っていても、HUD が枠を3つしか作らない。

```text
bottom_info_layout
  party_cells               range(0, 3)  ← ここが 3 で固定
    ClickableFloatLayout    size_hint=(1, 0.33) / member_id を持つ
      StencilFloatLayout → Image（立ち絵）
InstanTaleHUD.update_party_display(*args)          party_members（DictProperty）の変化で走る
InstantaleApp.on_member_label_press(label_index)   -> party_cells[i].member_id
                                                   -> process_party_member_choice(id)
```

- 4人目以降が出ないのは枠が足りないからで、`party_members` は欠けていない（会話も戦闘も4人目を含めて進む）。
  枠を足せば出る（`116_`）
- 押したときの相手は `party_cells` の添字で決まる。
  並べ替えると押した相手と話す相手が食い違う
- 枠の中身（立ち絵の `source` がどのキーから来るか）は読めない。
  埋まっている枠と `party_members` を突き合わせて、一致した場所を対応とみなす
- 枠を複製しても枠線は付いてこない（canvas の描画命令はコピーされない）。
  線を自分で引くより `scripts.hud.new_hud` の `add_border(widget)` / `add_border_before(widget)` を呼ぶ
- 枠の `size_hint_y` は `0.33` であって 1/3 ではない。
  行数で割り直した比率を伸ばした帯に適用すると、その差で元の枠が数 px 動く。
  並べ直すときは比率ではなく実測の座標で置く
- `update_party_display` は帯の子を1つずつ「枠」として描画する。
  枠でないものをこのコンテナに置くとその瞬間に落ちる（`IndexError`。`116_` が黒い板を置いて発生した）
- 選択肢ボタンの `disabled` を保存して書き戻さない。
  ゲームは応答待ちの間だけ選択肢を無効にするので、その瞬間の値を保存して後で書き戻すと、有効に戻った後でも無効になる（`116_` の実機で発生した）

#### 外す処理は書かない。ゲーム自身のものを呼ぶ

```text
InstantaleApp.remove_party_member(member_id)
InstantaleApp.get_party_leave_facility(character_instance)      -> (施設, ノード)
InstantaleApp.move_npc_to_facility(character_id, character_instance,
                                   target_facility, target_node=None, register_facility=True)
```

- 名簿を実際に書き換えているのは `remove_party_member` の中。
  外す/外さないを決めたいならこの呼び出しを通す/通さないだけでよく、名簿に触る必要は無い
- `get_party_leave_facility` はタプルを返す。
  そのまま `move_npc_to_facility` に渡すと落ちる（別れること自体は成功して置き直しだけが失敗するので気付きにくい）
- `remove_party_member` 自身は NPC を動かさない。
  置き直すのは呼び出し元で、removal の後
- 置き場所を決めずに外さない。
  置き先が引けない土地（ダンジョン等）で外すと、その NPC は世界のどこにも居なくなる
- 動かした NPC は自主的には持ち場へ戻らない。
  ゲーム側に「元の場所へ帰る」動きは無い

> NPC を動かす MOD は、戻すところまで行う。
> 動かす前の `location` と `current_node` を保存し、役目が終わったら帰す。
> 保存せずに動かすと、その移動は取り消せなくなる（MOD を消しても NPC はそこに残る）。
> パーティ由来の移送（`348_`）が問題にならないのは、
> 動かす主体がゲームで、MOD は置き先を差し替えているだけだから。

#### クエストクリアの解散

```text
add_text('パーティは帰還した...') → 報酬・才能
remove_party_member('71')  from QuestEndManager.method_1 (instantale.py:6602)
                           <- QuestEndManager.execute (:6635) <- run (threading.py:953)
add_text('…はパーティから離脱した。')
```

- `QuestEndManager`（`__init__@6508` / `method_1@6511` / `execute@6634`。解散は 6602行）。
  別スレッドで走る。
  放棄側は `QuestRetireManager`
- 放棄は、依頼の中の自由入力で審判が retire を選ぶと起きる。
  「パーティは撤退した...」の後に仲間が解散し、抜けた先はエリアの入口（2026-11-07 の実機）
- 帰還は解散より先なので、解散の時点で `player.current_area` はもう町
- ゲーム側の置き先は `initial_location`（雇用された場所）

解散の中かどうかはコードオブジェクトの同一性で見る。
段数で数えない（`@ctx.wrap` のラッパーが1段挟まる）。
関数名でも足りない（`method_1` / `execute` は12個のマネージャが持つ名前）ので `frames.owner_of` が持ち主クラスを名指しする。
`move_npc_to_facility` ではスタックを見ない（NPC の日常の移動でも呼ばれるので、「いま解散した相手か」を辞書で引くだけにする）。

### 2.9 クエスト

依頼の辞書は3か所にある。
役割が違うので、書く前にどれへ書くかを選ぶ（§2.9.1）。

```text
app.world.quests              {id: Quest インスタンス}   遊んでいるあいだの一覧
app.save_data_dict['quests']  {id: dict}                 セーブの中身
app.world_dict['quests']      {id: dict}                 世界のテンプレート
```

新規 id の検出は、実行時の一覧（`app.world.quests`）とセーブの中身の合併を取る（どちらに先に登録されるかを決め打ちしない）。

#### 2.9.1 セーブに出るのは `save_data_dict`。`world_dict` は世界のテンプレート

`savedata.json` に書き出されるのは `app.save_data_dict['quests']` で、実行時の一覧でもテンプレート（`app.world_dict['quests']`）でもない。
ゲームは実行時の一覧へ書いた値をセーブの中身へコピーしない。

| | 中身 | 書き出し先 |
| --- | --- | --- |
| `app.world.quests` | その周回の全依頼（実測 22件）。ゲームが遊ぶときに読む | 書き出されない |
| `app.save_data_dict['quests']` | その周回の全依頼 | `saves/<世界名>/savedata.json` |
| `app.world_dict['quests']` | 世界を作った時点の依頼（実測 12件） | `worlds/<世界名>/world_data.json` |

同じ瞬間の実測（`206_` の記録と、両ファイルの復号。VERIFICATION_LOG.md §2.66）:

- `app.world_dict['quests']` は 12件、`savedata.json` は 22件。
  掲示板で作られた依頼（id 13 / 19 / 20 / 21）はテンプレートの側に現れない
- 状態も食い違う。
  同じ依頼がテンプレートでは `incomplete`、セーブでは `completed`
- テンプレートへ書いた難易度は `world_data.json` に保存され、その世界で新しく始めた別のキャラクタにも適用される
- 実行時の一覧（`app.world.quests`）へ書いた難易度は、画面には出るが `savedata.json` には出ない
- 依頼を消す試し（2026-10-10、世界F。手順は下の「依頼を消す」）では、`app.save_data_dict['quests']` から消したときだけ、読み直しの後も消えていた。
  実行時の一覧だけから消すと、読み直しで戻った（そのとき `save_data_dict['quests']` に残っていた）
- 実行時の一覧へ書いた値は、受注・クリア・保存をまたいでもセーブの中身へコピーされない（2026-10-10、実プレイのセーブ1件をログと突き合わせた）。
  `325_` が生成の直後と受注の時点で難易度 74 を実行時の一覧へ書き（ゲーム自身の値は 67）、その依頼を受けてクリアし、その後も保存と読み直しが続いた。
  セーブの中身は 67・`completed` のままだった。
  `config.status` はセーブに出ているので、状態の変化はゲームがセーブの中身へ自分で書いているとみられる（書く所は見ていない）
- 生成の直後に新しい依頼が `save_data_dict['quests']` に入っているかは測っていない。
  `307_` / `325_` は生成の直後と受注の時点の2回書くので、ログの `N store(s)` で分かる（2 なら入っている）
- `get_quest_difficulties(area, world)` は実行時の一覧のほうを読む。
  ある土地で 5件返したとき、テンプレートにはその土地の依頼が 3件しか無かった（返った5件に、テンプレートに現れない id が2つ入っていた）。
  この関数は店の品揃え・値付け・敵の強さの源（§2.13.1.1）なので、実行時の一覧に書けばゲーム自身の計算に届く

MOD からの書き方はこうなる。

- 遊びを変えたいだけなら `app.world.quests` にだけ書く。
  セーブに残らないので、MOD を外せば元のまま。
  残らないぶんは、次に読む場面で書き直す（`318_` がこの形）
- 読み直しの後も残したい値は、実行時の一覧と `save_data_dict['quests']` の両方へ書く。
  ローダの `ui.set_quest_value` / `ui.quest_stores` がこの2つを返す（v1.15.1 から。v1.15.0 までは2つ目がテンプレートで、セーブには届いていなかった）
- 依頼と難易度はテンプレート（`world_dict`）へは書かない。
  世界のファイルに保存される（NPC の採番レジストリと施設は別で、`world_dict` へ書く手順が決まっている。§2.23 / §2.28）

掲示板（`DisplayQuestChoice`）のボタン:
`PhaseSpec('QuestChoiceManager', ('settlement_quest', '2'))` / `PhaseSpec('QuestSearchManager', ())` / `PhaseSpec('JustSetButtonToNormalPhase', ())`。

- `quest_type` は `'settlement_quest'`。
  クエスト辞書の `quest_type` フィールド（`'normal_quest'` など）とは別の値の体系で、セーブの値をそのまま渡すと `KeyError` で落ちる
- `QuestChoiceManager.__init__` は `'settlement_quest'` なら `world.quests` を引き、それ以外の語はすべて `story_quests` を引く（`206_` の総当たり。ストーリー依頼の id は12語とも通った）。
  掲示板の物語の依頼は `'story_quest'` で来る（2026-12-11 の実機）。
  `story_quests` の id は 0〜4 で、`world.quests` の id と重なる。
  id だけで `world.quests` を引くと別の依頼を取り違える（`318_` の版3までがそうだった）
- 依頼生成の入口は `QuestSearchManager`。
  `DisplayQuestChoice.generate_random_quest()` はエリアの生成・採番・登録まで行う内側の入口。
  内容に手を入れたいならさらに内側の `llm_manager_world_generate:random_quest_generator` の `area_description` に足すだけでよい（出力スキーマは変わらない）
- `random_quest_generator` に渡す `quest_difficulty` を差し替えても、依頼の記録の難易度は変わらない（2026-10-21、`336_` の処刑場からの脱出の実機。82 を渡し、記録は 4、敵は HP 160・防御 16）。
  プロンプトの数字にしか効かないので、敵の強さを変えたいなら作った後に記録（`ui.set_quest_value` の両方の格納先）へ書く（`307_` / `325_` の形）
- 「クエストを探す」（`QuestSearchManager`）が並ぶのは、その街の未完了の依頼が2件より少ないときだけ（実測）。
  探した後は掲示板の一覧に戻り、新しい依頼が並ぶ（`206_` の 2026-08-26 の記録）
- 一覧はゲームに組ませるのが安全。
  `DisplayQuestChoice` を `process_choice` で開けば、組み立ても受け渡しもゲームがやる ＝ 引数の値を知らなくてよい
- 掲示板に並ぶのは、いまいる土地の `quests`（依頼の id の並び）にある依頼のうち
  `config['status'] == 'incomplete'` のもの。
  依頼の `neighboring_settlement_id`（帰り先）では選んでいない。
  2026-12-08、同梱の英語の世界 Astergrave の実機で、土地 1 の掲示板に帰り先が土地 4 の依頼が並んだ（VERIFICATION.md §3.150）。
  ふつうの世界では2つが一致する（同梱と手元の世界で、食い違っていたのは Astergrave だけ）。
  ゲーム自身の `get_quest_difficulties(area, world)` と突き合わせられる（2026-10-06 の観察: この条件を満たす依頼が1件あるのに、掲示板の一覧に出ず「クエストを探す / やめる」だけだった。
  その依頼を受けている途中だったからかどうかは確かめていない。「クエストを探す」を出すかの数にはその依頼も入っていた）
- `config` のキーは `status` と `level_of_detail` の2つ。
  `status` で観測できている値は `'incomplete'` と `'completed'` の2つだけ（`206_` の census。実データで `{'incomplete': 18, 'completed': 9}`）。
  放棄したときにどちらになるかは未実測。
  片付いた依頼はセーブから消えず、`world.quests` に残る
- `QuestStructure`（生成の出力）は `quest_title` / `client_name` / `request_summary` / `client_statement` / `area` / `events` / `enemies` / `boss`。
  ゲームがこれに `difficulty` / `neighboring_settlement_id` / `id` / `quest_type` / `config` / `quest_area_id` を足して保存する
- 元からある依頼の `client_name` は実在 NPC と結び付いていない（世界生成時に付いた名前）。
  掲示板で作った依頼も同じ。
  形は「役職・名前」「役職 名前」「役職名前」「名前」「役職だけ」が混ざり、同じ名前（エドワード・バルガス・エレナなど）が別々の拠点の依頼人に何度も現れる（2026-10-25 の2世界の実測。VERIFICATION.md §3.115）
- クエスト辞書に独自キーを足さない（セーブに保存されるうえ、再読み込み後に `Quest` インスタンスがそのキーを持つ保証が無い）。
  記録は `state/` に別ファイルで持つ

#### 掲示板で作った依頼と、それを消す（2026-10-10 実測）

世界Fの土地7（街）で「クエストを探す」を3回押し、間に消す試しを挟んだ。
`generate_random_quest` をゲーム内スクリプトでラップし、前後を比べた（`tools\drive\`）。

- 依頼は、いまいる土地の依頼として作られる。
  3回とも `neighboring_settlement_id` がいまいる土地の id（`'7'`）だった。
  `generate_random_quest` は引数を取らない
- 依頼1件ごとに、ダンジョンの土地も1つ増える（`quest_area_id` が指す。`size` は None、`connections` は空）
- 増えた依頼と土地は、実行中の一覧（`app.world.quests` / `app.world.areas`）に入り、テンプレート（`world_dict`）には入らない
- いまいる土地の `Area.quests`（依頼の id の並び）に、新しい id が足される
- 依頼の id も土地の id も使い回されない。
  依頼 37 を消した後の次は 38、依頼 38 と土地 47 を消した後の次は依頼 39・土地 48 だった

消す試しは、どれも消してから保存し（`setstate.py` の `save`）、タイトル画面から読み直して確かめた（各1回）。

| 消した所 | 読み直しの後 |
| --- | --- |
| `world.quests` と、街の `Area.quests` の並び | 依頼が戻った（`incomplete`）。`Area.quests` の並びからは消えたまま |
| 上に加えて `save_data_dict['quests']` | 依頼は消えたまま。ダンジョンの土地は残った |
| 上に加えて、ダンジョンの土地を `world.areas` と `save_data_dict['areas']` から | 依頼も土地も消えたまま。読み直し・掲示板・次の生成で誤りは出なかった（`modloader.log` に新しいトレースバックなし） |

- 消す前の `save_data_dict['areas']['7']['quests']` には、新しく作った依頼の id が入っていなかった。
  それでも、実行中の `Area.quests` から消した結果は読み直しの後に残っていた
- 消した依頼を 911 や他の MOD が保存した値で指していた場合の扱いは見ていない

#### 街の中身と初期依頼は初訪問で作られる（`225_` で実測）

世界生成が作るのは 9 街の名前・概要・接続だけ（`level_of_detail=0`、`nodes` と `quests` は空）。
施設・NPC・初期依頼3件・BGM は、その街へ初めて移動したときに `AreaMoveManager.method_1` → `save_area_json:write_area_data_to_world_dict(world_dict, area_id)` が `create_settlement_detail` → `settlement_quest_generator` → `generate_quest_area` の順で作る（`level_of_detail` は 1 になる）。
ロード時に全エリアで走る `Area.update` / `generate_nodes` は中身を作らない（0.0s）。

初期依頼3件の難易度はゲームが先に決め、プロンプトに `quest_1:難易度は26/70` と書く:

```text
random.sample(range(lo, hi), k=3)          save_area_json.py:329
```

`lo` / `hi` は街の枠（id）で固定。
プレイヤーのレベル・物語の段階・その街の物語の依頼には依らない。
序盤 0・1・4 → 中盤 2・5・7 → 終盤 3・6・8 の順に範囲が隣り合う（id 2・3・8 は `sample` の実引数、残りは5世界の初期依頼の観測。VERIFICATION_LOG.md §2.84）:

| id | 0 | 1 | 4 | 2 | 5 | 7 | 3 | 6 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| `range(lo, hi)` | (1, 6) | (3, 11) | (11, 19) | (19, 28) | (28, 37) | (37, 47) | (47, 57) | (57, 67) | (67, 77) |

エディタで後から足した街（id 9 以降）は枠が無く、全域 `range(1, 77)` から引かれる（id 33 で `[6, 34, 3]`、id 21 で `[13, 30, 40]`）。
`133_ui_area_difficulty` はこの表で未訪問の街の範囲を見積もる。

「クエストを探す」で作る1件も同じ枠から引く（2026-10-31、世界Fの id 8 で `225_` 版9。VERIFICATION.md §3.117）:

```text
random.randint(lo, hi - 1)                 instantale.py:5957（DisplayQuestChoice.generate_random_quest）
  → random_quest_generator(..., quest_difficulty)   :5960
  → Quest.__init__ / 依頼の記録の difficulty        :5985
```

id 8 で `randint(67, 76)`。
引いた値が LLM への指示と記録（セーブに残る側）へ渡る。
id 9 以降の街での引数は測っていない（初訪問と同じ全域とみられる）。
`318_area_difficulty_growth` の街ごとの範囲は、この `randint` と上の `sample` の2か所で範囲を差し替える。

#### 街の詳細の生成は、必須の施設がそろったかを確かめない

`create_settlement_detail` の返却型 `Area` の `settlement_structure` は、区画（`Ward`。`type` は `ward` の1択）・施設（`Facility`）・ただの場所（`NonFunctionalLocation`。`type` は `location` の1択）の並び。
区画の `locations` も施設とただの場所の並び。
施設の `type` は inn・guild・administrative_office・medical_facility・general_store・blacksmith・specialty_shop・training_facility・underworld_office・slave_market・colosseum から選ぶ。
自由生成施設を有効にした世界（`include_free_facility=True`）では `free` と、施設の `concept` の欄が加わる。

プロンプトの【構造の生成要素】は次のように書く。

- 「ロケーションには[ward, facility, location]の3つの大枠がある」と書く。`facility` は型の `type` に書けない値
- 「必須facility: [inn, guild, administrative_office, medical_facility, general_store]の6種は、必ずそれぞれ一つずつが存在する」と書く。並んでいるのは5種

型には必須の施設の決まりも件数の上限も無く、ゲームは返事を確かめずに街を組む。
区画の中にただの場所しか書かない返事でも、そのまま施設の無い街になる。
ギルドが無いときは、主のいない「〇〇 - ギルド」と出口を入口に足すだけ。

- Claude（Haiku 5.5・思考なし・構造化出力）では、`type` を `facility` と書けない分を `location` に流し、区画の中を場所だけで埋める回が多い。10-29 の一括生成では9街中7街で5種とも欠けた。構造化出力を外すと、区画の中に施設を書いたうえで `type` を `facility` と書く
- 住人も冒険者も0人の返事も出る（10-29 の9街中2街）
- ローカル LLM（Gemma 4 26B A4B の調整版・Qwen3.5-9B）では欠けなかった。grammar が5種を強制しているのではなく、モデルがリクエストを読み違えなかった。大きな都市で施設を作りすぎる回がある（施設43件のうち同じ名前が9件）
- Haiku でも思考ありや Sonnet 5.5 では、1回ずつの試しで5種がそろった
- 返事の `residents`（住人）は、世界のデータに入らない。街の `resident_npcs` は空のままで、返事の住人は人物の一覧（`npcs`）にも居ない（2026-12-12 に新しく作った日本語と英語の世界の街で、返事の住人が1人も入っていなかった）。`adventurers`（冒険者）は全員が人物の一覧に入る

手当ては `153_fix_prompt_errors`（プロンプトの書き直しと、欠けた分だけの再リクエスト。VERIFICATION.md §3.155）。

#### 依頼の生成は、ローカル LLM で敵の一覧を書き続けて失敗することがある

依頼の生成（`random_quest_generator`。返却型 `QuestStructure`）の型には、配列の件数の制約（`maxItems`）が1つも無い。
プロンプトは「normal 2〜3種、miniboss 1種」と書くが、grammar はそれを縛らない。
ローカル LLM が miniboss の後に normal を足し始めると止まらない。
48〜54 体目でコンテキスト長（`--ctx-size 16384`）を使い切り、JSON が途中で切れる。出力の上限 `n_predict=16384` より先にコンテキストが尽きる。
ゲームはそれを捨てて同じリクエストを送り直す（1回 115〜127 秒）。

- 実プレイの `216_` の記録で約35回中15回、ゲーム抜きの再現で 12 回中 8 回
- 時間切れではない（`chat` の `timeout` は None）
- 別の形のリクエスト（型の説明 8,514 字。生成の別の入口）は約30回とも1回で通った
- 型のコピーに件数の上限を付ければ起きなくなる（`139_fix_quest_generation_runaway`。VERIFICATION.md §3.81）

#### 進行ループ（1クエストを頭から終わりまで実測）

```text
DisplayQuestChoice
  → QuestChoiceManager(app, 'settlement_quest', '28')
  → quest_acceptance_choice   '受ける' = QuestStartManager(app, 'settlement_quest', '28')
  → QuestStartManager.start_quest()   → PhaseSpec('QuestPhaseManager', [])
       app.current_quest_data = <Quest object>
  → BattlePhaseManager / LootPhaseManager                       戦闘とその戦利品
  → QuestEventManager(app, event_name, enemies_info, event_turn) フィールドイベント
  → QuestEncounterFinalBoss(app, [[boss_name]])                  ラスボスとの邂逅
  → LootPhaseManager(app)  '漁る'     戦利品。完了より前
  → QuestEndManager(app)   '帰還する' ★完了。引数ゼロ
```

`帰還する` と `漁る` は完了の後に出るのではなく、`QuestEndManager` を起こす側。
`漁る` は `帰還する` の14分前に来ている（実測）。

`QuestEndManager.execute` の中で帰還・報酬・才能まで済み、抜けた先はエリアの入口（`facility_type='entrance'`）。
帰る土地は依頼の `neighboring_settlement_id` で、受けた土地ではない。
このとき主人公の区画（`current_node`）は直さない。
受けた土地と帰る土地が違うと、セーブの土地と区画が食い違い、読み込み直すと前の区画の同じ id の施設に居ることになる（VERIFICATION.md §3.150）。
入口の選択肢は隣の施設への `MovePhaseManager` だけで、`DisplayTalkChoice` と `DisplayAreaMoveChoice` は無い。
「町に戻ったか」を後者2つで判定すると、プレイヤーが歩き出すまで検出できない（`307_` で起きた）。

毎ターンの分岐を決めるのは `QuestPhaseManager.quest_referee_phase` → `llm_manager:quest_referee_with_free_action`。
戻り値の `game_master_statement.turn_resolution` が進み先を決める。

戻り値の形（`203_` の記録と実機。VERIFICATION.md §3.165）:

```text
game_master_statement
  narration         地の文
  move_to           依頼のエリアの地点
  turn_resolution   type で分かれる
      battle / encounter_final_boss   … enemies（名前の並び）を持つ
      field_event / take_a_rest / retire_from_the_quest / return_after_completion
      / call_free_action / nothing_happens
party_member_statements   [{speaker, statement}]
```

- 最終ボスは `encounter_final_boss`（邂逅。画面の選択肢は「挑む」）で出る。
  邂逅の後に `battle` で同じ最終ボスが返った回もある
- 何が残っているかは、引数 `quest_data`（`Quest`。`app.current_quest_data` と同じ物）が持つ:
  `remaining_miniboss_list`・`remaining_boss_list`・`remaining_event_list`（どれも名前のリスト）と `remaining_normal_battle_count`（整数）。
  プロンプトの「残り中ボス戦闘」などの行はこれを書いたもの
- 中ボスは、その戦闘が始まった時点で `remaining_miniboss_list` から抜ける（勝つ前に読んで空だった）
- プロンプトは「雑魚敵や中ボスがまだ残っている場合、プレイヤーがラスボスの元にたどり着く前に出来る限りそれらとの戦闘を発生させるよう試みること」と書くが、型は縛らない。
  中ボスが残っている回にも `encounter_final_boss` は union に居て、返れば通る（`412_` が替える）
- 戻り値の `turn_resolution` を、union の中の `battle` の型で組んだ戦闘に替えた写し（`model_copy(update=…)`）を返すと、ゲームはそのまま戦闘として始める
- 依頼の最終ボスは `Quest.boss`。
  `{"type": "boss", "data": {"name": …, "description": …, …}}` の辞書1つで、名前は `data` の中に在る（名前をキーにした辞書ではない）。
  `Quest.enemies` は同じ形の並び。`Quest.area` も実行時は辞書
- 審判が同じ最終ボスを2体返すと、戦闘の敵は `<名前>1`・`<名前>2` のキーで2体になる。
  `start_battle` が返った時点で一覧は揃っていて、敵の絵はその後に描かれる（実機。`414_` はこの間に1体にする）
- 依頼のエリアの地点の並びは `Quest.area.locations`（名前のリスト）。
  プロンプトには現在地（「現在地: '<名前>'」）は在るが、並びと、その順に進める決まりは無い。
  `move_to` は並びの中の名前か None で、飛ばしも戻りも返る（集計は VERIFICATION.md §3.168。`414_` が順路の次に直す）
- 入口は並びに入らない施設で、名前は「<エリアの名前> - 入口」（英語の表示では「 - Entrance」）
- `move_to` が現在地と同じ名前の回は移動が起きない。
  `move_to` と `encounter_final_boss` が同じ回に返ると、移動してから邂逅の画面になる
- 依頼中の選択肢は、押した文がそのまま審判の `player_action` になる。
  その文は入力の履歴（`quest_log`）に残り、次の回からのプロンプトに入るので、審判が同じ言い回しの選択肢を自分でも出すことがある（量子化の強いローカルのモデルで見た）
- 依頼中の選択肢（`QuestPhaseManager`）を書かせるプロンプトは5つ在る。
  依頼の開始の `quest_starter`（「それに対してプレイヤーがとりうる1-2つの行動の選択肢をそれぞれ数文字で設定しろ」）、
  審判（`take_a_rest` の「攻略再開時のプレイヤーの選択肢1-2個を提示する」と、何も起きない回の `next_choices`）、
  戦闘の後の `quest_battle_log_summarizer`（「…行動の選択肢をそれぞれ数文字で設定する(例: 先へ進む)」）、
  出来事の結末の `field_event_evaluator`（「…数文字の選択肢(先へ進むなど)を生成する」）と
  `quest_referee_event_resolve`（「全ての選択肢はクエスト構造に定義済みのいずれかの移動や行動を示すものとする」）。
  戦闘の後と `field_event_evaluator` の日本語のプロンプトは例に「先へ進む」を挙げる。英語では `field_event_evaluator` だけが `'move on'` を挙げる。
  `414_` は、順路に次の地点が残っている間、この5つの指示を替える（VERIFICATION.md §3.168）

#### referee のモデルは毎ターン組み直され、候補が尽きたものは作られない

`203_` の記録より、同じ1クエスト中の推移（`Battle.enemies` が `Literal[7]` → `[6]` → `[1]`、`FieldEvent` は `Literal[2]` → `[1]` → モデルごと消滅）。

- `Literal` の中身は「残り」（倒した敵・消費したイベントは消える）。
  クエスト辞書の `enemies` 全体ではない
- 候補が0件になったモデルはゲームが union に入れない（`FieldEvent` で実証）。
  空 `Literal[]` を避ける分岐は存在する。
  ただし0件を観測できたのは `FieldEvent` だけ
- `ReturnAfterCompletion` は1ターン目から毎ターン作られている。
  ただし、`turn_resolution` の候補に入っているかは別で、最終ボスが残っている回の候補には居なかった（2026-12-22 の実機の3回と、`turn_resolution` の候補を書いた記録 37 回の全部。候補は TakeARest・NothingHappens・CallFreeAction・Battle・FieldEvent・EncounterFinalBoss・RetireFromTheQuest）。
  審判の記録 1109 件にも `return_after_completion` の返答は無い。
  最終ボスを倒した後の回の候補は見ていない。
  「攻略しないと帰還できない」は、プロンプト（referee の system の地の文）にも書かれている

討伐以外のクエストをプロンプトの差し替えだけで成立させる案（VERIFICATION.md §2.18）は、帰還が候補に居ることを前提にしている。
使う前に、その回の候補に帰還が居るかを確かめる。

#### フィールドイベントの成否判定（`credibility` と `<確率N%>`）

```text
QuestEventManager(app, event_name, enemies_info, event_turn)
  → quest_referee_event_evaluate_new(...)  = field_event_evaluator
        result_type: certain_success / certain_failure / roll_required
        roll_required なら narration・credibility(1-10)・reference_attribute(6能力値)
  → ゲームが確率に変え、quest_event_log の末尾に `<確率N%: 成功>` を書き足す
  → quest_referee_event_resolve(..., outcome, ...)  結末と効果
```

`resolve` が受け取るのは成功・失敗の結果だけで、確率と能力値は渡らない。
サイコロを振っているのは `QuestEventManager` の中（コンパイル済みで読めない）。

実測（8キャラ、判定121回）:

- 確率が `credibility × 10 + 20` を超えた回は無い（上振れ0回）。
  半数（58回）はちょうどこの値で、残りは -2 〜 -40 の負の差だけが付く ＝ この式は上限
- 実際の成否は宣言どおりの確率で出ている（判定そのものは正直）。
  全体の成功率は 59.5%
- `reference_attribute` は 6能力値から毎回選ばれているのに、その能力値が高いことで確率が上がった回は無い
- `roll_required` 121 / `certain_success` 10 / `certain_failure` 1
  ＝ 入力の 92% がサイコロに回る（「機械的」の実体）
- `credibility` は 4〜6 に 86/121 が集まり、10 は一度も出ていない（プロンプトが「手心を加えないこと」と念を押している側）
- `field_event_evaluator` のプロンプトに能力値は1つも書かれていない。
  LLM は能力値を知らないまま `reference_attribute` を選んでいる

負の差が何に連動しているかは未特定。
参照能力値の種類・キャラごとの固定値・HP や体力・クエストの難易度はいずれも実データに反例があり、レベルとは緩く相関するが式にならない。
判定の瞬間の値はセーブにも LLM の記録にも残らないので実機で立ち会うしかない（`215_probe_event_roll`。VERIFICATION.md §3.17）。

クエストの外の自由入力は別系統で、確率を LLM 自身が出す（§2.26）。

### 2.10 戦闘・フラグ

戦闘終了マネージャは3つあり、経路によって挙動が違う。

| マネージャ | 入口 | `end_phase` 完了時 |
| --- | --- | --- |
| `BattleEndManager` | 通常の戦闘と、闘技場からの撤退 | `in_battle` は 0（ゲーム自身が下ろす）。`in_colosseum_battle` は1のまま |
| `BattleEndInFreeAction` | 自由入力・会話から入った戦闘 | `in_battle` が 1（下ろし忘れ。main_024 で解消） |
| `BattleEndInColosseum` | 闘技場で勝ったとき | 両方 0（ゲーム自身が下ろす） |

`in_battle` はセーブに入り、ロード時の分岐に使われる（`instantale.py:1458` が戦闘BGM、`:1460` がエリアBGM）。
残ったまま保存すると次のロードが戦闘BGMで始まる。
MOD 側でも「戦闘中は出さない」条件に使われるので、フラグが残っているとイベントが出なくなる。
残ったフラグかどうかは `app.current_enemy_dict` が空かで見分ける。

`in_boss_battle` はボス戦の後の戦闘（闘技場）で 0 に戻っていた（1回観測。`322_` のログ）。
`in_colosseum_battle` は `BattleEndInColosseum.execute` の後始末で `in_battle` と一緒に 0 に戻る（`331_` の闘技場での試合。`322_` のログで2秒差）。
ただし戻るのは勝ったときだけで、撤退すると立ったまま残る（`233_probe_colosseum` の実機。
撤退は `BattleEndManager(end_type='escaped')` を通り、そこでは誰も下ろさない）。
2026-10-06 の版でも同じだった（`239_` の実機。撤退で `in_battle` だけが下り、`in_colosseum_battle` は `107_` が下ろした。VERIFICATION_LOG.md §2.89）。
`BattleEndManager(app, end_type)` の `end_type` で観測できている値は `'won'`（通常の戦闘・ボス戦に勝ったとき）と `'escaped'`（逃げたとき）の2つ。
どちらも呼び出し元は `BattlePhaseManager.check_battle_end`。

残ると次の戦闘に影響する。
その戦闘の終わりにゲームが `BattleEndInColosseum` を選び、闘技場に立っていないので施設の `config` に `current_phase` が無く、`KeyError: 'current_phase'`（`instantale.py:8070`）でワーカースレッドが死ぬ（画面は待機表示のまま止まる）。
実測の並びは「闘技場で撤退 → 依頼の戦闘の `battle_start` に `in_colosseum_battle=1` → その戦闘の終わりで例外」。
`107_fix_battle_flag_stuck` がこのフラグも下ろす（版2）。

#### 逃げたときと倒れたとき（主人公の一覧と終わり方）

`233_probe_colosseum` 版3 の実機で、`check_battle_end` と `BattleEndManager.execute` の前後の app を比べた（`331_` の闘技場。ゲーム自身の逃走と、`334_colosseum_custom` が負けを逃走扱いで切り上げた回）。

| 段階 | 逃げたとき | 倒れたとき |
|---|---|---|
| 主人公が一覧から外れる | `resolve_battle_effect`（`instantale.py:7329`）の `remove_party_member('player')`。外した主人公は `app.escaped_member_in_battle` に退避する | `check_character_death`（`instantale.py:7361`）の `remove_party_member('player')`。どこにも退避しない |
| `check_battle_end` の中 | 敵の一覧を空にし（`current_enemy_dict` 1 → 0）、敵を消す演出を1つ予約する（`fade_effect_cue` 0 → 1）。`BattleEndManager(app, 'escaped')` を作り（`instantale.py:7817`）、`True` を返す | `GameOverManager` を作る |
| 判定の後 | `BattlePhaseManager.battle` が終わり方を実行する。その中で退避先から一覧へ戻す（`app.party` 0 → 1、退避先 1 → 0）。フラグ `in_battle` は下りる（`in_colosseum_battle` は上の表のとおり残る） | ゲームオーバー |

- 退避先から戻すときは一覧の末尾へ足す。
  主人公だけが退避先に入った回は `['95', '104', 'player']` になり、画面の仲間欄もその順で並ぶ（読み直すと先頭へ戻る。`ui.player_to_front`。VERIFICATION.md §3.126）。
- `app.party` はキーが `'player'` と仲間の id の辞書（実機のログで `['player', '78']` など）。
  `app.escaped_member_in_battle` も辞書で、値は `Character`（`{'player': 'Character'}` を実測）。
  セーブの `game_variables` では `escaped_member_in_battle` は配列、`party` は id の配列になる。
- `check_battle_end` が `True` を返すと `battle` は戦闘の繰り返しを抜ける。
  `None` を返すと抜けず、敵の次の手（継続効果など）を処理しに行く。
  一覧から消えた敵を引くと `KeyError`（`resolve_opponents`、`instantale.py:7266`）でワーカースレッドが死ぬ。
- 敵の一覧が残ったまま戦闘の欄が折りたたまれると（大きさ 0）、その後に走る敵の欄の更新が `ZeroDivisionError`（`scripts/hud/new_hud.py:2307` の `update_enemy_display`。割る相手は `top_info_layout_battle` の高さ）でゲームごと落ちる。
  ゲーム自身の逃走は判定の中で敵を先に空にするので、この更新は欄が折りたたまれる前に済む。
- 戦闘の点送りの最中に鞄を開いても、戦闘の欄は折りたたまれる（`[384, 456.3]` → `[0, 0]`。`333_` を無効にしても同じ）。
  敵の欄の更新（`update_enemy_info` から `enemy_info` の差し替えを通って走る）は手の約1秒後に走るので、重なると上の 0 除算で落ちる。
  更新が割り算で止まると、敵の名前で引く次の手が `resolve_opponents` の `KeyError` で止まる（更新を呼んで途中で失敗させた回で1回観察）。
  修正は `152_fix_small_bugs`（[VERIFICATION §3.123](verification/3.123.md)）。
- 倒れた仲間も同じく `check_character_death` で一覧から外されるだけで、退避されない。
  一覧に居る仲間は主人公と一緒に動くので、もともと居場所（`location` の area / node / facility）を持たない。
  戦闘の前の記録でも、一覧に居る仲間の居場所はすべて None だった。
  その状態のまま一覧から外されるので、戦闘の後は世界のどこにも立たず、会話にも呼び出しにも出ない。
  セーブでは体力が負のまま、居場所がすべて None で、一覧にも居ない。`state` は空のまま。
  死亡のフラグは付かず、居なくなるのは一覧から外れて居場所が無いことの結果。
- 倒れた主人公を戻さずに終わり方だけを起こすと、主人公が一覧に居ないまま場所の画面に戻る。
  画面の右の欄が空になり、HUD の防御が 0・経験値が負で表示された。
  敵も一覧に残るので、`modfacility` は「ゲームが忙しい」と見て 331 の建物に出口を足さない。

- 逃げる手で審判が逃走と一緒に敵へダメージを付けることがある（実機。`extreme` の `instant_damage`）。
  その一撃で敵が倒れると、判定は逃走より先に全滅を見て `'won'` になり、勝ちの終わり方（`BattleEndInColosseum`）へ進む。
  勝ちの終わり方は退避先から一覧へ戻さないので、逃げた主人公は一覧に居ないまま画面から消え、その状態でセーブに書き込まれる（一覧 `['88']`・退避先 `['player']`）。
  `107_fix_battle_flag_stuck` 版4 が戦闘の終わりとロードの直後に戻す。
- 「逃げる」は主人公の手番の行動で、仲間はその後も同じ巡りで動く。
  仲間が敵を倒し切ると、逃げるを押した戦闘でも `'won'` で終わる（2026-10-06。`316_` の追手3体、仲間2人。押してから終わるまで約40秒、仲間の2人が3体を倒した）。
  逃げた結果を確かめたいときは、仲間を一覧から外してから押す（闘技場では外して逃げると `'escaped'` で終わった）。
  逃げた後も主人公の手番のボタンが並んだまま残る（2026-10-21）。
  `147_fix_party_flee` は、主人公が退避先に入った手の直後に仲間も退避先へ移し、一覧を空にしてゲーム自身の逃走で終わらせる。
  移した仲間も、逃走の終わり方がまとめて一覧へ戻した（実機1回。VERIFICATION.md §3.110）

MOD が負けを逃走扱いで終わらせるなら、判定の外から終わり方を起こす前にこの状態を揃える（敵の一覧を空にし、外された主人公を退避先に入れて、戻すのはゲームに任せる。`334_` の `prepare_escape`）。

#### 戦闘の最中のセーブ

戦闘の最中にも保存できる。
セーブの `game_variables` に `in_battle`（`"normal"` のような戦闘の種類の文字列）・`in_colosseum_battle`・`current_enemy_data`（敵）・`buttons`（`攻撃` など）が入る。
ロードの後の画面は、戦闘のボタンが戻る回と、場所のボタン（移動など）が出る回の2通りを実機で見た。
どちらの回でも、セーブの敵は `current_enemy_dict` に戻る。
そのため、残ったフラグかどうかを敵の有無では見分けられない。
ロードの直後は、並んだボタンのクラスで見分ける（`BattlePhaseManager` / `SkillChoicePhaseManager` / `UtteranceChoiceInBattleManager` / `CancelBattleActionManager`）。

| ロードの後 | フラグを下ろすと | フラグを残すと |
|---|---|---|
| 戦闘のボタン | 戦闘の欄が折りたたまれたままボタンだけが残り、攻撃した後に上の `ZeroDivisionError` で落ちた | 戦闘の続き |
| 場所のボタン | 普段どおり（残った敵も空にする） | フラグと敵を残したまま依頼を始め、闘技場の相手と依頼の敵が1つの戦闘に混ざった |

`107_fix_battle_flag_stuck` 版3 はこの見分けで、戦闘の画面に戻ったときだけフラグを残す。

#### 1手ぶんの内訳（`BattlePhaseManager`）

```text
battle(command, choice_text)
handle_battle_situation(character_key, character_side, battle_action)   1手ぶん
  calculate_battle_effect / resolve_battle_effect / process_battle_text
reduce_status_turns_and_log / check_character_death / check_team_annihilation
check_battle_end / enemy_delete_animation / convert_llm_output_to_instruction_dict
```

敵の手番を回す `enemy_turn_separate` はこの一覧に無い。
スタックでは `BattlePhaseManager.battle` の下のフレームにクラス名なしで出て（`instantale.py:7720`、VERIFICATION_LOG.md §2.40）、`__main__:BattlePhaseManager.enemy_turn_separate` は `UNRESOLVED`（attribute not found）になる。
`battle` の中で定義された関数と読んでいて、`ctx.wrap` ではラップできない。

実測（`308_` のログ）:

- 1手 = `handle_battle_situation` 1回（味方の手も敵の手もここを通る）
- `character_side` は日本語の文字列（`'味方陣営'` / `'敵側'`）。
  列挙値ではない
- `character_key` は敵だと `'<敵名>1'` のように連番付き。
  `Character.name` の側は連番が付かないのでキーと表示名は別物
- 1手で複数の敵に当たる手がある（スキル）
- 倒れた敵は1手の中で `current_enemy_dict` から抜ける。
  1手の前後で敵の状態を比べる MOD は、この抜けた敵を別に拾わないと取りこぼす（`308_` がとどめの一撃を取りこぼした原因）

`resolve_battle_effect` のシグネチャは `(self, character_key, character_side, battle_action, effect_to_enemies, *args)`（recon）。
第1引数は `battle_action` の dict ではなく `character_key`。
`236_probe_enemy_stats` 版5 は、引数の型と主な属性を `kind: resolve_args` の1行で1プロセス1回だけ書く。

> 入れ子の順序（`calculate` → `resolve` → `process`）はシグネチャから読んだだけで実測していない。
> `308_` はこの順序に依存しない形（1手の外側で HP の差を測る）にしてある。

ダメージの計算そのものは `scripts.functions` 側（`get_base_damage_value` / `get_instant_damage`）だが、引数は数値だけで誰に当たった値なのか分からない。
数字が欲しいだけなら HP の前後を比べるほうが確実。

| 誰 | HP の在り処 |
| --- | --- |
| 敵 | `app.current_enemy_dict`（キー → その敵。戦闘の実体の有無もここで見る） |
| プレイヤー | `app.player` |
| 同行者 | 名簿の id から `world.characters`（§2.8） |

`Character` 側は `current_hp` / `max_hp` / `physical_integrity` / `max_physical_integrity`（実測）。
`max_hp` は耐久から決まる（§2.10.4）。

#### 2.10.1 戦闘の審判 LLM の語彙（output_data の実記録より）

1手の中身を決めているのは `scripts.llm.llm_manager_battle` の審判たち。
入出力は `output_data/<世界>/<PC>/<関数名>/N.json` に残る（§1.4）ので、プロンプトもスキーマも遊んだ後から読める（実記録で確認）。

```text
referee_player_attack_new_new(combat_log, actor, party, current_enemy_dict)   通常攻撃
referee_player_skill_new_new(..., skill, ...)                                 スキル
referee_player_any_input_new_new(..., command, ...)                           自由入力
referee_player_any_input_new_new_with_skill(..., command, skill, ...)         自由入力＋スキル
referee_enemy_new / referee_npc / referee_npc_rewrite                         敵と同行者の手
```

自由入力の手にも専用の審判が居る＝戦闘中のロールプレイの入口は MOD なしのゲームにある。

スキーマ（`referee_player_attack_new_new` の実記録）の語彙は、殴る以外を最初から持っている:

| 型 | 中身 |
| --- | --- |
| `SkillEffect` | `effect_id` / `targets`（名前の Literal）/ `modifications` |
| `PowerModification` | `power_increase` か `power_decrease` × `small` / `medium` / `large` |
| `InstantDamage` / `InstantHeal` | `target` / `power`＝`weak` / `normal` / `strong` / `very_strong` / `extreme` |
| `TextStatusEffect` | 名前付きの状態異常。`duration` 3〜5・`intensity` 1〜5・`effects_per_turn`（毎ターンの damage / heal） |
| `RemoveTextStatusEffect` | 名前を指した解除 |
| `AttributeEffect` | `enhancement` / `reduction` × 6能力値（str/dex/con/wis/int/cha）× power 5段 |

戻りの根は `narration` / `skill_effects` / `additional_effects` / `vfx`（8種の Literal。演出の選び方は §2.10.5）。

対象の Literal には手番の側の名前も入る（主人公の通常攻撃なら主人公・仲間・敵の全員）。
相手を選ぶのは審判だけで、`skill_effects[].targets` に書かれた名前に当たる。
敵は `current_enemy_dict` のキーで載る（同じ名前が並ぶと `<名前>2` のような連番付き。プロンプトの敵の欄の `名前` は連番なし）。
キーと `名前` が違う敵を審判が対象にした手は 389 手で、386 手がキー、3 手がどちらでもない語だった。
地の文では敵を斬りながら、対象だけ仲間や自分にした戻りがある（`output_data` の全記録を数えた値）:

| 手 | 記録 | 対象に敵が1人も居ない |
| --- | --- | --- |
| 主人公の通常攻撃（`referee_player_attack_new_new`） | 1250 | 12（仲間8・自分4） |
| 仲間の通常攻撃（`referee_npc` の味方陣営の手） | 184 | 8 |
| 敵の通常攻撃（`referee_npc` の敵側の手） | 937 | 29（敵側を対象にした） |

味方側の20手は、どれも地の文が敵への攻撃だった。
そのうち1手は、`308_` のログで仲間の HP が減ったことまで照合した（`ally <名前> hp` の行）。
敵側の29手には、地の文が「味方が敵を斬った」になっている戻りが混ざる（手番の者を取り違えた描写）。
敵と仲間の両方を対象にした手は無かった。
主人公の通常攻撃で `additional_effects` の `instant_damage` が手番の側に当たった手（7件）は、地の文が反撃や武器の反動を語っていた。

スキルは効果ごとに `target_type`（`single_enemy` / `all_enemies` / `self` / `all_allies`）を持つ。
主人公のスキルの審判にはスキル詳細の欄に、仲間の審判には持っているスキル全部の欄に載る。
効果の向きと対象の側を照合した値:

| 手 | 記録 | 外れた効果 |
| --- | --- | --- |
| 主人公のスキル（`referee_player_skill_new_new`） | 106 | 1（`all_enemies` のダメージが仲間1人だけに当たった） |
| 仲間のスキル（通常攻撃以外） | 498 | 2（`self` の強化が敵1人に、`all_allies` の強化が味方2人と敵1人に掛かった） |

敵向けの効果は約 560 件で、味方に外れたのは1件。
直すのは `319_`（味方側の手だけ）。
審判は指示が無くても状態異常を出す（通常攻撃の記録で、敵の反撃として `TextStatusEffect`（拘束の状態異常、duration 3、毎ターン weak damage）がプレイヤーに付いた実例）。

システムプロンプトは「TRPGの戦闘のダメージ計算を中立の立場で管理する役。
場の状況で同じ技でも結果が変わる」という設定で、プレイヤー情報（HP・profile・traits・武器・防具）と敵の情報・戦闘ログが user 側に載る。

語彙 → 数の変換は §2.10.2。

#### 2.10.2 語彙 → 数の変換（ `222_` で実測。1クエスト・戦闘6回）

生ログと数表は VERIFICATION_LOG.md §2.68。
1手の数の流れは3段階:

```text
convert_llm_output_to_instruction_dict     審判の戻りを平らにする
calculate_battle_effect(battle_action)     素点を作る（instantale.py:7057）
resolve_battle_effect                      防御を引いて HP に当てる
  resolve_allies    (instantale.py:7126)   味方被弾: get_instant_damage(素点, 500)
  resolve_opponents (instantale.py:7262-4) 敵被弾:   get_instant_damage(素点, get_npc_defense())
```

変換後の `battle_action` は審判のスキーマより平らで、キーは `actor` / `narration` / `vfx` / `instant_damage` / `instant_heal` / `text_status` / `escape_from_battle` / `other_action`。
`instant_damage` の1件は `{target, category(physical|magical), power, multiplier}`（`multiplier` は 0.67 / 1 / 1.5 を観測。審判の `modifications` がここにまとめられる）。
`TextStatusEffect` の `intensity` と `effects_per_turn` は変換後には現れなかった。

##### 攻撃（`calculate_battle_effect`）

- 基礎値 = 2 × 幾何平均(character_attack, weapon_attack)。
  `get_base_damage_value` が `statistics.geometric_mean` を呼ぶ（0 を渡すと StatisticsError。実測 390・500 → 883.176 = 2×√(390×500) が一致）
- プレイヤー（能力値オール30・武器500）の実引数は毎手 (390, 500) で不動。
  390 は `Character.attack_power`（筋力 × レベル係数。§2.10.4）
- `get_base_damage_value` を通るのはプレイヤーの手だけ。
  敵も同行の仲間も通らない（VERIFICATION_LOG.md §2.68 / §2.69。仲間の全手が `base=-`）。
  これは仕様。NPC は武器を参照しない旨、公式の回答がある（過去の問い合わせへの返答。実測と一致するのでここに残す。
  この文書で実測でない出所はこの1件）。
  NPC の素点は 2 × `attack_power`（魔法は `magic_power`）× 強度の係数（§2.10.4）
- 強度の係数は power だけで決まり、`multiplier` はこの処理の素点に入らない（§2.10.4）。
  同じ組でも ±5% ほど散る（素点側に乱数がある）

##### 防御（`get_instant_damage(attack, defense)`）

形は引き算:

| | defense ≤ attack/2 | それより深い防御 |
| --- | --- | --- |
| ダメージ | attack − defense（正確に一致） | 緩い曲線で 1 まで落ちる。attack=defense で ≈0.29×attack |

- 敵の防御は `get_npc_defense()`（6能力値の平均 × レベル係数。§2.10.4）
- プレイヤーの防御に渡るのは防具の`防御力`（500 の防具で 500、123 の防具で 123。
  `get_npc_defense()` の値は使われない）

##### 大味さの実体（この帯の実測）

レベル60・試験装備のプレイヤーで、素点 816〜1105 − 敵防御 ~100 ＝ ダメージ 701〜1002、敵 HP は 428〜788 なので毎回一撃。
逆に敵の weak は素点 163 − 防具 500 ＝ ダメージ 1（雑魚は無傷）、ボスの extreme だけ素点 850〜1027 − 500 ＝ 389〜527 が通る。
つまり大味の実体は引き算の防御と、素点・防御・HP の帯の食い違い。
LLM の power の選択は extreme の端でしか意味を持たない。

##### 効かないもの（実測）

- `text_status` は文章だけ。
  拘束の状態異常（duration 3）は `Character.status` 辞書に `{status_name, description, duration}` で書かれたが、直後の自陣の素点は不動・毎ターンのダメージも無し（観測1件）
- 自由入力の防御姿勢は数値に反映されない。
  narration は防御の描写になるが効果リストは全部空（観測1件）。
  被弾を減らしたのは防具の500だけ
- 敵はデバフのスキル（dex 低下・wis 低下）を持つが、MOD なしの戦闘では1手目で倒れるので使う暇が無い。
  戦闘が複数手になった環境（`319_`）では審判が `AttributeEffect` を実際に出した（耐久低下。VERIFICATION_LOG.md §2.71）。
  MOD なしのゲームで捨てられることは変わらない

#### 2.10.3 審判は実際に何を出しているか（記録2869件の集計）

`output_data` に溜まった審判の記録を全部数えた（集計の手順は VERIFICATION_LOG.md §2.85）。
§2.10.1 が「何を出せるか」（スキーマ）、ここが「何を出したか」（分布）。

戻りに理由の欄は無い。
理由に当たるのは `narration` の文章だけで、数として残るのは判定そのもの。

##### 強度（`instant_damage` の power）878件

| 出所 | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| 全体 | 12.2% | 37.8% | 30.2% | 16.5% | 3.3% |
| 通常攻撃 | 6.9% | 60.6% | 21.2% | 9.4% | 1.9% |
| 自由入力 | 3.6% | 22.4% | 47.7% | 21.5% | 4.8% |
| スキル | 28.6% | 54.3% | 2.9% | 14.3% | 0% |
| 敵と同行者 | 39.7% | 12.3% | 19.9% | 24.0% | 4.1% |

自由入力は通常攻撃より高く出る（strong 以上が 74% 対 32%）。
スキルが低いのは、スキル自体の効果と重ねないためと読める。
ダメージの本数は 0本が2006手・1本が848手・2本が15手。

##### 修正（`PowerModification`）690件

全手の 23.7% に付く。

| 修正 | 件数 | その手の平均強度 |
| --- | --- | --- |
| power_increase large | 82 | 2.38 |
| power_increase medium | 356 | 1.45 |
| power_increase small | 143 | 1.00 |
| power_decrease medium | 41 | 0.60 |
| power_decrease small | 41 | 0.31 |
| 修正なし | | 1.75 |

平均強度は weak=0 〜 extreme=4。
increase の small と medium が付いた手は修正なしより低いので、強度と修正は独立ではない。
「低めの強度 ＋ 増加修正」で中間の値を作っており、本当の上振れは large だけ。

スキーマに無い修正も出る（`hit_location_specification` 14件、`duration_change` 12件）。

##### 追加効果

| 種類 | 件数 | 中身 |
| --- | --- | --- |
| `TextStatusEffect` | 205 | 毒12・泥濘の拘束11・怯愕8・体勢崩壊7・足止め7 ほか。`intensity` は 1 が130件と偏り、`duration` はほぼ 3 |
| `AttributeEffect` | 40 | reduction dex が15件で最多。次いで str の増減 |
| `InstantHeal` | 14 | |
| `escape_from_battle` | 0 | 審判からは一度も出ていない |

##### 何が強度を動かしているか

`narration` の語と、その手の平均強度:

| 語 | 平均強度 | n |
| --- | --- | --- |
| 崩れ | 2.06 | 34 |
| 致命 | 2.00 | 29 |
| 粉砕 | 1.86 | 22 |
| 急所 | 1.85 | 26 |
| 貫 | 1.78 | 95 |
| 隙 | 1.65 | 106 |
| 渾身 | 1.16 | 43 |
| 全体 | 1.61 | 878 |

急所・崩れ・致命は上、隙はほぼ平均。
渾身だけ逆に低い。
審判は攻め手の意気込みではなく結果（相手がどうなったか）を見て強度を決めており、渾身は空振り気味の文脈で使っている。

状況の側では、HP が減っているほど強度が上がる（残り25%以下で 2.11・n=9、半分以下で 1.79・n=28、それ以上で 1.69・n=581、最大値超で 1.47・n=128）。
戦闘ログが伸びるほど下がる（開始直後 1.66・n=592、序盤 1.53・n=246、中盤 1.31・n=35）。
どちらも端のサンプルが少ないので傾きの形までは言えない。

#### 2.10.4 戦闘の値の出所（`236_probe_enemy_stats` で実測）

敵・仲間・プレイヤーは、HP・攻撃・防御を同じ式で持つ。
どれも「能力値 × レベル係数」で、レベルは係数にだけ効く。

```text
m = (レベル + 5) ÷ 5                     レベル係数（Lv21 で 5.2、Lv47 で 10.4、Lv60 で 13）

max_hp            = 耐久 × 4 × m
attack_power      = 筋力 × m
magic_power       = 知力 × m
get_npc_defense() = 6能力値の平均 × m     = get_attribute_average() × m
```

- 敵15体・仲間2人・プレイヤー1人（Lv21〜74）が、四捨五入の範囲（HP は ±2）で全員この式に一致した
- `Character.defense` という項目もあるが、観測した全員が 0。
  防御に使われるのは `get_npc_defense()`
- 能力値はレベルアップでは上がらない。
  プレイヤーの能力値はキャラクタ作成で決まり、上がるのは訓練所での訓練だけ（実セーブの Lv1 は 筋力 16〜17・耐久 15〜16・平均 12.5〜13.2）

##### 敵の能力値（段と型）

敵の能力値は、段ごとの基準点を型で振り分けて作る。

```text
get_enemy_attributes_base_point(段, 難易度)  -> 基準点
get_character_attributes(基準点, 型)         -> 6能力値
```

| 段 | 基準点（難易度 20） | 基準点（難易度 46） |
| --- | --- | --- |
| `normal`（雑魚） | 11.37 | 12.34 |
| `miniboss`（中ボス） | 13.37 | 14.50 |
| `boss`（ボス） | 16.52 | 17.92 |

- 敵のレベルは難易度 + 1（§2.20 の表と同じ）
- 基準点は難易度でほとんど伸びない。
  敵が強くなるのは主にレベル係数 m の側
- 観測した型は `balanced`（雑魚）、`tank` / `striker`（中ボス）、`striker` / `juggernaut`（ボス）。
  型は能力値の振り分けを変える（`tank` は耐久が突出、`juggernaut` は筋力と耐久がともに高い）
- 同じレベルの敵でも HP・攻撃・防御が別々に散るのは、段と型による能力値の差（Lv77 の既存の記録で、素点は 2.3 倍、HP は 1.9 倍、防御は 1.6 倍の開き）
- NPC の生成でも `get_npc_attributes(値)` が基準点を出し、`get_character_attributes(基準点, 型)` が振り分ける（観測1件。型 `scout`）

##### 素点（`calculate_battle_effect`）

```text
NPC（敵・仲間）の物理   2 × attack_power × k
NPC（敵・仲間）の魔法   2 × magic_power × k
プレイヤーの物理        2 × √(attack_power × 武器の攻撃力) × k   （get_base_damage_value）
プレイヤーの魔法        2 × √(magic_power × 武器の攻撃力) × k
```

| 強度（power） | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| 係数 k | 1.0 | 1.2 | 1.5 | 約 1.95 | 約 2.45 |

- 5人（敵3体・仲間2人）× 強度5段階 × 物理と魔法を、1通り3回ずつゲームに計算させて得た値（下の「測り方」）。
  NPC の係数は5人とも同じ並びに一致した
- プレイヤーの √ の形はゲーム自身の `get_base_damage_value`（`scripts\functions.py` の `statistics.geometric_mean`。§2.10.2）。
  MOD が変えるのは渡る武器の値だけで、`333_equipment_slots` が入っていると両手の合算に差し替わる（両手に武器が無ければ元の値のまま）。
  3版の実測は 333 入りで、プレイヤーの素点から逆算した武器は 892、その戦闘で渡った値は 900（差し替え無し）。
  魔法の手にも同じ武器の値が渡る
- 仲間も敵と同じ式で、武器は使わない（§2.10.2 の公式の回答と一致）
- 物理か魔法かは、使う能力（`attack_power` か `magic_power`）が変わるだけ
- 審判の `modifications` からまとめられる `multiplier`（2・0.67 など）は、この処理の素点に入らない。
  weak の倍率 2 と 0.67 の素点は、倍率 1 と同じだった。
  次の `resolve_battle_effect` でも掛からない。
  この処理が返した素点が `get_instant_damage` の第1引数になる（`236_` の記録で、戻りに素点のあった実際の手 38 回すべてで一致）。
  つまり MOD なしのゲームでは `multiplier` はダメージに効いていない
- 同じ相手に `instant_damage` が2本あると、戻りの `{相手: 素点}` は後の1本の素点で上書きされる。
  weak×2 と extreme の組は、extreme 1本の素点（基礎値 1185 に対し 2592〜3127）だった。
  前の1本はダメージに効かない
- 揺らぎは1通り3回の幅で平均の 9.8%（中央）、最大 19%。
  ±5% 前後の乱数
- 戻り値は8つの枠の並びで、ダメージは1つ目の枠に `{相手の名前: 素点}` で入る。
  残りの枠は `instant_heal` など他のキーに対応すると見られる（ダメージの手しか観測していない）
- この処理は HP も状態異常も `battle_action` も動かさない（実際の手 18 回で確認）。
  HP に当たるのは次の `resolve_battle_effect` だけ

##### スキルの使用回数

スキルは `Character.skills` に `{名前: {..., "current_uses": 残り, "max_uses": 上限}}` で入る（逃げるは `-1 / -1` で上限なし）。
ゲームは使うたびに残りを減らす。
`236_` の戦闘開始の記録（2日・25回）で分かったこと:

- NPC（仲間と敵）は使い切っても止まらない。
  残りがマイナスのスキルも審判（`referee_npc`）の一覧に `uses_left: -23` のように載り、審判はそれを選び続ける。
  仲間の自己強化が 5 回の上限に対し −23、ボスの全体弱体が 2 回に対し −2 まで減った
- 仲間の残りはゲームが戻さない。
  クエストの終わりをまたいでも、宿屋の休養を2回挟んでも減り続けた
- プレイヤーの残りは戻る。
  3/4 だった回数が、クエストの終わりから宿屋の休養までの間に 4/4 へ戻っていた（どちらで戻したかは切り分けていない）
- 通常攻撃（`16 / 16`）の残りは、仲間も敵も一度も減っていなかった
- スキルの強化・弱体（`type: buff` / `debuff`）は数値に反映されない。
  変換後の `battle_action` に現れるキーは `instant_damage` / `instant_heal` / `text_status` / `escape_from_battle` / `other_action` だけで、`222_` の記録の 990 手に強化・弱体を入れる項目は一度も無かった（審判の追加効果の `AttributeEffect` と同じ。§2.10.2）。
  同じ 990 手の前後の差分で動いた項目は `current_hp` / 場への出入り / `status` / `equipments` だけで、`ability_scores` は一度も動いていない。
  それでも NPC の審判の記録 344 件のうち、強化 84 件・弱体 53 件（4割）がこうしたスキルを選んでいた

`137_fix_npc_skill_uses` が、使い切ったスキルと効果の続いている強化・弱体を審判から隠し、仲間の回数を休養で戻す。
スキルの強化・弱体を状態異常として効かせるのは `319_battle_tactics`。

##### 測り方

`236_probe_enemy_stats` の設定「素点の試し打ち」を ON にすると、戦闘の開始で全員について `instant_damage` を1本だけ持つ行動を作り、ゲームの `calculate_battle_effect` に渡して素点を記録する。
`BattlePhaseManager` は空のインスタンスに `app` だけ持たせて呼べた。
呼ぶ前後で全員の HP と状態異常を比べ、変わらなかった（`dry_abort` は出ていない）。

素点には ±5% ほどの乱数が入るので、試し打ちはゲームの乱数を引く（どの乱数源かは測っていない）。
版3より後の版は、呼ぶ前に `random` の全体・numpy.random（読まれていれば）・`__main__` と `scripts.functions` が持つ `random.Random` の状態を保存し、終わったら戻す。
同じ相手（陣営・名前・レベル）は1プロセス1回だけ試し、素点に入らないと分かった倍率の2通りは試さない（1人12通り → 10通り）。
試し打ちの間は `sys._instantale_probe_dry_run_thread` にそのスレッドの id を置き、`222_probe_battle_mechanics` はその間の計算を記録しない。
マークは立てる前の値を保存して戻す（入れ子でも外側のマークを消さない。236 版5）。
同じマークを `243_probe_value_curves` の一括計測と `215_probe_event_roll` の換算・`244_probe_ability_reads` の試しも立て、`214_` / `215_` / `220_` / `221_` / `222_` / `244_` はマークの立っている自分のスレッドの呼び出しを記録しない（11-03。VERIFICATION.md §3.122）。

##### 記録に残らないもの

自由入力の入力文そのものは残っていない。
357件すべてで user 側は プレイヤー情報・パーティ・敵・戦闘ログ の4ブロックだけで、入力文は引数 `command` として渡り、プロンプトには入らない。
どんな入力が strong を引き出すかを語で数えるには、`referee_player_any_input_new_new` をラップして `command` を記録する必要がある。

#### 2.10.5 攻撃の演出と効果音（`342_attack_animations` で実測）

演出は `BattlePhaseManager.resolve_battle_effect` が `battle_action["vfx"]` を読んで決める。
exe の定数で読めた値と画像のフォルダの対応は次のとおり（`resolve_opponents` の中）。

| vfx | 画像のフォルダ |
|---|---|
| slash | `Assets/effects/battle_dark_/slash1` |
| blow | `Assets/effects/blow` |
| fire / fire_aoe | `battle_dark_/fire2` / `battle_dark_/fire_aoe3` |
| ice / ice_aoe | `battle_dark_/mix_ice_earth1` / `battle_dark_/ice_aoe1` |
| thunder / thunder_aoe | `Thunder_480p` / `Thunder_aoe` |
| earth | `battle_dark_/earth3` |
| water | `485.png_(64x64)` |

- 審判の型（`referee_player_attack_new_new` などの `<locals>.Structure`）の `vfx` は slash / fire / fire_aoe / ice / ice_aoe / thunder / thunder_aoe / earth の8つの Literal。
  `blow` と `water` は処理があるのに選択肢に無いので、MOD なしのゲームでは出ない。
  `referee_member_new_new` の定数には slash / fire / fire_aoe / ice / ice_aoe の5つしか並んでいなかった（型としては未確認）
- 自由入力の審判（`referee_player_any_input_new_new`）は、送信の関数に `<locals>.Structure` を渡した後、答えを関数の中の `FormattedStructure`（同じ8つの Literal。局所のクラスで、モジュールの属性ではない）で作り直す（`llm_manager_battle.py:821`）。
  送信の関数に渡す型だけ広げると、足した値（`arcane`）がそこで `ValidationError` になり、手番のスレッドが落ちる（2026-10-21 の実機。`319_` の防御の手番）。
  モジュールの `FormattedStructure` を替えても届かなかった（実機）
- `out\*.jsonl` に残っていた審判の戻り 6230 件のうち、slash が 5415 件（87%）
- `Assets/effects` の画像のフォルダ 75 個のうち、ゲームが使うのは上の 10 個だけ。
  武器・体の攻撃に使える画像は slash1・slash2・blow（どれも 64x64・8〜10 コマの白い筋と粒）しか無い
- 効果音は `SoundManager.play_sound(app, sound_src)` の2つ目に名前を渡して鳴らす。
  名前の表は クリック / ダメージ1〜3 / 斬撃 / 打撃 / 炎（小・大）/ 雷（小・大）/ 氷（小・大）/ 接敵（通常・ボス）/ 取引開始。
  戦闘の画像と音は `resolve_battle_effect` の中で Clock に積まれ、少し後に出る（`235_probe_sound_effects` の呼び出し元が `<lambda>`）。
  実測では手から約0.4秒後
- 1体の画像は `InstantaleApp.effect(src, width=192, height=192, pos_hint={敵の位置})` → `InstanTaleHUD.start_effect`、全体の画像は `InstantaleApp.window_effect` → `InstanTaleHUD.start_window_effect` を通る（全体は1手に1回）。
  場面の切り替え（`simple_fadeout` / `frames_gyaku`）と雷の全体（`Thunder_aoe`、960x960）も window_effect
- 画像は `NearestNeighborImage` で、フォルダのコマを名前順に約 0.07 秒ずつ出す。
  拡大は最近傍なので、64 の画像はドット絵のように粗く出る。
  絶対パスのフォルダも再生できる
- ダメージの無い手（強化・弱体化だけ）と、敵が味方を打つ手（`character_side` が `敵側`）には画像を出さない
- 全体の画像（window_effect）は、再生が終わっても部品を外さず、最後のコマを出したまま残る。
  2026-10-21 の実機では、場面の切り替えの `frames_gyaku\frame_029.png` が不透明度1のまま残っていた。
  ゲームが使う画像は最後のコマが空なので見えない。
  1体の画像の部品は再生の後に残っていなかった。
  ゲームに在って使われていない画像のうち、`342_` が使う9つ（`fire_aoe4`、`battle/` の `wind2`・`wind_aoe2`・`thunder_aoe2`・`wisp1`・`wisp_aoe1`・`neutral_energy1`・`neutral_energy_aoe1`・`water_aoe1`）は最後のコマが空でない。
  `battle_dark_` の下の画像は、最後に空の `image_end.png` を置いたものが多い

### 2.11 BGM

```text
play_music_from_src(app, src)   app.music に差し替えて再生
stop_music(app)                 app.music を止める
apply_music_volume(app)         main_023 で追加
```

`SoundManager` のメソッドは実測で6つ（上記＋`play_sound` / `play_sound_from_src` / `stop_sound`）。
`106_` がラップしているのは4つで、`apply_music_volume` は `app.music` を差し替えないのでラップしていない。

`app.music` が「今鳴っている曲」の唯一の参照。
この参照を失った曲は止められなくなり、プロセスが終わるまで残る。
チャンネルは8本しかないので、埋まると効果音も鳴らせなくなる。
`BattleEndInFreeAction` の復帰呼び出しは、app ではなく別のオブジェクトを渡してくる。
`app` を受け取る関数をラップするときは、渡されたものが app か確かめること（`getattr(x, k, "<missing>")` で「属性が無い」を `None` と区別して記録する）。

音の状態は自前で記録せず、pygame から取得する。
`Sound.get_num_channels()` と `pygame.mixer.Channel(i)` で今どの音が鳴っているかが分かる。
曲は再生のたびに `Sound(パス)` で作られるので、`SoundManager.sounds`（起動時に読む15種）と `play_sound*` の分を除外集合にすれば、残ったループ音は曲と言える。
`207_probe_battle_bgm` 版4 は `mixer` の行で、鳴っているチャンネルごとに音の名前を添える。
`app.music` と同じ音は `app.music`、再生・停止の関数に渡された相手の曲は `target.music`、`SoundManager.sounds` の音は `sounds[名前]`、どれでもない音は `other 長さs`。
曲の本数 `music=N` は `app.music`・`target.music`・30秒以上の `other` を数える（行の例 `2/8 channel(s) busy: [0, 3]  music=1 (0=app.music, 3=sounds[斬撃])`）。
11-03 の依頼の戦闘では、効果音は `sounds[名前]` ではなく `other 3.1s` で出た（`342_attack_animations` は `SoundManager.sounds` の外の音のファイルを鳴らす）。
曲は `other 104.2s`〜`179.8s` で、30秒の境目で分かれた。

止められなくなった曲は、止めずに `app.music` へ入れ直すと音が途切れず、しかも以後ゲーム自身の `stop_music` が効くようになる。

#### 効果音（`235_probe_sound_effects` で実測）

効果音は2通りで鳴る。

```text
play_sound(app, 名前)              起動時に読んだ `SoundManager.sounds` のキー。戦闘の '斬撃' / 'ダメージ1' / 'ダメージ3' など
play_sound_from_src(app, パス)     'Assets/sounds/sounds/ui/拠点/移動(屋外-屋内).wav' / '購入.wav' /
                                   'ui/クエスト/戦闘開始(雑魚).wav' など、画面の操作の音
```

装備の音は `ui/常時/装備する.wav` と `ui/常時/装備を外す.wav`（`play_sound_from_src`）で、`ItemEquipManager.equip_item` / `ItemUnequipManager.unequip_item` を1回呼ぶたびに1回鳴る。
所持品の画面を開く音は `ui/常時/アイコン_鞄.wav`。

どちらも呼んだ関数の中では鳴らさず、Clock に登録した lambda からメインスレッドで鳴らす（呼び出し元は `<lambda> (instantale.py:7237)` ← `post_idle`）。
戦闘の手はワーカースレッドで走り、その手の効果音は数百ミリ秒遅れてメインスレッドで鳴る。
したがって「ある関数を呼んでいる間だけ音を止める」ようなラッパーでは止まらない。
鳴らしたくない音は、音の元になる呼び出し（装備なら `ItemEquipManager.equip_item`）をしないことで止める（`333_` の版20）。

#### エリアBGM

パスはエリア生成時に確定し、セーブに書き込まれる:
`areas["7"]["bgm"] = "Assets/sounds/musics/town/solemn/Ambient 7 Loop.mp3"`。
フォルダ2階層が判定結果で、1階層目は `town|village|city|dungeons|battle` ＝ `area["size"]`、その下が雰囲気（`calm` / `eerie` / `majestic` …）。

- フォルダは `area["size"]` から決め、保存済みパスから取ってはいけない（誤ったフォルダに入ったエリアが永久にそのフォルダ内で再配分され続ける）
- 表記揺れ: エリアは `dungeon`（単数）、フォルダは `dungeons`（複数）
- `musics/` 直下の単発曲を指しているエリアは意図的な指定とみなして触らない
- どのフックで `bgm` が確定するかは特定できない。どれが何回発火しても結果が変わらない書き方にして、全部をフックする（実測では `save_world_json:write_obfuscated_json_file` だけが発火した。VERIFICATION.md §3.4）

土地の曲が `play_music_from_src` へ来る経路（`207_` の `out\battle_bgm.log` 2世代、357 回）:

| 呼び出し元（`instantale.py` の lambda） | 場面 | 回数 |
|---|---|---|
| `:1464` | ロード直後・タイトル画面から入ったとき | 100 |
| `:10440` | 土地の移動 | 55 |
| `:8000` | 戦闘の終わり | 154 |
| `:6656` | 依頼の終わり（`QuestEndManager`） | 19 |
| `:6168` | 依頼の始まり（`QuestStartManager`。ダンジョンの曲） | 19 |
| `:1027` / `:8038` / `:8102` | 場面は特定していない | 4 / 3 / 3 |

357 回とも渡してくる物は app（本節冒頭の「app でない物」はこの2世代には無い）。
`MovePhaseManager` からは 0 件。
施設の出入りではゲームは曲を鳴らし直さない（`324_` は `move_phase` の復帰後に自分で鳴らし直す）。

乱数は MOD 専用の `random.Random` を使う（グローバルから引くとゲーム自身の乱数列がずれる）。

#### 戦闘BGM

戦闘曲は `instantale.py:6995` の lambda（`Clock` 経由、MainThread）が `play_music_from_src` に `Assets/sounds/musics/battle/1. Echoes of Valhalla.mp3` を固定で渡して鳴らす（実機ログ 13 回、全て同一）。
戦闘の種類はパスには現れず、曲が鳴る時点のフラグでだけ見える:

| 種類 | 曲が鳴る時点のフラグ | `BattleStartManager(app, enemy_type, ...)` の `enemy_type` |
|---|---|---|
| 通常（依頼中の遭遇） | `in_battle=1` | `'in_quest'` |
| ボス（`QuestEncounterFinalBoss`） | `in_battle=1 in_boss_battle=1` | `'in_quest'`（通常と同じ語） |
| 闘技場（`ColosseumMatchStart`） | `in_battle=1 in_colosseum_battle=1` | `'colosseum'` |
| 衛兵 | `in_battle=1` | `'guard'`（§2.20） |

（2戦＋7戦。`322_battle_bgm` の `[BGMPICK]` の行）

闘技場の相手は `scripts.llm.llm_manager:colosseum_enemy_generator(location, area, world, npc_difficulty_level)` が作り、施設の `config` に `current_phase` と `enemy_data`（相手の生データ）として貯まる。
`enemy_data` のフェーズのキーは、セーブから読むと文字列の `"0"` / `"2"` / `"4"` …、読み込みの後に戦った分は数の `0` / `2` / `4` …で、読み直すまで混ざる。
プロンプトは 世界観 / エリア名と概要 / 施設名と概要（`location` の `name` と `description`） / 強さのランク の4つだけで、前に出た相手は載らない（`output_data\...\colosseum_enemy_generator\N.json`）。
同じ施設で同じ人物に収束することがある（`331_` の闘技場で4試合とも同じ名。あちらは既出の名を概要に足して避けている）。
エリアの概要に主人公の名前が載っていると、相手にその名前を付けることがある（実機。`334_` が防ぐ）。
相手が主人公と同じ名前だと、審判の攻撃先は名前で引くので、主人公の攻撃が自分にも当たる（2つの `get_instant_damage` が同じ手に並んだ。VERIFICATION.md §3.126）。

相手のランクはその土地の依頼の難易度から決まる（`233_probe_colosseum` の実機。4つの闘技場・16点が一致）。

    rank(n) = round(D * (9 + 4n) / 18)     D = その土地の依頼の難易度、n = current_phase / 2

初戦は D の半分で、1試合ごとに D の 2/9 ずつ増える。
頭打ちは無い。

| 闘技場 | D | ランク（`current_phase` 0, 2, 4 …） |
| --- | --- | --- |
| 元からある闘技場 A | 29 | 14 / 21 / 27 |
| `331_` が建てた闘技場 | 60 | 30 / 43 / 57 / 70 / 83 / 97 |
| 元からある闘技場 B | 61 | 30 / 44 |
| 以前に記録した闘技場 | 70 | 35 / 51 / 66 / 82 / 97 |

`D` は `get_quest_difficulties(area, world)` が返す一覧の平均を四捨五入した値（店の品揃えと同じ源。§2.13.1.1）。
4つの闘技場で一致し、中央値では合わない。

| 土地の難易度の一覧 | 平均 | 中央値 | `D` | ランクの実測 |
|---|---|---|---|---|
| 61 / 60 / 62 | 61.00 | 61 | 61 | 30 / 44 / 58 |
| 63 / 61 / 57 | 60.33 | 61 | 60 | 30 / 43 / 57 / 70 / 83 / 97 |
| 72 / 70 / 66 | 69.33 | 70 | 69 | 34 / 50 |
| 28 / 34 / 33 | 31.67 | 33 | 32 | 16 / 23 / 30 / 37 |

切り捨てと四捨五入を分けたのは4つ目の土地で、切り捨ての 31 なら 16 / 22 / 29 / 36 になる。
プレイヤーのレベルには依らない（レベル1の主人公でも 30 で始まった）。
プロンプトの中の説明ではランク1が雑魚、ランク70が「歴史に名を残す勇者や魔王、神の化身に値するほどの強者」なので、D が 60 を超える土地では5〜6試合目にその上へ出る。

ゲームは決めたランクを3か所で別々に使う。

| 使い道 | どこ |
|---|---|
| プロンプトに載せる | `colosseum_enemy_generator` の第4引数 |
| 施設に書き込む | `config.enemy_data.<phase>.data.rank`（LLM の応答に `rank` は無い） |
| 相手の数値を作る | `scripts.functions:get_enemy_exp_lvl` / `get_enemy_attributes_base_point` の第2引数（§2.20） |

プロンプトの値だけを書き換えても相手は弱くならない（`334_colosseum_custom` 版1の実機）。
上限70を適用して、プロンプトを 71 → 70 / 85 → 70 に下げた。
それでも敵のレベルは 72 と 86 のまま、書き込まれた `data.rank` も 71 / 85 のままだった。
懸賞金も、書き込まれたランクのほうで決まった（同じ回で 426 と 452 と別々の額）。
強さを動かすなら3か所とも揃える。
敵のレベルは `格 + 1`、HP は同じランクでもばらつく（rank 44 で 440 と 640）。
記録した場所は `state\modfacility\<世界×主人公>.json` の `snapshot.config.enemy_data.<phase>.data.rank` と、`output_data\...\colosseum_enemy_generator\N.json` のプロンプト末尾の「相手のランク」。
これはゲーム自身が決める値で、`331_facility_investment` は難易度に何も渡していない。

試合の終わり方は3つあり、`current_phase` の動きが違う（`233_` の実機）。

| 終わり方 | 通る経路 | `current_phase` |
| --- | --- | --- |
| 勝ち | `BattleEndInColosseum.execute` → `end_phase` → `colosseum_battle_summarizer` | +2 |
| 逃げ | `BattleEndManager.end_phase`（`BattleEndInColosseum` は来ない） | 据え置き。次に申し込むと同じランクの相手が作り直される |
| 負け | `check_character_death` → `GameOverManager`（`in_colosseum_battle` は立ったまま） | ゲームオーバー |

報酬は勝ったときだけで、`end_phase` の中で所持金に入る（`BattleEndInColosseum.execute` → `instantale.py:8105`、ワーカースレッド。Clock 待ちではない）。
額に乱数は乗っていない（同じ闘技場・同じランク58で、セーブ → 勝つ → ロード → 勝つ を実機で通し、相手の名前が変わっても2回とも 359）。
ただしランクだけでは決まらない。
ランク30 は `D` 60 と 61 の初戦ではどちらも 173 だったが、`D` 32 の3試合目では 177 だった。

| `D` | 試合（`n`） | ランク → 額 |
|---|---|---|
| 32 | 0 / 1 / 2 / 3 | 16 → 133 / 23 → 154 / 30 → 177 / 37 → 244 |
| 60・61 | 0 / 1 / 2 / 3 / 4 / 5 | 30 → 173 / 43 → 282・44 → 288 / 58 → 359 / 71 → 426 / 85 → 452 / 97 → 454 |
| 69 | 0 / 1 / 2 / 3 / 4 / 5 | 34 → 211 / 50 → 317 / 65 → 393 / 80 → 450 / 96 → 452 / 111 → 454 |

額は施設に書き込んだ `data.rank` からは決まらない（`334_colosseum_custom` の実機）。
上限で `data.rank` を下げた試合でも、ゲーム自身が計算したランクの額が出た（`D` 69 の3試合目でランク 65 を 40 に下げても 393、2試合目で 50 を 40 に下げても 317）。
ゲームは `D` と `n` から額を別に計算していると見られるが、式は特定していない。
伸びは高いランクで鈍り、ランク70を超えると頭打ちになる（80 以上はどれも 450〜454）。
単純な式（線形・対数・平方根・飽和型）はどれもランクの点に一致しない。
倍率で乗せるぶんには困らない（`334_colosseum_custom`）。
参加費は取らない（受付の口上は「報酬は客の賭け具合で決まる」）。
試合の要約は `colosseum_battle_summarizer` が作るが、`output_data` には `guard_battle_summarizer` の名前で保存される（ゲーム側の取り違え）。

`play_music_from_src` は絶対パスを受け付ける（ゲームのフォルダの外に置いた曲が鳴った）。
`106_` の戦闘曲判定は `/musics/battle/` の部分一致なので、外に置く曲もそのフォルダ名の下に置けば戦闘曲として扱われる。

### 2.12 LLM 経路とプロンプト

```text
llama_cpp_runtime_completion:LlamaCppClient.chat                             上流
llama_cpp_runtime_completion:LlamaCppClient._apply_chat_template             messages
llama_cpp_runtime_completion:LlamaCppClient._post_with_model_loading_retry   payload
scripts.llm.request_llm_inference_llama_cpp_completion:send_request*         ローカル
scripts.llm.request_llm_inference_gemini_test_streaming:send_request*        Gemini（実測）
scripts.llm.request_llm_inference_openai:send_request*                       OpenAI（実測）
scripts.llm.request_llm_inference_claude:send_request*                       Claude（実測）
scripts.llm.request_llm_inference_any_server:send_request*                   任意互換
scripts.llm.llm_manager:*                                                    マネージャ群
```

#### 送信関数は部品ごとに別の関数（main_026 から）

`scripts.llm.llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` は、それぞれプロバイダの `send_request*` を持つ。
main_025 までは、どれもプロバイダの関数を from-import した同じ関数だった。
main_026 からは、部品ごとに別の関数になった。
部品ごとに `scripts.llm.output_language.localized_request`（ロシア語のとき出力言語の指示を足すラッパー）でラップし直すため。
`__wrapped__` をたどると、同じプロバイダの関数に着く（2026-10-15 にゲームの中で id を比べた）。

| リクエスト | 送る部品 |
| --- | --- |
| 会話・語り・依頼の進行・売買・エピローグなど | `llm_manager` |
| 戦闘の審判 | `llm_manager_battle` |
| 世界の生成（`create_world_overview` / `create_story` / `create_settlement_detail` / `settlement_quest_generator`） | `llm_manager_world_generate` |
| キャラの作成（`create_character` / `create_look`） | `llm_manager_character_create` |

`llm_manager:send_request` だけをラップして同じ関数の別名を差し替える形では、戦闘・世界の生成・キャラの作成のリクエストに届かない。
ローダの `llm.MANAGER_SEND_TARGETS` は部品ごとにラップする（VERIFICATION.md §3.100）。
ローカル（llama.cpp）のリクエストは、どの部品から送っても `LlamaCppClient` を通る。
言語別のモジュール（`scripts.llm.english` など）にも同じ組の送信関数があり、使われるのは画面の言語の側だけ（§2.12.3）。

送信関数は `AIManager.set_ai_models` のたびに作り直される（2026-10-15 にゲームの中で前後の id を比べた）。

- `set_ai_models` は、タイトル画面の「開始する」と世界の生成の画面に入るたびに、メインスレッドで走る。
  7つの送信関数をすべて新しい言語のラッパーで置き直すので、前に適用したラッパーは外れる。
  言語のラッパーは `set_ai_models` の中（`instantale.py:519`）で、部品ごとに1回ずつ掛かる
- 途中では、送信関数にまだプロバイダの元の関数が入っている。
  そこをラップして同じ関数の別名を差し替えると、プロバイダの属性（`request_llm_inference_*.send_request`）までラッパーに替わる。
  続く言語のラッパーはそれをラップするので、以後の作り直しでもラッパーが中に残る
- 言語のラッパーは `functools.wraps` で、ラップした関数の `__dict__` をコピーする。
  ローダのラッパーをラップすると、ローダのマーク（`__instantale_patch__` など）と `__original__` がコピーされ、ゲームの関数がローダのラッパーに見える
- main_025 までは、ローダが差し替えたプロバイダの関数が作り直しのたびに入り直したので、ラッパーが外れなかった
- ローカル（llama.cpp）は、起動してタイトル画面に着いた時点で、4つの部品の `send_request` がプロバイダの元の関数（同じ関数）だった。
  「開始する」の後は、クラウドと同じく部品ごとの言語のラッパーになる。
  `send_request_with_no_structure` は「開始する」の後も、`llm_manager`・`llm_manager_battle`・プロバイダの属性が同じ関数のままだった（2026-10-15）

ローダは `set_ai_models` の直後にラップし直し、途中ではラップしない（TECH.md §5.3）。

#### プロバイダは1つだけ import される

外部APIキー（クラウド）はプロバイダごとの `request_llm_inference_*` を通り、`LlamaCppClient` を通らない。
使われるモジュールは1つだけが import され、残りは `sys.modules` に載らない（Gemini セッションの実測では gemini だけが載り、llama_cpp と any_server は `[not loaded]`）。

この性質はローダ側の判定にも使っている。
クラウドと分かった時点でローカル専用の保留を解除する（`llm.is_cloud_runtime()` / TECH.md §3.4）。
解除しないと `llama_cpp_runtime_completion` 宛ての保留14件が残り続ける。

プロバイダごとの内部（実測）:

| | Gemini | OpenAI / Claude |
| --- | --- | --- |
| 境界 | `send_request(manager_name, message, structure, model=None, max_tokens=30000, timeout=None)` | 同形 |
| クライアント | `google.genai` の `Client` 直 | `openai.OpenAI` / `anthropic.Anthropic` 直 |
| 既定モデル | `gemini-3.5-flash` | `gpt-5.4-nano` / `claude-sonnet-5` |
| 特徴 | ストリーミング収集（`_stream_and_collect`）、pydantic 検証に失敗した部分木だけを修復するループ（最大3周）、`SCHEMA_IN_PROMPT = True` でスキーマ文を `send_request` の中で足す | 修復ループもスキーマ埋め込みも無い（構造化出力を API に任せる） |

- 任意の OpenAI 互換サーバー（`llm_inference` が `any_server`。宛先は `cloud_model_setting.any_server` の `base_url` と `models`、既定の宛先は `http://localhost:1234/v1`）は、`openai.OpenAI` の `beta.chat.completions.parse` に pydantic の型を `response_format` で渡す（exe の定数）。
  SDK が型を `response_format.json_schema.schema` に直して `SyncAPIClient.post` で送るので、互換サーバー（LM Studio など）はその型から grammar を作る。
  型に件数の上限が無いと、内蔵の llama.cpp と同じく敵の一覧を書き足し続ける（`139_`。VERIFICATION.md §3.135）。
  プロンプトに型の文は埋め込まない
- Claude では依頼の生成（`random_quest_generator`）が通らない（2026-10-08 の実機。anthropic 0.105.2）。
  型（`QuestStructure`）は `output_config.format` に約 9000 字の JSON Schema として載り、API が `400 The compiled grammar is too large` で拒否する。
  ゲームの既定の `claude-sonnet-5`（`136_` の差し替えを OFF にした状態）でも、`claude-haiku-5-5` でも同じ。
  ゲームは1回のリクエストで約30回送り直し、その後「リクエストを再実行」のボタンを出して待機のまま止まる。
  型は世界に依らず（`$defs` 17個。`ItemData.item_category` の6択と `Skill.effects` の3択の `anyOf`、上限の無い配列の入れ子）、掲示板の「クエストを探す」も同じ関数なので同じく止まるはず（掲示板からは試していない）。
  OpenAI（Luna）では通っている。
  中身を決めない object（`{"type": "object"}`）は API が拒否し（`additionalProperties` を false にせよ）、3択を1つの object にまとめる形と深い選択肢を外す形も文法が大きすぎた。
  効果の3択（`$defs/Skill/properties/effects/items`）を文字列の欄にすると通る。
  `136_` がこの形で送り直し、応答をゲームの型で読む前（SDK の `post_parser` の前）に object へ戻す
- SDK のリソースは、作られたときのクライアントの `post` を保持する（Stainless 製の openai / anthropic 共通）。
  `client.messages` は `SyncAPIResource.__init__` で `self._post = client.post` を持つので、後からクラスの `post` をラップし直しても、作られた後のリソースは前の関数を呼び続ける。
  ゲームはクライアントを使い回すので、ローダは注入の終わりに取得し直させる（TECH.md §5.3）

#### プロバイダに依存しないフックのしかた（`111_` v4 のパターン）

送信モジュールを名指しせず、`llm_manager:send_request` / `:send_request_with_no_structure` をラップする。
この2つは使われる送信モジュールから from-import した別名なので、alias_scan が同じ関数を持つ全モジュールを差し替え、どのプロバイダでも1箇所で効く。
プロバイダ名はラップした元関数の `__module__` から採れる。

注意点が2つある。

- ローカル実行では、この地点で本文を触ってはならない。
  `send_request` は内部で別スレッド（`send_request_on_id`）に降りてから `LlamaCppClient` を呼ぶ。そのためスレッド単位の一回制御が効かず、`chat` 側のフックと二重適用になる（`111_` は llama.cpp の送信モジュールが import されているかで見分けて、元の関数をそのまま呼ぶ）
- この別名はプロバイダの初期化時に作られる。
  起動直後に注入すると `llm_manager` は import 済みなのに `send_request` がまだ無い（モジュールの有無ではなく属性の有無）。
  ローダの保留機構はモジュール単位なので、無かった別名は監視して、作られた時点でラップする

#### フックの位置と件数の読み方

- ストリーミング経路は `_post_with_model_loading_retry` を通らない。
  `prompt` と `json_schema` が揃う唯一の地点はそこだが、実際に流れるのは `chat` 側。
  位置が確信できないときは、判定条件を保ったまま複数箇所にフックする
- その代償として、ログの件数は呼び出し回数と一致しない。
  1回の推論が複数のフック地点から記録されるので、行を数えると実際の3〜4倍に膨らむ（実測: 146行 → 相異なる秒は 41）。
  数えるならタイムスタンプで一意化してから
- `output_data/` の記録は `LlamaCppClient.chat` より上流で取られる。
  保存は `send_request*` の中（`save_output_log`）なので、`chat` をラップして書き換えた内容は記録に映らない。
  `chat` にフックした MOD の判定は、その MOD 自身のログで行うこと（VERIFICATION_LOG.md §2.43 も参照）
- `manager_name` を自前の名前にすると、自前のプロンプトも
  `output_data/<世界>/<PC>/<manager_name>/N.json` に残る

#### 本文の形

- プロセス内の本文は復号済み。
  プロキシが見ていた HTTP ボディでは改行が `\n` の2文字、日本語が `\uXXXX` だった。
  ボディの形を前提に書かれた文字列（プロキシ用の置換ルールなど）はそのままでは一致しない
- `message` はリストで渡す。
  引数名は単数形だが中では `自前のリスト + message` をしているので、文字列のまま渡すと `send_request_on_id` で `TypeError`。
  形は `[{"role": "user", "content": ...}]`

  > この例外は呼んだ側に飛んでこない。
  > ゲームが内部で立てた別スレッドで起きるので、呼び出しが返らないという形でしか現れない。
  > `send_request` を呼ぶ MOD は「返ってこない場合」を自分で処理すること。
- `send_request_with_no_structure` は `str` を返す（`output_data/` の `{"text": ...}` は保存側の形式）
- `quest_event_log` はリストではなく文字列。
  区切り（「〈プレイヤーの入力〉」）で割る
- `messages` の重複は完全一致・隣接で現れる。
  `(role, content)` の比較で除ける
- ゲームは `json_schema`（grammar の実体）と同じスキーマを、Python dict の repr としてプロンプト本文にも埋め込む。
  構造は grammar がトークン単位で強制するので、本文側に必要なのはフィールド名・enum 候補・参照先の型名だけ:

  ```
  元:   {'$defs': {'Location': {'properties': {'name': {'title': 'Name', 'type': ...
  後:   Location: name, kind:∈{shop,inn}
        Area: name, locations:Location[], atomosphere:∈{tense,normal}, note?
  ```

- `ast.literal_eval` は使えない（式1個しか受け取れず終端位置を返さないので、プロンプトの途中から読み始めて置換範囲を決められない）。
  再帰下降パーサが要る

#### 送信と待ち（実測。2026-10-09、Claude）

`send_request` / `send_request_with_no_structure` はどのプロバイダの送信モジュールでも同じ形で、送信を別スレッドに出して自分は待つ。
入れ子の関数のクロージャは、gc から引いた関数の `__closure__` で読めた（実行中のフレームの `f_locals` は空。TECH.md §6.3）。

| 入れ子の関数 | クロージャ | 役目 |
|---|---|---|
| `send_request_on_id` | `abandoned` / `finished_event` / `hide_llm_regenerate_button` / `on_invalid_api_key` / `send_request_on_id_main_body` | 送信スレッドの target（スレッド名 `Thread-N (send_request_on_id)`）。本体を呼ぶ |
| `send_request_on_id_main_body`（`backoff` のラッパー） | `target` / `giveup` / `max_tries` / `wait_gen` / `wait_gen_kwargs` ほか | `backoff.on_exception(expo, Exception, max_tries=32, giveup=should_give_up, base=1, factor=1.1)`。`giveup` は送信モジュールの `should_give_up` をリクエストのたびに引く |
| `send_request_on_id_main_body`（元の本体） | `current_request_id` / `message` / `response_from_llm` | SDK を呼び、答えを `response_from_llm` に書く |
| `count_request_wait` | `current_request_id` / `finished_event` / `show_llm_regenerate_button` | 時間内に `finished_event` が立たなければ「リクエストを再実行」を出す |
| `show_llm_regenerate_button` | `raise_regenerate_flag` | ボタンを出す。押すと `raise_regenerate_flag` |
| `raise_regenerate_flag` | `regenerate_flag` | 送り直しのフラグを立てる |

- 待っている側が見ているのは `response_from_llm`。
  外からセルに値を書くと、待ちはすぐ返った。
  `finished_event` は再実行のボタンのタイマー用のフラグで、立てても待ちは返らず、ボタンが出なくなるだけだった
- 待っている側は、答えを添字で引いてから返す（`request_llm_inference_claude.py:220`。答えの代わりの物を書くと `TypeError`）
- 送信スレッドが例外で死ぬと `response_from_llm` は空のままで、待ちは再実行のボタンを押すまで続く。
  ボタンは同じ文章を送り直すので、直らない誤りでは同じ所で止まる
- `should_give_up` は 4xx でも偽を返す（404 の `model: ...` を32回まで送り直す作り）。
  ローダの `stalls` が 4xx を3回目で打ち切り、待ちを起こして行動を中断させる（TECH.md §5.12）
- 送信関数の `timeout` は待ちを打ち切らない。
  2026-10-15（main_026）に、長い返事になるリクエストを `timeout=0.5` で送ると、クラウド（Haiku 5.5）は 7.86 秒、ローカル（llama.cpp）は 5.83 秒後に返事を最後まで返した。
  クラウドで送ったのは1回で、時間切れの送り直しも無かった。
  ローダの `llm.ask` と `335_` は、待ちを打ち切らず、`timeout` を過ぎたらログに出す（TECH.md §5.3）

#### クエスト1件に関わるマネージャ

| マネージャ | 役割 | 討伐固定の文言 |
| --- | --- | --- |
| `random_quest_generator` / `settlement_quest_generator` | クエスト構造の生成 | 有 |
| `quest_starter` / `_with_party` | 開始ナレーション＋初期選択肢 | 無 |
| `quest_referee_with_free_action` / `quest_referee` | 毎ターンの進行判定 | 有 |
| `field_event_evaluator` | 入力を「確定」か「確率判定」に振り分け（§2.9） | 無 |
| `quest_referee_event_resolve` / `_event_rewrite` | イベントの結末と効果 | 無 |
| `quest_summarizer` ほか | 帰還後の要約 | 無 |

討伐前提が書かれているのは生成と進行判定の2箇所だけで、イベント処理と描写はクエスト種別に依存していない。

#### サイドカー

`LlamaCppSidecar` は5メソッド（`__init__` / `start` / `_kill_existing` / `_find_free_port` / `_wait_for_ready`）。
`start` の `additional_params` はリストなので `--parallel 1` の追加は容易。
InstantaleLLMProxy と併用する場合、多重起動抑止だけは所有者調停が競合する（プロキシ側を `singleton_enabled=0` にする）。
DEDUP / COMPACT / EVENTLOG は二重に適用しても結果が変わらないので、併用してよい。
プロキシ側のログに出たら MOD の取りこぼしなので、検出器にもなる。

#### ゲームのリクエストは型と食い違う書き方をしている（2026-10-31 の洗い直し）

どれも 10-14 の更新の後のゲームのリクエストと型で確かめた（型の記録がそれより前のリクエストは exe の中の定義と突き合わせた）。

- `quest_referee_event_resolve`: 「失敗した結果何も起こらないものは'miss', 成功した結果何も起こらないのは'escaped'とすること」と書くが、効果の種類は damage / heal / get_item / text_status_effect / start_battle / no_effect で、どちらも無い。同じリクエストの効果の一覧は `no_effect` を挙げる
- `quest_referee_with_free_action`: 「battleよりもmove_and_battle, field_eventよりもmove_and_event」と書くが、`turn_resolution` に無い。型には `move_to` がある
- 品を作るリクエスト（random_quest_generator・settlement_quest_generator・shop_item_generator_ordinary・master_ai_item_generate）: 「液状の生物の一部はliquid_material」と書くが、素材の種類（`Material.sub_type`）に無い
- 難易度と価値: リクエストは「難易度は N/70」「この世界における最低が1で最高が70」と書くが、ゲームの上限の定数（`QUEST_DIFFICULTY_VALUE_MAX`）は 76 で、終盤の街の難易度は 76 まで出る（§2.9 の表）。`318_` で上限を上げると 76 を超えた難易度も使われるが、強くなるのは敵だけで、報酬・才能点・品の値段と強さは 76 の値で止まる（VERIFICATION.md §3.112）。そのとき店の品のリクエストは「価値として「83」を指定」のように 76 を超える値をリクエストする
- `settlement_quest_generator`: 「想定段階: ゲーム序盤」は exe の中の決め打ちの文字列で、どの街でも同じ。同じリクエストの「難易度は70/70」「現在の段階: 4/5」と食い違う
- `get_sentence_sought`: 「具体的な休憩内容を含む」は「求刑」の誤字。求刑の数字は型の `sentencing_request` に入る
- 敵を作るリクエスト（random_quest_generator・settlement_quest_generator・colosseum_enemy_generator）: `trait` を「無いこともある」と書くが、型では必須の object
- スキルを作るリクエスト（npc_detail_generater・master_ai_npc_generater・skill_train_manager・skill_learn_manager）: 「usefulness: スキルの総合的な有用性を1～30で評価」と書くが、スキルの型に欄は無い。有用性はゲームが計算する（品のデータに `skill_usefulness: 21.6` の形で出る。exe に `get_item_skill_usefulness`・`new_skill_usefulness` があり、セーブの技は781件中780件が usefulness を持たない）
- `create_skill`: 型は `effects`・`skill_type`・`max_uses`・`usefulness` だけで、リクエストが求める `name`・`element`・`description` は無い（名前・属性・説明はリクエストした文のまま保存される）。効果の枝は instant_damage / instant_heal / text_status で、リクエストが挙げるバフ/デバフは無い（同じ exe の skill_learn_manager の型にはある）
- `epilogue_pre_evaluator`: リクエストは `weight` と書くが、型は `weights`（critical_success / partial_success / partial_failure / failure）。`difficulty` の値（very_easy / easy / normal / hard / very_hard / impossible）を書かない
- `epilogue_generator`: 幸福度の値（fulfilled / content / ordinary / unfulfilled / miserable）を書かない
- `free_facility_generate`: 「item_appearance = one short ENGLISH sentence」と、同じリクエストの最後の「プレイヤーに見える全てのテキスト…は日本語で書くこと」が並び、10-29 の8件では品を渡す4手順の外見がすべて日本語だった。DSL にプレイヤーから品を受け取る手順が無く、買い取りの施設は費用も elapse も無い労働の支払いとして書かれる（1・3・4・5.json）。料金を取った後に返金を書いて検査で戻され、再リクエスト3回とも同じ program を返した回がある
- `item_craft_generator`: リクエストは `'byproduct'` と書くが、型は `byproducts`。型の必須の `performance`（weak / normal / strong）・`description` を説明しない。「現在の場所、…を考慮し」と書くが、場所を渡していない
- `conversation_facilitator_after_retrieval`: 「Trueを指定し、残りの出力は全て無とする」と書くが、`type` は必須の enum。型の `new_offer`（10-14 の更新で加わった）を【出力要素】が書かない
- `guard_npc_generator`: 【出力要素】が型に無い `personality`・`look_description` を求め、型の `race`・`size`（tiny / small / medium / large / huge）を説明しない。`category` を「老若男女」と書くが、型は monster / human_female / human_male
- `life_detail_setter`: 「npcs: …それ以外では空のリストでも構わない」と書くが、型は `npc`（1人・必須）
- `conversation_resolver`: 「「今日の現在ログ」に続きとして書き足す形で」が、見出しまで書き写すとも読める
- `create_settlement_detail`: §2.9 の「街の詳細の生成は、必須の施設がそろったかを確かめない」
- ローカルの経路の前置き「必ず日本語で、以下のjson形式で出力すること」は、英語で書く欄の指定と食い違う。英語の欄 1,695件で日本語は0件

英語のプロンプトにも同じ誤りの多くがある（VERIFICATION.md §3.155）。
手当ては `153_fix_prompt_errors`。

#### 2.12.1 起動引数は設定欄から全部は届かない（実測）

設定画面の「サーバーパラメータ」欄は `config.json` の `ai_setting.server_parameters.<バックエンド名>` に入り、`llama-server` のコマンドラインへ繋がれる。
ただし `--ctx-size` だけが取り除かれる:

```text
欄に書いた値   --n-gpu-layers 999 --parallel 2 --ctx-size 32768 --cache-reuse 256
実際のCLI      ... --ctx-size 16384 ... --n-gpu-layers 999 --parallel 2 --cache-reuse 256
                            ^^^^^ ゲームの値が残る          ^^^^^^^^^^ 他はそのまま渡る
```

書く欄を間違えやすい。
2次元（バックエンド × 種別）で、効くのは1つ:

- 行 = いま選んでいるバックエンド（実機では `llama-cpp-completion-cuda`。
  `self_server` は「任意 OpenAI 互換サーバー」用でローカル実行では読まれない）
- 列 = `server_parameters`（`environment_setting` は環境変数なので引数を書いても渡らない）

ファイルも2つあり、ゲームが読み書きするのは `%LOCALAPPDATA%\Darmabeko\Instantale\config.json`（インストール先のものは初期テンプレート）。

#### 2.12.2 `--parallel` は KV の持ち方を変える（実測）

書かなければ `n_parallel=auto` が選ばれて統合 KV（4スロットが1つのプールを共有）になる。
明示すると統合が外れ、スロットごとに専用のプールを取る（起動ログの `kv_unified` に出る）。

| 起動引数 | `kv_unified` | `n_ctx` | `n_ctx_seq`（1リクエストのコンテキスト長） |
| --- | --- | --- | --- |
| `--ctx-size 16384`（ゲームの既定） | true | 16384 | 16384 |
| `--ctx-size 16384 --parallel 1` | false | 16384 | 16384 |
| `--ctx-size 65536 --parallel 4` | false | 65536 | 16384 |
| `--ctx-size 32768`（`--parallel` なし） | true | 32768 | 32768 |

`--parallel` を書かなければコンテキスト長は縮まない（指定値がスロットごとのコンテキスト長になる）。
明示したときだけ `n_ctx ÷ parallel` に割られる。
統合に戻すにはフラグが1つも無い状態にする必要がある。
確保量への影響は VERIFICATION_LOG.md §2.48。

#### 2.12.3 プロンプトのモジュールは言語ごとに別（実測。2026-12-07、英語表示・Claude）

ゲームは画面の言語ごとに、プロンプトを作る関数と送信関数を別のモジュールに持つ。

| 言語 | パッケージ | 部品 |
| --- | --- | --- |
| 日本語 | `scripts.llm` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` / `llm_manager_free_facility` |
| 英語 | `scripts.llm.english` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` |
| 繁体字 | `scripts.llm.traditional_chinese` | 英語と同じ4つ（exe の定数。`llm_manager` は 81 関数）。リクエストの中身は未測定 |
| ロシア語 | 無い（英語の部品を使う） | 英語と同じ |

- 英語表示では、英語の4つの部品の関数が使われる。
  日本語用の `scripts.llm.llm_manager` などは読み込まれているが、`send_request` / `send_request_with_no_structure` は None のままで使われない
- 英語の送信関数は日本語用と同じ名前・同じ組（`llm_manager`・`llm_manager_battle`・`llm_manager_world_generate` に2つずつ、`llm_manager_character_create` に `send_request` だけ）。
  中身は、プロバイダの `send_request`（測ったのは `scripts.llm.request_llm_inference_claude`）を `__wrapped__` に持つ言語のラッパー（`scripts.llm.output_language.localized_request`）
- 英語のプロンプトは日本語版の訳ではなく、英語で書き直した別の文
- `llm_manager_free_facility` には言語別のモジュールが無い
- 英語の部品は日本語表示でも読み込まれている（2026-12-04 の日本語表示のログで、`create_model` の別名に `scripts.llm.english.*` が並んだ）。
  繁体字のパッケージは、英語表示でも日本語表示でも `sys.modules` に載っていなかった

プロンプトを作る関数の数（`out/recon/targets.txt` の関数。`create_model` などの import を除く）:

| 部品 | 日本語 | 英語 | 英語に無い関数 |
| --- | --- | --- | --- |
| `llm_manager` | 85 | 79 | `beginners_hall_facilitator` / `colosseum_battle_summarizer` / `colosseum_enemy_generator` / `quest_referee` / `quest_referee敵対モデルの出力あり` / `russian_roulette_dealer` |
| `llm_manager_battle` | 9 | 6 | `referee_enemy_new` / `referee_member_new_new` / `referee_player_any_input_new` |
| `llm_manager_world_generate` | 9 | 9 | |
| `llm_manager_character_create` | 5 | 5 | |

同じ名前の関数の引数は、読んだ範囲（`conversation_starter` / `conversation_resolver` / `guard_npc_generator` / `master_ai_item_generate` / `random_quest_generator` / `send_request*`）で日本語用と同じだった。

英語に無い関数のうち、ゲームが英語表示でも呼ぶのは `llm_manager` の3つ（2026-12-08、英語表示で実測）。

| 関数 | 呼ぶ場面 | 英語表示で起きること |
| --- | --- | --- |
| `colosseum_enemy_generator` | 闘技場の「試合に出る」→「申し込む」 | `AttributeError` で止まり、試合が始まらない |
| `colosseum_battle_summarizer` | 闘技場の試合に勝った後の締め | 同じく止まる |
| `russian_roulette_dealer` | ロシアンルーレットの主の台詞 | ゲームで未実装の選択肢なので、呼ばれない（施設の種別 `gambling_hall` の選択肢） |

- 3つとも実機の `scripts.llm.english.llm_manager` に無かった（`hasattr` が偽）。
  繁体字のモジュールは読み込まれておらず測れていない
- 呼ぶ側は画面の言語のモジュールを引いて呼ぶ。
  exe の定数では、関数の名前が呼ぶ側の処理の定数の間に並ぶ（`colosseum_enemy_generator` は闘技場の受付の文の手前、`colosseum_battle_summarizer` は `BattleEndManager.end_phase` の近く）
- `beginners_hall_facilitator` / `quest_referee` と `llm_manager_battle` の3つは、英語表示で呼ばれる場面を見つけていない
- `colosseum_battle_summarizer` は、リクエストを関数の名前ではなく `guard_battle_summarizer` の名前で送る（窓口 `on_request` の `req.manager_name`）。
  プロンプトは日本語の文で、`あなたはダークファンタジーTRPGのゲームマスターである。` で始まる

ゲームの施設の種別と選択肢の表（exe の定数）には、`gambling_hall` の選択肢として `スロット` / `ハイ&ロー` / `ブラックジャック` / `ロシアンルーレット` が並ぶ。
`gambling_hall` の施設は、手元の世界では見ていない。

言語のコードは `scripts.languages.language`（`ja` / `en` / `zh-Hant` / `ru`。§2.29）。
英語表示では `app.language` と世界の `language` も `en` だった。
世界は言語ごとに分かれ、英語表示では英語の世界しか一覧に出ない。
`ru` 表示のゲームは english の部品を読み込んで使い、日本語用の8つの送信関数は None だった（2026-12-09、タイトル画面と世界の一覧の言語の状態）。
english の送信関数は `localized_request` で包まれ、ロシア語の出力の指示（`scripts.llm.output_language.RUSSIAN_OUTPUT_RULE`）を足す。
`zh-Hant` 表示では `scripts.llm.traditional_chinese` と日本語用が読み込まれ、english は読み込まれなかった（同じ日。プロンプトの中身は未測定）。
プロンプトの言語はどこにも値として無く、呼ぶ側のモジュールが import 時に束縛した部品に表れるだけ。
英語表示で `set_ai_models`（§2.12 の送信関数の節）が英語の送信関数を置き直すかの前後の比較も未測定。

日本語用の送信関数（`llm.MANAGER_SEND_TARGETS`）だけをラップしていた版のローダでは、英語表示で窓口 `llm.on_request` にリクエストが1件も届かなかった（`the window was declared on 7 sender(s)` の後に、包み直しの行 `the game rebuilt the senders; wrapped N again` が出ない）。
ローダは言語別の送信関数（`llm.LANGUAGE_SEND_TARGETS`）も同じようにラップする（TECH.md §5.3）。

### 2.13 インベントリのグリッド

所持品・売買画面（twin inventory）は `scripts.hud.new_hud:InventoryGrid`。

```text
InventoryGrid   cols=4  rows=6  len(slots)=24  size=[259, 389]  spacing=[1, 1]
                situation=None（所持品） / 'shop'（売買）
アイテム        width_slots / height_slots / size=[64,64]（1マス）/ [129,129]（2x2）
                current_slots=[17, 21, 18, 22]   ← 占有マスは添字の配列で持つ
```

`grid_x` / `grid_y` / `slot_size` はアイテムの属性としては存在しない（`<missing>`）。
位置は `current_slots` の添字とピクセル座標で持っている。

ゲーム自身が持っている配置の関数:
`is_valid_placement` / `find_placement_position(w, h)` / `place_new_item(item)` / `place_existing_item(item, x, y)`（置けるか確かめずに `occupy_slots` を呼ぶ）/ `occupy_slots`（範囲外で `IndexError`）/ `item.clear_current_slots()`。

復元位置は必ずしも収まらない（画面ごとにグリッドの寸法が違いうる）。
はみ出したら、座標を計算し直さずに `find_placement_position` → `place_new_item` に流すのが安全。
アイテムの絵の地はレア度の色で塗る（`InventoryItem.define_image_color(self, rarity)`）。
詳細の箱の名前の色も同じくレア度で決まる（`ItemDetailBox.define_text_color(self, rarity)`）。
どちらも `self` を使わず、`None` を渡して呼べる（2026-11-23 に世界Fで読んだ。知らないレア度は `KeyError`）。

| レア度 | 絵の地 | 名前の色 |
| --- | --- | --- |
| common | (0.25, 0.25, 0.25) | (1, 1, 1, 1) |
| rare | (0.08, 0.24, 0.08) | (0.2, 0.6, 0.2, 1) |
| magical | (0.08, 0.16, 0.32) | (0.3, 0.4, 1, 1) |
| epic | (0.2, 0.08, 0.28) | (0.6, 0.3, 0.9, 1) |
| legendary | (0.32, 0.2, 0.08) | (0.8, 0.5, 0.2, 1) |
| mythic | (0.24, 0.04, 0.04) | (0.6, 0.1, 0.1, 1) |

ローダの `ui.rarity_fill(rarity)` / `ui.rarity_text_color(rarity)` がこの2つを呼ぶ（呼べないときだけ上の値）。

アイテム欄の品は地を塗らず、絵の地の色で下端から帯を6本積んでにじませる（1マス 64px に帯 10px、濃さは下から 0.9・0.72・0.54・0.36・0.18・0）。
その上に同じ色（濃さ 0.9）で 2px の枠を4辺に引く。
装備中の品は、さらに金（0.7, 0.5, 0, 濃さ 0.6）の 2px の枠を `canvas.after` に重ねる（装備していない品は同じ位置に透明の枠）。
2x2 の品も帯は 10px のまま（にじみは下から 60px）。
ローダの `ui.paint_rarity(ウィジェット, rarity, mark=色)` が同じ形を描く（帯の高さだけはウィジェットの幅に合わせて縮める）。

`toggle_twin_inventory_visibility` は Kivy の property dispatch → Clock コールバックの中で走るので、ここで例外が出るとアプリのループまで抜けてゲームごと落ちる。

#### 2.13.1 店の品揃え（`ShoppingStartManagerRemake`）

店に並ぶのはその施設の主の持ち物そのもの。
売買画面は主とプレイヤーの2つの持ち物を左右に並べているだけで、店専用の在庫は無い。

```text
ShoppingStartManagerRemake.execute / .shopping_start_method_1
                          .set_item_from_world_data(shop_owner_instance, next_tier)
                          .generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier)
InstantaleApp.toggle_twin_inventory_window(left, right, left_label_text, situation, *args)
InstantaleApp.buy_item / sell_item / set_shop_price_for_owner / set_shop_price_for_player
InstantaleApp.normalize_shop_inventory_prices(shop_obtainer, player_obtainer)
```

- `execute` はワーカースレッドで走り、売買画面を開く `toggle_twin_inventory_window` は Clock でメインスレッドへ回す（`instantale.py:3208` の lambda）。
  メインスレッドは `execute` が戻る前にこれを走らせうる。
  `execute` の戻り際に主の持ち物の辞書へ触ると、`normalize_shop_inventory_prices`（`instantale.py:2660`。辞書を直に回す）と競合して `RuntimeError: dictionary changed size during iteration` でゲームごと落ちる（実機。VERIFICATION.md §3.52）。
  持ち物を触るなら `toggle_twin_inventory_window` の手前（同じスレッド、辞書を回す前）で
- 「売買する」を押してから売買のウィンドウが開くまでに、店主の台詞の生成（LLM）を待つことがある。
  その間の選択肢は `.` が4つ並ぶ待機表示で、ウィンドウが開いてから選択肢が戻る（2026-10-06 に1回。数秒〜十数秒）。
  スクリプトでウィンドウを操作するときは、時間で待たずにウィンドウが開いたこと（`toggle_twin_inventory_window` の後の状態）を見てから触る
- 主の持ち物はセーブの `npcs[<id>].inventory`。
  実セーブでは51人中8人だけが中身を持っていた（中身を持っているのは店として開いた施設の主だけ）
- 品揃えは初めて開いたときに作られて、そのまま残る。
  入れ替える仕組みは見当たらない。
  プレイヤーが売った品も `sell_item` で主の持ち物に積まれるので、24マスが埋まると売却ができなくなる
- `next_tier` / `item_stock_tier` は品物の段階。
  整数で、`get_area_quest_difficulty_for_tier(area, world, tier)` に渡ってその土地の依頼の難易度に変わる（§2.13.1.2）。
  どう決まるかはまだ出ていない（実測1点）ので、`312_` はゲームが渡す値を解釈せずに使い回す
- 主の持ち物を空にしてから売買を始めると、ゲームが初回と同じ経路で品揃えを作り直す（実機で成立。`cleared` → `restocked` が4店舗6回、`WARN not refilled` は0件）

##### 2.13.1.1 品揃えの段階はその土地の依頼の難易度（実セーブ3世界・店23軒）

店に並ぶ品の `value` は、その土地の依頼の難易度以外の数を取らない。
`world_data.json` を直に読んで、持ち物を持っている主の居る施設を全部突き合わせた結果:

| 世界 / 土地 | その土地の依頼の難易度 | 施設（tier） | 在庫の `value` |
| --- | --- | --- | --- |
| 世界A・土地2 | 27 / 30 / 31（3件とも完了済み） | general_store（standard） | 5,5,27,27,30,30,31,31,31 |
| 〃 | 〃 | medical_facility（basic） | 27,27,27,27,27,30,30,31 |
| 〃 | 〃 | specialty_shop（basic） | 27,27,27,27,30,30,30,30,31 |
| 世界A・土地3 | 48 / 54 / 55（3件とも完了済み） | specialty_shop（advanced） | 48,48,48,54,54,54,54,54,55,55 |
| 世界B・土地1 | 5 / 10 / 12（10 だけ完了済み） | general_store（basic） | 5,5,5,10,10,10,10,12 |
| 世界B・土地4 | 17 / 18 / 21 | medical_facility（advanced） | 17,17,17,17,18,18,21 |
| 世界C・土地7 | 42 / 44 / 45 | general_store（advanced） | 42,44,44,44,44,44,45,45 |

- 品物 190個のうち 186個が、その土地の3つの難易度のいずれかと同じ値。
  外れた4個は2軒に集まっていて（上表の 5,5 を含む）、どれもその土地には無い難易度。
  プレイヤーが売った品が主の持ち物へ積まれる経路（上の売買の項）で入ったものと読める
- 完了済みの依頼も母数に入る。
  世界A のエリア 2 / 3 / 8 は3件とも `config['status'] == 'completed'` だが、在庫はその難易度で並んでいる（`get_quest_difficulties` の `include_completed=True` が既定）
- 施設の `tier` は在庫の段階を1つに絞らない。
  `basic` の店にもその土地の最高難度の品が並ぶ。
  値は `basic`（140）/ `standard`（138）/ `advanced`（36）の3語だけで、6世界の施設 1,244件を数えて他は出ていない（`entrance` / `ward` / `dungeon_location` など主の居ない施設は `None`）
- ゲーム側の入口は `get_area_quest_difficulty_for_tier(area, world, tier)` と `get_quest_difficulties(area, world, include_completed=True)`

##### 2.13.1.2 品揃えを作る経路（実測。VERIFICATION_LOG.md §2.67）

主の持ち物が空の店を開いたときに走る:

```text
generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier=2)
  get_area_quest_difficulty_for_tier(area, world, 2) -> 33
  get_weapon_spec(33) -> 145
  get_equipment_price(33) -> 1021
  get_item_skill_usefulness(33, 'common') -> 10
```

- `tier` は整数（実測 2）。
  施設の `basic` / `standard` / `advanced` ではない。
  返った 33 は `get_quest_difficulties` の並び `[35,34,33,…]` の3番目と一致するが、実測1点なので式は確定していない
- 品揃えを作る経路は2つある。
  雛形（品揃えの表）を持つ店では `set_item_from_world_data` が段を受けて作り、`generate_item_in_shopping` も `generate_item_from_dict` も通らない（VERIFICATION.md §3.114）。
  それ以外の店では `generate_item_in_shopping` が作る。
  `312_` の `tier:` の記録は前の経路でだけ出る（段は 1 と 2 が出ている）
- `generate_item_in_shopping` は `None` を返す。
  作った品は戻り値ではなく主の持ち物へ入る（`generate_enemy_instance_from_quest_dict` と同じ形。§2.20）
- ここへ渡る難易度は `get_quest_difficulties` の戻り値なので、実行時の一覧（`app.world.quests`）を書き換えれば品揃えの段階が動く（§2.9.1）

> その土地の物価と品揃えを動かす手段は、依頼の難易度1つ。
> `318_area_difficulty_growth` はこれを使って、在庫にもクラフトにも触らずに街を育てる。
> 効き始めるのは品揃えが入れ替わってからなので、`312_shop_restock` と組で意味を持つ。

##### 2.13.1.3 店を開くたびに、売れた品が作り直される（実測。VERIFICATION.md §3.52）

施設は品揃えのテンプレートを `Facility.config['goods']` に持つ（`stock_tier` と `stock_update_date` も同じ `config`。セーブ側にしか無い項目がある）。
店を開くと、テンプレートにあって主が持っていない品が1つ作り直されて棚へ入る:

```text
品の誕生: id=<n> '<店主名>の予備のランプ' 主=<店主名>(<id>) {'item_detail': 'tool', '買価': <n>}
  呼び出し元: ShoppingStartManagerRemake.shopping_start_method_1 (instantale.py:3159)
           <- ShoppingStartManagerRemake.execute (instantale.py:3281)
```

- 作るのも採番もゲーム自身（`index['item']` が進む）。
  キーは `item_` の付かない数字だけ
- 走るのは開いたとき。
  買う操作は `InventoryItem.change_inventory` が売り手から買い手へ移すだけで、品は生まれない。
  お金が動くのは品をドロップした瞬間ではなく、出てくる承認のボタンを押したとき（`227_` 版4。2026-10-04 に買い1回・売り1回）:
  `buy_item`（`new_hud.py:1017`。`InstantaleApp.buy_item` ではない）→ `Item.buy`（所持金が減る）→ `change_inventory`。
  売りは `sell_item`（`new_hud.py:1055`）→ `Item.sell` → `change_inventory`。
  どちらもボタンの `on_touch_down` から呼ばれる。
  `Item.sell` は所持金だけを動かし、品の `obtainer` は続く `change_inventory` で替わる（`Item.buy` は中で `obtainer` も替える）。
  店の品を右クリックしても本体は `ItemPopupMenu`（ボタンは「捨てる」だけ）を作るが親を付けず、画面には出ない（§2.13.3）
- テンプレートは買っても減らず、`stock_update_date` も動かない
- 確認のウィンドウは品をドロップした瞬間（`InventoryItem.on_touch_up`）に、品と同じ親（ウィンドウの `FloatLayout`）へ出る。
  中身は `Label`「品名:額G」と `Button`「売る」（買うときは買う側の文言）・「キャンセル」（2回目の実機。売り1回）。
  売買まわりの名前（`227_` 版4 の一覧。中身は読めない）:

  ```text
  InventoryItem(Button): buy_item(self, instance) / sell_item(self, instance) / cancel_buy_item(self, instance)
                         _has_pending_trade() / _remove_trade_window() / _clear_trade_state()
                         cancel_trade_confirmation() / cancel_active_trade_confirmation()（引数なし）
  ConfirmationWindow(FloatLayout)(title_text, button_1_text, button_2_text)
  ConfirmationModalView(ModalView)(title_text, button_1_text, button_2_text)
  InstanTaleHUD: popup_confirmation_modalview(*args) / toggle_confirm_window_visibility(instance, value, target_window)
  Item: buy(self) / sell(self)
  ```

  売買の確認のウィンドウは、品をドロップした後のフレームでゲームが作る `ConfirmationWindow`（直下に `FloatLayout` と `Label`「品名:額G」、`FloatLayout` の下に `Button`「買う」「キャンセル」。ボタンは `on_press` で動く）。
  ドロップした呼び出しの中ではまだ出ていない。
  同じクラスを MOD が自分で作って品と同じ親へ足しても、中のボタンが 40×24 のまま並ばず画面に出ない（`336_` の実機。ゲームはこのウィンドウを別の手順で出していると見られるが測っていない）。
  `ConfirmationModalView` は開けるが、ボタンが売買の確認より大きく、ModalView のオーバーレイで後ろが暗くなる。
  ゲームが出したウィンドウの文言を差し替えて流用することはできる（`336_` の盗む確認）
- ウィンドウの外側を押したときの閉じ方（2026-10-04 に実機で引数を記録した）: `InstanTaleHUD._on_backdrop_touch(instance, touch)` が `turnoff_window_visibility(instance, ウィンドウの表示の辞書)`（売買のウィンドウは `hud.visible_twin_inventory_data` そのもの。`{'TorF': True, 'situation': 'shop', …}`）を呼び、続けて `hud.on_backdrop_callback()`（= `app.on_close_window`）で後始末する。
  後始末を呼ばないとウィンドウは消えるが `is_popup_window_opened` が残る。
  後始末は `app.buttons_backup_for_shopping`（ウィンドウを開いたときの選択肢）を戻すので、ウィンドウを開いたまま戦闘を始めて後から閉じると、戦闘のボタンが店の選択肢に置き換わる。
  `on_backdrop_callback` は、HUD が作られたときの `app.on_close_window`（バインド済みのメソッド）。
  注入より前に作られた HUD では、`InstantaleApp.on_close_window` のラッパーを通らない。
  2026-11-03 の実機（`relaunch.sh` の起動）では、ラッパーはクラスに掛かっていたが、HUD が呼ぶ先は元の関数のままだった。
  閉じたことを拾うなら、HUD がその場で引く `InstanTaleHUD.turnoff_window_visibility` をラップする
- 店でない施設でも、`toggle_twin_inventory_window(相手, 主人公, 見出し, 'shop')` で売買のウィンドウが開く（2026-10-05、`336_` の盗品買取商。相手は裏の事務所の主で、持ち物は空）。
  ドラッグ・確認のウィンドウ・`Item.sell` の支払い・「〈品〉を売却した。」はゲームのまま動き、売った品は相手の持ち物へ積まれる。
  値段は開く前に `normalize_shop_inventory_prices(相手, 主人公)` で付ける。
  見出しは短い語しか出ない（主の名前を渡すと末尾の2字だけが出た）。
  この開き方では、閉じたときの後始末が選択肢を戻さなかった（`buttons_backup_for_shopping` に事務所の6つを置き、選択肢を2つに絞って開いた回、閉じた後も2つのまま）。
  戻すにはゲームの `set_buttons_to_normal` が効いた（居る施設の選択肢を組み直し、MOD の選択肢を組み直す通知も通る）。
  ウィンドウを開いている間でも、売るとゲームは選択肢を描き直す。
  開く前に右の欄（§2.2）が開いていると、描き直しで右の欄だけがウィンドウの上に戻る（左の欄は隠れたまま）。
  画面へ描く一覧（`to_display_buttons`）は `refresh_choice_buttons` を通すまで組み直されず、`app.buttons` だけを減らすと、描き直しは前の一覧の位置のまま描いた
- 戦闘のボタンの形: `攻撃` = `PhaseSpec('BattlePhaseManager', ('攻撃',))`、`スキル・防御` = `SkillChoicePhaseManager()`、`発言する` = `UtteranceChoiceInBattleManager()`、`逃げる` = `BattlePhaseManager('逃げる')`（`206_` の記録と、上の取り違えから戻したときの実機）
- 装備は作り直されない。
  実測7品:

| `item_type` / `item_detail` | 作り直し |
| --- | --- |
| `weapon` / `small_weapon` | されない |
| `wearable` / `body_armor` | されない |
| `wearable` / `accessory` | されない（4回の来店を跨いで欠けたまま） |
| `healing_item` / `food`・`drink`・`potion`・`medicine` | される |
| `utility` / `tool` | される |

  `material` と `utility` / `document` は未測定。
- 作り直された品は MOD なしの値のまま並ぶ。
  `129_` / `134_` / `405_` は生成の入口の戻り値しか見ていないので、持ち物へ直に入れるこの経路の品には効かない（次に開いたときの on-sight で付け直される）

> 回復アイテムだけは同じ品を何度でも買えて、在庫が尽きない。
> `312_shop_restock` の「買った品を作り直させない」（既定 ON）が、その来店で増えたぶんをウィンドウが組み上がる前に外す。

##### 2.13.1.4 値切りは品の額を直に書き換える（実測。VERIFICATION.md §3.121）

売買のウィンドウを開いている間の入力欄は値切りになる（`ShoppingNegotiateManager.execute(choice_text)` → `shopping_negotiate_method` → LLM の `shopping_negotiator`）。
値切りになるのは、入力欄の行き先 `app.function_correspond_to_input`（`PhaseSpec`）が `ShoppingNegotiateManager` のとき（2026-11-03 の実機）。
ゲームの店の「売買する」は、ウィンドウを開くときにこれを差し替える（元の行き先は `app.input_backup_for_shopping` に保存する）。
ウィンドウを閉じても戻さず、次の場面（「出る」など）で `FreeInputStart` に戻る。
`toggle_twin_inventory_window` を直に呼んで開いたウィンドウでは差し替わらず、入力は自由行動へ流れる（`336_` の盗品買取商は版5から自分で差し替え、閉じたら戻す）。
同じ「売買する」で `in_shopping` も立つが、ゲームは読まない（§2.6）。
`ShoppingNegotiateManager` は相手を今いる施設の主（`Facility.owner`。文字列の id）で引く。
数の id を入れた施設では `KeyError` でスレッドが落ちた（試しで施設を書き換えたときの誤り）。
LLM へ渡る品の額は、そのときの `attributes` の額（店の品は「価格」、手持ちの品は「参考買取価格」）。
値段の MOD が書いた額がそのまま渡る。
`player_attempt` は `bargaining` / `inspect_item` / `availability_inquiry` / null のどれかで、値切りなら `trade_direction`（`player_buys` / `player_sells`）・`target_item`・`decision`・`new_offer` が返る。

- ゲームは `new_offer` を品の `attributes` へ直に書く。
  買う側は店の品の `買価`、売る側は手持ちの品の `売価`。
  `decision` が `counter`（店主の逆提示）でも書く
- 書くのは `execute` の中で、値段の地点（`set_shop_price_for_*` / `normalize_shop_inventory_prices`）は通らない。
  同じ処理の中で保存も走る
- 未検品の品を売ろうとすると、先に `inspect_item` で検品し、`app.inspected_item_ids` に足す。
  値段は検品の後のリクエストで返る
- 店の品の `買価` に書いた額は、ウィンドウを閉じても・店を出ても・読み直してもセーブに残る。
  店のウィンドウを開き直しても付け直されない
- 手持ちの品の `売価` に書いた額は、次に売買のウィンドウを開いたときにゲームが付け直す（`set_shop_price_for_player`）。
  売る側の値切りは、そのウィンドウを閉じるまで
- 売買の確認の表示と動く額はその額どおり。
  持ち主が変わると、ゲームが新しい持ち主のキーで額を付け直す（`buy_item` / `sell_item` の中。値段の地点は通らない）

##### 2.13.1.5 品を作る入口の戻りは品ではない（実測。VERIFICATION.md §3.121）

2026-11-03 に世界Fで入口を直に呼んで測った（作った品は抜いて戻した）:

| 入口 | 戻り値 | 品の行き先 |
| --- | --- | --- |
| `generate_item_from_item_data(item_name, description, item_type, item_sub_type, value, item_appearance, rarity, obtainer)` | `(Item, 鍵)`（例 `(<Item>, 'item_91307')`）。`410_` の記録でも422回すべて tuple | `obtainer` の持ち物（同じキー） |
| `generate_item_from_dict(item_dict, item_id, obtainer)` | None | `obtainer` の持ち物（渡した `item_id`） |
| `generate_item_from_ready_made_data(obtainer, item_data, *args)` | 測っていない | |

- `generate_item_from_item_data` で作った品は、主人公へ作っても店の主へ作っても `買価` / `売価` を持たない。
  額はゲームが値段の地点（`set_shop_price_for_*` / `normalize_shop_inventory_prices`）で付ける
- `generate_item_from_dict` で作った品は、渡した辞書の額をそのまま持つ（読み込みで組み直す品はセーブの額）
- 戻り値をそのまま品として読むと、何もしないで抜ける。
  取り出し方は TECH.md §5.7 の `items.made_item`

##### 店の主は `job` が施設の種類と一致している

実セーブで、主の居る施設67件を全部突き合わせた結果:

| | |
| --- | --- |
| `job` が `facility_type` と一致 | 66件 |
| 食い違い | 1件だけ（`general_store` の主が `job='other'`） |

食い違っていた1件はセーブエディタで足した店だった。
ただし売買が開けなかった原因ではない。
`general_store` へ直しただけでは症状が変わらず、開いたのは生データを揃えてからだった（§2.28）。
`job` を `other` に戻したまま生データだけ揃える形は試していないので、「無関係」とまでは言えない。
`job` の値は `facility_type` と同じ語を使う（`inn` / `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` / `administrative_office` / `underworld_office` / `guild`）。

> NPC を店の主にする MOD は `job` を施設の種類に合わせておくこと。
> 揃えない理由が無く、ゲームが作る形が66件そう揃っている。
> 品揃えを持っていた13人（＝店として開いたことがある NPC）も全員 `job` が店系だった。

##### 2.13.1.6 品を作るとき、棚のマスの空きを見ない（実セーブ6世界）

2026-12-12 に、店主の持ち物の品の 幅×高さ を合計して数えた:

- 品は作られたときには位置（`grid_pos`）を持たず、売買の画面を開いたときに棚（4×6）の空きへ置かれる
- 品を作る処理（`generate_item_in_shopping`）は棚の空きを見ないので、合計が24マスを超えた店が7軒あった（最大33マス）。
  初めての品揃えで超えたのは3軒で、どれも `340_` の鍛冶屋（2×2 の防具、1×3・1×4 の武器が多い）。
  残りの4軒は売買のたびに足す品で増えた（8〜9品から26〜33品になった店がある）
- 主人公が売った品も棚に積まれるが、満杯ならゲームが売却を止めるので、24マスで止まっていた
- 入らない品は位置の無いまま持ち物に残る。
  ゲームは売買の画面にその品の部品を作らない（2026-12-12 の実機。位置の無い品を2つ足して開いた）ので、画面に出ず、売り買いもできない
- 増え方の1つは売れた品の作り直し（§2.13.1.3）。
  この経路は生成の入口（`generate_item_in_shopping` / `generate_item_from_*`）も `set_item_from_world_data` も通らず、`shopping_start_method_1` の中で品を直に組む（鍵は数字だけ）。
  売買のたびに増えた4軒のうち2軒には、鍵が数字だけの品があった（残りの2軒の増えた品の鍵は `item_` 付きで、生成の入口を通っている）
- 位置の無い品を置く順は、位置のある品を先に置き、残りを持ち物の順に、上の段から・段の中は左から見て、品の上の端が入る最初のマスへ。
  売り買いの跡が無く全部の品が位置を持つ店59軒のうち58軒で、この順の位置と全部合った（合わない1軒は位置がばらばらで、手で作った店と読める）

> 手当ては `152_fix_small_bugs` で、売買の処理の中で組まれた品と生成の入口の品に印を付け、売買の画面を開く手前に棚に置いてみる。
> 入らない品があれば全部が入る並べ方を探して位置を書き、それでも入らなければ印の付いた品をできるだけ少なく持ち物から外す（VERIFICATION.md §3.158）。
> `930_trade_overhaul` は、手当ての前にあふれた棚の品を、グリッドの右に足した列に出す。

#### 2.13.2 アイテムの値付け

分類は2段階。
粗いほうが `item_type`、細かいほうが `attributes` の中の `item_detail`。

```text
scripts.items:Item.__init__(self, name, item_type, attributes, description,
                            value, size, image_src, rarity, skill, obtainer,
                            id, grid_pos=None, upgrade_level=0)
```

| 項目 | 値 | どこから分かるか |
| --- | --- | --- |
| `item_type` | `weapon` / `wearable` / `healing_item` / `consumable` / `utility` / `material` の6種 | 店の品揃え生成の構造化出力スキーマ |
| `attributes["item_detail"]` | `small_weapon` `body_armor` `magical_material` … 32種 | 同スキーマの `sub_type` と `Assets\images\item_candidates_dark\` のフォルダ名 |
| `rarity` | `common` / `rare` / `magical` / `epic` / `legendary` / `mythic` の6段階 | 同スキーマ |
| `value` | 1〜70 の価値段階 | 同スキーマ（「最低が1で最高が70」と書かれている） |

> `sub_type` と `item_detail` は綴りが揃っていない（`weapon/small` は `small_weapon`、
> `herb` は `plant`）。表のキーにするなら `item_detail` のほうを取る（アイテムに書かれているのはこちら）。

品の画像は `get_similar_embedding_id(外見文, item_sub_type)` が返すキーから
`Assets/images/item_candidates_dark/` ＋ 品種 ＋ `/` ＋ キー ＋ `.png` と組まれ（exe の定数の並び）、`image_src` にこの相対パスのまま入る。
画像の寸法は品のマス数に合わせてあり、武器は小型 32x32・中型 32x64・大型 32x96・長物 32x128（縦向き）、`body_armor` と `shield` は 64x64、ほかの大半は 32x32。
`item_candidates` は `_dark` と同じ番号・同じ枚数の明るい版で、exe の定数に出てくるのは `_dark` のほうだけ。
素材はほぼ全部が中世ファンタジーの画像で、銃・和風・現代と SF の品は無い（`128_` が足す。VERIFICATION.md §3.26）。

外見文（`item_appearance`）は、LLM が品名・説明と一緒に書く英語の一文で、画像を選ぶのに使われるのはこれだけ（説明文は使わない）。
埋め込みのモデルは英語用なので、日本語の外見文はどれも同じベクトルになり、品と関係ない画像が付く。
店の品揃え・依頼・作成のプロンプトは「英語で短い一文、画像生成プロンプトとして」と指示していて、記録の外見文 1,500 件余りに日本語は無かった。
イベントの判定（`field_event_evaluator` / `quest_referee_event_resolve`）は効果 `get_item` で品を渡すが、外見文の書き方を指示しておらず、本文と同じ日本語で返る（記録 12件中12。2026-10-17）。

食べ物は、`consumable` ではなく大半が `healing_item` に入っている。
2026-10-10 に世界Fの全員の持ち物（98品）を数えた:

| `item_type` | 品数 | `item_detail` |
| --- | --- | --- |
| `healing_item` | 32 | food 8 / potion 8 / plant 7 / drink 5 / medicine 4 |
| `wearable` | 26 | body_armor 18 / clothing 6 / accessory 2 |
| `weapon` | 25 | small_weapon 11 / medium_weapon 10 / long_weapon 2 / large_weapon 2 |
| `material` | 7 | metal・treasure・creature_part・liquid_material・scrap・relic が1つずつ |
| `utility` | 6 | tool 4 / document 2 |
| `consumable` | 2 | food 2 |

「食べ物」と「薬」を分けたいときは `item_detail`（food / drink）まで見る（`338_` の値段の区分）。

`consumable` の飲食物・薬は、店の品揃え・人物の持ち物・クラフトのどれからも出る（2026-10-19 に全セーブ7つを数えた。大半は店の品揃え）。
クラフトの型（`item_craft_generator`）にも `HealingItem` と `Consumable` の両方があり、どちらにするかは LLM が選ぶ。
`consumable` の品には `回復` と `疲労負荷` が書かれない（`134_` が作り直した品だけが持つ）。
右クリックの「消費」が出るのは `healing_item` だけで（`new_hud` の定数に `consumable` が無い。実機でも `healing_item` に直した品にだけ出た）、`consumable` の品は使う手段が無い。
`409_` が `healing_item` に直す（VERIFICATION.md §3.104）。

`value` はその品が出たクエストの難易度と一致する（実セーブの21種類すべてがその世界の `quests[*].difficulty` かより深い土地の難度に対応）。
この段階を返すのは `get_equipment_price(quest_difficulty)` / `get_heal_item_price` / `get_other_item_price` の3つで、gold ではない。
gold に直すのは `get_item_base_price` と `get_randomized_item_price`。

##### 武器の攻撃力は難易度から（`get_weapon_spec`）

武器の `攻撃力` は `get_weapon_spec(難易度)` が作る（§2.13.1.2 の品揃えの経路）。
`221_` / `225_` のログに残った呼び出し 108 件の、難易度の帯ごとの中央値:

| 難易度 | 4 | 7.5 | 16.5 | 27.5 | 34 | 45 | 55 | 63 | 76 | 81.5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `攻撃力` | 26 | 38.5 | 76.5 | 117 | 151 | 203 | 237 | 271 | 327.5 | 314.5 |

- 同じ難易度でも1割ほど散る（難易度 76 の9件で 292〜353）
- 76 まではほぼまっすぐ伸びる（1 あたり 4.3 前後）。
  77〜85 の4件は 300〜336 で、76 より強くならない
- 渡る難易度は 70 を越える（85 まで観測）。
  スキーマの「1〜70」は LLM に見せる目盛りの説明で、ゲームの関数が切る値ではない。
  値段の関数の定義域は 0..76（§3 の `get_npc_employ_price` の走査）で、`318_` の難易度の上限の既定もこれに合わせてある。
  `get_weapon_spec` は 85 でも値を返した
- 防具の `防御力` も同じ関数から作られる。
  11-03 の鍛冶屋の品揃えで、`243_` 版3の `link` に `body_armor value=86 防御力 359 ← get_weapon_spec(86)=359`、`headgear value=83 防御力 341 ← get_weapon_spec(83)=341` と出た（武器も同じ時に `long_weapon value=85 攻撃力 363 ← get_weapon_spec(85)=363`。`923_beyond_76` を入れた状態なので 76 を超えた分は 923 が延ばした値）
- 品を作る入口 `generate_item_from_item_data` の戻り値は `(Item, str)` の tuple、`generate_item_from_dict` は None（`243_` の `link_result`）。
  入口の戻り値を品として読むラッパーは何も拾えない。
  品は入口の間の `Item.__init__` で拾う（`410_` / `243_` 版3）

##### 値段は `attributes` に書かれている

`買価` と `売価` は排他で、どちらか一方しか書かれない（実セーブ151個で例外なし）。
店の持ち物には `買価`、売買画面に出したプレイヤーの持ち物には `売価`。
説明欄（§2.14）もここを読んで描く。

`attributes` の並びは `item_detail` → 能力値 → 値段。
能力値は種別ごとに違う（`weapon`＝`攻撃力` / `wearable`＝`防御力` / `healing_item`＝`回復` と `疲労負荷` / それ以外は無し）。

##### 回復アイテムの数値は `value` だけで決まる

`回復` は `get_heal_spec(value)`（`221_` の対応表）:

| `value` | 3 | 6 | 18 | 26 | 48 | 49 | 50 | 52 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `回復` | 9 | 13 | 59 | 115 | 204 | 211 | 237 | 237 |

`疲労負荷` は `get_heal_physical_integrity_barden(value)` と読めるが未計測。
実物では `value` 3〜52 の全域で 9〜11 しか観測していない（`208_` のログ 20 件）。
スタミナの上限はレベル1で 10（§2.19）なので、序盤は回復アイテム1つでスタミナが尽きる（回復 9 のために 11 を払う）。
`healing_item` の細分は `food` / `drink` / `herb` / `medicine` / `potion` の5つ（店の品揃え生成のスキーマ。`consumable` はこれに `scroll` が足される。品の `item_detail` では `herb` が `plant`）。

##### 使うと何が起きるか（ `226_` で実測。使用5回）

```text
ItemPopupMenu.on_consume_item          右クリックの「消費」
  Item.consume                         品の側の入口
    (本体が usable を決める)            physical_integrity >= 疲労負荷
    ItemConsumeManager.consume_item(item_instance, usable)   別スレッドで走る
```

- `usable` が真: `physical_integrity` が `疲労負荷` ぶん減る → HP に `回復` を足す → 持ち物から1つ減る → `add_text("…を消費した。HPを N だけ回復した。")`。
  N は使う時に `attributes["回復"]` を読んだ値（生成時に固めていない）
- `usable` が偽: `add_text("駄目だ...体がもたない。")` だけ。
  品は減らない
- 品を外した後、`consume_item` から戻る前に `save_game` が走る。
  戻ってから人物の値を書き換えると、品だけ減ったセーブが残る（`134_`）
- 文は `consume_item` のワーカースレッドの先頭で出て、1 秒ほど後に品を外す。
  メインスレッドの `ItemConsumeManager.execute` はその間まだ戻っていない（スレッドを分けずに数えると `execute` の側の文に見える）
- `max_hp` / `update_max_hp` / `update_max_physical_integrity` はこの間に走らない（最大 HP が動くのは別の地点）
- `on_use_item` / `ItemUseManager` は回復アイテムでは通らない（別の種別の入口）
- `usable` は popup の項目には無い（`ItemPopupMenu` が持つのは `item` とボタン2つと `canvas`）

##### レア度が値段に効いていない

実セーブから拾った実額:

| 品 | `value` | 能力値 | 買価 | 売価 |
| --- | --- | --- | --- | --- |
| 短剣 common | 3 | 攻撃力 23 | 72 | - |
| 短剣 common | 20 | 攻撃力 96 | 463 | - |
| 短剣 magical | 48 | 攻撃力 245 | 1,831 | - |
| 魔法素材 magical | 24 | - | 128 | - |
| 魔法素材 mythic | 24 | - | - | 19 |
| 財宝 mythic | 66 | - | - | 102 |

- 買価はレア度でほとんど動かない（同じ `value` 24 の魔法素材が magical で128、mythic で19）
- 売価は `value` とほぼ同じ数字（能力値を持たない品では `売価 ≒ value × 0.8〜1.0`）。
  買価の6分の1ほど
- 買価は能力値に対して上に反る（攻撃力 23 → 72 で 3.1倍、245 → 1,831 で 7.5倍）

##### 物価の目安

宿の主の台詞（実プレイのログ）がこの世界の物価を言っている:
`簡易寝台なら10G、個室なら100G、…高級個室も1000G`（3ヵ月単位の長期滞在、前払い）。
比較用に、NPC の雇用は難易度76 で 5,045G。
アイテムの買価の上端（2,000G 台）より、宿の高級個室2部屋ぶんのほうが近いという開きがある。

#### 2.13.3 装備と装備欄

`333_equipment_slots` を組むときに確かめたこと（VERIFICATION.md §3.70）。

- 本体が読む装備は `equipments` の `weapon` と `wearable` の2つだけ。
  セーブの形は `{"wearable": "item_2", "weapon": "item_0"}`（id の文字列）で、実行時は `Item` オブジェクト。
  書いているのは `ItemPopupMenu` 側で、`Item.equip()` は書かない
- 仲間の `equipments` は、何を入れてもセーブでは `{}` になる。
  id の文字列でも実体（`Item`）でも同じで、持ち物（`inventory`）の品はセーブに残る（`407_` の実機で両方を測った。保存の後も実行時の `equipments` は残っていて、`408_` が読めていた）。
  `333_` が文字列で書く仲間も、セーブは `{}` だった。
  ロードをまたいで仲間の装備が残るのは、`333_` が自分の保存データ（`state\equipment_slots\`）から組み直すときだけ
- 装備の種類は `attributes['item_detail']`（`weapon`: `small_weapon` / `medium_weapon` / `long_weapon` / `large_weapon` / `throwable`、`wearable`: `shield` / `clothing` / `body_armor` / `accessory` / `legwear` / `leg_armor` / `gauntlets` / `headgear`）。
  `Item` に `sub_type` の属性は無く、`ITEM_TYPE_SUBTYPES` の値がここに入っている（`leg_armor` と `legwear` は両方 `Data\item_embeddings\` に在る）
- `ItemEquipManager` / `ItemUnequipManager` はロード時に1度だけ作られ（`223_` の記録: `__init__` がロード直後）、`execute` はそのとき束縛した参照で呼ばれる。
  だから `execute` をクラス属性でラップしても
  popup からの呼び出しには届かない。
  `execute` はワーカースレッドで走り、所持品のウィンドウを閉じる。
  `equip_item` / `unequip_item` が HUD の Atk/Def を更新する
- 本体の unequip は渡された品の種類の枠（`equipments[item_type]`）を無条件に削除する。
  装備している品と別の品を外しても、その種類の枠ごと消える
- 本体は仲間側（店の品も同じ）の品に popup を出さない。
  `ItemPopupMenu` を作るだけで親を付けない
- `InventoryGrid(cols, rows, item_dict, obtainer, ...)` はマス（`InventorySlot`）だけを子に持つ
  `GridLayout`。
  品（`InventoryItem`）はグリッドの親（ウィンドウの `FloatLayout`）に置かれ、`item_dict` からは並べない（並べるのは HUD の toggle）。
  品を子にすると `GridLayoutException`
- `InventoryGrid.place_existing_item(widget)` は `widget.item_instance.grid_pos = [x, 下から y]` の位置に置く（ウィジェットの座標は見ない。同じフレームで置くとマスの位置がまだ無い）。
  `is_valid_placement(grid_x, grid_y, w, h)` の `grid_y` も下から。
  `current_slots` の添字は `grid_y * cols + grid_x`。
  マス 64px + 隙間 1px で、品の位置は grid.x ＋ 列 × 65 の固定の単位（`InventorySlot` の大きさやグリッドの `size` を変えても追随しない）
- `InventoryItem.on_touch_up`: まずドロップ先のグリッドで `is_valid_placement` の事前確認（new_hud.py:924）。
  通らなければ `try_place_item` を呼ばず、品を元の位置へ戻す。
  通れば `target.try_place_item(self, pos)`（:961）→可否に関わらず `self.change_inventory(target)`（:962）。
  途中で `ItemUnequipManager.unequip_item` と `ItemEquipManager.equip_item` を通す。
  `change_inventory` は移動元の `item_dict` からキーを消し、移動先へ入れる（元に無ければ KeyError）。
  拒否したドロップの後の `equipments` に `healing_item` のような余計なキーが残ることがある
- `InventoryItem.get_all_inventories()` は HUD の `FloatLayout` の中の `InventoryGrid` を全部拾う（MOD が足したものも）
- 本体は持ち物の辞書を回している最中に `save_game` を呼ぶことがある（戦利品のウィンドウを組む途中）
- 右側の選択肢は `hud.right_buttons`（コンテナは `right_button_layout`）。
  所持品のウィンドウを開くとき、本体は左の `button_layout` を 0×0 に縮め、右は `right_button_layout.opacity` を 0 にするが、ボタンはそのまま描かれる
- 画面上部の能力欄は `InstanTaleHUD.status_texts` の1本の文字列（`Atk:432(+500)`）。
  括弧の中が装備の値で、`update_status_texts(instance, value)` の `value` を直せば描き変わる（`130_` と同じ入口）。
  監視のコールバックは文字列が変わったときだけ呼ばれる
- 戦闘の数は `resolve_battle_effect` の中で `get_instant_damage(素点, 防御)` で計算される。
  味方被弾の防御は防具の防御力がそのまま、敵被弾の防御は直前の `get_npc_defense()` の値（§2.10.2）。
  プレイヤーの火力は `get_base_damage_value(能力, 武器攻撃力)` で、通るのはプレイヤーの行動だけ。
  どちらも `scripts.functions` のモジュール関数で、ラッパーが効く
- 仲間の被弾の防御は `get_npc_defense(その仲間)`（本人のレベル由来の値。同行 3 人で 255・294・298 のように人ごとに違い、日を追って上がる）。
  主人公だけ防具の防御力が渡る。
  `resolve_allies` の中で仲間ごとに `get_npc_defense` が呼ばれる（`222_` の記録、仲間の被弾 160 件）。
  仲間の攻撃は `get_base_damage_value` を通らない

#### 2.13.4 装備の強化（鍛冶屋。`249_probe_reinforcement` で実測）

2026-11-28、世界Fの鍛冶屋で武器3つ（rare 2・mythic 1）と防具1つ（common）を強化し、回復アイテム1つを置いた（[§3.142](verification/3.142.md)）。

流れ:

| 段 | 中身 |
| --- | --- |
| 入口 | 施設の選択肢「装備の強化」は主との会話を始めるだけ。会話の選択肢「装備の強化を」が `EquipmentReinforcementStart` で、強化のウィンドウを開く（開いた段で保存が1回） |
| ウィンドウ | 左が所持品（主人公の持ち物の辞書だけ）、右が「強化」の 4×4 の欄、下が値段のボタン。部品は `hud.reinforcement_inventory_layout` / `reinforcement_inventory`（所持品の側のグリッド）/ `reinforcement_inventory_button` |
| 値段 | 欄に置く・外すたびに `try_place_item` が `InstantaleApp.get_upgrade_equipment_price` を呼ぶ。戻り値は None で、額は `app.equipment_upgrade_price` に書かれ、ボタンの文字になる |
| 強化 | ボタンが `InstantaleApp.reinforce_equipment` → `EquipmentReinforcementManager.execute` → `method_1`（別スレッド）。所持金を引き、品を書き換え、値段を計算し直し、保存する。日数は進まない |

1段の中身（全件で同じ形）:

- `upgrade_level` が1、`value` が1上がる
- `攻撃力`（武器）・`防御力`（防具）は `get_weapon_spec(新しい value)` × レア度の倍率で**引き直す**。
  前の値に足すのではない
- 倍率は exe の定数の並び（`common` … `mythic` の後に `1.05 / 1.1 / 1.2 / 1.33 / 1.44`）で、実測は common 1.0・rare 1.05・mythic 1.44（5段ずつ全段で一致）。
  magical 1.1・epic 1.2・legendary 1.33 は並びからの推定
- `get_weapon_spec` は同じ値でも1割ほど散るので（§2.13.2）、強化で弱くなる段がある。
  5段まで上げた3本は、どれも一度は下がった（rare の拳銃は4段目で 164 → 151、mythic の剣は5段目で 520 → 455、common の鎧は1段目で 240 → 212 と4段目で 240 → 228）
- 攻撃力の欄の無い投擲武器にも `攻撃力` が付く（rare の火炎瓶に 145）
- `attributes` の `売価` / `買価` は消える。
  売買の画面で付け直されるかは見ていない
- 上限は5段。
  6回目は「これ以上の強化はできない。」で、所持金も品も動かない
- `value` は 76 を越える（mythic の 76 が 81 まで上がった。値段の関数も KeyError にならなかった）
- 名前・レア度・スキル・能力の補正（`器用: +4` など）は変わらない

値段:

- `get_equipment_price(今の value)` × 0.9。
  レア度・種別・段数は効かない（強化の後に出る次の額で、rare・mythic・common の 15 段とも比が 0.900）
- 欄に品が2つ以上あると、値段はその合計になる（rare 5段の拳銃 1053 と mythic の剣 4182 で 5235）。
  強化されるのは先に入っている1つだけで、それが5段なら何も起きない
- 5段に達した品にも値段は出たままになる

強化できないもの:

- 回復アイテムを置くと値段は 0G で、押しても何も起きない（「これは強化できない。」も出なかった。この文言がどこで出るかは未確認）
- 所持品の側に出るのは主人公の持ち物だけで、仲間の品は置けない。
  装備中の品も出ない（`333_` を入れていれば装備欄の品は別に持つので、強化するときは一度外す。`333_` の DOC.md「既知の癖」）
- `EquipmentReinforcementManager.calculate_modification(item_type, item_price)` は強化では呼ばれなかった（クラフトの同名の関数は §2.14.2）。
  `DisplayWeaponEnchantmentChoice` も出なかった

### 2.14 アイテム詳細ボックス

ホバーで出る `ItemDetailBox`（window=2560x1387 のときの実測）:

```text
ItemDetailBox      size=[333, 500]  size_hint=(None, None)      ← 箱ごと固定
  name_label       height=50   text_size=[316,  50]  pos_hint={'center_x':.5,'top':0.95}
  attributes_label height=225  text_size=[316, 225]  pos_hint={'center_x':.5,'top':0.85}
  desc_label       height=150  text_size=[300, 150]  pos_hint={'center_x':.5,'top':0.40}
                   font_size=27  halign=center  valign=top  max_lines=0
```

- `max_lines=0`（無制限）なので、切れているのは行数制限ではなく `text_size` の高さ。
  300px 幅・`font_size=27` で半角24文字/行、150px で3行 = 72文字までしか描かれない
- 子の位置は `pos_hint` の `top` 分数で箱の高さに追従する。
  箱を伸ばせば中身は自分で並び直すので、座標を1つずつ計算し直す必要は無い
- 分数を実寸に直すと `上余白25 + 50 + 225 + 150 + 下余白50 = 500`。
  ラベル間の隙間は0で、見た目の余白はラベルが自分の高さの中に持っている
- 箱はホバーのたびに作り直される。
  `update_content` の時点で箱の `pos` は入っているが、子はまだ一度もレイアウトされていない。
  レイアウト前の絶対座標から設計を読んではいけない（余白は `pos_hint` の分数と箱の高さから求める）
- 箱は上端を固定して置かれている。
  高さを変えるときは上端を保って下へ伸ばす
- 箱は `pos_hint` を持たず、位置は `update_content` の後で誰かが直接入れている。
  伸ばした箱を画面内に収めたいなら次のフレームで行う

**文字が要求する高さの測り方**: `text_size` を `(元の幅, None)` にして `texture_update()` を呼ぶと、折り返した結果が `texture_size[1]` に出る。
幅はこちらで決めず、ゲームの値のまま使う。

#### 2.14.1 自由入力のアイテム一覧（`ToolListPopup`）

入力欄の左下のアイコン（`press_item_icon` / `press_skill_icon`）で開く一覧。
選ぶと `select_item_to_action_input(btn)` が入力欄へ差し込む。

```text
scripts.hud.new_hud:ToolListPopup(callback, tool_text_list=[...])
    bases = [GridLayout]                     ← 列を持てる

cols=1  rows=None  spacing=[0,0]  padding=[0,0,0,0]
size_hint=[1,1]  pos=(0,0)  size=[926.64, 78.75]   ← 親（入力欄の帯）と同じ寸法
minimum_height=1026                                 ← 中身が要求する高さ
行 18個  173x57  行の下端 y=0 → 上端 y=1026        ← 箱の外まで並んでいる
```

- `GridLayout` 派生なので `cols` を増やせば折り返すはずだが、`cols=2` を入れても見た目は変わらなかった。
  `size_hint=[1,1]` で箱は 78.75 しか無いのに行は 0〜1026 に並んでいる
  ＝ 行の位置をこの格子が決めていない。
  列にするには `cols` を入れたうえで `rows` を外し、箱の高さを中身ぶんにし、それでも折り返らなければ行の位置を自分で入れる（`115_`）
- 一覧の幅（926.6）は行の幅（175）よりずっと広いので、2〜4列なら幅は足りる
- 一覧は入力欄を下端にして上へ積まれるので、件数が増えると画面の上端を突き抜ける（Kivy の `DropDown` ではないので自動縮小も働かない）
- 開いた直後は、まだレイアウトが走っていない寸法が読める。
  行が並び終わっているのにコンテナの矩形だけが `(0, 0, 926.6, 78.75)` のままという瞬間もある。
  組み上がったかどうかは行の位置と高さで判断すること（コンテナの矩形を条件にすると永久に成立しない）

#### 2.14.2 クラフト画面（`craft_inventory_*`）

所持品・材料・生成先の3つのグリッドと、そのあいだの矢印・「作成」ボタン。

```text
hud.craft_inventory_layout                  ウィンドウ全体
hud.craft_inventory_generate_button         「作成」。枠線を持つ
hud.craft_inventory_generate_arrow_label    「→」
```

| | |
| --- | --- |
| 開閉 | `InstanTaleHUD.toggle_craft_inventory_visibility` / `InstantaleApp.toggle_craft_inventory_window` |
| 押下の紐付け | `InstanTaleHUD.set_craft_generate_button_callback(callback_function)` |
| 生成 | `craft_generate_item` → `ItemCraftManager` → `llm_manager:item_craft_generator(material_list, prompt)` |
| 後始末 | `place_crafted_item` / `remove_craft_materials` |
| 進行中のフラグ | `app.is_crafting_item` / `app.item_craft_lock` |
| グリッド | `InventoryGrid(cols, rows, item_dict, obtainer, place_item_callback=None, situation=None)` |

##### 成果物の性能は素材の値段で決まる（実測。VERIFICATION_LOG.md §2.67）

`ItemCraftManager.calculate_modification(item_type, item_price)` は float の倍率を返す。
成果物の値段は素材の合計値段にそれを掛けた値:

```text
素材 value 2 + 8（合計の値段 30.75）
  get_equipment_level_from_price(30.75) -> 2
  calculate_modification("weapon", 30.75) -> 24.375
  30.75 × 24.375 = 749.53125
  get_equipment_level_from_price(749.53125) -> 27
  成果物: value 27 / 攻撃力 116
```

- 値段 → レベルは `get_equipment_level_from_price` / `get_heal_item_level_from_price` / `get_other_item_level_from_price` の3本。
  `get_*_price(quest_difficulty)`（§2.13.2）の逆関数
- 副産物（`material`）はその 1/5。
  実測2例とも合う（`30.75 × 9.5122 = 292.5 → 58.5 → value 14` / `1.25 × 24.375 = 30.46875 → 6.09375 → value 2`）
- 倍率は種別と値段の両方で変わる（`weapon@30.75` は 24.375、`material@30.75` は 9.5122）

素材が高いほど成果物が良い。
店の品揃えは土地の依頼の難易度で決まる（§2.13.1.1）ので、土地が育てばクラフトの成果物も追随する。

##### 倍率は主人公の器用とレベルで決まる（`250_probe_craft` で実測。VERIFICATION.md §3.143）

2026-11-29 に世界Fで測り（主人公は Lv77・器用 30）、12-04 にテストワールドで分子の出所を確かめた。

| 段 | 中身 |
| --- | --- |
| 入口 | 「作成」のボタンは `craft_generate_item` → `start_item_craft('特になし')`。入力欄の Enter は `on_text_input_craft` → `start_item_craft(入力文)`。入力文は Enter で始めたときだけ渡る |
| 生成 | `ItemCraftManager.execute` → `method_1`（別スレッド）→ `item_craft_generator(material_list, prompt)`。返事は `product` と `byproducts`（最大2つ）で、どちらも `item_name`・`description`・`item_appearance`・`item_category`（`type` / `sub_type`）・`performance`・`rarity` |
| 素材の合計 | いちばん高い素材の値段 ＋ ほかの素材の値段の合計 × 0.25。値段は素材ごとに種別の表（装備は `get_equipment_price`、ほかは `get_other_item_price`）を価値で引く |
| 倍率 | `calculate_modification` ＝ 器用 × レベル係数 × 0.9 ÷ `get_weapon_spec(素材の合計のレベル)`。レベル係数は (レベル + 5) ÷ 5（§2.10.4）。レベルは、できる品が装備なら `get_equipment_level_from_price`、ほかは `get_other_item_level_from_price` |
| 成果物 | 合計 × 倍率 を値段からレベルへ換算した数が `generate_item_from_item_data` の `value`。副産物は 合計 × 倍率 ÷ 5 |
| 後始末 | `remove_craft_materials` と `place_crafted_item`。保存は `execute` の終わりに1回。日数と所持金は動かない |

- 合計のレベルの武器の強さが 器用 × レベル係数 × 0.9 より低ければ引き上げられ、届くと倍率は1倍になる。
  Lv77・器用 30（分子 443）では、装備は合計 7,000 あたり、ほかの種別は 2,000 あたりで1倍になった。
  安い素材ほど大きく伸びる（合計 401 の装備で 5.0〜6.2倍）
- 器用かレベルの低い主人公では伸びない（別の世界の記録で、合計 17.75 の防具が 0.933倍）
- 分子の出所は、主人公の値を1つずつ替えて確かめた。
  器用を 90 にすると倍率は約3倍、10 にすると約 1/3、レベルを 10 / 200 にすると 0.18倍 / 2.5倍。
  筋力・知力・耐久・判断・魅力と、`attack_power` / `magic_power` の値を替えても動かない。
  世界Fの主人公は筋力と器用がどちらも 30 で、1回目は攻撃力と取り違えていた
- 装備の補正（MOD が能力値の読み口で足す分）が乗るかは決まっていない。
  試した時は、装備の知力の補正も読み口に出ていなかった
- 素材の欄は 4×4。
  6つ置いて6つとも使われた。
  装備中の品も素材にでき、使うとゲームが装備の欄から外す。
  所持品の欄は主人公の持ち物だけ
- できた品を素材にして作り直すと、回復の品で 94 → 100 → 100 と、倍率が 1.1 前後に下がる所で止まった
- 同じ素材でも倍率は1割ほど散る（`get_weapon_spec` の散り。§2.13.2）
- 成果物の価値は 76 で止まらない（消耗品で 88・90 ができた）
- 返事の出来（`performance`）を weak・strong に書き換えても倍率は変わらなかった
- 成果物のレア度は返事と違う値で作られる回がある（11-01 からの 15回中 9回）。
  素材の最高のレア度とも合わない回があり、決まり方は分かっていない。
  副産物のレア度は返事のまま
- `item_craft_generator` の代わりに同じ属性を持つ入れ物を返しても、ゲームは品を作る。
  LLM を呼ばずに成果物を決められる

グリッドは名前ではなく、アイテムを置く能力で見分ける（`place_new_item` / `try_place_item` / `occupy_slots` / `find_placement_position` ほか）。
売買・強化のグリッドも同じ HUD にぶら下がったまま `opacity=0` で残るので、見えているものだけを数えること（`124_` が親をたどって確かめている）。

矩形は未採寸で、ウィンドウの大きさで変わる。
2560x1440 では「作成」ボタンの枠が生成先グリッドの枠と交差し、矢印が生成先グリッドの裏に埋もれる（矢印の定位置がもともとグリッドの中なのでボタンを動かしても解消しない）。

> 矢印は `Label` なので、ウィジェットの矩形と見えている文字の箱は別物。
> Kivy の `Label` は `text_size` を持たなければ文字のテクスチャを矩形の中心に描く。
> 重なりを矩形で測ると、ラベルが大きいビルドで破綻する。

### 2.15 キャラクタ名はそのままファイルパスになる

```text
worlds/<世界>/characters/<キャラクタ名>/
```

名前に Windows のパスに使えない文字（`< > : " / \ | ? *`）が入ると `os.makedirs` が落ちる。
LLM の生成した名前に引用符が混じる経路は実在する（名前の末尾に `"` が付いた形）。

- バックグラウンドスレッドで起きるのでゲームは落ちない。
  画像が生成されないままエラー表示なしで失敗し、その NPC に関わるたび再発する
- 名前からパスを組む箇所は5つある（`generate_and_write_character_detail` / `generate_character_image` / `generate_character_image_from_enemy` / `generate_enemy_image_from_character` / `delete_world_character_images`）。
  個別にサニタイズすると書き込みと削除でずれて別の不整合を生む
- 名前の唯一の入口は `scripts.characters:Character.__init__`（LLM 生成・プリセット・プレイヤー・ロードが全部ここを通る）。
  ここで `self.name` を正せば5箇所は手を入れずに一致する
- Windows は末尾の空白とピリオドをエラーなしで切り捨てるので、パスへ使うなら先に除いておく
- 世界名（`worlds/<世界>/`）の入口は調べていない。
  同じ壊れ方をしうる

main_024 で本体が直した（`sanitize_path_name(name)` が `scripts.functions` と `save_world_json` に追加され、置換先は `110_` と同じ全角）。

> 本体とこちらでは直す場所が違う。
> `110_` は `Character.__init__` で名前そのものを書き換える（セーブに残り、画面表示も変わる）。
> 本体はパスを組むところでサニタイズする設計に見える。
> どちらが動いたかは名前を見れば分かるはずだが、確認できた個体の保存名が読めておらず、
> 「本体が名前ごと直している」のか「パスだけ直していて `110_` に渡る名前がたまたま綺麗だった」のかは未確定。

### 2.16 セーブ

```python
plaintext  = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
cipher[i]  = plaintext[i] ^ b"Instantale_Save_Key_2026"[i % 24]
```

`savedata.json` も同じ方式。
復号は `scripts.save_codec` に集約されている（`xor_with_key` / `read_obfuscated_json_file` / `write_obfuscated_json_file` / `read_json_with_obfuscation_fallback`）。

> セーブを書き換えるツールは、書き込み前に毎回復号→再暗号化のラウンドトリップを検査し、
> 一致しなければ拒否すること。

日付は世界に1つ（`world.days_elapsed`。セーブでは `world_data.days_elapsed`）。
進めているのは `InstantaleApp.elapse_days(days)`（§2.18）。

任意の保存は無い。
ゲームは何か行動するたびに `save_game` でセーブを上書きする（実機で確認）。
好きな時点のセーブを選んで戻る手段が無いので、`state\` に保存した値とセーブが食い違うのは、値を書いてから次の保存までの間にゲームが落ちたときだけになる。
保存した値をセーブと揃えたい MOD は、`save_game` が戻った後で書き、`World.__init__`（ロードと新規開始）でまだ書いていない分を捨てる（`327_`）。
`save_game` は書き終えてから戻る（前後で名簿を外して戻す `modnpc` の形が、保存に漏れず実機で通っている。§2.23）。

### 2.17 経験値・レベル・訓練

```text
Character.experience_level / experience_point        値（既定は 0 / 0）
Character.gain_exp(exp) / check_levelup() / levelup() / calculate_exp()
Character.calculate_current_required_exp_on_display() / _gained_exp_on_display(gained)
```

#### 能力値はレベルでは伸びない

セーブのバックアップで同一プレイヤーを追った実測。
能力値が伸びる経路は今のところ1つも観測されていない。
作成時に振った値が最後まで続く。

#### 作成時の値は才能点（`point_use`）で決まり、既定はかなり低い

| キャラ | `point_use` | 合計 | 各値の幅 |
| --- | --- | --- | --- |
| 既定のまま作ったキャラ（2体） | 16 | 66 | 11 一律 |
| 才能点を少し積んだキャラ | 31 | 71 | 9〜15 |
| 才能点を大量に積んだキャラ | 300 | 142 | 18〜26 |

普通に始めると各能力値は 9〜16。
24 前後という値は才能点を大量に積んだキャラのもの。
セーブで見た上端は 30。

> 能力値に閾値を置く調整は、9〜16 の側を基準にしないと新規キャラで一度も発火しない
> （`313_` で起きた）。

その他:

- `gain_exp` が内部でレベルまで上げるのか、呼び出し元が `check_levelup` → `levelup` を回すのかは読めない。
  両方に耐える書き方（レベルが動いていなければ `check_levelup` を聞く）にする
- 支給の点数を決めているのは `scripts.functions` 側（`get_training_experience_point` / `get_days_elapsed_experience_point`（点数ではなく率）/ `get_enemy_exp_lvl` / `training_efficiency_ratio`）。
  式を再現するより、支給された点数をコピーするほうが確実（`306_`）

#### 依頼を終えた仲間の成長は日数をかけて入る（main_026 から）

```text
InstantaleApp.award_companion_growth(difficulty, member_ids)   依頼を終えたとき。仲間ごとに保留を積む
InstantaleApp.release_companion_growth(days)                    日数を送るたび。保留から日割りで入れる
npcs[id].config.companion_quest_growth = {xp, base, days, stage}
```

2026-10-15 にクラウド（Haiku 5.5）で測った（主人公 Lv1、仲間は Lv8・経験値0のヴァルト、難易度4の依頼）。

- 依頼を終えると `award_companion_growth(4, ['player', '5'])` が呼ばれ、戻り値は `{'xp': 75.5, 'base': 0.42, 'stat_budget': 2.2, 'difficulty': 4, 'next_difficulty': 5}`。
  経験値はすぐには入らず、`companion_quest_growth = {xp: 75.5, base: 0.42, days: 180, stage: 3}` に積まれる
- 30日送ると `release_companion_growth(30)` が `xp 12.58`（75.5 × 30/180）と `base 0.07` を入れ、経験値が 0 → 12.58、保留は `xp 62.9`・`days 150` に減った
- `member_ids` には `'player'` も入るが、戻り値に並ぶのは仲間の分だけだった
- `base` は6つの能力値すべてに同じだけ足される。
  上の依頼の後に180日送ると、ヴァルトの6つの能力値がどれも +0.423（筋力 10 → 10.42 など。小数のまま持つ）、経験値が +75.5 になった
- `stat_budget`（2.2）は、6つに配った量の合計（2.54）とも合わず、何を表すかは分かっていない
- Lv72 の仲間2人（世界F、難易度の釣り合う依頼）では、`xp` も `base` も 0 で `stage` が 13 だった。
  レベルが高いと入らない

#### 訓練・休暇のマネージャ（すべて `__main__`）

| クラス | `__init__` | 何か |
| --- | --- | --- |
| `DisplayVacationChoice` | `(app, period_months)` | 宿屋の休暇の選択肢＝部屋選び |
| `VacationStartManager` | `(app, months, quality)` | 部屋を決めて宿泊を始める。連泊の `まだ宿泊する` も同じクラス |
| `VacationTrainManager` / `VacationRestManager` | `(app, months, quality)` | 訓練 / 休養 |
| `VacationLaborManager` / `VacationSocializeManager` / `VacationBeggingManager` | `(app, months, quality)` | 労働・交流・物乞い |
| `VacationEndManager` | `(app)` | 宿泊を終える |
| `DisplayTrainingChoice` | `(app, training_type)` | 施設での訓練の選択肢 |
| `TrainingStartManager` | `(app, training_years, training_price)` | 施設の主に年月と代金を払って教わる |
| `TrainingPhaseManager` | `(app, training_type, remaining_years, training_log)` | その各段階 |

#### 宿泊の流れ（実測）

```text
process_choice(DisplayVacationChoice, '宿泊する(4ヵ月)')   period_months は int
process_choice(VacationStartManager,  '個室(100G)')        args=[1, 'private_room']
    「4ヵ月泊まることにした。」→ change_background_image_to_inn_room(quality)
    elapse_days(months * 30)   ← 日数はここで1回
    宿代の引き落とし            ← 金もここで1回
process_choice(VacationRestManager, '休養をとる')   日数も金も動かない。体力は全快（部屋で差なし）
process_choice(VacationStartManager, 'まだ宿泊する') 連泊。宿代も日数ももう1回
process_choice(VacationEndManager,   '宿泊を終える')
```

- 部屋は4つ。
  `犬小屋(0G)`＝`'kennel'` / `簡易寝台(10G)`＝`'bunk'` / `個室(100G)`＝`'private_room'` / `高級個室(1000G)`＝`'luxury_suite'`。
- `宿泊する(Nヵ月)` の月数はプレイヤーの年齢の変動式（若いと3ヵ月）。
  N は滞在の上限で、1回の長さではない。
  部屋選びが渡す `VacationStartManager` の第1引数は常に 1（実機5回とも `init_args=['1', ...]`）。
  MOD が N を渡すと N ヵ月分の暦と宿代が一度に動く（`331_` で起きた）。
  年齢ごとの月数は `218_probe_vacation` の `display_vacation_choice` 160件（08-18〜11-01）で次の9点。
  6ヵ月は上限ではない（49歳で7）。
  9点すべてに合う式の候補は `max(3, 年齢 // 7)` で、27〜30・35〜41・43〜48・50歳以上は測っていない。

  | 年齢 | 月数（`period_months`） | 件数 |
  | --- | --- | --- |
  | 20 | 3 | 1 |
  | 22 | 3 | 20 |
  | 23 | 3 | 7 |
  | 25 | 3 | 50 |
  | 26 | 3 | 2 |
  | 31 | 4 | 68 |
  | 34 | 4 | 9 |
  | 42 | 6 | 1 |
  | 49 | 7 | 2 |

  `315_vacation_custom` の年齢の足し分は混ざっていない。
  `DisplayVacationChoice.__init__` のラッパーは 315 → 218 の順（218 が外側）で、218 は 315 が `period_months` を差し替える前の引数を見る（同じ時刻の `vacation_custom.log` に `stay: period_months 7 -> 1` がある）
- 日数と宿代は `VacationStartManager.execute` の中で1回ずつ動く。
  宿泊の開始時点で全期間ぶんが一度に進むので、途中の活動を何回挟んでも暦は動かない
- 1泊＝活動1回。
  `out/vacation.jsonl` の宿泊 54 回すべてが `VacationStartManager` → 活動1回 → `VacationEndManager` で、活動2回に見える 5 回は交流（`VacationSocializeManager` と `...ResolveManager` の対）。
  宿代は活動1回の料金で、同時に暦を 30 日払っている（`327_` の土台）
- 休養で戻る体力は部屋で差がなく全快。
  仲間の回復も本体が持つ（実機で確認）
- `execute` の本体はワーカースレッドで走る（`process_choice` 自体は MainThread）
- LLM の描写のプロンプトは「このエリアで数ヵ月の宿泊をし」と月数を埋め込んでいる。
  宿泊の長さを変える MOD から見ると、ゲームの文言は月数を持つのに LLM 側は「数ヵ月」で固定される
- 宿の主との会話の `response_prompt_instruction` にも宿泊の条件が埋め込まれている（exe の定数）。
  `宿泊をしたいと伝えられた場合: … Nヵ月単位の宿泊が可能であり、前払いで簡易寝台10G、個室100G、高級個室1000Gが必要な事を説明する。… 犬小屋なら宿泊無料であることも…`
  `N` は数字で届く（実プレイの 22 歳で 3。どこで決めるかは測っていない）。
  金額は `scripts.languages:tr` を通るので、通貨の表記を変える MOD で `10円` になって届くことがある
- `VacationStartManager.ufl_method_1` は宿の主の `life_log` に1行足す。
  `{"day_start": 5388, "day_end": 5418, "summarized_count": 0, "content": "〈生活の記憶〉<主人公>を高級個室に1ヵ月間宿泊させた。\n"}`。
  `day_end` は宿泊を終えた日、`day_start` はその月数×30日前で、部屋は元の名前（実記録 270 行）。
  `elapse_days` を切り詰めても範囲の長さは縮まない。
  0 日目から 7 日だけ泊まると `-23〜7` と負の日付になる。
  主人公の `life_log` の宿泊の活動の記録（`〈生活の記憶〉…しばらく休暇をとり`、`<生活の記憶>…自己鍛錬に費やした`）も同じ形で、宿の主の記録と同じ範囲になる
- そのプロンプトに「どこに泊まったか」は入らない（休養の `vacation_rest_overview_generator` も、交流の場面の `vacation_scene_generator` も。実測）。
  渡るのは上の一文と `【エリアの構造】`（そのエリアの全ロケーションの説明と NPC）だけで、宿屋の名前も立ち位置も入らない。
  MOD なしのゲームでは、街に泊まれる場所が宿屋しか無いので困らない。MOD が泊まれる場所を足すと、読み手はそちらを選ぶことがある（`330_real_estate` の家で、同じ街の3回のうち2回。VERIFICATION.md §3.62）
- 交流の場面と締めのプロンプト（exe の定数と `output_data` の記録。VERIFICATION.md §3.147）:
  - 場面（`vacation_scene_generator`）も締め（`vacation_scene_resolver`）も、頼みの名前は `vacation_scene_generator` で送られ、`output_data` の同じフォルダに並ぶ。
    場面の頼みにだけ `【指定された参加予定NPC】`、締めの頼みにだけ `【参加NPC】` と `【イベントの描写】` がある
  - 送る文は exe の英語の定数を訳の表に通した日本語（`【イベントの場所】` などの見出しも日本語）
  - `【イベントの場所】` は施設の名前1つ（例 `巡礼者の長屋宿`）。
    生活の描写の段（`life_detail_setter`）が相手と一緒に決め、場面の `location`・締めのマネージャの `location_name`・締めの `location` の3か所へ同じ値が渡る。
    相手だけを差し替えると、場所は元の相手の施設のまま残る
  - 選択肢は場面の答えの `answer_options`。
    指示は「最後のstepで必ずNPCの発言を記述し、それに対する10文字程度の簡潔な応答文の例を1-3つ生成する。」（記録の16件すべてで同じ文）。
    英語の定数は `generate 1–3 example replies to it, each being a simple answer of about four words.`
  - 【注意】は知らない相手との交流を前提にしている。
    接客なら参加し、雑談や個人的な交流は性格と関係しだいで断ってよい。
    無根拠な好意を求めず、不自然に友好的にもしない
  - 月数は場面と生活の描写の段では「このエリアで数ヵ月の宿泊をし」、締めでは「このエリアで数ヵ月の休暇におけるある一日の行動として」の形で入る
  - 口調に触れるのは NPC の側だけで、主人公の側にはプロフィールと人格の欄しか渡らない（人格の欄は空のことがある）
  - 締めは「好感度だけが動く雑談なので、具体的な次の行動につながる結論を出さない」と指示している。
    場面の中で約束しても、次の交流で同じ話が繰り返されることがある

> 「いま訓練の中か」を `frames.MethodWatch` で見るときは、その `execute` がフックされていないかを確かめる。
> フックされていると生の `__code__` はローダのラッパーのもので、これは全パッチが共有するため誤判定する。
> ローダ側で対処してあるので答えは正しくなるが、名前で見る予備の経路に入るので重い。
> 自分でフックするなら `MethodWatch` をやめて自分のラッパーでフラグを立てる方が速い（TECH.md §6.3）。

#### 訓練の流れ（実測、`231_probe_training`）

```text
process_choice(DisplayTrainingChoice, '訓練する')          args=['訓練']（training_type）
    選択肢: 訓練を受ける(300G)   spec=TrainingStartManager args=[3, 300]   ← 年数3・代金300
process_choice(TrainingStartManager, '訓練を受ける(300G)')
    所持金 -300（代金はここ）。日数は進まない
    「あと3年間。どうする？」
    選択肢: ただ鍛える(1年) / 基礎を積む(2年) / 技を磨く(2年) / 新たな技を学ぶ(3年)
            spec=TrainingPhaseManager args=[type, remaining_years, training_log]
            type は 'simple' / 'fundamental' / 'train_skill' / 'learn_new_skill'
process_choice(TrainingPhaseManager, '新たな技を学ぶ(3年)')
    elapse_days(1095)    ← 3年 × 365日。この処理の中で1回
    残り 3-3=0 →「訓練を終えた。卒業だ...」
同じ施設でもう一度                「十分に学んだ。これ以上ここで得るものはないだろう。」代金も日数も動かない
```

- 1年＝365日（1095 ＝ 3×365。360 なら 1080）。
  進むのは各段階の `TrainingPhaseManager.execute` の中で、その活動の年数ぶんが1回で進む。
  `TrainingStartManager.execute` では進まない
- 活動の年数はボタンの `(N年)` と `remaining_years` から。
  1年の活動は `elapse_days(365)`、2年は `elapse_days(730)`（2回目の実測）。
  段階を終えると `remaining_years` が減り（3 → 2）、残り年数に収まる活動だけが並ぶ（残り2年では 1年・2年の2つ）。
  `training_log` には前の段階の文（`一年間、ひたすら鍛錬した。0の経験値を得た。`）が渡る
- 代金は 300 で固定。
  年数は修行内容の選択肢で決まる（1年・2年・3年。ログでは測っていない）。
  `TrainingStartManager` の args の 3 は開始時の残り年数（`remaining_years`）で、施設は `331_facility_investment` の `training_facility`（道場）。
  331 は年数も代金も書いていない。
  開始時の年数が施設や等級で変わるかは未計測（観測は 331 の道場2軒、どちらも3年。MOD が建てていない施設は未観測）
- 同じ施設では、卒業した直後の2回目も断られる（「十分に学んだ。」レベル60でも、新しい主人公でも同じ）。
  卒業前に途中で出て戻れるかは未計測
- ローダの `durations.TRAINING` はこの暦（1年の日数と活動ごとの年数）だけを持つ（TECH.md §3.3.2）。
  これを使っているのは `332_training_custom`（代金・修行の量・1段階の期間）。
  活動ごとの年数と残り年数の減り方は引数に出てこないので、MOD からは触れない

### 2.18 エリア移動（土地から土地へ）

```python
process_choice(DisplayAreaMoveChoice, '他の土地へ行く')
process_choice(AreaMoveCofirmation,   '<エリア名>')
process_choice(AreaMoveManager,       '馬車(1000G)' / '徒歩(3ヵ月)')
```

| クラス | `__init__` | 何か |
| --- | --- | --- |
| `DisplayAreaMoveChoice` | `(app)` | 行き先の一覧 |
| `AreaMoveCofirmation` | `(app, target_area_id)` | 手段の確認。綴りは `Cofirmation` |
| `AreaMoveManager` | `(app, target_area_id, mode)` | 実際の移動。`method_1` / `show_loading_text` |
| `AreaMoveRestriction` | `(app, target_area_id)` | 行けないときの画面 |

- `mode` の実値は `'on_foot'` / `'coach'`。
  ただし値を書き起こして組み立てるより、確認画面のボタンの `args`（`[target_area_id, mode]`）をコピーするほうが安全（`307_` はこの形）
- 日数を進めているのは `InstantaleApp.elapse_days(days)`。
  徒歩の移動で `90` が渡ってくる（表示は `徒歩(3ヵ月)`）
- 移動中の表示は `徒歩で目指す。長旅だ...` → `.` `..` `...` → `辿り着いた。`（すべて `add_text(context)` を通る。点は `AreaMoveManager.show_loading_text`）。
  馬車は `1000ゴールドを支払った。快適な旅だ...` → 点 → `辿り着いた。`（金額は文に埋め込まれていて、MOD が実際の引き落としを変えても文中の 1000 は動かない）
- 馬車の実測: 日数は `elapse_days(14)`、運賃 1000G の徴収は `AreaMoveManager.execute` の中
- 手持ちが運賃に満たないときも確認画面に馬車のボタンは普通に並ぶ。
  押すと `execute` が走り `金が足りない...` の一言で中断する（日数・所持金・エリアとも動かず、`AreaMoveRestriction` は通らない）
  ＝ 残高チェックも `execute` の中
- 同行者による拒否は `AreaMoveManager.execute` の中、運賃と `elapse_days` より前。
  拒否の一言は `llm_manager:area_move_rejector(character_life_log, player, character_instance, worldview)` が AI に書かせる（2件の実測とも約 2〜4 秒）。
  プロンプトは「クエスト一回限りの条件で雇用された NPC」「月単位の時間を要する」「関係性が深くないためにシステム的に拒否されるべき」の3点で固定
- 拒否のあと本体は `current_log` に2つ書く（exe の定数表。`AreaMoveManager.method_1` の並び）:
  NPC 側 `<会話: 雇い主の〈PC〉が遠い'〈エリア〉'エリアへの移動を試みたので、それには付き合えないことを伝えた。>`、PC 側 `<会話: 遠い'〈エリア〉'エリアへの移動を試みたところ、雇用している〈NPC〉にその同行を拒否された。>`
- 分岐が読むのは同行者の `relationship["player"]["relationship"]` の配列だけ（`228_` の実機記録。VERIFICATION.md §3.56）。
  好感度も `state` も読まない。
  雇用 NPC は `['同行中']`
- 家族: 会話の「家族になろう」（`conversation_become_family_response`）で `二人は家族になった。` と書き、以後は「雇いたい」の代わりに「パーティに入れる」（`FamilyPartyJoinManager`、雇用の値段なし）が並ぶ。
  家族かどうかは `relationship.player.relationship` に `家族` が入っているかで分かる（定数表の並びと、`329_` 版3の実機で確認）。
  `Character.state` は雇用 NPC で `""` か `None` で、分岐は読まない（`329_` 版2で外れ）
- 定数表で `area_move_rejector` の近くに並ぶ属性名は `target_area` / `target_area_dict` / `mode` / `show_loading_finished` だけで、`relationship` や `party` はまとめられていて位置から辿れない。
  読む側にマークを付けて記録する（`228_`）ほうが早い
- 保存は Character の値を `save_data_dict["npcs"]` へコピーしてから書く。
  拒否の途中でも保存が走る（`329_` 版1で 999 が残った）
- 移動すると、主人公と同行の仲間の `life_log` に `<旅の記録>[…]は徒歩で、3ヵ月の時間をかけて「A」から「B」へと移動した。` が入る（馬車は `は馬車を利用し、14日間の時間をかけて`）。
  日数の文は定数で、`elapse_days` の差し替えに付いてこない。
  `day_start` / `day_end` は実際の値。
  書かれるのは `AreaMoveManager.execute` の中（ローダの `durations` が直す。VERIFICATION.md §3.126）

#### クエストは日数を進めない（実機と全件計数の両方で確認）

`elapse_days` は LLM に渡している14種の権限の1つ（§2.26）でもあるので、`output_data/<世界>/<PC>/<manager>/N.json` の `response` に `{"type": "elapse_days", "days": N}` が入っている件数を全件数えた。

| manager | 使った / 総数 |
| --- | --- |
| `master_ai_facilitator`（自由行動） | 128 / 1004 |
| `master_ai_facilitator_from_conversation` | 17 / 161 |
| クエスト側 8 manager（`quest_referee_*` / `*_summarizer` ほか） | 0 / 2029 |
| 他 40 manager | 0 |

クエスト側 2,029 件すべてで0件。
総数は遊ぶたびに増える（この表はある時点の数）ので、意味を持つのは「クエスト側は0件」のほう。
数え直したいときは `response`（`messages` ではない）の中の `{"type": "elapse_days"}` を manager ごとに数える。

日を進めるのは自由行動だけで、実行された144ステップの日数は `0日 69 / 1日 69 / 3日 4 / 7日 2`（最大7日）。
クエスト中に暦が動くとすれば、自由行動を挟んだとき。
`307_` の設計はこの計数に基づく（VERIFICATION.md §3.13）。

### 2.19 体力（スタミナ）は `physical_integrity`

`Character.physical_integrity` / `max_physical_integrity`（`__init__` の既定はどちらも 100）。
戦闘のHP（`current_hp` / `max_hp`）とは別物。

同じプレイヤーを1晩追った実測:

| `physical_integrity` | `max_hp` | `exhausted` |
| --- | --- | --- |
| 100 | 1560（`original_max_hp` と同じ） | `False` |
| 50 | 1365 | `True` |
| 0 | 1170 | `True` |

- 土地の移動やクエストで減る。
  回復は医療施設（`MedicalTreatmentManager(app, treatment_price)`）
- 依頼のクリアで引くのは `QuestEndManager.method_1`（instantale.py:6617）。
  新しい値は `round(今の値 − 上限/2)`（Python の丸め。.5 は偶数へ）で、依頼の難易度は効かない。
  同じ行で同行者も引かれ、次の行（:6618）で主人公と同行者の `exhausted` を True にする。
  引いた後に最大 HP も下がる（Lv72 で 1848 → 1612）。
  `240_probe_stamina` の実機（2026-10-08、世界F Lv72）: 難易度76 でも難易度1 でも 49→24、同行者は 100→50。
  セーブのバックアップ（ゲームが `backups\` に残す zip）の前後でも同じ式に合う:
  Lv4・難易度5で 11→6、Lv49・難易度2で 39→20、Lv59・難易度66で 43→22、Lv85・難易度28で 41→18（上限46）。
  バックアップで半分より多く減った組（Lv66 で 46→18、Lv80 で 53→17）は道中で HP が大きく減っていた。
  道中で体力を使うものは実機ではまだ起きていない（休むの選択肢が出なかった）
- 依頼を受けられるのは体力が上限の半分より多いときだけ。
  ギルドの掲示板で「疲労が酷い。クエストを受けられるような状態ではない...」と断られる。
  断るのは掲示板を開く段（`DisplayQuestChoice`）だけで、`QuestChoiceManager` と `QuestStartManager` は見ない。
  `336_crime_overhaul` の裏の仕事のように依頼のボタンを直に並べると、体力が半分以下でも受けられる（2026-12-10 の実機。上限51で 20）。
  判定は体力の値を読み、`exhausted` のフラグは読まない（フラグを True にして体力を満タンにすると受けられた。上限49で 24 は断られ 25 は受けられた）。
  満タンから1件クリアすると半分以下になるので、MOD なしのゲームでは休むまで次の依頼を受けられない。
  `142_balance_quest_stamina` はクリアで引く量を難易度と被弾で決め直す
- 主人公の体力を戻すのは宿の休養（`VacationRestManager.method`、instantale.py:8994。全快）。
  `exhausted` もこのとき False に戻るが、属性の代入を通らない（監視に掛からない）
- 同行者の体力は日数の送り（`InstantaleApp.elapse_days`、instantale.py:2728）で全快する。
  主人公の体力は戻らない。
  馬車の移動（7日）では主人公の体力は減らなかった
- 体力が減ると最大HPが下がる（`original_max_hp` は動かない）。
  式は特定していないが、`physical_integrity` が上限を削る側
- `exhausted`（bool）は 50/100 の時点で既に `True`。
  閾値・減る量・回復量は未特定
- 上限はレベルで伸びる（`get_max_physical_integrity(level)`）。
  実測:
  1→10 / 5→11 / 8→12 / 15→15 / 22→19 / 25→22 / 30→26 / 41→34 / 49→39 / 50→40 / 55→42 / 58→43 / 73→50。
  `100` は既定値で、実際に遊んで到達する値ではない。
  レベルに対して上限が合っていないセーブは、どこかが壊れている合図になる（VERIFICATION_LOG.md §2.36 はこれで新規キャラのレベル60を切り分けた）
- `current_hp` が `max_hp` を超えている状態を観測している（2591 > 1560）。
  HP を条件に使うなら `current_hp <= max_hp` を前提にしないこと

#### 2.19.1 怪我（`body_parts`）

`Character.body_parts` は6部位の辞書で、並びは `head` `body` `arms` `legs` `organs` `sanity`。
各部位は `injury`（怪我の重さ）・`stage`（段階）・`state`・`description` を持つ。
セーブに残る。

```python
player.body_parts = {"head": {"injury": 0, "stage": "intact", "state": "", "description": ""}, ...}
```

段階は `InstantaleApp.check_body_damage(character)` が `injury` から決め直す。
重くなる向きにも軽くなる向きにも動く（`injury` を下げて呼ぶと段階も戻る）。

| `injury` | `stage` | 体力の上限への倍率 |
| --- | --- | --- |
| 10 未満 | `intact` | なし |
| 10 から | `hurt` | ×0.97 |
| 30 から | `damaged` | ×0.95 |
| 60 から | `disabled` | ×0.9 |
| 100 から | `lost` | ×0.85 |

`lost` は倍率がいちばん重いだけの段階で、部位が無くなる処理も死亡の処理も無い。

`check_body_damage` は段階を決めた後に `update_max_physical_integrity` `update_max_hp` `update_ability_scores` を呼ぶ。
能力値への倍率は部位と段階で決まる。

| 部位 | `hurt` | `damaged` | `disabled` | `lost` |
| --- | --- | --- | --- | --- |
| `arms` | 器用 ×0.95 | 筋力 ×0.95・器用 ×0.85 | 筋力 ×0.85・器用 ×0.75 | 筋力 ×0.75・器用 ×0.75 |
| `legs` | 器用 ×0.95 | 耐久 ×0.95・器用 ×0.85 | 耐久 ×0.85・器用 ×0.75 | 耐久 ×0.75・器用 ×0.75 |
| `body` | 耐久 ×0.95 | 筋力 ×0.95・耐久 ×0.85 | 筋力 ×0.85・耐久 ×0.75 | 筋力 ×0.75・耐久 ×0.75 |
| `head` | 魅力 ×0.95 | 知力 ×0.95・魅力 ×0.85 | 知力 ×0.85・魅力 ×0.75 | 知力 ×0.75・魅力 ×0.75 |
| `organs` | 耐久 ×0.95 | 耐久 ×0.85 | 耐久 ×0.75 | 耐久 ×0.75 |
| `sanity` | 判断 ×0.95 | 知力 ×0.95・判断 ×0.85 | 知力 ×0.85・判断 ×0.75 | 知力 ×0.75・判断 ×0.75 |

- 能力値は `original_ability_scores` から計算し直す（呼ぶたびに重ねて下がることはない）。
  同じ能力値を複数の部位が下げるときは `body_parts` の並びの順に掛け、1つ掛けるごとに `round` で丸める（.5 は偶数へ）。
  腕が重傷・脚が軽傷のとき、器用は 30 → 26 → 25。
  胴体が `disabled`・腕が `damaged` のとき、筋力は 30 → 26 → 25
- 体力の上限は `update_max_physical_integrity` を呼ぶたびに、今の上限へ重ねて掛かる（1部位ごとに丸める）。
  上限が下がると今の体力も上限まで下がる。
  怪我が治って上限が戻っても、今の体力は戻らない
- 最大 HP に段階の倍率は無い。
  体力が上限より減ったぶんだけ下がる（§2.19）
- 読み込み直すと能力値は元の値に戻る。
  `body_parts` の段階は残るが、`Character.__init__` が `ability_scores` を作り直すときに倍率を掛けない。
  次に `check_body_damage` が走るまで、怪我は能力値に効いていない。
  体力の上限はセーブに残るので下がったまま。
  `152_fix_small_bugs` が読み込みの後に `update_ability_scores` を呼んで直す
- 怪我が付くのは依頼の出来事の判定（`QuestEventManager.method_1` → `check_body_damage`）。
  1回で `injury` が 3 か 9 増えた（記録は3件）。
  戦闘の審判の応答にも `body_part_damage` の枠があるが、記録に残った4回はどれも空だった
- `injury` の初めの値は主人公によって 0 と 9 がある（理由は分かっていない）。
  9 始まりの主人公は、3 増える怪我1回で `hurt` になる
- 治療は医療施設の `MedicalTreatmentManager`（3ヵ月の入院）。
  `248_probe_medical` で3回測った（2026-11-21、世界F。料金の表示は「治療を受ける(200円)」）。
  - 暦は3回とも90日進む（`elapse_days(90)` が1回）。
    保存は1回、人生の記録は1件増える
  - `injury` が 100 未満の部位は全部 0 に戻る（3・9・15・30・35・69・99 で確かめた）。
    100 以上（`lost`）の部位は戻らない（100 と 129 で確かめた）。
    治した後に `check_body_damage` が1回走る
  - 体力の上限は治った部位のぶんだけ戻る（34 → 43、33 → 37）。
    今の体力は戻らないので、最大 HP も戻らない。
    `exhausted` は動かない
  - 料金だけの差し引きはまだ切り分けていない（90日の間に家賃などが引かれ、所持金は 3,000〜4,000 減った）
- プロフィール欄の健康状態は、段階が `intact` でない部位を `arms: hurt, ` の形で並べる。
  部位も段階も英語のままで、末尾にカンマが残る。
  `121_ui_character_sheet` が日本語の行に書き直す

測り方は、主人公の `body_parts` を書き換えて `check_body_damage` を呼び、段階と能力値を読んでから元の値へ戻す形（VERIFICATION.md §3.131）。
倍率の表としきい値の 10・30・100 は exe の定数にもある。

### 2.20 手配度（`area_history` の `lawfulness`）

治安上の立場は土地ごとに持たれている。

```python
player_data["area_history"] = {
    "0": {"residency": {"total_days": 909, "last_stay_end": 104},
          "achievements": ["…"], "lawfulness": 10},   # ← エリア id ごとに1つ
}
```

| 項目 | 分かっていること |
| --- | --- |
| 在り処 | `Character.__init__` の引数（`area_history=None`）。プレイヤーもNPCも同じ `Character` |
| キー | エリア id（`player.current_area` と同じ id。文字列） |
| `lawfulness` | MOD なしの平常値は `10`（40エリア全てが 10 の実セーブで確認）。小さいほど手配が重く、0 未満で犯罪者。実プレイで `-170` まで観測（`317_` の素材ログ）し、下限には当たっていない。上限は未特定 |
| `residency` | その土地に滞在した日数の累計と、最後に発った日 |
| `achievements` | その土地で成した事の文章（LLM が書いたもの）の配列 |

- `achievements` と `residency` は会話にも渡っている。
  会話5関数のうち3つが `area_residency` / `area_achievements` を引数で受け取る（§2.24）。
  ただしこの named 引数は実測で常に None（`317_` のデバッグログ、13回全部）。
  実体は別経路で、system メッセージの【プレイヤーキャラの情報】へ「この土地での活躍: ['<功績の文>']」（Python 配列の repr）の形で直接描画される
- `achievements` には依頼クリアごとに1〜2文の要約が入り、「湿地の霧は晴れ」の粒度で土地の状態変化まで書かれる（復号した実セーブ19件）
- 読み書きするヘルパは無い（`lawfulness` を名前に含む関数が存在しない）。
  値を直接触るしかない
- 減らしているのは LLM の判定側（プロンプトのスキーマに `lawfulness_loss` がある）。
  どの行為でいくつ減るかは未特定（2026-10-06 に1回: ギルドで冒険者を殴り倒す自由行動で、要約が `lawfulness_loss` 5 を出し、その土地の手配度は 10 → -10 の 20 下がった。
  5 と 20 の食い違いは追っていない。
  その後のギルドに、殴った相手と同じ呼び名の冒険者が居た（世界でいちばん新しい id）。
  行動の前のギルドの顔ぶれは取っていないので、行動のせいで作られたのかは分からない）
- 市民権のクラス（`DisplayCitizenshipChoice` / `GetCitizenshipManager` ほか）との繋がりは未確認。
  投獄との繋がりは下の「逮捕・裁判・服役」
- 手配度を直接書き換えてもゲーム側の帳尻は崩れない（`-10` → `10` に書き換えたあと普通に遊び、ゲーム自身のセーブに両方そのまま残った）

#### 逮捕・裁判・服役（実測）

`238_probe_prison` の記録（衛兵に見つかって「大人しく捕まる」を選んだ3回）。

```text
衛兵の呼び止め  「大人しく捕まる」→ TrialStartManager(app, '指名手配者としての逮捕', '周辺地域で罪を重ね、指名手配されていた。')
                「抵抗する！」    → BattleStartManager（衛兵戦）
TrialStartManager     LLM が検察の求刑を書く → ボタン「わかりました」「濡れ衣だ」
                      args = [{'prosecutor_statement': '<台詞>', 'sentencing_request': {'type': 'imprisonment', 'years': 15}}, 罪状, 出来事]
TrialPhaseManager     LLM が判事の判決を書く（押した文言が釈明として渡る。自由入力も通る）
   懲役 → 「はい」「嫌だ...」どちらも ImprisonmentStartManager(app, 年数, 罪状, 出来事)
   死刑 → 「嫌だ！」→ ExecutionPhaseManager →「あなたの処刑は当日中に執行された...」→ GameOverManager
ImprisonmentStartManager   「こうなってはもう、どうしようもない。」→「服役する」
ImprisonmentPhaseManager(app, 残り年数, 罪状, 出来事, 刑期)   1押し＝1年
   「1年を牢獄で過ごした...」、残りが0なら「釈放の時だ。」→「出る」
ImprisonmentEndManager(app, 刑期)
   「出口まで同行した看守が、あなたの足元にかつての所持品を投げてよこした。」「自由の身だ...」
```

| 項目 | 分かっていること |
| --- | --- |
| 釈明 | 裁判の画面では自由入力の行き先（`function_correspond_to_input`）が `TrialPhaseManager` で、送った文はボタンの文言と同じく `get_sentence` に渡り、判事へのリクエストに「'〈主人公〉'の釈明は'〈文〉'です」として載る（2026-10-05。`output_data\unknown\unknown\sentence_generator\N.json`）。画面にはそのことが出ない |
| 判事へのリクエストの欠け | リクエストの「人生ログの全体象」に、文ではなく `<scripts.characters.Character object at 0x…>`（人物の実体の表記）が入っている。人生の記録は判事に渡っていない（ゲームの不具合。プロフィールと特質は渡る）。検察へのリクエスト（`get_sentence_sought`）も同じ。`336_` が `context_manager.get_life_log_text` の文に置き換える |
| 判決 | 求刑は3回とも懲役15年。判決は3回のうち2回が死刑、1回が懲役15年（主人公の経歴「軍を脱走」を判事が重く見た）。判事へのプロンプトは、ふざけていれば「懲役300年」や「死刑」にし、反省していれば情状酌量してよいと指示している |
| 判決の型 | `sentence_generator` の型は `Verdict {statement: 文字列, sentence: PrisonSentence | DeathSentence}`。`PrisonSentence` は `{type: "imprisonment", years: 整数}` で、年数に下限が無い。`DeathSentence` は `{type: "death"}`。無罪の型は無い（2026-10-08。動いているゲームで判事へのリクエストを組ませ、送る直前で止めて型をコピーした）。懲役0年が返ると、ゲームは0年の服役に進む。`336_` は無罪の道を開いた回に限り、0年を無罪として扱う |
| 死刑 | 「嫌だ！」の画面で釈明を打ち込んでも処刑される。ゲームオーバーで `savedata.json` が消える |
| 1年の進み | `服役する` 1回で `elapse_days(365)` が1回、年齢 +1。段階ごとに `save_game` が1回（裁判の段階も） |
| 寿命 | 獄中死は `DieFromOldAgePrison`。語りのプロンプトは「60歳で寿命を迎えた」（自由の身は65歳）。実際の閾値は未計測 |
| 服役中 | 居場所は捕まった場所のまま。所持金・持ち物・装備は動かない（釈放の「かつての所持品」は文だけ）。同行者がいるときは未計測 |
| 釈放 | その土地の入口へ移り、その土地の手配度が平常（10）へ戻る。他の土地の手配度はそのまま（2026-10-05、-5 と -20 の土地が残った） |
| 年齢の独り言 | 服役中に「冒険者としてはもう高齢だ...」が混ざる（49歳） |
| 背景 | 服役中も居場所が動かないので、牢の外へ出てもゲームは背景を描き直さず、牢の画像が残る（2026-10-05、`336_` の脱獄の実機）。ゲーム自身の `change_background_image_to_current_location` を呼べば描き直る |
| 服役中の会話 | `ConversationStartManager(app, 人物の id)` を `process_choice` に渡せば、毎年の画面からでも会話になる。終えるとゲームは会話の前の画面（`buttons_backup`）を戻すので、毎年の画面に戻る（2026-10-05、`336_` の同房の囚人の実機） |
| 服役中の死刑 | 服役中に裁判は起きないので、牢に居る間に死刑の判決は出ない |

#### 役場（`administrative_office`）の選択肢（実測）

```text
Facility.choices = ['労働の募集をみる', '市民権の発行', '出る']
   ↓ ゲームがこれに『会話する』を足して並べる
app.buttons      = ['労働の募集をみる', '市民権の発行', '出る', '会話する']
```

##### 役場の労働（実測）

`247_probe_labor` の記録（2026-11-21、世界F。16ヵ月を満了、32ヵ月を1回で放棄）。

```text
労働の募集をみる  DisplayLongTermLaborChoice     get_labor_reward(app.highest_cleared_quest_difficulty) を1回呼ぶ
  16ヵ月(n) / 32ヵ月(n) / やめる   LaborChoiceManager(app, 4, 4 か 8, 1回の賃金)
する / やめとく                    LaborStartManager(app, 4, 回数, 1回の賃金)       「労働を開始した...」
働く / やめる                      LaborPhaseManager(app, 4, 残りの回数, 1回の賃金, 始めた日, ここまでの稼ぎ)
                                   LaborCancelManager(app, 始めた日)
```

| 項目 | 実測 |
| --- | --- |
| 賃金の基準 | `get_labor_reward` に渡るのは `app.highest_cleared_quest_difficulty`（89 で 514。76 超えは手元で難易度を延ばして測った値） |
| 「働く」1回 | `elapse_days(120)`、所持金に1回の賃金、`save_game` 1回。文は「4ヵ月を労働に費やす...」。LLM は呼ばない |
| 選択肢の額 | 16ヵ月は 1回の賃金 × 4 × 1.125、32ヵ月は × 8 × 1.25（514 で 2313 と 5140） |
| 実際に入る額 | 1回の賃金 × 回数だけ。満了の文も「務め終えた。2056円を稼いだ。この地に少し馴染んだ...」で、選択肢の額との差（割増）は入らない |
| 満了の後 | ボタンは「やった」（`JustSetButtonToNormalPhase`） |
| 放棄 | 「労働を放棄した...」。罰は無く、そこまでの賃金は残る |
| 人生の記録 | 主人公の `life_log` に `{"day_start": 始めた日, "day_end": 終えた日, "summarized_count": 0, "content": …}` を1件。満了は「〈労働の記録〉〈名前〉は長期労働を行い、給与を得た。」、放棄は「〈労働の記録〉〈名前〉は長期労働に従事したが、耐えかねて途中で夜逃げした。」 |
| 土地の滞在 | `area_history[土地]["residency"]["total_days"]` は進んだ日数ぶん増える |
| ボタンの文言 | 32ヵ月では途中から「働く...」「やめる！」に変わる |

`labor_choice_generator` / `labor_narration_generator` は、この流れの中では呼ばれなかった。

**年齢で変わる**（2026-11-21、主人公の年齢だけを書き換えて一覧を開き直した実測。`247_probe_labor`）。

| 年齢 | 役場の「働く」1回 | 裏の事務所の1期 |
| --- | --- | --- |
| 29 まで | 3ヵ月 | 3ヵ月 |
| 30〜34 | 4ヵ月 | 4ヵ月 |
| 35〜39 | 5ヵ月 | 5ヵ月 |
| 40〜44 | 6ヵ月 | 6ヵ月 |
| 45〜49 | 7ヵ月 | 7ヵ月 |
| 50〜54 | 8ヵ月 | 断る |
| 55 から | 断る | 断る |

- 回数（4回・8回、3期）と1回の賃金は年齢で変わらない。
  年を取るほど、同じ賃金に長い月日がかかる
- 断るときの文は「今の体力では、とても働けそうにない...」で、ボタンは「乞食をする」（`BeggingStartManager`）と「やめる」。
  体力（`physical_integrity`）と怪我（`body_parts`）は見ていない（満タン・怪我なしでも年齢だけで断った）
- 年齢を書き換えても `elapse_days` は寿命の場面を起こさなかった（71 歳で 400 日送っても何も起きない）。
  寿命の場面（`DieFromOldAgeManager` ほか）を起こすのは別の地点で、乞食から入る道（`DieFromOldAgeBegging`）がある
- 70 歳で 400 日送った後、6部位とも `injury` 9・`stage` `hurt` になっていた（9 は `intact` の範囲なので、段階はゲームが別の理由で付けた）。
  どの処理が付けたかは見ていない

- 手配を解く選択肢は MOD なしのゲームには無い（`336_` の役場で手配を解く（もと `309_`）と二重にならない）
- `出る` が `会話する` より前に来る。
  施設の選択肢は「操作 → 退出」の順とは限らないので、位置を文字列や並び順で決め打ちしない
- 宿屋だけ `出る` が先頭に来る。
  同じ記録で店は `売買する / 出る / 会話する`、鍛冶屋は `装備の強化 / 出る / 会話する`、役場は上のとおりだが、宿屋は `出る / 宿泊する(Nヵ月) / 会話する` になる。
  残っている宿屋の記録は5軒・全件がこの並び。
  MOD を1つも適用しない状態でも同じ（実機で確認。ゲームを入れ直しても同じ）ので、原因はゲームの側にある。
  `Facility.choices` を触っている MOD は1本も無く、画面を組むときに生まれる `PhaseSpec` は `DisplayVacationChoice` と `DisplayTalkChoice` の2つだけで `MovePhaseManager` は含まれない（出るは施設が元から持っている選択肢）。
  `315_vacation_custom` の宿泊期間を元の3ヵ月に戻しても変わらない（直接試した）
- セーブの `game_variables["buttons"]` を手で並べ替えると、その並びでロードされる（実際にやって確認）。
  ロードが終わった最初の描画は手で直した `宿泊する(1週間) / 出る / 会話する` で出た。
  ロードが選択肢を組み直さず保存されたものを戻すだけであること（§2.3）の裏取りになる。
  ただし直るのはその1画面だけで、一度出て入り直すと `出る` が先頭に戻る。
  並びを決めているのは施設に入る経路のほうで、そこは手で直せない。
  ゲームが `宿泊する` を先頭に組んだ記録は1件も無い
- 原因は `Facility.choices` の中身（`232_probe_facility_choices` で実測。起動2回）。
  `choices` は集合ではなく dict（挿入順）で、宿屋は `['出る']` の1つだけ。
  店は `['売買する', '出る']`、区画は繋がる施設の名前の並び。
  ゲームは `choices` の並びでボタンを組み、宿屋の `宿泊する`（期間の引数を持つ
  `DisplayVacationChoice(app, period_months)`。静的な `choices` に入っていない）をその後ろに足し、最後に `会話する` を足す。店の操作は `choices` の中に `出る` より前で入っているので先に出る。
  宿屋だけ操作が `choices` の外に居る。
  文字列のハッシュは無関係（`hash_randomization=1` で `出る` の枠が起動ごとに 0 → 3 と変わったのに並びは同じ）。
  並びが「入れ替わった」記録は無い。
  残っているログの最初の宿屋（main_025）から `出る` が先頭で、ゲームの版の差分（上の表。023 → 025）にも施設の選択肢に触るものは無い。
  `宿泊する` が先頭に出るのは、MOD が建てた宿（`331_` の自分の宿。`choices` が空でゲームの `出る` が出ない。`quest_flow.log` に 239 画面）と、セーブの `buttons` を手で並べ替えた直後の1画面だけ。
  描く直前に並べ直すのが `135_fix_inn_button_order`（`出る` より前に `宿泊する` が無いときだけ動かす）
- 会話を挟むと抜けた後に施設の選択肢が組み直されるので、足した自前のボタンは組み直しのたびに入れ直す必要がある

#### 裏の事務所の選択肢（実測）

`232_probe_facility_choices` の記録。

| 選択肢 | spec |
| --- | --- |
| 裏の依頼掲示板 | `NotImplementedManager`（公式の未実装の枠） |
| 闇労働の募集をみる | `DisplayIllegalLaborChoice`（実装済み。中身は未計測） |
| 情報屋 | `NotImplementedManager` |
| 出る / 会話する | `MovePhaseManager` / `DisplayTalkChoice` |

- 「裏の依頼掲示板」の枠は、`336_crime_overhaul` が公式の未実装のあいだだけ裏の仕事の入口に使う
- 選択肢が左の4つに収まらないので、右の欄が開く

#### 衛兵の抽選（施設に着いたとき）

ゲームは施設へ移る処理（`MovePhaseManager.move_phase`）の中で、その土地の手配度を見て衛兵を抽選する。
当たると、着いた施設の選択肢の代わりに「大人しく捕まる」「抵抗する！」が並ぶ（上の「逮捕・裁判・服役」）。

- 施設の種類は見ない。裏の事務所に入った回にも衛兵が出た（2026-10-04、`232_` の記録 `out\facility_choices.log`。
  `type=underworld_office` の行の選択肢が「大人しく捕まる／抵抗する！」になっている）
- exe の定数で `move_phase` の塊に `lawfulness`・`0.333333`・「あぁ！衛兵に見つかってしまった！周りを取り囲まれる...」・`<出来事>`・「大人しく捕まる」「抵抗する！」が並ぶ。
  手配されていれば3回に1回ほどとみられる。
  境目の値（0 未満か）は測っていない
- 情景描写（`narrator`）は同じ `move_phase` の中で呼ばれるが、そのリクエストに手配度は載らない
- マネージャは `MovePhaseManager(app, connected_node_id, facility_move_to_id, area_id)` で組まれ（`205_` の記録）、定数にも同じ名前が並ぶ（属性として持つとみられる）。
  `336_` の「裏の事務所には衛兵と追手が来ない」はこの属性で行き先を読み、移動の処理の間だけ手配度を平常に見せる（窓口 `arrivals` の `enter` / `leave`。TECH.md §3.3.21）
- `336_` の追手（もと `316_`）も、施設に着いたとき・土地に着いたとき・日数が進んだときに抽選し、施設の種類は見ない。
  裏の事務所の中では、決まった追手を出るまで控える

#### 衛兵との戦闘（`enemy_type='guard'`。全段階を実測）

手配された土地でゲーム自身の衛兵を出し、`220_probe_bounty_hunter` で全段階を記録した（VERIFICATION_LOG.md §2.51）。

```text
BattleStartManager(app, enemy_type='guard', enemy_content=None)
  .execute -> .start_battle -> sb_1 -> create_guard_enemies      (instantale.py:6895)
      guard_npc_generator(area, world, 20)              -> EnemyData 1件
      generate_enemy_instance_from_quest_dict(
          {'type': 'normal', 'data': ...},
          base_image, pixelated_image, pos_prompt, neg_prompt, 20)   × 3体
        get_enemy_exp_lvl('normal', 20)                 -> 21
        get_enemy_attributes_base_point('normal', 20)   -> 11.37
  -> app.current_enemy_dict = {'衛兵1': …, '衛兵2': …, '衛兵3': …}（レベル21、HP 228〜248）
  -> BattleEndManager.end_phase -> guard_battle_summarizer(area, world, player, combat_log)
```

| 項目 | 分かっていること |
| --- | --- |
| `enemy_type` | 衛兵の経路では `'guard'`。依頼中の戦闘（ボス戦を含む）は `'in_quest'`、闘技場は `'colosseum'`（§2.11 の戦闘BGM の表） |
| `enemy_content` | 衛兵の経路では `None`。中身はマネージャ側が作る |
| 難易度 | 数値1つ。敵のレベルも能力値もこれ1つから決まる（`get_enemy_*` の第2引数） |
| `enemy_tier` | `'normal'`（`get_enemy_*` の第1引数） |
| 敵の数 | 3体。`get_enemy_count_in_quest` はこの経路では呼ばれない |
| 敵の名前 | `衛兵`。`EnemyData` に名前の項目は無く、マネージャ側が付けている |
| 敵の返り方 | `generate_enemy_instance_from_quest_dict` は `None` を返す。敵は `app.current_enemy_dict` に入る |

`guard_npc_generator` が返す `EnemyData`（`output_data/…/guard_npc_generator/` にも残る）:

| 項目 | 実値 |
| --- | --- |
| `description` | その衛兵の説明文（日本語。数百文字） |
| `look` | `category`（`monster` / `human_female` / `human_male`）と `image_generation_prompt`（英語の語の配列） |
| `race` | 自由文字列（`Human`） |
| `size` | `tiny` / `small` / `medium` / `large` / `huge` |
| `archetype` | `balanced` 固定（`const`） |

- 難易度の出所は未特定。
  実測は `20` で、そのときプレイヤーはレベル 60、その土地の手配度は `-10`。
  どちらとも一致しないので、プレイヤーにも手配度にも連動していない（残る候補は土地の平均難易度）
- 難易度と敵の対応は実測2点（`316_` が 75 を渡した回を含む。VERIFICATION_LOG.md §2.52）

  | 難易度 | レベル | 能力値の基準点 | 敵の数 | HP |
  | --- | --- | --- | --- | --- |
  | 20 | 21 | 11.37 | 3 | 228〜248 |
  | 75 | 76 | 12.62 | 3 | 776〜908 |

  レベルは難易度+1、敵の数は難易度で動かない。
  基準点はほとんど動かず、強さの差はレベルと HP の側から来ている
- 闘技場から逃げても、その土地の手配度が 10 下がる（`334_colosseum_custom` の実機。自分で `逃げる` を押した1回で 0 → -10。逃走5回で 45 → -5 とも合う）。
  逃走の終わり方は衛兵戦と同じ `BattleEndManager.end_phase` で、締めの要約も `guard_battle_summarizer` で呼ばれる。
  逃走1回で -10・闘技場で勝つと +5 は、別の区切りでも合った（10 から逃走2回と勝ち2回で 0）。
  下がるのは終わり方（`BattleEndManager.execute` / `end_phase`）が済んだ後。その後の最初の画面が整った合図（`refresh_choice_buttons`）の時点では下がっている（負けて逃走扱いで切り上げた回の実測。衛兵戦で `316_` が下がった値を拾う時機と同じ）
- 衛兵と戦うと、その土地の手配度が 10 下がる。
  手配の有無に関わらず一律で、手配されていない土地（平常10）でも `0` になる（実測2回。`-10` → `-20` と `10` → `0`）
- 外から難易度を差し替えられる（`316_bounty_hunter` が実機で成立）。
  `guard_npc_generator` の第3引数と `generate_enemy_instance_from_quest_dict` の最後の引数の両方を差し替えれば、姿と説明も敵の実体も差し替え後の値で作られる
- 敵の名前は後から付け替えられる。
  `start_battle` が返った直後に `current_enemy_dict` のキーと `Character.name` を書き換えても、戦闘は最後まで通る（実測2回。辞書は作り直さず中身だけ入れ替えた場合）
- MOD からこの戦闘を起こすなら、作る処理を自作せずに `BattleStartManager(app, 'guard', None)` を組んで `execute` を呼べばよい。
  強さを変えたいときは、上の2箇所（どちらも `create_guard_enemies` の中から呼ばれる）に渡る難易度を差し替える

#### 特定の人物との戦闘（`enemy_type='specific'`）

`339_town_factions` の刺客で実測した（2026-10-21。VERIFICATION.md §3.98「勢力の刺客」）。

```text
BattleStartManager(app, 'specific', [<人物の id>])     # 自由行動で特定の相手と戦うときのゲーム自身の形（220_ の記録）
```

- 敵はその人物そのもの（`world.characters` の `Character`）。
  戦闘の途中のセーブを読み直すと、敵は `current_enemy_data`（名前の鍵）から組まれた別の `Character` になり、`id` は None。
  戦闘で HP が 0 を割ったまま残る（`-7550/680` を実測）
- 会話を閉じてから MOD が起こすと、終わり方は依頼の外の戦闘として `BattleEndManager`（`won` / `escaped`）になり、締めは `guard_battle_summarizer`。そのリクエストの system は「プレイヤーキャラはこのエリアで犯罪者として指名手配されている。
  先ほど衛兵に発見されて戦闘が始まり、そして終了した。」で固定されていて、相手が誰でも衛兵との戦闘として語る
- 手配度は衛兵との戦闘と同じく、勝っても逃げても 10 下がる（実測。勝ち 10 → 0、逃げ -10 → -20）
- 会話の発言から自由行動の GM が始めた戦闘（`FreeInputStart` の中）は `BattleEndInFreeAction` で終わり、勝ち負けを示す `end_type` が無い。
  手配度は締めの要約の `lawfulness_loss` 次第（実測1回で 0）。
  主人公が逃げても、残った仲間が戦い続けて相手を倒した
- 勝っても相手は死なない（`config['is_dead']` は立たない）。
  会話から入った戦闘の後、同じ相手を会話で雇えた（2026-10-06 の `239_` の記録）。
  退場させるなら MOD が `is_dead` を立てる（§2.22）

### 2.21 自由生成施設のシーン記述エンジン（`scripts.free_facility`）

main_023 で入ったイベント記述用の実行エンジン。
JSON のステップ列を解釈してシーンを走らせる。
プログラムはセーブの中にあり、MOD から書き換えられる。

```python
world_dict["free_facility_programs"]     # {program_id: プログラム(dict)}
world_dict["free_facility_enabled"]      # 世界生成時のオプション
```

#### 2.21.1 施設との結び付き

ゲーム自身がエンジンを起こすのは `facility_type == 'free'` の施設（実測した世界には集落ごとに1つ、計3つ）。

> ただしエンジン自身は施設の種類を見ていない。
> MOD から `FreeFacilityManager(app, program_id)` を組んで `process_choice` に渡せば、
> 宿屋でもギルドでも同じように走る（実機で確認）。
> 「`free` 施設が3つしか無い」ことは制約にならない。

```python
facility.facility_type = 'free'
facility.choices       = {'利用する': …, '出る': …}   # dict（挿入順）。集合ではない（`232_` で実測）
facility.config = {"level_of_detail": 0, "concept": "…",
                   "program_id": "free_10",              # = "free_" + facility.id
                   "free_flags": {"visited_fire": 1}}    # ← フラグの実体はここ
```

`FreeFacilityManager(app, program_id, resume=None, vars=None)` が実行する。
選択肢を1つ押すたびに入り直す形で、再開位置と会話の蓄積を引数で渡す。

`FreeFacilityManager` は `__main__` ではなく `scripts.free_facility` にある（`getattr(__main__, ...)` では引けない。§2.5 と同じ注意点）。

#### 2.21.2 ステップと効果

`STEP_TYPES` は18種。
`lint_program(program)` がゲーム自身の検証器として露出しているので、実機へ入れる前にプログラムの正しさを確かめられる（戻り値は指摘の `list`。空なら合格）。

| 分類 | ステップ |
| --- | --- |
| 制御 | `label` / `goto` / `if` / `end` / `random` / `calc` / `var_set` |
| 表示と入力 | `text` / `choice` / `input` |
| 状態 | `flag_set` / `flag_get` / `memory` / `history_clear` |
| 外部 | `llm` / `effect` / `elapse` / `call_phase` |

`effect` は9種（`gold_add` / `item_add` / `exp_add` / `status_add` / `heal` / `wait` / `show_character_image` / `play_sound` / `remove_character_image`）。
金・アイテム・経験値はここから渡せる。

`call_phase` で渡せる先は5つで、`get_phase_class` は全部 `__main__.X` に解決する:
`BattleStartManager` / `DisplayQuestChoice` / `DisplayTrainingChoice` / `DisplayVacationChoice` / `ShoppingStartManagerRemake`。

`llm` ステップは2形で、判断と描写が分けてある（`output.mode` が `"text"` か `"choice"`。後者は「LLM が状況を判断して1つ選び、プログラムがその先へ飛ぶ」）。
仕様書（`_DSL_SPEC`）は使い分けまで明記している:

> llm choice mode expresses the judgment of the NPC or the world. Decisions that
> belong to the player (consent, purchases, accepting a price) must be a player
> "choice" step instead.

`memory` は訪問の要約をプレイヤーのライフログと目撃者の記憶に入れる。

#### 2.21.3 フラグは施設ローカル。世界規模の状態は持てない

条件が読めるソースは3つしかない（`{"type":"if","cond":{"source":"var"|"flag"|"player", ...}}`）:

- `flag` … `facility.config['free_flags']`。
  その施設だけ。
  来訪をまたいで残る
- `var` … その訪問の中だけ
- `player` … `gold` と `age` のみ

`_flag_store(scope)` は scope 引数を取るが、実測で観測できたのは `'facility'` だけで、生成側のスキーマにもスコープを選ぶ項目が無い。

したがって施設をまたぐ話は DSL だけでは書けない。
跨ぎたい MOD は状態を自分で持ち、渡すプログラムをその都度組む。

| 渡し方 | 痕跡 |
| --- | --- |
| `world_dict['free_facility_programs']` に足す | セーブに残る。MOD を外しても id が残る |
| `_lookup_program` をフックして自前のものを返す | 何も残らない（こちらを使う） |

```python
@ctx.wrap("scripts.free_facility:FreeFacilityManager._lookup_program")
def lookup_program(orig, self, *args, **kwargs):
    if getattr(self, "program_id", None) == MY_ID:    # 完全一致のみ
        return build_program_for_now()               # その時点の状態で組む
    return orig(self, *args, **kwargs)               # free_* はそのまま元の関数を呼ぶ
```

この形にすると `flag_set` を使う理由も無くなる（分岐の前提は MOD が組むプログラムに埋め込めばよく、DSL 側は `var` で足りる）。
`flag_set` は施設の `config` に書かれてセーブに残るので、使わずに済むなら使わない（実測: `free_flags` を持たない宿屋にも `free_flags` が新設された）。

#### 2.21.4 上限と禁止事項

| | |
| --- | --- |
| `MAX_STEPS_PER_EXECUTE` | 300 |
| LLM 呼び出し | 既定 20、生成物は 12。1本 2〜6 ステップが指針 |
| プログラムの大きさ | 15〜45 ステップ |
| `SESSION_MAX_CHARS` / `_ENTRIES` | 4000 / 40 |
| `elapse` | 訓練・長逗留の概念にのみ。1経路1回、units 1〜2 |
| `item_add` / `status_add` | 1回の来訪で最大2つ / 1回2つまで |
| 禁止 | 賭博をテーマにした施設、性的な内容 |

金額は直に書かない。
`prices` / `payouts` に名前付きで宣言し、`{price.X}` `{payout.X}` で参照する（エンジンがその土地の相場で解決する）。
「金を取って文を出すだけ」の活動は `lint_program` が defect として弾く。

### 2.22 NPC の退場は `config['is_dead']`

`Character.config` の中にある（セーブされる33項目のうち `config` の下。トップレベルには無い）:

```python
character.config = {"level_of_detail": 2, "is_player": False,
                    "is_dead": True, "difficulty_level": 4}
```

フラグが立っても、施設の名簿からは外れない。
世界の全 NPC 35人を走査して、`is_dead=True` の1人が `roster x1` のまま残っていることを確認した（`referenced by nothing: 0`）。
にもかかわらずゲーム内では会話と呼び出しのどちらにも出てこない。

> 名簿からは外さない。読む側がフラグを見て飛ばしている。

参照が切れないので何も壊れず、`False` に戻せば復帰する。
NPC を退場させたい MOD は `move_npc_to_facility` で移送する必要が無い。

ただし施設の主には使えない（`Facility.owner` に載っている NPC を消すとその店に話せる相手が居なくなる）。
実測した世界では 35人中24人が主で、自由に使えるのは11人だった。

`state` は死亡とは無関係（全員 `''`）。
HP は `current_hp` / `max_hp` / `original_max_hp` で、`physical_integrity`（§2.19）とは別物。

### 2.23 NPC を作る（`save_data_dict['npcs']` に書いてから組む）

```python
from instantale_modloader import npcs

npc_id = npcs.make_npc(app, fields, area_id, facility_id, write=write)   # 作れなければ None
```

`make_npc` の処理は次の順（TECH.md §3.2.3。手で組まない）:

1. `ids.claim(app, "npc")` でカウンタ（`index['npc']`）から採番し、カウンタを進める
2. `NEW_NPC_TEMPLATE`（下の33項目を正しい順で持つテンプレート）に `fields` を上書きする
3. 生データを `save_data_dict['npcs']`（★ ここが本体）と `world_dict['npcs']` の両方へ書く
4. `World.generate_character(id, データ)` で実行時の `Character` を組む
5. `move_npc_to_facility` で施設に置く。
   途中で落ちたら書いた分を取り消す

> 採番は `index['npc']` で決まる。実在する id の最大値ではない。
> ゲームが新しい町を生成するとき、店主・ギルド員の id は `index['npc']` から
> 連番で振られ、既に同じ id の NPC が居ても上書きする。
> MOD が `max + 1` だけで採るとカウンタが進まず、次の町の生成でゲームが
> 同じ番号を使う。ある世界の街（area 2）では店主 50〜57 の
> 生データが `local/` の MOD が作った登場人物に差し替わり、
> `world_data.json` 側にだけ正しい店主が残った（
> VERIFICATION_LOG.md §2.77）。ローダの `ids.claim`（TECH.md §3.2.3）が
> カウンタを読んで進める。MOD は id を自分で決めない。

| 関数 | 役割 |
| --- | --- |
| `World.generate_character(id, value)` | 作る側ではない。`save_data_dict['npcs'][id]` を id で引いて `Character` を組む。無い id は `KeyError` |
| `save_area_json:generate_npc(...)` | 呼んでも何も作られない（返るのは `world_dict` そのもの） |
| `scripts.characters:Character(...)` | コンストラクタが完全なシグネチャで露出。最後の手段として直に組める |

> 生データの置き場所は1つではない。
> `app.world_dict['npcs']` と `app.save_data_dict['npcs']` は別の辞書で件数も違う。
> `generate_character` が読むのは後者。
> ロードのときは、`load_game_new` が返った後のフレームでも、これで街の人物を1人ずつ組み直す（呼び出し元は Clock に登録した lambda ← `post_idle`。2026-12-17 の実機）。
> ロードの直後に `Character` へ直に書いた値（`.location` など）は、組み直された人物には残らない。
> 既存の character id がキーになっている辞書を全部探して全部に書く。
>
> 採番も決め打たない。
> ゲームは遊んでいる最中にも NPC を作る（新しい町の生成で10体が一度に増えた）。
> その番号は `index['npc']` から来る（上の枠）。

生成した NPC は HP・スキル・装備・立ち絵のいずれも空でよい（ゲームが会話の直前に `ensure_npc_detail_generated` で埋める）。

> 埋まるのは会話の直前だけで、戦闘はそこを通らない。
> スキルが空のまま敵ターンを迎えると空の `Literal[]` が組まれて落ち
> （VERIFICATION_LOG.md §2.40）、`image_src` が `None` のままだと
> `StringProperty` への代入で落ちる（同 §2.42）。
> 実測で落ちた相手は `make_npc` で作った詳細生成前の NPC（開発中の MOD が作った容疑者の1件）で、
> MOD が作っていない住人が落ちた記録は無い（会話の直前に埋まる）。
> 本体が空の値を検査していない箇所を直すなら VERIFICATION.md §3.6 の1位と2位（どちらも未着手）で、
> 作る側は先に会話を通させるか `skills` と `image_src` を持たせる。

> 空でよいのは値で、キーは要る。
> `ability_scores` は6つのキー（strength / dexterity / constitution /
> intelligence / wisdom / charisma）が無いと `generate_character` が
> `KeyError: 'constitution'` で落ち、直組みの `Character(...)` も
> `original_ability_scores` を添字で読んで落ちる
> （実機。VERIFICATION_LOG.md §2.72）。値は null でよい。
>
> 生成直後（`level_of_detail=1`）の実物（実セーブの id 41、難易度48）は、
> ほかに experience_level（整数。難易度48 → 51）・age（実セーブの全NPCが
> 20 の定数）・current_area / current_location（置いた先の id）・
> 関係値（affinity 0・`警戒心がある`・`初対面`）が入っていて、
> speech_style は null。
> テンプレートはローダの `npcs.NEW_NPC_TEMPLATE`（TECH.md §3.2.3）。

> 名前は `generate_character` の前に決まっている。
> 生データを先に書く順序なので、`Character` を組んだ後に `self.name` だけ直しても
> `npcs` には古い名前が残り、次の保存で戻ってくる。
> 名前を直す MOD は id をキーに持つ辞書を全部書き換える（`120_`）。

#### 項目の並び順は、揃えるだけでなくこの順でなければならない

セーブは辞書をそのまま JSON に書き出すので、書いた順がファイルの行順になる。
セーブエディタは項目を上から順に並べて見せる。
順番が変わると、項目は全部揃っているのに表示が崩れる。

| # | 項目 | | # | 項目 | | # | 項目 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `name` | | 12 | `experience_point` | | 23 | `look` |
| 2 | `id` | | 13 | `original_max_hp` | | 24 | `memory` |
| 3 | `category` | | 14 | `max_hp` | | 25 | `life_log` |
| 4 | `profile` | | 15 | `current_hp` | | 26 | `current_log` |
| 5 | `personality` | | 16 | `age` | | 27 | `relationship` |
| 6 | `look_description` | | 17 | `skills` | | 28 | `initial_location` |
| 7 | `speech_style` | | 18 | `equipments` | | 29 | `config` |
| 8 | `job` | | 19 | `weakness` | | 30 | `current_area` |
| 9 | `state` | | 20 | `location` | | 31 | `current_location` |
| 10 | `ability_scores` | | 21 | `inventory` | | 32 | `knowledge` |
| 11 | `experience_level` | | 22 | `image_src` | | 33 | `display_position_in_battle` |

後ろの4つ（30〜33）は遊び始めてから増える（プリセットの `world_data` は29項目、`savedata` になると33項目）。
`knowledge` はリスト（`[]`）で、辞書ではない。

> 守り方は「全項目を持ったテンプレートを先に作り、上書きだけする」。
> `dict.update` は既にあるキーの位置を動かさないので、
> テンプレートが33項目を漏らさず持っている限り並びは保たれる。
> 1つでも欠けていると、その項目だけが末尾に足されて並びが壊れる。
> 項目を足すときは表の正しい位置へ差し込む。末尾に足さない。

> セーブに残さない方式はローダの `modnpc`（TECH.md §5.7）。
> `mod:` 接頭辞の文字列 id で `Character` を直に組み、保存の直前に名簿から外す。
> 生データを書かないので `generate_character` も採番のカウンタも通らず、
> ゲームが id で引く場所（`npcs` / `party` / ボタンの引数 / 敵の辞書）には残らない。
> ほかの住人の記憶に名前は残り、それは消さない（TECH.md §5.7）。
> 同じ仕組みで正規 NPC の属性に被せることもできる。
> 実機で会話の一巡と保存の非漏洩まで通した（VERIFICATION.md §3.59）。
>
> そこで分かったゲーム側の事実:
> 保存は `world.characters` を走査する（文字列 id の `Character` を残すと
> `save_game` が `AttributeError: 'NoneType' object has no attribute 'id'` で落ちる。
> 保存は別スレッドなので、その間だけ名簿から外すとゲーム自身の id 引きが `KeyError` になる）。
> 「会話する」の一覧は `DisplayTalkChoice.update_button_display` が
> `world.characters.items()` を走査して、各人物の `.location` を今の施設と突き合わせて組む
> （読まれる側にマークを付けて実測。`Facility.characters` は主を引くのに読むだけで、
> 載せても一覧には出ない）。直に組んだ `Character` を一覧に出すなら
> `.location` に実行時の `Facility` を入れる（`modnpc.place` がそうする）。
> `ConversationStartManager` の第一声は `context_manager.get_life_log_text` が
> `life_log` / `current_log` / `memory` / `knowledges` を走査するので、
> `Character(...)` を直に組むならリストと辞書で渡す（None だと `TypeError`）。
> 会話の直前の詳細生成は `config['level_of_detail']` が 1 のときだけ走り
> （2 だと「埋まっている」とみなす。一覧を組むときも `config` を読む）、
> 入口は `ConversationStartManager.generate_npc_detail_and_ready`（別スレッド）→
> `InstantaleApp.generate_npc_detail(character_instance)`。`ensure_npc_detail_generated` は通らない。
> LLM の答え（`speech_style` / `archetype` / `skills`）を `save_data_dict['npcs'][id]` へ書くので、
> 生データの無い id では `KeyError` でそのスレッドが止まり、画面が待ちのまま止まる（プロセスは生きている）。
> 生データが在れば `skills`（`通常攻撃` / `逃げる`）・HP・立ち絵（`fullbody` / `face`）を埋めて
> `level_of_detail` を 2 にする（`modnpc` のコピーで実測）。
>
> 仲間は生データが在ることが前提（実セーブで確認）。
> `game_variables.party` の id は `npcs` のキーを指し、その人物は
> `areas/<エリア>/adventurer_npcs` にも載る。
> 生データを持たない人物を `party` に入れると、ロードのときに組み立てられない。
> `load_game_new` を直に呼ぶと LLM の用意（`AIManager(app, config).set_ai_models()`）を
> 飛ばし、`llm_manager.send_request*` が None のまま `conversation_starter` が落ちる。

### 2.24 会話中の NPC に知識を持たせる

```python
llm_manager:conversation_starter(messages, ...)          # 第一声
llm_manager:conversation_facilitator(..., retrieved_knowledge, job_knowledge='')
llm_manager:conversation_facilitator_after_retrieval(..., retrieved_knowledge)
```

- 第一声だけ変えたいなら `conversation_starter` に渡す messages のコピーを差し替える（`300_` の手法）
- 自由入力で尋ねたときにも効かせたいなら `retrieved_knowledge` に足す
- 相手が応じられる要求は、返答の種類 `response_list`（`conversation_facilitator` も `_after_retrieval` も8番目）と、その説明の文 `response_prompt_instruction`（10番目と9番目。プロンプトの【返答の要素】にそのまま載る）で決まる。
  どちらも相手の施設の種類で決め打ちになっている。

  - 店の主: `["casual_response", "selling_response"]` と「売買の提案の場合: selling_responseとして返答を記述。」
  - 鍛冶屋の主: `upgrade_response`（装備の強化）
  - 宿屋の主: 宿泊の値段の説明だけ（種類は `casual_response` のみ）
  - 診療所の主: 売買と `treat_response`

  載っていない要求は「それ以外のあらゆる要求や取引: casual_response」にフォールバックする。
  そのため宿屋と鍛冶屋の主は、売買を頼まれても「ここは買い物をする店ではない」と答えた（2026-10-29、`213_` の記録と output_data）。
  `340_` が主との会話の間だけ両方に売買を足す（VERIFICATION §3.114）

> 差し込む条件は「誰と話しているか」で決めること。
> `character_instance`（両者とも引数の4番目）から id を引いて突き合わせる。
> MOD が用意したボタン経由かどうかで判定すると、
> 普通に「会話する」で話しかけたときに何も起きない（実機で発生した）。
> 引数の位置は版で動きうるので、キーワードを先に見て、無ければ位置で拾う。

会話の履歴・記憶はゲーム自身が持っているので、差し込んだ知識はその会話の要約として記憶に残る（同じ相手が前の話を引きずる）。
1回きりにしたいなら、差し込む条件の側で絞る。

> `conversation_starter` / `conversation_facilitator` /
> `..._after_retrieval` の3つは、いま居る土地の `area_residency` と
> `area_achievements`（§2.20）を引数で直接受け取っている（`targets.txt` の実シグネチャ。
> `*_in_quest` の2つには無い）。
> 成した事の元の文章はプロンプトへ載っている（確定）。
> Epic 版 `output_data\` 19,415件の突き合わせで、
> system メッセージの【プレイヤーキャラの情報】に「この土地での活躍: [...]」の形で
> 毎回描画されていた（計3,119件: `conversation_facilitator` 1,969 /
> `conversation_starter` 924 / `conversation_join_message` 114 /
> `conversation_recruitment_response` 76 / `conversation_facilitator_after_retrieval` 19 /
> `shopping_negotiator` 17）。named 引数の側は常に None（§2.20）。
> だから知識を差し込む MOD が同じ素材を言い換えて足すと二重になる（`317_` はこの理由で、
> 編纂の結果だけを注入している）。
> 載っていても言及はされない。
> 討伐系の活躍ブロック入り会話775件で、応答が功績の語句を自発的に使った回は 0/775
> （プレイヤーが先に口にした回も 0。言い換えは拾えないので参考値）。
> `321_area_chronicle` はこの実測を根拠に、
> `Area.descriptions` の原文を書き直している。

### 2.25 会話の記憶の実体（`current_log` / `relationship` / `conversation_resolver`）

**書く側。**
会話の終了時に `conversation_resolver` が回り、NPC に書くのは2箇所:

- `current_log`（リスト）… 会話1回ぶんの要約が追記される。
  2件目の要約は1件目の全文を含んだ累積形だった
  ＝ 会話を重ねるほど `current_log` が同じ文を二重三重に持つ
- `relationship`（dict）… `{"player": {affinity, affinity_text[], relationship[], conversation_count}}`
  実行時の `Character` でもセーブの素データでも同じ形。
  好感度（`affinity`）の読み書きはローダの `npcs.affinity_value` / `affinity_of` / `set_affinity` を通す

> 要約は必ずしも走らない。
> 呼び出し元は `ConversationEndManager.execute → finish_conversation →
> resolve_conversation → llm_manager:conversation_resolver` の1本だけ（別スレッド）。
> 「会話を終了する」の spec を通らない抜け方では、どれも要約が走らない。
> 実測した不発は2件（会話の途中で行動処理へ進んだ後にセッションが終わった回と、
> 会話を閉じないままタイトル/別セーブのロードへ抜けた回）。
> 会話の記憶を使う MOD はこの前提で設計すること
> （`311_` の抽出のように、ターンごとに動く処理がこの取りこぼしの保険になる）。

`current_log` は一時置き場。
日が変わると中身が `life_log` の1エントリ（`{day_start, day_end, summarized_count, content}`）へ移り、`current_log` は空になる。
`content` は `current_log` のリストをそのまま `str()` した文字列。
移った後も `life_log` として毎回全文プロンプトに載るので、「前の話を引きずる」経路は途切れない。

`life_log` は際限なくは伸びない。
ゲームの `life_log_summarizer` が古い範囲を「200文字程度」の1エントリにまとめ直し、まとめたエントリは `summarized_count` が 1→2→3 と上がる。
リクエストには人物のプロフィール・特質と「人生ログの全体象」（`{"460日前-416日前": 文, …}` の dict）が載り、出力は `{"summary": str}`。
まとめが走る契機は測っていない。
`〈生活の記憶〉…休暇をとり` のような短いエントリはまとめから外れて残ることが多い。

> 7月から3か月半遊んだ世界のセーブ 98 個を読むと、最大はいつも主人公で、8月以降は 5,000〜9,500字の間を上下した（一度のまとめで 43件 9,385字 → 33件 6,772字）。
> NPC の最大は 3,880字。
> その世界のローカルのリクエスト 120 件で最大は `master_ai_facilitator` の 18,773字 = 10,049 トークン（出力 238 を足して 10,287）、会話（`conversation_facilitator`）は 6,406。
> コンテキスト長 16,384 を超えたものは無い。

> 要約が薄い原因は移送ではない（移送は `str()` したコピーで、内容は減らない）。
> `resolver` の出力量が会話の長さにほとんど依らず一定だから。
> 実測で 3ターン→116字 / 5ターン→185字 / 8ターン（5,597字まで育った会話）→118字。
> 長く濃い会話ほど捨てられる割合が大きい。
> 日付変更のあとに「内容が大分落ちている」と感じるのは、
> 薄い要約が初めて永続側に現れるのがそこだからで、劣化はもう起きた後である。
> 書き直しのたびに固定の短さへ圧縮されるので、この経路の情報は単調に減る。

`resolver` のプロンプトに文字数の上限は無い（出力スキーマは `{"summary": str}` の1欄だけ）。
短さの原因は、「一切情報を損なわない」と「簡潔に」が同じ文で衝突していて、モデルが後者を選ぶこと。
加えて指示が求めているのは「どこで誰と誰がどういう会話をしたか」＝会話の流れなので、確定した数値や条件は流れに乗ったものしか残らない。

> 上限が無いので、`111_` の置換ルール1行で言い回しを変えられる。
> ただし要約が伸びた分は毎回全文載るので、伸ばす前に下の重複の掃除で枠を空ける。

ゲーム側の記憶は重複を抱えたまま膨らむ（実測2種）:

- `current_log` の累積形がまとめられずに `life_log` へ移るので、1エントリの中に同一要約の5連コピーを含む実例があった（3エントリ計911字が毎回全文載る）
- `master_ai_facilitator_from_conversation` のプロンプト（実測 6,200〜8,100字）は NPC のプロフィール行と性格行を4回ずつ、感情行を2回含む（行単位の完全一致で損262字）。
  この経路は会話5関数を通らないため `311_` の注入も届かない

> 5連コピーは上の長く遊んだ世界の 98 個のセーブには無かった（エントリを要約の区切りで切った完全一致で数えた）。
> 重複の掃除は、要約を伸ばすときの枠作りとしては今も有効だが、コンテキスト長の超過を防ぐ目的では要らない。

`memory` は5キーの dict（`life_log` / `memory_archive` / `session_log` / `prior_area_summary` / `brief_summary`）だが、会話2回の間ずっと動かなかった（更新契機は未実測）。
`knowledge` も None のまま。

**読む側。**
`send_request*` 境界での含有照合の結果、`profile` / `personality` / `current_log` / `relationship`（`affinity_text` の文）が毎回・全文プロンプトに載る。
§2.24 の「同じ相手が前の話を引きずる」の実経路は `current_log` で、retrieval を待たず第一声から載る。

> `311_` と併用したときの帰結。
> 同じ会話の事実が (a) `current_log` の要約 (b) `311_` の注入プロフィール (c) `about_player` の
> 3箇所で同一プロンプトに並ぶ（実測: 2回目の会話はプレイヤー入力11字に対して開始時点で2,206字）。
> 3者は言い換えの関係で行単位の完全一致は無いため `102_` の隣接重複除去では取り除けない。

会話系5関数の先頭4引数の並びは共通で、5番目以降は関数ごとに違う。
5番目以降を読む MOD は位置を決め打ちしないこと。

#### 2.25.1 プレイヤーへの感情の文（`affinity_text`）は2本立て

`relationship["player"]["affinity_text"]` は文字列のことも文の配列のこともある（実セーブで両方あった。103人の世界で str 57 / list 46。`323_` の `affinity_of`）。
配列のときは先頭が好感度の段階の文、2つ目以降が魅力の段階の文。
魅力には文が付かない帯がある（下の表）ので、2つ揃うとは限らない。
決めているのは次の関数1つ:
`scripts.functions:document_emotion_scores_new(affinity, player_charisma)`。

| 位置 | 何の段階か | 材料 |
| --- | --- | --- |
| 0 | 好感度 | `affinity`（その NPC がプレイヤーに対して持っている値） |
| 1 | 見た目の魅力 | `player_charisma`（プレイヤーの能力値。§2.17） |

段階の文言は exe の定数表から読み出せる（Nuitka はコードを機械語にするが文字列定数はそのまま並んでいる。ja / en / zh-Hant の3言語ぶん）。
並び順と閾値はそこからは確定しない（同じ数値の定数は1つにまとめられる）ので、順番だけを載せる:

- 好感度は13段階。
  悪いほうから 深く憎悪している / 憎悪している / 強い嫌悪感を抱いている / 嫌悪している / 多少嫌悪している / **警戒心がある** / 好きでも嫌いでもない / 嫌いではない / 興味がある / 多少の好意がある / 仲間だと感じている / 盟友だと思っている / 家族同然に感じている
- 魅力は低いほうから ひどく醜く思っている / あまり好みではない / 魅力を感じている / 強い魅力を感じている / **耐え難いほど魅力的に見えている**

太字が `affinity` 0（＝初対面）の段階。

閾値は実機で総当たりして確定した（`125_` が起動のたびにゲームの関数を呼んで読み直すので、その記録から採った）:

| 魅力 | 段階 | | 好感度 | 段階 |
| --- | --- | --- | --- | --- |
| 〜7 | ひどく醜く思っている | | 〜-41 | 深く憎悪している |
| 8〜10 | あまり好みではない | | -40〜 | 憎悪している |
| 11〜13 | 文が付かない（`None`） | | -30〜 | 強い嫌悪感を抱いている |
| 14〜16 | 魅力を感じている | | -20〜 | 嫌悪している |
| 17〜19 | 強い魅力を感じている | | -10〜 | 多少嫌悪している |
| 20〜 | 耐え難いほど魅力的に見えている | | 0〜 | **警戒心がある** |
| | | | 10 / 20 / 30 / 40 | 好きでも嫌いでもない / 嫌いではない / 興味がある / 多少の好意がある |
| | | | 60 / 100 / 150 | 仲間だと感じている / 盟友だと思っている / 家族同然に感じている |

魅力の段階は文が付かない帯を含めて6つで、文字列の数（5つ）とは一致しない。
能力値は作成時 9〜16（§2.17）なので、作成時の値のままなら「あまり好みではない」か
「文が付かない」あたりに収まり、最上段（20以上）に届くのは魅力にかなり振ったキャラだけ。
実データで記録に残っている NPC が全員最上段だったのは、そのプレイヤーの魅力が 20 以上
だったということ。

> exe の定数の並びから読めた 6 / 8 / 11 / 14 / 17 は外れていた（1段階ぶんずれる）。

> 魅力の側は引数が1つしかない。
> 相手も関係の深さも入らないので、同じプレイヤーなら世界の全員が同じ段階になり、会話を重ねても動かない。
> この文は保存され、以後その相手との会話プロンプトに毎回・全文載るので、応答が無条件に友好的になる。

段階の文を作る場所はこの関数だけで、会話系5関数を通らない経路にも同じ保存済みの文が載る。
ここを直せば全経路に届く（`125_`）。

書かれるのは会話1回につき2度（実測。`out/charisma_impression.log`）。

```text
会話の開始 ConversationStartManager.execute -> ..._method_0 -> _1
会話の終了 ConversationEndManager.execute -> finish_conversation
           -> resolve_conversation(self, character_id)
```

セーブに残るのは終了時に計算された値で、開始時の値は上書きされる。
ここを触る MOD は両方に効かせないと、会話の最中だけ効いて終わった瞬間に元へ戻る。
`resolve_conversation` は相手の id を引数で受け取るので、「いま誰との会話か」はここから取れる（ゲームのフレームは実行中 `f_locals` が空で、呼び出し元を遡っても何も読めない。TECH.md §6.3）。

好感度（数）が動くのは依頼のクリアで、会話ではほぼ動かない（`237_probe_affinity` と `213_` の記録）。

- 依頼のクリアで、同行者の全員が一律 +20（1回・同行者16人の全員。同行していない人は動かない）。
  `QuestEndManager.method_1` の中で足し、その場で上の関数を呼んで感情の文も作り直す（呼ばれたときの引数は足した後の値）
- 会話を閉じた192回のうち、好感度が動いたのは1回（0 → 4。原因は未特定）。
  会話の LLM の返答（`conversation_facilitator`）にも要約（`conversation_resolver`）にも好感度の欄は無い
- 日数の送り（`elapse_days`）では動かない（1回・122人）
- 会話の終わりの感情の文の作り直しは、要約（`conversation_resolver`）が返った後（同じ `resolve_conversation` の中）。
  要約の関数をフックして、返った直後に好感度を書くと、その会話の終わりにもう新しい値の文になる（`337_` の実機。書き込みの2ミリ秒後に作り直した）
- 要約のリクエストの返却型は `Result{summary: str}` の1項目。
  スキーマ文は `llm_manager:send_request` の中で型から作られる（入口の本文は4件、`output_data` の記録は5件）ので、型を差し替えると足した項目もスキーマ文と grammar に出る（`337_` が使う）

#### 2.25.2 関係の印 `仲間` は、宿の交流で好感度が 50 を跨いだときだけ付く

`relationship["player"]["relationship"]` は関係の印のリストで、実セーブで見えた値は `初対面` / `同行中` / `仲間` / `家族` の4つ（`同行中` 以外の3つは exe の表示の表で `関係` の欄の値として並ぶ）。
雇用 NPC は `['同行中']`、抜けると `[]`、仲間になった同行者は `['同行中', '仲間']` だった。

`仲間` を足すのは、宿の「他者と交流」の締め（`VacationSocializeResolveManager.method`）で好感度が 50 を跨いだとき。
画面に「〈名前〉はいまや仲間と呼べる。」が出る（`out\events.log` の `add_text`。交流の後の好感度 52 の回）。
同じ締めで 100 を跨いだ回は「〈名前〉とは何よりも親密な関係だ。」が出て、印は増えなかった（98 → 108 の回）。
締めの好感度の増減は LLM が返す `emotion_changes`（−10〜10。`vacation_scene_resolver`）。

条件は「その処理の中で跨いだ」で、「50 以上でまだ仲間でない」ではない。
交流の後の好感度が 64 だった同行者（1回の増減は 10 以内なので、交流の前から 50 以上）には、一言も印も付かなかった。

依頼のクリア（`QuestEndManager.method_1`、同行者に一律 +20。§2.25.1）の定数には `仲間` も一言も無い。
好感度は依頼のクリアでいちばん動くので、交流の外で先に 50 を超えた人物はその後に交流しても跨がず、ずっと仲間にならない。
実セーブでは、好感度 100〜168 の同行者・元同行者4人に `仲間` が無かった。

| 好感度が動く経路 | `仲間` の判定 |
| --- | --- |
| 宿の交流の締め | ある（実機） |
| 会話を閉じる（`ConversationEndManager.resolve_conversation`） | 定数に `仲間` と「はいまや仲間と呼べる。」「とはかなり親密になれた。」が並ぶ。素のゲームの会話では好感度がほぼ動かないので（§2.25.1）、跨いだ回は記録に無い |
| 依頼のクリア | 無い（定数に無い） |
| 施設の訓練（`TrainingPhaseManager.method`。教える側の好感度が上がる） | 測っていない |
| MOD の書き込み（`npcs.set_affinity`） | 無い |

一言は訳の表（`scripts.languages:pattern_dict`）に `(.+)はいまや仲間と呼べる。` の行があり、`tr` で ru / en / zh-Hant になる（§2.29）。
`仲間` の印が遊びのどこに効くかは測っていない。
宿の交流の場面のプロンプトには「プレイヤーとの関係性: ['同行中', '仲間']」として載る。
エリア移動の拒否の分岐は配列を2回読み、1回は `家族` を見ている（VERIFICATION.md §3.56）。
もう1回が何を見るかは分かっていない。

`150_fix_companion_relationship` は、交流の締めの後に、交流した同行者で好感度が 50 以上の人物へ `仲間` を足す。

### 2.26 クエストの外の判定（マスターAI の `roll_the_dice`）

クエストに入っていないとき（街・施設・会話中）の自由入力を処理するのは `master_ai_facilitator` と `master_ai_facilitator_from_conversation`。
フィールドイベント（§2.9）とは別系統で、仕組みも違う。

```text
プレイヤーの入力
  → master_ai_facilitator          think / narration / process[] / finished
       process の1つが roll_the_dice: {"type": "roll_the_dice", "chance_percent": 70}
  → ゲームが振り、次のターンのプロンプトに <結果:成功> を差し込む
  → 続きを master_ai_facilitator が処理する（finished=true まで繰り返す）
```

- 確率を決めているのは LLM 自身（`chance_percent` を出力する）。
  フィールドイベントのようにゲームが `credibility` から式で作るのではない
- 差し戻されるのは `<結果:成功>` / `<結果:失敗>` だけで確率は書かれない（フィールドイベントの `<確率N%: 成功>` とは形が違う。判定のマークを探すコードは両方を見ること）
- プロンプトに能力値は載っていない（`能力値` / `strength` / `dexterity` / `attribute` すべて0件）。
  参照能力値にあたる欄も無い
  ＝ クエスト外の判定にもキャラクタの能力値は入っていない
- 権限は14種（`roll_the_dice` / `join_to_player_party` / `move_gold` / `get_gold` / `elapse_days` / `generate_item` / `move_item` / `deal_damage` / `add_status_effect` / `npc_say` / `start_battle` / `arrest_player` / `generate_npc` ほか）。
  「時系列があるものは1段階目だけ実行して次のターンに回せ」と指示されているので、ダイスを振った回は必ず `finished=false` で戻ってくる
- `start_battle` の形は `{"type": "start_battle", "player_opponents": [<NPC名>], "player_allies": [<NPC名>]}`（敵は最大3・味方は最大2。スキーマの `maxItems`）。
  名前の候補は Literal で、元は同じ呼び出しに渡る `npc_list`。
  同行中の仲間も候補に入るので、LLM が仲間を敵の欄に書くことがある。
  実形は `output_data/` の `master_ai_facilitator_from_conversation` の記録から読んだ

実測（`output_data/` の `master_ai_*` 2,021件。`roll_the_dice` は191回で、結果まで対応の取れたものが168回）:

| LLM が指定した確率 | 回数 | 実測の成功率 |
| --- | --- | --- |
| 30% 以下 | 10 | 10% |
| 35〜45% | 18 | 44% |
| 50% | 36 | 47% |
| 60% | 49 | 71% |
| 65〜70% | 45 | 62% |
| 75% 以上 | 10 | 60% |

全体で 56.5%（95勝73敗）＝ 振っている側は概ね正直。
指定される確率は 50 / 60 / 70 に 134/191 が集まる（プロンプトの例文が「まずは成功確率50%でダイスを振ろう」なので、そこへ引かれている）。

> クエスト中の自由入力は `quest_referee_with_free_action` が受ける（§2.9）。
> こちらには `roll_the_dice` に相当する権限も確率のマークも無く、
> 進行（battle / field_event / move / retire）を選ぶだけで判定はしない。

`targets.txt` には `master_ai_facilitator_in_quest` と `master_ai_faciltiator_from_conversation_in_quest`（綴りはゲーム側のまま）もあるが、`output_data/` には出ていない（回る条件は未確認）。
4つとも同じ形の応答なので、この経路を触る MOD は4つとも見ること（`313_`）。

### 2.27 世界生成（入力した概要はそのまま保存されない）

「世界を生成する」画面で入れた名前と概要は、そのまま世界のデータになるわけではない。

```text
scripts.hud.hud_world_generate:WorldGenerateScreen
  world_name_input.text / world_overview_input.text
    ├ 概要が空でなければ llm_manager_world_generate:check_world_content_violation(name, overview)
    └ save_world_json:generate_new_world(world_name, world_overview, free_facility_enabled)
         ├ 概要あり → llm_manager_world_generate:create_world_overview_from_plot(world_name, world_overview)
         ├ 概要なし → llm_manager_world_generate:create_world_overview()
         │              どちらも World(world_name, overview, structure_description, structure)
         ├ create_story(world_base, area_name_list)              物語・噂・ストーリークエスト5本
         ├ create_settlement_detail(world_overview=..., ...)     9エリアの施設と NPC
         └ world_data.json を書く
```

入力した概要が渡るのは、1回目のプロンプトの中だけ:

```text
【予め指定済みの設定】- 世界の名前: {world_name}
- 世界の概要: {world_overview}
```

`world_data["overview"]` になるのは応答の `World.overview`、つまり LLM がそれを読んで書き直した文章。
以後の生成は全部そちらを読み、遊んでいる間に出る依頼（`random_quest_generator(world_overview, ...)`）も同じ値を受け取る。

| `World` の項目 | 何が入るか |
| --- | --- |
| `world_name` | LLM が書いた世界の名前。`world_data["name"]` がこれと入力した名前のどちらから来ているかは未確定（実セーブでは同じ文字列になっていて見分けられない） |
| `overview` | LLM が書いた世界観。`world_data["overview"]` はこれ |
| `structure_description` | 地理・各地の名称の説明文（500文字程度） |
| `structure` | 3層9エリアの入れ子（`StartingArea` → `connected_settlement_1..3` → `MidArea` → `LateArea`） |

層と規模はプロンプトで固定されている。
序盤3エリア（Town 1 + Village 2、うち1つが開始地点）→ 中盤3エリア（Town 2 + City 1）→終盤3エリア（Village / Town / City 各1）が、中心から放射状に外へ広がる。

保存される `world_data` は5項目で、書かれる順は次のとおり（順序が表示に効く理由は §2.23）:

```text
name / overview / structure_description / story / days_elapsed
story = {world_situation, story_flow, current_rumor, current_story_phase}
```

> 呼び出しの並びと項目名は exe の定数表から読んだ（§2.25 と同じ方法）。
> 並びは読めるが分岐の条件までは読めないので、
> 「概要が空なら `create_world_overview`」は分岐が在ることまでが定数から言えることで、
> 条件そのものは HUD 側の `内容ある` / `内容ない` の分岐から採った推定。
> 「保存されるのは書き直しの方」は実セーブで見える
> （実セーブの `world_data["overview"]` は1段落の要約文）。

入力した文章をそのまま世界にするには `145_fix_world_overview`。
この MOD は差し替えた後に `world_data.json` を読み返して照合するので、ここの読みが外れていれば `out\world_overview.log` に `WARN` が出る。
概要を入れた生成が `create_world_overview_from_plot` を通ること、差し替えた概要が物語・集落・依頼まで届くことは実機で確かめた（VERIFICATION.md §3.96）。

`generate_new_world` をフックしても呼ばれないことがある。
画面はこの関数を引数で受け取って保持する:

```text
scripts.hud.hud_world_generate:WorldGenerateScreen.__init__(
    self, screen_manager, generate_new_world_callback, **kwargs)
```

画面が保持した後にモジュールの属性を差し替えても、保持された参照には届かない。
画面はタイトルへ着くより前に組み上がっている（`out\events.log` の `app.world_generate_screen`）。
そのため、遅延 import を待ってから適用するラッパーは間に合わないことがある（外部の1回は2秒差で間に合わず、手元の3回は間に合った）。
世界生成をフックするなら、呼ぶ側が毎回モジュールの属性を参照する地点を選ぶこと（保存なら `save_world_json:write_obfuscated_json_file`。VERIFICATION.md §3.4）。

#### 一括生成（main_026 から）

```text
タイトル画面「世界」→「一括生成」 → InstantaleApp.show_world_bulk_screen
InstantaleApp.run_world_bulk_generation(world_path, stop_event, progress)
  scripts.world_bulk_generation:BulkGenerator.run → _run
    plan_tasks(world, root)                       仕事の並び
    GameGenerationBackend.generate(task, world)   仕事1件（scripts.world_bulk_backend）
    atomic_world_write(path, world)               仕事ごとに世界を書く
  scripts.hud.hud_world_bulk:WorldBulkScreen.update_progress(state)   画面の「完了／残り／失敗」
scripts.llm.batch_worker（RequestWorker / batch_requests）   送信の失敗を呼んだ側へ投げる
```

`scripts.world_bulk_*` は「開始／再開」を押した後に読み込まれる。
ローダはそれを待って MOD を再適用するが、そのとき `BulkGenerator.run` はもう走っている。
実行の始まりと終わりをフックするなら、起動時から在る `run_world_bulk_generation` を選ぶこと（`241_` がそうしている）。

画面の説明は「既存の世界の存在しない部分を一括で生成します」。
世界を選んで「開始／再開」を押すと、遊ぶ前にまだ作っていない部分（集落の詳細・集落の依頼・人物の詳細など）のリクエストを送り、作ったものを世界に書く。
2026-10-15 に2回動かした（どちらもクラウドの Haiku 5.5）。

| 回 | 世界 | 送られたリクエスト |
| --- | --- | --- |
| 01:52〜01:56 | 検証用の世界（作った直後） | `npc_detail_generater` 58件（`llm_manager`）・`settlement_quest_generator` 5件（`llm_manager_world_generate`） |
| 11:48〜11:55 で中断 | 世界K（主人公で30日遊んだ後） | `create_settlement_detail` 6件・`settlement_quest_generator` 5件（どちらも `llm_manager_world_generate`） |

- 始めるときに `set_ai_models` が走り、送信関数が作り直される（§2.12）。
  仕事が1件も無い回は走らず、画像生成のモジュールも読み込まれないまま終わる。
  一括生成を済ませた世界では `plan_tasks` も呼ばれない（2026-11-17。VERIFICATION.md §3.132）
- 画面にはエリアの名前と「完了 N 件 ／ 残り N 件 ／ 失敗 N 件」が出る。
  2回目は残りが 374 から 420 に増えた（集落の詳細を作ると、その中の人物や依頼が残りに足されるとみられる）
- 「中断する」で止まり、「中断しました。次回は残りから再開できます。」と出る
- 2回目は約6分で6件しか進まなかった。
  全部流すと数時間と相応の推論費用がかかる見込み
- 住人は街を作るのと同じ `save_area_json:write_area_data_to_world_dict` で生データへ書かれるが、遊ぶ前なので人物の組み立て（`World.generate_character`）は起きない。
  組み立てのときに名前の重複を直す `120_` は、版8から一括生成の間の書き込みも直す（作られた39人に重複2組が残っていた。VERIFICATION.md §3.101）
- リクエストは遊んでいるときと同じ送信関数を通り、MOD の書き換えが届いた（`144_` の役の一文・`132_` の住人の外見の種・`111_` の規則。VERIFICATION.md §3.100）
- `run_world_bulk_generation` の引数は `(self, world_path, stop_event, progress)`。
  「中断する」は `stop_event` を立てる
- 画面の件数は `progress(state)` で渡る（`WorldBulkScreen.start` の中の関数で、`Clock` で `update_progress` へ回すのでどのスレッドから呼んでもよい）。
  `state` の鍵は `status`（`running` など）・`completed`・`remaining`・`failed`・`kind`・`label`。
  `kind` が `portrait`、`label` が名前なら「NPCの画像: 名前」の行になる（2026-11-17、`343_` の差分だけ描くで渡して確かめた。VERIFICATION.md §3.132）

##### 仕事の種類と時間（`241_probe_world_bulk`）

仕事は1件ずつ順に流れる。
`world_bulk_generation` の定数にあるスレッドの部品は `Event` と `Lock` だけで、実機でも同時に走った仕事は最大1件だった。
`batch_worker` は並列化の部品ではない。
説明文は「Propagate provider worker errors to non-interactive generation jobs」で、遊んでいるときの再試行ボタンの代わりに、失敗を一括生成へ伝える。

2026-10-15 夜に、世界L の残りを最後まで流した。
LLM はローカル（llama-server の `--parallel 1`）、画像は sdcpp_cuda で、`343_stable_diffusion`（当時 916）の解像度とサンプラーの上書きが効いている。
21:11〜22:40 の 89 分で 632 件。
失敗は0件。

| 仕事 | 件数 | 1件 | うち画像（GPU） | 画像の枚数 | 1件で何が起きるか |
| --- | --- | --- | --- | --- | --- |
| `area` | 2 | 44秒 | 0 | 0 | 集落の詳細と依頼。1件で残りが約60件増える（背景・モンスター・人物・店） |
| `story` | 5 | 15秒 | 0 | 0 | 固定の依頼。1件で背景5件・モンスター4〜6件増える |
| `npc` | 71 | 1.5秒 | 0 | 0 | 人物の詳細 |
| `shop` | 60 | 3.1秒 | 0 | 0 | 店の品。1軒を `(1/3)`〜`(3/3)` の3件に分ける。仕事の `ids` は `(エリア, ノード, 施設, 段)`。リクエストは売買と同じ `shop_item_generator_ordinary` / `shop_additional_item_generator_ordinary`（exe の定数。`340_` が店の種類で差し替える。VERIFICATION §3.114） |
| `portrait` | 71 | 12.0秒 | 9.0秒 | 2枚（素描 1.9秒・仕上げ 7.7秒） | 人物の立ち絵。5件は画像を描かずに済んだ |
| `background` | 316 | 7.2秒 | 6.3秒 | 1枚 | 背景 |
| `monster` | 107 | 14.3秒 | 10.3秒 | 1枚 | モンスターの画像 |

- 合計 5346 秒のうち、仕事の中が 5107 秒。
  画像が 3746 秒（73%）、画像の外（主に LLM の待ち）が 1361 秒
- 仕事の間は 239 秒（4%）。
  並べ直しが 632 回で 141 秒（世界が育つほど1回が重くなる）、保存が 24 秒
- 並びは 21:09 の回（エリア1件で中断）の始めに 410 件。
  エリアと固定の依頼を作るたびに増え、最大 638 件になった
- `plan_tasks` の並びは残りではない。
  モンスターは描き終えても並びに残り（107件描いた後も 111件）、本体がその後で外す。
  終わった世界で「開始／再開」を押すと 0.9 秒で「完了0／残り0」になり、描き直さない
- クラウドの回（11:48、Haiku 5.5）はエリア1件が 46〜52秒で、ローカルと同じくらいだった

### 2.28 生データの辞書は2つあり、遊んでいる最中の追加は片方に届かない

```text
app.world_dict       worlds\<世界>\world_data.json
app.save_data_dict   saves\<世界>\savedata.json
```

実セーブを復号して突き合わせた:

| | world 側 | save 側 |
| --- | --- | --- |
| 施設（ユニークな id） | 228 | 230 |
| NPC | 92 | 100 |
| エリア | 40 | 53 |
| `index` | facility 230 / npc 100 / area 53 | 同じ |

- save 側は world 側の厳密な上位集合。
  world 側にだけ在るものは施設も NPC も0件
- 足りないのは遊んでいる最中に生まれた分だけ（施設2件・NPC 8人・エリア13個）
- 欠けているエリア13個は全部 `size=dungeon` の `dungeon_location`（依頼で生成されるダンジョン）。
  こちらは仕様で、そのセーブ限りのエリアは savedata にだけ入る。
  world 側に無くても正常に機能している（移動できる）ので、「savedata にしか無い」こと自体は不具合ではない
- `index`（採番）は両方とも同じところまで進んでいる

採番だけが両方に届いていて、実体が片方にしか足されていない。

#### 遊んでいる最中のダンジョンは `facility` のカウンタを進めない

依頼のダンジョンを作る関数は2つある。

| | 街の初期依頼 | 遊んでいる最中に探した依頼 |
| --- | --- | --- |
| 関数 | `save_area_json:generate_quest_area` | `World.generate_quest_area` |
| `index['area']` / `index['node']` | 進む | 進む |
| `index['facility']` | 進む | 進まない |

`World.generate_quest_area` は施設の id を `index['facility']` から振り始めるが、使ったぶんを書き戻さない。
次のダンジョンも同じ番号から始まり、別々のダンジョンの施設が同じ id を持つ。
実セーブでは、2つの時点の間にダンジョンが6つ増えて `area` と `node` は6ずつ進み、`facility` は動かず、6つとも同じ番号から始まっていた（VERIFICATION.md §3.153）。
MOD を1本も入れない実機でも、依頼を2件作ると `area` と `node` だけが進んだ。

施設 id は土地の中でしか一意でないので（§2.7）、これだけでは上書きは起きない。
カウンタを「実在の最大 + 1」へ直しても、次のダンジョンでまた遅れる。
`152_fix_small_bugs` が、ダンジョンを作る前後でカウンタを進める。

トップレベルのキーは `areas` / `index` / `language` / `npcs` / `quests` / `story_quests` / `version` / `world_data` が共通で、save 側だけが `game_variables` と `player_data` を持つ。
`free_facility_enabled` と `free_facility_programs` は、そのフラグを立てた世界にだけ在る。

#### 項目の形は同じだが、ゲーム自身が不揃いを持っている

コピーする処理も比べる処理も、項目が揃っている前提を置かないこと（実測）:

| | 揃っているもの | 欠けているもの |
| --- | --- | --- |
| 施設 | 8項目 284件 | `tier` を欠く7項目 18件 |
| NPC（save） | 33項目 92人 | `speech_style` を欠く32項目 8人（全員が遊んでいる最中に生まれた分） |
| NPC（world） | 33項目 81人 | 29項目 11人（生成時のまま一度も更新されていない分） |
| エリア | 13項目 | 項目の並びが2通り（44件と9件）。`guard_npc` は world 側にしか無い個体がある |
| ノード | 7項目 | 揃っている |

world 側の NPC にも33項目のものが81人居る。
`world_data.json` は遊んでいる間も更新されている（後ろの4項目は savedata 化された形。§2.23）。
書かれるのはセーブのとき（3回セーブした最後の時刻と `world_data.json` の更新時刻が一致。
書き込むのは `scripts.save_codec:write_obfuscated_json_file` で、`modfacility` はここをフックして `mod:` の施設を除いている）。
更新は届いているのに、追加だけが届いていない。

#### 症状

遊んでいる最中に生まれた施設で「売買する」を選ぶとスレッドが落ちる。

```text
File "instantale.py", line 3080, in shopping_start_method_1
KeyError: '229'
  area_id = '8'   node_id = '32'   facility_id = '229'
```

3つの id はローカル変数で、引数ではない。
`shopping_start_method_1` は `self` 以外の引数を取らない（引数から拾おうとした MOD が `args=() kwargs=[]` を記録した）。
どこから求めているのかは読めないので、この3つを外から再現しようとしないこと。
プレイヤーはその施設に立ってボタンを押せているので、組み上がった `Area` / `Node` / `Facility` の側には施設が在る。

> 参照先は `app.world_dict`（確定）。
> `app.save_data_dict` からそこへ施設1件と主1人をコピーしたところ、
> 同じ店がその場で開いた。コピーした内容は保存され、`world_data.json` の施設が 228→229 に増えた。
>
> ただし参照の経路は読めないまま。
> 直す側は経路を再現しにいかず、`KeyError` のキーを起点にすること
> （何を引き損なったかは例外自身が持っている）。
> キーが何の id かも決めつけない。
> 採番は種類ごとに分かれていて（`index` が `area` / `node` / `facility` /
> `npc` / `item` / `quest` の6本）、同じ番号が別の種類に居るため
> （ノードごと欠けている店ではノード id で落ちる。オフラインで再現）。

### 2.29 文言は `scripts.languages:tr` を1本通る（画面上部の欄を除く）

`scripts.languages` が多言語化の入口。

```text
scripts.languages:tr(text)          日本語の文 → 今の言語の文
scripts.languages:translate_dict    完全一致の表（{日本語: {'ja':…, 'en':…, 'zh-Hant':…}}）
scripts.languages:pattern_dict      正規表現の表（[(compiled, {'ja':…, 'en':…, 'zh-Hant':…})]）
scripts.languages:language          今の言語（実測 `'ja'` と `'en'`）
```

表の言語は `ja` / `en` / `zh-Hant` / `ru`（2026-12-07 に実測）。

`tr` は画面だけの関数ではない。
ゲームが LLM へ送る指示文の一部も同じ表に入っている（`recruitment_responseとして返答を記述。…前払いで(\d+)ゴールドの雇用費を提示する。`
に `en` と `zh-Hant` が並んでいる）。
画面へ出る文とプロンプトへ入る文が同じ関数を通るので、戻り値を書き換えると両方が同時に変わる。
ただし表は画面の短い文が中心（完全一致 602・正規表現 126、100 字を超える指示文は 7 件）。
英語表示のプロンプトの大半は、`tr` ではなく、英語で書き直した別のモジュールから来る（§2.12.3。2026-12-07 に英語表示で実測）。
日本語のプロンプトの文を照合する MOD のフックは、英語表示では言語別のモジュールの文に合わせたパターンが要る。

`tr` は `from scripts.languages import tr` で 25 のモジュールにコピーされている（`__main__` と `scripts.*`）。
フックするときは別名の張り替えが要る（ローダの `alias_scan` が既定で行う。TECH.md §4.1）。

数を埋めるのは `tr` より前。
`pattern_dict` の引数側が `(\d+)ゴールドを稼いだ。`、戻り側が `\1ゴールドを稼いだ。` という形なので、`tr` が受け取るのは既に数の入った文で、返すのも完成した文。

#### 通貨の表記は2つある

MOD なしのゲームの通貨は「ゴールド」で、書かれ方は2通り（どちらもビルド内の文字列を実測）:

| 形 | 実文言 |
| --- | --- |
| 長い形 | `1000ゴールドを支払った。快適な旅だ...` / `務め終えた。(数)ゴールドを稼いだ。` / `(数)ゴールドの報酬を受け取った。` |
| 短い形 | `馬車(1000G)` / `犬小屋(0G)` `簡易寝台(10G)` `個室(100G)` `高級個室(1000G)` / `自由権(1,000G)` `市民権(10,000G)` `貴族権(1,000,000G)` / `雇う((数)G)` `治療を受ける((数)G)` `訓練を受ける((数)G)` / `<行動>(数)Gを手に入れた。` |

英語表示では長い形が ` gold`（`You paid 1000 gold.`）、所持金のラベルだけ `Gold:`。

指示文の側にも両方が出る:

```text
必ず前払いで(数)ゴールドの雇用費を提示する。
治療依頼の場合: … 前払いで(数)Gの費用を提示する。絶対に値引きはしない。
前払いで簡易寝台10G、個室100G、高級個室1000Gが必要な事を説明する。
市民権を10000G, 貴族権を100000Gで購入できる。
```

自由生成施設（§2.21）の値段は埋める前のテンプレートの形で通る（`傷薬を煎じてもらう({price.salve}G)`）。

アイテムの `買価` / `売価`（§2.13.2）は数だけで、単位が付かない。

> 額そのものを持つ属性は `player.gold`（§2.13.2 / TECH.md §5.1）で、
> こちらは表記と無関係。

#### 画面上部の能力欄は `tr` を通らない

所持金が画面に出るのはここで、この欄だけは翻訳の表に載っていない。

```text
scripts.hud.new_hud:InstanTaleHUD.status_texts            <StringProperty>
scripts.hud.new_hud:InstanTaleHUD.update_status_texts(self, instance, value)
```

`status_texts` は改行区切りの1本の文字列で、描画した結果が `status_label` に入る。
実測（`206_probe_quest_flow` が先頭 40 文字を記録している）:

```text
Atk:<n>(+<n>)\nDef:<n>(+<n>)\nExp:<n>/<n>\nGold:<n>\nAge:<n>\nSta:…\nLocation:…
```

見出しの `Atk` `Def` `Exp` `Gold:` `Age:` `Sta` `Location` はビルド内では英語のままの定数で、`translate_dict` にも `pattern_dict` にも無い。
日本語で遊んでいても `Gold:` と出るのはこのため。
言語を切り替えても変わらない。
実機の画面でも `Gold:<数>` と出ていた。
桁区切りの無い整数で、単位も付かない。

> 通貨の呼び名は3通りに綴られている。
> 文中の `ゴールド`、英語表示の ` gold`、そして画面上部の `Gold`。
> 呼び名を差し替える側は3つとも拾うこと
> （文中の2つだけを拾うと、画面上部だけ英語で残る。`130_` で発生した）。

日本語の `所持金` は別物で、キャラクタ作成画面の見出し（`筋力` `器用` `耐久` `知力` `判断` `魅力` `所持金` と並ぶ側。属性は `gol`）。
こちらは `tr` を通る。

> 監視の関数は渡された `value` を描画している（確定。
> VERIFICATION_LOG.md §2.64）。
> `value` を差し替えるだけで画面が変わり、
> `self.status_texts` は読み直されていない。
> ネイティブコード化されていて読めない場所なので、
> これは実装を読んだのではなく、描画後のラベルを見て確かめたもの
> （`130_` の保険の経路が1度も走らなかった）。
> ビルドが変われば逆になりうるので、書き換える側は保険を残しておくこと。

`status_label` の組み方（2026-11-07、世界F、ウィンドウ 1920×1080、dpi 96 で読んだ値）:

| 項目 | 値 |
| --- | --- |
| 箱 | pos (49.9, 61.1)、大きさ 361×299.4。`text_size` も同じ |
| 揃え | `halign='left'`、`valign='top'` |
| 字 | `font_name='MisakiGothic'`、`font_size=20`、`line_height=1.2` で1行 34px |
| アイコンの上端 | y=87.8。ラベルの上端 360.5 から 272.7px で、8行でちょうど届く |

- 長い Location は箱の幅で折り返す
- 箱の高さを超えた行は描かれない。
  `text_size` の高さが箱と同じなので、行間 1.2 で 10 行の文字列を組むと8行で切れ、`_cached_lines` にも残らない。
  行数を数えるなら、`text_size` の高さを None にした別の `CoreLabel` を `render(real=False)` で組む
- 行間は折り返しを変えない。
  1行の高さは 1.2 で 34px、1.1 で 31px、1.0 で 29px、0.9 で 26px、0.8 で 23px

ウィンドウの大きさと UI（2026-11-07、主画面 2560×1440 の実機）:

- 起動時の大きさは `%LOCALAPPDATA%\Darmabeko\Instantale\config.json` の `ui_setting.window_size`。
  同梱の `config.json` の既定は 1152×864（4:3）
- 実際のウィンドウは設定の倍で開くことがある。
  設定 → 実際: 400×300 → 800×600、1024×768 → 1536×1152、1152×864 → 1728×1296、1280×720 → 1920×1080、1600×900 → 2400×1350、1600×1200・1920×1080・2560×1440 は等倍。
  倍率は 1・1.5・2 だけを見た。
  選び方は読めていない（`scripts.functions:apply_window_size`）
- UI は起動時のウィンドウの大きさで組まれる。
  `status_label` の字は実際のウィンドウの高さで決まり、高さ 600 で 11、720 で 13、864 で 16、1080 で 20、1200 で 22、1440 で 27（おおむね高さ ÷ 54）。
  起動後にウィンドウを変えても字とアイコンの大きさは変わらない。
  大きさで見た目を確かめるときは、そのサイズで起動し直す
- `status_label` の幅は 16:9 でウィンドウの幅の 0.188、4:3 でも同じ比率なので、4:3 は字に対して幅が狭く、折り返しが増える

#### 2.29.1 英語の表の抜けと、前の行に隠れる行（実測。2026-12-08、英語表示）

表の各行は `ja` / `en` / `zh-Hant` / `ru` の4言語を持つ（完全一致 602 行・正規表現 126 行の全部）。
それでも英語表示で日本語のまま出る文がある。
原因は3つ。

1. 表に行が無い。
   ゲームのロシア語版は `scripts.russian_text` の `EXTRA_TRANSLATIONS`（77）と `EXTRA_PATTERNS`（32）で表の抜けを補っている。
   英語の補いは無く、完全一致の 77 は全部、正規表現は 31 が表に無い。
   闘技場の受付の文と `申し込む`、賭け事の画面、宿の部屋の名前（`個室` など）、記録の見出し（`労働の記録` など）がこれに当たる
2. 前の行に隠れる。
   `tr` は正規表現の表を先頭から引き、文の一部に当たった最初の行で、当たった部分だけを置き換える（`re.sub` と同じ結果）。
   前の行が後の行の文にも当たると、後の行は使われない
3. 部分の置き換えで文が崩れる。
   2 と同じ仕組みで、関係の無い文の一部に当たる

隠れる行と崩れる文（実機の表で、行の正規表現に合う見本の文を引いて確かめた）:

| 文 | 当たる前の行 | 英語表示の結果 |
| --- | --- | --- |
| `14日前-7日前`（行 114 `(.+)日前-(.+)日前`） | 行 113 `(.+)日前` | `14日前-7 days ago` |
| `行動: プレイヤーは雇用費を支払い、〈名前〉はパーティに加入した。`（行 23） | 行 20 `行動: (.+)はパーティに加入した。` | `Action: プレイヤーは雇用費を支払い、〈名前〉 joined the party.` |
| `〈名前〉はいまや仲間と呼べる。`（行 90） | 行 27（同じ正規表現。英語の訳が `。` で終わる） | `… can now truly be called a companion。` |
| `<行動: 〈品〉を購入した。>`（行 13） | 行 12 `(.+)を購入した。` | `Purchased <行動: 〈品〉.>` |
| `プレイヤーは〈場所〉から〈場所〉に移動した。` | 行 29 `(.+)は(.+)から(.+)に移動した。` | `プレイヤー moved from … to ….` |
| `必ず日本語で、以下のjsonスキーマに準拠した構造で出力すること`（プロンプトの1行） | 行 115 `(.+)日` | `必ず days本語で、以下のjsonスキーマに準拠した構造で出力すること` |

行 36 と 48、19 と 119、9 と 118 も同じ正規表現か同じ文に当たる組だが、英語の訳は同じか言い回しが違うだけなので害は無い。
手当ては `151_fix_language_gaps`。

### 2.30 NPC の画像の作られ方（`131_` で実測）

`image_generation.sdcppcuda.image_generation_creature` がキャラクタ・敵・モンスターの画像を1本の経路で作る。
NPC ごとのフォルダ（`%LOCALAPPDATA%\Darmabeko\Instantale\worlds\<世界>\characters\<名前>\`）に残る5枚が、そのまま工程の順:

| ファイル | 寸法 | 工程 |
| --- | --- | --- |
| `generated_image.png` | 512x1024 | SD の出力。`detect_face_coordinates` はこれに対して走る |
| `no_bg_image.png` | 512x1024 | 背景を抜いた画像（`remove_background`。rembg のサイドカー） |
| `pixelated_image_original.png` | 165x330 | `pixel_art_process(絵)` の戻り値 `(入力そのまま, 縮めた絵)` の2つ目 |
| `reduced_color_image.png` | 330x660 | 上を2倍に伸ばし、`reduce_image_colors` で減色したもの（main_026 は 64色。前は16色だった）。立ち絵。会話中に見えるのはこれ |
| `face_image.png` | 165x165 | 立ち絵から切り出した顔 |

- 描いた細かさは `pixel_art_process` で捨てられる。
  165x330 に縮めて2倍に伸ばすので、立ち絵の中身は 165x330 ぶん。
  ドット絵寄りの画風はこの工程が作っている
- 2倍に伸ばす処理は `pixel_art_process` と `reduce_image_colors` の間のコンパイル済みのコードの中にあり、フックできない
- `pixel_art_process` / `reduce_image_colors` は `scripts.image_processing` の関数を `image_generation_creature` と `image_generation_background` が別々に `from ... import` で持つ。
  片方だけをフックするなら、コピーの側へ `alias_scan=False` で適用する。
  顔の2関数（`detect_face_coordinates` / `extract_and_save_face`）も同じ関係で、`scripts.image_processing.face_crop` のコピーを `image_generation_creature` が持つ
- 縮小・減色・顔の検出・顔の切り出しは NPC と敵が同じ関数を通るので、工程の側では見分けられない。
  切り分けられるのは入口の2つだけ:
  `generate_enemy_image(world_name, race, name, appearance, size, positive_prompt=None)`（モンスター・衛兵）と `generate_enemy_image_from_character(world_name, name, fullbody_path, size)`（NPC の戦闘用の画像）。
  `131_` はここをフックしてスレッドにフラグを立て、その中に居る間は立ち絵の処理と顔の処理を通さない
- SD の工程の設定（`character_generation_quality` の `highres_upscale` / `highres`）はここへ来る寸法を変えない。
  プロキシ MOD が 640x1216 で描いていても、この経路へ渡るのは 512x1024

敵と背景の画像は、同じ世界のフォルダの別の置き場に残る（2026-10-28）。

| 種類 | 置き場 | 背景を抜いた画像 |
| --- | --- | --- |
| 立ち絵 | `characters\<名前>\` | `no_bg_image.png` |
| 敵・モンスター | `monsters\<名前>\`（`base_image.png`・`pixelated_image_resized.png`・`reduced_color_image.png`・`add_border_image.png`） | `base_image.png`（RGBA。描いた寸法のまま） |
| 背景 | `backgrounds\<場所の名前>\`（`image.png`・`prompts.json`） | `image.png`（背景は抜かない。描いた寸法のまま） |

設定の画面（歯車）の「画像の再生成」のボタンは `InstantaleApp.regenerate_current_image` を呼ぶ。
描くのは作業のスレッド（`_regenerate_current_image_thread`）で、いまの画面に合わせて `_regenerate_conversation_character_image`（会話の相手）・`_regenerate_background_image`（背景）・`_regenerate_first_enemy_image`（戦闘中の最初の敵）のどれかへ分かれる（recon の名前。中は読めない）。
会話の相手は `generate_character_image` から描き直す。
描き終えてから同じ名前のファイルを書き直すだけで、描く前に今の画像を消さない（`343_` の描き直しで実測）。
押した後、ゲームは設定の画面を閉じる。

設定の画面は `InstanTaleHUD.toggle_setting_window_visibility` で開け閉めする（2026-10-28 実測）。
枠は `setting_window_layout`（FloatLayout、`pos_hint` は `center_x` 0.5・`center_y` 0.68）で、開くと 500x525、閉じると 0x0・不透明度 0 になる。
中のボタン3つ（`setting_window_shutdown_button` / `_return_to_title_button` / `_regenerate_image_button`）は標準の Kivy の `Button`（375x100、MisakiGothic 25、`pos_hint` は空）で、開くたびに枠へ足され、閉じると外れる（閉じている間は親が無い）。
並びは上から終了・タイトル・再生成で、上下の余白 62.5・間 50。
ボタンの暗い下地は `canvas.before`（色 0.07, 0.06, 0.05, 0.5）、明るい縁は `canvas.after` の細い四角4本（色 0.8, 0.78, 0.76）で、ローダの `ui.popup_button` と同じ描き方。
ドライブから開くときは `InstantaleApp.toggle_setting_window` を呼ぶ。
開いた形は次のフレームで組まれるので、同じ呼び出しの中で読むとまだ並んでいない。
HUD の `toggle_setting_window_visibility` を直に呼ぶと、ゲームが `AttributeError: 'InstanTaleHUD' object has no attribute 'close_button_binding'` で落ちる（2026-10-29）。
開いているかは枠の大きさで見る（閉じていても枠は画面に付いたまま）。
左下の本のアイコンのボタンも、この設定の画面を開く。
主人公のキャラクターシート（`character_image_right` に立ち絵が出る）は `InstantaleApp.toggle_character_sheet_window(0)` で開け閉めする（0 番が主人公）。
右の欄の顔の枠は押せる部品ではない。

敵の `monsters\<名前>\base_image.png` は描いたままの画像で、背景が付いている。
ゲームが背景を抜いた形は `pixelated_image_resized.png`（256x256）と `reduced_color_image.png`（128x128）の透明度にある。
描いた画像に明るい背景が入ると、背景抜きが本体ごと消し、戦闘の画面では輪郭だけが残る（`343_` の描き直しで2回。VERIFICATION.md §3.65）。
宿の犬小屋の部屋は背景を新しく描かず、ゲームの既定の背景を出す。

#### 敵の画像の工程（2026-11-06 実測）

`generate_enemy_image` の中の順は立ち絵と違う。
`size` は `small` / `medium` / `large` で、縮める先が 96 / 128 / 200 になる。

| 順 | 工程 | 中くらいの敵の寸法 |
| --- | --- | --- |
| 1 | `generate_image_real_lcm` | 描いた画像（プリセットで 512〜1024 の正方形） |
| 2 | `remove_background` | 同じ |
| 3 | `pixel_art_process(絵, 128, 128, num_colors='16')` | `(入力そのまま, 128x128)`。ゲームが使うのは2つ目 |
| 4 | `add_border_to_image` | 128x128。白い縁を固定のピクセル数で足す |
| 5 | `apply_dark_fantasy_tone`（引数なし） | 128x128。既定の `color=0.3`・`contrast=1.5`・`brightness=0.8` で色を3割に下げてコントラストを上げ、`randomize=35` で雑音が乗る（彩度はどの敵でも半分ほどになる。VERIFICATION.md §3.43） |
| 6 | `reduce_image_colors(絵, 64)` | 128x128 |
| 7 | 2倍に伸ばして保存（フックできない） | 256x256。戦闘画面が読む `pixelated_image_resized.png` |

- プロンプト（`343_` のログとセーブ）: 本文は `masterpiece,high quality,full body,creature,(<種族>:1.1), <外見>,(plain background,black background:1.1), <lora:LCM_LoRA_Weights_SD15:1>`、否定は `nsfw,human,girl,women,people,(worst quality, low quality:1.4), multiple characters, (sketch, comic, anime)`。
  否定の `human,girl,women,people` は種族が人間でも入る。
  闘技場の相手は人間で、種族は男性が `human man`、女性が `human woman`、大きさは `medium`（女性はセーブの `current_enemy_data.<名前>.config.image_generate_prompts` に送った文が残っていた。世界によって `dark fantasy,` が `full body` の前に入る）。
  寸法は 512x512 の正方形
- 戻り値は `(base_image.png のパス, pixelated_image_resized.png のパス, 正のプロンプト, 負のプロンプト)`
- 7の2倍は入って来た画像の実寸を見る。
  1024x1024 を渡すと 2048x2048 を保存する
- `generate_enemy_image_from_character(世界, 名前, 全身の絵のパス, size)` の `size` は `{"width": …, "height": …}` の辞書で、`pixel_art_process` をキーワード（`pixelation_width` / `pixelation_height`）で呼ぶ。
  縁・色調・減色を通らず、2倍に伸ばして `characters\<名前>\opponent_image.png` に保存し、そのパスを文字列で返す。
  `<名前>` のフォルダが無いと保存で `FileNotFoundError` になる
- 戦闘画面の画像は `hud.enemy_images[敵の名前]` の `scripts.hud.new_hud:NearestNeighborImage`。
  `on_texture` が `mag_filter` と `min_filter` を両方 `nearest` にする
- 部品の大きさは実寸で決まらない。
  192x192 でも 1024x1024 でも 240x240 のまま（`fit_mode` は `contain`）。
  画面の大きさと敵の数で決まる部分は測っていない
- 依頼の敵は同じ名前の画像があれば使い回すので、新しく描かれないことがある（VERIFICATION.md §3.65 の記録と同じ）。
  描き直しは設定の画面の「画像の再生成」が戦闘中の最初の敵に効く

#### 背景抜きのモデル（2026-11-06 実測）

`scripts.image_processing.request_remove_background:remove_background(image, use_rembg_alpha_matting=True)` が `bin\rembg_sidecar\rembg.exe` の `POST /remove` を呼ぶ。
サイドカーのポートは起動ごとに変わり（`url` に入る）、引数は `alpha_matting` だけで、モデルは u2net に固定。
`generate_enemy_image` はこの関数を入口と同じスレッドで呼ぶ。
ゲームのフォルダの `runtime\models\u2net\` には `u2net.onnx`・`isnet-anime.onnx`・`u2netp.onnx`・`u2net_human_seg.onnx` がある。

敵は `(plain background,black background:1.1)` で描かれるが、モデルごとに本体を消す画像が違う。

| モデル | 残りやすい | 消えやすい |
| --- | --- | --- |
| u2net | 生き物・機械 | 飾りの多い人型 |
| isnet-anime | 人型・飾り | 生き物・機械 |
| u2net_human_seg | 人型の一部 | 人型でない敵。人型も大きく欠ける |

ゲームの工程は透明度をそのまま運ぶので、本体の透明度が低いと荒くした画像では輪郭の線だけが残る。

#### 背景の工程

`generate_image_real_lcm` → `pixel_art_process(絵, 512, 256)` → `apply_dark_fantasy_tone` → `reduce_image_colors(絵, 16)` の順。
`pixel_art_process` は `image_generation_background` のコピーを呼び、色調と減色は `scripts.image_processing` のモジュールの属性を呼ぶ。
立ち絵と敵は3つとも `from` のコピーを持つので、それぞれの置き場を `alias_scan=False` でフックすると片方だけに効く。
`apply_dark_fantasy_tone` に `randomize=0` を渡すと `np.random.randint` が `ValueError: high <= 0` を送出し、生成スレッドが死ぬ。
下限の 1 は画素値が最大1落ちるだけ。

#### 顔

- `detect_face_coordinates(image, cascade_path, padding=0.25, crop_size=256)` は `(左, 上, 右, 下)` の一辺 256 の箱を返す。
  見つからなければ `None`。
  箱は検出した顔の中心から 128 を引いた位置（端数は切り捨て）で、画像の縁で止まる
- 1体につき2回呼ばれる。
  `lbpcascade_animeface.xml` → `haarcascade_frontalface_alt.xml` の順で、`cascade_path` は `runtime/models/face_recognition/<名前>` とフォルダ付きで渡る。
  ファイル名だけで呼ぶとカスケードが読めず `None` になる
- 感度は OpenCV の既定（`scaleFactor 1.1` / `minNeighbors 3`）。
  手元の 364 体で 16% が外れ、世界（画風）で 2%〜35% の差がある。
  暗い画像・コントラストの低い画像で外れる
- `extract_and_save_face(pixelated_image, coordinates, output_path)` は箱を 330/512 の定数で縮めてから
  立ち絵から切る。
  立ち絵の実寸からは求めていないので、立ち絵の寸法を変えると顔がずれる
- 見つからなかった回は、立ち絵をもう一度 `pixel_art_process` に通した 16x32 を2倍にした
  32x64 の全身が顔の代わりになる

### 2.31 立ち絵のパスとセーブの置き場（`323_` の作業より）

```text
%LOCALAPPDATA%\Darmabeko\Instantale\
├─ saves\<世界名>\savedata.json          遊んでいる世界（`app.save_data_dict`）
├─ worlds\<世界名>\world_data.json       世界の骨格（`app.world_dict`）
└─ worlds\<世界名>\characters\<名前>\    立ち絵
```

背景は `worlds\<世界名>\backgrounds\<施設名>\image.png`。
宿泊の部屋は `backgrounds\<施設名> - room(<等級>)\image.png`（等級は `luxury_suite` など。実セーブで確認）で、`change_background_image_to_inn_room(quality)` はこの画像を `game_variables["location_image"]` に設定する。
ロードはこの値の画像を出す（§2.3）。

`change_background_image_from_location_id` は、呼ばれたら必ず落ちる。
関数の中で `self.app` を読むが、`InstantaleApp` にその属性は無い（`instantale.py:2349` で `AttributeError`）。
MOD なしのゲームでこの経路を通るのは、相手が別の施設に居る交流の場面だけで、宿屋の中で完結する宿泊では呼ばれない。
MOD が泊まれる場所を足すとここを通るので、フックして `AttributeError` だけ捕捉し、先へ進める。
画像が変わらないだけで、描写も好感度の変動も走る（捕捉しないとその先の処理がどれも走らない）。

インストール先には無い。
Epic 版の `instantale.exe` の隣に `saves` も `worlds` も無かった。

`image_src` は書いた機械の絶対パスで入っている。
別の機械で作られた世界を持ってくると、他人のユーザー名を指したまま存在しない（ある世界では 95人中 93人が `C:\Users\<ユーザー名>\...` だった）。
`worlds` から後ろだけを残して手元のデータの場所へ繋ぎ直せば見つかる（`323_` の `carryover.local_path`）。

ゲーム自身も、その人物に話しかけたとき（会話の始まり）に経路を手元の場所へ繋ぎ直し、それを保存する。
読み込みのときにまとめて直すことはしない。
2026-10-06 に、別の機械で作られた世界で2回確かめた。

- 向こうの経路のままの人物に話しかけると、会話の画面が出た時点で手元の経路になっていた。画像は作り直していない
- 世界の 98 人のうち手元の経路は 11 人で、ほかは向こうのユーザーフォルダのままだった。11 人がみな会話した人物かは数えていない

仲間に入るのは会話の中（「雇いたい」）なので、MOD なしのゲームの仲間は加わる前に必ず直っている。
向こうの経路のまま仲間に居るのは、会話を経ずに名簿へ入れた人物だけで、同梱の MOD はその入れ方をしない。
`add_party_member` を呼ぶのは `336_` の同房の囚人だけで、こちらで新しく作る人物なので、画像の経路は最初から手元のもの。
スクリプトで名簿へ入れて試したときに、ゲーム自身のパーティー欄の顔が白い枠になり、`404_` の立ち絵が場面を覆う白い板になった（VERIFICATION_LOG.md §2.90）。
発生が限られるので、`404_` は手当てしていない（2026-10-06 の判断）。

`face_image.png` の大きさは揃っていない。
実データ194件のうち 144件が 165×165、40件は 32×64、残り10件はまちまち。

#### 施設は生成されるまで無い。生成されたらギルドと宿が揃う

5世界の非ダンジョンのエリア45件のうち、

- 施設が在る 33件は全件がギルドと宿の両方を持つ
- 残る12件は施設が0件（まだ生成されていない。初訪問で作られる）

「ギルドが無くて宿だけ在る町」は生成されたデータには無い。

#### NPC に装備は無い

5世界 369体の `equipments` は全て空。
持ち物（`inventory`）は 28体（7.6%）が持っている。

#### 世界の一覧の画面は全部の世界のデータを読み、読めないファイルが1つあると落ちる

題の画面の「開始する」（`InstantaleApp.show_world_choice`）は、押すたびに `scripts.hud.hud_world_choice:WorldChoiceScreen` を作り直す。
`WorldChoiceScreen.__init__` の中の順（2026-12-12 の実機。読んだ辞書を、引いた鍵を記録する辞書に替えて測った）:

1. `worlds\` に無い同梱の初期世界を `presets\worlds\` から写す（`ensure_preset_worlds_installed`）。
   フォルダを退避してから一覧を開くと、同じ中身のフォルダが出来ていた
2. `worlds\` のフォルダごとに `world_data.json` を読む。
   読むのは `scripts.save_codec` の `read_json_with_obfuscation_fallback` で、画面のモジュールが同じ名前で取り込んでいる。
   `world_data.json` の無いフォルダは読まない
3. 読んだ辞書の `language` を見る（`in` で有無を見てから引く）。
   表示言語と違う世界はそこで終わりで、一覧に出ない
4. 合う世界は `world_data` の `name` を引き、`saves\<世界名>\savedata.json` が在れば同じ関数で読んで `player_data` の `name` を引く

表示言語の違う世界（一覧に出ない世界）も 2. で読まれる。
同梱の初期世界は言語ごとに在るので、遊んでいない世界のファイルもここで読まれる。

読み込みの関数は、素の JSON としても XOR を外した JSON としても読めないと `ValueError`（「セーブデータの読み込みに失敗しました」）を投げる。
`__init__` はこれを受けず、メインスレッドの例外としてゲームが終わる。
中身が全部 0 のバイトの `world_data.json` を置いたフォルダを1つ足すと、ほかの世界が読めていても「開始する」で終わった。
セーブの側も同じ関数で読むので、`savedata.json` が読めないときも同じ。

`language` がどの表示言語とも合わない辞書を 2. で返すと、ゲームはその世界を 3. で飛ばし、セーブも読まない。
`152_fix_small_bugs` はこれで読めない世界を飛ばす（VERIFICATION.md §3.154）。

### 2.32 主人公が死んだ後、同じ世界で新しい主人公を作れる（セーブは `world_data.json` から組み直される）

セーブは世界に1つ（`saves\<世界名>\savedata.json`。§2.31）。
主人公が死ぬと、同じ世界でもう一度主人公を作って遊べる。
そのときゲームは `savedata.json` を `worlds\<世界名>\world_data.json`（骨格）から組み直す。
NPC の記憶も進みも無い、初期化された同じ世界になる。

実セーブで見えたこと（世界A。前の主人公のバックアップは `backups\` の zip 12本）:

| | 前の主人公（A） | 新しい主人公（B） |
| --- | --- | --- |
| `player_data.name` / `experience_level` / `age` | 主人公A / 80 / 25 | 主人公B / 1 / 23 |
| `world_data.days_elapsed` | 2175 | 390（`world_data.json` 側の値） |
| `index.facility` / `index.item` | 317 / 62 | 318 / 90 |
| `game_variables.quest_log` | 27件 | 0件 |

周回を見分ける id はセーブに無い。
`player_data` の項目で作成時から変わらないように見えるものも、遊んでいる間に変わる:
`original_ability_scores` は Lv1 → Lv60 の間に1度変わり（12本のうち最初の1本だけ別の値）、`age` は 22 → 25 に進む。
変わらなかったのは `name` / `category` / `look_description` / `image_src`。
`memory.brief_summary` は Lv80 でも「ゲーム開始」のまま。

ゲームの入口は3つ:

| 入口 | 何か | 根拠 |
| --- | --- | --- |
| `InstantaleApp.load_game_new(world_name)` | 続きから（タイトルのロード） | `224_` が6回のロードで前後を測った（VERIFICATION.md §1）。`107_` / `110_` / `120_` がロード地点としてフックする |
| `scripts.hud.hud_charamake:CharacterCreateScreen.start_story(instance)` | 作成画面の確定 | `214_` がフックした |
| `InstantaleApp.start_game(world_name)` | 作成から呼ばれる | `123_` がフックする。続きからは通らない（VERIFICATION.md §3.129。呼び元は作成の後の `create_world.py` の `fade_out_step` だけ） |

`start_game` の中の順（VERIFICATION.md §3.129・`214_` の記録）:

1. 作成画面の `scripts.create_world:CharacterVM.to_dict()` を呼ぶ。
   戻り値に新しい主人公の `name` がある
2. 骨格からセーブを組み、`World.__init__` を通す。
   このときのセーブにはまだ主人公の名前が無い（ローダは 1. の名前で周回のキーを補う。TECH.md §5.4）
3. 主人公の `Character.__init__`

ゲームを閉じずに作り直すと、`start_game` に入った時点の `app.player` はまだ前の主人公を指している。

骨格の NPC の持ち物には、MOD が仲間に持たせた品（`407_` の初期装備）が入っていた。
新しい主人公の世界でも、その NPC の持ち物に装備されないまま残る。

同じ理由で、MOD が骨格（`app.world_dict`）の名簿（`adventurer_npcs`）・居場所（`current_area` / `current_location`）・レベル・好感度を書き換えると、次の主人公の世界がその値から始まる。
その周回だけの変化はセーブの側にだけ書く（ローダの `npcs.save_stores` / `set_location`、`npcs.enroll(..., skeleton=False)`。VERIFICATION.md §3.53）。
好感度は、v1.22.0 までの `npcs.set_affinity` と v1.24.0 までの `npcs.make_npc` が骨格にも届かせていた。
骨格には、関係の印（`同行中` など）・会話の回数・会話と出来事の記録（`current_log` / `life_log`）・依頼のダンジョンに居る居場所も残っていることがある（世界5つで確認）。
残っていたのは、ほとんどが遊んでいる途中に作られた街の住人と、版9までの `320_` が募集したと見られる冒険者で、記録の日付は作られた頃に固まっている。
ゲームは、遊んでいる途中に生成したものを骨格とセーブに同じ実体（同じ辞書・リスト）で入れ、読み直すまでの変化が両方に届く（MOD なしで測った。VERIFICATION.md §3.161）。
同じ実体になるのは、未生成の街に着いたときの人物の辞書まるごと・街の `nodes`・`adventurer_npcs`・`quests`・依頼とそのダンジョン、初めて話す人物の詳細の生成のときの `skills`・`image_src`、店の品揃えの生成のときの `config` の `goods`、闘技場の相手の生成のときの `config` の `enemy_data` の中。
どの場面でも、各街の空のリストと人物の `equipments`・`memory` の空のリストが合わせて同じ実体になる。
採番カウンタ（`index`）は、最初の保存の後ずっと同じ実体。
読み込みの直後と新しい主人公の開始の直後は、同じ実体は無い。
仲間の持ち物が骨格に入るのも、その街に着いた回のうちに雇ったときだけ（生成済みの街の仲間の持ち物はセーブにだけ入る）。
`152_fix_small_bugs` が保存の直前に骨格の側を写しに替える（`index` は除く）。
前から居る住人との会話と詳細の生成では、骨格に跡は入らなかった（VERIFICATION.md §3.53）。
骨格の値は、遊ぶ人がセーブエディタなどで意図して書いたものかもしれず、残った記録とは見分けられない。
ローダは骨格のこれらを書き換えず、新しい主人公の世界に初めから入っていたときにログへ1行出す（`npcs.install_trace_notice`。TECH.md §3.2.3）。

MOD の保存データ（`state\<MOD>\`）を世界名だけで引くと、前の主人公が建てた建物や結んだ契約が新しい主人公に引き継がれる（`331_` の実機。新しい主人公が前の主人公の施設の出資者として迎えられた）。
セーブと同じ寿命のものは 世界×主人公 で持つ（`state.playthrough_key`。TECH.md §5.4）。
同じ名前で作り直すとキーも同じになるので、新しい主人公を始めるときにローダがその世界の保存データを退避する（TECH.md §5.4「新しい主人公を始めたときの退避」）。

### 2.33 画像生成のバックエンドと出口（`230_` で実測）

画像生成のモジュールは、選ばれたバックエンドの系統だけが import される。
選択は `config.json` の `ai_setting.local_model_setting.sd_backend.name`（§2.12.1 と同じファイル）。
実機で4つを通した。

| `sd_backend.name` | 上位のレイヤー（種類が分かる） | 出口（生成そのもの） |
| --- | --- | --- |
| `sdcpp_cuda` | `image_generation.sdcppcuda.stable_diffusion_manager` | `sdcpp_cuda.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_vulkan` | `image_generation.sdcppvulkan.stable_diffusion_manager` | `sdcpp_vulkan.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_cpu` | `image_generation.sdcppcpu.stable_diffusion_manager` | `sdcpp_cpu.stable_diffusion:StableDiffusion.generate_image` |
| `diffusers_openvino` | `image_generation.diffusers_openvino.stable_diffusion_manager` | `optimum.intel.openvino.modeling_diffusion:OVStableDiffusionPipeline.__call__` |

名前は組み立てられない。
`image_generation.` の下では下線が消え（`sdcpp_cuda` から `sdcppcuda`）、`sdcpp_*` の側では残る。
`diffusers_openvino` の出口はゲームのパッケージの外（optimum）にある。
クラスを属性で持っているのは sdcpp 系の `stable_diffusion_manager` だけなので、4つとも通る方法は、出口のクラスを稼働中の `txt2img_pipe` の型から引くことだけ。

#### 出口は系統につき1つ

実機の生成6回はすべて上の表の出口を通り、`upscale()` と `generate_video()` は0回。
立ち絵の2段階（`generate_image_anime` の 256x512 と `image_to_image_anime` の 512x1024）も同じ出口で、`character_generation_quality = 'highres_upscale'` の「upscale」は `upscale()` ではなく img2img のこと。

引数の名前は系統で変わる。

| | sdcpp 系 | `diffusers_openvino` |
| --- | --- | --- |
| 寸法 | `width` / `height` | `width` / `height` |
| サンプラー | `sample_method` / `sample_steps` / `cfg_scale` / `scheduler` | `num_inference_steps` / `guidance_scale` |
| シード | `seed`（実測は `-1`） | 実測では来ていない |
| img2img | `image_to_image_anime` が `init_image` 付きで同じ出口へ。出口の `strength` の既定は 0.75 | 関数ごと無い |
| LoRA | ゲームが上位のレイヤーと出口の間で `<lora:...>` を足す | 概念が無い（`lora_dir` も `taesd_path` も無い） |

sdcpp 系の出口へ `init_image` を渡すときは、画像の寸法を `width` / `height` と同じにする。
違うと出口の中のネイティブのコードで `OSError('exception: access violation writing 0x0000000000000000')` になる（2026-10-28、24回とも）。
ゲームは落ちず、例外として戻る。
寸法を揃えれば、SD1.5 でも SDXL でも txt2img の部品のまま img2img が描ける。

MOD なしの値（`sdcpp_cuda`、実測）:

| 種類 | 寸法 | サンプラー / steps / cfg | 通る関数 |
| --- | --- | --- | --- |
| 背景 | 1024x512 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| 立ち絵1段階目 | 256x512 | `euler_a` / 20 / 8 | `generate_image_anime` |
| 立ち絵2段階目（img2img） | 512x1024 | `dpmpp2m` / 15 / 7 | `image_to_image_anime` |
| 敵・モンスター | 512x512（1段階だけ） | `lcm` / 5 / 1 | `generate_image_real_lcm` |

画質の設定で立ち絵の経路が変わる。
`highres_upscale` は上の2段階（`generate_image_anime` と `image_to_image_anime`）を通り、`highres_faster` は LCM の処理1回（`generate_image_real_lcm`、512x1024）で描く（実測）。
`highres` は1段目の関数（`generate_image_anime`）の1回で、512x1024 を `euler_a` / 20 / 8 / `default` で描く（2026-11-25 実測。2段目は通らない）。
どの画質でも、立ち絵の工程は `pixel_art_process(絵, pixelation_width=165, pixelation_height=330)` と `reduce_image_colors(絵, 64)` だった（同日、`343_` の呼び方の控え）。
`highres_upscale` の2段目の引数は `dpmpp2m` / 15 / 7 / `karras`・seed -1。
敵・モンスターの画質（`monster_generation_quality`）が `highres` なら、敵も1段目の関数の1回で、512x512 を `euler_a` / 20 / 8 / `default` で描く（同日、`generate_enemy_image` を2体。2段目は通らない）。
`343_` のサンプラーは段で引くので、このとき敵は「LCM の段」でなく「1段目」の値で描かれる。
LCM の処理を通る回はプロンプトに `<lora:LCM_LoRA_Weights_SD15:1>` が入る。

敵・モンスターは立ち絵とは別の経路で、正方形を1段階で描き、サンプラーは背景と同じ LCM（実測 1.5 秒）。
入口は `generate_enemy_image`（`image_generation_creature.py:235` から `generate_image_real_lcm` を呼ぶ）。

背景のプロンプトには出口の時点で `<lora:LCM_LoRA_Weights_SD15:1>` が入っている。
上位のレイヤーの引数には入っていないので、LoRA の付け替えは出口でしか掛からない。

#### パイプラインは1プロセスに1回だけ構築される（最初のワールド選択）

```text
AIManager.set_ai_models (instantale.py:510〜516)   一族を import する行（実測: cuda 510 / vulkan 512 / openvino 514 / cpu 516）
                        (instantale.py:536)        load_sd_pipeline() で建てる
  呼ばれ方: AIManager.__init__ (307) から。さらに InstantaleApp.show_world_choice (782)、ボタンの on_touch_up
```

- 構築はプロセス起動時でもモジュールの import 時でもない。
  `set_ai_models` に入った時点では系統がまだ import されていない（実測4回とも0件）
- import から構築の開始まで 0.27〜0.62 秒（4つの系統・6回の実測）
- 構築そのものは sdcpp 系が 1.2〜1.3 秒、`diffusers_openvino` が 6.3〜7.4 秒
- 構築は manager のモジュール変数を渡す（`sdcpp_cpu` で実測）。
  `model_path_anime` が `model_path` へ、`lora_dir` が `lora_model_dir` へ、`taesd_path` と `vae_path` は同じ名前で渡る。
  `wtype='default'` / `rng_type='cuda'`（CPU バックエンドでも `cuda` のまま渡る）

チェックポイント・TAESD・VAE は、このモジュール変数を構築の前に書き換えれば差し替わる（実機。`taesd_path` を空にして構築し、空のまま `StableDiffusion.__init__` に渡った。VERIFICATION.md §3.65）。

`set_ai_models` に入った時点で `txt2img_pipe` が既に在ると `load_sd_pipeline` は呼ばれないので、構築は1プロセスに1回だけになる。
タイトルへ戻ってワールドを選び直しても、`set_ai_models` は走るのに `txt2img_pipe` の id は前後で変わらない（実測 11 回。`pipe=null` の4回は構築され、既に在る7回は構築されなかった）。
モジュール変数の差し替えを効かせるには、ゲームの起動し直しが要る。

描いた後に同じプロセスで別の部品を構築すると、`StableDiffusion.__init__` の中のネイティブのコードで `access violation writing 0x0000000000000000` になる（2026-10-29、構築できなかったプロセス 8 個のどれも1枚以上描いた後）。
`generate_image` が関数の中で作った進捗のコールバック（exe の平文に `StableDiffusion.generate_image.<locals>.sd_progress_callback`）を `sd_cpp.sd_set_progress_callback` で DLL に登録したまま返り、モデルの読み込みの途中でそれが呼ばれるため。
構築の前に `sd_cpp.sd_set_progress_callback(None, None)` で解除すれば構築できる（`sd_cpp` は部品のクラスのモジュールの属性。VERIFICATION.md §3.65）。
落ちた後に構築し直しを繰り返すと、ゲームの部品の `generate_image` も `access violation reading 0x0000000000000048` で描けなくなる。
構築しなくても、ゲームの外から `generate_image` を `progress_callback` を渡さずに呼ぶと落ちる。
前にゲームが登録したまま消えたコールバックを DLL が呼び、`generate_image` の中で `access violation writing 0x0000000000000000` になる（2026-11-17、一括生成の後に `343_` が差分だけ描いた回。VERIFICATION.md §3.132）。
ゲームは描くたびに `progress_callback` を渡すので、ゲームの呼び方をそのまま使えば起きない。解除すれば描ける。

> バックエンドを切り替えても画質の設定は付いてこない。
> `diffusers_openvino` の manager には `image_to_image_anime` が無いのに、
> `character_generation_quality` が `highres_upscale`（2段階で描く指定）のまま残ると、
> ゲーム自身が `UnboundLocalError: local variable 'generated_image' referenced before assignment`
> （`image_generation\diffusers_openvino\image_generation_creature.py:83`）で落ちる。
> 同梱の初期テンプレートはこの系統に `lowres_faster` を組み合わせている。
>
> この系統は形を固定して変換したモデルを回すので、
> 出口へ渡す寸法を変えるとモデルの作り直しが走る。
> 背景を 1024x512 から 1536x768（画素 x2.25）にした実機では、
> RAM を使い切って SSD へページングを始めた。
> 1152x576（画素 x1.27）なら 15.1 秒で通る（MOD なしの 1024x512 は 10.5 秒）が、
> 通った回も RAM は伸びたまま、ゲームを閉じるまで戻らない。
> 寸法ごとに作り直したものが常駐すると読める。

> 別配布の画質強化 MOD（`stable-diffusion.dll` のプロキシ）が入っていると、
> この出口の後ろでもう一度書き換わる。
> そちらのログ（`InstantaleSDMod\proxy_resize.log`。以前の記録）では、
> 出口の `euler_a` / 20 / 8 がプロキシ側で `dpm++2mv2` / 15 / 5 になっていた。
> 上の実測はプロキシが入っていない状態で記録したもので、
> 3つのバックエンドとも `stable-diffusion.dll` は退避されている `-real.dll` とハッシュが一致していた
> （入っているかどうかはこの比較で分かる。`-real.dll` の有無では分からない）。

### 2.34 画面左下のアイコンの列（`icon_button_layout`）

画面左下の能力値の欄の下端に、ゲーム自身のアイコンが4つ並ぶ。
2026-10-10 に世界Fで、ウィンドウ 1980×1080（dpi 96）のときの値を読んだ（読むだけ）。

| 番号 | 画像（`Assets/images/icons/interface/`） | 開くもの | `pos_hint` |
| --- | --- | --- | --- |
| 0 | `dark_icon_inventory.png`（袋） | 持ち物 | `{'x': 0.07, 'y': 0.03}` |
| 1 | `dark_icon_book.png`（本） | タイトルに戻るなどの設定 | `{'x': 0.30, 'y': 0.03}` |
| 2 | `dark_icon_scroll.png`（羊皮紙） | キャラ情報 | `{'x': 0.53, 'y': 0.03}` |
| 3 | `dark_icon_hammer.png`（ハンマー） | クラフト | `{'x': 0.76, 'y': 0.03}` |

- コンテナは `InstanTaleHUD.icon_button_layout`。
  FloatLayout で、`size_hint` (1, 1)。
  このときは pos (39.6, 37.8)、大きさ 396×332.6 で、親（FloatLayout。能力値の Label と並ぶ）と同じ領域
- ボタンは `icon_buttons`（HoverableButton）。
  `size_hint` は (None, None)、大きさは 40×40 の固定。
  画像は `normal_image` / `hover_image` / `click_image` の3枚（`_hover` / `_click` の付いた名前）で、`icon_button_images` にも同じ組がある
- 押下は `set_icon_button_callback(icon_index, callback)` で番号ごとに登録され、`InstantaleApp.on_icon_btn_press(icon_index)` に届く（`out\recon\game_modules.txt`）
- 位置は比率（`pos_hint`）、大きさはピクセルの固定値。
  ウィンドウを狭めると間隔だけが詰まる。
  1980 幅では間隔が 51px、ハンマーの右から欄の枠までが 55px 空いている
- `116_ui_party_expand` は `icon_buttons` を「触らない相手」に数えている（`panel.py` の `game_buttons`）
- ボタンの型は `scripts.hud.new_hud:HoverableButton(normal_image, hover_image, click_image, **kwargs)`（ButtonBehavior ＋ `NearestNeighborImage`。リコンの一覧）。
  画像は `source` を差し替えて切り替える
- ホバー時の画像は、ボタン自身ではなく HUD の画面（`Screen 'hud'` の `on_mouse_pos`。`Window.mouse_pos` にバインドしてある）が切り替える。
  切り替えるのは自分の4つだけで、同じ型のボタンを列に足しても、ホバーの出入りは届かない（2026-10-10 に `Window.mouse_pos` を動かして確かめた）。
  `is_popup_window_opened` / `is_button_enabled` / `is_adding_text` / `in_battle` / `disabled` のどれを立てても、ホバーすれば切り替わった
- `on_press` で押下時の画像、`on_release` でマウスが上にあればホバー時の画像、外れていれば普段の画像になる（型が自分で切り替える）
- 押すと効果音が鳴る。
  音は `Assets/sounds/sounds/ui/常時/` の `アイコン_鞄.wav`（持ち物）・`アイコン_キャラシート.wav`（キャラ情報）・`アイコン_クラフト.wav`（クラフト）。
  キャラ情報は開くときだけ鳴り、閉じるときは鳴らなかった（開いて閉じて1回）。
  鳴らす関数は `app.sound_manager.play_sound_from_src(app, パス)`

### 2.35 キャラを作る画面のランダム作成は世界を渡さない。画像の前置きには medieval が付く（`143_` の作業より）

キャラを作る画面は `scripts.create_world:StoryApp(screen_manager, start_game_callback, world_name, generate_character_image_callback)`。
世界名は受け取っていて、`self.world_name` に持つ（2026-10-11 の実機。ランダム作成のボタンの押下のラッパーで読めた）。
`StoryApp` は Kivy の `App` の子クラスで、画面は渡された ScreenManager（ゲームの app の `root`）の `character_create`。
作成画面が出ている間は `root.current` が `'character_create'`、左下の「戻る」を押すと `'world_choice'`（世界の一覧）になる。
「戻る」は `InstantaleApp.return_to_title` を通らない。
立ち絵は `generate_character_image_callback`（画像生成のモジュールの `generate_character_image(world_name, name, category, prompt)`）で、世界の立ち絵のフォルダ `characters\<名前>` に描かれる（2026-11-18 の実機）。
ランダム作成（`on_dice_press` → `generate_random_character`）が呼ぶのは `scripts.llm.llm_manager_character_create:create_character(talent_point_left)` で、引数は才能点だけ。

`output_data\unknown\unknown\create_character\` の4件（2026-09-20〜10-11）で見たプロンプト:

- system は「あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』のキャラクター生成AIです。」の1文
- user は「**1体のプレイヤーキャラクター**を**ランダムに**生成してください」で始まり、才能点・年齢・能力値・スキル・特質の決まりと「[medieval, masterpiece, high quality, full body, standing, black background] は自動で追加される」が続く
- 世界の名前・概要・情勢は入っていない。
  保存先も世界名と主人公名の階層が `unknown`
- 4件とも、北方の出の傭兵で、顔に傷があり、革か鉄の鎧を着ていた（うち2件は元坑夫）

ランダム作成の返答から約1〜2秒後に、`create_look(name, gender, profile, look)` が続いて送られる（4件とも。`create_look\` の時刻）。
日本語の外見文から category と立ち絵の英語の要素（8要素以下）を作り直すリクエストで、system は「世界観と背景に基づき」と言うが、渡すのは名前・性別・出自・外見だけで、世界は入っていない。
頭に `[medieval, masterpiece, high quality, full body, standing, black background, {category}]` を足すと書いてある。
主人公の立ち絵に使われるのはこちらの要素（ランダム作成の返答にも `image_generation_prompt` があるが、立ち絵のフォルダの `prompts.json` に載っていたのは `create_look` の要素だった。2026-10-11）。

作成画面のスキル・特質の枠から生成するときは `create_skill(character_data, skill_request)` / `create_trait(character_data, trait_request)`。
どちらも世界を渡さない。
プロンプトは exe の定数で読んだ（記録は無い）:

- system はどちらも「あなたは大人向けの無骨で無慈悲なダークファンタジーRPGのキャラクター生成AIです。」で始まり、「**キャラクターに追加する1つのアクティブスキル**を生成してください」/「**キャラクターに追加する1つの特質（…）の獲得に必要な消費ポイント量**を生成してください」と続く
- user は「【キャラクターのデータ】- …」と「【スキルのリクエスト】- …」/「【特質のリクエスト】- …」
- スキルの属性の例は「火、水、毒、闇など」（ランダム作成のプロンプトも同じ）
- 特質の【その他】は「この世界の誰もが魔法、精霊、神、悪魔、自然の力を借りた大いなる術を唱えられるわけでは無し、…」で、魔法のある世界を前提にしている

セーブの主人公の特質（`player_data.traits`）は `name` / `description` / `severity` の3項目だけ（4つの世界で確かめた。2026-11-13）。
`severity`（-10〜+10）は、`create_trait` が返す才能点の消費・取得量で、作った後に読む処理は見つからなかった。
リコンで見つかった特質の関数（`StoryApp.generate_trait` / `delete_trait` / `TraitPopup` など）は、どれも作成画面の中のもので、遊んでいる間に特質が増える・減る経路も無い。
説明の文は会話・戦闘・依頼の30種以上のリクエストに載るが、数値には効かない。
`346_` が特質を能力値と値段の効果に置き換える（VERIFICATION.md §3.130）。

ウィンドウの「生成」をスクリプトから押しても（`click`・`on_press` / `on_release` の発火とも）リクエストは送られなかった（2026-10-11）。
押下の先は測っていない。

作成画面の特質の持ち方とウィンドウ（`246_probe_charamake_traits` と読み取りのスクリプト。2026-11-14）:

- 作成中のキャラは `StoryApp.character_vm`（`CharacterVM`）。
  値は Kivy のプロパティで、`vars()` には出ない（`properties()` で読む）。
  欄は `name` / `gender` / `age` / `backstory` / `look_description` / `category` / `gold` / `point_use` / 能力値6つ（`attribute_*`）/ `skill_1` / `skill_2` / `trait_1`
- 特質の欄は `trait_1` の1つだけ。
  `TraitVM` のプロパティは `name` / `description` / `severity`、`to_dict()` はセーブの `player_data.traits` の1件と同じ形。
  ランダム作成が特質を2つ返しても（Haiku の見本で 80件中8件）画面に載るのは1つ。
  ランダム作成で特質が空になることもある
- 特質の枠は `scripts.hud.hud_charamake:TraitButton`（1つ）。
  押すと `TraitPopup`（`ModalView`、625×500）が開く。
  中身は名前の `TextInput`・説明の `TextInput`（どちらも書き換えられる。`trait_popup_name` / `trait_popup_description`）・「削除」「生成」のボタン・「消費ポイント: n」の `Label`（`trait_popup_point_label`）。
  フォントは `MisakiGothic` の 20
- ウィンドウの説明には表示用の改行（`insert_newlines`）が入る。
  `trait_1.description` には入らない
- ウィンドウの「生成」は、ウィンドウの名前と説明をリクエストにして `create_trait` で特質を作り直し、`trait_1` を書き換える。
  ウィンドウは開いたまま中身が変わる（2026-11-14 の実機。名前と説明を入れてから実際の押下で通った）
- 主人公の居る世界のカードは「開始する」の一覧でも続きの読み込みになる。
  作成画面へは主人公の居ない世界のカードから入る

ランダム作成に渡る才能点（`talent_point_left`）は、貯まっている才能点（`common_savedata.json` の `talent_point`）そのもの。
手元では 2497 で、プロンプトは「10 で貧弱・30 で一端の冒険者・60 で名の知れた実力者・150 で伝説」「概ねスキル・能力・年齢で 1/3 ずつ」と目安を書く。
13 件の返答では、能力値の補正は +5 まで、スキルは1つで有用度 5〜26、年齢は 31〜46 に収まった（使えるのは 2172〜2497 点）。
年齢の目安は 44 歳が 0 点で、若くするほど高い（40 歳 1・33 歳 4・30 歳 7・25 歳 23・20 歳 66。45 歳から上は1歳ごとに1点戻る）。
若さに払う点の見返りは、宿の休養などで回復に掛かる期間が短いこと（宿泊の月数は年齢の変動式。§2.17 の「宿泊の流れ」）。
若いほど1回の活動の周期が短くなり、寿命までに遊べる回数が増える。
画面が実際に数える式（`StoryApp.set_point_use`）は読めない。
数えた結果は作成画面の「残り才能: 2497(-61)」の文字にだけ出る（括弧の中がこのキャラの使う点）。
`StoryApp` は残りを属性に持たない（在るのは `talent_point` / `get_talent_point` / `set_point_use`）。
物語を始めても、貯まっている才能点は減らなかった（2026-10-11、使う点 31 のキャラ。`common_savedata.json` が 2497 のまま）。
プロンプトに「およそ N 点使う」と目安を足しても、生成 AI は能力値・スキル・特質に 10〜30 点ほどしか使わなかった（6回。VERIFICATION.md §3.93）。

#### 画像の前置き（`image_generation.<方式>.image_generation_creature` / `image_generation_background`）

立ち絵も背景も、要素の前後にゲームの決まった文字列が付く（exe の定数と、描いたフォルダの `prompts.json`）。

| 画像 | 前 | 後 |
| --- | --- | --- |
| 人物（`generate_character_image(world_name, name, category, prompt)`） | `full-body, masterpiece,high quality, detailed face, medieval, dark fantasy, watercolor, standing,shabby, ` ＋ category | `empty background,black background,wallpaper` |
| 背景（`generate_background_image(world_name, location, prompt)`） | `masterpiece, best quality, watercolor, fantasy setting, medieval, highly detailed, ` | なし（否定に `photoreal, modern, urban, ...`） |

プロンプトが「自動で足す」と書く一覧（`[medieval, masterpiece, high quality, full body, standing, black background]`）は実際の前置きと同じではない。
人物は組み立てた文を `prompts.json` に書いてから、方式ごとの描く関数（`generate_image_anime` / `generate_upscaled_image_anime` / `generate_image_real_lcm` など。最初の引数が前置き込みの文）を呼ぶ。
背景は `generate_and_save_background(world_name, location, positive_prompt, negative_prompt)` が `prompts.json` を書いて描く。
背景のプロンプト（`background_image_creator`）の system は「あなたは中世ファンタジーRPGビジュアルノベルの背景画像の生成担当です」で始まる。

場所の絵は、依頼の行き先なら主人公が着いたときに、次の順で描かれる（2026-12-10 の実機）。

1. `scripts.llm.llm_manager.background_image_creator_new_2(エリアの名前, None, "<エリアの名前> - 入口", "")` が、プロンプトの語の並びを `prompt` に持つ pydantic の値を返す
2. 語を `, ` でつないだ文字列を `generate_background_image(world_name, "<エリアの名前> - 入口", prompt)` に渡す。
   並びのまま渡すと `['…', '…']` の形で `prompts.json` に書かれる
3. 戻り値は `worlds\<世界名>\backgrounds\<場所の名前>\image.png` のパス。ファイルがもうあれば、着いたときに描かない

`入口` はゲームの訳の表にある語で、場所の名前も表示の言語になる（英語は `- Entrance`、ロシア語は `- Вход`、繁体字は `- 入口`）。
どちらの関数も裏のスレッドから呼べる（ローダの `imagegen.draw_background`。TECH.md §5.11）。

敵・モンスターの画像は `prompts.json` を残さず、前置きは見ていない。

NPC を作るリクエスト（`create_settlement_detail` など）は `【世界のデータ】` に世界の概要と地図の構造を載せている。
渡していないのは主人公を作る2つだけ。

世界の文の場所は `world_dict["world_data"]` の `overview`（概要）と `story.world_situation`（情勢）。
作成画面の時点の `app.world_dict` は作成中の世界ではなかった（2026-10-11 の実機。9回とも世界名が食い違った）。
`143_` は画面が受け取った `world_name` で `worlds\<世界名>\world_data.json`（§2.16 の XOR）を読む。

### 2.36 プロンプトにハードコードされた世界観（`144_` の作業より）

`output_data` に残るリクエストを種類ごとに1件ずつ（いちばん新しいもの）読んだ（2026-10-11。ゲームのリクエスト 58種と MOD のリクエスト 17種）。
世界に関係なく同じ文が入るもののうち、ジャンルや世界の暮らしを決めているものは5種類あった。

**役の一文。** ゲームのリクエストの 29種が「あなたは」で始まるジャンルの一文を持つ。
書き方は次のとおり。

| 書き出し | 例 |
| --- | --- |
| `あなたはダークファンタジーTRPGの〜` | 語り（`quest_starter` / `quest_summarizer` / `quest_referee_event_resolve` / `field_event_evaluator` など）・休暇・訓練・内部処理（`life_detail_setter`） |
| `あなたはダークファンタジーRPGの〜` | NPC の生成（`master_ai_npc_generater` / `npc_detail_generater` / `guard_npc_generator` / `colosseum_enemy_generator`）・語り（`narrator` / `narrator_initial`）・世界と町の生成 |
| `あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』の〜` | ランダム作成（`create_character`） |
| `あなたはいわゆる大人向けのダークファンタジーRPGの〜` | `create_look` / `check_illegal_content` |
| `あなたは中世ファンタジーRPGビジュアルノベルの〜` | 背景（`background_image_creator`） |
| `あなたはダークファンタジーTRPGシステムのベースモデルとして` | `quest_referee_with_free_action` |

同梱の MOD にも同じ書き出しをコピーしたものがある（`300_` / `330_` / `331_` のプロンプト）。
29種のうち20種は、リクエストのどこにも世界の情報（`世界の概要`・`【世界の情報】`・`world_overview`）が無い。
語り・依頼の進行と要約・休暇・訓練・NPC の詳細・背景・キャラの審査がそれで、生成 AI が知る世界観は役の一文だけになる。

**会話の調子。** 会話の4種（`conversation_facilitator` など）の「この世界は救いのないダークファンタジーであり、優等生的・現代的な言い回しや不要な気遣いはしない。」は、ゲームの文ではなく `111_` の同梱ルール（`llm_replacements.default.txt` の「生成文言改変」）が足している。

**許可の理由。** 会話・自由行動（`master_ai_facilitator`）・世界の審査（`check_world_content_violation`）が「ダークファンタジーであるため、窃盗、暴力、暗殺、戦闘などの犯罪行為は許可する。」と書く。
キャラの審査（`check_illegal_content`）は「ダークファンタジーであるため、殺人者、盗賊、奴隷、生贄などの設定は許可される。」。

**【共通世界観】。** 世界の生成（`create_world_overview`）・ストーリー（`create_story`）・町の生成（`create_settlement_detail`）が同じ塊を持つ。
後ろに「- エリア:」の項が続くのは町の生成だけで、世界とストーリーの生成では冒険者の項の後にすぐ【予め指定済みの設定】【手順】が来る（ストーリーの方は項の中に改行もある）。
冒険者の項は「この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。社会的立場は低いし…元奴隷。そして多くは…死ぬか、何らかの後遺を負って引退する。…」で、エリアの項（エリアごとに拠点が1つ）はゲームの仕組みの説明。

**画像の前置き。** §2.35 の表。
人物の `medieval, dark fantasy, ... shabby`、背景の `fantasy setting, medieval` と否定の `modern, urban`。

---

## 3. 調査手法

純粋関数は総当たりで定義域を割り出す。
副作用の無い参照関数なら、稼働中のプロセスで直接呼んで有効域を特定できる（`get_npc_employ_price` は `0..150` を走査して `0..76` と判明）。
引数に使える値も同じ方法で確定できる（実在 id を渡して例外の出ない値を探す
＝ `QuestChoiceManager` の `'settlement_quest'`）。再現を待つより速い。

同じ方法で「その MOD がまだ要るか」も測れる。
MOD がラップする前の元の関数を保持しておき、注入のたびに総当たりして上流の状態を記録する（`101_` の `upstream:` 行。§1.5）。
能動的に起こせないバグほど、この形でしか判定できない。

- 判定に使わず記録するだけにする。
  「落ちなくなった」の一度の観測で MOD が自動的に無効になると、測り方が間違っていたときに、気付かれないまま修正が外れる
- 副作用のある対象には使えない（`place_existing_item` はマスを占有するので総当たりできない）。
  そういう防御的な MOD は発火したら記録する形にして、記録が出ない状態が続いていることを証拠にする

ゲーム自身のヘルパを探すと、値を自分で決めずに済む。
`targets.txt` を `clamp` / `max` / `validate` / `generate` / `get_` で検索する。
修正が「ゲーム自身が別経路で行う処理を、抜けている経路へ適用するだけ」で収まれば、余計なバランス調整をせずに済む。

ゲーム自身が作った `PhaseSpec` を読む。
コンストラクタが実際に受け取っている引数が入っているので、引数に使える値を推測しなくてよい。

属性エラーは `__getattr__` トリップワイヤで捕まえる。
Python は通常のルックアップが失敗した後にのみ `__getattr__` を呼ぶので、呼ばれた時点がクラッシュの発生箇所になる。
挙動を変えずに読み手のフレーム・行番号・ローカル変数が取れる。

dict は値ではなくキーとキーの型を記録する（`frames.repr_value`）。
`KeyError` の原因究明で効く。
ただし「在るか」ではなく「何か」を見るなら値ごと出すこと（既定の要約はトレースバック向けで、`is_dead` の真偽が読めなかった実例がある）。

状態は変化だけを高頻度で拾う。
20Hz で見て変わったときだけ書けば、量を増やさずに非同期処理の途中経過が取れる。

プロンプト関係は `output_data/` で実データ検証できる。
ゲーム自身が LLM へ送信した `messages` を保存している（12,067件・66マネージャ種）。
プロンプトを触る MOD は、ゲームを起動せずに全件へオフラインで通してから注入できる。
ただし `111_` を入れてからの記録は、その適用後のもの（VERIFICATION_LOG.md §2.43）。

症状の側から判定条件を書く。
どの経路が壊しているかを突き止めなくても直せることがある（鳴っている音を pygame に聞く、`quest_type` に使える値を知らずに済ませる）。

低頻度バグは再現を待たない。
正常呼び出しからデータを取る計測を先に設計する。

オフライン検証は偽の app / `PhaseSpec` / マネージャ / Clock で組む。
偽の `on_button_press` も本物と同じ形にする（`getattr(__main__, cls_name)(app, *args)` を組んで `process_choice` に渡す）。
スタックを見て判定する MOD は、テストも本番と同じ呼び出し元から呼ぶ形にする。
