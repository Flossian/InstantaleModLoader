# -*- coding: utf-8 -*-
"""手帳・名指し・事件簿の画面に出す中身を組む。Kivy もゲームも知らない（描くのは `window`）。

渡すのは事件の控え（`case`）・事件簿（`record`）と、入口（`city_case`）が引いた名前や居場所の表。
画面に出さないもの（供述が嘘かどうか・どの話がどの供述を崩すか・本当の居場所）は、ここで落とす。
"""

from instantale_modloader import i18n

from . import case as case_mod
from . import record as record_mod

NOTEBOOK = "notebook"
NIGHT = "night"
CASEBOOK = "casebook"

# 下の呼び方は中身には原文のまま入れ、描く側（`window`）が `t()` で引く（TECH.md §5.17）。
#: 供述の種類の呼び方。会話に差し込む文（LLM へ渡る）にも原文のまま使う。
SLOT_LABELS = {"place": i18n.mark("あの晩の居場所"), "tie": i18n.mark("被害に遭った者との関わり"),
               "means": i18n.mark("手口の品")}
#: 名指しの枠の呼び方と、そこで示すこと。供述の種類と1対1。
PROOF_LABELS = {"place": i18n.mark("機会"), "tie": i18n.mark("動機"), "means": i18n.mark("品")}

#: 突きつけた結果の見出し。
FLASH_HEADS = {"broken": i18n.mark("供述が崩れた"), "miss": i18n.mark("食い違っていない"),
               "void": i18n.mark("いまは突きつけられない")}

VERDICT_WORDS = {case_mod.SOLVED: i18n.mark("解決"), case_mod.MISTAKEN: i18n.mark("誤認")}
ENDING_WORDS = {case_mod.CONFESSED: i18n.mark("自白"), case_mod.ACCUSED: i18n.mark("名指し"),
                case_mod.ABANDONED: i18n.mark("打ち切り")}


def suspect_rows(case, names, places, faces, day, portraits=None):
    rows, marks = [], case.get("marks") or {}
    for suspect in case.get("suspects", []):
        npc_id = str(suspect.get("id"))
        heard = bool(suspect.get("heard"))
        statements = []
        for entry in suspect.get("statements", []) if heard else []:
            statements.append({"slot": entry.get("slot"),
                               "label": SLOT_LABELS.get(entry.get("slot"), ""),
                               "text": entry.get("text", ""),
                               "broken": bool(entry.get("broken")),
                               "retort": entry.get("retort", "") if entry.get("broken") else ""})
        until = suspect.get("silent_until")
        silent = case_mod.is_silent(case, npc_id, day)
        rows.append({"id": npc_id, "name": names.get(npc_id, ""), "tell": suspect.get("tell", ""),
                     "place": places.get(npc_id, ""), "face": faces.get(npc_id),
                     "portrait": (portraits or {}).get(npc_id), "mark": marks.get(npc_id),
                     "heard": heard, "statements": statements,
                     "broken": case_mod.broken_count(case, npc_id),
                     "alarm": int(suspect.get("alarm", 0) or 0), "alarm_limit": case_mod.ALARM_LIMIT,
                     "silent": silent,
                     "silent_days": (until - day) if silent else 0})
    return rows


