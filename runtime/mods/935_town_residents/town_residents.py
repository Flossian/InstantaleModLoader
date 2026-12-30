# -*- coding: utf-8 -*-
"""店も構えず冒険者でもない「街の住民」を、街の通りや店に置く。

ゲームは街を作るとき、施設の主・冒険者と一緒に住民（返答の `residents`）も LLM に書かせるが、
世界には入れずに捨てる（GAME.md §2.9）。この MOD は捨てられる分を拾い、雇えない ModNPC（TECH.md §5.7）で置く。

##### 住民がどこから来るか

    町の生成の返答 → 下書き（state/town_residents_drafts.json）→ 世界の住民（state/town_residents_pool/<世界>.json）
                                                               → 世界に置いた人（ModNPC と state/town_residents/<周回>.json）

- 返答の時点では、世界がまだ無い（世界の生成）か、別の世界が開いている（一括生成）ことがある。
  どの世界のどの街のものかは決めず、街の名前と施設の名前を付けて下書きに置く
- 街に着いたとき、街の名前と施設の名前が合う下書きを世界の住民へ移す（`rules.match_draft`）
- 人数が足りない街と、この MOD を入れる前に作られた街は、足りない分を背景で1回だけ LLM に書かせる。
  クラウドとローカルで分けない。ローカルは1〜2人しか書かないことや「村の老人」のような名前で返すことがあり、
  クラウドも2〜3人のことがある
- 世界の住民は主人公が替わっても残す（同じ世界の同じ街には同じ人が住む）。会話の記憶は周回ごと（ModNPC の控え）

##### 居場所

日が進んでいる間は何もしない。宿泊は1回で3ヵ月進むので、日数を追って動かすと見えない所で何度も動く。
主人公が街の中で場所を移る直前（`arrivals` の `before`。行き先の選択肢が組まれる前）に、
前の抽選から `MOVE_DAYS` 日以上経っていれば1回だけ抽選する。
抽選した人の一部は留守になり、次の抽選まで街では会えない（自宅や仕事場に居る扱い。行には `home` で残す）。
移る先は、主人公が歩いているノードの施設だけ（同じ土地にノードが2つ以上あることがある。`modfacility.node_here`）。

「会話する」はゲームが出す。区画（`ward`）でも、そこに居る人が1人でもいればゲーム自身が選択肢に足す。
住民の様子を本文に書くことはしない（面識の無い人の名前が地の文に出ると不自然なため）。
「会話する」の一覧では、名前の後ろに「（住人）」を付ける。ボタンの文字だけで、人物の名前は変えない。
"""
import random
import sys
import threading
import typing

from instantale_modloader import arrivals, choices, i18n, jobs, llm, loads, modfacility, modnpc, npcs, state as state_api, talk_affinity, ui

from . import rules

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること）------------------
RESIDENTS_PER_TOWN = 4      # 1つの街に置く人数
MOVE_DAYS = 7               # 前の抽選からこの日数が経つまでは同じ所に居る
MOVE_CHANCE_PERCENT = 50    # 抽選で別の所へ移る割合
AWAY_CHANCE_PERCENT = 40    # 抽選した人が留守になる割合
MAX_PER_PLACE = 2           # 1か所に居る住民の上限
FILL_MISSING = True         # 足りない分を LLM に書かせるか

# ---- 設定にしない定数 --------------------------------------------------------
OWNER = "935_town_residents"        # ModNPC の持ち主の名乗り。id と控えに入るので変えない
TOWN_MANAGER = "create_settlement_detail"
MANAGER_NAME = "mod_town_residents"
TALK_CLS = "ConversationStartManager"
NAME_MARK = i18n.mark("（住人）")     # 「会話する」の一覧で名前の後ろに付ける
MARK = "mod_town_residents"
STORE_ATTR = "_instantale_town_residents_store"
PLACED_DIR = "town_residents"           # 周回ごと: 街ごとの住民の id と、最後に抽選した日
POOL_DIR = "town_residents_pool"        # 世界ごと: 街ごとの住民の中身
DRAFTS_FILE = "town_residents_drafts.json"
TOWN_SIZES = ("village", "town", "city")
JOB = "resident"
ASK_TIMEOUT = 120.0
TOKENS_PER_PERSON = 450
OVERVIEW_LIMIT = 1500       # プロンプトに入れる世界の概要の上限
TAKEN_NAMES_MAX = 60        # プロンプトに並べる、使えない名前の上限
DIFFICULTY_FALLBACK = 4

