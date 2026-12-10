# -*- coding: utf-8 -*-
r"""建てられる施設の表。種類・等級・街の規模と、値段と売上の式。

数字はここにだけ置く。`facility_investment.py` は式を呼ぶだけで、値を持たない。

## 語彙はゲームのもの

| 何 | 語彙 | 出どころ |
| --- | --- | --- |
| 種類 | `facility_type`（`inn` / `general_store` / `specialty_shop` / `blacksmith` / `training_facility` / `colosseum`） | 実セーブの施設。主の `job` も同じ語（GAME.md §2.13.1） |
| 等級 | `tier`（`basic` / `standard` / `advanced`） | 実セーブの施設 312 件がこの3語だけ |
| 規模 | `area["size"]`（`village` / `town` / `city`） | `324_` の `AREA_SIZES`。`dungeon` は街ではない |

## どこに何軒まで建つか

**上限は種類ごとではなく、その街に建てられる合計の軒数**。
数えるのは**この MOD で建てた分だけ**で、ゲームが最初から置いた施設は数えない
（数えると宿屋も雑貨店も最初から在る村では何も建たなくなる）。

    村 1軒 / 町 2軒 / 都市 3軒     ← 種類を問わない合計（SIZE_SLOTS）

種類ごとにあるのは**最低の規模**だけ（`min_size`）。
道場と闘技場は町から（村には建たない）。実セーブ56街でも村には1軒も無かった（VERIFICATION.md §3.63）。

## 値段と売上

    費用       = 基礎額   × 等級の倍率 × 規模の倍率
    1日の売上  = 基礎売上 × 等級の倍率 × 規模の倍率

規模の倍率を両方に掛けるので、都市は高いが儲かり、村は安いが細い。
等級は費用より売上の伸びを小さくしてある（上の等級ほど回収が遅い ＝ 見栄の値段）。
"""

import hashlib


def mark(text):
    """訳の原文の印（何もせず返す）。このファイルは設定画面と共有する素の Python で i18n を読まないので、
    `i18n.mark` の代わりにこれを使う（TECH.md §5.17「書き方」）。"""
    return text


# 画面に出る語（規模・等級・種類の `label`・`keeper_role`）と窓口の文型には `mark` で印を付ける。
# 訳すのは本体の画面の側（`facility_investment.catalog_text`）。
# 同じ語は主人を作らせるプロンプトにも入るので、ここの値は原文のまま持つ。

# ---------------------------------------------------------------- 規模
SIZES = ("village", "town", "city")
SIZE_LABEL = {"village": mark("村"), "town": mark("町"), "city": mark("都市")}
#: 費用に掛ける。
SIZE_COST = {"village": 0.6, "town": 1.0, "city": 1.8}
#: 売上に掛ける。
SIZE_INCOME = {"village": 0.5, "town": 1.0, "city": 2.0}
#: その街に建てられる合計の軒数（種類を問わない）。
SIZE_SLOTS = {"village": 1, "town": 2, "city": 3}

# ---------------------------------------------------------------- 等級
TIERS = ("basic", "standard", "advanced")
TIER_LABEL = {"basic": mark("並"), "standard": mark("上等"), "advanced": mark("最上")}
TIER_COST = {"basic": 1.0, "standard": 1.8, "advanced": 3.2}
TIER_INCOME = {"basic": 1.0, "standard": 1.5, "advanced": 2.2}

