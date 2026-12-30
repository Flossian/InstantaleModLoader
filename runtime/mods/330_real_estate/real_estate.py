# -*- coding: utf-8 -*-
r"""機能追加: 家を借りる・買う。役場で契約すると、その土地に自分の家が建つ。

素のゲームでプレイヤーが腰を落ち着けられる場所は宿屋だけで、
泊まるたびに宿代と30日を払い直す。荷物を置く場所も無い。
この MOD は役場（`administrative_office`）の選択肢に、家を借りる・買うための窓口を1つ足す。

    [役場]  労働の募集をみる / 市民権の発行 / 家を借りる・買う / 出る
                                    ↓
            借りる(1,600G・480日) / 建売を買い取る(30,000G) / やめる
                                    ↓
            街の入口に建物が1軒増える

    [入口]  中央居住区 / 外縁スラム / 借りている家 ←ここ / 街を出る
                                    ↓
    [家]    滞在する / 保管庫をあける / 家から出る

繋ぐ先はその土地の入口（`Node.entrance_facility`）。
街に着いて最初に立つ場所で、区画（`ward`）はその先にある。

## 建物はローダが持つ（`modfacility`。TECH.md §5.8）

**ゲームが移動の一覧を組むとき、実行時の `Facility.connections` は読まれない。**
足した家は素データ（`world_dict` / `save_data_dict`）に無いので、
繋ぎ先の画面にも、建物の中にも、ゲームは何も並べなかった
（入ること自体は `MovePhaseManager` でできる。例外も出ない。VERIFICATION.md §3.62）。
GAME.md §2.28 の、遊んでいる最中に生まれた施設の売買が `KeyError` で落ちるのと同じ側面で、
ゲームは施設を素データから引き直している。

だから道も、中の選択肢も、出口も MOD 側が出すことになる。
その肩代わりは**ローダが引き受ける**（`modfacility`）。
建てる・壊す・控える・建て直す・道と出口を出す・背景を呼ぶ・
保存の直前に立ち位置と選択肢を検める、までがあちらの仕事。

    modfacility.register(OWNER, facility_id=…, fields=…, choices=…, hide=…, on=…)
    modfacility.spawn(app, facility_id, area_id)

この MOD が宣言するのは、ここにしか決められないものだけ
（建物の中で何ができるか・何を描くか・中のまま保存してよいか）。

建物の中でできるのは3つ。

* **滞在**   宿屋の宿泊と同じ経路（`VacationStartManager`）。
             休養・訓練・労働・物乞いの活動がそのまま選べて、**宿代は取られない**。
             社交（他者と交流）とアイテム作成は出さない（`HIDDEN_ACTIVITY_CLASSES`）
* **保管庫** 店の売買と同じ2枚並びの窓。預けた品はプレイヤーの持ち物から外れる

## 建物はセーブに焼かない

足すのは実行中の `Area` / `Node` / `Facility` だけで、
`world_data.json` にも `savedata.json` にも施設は書かない（TECH.md §3.11）。
**MOD を外せば街は素に戻る。**

控えは2つに分かれる。

    state\real_estate\<世界名×主人公名>.json    契約（いつまで・いくら・管理人・保管庫の中身）
    state\modfacility\<世界名×主人公名>.json    建物そのもの（素データと置き場所）
    state\modnpc\<世界名×主人公名>.json         管理人の実体（会話の記憶・置き場所）

施設 id はローダの名前空間（`mod:330_real_estate:<土地 id>`）で、
ゲームの採番台帳（`index['facility']`）を進めない。
土地ごとに1軒なので、土地の id をそのまま鍵にしている。

## 建物には管理人（大家）が1人居る

契約1つにつき人物を1人決め、滞在のあいだその人を建物の主にする。
立場は契約の種類で呼び分ける。賃貸なら大家、建売なら雇われた管理人。
素性は契約を結んだ1回だけ生成 AI に作らせ、**契約の控えに持つ**（`landlord.py`）。

**実体はローダの `modnpc` に預ける**（TECH.md §5.7）。
名簿に居る人物はゲームの保存が居場所の `.id` を読むので、保存の直前に引き上げる仕掛けが要る。
それを持っているのはローダのほうで、こちらで同じものを作らない
（自前で名簿へ足すと、滞在が始まった直後の保存で落ちる。VERIFICATION.md §3.62）。

**「会話する」の一覧には出さない**（`place(listed=False)`）。
自分の家に他人が住んでいるように見えるため。
素のゲームの名簿は「居る人は必ずどこかの施設に立っている」形で、居場所を持たない人物は1人も居ない
（実セーブ7世界・620人。同 §3.62）。`modnpc` の人物はそもそもセーブに入らないので、その形は崩れない。

主を据えるのは、ゲームの宿泊が**主を世界の名簿から引く**ため
（主のいない施設で起こすと `KeyError: None` で落ちる。同 §3.62）。
据えたままにしてよく、外すのは契約が切れたときだけ（`seat_keeper` / `drop_keeper`）。
役場の役人を主に借りると、宿の主人を見る MOD がその役人を宿の主人と読む（同 §3.62）。
役人を借りる道は、管理人が組めなかったときの逃げ道として残してある。

契約が切れる・解約する・建物を壊すときは、控えからその人も落とす。

## 保管庫の中身は控えに持つ

保管庫の窓の右に立つのは**その建物の管理人**（窓の見出しもその人の名前）。
ただし**預けた品はその人の持ち物に住まわせない**。
`modnpc` は保存のたびに MOD の NPC の持ち物まで控えるので、
そこへ置くと 330 の控えと二重になり、ロードのたびに品が増える。

預けた品はセーブと同じ形の辞書にして 330 の控えへ落とし、
窓を開くたびに管理人へ作り直し、窓を閉じるときに控えへ写して手元から外す。
管理人が引けないときは、その窓の間だけ生きる持ち主を立てる。中身は `storage.py`。

預けた瞬間にプレイヤーの持ち物から品が消えるので、**その場で `save_game` を呼ぶ**。
呼ばずに落ちると、控えにも持ち物にも同じ品が居る状態でセーブが残る（品が増える）。

## 家賃と期限

賃貸の1期は**宿泊 `RENT_STAYS` 回ぶん**（`lease_days(app)`。既定4回）。
1回ぶんにすると宿に泊まり直すのと変わらないので、まとめて借りる形にしてある。

宿泊1回の長さは**ゲームの宿屋と同じ**（自分の家の滞在も同じ長さ）。
素のゲームは3ヵ月から年齢で伸びる変動式で、
`315_vacation_custom` を入れていればその設定が効く。
どちらも自分では決めず、**ローダの窓口に聞く**（`durations.inn_stay`。
変える MOD が入っていればその答え、無ければゲームの式。TECH.md §3.3.2）。
窓口は月数と日数の両方を返すので、賃貸の1期もそこから数える
（月数×30 とは限らない。315 の週単位は月数1のまま7日しか進めない）。

宿屋の部屋の選択肢から観測した月数は答えにしない。
観測は**部屋の一覧を出したときにしか更新されない**ので、設定を変えても古いまま残る
（VERIFICATION.md §3.62 #11）。
`1ヵ月` と `1週間` はどちらもゲームに渡る月数が 1 なので、
「月数が変わったら測り直す」という見張り方でも見分けられない。

観測そのものは残してあり、窓口と食い違ったら1度だけ書く
（窓口に出さずに長さを変えている MOD が居る、という手掛かりになる）。
観測に `VacationStartManager.__init__` は見ない。
MOD が自分で起こす滞在（`331_facility_investment` の「無料で泊まる」や、この MOD の
家の滞在）も同じ入口を通るので、よその MOD の都合の月数を宿屋の値として拾ってしまう。
部屋のボタンはゲームだけが組む。

契約の周期は**結んだ時点の長さで固定**する。
年を取って宿泊が伸びても、いま借りている契約の期限は動かない。
日付が進むのは `elapse_days` の1箇所だけなので（GAME.md §2.16）、そこを包んで期限を見る。

    払えた     期限を `term` 日延ばす。移動や宿泊で何期ぶんか飛んだときはまとめて払う
    払えない   契約が切れる。建物は取り壊し、保管庫の中身は役場が預かる

預かった品は、どこの役場でも引き取り料を払えば戻る。
建売（`owned`）には期限も家賃も無い。

**精算は滞在の外でだけ行う。**
自分の家の滞在は `VacationStartManager.execute` の中で暦を進めるので、
その最中に来た期限は見送り（`rent_pending`）、滞在が終わってから1回で払う。
宿代の前払いと同じ区間で金を動かさないため。
宿屋の宿泊も同じ `execute` の中で暦を進め、宿代を引くのはその後（GAME.md §2.17）。
こちらは `execute` を抜けるまで見送り、宿代を引かれた後の所持金で払えるかを見る。

**プレイヤーが建物の中に居るあいだは取り壊さない**（出口の無い施設に立たせないため）。
その場合は次に外へ出たときに壊す。

## 自前のクラス名を `PhaseSpec` に書かない

ボタンはセーブに焼かれうる（GAME.md §2.2）。無害な既存クラスを持たせ、
押下は `on_button_press` を包んで印（`mod_real_estate`）で横取りする。
"""

import datetime
import os
import sys
import time

from instantale_modloader import (choices, confinement, durations, frames, holdings, i18n, llm, loads, modfacility,
                                  modnpc, prices, prompts, saves, saving, stays, twin_windows, ui)
# 関数の中で `items` を控えの辞書の名前に使っているので、別名で読む。
from instantale_modloader import items as loader_items
from instantale_modloader.state import (UNKNOWN_WORLD, WorldStore, other_save, playthrough_key,
                                        playthrough_key_of_dict, world_of_key)
from instantale_modloader.state import ordered as ordered_keys

from . import history, landlord, storage

t = i18n.translator(__file__)


LOG_BASENAME = "real_estate.log"

#: `modfacility` に名乗る持ち主。控えの中でこの MOD の建物を束ねる鍵になる。
OWNER = "330_real_estate"


def main_module():
    """ゲーム本体のモジュール（`instantale.py`）。"""
    return sys.modules.get("__main__")

#: 世界ごとの控え `state\real_estate\<世界名>.json`。
STATE_DIRNAME = "real_estate"

#: 契約と保管庫の履歴 `<世界名×主人公名>.history.json`（`history`）。
HISTORY_SUFFIX = ".history.json"

#: 控えの置き場（`sys` の属性名）。注入し直しをまたいで残す。
STATE_STORE_ATTR = "__instantale_real_estate_store__"

#: 押下を横取りするための印。他の MOD と別のキーにすること。
MARK = "mod_real_estate"

#: 役場の窓口の画面の名前（窓口 `choices` の MOD だけの画面）。
OFFICE_SCREEN = "office"

#: 役場の `facility_type`（実セーブで確認。GAME.md §2.7）。
OFFICE_FACILITY_TYPE = "administrative_office"

#: 宿泊の入口。実測の署名は `(app, months, quality)`（GAME.md §2.17）。
STAY_CLS = "VacationStartManager"

#: 宿泊を終える側。引数は `app` だけ。
END_CLS = "VacationEndManager"

#: 滞在の活動。1つ終えたらその滞在は終わり（1泊＝活動1回。GAME.md §2.17）。
#: 社交だけは2段（`VacationSocializeManager` → `...ResolveManager`）なので、
#: 締めるのは後段だけにする。前段で締めると相手との場面が来ない。
#: クラス名 → ログに書く活動の名前。
ACTIVITY_CLASSES = {"VacationRestManager": "rest", "VacationTrainManager": "train",
                    "VacationLaborManager": "labor", "VacationBeggingManager": "begging",
                    "VacationSocializeResolveManager": "socialize"}

#: 社交の入口。
SOCIALIZE_CLS = "VacationSocializeManager"

#: 宿泊の活動に並ぶ `アイテム作成`。
#: このビルドでは**ゲームの未実装の置き場所**が載っている（押しても何も起きない）。
#: `ItemCraftManager` は別に在るが、宿泊の活動からは呼ばれない
#: （実測。宿屋でも自分の家でも同じクラス。VERIFICATION.md §3.62）。
CRAFT_CLS = "NotImplementedManager"

#: 自分の家の滞在では出さない活動（VERIFICATION.md §3.62）。
#:
#: 社交   … 誰と会うかはゲームが決め、自分の家ではその場面が成り立たなかった
#: 作成   … 押しても何も起きないボタン。自分の家の画面はこの MOD が出しているので並べない
#:
#: 宿屋の側には触らない（落とすのは自分の建物での滞在の最中だけ）。
HIDDEN_ACTIVITY_CLASSES = (SOCIALIZE_CLS, CRAFT_CLS)

#: 会話の一覧の入口。
TALK_CLS = "DisplayTalkChoice"

#: 家の中では出さないゲームの選択肢（`modfacility` の `hide`。TECH.md §5.8）。
#:
#: 主を据えるとゲームが `会話する` を出すが、**管理人はその一覧に出さない人**なので
#: （`place(listed=False)`）、誰も並ばない選択肢が家に残る。
#: 大家とは話さない（管理人の存在自体を公開していないため）。
HIDDEN_HOME_CLASSES = (TALK_CLS,)

# ---------------------------------------------------------------- 設定（mod.json）
# ここの定数だけが GUI から変えられる（ローダは入口モジュールのグローバルへ書き込む）。
# `landlord.py` / `storage.py` へ移さないこと（TECH.md §3.8）。

#: 家賃。**1期ぶん**。期間は `RENT_STAYS` 回ぶんの滞在と同じ日数。
RENT_PRICE = 1600

#: 賃貸の1期は滞在の何回ぶんか。
#: 1 にすると宿屋の1泊と同じ長さになり、借りる意味が薄い（既定は4）。
RENT_STAYS = 4

#: 建売の価格。買い切りで、以後の家賃も期限も無い。
PURCHASE_PRICE = 30000

#: 期限が来たら所持金から家賃を引いて契約を延ばす。
#: 切ると、期限が来た時点で必ず契約が切れる。
AUTO_RENEW = True

#: 契約の残りがこの日数を切ると1行知らせる。0 で知らせない。
NOTICE_DAYS = 7

#: 期限切れで役場が預かった品を引き取るときの料金。
RECLAIM_FEE = 2000

#: 保管庫を世界で1つにする。
#: 切ると建物ごとに別の保管庫（既定）。
STORAGE_SHARED = False

#: 滞在の部屋の等級。ゲームの宿屋と同じ語彙（GAME.md §2.17）。
STAY_QUALITY = "private_room"

#: 管理人（大家）を誰が作るか。`llm` はゲームと同じ生成 AI に1回だけ聞く
#: （契約を結ぶときだけ。数秒）。`table` は `landlord.KEEPER_POOL` の12人から選ぶ
#: （待ち時間ゼロ、名前は使い回し）。
KEEPER_SOURCE = "llm"

#: 借りた物件の名前。
RENT_NAME = "借りている家"

#: 買った物件の名前。
OWNED_NAME = "自分の家"

#: 物件の名前の既定（設定の既定値と同じ原文）。控えと建物の名前は原文のまま持ち、
#: 画面に出す所で、既定のままのときだけ今の言語に引く（`shown_house`。TECH.md §5.17）。
DEFAULT_RENT_NAME_TEXT = i18n.mark("借りている家")
DEFAULT_OWNED_NAME_TEXT = i18n.mark("自分の家")

# ---------------------------------------------------------------- 文言
#: 役場に足す選択肢。
#: 「物件を扱う」だと 331 の出資（店を建てて売上を得る）とも読めた
#: ので、**自分が住む家の話だと分かる文言**にした。
OFFICE_LABEL = i18n.mark("家を借りる・買う")
RENT_LABEL = i18n.mark("借りる({price}G・{days}日)")
BUY_LABEL = i18n.mark("建売を買い取る({price}G)")
STATUS_LABEL = i18n.mark("契約を確かめる")
RELEASE_LABEL = i18n.mark("解約する")
RECLAIM_LABEL = i18n.mark("預かり品を引き取る({price}G)")
#: ゲームと同じ字のボタン。ゲームの表で引く（`i18n.game`）。
CANCEL_LABEL = "やめる"

