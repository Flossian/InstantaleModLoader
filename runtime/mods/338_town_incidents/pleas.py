# -*- coding: utf-8 -*-
"""街の人が、起きている出来事の解決を頼んでくる。遊び方は DOC.md「街の人の頼み」、決まりは VERIFICATION.md §3.97。

- 出来事が2段目に進むと、当事者の施設の主が、施設に入った主人公に声をかける。
  最後の段では宿屋・ギルド・役所の主も頼みに来る（誰が頼むかの規則は `incidents.plea_role`）
- 声をかけるのは1つの段に1回。抽選はしない。塞がっていれば何も記録せず、次に入ったときに見直す
- 会話はゲームの普通の会話（`arrivals` の申し出と第一声の予約）。選択肢は窓口 `choices`（`offer` は本体に合流する）
- 引き受けると、まだ無ければ依頼を作らせる。掲示板を開いたときと同じ依頼で、受けるのもギルドの掲示板から。
  頼んだ人物は話をつなぐだけで、依頼人にはしない（依頼の生成にも渡さない）
- 記録は出来事の控え（`pleas` と `taken`）。主人公だけの依頼・「別の依頼を作らせない」印は、本体が窓口に置く
"""
import time

from instantale_modloader import (absences, arrivals, choices, confinement, frames, i18n, modfacility, npcs,
                                  quest_claims, quest_clients, showdown, state, ui, wanted)

from . import incidents

t = i18n.translator(__file__)

#: 着いた所で話しかける MOD どうしの優先度（`arrivals.offer`）。`300_`（0）より先、`354_` のライバル（10）より後。
APPROACH_PRIORITY = 5
OPENING_TTL = 60.0
#: 引き受けた頼みが間に合わなかったことを、頼んだ人物が会話で知っている日数。
LATE_DAYS = 360

ACCEPT_LABEL = i18n.mark("頼みを引き受ける")
DECLINE_LABEL = i18n.mark("頼みを断る")
TAKEN_TEXT = i18n.mark("{name}の頼みを引き受けた。")
READY_TEXT = i18n.mark("「{title}」の話がまとまった。依頼は{guild}の掲示板から受けられる。")
FAILED_TEXT = i18n.mark("依頼の話がまとまらなかった。もう一度引き受ければ、まとめ直す。")
DECLINED_TEXT = i18n.mark("{name}の頼みを断った。")
UNTITLED = i18n.mark("名も無い依頼")

# ---- プロンプトに入る文（リクエストの言語で引く）----------------------------
OPENING = i18n.mark("<状況: {facility}に入ってきた{player}に、あなたの方から用件があって声をかけた。{scene}"
                    "{player}に頼む第一声を述べよ。挨拶や様子見だけで終えず、街で何が起きているかと、"
                    "それを{player}に解決してほしいことを、この第一声の中ではっきり言うこと>")
SCENE = i18n.mark("{town}では「{name}」が起きている（{stage}）。{reason}{wish}"
                   "依頼を受けるのは{guild}の掲示板で、あなたは依頼人ではなく、話をつなぐだけ。")
WISH_NEW = i18n.mark("頼みたいことは、{quest}。")
WISH_POSTED = i18n.mark("頼みたいことは、掲示板に出ている依頼「{title}」。")
#: 頼む理由。鍵は立場（当事者は最後の段で `LAST` の方）。
LAST = "last"
REASONS = {
    incidents.PARTY: i18n.mark("あなたは「{facility}」を預かる者で、このことで自分の仕事と暮らしが立ち行かず困っている。"),
    LAST: i18n.mark("あなたは「{facility}」を預かる者で、このことで追い詰められ、もう自分では手の打ちようが無い。"),
    incidents.INN: i18n.mark("あなたは「{facility}」を預かる者で、このことで客足が途絶えて困っている。"),
    incidents.GUILD: i18n.mark("あなたは「{facility}」を預かる者で、この件の引き受け手が居らず、{player}の腕を見込んでいる。"),
    incidents.OFFICE: i18n.mark("あなたは「{facility}」を預かる者で、街として正式に{player}へ頼むことにした。"),
}
NOTE_ASKING = i18n.mark("【頼みごと】{scene}あなたは{player}にこの件の解決を頼んでいて、まだ返事をもらっていない。"
                        "事情を聞かれたら、知っている範囲で答える。報酬の額や期限を、あなたの方から決めて言わない。")
NOTE_TAKEN = i18n.mark("【頼みごと】あなたは{player}に「{name}」の解決を頼み、{player}は引き受けた。"
                       "依頼は{guild}の掲示板に出してあり、正式に受けるのはそこ。"
                       "あなたは依頼人ではなく、話をつないだだけ。まだ片付いていない。")
