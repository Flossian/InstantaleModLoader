# -*- coding: utf-8 -*-
"""親しくなった人が、自分の事情を打ち明けて頼みごとをしてくる。遊び方は DOC.md、控えと決まりは `rules.py`。

流れ:

1. 施設に入ったとき、前の頼みから決めた日数がたっていて、その場（か同行中）に親しい人が居れば、
   裏で事情を1つ書かせる（`write_request`）。きっかけと敵の種類は抽選で決めて渡す
2. 書き上がると、その人がまだ近くに居ればその場で、離れていれば次に会ったときに話しかけてくる（ローダの `approach`）
3. 「頼みを引き受ける」で、事情を添えてゲームに依頼を1つ作らせ（`quest_generation`）、会話を閉じて受注画面を開く
4. 依頼はギルドの掲示板には出さず（`board`）、その人との会話の「頼まれた依頼を受ける」から何度でも開ける。
   その人に会えなくなったら（死んだ・よその街へ移ったなど）、掲示板に出す（`can_meet`）
   片付けた後は普通の依頼と同じ扱いに戻す（街の噂になる）

事情のプロンプトに、禁止する言葉や例・過去の頼みの一覧を書かない。
ローカルのモデルは書いた言葉を引き写し、かえって増えた（VERIFICATION.md §3.194）。
"""
import random

from instantale_modloader import (absences, approach, arrivals, board, choices, confinement, frames, i18n, jobs, llm, loads,
                                  modnpc, npcs, quest_claims, quest_clients, quest_generation, showdown, state as loader_state, ui)

from . import rules

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること）------------------
ASK_EVERY = "30日"             # 頼みごとの間隔

OWNER = "358_personal_requests"
LOG_BASENAME = "personal_requests.log"
STATE_DIRNAME = "personal_requests"
STORE_ATTR = "_instantale_personal_requests"
MANAGER_NAME = "mod_personal_request"
INTERVALS = {"10日": 10, "30日": 30, "90日": 90, "頼まれない": None}
#: 着いた所で話しかける MOD どうしの優先度（`arrivals.offer`）。`300_`（0）より先、`338_` の街の頼み（5）より後。
APPROACH_PRIORITY = 3
ASK_TIMEOUT = 90
ASK_MAX_TOKENS = 1200
#: 片付けた頼み・断った頼みのことを、頼んだ人が会話で知っている日数。
DONE_DAYS, REFUSED_DAYS = 360, 30
#: `QuestChoiceManager` の街の依頼の種類（GAME.md §2.9）。
QUEST_TYPE = "settlement_quest"
QUEST_CHOICE_CLS = "QuestChoiceManager"

_RNG = random.Random()

# ---- 画面の文 ----------------------------------------------------------------
ACCEPT_LABEL = i18n.mark("頼みを引き受ける")
DECLINE_LABEL = i18n.mark("頼みを断る")
OPEN_LABEL = i18n.mark("頼まれた依頼を受ける（話を終える）")
TAKEN_TEXT = i18n.mark("{name}の頼みを引き受けた。")
READY_TEXT = i18n.mark("「{title}」の話がまとまった。")
FAILED_TEXT = i18n.mark("話がまとまらなかった。もう一度引き受ければ、まとめ直す。")
DECLINED_TEXT = i18n.mark("{name}の頼みを断った。")
CLOSED_TEXT = i18n.mark("（今は依頼の話を切り出せない）")
UNTITLED = i18n.mark("名も無い依頼")
#: 会話を閉じるときの記録（会話の要約に残る）。
END_BODY = i18n.mark("頼まれた依頼の話を聞くため、会話を切り上げた")

