# -*- coding: utf-8 -*-
"""事件の控え: 供述・手持ちの話・崩した嘘・告発。ゲームのことを何も知らない。

ここが持つのは「いま何を聞き、何を崩したか」だけ。
施設の引き当ても NPC の名前も扱わない（`world.py` の役目）。
筋（誰がどの供述で嘘をつき、どの話がそれを崩すか）は `plot.py` が組み、
入口（`city_case`）が NPC の id・施設・文を載せてここへ渡す。

##### 遊びの流れ

1. 容疑者と話すと供述3本が控えに入る（`hear`）
2. 供述に出た施設の主や、品の出どころの店の主と話すと、話が手に入る（`offered_by` / `obtain`）
3. 話を供述に突きつける（`present`）。食い違っていれば供述が崩れ、言い直しから次の話が出ることがある
4. 3本崩れた者は自白する。2本崩した時点で告発もできる（`judge`）

##### 画面に出さないもの

供述が嘘かどうか（`lie`）と、どの話がどの供述を崩すか（`breaks`）は控えにだけ持つ。
見比べて食い違いに気づくのは遊ぶ側で、ここを画面に出すと突きつける先を選ぶ意味が無くなる。

##### なぜ状態を自分で持つのか

エンジンのフラグ（`flag_set`）は施設ローカルで、町を回る話には足りない（GAME.md §2.21.3）。
加えて施設の `config` に書かれてセーブに残る。
だから状態は `state/` に持つ。出し入れはローダの `state.WorldStore`（`state/city_case/<世界>×<主人公>.json`）。
"""

#: 控えの形の版。供述を崩す形になる前の控え（特徴の照合で絞る形）にはこの項目が無い。
FORM = 4

NONE = "none"
INVESTIGATING = "investigating"
CLOSED = "closed"

SLOTS = ("place", "tie", "means")

#: 告発の判定。
SOLVED = "solved"       # 2本以上崩した相手を告発し、それが犯人だった
MISTAKEN = "mistaken"   # 2本以上崩した相手を告発したが、犯人ではなかった
THIN = "thin"           # 崩した供述が足りない。決着しない

#: 決着のしかた。
CONFESSED = "confessed"     # 3本崩して自白させた
ACCUSED = "accused"         # ギルドで告発した
ABANDONED = "abandoned"     # 調べを打ち切った

#: 告発に要る、崩した供述の本数。
ACCUSE_AT = 2
#: 自白する本数。犯人だけが届く。
CONFESS_AT = 3

#: 警戒がここまで溜まると口を閉ざす。
ALARM_LIMIT = 5
#: 口を閉ざしている日数。
SILENT_DAYS = 2
#: 1日の刻の数。話を聞く・問い詰めるたびに1刻過ぎ、使い切ると日が替わる。
TICKS_PER_DAY = 4


def empty():
    return {"stage": NONE}


def build(world_name, area_id, culprit, suspects, cards, reward, incident=None, item="", shop=None,
          day=None, deadline_days=0):
    """事件を1件組む。答えは最初に決めきる。

    `suspects` は `{"id", "spot", "fields", "tell", "statements": [{"slot", "text", "lie", "retort", "venue"}]}` の並び。
    `spot` は置いた施設の id、`fields` は人物の初期値。世界を読み直した後に同じ施設へ立て直すために控える。
    `cards` は `{"id", "kind", "text", "source", "owner", "venue", "breaks": [[npc_id, slot]], "giver"}` の並び。
    `owner` はその話を語る施設の主の id（言い直しから出る話は None）、`giver` は言い直しの元の `[npc_id, slot]`。
    """
    return {
        "form": FORM,
        "stage": INVESTIGATING,
        "world": world_name,
        "area": str(area_id),
        "culprit": str(culprit),
        "suspects": [{"id": str(s["id"]), "spot": str(s.get("spot") or ""),
                      "fields": dict(s.get("fields") or {}), "tell": s.get("tell", ""), "heard": False,
                      "alarm": 0, "silent_until": None, "miss": s.get("miss", ""),
                      "confession": s.get("confession", ""),
                      "statements": [dict(st, broken=False) for st in s.get("statements", [])]}
                     for s in suspects],
        "cards": [dict(card, have=False) for card in cards],
        "reward": int(reward),
        "incident": dict(incident) if incident else None,
        "item": item,
        "shop": dict(shop) if shop else None,
        "opened": day,
        "deadline": (day + int(deadline_days)) if (day is not None and deadline_days) else None,
        "strikes": 0,
        "misses": 0,
        "thin": 0,
        "accused": None,
        "verdict": None,
        "ending": None,
        "solved": None,
    }


