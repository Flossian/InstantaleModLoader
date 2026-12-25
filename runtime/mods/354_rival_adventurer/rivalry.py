# -*- coding: utf-8 -*-
"""ライバルの台帳と判定。ゲームには触らない（`tools/tests/test_rival_adventurer.py` が直に呼ぶ）。

台帳は `state\\rival_adventurer\\<世界×主人公>.json` に1つ:

    {"rival":  {"id", "name", "chosen_day", "stance", "stance_told",
                "reason", "intro", "intro_told"} か None,
     "target": {"quest", "area", "title", "set_day", "due_day", "told"} か None,
     "taken":  {依頼id: {"area", "title", "day", "told", "by"}},   by は片付けたライバルの名前
     "failure": {"quest", "area", "title", "day", "told", "until"} か None,   until はこのしくじりで休む日
     "score":  {"rival", "player", "failed"},
     "history": [{"title", "outcome", "day"}],   最近の取り合い（新しい順）
     "topics":  [{"kind", "title", "day"}],      ギルドで声をかけるときの話の種（新しい順）
     "away_until": 日 か None,     休んでいる間（しくじった・対決で負けた）
     "next_day":   日 か None,     次に狙いを付けてよい日
     "declined":   [人物の id],    設定画面で選び直した人（二度と選ばない）
     "redraw":     真偽,           次に読み込んだとき、抽選を飛ばしてすぐ選び直す
     "contest":    勝負 か None,   「先に3件」の勝負（`contest.py`）
     "contests":   [終わった勝負],  新しい順
     "record":     {"win", "loss"}, 勝負の勝ち負けの数（主人公から見て）
     "next_contest_day": 日 か None,
     "stop":       罪を重ねた主人公を止めに来る筋の控え（`reckoning.stop_of`）か None,
     "others":     [2人目からの控え],   1人ぶんの鍵（`PERSON_KEYS`）だけを持つ辞書
     "former":     {人物の id: 控え}}   外した人。指名し直すと続きから始まる

ライバルは `MAX_RIVALS` 人まで。上の平らな所に1人目を、2人目からは `others` に同じ形で置く。
1人ぶんの処理は、その人を平らな所へ出してから呼ぶ（`focused`）。`rival` の `seat` は加えた順の番号、
`called` は主人公が指名した印（どちらも無ければ、抽選で現れた1人目）。

設計の経緯は VERIFICATION.md §3.184。
"""
import contextlib

#: 台帳の鍵の並び（`state\` の差分を読めるように固定する）。
BUCKET_KEYS = ("rival", "target", "taken", "failure", "score", "history", "topics",
               "away_until", "next_day", "declined", "redraw",
               "contest", "contests", "record", "next_contest_day", "stop", "asked", "others", "former")
#: ライバル1人ぶんの鍵。残り（`taken`・`next_day`・`next_contest_day` など）は全員で共通。
PERSON_KEYS = ("rival", "target", "failure", "score", "history", "topics", "away_until",
               "contest", "contests", "record", "stop")
#: 同時に持てるライバルの数。
MAX_RIVALS = 3
SCORE_KEYS = ("rival", "player", "failed")
RIVAL_KEYS = ("id", "name", "chosen_day", "stance", "stance_told", "reason",
              "intro", "intro_told")

#: ライバルの態度の段。0 見下す / 1 一目置く / 2 認める / 3 慕う。下がらない。
STANCE_TOP = 3

#: 取り合いの結末（`history` の `outcome`）。
RIVAL_WON, PLAYER_WON, RIVAL_FAILED = "rival", "player", "failed"
#: ライバルがしくじった依頼をプレイヤーが片付けた（尻拭い）。
PLAYER_CLEANED = "cleanup"

