# -*- coding: utf-8 -*-
"""ライバルとの勝負の台帳と判定。ゲームには触らない（`tools/tests/test_wip_rival_adventurer.py` が直に呼ぶ）。

勝負は「依頼を先に `goal` 件片付けた方の勝ち」。台帳（`rivalry.py`）の `contest` に1つだけ持つ:

    {"state": OFFER か ON,
     "goal":  件数,
     "area":  持ちかけた土地の id,
     "offer_day", "start_day": 日,
     "ready": 真偽,      賭けの品を決め終えた（LLM の答えを待つ間は偽）
     "told":  真偽,      ライバルが持ちかけ終えた（偽の間は画面に出さない）
     "stake": {"gold": 額, "item": {"name", "description", "item_type", "item_sub_type",
                                     "item_appearance", "rarity", "value"} か None},
     "player": [{"quest", "title", "day"}],   主人公が片付けた依頼（古い順）
     "rival":  [{"quest", "title", "day"}],   ライバルが片付けた依頼（古い順）
     "current": {"quest", "title", "difficulty", "area"} か None,  ライバルが挑んでいる依頼
     "days":  前に挑んでから過ぎた日数（宿泊のほか）,
     "last":  {"kind", "title", "day"} か None,   直前の出来事
     "line":  ライバルの一言}

終わった勝負は `contests`（新しい順）へ移し、勝ち負けの数は `record` に足す。

ライバルは、主人公が依頼を1件片付けるか、日を過ごす（宿泊・街の移動など）たびに1回挑む。
先に勝ち負けを見てから挑むので、日を過ごさずに片付け続ければ主人公が先に着く。
"""
from . import rivalry

#: 勝負の段階。
OFFER, ON = "offer", "on"
#: 勝負の終わり方（`contests` の `result`）。
WIN, LOSS, DECLINED, QUIT, VOID = "win", "loss", "declined", "quit", "void"
RESULTS = (WIN, LOSS, DECLINED, QUIT, VOID)
#: 直前の出来事（`last` の `kind`）。一言を頼むときの場面にもなる。
STARTED, CLEARED, FAILED, SCORED, BLOCKED = "started", "cleared", "failed", "scored", "blocked"

CONTEST_KEYS = ("state", "goal", "area", "offer_day", "start_day", "ready", "told", "stake", "player", "rival",
                "current", "days", "last", "line")
RESULT_KEYS = ("result", "day", "area", "goal", "player", "rival", "gold", "item", "line")
RECORD_KEYS = (WIN, LOSS)
HISTORY_LIMIT = 20


def new_contest(goal, area, day, gold):
    """持ちかける前の勝負。賭けの品が決まったら `ready` を立てる。"""
    return {"state": OFFER, "goal": max(1, int(goal)), "area": str(area), "offer_day": day, "start_day": None,
            "ready": False, "told": False, "stake": {"gold": max(0, int(gold)), "item": None},
            "player": [], "rival": [], "current": None, "days": 0, "last": None, "line": ""}


def order_contest(value):
    """書く直前に鍵の並びを固定し、欠けた鍵を埋める。読めない形は None。"""
    if not isinstance(value, dict) or value.get("state") not in (OFFER, ON):
        return None
    fresh = new_contest(value.get("goal") or 1, value.get("area") or "", value.get("offer_day"), 0)
    out = {key: value.get(key, fresh[key]) for key in CONTEST_KEYS}
    for key in ("player", "rival"):
        out[key] = [row for row in out[key] if isinstance(row, dict)] if isinstance(out[key], list) else []
    if not isinstance(out["stake"], dict):
        out["stake"] = fresh["stake"]
    return out


def order_contests(value):
    return [{key: row.get(key) for key in RESULT_KEYS} for row in value
            if isinstance(row, dict) and row.get("result") in RESULTS] if isinstance(value, list) else []


def order_record(value):
    value = value if isinstance(value, dict) else {}
    return {key: _int(value.get(key), 0) for key in RECORD_KEYS}


def of(bucket):
    """いまの勝負（持ちかけの準備中も含む）。無ければ None。"""
    value = bucket.get("contest") if isinstance(bucket, dict) else None
    return value if isinstance(value, dict) else None


def running(bucket):
    """競っている最中の勝負。無ければ None。"""
    value = of(bucket)
    return value if value is not None and value.get("state") == ON else None


