# -*- coding: utf-8 -*-
"""画面に出す中身を集める。人物とセーブは読むだけで、書き換えない。Kivy には触らない。"""
import ast
import re

from instantale_modloader import (abilities, battle_effects, dates, equipment, expressions, frames, i18n, items, npcs,
                                  outfits, sheet_text, ui)

t = i18n.translator(__file__)

HEALTHY = i18n.mark("良好")
INJURY = i18n.mark("{part}: {stage}")
AFFINITY = i18n.mark("好感度 {value}")
TALKS = i18n.mark("会話 {count}回")
JOIN = i18n.mark("・")
NAME_JOIN = i18n.mark("、")
YEARS = i18n.mark("{age}歳")
USES = i18n.mark("残り {left}/{full}")
ELEMENT = i18n.mark("{element}属性")
#: 装備欄の部位（`333_` の名前）。装備欄が無いときは品の種類で書く。
REGIONS = {"head": i18n.mark("頭"), "left_hand": i18n.mark("左手"), "right_hand": i18n.mark("右手"),
           "body": i18n.mark("胴"), "arms": i18n.mark("腕"), "legs": i18n.mark("脚"),
           "accessory1": i18n.mark("装飾"), "accessory2": i18n.mark("装飾"),
           "free1": i18n.mark("自由"), "free2": i18n.mark("自由")}
KINDS = {"weapon": i18n.mark("武器"), "wearable": i18n.mark("防具")}
DAY = i18n.mark("{day}日")
DAYS = i18n.mark("{start}～{end}日")
DATES = i18n.mark("{start}～{end}")

#: 素のゲームが NPC の全員に入れる年齢（GAME.md §2.23）。年齢が決まっていない印とみなし、画面に出さない。
GAME_AGE = 20
#: 職業（ゲームの `job`）の呼び名。町の人物の `job` は、主をしている施設の種類と同じ語（GAME.md §2.13.1）。
#: 表に無い語（MOD やセーブエディタで付けた職業）は、そのまま出す。
JOBS = {"adventure": i18n.mark("冒険者"), "inn": i18n.mark("宿屋の主"), "guild": i18n.mark("ギルドの長"),
        "administrative_office": i18n.mark("役場の長"), "medical_facility": i18n.mark("医療施設の主"),
        "general_store": i18n.mark("雑貨屋の主"), "specialty_shop": i18n.mark("専門店の主"),
        "blacksmith": i18n.mark("鍛冶屋の主"), "training_facility": i18n.mark("訓練所の主"),
        "colosseum": i18n.mark("闘技場の主"), "underworld_office": i18n.mark("裏の事務所の主"),
        "slave_market": i18n.mark("奴隷市場の主"), "free": i18n.mark("町の施設の主"), "other": i18n.mark("その他")}
ATTACK, MAGIC, DEFENSE = i18n.mark("攻撃力"), i18n.mark("魔力"), i18n.mark("防御力")
#: 攻撃力・魔力・防御力の式の説明。
FORMULA = i18n.mark("{base} {score} × レベル係数 {rate}")
AVERAGE = i18n.mark("能力値の平均")
RATE = i18n.mark("レベル係数 {rate} ＝（レベル {level} ＋ 5）÷ 5")
BEFORE = i18n.mark("元の{ability}")
PLUS, MINUS = i18n.mark(" ＋ 補正 {amount}"), i18n.mark(" － 補正 {amount}")
#: 誰でも持っている技（ゲームの原文）。スキルの欄に出さない。
BASIC_SKILLS = ("通常攻撃", "逃げる")
#: 1行に出す属性の値（ゲームの原文）。
POWERS = ("攻撃力", "防御力")
#: 経歴の1件がこの字数を超えたら折りたたみ、書き出しの `FOLD_TO` 字（2行ほど）だけを出す。1件の中央値は約130字。
FOLD_OVER, FOLD_TO = 120, 60
#: 人生の記録の行に埋まっている、Python の並びの表記（`['リュウ', 'ジーン']`）。
_LIST = re.compile(r"\[(?:'[^']*'|\"[^\"]*\")(?:, *(?:'[^']*'|\"[^\"]*\"))*\]")
_MARK = re.compile(r"^<([^<>\n]{1,20})>")


