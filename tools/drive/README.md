# tools\drive: 動いているゲームを外から操作するツール（開発用）

実機で MOD を確かめるときに、ゲームの操作をコマンドで行うためのツール。
起動し直す・選択肢を押す・画面が変わるのを待つ・所持金などを書き換える・スクリーンショットを撮る、をマウスの代わりに Git Bash から行い、結果を文字で読む。

配布物には入らない（`make_dist.bat` が tools からコピーするのは名前を挙げたファイルだけ）。
CI は構文（compileall）だけを見る。ゲームが動いていないと使えない。

## ファイルは3種類

| 種類 | ファイル | 動かし方 | 動く場所 |
|---|---|---|---|
| シェルスクリプト | `relaunch.sh` / `backup.sh` / `reload.sh` / `waitchoice.sh` / `nav.sh` | `sh tools/drive/relaunch.sh`。`nav.sh` だけは `. tools/drive/nav.sh` で読み込む | ゲームの外（Git Bash） |
| ゲーム内スクリプト | `press.py` / `where.py` / `setstate.py` など、`def main(say):` を持つ `.py` | `python tools/drive/drive.py press.py --args '{"text": "出る"}'` | ゲームの中 |
| 外部ツール | `toolshot.py` / `modsettings.py` / `records.py` | `python tools/drive/toolshot.py …` | ゲームの外 |

ふだんは `nav.sh` の短いコマンド（`p` / `w` / `d` など）がゲーム内スクリプトを呼ぶので、`drive.py` を直に打つことは少ない。

### ゲーム内スクリプトが動く仕組み

`drive.py` は、ローダの注入（`tools/injector.py`）と同じ方法で、ゲーム内スクリプトをゲームのメインスレッドで1回動かす。
結果はゲーム内スクリプトが `out/drive/` に書いたファイルから受け取り、画面に出す。
押す操作は本物のマウス入力と同じ経路（`MouseMotionEvent`）を通るので、人が押したときと同じ処理が動く。
選択肢の関数を直に呼ぶことはしない。

## 準備（最初に1回、Git Bash で）

```sh
export IML_GAME_DIR='<instantale.exe の在るフォルダ>'
export IML_DRIVE_WORLD='<試す世界のフォルダ名>'
export PYTHONIOENCODING=utf-8
```

