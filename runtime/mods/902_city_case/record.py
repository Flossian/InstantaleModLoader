# -*- coding: utf-8 -*-
"""事件簿: 決着した事件の記録と、ギルドの信用。ゲームのことを知らない。

記録は周回（世界×主人公）ごとに1ファイル（`<世界>×<主人公>.record.json`）で、
`{"cases": [1件ごとの記録], "trust": 点}` の形。
事件の控え（`case`）は決着のたびに空へ戻すので、後から見返すぶんはここへ写す。

信用は決着のしかたで上下し、段が上がると報酬に倍率が掛かる。
外した事件は、日数が経ってから真相が漏れる（`revealed`）。
あの晩の真相（`truth_of`）は決着のときに記録へ写し、漏れるまでは画面の中身に入れない（`view`）。
"""

from instantale_modloader import i18n

from . import case as case_mod

#: 信用の段。`(下限の点, 呼び方, 報酬の倍率)`。下から順。
#: 呼び方は原文のまま持ち（ログにも原文）、画面に出す所で `t()` を通す（TECH.md §5.17）。
RANKS = ((0, i18n.mark("よそ者"), 1.0), (3, i18n.mark("顔なじみ"), 1.1), (7, i18n.mark("頼れる"), 1.2),
         (12, i18n.mark("腕利き"), 1.35), (18, i18n.mark("懐刀"), 1.5))

#: 決着ごとの信用の上下（自白させた＝3つとも合っていた・名指しで当てた・外した・打ち切った）。
GAIN_CONFESSED = 3
GAIN_ACCUSED = 2
LOSS_MISTAKEN = 2
LOSS_ABANDONED = 1
#: 期限を過ぎて犯人がもう一度動くたびに、決着のときの上がり幅から引く点。
LOSS_PER_STRIKE = 1

#: 期限を1回過ぎるごとに報酬から引く割合と、その下限。
STRIKE_CUT = 0.2
REWARD_FLOOR = 0.4

#: 外した事件・打ち切った事件の真相が漏れるまでの日数。
REVEAL_DAYS = 5

#: 残す件数。
KEEP = 30


def empty():
    return {"cases": [], "trust": 0}


def trust_of(book):
    return max(0, int((book or {}).get("trust", 0) or 0))


def rank_index(points):
    found = 0
    for index, (least, _name, _rate) in enumerate(RANKS):
        if points >= least:
            found = index
    return found


def rank_of(book):
    """いまの段 `{"index", "name", "rate", "points", "next"}`。`next` は次の段までの点（最上段は None）。"""
    points = trust_of(book)
    index = rank_index(points)
    following = RANKS[index + 1][0] - points if index + 1 < len(RANKS) else None
    return {"index": index, "name": RANKS[index][1], "rate": RANKS[index][2],
            "points": points, "next": following}


def reward_for(base, book, strikes=0):
    """受け取る報酬。信用の段で増え、期限を過ぎた回数で減る。"""
    cut = max(REWARD_FLOOR, 1.0 - STRIKE_CUT * max(0, int(strikes or 0)))
    return int(round(int(base or 0) * rank_of(book)["rate"] * cut))


def trust_change(verdict, ending, strikes=0):
    if ending == case_mod.ABANDONED:
        return -LOSS_ABANDONED
    if verdict == case_mod.MISTAKEN:
        return -LOSS_MISTAKEN
    if verdict != case_mod.SOLVED:
        return 0
    gain = GAIN_CONFESSED if ending == case_mod.CONFESSED else GAIN_ACCUSED
    return max(0, gain - LOSS_PER_STRIKE * max(0, int(strikes or 0)))


def stakes(case, book):
    """名指しの結果ごとの報酬と信用。画面の表に出す。`[{"right", "reward", "trust"}]`（合った数の多い順、最後が外れ）。"""
    strikes = case.get("strikes")
    reward = reward_for(case.get("reward"), book, strikes)
    return [{"right": case_mod.CONFESS_AT, "reward": reward,
             "trust": trust_change(case_mod.SOLVED, case_mod.CONFESSED, strikes)},
            {"right": case_mod.NAME_AT, "reward": reward,
             "trust": trust_change(case_mod.SOLVED, case_mod.ACCUSED, strikes)},
            {"right": 0, "reward": 0, "trust": trust_change(case_mod.MISTAKEN, case_mod.ACCUSED)}]


