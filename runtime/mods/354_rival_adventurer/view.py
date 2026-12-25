# -*- coding: utf-8 -*-
"""ライバルとの勝負の画面に出す中身を組む（Kivy もゲームも読まない）。描くのは `window.py`。

文の組み立てと訳は `window.py` の側で行い、ここは台帳から数と名前を取り出すだけ。
"""
from . import contest as contests
from . import rivalry

#: 画面の形。勝負を持ちかけられている・競っている・どちらでもない。
OFFER, ON, IDLE = "offer", "on", "idle"


def _lane(titles, goal, current=None):
    """1人ぶんの枠 `[(題名, 印)]`。印は "done"（片付けた）/ "now"（挑んでいる）/ ""（空き）。"""
    cells = [(title or "", "done") for title in titles][:goal]
    if current and len(cells) < goal:
        cells.append((current, "now"))
    return cells + [("", "")] * (goal - len(cells))


def _past_row(row, day):
    titles = row.get("player") if row.get("result") == contests.WIN else row.get("rival")
    titles = [title for title in titles or [] if title]
    when = row.get("day")
    return {"result": row.get("result"), "me": len(row.get("player") or []), "him": len(row.get("rival") or []),
            "title": titles[0] if titles else "", "more": max(0, len(titles) - 1), "line": row.get("line") or "",
            "item": row.get("item") or "", "gold": row.get("gold") or 0,
            "ago": max(0, day - when) if isinstance(when, int) and day is not None else None}


def build(bucket, day, *, name, level, player, player_level, portrait=None, percent=None, can_ask=False,
          can_board=False, home="", quest_area="", npc_id="", people=(), other="", rule=None):
    """画面の中身。`percent` は挑んでいる依頼を片付ける見込み（%）、`home` はライバルの居る街の名前、
    `quest_area` は挑んでいる依頼が主人公の居ない街の掲示板のものなら、その街の名前、
    `people` はライバル全員の `{"id", "name", "portrait", "home", "running"}`、
    `other` はほかのライバルと勝負をしている最中なら、その人の名前、`rule` は見出しに出す件数（省けばこの画面の勝負の件数）。
    """
    running = contests.running(bucket)
    offered = contests.offered(bucket)
    told = offered if offered is not None and offered.get("told") else None
    now = running or told
    past = contests.past(bucket)
    model = {"state": ON if running else OFFER if told else IDLE, "name": name, "level": level, "player": player,
             "player_level": player_level, "portrait": portrait, "stance": rivalry.stance_of(bucket),
             "record": dict(contests.record_of(bucket)), "past": [_past_row(row, day) for row in past],
             "line": "", "current": None, "stake": None, "days": None, "lanes": None, "goal": None,
             "wait": None, "target": None, "away": None, "away_failed": False, "last": None, "can_ask": False,
             "can_board": bool(can_board), "home": home or "", "pending": False,
             "id": str(npc_id), "people": list(people), "other": other or "", "rule": rule}
    if now is not None:
        current = now.get("current") or None
        model.update(goal=now["goal"], line=now.get("line") or "", stake=dict(now["stake"]), last=now.get("last"),
                     lanes={"player": _lane([row.get("title") for row in now["player"]], now["goal"]),
                            "rival": _lane([row.get("title") for row in now["rival"]], now["goal"],
                                           (current or {}).get("title"))})
        if running:
            start = running.get("start_day")
            model["days"] = max(0, day - start) if isinstance(start, int) and day is not None else None
            if current:
                model["current"] = {"title": current.get("title"), "difficulty": current.get("difficulty"),
                                    "percent": percent, "listed": current.get("quest") is not None,
                                    "area": quest_area if current.get("quest") is not None else ""}
        model["rule"] = model["rule"] or model["goal"]
        return model
    # 勝負をしていない間は、前回の結果と、いま狙っている依頼を出す
    decided = next((row for row in past if row.get("result") in (contests.WIN, contests.LOSS, contests.QUIT)), None)
    if decided is not None:
        model["goal"] = decided.get("goal") or 1
        model["lanes"] = {"player": _lane(decided.get("player") or [], model["goal"]),
                          "rival": _lane(decided.get("rival") or [], model["goal"])}
        model["result"] = decided.get("result")
        model["line"] = decided.get("line") or ""
    after = bucket.get("next_contest_day")
    if isinstance(after, int) and day is not None and day < after:
        model["wait"] = after - day
    target = bucket.get("target")
    if isinstance(target, dict):
        model["target"] = {"title": target.get("title"), "days": rivalry.days_left(target, day)}
    elif rivalry.is_away(bucket, day):
        model["away"] = int(bucket["away_until"]) - int(day)
        model["away_failed"] = rivalry.resting_failure(bucket, day) is not None
    # 勝負は全員で1つなので、ほかの人との勝負の途中と、前の決着から間が空くまでは、用意した話を持ちかけない
    model["pending"] = offered is not None and not model["other"] and not model["wait"]
    model["can_ask"] = bool(can_ask and model["pending"])
    model["rule"] = model["rule"] or model["goal"]
    return model