def night_of(case, names, faces):
    """「あの晩」の表の中身。刻の呼び方を持たない控え（検査用の小さな事件など）では None。

    `people` は容疑者ごとの言い分（聞いた分だけ。施設・刻の範囲・居合わせた相手を言う一言・覚え書きの印）。
    崩れた供述は、言い直した居場所（`place`。どこにも居なかったなら空文字）を出し、取り下げた施設を `dropped` に置く。
    `venues` は話に出てきた施設ごとの、主の言う刻ごとの人数（聞いた分だけ）と、言い分の人数。
    `clashes` は2つの数が合わない枠。言い分のほうが多ければ `short`、主の言う人数のほうが多ければ `extra`。
    言い分は、いま言っている居場所で数える。誰が嘘かは出さない（読むのは遊ぶ側）。
    """
    bands = list(case.get("bands") or [])
    if not bands:
        return None
    people, claimed, order, shown = [], {}, [], {}
    marks, everyone = case.get("marks") or {}, True

    def meet_venue(kind, name):
        if kind and kind not in order:
            order.append(kind)
            shown[kind] = name

    for suspect in case.get("suspects", []):
        npc_id = str(suspect.get("id"))
        row = {"id": npc_id, "name": names.get(npc_id, ""), "tell": suspect.get("tell", ""),
               "face": faces.get(npc_id), "heard": bool(suspect.get("heard")), "venue": None,
               "place": "", "dropped": "", "span": None, "saw": "", "broken": False, "mark": marks.get(npc_id)}
        entry = case_mod.statement(case, npc_id, "place") or {}
        everyone = everyone and row["heard"]
        if row["heard"] and entry.get("span"):
            first, last = entry["span"]
            broken = bool(entry.get("broken"))
            meet_venue(entry.get("venue"), entry.get("at", ""))
            row.update({"venue": entry.get("venue"), "place": entry.get("at", ""), "span": [first, last],
                        "saw": entry.get("saw", ""), "broken": broken})
            if broken:
                row.update({"venue": entry.get("back"), "place": entry.get("back_at", ""),
                            "dropped": entry.get("at", ""), "saw": ""})
                meet_venue(entry.get("back"), entry.get("back_at", ""))
            for band in range(first, last + 1) if row["venue"] else ():
                claimed[(row["venue"], band)] = claimed.get((row["venue"], band), 0) + 1
        people.append(row)
    for row in people:
        row["color"] = order.index(row["venue"]) if row["venue"] in order else None
    venues, clashes = [], []
    for index, kind in enumerate(order):
        card = next((c for c in case.get("cards", []) if c.get("kind") == "venue" and c.get("venue") == kind), {})
        have = bool(card.get("have")) and card.get("counts") is not None
        said = list(card.get("counts") or []) if have else None
        mine = [claimed.get((kind, band), 0) for band in range(len(bands))]
        name = shown.get(kind, "")
        # 出どころは「施設の名前　主の名前」。表では施設の名前を別に出すので、主の名前だけにする
        source = card.get("source", "")
        if name and source.startswith(name):
            source = source[len(name):].strip("　 ")
        venues.append({"name": name, "source": source, "color": index,
                       "have": have, "counts": said, "claimed": mine})
        for band in range(len(bands)) if have else ():
            # 全員の言い分を聞くまでは、主の人数のほうが多いのは当たり前（まだ話していない者のぶん）
            if mine[band] > said[band] or (everyone and mine[band] < said[band]):
                clashes.append({"band": bands[band], "at": band, "place": name, "claimed": mine[band],
                                "said": said[band], "kind": "short" if mine[band] > said[band] else "extra"})
    return {"bands": bands, "crime": case.get("crime_band"), "people": people, "venues": venues,
            "clashes": clashes, "everyone": everyone}


def card_rows(case):
    """手に入れた話。まだ供述を崩していない話を先に並べる（新しい話が一覧の下に隠れないように）。"""
    used = {entry.get("broken_by") for suspect in case.get("suspects", [])
            for entry in suspect.get("statements", []) if entry.get("broken")}
    rows = [{"id": card["id"], "source": card.get("source", ""), "text": card.get("text", ""),
             "used": card["id"] in used, "proof": case_mod.proof_slot(card)} for card in case_mod.held(case)]
    return sorted(rows, key=lambda row: row["used"])


def naming_of(case, names):
    """名指しの画面の中身。合っているかどうかは入れない（名指しの後に分かる）。

    `own` は、相手ごとの「機会」の枠に置ける言い分。置けない相手（事件の刻に居たと言う施設が崩れていない）は
    `open` が偽になる。見て分かるのは聞いた供述と崩したかどうかだけで、裏が取れているかは出さない。
    """
    own = {}
    for suspect in case_mod.heard(case):
        npc_id = str(suspect.get("id"))
        entry = case_mod.statement(case, npc_id, "place") or {}
        own[npc_id] = {"open": case_mod.open_at_crime(case, npc_id), "broken": bool(entry.get("broken")),
                       "text": entry.get("retort", "") if entry.get("broken") else entry.get("text", "")}
    return {"own": own, "need": case_mod.NAME_AT, "waiting": [
        names.get(str(s.get("id")), "") for s in case.get("suspects", []) if not s.get("heard")]}


def truth_rows(entry, faces=None):
    """「あの晩の真相」の画面の中身。真相を写していない記録（前の版の決着）では None。"""
    truth = entry.get("truth")
    if not truth:
        return None
    order = []
    for person in truth.get("people", []):
        for name in (person.get("said"), person.get("at")):
            if name and name not in order:
                order.append(name)
    people = []
    for person in truth.get("people", []):
        at = person.get("at", "")
        people.append(dict(person, face=(faces or {}).get(person.get("name")),
                           color=order.index(at) if at in order else None))
    ending = entry.get("ending")
    return {"noun": entry.get("noun", ""), "bands": list(truth.get("bands") or []), "crime": truth.get("crime"),
            "item": truth.get("item", ""), "people": people,
            "proofs": [dict(proof, label=PROOF_LABELS.get(proof.get("slot"), "")) for proof in truth.get("proofs", [])],
            "word": ENDING_WORDS[case_mod.ABANDONED] if ending == case_mod.ABANDONED
            else VERDICT_WORDS.get(entry.get("verdict"), ""),
            "solved": entry.get("verdict") == case_mod.SOLVED, "reward": entry.get("reward", 0),
            "trust": entry.get("trust", 0), "days": entry.get("days"), "misses": entry.get("misses", 0),
            "strikes": entry.get("strikes", 0), "ranks": list(entry.get("ranks") or [])}