def members(app):
    """仲間の id の並び（主人公を除く）。"""
    return [str(one) for one in ui.party_member_ids(app) if ui.character_of(app, one) is not None]


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _number(value):
    """画面に出す数。整数なら小数点を付けない。数でなければ None。"""
    if not frames.is_number(value):
        return None
    return int(value) if value == int(value) else round(value, 1)


# ------------------------------------------------------------ 状態・関係
def condition(app, character):
    """状態の欄の `(文, 悪い状態があるか)`。怪我、悪い状態、良い効果の順。"""
    hurt = [t(INJURY, part=sheet_text.part_name(part), stage=sheet_text.stage_name(part, stage))
            for part, stage, _injury in sheet_text.injured_parts(getattr(character, "body_parts", None))]
    status = getattr(character, "status", None)
    good = battle_effects.boons(app, character)
    rows = [(key in good, name) for key, name in
            ((key, _text(frames.field(row, "status_name", None)) or _text(key)) for key, row in status.items())
            if name] if isinstance(status, dict) else []
    bad = hurt + [name for boon, name in rows if not boon]
    fine = [name for boon, name in rows if boon]
    fine += [row["line"] for row in sheet_text.entries(app, character, sheet_text.STATUS)]
    return t(JOIN).join(bad + fine) or t(HEALTHY), bool(bad)


def age(character):
    """年齢の文。決まっていない人物は空文字。"""
    value = _number(getattr(character, "age", None))
    return "" if value is None or value <= 0 or value == GAME_AGE else t(YEARS, age=value)


def job(character):
    """職業の文。無い人物は空文字。"""
    value = _text(getattr(character, "job", None))
    return t(JOBS[value]) if value in JOBS else value


def level(character):
    """レベル。読めなければ None。"""
    return _number(getattr(character, "experience_level", None))


def experience(character):
    """`(今の経験値, 次のレベルに要る経験値)`。主人公の `Exp:` と同じゲームの計算。読めなければ None。

    生成されたままの人物は経験値が 0 から始まり、レベルに足りない分だけ今の値が負になる（GAME.md §2.17）。
    """
    ask = getattr(character, "calculate_current_required_exp_on_display", None)
    try:
        need, now = ask() if callable(ask) else (None, None)
    except Exception:           # レベルか経験値の欠けた人物
        return None
    return (int(now), int(need)) if frames.is_number(now) and frames.is_number(need) and need > 0 else None


def relation(character):
    affinity = npcs.affinity_value(character)
    count = _number((npcs.player_row(character) or {}).get("conversation_count"))
    words = npcs.relationship_marks(character)
    words += [] if affinity is None else [t(AFFINITY, value=affinity)]
    words += [t(TALKS, count=count)] if count else []
    return t(JOIN).join(words)


def feelings(character):
    """相手が主人公に抱いている感情の文。ゲームは並びで持つ。"""
    value = (npcs.player_row(character) or {}).get("affinity_text")
    lines = value if isinstance(value, (list, tuple)) else [value]
    return t(JOIN).join(_text(line) for line in lines if _text(line))


# ------------------------------------------------------------ 能力値・スキル・装備
def ability_rows(app, character):
    """`[(名前, 値, 補正)]`。値は補正を足した後のもの。"""
    scores, bonus = abilities.scores(app, character) or {}, abilities.bonus(app, character)
    return [(sheet_text.ability_name(key), _number(scores[key]), _number(bonus.get(key)) or 0)
            for key in sheet_text.ABILITY_NAMES if _number(scores.get(key)) is not None]


def _defense(character):
    """仲間が攻撃を受けるときの防御（ゲームの計算）。`Character.defense` は全員 0 で、戦闘に使われない（GAME.md §2.10.4）。"""
    ask = getattr(character, "get_npc_defense", None)
    try:
        return ask() if callable(ask) else None
    except Exception:           # 能力値の欠けた人物
        return None


