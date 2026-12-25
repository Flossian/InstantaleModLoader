# -*- coding: utf-8 -*-
r"""機能追加: 街に施設を建てる（出資する）。

素のゲームの街は生成された時点で固まっていて、遊んでいる側が何かを足す手段が無い。
この MOD は役場（`administrative_office`）の選択肢に出資の窓口を1つ足す。

    [役場]  労働の募集をみる / 市民権の発行 / 施設の建設（出資） / 出る
                                    ↓
            宿屋を建てる / 雑貨店を建てる / … / 闘技場を建てる / 持っている施設 / やめる
                                    ↓
            並(12,000G) / 上等(21,600G) / 最上(38,400G) / やめる
                                    ↓
            入口の下の区画の1つに建物が1軒増え、主人が1人立つ

    [建物]  無料で泊まる（宿屋）／試合に出る（闘技場）／売買・訓練（店・道場） / 売上を受け取る(N G) / 出る

## 建てられるものは街の規模で決まる

規模が決めるのは2つ（`catalog.py`）。
その街に建てられる**合計**の軒数（村1・町2・都市3。種類は問わず、数えるのはこの MOD で建てた分だけ）と、
種類ごとの**最低の規模**（道場と闘技場は町から）。
ゲームが最初から置いた施設は数えない。

費用と売上は 種類の基礎額 × 等級 × 規模 で、都市は高いが儲かり、村は安いが細い。

## 建物も主人もローダが持つ

建物は `modfacility`（TECH.md §5.8）、主人は `modnpc`（§5.7）。
どちらもセーブには残らず、控え（`state\`）から建て直す。
この MOD が持つのは**出資の帳簿**だけ（`state\facility_investment\<世界名×主人公名>.json`）。

    持ち株  = {area, facility, keeper, kind, tier, size, name, description, built, collected, received}

`name` と `description` は建物を建てるたびにここから読む（DOC.md「建物の名前と説明」）。

`received` はこれまでに受け取った売上の合計。積み始める前に受け取った分は額が残っていないので、
`received` を持たない持ち株は最初に受け取ったときに `received_partial` を立てる（「家と施設」の窓は「以上」と書く）。

帳簿はセーブと別のファイルなので、前のセーブに戻すとセーブと食い違う。
読んだセーブの日付より後のことを外し（`rewind`）、外す前の帳簿は `<世界名×主人公名>.history.json` に残す。

    控え    = [{until, ledger}, …]     `until` までに書かれたセーブには `ledger` が対になる（`read_ledger`）

主人は施設を建てたときに一緒に生まれ、その施設の主として立つ。
雇っているわけではない（表現の問題で、実際にどこかで雇うわけではない）。
宿屋の主が居るので、ゲームの宿泊（`VacationStartManager`）は主を引けて落ちない。

## 売上は訪ねて受け取る

日数が進んでも勝手には入らない。
建物へ行って「売上を受け取る」を押すと、前回受け取った日からの日数 × 1日の売上 が入る。
溜まるのは `HOLD_DAYS` 日ぶんまでで、それ以上は放置しても増えない
（主人が預かっている、という理屈）。

## 中身は本体の経路に任せる

**中の選択肢はゲームが `facility_type` から出す。** 宿屋の `宿泊する`、闘技場の `試合に出る` / `観戦する`、
店の売買、道場の訓練が実行時に足した建物でもそのまま出た（実機）。
だからこの MOD が足すのは `売上を受け取る` と、自分の宿屋の `無料で泊まる` と出口だけ。

ゲームが出すもののうち、**自分の宿の `宿泊する` だけは伏せる**（`modfacility` の `hide`。TECH.md §5.8）。
自分で建てた宿に宿代を払って泊まる理由が無い。
よその宿屋には掛からない（層は建物ごとに積むので、持ち株の宿にしか効かない）。

本体の経路には**実体ではなく素データを施設 id で引く**ものがある
（売買の `shopping_start_method_1`、闘技場の `ColosseumMatchStart.method`。GAME.md §2.28）。
実行時に足した施設はそこに無いので `KeyError` でワーカースレッドが死ぬ。
そこで `catalog` の `plain` が真の種類は `modfacility.register(plain=True)` で、
**中に立っている間だけ**素データの写しを `world_dict` / `save_data_dict` に置いてもらう。
保存の前に外れ、書き出しの直前にも網があるので、セーブにも `world_data.json` にも残らない。
進み（闘技場の `config` の `current_phase` / `enemy_data`）は実体と同じ辞書なので控えに載り、ロードで戻る。
写しが無いまま押されたときのために、本体の入口は網で包んで握る（`run_guarded`）。
"""

import copy
import datetime
import os
import sys
import time

from instantale_modloader import (choices, durations, frames, holdings, i18n, llm, loads,
                                  modfacility, modnpc, npcs, prices, saves, saving, stays, ui)
from instantale_modloader.state import (UNKNOWN_WORLD, WorldStore, ordered, other_save, playthrough_key,
                                        playthrough_key_of_dict)

from . import catalog

t = i18n.translator(__file__)


LOG_BASENAME = "facility_investment.log"

#: `modfacility` / `modnpc` に名乗る持ち主。控えの中でこの MOD の建物と主人を束ねる鍵。
OWNER = "331_facility_investment"

#: 周回ごとの控え `state\facility_investment\<世界名×主人公名>.json`。
STATE_DIRNAME = "facility_investment"
#: 前のセーブに戻す前の帳簿の控え `<世界名×主人公名>.history.json`。
HISTORY_SUFFIX = ".history.json"
#: 控えの件数の上限。超えたら古い方から捨てる。
MAX_HISTORY = 8
#: 更新日時の比べ方のゆとり（秒）。zip から戻したファイルの更新日時は2秒の刻みに丸められる。
SLACK = 2.0

#: 控えの置き場（`sys` の属性名）。注入し直しをまたいで残す。
STATE_STORE_ATTR = "__instantale_facility_investment_store__"

#: 押下を横取りするための印。他の MOD と別のキーにすること。
MARK = "mod_facility_investment"

#: 窓口 `choices` の MOD だけの画面の名前（出資の窓口・等級を選ぶ画面）。
DESK_SCREEN = "desk"
TIERS_SCREEN = "tiers"

#: 帳簿の1件に立てる「主人の好感度を初期値まで上げた」印（`heal_keeper`）。
WARMED_KEY = "keeper_warmed"

#: 役場の `facility_type`（実セーブで確認。GAME.md §2.7）。
OFFICE_FACILITY_TYPE = "administrative_office"

#: 店の種類。中身はどれも売買（`shopping_start_method_1`）。
SHOP_KINDS = ("general_store", "specialty_shop", "blacksmith")

#: 売買の入口。引数は `app` だけ（GAME.md §2.13.1）。
SHOP_CLS = "ShoppingStartManagerRemake"
#: ゲームの店の選択肢の文言（日本語の原文。画面には `i18n.game` の訳で出す）。
SHOP_CHOICE = "売買する"

#: 宿泊の入口。実測の署名は `(app, months, quality)`（GAME.md §2.17）。
STAY_CLS = "VacationStartManager"

#: ゲームの部屋選びの入口（`宿泊する(Nヵ月)`。spec は `DisplayVacationChoice`）。
ROOM_CLS = "DisplayVacationChoice"

#: 自分の宿で出さないゲームの選択肢（`modfacility` の `hide`。TECH.md §5.8）。
#: **自分の宿に宿代を取る宿泊を並べる理由が無い**。`無料で泊まる` で足りる。
#: よその宿屋には触らない（層は建物ごとなので、持ち株の宿にしか掛からない）。
HIDDEN_INN_CLASSES = (ROOM_CLS,)

#: 素データを引く本体の入口。写し（`plain`）が置いてあれば通る。落ちたときの網だけここで持つ。
#: `(包む先, 何の処理か, その網が効く種類)`。
GUARDED_PHASES = (
    # 闘技場の試合。`申し込む` で `method` が施設 id で `world_dict` を引く
    # （VERIFICATION.md §3.63）。
    ("__main__:ColosseumMatchStart.execute", "match", ("colosseum",)),
    # 売買。`shopping_start_method_1` が同じ引き方をする（GAME.md §2.28）。
    ("__main__:ShoppingStartManagerRemake.execute", "shopping", SHOP_KINDS),
    # 訓練。中で何を引くかは未測（VERIFICATION.md §3.63）。
    ("__main__:TrainingStartManager.execute", "training", ("training_facility",)),
    ("__main__:TrainingPhaseManager.execute", "training", ("training_facility",)),
)

# ---------------------------------------------------------------- 設定（mod.json）
# ここの定数だけが GUI から変えられる（ローダは入口モジュールのグローバルへ書き込む）。
# `catalog.py` へ移さないこと（TECH.md §3.8）。
COST_SCALE = 100
INCOME_SCALE = 100
HOLD_DAYS = 360

#: 「家と施設」の窓の等級の札の色（ローダの `holdings` の色の段）。
TIER_TONES = {"basic": "plain", "standard": "fair", "advanced": "good"}
STAY_QUALITY = "private_room"

#: 種類ごとの建設費と1日の売上、建てられる最低の規模。
#: 既定は `catalog.KINDS` の表と同じ。等級と街の規模の倍率はこの上に掛かるので、
#: この額は**並・町**のときの額そのもの。倍率（`COST_SCALE` / `INCOME_SCALE`）はさらにその上。
#: 名前は `<項目>_<種類を大文字にしたもの>`（`base_of` がこの規則で引く）。
COST_INN = 20000
INCOME_INN = 60
MIN_SIZE_INN = 'village'
COST_GENERAL_STORE = 25000
INCOME_GENERAL_STORE = 70
MIN_SIZE_GENERAL_STORE = 'village'
COST_BLACKSMITH = 40000
INCOME_BLACKSMITH = 100
MIN_SIZE_BLACKSMITH = 'village'
COST_SPECIALTY_SHOP = 45000
INCOME_SPECIALTY_SHOP = 110
MIN_SIZE_SPECIALTY_SHOP = 'village'
COST_TRAINING_FACILITY = 35000
INCOME_TRAINING_FACILITY = 80
MIN_SIZE_TRAINING_FACILITY = 'town'
COST_COLOSSEUM = 120000
INCOME_COLOSSEUM = 300
MIN_SIZE_COLOSSEUM = 'town'

#: 主人を誰が作るか。`llm` はゲームと同じ生成 AI に1回だけ聞く（建てるときだけ。数秒）。
#: `table` は `catalog.KEEPER_POOLS` の世界の言語の12人から選ぶ（待ち時間ゼロ、名前は使い回し）。
KEEPER_SOURCE = "llm"

# ---------------------------------------------------------------- 文言
#: 役場の窓口の名。「出資する」では何をして何を得るかが分からず、
#: 「施設を建てて売上を得る」は説明文で選択肢の名ではなかった。役場の他の項目
#: （市民権の発行）と同じ名詞の形にし、得られるものは本文で言う。
DESK_LABEL = i18n.mark("施設の建設（出資）")
#: 前の版の窓口の名。セーブに焼かれた古い選択肢を掃除するために残す（`OUR_LABEL_PREFIXES`）。
OLD_DESK_LABELS = ("出資する", "施設を建てて売上を得る")
BUILD_LABEL = i18n.mark("{kind}を建てる")
TIER_LABEL = i18n.mark("{tier}({price}G)")
STATUS_LABEL = i18n.mark("持っている施設")
#: ゲームのボタンと同じ字。画面ではゲームの訳（`i18n.game`）で出す。
CANCEL_LABEL = "やめる"
COLLECT_LABEL = i18n.mark("売上を受け取る({gold}G)")
COLLECT_EMPTY_LABEL = i18n.mark("売上を受け取る(まだ無い)")
#: 自分の宿屋の無料の宿泊。ゲームの `宿泊する` は自分の宿では伏せるので、泊まり方はこれだけ。
#: 同じ `宿泊する` を押させて宿代を後から返す形は、払って戻るのが見えず分かりづらい。
STAY_LABEL = i18n.mark("無料で泊まる")
#: ゲームのボタンと同じ字。画面ではゲームの訳（`i18n.game`）で出す。
LEAVE_LABEL = "出る"
#: 「売上を受け取る」を押したときにフェーズへ渡す字。
COLLECT_PRESS_TEXT = i18n.mark("売上")