#: 建物に足す選択肢。
STAY_LABEL = i18n.mark("滞在する")
STORAGE_LABEL = i18n.mark("保管庫をあける")
#: 建物の出口。ゲームの `出る` と別の文言にしてある。
#: 同じ文言だと、印を失った残骸（セーブから戻ったボタン）を掃除で見分けられず、
#: 押しても何も起きない `出る` が画面に残る。
LEAVE_LABEL = i18n.mark("家から出る")
#: 滞在を締めるときに `process_choice` へ渡す文言（ゲームの `宿泊を終える` と同じ）。
END_LABEL = "宿泊を終える"

#: 印を失った残骸を文言で見分けて掃除するための前方一致
#: （`ui.Screen.prune_stale`。GAME.md §2.2）。
#: **この MOD にしか無い文言だけ**を並べること（`やめる` のような共通語を入れると
#: 他の MOD の確認画面を消す）。
OUR_LABEL_PREFIXES = (OFFICE_LABEL, "借りる", "建売を買い取る",
                      STATUS_LABEL, RELEASE_LABEL, "預かり品を引き取る",
                      STAY_LABEL, STORAGE_LABEL, LEAVE_LABEL)

#: 掃除の前方一致に訳も足すための原文（`our_labels`）。埋め所の手前までを前方一致の鍵にする。
LABEL_TEMPLATES = (OFFICE_LABEL, RENT_LABEL, BUY_LABEL, STATUS_LABEL, RELEASE_LABEL,
                   RECLAIM_LABEL, STAY_LABEL, STORAGE_LABEL, LEAVE_LABEL)

#: 世界で1つの保管庫にしたときの、窓の見出し。
STORAGE_NAME = i18n.mark("保管庫")

#: 2枚並びの窓の右の見出し（ゲームの字）。英語表示ではゲームの訳になる。
INVENTORY_TEXT = "所持品"

#: 「家と施設」のカードの品の数と、空のときの字。
ITEM_COUNT_TEXT = i18n.mark("{count}品")
EMPTY_TEXT = i18n.mark("空")

#: 建物の説明（街の中でこの建物を選んだときの情景の素）。
RENT_DESCRIPTION = "借り受けた小さな家。家財は少ないが、鍵は自分が持っている。"
OWNED_DESCRIPTION = "買い取った家。狭くはあるが、ここは間違いなく自分の場所だ。"
#: 建物の説明の言語ごとの形（言語コード → (賃貸, 建売)）。ゲームのプロンプトに載るので、層を積むときのプロンプトの言語の文。
#: 表に無い言語は英語の文（`landlord.form_of`。前の版は日本語の文）。
DESCRIPTIONS = {
    "ja": (RENT_DESCRIPTION, OWNED_DESCRIPTION),
    "en": ("A small rented house. There is little furniture, but you hold the key yourself.",
           "A house you bought outright. It is cramped, but this is without a doubt your own place."),
}

SIGNED_TEXT = i18n.mark("{area}に{name}を構えた。")
#: 契約した直後に続けて出す一文（管理人が立てられたときだけ）。
KEEPER_TEXT = i18n.mark("{keeper}が{role}として鍵を預かっている。")
RENEWED_TEXT = i18n.mark("{name}の家賃 {price}G を納めた。")
NOTICE_TEXT = i18n.mark("{name}の契約はあと{days}日で切れる。")
LAPSED_TEXT = i18n.mark("家賃を払えず、{area}の{name}を引き払うことになった。")
#: 閉じ込められている間（牢の中など。ローダの窓口 `confinement`）に借りている家があったとき。
CONFINED_TEXT = i18n.mark("身動きが取れないうちに、{area}の{name}の契約は打ち切られた。")
SEIZED_TEXT = i18n.mark("保管庫にあった{count}点は役場が預かっている。")
RELEASED_TEXT = i18n.mark("{area}の{name}を引き払った。")
RECLAIMED_TEXT = i18n.mark("役場から{count}点を引き取った。")

#: 滞在の描写をゲームが AI に頼むとき、**どこに泊まったかは渡らない**。
#: 頼み文は「このエリアで数ヵ月の宿泊をし」で、あとはエリアの一覧が続くだけ
#: （GAME.md §2.17）。
#: 街に自分の家が建つと、読み手はその一覧から自分の家を選び、
#: 宿屋に泊まったのに自宅で過ごした話になる（VERIFICATION.md §3.62）。
#: こちらが持ち込んだ取り違えなので、**自分の家がある街の滞在の頼み文にだけ**1文を足す。
#: 足す文は頼み文の言語の文にする（`lang/<言語>.json`。表に無い言語は英語。TECH.md §5.17）。
#: `SCENE_HEAD` は足し済みかの印で、2つの文の頭（英語の文も同じ頭で始める）。
SCENE_HEAD = i18n.mark("※今回の")
INN_SCENE_TEXT = i18n.mark("※今回の宿泊先はこのエリアの「{place}」である。{name}の家「{home}」ではない。")
HOME_SCENE_TEXT = i18n.mark("※今回の滞在先は{name}自身の家「{home}」である。宿屋ではない。")
#: 足す文の主人公の名前が引けないときの語。
SCENE_PLAYER = i18n.mark("プレイヤー")

#: 足す位置（ゲームがエリアの一覧を並べる前）と、滞在の頼み文だと見分ける語。
#: 見分けが外れて別の頼み文に足すより、足しそこねるほうがまし。
#: 位置の目印の今の言語の形はローダが地図から引き直す（`prompts.candidates`。TECH.md §5.18）。
#: 見分ける語は言語ごとの照合の語（`t.pick` で引く。英語は英語のゲームの5つの頼みの文の語）。
SCENE_MARK = "【エリアの構造】"
SCENE_HERE = "このエリア"
SCENE_WORDS = ("宿泊", "休暇")
SCENE_HERES = {"ja": SCENE_HERE, "en": "this area"}
SCENE_WORDS_BY_LANGUAGE = {"ja": SCENE_WORDS, "en": ("staying", "vacation")}

#: 管理人を作らせる頼み文の名前（`output_data\<世界>\<PC>\<この名>\N.json` に残る）。
KEEPER_MANAGER = "mod_real_estate_keeper"
#: 待つ秒数。契約を結ぶ操作の中で1回だけ呼ぶ。返らなければ表の人で立てる。
KEEPER_TIMEOUT = 90


#: 文言の穴を埋める。埋められない穴はそのまま残す（文言は設定から来うる）。ローダの `frames.safe_format`。
_fmt = frames.safe_format


def _price_of(kind):
    """その契約の値段。1期ぶんの家賃、または建売の価格。"""
    if kind == "owned":
        return int(PURCHASE_PRICE)
    return int(RENT_PRICE)


def _name_of(kind):
    if kind == "owned":
        return (OWNED_NAME or "").strip() or "自分の家"
    return (RENT_NAME or "").strip() or "借りている家"


def house_in(name, lang):
    """物件の名前の、言語 `lang` の形（`shown_house` と同じ判断。`lang` を省けば画面の言語）。

    建物の名前と管理人の素データはゲームの画面とプロンプトに載るので、建てた時の言語の呼び名で渡す。
    原文のまま渡していたころは、英語のゲームで街のボタンに `自分の家` が出て、
    表から作った管理人の紹介にも `The caretaker of 自分の家` と入った（2026-12-08 の実機）。
    言語を指定して表を引く（`t.lookup`）。`i18n.override` はプロセス全体に効き、ほかのスレッドの訳まで替わるので使わない。
    """
    if not lang or lang == i18n.locale():
        return shown_house(name)
    if name in (DEFAULT_RENT_NAME_TEXT, DEFAULT_OWNED_NAME_TEXT):
        return t.lookup(name, lang)
    return name


def shown_house(name):
    """物件の名前の画面の形。既定の呼び名（原文）のときだけ今の言語に引き、手で付けた名前は書いたまま。"""
    if name in (DEFAULT_RENT_NAME_TEXT, DEFAULT_OWNED_NAME_TEXT):
        return t(name)
    return name


def our_labels(app=None):
    """残骸の掃除に使う前方一致（窓口 `choices` の `labels`）。

    原文の並びに、今の言語と英語の訳の埋め所の手前までを足す（英語で焼かれたボタンも外す）。
    """
    found = list(OUR_LABEL_PREFIXES)
    for lang in (None, "en"):
        for template in LABEL_TEMPLATES:
            head = t.lookup(template, lang).split("{", 1)[0]
            if head and head not in found:
                found.append(head)
    return tuple(found)


def scene_mark_in(text, lang="ja", manager=None):
    """滞在の描写の頼み文 `text`（言語 `lang`）の、1文を足す位置の目印の形。滞在の頼み文でない・足し済みなら None。

    日本語は前の版と同じ見分け方（目印・「このエリア」・宿泊か休暇の語があり、`SCENE_HEAD` が無い）。
    ほかの言語は目印の形を `prompts.candidates` で引き、見分ける語を `t.pick` で引く（表に無い言語は英語の語）。
    """
    if not isinstance(text, str):
        return None
    if not lang or lang == "ja":
        forms = [SCENE_MARK]
    else:
        forms = prompts.candidates(SCENE_MARK, lang, manager, exact=True)
    mark = next((form for form in forms if form in text), None)
    if mark is None or t.pick(SCENE_HERES, _lang=lang or "ja") not in text \
            or t(SCENE_HEAD, _lang=lang or "ja") in text \
            or not any(word in text for word in t.pick(SCENE_WORDS_BY_LANGUAGE, _lang=lang or "ja")):
        return None
    return mark


def _description_of(kind, lang="ja"):
    """建物の説明。`lang` はプロンプトの言語（省けば日本語。表に無い言語は英語）。"""
    rent, owned = landlord.form_of(DESCRIPTIONS, lang)
    return owned if kind == "owned" else rent


def _is_lease(record):
    if not isinstance(record, dict):
        return False
    return record.get("kind") == "rent"


#: 前に書いていて、いまは誰も読まない控えの項目。書くときに落とす（MOD が足したものは MOD が片付ける）。
RETIRED_KEYS = ("stay_days", "stay_days_for")


def ordered_bucket(bucket):
    """控えの項目の並び。読んだときに契約から目に入る順にする。"""
    if not isinstance(bucket, dict):
        return bucket
    ordered = ordered_keys(bucket, ("contracts", "seized", "shared", "stay_months"))
    for key in RETIRED_KEYS:
        ordered.pop(key, None)
    return ordered


