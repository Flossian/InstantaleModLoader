# -*- coding: utf-8 -*-
"""裏稼業の冒険者。裏の事務所で、犯罪の仕事を専門に引き受ける冒険者を雇う。仕様は DOC.md「裏稼業の冒険者」。

決めた仕様（2026-12-24）:
- 事務所ごとに3人まで（雇っている人も数える）。空きがあれば「口利きを頼む」で1人作り、「帰ってもらう」で空ける
- 素性は訳あり・組織の者・玄人の3つで、効果が違う（数と文は `outlaw_rules`）
- 表示方法は設定 `OUTLAW_VIEW` で選ぶ。通常の一覧（ギルドの「冒険者達と話す」と同じ形で、名前に得意分野を足すだけ）と、
  詳細の画面（`outlaw_window`）。雇い方はどちらもゲームの会話の「雇いたい」
- 通常の一覧では素性と効果が雇う前に見えないので、会話を始めたときに本文へ1行出す

作り方は `cellmate` と同じ（ローダの `modnpc.create` で雇える ModNPC にする。セーブにも世界の骨格にも書かない）。
持ち主の名乗りも同じ（`cellmate.OWNER`）で、ロードで戻す `modnpc.adopt` は `cellmate` が1回呼ぶ。
ギルドの冒険者の名簿（`adventurer_npcs`）には載せない。雇うとゲームが名簿に足すことがあるので、
そのギルドに居る人を除いて、ギルドの一覧からも外す（`hide_from_guild`）。
別れた人の居場所はゲームとほかの MOD（`348_`）が決めた所のままにし、事務所の一覧を開いたときに
事務所へ戻す（`bring_back`）。
ゲームが立ち絵を描くのは初めて話したときなので、詳細の画面を開いている間に裏で先に描く（`imagegen.draw_portrait`）。
控えは `state\\crime_overhaul\\<世界×主人公>.json` の `outlaws`
（{id: {name, kind, job, look, area, office, pitch, creed, manner, secret, traits}}）。
"""

import os
import shutil
import sys

from instantale_modloader import choices, expressions, frames, i18n, imagegen, jobs, llm, modnpc, npcs, state, talks, ui

from . import cellmate, common, naming, office, outlaw_rules as rules

t = i18n.translator(__file__)

MANAGER_NAME = "mod_crime_outlaw"
OWNER = cellmate.OWNER
COMPOSE_TIMEOUT = 90.0
COMPOSE_MAX_TOKENS = 1200
LIST_SCREEN = "outlaws"
DISMISS_SCREEN = "outlaw dismiss"
CONVERSATION_SPEC = "ConversationStartManager"
END_SPEC = "ConversationEndManager"

ENTRY_LABEL = i18n.mark("裏稼業の冒険者")
SEARCH_LABEL = i18n.mark("口利きを頼む")
DISMISS_LABEL = i18n.mark("帰ってもらう")
DISMISS_ASK = i18n.mark("帰ってもらうと、{name}には二度と会えない。よいか？")
DISMISS_YES = i18n.mark("ああ、帰ってもらおう")
DISMISS_NO = i18n.mark("やめておく")
DISMISS_FAILED = i18n.mark("（今は切り出せない）")
DISMISSED_TEXT = i18n.mark("{name}は席を立ち、振り返らずに出ていった。")
#: 会話を閉じるときにゲームへ渡す end_text の本文（会話の要約に残る。`348_` と同じ）。
END_BODY = i18n.mark("{name}に、雇わないと告げて帰ってもらった")
SEARCHING_TEXT = i18n.mark("{broker}が奥へ声をかけ、仕事を探している者を呼びにやらせた……")
CAME_TEXT = i18n.mark("{name}が事務所に現れた。\n「{pitch}」")
CAME_PLAIN = i18n.mark("{name}が事務所に現れた。")
NOBODY_TEXT = i18n.mark("「今は回せる奴がいない」")
BROKER_FALLBACK = i18n.mark("事務所の主")
#: 雇い賃の目安（詳細の画面）。通貨の呼び名は `ui.rewrite_coins` が替える。
PRICE_TEXT = i18n.mark("{price}ゴールド")


