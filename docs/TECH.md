# TECH: MOD 開発リファレンス

Instantale（Epic版 / Nuitka standalone / CPython 3.10）に外部から Python を注入し、実行中のゲームを monkeypatch する仕組み。
これから MOD を書く人のための資料。

## 0. この文書の位置

| 文書 | 何が書いてあるか |
|---|---|
| TECH.md（本書） | このローダで MOD をどう書くか。事実とルール。他のゲームにも通じる話 |
| [GAME.md](GAME.md) | Instantale が何をしているか。このゲーム限定の事実 |
| [README.md](README.md) | 遊ぶだけの人向け。ローダと GUI の使い方 |
| `en/` | 英語版。原文と同じ名前で置く（[en/README.md](en/README.md)・[en/TECH.md](en/TECH.md)・[en/GAME.md](en/GAME.md)・[en/MODS.md](en/MODS.md)・[en/MODLIST.md](en/MODLIST.md)・[en/CONTRIBUTING.md](en/CONTRIBUTING.md)）。節の番号を原文と揃えてあり、リリースごとに原文の後を追う（§2.7）。VERIFICATION は日本語だけ |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 作った MOD を同梱に入れてほしいとき。ライセンス・送るときに揃えるもの・取り込みで何が起きるか |
| [MODS.md](MODS.md) | 同梱している MOD 一本ずつの説明・設定・困ったとき。`tools/build_mods.py` が各 MOD の `DOC.md` を結合して作る |
| [MODLIST.md](MODLIST.md) | 同梱 MOD の早見表。`tools/list_mods.py` が `mod.json` から組む |
| [VERIFICATION.md](VERIFICATION.md) | 検証状況・未確認項目の目次・運用の取り決め（§1 / §3 / §4） |
| [VERIFICATION_LOG.md](VERIFICATION_LOG.md) | 実機・実データでの検証記録の目次（§2） |
| [verification/](verification/) | §2 と §3 の本文。1節1ファイル（`§3.88` は `3.88.md`）。目次と本文の § のリンクは `tools/build_verification.py` が組む |

GAME.md と分けているのは、ゲームが更新されて食い違うのはあちら側だけだから。
同じ理由で置き場所を決めてある:

| 内容 | 置き場所 |
|---|---|
| 事実とルール（ローダの作法） | 本書 |
| 実機で確かめた「ゲームがどう動いているか」 | `ui.py` / `frames.py` と GAME.md |
| 遊ぶ側から見た1本ぶんの説明・設定・困ったとき | その MOD の `DOC.md`（§2.7） |
| 個々の MOD の設計判断 | その MOD の入口ファイルの docstring |

> 節番号は他の md とソースから参照されている。欠番になっても詰めない。

### 目次

| 項目 | 節 |
|---|---|
| なぜ注入方式なのか / ファイル構成 / 探索と適用順 / 注入のタイミング / ログの世代管理 | §1 |
| 検査・オフライン検証・注入のコマンド / CI / 開発中の MOD / MOD の文書 | §2 |
| 初めて MOD を書く（対象名の入手 → テンプレート → 検査 → 注入 → 確認） | §3.0 |
| 最小の形（`mod.json` と `ctx`）／`safe=True` | §3.1 |
| 適用順と依存の宣言／複数 MOD の重なり／非表示にする方法 | §3.2 / §3.3 |
| `apply()` が何度も呼ばれる理由と書き方（保留・世代・`on_ready`） | §3.4 / §3.5 / §3.6 |
| レジストリ／設定／API 番号／解除の方法／`out/` と `state/` | §3.7 〜 §3.11 |
| MOD 同梱の設定画面（`"tool"`。設定ダイアログに収まらない設定） | §3.12 |
| Nuitka で効くもの・効かないもの | §4 |
| 画面・選択肢・会話・LLM・世界ごとの保存データ・背景ワーカー・MOD が持つ NPC と施設・アイテムの値段の既製部品／作業スレッドが死んだときの待機／ゲームの更新の監視／タイトル画面の版の1行／人物の状態の読み方／ディスクのセーブと世界の骨格の読み方／MOD の文の訳（多言語化） | §5 |
| 注意点の一覧（守るべきルール） | §6 |
| 近い手法の既存 MOD を探す | §7 |
| このローダでできないこと | §8 |

---

## 1. 仕組みと構成

### 1.1 なぜ注入なのか

ゲームは Nuitka standalone ビルドで、純 Python モジュールは全て
`instantale.exe`（716MB）内にネイティブコード化されている。
`.pyc` は無く、逆コンパイルもファイル差し替えもできない。

一方 CPython ランタイムは `python310.dll` として動的リンクされたままで、C-API 1607 関数がエクスポートされている。
そこで既に走っているインタプリタにコードを流し込む:

```c
PyGILState_STATE s = PyGILState_Ensure();
PyRun_SimpleString(bootstrap);
PyGILState_Release(s);
```

これを 74 バイトの x64 スタブとして `VirtualAllocEx` + `CreateRemoteThread` で実行する。
C コンパイラと管理者権限は要らない。
ゲームフォルダは読むだけ。
注入されたコードは `instantale_modloader.boot()` を呼び、`runtime/mods/` の各フォルダを `load_order.json` の順に適用する。

> 流し込むコードは、ゲームの `__main__` に名前を残してはならない。
> `PyRun_SimpleString` はゲームの `__main__` の辞書でその文字列を実行する。
> モジュール階層に `import` や代入を書くと、
> 本体がその名前に束縛していたものを上書きする。
>
> 例えば `import sys, os, datetime, traceback` の1行は、
> 本体の `from datetime import datetime`（クラス束縛）をモジュールで上書きする。
> すると本体の `make_crash_log` が
> `AttributeError: module 'datetime' has no attribute 'now'` で落ち、
> 注入したセッションでは `crash_log.txt` も送信も止まる（VERIFICATION.md §3.33）。
>
> いまは全体を関数に入れてあり、モジュール階層に残るのはその関数ひとつだけで、それも `del` する。
> `tools/tests/test_injector_bootstrap.py` が `ast` でその構造を検査している。
> 平らに書き直したくなったら先にあの検査を読むこと。

### 1.2 ファイル構成

```text
InstantaleModLoader.bat   GUI を開く（配布物で唯一の入口）
make_dist.bat             配布物を dist\<版>\ に組む（full・lite・assets の3つの zip。大きいアセットのハッシュを runtime\assets.json に書く）
tools/gui.py              MOD 一覧・適用順・有効/無効・設定・追加・起動と注入・結果表示
tools/watch.bat, watcher.py  ゲームの起動を監視して自動注入（GUI 無し）
tools/injector.py         PE解析 → x64スタブ → CreateRemoteThread（--unload で解除する）
tools/logrotate.py        out/*.log と *.jsonl の世代管理（注入 = 1世代の境目）
tools/check_mods.py       静的検査（デコレータ・宣言と実体のずれ・訳の表とソースのずれ）
tools/i18n_extract.py     訳の表（lang/<言語>.json）をソースの原文に揃える・照合する（§5.17）。check_mods が判定を共用
tools/prompt_map.py       exe からプロンプトの地図（data/prompt_map.json）を作る（§5.18）。ゲームの版が上がったらリコンの後に回す
tools/check_tool_screens.py  同梱の設定画面を実際に開いて撮る（§3.12）。配布物には入らない
tools/modtool.py          MOD 同梱の設定画面が共有する土台（§3.12）。配布物に入る
tools/build_mods.py       docs/MODS.md を各 MOD の DOC.md から結合する（--check で照合）
tools/list_mods.py        docs/MODLIST.md を mod.json から組む（--check で照合）
tools/build_verification.py  VERIFICATION*.md の目次と節どうしのリンクを組み、§ 参照の行き先を確かめる（--check で照合）
tools/llm_ctx_probe.bat, llm_ctx_probe.py  ローカル LLM のコンテキスト長を実測して最適値を出す（127_ 用）
tools/epithet_probe.py    ローカル LLM で二つ名を引いて偏りを測る（317_ 用）
tools/npc_variety_probe.py  ローカル LLM で NPC を生成させ、外見・性格・経歴の偏りを測る（プロンプトのコピーは npc_variety_prompts.json）
tools/item_image_probe.py  Claude かローカル LLM に品を作らせ、外見テキストの言語と 128_ の選ぶ画像を10のジャンルの世界で記録する（128_ / 312_ 用）
tools/rebalance_saved_bgm.py  既存セーブの BGM を後からまとめて偏りを直す（104_ 用）
tools/mods_meta.py        mod.json の author の読み方。build_mods / list_mods / check_mods が共用
tools/tests/test_*.py     ゲーム抜きで走る検査。開発用で配布物には入らない
tools/drive/              動いているゲームを外から操作するツール（押す・待つ・状態を作る・バックアップと復元・スクリーンショット。§2.2）。開発用で配布物には入らない
assets/item_images/       128_ の画像の元の一枚絵（画像生成 AI で作ったもの）。作るツールが読む。リポジトリだけで配布物には入らない
runtime/instantale_modloader/
    __init__.py   boot() / discover() / ログ / 世代発行 / 遅延設置の監視 / on_ready
                  / API 契約 / status.json の書き出し / unload()
    patch.py      @patch / @wrap / alias再束縛 / 世代管理 / 未import保留 / safe / revert
    patch_registry.py  どの MOD がどこをフックしたかのレジストリ・重なり・未解決の報告
    config.py     MOD ごとの設定 / ローダ自身の切り替え（デバッグモード）
    frames.py     フレームローカル採取・値の要約・呼び出し元の特定
    i18n.py       MOD とローダの文の訳（日本語の原文をキーに lang/<言語>.json を引く翻訳関数。§5.17）
    lang/         ローダ自身の文の訳の表（i18n.py が引く。無くてよい）
    prompts.py    ゲームのプロンプトを言語によらず書き換える窓口（日本語の目印を今の言語の行に引き直す。§5.18）
    data/         プロンプトの地図 prompt_map.json（tools/prompt_map.py が作る）と手で直した表 prompt_map_fixes.json（§5.18）
    ui.py         選択肢 / 画面の再描画 / 会話の閉じ方 / idle待ち / 施設の特定 /
                  選択肢を描画する関数（`paint_choices`）。ロード後の組み直しは連携 API `choices`（§3.3.14）。
                  後方互換の `refresh_choices_after_load`（名簿の復元を待って組み直す古い関数。呼ぶと WARN で移行を促す）も残してある
    state.py      世界の見分け方と保存先の決め方・世界ごとの保存データ（§3.2.3 / §5.4）
    jobs.py       重い処理を背景で直列にこなすワーカー（§5.5）
    llm.py        LLM へ出ていく文章の捕まえ方・1問だけ聞く口・返答の読み方（§5.3）。
                  リクエストの名前で振り分けて messages と返却型を書き換える連携 API（on_request。§3.3.42）
    npcs.py       NPC の作り方（生データの置き場所・テンプレート・配置。GAME.md §2.23）
    items.py      持ち物の読み書き（コンテナから品を辞書へ変換し、ゲーム自身に作り直させる。§5.7）。
                  品が生まれた・画面に出た場面の連携 API（on_made / on_sight / on）とレア度の段（§3.3.40）
    modnpc.py     MOD だけが持つ NPC と、正規 NPC への層（§5.7）
    modfacility.py  MOD だけが持つ施設（街に建てて MOD が管理する。§5.8）
    _savecopy.py  セーブのファイルに書かないものを、書き出す写しから外して控え、読み込みで戻す段の並び（内部用。§5.7・§5.8）
    durations.py  ゲームの期間（宿泊1回の長さなど）の連携 API。変える MOD が答えを置き、合わせたい MOD が聞く（§3.3.2）。
                  日数送り（elapse_days）をフックするのもここ1か所で、MOD は望みを出すだけ（§3.3.3）。日数が進んだ前後の処理もここで呼ぶ（on_days。§3.3.21）
    prices.py     値段の2つ。ゲームが決めている額（宿屋の部屋など）の連携 API と宿代の補正・共通フック（§3.3.4）と、
                  アイテムの売買額を組む共通フック（式1つ＋補正N個。ゲームが値段に触る地点を1か所だけフックする。§5.9）
    combat.py     戦闘の数の連携 API。人物ごとの装備の攻撃力・防御力を、装備を持つ MOD が置き、戦闘を組む MOD が聞く。敵ごとの体力・一撃の率も（§3.3.5）
    equipment.py  装備欄の連携 API。仲間の品の出し入れと身に着けている品を、装備欄を持つ MOD が答え、
                  仲間の装備を扱う MOD が聞く（§3.3.6）
    arrivals.py   施設に着いた場面で誰が話しかけるかを、会話を始める MOD どうしで分け合う連携 API（§3.3.7）。施設・街に着いた前後の処理もここで呼ぶ（§3.3.21）。
                  MOD が起こす会話の第一声の予約（opening。§3.3.41）
    loads.py      ロード・新規開始・世界の組み立て・タイトルへ戻る前後の処理を、1か所だけフックして呼ぶ連携 API。ロードの後に1回の突き合わせ（on_settled）も（§3.3.21）
    quest_ends.py  依頼が終わる場面（`QuestEndManager.execute`）と放棄（`QuestRetireManager.execute`）の前後の処理を、1か所だけフックして呼ぶ連携 API。終わる依頼は `orig` の前に読んで渡す（§3.3.21）
    saving.py     ゲームの保存（`save_game`）の前後の処理を、1か所だけフックして呼ぶ連携 API（§3.3.21）。セーブを読む `saves.py` とは別
    gates.py      共通フック（1か所だけフックし、MOD の前後の処理を順に呼ぶ）の共通部品。loads / durations / arrivals / quest_ends / saving / battles / shopping / stays / talks / hud / twin_windows / items が使う（§3.3.21）
    quest_generation.py  依頼の生成（`random_quest_generator`）に足す指示と難易度の連携 API。1回だけの指示と、生成ごとの書き換え（§3.3.30）
    text_filters.py  本文の1行（`add_text`）の書き換え・出さないの連携 API。ラッパーはここ1つ（§3.3.31）
    battles.py    戦闘の組み立て・始まり・1手・終わりの前後の処理を、1か所だけフックして呼ぶ連携 API（§3.3.33）
    shopping.py   店で売買を始める場面と棚に品を並べる処理の前後の処理の連携 API（§3.3.34）
    stays.py      宿泊の始まり・休養・終わりの前後の処理の連携 API。月数と部屋はローダが控えて渡す（§3.3.35）
    talks.py      会話の1手の後・「会話を終了する」・終了処理の前後の処理の連携 API。相手は `orig` の前に読んで渡す（§3.3.36）
    hud.py        HUD の本文・選択肢を塗り直した後と、人物欄を開け閉めした後の処理の連携 API。本文の高さの決め直しの予約（§3.3.37）
    status_text.py  画面左の能力値の欄の文字列を、MOD が順に書き換える連携 API（§3.3.38）
    sheet_text.py  人物欄のスキルの箱と健康状態の箱に MOD の項目（1行とマウスを乗せたときの説明）を足す連携 API。出す MOD が登録し、人物欄を描く MOD が読む（§3.3.43）
    shop_info.py  店の事情（店主の応じ方・入荷までの日数・盗む・売れない品）を売買の画面を作る MOD へ渡す連携 API（§3.3.44）
    twin_windows.py  持ち物を2列で並べる画面を開く・品を動かす・閉じる前後の処理の連携 API（§3.3.39）
    talk_affinity.py  会話で上げられる好感度の上限の連携 API。相手を持つ MOD が狭め、会話で好感度を動かす MOD が聞く（§3.3.8）
    talk_summary.py  会話を閉じるときのゲームの要約のリクエストに、MOD の判定の項目を一緒に載せる連携 API。ラッパーはここ1組（§3.3.16）
    wanted.py     手配の重さの数え方と、全域手配の線・追手の戦闘の終わり・店の値の圧の連携 API。追手を出す MOD が線を置いて終わりを知らせ、手配を動かす MOD が聞く。手配を数える MOD が店の値の率を置き、店主の応じ方を決める MOD が引き受ける（§3.3.9）
    guards.py     ゲームの衛兵の戦闘を MOD が起こす連携 API。組んだ戦闘の強さ（難易度）だけを差し替える（§3.3.10）
    defeat.py     倒れた戦闘を死なせずに逃走と同じ終わり方で終える連携 API。倒れても続けたい戦闘を持つ MOD が引き受けを登録する（§3.3.11）
    board.py      依頼の掲示板の連携 API。掲示板に出さない依頼と、依頼に添える事情（報酬の倍率・減るスタミナなど）・MOD の依頼の一覧。隠す MOD が置き、掲示板の依頼を拾う MOD が外す。会話に依頼を伝える MOD は誰が行ったかを隠す（§3.3.12）
    quest_claims.py  主人公以外が狙い・片付けた依頼と、急ぎの依頼の連携 API。片付ける人物を持つ MOD と出来事を持つ MOD が置き、互いに聞く（§3.3.18）
    quest_clients.py  依頼の依頼人（実在の人物）の連携 API。依頼を作った MOD が置き、依頼人との会話を扱う MOD が聞く（§3.3.23）
    confinement.py  主人公が閉じ込められている（牢の中など）ことの連携 API。閉じ込める MOD が置き、選択肢を足す MOD が引く（§3.3.13）
    choices.py    選択肢のボタンの連携 API。組み直しと押下のラッパー、マークの持ち越し、ロードの後の組み直し、押した後の保存、宣言型の API（§3.3.14）
    hudicons.py   画面左下に MOD 用のボタン1つと一覧を置く連携 API。MOD は行と通知のマークを足す（§3.3.15）
    panels.py     MOD のウィンドウをゲームの画面と同じ作りで描く部品（背景と枠・字の4段階・カード・目盛り・スクロール。§3.3.17）
    holdings.py   330 の家と 331 の施設を1つのウィンドウ「家と施設」に並べる連携 API。2本はカードの中身を渡すだけ（§3.3.19）
    save_lookup.py  世界の骨格に無い施設・人物を、その処理の間だけセーブ側から引かせる連携 APIと、保存の処理の保護。直す MOD が登録し、ほかの MOD は直っているかを聞く（§3.3.20）
    shop_lineup.py  店の品揃えの傾向の一文の連携 API。傾向を決める MOD が出し、品揃えを作り直す MOD が聞く（§3.3.22）
    quest_bands.py  街ごとの依頼の難易度の範囲の連携 API。範囲を決める MOD が出し、帯を見せる MOD が聞く（§3.3.25）
    value_limits.py  品の価値と難易度が数に効く上限の連携 API。76 を超えて効かせる MOD が出し、品を作る MOD が切りに使う（§3.3.26）
    abilities.py  能力値の補正の連携 API。補正を置く MOD が答えか期限つきの補正を出し、ゲームが能力値を読む場面の間だけ足して見せる。ステータス画面に (+n) を出す（§3.3.27）
    battle_effects.py  戦闘の効果（会心・軽減・不屈など）の連携 API。効果を持つ MOD が人物ごとに答え、ローダが戦闘の一撃に効かせる（§3.3.28）
    expressions.py  会話の立ち絵の表情差分の連携 API。表情を見せる MOD が宣言し、画像を描く MOD が差分を描いて置く。見せる側は元の絵と印の合う差分だけ引く（§3.3.29）
    outfits.py    人物の絵を場面ごとの服装の絵に替える連携 API。服装を決める MOD が答え、絵を見せる側が引く（§3.3.46）
    rumors.py     証拠の無い行いが噂になったことの連携 API。悪事を起こす MOD が流し、見られ方を動かす MOD が聞く（§3.3.45）
    town_events.py  街で起きている出来事の連携 API。出来事を持つ MOD が答え、その街での行動で関わる MOD が読み・段を動かす（§3.3.32）
    sounds.py     曲の置き場所の探し方・戦闘曲の見分け方・重みの読み方（§5.10）
    imagegen.py   画像生成の方式（sdcpp の cuda / vulkan / cpu と diffusers_openvino）を隠して、人物の画像を描く関数をフックする。場所の絵を裏のスレッドで描く口もここ（§5.11）
    stalls.py     作業スレッドが死んだときに本文の欄へ出して待機を終える。LLM の 4xx の送り直しを早めに打ち切る（§5.12）
    drift.py      ゲームの更新で MOD が効かなくなったのを見つける（ラッパーの外れ・引数の変化・書き換えの空振り。§5.13）
    title_version.py  タイトル画面の右上にローダの版を1行出す（§5.14）
    migrations.py  更新の後の片付け。改名・取り込みで残った古いフォルダと、順序ファイルの行・設定の値を今の版の形へ移す（`drop_renamed`）
    ids.py        ゲームの採番カウンタ（`index`）を通した id の採り方（§3.2.3）
    saves.py      ディスクのセーブの読み方（置き場・難読化・世界の一覧。§3.2.3）
    recon.py      実行時リコン（モジュール構造ダンプ）
runtime/mods/     MOD 本体（1バグ・1機能 = 1フォルダ。入口は mod.json が名指し）
    <フォルダ>/DOC.md      遊ぶ側から見た説明（§2.7）。docs/MODS.md へ結合される
    <フォルダ>/lang/       その MOD の文の訳の表（<言語コード>.json。§5.17）。無くてよい
    load_order.json        適用順（"order"）と無効一覧（"disabled"）
    load_order.local.json  手元だけの適用順。在れば上に優先（git 管理外）
settings/         変えたものだけ（無くてよい）
                  mod_settings.json / gui.json / loader.json（デバッグモード。§3.2.5）
out/              ログ・リコン成果物・status.json（最後の boot の結果）。消してよい
state/            MOD が持つ永続データ（§3.11）。消すと遊びが巻き戻る
discontinued/     開発を終了した MOD（§2.6.1）。git には残るが、ローダ・配布物・
                  CI のどれからも見えない
local/            配る予定の無い MOD（§2.6.2）。ローダだけが読む。git 管理外
docs/             README.md / MODS.md / MODLIST.md / TECH.md / GAME.md
                  / VERIFICATION*.md / CONTRIBUTING.md
docs/en/          英語版（README・MODS・MODLIST・TECH・GAME・CONTRIBUTING を原文と同じ名前で）
docs/verification/  検証の記録の本文（§2 / §3）。1節1ファイル
```

### 1.3 探索と適用順は `discover()` が1箇所で決める

ローダ・GUI・静的検査の3者が同じ関数を呼ぶ。
規則を3箇所に書くと、1箇所だけ直したときに GUI の一覧と実際の適用順がずれる。

```python
found = instantale_modloader.discover()      # ゲームの中でも外でも同じ結果
found["order"]      # 有効な MOD。適用順（依存の制約も解決済み）
found["listed"]     # 一覧に出す順。無効なものも宣言された位置に含む
found["manifests"]  # メタデータ・api・settings・依存（MOD のコードは import しない）
found["debug"]      # "debug": true の MOD。デバッグモードが切なら order に居ない
found["debug_mode"] # デバッグモードが入っているか（§3.2.5）
found["superseded"] # {MOD 名: 取り込まれた版}。非表示にする方法は debug と同じ
found["wip"]        # 開発中（9xx）。順序ファイルに名前が無ければ読まない（§2.6）
found["local"]      # local/ から読んだもの（配る予定が無い。§2.6.2）
found["dirs"]       # {MOD 名: 在り処}。runtime/mods か local/。入口はここから組む
found["problems"]   # 宣言と実体のずれ。人が読む行
found["notes"]      # 直すべきずれではない通知（手元用の順序ファイルを使っている等）
found["installed"]  # 在るもの全部（フォルダ名順。非表示にしたものも無効にしたものも含む）
found["disabled"]   # 順序ファイルの "disabled"。GUI のチェックの実体
found["mods_dir"]   # runtime/mods の在り処
```

`problems` と `notes` を分けているのは、未公開の MOD を手元で動かしている間ずっと赤が出る状態を作らないため（赤が常態になると本当のずれが埋もれる）。
`check_mods.py --strict` は `notes` も問題に格上げする。

#### 手元だけの適用順（`load_order.local.json`）

まだ公開しない MOD を手元で動かすためのもの。
在れば `load_order.json` の代わりにこれだけが使われる（効いている順序ファイルは `instantale_modloader.order_path` が1箇所で決める）。

開発中の MOD を `load_order.json` に書くと、次の3つが起きる。

- `load_order.json` は配布する構成そのものなので、配った先で実体の無い記述になる
- GUI は保存のたびに順序ファイルを書き戻すので、消しても戻ってくる
- コミットに未公開 MOD の名前が残る

仕掛けは次の3点で、どれか1つでも欠けると漏れる:

| 場所 | 何をしているか |
|---|---|
| `.gitignore` | `load_order.local.json` を除外（MOD のフォルダ自体は `.git/info/exclude`） |
| `tools/gui.py` | 書き戻し先を `ml.order_path()` に聞く |
| `make_dist.bat` | `load_order.json` に載っていない MOD フォルダを staging から除く。漏れを止める最後の箇所 |

2つのファイルを混ぜないのは、差分から順序を組み立てる規則を増やさないため。
何で動いているかは `notes` と `modloader.log` に出る。

### 1.4 注入のタイミング

`tools/watcher.py` は新しい pid に対し、`Py_IsInitialized` をリモートスレッドで直接呼んでインタプリタ初期化を確認し、そのうえで可視ウィンドウの出現を待つ（Kivy が立ち上がり `__main__` の実行が終わった合図）。
これより早く注入してもパッチ対象がまだ存在しない。

> ウィンドウが出た直後でも、`CreateToolhelp32Snapshot` は `ERROR_BAD_LENGTH` で失敗しうる。
> ゲームが torch / arrow / onnx などを読んでいる最中で、DLL の一覧が動いているため。
>
> ```
> pid 21260: injection error: PermissionError: [WinError 24]
> CreateToolhelp32Snapshot(module, pid=21260) failed
> ```
>
> Python 側では `PermissionError` として上がるので権限や多重起動を疑いたくなるが、
> MSDN が「成功するまで再試行せよ」と書いている類の失敗で、待てば通る。
> `injector._snapshot()` が `ERROR_BAD_LENGTH` のときだけ 0.1 秒おきに 20 回まで再試行する。
> 権限やプロセス不在は待っても変わらないので、1回目で送出する。
> `tools/tests/test_injector_snapshot.py` が両方の振る舞いを見ている。

### 1.5 ログの世代管理

ログは全て「開く→追記→閉じる」で書かれるので、何もしなければプレイをまたいで積み上がる。
`tools/logrotate.py` が注入の直前に `out/` 直下の `*.log` と `*.jsonl` を `名前.log.1` / `名前.jsonl.1` へ送る（`KEEP_GENERATIONS` 世代ぶん保持、既定 1）。

入れ替えをゲームプロセスの中（`boot()`）でやらない理由が2つ。
`boot()` が自分で `modloader.log` に書いている最中に走ることと、遅延設置の再適用（§3.4）でも `boot()` が呼ばれるので1回のプレイの記録が途中で分断されること。
注入は世代の境目そのものなので、注入する側で1回だけ行えば両方とも起きない。
例外は `watcher.py` が監視を始めた時点で既に動いていたゲームで、注入はするが入れ替えない。
GUI などで注入済みかもしれず、そのプレイの記録を途中で分けることになるため。
`--once` は頼まれた注入なので入れ替える。

対象は `out/` 直下の `*.log` と `*.jsonl`（`ROTATED_SUFFIXES`）だけで、`out/test/` `out/recon/` と `status.json` には触らない。
注入をまたいで数えたいときは、`*.log` と同じく世代送りを OFF にする。
MOD が持つ永続データはそもそも `out/` に来ない（`state/`。§3.11）。

---

## 2. 開発の流れ

### 2.1 手順

```powershell
# 1. 静的検査（構文だけでなくデコレータと引数の整合も見る）
python -m compileall -q runtime tools
# 使っていない import・変数と未定義名。0件を保つ（§2.5）。tools/drive はゲームの中で exec するので外す
python -m pyflakes runtime tools | Where-Object { $_ -notmatch '^tools[\\/]drive[\\/]' }
python tools/check_mods.py
python tools/build_mods.py --check   # docs/MODS.md が DOC.md とずれていないか（§2.7）
python tools/list_mods.py --check    # docs/MODLIST.md が mod.json とずれていないか
python tools/build_verification.py --check  # 検証の目次と § 参照の行き先

# 2. オフライン検証（ゲーム不要）。CI と同じく全件を走らせる
Get-ChildItem tools/tests/test_*.py | Sort-Object Name | ForEach-Object {
  python $_.FullName > $null 2>&1
  if ($LASTEXITCODE -ne 0) { Write-Host "  FAIL  $($_.BaseName)" }
  else                     { Write-Host "  ok    $($_.BaseName)" }
}
# 直している最中は、触った MOD のものだけを直接叩けばよい（落ちた内容が読める）

# 3. ローダ全体が読めるかの確認（フックは大半が保留になるが、import と apply() の失敗が出る）
python -c "import sys; sys.path.insert(0,'runtime'); import instantale_modloader as l; print(l.boot('out/test/bootcheck'))"

# 4. 注入（ゲームが起動している状態で）
python tools/injector.py
python tools/injector.py --dry-run   # アドレス解決だけ。何も書き込まない
python tools/injector.py --unload    # 適用したパッチを解除する（§3.10）

# 5. 結果を読む（注入が成功したかと、MOD が入ったかは別の話）
type out\status.json                 # 適用結果・レジストリ・効いている設定
```

### 2.2 編集ループ

「MOD を編集 → `python tools/injector.py`」で回す。
`boot()` が `instantale_modloader` を `sys.modules` から削除して再 import するので、編集が反映される（ラッパーは積み上がらない。§3.5）。

> 注入はプロセスと一緒に消える。ゲームを起動するたびに注入し直すこと。

`on_ready` に預けた1回きりの初期化（§3.6）は注入し直しても走らない。
その初期化自体を直しているときは `ctx.on_ready(fn, force=True)` を一時的に使うか
`reset_once("300_")` でフラグを消す。
どちらも開発中だけの手段で、配布する MOD に `force=True` を書いてはいけない。

実機の確認で画面を押す・待つ・遊びの状態（手配度・所持金・MOD の設定値）を作るのは `tools/drive/` のツールで行う。
試す前のバックアップ（`backup.sh`）と復元（`relaunch.sh restore`）も同じ所にある。
使い方は `tools/drive/README.md`。

### 2.3 静的検査（`tools/check_mods.py`）は必ず通す

`compileall` は構文しか見ないが、実際にゲームを落とすのは構文として正しいコードのほう。
「`@ctx.wrap` の対象名と、デコレータを付けた関数の引数の並びが食い違っている」類は静的に捕まえられる（`@ctx.wrap` を付けた関数の第1引数は `orig`、メソッド対象なら第2引数は `self`）。

同じ考えで、`"entry"` の不在・扱えない `"api"`・`load_order.json` との食い違い・`"after"`/`"before"` の循環・`"settings"` の既定値とコード側の定数のずれも捕まる。

名前のとおりに動かないゲームのフラグ（`UNTRUSTED_FLAGS`。今は `in_shopping` だけ）を読むコードもエラーにする。
MOD とローダ本体の両方を見る。
捕まえるのは属性の読みと名前の文字列（`getattr`・フラグの表への追加・表からの差し引き）で、代入は通す。
計測 MOD（`"debug": true`）はフラグを記録するのが仕事なので見ない。
下ろして戻すだけの行は `# untrusted-flag-ok` を付けて通す（`330_` の保存の前後）。
`in_shopping` を「忙しい」と読むと、店に寄った後に機能が出なくなる。
`300_` / `404_` / `309_` / `336_` / ModFacility で起きたので、書いた時点で止める（§6.4）。

`sys.modules` を直に回すコードもエラーにする（`check_module_scan`。MOD・計測 MOD・ローダ本体のすべてを見る）。
ほかのスレッドの import と重なると `RuntimeError: dictionary changed size during iteration` になる。
`list(sys.modules.items())` も途中で割り込まれるので、写しにならない。
代わりに `patch.loaded_modules(match)` を使う（名前を先に写し、`match(名前)` が真のモジュールを `(名前, モジュール)` で返す）。
経緯は VERIFICATION.md §3.160。

選択肢の組み直し・押下（`InstantaleApp.refresh_choice_buttons` / `on_button_press`）を自分でフックする MOD と、連携 API `choices` の古い引数（`choices.provide` の `presses=` / `trim=`）を使う MOD は `note` に出す（`check_choice_ways`。2026-10-21〜）。
捕まえるのはフックの対象の文字列（`ctx.wrap(...)` と、フックする関数へ渡す文字列）、元の関数を `unwrap` で取り出す呼び出し、`provide` の2つの引数。
自分でフックすると連携 API が組んだボタンを外せず（`claim` でも残る）、古い引数はマークがロードで消える（§3.3.14）。
計測 MOD（`"debug": true`）は観察が仕事なので見ない。

ローダの連携 API が1つだけフックする関数（`GATE_TARGETS`。ロード・日数・到着・保存・戦闘・店・宿泊・会話・HUD・品など）を自分でフックする MOD も `note` に出す（`check_gate_targets`）。
対象の一覧と、連携 API がフックしても検査に載せていない対象とその理由は §3.3.21。
計測 MOD は同じく見ない。

訳の表（`lang/*.json`）のある MOD とローダは、表とソースの原文の食い違い（抜け・不要なキー・空の訳・埋め所の違い・読めない表）を `MISMATCH` に出す（`check_lang`。判定は `tools/i18n_extract.py` と共用。§5.17）。
表の無い MOD は見ない。

| 出力 | 意味 |
|---|---|
| `MISMATCH` | 直すべきもの。終了コード 1 |
| `note` | 表示だけの項目の欠落（`name` などは仕様では任意）。終了コード 0 |
| `--strict` | `note` も失敗として数える。同梱 MOD はこちらを通す |

### 2.4 環境の決まり

| 決まり | 理由 |
|---|---|
| ゲーム側は Python 3.10。3.11 以降の構文を使わない | 手元の python は 3.13 以降（CI は 3.13）なので `compileall` だけでは 3.10 互換を保証できない。`check_mods.py` が `ast` の `feature_version=(3,10)` で構文を弾き、CI が本物の 3.10 で `runtime/` をコンパイルし、vermin で 3.11 以降の標準ライブラリの関数・属性・モジュールの使い込みを弾く |
| `.bat` は ASCII のみ | その時のコンソールのコードページで読まれるため、日本語を入れると環境によって解析が壊れる |
| ツールから MOD を読むときは番号を書かない | `find_mod("_balance_area_bgm")` のように番号を除いたフォルダ名で引き、入口は `mod.json` の `"entry"` から組む。分類を見直して番号を振り直しても壊れないように |

### 2.5 CI（`.github/workflows/ci.yml`）

push と pull request で、§2.1 と同じコマンドを同じ順に走らせる（CI 専用の細工は無い）。
Windows で動かすのは、このプロジェクトが Windows 専用だから（注入が Win32 API を直接呼ぶ）。

| ジョブ | Python | 見るもの |
|---|---|---|
| `game-python` | 3.10 | `compileall runtime` と `vermin --target=3.10- runtime`。ゲームの中に入るコードが本物の 3.10 で通るか、3.11 以降の機能を使っていないか（検査を 3.10 で流す代わりの安い手。版による振る舞いの違いは拾わない） |
| `checks` | 3.13 | `compileall` / `pyflakes` / `check_mods.py --strict` / 生成物の照合（`build_mods.py --check` / `list_mods.py --check` / `build_verification.py --check`）/ `tools/tests/test_*.py` 全件 |
| `packaging` | 3.13 | `make_dist.bat` が通ること、3本の zip に `LICENSE` / `NOTICE` が入っていて手元版（`*.default.*` の `.default` を抜いた名前）が入っていないこと、展開した full で配った tools が全部 import でき `check_mods.py --strict` が通ること |

- 除外一覧は置いていない。
  1本でも落ちたら CI が失敗する（「既知の失敗」の枠を作ると、そこに積まれたものが直ったかどうか誰も見なくなる）
- 落ちた本は出力を全部出す（折り畳み1つ）。
  通った本は1行だけ。
  名前しか残さないと、手元では再現しない失敗で手掛かりが残らない（VERIFICATION.md §4）
- `pyflakes` は警告が1件でもあれば失敗にする。
  未定義名は `compileall` も `check_mods.py` も拾わず、フックの中なら注入してその経路を遊ぶまで出ない。
  使っていない import は動きに害は無いが、残っていると、触るたびに「前からあるものか」を確かめ直すことになる。
  再輸出の名前は `# noqa` では黙らない（pyflakes は noqa を読まない）ので、`名前 = モジュール.名前` の代入で置く。
  `tools/drive/` はゲームの中で exec するスクリプト（`app` などはゲーム側が渡す名前）なので外す
- `check_mods.py` だけは §2.1 と違って `--strict` を付ける（同梱 MOD は note も通す。§2.3）。
  手元では `load_order.local.json` の通知が note に出るので §2.1 では付けない。
  CI の作業ツリーにはそれが無い
- `packaging` が zip の中身まで見るのは、`LICENSE` の入っていない配布物は誰も合法的に再配布できないから。
  展開して tools を読み込むのは、make_dist の配る一覧が許可制で、依存の入れ忘れが配布物でだけ ImportError になるから
- 開発中の MOD（9xx）と `test_wip_*.py` だけは外してある（§2.6）。
  これは番号帯という決まった形での除外で、正式な番号へ振り直した瞬間に検査の対象へ戻る

> 「手元で通ったものは CI でも通る」はコマンドが同じという意味で、環境まで同じという意味ではない。
> 背景スレッドの待ちのように、ランナーの速さで結果が変わるものはありうる。

### 2.6 開発中の MOD（900番台）

いずれ配るが、まだ配れない MOD は `900`〜`999` で採番し、配ると決めたときに番号帯に応じた正式な番号へ振り直す。
作りかけ・実機で確かめていない・仕様が固まっていない、のどれかがこの帯に居る理由になる。

配る予定が最初から無いものはこの帯ではない。
手元の事情に閉じているもの、MOD なしのゲームでは起きないもの、遊んでみて面白くなかったものは `local/` へ置く（§2.6.2）。
両方を同じ帯に入れると、帯を見ても残りの作業が数えられない。

配らない理由そのものは、どちらの場合もその MOD の `DOC.md` の先頭に書く。

| | 入れる | 入れない |
|---|---|---|
| Git | ○ 普通にコミットする | |
| `load_order.local.json`（手元） | ○ ここに書けば手元では動く | |
| `load_order.json` / 配布物 / CI / `docs/` の8冊 | | × |
| 開発を終了したら | `discontinued/` へ移す（§2.6.1） | |
| 配らないと決めたら | `local/` へ移す（§2.6.2） | |

文書はどの MOD もフォルダの `DOC.md` に置く（§2.7）。
9xx が他と違うのは、`load_order.json` に載らないので `docs/MODS.md` へ結合されない点だけ。
遊び方はその1枚に書いておけば、正式な番号へ振り直して順序ファイルに載せた時点で MODS.md に載る（移し替える作業は要らない）。

`docs/` の8冊へ入れられないぶん（検証の一覧に載せる行、未確認項目と確認手順）も
同じ1枚に書いておき、リリースのときにそこだけ戻す。
どの節をどこへ戻すかは `DOC.md` の先頭に表として持たせておく。

ローダ側の扱いは `is_wip()` の1箇所で、順序ファイルに名前があれば読み込み、無ければ警告を出さずに外す（配布物に入らないものを配った先の画面で警告しても直しようが無い）。
判定は `runtime/mods` の中でだけ効く。
`local/` へ移した MOD は 9xx の番号を残したままなので（§2.6.2）、`discover()` はそちらを `wip` に数えない。

> なぜ `mod.json` のフラグではなく番号帯なのか。
> `debug` や `superseded` は「配るが非表示にする」ので、フラグを立てたまま何年でも同梱される。
> 9xx は逆で、リリースするときにフォルダ名を変える。
> フラグだと消し忘れたまま配ってしまうが、番号は変えない限り配布物に入らないので事故にならない。

#### 2.6.1 開発を終了した MOD（`discontinued/`）

作るのをやめた MOD は、消さずに `discontinued/<元のフォルダ名>/` へ移す。
消さないのは、そこまでに分かったこと（DOC.md の検証記録）がいちばんの資産だから。
番号は 9xx のまま変えない（DOC.md・検査・過去のログ・git の履歴が、その番号で互いを指しているため）。

移す先が `runtime/` の外なのは、外すためのフラグを新しく増やさずに済むから。
MOD を探している4者（`discover()` / `make_dist.bat` / CI の `compileall` / `check_mods.py`）は全員 `runtime` の下しか見ない。
`.gitignore` には当たらないので追跡は続く。
検査も一緒に移してフォルダを自己完結させる。

CI が見ないので、構文エラーも検出されない。
戻すまでのあいだ、そのフォルダは読み物として扱う。

終了の経緯は DOC.md の先頭に節を1つ作って書く。
書くのは「なぜ終了したか / どこまで動いていたか / 残っている症状 / 再開するなら何から」の4点。
どれか1つでも欠けると、半年後に読んだ人が同じ調査をやり直すことになる。

#### 2.6.2 配る予定の無い MOD（`local/`）

配らないと決めた MOD は、配布フォルダの根の直下の `local/<フォルダ名>/` へ置く。
番号はそのまま持っていく。
`DOC.md`・同梱の検査・過去の `out/` のログ・`settings/` のキーが、その名前で互いを指しているため（§2.6.1 と同じ理由）。
9xx の番号が付いたまま `local/` に居るものが在る。
見分けるのは番号ではなく在り処なので、`discover()` は `local/` から読んだものを「開発中」として扱わない。

置き場所を `runtime/` の外にしたのは、外すための仕掛けを増やさずに済むから。
MOD を探している4者のうち3者は `runtime` の下しか見ない。

| 見る側 | `local/` を見るか | 理由 |
|---|---|---|
| `discover()` | ○ | `_local_mods_dir()` が根の直下を指す。無ければ何もせず飛ばす |
| `make_dist.bat` | × | robocopy の対象は `runtime\mods` |
| CI（`compileall -q runtime tools`） | × | `runtime` と `tools` しか渡していない |
| `tools/check_mods.py` | × | `discover()` の `local` を `installed` から除く |

`.gitignore` にも `/local/` の1行だけで済む（`out/` や `work/` と同じ節）。
配布物にはこのフォルダが無いので、配った先では `os.path.isdir` が偽になって何も起きない。

読み込みの条件は順序ファイルに名前があることの1つだけ。
9xx と違ってデバッグモードは要らない。
作りかけではなく、普段の遊びで動かすために置いてあるものだから。
GUI は一覧に「ローカル」と出し、ON/OFF・設定・同梱のツールが使える。
行の地色は配布物に入るものと別で、デバッグモードに関係なく常に並ぶ（`gui.py` の `local_bg`）。

| | 入れる | 入れない |
|---|---|---|
| Git | | × （`/local/`） |
| `load_order.local.json`（手元） | ○ 書かなければ読み込まれない | |
| `load_order.json` / 配布物 / CI / `docs/` の8冊 | | × |
| デバッグモード | | 要らない |

git に残らないので、記録を残したい MOD は `local/` へ移す前に `discontinued/` へコピーを1つ置く（§2.6.1）。
コピーは移した日のまま変わらず、`local/` 側を直しても追随しない。
再公開するときに取るのは `local/` の側。

### 2.7 MOD の文書（`DOC.md`）

遊ぶ側から見た1本ぶんの説明は、その MOD のフォルダの `DOC.md` に置く。
`docs/MODS.md` はそれを結合したもので、`tools/build_mods.py` が組む。

```text
runtime/mods/300_event_facility_arrival/
    mod.json
    event_facility_arrival.py
    DOC.md      ← 説明・設定・困ったとき
```

```powershell
python tools\build_mods.py            # docs\MODS.md を書き出す
python tools\build_mods.py --check    # ずれていたら 1 で終わる（CI が呼ぶ）
```

`docs/MODS.md` は生成物。
手で書き換えても次の生成で消える（MODLIST.md と同じ）。
直す先はその MOD の `DOC.md`。

コードの隣に置くのは、MOD を1本足すのに 2000 行の正しい位置を探さずに済ませるため。
番号を振り直すときも、フォルダごと動かせば文書がついてくる。

#### 書き方

1行目はフォルダ名とタイトルの宣言で、フォルダ名と一致していないと生成が止まる。

```markdown
# `300_event_facility_arrival`: 施設でNPCから話しかけてくる

（本文）

| 設定 | 意味 |
| --- | --- |

## 困ったとき

| 症状 | やること |
|---|---|
```

結合するときに見出しが2つ下がる（`#` → `###`、`##` → `####`）ので、中の小見出しは `##` で書く。
コードフェンスの中は触らない。

計測（2xx）だけは節ではなく表の1行になる。
見出しに説明を続けず、本文を1行だけ書く。

```markdown
# `217_probe_area_move`

エリア移動の未実測部分を録る。……
```

#### タイトルと本文

`mod.json` の `name` と DOC.md の見出しのタイトルは、入れると何が起きるかを一文で言う。
タイトルを付ける前に「この MOD を入れると何が起きる」を一文で書き、それを縮めてタイトルにする。
「宿の部屋の等級を効かせる」は何が効くのか分からない。
「手配されていると追手が来る」「宿屋の訓練で仲間も育つ」が手本。
GUI の一覧に収まる長さにし、動きの説明は `description` と本文に置く。

フォルダ名とタイトルは、最初の版で扱う一部ではなくその MOD の目標に合わせる。
回復アイテムから始めたアイテム効果の MOD を `134_balance_healing_items` と名付けると、次の分類を足したときに名前が中身と合わなくなる（いまは `134_balance_item_effects`）。
番号や名前を変えると `state\` と設定が見つからなくなる（§3.2.2）ので、後から直しにくい。
版ごとの範囲は本文と `description` に「この版は…」と書く。

DOC.md は遊ぶ側に要ることだけを書く。
何が変わるか・設定・困ったときの3つで足りる。
フックする関数・保存データのキー・実機で直した経緯のような「どう動くか」は書かない。
それは VERIFICATION.md の節（決めた仕様・分かったこと）、ゲーム側の事実は GAME.md、コードの分け方はソースの先頭に置く。
設定画面（`"tool"`）を持つ MOD は、設定の全項目の表も要らない（画面が既定値と説明つきで出す）。

文体は出る場所で決める。
ツール・設定・ローダの画面に出る通知と結果は丁寧語にする。
ゲームの物語欄に出る文・画面の説明文・`description` / `note` は常体にする（ゲームが「156の経験値を得た。」と常体で書く欄なので、MOD だけ丁寧語にすると文体が揃わなくなる）。
短いラベル（「保存」「閉じる」）はどちらでもない。
本文に `―` を挿入句の区切りに使わず、文まるごとを太字にしない（強調は語句に留める）。

#### 並び

`docs/MODS.md` に結合する順は `tools/build_mods.py` の `BANDS` が持つ。
`1xx` はフォルダ名順ではなく読む順に手で並べてあるので、規則では出せない。

MOD を足したら `load_order.json` と `BANDS` の両方に足す。
片方だけだと `--check` が止める（`load_order.json` を universe として突き合わせる）。

#### 英語版

英語版の docs は `docs/en/` の `README.md`・`TECH.md`・`GAME.md`・`CONTRIBUTING.md`・`MODS.md`・`MODLIST.md`（原文と同じ名前）と、各 MOD の `DOC.en.md`。
`docs/en/MODS.md` と `docs/en/MODLIST.md` は生成物で、`build_mods.py`・`list_mods.py` が日本語版と一緒に組む。
英語版の文書の名前とリンクは `docs/en/` から見た形で書く。
`GAME.md` は英語版の GAME を指し、日本語だけの文書は `../VERIFICATION.md` のように1段上を指す。
`DOC.en.md` も `docs/en/MODS.md` に綴じられるので同じ形で書く。
`DOC.en.md` が無い MOD は、`mod.json` の英語の名前と説明で節を埋める。
VERIFICATION は日本語だけ。

英語版は日本語の原文を後から追い、直すのはリリースごと（日本語を直すたびには直さない）。
make_dist が `tools/check_docs_en.py` を走らせ、次のどれかがあれば配布物を作らずに止まる。
CI では走らせない。
- 英語版が無い
- 見出し・コードの塊・英数字のインラインコード・リンク・§・表の行数が原文と揃っていない、または地の文に日本語が残っている
- 訳した後に原文が変わった節がある

訳し終えたら `--stamp` で、原文の節ごとの印を英語版の末尾に書く。
検査は印と今の原文を比べ、変わった節を `5:1.2`（5個目の見出しの節、番号 1.2）の形で挙げる。
その節だけ訳し直し、印を書き直す。

```powershell
python tools\check_docs_en.py                                   # 全部の組を見る
python tools\check_docs_en.py docs\TECH.md docs\en\TECH.md      # 1組だけ
python tools\check_docs_en.py --stamp docs\en\TECH.md           # 揃っていれば印を書く
```

訳し方は原文に揃える。
節の番号と行の切り方（一文一行）は原文と同じにし、画面の名前は英語のゲームと `tools/lang/en.json` の英語を使う。
残す日本語（コードが照合する文字列など）はインラインコードに入れる。

#### リリースノート

リリースノートは日本語で書き、リリースの前の最後に訳をまとめて作る。
置き場は `dist\<版>\` で、原文が `release_notes_v<版>.md`、訳が `release_notes_v<版>.<コード>.md`。
コードはローダの `i18n.locale()` と同じ（`en` / `zh-Hant` / `ru` …）。
どの言語の訳を作るかは版ごとに決めてよい。
訳は日本語の原文から作る（英訳からさらに訳さない）。
訳語は docs の英語版と同じく、画面の名前は英語のゲームと `tools/lang/en.json`、MOD の題は `mod.json` の名前に揃える。

`tools/release_body.py` が原文と訳をつなぎ、GitHub の Release の本文 `release_body_v<版>.md` を書く。
訳は `<details>` で畳んで先頭に並べ、日本語を最後に開いて置く。
どの節も `<!-- lang:<コード> -->` の行で始まる。
訳ごとに見出し・箇条書きの数・3桁の数・インラインコード・仮名の残りを原文と照らし、食い違えば本文を書かずに止まる。

GUI の更新内容のウィンドウ（`tools/gui.py` の `note_in_language`）は、画面の言語 → `en` → `ja` の順に節を選ぶ。
区切りの無い本文（v1.24.0 より前）は、全体を日本語として出す。
本文の上限は GitHub の 125,000 字で、8割を超えると道具が知らせる。
超えそうなら、言語ごとの添付ファイルに移すことを考える。

```powershell
python tools\release_body.py 1.24.0       # dist\1.24.0\ の版をつなぐ
```

---

## 3. MOD の書き方

### 3.0 最初の MOD を作る

初めて書くとき最初に詰まるのは `@ctx.wrap("...")` の `"..."` へ何を書くかで、対象名は推測ではなく実行中のゲームから取り出す。

#### 手順 0. 対象名の一覧を手に入れる

同梱の `000_recon`（既定で有効）が、注入されたときにゲームの中身を `out/recon/` へダンプする。
必要なのは「一度ゲームを動かして注入する」ことだけ:

```powershell
InstantaleModLoader.bat        # GUI からゲームを起動して注入する
```

| ファイル | 使いどころ |
|---|---|
| `out/recon/targets.txt` | 主に使うのはこれ。`module:qualname(signature)` 形式で約1,600件（main_025） |
| `out/recon/game_modules.txt` | ゲーム自身のモジュールの全属性ダンプ。擬似ソースとして読む |
| `out/recon/modules.json` | 機械可読のインベントリ |
| `out/recon/build.json` | このダンプがどのビルドを見たものか |

読み方と、スキャンで見つからないもの（ネスト関数・クラスのメソッド）は [GAME.md §1](GAME.md)。

`out/recon/` は毎回上書きされるが、ゲームが更新されていれば上書きの前に `recon_history/<版>_<日付>.zip` へ退避される（`build.json` と突き合わせる）。
退避先は `out/` の外、配布フォルダ直下（`out/` と並ぶ位置）。
版ごとの履歴で取り直せないので、「消してよい」置き場には置かない。
前の退避先 `out/recon_snapshots/` に残っていた分は、次の注入で `recon_history/` へ移る（`recon.migrate_old_snapshots`）。
更新の前後で `targets.txt` を突き合わせれば、増えた対象・消えた対象が分かる。
版が変わったときのほか、同梱の llama-server・Python・Kivy が替わったとき、版が同じでも関数が変わったときにも退避する（決まりは [GAME.md §1.1](GAME.md)）。

退避は版ごとに1本（いちばん大きい zip）を残し、同じ版の2本目以降を 20 本まで残す（`recon.SNAPSHOT_KEEP`。古いものから消す）。
版の判定は安全側に倒してあり、素性が読めない起動は「別のビルド」と見なす。
そのため、同じ版のまま1回の起動から2つ以上できることがある（実測では 109個 / 23MB まで溜まっていた）。
起動直後の注入で `game_version` だけが取れないときは比べない（VERIFICATION.md §3.100）。

> 中身の差を引き金にしないこと。
> リコンは `sys.modules` を見るので、同じ版でも起動直後と長時間プレイ後で中身が変わる（3452 と 4235）。
> 中身の差で退避すると同じ版の zip が毎回増え、肝心の1回が埋もれる。

#### 手順 1. テンプレートをコピーする

```powershell
xcopy /e /i runtime\mods\_template runtime\mods\900_my_mod
```

`_template/` は先頭が `_` なので読み込まれない。
コピーして名前を付けた時点で MOD になる。
フォルダ名も入口のファイル名も自由で、番号は分類のためだけのもの（§3.2.2）。

`900`〜`999` は開発中の番号帯（§2.6）で、順序ファイルに名前が無いと読み込まれない。
手元の `load_order.local.json` の `"order"` に足す（無ければ `load_order.json` をコピーして作る。§1.3）。
`load_order.json` には書かない（配布する構成そのものなので）。

画面に出す文やプロンプトを日本語以外（英語など）で書くなら、`mod.json` に `"source_lang": "en"` を足す（§5.17「原文が日本語でない MOD」）。

#### 手順 2. 対象を決める

```powershell
findstr /i "employ_price" out\recon\targets.txt
```

見つけた行を `@ctx.wrap` に貼る（`(signature)` の部分は貼らない）:

```text
scripts.functions:get_npc_employ_price(npc_difficulty_level)
        ↓
@ctx.wrap("scripts.functions:get_npc_employ_price")
```

名前の当てが無いときは `game_modules.txt` を全部眺めるほうが速い（属性名を推測してスキャンすると空振りする。GAME.md §1.3）。

まずフックしてログを出すだけにする。
対象が本当に呼ばれるのか、引数に何が来るのかを確かめてから中身を書く（テンプレートが `add_text` をフックして長さを出すだけなのはこのため）。

#### 手順 3. 静的検査を通す

```powershell
python -m compileall -q runtime
python tools\check_mods.py
python tools\build_mods.py --check
python tools\list_mods.py --check
```

`MISMATCH` が出たら直す（`note` は後回しでよい）。
ここで捕まるのはどれも構文としては正しいので `compileall` では出ない（§2.3）。

後ろの2本は文書のずれを見る。
9xx のうちは `load_order.json` にも `BANDS` にも載せないので、何も足さなくても通る。
正式な番号へ振り直すときに、`DOC.md` を書いて両方へ足す（§2.7）。

#### 手順 4. 注入して確かめる

```powershell
python tools\injector.py       # ゲームが起動している状態で
type out\status.json           # mods[フォルダ名] が "ok" か
type out\modloader.log         # applied / wrapped の行、失敗のトレースバック
```

注入が成功したことと、MOD が効いたことは別の話。
あとは「MOD を編集 → `injector.py`」で回す（§2.2。ゲームは起動したまま）。

#### 詰まったとき

| 症状 | 見るところ |
|---|---|
| GUI の一覧に出ない | フォルダ名が `_` / `.` で始まっていないか。`mod.json` はあるか（§3.1.1） |
| `no-entry` | `mod.json` の `"entry"` が入口のファイル名と一致していない |
| `load-error` / `apply-error` | `modloader.log` のトレースバック。1本壊れても他は動く |
| レジストリに `UNRESOLVED` | 対象名が違う。`targets.txt` で取り直す。ゲーム更新も疑う（§3.7） |
| レジストリに `DEFERRED` | まだ import されていないだけ。現れた時点で再適用される（§3.4） |
| 何も起きない・ログも出ない | 注入し損ねている。`status.json` の `boot_count` を見る |
| 直したのに古い動作のまま | `from x import y` の複製束縛か、コンパイル済み関数内で解決済み（§4.1） |
| 1回きりの初期化が走らない | フラグはプロセスに残る。`force=True` か `reset_once()`（§2.2 / §3.6） |

書き足す前に §6（注意点の一覧）を通読しておくこと。
近い手法の既存 MOD は §7 のカタログから引ける。

### 3.1 最小の形

#### 3.1.1 フォルダと入口

1つの MOD = 1つのフォルダで、`mod.json` を持つものが MOD:

```text
runtime/mods/
    load_order.json
    area_move_dungeon/
        mod.json                メタデータと入口の宣言。ローダはまずこれを読む
        area_move_dungeon.py    入口。apply(ctx) を定義する
        journey.py              分割した中身（from . import journey）
        data/quest_table.json   同梱データ（ctx.mod_dir から読む）
```

探索はこの1階層だけで、再帰しない（深く潜ると MOD の中の補助モジュールまで MOD として拾ってしまい、規則が増える）。
小さい MOD でもフォルダにする（単一ファイルとの混在を許すと、探索・静的検査・GUI・「新しい MOD をどう作るか」の4箇所すべてに分岐が増える）。

#### 3.1.1.1 1本が大きくなったら分ける

入口が数百行を超えたら分割してよい。
ローダは入口をパッケージとして読み込むので `from . import world` がそのまま使える。

分ける線は「何を知っているか」で引く（実例は `307_`、1205行を 756 + 143 + 191 に）:

| ファイル | 知っていること | 知らないこと |
|---|---|---|
| 入口 | この MOD の方針・設定・文言・フックの設置 | - |
| `journey.py` | 自分の状態の持ち方（段階・保存） | ゲームのこと |
| `world.py` | ゲームのどこに何があるか | この MOD の方針 |

| 決まり | 理由 |
|---|---|
| 設定の定数は入口に残す | ローダは入口モジュールのグローバルへ書き込む（§3.8）。他のファイルへ移すと GUI から変えても効かない |
| 分けた側は設定を読まない | 必要な値は引数で受け取る。読むと「どちらの値が効いているのか」が2箇所になる |
| 分けた側からゲームを触るなら、方針は持たせない | 断る条件・確率・文言は入口 |
| ログ関数（`write`）は引数で渡す | `ctx` を配らない。分けた側が勝手にログの体裁を決めない |

`tools/tests/test_*.py` が mod を読み込む部分も、ローダと同じ形にすること（`sys.modules` への登録を忘れると `from . import ...` が落ちる）。

> MOD 単体の部品は MOD のフォルダの中で完結させる。
> 出ていってよいのは `out/` のログと `state/` の永続データだけ（§3.11）。
> 手で編集するデータファイルも `mods/<その MOD>/` に置き、
> 配布フォルダの `settings/` や外部ツールの置き場所を探しに行かない
> （フォルダを1つコピーすれば動き、消せば残らない状態を保つため）。
> GUI から変える設定だけは例外で `settings/mod_settings.json` に集める（§3.8）。
>
> 手で編集するファイルは、配布物が持つ名前と分ける:
> `llm_replacements.default.txt`（配布物の既定。更新で上書きされる）と
> `llm_replacements.txt`（手元のファイル。あればこちらを読む）。
> 手元の側は `state\<その MOD>\` へ置いてよい（`111_` はそうしている。
> 手で書いたルールは遊びの続きで、MOD のフォルダは更新で上書きされる場所だから。
> 読む先は「指定 → `state\` → MOD のフォルダ（旧い置き場。読むだけ）→ 同梱の既定」の順で、
> 前の版で書いたファイルが更新した途端に効かなくなることはない）。
> MOD の更新は上書きマージなので、配布物が同じ名前で持たなければ更新で消えない。
> `120_` の `npc.default.json` / `npc.json`、`132_` の `seeds.default.json` / `seeds.json` も同じ分け方。
> 言語ごとの既定は `.default.<言語>.<拡張子>` の名前で置き、手元の名前は `.default` を抜いたもの
> （`120_` の `npc.default.en.json` / `npc.en.json`、`338_` の `incidents.default.en.json` / `incidents.en.json`）。
> default の方を書き換えて使っていた場合は、GUI の更新が上書きの前に
> 手元の名前へ改名して残す（`tools/gui.py` の `keep_edited_default`。
> `*.default.*` ごとに配った版の中身を空白抜きの sha1 で持ち、どれとも違えば書き換えられたと見る。
> default を変えて配るときは `SHIPPED_DEFAULTS` に足す。忘れると `test_update.py` が落ちる）。
> 新しく足す default は、足したときに次に配る版の中身を `SHIPPED_DEFAULTS` に載せる（版の印は次の版）。
> `test_update.py` は未追跡の default もいまの中身で数えるので、コミットの前後で答えが変わらない。
> リリースまでに中身を変えたら、その指紋も足す（コミットした版は全部 git の履歴で突き合わせる）。
> `make_dist.bat` は手元側の名前を `/XF` で除外し、`.gitignore` も同じ名前を除外する
> （`test_llm_prompt_replace.py` が `SHIPPED_DEFAULTS` から手元の名前を導いて両方を見る）。
>
> 配った MOD のフォルダの名前を変えたときは、ローダの `RENAMED_MODS`（古い名前 → 新しい名前）に足す。
> 更新の zip も手での展開も古いフォルダを消さないので、残ると「順序ファイルに無い MOD」として両方が読み込まれる。
> `drop_renamed()` が、新しい名前のフォルダがあるときに古いフォルダを消し、順序ファイルの ON/OFF を新しい名前へ移す。
> 呼ぶのは GUI の起動・GUI の更新の展開・watcher の起動の3か所。
> 更新の展開を走らせるのは前の版の GUI なので、前の版から上げる回は、開き直した GUI が起動のときに片付ける。

入口は `mod.json` で指定する:

```json
{"entry": "timings.py", "api": 1,
 "name":        {"en": "Timings KeyError fix", "ja": "timings 欠落の修正"},
 "description": {"en": "Swallows the KeyError ...", "ja": "..."},
 "version": "1", "author": "R01/Flossian"}
```

文を日本語以外で書く MOD は、原文の言語を `"source_lang"` に書く（例 `"source_lang": "en"`。§5.17）。
書かなければ日本語の原文として扱う。

#### 3.1.2 入口ファイル

```python
# -*- coding: utf-8 -*-
"""何をする MOD か。なぜその作りなのか。"""

def apply(ctx):
    @ctx.wrap("scripts.llm.request_llm_inference_llama_cpp_completion:send_request")
    def send(orig, *args, **kwargs):
        try:
            return orig(*args, **kwargs)
        except KeyError as exc:
            if str(exc) != "'timings'":
                raise
            ctx.log("swallowed KeyError 'timings'")
            return None
```

#### 3.1.3 `ctx` の API

| メンバ | 何をするか |
|---|---|
| `@ctx.patch(target)` | 完全置換。置換関数から `__original__` で元にアクセスできる |
| `@ctx.wrap(target)` | 元関数を第1引数で受け取るラッパ |
| `ctx.resolve(target)` | `(owner, name, value)` を返す。調査用 |
| `ctx.log(...)` / `ctx.log_exc(...)` | `out/modloader.log` へ |
| `ctx.out_path(name)` | `out/<name>` の絶対パス（§3.11） |
| `ctx.logger(name)` | その MOD 専用のログ関数。自分で `open` を書かない。`cap=N` で打ち切れる。`span="injection"` なら遅れて当て直す boot をまたいで数える（§3.11.2） |
| `ctx.warner(tag)` | 同じキーの警告を一度しか出さない関数を作る（§3.11.2） |
| `ctx.once(write, prefix="", limit=None, *, store=None)` | 同じ鍵の行を1回だけ `write` へ書く関数 `fn(key, text=None) -> bool` を作る。行き先を MOD のログにできる `warner`（§3.11.2） |
| `ctx.state_path(name)` | `state/<name>` の絶対パス。遊びの続きに要るデータはここへ（§3.11） |
| `ctx.read_json(path, default)` | 無ければ `default`、在るのに読めなければ記録してから `default`（§3.11.1） |
| `ctx.write_json(path, data)` | 落ちても壊れないように書く。成否を返す。残すデータはこれで書く |
| `ctx.write_text(path, text)` | 同上。JSON 文書1つではないもの（1行1レコードなど）用 |
| `ctx.mod_dir` | いま apply() 中の MOD のフォルダ。`apply()` の外では `None` |
| `ctx.mod_name` | いま apply() 中の MOD のフォルダ名（`307_area_move_dungeon` の形）。窓口に名乗る持ち主の名前に使う。`apply()` の外では `None` |
| `ctx.out_dir` / `ctx.state_dir` | `out/` と `state/` の場所（`out_path` / `state_path` の親。§3.11）。`state/` は `runtime/` の1つ上＝配布フォルダ直下 |
| `ctx.game_dir` | ゲームの exe（`sys.executable`）の在るフォルダ |
| `ctx.runtime_dir` | `runtime/` の場所（ローダと MOD の親） |
| `ctx.on_ready(fn)` | プロセスにつき1回だけメインスレッドで実行（§3.6） |
| `ctx.run_on_main_thread(fn)` | 自前のスレッドから `fn()` をメインスレッドで走らせ、終わるまで待つ。`(走ったか, 戻り値)`。ゲームがメインスレッドで呼ぶ関数（部品を組む・送信関数を作り直す）を呼ぶとき用。メインループが止まっているか、`timeout`（既定 5 秒）の 30 倍待っても取られなければ走らせずに `(False, None)` |
| `ctx.superseded()` | 自分より新しい注入が来たか。自前のスレッド・`Clock` の繰り返しはこれを見て止める（§3.6.1） |
| `ctx.wait_booted(timeout=60)` | 当て直し（boot）が走っていれば、終わるまで待つ。走っていない・待てたら真、時間切れなら偽。ゲームの裏のスレッドで、ほかの MOD の宣言や登録を数える前に呼ぶ（当て直しの最中は、適用順で後ろの MOD の宣言が一時的に無く見える）。メインスレッドからは待たず、走っていれば偽を返す |
| `ctx.refresh_status()` | `out/status.json` を書き直す。`apply()` を抜けた後に設置したときだけ（§3.7.3） |
| `ctx.patches()` | 対象 → 適用した MOD の一覧。自分より前の分が見える（§3.7） |
| `ctx.config` / `ctx.setting(名前)` | この MOD に効いている設定値（§3.8） |
| `ctx.api` / `ctx.version` | ローダの API 番号と版（§3.9） |
| `ctx.generation` | この注入の世代。`on_ready` のキーに混ぜる用（§3.6.1） |
| `ctx.describe()` | 環境の要約（Python・exe・モジュール数・書き込み先）を1つの文字列で。ログの先頭に出す用 |

`target` は `module:qualname` 形式（`llm_manager:quest_referee_event_resolve` / `llama_cpp_runtime_completion:LlamaCppClient.chat`）。

#### 3.1.4 `@ctx.patch` / `@ctx.wrap` のキーワード引数

| 引数 | 効果 |
|---|---|
| `required=False` | 対象が見つからなくても例外にせず、何もしない（既定は例外） |
| `safe=True` | フックの例外をゲームへ流さず、元の動作にフォールバックする（§3.1.5） |
| `alias_scan="all"` | エイリアス張り替えを全モジュールに広げる（既定は関係する範囲だけ。§4.1） |
| `create=True`（`@ctx.patch` だけ） | 名前が無いときだけ新設する。ゲームがその名前を持っていれば差し替えずに降りる |

`@ctx.patch` は対象の名前が無ければ例外にする。
`setattr` はエラーを出さずに新しい名前を作るので、対象名を打ち間違えた MOD が「適用できた」ことになってしまうため（名前を新設したいときだけ `required=False` を明示する）。

ゲームの版や言語によって欠けている関数を補うときは `create=True` を使う（`151_` が英語のプロンプトのモジュールに欠けた3つの関数を足す。GAME.md §2.12.3）。

- ゲームの関数が在れば `patch <対象> not created: the game has it` の1行を書いて降りる。
  ゲームが後の版で関数を持てば、そちらが使われる
- 新設は台帳に `patch create` として載り、ログには `created <対象>` が出る。
  `UNRESOLVED` にも `WARN` にもしない
- 前の世代がこの形で新設した層だけが載っているときは、名前が無いものとして新設し直す
- 別名の張り替えはしない（無かった名前を写し持つモジュールは無い）
- 持ち主のモジュールが無いときは `required` に従う。
  読み込みの途中なら保留にして、来てから当てる

#### 3.1.5 `safe=True` のフォールバック

`safe=True` は「ゲームを落とさない」ためだけの `try`/`except` を毎回書く代わりに使える。
フォールバックの仕方は元の関数がどこまで走ったかで分かれる:

| 状況 | フォールバック先 |
|---|---|
| `orig` を呼ぶ前に壊れた | 元の関数を呼んでその結果を返す（MOD なしのゲームと同じ挙動） |
| `orig` が答えを返した後に壊れた | その結果を返す（後処理だけが失敗した） |
| `orig` 自身が例外を送出した | その例外を通す（フックの失敗ではない。`WARN` 1行だけ残す） |

2つ目と3つ目で元の関数を呼び直さないのは、単純に「失敗したら元を呼び直す」と書くと元の関数の副作用（テキストの追加・セーブ・状態の更新）が2回起きるため。
ラッパーが重なると倍々になる（N 重で 2^N 回。VERIFICATION.md §3.46）。
`safe=True` が守るのはフックの失敗だけで、ゲーム自身の失敗は守らない。
フックが `orig` の例外を捕まえて別の例外を送出した場合も呼び直さず、元の例外を送出し直す。
記録は「最後に呼んだ `orig` の結果」1つ。
答えを返した後の2回目の `orig` が例外を送出すれば、その例外が通る。

通した `WARN` は例外1つにつき1行（ラッパーが重なっても増えない）:

```text
safe hook on __main__:AreaMoveManager.execute: the original raised KeyError: '37' at <ファイル>:<行> in <関数>; passing it through
```

ここでいう元の関数は1つ内側の関数で、ゲーム本体とは限らない。
内側に safe でない別 MOD のフックが載っていれば、そのバグもこの行で通る（`safe hook failed` には出ない）。
場所のファイル名が MOD のものならそれ。

例外は `ERROR` としてログに残るので、`safe hook failed` を見たら直すこと（`safe=True` は直すべき不具合を見えなくもする）。

上の表は `wrap` のもの。
`wrap` は `orig` をローダが渡すので、どこまで走ったかを見られる。
`patch(safe=True)` は置換関数が `__original__` で元を呼んだかをローダが見られないので、壊れたら常に「`orig` を呼ぶ前」として元の関数を呼ぶ。
置換関数が元を呼んだ後で例外を送出すると、元の関数が2回走る。
元を呼ぶ置換は `patch` でなく `wrap` で書くこと。

#### 3.1.6 メタデータ（`mod.json`）

`entry` 以外は任意。
うち `api` / `after` / `before` / `conflicts` / `kind` / `settings` / `tool` / `debug` / `superseded` は動作に関わり、`name` / `description` / `version` / `author` は表示専用。
`tool` は MOD 同梱の設定画面の宣言（§3.12）。
`debug` / `superseded` は配布するが非表示にするフラグ（§3.2.5）。
`shares` はローダが読まないキー（`_manifest()` は知っているキーだけをコピーする）で、`tools/check_mods.py` が `mod.json` を直接読む。

メタデータは JSON に置く。
GUI は MOD の一覧を作るのにコードを1行も走らせずに済む（無効化中の MOD も壊れている MOD も、名前付きで並べられる）。
モジュール変数に置くと、一覧表示のためだけに他人の MOD を import することになる。

`status()["manifests"]` は言語ごとの分岐を書かなくて済むよう形を揃えて返す（片方の言語しか書かれていなければもう片方で埋めるので、`name["ja"]` は必ず何かを返す）。
`"name": "Some mod"` のように文字列1つでも書ける。

`name` は一覧に並べる名前なので短く保つ（目安は全角12文字／半角30文字）。
何をする MOD かは `description`、遊び方は `DOC.md`（§2.7）、設計判断は入口ファイルの docstring。

> これは書き方の約束で、検査はしない。
> 名前列は伸縮するので固定幅で切られることはなく、
> 行に描くのは `mod.json` の名前そのものでもない（`superseded` には `〔main_024 で本体が取込〕` が付く）。
> 長さを検査すると正確な名前を弾き、通すために名前を悪くする方向に効く。

ログにはフォルダ名を出す（`mod.json` の名前は出さない）。
フォルダ名はインストール単位で一意、cp932 のコンソールでも化けず、grep もしやすい。

### 3.2 適用順

#### 3.2.1 `load_order.json`

```json
{"order": ["000_recon", "001_crash_recorder", "100_fix_kivy_shutdown", "..."],
 "disabled": ["000_recon"]}
```

先に適用した MOD ほど内側、後から適用した MOD が外側になる。
`"disabled"` は GUI のチェックボックスの実体で、フォルダ名を変えずに無効にできる（無効化を `_` 接頭辞でやると、無効にした瞬間に `"order"` の中の名前と食い違う）。

順序をフォルダ名から決めないのは、フォルダ名を自由に付けられるようにするため。
同梱 MOD の番号はローダが見ていない。

| 状況 | 挙動 |
|---|---|
| 順序ファイルに無い MOD | 捨てずに末尾へ回す（フォルダ名順）。置いただけで動く。9xx だけは読まない（§2.6） |
| 順序ファイルにあるが実体が無い | 報告せずに飛ばす |
| 順序ファイルが壊れている / 無い | フォルダ名順で動く。ここで例外にすると MOD が全滅する |
| `"disabled"` にあるが実体が無い | 何もしない |
| `"disabled"` で無効にしている | 読み込まない。報告しない（無効にするのは普通の使い方で、GUI のチェックで見える） |

#### 3.2.2 同梱 MOD の番号帯

| 帯 | 分類 | 基準 |
|---|---|---|
| `000` | 動作の根本 | リコン・クラッシュ記録。他が触る前の元の状態を記録する |
| `100` | ゲーム本体の挙動の修正 | 既にある動作を直す・調整する（バグ修正に限らない） |
| `200` | 計測（読み取り専用） | 値を変えない。修正より後に置くことに意味がある |
| `300` | 新規機能追加 | 元々無かったものを足す |
| `400` | 提供 | 提供を受けて取り込んだ MOD。この帯だけは中身ではなく出所を表す |

計測を修正より後に置くのは、プローブが修正前の生の引数を記録するようにするため（修正の効果は修正 MOD 自身がログする）。

順序が効くのは同じ対象を2つの MOD がフックするときだけで、その関係は帯順で決まる:

```text
204_ が 103_ をラップする / 206_ が 104_ をラップする / 300_ が 205_ をラップする
215_ が 313_ をラップする（計測は 313_ が動かした後の値を記録する）
111_ が 102_ / 103_ / 105_ をラップする（置換は圧縮前の本文を見る）
```

帯は分類の軸ではない（ゲーム本体の挙動を変えるなら機能追加でも 100番台でよい。
`400` は出所の帯で、提供された計測 MOD なら 2xx へ置く。実際 `223_` がそう）。

> `400` に居ない提供 MOD が在る。
> この帯を作る前に取り込んだものは種別どおりの帯に入っていて
> （`117_` / `118_` / `119_` は修正、`311_` は追加、`223_` は計測）、
> 番号を振り直すと遊んでいる人の `state/` と設定が見つからなくなるので動かしていない。
> 番号で提供を数えないこと。
> 数える先は `mod.json` の `author` で、
> 一覧は MODLIST.md の「提供を受けた MOD」が `author` から組む。
> 権利の所在は NOTICE が持ち、`tools/check_mods.py` が両者の食い違いで止まる。
>
> MOD そのものの提供と、こちらの MOD への提案（PR）は別に数える。
> 見分けるのは `author` の先頭の名前（＝出所）で、
> 先頭がこちらなら自作、続く名前が提案を出した人（`tools/mods_meta.py` の冒頭）。
> 提案は MODLIST.md の「提案を取り込んだ MOD」に出る。

だから種別そのものは各 MOD が `mod.json` の `"kind"` で宣言する（`core` / `fix` / `probe` / `feature` の4語）。
GUI はこの宣言を表示するだけで、フォルダ名の番号帯からは導かない。
表示では状態が種別より優先される（`superseded` は「取込済」、9xx は「開発中」と出る）。

#### 3.2.3 MOD どうしは import しない。ローダの共通部品は共有する

ローダは MOD を `instantale_mod_<フォルダ名>` で登録する（"entry" が下のフォルダを指していても MOD のフォルダ名で）。
名前で import すると番号を振り直した瞬間に壊れるので、MOD が MOD を import することはしない。
MOD どうしが繋がるのは同じファイルを読むことによってで、相手が入っていなければ何も起きない。

共有してよい相手は最初からローダ（`instantale_modloader.*`）で、そこは番号に依存しない。

| 置き場所 | 例 |
|---|---|
| ローダ（共有する） | ゲームの読み方（`ui` / `frames`）、保存先の決め方（`state`）、壊れない書き込み（`ctx.write_json`） |
| MOD（共有しない） | その MOD 固有の判断: どの画面に何を出すか、プロンプトをどう書き換えるか |

##### ゲームの外で走るものの共有先は `tools\modtool.py`

MOD 同梱の設定画面（`tool.py`。§3.12）はゲームの中では走らない。
ローダの設定画面が別プロセスで開く tkinter スクリプトで、共有したいものも
場所の決め方・ウィンドウの記憶・配色といった GUI 側のものになる。

| 走る場所 | 共有先 | なぜ |
|---|---|---|
| ゲームの中（フックの側） | `instantale_modloader.*` | 注入したモジュールから引ける唯一の場所 |
| ゲームの外（`tool.py` / GUI） | `tools\modtool.py` | ローダ package はゲームが boot で読む。tkinter 依存をそこへ足さない |
| 両方で要るもの | `instantale_modloader.*`（例: `saves`） | ゲームの中からも外からも引ける |

逆に、ゲームの中のコードは `tools\` を import しない。
配布物ではローダ側のパッケージにしか入っておらず、注入時の `sys.path` にも無い。

複数の MOD にコピーするものが出たら、ローダの共通部品にすること。
コピーはいずれ食い違う:

- ファイル名の正規化は4本にコピーされ、`312_` の分だけ `strip` と `sub` の順が逆で、120文字の切り詰めも `"."` の除外も無かった
- Windows の予約デバイス名（`CON` / `NUL`）の扱いは `110_` だけが持ち、コピーした3本には無かった

いまローダに移してあるもの。
移した理由はどれも「同じものが2本以上にコピーされていた」こと:

| 何を | どこに | コピーされていた本数 |
|---|---|---|
| 世界の見分け方と、そこから作るファイル名 | `state.world_key` / `world_key_of_dict` / `world_filename` | 5本 / 4本 |
| LLM へ出ていく文章が通る場所 | `llm.wrap_outgoing`（§5.3） | 2本 |
| LLM に1問だけ聞く呼び方 | `llm.ask` / `create_structure` / `as_dict`（§5.3） | 3本 |
| 後から生える別名の監視 | `llm.watch_aliases`（§5.3） | 2本 |
| MOD 専用のログ | `ctx.logger`（§3.11.2） | 49本 |
| 文字列を期待する読み方 | `frames.text_of`（§5.2） | 3本が別々に取り違えていた |
| 走っている app の探し方 | `ui.find_app` | 7本 |
| クエストの2つの格納先・id の並べ方 | `ui.quest_stores` / `id_sort_key` ほか（§5.1.3） | 3本 |
| HUD に足すボタンの作り方・絵柄 | `ui.make_icon_button` / `paint_icon` ほか | 3本 |
| 所持金と「今は出さない」フラグ | `ui.gold_of` / `add_gold` / `money` / `BUSY_FLAGS` | 3本 / 2本 |
| ラッパーを外して元の関数を取り出す | `patch.unwrap` / `original_of` | 4本（うち2本は1枚しか外していなかった） |
| 壊れない書き込み・読み込み | `ctx.write_json` / `read_json`（§3.11.1） | 3本 |
| NPC の作り方（生データ・テンプレート・配置） | `npcs.make_npc` ほか（GAME.md §2.23） | 2本（`320_` と `local/` の MOD）。`320_` は版10から、`323_` は版9から `modnpc.create`（§5.7） |
| MOD だけが持つ NPC と正規 NPC への被せ | `modnpc`（§5.7） | 1本（`330_` の `make_holder`）。2本目を書く前に置いた唯一のもので、理由は §5.7 の末尾 |
| MOD だけが持つ施設（建てる・記録する・建て直す・道と選択肢と出口） | `modfacility`（§5.8） | 1本（`330_` の `estate`）。同じ理由で2本目（出資 MOD）を書く前に置いた。共通フックを MOD ごとに持つと、コピーした本数だけ漏れる箇所が増える |
| ゲームの採番カウンタを通した id の採り方 | `ids.claim` / `next_id` / `advance` / `audit` | 2本（`npcs` と `402_`）。`npcs` は `max + 1` で採番カウンタを進めず、次の町の生成でゲームが同じ id を上書きした（VERIFICATION_LOG.md §2.77） |
| HUD への置き場所 | `ui.overlay_host`（§5.1.3） | 2本 |
| 表示・ログ用の切り詰め | `frames.short` | 6本 |
| 人物の引き方と表示名 | `ui.character_of` / `character_name` | 5本 |
| 同じファイル名へ描き直した絵の読み直し（Kivy の画像のキャッシュを捨てる） | `ui.reload_image` | 2か所（`138_` と連携 API `expressions`） |
| 戦闘の終わりに、預かり（`escaped_member_in_battle`）から一覧へ戻す | `ui.put_back_party` / `return_escaped` / `player_to_front` | 4か所（`107_` / `147_` / `334_` / 連携 API `defeat`）。主人公を先頭へ戻すのは `107_` だけで、ほかは末尾に足していた。ゲーム自身が戻した回も末尾なので、`defeat` は `player_to_front` で並べ直す |
| 上限付きの記録・一度きりの警告 | `ctx.logger(cap=)` / `ctx.warner`（§3.11.2） | 5本 / 4本 |
| 次のフレームで走らせる | `ui.scheduler` | 5本 |
| 保存データを更新した後にゲーム自身の保存を1回呼ぶ（続けて呼べば最後の1回） | `ui.saver`（§5.1.3） | 2本（`330_` と、1本の中に2つ持つ `402_`） |
| 世界ごとの保存データの読み書き（場所・読み・キャッシュ・書き・ロック） | `state.WorldStore`（§5.4） | 9本。フォルダを作る／作らない、ロックを持つ／持たない、読めなかったときのフォールバック先の3つで枝分かれし、他の MOD の保存データを読む側が相手のフォルダを作っていた |
| 重い処理を背景で直列にこなす | `jobs.Worker`（§5.5） | 4本。溢れの捨て方・重複除け・まとめ方まで同じものがコピーされていた |
| モデルの返答から JSON を拾う | `llm.parse_json` / `strip_fence`（§5.3） | 5本。コードフェンスの外し方が3通りに枝分かれしていた |
| モデルの返した真偽の読み方 | `llm.truthy`（§5.3） | 3本。判らない語をどちらとして扱うかが項目ごとに違うのに、関数の側で決め打ちしていた |
| ゲーム内の日付 | `ui.game_day`（§5.6） | 5本。ロード中のフォールバックを持っていたのは `312_` だけだった |
| 1件1行の JSON（後から数える表） | `ctx.jsonl`（§3.11.2） | 9本。probe を1本書くたびにコピーが1つ増える形になっていた |
| 直前と同じ内容なら書かない記録 | `ctx.logger(dedup=True)`（§3.11.2） | 6本。`cap` と `warner` の仲間で、docstring が互いを参照していた |
| ウィンドウの大きさの変化を見る（注入し直してもハンドラが積み重ならない） | `ui.window_watcher` | 3本。コメントごと同じものが在った |
| 冒険者名簿への登録（実行時とセーブの両方） | `npcs.enroll` | 2本。`323_` の docstring が「`320_` の `enroll`」のコピーだと書いていた（どちらもいまは `modnpc.create`）。既定では世界の骨格にも書く。その周回だけの登録は `skeleton=False`（GAME.md §2.32） |
| その周回だけの NPC の書き換え（世界の骨格には書かない） | `npcs.save_stores` / `set_location`（GAME.md §2.32） | 4本。`326_` / `336_` / `911_` は骨格にも書いていて、次の主人公に引き継がれていた |
| 新しい主人公の世界に、主人公と関わった記録が初めから入っていたらログに出す | `npcs.player_traces` / `install_trace_notice`（GAME.md §2.32） | ローダが注入のたびに立てる。MOD は呼ばない。見るのは、主人公への関係（好感度・印・会話の回数）、会話と出来事の記録、ダンジョンか無いエリアに居る人。遊ぶ人が意図して骨格に書いた値と見分けられないので、骨格もセーブも書き換えない |
| その世界の周回の記録の一覧 | `state.playthrough_files` / `retired_playthroughs`（§5.4） | ほかの周回の記録を読む `326_` が使う |
| ディスクのセーブの読み方（置き場・難読化・世界の一覧） | `saves.data_dir` / `decode` / `read_save` / `list_worlds` / `world_names` | 5本。キー（`SAVE_KEY`）が `130_` / `314_` / `324_` の `tool.py`・`323_` の `carryover.py`・`tools\rebalance_saved_bgm.py` に散っていた |
| 同梱の設定画面のインフラ（場所・設定・ウィンドウの記憶・書き込み・配色） | `tools\modtool.py`（§3.12） | 6本。`save_window` が4変種に枝分かれし、1本は最大化したウィンドウの寸法を壊していた |
| 宣言駆動のワールド別設定画面 | `modtool.world_settings_main`（§3.12.1） | 2本が501行バイト同一のコピーだった |
| 所持金を型を保って書く | `ui.set_gold`（`add_gold` も同じ書き方に直した。§5.1.3） | 3本。ローダの `add_gold` だけが float の所持金を int に変えていた |
| 画面左の所持金の塗り直し | `ui.refresh_status` / `set_gold(refresh=True)`（§5.1.3） | 6本。メインスレッドに回すものと回さないものが混ざり、塗らない MOD も7本あった |
| 位置でもキーワードでも来うる引数の読み書き | `frames.arg` / `replace_arg`（§5.2） | 5本 / 2本。届かなかったときの振る舞いが `327_` と `324_` で違った |
| 呼び出しの起点が MOD かの判定 | `frames.mod_caller` / `passes_to_orig`（§5.2） | 2本（`214_` / `219_`）。一字一句同じ写しだった |
| 曲の置き場所と戦闘曲の見分け方 | `sounds`（§5.10） | 4本。docstring が「`106_` と同じ判定」と互いを参照していた |
| 画像生成の方式の読み取りとフックする先 | `imagegen`（§5.11） | 4本。方式の表と `config.json` の読み取りが1字違わずコピーされ、`131_` だけは cuda に決め打ちで vulkan / cpu では効かなかった |
| ウィジェット木の辿り方 | `ui.walk_widgets` / `children_of`（§5.1.3） | 5本 / 3本。兄弟を出す順が2通りあり、どちらも実機で確かめた順なので引数で残した |
| 寸法とウィジェットの見分け | `ui.rect_of` / `same_rect` / `numbers` / `close_enough` / `is_label` / `is_scroller`（§5.1.3） | 2〜3本 |
| ゲームの「やめる」の位置 | `ui.Screen.back_button_index` | 3本 |
| 設定のテンプレートを埋める | `ui.fill_template` | 3本 |
| 進んでいるクエストの id・世界観の文 | `ui.current_quest_id` / `world_overview`（§5.1.3） | 2本 / 2本 |
| JSON にできるかの判定・周回ごとの保存データの繋ぎ方 | `state.jsonable` / `SysWorldStore`（§5.4） | ローダの中の3本 / 2本（`modnpc` と `modfacility`） |
| 設定画面の JSON の読み方 | `modtool.read_json`（§3.12） | 2本（`322_` / `324_` の `tool.py`）と `modtool` の中の4か所 |
| 施設の選択肢の画面かの判定・いま居る施設の引き当て | `ui.is_facility_screen` / `current_facility` | 6本 / 10本。施設 id を str だけ引き当てる版と int も引き当てる版、見つからないときに None を返す版と id を返す版に分かれていた |
| 好感度の読み書き（実行時の人物とセーブの素データ） | `npcs.affinity_value` / `affinity_of` / `set_affinity`（GAME.md §2.25） | 9か所 / 2本。float を通す版・int だけの版・int に切り捨てる版、実行時の名簿だけを見る版と素データまで見る版に分かれていた |
| 窓口が持つ登録の ctx が用済みでないかの確かめ | `instantale_modloader.alive`（`gates.alive` は同じ関数） | 17本（窓口の14モジュールと `gates`・`holdings`・`hudicons`）。新しい窓口を作るたびに写されていた。`llm` の見張りの登録だけは、`superseded` が例外を送出した ctx を用済みとみなしていた。再適用の間は1つ前の世代の ctx も真になる（§3.6.1） |
| 小さな窓口の登録簿の出し入れ（同じ持ち主の差し替え・生きている登録の並び・`fn` の呼び出しと `errors` の末尾20件） | `instantale_modloader.window_put` / `window_entries` / `window_call` | 9本（`quest_bands` / `quest_claims` / `quest_clients` / `rumors` / `shop_lineup` / `talk_affinity` / `town_events` / `value_limits` / `wanted`）。差し替えた登録を後ろへ回す窓口と元の位置に残す窓口に分かれていたので、後ろへ回すほうに揃えた（注入し直した後の並びが今の世代の登録の順になる） |
| 宣言の設定の画面の組み立てと、設定の出し入れ・下の欄・控えの頁 | `modtool.SettingsWindow` / `SettingsFooter` / `RecordsPage`（§3.12） | 6本（`331_` / `336_` / `338_` / `342_` / `343_` / `911_` の `tool.py`）。画面に置いていない項目の扱いと、未保存の判定の比べ先が3通りに分かれ、`343_` には閉じるときの未保存の確認が無かった |
| ゲームの表示言語 | `ui.language` | 5本（`134_` / `346_` / `409_` / `410_` / `411_`）とローダの `battle_effects`。一字一句同じ写しだった。1.24.0 で、`134_`・`410_`・`411_` と `battle_effects` の書く文は世界の言語、`346_` の画面の文は画面の言語で決め、日本語のほかは英語にした（§5.17「言語の文脈」）。`409_` の `language` は名前を残して `ui.language` を指す。`ui.language` と `battle_effects.language` は働きを前のまま残し、MOD から呼ばれたら移行を促す WARN を出す（v2.0.0 で外す。§3.9） |
| エリアのギルドの引き当て | `ui.guild_of` | 2本（`320_` / `336_`） |
| LLM に書かせた NPC の項目を均す（名前・見た目の種類と語・土地の説明・経験値レベル） | `npcs.clean_text` / `clean_name` / `clean_category` / `clean_look` / `area_notes` / `exp_level`、`npcs.NAME_MAX` / `LOOK_CATEGORIES` | 3本（`320_` / `336_` の同房者 / `339_` の追手）。`339_` の `area_notes` だけ文字列の説明を空にしていたので、文字列はそのまま返す側に揃えた |
| 閉じるときの未保存の確認 | `modtool.close_window` / `confirm_unsaved`（§3.12） | 6本（`111_` / `322_` / `324_` / `318_` の `tool.py`、`modtool` のワールド別設定画面と `SettingsFooter`） |
| 鍵ごとに1回だけ書く記録 | `ctx.once`（§3.11.2） | 7本。鍵を本文と別に持つ形と本文そのものを鍵にする形、覚えを apply ごとに持つ形と `sys` に置く形に分かれていた |
| 打ち切りの知らせ・前に書いた設定の行を書かない記録 | `ctx.logger(cap_notice=, unrepeated=, span="injection")`（§3.11.2） | 5本 / 5本。数と覚えを `sys` に置いていたので、手で注入し直した後のログに出なかった |
| 辞書でも属性でも1項目を読む・書く | `frames.field` / `set_field`（§5.2） | 12本 / 1本。素の `getattr`、番人の `MISSING` だけを戻す形、`attr()` の戻りをそのまま返す形の3通りに分かれていた |
| bool を除いた数の判定・文字列の数の読み方 | `frames.is_number` / `to_number`（§5.2） | 9本とローダの `guards` / 7本。いつも float を返す写しと、整数の値を int にする写しに分かれていた |
| 空白を畳んでから切る | `frames.short(collapse=True)`（§5.2） | 4本 |
| 知らない名前を残して書式を埋める | `frames.safe_format`（§5.2。`ui.fill_template` も中で使う） | 4本 |
| 控えの1件を決まった鍵の順に並べる | `state.ordered`（§5.4） | 7本。知らない鍵を捨てる写しと残す写しに分かれていた |
| `sys` に置くプロセスに1つの入れ物 | `state.process_store`（§5.4） | `129_` が型を見て埋め直し、`338_` / `410_` / `411_` などは型を見ずに `setdefault` していた |
| ワールド個別の設定をゲームの中で重ねる | `state.WorldSettings`（§5.4） | 7本。int と float の入れ替えを受ける写しと受けない写しがあった |
| 主人公の名前 | `ui.player_name`（§5.1.3。`talk_summary.player_name` も中で使う） | 9本 |
| 立っている忙しさの旗・戦闘の旗 | `ui.busy_flags` / `battle_flags`（§5.1.3） | 8本 / 5本 |
| 土地の規模と名前 | `ui.area_size` / `area_name`（§5.1.3） | 9本 / 9本。見るセーブの表の範囲と、読めないときに空文字を返すか None を返すかが分かれていた |
| 依頼の状態 | `ui.quest_status`（§5.1.3） | 7本 |
| 施設の主 | `ui.facility_owner`（§5.1.3） | 9本。空文字・dict・list の主を主なしとみなすかが分かれていた |
| 押されたボタンの処理を走らせる使い捨てのフェーズ | `ui.Screen.run_phase`（§5.1.3） | 10本 |
| 文字を組んだ高さと行数 | `ui.text_height` / `text_lines`（§5.1.3） | 3本。ラベルから写す書式が写しごとに欠けていた |
| 死の印・好感度の欄・人生の記録 | `npcs.is_dead` / `player_row` / `life_log` / `life_log_text`（§5.15） | 5本 / 4本 / 3本。死の印を modnpc の人物まで見ていたのは `336_` の救出だけだった |
| 身に着けている品 | `equipment.worn`（§3.3.6） | 3本（`408_` / `410_` / `411_`） |
| 世界の骨格のパスと読み方 | `saves.world_data_path` / `read_world`（§5.16） | 3本（`143_` / `318_` の `tool.py` / `343_`） |
| HUD のボタンで開け閉めする画面の持ち手 | `panels.Toggle`（§3.3.17） | 5本 |
| LLM が答えた整数の読み方 | `llm.whole`（§5.3） | 4本（`336_` / `337_` / `339_` / `341_`） |

```python
from instantale_modloader import state
worlds = state.WorldStore(ctx, "npc_profiles")  # 場所・読み・保持・書きまで（§5.4）
key, bucket = worlds.of(app)

from instantale_modloader.llm import wrap_outgoing
wrap_outgoing(ctx, rewrite, label="my mod")     # rewrite(texts, site) -> 並び / None
```

##### 名前を共有するときは `mod.json` で宣言する（`"shares"`）

MOD どうしは import しないので、繋がるときは同じ名前を見ることになる。
`122_` は `113_` が HUD に保存したボタンを属性名で引き、`301_` と `403_` は `311_` の保存データを `state\` のフォルダ名で読む。
この繋がり方は禁じていない。

困るのは繋がるつもりが無いのに同じ名前になったとき。
例外は出ず、片方の機能が効かなくなる:

| 何 | ぶつかると |
|---|---|
| 自前ボタンのマーク（`mod_` で始まるもの） | 相手の `on_button_press` が自分のボタンを握り潰す |
| ウィジェットや `sys` の属性（`_instantale` で始まるもの） | 2本が同じ属性を書き合う |
| `state\` のフォルダ名（`*_DIRNAME` の定数） | 2本が同じ保存データを書き合う |

区別できるのは宣言してあるかどうかだけなので、書く側に宣言させる:

```json
"shares": ["npc_profiles"]
```

「この名前は自分のものではない」という宣言。
同じ名前を使う MOD のうち、宣言していないものがちょうど1本なら持ち主が決まっている。
0本（持ち主がいない）と2本以上（取り合い）は `tools/check_mods.py` が止める。

見ているのはモジュール直下の文字列定数だけで、関数の中で組み立てる名前は追わない。
誤検知でこの検査が信用されなくなる方が高くつく。

##### id は `ids.claim` で採る。自分で決めない

ゲームは `area` / `node` / `facility` / `npc` / `item` / `quest` の id をセーブの `index` から連番で振り、既に同じ id が居ても上書きする（GAME.md §2.23）。
MOD が `max + 1` や `0` からの空き探しで id を決めると、採番カウンタが追いつかないまま
次の生成でゲームが同じ番号を使う。
店主の生データが差し替わった例がある（VERIFICATION_LOG.md §2.77）。

```python
from instantale_modloader.ids import claim
npc_id = claim(app, "npc", write=write)        # 採番カウンタと実在の大きいほうを採り、採番カウンタを進める
item_key = claim(app, "item", write=write)     # "item_<n>" の書式で返る
```

`ids.audit(app)` は採番カウンタが実在に追いついていない種類を並べる（`make_npc` が採番の前に呼び、ログに `ids: index behind existing ids:` を残す）。
実セーブで `facility` が遅れている（カウンタ 230 に対し実在 234 など）のは、遊んでいる最中のダンジョンの生成がカウンタを進めないゲームの不具合で、`152_fix_small_bugs` が直す（GAME.md §2.28）。

> `import state` ではなく関数を直に import する。
> `301_` は `apply()` の中に `state = {...}` というローカル変数を持っている。
> モジュール名で入れると、その代入によって関数の中では `state` がローカル扱いになり
> 参照が `UnboundLocalError` になる。

##### `state.py` は内部ヘルパではなく互換面

MOD から import された時点で、ここは `API = 1` と同格の約束になった。
`world_filename()` の出力を変えると、全 MOD の既存の `state/` がまとめて見つからなくなる（`ctx.write_json()` は書き方が変わるだけだが、こちらはファイルの在り処そのもの）。

| 変えてよいもの | 変えてはいけないもの |
|---|---|
| 内部の書き方・コメント | 同じキーから出る名前 |
| 新しい引数を既定値付きで足す | 既定の挙動（`suffix=".json"` を含む） |

やむを得ず変えるなら、古い名前でも読めるようにしてからにすること。

`world_filename()` は単射でなければならない。
使える文字に揃えるだけだと同じ名前になる組が出る（`"a/b"` と `"a\b"`、`"CON"` と `"_CON"`）
＝ 別の世界の保存データを自分のものとして読む事故になる。
そこで揃えた結果が元のキーと違うときだけ、キーから作った短いハッシュを後ろに付ける（普通の世界名にはハッシュが付かないので既存のファイルは変わらず引ける）。
検査は `test_state.py`。

#### 3.2.4 順序の前提は MOD 自身に宣言させる

順序ファイルは手で触るもので、こういう前提を知らない（GUI で行をドラッグすれば壊せてしまう）。
文章で書いてあるだけでは守れない:

```json
{"after":  ["103_fix_eventlog_trim"],      これより後（＝外側）に適用してほしい
 "before": ["105_fix_schema_compact"],     これより先（＝内側）に適用してほしい
 "conflicts": ["104_balance_area_bgm"]}    同時に有効にしても意味を成さない
```

`discover()` が安定なトポロジカルソートでこれを満たす。
基準の並びは `load_order.json` のままで、制約に触れない MOD の相対順は動かさない（並べ替えた意図を、制約を満たす範囲で残す）。

| 状況 | 挙動 |
|---|---|
| 制約が実体の無い MOD を指している | 捨てる。ただし `problems` に報告（名前の書き間違い） |
| 制約が無効にしている MOD を指している | 捨てる。報告もしない（相手が動いていなければ順序は意味を持たない） |
| 制約が非表示にしている MOD を指している | 捨てる。報告もしない（§3.2.5） |
| 制約が循環している | `load_order.json` の並びで動かす（ここで全滅させない）。報告する |
| `conflicts` の相手が同時に有効 | 報告するだけで、どちらも無効にしない |

`conflicts` で片方を無効にしないのは、このローダでは同じ対象に複数の MOD を重ねるのが正常な使い方で、どちらを外すべきかローダには決められないから。

> `load_order.json` を機械的な番号順に並べ直さないこと。
> 番号順は `after`/`before` を12箇所で破る（`A`→`B` は A を B より先、`A`←`B` は A を B より後に置く宣言）:
> `117`→`112` / `213`←`311` / `215`←`313` / `217`←`314`・`307` / `218`←`315` / `223`←`402` /
> `231`←`306` / `233`←`331` / `314`→`307` / `323`←`403` / `333`←`402`。
> 壊れはしない（ローダが並べ替えて動かす）が宣言と適用がずれ、
> `check_mods.py` が問題として出す。判定は `python tools/check_mods.py` が問題0になるか。

#### 3.2.5 開発者向けの MOD を非表示にする（デバッグモード）

計測 MOD（`2xx`）は原因を測るためのツールで、遊ぶだけなら要らない。
`mod.json` に `"debug": true` を付け、デバッグモードのあいだだけ動かす。

切り替えは `settings/loader.json` の `{"debug": true}`。
GUI の `gui.json` ではない（あれは GUI しか読まないが、この値はゲームの中で `discover()` が読む）。
`mod_settings.json` にも混ぜない（あちらの形は「MOD フォルダ名 → 値」）。

`loader.json` には、ほかに次の項目がある。

- `log_rotate`: ログの世代送り
- `modnpc_lift_roster`: 保存の間に MOD の NPC を名簿の反復から隠すか（§5.7）
- `stall_guard`: 作業スレッドが死んだときに待機を終えるか（§5.12）
- `drift_watch` / `drift_heal`: ゲームの更新の監視と、外れたフックの再適用（§5.13）

どれもローダ全体に効く値で、1本の MOD の設定には置かない（`229_` の設定に置いた版では、229 を入れている間は ModNPC を使う全 MOD に効いた）。

稼働の制御は `order` から外すだけで足りる。
非表示にするうえで効くのは次の3点:

| 場所 | すること | 理由 |
|---|---|---|
| `discover()` | `order` からは外し、`listed` には残す | 一覧の並びは保存時に `order` へ書き戻される。`listed` から除くと、GUI で保存した瞬間に順序ファイルから記述ごと消える |
| `_order()` | 「記載の無い MOD」の報告から外す | 無効にしたのは `disabled` ではなくローダ |
| `_sort_dependencies()` | 非表示にした相手を指した制約は報告しない | 無効にした相手と同じ扱い。`300_` の `"after": ["205_"]` が毎回警告に出ないように |

`tools/check_mods.py` は `discover(debug=True)` で呼ぶ。
静的検査は入っている MOD を全部見るので、デバッグモードの ON・OFF で検査の範囲が変わってはいけない。

`load_order.local.json` の有無で代用すると、「手元用の順序ファイルを置いている＝開発者」という暗黙の判定になる。
明示的なフラグなら、不具合報告のときに「デバッグモードを入れて再現してください」と頼める。

##### ゲーム本体が取り込んだ修正を無効にする（`superseded`）

このゲームは更新で MOD 側の修正を取り込むことがある（main_024 では6件）。
取り込まれた修正は要らなくなるが、消してしまうと退行したときに気付けない。
そこで `debug` と同じ扱いで非表示にする: `{"superseded": "main_024"}`（値は取り込まれた版）。

別の MOD が同じ働きを取り込んだときも同じ扱いにし、値はその MOD の名前にする（`105_fix_schema_compact` は `{"superseded": "127_llm_response_speed"}`。
127 が起動引数を見て、コンテキスト長を共有する起動のときだけ同じ圧縮をかける）。
デバッグモードでは非表示にした側も読み込まれるので、取り込んだ側と二重に動いて困るなら手元の順序ファイルで無効にしておく。

読み込みの扱いは `debug` と同じで、分けてあるのは非表示にした理由が違うから。
同じ見た目だと「計測のために作ったもの」と「要らなくなった修正」が混ざり、次にゲームが更新されたときどれを試しに戻すか分からなくなる。

無効にする前に、その MOD 自身のマークで確かめること。
症状が出ないだけでは、本体と MOD のどちらが直したのか区別できない（GAME.md §1.5 / §1.6）。
判定に使った根拠は GAME.md 側に残す（`mod.json` に書けるのは結論だけ）。

セーブに残るものを書き換える MOD は、無効にする理由がより強い。
`110_` は名前を書き換えてセーブに保存する一方、本体はパスの側でサニタイズするので、本体が直った後も残すとこちらだけが余計に改変する側に回る。
冪等なもの（クランプ・刈り込み）や受動的なもの（発火時に記録するだけ）は残しても害が無い。

### 3.3 同じ場面に複数の MOD が乗るとき

外側が処理を止めれば内側には呼び出しが届かない。
`304_`（取込済）が解散そのものを止めると、`303_`（取込済。外れた仲間の置き先を変える）には `remove_party_member` が来なかった。
重ねるなら「外側のラッパーが介入しないとき、内側は本来どおり動く」形にしておくこと。

マークのキーは MOD ごとに変える（同じキーだと押下が食い合う。§5.1.1）。

#### 3.3.1 同じ値を2つの MOD が書くなら、勝敗は `orig` の前か後かで決まる

適用順では決まらない。
後から書いたほうが勝つので、外側でも `orig` を呼ぶ前に書けば負ける。

| 外側の書く時点 | 内側の書く時点 | 最後に書くのは |
|---|---|---|
| `orig` の後 | `orig` の後 | 外側 |
| `orig` の前 | `orig` の後 | 内側 |

同じ MOD の中で時点が揃っていないと、相手は外側と内側のどちらに居ても負ける。
`129_balance_item_price` は画面へ出す2箇所だけ `orig` の前に書き、残り8箇所は後に書く（`405_regional_economy` との競合は VERIFICATION.md §3.19.1）。

適用順を入れ替えても解けない。
書く側を1か所にまとめる（ローダがフックし、MOD は答えだけを出す）。

値段はローダの共通フックが持つ（`prices`。§5.9）。
式を置く側も倍率を乗せる側もフックしない。

```python
prices.install(ctx, write)                      # 共通フック。何本の MOD が呼んでも1つ
prices.declare_base(owner, base_for)            # 式。1枚だけ勝つ（129）
prices.adjust(owner, fn, temporary=True)        # 補正。いくつでも登録できる（405）
```

> 書く側（129）が後処理の入口を `sys` の属性（`sys._instantale_item_price_post`）で持つ形でも競合は解ける。
> ただし入口が `sys` の文字列と `mod.json` の `"shares"` でしか見えず、
> 相手（405）を書き直したときに呼び出しが外れた（PR#12）。
> `import` で繋ぐほうが、次に書き直す人の目に入る。

#### 3.3.2 ゲームの期間はローダの連携 API で持つ（`durations`）

宿屋の宿泊1回の長さのように、ゲームが決めている期間を変える MOD（`315_vacation_custom`）と、その期間に合わせたい MOD（`330_real_estate` の自分の家の滞在）がある。
MOD どうしは import しない（§3.2.3）ので、両者はローダの連携 API で繋がる。
どちらも相手の名前を知らない。

```python
from instantale_modloader import durations

# 変える側（答えを置く）。「ゲームのままでよい」なら None を返す関数にする
durations.declare(durations.INN_STAY, stay_for,
                  owner=ctx.mod_name, write=write)

# 合わせたい側（聞く）。必ず辞書が返る。誰も置いていなければゲームの式
plan = durations.inn_stay(app)          # {"months", "days", "length", "source"}
days = durations.inn_stay_days(app)     # days が無ければ months * 30
```

| 決まり | 理由 |
|---|---|
| 既定はゲーム自身の式で、ローダが持つ | 変える MOD が無くても答えが出る。式のコピーを各 MOD に置かない |
| 置くのは値ではなく関数 | 年齢や設定で変わる。置き直す責任を読む側に持ち込まない |
| 壊れた答え（辞書でない・月数が読めない・例外）はゲームの式へフォールバックして `WARN` | 相手の不具合で自分が止まらない |
| 同じ種類を2本が置いたら後勝ち、ログに残す | §3.3.1 と同じ。両方入れた結果として扱う |
| `source` に持ち主の名前が入る | どの値がどこから来たかを後から読める |
| MOD を外したら `forget(owner)`。無効にした・apply に失敗した MOD のぶんは `boot()` が最後に外す | 置きっぱなしの答えが残らない（レジストリは注入をまたいで残る） |

連携 API の値は最後の手段にする。
ゲームから実際に観測できる値（`330_` なら宿屋の部屋の選択肢の spec に載る月数）が手に入ったら、そちらを優先する。
連携 API は「まだ観測できていない最初の1回」のためのもの。

> `sys` の属性を MOD どうしで直接共有する形（`_instantale_vacation_length`）は、
> 規約上は許される（`shares` で宣言する）が、先に配っていた 315 が後から来た 330 のために
> 名前を持つ向きになる。「共有してよい相手は最初からローダ」（§3.2.3）に合わせて
> 連携 API と既定の式をローダに置いている。

種類と、置く関数の形。

| 種類 | 答え | 置く関数 | MOD なしの値（実測） | 置いている MOD |
|---|---|---|---|---|
| `INN_STAY` | `months` / `days` / `length` | `fn(app)` | 3ヵ月＋年齢、上限6（GAME.md §2.17） | `315_vacation_custom` |
| `AREA_MOVE` | `walk_days` / `coach_days` / `coach_fare` | `fn(app, target_area_id=None)` | 90日 / 14日 / 1000G（`217_probe_area_move`） | `314_area_move_custom` |
| `TRAINING` | `days_per_year` / `course_years` / `activity_years` | `fn(app)` | 1年＝365日、開始時3年、活動は 1/2/2/3年（`231_probe_training`。GAME.md §2.17） | `332_training_custom` |

行き先で変わる期間（距離補正）は、聞く側が `target_area_id` を渡す。
種類ごとに渡すものは決まっていて、`ask` はそれを関数へ渡す。

> 訓練は暦だけを持つ（1年の日数・開始時の年数・活動ごとの年数）。代金（300 で固定）は
> 期間ではないので連携 API の外（GAME.md §2.17 の訓練の流れ）。
> 増やすときは既定の式をここに持たせ、名前を定数にする。測っていない値は書かない。
> `332_training_custom` は1段のベース期間を `days_per_year` に、修行内容ごとの倍率を
> `activity_years` に入れてここへ置く（掛け算の形が同じなので答えは正しい）。
> 代金のほうは `TrainingStartManager.__init__` の引数を自分で差し替える。
> ゲームが数える年数（残り年数の減り方）は引数に出てこないので、どちらも触らない。

#### 3.3.3 日数送りはローダが1か所だけフックする（`durations` の共通フック）

期間の値が決まっても、ゲームへ効かせるのは `elapse_days` に渡る数の差し替えになる。
これを MOD ごとにフックすると、内側には外側が差し替えた後の数が来る。
見分ける手掛かりは「MOD なしの値（90 / 14）と同じか」しか無い。
そのため相手の MOD の名前と挙動を知っている必要が出る（§3.2.3 の「共有してよい相手は最初からローダ」に反する）。

```python
# 当てる側（apply() の中で）
durations.install(ctx, write)          # 共通フック。何本の MOD が呼んでも1世代に1つ
durations.claim_days(owner, days_wish, note=days_note, write=write)

def days_wish(app, days):              # その1回に望む日数。関心が無ければ None
    return {"days": 14, "since": record["moving_at"]}

def days_note(app, days, granted):     # 決まった後に必ず来る（勝っても負けても）
    ...                                # 予算の積み上げはここ
```

| 決まり | 理由 |
|---|---|
| フックするのはローダの1か所。MOD は望みを出すだけ | 誰が何を望んだかを1か所が全部知っている。相手の名前を知らずに済む |
| 望みが1本ならその値。増やす方向も通る | 距離補正（90 → 270）が効く |
| 複数なら先に始まった事情が決め、残りは上限だけ掛ける | その日数送りを起こしたのは先に始まったほう。後から重なる一般の設定は「それ以上には延ばさない」立場にある |
| `since` は `time.time()`。言わない望みは最後尾 | 決める側に回るには「いつ始まったか」を言う |
| 壊れた望み（例外・数でない）は無視して `WARN` | 相手の不具合で自分が止まらない |
| `note` は負けた側にも来る | 予算の積み上げが、実際に進んだ日数と食い違わない |
| 0 以下の日数は誰にも聞かない | ゲームが 0 を渡した回に日数を作らない |
| `orig` は必ず呼ぶ | 日数以外の後始末（日次処理）まで飛ばさない |
| 決まった1行は望みを出した MOD のログへ | `days: 90 -> 14 (307_… decided 14; 314_… wanted 30)` |

日数が進んだ前後の処理（`325_` の、期日が来た委託を開く・`330_` の家賃の精算など）も同じ共通フックの中で呼ぶ。
MOD は `durations.on_days(owner, ctx, before=fn, after=fn)` で渡し、`elapse_days` を自分でフックしない（§3.3.21）。
前の処理は日数を決める前に、後の処理は `orig` の後に来る。
後の処理は `call.granted`（実際に渡した日数）と `call.moved`（暦の前後の差）を読める。

片付けると別の土地へ移動する依頼（`307_` / `325_`）は、移動で日数が進む。
依頼の後に日数を進める MOD（`344_`）が重ねないよう、移動する側が `durations.declare_quest_travel(owner, fn)` で答え、進める側が `durations.quest_travels(app, quest_id)` で聞く。
`fn(app, quest_id)` は真偽を返す。
依頼が片付く前（`QuestEndManager.execute` の前）に聞くこと。
片付くと記録の段階が進む。

ゲームが移動の記録（`life_log` の `<旅の記録>`）に書く日数は定数なので、共通フックで日数を変えると文が食い違う。
共通フックを設置すると、街を移った後（連携 API `arrivals` の `AREA` の `after`）に `durations.correct_travel_records(app)` が走り、文を記録の日数の範囲に合わせる。
移動の日数を変える MOD が自分で直す必要は無い（VERIFICATION.md §3.126）。

日本語表示でないときは、その言語の記録の文も直す（`TRAVEL_RECORD_FORMS` に、ゲームの正規表現の訳の表の原文と、文の中の日数の言い方の原文を置く）。

- 記録がその言語の形（英語なら `<Travel log>… taking 3 months to go from …`。`i18n.game_patterns` で見分ける。§5.17）なら、日数の言い方を書き替える
- 記録が日本語の原文の形なら、先にゲームの訳の表でその言語の文にしてから書き替える（日数を書き替えた日本語の文はゲームの訳の表に当たらず、日本語のまま画面に出るため）
- 日数の言い方は「Nヵ月」（30日の倍数）か「N日」の原文の訳（`i18n.game_translations`）。
  英語は `5 months` / `20 days`
- 表に形が無い言語（訳の言い方の空白が記録の文と違う繁体字など）は書き替えない

英語の世界のゲームが `life_log` に英語の文を書くのか、日本語の文を書いて画面で訳すのかは測っていない（どちらの形でも上の2つ目までで英語の文になる）。
日本語表示での直し方は前と同じ。

計測（200番台）は共通フックより後＝外側に適用されるので、MOD が差し替える前の生の日数を記録できる性質は変わらない（`217_` / `218_` / `231_`）。

> 「先に始まったほうが決める」を `since` で持つのは、MOD の事情の始まりが
> 呼び出しの入れ子では表せないため。`307_` の到着は `process_choice` の先の
> 別スレッドで走ることがあり（`depart()` のコメント）、`with` で囲える範囲に無い。
> 記録（`moving_at`）が既にその時刻を持っているので、新しい寿命を増やさずに済む。

#### 3.3.4 ゲームが決めている値段も連携 API で持つ（`prices`）

期間と同じ形で、ゲームが決めている額もローダが1箇所で持つ。
置き場は `instantale_modloader/prices.py`、レジストリは `durations` と同じ1つなので、片付けは `durations.forget(owner)` の1本で期間と値段の両方が外れる。

```python
# 値段を変える側（`315_vacation_custom`）
prices.declare(prices.INN_ROOM, room_price_for, owner=owner, write=write)
prices.install_inn(ctx, write)                       # 宿代の共通フック（下）

# 額へ倍率を掛ける側（`338_town_incidents` の街の出来事）。何枚でも重なる
prices.adjust_inn(owner, fn, write=write)            # fn(app, quality, price) -> 新しい額 | None
prices.install_inn(ctx, write)

# 値段を先に知りたい側（`330_real_estate` / `331_facility_investment`）
price = prices.inn_room(app, quality, write=write)   # 補正まで通した額。int か None
base = prices.inn_room_base(app, quality)            # 補正を掛ける前の額（v1.15.0 までの inn_room）

# 部屋の呼び名を文に書く側（`327_inn_quality`）
name = prices.inn_room_name(app, quality)            # 答えの "name"、無ければゲームの名前。str か None
name = prices.inn_room_name(app, quality, lang="en") # ゲームの名前を英語の形で（MOD が付けた名前はそのまま）
```

`inn_room_name` の `lang` を省けば、ゲームの名前は日本語の原文（前と同じ）。
言語コードを渡すと、ゲームの名前をローダの表（`lang/<言語>.json`。部屋のボタンと同じ綴り）のその言語の形にする。
その言語の表に無ければ英語の形に落とす（MOD の訳の表と同じ落とし先。§5.17）。
部屋の名前をプロンプトに書く MOD（`327_`）は、プロンプトの言語を渡す。

| 種類 | 答え | MOD なしの値（実測） | 置いている MOD |
|---|---|---|---|
| `INN_ROOM` | `{"price": int}`。`"name"`（部屋の呼び名）と `"label"`（ボタンの形。既定 `{name}({price}G)`）を足してよい | 犬小屋 0 / 簡易寝台 10 / 個室 100 / 高級個室 1000（GAME.md §2.17） | `315_vacation_custom` |

**宿代の共通フック**（`install_inn`。v1.15.1）。
宿代をゲームに効かせる処理はローダが持つ。
`315_` が持つと、宿代へ補正を掛ける MOD だけを入れたときに誰も効かせなくなる。
1つの世代につきフックは1組で、何本の MOD が呼んでも同じ。

| 共通フックがすること | 中身 |
|---|---|
| 部屋のボタン | `VacationStartManager` の spec のボタンの `text` を、呼び名と補正まで通した額で書き直す。MOD なしの呼び名で MOD なしの額ならゲームの文言のまま。spec と `args` は触らない（連携 API `choices` の組み直し） |
| 手持ちの断り | 額が MOD なしの額と違い、手持ちが額に満たなければ、押した時点で断る（部屋選びは残る。連携 API `choices` の `intercept`） |
| 前払い調整 | ゲームが引く前に「MOD なしの額 − 決めた額」を所持金に足す。引き落としは1回でちょうど決めた額になる。ゲームが引かなかったビルドでは返す |
| 部屋の見分け | `quality` の実値（`GAME_ROOM_PRICES`）。語彙が変わったビルドのために、画面のラベルの MOD なしの額と `quality` の対も記録する。どちらにも当たらなければ、表示も額も全部ゲームのまま |

補正の関数が受け取る `quality` はゲームの語彙に直したもの（`kennel` / `bunk` / `private_room` / `luxury_suite`）。
補正を外すのは `durations.forget(owner)`（品の補正・期間と一緒に外れる）か `prices.forget_inn_prices(owner)`。
無効にした・消した・改名した MOD の補正は、`boot()` と `unload()` が宿代の補正の持ち主（`prices.inn_price_sources()`）も数えて外す。

知らない `quality` では None を返す。
「分からない」と「0」を別の答えにしてあるのは、ゲームの更新で語彙が変わったときに推定の額を前払いしないため。

> 額を先に知りたい理由。
> 自分の建物での滞在はゲームの宿泊を起こすので、ゲームは宿代を引く。
> ゲームは所持金を `player.gold` に直接書いていて、引き落としの瞬間をフックできる関数が無い
> （リコンの一覧にも支払いの関数は無く、フックできるのは `VacationStartManager` の
> `__init__` / `execute` / `method` だけ）。
> 引かせてから所持金の差を返す形だと、差を取る区間の中で暦も進むので、
> 同じ区間で金を動かした MOD のぶんまで巻き込む。
> 先に足しておけば引かれて元に戻り、正常な回は引き算そのものが要らない
> （前払い調整。`314_` の運賃・`315_` の宿代と同じ方法）。
> 帳尻が合わない回だけ WARN を出して差を戻す。

#### 3.3.5 人物ごとの装備の数も連携 API で持つ（`combat`）

装備欄を持つ MOD（`333_equipment_slots`）と、戦闘の数を組む MOD（`319_battle_tactics`）は互いを import しない。
「この人物の装備は攻撃力いくつ・防御力いくつ」だけを `instantale_modloader/combat.py` で受け渡す。

```python
# 置く側（333）。答えは装備の側の値だけ（合算するならその結果）。装備が無ければ None
combat.declare(combat.ATTACK, lambda app, holder: ..., owner=owner, write=write)
combat.declare(combat.DEFENSE, lambda app, holder: ..., owner=owner, write=write)

# 聞く側（319）。誰も置いていなければ None ＝ ゲームのまま
weapon = combat.attack(app, attacker)      # 仲間の攻撃 = 従来 + 2×√(能力 × weapon) × 率
armor = combat.defense(app, defender)      # 仲間の防御 = 本体の値 + armor × 率

```

敵ごとの体力と一撃の強さの率（％）も `combat` で受け渡す。
敵の体力と一撃に率を掛ける MOD（319）が聞き、特定の敵を受け持つ MOD（`339_town_factions` の刺客）が答える。
答えは敵ごとなので、答える MOD は何本でもよい（順に聞き、最初に数を返した答えを使う）。

```python
# 率を掛ける側（319）。率を掛けている MOD として連携 APIに登録し、敵ごとに率を聞く。誰も答えなければ自分の既定
combat.declare(combat.ENEMY_SCALER, lambda app, holder: True, owner="319_battle_tactics")
percent = combat.enemy_percent(combat.ENEMY_HP, app, enemy, ENEMY_HP)
percent = combat.enemy_percent(combat.ENEMY_DAMAGE, app, attacker, ENEMY_DAMAGE)

# 答える側（339）。受け持たない敵は None。率を掛ける MOD が居るかは enemy_scaler()（居なければ自分で HP を増やす）
combat.declare_enemy(combat.ENEMY_HP, lambda app, enemy: ..., owner="339_town_factions")
combat.declare_enemy(combat.ENEMY_DAMAGE, lambda app, enemy: ..., owner="339_town_factions")
combat.enemy_scaler()                      # 率を掛けている MOD の名前 / ""
```

持ち主はどれも MOD のフォルダ名（ローダが起動のたびに、適用されなかった MOD の分をこの名前で外す）。

`combat` は数だけを持つ。
装備欄の出し入れと身に着けている品は `equipment`（§3.3.6）。

| 決まり | 理由 |
|---|---|
| 答えは装備の値。1 発の数にするのは聞く側 | 能力・体力・帯・レベル差は戦闘の MOD の持ち物。連携 API が式を持つと 2 か所に式ができる |
| 仲間の装備は上乗せにしかならない | MOD なしのゲームは仲間の武器を読まない（公式の回答）。弱い武器を持たせて弱くなる形にすると、装備欄が罰になる。「大きいほう」も駄目で、仲間の元の値（体力・レベル由来）が装備の式より常に大きく一度も効かない（実機）。元の値に率を掛けて足す |
| プレイヤーは連携 API を通さない | 本体自身が `get_base_damage_value` / `get_instant_damage` に装備の値を渡す。333 はそこをフックする。319 は渡された値を使う |
| 例外・負の数・数でない答えは None | 聞く側はゲームのままにする。壊れた答えで戦闘を止めない |
| ロードの後でウィンドウをまだ開いていない持ち主にも答える | 本体は仲間の `equipments` を保存しない。ウィンドウを開くまで答えないと、ロードしてすぐの戦闘で仲間の装備が効かない（VERIFICATION.md §3.77）。答えるために装備欄を組み直さない（戦闘の計算の中から呼ばれる） |
| 無効にした・apply に失敗した MOD のぶんは `boot()` と `unload()` が外す（`durations.forget` の片付けに繋いである） | レジストリは注入をまたいで残る。残すと無効にした MOD の旧い関数に聞き続け、仲間の装備の値が戦闘の数に乗り続ける（VERIFICATION.md §3.80） |

公式が NPC に武器を参照させない理由は「審判 LLM の文脈に全員の装備を書くと小規模モデルで壊れる」で、数の側の理由ではない（`401_` が文字数の予算で抑えている）。
数だけを足す判断は VERIFICATION.md §3.70。

#### 3.3.6 装備欄の出し入れも連携 API で持つ（`equipment`）

装備欄を持つ MOD（`333_equipment_slots`）と、仲間の装備を扱う MOD（`402_` の受け渡し・`401_` の審判への文・`407_` の初期装備・`408_` の見た目）は互いを import しない。
仲間の品を装備欄へ入れる・戻す、身に着けている品を答える、を `instantale_modloader/equipment.py` で受け渡す。
戦闘の数（§3.3.5）とは置き場を分けてある。

```python
# 置く側（333）
equipment.declare(equipment.TOGGLE, npc_toggle, owner=owner, write=write)
equipment.declare(equipment.EQUIP, npc_equip, owner=owner, write=write)
equipment.declare(equipment.EQUIPPED, npc_equipped, owner=owner, write=write)
equipment.declare(equipment.GEAR, worn_of, owner=owner, write=write)

# 聞く側。None なら装備欄の MOD が居ない（または答えられない）
done = equipment.toggle(app, npc, item)     # 開いているウィンドウの上で入れる／戻す（402 の「装備／外す」）
done = equipment.equip(app, npc, item)      # ウィンドウを開かずに入れる（407 の初期装備）。"equipped" / 拒否の理由の文字列 / None
flag = equipment.equipped(app, npc, item)   # True / False / None
worn = equipment.gear(app, holder)          # [(部位, 品), ...] / None。主人公にも答える
```

本体は仲間の `equipments` を保存しない（GAME.md §2.13.3）。
ロードをまたいで仲間の装備が残るのは装備欄の MOD の保存データだけなので、仲間に装備させたい MOD は `equip` を通す。
`402_` の受け渡しのウィンドウの「装備／外す」も、装備欄の MOD が `TOGGLE` を置いているとき（`equipment.source_of(equipment.TOGGLE)` が空でない）だけ出す。
`equip` が None のとき（装備欄の MOD が居ない）、`407_` は品を持ち物に渡すだけで終える。

仲間の `equipments` を書くのは装備欄の MOD だけ。
`equipped` が None でない（装備欄の MOD がその持ち主を持っている）とき、402 は受け渡しのドラッグでも解除や参照の掃除をしない。
書き手が 2 本あると、装備欄から
主人公側へ引いた品が仲間の持ち物にも残った（VERIFICATION.md §3.70）。

| 決まり | 理由 |
|---|---|
| `equip` はウィンドウを開くときと同じ経路を通す | 保存データに位置を書き、装備欄の辞書を組み直し、`equipments` を合わせる。経路を分けると、ウィンドウを開いたときの組み直しと食い違う |
| `equip` は先に主人公の装備欄を組む | 仲間の分だけ組むと「今の周回で組んだ」フラグが立ち、主人公の空の辞書を装備なしと読んで本体の武器と防具を外す（333 版22） |
| 例外・崩れた形の答えは None | 聞く側は元の読み方（`equipments`）に戻る |
| 無効にした・apply に失敗した MOD のぶんは `boot()` と `unload()` が外す（`combat` と同じ） | 残すと、無効にした装備欄の MOD の保存データへ聞く側が読み書きし続ける |

##### 身に着けている品を、装備欄の MOD が居なくても読む（`worn`）

`gear` が None のときに本体の `equipments` へ戻る読み方は、`equipment.worn` が持つ:

```python
items = equipment.worn(app, holder)               # [(部位, 品), ...]。何も無ければ []
items = equipment.worn(app, holder, free=False)   # 装備欄の自由枠（部位が equipment.FREE_PREFIX の "free" で始まる）を外す
bare = [item for _region, item in equipment.worn(app, holder)]    # 品だけ要るとき
```

- `gear` の答えがあれば、その部位の名前と並び（優先順）を使う
- 答えが None なら本体の `equipments` の weapon / wearable を読み、部位は `""` にする。
  本体の2つの枠は、装備品の種類ごとの入れ物で、装備欄の部位ではない。部位の名前として LLM や画面へ渡さないため
- `equipments` の値がロード直後の id の文字列なら持ち物から引き当て、引けなければ数えない。
  真偽値は品とみなさない
- 同じ品は最初に出た部位で1度だけ返す
- `gear` が `[]` を返したら本体の枠へは戻らない。
  `holder` が None なら `[]`

MOD が `gear` を聞いて None なら `equipments` を読む、を各自で書いていた形の代わりに使う。
素の装備品を数えたくない用途（装備欄の MOD が居るときだけ効かせるもの）は `gear` を直に使う。

##### 貸し（その場面のあいだだけ別の品で戦わせる）

`336_` の脱獄の決行は、押収された装備の代わりに即席の武器・防具で戦う。
持ち物にも装備欄にも触らず、本体が読む `equipments` の2つだけを場面のあいだ差し替える。

```python
# 貸す側（336）
equipment.install(ctx)                                   # apply() の中。セーブの書き出しとロードを1世代に1回だけフックする
item = items.make_loose(app, player, 品の辞書, "jailbreak_weapon")   # ゲームの生成で作り、持ち物には入れない
equipment.lend(app, player, {"weapon": item, ...}, owner=owner)
equipment.end_loan(app, player)                          # 場面が終わったら返す

# 聞く側
equipment.loan(app, holder)      # {"weapon": 品, ...} / None
equipment.lender(app, holder)    # 貸した MOD の名前 / None
```

| 決まり | 理由 |
|---|---|
| `equipments` の weapon / wearable を貸した品に向け、本体の `ItemEquipManager.equip_item` で画面上部の Atk/Def を描き直す | 本体のダメージ・防御・審判への「weapon: 名前(説明)」は `equipments` を読む。ここを変えれば数と文が揃う（実機） |
| 貸しの間は `gear` と `combat` が貸した品を答える（置いた MOD に聞く前に） | `401_` の審判への部位の文と `319_` の数が装備欄の本物を読まない（実機で、審判へのリクエストに本物の品の名前が1つも出なかった） |
| 装備欄の MOD は貸しの間、本体の装備を組み直さず、合算もしない | `333_` は戦闘の1手ごとに装備欄から `equipments` を組み直す。貸しの間も組み直すと2手目から本物の装備に戻り、装備の効果音も毎手鳴る |
| セーブには元の装備の id を書く（`write_obfuscated_json_file` のフック） | 貸した品は持ち物に居ないので、その id がセーブに残るとロードで引けない。途中で落ちても、ロードすれば元の装備に戻る（実機） |
| ロード（`World.__init__`）は貸しを捨てる。場面に戻ったら貸す側が貸し直す | 貸しは持ち主の実体ごとに持つ。ロードで実体が入れ替わる。336 は決行の記録（`jail_break`）を見て、戦闘の続きに戻ったときだけ貸し直す |
| 返すときは貸した品を指している種類だけ戻す | 貸しの間に持ち主が着け替えた種類まで戻すと、着け替えが消える |
| 重ねて貸しても、返し先は最初に貸す前の装備 | 2回目の貸しの前の値（1回目の貸した品）へ戻すと、貸した品が残る |
| 貸した MOD を無効にすると `forget` が返す | 残すと、無効にした MOD の品で戦い続ける |

#### 3.3.7 施設に着いた場面で話しかける人も連携 API で分け合う（`arrivals`）

施設に着いた直後にゲーム本来の会話を始める MOD（`300_event_facility_arrival` など）が2本あると、同じ到着で2つの会話が始まって噛み合わない。
`instantale_modloader/arrivals.py` で、どちらが話しかけるかを決める。

```python
arrivals.install(ctx, write)                 # apply() の中。移動を数えるラッパーを1世代に1つ
arrivals.offer(app, owner, priority)         # 話しかけると決めたとき（移動の直後）
if arrivals.winner(app) not in (None, owner):   # 会話を始める直前（手が空いてから）
    return                                   # 譲る
arrivals.withdraw(app, owner)                # 始める前に取りやめたとき（施設を出た等）だけ
```

| 決まり | 理由 |
|---|---|
| 到着は移動の番号で見分ける（`install` が `move_phase` の `orig` の前で数える） | 施設と時刻で見分けると、同じ施設に入り直したとき前の到着の申し出が残り、譲り続ける |
| 申し出は移動の直後、確かめるのは会話を始める直前 | 始める直前（`when_idle` の後）には、同じ到着の申し出がそろっている |
| 会話を始めた後も申し出は下げない | 下げると、後から確かめた側に申し出が無いように見えて2本目の会話が始まる |
| 同じ優先度なら先に申し出た方 | `300_` の優先度は 0（ほかに話しかける MOD が居れば譲る） |
| 移動の語りに1行足す形（`300_` の narration モード）は分け合いに加わらない（申し出も確かめもしない） | 1行は `move_phase` の内側で先に出てしまい譲れない。申し出だけ出すと、同じ優先度で後から申し出た MOD が会話を始めないこちらに譲って黙る。同じ到着でほかの MOD の会話と重なることは受け入れる |

`install` を呼ぶ MOD が無いときだけ、施設と時刻（`WINDOW_SECONDS`）で見分ける。
申し出る MOD は `install` も呼ぶこと（フックのマークは前の世代のものも残るので、`offer` だけだと番号が進まず、申し出が次の到着へ持ち越される）。
優先する側が会話を諦めたとき（手が空くのを待ちきれなかったなど）は `withdraw` で下げる。
下げないと、譲った側もその到着で話さない。

着いた前後の処理（施設なら `move_phase`、街なら `AreaMoveManager.execute`）も、この連携 API が1か所だけフックして呼ぶ（§3.3.21）。
`arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)` で登録すると番号のフックも設置される（`install` を呼んだのと同じ）。
街の移動の組み立て（`AreaMoveManager.__init__`）の前後と行き先の読み方（`AREA_SETUP` / `move_of`）も §3.3.21 にある。
話しかけると決めた MOD が会話の第一声を差し替える予約は `arrivals.opening`（§3.3.41）。

#### 3.3.8 会話で上げられる好感度の上限も連携 API で分け合う（`talk_affinity`）

会話の中身で好感度を上下させる MOD は、全員に同じ上限を使う。
一方で、好感度を関係の進み具合の目安に使う MOD もある（好感度が上がると態度が和らぐ相手など）。
その相手が会話だけで上限まで上がると、その MOD が用意した機会を飛ばして関係が進んでしまう。
`instantale_modloader/talk_affinity.py` で、相手を持つ MOD がその相手の上限を狭められるようにする。

```python
talk_affinity.limit(owner, ctx, fn)          # 相手を持つ側。apply() の中。fn(app, npc_id) -> 上限 / None
value, by = talk_affinity.ceiling(app, npc_id, 自分の上限)   # 好感度を上げる側。上げる直前
```

| 決まり | 理由 |
|---|---|
| 返すのは自分の上限とほかの MOD が指定した上限のうちいちばん低いもの（`by` はそれを決めた持ち主、自分の上限のままなら None） | 狭めるだけで広げない。広げる API があると、上げる側が決めた釣り合いを他の MOD が崩せる |
| 下げる方には関わらない | 嫌われるのを止める理由は、相手を持つ側に無い |
| 登録は持ち主ごとに1つで、同じ持ち主は差し替える | 注入し直すたびに新しい世代が登録し直す |
| 登録した ctx が用済み（`ctx.superseded()`）なら数えない | 新しい世代でその MOD が外れたとき、前の世代の登録が残って効き続けないように |
| `fn` が例外を送出したら上限を指定しなかったものとみなす（`errors` に残す） | 上限を聞けないことで好感度の判定ごと止めない |

#### 3.3.9 全域手配の線と追手の戦闘も連携 API で分け合う（`wanted`）

`336_crime_overhaul` の追手（もと `316_bounty_hunter`）は「全ての土地の手配の重さの合計がこれ以上なら、手配されていない土地に居ても追ってくる」線を持つ。
手配度を時とともに戻すような MOD は、その線を越えて戻して全域手配を解いてしまわないよう、線を知りたい。
`instantale_modloader/wanted.py` で、線を持つ MOD が置き、手配を動かす MOD が聞く。
重さの数え方（手配度が 0 からどれだけ下か。手配されていない土地は数えない）も同じモジュールが持ち、追手の条件と強さもこれで数える。
線を置く追手と線を読む時効はどちらも `336_` の中の機能だが、窓口を通して読む（ほかの MOD が線を置いたときも同じ形で効く）。

```python
wanted.declare_hunted(owner, ctx, fn)       # 線を持つ側。apply() の中。fn(app) -> 合計の線 / None（いまは全域から追わない）
line, by = wanted.hunted_line(app)          # 聞く側。誰も置いていなければ (None, None)
wanted.weight_of(手配度) / wanted.total_of({土地: 手配度}) / wanted.total_weight(character)
wanted.on_hunt_end(owner, ctx, fn)          # 追手の戦闘の終わりを受ける側。fn(app, hunt)
wanted.hunt_ended(app, hunt)                # 追手を出した側。戦闘の終わり（BattleEndManager.end_phase の後）
wanted.declare_shop_pressure(owner, ctx, fn) # 店の値の率を置く側。fn(app) -> いま居る土地の率（0〜1）/ None
rate, by = wanted.shop_pressure(app)        # 率を読む側。誰も置いていなければ (0.0, None)
wanted.take_shop_pressure(owner, ctx)       # 率を引き受けて値段に掛ける側。apply() の中
taker = wanted.shop_pressure_taker()        # 率を置いた側が確かめる。引き受けた持ち主 / None
```

引き受ける持ち主が2つ以上あるときは、持ち主の名前の並び（`sorted`）で先頭の、まだ生きているものが引き受ける。
同梱で引き受けるのは `341_` だけ。

`hunt` は `{"by", "outcome", "difficulty", "here", "total"}`。
`outcome` はゲームの `BattleEndManager(app, end_type)` の `end_type`（勝ち `'won'`・逃げ `'escaped'`。GAME.md §2.10）を渡す。
どの戦闘が追手の戦闘かは、追手を出した MOD にしか分からない（ゲーム自身の衛兵と同じ戦闘を使うので、戦闘の側からは見分けられない）。
そのため通知する側は追手を出した MOD に限る。
追手（`336_` の `hunter.py`）は自分が組んだマネージャの `start_battle` でフラグを立て、終わりで1回だけ通知する（`by` は `336_crime_overhaul:hunter`）。
別の戦闘が始まったらフラグを捨てる（追手に負けてゲームオーバーになった後の戦闘と取り違えない）。
倒したときの前金は追手の機能自身が同じ終わりで払う（追手が来なければ働かない機能なので）。
同梱の MOD で終わりを受けているものは今は無いが、通知はほかの MOD が追手の戦闘に何かを足す入口として続ける。

店の値の圧は、手配中の土地で店の値段をどれだけ動かすか（率）と、どちらへ動かすか（向き）を分けるための API（2026-10-20）。
率は手配を数える `336_crime_overhaul` が持ち（手配の重さ × 1点あたり、上限あり）、向きは店主の人柄から決める `341_shopkeeper_attitude` が持つ。
引き受けた MOD が居る間、率を置いた MOD は自分では値段もメッセージも出さない（同じ店で二重に掛けない）。
居なければ率を置いた MOD が自分の決まりで掛ける。

| 決まり | 理由 |
|---|---|
| 線を置く MOD が入っていなければ `(None, None)`。聞く側は全域手配そのものが無いとして扱う | 追手の MOD を無効にした遊び方で、ありもしない線に止められない |
| 追手は、切っている・発生率 0・来る場面を全部 OFF にした設定では線を置かない（`None`） | 追手が来ない設定は、入っていないのと同じ |
| 複数が置いたらいちばん低い線（`by` はそれを置いた持ち主） | どれか1つの条件を満たせば追われる |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら線を置かなかったものとみなす（`errors` に残す） | `talk_affinity`（§3.3.8）と同じ |
| 設定は聞かれたときに読む（`fn` が関数なのはこのため） | GUI で線を変えたら次の問い合わせから効く |
| 終わりの受け手には `hunt` のコピーを渡し、受け手が例外を送出しても残りの受け手へ届ける（`errors` に残す） | 受け手の不具合で追手の MOD の後始末（手配度の戻し）を止めない |
| 店の値の率は複数が置いたらいちばん大きいもの。1 で止め、None・真偽値・例外を送出した関数は置かなかったものとみなす | どれか1つの手配で店は身構える |
| 率を引き受けた持ち主は、登録した ctx が用済みでない間だけ返す | 引き受けた MOD を無効にした注入で、率を置いた MOD が自分で掛ける形へ戻る |

#### 3.3.10 ゲームの衛兵の戦闘を起こすのも連携 API で（`guards`）

`336_crime_overhaul` の追手（もと `316_bounty_hunter`）と脱獄の決行は、どちらもゲームの衛兵の戦闘を借りて、強さだけを変えて起こす。
強さは `create_guard_enemies` の中から呼ばれる2か所（`guard_npc_generator` の難易度と `generate_enemy_instance_from_quest_dict` の難易度）に届く数1つで決まる（GAME.md §2.20）。
同じ2か所を MOD ごとにフックすると、どちらの差し替えが勝つかがラッパーの重なる順で決まってしまうので、`instantale_modloader/guards.py` が1つだけフックする。

```python
guards.install(ctx)                      # apply() の中。何本の MOD が呼んでも1つの世代に1回だけフックする。記録は modloader.log
phase = guards.build(app, difficulty)    # BattleStartManager(app, 'guard', None) を組む。difficulty が None なら強さはゲームのまま
screen.start_phase(app, phase, "衛兵")   # 起こすのは MOD
guards.arm(phase, difficulty)            # 組んだ後に強さを決め直す・None で外す
```

| 決まり | 理由 |
|---|---|
| 差し替えるのは、組んだマネージャの `start_battle` の中だけ | 時間で開けておくと、その間にゲーム自身が出した衛兵まで強くする（`316_` で起きた） |
| 組んだマネージャには弱参照でマークを付け、`start_battle` を抜けたら外す | 起こさずに捨てたマネージャのマークを残さない。1回の戦闘で使い切る |
| 敵の実体の難易度の位置は、数が1つならそれ、複数なら実測の5番目 | 引数が増減しても追随する。見つからなければ元のまま作らせる |
| 改名やいつ起こすかは MOD が持つ | 連携 API は強さだけ。追手の改名や脱獄の本文（どちらも `336_`）は場面ごとに違う |

#### 3.3.11 倒れた戦闘を死なせずに終えるのも連携 API で（`defeat`）

ゲームは主人公が倒れると `BattlePhaseManager.check_battle_end` の中で `GameOverManager` を作る（ゲームオーバーでセーブが消える）。
`334_colosseum_custom`（闘技場の負け）は、倒れても話を続けたい。
そこで `instantale_modloader/defeat.py` が1つだけフックし、MOD は「この戦闘は引き受ける」だけを登録する。
切り上げの手順は次のとおりで、`334_` の実機で通したもの。

1. 体力を戻す
2. ゲーム自身の逃走と同じ状態にする
3. `BattleEndManager(app, 'escaped')` を起こす
4. 残りの手を飛ばす
5. 直後の敵の欄の 0 除算を捕捉する

`336_crime_overhaul` は、脱獄の決行で倒れたらゲームオーバーにしたので使っていない（2026-10-05）。

```python
defeat.install(ctx)                      # apply() の中。1つの世代に1回だけフックする。記録は modloader.log
defeat.declare(owner, ctx, decide)       # decide(app) -> None（知らない戦闘）/ {"text": 本文の1行, "hp": 残す体力, "then": fn(app)}
defeat.surrendering()                    # 切り上げの終わり方を起こしている最中か（その中で走る end_phase から見る）
```

| 決まり | 理由 |
|---|---|
| 聞くのは主人公の体力が 0 以下のときだけ。最初に dict を返した登録の戦闘として切り上げる | どの戦闘が自分のものかは MOD にしか分からない（闘技場のフラグ・自分が起こした戦闘のマーク） |
| 切り上げた `BattlePhaseManager` にマークを付け、以後の判定は「決着した」を返し、残りの手（`handle_battle_situation` / `reduce_status_turns_and_log`）は飛ばす | 切り上げた後もゲームの戦闘の繰り返しが敵の次の手を処理し、消えた敵を引いて `KeyError` でワーカースレッドが死んだ（`334_` の実機） |
| 戦闘の中で一覧から外される主人公の値を記録し、ゲームが戻さなかったときだけ戻す | 倒れた主人公はどこにも預けられない。預かりへ入れれば逃走と同じくゲームが戻す（GAME.md §2.10） |
| 倒れた仲間は扱わない | 一覧へ戻すか（`334_` は戻す）は MOD が決める |
| 逃走の終わり方なので、ゲームはその土地の手配度を 10 下げる | 戻すかは MOD が決める（`334_` は戻す設定がある） |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`decide` / `then` が例外を送出したら何も返さなかったものとみなす | `wanted`（§3.3.9）と同じ |

#### 3.3.12 掲示板に出さない依頼と、依頼に添える事情も連携 API で（`board`）

ゲーム自身の依頼の生成で依頼を作り、ギルドの掲示板からは隠して自分の入口から受けさせる MOD がある（`336_crime_overhaul` の裏の仕事・処刑場からの脱出）。
掲示板の依頼を拾って片付ける MOD は、世界の依頼の一覧から「その土地の未完了の依頼」を選ぶ。
連携 API が無いと、隠した依頼まで拾って片付けたことにし、裏の依頼掲示板からも消してしまう（2026-10-05 の実機）。

```python
board.declare_kept_off(owner, ctx, fn)   # 隠す側。apply() の中。fn(app) -> 掲示板に出さない依頼の id の並び
board.kept_off(app)                      # 読む側。文字列の id の集合（誰も置いていなければ空）

board.declare_notes(owner, ctx, fn)      # 事情を置く側。fn(app, quest_id) -> 事情の辞書 / None
board.declare_notes(owner, ctx, fn, story=True)   # 物語の依頼の事情を置く側。fn の形は同じ
board.declare_listing(owner, ctx, fn)    # 一覧を出す側。fn(app) -> {"title": 題, "search": 探すボタンの文言} / None
board.notes(app, quest_id)               # 読む側。まとめた事情（下の表の鍵がすべて在る）
board.notes(app, quest_id, story=True)   # 読む側。物語の依頼の事情
board.listing(app)                       # 読む側。いま出ている MOD の一覧（`owner` を足す）/ None
board.fee(reward, pct)                   # 両方。`options` の `pct` で報酬から引く額（端数は切り捨て）
```

掲示板を自分の画面で見せる MOD（`931_quest_board`）は、ゲームの選択肢に出ている依頼を読んで描く。
選択肢には題しか無いので、ほかの MOD が変えた報酬や減るスタミナは分からず、MOD が自分の入口で出す一覧（`336_` の裏の依頼掲示板）もギルドの掲示板と見分けられない。
そこで、変えた MOD が事情を、一覧を出す MOD が題を置く。

| 事情の鍵 | 中身 | 2つの MOD が置いたとき |
|---|---|---|
| `mult` | 報酬の倍率 | 掛け合わせる |
| `stamina` | 片付けたときに主人公から減るスタミナ（少なくとも減る量） | 後の登録 |
| `kind` | 依頼の種類の名前 | 後の登録 |
| `summary` | 依頼の概要の差し替え（MOD が概要に足した1行を除いた文など）。空文字なら、見せる概要が無い | 後の登録 |
| `days` | 取り下げられるまでの日数 | 少ないほう |
| `rows` | `(見出し, 中身, 調子)` の並び。調子は `"gain"` / `"loss"` / None | 並べる |
| `options` | 受ける前に入れ切りできることの並び。1件は `{"text", "note", "pct", "on", "press"}` | 並べる |

文は、置く側が画面の言語に訳して渡す。
`options` は、`336_` の証拠隠滅のように、報酬の一部と引き換えに条件を変えるもの。
`pct` は入れたときに報酬（倍率を掛けた後）から引く割合（%）で、省けば 0。
`press(app)` は入れ切りを置いた側で替えるだけで、読む側は押した後に事情を聞き直して描く。
引く額は両方が `board.fee` で出す（画面に出した額と、片付けたときに引く額が1ゴールドもずれないように）。
検査は `test_board.py`。

| 決まり | 理由 |
|---|---|
| 読む側は、置かれた依頼を狙わない・自分の都合で隠さない・未完了の数から引かない | 掲示板から隠すのも数を引くのも置いた MOD がやる。両方がやると二重に引く |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら何も置かなかったものとみなす | `wanted`（§3.3.9）と同じ |
| 物語の依頼の事情は `story=True` で別に登録し、別に聞く。両方に答える MOD は2回登録する（`142_`） | 物語の依頼は別の表にあり、id が街の依頼と重なる（GAME.md §2.9.1）。同じ関数に聞くと、街の依頼しか知らない MOD が id の同じ別の依頼の事情を答える |
| 片付いた依頼も置いてよい（`336_` は片付いた裏の仕事も置く） | `301_quest_from_conversation` が、掲示板に出ない依頼を、誰が行ったかを隠した噂にする（§3.3.23）。掲示板は片付いた依頼を出さないので、隠す側の数には響かない |

#### 3.3.13 主人公が閉じ込められていることも連携 API で（`confinement`）

ゲームは服役中も居場所を動かさず、閉じ込められているというフラグも持たない（GAME.md §2.20）。
`336_crime_overhaul` は牢の中で同房の囚人との会話を起こす。
その会話に `301_quest_from_conversation` が「この話から依頼を作る」「依頼を受ける（話を切り上げる）」を足すと、依頼を受けて牢から出られてしまう（2026-10-05 の実機。2つとも並んだ）。
`316_bounty_hunter` は、服役中かどうかを選択肢から読む。
`336_` の脱獄の一覧にはゲームの服役のボタンが無いので、その画面を牢の外と取り違えて追手を起こした（2026-10-06 のコードレビュー）。

```python
confinement.declare(owner, ctx, fn)   # 閉じ込める側。apply() の中。fn(app) -> 理由の文字列 / None
why, by = confinement.why(app)        # 読む側。誰も閉じ込めていなければ (None, None)
```

| 決まり | 理由 |
|---|---|
| 読む側は、閉じ込められている間は場を動かす選択肢（依頼・移動・雇用など）を足さず、場を動かす出来事（追手など）も起こさない | 閉じ込めている MOD は他の MOD の選択肢と出来事を知らない。足す側・起こす側が自分で引く |
| 閉じ込める側は、ゲームの服役のボタンが並ばない牢の中の画面で理由を返す（336 は同房の囚人と会話している間と、脱獄の一覧の間） | 服役の毎年の画面はゲームの服役のボタンが並ぶので、読む側はそこから分かる。施設の画面ではないので、施設に足す選択肢ももともと出ない |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら閉じ込めていないものとみなす | `wanted`（§3.3.9）と同じ |

#### 3.3.14 選択肢のボタンは連携 API で（`choices`）

選択肢にボタンを足す MOD は、守ることが多く、どれか1つ抜けると壊れる。
- 組み直し（`refresh_choice_buttons`）は `to_display_buttons` までで、画面には描画しない（GAME.md §2.2）
- セーブはボタンの `text` と `spec` だけを書き、MOD のマークは消える。
  ロードするとマークの無い残骸が戻る（`ui.Screen.prune_stale`）
- ロードの途中の組み直しでは、人物（`world.characters`）がまだ 0 人かほぼ空で、名簿もまだ空。
  人物を見て出すボタンは、そこでは出ない（2026-10-06、`336_` の「盗品を売る」「〈名前〉の手引きに賭ける」）。
  会話の相手がまだ居ない形のときは、仲間を見分けて消すボタンが消えずに出る（2026-10-18、`301_`。VERIFICATION.md §3.102）
- MOD のボタンを押しても、ゲームは保存しない。
  払った額や記録だけが進んだ形が、ロードで食い違う（`336_` の衛兵の買収と裁判）

連携 API は、これを1か所で引き受ける。
MOD が登録するのは「組み直したときに何をするか」と「自分のマークのボタンが押されたら何をするか」だけ。

```python
screen = ui.Screen(ctx, write, tag="…", mark=MARK)        # マークのキーは MOD ごとに別（`mod_` で始める）
choices.provide(ctx, screen, refresh=fn, after=fn2, presses={"マークの先頭": handler, ...}, intercept=fn3, trim=fn4)
#   refresh(app, buttons)  組み直しの前。ゲームの一覧（`app.buttons`）を直に書き換えてよい。一覧が空でも None でも呼ぶ
#   trim(app, buttons)     全部の MOD の refresh の後（組み直しの前）。ほかの MOD が足したボタンまで含めて一覧を絞る。
#                          `339_` の刺客の会話のために足した（`301_` が後から「依頼を受ける（話を切り上げる）」を足し、
#                          戦わずに抜けられた。実機）。画面を自分のボタンだけにするなら、いまは宣言型の APIの claim（下）
#   after(app)             組み直しの後（`to_display_buttons` が組み上がった後）
#   handler(app, action)   `screen.mark_of(entry)` が「マークの先頭」で始まるボタンが押された。ゲームの押下へは流さない。
#                          True を返すと、連携 APIがゲーム自身の保存を呼ぶ（払った・保存データを変えた）
#   intercept(app, entry, button_index)
#                          どのボタンが押されても、マークの振り分けの前に呼ぶ（ゲーム自身のボタンを spec で見て拒否する・
#                          手前で何かする MOD のため）。True を返すと押下を止め（ゲームへ流さない）、
#                          連携 APIがゲーム自身の保存を呼ぶ（握った押下ではゲームが保存しないため。v1.23.0 まで呼んでいなかった）
choices.pressed()          # いま押下を配っているボタン（handler / intercept の中で読む）
choices.refreshing()       # いま配っている組み直しの (args, kwargs)（refresh / after の中で読む。`reset_page` など）
choices.from_save()        # ロードで戻った選択肢の組み直しか（refresh の中で読む）。世界が入れ替わってから、人物が揃った後の最初の組み直しまで真。
                           # 文言はセーブに保存された物で、前の起動で MOD が書き換えたことがある。ゲームの文言として元の値を記録する MOD は、真の間は記録しない（prices の宿代）
choices.ready(app)         # 人物が揃っているか（ロードの途中は False）。会話中なら、その相手が人物に居ることまで見る
```

呼ぶ順は、MOD が自分でラッパーを重ねたときと同じにしてある（移行しても並びが変わらない）。
ラッパーは後から読み込んだ MOD ほど外側に重なるので、`refresh` / `intercept` は後から読み込んだ MOD が先、`after` は先に読み込んだ MOD が先。
`trim` は全部の `refresh` の後で、`refresh` と同じく後から読み込んだ MOD が先。
ローダの部品（持ち主が `loader:` で始まる。`loader:modfacility`）は、どの起動でも MOD より先に読み込んだものとして並ぶ。
`modfacility` が登録されるのは、1回目の起動では MOD（330・331）の apply の中、2回目からは MOD の前の共通フックの立て直し（§3.5）の中。
末尾に付けると、起動ごとに呼ぶ順が変わる（v1.18.0 のレビュー）。

| 連携 API が引き受けること | 中身 |
|---|---|
| ラッパーは連携 API の1つだけ | `refresh_choice_buttons` / `on_button_press` / `save_game` を、1つの世代につき1度だけフックし、登録した MOD へ配る |
| マークの持ち越し | 保存の直前に、マークの付いたボタンの `(text, spec, 印)` を世界×主人公の保存データ（`state\choices\`）に書く。ロードの後の最初の組み直しで、同じ `(text, spec)` のボタンにマークを付け直す。`MARK_PREFIX`（`mod_`）で始まるマークなら、連携 API に登録していない MOD のマークも戻る |
| ロードの後 | 組み直しが人物の揃わないまま走った（＝ロードの途中。人物が 0 人か、会話中なのに相手が人物に居ない。`ready`）ら監視を仕掛け、人物が揃い切り（数が2回続けて同じ）、名簿を少し待ち、手が空いていたら1度だけ組み直して描画する。続けて世界が入れ替わったら待ち直す |
| 押した後の保存 | `handler` が True を返したら `ui.saver` でゲーム自身の保存を呼ぶ |
| 右の欄の閉じ直し | 組み直しのたびに、描画が終わって手が空くのを待ち（最長 30 秒。次の組み直しで差し替わる）、選択肢が左の欄に収まるのに右の欄が開いたまま（`ui.right_panel_left_open`）なら、HUD の `in_battle` をその1回だけ下ろしてゲーム自身の `update_button_texts` で閉じ直す（`ui.fold_right_panel`）。MOD もゲームも選択肢の組み直しはここを通るので、戦闘を起こした者を問わない |

| 決まり | 理由 |
|---|---|
| ロードを `load_game_new` のラッパーで見分けない | ラッパーが付く前に始まったロードでは、ラッパーの後ろの処理が走らない（2026-10-06 の実機。起動の再適用とロードが重なる回）。`ui.refresh_choices_after_load` がこの形で、走らない回があった |
| ロードの後の監視は、待っている途中に再適用が来ても終了しない | 終了すると、新しい世代はロードの途中の組み直しを見ていないので、誰も組み直さない（実機）。最長 60 秒の1回きりなので積み上がらない |
| マークを付け直すのは、ロードの後の最初の組み直しだけ。しかも保存したときと同じ画面（ボタンの文言の並びが全部同じ）のときだけ | 後から同じ `(text, spec)` のゲームのボタンが並んだとき（次の衛兵の場面の「大人しく捕まる」など）にマークを付けると、別の場面の押下を横取りする。同じ世界で同じ名前の主人公を作り直すと保存データのキーが同じになり、前の周回のマークが別の画面に付く |
| ロードの後の監視を、世界が入れ替わっただけでは仕掛けない | 人物が揃った状態で世界が替わるなら、組み直しを足す理由が無い。読み込みの途中に監視が割り込むと、世界と保存データのキーが食い違った瞬間に MOD の処理が走る（331 の検査で、前の世界の建物が別の世界の保存データへ漏れた） |
| ボタンの出し分けに効く状態はメモリに持たない | マークは戻っても、メモリの状態はロードで消える。世界×主人公の保存データ（§3.11）に置く |
| ボタンの条件にはなるべく人物を入れない | ロードの途中は人物が 0 人。連携 API が揃った後に組み直すので出るが、それまでの一瞬は出ない |
| 登録は持ち主ごとに1つ。注入し直すと差し替える。登録した ctx が用済みで差し替えられていなければ呼ばない | `wanted`（§3.3.9）と同じ |
| 右の欄は場面を起こした MOD ごとに直さず、連携 API の1か所で閉じる | 戦闘に入ると HUD の `in_battle` が先に立ち、ゲームは前の画面の右の欄を閉じない。誰が起こしても起き（GAME.md §2.2）、`316_` の追手・`336_` の脱獄の決行で別々に起きた。`316_` が持っていた「最初の合図で `display_button_load(0)`」はフラグが立つ前に通ったときだけ効く形で、描画が終わった後では効かない（実機）。版4で外した |
| 閉じ直しは座標も `opacity` も触らず、ゲームの `update_button_texts` に任せる | ゲームが閉じるときの形（欄の `opacity` だけ 0、中のボタンはそのまま）と食い違わない。`in_battle` は監視の付いていない BooleanProperty で、1回の呼び出しの間だけ下ろしてすぐ戻す |
| 右の欄が読めない・待機中は見ない | 待機中の枠は点で描画されている。読めない HUD（ゲーム抜きの検査）では何もしない |

##### 宣言型の API（2026-10-21〜）

上の API（`refresh` / `presses` / `trim`）は、MOD のボタンをゲームの一覧（`app.buttons`）に物として置き、マークをセーブの外で覚える。
保存の直前に記録し、ロードの後に付け直す形だった。
保存の時機や画面のずれで外れ、同じ種類の不具合が出続けた（連携 API を作った後の 35 件の分類は VERIFICATION.md §3.109）。
宣言型の API では、MOD のボタンをセーブに持ち越さない。
組み直しのたびに MOD の状態から作り直し、押下はボタンに持たせた処理を呼ぶ。

```python
key = choices.provide(ctx, screen, offer=fn, claim=fn2, screens={"名前": fn3}, labels=(...), priority=0)
#   offer(app, view)            いまの画面に足す Choice の並び（無ければ None）。組み直しのたびに呼ぶ
#   claim(app, view)            この画面を自分のボタンだけにするなら Choice の並び。ほかの MOD のボタンもゲームのボタンも出さない。
#                               priority の大きい登録が勝つ（同じなら先に登録した MOD）
#   screens[名前](app, view, data)
#                               open_screen で開いた MOD だけの画面の Choice の並び。None を返すと閉じる
#   labels                      前の版がセーブに保存した自前のボタンの文言（無害な spec でマークの無いものを外す。前方一致）。
#                               並びか、いま出しうる文言を返す関数 fn(app)（建物の名前のように動く文言）
choices.Choice(text, on_press=fn, place=choices.before("ConversationEndManager"), base=None, marks=None, replace=False)
#   on_press(app)               押された。True を返すと連携 APIがゲーム自身の保存を呼ぶ。None なら押下を止めるだけ（base があればゲームへ流す）
#   place                       choices.FIRST / LAST（既定）/ before(spec のクラス名) / after(spec のクラス名) /
#                               at(n)（ゲームのボタンの n 番目の手前。宣言型のボタンは数えない）。無ければ末尾
#                               位置も種類も、ほかの MOD が replace で差し替えた所は元のゲームのボタンとして数える
#   base                        ゲームのボタン。その spec のまま文言だけ text にして出す
#   replace                     真なら base のゲームのボタンの場所に出し、元のボタンは出さない（ゲームの一覧からは外さない）
#   marks                       ほかの MOD がマークのキーで見分けるときのマーク（{"mod_…": 値}）
choices.open_screen(app, key, "名前", data)   # MOD だけの画面を開く（data は JSON にできる値）。次のフレームで組み直して描画する。
                                              # 下のゲームの一覧の形（signature）を記録し、ゲームが形を替えたら閉じる
choices.close_screen(app, key)                # 閉じる。下のゲームの一覧に戻る
choices.opened(app)                           # いま開いている画面 {"owner", "name", "data"}
choices.game_buttons(app)                     # いまのゲームの一覧（宣言型のボタンを外し、claim / MOD だけの画面の下の一覧に戻したもの）
choices.repaint(app)                          # 次のフレームで組み直して描画する
#   view.buttons / view.partner / view.end_entry / view.find(spec のクラス名) / view.from_save / view.refreshing
#   view.listing                いまの一覧の種類（下の「いまの一覧の種類」）
```

| 連携 API が引き受けること | 中身 |
|---|---|
| 外してから作る | 組み直しのたびに、前に組んだボタン（マークのキー `mod_choices`）を外してゲームの一覧に戻し、上の API の `refresh` / `trim` を呼んだ後に組む。MOD だけの画面 → `claim` → `offer` の順に見る |
| 保存の間だけ外す | ゲームの `save_game` の間だけ、`buttons` / `buttons_backup` / `buttons_backup_for_shopping` を宣言型のボタンを外した一覧に差し替え、戻す。`claim` と MOD だけの画面では、下のゲームの一覧がセーブに残る |
| 差し替え | `replace` のコピーは元のゲームのボタンの場所に置き、保存の間と組み直しの最初には元のボタンに戻す |
| 押下 | 押されたボタンが持つ `Choice` の `on_press` を呼ぶ。上の API の `intercept` は先に呼ぶ（どのボタンでも） |
| MOD だけの画面 | 「いまどの MOD のどの画面か」と `data`、開いたときの下のゲームの一覧の形（`signature`。ゲーム自身のボタンの spec のクラス名の並び）を世界×主人公の保存データ（`state\choices\`）に持つ。ロードの後も、その画面の関数がボタンを組む。ゲームが一覧の形を替えたら閉じる |
| 人物が揃うまで呼ばない | ロードの途中（`ready` が偽）は MOD の関数を呼ばない。揃った後の組み直しは上の API と同じ監視がする |
| 名簿が戻るのを待つ | ロードの後の最初の組み直しで人物は揃っていても名簿（同行者）がまだ空なら、同じ監視で名簿を少し待って1度組み直す（監視自身の組み直しでは仕掛け直さない） |
| 再適用の終わりに組み直す | ローダが再適用を終えたところで `choices.settle` を呼ぶ。宣言型の登録があり、遊ぶ画面（HUD が付いている）で待機中でなければ、次のフレームで1度組み直して描画する |

| 決まり | 理由 |
|---|---|
| マークでなくボタンに持たせた処理で押下を振り分ける | マークを付け直す形は、保存したときと画面の文言の並びが全部同じときしか戻せない。`302_` の仲間の id のようにボタンに載せていた情報も消えた |
| 保存の間だけ外す | セーブに MOD のボタンが残ると、MOD の無い起動では無害な spec（`JustSetButtonToNormalPhase`）が会話の途中でも元の画面へ戻す（`339_` の刺客の会話で、会話が半端に抜けた。実機）。外し方は `modfacility` / `modnpc` と同じ（GAME.md §2.16） |
| `claim` はゲームのボタンを書き換えず、`base` のコピーを出す | ゲームの「会話を終了する」の文言を書き換える形では、その文言がセーブに残る。コピーなら、MOD の無い起動では元のボタンとして働く |
| MOD だけの画面は下のゲームの一覧を残す | 戻る先をメモリに持つ形では、その画面で保存して読み直すと戻る先が無い（VERIFICATION.md §3.85）。画面の関数が None を返せば閉じる（前提が崩れた画面を出し続けない） |
| 組み直しと保存は同じロックを取る（2 秒で諦めて進む） | 組み直しはワーカーからも来る。外して組む途中の一覧を保存しない。待ち切ったらゲームを止めずに進む |
| 持ち主の居ないボタンは押下を止めて組み直す | OFF にした・注入し直しの途中の MOD のボタンをゲームに流すと、無害な spec で元の画面へ戻る |
| 前の版の残骸は、マークの付け直しより前に外す | 付け直すと前の版のマークのボタンが宣言型のボタンと二重に並ぶ。外した後は画面の文言の並びが変わるので、その画面のマークの付け直しは見送られる（その1回だけ） |
| ゲームが下の一覧の形を替えたら MOD だけの画面を閉じる | 一覧の中の依頼を押してゲームの受注画面へ進むと、MOD だけの画面の前提が無くなる（`336_` の裏の依頼の一覧）。形は spec のクラス名だけで比べ、MOD のマークの付いたボタンと無害な spec のボタンは数えない（マークはロードで消え、MOD のボタンも無害な spec を使う）。年数のような引数が変わっても同じ形（`336_` の脱獄の一覧は年ごとの画面の上に開く） |
| `replace` はゲームの一覧から外さない | 外すと保存に元のボタンが残らず、MOD の無い起動で押せない。`336_` の衛兵の「大人しく捕まる」と事務所の掲示板の枠は、前の版では元のボタンにマークを付けていて、そのマークがロードで消えた |
| `marks` は押下の振り分けにもマークの持ち越しにも使わない | 上の API の MOD が見分けるためだけのマーク（`404_` がパーティー会話の間 `348_` の「ここで別れる」を `mod_party_action` で除く） |
| `offer` / `claim` は `orig` の前に組む | 上の API の `after` が `orig` の後に足すボタン（`402_`）は `claim` でも外れない。移行で解く |
| ゲームの一覧そのものを直す処理は `refresh` に残す | 判決の年数の書き換え（`336_`。直した判決のボタンを保存に入れる）、掲示板の間引き（`301_` / `336_`）、建物で非表示にするゲームの選択肢（`modfacility` の `hide`）は、ゲームのデータを直す処理で、MOD のボタンではない |
| 名簿を見て組むボタンのために、ロードの後は名簿も待つ | 読み込みの直後の組み直しでは人物が揃っていても名簿がまだ空で、`404_` の自前の「会話する」（仲間が2人以上で出す）が組まれず、次の組み直しまで出なかった（実機）。マークを付け直す形では、セーブの残骸にマークが戻って出ていた |
| 再適用の終わりに1度組み直す | 再適用（起動の約6秒後の boot #2）の途中は、まだ登録し直していない MOD の登録が用済みの世代のもので呼ばれない。その間に来た組み直し（ロードの後の監視の組み直しを含む）にはその MOD のボタンが無く、次の組み直しまで出なかった（実機。`404_`）。タイトル画面と待機中は組み直さない。v1.23.0 より後は途中の組み直しも前の世代の登録で組む（§3.6.1）が、新しい世代の登録で組み直すために残している |
| 宣言型の API は本文が流れている間も組む | ゲーム自身の組み直しの中で組むだけで、割り込んで再描画しない（GAME.md §2.6 の「割り込み」に当たらない）。上の API の `330_` / `331_` / `modfacility` は、再描画の手前で本文の流れが終わるのを待ち、待ちが漏れると窓口のボタンが消えたままになった（VERIFICATION.md §3.62） |

移行したのは次のもの（段階1〜3。2026-10-21）。
同梱の MOD で `presses=` / `trim=` を使うもの・選択肢の組み直しと押下を自分でフックするものは、観察だけの計測（2xx）のほかに無い（`check_mods.py` の `check_choice_ways`。§2.3）。

| どれ | 何を |
|---|---|
| `301_` | 会話に足す依頼の2つ（掲示板の絞り込みは `refresh` のまま） |
| `348_`（旧 `302_`） | 「ここで別れる」と確認の画面 |
| `339_` | 刺客の会話の「受けて立つ」（`claim`） |
| `modfacility` | 建物の中の選択肢・出口・建物への道。自前の組み直しと押下のラッパーをやめた（§5.8） |
| `330_` / `331_` | 役場の窓口のボタン（`offer`）と、その先の画面（`screens`。330 の窓口、331 の出資の窓口・等級の画面） |
| `336_` | 7つの機能。衛兵の買収（突き返された後の「大人しく捕まる」は `replace`）・盗品買取商・裏の仕事（掲示板の枠は `replace`、一覧は `screens`）・脱獄（一覧は `screens`）・同房の囚人・処刑場からの脱出・裁判の介入（無罪放免は `claim`） |
| `307_` | 確認画面の「危険な道を行く」（`offer`。確認画面の組み終わりのラッパーをやめた） |
| `309_`（`336_` に取り込んだ） | 役場の「罰金を納めて手配を解く」（`offer`）と確認の画面（`screens`）。取り込んだ後は `336_` の宣言型の口に載る |
| `314_` | 移動の確認画面の徒歩・馬車の文言（ゲームのボタンの `replace` のコピー。セーブには元の文言が残る。運賃が足りないときに断るのは `intercept`） |
| `319_` | 戦闘のスキル一覧の「防御」（`offer`） |
| `320_` | ギルドの冒険者の一覧の「冒険者を募集する」（`offer`） |
| `325_` | 「新たな道を探す」とゲームが並べ損ねた開いた道のコピー（`offer`）、候補と手段の画面（`screens`） |
| `402_` | 会話の「＜アイテムの受け渡し＞」（`offer` + `marks`） |
| `404_` | パーティー会話（`claim`。ゲームのボタンのコピーと「話し合いを終了する」のコピー）、相手一覧と根のメニューのボタン（`offer`）、自前の一覧（`screens`）。元の組み直しを `unwrap` で呼ぶ後処理をやめた |
| `902_`（開発中） | 告発の画面（`claim`）、噂・告発・進み具合のボタン（`offer`） |
| `106_` / `333_` | 組み直しを自分でフックするのをやめ、連携 API の `after` に移した（ボタンは足さない） |
| `326_` / `327_` | ゲームの spec のボタンから、どこからも読まれていないマークを外した（ゲームのボタンとしてセーブに残る） |

移行は 2026-10-06 に済ませた。
選択肢のボタンを扱う MOD（`135_` `301_` `302_` `307_` `309_` `314_` `315_` `316_` `319_` `320_` `323_` `325_` `326_` `327_` `330_` `331_` `332_` `334_` `336_` `402_` `404_`）は、どれも自分で組み直し・押下をフックしない。
自分でフックしたまま残っているのは、観察だけの計測（2xx）、元の場面に戻った合図の1つとして組み直しを使う `106_`、開発中で手元では OFF にしてある MOD だけ。
マークの持ち越しは、移行していない MOD のマークにも効く。
`ui.refresh_choices_after_load`（`load_game_new` のラッパーで名簿の復元を待つ API）は、同梱の MOD では使っていない（ロードの後の組み直しは連携 API が引き受ける）。
公開している I/F なので後方互換のために残してある。
外すのは破壊的な変更なので、するなら v2.0.0（§3.9「次の API（v2.0.0）で外すもの」に載せた）。
新しく書く MOD は連携 API を使う。
古い API と連携 API が同じロードで走っても、組み直しが2回になるだけ。
古い API は呼ばれるたびに `modloader.log` へ WARN を出し、呼んだ MOD の名前と移行先（`choices.provide`）を知らせる。

移行では、ラッパーの中身を前と後ろに分けて関数にしただけで、処理は変えていない。
ゲーム自身のボタンを spec で見て断る押下は `intercept` にした（`314_` の馬車・`315_` の部屋・`332_` の訓練の代金）。
どのボタンでも手前で場面のマークを外す押下は `intercept` と `presses` に分けた（`301_` の掲示板・`319_` のスキル一覧）。

##### いまの一覧の種類（`view.listing` / `choices.listing()`）

「会話する」の相手一覧とギルドの冒険者一覧は同じ形（`ConversationStartManager` × 人数 ＋「やめる」）で、spec だけでは見分けられない。
`320_` / `326_` / `404_` が一覧を出すゲームの関数を各自でフックし、フラグを持っていた。
画面の判断はローダに置くので、一覧の種類は連携 API が持つ。

```python
view.listing          # offer / claim / screens の中で
choices.listing()     # 連携 API の外（refresh の古い口・押下の処理）から
#   "talk"         （choices.LISTING_TALK）       「会話する」の相手一覧
#   "adventurer"   （choices.LISTING_ADVENTURER） ギルドの冒険者一覧
#   None                                         どちらでもない
```

| 決まり | 理由 |
|---|---|
| 印は一覧を出すゲームの関数（`DisplayTalkChoice.execute` / `DisplayAdventurerTalkChoice.execute`。`choices.LISTING_TARGETS`）の `orig` の前に立つ | 一覧の組み直しは `orig` の中で走る |
| 組み直しのゲームの一覧に、どちらの一覧にも出ない spec（`choices.LISTING_OTHER_SPECS`）が1つでも見えたら印を下ろす | 別の画面へ移っている |
| 印は MOD の `refresh` より前に下ろす | `refresh` の中で `listing()` を読む MOD と、`offer` の `view.listing` に同じ答えを見せる |
| ラッパーは全 MOD の適用の後に `boot()` が立てる（`choices.install_listing`）。`view.listing` を読む MOD が `apply()` の中で呼んでもよく、同じ世代では1回だけ | 印を立てるだけで前後の処理が無いので、どの層に立っても答えは同じ |

この2つの関数を自分でフックする MOD は、`tools/check_mods.py` が note に出す（§3.3.21）。
読んでいる MOD は 320 / 326 / 404。

#### 3.3.15 画面左下に MOD の機能の入口を足すのも連携 API で（`hudicons`）

ゲームは能力値の欄の下端に、持ち物・設定・キャラ情報・クラフトの4つのアイコンを並べている（`InstanTaleHUD.icon_button_layout`。GAME.md §2.34）。
MOD の機能の入口は、その右に置く MOD 用のボタン1つにまとめる。
押すとボタンの上に一覧が開き、行（MOD の画像と名前）を押すと、その MOD の処理を呼ぶ。
登録が1つでも一覧を出す。

画面やボタンをどこに置くかは、何を出すかで決まる（2026-11-02 に決めた）。
MOD が新しく持つ情報の画面を開く入口は、この一覧の行だけにする。
ゲームの画面の中に自分の画面を開くボタンを置くと、入口が MOD ごとに散らばる。

| 何を出すか | 置き場所 | 例 |
|---|---|---|
| MOD が新しく持つ情報の画面（いつでも見る状況） | この一覧の行 | `338_` の各地の出来事・`339_` の勢力と情勢・ローダの家と施設・`317_` の評判 |
| ゲームの既存の表示を出し直す・広げるもの | その表示の隣 | `113_` の本文の欄を広げる・`116_` のパーティ欄・`122_` の流れた本文の読み返し |
| いま出している物への操作 | その表示の隣 | `121_` の二つ名の引き直し・`335_` の立ち絵の描き直し |
| 場面に結びつく画面 | その場面の選択肢（`choices`。§3.3.14） | `314_` の移動先・`334_` の闘技場・`336_` の故買屋 |

```python
hudicons.add(ctx, key, on_press, strokes=None, images=None, order=0, write=None, label=None)
#   on_press(app)   一覧の行を押されたとき
#   images          (普段, ホバー時, 押した時) の画像のパス。1枚目を行の頭に小さく出す
#   label           行の名前。無ければ key。引数なしで文字列を返す関数も渡せる（下）
#   order           行の並び（小さいほど上）。同じなら key の順
#   strokes         v1.15.1 の形の名残。行には出さない
hudicons.notify(key, on=True, playthrough=None)   # 「見てほしいことがある」マーク。行を押すと消える。背景のスレッドから呼んでもよい
hudicons.withdraw(key)
hudicons.settle()                # ローダが注入の終わりに呼ぶ（用済みの世代の登録を外す）
hudicons.remove_all()            # ローダを外すときに呼ぶ
hudicons.menu_entries()          # 一覧に並ぶ登録（生きているものだけ、並びの順）
hudicons.positions(left, count, layout_width, icon_width)   # 並べる x の比率（検査用にも出してある）
hudicons.label_text(entry)       # 行の名前（関数の label なら呼んで引き直す）
```

`label` に文字列を渡すと、登録した時点の文字列で固定される（`apply()` の時点の言語の訳）。
訳す名前は関数で渡す（`label=lambda: t(TITLE)`）と、一覧を開くたびに呼んで今の言語で引き直す（§5.17）。
関数が投げた・文字列以外を返したときは、最後に得られた文字列（無ければ空文字列）を出す。

`images` の3枚は、ゲームのアイコンと同じ調子で描く。
ゲームの画像は 32×32 の色つきのドット絵で、くすんだ色・暗い縁・表面のむらがあり、普段・ホバー時（白い縁1ドット）・押した時（白い影絵）の3枚の組になっている（`Assets\images\icons\interface\`）。
白黒の線だけの画像は、色つきの画像の隣で浮く。
描くツールの例は `tools\make_town_incidents_icon.py`。

MOD ごとにアイコンを1つずつ並べると、MOD が増えるほど列が詰まり、1280×720 では 6つ目で 40px の箱が重なる（左端の間隔 36px）。
そのため、MOD の数によらず列が変わらない形にした（2026-10-13）。

| 並べ方 | 中身 |
|---|---|
| 置くもの | 登録が1つでもあれば MOD 用のボタンを1つ。無くなれば外し、ゲームの4つを元の `pos_hint` に戻す。前の世代が MOD ごとに置いたボタンが残っていれば外す |
| 登録した MOD を全部 OFF にしたとき | その世代では誰も `add` を呼ばないので、並べ直すラッパーも立たない。ローダが注入の終わりに `settle()` を呼び、用済みの ctx の登録を外して並べ直す（1つも無ければボタンを外し、4つを戻す）。呼ばないと、押しても何も開かないボタンと、右へずれた4つが残る |
| ローダをアンロードするとき | `unload` が `remove_all()` を呼ぶ。登録とマークを空にし、ボタンを外して4つを戻し、ウィンドウのマウスの位置と列の幅にバインドしたハンドラを外す |
| 余白 | 列の左の余白（ゲームの一番左のアイコンの x の比率）を、右にも同じだけ取る |
| 並び | その間に、ゲームの4つ・MOD 用のボタンの順で、画像の見えている部分どうしの間が等しくなるよう置く。見えている部分は、普段の画像（`normal_image`）のファイルで、暗い背景に溶けない明るさのドットがある列（画像ごとに1回数えて覚える。ホバー時の画像では数えないので、マウスの位置で並びが揺れない）。読めなければボタンの箱どうしの等間隔。大きさはゲームのアイコンに揃える |
| ウィンドウの大きさ | 大きさは px の固定で位置は比率なので、列の幅が変わるたびに比率を出し直す（列の `width` にバインドする）。バインドするのは1本だけで、前の世代のモジュールのハンドラが残っていれば外してバインドし直す（点の描き直しも同じ。残すと、注入し直した後も前の世代の処理で動く） |
| 再描画 | HUD の `update_button_texts` / `update_status_texts` の後に、並べ方の材料（出す行・列の幅・ボタンの顔ぶれと今の `pos_hint`・アイコンの大きさ・通知の点を出すか）が前と変わったときだけ並べ直す（1つの世代につきラッパーは1組）。`update_button_texts` は約0.3秒ごとに来るので、毎回並べ直すと同じ形をなぞるだけになる。`visible(app)` は出し入れを決めるので毎回1度だけ聞く |
| ボタンの型と画像 | ゲームと同じ `HoverableButton(普段, ホバー時, 押した時)`。画像はローダの `assets\hud_mods*.png`（`tools\draw_hud_icons.py` が描き出す） |
| ホバー時 | ゲームの HUD は自分の4つにしかホバーの出入りを通知しない（GAME.md §2.34）。ウィンドウのマウスの位置に1本だけバインドし、MOD 用のボタンの `on_hover` を、変わったときだけ呼ぶ。ゲームと同じく、場面（ウィンドウが開いている・処理の最中）では止めない |

| 一覧 | 中身 |
|---|---|
| 出し方 | ウィンドウ全体に透明な `ModalView` を張り、その上でボタンの真上に枠を出す。ウィンドウからはみ出すなら内側へ寄せる。枠の外を押すか、ボタンをもう一度押すか、ESC で閉じる（下のゲームの画面には押下も ESC も通さない） |
| ESC | `ModalView` は `auto_dismiss=False`（枠の外の押下を自分で受けるため）で、Kivy 2.3.0 の `_handle_keyboard` はそのとき ESC を見ない。一覧を開いた後にウィンドウの `on_keyboard` へバインドし（後からバインドしたハンドラが先に呼ばれる）、ESC で閉じて真を返す。閉じたら外す |
| 行 | 画像（`images` の1枚目）・名前・通知の点。乗せると行が明るくなる。押すと一覧を閉じ、マークを外してから `on_press(app)` |
| 見た目 | `338_` のウィンドウと同じ黒地と白い枠。字はゲームの本文の字（HUD の `status_label` の字体と大きさ） |
| 通知の点 | マークのある登録が1つでもあれば、MOD 用のボタンの右上に赤い四角の点。行にも同じ点。点はメインスレッドで描く（`Clock.schedule_once`）。ボタンが動いたら描き直す（`pos` / `size` にバインドする）。位置は `x + width` / `y + height` から出す（`pos` の通知の中では `right` / `top` がまだ動く前の値を返し、読み込みの後に点が枠の外へ残った。VERIFICATION.md §3.99） |
| マークの周回 | `playthrough`（`state.playthrough_key`）を渡したマークは、その周回を遊んでいる間だけ点を出す。渡さないマークはどの周回でも出す。行を押すと、いまの周回のマークと周回を問わないマークを外す。背景の処理が LLM を待つ間に別のセーブを読んでも、通知は積んだ周回に付く（周回を渡さないと、世界 A の通知が世界 B で出る） |
| 音 | 一覧を開くときに、ゲームのアイコンでウィンドウを開くときと同じ音。行を押した後の音は MOD が決める |

置き場は `sys` の属性（`_instantale_hud_icons`）で、注入し直しをまたいで残る。
同じ `key` は差し替える（差し替えてもマークは残る）。
マークは `{key: {周回の鍵 か "*"}}`。
前の版の形（マークの付いた key の集合）は、読んだときに周回を問わないマークへ移す。
検査は `tools\tests\test_hudicons.py`（一覧・通知・周回ごとのマーク・置き方・片付け・枠）と `test_town_incidents.py`（並べる比率）。

#### 3.3.16 会話の要約に判定を一緒に載せるのも連携 API で（`talk_summary`）

ゲームは会話を閉じるとき、会話の全文を要約させる（`llm_manager:conversation_resolver` → 同じスレッドで `send_request("conversation_resolver", message, Result{summary})`。GAME.md §2.25）。
そのリクエストには、相手の人物像・プレイヤーへの今の感情・会話の全文がもう載っている。
会話の中身から何かを判定したい MOD は、LLM を別に呼ばずに項目を足せる。
ゲームは要約が終わるまで会話を閉じきらないので（GAME.md §2.5）、別に呼ぶとその待ちがそのぶん延びる（`337_` の版1で測った）。
載せる MOD が2本になると、各々が `send_request` をフックし、リクエストの型と本文を重ねて書き換える。
足した形が失敗したときの送り直しも、MOD の数だけ走る。
ラッパーは `instantale_modloader/talk_summary.py` の1組にまとめる。

```python
talk_summary.install(ctx, write)                          # ラッパー。何本の MOD が呼んでも1つの世代につき1組
talk_summary.ride(owner, ctx, begin, settle, fields)      # apply() の中
#   begin(talk) -> 書き足す決まりの文 / None（この会話には乗らない）
#   settle(talk, answer)   要約が返った後。answer はその MOD の項目だけの辞書 / None（答えが無い）
#   fields      {"項目名": 型}（int / str）
```

`talk` は1回の要約につき1つの辞書で、載せた MOD の全部に同じものが渡る。
キーは `app` / `character` / `messages`（要約の関数の引数）・`npc_id` / `name` / `player`・`status`・`detail`・`lang`。
`lang` は包んだ要約の関数のモジュールの言語（`llm.Request.lang` と同じ決め方。日本語用は `ja`、英語表示の `scripts.llm.english` は `en`）で、乗る MOD は決まりの文の言語をこれで選ぶ。
`status` は `"answered"` のほか、答えが無かった理由（`"not_sent"` / `"no_structure"` / `"no_system"` / `"cannot_extend"` / `"retried"` / `"unreadable"`）。
会話の見分けに使う部品（`player_engaged`：プレイヤーが何か言ったか、開け閉め以外の行動をしたか）も連携 API に置いてある。

`player_engaged` は開け閉めの行を2通りで見分ける。
1つは日本語の記法（`action_of` が `TRIVIAL_ACTIONS` のどれかを返す行。全角の印も受ける）。
もう1つは `TRIVIAL_LINES`（`<行動: 話しかける>` / `<行動: 会話を終了する>` / `<行動: 取引を終了する>`）のゲームの訳（`i18n.game_forms`。§5.17）で、空白を落として比べる。
ゲームは記法を訳の表に通してから会話ログに書くので、英語の世界では `<Action: Talk>` / `<Action: End Conversation>` / `<Action: End Trade>` になる。
ボタンの字の訳（`Finish Conversation`）と記法の中の訳（`End Conversation`）は別なので、記法は記法の原文で引く。
`action_of` と `TRIVIAL_ACTIONS` の値は前のまま（`action_of("<Action: Talk>")` は None）。

| 決まり | 理由 |
|---|---|
| 決まりの文は先頭の system に、載せた順に書き足す | system を先頭にしか置けないチャットテンプレートがある |
| リクエストの型は「元の型＋載せた MOD の項目全部」の子の型1つ。同じ顔ぶれなら使い回す | 足した項目はスキーマ文と grammar の両方に出る（`send_request` の中で型から作られる） |
| 足した形が失敗したら、元のリクエストで1回だけ送り直す | 要約を失わないのが先。送り直しは載せた MOD の数によらず1回 |
| ゲームへは元の型の形で返す（足した項目を抜く） | 判定を要約の記録・会話の記憶・セーブに混ぜない |
| 項目名が先に載せた MOD と重なった MOD は、その回は載せない（`errors` に残す） | 答えの持ち主が決まらない |
| `settle` は `conversation_resolver` の `orig` の後に呼ぶ | ゲームは同じ `resolve_conversation` の中で、その後に感情の文を作り直す。好感度のように感情の文に効く値は、ここで書けばその会話の終わりに反映される（`337_`） |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`begin` / `settle` が例外を送出したら、その MOD だけ外す | `talk_affinity`（§3.3.8）と同じ |

置き場は `sys` の属性（`_instantale_talk_summary`）で、注入し直しをまたいで残る。
検査は `tools\tests\test_talk_summary.py`（英語の記法は `tools\tests\test_i18n_game_match.py`）。

#### 3.3.17 MOD のウィンドウはゲームの画面と同じ作りの部品で（`panels`）

画面左下の一覧（§3.3.15）から開く状況のウィンドウなどを、ゲームの画面と同じ作りで描く部品。
`338_` の各地の出来事・`339_` の勢力と情勢・ローダの家と施設（§3.3.19）が同じ部品を使うので、1つを直せばほかも揃う。

```python
view = panels.open_window(app, "勢力と情勢", build, subtitle="現在地　…", on_dismiss=…, log_exc=…)
#   build(kit) が本文のウィジェットを返す。見出し・閉じるボタン・背景と枠・開く音は連携 APIが持つ
kit.label(文, 大きさ, 色, wrap=True, use_markup=False)   # 大きさは TITLE / NAME / BODY / META / TICK
kit.card()                                   # 枠で囲んだカード（縦に積む）
kit.head(名前, sub=添え, badge=(文字, 色), caption="主人公への態度")   # カードの上段
                                             # wrap_sub=True なら長い添えを右の札の手前で折り返し、上段が伸びる（v1.24.0）
kit.gauge(段階の名前の並び, 今の位置, 色, lit=薄く描く段階か)          # 目盛り
kit.barred(字, 色)                           # 左に縦の帯（噂の引用・注意の行）
kit.dated(日付, 中身)                         # 左に一定の幅の日付
kit.section(見出し, 行の並び, 空のとき)        # 見出しつきの枠。中身はスクロール
kit.labeled(見出し, 中身, 色)                  # 薄い見出しと中身の1行
kit.meter(割合, 色, left=左の添え, right=右の添え)   # 段階の無い量の棒（期限・溜まり）
kit.flowing(カードの並び)                         # 左の列を上から埋め、入らないカードから右の列へ。右に入らなければ右だけスクロール
kit.column() / kit.stack() / kit.scroller(中身) / kit.framed(ウィジェット)
panels.border(ウィジェット)                # 2px の枠だけ（左下の一覧の枠もこれ）
panels.markup([(文, 色 or キー)], キー→色)         # 語ごとに色を付けた markup
panels.hover_tip(kit, ウィジェット, 文を返す関数)   # マウスを乗せている間、markup の文を説明の窓に出す
panels.hide_tip()                                # 説明の窓を消す（窓を閉じるとき・描き直すとき）
panels.kinsoku(折り返す Label)                   # 句読点・閉じ括弧を行の頭に置かずに折り返す（Kivy は字の単位で折り返す。markup の部品には使わない）
panels.settle(画面 or 組み直した入れ物)          # 配置を次のフレームを待たずに外側から順に決める。字を仮の幅（既定の 100px）で描かせない。kit で部品を作る画面は呼ばなくてよい（kit が描画の前に1回予約する）。kit を使わずに字を作る画面が、view.open() の後と、開いたまま中身を組み直した後に呼ぶ
panels.settle_soon(部品)                         # 上の予約。kit の label / framed / column / stack / scroller が呼ぶ。作った部品の親たちに共通する入れ物から下だけを並べる。MOD の画面（ModalView）の中だけが対象で、HUD に足した部品には何もしない
mover = panels.DragDrop(kit, ghost=絵を返す関数, on_press=fn, on_drop=fn, home=("grid",), lit=色)
                                                 # 離したマスも要るなら on_drop の代わりに on_drop_at=fn
mover.item(品の辞書, 元の場所, size=…, pos=…)    # 押せて運べる品の入れ物（FloatLayout。絵は呼び側が載せる）
mover.zone(名前, ウィジェット, color=枠の Color, lit=色, cells=(列の数, 段の数, 1マスの px))
                                                 # 置き場。描き直すたびに登録し直す。cells はマス目の置き場だけ
mover.clear() / mover.close() / mover.moving         # 描き直す前・閉じるとき・運んでいる最中か
```

| 決まり | 中身 |
|---|---|
| 背景と枠 | 黒地を 2px の灰白（199,199,199）の枠で区切る（ゲームの画面の枠を測った値）。枠は4辺を塗りの四角で引く（`panels.border`。Kivy の `Line` は太さの指定と画面の px がずれ、1.2 で 1px・1.5 で 3px になった）。背景は不透明（0.96 では下の白い字が 4% 透けて読めた）。左下の一覧の枠も同じ部品で引く |
| 字 | ゲームの本文の字（HUD の `status_label` の字体と大きさ）。大きさは4段階（見出し 1.5・名前 1.25・本文 1.0・添え書き 0.85）と目盛りの字 0.75 |
| 色 | 本文は白、添え書きは灰。段階の色は MOD が決めて渡す（連携 API は持たない） |
| アイコン | 足さない。字の大きさ・色・目盛り・枠で分ける（2026-10-13 に決めた） |
| Kivy | 関数の中でだけ読む。中身を組む部分（MOD の `view` など）は Kivy に触らず、検査で通す |
| 説明の窓 | `hover_tip` の窓は黒地と枠で、マウスの右下に出す（はみ出すなら左・上へ回す。`tip_pos`）。幅は画面の 32% までで、短い文は詰める。開いている窓（ModalView）より上に描く。文はマウスが乗ったときに1度だけ作る。登録はウィジェットが無くなれば消え、画面に付いていない間は出さない。見張りは `Window` に1つだけで、注入し直すと前の世代の見張りを外して結び直す |
| 見出しの部分 | `open_window` の `subtitle` は文字列か `[(文, 色 or None)]` の並び。色の無い部分は薄い字（家と施設のウィンドウで、街の名前と売上の合計だけを濃くする）。`subtitle_inline=True` を渡すと、`subtitle` を見出しの下の行ではなく、見出しの右に続けて同じ行に出す（下の行が無くなる分、本文が縦に広がる。既定は下の行） |
| 運んで置く | `DragDrop` は品を掴んで置き場へ運ぶ部品（`352_` の作業台と `351_` の鍛冶場が使う）。品の辞書で読むのは `accepts`（置ける置き場の名前）だけで、空なら押せるが運べない。押した瞬間に `on_press(品, 元の場所)`、動かさずに離したら何もしない。縦横の動きの和が 6upx を超えたら運びはじめ、`ghost(品)` の絵を不透明度 0.8 で指の下に出し、置ける置き場の枠を `lit`（既定は金）で光らせる。離したら置き方を `drop_choice` で決めて `on_drop(品, 元の場所, 置き場 or None)` を呼ぶ: 置ける置き場の上なら その名前、置き場から運んで置き場の外なら None（外す）、置けない置き場の上と、`home`（所持品のグリッドなど元の場所）から運んで外で離したときは呼ばない。押した瞬間に画面を描き直してよい（Kivy は掴んだタッチの宛先を弱い参照で持つので、離すまで押した品を部品が持つ）。位置は `touch_pos`（掴んだタッチは親の座標に直っているので、ウィンドウの割合から出す）、当たりは `hit`（親の座標で見る）。マス目で登録した置き場（`zone(..., cells=…)`）は、離した位置のマスも出す: `on_drop_at(品, 元の場所, 置き場 or None, マス or None)` を渡すと `on_drop` の代わりに呼ぶ。マスは (列, 上からの段) で、品の真ん中が離した位置に来る置き方でいちばん近いマスに合わせ、置き場からはみ出さないように寄せる（`drop_cell`。品の大きさは品の辞書の `w`・`h`、無ければ 1）。マス目で登録していない置き場と、外したときはマスも None（`352_` の作業台が置き場の中の位置に使う） |
| 流し込み | `kit.flowing` の分け目はカードの高さが出そろってから決め、ウィンドウの大きさが変わるたびに決め直す。2つの列は同じ幅なので、カードをどちらに置いても高さは変わらず、分け目が行き来しない。分け目の計算は `panels.flow_split`（Kivy 抜きで検査する） |

##### 押すたびに開け閉めする画面（`panels.Toggle`）

左下の一覧の行（§3.3.15）から開く画面を1枚だけ持ち、もう一度押したら閉じる持ち手。
MOD が `close_view` / `toggle_view` を各自で書いていた形の代わりに使う。

```python
view = panels.Toggle(store, log_exc=lambda text: ctx.log_exc("town factions: " + text))

def opener(app, on_dismiss):
    return panels.open_window(app, "勢力と情勢", build, on_dismiss=on_dismiss)

hudicons.add(ctx, ICON_KEY, view.on_press(opener), ...)   # on_press(opener) は fn(app) を返す
view.close()                                             # ロードのときなど、開いていれば閉じる
```

| 引数・メソッド | |
|---|---|
| `Toggle(store, key="view", log_exc=None)` | `store[key]` に開いている画面（無ければ None）を持つ。当て直しをまたいで同じ画面を指すように、`store` は `sys` に置いた入れ物（`state.process_store`。§5.4）を渡す |
| `opener(app, on_dismiss)` | MOD が書く。画面を開いて返す。`on_dismiss` を画面が閉じたときに呼ばせる（`open_window(on_dismiss=)` へそのまま渡す）と `store[key]` が空になる |
| `toggle(app, opener)` | 開いていれば閉じて None。開いていなければ開いて、開いた画面を返す。`app` が None なら開かない |
| `open(app, opener)` | 残っている画面を閉じてから開き、開いた画面を返す（開き直し）。開けなければ None |
| `close()` | 開いている画面を閉じる。閉じる画面があったら True |
| `current()` | 開いている画面。無ければ None |
| `on_press(opener)` | `hudicons.add` の `on_press` に渡す `fn(app)`。押すたびに `toggle(app, opener)` を呼ぶ |

`on_dismiss` は、閉じた画面が今持っている画面のときだけ `store[key]` を空にする（開き直しの後で前の画面の知らせが遅れて来ても、新しい画面を手放さない）。
開くのに失敗したら `store[key]` を None に戻し、閉じるのに失敗しても None にして、どちらも例外にせず `log_exc` に1行渡す。
渡す文は `"could not open the window"` / `"could not close the window"` で MOD の名前を付けないので、呼ぶ側が頭に付ける。
`log_exc` が None ならローダの `log_exc` へ `"panels: "` を付けて渡す。
画面の開け閉めなのでメインスレッドから呼ぶ。

#### 3.3.18 主人公以外が依頼を狙う・片付けるのも連携 API で（`quest_claims`）

掲示板の依頼を片付ける人物を持つ MOD（ライバルの冒険者など）と、依頼の行方を見て世界を動かす MOD（街の出来事など）がある。
後者が前者の保存データのファイルを直に読むと、保存データの形を変えたときや片付ける人物が増えたときに、エラーも出ずに読めなくなる。
`instantale_modloader/quest_claims.py` で、どちらの向きの話もここを通す。

```python
quest_claims.declare(owner, ctx, fn)          # 片付ける側。fn(app) -> [{"quest", "area", "title", "by", "state", "day"}]
quest_claims.declare_urgent(owner, ctx, fn)   # 急ぎを置く側。fn(app) -> [{"quest", "area", "why", "kind", "note"}]。後ろの2つは省ける
rows = quest_claims.claims(app, state=None)   # 読む側。state は AIMING（狙っている）/ DONE（片付けた）
row = quest_claims.claim_of(app, quest_id)    # その依頼の行（片付けた行を先に）
rows = quest_claims.urgent(app)               # 急ぎの行
```

| 決まり | 理由 |
|---|---|
| 行には持ち主（`owner`）を足して返し、依頼の id と土地は文字列にそろえる | 読む側が「誰の MOD が置いたか」でログを書け、id の型の違いで取りこぼさない |
| 1つの依頼に狙っている行と片付けた行が重なったら、`claim_of` は片付けた行を先に返す | 片付けた事実のほうが強い。狙っている行は古いことがある |
| 画面に見せる文は `kind`（何の急ぎか）と `note`（放っておくとどうなるか）に、置く側が画面の言語に訳して入れる | `why` は出来事の名前と段階だけで、それだけを見せても急ぎの理由が伝わらない。`931_quest_board` は `kind` の無い行に札を付けない |
| 置く関数は保存データのロックを待たない。待たずに取れたとき（`lock.acquire(blocking=False)`。同じスレッドが持っていれば取れる）だけ保存データを読み、コピーを残す。取れなければ前のコピーで答える | 読む側は自分の保存データのロックを持ったまま聞きに来る（ライバルが狙いを決める最中など）。置く側がロックを待つと、別々のスレッドで2つの MOD が互いのロックを逆の順に取り合って固まる。ロックを取らずに保存データを読むと、書いている最中の辞書を回して落ちることがある |
| 片付けた人の名前は、読む側が自分の保存データにコピーして持つ | 片付ける人物が後で入れ替わっても（ライバルの選び直し）、終わった出来事の言い方が変わらない |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら何も置かなかったものとみなす（`errors` に残す） | `talk_affinity`（§3.3.8）・`board`（§3.3.12）と同じ |

#### 3.3.19 家と施設を1つのウィンドウに並べるのも連携 API で（`holdings`）

`330_real_estate` の家と `331_facility_investment` の出資した施設は、どちらも街ごとに散らばり、期限や保管している売上が日数で動く。
2本を1つのウィンドウに並べたいが、どちらかの MOD がウィンドウを持つと、その MOD を OFF にしたときにもう片方のカードが出せなくなる。
ウィンドウはローダが持ち（`instantale_modloader/holdings.py`）、2本はカードの中身を渡すだけにする（2026-10-14 に決めた）。

```python
holdings.provide(ctx, holdings.HOUSES, build, write=write)       # 330。build(app) -> 側の形 or None
holdings.provide(ctx, holdings.FACILITIES, build, write=write)   # 331
holdings.notify(playthrough=key)     # 「家と施設」の行に赤い点（家の期限の通知・施設の売上が保管上限に届いた）
holdings.collect(app)                # {側: 側の形 or None}（ウィンドウを開くときと検査で使う）
holdings.subtitle(model, 街の名前)    # 上の欄の片の並び
holdings.remove_all()                # ローダを外すときに呼ぶ
```

側の形は `{"cards": [札], "count": 軒数, "income": 受け取れる売上 or None, "here": [いまいる街の自分の建物]}`。
カードは `{"name", "where", "badge": (文, 色の段), "caption", "meter": {"ratio", "tone", "left", "right"}, "meter_after": 目盛りの前に置く行の数, "rows": [(見出し, 中身)], "notes", "cautions": [(文, 色の段)], "frame", "title_tone"}`。
色の段階は `good`・`fair`・`warn`・`bad`・`plain`。
カードの並び（家は期限の近い順、施設は売上の保管上限に近い順）は MOD が決める。

| 決まり | 中身 |
|---|---|
| 入口 | 画面左下の一覧（§3.3.15）に「家と施設」の行を1つ（並びは 338・339 の後）。どちらかの側が置かれていて、世界を遊んでいる最中だけ出す。行の画像（家）は `tools\draw_hud_icons.py` が描く |
| 並べ方 | 両方あるときは左に家、右に施設で、どちらの列もスクロールする。片方だけのときはウィンドウの幅を2列に使い、左の列を上から埋め、入らないカードから右の列へ、右の列にも入らなければ右の列だけスクロールする（`panels.Kit.flowing`）。ウィンドウの名前は片方だけでも「家と施設」 |
| 上の欄 | 現在地と、その街にある自分の建物の名前、軒数（「家 3軒・施設 3軒」）、受け取れる売上の合計 |
| 通貨 | カードの文は元のゲームの言い方（`G`）で書いてよい。描く前に `ui.rewrite_coins` を通す |
| 用済みの側 | その世代で適用されなかった MOD の側は `ctx.superseded()` で見分けて出さない。行は最後に置いた MOD の ctx で登録するので、2本とも OFF にすれば `hudicons.settle()` が行を外す |
| 失敗した側 | `build` が例外を送出したら、その側は「記録を読めなかった。」の1行にして、もう片方は出す。その MOD のログに `WARN holdings:` を書く |
| 見るだけ | ウィンドウからは売上の受け取りも家賃の支払いもしない。保存データは読むだけで書かない |

検査は `tools\tests\test_holdings.py`（側・一覧・中身・上の欄・並べ方・通知）と、`test_real_estate.py`・`test_facility_investment.py` の「家と施設の窓」の項。

#### 3.3.20 世界の骨格に無い対象を、その間だけセーブ側から引かせるのも連携 API で（`save_lookup`）

ゲームは遊んでいる最中のいくつかの処理で、いま遊んでいる施設や人物を世界の骨格（`app.world_dict`）から引く（売買・人物の詳細の生成・闘技場の試合。VERIFICATION.md §3.106）。
セーブエディタで足した施設や人物は `app.save_data_dict` にしか無く、そこで `KeyError` になる。
直すのは `146_fix_save_only_entities`（設定 `ENABLED`、既定は OFF。OFF のときはフックせず宣言もしない）で、引き先の差し替えと保存の保護はこの連携 API が持つ。
`340_shop_lineup` のように「その場面が直っているか」で振る舞いを変える MOD は、連携 API に問い合わせる。

```python
save_lookup.install(ctx, write)               # 保存の書き手の守り（1つの世代につき1組）
save_lookup.cover(owner, ctx, site, targets)  # 場面 site（"shopping" / "npc_detail" / "colosseum"）を直していると登録する。targets はその場面のフックの対象
with save_lookup.redirected(app, why, write): # その間だけ app.world_dict をセーブ側の辞書にする
    orig(...)
save_lookup.covered(site)                     # 直している持ち主 / None（用済みの ctx と、フックが適用されていない場面は数えない）
save_lookup.in_world(app, *keys)              # 本来の世界の辞書をキーの並びでたどれるか。True / False / None（読めない）
```

| 決まり | 理由 |
|---|---|
| 差し替えるのは、対象が世界側に無いときだけ | 世界側にある施設や人物は、ゲームのまま品揃えのテンプレート・人物の詳細・闘技場の相手を世界側にも書く（2026-10-20） |
| 保存の書き手をフックし、差し替えの間に `world_data*` へセーブ側の辞書が渡されたら本来の世界の辞書に取り替える | 差し替えはどのスレッドからも見える。保存がその間に走ると、主人公の進みが骨格に書き込まれる |
| フックする名前は `save_world_json:write_obfuscated_json_file` | `scripts.save_codec` の名前は起動直後の再適用で `save_world_json` の別名に上書きされ、ラッパーが外れた（`242_` の実測） |
| 差し替えは数えて入れ子にし、最後の1つが抜けたときに戻す。戻すときに辞書が入れ替わっていたら戻さない | 2つの処理が重なっても早く抜けた側が戻さない。間に読み込みが入ったとき、新しい世界を古い辞書で上書きしない |
| `in_world` は差し替えの間も本来の世界の辞書を見る | 入れ子の判断がセーブ側を見て「ある」と答えないため |
| `covered` は問われるたびにレジストリ（`ctx.patches()`）を見て、`targets` と保存の保護が全部その MOD のラッパーとして適用されているときだけ持ち主を返す。直す側も差し替える前に同じ `covered` を見る | `required=False` のラッパーは適用されなくてもエラーなしで抜ける。宣言だけ残ると、`340_` が直っていない場面に入口を出し、MOD なしのゲームと同じ `KeyError` になる。保護が無いまま差し替えると骨格に進みが書き込まれる |

置き場は `sys` の属性（`_instantale_save_lookup`）。
検査は `tools\tests\test_save_only_entities.py`。

#### 3.3.21 何本もの MOD が前後に処理を挟む関数は、ローダが1つだけフックする（`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving`）

ロードの後・日数が進んだ後・施設や街に着いた後に処理を挟む MOD は十数本ある（2026-10-22 のレジストリで `elapse_days` 13本・`load_game_new` 12本・`move_phase` 10本・`World.__init__` 9本。VERIFICATION.md §3.113）。
各 MOD が同じ関数をフックすると、ゲームの更新で名前や引数が変わったときに、直す所が MOD の数だけある。
フックするのはローダの1つにし、MOD は前後の処理だけを渡す。
仕組みの共通部品は `instantale_modloader/gates.py`。

同じ仕組みの連携 API は、この節のほかに §3.3.33 〜 §3.3.40 にもある（戦闘・店・宿泊・会話・HUD・能力値の欄・2列の画面・品）。
前後の処理の呼ぶ順・`call.memo`・`always`・例外の扱いはこの節の決まりの表のとおりで、各節には窓口ごとの違いだけを書いた。
`status_text`（§3.3.38）だけは文字列を書き換える関数を `order` の順に通す形で、呼ぶ順はその節に書いた。

```python
loads.on(owner, ctx, (loads.LOAD, loads.NEW_GAME), after=fn)        # ロードと新規開始の後
loads.on(owner, ctx, (loads.WORLD,), before=fn, after=fn)           # 世界を組み立てる前後（call.save_data）
loads.on(owner, ctx, (loads.TITLE,), after=fn)                      # タイトルへ戻った後
loads.on(owner, ctx, (loads.LOAD,), after=fn, catch_up=True)        # ラッパーが立つ前に済んだ読み込みも1回拾い直す（下）
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,))               # ロードの後、人物が揃った最初の組み直しで1回（下）
durations.on_days(owner, ctx, before=fn, after=fn)                  # 日数が進む前後（call.granted / call.moved）
arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)             # 施設に着いた後
arrivals.on(owner, ctx, (arrivals.AREA,), before=fn, after=fn, always=True)   # 街を移る前後
arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), before=fn)          # 街の移動を組み立てる前後（call.target_area_id / call.mode）
arrivals.on(owner, ctx, (arrivals.FACILITY,), enter=fn, leave=fn) # 移動の処理の間だけ（ほかの前後の処理の内側）
quest_ends.on(owner, ctx, before=fn, after=fn)                      # 依頼が終わる前後（call.quest_id / call.quest は orig の前に読んである）
quest_ends.on_retire(owner, ctx, before=fn, after=fn)               # 依頼を放棄する前後（同じく orig の前に読んである）
saving.on(owner, ctx, before=fn, after=fn, always=True)             # ゲームの保存の前後
fn(call)    # gates.Call: call.app / call.obj（フックした関数の self）/ call.args / call.result / call.error / call.memo
```

| 種類 | フックする関数 | 載る所 |
|---|---|---|
| `loads.LOAD` / `NEW_GAME` / `WORLD` | `InstantaleApp.load_game_new` / `start_game` / `World.__init__` | 新しい連携 API `loads` |
| `loads.TITLE` | `InstantaleApp.return_to_title` | 連携 API `loads`。周回の境目のもう一方で、周回をまたぐ控えを捨てる・隠したボタンを戻す MOD（333 / 401 / 402 / 404 / 910）が載る。`loads.KINDS` は前からの3つのままで、`TITLE` を含む全部は `loads.ALL_KINDS`。`loads.off(owner)` の既定は `ALL_KINDS` |
| 日数 | `InstantaleApp.elapse_days` | 日数送りの共通フック（§3.3.3）。前の処理は日数を決める前、後の処理は `orig` の後 |
| `arrivals.FACILITY` | `MovePhaseManager.move_phase` | 到着の番号を数えるラッパー（§3.3.7）。前後の処理の時点で番号は進んでいる |
| `arrivals.AREA` | `AreaMoveManager.execute` | 連携 API `arrivals`。`call.target_area_id` / `call.mode` も載る（`AREA_SETUP` の行）。`AREA` を登録すると組み立てのラッパーも立つ |
| `arrivals.AREA_SETUP` | `AreaMoveManager.__init__` | 連携 API `arrivals`。`execute` には引数が来ないので、行き先と手段は組み立ての引数でしか読めない。行き先の土地の id（`call.target_area_id`）と手段（`call.mode`。`walk` など）を `orig` の前に読み、どちらも文字列か None にしてマネージャに控える。前後の処理の外（`execute` の側）で読むときは `arrivals.move_of(manager)`（控えが無ければ None）。`307_` / `314_` / `325_` が組み立てを各自でフックして読んでいた。`arrivals.KINDS` は前からの2つのままで、`AREA_SETUP` を含む全部は `arrivals.ALL_KINDS`。`arrivals.off(owner)` の既定は `ALL_KINDS` |
| 依頼の終わり | `QuestEndManager.execute` | 連携 API `quest_ends`。依頼のデータは `orig` の中で片付くので、終わる依頼（`call.quest_id` / `call.quest`）を `orig` の前に読んで渡す |
| 依頼の放棄 | `QuestRetireManager.execute` | 連携 API `quest_ends` の `on_retire`（`off_retire` / `retire_owners`）。終わりと同じく、放棄する依頼を `orig` の前に読んで渡す（`call.kind` は `"quest_retire"`）。終わりとは別の登録なので、両方を見る MOD は `on` と `on_retire` の両方に登録する。放棄の後に道の取り消し・帰りの日数・救出の決着を進める MOD（307 / 325 / 336 / 344 / 350）が載る |
| 保存 | `InstantaleApp.save_game` | 連携 API `saving`。保存の間だけ素の値へ戻す形（前で戻して後で掛け直す）と、保存が通ったら控えを書く形（前で錠を取り、後で `call.error` を見て書いて放す）。ローダ自身の保存の関所（`choices` / `modfacility` / `modnpc`）は別 |

| 決まり | 理由 |
|---|---|
| ラッパーは1つの世代につき1つ。登録は持ち主ごとに1つ（同じ持ち主は差し替える） | 注入し直すたびに `apply()` が走る |
| `quest_ends`（終わりと放棄）/ `saving` と、§3.3.30 の `quest_generation`・§3.3.31 の `text_filters`・§3.3.34 の `shopping`・§3.3.40 の `items`・§3.3.41 の `arrivals.opening`・§3.3.42 の `llm.on_request`・§3.3.14 の一覧の種類のラッパーは、全 MOD の適用の後にローダが一番外側に立てる（`gates.defer_outermost`・`_install_outer_windows`）。MOD の適用の間に `on` / `install` を呼んでも包まない | 最初に登録した MOD の位置に立てると、その後に適用した MOD の直のラッパー（`125_` / `306_` / probe）と、MOD が立てるローダの関所（最初の注入の `modnpc` の保存の関所は `336_` の適用の時）より内側になる。保存の間だけ素の値へ戻す処理が `modnpc` の写しの後に走り、写しに伏せた値が残る。外側に立てれば、注入の何回目でも並びが同じになる |
| `loads` / `arrivals`（前後の処理）/ `durations.on_days` と、§3.3.33 の `battles`・§3.3.35 の `stays`・§3.3.36 の `talks`・§3.3.37 の `hud`・§3.3.38 の `status_text`・§3.3.39 の `twin_windows` のラッパーは、最初に登録した MOD の適用の位置に立てる（一番外側には立てない） | 窓口に載らない形の MOD が同じ関数を自分でフックしたまま残っていて、その MOD との重なりを前と同じにする（`battles` は外側の `342_`、`hud` は外側の `118_`、`twin_windows` は内側の `405_`、`stays` は外側の `330_` / `331_`、`talks` は内側の `125_`）。理由は各節 |
| `before` は登録の新しい順、`after` は古い順（登録は `apply()` の順） | MOD が自分でフックしたときの重なりと同じ。後から適用した MOD ほど外側に載る |
| `before` の戻り値は同じ持ち主の `after` に `call.memo` で渡る | 前の暦・前の土地・開いたウィンドウのように、前後で値を受け渡す形が多い |
| `after` は `orig` が返ったときだけ。`always=True` なら例外のときも来る（`call.error`） | `try/finally` で囲む形（ロード中のフラグ・移動中のウィンドウ・関係の一時値）のため |
| `enter` / `leave` は `orig` のすぐ前と後。`enter` は全部の `before` の後に登録の古い順、`leave` は `orig` が返っても例外でも、どの `after` より先に新しい順。`call.memo` は同じ持ち主の `enter` の戻り値。受けるのは `arrivals.on`・`battles.on`・`stays.on`・`talks.on`・`items.on`（ほかの窓口の `on` は受けない） | `orig` の間だけゲームの値を変え、ほかの MOD の前後の処理には元の値を見せる形のため。`after` は登録の古い順なので、後から適用した MOD が `after` で戻すと、先に適用した MOD の `after` が変えた値を読む（`336_` の裏の事務所に入る移動の間だけ手配度を平常に見せる処理と、到着の後に手配度を読む `317_`） |
| 前後の処理の例外は捕捉して記録し、残りの MOD と `orig` を止めない | 各 MOD がフックすると、`safe=True` を付ける MOD と付けない MOD が混ざる |
| 前後の処理は引数も戻り値も変えない | 変えるものは用途ごとの連携 API で決める（日数は `claim_days`、値段は `prices`、依頼の生成は `quest_generation`（§3.3.30）、本文の1行は `text_filters`（§3.3.31）） |
| 登録した ctx が用済み（`ctx.superseded()`）なら呼ばない | OFF にした MOD・前の世代の登録が `sys` に残っても効かない |

##### ロードの後に1回だけ突き合わせる（`loads.on_settled`）

ロードの直後には人物（`world.characters`）がまだ揃っていないことがある。
そのため、ロードの後に印を立て、選択肢の組み直しで人物が揃っていたら1回だけ突き合わせる形を、326 / 338 / 911 が各自で持っていた。
印と見張りはローダが持つ。

```python
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,), write=write, catch_up=False)   # apply() の中で
fn(call)    # call.app / call.kind（印を立てた種類）/ call.label == "settled"
loads.off_settled(owner)
```

| 決まり | 理由 |
|---|---|
| `kinds`（`LOAD` / `NEW_GAME` の中から）の `orig` が返ったら印を立て、次の選択肢の組み直しで人物が揃っていたら（`choices.ready` かつ人物が2人以上）印を下ろして `fn` を1回呼ぶ | 326 / 338 / 911 の判断に、会話中のセーブで相手がまだ人物に居ない間を待つ `choices.ready`（§3.3.14）を重ねた |
| 呼ぶのは組み直しの前。登録ごとに `choices` の `refresh`（持ち主 `<owner>:settled`）として預けるので、呼ぶ順は `choices` の決まり（後から預けたものが先） | `choices.provide` の後で `on_settled` を呼べば、その MOD の `refresh` より先に来る（自分の `refresh` の頭で突き合わせていた形）。前で呼べば後に来る |
| `fn` は呼ばれたスレッドで動く。錠は MOD が取る | 組み直しはワーカースレッドからも来る |
| 印は注入し直しをまたいで残り、同じ持ち主の新しい登録が引き継ぐ | ロードの途中で注入し直しても、揃った後に1回来る |
| `catch_up=True` なら、登録の時点で世界が読み込まれていれば印を立てる | 下の拾い直しと同じ理由 |
| `on` の登録とは別。同じ持ち主で両方に登録してよい | |

##### ラッパーが立つ前に済んだ読み込みを拾い直す（`loads.on(..., catch_up=True)`）

起動直後は注入のやり直しと読み込みが重なり、読み込みのラッパーが立つ前に世界が読み込まれることがある（317 / 346 が各自で拾い直していた）。
`catch_up=True` で登録すると、登録の1秒後（`loads.CATCH_UP_DELAY`。メインスレッド）に、世界が読み込まれていて（主人公が居てエリア表が埋まっている）、登録の後にラッパーを通った読み込みが無ければ、`after` を1回呼ぶ。
そのときの `call.label` は `"inject"` で、`before` は呼ばない。
`after` と、`kinds` に `LOAD` か `NEW_GAME` が要る（無ければ `ValueError`）。
差し替えた・下げた登録の予約は捨てる。
Kivy が無い（ゲームの外の検査）ときは何もしない。

##### 自分でフックしていると静的検査が知らせる（`check_mods.py` の `GATE_TARGETS`）

同じ関数を probe（200番台）がフックするのは構わない（観察が目的なので外側から直に見る）。
`tools/check_mods.py` は、probe 以外の MOD が連携 API のフックする対象を自分でフックしていたら note を出す（`check_gate_targets`。CI の `--strict` では問題）。
捕まえるのは対象の文字列（`ctx.wrap(...)` に渡す文字列・対象の定数）で、note には代わりに使う連携 API が出る。

| 連携 API | 検査に載せている対象 |
|---|---|
| `loads`（§3.3.21） | `load_game_new` / `start_game` / `World.__init__` / `return_to_title` |
| `durations.on_days`（§3.3.21） | `elapse_days` |
| `arrivals`（§3.3.21） | `MovePhaseManager.move_phase` / `AreaMoveManager.execute` / `AreaMoveManager.__init__` |
| `saving`（§3.3.21） | `InstantaleApp.save_game` |
| `quest_ends.on_retire`（§3.3.21） | `QuestRetireManager.execute` |
| `quest_generation`（§3.3.30） | `random_quest_generator` |
| `battles`（§3.3.33） | `ACTION`（`handle_battle_situation`） |
| `shopping`（§3.3.34） | `LAY`（`set_item_from_world_data`） |
| `stays`（§3.3.35） | `VacationStartManager.__init__` / `VacationRestManager.__init__` / `VacationRestManager.execute` / `VacationEndManager.execute` |
| `talks`（§3.3.36） | `TURN` / `TURN_IN_QUEST`（2つの `conversation_continued`） |
| `hud`（§3.3.37） | `BUTTONS` / `SHEET` |
| `status_text`（§3.3.38） | `update_status_texts` |
| `twin_windows`（§3.3.39） | `MOVE` / `CLOSE` / `BACKDROP` |
| `items`（§3.3.40） | `DETAIL` を除く7つ |
| `choices` の一覧の種類（§3.3.14） | `DisplayTalkChoice.execute` / `DisplayAdventurerTalkChoice.execute` |

次の対象も連携 API がフックするが、検査には載せていない。
窓口の前後の処理に載らない形（`orig` を止める・呼び直す・引数を書き換える・ほかの MOD より先に効かせる）の MOD と、取込済の MOD（`106_` / `316_` / `406_`）が自分でフックしているため。

| 対象（連携 API） | 自分でフックしている MOD | 載らない理由 |
|---|---|---|
| `QuestEndManager.execute`（`quest_ends`） | `125_` | 評価の保ち方。前後の形が違う |
| `InstantaleApp.add_text`（`text_filters`） | `306_` | 1行の後ろへ仲間の話を足す後処理で、書き換えではない |
| `BattleStartManager.__init__` / `start_battle`・3つの `end_phase`（`battles`） | `106_` / `316_`（どちらも取込済） | 取込済の MOD が自分でフックしている |
| `BattlePhaseManager.resolve_battle_effect`（`battles.EFFECT`） | `342_` | `orig` の前に引数の `battle_action` をその場で書き換える |
| `ShoppingStartManagerRemake.execute`（`shopping.ENTER`）・`VacationStartManager.execute`（`stays.START`） | `331_`（両方）/ `330_`（`START`） | 自分の建物で `orig` の例外を握って None を返す |
| `ConversationEndManager.execute` / `finish_conversation`（`talks`） | `125_` | 処理の間だけスレッドごとのフラグを立てる（相手は内側の関数で決まる） |
| `InstanTaleHUD.update_display_text`（`hud.TEXT`） | `118_` | 打ち切りの最中は `orig` を呼ばずに返す |
| `InstantaleApp.toggle_twin_inventory_window`（`twin_windows.OPEN`） | `405_` | `orig` を握り、検品の後に同じ引数で呼び直す |
| `ItemDetailBox.update_content`（`items.DETAIL`） | `109_` / `410_` | 説明欄の箱を伸ばす `109_` と効果の行を足す `410_` が、計測（`208_`）との重なりを `mod.json` の `after` / `before` で決めている |
| `conversation_starter`（`arrivals.opening`） | `902_`（開発中） | 聞き込みの会話の `messages` を書き換える |
| 送信関数の `send_request`（`llm.on_request`） | `406_`（取込済）/ `153_` | `153_` は別のリクエストの名前・型で `orig` を呼び直す |

偽の ctx を作り直して `apply()` し直す検査は、2回目の ctx にラッパーが渡らない（1世代に1つのため）。
`apply()` の前に `gates.reset_all()` を呼ぶ。
本番は1回の boot に ctx が1つなので、世代と ctx は同じ意味になる。

会話の5関数で相手の `profile` に文を足す形（301 / 311 / 317 / 321 / 326 / 403）も、同じ理由で `modnpc` の `notes` へ移した（§5.7）。
複製は共通フックが1回だけ作る。
足す順は自分でフックしていたときの重なり（外側から 321・317・403・311・326・301）を、各 MOD の `NOTES_PRIORITY`（−6〜−1）で宣言している。
既存の `notes`（336 / 338 / 339 / 911。優先度 0）はその後に続く。

#### 3.3.22 店の品揃えの傾向も連携 API で分け合う（`shop_lineup`）

ゲームの品揃えはどの店にも同じプロンプトで作られ、「武器と防具を1つずつ必ず作る」と指示している（GAME.md §2.13.1.2）。
店の種類ごとの傾向を決めるのは `340_shop_lineup`（ゲームの売買の間にプロンプトの1文を差し替える）で、品揃えを自分のリクエストで作り直すのは `312_shop_restock`（入れ替え）。
`instantale_modloader/shop_lineup.py` で、傾向の一文を作る側へ渡す。

```python
shop_lineup.provide(owner, ctx, fn, exclude=fn2)   # 傾向を決める側。apply() の中。fn(facility) -> 傾向の一文 / None、fn2(facility) -> 並べない品の種類 / None
text, by = shop_lineup.lineup_of(facility)         # 品を作る側。リクエストを組むとき。どの MOD も返さなければ (None, None)
kinds = shop_lineup.excluded_of(facility)          # 並べない品の種類（小文字の item_type の tuple）。どの MOD も返さなければ空
shop_lineup.add_note(owner, ctx, fn)               # 傾向に一文を足す側。fn(facility) -> 足す一文（句点で終える）/ None
notes = shop_lineup.notes_of(facility)             # 足す文を繋いだもの。品を作る側が、傾向か既定の文の後ろに1回だけ繋ぐ
```

| 決まり | 理由 |
|---|---|
| 登録の新しいものから聞き、最初に文を返した登録を使う（`by` はその持ち主） | 傾向は1つの文で、混ぜると矛盾したプロンプトになる。後から適用した MOD が上書きできるようにする |
| 足す文は全部を登録の古いものから繋ぐ（句点で終わらない文には「。」を足す）。`lineup_of` の返り値には入れず、品を作る側が `notes_of` を読んで傾向か既定の文の後ろに1回だけ繋ぐ。世界の一括生成では足さない（足す側は読み込んでいる世界の設定で答えるが、一括生成の間に読み込まれているのは作っている世界ではない） | 傾向を決める MOD とは別の MOD が「この店にはこの品も置いてほしい」と頼む口（`350_` が診療所に体に組み込む素材を置かせる）。傾向を決める MOD が1つしか答えられないので、別の口にした |
| どの登録も文を返さなければ、作る側は自分の既定の文を使う（312 はゲームと同じく武器と防具を含めさせる） | 340 が無くても入れ替えは動く |
| 並べない種類は、作る側がプロンプトの語彙・返ってきた品・テンプレートからの作り直しの全部で外す | プロンプトで止めても LLM は返すことがある。テンプレートに残った品を作り直すと、入れ替えのたびに戻ってくる |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら聞かない。`fn` が例外を送出したら何も返さなかったものとみなす（`errors` に残す） | `talk_affinity`（§3.3.8）と同じ |

置き場は `sys` の属性（`_instantale_shop_lineup`）。
検査は `tools\tests\test_shop_lineup.py` と `test_shop_restock.py`。

#### 3.3.23 依頼の依頼人も連携 API で分け合う（`quest_clients`）

依頼のデータには依頼人の id が無く、`client_name` は名前の文字列だけ（GAME.md §2.9）。
ゲームが作る依頼の依頼人は実在の人物と結びついておらず、名前の一部で照合すると同名の別人を拾う（VERIFICATION.md §3.115）。
依頼人が実在の人物だと分かっているのは、その依頼を作った MOD だけ（`336_crime_overhaul` の裏の仕事と処刑場からの脱出）。
依頼人との会話を扱うのは `301_quest_from_conversation`（依頼を受けるボタンと、片付いた依頼を伝える差し込み）。
`instantale_modloader/quest_clients.py` で、依頼人を作った側から聞く側へ渡す。

```python
quest_clients.declare(owner, ctx, fn)       # 置く側。apply() の中。fn(app) -> [{"quest", "npc_id", "npc_name"}]
rows = quest_clients.clients(app)           # 読む側。行に持ち主（owner）を足して返す
row = quest_clients.client_of(app, quest_id)   # その依頼の行か None
quest_clients.decline(owner, ctx, fn)       # 依頼人にならない人物を出す側。fn(app, npc_id) -> 理由の文字列 / None
why, by = quest_clients.declined(app, npc_id)  # 読む側。誰も断っていなければ (None, None)
```

| 決まり | 理由 |
|---|---|
| 依頼の id と人物の id は文字列にそろえる。依頼の id か依頼人（id と名前のどちらか）の無い行は捨てる | id の型の違いで取りこぼさない |
| 置く側は片付いた依頼の行も置き続ける | 片付いた依頼を依頼人に伝えるのが読む側の用途。進行中の記録を片付けで消す MOD は、片付いた分を別に残す（`336_` の `kept_past`） |
| 依頼の状況（未了・済み）は行に持たせない。読む側がセーブから読む | コピーするとゲームの状況とずれる |
| 置く関数は保存データのロックを待たない。待たずに取れたときだけ保存データを読み、コピーを残す | 読む側は会話の組み立ての最中に聞きに来る。`quest_claims`（§3.3.18）と同じ |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら何も置かなかったものとみなす（`errors` に残す） | `board`（§3.3.12）・`quest_claims` と同じ |

`decline` は、依頼を出しても後で居なくなる人物（`902_city_case` の容疑者）を、出した MOD が断るための口。
`301_` は会話の相手が断られていれば「この話から依頼を作る」「依頼を受ける」を出さない。
登録の決まり（持ち主ごとに1つ・用済みの ctx・例外）は `declare` と同じ。

誰が行ったかを隠す依頼かは、この連携 API ではなく `board` の「掲示板に出さない依頼」で見る（掲示板に出ない依頼は表に知られていない）。
置き場は `sys` の属性（`_instantale_quest_clients`）。
検査は `tools\tests\test_quest_clients.py`。

#### 3.3.24 画像の描き方も連携 API で分け合う（`imagegen` の描き方）

`343_stable_diffusion` は、立ち絵・敵・背景を描き直すときに描き方を選べる（ゲームのままの txt2img・今の画像を下絵にする img2img・2つのモデルで続けて描く txt2img→img2img）。
選ぶ入口は、ゲームの設定の画面の「画像の再生成」（343 自身）と、主人公の立ち絵の描き直し（`335_player_portrait_regenerate`）の2つ。
どちらも 343 が描くので、335 は「どの描き方を出せるか」を知り、「選んだ描き方」を 343 へ渡さなければならない。
MOD どうしは import しないので、ローダの `imagegen` が仲介する。

```python
imagegen.declare_methods(owner, ctx, fn)    # 出す側。apply() の中。fn(種類) -> 使える描き方の並び（"img2img" / "chain"）
imagegen.methods("portrait")                # 選ぶ側。先頭は必ず "txt2img"。出す MOD が居なければ txt2img だけ
with imagegen.drawing_method("img2img"):    # 選ぶ側。描く関数をこの中で呼ぶ（同じスレッド）
    ...
imagegen.method_now()                       # 描く側。このスレッドで選ばれている描き方（無ければ None）
imagegen.METHOD_LABELS                      # 選択肢に出す名前（chain は「txt2img→img2img」）
```

| 決まり | 理由 |
|---|---|
| 選ぶ側は、`methods` が txt2img だけなら選ぶ入口を出さず、今までどおり描く | 343 が入っていない・何も出していないときに、選べない一覧を出さない |
| 選んだ描き方はスレッドの中だけ（`drawing_method` の `with`） | 描くのは選ぶ側のスレッド（335 の作業のスレッド、ゲームの再生成のスレッド）。ほかの画像の生成に漏らさない |
| 知らない描き方は txt2img として扱う | 出す側が描き方を増やしても、古い選ぶ側が壊れない |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら何も出さなかったものとみなす（`errors` に残す） | `board`（§3.3.12）・`quest_clients`（§3.3.23）と同じ |

#### 3.3.25 街ごとの依頼の難易度の範囲も連携 API で分け合う（`quest_bands`）

ゲームは街の依頼の難易度を、街の id ごとに決まった範囲から引く（GAME.md §2.9。id 9 以降は 1〜76 の全域）。
範囲を決め直すのは `318_area_difficulty_growth` の街ごとの範囲（`town_bands.py`。ゲームが数を引く所で差し替える）で、範囲を読んで見せるのは `133_ui_area_difficulty`（訪ねる前の街の「推定」の帯）。
`instantale_modloader/quest_bands.py` で、範囲を決めた側から読む側へ渡す。

```python
quest_bands.provide(owner, ctx, fn)          # 決める側。apply() の中。fn(app, area_id) -> (下限, 上限)（両端を含む）/ None
band, by = quest_bands.band_of(app, area_id)   # 読む側。どの MOD も返さなければ (None, None)
```

| 決まり | 理由 |
|---|---|
| 範囲は両端を含む `(下限, 上限)`。逆さまは並べ直し、2つの整数でなければ何も返さなかったものとみなす | ゲームの `range(lo, hi)` と `randint(lo, hi)` で端の含み方が違うので、連携 API では片方に揃える |
| どの登録も範囲を返さなければ、読む側は自分の表（ゲームの範囲）を使う | 318 が無くても（街ごとの範囲を切っていても）133 の推定は動く |
| 登録の新しいものから聞き、最初に範囲を返した登録を使う（`by` はその持ち主） | `shop_lineup`（§3.3.22）と同じ |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら聞かない。`fn` が例外を送出したら何も返さなかったものとみなす（`errors` に残す） | 同上 |

置き場は `sys` の属性（`_instantale_quest_bands`）。
検査は `tools\tests\test_town_quest_bands.py`。

#### 3.3.26 品の価値がどこまで数に効くかも連携 API で分け合う（`value_limits`）

ゲームは報酬・才能点・品の値段・武器と回復の数を、難易度と価値が 76 の値で止める（VERIFICATION.md §3.112）。
だから品を作る MOD（`312_shop_restock` / `340_shop_lineup` / `153_fix_prompt_errors`）は価値を 76 で切る。
76 を超えた分を数に効かせる MOD（`923_beyond_76`）が入ったときだけ、その上限を上げる。
`instantale_modloader/value_limits.py` で、上限を効かせる側から切る側へ渡す。

```python
value_limits.provide(owner, ctx, fn)    # 効かせる側。apply() の中。fn() -> 数に効く上限（整数）
top = value_limits.value_max()          # 切る側。誰も出していなければゲームの上限（QUEST_DIFFICULTY_VALUE_MAX、76）
by = value_limits.raised_by()           # ゲームの上限より上げている持ち主 / None
```

| 決まり | 理由 |
|---|---|
| 生きている登録の中でいちばん大きい値を返す。ゲームの上限より下にはしない | 上げる MOD が複数あっても、いちばん広く効かせる側に合わせる。下げる用途は無い |
| 切る側は、値を切るときに毎回引く（定数にコピーしない） | 923 の設定（品を延ばすか）を変えたとき、次の品から揃う |
| LLM に見せる価値の目盛り（「最高が76」）は連携 API に合わせない | ゲーム自身の目盛り。上げると品の価値が膨らむ |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら出さなかったものとみなす（`errors` に残す） | `quest_bands`（§3.3.25）と同じ |

置き場は `sys` の属性（`_instantale_value_limits`）。
検査は `tools\tests\test_wip_beyond_76.py`。

#### 3.3.27 能力値の補正も連携 API で分け合う（`abilities`）

装備の補正（`411_equipment_bonuses`）や、食事・一時の強化・病気や怪我のように、能力値を足したり引いたりする MOD が補正を置く。
ローダは、ゲームが能力値を読む場面の間だけ補正を足して見せる。
人物の能力値には書き込まない。
置き場は `instantale_modloader/abilities.py`。

```python
# 状態から決まる補正（装備など）。場面ごとに毎回聞く
abilities.declare(owner, fn, label=名前)    # fn(app, holder) -> {"strength": 3, …} | None
#   label: 内訳（breakdown）に出す名前。文字列か、label(app, holder) で文字列を返す関数。省くと持ち主の名前

# 期限つきの補正
entry = abilities.add(app, holder, {"strength": 2}, until=abilities.days(3), owner=owner, label="宿の朝食")
#   until: abilities.days(n)（n 日のあいだ）/ abilities.REST（次に宿で部屋を選ぶまで）
#          abilities.BATTLE（次の戦闘の終わりまで）/ None（remove するまで）
abilities.remove(app, entry)

# 読む側（場面の外で能力値を使う MOD。313 の判定）
abilities.scores(app, holder)       # 補正を足した6つ（下限 1）
abilities.bonus(app, holder)        # 補正だけの合計
abilities.breakdown(app, holder)    # [{owner, label, amounts, until}]
abilities.raw(holder, name)         # 補正を足さない元の値（場面の中から呼んでも元の値）

# 条件つきの補正の場面（補正を答える MOD と、「いま効いているか」を見せる画面が同じ見分けを使う）
abilities.situations(app, holder)   # {"always", "quest", "battle", "boss", "low_hp"} のうち当てはまるもの
abilities.SITUATIONS                # 名前の並び。quest は依頼の最中（ダンジョンは依頼の中にしか無い）
```

ゲームが能力値を読む場面は `244_probe_ability_reads` で測った（VERIFICATION.md §1）。

| 場面（この間だけ補正を足して見せる） | 見せる値 | 効くもの |
|---|---|---|
| `BattlePhaseManager.calculate_battle_effect` | `attack_power` / `magic_power` に 筋力 / 知力の補正 × m | 素点（主人公・仲間・敵） |
| `Character.get_npc_defense` | `ability_scores` | 防御 |
| `BattlePhaseManager.battle` | `ability_scores` | 手番の順（中の `get_initiative` は入れ子の関数でフックできない） |
| `QuestEventManager.execute` | `ability_scores` | 依頼の出来事の換算 |
| `document_emotion_scores_new` | 第2引数（主人公の魅力）に魅力の補正 | 会話と依頼の後の印象 |

m はレベル係数 (レベル + 5) / 5（GAME.md §2.10.4）。

| 決まり | 理由 |
|---|---|
| 補正は覚えて書き込まず、場面の中で読まれるたびに足す | 書き込んで戻す形は、途中でゲームが組み直すと引き過ぎ、ラッパーの重なる順で他の MOD の記録とずれる。値段の共通フック（§3.3.4）と同じ「毎回聞く」形 |
| 見せ方は `Character` の `ability_scores` / `attack_power` / `magic_power` に置いたアクセサ（データデスクリプタ）。場面の外は元の値、中は補正を足したコピー。書き込みは常に元の値へ | `ability_scores` と `attack_power` はセーブに載らない（載るのは `original_ability_scores`）。場面の外で元の値を返せば、ほかの読み手（保存・画面・MOD）に補正が混ざらない |
| 筋力・知力の補正は、攻撃力・魔力の側に直して見せる | 素点は `attack_power` / `magic_power` だけを読み、`attack_power` はロードの `Character.__init__` が作った後は組み直されない（実測）。能力値に足しても火力に効かない |
| 場面のラッパーとアクセサは、MOD のラッパーより後（一番外側）にローダが1つだけ適用する（`boot()` → `install`） | `319_` / `333_` が自分のラッパーの中で読む攻撃力・能力値にも補正が乗る。MOD は自分でフックしない |
| 印象は引数に足す。渡った値が主人公の元の魅力と同じときだけ | 呼ぶ側が場面の外で能力値を読んで渡す。ほかの値で呼ばれたときに主人公の補正を混ぜない |
| 下限は 1。上限は置かない | 攻撃力が 0 だとゲームの `geometric_mean` が例外を送出する（GAME.md §2.10.2）。上限は答える MOD が決める（411 の能力値ごとの上限） |
| 最大 HP には効かせない | `max_hp` / `original_max_hp` / `current_hp` の3つの扱いが決まっていない（延期） |
| 期限つきの補正は `state/abilities/<世界>×<主人公>.json` に持つ。宛先は主人公（`player`）と人物の id | セーブと同じ寿命（周回のキー。§3.11）。敵は id が無いので `declare` で答える |
| 期限は、日数は読むたびに比べ、`REST` は `VacationStartManager.execute` の前で、`BATTLE` は戦闘の終わり方3つの `end_phase` の後で外す | `REST` は部屋を選んだ時点で切れる（宿泊の中の活動によらない。連泊の「まだ宿泊する」も同じ）。前で外すので、宿泊の中で置かれた補正は残る |
| `declare` は持ち主ごとに1つ。OFF にした MOD のぶんは `boot()` と `unload()` が外す（`durations.forget` の片付け）。期限つきは、今回適用されなかった持ち主のぶんを数えない（ファイルには残す） | 登録は注入をまたいで残る（§3.3.5 と同じ）。期限つきを消さないのは、MOD を戻したときに続きが効くため |
| 内訳の名前（`label`）は `breakdown` を呼んだときだけ引く。関数が例外を送出したら持ち主の名前を出す | 名前は表示言語や効いている効果で変わる。戦闘の計算のたびに訳を引かない |
| 答える関数が例外を送出したら、その答えは無かったことにする。答える関数が同じ人物の能力値を読んでも、その間は元の値を返す | 相手の不具合で戦闘を止めない。アクセサから答える関数へ戻って循環しない |

ステータス画面（人物欄）の能力値の行には、補正を `筋力: 30(+4)` の形で書き足す（`toggle_character_sheet_visibility` の後）。
数字はゲームが出した元の値のまま、後ろに補正の合計を付ける。
開き直しても重ならず、補正が無くなれば消える。
相手は人物欄の名前で引く（`121_` と同じ）。
内訳は、`121_` が能力値の箱の説明に `breakdown` で出す。

> アクセサを置く前から同じ属性にデータデスクリプタがあれば（`244_` の監視）、アクセサはその内側を値の置き場として使う。
> 後から置かれる側（`244_` が版を上げたとき）は、アクセサの `inner` に入る。

置き場は `sys` の属性（`_instantale_abilities` / `_instantale_abilities_hooks`）。
検査は `tools\tests\test_abilities.py`。

#### 3.3.28 戦闘の効果も連携 API で分け合う（`battle_effects`）

装備の効果（`411_equipment_bonuses`）と主人公の特質（`346_player_trait_effects`）は、どちらも戦闘の一撃に効く効果を持つ。
効かせる処理を片方の MOD に置くと、もう片方はその MOD を入れないと効かない（処理の共有のための依存）。
そこで効かせる処理を `instantale_modloader/battle_effects.py` に置き、MOD は「この人物の効果」を答えるだけにした。

```python
# 置く側。fn(app, holder) -> {"critical": 15, "reduce": 10, "slayer": {"boss": 30}} | None
battle_effects.declare(owner, fn, on_kill=None, write=write)
# 倒したときに呼ぶ（成長の討伐数など）。本文に出す行の並びを返してよい
def on_kill(app, actor, defender): return ["（…が手に馴染んできた: 討伐 10）"]

# 読む側（画面など）
battle_effects.effects_for(app, holder)   # 全員の答えを足した辞書
battle_effects.text_of(kind, amount, target, lang)   # `ボス戦 +30%`・`受けるダメージ -10%`（名前は LABELS）
battle_effects.boons(app, holder)         # いま付いている状態異常のうち、良い効果の名前の集合（控えの無いものは悪い側）

# `Character.status` に自分で書いた MOD が、書いた後に良し悪しを控える
battle_effects.mark_boon(app, holder, name, good=True)

# 審判の返答で使われたスキルの効果 `[(効果, [対象の名前])]`。主人公の返答に無いスキルの名前は、変換の引数 `skill` で補う
battle_effects.used_effects(skills, skill, response)
```

種類は `battle_effects.KINDS`。
攻める側は手番の者の効果（会心・吸収・貫通・特効・毒・怯み・呪い・成長・処刑・連携）。
受ける側は敵の一撃を受ける味方の効果（不屈・棘・再生・守護・耐性・軽業・火事場・軽減・重装・呪縛）。
`reduce`（軽減）は品に付かない種類で、代償の無い軽減（特質など）。
威光（`presence`）は値段の効果で、戦闘では使わない。
品に付かない種類にはほかに、回復促進（`mend`）と、代償の4種類（`COST_KINDS`: 脆さ `fragile`・隙 `falter`・回復阻害 `unmend`・反動 `backlash`）がある。
代償も値は正の %（大きいほど不利）で答える。
足し方と上限は利点と同じ。
効かせ方の一覧はモジュールの先頭の説明にある。

| 決まり | 理由 |
|---|---|
| 答えは持ち主ごとに足し、確率と割合は `CAPS` で止める（軽減は 90%）。同じ持ち主の中の足し方は答える側が決める | 411 は武器を全部足し、防具は種類ごとに最大の1品だけにする。連携 API が足し方を決めると 411 の設定が効かなくなる |
| 攻める側の効果は味方（主人公と仲間）の手だけに効かせ、敵には聞かない | 411 の時と同じ。敵に答える MOD はまだ無い |
| 軽減・重装・呪縛・火事場は足さずに順に掛ける | 足すと種類が違うだけで 100% に届く |
| 隙は手の最初の一撃で1回だけ引き、当たればその手の敵への一撃をすべて 0 にする | 一撃ごとに引くと、敵の多い手ほど空振りが減る。行も手に1回にする |
| ゲームの回復は `resolve_battle_effect` の前後の体力の増えで直す。その間に連携 API が戻した体力（吸収）は引いてから直す | 回復の量を渡す関数が見つかっていない（審判の `instant_heal` は手の中で体力に変わる）。吸収と再生は連携 API が戻す時に直すので、二重に直さない |
| 耐性は、敵の手の `convert_llm_output_to_instruction_dict` と `resolve_battle_effect` のそれぞれの直後に、新しく付いた状態異常だけを対象に判定する。良い効果（`boons`）は外さない | 能力の低下は `319_` が前者で書き、審判の状態異常はゲームが後者で書く。前者は手（`handle_battle_situation`）が始まる前なので、ここで外せば同じ手のダメージに倍率が掛からない。行は控えておき、その敵の手の行と一緒に出す |
| 状態異常の良し悪しは、付く時に効果で決めて控える。良いのは、審判の返答（`effects_per_turn`）で毎ターンの回復があってダメージの無いものと、書いた MOD が `mark_boon` で良いと言ったもの（`319_` の強化と防御の構え）だけ。期限の減算の後と戦闘の始まりに、付いていない名前を控えから落とす | `Character.status` の1件は名前・説明・残りだけで、効果が残らない。名前と説明の言葉で見分けると、知らない言い方のたびに外れる |
| 反動は `check_battle_end` が真を返したときに1回払い、次の戦闘の最初の手でフラグを戻す。逃げて預かり（`escaped_member_in_battle`）に入った者も払う | 真は戦闘の繰り返しを抜ける合図（GAME.md §2.10）。戦闘の始まりをフックできない経路があっても、手が来れば次の戦闘と分かる |
| ラッパーは MOD のラッパーより後、能力値の連携 API（§3.3.27）より前に、ローダが1つだけ適用する（`boot()` → `install`）。答える MOD が居なくてもフックする | `319_` が差し替えた後のダメージに足す（411 が `319_` の後に読み込まれていた時と同じ重なり）。能力値の補正はその内側で見える |
| 重装の器用の低下と威光の買値は、答えた MOD が能力値と値段の連携 API に置く | 戦闘の数ではない。連携 API は用途ごと（§3.3.5 の `combat` と同じ考え） |
| 答える関数が例外を送出したら、その持ち主の答えは無かったことにする（ログは1回） | 相手の不具合で戦闘を止めない |
| `declare` は持ち主ごとに1つ。OFF にした MOD のぶんは `boot()` と `unload()` が外す（`durations.forget` の片付け） | 登録は注入をまたいで残る（§3.3.5 と同じ） |

行のログは `out\battle_effects.log`（会心・吸収・軽減・不屈などが効いたとき）。
置き場は `sys` の属性（`_instantale_battle_effects`）。
検査は `test_equipment_bonuses.py`（411 の品の効果を通す）、`test_player_trait_effects.py`（411 無しで特質の効果を通す）、`test_battle_effects.py`（品に付かない種類を偽の持ち主で通す）。

#### 3.3.29 会話の立ち絵の表情差分も連携 API で分け合う（`expressions`）

表情差分を描けるのは画像を描く MOD（`343_stable_diffusion`。出口のフックの中でゲームの部品を使う）で、表情を選んで見せるのは会話の MOD（`347_conversation_expressions`・`404_party_talk`）。
描く処理を会話の MOD に移すと、画像の部品を共有するための依存が生まれる。
見せる処理を `343_` に置くと、画像の MOD が会話を持つ。
そこで表情の一覧・差分の置き場・「描いてほしい」の宣言を `instantale_modloader/expressions.py` に置いた。

```python
# 見せる側（apply() の中）
expressions.want(owner, ctx)                    # 差分を描いてほしいと宣言する
# 描く側（apply() の中）
expressions.define(owner, ctx, rows)            # 使う表情の一覧を返す関数を登録する（追加の表情）
# 描く側
if expressions.wanted():                        # 宣言した MOD が居るときだけ描く
    folder = expressions.character_dir(world, name)
    stamp = expressions.stamp(folder)           # 元の絵（generated_image.png）の印。描き始める前に取る
    plan = expressions.plan(folder, wanted, stamp)  # 印が今の絵のものなら、描く・名前を変える・消す表情。違えば None
    if plan is None:
        expressions.clear(folder)               # 全部描き直す
    else:
        expressions.tidy(folder, plan)          # 名前の変更と削除を済ませ、plan["draw"] だけ描く
    ...差分を expressions.variant_path(folder, "smile") などへ書く（png に印 MARK_KEY: MARK_VALUE を書く）
    expressions.is_placed(folder, "smile")      # 遊ぶ側が自分で置いた絵か。真なら描かず、seal の names にも入れない（clear・plan は触らない）
    expressions.seal(folder, stamp, names=見せる表情, complete=描き揃ったか, tags=表情ごとのタグ, ids=追加の表情の id)
# 見せる側（見せるとき）
# show は、服装を決める MOD が居れば服装のフォルダの表情とふだんの顔を引く（outfits。§3.3.46）
expressions.image(folder, "smile")              # 自分で置いた絵か、今の元の絵と印の合う差分。無ければ None（ゲームの立ち絵を見せる）
base = expressions.portrait_path(character)     # 人物の立ち絵のパス（image_src の fullbody）
expressions.show(widget, folder, "smile", base) # 部品の絵を差分（無ければ base）に替える。ほかの人物の絵なら触らない
expressions.put(widget, path)                   # 部品の絵を path に替える。書き直されていたら読み直す（show と outfits.dress が使う）
# 見せる側（選ばせるとき）
expressions.guide()                             # LLM に渡す表情の説明（今の一覧の表情と選び方）
expressions.name_of(answer.get("expression"))   # 返った値を表情の名前に直す。今の一覧に無ければ neutral
```

基本表情は `expressions.NAMES`（`neutral` / `smile` / `angry` / `sad` / `surprised`）。
`neutral` は差分を描かず、ゲームの立ち絵を見せる。
今の一覧（`names()` / `entries()`）は、描く側が `define` で登録したもの（`343_` なら基本表情のうちタグのあるものと、追加の表情）。
登録が無い・読み出しに失敗したときは基本表情の5つ。
`NAMES` / `VARIANTS` / `GUIDE` は基本表情の値として残している（公開している I/F は消さない。§3.9「次の API（v2.0.0）で外すもの」）。

`expressions.guide(lang)` は説明の言語を選べる（`lang` は `llm.prompt_language()` や `req.lang`）。
省くか `"ja"` なら前と同じ日本語の文で、`GUIDE` も日本語のまま。
`GUIDE_FORMS` に在る言語はその文で組み、基本表情の意味が `MEANINGS` の日本語のままなら `MEANINGS_BY_LANGUAGE` の言葉に替える。
`GUIDE_FORMS` に無い言語は英語の文にする（MOD の訳の表と同じ落とし先。§5.17）。
描く側が登録した追加の表情の意味は、登録された文のまま入る。
英語の文面は仮の値（英語の会話のプロンプトに足す断片の言語をどうするかが決まっていない）。

| 決まり | 理由 |
|---|---|
| 差分の置き場は立ち絵のフォルダの `expressions\<表情>.png` | 名前で引く立ち絵の再利用（同じ名前の人物は同じフォルダ）と寿命を揃える |
| 描き終えたら元の絵の SHA-1 を `source.json` に書き、`image` は今の元の絵と合うときだけ返す | 立ち絵はゲームの再生成のボタンやほかの MOD からも描き直される。どの経路でも古い差分を見せない |
| 全部描き直すときは、描いている途中は印を書かない（`clear` が前の印を消す） | 書きかけの差分の一部だけを見せない |
| 印には描けた表情を載せ、`image` は載った表情だけ返す | 前の立ち絵の仕事が、新しい仕事の `clear` の後に差分を書いても見せない |
| 欠けた表情があれば、描けた分を載せて `complete=False` の印にする。描く側は `complete` が偽の人物を描き直す | 一度の描画の失敗で、その表情が立ち絵を描き直すまで欠けたままにならない。描けた分はそのあいだも見せる |
| 顔が見つからない人物には差分の無い印を書く | 描く側が、同じ元の絵へ顔の検出と描画の用意を繰り返さない。立ち絵が描き直されれば印が外れて、また描く |
| 印はローダの `write_json` で書く | 見せる側が返事のたびに `source.json` を開くので、差し替えが Windows で一時的に拒まれる。1回で諦めると、差分は在るのに印が無い |
| `image` は `source.json` の中身を、ファイルの番号・大きさ・更新時刻が同じあいだ読み直さない（元の絵の SHA-1 も大きさと更新時刻で控える） | 返事のたびにメインスレッドの `show` から呼ばれる。印は隣に書いてから差し替えるので、書き直せばファイルの番号が変わり、更新時刻の刻みが粗くても取り違えない |
| 宣言は持ち主ごとに1つ。用済みの ctx の宣言は数えない | `talk_affinity` と同じ。見せる MOD を外した後に描き続けない |
| 描く側は、裏のスレッドで宣言（`wanted`）が偽なら `ctx.wait_booted` で当て直しの終わりを待ってから数え直す | 当て直しの最中は、適用順で後ろの見せる MOD の宣言が数えられない。一括生成の開始で当て直しが走り、ゲームの仕事が無いとその間に一括生成が終わって、差分を黙って描かなかった（VERIFICATION.md §3.132） |
| 見せる処理（`show`）と表情の説明（`GUIDE`）・値の直し方（`name_of`）も窓口に置く | 会話（`347_`）とパーティー会話（`404_`）で同じ判定と説明を使う。片方だけ直して食い違わない |
| `show` は前に見せたときと更新時刻が違う絵を読み直す。絵を載せて読み直す部分は `put` に分けてあり、`outfits.dress` も同じ控えを使う | 差分は同じファイル名へ描き直されるので、Kivy の画像のキャッシュが古い差分を出し続ける（`138_` が立ち絵で直しているのと同じ）。服装の絵も遊んでいる間に置き直される |
| 返却型の表情の欄は `str` で受け、`name_of` で一覧に照らす | 型で縛ると、一覧に無い値で返事ごとゲームの検証に落ちて台詞が出ない。§5.3 の「構造化出力の型に `Literal` を使わない」と同じ |
| 表情の一覧は描く側が登録し、窓口は使うたびに登録した関数を呼ぶ | 表情を足すのは描く側の設定（タグが要る）。見せる側は説明と照合を窓口から取るだけで、一覧を持たない。道具画面で保存した一覧が、ゲームを起動し直さずに次の会話から効く |
| 追加の表情の名前は英小文字で始まる英小文字・数字・`_`（`NAME_PATTERN`） | ファイル名と LLM の返す値を兼ねる。`name_of` は小文字に均して照らす |
| 印に表情ごとのタグと追加の表情の id を書き、`plan` で今の一覧と比べる | 表情を足した・タグを変えたときに、描き揃った人物の全部の表情を描き直さない。タグの無い印（前の版）は今のタグで描いたものとみなす |
| 名前だけ変わった追加の表情（id が同じでタグも同じ）はファイル名を変えるだけ | 名前の変更を「削除と追加」と取り違えて、全員の表情を描き直さない |
| タグを変えて描き直せなかった表情は、前のタグの絵と前のタグを印に残す | 描き直しの失敗で、その表情がふだんの顔に戻らない。印のタグが今と違うので次に描き直す |
| 描く側は差分の png に印（tEXt の `MARK_KEY`）を書く。印の無い png は遊ぶ側が自分で置いた絵（`is_placed`）で、`image` は元の絵と照らさずに返し、`clear`・`plan`・`tidy` は触らない。`seal` は渡された `names` をそのまま載せるので、描く側は自分で置いた絵の表情を `names` に入れない（`plan` の返す並びには入っていない） | 外部の画像生成や手描きで用意した表情を、描く側の絵と同じ置き場に置けるようにする。置き場を分けると、置く側が2か所を管理することになる。印を png の中に持つので、描いている途中で止まって `source.json` の無い差分も描く側のものと分かる |
| 印に書くのは持ち主だけで、元の絵の SHA-1 は `source.json` に置いたまま | 描く側の差分が今の立ち絵に合うかは `source.json` が見ている。同じことを png にも書くと2か所で食い違う |
| 自分で置いた絵は、立ち絵が描き直されても見せ続ける | 更新時刻で古い絵を外す形は、コピーで更新時刻が保たれて「置いたのに出ない」になる |
| 印を書く前の版の差分（印なし）は、`source.json` に名前が載っていれば描く側のもの。載せる差分が全部印つきの回から `source.json` に `marked` を書き、以後は印だけで見分ける | 前の版の差分を自分で置いた絵と取り違えると、立ち絵を描き直した後も前の顔が出続ける。`marked` の無い印の人物で、載っている表情を自分の絵で上書きした分は描く側のものとして扱われる（立ち絵の描き直し・タグの変更・一覧から外す、のどれかで描き直されるか消える） |
| 印の無い描く側の差分を `clear`・`tidy` が消せなかったときは、名前を `source.json` の `legacy` に載せる。`clear` は `source.json` を消さずに元の絵の印の無いものへ書き換え、`seal` は消し直して、残れば引き継ぐ。`legacy` の在る回は `marked` を書かない | ほかのプログラムが png を開いていて消せないと、`source.json` から外れた印なしの差分が自分で置いた絵と見分けられなくなり、立ち絵を描き直した後も前の顔が出続ける。`legacy` の名前は見せず、描く対象には入る |
| `source.json` が在るのに読めない間は、印の無い絵を自分で置いた絵として扱わない | 前の版の差分かを見分けられない。見せず、描く側が全部描き直す（印を書く前と同じ動き）。この間に描き直しが走ると、自分で置いた絵も消える |
| 印の見分けは tEXt の鍵だけで、値は見ない。読んだ結果はファイルの番号・大きさ・更新時刻が同じあいだ控える | 値は後から種類を足せる。同じ大きさ・同じ更新時刻のファイルへの差し替えも見分ける |
| 印を書かない描く側の差分は、`source.json` に載るまで（描いている途中と、描きかけで止まった後）自分で置いた絵として扱われる。載った後は、`marked` が付かないので名前で見分ける | 印を書く前に作られた描く側の MOD でも、描き終えた差分の扱いは前と変わらない。描きかけの差分が立ち絵の描き直しの後も出るのを避けるには、印を書く |
| `needs` は、描くはずの表情の全部に自分で置いた絵が在る人物を数えない。描く側もその人物には印を書かない | 描く表情が無いことは置いてある絵を見れば毎回分かる。数えると、一括生成のたびにゲームの用意へ進んで空振りする |
| 描く側の ON / OFF は持たない（宣言だけで決まる） | 見せる MOD が無いと差分は使われない。描く側に別の切り替えを置くと、片方だけ入れて効かない組み合わせができる |

`343_` の描き方（描く時機・描く順番の錠・ゲームの工程の通し方）は `343_stable_diffusion/variants.py` の先頭の説明にある。
置き場は `sys` の属性（`_instantale_expressions`）。
検査は `test_expressions.py`（窓口）、`test_sd_variants.py`（描く側）、`test_conversation_expressions.py`（`347_`）、`test_party_talk.py` の「表情」の節（`404_`）。

#### 3.3.30 依頼の生成に足す指示と難易度も連携 API で（`quest_generation`）

依頼の中身を寄せたい MOD は、生成（`random_quest_generator`）に渡る `area_description` に指示を足し、`quest_difficulty` を差し替える（GAME.md §2.9）。
7本（301 / 307 / 318 / 325 / 328 / 336 / 338）がこの関数を自分でフックし、引数の並びと印の有効期限（300秒）をそれぞれに写していた。
フックはローダの1つ（`instantale_modloader/quest_generation.py`）にし、MOD は「次の生成に足すもの」を置く。

```python
quest_generation.install(ctx, write)            # apply() の中で（offer を使う MOD。ラッパーを立てる）
# 生成を呼ぶ直前に置き、呼び終えたら（失敗しても）下げる
quest_generation.offer(owner, ctx, brief="…", difficulty=12, rewrite=None, after=fn, tag="road", write=write)
quest_generation.cancel(owner)
# 生成ごとに引数を見て決める
quest_generation.on(owner, ctx, rewrite, write=write)   # apply() の中で
rewrite(request)    # request.get(name) / request.set(name, value)
after(result)       # orig の戻り値
```

1回の生成で当てる順は次のとおり。
前に各 MOD が自分でフックしていたときの重なり（後から適用した MOD ほど外側で、先に引数を見る）と同じ結果になる。

| 順 | 当てるもの | 使う MOD |
|---|---|---|
| 1 | `on` の `rewrite`（登録の新しい順） | `328_`（街の3欄を伏せる） |
| 2 | `offer` の `rewrite`（置いた順の逆） | `318_`（土地の難易度を上乗せする） |
| 3 | `offer` の `brief` を `area_description` の後ろへ足し、`difficulty` で `quest_difficulty` を差し替える（置いた順） | `301_` / `307_` / `325_` / `336_`（裏の仕事・処刑場からの脱出）/ `338_` |
| 4 | `orig` | |
| 5 | `offer` の `after(result)`（置いた順） | `301_` / `307_` / `325_`（作られた依頼の題を記録する） |

| 決まり | 理由 |
|---|---|
| `offer` はラッパーを立てない。使う MOD は `apply()` の中で `install` を呼ぶ（本番では適用の間は包まず、全 MOD の後にローダが外側に立てる。§3.3.21） | `offer` は生成の直前、`apply()` の外で呼ばれる（ctx の値は `apply()` の間だけ）。`install` は検査と、ローダの外側の立て方が失敗したときの受け皿 |
| `offer` は持ち主ごとに1つ。当てたら（期限切れでも）下げる。置いてから `ttl` 秒（既定 300）を過ぎたものは当てずに捨てて1行残す | 生成が走らずに残った印を、次の別の生成へ持ち越さない |
| 明示の難易度（3）は上乗せ（2）の後に当てる | 道・裏の仕事・脱出は難易度を選んで見せている。`318_` の上乗せで食い違わせない |
| 伏せる（1）は指示を足す（3）より先 | 伏せた回でも、会話・道のり・裏の仕事の指示は伏せた後の `area_description` に足されて消えない |
| int でない難易度は WARN を出して外し、指示だけ当てる | 生成の直前に投げると、呼んだ MOD の操作ごと止まる |
| 引数は受け取った形（位置かキーワード）のまま渡し、来ていない引数は足さない | `frames.replace_arg` の既定 |
| `rewrite` と `after` の例外は捕捉して記録し、残りと `orig` を止めない | 1本の不具合で依頼の生成を巻き込まない |

置き場は `sys` の属性（`_instantale_quest_generation`）。
検査は `test_quest_generation.py`。

#### 3.3.31 本文の1行の書き換えも連携 API で（`text_filters`）

ゲームが本文へ1行足すたびに、その場面の間だけ文言を直す・伏せる MOD が10本（133 / 134 / 304 / 307 / 314 / 315 / 325 / 332 / 334 / 336）あり、どれも `InstantaleApp.add_text` を自分でフックしていた。
どの書き換えが先に見るかが適用順で決まり、`context` の読み方も MOD ごとに写されていた。
フックはローダの1つ（`instantale_modloader/text_filters.py`）にし、MOD は1行を受けて返す関数だけを渡す。

```python
text_filters.on(owner, ctx, fn, write=write)    # apply() の中で
fn(text, app) -> None                # そのまま（次の MOD へ）
             -> "直した文"           # 差し替える（次の MOD はこの文を見る）
             -> text_filters.DROP    # この行を出さない（残りの MOD と orig を呼ばない）

text_filters.on_shown(owner, ctx, fn, write=write)   # 読むだけの側。fn(text, app) を、本文に出た後に呼ぶ
```

| 決まり | 理由 |
|---|---|
| 呼ぶ順は登録の新しい順 | 前に各 MOD が自分でフックしていたときの重なり（外側だった順）と同じ |
| `app` はフックした関数の `self` | 窓の状態を読み直す MOD（`314_` / `332_`）と、移動中かを見る MOD（`325_`）が要る |
| `text` は文字列でないこともある | ゲームの呼び方で決まる。`fn` の側で見る |
| `fn` の例外は捕捉して記録し、その MOD は何もしなかったものとして続ける | 1本の不具合で本文が出なくならない |
| 本文に出た行を読むだけの MOD は、`on` でなく `on_shown` を使う。戻り値は見ず、`DROP` で出さなかった行では呼ばない | `on` は登録の新しい順なので、後から登録した MOD ほど、書き換えの済んでいない文や後で伏せられる文を見る（`931_`） |
| 1行の後ろに自分の行を足す処理（`306_`）は対象にしない | 書き換えではなく後処理。`306_` は自分でフックする |

`336_` は機能ごとの書き換え（盗みの購入の文を止める・裏の仕事の報酬の額）を自分の中の一覧に持ち、窓口には1つの関数で渡している。
置き場は `sys` の属性（`_instantale_text_filters`）。
検査は `test_text_filters.py`。

#### 3.3.32 街で起きている出来事も連携 API で（`town_events`）

街の出来事を持つ MOD（`338_town_incidents`）と、その街での行動で出来事に関わる MOD がある。
関わる側は出来事の MOD の保存データの形を知らずに読み、出来事の MOD は相手の名前を知らずに頼みを受ける。
置き場は `instantale_modloader/town_events.py`。

```python
# 出来事を持つ側（apply() の中）
town_events.declare_current(owner, ctx, fn)   # fn(app, area_id) -> 出来事の辞書 / None
town_events.on_nudge(owner, ctx, fn)          # fn(app, area_id, steps, by) -> 結果の辞書 / None

# 関わる側
event = town_events.current(app, area_id)     # 誰も答えなければ None
result = town_events.nudge(app, area_id, steps, by)   # 誰も受けなければ None
```

| 出来事の辞書のキー | 中身 |
|---|---|
| `name` | 呼び名（画面に出せる文） |
| `kind` | 種類の英名。出来事の MOD の取り決めで、読む側は見分けに使わない |
| `good` | 良い出来事か（解決の依頼が無い） |
| `stage` / `last_stage` | いまの段（1 から）と最後の段 |
| `tone` | いまの段の調子。`good` / `bad` / `calm` |
| `by` | 答えた持ち主（窓口が入れる） |

`nudge` の `steps` は、負なら収まる側へ・正なら悪くなる側へ動かす段の数。
結果の辞書は `{"name", "stage", "ended", "by"}` で、`ended` は出来事が収まって終わったかを表す。

| 決まり | 理由 |
|---|---|
| 読む側は `kind` で分岐しない。`good` と `tone` で決める | 出来事は表に足せる（`kinds\`）。種類の名前で決めると、足した出来事に効かない |
| `current` は形を揃えて返す（`stage` は 1 以上、`tone` は3つのどれか） | 出来事の MOD の答えが欠けていても、読む側が既定を持たずに済む |
| 段をどう動かすかは出来事の MOD が決める | 起点の日・休みの日数・残った依頼の片付けは、出来事の MOD の保存データの中の話 |
| 段が動いた・収まったことの知らせは出来事の MOD が出す。頼んだ側は結果を文にしない | 両方が出すと同じ知らせが2本出る。出来事の知らせは1か所で揃える |
| `steps` が 0・数でないときは誰にも頼まない | 動かない頼みで保存と再描画を起こさない |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら答えなかったものとみなす（`errors` に残す） | `wanted`（§3.3.9）と同じ |

`338_` は、1段目からさらに戻されると主人公が収めたものとして終え、最後の段で悪くなる側へ頼まれると段の起点だけを今日に置き直す。
読んで動かしているのは労働の MOD（`349_`）で、困り事の人手の仕事を務め終えると収まる側へ、裏の仕事を務め終えると悪くなる側へ1段を頼む。
置き場は `sys` の属性（`_instantale_town_events`）。
検査は `test_town_incidents.py`（`338_` の答えと段の動かし方）と `test_labor_overhaul.py`（読む側）。

#### 3.3.33 戦闘の節目の前後も連携 API で（`battles`）

戦闘の組み立て・始まり・1手・終わりに処理を挟む MOD は十本あまりあり、どれも同じ関数を自分でフックしていた（終わり方3つを4本が同じ並びで、始まりを7本が、1手を4本が）。
ゲームの更新で終わり方の名前が変わると、直す所が MOD の数だけある。
`instantale_modloader/battles.py` が1つだけフックし、MOD は前後の処理を渡す（仕組みは §3.3.21）。
戦闘の数（ダメージ・命中）は `combat`（§3.3.5）、戦闘の効果は `battle_effects`（§3.3.28）で、この連携 API は節目の前後だけを扱う。

```python
battles.on(owner, ctx, (battles.END,), after=fn)                    # 終わり方3つの後（call.kind で終わり方を見分ける）
battles.on(owner, ctx, (battles.END_NORMAL,), before=fn, after=fn, always=True)   # BattleEndManager だけ
battles.on(owner, ctx, (battles.START,), before=fn, after=fn)       # 敵が揃う前後
battles.on(owner, ctx, (battles.BUILD,), after=fn)                  # 組み立ての後（call.enemy_type）
battles.on(owner, ctx, (battles.ACTION,), before=fn, after=fn)      # 1手の前後
battles.off(owner, kinds=battles.KINDS)
```

| 種類 | フックする関数 | `call` に足す属性 |
|---|---|---|
| `BUILD` | `BattleStartManager.__init__` | `enemy_type` / `enemy_content`（引数。名前でも位置でも読む） |
| `START` | `BattleStartManager.start_battle` | |
| `ACTION` | `BattlePhaseManager.handle_battle_situation` | `character_key` / `character_side` / `battle_action` |
| `EFFECT` | `BattlePhaseManager.resolve_battle_effect` | 上の3つと `effect_to_enemies` |
| `END_NORMAL` | `BattleEndManager.end_phase` | `end_type`（`'won'` / `'escaped'`） |
| `END_FREE` | `BattleEndInFreeAction.end_phase` | `end_type`（ゲームが持たないので普通は None） |
| `END_COLOSSEUM` | `BattleEndInColosseum.end_phase` | `end_type` |

`END` は終わり方3つ（`battles.ENDS`）をまとめて指す名前で、登録すると3つに同じ前後の処理が載る。
来た回の終わり方は `call.kind`（`END_NORMAL` / `END_FREE` / `END_COLOSSEUM`）で見分ける。
どの種類にも `call.label`（フックした関数の名前。ログ用）が載る。

| 決まり | 理由 |
|---|---|
| `call.app` はマネージャの `app`（無ければ `ui.find_app()`）。`BUILD` だけは引数の `app` | `BUILD` の時点ではマネージャがまだ組み上がっていない。`BUILD` の `before` では引数を `call.enemy_type` / `call.enemy_content` から読む |
| `call.end_type` は `orig` の前に読み、`orig` が戻ったら（例外でも）読み直す | 組み立てのときに渡る値で、`orig` の中で変わりうる |
| 1本の MOD が同じ節目に別の機能で2つ載せるときは、持ち主の名前を分ける（`"<フォルダ名>:hunter"` など） | 登録は持ち主ごとに1つ |
| ラッパーは最初に登録した MOD の適用の位置に立てる（一番外側には立てない）。登録が無い世代ではフックしない | 1手の引数の `battle_action` をその場で書き換える `342_` は自分でフックしたまま外側に居て、書き換えた後の値を前の処理に見せる。外側に立てると、書き換えより前に前の処理が走る |
| ローダ自身の戦闘のラッパー（`guards` の強さ・`battle_effects` の効果・`abilities` の期限）は別 | 用途が別なので、それぞれが自分でフックする |
| `enter` / `leave` を受ける | `orig` の間だけ値を変える形のため（§3.3.21） |

窓口に載らない形（`orig` を止める・呼び直す・引数を書き換える）は、MOD が自分でフックする。
`EFFECT` の引数の `battle_action['vfx']` を書き換える `342_` がこれに当たる。
載っている MOD は 107 / 137 / 147 / 308 / 319 / 322 / 333 / 334 / 336 / 339 / 410。
検査は `test_window_c1.py`。

#### 3.3.34 店で売買を始める場面の前後も連携 API で（`shopping`）

売買を押したとき（`ShoppingStartManagerRemake.execute`）の前後に処理を挟む MOD は9本あり、どれも同じ関数を自分でフックしていた。
棚に雛形から品を並べる処理（`set_item_from_world_data`）も3本がフックし、`340_` の追加を `405_` の検品が見るかどうかがラッパーの重なり順で前後していた。
`instantale_modloader/shopping.py` が1つだけフックする。

```python
shopping.on(owner, ctx, (shopping.ENTER,), before=fn, after=fn, always=True, write=write)
shopping.on(owner, ctx, (shopping.LAY,), before=fn, after=fn, write=write)
```

| 種類 | フックする関数 | `call` に足す属性（どれも `orig` の前に読む。読めなければ None） |
|---|---|---|
| `ENTER` | `ShoppingStartManagerRemake.execute` | `facility`（いま居る施設。`ui.current_facility`） |
| `LAY` | `ShoppingStartManagerRemake.set_item_from_world_data` | `facility`・`owner`（引数の `shop_owner_instance`）・`tier`（引数の `next_tier`） |

`call.obj` はマネージャ、`call.app` はマネージャの `app`（無ければ `ui.find_app()`）。
種類ごとに別の登録になり、`call.memo` も種類ごとに別。
`enter` / `leave` は受けない。

| 決まり | 理由 |
|---|---|
| どちらもワーカースレッドで走る。画面に1行出すなら `screen.schedule` で積む | GAME.md §2.13.1 |
| 売買画面を開く前に済ませたいこと（検品・品揃えの生成）は `ENTER` の `before` に置く | `ENTER` の `orig` の中で売買画面が Clock へ積まれ、`execute` が戻る前に開きうる |
| `ENTER` の `after` で主の持ち物の辞書に触らない。触るなら `before`・`LAY`・`twin_windows.OPEN`（§3.3.39） | メインスレッドの値付けが辞書を回している最中と重なって落ちる |
| `ENTER` の `before` は待ってもよい（判定が届くまで待つなど） | `orig` も後の MOD もその間待つ |
| `LAY` は `ENTER` の `orig` の中から来る（初めて開いた店・`312_` の入れ替えの後）。来ない回もある | `before` で足した品は、全部の `after`（検品など）が見る |
| ラッパーは全 MOD の適用の後にローダが一番外側に立てる | `ENTER` を自分でフックする `331_` より外側に置き、注入の何回目でも並びを同じにする。`331_` が例外を握った回の前後の処理は、`call.error` 無しで `call.result` が None を見る |

窓口に載らない形は MOD が自分でフックする。
`orig` の例外を握って戻り値を変える `331_` の `ENTER`（自分の建物での売買）と、品を1つ作る処理（`generate_item_in_shopping`）を止める・もう1回呼ぶ `340_` / `405_` / `410_` がこれに当たる。
後者は書き換えの勝敗が `orig` の前後と重なり順で決まり、前後の処理に分けられない。
載っている MOD は 152 / 312 / 336 / 338 / 340 / 341 / 346 / 405 / 411。
検査は `test_window_c2.py`。

#### 3.3.35 宿泊の始まり・休養・終わりの前後も連携 API で（`stays`）

宿泊の前後に何かする MOD は、どれも同じ `execute` を自分でフックしていた。
`execute` には月数と部屋が来ない（押したボタンの文言だけ）ので、`__init__` もフックして自分の属性に控えていた（315 / 327）。
`instantale_modloader/stays.py` が1つだけフックし、月数と部屋をローダが控えて前後の処理へ渡す。

```python
stays.on(owner, ctx, (stays.START,), before=fn, after=fn, always=True, write=write)
stays.on(owner, ctx, (stays.REST,), before=fn)
```

| 種類 | フックする関数 | `call.months` / `call.quality` |
|---|---|---|
| `START` | `VacationStartManager.execute`（部屋を決めて宿泊を始める。連泊の「まだ宿泊する」も同じ） | `__init__(app, months, quality)` の値 |
| `REST` | `VacationRestManager.execute`（休養） | 同上 |
| `END` | `VacationEndManager.execute`（宿泊を終える） | どちらも None |

| 属性 | 中身 |
|---|---|
| `call.obj` | マネージャ |
| `call.app` | マネージャの `app`。無ければ `ui.find_app()` |
| `call.months` | ゲームに渡った月数（int）。読めなければ None。部屋選びが渡すのは常に 1（GAME.md §2.17） |
| `call.quality` | 部屋の種類（`'kennel'` / `'bunk'` / `'private_room'` / `'luxury_suite'` などの文字列）。読めなければ None |
| `call.choice_text` | `execute` の引数（押したボタンの文言）。読めなければ None |

| 決まり | 理由 |
|---|---|
| 月数と部屋は、`START` か `REST` に登録があるときだけ、ローダが `__init__` を読むだけのラッパーでマネージャに控える。控えが無いマネージャは、マネージャの `months` / `quality` 属性を読む | 1つの控えを全部の MOD で使う。ラッパーが立つ前に組まれたマネージャにも備える |
| 月数は文字列で来ても int にする（`stays.months_of`）。小数の文字列は読まない | ボタンの spec を通ると文字列で来うる（GAME.md §2.17） |
| `execute` の本体はワーカースレッドで走り、前後の処理もそのスレッドで呼ぶ | GAME.md §2.17 |
| ラッパーは最初に登録した MOD の適用の時に立てる（一番外側には立てない） | 自分の建物での宿泊で `orig` の例外を握って None を返す `330_` / `331_` の `START` は窓口に載らず自分でフックし、このラッパーの外側に載る（前の重なりと同じ） |
| `enter` / `leave` を受ける | §3.3.21 |

マネージャから月数と部屋を読む部品は `stays.terms_of(manager)`（`(月数, 部屋)`）。
載っている MOD は 137 / 315 / 327 / 330 / 331 / 410。
検査は `test_window_c4.py`。

#### 3.3.36 会話の節目の前後も連携 API で（`talks`）

会話の1手の後・「会話を終了する」・終了処理に、返事の記録・抽出の予約・仲間の台詞・控えの片付けを挟む MOD は8本あり、どれも同じ4つの関数を自分でフックしていた。
「終わると `in_conversation` が下りるので、相手は `orig` の前に読む」も各自に書いていた。
`instantale_modloader/talks.py` が1つだけフックし、相手を `orig` の前に読んで渡す。

```python
talks.on(owner, ctx, (talks.TURN, talks.TURN_IN_QUEST), after=fn)       # 1手の後（依頼中も）
talks.on(owner, ctx, (talks.FINISH,), before=fn, after=fn, always=True) # 終了処理の前後
```

| 種類 | フックする関数 | いつ |
|---|---|---|
| `TURN` | `ConversationPhaseManager.conversation_continued` | 1手入力した後の処理（ワーカースレッド）。`orig` の中で相手の返事が出る |
| `TURN_IN_QUEST` | `ConversationInQuestPhase.conversation_continued` | 依頼中の会話の同じ所 |
| `END` | `ConversationEndManager.execute` | 「会話を終了する」を押した直後。`orig` の中で `FINISH` を通る |
| `FINISH` | `ConversationEndManager.finish_conversation` | 会話の終了処理（要約・ライフログ。最大120秒の LLM を含む。GAME.md §2.5）。`orig` の中で `in_conversation` が下りる |

| 属性 | 中身 |
|---|---|
| `call.obj` | マネージャ |
| `call.app` | マネージャの `app`。無ければ `ui.find_app()` |
| `call.partner` | 話している相手の id（`app.in_conversation`）。`orig` の前に読む。空でない文字列のときだけ入り、ほかは None |
| `call.choice_text` | 引数の `choice_text`（`TURN` / `TURN_IN_QUEST` / `END`）。`FINISH` と、読めないときは None |

| 決まり | 理由 |
|---|---|
| ラッパーは最初に登録した MOD の適用の時に立てる（一番外側には立てない） | 処理の間だけスレッドごとのフラグを立てる `125_` は自分でフックし、先に適用されるのでこのラッパーの内側に載る（前の重なりと同じ） |
| `modnpc` の `on["conversation_start"]` / `["conversation_end"]`（§5.7）とは別物 | あちらは登録した相手ごとの1回の知らせで、フックする関数も違う（`ConversationStartManager.__init__` / `ConversationEndManager.resolve_conversation`）。`resolve_conversation` は `FINISH` の `orig` の中で走る |
| `ConversationEndManager` 自身が持つ相手（`__init__` の `in_conversation_id`）は読まない | 属性の名前を測っていない |
| `enter` / `leave` を受ける | §3.3.21 |

前後の処理の外で相手を読むときは `talks.partner_of(app)`（真偽値で来る経路に備え、文字列だけを id として扱う）。
載っている MOD は 300 / 301 / 311 / 402 / 403 / 404 / 902 / 910。
検査は `test_window_c4.py`。

#### 3.3.37 HUD を塗り直した後の処理も連携 API で（`hud`）

同じ形で写されていたラッパーが、2種類あった。

- 本文（`update_display_text`）・選択肢（`update_button_texts`）を塗り直した後に、自分の後始末を走らせるだけのもの: 10本
- 人物欄の開け閉め（`toggle_character_sheet_visibility`）の後に、飾りや照合を足すもの: 4本

`instantale_modloader/hud.py` が1つだけフックする。
MOD は `hud` という名前の変数を多く使うので、`from instantale_modloader import hud as hud_window` のように別名で import するとよい。

```python
hud_window.on(owner, ctx, (hud_window.TEXT, hud_window.BUTTONS), after=fn, write=write)   # 本文・選択肢を塗った後
hud_window.on(owner, ctx, (hud_window.SHEET,), after=fn, write=write)                    # 人物欄を開け閉めした後
hud_window.settle_text(hud, write=write)     # 次のフレームで本文の高さをゲーム自身の計算で決め直させる
```

| 種類 | フックする関数 | `call.value` |
|---|---|---|
| `TEXT` | `InstanTaleHUD.update_display_text(self, instance, value)` | 引数の `value`（本文。`orig` の前に読む） |
| `BUTTONS` | `InstanTaleHUD.update_button_texts(self, instance, value)` | 引数の `value`（選択肢の並び） |
| `SHEET` | `InstanTaleHUD.toggle_character_sheet_visibility` | None |

`call.obj` は HUD、`call.instance` は引数の `instance`（`SHEET` は None）、`call.app` は走っている app（`ui.find_app()`）。
`enter` / `leave` は受けない。

| 決まり | 理由 |
|---|---|
| ラッパーは最初に登録した MOD の適用の時に立てる（一番外側には立てない） | `118_` は打ち切りの最中に `orig` を呼ばずに返すラッパーを自分で持ち、その内側の後始末も止めている。一番外側に立てると、内側だった後始末（`112_` の行間）が打ち切りの最中も1文字ごとに走る |
| 登録が無ければ引数も app も読まずに `orig` を呼ぶ | 本文の塗り直しは1文字ごとに来る |

`settle_text(hud, write=None)` は「次のフレームで `update_label_height` を1回呼ぶ」予約で、`112_` / `113_` / `117_` が各自に写していた。
行間・折り返し幅・本文を変えた後に呼ぶ。
本文は1文字ずつ伸びるので、その場で呼ぶと1文字ごとに仕事が増える。
同じ HUD への予約がまだ走っていなければ、どの MOD からの予約でも1つにまとめる（予約したら True、まとめたら False）。
予約が走らないまま1秒（`hud.SETTLE_STALE_SECONDS`）を過ぎたら積み直す。
`texture_update()` は呼ばない（呼ぶと1文字ごとにラベルを作り直す。§6.2・GAME.md §2.3）。
Kivy が無い（ゲームの外の検査）ときはその場で呼ぶ。

窓口に載らない形は MOD が自分でフックする（`118_` の打ち切り）。
載っている MOD は 112 / 113 / 114 / 116 / 117 / 121 / 122 / 317 / 335 / 346。
検査は `test_window_c6.py`。

#### 3.3.38 能力値の欄の書き換えも連携 API で（`status_text`）

画面左の能力値の欄は改行で区切った1本の文字列で、ゲームが `InstanTaleHUD.update_status_texts(self, instance, value)` に渡して塗る（GAME.md §2.29）。
通貨の単位（130）・装備の合算の値（333）・日付の行（345）の3本が同じ関数を自分でフックして `value` を差し替え合い、重なりの順を `mod.json` の `before` / `after` で決めていた。
`instantale_modloader/status_text.py` が1つだけフックし、MOD は文字列を受けて返す関数だけを渡す。
順は `order` で決める。

```python
status_text.on(owner, ctx, fn, order=0, after=None, write=write)    # apply() の中で
fn(text, app) -> None    # そのまま（次の MOD へ）
             -> str      # この文字列に差し替える（次の MOD はこの文字列を見る）
after(call)              # 塗った後（orig が返った後）
status_text.repaint(app)     # 今の status_texts で塗り直す（書き換えを全部通す）
status_text.off(owner)
```

| `after` の `call` | 中身 |
|---|---|
| `call.obj` | HUD |
| `call.app` | 走っている app |
| `call.value` | ゲームが渡した元の文字列 |
| `call.text` | 全部の `fn` を通して `orig` へ渡した文字列 |
| `call.status_label` | 欄のラベル（HUD の `status_label`）。読めなければ None |
| `call.result` | `orig` の戻り値 |

| 決まり | 理由 |
|---|---|
| `fn` は `order` の小さい順。同じ `order` なら登録の新しい順。`after` はその逆の順 | 同じ `order` の並びは、前に各 MOD が自分でフックしていたときの外側からの順と同じ |
| `fn` は `value` を差し替えてよい唯一の口で、§3.3.31 の `text_filters` と同じ `fn(text, app)` の形 | 書き換えを窓口の1か所で順に当てる |
| `fn` と `after` の例外は捕捉して記録し、その MOD は何もしなかったものとして続ける | 1本の不具合で欄が塗られなくならない |
| 文字列でない `value`（組み上がる前の呼び出しなど）も `fn` に渡る | `fn` の側で見る |
| `orig` の後もラベルに元の文字列が残っていたら、書き換えた文字列をラベルへ直に入れる（ラベルが元の文字列と同じときだけ） | `value` を使わないビルドへの備え（130 と 345 が各自に持っていた） |
| ラッパーは最初に登録した MOD の適用の時に立てる（`hud` と同じ） | |
| 書き換えの答えだけが変わったとき（装備を替えた・日数が進んだ）は `repaint(app)` を呼ぶ | `status_texts` は中身が変わったときしか `update_status_texts` を呼ばない（GAME.md §2.13） |

`repaint` は HUD・文字列・関数のどれかが読めなければ何もしない（塗り直したら True）。
載っている MOD は 130 / 333 / 345。
検査は `test_window_c6.py`。

#### 3.3.39 持ち物を2列で並べる画面の前後も連携 API で（`twin_windows`）

2列の画面は店の売買のほかに、MOD が同じ関数で開く受け渡し（402）・保管庫（330）・盗品の買取（336）がある。
開く前に持ち物を整える MOD、品が動いたら控えを揃える MOD、閉じたら後始末する MOD が、それぞれ同じ関数を自分でフックしていた。
閉じる経路は、ボタンの `close_shopping_window_process` と、外側を押したときの `turnoff_window_visibility` の2つ（GAME.md §2.13.1.3）。
外側を押した方は、次のフレームで画面が消えたかを見る。この手順も3本が別々に写していた。
`instantale_modloader/twin_windows.py` が1つだけフックする。

```python
twin_windows.on(owner, ctx, (twin_windows.OPEN,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.SHOWN,), after=fn, write=write)   # 画面が初めて描かれる直前
twin_windows.on(owner, ctx, (twin_windows.MOVE,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.CLOSE, twin_windows.HIDDEN), after=fn, write=write)   # ボタンでも外側でも閉じた後
twin_windows.is_open(app, popup=False)      # 2列の画面が見えているか
```

| 種類 | フックする関数 | `call.obj` | `call.app` | `call` に足す属性（どれも `orig` の前に読む。読めなければ None） |
|---|---|---|---|---|
| `OPEN` | `InstantaleApp.toggle_twin_inventory_window` | app | app | `left` / `right`（左右の持ち主）・`label_text`（左の見出し）・`situation`（場面名。店は `"shop"`） |
| `SHOWN` | （`OPEN` のラッパーが待ち受ける） | HUD | app | `OPEN` と同じ |
| `MOVE` | `InventoryItem.change_inventory` | 品の部品 | `ui.find_app()` | `widget`（= `call.obj`）・`item`（部品の中の品）・`old_inventory`（動かす前の `self.inventory`）・`new_inventory`（引数） |
| `CLOSE` | `InstantaleApp.close_shopping_window_process` | app | app | |
| `BACKDROP` | `InstanTaleHUD.turnoff_window_visibility` | HUD | `ui.find_app()` | `target`（2つ目の引数。消す画面の表示の辞書）・`twin`（`target` が2列の画面の辞書か） |
| `HIDDEN` | （`BACKDROP` のラッパーが次のフレームで呼ぶ） | HUD | `ui.find_app()` | `BACKDROP` と同じ |

`enter` / `leave` は受けない。

| 決まり | 理由 |
|---|---|
| `OPEN` の引数は位置でもキーワードでも来る。読むのは `frames.arg` で、渡し方はそのまま `orig` へ渡す | 店を開くゲームの lambda はキーワードで渡す（VERIFICATION.md §3.76） |
| 2列の画面に自分の画面を重ねる MOD は、`SHOWN` の `after` で開く。`OPEN` の `orig` の前から表示の辞書（`hud.visible_twin_inventory_data`）の変化を待ち受け、`TorF` が立ったら、描かれる直前（`Clock.schedule_once(fn, -1)`）に1回来る | `OPEN` の `after` では画面がもう見えているとは限らない（`orig` を握る 405 の回は数秒先）。次のフレームから見直す形では、ゲームの画面だけの絵が先に描かれてちらつく |
| `SHOWN` は、品が並び終えているかを約束しない。HUD を引けない・待ち受けられないときは来ない | 開き損ねると困る MOD は、`is_open` を自分でも見直す |
| 品の受け渡しを揃える MOD は、`MOVE` の `after` で `call.old_inventory` と `call.new_inventory` を比べる | `orig` が `self.inventory` を移動先へ書き換えるので、動かす前は `orig` の前でないと読めない |
| `HIDDEN` は外側を押して閉じたことの合図。`BACKDROP` の `orig` が返った次のフレームで、2列の画面（`hud.visible_twin_inventory_data['TorF']`）が消えていれば1回来る。`orig` が無いので `after` で受ける | 消してすぐは表示の辞書がまだ書き換わっていない。外側を押すと `close_shopping_window_process` は通らず、HUD の後始末も注入より前に作られた HUD では MOD のラッパーを通らない。閉じたことを拾えるのはこの経路だけ（GAME.md §2.13.1.3） |
| `HIDDEN` は、消したのが別の画面でも2列の画面が見えていなければ来る。app が引けなければ来ない | 見分けは `call.twin` で |
| 閉じたことを1回にまとめない。両方の経路を拾う MOD は `CLOSE` と `HIDDEN` の両方に登録する | ボタンで閉じたときに `orig` の前で後始末する MOD（330）と後でする MOD（107 / 402 / 405）があり、まとめると時機が変わる |
| ラッパーは最初に登録した MOD の適用の位置に立てる（一番外側には立てない） | `OPEN` を自分でフックする `405_` は適用順で利用する MOD より先なので、このラッパーの内側に残り、前後の処理の時機が前と同じになる。外側に立てると計測 MOD の直のラッパーより外側になり、計測が見る値が変わる |

`is_open(app, popup=True)` は、ゲームの開いている印（`app.is_popup_window_opened`）が立っているときも True を返す。
印は HUD の後始末が下ろすので、画面が消えても後始末の前は立っている。

窓口に載らない形は MOD が自分でフックする。
`OPEN` の `orig` を握り、検品が済んでから同じ引数で `orig` を呼び直す `405_` がこれに当たる（戻り値と `orig` の時機を変える）。
2列の画面と違う関数（`InstanTaleHUD.toggle_twin_inventory_visibility`（333）・`InstantaleApp.on_close_window`（336））も窓口の外。
品が画面に出る前に1品ずつ受けるなら `items.on_sight`（§3.3.40）で、2列の画面の分はこの連携 API の `OPEN` に載る。
載っている MOD は 107 / 152 / 312 / 330 / 333 / 336 / 402 / 405 / 930。
検査は `test_window_c8.py`。

#### 3.3.40 品が生まれた・画面に出た場面も連携 API で（`items`）

品を作るゲームの入口（生成の3入口・`Item.__init__`・クラフトの置き場・マスターAIの品の生成）と、品が画面に出る所（所持品の画面・説明欄）を、8本の MOD がそれぞれ自分でフックしていた。
`instantale_modloader/items.py` が1つだけフックし、MOD は品ごとの処理を渡す。
同じモジュールに持ち物の読み書きの部品（`to_dict` / `to_records` / `make_loose` など）もある。

```python
items.on_made(ctx, fn, owner=owner, sources=None, write=write)   # 品が生まれたら1品ずつ
items.on_sight(ctx, fn, owner=owner, wheres=None, write=write)   # 品が画面に出る前に1品ずつ
items.on(owner, ctx, (items.DETAIL,), before=fn, after=fn)       # 入口そのものの前後（§3.3.21 の形）
fn(call)    # call.item / call.source（on_made）・call.where / call.holder（on_sight）・call.entry …
items.off_made(owner) / items.off_sight(owner) / items.off(owner)
```

`on_made` / `on_sight` は `owner` を省くと `ctx.mod_name`（`apply()` の中でだけ読める）。
`sources` / `wheres` で受ける出どころ・画面を絞る（None は全部。知らない語は `ValueError`）。

| `call.source`（`on_made`） | いつ | 渡る品 |
|---|---|---|
| `generated` / `generated/dict` / `generated/ready_made` | 生成の3入口の `orig` の後 | 入口の間に組まれた品と、戻り値・持ち物の鍵から引いた品。入れ子なら一番外の入口を抜けたときに1回。出どころは品が組まれた一番内側の入口 |
| `crafted` | `InstanTaleHUD.place_crafted_item` の `orig` の前 | 引数の品（生成の入口を通らない版に備える。入口も通れば2回来る） |
| `named` | 入口の外の `Item.__init__` の後 | 直前の `master_ai_item_generate` が返した名前（新しい20件）と同じ名前の品 |

| `call.where`（`on_sight`） | いつ | `call.holder` |
|---|---|---|
| `window/left` / `window/right` | 2列の画面（`twin_windows.OPEN`）を開く前。左の品を全部、次に右 | 左右の持ち主 |
| `window/center` | 所持品の画面（`toggle_center_inventory_window`）を開く前 | 主人公 |
| `detail` | 説明欄（`ItemDetailBox.update_content`）を描く前 | None |

`on_made` の `call.obtainer` は入口の引数の持ち主（`crafted` は None、`named` は `Item.__init__` の引数）、`call.entry` は入口の呼び出し（`gates.Call`）。
セーブからの組み直しで品を作り直す `generated/dict` を受けたくない MOD（新しい品にだけ抽選する 410 / 411）は、受ける出どころだけを渡す。
既にセーブに在る品は生成の入口を通らないので、画面に出た時点で直す MOD（134 / 409）は `on_sight` を使う。

`items.on` は入口そのものの前後で、品に触らない後始末（説明欄の大きさ・クラフトの画面の並べ直し）、`Item.__init__` のすべての呼び出し、`orig` の間だけ値を変える形（`enter` / `leave`）に使う。

| 種類 | フックする関数 | `call.obj` | `call.app` | `call` に足す属性（`orig` の前に読む） |
|---|---|---|---|---|
| `FROM_ITEM_DATA` / `FROM_DICT` / `FROM_READY_MADE` | `InstantaleApp.generate_item_from_item_data` / `generate_item_from_dict` / `generate_item_from_ready_made_data` | app | app | `source`・`obtainer`。`after` では `made`（`[(品, 出どころ)]`。入れ子の内側の入口では空） |
| `BUILD` | `Item.__init__` | 組んでいる品 | None | `item`（= `call.obj`）・`obtainer`。`after` では `named`（名付けた品なら True） |
| `PLACE_CRAFTED` | `InstanTaleHUD.place_crafted_item` | HUD | HUD の `app` か走っている app | `item`（引数の品。部品なら中の品）・`raw_item` |
| `MASTER_ITEM` | `master_ai_item_generate`（関数） | None | None | `after` では `name` / `item_type`（返った品の名前と種別） |
| `CENTER` | `InstantaleApp.toggle_center_inventory_window` | app | app | `holder`（主人公） |
| `DETAIL` | `ItemDetailBox.update_content` | 説明欄 | 走っている app | `item`（部品なら中の品）・`raw_item`（引数のまま） |

| 決まり | 理由 |
|---|---|
| 品ごとの呼び出しは、登録ごとに品を全部渡してから次の登録へ移る。`on_made` は登録の古い順（`after` の順）、`crafted` と `on_sight` は新しい順（`before` の順） | 各 MOD が自分でフックしていたときと同じ |
| 1品の処理が例外を送出しても、残りの品とほかの登録・`orig` は止めない（記録して `write` に WARN） | 1本の不具合で品の生成を巻き込まない |
| 前後の処理は引数も戻り値も変えない。品の中身を直すのは構わない | 品はゲームの持ち物そのもの |
| ラッパーは全 MOD の適用の後にローダが一番外側に立てる | 値段の共通フック（`prices`。§5.9）は同じ対象を自分でフックしていて、適用順で前後に分かれる MOD（410 は内側、134 / 405 / 409 / 411 は外側）の書く時点が前と同じになるのは外側 |
| どれかの種類に登録があるときだけフックし、そのときは8つを全部フックする | `Item.__init__` はセーブの読み込みで品の数だけ通る。品の控えは入口と `Item.__init__` の組で働く |
| 2列の画面は `twin_windows.OPEN` の窓口に `<持ち主>:sight` の名で載る | 同じ関数を2つのラッパーでフックしない |

品の見分けの部品も同じモジュールにある。

| 部品 | 中身 |
|---|---|
| `items.unwrap(item)` | 画面の部品（所持品の欄の `InventoryItem`）が来たら中の品（`item_instance`）を返す。部品でなければそのまま |
| `items.RARITIES` | 品のレア度の6段（`common` / `rare` / `magical` / `epic` / `legendary` / `mythic`。低い順。GAME.md §2.13.2） |
| `items.ITEM_TYPES` | `generate_item_from_item_data` に渡す `item_type` → `item_sub_type` の並びの語彙（ゲームの品揃えの生成のスキーマと同じ組）。LLM に品を書かせる MOD はここから選ばせる（`312_` / `349_`）。品の `item_detail` を渡すと画像の埋め込みが見つからずに落ちる（VERIFICATION.md §3.76） |
| `items.rarity_rank(value)` | レア度の段の番号（`common` が 0、`mythic` が 5）。`value` は文字列か、`rarity` を持つもの（セーブの形の辞書・`Item`・画面の部品）。知らない語・読めなければ 0。照合は完全一致で、大文字小文字や前後の空白は均さない |
| `items.shown_image(src)` | 品の `image_src` から、画面に見せる絵のパス。ゲームの所持品の部品（`InventoryItem`）で描かない自前の画面が、所持品と同じ絵を出すために通す（350 / 351 / 352）。誰も置いていない・答えが None・答えが例外を送出したときは渡されたまま |
| `items.declare_shown_image(owner, fn)` | 見せる絵を変える側が `fn(src)`（パスか None）を置く。持ち主ごとに1つで、何人も置けば置いた順に前の答えを次へ渡す。128 が、所持品の部品の包みと同じ変換（外した絵の付け替えと描き直し）を置く。品の `image_src` は素の絵のパスのままセーブに残すので、描き直しは描く部品に渡すパスでしか差し替えられない。切った MOD のぶんは `durations.forget` の片付けで外れる |

窓口に載らない形は MOD が自分でフックする。
品を1つ作る処理（`generate_item_in_shopping`）を止める・もう1回呼ぶ形（340 / 405 / 410）と、説明欄の測り方の層（109 / 410 の `DETAIL`。§3.3.21）がこれに当たる。
載っている MOD は 124 / 128 / 134 / 152 / 405 / 409 / 410 / 411。
検査は `test_window_c7.py`。

##### 品の属性の鍵（`attr_names` / `attr_key` / `attr_get` / `attr_set` / `attr_spelling` / `attr_is`）

ゲームは品の `attributes` の鍵を世界の言語で書く。
英語の世界では `Attack` / `Defense` / `Buy Price` / `Sell Price` / `Heal` / `Fatigue` / `Skill` で、日本語の鍵は無い。
綴りはゲームの訳の表（`scripts.languages:tr`。GAME.md §2.29）の原文の訳と同じなので、`i18n.game(原文)`（§5.17）で引ける。
MOD とローダは原文（`攻撃力` など）を渡し、品が持っている綴りで読み書きする。

```python
items.attr_names("買価")                    # ("買価", "Buy Price", "buy price", "Buy price")（英語の画面）
key = items.attr_key(attributes, "買価")      # 品に在る綴り。無ければ None
value = items.attr_get(attributes, "攻撃力", 0)
written = items.attr_set(attributes, "攻撃力", 12)   # 書いた綴り
spelling = items.attr_spelling(attributes, "回復")  # attr_set が書く綴り（辞書には書かない）
items.attr_is("Heal", "回復")                        # その鍵が原文の鍵の綴りか
```

| 口 | 引数 | 戻り値 |
|---|---|---|
| `items.attr_names(name)` | 原文の鍵 | 綴りの組 `(原文, ゲームの訳, items.ATTR_SPELLINGS の綴り…)`。同じ綴りは1つにする。文字列でなければ `(name,)` |
| `items.attr_key(attributes, name)` | 品の `attributes` の辞書と原文の鍵 | 辞書に在る綴り。無い・辞書でなければ None |
| `items.attr_get(attributes, name, default=None)` | 同上 | 値。鍵が無い・辞書でなければ `default` |
| `items.attr_set(attributes, name, value)` | 同上と書く値 | 書いた綴り。辞書でなければ書かずに None |
| `items.attr_spelling(attributes, name)` | 品の `attributes` の辞書と原文の鍵 | `attr_set` が書くときの綴り（在ればその綴り、無ければ下の決まりで選んだ綴り）。辞書には書かない。辞書でなければ None |
| `items.attr_is(key, name)` | 品の辞書の鍵1つと原文の鍵 | その鍵が原文の鍵の綴りの1つなら真（`attr_key({key: None}, name) is not None` と同じ答え）。ハッシュできない値は偽 |

| 決まり | 理由 |
|---|---|
| `attr_key` は原文 → `attr_names` の並び（完全一致）→ 大文字小文字と前後の空白を均した一致の順に探す。均した一致は辞書の並び順で最初の鍵 | 原文が在ればほかを見ないので、日本語の鍵の品では今までの `name in attributes` と同じ答えになる。MOD が書いてきた `Buy price` のような綴りを別の鍵として扱わない |
| `attr_set` は在る綴りへ書き、綴りは直さない | 綴りを直すと、同じ鍵を読んでいるほかの MOD とゲームの読み方が変わる |
| 鍵が無い品への `attr_set` は、辞書に在るほかの既知の鍵の書き方に合わせる。原文なら原文、ゲームの訳なら `i18n.game(name)`、`ATTR_SPELLINGS` の綴りならその先頭。決まらなければ `i18n.game(name)` | 英語の品に日本語の鍵を足すと、ゲームはその鍵を読まない。日本語の世界では原文に書く |
| 並びを組み直してから書く MOD（134 / 409 / 410）は、綴りだけを `attr_spelling` で先に引く | 前は写しの辞書へ `attr_set` で書かせて綴りを得ていた |
| 訳が原文と同じ綴りの鍵は書き方の決め手にしない | 繁体字の `回復` のように、言語によっては訳が原文と同じになる |
| ゲームの訳は呼ぶたびに今の言語で引く（`i18n.override` は効かない） | 世界は言語ごとに分かれ、画面の言語の世界しか開けない（GAME.md §2.12.3） |
| `ATTR_SPELLINGS` に、ゲームの訳のほかに受ける綴りを置く（英語の綴り、同梱の英語の既製品の `recovery` / `fatigue burden`、134 が書く `stamina` / `HP change` / `stamina change` / `ailments`） | 画面の言語と品の言語が食い違ったときと、ゲームの外（`scripts.languages` が無い）でも英語の鍵の品を読む |

値段の共通フック（§5.9）と `equipment.loan_value`（§3.3.6 の貸し）はこの口で鍵を探す。
公開の定数（`prices.BUY` / `prices.SELL` / `prices.ITEM_PRICE_KEYS`、`equipment.GAME_KEYS`）の値は原文のままで、品の鍵として読むときにこの口へ渡す。
検査は `test_item_attr_keys.py` と `test_prices.py` の「品の言語の鍵」。

#### 3.3.41 MOD が起こす会話の第一声も連携 API で（`arrivals.opening`）

到着で話しかける MOD（300 / 339 / 911）は、会話を始める直前にフラグを置き、`conversation_starter` を各自でフックしていた。
フックの中で、`messages` の最後の1件を「NPC の方から声をかけた」に差し替えていた。
相手の確かめ方が名前・id・確かめない、の3通りに割れていて、確かめない写しは別の相手の第一声を書き替えた。
予約と差し替えは `instantale_modloader/arrivals.py` が持つ。
差し替えは引数を書き換えるので、§3.3.21 の前後の処理ではなく専用の口にしてある。
同じ到着で誰が話しかけるかを決めるのは §3.3.7 の `offer` / `winner`。

```python
arrivals.install_opening(ctx, write)          # apply() の中で
arrivals.opening(app, owner, npc_id, text_or_fn, ttl=60.0, keep_rest=False,
                 done=None, dropped=None, write=write)   # process_choice(ConversationStartManager, ...) の直前
arrivals.cancel_opening(owner)                # 会話を始められなかった
```

| 引数 | 中身 |
|---|---|
| `npc_id` | 会話の相手の id。次の `conversation_starter` の `character_instance.id` と同じときだけ差し替える |
| `text_or_fn` | 差し替える文。関数なら差し替えの時に `fn(call)` を呼び、返した文を使う（None・空なら差し替えない）。`call.content` は元の文、`call.lang` は包んだ `conversation_starter` のモジュールの言語（`llm.Request.lang` と同じ決め方） |
| `ttl` | 予約の寿命（秒）。過ぎた予約は捨てる |
| `keep_rest` | 真なら元の文の1行目だけを替え、2行目以降を残す（`300_` の形）。既定は文をまるごと替える |
| `done` | 差し替えた会話の `orig` が返った後に `done(call)`（`call.result` に戻り値、`call.text` に差し替えた文） |
| `dropped` | 予約を使わずに捨てたときに `dropped(call)`（`call.reason` は `arrivals.DROP_STALE` / `DROP_PARTNER` / `DROP_REPLACED` / `DROP_MESSAGES`、`call.partner` は会話の相手の id） |
| `write` | 差し替えと捨てた理由を書く先（MOD のログ） |

| 決まり | 理由 |
|---|---|
| 予約は次に来た `conversation_starter` で、使っても使わなくても全部片付く | 始まらなかった会話の予約が残ると、後で別の相手や同じ相手との普通の会話を書き替える |
| 相手は id で確かめる。相手違い・相手の id が読めない・期限切れの予約は捨てる。同じ相手の予約が2つあれば新しい方 | 名前で比べると同名の別人を通す |
| 差し替えるのは `messages` の写しの最後の1件の `content`。ゲームが持つ会話履歴には触らない | ゲームの list を書き換えると履歴に残る |
| 同じ持ち主の予約は差し替える。`cancel_opening` は `dropped` を呼ばない | 予約は持ち主ごとに1つ |
| ラッパーは全 MOD の適用の後にローダが一番外側に1つ立てる | `modnpc` の prompt の口や、ほかの MOD が同じ `messages[-1]` に足す文は、差し替えた後に足される（適用順に依らない） |
| ラッパーが立っていないときに予約すると WARN を出す（予約はする） | 予約する MOD は `apply()` の中で `install_opening` を呼んでおく |
| ラッパーは言語別のプロンプトのモジュール（英語表示の `scripts.llm.english.llm_manager:conversation_starter`）にも同じものを立てる（`llm.language_targets`。§5.3）。`install_opening` の戻り値は前と同じ `[OPENING_TARGET]` で、言語別に立てた対象は `arrivals.opening_language_targets()` で引く | 英語表示では英語の `conversation_starter` が呼ばれ、日本語用のものは呼ばれない（GAME.md §2.12.3） |

英語の `conversation_starter` の最後の1件（user）は `<Action: Talk>` の1行で、日本語の `<行動: 話しかける>` の1行と同じ形だった（2026-12-07 の英語表示の実機で採ったリクエスト1件）。
`keep_rest` は最後の1件を改行で分けて1行目だけを替えるので、言語によらず同じに働く。
差し替える文の言語は予約する MOD が決める（文を関数で渡せば `call.lang`、文字列で予約するなら `llm.prompt_language()`）。
英語のラッパーを立てたので、日本語の文で予約する MOD は、英語表示で日本語の文を英語の会話に入れる。

載っている MOD は 300 / 339 / 911。
検査は `test_window_c5.py` と `test_llm_languages.py`（英語の `conversation_starter`）。

#### 3.3.42 LLM へのリクエストの書き換えも連携 API で（`llm.on_request`）

`llm.wrap_outgoing`（§5.3）は本文の文字列だけを渡し、リクエストの名前（`manager_name`）と返却型を渡さない。
リクエストの名前で選んで messages の1件に文を足す・返却型に欄を足す MOD は、送信関数を各自でフックし、引数の読み方と名前での振り分けを写していた。
`instantale_modloader/llm.py` が送信関数（`llm.MANAGER_SEND_TARGETS`）を1か所だけフックし、MOD は登録する。

```python
def add_rule(req):                                   # 送る前。req は llm.Request
    return llm.edit_turn(req.message, lambda text: text.rstrip() + "\n\n" + RULE)

llm.on_request(OWNER, ctx, add_rule, managers=("referee_attack",),
               targets=llm.send_targets("llm_manager_battle"), after=fn2, write=write)
llm.off_request(OWNER)
```

| 引数 | 中身 |
|---|---|
| `fn(req)` | 送る前。新しい messages の並びを返す（か `req.message` に入れる）と、それを送る。返却型は `req.structure` に入れる。None を返せばそのまま |
| `managers` | 当てるリクエストの名前。None（全部）・名前1つ・名前の集まり・`fn(manager_name) -> bool` |
| `targets` | 当てる送信関数（`send_targets(...)` で選ぶ）。None なら全部。日本語用の名前は部品の名前として扱い、言語別のモジュールの同じ部品にも当たる。`LANGUAGE_SEND_TARGETS` の名前ならその言語だけ（§5.3「言語別のプロンプトのモジュール」） |
| `after(req)` | `orig` が返った後（例外のときは来ない）。`req.result` が答え。戻り値は変えられない（答えの中身を読む・その場で直すまで） |
| `write` | MOD のログ関数。`fn` / `after` が例外を送出したときの WARN を書く |
| `late` | True なら、`late` でない登録の `fn` を全部呼んだ後の段で呼ぶ（1.24.0。§5.18「書き換えの段の並び」） |

| `req`（`llm.Request`） | 中身 |
|---|---|
| `manager_name` | リクエストの名前（送信関数の1つ目の引数）。文字列でなければ None |
| `message` | 送る messages。前の MOD が書き換えた並びを次の MOD が見る |
| `structure` | 返却型（`send_request` の3つ目の引数）。`ns` のリクエストでは None で、入れると WARN を出して戻す |
| `ns` | `send_request_with_no_structure` か |
| `target` | フックした送信関数（`MANAGER_SEND_TARGETS` か `LANGUAGE_SEND_TARGETS` の1つ） |
| `provider` | 送信関数の持ち主から採ったプロバイダ名 |
| `result` | `orig` の戻り値（`after` から読む） |
| `memo` | 前と後で値を受け渡す辞書（鍵は持ち主の名前にする） |
| `app` | 走っている app（読んだ時に引く） |
| `lang` | この送信のプロンプトの本文の言語コード。ふだんは `send_lang` と同じ。`borrowed` のときは `ja`。足す文と探す目印はこの言語で選ぶ |
| `send_lang` | 送り口の言語コード（`target` のモジュールで決まる。日本語用は `ja`、`scripts.llm.english` は `en`）。出力の言語の指示はこの言語で決める |
| `borrowed` | `lend_senders` の囲みの中で、日本語用の関数が言語別の送り口から送った頼みなら真（本文は日本語。下の節） |
| `part` | 部品の名前（`target` の日本語用の名前。`targets=` で選ぶときの名前） |

| 決まり | 理由 |
|---|---|
| `fn` は登録の新しい順、`after` は古い順。`late` の登録の `fn` は、`late` でない登録の後に新しい順 | MOD が自分で送信関数をフックしていたときの重なりと同じ（§3.3.21）。`late` は前に `wrap_outgoing`（送信関数の内側）で書き換えていた MOD の移り先 |
| `orig` を呼んでいる間は `llm.current_request()` がその `req` を返す（1.24.0） | 送信関数の内側の `wrap_outgoing` の書き換えが、今の頼みの言語と名前を読める（§5.3） |
| ラッパーは全 MOD の適用の後にローダが一番外側に立てる。送信関数は後から作られ、ゲームが作り直すので、当て方は `watch_aliases` に任せる | 作り直しの後は登録の順にフックし直すので、後に立てたこのラッパーが外側のまま |
| 1回のリクエストに1度だけ当てる。同じスレッドで送信関数の中からもう一度送信関数が呼ばれたら素通し | 送信関数は言語のラッパーと別名で入れ子に通ることがある。送り直す MOD の2回目にも、外で書き換えた引数がそのまま渡る |
| `fn` / `after` の例外は捕捉して記録し、その MOD は何もしなかったことにして続ける（`fn` が入れた値も戻す） | 1本の不具合でリクエストごと落とさない |
| messages は list、返却型は型（`type`）だけを受ける。違う値は WARN を出して戻す | ゲームの送信関数に渡ると、リクエストの最中に落ちる |
| 引数は来た側（位置かキーワード）に合わせて差し替える（`frames.replace_arg`） | 呼び手の渡し方を決め打ちしない |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら呼ばない | §3.3.21 と同じ |
| ローカル実行でも当てる。クラウドだけに当てる MOD は `fn` の中で `llm.is_local_runtime()` を見る | 前に自分でフックしていた MOD は、どれもローカルでも書き換えていた |
| 言語別のモジュールの送信関数にも当てる。日本語の文を足す・探す MOD は `req.lang` を見て、その言語の文を用意する | 英語表示では日本語用の送信関数が使われない（GAME.md §2.12.3）。足す文と探す文の言語は MOD が決める |

`llm.send_targets(*modules, ns=None)` は `MANAGER_SEND_TARGETS` のうち、部品と構造の有無で選んだ送信関数のタプルを返す。
`modules` は部品のモジュール名の末尾（`llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create`）で、省けば全部。
`ns` は None なら両方、True なら `send_request_with_no_structure` だけ、False なら `send_request` だけ。
知らない部品の名前は `ValueError`。
MOD が送信関数の文字列を自分で書かずに済む。

##### 書き換えの部品（`llm.edit_turn` / `llm.extend_structure`）

`llm.edit_turn(message, edit, *, role="system", last=False, unless=None)` は、messages の1件の本文を `edit` で書き換えた写しを返す（書き換えなければ None）。

```python
llm.edit_turn(message, rule)                                                     # 先頭の system の末尾に足す
llm.edit_turn(message, lambda text: text + NOTE, role="user", last=True, unless=MARK)   # 最後の user に1度だけ足す
```

| 引数 | 中身 |
|---|---|
| `edit(content)` | 本文（str）を受けて、新しい本文か None を返す。None ならその発言は飛ばして次の候補を試す |
| `role` | 対象の発言の role。None なら role を問わない |
| `last` | 真なら後ろから探す |
| `unless` | この文字列がどれかの発言の本文に入っていたら何もしない（二重に足さない印） |

| 決まり | 理由 |
|---|---|
| `edit` が新しい本文を返した最初の発言（`last` なら最後の発言）だけを差し替える | 「決まった行の直後に差し込み、その行が無ければ次の発言を見る」形は、行が無いときに `edit` が None を返せば書ける |
| `message` が list でない・対象の発言が無い・`edit` が全部 None を返した・返した本文が元と同じ・`unless` の印がもう入っている、のどれかなら None | 書き換えなかったことを呼ぶ側が見分けられる |
| `edit` が str と None 以外を返したら `TypeError` | 呼ぶ側の書き間違い |
| ゲームが持つ list と dict は書き換えない（list を浅く写し、差し替える1件だけ dict を写す） | ゲームは同じ list を使い回すことがあり、書き換えると頼むたびに文が積み上がる |

`llm.extend_structure(structure, fields, *, replace=False, name=None)` は、返却型に欄を足した子の型（`__base__=structure`）を返す（足せなければ None）。

```python
child = llm.extend_structure(structure, {"expression": (str, Field(..., description="..."))})
```

| 引数 | 中身 |
|---|---|
| `fields` | `{"欄の名前": 型}` か `{"欄の名前": (型, 既定値か Field)}`。型だけなら必須 |
| `replace` | 偽（既定）なら、元の型に既にある欄の名前が来たら None。真なら上書きする（元の説明・既定値を引き継ぐかは呼ぶ側が Field で決める） |
| `name` | 子の型の名前。省けば元の型と同じ名前（スキーマ文に出る名前を変えない） |

| 決まり | 理由 |
|---|---|
| 子の型は元の型の子 | ゲームは足した欄を無視してそのまま読める。足した欄はスキーマ文と grammar の両方に出る |
| 同じ型に同じ `fields`（`repr` で比べる）なら、前に作った子の型を返す。控えは直近 64 組（`llm.EXTENDED_LIMIT`） | 返却型を頼むたびに作り直す送信関数（戦闘の審判）があり、型ごとに持ち続けると溜まる。数で止めれば、定数の型は使い回し、作り直される型は古い順に落ちる |
| 元の型が pydantic の型でない・`create_model` が引けない・作るのに失敗したら None（失敗はローダのログに残す） | |

答えから足した欄を抜いて元の型に戻す関数は `talk_summary.restore(raw, structure, added)`（`talk_summary` の使い方は §3.3.16）。

窓口に載らない形は MOD が自分でフックする。
`orig` を2回呼ぶ（足した形が失敗したら元のリクエストで送り直す）・答えそのものを差し替える形（`talk_summary` と `336_` の盗みの判定）と、別のリクエストの名前・型で送り直す形（`153_`）がこれに当たる。
載っている MOD は 136 / 334 / 336 / 339 / 342 / 347 / 401。
検査は `test_window_c9.py`。

#### 3.3.43 人物欄の箱に MOD の項目を足すのも連携 API で（`sheet_text`）

人物欄のスキルの箱は `121_ui_character_sheet` が足した箱で、素のゲームの人物欄には無い。
健康状態の箱はゲームの箱で、いま効いているバフの名前はその2行目に `121_` が並べる（`STATUS`）。
ほかの MOD がその箱に行を出すとき、`121_` を import すると MOD どうしの依存になる（§3.2.3）。
`instantale_modloader/sheet_text.py` は登録簿だけを持ち、何もフックしない。
項目を出す MOD が登録し、人物欄を描く MOD（`121_`）が人物欄を塗るたびに読む。

```python
sheet_text.on(owner, ctx, fn, section=sheet_text.SKILLS, order=0, write=write)    # apply() の中で
fn(app, character) -> None             # 出さない
                   -> 項目 / [項目, …]
# 項目 = {"line": "格闘 ★1(21/60)",
#         "detail": {"name": "格闘の熟練 ★1", "effects": ["素手の攻撃 +33", …], "text": "説明の文"}}
rows = sheet_text.entries(app, character, sheet_text.SKILLS)    # 描く側。[{"owner", "line", "detail"}, …]
sheet_text.off(owner)
```

| 項目の欄 | 中身 |
|---|---|
| `line` | 箱に足す1行。スキル名の後ろに並ぶ。空なら項目ごと数えない |
| `detail` | マウスを乗せたときの説明の1件（省いてよい）。`121_` の `skill_details` と同じ形 `{"name", "effects", "text"}` |
| `detail["effects"]` | 効果の行。文字列は `{"text": 文字列}` にそろえ、辞書はほかの鍵（`condition` / `tone` / `bullet`）ごと渡す。`text` の無い効果は落とす |

| 決まり | 理由 |
|---|---|
| `character` は人物欄に出ている人物（主人公とは限らない）。出さない相手には `fn` が None を返す | 人物欄は仲間の欄も同じ箱で描く。誰の欄に出すかは項目を出す MOD が決める |
| 並びは `order` の小さい順、同じなら登録の古い順。同じ持ち主の登録し直しは差し替えて後ろへ回る（`window_put`） | |
| `fn` の例外は握って `errors` に残し、その MOD は何も出さなかったものとみなす。WARN は持ち主ごとに1回（`write` があればそこへ） | 1本の不具合で人物欄が塗られなくならない。人物欄は開くたびに塗るので、同じ失敗を毎回書かない |
| `STATUS` の `line` は効果の名前だけにする | 1行に何件も並ぶ。値と説明は `detail` に書く |
| 状態異常は `STATUS` に置かない。`121_` が `Character.status` から読み、良し悪しを `battle_effects.boons` で分けて並べる | ゲームが持つものなので、置く MOD が要らない |
| 箱は `SKILLS` と `STATUS`。知らない箱・関数でない `fn`・数でない `order` は登録で弾く | 箱を増やすときは描く側と一緒に足す |

描く MOD が入っていなければ項目はどこにも出ない（素の人物欄にはスキルの箱が無い）。
載っている MOD は 353（`SKILLS`）と 134（`STATUS`）、描くのは 121。
検査は `test_sheet_text.py`（窓口）・`test_ui_character_sheet.py`（描く側）。

#### 3.3.44 店の事情を売買の画面へ渡すのも連携 API で（`shop_info`）

店主の応じ方・入荷までの日数・品を盗めるか・この店に売れない品は、それぞれの MOD だけが知っている。
ゲームの売買画面には出す場所が無いので、売買の画面を作る MOD が1つの画面にまとめて見せる。
`instantale_modloader/shop_info.py` は登録簿だけを持ち、何もフックしない。

```python
shop_info.provide(topic, owner, ctx, fn)     # 知らせる側。apply() の中で
shop_info.ask(topic, app, *args)             # 読む側。新しい登録から聞き、最初の None でない答え / None
shop_info.ask_all(topic, app, *args)         # 読む側。古い登録から聞き、全部の答えを繋いだ並び
shop_info.withdraw(topic, owner)
```

| 話題 | `fn` の引数 | 答え（口を出さないなら None） | 知らせる MOD |
|---|---|---|---|
| `STANCE` | `app` | `{"tone": 1 主人公に得 / 0 普段どおり / -1 損, "label": 画面の呼び名, "line": 店主の反応の1文}` | 341 |
| `RESTOCK` | `app` | 次の入荷までの日数（過ぎていれば 0） | 312 |
| `ACTIONS` | `app, widget` | 買う以外のこと `[{"key", "label", "confirm": 確かめの文, "run": 呼ぶ関数}, …]` | 336（盗む） |
| `REFUSAL` | `app, item` | 主人公の品をこの店に売れない理由の文 | 336（その店から盗んだ品） |

| 決まり | 理由 |
|---|---|
| `widget` はゲームの売買画面の品の部品（`InventoryItem`）。`run()` はメインスレッドで呼ぶ | 盗む処理は、部品を動かしてゲームの画面と揃える |
| `run()` が True を返したら、知らせた側がゲームの売買画面を閉じる。読む側は自分の画面だけを閉じる | 盗みが見つかると衛兵の場面へ移る。両方が閉じると後始末が2回走る |
| `run()` が文を返したら、読む側が自分の画面に出す | ゲームの本文は売買の画面の裏に隠れ、閉じるまで結果が読めない |
| 文は画面の言語で返す | 訳の表は知らせる MOD の `lang/` にある |
| 登録は話題と持ち主ごとに1つ。`fn` の例外は握って `errors` に残し、口を出さなかったものとみなす | 1本の不具合で売買の画面が開かなくならない |
| 知らない話題・関数でない `fn` は登録で弾く | 話題を増やすときは読む側と一緒に足す |

読む MOD が入っていなければ、知らせはどこにも出ない。
額の内訳は別の窓口で、`prices.breakdown`（§5.9）が返す。
検査は `test_shop_info.py`。

#### 3.3.45 証拠の無い行いの噂も連携 API で（`rumors`）

`336_` の裏の仕事は、証拠隠滅を頼むと手配されない。
その代わりに噂が流れ、`339_` はその街の勢力の見られ方を、`317_` は悪名と評判を動かす。
流す側は誰が聞くかを知らず、聞く側は誰が流したかで分岐しない。
`instantale_modloader/rumors.py` は登録簿だけを持ち、何もフックしない。

```python
rumors.listen(owner, ctx, heard, preview=None)       # 聞く側。apply() の中で
heard(app, rumor) -> 受け取ったら真
preview(app, rumor) -> [(見出し, 中身, 調子), …] / None（受け取らない）

rumors.spread(app, area_id, weight, what, by)        # 流す側。受け取った持ち主の並び
rumors.preview(app, area_id, weight, what, by)       # 流す側。起きることの行 / None（誰も受け取らない）
```

| `rumor` のキー | 中身 |
|---|---|
| `area` | 噂の立つ土地の id（文字列） |
| `weight` | 行いの重さ（1 以上の整数）。手配されていれば下がったはずの手配度と同じ目盛り |
| `what` | 行いの名前（名詞）。プロンプトの言語で渡す |
| `by` | 流した持ち主（ログ用） |

| 決まり | 理由 |
|---|---|
| どれだけ効かせるかは聞く側が決める | 点数の目盛りと下限は聞く側の MOD の中の話 |
| `preview` は何も変えない。受け取るが見せる行の無い MOD は空の並びを返す | 受ける前の画面に出すために何度も聞かれる。流す側は、空の並びと None で「噂になる」と書くかを決める（`317_` は空を返す） |
| `preview` の行は画面の言語で返す。調子は `board` の `rows`（§3.3.12）と同じ | 流す側がそのまま掲示板の条件の行に並べる |
| 土地が分からない・重さが 1 以上の整数でない噂は、誰にも渡さない | 手配度が下がらない設定（`UNDERWORLD_LOSS_PCT` が 0）では噂も立たない |
| 登録は持ち主ごとに1つ。登録した ctx が用済みなら数えない。`fn` が例外を送出したら受け取らなかったものとみなす（`errors` に残す） | `wanted`（§3.3.9）と同じ |

置き場は `sys` の属性（`_instantale_rumors`）。
検査は `test_rumors.py`（連携 API）、`test_crime_choices.py`（流す側）、`test_town_factions.py` と `test_reputation.py`（聞く側）。

#### 3.3.46 人物の絵を場面ごとの服装に替えるのも連携 API で（`outfits`）

`413_` は、依頼中と戦闘中だけ人物の絵を戦闘服の絵に替える。
会話の表情を見せるのは `347_`・`404_` で、どちらも `expressions.show`（§3.3.29）を通る。
服装を決める MOD と表情を見せる MOD は互いを知らないので、「この人物は今どの服装か」の答えと絵の置き場の決まりを `instantale_modloader/outfits.py` に置く。
何もフックしない。

```python
outfits.offer(owner, ctx, fn)        # 決める側。apply() の中で
fn(app, 人物のフォルダ) -> 服装の名前 / None（ふだんの服）

outfits.current(folder)              # 今の服装の名前 / None
outfits.resolve(path)                # ゲームの人物の絵のパスを、今の服装で見せる絵のパスに直す
outfits.dress(widget)                # 部品の絵を今の服装のものに替える（メインスレッド）。替えた・読み直したパス / None
outfits.route(folder, base)          # 表情を探すフォルダとふだんの顔（expressions.show が使う）
outfits.variant(服装のフォルダ, "smile") # 服装のフォルダの表情の絵 / None（ふだんの顔・一覧に無い名前・ファイル無し）
outfits.parse(path)                  # (人物のフォルダ, 服装 / None, 表情 / None, ファイル名)。人物の絵でなければ None
outfits.owns(path, folder)           # その人物のフォルダ（服装と表情の置き場を含む）の絵か
outfits.shows(path, folder)          # その人物の服装の立ち絵か表情か（expressions.show が使う）
outfits.owners()                     # いま数えている登録の持ち主
outfits.withdraw(owner)              # 登録を下げる
outfits.is_valid_name(name)          # 服装の名前に使える形か
```

置き場は立ち絵のフォルダ（`worlds/<世界>/characters/<名前>/`）の下の、服装の名前のフォルダ。

| ファイル | 役 |
|---|---|
| `<服装>/reduced_color_image.png` | 立ち絵 |
| `<服装>/face_image.png` | 顔の絵（仲間欄） |
| `<服装>/expressions/<表情>.png` | 表情。`expressions` の置き場と同じ形。今の一覧に在る名前のファイルが在れば出す（`variant`） |

| 決まり | 理由 |
|---|---|
| 絵は遊ぶ側が置く。ローダも MOD も描かない | 服装の絵を描く仕組みは持たない |
| 在るファイルだけ替える。顔の絵が無ければ顔はふだんのまま、立ち絵が無ければ立ち絵と表情はふだんのまま | 一部だけ用意した人物で、絵の無い部品を空にしない |
| 服装に無い表情は、その服装の立ち絵を見せる | ふだんの服の表情を混ぜると、表情が変わるたびに服が替わる |
| 登録が1つも無ければ、どの関数も何も替えない。`expressions.show` の答えも前と同じ | 服装を決める MOD を入れていない構成の動きを変えない |
| 登録は持ち主ごとに1つ。持ち主の名前の順に聞き、最初に答えた服装を使う。用済みの ctx・例外・使えない名前（`NAME_PATTERN`。`expressions` は不可）・フォルダの無い服装は飛ばす | `wanted`（§3.3.9）と同じ。答えは人物ごとに1つに決める |
| 人物のデータ（`image_src`）は読まないし書かない。見るのは部品の絵のパス | セーブされるデータを替えない。絵を載せる関数ごとに引数を追わずに済む |
| 部品を替えるのは呼んだ側の決めた時だけ。周期の処理は持たない | 絵が載る場所と載せる関数は決まっている（GAME.md §2.5）。呼ぶ側も、ゲームが周期で呼ぶ関数（`InstantaleApp.update_party_member`。0.1 秒ごと）の後ろには載せない |
| 服装のフォルダの表情は、印（§3.3.29）も `source.json` も見ない。`show` と `resolve` は同じ関数（`variant`）で引く | 服装の絵は置いた人が決めたもの。描く側に描かせた表情をフォルダごと移した絵（印つき・`source.json` つき）も出す。引き方が2つに割れると、会話の表情と切り替わりの塗り直しで違う絵になる |
| 人物のフォルダは `worlds/<世界>/characters/<名前>` の形だけを読む。フォルダ名とファイル名の大文字小文字は区別しない | `characters` という名前の世界や人物を読み違えない |
| `show` が服装の絵として扱うのは、服装の立ち絵と表情だけ（`shows`） | 人物のフォルダの下にほかの MOD が置いた絵を出している部品には触らない |
| 登録の関数と `dress` の例外は、持ち主ごと・`dress` で1回だけ記録する | 絵を載せるたびに呼ばれる |
| `dress` は、合っている絵でも前に見せたときから書き直されていれば読み直す（`expressions.put`）。ふだんの服の絵を出している部品でも同じ | 遊んでいる間に服装の絵を置き直しても、Kivy の画像のキャッシュが古い絵を出し続けない |

置き場は `sys` の属性（`_instantale_outfits`）。
検査は `test_outfits.py`。

### 3.4 まだ現れていない対象を狙う（保留と再適用）

ゲームは `llama_cpp_runtime_completion` と `scripts.llm.llm_manager` を最初の LLM リクエストまで import しない。
注入はそれより前に済むので、素朴に書くとプロンプト関係のフックが1つも設置されないまま進む。
`patch.py` はこれを吸収する:

| 状況 | 挙動 |
|---|---|
| モジュールが未 import | `required` に関わらず保留（`defer wrap ...` を記録） |
| モジュールが import 実行途中（`__spec__._initializing`） | `required` に関わらず保留 |
| `__main__` に持ち主のクラスがまだ無い | `required` に関わらず保留（組み上がった後＝`InstantaleApp` の実体が在れば `required` に従う） |
| 属性が無い（上記以外） | `required` に従う（本物の間違いなので隠さない） |

`apply()` の中でモジュールの中身そのもの（関数・クラス・定数）を使う MOD は、`sys.modules` を見て自分で抜けない。
自分で抜けると保留に載らず、ほかの MOD に保留が無い構成ではその起動で一度も適用されない。
代わりに `patch.await_module(名前, *要る属性)` を使う。
揃っていればモジュールを返し、未 import か、読み込みの途中で要る属性がまだ無ければ上の表と同じ保留に追加して None を返す。
MOD は None なら抜けるだけでよい:

```python
functions = patch.await_module("scripts.functions", "get_npc_employ_price")
if functions is None:
    return          # 来たらローダが再適用する
```

`100_` / `101_` / `103_` / `108_` / `123_` / `128_` がこの形。
読み終えたモジュールに属性が無いのは本物の欠けなので、保留に追加せずモジュールを返す。
`__main__` のクラスも同じ関数で待てる（`patch.await_module("__main__", "FreeInputStart")`。`201_`）。
`__main__` は組み上がる前（`InstantaleApp` の実体が無い間）を途中と見る。

「名前が無い」を MOD が自分で扱う（無ければフックしない、など）ときは、先に `patch.still_loading(名前)` で読み込みの途中でないかを聞く。
途中なら名前が無いのはまだ来ていないだけ。
画像の関数には、方式によって無いものがある。`144_` は、読み込まれた方式に名前が無いときだけフックしない。
フックしようとするとレジストリの「対象が見つからない」に載り、GUI がゲームの更新を疑う警告を出すため。

2行目が要るのは、「載っていること」と「中身が揃っていること」が別だから。
import は先に `sys.modules` へ登録してから本体を走らせるので、その間に注入するとモジュールは在るのに関数がまだ無い。
走っている間だけ `__spec__._initializing` が True になるので、聞けば「打ち間違い」と「まだ来ていない」を推測なしに分けられる。

3行目が別に要るのは、`__main__` は `__spec__` を持たないため（起動スクリプトなので）。
`__main__`（約1万行）は最初の1行から載っていて、そこからクラスを組み立てていく。
インタプリタ初期化の時点で注入すると `World` も `InstantaleApp` もまだ無い。
これは打ち間違いではなく順番の問題で、保留にしないと `AttributeError: module '__main__' has no attribute 'World'` で `apply()` ごと落ちる。

> `__main__` の側では持ち主だけを見る。
> 葉（`World.generate_character` の `generate_character`）が無いのは
> 打ち間違いかゲーム更新で消えたかなので、待たずに `required` に従う。
> 2行目（実行途中と分かっている）は葉も対象にしてよい。

保留があると `boot()` が監視スレッドを立て、5秒ごとに見て現れた時点で `boot()` をやり直す（再適用は手作業の再注入と同じ経路なのでラッパーは重ならない。上限は 8回 / 1時間）。

来たかどうかの見方は、待っているもので違う:

| 待っているもの | 見方 |
|---|---|
| モジュール | `sys.modules` に載ったか（`patch.pending_modules`） |
| `__main__` の持ち主・import 実行途中のモジュール | `resolve()` が通るようになったか（`patch.owners_ready`）。`__main__` は最初から `sys.modules` に居るので、そちらを見ても分からない。実行途中のモジュールは走り終わるまで数えない（`mod:func` は葉が無くても `resolve()` が通り、再適用の上限を空費する） |

#### 来ないと分かったら保留を取り下げる

ゲームは選ばれたプロバイダの送信モジュールを1つだけ import する（GAME.md §2.12）ので、クラウド実行では `llama_cpp_runtime_completion` が最後まで import されない。
監視スレッドは 5秒ごとに `llm.is_cloud_runtime()` を見て、そうと分かった時点でローカル専用の保留を `skipped` へ移し、`status.json` を書き直して終了する。

| レジストリの種類 | 意味 |
|---|---|
| `deferred` | まだ来ていない。監視スレッドが待っている |
| `on_demand` | 画面を開いたときに初めて import されるモジュール宛て（下の「画面を開くまで来ないもの」）。監視スレッドは待ち続ける |
| `skipped` | 待つのをやめた。理由は detail に残る（`not used with openai` / `gave up after 3600s`） |

`is_cloud_runtime()` は `is_local_runtime()` の否定ではない。
最初の LLM リクエストまではどちらも False で、そこで決めつけるとローカル実行の保留まで取り下げてしまう。
取り下げるのは「クラウドと分かった」ときだけ。

取り下げた分は消さずに残す（レジストリの合計が合わなくなると、その MOD のフックがどこへ行ったのかを追えなくなる）。
GUI は件数だけを状態欄に出し、失敗ではないので ⚠ には出さない。

> 取り下げないと、クラウドで動かしたときの GUI が「段階適用の途中（未 import 14件）」を出し続け、
> 正常な起動が毎回「途中で止まっている」ように見える。

#### 画面を開くまで来ないもの

ゲームが特定の画面を開いたときに初めて import するモジュールは、ローダの `ON_DEMAND_MODULES` に並べる（今は世界の一括生成の `scripts.hud.hud_world_bulk` と `scripts.world_bulk_backend`。「開始／再開」を押すと読み込まれる）。
どの画面で読み込まれるかはゲームの知識なので、MOD ごとに宣言させずローダの1か所に置く。

- `boot()` は報告と `status.json` の前に、ここ宛ての保留をレジストリの `on_demand` へ移す（`patch_registry.mark_on_demand`）
- 監視スレッドは `DEFERRED_TIMEOUT`（1時間）で起動の段階適用の分だけを諦め、ここ宛ては期限なしで見続ける。
  来れば再適用する
- GUI は「段階適用の途中」にも ⚠ にも数えず、状態欄に「画面を開いたときに当たるフック N 件」とだけ出す。
  注入の後の読み直し（最大2分）もこれを待たない
- 再適用の上限（8回）に達したときは、ほかの保留と一緒に `skipped` へ移す

> `on_demand` に分けないと、`241_` の2件が `deferred` に残り、注入のたびに GUI が2分のあいだ「段階適用の途中（未 import 2 件）」を出す。
> 監視スレッドが1時間で諦めるので、起動から1時間を過ぎて一括生成を始めると `241_` が適用されない。

**MOD 側でやること**: 対象が未 import でも `apply()` は普通に書いてよい。
ただし `apply()` は再適用のたびに走るので、何度走らせても結果が変わらないように書く（副作用のある初期化は `ctx.on_ready()` へ。§3.6）。

### 3.5 再注入してもラッパーが積み重ならない（世代管理）

`boot()` は再 import でローダを作り直すが、ゲーム側に差し込んだ関数は残る。
`patch.py` は各 boot に世代 ID を振り、他の世代のラッパーだけを解除する（自分のラッパーまで解除すると、同一 boot 内で `200_` が `101_` をラップした瞬間に修正が消える）。

| ログ | 意味 |
|---|---|
| `boot #N gen=xxxxxxxx` | この注入の世代 |
| `replacing a previous patch layer on ...` | 前回の注入のラッパーを解除した（正常） |
| （この行が出ない） | 同一 boot 内で後の MOD がラップした ＝ 先のラッパーが保持されている |
| `dropped N layer(s) left by earlier injections: ...` | 今回再適用されなかった前の世代のラッパーを解除した（OFF にした・非表示にした・apply に失敗した MOD） |
| `N line(s) same as an earlier boot of this injection were not repeated` | 遅れて再適用した boot で、前の boot と同じ文面の定型の行（`wrapped` / `replacing` / `rebound` / `setting` / `applied` / 重なりの一覧 / MOD が `ctx.log` で書く INFO 行）を書かなかった数。前の boot の行を見ればよい。今の全体は `status.json` の `patches`。ERROR・WARN・UNRESOLVED と先送り（`defer`）は毎回書く |
| `replaced N patch layer(s) left by the earlier boot(s) of this injection` | 遅れて再適用した boot で、同じ注入の前の boot の自分のラッパーを置き換えた数（再適用の定義どおりで、対象ごとには書かない）。前の注入のラッパーを解除したときは `replacing a previous patch layer on ...` を対象ごとに書く |

再適用で解除されるのは、今回の世代が同じ対象に適用した場合だけ。
そこで `boot()` は全 MOD の適用を終えた後、一番上に他の世代のマークが残っている対象を元に戻す（`patch.drop_stale_layers`）。
例外は保存の共通フック（`modnpc` / `modfacility` / `prices`）で、使う MOD を全部 OFF にしても残す。
世界に置いた持ち物は残るので、共通フックだけ解除すると次の保存でセーブに書き込まれる。
ただし今の世代の別の MOD が同じ関数（`save_game` など）をラップすると、`wrap` が前の世代のラッパーをまとめて解除し、共通フックも消える。
そこで、前の世代で設置されていた共通フックは、ローダが MOD の適用の前に今の世代のラッパーとして設置し直す（`_keep_save_gates`。行は `raised the save gate(s) of the earlier boot again: ...`）。
適用の後に設置し直すと、最初に `save_game` をラップする MOD（`129_`）から共通フックを設置する MOD（`336_` / `330_`）までの約1秒、共通フックの無い時間ができる。
遅れて再適用する boot はメインスレッドの外で走るので、その間の保存に MOD の人物・施設が混ざりうる。
設置し直した後に MOD が呼ぶ `install` は、同じ世代なので何もしない（共通フックは1つのまま）。
共通フックのラッパーは、設置したときのログ関数をクロージャに保持する。
そこでローダはログ関数の中継（`patch.gate_writer`）を渡し、部品の `install` は呼ばれるたびに MOD のログ関数を登録する（`patch.note_gate_writer`）。
共通フックの行は MOD のログに出る。
期間・日数の望み・値段のレジストリ（§3.3.2〜§3.3.4）も同じ時点で、今回 `ok` にならなかった MOD のぶんを `forget` する。
左下の MOD 用のボタン（§3.3.15）も同じ時点で、古い世代の登録を外す（`hudicons.settle()`）。

`boot()` と `unload()` は `sys` に置いたロックで1本ずつ走る。
遅延再適用の最中に手で注入し直すと、2本の boot が世代とレジストリを上書きし合い、フックが2重になるため。

`ctx.wrap` / `ctx.patch` は、その ctx を作った boot の世代を `patch.wrap` / `patch.patch` へ渡す。
今の世代と違えばラップせず（行は `skip wrap ... from a superseded boot`）、設置したラッパーのマークも呼んだ側の世代にする。
古い世代の apply() が import の監視や別スレッドから遅れてラップすると、その間に次の boot が世代を切り替えていることがある。
このラッパーに今の世代のマークが付くと、次の boot の `wrap` も `drop_stale_layers` も解除しない。
そのため同じ MOD のラッパーが2重に残る（`343_` の出口が2重になり、SDXL を LCM の設定のまま描いた。VERIFICATION.md §3.65）。
世代を渡さない呼び方（ローダの再適用 `patch.reapply`）は今の世代でラップする。

読み直されるのはモジュールも同じで、注入のたびに `sys.modules` から除いて入れ直すものが3種類ある:
ローダ本体 / MOD の入口 / MOD の中の部品。

3つ目を省いて入口だけ読み直し、`from . import panel` の相手を残すと、新しい入口が古い部品を呼ぶ。
分割した MOD を直して注入し直したのに、部品に足したばかりの関数が `AttributeError` になる（`116_` で発生した）。
入口側のコードは新しいので、ログを読んでも「直したはずの行」で落ちているように見える。

### 3.6 1回きりの初期化（`ctx.on_ready`）

`apply()` は1プロセスの中で何度も呼ばれる（手で注入し直したときと、再適用。最大8回）。
パッチを適用するだけなら世代管理が結果を1回分にまとめるが、副作用のある初期化は回数ぶん繰り返される（孤立した曲の掃除 / 状態ファイルの初期化 / スレッドの起動）。

```python
def apply(ctx):
    @ctx.wrap("...")            # パッチは apply() の中で当てる
    def hook(orig, *a, **kw):
        return orig(*a, **kw)

    ctx.on_ready(lambda: sweep_orphan_tracks(ctx))   # 掃除は1回だけ
```

| 項目 | 挙動 |
|---|---|
| 実行回数 | プロセスにつき1回。再注入・再適用をまたいでも増えない。走る前に次の boot が来たら、走るのは新しい世代の分だけ |
| 実行スレッド | Kivy の `Clock` 経由＝メインスレッド（`boot()` はリモートスレッドの上） |
| タイミング | 全 MOD の適用が済んでから。`delay=` で先送りできる |
| 例外 | 捕捉してログへ（`Clock` の中で送出するとゲームが落ちる） |
| キー | 既定は「MOD 名 + 関数名」。`key=` で明示できる |
| 戻り値 | キューに入ったら `True`、既に実行済みで破棄されたら `False` |
| `force=True` | マークを無視してキューに入れ直す。開発用（配布する MOD に書かない） |
| `reset_once("300_")` | ローダ側からマークを消す。同じく開発用。副作用は戻らない |

マークはキューに入れた時点で付ける（実行時ではない）。
実行される前に次の boot が来ても二重にキューへ入れないため。
ただし `Clock` に載せられなかった場合は一度も走っていないのでマークを外す。
マークの意味は「実行したか、走ることが確定している」。

キューに入れた処理は、走る時点で、入れたときの世代がまだ今の世代かを見る（`delay=` の間に注入し直したとき・遅れた再適用が走ったとき・MOD を外したとき）。
世代が替わっていたら走らせない。
古い世代の関数は読み直す前のコードだから。
新しい世代の `on_ready` は、マークがあってもそれが「まだ走っていない前の世代の予約」ならキューに入れ直す（行は `was still waiting from an earlier boot; queued again`）。
入れ直されなかった（MOD を OFF にした・入れる条件が外れた）古い予約は、走らずにマークごと外れる（`from an earlier boot skipped`）。
マークだけを見ると、キーが固定なら古い世代の関数だけが後から走り、キーに世代を混ぜる MOD では古い世代と新しい世代の両方が走る。
走っていない予約はキーと世代を `sys` に保存する（マークと同じ理由）。

「1回だけ」のマークは `sys` に置いてある（注入し直すとローダのモジュール自体が読み込み直されるので、モジュール変数だとマークごと消える）。
`Clock` が無い環境（オフライン検証）ではその場で同期的に呼ばれる。

#### 3.6.1 監視を `on_ready` で始めるときの注意点

注入し直しても、新しい版の監視は起動しない。
マークはプロセスに残るので2回目は破棄され、`Clock` の予約は `revert_all()` でも取り消せないため、古い版の監視が回り続ける（`211_` で発生した。
計測を足した版を注入してもログが1行も増えず、「ゲームが何も出していない」と読み違えやすい）。

1回きりの初期化（掃除・状態ファイル）なら意図どおりだが、注入し直すたびに入れ替わってほしいもの（監視・計測）は別の書き方が要る。
新しい版を起動する（キーに世代を混ぜる）ことと、古い版が自分で止まることを組にする:

```python
def apply(ctx):
    def start_poll():
        def poll(_dt):
            if ctx.superseded():
                return False                # 新しい注入が来た ＝ Clock から降りる
            ...
            return True
        Clock.schedule_interval(poll, 1.0)

    ctx.on_ready(start_poll,                # キーに世代を混ぜる（混ぜないと2回目以降は積まれない）
                 key="213_probe_npc_memory:poll:{}".format(ctx.generation))
```

自前のスレッドも同じで `while not ctx.superseded():` の形にする。
`force=True` でもキューに入れ直せるが、マークを無視するだけで古い監視は止まらない（二重に回る）。

##### 停止の判定を MOD 側で作らない

`ctx.superseded()` は2つ見ている。
同じローダで次の boot が走った（`generation` が変わった）か、注入し直されてローダごと読み込み直されたか。
後者では古い版が保持している `_state` はもう誰も更新しないので、世代を比べるだけではいつまでも「まだ現役」に見える（`sys.modules` の中身で見分けるしかない）。

MOD が `__main__` や `sys` に自前のフラグを置く形（`206_` と `211_` にあった）では、2つ目の判定が抜ける。
世代の管理はローダの共通部品（§3.2.3）なので MOD 側で作り直さない。

> 似て見えるが別のものが2つある。
> `118_` の `state["generation"]` は「走っている一括表示の続きを止める」マークで注入とは無関係。
> `311_` のワーカーは世代をまたいで1本のまま使い続けるのが正しい（止めると処理中の抽出が消える）。
> `ctx.superseded()` を足すのは、自分の世代のためだけに回しているものに限る。

##### 再適用の間、連携 API は1つ前の世代の登録を呼び続ける

再適用（boot #2 以降）は全部の MOD の `apply()` を順に走らせ直すので、数秒かかる。
その間、まだ番の来ていない MOD の登録は、前の世代の ctx のものしか無い。
それを用済みとして呼ばないと、再適用の最中に来た読み込みや組み直しがその MOD を素通りする。
「開始する」の数秒後に世界を読むとこの形になり、`loads` に登録した読み込みの後の処理が、その回ずっと走らなかった（VERIFICATION.md §3.144）。

そこで連携 API が登録を呼んでよいかを確かめる `instantale_modloader.alive(ctx)` は、MOD の適用が済むまで、1つ前の世代の ctx も真にする。

| 関数 | 真になるとき | 使う所 |
|---|---|---|
| `current(ctx)` | 今の世代の ctx（`ctx.superseded()` の裏返し） | フックや監視を立てるかの判断（`llm` の監視の登録・`on_request` のフック） |
| `graced(ctx)` | 再適用の間の、1つ前の世代の ctx | 並びを決める所 |
| `alive(ctx)` | 上のどちらか | 連携 API が登録を呼ぶ前の確かめ |

| 決まり | 理由 |
|---|---|
| 同じ持ち主が登録し直すと、その場で新しい登録に差し替わる | 1つの持ち主が二重に呼ばれない |
| 登録し直さなかった持ち主は、MOD の適用の終わりに呼ばれなくなる | OFF にした MOD の登録が残らない |
| 引き継ぐのは、MOD の適用まで済んだ1つ前の世代だけ | 途中で止まった世代と、その前の世代（OFF にした MOD の登録が混じる）を呼び戻さない |
| 注入し直してローダごと読み込み直したときは引き継がない | 古いローダの世代は、新しいローダの控えに無い |
| 並びで答えが決まる連携 API は、引き継いでいる登録を「まだ番の来ていない側」に並べる（`window_entries` / `graced_last` / `gates.Gate.entries` / `choices.providers`） | 登録し直すと末尾へ回るので、途中でも並びが適用順のままになる |
| `ctx.superseded()` は変えない | MOD の監視とスレッドは、今までどおり再適用の始まりで降りる |

引き継ぎの間に呼ばれるのは、前の世代の `apply()` が作った関数である。
MOD がモジュールの変数だけに持つ状態は、新しい世代には渡らない。
読み込みの結果をメモリに持つ MOD は、今までどおり `loads.on(..., catch_up=True)` で拾い直す。

MOD が `ctx.wrap` で直接フックした関数は、この仕組みの外にある。
前の世代の層が剥がれてから自分の番が来るまで、その MOD のフックは無い。

### 3.7 どの MOD がどこをフックしたか（レジストリ）

`patch_registry.py` が「どの MOD がどの対象に適用したか」を持つ。
同じ対象に複数の MOD を意図的に重ねる設計なので、意図しない重なりをログを目で追わずに見つけるため。

#### 3.7.1 `boot()` の最後に出る報告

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

（起動直後に注入し、2段階目の再適用で出た報告。GAME.md §1.7）

`deferred` の節は、モジュールごとの件数と MOD の1行にまとめる（上の例は書式だけ示した）。
対象ごとの行は、先送りした時点で `defer wrap <対象> (<MOD>; <理由>)` として同じ boot の中に出ている。

上の `UNRESOLVED` の1件はゲーム更新が原因ではない。
`334_` がスタックに出た関数名をクラスの属性として指定していたもので、`enemy_turn_separate` は `battle` の中の関数だった（GAME.md §2.10「1手ぶんの内訳」）。
0件のときは節ごと出ない。

| 節 | 意味 | 対処 |
|---|---|---|
| `overlapping targets` | 2つ以上の MOD が同じ対象を触っている | 正常なことも多い。§3.2.2 の帯順と突き合わせる |
| `deferred` | モジュールが未 import。後で再適用する（§3.4） | 待てばよい |
| `UNRESOLVED` | モジュールは在るが対象が無い | ゲーム更新を最初に疑う。`out/recon/` で名前を取り直す。recon の版が変わっていなければ、指定の誤り（関数の中の関数、打ち間違い）を疑う |

`UNRESOLVED` は `required=True` なら例外にもなるが、送出する前に記録している（その MOD が `apply-error` で失敗しても、何が見つからなかったかは報告に残る）。
バージョン番号を宣言させるより、実際に対象が在るかを見る方がこの環境では確実。

#### 3.7.2 プロセスの中からの問い合わせ

```python
instantale_modloader.patches()      # {対象: [MOD, ...]}
instantale_modloader.mod_patches()  # {MOD: [対象, ...]}（逆引き）
instantale_modloader.conflicts()    # 重なっている対象だけ
instantale_modloader.status()       # 下記すべてを1回で
```

`status()` のキーは `["mods"]`（`ok` / `no-entry` / `load-error` / `apply-error` / `no-apply` / `api-too-new` / `api-too-old`）/ `["manifests"]` / `["settings"]` / `["problems"]` / `["patches"]`（`by_target` / `by_mod` / `conflicts` / `deferred` / `unresolved` / `counts` / `gates`）/ `["api"]`。

`by_target` と `by_mod` に載るのは、自分で `ctx.wrap` した MOD だけ。
連携 API の共通フック（§3.3.21）に前後の処理を預けた MOD は、フックを立てた1件の陰に隠れる。
そちらは `["patches"]["gates"]` に、対象ごと・共通フックの名前ごとに載る（登録の古い順）。

```python
status()["patches"]["gates"]
# {"__main__:InstantaleApp.elapse_days": {"durations.days": ["316_...", "317_...", ...]}, ...}
```

並ぶ名前は、MOD が登録のときに渡した持ち主の名前そのまま。
MOD のフォルダ名か、1本の MOD が用途ごとに登録を分けたときの `<フォルダ名>:<用途>`（`336_crime_overhaul:hunter` など）。
ローダの部品が自分で登録したものは、フォルダ名でない名前（`(durations)` など）で並ぶ。
MOD ごとに数えるときは `:` の前で切る。

ゲームの更新で対象が変わったときに影響する MOD は、`by_target` とこの `gates` の両方を引く。
`drift` の `signatures`（§5.13）は両方を載せる。
載るのは `gates.Gate` を使う連携 API だけ（`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving` / `battles` / `shopping` / `stays` / `talks` / `hud` / `twin_windows` / `items`）。
自分の登録簿を持つ連携 API（`choices` / `prices` / `abilities` / `llm.on_request` など）の登録者は載らない。

`format_report()` は人が読む行を返し、`status()["patches"]` はデータのまま返す（並び順や言い回しは受け取った側で決められるよう、ここでは整形しない）。

`apply()` の中からは `ctx.patches()`（見えるのは自分より前に読み込まれた MOD の分だけ）。

#### 3.7.3 `out/status.json`（ゲームの外との唯一の接点）

`boot()` の最後に書き出す。
ゲームの外からこれを読むのが、GUI と「実際に動いたゲーム」の唯一の接点。
注入が成功したことと MOD が入ったことは別で、ここを読まないと「85個中3個が `apply-error`」を GUI に出せない。

ゲームの中へ問い合わせる経路を作ると注入をもう1本増やすことになるので、こちらから書き出す形にしてある（1方向で済み、ゲームが終了した後でも読める）。
遅延再適用のたびに上書きされるので中身は最新の boot で、ログとは別扱いで世代管理しない（「今の状態」を表すファイルで、履歴に意味が無い）。

書き出すのは boot の最後の1回だけなので、`apply()` を抜けた後に設置したフックはこのファイルに出ない。
`001_crash_recorder` のように「対象が現れるのを監視して後から `ctx.wrap` する」MOD は、設置できた時点で `ctx.refresh_status()` を呼んで揃える。
`apply()` の中では呼ばない（まだ他の MOD が残っている段階で書いても、boot の最後に上書きされるだけ）。

### 3.8 GUI から変えられる設定（`ctx.config`）

「`.py` の先頭の定数を書き換える」方式だと、GUI から見えず、MOD を更新すると設定が消える。

#### 3.8.1 値の置き場所をコードの外へ出す

MOD のコードは何も変えなくてよい。

```text
mods/300_event/mod.json    "settings" に何が変えられるかを宣言する
mods/300_event/event.py    EVENT_MODE = "conversation"   ← 既定値。そのまま残す
settings/mod_settings.json 選んだ値だけ
```

```json
"settings": {
  "EVENT_MODE": {"type": "choice", "values": ["conversation", "narration"],
                 "default": "conversation",
                 "label": {"ja": "イベントの出方", "en": "Event style"},
                 "note":  {"ja": "narration は情景描写に一言足すだけ", "en": "..."}},
  "COOLDOWN_VISITS": {"type": "int",   "default": 2, "min": 0, "max": 20},
  "CHANCE_OVERRIDE": {"type": "float", "default": null, "allow_null": true}
}
```

ローダは MOD を読み込んだ後・`apply()` を呼ぶ前に、選ばれた値をモジュールのグローバルへ書き込む。
`apply()` の中で作られる入れ子の関数は定数をモジュールのグローバルとして読むので、この順なら定数を直接使っているコードに新しい値が届く。

| 項目 | 内容 |
|---|---|
| 扱う型 | `bool` / `int` / `float` / `str` / `choice`（+ `min` / `max` / `allow_null`） |
| GUI の空欄 | `int` / `float` では「未指定」。`str` では空文字列という値（「空でゲームのまま」のような設定が成り立つ） |
| 置き場所 | `settings/mod_settings.json`。`mods/` の中には書かない（そこは配布物そのもの） |
| 書くのは | 既定と違う値だけ。既定に戻したら消える |
| 既定値 | MOD なしのゲームの値にする（徒歩90日・馬車1000G のような実測値）。`-1` で「ゲームのまま」のようなセンチネル値を既定にしない（GUI では数字しか見えず、今いくつなのか分からない）。コードにゲームの元の値を照合用の定数で持ち、設定が元の値と同じ項目には触らないことで「無効」を表す（`314_` の形）。既定のまま入れた MOD はその項目でゲームを変えない |
| 読めない値 | 既定値にフォールバックする（設定ファイルが壊れて MOD が全滅しないように）。ログに残る |
| 宣言だけあってコードに定数が無い | 書き込まない＋警告（`@patch` が名前を新設しないのと同じ理由） |
| 見出し | 任意の `"group"`（`label` と同じ形）。設定画面は見出しが変わる所に見出しの行を挟み、続けて並んだ同じ見出しの項目を1つの区切りにまとめる。見出しの下では項目名を短くしてよい。エラー文では `config.full_label` で `見出し / 名前` と出す |
| 選択肢の表示名 | choice に任意の `"value_labels"`（`{値: 表示名}`。表示名は `label` と同じ形）。設定画面の欄と「既定:」には表示名を出し、保存するのは値のまま（`config.choice_text` / `config.choice_value` で行き来する）。選択肢に無い値への表示名は除き、`check_mods.py` が報告する。表示名の無い値は値の文字列のまま出る |

#### 3.8.2 何を宣言し、何を宣言しないか

辞書やタプルの設定は宣言しない。
GUI の1行に収めると「JSON を手で書く欄」になり、コードを直接編集するより分かりにくい。

ただし「プレイヤーの体験に関わる設定」なら、宣言できる形に割るほうを選ぶ。
施設別の発生率は、`CHANCE_BY_TYPE` という1つの辞書を `CHANCE_INN` / `CHANCE_GUILD` / … と種別ごとの `float` に割って宣言してある（施設種別はセーブの `facility_type` そのもので、ゲーム側で閉じた集合なので際限なく増えることはない）。
表は `apply()` の中で組み直す（トップレベルで組むと既定値の表が固まってしまう）。

#### 3.8.3 既定値が2箇所に書かれること

認めている。
実際に使われるのはコードの定数で、GUI が表示に使うのは `mod.json` の `"default"`（GUI は MOD のコードを import しない決まりなので定数を読めない）。
ずれると「GUI では既定3と出るのに実際は5で動く」という最も気付きにくい形になるので、`check_mods.py` が AST で突き合わせて報告する。

### 3.9 ローダ API の契約（`"api"`）

`mod.json` の `"api"` が、その MOD が前提にしているローダ API の番号。
`boot()` はコードを読み込む前にこれを見て、扱えない MOD を除く（宣言が JSON にあるからできる）。

| 状況 | 挙動 |
|---|---|
| 書いていない | `1` として扱う（`DEFAULT_API`） |
| ローダより新しい | 読み込まない。`api-too-new` |
| `MIN_API` より古い | 読み込まない。`api-too-old` |
| `ctx.api` | MOD 側から番号を見る（下位互換の分岐が要るとき） |

`__version__` とは別に持っている（`__version__` は配布物の版で、上がっても MOD が壊れるとは限らない）。
`API` は互換性の壊れる変更のときだけ上げる番号なので、判定に使える。

| 上げる | 上げない |
|---|---|
| `ctx` のメンバを削除・改名 | `ctx` にメンバを追加 |
| 引数の順序・意味を変更 | 省略可能なキーワード引数を追加 |
| 既定値の変更（`alias_scan` / `required`） | ログの書式・内部の整理 |
| `on_ready` のキー導出の変更 | `__version__` だけの更新 |
| `ui.Screen` の signature 変更 | `ui` / `frames` / `state` などローダのモジュールへの関数・クラスの追加（`frames.field`・`state.WorldSettings`・`panels.Toggle` など） |
| | 中身の誤りの修正（`ui.BUSY_FLAGS` から、店を出ても下りず当てにならない `in_shopping` を外した。§2.3） |
| | 連携 API の追加（新しい窓口のモジュール、既存の窓口への関数・種類の定数・省略可能なキーワード引数の追加） |

#### この番号が守るのは、この文書に使い方を書いたものだけ

外部の MOD 作者が使ってよい範囲（＝この契約が守る範囲）は次の4つ。

| 範囲 | どこ |
|---|---|
| `apply(ctx)` に渡る `ctx` | §3.1 / §3.6 / §3.8 / §3.11 |
| `mod.json` のキー | §3.1 / §3.2 / §3.8 / §3.9 / §3.12 |
| §5 の共通部品（`ui` / `frames` / `llm` / `state` / `jobs` / `modnpc` / `modfacility` / `prices` / `sounds` / `imagegen` / `npcs` / `saves`） | §5 |
| 使い方を書いた連携 API（`durations` / `prices` / `combat` / `equipment` / `arrivals` / `loads` / `talk_affinity` / `talk_summary` / `ids` / `npcs` / `saves` / `wanted` / `guards` / `defeat` / `board` / `confinement` / `choices` / `hudicons` / `panels` / `quest_claims` / `quest_clients` / `holdings` / `save_lookup` / `shop_lineup` / `shop_info` / `rumors` / `quest_bands` / `value_limits` / `abilities` / `battle_effects` / `expressions` / `quest_ends` / `saving` / `quest_generation` / `text_filters` / `town_events` / `battles` / `shopping` / `stays` / `talks` / `hud` / `status_text` / `twin_windows` / `items` と、`llm` の `on_request` / `send_targets` / `edit_turn` / `extend_structure`） | §3.2.3 / §3.3 |

これ以外は内部で、予告なく変わる。
`patch.py` の `_defer_if_*` や `__init__.py` の `_order()` のような
先頭に `_` の付くものはもちろん、`recon.py` や `patch_registry.py` の関数もここには入らない（調査のためのツールで、MOD の動作の前提にするものではない）。

範囲を決めておくのは、外から使われていると分かった部分は直せなくなるから。
どこまでが約束かを書いていないと、「内部だから直した」と「使っていたのに壊れた」が同時に成り立つ。

ゲーム側のバージョンを宣言させないのとは事情が違う。
ゲームの版は信頼できる形で取れず、依存先が在るかは実行時に確かめられる（レジストリの `UNRESOLVED`）。
ローダ API はその逆で、版は確実に取れる一方、意味の変化は `hasattr` では捕まえられない（`alias_scan` の既定を変えるといった変更は、例外にならないまま挙動だけを変える）。

#### 次の API（v2.0.0）で外すもの

約束の範囲にある API は、同梱の MOD で使わなくなっても、すぐには外さない（呼んでいるほかの人の MOD が読み込みで落ちる）。
代わりを用意して移行を促し、外すのは `API` を上げる版（v2.0.0）にまとめる。
v2.0.0 を作るときは、この表の行を外し、`MIN_API` を上げる。

| 外すもの | 代わり | 残している間 | 決めた日 |
|---|---|---|---|
| `ui.refresh_choices_after_load(ctx, write, tries, interval)` | 連携 API `choices`（`choices.provide`。§3.3.14） | 働きは前のまま。呼ばれるたびに `modloader.log` へ WARN（呼んだ MOD の名前と移行先）。検査は `tools/tests/test_ui_after_load.py` | 2026-10-06 |
| `choices.provide(presses=...)`（マークの先頭で押下を振り分ける）と、マークを持ち越す働き（`record_marks` / `restore_marks`。マークの付いたボタンを保存の直前に記録し、ロードの後に付け直す） | 宣言型の API（`offer` / `screens` / `claim` と `choices.Choice` の `on_press`。§3.3.14） | 働きは前のまま。`presses=` を渡した登録のたびに `modloader.log` へ WARN（持ち主と移行先）。`check_mods.py` が `note` に出す（§2.3） | 2026-10-21 |
| `choices.provide(trim=...)`（全部の MOD の `refresh` の後に一覧を絞る） | `claim`（画面を自分のボタンだけにする） | 同上 | 2026-10-21 |
| `ui.Screen.prune_stale(buttons, labels)`（マークを失った自前のボタンを外す） | `choices.provide(labels=...)`（連携 API が組み直しの最初に外す） | 働きは前のまま | 2026-10-21 |
| `modfacility.maintain_buttons(app)` / `modfacility.press(app, index)`（建物の選択肢を自分で組む・押す） | 連携 API が組み直しのたびに組む（§5.8） | 呼べばその場で組み直す・押す | 2026-10-21 |
| `llm.text_limit(local_chars, path)` / `llm.runs_bundled_llm(path)`（同梱の llama.cpp のときだけ足す文を切る） | 切らずに渡す（同梱のコンテキスト長 16384 に収まる。§5.3「リクエストに足す文の上限」） | 働きは前のまま | 2026-10-31 |
| `tools\rebalance_saved_bgm.py` の `--worlds`（骨格の `worlds` フォルダを指す引数） | `--saves`（書く先を骨格からセーブの `savedata.json` に替えた） | 同じ親の `saves` フォルダとして読み、WARN を出す。検査は `tools/tests/test_rebalance_saved_bgm.py` | 2026-11-19 |
| `ui.language()`（en 以外の言語を ja に丸める） | 画面の言語は `i18n.locale()`、セーブ・世界のデータに書く語の言語は `i18n.context().world`（§5.17「言語の文脈」） | 働きは前のまま。MOD のファイルから呼ばれたら、MOD ごとに1回 `modloader.log` へ WARN（MOD の名前と移行先）。検査は `tools/tests/test_i18n.py` | 2026-12-09 |
| `battle_effects.language()`（`ui.language` と同じ答え） | 同上 | 同上 | 2026-12-09 |

#### 次の API（v2.0.0）で変えるもの

既定値や働きを変えると、書き換えていないほかの人の MOD の振る舞いが変わる。
今の振る舞いで困っていないものは、`API` を上げる版（v2.0.0）にまとめて変える。

| 変えるもの | 今 | v2.0.0 で | 理由と、それまでの扱い | 決めた日 |
|---|---|---|---|---|
| `ctx.wrap` の `safe` の既定 | `False`（書かなければ通常のラッパー。フックの例外はゲームへ抜ける） | `True`（書かなければ安全なラッパー。通常のラッパーにしたい所は `safe=False` と書く） | MOD のフックの失敗でゲームを落とさない（§3.1.5）。既定にすると失敗が見えにくくなるので、デバッグモードのときは安全なラッパーの失敗を本文に出す対応と一緒に入れる。それまではラッパーごとに `safe=True` を書く。通常のラッパーのままでも今は困っていないので、同梱の MOD への追加も v2.0.0 まで急がない（`safe` を書いていないラッパーは 2026-11-03 時点で約150本） | 2026-11-03 |

### 3.10 パッチを解除する（`unload`）

```powershell
python tools/injector.py --unload      # GUI なら「MOD を外す」
```

ゲームを終了せずにパッチを解除する（MOD を疑うときの切り分けに使う）。
解除のための記録は `sys` に置いてあるので、注入から今までの間にローダが何度読み直されていても解除できる。

属性を戻すだけでは足りない。
適用したときに張り替えた複製束縛（`from x import y` のコピー）はラッパーを指したままで、そこから呼ばれる経路が残る（適用したときと同じ範囲を逆向きに張り替える。§4.1）。

解除の前に MOD の NPC と施設を世界から取り除く（`modnpc.purge` / `modfacility.purge`）。
保存の共通フックだけ消えて世界に残ると、次の保存でセーブ（施設は世界の骨格にも）に書き込まれる。
取り除くのと解除するのは、メインスレッド（Kivy の Clock）で続けて行う。
注入のリモートスレッドから世界の辞書を書き換えると、メインスレッドの反復と重なりうる（§6.2）。
メインスレッドが実行しないまま 10秒たつごとに、メインループの状態を見る。
Kivy の `EventLoop` が回っている（`quit` が立たず `status` が `'started'`）なら、メインスレッドは別の処理の中に居るだけ。
その場では行わずに待ち続ける（行うと、メインスレッドと同時に世界を書き換える）。
ログにはメインスレッドが今いる関数を出す。
メインループが止まっていた（ゲームが終わる途中）か、5分待っても実行されなかったら、何も解除せずに中止して `bootstrap.log` に失敗を残す。
中止した後に Clock が呼んでも走らない。
注入のツールはリモートスレッドを30秒しか待たないので、それより長い待ちは「解除の完了待ち」と出る。
期間・日数の望み・値段のレジストリ（§3.3.2〜§3.3.4）も空にする。

完全に元通りにはならない。
戻らないのは `on_ready` で既に起きた副作用 / MOD がゲームの状態そのものに書いた値 / MOD が起動したスレッドや Clock の予約。
MOD なしのゲームで確かめたいなら、注入せずに起動し直すのが確実。

### 3.11 書き込み先（`out/` と `state/`）

配布フォルダ直下に書いてよい場所は3つ。
役割で分けてあり、混ぜない。

| 場所 | 何が入るか | 消すと |
|---|---|---|
| `settings/` | 設定したこと（MOD の設定・GUI の覚え書き・デバッグモード） | 既定に戻る |
| `out/` | MOD が出力したもの（ログ・リコン成果物・`status.json`） | 何も起きない |
| `state/` | MOD が持つ永続データ（進行中の道中・依頼の出所・NPC の記録） | 遊びが巻き戻る |

```python
log_path     = ctx.out_path("road_travel.log")     # 追えればよい記録
journey_path = ctx.state_path("road_travel.json")  # 続きに要るデータ
```

判定は「消されたときに何が起きるか」で行う。

`out/` が両方を兼ねると、性質が逆なので次の問題が起きる。

- 不具合報告で「`out/` を消してから再現してください」と言えない
- 世代管理が「対象は `*.log` だけ」という但し書きだけで永続データを守ることになる
- ログのつもりで消したものが遊びの続きになる

セーブへ書かず `state/` に持つ理由は、次のどちらか。

- セーブの構造を壊さずに足せない（NPC は33項目の並びが決まっている。GAME.md §2.23）
- 足しても往復で残る保証が無い（`Quest` が独自キーをコピーするかは読めない）

どちらも「ゲームのデータを汚さない」ための判断で、その代わりに置き場所の責任がこちらへ来る（MOD が足したものは MOD が片付ける）。

置き場所を分ける前に遊んでいた人のデータは `ctx.state_path()` が拾う（`state/` 側に無くて `out/` に同じ名前が在れば1度だけ移す。両方には残さない）。

> 他の MOD が持っているデータを読むときは、フォルダを作らないこと。
> `ctx.state_path()` は親を作るので、`os.path.join(ctx.state_dir, ...)` で組む
> （相手を OFF にしている人の `state/` に、使われない空のフォルダを置かないため）。

`state/` に書く MOD は、置き場所を `mod.json` の `"state"` で宣言する（`state/` からの相対。`/` 区切り）。
設定画面で MOD の行を右クリックしたときの「state/ を開く」が、ここに書いたもののうち在るものを開く。
置き場所はコードの定数で決まり、フォルダ名とも一致しない（`320_guild_adventurer_recruit` は `adventurer_recruit`）ので、GUI は推測しない。

```json
"state": ["town_factions_ledger", "town_factions"]
"state": ["musics/battle"]
"state": ["road_travel.json"]
```

書くのは自分が持つものだけ。
読むだけの相手の保存データ（`403_` の `npc_profiles`）と、ローダの共有の保存データ（`modfacility`・`modnpc`・`choices`）は書かない。
`check_mods.py` は、外へ出る宣言と、区切った各要素が MOD のソースに文字列として無い名前（打ち間違い）を問題に数える。

世界名だけのキー（`<世界>.json`）で持つ保存データのうち、中身がセーブと同じ寿命のもの（その主人公との会話から覚えたこと・その主人公の通算日数）は、`"state_lifetime"` で `"save"` と宣言する。
新しい主人公を始めたとき、ローダがその世界の世界名だけの保存データも退避する（§5.4「新しい主人公を始めたときの退避」）。
書かなければ `"world"`（世界ごとの設定。退避しない）。
周回のキー（`<世界>×<主人公>`）のファイルは、宣言が無くても退避する。

```json
"state": ["npc_profiles"],
"state_lifetime": {"npc_profiles": "save"}
```

ローダは世界名だけのファイルの中身を見ないので、設定（`130_` の通貨の単位）か記録（`311_` の人物像）かを名前から見分けられない。
だから MOD に宣言させる。
`check_mods.py` は、`"state"` に無い名前と、決まった値（`save` / `world`）以外の値を問題に数える。

#### 3.11.1 書くときは `ctx.write_json()`、読むときは `ctx.read_json()` を通す

`open(path, "w")` で残すデータを書かないこと。
開いた時点でファイルを切り詰めるので、書いている途中で落ちるとその瞬間に中身が壊れる。
読む側は壊れた JSON を `{}` にフォールバックするのが普通なので、消えたことに気付けないまま次の更新で上書きされる（NPC の記憶なら1人ぶんだけが書かれ、他が全員消える）。

読み側にも同じ規則がある。
単純な `open` + 広い `except` で `{}` にフォールバックすると、「無い（初回・正常）」と「在るのに読めない（一時ロック・外部破損）」の区別が消える。
後者をフォールバックしたまま次の書き込みをすると、`write_json()` が壊れない書き方でも、空に近い正本を作ってしまう。
`ctx.read_json()` は前者だけを記録なしで `default` にフォールバックし、後者は記録してからフォールバックする（消えたことを後から追えるようにするため）。

BOM 付きの UTF-8 も読む（`utf-8-sig`）。
保存データと設定は手で直せるので、エディタが BOM を付けて保存することがあり、読めないと `default` から作り直して上書きしてしまう（`339_` の保存データで発生した）。
書くほうは BOM を付けない。
設定の `mod_settings.json`・`loader.json`、設定画面の `modtool.read_json`、GUI の `config.json`・`load_order.json` の読み込みも同じ。

書き込みは次の順に行う。
隣に書くたび別の名前の一時ファイル（`名前.<印>.tmp`）を書く → `flush` + `fsync` でディスクまで書き出す → `os.replace` で差し替える。
一時ファイルの名前を固定すると、同じ path へ2本が同時に書いたときに片方の書きかけが正本に入る。
Windows で読み手が正本を開いている間の `PermissionError` は、差し替えを短く数回やり直す。
2つ目を省くと電源断で「差し替えは済んだが中身は空」になりうる。

例外を送出しない（成否は戻り値で返る）。
呼ぶのはゲームのスレッドの中で、書けないことよりゲームを巻き込むことの方が困るため。

| 場面 | 使うもの |
|---|---|
| 残すデータ（`state/`） | `ctx.write_json()` / `ctx.write_text()`、読むのは `ctx.read_json()` |
| ログの追記（`out/`） | `ctx.logger()`（§3.11.2）。1行ずつ足すだけなので tmp→replace は通さない |
| GUI の操作の結果 | 例外にする（`config._save_settings_json` / `gui.write_order`）。GUI がダイアログに出す。False を返すだけだと、保存されていないのに保存されたように見える |

#### 3.11.2 MOD 専用のログは `ctx.logger()` で作る

```python
write = ctx.logger("quest_offer.log")                # [時刻] 本文
write = ctx.logger("bgm.log", tag="[BGMFIX]")        # [時刻] [BGMFIX] 本文
write = ctx.logger("item_detail.log", stamp=False)   # 本文だけ
```

| 引数 | |
|---|---|
| `tag` | 時刻と本文の間に挟む（区切りの記号も込みで渡す）。角括弧の形と区切りの形が両方使われていて、どちらも実機の記録として GAME.md / VERIFICATION_LOG.md に引用されている。体裁を揃えると、その引用が次のプレイのログと一致しなくなる |
| `stamp` | 時刻を付けるか（既定 True） |
| `label` | 書けなかったときに `modloader.log` へ出す名前。既定は MOD のフォルダ名 |
| `cap` | この関数からの書き込みをこの行数で打ち切る。毎フレーム呼ばれる場所からの記録用。数は `span` の期間だけ持つ（既定では apply のたびに 0 へ戻る）。注入をまたいで数え続けたいものには使わない |
| `dedup` | 直前と同じ本文なら書かない。結果が変わったときだけ1行出る。会話の LLM は1ターンに何度も回るので、注入の結果を毎回書くとログが会話で埋まる。`cap` は「N 行で打ち切る」、こちらは「変わるまで書かない」 |
| `unrepeated` | この `span` の中で前に書いたどの本文とも同じなら書かない。`dedup` は直前の1行とだけ比べる。設定の要約のような定型の行用。覚えは件数で打ち切らないので、毎回違う本文が来る記録には使わない（鍵ごとに1回なら `ctx.once`） |
| `cap_notice` | `cap` を超えた最初の1行の代わりに1回だけ書く行（「以降は書かない」の知らせ）。`tag` と時刻は付く。`cap` の枠も `unrepeated` の覚えも使わない。既定は何も書かない |
| `span` | `cap` の数・`unrepeated` の覚え・`dedup` の直前の本文を持つ期間。既定の `"apply"` は作った関数ごと（apply のたびに作り直す）。`"injection"` は注入の間ずっと（下の段落）。ほかの値は `modloader.log` に WARN を出して `"apply"` で動く |
| `span_key` | `span="injection"` で、同じ MOD・同じ `name` の記録を別々に数えたいときの呼び分けの鍵。既定は None |

判定の順は `dedup` → `unrepeated` → `cap`。
書かなかった行は `cap` に数えないので、`cap=10, dedup=True` は「変わった行を 10 行」になる。
`dedup` と `unrepeated` が比べるのは、時刻と `tag` を付ける前の本文。

```python
summary = ctx.logger("my_mod.log", span="injection", unrepeated=True)   # 設定の要約。当て直しで並び直さない
note = ctx.logger("my_mod.log", cap=200, span="injection",
                  cap_notice="note: 200 行を超えたので以降は書かない")
```

`span="injection"` が要るのは、1回の注入で boot が何度か走るから。
保留した対象が後から現れると、ローダは同じ注入のまま boot をもう一度走らせて当て直す（§3.4）。
既定の `"apply"` では apply のたびに関数を作り直すので、当て直しのたびに `cap` が満タンに戻り、設定の要約が同じ文面で並び直す。
`"injection"` の覚えはローダのモジュール変数に (MOD, `name`, `span_key`) の鍵で置く。
遅れて当て直す boot は同じモジュールの `boot()` を呼ぶので覚えが残り、前の boot で作った関数とも同じ覚えを使う。
手で注入し直すと、ローダは `sys.modules` から外されて読み直されるので、覚えは空に戻り、`cap` も数え直す。
注入はふつうログの世代送りの境目なので（§1.5）、新しいログの頭に要約がもう一度書かれる。
世代送りを切っているとき・`--unload` の後・watcher が既に動いていたゲームへ注入し直すときはログが続くので、同じ行が同じファイルにもう一度出る。
注入をまたいで覚えたいものは、MOD が `sys` に置いた入れ物で持つ（`state.process_store`。§5.4）。

MOD が `LOG_LIMIT` 行と件数の知らせを自前で数える形、`sys` に置いた集合で「前に書いた設定の行」を覚える形の代わりに使う。
写しは数を `sys` に置いていたので、手で注入し直した後の新しいログに1行も出なかった。

一度しか出さない警告は `ctx.warner()` で作る（行き先は `modloader.log`。起きているのは MOD の異常ではなくゲーム側の形が想定と違うことなので、共用のログでよい）:

```python
warn_once = ctx.warner("party expand")
warn_once("no_hud", "HUD が見つからない")   # 同じキーの2回目からは何もしない
```

行き先を MOD 自身のログにしたいときは `ctx.once()`。
毎フレーム・1手ごとに来る所からの「見つからない」「当てられない」の記録用:

```python
warn_once = ctx.once(write, prefix="WARN ")                 # write は ctx.logger の戻り値
warn_once(("area", area_id), "cannot place the house in {}".format(area_id))   # 鍵と本文を分ける
note_once = ctx.once(write, limit=200)
note_once(line)                                             # 本文を省くと鍵そのものが本文
warn_once.forget(("area", area_id))                         # 直ったら次にまた出す。鍵を渡さなければ全部
```

| 引数 | |
|---|---|
| `write` | 書く関数。1引数で呼ぶ |
| `prefix` | 本文の前にそのまま付ける文字列（区切りの空白も込みで渡す） |
| `limit` | 覚える鍵の数の上限。超えたら覚えを全部捨ててから覚え直す。既定は無制限 |
| `store` | 覚えを置く集合。既定は新しい集合（この関数が生きている間だけ覚える）。注入をまたいで覚えたいときは、MOD が `sys` に置いた集合を渡す |

戻り値の関数は書いたら True、覚えていた鍵なら False を返す。
鍵は本文と別に渡せるので、本文に毎回変わる数を含めても理由ごとに1回で済む。
鍵はハッシュできる値（文字列・タプル）にする。
覚えは書く前に付ける。
`write` が投げたら `modloader.log` に残して False を返し、覚えは残す（書けない行を毎回書きに行かない）。
`fn.seen` は覚えの集合そのもの。
`ctx.logger(dedup=True)` と違い、2種類の行が交互に来ても溢れない。
MOD が `set` と `if key in noted` で書いていた note_once / warn_once の代わりに使う。

書けなくても例外にしない。
ロックは中に持っているので、別スレッドから書く MOD も自分で掛けなくてよい。

後から数えるための記録は `ctx.jsonl()`。
1行1件の JSON を `out/` へ足す:

```python
record = ctx.jsonl("event_roll.jsonl")
record({"at": "...", "roll": 12, "target": 15})
```

`logger()` は読む文、`jsonl()` は数える表。
測った結果を機械で読み直すので体裁（時刻・タグ）は付けない。
`default=str` を通すので、JSON にできない値が来ても行ごと失われない（probe が拾うのはゲームの生の値で、何が来るか決まらない）。
`*.log` と同じく注入のたびに1世代送られる（§1.5）。

MOD のログはローダのログ（`ctx.log`）と分ける（`modloader.log` は全 MOD の共用なので、混ぜると1本を追うのに他の全部を読むことになる）。

> ログの関数を MOD ごとにコピーすると書式が枝分かれする（時刻付き・タグ付き・時刻なし・ロック付きの4通りになっていた）。
> コピーして回るものはローダの共通部品にする（§3.2.3）。

### 3.12 MOD 同梱の設定画面（`"tool"`）

§3.8 の設定は「1行に収まる値」しか宣言できない（§3.8.2）。
曲の一覧から選ぶ・他のセーブを読んで NPC を選ぶ、のような設定は、MOD が自分の画面を持つほうが分かりやすい。
`mod.json` に `"tool"` を宣言すると、ローダの設定画面の「設定…」がその MOD では宣言の設定ダイアログの代わりに同梱の画面を開く。

```json
"tool": {"entry": "tool.py",
         "label": {"ja": "戦闘BGMを選ぶ", "en": "Choose battle BGM"},
         "note":  {"ja": "…", "en": "…"}}
```

| 項目 | 内容 |
|---|---|
| `entry` | MOD フォルダからの相対パス。必須（無ければ宣言ごと無視して WARN） |
| `label` / `note` | 表示用。片方の言語しか無ければもう片方で埋める（`name` と同じ） |
| 開き方 | `gui.py` が `[sys.executable, <MOD>/tool.py]` を別プロセスで起動する。`cwd` は MOD のフォルダ |
| 渡すもの | 環境変数。`IML_ROOT`（配布フォルダのルート）/ `IML_STATE_DIR` / `IML_GAME_DIR`（未設定なら空）/ `IML_MOD_SETTINGS`（`mod_settings.json` のパス） |
| `"settings"` との関係 | 両方宣言してよい。ただし「設定…」はツールを開くので、宣言の設定もその画面で扱う（どのツールも `modtool.save_settings` で同じ `mod_settings.json` に書く。在るのに読めないファイルには書かない。中で `config.load_store_for_write` を通すので、壊れたファイルを空と取り違えて他の MOD の設定を消さない） |
| 一覧の「設定」列 | `settings` か `tool` があれば ○/● が付く |

別プロセスにするのは、GUI が「MOD のコードを import しない」（`gui.py` 冒頭）を守るため。
環境変数で渡すのは、ツール側の引数の書式を縛らないため。
ツールは普通の tkinter スクリプトでよい。

直接起動（`python runtime/mods/322_battle_bgm/tool.py`）もできるようにしておく。
環境変数が無いときは自分の位置と `settings/gui.json` から場所を組む。

#### インフラは `tools\modtool.py` にある。ツールは `MOD_DIR` を渡すだけ

どのツールも最初に同じことをする。
場所を決め、設定を読み、ウィンドウの大きさを復元し、配色を借り、保存のときに壊れない書き込みをする。
6本にコピーした状態ではずれが生じた（§3.2.3 の表）。

| 要ること | 呼ぶもの |
|---|---|
| 場所 | `modtool.locate(MOD_DIR)` → `(root, state_dir, game_dir)` |
| 設定の名前と既定値 | `modtool.defaults(MOD_DIR)` / `decls(MOD_DIR)`（`mod.json` の `"settings"` が唯一の出所） |
| 設定の読み書き | `modtool.load_settings(root, MOD_DIR)` / `save_settings(root, MOD_DIR, values)` |
| ウィンドウの記憶 | `modtool.restore_window(root, MOD_DIR, win)` / `save_window(root, MOD_DIR, win)` |
| 壊れない書き込み | `modtool.write_json(root, path, data)` |
| 読み込み | `modtool.read_json(path)`（無い・壊れた・辞書でないファイルは空の辞書） |
| 書く前の確かめ | `modtool.json_unreadable(path)`（在るのに辞書として読めなければ真。`read_json` が空として返した中身を土台に書き戻さないため、真なら書かない） |
| 配色と書体 | `modtool.setup_theme(win, root)`（戻り値は `gui` モジュール。他も借りられる） |
| ディスクのセーブ | `modtool.saves_module(mod_dir=MOD_DIR)`（＝`instantale_modloader.saves`） |
| 曲の試聴 | `modtool.preview_bar(parent, pick)`（▶ 試聴 / ■ 停止の一行。`pick()` が `(絶対パス, 名前)` を返す。鳴らすのは Windows の MCI で、mp3 と wav が鳴る。鳴る曲は1つなので1ウィンドウに1本） |
| 宣言の設定の画面（窓・題・下の欄の枠） | `modtool.SettingsWindow(MOD_DIR, geometry=, minsize=, subtitle=)`。中身は `win.outer` に置き、`win.form(parent, keys)` で宣言から入力欄を組む。最後に `win.finish(get_values, set_values)` |
| 設定の出し入れと下の欄（既定に戻す・保存・閉じる・未保存の確認） | `modtool.SettingsFooter`（`win.finish` が作る。窓を自分で組む道具は直に使う）。画面に置いていない項目はファイルの値のまま保存する。独自の保存物は `before_save` / `after_save` / `extra_dirty` で足す |
| 宣言から組む入力欄・縦にスクロールする枠 | `modtool.Form(parent, decls, note_of)` / `scrollable(parent)` |
| `state\` の控えを読む頁 | `modtool.RecordsPage(notebook, window, state_dir, dirname, describe)` / `state_files(state_dir, dirname)` |
| 文の欄（`tk.Text`）の配色 | `modtool.text_style(theme)`（`win.text_style()`） |
| 閉じるとき・切り替えるときの未保存の確認 | `modtool.close_window(win, root, MOD_DIR, dirty, save)` / `confirm_unsaved(win, dirty, save, 問い)`（`save()` は保存できたら真を返す） |

`modtool` は状態を持たない（`MOD_DIR` は毎回引数）。
オフラインの検査が1プロセスで複数の `tool.py` を読み込むので、持つと2本目が1本目の場所を使ってしまう。

ツールの先頭に書くコードは次のとおり:

```python
MOD_DIR = os.path.dirname(os.path.abspath(__file__))
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # 見つかった最初の候補で止める（両方を先頭へ足すと、後の3つ上が IML_ROOT より先になる）
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import modtool  # noqa: E402
```

3つ上のフォールバックは省略できない。
`IML_ROOT` が指す先に `tools\` が無い場合（オフラインの検査は `runtime\` だけの仮フォルダを渡す）と、環境変数の無い直接起動の両方がここを通る。
`_IML_ROOT` が空のとき候補に入れないのは、`os.path.join("", "tools")` が相対 `"tools"` になり、`cwd` が MOD フォルダなので MOD 自身が `tools\` を持つと誤ってそちらを読むため。

`modtool.py` は `make_dist.bat` の、ファイル名を列挙した許可リストで配布物に入る。
`tools\` に新しいファイルを足すときはそこへ1語足すこと。
忘れると手元と CI は緑のまま、配布 zip でだけ「設定…」が何も開かない。

#### 土台を触ったら `tools\check_tool_screens.py` で開いてみる

```
python tools/check_tool_screens.py              開いて撮る（python と pythonw の両方）
python tools/check_tool_screens.py --window     ウィンドウの記憶の往復（最大化して閉じて開き直す）
python tools/check_tool_screens.py --only 322   名前に 322 を含む MOD だけ
```

`modtool.py` か `instantale_modloader.saves` を触ると10画面すべてに効くのに、`tools\tests\` の検査はこの経路を通らない:

- 起動は別プロセスで、渡すのは環境変数だけ。
  `import` では通らない
- 配布物のローダは `pythonw` で走る。
  `sys.stderr` が `None` なので、そこへ書く経路が在ると無反応で終了する（traceback がどこにも出ない）。
  だから両方で試す
- ウィンドウが組めても中身が空、という壊れ方がある

対象は `discover()` が `"tool"` を宣言していると返した MOD（§1.3）。
ツールが増えても書き足すところは無い。
スクリーンショットは `out\tool_screens\`（消してよい）。

機械が判定するのは「出たか・落ちなかったか・寸法が壊れないか」までで、中身が入っているか・崩れていないかはスクリーンショットを目で見る。
`tools\tests\test_*.py` に置いていないのは、あちらが「ゲーム不要・短時間・CI が全部走らせる」名前空間で、こちらは画面が要り、数分かかり、`--window` が本物の `settings\gui.json` を書く（退避して戻す）ため。

> `131_sharp_portrait` も同じ契約で、既存 NPC の顔の一括切り直しをこの画面に持つ（設定もそこで扱う）。

#### 3.12.1 設定を2段階にする（一括とワールド個別）

世界ごとに違う値を持たせたい設定は、`mod.json` の宣言（§3.8）を残したまま
同梱の画面（`tool.py`）にもう1段階足す。
宣言した値が全ワールド共通の一括設定で、画面の「ワールド個別設定」タブがその世界だけの上書きになる。

| 段階 | 効く範囲 | 置き場 |
|---|---|---|
| 一括設定 | 全ワールド | `settings\mod_settings.json`（他の MOD と同じ） |
| ワールド個別設定 | その世界だけ | `state\<MOD 専用の名前>\<世界名>.json`（`state.WorldStore`。§3.11） |
| セーブと同じ寿命のもの（建物・契約・帳簿） | その世界のその主人公だけ | `state\<MOD 専用の名前>\<世界名×主人公名>.json`（`state.playthrough_key`。§5.4） |

- 個別の保存データには一括設定と違う項目だけ書く。
  全部同じならファイルを消す。
  一括設定を後から変えたとき、触っていない項目が古い値に固定されない
- 世界の見分けは `state.world_key(app)`。
  フォルダ名でもセーブのファイル名でもない（§3.11 と GAME.md §2.7）
- 一括設定をモジュールの外（`sys` など）に固定しない。
  ローダは注入のたびにモジュールを作り直す（`module_from_spec` → 設定の注入 → `apply`）ので、宣言の値はそのモジュールのグローバルにだけ在る
- 重ねるのは MOD が自分の出口で行う。
  世界が変わったかを見て、変わったときだけ保存データを読み直す（`130_` は `tr` から呼ばれるので、変わっていない場合は辞書引き1回で抜ける）
- ゲームの中で重ねるときは、`state.WorldSettings`（§5.4）が読み直し・型の照合・反映をまとめて持つ

この形は `324_place_bgm`（曲）・`130_currency_unit`（通貨の表記）・`314_area_move_custom`（日数・料金・文言）・`332_training_custom`（訓練所の代金と期間）の4本が同じ。

`130_`・`314_`・`332_training_custom` の画面は宣言駆動で MOD 固有のコードが無い（`mod.json` の `name` / `description` / `settings` しか読まない）ので、画面の本体は `tools\modtool.py` の `world_settings_main(MOD_DIR)` に置いてある。
3本の `tool.py` はそれを呼ぶだけのシムで、`__file__` 以外に何も書かない。
3本は同じファイルで、`tools\tests\test_world_settings_tool.py` が `filecmp` で同一性を、`test_modtool.py` が中身を検査している。

次に要るときも `tool.py` をコピーせず、シムを1枚置いて `world_settings_main` を呼ぶこと。

設定の2段階に加えて見るだけのタブが要るときは、`build_world_settings_window(MOD_DIR, extra_tabs=関数)` にタブを足す関数（`関数(tabs, root_dir)`）を渡す。
ウィンドウ・保存・世界の選び方は共通のまま、MOD は自分のタブだけを書く。
`128_item_image_variety` が画像の一覧に使っている（`tools\tests\test_item_image_tool.py`）。

1行の値を表で編集したい項目には `build_world_settings_window(MOD_DIR, editors={設定名: 関数})` を渡す。
`関数(親, StringVar)` が返す部品を入力欄の代わりに置く。
値は `StringVar` の文字列のままなので、2段階の保存と差分は変わらず働く。
`345_date_display` の暦が使っている（1年の日数・月数・月ごとの表で `MONTHS` の1行を編集する）。

シムで足りないのは項目が表の形をしているとき。
`331_facility_investment` は種類6×3項目＋共通5の 23 項目で、1列に並べると読めないので、種類を行・項目を列にした独自の画面を持つ（`tool.py`）。
土台（場所・宣言・読み書き・ウィンドウの記憶・配色・共通項目の入力欄 `Form`）は `modtool` を借り、コピーしたのは表の組み立てだけ。
本体が読まない段階は出さない（ワールド個別のタブは無い）。
`state\` の保存データのフォルダ名は `modtool.state_dirname(MOD_DIR)`（番号を除いたもの）が決めるので、MOD 側に書くことは無い。

---

## 4. Nuitka 環境の制約

### 4.1 効くもの・効かないもの

**効く**: `mod.func = new`（コンパイル済みコードもグローバルはモジュール辞書経由で引く）/ `Cls.method = new`（Nuitka のクラスは通常の `type`）。

**効かない・要注意**:

- `from x import y` で他モジュールに複製された束縛。
  `patch()` / `wrap()` は既定で `alias_scan=True` にしてあり、同一オブジェクトを指すグローバルをスキャンして再束縛する。
  これが無いと「`x.y` は直したのに呼ばれ続ける」が起きる（Kivy の `wm_pen` / `wm_touch` が実例で、修正はどちらも複製束縛側から呼ばれる）
- 単一のコンパイル済み関数内でローカル解決された呼び出し → 到達不能。
  呼び出し元の関数ごと差し替えること

張り替えを探す範囲は絞ってある（既定はゲーム自身のモジュール＋対象と同じトップレベルパッケージ）。
配布物には約4200のモジュールが入っているので、全件を走査するとコストが積み上がる（再適用は最大8回ある）。
同じオブジェクトを指しているだけの無関係な名前まで張り替わる。
対象のトップレベルを足しているのは、ゲーム以外を狙うパッチのため（`kivy.input.providers.wm_common` の複製束縛は kivy の中にある）。
全部を走査したいときは `alias_scan="all"` を明示する。
走査は `patch.loaded_modules` で名前を先に写し、範囲に入るモジュールだけを引く（§2.3）。

### 4.2 テストで identity 比較を使わない

`alias_scan` は古いラッパーを指す変数を張り替えるため、テスト側が持っている `__main__` のグローバルまで張り替えられる（`__main__` は `GAME_TOPLEVEL` に入っていて、直接実行時の `__main__` はテスト自身）。
`Cls.method is not before` は成立しない。
確かめるべきは連鎖の段数と呼び出し結果。

### 4.3 テストのクラスをグローバル名から派生させない

直接実行時の `sys.modules['__main__']` はテスト自身なので、`main.InstantaleApp = app_cls` はテストのグローバル名を書き換える。
`type("InstantaleApp", (InstantaleApp,), {})` と書くと、2回目以降は前回の派生クラスから派生する（前のテストのフックが積み上がって、同じ処理が何度も走る）。
派生元は `BASES` のような表に保存しておく。

---

## 5. 共通部品

実機で確かめた「ゲームがどう動いているか」はここに集約する。
同じ発見を MOD ごとに書き直さないこと（片方が古くなり、8件の反映漏れが生じた）。
MOD に残すのはその MOD の設計判断だけ。

### 5.1 `instantale_modloader.ui`

#### 5.1.1 組み立て

`Screen` は `apply()` の中で1つ作ってクロージャに持つ:

```python
from instantale_modloader import ui

MARK = "mod_my_action"        # モジュール直下に置く（他の MOD と別の文字列にする）

def apply(ctx):
    write  = ctx.logger("my_mod.log")
    screen = ui.Screen(ctx, write, tag="my mod", mark=MARK)
```

| 引数 | 何を渡すか |
|---|---|
| `ctx` | そのまま渡す（例外を `ctx.log_exc` に流すため） |
| `write` | この MOD 自身のログ関数（`ctx.log` とは分ける。§3.11.2） |
| `tag` | ログと例外の見出し |
| `mark` | 自前ボタンに付けるマークのキー。MOD ごとに別の文字列にする |

`mark` は2か所にあるので混同しないこと。
`Screen(mark=...)` がボタン辞書のキーで、`button(mark=...)` がその値:

```python
entry = screen.button("依頼を受ける", mark="offer")
# → {'text': '依頼を受ける', 'spec': PhaseSpec(...), 'mod_my_action': 'offer'}
screen.mark_of(entry)        # 'offer'（自分のボタンでなければ None）
```

キーを他の MOD と共有すると、相手の `on_button_press` が自分のボタンの押下を横取りする。
同梱 MOD が使っているキーの一覧はここには置かない（増えるたびに古くなる）。
同じ名前を2本が使えば `tools/check_mods.py` が止め、意図して共有するなら `mod.json` の `"shares"` で宣言する（§3.2.3）。

マークのキーは `ui.MARK_PREFIX`（`mod_`）で始めること。
残ったボタンの掃除（`prune_stale`）は、「他の MOD が今その場に出しているボタン」をこの接頭辞だけで見分ける。
接頭辞の違うマークを使うと、その MOD のボタンは他の MOD の掃除で消される。

#### 5.1.2 自前の選択肢を出して押下を拾う（最小の流れ）

`app` は `apply()` の時点ではまだ存在しない（`ui.find_app()` で引くか、フックの `self` を使う）。

```python
    # 1. ボタンを作る。cls_name を省くと無害な JustSetButtonToNormalPhase が付く
    entry = screen.button("依頼を受ける", mark="offer")

    # 2. 差し替えて描画する。Clock 経由なので「次のフレーム・メインスレッド」で行われる
    screen.apply_buttons(app, [entry, cancel], "confirm")

    # 3. 押下は文字列ではなくマークで横取りする
    @ctx.wrap("__main__:InstantaleApp.on_button_press", safe=True)
    def on_button_press(orig, self, *args, **kwargs):
        index  = args[0] if args else None
        action = screen.mark_of(ui.pressed_entry(self, index))
        if action is None:
            return orig(self, *args, **kwargs)   # 自分のボタンでなければ元の関数を呼ぶ
        # 4. 自前フェーズを起こすなら start_phase（PhaseSpec には載せない）
        screen.start_phase(self, MyPhase(self), "依頼を受ける")
        return None
```

判定を文字列でやらないのは、同じ表示文字列のゲーム側ボタンを巻き込まないため。
UI を触る処理は `screen.schedule` / `apply_buttons` を通す（Clock 経由 ＝ 順序とスレッドが同時に片付く）。
Clock から呼ばれる処理で例外を外に出すとゲームを巻き込むので、自前のコールバックは `screen.guarded(fn)` でラップする。

#### 5.1.3 よく使う操作

```python
entry = screen.button("依頼を受ける", mark="offer")    # 無害な既存 spec を持たせる
screen.apply_buttons(app, [entry, cancel], "confirm")   # 次のフレームで差し替え＋描画する
screen.start_phase(app, MyPhase(app), "依頼を受ける")   # process_choice に乗せる
screen.run_phase(app, "依頼を受ける", accept, quest_id, acting=(state, "busy"))   # 処理の関数だけ渡す
screen.end_conversation(app, end_entry, follow_up, end_text="<行動: …>")
screen.when_idle(app, then, cancel_if=..., proceed_on_timeout=True)
screen.busy_on(app) / screen.busy_off(app, restore=False)   # 「…」の待機表示
screen.paint(app) / screen.paint_party(app) / screen.refresh(app) / screen.say(app, text)
```

| 関数 | 何をするか |
|---|---|
| `apply_buttons` | `Clock.schedule_once(..., 0)` 経由で `app.buttons` を差し替え、`refresh` と `paint` まで行う |
| `paint` | `display_button_load(0)` と `hud.update_button_texts` の2つを呼ぶ。後者は、ゲームと同じく HUD の `button_texts`（ListProperty）に入れて見張りに塗らせる（値が今と同じとき・読めない HUD では直に呼ぶ）。直に呼ぶだけだと `button_texts` が古いまま残り、所持品やクラフトの画面を閉じたときのゲームの塗り直しで前の文字に戻り、`choices_painted` も揃わない（VERIFICATION.md §3.134）。入れる字はゲームと同じく1つずつゲームの訳の表に通す（`ui.painted_texts`。1.24.0）。前は生の字を入れていて、英語表示でページ送りの枠が `次` / `戻る` のまま出た（VERIFICATION.md §3.152）。`hud not found` は HUD の構成が変わった合図。待機中（`is_button_enabled` が False）は `display_button_load` を呼ばない（呼ぶたびにゲームの点送りが1本増える。GAME.md §2.4） |
| `paint_party` | 仲間欄を描画し直す。パーティを増減させたら最後に呼ぶ |
| `start_phase` | 自前フェーズを `PhaseSpec` に載せずに開始する。待機中なら回っている点送りを外してから（`process_choice` が自分で1本始めるので、残すと2本になる。GAME.md §2.4） |
| `run_phase` | `execute(choice_text)` が `fn(app, *args)` を呼ぶ使い捨てのフェーズを作り、`start_phase` に渡す（下の段落）。MOD が `execute` だけを持つ自前のフェーズのクラスを書いていた形の代わりに使う |
| `end_conversation` | 画面のボタンの args をコピーし `end_text` だけ差し替えて閉じ、閉じ終わってから続きを実行 |
| `when_idle` | `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` を監視する。手が空いてから `settle` 待つ間もプレイヤーは押せるので、走らせる直前にもう一度見て、塞がっていれば監視に戻り、`cancel_if` が理由を返せば取り消す。直前に見ないと、売買のウィンドウの上から会話が始まり、ウィンドウを閉じると開く前の選択肢が戻って、会話が閉じられないまま「出る」で立ち絵が付いてくる（`300_`） |
| `busy_on` / `busy_off` | LLM を待つ間の待機表示（ゲーム自身と同じ形。GAME.md §2.4）。点はゲームが送る。こちらはフラグを下ろし、回っていなければ1回だけ回し始める。枠に点が出ていればその点を一覧に書く（ゲームが待機を終えた直後の塗りも点になる）。直に触るのはフラグと一覧だけなので、ワーカースレッドからも呼べる。`busy_off(restore=False)` は「この後すぐ別の画面を出す」経路用。ゲーム自身の `execute` の中（押された選択肢の処理の途中）では、ゲームが点を出した後に重ねない。ゲームがフラグを下ろして点を送っている最中なので、`busy_on` は下ろされたフラグを覚え、`busy_off` がそれを戻し、画面が出た後も選択肢が押せないまま残る（`918_` の DOC.md §2.5）。ゲームが点を出す前に待つラッパーでは出す。売買の `execute` の入口がそうで、ゲームの点は中の `shopping_start_method_1` から出るので、出さないと入口で LLM を待つ間も選択肢が見えたままになる（`341_`。VERIFICATION.md §3.114） |

`Screen` の操作はゲームのスレッド（Kivy のメインスレッド）から呼ぶこと。
`when_idle` は1回目の状態確認を、`end_conversation` は `app.process_choice` を、呼んだスレッドでその場で行う（`Clock` に載るのは2回目以降の監視と、その後の実行）。
背景スレッド（§5.5）から画面を触りたいときは `screen.schedule(fn)` を挟む。
`apply_buttons` だけは中身を全部 `schedule` に載せてあるので、この制約が無い。

`run_phase(app, choice_text, fn, *args, label=None, acting=None, busy_off_on_error=False, on_error=None)` の決まり:

| 引数・戻り値 | |
|---|---|
| `fn(app, *args)` | ゲームの別スレッド（`execute` の中）で呼ばれる。戻り値が `execute` の戻り値になる。`choice_text` も要るなら `args` に入れる |
| 例外 | ゲームへ抜けさせず、`ctx.log_exc("<tag>: phase '<label>' failed")` に残して None を返す。`label` を省くと `fn` の名前 |
| `acting=(dict, 鍵)` | `fn` の間だけ `dict[鍵] = True` にし、終わったら投げても False に戻す（連打よけ。2発目を捨てる判断は押下の側に書く） |
| `busy_off_on_error` | 真なら、投げたときに `busy_on` の待機表示が出ていれば解く |
| `on_error(app)` | 投げたときに呼ぶ。その中の例外も残して握る |
| 戻り値 | `start_phase` と同じ（`process_choice` に渡せたら True） |

`process_choice` が使えないときは `fn(app, *args)` をその場で直に呼ぶ。
この道では `acting` と失敗の手当てを通さない（自前のフェーズの写しの `fallback` と同じ）。
ログに出るフェーズのクラス名は `_RunPhase` になる。

読み取り系:

```python
ui.spec_cls_name(entry) / ui.spec_args(entry) / ui.pressed_entry(app, index)
ui.conversation_partner(buttons) / ui.find_spec_button(...) / ui.guard_encounter(buttons)
ui.find_app() / ui.find_hud(app) / ui.cls_of(...) / ui.IDLE_SIGNALS / ui.SAFE_CLS
ui.current_area(app) / ui.world_areas(...) / ui.nodes_of(...) / ui.facilities_of(...)
ui.find_guild(area) / ui.find_facility(area, id) / ui.facility_name(app, facility)
ui.facility_type_of(...) / ui.GUILD_FACILITY_TYPE
ui.current_facility(app)      # いま居る施設。`player.location` が id の文字列でも引き当てる。引けなければ None
ui.facility_owner(app, facility=None)   # 施設の主 (主の id の文字列, 人物)。主が居なければ (None, None)
ui.area_size(app, area_or_id)           # 土地の規模（village / town / city など）を小文字で。読めなければ None
ui.area_name(app, area_or_id, fallback="", limit=40)   # 土地の名前。読めなければ fallback（facility_name と対）
ui.is_facility_screen(buttons)  # 施設の選択肢の画面か（施設から出るボタン `ui.MOVE_PHASE_CLS` が1つでもある）
ui.choice_key(choices, "売買する")   # 施設の choices の辞書（ボタンの字の並びも可）に在る、原文かゲームの訳の鍵（英語の世界は "Trade"）。無ければ None
ui.choices_painted(app)   # いまの選択肢（`app.to_display_buttons`）を HUD が描画し終えたか。読めなければ True。HUD の字は生の字か訳した字（`painted_texts`）と比べる
ui.painted_texts(texts)   # 選択肢の字の並びを、ゲームが HUD に塗る字（1つずつゲームの訳の表に通した字）にした並び（1.24.0）
ui.battle_on_screen(app)  # いま並んでいるボタンが戦闘のものか（ロードの直後に戦闘の続きへ戻ったかの見分け。`107_` / `336_`）
ui.put_back_party(app, [(id, 実体)]) / ui.return_escaped(app)   # 一覧に居ない者を預かりから戻す（主人公は先頭へ）。戻した id と引けなかった id を返す
ui.player_to_front(app)                                        # 主人公を一覧の先頭へ。動かしたら True（ゲームが預かりから戻すと末尾に入る）
ui.right_panel_left_open(app) / ui.fold_right_panel(app)   # 取り残された右の欄の見分けと閉じ直し（連携 API `choices` が呼ぶ。§3.3.14）
```

場面の終わりの合図の直後に `process_choice` で次の場面を起こすと、ゲームが遅れて前の場面の選択肢を描画する（GAME.md §2.2）。
ボタンを押さずに場面を起こす MOD は、`choices_painted` が True になるまでフレームごとに待ってから起こす（`336_` の追手は上限 60 フレーム）。

`choice_key` は英語の世界の店を見分けるための口。
英語の世界の施設は `choices` の鍵をゲームの訳で持つ（英語の鍛冶屋の選択肢は `Equipment Upgrade` / `Leave` / `Talk` だった）ので、鍵 `売買する` を原文で探すと外れる。
探す順は `i18n.game_forms(text)` の並び（原文 → ゲームの言語の訳 → 表のほかの言語の訳。§5.17）で、最初に在った鍵を返す。
英語の店の鍵が `Trade` そのものかは測っていない（ゲームの訳の表の `売買する` の英語が `Trade`）。

`end_conversation` は、渡した `end_entry` にボタンの字が無いとき、`process_choice` に `i18n.game("会話を終了する")`（英語は `Finish Conversation`）を渡す（前は日本語の字のまま渡していた）。

`facility_owner` の `facility` は施設のオブジェクト・dict・施設の id（文字列か整数）のどれでもよい。
省くと `current_facility`、id ならいま居る土地から引き当てる。
主の持ち方は3通りに分けて読む:

| `Facility.owner` | 返す値 |
|---|---|
| id（文字列か整数） | `(strip した id の文字列, character_of で引いた人物)`。人物が引けなければ `(id, None)` |
| 人物そのもの | `(id / character_id / npc_id の値, 人物)`。id が読めなければ `(None, 人物)` |
| None・空文字・空白だけ・真偽値・dict・list・tuple・set | `(None, None)`（主なし） |

店かどうか、主が MOD の人物（`mod:` で始まる id）かの判定は呼ぶ側に残してある。
MOD が `facility.owner` を読んで `character_of` に渡していた形の代わりに使う。

`area_size` と `area_name` の `area_or_id` は、土地のオブジェクト・セーブの dict・id（文字列か整数）のどれでもよい。
整数の id 0 も空と取り違えない。
真偽値は id とみなさない。
実行時の `Area.size` は読めない（GAME.md §2.7）ので、`area_size` は次の順に引く:

1. 渡された土地そのものの `size`
2. `save_data_dict` とその `world_data`、`world_dict` とその `world_data` の `areas`（鍵が文字列で一致しなければ、鍵を文字列に均して引き直す）
3. 実行時の土地の表（`world_areas`）の `size`

値は strip して小文字にするだけで、別名の読み替えや知らない規模を弾くことはしない（規模の表は MOD ごとに違う）。
`area_name` は id なら実行時の土地の表を先に見て、無ければ同じ範囲のセーブ側の表の `name` を見る（ロードの途中で実行時の世界がまだ無いとき）。
空白だけの名前は無いとみなし、名前は `frames.short(名前, limit)` で切る（`limit=None` なら切らない）。
`fallback` は切らない。
代わりの語（この土地・この街など）は MOD ごとに違うので呼ぶ側が渡す。

Kivy が無ければ `ui.scheduler` はその場で実行するので、オフライン検証でも同じ経路を通る。
Clock から呼ぶ `fn` の例外は、`Screen.schedule` と同じくここで捕まえてローダのログへ残す（`ui.window_watcher` のコールバックも同じ）。
ボタンを出さない MOD が「次のフレーム・メインスレッド」だけ要るときは、これを使う:

```python
schedule = ui.scheduler(ctx, "text expand")
schedule(fn) / schedule(fn, delay=0.5)
```

**クエストの格納先**（GAME.md §2.9.1）。
`quest_stores` が返すのは実行時の一覧（`app.world.quests`）とセーブの中身（`app.save_data_dict['quests']`）の2つで、`set_quest_value` は両方へ書く。
読み直しの後も残したい値はこれで書く。
遊びを変えたいだけでセーブに残したくない値は、`app.world.quests` にだけ書く（`318_`）。
テンプレート `world_dict` へはどちらでも書かない:

```python
ui.quest_stores(app) / ui.quest_ids(app) / ui.quest_of(app, id)
ui.story_quest_of(app, id)  # 物語の依頼。街の依頼と別の表にあり id が重なるので、上の3つには入らない
ui.quest_value(quest, name, default) / ui.set_quest_value(app, id, name, value, on_error=...)
ui.id_sort_key            # id を数として並べるキー
ui.current_quest_id(app)  # いま進めているクエストの id（`app.current_quest_data`）。クエスト中でなければ None
ui.world_overview(app, limit=None)  # 世界観の文（`world_data.overview`）。既定は切らない。無ければ空
ui.remove_quest(app, id, with_area=True)  # MOD が作らせた依頼を世界から片付ける。消した所の名前の並び
ui.quest_status(quest)    # 依頼の `config['status']` の文字列。依頼・config・状態のどれかが読めなければ None
ui.QUEST_COMPLETED / ui.QUEST_INCOMPLETE   # 観測できている2つの値（`completed` / `incomplete`。GAME.md §2.9）
```

`quest_status` はインスタンスでも dict でも読む（`quest_value` を通す）。
値はゲームの書いたまま返し、均さない。
状態が文字列でなければ None。
None をどう読むかは呼ぶ側が決める（`318_` は「片付いていない」、`336_` は `== ui.QUEST_INCOMPLETE` だけを開いている依頼とみなす）。
MOD が `quest_value(quest, "config")` を読んで `== "completed"` と比べていた形の代わりに使う。

`remove_quest` が消すのは5か所（GAME.md §2.9「掲示板で作った依頼と、それを消す」の実測）。
実行時の一覧・`save_data_dict['quests']`（残すと読み直しで依頼が戻る）・街の `Area.quests` の並び（生データの並びにもあれば）・ダンジョンの土地（`world.areas` と `save_data_dict['areas']`）。
ほかの依頼が同じ土地を指しているとき、指す土地の生データの規模が `dungeon` でないときは、土地は残す。
受けている最中の依頼は消さない（呼ぶ側が帰還を待つ）。
テンプレートには触らない。
保存は呼ぶ側の次の保存に任せる。

`world_overview` は `save_data_dict` → `world_dict` の順に見る。
既定で切らないのは、ゲーム自身のプロンプトが長さに関わらず全文を載せるから。
MOD の側だけで切ると、長い世界観では後ろの設定が MOD の生成にだけ届かなくなる。
`limit` に数を渡せば、その字数で切って末尾に `…` を付ける。
`405_` は遊んでいる世界の記録と `app.world` まで見る別の読み方で、この関数を使っていない。

`id_sort_key` を通すのは、ゲームの id が採番順の文字列だから。
`sorted()` にキーを渡さないと辞書順なので `"10" < "9"` になり、「いちばん新しい id」を採ると1回の生成で複数増えた回だけ取り違える（`301_` で起きた）。

**所持金と「今は画面を出さない」状態**:

```python
ui.gold_of(app) / ui.money(value)
ui.set_gold(app, value, on_error=..., refresh=False) / ui.add_gold(app, amount, on_error=..., refresh=False)
ui.refresh_status(app, later=False)   # 画面左の情報（所持金・年齢・日付）をゲームの update_ui で塗り直す
ui.BUSY_FLAGS            # 戦闘中・会話中など
ui.busy_flags(app, flags=None, on_quest=False)   # 立っている旗の名前を表の順に。空なら手が空いている
ui.battle_flags(app)      # 立っている戦闘の旗（ui.BATTLE_FLAGS）の名前。空なら旗の上では戦闘中ではない
ui.BATTLE_FLAGS / ui.ON_QUEST
```

`BUSY_FLAGS` に `in_shopping` は入っていない（v1.15.0 で外した）。
店を出ても下りず、セーブにも書き込まれるので（GAME.md §2.6）、入れると店に寄った後に機能が出なくなる。
売買のウィンドウが開いているかは `ui.busy_signals` の `is_popup_window_opened` で見る。
MOD は表をコピーして差し引かず、`ui.BUSY_FLAGS` を使う。

旗は `getattr(app, 旗, False)` の真偽で読み、`modfacility.game_is_busy` と同じ答えになる。
`flags` を省くと `BUSY_FLAGS`。
`on_quest=True` なら、依頼の最中（`current_quest_id` が None でない）に `ui.ON_QUEST`（`"on a quest"`）を後ろに足す。
最初の1つだけ要る側は `(ui.busy_flags(app) or [None])[0]` で受ける。
`busy_signals` とは別物で、あちらは画面の手が塞がっている印（`is_adding_text` など）。

`BATTLE_FLAGS` は `in_battle` / `in_boss_battle` / `in_colosseum_battle` で、`modfacility.BATTLE_FLAGS` と同じ並び。
ゲームは戦闘の旗を下ろし忘れる経路を持っているので、`battle_flags` は旗だけを見る。
敵が居るか（`app.current_enemy_dict`）まで見て戦闘中と決めるかは呼ぶ側が決める。
MOD が旗の表を写して `getattr` で並べていた形の代わりに使う。

`gold_of` は `bool` を受け付けない（Python では `True` が `int` なので、素朴な `isinstance` だと `gold = True` を所持金1として通してしまう）。

`set_gold` と `add_gold` は今の型を保って書く。
float の所持金には float を、int の所持金には丸めた int を書く。
書けたら新しい額、読めない所持金や書けなかったときは `None` を返す。
`add_gold` は `gold_of` の切り捨てを通さず、元の値に足す。
実機で `player.gold` が float になる場面があるかは測っていない（GAME.md に記録が無い）。

所持金を書き換えただけでは、画面左の所持金は次にゲームが塗るまで古いまま残る。
支払い・受け取り・ゲームの後の差額の直しでは `refresh=True` を渡す（`refresh_status` を呼ぶのと同じ）。
ゲームがこの後に自分で引く前の差額（前払い調整。`314_` の運賃・`330_` と `331_` の宿代）は `refresh` を付けない。
途中の額が一瞬出るうえ、ゲームが自分の支払いの後に塗る。
`refresh` の既定は偽で、v1.22.0 までと同じ（既定を変えると破壊的変更になる）。

`refresh_status` はメインスレッドから呼ばれたらその場で、ほかのスレッド（ゲームの段の `execute`）からは次のフレームで塗る。
`later=True` ならメインスレッドからも次のフレームへ回す（ゲームが自分の値を書き終えた後に塗りたいとき。`134_` の品を使った後）。
Kivy の無いところ（ゲームの外の検査）ではその場で塗り、`update_ui` の失敗はローダのログへ残して呼ぶ側へ投げない。
6本（`134_` / `309_` / `316_` / `325_` / `336_` / 労働の MOD）が同じ処理を写して持ち、メインスレッドに回すものと回さないものが混ざっていた。
塗らない MOD も多く（`330_` の家賃・`331_` の建設と売上・`332_` / `334_` / `314_` / `129_` の差額の直し）、日数送りの中で引いた家賃が表示に出ないまま残った（2026-11-21 の実機）。

お金を動かして `state/` の記録を進めたら、保存までを1組にする:

```python
save_soon = ui.saver(ctx, write, "real estate")   # apply() の中で1つ
if ui.add_gold(app, -price, on_error=...) is None:
    return False                                  # 引けなければ保存データに書かない
bucket["contracts"].append(record); worlds.save(key)
save_soon(app, "sign")                            # 少し後にゲーム自身の save_game を1回
```

記録はその場でファイルになるが、所持金と持ち物がセーブに入るのは次の保存のとき。
ゲームは行動のたびに上書き保存する（任意の保存は無い。GAME.md §2.16）。
それでも次の保存の前にゲームが落ちると、記録だけが進んだ形が残る（`330_` の家・`331_` の建物・`325_` の道がタダで残る、預けた品が記録と持ち物の両方に残る）。
お金を動かさない記録（宿の常連の回数など）は、`save_game` が通った後で書く形にできる（`327_`。GAME.md §2.16）。
順は引き落としが先で、引けたときだけ記録を書く。
日数送りの中（`elapse_days` のラッパー）で動かしたなら、`Screen.when_idle` で手が空くのを待ってから呼ぶ（移動や宿泊の途中の形をセーブに書き込まない。`330_` の家賃）。

**通貨の表記**（GAME.md §2.29。呼び名だけを扱う）:

```python
ui.set_currency(long_name, short_name)   # 表記を決める。決まった (長い形, 短い形) を返す
ui.currency_names()                      # 今の (長い形, 短い形)
ui.rewrite_coins(text)                   # 文中の元の表記を今の表記へ
ui.parse_coin(text)                      # ラベルから額を読む（元の `G` も今の表記も読む）
ui.COIN_LONG / ui.COIN_SHORT             # 元のゲームの言い方（`ゴールド` / `G`）
```

表記を決める MOD は `130_` の1本だけで、他は使うだけ。
`130_` が入っていなければ元の表記（`ゴールド` / `G`）のままなので、`rewrite_coins` を通しても何も変わらない。

| 使う側 | 何のために |
|---|---|
| `336_`（役場の罰金）/ `local/` の MOD | 自分で組んだ文言を画面に出す直前に `rewrite_coins` を通す |
| `314_` / `315_` / `332_` | 設定のテンプレートを `ui.fill_template` で埋める（知らない変数名は残し、埋めた後に `rewrite_coins` を通す）。`314_` / `315_` はゲームのラベルから額を読むのに `parse_coin` も使う |

`set_currency` は何度通しても伸びない表記しか受け取らない（`ゴールド` → `金ゴールド` のように新しい表記の中に元の表記が残っていると、通すたびに伸びる）。
当てはまらない指定は元の表記のままにし、戻り値がそれを伝える。

`fill_template` は `frames.safe_format`（§5.2）で埋めてから `rewrite_coins` を通す。
通貨と関係のない書式（日付・人名など）は `frames.safe_format` で埋める。

**手配度**（GAME.md §2.20。読み方だけを共有する）:

```python
ui.area_history_of(character) / ui.area_record(character, area_id)
ui.lawfulness_of(entry) / ui.lawfulness_by_area(character)
ui.set_lawfulness(entry, value) / ui.LAWFULNESS_KEY
```

`lawfulness_by_area` は `{エリアid(str): 手配度}` を返し、読めなかった土地は入れない。
`gold_of` と同じ理由で `bool` を受け付けない（`True` を手配度1と読むと、そこから罰金や敵の強さまで計算してしまう）。

いくつから手配とみなすかは各 MOD の判断で、ここには置かない（`336_` の役場の罰金は罰金の基準に、同じく追手は追手の条件に、`220_` は下調べの要約に、同じ読み方から別の数え方をする）。
複数の MOD が同じ基準で比べる重さ（手配度が 0 からどれだけ下か）と全域手配のしきい値は、連携 API `wanted`（§3.3.9）が持つ。

`set_lawfulness` は読めた記録にしか渡さない（項目を新設しない）のが呼ぶ側の決まり。
書き戻すのは `336_` の2つの機能（役場の罰金が平常値へ戻す、追手が倒したぶんを戻す）と、時効・無罪などほかの `336_` の機能。

**能力値**:

```python
ui.ability_score(character, "dexterity")   # 補正なしの値。読めなければ None
ui.ABILITY_KEYS                            # strength / constitution / dexterity / intelligence / wisdom / charisma
```

実行時の持ち方が1つに決まっていない（`ability_scores` / `original_ability_scores` / `attribute_<名前>`）ので順に試す。
`313_` の `score_of` の元の値の側と同じ試し方（`313_` は負傷で目減りした換算値も選べるので、自前の実装のまま）。

**HUD に足す自前のボタン**:

```python
ui.CORNERS / ui.AS_TEXT / ui.upx(value) / ui.window_size()
ui.clamp_into_window(widget)          # 置いた後に必ず通す（はみ出すと押せない）
ui.popup_button(text, template=None)  # 品の右クリックの popup と同じ見た目（縁つき）。ゲームが popup を出さない品に足すとき
ui.make_icon_button(text=, size=, square=, font_name=, pos_hint=)
ui.icon_strokes(icon, flipped)        # 共有の絵柄（二重山形・山形・矢印・枠・さいころ）
ui.paint_icon(button, strokes, attr=, key=, width=, alpha=, log_exc=)
ui.show_widget(widget, visible)       # 隠すときは押せなくもし、触りを下へ通す（block_touch=True で止める）
```

**タイトル画面の隅に出す1行**（ローダの版の1行（§5.14）/ `136_`）:

```python
ui.on_title_screen(ctx, decorate, key="<MOD のフォルダ名>")   # 今出ている画面と、後で組まれる画面の両方へ decorate(画面)
ui.corner_label(screen, attr, text, corner="右上", order=0, font_size=14, alpha=0.55)
ui.remove_corner_label(screen, attr)   # 出さない設定にしたとき、前に置いた1行を外す
ui.title_screens() / ui.font_from(screen)
```

注入はウィンドウが出てから行われるので、注入した時点のタイトル画面はもう組み上がっている（§1.4）。
`on_title_screen` は `StartScreen.__init__` をフックするのと、`on_ready`（キーに世代を混ぜる）で開いている画面に付けるのを1回で行う。
`corner_label` は同じ隅の1行を縦に並べるコンテナに入れ、`order` の小さいものほど縁に近くする（ローダの版が 0、`136_` のモデルが 10）。
同じ `attr` の前の1行は外してから置くので、何度呼んでも1枚になる。
フォントはタイトル画面からコピーする（Kivy の既定は日本語を持たない）。

**今出ている画面**（`343_` の表情差分）:

```python
ui.screen_name(app=None)          # ゲームの ScreenManager（app.root）の current。引けなければ None
ui.on_character_create(app=None)  # キャラを作る画面が出ているか（current が ui.CHARACTER_CREATE_SCREEN）
```

キャラを作る画面の「戻る」は世界の一覧（`world_choice`）へ戻るだけで `return_to_title` を通らない（GAME.md §2.35）。
`StoryApp.__init__` で立てて題へ戻るときに下ろすフラグでは、作成画面を出た後も立ったままになる。
フラグは `apply()` の中に置くと、作成画面が開いている間の当て直しで消える。
画面の名前を、要る時点で読む。

`paint_icon` は変わったときだけ引き直す（位置・大きさ・太さ・濃さと `key` を記録して比べる）。
本文は1文字ずつ増え、パーティ欄は HP が動くたびに描画し直されるので、毎回引くと無駄が積み上がる。

MOD 固有の絵柄はローダに足さない（`113_` の「伸縮」、`122_` の本や吹き出しはその MOD だけが使う）。
MOD のフォルダへ置き、それ以外の絵柄は `ui.icon_strokes()` へフォールバックする形にする。
2つ以上の MOD が同じ意味で使う絵柄はローダに置く。
さいころのアイコン（名前の再生成）は `121_` の人物欄の二つ名と `317_` の評判の画面の二つ名・呼び名が使う。

**HUD へ自前のウィジェットを1枚足すとき**（GAME.md §2.3）:

```python
host = ui.overlay_host(hud)     # 置き場所。HUD 直下ではない
host.add_widget(widget)         # 既定は先頭挿入＝一番上に描かれる
setattr(widget, "_instantale_<mod>_<用途>", ...)   # ui.MOD_WIDGET_PREFIX に揃える
```

| 関数 | 何をするか |
|---|---|
| `overlay_host(hud)` | 足す相手を返す。HUD の子は増やさない（増やすと「画面の最初の子」を取る側から見える相手が変わり、アイテムの移動・装備が壊れる）。`children` の古い側から探すので、ゲームが一時的に出しているウィンドウや他の MOD のウィジェットを取得しない |
| `added_by_a_mod(widget)` | `_instantale_` で始まるインスタンス属性を持つか |

自分のウィジェットに付ける属性の名前は `ui.MOD_WIDGET_PREFIX`（`_instantale_`）で始めること（`overlay_host` がこの接頭辞だけを手がかりにしている）。
ボタン辞書のマーク（`ui.MARK_PREFIX` ＝ `mod_`）とは別で、あちらは選択肢、こちらはウィジェットのマーク。

**ウィジェット木を辿る・見分ける**:

```python
ui.children_of(widget)                         # 子の写し（Kivy の並びは新しい順）。読めなければ空
ui.walk_widgets(root, max_depth=None, seen=None, oldest_first=False)   # 深さ優先の前順。生成器
ui.is_label(widget, needs=ui.LABEL_ATTRS) / ui.is_scroller(widget)     # 型では見ない（GAME.md §1.3）
ui.rect_of(widget) / ui.numbers(value, count) / ui.close_enough(value, wanted)
ui.same_rect(rect, target, slack, ratio)       # 見た目に同じ矩形か（`113_` / `116_` は 12.0 と 0.03）
screen.back_button_index(buttons)              # ゲーム側の「やめる」の位置。マークの付いたボタンは除く
```

`walk_widgets` の兄弟の順は2通りある。
既定は `children` の並び（新しい子から）で、`115_` / `124_` / `333_` がこの順で動いている。
`oldest_first=True` は古い子からで、`330_` / `402_` が見出しの「所持品」を探すのに使う。
どちらも「最初に見つかった1つ」を採る呼び出し側があり、実機で確かめた順なので揃えていない。
`seen` に同じ集合を渡すと、2本の木を続けて辿っても重なった分を二度出さない（`115_` が HUD とウィンドウの直下で使う）。

**文字を組んだ寸法**（画面に出ない `kivy.core.text.Label` で測る）:

```python
ui.text_height(label, text, width=None, *, font_size=None, line_height=None)   # 高さ（px の float）か None
ui.text_lines(label, text, width=None, *, font_size=None, line_height=None)    # (行数, 1行の高さ) か None
ui.LABEL_STYLE_KEYS   # ラベルから写す書式の名前
```

1枚目の引数はラベルか、`LABEL_STYLE_KEYS` と `text_size` を鍵に持つ dict。
写す書式は `font_size`（無ければ 12）・`line_height`（無ければ 1.0）・`font_name`（`frames.attr` の番人は除く）・4要素の `padding`・`halign`・`valign`・`strip`。
写し損ねた分だけ測った値が画面とずれるので、在るものを全部写す。
`width` は折り返す幅で、省くとラベルの `text_size` の幅、それも無ければ折り返さない。
ラベルの幅で折り返したいときは `label.width` を渡す。
`font_size` / `line_height` を渡すと、ラベルの値の代わりに使う（大きさを試す側）。
表示中のラベルには触らない（`text_size` を書いて `texture_update()` すると、測るたびに表示中の箱が焼き直される）。

`text_height` は組んだ後のテクスチャの高さ。
`text_lines` は高さの制限を外した組版の行数と、各行の高さの最大。
ラベル自身は箱の高さを超えた行を捨てるので、画面のラベルからは行数を読めない（GAME.md §2.29）。
`text_lines` は Kivy の非公開の属性（`_cached_lines`）を読むので、読めなければ None。
どちらも Kivy の無い環境（設定画面・テスト）や組版の失敗では例外にせず None を返す。
MOD が `CoreLabel` に書式を写して測っていた形の代わりに使う。

**パーティの名簿**（`302_` が作り `348_` が使う手順。GAME.md §2.8）:

```python
ui.pick_store(app)          # (どこから, id の一覧)。'player' を含むコンテナを本物とみなす
ui.party_ids(app) / ui.party_member_ids(app)
ui.party_stores(app) / ui.store_ids(store) / ui.drop_from_store(store, id)
ui.element_id(value) / ui.describe_stores(app)
ui.character_of(app, id) / ui.character_name(app, id, fallback="その仲間")
ui.player_name(app, fallback="", limit=None)   # 主人公の名前（app.player.name）。読めなければ fallback
```

同じファイル名へ描き直した絵は、部品の source が同じなので Kivy が古い絵を出し続ける。
`ui.reload_image(widget)` がキャッシュを捨てて読み直す（`reload` の無い版では source を付け直す）。

`character_name` は引けないとき既定では id をそのまま返す（ログ向け。空にはしない）。
文言に混ぜるときだけ `fallback=` で差し替える。

`player_name` は `app.player.name` を strip して返す。
文字列でない・空白だけ・`name` の読み取りが投げたときは `fallback` を返す（例外にしない）。
`limit` を渡すと `frames.short(名前, limit)` で切る（`fallback` は切らない）。
`app` 自身の `name` は見ない（Kivy の `App.name` はアプリの名前を返す）。
代わりの語（プレイヤー・冒険者・旅人など）はプロンプトに入るので MOD ごとに違い、呼ぶ側が渡す。
`talk_summary.player_name(app)` はこれを `fallback="プレイヤー"` で呼ぶ（公開の名前として残してある）。
MOD が `getattr(app.player, "name", "")` を strip して空を確かめていた形の代わりに使う。

### 5.2 `instantale_modloader.frames`

```python
frames.text_of(obj, name)  # 文字列を期待する読み方。文字列でなければ None
frames.field(holder, name, default=None)   # 辞書でも属性でも1項目を読む。無い・読めなければ default
frames.set_field(holder, name, value)      # field と対の書き。書けたかを返す（例外にしない）
frames.is_number(value)    # int か float で、bool ではないか
frames.to_number(value, default=None)      # 数か、数として読める文字列を数に。読めなければ default
frames.short(value, limit) # 表示・ログ用の切り詰め。None は空文字。limit=None なら切らずに整えるだけ（v1.21.0）
frames.short(value, limit, collapse=True)  # 改行・タブ・全角の空白を半角の空白1つに畳んでから切る
frames.safe_format(template, **values)     # 書式を埋める。知らない名前は {名前} のまま、壊れた書式は素の文字列
frames.caller()            # 呼び出し元の連鎖。段数では数えない（wrap のラッパーが挟まる）
frames.mod_caller(start, own_file=None, scan_depth=80)    # 呼び出しの起点が MOD なら、その枠の説明。ゲーム側なら None（`214_` / `219_`）
frames.passes_to_orig(frame, inner)                       # MOD の枠が受け取った orig を呼んでいる最中か（包みの層か）
frames.owner_of(code)      # method_1 / execute の持ち主クラスを名指しする
frames.attr(obj, name)     # hasattr を使わない存在確認
frames.repr_value(value)   # dict はキーとキーの型を出す
frames.format_locals(...) / frames.describe_instance(...)
frames.MISSING             # 「属性が無い」を None と区別する番兵
frames.arg(args, kwargs, name, index, default=None)        # 位置でもキーワードでも来うる引数を読む
frames.replace_arg(args, kwargs, name, index, value, insert=False)  # -> (args, kwargs, 書けたか)
```

`arg` / `replace_arg` は `@ctx.wrap` の中で使う。
呼び出し側はコンパイル済みで、位置で渡すかキーワードで渡すかを決め打ちできないため。
キーワードを先に見る。
`index` は添字か引数名の並び（`("quest_data", "player", ...)`）で、並びに無い名前はキーワードだけを見る。
`replace_arg` はどちらにも届いていなければ既定では触らない。
`insert=True` はキーワードとして足す（元の関数がその名前を受けない版では `TypeError` になる）。

`MISSING` は文字列（`"<missing>"`）。
存在確認は `is frames.MISSING` で書き、読んだ値を他と照合するなら既定を明示して `None` を受け取る（`frames.attr(w, "source", None)`）。
既定のまま `==` で比べると、その属性を持たない相手が全部一致する（`113_` では、立ち絵を `source` で探す照合が画面じゅうのウィジェットに一致し、ボタンが画面の上端に貼り付いた）。

`MISSING` が文字列であることは型の検査もすり抜ける。
`isinstance(value, str)` は「属性が無い」を除けない（`118_` は本文をこれで受けて、`"<missing>"` を本文として照合し続けた。
症状はログの1行だけで、例外は出ない）。

文字列を期待するなら `frames.text_of()` を使う。
番兵は2つとも文字列である（属性が無ければ `"<missing>"`、property の評価が失敗すれば `"<... while reading>"`）ので、`attr()` で受けて `isinstance` で除くやり方は片方しか防げない。
`text_of()` は番兵を作らずに読むので「無い」も「読めない」も一様に `None` になる。

同じ不具合は `118_` のほかに2本で起きた。
`115_`（`text` を持たない飾りのウィジェットが「行」に数えられ、一覧が全部棄却された）、`116_`（本文ラベルが None のとき `"<missing>"` をフォント名として代入）。

`field` は、同じ項目が2つの形で届く所（LLM の返却が pydantic のモデルか辞書か、`Item` の実体とセーブの辞書）で使う。
辞書なら `get(name, default)` で、辞書の値が None ならそのまま None を返す。
それ以外は `attr()` を通して読み、番人（`MISSING` と `"<XxxError while reading>"`）は `default` に戻す。
番人を値として返さないので、`isinstance(値, str)` で受けても素通りしない。
property が投げても例外にならず `default` が返る。
MOD が `d.get(name) if isinstance(d, dict) else getattr(d, name, None)` と書いていた形の代わりに使う。

`set_field` は辞書なら代入、それ以外は `setattr` で書き、書けたかを返す。
pydantic のモデルの型の確かめ・凍結したモデル・`__slots__`・setter の無い property で投げたときは False を返す。
書けなかったときの記録は呼ぶ側が残す。

`is_number` は `isinstance(value, (int, float))` から bool を除いたもの。
Python では `True` が `int` なので、素朴な `isinstance` は `True` を 1 として通す（難易度や額に真偽値が入る）。
float の `nan` / `inf` も数として通す（有限かを見るのは呼ぶ側）。
文字列の数（`"3"`）は数ではない。
`guards.is_number` はこれを呼ぶ（公開の名前として残してある）。

`to_number` の答え:

| 値 | 返す値 |
|---|---|
| bool | `default`（`True` を 1 にしない） |
| int / float | そのまま（型も変えない） |
| 文字列 | 前後の空白を落として `float()` で読み、整数の値なら int、そうでなければ float（`"3"` と `"3.0"` は 3、`"2.5"` は 2.5、`"+4"` は 4）。読めなければ `default` |
| それ以外（None・リスト・`Decimal` など） | `default` |

数で来た 3 と文字列で来た `"3"` が同じ答えになる。
いつも float が欲しいときは `float(to_number(v))` にする（`default` が None なら先に確かめる）。
`nan` / `inf` は文字列から読んでもそのまま返す。
LLM の答えを範囲に収めた整数にするのは `llm.whole`（§5.3）。

`short(collapse=True)` は `strip` の代わりに `" ".join(value.split())` を通してから切る。
LLM の答えや説明文を1行に収める用で、MOD が `short(" ".join(v.split()), limit)` と書いていた形の代わりに使う。
`collapse` はキーワード専用（位置で渡すと前の呼び方の引数と取り違えるため）。
切ったときの「…」は `limit` 字の後ろに足す（字数に数えない）。

`safe_format` は設定に書かれた書式を埋める。
打ち間違いがありうるので `str.format` のように投げさせず、書式に無い名前（`{typo}`）はそのまま残して画面で見えるようにする。
書式が壊れていれば `str(template)` を返す。
通貨の表記を直すなら `ui.fill_template`（§5.1.3。中でこれを使う）。
知らない名前を空にしたいときは別に書く（答えが違う）。
MOD が `format_map` に `__missing__` を持つ辞書のクラスを渡していた形の代わりに使う。

### 5.3 `instantale_modloader.llm`

LLM へ出ていく文章を書き換えたい MOD が使う。
フックする場所（＝ゲームの読み方）だけを持ち、書き換えの中身は持たない。

```python
from instantale_modloader.llm import wrap_outgoing

def rewrite(texts, site):
    """この1回の推論で出ていく本文の並び。変えないなら None を返す。"""
    return [t.replace("前", "後") for t in texts]

hooks = wrap_outgoing(ctx, rewrite, label="my mod")
hooks.armed()          # 今その名前がある対象（起動直後はクラウドの別名がまだ無い）
```

フックする対象は4種類（全部 `required=False`）:

| 経路 | 対象 | site |
|---|---|---|
| ローカル | `LlamaCppClient.chat` | `chat` |
| ローカル | `LlamaCppClient._apply_chat_template` | `template` |
| ローカル | `LlamaCppClient._post_with_model_loading_retry` | `payload` |
| クラウド | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` の `send_request` / `_with_no_structure`（`llm.MANAGER_SEND_TARGETS` と、言語別のモジュールの同じ組 `llm.LANGUAGE_SEND_TARGETS`） | プロバイダ名 / `+_ns` |

ローダが引き受けていること。
MOD ごとに書くとどれかが抜ける（`119_` は最初の1つしか扱わず、クラウドでは書き換えが効いていなかった）:

- クラウドはプロバイダのモジュール名で名指ししない。
  どの経路でも import される送信関数（`llm_manager` など4つの部品の `send_request*`）をフックする。
  main_026 からは部品ごとに言語のラッパーでラップし直された別の関数なので、部品ごとにフックする（GAME.md §2.12「送信関数は部品ごとに別の関数」）。
  同じ関数のままなら、`watch_aliases` が別名として見分けて二重にはフックしない。
  MOD が `llm_manager:send_request` を直にフックするときも同じで、見たいリクエストを送る部品の送信関数を並べて `watch_aliases` に渡す（`335_` / `339_`）。
  計測では `205_` 版4が `llm_manager:send_request_with_no_structure` をこの形でフックする（llama の送信関数と2重になる回は、スレッドごとの入れ子のフラグで外側の1つだけが書く）
- その別名は初期化時に後から作られる。
  ローダの保留はモジュール単位で、後から作られる属性は拾わないので、監視して適用する。
  監視のスレッドが適用するときは、boot のロックの中で、まだ今の世代かを確かめてから適用する。
  ロックの外だと、確かめた直後に次の boot が始まったとき、古い世代のラッパーが新しい世代のマークで適用されて二重に掛かる。
  帰属は監視を登録した MOD
- ゲームは `AIManager.set_ai_models`（「開始する」と世界の生成の画面に入るたび）で送信関数を新しい関数に置き換える（GAME.md §2.12）。
  ローダは boot の始めに `set_ai_models` をフックする（`llm.install_rebuild_hook`）。
  MOD の適用より前にフックしないと、MOD がフックし直すときに、前の世代のフックが解除されてから新しいフックが入るまでの間を見逃す。
  `set_ai_models` が終わった直後に、`watch_aliases` の登録を登録した順にフックし直す（`rearm_watches`）。
  登録は sys に置き、前の世代のフックからも今の世代の登録をフックし直す。
  走っている間はフラグ（`llm.rebuilding()`）を立て、MOD の適用も監視も送信関数をフックしない（`LATER` で後へ回す）。
  途中の元の関数をフックすると、別名の張り替えでプロバイダの関数までラッパーに替わる（起動の約6秒後に走る boot #2 と「開始する」が重なった実機で発生）。
  入るときにプロバイダの関数にローダのラッパーが残っていれば元の関数に戻す
- ローダのラッパーは自分自身を指すマーク（`patch.SELF_MARK`）を持つ。
  ゲームが `functools.wraps` でローダのラッパーをラップするとマークがコピーされるので、ラッパーの見分けは `patch.is_ours` で行う（コピーはマークが自分を指さない）
- ローカル実行では `llm_manager` 境界に触らない。
  `send_request` は内部で別スレッドに降りてから `chat` を呼ぶため、フラグが届かず二重に適用される
- 入れ子で通る地点は、内側ではそのまま元の関数を呼ぶ（フラグは `wrap_outgoing` の呼び出しごとに別なので、MOD どうしが互いを塞がない）

ローダが扱わないものは2つ（どちらも書き換えの中身しだいなので MOD 側の責任）:

- フラグはスレッドごとに立つので、`chat` が返った後に別のスレッドが送る経路には届かない。
  二度適用されて困るなら自分で止める（`111_` は自分の出力のハッシュ、`119_` は本文の目印 ＝ 冪等）
- 適用順は約束しない。
  ローカルの3点は `mod.json` の `after`/`before` で重なるが、クラウドの別名は監視が先に適用した方が内側になる（別名が作られるのを待つ時刻が MOD ごとに違う）。
  互いの書き換えが相手の目印を壊さない前提で書くこと

クラウド境界で見えるのは呼び出し側が渡した `message` だけで、`send_request` の中で足される部分（Gemini のスキーマ文など）には届かない（GAME.md §1.8）。

SDK のクライアント（`openai._base_client` / `anthropic._base_client` の `SyncAPIClient.post`）をフックするときは、リソース（`client.messages` など）が、作られたときに取得した関数を保持したままになる（GAME.md §2.12）。
ローダは注入の終わり（前の世代のラッパーを解除した後）とローダをアンロードした後に `llm.rebind_cloud_resources()` を呼び、生きているリソースの `_get` / `_post` / `_patch` / `_put` / `_delete` / `_get_api_list` を、クライアントの今の関数へ結び直す。
結び直したときは `rebound N cloud SDK call(s) to the current hooks` が出る。
これが無いと、注入し直しても前の世代のラッパーが使われ続け、`136_` の差し替えを OFF にしても前の宛先へ送り、設定の変更もゲームを閉じるまで効かない。

#### 言語別のプロンプトのモジュール

ゲームは画面の言語が英語のとき、プロンプトを作る関数と送信関数を `scripts.llm.english` の同じ名前の部品から使い、日本語用の部品の送信関数は None のままになる（GAME.md §2.12.3）。
ローダの窓口は、日本語用の送信関数と同じように言語別の送信関数もフックする。

| 名前 | 中身 |
|---|---|
| `PROMPT_PACKAGES` | 言語コード → パッケージ（`en` → `scripts.llm.english`、`zh-Hant` → `scripts.llm.traditional_chinese`）。言語を足すときはここに1行足す。日本語用は `BASE_PROMPT_PACKAGE`（`scripts.llm`）と `BASE_PROMPT_LANGUAGE`（`ja`） |
| `LANGUAGE_PARTS` | 言語別のモジュールを持つ部品（`llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create`）。`llm_manager_free_facility` は含まない |
| `LANGUAGE_SEND_TARGETS` | 言語別のモジュールの送信関数。`MANAGER_SEND_TARGETS` と同じ形で、言語ごとに同じ並び。`all_send_targets()` は日本語用を先にした両方 |
| `target_language(target)` | 対象の言語コード（日本語用は `ja`）。言語別の部品の対象でなければ None |
| `language_target(target, lang)` | 対象の、言語 `lang` のモジュールでの名前。関数が在るかは見ない |
| `base_target(target)` | 対象の日本語用の名前（窓口が部品の名前として扱う名前） |
| `language_targets(target, *, languages=None)` | 日本語用の対象に対応する言語別の対象のタプル（日本語用は含めない）。その言語のモジュールが読み込まれていて、同じ名前の関数が在るものだけ（英語版に無い関数と、読み込まれていない繁体字は含めない）。LLM の部品を読み込む前は空で、日本語用の対象の保留が解けた後の当て直しでそろう（英語の部品は日本語用と一緒に読み込まれる。GAME.md §2.12.3） |
| `prompt_language()` | ゲームが今使うプロンプトの部品の言語（`i18n.context().module`）。`ja` / `en` / `zh-Hant`。`ru` 表示では `en`（ゲームは english の部品に出力の言語の指示を足して使う。GAME.md §2.12.3） |
| `output_language()` | LLM に書かせる言語（`i18n.context().output`。画面の言語と同じ。`ru` 表示では `ru`）。出力の言語の指示の既定の言語 |
| `prompt_module(part="llm_manager", lang=None)` | その言語の部品のモジュール（`manager()` の言語対応版）。未読み込みなら None。`manager()` は今までどおり日本語用を返す |
| `Request.lang` / `Request.part` | `on_request` の1回の送信の言語と、部品の名前（§3.3.42） |
| `current_request()` / `request_language()` | 今このスレッドで送っている頼み（`Request`）と、そのプロンプトの言語。送信関数の外なら None / `prompt_language()`。`wrap_outgoing` の書き換えの中で、足す文・探す目印の言語を選ぶ口（前は `prompt_language()` で代わりをしていた。1.24.0） |

言語別の対象の扱い。

- `on_request` / `wrap_outgoing` / `install_rebuild_hook` の包み直し / 送信の詰まりの見張り（`stalls`）は、`all_send_targets()` の全部を `watch_aliases` に渡す。
  使われていない言語の送信関数は、None のまま・モジュールが無いままなので、見張りが待つだけになる。
  `ALIAS_WATCH_SECONDS` で諦めるとき、言語別の対象と、言語別の対象に当てた後の日本語用の対象は WARN にせず `not used in this display language` の1行だけを残す
- `on_request(targets=send_targets(...))` に渡す日本語用の名前は部品の名前として扱い、言語別のモジュールの同じ部品にも当てる。
  日本語表示での当たり方と重なり順は変わらない（言語別の送信関数は日本語表示で None のままなので包まれない）
- `wrap_outgoing` は言語別の送信関数の書き換えを、`drift` の集計で `manager@en` の鍵に分けて数える。
  日本語の文を探す書き換えが英語のリクエストで当たらないのを、ゲームの更新での空振りと読まないため
- `resolve_send`（`ask`）は、今のプロンプトの言語が日本語でなければ、その言語の `llm_manager` の送信関数を先に引く。
  日本語表示での引き方は変わらない
- ローカル（llama.cpp）の3点（`LlamaCppClient`）は言語によらず同じ関数を通るので、前から英語のリクエストにも届いている

ローダのほかの部品の扱い。

| 部品 | 対象 | 言語別のモジュール |
|---|---|---|
| `quest_generation` | `random_quest_generator` | 立てる（引数を名前で読み書きするだけ。`brief` の文は MOD が用意する） |
| `guards` | `guard_npc_generator` | 立てる（難易度の数だけを差し替える） |
| `items` | `master_ai_item_generate`（`MASTER_ITEM`） | 立てる（答えの欄の名前と種別を読むだけ。`gates.Gate` の `also`） |
| `modnpc` | 会話の関数（`CONVERSATION_SITES`） | 立てる（引数を名前で読み、層の `prompt` / `notes` に渡すだけ。足す文は層の MOD が用意する） |
| `talk_summary` | `conversation_resolver` と `llm_manager:send_request` | 立てる（頼みの名前・型・system の有無だけを見る。`player_engaged` は日本語の行動の印と、開け閉めの記法のゲームの訳を読む。§3.3.16） |
| `arrivals.opening` | `conversation_starter` | 立てる（`keep_rest` が替える最後の1件の1行目は、英語でも合図の1行だった。§3.3.41） |

各部品の `install` の戻り値（包んだ対象の名前）は前と同じ中身で、日本語用の対象だけを返す。
言語別に包んだ対象は `items.wrapped_language_targets()` / `guards.wrapped_language_targets()` / `talk_summary.wrapped_language_targets()` / `modnpc.wrapped_language_targets()` / `arrivals.opening_language_targets()` で引く。
関所（`gates.Gate`）は `also=` に渡した関数が返す対象も同じラッパーで包み、`Gate.targets()` が今包む対象の全部、`Gate.wrapped_also()` が今の世代で `also` の分として包んだ対象を返す（`install` の戻り値は `[target]` のまま）。

窓口に載せた MOD が足す文と探す文の言語は MOD の側で決める（`req.lang` / `prompt_language()`）。
MOD の関数に渡る辞書にも同じ決め方の言語を入れてある（`modnpc` の `prompt` / `notes` の `info["lang"]`・`talk_summary` の `talk["lang"]`・`arrivals.opening` の `call.lang`）。
包む関数のモジュールで決まるので、画面の言語（`prompt_language()`）とずれる場面でも送るプロンプトの言語に合う。

#### 名指しで包むプロンプトの関数を言語別のモジュールにも当てる（`llm.prompt_targets` / `llm.wrap_prompt`）

MOD が `ctx.wrap("scripts.llm.llm_manager:narrator")` のように日本語用のモジュールの関数を名指しで包むと、英語表示では呼ばれない（英語表示では `scripts.llm.english.llm_manager:narrator` が使われる）。
`ctx.wrap` の意味（名指しした1つだけを包む）は変えない。
変えると、書き換えていないほかの人の MOD の包みが英語のプロンプトにも当たる（§3.9 の既定値の変更）。
英語表示にも届かせたい包みは、次の口に替える。

```python
from instantale_modloader import llm

# ctx.wrap(TARGET, safe=True)(narrator) と書いていた所
@llm.wrap_prompt(ctx, "scripts.llm.llm_manager:narrator", safe=True)
def narrator(orig, *args, **kwargs):
    ...

# 自分で並べるとき
for name in llm.prompt_targets("scripts.llm.llm_manager:narrator"):
    ctx.wrap(name, required=False)(narrator)
```

| 名前 | 中身 |
|---|---|
| `prompt_targets(target)` | 名指しの対象を、日本語用と読み込み済みの言語別のモジュールへ広げた名前のタプル（日本語用が先）。言語別の部品の対象でなければ `(target,)` |
| `wrap_prompt(ctx, target, **kw)` | `ctx.wrap(target, **kw)` と同じ包みを、`prompt_targets(target)` のほかの名前にも `required=False` に替えて当てるデコレータ。`target` 自身は渡したとおりに包む。戻り値はデコレートした関数そのもの |

`prompt_targets` が言語別の名前を含めるのは、その言語のモジュールが読み込まれていて、次のどちらかのとき。

- 同じ名前の関数が在り、日本語用の関数そのものではない（同じ関数なら、日本語用を包めば別名の張り替えで届く）
- モジュールが読み込みの途中（`ctx.wrap` が保留にし、読み込み終わりの当て直しで包む）

読み込まれていない言語（繁体字）は含めない（`language_targets` と同じ）。
英語の部品は日本語用と一緒に読み込まれるので、起動直後に日本語用の対象が保留になった回も、当て直しでそろう。
読み込み終えたモジュールに同じ名前の関数が無い（英語版に無い関数。GAME.md §2.12.3 の表）ときは含めず、`modloader.log` に `llm: <名前> is not in the <言語> prompts; ...` の1行を注入の間に1回だけ書く。
`ctx.wrap(required=False)` に任せると、`skip wrap` の WARN と台帳の `UNRESOLVED` が注入のたびに出て、ゲームの更新で消えた関数と見分けがつかないため。

日本語表示でも英語のモジュールの関数を包む。
日本語表示では英語のプロンプトの関数は呼ばれないので、働きは変わらない（送信関数の包み直しの数も変わらない）。
包みを英語にも当てると、包みの中の日本語の照合と日本語の追記が英語のプロンプトにも当たる。
包みの中身を英語に合わせる（`req.lang` や `prompt_language()` で分ける）のと同じ書き換えで替える。
送信関数を見張る MOD は `prompt_targets` ではなく `all_send_targets()` を、日本語用のモジュールの関数を直に呼ぶ MOD は `prompt_module()` を使う。

#### 言語別のモジュールに無い関数を日本語用の関数で走らせる（`llm.lend_senders` / `llm.lending`）

英語のモジュールには、ゲームが呼ぶのに無い関数がある（GAME.md §2.12.3）。
日本語用の同じ関数で代わりに走らせるとき、その関数は日本語用のモジュールの送信関数を引いて送るが、英語表示ではそれが None のまま。
`lend_senders` は、囲みの間だけ日本語用の送信関数に言語別のモジュールの今の送信関数を貸す。

```python
from instantale_modloader import llm

with llm.lend_senders("llm_manager", "en"):
    result = llm.manager().colosseum_enemy_generator(*args)
```

| 名前 | 中身 |
|---|---|
| `lend_senders(part="llm_manager", lang=None)` | 囲み。`part` は `LANGUAGE_PARTS` の部品（知らない名前は `ValueError`）。`lang` を省けば `prompt_language()`。`with` の値は日本語用の部品のモジュール（無ければ None） |
| `lending()` | どれかの `lend_senders` が貸している最中なら真 |
| `lending_here()` | このスレッドが `lend_senders` の囲みの中なら真 |

決まり。

| 決まり | 理由 |
|---|---|
| 貸している間、`watch_aliases` の見張りと `drift` の見回りは送信関数を包まない（`rebuilding()` の間と同じ `LATER`） | 見張りは日本語用の名前に値が現れたと見て MOD の包みを当てる。当てると、別名の張り替えで言語別の送信関数まで二重に包まれ、リクエストが日本語用の名前で振り分けられた（VERIFICATION.md §3.151） |
| 抜けるときは、間に何が入っていても元の値へ戻す。投げても戻す | 英語表示のゲームは日本語用の送信関数を置かない。残すと次に貸すとき元の値を取り違える |
| 貸し借りは錠で1つずつ。同じスレッドの入れ子は通す | 2本が重なると、先に抜けた側が後の側の貸した値を戻してしまう |
| 日本語・部品が読み込まれていない・言語別のモジュールが無いときは何も貸さない | 貸す値が無い。日本語表示では日本語用の送信関数がそのまま使われる |

リクエストは言語別の送信関数を通るが、本文は日本語用の関数が組む。
窓口（`on_request` など）には `req.borrowed` が真、`req.lang` が `ja`、`req.send_lang` が送り口の言語のリクエストとして届く。
足す文と探す目印を `req.lang` で選ぶ MOD は、日本語の目印で探して日本語の文を足す（日本語の本文に英語の文が混ざらない）。
日本語用のプロンプトを英語の送信関数で送ることになるので、出力の言語の指示（次の節の `add_language_rule`）は MOD が足す。
`151_` は `req.send_lang` が日本語でないときに足す。
`151_` は、足した関数を呼んでいるスレッドの間に出たリクエストだけに足す（`on_request` の `managers` に呼べるものを渡す）。
ゲームの関数は、関数の名前と違う名前でリクエストを送ることがある（`colosseum_battle_summarizer` は `guard_battle_summarizer`）ので、名前では絞れない。

#### 出力の言語の指示（`llm.language_name` ほか）

MOD が自分で組むプロンプト（`llm.ask` に渡すもの）は日本語で書き、日本語表示でないときだけ出力の言語の指示を1行足す。

```python
message = llm.add_language_rule([{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
limit = t.pick({"ja": 120, "en": 300}, _lang=llm.prompt_language())   # 字数の上限は MOD が言語ごとの値を持つ。無い言語は英語の値
mark = llm.for_language({"ja": "【土地情報】", "en": "【Region information】"})   # 無い言語は None
```

| 名前 | 中身 |
|---|---|
| `language_name(lang=None, *, source=None)` | プロンプトに埋める言語の名前（`日本語` / `英語` / `繁体字中国語` / `ロシア語`）。表に無い言語は `LANGUAGE_NAME_FALLBACK`（`英語`）。`source` が日本語以外なら英語の名前（`LANGUAGE_NAMES_EN`。無い言語は `English`） |
| `language_rule(lang=None, *, source=None)` | 言語がプロンプトの原文の言語（`source`。省けば日本語）と同じなら空文字列。ほかは `LANGUAGE_RULE` に言語の名前を埋めた1行。`source` が日本語以外なら英語の文面の `LANGUAGE_RULE_EN` |
| `add_language_rule(message, lang=None, *, source=None)` | messages の先頭の system（無ければ先頭の user）の末尾に、改行1つで `language_rule` を足した写し。ゲームが持つ list と dict は書き換えない（`edit_turn` と同じ写し方）。指示が空・足す先が無い・もう入っているときは `message` をそのまま返す |
| `for_language(table, lang=None, *, fallback=None)` | `{"ja": …, "en": …}` からその言語の値。`fallback` を省けば、無ければ None（日本語へも英語へも落とさない。`i18n.translator().pick` との違い）。英語のリクエストを照合する目印に日本語の目印で代わりをしないため。`fallback` に言語コードを渡すと、その言語の行が無い（値が None）ときにその言語の行を引く |

`language_name` / `language_rule` / `add_language_rule` は `lang` を省くと `output_language()`（画面の言語）、`for_language` は `prompt_language()`。

プロンプトを英語で書いた MOD（`mod.json` の `"source_lang": "en"`。§5.17）は `source="en"` を渡す。
日本語表示では英語の文面で「日本語で書く」指示が入り、英語表示では何も足さない。

```python
message = llm.add_language_rule(message, source=i18n.source_lang(__file__))
```

MOD の言語ごとの文（プロンプトに足す文・字数の上限・名前の予備）に無い言語は、英語に落とす。
文は日本語の原文をコードに置き、ほかの言語を `lang/<言語>.json` に書いて `t(原文, _lang=言語)` で引く（§5.17）。
文字列でない値（語の並び・数）はコードの表のまま `t.pick(表, _lang=言語)` で引く。
落とし先はローダの言語ごとの表（`expressions.guide`・`prices.inn_room_name` の `lang`）も同じ英語に揃えてある。
前の版は日本語の原文に落としていた（`for_language(..., fallback="ja")`）。
ゲームのプロンプトのモジュールは日本語・英語・繁体字の3つで、ru は英語の部品を使うので、日本語より英語のほうが近い。
照合の目印のように、ほかの言語の値で代わりをすると困る表は `for_language` を `fallback` なしで使うか、窓口 `prompts`（§5.18）で探す。

| 決まり | 理由 |
|---|---|
| `LANGUAGE_RULE` は「入力に在る名前と id は訳さず、そのまま写す。新しく書く文（説明・台詞を含む）と、新しく作る名前は{language}で書く。」 | 前の文面（プレイヤーに見える文は名前を含めてすべて指定の言語で）では、名前や id を写させるプロンプト（346 の特質の名前、403 の id と名前）で名前を訳させる恐れがあった。写す決まりをこの1行に持たせ、MOD ごとに足していた同じ決まりは外した |
`ru` 表示では、`lang` を省いた指示はロシア語になる。
ゲームの送信関数（`localized_request`）も同じ向きの指示を足すので、指示は2つ入る（答えの言語は未測定）。

字数の上限は MOD が言語ごとの値を持ち、`llm.for_language` で引く（ローダに倍率の口は無い）。
文面は仮の値で、測っていない。
直すときは `llm.py` の定数 `LANGUAGE_NAMES` / `LANGUAGE_NAME_FALLBACK` / `LANGUAGE_RULE` の1か所を直す（英語の文面は `LANGUAGE_NAMES_EN` / `LANGUAGE_NAME_FALLBACK_EN` / `LANGUAGE_RULE_EN`）。
指示の字数に対して実際に返る字数は測っていない（`321_` の 750 字以内の指示に、英語で 1025 字が返った1件がある）。

#### MOD から LLM に1問だけ聞く（`llm.ask`）

```python
from instantale_modloader import llm

text = llm.ask(ctx, "mod_my_question", [{"role": "user", "content": "..."}],
               timeout=30, label="my mod", write=write)

structure = llm.create_structure(ctx, "MyAnswer", {"attribute": (str, ...)})
data = llm.ask(ctx, "mod_my_question", message, timeout=30, structure=structure)
```

| 決まり | 理由 |
|---|---|
| `timeout` はキーワードで渡す（既定値を置いていないので省けない） | 待ちの目安。過ぎたら WARN を出して待ち続ける（打ち切らない。VERIFICATION.md §3.101）。止まったきりの頼みを WARN で見分けるため、目安は必ず決めて渡す。ゲームの送り口へは渡さない（守るプロバイダで打ち切られないように） |
| `message` はリストで渡す | 文字列のまま渡すと `send_request_on_id` で `TypeError`（GAME.md §2.12） |
| `manager_name` は MOD 専用の名前にする | `output_data/` に別々に残り、後から質を見られる |
| 構造化出力の型に `Literal` を使わない | 空の `Literal[]` は pydantic が拒んで、ゲームごと落ちる（`203_probe_create_model` で確認）。型は `str` にして、選べる値は受け取った側で検査する |


`timeout` は待ちの目安で、待ちを打ち切らない。
ゲームの送信関数は `timeout` を受け取るが、待ちを打ち切らない（main_026 で、クラウドもローカルも `timeout=0.5` で返事を最後まで待った。GAME.md §2.12「送信と待ち」）。
`ask` も打ち切らない。
送信関数を別のスレッドで呼び、`timeout` 秒を過ぎたら `still waiting` の WARN を1行出して待ち続け、返ったら `returned after` の WARN をもう1行出す。
打ち切らないのは、ローカルの速さが GPU で何倍も違い、MOD の `timeout` は限られた環境の実測から決めているため。
打ち切ると、遅い環境では MOD の機能が毎回働かなくなる（返事が永久に来ない害より大きい。VERIFICATION.md §3.101）。
送信関数を直に呼ぶ MOD も同じ形にする（`335_`）。

`None` は通信エラーなどで返る。
理由で扱いを分けたいときは `errors=[]` を渡すと、送信が送出した例外がそこへ積まれる（`403_` は `TypeError` のときだけ構造化出力を諦め、タイムアウトでは諦めない）。

#### 返答を読む（`llm.parse_json` / `llm.strip_fence` / `llm.truthy`）

```python
data = llm.parse_json(raw)                  # 囲みと前置きを越えて辞書を1つ
body = llm.strip_fence(raw)                 # コードフェンスを外すだけ（文章のままでも受けられる MOD 用）
changed = llm.truthy(data.get("changed", True))                  # 判らない語は True へ
violation = llm.truthy(data.get("content_violation"), unknown=False)  # 判らない語は False へ
```

「JSON だけを返せ」とリクエストしても、モデルはコードフェンスで囲み、前置きも書く。
言語名を決め打ちで並べて外す実装は、並びに無い言語名（```` ```JSON5 ````）を書かれると JSON を壊す。

`truthy` の `unknown` は項目の意味で決まるので、既定に任せずに考えること。
`changed` を False にフォールバックすると抽出した内容を捨て、`content_violation` を True にフォールバックすると普通の台詞が消える。
偽と読む語には「いいえ」も含む（v1.15.1 から。`338_` が「はい／いいえ」で答えさせるため）。

`as_dict` との違いは、相手がオブジェクトか文章か。
`as_dict` は返ってきたオブジェクト（pydantic のモデル・辞書・JSON 文字列）を揃える。
`parse_json` は、その後ろに「文章から JSON を1つ拾う」を足したもの。構造化経路と非構造化経路の出口を1つにするために使う。
2つの経路それぞれに検証を書くと、片方だけ直したときにすり抜ける。

#### 整数の答えを読む（`llm.whole`）

```python
step = llm.whole(data.get("step"), -2, 2)                  # 段・尺度・増減。範囲に止める
stance = llm.whole(data.get("stance"), choices=(2, 1, 0))   # 決まった値のどれか。無ければ None
```

`whole(value, low=None, high=None, *, choices=None)` はモデルが返した整数を揃えて返す。
読めなければ例外にせず None を返す。

- 真偽値は None（`int` の仲間だが、段の答えではない）
- 文字列は前後の空白と先頭の `+` を外す（`"+2"` / `" 3 "`）
- `float()` で数にしてから `int()` で整数にし、小数は 0 の方向へ切り捨てる（`"2.7"` は 2、`-2.7` は -2）
- 数にならない・NaN・inf は None
- `low` / `high` を渡したら、その範囲に止める（None の側は止めない）
- `choices` を渡すと、整数でない小数は切り捨てずに None にし、範囲に止めた後の値が `choices` に無ければ None にする（1.5 を 1 と読むと別の選択になるため）

四捨五入はしない。
MOD が `int(float(...))` を `try` で囲んで `max` / `min` で止めていた形の代わりに使う。
文字列の数を型を変えずに読むだけなら `frames.to_number`（§5.2）。

#### ゲームが選んでいる LLM（`game_choice`）

```python
llm.game_choice()   # {"inference": "cloud_api_key", "provider": "Claude API", "model": "claude-sonnet-5"}。読めなければ None
llm.CLOUD_API_KEY   # inference の「API キーでクラウド」の値
```

`config.json` の `ai_setting` を読む（`imagegen.backend` と同じ読み方。§5.11）。
`provider` と `model` はゲームの設定画面の表記と同じ。
LLM を切り替えるとゲームが起動し直すので、注入の時に1回読めば足りる。
`is_cloud_runtime()` と違い、最初の LLM リクエストを待たずに分かる（`136_` がタイトル画面に出すのに使う）。

#### 型を grammar で縛る経路（`is_grammar_runtime`）

```python
llm.is_grammar_runtime()     # 内蔵の llama.cpp か、任意の OpenAI 互換サーバー（LM Studio など）か
llm.is_any_server_runtime()  # 任意の OpenAI 互換サーバーか
```

どちらの経路も、返却型から作った grammar で出力を縛る。
型の配列に件数の上限（`maxItems`）を付けると、上限を超える要素を書き始められなくなる。
上限の無い配列は、モデルが書き足し続けてコンテキスト長を使い切ることがある（`139_`。[VERIFICATION.md §3.135](verification/3.135.md)）。
MOD が自分の型に上限を付けるかは、`is_local_runtime()` ではなくこれで決める（`339_`）。
`is_local_runtime()` は内蔵の llama.cpp だけで、互換サーバーが抜ける。

判定は `is_local_runtime()` か `is_any_server_runtime()` なら True、`is_cloud_runtime()` なら False。
まだ決まらなければ `game_choice()` の `inference` が `cloud_api_key` 以外か、`provider` が `任意OpenAI互換サーバー`（`llm.ANY_SERVER_PROVIDER`）か。
`config.json` が読めなければ False（上限を付けない側）。

互換サーバーの経路では、ゲームは型の文をプロンプトに書かない（内蔵の経路は書く。クラウドは API が型をモデルに見せる）。
型の `description` に置いた手引きはこの経路のモデルに届かないので、プロンプトの地の文にも置く（`342_`・`347_`）。

#### リクエストに足す文の上限（`text_limit`）

```python
llm.runs_bundled_llm()   # ゲーム同梱の llama.cpp で推論しているか
llm.text_limit(600)      # 同梱の llama.cpp なら 600、それ以外は None（切らない）
```

MOD がリクエストに足す文（世界の概要など）を、同梱の llama.cpp のときだけ字数で切るための関数（v1.19.0）。
判定は `is_local_runtime()` → `is_cloud_runtime()` → まだ決まらなければ `game_choice()` の `inference` が `local` か。
`config.json` が読めなければ同梱の側（短い方）にフォールバックする。

同梱の MOD は v1.20.0 から使っていない。
同梱の llama-server のコンテキスト長（`--ctx-size 16384`。GAME.md §2.12.1）は、世界の概要を全文足しても収まると測れたため（[VERIFICATION.md §3.95](verification/3.95.md)）。
公開している API なので動作は変えずに残し、v2.0.0 で外す（§3.9「次の API（v2.0.0）で外すもの」）。

### 5.4 `instantale_modloader.state`

世界ごとにデータを分けて持つ MOD が使う。
`world_key(app)` と `world_filename(key)` がどのファイルかを決め、`WorldStore` がその読み書きを持つ。

```python
from instantale_modloader import state

worlds = state.WorldStore(ctx, "npc_profiles", order=ordered_bucket, write=write)

key, bucket = worlds.of(app)      # いま居る世界の (キー, 保存データ)
bucket[npc_id] = record           # 返る dict は保存データそのもの
worlds.save(key)                  # 書く（`order=` が並びを固定する）
```

| 引数 | |
|---|---|
| `dirname` | `state/` 直下のフォルダ名。MOD 専用の名前にする |
| `suffix` | 拡張子（既定 `".json"`） |
| `own` | 自分の記録か。`False` は「他の MOD の記録を読むだけ」の意味で、フォルダを作らず `save()` を拒む |
| `normalize` | 読んだ直後に1度だけ通す。`(控え, 直したか)` を返し、直っていれば書き戻す（古い形の移行） |
| `order` | 書く直前に1度だけ通す。並びを固定する（`state/` の差分が読めるように） |
| `write` | MOD 自身のログ関数。書けなかったときに1行出す |

ロック（`worlds.lock`）は `RLock` で公開してある。
「読んで、書き換えて、書く」を1つのロックで括りたい MOD は `data_lock = worlds.lock` として使う。

他の MOD の記録を読むときの決まりが2つあり、どちらも `own=False` が引き受ける:

- フォルダを作らない。
  相手を OFF にしている人の `state/` に空のフォルダを置かない（§3.11）
- `load(key, fresh=True)` で読む。
  相手はワーカーで書き換えるので、更新時刻と大きさが動いたときだけ読み直す

他の MOD の記録へ書き足すときは、ファイルを直に書かず `state.owner_of(フォルダ名)` で相手の `WorldStore` を引いて通す（`323_` が `311_` / `403_` の記録へ記憶をコピーする）。
相手は読んだ記録を覚えていて、次に `save` するとき覚えている方で上書きするので、ファイルだけに書いた分は消える。
自分の記録（`own=True`）は作った時点でこのレジストリに載る。
None なら相手はこのプロセスで記録を持っていないので、ファイルを直に書いてよい:

```python
owner = state.owner_of("npc_profiles")
if owner is not None:
    with owner.lock:
        owner.load(key)[npc_id] = record
        owner.save(key)
```

`order=` に渡す並べ方は `state.ordered` で書ける:

```python
RECORD_KEYS = ("name", "kind", "since", "notes")

def ordered_bucket(bucket):
    return {key: state.ordered(record, RECORD_KEYS) for key, record in bucket.items()}
```

`ordered(record, keys)` は `keys` の順に、`record` に在る鍵だけを並べた新しい辞書を返す。
無い鍵は足さない。
`keys` に無い鍵は捨てずに、元の順のまま後ろへ回す（後の版で足した欄を、古い版の並びで消さないため）。
中の値は写さない（同じ物を指す）。
辞書でなければ `{}`。
MOD が控えの1件ごとに並べ直す関数を書いていた形の代わりに使う。

注入し直しをまたいで数や控えを持ちたいときは、`sys` の属性に入れ物を置く（§3.5）。
置き方は `state.process_store` で揃える:

```python
store = state.process_store("_instantale_my_mod", {"logged": 0, "seen": set(), "lock": threading.Lock()})
```

| 状況 | 振る舞い |
|---|---|
| 属性が無いか辞書でない | `defaults` から作って置く |
| 在る | 足りない鍵と型の変わった鍵だけを `defaults` の値で埋める。ほかの鍵（数・控え・知らない鍵）は残す |
| 既定値が None の鍵 | 無いときだけ埋める（型を見ると毎回 None に戻るため） |
| 既定値が 0 の鍵に `True` | 残る（`bool` は `int` の子なので `isinstance` の答えのまま） |
| `isinstance` が通らないがクラスのモジュール名と `__qualname__` が同じ | 残す（手で注入し直すとモジュールが読み直され、前の世代が置いた実体は別のクラスになる） |

入れ物の既定値（dict・list・set・bytearray・deque・弱参照の入れ物）は `copy.copy` の浅い写しを置くので、`defaults` をモジュールの定数にしても共有されない。
錠・`threading.local`・`random.Random` などはそのまま置く。
前の版の MOD が置いた入れ物を型を見ずに使うと、旗から集合に変えた鍵で `TypeError` になる（`129_` で起きた）。
MOD が `getattr(sys, 名前, None)` を `isinstance(store, dict)` で確かめて `setdefault` していた形の代わりに使う。

#### 周回のキー（世界×主人公）

主人公が死ぬと同じ世界でもう一度主人公を作れる。
ゲームはセーブを `world_data.json` から組み直す（初期化された同じ世界。GAME.md §2.32）。
世界名だけのキーだと、前の主人公が建てた建物や結んだ契約が新しい主人公に引き継がれる（`331_` の実機）。

```python
key = state.playthrough_key(app)                     # "<世界名>×<主人公名>"
key = state.playthrough_key_of_dict(save_data_dict)  # `World.__init__` の中ではこちら
```

| 何を持つか | キー |
|---|---|
| 世界ごとの設定（BGM・通貨の単位） | `world_key`（周回を跨いで残す） |
| セーブと同じ寿命のもの（建物・主人・契約・帳簿・装備の位置・開いた道・案内文の書き直し・宿の常連・依頼の出所・店の入れ替え日・評判と二つ名・旅の台帳） | `playthrough_key`（`modfacility` / `modnpc` / `301_` / `312_` / `317_` / `321_` / `325_` / `326_` / `327_` / `330_` / `331_` / `333_`） |

世界名だけのキーから周回のキーへ切り替える MOD は、キーを `WorldStore.playthrough` で引く。
前の版が作った世界名だけのファイルが残っていれば、そのとき遊んでいる主人公のものとして全部移し、元のファイルは消す（`adopt`。残すと同じ世界で作り直した次の主人公にもう一度渡る）:

```python
key = worlds.playthrough(app)                   # ふだん
key = worlds.playthrough(app, save_data_dict)   # `World.__init__` の中
bucket = worlds.load(key)
```

移すのは周回のファイルがまだ無いときだけで、確かめるのはキーごとにプロセスで1度。
主人公の名が読めずにキーが世界名のままのときは移さない。

その世界に別の主人公の周回の記録が `state\` のどこかに在るときも移さない（`state.other_playthroughs`）。
世界名だけのファイルは中身から持ち主が分からず、別の周回が在るなら、その主人公の遊びの続きだった
かもしれない。
実機では、死んだ主人公の案内文・開いた道・仲間の装備の位置が、同じ世界で作り直した主人公へ移った。
持ち主が移し損ねても空から始まるだけで、他の主人公の遊びの続きを渡すより損が小さい（`world_filename` と同じ判断）。
移さなかったときは、見つけた周回を添えて1行残す。
`333_` は主人公の分を名前で見分けるので、主人公の分だけは同じ条件でも移し、仲間の分（`npc:<id>`）を残す。
`333_` は世界名のファイルに複数の持ち主（主人公と仲間）が入る形だったので、この主人公の分だけを移す自前の移し方を持つ。
`301_` の `quest_clients.json` は全周回ぶんが1つのファイルで、中のキーを同じ決まりで自前で移す（ファイルの中に同じ世界の別の周回のキーが在るときも移さない）。
同じ周回の副ファイル（`<鍵>.cast.json` / `<鍵>.reroll.json`。語幹が `<鍵>.cast` になる）は、別の主人公の周回と数えない。

- 主人公の名は `save_data_dict["player_data"]["name"]` → 実行時の `app.player.name` の順。
  読めなければ世界名だけ（前と同じファイル）
- 新しい主人公を始めている最中（`start_game` の中）は、作成画面の名前を使う（`state.new_game_player`）。
  この間の `World.__init__` に渡るセーブにはまだ主人公の名前が無く、ゲームを閉じずに作り直すと `app.player` は前の主人公のまま（GAME.md §2.32）。
  名前はローダが `scripts.create_world:CharacterVM.to_dict` の戻り値から記録する。
  `playthrough_key(app)` は、この間は `app` を見ずに始めている世界とその名前で返す。
  世界名だけの記録を移す `adopt` は、キーの世界と同じ世界の記録だけを移す
- `World.__init__` の中では `app` の辞書も `player` もまだ前の周回を指していることがある。
  引数の `save_data_dict` を `playthrough_key_of_dict` に渡し、建て直しの間はそのキーを持ち回る（`modfacility` / `modnpc` の `keyed`、`330_` / `331_` の `state["key_override"]`）
- 建物や主人の id は周回をまたいで重なる（`<土地>-<番>`）。
  レジストリはプロセスで1つなので、ロードのたびにレイヤーを登録し直す（`331_` の `keepers_registered.clear()`）。
  `modfacility.forget` は記録のコピーも捨て、新築は `spawn(fresh=True)` でコピーを使わない（残すと新しい主人公の宿が前の主人公の宿の名で建つ。実機）
- 同じ名前で作り直すとキーも同じになる（セーブに周回の id は無く、`original_ability_scores` も `age` も遊んでいる間に変わる）。
  前の周回の記録は、新しい主人公を始めるときにローダが退避する（下の「新しい主人公を始めたときの退避」）
- セーブに入る実体を MOD がプロセスの中だけに持つなら（`333_` の装備欄の品）、`World.__init__` をフックして同じ周回のロードでも捨てる。
  残すと、セーブの後で手に入れた品が保持していた実体から拾い直されて増える

#### 新しい主人公を始めたときの退避

ゲームのセーブは世界に1つで、新しい主人公を始めるとセーブを骨格から組み直す（GAME.md §2.32）。
この時点で、その世界の周回の記録はどれも対応するセーブを失っている。
同じ名前で作り直すと周回のキーが同じになるので、残したままだと前の主人公の記録が新しい主人公に渡る。
`407_` では、「渡した」のフラグだけが残り、品は新しいセーブに無く、装備欄が空のまま作り直されなかったと報告があった。

そこでローダは、`start_game`（ローダの連携 API `loads.NEW_GAME`。§3.3.21）の中で、登録された前の処理より先にその世界の記録を `state/_retired/<世界>/<日時>/<元の相対パス>` へ移す（`state.retire_world`）。
削除はしない。

| 移すもの | 決め方 |
|---|---|
| 周回のキーのファイル（`<世界>×<主人公>…`。副ファイルも） | どのフォルダでも。主人公の名前を問わない |
| 世界名だけのファイル（`<世界>` ＋ `.json` / `.jsonl` / `.cast.json` / `.reroll.json`） | `"state_lifetime"` で `"save"` と宣言したフォルダ（§3.11）と、ローダの記録（`state.LOADER_SAVE_DIRS`）だけ |

- 移した後は、このプロセスの記録（`WorldStore`。`state.owner_of` のレジストリに載るもの）のキャッシュを全部捨てる。
  捨てないと、前の周回の中身を覚えた `WorldStore` が次の `save` でファイルを作り直す
- 退避した周回も `other_playthroughs` が別の周回として数える。
  退避の後に残った古い世界名だけの記録は、新しい主人公へ移らない
- 1つのファイルの中にキーごとの記録を持つ MOD（`301_` の `quest_clients.json`・`307_` の `road_travel.json`）と、記録を `WorldStore` の外のメモリにも持つ MOD（`122_`・`336_` の追手・ローダの値切りの固定）は、`loads.NEW_GAME` の `before` で `call.world` の分を自分で捨てる。
  捨てた分は `state.retire_entries` で同じ退避のフォルダに書き残す。
  キーがその世界のものかは `state.key_in_world`
- `323_` は、その世界で置いた予約を「終了」にする（置き直さない。まだ置いていない予約は新しい主人公の世界へ置く）
- 世界名は `start_game` の引数で決める。
  始まった世界の `world_key` と食い違えば、ローダのログに WARN を残す
- `NEW_GAME` の共通フックはローダが注入のたびに設置する（登録する MOD が無くても退避は走る）
- 続きから（`load_game_new`）は `start_game` を通らないので、何も移らない（VERIFICATION.md §3.129）

#### ローダのモジュールが持つ記録（`SysWorldStore`）

`modnpc` と `modfacility` は周回ごとの記録を `sys` の属性に置き、注入し直しをまたいで持つ。
繋ぎ方は同じで、違うのは3つの名前（`sys` の属性名・`state/` のフォルダ名・建て直しの間のキーの属性名）だけ。

```python
_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)
_stores.bind(ctx, write)     # `install` が毎回呼ぶ。2回目からは同じ保存データを今の `ctx` に繋ぎ直す
_stores.store()              # 保存データ。`bind` がまだなら None
_stores.bucket(app)          # (周回のキー, 保存データ)。周回が分からなければ (None, None)
state.jsonable(value)        # 保存データに入れてよい値か（JSON にできるものだけ）
```

建て直しの間のキーは `with modfacility.keyed(key):` / `with modnpc.keyed(key):` で設定する。
設定されている間は `bucket` がそのキーを優先する。
抜けるときは入る前の値へ戻す（入れ子にしても外側のキーを消さない）。
キーが空なら何も設定しない。
ローダ自身の建て直し（`world_init` / `restore_world`）もこれを通す。
`World.__init__` を MOD が直にフックし、orig の後で `spawn` / `place` を呼ぶときは、両方をキーで囲む（例は `331_` の `world_loaded`）。
キーは引数の `save_data_dict` から `playthrough_key_of_dict` で決める。共通フックが設定したキーは orig の中で消えている。

#### ワールド個別の設定をゲームの中で重ねる（`WorldSettings`）

設定画面のワールド別の画面（`modtool.world_settings_main`。§3.12.1）が `state\<dirname>\<世界>.json` に書いた差分を、ゲームの中でいまの世界のときだけ一括設定に重ねる。

```python
def apply(ctx):
    settings = state.WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=write)

    def enabled(app):
        settings.refresh(app, globals())   # いまの世界の値をモジュールの定数へ。変わったかを返す
        return bool(ENABLED)
```

| 引数 | |
|---|---|
| `dirname` | `state\` の下のフォルダ名（設定画面の `modtool.state_dirname(MOD_DIR)`。番号を除いた MOD の名前） |
| `names` | 世界ごとに変えられる設定の名前 |
| `base` | 一括設定の値の入った辞書（ふつうは `globals()`）。作ったときに `names` の分を写して持つ。`base` に無い名前は外し、`write` があれば WARN を書く |
| `write` | MOD 自身のログ関数。型の合わない値を捨てたときに、世界・名前・値の組ごとに1度だけ WARN を書く。無くてよい |
| `aliases` | `{旧い名前: 新しい名前}`。旧い名前で書かれた値を新しい名前の値として読む（新しい名前が先） |
| `check` | `check(name, value, base) -> bool`。既定の型の照合の代わりに使う。真なら値をそのまま使う。投げたら記録して使わない |
| `follow_file` | 真（既定）は呼ぶたびにファイルの更新時刻と大きさを見て、変わっていれば読み直す。偽は世界が変わったときだけ読む |

| メソッド | 返す値 |
|---|---|
| `values(app)` | いまの世界の `{名前: 値}`。全項目そろう（控えの無い項目は一括設定） |
| `value(app, name, default=None)` | いまの世界の1項目。`names` に無い名前なら `default`。その都度引く形はこれ |
| `overrides(app)` | 一括設定と違う項目だけ（ログに出す用） |
| `refresh(app, target=None)` | いまの世界の値を `target` に反映し、前に反映したときから変わっていれば True。`target` が辞書なら `update`、呼べる物なら `target(values)`、None なら変わったかだけを返す |
| `forget()` | 覚えた値と反映の印を捨てる。次の `refresh` は必ず反映し直す |
| `record(world)` / `world(app)` | その世界の控え（写し）／いまの世界の鍵（`world_key`） |

`base` を作ったときに写すのは、`refresh(app, globals())` が同じ辞書を上書きするため（後から読むと、前の世界の個別の値を一括設定と取り違える）。
ローダは一括設定をモジュールの定数に書いてから `apply()` を呼ぶ（§3.8）ので、`apply()` の中で作る。
モジュールの直下では作らない。

既定の型の照合（`WorldSettings.accept`）:

- 控えに無い項目と `null` の項目は一括設定のまま
- `type(値) is type(一括設定)` なら使う（bool を int として通さない。設定画面の読み方と同じ）
- int と float は入れ替えて受け、一括設定の型に直す。
  int の設定に整数でない float・`nan`・`inf` は受けない（切り捨てると書いた値と違う数で動くため）
- ほかは一括設定に戻す。
  一括設定が None の項目は、既定の照合ではどの値も通らない

`refresh` が比べるのは `(世界, 値の組)` で、世界が替われば値が同じでも True を返す。
初回は必ず True（一括設定でも反映する）。
反映が投げたら記録して False を返し、次の呼び出しでもう一度反映する。
`app` が None なら一括設定を返す（`ui.find_app()` で探しはしない。要るなら呼ぶ側が渡す）。
控えの器は他の MOD の記録を読むとき（`own=False`）と同じく読むだけで、`state\` にフォルダを作らず、`owner_of` の台帳にも載らない。
MOD が世界の鍵と控えの署名を自分で持って `globals()` を書き換えていた形の代わりに使う。

### 5.5 `instantale_modloader.jobs`

LLM を待つような重い処理を、ゲームのスレッドから外して直列にこなす。

```python
from instantale_modloader import jobs

worker = store["worker"] = jobs.rebind(
    store["worker"]
    or jobs.Worker(ctx, compile_area, name="area_chronicle",
                   label="area chronicle", key=job_key,
                   max_pending=MAX_PENDING, on_drop=note_dropped),
    ctx, compile_area, write, on_drop=note_dropped)

if worker.enqueue(job):
    write("編纂を予約: ...")
```

引き受けているのは5つ:

1. **直列にする**（ローカルの推論は1つのモデルを取り合うので、並べても速くならない）
2. **溢れたら古い方から捨てる**（推論が返らない間に会話を続けても際限なく溜めない）
3. **同じキーの仕事を二度積まない**（`key=` を渡したとき。待っている間も処理している間も）
4. **仕事が無ければスレッドを自分で終える**（注入し直したときに前の世代のスレッドを残さない）
5. **例外を捕まえて続ける**（1件の失敗で以後が全部止まると、遊んでいる側からは何も起きなくなる）

MOD 側に残るのは、何をログに出すかだけ（`on_drop` / `on_done` / `enqueue` の戻り値）。

`rebind` で新しい `run` になるのは、繋ぎ替えた後に取り出す1件から。
既に走り出している1件は最後まで前の世代の `run` でこなす（走っている1件を止める手立ては持たない）。

`on_drop` / `on_done` も `apply()` の中のクロージャなので、作るときに渡したものは付け替えるときにも渡す。
渡さなければ前の世代のものが残り、注入し直しても終わった後の処理だけが古い版のまま動く（`408_` で、立ち絵の読み直しが一度も走らなかった）。

付け替えはメソッドの `worker.rebind(...)` ではなく関数の `jobs.rebind(worker, ...)` で行う。
Worker はプロセスに残るので、同じゲームへ注入し直すと前の版のローダのクラスで作られたものが来る。
そのメソッドは `on_drop` / `on_done` を受けず、渡すと `TypeError` で `apply()` ごと落ちる。
関数の方は、受けなければ属性へ直接入れる。

`Worker` と `WorldStore` はどちらも `apply()` の外に置くこと。
`apply()` は1プロセスで何度も呼ばれる（§3.5）ので、中で作るとスレッドが増える。
ロックも別インスタンスになり、同じファイルを排他なしで read-modify-write できてしまう。
プロセス側（`sys` の属性）に置き、`apply()` のたびに `rebind(ctx, ...)` で今の世代へ繋ぎ替える。

### 5.6 ゲーム内の日付（`ui.game_day`）

```python
day = ui.game_day(app)      # 読めなければ None
```

日付は世界に1つ（`world.days_elapsed`。GAME.md §2.16）で、進めるのは `InstantaleApp.elapse_days`。
`app` でも `World` インスタンスでも受ける（`World.__init__` をフックする場面では `app.world` がまだ埋まっていない）。
実行時の世界がまだ無いとき（ロードの途中）は `world_dict["world_data"]` から拾う。

### 5.7 `instantale_modloader.modnpc`

MOD だけが持つ NPC と、正規 NPC へのレイヤー（プロンプトとフック）。
`npcs.make_npc`（§3.2.3。セーブに残る本物）の逆で、ゲームが id で引く場所には現れない。

> 残さないのは機械的な参照（`npcs` の項目・`party`・ボタンの引数・敵の辞書）で、
> ロードのときに名簿を引いて落ちるもの。
> 遊んだ記憶（ほかの住人の `current_log` / `life_log`、プレイヤーの記憶）には
> 名前が残り、消さない。ゲームが書いた文章で、居なくなった住人と同じ扱い
> （下の「残る足跡」）。「セーブに一切残さない」ではない。

```python
from instantale_modloader import modnpc

def apply(ctx):
    modnpc.install(ctx, write=write)          # 共通フック。何本の MOD が呼んでも1つ

    npc_id = modnpc.register("330_my_mod", key="innkeeper",   # mod:330_my_mod:innkeeper
                             fields={"name": "宿の主", "profile": "..."},   # 組むときの初期値
                             on={"world": on_world}, notes=add_rumor)
    modnpc.spawn(app, npc_id)                 # 組んで world.characters に載せる
    modnpc.place(app, npc_id, area_id, facility_id, owner=True)

    modnpc.register("330_my_mod", npc_id="42", notes=lambda info: "…")   # 正規 NPC のプロンプトに足す

    taken = modnpc.names_in_use(app)          # 人を作る前に。名前を決める材料
```

名前は世界で1つにする。
人を作る MOD は、名前を決める前に `names_in_use(app)` を見る。
集まるのは実行時の名簿・セーブの生データ・他の MOD が登録した NPC のうち今の世界に居る人（名簿に載っているか、どこかに置かれている）・プレイヤーの名。
レジストリは世界をまたいでレイヤーを残すので、レイヤーの名前を全部数えると、前に読んだ周回の人物との重なりで今の人物が改名される。
`World.__init__` の中から呼ぶときは `names_in_use(app, world=self, save_data_dict=save_data_dict)` とし、生データと主人公の名を引数のセーブから読ませる。
名前が重なると、ゲームが名前で置いているものを2人で共有してしまう。
立ち絵は名前のフォルダ（`characters\<名前>\`。GAME.md §2.31）に置かれ、無ければ作り、以後は再利用する。
後から同じ名前で立った人物は、先に居た人物の顔になる（実機。中身は本人のままで、顔だけが同じ。VERIFICATION.md §3.68）。
既に重なっている人物は `330_` / `331_` が据えるときに空いている名前へ変える。
MOD どうしは相手の名簿を知らないので（§3.2.3）、跨いだ集約はローダが持つ。
建て直しで自分の名前まで避けないよう、自分の id は `skip` に渡す。

| 何を | どうなるか |
|---|---|
| id | `mod:<持ち主>:<鍵>` の文字列。整数の連番とは名前空間が分かれる |
| `fields` | セーブの項目名（`npcs.NEW_NPC_TEMPLATE` の33項目）で受ける、組むときの初期値。記録にコピーが在ればそちらを優先する（ゲームの「新規作成時の値」と同じ扱い） |
| 生データ | `spawn` が33項目のコピー（`plain_data`）を `save_data_dict['npcs']` / `world_dict['npcs']` に同じ辞書として置く。ゲームの詳細生成（`generate_npc_detail`）はそこへ書く |
| 関係の初期値 | `plain_data` は `relationship` に `default_relationship()` を書く。`DEFAULT_RELATIONSHIP`（`警戒心がある` / `初対面`。公開の定数で値は日本語の原文のまま）の感情と関係の語をゲームの訳（`i18n.game`）にした写しで、英語の世界では `Wary` / `Stranger`（英語の世界のセーブの NPC の関係はこの語で書かれていた）。日本語表示では `DEFAULT_RELATIONSHIP` と同じ中身 |
| 保存 | 共通フックが実体を記録へコピーし（`snapshot_all`）、施設と主から外し、名簿と生データの辞書を `_RosterView`（反復では隠し、id では引ける）に差し替え（`settings/loader.json` の `"modnpc_lift_roster": false` で差し替えない。計測用で、既定は差し替える）、id が載る他のコンテナ（選択肢・自由入力・パーティ・戦闘中の敵。`scrub_saved_refs`）からも除いて、保存の後に戻す |
| ロード | 実体は捨てられ、レイヤーに `on["world"]` が来て、記録から組み直して置く（`restore_world`。その持ち主のレイヤーが登録されているものだけ） |
| 記録 | ローダが `state\modnpc\<世界×主人公>.json` に持つ（周回のキー。§5.4）（持ち主ごとに `{id: {snapshot, spawned, place}}`）。MOD 固有の続き（出資の帳簿など）は `state.WorldStore`（§5.4） |

正とするのは実体1つ。
ローダは値の変換も戻しもしない。
MOD の NPC は実体に直接書き、保存のたびにローダが実体を記録へコピーする（正規 NPC でゲームがやっている保存を、場所を変えてやる）。
正規 NPC の項目を書けばそれは本物の変更で、ゲームがセーブに書く（戻すのは書いた MOD の責任）。
「正規 NPC の項目をセーブに残さず画面上だけ変える」機構は持たない。
実行時に差し替えて保存の直前に戻す往復は、その間にゲームが書いた値を消す・世界をまたいで残る・保存のタイミングで漏れる、という同期の不具合を作る。
要るのは「変装」と「行事の画像」くらいで、どちらも本物を書き換えて MOD が戻す形で成り立つ。

レイヤーは持ち主ごとに1つで、同じ `(持ち主, id)` の登録は差し替わる。
`apply()` は注入のたびに走る（§3.5）ので、ここが重なる作りだと世代のぶんだけ積み上がる。

> 実体を捨てて組み直すのは、その id の持ち主がレイヤーを登録し直し、かつその実体が前の世代で組まれたとき
> （`built_in != patch._generation`。`modfacility` と同じ規則）。
> 別の MOD が同じ id（MOD の NPC）に被せるレイヤーを登録し直しても実体は残る。
> 誰の登録し直しでも捨てると、`229_` が施設の主（`331_` の主人）に被せるたびに
> 参照が落ち、`place` が `.location` を据えられずに会話の一覧から消える。
> 参照だけ落ちて実体が名簿に居るときは、`spawn` / `place` / `snapshot_all` が名簿の実体を採る。
>
> 世代で見るのは、MOD が「レイヤーの登録は1度だけ」にしなくて済むようにするため。
> 「登録し直したか」で見ると、再描画のたびにレイヤーを登録する MOD が毎回 `Character` を組み直す。
> それを避けて MOD 側が「レジストリにレイヤーが無いときだけ登録する」とすると、レジストリは注入をまたいで生きるので
> 前の版のレイヤー（`notes` / `fields`）が残り続ける（実機。`331_` の主人に足した
> 出資者の一文が、注入し直してもプロンプトに出なかった）。
> ログを流したくない MOD は、`apply()` ごとに空から始まる集合で1度だけ登録すればよい（`331_`）。

> いま話している相手だけは掃除から外す（`talking_with`）。`in_conversation` は真偽ではなく
> 話している相手の id で、ゲームは会話の途中を保存して再開できる（流れは `current_conversation_history`）。
> 相手の id をフラグや選択肢から除くと、ロードしても会話から再開できない。
> 相手の居ない残骸だけが並ぶ（実機。「NPC が消えた」）。
> ロードは `restore_world` が名簿を戻してから続きが動くので id は解ける。
> 会話していない MOD の NPC への参照は除く。

> 持ち物は品ごとに辞書へ変換する（`items_of` / `set_items` → `instantale_modloader.items`）。
> `Character.inventory` はコンテナのオブジェクト（`ItemContainer`）で、その中の品も `Item` の
> オブジェクトで、どちらも JSON に変換できないので、そのまま記録すると持ち物が全部消える
> （`331_` の店の主人に品が7つ在っても記録は空だった）。
> 記録するのはセーブと同じ12項目の辞書、戻すのはゲーム自身（`generate_item_from_dict`）。
> `Character.__init__` は `inventory` を受けないので、組み直した後に入れ直す。
> この知識は `items` に1か所だけ置く（`330_` の保管庫もそこを呼ぶ）。

> 品を作る入口の戻り値は品ではない（GAME.md §2.13.1.5）。
> `generate_item_from_item_data` は `(Item, 鍵)`、`generate_item_from_dict` は None を返し、品はどちらも持ち物へ入る。
> 入口をフックして作った品に手を入れる側は、`items.made_item(入口の名前, 戻り, args, kwargs)` で品を取り出す
> （`args` は `self` を除いた位置引数。dict の入口は渡されたキーで持ち主の持ち物から引く）。
> 戻り値を品として読むと効かない（共通フック `prices`・`134_`・`409_` の生成のラッパーで起きた。VERIFICATION.md §3.121）。

> 正とするのは名簿の実体。
> 本体は詳細生成（会話の直前）の後に `Character` を作り直して
> `world.characters[id]` を差し替える（`331_` の実機。`config['difficulty_level']` が変わり
> 別のオブジェクトになった）。記録の参照だけを信じると、置いたつもりの人物がどこにも居ない。
> `_character_at` は名簿を先に見て記録を合わせ、差し替わっていれば `replace_if_stale` が
> 記録の置き場所へ据え直す（詳細生成の直後に共通フックが呼ぶ）。

`register` の引数:

| | 効く場所 |
|---|---|
| `fields` | MOD の NPC を組むときの初期値 |
| `prompt` | `llm_manager:conversation_*` の引数。名前で開いて渡すので、`messages` も `retrieved_knowledge` も触れる（GAME.md §2.24） |
| `hireable` | 仲間にできる人物か。既定は False（下の「雇える人物」） |
| `notes` | 相手の素性に足す文章を返す関数（`fn(info) -> str / None`）。共通フックが1回だけ複製を作って `profile` の末尾に繋ぎ、引数を差し替える。本物には触らない |
| （`info`） | `prompt` と `notes` に渡る辞書。`site` / `app` / `npc_id` / `character` / `args` / `owner` と `lang`（プロンプトの言語。包んだ会話の関数のモジュールの言語で、`llm.Request.lang` と同じ決め方）。足す文の言語は `info["lang"]` で選ぶ（§5.3） |
| `on` | `world` / `conversation_start` / `conversation_end` / `detail` / `detail_done` / `image` / `save` |
| `place` | 施設の名簿と主、実体の `.location` / `current_node` / `current_area`（外すと元へ戻す） |

> `place` には `world` を渡す。
> `World.__init__` をフックしている間は `app.world` がまだ前の世界で、
> 渡さないと前の世界の施設に置く（そこには前の建物が残っているので引けてしまい、成功する）。
> 実体の `.location` が古いオブジェクトになり、会話の一覧はその人物を出さない
> （一覧は `world.characters` を走査して各人物の `.location` を今の施設と突き合わせる）。
> 置いたかどうかを記録（`placed`）で判じる側も、世界を読み直したら実体で見直すこと
> （`331_facility_investment` の実機）。

**ハンドル**（`modnpc.get(app, id)` → `Npc`）。
ModNPC でも正規 NPC でも同じ形。
読み書きとも実体へそのまま通す。

```python
npc = modnpc.get(app, "mod:330_my_mod:innkeeper")   # 居なければ None
npc.is_dead                                         # config['is_dead']（読み書き）
npc.profile / npc.skills / npc.image_src            # セーブの33項目が同名のプロパティ
npc.physical_integrity                              # ローダが知らない属性も実体へそのまま通す
npc.profile = npc.profile + "\n今日は休み"           # 実体へ書く（ModNPC は写しにも同じ値）
npc.character / npc.config / npc.data / npc.snapshot()   # 実体／その config／ModNPC の写し／いまの写し
npc.in_world / npc.exists / npc.is_mod
npc.place(area, facility) / npc.despawn() / npc.unregister(owner)
```

生データ（セーブに書き込まれる側）を触る API はハンドルに無い。
`data` は ModNPC のコピーだけを返し、正規 NPC では None。
正規 NPC の生データを触るなら `npcs.make_npc` や `save_data_dict['npcs']` を直に使う（セーブの改変。片付けは MOD の責任）。
HP は `current_hp` / `max_hp` / `original_max_hp` の3つ組（GAME.md §2.22。1つだけ動かすと本体の不変条件を破る）。
コピーに入るのは JSON に変換できる項目だけで、`location` などの実行時のオブジェクトは `place` の記録が持つ。

#### 隠す先は名簿だけではない（実セーブで確認）

自由入力の `PhaseSpec`（`function_correspond_to_input` など）、パーティ（`party` / `original_party`）、戦闘中の敵（`current_enemy_dict`）にも id が並ぶ。
`hide` はこの3種類を保存の間だけ除く（`SAVED_SPEC_ATTRS` / `SAVED_PARTY_ATTRS` / `SAVED_ENEMY_ATTRS`）。
id を載せるコンテナを新しく見つけたら、ここへ足す。

実行中の選択肢（`buttons` / `buttons_backup` / `buttons_backup_for_shopping`）は除かない。
`game_variables.buttons_backup` には `{"spec": {"cls_name": "ConversationStartManager", "args": ["35"]}}` が保存されている。
これを除くと、「会話する」の一覧を出したまま保存したとき、MOD の NPC の項目だけが抜けた一覧が保存される。
ロードすると「やめる」だけの画面が戻る（実機。店で主人の一覧を出したまま保存→ロード）。
ゲームは一覧を出したままの保存を再開できるので、その挙動を壊さない（会話の途中の `in_conversation` と同じ判断）。
押されるのは `restore_world` が NPC を戻した後なので id は解決できる。

#### 会話の続きはセーブに書かない

セーブのファイルには、MOD の人物を指す会話の続きと選択肢を書かない。
書いてあると、ローダごと外して読んだときに落ちる（会話の相手を `world.characters` から引く。外した側にはフックが無いので、読み込みでは避けられない）。
実行中の `app` の値は触らず、書き出しの直前（`scripts.save_codec:write_obfuscated_json_file`）に、渡された辞書の写しから外す（`strip_talk_from`）。

| セーブの `game_variables` の項目 | 書く値 |
|---|---|
| `in_conversation` が MOD の人物 | `False`。`in_action_in_conversation` も `False`、`current_conversation_history` は空 |
| そのときの `buttons` / `function_dict_correspond_to_input` | 会話の前の値（`buttons_backup` / `input_backup`。ゲームが会話の終わりに戻すのと同じ） |
| `buttons` / `buttons_backup` / `buttons_backup_for_shopping` | MOD の人物を指すボタンを除く。1つも残らなければ「やめる」（`JustSetButtonToNormalPhase`）を置く。字はゲームの訳の表（`i18n.game`）で引く |
| 自由入力の3つ（`function_dict_correspond_to_input` / `input_backup` / `input_backup_for_shopping`）が MOD の人物を指す | `FreeInputStart` |
| `pending_employment` が MOD の人物を指す | `None` |

外した元の値は、書いた後の項目と経過日数から作った印（`talk_stamp`）と一緒に `state\modnpc\<周回の鍵>.talk` に控える（`keep_talk`）。
読み込みでは、`World.__init__` の後、人物を戻してから、印がセーブと合えば控えをセーブの辞書へ戻す（`put_talk_back`）。
ゲームはその後にここから選択肢と会話の続きを組むので、MOD を入れたままなら保存の前と同じ画面で始まる。

`modfacility` も同じ書き出し口で、建物の中の立ち位置をセーブの写しから外す（§5.8）。
どちらも `game_variables` の同じ項目を書き換えるので、外す順と戻す順を `_savecopy` が決める。
書き出しは会話の続き → 立ち位置、読み込みは立ち位置 → 会話の続き。
2つの関所は同じ関数を別々に包んでいて、どちらが外側になるかは関所を立てた MOD の順で変わる。
そのため包みの入れ子には頼らず、外側の包みが段（`_savecopy.stage`）を順に1回だけ通す。

- 印が合わないセーブ（MOD なしで遊んで保存し直した）には戻さない
- 相手が世界に居ない項目は戻さない（その持ち主の MOD だけを外した）。一覧は居る人の分だけ戻す
- MOD の施設の id（`MovePhaseManager` の引数など）は人物として扱わない。人物と見るのは、登録簿に居る id と、会話の `PhaseSpec`（`Conversation…`）の引数

#### 雇える人物（`hireable`）

既定では仲間にできない。
`InstantaleApp.add_party_member` をフックして断り、記録を残す（`on["party_refused"]`）。
仲間は生データが `save_data_dict['npcs']` に在ることが前提で、店や施設の主を連れ出させる用も無いため。
`register(..., hireable=True)` の人物だけは、雇う・連れ歩く・別れるをゲームの処理のまま通す。
持ち主のレイヤーの値だけを見るので、被せた別の MOD が雇えるようには変えられない。

募集した冒険者のように、人数も id も遊んでいる間に決まる人物は、次の3つで扱う（`320_`・`336_` の同房の囚人）。
仲間にしない人物（`339_` の刺客）も、`adopt` と `create` に `hireable=False` を渡せば同じ形で扱える（下の「雇えない人を遊んでいる間に作る」）。

```python
OWNER = "320_guild_adventurer_recruit"          # 記録に入るので変えない

def apply(ctx):
    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, write=write)       # 記録に在る人を、1人ずつ登録しなくても戻す

npc_id = modnpc.create(app, OWNER, fields, area_id, facility_id,    # 作って置く。id はここで振る
                       config={"level_of_detail": 1, "difficulty_level": 12}, write=write)
```

| 関数 | 役割 |
|---|---|
| `adopt(owner, ctx, *, hireable=True, on=None)` | 記録に在る `owner` の人物をロードで戻す。読み直さずに注入し直したときも、抜けている人を戻す（`rejoin`）。`on` は `create` で作った人にもその場で効く |
| `create(app, owner, fields, area_id, facility_id, *, config=None, enrolled=True, hireable=True)` | 1人作って施設に置く。`npcs.make_npc` と同じ引数で、セーブに残さない側。`enrolled` なら土地の冒険者の名簿にも載せる。作れなければ None |
| `settle(app, npc_id, area_id, facility_id)` | 施設へ動かす（ゲームの `move_npc_to_facility` を通す） |
| `enroll(app, npc_id, area_id)` | 土地の冒険者の名簿に載せる |
| `is_hireable(npc_id)` / `is_unhireable(npc_id)` | 雇える MOD の人物か／仲間にできない MOD の人物か |

ほかの MOD の NPC との違い:

| 何を | どうなるか |
|---|---|
| 組む | `World.generate_character` に組ませる。ほかの MOD のフック（改名など）も本物と同じに通る |
| 居場所 | ゲーム（雇う・別れる・移動）とほかの MOD（旅など）が動かすので、`place` は使わず、保存のたびに実体から読む |
| 保存 | パーティ（`party` / `original_party`）・戦闘の離脱者と降参した敵・冒険者の名簿からも隠す。パーティは `_RosterView` に差し替えるので、保存の間も id では引ける。会話中の相手でも、パーティと名簿からは外す |
| 保存の間の読み書き | 保存は別スレッドで走るので、その間も名簿やパーティは書き換わる。戻すのは外した id だけで、間に足された人と外された人はそのまま残す。`app.party` を反復しても雇える人物は出ないので、仲間を数えるなら `ui.party_member_ids`、辞書ごと読むなら `ui.whole_store(app.party)` を使う。保存が重なったら、最後に終わったほうが戻す |
| 記録 | 居場所のほかに、パーティの中の位置と人数・戦闘から逃げて預かりに居ること・載っている名簿・身に着けている品（装備欄の MOD が持っている分も）を入れる |
| ロード | `World.__init__` の後、ゲームが仲間を組む前に、セーブから読んだ `game_variables['party']` へ id を差し込む。外している間に別の人を雇って人数が埋まっていれば差し込まず、最後に居た街に残る。戦闘の途中のセーブで預かりに居た人は、預かりへ戻す |
| 片付け | `unload` はパーティと名簿からも外す。記録は残すので、注入し直すと仲間に戻る |

**雇えない人を遊んでいる間に作る**（`create(hireable=False)` / `adopt(hireable=False)`）。

- 初期値（`fields`）が MOD のコードに無いので、戻すのは記録の写しから。
  作った後に詳細の生成や強さの調整で中身を変えたら、`snapshot_all` で写しを取り直す。
  写しの無い記録（作る途中で落ちた）からは組まない
- 用が済んだら `unregister(owner, npc_id, app=app)` で世界と記録から消す。
  `npc_id` を省くと、その MOD のレイヤーが全部外れる（`ANY` に積んだ `notes` も）
- 注入し直しても組み直さず、居る実体を使い続ける。
  `unload` は世界から降ろすが、記録は残す
- 戦闘の敵にできる（`BattleStartManager(app, 'specific', [id])`）。
  先に詳細の生成を通して HP とスキルを埋める。
  戦闘の途中の保存には、敵の中身が名前の鍵で入る（`current_enemy_data`。id は入らない）。
  読み直した後の敵は名簿の人物とは別の実体で、`id` は None（VERIFICATION.md §3.98「刺客をセーブに書かない」）

> ロードの後の居場所: ゲームは `load_game_new` が返った後のフレームでも、`World.generate_character` で人物を1人ずつ組み直す。
> 生データに居場所が無いので、`World.__init__` の後に置いただけでは最初の街の入口に立つ（実機）。
> 共通フックが `generate_character` の直後に、雇えない MOD の人物を記録の置き場所へ据え直す。

MOD の NPC を一律に外している MOD は、雇える人物までは外さない。
「ゲームの人物と同じに扱ってよい相手か」は `is_mod_npc` でなく `is_unhireable` で見分ける（`336_` / `337_` / `339_`）。

MOD を外すと、仲間に居ても居なくなる。
会話している途中のセーブは、外して読むと会話の前の画面から始まる（上の「会話の続きはセーブに書かない」）。
依頼の途中・戦闘中のセーブも落ちない。

セーブに残してよい人物（MOD を外しても居続けてほしい人）は `npcs.make_npc` で本物として作る（片付けはその MOD の責任。GAME.md §2.23）。

#### 残る痕跡と、他の MOD との関わり

- 住人の記憶には名前が残る（実セーブで確認。`npcs/<id>/current_log` に「…測定用の来訪者に対し…」）。
  これはゲームが書いた文章で、id ではないので壊れないが、MOD を外すと居ない人物の話が残る。
  これは消さない。
  ほかの住人の要約は LLM が混ぜて書いた文で、名前だけ抜くと文が壊れ、1件ごと消せば本物の記憶を削ることになる。
  倒れた住人や `326_` で旅立った住人と同じで、居たことは記憶に残る。
  方針は「機械的な参照は残さず、記憶は残す」。
  名前を本物と重複させると痕跡が別人に付くので、名前は作る側が決める
- 名簿を走査する MOD は MOD の NPC も拾う（`120_` の改名・`301_` のクエスト・`327_` の交流など）。
  仲間にできない人物は `modnpc.is_unhireable(id)` で飛ばせるが、対応していない MOD もある。
  名前を本物と重複させない（`120_` が改名の対象にする）、ゲームに残るコンテナへ id を渡す MOD と併用しない、で避ける
- `unload` はフックを解除する前に MOD の NPC を取り除く（§3.10）。
  共通フックだけ消えると次の保存でセーブに書き込まれる。
  取り除くとレジストリは空になるので、読み直さずに注入し直したときは `spawn` がこの周回の記録から組む（宣言時の初期値に戻さない）

`npc_id` に `modnpc.ANY`（`"*"`）を渡すと、誰と話していても効くレイヤーになる。
`notes` は「相手を複製して `profile` に足し、引数を差し替える」手順を共通フックにまとめた API で、`301_` / `311_` / `317_` / `321_` / `326_` / `403_` の6本が使う（§3.3.21）。
この手順を MOD ごとに持つと、外側のラッパーから複製の複製ができ、繋ぐ順が適用順でしか決まらない。
順は `priority` で決まる（小さいほど先。同じなら id 指定 → `ANY` → 積んだ順）。
同じ文章が2本から来たら1つにまとめる。
足すのは会話の5関数（`NOTES_SITES`）で、要約や雇用のプロンプトには足さない。
足す関数はレイヤーごとに `sites=` で変えられる（`321_` は第一声だけ）。
6本の順は、自分でフックしていたときの重なりを `NOTES_PRIORITY`（−6〜−1）で保っている。
`notes` でレイヤーを積む MOD は、先に `modnpc.install(ctx, write=write)` を呼ぶ（共通フックを設置する MOD がほかに無い構成でも効くように）。

フックは `fn(info)` の形で、`info` は `{"site", "app", "npc_id", "character", "args", "owner"}`。
戻り値に意味があるのは2つだけで、`detail` は `True` で本体へ通し、`image` は `False` で本体を止める。
フックの例外は捕捉する（1本の MOD の失敗で共通フックを止めない）。
捕捉したことはログに残る。

> 実機で通っているのは、保存に漏れないこと・会話の一巡（開始→第一声→終了→要約、記憶の蓄積）・
> レイヤーの内容がプロンプトまで届くこと（VERIFICATION.md §3.59）。
> 「会話する」の一覧にも並ぶ（`place()` が `.location` に実行時の `Facility` を設定する。
> 一覧はそこを見て組まれる。GAME.md §2.23）。置かずに話しかけさせるなら
> `process_choice(ConversationStartManager(app, id), 名前)` を MOD が出す。
> 名簿を外さずに差し替えるのは、保存が別スレッドで名簿を走査する間に
> ゲーム自身の id の参照が落ちたため（同じ実機で `KeyError` 2件）。
> 戦闘はここでは何も引き受けていない（パーティ加入は、雇える人物のほかは共通フックが拒否する）。
> ゲームの住人は会話の直前の詳細生成（`generate_npc_detail`）で HP・スキル・立ち絵が埋まるので
> 会話から挑んでも落ちない。実測で落ちたのは `make_npc` で作った詳細生成前の NPC
> （開発中の MOD が作った容疑者。VERIFICATION_LOG.md §2.40 / §2.42）で、ゲームの住人が落ちた記録は無い。
> MOD の NPC も既定で同じ経路を通す（`level_of_detail` を 1 で組み、生データのコピーを置く。
> 会話の直前の入口は `ensure_npc_detail_generated` ではなく `generate_npc_detail` で、
> LLM の答えを `save_data_dict['npcs'][id]` へ書く。コピーが無いと `KeyError` で会話のスレッドが死ぬ。
> 実機。コピーを置いた後は `skills` / HP / 立ち絵が埋まり、`level_of_detail` が 2 に上がって
> 会話も保存も通った）。埋まった後に何が入るかは `on["detail_done"]` で受け取れる。
> レイヤーが `on["detail"]` で False を返せば止まる（そのときは挑まれると落ちる）。
> 詳細生成を経た人物は戦闘にも入れる（実機。倒れると `config['is_dead']` が立って
> 一覧から外れる。ゲームの住人と同じ。生死を残すかは MOD の記録で決め、記録しなければ組み直しで生き返る）。

> この節は §3.2.3 の表（コピーが2本出たら共通部品へ移す）の例外で、ローダへ置いたときはコピーが1本だった
> （`330_real_estate` の `storage.make_holder`）。
> 「セーブに残さない」を守っているのは保存の直前の共通フック1箇所だけで、
> そこを MOD ごとに持つと、コピーした本数だけ漏れる箇所が増える。
> `330_` の管理人も `331_` の主人もここを使い、
> `make_holder` は管理人が居ないときに保管庫の画面の右側へ立てる予備としてだけ残っている。

### 5.8 `instantale_modloader.modfacility`

MOD だけが持つ施設。
`modnpc`（§5.7）の施設版で、考え方は同じ。
街に建てて、記録はローダが `state\modfacility\<世界×主人公>.json` に持ち（周回のキー。§5.4）、世界を読み直すたびに建て直す。
MOD を外せば街は元に戻る（建物も、そこへ繋がる道も残らない）。

```python
from instantale_modloader import modfacility

def apply(ctx):
    modfacility.install(ctx, write=write)       # 共通フック。何本の MOD が呼んでも1つ

    fid = modfacility.register("330_my_mod", key="inn1",   # mod:330_my_mod:inn1
                               fields={"name": "灯火亭", "facility_type": "inn",
                                       "tier": "basic"},
                               choices=[{"key": "stay", "label": "滞在する",
                                         "on": start_stay}],
                               on={"world": on_world})
    modfacility.spawn(app, fid, area_id)        # その土地の入口に建てる
```

NPC と施設では、隠す側と肩代わりする側が逆になる。

| | `modnpc` | `modfacility` |
|---|---|---|
| 保存が走査するコンテナ | `world.characters` と `npcs` の生データ | 走査しない。保存は `save_data_dict['areas']` から書き、実行時の `node.facilities` を見ない |
| だから保存で | 名簿を `_RosterView` に差し替える | 実体は隠さなくてよい |
| ゲームが実行時の追加を見るか | 見る（会話の一覧に並ぶ） | 道は見ない（移動の一覧に出ない）。中の選択肢は種類が既知なら出す（`inn` で実機。`location` は何も出ない） |
| だから MOD が出すもの | 入口だけ | 道と、ゲームが出さないぶんの選択肢・出口（画像はゲームが名前で描く） |

ゲームは移動の一覧を生データから組み直すので、実行時に足した `connections` を読まない（`330_real_estate` が実機で確認。GAME.md §2.7）。
肩代わりはこのモジュールが持つ。
宣言するのは中の選択肢だけで、出口・道・残骸の掃除・本文が流れている間の延期とやり直し・差し込んだ後の再描画は共通フックの側にある。
足してよい画面かの判定は `can_add_here` の1か所。
中の選択肢も道も背景も、足す前にここを通る。
足す側それぞれに条件を書くと、同じ取りこぼしが足す側ごとに起きる（部屋選び、会話の最中と会話相手の一覧。道には判定が1つも無かった）。
MOD は自分の進行中のフラグ（宿泊中・滞在中）で画面を判断しない。
ゲームは場面を終える処理の中で施設の画面を組み直し、その時点では MOD のフラグがまだ立っているので足されず、終えた後に組み直しは来ない（`331_` の宿屋で起きた）。
場面の終わり（`PHASE_END_TARGETS`）はこのモジュールがもう一度足し直し、ゲームが画像を替える4つの関数（`BG_OTHER_TARGETS` を含む）はどれも「描いた記録」を消す。
その建物の画像がもう見えていれば描かない（`shows_building`。`location_image` のフォルダ名が `<施設名>` か
`<施設名> - room(<等級>)`）。ロードは保存した画像をそのまま出すので、到着の画像を重ねると2枚続けて読まれる（宿泊の後のロードで起きた）。宿泊の等級の部屋の画像は建物の画像のうちなので、終えた後も残す。

| 足さない場合 | 見るもの |
|---|---|
| 会話・戦闘・自由入力の最中 | `game_is_busy`（`ui.BUSY_FLAGS`。`in_shopping` は入っていない）。会話中もゲームは施設の入口（`売買する`）を選択肢に残すので、画面の中身では見分けられない |
| ゲームの下位の画面 | `is_top_screen`（会話相手の一覧・部屋選び・活動）。まだ `in_conversation` ではないのでフラグでは見分けられない |

戦闘のフラグだけは残骸を疑う。
ゲームには戦闘のフラグを下ろし忘れる経路がある（`107_` の表）。
フラグを信じると建物の出口が二度と出ず、その建物から出られない（闘技場の試合から逃げた回に実機で起きた。VERIFICATION.md §3.67）。
立っているのが戦闘のフラグだけで、敵が居らず（`app.current_enemy_dict` が空。`107_` の実測の合図）、選択肢が並んでいる画面のときは、そのフラグは無かったものとして扱う（`battle_leftovers`）。
フラグそのものは下ろさない。
下ろすのはゲームの仕事で、こちらは閉じ込めないためにだけ読む。

足さなかった回は、建物の中に居るときだけログに1行残す（`note_blocked`。理由が変わるまで繰り返さない）。
「出口が出ない」は外から見ると全部同じに見えるので、どの判定で足さなかったのかを後から読めるようにしておく。

足してよいのは、施設の画面（ゲームの移動のボタンがある）・入口の種類がある画面・何も無い画面。
`in_shopping` をフラグに入れないのは、店の外を往復しているだけでも真のままで、自分の店の中で選択肢が出なくなるから。
例外は取り残されたとき（`stranded`）だけで、そこは画面を選ばずに出口を出す。
出さないとその世界はもう開けない。
ゲームが同じ入口（`宿泊する` など）を出す種類では、MOD 側が重ねないように `choices` で見分ける。

| 何を | どうなるか |
|---|---|
| id | `mod:<持ち主>:<鍵>` の文字列。`ids.claim` を通さないので `index['facility']` が進まない |
| `fields` | 生データの8項目（`FACILITY_FIELDS`。実セーブの `location` と同じ並び）で受ける初期値。記録が在ればそちらが勝つ |
| 保存 | 共通フックが生データを記録へコピーし（`snapshot_all`）、id が載るコンテナ（選択肢・自由入力。`scrub_saved_refs`）から除き、立ち位置が MOD の施設なら入口へ移してその場の選択肢と背景も一緒に置く（ロードはどちらも組み直さない。GAME.md §2.3）。保存の後に戻す |
| ロード | 実体は捨てられ、レイヤーに `on["world"]` が来て、記録から建て直す（`restore_world`）。持ち主の MOD が読み込みの中で先に建てていれば、その実体の `config` へ記録を戻す（`_bring_back_config`。戻さないと次の保存で闘技場の戦績が消える。VERIFICATION.md §3.126）。その後で立ち位置を確かめる（`repair_player_location`） |
| 選択肢 | 組み直しと押下はフックしない。連携 API `choices` の宣言型の入口（§3.3.14）に、持ち主 `loader:modfacility` で預ける（2026-10-21〜）。組み直しの前（`declared_refresh`）に生データのコピーを同期し、非表示にするゲームの選択肢を除き、連携 API の組み立て（`declared_offer`）で建物の中の選択肢・出口・道を出す |
| 押下 | 連携 API がボタンに持たせた処理を呼び、レイヤーのハンドラへ渡す（`act`）。押した後は手が空いてから連携 API に組み直させる（`repaint_when_idle`） |
| 文言 | 組み直しのたびにレイヤーの今の文言で作り直す。売上の額のように押した後に変わる文言のため（実機） |
| 前の版の残骸 | マークで覚えていた版がセーブに書き込んだ自前のボタンは、連携 API が `our_labels`（建物の名前とレイヤーの文言）で外す |
| `maintain_buttons` / `press` | 外から呼ぶ関数として残してある。`maintain_buttons` はいまの一覧に建物の選択肢をその場で組み直し、足したら手が空いてから連携 API に組み直して描画させる（挿しただけだと画面の添字が古いまま残り、押した添字が別のボタンを指す）。連携 API が組むので MOD が呼ぶ必要は無い |

ゲームは立ち位置に書く id を途中で切ることがある。
`mod:331_…:3-1` の中で保存したら `player_data["location"]` が `'mod'` だけになっていた（実機。同じセーブの `game_variables` には切れていない id も在ったので、切るのは立ち位置の書き手だけ）。
そのまま書かれると次のロードで建物を引けず、入口へ飛ばされる。
`keep_inside` の建物は保存の間に覚えておく（`hide` の `saved_inside`）。
v1.24.1 までは書き出しの直前に `keep_saved_location` がコピーの側で id を戻していた。
今は建物の id をファイルに書かないので（下の「建物の中の立ち位置はセーブに書かない」）、覚えた id は控えの側に入る。

入口へ移すものは立ち位置・選択肢・背景の3つで1組。
セーブには「いま見えている画像」も書き込まれる（`game_variables["location_image"]`）ので、立ち位置と選択肢だけ入口のものに替えると、ロードが建物の画像で始まる（`331_` の実機。入口に戻ったのに店の画像のままだった）。
画像は施設の名前で置かれているので、いまの画像と同じ並びで名前だけ入れ替える（`picture_beside`）。
無ければ空にするしかないが、空にするのは最後の手段にする。
ロードは書き込まれた画像をそのまま出すだけで（GAME.md §2.3）、空のときに描き直すかは測っていない。
描き直さないなら、前の画面の画像のままロードが始まる（立っている場所とは別の画像になる）。
ロードの救済（`repair_player_location`）も、入口へ直すときは同じ入れ替えで画像を置く。

揃っているかは書き出しの直前で最後に確かめる（`keep_saved_background`）。
書き込まれる画像のフォルダ名が立ち位置の施設名と違えば、その場所の画像に差し替えて書く。
経路ごとに直すと同じ形で再発するので（9回起きた）、取りこぼしを拾う最終チェックを1つだけ置いてある。
直さないのは3つで、画像が空・立ち位置が引けない・その場所の画像がまだ世界に無い（描かない・生成をリクエストしない）。
宿の部屋（`<施設名> - room(<等級>)`）は揃っている扱い。
手元の7セーブで空回しして、正しい5つには触らず、食い違う2つも画像が無いので触らないことを確かめてある。

中のまま保存するときの画像は、書き出しの最終チェックが揃える（`keep_saved_background`）。
ゲームは MOD の施設に入っても `location_image` を更新しない（GAME.md §2.3）。
何もしないと繋ぎ先の区画の画像が書き込まれ、中に立ったまま再開したのに別の場所の画像で始まる（`331_` の道場で実セーブ）。
最終チェックは `keep_saved_location` がコピーに立ち位置を戻した後で走るので、この場合も拾える。
建物の画像がまだ世界に無ければ触らない（空にすると、書き込まれている画像より悪くなる）。
見えている画像（`location_image`）は触らない。
`location_image` は画面の背景そのもので、保存のあいだだけ建物の画像へ差し替えると、保存のたびに背景が切り替わって戻る（`330_` の滞在で1回に3度。実機 2026-09-25）。
入口へ移して保存する側（`safe_save_location`）は今も保存のあいだ画像を差し替えている。
同じ切り替わりが出るなら、そちらも最終チェックへ移す。

立ち位置に残った id は、その世界を二度と開けなくする。
ゲームのロードは、引けなかった施設に `'facilityが見つからない'` という文字列を入れてから
`.name` を読む（`instantale.py:1493`）。
建て直されない建物の中で保存されるとそうなる。
既定（`LIFT_LOCATION`）は常に入口へ移して保存する。
建て直しがゲームの立ち位置の引き当てより先に走るなら中のまま保存してよいが、その順序は実機で確かめていないので、確かめるまで安全側にしてある。

##### 建物の中の立ち位置はセーブに書かない

中に立ったまま保存する建物（`keep_inside`）でも、セーブのファイルには建物の id を書かない。
ローダは起動のたびに入れるものなので、建物の中で終えた後にローダを入れずに起動すると、上の理由で読み込みが落ちる（VERIFICATION.md §3.163）。
外した側にはフックが無いので、読み込みでは避けられない。
実行中の `app` の値は触らず、書き出しの直前（`scripts.save_codec:write_obfuscated_json_file`）に、渡された辞書の写しを「入口に立って何もしていない形」にする（`strip_place_from`）。

| セーブの項目 | 書く値 |
|---|---|
| `player_data["location"]` | そのノードの入口の id |
| `game_variables["buttons"]` | 入口の移動の選択肢（`move_choices`。MOD の建物への道は入れない）。組めなければ「やめる」 |
| `function_dict_correspond_to_input` | `FreeInputStart` |
| `in_conversation` / `in_action_in_conversation` / `in_shopping` / `in_battle` / `in_colosseum_battle` / `in_boss_battle` | `False` |
| `current_conversation_history` / `current_enemy_data` | 空 |
| `location_image` | 入口の画像（在れば） |

元の値は、書いた後の立ち位置・項目と経過日数から作った印（`place_stamp`）と一緒に `state\modfacility\<周回の鍵>.place` に控える（`keep_place`）。
読み込みでは、建て直しの後、印がセーブと合い、建物が街に在れば、控えをセーブの辞書へ戻す（`put_place_back`）。
ゲームはその後にここから立ち位置と選択肢を組むので、MOD を入れたままなら建物の中の同じ画面で始まる。

- 印が合わないセーブ（MOD なしで遊んで保存し直した）には戻さない
- 建物が街に無ければ戻さない（その持ち主の MOD だけを外した）。入口から始まる
- 戦闘の旗と敵のデータも外す。入口に立ったまま闘技場の試合を戦い切ると、ゲームの試合の締めが立っている施設から試合の進みを引けずに止まり、敵のデータだけ残すと次の戦闘の敵の一覧に試合の相手が混ざる（どちらも実機）
- 仲間の居場所（`npcs` の `current_location`）は書き換えない。ゲームは読み込みで仲間を主人公の居る施設に置き直す（実機）
- 会話の続き（§5.7）とは外す順と戻す順が決まっている（`_savecopy`）

`register` の引数:

| | 効く場所 |
|---|---|
| `fields` | 生データの初期値（`name` / `description` / `facility_type` / `tier` / `owner` / `config`） |
| `choices` | 建物の中の選択肢。`[{"key", "label", "on", "replaces"}, ...]` か、その時点で組む `fn(info)`。`replaces` に spec のクラス名を書くと、`hide` で非表示にしたその選択肢が居た場所に出る |
| `exit_label` | 出口の文言（省くと `出る`）。引数なしで文字列を返す関数も渡せ、出すたびに呼んで引き直す（訳す文言は関数で渡す。§5.17） |
| `keep_inside` | 中に立ったまま保存してよいか。`True` か `fn(info) -> bool`（省くと入口へ移す） |
| `hub` | 繋ぎ先。`"entrance"`（既定）か `"ward"`（入口の下の区画の1つ。どれかは建物の id で決まる） |
| `plain` | 真なら、中に立っている間だけ生データのコピーを `save_data_dict` と `world_dict` の `areas[..].nodes[..].facilities[id]` に置く（`sync_plain`）。ゲームが施設 id で生データを引く経路（闘技場の `ColosseumMatchStart.method`、売買。GAME.md §2.28）のため |
| `hide` | その建物では出さないゲームの選択肢。spec のクラス名の並びか `fn(info)`（`drop_hidden_choices`） |
| `on` | `world` / `save` / `enter` / `leave` / `choices` |

繋ぐ先は、プレイヤーが立っているノードの中から選ぶ。
1つの土地が同じ形のノードを2つ以上持つことがある（実機。街Xは入口・区画・役場・宿を1組ずつ持つノードを2つ持っていた）。
ノードどうしは繋がっていないので、土地の先頭のノードから繋ぎ先を選ぶと、プレイヤーの居ない側に建って、どこからも入れない。
`hub_of(area, app)` は `node_here`（名指しのノード → プレイヤーが立っている施設のノード）で絞ってから探し、絞れないときだけ土地ぜんぶを見る。
区画（`hub="ward"`）も、その入口と同じノードの中から選ぶ。

行けないノードに建っている建物は、次に再適用するときプレイヤーの居るノードへ移す（実体をコピーに取ってから壊し、そのノードの入口に建て直す。`misplaced`）。
動かさないのは2つ。
居場所が読めないとき（読めないことを理由に壊さない）と、その建物の中に立っているとき（足元を崩さない）。

`hide` は、ゲームが自動で出す選択肢を非表示にする引数。
ゲームは施設の種類や主から選択肢を組むので、その建物では成り立たないものが混じることがある。
`330_real_estate` の家がそれで、主を置いた時点でゲームが `会話する` を出すが、その管理人は会話の一覧に出さない人なので（`place(listed=False)`。§5.7）誰も並ばない。
除くのは spec のクラス名が一致したものだけで、文言では見ない（GAME.md §2.2）。
非表示にするのは連携 API の組み直しの前（`declared_refresh`）で、自前のボタンは連携 API がその前に外しているので巻き込まない。
非表示にするかどうかは建物ごとの話なのでレイヤーが持ち、判定は他の選択肢と同じ1か所を通る（`can_add_here`）。
非表示にしたものはゲームの一覧から除く（その建物では成り立たない選択肢なので、セーブにも残さない）。

非表示にしたものの代わりを同じ場所に出すなら、その選択肢に `replaces` を書く。
`331_facility_investment` の自分の宿がそれで、ゲームの `宿泊する` を非表示にして `無料で泊まる` をその位置に出す（並びが動かないほうが押し間違えない）。
`replaces` の無い選択肢は `at` に足す。

`at` はゲームが後ろに置く選択肢の手前（`TAIL_CLASSES` = 移動 `MovePhaseManager` と会話 `DisplayTalkChoice`）。
ゲームの施設は 操作 → `出る` → `会話する` の順に組まれる（`232_probe_facility_choices` で実測。GAME.md §2.2）ので、MOD の建物も同じ並びになる。
MOD の建物にはゲームの `出る` が無いため、この対処が無いと `無料で泊まる` / `会話する` / `売上を受け取る` / `出る` のように会話が真ん中に挟まる（実機）。
対処した後を宿・店・闘技場・自宅の4種類で確かめた（VERIFICATION.md §3.63 #7d）。
場所は連携 API の置き場所 `choices.at(n)`（ゲームのボタンの n 番目の手前）で渡し、組み直しのたびに作り直すので、前の組み直しの並びは残らない。
マークで位置を覚える形だと、先の再描画で後ろに足したボタンが、次の再描画で非表示にするものが現れても後ろに残る（実機。宿泊を終えた直後の自分の宿で `会話する` → `無料で泊まる` の順）。
非表示にしたものが移動のボタンの直前に居たとき（`slot == at`）も同じ場所に出す。

`plain` のコピーは `config` を実体と同じ辞書にする。
ゲームがどちらへ書いても（闘技場は `current_phase` / `enemy_data` を書く）
1つに集まり、保存時の記録に載って建て直しで戻る。
記録は JSON にできる形に揃える（`_json_copy`。int のキーは str、JSON にできない値は捨てて `not jsonable, dropped:` に場所と型を1度だけ書く）。
項目ごと捨てると、実機の闘技場のように試合の後の `config` が全部消える。
保存の間はコピーを外さず、コピーを載せた `facilities` を `_RosterView`（反復では隠し、id では引ける）に差し替えて後で戻す（`hide` / `restore`。`veil_plain`）。
保存は別スレッドで走り、その間もゲームは施設 id で生データを引くので、外すと `KeyError` になる（`modnpc` の名簿と同じ問題）。
世界を読み直すときは `forget` の前に外れる。
そのうえで `scripts.save_codec:write_obfuscated_json_file` をフックし、書き出す辞書に `mod:` の施設が残っていれば
辞書のコピーの側から除いて書く（元の辞書は触らない。除いたら `WARN` を残す。普段は何も除かない）。
`world_data.json` に書き込まれると、同じ世界の別のキャラクタにまで乗る（`318_` の初版で起きた。GAME.md §2.9.1）。
そのため、コピーを置く建物は要るものだけにする（`331_` は闘技場だけ。宿屋は実体で足りた）。

会話や部屋選びの最中でも中のまま。
ゲームは会話の途中を保存して再開できるので、居た場所に戻すのが正しい（`331_` の実機）。
再開できなかった原因は、`modnpc` が会話の相手の痕跡を消していたことだった（§5.7）。

`keep_inside` を真にしてよいのは、その建物がロードで必ず建て直るときだけ。
壊す予定が立っている間だけ偽を返す関数にすると、「中に居るあいだは壊さず、外に出てから壊す」という作りとも噛み合う。

背景は MOD が描かず、生成のリクエストもしない。
建物へ入る移動でゲームが `change_background_image_to_current_location` を自分で呼び、施設の名前で画像を引いて（`worlds\<世界>\backgrounds\<施設名>\image.png`）、無ければ生成して保存する。
実行時の施設でも通る（`331_` の店と宿で画像ができた）。
ロードは保存した画像をそのまま出し、宿泊はゲームが等級の部屋の画像に替える。
通らないのは `..._from_location_id` の側で、こちらは `self.app` で必ず落ちる本体の不具合。
MOD の施設の id で来たら名前で引く経路へ回し、落ちたら例外を捕捉して先へ通す（画像が変わらないだけ）。
MOD が持つ処理はこの2つだけ。

> 描く側にもリクエストする側にも処理を持つと、ゲーム自身の描画と重なる
> （2回読み込み・店の画像のまま入口へ・闘技場で何も出ない・
> 宿泊後に出ない・等級の部屋のまま・ロードで2枚・こちらからリクエストした1枚が移動の描画と重なって2枚）。

**ハンドル**（`modfacility.get(app, id)` → `Fac`）。
読み書きとも実体へそのまま通し、建っていなければレイヤーの `fields` と記録を読む。

```python
place = modfacility.get(app, fid)
place.name = "灯火亭（改装）"        # 次の保存で保存データへコピーされる
place.tier                          # 生データの8項目が同名のプロパティ
place.config_set("stock_tier", 2)   # config の中の1キーだけ
```

> `modnpc` とは別の共通フックになる。
> フレームワークどうしは順序を約束しないので、
> 建てた施設に ModNPC を置くなら MOD の側が `on["world"]` で置くこと
> （`modnpc` の自動の置き直しは、施設が先に建っている保証を持たない）。

> 実機で分かったのは「ノードが2つある街」（上。`330_` の家がどこからも入れなかった）。
> 移す側も実機で通った（ロード直後に記録の場所へ建て直し → 行けないノードと分かって壊し →
> プレイヤーの側へ建て直し。`330_` の家と `331_` の道場が同じ4行で移り、二重にはならなかった）。
> 文字列の施設 id の中でセーブ → ロードして選択肢が戻ること、
> 保存後のセーブに `mod:` の施設が残らないことも、`330_` の通し手順で通った（VERIFICATION.md §3.62）。
> 整数で建てる形は `330_real_estate` が版19 まで実機で通していたので、問題が出たときの代替手段はそちら。
> オフラインは `tools\tests\test_modfacility.py`（何を見ているかはその docstring）。
>
> 使っているのは `330_real_estate`（版20〜）と `331_facility_investment`（版1〜）。
> `331_` は `modnpc` と組で使う（建てた施設に主人を置く。置くのは MOD の側）。

### 5.9 `instantale_modloader.prices`（アイテムの値段）

値段を書くのはローダだけ。
MOD は「いくらにするか」だけを答える。

```python
from instantale_modloader import prices

def apply(ctx):
    prices.install(ctx, write)                   # 共通フック。何本の MOD が呼んでも1つ

    # 式を置く側（`129_balance_item_price`）。1枚だけ勝つ
    prices.declare_base(owner, base_for, on_sight=True, write=note)
    #   base_for(item) -> {prices.BUY: 額, prices.SELL: 額, "axis": 記録用} か None

    # 補正を登録する側（`405_regional_economy`）。登録順にいくつでも登録できる
    prices.adjust(owner, regional_for, temporary=True, write=write)
    #   regional_for(item, key, price) -> 新しい額 か None（触らない）
    #   note=fn を足すと、額の内訳に出す見出しと理由になる。note(item, key) -> (見出し, 理由)

    # 額の内訳を読む側（売買の画面を作る MOD）
    prices.breakdown(item, prices.BUY)
    #   -> {"base": 補正の前の額, "steps": [{"owner", "label", "detail", "before", "after"}, …], "price": 今の額, "haggled": 値切った額か}
```

| 決まり | 理由 |
|---|---|
| フックするのは共通フックだけ（対象は `prices.item_gate()["targets"]`。v1.20.0 で13） | 書く時点が地点ごとに `orig` の前後で混ざる。MOD が別々にフックすると相手は必ず半分負ける（§3.3.1） |
| 式（`declare_base`）は1つだけ勝ち、補正（`adjust`）は全部乗る | 値段は1つに決まるが、乗せたい事情は複数ある |
| 補正は覚えず、毎回組み直す | 最終額はいつでも式から組める。「前回書いた額」を覚えないので二重掛けが起きない |
| `temporary` の補正は保存の直前に外れる | その土地でだけ効く倍率をセーブへ書き込まない。外すのも組み直すだけ |
| 既にあるキーだけを、変わったときだけ書く | キーを新設すると「店でもないのに売価が付いた品」ができ、セーブの形も変わる |
| 品のキーは `items.attr_key`（§3.3.40 の「品の属性の鍵」）で探し、式・補正・値切りの固定には原文の `prices.BUY` / `prices.SELL` を渡す | 英語の世界の品のキーは `Buy Price` / `Sell Price`。補正を書く MOD は `key == prices.BUY` の比較のままで、どの言語の品にも効く |
| 式が組めなかった品はゲームの額が軸 | そういう品にも補正は乗ってよい。軸は初めて見たときに記録する（まだ誰も書いていない） |
| 壊れた式・壊れた補正は飛ばして残りを通す | 相手の不具合で値段の処理全体を止めない（`safe=True` と同じ考え方） |
| 補正の答えが変わったら `prices.refresh()` | 共通フックはゲームが値段に触った地点でしか動かない。街が変わった・検品が済んだ側から呼ぶ |
| 店で値切った額は固定し、式も補正も掛けない | ゲームは値切りの額を品の `買価` / `売価` へ直に書き、同じ処理の中で保存する。組み直すとその場で消える（VERIFICATION.md §3.121） |
| 売買で持ち主が替わった品は、その場で組み直す | ゲームは `buy_item` / `sell_item` の中で新しい持ち主のキーの額を付け、値段の地点を通らない。組み直さないと、売った品を同じ画面でゲームの額で買い戻せる（VERIFICATION.md §3.121） |
| 内訳（`breakdown`）には額を動かした補正だけが、通した順に入る。`note` の無い補正は持ち主の名前が見出しになる | 読むだけで、品の額は書き換えない。値切りで固定した額は補正を通さないので `steps` は空 |
| 片付けは `durations.forget(owner)` | 期間・ゲームの額・アイテムの値段がまとめて外れる |

値切りの固定は共通フックが自分で持ち、MOD は何もしなくてよい。

- `ShoppingNegotiateManager.execute` の前に、売買の画面の相手・主人公・レジストリの品の額を記録する。
  中でゲームが書き換えた額（共通フックが最後に書いた額とも違うもの）を固定する。
  中の保存が組み直す前に固定するため、判定は `_apply_one` の先頭でも行う
- 固定は、品がその額を持っている間だけ効く。
  額が動いたら（売買でキーが替わった・ゲームが付け直した）外す。
  MOD なしのゲームと同じく、効くのは持ち主が変わるまで
- 固定した額は `state\prices\<世界×主人公>.json` の `haggled`（品の id → キー・額・持ち主・日）に保存する。
  世界を組み立てる前（`loads.WORLD` の before）に読み、ロードで作られる品にも適用する。
  売買の画面を開いたとき、その相手がもう持っていない品の分を捨てる（上限 200 件）
- 読む関数は `prices.haggled(item)`（`{鍵: 額}` か空。鍵は原文の `prices.BUY` / `prices.SELL`）

> 使っているのは `129_balance_item_price`（式）と、補正の `336_` / `338_` / `341_` / `346_` / `349_` / `405_` / `411_`（どれも `note` つき）。
> 経緯は §3.3.1 の引用と VERIFICATION.md §3.19.1。

### 5.10 `instantale_modloader.sounds`（曲）

```python
from instantale_modloader import sounds

root = sounds.game_root(("Assets", "sounds", "musics", "battle"))   # ゲーム本体のフォルダ。無ければ None
sounds.is_battle_track(src)     # `/musics/battle/` 配下か。区切りと大文字小文字は問わない
sounds.coerce_weight(value)     # 重みを 0 以上の数に。読めない値は 0、True は 100
sounds.audible(sound)           # その Sound が今鳴っているか（チャンネルの数で見る）
sounds.EXTENSIONS / sounds.MUSIC_SUBDIR / sounds.BATTLE_DIR_MARK
```

`game_root` はカレント → 実行ファイルの隣 → `sys.prefix` の順に、`subdir` が在る場所を探す。
リコンではカレントがゲーム本体のフォルダだった。

使う MOD は `104_` / `106_` / `322_` / `324_`。
曲の一覧の作り方（`list_tracks`）は置いていない。
`322_` はフォルダ直下だけ、`324_` は再帰で `battle/` を除き、名前が同じだけで仕様が違う。
設定画面（`tool.py`）はローダを import できないことがあるので、あちらの `EXTENSIONS` は各自で持つ。

### 5.11 `instantale_modloader.imagegen`（画像生成の方式）

```python
from instantale_modloader import imagegen

@imagegen.wrap_creature(ctx, "generate_character_image", safe=True)   # 選ばれた方式の同じ関数をラップする
def generated(orig, *args, **kwargs): ...

imagegen.backend()                         # config.json の sd_backend.name。読めなければ None
imagegen.quality("portrait")                # config.json の画質（portrait / enemy / background）。読めなければ None。呼ぶたびに読む
imagegen.creature_targets("pixel_art_process")   # フックする対象（`モジュール:関数`）の一覧
imagegen.creature_module()                 # 読み込まれている方の image_generation_creature。無ければ None
imagegen.FAMILIES / imagegen.CREATURE_FORMAT
imagegen.methods(種類) / imagegen.drawing_method(描き方) / imagegen.method_now()   # 描き方の連携 API（§3.3.24）

imagegen.background_module()               # 読み込まれている方の image_generation_background。無ければ None
imagegen.take_turns(ctx)                   # apply() の中。ゲームと MOD の描画を1枚ずつにする
imagegen.draw_background(world_name, area_name, location_name)   # 裏のスレッドの中。場所の絵を1枚描いてパスを返す。描けなければ None
```

人物・敵・モンスターの画像を描くモジュールは方式ごとに別のパッケージに居て、ゲームは選ばれた1つだけを import する（GAME.md §2.33）。
パッケージ名は方式の名前から組み立てられない（`sdcpp_*` は下線が消え、`diffusers_openvino` は残る）ので表で持つ。
MOD は関数の名前だけを渡し、方式は意識しない。

方式が読めない・知らない方式なら4つともフックする（入っていない方式は保留のまま待つだけ）。
`required` を渡さなければ、方式が分かっているときだけ必須になる（その方式に関数が無ければ通知する）。
方式を切り替えるとゲームは再起動するので、方式を読むのは注入のときの1回で足りる。

`draw_background` は、ゲームが場所の絵を描くのと同じ手順（GAME.md §2.35「画像の前置き」）を MOD の都合で呼ぶ。
ゲームが描くのは主人公がその場所に着いたときなので、行く前に見せたい MOD が使う。
置き場所もゲームと同じで、着いたときにはその絵が使われ、描く枚数は増えない。

| 決まり | 理由 |
|---|---|
| 裏のスレッドで呼ぶ | 生成 AI への依頼1回と描画1回で10秒ほどかかる（2026-12-10 の実機で 8.6〜10.0 秒。cuda） |
| 使う MOD は `apply()` の中で `take_turns(ctx)` を呼ぶ | 描く部品（モデルと GPU）は1つなので、裏で描いている間にゲームが次の絵を描き始めると重なる。背景1つと人物・敵4つの入口で順番を待たせる |
| 順番を待っている間に同じ場所の絵が描けたら、描かずにその戻り値を返す。待つ前に描けていた分は使い回さない | 描いている最中に依頼を受けてその場所へ着いても、2回描かない。「画像の再生成」は、人物の絵を待った後でも描き直す |
| `draw_background` は、順番を持ってから絵のファイルを見て、在れば描かずにそのパスを返す。プロンプトを作る前と後の2回見る | もう在る絵のために生成 AI へ頼まない。順番の錠は描画だけを守り、プロンプト作りは錠の外。その間にゲームが着いて描いた絵を上書きしない。逆に、ゲームがプロンプトを作っている間に裏の描画が終わったときは、ゲームがもう1回描く |
| 描いている途中のファイルを絵として読まない | 書きかけを読むことがある。呼んだ側が戻り値を待つ |
| 生成 AI と画像生成の例外はそのまま投げる | 描けなかったときにどう見せるかは MOD が決める |

人物の画像のフックを使う MOD は `131_` / `138_` / `335_` / `408_`、場所の絵を描く MOD は `931_`。
検査は `test_imagegen.py`。
`230_` の probe と `343_` の設定画面は方式の名前のほかに画質の項目も読むので、`config.json` を自分で読む。

### 5.12 `instantale_modloader.stalls`（作業スレッドが死んだときの待機）

MOD が呼ぶ API は無い。
ローダが boot の終わり（MOD の適用の後）に自分で取り付ける。

ゲームの作業スレッドが例外で死ぬと、ゲームは `__main__.report_crash` で記録を書くだけで、画面は「…」のまま操作が返らない。
行動1つ（`execute`）の中の `KeyError` でも、LLM の送信スレッドの 400 でも同じ（GAME.md §2.12「送信と待ち」）。
ここでは `report_crash` をフックし、スレッドの死を本文の欄に出して待機を終える。

| 死んだスレッド（名前の括弧の中） | すること |
|---|---|
| `send_request_on_id` / `send_request_with_no_structure_on_id` | 「LLM への依頼が失敗した（頼みの名前）: 誤り」を出す。待っている `send_request` を起こす（下） |
| `execute` / `generate_npc_detail_and_ready` | 「処理が途中で止まった: 例外（経由した MOD）」を出し、待機中ならゲームの `scripts.functions.finish_button_load(app)` を呼ぶ。送信の失敗の続きで死んだときは「この行動は中断した」「選択肢を戻した」 |
| `generate_world` / `check_violation_thread`（世界作成の画面） | 世界作成の画面の文の欄（`update_world_generate_check_label_text`）に「世界の生成を中断した（頼みの名前）: 誤り」か「世界の生成が途中で止まった: 例外（経由した MOD）」と「「生成する」を押し直せる。」を出し、画面自身の `finish_button_load()` を呼ぶ |
| それ以外（画像の生成など） | 「裏の処理が止まった: …」を出すだけ |

- 本文の欄の文は、どの行も `［MOD ローダ］` で始める（ゲームの文と見分けるため）。
  同じ文は5秒のあいだ続けて出さない
- 世界作成の画面が出ているあいだ（画面の切り替えの `current` がその画面の名前）は、送信の失敗も含めてその画面の文の欄に出す。
  あの画面には本文の欄が無く、`add_text` は `AttributeError`（`to_save_texts`）で落ちる。
  文の欄は上書きなので、待機を終えるときは画面の `finish_button_load` を先に呼び、文は後に書く
- 画面の `finish_button_load` が戻すのは「生成する」だけで、「戻る」・自由施設の切り替え・文の欄には触らない（2026-10-11 に表に出ていない画面で読んだ）
- 経由した MOD は、トレースバックに載った `mods\` / `local\` のフォルダのうち、いちばん内側のもの
- ボタンが生きている（`is_button_enabled` が真）ときは待機の終わりを呼ばない
- 状態は途中まで書き換わったまま返る。
  それでも理由が見えて操作が返るほうを採った（2026-10-08）

送信スレッドが死んだときの起こし方:

1. 落ちたスレッドのトレースバックに載る `send_request_on_id` の変数から、送信の本体（`send_request_on_id_main_body`）の関数を引く。
   変数に居るのは `backoff` のラッパーで、元の本体はそのクロージャの `target` の中
2. 本体のクロージャの `response_from_llm` のセルに失敗のマーク（`stalls.FailedResponse`）を書く。
   セルが空のとき、破棄したリクエスト（`abandoned` か、番号が今のリクエストでない）でないとき、ラップした呼び出しが待っているときに限る
3. 待っている側はマークを受けて返る途中で、マークを添字で引いて `TypeError` になる。
   送信の関数（`llm.MANAGER_SEND_TARGETS` の4つの部品の `send_request*`）のラッパー（このモジュールが適用する）が、失敗を受けた呼び出しのこの例外と、マークそのものが返ったときを `stalls.LLMRequestFailed` に置き換えて送出する。
   メインスレッドでは送出しない（ゲームごと落ちる）。
   どの呼び出しが失敗を受けたかは、リクエストの名前で突き合わせる（呼んだ側のスレッドは送信スレッドから引けない）。
   同じ名前のリクエストが2本以上待っていたら、どれの送信が死んだか分からないので、まだマークの無い全部に失敗の要約を付ける。
   付いた要約が読まれるのは、その呼び出しが例外で抜けたときだけ（答えを受けて抜ければ読まれない）。
   新しい1本にだけ付けると、死んだのが古い方のとき、マークの付いた新しい方の送信が後で死んだときに「待っている呼び出しが無い」となり、待ちが残る
4. 呼んだ側（`execute`）がそこで死に、上の表のとおり待機が終わる。
   `llm.ask` から呼んだ MOD のリクエストなら、`ask` が例外を捕捉して None を返す

もう1つ、送信モジュールの `should_give_up` をフックし、4xx（408 / 409 / 429 を除く）は同じ送信スレッドの3回目（`CLIENT_ERROR_TRIES`）で諦めさせる。
ゲームは `max_tries=32` で、400 でも約30回再送する。
送信モジュールは最初のリクエストまで読み込まれないので、別名のラッパーがリクエストのたびに読み込まれたものを見て、世代ごとに1回適用する。
5xx・タイムアウト・接続エラーは今までどおりゲームの回数で再送する。

OFF にするには `settings/loader.json` を `{"stall_guard": false}` にする（§3.2.5。次の注入から）。
検証は VERIFICATION.md §3.92、検査は `tools/tests/test_stalls.py`。

### 5.13 `instantale_modloader.drift`（ゲームの更新の監視）

MOD が呼ぶ API は無い。
ローダが boot の終わり（MOD の適用の後）に自分で開始する。

ゲームの更新で MOD が気づかれずに効かなくなる経路のうち、起動時のレジストリ（§3.7 の unresolved。対象の名前が見つからない）に出ないものを拾う。
どれも名前は残っている。

| 監視 | いつ | 何を見るか | 見つけたら |
|---|---|---|---|
| 更新されたこと | 起動のたび | recon が書いた前の版からの変化（`changes.json`）があるか。版の見分けには exe のハッシュも入る（GAME.md §1.1） | 出すだけ。引数の変化が0件でも出す（中身だけの更新は下の3つのどれにも当たらないことが多い）。`REPORT_DAYS`（7日）の間 |
| ラッパーの外れ | `AUDIT_SECONDS`（5秒）ごと | この世代で適用したラッパー（`patch.placements()`）が、対象の今の値のチェーンに残っているか。ゲームのラッパーは `__wrapped__` とクロージャのセルもたどる（中に残っていれば効いている） | 2回続けて同じ値で外れていたら、記録した適用方法で付け直す（`patch.reapply`。対象ごとに `HEAL_LIMIT` 回まで）。1回目は記録するだけ（差し替えの途中をフックしないため） |
| 引数の変化・対象の消失 | 起動のたび | recon が書いた前の版からの関数の変化（`recon_history/current/changes.json`。GAME.md §1.1）のうち、MOD がフックした対象 | 出すだけ。recon が版の変化を見つけてから `REPORT_DAYS`（7日）の間。自分でフックした MOD（`mods`）と、連携 API の共通フックに前後の処理を預けた MOD（`gates`。§3.7.2）の両方を載せる |
| 書き換えの空振り | リクエストのたび数え、`FLUSH_SECONDS`（60秒）ごとに比べる | `llm.wrap_outgoing` の書き換えが当たった数を、MOD とリクエストの種類（クラウドは `manager_name`、ローカルは `*`）ごと・版ごとに `recon_history/drift/rewrites.json` へ | 前の版で3回以上当たり、前の版の割合で5回以上当たる見込みなのに、今の版で1回も当たらなければ出す |

- 出す先は `modloader.log` の `drift:` の行と `status.json` の `drift`（`update` / `lost` / `signatures` / `rewrites`）。
  GUI は、デバッグモードのときだけ、警告の欄に更新されたこと（前の版と見つけた日）と件数を出す（作る側が確かめるためのもので、普段の遊びでは出さない）
- 期限のある2つ（更新されたこと・引数の変化）は、`update` と `signatures` の各項目に期限の日時 `until`（見つけた日時 + `REPORT_DAYS`。`report_until`）を載せる。
  GUI は「… まで表示」として添える。
  ローダが期限を見るのは注入のときだけなので、注入し直さないまま期限を過ぎた行は GUI が除く。
  `until` の無い status.json（これを入れる前のローダが書いたもの）は、`update.detected_at` から同じ関数で補う
- ラッパーの記録は `patch.wrap` / `patch.patch` が残す。
  キーは（対象, MOD, フックのモジュール, フックの名前）で、同じキーで再適用すると置き換わる。
  `watch_aliases` のラップし直し（§5.3）も同じキーで見るので、監視と二重にならない
- ゲーム側の事実（版のキー `recon.build_key`、前の版からの関数の変化）は recon が持ち、ここは MOD との突き合わせだけをする（GAME.md §1.1 の役割の表）
- 書き換えの空振りが出るのは、この仕組みを入れてから2つ目の版から（前の版の数が要る）。
  引数の変化は、recon の履歴に前の版の zip があれば初めから出る
- 前の版には、今のキーの先頭に `<その鍵>|` として含まれるキーを選ばない。
  版のキーに要素を足すと（同梱の llama-server、次に exe のハッシュ）、同じ版が別の版として記録される。
  これと比べると、遊んだ内容の違いだけで空振りを出す（main_026 で 132_ のローカルの `*` が 518 回中 6 回 → 459 回中 0 回になり、GUI に出た）
- `unload`（§3.10）はフックを解除する前に監視を止める（解除したラッパーを付け直さない）

初回の実行（2026-10-15、ローカル）で見つけたローダ自身の不具合2件は VERIFICATION.md §3.100。

OFF にするには `settings/loader.json` を `{"drift_watch": false}`、付け直しだけ OFF にするなら `{"drift_heal": false}`（次の注入から）。
検査は `tools/tests/test_drift.py`（版をまたいだ比較は `tools/tests/test_recon_archive.py`）。

### 5.14 `instantale_modloader.title_version`（タイトル画面の版の1行）

MOD が呼ぶ API は無い。
ローダが boot の終わり（MOD の適用の後）に自分で取り付ける。

タイトル画面の右上に `modloader vX.Y.Z` を1行出す（README §1.4 の確かめ方）。
注入で入るローダはゲームの見た目を何も変えないので、この1行が注入の成否の目印になる。
置き方は `ui.on_title_screen` / `ui.corner_label`（§5.1.3）で、同じ隅の `136_` のモデルの行より縁に近い（`order` 0）。

- 設定と入切は持たない。
  切ると README の確かめ方が成り立たないため
- v1.21.0 までは `126_ui_title_version` という MOD だった。
  旧フォルダ・順序ファイルの行・`settings/mod_settings.json` の値は、GUI の起動・更新の展開・watcher の起動で `drop_renamed` が外す（`ABSORBED_MODS`）。
  更新の zip は古いフォルダを消さないので、外さないと MOD としても当たり、同じ1行を2つのフックが置き直す

検査は `tools/tests/test_title_version.py`。

### 5.15 `instantale_modloader.npcs`（人物の読み方）

NPC の作り方（`make_npc` ほか。GAME.md §2.23）・好感度の読み書き（`affinity_value` / `affinity_of` / `set_affinity`。GAME.md §2.25）・LLM に書かせた項目の均し方（`clean_*`）は §3.2.3 の表のとおり。
ここには人物の状態を読む関数を置く。

```python
from instantale_modloader import npcs

npcs.is_dead(character)                     # 死んでいるか。読めなければ False
npcs.player_row(holder)                     # relationship["player"] の欄（辞書そのもの）。無ければ None
npcs.life_log(app, character)               # 人生の記録の辞書（{"460日前-416日前": 文, …}）。読めなければ {}
npcs.life_log_text(app, character, limit=None)   # 同じ記録をプロンプトに載せる文に。読めなければ空文字
npcs.LIFE_LOG_MODULE                        # 記録を組むゲームの関数の在り処（scripts.llm.context_manager）
npcs.add_life_record(app, character, text, mark="〈労働の記録〉")   # 人生の記録に1行足す（1.24.0）。足したら True
```

| 関数 | 決まり |
|---|---|
| `is_dead` | ゲームの人物は `config['is_dead']`（GAME.md §2.22）、modnpc の人物（`modnpc.Npc`。§5.7）は属性 `is_dead` で、両方を見る。セーブの素データの辞書は項目 `config` を読む。None・読めないときは False。`frames.attr` の番人の文字列と関数の属性は印とみなさない。人物が引けないことを死とみなすかは呼ぶ側が決める |
| `player_row` | 実行時の Character（属性 `relationship`）でもセーブの素データの辞書（項目 `relationship`）でも読む。返すのは欄そのもので写しではないので、書き換えると人物の欄が変わる。欄が無いときに作りはしない（作ると `affinity_text` などが欠けた欄になる）。前の名前 `_player_row` も同じ関数を指す |
| `life_log` | ゲーム自身の `get_life_log_text(app, character)` を呼ぶ。戻り値は名前に反して辞書（GAME.md §2.25）。辞書でない・関数が引けない・投げたら `{}`。例外は記録しない（プロンプトを組む途中で毎回呼ばれるため） |
| `life_log_text` | 同じ戻り値を `str()` にする（辞書なら Python の辞書の表記のまま）。空なら空文字。`limit` 字を超えたら `limit` 字で切って「…」を付ける（None は切らない） |
| `add_life_record` | `character.life_log` に、ゲームが書く記録と同じ形 `{"day_start", "day_end", "summarized_count": 0, "content": 印 + 文 + 改行}` を1件足す。`start` / `end` を省けば今日（`ui.game_day`）。`text` は世界の言語（`i18n.context().world`）で書く（ゲームはこの記録を訳さずに LLM へ渡す）。`mark`（頭の印）も世界の言語の形を渡す（ゲームの訳の表は印を文全体の正規表現の行にしか持たず、印だけでは引けないので訳さない）。人物が記録を持たない・今日が読めない・文が空なら足さず False |

`is_dead` は、`config` だけを見て modnpc の人物の死を見落とす写しの代わりに使う。
`player_row` は、`relationship` を属性と項目の両方で引いて `"player"` を取り出していた形の代わりに使う。
`life_log` / `life_log_text` は、`sys.modules` からゲームの関数を引いて `try` で囲んでいた形の代わりに使う。
`add_life_record` は、`349_` / `350_` / `351_` が同じ辞書の形を写して `life_log` へ直に足していた形の代わりに使う。

検査は `tools/tests/test_parts_misc.py`。

### 5.16 `instantale_modloader.saves`（ディスクのセーブと世界の骨格）

ゲームの外（`tool.py`・`tools\`）からも中からも引ける読み方（§3.2.3 の「両方で要るもの」）。
置き場・難読化の解き方・世界の一覧（`data_dir` / `decode` / `read_save` / `list_worlds` / `world_names`）は §3.2.3 の表のとおり。

```python
from instantale_modloader import saves

saves.save_path(world)          # saves\<world>\savedata.json のパス
saves.read_save(world)          # その中身の辞書。読めなければ None
saves.world_data_path(world)    # worlds\<world>\world_data.json のパス（save_path と対）
saves.read_world(world)         # 世界の骨格（app.world_dict の元）の辞書。読めなければ None（read_save と対）
```

`world` は `saves\` / `worlds\` の下のフォルダ名で、世界名とは限らない（外部のツールで世界名を書き換えると食い違う。対応は `world_names()`）。
`base` を省くとゲームのデータの置き場（`data_dir()`）を使う。
`world_data_path` はパスを組むだけで、ファイルを見ない。
`read_world` は、開けないとき、素の JSON でも XOR を解いても読めないとき、辞書でないときに、例外にせず None を返す（`read_save` と同じ）。
画面を組む途中で1つの世界が読めないだけで、一覧ごと出なくなるのを避ける。
読むたびにディスクから読む。
読み直しを省く控え（更新時刻を鍵にするなど）は呼ぶ側が持つ。
MOD が `worlds` のパスを各自で組んで `saves.decode` していた形の代わりに使う。
骨格は読むだけにする（MOD は `world_data.json` を書かない。§6.4）。

検査は `tools/tests/test_parts_misc.py`。

### 5.17 `instantale_modloader.i18n`（MOD の文の訳）

ゲームは日本語の文を原文として持ち、画面に出す所で `scripts.languages:tr` に通して訳す（GAME.md §2.29）。
MOD も同じ形にする。
ソースには日本語の原文を書き、出す所で翻訳関数 `t` に通す。
訳は MOD のフォルダの `lang/<言語コード>.json` に置く。

```python
from instantale_modloader import i18n

t = i18n.translator(__file__)        # モジュールの先頭で1回。副モジュールでも同じ書き方

t("宿に泊まった。")                                  # 今の言語の訳
t("{name}は{days}日働いた。", name=name, days=days)  # 埋める前の形で引いてから埋める
t.pick({"ja": "回復", "en": "recovery"})             # 言語ごとの辞書を同じ順で引く
t.lang()                                             # i18n.locale() と同じ
t.languages()                                        # この MOD が訳の表を持つ言語（原文の言語は入らない）
i18n.locale()                                        # ゲームの言語コード（ja / en / zh-Hant / ru …）

KINDS = {"food": i18n.mark("食べ物")}                # 定数に置く原文には mark で印を付け、
label = t(KINDS["food"])                             # 使う所で t() に通す

t("素材", _ctx="札")                                 # 同じ原文に場所で別の訳を付ける（文脈つきのキー）
TAG = i18n.mark("素材", _ctx="札")                   # 印にも同じ文脈を付け、使う所でも t(TAG, _ctx="札")
i18n.game("攻撃力")                                  # ゲームの訳の表（scripts.languages:tr）で引く
i18n.game_forms("売買する")                          # 照合用。原文とゲームの訳の全部（下の「ゲームの字を照合する」）
i18n.game_patterns(STAY_PATTERN)                     # ゲームの正規表現の、原文と今の言語の形

with i18n.override("en"):                            # テストと道具用。その間だけ locale() が en
    ...
```

`lang/en.json` は日本語の原文から訳への平らな辞書（UTF-8）。

```json
{
  "宿に泊まった。": "Stayed at the inn.",
  "{name}は{days}日働いた。": "{name} worked {days} days."
}
```

| 決まり | 中身 |
|---|---|
| キー | 日本語の原文そのもの（`"source_lang"` を書いた MOD はその言語の原文。下の「原文が日本語でない MOD」）。ID は振らない。原文を書き換えたらキーも変わるので、訳を付け直す（抽出の道具が古いキーを知らせる） |
| 文脈つきのキー | `t(原文, _ctx="札")` のキーは `原文 + "\n#" + 文脈`（JSON では `"素材\n#札"`）。組み立ては `i18n.context_key`。`_ctx` は予約のキーワードで、埋め込みの値にはしない。`mark(原文, _ctx=…)` も同じキーで拾われる |
| 引く順 | 今の言語 → `en` → 日本語の原文。空文字列の訳は訳が無いものとして飛ばす。`ja` では表を引かない（文脈も見ない）。文脈つきの呼び出しは、今の言語の文脈つき → 文脈なし → `en` の文脈つき → 文脈なし → 原文 |
| 埋め込み | `t(原文, 名前=値)` は訳を引いてから `frames.safe_format`（§5.2）で埋める。知らない名前は `{name}` のまま残り、壊れた書式でも投げない。値を渡さなければ書式に触らない。原文（`pick` は辞書）は位置専用の引数なので、埋め所の名前に `text`・`choices` を使ってよい。予約の名前は `_ctx` と `_lang` で、埋め所には使えない（抽出の道具が問題に数える） |
| 引く言語の名指し | `t(原文, _lang=言語コード)` と `t.pick(辞書, _lang=…)` は、今の言語の代わりにその言語で引く（引く順はその言語 → `en` → 原文）。ゲームのプロンプトに足す文は、画面の言語ではなくそのプロンプトの言語（§5.18 の `p.lang`）で引く |
| 空文字列の値 | `t.pick` は空文字列を無い値として飛ばす。`_empty=True` なら空文字列も値として受ける（`{"ja": "", "en": " "}` のようなつなぎの表。1.24.0） |
| 文字列でない値 | そのまま返す（None や数を渡しても落ちない） |
| 言語 | 呼ぶたびに読む（設定画面で途中から変わる）。決める順は `override` → `scripts.languages.language` → 環境変数 `IML_LANG`（`ja` / `en` / `zh-Hant` …。空なら無視）→ `ja`。`IML_LANG` を見るのは `scripts.languages` が無いとき（ゲームの外の道具）だけで、ゲームの中で言語が読めなければ `ja`。`ui.language()` は `en` 以外を `ja` に丸める関数で、戻り値はそのまま保ってある（`override` も `IML_LANG` も見ない） |
| 表の読み込み | 言語ごとに初めて引いたときに1回だけ。同じ MOD のフォルダの翻訳関数は同じ表を使う。無い表・読めない表でも原文で動く。直した表は次の注入から読まれる |
| MOD のフォルダ | 渡した `__file__` から上へたどって `mod.json` のあるフォルダ。ローダのパッケージの中から呼ぶとローダの `lang/`（`runtime/instantale_modloader/lang/`） |
| `pick` | `{"ja": …, "en": …}` の辞書を今の言語 → `en` → `ja` の順で引く。None と空文字列は飛ばす。文字列でない値（組など）も返す。値を渡すと、引いた文字列に埋める |
| `mark` | 何もせず引数を返す。モジュール定数の表に置いた原文を抽出の道具に拾わせるための印。訳すのは使う所の `t(定数)` |
| `game` | `i18n.game(文)` はゲームの `scripts.languages:tr` に通した文を返す。品の属性の鍵などゲームが訳す語を、ゲームの画面と同じ訳で出す口。モジュールや関数が無い・投げた・文字列でない答えなら元の文。抜けは記録せず、抽出の道具も拾わない |
| `override` | `with i18n.override("en"):` の間だけ `locale()` が `en` を返す（テストと道具用）。入れ子にでき、抜けると戻る。プロセス全体に効く。`None` なら替えない。表の控えは捨てない |

`translator` が `ctx` でなく `__file__` を取るのは、`ctx.mod_dir` が `apply()` の間しか使えず（§3.1.3）、副モジュールのモジュール定数やフックの中から引けないため。
ローダは MOD をファイルのパスから読む（`importlib.util.spec_from_file_location`）ので、入口にも、`from . import` で読む副モジュールにも `__file__` が入る。
`tools/tests` の読み込み方も同じ。

ローダ自身の画面の文（家と施設の画面・宿の部屋のボタンと断りの一言・戦闘の効果の行・止まった処理の知らせなど）も、モジュールごとに `t = i18n.translator(__file__)` を置いて `runtime/instantale_modloader/lang/en.json` を引く。
`battle_effects` の `LABELS` / `TARGET_LABELS` / `ON_HIT`（`{"ja": …, "en": …}` の形で MOD が読む）は、原文とこの表から組んだ写しで、形と値は前のまま。
今の言語で引くには `battle_effects.label_text(kind)` と `battle_effects.value_text(kind, amount, target=None)` を使う（表に無い言語は英語）。
登録した時点の文字列で固定される口（`hudicons.add` の `label`、`modfacility.register` の `exit_label`）には、訳す文を関数で渡す（出すたびに引き直す）。

訳の抜けは `out/i18n_missing.log` に書く（行の形は `ctx.logger` と同じ `[時刻] 本文`）。

| 行 | いつ |
|---|---|
| `missing <MOD> <言語> "<原文>"` | その言語の表は在るのに、キーが無いか訳が空。(MOD, 言語, 原文) ごとに1回 |
| `no-table <MOD> <言語>` | その言語の表が無い。MOD と言語ごとに1回。キーごとには書かない |
| `unreadable-table (<理由>) <MOD> <言語>` | 表が JSON として読めない・辞書でない。MOD と言語ごとに1回 |

今の言語の表に無くて `en` で引けたキーも、今の言語の `missing` として書く。
文脈つきの呼び出しは、文脈なしのキーで引けたら書かず、どちらも無いときに文脈つきのキーで書く。
記録の覚えは注入の間だけ持つ（ログの世代送りと同じ区切り。§1.5）。
書けなくても翻訳は止めない。

#### 言語の文脈（`i18n.context()`）

ゲームの言語は1つの値ではない。
画面はロシア語でもプロンプトの部品は英語、という食い違いがある（GAME.md §2.12.3）。
ローダは言語を4つに分けて返す。

```python
lang = i18n.context()
lang.screen    # 画面の言語（locale()）。ja / en / zh-Hant / ru …
lang.module    # ゲームが今使うプロンプトの部品の言語。ja / en / zh-Hant（ru は en）
lang.output    # LLM に書かせる言語。画面の言語と同じ（ru なら ru）
lang.world     # 今の世界の言語（app.world_dict["language"]）。世界がまだ無ければ画面の言語
i18n.prompt_module_language("ru")    # "en"
```

| 使う所 | 言語 |
|---|---|
| 画面に出す MOD の文 | `screen`（`t()` の既定） |
| ゲームのプロンプトに足す文・探す目印 | そのプロンプトの言語（窓口の `p.lang`。§5.18）。窓口の外では `module`（`llm.prompt_language()`） |
| 答えの言語の指示 | `output`（`llm.output_language()`。`add_language_rule` の既定） |
| セーブに書く語 | `world` |

| 決まり | 理由 |
|---|---|
| 画面の言語 → 部品の言語は `PROMPT_MODULE_LANGUAGES` の1か所。表に無い言語は `en` | ru は言語別の部品を持たず english の部品を使った（GAME.md §2.12.3）。ほかの言語は測っていない |
| `world` は世界の辞書の値。測った範囲（ja・en）では画面の言語といつも同じ | 世界は言語ごとに分かれ、別の表示言語では読み込めない。決め方を世界に揃えておく |
| 呼ぶたびに読む。`override()` は4つ全部に効く | 設定画面で途中から変わる |

#### 原文が日本語でない MOD（`"source_lang"`）

英語などで文を書く MOD は、`mod.json` に原文の言語コードを書く。

```json
{"entry": "my_mod.py", "api": 1, "source_lang": "en",
 "name": {"en": "My mod", "ja": "私の MOD"}}
```

```python
t = i18n.translator(__file__)
t("Stayed at the inn.")              # 英語表示では原文のまま。日本語表示では lang/ja.json を引く
```

| 決まり | 中身 |
|---|---|
| 原文 | ソースには `source_lang` の言語で書き、出す所で `t()` に通す。表のキーはその言語の原文 |
| 引く順 | 今の言語が原文の言語なら表を引かない。ほかは今の言語 → `en` → 原文で、原文が `en` なら `en` の表へは落とさない（今の言語 → 原文） |
| 日本語の表 | `lang/ja.json`。作るのは `python tools/i18n_extract.py --lang ja --init <MOD>` |
| 原文の言語の表 | 作らない。置いても引かず、`i18n_extract.py --check` と `check_mods.py` が使われない表として問題に数える |
| 書かない・空 | `ja`（今までの MOD と同じ）。文字列でない値も `ja` として動き、`check_mods.py` が問題に数える |
| 引き方 | `i18n.source_lang(__file__)` か、翻訳関数の `t.source`。`mod.json` は初めて引いたときに1回だけ読む |
| `pick` | 原文の言語によらず、今の言語 → `en` → `ja` |
| `mod.json` の名前と説明 | 今までどおり `{"en": …, "ja": …}`。`ja` が無ければ日本語の画面にも `en` が出る |
| 自分で組むプロンプト | 英語で書いたら `llm.add_language_rule(message, source="en")`（§5.3「出力の言語の指示」） |
| ゲームのプロンプトの照合 | ゲームはプロンプトのモジュールを言語ごとに持つ（§5.3）。英語の目印だけを書いた MOD は英語表示でだけ当たる。`llm.for_language({"en": …})` は日本語表示で None を返すので、目印が無い言語では何もしない形にできる |

ローダと道具（`tools`）の原文は日本語のまま。

#### ゲームの字を照合する（`game_forms` / `game_translations` / `game_patterns`）

ゲームが画面・会話ログ・セーブに書く字（ボタンの字・施設の `choices` の鍵・`<行動: …>` の記法・関係の語・人生の記録の文）は、ゲームの訳の表を通るので、英語の世界では英語で書かれる（`売買する` は `Trade`、`<行動: 話しかける>` は `<Action: Talk>`、`初対面` は `Stranger`）。
日本語の原文だけで照合すると英語の世界で外れるので、照合はゲームの訳の表から引いた形の全部で行う。
書くときは今までどおり `i18n.game(原文)`。

```python
i18n.game_translations("<行動: 話しかける>")
# {"ja": "<行動: 話しかける>", "en": "<Action: Talk>", "zh-Hant": "<行動: 交談>", "ru": ...}
i18n.game_forms("売買する")        # ("売買する", "Trade", "Торговать", "買賣")
label in i18n.game_forms("会話を終了する")
ui.choice_key(facility.choices, "売買する")      # 辞書に在る鍵（§5.1.3）

for regex in i18n.game_patterns(r"(\d+)ヵ月泊まることにした。"):
    found = regex.search(line)       # 日本語の文にも You decided to stay for 3 months. にも合う
for regex in i18n.game_shapes("報酬として{}Gを貰った。"):
    found = regex.search(line)       # 英語表示の You received 150G as a reward. に合う
```

| 名前 | 中身 |
|---|---|
| `game_translations(text)` | 言語コード → ゲームの文の辞書。原文は `ja` の鍵で必ず入る。完全一致の表（`translate_dict`）に原文が在ればその行の全部、無ければ正規表現の表（`pattern_dict`）で原文の全体に合う最初の行の置き換えを全言語ぶん埋めたもの。ゲームの言語の文は `game(text)`（`tr` の答え）が原文と違えばそれで上書きする（`tr` を包む MOD の書き換えも入る）。表に無い言語は入らない。文字列でなければ空の辞書 |
| `game_forms(text)` | 原文 → ゲームの言語の文 → 表のほかの言語の文を重なりなく並べたタプル。文字列でなければ空のタプル |
| `game_patterns(pattern)` | 正規表現の表の原文 `pattern` と同じ字を渡すと、原文の正規表現と、ゲームの言語の置き換えの文から作った正規表現のタプル。表に無い原文・日本語表示・その言語の置き換えが無い・作れないときは原文のもの1つ。表に無く正規表現として読めない原文は `re.error`。コンパイル済みの正規表現も受ける |
| `game_shapes(template, sample="4096", fill=r"\d[\d,]*")` | 日本語の文型 `template` の `{}` に見本 `sample` を埋めて `game()` に通し、答えの中の見本を `fill` に替えた正規表現のタプル。ゲームが組み立てた文を `tr` で訳していて、表の正規表現の行が分からない文（闘技場の報酬の文。`233_`・`334_`）に使う。`tr` を包む MOD の書き換え（通貨の呼び名など）も入る。`{}` の無い文型はゲームの言語の文そのもの。日本語表示・訳されない・`{}` があるのに答えに見本が残らない・文字列でないときは空のタプルで、原文の形は呼ぶ側が照らす |
| `squash(text)` | 空白を全部落とした文（記法の照合用。`<Action: Talk>` と `<Action:Talk>` を同じに見る） |
| `action_text(body, lang=None)` | 会話の記録の行動の記法 `<行動: 本文>` を言語 `lang` の頭で組む（英語は `<Action: `）。`lang` を省けば世界の言語。頭はゲームの訳の表の `<行動: 話しかける>` の行から取り、頭の無い言語は英語の頭。本文の訳は MOD が持つ |
| `action_body(text)` | どれかの言語の行動の記法なら中身、違えば None（空白の違いは見ない） |
| `action_heads()` / `ACTION_HEADS` | 言語コード → 記法の頭。表が読めないときは `ACTION_HEADS`（2026-12 のゲームの表から写した ja・en・zh-Hant・ru） |

`game_patterns` の訳の形の作り方。
置き換えの文（`You decided to stay for \1 months.`）の地の字はそのまま合わせ、`\1` などの参照は原文のその組の中身（`\d+`）を名前つきの組 `(?P<g1>…)` にする。
組の名前 `g1`・`g2` …は原文の番号に当たる。
訳で組の順が入れ替わる行（被ダメージの文・仲間が倒れた文など。英語で `\2 … \1` の形が5行ある）は、番号で読むと原文と食い違うので名前で読む（`match.group("g1")`）。
同じ組を2回参照する行の2回目は `(?P=g1)`、原文の入れ子の組は捕まえない組にして番号をずらさない。

| 決まり | 理由 |
|---|---|
| 引く言語はゲームの言語（`scripts.languages.language`）。`override()` は効かない（`game` と同じ） | 照合する相手はゲームが書いた字 |
| `game_translations` は表に無い言語を日本語や英語で埋めない | 埋めると、英語の世界の照合に日本語の形が混ざるのを見分けられない |
| 正規表現の表は原文の全体に合う行だけを使う | ゲームの `tr` は先頭から部分一致で置き換えるので、短い行が長い文の一部に当たる（`<行動: Xを購入した。>` が `Purchased <行動: X.>` になる）。照合の口ではその崩れを再現しない |
| 表から引いた分は控える（`reset()` で捨てる）。`tr` の答えは控えない（`game_shapes` は毎回 `tr` に通し、答えの文ごとに正規表現を控える） | `tr` を包む MOD の設定は途中で変わる |

`text_filters`（§3.3.31）に届く訓練の文は、訳の後の英語だった（`332_` で測った）。
ほかの文は測っていない（購入の行は訳の後の文がもう一度 `tr` に渡っていた）。
照合を `text_filters` に置く MOD は、`game_forms` / `game_patterns` で両方の形を受けておく。

#### 表を作る・揃える（`tools/i18n_extract.py`）

ソースを ast で読み、翻訳関数の呼び出しの第1引数の文字列リテラルと `i18n.mark("…")` の引数（素のファイルの `mark("…")` も。下の「書き方」）を集める（MOD のコードは import しない）。
拾うのは、`i18n.translator(...)` を代入した名前と、その名前を同じ MOD の別のモジュールから import した名前（`from .text import t`）、import したモジュール越しの呼び出し（`from . import text` → `text.t("…")`）。

```powershell
python tools/i18n_extract.py --init 409_fix_crafted_item_type   # 表の無い MOD に lang/en.json を作る
python tools/i18n_extract.py                    # 表の在る MOD に、足りないキーを "" で足す
python tools/i18n_extract.py --prune            # ソースから消えたキーを表から消す
python tools/i18n_extract.py --check            # 書き換えずに食い違いを出す。あれば終了コード 1
python tools/i18n_extract.py --lang zh-Hant 409_fix_crafted_item_type   # 別の言語の表・その MOD だけ
python tools/i18n_extract.py --lang ja --init my_mod                   # 原文が英語の MOD に日本語の表を作る
```

- 並びは原文の出現順（ファイルの相対パス順、その中は行順）。
  既存の訳は保ち、ソースに無いキーは `--prune` を付けるまで末尾に残して知らせる
- 表を新しく作るのは `--init` のときだけ。
  翻訳関数の呼び出しが1つも無い MOD には作らない
- 原文の言語（`"source_lang"`。無ければ `ja`）の表は作らない。
  在れば使われない表として問題に数える
- 書き出しは UTF-8。
  改行は既存のファイルに合わせる。
  読めない表・平らでない表・同じキーが2回ある表は書き換えない
- ローダ自身の文は MOD 名の代わりに `instantale_modloader` を渡す
- 道具の画面（`tools` の直下の .py）の文は `tools` を渡す。
  表は `tools/lang/en.json`。
  `tests`・`drive` の下は見ない
- `_ctx="…"` のある呼び出しと印は文脈つきのキーを足す。
  文脈なしのキーは、文脈なしの呼び出しがあるときだけ足す。
  文脈つきのキーの埋め所は原文の側で数える

表で引けない呼び方は、ファイルと行と理由を出して問題に数える。

| 問題 | 形 |
|---|---|
| 埋めた後・つないだ後の文 | 第1引数が f-string・`"…".format(...)`・`"…" % 値`・文字列リテラルを含む `+` の連結。原文を固定して値はキーワードで渡すか、部品ごとに `t()` に通してからつなぐ |
| 印の無い定数 | 第1引数の名前（`X`）・同じ MOD のモジュール越しの属性（`rules.X`）・別のモジュールから import した名前が、モジュール直下の印の無い日本語の文字列リテラルに解決できる。辞書・組・リストの定数を引く形（`t(NAMES[key])`・`NAMES.get(key)`）は、中（辞書は値の側）の日本語の文字列が1つでも印なしなら |
| 埋め所とキーワードの食い違い | 原文（リテラルか、印の付いた定数）の `{…}` の名前の集合と、呼び出しのキーワードの集合が違う。`**kw` を渡す呼び出しと、キーワードが1つも無い呼び出し（後で別に埋める形）は見ない |
| 位置で埋める | 原文に `{}`・`{0}` がある。`{name}` の形にしてキーワードで渡す |
| 文脈 | `_ctx` が文字列リテラルでない。印の文脈と使う所の `_ctx` が違う |
| 予約の名前 | 原文の埋め所が `{_ctx}`（翻訳関数が文脈として取り去るので埋められない） |

ローカル変数・引数・内包表記の変数・関数の戻り値・`self.X` のように、モジュール直下の代入に解決できない名前は見ない。

`tools/check_mods.py`（§2.3）は `lang/*.json` のある MOD とローダについて同じ判定をする。

- JSON として読める
- 平らな str → str
- ソースに無いキーが無い
- ソースのキーが抜けていない
- 空の訳が無い
- 原文と訳で埋め所（`{name}`）の集合が同じ
- 上の表の呼び方が無い

空の訳も問題に数えるので、`i18n_extract.py` で足したキーは訳を書くまで赤になる。

#### 道具の画面の言語（`tools/gui.py`・`tools/modtool.py`）

道具の画面はゲームの外で動くので、`IML_LANG` で言語を受ける。
決めるのは `modtool.use_game_language(mod_dir="", root="")` の1か所で、`gui.py` と `world_settings_main` が起動の最初に呼ぶ。
決める順は「`IML_LANG` → ゲームの `config.json`（`saves.data_dir()` の下）の `ui_setting.language` → `ja`」。
`config.json` は API 鍵も持つので、`ui_setting.language` のほかは読み出さず、出力にも記録にも書かない。
決めた値は `IML_LANG` に入るので、`gui.py` から開いた MOD の設定画面（別プロセス）も同じ言語で開く。
表の無い言語は、上の引く順のまま `en` の表へ落ちる。

`gui.py` は、メニューの「言語 / Language」で選んだ言語をこの順の間に挟む（`gui.decide_language`）。
順は「`IML_LANG` → `settings/gui.json` の `language` → ゲームの表示言語 → `ja`」。
`language` は `game`（既定。ゲームに合わせる）・`ja`・`en` のどれかで、知らない値は `game` に読む。
選び直すと `gui.json` に書き、`IML_LANG` を抜いた環境でウィンドウを開き直す（組んだ画面の字を後から差し替える口が無いため）。
注入などの処理の途中は選び直しを受け付けない。
メニューの見出しは訳さず、言語の名前もその言語の字で出す。
読めない言語の画面になっても戻る口を見つけられるように。
`gui.py` を通さずに開いた道具（`world_settings_main` ほか）は `gui.json` を見ず、ゲームの表示言語で出る。

| 口 | 中身 |
|---|---|
| `modtool.t(原文, **値)` | 土台と `gui.py` の文を `tools/lang/<言語>.json` で引く。ローダが引けなければ原文を埋めて返す |
| `modtool.text_of(辞書, fallback="")` | `mod.json` の `{"ja", "en"}`（名前・説明・道具の題）を画面の言語 → `en` → `ja` の順で引く |
| `modtool.label_lang()` | 宣言の表示名を引く言語。日本語の画面なら `ja`、ほかは `en`。`config.full_label` などの `lang` に渡す |
| `modtool.default_text(文, 既定)` | 引数の文が既定の原文と同じときだけ訳す。道具が渡した文は渡したまま出す |
| `config.coerce(..., shown=True)` | 理由の文を画面の言語で返す。既定の `shown=False` は原文のまま（ログ用） |
| `modtool.shown_default(宣言, 値, mod_dir)` | 文字列の設定の値が既定値と同じなら、既定値を MOD の表で画面の言語に引く。ほかは値のまま |
| `modtool.stored_default(宣言, 欄の字, mod_dir)` | `shown_default` の逆。欄の字が既定値の訳と同じなら既定値（原文）を返す |

文字列の設定の既定値は、欄と「既定:」に MOD の表の訳で出し、保存は原文のまま行う。
既定値のままなら、MOD はゲームの言語の文を出す。日本語の既定値を英語の画面に出すと、ゲームに出る文と食い違うため。
`gui.SettingsDialog` と `modtool.Form`（`mod_dir` を渡したとき。`SettingsWindow.form` と `build_world_settings_window` は渡す）がこの形で、`Form` を使わずに文字列の欄を組む `tool.py` は上の2つを自分で呼ぶ。
表に訳の無い既定値（プロンプトに入る文など）は原文のまま出る。

MOD の `tool.py` で訳すときの書き方は `modtool.py` の docstring（「画面の言語」）。
英語の画面では、日本語に合わせた決め打ちの幅（ボタンの字数・列の幅）が足りないことがあるので、字の幅から決める。

#### 書き方

- 設定の既定値の文は、値が既定の原文と同じときだけ `t()` で引く。
  設定の定数そのものを `i18n.mark(...)` にしない（リテラルでなくなり、既定値の検査から外れる）。
  原文は別の定数に `mark` で置く
- データと画面を兼ねる値（セーブ・控え・品の属性の鍵に書く値）は、`mark` を付けて原文のまま持ち、画面に出す所でだけ `t()` で引く。
  保存する値を訳さない
- LLM へ送る文、LLM の答えとの照合に使う文、人名・地名・品名・生成された文は `t()` に通さない
- 語を含む行の全角記号や単位は、テンプレートの中へ入れる（`"代金{fee}Gを支払った。"`）。
  部品をつなぐだけの記号は、記号だけのキーにできる（`i18n.mark("・")`）
- 幅を測るためだけの字は訳さない
- ローダを読まない素の Python のファイル（設定画面と共有するもの）には i18n を読ませず、訳した文を引数で渡す
- 素の Python のファイルに置く原文の印は、そのファイルの直下に `def mark(text): return text` を定義して `mark("…")` と書く。
  抽出の道具と `check_mods` は、名前が `mark` で本体が第1引数をそのまま返す1行だけ（説明の文字列は在ってよい）の関数を `i18n.mark` と同じ印として拾う。
  本体の写しに同じ字の印を二重に持たない
- ゲームが訳す語（品の属性の鍵など）を画面に出すときは、自分の表に写さず `i18n.game()` で引く
- ゲームが書いた字（ボタンの字・`choices` の鍵・記法・関係の語・人生の記録の文）と照合するときは、原文と比べずに `i18n.game_forms()` / `i18n.game_patterns()` の形の全部と比べる

検査は `tools/tests/test_i18n.py` と `tools/tests/test_i18n_extract.py`（ゲームの字の照合は `tools/tests/test_i18n_game_match.py`、道具の画面は `tools/tests/test_tools_language.py`）。
乗せ替えの見本は `409_fix_crafted_item_type`（足す鍵の綴り）、`345_date_display`（設定の既定値の文）、`351_blacksmith_overhaul`（画面の文と、品の鍵を兼ねる呼び名）。

### 5.18 `instantale_modloader.prompts`（ゲームのプロンプトを言語によらず書き換える窓口）

ゲームはプロンプトを作る関数を言語ごとに別のモジュールに持ち、同じ関数でも言語で文の書き方が違う（GAME.md §2.12.3）。
見出しは `【クエスト情報】` / `[Quest Information]`、箇条は `- 売買の提案の場合:` / `- For trade offers:` のように、日本語の目印は英語のプロンプトで当たらない。
窓口は、この違いをローダの1か所で引き受ける。
MOD はゲームの関数（頼みの名前）ごとに窓口を開き、日本語の目印で場所を指す。

```python
from instantale_modloader import i18n, prompts

t = i18n.translator(__file__)
conv = prompts.window(OWNER, ctx, "conversation_facilitator", write=write)

@conv.edit
def add_trade_rule(p):                              # 送る前に1回。p は Prompt
    p.line("- 売買の提案の場合:").after(t("  - 値段を必ず添える。", _lang=p.lang))
    p.section("【クエスト情報】").append(t("- 期限: {days}日", days=days, _lang=p.lang))
    p.rule(t("取引の提案には値段を添える。", _lang=p.lang))   # 先頭の system の末尾
    if p.has("【土地情報】"):
        ...

@conv.answer
def read(req):                                      # 答えが返った後（req.result）
    ...
```

| 名前 | 中身 |
|---|---|
| `window(owner, ctx, managers=None, *, write=None, targets=None, late=False)` | 窓口を開く。`managers` は頼みの名前1つ・名前の集まり・`fn(name) -> bool`・None（全部）。言語別のモジュールの送り口にも当たる（`llm.on_request` の上に載る。§3.3.42）。同じ持ち主・同じ `managers`・同じ `late` で開き直すと差し替える。`late=True` は後の段（下の表。1.24.0） |
| `Window.edit(func)` | デコレータ。送る前に `func(p)`。返却型を替えるなら `p.req.structure` に入れる |
| `Window.answer(func)` | デコレータ。答えが返った後に `func(req)`（`on_request` の `after`） |
| `Prompt.manager` / `.lang` / `.context` / `.req` / `.messages` | 頼みの名前、このプロンプトの本文の言語（`llm.Request.lang`。§3.3.42）、`i18n.context()`、元の `llm.Request`、今の messages の写し |
| `Prompt.site` | ログ用の送り先の名前（プロバイダ名。構造の無い送信は末尾に `_ns`。前の `wrap_outgoing` の `site` と同じ形。1.24.0） |
| `p.line(目印, *, role=None)` | 目印を含む行の `Spot`。`after(文)`（次の行に足す）・`before(文)`・`replace(文)`（行ごと替える）・`append(文)`（行の末尾に続ける）・`text`・`found` |
| `p.section(見出し, *, role=None)` | 見出しの次の行から、次の見出し（`【` か行頭の `[` + 大文字）の手前までの `Spot`。`append` / `after` は節の最後の行の次に足す |
| `p.replace(目印, 文)` | 目印の今の言語の形を `文` に替える。地図の、目印を含むだけの行の相手（行全体）では探さない（行ごと替えるなら `p.line(…).replace`） |
| `p.rule(文, *, role="system", unless=None, sep="\n", strip=True)` | 先頭の system（無ければ先頭の user）の末尾に `sep` で区切って足す |
| `p.append(文, *, role="user", last=True, unless=None, sep="\n", strip=True)` | 最後の user の末尾に足す。`strip` は足す前に本文の末尾から削る物（True は空白と改行、文字列はその字、False は削らない） |
| `p.content(i)` / `p.set(i, 文)` | `i` 件目の発言の本文 / 本文を丸ごと差し替える（目印で場所を指せない形のため） |
| `p.sub(正規表現, 置き換え, *, role=None, count=0)` | 全部の発言（`role` でその発言だけ）の本文に `re.subn` を当て、置き換えた数を返す。地図での引き直しはしないので、言語ごとの正規表現を `t.pick(表, _lang=p.lang)` で選んで渡す（1.24.0） |
| `p.each(fn, *, role=None)` | 全部の発言の本文を `fn(本文)` に通し、文字列が返れば替える。替えた数を返す。前に `llm.wrap_outgoing` で本文を1つずつ書き換えていた形の移り先（1.24.0） |
| `p.batch(fn, *, role=None)` | 空でない発言の本文を並びのまま `fn(本文の並び)` に通し、同じ長さの並びが返れば替わった発言だけを替える。替えた数を返す。本文が無ければ `fn` を呼ばない。並びでない・長さの違う戻り値は替えない。前に `llm.wrap_outgoing` で本文を頼み全体で見分けて書き換えていた形の移り先（1.24.0） |
| `p.insert(i, role, 文)` | `i` 件目の前に発言を1件差し込む（`len(p.messages)` なら末尾。1.24.0） |
| `p.find(目印)` / `p.has(目印)` | 目印の今の言語の形（無ければ None）。見落としに数えない |
| `candidates(目印, lang, manager=None, *, exact=False)` | 目印を言語 `lang` で探す文の候補（下の順）。`exact=True` なら地図の、目印を含むだけの行の相手を外す |
| `forms(目印, lang, manager=None, *, exact=False)` | `candidates` から、その言語のプロンプトで探す形だけ（日本語以外では日本語の目印を外し、ほかの形を含む長い形も外す）。窓口の外で目印を探す・数える MOD 用 |
| `function_of(頼みの名前)` / `MANAGER_FUNCTIONS` | 頼みの名前に当たる、プロンプトを作る関数の名前（`field_event_evaluator` → `quest_referee_event_evaluate_new` など。§2.9）。地図は関数の名前で引くので、窓口はこれで直してから引く |
| `misses()` | 見つからなかった目印の数 `{(持ち主, 頼み, 言語, 目印): 回数}` |

目印を今の言語の文に引き直す順。

| 順 | 出どころ | 中身 |
|---|---|---|
| 1 | 目印そのもの | 日本語のプロンプトと、`- vfx:` のような言語によらない目印 |
| 2 | 手で直した表 | `runtime/instantale_modloader/data/prompt_map_fixes.json`。`{言語: {頼みの名前か "*": {目印: 文か [文]}}}`。地図で外れる所を書く |
| 3 | プロンプトの地図 | `runtime/instantale_modloader/data/prompt_map.json`。目印を含む日本語の行の相手の行。頼みの名前の関数が先、ほかの関数が後。行全体が目印と同じ行が、目印を含むだけの行より先 |
| 4 | ゲームの訳の表 | `i18n.game_forms(目印)`。ゲームが `tr` に通してからプロンプトに入れる文（会話の選択肢の決まりの行など） |

| 決まり | 理由 |
|---|---|
| 目印が見つからなければその操作だけ何もしない。`modloader.log` に `prompts: … not found` を持ち主・頼み・言語・目印の組ごとに1回書く | ゲームの文が変わったときに頼みごと落とさない。外れた所を地図の直しに回せる |
| 行の単位で場所を決める。行の途中への差し込みは目印そのものが在る言語でだけ（`p.replace`） | 地図は行の対で持つ。訳では行の中の語順が変わるので、行の途中の位置は言語をまたいで決まらない |
| ゲームの messages の list と dict は書き換えない（写して差し替える） | `llm.edit_turn` と同じ |
| 同じ文は二度足さない（`rule` / `append`。`unless` で別の印にできる） | 1回の頼みに窓口が2度当たっても積み上がらない |
| 足す文は `t(原文, _lang=p.lang)` で引く | ru 表示ではプロンプトは英語。画面の言語で引くとロシア語の文が英語のプロンプトに入る |
| 前に `llm.wrap_outgoing` で本文を書き換えていた MOD は、`late=True` の窓口へ移す（1.24.0） | `wrap_outgoing` の層は送り口の内側で、窓口の書き換えの後に、後に登録した MOD から走っていた。`late` の段は `late` でない窓口を全部済ませた後に同じ順で呼ぶので、同じ頼みに複数の MOD が書き足したときの並びが前と同じになる |
| `late` へ移すと並びが前と同じになるのは、`wrap_outgoing` に残る MOD がすべて、移す MOD より先に適用される場合だけ。1.24.0 では一番先に適用される `130_`（通貨の語）だけを残し、`wrap_outgoing` で書き換えていたほかの MOD（`111_` の置き換えのルールを含む）を全部 `late` へ移した | `wrap_outgoing` は後に適用した MOD が先に走る。後に適用される MOD が `wrap_outgoing` に残ると、`late` へ移した MOD がそれより先に走るようになる。適用順は番号順ではない（`load_order.json`）。残る `wrap_outgoing` の書き換えは、今の頼みの言語を `llm.request_language()` で読む（§5.3） |

書き換えの段の並び（1回の送信）。

| 順 | 段 | 中の順 |
|---|---|---|
| 1 | 窓口と `llm.on_request`（`late` でない） | 登録の新しい順 |
| 2 | `late=True` の窓口と `on_request` | 登録の新しい順 |
| 3 | MOD が自分で送り口を包む形（`ctx.wrap`） | 包みの重なりの順 |
| 4 | `llm.wrap_outgoing`（送信の層。ローカルの3点・クラウドの別名） | 登録の新しい順 |

#### プロンプトの地図（`tools/prompt_map.py`）

```powershell
python tools/prompt_map.py              # settings\gui.json の game_path の exe から作って書く
python tools/prompt_map.py --exe <exe>  # exe を名指し
python tools/prompt_map.py --check      # 書いてある地図が今の exe から作った物か（違えば終了コード 1）
```

道具は exe の Nuitka の定数（GAME.md §1）から、日本語用と言語別のプロンプトのモジュールの文字列を取り出し、関数ごとに対応づける。
関数の名前はリコンの `out/recon/targets.txt` から採る（ゲームの版が上がったらリコンの後に作り直す）。
対になった文の定数を行に分け、日本語を含む行の対だけを地図に書く。
自動の対応づけは、手で書いた英語の目印で測ると 8 割前後が当たった。
地図の英語の行は、記録した英語のリクエストの本文に 96% 在った（VERIFICATION.md §3.152）。
繁体字の対応づけは目で確かめていない。
外れた所は手で直した表に書く。
道具は手で直した表を書き換えない。

---

## 6. 注意点（ルール一覧）

どれも実際に起きた不具合から作った。

### 6.1 MOD とローダの作り

| ルール | 理由 |
|---|---|
| 何度実行しても結果が変わらないように書く | 再適用（§3.4）と再注入で `apply()` は何度も走る。フックが複数発火しても壊れない形なら、フック選択が致命的でなくなる |
| 同じ規則を2箇所に実装しない | 探索・適用順は `discover()`、設定は `config.py`（§1.3） |
| 同じ発見を2箇所に書かない | 実機で確かめた事実は `ui.py` / `frames.py` と GAME.md へ。MOD には設計判断だけ（§5） |
| 順序の前提は文章ではなく `after`/`before` に書く | 文章は守られない。GUI で行を動かせば壊せる（§3.2.4） |
| GUI から触れる値は `"settings"` に宣言する | コードの定数だけだと GUI から見えず、MOD の更新で消える（§3.8） |
| `safe=True` を握り潰しの代わりに使わない | 例外はログに残るが見えなくなる。`safe hook failed` が出たら直す（§3.1.5） |
| `safe=True` のフックで、本番の後に探り用の `orig` を呼ばない | `_guard` が覚えているのは「最後に `orig` を呼んだ答え」。合成引数でゲーム側を探ると記録がその探りの答えに変わり、そこで例外を送出すると `safe=True` が元の値でもフックの値でもない値をゲームへ返す（`125_` が段階の総当たりで `orig` を約460回呼んで起きた）。探るなら `patch.unwrap()` でラッパーを外した元の関数を呼ぶ |
| `on_ready` に `force=True` を残さない | 開発中の回避手段。配ると再適用のたびに副作用が起きる（§3.6） |
| 固定の入力で計算を確かめる処理は `apply()` に置かず、`tools/tests` に置く | 純粋な計算は環境で答えが変わらないので、注入のたびに走らせても新しく分かることが無い。テストに置けば CI で毎回確かめられる。注入時に残すのは、実行時の値や設定でしか分からないもの（今の設定での換算表など）だけ（`313_`） |
| 壊れた設定ファイル・順序ファイルで MOD を全滅させない | 既定値にフォールバックして動かし、報告する |
| 直せなかったときに何が見えていたかを残す | 何も記録せずに抜ける経路を作らない。売買の生データをコピーする MOD の初版は実機でフックまで届いていたのに記録を1行も残さず、「効かなかった」以外に何も分からなかった。記録を足した版では、読み違え（フックした関数が引数を取らないこと）が1行で出た。失敗したときにだけ書けば、正常時のノイズにならない |
| 乱数は MOD 専用の `random.Random` | グローバルを使うとゲーム自身の乱数列がずれる |
| ゲーム本体にある処理は呼ぶ。自前で作り直さない | コピーした瞬間から本体との差（状態・順序・入口の数）が不具合の元になる。施設の背景を MOD が描くと修正が6回続き、本体が名前で引いて生成する形に戻して止まった（§5.8）。値も同じで、回復アイテムの `回復` / `疲労負荷` は本体の `get_heal_spec` / `get_heal_physical_integrity_barden` で作る（`409_`）。何かを足す前に、本体にその処理が無いかを recon・セーブ・`output_data` で探す。肩代わりしてよいのは、本体が読まないと測れた部分だけ |
| ラッパーは受けた引数をそのまま `orig` へ渡す | `def hook(orig, self, a=None, b=None, *args, **kwargs)` と名前で受けて `orig(self, a, b, *args, **kwargs)` と位置に直すと、本体がキーワードで呼んだときに呼ばれ方が変わる。名前が本体とずれていれば値が位置とキーワードの両方に入り `got multiple values` で落ち（`333_` の売買の画面。VERIFICATION.md §3.76）、内側の MOD が受ける形も元と変わる。中身を見たいだけなら `*args, **kwargs` で受け、`kwargs.get(名前, args[i] if len(args) > i else None)` で読む |
| `ctx` の値はフックの中で読まない。`apply()` の中でローカル変数に移す | `ctx.mod_dir` などは「いま `apply()` 中の MOD」を指すので、フックや `on_ready` の中では `None` を返す（§3.1.3）。`os.path.join(ctx.mod_dir, ...)` が `TypeError` になり、`safe=True` で全件が元の挙動に戻っても、ログを見るまで効いていないことに気づけない（`128_`） |
| 配布される MOD のフォルダに、検証の経過と遊んだデータを残さない | ソース・DOC.md・`mod.json` は配布物そのもの。日付つきの計測・失敗の経緯・進捗の覚え書きを書くとコメントが作業ログになり、事実が md と二重になる。残すのは作りの判断と根拠の要約で、事実は GAME.md / VERIFICATION.md に置いて `（GAME.md §2.10）` の形で参照する。遊んだ世界の名前・生成された人物や土地の名前・セーブの中身（所持金・日数・`C:\Users\<名前>\` のパス）は、`<プレイヤー名>` のようなプレースホルダに置き換える。ゲームに元からある世界の街の名前はゲームの中身なので残してよい |
| 設計の土台にする前提には出典を書く | 測った事実には `実測` か `GAME.md §` を添える約束（§5）。出典の無い断定は仮説と区別が付かず、読む側が仮説だと決めつけるのも同じくらい危ない。`307_` の「移動は別スレッドで走ることがある」は出典が書かれていなかったが正しかった（`206_` が実測済み）。否定する側も測ってから言う（VERIFICATION.md §3.13） |
| 累積する数で挙動を決めない（ログの上限は別） | 単調に増える値がホットパスのフックの条件になっていると、使い切った後の挙動が全部同じ値に張り付く（`307_` は日数の予算を使い切った後 `elapse_days` に 0 を渡し続け、その世界の暦を止めていた）。区間（`try`/`finally` で開閉するフラグ）か、その場のクランプにする。ただし区間で足りるかはフックしている相手が何かで決まる。`314_` は `AreaMoveManager.execute` そのもの（ワーカースレッド側で5.7秒開く）をフックするので区間で足りるが、`process_choice` を呼ぶ側は 2ms で返るので区間では届かない（VERIFICATION.md §3.13） |

### 6.2 ゲームの UI と選択肢

| ルール | 理由 |
|---|---|
| 自前のクラス名を `PhaseSpec` に書かない | セーブに書き込まれ、MOD 無しの起動で `getattr` が失敗する |
| 自前で組む spec は引数の値まで実測で確かめる | 押下時にゲーム側で実行される ＝ こちらの `try` の外。1つ間違えば落ちる |
| 取りうる値を推測するくらいなら、値を知らずに済む経路を探す | ゲーム自身の入口に渡せば引数の意味を知らなくてよい |
| 選択肢の差し替えは次のフレーム＋`hud.update_button_texts` | 押下と同じ流れで描画すると古い画面に戻る（GAME.md §2.3） |
| 会話は閉じてから画面を変える。`end_text` に理由を書く | 閉じないと立ち絵が付いてくる。`end_text` は要約とライフログに残る |
| 後始末の最中に割り込まない | `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` を見る |
| 長い処理の間は待機表示を出す | 出さないと操作が効くように見える（GAME.md §2.4） |
| UI と pygame は Clock（メインスレッド）から触る | `execute` は別スレッドで走る |
| 寸法・座標を独自に決めない | グリッドの実寸もレイアウトの仕様も読めない。ゲームが決めた値を最低値にして、足りないぶんだけ動かす |
| レイアウト前の絶対座標から設計を読まない | 作り直された直後のウィジェットは子がまだ配置されていない。`pos_hint` の分数と親のサイズから求める |
| 画面に出す文字列に環境依存文字を使わない | cp932 の外（`▶` `»`）と NEC/IBM 拡張（`①`）は出ない・化ける・`print` で `UnicodeEncodeError`。判定は `test_battle_damage_display.py` の `charset_verdict()` がそのまま使える |
| `"choice"` の候補に空文字・空白だけの値を入れない | GUI は空欄を「未指定」として扱うので、`allow_null` でない設定では選んだ瞬間に弾かれ、一覧は読み取り専用なので戻せない。「無し」を選ばせたいなら `"なし"` のような名前を値にする |
| 選択肢の値の末尾に空白を持たせない | JSON でも GUI でも見えず、消えたことに気付けない |
| 他人のボタンを消す判定に、自分のマークが無いことだけを使わない | 掃除は画面が何であれ走るので、他の MOD が今その場に出しているボタンも「自分のマークが無い」に見える（`302_` が `309_` の確認画面からキャンセルを消していた）。判定は `marked_by_a_mod`（`mod_` で始まるキーが1つも無いこと） |
| 残骸の掃除に使う文言は、その MOD にしか無いものだけにする | `やめておく` のような汎用語は他の MOD もゲーム自身も出す。マークが消えている相手は文言でしか見分けられない |
| 表示中の文字列を手がかりに描画先のウィジェットを探さない | その文字列を書き換える MOD が入った時点で探索が空振りする（`117_` が本文を載せ替えたら `112_` がラベルを見失った）。一度実測で属性名が分かったら名前で引く（VERIFICATION_LOG.md §2.32） |
| ウィジェットの再描画（`texture_update()`）を自分から呼ばない | Kivy はテキストを代入した時点で次のフレームに作り直しを1回予約する。そこへ MOD が自分でも呼ぶと二重になり、そのコストはフレーム時間に乗るのでフックの中で測っている限り見えない（実測で 1文字 3回 × 15ms を `112_` と `117_` が使っていた。VERIFICATION_LOG.md §2.34） |
| コンテナの子を「先頭」で選ばない | Kivy の `children` は新しい順。画面が組まれた時点から居るものが欲しいなら最後尾から探す。HUD へ足すときは `ui.overlay_host`（§5.1.3）を使い、自分で書かない |

### 6.3 計測と観測

| ルール | 理由 |
|---|---|
| 非同期に渡される処理を呼び出しの前後で測らない | `process_choice` は即座に返る。状態を継続監視するか内側で測る |
| ゲームの実行中のフレームから変数を読もうとしない | Nuitka のフレームはトレースバックに載るときしか中身を作らない。実行中に `frame.f_locals` を覗くと空が返る（実測: 会話終了の3フレームすべて「ローカル 0件」。`125_`）。クラッシュ記録で locals が読めているのはトレースバック経由だから。呼び出し元の情報が要るなら、それが引数として届く関数をフックする。ただし関数の `__closure__` のセル（`compiled_cell`）は生きている間も読み書きできる（`stalls` が送信の本体の `response_from_llm` を書く。VERIFICATION.md §3.92） |
| 呼び出し元の `f_locals` を dict と決めつけない | Python 3.13 以降は書き戻し用のプロキシ（PEP 667）で、`isinstance(..., dict)` で弾くと関数のフレームが1つも読めない。ゲームは 3.10 だがテストは手元の Python で走るのでそこで初めて出る。`dict(frame.f_locals)` でコピーする |
| モジュール直下のフレームからオブジェクトを拾わない | そこの `f_locals` はモジュールのグローバル。たまたま置かれている同型のオブジェクトを取得してしまう |
| 呼び出し元をフレームの数で数えない | `@ctx.wrap` のラッパーが挟まる。ファイル名で飛ばし、`frames.owner_of` で持ち主クラスを名指しする |
| フックされたメソッドを `MethodWatch` で監視するなら、答えが遅くなることを承知する | 生の `__code__` を採るとそれはローダのラッパーのもので、`patch.py` の全パッチが共有している ＝ フックされた関数が1つでもスタックに載れば「その中」と答える（`307_` が `QuestEndManager.execute` をフックしたとき `303_` / `304_` が巻き込まれた）。ローダ側で塞いであるが、予備の経路はコードごとの初回に `__main__` の全クラスを走査するので重い（2回目からは `owner_of` が覚えた答えを返す）。フックする対象と監視する対象が自分の中で重なるなら、自分のラッパーでフラグを立てる方が速い |
| 計測に `hasattr` を使わない | `__getattr__` トリップワイヤを自己発火させる。`frames.attr` を使う |
| `app` を受け取る関数をフックするときは、渡されたものが app か確かめる | 別のオブジェクトが渡ってくる経路がある |
| 属性は名前で推測せず `vars()` を全部出す | 名前から探すと空振りする |
| 状態は自前の記録ではなくランタイムに聞く | 音は `get_num_channels()`、画面は `hud.buttons[i].text`、名簿は中身を見る |
| 観測できた範囲でしか直さない | `in_battle` は 1→0 を観測できたので下ろす、`in_boss_battle` は観測できないので記録だけ |

### 6.4 ゲームのデータと状態

| ルール | 理由 |
|---|---|
| セーブの形＝実行時の形と決めつけない | 名簿・現在地・戻り値、いずれも実行時は別の形を取りうる（GAME.md §2.7） |
| フラグ名を信用しない | `in_shopping` は買い物中でなくても True のまま。読むと `check_mods.py` がエラーにする（§2.3） |
| 名前や ID がそのままファイルパスになる箇所を疑う | パスに使えない文字が入ると無言で失敗する |
| 同じ値を複数箇所で加工しない。入口ひとつで正す | 5箇所で個別にサニタイズすると、書き込みと削除でずれて別の不整合を生む |
| 独自キーをゲームのデータ構造に足さない | セーブに書き込まれ、再読み込み後に残る保証も無い |
| セーブに書く項目はゲームと同じ並びで書く | セーブは辞書をそのまま JSON にするので、書いた順が行の順になる。項目が揃っていても順が違うと、セーブを上から読むセーブエディタの表示が崩れる。正しい並びは実際のセーブから起こし（NPC は GAME.md §2.23）、全項目を持つテンプレートを先に作って上書きだけする（`dict.update` は既存のキーの位置を動かさない。欠けた項目だけが末尾に足される）。検査は集合ではなく位置で比べ、参照する並びは検査の側に持たせる |
| `world_data.json`（`app.world_dict`）へ MOD は書かない | 世界の骨格で、MOD なしの状態へ戻す手段になる。世界側の値を動かす MOD は、実行時の差し替え＋`state\` に更新後の値＋ロード時の再適用で組む（`318_` の `World.__init__` のラッパー）。ゲームは売買などで実行時にも `world_dict` を引くので、セーブにしか無いものを引かせる機能は連携 API `save_lookup` を通す（VERIFICATION.md §3.107） |
| 人名は世界で1つにする | 立ち絵は `worlds\<世界名>\characters\<名前>\` に置かれ、無ければ作り以後は使い回される（GAME.md §2.31）。同じ名前の人物が2人居ると、後から現れたほうが先に居たほうの立ち絵を使う（中身は混ざらない）。人を作る MOD は名前を決める前に `modnpc.names_in_use(app, skip=[自分の id])` を見て、既に重なっている人物は置くときに空いている名前へ変える（`330_` / `331_`。§5.7） |

---

## 7. 実装例カタログ

新しい MOD を書くとき、近い手法を使っている既存 MOD を読むのが速い。

### 7.1 直し方（パッチの適用のしかた）

| 手法 | 見る MOD |
|---|---|
| ゲーム自身のヘルパを呼ぶだけの修正 | `101_` / `107_`（通常経路がやっていることを抜けている経路に適用）/ `108_` |
| ゲームが決めた値を最低値にして、足りない分だけ広げる | `109_`（アイテム詳細ボックスの高さ・幅） |
| 入口ひとつを直して下流の5箇所を一致させる | `110_`（`Character.__init__` で名前を正す） |
| 組み立てられる前に生データを直す（オブジェクトだけ直しても保存で戻るとき） | `120_`（`generate_character` の `character_value` を `orig` の前に直し、id をキーに持つ辞書を全部書き換える） |
| 「直してよい相手」を生データの名簿で決める | `120_`（`npcs` に id があるものだけ ＝ 敵と魔物とプレイヤーが自然に外れる） |
| 生成物の質が要るところで、生成をやめて用意した表から選ぶ | `120_`（名前は音替えでも LLM でも当たり外れが出た。名簿から引く形にすると質が入力で決まる。結果を生データにも書くので名前は変わらなくなる） |
| LLM の出力の揺れを、正規化したキーでまとめてから判定する | `120_`（表記ゆれ・修飾語・姓名を除いた「読みの骨」で比べる。モデルを問わない） |
| 本体が直ったら自動で止まる修正にする | `123_`（「新規開始だから」ではなく「レベルだけが他の値と食い違っているから」直す。食い違いそのものを条件にすると、本体が直った版では1行も動かない） |
| ゲームの文言を持たずに、ゲームの分類を書き換える | `125_`（段階の並びを注入後の最初の呼び出しで総当たりして覚え、以後は位置で扱う。文字列を1つも持たないので言語設定にも版差にも影響されない） |
| 引数に居ない相手を、場面のマネージャをフックして拾う | `125_`。直そうとしている関数が相手を受け取っていないとき、フレームを遡る方法はこのゲームでは使えない（実行中のフレームの `f_locals` は空。§6.3）。相手が引数として届く場所（その場面の入口と出口のマネージャ）をフックし、通っている間だけ相手をスレッドごとに保持する。id は世界の名簿で引けたものだけ採る（会話の通し番号のような「相手ではない id」をキーにすると、値が場面ごとに変わって「気まぐれ」に見える）。入口と出口の両方をフックすること。片方だけだと、付けた差がもう片方の再計算で上書きされる |
| 失敗を握り潰す前に、引数と型を記録する | `100_`（値と型を残して諦め、`None` を返す。再送出はしない） |
| どのフックが効くか分からないので全部に仕掛ける。効いた側が分かったら残りは外す | `104_`（BGM）/ `105_`（`chat` と `payload` の両方に仕掛け、実機で chat しか発火しないと分かった時点で payload を外した） |

### 7.2 プロンプトと LLM

| 手法 | 見る MOD |
|---|---|
| 関数の引数を書き換える（出力の形は変えない） | `103_` / `105_` / `301_`（`area_description` に会話を添える） |
| 判定は全メッセージを繋いで、書き換えは各メッセージに | `111_`（目印が system と user に散っているプロンプトでは、これでないと当たらない） |
| 外部（プロキシ）でやっていた加工をプロセス内へ移す | `102_` / `103_` / `105_` / `111_`（ルールファイルの書式まで揃える。本文が復号済みなので読み替えが要る） |
| 手で編集するデータファイルを持つ | `111_`（手元の側は `state\` に置き、MOD のフォルダは旧い置き場として読むだけ。名前の分け方は §3.1.1.1。設定で指した1つ以外は探索しない） |
| 手で書いた規則をリクエストのたびに読み直す | `111_`（更新時刻と大きさを見る。読めない間は前回の規則で続ける ＝ 保存の書き込み途中で壊れない） |
| ゲームの式を読まずに、入口の値を動かして結果を動かす | `313_`（確率は `credibility*10+20` が上限で単調なので、判定に入る前の `credibility` を上げれば確率が下がることはない） |
| 代入が通ったかを書いた後に読み直して確かめる | `313_`（入らなければ整数に丸めて入れ直し、丸めたことを1度だけ記録する。「たぶん通る」で進めない） |
| 自前の manager 名で LLM に1問だけ聞く | `313_`（記録が `output_data/` に分かれるので後から質を見られる。§5.3） |
| 同じ加工を複数の地点に仕掛けても1回しか効かせない | `111_`（スレッドのフラグで内側はそのまま通し、自分が作った文章を覚えて別スレッド経由の二度目も止める） |
| 重い生成を素材のハッシュで止め、フックでは結果だけを注入する | `317_`（素材のハッシュを保存した値と突き合わせ、変わった土地だけ別スレッドで1回生成する。会話フックの中では文字列を足すだけなので遅延が無く、返らない事故も無い） |
| ハッシュに「時間で動く値」を入れない | `317_`（滞在日数をハッシュに入れると、その土地に居るだけで毎日生成し直す。ハッシュに入れるのは行いだけ） |
| 2段階の生成で、2段階目には1段階目の出力を渡す | `317_`（各地の評判文 → 世界に1つの二つ名。元の出来事まで渡すと同じ事実が2度 LLM を通り、プロンプトも土地の数だけ伸びる） |
| 回数は契機で、結果は指示で絞る | `317_`（質的な変化のときだけ生成し直し、プロンプトには「覆す材料が無ければ同じ名を返せ」を載せる。契機の定義漏れとモデルの揺れが互いを補う） |
| 「読めない」と「読めたが中身が無い」を分ける | `317_`（前者はハッシュを保存せず次の照合で引き直し、後者はハッシュを保存して消費と数える。分けないと、答えを出さないモデルに同じ問いを繰り返す） |
| LLM が指示から逃げる先を塞ぐ | `317_`（「記録に無いことを足さない」が二つ名にまで効いて 73% が空になった。プロンプトに例外を1行書き、コード側にもチェックを置く。VERIFICATION_LOG.md §2.63） |
| どの世界でも使う文言は、舞台の物を書かず関係と出来事だけで書く | `132_`（来歴の種。「家畜の世話をして育った」「元は書き写しの仕事」くらいの言い方でも、中世から現代までは通るが、宇宙や荒野の世界では浮く。生き物・地形・天候・建物の種類・職名・制度・技術を書かず、人と人の関係・出来事・身分の上下だけにする。書いたら宇宙とポストアポカリプスの世界で送り直して確かめる。冒険者・ギルド・傭兵は、どの世界にもある前提として残してよい） |
| 生成物の長さを毎回揺らす | `317_`（「N字以内」だけを指示するとモデルは同じ長さ帯に寄る。狙いを乱数で引いて「N字くらい」と指示し、上限は別に固く言う） |

### 7.3 UI・選択肢・会話

| 手法 | 見る MOD |
|---|---|
| 自前の選択肢ボタンを足して押下を横取りする | `301_`（`on_button_press` + 独自キー） |
| ゲーム本来のフェーズを自分から起こす | `300_`（`ConversationStartManager`）/ `301_`（`DisplayQuestChoice`） |
| 取りうる値を知らないまま、ゲームのボタンの `args` をコピーして同じ処理を起こす | `307_`（`AreaMoveManager` の `mode`） |
| 会話を正しく閉じてから次へ進む | `301_` / `348_`（`ui.Screen.end_conversation`。`farewell.py`） |
| 待機表示で画面の繋ぎ目を隠す | `301_`（`busy_off(restore=False)`） |
| 手が空くのを待ってから実行する | `300_` / `348_`（`when_idle`） |
| 選択肢の枠を使わず、HUD へ自前のウィジェットを1つ足す | `113_`（フォントは本文のラベルからコピーする。Kivy の既定に日本語が無いため） |
| 注入した時点でもう組み上がっている画面へ足す | `ui.on_title_screen`（ローダの版の1行と `136_` が使う。`__init__` をフックするだけでは目の前のタイトル画面に何も出ない。`on_ready` で `Window` から辿る側と2つ持ち、同じ関数を呼ぶ。足す前に自分のマークが付いたものを外すのでどちらから来ても1つ） |
| 他の MOD が置いたウィジェットの隣に並ぶ | `122_`（相手は HUD の記録から引き、大きさをコピーして `pos`/`size` に束ねる。再描画を待つと1手ぶん遅れて追いかけることになる） |
| ゲームの画面を動かさずに読み物を出す | `122_`（`ModalView` + `ScrollView`。版差のあるプロパティは持っているほうにだけ効かせる） |
| 長い文章を Label 1つに入れない | `122_`（Kivy の Label は中身を1枚のテクスチャに描くので、GPU の上限（多くの環境で 16384px）を超えると例外も出さずに何も描かれない。VERIFICATION.md §3.21） |
| 流れて消える情報を、追記専用の記録として残す | `122_`（`state/` に JSON Lines で1行1件。途中で落ちても壊れるのは最後の1行だけ） |
| ゲームが決めた寸法を、元に戻せる形で変える | `109_` / `113_`（設計値はウィジェット自身に保存する。MOD 側の変数に持つと、注入し直したときに変えた後の値を設計値として保存する） |
| はみ出した一覧を、位置も中身の大きさも変えずに収める | `115_`（`GridLayout` の `cols` を増やす。ウィジェットを移し替えないので開閉の後始末と衝突しない） |
| 触ってよい相手を「その直し方が成り立つ能力」で選ぶ | `115_`（列にできるのは `cols` と `minimum_height` を持つコンテナだけ。型名ではなく能力で選ぶと関係ない相手が自然に外れる） |
| レイアウトが走る前の寸法を保存しない | `115_`（逆算した値と突き合わせる判定は必ず真になる。1回目の版はこの不具合で `(0, 0)` を設計値にした） |

### 7.4 状態と後始末

| 手法 | 見る MOD |
|---|---|
| MOD どうしをファイルで繋ぐ（import しない） | `301_`←`311_` / `121_`←`317_`（読む側はファイルが無ければ何も足さない。相手を OFF にしていても成り立つ） |
| 読む側は `os.path.join(ctx.state_dir, …)` で組む | `121_`（`ctx.state_path()` は親を作るので、相手を使っていない人の `state\` に空のフォルダが残る。§3.11） |
| 押した合図をファイル1つで渡す | `121_`→`317_`（UI 側が置き、持ち主が次の照合で消す。ファイルが在ること自体が合図で中身は読まない ＝ 競合も版ずれも起きない） |
| 既にセーブに書き込まれた残骸を注入時・ロード時に掃除する | `107_`（`in_battle`）/ `110_`（不正な名前） |
| ランタイムに現在の状態を聞いて後始末する | `106_`（pygame のチャンネル） |
| ゲームの処理を止めず「結果の置き先」だけ変える | `348_`（`get_party_leave_facility` の答えと `move_npc_to_facility` の引数を差し替える） |
| ゲームの処理そのものを起こさせない | `348_`（依頼の解散で `remove_party_member` を通さず、置き直しと文言も控えで見分けて抑える） |
| 在り処が不明なデータを中身で見分ける | `348_`（`ui.party_stores` / `pick_store`） |
| ゲームが計算した値を横取りして、別の相手にも同じことをする | `306_`（`gain_exp` をフックし、プレイヤーに入った点数を同行者へコピーする。式は読まない） |
| 複数の場面をまたぐ状態を保存して持つ（再注入・再起動をまたぐ） | `307_`（移動の予約。段階を進め、前提が崩れたら捨てる） |
| 「いまその処理の中か」を自分のラッパーのフラグで持つ | `306_`（`MethodWatch` だと重い予備の経路になる。§6.3） |
| 書き直しで消える情報を、記録から差し戻す | `311_`（記録済みの `facts` を抽出プロンプトへ戻すと、消えた事実が戻り、同じ事実を毎ターン報告し直すのも止まる） |
| ゲームが出さない数字を、状態の前後の差から出す | `308_`（1手の前後で全員の HP を比べる。ダメージの式も語彙も読まない） |
| 差分の報告点を何箇所にも置いて二重に出さない | `308_`（前回の値を1か所に記録する方式。「比べる → 出す → 記録を今の値へ進める」を1つの操作にすると、報告点をいくつ足しても重ならない） |
| 上流の数1つだけ動かして、下流はゲームに任せる | `318_`（依頼の難易度を上げると、敵・報酬・才能・店の在庫・素材の値段がゲーム自身の計算で付いてくる。在庫やクラフトを別々に変更すると、ゲームの更新に付いていけなくなる。`312_` の「消して、ゲーム自身に作らせる」と同じ考え） |
| 差分を足さず、元の値を保存して「元の値 + いまの量」を毎回書く | `318_`（何度走っても同じ値に落ち着き、設定を変えても正しい値になる。差分を足す形は、取りこぼしと二重掛けがどちらも気づかれずに積み上がる。元の値を保存してあるので外すときに戻せる） |
| ゲームが作り直す値は、MOD の変更を見ずに元の値で作られる | `318_`（土地の依頼を +20 まで上げても、新しい依頼は元の範囲で作られた。「ゲームが自分の範囲を見て作る」は実機で否定されたので、生成のたびに上げ直す。VERIFICATION_LOG.md §2.66） |
| 書き換えた値が画面に出ても、セーブに残るとは限らない | `318_`（`app.world_dict['quests']` は世界のテンプレートで、遊んでいる一覧は `app.world.quests`。前者へ書くと世界のファイルに書き込まれ、同じ世界の別のキャラクタにまで乗る。GAME.md §2.9.1）。ローダの `ui.quest_stores` も v1.15.0 まではテンプレートを2つ目にしていて、`301_` / `307_` / `325_` / `336_` が依頼に書いた値は実行中の一覧にしか届いていなかった（書けた数のログが毎回 `1 store(s)` だった） |

### 7.5 計測・調査

| 手法 | 見る MOD |
|---|---|
| 読み取り専用で経路を特定する | `205_` / `206_`（計測は修正より後＝外側に置く） |
| `__getattr__` トリップワイヤ | `201_` |
| 画面状態の変化だけ拾う（`Clock` で監視し、変わったときだけ書く） | `234_`（スレッドから読むと主スレッドの外から Kivy を読むことになる。`206_` は版2まで 20Hz のスレッドで、版3で外した） |
| 起動時の記録を1プロセス1回にする（注入し直しで出直さない） | `sys` にフラグを置く。`200_` / `205_` / `206_` / `207_` / `210_` / `220_` / `222_` |
| 残っている記録だけで先に詰める | `215_`（`output_data/` の LLM 記録とセーブのバックアップを突き合わせ、実機に行く前に候補を潰す） |
| 計測 mod が自分の測定でログを埋めない | `214_`（総当たりの呼び出しは `state["probing"]` で自分の記録から外す） |

---

## 8. 制限

- 注入はゲーム起動後なので、import 時点で走るコードにはパッチできない。
  必要になったら `python310.dll` プロキシ DLL で `Py_InitializeEx` をフックする方式に切り替える（要 MSVC Build Tools・要管理者権限・Epic の repair で戻る）
- GIL を長時間占有する推論中に注入すると、スタブの完走が遅れる（30秒で待ちを打ち切って「保留」として返すが、スタブ自体はその後完走する。
  GUI は失敗ではなく完了待ちとして出し、`status.json` の更新を追う。CLI の終了コードは 0）
- 自前の選択肢ボタンはセーブに残骸として書き込まれうる。
  無害な既存クラスを spec に持たせてあるので壊れないが、MOD 無しで押すと何も起きない
- 選択肢のページ送りは `次` の枠（地図の値 `'next'`）まで実測済み。
  `ui.pressed_entry` は整数でない枠を None にして、そのまま `orig` を呼ばせる（GAME.md §2.2）。
  2ページ目以降の戻る側の枠は未実測
- ネイティブクラッシュ（`%LOCALAPPDATA%\CrashDumps\instantale.exe.*.dmp`）は Python 例外ではない。
  `crash_log.txt` と `001_` のどちらにも残らず、解析には cdb/WinDbg が要る