# ---- 事情を書かせるプロンプト（日本語のまま。日本語でない世界では出力の言語だけ指示する）------
SYSTEM = "あなたはRPGの登場人物が、主人公に打ち明ける個人的な頼みごとを考える担当です。"
PROMPT = (
    "【世界】\n{world}\n\n【人物】\n名前: {name}\n立場: {position}\n紹介: {profile}\n性格: {personality}\n\n"
    "【主人公との間柄】何度か話して打ち解けた冒険者。\n\n"
    "この人物が自分の事情を打ち明け、主人公に解決を頼む。きっかけは「{seed}」。\n"
    "- その人の今の暮らし・仕事・好み・人付き合いから考える。紹介と性格に書かれたことを、頼む理由に1つは使う\n"
    "- 話に出てくる身内・友人・師匠は、みな今も元気に暮らしている。来歴は紹介に書かれたことだけを使う\n"
    "- その人にとっては大事だが、街や世界の一大事ではない、暮らしの中の頼みにする\n"
    "- 主人公が街の外の1か所へ出向き、そこに居る敵を退ければ片付くことにする。"
    "行き先は、頼みの事情に関わりのある、人が使う場所\n"
    "- 敵は{kind}。その場所に居る理由があり、居座られて実際に困っている相手にする\n\n"
    "reason は事情（{long}字まで）、request は頼みたいこと（{short}字まで）、place は行き先、"
    "enemy は敵とそこに居る理由（{short}字まで）。")
#: `(事情の字数, ほかの欄の字数)`。英語は同じ内容で2倍半ほどになる。
LENGTHS = {"ja": (80, 50), "en": (200, 130)}

# ---- ゲームのプロンプトに入る文（リクエストの言語で引く）------------------------
OWNER_POSITION = i18n.mark("「{facility}」の主")
PARTY_POSITION = i18n.mark("{player}と旅をしている仲間")
RESIDENT_POSITION = i18n.mark("{town}の住人")
VISITOR_POSITION = i18n.mark("{town}に居る冒険者")
PLEA = i18n.mark("事情: {reason}。頼みたいこと: {request}。行き先: {place}。そこに居る敵: {enemy}。")
OPENING = i18n.mark("<状況: {facility}に入ってきた{player}に、あなたの方から個人的な頼みがあって声をかけた。{plea}"
                    "{player}に頼む第一声を述べよ。挨拶や様子見だけで終えず、何に困っているかと、"
                    "{player}に何をしてほしいかを、この第一声の中ではっきり言うこと>")
OPENING_PARTY = i18n.mark("<状況: {player}と一緒に{facility}に入ったところで、あなたの方から個人的な頼みを切り出した。{plea}"
                          "{player}に頼む第一声を述べよ。挨拶や様子見だけで終えず、何に困っているかと、"
                          "{player}に何をしてほしいかを、この第一声の中ではっきり言うこと>")
NOTE_ASKING = i18n.mark("【個人の頼み】あなたは{player}に頼みごとをしていて、まだ返事をもらっていない。{plea}"
                        "事情を聞かれたら、知っている範囲で答える。報酬の額や期限を、あなたの方から決めて言わない。")
NOTE_TAKEN = i18n.mark("【個人の頼み】{player}は、あなたの頼みを引き受けてくれた。{plea}まだ片付いていない。")
NOTE_REFUSED = i18n.mark("【個人の頼み】あなたは{player}に頼みごとをしたが、断られた。{plea}"
                         "そのことを責めたり、もう一度頼んだりしない。")
NOTE_DONE = i18n.mark("【個人の頼み】{player}は、あなたの頼みを果たしてくれた。{plea}もう片付いている。"
                      "まだ話していなければ、礼と、そのおかげで自分の暮らしがどうなったかを話す。")
#: 依頼の生成の `area_description` に足す文。
BRIEF = i18n.mark(
    "\n\n【この依頼の発端（最優先で反映すること）】\n"
    "「{name}」が、親しくなった冒険者に個人的な頼みごとをした。\n"
    "{name}の立場: {position}\n{name}の紹介: {profile}\n{plea}\n"
    "- この頼みを片付けることを、そのまま依頼の中身にする。別件を新たに作らない\n"
    "- client_name は必ず「{name}」とする\n"
    "- request_summary は、この頼みを依頼文にしたものとする\n"
    "- client_statement は、{name}がこの事情を語る言葉とする\n"
    "- 舞台は上の行き先、最後に倒す相手は上の敵とする。敵の素性と、そこに居る理由も変えない\n"
    "- 街や世界の一大事に広げない")


def _store():
    return loader_state.process_store(STORE_ATTR, {"worlds": None, "worker": None})


