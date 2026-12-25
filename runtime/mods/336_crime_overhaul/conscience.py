# -*- coding: utf-8 -*-
"""同行している仲間が、主人公の犯した罪について考えを話してくる。仕様は DOC.md「仲間の反応」。

- 罪を犯してから `COMPANION_TALK_DAYS` 日が過ぎると、施設に着いたときに抽選する。
  当たれば、その場に居合わせた仲間の1人が会話を始める。外れても当たっても、次の抽選まで同じ日数を空ける
- 話すのは罪の段階（盗み・破壊工作・強盗・殺し）ごとに1人1回まで。
  重い段階で納得していれば、軽い段階の話はしない（ローダの窓口 `bonds.unspoken`）。
  軽微な罪では話さない
- 自分の勢力が主人公を狙っている仲間の板挟み（`339_` が `bonds.declare_topic` に置く）は、罪より先に話す
- 会話はゲームの普通の会話。終わりの要約に判定の項目を相乗りさせて（`talk_summary`。LLM を別に呼ばない）、
  納得・不服・離脱のどれかに決める。離脱は、盗みより重い罪と板挟みのときだけ起きる
- 裏稼業の冒険者（`outlaws`）は同業者としての感想を話すだけで、不服も離脱も無い（`bonds.exempt`）
- 不服のままの仲間は、ライバルやかつての仲間との対決で離れたり敵に回ったりする（`showdown`）。
  どこまで許すかは設定 `COMPANION_REACTION`

その人物が知っている罪は、ふだんの会話のプロンプトにも足す（`notes`）。
"""
from instantale_modloader import (arrivals, bonds, confinement, crimes, frames, i18n, llm, modfacility, modnpc,
                                  showdown, state, talk_summary, talks, ui)

t = i18n.translator(__file__)

STATE_KEY = "conscience"
#: 着いた所で話しかける MOD どうしの優先度（`arrivals.offer`）。`354_` のライバル（10）より先、刺客（20）より後。
APPROACH_PRIORITY = 15
OPENING_TTL = 60.0
#: ふだんの会話に足す罪の数。
NOTE_LIMIT = 4

ACCEPT, RESENT, LEAVE = "accept", "resent", "leave"
VIEW_FIELD = "companion_view"
WORDS_FIELD = "companion_words"

OPENING = i18n.mark("<状況: 旅の合間に、あなたの方から{player}に声をかけた。{scene}その話を切り出す第一声を述べよ>")
SCENE_CRIME = i18n.mark("{name}は{player}に同行していて、{player}が次の罪を犯したところに居合わせた。\n{crimes}\n"
                        "{name}はそのことをずっと考えていて、自分がどう思っているかを{player}に正直に話すことにした。\n")
SCENE_TRADE = i18n.mark("{name}は{player}に同行していて、次の仕事を共にした。\n{crimes}\n"
                        "{name}は裏稼業で生きてきた同業者として、その仕事ぶりへの感想や忠告を{player}に話すことにした。\n")
NOTE_TALK = i18n.mark("【いまの会話】{scene}"
                      "責めるのか、理解を示すのか、気にも留めていないのかは、{name}自身の性格・価値観・{player}への気持ちから決めること。"
                      "{player}の言い分は聞くが、納得できなければ納得したふりをしない。")
NOTE_TRADE = i18n.mark("【いまの会話】{scene}{name}がこの仕事を咎めることはない。")
NOTE_MAY_LEAVE = i18n.mark("話し合った末にどうしても折り合えないと思ったなら、これ以上は共に行けないと自分の口から告げてよい。"
                           "話し合う前に告げてはならない。")
NOTE_NO_LEAVE = i18n.mark("不満があっても、この件で旅を離れると言ってはならない。")
NOTE_KNOWN = i18n.mark("【{player}の行い】あなたが知っている{player}の行い:\n{crimes}\n"
                       "この話題が出たときや、話の流れに合うときだけ触れること。")
JUDGE = i18n.mark(
    "【追加の判定：{name}の受け止め方】\n"
    "この会話で{name}は、次の件についての考えを{player}に話した。\n{scene}"
    "会話が終わった時点の{name}の気持ちを、{name}の性格と会話の流れから判定し、companion_words と companion_view に答えること。\n"
    "companion_words: この件についての{name}の結論を、{name}の口調で1文。「」は付けない\n"
    "companion_view: 次のどれか1つ\n"
    "- accept: 納得した、初めから気にしていない、または謝罪・償い・約束を受け取った。次は許さないと釘を刺していても、今回の件を水に流したならこれ\n"
    "- resent: 今回の件をまだ許せず、不服が残っている。それでも旅は続ける{leave}\n"
    "{player}がはぐらかしたり、話を打ち切ったりして終わったなら accept にしないこと。summary にはこの判定のことを書かないこと。")
