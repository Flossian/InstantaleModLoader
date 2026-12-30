# -*- coding: utf-8 -*-
"""勢力と情勢の窓に出す中身を組む。ゲームにも Kivy にも触らない（辞書と文字列だけを扱う）。

窓の見た目と言葉は VERIFICATION.md §3.98「勢力と情勢のウィンドウ」。
色は段階（-2〜+2）で渡し、描く側（`window.py`）が段階の色に塗る。

    model = view.build(ledger, day=…, here=…, area_names=…, laws=…)

返す形:

    {"status": "ready" | "building" | "none" | "failed",
     "message": 窓に1文だけ出すとき（ready 以外）,
     "here": "土地F3（白翼騎士団の影響下）" / "",
     "cards": [{"name", "kind", "stage", "title", "note", "towns", "relations": [(相手, 段)], "cautions"}],
     "rumors": [{"when", "text", "follow": [(文, 段 or None)]}],
     "history": [{"when", "pieces": [(文, 段 or None)], "reason"}]}

画面の文は日本語の原文を `i18n.mark` で持ち、ここで `t()` に通して訳した形で返す（TECH.md §5.17）。
勢力の名前・街の名前・噂・理由・来歴の出来事の名前（台帳に書いた値）は訳さない。
"""
from instantale_modloader import frames, i18n

from . import rules

t = i18n.translator(__file__)

#: 窓に出す噂と来歴の期間（日）。
SHOWN_DAYS = 365

MESSAGES = {
    None: i18n.mark("読み込み中。後で開き直すと出る。"),
    rules.NONE: i18n.mark("この世界の設定には、代表する勢力が見当たらない。"),
    rules.FAILED: i18n.mark("読み込めなかった。ロードし直すともう一度試す。"),
}
WANTED_TEXT = i18n.mark("手配が解除されるまで、これ以上関係性が改善する見込みはない。")
LOCKED_TEXT = i18n.mark("並大抵の働きでは、この敵意が解ける見込みはない。")
TODAY_TEXT = i18n.mark("今日")
DAYS_AGO_TEXT = i18n.mark("{days}日前")
HERE_TEXT = i18n.mark("{area}（{faction}の影響下）")
#: 噂の下に添える一文（`follow_of`）。段が変わったときは3つの部品を並べ、真ん中を段の色で塗る。
FOLLOW_CHANGED = (i18n.mark("これにより、{a}と{b}は"), i18n.mark("{relation}関係"), i18n.mark("となったようだ。"))
FOLLOW_DEEPER = i18n.mark("これにより、{a}と{b}の溝は一層深まったようだ。")
FOLLOW_WORSE = i18n.mark("これにより、{a}と{b}の関係には悪化の兆しが見えるようだ。")
FOLLOW_STRONGER = i18n.mark("これにより、{a}と{b}の結束は一層強まったようだ。")
FOLLOW_BETTER = i18n.mark("これにより、{a}と{b}の関係には改善の兆しが見えるようだ。")
#: 来歴の一文（`pieces_of`）。頭の句（`LEAD_*`）に、段階が変わったか・変わらないかの文を続ける。
RECONCILE_TEXT = i18n.mark("説得が実り、{name}の敵意に和らぐ余地が生まれたようだ。")
LEAD_INCIDENT = i18n.mark("{incident}を解決したことで、")
LEAD_ECHO = i18n.mark("{name}への働きが伝わり、")
LEAD_QUEST = i18n.mark("依頼「{quest}」を果たしたことで、")
LEAD_COMMISSION = i18n.mark("指名の依頼「{quest}」を果たしたことで、")
LEAD_HUNTER = i18n.mark("{incident}を討ったことで、")
LEAD_RUMOR = i18n.mark("{incident}に関わったという噂が流れ、")
LEAD_TALK = i18n.mark("会話により、")
#: 来歴に出来事の名前が無いときの予備（台帳にはふつう名前がある）。
DEFAULT_INCIDENT = i18n.mark("街の出来事")
DEFAULT_QUEST = i18n.mark("名前の無い依頼")
DEFAULT_HUNTER = i18n.mark("刺客")
DEFAULT_RUMOR = i18n.mark("悪事")
CHANGED_HEAD = i18n.mark("{lead}{name}の態度は")
CHANGED_FROM = i18n.mark("から")
CHANGED_TAIL = i18n.mark("となった。")
SAME_UP = i18n.mark("{lead}{name}の評価が上がった（")
SAME_DOWN = i18n.mark("{lead}{name}の評価が下がった（")
SAME_TAIL = i18n.mark("のまま）。")


