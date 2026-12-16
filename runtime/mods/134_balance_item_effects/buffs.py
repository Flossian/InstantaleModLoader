# -*- coding: utf-8 -*-
"""ポーションのバフ（決め方・品への書き方・いま効いている1件）。

この MOD の分類ごとのファイルの1つ。
知っているのは**バフの種類**（名前・何に効くか・量）と、品の `attributes` への書き方・読み方、
飲んだ人ごとの控えの形。知らないのは方針（設定）と画面の文で、それは入口が持つ。

## 種類の決め方

種類は品の名前と説明の言葉で決める（`choose`）。LLM には聞かない。
「赤い回復薬で知力が上がる」ような食い違いを避けるため。
どの言葉にも当てはまらない品だけ、抽選で決める。
英語は単語の頭から照らす（`emanates` を `mana` と、助動詞の `might` を怪力と読まない）。
瓶や場所の描写と打ち消しにも出る言葉は、効き目の言い方に絞る（「光を反射する小瓶」「滑らかな硝子瓶」「消毒」「not poisonous」を採らない）。
当てはめる順は `KINDS` の並び。ほとんどの薬は「傷を癒やす」と書かれているので、
ほかの言葉がある品はそちらを先に採る（`regen` が最後）。
傷や体力の言葉しか無い品は、半分を再生にして、残りは怪力・俊敏・硬化・頑健から引く。

種類と量は品を作った時点で決めて `attributes` に書く（`stamp`。`怪力: 筋力 +3`）。
使う時は書かれた種類と数を読む（`read`）ので、説明欄に出ている強さがそのまま効く。

## 効いている間

控えは人物ごとに1件（`{"kind", "amount", "item", "day"}`）。
飲んだ日と今日の日付が違えば切れている（`active`）。別のポーションを飲むと置き換わる。
"""
import re

from instantale_modloader import battle_effects, i18n

#: (種類, 能力値 or None, 戦闘の効果の種類 or None, 名前と説明の言葉)。並びは当てはめる順。
#: 能力値は窓口 `abilities`、戦闘の効果は窓口 `battle_effects` の綴り。
_TABLE = (
    ("might", "strength", None,
     r"力がみなぎ|力が漲|力が湧|筋力|腕力|怪力|剛力|力強|(?<!癒力を)(?<!復力を)増強|闘志|闘気|狂戦士|巨人"
     r"|\b(?:strength|mighty|giant(?:s\b|['’]s)|berserk|(?:of|the|your|with) might\b|might (?:potion|draught|elixir|tonic))"),
    ("agility", "dexterity", None,
     r"俊敏|敏捷|素早く動|素早さ|身軽|足取り[^、。]{0,4}軽|(?:動き|体|身体)が[^、。]{0,6}軽|反射(?:神経|速度)|反応速度|器用"
     r"|感覚を(?![^、。]{0,8}(?:麻痺|鈍))|感覚が鋭|鋭敏|覚醒|潤滑|(?:動き|動作|可動|身のこなし)[^、。]{0,4}滑らか|関節(?!の?痛|炎)"
     r"|\b(?:agil|swiftness|swift (?:feet|step|hand|movement)|dexter|reflex|nimble|quickness"
     r"|quick(?:ens?|er)? (?:(?:your|the) )?(?:feet|foot|step|hand|reflex|movement|pace|limb|bod(?:y|ies)))"),
    ("resist", None, "resist",
     r"耐性|(?<![消無])毒(?!々|性?(?:は|も|が|では|の)?(?:無|な[いくし]))|解毒|浄化(?!された)|(?<!手を)清め(?!られた)|穢|瘴気"
     r"|病(?![院室棟])|感染|呪|蝕|免疫|汚染|中毒|解熱|熱を下げ"
     r"|\b(?:antidote|(?<!not )(?<!non-)(?<!never )poison|(?:anti)?venom|(?:anti)?toxin|cleans|purif|disease|fever"
     r"|(?:dis)?infect|curse|plague|immun)"),
    ("harden", None, "reduce",
     r"(?<![炉見火墓門塔杭])守[りる]|護[りる]|加護|守護(?!者)|防御|防ぐ|硬化|頑丈|保護(?!容器|瓶)|結界|障壁"
     r"|(?:寒さ|冷気)[をに][^、。]{0,6}(?:防|和ら|耐|遮|払|しの|凌)"
     r"|\b(?:protect(?!ive (?:glass|case|vial|bottle|cork|wax))|shield|ward(?:s|ing)? (?:off|against|the|you)"
     r"|armou?r(?!er|y|ed)|harden(?!ed)|stoneskin)"),
    ("clarity", "intelligence", None,
     r"魔力|魔法|魔女|知力|知性|頭が冴|冴え|集中|精神|記憶|瞑想|心を|気分[をが]?[^、。]{0,4}(?:落ち着|高揚|晴|静|爽|安|転換|良く)"
     r"|眠(?!気が残)"
     r"|\b(?:mana\b|magic|arcane|mind|focus|clarity|intellect|memor(?:y|ies)|calm)"),
    ("vigor", "constitution", None,
     r"疲|スタミナ|活力|滋養|元気|持久|体が温|体の芯|耐久|酒(?![精場屋])"
     r"|\b(?:fatigue|exhaust|stamina|vitality|invigorat|weari)"),
    ("regen", None, "regen",
     r"傷|癒|治|回復|体力|再生|生命|出血|止血|痛み"
     r"|\b(?:heal|mend|wound|injur|bleed|restor|regenerat|recover|cure|pain(?!t))"),
)
KINDS = tuple(row[0] for row in _TABLE)

