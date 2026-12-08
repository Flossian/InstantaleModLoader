# -*- coding: utf-8 -*-
"""事件簿: 決着した事件の記録と、ギルドの信用。ゲームのことを知らない。

記録は周回（世界×主人公）ごとに1ファイル（`<世界>×<主人公>.record.json`）で、
`{"cases": [1件ごとの記録], "trust": 点}` の形。
事件の控え（`case`）は決着のたびに空へ戻すので、後から見返すぶんはここへ写す。

信用は決着のしかたで上下し、段が上がると報酬に倍率が掛かる。
外した事件は、日数が経ってから真相が漏れる（`revealed`）。
"""

from instantale_modloader import i18n

from . import case as case_mod

#: 信用の段。`(下限の点, 呼び方, 報酬の倍率)`。下から順。
#: 呼び方は原文のまま持ち（ログにも原文）、画面に出す所で `t()` を通す（TECH.md §5.17）。
RANKS = ((0, i18n.mark("よそ者"), 1.0), (3, i18n.mark("顔なじみ"), 1.1), (7, i18n.mark("頼れる"), 1.2),
         (12, i18n.mark("腕利き"), 1.35), (18, i18n.mark("懐刀"), 1.5))

#: 決着ごとの信用の上下。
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
             "reveal_on": None if verdict == case_mod.SOLVED or day is None else day + REVEAL_DAYS}
    book.setdefault("cases", []).append(entry)
    del book["cases"][:-KEEP]
    book["trust"] = max(0, trust_of(book) + change)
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
