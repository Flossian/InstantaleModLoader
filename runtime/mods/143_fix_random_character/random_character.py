# -*- coding: utf-8 -*-
"""143_fix_random_character: さいころで作るキャラを世界観に合わせ、作りもばらつかせる（DOC.md）。

キャラを作る画面のさいころは `llm_manager_character_create:create_character(talent_point_left)` を呼ぶ。
引数は才能点だけで、頼み文に世界の情報が1字も入らない。
続けて立ち絵の英語の要素を作る `create_look` も世界を渡していない（GAME.md §2.35）。
才能点は貯まっている点がそのまま渡り、頼み文の目安（30 で一端・150 で伝説）に引かれて
毎回同じくらいの点数・年齢に寄る。

この MOD がすること:

  世界     さいころと `create_look` と、作成画面のスキル・特質の生成（`create_skill` /
           `create_trait`）の頼み文に、作成画面の世界の名前・概要・情勢と
           「世界に合わせること」の指示を足す（スキルと特質も世界の技術・文化から作る）
  作り     さいころの頼み文に、さいころで引いた才能点・年齢・能力値の目安を足す

頼み文の役の一文（「ダークファンタジーRPG」）と絵の前置きの medieval を外すのは `144_`。

頼み文はローダの `llm.wrap_outgoing`（`132_` と同じ）で、本文の印で見分ける:

  create_character  「プレイヤーキャラクター」「ランダムに」「才能点」の3語
  create_look       「主人公の外見のカテゴリ」と「画像生成プロンプト」の2語

世界は次の順で決める:

  1. 作成画面（`scripts.create_world:StoryApp`）が受け取った `world_name`。
     画面を作るとき・さいころ・外見の生成のたびに控える
  2. 控えが無ければ、遊んでいる世界（`app.world_dict`）。
     `335_` が遊んでいる最中に `create_look` を呼ぶのはこちら

作成画面の時点の `app.world_dict` は前に遊んだ別の世界のことがあるので、1 を先に見る。
タイトルの「続きから」（`InstantaleApp.load_game_new`）で控えを捨てる。
世界の中身は `app.world_dict` の世界名が一致すればそれ、違えば
`worlds\\<世界名>\\world_data.json` をローダの `saves.read_world` で読む。

表示の言語:

  ゲームは画面の言語ごとに別のプロンプトのモジュールを使う（英語は
  `scripts.llm.english.llm_manager_character_create`。GAME.md §2.12.3）。
  英語のプロンプトは日本語版の訳ではない別の文なので、印は言語ごとの表（`MARKS_*`）に持ち、
  プロンプトの言語（`llm.prompt_language()`）の行を `llm.for_language` で引く。
  表に無い言語は印が無いので触らない（日本語の印で探さない）。
  足す塊（世界・決まり・作り）もゲームのプロンプトの途中に挟む文なので、同じ言語の文を持つ。
  英語の印は英語のモジュールの定数の文から写した。
"""

from __future__ import annotations

import os
import random
import re
import sys
import threading
import time

from instantale_modloader import frames, i18n, llm, loads, saves, state, ui
from instantale_modloader.llm import wrap_outgoing

LOG_BASENAME = "random_character.log"

# ---------------------------------------------------------------- 設定
# mod.json の "settings" と同じ名前・同じ既定値（ローダが apply() の前に書き込む）。
ADD_WORLD = True             # 頼み文に世界を足すか
ADD_SITUATION = True         # 世界の情勢（story.world_situation）も渡すか
VARY_BUILD = True            # さいころの作り（才能点・年齢・能力値）を引いて渡すか
TALENT_MIN = 10              # さいころで使う才能点の下限
TALENT_MAX = 150             # さいころで使う才能点の上限（貯まっている点が少なければそこまで）
LOG_DETAIL = True            # [SCREEN] / [WORLD] / [BUILD] / [COST] を残すか

