# -*- coding: utf-8 -*-
"""個人の頼みの控えと決まり。ゲームに触らない部品。遊び方は DOC.md。

控え（世界×主人公ごと）は `{"last": 最後に頼まれた日, "rows": [頼み, …], "seeds": [使ったきっかけ, …]}`。
頼みの `status` は次の順に進む。

| 値 | |
|---|---|
| `ready` | 事情は決まったが、まだ話していない |
| `asked` | 頼まれて、返事をしていない |
| `taken` | 引き受けて、依頼がある（`quest`） |
| `done` | 依頼を片付けた |
| `refused` | 断った |
"""
from instantale_modloader import frames

READY, ASKED, TAKEN, DONE, REFUSED = "ready", "asked", "taken", "done", "refused"

#: 頼みに来るまでに、話したことのある回数（ゲームの `conversation_count`）。
TALKS_NEEDED = 3
#: 控えに残す頼みの数（引き受けて片付いていない頼みは数えずに残す）。
MAX_ROWS = 30

#: 頼みのきっかけ。頼みごとに1つを抽選する（プロンプトに入る原文）。
SEEDS = ("身内や古い友人の消息", "人に預けた物、預かった物", "まだ果たしていない約束", "今の仕事に欠かせない物や人手",
         "世話になった人への恩返し", "好きな物へのこだわり", "目をかけている若い者の心配", "昔からの疑問を確かめること",
         "負けたくない相手との張り合い", "いつかやってみたかったこと")
#: 敵の種類。同じく1つを抽選する。
KINDS = ("そこに住み着いた生き物", "人", "この世界ならではの怪物")

#: LLM に書かせる欄。
FIELDS = ("reason", "request", "place", "enemy")
#: 1欄の上限の、頼んだ字数に対する倍率（暴走よけ。ふつうは届かない）。
KEEP_TIMES = 4


def new_bucket():
    return {"last": None, "rows": [], "seeds": []}


def normalize(bucket):
    """読んだ控えの形を揃える。`(控え, 直したか)`。"""
    fresh = new_bucket()
    if not isinstance(bucket, dict):
        return fresh, bool(bucket)
    last = bucket.get("last")
    fresh["last"] = last if frames.is_number(last) else None
    fresh["rows"] = [row for row in bucket.get("rows") or () if isinstance(row, dict) and row.get("npc")
                     and row.get("status") in (READY, ASKED, TAKEN, DONE, REFUSED)]
    fresh["seeds"] = [seed for seed in bucket.get("seeds") or () if seed in SEEDS]
    return fresh, fresh != bucket


def is_close(count, affinity):
    """頼みごとを打ち明けられる間柄か。何度か話していて、嫌われていないこと。"""
    return frames.is_number(count) and count >= TALKS_NEEDED and frames.is_number(affinity) and affinity >= 0


def is_due(bucket, day, interval):
    """次の頼みを用意してよい日か。"""
    last = bucket["last"]
    return frames.is_number(day) and (last is None or day - last >= interval)


def find(bucket, npc_id, *statuses):
    """その人物の、いちばん新しい頼み。`statuses` を渡せばその状態だけ。無ければ None。"""
    for row in reversed(bucket["rows"]):
        if row["npc"] == str(npc_id) and (not statuses or row["status"] in statuses):
            return row
    return None


def rows_of(bucket, *statuses):
    return [row for row in bucket["rows"] if row["status"] in statuses]


def pick(rng, choices, used):
    """使った回数のいちばん少ないものから1つ選ぶ。"""
    least = min(used.count(choice) for choice in choices)
    return rng.choice([choice for choice in choices if used.count(choice) == least])


def pick_person(rng, bucket, ids):
    """頼みに来る人物。前に頼んだことの少ない人を先にする。"""
    return pick(rng, sorted(ids), [row["npc"] for row in bucket["rows"]])


def read_answer(answer, limits):
    """LLM の答えを控えに書く形にする。欠けた欄があれば None。`limits` は `(事情の字数, ほかの欄の字数)`。"""
    if not isinstance(answer, dict):
        return None
    out = {}
    for name in FIELDS:
        value = answer.get(name)
        text = frames.short(value.strip(), (limits[0] if name == "reason" else limits[1]) * KEEP_TIMES,
                            collapse=True) if isinstance(value, str) else ""
        if not text:
            return None
        out[name] = text.rstrip("。. ")          # 差し込む文が句点を付ける（英語の答えはピリオドで終わる）
    return out


def add_ready(bucket, npc_id, name, seed, kind, answer, day):
    """用意のできた頼みを足す。話していない前の用意は捨てる。"""
    bucket["rows"] = [row for row in bucket["rows"] if row["status"] != READY]
    row = dict({"npc": str(npc_id), "name": name, "status": READY, "day": day, "seed": seed, "kind": kind}, **answer)
    bucket["rows"].append(row)
    bucket["seeds"] = (bucket["seeds"] + [seed])[-3 * len(SEEDS):]
    return row


def ask(bucket, row, day):
    """話しかけた。返事をしないままの前の頼みは、ここで消える。"""
    bucket["rows"] = [one for one in bucket["rows"] if one is row or one["status"] != ASKED]
    row["status"], row["asked"] = ASKED, day
    bucket["last"] = day
    old = [one for one in bucket["rows"] if one["status"] in (DONE, REFUSED)]
    for one in old[:max(0, len(old) - MAX_ROWS)]:
        bucket["rows"].remove(one)


def take(row, quest_id, title, area, town, day):
    """引き受けて、依頼ができた。"""
    row.update(status=TAKEN, taken=day, quest=str(quest_id), title=title, area=str(area), town=town)


def lose_quest(row):
    """依頼が世界から消えていた。頼まれたところへ戻す。"""
    row["status"] = ASKED
    for key in ("taken", "quest", "title", "area", "town"):
        row.pop(key, None)


def reopen(row):
    """片付けたはずの依頼が、まだ片付いていない。引き受けたところへ戻す。"""
    row["status"] = TAKEN
    row.pop("ended", None)


def rewind(bucket, day):
    """古いセーブを開いたとき、その日より後の出来事を無かったことにする。変えたら True。"""
    if not frames.is_number(day):
        return False

    def later(row, key):
        return frames.is_number(row.get(key)) and row[key] > day

    before = [dict(row) for row in bucket["rows"]]
    rows = []
    for row in bucket["rows"]:
        if later(row, "day"):
            continue
        if row["status"] == DONE and later(row, "ended"):
            reopen(row)
        if row["status"] == REFUSED and later(row, "refused"):
            row["status"] = ASKED
            row.pop("refused")
        if row["status"] == TAKEN and later(row, "taken"):
            lose_quest(row)
        if row["status"] == ASKED and later(row, "asked"):
            row["status"] = READY
            row.pop("asked")
        rows.append(row)
    bucket["rows"] = rows
    last = bucket["last"]
    if last is not None and last > day:
        bucket["last"] = max([row["asked"] for row in rows if frames.is_number(row.get("asked"))], default=None)
    return rows != before or bucket["last"] != last