def is_active(case):
    return bool(case) and case.get("stage") == INVESTIGATING and case.get("form") == FORM


def is_stale(case):
    """進行中だが、いまの形ではない控えか（前の版が組んだ事件）。"""
    return bool(case) and case.get("stage") == INVESTIGATING and case.get("form") != FORM


def belongs_to(case, world_name):
    return bool(case) and case.get("world") == world_name


def suspect_ids(case):
    return [str(s.get("id")) for s in case.get("suspects", [])]


def suspect_by_id(case, npc_id):
    for suspect in case.get("suspects", []):
        if str(suspect.get("id")) == str(npc_id):
            return suspect
    return None


def statement(case, npc_id, slot):
    for entry in (suspect_by_id(case, npc_id) or {}).get("statements", []):
        if entry.get("slot") == slot:
            return entry
    return None


def card_by_id(case, card_id):
    for card in case.get("cards", []):
        if card.get("id") == card_id:
            return card
    return None


def held(case):
    """手持ちの話。手に入れた順。"""
    return sorted((c for c in case.get("cards", []) if c.get("have")), key=lambda c: c.get("order", 0))


def heard(case):
    return [s for s in case.get("suspects", []) if s.get("heard")]


def hear(case, npc_id):
    """容疑者の供述を聞いた。戻り値は変化の有無。"""
    suspect = suspect_by_id(case, npc_id)
    if suspect is None or suspect.get("heard"):
        return False
    suspect["heard"] = True
    return True


def named_venues(case):
    """聞いた供述に出てきた施設。裏を取りに行ける先。"""
    return {entry.get("venue") for suspect in heard(case)
            for entry in suspect.get("statements", []) if entry.get("venue")}


def offered_by(case, owner_id):
    """その人物から、いま手に入る話。

    施設の様子の話は、その施設を挙げた供述を1本でも聞いてから。
    聞く前に手に入ると、施設の主を端から回るだけで話が揃い、どの供述を追うかを選ぶ意味が無くなる。
    品を渡した相手の話は、依頼を受けた時点で品が分かっているので、いつでも手に入る。
    """
    named = named_venues(case)
    out = []
    for card in case.get("cards", []):
        if card.get("have") or card.get("owner") is None or str(card.get("owner")) != str(owner_id):
            continue
        if card.get("kind") == "venue" and card.get("venue") not in named:
            continue
        out.append(card)
    return out


def waiting_owners(case):
    """まだ話を聞いていない施設の主の id。行き先の案内に使う（いま聞ける相手だけ）。"""
    out = []
    for card in case.get("cards", []):
        owner = card.get("owner")
        if owner is not None and not card.get("have") and card in offered_by(case, owner) \
                and str(owner) not in out:
            out.append(str(owner))
    return out


def obtain(case, card_id):
    """話を手に入れる。戻り値は変化の有無。"""
    card = card_by_id(case, card_id)
    if card is None or card.get("have"):
        return False
    card["have"] = True
    card["order"] = 1 + max([c.get("order", 0) for c in case.get("cards", [])] or [0])
    return True


def broken(case, npc_id):
    """その人物の、崩れた供述。"""
    return [entry for entry in (suspect_by_id(case, npc_id) or {}).get("statements", [])
            if entry.get("broken")]


def broken_count(case, npc_id):
    return len(broken(case, npc_id))


def is_silent(case, npc_id, day):
    """警戒して口を閉ざしているか。日付が分からないときは閉ざしていない扱い。"""
    until = (suspect_by_id(case, npc_id) or {}).get("silent_until")
    return until is not None and day is not None and day < until


def can_confront(case, npc_id, day=None):
    suspect = suspect_by_id(case, npc_id)
    return bool(suspect) and bool(suspect.get("heard")) and not is_silent(case, npc_id, day)