# ---------------------------------------------------------------- 印
MARK_CHARACTER = ("プレイヤーキャラクター", "ランダムに", "才能点")
MARK_LOOK = ("主人公の外見のカテゴリ", "画像生成プロンプト")
#: 作成画面のスキル・特質の生成（`create_skill` / `create_trait`。GAME.md §2.35）。
MARK_SKILL = "キャラクターに追加する1つのアクティブスキル"
MARK_TRAIT = "キャラクターに追加する1つの特質"
#: create_look の user 本文の書き出し。世界はこの本文の後ろに足す。
LOOK_USER = "主人公の名前"
#: create_skill / create_trait の user 本文の書き出し。
DATA_USER = "【キャラクターのデータ】"
HEAD = "【この世界のデータ】"
HEAD_RULES = "【世界に合わせること】"
HEAD_BUILD = "【今回の作り】"
#: さいころの頼み文の才能点の行（`今回利用可能な才能点：**2497**`）。
TALENT_LINE = re.compile(r"今回利用可能な才能点[：:]\s*\**\s*(\d+)")

RULES_COMMON = (
    "- 冒頭の役の説明にあるジャンル（ダークファンタジーなど）より、この世界のデータを優先する。",
)
#: スキルと特質の決まり。さいころと、作成画面のスキル・特質の生成の両方で使う。
#: 属性の例（火・水・毒・闇）と「魔法」の語に引かれて、魔法の無い世界でも薬草・羊・精霊の
#: スキルや特質が出た（VERIFICATION.md §3.93）。
#: 「概要に無いものは使わない」と書くと、剣や魔法を書いていないだけの短い概要の世界で
#: それらまで避けかねない。食い違うものだけを止め、触れていないことは雰囲気から補わせる
#: （2026-10-11 の決定。VERIFICATION.md §3.93）。
RULE_FIT = ("世界の概要と食い違うもの（概要が否定している技術・魔法、世界の雰囲気に合わない生き物・道具・職業）"
            "は使わない。概要が触れていないことは、概要の雰囲気から自然に補ってよい。")
RULE_SKILL = ("- スキルの名前・属性（element）・効果は、この世界の技術・道具・文化から作る。"
              "属性は例の火・水・毒・闇に寄せず、この世界で通じる言葉にする。" + RULE_FIT)
RULE_TRAIT = "- 特質は、この世界での暮らし・生業・体験から作る。" + RULE_FIT
RULES_CHARACTER = RULES_COMMON + (
    "- 名前・出自・生業・装い・持ち物は、この世界にありうるものにする。" + RULE_FIT,
    "- 出自は、この世界に暮らす人々のさまざまな身分・生業から選ぶ。傭兵や兵士に決め打ちしない。",
    RULE_SKILL,
    RULE_TRAIT,
    "- look の image_generation_prompt にも、この世界の装い・技術水準・種族が分かる英語の要素を入れる。"
    "中世の鎧や外套を決まりの形にしない。",
)
RULES_LOOK = RULES_COMMON + (
    "- image_generation_prompt の装い・持ち物は、この世界の装い・技術水準に合う英語の要素にする。"
    "中世の鎧や外套を決まりの形にしない。",
    "- 外見文に、この世界に固有の種族や体の特徴があれば要素に入れる。",
)
RULES_SKILL = RULES_COMMON + (RULE_SKILL,)
RULES_TRAIT = RULES_COMMON + (RULE_TRAIT,)
RULES_OF = {"character": RULES_CHARACTER, "look": RULES_LOOK,
            "skill": RULES_SKILL, "trait": RULES_TRAIT}
#: 世界を足す種類（作り [BUILD] はさいころだけ）。
WORLD_KINDS = tuple(RULES_OF)

# ---------------------------------------------------------------- 言語ごとの印と文
# 言語コード → 値。上の日本語の定数はそのまま `ja` の行に入れる（ほかの MOD とテストが読む）。
# 印は `llm.for_language` で落とし先なしに引く（表に無い言語は触らない）。足す文は印が当たった言語の行を引く。
# 英語の印は英語の `llm_manager_character_create` の定数の文から写した（create_character の user 本文・
# create_look の system・create_skill / create_trait の system と user の書き出し）。
MARKS_CHARACTER = {"ja": MARK_CHARACTER,
                   "en": ("one player character", "at random", "Talent points available this time")}
MARKS_LOOK = {"ja": MARK_LOOK, "en": ("appearance category", "image generation prompt")}
MARKS_SKILL = {"ja": MARK_SKILL, "en": "one active skill to be added to the character"}
MARKS_TRAIT = {"ja": MARK_TRAIT, "en": "one trait to be added to the character"}
#: create_look の user 本文の書き出し（英語は `【Settings】\n- Protagonist’s name: …`）。
LOOK_USERS = {"ja": LOOK_USER, "en": "【Settings】"}
DATA_USERS = {"ja": DATA_USER, "en": "【Character Data】"}
#: 英語の才能点の行は `- Talent points available this time: **2497**`。
TALENT_LINES = {"ja": TALENT_LINE,
                "en": re.compile(r"Talent points available this time[：:]\s*\**\s*(\d+)")}