| 変数 | 中身 | 使うもの |
|---|---|---|
| `IML_GAME_DIR` | `instantale.exe` の在るフォルダ | `relaunch.sh` |
| `IML_DRIVE_WORLD` | セーブの `saves\` の下の世界のフォルダ名。世界の一覧でこの名前のカードを押す | `relaunch.sh` / `reload.sh` / `backup.sh` |
| `IML_DRIVE_BACKUP` | `backup.sh` が作ったバックアップのフォルダ。バックアップを取った後に入れる | `relaunch.sh restore` |
| `IML_INSTANTALE_DATA` | ゲームのデータの場所。無ければ `%LOCALAPPDATA%\Darmabeko\Instantale` | 全部（ふだんは要らない） |

作業フォルダの場所に ASCII でない字が入っていると、`drive.py` は止まる（注入で渡せるのが ASCII だけのため）。

## 試すときの流れ

```sh
sh tools/drive/backup.sh 試しの名前       # 1. 控えを取る。最後の行に控えの場所が出る
export IML_DRIVE_BACKUP='<その場所>'
sh tools/drive/relaunch.sh                # 2. ゲームを起動し直し、世界を読み込んで遊べる画面まで進める
. tools/drive/nav.sh                      # 3. 操作のコマンドを読み込む
p 出る && w '<次の画面の選択肢>' 30       #    「出る」を押し、次の画面の選択肢が並ぶまで待つ
s '{"gold": 1000}'                        #    所持金を 1000 にする
shot 出た後                                #    窓の写真を out/drive/出た後.png に撮る
sh tools/drive/relaunch.sh restore        # 4. 控えへ戻して起動し直す
```

ゲームは行動のたびにセーブを上書きするので、試した結果は残る。
試し終えたら4で戻す。

## nav.sh のコマンド

`. tools/drive/nav.sh` で読み込むと使える。

| コマンド | すること | 例 |
|---|---|---|
| `p 文字` | 画面の選択肢を1つ押す。押す前の画面を記録し、押せなかったらフラグを残す | `p 出る` |
| `w 文字 [秒]` | その選択肢が並ぶまで待つ（既定 90 秒）。直前の `p` が押せなかったら待たない。別の画面で落ち着いたら `OTHER` を付けて返す | `w やめる 30` |
| `d` | 画面に出ている選択肢と、ゲームのデータ上の選択肢を並べる | `d` |
| `here [人物の id …]` | 今いる所と日数。id を渡すと、その人物の居場所と好感度 | `here 53` |
| `s 'JSON'` | 遊びの状態を書き換える（`setstate.py`）。`law`（土地の id ごとの手配度）/ `gold` / `affinity`（人物の id ごとの好感度）/ `elapse`（日数を進める）/ `save`（保存する） | `s '{"law": {"6": -5}, "save": true}'` |
| `m MOD 定数 値` | 動いている MOD の定数（設定値）を書き換える。MOD はフォルダ名の一部でよい | `m 314_ COACH_PRICE 50` |
| `a 文` | 入力欄に書いて送り、返事を待つ（会話の発言・自由行動） | `a 'いつも助かっている'` |
| `tx 語 …` | 画面の本文から、語を含む行を拾う（スクリーンショットに写らない上の行も読める） | `tx 剥がされ しくじ` |
| `shot 名前` | ウィンドウのスクリーンショットを `out/drive/名前.png` に撮る | `shot 会話の後` |

`m` の値は JSON として読み、読めなければ文字列になる。
`None` を入れたいときは `null` と書く（`None` と書くと文字列の `'None'` が入る）。
`m` で変えた値は注入し直すと元に戻る。
注入し直しても残したいときは `modsettings.py` を使う。

## シェルスクリプト

| ファイル | すること |
|---|---|
| `backup.sh [名前]` | セーブ・世界の骨格（`world_data.json`）・`state\` を `out/backup/<名前>_<日時>/` へコピーする。立ち絵のフォルダはコピーせず、名前の一覧だけ記録する。`state\stable_diffusion\models\`（画像生成のモデル、数 GB。v1.18.0 までは `state\models\`）はコピーしない |
| `relaunch.sh [restore] [title]` | ゲームを閉じて起動し直し、注入・タイトル画面・世界の一覧・遊べる画面を順に待つ。`restore` と `title` は両方付けてよい（順は問わない）。知らない引数は、ゲームを閉じる前にエラーで止まる。注入は GUI と同じく、ゲームの Python の初期化とウィンドウの出現を待ってから流す（`watcher.py --once`）。`restore` を付けると、起動の前にバックアップへ戻す。`title` を付けるとタイトル画面で止め、世界は選ばない（キャラのまだ居ない世界へ進むとき）。世界を選ぶ前に、ローダの再適用の終わりを `wait_boot_settled` で待つ（再適用の間はフックが抜けていて、MOD の施設の中のセーブを読むと落ちる） |
| `reload.sh` | ゲームを閉じずにタイトル画面へ戻り、同じ世界を読み直す（約9秒）。保存とロードをまたいで値が残るかの確認に使う |
| `bulk.sh` | ゲームを起動し直して、`IML_DRIVE_WORLD` の世界の一括生成を始める。進みは `out/world_bulk.log` |
| `waitchoice.sh 文字 [秒]` | その選択肢が並ぶまで待つ（`w` の中身）。終了コードは 0 並んだ / 1 時間切れ / 2 ゲームオーバー / 3 別の画面で落ち着いた |
| `nav.sh` | 上のコマンドを読み込む |
| `common.sh` | ほかのシェルスクリプトが読む共通部分。直には動かさない |

`relaunch.sh restore` が `state\` から戻すのは、試した世界の記録（`<世界>.json`・`<世界>.jsonl` など名前の後ろが `.` のものと、周回の `<世界>×<主人公>.json`）だけ。
ほかの世界の記録は、バックアップの後に別のセッションが遊んでいても触らない（名前が似た世界も、前方一致では拾わない）。
世界をまたいで1つのファイル（`state\city_case.json` など）も戻さない。
`relaunch.sh restore` は、バックアップの後にできたものを消さずに `out/backup/test_leftovers/` へ移す。
移すのは、バックアップの時に無かった立ち絵のフォルダと、バックアップの後にできた `state\` のファイル。

## ゲーム内スクリプト

```sh
python tools/drive/drive.py <ファイル> --args '<JSON>' --wait <秒>
```

| ファイル | ARGS | すること |
|---|---|---|
| `ready.py` | `world` | 今どの段階か（title / worlds / playing / gameover / busy） |
| `press.py` | `text` | 画面の選択肢を1つ押す |
| `choices.py` | | 画面とデータの選択肢、手が空いているかのフラグ |
| `clicktext.py` | `texts`・`contains`・`pause` | 選択肢の欄の外の文字（タイトル画面・世界のカード）を押す。一覧の中のカードは、画面の中ほどまで送ってから押す |
| `setstate.py` | `law`・`gold`・`affinity`・`elapse`・`save` | 遊びの状態を書き換える |
| `where.py` | `npcs` | 今いる所・日数・会話の相手・手待ち、並べた人物の居場所と好感度 |
| `texts.py` | `contains`・`last` | 画面の本文から語を含む行を拾う |
| `totitle.py` | | 閉じずにタイトル画面へ戻る（`reload.sh` が使う） |
| `autoplay.py` | `prefer`・`avoid`・`stop`・`steps`・`timeout` | 手が空くたびに選択肢を選んで進める（戦闘は攻撃）。ゲームの中で回すので押す間が空かない。依頼の中から始めたら、依頼を出たところで止まる。依頼1件を `--wait 1500` で |
| `talkto.py` | `npc` | 人物に話しかけて会話を始める（ゲーム自身の `ConversationStartManager`）。一覧に出ない相手（仲間が1人だけのときの仲間など）に |
| `setmod.py` | `mod`・`name`・`value` | MOD の定数を書き換える |
| `act.py` | `text`・`timeout` | 入力欄に書いて送り、手が空くまで待つ |
| `trade.py` | `do`（open / close / status / prices / shop） | 売買の画面。`prices` は手持ちの品の売値を、`shop` は棚の品の買値を、値段の計算のステップごとに並べる |
| `sell.py` | `item` | 開いている売買の画面で、手持ちの品を1つ売る。空きの探し方と掴む位置は `buy.py` と同じ |
| `buy.py` | `item` | 開いている売買の画面で、店の棚の品を1つ買う（手持ちの空いたマスへ落として「買う」を押す）。空きは品の大きさで探し、品の真ん中を掴む（2x2 の品は左下のマスを掴むと動かない） |
| `steal.py` | `mode`・`enter` | `336_crime_overhaul` の店で盗む（乱数をその間だけ固定する）。問い合わせるのは手持ちの空きに入る品で、売買の画面・「盗む」・確認の画面が出るのを待つ。出なければ書いて画面を閉じる |
| `incident.py` | `kind`・`area`・`elapse`・`force` | `338_town_incidents` の出来事を、決めた街（id か名前。省くといまいる街）に決めた種類で起こす。次の1回の抽選だけ候補を絞り、日数を送る。`force` でその街の収まった後の休みを外す |
| `typein.py` | `fields` | 入力欄に文字を書く（押さない）。欄は `hint_text` の一部で選ぶ（世界を作る画面の「名前」「概要」など） |
| `clickimage.py` | `image` | 文字の無い画像のボタンを、画像のファイル名の一部で押す（キャラを作る画面のランダム作成のボタン `dice_1` など） |
| `settingwindow.py` | `press` | ゲームの設定の画面（歯車）を開いて中のボタンを並べ、`press` の文字のボタンを押す（「画像の再生成(img2img)」など） |
| `screenwait.py` | `leave`・`texts`・`enabled`・`timeout` | 遊ぶ画面の手待ちで見分けられない段階を待つ。画面の名前が変わる・文字が見える・ボタンが押せるようになる、のどれか |
| `closemodals.py` | | 開いている画面（ModalView）をすべて閉じる |
| `screensleft.py` | `do`（open / check） | 世界を読み直した後に、前の画面をメモリに持ち続けている MOD を探す。`open` で画面を一通り開き、`reload.sh` で読み直し、`check` で画面の数と持ち主を見る。画面の部品を持つ MOD を足した・直したときに使う |
| `modwindows.py` | `keys`・`prefix`・`out` | MOD の一覧の画面を `keys` の順に開いて撮る |
| `facilities.py` | | 今いる土地の区画と施設を並べる |
| `equipped.py` | | 主人公の持ち物と装備を鍵つきで並べる |
| `hoveritem.py` | `name` | 持ち物の品にマウスを載せ、詳細の箱の位置と大きさを書く |
| `makeitem.py` | `from`・`key`・`set`・`attrs` | 手本の品の内容を写して、主人公の持ち物に新しい品を作る。`from` は手本の鍵（`equipped.py` で見る） |
| `setitem.py` | `key`・`set`・`attrs` | 主人公の持ち物の品の値を書き換える |
| `imagepick.py` | `jobs` | 分類と外見文の組ごとに、ゲームが選ぶ品の絵を並べる。選んだ理由は `out/item_image.log` に出る |
| `craftbench.py` | `drag`・`back`・`click`・`hover`・`hold`・`text`・`ask`・`choose`・`make`・`again` | `352_craft_overhaul` の作業台を動かす。品の移動は本物のタッチを送る |
| `forgebench.py` | `list`・`drag`・`back`・`click`・`hold`・`unhold` | `351_blacksmith_overhaul` の鍛冶場を動かす |
| `llmstub.py` | `mod`・`off` | その MOD からの LLM の呼び出しを止める（答えなしとして返す）。`off` で戻す |

### 世界とキャラを作る

```sh
sh tools/drive/relaunch.sh title
python tools/drive/drive.py clicktext.py --args '{"texts":["世界","世界を生成する"]}'
python tools/drive/drive.py typein.py --args '{"fields":{"名前":"<世界の名前>","概要":"<世界の概要>"}}'
python tools/drive/drive.py clicktext.py --args '{"texts":["生成する"]}'
python tools/drive/drive.py screenwait.py --args '{"texts":["<世界の名前>'"'"'を生成し保存しました"],"timeout":1500}' --wait 1550
# 題の画面へ戻り「開始する」。世界の一覧が出るのを待ってから札を押す（続けて押すと切り替わる途中で届かない）
python tools/drive/drive.py clicktext.py --args '{"texts":["戻る","戻る","開始する"]}'
python tools/drive/drive.py screenwait.py --args '{"texts":["<世界の名前>"],"timeout":30}'
python tools/drive/drive.py clicktext.py --args '{"texts":["<世界の名前>"]}'
python tools/drive/drive.py clickimage.py --args '{"image":"dice_1"}'
python tools/drive/drive.py screenwait.py --args '{"enabled":"人生を始める","timeout":500}' --wait 520
python tools/drive/drive.py clicktext.py --args '{"texts":["人生を始める"]}'
```

- `typein.py` は世界を作る画面が出きってから流し、返事が `field '名前': 1 hit(s)` と `field '概要': 1 hit(s)` の両方であることを確かめてから「生成する」を押す。画面が出きる前に流すと欄が空のまま生成が走り、ゲームが自前の名前と概要で世界を作る
- 世界の生成は終わっても画面が変わらない。同じ画面に「世界'<名前>'を生成し保存しました。」が出るのを待つ（約3〜4分）
- 世界の名前は、生成した世界の `saves\` と `worlds\` のフォルダ名になる。キャラを作った後は `IML_DRIVE_WORLD` に入れれば `relaunch.sh` が使える
- ランダム作成は名前・出自・外見・能力・立ち絵を作る。押せるようになった「人生を始める」で始まる

### ゲーム内スクリプトを足すとき

```python
def main(say):
    say("今の所持金 {}".format(app().player.gold))