#: 声をかけるときの話の種（`topics` の `kind`）。初対面は他より先に使う。
TOPIC_INTRO, TOPIC_TAKEN, TOPIC_LOST, TOPIC_CLEANUP = "intro", "taken", "lost", "cleanup"
#: 勝負（`contest.py`）でライバルが負けた・勝った。
TOPIC_BEATEN, TOPIC_TRIUMPH = "beaten", "triumph"
#: 主人公に指名された（指名した人の初対面）。
TOPIC_CALLED = "called"
#: 最初に顔を合わせるときの種。ほかの種より先に使い、件数の上限で落とさない。
FIRST_TOPICS = (TOPIC_INTRO, TOPIC_CALLED)


def new_bucket():
    return {"rival": None, "target": None, "taken": {}, "failure": None,
            "score": {key: 0 for key in SCORE_KEYS}, "history": [], "topics": [],
            "away_until": None, "next_day": None, "declined": [], "redraw": False,
            "contest": None, "contests": [], "record": {"win": 0, "loss": 0}, "next_contest_day": None, "stop": None,
            "asked": [], "others": [], "former": {}}


def new_person():
    """1人ぶんの空の控え。"""
    fresh = new_bucket()
    return {key: fresh[key] for key in PERSON_KEYS}


def order_bucket(bucket):
    """書く直前に並びを固定する。欠けた鍵は既定で埋める。"""
    out = _ordered(bucket, BUCKET_KEYS)
    out["others"] = [_ordered(row, PERSON_KEYS) for row in others_of(bucket)]
    former = former_of(bucket)
    out["former"] = {npc_id: _ordered(former[npc_id], PERSON_KEYS) for npc_id in sorted(former, key=_id_key)}
    return out


def _ordered(bucket, keys):
    fresh = new_bucket()
    out = {}
    for key in keys:
        value = bucket.get(key, fresh[key]) if isinstance(bucket, dict) else fresh[key]
        if key == "taken":
            value = value if isinstance(value, dict) else {}
            value = {qid: value[qid] for qid in sorted(value, key=_id_key)}
        elif key == "score":
            value = value if isinstance(value, dict) else {}
            value = {name: _int(value.get(name), 0) for name in SCORE_KEYS}
        elif key == "rival" and isinstance(value, dict):
            value = dict([(name, value.get(name)) for name in RIVAL_KEYS] +
                         [(name, value[name]) for name in value if name not in RIVAL_KEYS])
        elif key in ("history", "topics", "asked"):
            value = [row for row in value if isinstance(row, dict)] \
                if isinstance(value, list) else []
        elif key == "declined":
            value = declined_of({"declined": value})
        elif key == "redraw":
            value = bool(value)
        out[key] = value
    return out


# ---------------------------------------------------------------- 何人か居るとき
def others_of(bucket):
    """2人目からの控え。"""
    value = bucket.get("others") if isinstance(bucket, dict) else None
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict) and id_of(row)]


def former_of(bucket):
    """外した人の控え `{id: 控え}`。"""
    value = bucket.get("former") if isinstance(bucket, dict) else None
    if not isinstance(value, dict):
        return {}
    return {str(npc_id): row for npc_id, row in value.items() if isinstance(row, dict) and id_of(row)}


def id_of(row):
    """控え（台帳か1人ぶん）のライバルの id。居なければ ""。"""
    rival = row.get("rival") if isinstance(row, dict) else None
    npc_id = rival.get("id") if isinstance(rival, dict) else None
    return str(npc_id) if npc_id not in (None, "") else ""


def _seat(row):
    return _int((row.get("rival") or {}).get("seat"), 0)


def everyone(bucket):
    """ライバル全員の控え（加えた順）。平らな所に出ている人は台帳そのものを返す。

    1人ぶんの鍵だけを読み書きする処理には、そのまま渡してよい。全員で共通の鍵を使う処理は `focused` で前に出してから呼ぶ。
    """
    rows = ([bucket] if id_of(bucket) else []) + others_of(bucket)
    return sorted(rows, key=_seat)


def ids(bucket):
    """ライバル全員の id（加えた順）。"""
    return [id_of(row) for row in everyone(bucket)]


