# -*- coding: utf-8 -*-
"""様子を見るときのプロンプトと、会話の履歴の読み書き。フックと画面は `party_click_menu.py`。

履歴の形（`app.current_conversation_history`）:

    user        <行動: 声をかけず、離れた所から様子を見る>     ← この行で始まる会話が、様子を見て始めた会話
    assistant   （最初の様子）
                （続きの様子）                                 ← 「まだ様子を見る」のたびに書き足す
    user        話しかけた言葉                                 ← ここから普通の会話
"""
import copy

from instantale_modloader import frames, i18n, llm, npcs, talk_summary, ui

t = i18n.translator(__file__)

#: 履歴に残す行動。プロンプトの言語の訳で書き、どの言語で書かれていても見分ける（`_is_watch_line`）。
WATCH = i18n.mark("声をかけず、離れた所から様子を見る")
#: ゲームが会話を始めるときに履歴の先頭へ書く行（日本語の原文）。
TALK_LINE = "<行動: 話しかける>"
#: 「話しかける」を押したときに、入力欄の代わりに送る文。画面と履歴に出る。
CALL_OUT = i18n.mark("（近づいて声をかける）")
#: 様子を文章で描かない設定のときに、描写の代わりに出す1行。
PLAIN_LOOK = i18n.mark("まだこちらに気づいていない。")
#: 話しかけずに閉じたときの、要約の代わりの文。ゲームが記録に足した後で `restore_counts` が外す。
SILENT_SUMMARY = i18n.mark("{player}は声をかけず、離れた所から{name}の様子を見ていた。")

# ---- ゲームのプロンプトに入る文（リクエストの言語で引く）------------------------
START_RULE = i18n.mark(
    "【今回の書き方（一言を書く指示より優先する）】\n"
    "{player}はまだ声をかけておらず、離れた所から{name}の様子を見ている。{name}は見られていることに気づいていない。\n"
    "一言の代わりに、{name}が今していることを、三人称の地の文で2〜3文書く。"
    "今の場所、直前の出来事、性格、体調に合わせて、行動と仕草と表情を描く。\n"
    "{name}は何も話さず、{player}の方を見ない。描写の本文だけを書き、（）で囲まない。")
NOTICE_RULE = i18n.mark(
    "【今の状況】{player}は今まで声をかけずに、離れた所から{name}の様子を見ていた。"
    "{name}はそれを知らず、今回の{player}の言葉か行動で初めて{player}に気づいた。気づいたところから返す。")
SITUATION = i18n.mark("【今の様子】{details}")
PLACE = i18n.mark("場所: {place}")
AROUND = i18n.mark("周り: {text}")
HP = i18n.mark("体力: {now}/{full}")
STATUS = i18n.mark("状態: {names}")

# ---- 続きの様子を書かせるプロンプト（日本語のまま。日本語でない世界では出力の言語だけ指示する）------
KEEP_SYSTEM = "あなたはRPGの情景を書く語り手です。"
KEEP_PROMPT = (
    "{player}は、離れた所から{name}の様子を見ている。声はかけておらず、{name}は見られていることに気づいていない。\n\n"
    "【{name}】\n紹介: {profile}\n性格: {personality}\n\n{situation}\n\n【最近の出来事】\n{recent}\n\n"
    "【ここまでの様子】\n{seen}\n\n"
    "この続きとして、少し時間がたった後の{name}を、三人称の地の文で2〜3文書く。"
    "ここまでの様子には無い行動、仕草、表情の変化を描く。\n"
    "{name}は何も話さず、{player}の方を見ない。描写の本文だけを書く。")
#: 続きの様子に渡す、最近の出来事の件数。
RECENT = 2


# ------------------------------------------------------------ 履歴
def _watch_forms():
    """様子を見る行動の、どの言語で書かれた形も並べる。"""
    bodies = {t(WATCH, _lang=lang) for lang in ("ja",) + tuple(t.languages())}
    return {i18n.squash(i18n.action_text(body, lang)) for body in bodies for lang in i18n.action_heads()}


def _is_watch_line(text):
    return i18n.squash(text).startswith(tuple(_watch_forms()))


def _after_watching(messages):
    """様子を見る行動の後の発言の並び。様子を見て始めた会話でなければ None。"""
    talk = [turn for turn in messages or [] if isinstance(turn, dict) and turn.get("role") != "system"]
    if not talk or talk[0].get("role") != "user" or not _is_watch_line(talk[0].get("content")):
        return None
    return talk[1:]


def turns_after_watching(messages):
    """様子を見て始めた会話で、その後に主人公が話すか行動した回数。様子を見て始めた会話でなければ None。"""
    rest = _after_watching(messages)
    return None if rest is None else sum(1 for turn in rest if turn.get("role") == "user")


def only_watched(messages):
    """様子を見ただけで、まだ何も話していないか（「会話を終了する」の行は数えない）。"""
    rest = _after_watching(messages)
    return rest is not None and not talk_summary.player_engaged(rest)


def _wrapped(text):
    return "（{}）".format(text)


def rewrite_start(history, lang):
    """始まったばかりの会話の最初の2件を、様子を見る行動と（）で囲んだ描写に書き換える。書き換えなければ偽。

    2件そろっていないときと、「話しかける」で始まっていない会話（ほかの MOD が始めた会話など）は書き換えない。
    """
    if len(history) < 2 or [turn.get("role") for turn in history[:2]] != ["user", "assistant"] \
            or not i18n.squash(history[0].get("content")).startswith(
                tuple(i18n.squash(form) for form in i18n.game_forms(TALK_LINE))):
        return False
    history[0]["content"] = i18n.action_text(t(WATCH, _lang=lang), lang)
    history[1]["content"] = _wrapped(clean(history[1].get("content")))
    return True


