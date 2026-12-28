# -*- coding: utf-8 -*-
"""この MOD が作る人物（裏稼業の冒険者・同房の囚人）の名前。その土地と世界の人名に合わせて付ける。

名前だけを先に LLM に候補で出させ、既に居る人物と重ならないものを `pick_name` が選ぶ。
見本は、今いる土地に居る人物を主に、ほかの土地の人物を補助に渡す（街ごとに人名の系統が違う世界がある）。
選ぶのを LLM に任せないのは、見本の名前をそのまま写す回があるため（VERIFICATION.md §3.181）。
プロンプトは日本語のまま、書かせる言語だけを替える（TECH.md §5.3）。
"""

import re

from instantale_modloader import imagegen, llm, modnpc, npcs, state, ui

#: 年恰好（ゲームの見た目の種類 `npcs.LOOK_CATEGORIES` のうち大人だけ）→ プロンプトに書く言い方と、若いか。
LOOKS = (("young man", "若い男", True), ("middle-aged man", "中年の男", False), ("old man", "老いた男", False),
         ("young woman", "若い女", True), ("middle-aged woman", "中年の女", False), ("old woman", "老いた女", False))

#: 名前の見本に渡す人数の上限（今いる土地・ほかの土地。それぞれ無作為に選ぶ）。
LOCAL_MAX, OTHERS_MAX = 40, 20
NO_RECORD = "（記録なし）"
ASK_TIMEOUT = 90.0
ASK_MAX_TOKENS = 400
#: 両端の引用符を外した候補に残っていれば、名前ではなく、答えに混ざった JSON の断片。
JSON_MARKS = re.compile(r"[{}\"]|'\s*:")
#: 名前の候補を出させるプロンプト。
PROMPT = (
    "あなたはRPGの世界に住む人物に名前を付ける係です。\n"
    "\n"
    "【この世界の概要】\n"
    "{overview}\n"
    "\n"
    "舞台となる土地: {area}\n"
    "土地の様子: {notes}\n"
    "この土地に居る人物の名前: {local}\n"
    "ほかの土地に居る人物の名前: {others}\n"
    "\n"
    "{born}「{look_ja}」の名前の候補を10個考えてください。\n"
    "- {fit}響きと字の種類、姓が付くかどうかも合わせる。"
    "この土地に居る人物が少なければ、ほかの土地の人物に合わせる\n"
    "- 人名だけを書く。肩書き・職業・通り名・渾名は、上の人物に付いていても真似ない\n"
    "- 上の名前と、その一部を変えただけの名前は使わない。候補どうしは最初の音を変える\n"
    "- 読み仮名や説明は付けない\n"
    "\n"
    "- names: {language}。候補10個を「、」で区切って1行に並べる\n"
)
#: プロンプトの `{born}` と `{fit}`。その土地で生まれた人物と、決まった故郷の無い人物。
BORN_HERE = ("この土地で生まれ育った", "この土地に居る人物たちの中に並べても違和感の無い、同じ文化の人名にする。")
BORN_NOWHERE = ("よその土地から流れてきた", "この世界に居てもおかしくない人名にする。")


def place_of(app, area, lang):
    """プロンプトに書く世界と土地の項目（人物を作るプロンプトと共通）。材料なので切らない。"""
    return {"overview": ui.world_overview(app) or NO_RECORD, "area": ui.area_name(app, area, limit=None),
            "notes": npcs.clean_text(npcs.area_notes(area), None) or NO_RECORD, "language": llm.language_name(lang)}


def samples(rng, people, area_id):
    """名前の見本 `(今いる土地の人物, ほかの土地の人物)`。`people` は `{id: セーブの素データ}`。
    `area_id` が None なら、全員をほかの土地の人物として扱う。

    ゲームが作った人物だけを使う（MOD が作った人物の名前を見本にすると、その形に寄る）。
    """
    local, others = set(), set()
    for npc_id, data in people.items():
        name = data.get("name")
        if not modnpc.is_mod_npc(npc_id) and isinstance(name, str) and name.strip():
            here = area_id is not None and str(data.get("current_area")) == str(area_id)
            (local if here else others).add(name.strip())
    others -= local
    return tuple(rng.sample(sorted(found), min(len(found), most))
                 for found, most in ((local, LOCAL_MAX), (others, OTHERS_MAX)))