def person(bucket, npc_id):
    """その人の控え。ライバルでなければ None。"""
    return next((row for row in everyone(bucket) if id_of(row) == str(npc_id)), None)


def _bring(bucket, npc_id):
    """その人を平らな所へ出す（出ていた人は入れ替わりに `others` へ）。居なければ False。

    入れ替えは中身だけで、`others` の辞書は使い回す（`person` で取った控えが、`focused` を抜けた後も同じ人を指すように）。
    """
    if id_of(bucket) == str(npc_id):
        return True
    rows = others_of(bucket)
    for index, row in enumerate(rows):
        if id_of(row) == str(npc_id):
            fresh = new_person()
            held = {key: bucket.get(key, fresh[key]) for key in PERSON_KEYS}
            bucket.update({key: row.get(key, fresh[key]) for key in PERSON_KEYS})
            if id_of(held):
                row.update(held)
            else:
                del rows[index]
            bucket["others"] = rows
            return True
    return False


@contextlib.contextmanager
def focused(bucket, npc_id):
    """その人を平らな所へ出している間だけ、1人用の処理を呼べるようにする。ライバルなら True を渡す。

    台帳の錠を持ったまま使う。抜けるときに元の人へ戻す（途中で居なくなっていれば戻さない）。
    """
    before = id_of(bucket)
    found = bool(npc_id) and _bring(bucket, npc_id)
    try:
        yield found
    finally:
        if before:
            _bring(bucket, before)


def _vacate(bucket):
    """平らな所の人の控えを取り出して返す。残りの人が居れば、いちばん先に加えた人が前に出る。"""
    fresh = new_person()
    held = {key: bucket.get(key, fresh[key]) for key in PERSON_KEYS}
    rows = sorted(others_of(bucket), key=_seat)
    bucket.update(fresh)
    if rows:
        bucket.update(rows.pop(0))
    bucket["others"] = rows
    return held


def _mark(row):
    return _int((row.get("stop") or {}).get("mark"), 0)


def note_asked(bucket, mark, day):
    """ここまでの罪を問い終えたと控える（`[{"mark", "day"}]`。問うた人が居なくなっても残る）。"""
    asked = bucket.get("asked") if isinstance(bucket.get("asked"), list) else []
    if _int(mark, 0) > max([_int(row.get("mark"), 0) for row in asked] or [0]):
        bucket["asked"] = (asked + [{"mark": _int(mark, 0), "day": _int(day, 0)}])[-STOP_PAST:]


def asked_mark(bucket):
    """誰かが問い終えた罪の番号。罪は全員で1回だけ問う。"""
    return max([_int(row.get("mark"), 0) for row in bucket.get("asked") or []]
               + [_mark(row) for row in everyone(bucket) + list(former_of(bucket).values())] + [0])


def enter(bucket, row, day=None):
    """ライバルに1人加える。加えた順の番号を振る。もう問い終えた罪は、新しい人にも数えさせない。"""
    mark = asked_mark(bucket)
    if mark > _mark(row):
        if not isinstance(row.get("stop"), dict):
            row["stop"] = new_stop()
        keep_stop(row, day)
        row["stop"]["mark"] = mark
    rows = everyone(bucket)
    if rows:
        row["rival"]["seat"] = max(_seat(entry) for entry in rows) + 1
        bucket["others"] = others_of(bucket) + [row]
    else:
        row["rival"].pop("seat", None)
        bucket.update(row)


def add(bucket, npc_id, name, day, limit):
    """主人公が指名した人を加える。`(加えたか, 前に外した人か)`。

    前に外した人なら、態度も戦績も外したときのまま続ける。
    """
    npc_id = str(npc_id)
    if npc_id in ids(bucket) or len(ids(bucket)) >= MAX_RIVALS:
        return False, False
    former = former_of(bucket)
    row = former.pop(npc_id, None)
    back = row is not None
    if not back:
        row = new_person()
        row["rival"] = {"id": npc_id, "name": name, "chosen_day": day, "stance": 0, "stance_told": True,
                        "reason": "", "intro": "", "intro_told": False}
        push_topic(row, TOPIC_CALLED, "", day, limit)
    elif day is not None and _int(row["rival"].get("chosen_day"), 0) > day:
        # 加えた後で日付の戻ったセーブを読んでいる。先の日付のままだと、次のロードで `rewind` が消す
        row["rival"]["chosen_day"] = day
    row["rival"]["called"] = True
    bucket["former"] = former
    bucket["declined"] = [gone for gone in declined_of(bucket) if gone != npc_id]
    enter(bucket, row, day)
    return True, back