#: 見出しは英語のプロンプトの【…】の形に揃えた。144_ は英語の「【This world」も世界の情報として見る。
HEADS = {"ja": HEAD, "en": "【This world's data】"}
HEADS_RULES = {"ja": HEAD_RULES, "en": "【Fit this world】"}
HEADS_BUILD = {"ja": HEAD_BUILD, "en": "【This character's build】"}
#: 世界の文の項目名（名前・概要・情勢の順）。
FACT_HEADS = {"ja": ("世界の名前", "世界の概要", "世界の情勢"),
              "en": ("World name", "World overview", "World situation")}

RULE_FIT_EN = ("Do not use anything that contradicts the world overview (technology or magic the overview denies, "
               "or creatures, tools, and occupations that do not fit the world's atmosphere). "
               "Anything the overview does not mention may be filled in naturally from its atmosphere.")
RULE_SKILL_EN = ("- Build each skill's name, element, and effects from this world's technology, tools, and culture. "
                 "Do not lean on the example elements (fire, water, poison, darkness); "
                 "use words that make sense in this world. " + RULE_FIT_EN)
RULE_TRAIT_EN = "- Build each trait from life, livelihood, and experience in this world. " + RULE_FIT_EN
RULES_COMMON_EN = (
    "- Give this world's data priority over the genre named in the opening role description (such as dark fantasy).",
)
RULES_OF_LANG = {
    "ja": RULES_OF,
    "en": {
        "character": RULES_COMMON_EN + (
            "- Make the name, origin, livelihood, attire, and belongings things that could exist in this world. "
            + RULE_FIT_EN,
            "- Choose the origin from the many ranks and livelihoods of the people who live in this world. "
            "Do not default to mercenaries or soldiers.",
            RULE_SKILL_EN,
            RULE_TRAIT_EN,
            "- In look's image_generation_prompt as well, include English elements that show this world's attire, "
            "level of technology, and race. Do not make medieval armor or cloaks the default.",
        ),
        "look": RULES_COMMON_EN + (
            "- Make the attire and belongings in image_generation_prompt English elements that fit this world's "
            "attire and level of technology. Do not make medieval armor or cloaks the default.",
            "- If the appearance mentions a race or bodily features unique to this world, include them as elements.",
        ),
        "skill": RULES_COMMON_EN + (RULE_SKILL_EN,),
        "trait": RULES_COMMON_EN + (RULE_TRAIT_EN,),
    },
}
#: 作りの塊の文（`build_block`）。`{talent}` などはそこで埋める。
BUILD_LINES = {
    "ja": ("さいころで決めた目安。上の【指示】の配分の目安より優先する。",
           "- 使う才能点: およそ {talent} 点（{floor}〜{talent} 点）。利用可能な才能点が多くても、この点数を目安にする",
           "- 年齢: {age} 歳前後（前後2歳まで）",
           "- 能力値: {high} を高くし、{low} を最も低くする",
           "- 出自・スキル・特質の強さも、この点数と年齢に見合うものにする"),
    "en": ("Guidelines decided at random. They take priority over the allocation guideline in 【Instructions】 above.",
           "- Talent points to use: about {talent} ({floor}–{talent}). "
           "Aim for this amount even if more talent points are available",
           "- Age: around {age} (within 2 years either way)",
           "- Attributes: make {high} high and {low} the lowest",
           "- Make the strength of the origin, skills, and traits match these points and this age"),
}
#: 能力値の呼び名（英語。日本語は `ATTRIBUTES` の組の2つ目）。
ATTRIBUTE_NAMES_EN = {"str": "Strength", "dex": "Dexterity", "con": "Constitution",
                      "int": "Intelligence", "wis": "Wisdom", "cha": "Charisma"}
#: 能力値1つの書式と区切り（`dex（器用）・int（知力）` / `dex (Dexterity), int (Intelligence)`）。
ATTRIBUTE_FORMATS = {"ja": ("{key}（{label}）", "・"), "en": ("{key} ({label})", ", ")}