```

- `def main(say):` を書く。`say(文字)` で結果に1行書く
- 動かす前に `lib.py` の部品（`app()` / `hud()` / `press_choice()` / `choices()` / `click()` / `find()` / `mod()` など）と、`--args` の辞書 `ARGS` が使える状態になっている
- 何フレームか待ってから結果を書くときは、ファイルに `KEEP_OPEN = True` を置き、終わりに `say("<done>")` を書く
- 一度きりの調べ物は `out/drive/` に置いて動かしてよい（git の外）。続けて使うものだけここに置く

## 外部ツール（ゲームの外で動く）

| ファイル | すること |
|---|---|
| `toolshot.py MOD タブ [--out] [--frame 見出し] [--size 幅x高さ]` | MOD の設定画面を道具の `main()` から開き、指定のタブ（名前か番号）を選んで撮る。`--frame` は見出しにその文字を含む枠までスクロールする。タブの無い画面は `0` で全体を撮る。`check_tool_screens.py` は最初のタブしか撮れない |
| `modsettings.py MOD show / set 名=値 … / reset` | `settings/mod_settings.json` の MOD の欄を書き換える。次の注入から効き、注入し直しても残る。試し終えたら `reset` |
| `records.py manager [-n 件] [--system]` | ゲームが残した LLM の入出力の記録を新しい順に読む。`out/drive/records_<manager>.txt` にも書く |

## 気をつけること

- 遊んでいるセーブで動く。手配度・所持金・仲間・依頼を書き換えた結果は、ゲームが行動のたびに保存する。試した後は `relaunch.sh restore` で戻す
- バックアップに立ち絵の画像は入らない。バックアップの前から居る人物（主人公を含む）の立ち絵を試しで描き直すと、元の画像には戻らない
- 待ちは画面の状態で決める（`w` / `relaunch.sh` / `reload.sh` は画面を見て進む）。決め打ちの `sleep` で待たない
- ゲーム内スクリプトから、ゲームのマネージャの `execute` を直に呼ばない（固まったことがある）。進めたい段階は、ボタンを押して進める
- ゲームが2つ動いているときは、`drive.py` はどちらにも流さずに止まる
- スクリプトで作った状態（会話を経ずに仲間へ入れる、など）は、ふつうに遊んでも辿り着けないことがある。そこで出た不具合は、ふつうの遊び方で同じ状態になるかを先に確かめる
- 設定の額を変えて試すとき、額によってはゲーム自身の処理が先に動き、MOD の処理を通らない（所持金が足りない断りなど）
- 同じ作業フォルダで別のセッションがゲームを動かしていることがある。ゲームが知らないうちに閉じられていたら、まずそれを疑う
- 結果のファイル・スクリーンショット・押す前の画面の記録は `out/drive/` に置く（git の外）