PROMPT = (
    "あなたはRPGの街に暮らす住民を考える係です。\n"
    "\n"
    "世界の概要: {overview}\n"
    "街: {town}\n"
    "街の様子: {notes}\n"
    "街にある場所: {places}\n"
    "既にいる人物（同じ名前を使わない）: {taken}\n"
    "\n"
    "この街の住民をちょうど{count}人考えてください。"
    "店や施設の主人でも冒険者でもない、この街で働き、暮らしている人です。\n"
    "年齢・性別・仕事・性格が互いに似ないようにし、世界の概要と街の様子に合わせてください。\n"
    "\n"
    "- name: {language}。必ず固有の名前を入れる。仕事や特徴を前に付けてもよい。"
    "仕事や年齢だけの呼び方（老人、商人、子供たちなど）は名前にしない。読み仮名は付けない。1件に1人だけ書く\n"
    "- category: 英語。次のどれか1つ: {categories}\n"
    "- description: {language}。この街で何をして暮らしているか、いま気にしていること。2文\n"
    "- personality: {language}。性格と、人との接し方。1〜2文\n"
    "- look_description: {language}。見た目と服装。1〜2文\n"
    "- look: 英語。外見を表す短い句を6〜8個、カンマ区切り。着ている服を必ず入れる\n"
)

RNG = random.Random()


def person_from_answer(row):
    """補充の答えの1人ぶんを、町の生成の返答と同じ項目にする。"""
    row = llm.as_dict(row) or {}
    category = npcs.clean_category(row.get("category"))
    return {"name": npcs.clean_name(row.get("name"), 40), "category": category,
            "description": row.get("description"), "personality": row.get("personality"),
            "look_description": row.get("look_description"),
            "image_generation_prompt": npcs.clean_look(row.get("look"), category)}


def fields_of(person, difficulty):
    """住民の中身を、ゲームが作った町の人物と同じセーブの項目にする。"""
    category = person.get("category") or npcs.clean_category("")
    return {"name": npcs.clean_name(person["name"], 40), "category": category,
            "profile": person["description"], "personality": person.get("personality") or "",
            "look_description": person.get("look_description") or "",
            "look": list(person.get("image_generation_prompt") or [category]),
            "job": JOB, "age": 20, "experience_level": npcs.exp_level(difficulty),
            "relationship": modnpc.default_relationship()}