def offered(bucket):
    """受けるかどうかを決められる勝負（賭けが決まっている）。無ければ None。"""
    value = of(bucket)
    return value if value is not None and value.get("state") == OFFER and value.get("ready") else None


def past(bucket):
    value = bucket.get("contests") if isinstance(bucket, dict) else None
    return value if isinstance(value, list) else []


def record_of(bucket):
    record = order_record(bucket.get("record"))
    bucket["record"] = record
    return record


def may_offer(bucket, day):
    """次の勝負を用意してよいか（勝負の途中・間を置いている間は用意しない）。"""
    if day is None or of(bucket) is not None:
        return False
    after = bucket.get("next_contest_day")
    return not isinstance(after, int) or int(day) >= after


def score(contest):
    """`(主人公の件数, ライバルの件数)`。"""
    return len(contest["player"]), len(contest["rival"])


def chance(percent, low, high):
    """勝負の間の見込み（0..1）。普段の成功率を `low`〜`high`% に収める（逆さに入れられても均す）。

    普段の上限は 95% で、格下の依頼ばかりの街では休むたびに必ず1件進まれる。
    """
    low, high = sorted((max(0, min(100, int(low))), max(0, min(100, int(high)))))
    return max(low, min(high, percent)) / 100.0


def start(contest, day):
    contest.update(state=ON, told=True, start_day=day, days=0, last={"kind": STARTED, "title": "", "day": day})


def player_cleared(contest, quest_id, title, day):
    """主人公が依頼を1件片付けた。返すのは WIN（先に着いた）/ BLOCKED（ライバルの挑んでいた依頼だった）/ CLEARED。"""
    contest["player"].append({"quest": str(quest_id) if quest_id is not None else None, "title": title, "day": day})
    if len(contest["player"]) >= contest["goal"]:
        return WIN
    current = contest.get("current")
    if quest_id is not None and isinstance(current, dict) and str(current.get("quest")) == str(quest_id):
        contest["current"] = None
        contest["last"] = {"kind": BLOCKED, "title": title, "day": day}
        return BLOCKED
    return CLEARED


def attempt(contest, won, day):
    """ライバルが挑んでいる依頼の成否を入れる。返すのは LOSS（先に着かれた）/ SCORED / FAILED。挑んだ依頼も返す。"""
    current = contest.get("current") or {}
    row = {"quest": current.get("quest"), "title": current.get("title") or "", "day": day}
    contest["current"] = None
    contest["days"] = 0
    if not won:
        contest["last"] = {"kind": FAILED, "title": row["title"], "day": day}
        return FAILED, current
    contest["rival"].append(row)
    contest["last"] = {"kind": SCORED, "title": row["title"], "day": day}
    return (LOSS if len(contest["rival"]) >= contest["goal"] else SCORED), current


def pass_days(contest, moved, every):
    """宿泊のほかで日が過ぎた。`every` 日ぶん溜まったら、挑む番が来たとして True（一度に何日過ぎても1回）。"""
    contest["days"] = max(0, _int(contest.get("days"), 0)) + max(0, int(moved or 0))
    if contest["days"] < max(1, int(every)):
        return False
    contest["days"] = 0
    return True


def finish(bucket, result, day, gap, *, gold=0, item=""):
    """勝負を終えて記録へ移す。移した行を返す。`gap` は次の勝負までの日数。"""
    contest = of(bucket)
    row = {"result": result, "day": day, "area": contest.get("area"), "goal": contest.get("goal"),
           "player": [entry.get("title") for entry in contest["player"]],
           "rival": [entry.get("title") for entry in contest["rival"]],
           "gold": int(gold or 0), "item": item or "", "line": ""}
    record = record_of(bucket)
    if result == WIN:
        record[WIN] += 1
    elif result in (LOSS, QUIT):
        record[LOSS] += 1
    bucket["contests"] = [row] + past(bucket)[:HISTORY_LIMIT - 1]
    bucket["contest"] = None
    bucket["next_contest_day"] = int(day) + max(0, int(gap)) if day is not None else None
    return row


def rumors_in(bucket, area_id, day, within):
    """その土地で決着した勝負のうち `within` 日以内のいちばん新しい1件 `(行, 何日前か)`。無ければ None。"""
    if day is None or int(within) <= 0:
        return None
    for row in past(bucket):
        when = _int(row.get("day"), None)
        if row.get("result") in (WIN, LOSS, QUIT) and when is not None and str(row.get("area")) == str(area_id) \
                and 0 <= int(day) - when <= int(within):
            return row, int(day) - when
    return None