def bench(bucket, npc_id):
    """ライバルから外す。狙いと始める前の勝負は取り下げ、態度と戦績は `former` に残す。外したら True。

    抽選では二度と選ばない（`declined`）。次の勝負までの日数は、ほかの人と同じ数え方のまま残す。
    """
    npc_id = str(npc_id)
    with focused(bucket, npc_id) as here:
        if not here:
            return False
        before = _vacate(bucket)
        before["target"] = before["contest"] = None
        former = former_of(bucket)
        former[npc_id] = before
        bucket["former"] = former
        bucket["declined"] = declined_of(bucket) + ([npc_id] if npc_id not in declined_of(bucket) else [])
    return True


def new_stop():
    """対決の控え（`reckoning.stop_of`）の空の形。"""
    return {"losses": 0, "wins": 0, "mark": 0, "day": None, "promise": None, "broken": False,
            "grow_day": None, "grow_told": None, "grow": None, "past": []}


def reset_rival(bucket):
    """ライバル（平らな所の人）が居なくなった・選び直した。その人の控えを空にする。

    片付けた依頼（`taken`）は世界の中ではもう片付いているので、掲示板へ戻さない。
    ほかにライバルが居れば、その人が前に出る。居なければ、次の狙い・次の勝負までの日数も空にする。
    """
    stop = _vacate(bucket)["stop"] or {}
    note_asked(bucket, stop.get("mark"), stop.get("day"))
    if not id_of(bucket):
        bucket.update(next_day=None, next_contest_day=None, redraw=False)


def declined_of(bucket):
    """選び直した人の id（文字列・重なり無し・選び直した順）。"""
    value = bucket.get("declined") if isinstance(bucket, dict) else None
    out = []
    for npc_id in value if isinstance(value, list) else []:
        if npc_id not in (None, "") and str(npc_id) not in out:
            out.append(str(npc_id))
    return out


def decline_rival(bucket):
    """設定画面の「ライバルを選び直す」。今のライバルを二度と選ばない人に入れ、台帳を空にして選び直しの印を立てる。

    片付けた依頼は残す（`reset_rival`）。今のライバルの名前を返す（居なければ None）。
    """
    rival = bucket.get("rival")
    name = None
    declined = declined_of(bucket)
    if isinstance(rival, dict):
        name = rival.get("name")
        if rival.get("id") not in (None, "") and str(rival["id"]) not in declined:
            declined.append(str(rival["id"]))
    bucket["declined"] = declined
    reset_rival(bucket)
    bucket["redraw"] = True
    return name


def score_of(bucket):
    score = bucket.get("score")
    if not isinstance(score, dict):
        score = {key: 0 for key in SCORE_KEYS}
        bucket["score"] = score
    for key in SCORE_KEYS:
        score[key] = _int(score.get(key), 0)
    return score


def taken_of(bucket):
    taken = bucket.get("taken")
    if not isinstance(taken, dict):
        taken = {}
        bucket["taken"] = taken
    return taken


def history_of(bucket):
    history = bucket.get("history")
    if not isinstance(history, list):
        history = []
        bucket["history"] = history
    return history


def push_history(bucket, title, outcome, day, limit):
    """取り合いの結末を1件、先頭に積む。`limit` 件より古いものは落とす。"""
    history = history_of(bucket)
    history.insert(0, {"title": title, "outcome": outcome, "day": day})
    del history[max(0, int(limit)):]