NOTE_REFUSED = i18n.mark("【頼みごと】あなたは{player}に「{name}」の解決を頼んだが、断られた。"
                         "そのことを責めたり、もう一度頼んだりしない。")
NOTE_LATE = i18n.mark("【頼みごと】{player}は、あなたの頼んだ「{name}」の解決を引き受けたが、片付ける前に自然に収まった。"
                      "{player}が間に合わなかったことを、あなたは知っている。まだ話していなければ触れる。繰り返し責めない。")
NOTE_RIVAL = i18n.mark("【頼みごと】{player}は、あなたの頼んだ「{name}」の解決を引き受けたが、先に{by}が片付けた。"
                       "そのことを、あなたは知っている。まだ話していなければ触れる。繰り返し責めない。")
NOTE_SOLVED = i18n.mark("【頼みごと】{player}は、あなたの頼んだ「{name}」の解決を引き受け、{player}の働きで収まった。"
                        "まだ話していなければ礼を言う。")
SOMEONE = i18n.mark("ほかの冒険者")


def key_of(event, role):
    """`REASONS` の鍵。当事者は、最後の段では切羽詰まった方の文にする。"""
    if role == incidents.PARTY and incidents.last_stage(event) <= (event.get("stage") or 1):
        return LAST
    return role if role in REASONS else incidents.PARTY


def is_at(character, facility):
    """人物がその施設に居るか。居場所が読めなければ、施設の主であることを信じて真にする（`300_` と同じ）。"""
    where = getattr(character, "location", None)
    if where is None or where is facility:
        return True
    where_id = where if isinstance(where, (str, int)) else getattr(where, "id", None)
    facility_id = getattr(facility, "id", None)
    return where_id is None or facility_id is None or str(where_id) == str(facility_id)