def label_of(member, level):
    """通常の一覧のボタン。ギルドの一覧と同じ「名前 Lv」の下に、得意分野を1行足す。"""
    return t(rules.LIST_LABEL, name=member.get("name"), level=level, job=rules.job_name(member.get("job")))


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg
    #: `talking` は一覧か詳細の画面から始めた会話の相手（会話が終わったらそこへ戻す）、`from_window` はそのうち詳細の画面から始めた相手、
    #: `recruiting` / `leaving` は二重に走らせないため、`window` は開いている詳細の画面、`faceless` はそこで顔の無い人の id。
    memory = {"talking": None, "from_window": None, "recruiting": False, "leaving": False, "window": None,
              "faceless": []}

    # ---------------------------------------------------- 控え
    def book(app):
        """`(周回の鍵, {id: 控え})`。書き換えたら `worlds.save` すること（錠は呼び側）。"""
        playthrough = worlds.playthrough(app)
        bucket = worlds.load(playthrough)
        found = bucket.get("outlaws")
        if not isinstance(found, dict):
            found = bucket["outlaws"] = {}
        return playthrough, found

    def member_of(app, npc_id):
        """その id の控えの写し。裏稼業の冒険者でなければ None。"""
        if app is None or not npc_id:
            return None
        with worlds.lock:
            member = book(app)[1].get(str(npc_id))
            return dict(member) if isinstance(member, dict) else None

    def forget(app, npc_id):
        with worlds.lock:
            playthrough, found = book(app)
            if found.pop(str(npc_id), None) is not None:
                worlds.save(playthrough)

    def in_party(app, npc_id):
        return str(npc_id) in [str(member) for member in ui.party_member_ids(app)]

    def along(app):
        """いま連れている裏稼業の冒険者の控え（ほかの機能が効果を引く口。`env.outlaws_along`）。"""
        if not cfg.OUTLAW_ENABLED or app is None:
            return []
        found = [member_of(app, npc_id) for npc_id in ui.party_member_ids(app)]
        return [member for member in found if member is not None]

    def members_of(app, area_id, office_id):
        """その事務所に出入りする人 `[(id, 控え, 人物)]`（雇っている人も）。死んだ人はここで片付ける（`clear_dead`）。

        人物が世界に居ない控えは数えないだけで残す（ロードの途中は人物が揃っていない）。
        """
        with worlds.lock:
            rows = [(str(npc_id), dict(member)) for npc_id, member in book(app)[1].items()
                    if isinstance(member, dict) and member.get("area") == str(area_id)
                    and member.get("office") == str(office_id)]
        out = []
        for npc_id, member in rows:
            character = ui.character_of(app, npc_id)
            if character is None:
                continue
            if npcs.is_dead(character):
                clear_dead(app, npc_id, member)
                continue
            out.append((npc_id, member, character))
        return out

    def clear_dead(app, npc_id, member):
        """死んだ人を世界から外し、控えと立ち絵を捨てる。

        まだパーティに居る・会話や戦闘の最中なら、画面が使っているので次に開いたときに回す（席は数えないので空く）。
        """
        if in_party(app, npc_id) or ui.busy_flags(app):
            return
        write("outlaws: {} {!r} is dead; the seat is free".format(npc_id, member.get("name")))
        modnpc.unregister(OWNER, npc_id, app=app, write=write)
        forget(app, npc_id)
        drop_pictures(app, state.world_key(app), member.get("name"))

    def office_here(app):
        """いま居る裏の事務所の `(施設, 土地の id, 施設の id)`。事務所でなければ None。"""
        facility = env.current_facility(app)
        if ui.facility_type_of(facility) != office.OFFICE_FACILITY_TYPE:
            return None
        area_id, office_id = ui.area_id_of(ui.current_area(app)), getattr(facility, "id", None)
        if not area_id or office_id in (None, ""):
            return None
        return facility, str(area_id), str(office_id)

    def waiting(app, found):
        """事務所で雇い主を待っている人（雇っている人を除く）。"""
        return [row for row in members_of(app, found[1], found[2]) if not in_party(app, row[0])]

    def bring_back(app, found):
        """別れてよそ（隣町のギルドなど）に居る人を、事務所へ戻す。"""
        for npc_id, member, character in waiting(app, found):
            if getattr(character, "location", None) is not found[0]:
                write("outlaws: {} {!r} is back at the office".format(npc_id, member.get("name")))
                modnpc.settle(app, npc_id, found[1], found[2], write=write)

    def broker_name(app, facility):
        name = getattr(ui.facility_owner(app, facility)[1], "name", None)
        return name if isinstance(name, str) and name else t(BROKER_FALLBACK)

    # ---------------------------------------------------- 1人作る
    def birthplaces(app, area_id):
        """出身に選べる土地 `(今いる土地, ほかの町や村の並び)`。項目の形は `rules.draw_origin`。"""
        rows = []
        for key, area in ui.world_areas(app).items():
            name = frames.attr(area, "name", None)
            size = ui.area_size(app, key)      # 実行時の土地は種類を持たない。依頼のダンジョンを外す
            if isinstance(name, str) and name and size and size != npcs.DUNGEON_SIZE:
                rows.append({"area": str(key), "name": name,
                             "notes": npcs.clean_text(npcs.area_notes(area), None) or naming.NO_RECORD})
        return (next((row for row in rows if row["area"] == str(area_id)), {}),
                [row for row in rows if row["area"] != str(area_id)])

    def compose(app, area, difficulty, plan):
        """1人ぶんの項目と、控えに持つ文。書けなければ `(None, None)`。"""
        lang = llm.output_language()
        limits = t.pick(rules.TEXT_LIMITS, _lang=lang)
        origin = plan["origin"]
        home = ui.world_areas(app).get(origin["area"]) if origin["key"] == rules.TOWN else None
        name = naming.choose(ctx, app, home or area, plan["look_ja"], rng=cfg._RNG, lang=lang, limit=limits["name"],
                             manager_name=MANAGER_NAME, label="outlaw", write=write, rootless=origin["key"] == rules.ROOTLESS)
        if not name:
            return None, None
        structure = llm.create_structure(ctx, "ModOutlaw", {key: (str, ...) for key in rules.ANSWER_FIELDS}, label="outlaw")
        prompt = rules.build_prompt(plan, name=name, difficulty=difficulty, lang=lang, **naming.place_of(app, area, lang))
        data = llm.ask(ctx, MANAGER_NAME, llm.add_language_rule([{"role": "user", "content": prompt}], lang),
                       timeout=COMPOSE_TIMEOUT, structure=structure, max_tokens=COMPOSE_MAX_TOKENS,
                       label="outlaw", write=write)
        if not isinstance(data, dict):
            return None, None
        fields = {key: npcs.clean_text(data.get(key), limits[key])
                  for key in ("profile", "personality", "speech_style", "look_description")}
        fields.update(name=name, category=plan["look"], look=rules.look_tokens(plan),
                      job="adventure", age=20, experience_level=npcs.exp_level(difficulty),
                      relationship=modnpc.default_relationship())
        kept = {"kind": plan["kind"], "job": plan["job"], "look": plan["look"], "selfish": True,
                "origin": {key: value for key, value in origin.items() if key != "notes"},
                "pitch": rules.tidy_line(data.get("pitch")), "creed": rules.tidy_line(data.get("creed")),
                "manner": rules.tidy_line(data.get("manner")), "traits": {key: plan[key] for key in rules.TRAIT_KEYS},
                "secret": npcs.clean_text(data.get("secret"), limits["secret"])}
        return fields, kept

    def make_one(app, found, changed):
        """1人作って事務所に置く。作れたら控え、作れなければ None。

        `changed` は `state.other_save`。項目を書かせる間に別のセーブが開かれていたら、何も置かない。
        詳細生成の間なら、置いた人は前のセーブの控えに残る（詳細は最初の会話の前にゲームが作る）。
        """
        _facility, area_id, office_id = found
        area = ui.current_area(app)
        difficulty = min(cellmate.DIFFICULTY_MAX, max(0, int(env.area_difficulty(app) or 0)))
        here, towns = birthplaces(app, area_id)
        plan = rules.draw(cfg._RNG, [member for _id, member, _c in members_of(app, area_id, office_id)], here, towns)
        fields, kept = compose(app, area, difficulty, plan)
        if changed():
            return None
        if fields is None:
            write("outlaws: the LLM gave no usable person")
            return None
        npc_id = modnpc.create(app, OWNER, fields, area_id, office_id, enrolled=False,
                               config={"level_of_detail": 1, "difficulty_level": difficulty}, write=write)
        if npc_id is None:
            write("outlaws: modnpc.create failed")
            return None
        # 名前は生まれた後のもの（`120_` が既存の人物と重なる名前を改名する）
        member = dict(kept, name=ui.character_name(app, npc_id, limit=None, fallback=fields["name"]),
                      area=area_id, office=office_id)
        with worlds.lock:
            playthrough, people = book(app)
            people[str(npc_id)] = member
            worlds.save(playthrough)
        character = ui.character_of(app, npc_id)
        detail = getattr(app, "generate_npc_detail", None)
        if character is not None and callable(detail):
            try:
                detail(character)       # HP・スキル・立ち絵（埋めないまま戦闘に出すと落ちる。GAME.md §2.23）
                if changed():
                    return None
                modnpc.snapshot_all(app, write=write)
            except Exception:
                ctx.log_exc("crime incentive: generate_npc_detail failed for the outlaw")
        write("outlaws: {} {!r} ({} / {}, from {}) came to office {}/{} (difficulty {}, Lv {})".format(
            npc_id, member["name"], member["kind"], member["job"],
            member["origin"].get("name") or member["origin"]["key"], area_id, office_id, difficulty,
            fields["experience_level"]))
        return member

    def recruit(app):
        """「口利きを頼む」。ゲームのワーカースレッドの中で最後までやる（`office.search_job` と同じ）。"""
        found = office_here(app)
        if found is None or len(members_of(app, found[1], found[2])) >= rules.MEMBERS_MAX:
            screen.when_idle(app, lambda: show(app), proceed_on_timeout=True, tag="outlaws")
            return
        changed = state.other_save(app)
        screen.busy_on(app)
        screen.say(app, t(SEARCHING_TEXT, broker=broker_name(app, found[0])))
        try:
            member = make_one(app, found, changed)
        except Exception:
            ctx.log_exc("crime incentive: cannot make the outlaw")
            member = None
        if changed():
            write("outlaws: the new outlaw is dropped ({})".format(changed()))
            screen.busy_leave(app)
            return
        screen.busy_off(app, restore=False)
        if member is None:
            screen.say(app, t(NOBODY_TEXT))
        else:
            screen.say(app, t(CAME_TEXT, name=member["name"], pitch=member["pitch"]) if member.get("pitch")
                       else t(CAME_PLAIN, name=member["name"]))
        screen.when_idle(app, lambda: show_again(app), proceed_on_timeout=True, tag="outlaws")

    def show_again(app):
        """呼び終えた後に出し直す。詳細の画面は後ろの選択肢を組み直さないので、待機表示の「...」をここで塗り直す。"""
        if windowed():
            choices.repaint(app)
        show(app)

    def press_search(app):
        if memory["recruiting"]:
            return None
        write("pressed {!r}".format(SEARCH_LABEL))
        screen.run_phase(app, t(SEARCH_LABEL), recruit, label="calling an outlaw", acting=(memory, "recruiting"),
                         busy_off_on_error=True)
        return None

    # ---------------------------------------------------- 一覧と詳細の画面
    def windowed():
        """詳細の画面で出すか。知らない値は通常の一覧として扱い、記録に残す。"""
        view = cfg.OUTLAW_VIEW
        if view not in (rules.VIEW_LIST, rules.VIEW_WINDOW):
            write("WARN outlaws: unknown OUTLAW_VIEW {!r}; using the list".format(view))
        return view == rules.VIEW_WINDOW

    def show(app):
        """裏稼業の冒険者を、設定の表示方法で出す（メインスレッドから呼ぶ）。事務所を離れていたら何もしない。"""
        found = office_here(app)
        if found is None or getattr(app, "in_conversation", False):
            choices.repaint(app)
            return
        bring_back(app, found)
        if windowed() and open_window(app):
            return
        env.open_screen(app, LIST_SCREEN, {})

    def list_screen(app, view, _data):
        """通常の一覧（窓口の MOD だけの画面）。並びはギルドの一覧と同じで、最後が「やめる」。"""
        found = office_here(app)
        if found is None or not common.is_facility_screen(view.buttons):
            return None
        out = [choices.Choice(label_of(member, getattr(character, "experience_level", "?")),
                              on_press=lambda app, npc_id=npc_id: talk(app, npc_id))
               for npc_id, member, character in waiting(app, found)]
        if len(members_of(app, found[1], found[2])) < rules.MEMBERS_MAX:
            out.append(choices.Choice(t(SEARCH_LABEL), on_press=press_search))
        out.append(choices.Choice(i18n.game(office.BACK_LABEL), on_press=close_list))
        return out

    def close_list(app):
        env.close_screen(app)
        return None

    def talk(app, npc_id, from_window=False):
        """その人との会話を始める（ゲームの会話。雇うのは会話の「雇いたい」）。"""
        cls, member = ui.cls_of(CONVERSATION_SPEC), member_of(app, npc_id)
        if cls is None or member is None:
            write("WARN outlaws: cannot talk to {} ({})".format(npc_id, member))
            choices.repaint(app)
            return None
        # 会話の始まりの知らせ（`conversation_start`）は、組んだ時点で来る
        memory["talking"] = npc_id
        memory["from_window"] = npc_id if from_window else None
        try:
            phase = cls(app, npc_id)
        except Exception:
            memory["talking"] = memory["from_window"] = None
            ctx.log_exc("crime incentive: cannot build the conversation with the outlaw")
            choices.repaint(app)
            return None
        # 会話を始めるとゲームが選択肢を控えるので、先に事務所の選択肢へ戻しておく
        game = choices.game_buttons(app)
        env.close_screen(app, repaint=False)
        app.buttons = game
        write("outlaws: talk with {} ({!r})".format(npc_id, member.get("name")))
        screen.start_phase(app, phase, member.get("name") or "")
        return None

    def price_of(character, kind):
        """雇い賃の目安。相場が引けなければ None。"""
        table = getattr(sys.modules.get(common.FUNCTIONS_MODULE), "get_npc_employ_price", None)
        config = getattr(character, "config", None)
        level = config.get("difficulty_level") if isinstance(config, dict) else None
        if not callable(table) or isinstance(level, bool) or not isinstance(level, int):
            return None
        try:
            return rules.hire_price(table(level), kind, cfg)
        except Exception:
            ctx.log_exc("crime incentive: cannot read the price of the outlaw")
            return None

    def face_of(app, character):
        """顔の絵のパス。まだ描かれていなければ None。"""
        images = getattr(character, "image_src", None)
        path = images.get("face") if isinstance(images, dict) else None
        if not path:
            path = (imagegen.portrait_files(state.world_key(app), getattr(character, "name", None)) or {}).get("face")
        return path

    def draw_faces(_job):
        """顔の無い人の立ち絵を1枚ずつ描く（裏のスレッド）。画面が閉じれば `faceless` が空になり、そこで止まる。"""
        while memory["faceless"] and not ctx.superseded():
            npc_id, app = memory["faceless"][0], ui.find_app()
            character = ui.character_of(app, npc_id)
            files, name, world = None, getattr(character, "name", None), state.world_key(app)
            try:
                if character is not None:
                    files = imagegen.draw_portrait(world, name, character.category, character.look)
            except Exception:
                ctx.log_exc("crime incentive: cannot draw the portrait of the outlaw")     # 残りの人は描く
            finally:
                write("outlaws: the portrait of {!r}: {}".format(name, "ready" if files else "WARN could not draw"))
                memory["faceless"] = [other for other in memory["faceless"] if other != npc_id]
                screen.schedule(lambda npc_id=npc_id, path=(files or {}).get("face"): show_face(npc_id, path))
            if files and member_of(app, npc_id) is None:
                drop_pictures(app, world, name)     # 描いている間に帰ってもらった

    def show_face(npc_id, path):
        view = memory["window"]
        if view is not None:
            view.set_face(npc_id, path)

    def drop_pictures(app, world, name):
        """帰ってもらった人・死んだ人の立ち絵のフォルダを消す（呼ぶたびに増え続けないように）。同じ名前の人が居れば残す。"""
        folder = expressions.character_dir(world, name)
        people = getattr(getattr(app, "world", None), "characters", None) or {}
        if not folder or os.path.basename(folder) != name or not os.path.isdir(folder) \
                or any(getattr(other, "name", None) == name for other in list(people.values())):
            return
        try:
            shutil.rmtree(folder)
            write("outlaws: removed the pictures of {!r}".format(name))
        except OSError:
            ctx.log_exc("crime incentive: cannot remove the pictures of the outlaw")

    def window_model(app, found):
        """詳細の画面に出す中身（`outlaw_window` が描く）。"""
        cards = []
        people = members_of(app, found[1], found[2])
        for npc_id, member, character in people:
            price = price_of(character, member["kind"])
            face = face_of(app, character)
            cards.append({
                "id": npc_id, "name": member["name"], "kind": rules.kind_name(member["kind"]),
                "level": getattr(character, "experience_level", None),
                "face": face, "drawing": not face and imagegen.creature_module() is not None,
                "price": ui.rewrite_coins(t(PRICE_TEXT, price=ui.money(price))) if price is not None else "",
                "pitch": member.get("pitch") or "", "job": rules.job_name(member["job"]),
                "job_note": rules.skill_note(member["kind"], cfg), "creed": member.get("creed") or "",
                # 人柄の一文が無い頃に作った人には、性格の文を出す
                "manner": member.get("manner") or rules.tidy_line(getattr(character, "personality", None)),
                "profile": getattr(character, "profile", None) or "",
                "effects": rules.effect_lines(member["kind"], cfg), "hired": in_party(app, npc_id)})
        return {"title": t(ENTRY_LABEL), "place": ui.facility_name(app, found[0], limit=None),
                "broker": broker_name(app, found[0]), "count": len(people), "max": rules.MEMBERS_MAX, "cards": cards}

    def open_window(app):
        """詳細の画面を開く。開けなければ偽（通常の一覧に落とす）。"""
        close_window()
        box = {}

        def dismissed():
            if memory["window"] is box.get("view"):
                memory["window"], memory["faceless"] = None, []
        try:
            from . import outlaw_window
            model = window_model(app, office_here(app))
            box["view"] = outlaw_window.open_window(
                app, model, on_talk=lambda npc_id: talk(app, npc_id, from_window=True),
                on_dismiss_person=lambda npc_id: send_away(app, npc_id), on_search=lambda: press_search(app),
                on_close=dismissed, log_exc=ctx.log_exc)
        except Exception:
            ctx.log_exc("crime incentive: cannot open the outlaws window")
            return False
        memory["window"] = box["view"]
        memory["faceless"] = [card["id"] for card in model["cards"] if card["drawing"]]
        if memory["faceless"]:
            painter.enqueue({})
        write("outlaws: opened the window")
        return True

    def close_window():
        view, memory["window"] = memory["window"], None
        if view is not None:
            try:
                view.dismiss()
            except Exception:
                ctx.log_exc("crime incentive: cannot close the outlaws window")

    # ---------------------------------------------------- 帰ってもらう
    def can_send_away(app, npc_id):
        """帰ってもらえる相手か（待っている人だけ。雇っている間は出さない）。"""
        found, member = office_here(app), member_of(app, npc_id)
        return found is not None and member is not None and not in_party(app, npc_id) \
            and (member.get("area"), member.get("office")) == found[1:]

    def send_away(app, npc_id):
        """世界から外して控えを捨て、一覧（詳細の画面）を出し直す。"""
        member = member_of(app, npc_id)
        if member is None or not can_send_away(app, npc_id):
            write("outlaws: cannot send {} away now".format(npc_id))
            screen.say(app, t(DISMISS_FAILED))
            show(app)
            return
        modnpc.unregister(OWNER, npc_id, app=app, write=write)
        forget(app, npc_id)
        write("outlaws: sent {} {!r} away".format(npc_id, member.get("name")))
        drop_pictures(app, state.world_key(app), member.get("name"))
        screen.say(app, t(DISMISSED_TEXT, name=member.get("name")))
        try:
            app.save_game()
        except Exception:
            ctx.log_exc("crime incentive: cannot save after sending the outlaw away")
        show(app)

    def press_dismiss(app, npc_id):
        member = member_of(app, npc_id)
        if member is not None:
            env.open_screen(app, DISMISS_SCREEN, {"npc": npc_id})
            screen.say(app, t(DISMISS_ASK, name=member.get("name")))
        return None

    def dismiss_screen(app, view, data):
        """会話の中の確認の画面。その人との会話でなくなったら閉じる。"""
        npc_id = (data or {}).get("npc")
        if not npc_id or view.partner != npc_id or not can_send_away(app, npc_id):
            return None
        return [choices.Choice(t(DISMISS_YES), on_press=lambda app: leave_talk(app, npc_id)),
                choices.Choice(t(DISMISS_NO), on_press=close_list)]

    def leave_talk(app, npc_id):
        """会話をゲームの経路で閉じてから帰ってもらう（閉じずに外すと立ち絵が残る。GAME.md §2.5）。"""
        if memory["leaving"]:
            return None
        memory["leaving"] = True
        member = member_of(app, npc_id) or {}
        _partner, end_entry = ui.conversation_partner(choices.game_buttons(app))
        env.close_screen(app, repaint=False)
        lang = i18n.context().world

        def finish(app):
            memory["leaving"] = False
            send_away(app, npc_id)

        def abort(_reason):
            memory["leaving"] = False
            screen.say(app, t(DISMISS_FAILED))
            choices.repaint(app)
        memory["talking"] = memory["from_window"] = None    # 一覧へは `send_away` が戻す
        try:
            screen.end_conversation(app, end_entry, finish, on_abort=abort, tag="outlaw leaves",
                                    end_text=i18n.action_text(t(END_BODY, name=member.get("name"), _lang=lang), lang))
        except Exception:
            ctx.log_exc("crime incentive: cannot end the talk with the outlaw")
            abort("raised")
        return None

    # ---------------------------------------------------- 選択肢
    def offer(app, view):
        """事務所の最初の画面に「裏稼業の冒険者」、待っている人との会話に「帰ってもらう」を足す。"""
        if not cfg.OUTLAW_ENABLED:
            return None
        if view.partner is not None:
            if memory["leaving"] or not can_send_away(app, view.partner):
                return None
            return [choices.Choice(t(DISMISS_LABEL), place=choices.before(END_SPEC),
                                   on_press=lambda app, npc_id=view.partner: press_dismiss(app, npc_id))]
        if not common.is_facility_screen(view.buttons) or getattr(app, "in_conversation", False) \
                or office_here(app) is None or env.underworld_banned(app) \
                or env.fence.get("broker") or env.fence.get("opening"):
            return None
        return [choices.Choice(t(ENTRY_LABEL), place=choices.before(common.FACILITY_MARK), on_press=press_entry)]

    def press_entry(app):
        write("pressed {!r}".format(ENTRY_LABEL))
        show(app)
        return None

    def hide_from_guild(app, buttons):
        """ギルドの冒険者の一覧から外す（雇うとゲームがその土地の名簿に足す）。別れてそのギルドに居る人は残す。"""
        if choices.listing() != choices.LISTING_ADVENTURER:
            return
        here = env.current_facility(app)
        with worlds.lock:
            ours = list(book(app)[1])
        ours = {npc_id for npc_id in ours if in_party(app, npc_id) or here is None
                or getattr(ui.character_of(app, npc_id), "location", None) is not here}
        kept = [entry for entry in buttons
                if not (ui.spec_cls_name(entry) == CONVERSATION_SPEC
                        and str((ui.spec_args(entry) or [None])[0]) in ours)]
        if len(kept) != len(buttons):
            write("outlaws: hid {} from the guild list".format(len(buttons) - len(kept)))
            buttons[:] = kept

    # ---------------------------------------------------- 会話
    def conversation_start(info):
        """会話の始まり。素性と効果を本文へ1行出す（雇っている人と、詳細の画面から始めた会話では出さない）。"""
        app, npc_id = info.get("app") or ui.find_app(), str(info.get("npc_id") or "")
        member = member_of(app, npc_id) if cfg.OUTLAW_ENABLED else None
        if member is None or in_party(app, npc_id) or memory["from_window"] == npc_id:
            return
        line = rules.intro_line(member, cfg)
        if line:
            screen.say(app, line)

    def notes(info):
        app, npc_id = info.get("app") or ui.find_app(), str(info.get("npc_id") or "")
        member = member_of(app, npc_id)
        if member is None:
            return None
        return rules.note(member, in_party(app, npc_id), ui.player_name(app, ""), info.get("lang"))

    def talk_ended(call):
        """一覧（詳細の画面）から始めた会話が終わったら、そこへ戻す（ギルドの一覧と同じ）。"""
        partner = str(call.partner or "")
        started, memory["talking"], memory["from_window"] = memory["talking"], None, None
        if partner and partner == started and call.app is not None:
            screen.when_idle(call.app, lambda: show(call.app), proceed_on_timeout=True, tag="outlaws",
                             cancel_if=lambda: None if office_here(call.app) else "left the office")

    modnpc.register(env.owner + ":outlaws", modnpc.ANY, notes=notes, on={"conversation_start": conversation_start},
                    write=write)
    talks.on(env.owner + ":outlaws", ctx, (talks.FINISH,), after=talk_ended, write=write)

    # ---------------------------------------------------- 雇い賃
    @ctx.wrap("scripts.functions:get_npc_employ_price", required=False, safe=True)
    def employ_price(orig, *args, **kwargs):
        """雇い賃の相場。裏稼業の冒険者と話している間は、素性の割合を掛ける（ゲームの交渉も「雇う(nG)」もこの額から始まる）。"""
        price = orig(*args, **kwargs)
        app = ui.find_app()
        member = member_of(app, getattr(app, "in_conversation", None) or "") if cfg.OUTLAW_ENABLED else None
        if member is None or isinstance(price, bool) or not isinstance(price, (int, float)):
            return price
        changed = rules.hire_price(price, member.get("kind"), cfg)
        if changed != price:
            write("outlaws: hire price {} -> {} ({})".format(price, changed, member.get("kind")))
        return changed

    imagegen.take_turns(ctx)
    store = common._store()
    painter = store["outlaw_painter"] = jobs.rebind(
        store.get("outlaw_painter") or jobs.Worker(ctx, draw_faces, name="outlaw_portraits", label="outlaw portrait",
                                                   write=write, key=lambda _job: "faces"),
        ctx, draw_faces, write)
    env.outlaws_along = along
    env.outlaw_of = member_of
    env.on_refresh(hide_from_guild)
    env.on_offer(offer)
    env.on_screen(LIST_SCREEN, list_screen)
    env.on_screen(DISMISS_SCREEN, dismiss_screen)