def record_rows(book, day, faces=None):
    rows = []
    for entry in reversed((book or {}).get("cases", [])):
        ending = entry.get("ending")
        word = ENDING_WORDS[case_mod.ABANDONED] if ending == case_mod.ABANDONED \
            else VERDICT_WORDS.get(entry.get("verdict"), "")
        shown = record_mod.revealed(entry, day)
        suspects = []
        for suspect in entry.get("suspects", []):
            suspects.append({"name": suspect.get("name", ""), "tell": suspect.get("tell", ""),
                             "broken": suspect.get("broken", 0),
                             "accused": bool(suspect.get("accused")),
                             "culprit": bool(suspect.get("culprit")) and shown})
        ago = None if day is None or entry.get("day") is None else max(0, day - entry["day"])
        rows.append({"noun": entry.get("noun", ""), "town": entry.get("town", ""),
                     "premise": entry.get("premise", ""), "word": word,
                     "how": ENDING_WORDS.get(ending, "") if word != ENDING_WORDS.get(ending) else "",
                     "solved": entry.get("verdict") == case_mod.SOLVED, "ago": ago,
                     "strikes": entry.get("strikes", 0), "reward": entry.get("reward", 0),
                     "trust": entry.get("trust", 0), "suspects": suspects, "revealed": shown,
                     # 漏れる前の真相は、画面の中身にも入れない
                     "truth": truth_rows(entry, faces) if shown else None})
    return rows


def build(case, book, *, names=None, places=None, faces=None, leads=None, day=None, here="",
          accuse_at="", confront=None, flash=None, tab=None, pending=0, portraits=None, shaken=None,
          naming=False, past_faces=None, replay=False):
    """画面の中身。

    `names` / `places` / `faces` は容疑者の id から名前・いま居る施設・顔の絵への表。
    `leads` は話を聞ける施設の名前の並び、`confront` は問い詰めている相手の id、
    `flash` は直前に突きつけた結果（`case.present` の戻り値に `name` と `gained_text` を足したもの）。
    `pending` は、まだ書き上がっていない文の数（裏で書かせている間だけ 0 でない）。
    `portraits` は立ち絵の絵への表、`shaken` は問い詰めている相手の、崩れたときの表情の絵（無ければ None）。
    `naming` は名指しの画面で開くか。`past_faces` は決着した事件の人物の、名前から顔の絵への表。
    `replay` が真なら、最後に決着した事件の真相を開いた形で出す。
    """
    names, places, faces = names or {}, places or {}, faces or {}
    active = case_mod.is_active(case)
    model = {"tab": tab or (NOTEBOOK if active or not (book or {}).get("cases") else CASEBOOK),
             "active": active, "here": here, "confront": None, "flash": None,
             "rank": record_mod.rank_of(book), "ranks": [name for _least, name, _rate in record_mod.RANKS],
             "tally": record_mod.tally(book), "records": record_rows(book, day, past_faces),
             "naming": None, "replay": None}
    if replay and model["records"] and model["records"][0]["truth"]:
        model["tab"], model["replay"] = CASEBOOK, 0
    if not active:
        return model
    left = case_mod.days_left(case, day)
    model.update({
        "noun": (case.get("incident") or {}).get("noun", ""),
        "premise": case.get("premise") or (case.get("incident") or {}).get("premise", ""),
        "victim": (case.get("incident") or {}).get("victim", ""), "item": case.get("item", ""),
        "days_left": left, "strikes": int(case.get("strikes", 0) or 0),
        "ticks_left": case_mod.ticks_left(case), "ticks_per_day": case_mod.TICKS_PER_DAY,
        "suspects": suspect_rows(case, names, places, faces, day, portraits), "cards": card_rows(case),
        "night": night_of(case, names, faces),
        "leads": list(leads or []), "accuse_at": accuse_at,
        "accuse_need": case_mod.NAME_AT,
        "stakes": record_mod.stakes(case, book), "pending": int(pending or 0)})
    if naming:
        model["naming"] = naming_of(case, names)
    if confront is not None and case_mod.suspect_by_id(case, confront) is not None:
        model["confront"] = str(confront)
        model["shaken"] = shaken if (flash or {}).get("result") == "broken" else None
    if flash:
        model["flash"] = {"result": flash.get("result"), "slot": flash.get("slot"), "head": FLASH_HEADS.get(flash.get("result"), ""),
                          "name": flash.get("name", ""), "retort": flash.get("retort", ""),
                          "gained": flash.get("gained_text", ""), "silenced": bool(flash.get("silenced")),
                          "day_passed": bool(flash.get("day_passed"))}
    return model