# ---------------------------------------------------------------- 種類
#: `enabled` が偽の種類は窓口に出さない（中身の経路が未確認のもの。VERIFICATION.md §3.63）。
#: `plain` が真の種類は、中に立っている間だけ素データの写しを置いてもらう
#: （`modfacility.register(plain=...)`）。ゲームが施設 id で素データを引く経路
#: （売買・闘技場の試合）のため。宿屋は要らない（実体で足りた。VERIFICATION.md §3.63）。
KINDS = {
    "inn": {
        "label": mark("宿屋"),
        "enabled": True,
        "plain": False,
        "min_size": "village",
        "cost": 20000,
        "income": 60,
        "names": {
            "basic": ("{area}の木賃宿", "旅人の寝床", "灯火亭"),
            "standard": ("{area}の宿「白鳩」", "青銅の枕亭", "旅籠・月影"),
            "advanced": ("{area}迎賓館", "金羊亭", "星辰の間"),
        },
        "descriptions": {
            "basic": "出資者の名で建った小さな宿。寝台は硬いが屋根は雨を通さない。",
            "standard": "出資者の名で建った中規模の宿。個室があり、旅の商人がよく使う。",
            "advanced": "出資者の名で建った街いちばんの宿。貴人の逗留にも耐える造り。",
        },
        "keeper_job": "inn",
        "keeper_role": mark("宿の主人"),
    },
    "general_store": {
        "label": mark("雑貨店"),
        "enabled": True,
        # 売買（`shopping_start_method_1`）は施設 id で素データを引く（GAME.md §2.28）。
        "plain": True,
        "min_size": "village",
        "cost": 25000,
        "income": 70,
        "names": {
            "basic": ("{area}の露店", "軒先の雑貨屋", "三日月商店"),
            "standard": ("{area}商会", "旅装の店「北斗」", "鈴掛け商店"),
            "advanced": ("{area}大商会", "黄金天秤堂", "万象商館"),
        },
        "descriptions": {
            "basic": "出資者の名で開いた小さな雑貨屋。旅の要りようが一通り揃う。",
            "standard": "出資者の名で開いた商店。棚には近隣の街から集めた品が並ぶ。",
            "advanced": "出資者の名で開いた大商会。遠国の品まで扱う、街いちばんの店。",
        },
        "keeper_job": "general_store",
        "keeper_role": mark("店主"),
    },
    "specialty_shop": {
        "label": mark("専門店"),
        "enabled": True,
        "plain": True,
        "min_size": "village",
        "cost": 45000,
        "income": 110,
        "names": {
            "basic": ("{area}の薬種店", "香草と粉の店", "小瓶堂"),
            "standard": ("{area}特産店", "藍染めの店「翠」", "銀糸工房"),
            "advanced": ("{area}名品店", "琥珀館", "七宝の間"),
        },
        "descriptions": {
            "basic": "出資者の名で開いた専門店。扱う品は狭いが、質は確かだ。",
            "standard": "出資者の名で開いた専門店。目当ての品を求めて客が来る。",
            "advanced": "出資者の名で開いた名品店。値は張るが、ここにしか無い品がある。",
        },
        "keeper_job": "specialty_shop",
        "keeper_role": mark("店主"),
    },
    "blacksmith": {
        "label": mark("鍛冶屋"),
        "enabled": True,
        "plain": True,
        "min_size": "village",
        "cost": 40000,
        "income": 100,
        "names": {
            "basic": ("{area}の鍛冶場", "槌音の工房", "鉄床小屋"),
            "standard": ("{area}鍛冶工房", "赤熱の炉", "鋼響堂"),
            "advanced": ("{area}名工房", "白刃の炉", "竜鱗鍛冶"),
        },
        "descriptions": {
            "basic": "出資者の名で開いた鍛冶場。修理と打ち直しで日銭を稼ぐ。",
            "standard": "出資者の名で開いた鍛冶工房。注文の武具も引き受ける。",
            "advanced": "出資者の名で開いた名工房。名のある打ち手を招いてある。",
        },
        "keeper_job": "blacksmith",
        "keeper_role": mark("鍛冶師"),
    },
    "training_facility": {
        "label": mark("道場"),
        "enabled": True,
        # 訓練の入口はゲームが `facility_type` から出す（宿屋・闘技場と同じ）ので、
        # こちらが `DisplayTrainingChoice(app, training_type)` を組む場面は無い。
        # その先が施設 id で素データを引くなら写しが要る（VERIFICATION.md §3.63）。
        "plain": True,
        "min_size": "town",
        "cost": 35000,
        "income": 80,
        "names": {
            "basic": ("{area}の鍛錬場", "土間道場"),
            "standard": ("{area}武芸所", "鉄心道場"),
            "advanced": ("{area}総合武練院", "白刃殿"),
        },
        "descriptions": {
            "basic": "出資者の名で開いた鍛錬場。板の間と木剣だけの道場。",
            "standard": "出資者の名で開いた武芸所。師範が常駐し、門弟が通う。",
            "advanced": "出資者の名で開いた武練院。名のある師範を招いてある。",
        },
        "keeper_job": "training_facility",
        "keeper_role": mark("師範"),
    },
    "colosseum": {
        "label": mark("闘技場"),
        "plain": True,
        # 試合（`ColosseumMatchStart.method`）は施設の `config`
        # （`current_phase` / `enemy_data`）を `world_dict` から施設 id で引く（実機）。
        "enabled": True,
        "min_size": "town",
        "cost": 120000,
        "income": 300,
        "names": {
            "basic": ("{area}の土俵場", "砂塵の闘技場"),
            "standard": ("{area}円形闘技場", "鉄環の闘技場"),
            "advanced": ("{area}大闘技場", "黄金の円環"),
        },
        "descriptions": {
            "basic": "出資者の名で開いた小さな闘技場。柵と砂と観客席だけの興行場。",
            "standard": "出資者の名で開いた円形闘技場。街の祭日には満席になる。",
            "advanced": "出資者の名で開いた大闘技場。近隣の街からも客が来る。",
        },
        "keeper_job": "colosseum",
        "keeper_role": mark("興行主"),
    },
}

#: 窓口に並べる順。安いものから。
KIND_ORDER = ("inn", "general_store", "blacksmith", "specialty_shop",
              "training_facility", "colosseum")