#: 傷や体力の言葉しか無い、ふつうの回復薬。この割合は再生、残りは `PLAIN_OTHERS` から引く。
#: 世界にある薬の半分近くがこれで、全部を再生にすると、どの店の薬も同じバフになる。
PLAIN_REGEN = 0.5
PLAIN_OTHERS = ("might", "agility", "harden", "vigor")
ABILITY_OF = {row[0]: row[1] for row in _TABLE if row[1]}
BATTLE_OF = {row[0]: row[2] for row in _TABLE if row[2]}
_WORDS = tuple((row[0], re.compile(row[3], re.I)) for row in _TABLE)

#: レア度ごとの量（common〜mythic）。能力値は点、戦闘の効果は %。
ABILITY_STEPS = (1, 2, 3, 4, 5, 6)
BATTLE_STEPS = {
    "regen": (1.0, 1.5, 2.0, 2.5, 3.0, 4.0),
    "resist": (20, 30, 40, 50, 60, 70),
    "reduce": (5, 7, 10, 12, 15, 20),
}

#: 品に書く鍵（バフの名前）と値。世界の言語で書くデータなので、`healing.LABELS` と同じく辞書で持つ。
NAMES = {
    "ja": {"might": "怪力", "agility": "俊敏", "resist": "耐性", "harden": "硬化",
           "clarity": "明晰", "vigor": "頑健", "regen": "再生"},
    "en": {"might": "Might", "agility": "Agility", "resist": "Resistance", "harden": "Toughness",
           "clarity": "Lucidity", "vigor": "Hardiness", "regen": "Regeneration"},
}
#: 能力値の名前。`ABILITY_NAMES` は画面用（ゲームの訳の表で引く）、`ABILITY_LABELS` は品に書く綴り。
ABILITY_NAMES = {"strength": "筋力", "dexterity": "器用", "constitution": "耐久", "intelligence": "知力"}
ABILITY_LABELS = {
    "ja": ABILITY_NAMES,
    "en": {"strength": "Strength", "dexterity": "Dexterity", "constitution": "Constitution",
           "intelligence": "Intelligence"},
}