def topics_of(bucket):
    topics = bucket.get("topics")
    if not isinstance(topics, list):
        topics = []
        bucket["topics"] = topics
    return topics


def push_topic(bucket, kind, title, day, limit):
    """話の種を1つ積む。同じ種類は新しい方だけ残す。`limit` 件より古いものは落とす。

    初対面（`FIRST_TOPICS`）は数に入れず、落とさない。ライバルが現れたときに1度しか積まれないので、
    ギルドへ行く前にほかの種が `limit` 件積まれると、名乗らないままになる（ほかの種は5つ、既定の `limit` は3）。
    """
    topics = [row for row in topics_of(bucket) if row.get("kind") != kind]
    topics.insert(0, {"kind": kind, "title": title, "day": day})
    kept, others = [], 0
    for row in topics:
        if row.get("kind") not in FIRST_TOPICS:
            if others >= max(0, int(limit)):
                continue
            others += 1
        kept.append(row)
    bucket["topics"] = kept


def next_topic(bucket):
    """次に使う話の種。初対面があればそれ、無ければいちばん新しいもの。無ければ None。"""
    topics = topics_of(bucket)
    for row in topics:
        if row.get("kind") in FIRST_TOPICS:
            return row
    return topics[0] if topics else None


def drop_topic(bucket, topic):
    """使った話の種を下げる。"""
    bucket["topics"] = [row for row in topics_of(bucket) if row is not topic]


def drop_contest_topics(bucket):
    """前の勝負の勝ち負けの種を下げる。

    次の勝負が始まってから話すと、いま賭けている物を前の勝負の物として語る。
    """
    bucket["topics"] = [row for row in topics_of(bucket) if row.get("kind") not in (TOPIC_BEATEN, TOPIC_TRIUMPH)]


def drop_topic_like(bucket, topic):
    """同じ中身（種類・題名・日）の種を下げる。

    会話を始めた後に下げるときは、控えを読み直しているので同じ物（`is`）とは限らない。
    """
    if not isinstance(topic, dict):
        return
    sign = (topic.get("kind"), topic.get("title"), topic.get("day"))
    bucket["topics"] = [row for row in topics_of(bucket)
                        if (row.get("kind"), row.get("title"), row.get("day")) != sign]


# ---------------------------------------------------------------- 態度
def stance_of(bucket):
    rival = bucket.get("rival")
    value = _int(rival.get("stance"), 0) if isinstance(rival, dict) else 0
    return max(0, min(STANCE_TOP, value))