def _formula(character, value, base, score, before=None):
    """値の式（GAME.md §2.10.4）の説明。計算の結果は、いつも `value` と合う。能力値かレベルを読めなければ空文字。

    攻撃力と魔力は元の能力値から作られ、怪我などで能力値が下がっても作り直されない。
    今の能力値で合わなければ元の能力値 `before` で書き、それでも合わない分は補正として足す。
    """
    rate = abilities.level_rate(character)
    if rate is None or not frames.is_number(score):
        return ""
    fits = lambda one: abs(one * rate - value) < 1
    if not fits(score) and frames.is_number(before) and fits(before):
        base, score = t(BEFORE, ability=base), before
    rest = 0 if fits(score) else int(round(value)) - int(round(score * rate))
    return (t(FORMULA, base=base, score=_number(score), rate=_number(rate))
            + (t(PLUS if rest > 0 else MINUS, amount=abs(rest)) if rest else "")
            + "\n" + t(RATE, rate=_number(rate), level=level(character)))


def power_rows(app, character):
    """戦闘の計算に使われる値 `[(名前, 値, 式の説明)]`。能力値の補正を足した後のもので、装備の分は入らない。"""
    bonus, scores, rows = abilities.bonus(app, character), abilities.scores(app, character) or {}, []
    first = getattr(character, "original_ability_scores", None)
    first = first if isinstance(first, dict) else {}
    for name, key in ((ATTACK, "attack_power"), (MAGIC, "magic_power")):
        value = abilities.raw(character, key)
        source = abilities.POWER_OF[key]
        before = first.get(source)
        rows.append((t(name), value + abilities.power_bonus(character, key, bonus) if frames.is_number(value) else None,
                     sheet_text.ability_name(source), scores.get(source),
                     before + bonus.get(source, 0) if frames.is_number(before) else None))
    six = [scores.get(key) for key in sheet_text.ABILITY_NAMES]
    rows.append((t(DEFENSE), _defense(character), t(AVERAGE),
                 sum(six) / len(six) if all(map(frames.is_number, six)) else None, None))
    return [(name, int(round(value)), _formula(character, value, base, score, before))
            for name, value, base, score, before in rows if frames.is_number(value)]


def skill_rows(app, character):
    """`[(名前, 残りの回数と属性, 説明)]`。後ろに、ほかの MOD が人物欄へ足している項目（格闘の熟練など）を続ける。"""
    basic = {form for name in BASIC_SKILLS for form in i18n.game_forms(name)}
    skills, rows = getattr(character, "skills", None), []
    for key, skill in (skills.items() if isinstance(skills, dict) else ()):
        name = _text(frames.field(skill, "name", None)) or _text(key)
        if not name or name in basic:
            continue
        left, full = (_number(frames.field(skill, field, None)) for field in ("current_uses", "max_uses"))
        element = _text(frames.field(skill, "element", None))
        notes = [t(USES, left=full if left is None else left, full=full)] if full is not None else []
        notes += [t(ELEMENT, element=sheet_text.element_name(element))] if element else []
        rows.append((name, t(JOIN).join(notes), _text(frames.field(skill, "description", None))))
    for row in sheet_text.entries(app, character, sheet_text.SKILLS):
        detail = row["detail"] or {"effects": [], "text": ""}
        lines = [effect["text"] for effect in detail["effects"]] + [detail["text"]]
        rows.append((row["line"], "", "\n".join(line for line in lines if line)))
    return rows


def gear_rows(app, character):
    """`[{"slot", "name", "power", "image", "rarity"}]`。"""
    rows = []
    for region, item in equipment.worn(app, character):
        kind, attributes = frames.attr(item, "item_type", None), frames.attr(item, "attributes", None)
        powers = [(name, _number(items.attr_get(attributes, name))) for name in POWERS]
        rows.append({"slot": t(REGIONS[region]) if region in REGIONS else t(KINDS[kind]) if kind in KINDS else "",
                     "name": frames.text_of(item, "name") or "-",
                     "power": t(JOIN).join("{} {}".format(i18n.game(name), value) for name, value in powers if value),
                     "image": frames.text_of(item, "image_src"), "rarity": frames.attr(item, "rarity", None)})
    return rows