BUILT_TEXT = i18n.mark("{area}の{ward}に{name}が建った。{keeper}が{role}として店を開けている。")
COLLECTED_TEXT = i18n.mark("{keeper}から{days}日ぶんの売上、{gold}Gを受け取った。")
NOTHING_TEXT = i18n.mark("{keeper}は帳簿を開いたが、まだ渡せるものは無いという。")
NO_GOLD_TEXT = i18n.mark("手持ちが足りない（{gold}G 必要だ）。")
NO_ROOM_TEXT = i18n.mark("{area}にこれ以上建てる余地は無いようだ（合計{slots}軒まで）。")
NO_SIZE_TEXT = i18n.mark("{area}の規模では{kind}は成り立たないと言われた。")
NO_HUB_TEXT = i18n.mark("この土地には建てられる場所が無いようだ。")
NO_CHARGE_TEXT = i18n.mark("手続きが済まなかった。")
DESK_TEXT = i18n.mark("建設費を払うと{area}（{size}）に主人つきの施設が建つ。"
                      "以後は建物を訪ねるたびに、溜まった売上（1日の額は種類と等級で決まる）を受け取れる。")
DESK_FULL_TEXT = i18n.mark("建設費を払うと{area}（{size}）に主人つきの施設が建ち、訪ねるたびに売上を受け取れる。"
                           "ただし、いまここに建てられるものは無い。条件はこうだ。")
DESK_NO_SIZE_TEXT = i18n.mark("{area}では施設の建設を受け付けていない（街でだけ建てられる）。")
GAME_FAILED_TEXT = i18n.mark("{name}は今日はここまでのようだ。出直したほうがよさそうだ。")
TIERS_TEXT = i18n.mark("{kind}の等級を選ぶ。1日の売上は 並 {basic}G / 上等 {standard}G / 最上 {advanced}G の見込み。")
STATUS_LINE_TEXT = i18n.mark("{name}（{area}・{ward}・{kind}・{tier}）: 売上 {gold}G（{days}日ぶん）")
STATUS_EMPTY_TEXT = i18n.mark("持っている施設は無い。")

#: 名前が読めないときの予備の呼び名（画面だけ。帳簿には書かない）。
WARD_FALLBACK = i18n.mark("区画")
KEEPER_FALLBACK = i18n.mark("主人")
AREA_FALLBACK = i18n.mark("この土地")
PLACE_FALLBACK = i18n.mark("ここ")

#: 「家と施設」の窓の施設の札。
CARD_CAPTION = i18n.mark("等級")
CARD_WHERE = i18n.mark("{kind}・{area}")
CARD_KEEPER = i18n.mark("主人")
CARD_OWED = i18n.mark("溜まった売上")
CARD_OWED_VALUE = i18n.mark("{gold}G（{days}日ぶん）")
CARD_METER_LEFT = i18n.mark("前に受け取った日")
CARD_METER_FULL = i18n.mark("保管上限 {days}日")
CARD_METER_LEFT_DAYS = i18n.mark("保管上限まであと{days}日")
CARD_NOTE = i18n.mark("1日の売上 {income}G　建設費 {price}G（{received}）")
CARD_FULL_CAUTION = i18n.mark("売上が保管上限に届いている。受け取りに行くまで、これ以上売上は保管できない。")
RECEIVED_NONE_TEXT = i18n.mark("まだ受け取っていない")
RECEIVED_TEXT = i18n.mark("受け取り済み {gold}G")
RECEIVED_PARTIAL_TEXT = i18n.mark("受け取り済み {gold}G 以上")
RECEIVED_UNKNOWN_TEXT = i18n.mark("受け取った額の記録なし")

#: `catalog.py` の画面に出る語と文型の原文。訳の印は catalog.py の素の `mark` に在り、ここは catalog の表から
#: 組んだ写し（`catalog_text` が訳を引く字を限るため）。
CATALOG_WORDS = frozenset(
    tuple(catalog.SIZE_LABEL.values()) + tuple(catalog.TIER_LABEL.values())
    + tuple(spec[key] for spec in catalog.KINDS.values() for key in ("label", "keeper_role"))
    + (catalog.REQUIREMENT_MIN_SIZE, catalog.SLOTS_TEXT, catalog.SLOTS_FULL_TEXT))


def catalog_text(text):
    """`catalog.py` の語・文型を画面の言語で（`CATALOG_WORDS`）。それ以外（種類の鍵のままの値など）はそのまま。"""
    return t(text) if isinstance(text, str) and text in CATALOG_WORDS else text

#: 主人を作らせる頼み文の名前（`output_data\<世界>\<PC>\<この名>\N.json` に残る）。
KEEPER_MANAGER = "mod_facility_keeper"
#: 待つ秒数。建てる操作の中で1回だけ呼ぶ。返らなければ表の人で建てる。
KEEPER_TIMEOUT = 90

#: 印を失った残骸を文言で見分けて掃除するための前方一致（TECH.md §6.2）。
OUR_LABEL_PREFIXES = ((DESK_LABEL, STATUS_LABEL) + OLD_DESK_LABELS
                      + tuple(BUILD_LABEL.format(kind=spec["label"])
                              for spec in catalog.KINDS.values())
                      + ("並(", "上等(", "最上("))


def our_labels(app=None):
    """窓口 `choices` に渡す掃除の前方一致。原文（`OUR_LABEL_PREFIXES`）に、今の言語と英語の訳を足す。

    英語で遊んで焼かれたボタンも、印を失った残骸として外せるように。
    等級のボタンは値札が動くので、額の前まで（`並(` / `Basic (`）を鍵にする。
    """
    out = list(OUR_LABEL_PREFIXES)
    for lang in (None, "en"):
        def tr(text, lang=lang):
            return t.lookup(text, lang)
        out.extend((tr(DESK_LABEL), tr(STATUS_LABEL)))
        out.extend(_fmt(tr(BUILD_LABEL), kind=tr(spec["label"])) for spec in catalog.KINDS.values())
        head = tr(TIER_LABEL).split("{price}", 1)[0]
        out.extend(_fmt(head, tier=tr(label)) for label in catalog.TIER_LABEL.values())
    found = []
    for label in out:
        if isinstance(label, str) and label and label not in found:
            found.append(label)
    return found


def main_module():
    """ゲーム本体のモジュール（`instantale.py`）。"""
    return sys.modules.get("__main__")


def keeper_pool():
    """主人の候補の並び（`catalog.KEEPER_POOLS`）。世界の言語（今のプロンプトの言語）の名簿で、表に無い言語は英語の名簿。

    主人の素データは世界に書かれ、その世界の会話のプロンプトに入る（英語表示では英語の世界だけが開く。GAME.md §2.12.3）。
    名簿は語の並びなので `t.pick` で引く（TECH.md §5.17）。前の版は表に無い言語を日本語の名簿に落としていた。
    """
    return t.pick(catalog.KEEPER_POOLS, _lang=world_language())


def world_language():
    """主人の素データ（素性の文・関係の語）と主人を作らせる答えを書く言語。今のプロンプトの言語で、`keeper_pool` と同じ決め方。

    `catalog` の言語ごとの表に無い言語は、`catalog.form_of` が英語の形に落とす。
    """
    return llm.prompt_language()


#: 設定の文型を埋める。書式に無い名前は `{名前}` のまま残し、壊れた書式は素の文字列で返す（ローダの `frames.safe_format`）。
_fmt = frames.safe_format


def ordered_bucket(bucket):
    """控えの項目の並び（ローダの `state.ordered`）。辞書でなければそのまま返す。"""
    return ordered(bucket, ("holdings",)) if isinstance(bucket, dict) else bucket


def fighters_so_far(app, record):
    """この闘技場に既に出た相手の名前。ゲームが `config["enemy_data"]` に貯める順。"""
    place = modfacility.get(app, record.get("facility"))
    config = getattr(place, "config", None) if place is not None else None
    enemies = config.get("enemy_data") if isinstance(config, dict) else None
    if not isinstance(enemies, dict):
        return []
    names = []

    def key_of(item):
        try:
            return int(item[0])
        except (TypeError, ValueError):
            return 0
    for _key, entry in sorted(enemies.items(), key=key_of):
        data = entry.get("data") if isinstance(entry, dict) else None
        name = data.get("name") if isinstance(data, dict) else None
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names

class _LocationView(object):
    """`location` の身代わり。`description` だけ差し替え、ほかは本物へ素通し。"""
    def __init__(self, target, description):
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "description", description)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_target"), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_target"), name, value)

def vary_location(location, names, lang=None):
    """相手を作る頼み文に渡す `location` に、既出の闘士の一文（言語 `lang` の形。省けば日本語）を足したものを返す。

    ゲームの頼み文は施設の名前と概要（`description`）だけを読む（`output_data` の記録。
    VERIFICATION.md §3.63）ので、概要の末尾に足す。本物の施設には書かない（身代わりを渡す）。
    `location` は辞書のことも実体のこともありうるので両方受ける。

    既に同じ一文が入っていれば足さない。`334_colosseum_custom` もどの闘技場にも同じ一文を足し、
    読む順ではあちらが外側の包みになる（先に足す）ので、こちらで見ないと二重になった（実機）。
    見分けは同じ言語の頭の句（334 も同じ言語で書く）。
    """
    note = catalog.arena_variety_note(names, lang)
    if not note or location is None:
        return location
    head = catalog.arena_variety_head(lang)
    if isinstance(location, dict):
        if head in (location.get("description") or ""):
            return location
        copied = dict(location)
        copied["description"] = "{}\n{}".format(location.get("description") or "", note).strip()
        return copied
    description = getattr(location, "description", None)
    if head in (description or ""):
        return location
    return _LocationView(location, "{}\n{}".format(description or "", note).strip())