def apply(ctx):
    write = ctx.logger("town_residents.log")
    store = getattr(sys, STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {"placed": state_api.WorldStore(ctx, PLACED_DIR), "pool": state_api.WorldStore(ctx, POOL_DIR),
                 "lock": threading.RLock(), "worker": None, "asked": set()}
        setattr(sys, STORE_ATTR, store)
    placed = store["placed"].rebind(ctx, write)
    pool = store["pool"].rebind(ctx, write)
    lock = store["lock"]
    schedule = ui.scheduler(ctx, "town residents")
    drafts_path = ctx.state_path(DRAFTS_FILE)

    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, hireable=False, write=write)
    # ずっと街に居て、何度も話す相手なので、会話で好感度が動くようにする（`337_`）
    talk_affinity.include(OWNER, ctx, lambda app, npc_id: modnpc.owner_of_id(npc_id) == OWNER)

    # ============================================================ 町の生成の返答を拾う
    def read_drafts():
        found = ctx.read_json(drafts_path, default=[])
        return found if isinstance(found, list) else []

    def after_town(req):
        """ゲームが捨てる住民を下書きに残す。返答は変えない。"""
        data = llm.as_dict(req.result) or {}
        town = rules.town_name_of(req.message)
        rows = [llm.as_dict(row) or {} for row in data.get("residents") or ()]
        people = rules.people_of(rows)
        structure = [llm.as_dict(entry) or {} for entry in data.get("settlement_structure") or ()]
        for entry in structure:
            entry["locations"] = [llm.as_dict(one) or {} for one in entry.get("locations") or ()]
        names = rules.facility_names(structure)
        write("town {!r}: the answer has {} resident(s), {} usable: {}".format(
            town, len(rows), len(people), [person["name"] for person in people]))
        if not town or not names or not people:
            return
        with lock:
            ctx.write_json(drafts_path, rules.add_draft(read_drafts(), town, names, people))

    llm.on_request(OWNER, ctx, managers=TOWN_MANAGER, after=after_town, write=write)

    # ============================================================ いまの街を読む
    def town_here(app):
        """いま居る街。`(土地, 土地の id)`。街でないか、世界の名前が読めなければ `(None, "")`。"""
        if state_api.world_key(app) == state_api.UNKNOWN_WORLD:
            return None, ""             # 控えの鍵が決まらない。別の世界の住民と混ぜない
        area = ui.current_area(app)
        if area is None or ui.area_size(app, area) not in TOWN_SIZES:
            return None, ""
        return area, ui.area_id_of(area)

    def places_of(app, area):
        """住民が居てよい施設 `{id: Facility}`。主人公が歩いているノードだけ。MOD の建物は除く。"""
        node = modfacility.node_here(app, area)
        return {str(key): facility for key, facility in ui.facilities_of(node).items()
                if not str(key).startswith("mod:") and ui.facility_type_of(facility) in rules.PLACE_TYPES}

    def names_of_places(area):
        """この街の施設の名前（下書きとの照合用。全部のノード）。"""
        return [str(getattr(facility, "name", "") or "").strip()
                for node in ui.nodes_of(area) for facility in ui.facilities_of(node).values()]

    def difficulty_of(app, places):
        """街の人物の強さ。施設の主の難易度の真ん中の値に揃える。"""
        found = []
        for facility in places.values():
            config = getattr(ui.character_of(app, ui.element_id(getattr(facility, "owner", None))), "config", None)
            value = config.get("difficulty_level") if isinstance(config, dict) else None
            if isinstance(value, int) and not isinstance(value, bool):
                found.append(value)
        return sorted(found)[len(found) // 2] if found else DIFFICULTY_FALLBACK

    # ============================================================ 世界の住民
    def people_in(app, area, area_id):
        """この街の住民の中身（世界の控え）。下書きがあれば先に移す。"""
        world = state_api.world_key(app)
        name = str(getattr(area, "name", "") or "").strip()
        with lock:
            towns = pool.load(world).setdefault("towns", {})
            row = towns.get(area_id)
            if isinstance(row, dict) and row.get("name") == name:
                return row.get("people") or []
            drafts = read_drafts()
            index = rules.match_draft(drafts, name, names_of_places(area))
            if index is None:
                return []
            people = rules.people_of(drafts.pop(index).get("people"))
            towns[area_id] = {"name": name, "people": people}
            if pool.save(world):
                ctx.write_json(drafts_path, drafts)
            write("area {} {!r}: {} resident(s) come from the town's own answer".format(area_id, name, len(people)))
            return people

    def keep_people(world, area_id, name, people):
        """書かせた住民を世界の控えに足す。"""
        with lock:
            towns = pool.load(world).setdefault("towns", {})
            row = towns.get(area_id)
            if not isinstance(row, dict) or row.get("name") != name:
                row = towns[area_id] = {"name": name, "people": []}
            row["people"] = rules.people_of(list(row.get("people") or []) + people)
            pool.save(world)

    # ============================================================ 世界に置く
    def row_of(app, area_id):
        """この周回の、この街の行 `{"day": 最後に抽選した日, "people": {id: 名前}, "home": [留守の人の id]}`。"""
        key = placed.playthrough(app)
        row = placed.load(key).setdefault("areas", {}).setdefault(area_id, {"day": None, "people": {}})
        return key, row

    def living(app, row):
        """世界に居る住民の `{id: 今の施設の id か HOME か None}`。死んだ人は動かさない。"""
        found, home = {}, row.get("home") or ()
        for npc_id in row["people"]:
            character = ui.character_of(app, npc_id)
            if character is None or npcs.is_dead(character):
                continue
            if npc_id in home:
                found[npc_id] = rules.HOME
                continue
            where = getattr(character, "location", None)
            found[npc_id] = str(ui.element_id(where)) if where is not None else None
        return found

    def go_home(app, row, npc_id):
        """留守にする。世界には残し、施設からだけ外す（会話の記憶は消えない）。"""
        modnpc.unplace(app, npc_id)
        row["home"] = sorted(set(row.get("home") or ()) | {npc_id})

    def settle(app, area, area_id, avoid=None):
        """足りない人を世界に置き、時が来ていれば居場所を1回だけ抽選する。

        `avoid` は主人公が居続ける施設。そこへは人を出し入れしない。
        """
        places = places_of(app, area)
        if not places:
            return                      # まだ施設が生成されていない
        if modnpc.is_hidden(app):
            return                      # 保存の最中で、居場所が読めない。次に場所を移ったときに見る
        with lock:
            key, row = row_of(app, area_id)
            for npc_id in [one for one in row["people"] if not modnpc.layers(one)]:
                del row["people"][npc_id]       # ModNPC の控えが消えた人。同じ人を置き直す
            row["home"] = [one for one in row.get("home") or () if one in row["people"]]
            away = AWAY_CHANCE_PERCENT if MOVE_CHANCE_PERCENT > 0 else 0    # 動かない設定では、留守の人が戻れない
            people = people_in(app, area, area_id)
            today = ui.game_day(app)
            open_places = [one for one in places if one != avoid]
            known, taken, added = set(row["people"].values()), None, []
            for person in people:
                if person["name"] in known or len(row["people"]) >= RESIDENTS_PER_TOWN or not open_places:
                    continue
                taken = taken if taken is not None else set(modnpc.names_in_use(app))
                if person["name"] in taken:
                    continue            # 同じ名前の人が世界に居る。立ち絵が混ざるので置かない
                now = living(app, row)
                spot = rules.draw(dict(now, new=None), open_places, 0, MAX_PER_PLACE, RNG)["new"]
                difficulty = difficulty_of(app, places)
                npc_id = modnpc.create(app, OWNER, fields_of(person, difficulty), area_id, spot,
                                       config={"level_of_detail": 1, "difficulty_level": difficulty},
                                       hireable=False, write=None)
                if npc_id is None:
                    write("WARN could not put {!r} in area {}".format(person["name"], area_id))
                    continue
                row["people"][npc_id] = person["name"]
                placed.save(key)        # 全員を置く前に落ちても、置いた人をこの街の住人として覚えている
                known.add(person["name"])
                if RNG.randrange(100) < away:
                    go_home(app, row, npc_id)
                    spot = rules.HOME
                added.append("{} -> {}".format(person["name"], getattr(places.get(spot), "name", spot)))
            if added:
                if row["day"] is None:
                    row["day"] = today
                placed.save(key)
                write("area {} day {}: placed {}".format(area_id, today, added))
                return
            now = {npc_id: where for npc_id, where in living(app, row).items() if avoid is None or where != avoid}
            lost = any(away <= 0 if where == rules.HOME else where not in places for where in now.values())
            if not now or not open_places or not (lost or rules.is_due(row["day"], today, MOVE_DAYS)):
                return
            chance = MOVE_CHANCE_PERCENT if rules.is_due(row["day"], today, MOVE_DAYS) else 0
            moved = []
            for npc_id, where in rules.draw(now, open_places, chance, MAX_PER_PLACE, RNG, away).items():
                if where == now[npc_id]:
                    continue
                if where == rules.HOME:
                    go_home(app, row, npc_id)
                elif modnpc.place(app, npc_id, area_id, where):
                    row["home"] = [one for one in row["home"] if one != npc_id]
                else:
                    continue
                moved.append("{} -> {}".format(row["people"][npc_id], getattr(places.get(where), "name", where)))
            row["day"] = today
            placed.save(key)
            write("area {} day {}: moved {}".format(area_id, today, moved or "nobody"))

    # ============================================================ 足りない分を書かせる
    def missing(app, area, area_id):
        """世界の控えにあと何人足りないか。世界に居る別人と同じ名前の人は数えない。"""
        _key, row = row_of(app, area_id)
        mine = set(row["people"].values())
        others = set(modnpc.names_in_use(app)) - mine
        usable = [person for person in people_in(app, area, area_id) if person["name"] not in others]
        return max(0, RESIDENTS_PER_TOWN - max(len(usable), len(mine)))

    def ask_for_more(app, area, area_id):
        """足りなければ背景で書かせる。1つの街につき、世界を読み込むたびに1回まで。"""
        if not FILL_MISSING or not places_of(app, area):
            return
        count = missing(app, area, area_id)
        world = state_api.world_key(app)
        if count <= 0 or (world, area_id) in store["asked"]:
            return
        store["asked"].add((world, area_id))
        places = names_of_places(area)
        store["worker"].enqueue({
            "app": app, "world": world, "area_id": area_id, "count": count,
            "name": str(getattr(area, "name", "") or "").strip(),
            "notes": npcs.clean_text(npcs.area_notes(area), None), "overview": ui.world_overview(app, OVERVIEW_LIMIT),
            "places": [name for name in places if name], "taken": modnpc.names_in_use(app),
            "changed": state_api.other_save(app)})

    def write_people(job):
        """背景のスレッド。住民を書かせ、控えに足し、街に居ればメインスレッドで置く。"""
        person = llm.create_structure(ctx, "ModTownResident", {
            name: (str, ...) for name in ("name", "category", "description", "personality", "look_description", "look")},
            label="town residents")
        shape = person and llm.create_structure(
            ctx, "ModTownResidents", {"residents": (typing.List[person], ...)}, label="town residents")
        if not shape:
            write("WARN no structured output; area {} stays as it is".format(job["area_id"]))
            return
        lang = llm.output_language()
        text = PROMPT.format(
            overview=job["overview"] or "（記録なし）", town=job["name"], notes=job["notes"] or "（記録なし）",
            places="、".join(job["places"]) or "（記録なし）",
            taken="、".join(list(job["taken"])[-TAKEN_NAMES_MAX:]) or "（いない）", count=job["count"],
            categories=" / ".join(npcs.LOOK_CATEGORIES), language=llm.language_name(lang))
        data = llm.ask(ctx, MANAGER_NAME, llm.add_language_rule([{"role": "user", "content": text}], lang),
                       timeout=ASK_TIMEOUT, structure=shape, max_tokens=300 + TOKENS_PER_PERSON * job["count"],
                       label="town residents", write=write)
        rows = data.get("residents") if isinstance(data, dict) else None
        taken = set(job["taken"])
        people = [one for one in rules.people_of([person_from_answer(row) for row in rows or ()])
                  if one["name"] not in taken][:job["count"]]
        write("area {} {!r}: asked for {} resident(s), got {}: {}".format(
            job["area_id"], job["name"], job["count"], len(people), [one["name"] for one in people]))
        if not people:
            return
        keep_people(job["world"], job["area_id"], job["name"], people)

        def put():
            app = job["app"]
            if job["changed"]():
                return                  # 別のセーブが開かれた。次にこの街へ着いたときに置く
            area, area_id = town_here(app)
            if area_id == job["area_id"]:
                settle(app, area, area_id, avoid=str(ui.element_id(ui.current_facility(app))))

        schedule(put)

    store["worker"] = jobs.rebind(
        store["worker"] or jobs.Worker(ctx, write_people, name="town_residents", label="town residents",
                                       key=lambda job: (job["world"], job["area_id"])),
        ctx, write_people, write)

    # ============================================================ 「会話する」の一覧
    def offer(app, view):
        """住民の名前の後ろに「（住人）」を付ける。押した先と人物の名前はゲームのまま。"""
        found = []
        for entry in view.buttons:
            args = ui.spec_args(entry) if ui.spec_cls_name(entry) == TALK_CLS else None
            if args and modnpc.is_mod_npc(args[0]) and modnpc.owner_of_id(args[0]) == OWNER:
                found.append(choices.Choice((entry.get("text") or "") + t(NAME_MARK), base=entry, replace=True))
        return found or None

    choices.provide(ctx, ui.Screen(ctx, write, tag="town residents", mark=MARK), offer=offer)

    # ============================================================ いつ動くか
    def before_move(call):
        """主人公が場所を移る直前。いまの場所からは出て行くので、そこの人も移ってよい。"""
        area, area_id = town_here(call.app)
        if area is not None:
            settle(call.app, area, area_id)
            ask_for_more(call.app, area, area_id)

    def after_arrival(call):
        """街に着いた後と、セーブを読み込んだ後。居続ける場所の人は動かさない。"""
        area, area_id = town_here(call.app)
        if area is not None:
            settle(call.app, area, area_id, avoid=str(ui.element_id(ui.current_facility(call.app))))
            ask_for_more(call.app, area, area_id)

    def on_load(_call):
        placed.forget()
        pool.forget()
        store["asked"].clear()

    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), before=before_move, write=write)
    arrivals.on(OWNER, ctx, (arrivals.AREA,), after=after_arrival, write=write)
    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), after=on_load, write=write)
    loads.on_settled(OWNER, ctx, after_arrival, kinds=(loads.LOAD, loads.NEW_GAME), write=write, catch_up=True)

    ctx.log("town residents: installed ({} per town, move after {} day(s) at {}%, away {}%, up to {} per place, "
            "fill {})".format(
        RESIDENTS_PER_TOWN, MOVE_DAYS, MOVE_CHANCE_PERCENT, AWAY_CHANCE_PERCENT, MAX_PER_PLACE, "on" if FILL_MISSING else "off"))