# ---------------------------------------------------------------- 作り
#: 年齢ごとの才能点（44 歳が 0）。ゲームの頼み文が書く目安の写し（GAME.md §2.35）。
#: 45 歳から上は1歳ごとに1点戻る。
AGE_COST = {44: 0, 43: 0, 42: 0, 41: 0, 40: 1, 39: 1, 38: 1, 37: 2, 36: 2, 35: 3, 34: 3,
            33: 4, 32: 5, 31: 6, 30: 7, 29: 9, 28: 11, 27: 14, 26: 18, 25: 23, 24: 29,
            23: 36, 22: 44, 21: 54, 20: 66}
AGE_MIN, AGE_MAX = 20, 50
#: 年齢に回してよい才能点の割合の上限。ゲームの頼み文は「年齢で 1/3」。
AGE_SHARE = 0.5
ATTRIBUTES = (("str", "筋力"), ("dex", "器用"), ("con", "耐久"),
              ("int", "知力"), ("wis", "賢さ"), ("cha", "魅力"))
RNG = random.Random()

# ---------------------------------------------------------------- 作成画面の世界の控え
STORY_APP = "scripts.create_world:StoryApp"
#: 控えはプロセスに1つ。注入し直しても作成画面の世界を忘れないよう sys に置く。
HOLDER_ATTR = "_instantale_143_creation_world"
CACHE_ATTR = "_instantale_143_world_cache"
#: いちばん新しいさいころの作り（画面に反映された後の [COST] の記録に使う）。
BUILD_ATTR = "_instantale_143_last_build"
#: 画面の残りの点の表示（`残り才能: 2497(-31)`。括弧の中がこのキャラの使う点）。
#: 画面は残りを属性に持たず、この文字にだけ出す（VERIFICATION.md §3.93）。
REMAINING_LABEL = "残り才能"
REMAINING_DELAY = 0.5


def remaining_text():
    """作成画面の「残り才能: …」の文字。見つからなければ None。

    画面の字はゲームの訳の表を通る（英語は `Talent Left`）ので、原文と訳の全部で見る（`i18n.game_forms`）。
    """
    labels = i18n.game_forms(REMAINING_LABEL) or (REMAINING_LABEL,)
    try:
        from kivy.app import App
        root = App.get_running_app().root
        for widget in root.walk(restrict=False):
            text = getattr(widget, "text", None)
            if isinstance(text, str) and text.startswith(labels):
                return text
    except Exception:
        return None
    return None


def creation_world():
    """作成画面の世界名。控えが無ければ None。"""
    found = getattr(sys, HOLDER_ATTR, None)
    return found if isinstance(found, str) and found else None


def remember_world(name):
    if isinstance(name, str) and name:
        setattr(sys, HOLDER_ATTR, name)
        return True
    return False


def forget_world():
    setattr(sys, HOLDER_ATTR, None)


# ================================================================== 見分け

def classify(texts, lang=None):
    """本文の並びから `(種類, 足す位置)` を返す。対象でなければ None。

    種類は `character`（さいころ）/ `look`（立ち絵の要素）/ `skill` / `trait`
    （作成画面のスキル・特質の生成）。
    印はプロンプトの言語（`lang`。省けば `llm.prompt_language()`）の行を引く。表に無い言語は None。
    """
    if not texts:
        return None
    character = llm.for_language(MARKS_CHARACTER, lang)
    look = llm.for_language(MARKS_LOOK, lang)
    if not character or not look:
        return None
    joined = "\n".join(texts)
    if all(word in joined for word in character):
        for index, text in enumerate(texts):
            if all(word in text for word in character):
                return "character", index
        return "character", len(texts) - 1
    if all(word in joined for word in look):
        look_user = llm.for_language(LOOK_USERS, lang)
        for index, text in enumerate(texts):
            if look_user and look_user in text:
                return "look", index
        return "look", len(texts) - 1
    data_user = llm.for_language(DATA_USERS, lang)
    for kind, mark in (("skill", llm.for_language(MARKS_SKILL, lang)),
                       ("trait", llm.for_language(MARKS_TRAIT, lang))):
        if mark and mark in joined:
            for index, text in enumerate(texts):
                if data_user and data_user in text:
                    return kind, index
            return kind, len(texts) - 1
    return None


# ================================================================== 世界

