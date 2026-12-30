# -*- coding: utf-8 -*-
"""施設に居る人物の方から主人公に声をかけ、ゲームの普通の会話を始める処理の共通部分。TECH.md §3.3.7。

用件のある人物が話しかけてくる MOD（`338_` の街の人の頼み・`936_` の個人の頼み）が使う。
誰が・いつ・何の用で話すかは MOD が決め、ここは「始めてよいか」と「始め方」だけを受け持つ。

    talker = approach.Approach(ctx, screen, OWNER, priority=5, tag="plea", write=write)   # apply() の中
    talker.begin(app, npc_id, line, still=still, done=done)

- 画面の手が空くのを待って始める。待つ間に別のセーブが開かれた・ほかの用が始まった・`still()` が理由を返したら、始めずに終える
- 同じ所で別の MOD も話しかけるなら、優先度の高い方だけが話す（`arrivals.offer`）
- 第一声は `arrivals.opening` で予約する。`line(call)` が文を返し、第一声が出たら `done(call)` を呼ぶ
- 始められなかった回は `done` を呼ばない。MOD は `done` の中で初めて「話しかけた」と記録する
"""
import time

from . import arrivals, confinement, modfacility, showdown, state, ui

OPENING_TTL = 60.0


def is_at(character, facility):
    """人物がその施設に居るか。居場所が読めなければ、施設の名簿を信じて真にする。"""
    where = getattr(character, "location", None)
    if where is None or where is facility:
        return True
    where_id = where if isinstance(where, (str, int)) else getattr(where, "id", None)
    facility_id = getattr(facility, "id", None)
    return where_id is None or facility_id is None or str(where_id) == str(facility_id)


def blocked(app):
    """いま人物の方から話しかけられない理由。無ければ None。"""
    doing = ui.busy_flags(app, on_quest=True)
    if doing:
        return ", ".join(doing)
    if showdown.active(app) is not None:
        return "a showdown"
    if confinement.why(app)[0]:
        return "confined"
    return None if modfacility.is_top_screen(getattr(app, "buttons", None)) else "not on the facility screen"


class Approach(object):
    """1つの MOD の「声をかける」処理。同時に始めるのは1つだけ。"""

    def __init__(self, ctx, screen, owner, *, priority=0, tag="approach", write=None, ttl=OPENING_TTL):
        self.ctx, self.screen, self.owner = ctx, screen, owner
        self.priority, self.tag, self.ttl = priority, tag, ttl
        self.write = write or (lambda text: None)
        #: 始めようとしている最中か（手が空くのを待っている間も真）。
        self.starting = False
        arrivals.install(ctx, write)
        arrivals.install_opening(ctx, write)

    def begin(self, app, npc_id, line, *, still=None, done=None):
        """`npc_id` との会話を、手が空いたら始める。始める用意に入れたら True。

        `line(call)` … 第一声の指示の文（`arrivals.opening` の関数の形。None なら差し替えない）。
        `still()` … 始める直前に聞く。用が無くなっていれば理由の文字列を返す。
        """
        manager_cls = ui.cls_of("ConversationStartManager")
        if manager_cls is None:
            self.write("WARN {}: ConversationStartManager is not available".format(self.tag))
            return False
        if self.starting:
            return False
        changed = state.other_save(app)
        self.starting = True
        arrivals.offer(app, self.owner, self.priority)
        deadline = time.monotonic() + ui.IDLE_TIMEOUT

        def drop(why):
            self.starting = False
            arrivals.withdraw(app, self.owner)
            self.write("{}: {} keeps it for the next visit ({})".format(self.tag, npc_id, why))

        def cancelled(last=False):
            """始める前に取りやめる理由。`when_idle` はこの後 `start` を呼ばないので、後始末もここで済ませる。"""
            if not self.starting:
                return "already dropped"
            try:
                why = changed() or blocked(app)
                if not why and "is_popup_window_opened" in ui.busy_signals(app):
                    why = "a window was opened"
                if not why and time.monotonic() > deadline:
                    why = "gave up waiting for idle"
                if not why and last and still is not None:
                    why = still()
            except Exception:
                # 投げたままにすると `starting` が残り、この MOD は二度と声をかけられない
                self.ctx.log_exc("{}: cannot check whether to start the talk".format(self.tag))
                why = "the check failed"
            if why:
                drop(why)
            return why

        def start():
            if cancelled(last=True):
                return
            top = arrivals.winner(app)
            if top not in (None, self.owner):
                drop("yielded to {}".format(top))
                return
            self.starting = False
            name = ui.character_name(app, npc_id)

            def said(call):
                if done is not None and not changed():
                    done(call)

            arrivals.opening(app, self.owner, npc_id, line, ttl=self.ttl, done=said, write=self.write)
            self.write("{}: {} {!r} speaks to the player".format(self.tag, npc_id, name))
            try:
                app.process_choice(manager_cls(app, npc_id), name)
            except Exception:
                self.ctx.log_exc("{}: cannot start the talk".format(self.tag))
                arrivals.cancel_opening(self.owner)
                arrivals.withdraw(app, self.owner)

        if self.screen.when_idle(app, start, cancel_if=cancelled, tag=self.tag) is False and self.starting:
            drop("the screen could not be watched")
        return True