JUDGE_LEAVE = i18n.mark("\n- leave: もう共には行けない。{name}が会話の中で、旅を離れると自分の口から告げたときだけ")
WHY_CRIME = i18n.mark("{player}が犯した罪（{crimes}）を受け入れられなかった")

ACCEPT_TEXT = i18n.mark("{name}は納得したようだ。")
RESENT_TEXT = i18n.mark("{name}はまだ納得していないようだ。")
LEAVE_TEXT = i18n.mark("{name}はパーティを離れた。")
LEAK_TEXT = i18n.mark("{name}の口から、あなたの行いが噂になって広まり始めた。")


def may_leave(stage, topic, mode, exempt):
    """この話で離脱が起きうるか。盗みと感想の話では起きない。"""
    return mode != "off" and not exempt and (bool(topic) or (stage is not None and stage >= crimes.SABOTAGE))


def view_of(value, allowed):
    """判定の答えを `accept` / `resent` / `leave` に均す。読めなければ None、許していない離脱は `resent`。"""
    text = str(value or "").strip().lower()
    if text == LEAVE:
        return LEAVE if allowed else RESENT
    return text if text in (ACCEPT, RESENT) else None


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg
    OWNER = env.owner + ":conscience"
    bonds.install(ctx, write)
    showdown.install(ctx, write)
    bonds.exempt(env.owner, ctx, lambda app, npc_id: env.outlaw_of(app, npc_id) is not None)
    showdown.declare_mode(env.owner, ctx, lambda: cfg.COMPANION_REACTION)
    memory = {"starting": False}

    # ---------------------------------------------------- 控え
    def record(app):
        """`(周回の鍵, 控え)`。`day`＝最後に抽選した日、`due`＝当たったがまだ話していない、`talk`＝いまの話。"""
        playthrough = worlds.playthrough(app)
        bucket = worlds.load(playthrough)
        found = bucket.get(STATE_KEY)
        if not isinstance(found, dict):
            found = bucket[STATE_KEY] = {"day": None, "due": False, "talk": None}
        return playthrough, found

    def talk_of(app, npc_id):
        """いま考えを話している最中なら、その控えの写し。"""
        if app is None:
            return None
        with worlds.lock:
            talk = record(app)[1].get("talk")
        return dict(talk) if isinstance(talk, dict) and talk.get("npc") == str(npc_id) else None

    def put(app, **fields):
        with worlds.lock:
            playthrough, found = record(app)
            found.update(fields)
            worlds.save(playthrough)

    # ---------------------------------------------------- 誰が何を話すか
    def waiting(app):
        """話したいことのある仲間 `[{"npc", "topic", "stage", "ids"}]`。板挟みがあればそれだけ。

        裏稼業の冒険者（`bonds.is_exempt`）は不満を持たないので、板挟みの話はしない（仕事の感想だけ）。
        """
        topics, found = [], []
        for npc_id in bonds.party(app):
            rows = [] if bonds.is_exempt(app, npc_id) else bonds.topics(app, npc_id)
            if rows:
                topics.append({"npc": npc_id, "topic": rows[0]["key"], "stage": None, "ids": []})
                continue
            row = bonds.unspoken(app, npc_id, cfg.COMPANION_TALK_DAYS)
            if row is not None:
                found.append({"npc": npc_id, "topic": None, "stage": row["stage"], "ids": [r["id"] for r in row["rows"]]})
        return topics or found

    def scene_of(app, talk, lang):
        """話の中身の文（プロンプトの言語）。話題が消えていれば ""。"""
        if talk.get("topic"):
            row = next((r for r in bonds.topics(app, talk["npc"]) if r["key"] == talk["topic"]), None)
            return row["scene"](lang) + "\n" if row is not None else ""
        rows = [row for row in crimes.rows(app) if row["id"] in (talk.get("ids") or ())]
        if not rows:
            return ""
        text = SCENE_TRADE if bonds.is_exempt(app, talk["npc"]) else SCENE_CRIME
        return t(text, _lang=lang, name=ui.character_name(app, talk["npc"]), player=showdown.player_name(app, lang),
                 crimes=crimes.story(app, rows, lang))

    def leave_allowed(app, talk):
        return may_leave(talk.get("stage"), talk.get("topic"), cfg.COMPANION_REACTION,
                         bonds.is_exempt(app, talk["npc"]))

    # ---------------------------------------------------- 着いたときの抽選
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
        if app is None or cfg.COMPANION_REACTION == "off" or memory["starting"] or not bonds.party(app):
            return
        day = ui.game_day(app)
        if not frames.is_number(day):
            return
        with worlds.lock:
            found = dict(record(app)[1])
        last = found.get("day")
        if not found.get("due") and frames.is_number(last) and 0 <= day - last < cfg.COMPANION_TALK_DAYS:
            return
        rows = waiting(app)
        if not rows:
            return
        why = blocked(app)
        if why:
            write("conscience: {} companion(s) have something to say, but {}".format(len(rows), why))
            return
        if not found.get("due"):
            roll = cfg._RNG.random() * 100
            hit = roll < cfg.COMPANION_TALK_PCT
            put(app, day=day, due=hit)
            write("conscience: {} companion(s) have something to say; roll {:.0f} -> {}".format(
                len(rows), roll, "one speaks" if hit else "not this time"))
            if not hit:
                return
        begin(app, cfg._RNG.choice(rows))

    def begin(app, talk):
        manager_cls = ui.cls_of("ConversationStartManager")
        if manager_cls is None:
            return
        memory["starting"] = True
        arrivals.offer(app, OWNER, APPROACH_PRIORITY)
        changed = state.other_save(app)

        def start():
            memory["starting"] = False
            why = changed() or blocked(app)
            top = arrivals.winner(app)
            if why or top not in (None, OWNER) or talk["npc"] not in bonds.party(app):
                write("conscience: {} keeps it for later ({})".format(talk["npc"], why or "yielded to {}".format(top)))
                arrivals.withdraw(app, OWNER)
                return
            name = ui.character_name(app, talk["npc"])
            put(app, day=ui.game_day(app), due=False, talk=talk)

            def line(call):
                lang = getattr(call, "lang", None) or llm.prompt_language()
                return t(OPENING, _lang=lang, player=showdown.player_name(app, lang), scene=scene_of(app, talk, lang))
            arrivals.opening(app, OWNER, talk["npc"], line, ttl=OPENING_TTL, write=write)
            write("conscience: {} {!r} speaks (stage {}, topic {})".format(
                talk["npc"], name, talk["stage"], talk["topic"]))
            try:
                app.process_choice(manager_cls(app, talk["npc"]), name)
            except Exception:
                ctx.log_exc("crime incentive: a companion cannot start to speak")
                arrivals.cancel_opening(OWNER)
                arrivals.withdraw(app, OWNER)
                put(app, talk=None)

        screen.when_idle(app, start, proceed_on_timeout=True, tag="conscience")

    arrivals.install(ctx, write)
    arrivals.install_opening(ctx, write)
    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), after=arrived, write=write)

    # ---------------------------------------------------- 会話に足す文
    def notes(info):
        app, npc_id = info.get("app") or ui.find_app(), str(info.get("npc_id") or "")
        if app is None or not npc_id:
            return None
        lang = info.get("lang") or llm.prompt_language()
        player = showdown.player_name(app, lang)
        talk = talk_of(app, npc_id)
        scene = scene_of(app, talk, lang) if talk else ""
        if scene:
            name = ui.character_name(app, npc_id)
            if bonds.is_exempt(app, npc_id):
                return t(NOTE_TRADE, _lang=lang, scene=scene, name=name)
            return t(NOTE_TALK, _lang=lang, scene=scene, name=name, player=player) + t(
                NOTE_MAY_LEAVE if leave_allowed(app, talk) else NOTE_NO_LEAVE, _lang=lang)
        fighting = showdown.active(app)
        if fighting is not None and fighting["npc"] == npc_id:
            return None                             # 対決の相手には、対決の筋が知っている行いを書く
        if bonds.parting(app, npc_id) is not None:
            return None                             # 決別した人物には、知っている行いも決別の文が書く
        known = crimes.known_to(app, npc_id) if bonds.was_companion(app, npc_id) \
            else crimes.public(app, area=ui.area_id_of(ui.current_area(app)))
        text = crimes.story(app, known, lang, NOTE_LIMIT)
        return t(NOTE_KNOWN, _lang=lang, player=player, crimes=text) if text else None

    modnpc.install(ctx, write=write)
    modnpc.register(OWNER, modnpc.ANY, notes=notes, write=write)

    # ---------------------------------------------------- 会話の終わりの判定
    def judge(talk):
        app = talk["app"]
        mine = talk_of(app, talk.get("npc_id"))
        if mine is None:
            return None
        lang = talk.get("lang") or llm.prompt_language()
        scene = scene_of(app, mine, lang)
        if not scene:
            return None
        talk["conscience"], talk["conscience_changed"] = mine, state.other_save(app)
        if bonds.is_exempt(app, mine["npc"]):
            return None                             # 感想を話すだけ。`finished` が納得にする
        fields = {"name": talk["name"], "player": talk["player"]}
        leave = t(JUDGE_LEAVE, _lang=lang, **fields) if leave_allowed(app, mine) else ""
        return t(JUDGE, _lang=lang, scene=scene, leave=leave, **fields)

    def settle(talk, answer):
        app, mine = talk["app"], talk.get("conscience")
        if mine is None:
            return
        if talk["conscience_changed"]():
            write("conscience: the judgment of {} is dropped ({})".format(mine["npc"], talk["conscience_changed"]()))
            return
        view = view_of((answer or {}).get(VIEW_FIELD), leave_allowed(app, mine))
        words = str((answer or {}).get(WORDS_FIELD) or "").strip().strip("「」")
        if view is None:
            write("conscience: no judgment for {} ({}); it may come up again".format(mine["npc"], talk["status"]))
            return
        conclude(app, mine, view, words)

    def conclude(app, talk, view, words):
        """受け止め方を控え、画面に出す。離脱ならパーティから外す。"""
        npc_id = talk["npc"]
        why = scene_of(app, talk, llm.prompt_language())     # 話題の文は、受け止め方を控えると引けなくなる
        kept = ACCEPT if view == ACCEPT else RESENT
        if talk.get("topic"):
            bonds.set_topic_view(app, npc_id, talk["topic"], kept, words)
        else:
            bonds.set_view(app, npc_id, talk["stage"], kept, words)
        put(app, talk=None)
        write("conscience: {} -> {} {!r}".format(npc_id, view, words))
        name, changed = ui.character_name(app, npc_id), state.other_save(app)

        def tell():
            if changed():
                write("conscience: {} belongs to another playthrough; nothing to tell".format(npc_id))
                return
            if view != LEAVE:
                screen.say(app, t(ACCEPT_TEXT if view == ACCEPT else RESENT_TEXT, name=name))
                return
            leave(app, talk, words, why)
        screen.when_idle(app, tell, proceed_on_timeout=True, tag="conscience")

    def leave(app, talk, words, why):
        """決別を控え、まだ同行していればパーティから外す。

        会話の中で離れると告げた回は、ゲームが返事と一緒に外し、「パーティから離脱した」も出している。
        """
        npc_id, lang = talk["npc"], llm.prompt_language()
        if not talk.get("topic"):
            rows = [row for row in crimes.rows(app) if row["id"] in (talk.get("ids") or ())]
            why = t(WHY_CRIME, _lang=lang, player=showdown.player_name(app, lang),
                    crimes=" / ".join(row["what"] for row in rows))
        name = ui.character_name(app, npc_id)
        leaked = bonds.leave(app, npc_id, why.strip(), words)
        if bonds.part_company(app, npc_id):
            screen.say(app, t(LEAVE_TEXT, name=name))
        if leaked:
            screen.say(app, t(LEAK_TEXT, name=name))
        screen.paint_party(app)
        write("conscience: {} left; {} crime(s) became a rumor".format(npc_id, len(leaked)))

    talk_summary.install(ctx, write)
    talk_summary.ride(OWNER, ctx, judge, settle, {WORDS_FIELD: str, VIEW_FIELD: str})

    def finished(call):
        """会話が終わった。裏稼業の冒険者は話しただけで済み。判定の無いまま残った控えも、ここで捨てる。"""
        app, npc_id = call.app, str(call.partner or "")
        talk = talk_of(app, npc_id)
        if talk is None:
            return
        if bonds.is_exempt(app, npc_id) and not talk.get("topic"):
            bonds.set_view(app, npc_id, talk["stage"], ACCEPT)
        put(app, talk=None)

    talks.on(OWNER, ctx, (talks.FINISH,), after=finished, write=write)
