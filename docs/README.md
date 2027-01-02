# InstantaleModLoader

English: [en/README.md](en/README.md)

Instantale（Epic版）に、ゲームのファイルを書き換えずに MOD を適用するローダと、その上で動く MOD 一式。

- ゲームフォルダには書き込まない。このフォルダを削除すれば元の状態に戻る
- ゲームを起動するたびに MOD を注入する（ボタン1つ。自動化もできる）
- 必要なのは Instantale（Epic版）と 64bit の Python 3.10 以上。管理者権限は不要

| 知りたいこと | 文書 |
| --- | --- |
| 導入の手順 | [1. 導入](#1-導入) |
| 同梱の MOD の一覧と説明 | [MODLIST.md](MODLIST.md)（1行ずつ）・[MODS.md](MODS.md)（説明・設定・困ったとき） |
| MOD の作り方 | [TECH.md](TECH.md)（ローダの使い方）・[GAME.md](GAME.md)（ゲームの内部） |
| 自作の MOD の同梱を希望する場合 | [CONTRIBUTING.md](CONTRIBUTING.md) |
| 動作確認の範囲と結果 | [VERIFICATION.md](VERIFICATION.md) |

---

## 画面の例

### MOD の選択と設定

| MOD の一覧 | MOD ごとの設定 |
| --- | --- |
| ![MOD の一覧](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/loader_list.png) | ![MOD ごとの設定](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/loader_settings.png) |

一覧のチェックで MOD を選び、左下のボタンでゲームを起動する。
設定は MOD ごとの画面で変更する。

### MOD による変化

| MOD なし | MOD あり |
| --- | --- |
| ![MOD なし](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/craft_without_mod.png) | ![MOD あり](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/craft_with_mod.png) |

クラフトの画面。
強さの見込みを見ながら、作る品を3つの案から選べる。

### MOD で広がる遊び

| 人物と会話 | 仲間 |
| --- | --- |
| ![人物と会話](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/talk.png) | ![仲間](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/party.png) |
| 性格や口調が一人ずつ違い、表情も台詞に合わせて変わる | 仲間どうしを交えて話し、装備やアイテムを受け渡す |
| [NPC の多様化](MODS.md#132_npc_variety-npc-の多様化)・[会話中の表情](MODS.md#347_conversation_expressions-会話の相手の表情が台詞に合わせて変わる)・[会話の記憶](MODS.md#311_npc_profile_memory-npcが会話の内容を覚える) | [パーティーでの会話](MODS.md#404_party_talk-パーティーメンバー全員と話す)・[アイテムの受け渡し](MODS.md#402_party_inventory_transfer-仲間とアイテムを受け渡しできる)・[仲間のステータスと様子見](MODS.md#415_party_status_outfits-仲間のステータス画面表示と様子見主人公と仲間の衣装変更機能の追加) |

| 街と暮らし | 仕事と裏稼業 |
| --- | --- |
| ![街と暮らし](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/town.png) | ![仕事と裏稼業](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/work.png) |
| 街で事件が起き、勢力が動く。家を借りて住むこともできる | 職場を選んで働き、勤続で昇格する。裏の仕事もある |
| [街の出来事](MODS.md#338_town_incidents-街に盗賊や疫病などの困り事や祝祭や豊作などの良い出来事が起き日を追って移り変わる)・[街の勢力](MODS.md#339_town_factions-勢力ごとに主人公の見られ方が変わりその勢力の-npc-の態度に表れる)・[家を借りる・買う](MODS.md#330_real_estate-家を借りる買う)・[売買](MODS.md#355_trade_overhaul-売買オーバーホール)・[世界の地図](MODS.md#357_world_map-世界の地図を見られるようにする) | [労働](MODS.md#349_labor_overhaul-労働まわりの全面改修)・[犯罪](MODS.md#336_crime_overhaul-犯罪まわりの全面改修)・[依頼掲示板](MODS.md#356_quest_board-依頼掲示板オーバーホール)・[個人の頼み](MODS.md#358_personal_requests-親しくなった人が個人的な頼みごとをしてくる)・[サイドストーリー](MODS.md#359_side_stories-5章つづきのサイドストーリーを遊ぶ) |

| ものづくり | 戦闘 |
| --- | --- |
| ![ものづくり](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/forge.png) | ![戦闘](https://raw.githubusercontent.com/Flossian/InstantaleModLoader/main/docs/images/battle.png) |
| 素材と鍛え方を選んで、武器や防具を鍛える | ダメージの表示や攻撃の演出が加わり、ライバルも現れる |
| [鍛冶](MODS.md#351_blacksmith_overhaul-鍛冶オーバーホール)・[クラフト](MODS.md#352_craft_overhaul-クラフトオーバーホール) | [ダメージの表示](MODS.md#308_battle_damage_display-戦闘のダメージ表示)・[攻撃の演出](MODS.md#342_attack_animations-攻撃の演出が武器と属性に合ったものになる)・[ライバル冒険者](MODS.md#354_rival_adventurer-ライバル冒険者の追加) |

立ち絵と背景の見え方は、画像生成の設定によって変わる。

---

## 1. 導入

1. 64bit の Python をインストールする（3.13 と 3.14 で確認済み）
2. GitHub の Release から `InstantaleModLoader-<版>-full.zip` をダウンロードし、好きな場所に展開する。
   ゲームフォルダの中でなくてよい
3. `InstantaleModLoader.bat` をダブルクリックし、`MOD を注入してゲームを起動` を押す
4. 初回だけ `instantale.exe` の場所を尋ねられるので、Epic がインストールしたフォルダの中の exe を選ぶ

タイトル画面の右上に `modloader vX.Y.Z` と表示されれば、注入は成功している。
ローカルの LLM を使っているときは、その下にモデル名も表示される。
すべての MOD が適用されるまで数十秒かかる。
MOD ごとの結果は、一覧の `前回` 列に表示される（適用されなかった行は赤い）。

Release の残り2つの zip は更新用で、初回の導入には不要（§2.4）。

---

## 2. 使い方

### 2.1 起動ごとの注入

MOD はゲームのプロセスの中で動くので、ゲームを終了すると無効になる。
ゲームの設定画面で LLM や画像生成の方式を切り替えたときも、ゲームが自動で再起動して MOD が外れる。

起動ボタンによる注入は、押したときの1回だけ。
Epic のランチャーから起動する場合や、プレイ中に方式を切り替える場合は、`tools\watch.bat` を開いたままにしておくと、起動のたびに自動で注入される。

### 2.2 MOD の選択と設定

| 目的 | 操作 |
| --- | --- |
| MOD の有効・無効を切り替える | 一覧のチェックを変えて `保存` |
| 設定を変更する | 一覧の `設定` 列の `○` を押す（変更済みは `●`） |
| 適用順を変更する | 行をドラッグ、または右クリックの `上へ / 下へ` |
| MOD を追加する | `ファイル` → `MOD を追加…`。zip でもフォルダでもよい |
| MOD を検索する | 上の `検索` と `表示`（有効のみ・前回失敗・設定あり など） |

いずれも、次の注入から反映される。
設定は `settings\` に保存され、MOD を更新しても残る。

LLM の使用量が増える MOD と設定には、一覧の説明欄と設定画面に `⚠` の付いた行が出る。
回数とトークン数は Claude での目安で、モデルとワールドによって変わる。

### 2.3 言語

一覧と設定画面、MOD がゲーム内に追加する文は、ゲームの表示言語に合わせる。
訳があるのは日本語と英語で、ほかの言語では英語になる。
一覧と設定画面だけは、メニューの `言語 / Language` で選べる。
MOD がすでに書いた文（名前・説明・記録）は、書いたときの言語のまま残る。

### 2.4 更新

一覧の右上に `更新 (vX.Y.Z)` が表示されたら押す。
ダウンロードと上書きが行われ、一覧が開き直した後に更新内容が表示される。
設定・無効にした MOD・自分で追加した MOD・記録は残る。
適用順だけは新しい版のものに戻る。

ダウンロードするのは、画像などの大きいファイルが変わっていなければ lite（約 25 MB）、変わっていれば full（約 70 MB）。

<details><summary>手動での更新・削除した画像の復元</summary>

- コピーの前に、Release の `assets-<ハッシュ>.zip` の名前のハッシュと、手元の `runtime\assets.json` の `digest` を見比べる。
  同じなら lite、違うかこのファイルが無ければ full の中のフォルダの中身を、インストール先へ上書きコピーする
- 手動で更新すると、設定と記録は残るが、無効にした MOD はすべて有効に戻る。
  先に控えておき、更新後に無効にし直す
- `128_item_image_variety` の画像を自分で削除していても、更新は lite のままで、画像は戻らない。
  復元するには `runtime\assets.json` を削除してから更新する

</details>

### 2.5 停止と削除

| 目的 | 操作 |
| --- | --- |
| MOD なしでプレイする | Epic から通常どおり起動する（`watch.bat` は閉じておく） |
| プレイ中に MOD を解除する | `実行` → `MOD を外す`。起動時に済んだ処理とセーブに書いた値は戻らない |
| 完全に削除する | このフォルダを削除する |

---

## 3. 導入前の注意

**セーブ**。
MOD がセーブに書くのは、ゲームが元から持っている種類の値だけ（仲間・依頼・BGM など）で、独自の項目は追加しない。
MOD なしで起動しても、そのまま続きをプレイできる。
追加したボタンがセーブに残ることはあるが、押しても害は無い。
NPC の名前が世界にいる人物と重なったときは、新しい人物に別の名前を付ける。

**セキュリティソフト**。
動いているゲームのプロセスにコードを注入する（`VirtualAllocEx` と `CreateRemoteThread`）。
マルウェアと同じ手法なので、Windows Defender などが警告や遮断をすることがある。
ゲームフォルダへの書き込み・常駐・ほかのプログラムへの干渉はしない。
ソースはすべて読める（注入の手順は TECH.md [§1](TECH.md#1-仕組みと構成)）。

**通信**。
一覧を開いたときに、GitHub に新しい版の有無を確認する。
ゲームの中では、MOD が文章を生成するときに、ゲームに設定してある LLM へ送る。
ほかの通信はしない。
ゲーム本体がクラッシュの記録を作者のサーバへ送る処理は、MOD の混ざった記録を送らないように止めている。

---

## 4. 不具合への対処

### 4.1 症状別の対処

| 症状 | 原因と対処 |
| --- | --- |
| タイトル画面に `modloader` の行が無い | 注入されていない。ゲームを起動したまま `MOD を注入してゲームを起動` を押す |
| 途中から効かなくなった | ゲームが自動で再起動した（§2.1）。もう一度押す |
| 一部の MOD だけ効かない | 一覧の `前回` 列の赤い行を確認する（§4.2） |
| プレイ中にゲームが強制終了する | MOD なしで同じ操作をする。それでも起きるならゲームの問題。起きなければ、MOD を半分ずつ無効にして絞り込む |
| 何も開かない | tkinter の無い Python が使われている。`tools\watch.bat` を開くと、使われた Python が分かる |
| 選択肢を押しても何も起きない | 本文欄が「…」の間は処理中。終わるまで待つ |
| 「依頼を受ける」を押すと会話が終わる | 不具合ではない。依頼の話をするために切り上げている |
| 依頼が終わっても仲間が離れない | 不具合ではない。`348_party_departure` の効果で、設定で戻せる |
| 英語表示で闘技場の試合が始まらない | ゲームの不具合。`151_fix_language_gaps` が直すので、無効になっていないかを確認する |

MOD ごとの症状は [MODS.md](MODS.md) の「困ったとき」にある。

### 4.2 メッセージの一覧

| メッセージ | 意味と対処 |
| --- | --- |
| `No 64-bit Python found.`・「64bit の Python が必要です」 | 64bit 版の Python をインストールする。インストール済みでも表示される場合は、`InstantaleModLoader.bat` の `PYEXE=` の行に場所を書く |
| instantale.exe が複数起動しています | 1つだけ残し、ほかを終了する |
| ゲームのプロセスが見つかりません | 起動に60秒より長くかかった。ゲームが起動してからもう一度押す |
| 完了待ち・注入の途中です | 失敗ではない。ゲームが処理中なので待つ |
| 注入に失敗しました | 原因は `out\bootstrap.log` |
| 前回の注入で効かなかった箇所 N 件 | ゲームの更新で、MOD が使う関数が無くなった可能性がある。どれかは `out\modloader.log` の `UNRESOLVED` |

`前回` 列が `適用` 以外の MOD は、それだけが動いていない。

| `前回` 列 | 意味と対処 |
| --- | --- |
| 読込失敗・適用失敗 | MOD の中でエラーが発生した。内容は `out\modloader.log` |
| ローダが古い | ローダを更新する |
| mod が古い | MOD の更新を待つ |
| 入口なし・apply なし | MOD のファイルが欠けている。追加し直す |

### 4.3 不具合の報告

GitHub の Issue か、公式 Discord などの DM で受け付ける。
次の情報を添える。

- `out\` の中身（`modloader.log`・`bootstrap.log`・`status.json`、強制終了した場合は `live_crashes.log`）
- 起動直後に強制終了した場合は、ゲームフォルダの `crash_log.txt` と `%USERPROFILE%\.kivy\logs\`
- MOD なしでも同じことが起きるか

ログの採取を依頼された場合は、`実行` → `デバッグモード` をオンにして再現する。

---

## 5. 一覧ウィンドウとフォルダ

### 5.1 メニュー

| 項目 | 場所 | 動作 |
| --- | --- | --- |
| MOD を注入してゲームを起動 | `実行`（F9） | ゲームが起動していなければ起動し、MOD を注入する |
| MOD を外す | `実行` | §2.5 |
| ログのフォルダを開く・MOD の記録のフォルダを開く | `実行` | `out\`・`state\` を開く |
| デバッグモード | `実行` | 計測用の MOD（`2xx`）と、ゲーム本体が同じ修正を取り込んだ MOD も一覧に表示し、読み込む。既定はオフ |
| 注入のたびにログを新しくする | `実行` | 前回のログを1世代だけ残す。既定はオン。複数回のプレイにわたるログが必要なときはオフにする |
| ガベージコレクション（GC）による停止を短縮する | `実行` | Python の GC（不要になったメモリの回収）が動く間、ゲームは止まる。セーブを読み込んだ後にメモリに残っている物を以後の GC の対象から外し、1回の停止を短くする。既定はオン。次の注入から反映される |
| 保存 | `ファイル`（Ctrl+S） | 適用順と有効・無効を保存する |
| MOD を追加… | `ファイル`（Ctrl+O） | `runtime\mods\` にコピーし、一覧の末尾に追加する |
| 読み直す | `ファイル`（F5） | フォルダを直接変更した後に使う |
| ゲームの場所を設定… | `ファイル` | `instantale.exe` を選び直す |
| MOD のフォルダを開く・記録を開く | 右クリック | その MOD のフォルダ・保存データを開く |
| このバージョンの更新内容… | `ヘルプ` | リリースノートを読み直す |

### 5.2 フォルダ

| フォルダ | 内容 | 削除した場合 |
| --- | --- | --- |
| `runtime\mods\` | MOD 本体と適用順 | |
| `settings\` | 設定 | 設定が既定に戻る |
| `state\` | MOD の保存データ（道中の進み具合・NPC の人物像・過去の本文など） | その内容が失われる |
| `out\` | ログ | 影響は無い |
| `local\` | 配布しない自作の MOD（TECH.md [§2.6.2](tech/workflow.md#262-配布する予定の無い-modlocal)） | |

`tools\rebalance_saved_bgm.py`（既存セーブの BGM の偏りを直す）は、唯一セーブファイルを直接書き換えるツール。
既定では書き換えずに結果だけを表示し、書き換えるときはバックアップを作る。