def build_prompt(look_ja, local, others, rootless=False, **place):
    born, fit = BORN_NOWHERE if rootless else BORN_HERE
    return PROMPT.format(look_ja=look_ja, born=born, fit=fit, local="、".join(local) or NO_RECORD, others="、".join(others) or NO_RECORD, **place)


def tidy_name(value, limit):
    """答えの名前。番号と、読み仮名などの括弧書きを落とす。"""
    if not isinstance(value, str):
        return ""
    for mark in "（(［[【":
        head = value.split(mark, 1)[0]
        value = head if head.strip() else value
    return re.sub(r"^[\d\s.．)）\-*]+", "", npcs.clean_name(value, limit)).strip("「」『』\"' 　。")


def name_parts(name):
    """名前を姓・名・肩書きに分けた並び（「・」と空白で分ける）。"""
    return [part for part in re.split(r"[・･=＝\s　]+", str(name or "")) if part]


def is_taken(name, used):
    """`name` の姓か名が、既に居る人物の名前 `used` に出てくるか。

    「行政官ガレス」のように肩書きと続けて書く名前があるので、3字以上なら途中に含まれるだけでも重なりとみなす。
    """
    parts = name_parts(name)
    return any(part in name_parts(other) or (len(part) > 2 and part in other) for other in used for part in parts)


def is_json_piece(part):
    """候補が JSON の断片か。ローカルの LLM が、答えの文字列に構造の定義を書き写した回がある（VERIFICATION.md §3.181）。"""
    return bool(JSON_MARKS.search(part.strip(" \t\r　\"'")))


def pick_name(rng, value, used, limit, has_picture=lambda name: False):
    """候補の並び `value` から、既に居る人物と重ならない名前を1つ。全部重なるなら同じ名前でないもの、それも無ければ空。

    `has_picture(名前)` が真の名前は、ほかに候補があれば選ばない。立ち絵は名前のフォルダに置かれるので、
    もう居ない人物の絵が残っていると、その顔になる。
    """
    if not isinstance(value, str):
        return ""
    found = [name for name in (tidy_name(part, limit) for part in re.split(r"[、,，;；\n]", value)
                                 if not is_json_piece(part)) if name]
    fresh = [name for name in found if not is_taken(name, used)] or [name for name in found if name not in used]
    fresh = [name for name in fresh if not has_picture(name)] or fresh
    return rng.choice(fresh) if fresh else ""


def choose(ctx, app, area, look_ja, *, rng, lang, limit, manager_name, label, write, rootless=False):
    """名前を1つ決める。LLM が答えないか、使える候補が無ければ空。

    `area` は生まれた土地。決まった故郷の無い人物は `rootless` を真にし、`area` に今いる土地を渡す。
    """
    local, others = samples(rng, npcs.save_npcs(app), None if rootless else ui.area_id_of(area))
    prompt = build_prompt(look_ja, local, others, rootless=rootless, **place_of(app, area, lang))
    data = llm.ask(ctx, manager_name, llm.add_language_rule([{"role": "user", "content": prompt}], lang),
                   timeout=ASK_TIMEOUT, structure=llm.create_structure(ctx, "ModPersonNames", {"names": (str, ...)}, label=label),
                   max_tokens=ASK_MAX_TOKENS, label=label, write=write)
    names = data.get("names") if isinstance(data, dict) else None
    world = state.world_key(app)
    name = pick_name(rng, names, modnpc.names_in_use(app), limit,
                     has_picture=lambda name: imagegen.portrait_files(world, name) is not None)
    write("{}: named {!r} after {} local and {} other name(s)".format(label, name, len(local), len(others)) if name
          else "{}: no usable name in {!r}".format(label, names))
    return name
