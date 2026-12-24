# -*- coding: utf-8 -*-
"""事件の控え: 供述・手持ちの話・崩した嘘・覚え書き・名指し。ゲームのことを何も知らない。

ここが持つのは「いま何を聞き、何を崩したか」だけ。
施設の引き当ても NPC の名前も扱わない（`world.py` の役目）。
筋（誰がどの供述で嘘をつき、どの話がそれを崩すか）は `plot.py` が組み、
入口（`city_case`）が NPC の id・施設・文を載せてここへ渡す。

##### 遊びの流れ

1. 容疑者と話すと供述3本が控えに入る（`hear`）
2. 供述に出た施設の主や、品の出どころの店の主と話すと、話が手に入る（`offered_by` / `obtain`）
3. 話を供述に突きつける（`present`）。食い違っていれば供述が崩れ、言い直しから次の話が出ることがある
4. ギルドに全員を集めて名指しする（`judge`）。機会・動機・品の3つの枠に話を置き、2つ以上で名指しできる。一度きり

問い詰めの途中では決着しない。3本とも崩れても、犯人だとは誰も言わない。

##### 画面に出さないもの

供述が嘘かどうか（`lie`）、どの話がどの供述を崩すか（`breaks`）、本当の居場所（`real`）は控えにだけ持つ。
見比べて食い違いに気づくのは遊ぶ側で、ここを画面に出すと突きつける先を選ぶ意味が無くなる。
居場所が在ったかどうかの考えは、遊ぶ側が覚え書き（`marks`）に自分で付ける。当たっているかは出さない。

##### なぜ状態を自分で持つのか

エンジンのフラグ（`flag_set`）は施設ローカルで、町を回る話には足りない（GAME.md §2.21.3）。
加えて施設の `config` に書かれてセーブに残る。
だから状態は `state/` に持つ。出し入れはローダの `state.WorldStore`（`state/city_case/<世界>×<主人公>.json`）。
"""

#: 控えの形の版。供述を崩す形になる前の控え（特徴の照合で絞る形）にはこの項目が無い。
FORM = 5

NONE = "none"
INVESTIGATING = "investigating"
CLOSED = "closed"

SLOTS = ("place", "tie", "means")

#: 名指しの判定。
SOLVED = "solved"       # 犯人を名指しし、置いた話のうち2つ以上が合っていた
MISTAKEN = "mistaken"   # 相手が違ったか、合っている話が2つに届かなかった
THIN = "thin"           # 置いた話が足りない。決着しない

#: 決着のしかた。
CONFESSED = "confessed"     # 名指しの3つとも合っていて、その場で認めた
ACCUSED = "accused"         # 名指しした（合っていたのは2つか、外れた）
ABANDONED = "abandoned"     # 調べを打ち切った

#: 名指しに要る、置いた話の数。合っている話もこの数が要る。
NAME_AT = 2
#: その場で認めさせる、合っている話の数。
CONFESS_AT = 3
#: 名指しの「機会」の枠に置く、相手自身の言い分の印。ほかの枠には話の id を置く。
OWN = "own"
#: 覚え書きに付ける印。押すたびに、無し・？・○・×の順に変わる。
MARKS = (None, "?", "o", "x")

#: 警戒がここまで溜まると口を閉ざす。
ALARM_LIMIT = 3
#: 口を閉ざしている日数（1 ならその日だけ）。
SILENT_DAYS = 1
#: 1日の刻の数。施設の主から話を聞く・問い詰めるたびに1刻過ぎ、使い切ると日が替わる。
TICKS_PER_DAY = 4


def empty():
    return {"stage": NONE}