def clip(value, limit=None):
    """1行に収めた文。文字列でなければ ""。`limit` が None なら切らず、改行も元のまま。

    整え方はローダの `frames.short`（切るときは空白を畳み、「…」を足す）。
    文字列でないものを ""にするのは、世界の項目に辞書などが入っていたときに `str()` の写しを頼み文へ入れないため。
    """
    if not isinstance(value, str):
        return ""
    return frames.short(value, limit, collapse=limit is not None)


def world_facts(world_dict, situation=None, lang=None):
    """`world_dict` から `[(見出し, 文), ...]`。読めなければ []。

    概要と情勢は切らずに全文渡す（同梱のローカル LLM の窓にも収まる。VERIFICATION.md §3.95）。
    見出しはプロンプトの言語（`lang`。省けば `llm.prompt_language()`。表に無い言語は日本語）の行。
    """
    if not isinstance(world_dict, dict):
        return []
    data = world_dict.get("world_data")
    if not isinstance(data, dict):
        return []
    name_head, overview_head, situation_head = llm.for_language(FACT_HEADS, lang, fallback="ja")
    situation = ADD_SITUATION if situation is None else situation
    facts = []
    name = state.world_key_of_dict(world_dict)
    if name:
        facts.append((name_head, clip(name, 80)))
    overview = clip(data.get("overview"))
    if overview:
        facts.append((overview_head, overview))
    story = data.get("story")
    if situation and isinstance(story, dict):
        now = clip(story.get("world_situation"))
        if now:
            facts.append((situation_head, now))
    # 名前だけでは世界観にならない。
    return facts if any(head != name_head for head, _text in facts) else []


def world_block(kind, facts, lang=None):
    """足す世界の塊。`facts` が空なら ""。文はプロンプトの言語（表に無い言語は日本語）の行。"""
    if not facts:
        return ""
    rules_of = llm.for_language(RULES_OF_LANG, lang, fallback="ja")
    rules = rules_of.get(kind, rules_of["look"])
    lines = [llm.for_language(HEADS, lang, fallback="ja")]
    lines += ["- {}: {}".format(head, text) for head, text in facts]
    lines.append(llm.for_language(HEADS_RULES, lang, fallback="ja"))
    lines += list(rules)
    return "\n".join(lines) + "\n"


def read_world_file(name, base=""):
    r"""`worlds\<name>\world_data.json` を辞書にする。読めなければ None。

    中身は変わらない限り読み直さない（作成画面ではさいころのたびに来る）。
    読むのはローダの `saves.read_world`。控え（パスと更新時刻の鍵）はこちらで持つ。
    """
    path = saves.world_data_path(name, base)
    try:
        stamp = os.stat(path).st_mtime
    except OSError:
        return None
    cache = getattr(sys, CACHE_ATTR, None)
    if isinstance(cache, dict) and cache.get("key") == (path, stamp):
        return cache.get("data")
    data = saves.read_world(name, base)
    if data is None:
        return None
    setattr(sys, CACHE_ATTR, {"key": (path, stamp), "data": data})
    return data


def current_world(app, base=""):
    """`(世界の辞書 or None, 世界名 or None, 出どころ)`。

    出どころは記録用で、`app`（遊んでいる世界と同じ）/ `file` / `none`。
    """
    wanted = creation_world()
    world_dict = getattr(app, "world_dict", None) if app is not None else None
    loaded = state.world_key_of_dict(world_dict)
    if wanted is None:
        if loaded:
            return world_dict, loaded, "app"
        return None, None, "none"
    if loaded == wanted:
        return world_dict, wanted, "app"
    data = read_world_file(wanted, base)
    if data is None:
        return None, wanted, "none"
    return data, wanted, "file"


# ================================================================== 作り

def age_cost(age):
    """その年齢にする才能点の目安。45 歳から上は負（点が戻る）。"""
    if age > 44:
        return 44 - age
    return AGE_COST.get(age, AGE_COST[AGE_MIN])


def available_talent(text, lang=None):
    """さいころの頼み文に書かれた、使える才能点。読めなければ None。

    才能点の行はプロンプトの言語（`lang`。省けば `llm.prompt_language()`）の形で読む。表に無い言語は None。
    """
    pattern = llm.for_language(TALENT_LINES, lang)
    found = pattern.search(text or "") if pattern is not None else None
    return int(found.group(1)) if found else None