# ---------------------------------------------------------------- 施設の名前と説明の言語ごとの形
# 生成 AI が使えないとき・`KEEPER_SOURCE` が `table` のときに選ぶ名前と説明。帳簿と建物に入り、説明は背景の絵の
# プロンプトの元になる（DOC.md「建物の名前と説明」）ので、建てたときの世界の言語で書く。
# 表は言語コード → {種類: {等級: 形}}。日本語の形は `KINDS` の `names` / `descriptions` のまま
# （`KINDS` の形は設定画面 tool.py も読むので変えない）。表に無い言語は英語の形、英語にも無い種類・等級は日本語の形（`_localized` / `description_of`）。
# 候補の数と並び（先頭が `{area}` を冠する形）、説明の文の数と見た目の情報は日本語の表と揃える。
# 英語の語は舞台の物を書かない（世界観によらない）。
FACILITY_NAMES = {
    "en": {
        "inn": {
            "basic": ("{area} Lodging House", "The Traveler's Rest", "The Lamplight"),
            "standard": ("The White Dove of {area}", "The Bronze Pillow", "Moonshadow Lodge"),
            "advanced": ("{area} Guest Hall", "The Golden Ram", "The Hall of Stars"),
        },
        "general_store": {
            "basic": ("{area} Street Stall", "The Corner Sundries", "Crescent Goods"),
            "standard": ("{area} Trading Company", "North Star Outfitters", "The Hanging Bell"),
            "advanced": ("{area} Grand Trading House", "The Golden Scales", "The House of All Things"),
        },
        "specialty_shop": {
            "basic": ("{area} Remedy Shop", "Herbs and Powders", "The Little Vial"),
            "standard": ("{area} Local Specialties", "Jade Indigo", "Silver Thread Works"),
            "advanced": ("{area} Fine Goods", "The Amber House", "The Seven Treasures"),
        },
        "blacksmith": {
            "basic": ("{area} Forge", "The Ringing Hammer", "The Anvil Shed"),
            "standard": ("{area} Smithy", "The Red-Hot Furnace", "Steelsong Works"),
            "advanced": ("{area} Master Works", "The White Edge Furnace", "Hardscale Forge"),
        },
        "training_facility": {
            "basic": ("{area} Training Ground", "The Earthen Floor Hall"),
            "standard": ("{area} Martial Hall", "Iron Heart Hall"),
            "advanced": ("{area} Grand Martial Academy", "The White Edge Hall"),
        },
        "colosseum": {
            "basic": ("{area} Fighting Ring", "The Dust Arena"),
            "standard": ("{area} Amphitheater", "The Iron Ring Arena"),
            "advanced": ("{area} Grand Arena", "The Golden Circle"),
        },
    },
}
FACILITY_DESCRIPTIONS = {
    "en": {
        "inn": {
            "basic": "A small inn built in the investor's name. The beds are hard, but the roof keeps the rain out.",
            "standard": ("A mid-sized inn built in the investor's name. "
                         "It has private rooms, and traveling merchants often stay here."),
            "advanced": ("The finest inn in the settlement, built in the investor's name. "
                         "It is built well enough to host dignitaries."),
        },
        "general_store": {
            "basic": "A small general store opened in the investor's name. It stocks everything a traveler needs.",
            "standard": ("A store opened in the investor's name. "
                         "Its shelves hold goods gathered from nearby settlements."),
            "advanced": ("A great trading house opened in the investor's name. "
                         "The finest store in the settlement, dealing even in goods from distant lands."),
        },
        "specialty_shop": {
            "basic": "A specialty shop opened in the investor's name. Its range is narrow, but the quality is sound.",
            "standard": ("A specialty shop opened in the investor's name. "
                         "Customers come looking for the goods they want."),
            "advanced": ("A fine goods shop opened in the investor's name. "
                         "The prices are steep, but some goods here can be found nowhere else."),
        },
        "blacksmith": {
            "basic": "A forge opened in the investor's name. It earns its daily keep from repairs and reworking.",
            "standard": "A smithy opened in the investor's name. It also takes orders for weapons and armor.",
            "advanced": ("A master workshop opened in the investor's name. "
                         "Renowned smiths have been brought in to work here."),
        },
        "training_facility": {
            "basic": ("A training ground opened in the investor's name. "
                      "A hall with a bare floor and nothing but practice weapons."),
            "standard": ("A martial hall opened in the investor's name. "
                         "A master is always present, and students come to train."),
            "advanced": ("A martial academy opened in the investor's name. "
                         "Renowned masters have been invited to teach here."),
        },
        "colosseum": {
            "basic": ("A small arena opened in the investor's name. "
                      "A venue of nothing but a fence, sand, and seats for spectators."),
            "standard": ("An amphitheater opened in the investor's name. "
                         "It fills to capacity on the settlement's festival days."),
            "advanced": "A grand arena opened in the investor's name. Spectators come even from nearby settlements.",
        },
    },
}
#: 候補を全部使っていたときに土地の名を冠する形（`facility_name`）。日本語は前の版の形。
NAME_CLASH_FORMS = {"ja": "{area}の{name}", "en": "{name}, {area}"}

#: 窓口に出す設置条件の一文。
#: 建てられないときに「いま建てられるものは無い」だけだと、
#: 規模が足りないのか軒数が埋まっているのかが分からない。
REQUIREMENT_MIN_SIZE = mark("{label}: {min_size}から（{size}には建たない）")
SLOTS_TEXT = mark("この街に建てられるのは合計{slots}軒まで（いま{count}軒）")
SLOTS_FULL_TEXT = mark("この街に建てられるのは合計{slots}軒まで（いま{count}軒。空きが無い）")