def build(world_name, area_id, culprit, suspects, cards, reward, incident=None, item="", shop=None,
          day=None, deadline_days=0):
    """事件を1件組む。答えは最初に決めきる。

    `suspects` は `{"id", "spot", "fields", "tell", "statements": [{"slot", "text", "lie", "retort", "venue"}]}` の並び。
    居場所の供述は `at` / `span` / `saw` と、本当の居場所 `real` / `real_at`、言い直しで言う居場所 `back` / `back_at`
    （どちらも施設の種類と呼び方。どこにも居なければ None と空文字）も持つ。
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
        "marks": {},
        "accused": None,
        "placed": {},
        "right": [],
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
    """聞いた供述に出てきた施設。裏を取りに行ける先。崩れた供述は、言い直しで言った施設も入れる。"""
    out = set()
    for suspect in heard(case):
        for entry in suspect.get("statements", []):
            out.update(kind for kind in (entry.get("venue"), entry.get("back") if entry.get("broken") else None)
                       if kind)
    return out


def next_mark(case, npc_id):
    """覚え書きの印を1つ進める。戻り値は新しい印（無しは None）。"""
    marks = case.setdefault("marks", {})
    now = marks.get(str(npc_id))
    fresh = MARKS[(MARKS.index(now) + 1) % len(MARKS)] if now in MARKS else MARKS[1]
    if fresh is None:
        marks.pop(str(npc_id), None)
    else:
        marks[str(npc_id)] = fresh
    return fresh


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

    戻り値は `{"result", "slot", "retort", "gained", "silenced"}`。
    `result` は `"broken"`（崩れた）・`"miss"`（食い違っていない）・`"void"`（突きつけられない）。
    `gained` は言い直しから出た話（無ければ None）。

    的外れは警戒を1つ上げる。`ALARM_LIMIT` まで溜まると `SILENT_DAYS` 日のあいだ口を閉ざす。
    総当たりで札を当てて回ると、相手が黙って日数だけが進む。
    3本目が崩れても、ほかの供述が崩れたときと同じに返す（決着は名指しだけ）。
    """
    out = {"result": "void", "slot": slot, "retort": "", "gained": None, "silenced": False}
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
    return out


def proof_slot(card):
    """名指しで、その話を置ける枠（動機か品）。施設の主の人数の話は None（機会は相手自身の言い分で示す）。"""
    if card.get("kind") == "venue":
        return None
    slots = [slot for _who, slot in card.get("breaks", [])]
    return slots[0] if slots else None


def open_at_crime(case, npc_id):
    """その者の言い分を「機会」の枠に置けるか。

    事件の刻にどこかの施設に居たと言っていて、それが崩れていなければ置けない。
    崩れているか、事件の刻のことを言っていなければ置ける。裏が取れているかは見ない（それを決めるのは遊ぶ側）。
    """
    entry = statement(case, npc_id, "place")
    if entry is None or not (suspect_by_id(case, npc_id) or {}).get("heard"):
        return False
    span, crime = entry.get("span"), case.get("crime_band")
    return bool(entry.get("broken")) or not span or crime is None or not span[0] <= crime <= span[1]


def placed_well(case, accused, placed):
    """名指しの枠に置いたもののうち、置ける物だけ。`placed` は `{枠: 話の id か OWN}`。"""
    out = {}
    for slot in SLOTS:
        put = (placed or {}).get(slot)
        if slot == "place":
            if put == OWN and open_at_crime(case, accused):
                out[slot] = put
            continue
        card = card_by_id(case, put) if put else None
        if card is not None and card.get("have") and proof_slot(card) == slot:
            out[slot] = put
    return out


def right_ones(case, accused, placed):
    """置いた枠のうち、合っているもの。名指しの後にだけ見せる。"""
    if str(accused) != str(case.get("culprit")):
        return []
    out = []
    for slot, put in placed_well(case, accused, placed).items():
        if put == OWN or [str(accused), slot] in [[str(who), kind] for who, kind in card_by_id(case, put)["breaks"]]:
            out.append(slot)
    return out


def judge(case, accused, placed):
    """名指しの判定。`SOLVED` / `MISTAKEN` / `THIN` のどれか。

    置いた話が `NAME_AT` に届かなければ、相手が誰でも `THIN`。数は画面に出ているので、この結果は何も教えない。
    犯人を名指ししていても、合っている話が2つに届かなければ言い逃れられる（`MISTAKEN`）。
    """
    if len(placed_well(case, accused, placed)) < NAME_AT:
        return THIN
    return SOLVED if len(right_ones(case, accused, placed)) >= NAME_AT else MISTAKEN


def note_thin(case):
    case["thin"] = int(case.get("thin", 0) or 0) + 1
    return case["thin"]


def thin_count(case):
    return int(case.get("thin", 0) or 0)


def close(case, accused, verdict, ending=ACCUSED, placed=None):
    """決着。一度きり。戻り値は当てたかどうか。`placed` は名指しの枠に置いたもの。"""
    case["placed"] = placed_well(case, accused, placed) if accused is not None else {}
    case["right"] = right_ones(case, accused, placed) if accused is not None else []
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