def stage_name(names, stage):
    """段の名前（`rules.STANDING_NAMES` / `rules.RELATION_NAMES`）を画面の言葉で。知らない段は空。"""
    return t(names[stage]) if stage in names else ""


def when_text(day, then):
    if day is None or not isinstance(then, (int, float)):
        return ""
    ago = int(day - then)
    return t(TODAY_TEXT) if ago <= 0 else t(DAYS_AGO_TEXT, days=ago)


def _recent(day, then):
    return day is None or not isinstance(then, (int, float)) or day - then <= SHOWN_DAYS


def _name(ledger, faction_id):
    faction = rules.faction_by_id(ledger, faction_id)
    return faction["name"] if faction else "?"


def _worst_law(ledger, faction_id, laws):
    towns = [t for t, row in (ledger.get("towns") or {}).items() if row.get("faction") == faction_id]
    found = [laws[t] for t in towns if isinstance(laws, dict) and frames.is_number(laws.get(t))]
    return min(found) if found else None


def cautions_of(ledger, faction_id, laws):
    """札の注意の行。手配の上限は、その上限に届いているときだけ（届く前は上がる余地がある）。"""
    row = (ledger.get("standing") or {}).get(faction_id) or {}
    score = row.get("score", 0)
    out = []
    worst = _worst_law(ledger, faction_id, laws)
    if worst is not None and worst < 0:
        ceiling = rules.ENEMY_CEILING if worst <= rules.HEAVILY_WANTED_AT else rules.WANTED_CEILING
        if score >= ceiling:
            out.append(t(WANTED_TEXT))
    if row.get("locked"):
        out.append(t(LOCKED_TEXT))
    return out


def card_of(ledger, faction, area_names, laws, asks=None):
    faction_id = faction["id"]
    row = (ledger.get("standing") or {}).get(faction_id) or {}
    stage = rules.standing_stage(row.get("score", 0))
    towns = [area_names.get(t, t) for t, r in (ledger.get("towns") or {}).items()
             if r.get("faction") == faction_id]
    relations = []
    for other in ledger.get("factions") or []:
        if other["id"] != faction_id:
            relations.append((other["name"], rules.relation_stage(ledger, faction_id, other["id"])))
    relations.sort(key=lambda pair: pair[1])
    title = row.get("title") if row.get("title") and row.get("title_stage") == stage else ""
    return {"name": faction["name"], "kind": faction.get("kind") or "", "stage": stage,
            "title": title or "", "note": faction.get("note") or "", "towns": towns,
            "relations": relations, "cautions": cautions_of(ledger, faction_id, laws),
            "ask": (asks or {}).get(faction_id) or ""}


def follow_of(ledger, event):
    """噂の下に添える一文。段が変わればその関係を段の色で、変わらなければ向きだけを書く。"""
    a, b = _name(ledger, event.get("a")), _name(ledger, event.get("b"))
    before, after = event.get("before"), event.get("after")
    direction = event.get("direction") or 0
    if isinstance(before, int) and isinstance(after, int) and before != after:
        head, middle, tail = FOLLOW_CHANGED
        return [(t(head, a=a, b=b), None),
                (t(middle, relation=stage_name(rules.RELATION_NAMES, after)), after), (t(tail), None)]
    floor = rules.PEACEFUL_FLOOR if ledger.get("peaceful") else rules.RELATION_MIN
    if direction < 0:
        at_limit = isinstance(after, int) and after <= floor
        template = FOLLOW_DEEPER if at_limit else FOLLOW_WORSE
    else:
        at_limit = isinstance(after, int) and after >= rules.RELATION_MAX
        template = FOLLOW_STRONGER if at_limit else FOLLOW_BETTER
    return [(t(template, a=a, b=b), None)]