# ---------------------------------------------------------------- 主人
#: `category` は実セーブの NPC 541 人が使っている10語のうち、主人に据えて不自然でないもの。
#: 6人だと4軒目あたりで名前が重なる（実機：闘技場と道場がどちらもトビアスになった）。
#: 数を増やしたうえで、`keeper_choice` が**その世界で使っていない名前**まで送る。
KEEPER_POOL = (
    ("ガレン", "middle-aged man", "低い声で手短に話す", "無口だが客を見る目は確か"),
    ("マルタ", "middle-aged woman", "早口で世話焼き", "客を家族のように扱い、帳簿にも厳しい"),
    ("トビアス", "young man", "丁寧で少し堅い", "出資者に恩義を感じていて、真面目に切り盛りする"),
    ("リーゼ", "young woman", "明るく歯切れがよい", "商売の勘が鋭く、客の懐を読むのがうまい"),
    ("オズワルド", "old man", "ゆっくりと諭すように話す", "この街で長く商いをしてきた古株"),
    ("ヘルガ", "old woman", "短く、ときどき皮肉を混ぜる", "若い頃は行商で各地を回っていた"),
    ("ドルヴァ", "middle-aged man", "訛りが強く、声が大きい", "腕っぷしで若い頃を渡ってきた"),
    ("シルケ", "young woman", "落ち着いた小声で話す", "数字に細かく、無駄を嫌う"),
    ("ベネデット", "old man", "遠回しで、たとえ話が多い", "各地の商いを見てきた隠居"),
    ("ナジャ", "middle-aged woman", "きびきびと短く話す", "人を使うのがうまく、顔が広い"),
    ("クヴィン", "young man", "早口で人懐こい", "新しい商売の話に目がない"),
    ("エルナ", "old woman", "ゆっくり、間を置いて話す", "この土地の古い決まりに通じている"),
)
#: 英語の世界の主人の候補（形は `KEEPER_POOL` と同じ。名前は日本語の名簿の写しではない別の人）。
#: 主人の素データは世界に書かれ、英語の会話のプロンプトにそのまま入るので、英語の世界には英語の名簿から選ぶ。
KEEPER_POOL_EN = (
    ("Bram", "middle-aged man", "Speaks briefly in a low voice", "Says little, but reads customers well"),
    ("Wenna", "middle-aged woman", "Talks fast and fusses over people",
     "Treats customers like family and keeps strict books"),
    ("Corin", "young man", "Polite and a little stiff",
     "Feels indebted to the investor and runs the place earnestly"),
    ("Lia", "young woman", "Bright and crisp", "Has a keen head for business and can tell what a customer can afford"),
    ("Edmund", "old man", "Speaks slowly, as if giving advice", "Has done business in this town for many years"),
    ("Hester", "old woman", "Short-spoken, with the odd bit of sarcasm", "Traveled widely as a peddler when young"),
    ("Dorran", "middle-aged man", "Loud, with a heavy accent", "Got through his younger years on muscle"),
    ("Sabine", "young woman", "Speaks quietly and calmly", "Careful with numbers and hates waste"),
    ("Ansel", "old man", "Roundabout and fond of parables", "A retired trader who has seen business in many places"),
    ("Noor", "middle-aged woman", "Brisk and to the point", "Good at managing people and knows everyone"),
    ("Kit", "young man", "Talks fast and makes friends easily", "Can never resist talk of a new venture"),
    ("Ilse", "old woman", "Slow, with long pauses", "Knows the old customs of this land well"),
)
#: 言語コード → 主人の候補。選ぶのは呼ぶ側（`facility_investment.py` が `t.pick` で引いて `pool` に渡す。表に無い言語は英語）。
#: このファイルは設定画面とも共有する素の Python なので、言語を自分では読まない。
KEEPER_POOLS = {"ja": KEEPER_POOL, "en": KEEPER_POOL_EN}

#: 主人のレベル。詳細生成が掛け算に使うので None にしない（`keeper_fields`）。
KEEPER_LEVEL = 5
#: 主人がプレイヤーに持つ好感度の初期値。40 は「多少の好意がある」の段（GAME.md §2.25.1）。
#: 会話の頼み文には `affinity` から組んだ文が毎回載るので、初対面の「警戒心がある」のままだと
#: 出資者を警戒する主人になる（実機で分かった）。
KEEPER_AFFINITY = 40

KEEPER_PROFILE = (
    "{area}の{facility}を任されている{role}。"
    "建てたのは出資者の{investor}で、売上を預かり、{investor}が訪ねてきたときに渡している。{note}。"
)
#: 会話の頼み文に足す素性（`modnpc` の `notes`）。相手が出資者本人だと毎回伝える。
KEEPER_NOTES = (
    "いま話している{investor}は、この{facility}を建てた出資者で、あなたにとっては雇い主にあたる。"
    "売上を預かって渡す相手であり、出資者として礼を尽くして接する。"
)

# ---------------------------------------------------------------- 主人の文の言語ごとの形
# 素データ（素性・関係の語）は建てたときの世界の言語で書き、会話の notes は足す先のリクエストの言語で引く。
# このファイルは言語を自分では読まないので、言語コードは呼ぶ側が `lang` で渡す（`facility_investment.py`）。
# 表は言語コード → 形。`lang` を省いたときは日本語の形（上の定数のまま）、表に無い言語は英語の形（`form_of`）。
# 英語の文は舞台の物を書かず、出資と売上の受け渡しの関係だけを書く（世界観によらない）。
#: 素性の文（`KEEPER_PROFILE`）。
KEEPER_PROFILES = {
    "ja": KEEPER_PROFILE,
    "en": ("The {role} entrusted with {facility} in {area}, which was funded by {investor}. "
           "The {role} keeps the takings and hands them over whenever {investor} visits. {note}."),
}
#: 会話の notes の文（`KEEPER_NOTES`）。ゲームの英語のプロンプトの途中に挟まるので、英語のリクエストには英語の文。
KEEPER_NOTES_BY_LANGUAGE = {
    "ja": KEEPER_NOTES,
    "en": ("You are talking to {investor}, who funded {facility} and is, to you, your employer. "
           "You keep the takings and hand them over to {investor}, "
           "so treat {investor} with the courtesy due to the investor."),
}
#: 好感度の初期値の段の文（`relationship["player"]["affinity_text"]`）。英語はゲームの英語の表示の同じ段の文。
AFFINITY_TEXTS = {"ja": "多少の好意がある", "en": "Feels some affection"}
#: 主人から見たプレイヤーの関係の語（`relationship["player"]["relationship"]`）。
#: 英語はゲームの英語の世界の関係の語（`Stranger` / `Companion`）と同じく頭を大文字にした名詞。
INVESTOR_LABELS = {"ja": "出資者", "en": "Investor"}
#: 素性の文と notes の穴が埋まらないときの語。日本語は前の版の語のまま
#: （素性の文の施設と立場は、日本語では種類の表の `label` / `keeper_role` を使う。`keeper_fields`）。
FALLBACK_WORDS = {
    "ja": {"area": "この街", "investor": "出資者", "facility": "施設", "role": "主人"},
    "en": {"area": "this settlement", "investor": "the investor", "facility": "this facility", "role": "keeper"},
}
#: 素性の文に入れる立場の呼び名の、日本語以外の形（日本語は種類の表の `keeper_role`）。
#: 英語は画面の訳（lang/en.json の `keeper_role`）と同じ語。
KEEPER_ROLE_FORMS = {
    "en": {"inn": "innkeeper", "general_store": "shopkeeper", "specialty_shop": "shopkeeper",
           "blacksmith": "smith", "training_facility": "master", "colosseum": "promoter"},
}