def interval():
    """頼みごとの間隔（日）。頼まれない設定なら None。知らない値は既定。"""
    return INTERVALS.get(ASK_EVERY, INTERVALS["30日"])


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, default=rules.new_bucket,
                                                  normalize=rules.normalize, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="personal requests")
    talker = approach.Approach(ctx, screen, OWNER, priority=APPROACH_PRIORITY, tag="request", write=write)
    memory = {"making": False, "failed": None}
    #: 窓口へ答える頼みの写し（周回の鍵ごと）。窓口は会話の組み立ての最中に聞きに来るので、錠を待たずに読む。
    views = {}
    if ASK_EVERY not in INTERVALS:
        write("WARN unknown ASK_EVERY {!r}; every 30 days".format(ASK_EVERY))

    # ------------------------------------------------------------ 控え
    def save(key, bucket):
        worlds.save(key)
        views[key] = [dict(row) for row in bucket["rows"]]

    def ledger(app):
        """`(周回の鍵, 控え)`。古いセーブを開いた後の巻き戻しと、依頼の行方の反映もここで済ませる。錠の中で呼ぶ。"""
        key = worlds.playthrough(app)
        bucket = worlds.load(key)
        day = ui.game_day(app)
        changed = rules.rewind(bucket, day)
        if changed:
            worlds.hold(key)            # 見ただけで元のセーブに戻せるように、書くのは次のゲームの保存のとき
        if choices.ready(app):                      # ロードの途中は依頼が揃っておらず、消えたのと見分けられない
            for row in rules.rows_of(bucket, rules.TAKEN):
                quest = quest_of(app, row)
                if quest is None:
                    write("request: quest {} of {} is gone; back to waiting for an answer".format(
                        row.get("quest"), row["npc"]))
                    worlds.hold(key)
                    rules.lose_quest(row)
                    changed = True
                elif ui.quest_status(quest) == ui.QUEST_COMPLETED:
                    write("request: {} {!r} is done (quest {})".format(row["npc"], row["name"], row["quest"]))
                    row["status"], row["ended"] = rules.DONE, day
                    changed = True
            for row in rules.rows_of(bucket, rules.DONE):
                # 片付けた日の、片付ける前のセーブを開いた（日付では見分けられない）
                if ui.quest_status(quest_of(app, row)) not in (None, ui.QUEST_COMPLETED):
                    write("request: quest {} of {} is open again (older save)".format(row.get("quest"), row["npc"]))
                    worlds.hold(key)
                    rules.reopen(row)
                    changed = True
        if changed:
            save(key, bucket)
        elif key not in views:
            views[key] = [dict(row) for row in bucket["rows"]]
        return key, bucket

    def on_load(_call):
        """ロードのたびに読み直す。前のセーブに合わせて外した記録を、次に開いたセーブへ持ち越さない。"""
        with worlds.lock:
            worlds.forget()
            views.clear()

    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), after=on_load, write=write)

    def quest_of(app, row):
        """頼みの依頼。無い・別の依頼に置き換わっていれば None（古いセーブを開くと、同じ id が別の依頼に振られる）。"""
        quest = ui.quest_of(app, str(row.get("quest")))
        return quest if quest is not None and ui.quest_value(quest, "quest_title", "") == row.get("title") else None

    def view(app):
        """頼みの写し。まだ読んでいない周回なら、錠が空いていれば読む。"""
        key = worlds.playthrough(app)
        if key not in views and worlds.lock.acquire(blocking=False):
            try:
                views[key] = [dict(row) for row in worlds.load(key)["rows"]]
            finally:
                worlds.lock.release()
        return views.get(key) or []

    def row_of(app, npc_id, *statuses):
        with worlds.lock:
            row = rules.find(ledger(app)[1], npc_id, *statuses)
            return dict(row) if row is not None else None

    # ------------------------------------------------------------ 誰が頼むか
    def party_ids(app):
        return {str(member) for member in ui.party_member_ids(app)} - {"player"}

    def can_meet(app, row):
        """頼んだ人に、依頼の街で会えるか。会えない間は、依頼を掲示板に出す。"""
        npc_id = row["npc"]
        character = ui.character_of(app, npc_id)
        if modnpc.is_hidden(app):
            return True                             # 保存の最中で、居場所が読めない
        if character is None or npcs.is_dead(character):
            return False
        if npc_id in party_ids(app):
            return True
        area = (ui.world_areas(app) or {}).get(str(row.get("area")))
        if area is None:
            return True
        if absences.is_away(app, npc_id):
            return False
        for node in ui.nodes_of(area):
            for facility in ui.facilities_of(node).values():
                present = getattr(facility, "characters", None)
                listed = {str(one) for one in (present if isinstance(present, (list, tuple)) else ())}
                if (npc_id in listed or ui.facility_owner(app, facility)[0] == npc_id) \
                        and approach.is_at(character, facility):
                    return True
        return False

    def people_here(app, facility):
        """いま話せる人物の id。施設に居る人と、同行中の仲間。"""
        owner_id, _owner = ui.facility_owner(app, facility)
        party, found = party_ids(app), []
        present = getattr(facility, "characters", None)
        for npc_id in [owner_id] + list(present if isinstance(present, (list, tuple)) else ()) + sorted(party):
            npc_id = None if npc_id is None else str(npc_id)
            character = ui.character_of(app, npc_id) if npc_id else None
            if character is None or npc_id in found or npcs.is_dead(character):
                continue
            if npc_id in party or (approach.is_at(character, facility) and not absences.is_away(app, npc_id)):
                found.append(npc_id)
        return found

    def may_ask(app, npc_id):
        """頼みごとを打ち明けられる人物か。"""
        character = ui.character_of(app, npc_id)
        row = npcs.player_row(character) or {}
        return (rules.is_close(row.get("conversation_count"), npcs.affinity_value(character))
                and not quest_clients.declined(app, npc_id)[0]
                and not quest_clients.held(app, npc_id, ignore=OWNER)[0]
                and row_of(app, npc_id, rules.TAKEN) is None)

    def position_of(app, npc_id, code):
        facility = ui.current_facility(app)
        town = ui.area_name(app, ui.current_area(app), limit=None)
        if npc_id in party_ids(app):
            return t(PARTY_POSITION, _lang=code, player=showdown.player_name(app, code))
        if str(ui.facility_owner(app, facility)[0]) == npc_id:
            return t(OWNER_POSITION, _lang=code, facility=ui.facility_name(app, facility))
        return t(RESIDENT_POSITION if modnpc.is_unhireable(npc_id) else VISITOR_POSITION, _lang=code, town=town)

    # ------------------------------------------------------------ 施設に入った
    def arrived(call):
        app = call.app
        every, day = interval(), ui.game_day(app) if app is not None else None
        if app is None or every is None or day is None or talker.starting:
            return
        facility = ui.current_facility(app)
        if facility is None or ui.busy_flags(app, on_quest=True) or confinement.why(app)[0]:
            return
        here = people_here(app, facility)
        with worlds.lock:
            waiting = [row["npc"] for row in rules.rows_of(ledger(app)[1], rules.READY)]
        # 用意してから会うまでに、嫌われた・ほかの頼みごとを始めた人は話しかけてこない
        able = [npc_id for npc_id in waiting if npc_id in here and may_ask(app, npc_id)]
        with worlds.lock:
            key, bucket = ledger(app)
            ready = next(iter(rules.rows_of(bucket, rules.READY)), None)
            if ready is not None and ready["npc"] not in able and (
                    day - ready["day"] >= every or npcs.is_dead(ui.character_of(app, ready["npc"]))):
                write("request: {} {!r} was not met; forgot what they wanted".format(ready["npc"], ready["name"]))
                bucket["rows"].remove(ready)
                save(key, bucket)
                ready = None
            ready = dict(ready) if ready is not None else None
            due = rules.is_due(bucket, day, every)
        if ready is not None:
            if ready["npc"] in able:
                speak(app, ready)
            return
        if not due or memory["failed"] == (key, day) or worker.pending() or worker.waiting(key):
            return
        close = [npc_id for npc_id in here if may_ask(app, npc_id)]
        if not close:
            return
        with worlds.lock:
            bucket = worlds.load(key)
            npc_id = rules.pick_person(_RNG, bucket, close)
            seed = rules.pick(_RNG, rules.SEEDS, bucket["seeds"])
        kind = _RNG.choice(rules.KINDS)
        write("request: {} {!r} has something to ask (seed {!r}, enemy {!r}; {} close here)".format(
            npc_id, ui.character_name(app, npc_id), seed, kind, len(close)))
        worker.enqueue({"app": app, "key": key, "npc": npc_id, "seed": seed, "kind": kind, "day": day,
                        "messages": messages_for(app, npc_id, seed, kind), "changed": loader_state.other_save(app)})

    def lengths():
        return t.pick(LENGTHS, _lang=llm.prompt_language())

    def messages_for(app, npc_id, seed, kind):
        character = ui.character_of(app, npc_id)
        long, short = lengths()
        text = PROMPT.format(
            world=ui.world_overview(app) or "（不明）", name=ui.character_name(app, npc_id, limit=None),
            position=position_of(app, npc_id, "ja"), seed=seed, kind=kind, long=long, short=short,
            profile=getattr(character, "profile", None) or "（不明）",
            personality=getattr(character, "personality", None) or "（不明）")
        return llm.add_language_rule([{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}])

    def write_request(job):
        """事情を書かせて控え、その人がまだ近くに居れば話しかけさせる。背景のスレッドで走る。"""
        app, key, npc_id = job["app"], job["key"], job["npc"]
        structure = llm.create_structure(ctx, "ModPersonalRequest", {name: (str, ...) for name in rules.FIELDS},
                                         label="personal request")
        answer = llm.ask(ctx, MANAGER_NAME, job["messages"], timeout=ASK_TIMEOUT, structure=structure,
                         max_tokens=ASK_MAX_TOKENS, label="personal request", write=write) if structure else None
        reason = job["changed"]()
        if reason:
            write("request: dropped what {} wanted ({})".format(npc_id, reason))
            return
        answer = rules.read_answer(answer, lengths())
        if answer is None:
            memory["failed"] = (key, job["day"])    # 施設に入るたびに頼み直さない。日が変わったら試す
            write("request: no usable answer for {}; trying again another day".format(npc_id))
            return
        with worlds.lock:
            bucket = worlds.load(key)
            row = dict(rules.add_ready(bucket, npc_id, ui.character_name(app, npc_id, limit=None),
                                       job["seed"], job["kind"], answer, job["day"]))
            save(key, bucket)
        write("request: {} {!r} wants {!r} / {!r} at {!r} against {!r}".format(
            npc_id, row["name"], row["reason"], row["request"], row["place"], row["enemy"]))
        facility = ui.current_facility(app)
        if facility is not None and npc_id in people_here(app, facility):
            speak(app, row)

    worker = store["worker"] = jobs.rebind(
        store["worker"] or jobs.Worker(ctx, write_request, name="personal_requests", label="personal requests",
                                       write=write, key=lambda job: job["key"]),
        ctx, write_request, write)

    # ------------------------------------------------------------ 声をかける
    def plea_of(row, code):
        return t(PLEA, _lang=code, **{name: row[name] for name in rules.FIELDS})

    def speak(app, row):
        npc_id = row["npc"]
        why = approach.blocked(app)
        if why:
            write("request: {} wants to speak, but {}".format(npc_id, why))
            return

        def still():
            facility = ui.current_facility(app)
            if facility is None or npc_id not in people_here(app, facility):
                return "not here any more"
            if not may_ask(app, npc_id):
                return "not in a position to ask any more"
            return None if row_of(app, npc_id, rules.READY) is not None else "the situation changed"

        def line(call):
            code = getattr(call, "lang", None) or llm.prompt_language()
            return t(OPENING_PARTY if npc_id in party_ids(app) else OPENING, _lang=code, plea=plea_of(row, code),
                     facility=ui.facility_name(app, ui.current_facility(app)), player=showdown.player_name(app, code))

        def asked(_call):
            """第一声が出た。ここで初めて頼まれたと記録する（始められなかった回は、次に会ったときに話しかける）。"""
            with worlds.lock:
                key, bucket = ledger(app)
                kept = rules.find(bucket, npc_id, rules.READY)
                if kept is not None:
                    rules.ask(bucket, kept, ui.game_day(app))
                    save(key, bucket)

        talker.begin(app, npc_id, line, still=still, done=asked)

    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), after=arrived, write=write)

    # ------------------------------------------------------------ 会話の文
    def notes(info):
        app = info.get("app") or ui.find_app()
        npc_id = str(info.get("npc_id") or "")
        if app is None or not npc_id:
            return None
        day = ui.game_day(app)

        def remembered(row):
            since, days = {rules.DONE: (row.get("ended"), DONE_DAYS),
                           rules.REFUSED: (row.get("refused"), REFUSED_DAYS)}.get(row["status"], (None, None))
            return days is None or (frames.is_number(since) and frames.is_number(day) and day - since <= days)

        with worlds.lock:
            row = next((dict(row) for row in reversed(ledger(app)[1]["rows"])
                        if row["npc"] == npc_id and row["status"] != rules.READY and remembered(row)), None)
        if row is None:
            return None
        code = info.get("lang") or llm.prompt_language()
        text = {rules.ASKED: NOTE_ASKING, rules.TAKEN: NOTE_TAKEN, rules.DONE: NOTE_DONE,
                rules.REFUSED: NOTE_REFUSED}[row["status"]]
        return t(text, _lang=code, player=showdown.player_name(app, code), plea=plea_of(row, code))

    modnpc.install(ctx, write=write)
    modnpc.register(OWNER, modnpc.ANY, notes=notes, write=write)

    # ------------------------------------------------------------ 選択肢
    def offer(app, view_):
        """頼んできた人との会話に出す選択肢（窓口 `choices` の `offer`）。"""
        npc_id = getattr(view_, "partner", None)
        if npc_id is None or confinement.why(app)[0] or memory["making"]:
            return None
        row = row_of(app, npc_id, rules.ASKED, rules.TAKEN)
        if row is None:
            return None
        if row["status"] == rules.ASKED:
            if ui.current_quest_id(app) is not None:
                return None                         # 依頼の最中は、受注画面を開けない
            buttons = [(ACCEPT_LABEL, accept), (DECLINE_LABEL, decline)]
        elif row.get("area") == str(ui.area_id_of(ui.current_area(app))) and ui.current_quest_id(app) is None:
            buttons = [(OPEN_LABEL, open_again)]
        else:
            return None                             # 依頼は頼まれた街で受ける（帰る先がその街になる）

        def button(label, handler):
            def press(app):
                write("request: pressed {!r} to {}".format(label, npc_id))
                screen.run_phase(app, label, handler, str(npc_id), busy_off_on_error=True, on_error=choices.repaint)
            return choices.Choice(label, place=choices.before("ConversationEndManager"), on_press=press)
        return [button(t(label), handler) for label, handler in buttons]

    def accept(app, npc_id):
        row = row_of(app, npc_id, rules.ASKED)
        if row is None or memory["making"]:
            choices.repaint(app)
            return
        changed = loader_state.other_save(app)
        name = ui.character_name(app, npc_id, limit=None)
        code = llm.prompt_language()
        memory["making"] = True
        try:
            screen.say(app, t(TAKEN_TEXT, name=name))
            screen.busy_on(app)
            brief = t(BRIEF, _lang=code, name=name, position=position_of(app, npc_id, code), plea=plea_of(row, code),
                      profile=getattr(ui.character_of(app, npc_id), "profile", None) or "-")
            quest_id = quest_generation.make(app, OWNER, ctx, brief=brief, tag="request", write=write)
        finally:
            memory["making"] = False
        if changed():
            screen.busy_leave(app)
            return
        if quest_id is None:
            write("request: no quest was made for {}".format(npc_id))
            screen.busy_off(app)
            screen.when_idle(app, lambda: screen.say(app, t(FAILED_TEXT)), cancel_if=changed, proceed_on_timeout=True,
                             tag="request")
            choices.repaint(app)
            return
        ui.set_quest_value(app, quest_id, "client_name", name, on_error=lambda msg: write("WARN request: " + msg))
        title = ui.quest_value(ui.quest_of(app, quest_id), "quest_title", "")
        with worlds.lock:
            key, bucket = ledger(app)
            kept = rules.find(bucket, npc_id, rules.ASKED)
            if kept is not None:
                area = ui.current_area(app)
                rules.take(kept, quest_id, title, ui.area_id_of(area), ui.area_name(app, area, limit=None),
                           ui.game_day(app))
                save(key, bucket)
        write("request: {} {!r} -> quest {} {!r}".format(npc_id, name, quest_id, title))
        screen.say(app, t(READY_TEXT, title=title or t(UNTITLED)))
        open_quest(app, quest_id, title)

    def open_again(app, npc_id):
        row = row_of(app, npc_id, rules.TAKEN)
        if row is None:
            choices.repaint(app)
            return
        open_quest(app, row["quest"], row.get("title"))

    def open_quest(app, quest_id, title):
        """会話を閉じて、ゲームの受注画面（「受ける」「やめとく」）を開く。"""
        changed = loader_state.other_save(app)
        lang = i18n.context().world

        def failed(why):
            write("request: cannot open quest {} ({})".format(quest_id, why))
            if changed():
                screen.busy_leave(app)
                return
            screen.busy_off(app)
            screen.say(app, t(CLOSED_TEXT))
            choices.repaint(app)

        def show(app):
            if changed():
                screen.busy_leave(app)
                return
            try:
                manager = ui.cls_of(QUEST_CHOICE_CLS)(app, QUEST_TYPE, str(quest_id))
            except Exception:
                ctx.log_exc("personal requests: cannot build the quest screen")
                failed("no quest screen")
                return
            screen.busy_off(app, restore=False)
            screen.start_phase(app, manager, title or t(UNTITLED))

        if not screen.is_busy():
            screen.busy_on(app)
        entry = ui.find_spec_button(getattr(app, "buttons", None), "ConversationEndManager")
        if entry is None:
            failed("no button to end the talk")
            return
        screen.end_conversation(app, entry, show, end_text=i18n.action_text(t(END_BODY, _lang=lang), lang),
                                on_abort=failed, tag="request")

    def decline(app, npc_id):
        with worlds.lock:
            key, bucket = ledger(app)
            row = rules.find(bucket, npc_id, rules.ASKED)
            if row is not None:
                row["status"], row["refused"] = rules.REFUSED, ui.game_day(app)
                save(key, bucket)
        if row is not None:
            write("request: {} was turned down".format(npc_id))
            screen.say(app, t(DECLINED_TEXT, name=ui.character_name(app, npc_id, limit=None)))
        choices.repaint(app)

    # ------------------------------------------------------------ ギルドの掲示板に出さない
    def unfinished(app):
        """まだ片付いていない頼み。"""
        return [row for row in view(app) if row["status"] == rules.TAKEN
                and ui.quest_status(quest_of(app, row)) not in (None, ui.QUEST_COMPLETED)]

    def hidden(app):
        """掲示板に出さない依頼の id。片付けた後と、頼んだ人に会えない間は隠さない。"""
        return [row["quest"] for row in unfinished(app) if can_meet(app, row)]

    def hide_from_board(app, buttons):
        if not isinstance(buttons, list) \
                or not any(ui.spec_cls_name(entry) == QUEST_CHOICE_CLS for entry in buttons):
            return
        ours = set(hidden(app))
        for entry in list(buttons):
            args = ui.spec_args(entry) if ui.spec_cls_name(entry) == QUEST_CHOICE_CLS else None
            # ストーリークエストは街の依頼と id が重なる（GAME.md §2.9）
            if args and len(args) >= 2 and args[0] == QUEST_TYPE and str(args[1]) in ours:
                buttons.remove(entry)

    @ctx.wrap("__main__:DisplayQuestChoice.get_active_quest_count", required=False, safe=True)
    def active_quest_count(orig, self, *args, **kwargs):
        """掲示板から隠した分を未完了の数から引く（引かないと「クエストを探す」が出ない。`336_` と同じ）。"""
        result = orig(self, *args, **kwargs)
        app = getattr(self, "app", None) or ui.find_app()
        if isinstance(result, bool) or not isinstance(result, int) or app is None:
            return result
        here = str(ui.area_id_of(ui.current_area(app)))
        ours = set(hidden(app))
        return max(0, result - sum(row.get("area") == here for row in view(app)
                                   if row["status"] == rules.TAKEN and row["quest"] in ours))

    board.declare_kept_off(OWNER, ctx, hidden, secret=False)
    # 掲示板に出している間も、ほかの冒険者には片付けさせない
    quest_claims.declare_reserved(OWNER, ctx, lambda app: [row["quest"] for row in unfinished(app)])
    quest_clients.declare(OWNER, ctx, lambda app: [
        {"quest": row["quest"], "npc_id": row["npc"], "npc_name": row["name"]}
        for row in view(app) if row["status"] in (rules.TAKEN, rules.DONE) and quest_of(app, row) is not None])
    # 依頼を掲示板に出している間は、その人との会話から別の依頼を作ってよい
    quest_clients.hold(OWNER, ctx, lambda app, npc_id: "a personal request" if any(
        row["npc"] == npc_id and (row["status"] == rules.ASKED or (row["status"] == rules.TAKEN and can_meet(app, row)))
        for row in view(app)) else None)
    quest_generation.install(ctx, write)
    choices.provide(ctx, screen, offer=offer, refresh=hide_from_board)

    ctx.log("personal requests: every {} (state {})".format(ASK_EVERY, worlds.dir_path()))