def pieces_of(ledger, entry):
    """来歴の一文。段階が変わったときは前と後の段階の名前を、変わらないときは今の段階を、段階の色で書く。"""
    name = _name(ledger, entry.get("faction"))
    before, after = entry.get("before", 0), entry.get("after", 0)
    stage = rules.standing_stage(after)
    was = rules.standing_stage(before)
    changed = was != stage
    kind = entry.get("kind")
    if kind == rules.RECONCILE:
        return [(t(RECONCILE_TEXT, name=name), None)]
    if kind == rules.INCIDENT:
        lead = t(LEAD_INCIDENT, incident=entry.get("incident") or t(DEFAULT_INCIDENT))
    elif kind == rules.QUEST:
        lead = t(LEAD_QUEST, quest=entry.get("incident") or t(DEFAULT_QUEST))
    elif kind == rules.COMMISSION:
        lead = t(LEAD_COMMISSION, quest=entry.get("incident") or t(DEFAULT_QUEST))
    elif kind == rules.ECHO:
        lead = t(LEAD_ECHO, name=_name(ledger, entry.get("by")))
    elif kind == rules.HUNTER:
        lead = t(LEAD_HUNTER, incident=entry.get("incident") or t(DEFAULT_HUNTER))
    elif kind == rules.RUMOR:
        lead = t(LEAD_RUMOR, incident=entry.get("incident") or t(DEFAULT_RUMOR))
    else:
        lead = t(LEAD_TALK)
    if changed:
        return [(t(CHANGED_HEAD, lead=lead, name=name), None),
                (t(rules.STANDING_NAMES[was]), was), (t(CHANGED_FROM), None),
                (t(rules.STANDING_NAMES[stage]), stage), (t(CHANGED_TAIL), None)]
    template = SAME_UP if after > before else SAME_DOWN
    return [(t(template, lead=lead, name=name), None),
            (t(rules.STANDING_NAMES[stage]), stage), (t(SAME_TAIL), None)]


def outline(ledger, colors):
    """窓口 `factions` に渡す辞書（TECH.md §3.3.51）。勢力が読み取れていなければ None。`colors` は `{段階: 色}`。"""
    if not isinstance(ledger, dict) or ledger.get("status") != rules.READY:
        return None
    rows = []
    for faction in ledger.get("factions") or []:
        score = ((ledger.get("standing") or {}).get(faction["id"]) or {}).get("score", 0)
        stage = rules.standing_stage(score)
        rows.append({"id": faction["id"], "name": faction["name"], "stage": stage,
                     "label": t(rules.STANDING_NAMES[stage]), "color": colors[stage]})
    towns = {town: row.get("faction") for town, row in (ledger.get("towns") or {}).items() if isinstance(row, dict)}
    return {"factions": rows, "towns": towns}


def build(ledger, *, day=None, here=None, area_names=None, laws=None, asks=None):
    """窓の中身。`here` はいまいる土地の id、`area_names` は `{土地 id: 名前}`、`laws` は `{土地 id: 手配度}`、
    `asks` は `{勢力の id: 指名の依頼の行}`（`commission.lines`）。"""
    ledger = ledger if isinstance(ledger, dict) else {}
    area_names = area_names or {}
    status = ledger.get("status")
    if status != rules.READY:
        return {"status": status or "building", "message": t(MESSAGES.get(status, MESSAGES[None])),
                "here": "", "cards": [], "rumors": [], "history": []}
    here_text = ""
    if here is not None:
        here_text = area_names.get(str(here), "")
        owner = rules.faction_of_town(ledger, str(here))
        if here_text and owner:
            here_text = t(HERE_TEXT, area=here_text, faction=_name(ledger, owner))
    cards = [card_of(ledger, faction, area_names, laws or {}, asks) for faction in ledger.get("factions") or []]
    rumors = []
    for event in reversed(ledger.get("events") or []):
        if not isinstance(event, dict) or not event.get("rumor") or not _recent(day, event.get("day")):
            continue
        rumors.append({"when": when_text(day, event.get("day")), "text": event["rumor"],
                       "follow": follow_of(ledger, event)})
    history = []
    for entry in reversed(ledger.get("history") or []):
        if not isinstance(entry, dict) or not _recent(day, entry.get("day")):
            continue
        history.append({"when": when_text(day, entry.get("day")), "pieces": pieces_of(ledger, entry),
                        "reason": entry.get("reason") or ""})
    return {"status": rules.READY, "message": "", "here": here_text, "cards": cards, "rumors": rumors,
            "history": history}