# ------------------------------------------------------------ 経歴
def _unlist(match):
    try:
        return t(NAME_JOIN).join(str(one) for one in ast.literal_eval(match.group(0)))
    except (ValueError, SyntaxError):
        return match.group(0)


def record_text(content):
    """人生の記録1件の文。ゲームが並びのまま文字列にした所（`['…', '…']`）をほどく。"""
    if isinstance(content, (list, tuple)):
        return "\n".join(line for line in map(record_text, content) if line)
    if not isinstance(content, str):
        return ""
    lines = []
    for line in content.replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            try:
                inner = ast.literal_eval(line)
            except (ValueError, SyntaxError):
                inner = None
            if isinstance(inner, list):
                lines.append(record_text(inner))
                continue
        lines.append(_MARK.sub(r"〈\1〉", _LIST.sub(_unlist, line)))
    return "\n".join(line for line in lines if line)


def when(app, start, end):
    """記録の日の範囲。暦の MOD（`345_`）があれば年月日、無ければゲームの日数で書く。"""
    days = [day for day in (start, end) if isinstance(day, int) and not isinstance(day, bool)]
    if not days:
        return ""
    first, last = days[0], days[-1]
    shown = [dates.text(app, day) for day in (first, last)]
    if all(shown):
        return shown[0] if shown[0] == shown[1] else t(DATES, start=shown[0], end=shown[1])
    return t(DAY, day=first) if first == last else t(DAYS, start=first, end=last)


def history(app, character):
    """人生の記録 `[(日付, 文)]`。新しい順。"""
    log = getattr(character, "life_log", None)
    rows = [(row.get("day_start"), row.get("day_end"), record_text(row.get("content")))
            for row in (log if isinstance(log, list) else ()) if isinstance(row, dict)]
    rows = [row for row in reversed(rows) if row[2]]
    rows.sort(key=lambda row: row[1] if frames.is_number(row[1]) else -1, reverse=True)
    return [(when(app, start, end), text) for start, end, text in rows]


def opening(text):
    """折りたたんだときに出す書き出し。折りたたむほど長くなければ、渡した文のまま。"""
    return text if len(text) <= FOLD_OVER else text[:FOLD_TO].rstrip() + "…"


# ------------------------------------------------------------ まとめ
def face(app, character):
    """顔の絵のパス。無ければ立ち絵。"""
    path = frames.field(getattr(character, "image_src", None), "face", None)
    path = path if isinstance(path, str) and path else expressions.portrait_path(character)
    return outfits.resolve(path, app) or path if path else None


def card(app, npc_id):
    """左の一覧の1件。"""
    character = ui.character_of(app, npc_id)
    return {"name": ui.character_name(app, npc_id, limit=None), "level": level(character),
            "hp": npcs.hit_points(character), "face": face(app, character)}


def brief(app, character):
    """カードのメニューに出す分だけの中身。形は `read` と同じで、メニューに出さない項目は空にする。"""
    status, ill = condition(app, character)
    return {"hp": npcs.hit_points(character), "level": level(character), "exp": None, "status": status, "ill": ill,
            "job": "", "age": "", "relation": relation(character), "feelings": ""}


def read(app, npc_id, story=True, hidden=True):
    """選んでいる仲間の中身。`story` が偽なら性格と経歴を、`hidden` が偽なら外見・口調・戦闘の値を入れない。"""
    character = ui.character_of(app, npc_id)
    portrait = expressions.portrait_path(character)
    status, ill = condition(app, character)
    return {"portrait": (outfits.resolve(portrait, app) or portrait) if portrait else None,
            "hp": npcs.hit_points(character), "level": level(character), "exp": experience(character),
            "status": status, "ill": ill, "job": job(character), "age": age(character),
            "relation": relation(character), "feelings": feelings(character),
            "abilities": ability_rows(app, character),
            "powers": power_rows(app, character) if hidden else [], "skills": skill_rows(app, character),
            "gear": gear_rows(app, character), "profile": _text(getattr(character, "profile", None)),
            "look": _text(getattr(character, "look_description", None)) if hidden else "",
            "speech": _text(getattr(character, "speech_style", None)) if hidden else "",
            "personality": _text(getattr(character, "personality", None)) if story else "",
            "history": history(app, character) if story else []}