def stance_from_wins(player_wins, wins_per_step):
    """先に片付けた回数から見た段。`wins_per_step` が 0 なら上げない。"""
    if wins_per_step <= 0:
        return 0
    return max(0, min(STANCE_TOP, int(player_wins) // int(wins_per_step)))


def stance_from_affinity(affinity, per_step):
    """ライバルの好感度から見た段。`per_step` が 0 か好感度が読めなければ 0。"""
    if per_step <= 0 or not isinstance(affinity, (int, float)) or isinstance(affinity, bool):
        return 0
    return max(0, min(STANCE_TOP, int(affinity) // int(per_step)))


def raise_stance(bucket, floor):
    """段を `floor` まで上げる（下げない）。上がったら新しい段、変わらなければ None。"""
    rival = bucket.get("rival")
    if not isinstance(rival, dict):
        return None
    now = stance_of(bucket)
    floor = max(0, min(STANCE_TOP, int(floor)))
    if floor <= now:
        return None
    rival["stance"] = floor
    rival["stance_told"] = False
    return floor


# ---------------------------------------------------------------- 選ぶ
def may_draw(clears, after):
    """ライバルの抽選をしてよいか（片付けた依頼が `after` 件以上）。"""
    return isinstance(clears, int) and clears >= max(0, int(after))


#: 同じ街の冒険者を先に選ぶ Lv の差の上限。これより離れた人しか居なければ、ほかの街からも選ぶ。
LOCAL_SPREAD = 10


def pick_rival(candidates, player_level, rng, local=()):
    """`[(npc_id, level)]` から、プレイヤーの Lv にいちばん近い1人の id。

    `local`（主人公の居る街の冒険者の id）に Lv の差が `LOCAL_SPREAD` までの人が居れば、その中から選ぶ。
    ライバルとはギルドで顔を合わせるので、別の街の人だとその街へ行くまで話が進まないため。
    同じ近さが並んだら乱数で選ぶ。Lv が読めない人は選ばない。候補が無ければ None。
    """
    rows = [(str(npc_id), level) for npc_id, level in candidates
            if isinstance(level, int) and not isinstance(level, bool)]
    if not rows:
        return None
    if not isinstance(player_level, int) or isinstance(player_level, bool):
        player_level = 0
    local = {str(npc_id) for npc_id in local}
    rows = [row for row in rows if row[0] in local and abs(row[1] - player_level) <= LOCAL_SPREAD] or rows
    best = min(abs(level - player_level) for _npc_id, level in rows)
    nearest = sorted((npc_id for npc_id, level in rows
                      if abs(level - player_level) == best), key=_id_key)
    return nearest[rng.randrange(len(nearest))]


#: 狙いを選ぶとき、主人公の Lv にいちばん近い依頼からこの差までを同じ近さとみなす。
NEAR_SPREAD = 5


def pick_target(quests, level, reach, rng, near=None):
    """`[(quest_id, difficulty)]` から狙う1件の id。

    手の届く依頼（難易度 <= Lv + `reach`）だけを候補にする。
    `near`（主人公の Lv）を渡すと、難易度がそれに近い依頼（いちばん近いものから `NEAR_SPREAD` まで）に絞る。
    主人公が受けたい依頼を取り合うため。絞った中から乱数で選ぶ。
    手の届く依頼が無ければ None（無理な依頼には目を付けない）。
    """
    if not isinstance(level, int) or isinstance(level, bool):
        return None
    limit = level + max(0, int(reach))
    reachable = [(str(qid), difficulty) for qid, difficulty in quests
                 if isinstance(difficulty, int) and not isinstance(difficulty, bool) and difficulty <= limit]
    if not reachable:
        return None
    if isinstance(near, int) and not isinstance(near, bool):
        best = min(abs(difficulty - near) for _qid, difficulty in reachable)
        reachable = [row for row in reachable if abs(row[1] - near) <= best + NEAR_SPREAD]
    rows = sorted((qid for qid, _difficulty in reachable), key=_id_key)
    return rows[rng.randrange(len(rows))]


def due_day(day, rng, low, high):
    """狙いの期限の日。`low`〜`high` 日後（逆さに入れられても均す）。"""
    low, high = max(1, int(low)), max(1, int(high))
    if high < low:
        low, high = high, low
    return int(day) + rng.randint(low, high)


# ---------------------------------------------------------------- 決着
def success_chance(level, difficulty, base_percent, slope_percent,
                   low_percent=10, high_percent=95):
    """ライバルが依頼を片付ける確率（0..1）。

    Lv と難易度が同じとき `base_percent`。Lv が1上回るごとに `slope_percent` ずつ上がる。
    敵の Lv は難易度 + 1 なので（GAME.md §2.10）、両者は同じ物差しで比べられる。
    """
    if not isinstance(level, int) or isinstance(level, bool):
        level = 0
    if not isinstance(difficulty, int) or isinstance(difficulty, bool):
        difficulty = level
    percent = base_percent + (level - difficulty) * slope_percent
    percent = max(low_percent, min(high_percent, percent))
    return percent / 100.0


def is_due(target, day):
    if not isinstance(target, dict) or day is None:
        return False
    return int(day) >= _int(target.get("due_day"), 0)


def days_left(target, day):
    if not isinstance(target, dict) or day is None:
        return 0
    return max(0, _int(target.get("due_day"), 0) - int(day))


def is_away(bucket, day):
    until = bucket.get("away_until")
    return isinstance(until, int) and day is not None and int(day) < until


def resting_failure(bucket, day):
    """いま休んでいる元になったしくじり。休んでいないか、対決で負けた休みなら None。"""
    failure = bucket.get("failure")
    if not is_away(bucket, day) or not isinstance(failure, dict):
        return None
    return failure if failure.get("until", bucket["away_until"]) == bucket["away_until"] else None


def may_aim(bucket, day):
    """次の狙いを付けてよいか（狙い中・休み中・間を置いている間・勝負の間は付けない）。

    狙いも勝負も全員で1つなので、ほかの人の分も見る。
    """
    if day is None or is_away(bucket, day):
        return False
    for row in everyone(bucket) or [bucket]:
        contest = row.get("contest")
        if row.get("target") or isinstance(contest, dict) and contest.get("state") == "on":
            return False        # 勝負の間は、挑む依頼を勝負の側で選ぶ
    next_day = bucket.get("next_day")
    return not isinstance(next_day, int) or int(day) >= next_day


# ---------------------------------------------------------------- 噂
def rumors_in(bucket, area_id, day, within):
    """その土地でライバルが片付けた依頼のうち、`within` 日以内のもの。新しい順。

    `within` が 0 以下なら噂にしない（当日の決着も含めて出さない。設定の「0 で噂にしない」）。
    """
    if int(within) <= 0:
        return []
    rows = []
    for quest_id, row in taken_of(bucket).items():
        if not isinstance(row, dict) or str(row.get("area")) != str(area_id):
            continue
        when = _int(row.get("day"), None)
        if when is None or day is None:
            continue
        ago = int(day) - when
        if 0 <= ago <= int(within):
            rows.append((ago, str(quest_id), row))
    rows.sort(key=lambda item: (item[0], _id_key(item[1])))
    return [(quest_id, row, ago) for ago, quest_id, row in rows]


def untold_in(bucket, area_id):
    """その土地でまだ知らせていない出来事 `[(種類, 依頼id, 行)]`。種類は taken / failure。"""
    found = []
    for quest_id in sorted(taken_of(bucket), key=_id_key):
        row = taken_of(bucket)[quest_id]
        if isinstance(row, dict) and not row.get("told") \
                and str(row.get("area")) == str(area_id):
            found.append(("taken", quest_id, row))
    failure = bucket.get("failure")
    # しくじった依頼を後で自分で片付けていれば、しくじりは知らせない
    # （片付けたときに消すようにする前の控えに残っている）。
    if isinstance(failure, dict) and not failure.get("told") \
            and str(failure.get("area")) == str(area_id) \
            and str(failure.get("quest")) not in taken_of(bucket):
        found.append(("failure", str(failure.get("quest")), failure))
    return found


# ---------------------------------------------------------------- 古いセーブ
#: 対決の控え（`stop`）のうち、日付をさかのぼったら戻す項目と、覚えておく回数。
STOP_FIELDS = ("losses", "wins", "mark", "day", "promise", "broken")
STOP_PAST = 12


def keep_stop(bucket, day):
    """`stop` を変える直前に呼ぶ。変える前の値を、変えた日と一緒に控える（`rewind_stop` が戻す）。"""
    stop = bucket.get("stop")
    if not isinstance(stop, dict) or not isinstance(day, int):
        return
    was = {name: stop.get(name) for name in STOP_FIELDS}
    past = stop.get("past") if isinstance(stop.get("past"), list) else []
    stop["past"] = (past + [{"day": day, "was": was, "away_until": bucket.get("away_until")}])[-STOP_PAST:]


def rewind_stop(bucket, day):
    """セーブの日付より後の対決・約束・成長を忘れる。何か変えたら True。"""
    stop = bucket.get("stop")
    if not isinstance(stop, dict):
        return False
    changed = False
    past = [row for row in stop.get("past") or [] if isinstance(row, dict)]
    later = [row for row in past if _int(row.get("day"), 0) > day]
    if later:
        stop.update(later[0]["was"])
        bucket["away_until"] = later[0].get("away_until")
        stop["past"] = past[:len(past) - len(later)]
        changed = True
    if _int(stop.get("grow_day"), 0) > day or _int((stop.get("grow") or {}).get("day"), 0) > day:
        stop["grow_day"], stop["grow"] = None, None
        changed = True
    if _int(stop.get("grow_told"), 0) > day:
        stop["grow_told"] = None
        changed = True
    return changed


def rewind(bucket, day):
    """セーブの日付より後の出来事を忘れる。何か変えたら True。

    ゲームは行動のたびに上書き保存するので、ここに当たるのは
    台帳を書いてから次の保存までに落ちたときだけ。
    """
    if day is None:
        return False
    changed = False
    taken = taken_of(bucket)
    for quest_id in list(taken):
        row = taken[quest_id]
        if not isinstance(row, dict) or _int(row.get("day"), 0) > day:
            taken.pop(quest_id, None)
            changed = True
    stopped = False
    for row in everyone(bucket) + list(former_of(bucket).values()):
        stopped = rewind_stop(row, day) | stopped
        changed = _rewind_person(row, day) | changed
    asked = [row for row in bucket.get("asked") or [] if _int(row.get("day"), 0) <= day]
    if len(asked) != len(bucket.get("asked") or []):
        bucket["asked"], stopped = asked, True
    next_day = bucket.get("next_day")
    if changed and isinstance(next_day, int) and next_day > day:
        # 次に狙ってよい日は、忘れた決着（片付けた・しくじった・先を越された）が決めたもの。
        # 残すと、しくじりを忘れた後もライバルが休み続ける。
        bucket["next_day"] = None
    for npc_id in ids(bucket):
        with focused(bucket, npc_id):
            if _int(bucket["rival"].get("chosen_day"), 0) > day:
                bucket["stop"] = None           # 選ぶ前の日付へ戻った。この人の問うた罪も無かったことになる
                reset_rival(bucket)          # セーブの日付までに片付けた依頼（taken）は掲示板へ戻さない
                changed = True
    return changed or stopped


def _rewind_person(row, day):
    """1人ぶんの控えから、日付より後の出来事を忘れる。何か変えたら True。"""
    changed = False
    target = row.get("target")
    if isinstance(target, dict) and _int(target.get("set_day"), 0) > day:
        row["target"] = None
        changed = True
    failure = row.get("failure")
    if isinstance(failure, dict) and _int(failure.get("day"), 0) > day:
        row["failure"] = None
        row["away_until"] = None
        changed = True
    for name, found in (("topics", topics_of(row)), ("history", history_of(row))):
        kept = [entry for entry in found if _int(entry.get("day"), 0) <= day]
        if len(kept) != len(found):
            row[name] = kept
            changed = True
    return changed


# ---------------------------------------------------------------- 文型
def bare_reason(text, stops):
    """張り合う理由の末尾の `stops` と「から」「からだ」「からです」を落とす（続けて文に組み込むため）。"""
    text = str(text or "").strip().rstrip(stops).rstrip()
    for tail in ("からです", "からだ", "から"):
        if text.endswith(tail):
            return text[:-len(tail)].rstrip()
    return text


def format_text(template, **fields):
    """設定の文型に値を入れる。鍵が足りなくても落とさない（空にする）。"""
    if not isinstance(template, str) or not template.strip():
        return ""

    class _Missing(dict):
        def __missing__(self, key):
            return ""

    try:
        return template.format_map(_Missing(fields)).strip()
    except (ValueError, IndexError, KeyError, AttributeError, TypeError):
        # 属性・添字つきの書き方（`{title.x}`・`{title[x]}`）は AttributeError / TypeError になる
        return ""


def _int(value, fallback):
    if isinstance(value, bool):
        return fallback
    if isinstance(value, int):
        return value
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return fallback


def _id_key(value):
    try:
        return (0, int(value))
    except (TypeError, ValueError):
        return (1, str(value))