#: 表に無い言語が落ちる先（ローダの `i18n.FALLBACK_LANG` と同じ値。このファイルはローダを読まない）。
FALLBACK_LANG = "en"


def lang_order(lang):
    """言語ごとの表を引く順。`lang` を省いた・日本語なら日本語だけ、ほかは その言語 → 英語。

    ローダの `t.pick` と同じ落とし先（表に無い言語は英語。TECH.md §5.17）。
    前の版は表に無い言語を日本語の形に落としていた。
    """
    if not lang or lang == "ja":
        return ("ja",)
    return (lang,) if lang == FALLBACK_LANG else (lang, FALLBACK_LANG)


def form_of(table, lang=None):
    """言語ごとの形の表から、言語 `lang` の形。`lang` を省いたときは日本語の形、表に無い言語は英語の形
    （英語の行も無ければ日本語の形）。順は `lang_order`。"""
    for code in lang_order(lang):
        found = table.get(code)
        if found is not None:
            return found
    return table["ja"]


#: 闘技場の相手を作る頼み文に足す一文。ゲームの頼み文は世界観・エリア・施設・ランクだけで、
#: 前に出た相手を載せないため、同じ施設では毎回同じ人物に収束した（VERIFICATION.md §3.63）。
ARENA_VARIETY_NOTE = (
    "この闘技場には既に {names} が出場している。"
    "名前も出自も戦い方もこれらとは重ならない、別の闘士を作ること。"
)
#: 一文の言語ごとの形（`form_of` で引く。表に無い言語は英語）。`334_colosseum_custom` も同じ文面を足し、
#: 頭の句（`{names}` の前）で見分けて二重にしないので、英語も 334 の `lang/en.json` と同じ字にする。
#: 前の版はどの言語のプロンプトにも日本語の文を足していた。
ARENA_VARIETY_NOTES = {
    "ja": ARENA_VARIETY_NOTE,
    "en": ("This colosseum has already featured {names}. "
           "Create a different fighter whose name, origin, and fighting style overlap with none of them."),
}
#: 名前そのものに読点を含むことがある（「<二つ名>、<相手の名>」）ので、
#: 並べるときは1人ずつ括る（実機。読点で繋いだら切れ目が読めなかった）。
ARENA_NAME_WRAP = "「{}」"
#: 括り方と並べ方の言語ごとの形（334 の `NAME_LIST_FORMS` と同じ表）。
ARENA_NAME_FORMS = {"ja": (ARENA_NAME_WRAP, ""), "en": ('"{}"', ", ")}