#: 関わりの話（`patterns/talk.json` の `fact`）の末尾。取ると、その者の動機を述べた形になる。
MOTIVE_TAIL = "者が居る"


def truth_of(case, names):
    """あの晩の真相。決着した控えから、画面に見せる分だけを写す。刻の無い控え（検査用の小さな事件）では None。

    `people` は人物ごとの、供述の居場所（`said`）と本当の居場所（`at`。どこにも居なければ空文字）。
    `why` は偽った理由（言い直しの文）。犯人は動機になる（関わりの話から、末尾の「者が居る」を取った形）。
    `proofs` は3つの枠ごとの、犯人の供述を崩す話と、名指しで置いたか・合っていたか。
    """
    bands = list(case.get("bands") or [])
    if not bands:
        return None
    culprit = str(case.get("culprit"))
    placed, right = case.get("placed") or {}, case.get("right") or []

    def breaker(npc_id, slot):
        return next((card for card in case.get("cards", [])
                     if [npc_id, slot] in [[str(who), kind] for who, kind in card.get("breaks", [])]), {})

    people = []
    for suspect in case.get("suspects", []):
        npc_id = str(suspect.get("id"))
        entry = case_mod.statement(case, npc_id, "place") or {}
        why = breaker(npc_id, "tie").get("text", "").removesuffix(MOTIVE_TAIL) if npc_id == culprit \
            else entry.get("why", "") if entry.get("lie") else ""
        people.append({"name": names.get(npc_id, ""), "tell": suspect.get("tell", ""),
                       "culprit": npc_id == culprit, "span": list(entry.get("span") or []),
                       "said": entry.get("at", ""), "at": entry.get("real_at", ""),
                       "lie": bool(entry.get("lie")), "why": why})
    proofs = []
    for slot in case_mod.SLOTS:
        card = breaker(culprit, slot)
        proofs.append({"slot": slot, "source": card.get("source", ""), "text": card.get("text", ""),
                       "kind": card.get("kind", ""), "placed": slot in placed, "right": slot in right})
    return {"bands": bands, "crime": case.get("crime_band"), "item": case.get("item", ""),
            "people": people, "proofs": proofs}


def add(book, case, names, day=None, reward=0, town=""):
    """決着した事件を写す。`names` は容疑者の id から名前への表（決着で人物は消えるので、名前で残す）。

    戻り値は `(記録, 信用の変化)`。
    """
    verdict, ending = case.get("verdict"), case.get("ending")
    change = trust_change(verdict, ending, case.get("strikes"))
    suspects = []
    for suspect in case.get("suspects", []):
        npc_id = str(suspect.get("id"))
        suspects.append({"name": names.get(npc_id, ""), "tell": suspect.get("tell", ""),
                         "broken": case_mod.broken_count(case, npc_id),
                         "culprit": npc_id == str(case.get("culprit")),
                         "accused": npc_id == str(case.get("accused"))})
    entry = {"day": day, "town": town, "noun": (case.get("incident") or {}).get("noun", ""),
             "premise": case.get("premise") or "", "verdict": verdict, "ending": ending,
             "strikes": int(case.get("strikes", 0) or 0), "misses": int(case.get("misses", 0) or 0),
             "reward": int(reward or 0), "trust": change, "suspects": suspects,
             "days": day - case["opened"] if day is not None and case.get("opened") is not None else None,
             "truth": truth_of(case, names),
             "reveal_on": None if verdict == case_mod.SOLVED or day is None else day + REVEAL_DAYS}
    book.setdefault("cases", []).append(entry)
    del book["cases"][:-KEEP]
    before = rank_of(book)["name"]
    book["trust"] = max(0, trust_of(book) + change)
    entry["ranks"] = [before, rank_of(book)["name"]]
    return entry, change


def revealed(entry, day):
    """真相を見せてよいか。当てた事件は最初から、外した・打ち切った事件は日数が経ってから。"""
    if entry.get("verdict") == case_mod.SOLVED:
        return True
    due = entry.get("reveal_on")
    return due is not None and day is not None and day >= due


def tally(book):
    """件数の数え `{"solved", "mistaken", "abandoned"}`。"""
    out = {"solved": 0, "mistaken": 0, "abandoned": 0}
    for entry in (book or {}).get("cases", []):
        if entry.get("ending") == case_mod.ABANDONED:
            out["abandoned"] += 1
        elif entry.get("verdict") == case_mod.SOLVED:
            out["solved"] += 1
        else:
            out["mistaken"] += 1
    return out