def install(env):
    """声かけを登録し、本体が使う関数（`offer` / `notes`）を `env` に置く。

    `env` は本体の関数の束: ctx / write / screen / worlds / ledger / save / cfg / owner / here_id / quest_status /
    guild_name / lang / prompt_name / stage_name / quest_words / make_quest。
    """
    ctx, write, screen, worlds = env.ctx, env.write, env.screen, env.worlds
    OWNER = env.owner
    memory = {"starting": False}

    # ---------------------------------------------------- 誰が頼むか
    def speaker(app, facility):
        """その施設で、いま頼みごとのできる主 `(id, 人物)`。居なければ `(None, None)`。代わりの人は立てない。"""
        npc_id, character = ui.facility_owner(app, facility)
        if npc_id is None or character is None or npcs.is_dead(character) or not is_at(character, facility):
            return None, None
        if absences.is_away(app, npc_id) or str(npc_id) in {str(member) for member in ui.party_member_ids(app)}:
            return None, None
        if quest_clients.declined(app, npc_id)[0]:
            return None, None                       # 後で居なくなる人物など、依頼に関わらせない相手
        return str(npc_id), character

    def present_types(app):
        """この街で、頼みごとのできる主の居る施設の種類の集まり。"""
        found = set()
        for node in ui.nodes_of(ui.current_area(app)):
            for facility in ui.facilities_of(node).values():
                name = ui.facility_type_of(facility)
                if name in incidents.ASKER_TYPES and name not in found and speaker(app, facility)[0] is not None:
                    found.add(name)
        return found

    def live_event(app):
        """いまいる街で起きている出来事の写し。無ければ None。"""
        with worlds.lock:
            event = incidents.live_in(env.ledger(app)[1], env.here_id(app))
            return dict(event) if event is not None else None

    def who_asks(app):
        """いまいる施設の主が頼みに来るなら `{"event", "npc", "role", "facility"}`。来なければ None。"""
        facility = ui.current_facility(app)
        kind = ui.facility_type_of(facility)
        if kind not in incidents.ASKER_TYPES:
            return None
        event = live_event(app)
        if not incidents.may_plead(event):
            return None
        quest = event.get("quest")
        if quest and (env.quest_status(app, quest) == ui.QUEST_COMPLETED
                      or quest_claims.claim_of(app, quest, quest_claims.DONE) is not None):
            return None                             # もう片付いた（出来事が終わるのは次の日数送りなど）
        npc_id, _character = speaker(app, facility)
        if npc_id is None or incidents.refused(event, npc_id):
            return None
        role = incidents.plea_role(event, kind, present_types(app), party=env.cfg.ASK_PARTY, town=env.cfg.ASK_TOWN)
        if role is None:
            return None
        if kind == incidents.OFFICE_TYPE and wanted.weight_of(
                ui.lawfulness_by_area(getattr(app, "player", None)).get(str(env.here_id(app)))):
            return None                             # この街で手配中。役所は頼まない
        return {"event": event["id"], "npc": npc_id, "role": role, "facility": getattr(facility, "id", None)}

    # ---------------------------------------------------- 声をかける
    def blocked(app):
        """話しかけられない理由。無ければ None。"""
        doing = ui.busy_flags(app, on_quest=True)
        if doing:
            return ", ".join(doing)
        if showdown.active(app) is not None:
            return "a showdown"
        if confinement.why(app)[0]:
            return "confined"
        return None if modfacility.is_top_screen(getattr(app, "buttons", None)) else "not on the facility screen"

    def arrived(call):
        app = call.app
        if app is None or memory["starting"]:
            return
        plan = who_asks(app)
        if plan is None:
            return
        why = blocked(app)
        if why:
            write("plea: {} wants to ask about #{}, but {}".format(plan["npc"], plan["event"], why))
            return
        begin(app, plan)

    def begin(app, plan):
        manager_cls = ui.cls_of("ConversationStartManager")
        if manager_cls is None:
            write("WARN plea: ConversationStartManager is not available")
            return
        npc_id, changed = plan["npc"], state.other_save(app)
        memory["starting"] = True
        arrivals.offer(app, OWNER, APPROACH_PRIORITY)
        deadline = time.monotonic() + ui.IDLE_TIMEOUT

        def drop(why):
            memory["starting"] = False
            arrivals.withdraw(app, OWNER)
            write("plea: {} keeps it for the next visit ({})".format(npc_id, why))

        def cancelled(starting=False):
            """始める前に取りやめる理由。`when_idle` はこの後 `start` を呼ばないので、後始末もここで済ませる。"""
            if not memory["starting"]:
                return "already dropped"
            why = changed() or blocked(app)
            if not why and "is_popup_window_opened" in ui.busy_signals(app):
                why = "a window was opened"
            if not why and time.monotonic() > deadline:
                why = "gave up waiting for idle"
            if not why and starting and who_asks(app) != plan:
                why = "the situation changed"
            if why:
                drop(why)
            return why

        def start():
            if cancelled(starting=True):
                return
            top = arrivals.winner(app)
            if top not in (None, OWNER):
                drop("yielded to {}".format(top))
                return
            memory["starting"] = False
            name = ui.character_name(app, npc_id)

            def line(call):
                code = getattr(call, "lang", None) or env.lang()
                event = live_event(app)
                if event is None or event.get("id") != plan["event"]:
                    return None
                return t(OPENING, _lang=code, facility=here_name(app), player=showdown.player_name(app, code),
                         scene=scene_of(app, event, plan["role"], code))

            def asked(_call):
                """第一声が出た。ここで初めて「この段では頼みに来た」と記録する（始められなかった回は数えない）。"""
                if changed():
                    return
                with worlds.lock:
                    key, bucket = env.ledger(app)
                    event = incidents.event_by_id(bucket, plan["event"])
                    if not incidents.may_plead(event):
                        return
                    incidents.add_plea(event, npc_id, plan["role"], ui.game_day(app))
                    env.save(key, bucket)

            arrivals.opening(app, OWNER, npc_id, line, ttl=OPENING_TTL, done=asked, write=write)
            write("plea: {} {!r} asks about #{} as {}".format(npc_id, name, plan["event"], plan["role"]))
            try:
                app.process_choice(manager_cls(app, npc_id), name)
            except Exception:
                ctx.log_exc("town incidents: cannot start the talk of a plea")
                arrivals.cancel_opening(OWNER)
                arrivals.withdraw(app, OWNER)

        if screen.when_idle(app, start, cancel_if=cancelled, tag="plea") is False and memory["starting"]:
            drop("the screen could not be watched")

    arrivals.install(ctx, write)
    arrivals.install_opening(ctx, write)
    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), after=arrived, write=write)

    # ---------------------------------------------------- プロンプトの文
    def here_name(app):
        return ui.facility_name(app, ui.current_facility(app))

    def quest_title(app, quest_id):
        title = ui.quest_value(ui.quest_of(app, str(quest_id)), "quest_title", "") if quest_id else ""
        return title.strip() if isinstance(title, str) else ""

    def scene_of(app, event, role, code):
        title = quest_title(app, event.get("quest"))
        wish = t(WISH_POSTED, _lang=code, title=title) if title \
            else t(WISH_NEW, _lang=code, quest=env.quest_words(event, code)[1])
        return t(SCENE, _lang=code, town=event.get("area_name"), name=env.prompt_name(event, code),
                 stage=env.stage_name(event, code), wish=wish, guild=env.guild_name(app),
                 reason=t(REASONS[key_of(event, role)], _lang=code, facility=here_name(app),
                          player=showdown.player_name(app, code)))

    def notes(app, npc_id, code):
        """その人物との会話に足す文。頼みごとに関わりが無ければ None。"""
        with worlds.lock:
            bucket = env.ledger(app)[1]
            events = [dict(event) for event in reversed(incidents.events_of(bucket))
                      if any(row.get("npc") == npc_id for row in incidents.pleas_of(event))
                      or (incidents.taken_of(event) or {}).get("npc") == npc_id]
        player = showdown.player_name(app, code)
        day = ui.game_day(app)
        for event in events:                        # 新しい出来事から
            taken = incidents.taken_of(event)
            mine = taken is not None and taken["npc"] == npc_id
            fields = {"player": player, "name": env.prompt_name(event, code)}
            if event.get("status") == incidents.ACTIVE:
                if mine:
                    return t(NOTE_TAKEN, _lang=code, guild=env.guild_name(app, event.get("area")), **fields)
                row = incidents.open_plea(event, npc_id)
                if row is not None and str(event.get("area")) == str(env.here_id(app)):
                    return t(NOTE_ASKING, _lang=code, player=player, scene=scene_of(app, event, row.get("role"), code))
                if incidents.refused(event, npc_id):
                    return t(NOTE_REFUSED, _lang=code, **fields)
                continue
            ended = event.get("ended")
            if not mine or not frames.is_number(ended) or not frames.is_number(day) or day - ended > LATE_DAYS:
                continue
            if event.get("end_by") == incidents.END_NATURAL:
                return t(NOTE_LATE, _lang=code, **fields)
            if event.get("end_by") == incidents.END_RIVAL:
                return t(NOTE_RIVAL, _lang=code, by=event.get("end_by_name") or t(SOMEONE, _lang=code), **fields)
            # 街での行動で収まった回も、依頼を片付けた回も
            return t(NOTE_SOLVED, _lang=code, **fields)
        return None

    # ---------------------------------------------------- 引き受ける・断る
    def offer(app, view):
        """頼んできた人物との会話に出す2つの選択肢（窓口 `choices` の `offer`）。答えを待っていなければ None。"""
        npc_id = getattr(view, "partner", None)
        if npc_id is None or confinement.why(app)[0]:
            return None
        with worlds.lock:
            if incidents.open_plea(incidents.live_in(env.ledger(app)[1], env.here_id(app)), npc_id) is None:
                return None
        place = choices.before("ConversationEndManager")

        def button(label, handler):
            def press(app):
                write("plea: pressed {!r} to {}".format(label, npc_id))
                screen.run_phase(app, label, handler, str(npc_id), busy_off_on_error=True,
                                 on_error=choices.repaint)
            return choices.Choice(label, place=place, on_press=press)
        return [button(t(ACCEPT_LABEL), accept), button(t(DECLINE_LABEL), decline)]

    def waiting(app, npc_id):
        """答えを待っている出来事の写し。もう待っていなければ None（選択肢を組み直す）。"""
        event = live_event(app)
        if incidents.open_plea(event, npc_id) is not None:
            return event
        write("plea: {} is not waiting for an answer any more".format(npc_id))
        choices.repaint(app)
        return None

    def accept(app, npc_id):
        event = waiting(app, npc_id)
        if event is None:
            return
        changed = state.other_save(app)
        name = ui.character_name(app, npc_id, limit=None)
        screen.say(app, t(TAKEN_TEXT, name=name))
        quest_id, made = event.get("quest"), False
        if env.quest_status(app, quest_id) is None:
            made = True
            screen.busy_on(app)
            quest_id = env.make_quest(app, event["id"])
            if changed():
                screen.busy_leave(app)
                return
            screen.busy_off(app)
        with worlds.lock:
            key, bucket = env.ledger(app)
            kept = incidents.event_by_id(bucket, event["id"])
            taken = quest_id is not None and kept is not None and kept.get("status") == incidents.ACTIVE
            if taken:
                incidents.take_plea(kept, npc_id, ui.game_day(app))
                env.save(key, bucket)
        write("plea: {} {!r} -> {}".format(npc_id, name, "quest {} ({})".format(
            quest_id, "made" if made else "already on the board") if taken else "no quest"))
        text = t(READY_TEXT, title=quest_title(app, quest_id) or t(UNTITLED), guild=env.guild_name(app)) if taken else t(FAILED_TEXT)
        screen.when_idle(app, lambda: screen.say(app, text), cancel_if=changed, proceed_on_timeout=True, tag="plea")
        choices.repaint(app)

    def decline(app, npc_id):
        with worlds.lock:
            key, bucket = env.ledger(app)
            row = incidents.open_plea(incidents.live_in(bucket, env.here_id(app)), npc_id)
            if row is not None:
                row["declined"] = ui.game_day(app)
                env.save(key, bucket)
        write("plea: {} was turned down".format(npc_id) if row is not None
              else "plea: {} is not waiting for an answer any more".format(npc_id))
        if row is not None:
            screen.say(app, t(DECLINED_TEXT, name=ui.character_name(app, npc_id, limit=None)))
        choices.repaint(app)

    env.offer, env.notes = offer, notes