def _index(seed, count):
    """鍵から 0..count-1 の1つ。同じ鍵からは同じ数。"""
    if count <= 0:
        return 0
    digest = hashlib.sha1(str(seed).encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % count


def _pick(seed, options):
    """同じ鍵からは同じものを選ぶ（建て直しても名前が変わらない）。"""
    if not options:
        return None
    return options[_index(seed, len(options))]


# ---------------------------------------------------------------- 式
def _base(value, fallback):
    """設定から来た基礎額。読めない値（空・負・数でない）なら表の値。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return number if number >= 0 else fallback


def normalize_size(value):
    """`area["size"]` を街の規模に均す。街でなければ None。"""
    if not isinstance(value, str) or not value:
        return None
    size = value.strip().lower()
    return size if size in SIZES else None


def kind_of(kind):
    """種類の表。無ければ None。"""
    return KINDS.get(str(kind))


def enabled_kinds():
    return [k for k in KIND_ORDER if KINDS[k].get("enabled")]


def needs_plain(kind):
    """中に立っている間だけ素データの写しを置く種類か。"""
    spec = kind_of(kind)
    return bool(spec and spec.get("plain"))


def floor_size(kind, min_size=None):
    """その種類を建てられる最低の規模。`min_size` は設定からの上書き（読めなければ表の値）。"""
    spec = kind_of(kind)
    if spec is None:
        return None
    return normalize_size(min_size) or spec["min_size"]


def allowed(kind, size, min_size=None):
    """その規模の街に建ててよい種類か（軒数は見ない）。

    `min_size` は設定からの上書き（`331_` の `MIN_SIZE_<種類>`）。
    """
    spec = kind_of(kind)
    size = normalize_size(size)
    if spec is None or size is None:
        return False
    return SIZES.index(size) >= SIZES.index(floor_size(kind, min_size))


def slots(size):
    """その規模の街に建てられる合計の軒数。種類は問わない。街でなければ 0。"""
    size = normalize_size(size)
    return int(SIZE_SLOTS.get(size, 0)) if size else 0


def cost_of(kind, tier, size, scale=100, base=None):
    """建設費。`scale` は % で、設定から来る。

    `base` は種類ごとの基礎額の上書き（`331_` の `COST_<種類>`。読めなければ表の値）。
    等級と街の規模の倍率はその上に掛かるので、`base` は**並・町**での額と同じ。
    """
    spec = kind_of(kind)
    size = normalize_size(size)
    if spec is None or size is None or tier not in TIERS:
        return None
    raw = _base(base, spec["cost"]) * TIER_COST[tier] * SIZE_COST[size] * (scale / 100.0)
    return int(round(raw / 100.0)) * 100     # 100G 単位に丸める


def income_per_day(kind, tier, size, scale=100, base=None):
    """1日の売上。`base` は種類ごとの基礎額の上書き（`331_` の `INCOME_<種類>`）。"""
    spec = kind_of(kind)
    size = normalize_size(size)
    if spec is None or size is None or tier not in TIERS:
        return 0
    return int(round(_base(base, spec["income"]) * TIER_INCOME[tier] * SIZE_INCOME[size]
                     * (scale / 100.0)))


def _localized(table, kind, tier, lang):
    """言語ごとの表（`FACILITY_NAMES` / `FACILITY_DESCRIPTIONS`）からその種類と等級の形。無ければ None。

    引く順は `lang_order`（表に無い言語は英語の形）。日本語の形は表に持たないので None になり、呼ぶ側が `KINDS` の形を使う。
    """
    for code in lang_order(lang):
        found = ((table.get(code) or {}).get(str(kind)) or {}).get(tier)
        if found:
            return found
    return None


def facility_name(kind, tier, area_name, seed, taken=(), lang=None):
    """施設の名前を表から1つ。`taken` に在る名前は飛ばす。

    **同じ鍵と同じ `taken` からは同じ名前**（建て直しても変わらない）。
    鍵だけで選ぶと、別の世界でも同じ土地の同じ番号なら同じ名前になる。
    候補を全部使っていたら、鍵の名前に土地の名を冠して分ける。
    `lang` は世界の言語で、その言語の候補（`FACILITY_NAMES`）から選ぶ。省けば日本語の候補、表に無い言語は英語の候補。
    """
    spec = kind_of(kind)
    if spec is None:
        return ""
    localized = _localized(FACILITY_NAMES, kind, tier, lang)
    options = localized or spec["names"].get(tier) or ()
    if not options:
        return spec["label"]
    used = set(str(name) for name in (taken or ()) if name)
    start = _index(seed, len(options))
    for step in range(len(options)):
        candidate = options[(start + step) % len(options)].format(area=area_name or "")
        if candidate not in used:
            return candidate
    plain = options[start].format(area=area_name or "")
    clash = form_of(NAME_CLASH_FORMS, lang if localized else None)
    return clash.format(area=area_name, name=plain) if area_name else plain


def description_of(kind, tier, lang=None):
    """施設の説明を表から。`lang` は世界の言語（`FACILITY_DESCRIPTIONS`）。省けば日本語の文、表に無い言語は英語の文。"""
    spec = kind_of(kind)
    if spec is None:
        return ""
    return _localized(FACILITY_DESCRIPTIONS, kind, tier, lang) or spec["descriptions"].get(tier) or ""


def _same(text):
    """訳さない（`tr` を省いたとき）。"""
    return text


def requirement_text(kind, size, min_size=None, tr=None):
    """その種類がその規模の街に建たないときの一文。建つなら空。

    軒数はもう種類ごとではないので（`slots_text`）、ここが言うのは最低の規模だけ。
    `tr` は画面の言語へ引く関数で、文型と語（種類・規模）に通す。このファイルは設定画面とも
    共有する素の Python なので、訳は呼ぶ側が渡す。省けば原文のまま。
    """
    spec = kind_of(kind)
    size = normalize_size(size)
    if spec is None or size is None or allowed(kind, size, min_size):
        return ""
    tr = tr or _same
    floor = floor_size(kind, min_size)
    return tr(REQUIREMENT_MIN_SIZE).format(
        label=tr(spec["label"]), size=tr(SIZE_LABEL.get(size, size)),
        min_size=tr(SIZE_LABEL.get(floor, floor)))


def slots_text(size, count=0, tr=None):
    """その街の合計の軒数と、いま建っている数。街でなければ空。`tr` は `requirement_text` と同じ。"""
    size = normalize_size(size)
    if not size:
        return ""
    tr = tr or _same
    limit = slots(size)
    count = count if isinstance(count, int) and count > 0 else 0
    template = SLOTS_FULL_TEXT if count >= limit else SLOTS_TEXT
    return tr(template).format(slots=limit, count=count)


def keeper_choice(seed, taken=(), pool=None):
    """主人の候補を1人。`taken` に在る名前は飛ばす（同じ世界で名前を重ねない）。

    鍵から始めて並びを順に送るだけなので、**同じ鍵と同じ `taken` からは同じ人**になる。
    全部使われていたら鍵の人をそのまま返す（重なるのは仕方ない）。
    `pool` は候補の並び（`KEEPER_POOLS` のどれか）。省けば日本語の `KEEPER_POOL`。
    """
    pool = pool or KEEPER_POOL
    taken = set(str(name) for name in (taken or ()) if name)
    start = _index(seed, len(pool))
    for step in range(len(pool)):
        candidate = pool[(start + step) % len(pool)]
        if candidate[0] not in taken:
            return candidate
    return pool[start]


def keeper_by_name(name):
    """名前から候補を引く。無ければ None。

    帳簿に控えた名前はその世界の言語の名簿の人なので、全部の言語の名簿を探す（日本語の名簿が先）。
    """
    for pool in (KEEPER_POOL,) + tuple(other for other in KEEPER_POOLS.values() if other is not KEEPER_POOL):
        for candidate in pool:
            if candidate[0] == str(name):
                return candidate
    return None


def keeper_relationship(lang=None):
    """主人がプレイヤーに持つ関係の初期値（実セーブの `relationship["player"]` と同じ4鍵）。

    `affinity_text` は会話のたびにゲームが `affinity` から組み直す（GAME.md §2.25.1）ので、
    ここに書く文は最初の会話までのつなぎ。
    `lang` は世界の言語で、文と関係の語をその言語で書く（`AFFINITY_TEXTS` / `INVESTOR_LABELS`）。省けば日本語。
    """
    return {"player": {"affinity": KEEPER_AFFINITY, "affinity_text": form_of(AFFINITY_TEXTS, lang),
                       "relationship": [form_of(INVESTOR_LABELS, lang)], "conversation_count": 0}}


def keeper_notes(investor, facility_name_, lang=None):
    """会話の notes の文。`lang` は足す先のリクエストの言語（`modnpc` の `info["lang"]`）。省けば日本語。"""
    words = form_of(FALLBACK_WORDS, lang)
    return form_of(KEEPER_NOTES_BY_LANGUAGE, lang).format(
        investor=investor or words["investor"], facility=facility_name_ or words["facility"])


def arena_variety_note(names, lang=None):
    """既に出た闘士の名前を並べた一文（言語 `lang` の形。省けば日本語）。名前が無ければ空。"""
    names = [str(n).strip() for n in names if isinstance(n, str) and n.strip()]
    if not names:
        return ""
    wrap, sep = form_of(ARENA_NAME_FORMS, lang)
    return form_of(ARENA_VARIETY_NOTES, lang).format(
        names=sep.join(wrap.format(name) for name in names[-8:]))


def arena_variety_head(lang=None):
    """一文の頭の句（`{names}` の前）。既に入っているかの目印（334 と同じ見分け方）。"""
    return form_of(ARENA_VARIETY_NOTES, lang).split("{names}")[0].strip()


#: 老若男女の語。実セーブの NPC が使う語のうち人間の6語。
#: LLM の答えがこれ以外なら表の値へ落とす。
KEEPER_CATEGORIES = ("young man", "young woman", "middle-aged man",
                     "middle-aged woman", "old man", "old woman")

#: 主人と施設の名前・概要を作らせる頼み文。ゲーム自身の生成（`master_ai_npc_generater`）と同じ口調で、
#: 主人で要るのは4つ（名前・老若男女・話し方・人柄）と素性の文だけ。
#: 能力値・見た目・技はゲームの詳細生成が会話の直前に埋める（GAME.md §2.23）。
#: 世界観は名指ししない。渡した世界の概要に合わせさせる。
#: 施設の概要は背景の絵のプロンプトの元になるので、見た目の文を先に書かせる（DOC.md「建物の名前と説明」）。
KEEPER_SYSTEM = (
    "あなたはRPGの設定生成AIだ。\n"
    "出資者の金で建った施設の名前と概要、それを任される主人を1人設定しろ。\n"
    "【出力要素】\n"
    "- name: 主人の名前。この世界の人名らしく、姓を付けず短く。\n"
    "- category: 老若男女のカテゴリ。次のどれか1つをそのまま書く: {categories}\n"
    "- speech_style: 話し方の癖を一文で。\n"
    "- personality: 性格と来歴を一文か二文で。\n"
    "- profile: 何者かを二文で。その施設を任されていること、"
    "売上を預かって出資者が訪ねてきたときに渡すことを含める。\n"
    "- facility_name: その施設の名前。看板に出す固有名で、種類の語（宿屋・店など）を"
    "そのまま名乗らせない。土地と格に合わせて短く。\n"
    "- facility_description: その施設の概要。最初の一文は見た目だけを書く"
    "（屋内か屋外か、場所の姿、目に入る主な物を2つか3つ、光の具合）。"
    "人・音・匂いは書かない。続けて一文か二文で、その施設の特色と格を書く。"
    "施設の名前と主人の名前は書かない。出てくる物は世界の情報に合わせる。\n"
    "【その他】\n"
    "- 出資者に雇われた立場で、出資者には礼を尽くす。敵対的な人物にはしない。\n"
    "- 戦う相手ではない。強さや戦闘の話は書かない。\n"
)

KEEPER_ASK = (
    "【世界の情報】\n- 世界観: {world}\n"
    "【土地の情報】\n- 名前: {area}（{size}）\n"
    "【施設の情報】\n- 種類: {kind}\n- 格: {tier}\n"
    "【出資者】\n- 名前: {investor}\n"
    "【生成する主人】\n- 立場: {role}\n"
)

#: 既にこの世界に居る主人の名前を避けさせる一文。
KEEPER_AVOID = "- 次の名前は既にこの世界の主人が使っている。避けること: {names}\n"
#: 既にこの世界に在る施設の名前を避けさせる一文。
PLACE_AVOID = "- 次の名前は既にこの世界の施設が使っている。避けること: {names}\n"


def keeper_prompt(kind, tier, area_name, size, world_overview,
                  investor, taken=(), places=()):
    """主人と施設の名前・概要を作らせる頼み文。`(system, user)`。

    `taken` はその世界で使っている主人の名前、`places` は施設の名前。どちらも避けさせる。
    """
    spec = kind_of(kind) or {}
    system = KEEPER_SYSTEM.format(categories=" / ".join(KEEPER_CATEGORIES))
    names = [str(name) for name in (taken or ()) if name]
    if names:
        system += KEEPER_AVOID.format(names="、".join(names))
    used_places = [str(name) for name in (places or ()) if name]
    if used_places:
        system += PLACE_AVOID.format(names="、".join(used_places))
    user = KEEPER_ASK.format(
        world=world_overview or "", area=area_name or "この街",
        size=SIZE_LABEL.get(normalize_size(size) or "", size or ""),
        kind=spec.get("label", str(kind)),
        tier=TIER_LABEL.get(tier, tier or ""), investor=investor or "出資者",
        role=spec.get("keeper_role", "主人"))
    return system, user


#: 生成した施設の名前の長さの上限（字。言語コード → 字数）。日本語は前からの値。
#: 英語は字数が日本語の2倍ほどになる（330 の `ANSWER_LIMITS` と同じ見積もり）ので倍にした。表に無い言語は英語の値（`form_of`）。
NAME_LIMITS = {"ja": 40, "en": 80}


def made_name_from(answer, taken=(), lang=None):
    """答えの中の施設の名前。使えなければ空（呼ぶ側が表から選ぶ）。

    既にこの世界で使っている名前は受けない（`taken` は施設の名前）。
    `lang` は世界の言語で、長さの上限をその言語の値で引く（`NAME_LIMITS`）。省けば日本語。
    """
    if not isinstance(answer, dict):
        return ""
    name = answer.get("facility_name")
    name = name.strip()[:form_of(NAME_LIMITS, lang)] if isinstance(name, str) else ""
    used = set(str(other) for other in (taken or ()) if other)
    return "" if not name or name in used else name


#: 生成した施設の概要の長さの上限（字）。
DESCRIPTION_LIMIT = 300
#: 言語ごとの上限（言語コード → 字数）。英語は 2.5 倍（330 の `ANSWER_LIMITS` と同じ見積もり）。表に無い言語は英語の値。
DESCRIPTION_LIMITS = {"ja": DESCRIPTION_LIMIT, "en": 750}


def made_description_from(answer, lang=None):
    """答えの中の施設の概要。使えなければ空（呼ぶ側が表の文を使う）。

    `lang` は世界の言語で、長さの上限をその言語の値で引く（`DESCRIPTION_LIMITS`）。省けば日本語。
    """
    if not isinstance(answer, dict):
        return ""
    text = answer.get("facility_description")
    return text.strip()[:form_of(DESCRIPTION_LIMITS, lang)] if isinstance(text, str) else ""


#: 主人の答えの項目ごとの上限（字。言語コード → {項目: 字数}）。日本語は全角の字数で決めた前からの値。
#: 英語は文の項目を 2.5 倍、名前は 40字（330 の `ANSWER_LIMITS` と同じ値）。表に無い言語は英語の値。
ANSWER_LIMITS = {
    "ja": {"name": 24, "category": 32, "speech_style": 120, "personality": 400, "profile": 600},
    "en": {"name": 40, "category": 32, "speech_style": 300, "personality": 1000, "profile": 1500},
}


def keeper_fields_from(answer, kind, area_name, facility_name_, seed,
                      investor=None, taken=(), pool=None, lang=None):
    """LLM の答えを主人の素データに均す。読めない項目は表の人（`pool` の名簿。省けば日本語）で埋める。

    名前が空・既に使われている・`category` が語彙の外、のどれかなら**その項目だけ**落とす。
    答え全体が読めなければ `None`（呼ぶ側が表へ降りる）。
    `lang` は世界の言語。項目の上限（`ANSWER_LIMITS`）と、表で埋める項目（`keeper_fields`）をその言語で引く。
    """
    if not isinstance(answer, dict):
        return None
    fallback = keeper_fields(kind, area_name, facility_name_, seed,
                             investor=investor, taken=taken, pool=pool, lang=lang)
    used = set(str(name) for name in (taken or ()) if name)
    limits = form_of(ANSWER_LIMITS, lang)

    def text(key):
        value = answer.get(key)
        value = value.strip() if isinstance(value, str) else ""
        return value[:limits[key]] if value else ""

    name = text("name")
    if not name or name in used:
        return None                 # 名前が使えないなら表の人に任せる
    fields = dict(fallback)
    fields["name"] = name
    category = text("category")
    if category in KEEPER_CATEGORIES:
        fields["category"] = category
    for key in ("speech_style", "personality", "profile"):
        value = text(key)
        if value:
            fields[key] = value
    return fields


def keeper_fields(kind, area_name, facility_name_, seed, investor=None,
                  taken=(), name=None, pool=None, lang=None):
    """主人の素データ（`modnpc.register` の `fields`）。

    `investor` は出資者（プレイヤー）の名。
    `name` を渡すとその人で組む（帳簿に控えた主人。建て直しで名前が変わらない）。
    渡さなければ鍵から `pool`（省けば `lang` の名簿、それも無ければ日本語の名簿）の中で選び、`taken` に在る名前は飛ばす。
    `lang` は世界の言語。素性の文と関係（`KEEPER_PROFILES` / `keeper_relationship`）をその言語で書く。省けば日本語。
    """
    spec = kind_of(kind) or {}
    chosen = keeper_by_name(name) if name else None
    pool = pool or (form_of(KEEPER_POOLS, lang) if lang else None)
    name, category, speech, note = chosen or keeper_choice(seed, taken, pool)
    words = form_of(FALLBACK_WORDS, lang)
    roles = next((KEEPER_ROLE_FORMS[code] for code in lang_order(lang) if code in KEEPER_ROLE_FORMS), None)
    if roles is None:
        # 日本語は前の版と同じ語（種類の表の呼び名）。
        role = spec.get("keeper_role", words["role"])
        facility = facility_name_ or spec.get("label", "")
    else:
        role = roles.get(str(kind)) or words["role"]
        facility = facility_name_ or words["facility"]
    return {
        "name": name,
        "category": category,
        "job": spec.get("keeper_job") or str(kind),
        "profile": form_of(KEEPER_PROFILES, lang).format(area=area_name or words["area"],
                                                         facility=facility,
                                                         role=role,
                                                         investor=investor or words["investor"],
                                                         note=note),
        "relationship": keeper_relationship(lang),
        "personality": note,
        "speech_style": speech,
        "look_description": None,
        "age": 20,
        # 詳細生成（会話の直前に本体が能力値を埋める）は `experience_level` を掛け算に使う。
        # None だと `calculate_attribute` が `int * None` で落ち、会話のスレッドが死んで
        # 画面が「…」のまま戻らない（VERIFICATION.md §3.63）。
        # 商人なので低め。戦う相手ではない。
        "experience_level": KEEPER_LEVEL,
    }