def present(case, card_id, npc_id, slot, day=None):
    """話を供述に突きつける。

    戻り値は `{"result", "retort", "gained", "confessed", "silenced"}`。
    `result` は `"broken"`（崩れた）・`"miss"`（食い違っていない）・`"void"`（突きつけられない）。
    `gained` は言い直しから出た話（無ければ None）。

    的外れは警戒を1つ上げる。`ALARM_LIMIT` まで溜まると `SILENT_DAYS` 日のあいだ口を閉ざす。
    総当たりで札を当てて回ると、相手が黙って日数だけが進む。
    """
    out = {"result": "void", "retort": "", "gained": None, "confessed": False, "silenced": False}
    suspect = suspect_by_id(case, npc_id)
    entry = statement(case, npc_id, slot)
    card = card_by_id(case, card_id)
    if suspect is None or entry is None or card is None or not card.get("have") \
            or not suspect.get("heard") or entry.get("broken") or is_silent(case, npc_id, day):
        return out
    if [str(npc_id), slot] not in [[str(who), kind] for who, kind in card.get("breaks", [])]:
        out["result"] = "miss"
        out["retort"] = suspect.get("miss", "")
        case["misses"] = int(case.get("misses", 0) or 0) + 1
        suspect["alarm"] = int(suspect.get("alarm", 0) or 0) + 1
        if suspect["alarm"] >= ALARM_LIMIT:
            suspect["alarm"] = 0
            out["silenced"] = True
            if day is not None:
                suspect["silent_until"] = day + SILENT_DAYS
        return out
    entry["broken"] = True
    entry["broken_by"] = card_id
    out["result"] = "broken"
    out["retort"] = entry.get("retort", "")
    for other in case.get("cards", []):
        if other.get("giver") == [str(npc_id), slot] and obtain(case, other["id"]):
            out["gained"] = other
    if broken_count(case, npc_id) >= CONFESS_AT:
        out["confessed"] = True
        out["retort"] = suspect.get("confession") or out["retort"]
    return out


def judge(case, accused):
    """告発の判定。`SOLVED` / `MISTAKEN` / `THIN` のどれか。

    見るのは、名指しした相手の崩れた供述の本数だけ。
    2本に届かなければ、相手が誰でも `THIN`。本数は手帳に出ているので、この結果は何も教えない。
    2本崩れるのは犯人と濃い容疑者だけなので、2本での告発は外れうる。3本崩せば必ず犯人。
    """
    if broken_count(case, accused) < ACCUSE_AT:
        return THIN
    return SOLVED if str(accused) == str(case.get("culprit")) else MISTAKEN


def note_thin(case):
    case["thin"] = int(case.get("thin", 0) or 0) + 1
    return case["thin"]


def thin_count(case):
    return int(case.get("thin", 0) or 0)


def close(case, accused, verdict, ending=ACCUSED):
    """決着。一度きり。戻り値は当てたかどうか。"""
    case["accused"] = None if accused is None else str(accused)
    case["verdict"] = verdict
    case["ending"] = ending
    case["stage"] = CLOSED
    case["solved"] = verdict == SOLVED
    return case["solved"]


def spend(case, ticks=1):
    """調べに刻を使う。使い切った分は、まだ送っていない日数（`days_due`）に積む。戻り値はその日数。

    暦を進めるのは入口（施設の画面の塗り直しの中で進める）。
    """
    used = int(case.get("ticks", 0) or 0) + int(ticks)
    case["days_due"] = int(case.get("days_due", 0) or 0) + used // TICKS_PER_DAY
    case["ticks"] = used % TICKS_PER_DAY
    return case["days_due"]


def ticks_left(case):
    """今日の残りの刻。"""
    return TICKS_PER_DAY - int(case.get("ticks", 0) or 0)


def take_days_due(case):
    """まだ送っていない日数を取り出して 0 に戻す。"""
    due = int(case.get("days_due", 0) or 0)
    case["days_due"] = 0
    return due


def days_left(case, day):
    """次の事件までの日数。期限が無い・日付が分からないときは None。まだ送っていない日数は引いておく。"""
    if case.get("deadline") is None or day is None:
        return None
    return case["deadline"] - day - int(case.get("days_due", 0) or 0)


def strike_due(case, day):
    return is_active(case) and case.get("deadline") is not None and day is not None \
        and day >= case["deadline"]


def strike(case, day, deadline_days):
    """犯人がもう一度動いた。回数を数えて次の期限を置く。戻り値は通算の回数。"""
    case["strikes"] = int(case.get("strikes", 0) or 0) + 1
    case["deadline"] = day + int(deadline_days) if deadline_days else None
    return case["strikes"]


def progress(case):
    """進み具合の数。`{"heard", "suspects", "held", "broken", "lies"}`。`lies` は画面に出さない。"""
    statements = [entry for s in case.get("suspects", []) for entry in s.get("statements", [])]
    return {"heard": len(heard(case)), "suspects": len(case.get("suspects", [])),
            "held": len(held(case)), "broken": sum(1 for e in statements if e.get("broken")),
            "lies": sum(1 for e in statements if e.get("lie"))}
