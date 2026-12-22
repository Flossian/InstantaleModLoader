# -*- coding: utf-8 -*-
"""素手の値と格闘の熟練の決まり。ゲームにも画面にも触らない（`tools\\tests\\test_unarmed_combat.py`）。

素手の値は、ゲームが素点 `get_base_damage_value(能力, 武器の攻撃力)` に渡す武器の攻撃力の代わり（素手でゲームが渡すのは 1）:

    物理  素手の値 = 攻撃力 ＋ 熟練の★ × 2 × レベル係数 ＋ 籠手の防御力 × 籠手の割合
    魔法  素手の値 = 魔力

攻撃力は筋力 × レベル係数、レベル係数は (レベル + 5) ÷ 5（GAME.md §2.10.4）。
★ひとつは筋力 2 つ分（352 の熟練の★と同じ数え方）。★0・籠手なしの素点は 2 × 攻撃力 で、ゲームの仲間と敵の素点と同じ形になる。
"""

import re

from instantale_modloader import items as _items

#: ★に上がる、素手で殴った回数。
SKILL_STEPS = (20, 60, 120, 200, 300)
#: ★ひとつが能力値いくつ分か。
STAR_ABILITY = 2
#: 籠手の品の `attributes['item_detail']`。
GAUNTLETS = "gauntlets"
#: 防具の能力値の名前（原文）。品からは `stat_of` がローダの `items.attr_get` で読む
#: （英語の世界の品の `Defense` も同じ鍵と読む。TECH.md §3.3.40 の「アイテムの属性のキー」）。
DEFENSE = "防御力"


def number(value, default=None):
    if isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def level_factor(level):
    """レベル係数 (レベル + 5) ÷ 5。読めないレベルは 0 とみなす。"""
    return (max(0.0, number(level, 0.0)) + 5.0) / 5.0


def new_skill():
    return {"count": 0}


def skill_count(record):
    return max(0, int(number((record or {}).get("count"), 0)))


def stars_of(count):
    """格闘の熟練の★（0〜5）。殴った回数が `SKILL_STEPS` の段に届いた数。"""
    return sum(1 for step in SKILL_STEPS if int(count) >= step)


def to_next(count):
    """次の★までの回数。★がいちばん上なら None。"""
    for step in SKILL_STEPS:
        if int(count) < step:
            return step - int(count)
    return None


def next_step(count):
    """次の★に要る回数（段の値）。★がいちばん上なら None。"""
    for step in SKILL_STEPS:
        if int(count) < step:
            return step
    return None


def star_bonus(level, stars):
    """熟練の★が素手の値に足す量（★ × 2 × レベル係数）。"""
    return max(0, int(number(stars, 0))) * STAR_ABILITY * level_factor(level)


def gauntlet_bonus(gauntlet, gauntlet_percent):
    """籠手が素手の値に足す量（防御力 × 割合）。"""
    return max(0.0, number(gauntlet, 0.0)) * max(0.0, number(gauntlet_percent, 0.0)) / 100.0


def shown(value):
    """画面に出す整数（能力欄の括弧と同じ丸め）。"""
    return int(round(value))


def unarmed_value(power, level, stars, gauntlet=0, gauntlet_percent=0, physical=True):
    """素手の値。`power` は素点に渡る能力の値（物理は攻撃力、魔法は魔力）。読めなければ None。"""
    power = number(power)
    if power is None or power <= 0:
        return None
    if not physical:
        return power
    return power + star_bonus(level, stars) + gauntlet_bonus(gauntlet, gauntlet_percent)


def detail_of(item):
    attrs = getattr(item, "attributes", None)
    value = attrs.get("item_detail") if isinstance(attrs, dict) else None
    return value if isinstance(value, str) else ""


def stat_of(item, name):
    attrs = getattr(item, "attributes", None)
    if not isinstance(attrs, dict):
        return 0.0
    return max(0.0, number(_items.attr_get(attrs, name), 0.0))


def is_weapon(item):
    return getattr(item, "item_type", None) == "weapon"


def is_gauntlets(item):
    return getattr(item, "item_type", None) == "wearable" and detail_of(item) == GAUNTLETS


def gauntlet_of(items):
    """身に着けている品の中の籠手 `(品, 防御力)`。いちばん防御力の高い1つ。無ければ `(None, 0.0)`。"""
    chosen, top = None, 0.0
    for item in items:
        if not is_gauntlets(item):
            continue
        value = stat_of(item, DEFENSE)
        if chosen is None or value > top:
            chosen, top = item, value
    return chosen, top


def same(a, b):
    """素点に渡った能力の値と主人公の値が同じか（整数と小数の違いは見ない）。"""
    a, b = number(a), number(b)
    return a is not None and b is not None and abs(a - b) < 0.5


def kind_of_power(power, attack_power, magic_power):
    """素点に渡った能力が物理か魔法か。`"physical"` / `"magical"` / `"unknown"`。

    攻撃力と魔力が同じ数なら見分けられないので物理とみなす（攻撃力を先に見る）。
    """
    if same(power, attack_power):
        return "physical"
    if same(power, magic_power):
        return "magical"
    return "unknown"


def restate_attack(text, value):
    """能力欄の `Atk:N(+0)` の括弧の中を素手の値にする。括弧の中は装備の値で、素手のときゲームは 0 を出す。

    0 でなければそのまま返す。
    """
    if not isinstance(text, str) or value is None:
        return text
    return re.sub(r"^(Atk:[0-9.]+)\(\+0\)", lambda m: "{}(+{})".format(m.group(1), shown(value)),
                  text, count=1, flags=re.M)


def add_note(texts, marker, note):
    """審判への送信のうち、`marker` を含むものの末尾の本文へ `note` を足した並び。足さないなら None。"""
    texts = list(texts)
    if not texts or not note or not any(marker in text for text in texts) or note in texts[-1]:
        return None
    texts[-1] = texts[-1] + "\n\n" + note
    return texts


def add_prompt_note(p, marker, note):
    """`add_note` をプロンプト `p`（ローダの窓口 `prompts` の `Prompt`）に当てる。足したら True。

    末尾の本文は、空でない本文のうち最後の物（役は問わない）。前の版の `llm.wrap_outgoing` が
    空でない本文だけを並べて渡していたのと同じ当て方。
    """
    filled = [index for index in range(len(p.messages)) if p.content(index)]
    result = add_note([p.content(index) for index in filled], marker, note)
    if result is None:
        return False
    return p.set(filled[-1], result[-1])