def plan_build(available, rng=None, low=None, high=None):
    """さいころの作りを引く。`{"talent", "age", "high", "low"}`。使える点が無ければ None。

    年齢を先に引く。若いほど出やすい重み（`AGE_MAX + 1 - 年齢`。平均は約 30 歳）。
    才能点は `[下限, 上限]` から一様に引き（上限は使える点で頭を打つ）、
    引いた年齢の目安が才能点の `AGE_SHARE` を超えるなら、届くところまで才能点を引き上げる
    （ゲームの決まりでは若くするほど点が要る。若いキャラほど点を多く使う）。
    引き上げても届かない（使える点が足りない）ときは、届く年齢から同じ重みで引き直す。
    「届く年齢から一様に」引くと 40 代に寄った（VERIFICATION.md §3.93）。
    能力値は6つの順を混ぜ、先頭2つを高く、末尾1つを低くする。
    """
    rng = RNG if rng is None else rng
    low = TALENT_MIN if low is None else low
    high = TALENT_MAX if high is None else high
    if not isinstance(available, int) or available <= 0:
        return None
    top = min(max(0, high), available)
    if top <= 0:
        return None
    bottom = min(max(0, low), top)
    talent = rng.randint(bottom, top)
    ages = list(range(AGE_MIN, AGE_MAX + 1))
    weight = lambda age: AGE_MAX + 1 - age  # noqa: E731
    age = rng.choices(ages, weights=[weight(a) for a in ages])[0]
    need = -(-age_cost(age) // AGE_SHARE) if age_cost(age) > 0 else 0
    if talent < need:
        talent = min(int(need), top)
    if age_cost(age) > talent * AGE_SHARE:
        fits = [a for a in ages if age_cost(a) <= talent * AGE_SHARE]
        age = rng.choices(fits, weights=[weight(a) for a in fits])[0]
    order = list(ATTRIBUTES)
    rng.shuffle(order)
    return {"talent": talent, "age": age, "high": order[:2], "low": order[-1:]}


def attribute_names(pairs, lang=None):
    """作りの能力値の並び（`[(鍵, 日本語の呼び名), ...]`）を、プロンプトの言語の書き方でつないだ文。

    呼び名・書式・区切りはプロンプトの言語（表に無い言語は日本語）の行。
    """
    labels = llm.for_language({"ja": dict(ATTRIBUTES), "en": ATTRIBUTE_NAMES_EN}, lang, fallback="ja")
    form, joiner = llm.for_language(ATTRIBUTE_FORMATS, lang, fallback="ja")
    return joiner.join(form.format(key=key, label=labels.get(key, label)) for key, label in pairs)


def build_block(plan, lang=None):
    """足す作りの塊。文はプロンプトの言語（`lang`。表に無い言語は日本語）の行。"""
    floor = max(1, int(plan["talent"] * 0.8))
    lead, talent, age, attributes, balance = llm.for_language(BUILD_LINES, lang, fallback="ja")
    return "\n".join((
        llm.for_language(HEADS_BUILD, lang, fallback="ja"),
        lead,
        talent.format(talent=plan["talent"], floor=floor),
        age.format(age=plan["age"]),
        attributes.format(high=attribute_names(plan["high"], lang), low=attribute_names(plan["low"], lang)),
        balance,
    )) + "\n"


# ================================================================== 頼み文の書き換え

def rewrite(texts, facts, plan=None, lang=None):
    """本文の並びを書き換える。`(新しい並び or None, 種類 or None, したこと)`。

    したことは `world` / `build` の並び（記録用）。
    印と足す文はプロンプトの言語（`lang`。省けば `llm.prompt_language()`）の行。
    """
    found = classify(texts, lang)
    if found is None:
        return None, None, []
    kind, index = found
    new_texts = list(texts)
    done = []
    blocks = []
    if kind in WORLD_KINDS and llm.for_language(HEADS, lang, fallback="ja") not in "\n".join(texts):
        block = world_block(kind, facts, lang)
        if block:
            blocks.append(block)
            done.append("world")
    if (kind == "character" and plan
            and llm.for_language(HEADS_BUILD, lang, fallback="ja") not in "\n".join(texts)):
        blocks.append(build_block(plan, lang))
        done.append("build")
    if blocks:
        new_texts[index] = new_texts[index].rstrip("\n") + "\n\n" + "\n".join(blocks)
    if new_texts == list(texts):
        return None, kind, []
    return new_texts, kind, done


# ================================================================== 本体

def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    write = ctx.logger(LOG_BASENAME)
    lock = threading.Lock()

    def note(line):
        if LOG_DETAIL:
            write(line)

    def from_screen(where, value):
        if remember_world(value):
            note("[SCREEN] {}: 作成画面の世界 = {}".format(where, value))

    @ctx.wrap(STORY_APP + ".__init__", required=False, safe=True)
    def story_init(orig, self, *args, **kwargs):
        from_screen("open", frames.arg(args, kwargs, "world_name", 2))
        return orig(self, *args, **kwargs)

    # 注入し直したときは画面がもう開いているので、押下のたびに画面の値を控え直す。
    @ctx.wrap(STORY_APP + ".generate_random_character", required=False, safe=True)
    def generate_random_character(orig, self, *args, **kwargs):
        from_screen("dice", frames.attr(self, "world_name", None))
        return orig(self, *args, **kwargs)

    @ctx.wrap(STORY_APP + ".generate_look_async", required=False, safe=True)
    def generate_look_async(orig, self, *args, **kwargs):
        from_screen("look", frames.attr(self, "world_name", None))
        return orig(self, *args, **kwargs)

    # さいころの返答が画面に載った後に、画面が数えた才能点を記録する（目安と突き合わせる）。
    @ctx.wrap(STORY_APP + ".apply_character_sheet", required=False, safe=True)
    def apply_character_sheet(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        plan = getattr(sys, BUILD_ATTR, None)
        if isinstance(plan, dict):
            setattr(sys, BUILD_ATTR, None)
            vm = frames.attr(self, "character_vm", None)

            def record(*_args):
                note("[COST] 目安 {} 点・{} 歳 | 画面: {} / 才能点 {} / 年齢 {}".format(
                    plan.get("talent"), plan.get("age"), remaining_text() or "残り ?",
                    frames.attr(self, "talent_point", "?"), frames.attr(vm, "age", "?")))

            # 表示は載せた後に書き換わるので、少し置いてから読む。
            try:
                from kivy.clock import Clock
                Clock.schedule_once(record, REMAINING_DELAY)
            except Exception:
                record()
        return result

    def before_load(call):
        """ロードの前（ローダの窓口 `loads`。TECH.md §3.3.21）。"""
        if creation_world() is not None:
            forget_world()
            note("[SCREEN] load: 作成画面の世界の控えを捨てた")

    loads.on(ctx.mod_name or "143_fix_random_character", ctx, (loads.LOAD,), before=before_load)

    def run(texts, site):
        """ローダから、1回の推論で出ていく本文の並びとして呼ばれる。変えなければ None。"""
        # 印と足す文の言語。ローカルの経路は言語によらず同じ関数を通るので、ゲームが使うプロンプトの言語で決める。
        lang = llm.prompt_language()
        found = classify(texts, lang)
        if found is None:
            return None
        kind, index = found
        started = time.monotonic()
        facts, name, source = [], None, "-"
        if ADD_WORLD and kind in WORLD_KINDS:
            with lock:
                world_dict, name, source = current_world(ui.find_app())
            facts = world_facts(world_dict, lang=lang)
            if not facts:
                write("[SKIP] {} {} | 世界が読めない（{}）".format(
                    site, kind, name or "世界名が分からない"))
        plan = None
        if VARY_BUILD and kind == "character":
            plan = plan_build(available_talent(texts[index], lang))
        new_texts, kind, done = rewrite(texts, facts, plan, lang)
        if new_texts is None:
            return None
        if "build" in done:
            setattr(sys, BUILD_ATTR, plan)
        note("[WORLD] {} {} | {} | {} from {} ({:.1f}ms)".format(
            site, kind, "+".join(done), name, source, (time.monotonic() - started) * 1000))
        if "build" in done:
            note("[BUILD] 才能点 {} / 年齢 {} / 高 {} / 低 {}".format(
                plan["talent"], plan["age"], "・".join(k for k, _l in plan["high"]),
                "・".join(k for k, _l in plan["low"])))
        return new_texts

    # 掛け直しの時点はローダが `modloader.log` に `late-armed on` で残す（こちらの記録へは写さない）。
    hooks = wrap_outgoing(ctx, run, label="random character")

    # 見分け・書き換え・作りの確かめは固定の入力なので tools/tests/test_random_character.py にある（TECH.md §6.1）。
    armed = hooks.armed()
    ctx.log("random character: armed on {} | log {}".format(
        ", ".join(armed) if armed else "nothing (targets missing)", log_path))