def add_look(history, text):
    """続きの様子を、最後の描写に書き足す。様子を見ている会話でなければ偽。"""
    if not only_watched(history) or history[-1].get("role") != "assistant":
        return False
    history[-1]["content"] = "{}\n{}".format(history[-1].get("content") or "", _wrapped(text))
    return True


def clean(text):
    """返ってきた描写から、囲みの記号と前後の空白を外す。"""
    body = llm.strip_fence(text).strip() if isinstance(text, str) else ""
    if body[:1] in "（(" and body[-1:] in "）)" and not any(mark in body[1:-1] for mark in "（()）"):
        body = body[1:-1].strip()
    return body


# ------------------------------------------------------------ 記録
def keep_counts(character):
    """会話を閉じる処理が変える、会話の回数と関係の印の写し。"""
    row = npcs.player_row(character) or {}
    return {key: copy.copy(row[key]) for key in ("conversation_count", "relationship") if key in row}


def silent_summary(player, character):
    return t(SILENT_SUMMARY, _lang=i18n.context().world, player=getattr(player, "name", None) or "-",
             name=getattr(character, "name", None) or "-")


def _without(log, summary):
    """`log` から文 `summary` の入った項目をその場で外し、外した件数を返す。

    依頼の記録（`app.quest_log`）は配列の配列なので内側も見て、空になった配列ごと外す。
    """
    dropped = 0
    for index in range(len(log) - 1, -1, -1):
        if isinstance(log[index], list):
            inner = _without(log[index], summary)
            dropped += inner
            if inner and not log[index]:
                del log[index]
        elif summary in str(log[index]):
            del log[index]
            dropped += 1
    return dropped


def restore_counts(app, character, kept, summary):
    """写しを戻し、足された文 `summary` を記録から外す。外した件数を返す。

    ゲームは街では相手と主人公の記録に、依頼中は依頼の記録に足す。
    """
    row = npcs.player_row(character)
    if row is not None:
        row.update(kept)
    logs = (getattr(character, "current_log", None), getattr(getattr(app, "player", None), "current_log", None),
            getattr(app, "quest_log", None))
    return sum(_without(log, summary) for log in logs if isinstance(log, list))


# ------------------------------------------------------------ プロンプト
def _names(app, npc_id):
    return {"player": ui.player_name(app), "name": ui.character_name(app, npc_id, limit=None)}


def plain_look():
    return t(PLAIN_LOOK, _lang=i18n.context().world)


def status_names(character):
    """付いている状態の名前。"""
    status = getattr(character, "status", None)
    rows = status.values() if isinstance(status, dict) else status if isinstance(status, (list, tuple)) else ()
    names = [frames.field(row, "status_name", None) for row in rows]
    return [name for name in names if isinstance(name, str) and name]


def hit_points(character):
    """`(今の体力, 最大)`。読めなければ None。"""
    now, full = getattr(character, "current_hp", None), getattr(character, "max_hp", None)
    if not frames.is_number(now) or not frames.is_number(full) or full <= 0:
        return None
    return int(now), int(full)


def situation(app, npc_id, lang):
    """今の場所と、相手の体力と状態を1行にする。"""
    character, facility = ui.character_of(app, npc_id), ui.current_facility(app)
    area = ui.current_area(app)
    places = [ui.area_name(app, area, limit=None) if area is not None else "",
              ui.facility_name(app, facility, limit=None) if facility is not None else ""]
    details = [t(PLACE, _lang=lang, place=" / ".join(name for name in places if name))] if any(places) else []
    around = frames.field(facility, "description", None) if facility is not None else None
    if isinstance(around, str) and around.strip():
        details.append(t(AROUND, _lang=lang, text=around.strip()))
    points = hit_points(character)
    if points is not None:
        details.append(t(HP, _lang=lang, now=points[0], full=points[1]))
    names = status_names(character)
    if names:
        details.append(t(STATUS, _lang=lang, names=", ".join(names)))
    return t(SITUATION, _lang=lang, details=" / ".join(details)) if details else ""


def start_rule(app, npc_id, lang):
    return t(START_RULE, _lang=lang, **_names(app, npc_id))


def start_line(app, npc_id, lang):
    """第一声のプロンプトの最後の発言。"""
    return "\n".join(line for line in (i18n.action_text(t(WATCH, _lang=lang), lang), situation(app, npc_id, lang)) if line)


def notice_rule(app, npc_id, lang):
    return t(NOTICE_RULE, _lang=lang, **_names(app, npc_id))


def recent_events(app, character):
    """人生の記録と今日の記録の、新しい方から `RECENT` 件。"""
    today = getattr(character, "current_log", None)
    rows = list(npcs.life_log(app, character).values()) + (list(today) if isinstance(today, list) else [])
    return [str(row).strip() for row in rows if str(row).strip()][-RECENT:]


def keep_messages(app, npc_id, history):
    """続きの様子を書かせる messages。"""
    character = ui.character_of(app, npc_id)
    seen = history[-1].get("content") if history else ""
    text = KEEP_PROMPT.format(profile=getattr(character, "profile", None) or "-",
                              personality=getattr(character, "personality", None) or "-",
                              situation=situation(app, npc_id, "ja"), seen=seen or "-",
                              recent="\n".join(recent_events(app, character)) or "-", **_names(app, npc_id))
    return llm.add_language_rule([{"role": "system", "content": KEEP_SYSTEM}, {"role": "user", "content": text}])