def apply(ctx):
    store = getattr(sys, STATE_STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {
            "worlds": WorldStore(ctx, STATE_DIRNAME, order=ordered_bucket),
            "state": {
                # 自前のフェーズが動いている間の旗。連打の2発目を捨てる
                # （`325_` が実機で二重の支払いを踏んでいる）。
                "acting": False,
                # 宿代を払わない滞在。`{"facility": id, "area": id}`。
                "free_stay": None,
                # 開いている保管庫。`{"holder": Character, "area": id}`。
                "storage": None,
                # 取り壊しを待っている契約（プレイヤーが中に居た）。
                "pending_demolish": [],
                # 窓口 `choices` の持ち主の名前（`provide` が返す）。
                "owner": None,
                # 一度書いた WARN の覚え。選択肢が組まれるたびに当て直すので、
                # 同じ理由をそのたび書くとログが選択肢の回数だけ伸びる。
                "warned": set(),
                # 滞在の最中に来た家賃の期限（滞在が終わってから精算する）。
                "rent_pending": False,
                # 宿屋の宿泊の `execute` の最中（宿代が引かれるまで家賃を見送る）。
                "inn_stay": False,
                # 滞在のあいだ主を据える前の値（戻すために控える）。
                "owner_was": None,
                # 滞在を締める `VacationEndManager` を起こした（二度は起こさない）。
                "ending": False,
                # 活動の後の選択肢を待機表示で覆っている（締め終えたら解く）。
                "covered": False,
                # 覆った滞在（`free_stay` の辞書）。1回の滞在で覆うのは1度だけ。
                "covered_for": None,
            },
        }
        setattr(sys, STATE_STORE_ATTR, store)
    state = store["state"]

    write = ctx.logger(LOG_BASENAME)
    worlds = store["worlds"].rebind(ctx, write)
    # 前の版の `sys` の控えには無いので、無ければ作る
    if "histories" not in store:
        store["histories"] = WorldStore(ctx, STATE_DIRNAME, suffix=HISTORY_SUFFIX)
    histories = store["histories"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="real estate", mark=MARK)
    # 所持金や持ち物を動かして控えを進めたら、ゲーム自身の保存を少し後に1回呼ぶ。
    # 控えはその場でファイルになるが、所持金と持ち物がセーブに入るのは次の保存のとき。
    # 保存しないまま落ちると控えだけが進んだ形が残る（預けた品が増える、家賃を払わずに期限が延びる）。
    save_soon = ui.saver(ctx, write, "real estate")

    # 建物と管理人はローダが持つ（TECH.md §5.7 / §5.8）。
    # 関所は何本の MOD が呼んでも1つしか立たない。
    modfacility.install(ctx, write=write)
    modnpc.install(ctx, write=write)

    # ------------------------------------------------------------ 補助
    # 同じ理由の WARN は1度だけ書く（`ctx.once`。覚えは注入をまたいで `state["warned"]` に置く）。
    # 当て直しは選択肢が組まれるたびに走るので、素直に書くと
    # 「立てられない」理由が1手ごとに1行ずつ積もる（ログが読めなくなる）。
    # 直った（＝建った）ら `warn_once.forget` で覚えを落とすので、次に同じことが起きればまた出る。
    warn_once = ctx.once(write, store=state["warned"])

    # ------------------------------------------------------------ 控え
    def current_key(app):
        """いまの周回の鍵（世界×主人公。`state.playthrough_key`）。

        契約を世界名だけで引くと、主人公が死んで同じ世界で作り直したときに
        前の主人公の家と預かりが新しい主人公に引き継がれる（VERIFICATION.md §3.62）。
        ロードの建て直しの間は `world_loaded` が引数のセーブから決めた鍵を使う。
        """
        override = state.get("key_override")
        return override if override else playthrough_key(app)

    def bucket_of(key):
        bucket = worlds.load(key)
        bucket.setdefault("contracts", [])
        bucket.setdefault("seized", {})
        return bucket

    def contracts_of(key):
        return [c for c in bucket_of(key).get("contracts") or [] if isinstance(c, dict)]

    def contract_in(app, area_id):
        """その土地の契約。無ければ None。"""
        if not area_id:
            return None
        for record in contracts_of(current_key(app)):
            if str(record.get("area")) == str(area_id):
                return record
        return None

    def contract_here(app):
        return contract_in(app, ui.area_id_of(ui.current_area(app)))

    def seized_of(app):
        """役場が預かっている品。`{鍵: 辞書}`。"""
        items = bucket_of(current_key(app)).get("seized")
        return items if isinstance(items, dict) else {}

    def storage_of(app, record):
        """その建物から見える保管庫の中身 `{鍵: 辞書}`。

        置き場所は設定で変わる。
        世界で1つ（`STORAGE_SHARED`）なら控えの根に、
        建物ごとならその契約の中に持つ。
        """
        if STORAGE_SHARED:
            bucket = bucket_of(current_key(app))
            items = bucket.get("shared")
            if not isinstance(items, dict):
                items = bucket["shared"] = {}
            return items
        items = record.get("storage") if isinstance(record, dict) else None
        if not isinstance(items, dict):
            items = {}
            if isinstance(record, dict):
                record["storage"] = items
        return items

    def set_storage(app, record, items):
        """保管庫の中身を書き戻す（置き場所は `storage_of` と同じ決まり）。"""
        if STORAGE_SHARED:
            bucket_of(current_key(app))["shared"] = items
        elif isinstance(record, dict):
            record["storage"] = items
        save(app)

    def gather_into_shared(app):
        """建物ごとに預けてあった品を、共有の保管庫へ寄せる。寄せた点数を返す。

        設定を「世界で1つ」に変えた後、建物ごとの控えに残っている品は
        どこからも開けなくなる。開くたびに1度だけ寄せておく
        （逆向き（共有 → 建物ごと）は寄せない。どの建物へ返すか決められないので、
        設定を戻せばまた同じ中身が見える）。
        """
        if not STORAGE_SHARED:
            return 0
        bucket = bucket_of(current_key(app))
        shared = bucket.get("shared")
        if not isinstance(shared, dict):
            shared = bucket["shared"] = {}
        moved = 0
        for record in contracts_of(current_key(app)):
            items = record.get("storage")
            if not isinstance(items, dict) or not items:
                continue
            for key, data in items.items():
                shared[storage.free_key(shared, key)] = data
                moved += 1
            record["storage"] = {}
        if moved:
            save(app)
            write("storage: moved {} item(s) from the buildings into the shared "
                  "storage".format(moved))
        return moved

    def save(app):
        key = current_key(app)
        if state.get("was_empty") == key:
            state["was_empty"] = None
            if history.begin(histories.load(key)):
                histories.save(key)
        worlds.save(key)

    # ------------------------------------------------------------ 建物の当て直し
    def note_inn_months(app, buttons):
        """宿屋の部屋の選択肢から、いまの宿泊の月数を読む。控えたら True。

        ゲーム自身が組む部屋のボタン（`犬小屋(0G)` … `高級個室(1000G)`）の spec が
        `VacationStartManager(app, months, quality)`（GAME.md §2.17）。
        **そこに載っている月数が、MOD を全部通った後の答え**
        （年齢の変動式も `315_vacation_custom` の期間の差し替えも、この時点で済んでいる）。

        `VacationStartManager.__init__` を見る形はやめた。
        MOD が自分で起こす滞在（`331_facility_investment` の「無料で泊まる」や
        この MOD の家の滞在）も同じ入口を通るので、
        **よその MOD の都合の月数を「宿屋の値」として覚えてしまう**
        （VERIFICATION.md §3.62。331 の宿で3ヵ月を拾っていた）。
        部屋のボタンはゲームだけが組むので、そこが混ざらない。

        ただし**滞在の最中の画面も同じ spec のボタンを持つ**。
        ゲームは活動の選択肢に `まだ宿泊する`（連泊。`VacationStartManager`）を並べ、
        そこには**いま走っている滞在の月数**が載っている。
        自分の家の滞在でそれを拾うと、見積もりで始めた月数を
        「宿屋の値」として覚え直してしまう（3ヵ月で固まった。VERIFICATION.md §3.62）。
        MOD が建てた建物の中では数えない。
        """
        if inside_mod_building(app):
            return False
        for entry in buttons or []:
            if ui.spec_cls_name(entry) != STAY_CLS:
                continue
            args = ui.spec_args(entry)
            if args and remember_stay_months(app, args[0]):
                return True
        return False

    def remember_stay_months(app, months):
        """宿屋の宿泊の月数を控える。控えたら True。"""
        try:
            value = int(str(months))
        except (TypeError, ValueError):
            return False
        if value < 1:
            return False
        key = current_key(app)
        bucket = bucket_of(key)
        if bucket.get("stay_months") == value:
            return True
        bucket["stay_months"] = value
        worlds.save(key)
        write("stay length: the inn's rooms are booked by {} month(s)".format(
            value))
        return True

    def inside_mod_building(app):
        """MOD が建てた建物の中に立っているか。

        よその MOD の宿（`331_facility_investment` の「無料で泊まる」）で測ると、
        その MOD の都合の日数を宿屋の値として覚えてしまう。
        """
        try:
            return bool(modfacility.inside(app))
        except Exception:
            return False

    def game_stay_here(app):
        """いまの宿泊の長さ。**これが答え**。誰が決めたかを1度だけログに残す。

        宿屋の部屋の選択肢から観測した値は答えにしない。
        観測は設定を変えても更新されない（書き直すのは部屋の一覧を出したときだけ。§3.62 #11）。
        月数と日数の両方を持っているのも窓口だけ
        （`1ヵ月` と `1週間` はどちらも月数が 1 で、月数では見分けられない）。
        """
        plan = durations.inn_stay(app, write=write)
        warn_once(("stay-source", plan.get("source"), plan.get("length")),
                  "stay length: {} month(s){} by {}".format(
                      plan["months"],
                      "/{} day(s)".format(plan["days"]) if plan.get("days") else "",
                      plan.get("source") or "the game's own rule"))
        return plan

    def stay_months(app):
        """1回の滞在の月数。**宿屋と同じ**。

        素のゲームは3ヵ月から年齢で伸び、`315_vacation_custom` を入れていれば
        その設定が効く。どちらも自分では決めず、ローダの窓口に聞く。
        観測した値は答えにしないが、食い違ったら1度だけ残す
        （窓口に出さずに長さを変えている MOD が居る、という手掛かりになる）。
        """
        months = game_stay_here(app)["months"]
        seen = bucket_of(current_key(app)).get("stay_months")
        if isinstance(seen, int) and not isinstance(seen, bool) and seen >= 1 \
                and seen != months:
            warn_once(("stay-months", seen, months),
                      "stay length: the inn's rooms were booked by {} month(s) "
                      "but the window says {}; using the window".format(
                          seen, months))
        return months

    def stay_days(app):
        """滞在1回で進む日数。ローダの窓口の答え（`days` が無ければ月数×30）。

        月数×30 とは限らない。`315_vacation_custom` の週単位は月数を 1 にしたまま
        日数だけを縮めるので、月数からは数えられない（§3.62 #11）。
        窓口は月数と日数の両方を持っている。
        """
        plan = game_stay_here(app)
        return plan["days"] if plan.get("days") else plan["months"] * durations.DAYS_PER_MONTH

    def lease_days(app):
        """賃貸の1期の長さ（日）。**滞在 `RENT_STAYS` 回ぶん**。

        宿と同じ長さ（1回ぶん）では、家を借りても泊まり直すのと変わらない。
        既定は4回ぶんで、その間は何度でも戻って過ごせる。
        """
        return max(1, int(RENT_STAYS or 1)) * stay_days(app)

    def drop_legacy_contracts(key):
        """建物をゲームの採番で建てていた頃の契約を落とす（版20）。

        施設 id を `mod:` の文字列に変えたので（TECH.md §5.8）、
        整数の id を指している控えはもう建て直せない。
        落とすのは控えだけで、セーブには何も残っていない
        （建物は実行時にしか無く、立ち位置が古い id を指していれば
        ローダが入口へ直す）。
        """
        bucket = bucket_of(key)
        old = [c for c in bucket.get("contracts") or []
               if isinstance(c, dict)
               and not modfacility.is_mod_facility(c.get("facility") or "")]
        if not old:
            return 0
        bucket["contracts"] = [c for c in bucket.get("contracts") or []
                               if c not in old]
        worlds.save(key)
        write("dropped {} contract(s) from before the loader owned the buildings: "
              "{}".format(len(old), [c.get("name") for c in old]))
        return len(old)

    # ------------------------------------------------------------ 管理人（`modnpc`）
    def keeper_id_for(area_id):
        """その土地の管理人の id。建物は土地に1軒なので、土地の id をそのまま鍵にする。"""
        return modnpc.make_id(OWNER, "keeper-{}".format(area_id))

    def keeper_of(record):
        """契約に控えた管理人。まだ居なければ None。"""
        found = record.get("keeper") if isinstance(record, dict) else None
        return found if isinstance(found, dict) and found.get("id") else None

    def keeper_name(app, record, world=None):
        """管理人の名。控えた名 → 実体の名 → 鍵から引いた表の名。

        控えを先に見るのは、**建て直しても同じ人**にするため。
        """
        keeper = keeper_of(record)
        if keeper is None:
            return ""
        stored = keeper.get("name")
        if stored:
            return str(stored)
        return landlord.keeper_choice(keeper.get("id"), lang=llm.prompt_language())[0]

    def keeper_names(app, skip=None):
        """新しい管理人が避ける名前。**その世界で使われている名前を全部**。

        自分の控えの管理人に加えて、ローダの窓口（`modnpc.names_in_use`）が返す
        素の NPC・実行時の名簿・他の MOD の NPC・プレイヤーまで見る。
        名前が重なると、**名前でしか相手を引けない場所**で別人に当たる
        （ゲームの人物欄。VERIFICATION.md §3.68）。
        """
        found = []
        mine = keeper_of(skip) if skip is not None else None
        for record in contracts_of(current_key(app)):
            if record is skip:
                continue
            keeper = keeper_of(record)
            if keeper is not None and keeper.get("name"):
                found.append(str(keeper.get("name")))
        for name in modnpc.names_in_use(
                app, skip=[mine.get("id")] if mine else ()):
            if name not in found:
                found.append(name)
        return found

    def generate_keeper(app, record, keeper_id, taken, lang="ja"):
        """管理人の素データをゲームと同じ生成 AI に作らせる。作れなければ None。

        呼ぶのは**契約を結ぶときの1回だけ**。答えは控えに持つので、
        建て直しでもロードでも二度と聞かない（同じ人が戻る）。
        呼べない版・読めない答えのときは None を返し、呼ぶ側が表から選ぶ。
        プロンプトは日本語のまま。出力の言語の指示は LLM に書かせる言語（`llm.output_language()`）で足す
        （`llm.add_language_rule`。TECH.md §5.3）。素データの表と字数の上限は世界の言語（`lang`）で引く。
        前は出力の言語の指示にも `lang`（プロンプトの言語）を渡していた。
        """
        if str(KEEPER_SOURCE).lower() != "llm":
            return None
        structure = llm.create_structure(ctx, "HouseKeeper", {
            "name": (str, ...), "category": (str, ...),
            "speech_style": (str, ...), "personality": (str, ...),
            "profile": (str, ...),
        }, label="real estate")
        if structure is None:
            write("keeper: cannot build the structure; using the table")
            return None
        house = house_in(record.get("name"), lang)
        system, user = landlord.keeper_prompt(
            record.get("kind"), record.get("area_name"), house,
            ui.world_overview(app), player_name(app), taken)
        answer = llm.ask(ctx, KEEPER_MANAGER,
                         llm.add_language_rule([{"role": "system", "content": system},
                                                {"role": "user", "content": user}],
                                               llm.output_language()),
                         timeout=KEEPER_TIMEOUT, structure=structure,
                         label="real estate", write=write)
        fields = landlord.keeper_fields_from(
            answer, record.get("kind"), record.get("area_name"), house,
            keeper_id, player=player_name(app), taken=taken, lang=lang)
        if fields is None:
            write("keeper: the answer was not usable; using the table")
            return None
        write("keeper: {!r}（{}）was made for {!r}".format(
            fields.get("name"), fields.get("category"), record.get("name")))
        return fields

    def make_keeper(app, record):
        """契約を結んだときに管理人を1人決め、控えへ書く。書いた辞書を返す。

        **名前が無いまま登録しない**（生成 AI が使えなければ表の人で組む）。
        """
        keeper_id = keeper_id_for(record.get("area"))
        taken = keeper_names(app, skip=record)
        # 素データはゲームのプロンプトに載るので、契約を結んだときの世界の言語で作る
        lang = llm.prompt_language()
        fields = generate_keeper(app, record, keeper_id, taken, lang)
        source = "llm"
        if fields is None:
            source = "table"
            fields = landlord.keeper_fields(
                record.get("kind"), record.get("area_name"), house_in(record.get("name"), lang),
                keeper_id, player=player_name(app), taken=taken, lang=lang)
        keeper = {"id": keeper_id,
                  "name": fields.get("name"),
                  "role": landlord.role_of(record.get("kind")),
                  "source": source,
                  "fields": fields}
        record["keeper"] = keeper
        return keeper

    #: この世代で層を積んだ管理人（ロードのたびに積み直す）。
    keepers_registered = set()

    def keeper_fields_of(record):
        """控えの素データ（無ければ表の人で組む）。"""
        keeper = keeper_of(record) or {}
        made = keeper.get("fields")
        if isinstance(made, dict) and made.get("name"):
            return dict(made)
        lang = llm.prompt_language()
        return landlord.keeper_fields(record.get("kind"), record.get("area_name"),
                                      house_in(record.get("name"), lang), keeper.get("id"),
                                      name=keeper.get("name"), lang=lang)

    def register_keeper(app, record):
        """管理人の層を積む。id を返す（控えに居なければ空）。

        積むのは**この世代のこのロードで1度だけ**。
        塗り直しのたびに積むとログが毎手流れ、「層が在れば積まない」にすると
        注入し直しても前の版の層が残る（TECH.md §5.7）。
        """
        keeper = keeper_of(record)
        if keeper is None:
            return ""
        keeper_id = str(keeper.get("id"))
        if keeper_id in keepers_registered:
            return keeper_id
        keepers_registered.add(keeper_id)
        modnpc.register(OWNER, npc_id=keeper_id, fields=keeper_fields_of(record),
                        write=write)
        return keeper_id

    def settle_keeper_name(app, record, world=None):
        """管理人の名がその世界の誰かと重なっていたら、空いている名前へ寄せる。

        名前が重なると、ゲームが名前で人を扱う経路（立ち絵は
        `characters\\<名前>\\` のフォルダ、LLM へ渡すのは名前の列挙）で別人に当たる
        （実機。VERIFICATION.md §3.68）。
        直すのは控えの2か所（`keeper.name` と素データの `name`）と、居れば実体。
        **変わるのは一度だけ**で、次のロードでは控えの名前がもう空いている。
        """
        keeper = keeper_of(record)
        if keeper is None:
            return ""
        name = str(keeper.get("name") or "")
        taken = keeper_names(app, skip=record)
        if not name or name not in taken:
            return name
        fresh = str(landlord.keeper_choice(keeper.get("id"), taken, llm.prompt_language())[0])
        if fresh in taken:
            write("WARN keeper: {!r} is already used in this world and the table has "
                  "no free name; leaving it as it is".format(name))
            return name
        keeper["name"] = fresh
        made = keeper.get("fields")
        if isinstance(made, dict):
            made["name"] = fresh
        save(app)
        handle = modnpc.get(app, keeper.get("id"), world=world)
        if handle is not None and getattr(handle, "name", None) != fresh:
            try:
                handle.name = fresh
            except Exception:
                ctx.log_exc("real estate: cannot rename the keeper")
        write("keeper: {} was renamed {!r} -> {!r} "
              "(the name was already used in this world)".format(
                  keeper.get("id"), name, fresh))
        return fresh

    def keeper_character(app, record, world=None):
        """管理人の実体。名簿に居なければ None。"""
        keeper = keeper_of(record)
        if keeper is None:
            return None
        handle = modnpc.get(app, keeper.get("id"), world=world)
        return getattr(handle, "character", None) if handle is not None else None

    def ensure_keeper(app, record):
        """管理人の居ない契約なら1人決めて控えへ書く。待つ間に別のセーブが開かれたら False（呼ぶ側はそこで止める）。

        **版31 までに結んだ契約には管理人が居ない。** 決めるのは契約のときだけなので、
        そのままでは役人を借り続ける。建物を使うときに1回だけ聞く。
        """
        if keeper_of(record) is not None:
            return True
        write("keeper: {!r} was signed before the house had a keeper; "
              "choosing one now".format(record.get("name")))
        changed = other_save(app)
        make_keeper(app, record)
        if changed():
            write("keeper: the answer for {!r} is dropped ({})".format(record.get("name"), changed()))
            return False
        save(app)
        return True

    def seat_keeper(app, record, facility, world=None):
        """管理人を建物の主に据える。据えた id を返す（駄目なら None）。

        **`modnpc` に預ける。** 名簿に居る人物はゲームの保存が舐めるので
        （`save_game` が居場所の `.id` を読む。実機で `AttributeError` が出た）、
        保存の前に名簿から引き上げる仕掛けが要る。それはローダが持っている
        （`hide` / `restore`。TECH.md §5.7）ので、こちらで同じものを作らない。

        **一覧には出さない**（`listed=False`）。自分の家の `会話する` に大家が並ぶと、
        他人がそこに住んでいるように見える。
        """
        if facility is None or keeper_of(record) is None:
            return None
        # 名前が世界の誰かと重なっていたらここで寄せる（層を積む前。積んだ後だと
        # その世代の頼み文に古い名前が載る）。
        settle_keeper_name(app, record, world=world)
        keeper_id = register_keeper(app, record)
        if not keeper_id:
            return None
        # **名簿や `owner` を見て飛ばさない。** `spawn` も `place` も何度呼んでもよく、
        # 名簿に実体だけ在れば `spawn` がそれを拾って記録に繋ぎ直す。
        # 手前で飛ばすと記録が歯抜けのまま残り、`keeper_character` は空を返し、
        # `placed` が空なので保存の直前の `unplace` も効かない
        # （実機。前の版が名簿へ直に足した実体が残っていた世界で踏んだ）。
        if modnpc.spawn(app, keeper_id, world=world, write=write) is None:
            warn_once(("keeper", keeper_id),
                      "WARN keeper: {} did not spawn; the house has no keeper"
                      .format(keeper_id))
            return None
        modnpc.place(app, keeper_id, str(record.get("area")),
                     str(record.get("facility")),
                     owner=True, listed=False, world=world, write=write)
        warn_once.forget(("keeper", keeper_id))
        return keeper_id

    def drop_keeper(app, record):
        """管理人を世界から降ろし、控えからも落とす。降ろしたら True。

        解約・期限切れ・取り壊しで呼ぶ（MOD が足したものは MOD が片付ける）。
        """
        keeper = keeper_of(record)
        if keeper is None:
            return False
        keeper_id = str(keeper.get("id"))
        modnpc.unregister(OWNER, keeper_id, app=app, write=write)
        keepers_registered.discard(keeper_id)
        warn_once.forget(("keeper", keeper_id))
        record.pop("keeper", None)
        write("keeper: {!r} is no longer the keeper of {!r}".format(
            keeper.get("name"), record.get("name")))
        return True

    # ------------------------------------------------------------ 建物（`modfacility`）
    def facility_id_for(area_id):
        """その土地の物件の id。土地ごとに1軒なので、土地の id をそのまま鍵にする。"""
        return modfacility.make_id(OWNER, str(area_id))

    def record_of(app, facility_id):
        """建物の id から契約を引く。無ければ None。"""
        for record in contracts_of(current_key(app)):
            if str(record.get("facility") or "") == str(facility_id):
                return record
        return None

    def home_choices(app, facility_id):
        """建物の中の選択肢。出口はローダが足すので、ここには入れない。

        契約が切れた建物（取り壊し待ち）では滞在も保管庫も出さない。
        滞在の最中（活動の選択肢）に混ぜないのはローダの判定（`is_top_screen`。TECH.md §5.8）。
        ここでは画面を見ない（MOD の旗で見ていると、終える処理の中の組み直しに間に合わない）。
        """
        record = record_of(app, facility_id)
        if record is None or record.get("lapsed"):
            return []
        return [{"key": "stay", "label": t(STAY_LABEL),
                 "on": lambda info: start_stay(info["app"])},
                {"key": "storage", "label": t(STORAGE_LABEL),
                 "on": lambda info: open_storage(info["app"])}]

    def register_home(record):
        """契約1つぶんの層を積む。id を返す。

        建物そのもの（建てる・壊す・控える・建て直す・道・出口・背景の呼び出し）は
        ローダの `modfacility`（TECH.md §5.8）が持つ。
        ここで宣言するのは、この MOD にしか決められないものだけ。
        """
        facility_id = str(record.get("facility") or "")
        if not facility_id:
            return ""

        modfacility.register(
            OWNER, facility_id=facility_id,
            fields={"name": house_in(record.get("name") or "", None),
                    "description": _description_of(record.get("kind"), llm.prompt_language())},
            choices=lambda info: home_choices(info["app"], info["facility_id"]),
            # 層は選択肢が組まれるたびに積み直すので、言語を変えても次の組み直しで揃う。
            exit_label=lambda: t(LEAVE_LABEL),
            keep_inside=lambda info: keeps_inside(info["app"], info["facility_id"]),
            # 家では `会話する` を出さない（`modfacility` の `hide`。TECH.md §5.8）。
            hide=HIDDEN_HOME_CLASSES,
            # 絵は描かない。ゲームが名前で引いて生成する（`modfacility は絵に触らない`。TECH.md §5.8）。
            on={"leave": lambda info: end_stay(info["app"], "left the building")},
            write=write)
        return facility_id

    def keeps_inside(app, facility_id):
        """中に立ったまま保存してよいか（`modfacility` が保存の直前に聞く）。

        生きている契約の建物はロードで必ず建ち直るので、中のままでよい
        （そのほうが、入ったところから続けられる）。
        切れた契約と取り壊し待ちは建ち直らないので、入口へ移してもらう
        （**建て直されない建物の id が立ち位置に残ると、その世界は二度と開けない**）。
        """
        record = record_of(app, facility_id)
        if record is None or record.get("lapsed"):
            return False
        return record not in state["pending_demolish"]

    def apply_contracts(app, world, key, why):
        """控えの契約をこの世界へ当てる。立てた棟数を返す。

        ロードの直後と、選択肢が組まれるたびに呼ばれる。
        既に立っているものは何もしない（何度呼んでも増えない）。
        """
        drop_legacy_contracts(key)
        areas = ui.areas_of_world(world)
        if not areas:
            return 0
        built = 0
        for record in contracts_of(key):
            if record.get("lapsed"):
                continue
            area_id = str(record.get("area") or "")
            if area_id not in areas:
                warn_once(("area", key, area_id),
                          "WARN {}: area {!r} is not in this world".format(
                              why, area_id))
                continue
            facility_id = register_home(record)
            if not facility_id:
                continue
            standing = bool((modfacility.registry().get(facility_id)
                             or {}).get("placed"))
            facility = modfacility.spawn(app, facility_id, area_id, world=world,
                                         write=write)
            if facility is None:
                warn_once(("hub", key, area_id),
                          "WARN {}: {!r} is not standing in area {!r}".format(
                              why, record.get("name"), area_id))
                continue
            warn_once.forget(("hub", key, area_id), ("area", key, area_id))
            if not standing:
                built += 1
        if built:
            write("{}: {} building(s) standing in world {!r}".format(why, built, key))
        return built

    # ------------------------------------------------------------ 契約
    def sign(app, kind):
        """契約して建物を建てる。成否を返す。"""
        area = ui.current_area(app)
        if area is None:
            write("sign: no current area")
            return False
        area_id = ui.area_id_of(area)
        if contract_in(app, area_id) is not None:
            write("sign: a contract already exists in area {!r}".format(area_id))
            return False
        price = _price_of(kind)
        gold = ui.gold_of(app)
        if gold is None:
            write("WARN sign: cannot read the player's gold")
            return False
        if gold < price:
            screen.say(app, ui.rewrite_coins(
                t("手持ちが足りない（{price}G 必要だ）。", price=ui.money(price))))
            return False
        day = ui.game_day(app)
        term = 0 if kind == "owned" else lease_days(app)
        name = _name_of(kind)
        facility_id = facility_id_for(area_id)
        record = {
            "area": area_id,
            "area_name": frames.short(getattr(area, "name", ""), 40) or area_id,
            "facility": facility_id,
            "kind": kind,
            "name": name,
            "keeper": None,
            "rent": price if term else 0,
            "term": term,
            "since": day,
            "due": (day + term) if (term and day is not None) else None,
            "storage": {},
            "notified": None,
            "at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        if None in modfacility.hub_of(area):
            write("WARN sign: no place to build in area {!r}".format(area_id))
            screen.say(app, t("この土地には建てられる場所が無いようだ。"))
            return False
        # 管理人を決める（生成 AI に聞くのはここ1回だけ）。控えに書くだけで、
        # 名簿へ載せて主に据えるのは `seat_keeper`。
        # 待つ間に別のセーブを開けるので、建てる・引く・控えに載せるのは全部この後。
        changed = other_save(app)
        keeper = make_keeper(app, record)
        if changed():
            write("sign: the contract in area {!r} is dropped ({})".format(area_id, changed()))
            return None
        # 層を先に積む（`modfacility` は登録されていない建物を建てない）。
        register_home(record)
        facility = modfacility.spawn(app, facility_id, area_id, write=write)
        if facility is None:
            modfacility.unregister(OWNER, facility_id, app=app, write=write)
            write("WARN sign: cannot build in area {!r}".format(area_id))
            screen.say(app, t("この土地には建てられる場所が無いようだ。"))
            return False
        # 代金を先に引き、引けたときだけ契約を控えに載せる。控えは即座にファイルになるので、
        # 逆の順では引けなかった回にも家が残る。
        if ui.add_gold(app, -price, refresh=True,
                       on_error=lambda msg: write("WARN sign: " + msg)) is None:
            modfacility.unregister(OWNER, facility_id, app=app, write=write)
            write("WARN sign: cannot charge {}; the contract in area {!r} was not made".format(
                price, area_id))
            screen.say(app, t("手続きが済まなかった。"))
            return False
        bucket_of(current_key(app))["contracts"].append(record)
        save(app)
        save_soon(app, "sign")
        write("signed: {} {!r} id={} area={!r} price={} due={} keeper={}".format(
            kind, name, facility_id, area_id, price, record["due"],
            keeper.get("id") if keeper else None))
        lines = [t(SIGNED_TEXT, area=record["area_name"], name=shown_house(name))]
        if keeper:
            lines.append(t(KEEPER_TEXT, keeper=keeper_name(app, record),
                           role=t(landlord.role_of(kind))))
        screen.say(app, ui.rewrite_coins(" ".join(lines)))
        return True

    def drop_contract(app, record):
        """控えから契約を落とす。建物は呼ぶ側が先に片付けること。"""
        bucket = bucket_of(current_key(app))
        bucket["contracts"] = [c for c in bucket.get("contracts") or []
                               if c is not record]
        save(app)

    def take_down(app, record, why):
        """建物を取り壊し、管理人を降ろす。中にプレイヤーが居るときは後回しにして False。

        壊すのも層を外すのもローダに任せる（`unregister` が両方やる）。
        外した時点で `modfacility` / `modnpc` の控えからも消えるので、
        次のロードで建ち直りも立ち直りもしない。
        """
        facility_id = str(record.get("facility") or "")
        if not facility_id:
            drop_keeper(app, record)
            return True
        if standing_in(app, record):
            if record not in state["pending_demolish"]:
                state["pending_demolish"].append(record)
            write("{}: the player is inside {!r}; the demolition waits".format(
                why, record.get("name")))
            return False
        # 管理人を先に降ろす（建物が消えてからだと立ち位置を戻せない）。
        drop_keeper(app, record)
        modfacility.unregister(OWNER, facility_id, app=app, write=write)
        return True

    def seize(app, record):
        """保管庫の中身を役場の預かりへ移す。移した点数を返す。

        世界で1つの保管庫のときは、**他に物件が残っているあいだは取り上げない**
        （別の家から同じ中身を開けるので、取り上げる理由が無い）。
        最後の1軒を失ったときだけ、開く手段が無くなるので役場へ移す。
        """
        if STORAGE_SHARED:
            # 建物ごとに預けたまま共有へ寄せていない品を先に寄せる（寄せないと、契約ごと消えて品が無くなる）
            gather_into_shared(app)
            others = [c for c in contracts_of(current_key(app))
                      if c is not record and not c.get("lapsed")]
            if others:
                write("seize: the shared storage stays ({} contract(s) left)".format(
                    len(others)))
                return 0
        items = storage_of(app, record)
        if not items:
            return 0
        bucket = bucket_of(current_key(app))
        seized = bucket.get("seized")
        if not isinstance(seized, dict):
            seized = bucket["seized"] = {}
        moved = 0
        for key, data in items.items():
            target = key if key not in seized else storage.free_key(seized, key)
            seized[str(target)] = data
            moved += 1
        set_storage(app, record, {})
        write("seized: {} item(s) from {!r}".format(moved, record.get("name")))
        return moved

    def lapse(app, record, idle=False, text=LAPSED_TEXT):
        """家賃を払えなかった（閉じ込められて払いに行けなかった）契約を切る。"""
        record["lapsed"] = True
        count = seize(app, record)
        standing = take_down(app, record, "lapse")
        lines = [t(text, area=record.get("area_name") or t("その土地"),
                   name=shown_house(record.get("name") or t("家")))]
        if count:
            lines.append(t(SEIZED_TEXT, count=count))
        if standing:
            drop_contract(app, record)
        else:
            save(app)
        write("lapsed: {!r} in area {!r} (seized {})".format(
            record.get("name"), record.get("area"), count))
        announce(app, " ".join(lines), idle=idle)

    def release(app, record):
        """自分から解約する。保管庫に残っていた品は役場の預かりへ回る。"""
        count = seize(app, record)
        standing = take_down(app, record, "release")
        if standing:
            drop_contract(app, record)
        else:
            record["lapsed"] = True
            save(app)
        lines = [t(RELEASED_TEXT, area=record.get("area_name") or t("その土地"),
                   name=shown_house(record.get("name") or t("家")))]
        if count:
            lines.append(t(SEIZED_TEXT, count=count))
        write("released: {!r} in area {!r}".format(record.get("name"),
                                                   record.get("area")))
        screen.say(app, " ".join(lines))

    def announce(app, text, idle=False):
        """1行出す。日数送りの最中は、流れている文に割り込まず手が空いてから出す。"""
        if not text:
            return
        text = ui.rewrite_coins(text)
        if idle:
            screen.when_idle(app, lambda: screen.say(app, text),
                             proceed_on_timeout=True, tag="announce")
        else:
            screen.say(app, text)

    # ------------------------------------------------------------ 家賃
    def check_leases(app, why, idle=False):
        """期限の来た契約を精算する。日付が進んだときと画面が組まれたときに呼ぶ。

        **閉じ込められている間（ローダの窓口 `confinement`）は、借りている家の契約を打ち切る。**
        牢の中から家賃は払いに行けない。建売は残す。

        **滞在の最中は精算しない。**
        自分の家の滞在では `VacationStartManager.execute` の中で暦が進むので、
        ここで引くと宿代の前払いと同じ区間で金が動く
        （どちらがいくら動かしたのかが所持金の差からは読めなくなる）。
        見送ったことだけ `rent_pending` に控え、滞在が終わったら `end_stay` が
        1回呼び直す。滞在が終わらないまま次に暦が進んだときも、
        そちらの `check_leases` が同じ期をまとめて払う（期限は日付で見るので取りこぼさない）。

        宿屋の宿泊（`inn_stay`）も見送る。`execute` の中では暦が進んだ後に宿代が引かれるので
        （GAME.md §2.17）、ここで引くと宿代に残してあった金で家賃を払い、
        続く宿代の引き落としで所持金が足りなくなる。
        宿代を変える MOD の前払いで膨らんだ額で判定してしまうこともある。
        `execute` を抜けたら `vacation_start` が1回呼び直す。
        """
        confined, by = confinement.why(app)
        if confined:
            # 牢の中などで閉じ込められている間は家賃を引き続けず、借りている家の契約をその場で打ち切る
            # （VERIFICATION.md §3.62 #15）。建売は残す。
            for record in list(contracts_of(current_key(app))):
                if _is_lease(record) and not record.get("lapsed"):
                    write("rent: ended {!r} while confined ({}; {})".format(record.get("name"), confined, by))
                    lapse(app, record, idle=idle, text=CONFINED_TEXT)
            return
        if staying_home(app) is not None or state.get("inn_stay"):
            if not state.get("rent_pending"):
                state["rent_pending"] = True
                write("rent: postponed while the stay is running ({})".format(why))
            return
        state["rent_pending"] = False
        day = ui.game_day(app)
        if day is None:
            return
        for record in list(contracts_of(current_key(app))):
            if not _is_lease(record) or record.get("lapsed"):
                continue
            term = int(record.get("term") or 0)
            due = record.get("due")
            if not term or not isinstance(due, int):
                continue
            paid = 0
            while day >= due:
                if not AUTO_RENEW:
                    lapse(app, record, idle=idle)
                    due = None
                    break
                rent = int(record.get("rent") or 0)
                gold = ui.gold_of(app)
                if gold is None or gold < rent:
                    lapse(app, record, idle=idle)
                    due = None
                    break
                # 引けたときだけ期限を進める（逆の順では、引けなかった回にも期限だけ延びる）。
                if ui.add_gold(app, -rent, refresh=True,
                               on_error=lambda msg: write("WARN rent: " + msg)) is None:
                    write("WARN rent: cannot charge {} for {!r}; the due day stays {}".format(
                        rent, record.get("name"), due))
                    break
                due += term
                paid += rent
                record["due"] = due
                record["notified"] = None
                save(app)
            if due is None:
                continue
            if paid:
                write("rent: {!r} paid {} (next due {})".format(
                    record.get("name"), paid, due))
                # 日数送りの最中なら、その処理が終わって手が空いてから保存する
                # （移動や宿泊の途中の形をセーブに焼かない）。
                if idle:
                    screen.when_idle(app, lambda: save_soon(app, "rent"),
                                     proceed_on_timeout=True, tag="rent save")
                else:
                    save_soon(app, "rent")
                announce(app, t(RENEWED_TEXT, name=shown_house(record.get("name") or t("家")),
                                price=ui.money(paid)), idle=idle)
                continue
            left = due - day
            if NOTICE_DAYS and left <= int(NOTICE_DAYS) and record.get("notified") != due:
                record["notified"] = due
                save(app)
                holdings.notify(playthrough=current_key(app))   # 「家と施設」の行に赤い点
                announce(app, t(NOTICE_TEXT, name=shown_house(record.get("name") or t("家")),
                                days=left), idle=idle)

    # ------------------------------------------------------------ 画面
    def show_office(app):
        """役場の窓口（家を借りる・買う）を開く。ボタンは窓口 `choices` の MOD だけの画面（`office_screen`）が組む。

        下の役場の選択肢は窓口が書き換えずに残すので、戻す先を控えない。
        窓口の画面で保存して読み直しても、窓口の画面に戻る。
        """
        if contract_here(app) is None:
            area = ui.current_area(app)
            area_name = frames.short(getattr(area, "name", ""), 40) or t("この土地")
            screen.say(app, t("{area}で借りられる家と、買い取れる家。", area=area_name))
        choices.open_screen(app, state["owner"], OFFICE_SCREEN)

    def office_screen(app, view, _data):
        """役場の窓口のボタン（組み直しのたびに、いまの契約から組む）。役場に居なければ閉じる（None）。"""
        if not landlord.at_facility_type(app, OFFICE_FACILITY_TYPE):
            return None
        out = []
        record = contract_here(app)
        if record is None:
            texts = (("rent", t(RENT_LABEL, price=ui.money(_price_of("rent")),
                                days=lease_days(app))),
                     ("owned", t(BUY_LABEL, price=ui.money(_price_of("owned")))))
            for kind, label in texts:
                text = ui.rewrite_coins(label)
                out.append(choices.Choice(text, on_press=_press("sign", kind, text)))
        else:
            for action, label in (("status", t(STATUS_LABEL)), ("release", t(RELEASE_LABEL))):
                out.append(choices.Choice(label, on_press=_press(action, None, label)))
        if seized_of(app):
            text = ui.rewrite_coins(t(RECLAIM_LABEL, price=ui.money(int(RECLAIM_FEE))))
            out.append(choices.Choice(text, on_press=_press("reclaim", None, text)))
        cancel = i18n.game(CANCEL_LABEL)
        out.append(choices.Choice(cancel, on_press=_press("cancel", None, cancel)))
        return out

    def show_status(app):
        """契約の中身を1行で出して、元の画面へ戻す。"""
        record = contract_here(app)
        if record is None:
            screen.say(app, t("この土地に契約は無い。"))
        else:
            day = ui.game_day(app)
            due = record.get("due")
            name = shown_house(record.get("name"))
            if record.get("kind") == "owned":
                line = t("{name}は買い取った物件で、期限は無い。", name=name)
            elif isinstance(due, int) and isinstance(day, int):
                line = t("{name}の契約はあと{days}日、家賃は{term}日ごとに{price}G。",
                         name=name, days=due - day, term=record.get("term"),
                         price=ui.money(record.get("rent")))
            else:
                line = t("{name}の契約は続いている。", name=name)
            items = storage_of(app, record)
            if items:
                # 共有でも建物ごとでも、呼び名は同じ「保管庫」。
                line += " " + t("{storage}には{count}点。", storage=t(STORAGE_NAME), count=len(items))
            screen.say(app, ui.rewrite_coins(line))
        back(app, "status")

    def back(app, why="back"):
        """役場の窓口の画面を閉じて役場の選択肢へ戻す（下の選択肢は窓口 `choices` が書き換えずに残している）。

        窓口のボタンは、組み直しの中で窓口が足し直す。
        """
        write("back: {}".format(why))
        if not choices.close_screen(app, state["owner"]):
            choices.repaint(app)

    def reclaim(app):
        """役場の預かり品を引き取る。"""
        seized = seized_of(app)
        if not seized:
            screen.say(app, t("預かっている品は無い。"))
            back(app, "nothing seized")
            return
        fee = int(RECLAIM_FEE)
        gold = ui.gold_of(app)
        if gold is None or gold < fee:
            screen.say(app, ui.rewrite_coins(
                t("引き取り料の{price}G が足りない。", price=ui.money(fee))))
            back(app, "cannot pay the fee")
            return
        player = getattr(app, "player", None)
        inv = loader_items.inventory_of(player)
        if inv is None:
            write("WARN reclaim: cannot read the player's inventory")
            back(app, "no inventory")
            return
        # 持ち物に戻った品だけを数え、戻らなかった品は預かりに残す
        # （`storage.fill` と同じ確かめ方）。控えから消した品は世界から消える。
        moved, left, landed = 0, {}, []
        for key, data in sorted(seized.items()):
            target = storage.free_key(inv, key)
            try:
                item = app.generate_item_from_dict(dict(data), str(target), player)
            except Exception:
                ctx.log_exc("real estate: cannot rebuild a seized item")
                left[key] = data
                continue
            if item is not None and inv.get(str(target)) is not item:
                inv[str(target)] = item
            if str(target) in inv:
                moved += 1
                landed.append(str(target))
            else:
                write("WARN reclaim: {} {} did not land in the inventory".format(
                    key, storage.describe(data)))
                left[key] = data
        if not moved:
            # 1点も戻せなかった回は料金を取らない（預かりはそのまま）。
            write("WARN reclaim: nothing came back; the fee was not charged")
            screen.say(app, t("預かり品を受け取れなかった。"))
            back(app, "nothing reclaimed")
            return
        if ui.add_gold(app, -fee, refresh=True,
                       on_error=lambda msg: write("WARN reclaim: " + msg)) is None:
            # 料金を引けなかった。戻した品を引き上げ、預かりはそのまま残す（品だけ戻さない）。
            for target in landed:
                inv.pop(target, None)
            write("WARN reclaim: the fee could not be charged; {} item(s) stay seized".format(moved))
            screen.say(app, t("預かり品を受け取れなかった。"))
            back(app, "fee not charged")
            return
        bucket_of(current_key(app))["seized"] = left
        save(app)
        write("reclaimed: {} item(s) for {}{}".format(
            moved, fee, " ({} left)".format(len(left)) if left else ""))
        screen.say(app, ui.rewrite_coins(t(RECLAIMED_TEXT, count=moved)))
        save_soon(app, "reclaim")
        back(app, "reclaimed")

    # ------------------------------------------------------------ 滞在
    def hold_owner(app, record):
        """滞在の主を決める。`(据えた id, 借り物か)`。

        ゲームの宿泊は主を名簿から引くので、主のいない施設では落ちる
        （`KeyError: None`。VERIFICATION.md §3.62）。
        据えるのはその建物の管理人で、実体は `modnpc` が持つ（`seat_keeper`）。
        据えたままでよく、保存の直前の引き上げはローダがやる。

        管理人が組めないときだけ**滞在のあいだ役人を借りる**（`release_owner` で戻す）。
        借り物を主にすると宿の主人を見る MOD がその役人を宿の主人と読むので、
        落ちたことは WARN に残す。
        """
        area = ui.current_area(app)
        facility = modfacility.facility_of(app, record.get("facility"))
        if facility is None:
            return None, False
        keeper_id = seat_keeper(app, record, facility)
        if keeper_id and str(getattr(facility, "owner", "")) == str(keeper_id):
            write("stay: the owner of {!r} is its keeper {!r}".format(
                record.get("name"), keeper_name(app, record)))
            return keeper_id, False
        owner = landlord.owner_candidate(app, area, facility, write=write)
        if owner is None:
            write("WARN stay: {!r} has no keeper and nobody can stand in".format(
                record.get("name")))
            return None, False
        state["owner_was"] = getattr(facility, "owner", None)
        try:
            facility.owner = owner
        except Exception:
            ctx.log_exc("real estate: cannot set the owner of the building")
            return None, False
        write("WARN stay: {!r} has no keeper; borrowing {!r} for this stay".format(
            record.get("name"), owner))
        return owner, True

    def release_owner(app):
        """滞在のあいだ借りた役人を元へ戻す。管理人は据えたままでよい（`modnpc` が持つ）。"""
        home = state.get("free_stay")
        if not isinstance(home, dict) or not home.get("owner") \
                or not home.get("borrowed"):
            return
        facility = modfacility.facility_of(app, home.get("facility"))
        if facility is not None:
            try:
                facility.owner = state.get("owner_was")
            except Exception:
                ctx.log_exc("real estate: cannot restore the owner")
        state["owner_was"] = None
        home["owner"] = None
        home["borrowed"] = False

    def start_stay(app):
        """宿屋の宿泊と同じ経路を、宿代を取らずに起こす。

        `VacationStartManager(app, months, quality)` は実測した署名
        （GAME.md §2.17）。日数・体力・活動の選択肢はゲームが持っているので、
        こちらが足すのは「主が名簿に居ることを確かめること」と「宿代を前払いすること」の2つ。
        """
        record = contract_here(app)
        if record is None:
            write("stay: no contract here")
            return
        cls = getattr(main_module(), STAY_CLS, None)
        if cls is None:
            write("WARN stay: __main__.{} is not available".format(STAY_CLS))
            return
        try:
            phase = cls(app, int(stay_months(app)), str(STAY_QUALITY))
        except Exception:
            ctx.log_exc("real estate: cannot build {}".format(STAY_CLS))
            return
        if not ensure_keeper(app, record):
            return
        state["free_stay"] = {"facility": str(record.get("facility")),
                              "area": str(record.get("area")),
                              "name": record.get("name")}
        owner, borrowed = hold_owner(app, record)
        state["free_stay"]["owner"] = owner
        state["free_stay"]["borrowed"] = borrowed
        write("stay: starting {} months={} quality={!r} at {!r}".format(
            STAY_CLS, stay_months(app), STAY_QUALITY, record.get("name")))
        screen.start_phase(app, phase, t(STAY_LABEL))

    def inside_home(app, record):
        """いま**自分の家**の中に立っているか（切れた契約の建物は自分の家ではない）。

        滞在も保管庫も、契約が生きているあいだのものなので、ここで切れた分を落とす。
        取り壊してよいかの判定にこれを使ってはいけない。
        `lapse` は先に「切れた」印を立てるので、
        **中に居るのに居ないと読めて、そのまま壊す**（VERIFICATION.md §3.62）。
        そちらは `standing_in` を見る。
        """
        if record is None or record.get("lapsed"):
            return False
        return standing_in(app, record)

    def standing_in(app, record):
        """いまその契約の建物に立っているか（契約が切れていても見る）。

        見分けはローダに任せる（`modfacility.inside`）。
        居場所が書き換わらなかったときにこちらが起こした移動の控えで補うところまで、
        あちらが持っている。
        """
        if record is None:
            return False
        facility_id = str(record.get("facility") or "")
        return bool(facility_id) and bool(modfacility.inside(app, facility_id))

    def close_stay_after_activity(app, which):
        """活動を1つ終えたら、その滞在を締める（1泊＝活動1回）。

        素のゲームは宿泊1回につき活動1回で、`327_inn_quality` は部屋の等級で
        それを増やす。自分の家では**等級によらず1回**に固定する
        （もう一度過ごしたければ「滞在する」を押し直せばよい。宿代は取られない）。

        締めるのは画面が落ち着いてから。
        活動の描写が流れている最中に割り込むと、文の途中で場面が変わる。
        """
        if staying_home(app) is None:
            return
        screen.when_idle(app, lambda: end_home_stay(app, "{} finished".format(which)),
                         proceed_on_timeout=True, tag="one activity")

    def end_home_stay(app, why):
        """自分の家の滞在を締める（ゲームの `VacationEndManager` を起こす）。起こすのは1回だけ。

        起こせなかったときは待機表示を解き、ゲームの選択肢
        （`まだ宿泊する` / `宿泊を終える`）を見せる。そこから自分で終えられる。
        """
        if staying_home(app) is None:
            write("stay: {}, but the stay is already over".format(why))
            uncover(app, "the stay is already over")
            return
        if state.get("ending"):
            return
        cls = getattr(main_module(), END_CLS, None)
        if cls is None:
            write("WARN stay: __main__.{} is not available".format(END_CLS))
            uncover(app, "cannot end the stay")
            return
        try:
            phase = cls(app)
        except Exception:
            ctx.log_exc("real estate: cannot build {}".format(END_CLS))
            uncover(app, "cannot end the stay")
            return
        state["ending"] = True
        write("stay: {}; ending the stay (one activity per stay)".format(why))
        screen.start_phase(app, phase, END_LABEL)

    def staying_home(app):
        """いま自分の建物で滞在中か。宿屋での宿泊と取り違えないための確認。"""
        home = state.get("free_stay")
        if not isinstance(home, dict):
            return None
        if not inside_home(app, contract_here(app)):
            return None
        return home

    # ------------------------------------------------------------ 保管庫
    def open_storage(app):
        """保管庫の窓を開く。左がプレイヤー、右がこの建物（仲間との受け渡しと同じ窓）。"""
        record = contract_here(app)
        if record is None:
            write("storage: no contract here")
            return
        player = getattr(app, "player", None)
        if loader_items.inventory_of(player) is None:
            write("WARN storage: cannot read the player's inventory")
            return
        if not ensure_keeper(app, record):
            return
        gather_into_shared(app)
        # 窓の右に立つのはその建物の管理人。まだ名簿に居なければここで据える
        # （滞在を1度もしていない家でも、窓を開けたら鍵を預かっている人が出る）。
        # 引けないときだけ、その窓の間だけ生きる持ち主を立てる。
        #
        # **見出しに管理人の名前は出さない**。
        # この人は「会話する」の一覧に出さないので、名乗る場面が無いまま名前だけが並ぶ
        # （前からある契約に後から決まった管理人には、契約のときの紹介の一文も無い）。
        # 見出しは共有なら保管庫の名、そうでなければ建物の名。
        seat_keeper(app, record, modfacility.facility_of(app, record.get("facility")))
        holder = keeper_character(app, record)
        name = STORAGE_NAME if STORAGE_SHARED else (record.get("name") or "保管庫")
        # 画面の見出しの形（`name` は持ち主の名前とログに原文のまま使う）。
        header = t(STORAGE_NAME) if STORAGE_SHARED else shown_house(record.get("name") or t("保管庫"))
        if holder is None:
            write("WARN storage: {!r} has no keeper; the window borrows a holder"
                  .format(record.get("name")))
            try:
                holder = storage.make_holder(app, name, write=write)
            except Exception:
                ctx.log_exc("real estate: cannot make the storage holder")
                return
        if holder is None:
            return
        items = storage_of(app, record)
        # 管理人の持ち物は**窓を開いている間だけ**の姿。前の窓の残りが在れば先に払う
        # （控えが正で、実体はそこから毎回作り直す）。
        empty_holder(holder)
        # 作り直せない控えは飛ばして窓を開き、閉じるときに控えへ戻す（`write_down`）。
        # 1件で止めると、並びが毎回同じなので同じ1件で毎回止まり、他の品も取り出せなくなる。
        unbuilt = {}
        try:
            storage.fill(app, holder, items, write=write, skipped=unbuilt)
        except Exception:
            ctx.log_exc("real estate: cannot rebuild the stored items")
            return
        # `opening` は窓が組み上がるまでの印。その間に別の窓の `turnoff_window_visibility` が来ても
        # 「閉じた」と取り違えない（`close_if_hidden`）。
        state["storage"] = {"holder": holder, "area": str(record.get("area")),
                            "name": name, "unbuilt": unbuilt, "opening": True}
        player_name = frames.short(frames.text_of(player, "name"), 40) or i18n.game(INVENTORY_TEXT)

        def show():
            # **窓を開くのはメインスレッドから**。
            # ここは `process_choice` が渡したワーカースレッドの中なので
            # （GAME.md §2.1）、そのまま呼ぶと Kivy が
            # `Cannot change graphics instruction outside the main Kivy thread` を出し、
            # 窓が半端に開いたまま操作を受け付けなくなる（VERIFICATION.md §3.62）。
            # ゲーム自身も売買の窓を Clock でメインスレッドへ回している（GAME.md §2.13.1）。
            try:
                app.toggle_twin_inventory_window(player, holder, player_name,
                                                 storage.SITUATION)
            except Exception:
                ctx.log_exc("real estate: toggle_twin_inventory_window failed")
                state["storage"] = None
                return
            if isinstance(state.get("storage"), dict):
                state["storage"]["opening"] = False
            # 借りているのは店の売買の窓なので、右の見出しは「所持品」で固定されている。
            # 窓が組み上がる次のフレームで、この保管庫の名前に描き替える（`402_` と同じ）。
            screen.schedule(lambda: rename_right_header(app, header), 0)
            write("storage: opened {!r} with {} item(s) ({})".format(
                name, len(items), "shared" if STORAGE_SHARED else "this building"))

        screen.schedule(show, 0)

    def rename_right_header(app, name):
        """2枚並びの窓の右側の見出しを保管庫の名前にする。

        文言「所持品」のウィジェットを HUD から探して、最初の1つだけ書き換える。
        英語表示ではゲームの訳（`i18n.game`）で出ているので、原文と訳の両方を見る。
        """
        hud = ui.find_hud(app)
        if hud is None:
            return
        wanted = (INVENTORY_TEXT, i18n.game(INVENTORY_TEXT))
        for widget in ui.walk_widgets(hud, oldest_first=True):
            text = frames.text_of(widget, "text")
            if isinstance(text, str) and text.strip() in wanted:
                try:
                    widget.text = name
                    write("storage: the right header is {!r}".format(name))
                except Exception:
                    ctx.log_exc("real estate: cannot rename the right header")
                return
        write("WARN storage: the right header label was not found")

    def storage_holder():
        open_window = state.get("storage")
        return open_window.get("holder") if isinstance(open_window, dict) else None

    def empty_holder(holder):
        """窓の持ち主の持ち物を空にする。外した点数を返す。

        預けた品は 330 の控えが正で、持ち主はその写しを窓のあいだだけ持つ。
        管理人は名簿に居る人なので、持たせたままにすると `modnpc` の控えにも
        同じ品が写り（保存のたびに持ち物まで控える。TECH.md §5.7）、
        次に開いたときに控えと写しで二重になる。
        """
        inv = loader_items.inventory_of(holder) if holder is not None else None
        if not isinstance(inv, dict) or not inv:
            return 0
        count = len(inv)
        inv.clear()
        return count

    def record_of_open_storage(app):
        open_window = state.get("storage")
        if not isinstance(open_window, dict):
            return None
        return contract_in(app, open_window.get("area"))

    def write_down(app, why):
        """開いている保管庫の中身を控えへ写す。写した点数を返す。"""
        holder = storage_holder()
        record = record_of_open_storage(app)
        if holder is None or record is None:
            return 0
        items, lost = storage.dump(holder, write=write)
        if items is None:
            write("WARN {}: cannot read the holder's inventory".format(why))
            return 0
        # 開くときに作り直せなかった控えは、窓に出ていなくても控えから消さない。
        open_window = state.get("storage")
        unbuilt = open_window.get("unbuilt") if isinstance(open_window, dict) else None
        for key, data in sorted((unbuilt or {}).items()):
            items[key if key not in items else storage.free_key(items, key)] = data
        set_storage(app, record, items)
        write("{}: the storage now holds {} item(s){}".format(
            why, len(items), " (lost {})".format(lost) if lost else ""))
        return len(items)

    def sync_storage(app, widget, old_owner, new_owner):
        """窓の中でアイテムが片側から片側へ移った直後に、持ち物の実体を揃える。

        本体の `InventoryItem.change_inventory` は画面側の登録を動かすだけなので、
        辞書・`Item.id`・`Item.obtainer` はこちらで合わせる（`402_` と同じ手順）。
        """
        item = getattr(widget, "item_instance", None)
        if item is None:
            write("WARN storage sync: the widget has no item_instance")
            return
        old_inv = loader_items.inventory_of(old_owner)
        new_inv = loader_items.inventory_of(new_owner)
        if not isinstance(old_inv, dict) or not isinstance(new_inv, dict):
            write("WARN storage sync: unreadable inventory")
            return
        widget_id = getattr(widget, "item_id", None)
        old_key = storage.key_for_instance(old_inv, item, widget_id)
        # 預ける品が装備中なら、持ち主も装備欄もまだ揃っているこの時点で
        # ゲーム自身に外させる（辞書だけ直すと「装備中」の表示が残り、
        # そこから外そうとして本体が落ちる。`402_` の実機）。
        if _is_equipped(old_owner, item, (old_key, widget_id,
                                          getattr(item, "id", None))):
            try:
                item.unequip()
            except Exception:
                ctx.log_exc("real estate: unequip before storing failed")
        for key, value in list(old_inv.items()):
            if value is item:
                old_inv.pop(key, None)
        for key, value in list(new_inv.items()):
            if value is item:
                new_inv.pop(key, None)
        new_key = storage.free_key(new_inv, old_key or widget_id
                                   or getattr(item, "id", None))
        new_inv[new_key] = item
        for attr, value in (("id", str(new_key)), ("obtainer", new_owner)):
            try:
                setattr(item, attr, value)
            except Exception:
                pass
        try:
            widget.item_id = str(new_key)
        except Exception:
            pass
        write("storage sync: {!r} {} -> {} (key {} -> {})".format(
            frames.short(getattr(item, "name", "?"), 40),
            frames.short(frames.text_of(old_owner, "name"), 20),
            frames.short(frames.text_of(new_owner, "name"), 20), old_key, new_key))
        write_down(app, "storage sync")
        save_soon(app, "storage sync")

    def _is_equipped(owner, item, keys):
        """その品が装備欄から参照されているか（実行時は id でも実体でも入る）。"""
        equipments = getattr(owner, "equipments", None)
        if not isinstance(equipments, dict):
            return False
        wanted = {str(k) for k in keys if k is not None}
        for value in equipments.values():
            if value is item:
                return True
            if value is not None and str(value) in wanted:
                return True
        return False

    def return_unwritable(app, holder):
        """控えに書き出せない品を主人公の持ち物へ戻す。戻した点数を返す。

        預けた品は控えが正で、閉じるときに管理人の手元を空にする。
        控えに入らない品（属性が JSON にならないもの。ローダの `items.to_dict`）を
        そのまま空にすると世界から消えるので、手元を空にする前に持ち主へ返す。
        """
        player = getattr(app, "player", None)
        src = loader_items.inventory_of(holder) if holder is not None else None
        dst = loader_items.inventory_of(player) if player is not None else None
        if not isinstance(src, dict) or not isinstance(dst, dict):
            return 0
        moved = 0
        for key, item in list(src.items()):
            if loader_items.to_dict(item) is not None:
                continue
            src.pop(key, None)
            new_key = storage.free_key(dst, key)
            dst[new_key] = item
            for attr, value in (("id", str(new_key)), ("obtainer", player)):
                try:
                    setattr(item, attr, value)
                except Exception:
                    pass
            moved += 1
            write("WARN storage: {!r} cannot be kept in the storage; returned to the player "
                  "(key {} -> {})".format(frames.short(getattr(item, "name", "?"), 40),
                                          key, new_key))
        return moved

    def close_storage(app, why):
        """窓が閉じたときの後始末。"""
        if state.get("storage") is None:
            return
        write_down(app, why)
        if return_unwritable(app, storage_holder()):
            save_soon(app, why)
        # 控えへ写したら持ち主の手元は空にする（管理人に品を住まわせない）。
        empty_holder(storage_holder())
        state["storage"] = None
        write("storage: closed ({})".format(why))

    # ------------------------------------------------------------ 選択肢の組み立て
    def drop_unwanted_activities(app, buttons):
        """自分の家の滞在では出さない活動（`HIDDEN_ACTIVITY_CLASSES`）を落とす。

        落としたら True。
        宿屋の側には触らない（ここは自分の建物での滞在の最中にしか走らない）。

        見分けるのは spec のクラス名。文言で見ると、同じ言葉を使う
        ゲーム側の別のボタンまで巻き込む（GAME.md §2.2）。
        """
        dropped = [(entry.get("text"), ui.spec_cls_name(entry)) for entry in buttons
                   if ui.spec_cls_name(entry) in HIDDEN_ACTIVITY_CLASSES]
        if not dropped:
            return False
        buttons[:] = [entry for entry in buttons
                      if ui.spec_cls_name(entry) not in HIDDEN_ACTIVITY_CLASSES]
        write("stay menu: dropped {}".format(dropped))
        return True

    def cover_after_activity(app):
        """自分の家で活動を1つ終えた後の選択肢を、締め終えるまで待機表示（…）で覆う。

        ゲームは活動の後に `まだ宿泊する` と `宿泊を終える` を並べ、
        `327_inn_quality` は残りの回数があれば活動を先頭に足し直す。
        こちらは1泊＝活動1回なので手が空いたら締めるが、手が空くまで
        （`when_idle` の待ち）その選択肢が見える（VERIFICATION.md §3.62 #12）。

        選択肢そのもの（`app.buttons`）には触らない。覆うのは表示だけで
        （`screen.busy_on`。GAME.md §2.4）、締められなかったときは覆いを解けば
        ゲームの選択肢がそのまま押せる。
        `when_idle` は自分の出した待機表示を待たない（`_others_busy`）ので、締めは遅れない。

        見分けるのは `まだ宿泊する`（`VacationStartManager`）と `宿泊を終える` の対。
        最初の活動の選択肢には `VacationStartManager` が無い（実機のログ）。

        覆ったら True。
        """
        buttons = getattr(app, "buttons", None)
        if not isinstance(buttons, list):
            return False
        if ui.find_spec_button(buttons, STAY_CLS) is None \
                or ui.find_spec_button(buttons, END_CLS) is None:
            return False
        home = staying_home(app)
        if home is None or state.get("covered"):
            return False
        # 覆うのは1回の滞在につき1度。解いたとき（締められなかったとき）の塗り直しで
        # 同じ選択肢がまた組まれるので、ここで覆い直すと二度と解けない。
        if state.get("covered_for") is home:
            return False
        state["covered"] = True
        state["covered_for"] = home
        write("stay menu: covered {} until the stay ends (one activity per stay)".format(
            [entry.get("text") for entry in buttons if isinstance(entry, dict)]))
        # その場で覆う（ワーカースレッドのまま）。ゲームは組んだ次のフレームで塗るので、
        # Clock へ回すと1フレームだけ選択肢が見える（§3.62 #12）。
        # `busy_on` が直に触るのは旗と一覧だけで、画面に触る手は向こうが Clock へ回す。
        screen.busy_on(app)
        return True

    def uncover(app, why):
        """覆いを解く。選択肢を塗り直すので、そのときの `app.buttons` が見える。"""
        if not state.get("covered"):
            return
        state["covered"] = False
        write("stay menu: uncovered ({})".format(why))
        screen.schedule(lambda: screen.busy_off(app))

    def offer(app, view):
        """役場の窓口のボタン（窓口 `choices` の `offer`。組み直しのたびに呼ばれる）。

        建物の中の選択肢・出口・建物への道は**ローダが出す**（TECH.md §5.8）。
        ここに残るのは、ゲームの施設（役場）に足す1つだけ。
        """
        if state.get("free_stay") is not None or not ui.is_facility_screen(view.buttons):
            return None
        if not landlord.at_facility_type(app, OFFICE_FACILITY_TYPE):
            return None
        label = t(OFFICE_LABEL)
        return [choices.Choice(label, place=choices.at(max(len(view.buttons) - 1, 0)),
                               on_press=_press("office", None, label))]

    # ------------------------------------------------------------ 押下の処理
    def run_action(app, action, kind):
        if action == "office":
            show_office(app)
        elif action == "sign":
            # 契約できてもできなくても、戻す先は同じ役場の選択肢。
            # 建物が増えていれば、塗り直しの中でフックが窓口を足し直す。
            # 別のセーブが開かれて捨てたとき（None）は、開いた先の画面に触らない。
            if sign(app, kind) is not None:
                back(app, "signed")
        elif action == "status":
            show_status(app)
        elif action == "release":
            record = contract_here(app)
            if record is not None:
                release(app, record)
            back(app, "released")
        elif action == "reclaim":
            reclaim(app)
        elif action == "stay":
            start_stay(app)
        elif action == "storage":
            open_storage(app)
        elif action == "cancel":
            back(app, "cancelled")
        else:
            write("WARN unknown action {!r}".format(action))

    # ================================================================ フック
    def refresh_choices(self, buttons):
        """組み直しの前（窓口 `choices` の `refresh`）。建物を当て直し、滞在中は自分の家で出さない活動を落とす。

        建物の当て直しは、建物の選択肢を組む前に済ませる（窓口は `refresh` の後に `offer` を呼ぶ。
        ローダの建物の選択肢も同じ組み直しで組まれる。TECH.md §5.8）。
        """
        try:
            apply_contracts(self, getattr(self, "world", None), current_key(self),
                            "screen")
            check_leases(self, "screen")
            flush_demolitions(self)
        except Exception:
            ctx.log_exc("real estate: cannot apply the contracts")
        if not isinstance(buttons, list):
            return
        # 宿屋の部屋の選択肢が出ていれば、そこから宿泊の月数を覚える。
        note_inn_months(self, buttons)
        if state.get("free_stay") is not None:
            # 滞在の最中。並んでいるのはゲームの活動の選択肢（休養・訓練・労働…）で、
            # 自分の家では出さない活動をここで落とす（ゲームの一覧から落とす）。
            drop_unwanted_activities(self, buttons)

    def after_refresh(self):
        """組み直しの後（窓口の `after`）。活動を1つ終えた後の選択肢を待機表示で覆う。"""
        try:
            cover_after_activity(self)
        except Exception:
            ctx.log_exc("real estate: cannot cover the choices after the activity")

    def flush_demolitions(app):
        """中に居たせいで残っていた取り壊しを、外に出た後で片付ける。"""
        if not state["pending_demolish"]:
            return
        for record in list(state["pending_demolish"]):
            if take_down(app, record, "pending"):
                state["pending_demolish"].remove(record)
                drop_contract(app, record)

    def sweep_lapsed(app, key, why):
        """切れたまま控えに残っている契約を片付ける。片付けた数を返す。

        中に居るあいだの期限切れ・解約は取り壊しを後回しにするが（`pending_demolish`）、
        その覚えはメモリだけなので、外へ出ずに終了するとロードで空に戻る。
        残った契約は `contract_here` が拾い、役場は「契約を確かめる／解約する」のままになる。
        ロードの直後は建物の中に居ない（切れた建物は建て直さず、立ち位置はローダが入口へ直す）ので、
        ここで必ず壊せる。

        層を先に積むのは、`unregister` が登録の無い id の控え
        （`state/modfacility` と `state/modnpc`）を落とさないため。
        """
        done = 0
        for record in contracts_of(key):
            if not record.get("lapsed"):
                continue
            register_home(record)
            register_keeper(app, record)
            if take_down(app, record, why):
                drop_contract(app, record)
                done += 1
        if done:
            write("{}: swept {} lapsed contract(s)".format(why, done))
        return done

    def _press(action, kind, text):
        """自前のボタンの押下（窓口がボタンに持たせる処理）。ゲームと同じ経路（`process_choice`）で動かす。"""
        def on_press(app):
            if state["acting"]:
                write("ignored {!r}: the previous press is still running".format(text))
                return None
            write("pressed {!r} ({} kind={})".format(text, action, kind))
            # 使い捨てのフェーズはローダが作る（`PhaseSpec` に載せない注意もそちら）。
            # 処理の間は `state["acting"]` を立て、連打の2発目を上で捨てる
            screen.run_phase(app, text, run_action, action, kind, label=action,
                             acting=(state, "acting"))
            return None
        return on_press

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    # 役場の窓口のボタンは `offer`、窓口の画面は MOD だけの画面（`office_screen`）
    state["owner"] = choices.provide(ctx, screen, refresh=refresh_choices, after=after_refresh, offer=offer,
                                     screens={OFFICE_SCREEN: office_screen}, labels=our_labels)

    # ------------------------------------------------------------ 前のセーブに戻したとき
    def note_folder(call):
        """読むセーブのフォルダ・印・更新日時を控える（`load_game_new` / `start_game` の前）。

        世界を組み立てる前（`world_loading`）には、セーブの辞書しか渡ってこない。
        """
        folder = frames.arg(call.args, call.kwargs, "world_name", 0)
        state["save_folder"] = folder if isinstance(folder, str) and folder else None
        state["loading"] = read_save_file(state["save_folder"])

    def forget_loading(_call):
        state["loading"] = None

    def read_save_file(folder):
        """セーブファイルの `(印, 更新日時)`。読めなければ `(None, None)`。"""
        if not folder:
            return None, None
        path = saves.save_path(folder)
        try:
            written_at = os.path.getmtime(path)
            with open(path, "rb") as fh:
                return history.mark_of(fh.read()), written_at
        except OSError:
            return None, None

    def drop_layers(before, after):
        """外した契約の建物と管理人の層を下ろす。

        同じプロセスで先のセーブを読んだ後は層が残っている。残すとローダが控えから建て直す。
        """
        homes = {str(c.get("facility")) for c in after}
        keepers = {str((c.get("keeper") or {}).get("id")) for c in after}
        for record in before:
            if str(record.get("facility")) not in homes:
                modfacility.unregister(OWNER, str(record.get("facility")), write=write)
            keeper = record.get("keeper")
            if isinstance(keeper, dict) and keeper.get("id") and str(keeper["id"]) not in keepers:
                modnpc.unregister(OWNER, str(keeper["id"]), write=write)

    def read_ledger(key, save_data):
        """控えを読み直し、読んだセーブの時点の中身にする（ロードのとき）。

        戻した控えはメモリに持つだけで、書くのは次の保存のとき（`note_history`）。
        見ただけなら元のファイルは変わらない。
        """
        worlds.forget(key)
        histories.forget(key)
        day = ui.save_day(save_data)
        state["rewound"] = None
        turn_back(key, day)
        rewind(key, day)

    def turn_back(key, day):
        """履歴から、読んだセーブと対になる契約と保管庫の中身へ戻す（`history.pick`）。"""
        bucket = bucket_of(key)
        log = histories.load(key)
        try:
            changed_at = os.path.getmtime(worlds.path(key))
        except OSError:
            changed_at = None
        if changed_at is None and log:
            # 控えのファイルを消してやり直した回。履歴だけ残すと、消した契約が戻る
            try:
                os.remove(histories.path(key))
            except OSError:
                ctx.log_exc("real estate: cannot remove the history left without its ledger")
            histories.forget(key)
            log = {}
        refs, pool = history.refs_of(bucket)
        state["was_empty"] = key if history.is_empty(refs) else None
        if not log and changed_at is not None:
            # 履歴を持つ前からの控え。いまの中身を最初の行にし、前のセーブを読んだ後でもここへ戻れるようにする
            history.commit(log, refs, pool, changed_at, None)
        mark, written_at = state.get("loading") or (None, None)
        entry = history.pick(log, refs, changed_at, mark, written_at, day)
        if entry is None or history.same(entry, refs):
            return
        found = history.contents(log, entry)
        if found is None:
            write("WARN history: an item of day {} is missing for {!r}; the ledger stays as it is".format(
                entry.get("day"), key))
            return
        before = contracts_of(key)
        drop_layers(before, found["contracts"])
        bucket.update(found)
        state["rewound"] = key
        day_text = "the first record" if entry.get("day") is None else "day {}".format(entry["day"])
        write("history: {!r} goes back to {} ({} -> {} contract(s), {} -> {} stored item(s))".format(
            key, day_text, len(before), len(found["contracts"]), stored_count(refs), stored_count(entry)))

    def stored_count(refs):
        """保管庫と役場の預かりにある品の数（ログ用）。"""
        return (sum(len(items) for _body, items in refs.get("contracts") or [])
                + len(refs.get("seized") or {}) + len(refs.get("shared") or {}))

    def take_history(app):
        """保存する中身を印に置き換えて返す。残すものが無ければ None（保存の前）。"""
        key = current_key(app)
        if not key or key == UNKNOWN_WORLD:
            return None
        refs, pool = history.refs_of(bucket_of(key))
        if history.is_empty(refs) and not histories.load(key):
            return None
        return key, refs, pool, time.time(), ui.game_day(app)

    def note_history(taken):
        """保存が済んだ中身を履歴に残す（保存の後）。"""
        key, refs, pool, at, day = taken
        mark, written_at = read_save_file(state.get("save_folder") or world_of_key(key))
        if written_at is None or written_at < at - history.SLACK:
            mark = None             # いま書かれたファイルではない
        with histories.lock:
            log = histories.load(key)
            if history.commit(log, refs, pool, at, day, mark):
                histories.save(key)
        if state.get("rewound") == key:
            state["rewound"] = None
            worlds.save(key)

    def rewind(key, day):
        """読んだセーブの日付より後のことを控えから外す。

        履歴（`turn_back`）で戻せなかったとき（履歴を持つ前からの契約）のためのもの。
        外さないと、まだ払っていない家が建ち、自動で延びた期限の分だけ家賃を取られずに住める。
        契約が1つも残らなければ、保管庫の中身も契約の後に預けた品なので空にする（残すと手持ちの品と二重になる）。
        契約が残るときの保管庫は、履歴が無ければいつ預けたか分からないので触らない。
        """
        if day is None:
            return
        bucket = bucket_of(key)
        records = contracts_of(key)
        gone = [c for c in records if isinstance(c.get("since"), int) and c["since"] > day]
        moved = 0
        for record in records:
            term, due = record.get("term"), record.get("due")
            if record in gone or not isinstance(term, int) or term <= 0 or not isinstance(due, int):
                continue
            first = record["since"] + term if isinstance(record.get("since"), int) else due
            back = due
            while back - term > day and back - term >= first:
                back -= term
            if back != due:
                record["due"], record["notified"] = back, None
                moved += 1
        if not gone and not moved:
            return
        state["rewound"] = key
        if gone:
            bucket["contracts"] = [c for c in records if c not in gone]
            drop_layers(gone, bucket["contracts"])
            if not bucket["contracts"]:
                bucket["shared"] = {}
        write("rewind: {!r} is at day {}; {} contract(s) signed later dropped, {} due day(s) moved back".format(
            key, day, len(gone), moved))

    def world_loading(call):
        """世界を組み立てる前（ローダの窓口 `loads`）。契約中の建物の層だけを先に積む。

        ローダは `World.__init__` の後で控えから建て直し、中で保存した立ち位置を戻すが、
        建て直すのは層の在る id だけ（`modfacility.restore_world`）。
        起動して最初のロードでは登録簿が空なので、層を後で積むと立ち位置を戻す時点で家が街に無く、
        家の中で保存したセーブが入口から始まる。`331_` の `register_before_load` と同じ。
        切れた契約は建て直さないので積まない（`world_loaded` の `sweep_lapsed` が片付ける）。
        """
        try:
            key = playthrough_key_of_dict(call.save_data, None)
            if call.app is None or not key or key == UNKNOWN_WORLD:
                return
            read_ledger(key, call.save_data)
            for record in contracts_of(key):
                if not record.get("lapsed") and modfacility.is_mod_facility(record.get("facility") or ""):
                    register_home(record)
        except Exception:
            ctx.log_exc("real estate: cannot register the homes before the load")

    def world_loaded(call):
        """セーブを読み込んだ直後、契約中の建物をこの世界へ建て直す。"""
        self, save_data_dict, app = call.obj, call.save_data, call.app
        try:
            key = playthrough_key_of_dict(save_data_dict, None) or playthrough_key(app)
            if key and key != UNKNOWN_WORLD:
                read_ledger(key, save_data_dict)
                state["free_stay"] = None
                state["ending"] = False
                state["covered"] = False
                state["storage"] = None
                state["pending_demolish"] = []
                warn_once.forget()          # 覚えの集合は `state["warned"]` のまま空にする
                state["key_override"] = key
                # 管理人の層はロードのたびに積み直す。周回（世界×主人公）が変わると
                # 同じ id（`keeper-<土地>`）に別の人が立つ。
                keepers_registered.clear()
                try:
                    # ローダの関所が立てる控えの鍵は内側の orig の中で消えている。
                    # 建てた記録を読んでいる周回へ書かせるため、同じ鍵をここでも立てる。
                    with modfacility.keyed(key), modnpc.keyed(key):
                        sweep_lapsed(app, key, "load")
                        apply_contracts(app, self, key, "load")
                finally:
                    state["key_override"] = None
                write("load: the ledger of {!r} has {} contract(s)".format(
                    key, len(bucket_of(key).get("contracts") or [])))
        except Exception:
            ctx.log_exc("real estate: cannot rebuild the buildings on load")

    loads.on(OWNER, ctx, (loads.WORLD,), before=world_loading, after=world_loaded, write=write)
    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), before=note_folder, after=forget_loading, always=True,
             write=write)

    def quiet_shopping_flag(app):
        """保管庫を開いたまま保存するときは、売買中の旗を下ろして保存する。

        保管庫はゲームの売買の窓を借りているので、開いているあいだ
        `in_shopping` が立つ。品を移した直後にこちらが保存を呼ぶので
        （持ち物から外れた品を控えだけに残さないため）、
        **窓を開いたまま落ちた形がセーブに残る**。
        ロードで窓は開かないので、旗だけ残ると噛み合わない。
        """
        if state.get("storage") is None:
            return None
        was = getattr(app, "in_shopping", None)  # 戻すために控える。untrusted-flag-ok
        if not was:
            return None
        try:
            app.in_shopping = False
        except Exception:
            ctx.log_exc("real estate: cannot lower in_shopping")
            return None
        write("save: the storage window is open; saving with in_shopping down")
        return was

    def quiet_storage_items(app):
        """保管庫を開いたまま保存するときは、管理人の手元を空にして保存する。

        窓の右に立っているのは名簿に居る管理人で、`modnpc` の関所は保存と同じ時点で
        MOD の NPC の持ち物まで控える（TECH.md §5.7）。開いたまま保存すると
        330 の控えと二重になり、次に開いたときに品が増える。
        中身は先に控えへ写し、保存の間だけ手元から外す。
        """
        holder = storage_holder()
        inv = loader_items.inventory_of(holder) if holder is not None else None
        if not isinstance(inv, dict) or not inv:
            return None
        write_down(app, "save")
        kept = dict(inv)
        inv.clear()
        write("save: the storage window is open; {} item(s) set aside".format(
            len(kept)))
        return inv, kept

    def save_before(call):
        """保管庫を開いたまま保存するときの後始末（売買中の旗と、管理人の手元）と、履歴に残す中身の用意。

        ローダの窓口 `saving` から呼ばれる。

        立ち位置（建て直されない建物の中に居るとき入口へ移す）と、
        建物を指す選択肢の掃除はローダの関所が持つ（TECH.md §5.8）。
        生きている契約の建物は `keeps_inside` で「中のままでよい」と名乗ってある。
        """
        # 1つずつ読む。後ろが投げても、先に下ろした売買中の旗は `save_after` で戻す。
        shopping = stored = taken = None
        try:
            shopping = quiet_shopping_flag(call.app)
        except Exception:
            ctx.log_exc("real estate: cannot lower in_shopping before the save")
        try:
            stored = quiet_storage_items(call.app)
        except Exception:
            ctx.log_exc("real estate: cannot empty the keeper's hands before the save")
        try:
            taken = take_history(call.app)      # 開いている保管庫の中身を控えへ写した後
        except Exception:
            ctx.log_exc("real estate: cannot take the ledger for the history")
        return shopping, stored, taken

    def save_after(call):
        """保存が済んだら（投げた回も）、伏せた旗と管理人の手元を戻す。保存できた回だけ履歴に残す。"""
        shopping, stored, taken = call.memo or (None, None, None)
        if stored is not None:
            try:
                stored[0].update(stored[1])
            except Exception:
                ctx.log_exc("real estate: cannot put the stored items back")
        if shopping is not None:
            try:
                call.app.in_shopping = shopping
            except Exception:
                ctx.log_exc("real estate: cannot restore in_shopping")
        if taken is not None and call.error is None:
            try:
                note_history(taken)
            except Exception:
                ctx.log_exc("real estate: cannot write the history")

    saving.on(OWNER, ctx, before=save_before, after=save_after, always=True, write=write)

    def after_days(call):
        """日付が進んだら家賃を精算する。日付を動かすのは `elapse_days` の1箇所（GAME.md §2.16）。

        ローダの日数の関所（`durations.on_days`。TECH.md §3.3.21）から呼ばれる。
        滞在の最中に進んだぶんは `check_leases` が見送る（精算は `end_stay` で1回）。
        宿屋の宿泊の最中も見送る（精算は `vacation_start` が `execute` を抜けてから1回）。
        """
        try:
            check_leases(call.app, "elapse", idle=True)
        except Exception:
            ctx.log_exc("real estate: cannot settle the rent")

    durations.on_days(OWNER, ctx, after=after_days, write=write)

    # ------------------------------------------------------ 滞在の描写
    def player_name(app):
        return ui.player_name(app, "プレイヤー")

    def stay_place(app):
        """描写に添える `(いま居る場所, この街の自分の家, 自分の家か)`。

        この街に契約が無ければ None ＝ 頼み文には触らない。
        取り違えを持ち込んでいない街の描写はゲームのままでよい。
        """
        record = contract_here(app)
        if record is None:
            return None
        home = str(record.get("name") or "").strip() or _name_of(record.get("kind"))
        if standing_in(app, record):
            return home, home, True
        facility, _node = ui.find_facility(ui.current_area(app),
                                           modfacility.player_facility_id(app))
        place = ui.facility_name(app, facility)
        return (place, home, False) if place else None

    def name_the_place(app, text, lang="ja", manager=None):
        """滞在の描写の頼み文（言語 `lang`）に、いま居る場所の1文を足す。触らないなら None。

        足す文は頼み文の言語で引く。物件の名前は既定の呼び名ならその言語の呼び名にする（`house_in`）。
        """
        mark = scene_mark_in(text, lang, manager)
        if mark is None:
            return None
        found = stay_place(app)
        if found is None:
            return None
        place, home, at_home = found
        if lang and lang != "ja":
            home = house_in(home, lang)
            if at_home:
                place = home
        name = ui.player_name(app, t(SCENE_PLAYER, _lang=lang or "ja"))
        line = (_fmt(t(HOME_SCENE_TEXT, _lang=lang or "ja"), name=name, home=home) if at_home
                else _fmt(t(INN_SCENE_TEXT, _lang=lang or "ja"), place=place, name=name, home=home))
        write("stay scene: telling the writer the stay is at {!r} (home {!r}; {})".format(
            place, home, lang or "ja"))
        return text.replace(mark, line + "\n" + mark, 1)

    # 滞在の描写の頼みに足すのはローダの窓口の後の段（`prompts.window(late=True)`。TECH.md §5.18）。
    # 前の版は送り口（`llm.wrap_outgoing`）で日本語の目印だけを見ていて、英語の頼みには足さなかった。
    # 後の段は窓口の書き換えの後に登録の新しい順で呼ばれるので、同じ頼みに書き足すほかの MOD との前後は前と同じ。
    # 頼みの名前は絞らない（場面と締めは同じ名前で送られるなど、名前と関数が1対1でない。GAME.md §2.17）。
    # 前と同じく全部の頼みの本文を見て、目印と見分ける語で滞在の頼み文だけに足す
    stay_scene = prompts.window(OWNER + ":stay", ctx, None, write=write, late=True)

    @stay_scene.edit
    def tell_where_the_stay_is(p):
        app = ui.find_app()
        if app is None:
            return
        p.each(lambda text: name_the_place(app, text, p.lang, p.manager))

    @ctx.wrap("__main__:VacationStartManager.execute", required=False)
    def vacation_start(orig, self, *args, **kwargs):
        """自分の建物での滞在は宿代を取らない。宿屋での宿泊には触らない。

        取り方は**前払い**（`314_area_move_custom` の運賃・`315_vacation_custom`
        の宿代と同じ形）。ゲームが引く額を先に足しておき、ゲームが引いて元に戻す。
        引かせてから差額を返す形はやめた。差を取る区間が `execute` 全体で、
        その中で暦も進むため、同じ区間で金を動かした他の MOD のぶんまで
        巻き込んでいた（VERIFICATION.md §3.62）。

        ゲーム側が途中で落ちたときも同じ帳尻を通してから操作を戻す。
        ここで例外をそのまま通すと、`execute` がワーカースレッドごと終わって
        **画面が「…」のまま戻らない**（VERIFICATION.md §3.62）。
        """
        app = getattr(self, "app", None) or ui.find_app()
        home = staying_home(app) if app is not None else None
        if home is None:
            # 宿屋（か、よその MOD の宿）の宿泊。
            # 宿代は暦が進んだ後に引かれる（GAME.md §2.17）。
            # 家賃はその引き落としが済むまで見送り、抜けてから払う（`check_leases`）。
            state["inn_stay"] = True
            try:
                result = orig(self, *args, **kwargs)
            finally:
                state["inn_stay"] = False
                if app is not None and state.get("rent_pending"):
                    try:
                        check_leases(app, "after the inn stay", idle=True)
                    except Exception:
                        ctx.log_exc("real estate: cannot settle the rent after the inn stay")
            return result
        quality = getattr(self, "quality", None) or STAY_QUALITY
        before = ui.gold_of(app)
        prepaid = prepay_room(app, quality, before)
        try:
            result = orig(self, *args, **kwargs)
        except Exception as exc:
            # 何を引き損ねたかは例外自身が持っている（GAME.md §2.28）。
            # 施設のどの値が足りなかったのかを、その場の値と一緒に残す。
            write("WARN stay: the game's stay failed: {}({!r}) owner={!r} {}".format(
                type(exc).__name__, getattr(exc, "args", ()), home.get("owner"),
                describe_building(app, home)))
            ctx.log_exc("real estate: the game's stay failed at {!r}".format(
                home.get("name")))
            settle_room(app, before, prepaid, "stay failed")
            end_stay(app, "the stay failed")
            recover(app, "stay failed")
            return None
        settle_room(app, before, prepaid, "stay")
        return result

    def describe_building(app, home):
        """建物のいまの姿。落ちたときの手がかりとしてログに添える。"""
        facility = modfacility.facility_of(app, home.get("facility"))
        if facility is None:
            return "the building is not standing"
        roster = getattr(getattr(app, "world", None), "characters", None)
        spot = (modfacility.registry().get(str(home.get("facility"))) or {}).get("placed")
        return ("facility={} type={!r} owner={!r} characters={} node={} "
                "roster={}".format(
                    modfacility.facility_id_of(facility),
                    ui.facility_type_of(facility),
                    getattr(facility, "owner", None),
                    landlord.id_list_of(facility, "characters"),
                    spot[1] if spot and len(spot) > 1 else "?",
                    len(roster) if isinstance(roster, dict) else "?"))

    def prepay_room(app, quality, before):
        """ゲームが引く宿代を先に足しておく。足せた額を返す（足さなければ 0）。

        額はローダの窓口に聞く（`prices.inn_room`）。
        宿代を変える MOD が入っていればその額、入っていなければゲームの値。
        **知らない等級では None** が返る。そのときは 0 のまま進み、
        帳尻の枝が引かれた額をそのまま返す（WARN が残るので気づける）。
        """
        price = prices.inn_room(app, quality, write=write)
        if not isinstance(price, int) or price <= 0 or not isinstance(before, int):
            if price is None:
                write("WARN stay: no price for the room ({!r}); "
                      "falling back to paying the difference".format(quality))
            return 0
        if ui.add_gold(app, price,
                       on_error=lambda msg: write("WARN stay: " + msg)) is None:
            return 0
        write("stay: prepaid {} for the room ({!r})".format(price, quality))
        return price

    def settle_room(app, before, prepaid, why):
        """滞在の後の帳尻。前払いが効いていれば所持金は元に戻っている。

        正常な回はここで何も動かない（足した額と引かれた額が同じ）。
        動くのは、ゲームが引かなかったとき（前払いを引き戻す）と、
        額が分からず前払いできなかったとき（引かれたぶんを返す）の2つ。
        どちらも所持金の差で当てているので、同じ区間で他の MOD が金を
        動かしていれば巻き込む。WARN を残すのはそのため。

        **前払いした回に減ったぶんは返さない。** 滞在の `execute` の中では暦が進み、
        他の MOD がその区間で金を引く（`331_` の宿に泊まっている間に来たこの MOD の家賃など）。
        差で返すと、引かれた家賃まで返して期限だけ延びる。
        前払いした回に増えたぶんは、前払いの額までを引き戻す（ゲームが引かなかった回）。
        """
        after = ui.gold_of(app)
        if not isinstance(before, int) or not isinstance(after, int):
            write("WARN {}: cannot read the gold; the books are left as they are".format(
                why))
            return 0
        off = before - after
        if off == 0:
            return 0
        if prepaid <= 0 and off < 0:
            # 前払いできなかった回に**増えた**ぶんは宿代の話ではない
            # （この区間では他の MOD も金を動かす）。取り上げない。
            write("WARN {}: the gold grew by {} during the stay; leaving it "
                  "alone".format(why, -off))
            return 0
        if prepaid > 0 and off > 0:
            write("WARN {}: the gold fell by {} more than the prepaid room ({}); "
                  "leaving it alone (other charges run inside the stay)".format(
                      why, off, prepaid))
            return 0
        if prepaid > 0:
            off = max(off, -prepaid)
        ui.add_gold(app, off, refresh=True, on_error=lambda msg: write("WARN {}: {}".format(why, msg)))
        write("WARN {}: the room cost {} but we prepaid {}; corrected {}".format(
            why, prepaid + off, prepaid, off))
        return off

    def end_stay(app, why):
        """滞在の後始末。据えた主を戻し、滞在の印を落とし、家賃を精算する。

        滞在の最中に来た期限は `check_leases` が見送っている。
        印を落としてから呼ぶので、ここでの精算はもう滞在の外の1回になる。
        """
        if state.get("free_stay") is None:
            return
        release_owner(app)
        write("stay: finished at {!r} ({})".format(
            (state["free_stay"] or {}).get("name"), why))
        state["free_stay"] = None
        if state.get("rent_pending"):
            try:
                check_leases(app, "after the stay", idle=True)
            except Exception:
                ctx.log_exc("real estate: cannot settle the rent after the stay")

    def recover(app, why):
        """ゲームの処理が途中で落ちた後、操作を戻す。

        待機表示はゲームが `is_button_enabled=False` で止めているだけなので
        （GAME.md §2.4）、戻して塗り直せば選択肢が押せる状態に戻る。
        ここもワーカースレッドの中なので、画面を触る手はメインスレッドへ回す。
        """
        def give_back():
            try:
                screen.busy_off(app)
            except Exception:
                ctx.log_exc("real estate: cannot clear the waiting display")

        screen.schedule(give_back, 0)
        screen.say(app, t("落ち着かない。今日は出直したほうがよさそうだ。"))
        write("{}: gave the controls back".format(why))

    def install_closer(cls_name, why):
        """活動の `execute` の後で、自分の家の滞在を締める（社交は後段だけ。`ACTIVITY_CLASSES`）。"""
        @ctx.wrap("__main__:{}.execute".format(cls_name), required=False)
        def close_after_activity(orig, self, *args, **kwargs):
            result = orig(self, *args, **kwargs)
            app = getattr(self, "app", None) or ui.find_app()
            if app is not None:
                close_stay_after_activity(app, why)
            return result

    for cls_name, why in ACTIVITY_CLASSES.items():
        install_closer(cls_name, why)

    # 宿泊の終わりと2列の画面（保管庫）を包むのはローダの窓口（`stays` と `twin_windows`）。
    # こちらは前後の処理だけを預ける（TECH.md §3.3.21）。
    def end_before(call):
        """滞在が終わる前（`VacationEndManager.execute` の `orig` の前）。据えた主を戻して滞在の印を落とす。"""
        state["ending"] = False
        try:
            if call.app is not None:
                end_stay(call.app, "the game ended the stay")
        except Exception:
            ctx.log_exc("real estate: cannot finish the stay")
            state["free_stay"] = None

    def end_after(call):
        """滞在が終わった後（`always=True` で、`orig` が投げても来る）。
        建物の選択肢が組み直された後で解く（先に解くと活動の後の選択肢が見える）。
        """
        if call.app is not None:
            uncover(call.app, "the stay ended")

    stays.on(OWNER, ctx, (stays.END,), before=end_before, after=end_after, always=True, write=write)

    def _owner_of_grid(grid):
        """`InventoryGrid` の持ち主。読めなければ None。"""
        return getattr(grid, "obtainer", None) if grid is not None else None

    def move_before(call):
        """保管庫の窓の中の移動だけを見る（店の売買と受け渡しは素通し）。移動の前の持ち主を控える。"""
        holder = storage_holder()
        if holder is None:
            return None
        return holder, _owner_of_grid(call.old_inventory)

    def move_after(call):
        """品が動いた後。保管庫とプレイヤーの間の移動なら控えを揃える。"""
        if call.memo is None:
            return
        holder, old_owner = call.memo
        try:
            new_owner = _owner_of_grid(call.new_inventory)
            app = call.app
            pair = (old_owner, new_owner)
            if app is not None and old_owner is not new_owner \
                    and holder in pair and getattr(app, "player", None) in pair:
                sync_storage(app, call.widget, old_owner, new_owner)
        except Exception:
            ctx.log_exc("real estate: cannot sync the storage")

    def close_before(call):
        """窓が閉じる前（ボタンで閉じた）。控えを書いて持ち主を捨てる。"""
        try:
            close_storage(call.obj, "window closed")
        except Exception:
            ctx.log_exc("real estate: cannot close the storage")

    def close_if_hidden(call):
        """外側を押して窓が消えた後（窓口の `HIDDEN`。次のフレームで2列の画面が消えていれば来る）。

        外側を押して閉じる経路は `close_shopping_window_process` を通らない（GAME.md §2.13.1.3）。
        閉じる処理を `CLOSE` だけに置くと、保管庫を閉じても `close_storage` が一度も走らない。
        開いている途中（押してから窓が出るまで）は「閉じた」と取り違えないので何もしない。
        """
        open_window = state.get("storage")
        if not isinstance(open_window, dict) or open_window.get("opening") or call.app is None:
            return
        try:
            close_storage(call.app, "window turned off")
        except Exception:
            ctx.log_exc("real estate: cannot close the storage")

    twin_windows.on(OWNER, ctx, (twin_windows.MOVE,), before=move_before, after=move_after, write=write)
    twin_windows.on(OWNER, ctx, (twin_windows.CLOSE,), before=close_before, write=write)
    twin_windows.on(OWNER, ctx, (twin_windows.HIDDEN,), after=close_if_hidden, write=write)

    # ------------------------------------------------------ 家と施設の窓
    def holdings_side(app):
        """ローダの「家と施設」の窓に出す家の側（TECH.md §3.3.19）。控えは読むだけで書かない。"""
        key = current_key(app)
        if not key or key == UNKNOWN_WORLD:
            return None
        bucket = worlds.load(key)
        records = [r for r in bucket.get("contracts") or [] if isinstance(r, dict) and not r.get("lapsed")]
        day = ui.game_day(app)
        here = ui.area_id_of(ui.current_area(app))

        def left_of(record):
            due = record.get("due")
            if _is_lease(record) and isinstance(due, int) and isinstance(day, int):
                return due - day
            return None

        # 期限の近い順。期限の無い持ち家は後ろ
        records.sort(key=lambda r: (left_of(r) is None, left_of(r) if left_of(r) is not None else 0))
        cards, here_names, shared_count = [], [], 0
        for record in records:
            items = record.get("storage") if isinstance(record.get("storage"), dict) else {}
            shared_count += len(items)            # 世界で1つに移す前の分（次に保管庫を開くと移る）
            lease = _is_lease(record)
            name = shown_house(record.get("name") or (RENT_NAME if lease else OWNED_NAME))
            card = {"name": name, "where": record.get("area_name") or "", "caption": t("契約"),
                    "badge": (t("賃貸"), "warn") if lease else (t("持ち家"), "good"), "meter": None,
                    "rows": [], "notes": [], "cautions": []}
            left = left_of(record)
            term = int(record.get("term") or 0)
            if lease and left is not None and term > 0:
                near = bool(NOTICE_DAYS) and left <= int(NOTICE_DAYS)
                ratio = 1.0 - max(0, left) / float(term)
                card["meter"] = {"ratio": ratio, "tone": "bad" if near else ("warn" if ratio >= 0.75 else "fair"),
                                 "left": t("契約の始め"),
                                 "right": t("次の支払い（あと{days}日）", days=max(0, left)) if AUTO_RENEW
                                 else t("契約の期限（あと{days}日）", days=max(0, left))}
                if near:
                    card["cautions"].append((
                        t("家賃を払えないと建物は消え、保管庫の品は役場の預かりになる。") if AUTO_RENEW
                        else t("期限が来ると契約が切れて建物は消え、保管庫の品は役場の預かりになる。"), "bad"))
            # 大家・管理人はゲームの中に出てこない（話す相手にならない）ので、名前も出さない
            if lease:
                card["rows"].append((t("家賃"), t("{price}G／1期 {term}日",
                                                 price=ui.money(record.get("rent") or 0), term=term)))
            else:
                card["rows"].append((t("家賃"), t("なし（買い取り済み）")))
            if not STORAGE_SHARED:
                card["rows"].append((t(STORAGE_NAME), t(ITEM_COUNT_TEXT, count=len(items)) if items else t(EMPTY_TEXT)))
            cards.append(card)
            if here and str(record.get("area")) == here:
                here_names.append(name)
        if STORAGE_SHARED and records:
            shared = bucket.get("shared") if isinstance(bucket.get("shared"), dict) else {}
            count = shared_count + len(shared)
            cards.append({"name": t(STORAGE_NAME), "where": t("どの家からも同じ中身"), "badge": None,
                          "rows": [(t("中身"), t(ITEM_COUNT_TEXT, count=count) if count else t(EMPTY_TEXT))]})
        seized = bucket.get("seized") if isinstance(bucket.get("seized"), dict) else {}
        if seized:
            cards.append({"name": t("役場の預かり"), "title_tone": "warn", "frame": "warn",
                          "rows": [(t("預けてある品"), t(ITEM_COUNT_TEXT, count=len(seized)))],
                          "notes": [t("どこの役場でも、引き取り料 {price}G で戻る。",
                                      price=ui.money(int(RECLAIM_FEE)))]})
        return {"cards": cards, "count": len(records), "income": None, "here": here_names}

    holdings.provide(ctx, holdings.HOUSES, holdings_side, write=write)

    ctx.log("real estate: ready (rent {} per {} stay(s), buy {}, "
            "auto_renew={})".format(RENT_PRICE, RENT_STAYS, PURCHASE_PRICE,
                                    AUTO_RENEW))