def apply(ctx):
    store = getattr(sys, STATE_STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {
            "worlds": WorldStore(ctx, STATE_DIRNAME, order=ordered_bucket),
            "state": {
                # 自前のフェーズが動いている間の旗。連打の2発目を捨てる。
                "acting": False,
                # 窓口 `choices` の持ち主の名前（`provide` が返す）。
                "owner": None,
                # 自分の宿屋での宿泊。`{"facility": id, "name": …, "quality": …}`。
                # 宿代を前払いする部屋を覚える。
                "own_stay": None,
                # 前の日付のセーブに戻して、まだファイルへ書いていない帳簿の鍵（`rewind` / `note_saved`）
                "rewound": None,
                # 戻す前の帳簿 `{"key", "until", "ledger"}`。戻した帳簿をファイルへ書くときに控えへ移す（`keep_ledger`）
                "kept": None,
                # 読んでいるセーブの `(読み始めた時刻, ファイルの更新日時)`。ロードの間だけ
                "loading": None,
                # 一度書いた WARN の覚え。
                "warned": set(),
                # 主人の姿を書いた建物（訪ねるたびに1度）。
                "noted": None,
            },
        }
        setattr(sys, STATE_STORE_ATTR, store)
    state = store["state"]
    #: この世代で `modnpc` の層を積んだ主人。`apply()` ごとに空から始まるので、
    #: 注入し直せば層は積み直る（登録簿は注入をまたいで生きる。TECH.md §5.7）。
    keepers_registered = set()

    write = ctx.logger(LOG_BASENAME)
    worlds = store["worlds"].rebind(ctx, write)
    if "histories" not in store:
        store["histories"] = WorldStore(ctx, STATE_DIRNAME, suffix=HISTORY_SUFFIX, default=list)
    histories = store["histories"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="investment", mark=MARK)
    # 所持金を動かして帳簿を進めたら、ゲーム自身の保存を少し後に1回呼ぶ（`ui.saver`）。
    # 帳簿はその場でファイルになるが、所持金がセーブに入るのは次の保存のとき。
    # 保存しないまま落ちると、建物がタダで残り、受け取った売上は消えて `collected` だけ進む。
    save_soon = ui.saver(ctx, write, "investment")
    later = ui.scheduler(ctx, "investment")

    # 建物と主人はローダが持つ。関所は何本の MOD が呼んでも1つしか立たない。
    modfacility.install(ctx, write=write)
    modnpc.install(ctx, write=write)

    # ------------------------------------------------------------ 補助
    # 鍵ごとに1回だけ書く（ローダの `ctx.once`）。覚えは注入をまたぐ sys の器に置き、直ったら `forget` で落とす。
    warn_once = ctx.once(write, store=state["warned"])

    # ------------------------------------------------------------ 控え
    def current_key(app):
        """いまの周回の鍵（世界×主人公。`state.playthrough_key`）。

        帳簿を世界名だけで引くと、主人公が死んで同じ世界で作り直したときに
        前の主人公の建物と主人が新しい主人公に引き継がれる（実機）。
        ロードの建て直しの間は `world_loaded` が引数のセーブから決めた鍵を使う
        （`app` の辞書と `player` はまだ前の周回を指していることがある）。
        """
        override = state.get("key_override")
        return override if override else playthrough_key(app)

    def bucket_of(key):
        bucket = worlds.load(key)
        bucket.setdefault("holdings", [])
        return bucket

    def holdings_of(app):
        key = current_key(app)
        if not key or key == UNKNOWN_WORLD:
            return []
        return [h for h in bucket_of(key).get("holdings") or [] if isinstance(h, dict)]

    def holding_of(app, facility_id):
        for record in holdings_of(app):
            if str(record.get("facility") or "") == str(facility_id):
                return record
        return None

    def holdings_in(app, area_id):
        return [h for h in holdings_of(app) if str(h.get("area")) == str(area_id)]

    def save(app):
        key = current_key(app)
        if not key or key == UNKNOWN_WORLD:
            return
        if state.get("rewound") == key:
            if state.get("key_override"):
                return              # ロードの間の手直し。戻した帳簿は次のゲームの保存で書く（`note_saved`）
            keep_ledger(key)
        worlds.save(key)

    def history_of(key):
        """戻す前の帳簿の控え（`until` の順）。形の崩れた行は除く。"""
        return sorted((e for e in histories.load(key) if isinstance(e, dict) and isinstance(e.get("ledger"), dict)
                       and frames.is_number(e.get("until"))), key=lambda e: e["until"])

    def keep_ledger(key):
        """戻す前の帳簿を控えのファイルへ残す（戻した帳簿をファイルへ書く直前）。"""
        kept = state.get("kept")
        if not kept or kept["key"] != key:
            return
        state["kept"] = None
        with histories.lock:
            entries = history_of(key)
            if entries and entries[-1]["ledger"] == kept["ledger"]:
                entries[-1]["until"] = max(entries[-1]["until"], kept["until"])     # 中身が同じなら期間を延ばす
            else:
                entries.append({"until": kept["until"], "ledger": kept["ledger"]})
            entries.sort(key=lambda e: e["until"])
            histories.load(key)[:] = entries[-MAX_HISTORY:]
            histories.save(key)

    # ------------------------------------------------------------ 種類ごとの値
    def setting_of(prefix, kind):
        """`<prefix>_<種類>` の設定。宣言が無ければ None（表の値が使われる）。

        モジュールのグローバルから引く（ローダは `apply()` の前にそこへ書き込む。TECH.md §3.8）。
        18個の分岐を書く代わりに規則で引くので、種類が増えても宣言を足すだけでよい。
        """
        return globals().get("{}_{}".format(prefix, str(kind).upper()))

    def base_cost(kind):
        return setting_of("COST", kind)

    def base_income(kind):
        return setting_of("INCOME", kind)

    def min_size_of(kind):
        return setting_of("MIN_SIZE", kind)

    def cost_of(kind, tier, size):
        return catalog.cost_of(kind, tier, size, COST_SCALE, base=base_cost(kind))

    def income_of(kind, tier, size):
        return catalog.income_per_day(kind, tier, size, INCOME_SCALE,
                                      base=base_income(kind))

    # ------------------------------------------------------------ 街の規模と軒数
    def area_size(app, area_id):
        """街の規模。街でなければ None。

        実行時の `Area.size` は読めないので素データから取る（ローダの `ui.area_size`。GAME.md §2.7）。
        """
        return catalog.normalize_size(ui.area_size(app, area_id))

    def built_here(app, area_id):
        """その街にこの MOD で建てた軒数。種類は問わない。

        **ゲームが最初から置いた施設は数えない**。
        上限は「その街に合計で何軒建てられるか」なので、素の街の中身とは別の話。
        """
        return len(holdings_in(app, area_id))

    def room_for(app, area, kind):
        """建ててよいか。`(可否, 理由)`。理由は `size` / `cap` / `hub` / None。"""
        area_id = ui.area_id_of(area)
        size = area_size(app, area_id)
        if size is None or not catalog.allowed(kind, size, min_size_of(kind)):
            return False, "size"
        if built_here(app, area_id) >= catalog.slots(size):
            return False, "cap"
        node, hub = modfacility.hub_of(area)
        if node is None or hub is None:
            return False, "hub"
        return True, None

    # ------------------------------------------------------------ 建物と主人
    def facility_id_for(area_id, serial):
        return modfacility.make_id(OWNER, "{}-{}".format(area_id, serial))

    def keeper_id_for(area_id, serial):
        return modnpc.make_id(OWNER, "keeper-{}-{}".format(area_id, serial))

    def next_serial(app, area_id):
        """この土地で使っていない番号。

        戻す前の帳簿の建物の番号も避ける。同じ id になると、そのセーブへ帰ったときに
        ローダの控えの写しから、別の続きで建てた建物と主人が建つ。
        """
        key = current_key(app)
        ledgers = [entry["ledger"] for entry in history_of(key)] if key and key != UNKNOWN_WORLD else []
        kept = state.get("kept")
        if kept and kept["key"] == key:
            ledgers.append(kept["ledger"])
        others = [h for ledger in ledgers for h in ledger.get("holdings") or []
                  if isinstance(h, dict) and str(h.get("area")) == str(area_id)]
        used = set()
        for record in holdings_in(app, area_id) + others:
            tail = str(record.get("facility") or "").rsplit("-", 1)[-1]
            if tail.isdigit():
                used.add(int(tail))
        serial = 1
        while serial in used:
            serial += 1
        return serial

    def per_day(record):
        return income_of(record.get("kind"), record.get("tier"), record.get("size"))

    def owed(app, record):
        """いま受け取れる売上と、その日数。`(金額, 日数)`。"""
        today = ui.game_day(app)
        since = record.get("collected")
        if today is None or not isinstance(since, int):
            return 0, 0
        days = max(0, min(int(today) - since, int(HOLD_DAYS)))
        return days * per_day(record), days

    def investor_name(app, record=None):
        """出資者（プレイヤー）の名。帳簿に控えた名 → いまのプレイヤー名。"""
        name = (record or {}).get("investor") if isinstance(record, dict) else None
        if not name:
            name = getattr(getattr(app, "player", None), "name", None)
        return str(name) if name else ""

    def keeper_name(app, record):
        """主人の名。帳簿に控えた名 → 実体の名 → 鍵から引いた名。

        控えを先に見るのは、**建て直しても同じ人**にするため。
        """
        stored = record.get("keeper_name") if isinstance(record, dict) else None
        if stored:
            return str(stored)
        handle = modnpc.get(app, record.get("keeper"))
        name = getattr(handle, "name", None) if handle is not None else None
        return name or catalog.keeper_choice(record.get("keeper"), pool=keeper_pool())[0]

    def generate_keeper(app, record, taken, places):
        """建物の名前・説明と主人をゲームと同じ生成 AI に作らせる。`(主人の素データ, 施設名, 説明)`。

        呼ぶのは**建てるときの1回だけ**。答えは帳簿に控えるので、
        建て直しでもロードでも二度と呼ばない（同じ建物と同じ人が戻る）。
        作れなければ `(None, "", "")` で、呼ぶ側が表から選ぶ。
        説明は施設名と組で使う（名前が表へ降りたら説明も表の文にする）。
        """
        if str(KEEPER_SOURCE).lower() != "llm":
            return None, "", ""
        structure = llm.create_structure(ctx, "FacilityKeeper", {
            "name": (str, ...), "category": (str, ...),
            "speech_style": (str, ...), "personality": (str, ...),
            "profile": (str, ...), "facility_name": (str, ...),
            "facility_description": (str, ...),
        }, label="investment")
        if structure is None:
            write("keeper: cannot build the structure; using the table")
            return None, "", ""
        system, user = catalog.keeper_prompt(
            record.get("kind"), record.get("tier"), record.get("area_name"),
            record.get("size"), ui.world_overview(app),
            record.get("investor"), taken, places)
        # プロンプトは日本語のまま。日本語でない世界では出力の言語の指示を足す（TECH.md §5.3「出力の言語の指示」）。
        # 指示の言語は LLM に書かせる言語（`add_language_rule` の既定の `llm.output_language()`）。
        # 前の版はプロンプトの言語を渡していた（ru 表示では英語で書かせていた）。
        lang = world_language()
        answer = llm.ask(ctx, KEEPER_MANAGER,
                         llm.add_language_rule([{"role": "system", "content": system},
                                                {"role": "user", "content": user}]),
                         timeout=KEEPER_TIMEOUT, structure=structure,
                         label="investment", write=write)
        made_name = catalog.made_name_from(answer, places, lang=lang)
        made_description = catalog.made_description_from(answer, lang=lang) if made_name else ""
        fields = catalog.keeper_fields_from(
            answer, record.get("kind"), record.get("area_name"),
            made_name or record.get("name"),
            record.get("keeper"), investor=record.get("investor"), taken=taken, pool=keeper_pool(),
            lang=lang)
        if fields is None:
            write("keeper: the answer was not usable; using the table")
            return None, made_name, made_description
        write("keeper: {!r}（{}）was made for {!r}".format(
            fields.get("name"), fields.get("category"), made_name or record.get("name")))
        return fields, made_name, made_description

    def keeper_names(app, skip=None):
        """新しい主人が避ける名前。**その世界で使われている名前を全部**。

        自分の帳簿の主人に加えて、ローダの窓口（`modnpc.names_in_use`）が返す
        素の NPC・実行時の名簿・他の MOD の NPC・プレイヤーまで見る。
        名前が重なると、**名前でしか相手を引けない場所**で別人に当たる
        （ゲームの人物欄。VERIFICATION.md §3.68）。
        """
        found = []
        for record in holdings_of(app):
            if record is skip:
                continue
            name = keeper_name(app, record)
            if name and name not in found:
                found.append(name)
        mine = str(skip.get("keeper") or "") if isinstance(skip, dict) else ""
        for name in modnpc.names_in_use(app, skip=[mine] if mine else ()):
            if name not in found:
                found.append(name)
        return found

    def place_names(app, skip=None):
        """その世界の施設の名前。新しい建物はこれと重ならないように選ぶ。"""
        return [str(record.get("name") or "") for record in holdings_of(app)
                if record is not skip and record.get("name")]

    def sells_already(app):
        """立っている施設にゲームの「売買する」が付いているか（`choices` か、いまのボタン）。"""
        facility = ui.current_facility(app)
        if ui.choice_key(getattr(facility, "choices", None), SHOP_CHOICE) is not None:
            return True
        return any(ui.spec_cls_name(entry) == SHOP_CLS for entry in getattr(app, "buttons", None) or [])

    def building_choices(app, facility_id):
        """建物の中の選択肢。出口はローダが足す。"""
        record = holding_of(app, facility_id)
        if record is None:
            return []
        # 宿泊の最中（活動の選択肢）に混ぜないのはローダの判定（`is_top_screen`）。
        # ここで `own_stay` を見ていたら、終える処理の中の組み直しに旗が間に合わず
        # 2つだけの画面で止まった（実機）。画面の判断は1か所（TECH.md §5.8）。
        out = []
        kind = record.get("kind")
        # 自分の宿屋の泊まり方はこれだけ（ゲームの `宿泊する` は `HIDDEN_INN_CLASSES` で伏せる）。
        # 同じ入口を押させて後から返す形は、払って戻るのが見えず分かりづらい。
        if kind == "inn":
            out.append({"key": "stay", "label": t(STAY_LABEL),
                        # 伏せたゲームの `宿泊する` と同じ並びで出す。
                        "replaces": ROOM_CLS,
                        "on": lambda info: act(info["app"], "stay", facility_id)})
        # ゲームが鍛冶屋に付ける選択肢は「装備の強化」だけで、売買が無い（雑貨店と専門店には付く）。
        # 街の鍛冶屋に売買を足す MOD（`340_`）は MOD の施設を対象にしないので、自分の鍛冶屋にはここで足す。
        if kind == "blacksmith" and not sells_already(app):
            out.append({"key": "trade", "label": i18n.game(SHOP_CHOICE),
                        "on": lambda info: act(info["app"], "trade", facility_id)})
        # 闘技場の `試合に出る` はゲーム自身が出す（`colosseum` 型。実機）。こちらは足さない。
        gold, _days = owed(app, record)
        label = t(COLLECT_LABEL, gold=ui.money(gold)) if gold > 0 else t(COLLECT_EMPTY_LABEL)
        out.append({"key": "collect", "label": ui.rewrite_coins(label),
                    "on": lambda info: act(info["app"], "collect", facility_id)})
        return out

    def description_of_record(record):
        """建物の説明。帳簿の `description` → 種類と等級の表の文（世界の言語の表）。"""
        text = record.get("description")
        if isinstance(text, str) and text.strip():
            return text.strip()
        return catalog.description_of(record.get("kind"), record.get("tier"), lang=world_language())

    def fill_descriptions(app):
        """`description` を持たない持ち株に表の文を書く。書いたら帳簿を保存する。

        版49 より前に建てた持ち株は説明を持たない。項目が帳簿に在れば、
        ファイルを書き換えるだけで説明を変えられる（DOC.md「建物の名前と説明」）。
        `name` のすぐ後に入れて、帳簿の項目の並びを新築と揃える。
        """
        filled = 0
        for record in holdings_of(app):
            if isinstance(record.get("description"), str):
                continue
            # 書くのは説明を持たない持ち株だけ（書いてある説明は言語によらず書き換えない）。
            text = catalog.description_of(record.get("kind"), record.get("tier"), lang=world_language())
            items =[(k, v) for k, v in record.items() if k != "description"]
            record.clear()
            for k, v in items:
                record[k] = v
                if k == "name":
                    record["description"] = text
            record.setdefault("description", text)
            filled += 1
        if filled:
            save(app)
            write("investment: wrote the table description into {} holding(s)".format(filled))
        return filled

    def match_ledger(facility, record):
        """建っている実体の名前と説明を帳簿に揃える。揃えた項目名を返す。

        読み込みでは、ローダの建て直し（`restore_world`）が控えの写しで先に建てることがある。
        写しは前の保存のときの値なので、帳簿を書き換えた後だと古い名前で建つ。
        帳簿を正として、ここで上書きする（DOC.md「建物の名前と説明」）。
        """
        changed = []
        for field, value in (("name", record.get("name")),
                             ("description", description_of_record(record))):
            if not isinstance(value, str) or not value.strip():
                continue
            if getattr(facility, field, None) == value:
                continue
            try:
                setattr(facility, field, value)
                changed.append(field)
            except Exception:
                ctx.log_exc("investment: cannot set the {} of {!r}".format(
                    field, record.get("facility")))
        if changed:
            write("investment: {} of {} set from the ledger".format(
                "/".join(changed), record.get("facility")))
        return changed

    def register_holding(record):
        """持ち株1つぶんの層を積む（建物と主人）。"""
        facility_id = str(record.get("facility") or "")
        keeper_id = str(record.get("keeper") or "")
        if not facility_id or not keeper_id:
            return ""

        modfacility.register(
            OWNER, facility_id=facility_id,
            fields={"name": record.get("name") or "",
                    "description": description_of_record(record),
                    "facility_type": record.get("kind"),
                    "tier": record.get("tier"),
                    "owner": keeper_id},
            choices=lambda info: building_choices(info["app"], info["facility_id"]),
            # 登録は塗り直しのたびに走るので、言語を替えても次の塗り直しで出口の字が揃う。
            exit_label=lambda: i18n.game(LEAVE_LABEL),
            # 持ち株の建物はロードで必ず建ち直る（手放す経路がまだ無い）。
            keep_inside=True,
            # 自分の宿ではゲームの `宿泊する`（宿代を取る）を出さない。
            hide=HIDDEN_INN_CLASSES if record.get("kind") == "inn" else None,
            # 入口ではなく、入口の下の区画の1つに繋ぐ。
            # 入口に置くと街に着いた瞬間に店が見え、区画を回っても見つからない。
            hub="ward",
            # ゲームが素データを施設 id で引く種類（売買・闘技場の試合）だけ、
            # 中に立っている間だけ写しを置いてもらう。宿屋は要らない
            # （`VacationStartManager` は実体で足りた）ので、余計な写しは置かない。
            plain=catalog.needs_plain(record.get("kind")),
            # 絵は描かない。ゲームが名前で引いて生成する（`modfacility は絵に触らない`。TECH.md §5.8）。
            on={"leave": lambda info: end_stay(info["app"], "left the building")},
            write=write)
        # 主人の層は**この世代のこのロードで1度だけ**積む（ロードのたびに積み直す）。塗り直しのたびに呼ぶとログが毎手流れる。
        # 「登録簿に層が在れば積まない」にすると、注入し直しても前の版の層が残り、
        # 新しく足した `notes` が頼み文に出ない（VERIFICATION.md §3.63）。
        if keeper_id not in keepers_registered:
            keepers_registered.add(keeper_id)
            # 建てたときに作った主人（LLM か表）を帳簿から使う。
            # 無ければ表から組む（主人を帳簿に控える前に建てた持ち株）。
            made = record.get("keeper_fields")
            fields = dict(made) if isinstance(made, dict) and made.get("name") else \
                catalog.keeper_fields(record.get("kind"), record.get("area_name"),
                                      record.get("name"), keeper_id,
                                      investor=record.get("investor"),
                                      name=record.get("keeper_name"), pool=keeper_pool(),
                                      lang=world_language())
            modnpc.register(
                OWNER, npc_id=keeper_id,
                fields=fields,
                # 会話の頼み文に毎回足す。相手が出資者本人だと主人に分からせる
                # （`profile` は控えの写しが勝つので、出資者の一文を持たずに生まれた主人にはここでしか届かない）。
                # 文の言語は足す先のリクエストの言語（`info["lang"]`。無ければ今のプロンプトの言語）。
                notes=lambda info: catalog.keeper_notes(
                    investor_name(info.get("app"), record), record.get("name"),
                    lang=info.get("lang") or llm.prompt_language()),
                write=write)
        return facility_id

    def heal_keeper(app, keeper_id, world=None, record=None):
        """`experience_level` を持たずに生まれた主人に埋める。好感度の引き上げは建物ごとに1回だけ。

        控えの写しは層の初期値より勝つので（`modnpc.spawn`）、None のまま写った主人は
        建て直しても None のまま。詳細生成がこれを掛け算に使って落ちる（VERIFICATION.md §3.63）。
        好感度は帳簿の `WARMED_KEY` で1回に限る。毎回上げると、遊んで下がった好感度が
        ロードのたびに初期値へ戻る。
        """
        handle = modnpc.get(app, keeper_id, world=world)
        if handle is None:
            return False
        healed = False
        try:
            if getattr(handle, "experience_level", None) is None:
                handle.experience_level = catalog.KEEPER_LEVEL
                write("keeper: {} had no experience_level; set to {}".format(
                    keeper_id, catalog.KEEPER_LEVEL))
                healed = True
            if record is None or not record.get(WARMED_KEY):
                if warm_keeper(handle):
                    write("keeper: {} now holds the investor in some regard (affinity {})".format(
                        keeper_id, catalog.KEEPER_AFFINITY))
                    healed = True
                if record is not None:
                    record[WARMED_KEY] = True
                    save(app)
        except Exception:
            ctx.log_exc("investment: cannot heal the keeper {}".format(keeper_id))
        return healed

    def warm_keeper(handle):
        """主人のプレイヤーへの好感度が初期値より低ければ上げる。上げたら True。

        好感度の初期値（`catalog.KEEPER_AFFINITY`）を置く前に生まれた主人は「警戒心がある」（`affinity` 0）のまま。
        会話で育った値は下げない（初期値より上ならそのまま）。
        """
        relationship = getattr(handle, "relationship", None)
        if not isinstance(relationship, dict):
            relationship = {}
            handle.relationship = relationship
        lang = world_language()
        player = npcs.player_row(handle)        # 欄の読み取りはローダの npcs（作るのはここ）
        if player is None:
            relationship["player"] = dict(catalog.keeper_relationship(lang)["player"])
            return True
        affinity = npcs.affinity_value(handle)  # float の扱いをほかの MOD と揃える（読めなければ None）
        if affinity is not None and affinity >= catalog.KEEPER_AFFINITY:
            return False
        player["affinity"] = catalog.KEEPER_AFFINITY
        tags = player.get("relationship")
        # 関係の語は世界の言語で書く。既に入っているかは全部の言語の語で見る（前に書いた語を二重にしない）。
        if isinstance(tags, list) and not any(word in tags for word in catalog.INVESTOR_LABELS.values()):
            tags.append(catalog.form_of(catalog.INVESTOR_LABELS, lang))
        return True

    # ctx の値は apply() の間だけ（TECH.md §6.1）。フックから呼ぶ note_keeper のために控える。
    generation = getattr(ctx, "generation", None)

    def note_keeper(app, record, facility, world=None):
        """主人のいまの姿を、建物に立っている間に1度だけ書く（一覧に出ないときの手掛かり）。

        会話の一覧は `world.characters` を舐めて各人物の `.location` と `.config` を読む
        （`229_` の実測）。どちらで落ちたかを後から読めるように、同じものを並べる。
        """
        keeper_id = str(record.get("keeper") or "")
        facility_id = str(record.get("facility") or "")
        if not modfacility.inside(app, facility_id):
            state["noted"] = None
            return
        token = (facility_id, generation)
        if state.get("noted") == token:
            return
        state["noted"] = token
        target = world if world is not None else getattr(app, "world", None)
        roster = getattr(target, "characters", None)
        instance = roster.get(keeper_id) if isinstance(roster, dict) else None
        player = getattr(app, "player", None)
        player_at = getattr(player, "location", None)
        rec = modnpc.registry().get(keeper_id) or {}
        at = getattr(instance, "location", None)
        write("keeper: {} in_roster={} record_has_instance={} same_instance={} "
              "location_is_building={} location_is_player_location={} location_id={!r} "
              "current_area_is_player_area={} config={!r} level={!r} "
              "in_facility_characters={} owner={!r}".format(
                  keeper_id, instance is not None, rec.get("character") is not None,
                  rec.get("character") is instance, at is facility, at is player_at,
                  getattr(at, "id", None),
                  getattr(instance, "current_area", None) is getattr(player, "current_area", None),
                  getattr(instance, "config", None), getattr(instance, "experience_level", None),
                  keeper_id in (getattr(facility, "characters", None) or []),
                  getattr(facility, "owner", None)))

    def keeper_at(app, keeper_id, facility, world=None):
        """主人が**その建物の実体**に立っているか。

        記録（`placed`）ではなく実体の `.location` を見る。
        世界を読み直すと施設もエリアも別のオブジェクトになるので、
        記録だけで判じると古い世界の建物に立ったままの人物を「置いてある」と読む
        （実機。会話の一覧から主人が消えた）。
        """
        if facility is None:
            return False
        handle = modnpc.get(app, str(keeper_id), world=world)
        character = getattr(handle, "character", None) if handle is not None else None
        if character is None or getattr(character, "location", None) is not facility:
            return False
        # 中に立っているなら、プレイヤーが立っている実体とも同じでなければ置き直す
        # （建て直しで別のオブジェクトになった建物に居残っている形）。
        player_at = getattr(getattr(app, "player", None), "location", None)
        if player_at is not None and not isinstance(player_at, (str, int)) \
                and str(getattr(player_at, "id", "")) == str(getattr(facility, "id", "")) \
                and player_at is not facility:
            return False
        return True

    def apply_holdings(app, world, key, why, save_data_dict=None):
        """控えの持ち株をこの世界へ当てる。建てた棟数を返す。

        ロードの直後と、選択肢が組まれるたびに呼ばれる。既に立っているものは何もしない。
        主人は建物が立った後に置く（フレームワークどうしは順序を約束しない。TECH.md §5.8）。
        `save_data_dict` はロードの直後だけ渡す（`settle_keeper_names` が今の世界の名前を読む）。
        """
        areas = ui.areas_of_world(world)
        if not areas:
            return 0
        if key:
            fill_descriptions(app)
        built = 0
        for record in holdings_of(app) if key else []:
            area_id = str(record.get("area") or "")
            if area_id not in areas:
                warn_once(("area", key, area_id),
                          "WARN {}: area {!r} is not in this world".format(why, area_id))
                continue
            facility_id = register_holding(record)
            if not facility_id:
                continue
            standing = bool((modfacility.registry().get(facility_id) or {}).get("placed"))
            facility = modfacility.spawn(app, facility_id, area_id, world=world, write=write)
            if facility is None:
                warn_once(("hub", key, area_id),
                          "WARN {}: {!r} is not standing in area {!r}".format(
                              why, record.get("name"), area_id))
                continue
            match_ledger(facility, record)
            keeper_id = str(record.get("keeper"))
            # 名簿も**読み直しの最中は `world` 側**（`app.world` はまだ前の世界）。
            roster = getattr(world if world is not None
                             else getattr(app, "world", None), "characters", None)
            if not (isinstance(roster, dict) and keeper_id in roster):
                # 居なければ組む。毎手呼ぶと `modnpc` が毎回 `is in the world` を書く
                # （組み直してはいないが、ログが選択肢の回数だけ伸びる）。
                modnpc.spawn(app, keeper_id, world=world, write=write)
            if not keeper_at(app, keeper_id, facility, world=world):
                modnpc.place(app, keeper_id, area_id, facility_id, owner=True,
                             world=world, write=write)
            heal_keeper(app, keeper_id, world=world, record=record)
            note_keeper(app, record, facility, world=world)
            warn_once.forget(("hub", key, area_id), ("area", key, area_id))
            if not standing:
                built += 1
        settle_keeper_names(app, world=world, save_data_dict=save_data_dict)
        if built:
            write("{}: {} building(s) standing in world {!r}".format(why, built, key))
        return built

    def settle_keeper_names(app, world=None, save_data_dict=None):
        """帳簿に主人の名を控える。重なっていたら後の方を空いている名前へ寄せる。

        鍵から選ぶだけでは候補が少なく、4軒目で重なる（VERIFICATION.md §3.63）。
        いまは建てたときに控えるが、**控える前に建てた持ち株には控えが無い**ので、ここで埋める。
        埋めるついでに、重なっている分だけ空いている名前へ寄せる（その1回だけ実体の名も変える）。

        **見るのは自分の主人だけではない。** その世界で使われている名前を全部
        （素の NPC・他の MOD の人物・プレイヤー。`modnpc.names_in_use`）先に置いてから
        突き合わせる。名前が重なると、ゲームが名前で人を扱う経路
        （立ち絵のフォルダ・LLM へ渡す名前の列挙）で別人に当たるため（VERIFICATION.md §3.68）。
        数えるのは**今の世界**の名前だけ。ロードの最中は `app.world` も `app` の辞書も
        前の周回のことがあるので、`world` と引数のセーブ（`save_data_dict`）を渡して読ませる。
        前の周回の名前で改名された主人は戻さない（帳簿の名前がそのまま続く）。
        """
        own = [str(record.get("keeper")) for record in holdings_of(app)
               if record.get("keeper")]
        used = list(modnpc.names_in_use(app, skip=own, world=world,
                                        save_data_dict=save_data_dict))
        changed = False
        for record in holdings_of(app):
            keeper_id = record.get("keeper")
            name = record.get("keeper_name")
            handle = modnpc.get(app, keeper_id, world=world) if keeper_id else None
            if not name:
                name = getattr(handle, "name", None) \
                    or catalog.keeper_choice(keeper_id, pool=keeper_pool())[0]
            if name in used:
                was, name = name, catalog.keeper_choice(keeper_id, used, pool=keeper_pool())[0]
                if name in used:
                    warn_once(("keeper-name", keeper_id),
                              "WARN keeper: {!r} is already used in this world and the "
                              "table has no free name; leaving {} as it is".format(
                                  was, keeper_id))
                    name = was
                else:
                    # 控えの素データにも同じ名前を書く。建て直しはこちらが勝つので、
                    # 直さないと次のロードで元の名前に戻る。
                    made = record.get("keeper_fields")
                    if isinstance(made, dict) and made.get("name"):
                        made["name"] = name
                        changed = True
                    if handle is not None and getattr(handle, "name", None) != name:
                        try:
                            handle.name = name
                        except Exception:
                            ctx.log_exc(
                                "investment: cannot rename the keeper {}".format(keeper_id))
                    write("keeper: {} was renamed {!r} -> {!r} "
                          "(the name was already used in this world)".format(
                              keeper_id, was, name))
            if record.get("keeper_name") != name:
                record["keeper_name"] = name
                changed = True
            used.append(name)
        if changed:
            save(app)
        return used

    # ------------------------------------------------------------ 出資
    def build(app, kind, tier):
        """出資して建てる。成否を返す。"""
        area = ui.current_area(app)
        if area is None:
            write("build: no current area")
            return False
        area_id = ui.area_id_of(area)
        area_name = frames.short(getattr(area, "name", ""), 40) or area_id
        spec = catalog.kind_of(kind)
        if spec is None or tier not in catalog.TIERS:
            write("WARN build: unknown kind/tier {!r}/{!r}".format(kind, tier))
            return False
        ok, why = room_for(app, area, kind)
        if not ok:
            write("build: {} refused in area {!r} ({})".format(kind, area_id, why))
            text = {"size": NO_SIZE_TEXT, "cap": NO_ROOM_TEXT}.get(why, NO_HUB_TEXT)
            screen.say(app, t(text, area=area_name, kind=catalog_text(spec["label"]),
                              slots=catalog.slots(area_size(app, area_id))))
            return False
        size = area_size(app, area_id)
        price = cost_of(kind, tier, size)
        gold = ui.gold_of(app)
        if gold is None or price is None:
            write("WARN build: cannot read the gold or the price")
            return False
        if gold < price:
            screen.say(app, ui.rewrite_coins(t(NO_GOLD_TEXT, gold=ui.money(price))))
            return False
        serial = next_serial(app, area_id)
        facility_id = facility_id_for(area_id, serial)
        keeper_id = keeper_id_for(area_id, serial)
        places = place_names(app)
        # 表から選ぶときも、その世界で使っている建物の名前は飛ばす
        # （鍵だけで選ぶと、別の世界でも同じ土地の同じ番号なら同じ名前になる）。
        name = catalog.facility_name(kind, tier, area_name, facility_id, taken=places, lang=world_language())
        day = ui.game_day(app)
        record = {
            "area": area_id,
            "area_name": area_name,
            "investor": investor_name(app),
            # 主人は下で作る（`KEEPER_SOURCE`）。表のときは使っていない名前を選ぶ
            # （候補が6人だと4軒目で重なる。VERIFICATION.md §3.63）。
            "keeper_name": "",
            "facility": facility_id,
            "keeper": keeper_id,
            "kind": kind,
            "tier": tier,
            "size": size,
            "name": name,
            "description": catalog.description_of(kind, tier, lang=world_language()),
            "price": price,
            "built": day,
            "collected": day,
            "received": 0,
            "at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        # 主人を先に決める（帳簿に控える）。`register_holding` はそれを使う。
        taken = keeper_names(app)
        # 待つ間に別のセーブを開けるので、建てる・引く・帳簿に載せるのは全部この後。
        changed = other_save(app)
        made, made_name, made_description = generate_keeper(app, record, taken, places)
        if changed():
            write("build: the investment in area {!r} is dropped ({})".format(area_id, changed()))
            return None
        if made_name:
            # 生成 AI が付けた名前。建物の描写も帳簿もこれで揃える。
            name = made_name
            record["name"] = name
            write("build: the generator named it {!r}".format(name))
        if made_description:
            record["description"] = made_description
        if made is None:
            made = catalog.keeper_fields(kind, area_name, name, keeper_id,
                                         investor=record.get("investor"), taken=taken, pool=keeper_pool(),
                                         lang=world_language())
        record["keeper_fields"] = made
        record["keeper_name"] = made.get("name")
        register_holding(record)
        # 新築。同じ id の写しが登録簿に残っていても使わない（周回をまたぐと id が重なる）。
        def undo():
            modfacility.unregister(OWNER, facility_id, app=app, write=write)
            modnpc.unregister(OWNER, keeper_id, app=app, write=write)
            # 層は外したので「積んだ」覚えも戻す。残すと、同じ土地で建て直したとき
            # （同じ番号＝同じ id）に `register_holding` が主人の層を積まず、主の居ない建物になる。
            keepers_registered.discard(keeper_id)

        facility = modfacility.spawn(app, facility_id, area_id, fresh=True, write=write)
        if facility is None:
            undo()
            screen.say(app, t(NO_HUB_TEXT))
            return False
        if modnpc.spawn(app, keeper_id, write=write) is not None:
            modnpc.place(app, keeper_id, area_id, facility_id, owner=True, write=write)
            heal_keeper(app, keeper_id, record=record)
        else:
            write("WARN build: the keeper {} did not spawn; the building has no owner"
                  .format(keeper_id))
        # 代金を先に引き、引けたときだけ帳簿に載せる。帳簿は即座にファイルになるので、
        # 逆の順では引けなかった回にも建物が残る。
        if ui.add_gold(app, -price, refresh=True,
                       on_error=lambda msg: write("WARN build: " + msg)) is None:
            undo()
            write("WARN build: cannot charge {}; {!r} was not built".format(price, name))
            screen.say(app, t(NO_CHARGE_TEXT))
            return False
        bucket_of(current_key(app))["holdings"].append(record)
        save(app)
        save_soon(app, "build")
        write("built: {} {} {!r} id={} keeper={} area={!r} size={} price={}".format(
            kind, tier, name, facility_id, keeper_id, area_id, size, price))
        spot = (modfacility.registry().get(facility_id) or {}).get("placed") or ()
        hub = modfacility.facility_of(app, spot[2]) if len(spot) > 2 else None
        hub = hub or (ui.find_facility(area, spot[2])[0] if len(spot) > 2 else None)
        screen.say(app, t(BUILT_TEXT, area=area_name, name=name,
                          ward=getattr(hub, "name", None) or t(WARD_FALLBACK),
                          keeper=keeper_name(app, record),
                          role=catalog_text(spec.get("keeper_role")) or t(KEEPER_FALLBACK)))
        return True

    def add_received(record, gold, before):
        """受け取った額を足す。`received` を持たない持ち株は、一度も受け取っていなければ 0 から数える。"""
        got = record.get("received")
        if isinstance(got, int) and not isinstance(got, bool):
            record["received"] = got + int(gold)
            return
        record["received"] = int(gold)
        if before != record.get("built"):
            record["received_partial"] = True     # 前に受け取った額は残っていない

    def collect(app, facility_id):
        """溜まった売上を受け取る。受け取った額を返す。"""
        record = holding_of(app, facility_id)
        if record is None:
            return 0
        gold, days = owed(app, record)
        who = keeper_name(app, record)
        if gold <= 0:
            screen.say(app, t(NOTHING_TEXT, keeper=who))
            return 0
        # 渡せたときだけ受け取った日を進める（逆の順では、渡せなかった売上が消える）。
        if ui.add_gold(app, gold, refresh=True,
                       on_error=lambda msg: write("WARN collect: " + msg)) is None:
            write("WARN collect: cannot pay {}G at {!r}; the books stay as they are".format(
                gold, record.get("name")))
            screen.say(app, t(NO_CHARGE_TEXT))
            return 0
        today = ui.game_day(app)
        before = record.get("collected")
        record["collected"] = today if today is not None else before
        add_received(record, gold, before)
        save(app)
        save_soon(app, "collect")
        write("collected: {}G for {} day(s) at {!r}".format(gold, days, record.get("name")))
        screen.say(app, ui.rewrite_coins(t(COLLECTED_TEXT, keeper=who, days=days,
                                           gold=ui.money(gold))))
        return gold

    # ------------------------------------------------------------ 中でできること
    def start_stay(app, facility_id):
        """自分の宿屋に泊まる。宿屋の宿泊と同じ経路で、宿代は前払いで打ち消す。"""
        record = holding_of(app, facility_id)
        if record is None:
            return
        cls = getattr(main_module(), STAY_CLS, None)
        if cls is None:
            write("WARN stay: __main__.{} is not available".format(STAY_CLS))
            return
        quality = str(STAY_QUALITY)
        # 第1引数は**いまの宿屋と同じ月数**。ローダの窓口に聞く
        # （`durations.inn_stay`。TECH.md §3.3.2）ので、この MOD は式も、
        # 長さを変える MOD の名前も持たない。
        # 1 を直に渡すと、素の `3ヵ月` では本体は 3 を渡すので、同じ宿で払えば3ヵ月、
        # 無料なら1ヵ月という食い違いになる（VERIFICATION.md §3.63 #7e）。
        months = max(1, int(durations.inn_stay(app, write=write)["months"]))
        try:
            phase = cls(app, months, quality)
        except Exception:
            ctx.log_exc("investment: cannot build {}".format(STAY_CLS))
            return
        # `quality` を控えるのは、前払いする額を**この部屋で**引くため。設定が滞在の
        # 最中に変わっても、渡した部屋と払う部屋が食い違わない。
        state["own_stay"] = {"facility": str(facility_id), "name": record.get("name"),
                             "quality": quality}
        write("stay: starting {} months={} quality={!r} at {!r}".format(
            STAY_CLS, months, quality, record.get("name")))
        screen.start_phase(app, phase, t(STAY_LABEL))

    def start_trade(app, facility_id):
        """自分の鍛冶屋で売買を開く。ゲームの店と同じ入口を、同じ経路で起こす。"""
        cls = getattr(main_module(), SHOP_CLS, None)
        if cls is None or holding_of(app, facility_id) is None:
            write("WARN trade: __main__.{} is not available at {}".format(SHOP_CLS, facility_id))
            return
        screen.start_phase(app, cls(app), i18n.game(SHOP_CHOICE))

    def end_stay(app, why):
        if state.get("own_stay") is None:
            return
        write("stay: finished at {!r} ({})".format(state["own_stay"].get("name"), why))
        state["own_stay"] = None

    def staying_here(app):
        """こちらの「無料で泊まる」から始めた宿泊か（`own_stay`）。

        ゲーム自身の `宿泊する` から始めた宿泊は**素のまま**（宿代を取る）。
        両方を無料にすると払って戻るのが見えず分かりづらいので、無料は別のボタンにしてある。
        自分の宿にはその `宿泊する` を出さない（`HIDDEN_INN_CLASSES`）ので、
        ここを通るのはよその宿屋の宿泊だけになる。判定は残す
        （ボタンを伏せてもゲームの経路そのものは塞いでいない）。
        """
        home = state.get("own_stay")
        if isinstance(home, dict) and modfacility.inside(app, home.get("facility")):
            return home
        return None

    def own_building(app, kinds=None):
        """立っているのが自分の建物ならその持ち株。`kinds` を渡すとその種類だけ。"""
        here = modfacility.inside(app)
        record = holding_of(app, here) if here else None
        if record is None:
            return None
        return record if kinds is None or record.get("kind") in kinds else None

    def own_arena(app):
        """立っているのが自分の闘技場ならその持ち株。"""
        return own_building(app, ("colosseum",))

    def recover(app, why):
        """ゲームの処理が途中で落ちた後、操作を戻す（`330_` と同じ手当て）。

        待機表示はゲームが `is_button_enabled=False` で止めているだけなので（GAME.md §2.4）、
        戻して塗り直せば押せる状態に戻る。ワーカースレッドの中なので画面はメインスレッドへ回す。
        """
        screen.schedule(lambda: screen.busy_off(app), 0)
        write("{}: gave the controls back".format(why))

    # ------------------------------------------------------------ 窓口
    def show_desk(app):
        """役場の出資の窓口を開く。**全部の種類の条件**を本文に出す。

        建てられないときに「いま建てられるものは無い」だけだと、規模が足りないのか
        軒数が埋まっているのかが分からない（村で出た）。
        ボタンは窓口 `choices` の MOD だけの画面（`desk_screen`）が組む。下の役場の選択肢は窓口が残す。
        """
        area = ui.current_area(app)
        area_name = frames.short(getattr(area, "name", ""), 40) or t(AREA_FALLBACK)
        lines = []
        buildable = 0
        no_hub = False
        size = area_size(app, ui.area_id_of(area)) if area is not None else None
        for kind in catalog.enabled_kinds():
            ok, why = room_for(app, area, kind) if area is not None else (False, "size")
            no_hub = no_hub or why == "hub"
            if ok:
                buildable += 1
            # 本文に出すのは**建たない種類の条件だけ**。
            # 建つ種類の値札は選択肢を押した先（等級の画面）で出る。
            line = catalog.requirement_text(kind, size, min_size_of(kind), tr=catalog_text)
            if line:
                lines.append(line)
        if size is None:
            screen.say(app, t(DESK_NO_SIZE_TEXT, area=area_name))
        else:
            template = DESK_TEXT if buildable else DESK_FULL_TEXT
            head = t(template, area=area_name,
                     size=catalog_text(catalog.SIZE_LABEL.get(size, size)))
            # 合計の軒数が先、種類ごとの「その規模には建たない」が後。
            lines.insert(0, catalog.slots_text(
                size, built_here(app, ui.area_id_of(area)) if area is not None else 0,
                tr=catalog_text))
            if no_hub:
                lines.append(t(NO_HUB_TEXT))
            screen.say(app, "\n".join([head] + lines))
        write("desk: {} kind(s) offered in area {!r} ({})".format(
            buildable, ui.area_id_of(area) if area is not None else None, size))
        choices.open_screen(app, state["owner"], DESK_SCREEN)

    def desk_screen(app, view, _data):
        """出資の窓口のボタン（組み直しのたびに、いまの街の空きから組む）。役場に居なければ閉じる（None）。"""
        if not at_office(app):
            return None
        area = ui.current_area(app)
        out = []
        for kind in catalog.enabled_kinds():
            ok, _why = room_for(app, area, kind) if area is not None else (False, "size")
            if ok:
                text = t(BUILD_LABEL, kind=catalog_text(catalog.kind_of(kind)["label"]))
                out.append(choices.Choice(text, on_press=_press("kind", kind, None, text)))
        if holdings_of(app):
            status = t(STATUS_LABEL)
            out.append(choices.Choice(status, on_press=_press("status", None, None, status)))
        cancel = i18n.game(CANCEL_LABEL)
        out.append(choices.Choice(cancel, on_press=_press("cancel", None, None, cancel)))
        return out

    def show_tiers(app, kind):
        """等級を選ぶ画面を開く。値札は今の街の規模で計算する（`tiers_screen`）。"""
        area = ui.current_area(app)
        spec = catalog.kind_of(kind)
        if area is None or spec is None:
            back(app, "no area")
            return
        size = area_size(app, ui.area_id_of(area))
        income = {tier: ui.money(income_of(kind, tier, size)) for tier in catalog.TIERS}
        screen.say(app, ui.rewrite_coins(t(
            TIERS_TEXT, kind=catalog_text(spec["label"]), basic=income["basic"],
            standard=income["standard"], advanced=income["advanced"])))
        choices.open_screen(app, state["owner"], TIERS_SCREEN, {"kind": kind})

    def tiers_screen(app, view, data):
        """等級のボタン。選んだ種類は画面の控え（`data`）に持つ（ロードの後も同じ種類の画面に戻る）。"""
        kind = (data or {}).get("kind")
        area = ui.current_area(app)
        if not at_office(app) or area is None or catalog.kind_of(kind) is None:
            return None
        size = area_size(app, ui.area_id_of(area))
        out = []
        for tier in catalog.TIERS:
            price = cost_of(kind, tier, size)
            if price is None:
                continue
            text = ui.rewrite_coins(t(TIER_LABEL, tier=catalog_text(catalog.TIER_LABEL[tier]),
                                      price=ui.money(price)))
            out.append(choices.Choice(text, on_press=_press("tier", kind, tier, text)))
        cancel = i18n.game(CANCEL_LABEL)
        out.append(choices.Choice(cancel, on_press=_press("cancel", None, None, cancel)))
        return out

    def show_status(app):
        lines = []
        for record in holdings_of(app):
            gold, days = owed(app, record)
            spot = (modfacility.registry().get(str(record.get("facility"))) or {}).get("placed")
            area = ui.world_areas(app).get(str(record.get("area")))
            hub = ui.find_facility(area, spot[2])[0] if (area is not None and spot) else None
            spec = catalog.kind_of(record.get("kind"))
            lines.append(t(
                STATUS_LINE_TEXT, name=record.get("name"), area=record.get("area_name"),
                ward=getattr(hub, "name", None) or t(WARD_FALLBACK),
                kind=catalog_text(spec["label"]) if spec else record.get("kind"),
                tier=catalog_text(catalog.TIER_LABEL.get(record.get("tier"), record.get("tier"))),
                gold=ui.money(gold), days=days))
        screen.say(app, ui.rewrite_coins("\n".join(lines) if lines else t(STATUS_EMPTY_TEXT)))
        back(app, "status")

    def back(app, why="back"):
        """出資の窓口の画面を閉じて役場の選択肢へ戻す（下の選択肢は窓口 `choices` が残している）。"""
        write("back: {}".format(why))
        if not choices.close_screen(app, state["owner"]):
            choices.repaint(app)

    # ------------------------------------------------------------ 押下の処理
    def run_phase(app, text, action, kind=None, tier=None, facility_id=None):
        """押下をゲームと同じ経路（`process_choice`）で `run_action` に渡す（ローダの `ui.Screen.run_phase`）。

        フェーズの間は `state["acting"]` を立て、連打の2発目は押下の側で捨てる。
        """
        screen.run_phase(app, text, run_action, action, kind, tier, facility_id,
                         label=action, acting=(state, "acting"))

    def run_action(app, action, kind=None, tier=None, facility_id=None):
        if action == "desk":
            show_desk(app)
        elif action == "kind":
            show_tiers(app, kind)
        elif action == "tier":
            # 別のセーブが開かれて捨てたとき（None）は、開いた先の画面に触らない。
            if build(app, kind, tier) is not None:
                back(app, "built")
        elif action == "status":
            show_status(app)
        elif action == "cancel":
            back(app, "cancelled")
        elif action == "collect":
            collect(app, facility_id)
        elif action == "stay":
            start_stay(app, facility_id)
        elif action == "trade":
            start_trade(app, facility_id)
        else:
            write("WARN unknown action {!r}".format(action))

    def act(app, action, facility_id):
        """建物の中の選択肢（ローダが押下を渡してくる）。フェーズに乗せて起こす。"""
        if state["acting"]:
            write("ignored {!r}: the previous press is still running".format(action))
            return
        text = {"collect": t(COLLECT_PRESS_TEXT), "stay": t(STAY_LABEL),
                "trade": i18n.game(SHOP_CHOICE)}.get(action, action)
        run_phase(app, text, action, facility_id=facility_id)

    # ------------------------------------------------------------ 役場のボタン
    def at_office(app):
        location = ui.current_facility(app)     # ロード直後の施設 id の文字列も引き当てる
        return location is not None and ui.facility_type_of(location) == OFFICE_FACILITY_TYPE

    def offer(app, view):
        """役場に「出資する」を出す（窓口 `choices` の `offer`）。建物の中はローダが出す。"""
        if not ui.is_facility_screen(view.buttons) or modfacility.game_is_busy(app):
            # 会話・戦闘・自由入力の最中は足さない（建物の選択肢と同じ判定。TECH.md §5.8）。
            return None
        if not at_office(app):
            return None
        label = t(DESK_LABEL)
        return [choices.Choice(label, place=choices.at(max(len(view.buttons) - 1, 0)),
                               on_press=_press("desk", None, None, label))]

    # ================================================================ フック
    def refresh_choices(self, _buttons):
        """組み直しの前（窓口 `choices` の `refresh`）。建物を当て直す。

        建物の当て直しは、建物の選択肢を組む前に済ませる（窓口は `refresh` の後に `offer` を呼ぶ。
        ローダの建物の選択肢も同じ組み直しで組まれる。TECH.md §5.8）。
        """
        try:
            apply_holdings(self, getattr(self, "world", None), current_key(self), "screen")
            notice_full(self)
        except Exception:
            ctx.log_exc("investment: cannot apply the holdings")

    def _press(action, kind, tier, text):
        """自前のボタンの押下（窓口がボタンに持たせる処理）。ゲームと同じ経路（`process_choice`）で動かす。"""
        def on_press(app):
            if state["acting"]:
                write("ignored {!r}: the previous press is still running".format(text))
                return None
            write("pressed {!r} ({} kind={} tier={})".format(text, action, kind, tier))
            run_phase(app, text, action, kind, tier)
            return None
        return on_press

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    # 役場の「出資する」は `offer`、出資の窓口と等級の画面は MOD だけの画面
    state["owner"] = choices.provide(ctx, screen, refresh=refresh_choices, offer=offer,
                                     screens={DESK_SCREEN: desk_screen, TIERS_SCREEN: tiers_screen},
                                     labels=our_labels)

    def note_loading(call):
        """読むセーブファイルの更新日時を控える（`load_game_new` / `start_game` の前）。読めなければ None。"""
        folder = frames.arg(call.args, call.kwargs, "world_name", 0)
        written_at = None
        if isinstance(folder, str) and folder:
            try:
                written_at = os.path.getmtime(saves.save_path(folder))
            except OSError:
                pass
        state["loading"] = (time.time(), written_at)

    def forget_loading(_call):
        state["loading"] = None

    def drop_layers(records):
        """`records`（読んだセーブの持ち株）に無い建物と主人の層を下ろす。

        同じプロセスでほかのセーブを読んだ後は層が残っている。残すとローダが控えから建て直す。
        `app` を渡さないので、ローダの控えの写し（主人の記憶・試合の進み）は消えない。
        """
        records = [h for h in records if isinstance(h, dict)]
        for part, stay in ((modfacility, {str(h.get("facility")) for h in records}),
                           (modnpc, {str(h.get("keeper")) for h in records})):
            for found in part.entries(OWNER):
                if found not in stay:
                    part.unregister(OWNER, found, write=write)

    def read_ledger(key, day):
        """帳簿を読み直し、読んだセーブと対になる中身にする（ロードのとき）。

        戻した帳簿はメモリに持つだけで、書くのは次にゲームが保存したとき（`note_saved`）か、帳簿が動いたとき（`save`）。
        見ただけなら元のファイルは変わらない。
        """
        worlds.forget(key)
        histories.forget(key)
        state["rewound"] = state["kept"] = None
        read_at, written_at = state.get("loading") or (time.time(), None)
        bucket = bucket_of(key)
        before = copy.deepcopy(bucket)
        turn_back(key, bucket, written_at)
        rewind(key, day)
        drop_layers(bucket.get("holdings") or [])
        if state["rewound"] == key:
            state["kept"] = {"key": key, "until": read_at, "ledger": before}

    def turn_back(key, bucket, written_at):
        """セーブの更新日時に対になる控えがあれば、帳簿をその中身に替える。"""
        entries = history_of(key)
        if not entries:
            return
        if not os.path.isfile(worlds.path(key)):
            # 帳簿のファイルを消してやり直した回。控えだけ残すと、消した建物が戻る
            try:
                os.remove(histories.path(key))
            except OSError:
                ctx.log_exc("investment: cannot remove the history left without its ledger")
            histories.forget(key)
            return
        if written_at is None:
            return
        found = next((e for e in entries if written_at <= e["until"] + SLACK), None)
        if found is None or found["ledger"] == bucket:
            return
        count = len(bucket.get("holdings") or [])
        bucket.clear()
        bucket.update(copy.deepcopy(found["ledger"]))
        state["rewound"] = key
        write("history: {!r} goes back to an earlier ledger ({} -> {} holding(s))".format(
            key, count, len(bucket.setdefault("holdings", []))))

    def rewind(key, day):
        """読んだセーブの日付より後のことを帳簿から外す（前の日付のセーブに戻したとき）。

        帳簿はセーブと別のファイルなので、前の日付のセーブを読んでも先の日付のまま残る。
        外さないと、まだ払っていない代金の建物が建ち、受け取った日が先なので売上がその日まで 0 になる。
        """
        if day is None:
            return
        bucket = bucket_of(key)
        records = [h for h in bucket.get("holdings") or [] if isinstance(h, dict)]
        gone = [h for h in records if isinstance(h.get("built"), int) and h["built"] > day]
        ahead = [h for h in records if h not in gone and isinstance(h.get("collected"), int) and h["collected"] > day]
        if not gone and not ahead:
            return
        for record in ahead:
            record["collected"] = day
        if gone:
            bucket["holdings"] = [h for h in records if h not in gone]
        state["rewound"] = key
        write("rewind: {!r} is at day {}; {} holding(s) built later dropped, {} collected day(s) moved back".format(
            key, day, len(gone), len(ahead)))

    def note_saved(call):
        """ゲームの保存が通った後。戻した帳簿をファイルへ書く。

        書かずに遊び続けると、日付が進んだ後の読み直しで、払っていない建物が古いファイルから建つ。
        """
        key = state.get("rewound")
        if key and current_key(call.app) == key:
            keep_ledger(key)
            state["rewound"] = None
            worlds.save(key)

    saving.on(OWNER, ctx, after=note_saved, write=write)

    def register_before_load(app, key, day=None):
        """読む周回の持ち株の層を、`World.__init__` の orig より前に積む。積んだ鍵を返す。

        ローダの関所（内側）は orig の後で控えから建て直すが、戻すのは層の在る id だけ
        （`restore_world`）。起動して最初のロードでは登録簿が空なので、層を orig の後で積むと
        建物も主人も控えの写しを使わずに層の初期値から組まれ（試合の進み・主人の記憶が消える）、
        次の保存でその組み直しが控えの写しを上書きする。立ち位置の救済も建て直しより先に走り、
        `keep_inside` を名乗っていても中で保存した位置が入口へ移る。
        先に積めば、同じプロセスで2回目以降に読むときと同じ順になる。
        """
        if app is None or not key or key == UNKNOWN_WORLD:
            return None
        read_ledger(key, day)
        # 主人の層はロードのたびに積み直す。周回（世界×主人公）が変わると同じ id
        # （`keeper-<土地>-<番>`）に別の主人が立つので、前の周回の層を残せない。
        keepers_registered.clear()
        state["key_override"] = key
        try:
            for record in holdings_of(app):
                register_holding(record)
        finally:
            state["key_override"] = None
        return key

    def world_loading(call):
        """世界を組み立てる前（ローダの窓口 `loads`）。主人の層だけは先に積む（`register_before_load`）。"""
        try:
            return register_before_load(call.app, playthrough_key_of_dict(call.save_data, None),
                                        ui.save_day(call.save_data))
        except Exception:
            ctx.log_exc("investment: cannot register the holdings before the load")
            return None

    def world_loaded(call):
        """セーブを読んだ直後。前の世界の覚えを捨て、持ち株を当て直す。"""
        self, save_data_dict, app, early = call.obj, call.save_data, call.app, call.memo
        try:
            key = playthrough_key_of_dict(save_data_dict, None) or playthrough_key(app)
            if app is not None and key and key != UNKNOWN_WORLD:
                if key != early:
                    # 先に積めなかったとき（引数のセーブから鍵が決まらない・途中で落ちた）だけ、
                    # ここで帳簿を読み直して主人の層を積み直す。
                    read_ledger(key, ui.save_day(save_data_dict))
                    keepers_registered.clear()
                state["own_stay"] = None
                warn_once.forget()          # 覚えの器は sys の同じ集合のまま空にする
                state["key_override"] = key
                try:
                    # ローダの関所が立てる控えの鍵は内側の orig の中で消えている。
                    # 新築・主人の組み立て・配置の控えを読んでいる周回へ書かせるため、
                    # 同じ鍵をここでも立てる（無いと `app` から決めた前の周回の鍵へ落ちうる）。
                    with modfacility.keyed(key), modnpc.keyed(key):
                        apply_holdings(app, self, key, "load",
                                       save_data_dict=save_data_dict)
                finally:
                    state["key_override"] = None
                write("load: the ledger of {!r} has {} holding(s)".format(
                    key, len(bucket_of(key).get("holdings") or [])))
                # 読み込んだ直後は選択肢が組み直されない（焼かれたボタンを戻すだけ）ので、
                # 保管上限に届いたままのセーブでも赤い点が付くよう、読み終えてから1度確かめる
                later(lambda: notice_full(app), delay=1.0)
        except Exception:
            ctx.log_exc("investment: cannot rebuild the holdings on load")

    loads.on(OWNER, ctx, (loads.WORLD,), before=world_loading, after=world_loaded, write=write)
    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), before=note_loading, after=forget_loading, always=True,
             write=write)

    @ctx.wrap("__main__:VacationStartManager.execute", required=False)
    def vacation_start(orig, self, *args, **kwargs):
        """自分の宿屋の「無料で泊まる」は宿代を取らない。よその宿屋には触らない。

        ゲームが引く額を**先に足しておき**、ゲームが引いて元へ戻す（前払い）。
        額はローダの窓口（`prices.inn_room`）が答える。`315_vacation_custom` が
        宿代を変えていればその額になる。

        前後の所持金の差で返すのはやめた。差を取る区間が `execute` 全体で、
        その中で暦も進むので、同じ区間で金を動かした他の MOD のぶんまで巻き込む。
        前払いなら正常な回は差が0で、こちらは何も動かさない。
        落ちたときは操作を戻す（`330_` と同じ手当て）。宿代の引き落としが
        `execute` の中で1回だけ起きることは GAME.md §2.17、この経路の確認は
        VERIFICATION.md §3.63。
        """
        app = getattr(self, "app", None) or ui.find_app()
        home = staying_here(app) if app is not None else None
        if home is None:
            return orig(self, *args, **kwargs)
        before = ui.gold_of(app)
        prepaid = prepay_room(app, home, before)
        try:
            result = orig(self, *args, **kwargs)
        except Exception as exc:
            write("WARN stay: the game's stay failed: {}({!r}) at {!r}".format(
                type(exc).__name__, getattr(exc, "args", ()), home.get("name")))
            ctx.log_exc("investment: the game's stay failed at {!r}".format(home.get("name")))
            settle_room(app, before, prepaid, "stay failed")
            end_stay(app, "the stay failed")
            screen.schedule(lambda: screen.busy_off(app), 0)
            return None
        settle_room(app, before, prepaid, "stay")
        return result

    def prepay_room(app, home, before):
        """ゲームが引く宿代を先に足す。足せた額。足せなければ 0。

        部屋は宿泊を始めたときに控えた `quality`（設定の `STAY_QUALITY`）。
        額が分からない（窓口が `None` を返す）ときは 0 のまま進み、`settle_room` の
        帳尻が引かれたぶんを戻す。当て推量の額は前払いしない。
        """
        quality = home.get("quality") or STAY_QUALITY
        price = prices.inn_room(app, quality, write=write)
        if price is None:
            write("WARN stay: the price of the room ({!r}) is unknown; "
                  "settling by the difference instead".format(quality))
            return 0
        if not isinstance(price, int) or price <= 0 or not isinstance(before, int):
            return 0
        if ui.add_gold(app, price, on_error=lambda msg:
                       write("WARN stay: cannot prepay: " + msg)) is None:
            write("WARN stay: cannot prepay {} for the room ({!r})".format(price, quality))
            return 0
        write("stay: prepaid {} for the room ({!r})".format(price, quality))
        return price

    def settle_room(app, before, prepaid, why):
        """前払いと引き落としの帳尻。動かした額（正常なら 0）。

        前払いした額とゲームが引いた額が同じなら差は0で、ここは何もしない。
        差が残るのは、額が分からずに前払いできなかったか、ゲームが引かなかったか、
        ゲームの額がこちらの知る額と違うとき。どれも WARN で残す。

        **前払いした回に減ったぶんは返さない。** 宿泊の `execute` の中では暦が進み、
        他の MOD がその区間で金を引く（`330_` の家賃は期限が来ればここで引かれる）。
        差で返すと家賃まで返し、期限だけ延びる。前払いした回に増えたぶんは、
        前払いの額までを引き戻す（ゲームが引かなかった回）。
        """
        after = ui.gold_of(app)
        if not isinstance(before, int) or not isinstance(after, int):
            return 0
        off = before - after
        if off == 0:
            return 0
        if prepaid <= 0 and off < 0:
            # 前払いできなかった回に**増えた**ぶんは、宿代とは関係が無い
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
        ui.add_gold(app, off, refresh=True, on_error=lambda msg:
                    write("WARN {}: cannot correct: {}".format(why, msg)))
        write("WARN {}: the room cost {} but we prepaid {}; corrected {}".format(
            why, prepaid + off, prepaid, off))
        return off

    # 英語表示のゲームは言語別のモジュールの関数を呼ぶ。今の版の英語のモジュールにはこの関数が無く、`151_` が足した
    # 関数が日本語用の関数を呼ぶ（TECH.md §5.3 `lend_senders`）。ゲームが英語の関数を持つ版にも当たるよう、
    # 言語別のモジュールにも当てる（`llm.wrap_prompt`）。両方に当たっても、2回目は一文が入っているので足さない。
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:colosseum_enemy_generator", required=False)
    def colosseum_enemy_generator(orig, *args, **kwargs):
        """自分の闘技場の相手を作るとき、既に出た闘士の名前を頼み文に足す。

        ゲームの頼み文は世界観・エリア・施設名と概要・ランクだけで、前の相手を載せない。
        同じ施設では毎回ほぼ同じ人物に収束した（実機。4試合とも同じ「<相手の名>」）。
        よその闘技場には触らない。一文はプロンプトの言語（`llm.prompt_language()`）で書く。
        """
        try:
            app = ui.find_app()
            record = own_arena(app) if app is not None else None
            if record is not None:
                # (location, area, world, npc_difficulty_level)。受け取った形のまま渡し、`location` だけを差し替える。
                location = frames.arg(args, kwargs, "location", 0)
                names = fighters_so_far(app, record)
                varied = vary_location(location, names, llm.prompt_language()) if names else location
                if varied is not location:
                    write("arena: {} earlier fighter(s) told to the generator: {}".format(
                        len(names), "、".join(names[-3:])))
                    args, kwargs, _ = frames.replace_arg(args, kwargs, "location", 0, varied)
        except Exception:
            ctx.log_exc("investment: cannot vary the arena prompt")
        return orig(*args, **kwargs)

    def run_guarded(orig, self, args, kwargs, what, kinds):
        """自分の建物で起きる本体の処理を包む。落ちたら握って操作を戻す。

        素データの写しはローダが置く（`modfacility` の `plain`。中に立っている間）ので普通は通る。
        写しが無いまま来たら（塗り直しの前に押された）`KeyError` でワーカースレッドが死ぬので、
        ここで握って「…」のまま止まらないようにする。よその施設には触らない。
        """
        app = getattr(self, "app", None) or ui.find_app()
        record = own_building(app, kinds) if app is not None else None
        if record is None:
            return orig(self, *args, **kwargs)
        try:
            return orig(self, *args, **kwargs)
        except Exception as exc:
            write("WARN {}: the game's {} failed: {}({!r}) at {!r}".format(
                what, what, type(exc).__name__, getattr(exc, "args", ()),
                record.get("name")))
            ctx.log_exc("investment: the game's {} failed at {!r}".format(
                what, record.get("name")))
            screen.say(app, t(GAME_FAILED_TEXT, name=record.get("name") or t(PLACE_FALLBACK)))
            recover(app, what)
            return None

    def guard(target, what, kinds):
        """`GUARDED_PHASES` の1本を包む。"""
        @ctx.wrap(target, required=False)
        def guarded(orig, self, *args, **kwargs):
            return run_guarded(orig, self, args, kwargs, what, kinds)
        return guarded

    for _target, _what, _kinds in GUARDED_PHASES:
        guard(_target, _what, _kinds)

    def vacation_end(call):
        """宿泊が終わった後（ローダの窓口 `stays` の END。orig が返ったときだけ）。宿泊の覚え（`own_stay`）を落とすだけ。

        中の選択肢と絵の戻しはローダが持つ（`modfacility` の `PHASE_END_TARGETS` と
        `BG_OTHER_TARGETS`。TECH.md §5.8）。ここで画面を触っていたら MOD ごとに同じ直しが要る。
        例外は窓口が記録する（TECH.md §3.3.21）。
        """
        end_stay(call.app, "vacation ended")

    stays.on(OWNER, ctx, (stays.END,), after=vacation_end, write=write)

    # ------------------------------------------------------------ 家と施設の窓
    def received_text(record):
        """建設費の後ろの括弧の中身。"""
        got = record.get("received")
        if isinstance(got, int) and not isinstance(got, bool):
            if got <= 0 and not record.get("received_partial"):
                return t(RECEIVED_NONE_TEXT)
            template = RECEIVED_PARTIAL_TEXT if record.get("received_partial") else RECEIVED_TEXT
            return t(template, gold=ui.money(got))
        if record.get("collected") == record.get("built"):
            return t(RECEIVED_NONE_TEXT)
        return t(RECEIVED_UNKNOWN_TEXT)

    def notice_full(app):
        """売上が保管上限に届いた建物があれば「家と施設」の行に赤い点を付ける（届くたびに1度）。"""
        key = current_key(app)
        if not key or key == UNKNOWN_WORLD or not int(HOLD_DAYS):
            return
        noticed = state.setdefault("full_noticed", set())
        for record in holdings_of(app):
            gold, days = owed(app, record)
            mark = (key, str(record.get("facility")), record.get("collected"))
            if days >= int(HOLD_DAYS) and mark not in noticed:
                noticed.add(mark)
                holdings.notify(playthrough=key)
                write("full: {!r} holds {} day(s) of income ({}G)".format(record.get("name"), days, gold))

    def holdings_side(app):
        """ローダの「家と施設」の窓に出す施設の側（TECH.md §3.3.19）。帳簿は読むだけで書かない。"""
        key = current_key(app)
        if not key or key == UNKNOWN_WORLD:
            return None
        here = ui.area_id_of(ui.current_area(app))
        hold = int(HOLD_DAYS)
        rows = [(record,) + owed(app, record) for record in holdings_of(app)]
        rows.sort(key=lambda row: -row[2])                 # 保管上限に近い順
        cards, here_names, income = [], [], 0
        for record, gold, days in rows:
            spec = catalog.kind_of(record.get("kind")) or {}
            tier = record.get("tier")
            full = hold > 0 and days >= hold
            card = {"name": record.get("name") or "", "caption": t(CARD_CAPTION),
                    "where": t(CARD_WHERE,
                               kind=catalog_text(spec.get("label")) or record.get("kind") or "",
                               area=record.get("area_name") or ""),
                    "badge": (catalog_text(catalog.TIER_LABEL.get(tier, tier or "")),
                              TIER_TONES.get(tier, "plain")),
                    "rows": [(t(CARD_KEEPER), keeper_name(app, record)),
                             (t(CARD_OWED), t(CARD_OWED_VALUE, gold=ui.money(gold), days=days))],
                    "meter_after": 2,
                    "meter": {"ratio": days / float(hold) if hold > 0 else 0, "tone": "bad" if full else "fair",
                              "left": t(CARD_METER_LEFT),
                              "right": t(CARD_METER_FULL, days=hold) if full
                              else t(CARD_METER_LEFT_DAYS, days=hold - days)},
                    "notes": [t(CARD_NOTE, income=ui.money(per_day(record)),
                                price=ui.money(record.get("price") or 0),
                                received=received_text(record))],
                    "cautions": [(t(CARD_FULL_CAUTION), "bad")] if full else []}
            cards.append(card)
            income += int(gold)
            if here and str(record.get("area")) == here:
                here_names.append(record.get("name") or "")
        return {"cards": cards, "count": len(cards), "income": income, "here": here_names}

    holdings.provide(ctx, holdings.FACILITIES, holdings_side, write=write)

    write("applied: kinds={} scales cost={}% income={}% hold={}d".format(
        catalog.enabled_kinds(), COST_SCALE, INCOME_SCALE, HOLD_DAYS))