#: 画面に出すバフの名前の原文（`lang/<言語>.json`）。
TITLES = {
    "might": i18n.mark("怪力"), "agility": i18n.mark("俊敏"), "resist": i18n.mark("耐性"),
    "harden": i18n.mark("硬化"), "clarity": i18n.mark("明晰"), "vigor": i18n.mark("頑健"),
    "regen": i18n.mark("再生"),
}

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def choose(name, description, rng):
    """品の名前と説明から種類を決める。言葉で決まらない品は `rng` で引く。"""
    text = "{}\n{}".format(name or "", description or "")
    for kind, words in _WORDS:
        if words.search(text):
            if kind == "regen" and rng.random() >= PLAIN_REGEN:
                return rng.choice(PLAIN_OTHERS)
            return kind
    return rng.choice(KINDS)


def amount_of(kind, step, power=1.0):
    """種類と段（0〜5。common〜mythic）から量。能力値は整数で 1 以上、戦闘の効果は小数1桁まで。"""
    if kind in ABILITY_OF:
        return max(1, int(round(ABILITY_STEPS[step] * float(power))))
    value = round(BATTLE_STEPS[BATTLE_OF[kind]][step] * float(power), 1)
    value = min(90.0, max(0.5, value))
    return int(value) if value == int(value) else value


def value_text(kind, amount, lang):
    """品に書く値。`筋力 +3`・`受けるダメージ -10%`（戦闘の効果の文は窓口と同じ）。"""
    lang = lang if lang in NAMES else "en"
    if kind in ABILITY_OF:
        return "{} +{}".format(ABILITY_LABELS[lang][ABILITY_OF[kind]], amount)
    return battle_effects.text_of(BATTLE_OF[kind], amount, None, lang)


def shown_value(kind, amount):
    """画面に出す値（`value_text` を表示言語で）。"""
    if kind in ABILITY_OF:
        return "{} +{}".format(i18n.game(ABILITY_NAMES[ABILITY_OF[kind]]), amount)
    return battle_effects.value_text(BATTLE_OF[kind], amount)


def stamp(attributes, key, value, before):
    """品に1行足す。`before`（疲労負荷の鍵）の前に入れ、辞書は同じものを中で組み直す。"""
    rebuilt = []
    for name, held in attributes.items():
        if name == before:
            rebuilt.append((key, value))
        rebuilt.append((name, held))
    if before not in attributes:
        rebuilt.append((key, value))
    attributes.clear()
    attributes.update(rebuilt)


def read(attributes):
    """品に書かれたバフ `(種類, 量)`。無ければ None。言語を跨いで探す。"""
    for names in NAMES.values():
        for kind, key in names.items():
            if key not in attributes:
                continue
            found = _NUMBER.search(str(attributes[key]))
            if found is None:
                continue
            amount = float(found.group())
            if amount > 0:
                return kind, int(amount) if amount == int(amount) else amount
    return None


def keys():
    """こちらが品に書く鍵の全部（設定で切っている間、説明欄で伏せる）。"""
    return {key for names in NAMES.values() for key in names.values()}


# ---------------------------------------------------------------- いま効いている1件
def active(entry, today):
    """控えの1件がまだ効いているか。日付が変わっていれば偽。

    いまの暦が読めない間は効いている扱い。飲んだ日の無い控えは、切れる日が決まらないので効いていない扱い。
    """
    if not isinstance(entry, dict) or entry.get("kind") not in KINDS:
        return False
    amount = entry.get("amount")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount <= 0:
        return False
    day = entry.get("day")
    return day is not None and (today is None or day == today)


def entry_of(kind, amount, item_name, today):
    return {"kind": kind, "amount": amount, "item": str(item_name or ""), "day": today}


def ability_answer(entry):
    """窓口 `abilities` への答え。能力値のバフでなければ None。"""
    name = ABILITY_OF.get(entry["kind"])
    return {name: entry["amount"]} if name else None


def battle_answer(entry):
    """窓口 `battle_effects` への答え。戦闘の効果のバフでなければ None。"""
    name = BATTLE_OF.get(entry["kind"])
    return {name: entry["amount"]} if name else None