def rewind_all(bucket, day):
    """全員ぶんの `rewind`（外した人も）。何か変えたら True。"""
    changed = False
    for npc_id in rivalry.ids(bucket) or [None]:
        with rivalry.focused(bucket, npc_id):
            changed = rewind(bucket, day) or changed
    for row in rivalry.former_of(bucket).values():
        held = len(past(row))
        changed = rewind(row, day) or changed
        if len(past(row)) < held:
            bucket["next_contest_day"] = None       # 忘れた勝負が決めた間。全員で共通なので、台帳の方を消す
    return changed


def anyone_running(bucket):
    """いま勝負をしている人の控え。居なければ None（勝負は全員で1つ）。"""
    return next((row for row in rivalry.everyone(bucket) if running(row) is not None), None)


def may_talk(bucket, day):
    """勝負の話をしてよいか（誰とも勝負をしていなくて、前の決着から間が空いている）。"""
    after = bucket.get("next_contest_day")
    return anyone_running(bucket) is None and (not isinstance(after, int) or day is None or int(day) >= after)


def shelve_others(bucket):
    """ほかの人の持ちかけた話を、まだ聞いていない形に戻す（受けたか断った後は、間を空けてから持ちかけ直す）。"""
    mine = of(bucket)
    for row in rivalry.everyone(bucket):
        value = of(row)
        if value is not None and value is not mine and value.get("state") == OFFER:
            value["told"] = False


def rewind(bucket, day):
    """セーブの日付より後の勝負の出来事を忘れる。何か変えたら True。

    始める前の日付のセーブなら勝負ごと忘れる（次の機会にまた持ちかける）。渡した金や品は扱わない。
    """
    if day is None:
        return False
    changed = False
    contest = of(bucket)
    if contest is not None:
        begun = contest.get("start_day") if contest.get("state") == ON else contest.get("offer_day")
        if _int(begun, 0) > day:
            bucket["contest"] = None
            changed = True
        else:
            for key in ("player", "rival"):
                kept = [row for row in contest[key] if _int(row.get("day"), 0) <= day]
                changed = changed or len(kept) != len(contest[key])
                contest[key] = kept
    record = record_of(bucket)
    kept = []
    for row in past(bucket):
        if _int(row.get("day"), 0) <= day:
            kept.append(row)
            continue
        name = WIN if row.get("result") == WIN else LOSS if row.get("result") in (LOSS, QUIT) else None
        if name:
            record[name] = max(0, record[name] - 1)
        bucket["next_contest_day"] = None
        changed = True
    bucket["contests"] = kept
    return changed


def tidy_item(raw, value, item_types, rarities, name_limit):
    """LLM が書いた賭けの品を控えの形にする。名前が無ければ None（品の代わりに金を賭ける）。

    種類が語彙から外れたら武器の先頭、細分が外れたらその種類の先頭、珍しさは `rarities` の先頭に寄せる。
    """
    if not isinstance(raw, dict):
        return None
    name = " ".join(str(raw.get("item_name") or "").split()).strip("「」『』\"")
    if not name or len(name) > int(name_limit):
        return None
    kind = str(raw.get("item_type") or "")
    if kind not in item_types:
        kind = "weapon"
    sub = str(raw.get("item_sub_type") or "")
    if sub not in item_types[kind]:
        sub = item_types[kind][0]
    rarity = str(raw.get("rarity") or "")
    return {"name": name, "description": str(raw.get("description") or "").strip(), "item_type": kind,
            "item_sub_type": sub, "item_appearance": str(raw.get("item_appearance") or "").strip() or name,
            "rarity": rarity if rarity in rarities else rarities[0], "value": max(1, int(value))}


def maker_args(item):
    """控えの品を、ゲームの `generate_item_from_item_data` の引数の並びにする（最後の受け取り手は呼ぶ側が足す）。"""
    return (item["name"], item["description"], item["item_type"], item["item_sub_type"], int(item["value"]),
            item["item_appearance"], item["rarity"])


def _int(value, fallback):
    return value if isinstance(value, int) and not isinstance(value, bool) else fallback
