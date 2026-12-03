# -*- coding: utf-8 -*-
"""手帳と事件簿の画面に出す中身を組む。Kivy もゲームも知らない（描くのは `window`）。

渡すのは事件の控え（`case`）・事件簿（`record`）と、入口（`city_case`）が引いた名前や居場所の表。
画面に出さないもの（供述が嘘かどうか・どの話がどの供述を崩すか）は、ここで落とす。
"""

from . import case as case_mod
from . import record as record_mod

NOTEBOOK = "notebook"
CASEBOOK = "casebook"

SLOT_LABELS = {"place": "あの晩の居場所", "tie": "被害に遭った者との関わり", "means": "手口の品"}

#: 突きつけた結果の見出し。
FLASH_HEADS = {"broken": "供述が崩れた", "miss": "食い違っていない", "void": "いまは突きつけられない"}

VERDICT_WORDS = {case_mod.SOLVED: "解決", case_mod.MISTAKEN: "誤認"}
ENDING_WORDS = {case_mod.CONFESSED: "自白", case_mod.ACCUSED: "告発", case_mod.ABANDONED: "打ち切り"}


def suspect_rows(case, names, places, faces, day):
    rows = []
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
                     "heard": heard, "statements": statements,
                     "broken": case_mod.broken_count(case, npc_id),
                     "alarm": int(suspect.get("alarm", 0) or 0), "alarm_limit": case_mod.ALARM_LIMIT,
                     "silent": silent,
                     "silent_days": (until - day) if silent else 0})
    return rows


def card_rows(case):
    used = {entry.get("broken_by") for suspect in case.get("suspects", [])
            for entry in suspect.get("statements", []) if entry.get("broken")}
    return [{"id": card["id"], "source": card.get("source", ""), "text": card.get("text", ""),
             "used": card["id"] in used} for card in case_mod.held(case)]


def record_rows(book, day):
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
                     "trust": entry.get("trust", 0), "suspects": suspects, "revealed": shown})
    return rows


def build(case, book, *, names=None, places=None, faces=None, leads=None, day=None, here="",
          accuse_at="", confront=None, flash=None, tab=None, pending=0):
    """画面の中身。

    `names` / `places` / `faces` は容疑者の id から名前・いま居る施設・顔の絵への表。
    `leads` は話を聞ける施設の名前の並び、`confront` は問い詰めている相手の id、
    `flash` は直前に突きつけた結果（`case.present` の戻り値に `name` と `gained_text` を足したもの）。
    `pending` は、まだ書き上がっていない文の数（裏で書かせている間だけ 0 でない）。
    """
    names, places, faces = names or {}, places or {}, faces or {}
    active = case_mod.is_active(case)
    model = {"tab": tab or (NOTEBOOK if active or not (book or {}).get("cases") else CASEBOOK),
             "active": active, "here": here, "confront": None, "flash": None,
             "rank": record_mod.rank_of(book), "ranks": [name for _least, name, _rate in record_mod.RANKS],
             "tally": record_mod.tally(book), "records": record_rows(book, day)}
    if not active:
        return model
    left = case_mod.days_left(case, day)
    model.update({
        "noun": (case.get("incident") or {}).get("noun", ""),
        "premise": case.get("premise") or (case.get("incident") or {}).get("premise", ""),
        "victim": (case.get("incident") or {}).get("victim", ""), "item": case.get("item", ""),
        "days_left": left, "strikes": int(case.get("strikes", 0) or 0),
        "suspects": suspect_rows(case, names, places, faces, day), "cards": card_rows(case),
        "leads": list(leads or []), "accuse_at": accuse_at,
        "accuse_need": case_mod.ACCUSE_AT, "confess_need": case_mod.CONFESS_AT,
        "pending": int(pending or 0)})
    if confront is not None and case_mod.suspect_by_id(case, confront) is not None:
        model["confront"] = str(confront)
    if flash:
        model["flash"] = {"result": flash.get("result"), "head": FLASH_HEADS.get(flash.get("result"), ""),
                          "name": flash.get("name", ""), "retort": flash.get("retort", ""),
                          "gained": flash.get("gained_text", ""), "silenced": bool(flash.get("silenced"))}
    return model
