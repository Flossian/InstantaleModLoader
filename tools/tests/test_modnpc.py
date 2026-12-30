# -*- coding: utf-8 -*-
"""ローダの `modnpc`（MOD が持つ NPC と、正規 NPC への層）をゲーム抜きで通す。

    python tools/tests/test_modnpc.py

偽の `Character` と世界を差し込み、次を確認する。

  層     … 同じ持ち主は積み重ならず差し替わる（注入し直しても増えない）
  組む   … `original_ability_scores` に6つの鍵が渡る（None だと実機で落ちる）
  載る   … 文字列の id で `world.characters` に載り、素データの写しが置かれる
  出さず … `listed=False` の人は保存と実体の作り直しを通しても一覧に出ず、控えも書き換わらない
  隠す   … 保存の間だけ名簿と素データの反復から消え、id では引ける。施設の名簿と主も一緒に外れる
           （途中で投げても、そこまでに外したものは戻る）
  写す   … 保存のたびに実体が控えへ写され、読み直しで写しから組み直される
  取っ手 … 読み書きとも実体へ素通し。正規 NPC の素データは取っ手から触らない
  窓口   … 誰にでも効く層と notes が1つの複製にまとまる
  捨てる … 世界が変わると実体は捨て、層は残す
  飲む   … 層のフックが投げても関所は止まらない
  雇う   … `hireable` の人だけ仲間になれ、保存の間はパーティと名簿からも消え、
           ロード（`World.__init__` の途中）と注入し直しで控えから元の場所へ戻る
  口調   … 詳細生成が口調を作り直しても MOD の口調が残り、後の MOD が足す癖も付く
  控える … `adopt(hireable=False)` の人も控えから戻り、ゲームが実体を組み直しても元の施設に立つ
  移す   … `place` で移すと素データの居場所も移り、読み直しても前の施設を指さない。`unplace` で外すと空になる

背景: セーブに残さないことを守っているのは保存の直前に隠す1箇所だけ
（`modnpc` の冒頭）。ここが抜けると `mod:` の id がセーブに焼かれ、
MOD を外した後も残る。
"""
import copy
import io
import json
import os
import shutil
import sys
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import modnpc, patch, ui  # noqa: E402

ABILITY_KEYS = ("strength", "dexterity", "constitution", "intelligence",
                "wisdom", "charisma")

#: 実機の `Character` が持っている属性のうち、ここで読み書きするもの。
CHARACTER_ATTRS = ("name", "profile", "personality", "job", "look_description",
                   "speech_style", "image_src", "relationship", "current_log",
                   "life_log", "skills", "knowledges", "physical_integrity")


class FakeItem:
    """`Item` の代役。**属性を持つオブジェクト**で、JSON には落ちない。"""

    def __init__(self, data, item_id, owner):
        self.id = str(item_id)
        self.owner = owner
        for field in ("name", "item_type", "attributes", "description", "value",
                      "rarity", "skill", "upgrade_level", "image_src", "grid_pos"):
            setattr(self, field, data.get(field))
        self.size = (data.get("width_slots") or 1, data.get("height_slots") or 1)


class FakeItemContainer:
    """`scripts.characters.ItemContainer(inventory=None)` の代役。

    持ち物は**入れ物の中の辞書**で、入れ物そのものは JSON に落ちない。
    """

    def __init__(self, inventory=None):
        self.inventory = dict(inventory or {})


class FakeCharacter:
    """`scripts.characters.Character` の代役。

    `original_ability_scores` を**添字で読む**ところまで似せる。
    実機ではここが `None` のままで落ちた（GAME.md §2.23）ので、
    ひな型が6つの鍵を渡していることをこの代役が検査する。
    持ち物は本体と同じく `__init__` では受けず、入れ物を自分で作る。
    """

    def __init__(self, **kwargs):
        scores = kwargs.get("original_ability_scores")
        for key in ABILITY_KEYS:
            scores[key]            # None なら TypeError。鍵が無ければ KeyError
        for attr in CHARACTER_ATTRS:
            setattr(self, attr, None)
        kwargs.pop("inventory", None)          # 本体の `Character` も受けない
        for key, value in kwargs.items():
            setattr(self, key, value)
        self.inventory = FakeItemContainer()


class FakeCtx(BaseCtx):
    """控え（`state.WorldStore`）が要るものだけ。`out/test/state` に書く。"""

    def __init__(self, root):
        self.state_dir = root
        self.logs = []

    def read_json(self, path, default=None):
        try:
            with io.open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return default

    def write_json(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with io.open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return True

    def log_exc(self, msg):
        self.logs.append(("ERROR", msg))


class FakeFacility:
    def __init__(self, facility_id, owner=None):
        self.id = facility_id
        self.characters = []
        self.owner = owner


class FakeArea:
    def __init__(self, facilities):
        self.nodes = {"0": types.SimpleNamespace(facilities=facilities)}


class FakeWorld:
    def __init__(self, characters, areas):
        self.characters = characters
        self.areas = areas


def make_app():
    """世界に正規 NPC が1人、施設が1つある状態。"""
    plain = FakeCharacter(name="宿の主", original_ability_scores=dict(
        (key, 10) for key in ABILITY_KEYS))
    plain.profile = "この街で宿を継いだ"
    plain.config = {"level_of_detail": 2, "is_player": False, "is_dead": False}
    facility = FakeFacility("5", owner="7")
    world = FakeWorld({"7": plain}, {"1": FakeArea({"5": facility})})
    app = types.SimpleNamespace(world=world, saved=None,
                                save_data_dict={"npcs": {"7": {"name": "宿の主"}}},
                                world_dict={"npcs": {"7": {"name": "宿の主"}},
                                            "world_data": {"name": "検査の世界"}})
    # セーブに焼かれる、id を載せた器（実セーブの game_variables と同じ形）。
    app.buttons = [{"text": "会話する", "spec": {"cls_name": "DisplayTalkChoice", "args": []}}]
    app.buttons_backup = []
    app.function_correspond_to_input = {"cls_name": "FreeInputStart", "args": []}
    app.party = ["player"]
    app.original_party = ["player"]
    app.current_enemy_dict = {}
    app.made_items = []

    def generate_item_from_dict(data, item_id, obtainer):
        """ゲームの `InstantaleApp.generate_item_from_dict`（実測の署名）。"""
        item = FakeItem(data, item_id, obtainer)
        obtainer.inventory.inventory[str(item_id)] = item
        app.made_items.append((str(item_id), item.name))
        return item

    app.generate_item_from_dict = generate_item_from_dict

    def save_game():
        # 保存の瞬間に名簿へ見えているものを控える（漏れの検査）。
        # ゲームは保存のときに app の属性から game_variables を組む。
        # ここで見えているものがそのままディスクに焼かれる。
        app.saved = {"roster": sorted(world.characters),
                     "owner": facility.owner,
                     "facility": list(facility.characters),
                     "plain": sorted(app.save_data_dict["npcs"]),
                     "plain_copy": sorted(dict(app.save_data_dict["npcs"])),
                     "buttons": json.dumps(app.buttons, ensure_ascii=False),
                     "buttons_backup": json.dumps(app.buttons_backup, ensure_ascii=False),
                     "input": json.dumps(app.function_correspond_to_input, ensure_ascii=False),
                     "party": list(app.party),
                     "original_party": list(app.original_party),
                     "enemies": sorted(app.current_enemy_dict)}

    app.save_game = save_game
    return app, world, facility, plain


def check(label, cond):
    print("  {} {}".format("ok  " if cond else "FAIL", label))
    return bool(cond)


def make_hire_app(save=None):
    """雇える人物の検査の世界。`generate_character` と `move_npc_to_facility` を持ち、パーティは辞書（実機の形）。"""
    save = save or {"npcs": {"7": {"name": "宿の主"}, "8": {"name": "仲間"}},
                    "world_data": {"name": "雇う世界"}, "player_data": {"name": "雇い主"},
                    "game_variables": {"party": ["player", "8"], "original_party": ["player", "8"]}}
    guild = FakeFacility("27")
    area = FakeArea({"27": guild})
    area.adventurer_npcs = ["8"]
    tavern = FakeArea({"30": FakeFacility("30")})
    tavern.adventurer_npcs = []
    area.id, tavern.id = "0", "1"
    people = {}
    for key, row in save["npcs"].items():
        people[key] = FakeCharacter(name=row["name"], original_ability_scores=dict.fromkeys(ABILITY_KEYS))
        people[key].config = {"is_dead": False}
    world = FakeWorld(people, {"0": area, "1": tavern})
    app = types.SimpleNamespace(
        world=world, save_data_dict=save, player=types.SimpleNamespace(name="雇い主", id="player"),
        world_dict={"npcs": {}, "areas": {"0": {"adventurer_npcs": ["8"]}, "1": {"adventurer_npcs": []}},
                    "world_data": {"name": "雇う世界"}},
        buttons=[], buttons_backup=[], in_conversation=False, escaped_member_in_battle={}, surrendered_characters=[])
    app.party = {key: people.get(key, app.player) for key in save["game_variables"]["party"]}
    app.original_party = list(save["game_variables"]["original_party"])

    def generate_character(npc_id, data):
        scores = data["ability_scores"]
        made = FakeCharacter(**dict({key: copy.deepcopy(value) for key, value in data.items()},
                                    original_ability_scores={key: scores[key] for key in ABILITY_KEYS}))
        for key, row in (data.get("inventory") or {}).items():      # 本体は持ち物もここで組む
            made.inventory.inventory[key] = FakeItem(row, key, made)
        world.characters[npc_id] = made
        return made

    def move(npc_id, character, facility, node=None, register_facility=True):
        character.location = facility
        character.current_area = next(a for a in world.areas.values()
                                      if facility in a.nodes["0"].facilities.values())

    world.generate_character = generate_character
    app.move_npc_to_facility = move
    app.add_party_member = lambda npc_id: app.party.__setitem__(npc_id, world.characters[npc_id])
    app.remove_party_member = lambda npc_id: app.party.pop(npc_id, None)
    return app


def check_hireable():
    """雇える人物（`create` / `adopt`）。"""
    ok = True
    owner = "320_hire"
    ctx = types.SimpleNamespace(wrap=lambda *a, **k: (lambda func: func), log=lambda *a, **k: None,
                                log_exc=lambda *a, **k: None, on_ready=lambda *a, **k: (lambda func: func),
                                resolve=lambda target: (None, None, None), superseded=lambda: False)
    modnpc.purge()
    print("雇う: 既定は雇えない")
    plain_id = modnpc.register(owner, key="clerk", fields={"name": "受付"})
    ok &= check("`hireable` を渡さなければ雇えない",
                not modnpc.is_hireable(plain_id) and modnpc.is_unhireable(plain_id))
    modnpc.register("330_other", npc_id=plain_id, hireable=True)
    ok &= check("ほかの MOD の層では雇えるようにならない", not modnpc.is_hireable(plain_id))
    ok &= check("本物の人物はどちらでもない", not modnpc.is_hireable("8") and not modnpc.is_unhireable("8"))
    modnpc.purge()

    print("雇う: 作る")
    modnpc.adopt(owner, ctx)
    app = make_hire_app()
    hired = modnpc.create(app, owner, {"name": "剣士", "job": "adventure"}, "0", "27",
                          config={"difficulty_level": 12})
    ok &= check("作れて、雇える", hired is not None and modnpc.is_hireable(hired) and not modnpc.is_unhireable(hired))
    person = app.world.characters.get(hired)
    ok &= check("ゲームの組み立てを通り、施設に居る",
                person is not None and getattr(person.location, "id", None) == "27")
    ok &= check("名簿に載る", hired in app.world.areas["0"].adventurer_npcs
                and hired in app.world_dict["areas"]["0"]["adventurer_npcs"])

    print("雇う: 保存の間はどこにも見えない")
    app.add_party_member(hired)
    app.original_party.append(hired)
    app.escaped_member_in_battle[hired] = person
    person.current_hp = 33
    person.inventory.inventory["item_1"] = FakeItem({"name": "剣", "item_type": "weapon"}, "item_1", person)
    party = app.party
    modnpc.snapshot_all(app)
    hidden = modnpc.hide(app)
    seen = {"party": list(app.party), "original": list(app.original_party),
            "escaped": list(app.escaped_member_in_battle), "people": list(app.world.characters),
            "plain": list(app.save_data_dict["npcs"]), "roster": list(app.world.areas["0"].adventurer_npcs),
            "raw": list(app.world_dict["areas"]["0"]["adventurer_npcs"])}
    still = app.party.get(hired)
    modnpc.restore(app, hidden)
    ok &= check("パーティ・名簿・素データのどれにも出ない", not any(hired in store for store in seen.values()))
    ok &= check("ほかの仲間は残る", seen["party"] == ["player", "8"] and seen["original"] == ["player", "8"])
    ok &= check("保存の間も id では引ける", still is person)
    ok &= check("済んだら元の辞書に戻る", app.party is party and list(app.party) == ["player", "8", hired]
                and app.original_party == ["player", "8", hired] and hired in app.escaped_member_in_battle
                and hired in app.world.areas["0"].adventurer_npcs)
    app.in_conversation = hired
    hidden = modnpc.hide(app)
    talking = (app.in_conversation, hired in list(app.party), hired in app.world.areas["0"].adventurer_npcs)
    modnpc.restore(app, hidden)
    app.in_conversation = False
    ok &= check("会話中は相手の id だけ残し、パーティと名簿からは外す", talking == (hired, False, False))
    entry = modnpc._persisted_entry(app, owner, hired)
    ok &= check("控えに居場所・パーティの位置と人数・名簿が入る",
                entry["place"][:2] == ["0", "27"] and entry["party"] == [2, 3]
                and entry["original_party"] == [2, 3] and entry["rosters"] == ["0"])

    def reload(party=("player", "8"), player="雇い主"):
        """再起動に当たる。登録簿を空にし、セーブの中身だけから世界を組み直す。"""
        modnpc.registry().clear()
        modnpc.adopt(owner, ctx)
        fresh = make_hire_app({"npcs": {"7": {"name": "宿の主"}, "8": {"name": "仲間"}, "9": {"name": "新顔"}},
                               "world_data": {"name": "雇う世界"}, "player_data": {"name": player},
                               "game_variables": {"party": list(party), "original_party": ["player", "8"]}})
        world, plain = fresh.world, fresh.world_dict
        # `World.__init__` の途中。`app` からはまだ世界も骨格も見えない
        fresh.world, fresh.world_dict = None, None
        modnpc.restore_world(fresh, world=world, save_data_dict=fresh.save_data_dict)
        listed = list(fresh.save_data_dict["game_variables"]["party"])
        fresh.world, fresh.world_dict = world, plain
        modnpc.rejoin(owner, fresh)
        return fresh, listed

    print("雇う: ロードで戻る")
    back, listed = reload()
    person = back.world.characters.get(hired)
    ok &= check("実体・HP・持ち物が戻る", person is not None and person.current_hp == 33
                and "item_1" in modnpc.items_of(person))
    ok &= check("ゲームが仲間を組む前のセーブの並びに id が戻る", listed == ["player", "8", hired])
    ok &= check("名簿にも載り、二重にならない",
                back.world.areas["0"].adventurer_npcs.count(hired) == 1
                and back.world_dict["areas"]["0"]["adventurer_npcs"].count(hired) == 1)
    _back, listed = reload(party=("player", "8", "9"))
    ok &= check("外している間に別の人を雇って人数が埋まっていれば、パーティへは戻さない",
                listed == ["player", "8", "9"] and hired in _back.world.characters)

    other, listed = reload(player="次の主人公")
    ok &= check("同じ世界の別の主人公には出てこない", hired not in other.world.characters and listed == ["player", "8"]
                and hired not in other.world.areas["0"].adventurer_npcs)

    print("雇う: 世界に居る人の名簿は、控えでなくいまの土地に合わせる")
    back, _listed = reload()
    for roster in (back.world.areas["0"].adventurer_npcs, back.world_dict["areas"]["0"]["adventurer_npcs"]):
        roster.remove(hired)                # ほかの MOD（旅など）が外した
    modnpc.rejoin(owner, back)
    ok &= check("注入し直しの後の `rejoin` が載せ直さない",
                hired not in back.world.areas["0"].adventurer_npcs
                and hired not in back.world_dict["areas"]["0"]["adventurer_npcs"])

    print("雇う: 外すと居なくなり、注入し直すと戻る")
    back, _listed = reload()
    back.add_party_member(hired)
    modnpc.purge(back)
    ok &= check("`purge` で世界・パーティ・名簿から居なくなる",
                hired not in back.world.characters and hired not in back.party
                and hired not in back.world.areas["0"].adventurer_npcs
                and hired not in back.save_data_dict["npcs"])
    modnpc.adopt(owner, ctx)
    ok &= check("`rejoin` で仲間に戻る", modnpc.rejoin(owner, back) == [hired] and hired in back.party
                and getattr(back.world.characters[hired].location, "id", None) == "27"
                and hired in back.world.areas["0"].adventurer_npcs)
    print("雇う: 持ち主が `adopt` していなければ戻さない")
    modnpc.registry().clear()
    getattr(sys, modnpc.ADOPT_ATTR).clear()
    gone = make_hire_app()
    modnpc.restore_world(gone, world=gone.world, save_data_dict=gone.save_data_dict)
    ok &= check("MOD を外すと居ない", hired not in gone.world.characters)
    ok &= check("控えは残る", modnpc._persisted_entry(gone, owner, hired)["spawned"] is True)
    modnpc.purge()
    return ok


def check_kept():
    """遊んでいる間に作る、雇えない人物（`create(hireable=False)` / `adopt(hireable=False)`。339 の刺客）。"""
    ok = True
    owner = "339_kept"
    ctx = types.SimpleNamespace(wrap=lambda *a, **k: (lambda func: func), log=lambda *a, **k: None,
                                log_exc=lambda *a, **k: None, on_ready=lambda *a, **k: (lambda func: func),
                                resolve=lambda target: (None, None, None), superseded=lambda: False)
    modnpc.purge()
    print("控える: 作る")
    modnpc.adopt(owner, ctx, hireable=False)
    app = make_hire_app()
    made = modnpc.create(app, owner, {"name": "刺客"}, "0", "27", config={"difficulty_level": 12}, hireable=False)
    person = app.world.characters.get(made)
    ok &= check("作れて、雇えない", made is not None and modnpc.is_unhireable(made))
    ok &= check("施設に居て、冒険者の名簿には載らない", getattr(person.location, "id", None) == "27"
                and made not in app.world.areas["0"].adventurer_npcs)
    person.current_hp = 41
    modnpc.snapshot_all(app)

    def reload(rebuilt=True):
        """再起動に当たる。`rebuilt` なら、置いた後でゲームが素データから実体を組み直す（実機）。"""
        modnpc.registry().clear()
        modnpc.adopt(owner, ctx, hireable=False)
        fresh = make_hire_app()
        entrance = FakeFacility("0")
        world, plain = fresh.world, fresh.world_dict
        fresh.world, fresh.world_dict = None, None
        modnpc.restore_world(fresh, world=world, save_data_dict=fresh.save_data_dict)
        fresh.world, fresh.world_dict = world, plain
        if rebuilt and made in world.characters:
            old = world.characters[made]
            again = world.characters[made] = FakeCharacter(
                name=old.name, original_ability_scores=old.original_ability_scores, config=old.config)
            again.current_hp, again.location = old.current_hp, entrance
        modnpc.rejoin(owner, fresh)
        return fresh

    print("控える: ロードで戻る")
    for rebuilt in (False, True):
        back = reload(rebuilt)
        person, guild = back.world.characters.get(made), back.world.areas["0"].nodes["0"].facilities["27"]
        ok &= check("HP が戻り、元の施設に1人だけ居る（ゲームの組み直し: {}）".format(rebuilt),
                    person is not None and person.current_hp == 41 and person.location is guild
                    and guild.characters.count(made) == 1)
    print("控える: ロードが返った後の組み直しでも、その場で据え直す")
    hooks = {}
    modnpc._install(types.SimpleNamespace(wrap=lambda target, **k: (lambda func: hooks.setdefault(target, func)),
                                          superseded=lambda: False), None)
    find_app, ui.find_app = ui.find_app, lambda: back

    def rebuild(world, npc_id, data=None):
        world.characters[npc_id] = FakeCharacter(name="刺客", original_ability_scores=dict.fromkeys(ABILITY_KEYS))
        world.characters[npc_id].location = FakeFacility("0")
        return world.characters[npc_id]

    try:
        person = hooks[modnpc.GENERATE_TARGET](rebuild, back.world, made, {})
        other = hooks[modnpc.GENERATE_TARGET](rebuild, back.world, "8", {})
    finally:
        ui.find_app = find_app
    ok &= check("雇えない人は元の施設に立ち、ゲームの人物には触らない", person.location is guild
                and guild.characters.count(made) == 1 and other.location.id == "0")
    print("控える: 注入し直しても、居る実体を使い続ける")
    person.current_hp = 5
    generation = getattr(patch, "_generation", None)
    patch._generation = (generation or 0) + 1
    try:
        modnpc.adopt(owner, ctx, hireable=False)
        modnpc.rejoin(owner, back)
        modnpc.spawn(back, made)
        ok &= check("実体も HP も変わらない", back.world.characters[made] is person and person.current_hp == 5
                    and person.location is guild)
    finally:
        patch._generation = generation
    modnpc.adopt(owner, ctx, hireable=False)
    modnpc.purge(back)
    modnpc.adopt(owner, ctx, hireable=False)
    ok &= check("外した後に注入し直すと、控えから元の施設に戻る", modnpc.rejoin(owner, back) == [made]
                and back.world.characters[made].location is guild)
    print("移す: 素データの居場所も移る")
    back = reload()
    mover = modnpc.create(back, owner, {"name": "住民"}, "0", "27", hireable=False)

    def plain_spot(app):
        """ゲームが読み込みで見る居場所。"""
        data = app.save_data_dict["npcs"][mover]
        first = data["initial_location"]
        return (data["current_area"], data["current_location"], first["area"], first["facility"])

    ok &= check("移せて、素データが移った先を指す", modnpc.place(back, mover, "1", "30")
                and plain_spot(back) == ("1", "30", "1", "30"))
    modnpc.snapshot_all(back)
    back = reload(rebuilt=False)
    ok &= check("読み直しても移った先を指す", plain_spot(back) == ("1", "30", "1", "30"))
    person, tavern = back.world.characters[mover], back.world.areas["1"].nodes["0"].facilities["30"]
    person.location = tavern            # ゲームの組み立ては、素データの居場所の施設を実体に入れる
    modnpc._record(mover)["was_at"] = {"location": tavern, "current_node": None, "current_area": None}
    ok &= check("外すと、どこにも居ない", modnpc.unplace(back, mover) and person.location is None
                and mover not in tavern.characters and plain_spot(back) == (None, None, None, None))
    modnpc.snapshot_all(back)
    back = reload(rebuilt=False)
    ok &= check("外したまま読み直しても、世界には居て居場所は無い", mover in back.world.characters
                and plain_spot(back) == (None, None, None, None)
                and mover not in back.world.areas["1"].nodes["0"].facilities["30"].characters)
    entrance = FakeFacility("0")        # 居場所の無い人を、ゲームは最初の街の入口に置く（実機）
    entrance.characters = [mover, "8"]
    back.world.characters[mover].location = entrance
    modnpc.rejoin(owner, back)
    ok &= check("ゲームが入口に置いても、どこにも居ない", back.world.characters[mover].location is None
                and entrance.characters == ["8"])
    ok &= check("また置ける", modnpc.place(back, mover, "0", "27")
                and back.world.characters[mover].location.id == "27" and plain_spot(back) == ("0", "27", "0", "27"))
    # 前の版の控え: 置いてあるのに素データの居場所が空で、ゲームが入口に立たせた
    entrance.characters = [mover, "8"]
    back.world.characters[mover].location = entrance
    back.save_data_dict["npcs"][mover].update(current_location=None, initial_location=dict.fromkeys(("area", "node", "facility")))
    modnpc._put_kept_back(back, mover)
    ok &= check("入口の名簿から外して、控えの施設へ戻す", back.world.characters[mover].location.id == "27"
                and entrance.characters == ["8"] and plain_spot(back) == ("0", "27", "0", "27"))
    ok &= check("その後に外しても、入口へは戻らない", modnpc.unplace(back, mover)
                and back.world.characters[mover].location is None and entrance.characters == ["8"])
    hidden = modnpc.hide(back)
    ok &= check("隠している間だけ `is_hidden` が真", modnpc.is_hidden(back))
    modnpc.restore(back, hidden)
    ok &= check("戻せば偽", not modnpc.is_hidden(back))
    modnpc.unregister(owner, mover, app=back)
    clerk = modnpc.register("331_clerk", key="clerk", fields={"name": "店の主人"})
    modnpc.spawn(back, clerk)
    data = back.save_data_dict["npcs"][clerk]
    ok &= check("居場所を持たない人には足さない", modnpc.place(back, clerk, "1", "30")
                and data["current_location"] is None and data["initial_location"]["facility"] is None)
    modnpc.unregister("331_clerk", clerk, app=back)
    hired = modnpc.register("320_hired", key="hired", hireable=True, fields={
        "name": "剣士", "initial_location": {"area": "0", "node": None, "facility": "27"}})
    modnpc.spawn(back, hired)
    ok &= check("雇える人物の帰る場所は変えない", modnpc.place(back, hired, "1", "30")
                and back.save_data_dict["npcs"][hired]["initial_location"]["facility"] == "27")
    modnpc.unregister("320_hired", hired, app=back)
    print("控える: 写しの無い控えからは組まない")
    snapshot = copy.deepcopy(modnpc._persisted_entry(back, owner, made)["snapshot"])
    modnpc._persist(back, owner, made, snapshot=None)
    ok &= check("作る途中で落ちた人は戻さない", made not in reload().world.characters)
    modnpc._persist(back, owner, made, snapshot=snapshot)
    modnpc.unregister(owner, made, app=reload())
    ok &= check("`unregister` で控えからも消え、次のロードで戻らない", made not in reload().world.characters)
    modnpc.purge()
    return ok


def check_speech():
    """詳細生成をくぐっても、MOD が書いた口調が残る。"""
    from instantale_modloader import llm
    ok = True
    owner = "336_speech"
    ctx = BaseCtx()
    ctx.runtime_dir, ctx.generation, ctx.state_dir = None, "speech", None
    ctx.resolve = lambda target: (None, None, None)
    ctx.on_ready = lambda *a, **k: (lambda func: func)
    modnpc.purge()
    llm.reset_requests()
    installed = getattr(sys, modnpc.INSTALLED_ATTR, None)
    # `132_` の代わり。先に登録され、答えの口調の後ろに癖を足す
    llm.on_request("132_like", ctx, managers=modnpc.DETAIL_MANAGER, after=lambda req: req.result.__setitem__(
        "speech_style", req.result["speech_style"] + "。語尾を伸ばす"))
    modnpc._install(ctx, None)
    detail = ctx.hooks[modnpc.DETAIL_GEN_TARGET]
    app = make_hire_app()

    def game(self, character):
        """ゲームの詳細生成の代わり。答えの口調を素データと実体に書く。"""
        answer = llm.send_through("scripts.llm.llm_manager:send_request", False,
                                  lambda *a, **k: {"speech_style": "丁寧語"},
                                  (modnpc.DETAIL_MANAGER, [{"role": "user", "content": "u"}], dict), {}, "x")
        character.speech_style = answer["speech_style"]

    modnpc.adopt(owner, ctx)
    print("口調: 詳細生成が作り直しても MOD の口調が残る")
    spoken, silent = [modnpc.create(app, owner, dict({"name": name, "job": "adventure"}, **extra), "0", "27")
                      for name, extra in (("剣士", {"speech_style": "一人称は俺"}), ("弓手", {}))]
    people = app.world.characters
    detail(game, app, people[spoken])
    ok &= check("MOD の口調に、後の MOD が足す癖だけが付く", people[spoken].speech_style == "一人称は俺。語尾を伸ばす")
    detail(game, app, people[silent])
    ok &= check("口調を書いていない人物は、ゲームの口調のまま", people[silent].speech_style == "丁寧語。語尾を伸ばす")
    people["8"].speech_style = "無口"
    detail(game, app, people["8"])
    ok &= check("本物の人物には触らない", people["8"].speech_style == "丁寧語。語尾を伸ばす")

    def broken(self, character):
        raise KeyError("8")

    try:
        detail(broken, app, people[spoken])
    except KeyError:
        pass
    ok &= check("ゲームが投げても、次の人物に口調を持ち越さない", getattr(modnpc._DETAILING, "speech", None) is None)
    setattr(sys, modnpc.INSTALLED_ATTR, installed)
    llm.reset_requests()
    modnpc.purge()
    return ok


def check_saving():
    """保存は別スレッドで走る。その間の読み書きと、重なった保存。"""
    ok = True
    owner = "320_hire"
    ctx = types.SimpleNamespace(wrap=lambda *a, **k: (lambda func: func), log=lambda *a, **k: None,
                                log_exc=lambda *a, **k: None, on_ready=lambda *a, **k: (lambda func: func),
                                resolve=lambda target: (None, None, None), superseded=lambda: False)
    modnpc.purge()
    heard = []
    modnpc.adopt(owner, ctx, on={"conversation_end": lambda info: heard.append(info["npc_id"])})
    app = make_hire_app()
    roster = app.world.areas["0"].adventurer_npcs
    one, two = [modnpc.create(app, owner, {"name": name, "job": "adventure"}, "0", "27") for name in ("剣士", "弓手")]

    print("保存の間: `adopt` のフックは作ったばかりの人にも効く")
    modnpc.fire("conversation_end", app, one)
    ok &= check("読み直さなくても呼ばれる", heard == [one])

    print("保存の間: 仲間のまま扱われる")
    app.add_party_member(one)
    app.add_party_member(two)
    party = app.party
    app.in_conversation = one
    hidden = modnpc.hide(app)
    ok &= check("反復では誰も見えない", list(app.party) == ["player", "8"])
    ok &= check("会話の相手が居ても、全員を id で引ける", one in app.party and app.party.get(two) is not None)
    ok &= check("`ui.party_member_ids` は隠した仲間も数える", ui.party_member_ids(app) == ["8", one, two])
    modnpc.restore(app, hidden)
    app.in_conversation = False
    ok &= check("済んだら元の辞書", app.party is party and list(party) == ["player", "8", one, two])

    print("保存の間: 書き換えが残る")
    hidden = modnpc.hide(app)
    roster.append("9")
    roster.remove("8")
    app.party[one] = app.world.characters[one]       # 詳細生成の後など、ゲームが同じ id に入れ直す
    late = modnpc.create(app, owner, {"name": "新人", "job": "adventure"}, "0", "27")
    seen = list(app.party) + roster + list(app.world.characters) + list(app.save_data_dict["npcs"])
    modnpc.restore(app, hidden)
    ok &= check("隠している間に入れ直した人も、作った人も保存には見えない", not any(modnpc.is_mod_npc(n) for n in seen))
    ok &= check("名簿に足した人と外した人はそのまま、隠した人は戻る", roster == ["9", one, two, late])
    modnpc.unregister(owner, late, app=app)

    app.party = {"8": app.party["8"], one: party[one], "player": party["player"], two: party[two]}
    app.escaped_member_in_battle = {}
    hidden = modnpc.hide(app)
    moved = ui.player_to_front(app)
    modnpc.restore(app, hidden)
    ok &= check("主人公を先頭へ置き直せる。隠した仲間も残る", moved and list(app.party) == ["player", "8", one, two])
    held = {"8": app.party.pop("8"), two: app.party.pop(two)}
    app.escaped_member_in_battle = held
    hidden = modnpc.hide(app)
    back, missing = ui.return_escaped(app)
    modnpc.restore(app, hidden)
    ok &= check("預かりの全員が仲間へ戻り、預かりは空になる", back == ["8", two] and not missing
                and list(app.party) == ["player", one, "8", two] and app.escaped_member_in_battle == {})
    view = modnpc._RosterView({"8": 1, one: 2}, [one])
    view.clear()
    ok &= check("見えている分だけを集めて空にする側は、隠した人を消さない", view.source == {one: 2} and one in view)
    enemies = {"1": "a", one: "b", "2": "c"}
    app.current_enemy_dict = enemies
    hidden = modnpc.hide(app)
    seen = list(enemies)
    enemies.pop("2")
    enemies["3"] = "d"
    modnpc.restore(app, hidden)
    ok &= check("敵の欄も、外した分だけ戻る", seen == ["1", "2"] and list(enemies.items()) ==
                [("1", "a"), (one, "b"), ("3", "d")])
    app.current_enemy_dict = {}

    print("保存の間: 重なった保存")
    roster[:] = ["8", one, two]
    first = modnpc.hide(app)
    modnpc.snapshot_all(app)
    second = modnpc.hide(app)
    entry = modnpc._persisted_entry(app, owner, two)
    ok &= check("隠している間の控えにも、仲間と名簿が入る", entry["party"] == [3, 4] and entry["rosters"] == ["0"])
    modnpc.restore(app, first)
    ok &= check("先に終わっても、もう片方が書いている間は隠したまま", list(app.party) == ["player", "8"] and roster == ["8"])
    modnpc.restore(app, second)
    ok &= check("最後に終わったら全部戻る", list(app.party) == ["player", one, "8", two] and roster == ["8", one, two]
                and not isinstance(app.party, modnpc._RosterView)
                and not isinstance(app.world.characters, modnpc._RosterView)
                and not isinstance(app.save_data_dict["npcs"], modnpc._RosterView))
    modnpc.restore(app, second)
    ok &= check("二度戻しても変わらない", list(app.party) == ["player", one, "8", two] and roster == ["8", one, two])

    print("戦闘で逃げた仲間")
    app.escaped_member_in_battle = {two: app.party.pop(two)}
    modnpc.snapshot_all(app)
    entry = modnpc._persisted_entry(app, owner, two)
    ok &= check("預かりに居ることを控える", entry["party"] is None and entry["escaped"] == [0, 1, 3])
    battle = {"party": ["player", "8"], "escaped_member_in_battle": [], "in_battle": True}
    modnpc._return_to_party(two, entry, battle)
    ok &= check("戦闘の途中のセーブなら預かりへ戻る", battle["escaped_member_in_battle"] == [two]
                and battle["party"] == ["player", "8"])
    after = {"party": ["player", one, "8"], "escaped_member_in_battle": [], "in_battle": False}
    modnpc._return_to_party(two, entry, after)
    ok &= check("外して戦闘を終えたセーブなら仲間へ戻る", after["party"] == ["player", one, "8", two]
                and after["escaped_member_in_battle"] == [])
    full = {"party": ["player", one, "8", "9"], "escaped_member_in_battle": [], "in_battle": False}
    modnpc._return_to_party(two, entry, full)
    ok &= check("人数が埋まっていれば戻さない", two not in full["party"])

    print("雇える人を `unregister` する")
    modnpc.unregister(owner, two, app=app)
    modnpc.unregister(owner, one, app=app)
    ok &= check("仲間・預かり・名簿・世界のどこにも残らない", not any(
        one in store or two in store for store in (
            app.party, app.escaped_member_in_battle, roster, app.world_dict["areas"]["0"]["adventurer_npcs"],
            app.world.characters, app.save_data_dict["npcs"], app.world.areas["0"].nodes["0"].facilities["27"].characters)))
    ok &= check("控えからも消える", modnpc._persisted_entry(app, owner, one) is None)
    getattr(sys, modnpc.ADOPT_ATTR).clear()
    modnpc.purge()
    return ok


def check_load_order(state_root):
    """MOD の読み込み後の処理が、`World.__init__` のフックの内側でも外側でも、その周回の人物が立つ（VERIFICATION.md §3.177）。"""
    ok = True
    owner = "331_order"
    hooks = {}
    modnpc._install(types.SimpleNamespace(wrap=lambda target, **k: (lambda func: hooks.setdefault(target, func)),
                                          superseded=lambda: False), None)
    generation = getattr(patch, "_generation", None)

    def register():
        return modnpc.register(owner, key="keeper-5-1", fields={"name": "主人"})

    def load(player, inside, before=None, fail=False, given=True):
        """`player` の周回を読む。`inside` なら MOD の `spawn` は `orig` の中で走る。`given` が偽なら `spawn` に世界を渡さない。"""
        save = {"npcs": {"7": {"name": "宿の主"}}, "world_data": {"name": "順番の世界"}, "player_data": {"name": player},
                "game_variables": {"party": ["player"], "original_party": ["player"]}}
        app = make_hire_app(save)
        app.player.name, app.world_dict["world_data"]["name"] = player, "順番の世界"
        world, app.world = app.world, before.world if before is not None else None

        def after_load():
            with modnpc.keyed(modnpc.state.playthrough_key_of_dict(save, None)):
                if register() not in world.characters:
                    modnpc.spawn(app, npc_id, world=world if given else None)

        def orig(self, save_data, app_, *args, **kwargs):
            modnpc.get(app, npc_id).character        # `world` を渡さずに引く MOD。`app.world` はまだ前の世界
            if inside:
                after_load()
            if fail:
                raise RuntimeError("broken save")

        register()
        hooks[modnpc.WORLD_TARGET](orig, world, save, app)
        if not inside:
            after_load()
        app.world = world
        return app

    def put(app, text):
        app.world.characters[npc_id].profile = text
        modnpc.snapshot_all(app)

    print("読み込みの順番: MOD の処理が内側でも外側でも、その周回の新しい記録から組む")
    try:
        for inside in (False, True):
            for reinjected in (False, True):
                for other in (False, True):
                    modnpc.registry().clear()
                    shutil.rmtree(os.path.join(state_root, "modnpc"), ignore_errors=True)
                    modnpc.bind_store(FakeCtx(state_root))
                    npc_id = register()
                    put(load("B", inside), "Bの主人")
                    modnpc.registry().clear()            # ゲームを起動し直した
                    put(load("A", inside), "Aの主人（前）")
                    modnpc.registry().clear()
                    now = load("A", inside)
                    if reinjected:
                        patch._generation = (getattr(patch, "_generation", None) or 0) + 1
                        register()
                    put(now, "Aの主人")
                    back = load("B" if other else "A", inside, before=now)
                    ok &= check("内側={} 注入し直し={} 別の周回={}".format(inside, reinjected, other),
                                back.world.characters[npc_id].profile == ("Bの主人" if other else "Aの主人")
                                and back.world.characters[npc_id] is not now.world.characters[npc_id])
        print("読み込みの順番: spawn に世界を渡さなくても、組み立て中の世界に載る")
        for other in (False, True):
            modnpc.registry().clear()
            shutil.rmtree(os.path.join(state_root, "modnpc"), ignore_errors=True)
            modnpc.bind_store(FakeCtx(state_root))
            npc_id = register()
            put(load("B", True), "Bの主人")
            modnpc.registry().clear()
            now = load("A", True)
            put(now, "Aの主人")
            back = load("B" if other else "A", True, before=now, given=False)
            ok &= check("別の周回={}".format(other),
                        back.world.characters[npc_id].profile == ("Bの主人" if other else "Aの主人")
                        and back.world.characters[npc_id] is not now.world.characters[npc_id]
                        and now.world.characters[npc_id].profile == "Aの主人")
        print("読み込みの順番: 組み立てに失敗したら、前の世界の記録を戻す")
        modnpc.registry().clear()
        now = load("A", True)
        modnpc.place(now, npc_id, "0", "27", owner=True)
        kept = {key: value for key, value in modnpc.registry()[npc_id].items() if key not in ("layers", "logged")}
        try:
            load("B", True, before=now, fail=True)
            raised = False
        except RuntimeError:
            raised = True
        record = modnpc.registry()[npc_id]
        ok &= check("例外はそのまま出て、実体・素データ・置き場所が元のまま", raised
                    and all(record.get(key) is value for key, value in kept.items())
                    and kept["character"] is now.world.characters[npc_id] and kept["placed"])
        ok &= check("組み立て中の世界の印が残らない", modnpc._BUILDING["world"] is None)
    finally:
        patch._generation = generation
        modnpc.registry().clear()
        modnpc.bind_store(FakeCtx(state_root))
    return ok


def talk_save(variables):
    """会話の続きの検査のセーブ。世界名と主人公の名（周回の鍵）と経過日数を持つ。"""
    return {"world_data": {"name": "会話の世界", "days_elapsed": 12},
            "player_data": {"name": "話し手"}, "npcs": {}, "game_variables": variables}


def check_talk(state_root):
    """会話の続き: セーブの写しから外して控え、読み込みで戻す。"""
    ok = True
    print("会話の続き: MOD の人物を指す分をセーブの写しから外す")
    shutil.rmtree(os.path.join(state_root, "modnpc"), ignore_errors=True)
    ctx = FakeCtx(state_root)
    modnpc.bind_talk_store(ctx)
    owner = "320_recruit"
    npc_id = modnpc.register(owner, key="talker", fields={"name": "話し相手"})
    other = modnpc.register(owner, key="bystander", fields={"name": "居合わせた人"})

    def start(target):
        return {"text": target, "spec": {"cls_name": "ConversationStartManager", "args": [target]}}

    back = {"text": "やめる", "spec": {"cls_name": "JustSetButtonToNormalPhase", "args": []}}
    move = {"text": "出る", "spec": {"cls_name": "MovePhaseManager", "args": ["2", "mod:331_x:2-1", "2"]}}
    free = {"cls_name": "FreeInputStart", "args": []}
    listing = [start("17"), start(npc_id), start(other), move, back]
    talking = {
        "party": ["player", "95"],
        "buttons": [{"text": "会話を終了する",
                     "spec": {"cls_name": "ConversationEndManager", "args": [npc_id, "user", "<行動>"]}}],
        "function_dict_correspond_to_input": {"cls_name": "ConversationPhaseManager", "args": ["自由入力", None]},
        "buttons_backup": listing, "input_backup": free,
        "buttons_backup_for_shopping": [], "input_backup_for_shopping": free,
        "in_conversation": npc_id, "in_action_in_conversation": False,
        "current_conversation_history": [{"role": "user", "content": "<行動: 話しかける>"}],
        "pending_employment": {"npc_id": npc_id, "price": 746},
    }
    data = talk_save(talking)
    before = copy.deepcopy(data)
    cleaned, kept = modnpc.strip_talk_from(data)
    new = cleaned["game_variables"]
    ok &= check("元の辞書は触らない", data == before and cleaned is not data)
    ok &= check("会話の旗が下りる", new["in_conversation"] is False and new["current_conversation_history"] == [])
    ok &= check("選択肢は会話の前の一覧から MOD の人物を除いたもの", new["buttons"] == [start("17"), move, back])
    ok &= check("MOD の施設の id は人物として扱わない", move in new["buttons_backup"])
    ok &= check("自由入力は会話の前のもの", new["function_dict_correspond_to_input"] == free)
    ok &= check("雇用の申し出を外す", new["pending_employment"] is None)
    ok &= check("書く写しに MOD の人物の id が無い", npc_id not in json.dumps(cleaned) and other not in json.dumps(cleaned))
    ok &= check("外した分は元の値", kept["in_conversation"] == npc_id and kept["buttons_backup"] == listing
                and kept["pending_employment"] == talking["pending_employment"])
    ok &= check("変えていない項目は控えない", "input_backup" not in kept and "party" not in kept)

    print("会話の続き: 外すものが無ければ元のまま")
    plain = talk_save({"buttons": [start("17"), back], "buttons_backup": [back], "in_conversation": "17",
                       "function_dict_correspond_to_input": free, "current_conversation_history": [{"role": "user"}]})
    same, nothing = modnpc.strip_talk_from(plain)
    ok &= check("ゲームの人物との会話は触らない", same is plain and nothing == {})
    ok &= check("game_variables の無い辞書（世界のデータ）は触らない",
                modnpc.strip_talk_from({"npcs": {}}) == ({"npcs": {}}, {}))

    print("会話の続き: 一覧を開いたままの保存")
    listed = talk_save({"buttons": [start(npc_id)], "buttons_backup": [], "in_conversation": False,
                        "function_dict_correspond_to_input": free, "current_conversation_history": []})
    cleaned_list, kept_list = modnpc.strip_talk_from(listed)
    ok &= check("MOD の人物しか居ない一覧は「やめる」だけにする（空にしない）",
                cleaned_list["game_variables"]["buttons"] == [modnpc.BACK_BUTTON])
    ok &= check("外したのは選択肢だけ", sorted(kept_list) == ["buttons"])
    # 置く「やめる」の字は、ゲームの訳の表（`scripts.languages:tr`）で引く
    before_lang = sys.modules.get("scripts.languages")
    fake_lang = types.ModuleType("scripts.languages")
    fake_lang.tr = lambda text: {"やめる": "Cancel"}.get(text, text)
    sys.modules["scripts.languages"] = fake_lang
    try:
        translated = modnpc.strip_talk_from(listed)[0]["game_variables"]["buttons"]
    finally:
        if before_lang is None:
            del sys.modules["scripts.languages"]
        else:
            sys.modules["scripts.languages"] = before_lang
    ok &= check("置く「やめる」の字はゲームの訳で書く",
                translated == [dict(modnpc.BACK_BUTTON, text="Cancel")])
    ok &= check("元の定数は書き換えない", modnpc.BACK_BUTTON["text"] == "やめる")

    print("会話の続き: 控えて戻す")
    key = "会話の世界×話し手"
    ok &= check("控えを書く", modnpc.keep_talk(cleaned, kept) is True)
    ok &= check("同じ中身なら書き直さない", modnpc.keep_talk(cleaned, kept) is False)
    ok &= check("ファイルは <周回の鍵>.talk", os.path.isfile(os.path.join(state_root, "modnpc", key + ".talk")))
    loaded = json.loads(json.dumps(cleaned))            # ファイルを読み直した形
    put = modnpc.put_talk_back(loaded, {npc_id: object(), other: object(), "17": object()})
    ok &= check("相手が居れば会話の続きが全部戻る", loaded["game_variables"] == talking and sorted(put) == sorted(kept))

    loaded = json.loads(json.dumps(cleaned))
    put = modnpc.put_talk_back(loaded, {other: object(), "17": object()})
    got = loaded["game_variables"]
    ok &= check("相手が居なければ会話は戻さない", got["in_conversation"] is False and "buttons" not in put
                and got["pending_employment"] is None)
    ok &= check("一覧は居る人の分だけ戻す", got["buttons_backup"] == [start("17"), start(other), move, back])

    loaded = json.loads(json.dumps(cleaned))
    loaded["game_variables"]["buttons"] = [back]         # MOD なしで遊んで保存し直した
    ok &= check("印が合わないセーブには戻さない",
                modnpc.put_talk_back(loaded, {npc_id: object(), other: object()}) == []
                and loaded["game_variables"]["in_conversation"] is False)
    loaded = json.loads(json.dumps(cleaned))
    loaded["world_data"]["days_elapsed"] = 13
    ok &= check("日数が進んだセーブには戻さない", modnpc.put_talk_back(loaded, {npc_id: object()}) == [])

    print("会話の続き: 外すものが無くなったら控えを空にする")
    ok &= check("空にして書く", modnpc.keep_talk(plain, {}) is True)
    loaded = json.loads(json.dumps(cleaned))
    ok &= check("空の控えからは戻さない", modnpc.put_talk_back(loaded, {npc_id: object()}) == [])
    ok &= check("控えの無い周回では何も書かない",
                modnpc.keep_talk(talk_save({"buttons": []}) | {"player_data": {"name": "別の人"}}, {}) is False
                and not os.path.isfile(os.path.join(state_root, "modnpc", "会話の世界×別の人.talk")))
    modnpc.unregister(owner)
    return ok


def main():
    ok = True
    sys.modules["scripts.characters"] = types.SimpleNamespace(
        Character=FakeCharacter)
    modnpc.purge()
    # 関所はゲームの `save_game` に当てるもので、偽の環境には無い。
    # `spawn` は関所が今の世代で立っていなければ載せない（実機で踏んだ穴）ので、
    # ここでは立っていることにする。
    modnpc.gate_is_live = lambda: True
    state_root = os.path.join(HERE, os.pardir, os.pardir, "out", "test", "state")
    shutil.rmtree(os.path.join(state_root, "modnpc"), ignore_errors=True)
    modnpc.bind_store(FakeCtx(state_root))

    print("層: 同じ持ち主は積み重ならない")
    npc_id = modnpc.register("229_probe", key="clerk", fields={"name": "受付"})
    modnpc.register("229_probe", key="clerk", fields={"name": "受付", "job": "inn"})
    modnpc.register("330_real_estate", npc_id=npc_id, fields={"job": "guild"})
    ok &= check("id は mod: の文字列", npc_id == "mod:229_probe:clerk")
    ok &= check("持ち主2人で層は2つ", len(modnpc.layers(npc_id)) == 2)
    ok &= check("後から積んだ層が勝つ", modnpc.fields_of(npc_id)["job"] == "guild")
    ok &= check("entries が持ち主で絞れる",
                modnpc.entries("330_real_estate") == [npc_id])

    print("組む: 能力値の6鍵が渡る")
    built = modnpc.build(modnpc.fields_of(npc_id))
    ok &= check("Character が組めた", built is not None)
    ok &= check("名前が入る", getattr(built, "name", None) == "受付")
    ok &= check("6鍵が揃っている",
                sorted(built.original_ability_scores) == sorted(ABILITY_KEYS))
    # 2（詳細生成済み）で組むとゲームが会話の直前に埋めない（実機）。
    ok &= check("level_of_detail は 1（生成直後の住人と同じ）",
                built.config.get("level_of_detail") == 1)

    print("載る: 文字列の id で名簿に載り、素データの写しが置かれる")
    app, world, facility, plain = make_app()
    character = modnpc.spawn(app, npc_id)
    ok &= check("名簿に mod: の id が載る", npc_id in world.characters)
    ok &= check("実体は組んだもの", world.characters[npc_id] is character)
    ok &= check("二度呼んでも組み直さない",
                modnpc.spawn(app, npc_id) is character)
    ok &= check("npc_id_of が名簿から引ける",
                modnpc.npc_id_of(app, character) == npc_id)
    # ゲームの詳細生成は `save_data_dict['npcs'][id]` へ書く（実機: 無いと KeyError）。
    ok &= check("素データの写しが save_data_dict['npcs'] に居る",
                npc_id in app.save_data_dict["npcs"])
    ok &= check("world_dict['npcs'] にも同じ辞書",
                app.world_dict["npcs"].get(npc_id) is app.save_data_dict["npcs"].get(npc_id))
    ok &= check("写しは33項目の並び",
                tuple(app.save_data_dict["npcs"][npc_id]) == tuple(modnpc.npcs.NEW_NPC_TEMPLATE))

    print("置く: 施設の名簿と主、実体の location")
    ok &= check("置けた", modnpc.place(app, npc_id, "1", "5", owner=True))
    ok &= check("施設の名簿に載る", facility.characters == [npc_id])
    ok &= check("主になった", facility.owner == npc_id)
    # 「会話する」の一覧は各人物の `.location` を施設と突き合わせる（実機）。
    ok &= check("location が施設オブジェクト", character.location is facility)
    ok &= check("current_area がエリア", character.current_area is world.areas["1"])

    print("置く: 主にするが「会話する」の一覧には出さない（330 の大家）")
    # 同じ施設の主を2人重ねない（外す順と戻す順が主の控えを取り違える）。
    # 受付はいったん外し、大家の検査の後で置き直す。
    modnpc.unplace(app, npc_id)
    quiet = modnpc.register("330_home", key="keeper-1", fields={"name": "大家"})
    modnpc.spawn(app, quiet)
    ok &= check("置けた", modnpc.place(app, quiet, "1", "5", owner=True, listed=False))
    ok &= check("主にはなる", facility.owner == quiet)
    ok &= check("施設の名簿には載せない", quiet not in facility.characters)
    ok &= check("location を据えない（＝一覧に出ない）",
                getattr(world.characters.get(quiet), "location", None) is not facility)
    ok &= check("控えにも「出さない」が残る",
                (modnpc._persisted_entry(app, "330_home", quiet) or {}).get("place")
                == ["1", "5", True, False])

    print("置く: 一覧に出さない人は、保存を通しても出ないまま")
    persisted = []
    real_persist = modnpc._persist

    def counting_persist(*args, **kwargs):
        persisted.append(kwargs)
        return real_persist(*args, **kwargs)

    modnpc._persist = counting_persist
    try:
        hidden_q = modnpc.hide(app)
        ok &= check("保存の間は主から外れる", facility.owner == "7")
        modnpc.restore(app, hidden_q)
    finally:
        modnpc._persist = real_persist
    ok &= check("保存の後も施設の名簿に載らない", quiet not in facility.characters)
    ok &= check("保存の後も location を据えない",
                getattr(world.characters.get(quiet), "location", None) is not facility)
    ok &= check("保存の後、主には戻る", facility.owner == quiet)
    ok &= check("保存の後も控えは「出さない」のまま",
                (modnpc._persisted_entry(app, "330_home", quiet) or {}).get("place")
                == ["1", "5", True, False])
    ok &= check("保存の間の外し・戻しは控えを書かない",
                not any("place" in kw for kw in persisted))

    print("置く: 一覧に出さない人は、ゲームが実体を作り直しても出ないまま")
    remade = FakeCharacter(name="大家", original_ability_scores=dict(
        (key, 10) for key in ABILITY_KEYS))
    remade.config = {"level_of_detail": 2, "is_player": False, "is_dead": False}
    world.characters[quiet] = remade                 # 詳細生成の後に本体がやること
    modnpc.get(app, quiet).character                 # 差し替えに気付かせる
    ok &= check("置き直しが要ると分かる", modnpc.replace_if_stale(app, quiet))
    ok &= check("置き直しても施設の名簿に載らない", quiet not in facility.characters)
    ok &= check("置き直しても location を据えない",
                getattr(remade, "location", None) is not facility)
    ok &= check("置き直しても主のまま", facility.owner == quiet)
    ok &= check("置き直しても控えは「出さない」のまま",
                (modnpc._persisted_entry(app, "330_home", quiet) or {}).get("place")
                == ["1", "5", True, False])
    modnpc.unplace(app, quiet)
    modnpc.unregister("330_home", quiet, app=app)
    ok &= check("主が元の値に戻る", facility.owner == "7")
    modnpc.place(app, npc_id, "1", "5", owner=True)  # 受付を置き直す（後の検査のため）

    print("隠す: 保存の間だけ引き上げる")
    # 実セーブの `game_variables.buttons_backup` には
    # `ConversationStartManager(args=[<id>])` が入っている（確認済み）。
    # 一覧を出したまま保存すると `mod:` の id がそこへ焼かれ、MOD を外した後に押すと落ちる。
    app.buttons.append({"text": "受付", "spec": {"cls_name": "ConversationStartManager",
                                                 "args": [npc_id]}})
    app.buttons_backup = [{"text": "受付", "spec": {"cls_name": "ConversationStartManager",
                                                    "args": [npc_id]}},
                          {"text": "やめる", "spec": {"cls_name": "JustSetButtonToNormalPhase",
                                                      "args": []}}]
    app.function_correspond_to_input = {"cls_name": "ConversationInQuestStart",
                                        "args": [npc_id]}
    app.party = ["player", npc_id]
    app.original_party = ["player", npc_id]
    app.current_enemy_dict = {npc_id: {"name": "受付"}}
    hidden = modnpc.hide(app)
    # 反復からは消えるが id では引ける（保存は別スレッドで、その間にゲームが引く。
    # 外していた頃は `KeyError` で落ちた。実機）。
    ok &= check("保存の間、id では引ける", world.characters.get(npc_id) is character
                and npc_id in world.characters)
    ok &= check("保存の間、反復には出ない",
                npc_id not in list(world.characters) and npc_id not in dict(world.characters.items()))
    # C レベルの複製（`dict(view)` / `json`）も内部の格納しか見ない。そこにも出ない。
    ok &= check("保存の間、dict(view) にも出ない", npc_id not in dict(world.characters)
                and len(world.characters) == 1)
    world.characters["99"] = object()
    ok &= check("保存中の書き込みは元へ通る", "99" in world.characters.source)
    app.save_game()
    modnpc.restore(app, hidden)
    ok &= check("保存の後、素の辞書に戻る", type(world.characters) is dict)
    world.characters.pop("99", None)
    saved = app.saved
    ok &= check("保存の瞬間、名簿に mod: が無い",
                all(not key.startswith("mod:") for key in saved["roster"]))
    ok &= check("保存の瞬間、施設の名簿が素", saved["facility"] == [])
    ok &= check("保存の瞬間、主が元の値", saved["owner"] == "7")
    ok &= check("保存の瞬間、素データの写しが反復に出ない",
                saved["plain"] == ["7"] and saved["plain_copy"] == ["7"])
    # 選択肢は落とさない。落とすと、一覧を出したまま保存したセーブが
    # 「やめる」だけの画面で戻る（実機。店で主人の一覧を出したまま保存→ロード）。
    ok &= check("保存の瞬間、選択肢はそのまま（一覧を出したまま保存しても『やめる』だけにならない）",
                npc_id in saved["buttons"] and npc_id in saved["buttons_backup"])
    ok &= check("保存の瞬間、自由入力の spec に mod: が無い", npc_id not in saved["input"])
    ok &= check("保存の瞬間、パーティに mod: が無い",
                saved["party"] == ["player"] and saved["original_party"] == ["player"])
    ok &= check("保存の瞬間、敵の一覧に mod: が無い", saved["enemies"] == [])
    ok &= check("他の選択肢も残る",
                "DisplayTalkChoice" in saved["buttons"] and "やめる" in saved["buttons_backup"])
    ok &= check("保存の後、名簿に戻る", npc_id in world.characters)
    ok &= check("保存の後、施設にも戻る", facility.characters == [npc_id])
    ok &= check("保存の後、主に戻る", facility.owner == npc_id)
    ok &= check("保存の後、素データの写しが戻る",
                type(app.save_data_dict["npcs"]) is dict and npc_id in app.save_data_dict["npcs"])
    ok &= check("保存の後、選択肢・自由入力・パーティ・敵が戻る",
                any(npc_id in json.dumps(e, ensure_ascii=False) for e in app.buttons)
                and app.function_correspond_to_input.get("args") == [npc_id]
                and app.party == ["player", npc_id]
                and app.original_party == ["player", npc_id]
                and npc_id in app.current_enemy_dict)
    app.buttons = [app.buttons[0]]
    app.buttons_backup = []
    app.function_correspond_to_input = {"cls_name": "FreeInputStart", "args": []}
    app.party = ["player"]
    app.original_party = ["player"]
    app.current_enemy_dict = {}

    print("隠す: 途中で投げても、そこまでに外したものは戻る")
    app.party = ["player", npc_id]
    app.current_enemy_dict = {npc_id: {"name": "受付"}}
    real_unplace = modnpc._unplace

    def broken_unplace(*args, **kwargs):
        raise RuntimeError("施設から外す途中の失敗")

    modnpc._unplace = broken_unplace
    partial = {}
    try:
        try:
            modnpc.hide(app, into=partial)
        except RuntimeError:
            pass
    finally:
        modnpc._unplace = real_unplace
    ok &= check("投げる前に外したパーティは控えに積まれている",
                app.party == ["player"] and partial.get("scrubbed"))
    modnpc.restore(app, partial)
    ok &= check("途中までの控えでパーティと敵が戻る",
                app.party == ["player", npc_id] and npc_id in app.current_enemy_dict)
    ok &= check("施設の置き場所もそのまま", facility.characters == [npc_id]
                and facility.owner == npc_id)
    ok &= check("外せなかった人の「元の主」は取り直さない",
                modnpc.registry()[npc_id]["placed"][2] == "7")
    app.party = ["player"]
    app.current_enemy_dict = {}

    print("写す: 保存のたびに実体が控えへ写り、読み直しで写しから組み直す")
    character.current_log = ["受付と話した"]
    character.physical_integrity = 42
    character.config["is_dead"] = True
    porter = modnpc.register("229_probe", key="porter", fields={"name": "荷運び"})
    modnpc.spawn(app, porter)
    modnpc.place(app, porter, "1", "5")
    saves = []
    found = modnpc.store()
    real_save = found.save
    found.save = lambda key, bucket=None: saves.append(key) or real_save(key, bucket)
    try:
        both = modnpc.snapshot_all(app)
    finally:
        del found.save
    ok &= check("控えの書き出しは何人いても1回",
                sorted(both) == sorted([npc_id, porter]) and len(saves) == 1)
    ok &= check("2人とも写る", ((modnpc._persisted_entry(app, "229_probe", porter) or {})
                               .get("snapshot") or {}).get("name") == "荷運び")
    modnpc.unplace(app, porter)
    modnpc.unregister("229_probe", porter, app=app)
    done = modnpc.snapshot_all(app)
    entry = modnpc._persisted_entry(app, "229_probe", npc_id)
    ok &= check("写した", done == [npc_id] and entry is not None)
    ok &= check("写しに記憶・属性・config が入る",
                entry["snapshot"].get("current_log") == ["受付と話した"]
                and entry["snapshot"].get("config", {}).get("is_dead") is True)
    ok &= check("実行時のオブジェクトは写さない", "location" not in entry["snapshot"])
    ok &= check("存在と置き場所も控えに在る（主か・一覧に出すかも）",
                entry["spawned"] is True and entry["place"] == ["1", "5", True, True])
    ok &= check("state/modnpc/<世界>.json に書かれている",
                os.path.isfile(modnpc.store().path("検査の世界")))
    modnpc.forget()
    ok &= check("捨てると実体と写しの材料が消える",
                modnpc.registry()[npc_id]["character"] is None
                and modnpc.registry()[npc_id]["snapshot"] is None)
    app2, world2, fac2, _plain2 = make_app()
    done = modnpc.restore_world(app2, world=world2, save_data_dict=app2.world_dict)
    ok &= check("控えの分だけ戻る", done == [("229_probe", npc_id)])
    rebuilt = world2.characters.get(npc_id)
    ok &= check("写しから組み直される（記憶が戻る）",
                rebuilt is not None and rebuilt.current_log == ["受付と話した"]
                and rebuilt.config.get("is_dead") is True)
    ok &= check("宣言時の初期値は写しに負ける", rebuilt.name == "受付")
    ok &= check("置き場所も戻る", fac2.characters == [npc_id] and fac2.owner == npc_id)

    print("取っ手: 読み書きとも実体へ素通し。素データの口は無い")
    v = modnpc.get(app2, npc_id)
    g = modnpc.get(app2, "7")
    ok &= check("居ない id は None", modnpc.get(app2, "999") is None)
    ok &= check("is_mod の見分け", v.is_mod and not g.is_mod)
    ok &= check("33項目がプロパティで読める", v.name == "受付" and g.profile == "この街で宿を継いだ")
    ok &= check("名前の違いを吸収（ability_scores）",
                sorted(v.ability_scores) == sorted(ABILITY_KEYS))
    ok &= check("config の鍵", v.is_dead is True and v.level_of_detail == 1)
    v.is_dead = False
    ok &= check("config へ書ける（実体と写しは同じ辞書）",
                rebuilt.config["is_dead"] is False and v.data["config"]["is_dead"] is False)
    v.profile = "受付係。今日は休み"
    ok &= check("プロパティへの書き込みは実体と写しの両方へ",
                rebuilt.profile == "受付係。今日は休み" and v.data["profile"] == "受付係。今日は休み")
    v.physical_integrity = 7
    ok &= check("知らない属性も実体へ素通し", rebuilt.physical_integrity == 7 and v.physical_integrity == 7)
    ok &= check("正規 NPC の data は無い（素データはここから触らない）", g.data is None)
    ok &= check("location は施設の実体", v.location is fac2)
    ok &= check("snapshot() でいまの写しが取れる", v.snapshot().get("profile") == "受付係。今日は休み")
    v.unplace()
    ok &= check("メソッドは既存の関数を呼ぶ", fac2.characters == [] and v.location is not fac2)
    v.despawn()
    ok &= check("降ろした後は in_world が偽（実体は記録に残るので exists は真）",
                not v.in_world and v.exists and modnpc.get(app2, npc_id) is not None)
    ok &= check("降ろすと控えは spawned=False",
                modnpc._persisted_entry(app2, "229_probe", npc_id)["spawned"] is False)
    ok &= check("降ろすと素データの写しも消える",
                npc_id not in app2.save_data_dict["npcs"] and npc_id not in app2.world_dict["npcs"])

    print("外す: 層を外しても本物は世界から消えない。控えも消える")
    modnpc.register("903_test", npc_id="7", notes=lambda info: "密偵の噂")
    modnpc.unregister("903_test", "7", app=app2)
    ok &= check("本物は名簿に残る", "7" in world2.characters)
    ok &= check("記録は消える", "7" not in modnpc.registry())
    modnpc.spawn(app2, npc_id)
    modnpc.unregister("229_probe", npc_id, app=app2)
    ok &= check("ModNPC の持ち主を外すと控えも消える（spawned=False が書き戻らない）",
                modnpc._persisted_entry(app2, "229_probe", npc_id) is None)
    ok &= check("別の持ち主の層が残っていれば記録は残る", npc_id in modnpc.registry())

    print("名簿が真実: ゲームが実体を作り直したら、置き場所を新しい実体へ据え直す")
    modnpc.register("229_probe", key="clerk", fields={"name": "受付"})
    placed_one = modnpc.spawn(app2, npc_id)
    modnpc.place(app2, npc_id, "1", "5", owner=True)
    rebuilt_by_game = FakeCharacter(name="受付", original_ability_scores=dict(
        (key, 10) for key in ABILITY_KEYS))
    rebuilt_by_game.config = {"level_of_detail": 2, "is_player": False, "is_dead": False}
    world2.characters[npc_id] = rebuilt_by_game         # 詳細生成の後に本体がやること
    ok &= check("取っ手は名簿の実体を返す",
                modnpc.get(app2, npc_id).character is rebuilt_by_game)
    ok &= check("記録も名簿に合わせる",
                modnpc.registry()[npc_id]["character"] is rebuilt_by_game)
    ok &= check("置き直しが要ると分かる", modnpc.replace_if_stale(app2, npc_id))
    ok &= check("新しい実体が施設に立つ",
                getattr(rebuilt_by_game, "location", None) is fac2
                and fac2.owner == npc_id)
    ok &= check("古い実体はもう見ない", placed_one is not modnpc.get(app2, npc_id).character)
    ok &= check("二度目は置き直さない", not modnpc.replace_if_stale(app2, npc_id))
    modnpc.unplace(app2, npc_id)

    print("組み直す: 注入し直した世代だけ実体を組み直す")
    # 登録簿は注入をまたいで生きる。前の版で組んだ実体を使い回すと、
    # `build` を直しても古い実体が同じ場所で落ちる（実機）。
    # 逆に「登録し直したら捨てる」だと、塗り直しのたびに層を積む MOD が毎回組み直す。
    # それを避けて MOD が「層は一度だけ」にすると前の版の層が残る（実機。331 の notes）。
    patch.set_generation("gen1")
    modnpc.register("229_probe", key="clerk", fields={"name": "受付"})
    stale = modnpc.spawn(app2, npc_id)
    modnpc.register("229_probe", key="clerk", fields={"name": "受付２"},
                    notes=lambda info: "同じ世代の積み直し")
    ok &= check("同じ世代の積み直しでは実体を捨てない",
                modnpc.registry()[npc_id]["character"] is stale)
    ours = [l for l in modnpc.layers(npc_id) if l["owner"] == "229_probe"]
    ok &= check("それでも層は新しいほうに入れ替わる",
                len(ours) == 1 and callable(ours[0].get("notes")))
    patch.set_generation("gen2")
    modnpc.register("229_probe", key="clerk", fields={"name": "受付２"})
    ok &= check("注入し直した世代では実体が捨てられた",
                modnpc.registry()[npc_id]["character"] is None)
    seen_world = {}
    real_place, real_unplace = modnpc.place, modnpc.unplace
    modnpc.place = lambda *a, **k: seen_world.setdefault("place", k.get("world"))
    modnpc.unplace = lambda *a, **k: seen_world.setdefault("unplace", k.get("world"))
    try:
        other_world = object()
        handle = modnpc.get(app2, npc_id, world=other_world)
        handle.place("1", "10")
        handle.unplace()
    finally:
        modnpc.place, modnpc.unplace = real_place, real_unplace
    ok &= check("取っ手の place / unplace は取っ手の世界を渡す（World.__init__ の中で前の世界に置かない）",
                seen_world.get("place") is other_world and seen_world.get("unplace") is other_world)
    modnpc.get(app2, npc_id).snapshot()               # spawn より前に取っ手から読む（保存の関所など）
    ok &= check("組み直しを待つ間に読んでも、名簿の古い実体を記録に戻さない",
                modnpc.registry()[npc_id]["character"] is None)
    fresh_one = modnpc.spawn(app2, npc_id)
    ok &= check("組み直された（写しが在るので名前は写しのまま）",
                fresh_one is not stale and fresh_one.name == "受付")
    modnpc.registry()[npc_id]["snapshot"] = None
    patch.set_generation("gen3")
    modnpc.register("229_probe", key="clerk", fields={"name": "受付２"})
    ok &= check("写しが無ければ宣言の初期値で組む", modnpc.spawn(app2, npc_id).name == "受付２")
    patch.set_generation(None)

    print("会話中の保存: その会話から再開できるように痕跡を残す")
    # ゲームは会話の途中を保存して再開できる（`in_conversation` に相手の id、
    # 選択肢は会話のもの）。相手の id を落とすと再開できない（実機）。
    talking = modnpc.register("915_test", key="shoptalk", fields={"name": "主人"})
    modnpc.spawn(app2, talking)
    other = modnpc.register("915_test", key="passerby", fields={"name": "通行人"})
    modnpc.spawn(app2, other)
    app2.in_conversation = talking
    app2.buttons = [
        {"text": "この話から依頼を作る",
         "spec": {"cls_name": "JustSetButtonToNormalPhase", "args": [talking]}},
        {"text": "通行人に話しかける",
         "spec": {"cls_name": "ConversationStartManager", "args": [other]}},
    ]
    hidden3 = modnpc.hide(app2)
    ok &= check("会話の相手は旗に残る", app2.in_conversation == talking)
    ok &= check("会話の相手を指す選択肢も残る",
                any(talking in json.dumps(e, ensure_ascii=False) for e in app2.buttons))
    # 選択肢は誰を指していても落とさない（落とすと一覧を出したまま保存した
    # セーブが「やめる」だけの画面で戻る）。
    ok &= check("他の MOD の NPC を指す選択肢も残る",
                any(other in json.dumps(e, ensure_ascii=False) for e in app2.buttons))
    ok &= check("相手は名簿の反復からは隠れる",
                talking not in list(world2.characters)
                and world2.characters.get(talking) is not None)
    modnpc.restore(app2, hidden3)
    ok &= check("保存が終われば選択肢も戻る",
                sum(1 for e in app2.buttons) == 2)
    app2.in_conversation = False
    app2.buttons = [{"text": "会話する", "spec": {"cls_name": "DisplayTalkChoice", "args": []}}]
    modnpc.unregister("915_test", talking, app=app2)
    modnpc.unregister("915_test", other, app=app2)

    print("持ち物: 品ごとに辞書へ均して控え、ゲームに作り直させる")
    # 入れ物（`ItemContainer`）も品（`Item`）も JSON に落ちない。
    # 素直に控えると持ち物が丸ごと落ちて、店の在庫がロードで消える（実機）。
    shop_id = modnpc.register("915_test", key="shopkeeper", fields={"name": "店主"})
    keeper = modnpc.spawn(app2, shop_id)
    app2.generate_item_from_dict(
        {"name": "銀の小刀", "item_type": "weapon", "value": 300,
         "width_slots": 1, "height_slots": 2}, "7", keeper)
    modnpc.snapshot_all(app2)
    snap = (modnpc._persisted_entry(app2, "915_test", shop_id) or {}).get("snapshot") or {}
    kept = (snap.get("inventory") or {}).get("7") or {}
    ok &= check("品が控えに写る（セーブと同じ項目）",
                kept.get("name") == "銀の小刀" and kept.get("item_type") == "weapon"
                and kept.get("height_slots") == 2)
    ok &= check("控えは JSON に落ちる",
                json.dumps(snap.get("inventory"), ensure_ascii=False) is not None)
    modnpc.forget()
    world2.characters.pop(shop_id, None)     # ロードの形（名簿も空）
    app2.made_items[:] = []
    modnpc.restore_world(app2, world=world2, save_data_dict=app2.save_data_dict)
    back = modnpc.get(app2, shop_id).character
    made = back.inventory.inventory.get("7")
    ok &= check("ロードで品が戻る", getattr(made, "name", None) == "銀の小刀")
    ok &= check("作り直すのはゲーム自身", ("7", "銀の小刀") in app2.made_items)
    ok &= check("入れ物は作り直さない（中身だけ入れ替える）",
                not isinstance(back.inventory, dict))
    modnpc.unregister("915_test", shop_id, app=app2)

    print("窓口: 誰にでも効く層と notes が1つの複製にまとまる")
    # 311 / 317 / 321 / 403 が4本とも自前で持っていた手順（相手を複製して profile に足す）を
    # 関所が1回でやる。順は priority → id 指定 → ANY → 積んだ順。同じ文章は1つに畳む。
    modnpc.purge()
    modnpc.register("311_test", modnpc.ANY, notes=lambda info: "記憶: 前に会った", priority=10)
    modnpc.register("317_test", modnpc.ANY, notes=lambda info: "評判: 街で知られている")
    modnpc.register("403_test", modnpc.ANY, notes=lambda info: "記憶: 前に会った")   # 311 と同文
    modnpc.register("321_test", modnpc.ANY, notes=lambda info: None)                # 何も足さない
    modnpc.register("903_test", npc_id="7", notes=lambda info: "この人だけ: 密偵")
    modnpc.register("905_test", modnpc.ANY, notes=lambda info: "要約には足さない",
                    sites={"conversation_resolver"})
    app3, world3, _f3, plain3 = make_app()
    ok &= check("ANY の層は has_layers に効く", modnpc.has_layers("7") and modnpc.has_layers("99"))
    stack = modnpc.layers_for("7")
    ok &= check("順は priority → id 指定 → ANY → 積んだ順",
                [l["owner"] for l in stack] == ["903_test", "317_test", "403_test", "321_test",
                                                "905_test", "311_test"])
    args = {"messages": [], "character_instance": plain3}
    info = {"site": "conversation_starter", "app": app3, "npc_id": "7",
            "character": plain3, "args": args}
    chars, owners = modnpc.apply_notes(info, stack)
    clone = args["character_instance"]
    ok &= check("引数の相手が複製に差し替わる", clone is not plain3)
    ok &= check("本物の profile は触らない", plain3.profile == "この街で宿を継いだ")
    ok &= check("複製の profile は素の文 + 足した文",
                clone.profile.startswith("この街で宿を継いだ\n\n") and chars > 0)
    ok &= check("同じ文章は1つに畳む", clone.profile.count("記憶: 前に会った") == 1)
    ok &= check("持ち主は繋いだ順（畳んだ分と None は含まない）",
                owners == ["903_test", "317_test", "403_test"])
    ok &= check("要約向けの層は会話には足さない", "要約には足さない" not in clone.profile)
    info2 = {"site": "conversation_resolver", "app": app3, "npc_id": "7",
             "character": plain3, "args": {"character_instance": plain3}}
    _text2, owners2 = modnpc.compose_notes(info2, stack)
    ok &= check("sites を指定した層は要約にだけ足す", owners2 == ["905_test"])

    print("飲む: 層のフックが投げても止まらない（下の ERROR は飲んだ記録）")
    calls = []

    def boom(info):
        calls.append(info["site"])
        raise RuntimeError("フックの中の失敗")

    def quiet(info):
        calls.append(info["owner"])
        return True

    modnpc.register("905_broken", npc_id="7", on={"world": boom})
    modnpc.register("906_quiet", npc_id="7", on={"world": quiet})
    results = modnpc.fire("world", app3, "7")
    ok &= check("投げた層の後も次が呼ばれる", "906_quiet" in calls)
    ok &= check("戻り値は投げなかった層のぶん", ("906_quiet", True) in results)

    print("名前: その世界で使われている名前を1か所から答える")
    # 人を作る MOD が名前を決める前に見る（同名だと、名前でしか相手を引けない
    # 場所で別人に当たる。実機。VERIFICATION.md §3.68）。
    app3.player = types.SimpleNamespace(name="主人公")
    app3.save_data_dict["npcs"]["9"] = {"name": "客A"}
    ellen = modnpc.register("330_real_estate", key="keeper-6", fields={"name": "エレン"})
    used = modnpc.names_in_use(app3)
    ok &= check("実行時の名簿から拾う", "宿の主" in used)
    ok &= check("セーブの素データからも拾う", "客A" in used)
    ok &= check("プレイヤーも入る", "主人公" in used)
    # 層は世界をまたいで残る（前に読んだ周回の人物の層もそのまま）。
    # 今の世界に居ない人の名前を数えると、今の人物が理由なく改名される。
    ok &= check("層だけで世界に居ない人は数えない", "エレン" not in used)
    modnpc.spawn(app3, ellen)
    used = modnpc.names_in_use(app3)
    ok &= check("他の MOD の人物も、世界に居れば拾う", "エレン" in used)
    ok &= check("重複は畳む", len(used) == len(set(used)))
    hidden_names = modnpc.hide(app3)
    try:
        during_save = modnpc.names_in_use(app3)
    finally:
        modnpc.restore(app3, hidden_names)
    ok &= check("保存の間（名簿の反復から隠れていても）拾う", "エレン" in during_save)
    skipped = modnpc.names_in_use(app3, skip=[ellen])
    ok &= check("skip に渡した id の名前は数えない", "エレン" not in skipped)
    app4, _world4, _f4, _plain4 = make_app()
    app4.player = types.SimpleNamespace(name="前の主人公")
    ok &= check("別の世界では、前の世界で組んだ人を数えない",
                "エレン" not in modnpc.names_in_use(app4))
    # `World.__init__` の中では `app` の名簿・辞書・主人公がまだ前の周回のことがある。
    newcomer = FakeCharacter(name="新しい住人", original_ability_scores=dict(
        (key, 10) for key in ABILITY_KEYS))
    world5 = FakeWorld({"8": newcomer}, {})
    save5 = {"npcs": {"8": {"name": "新しい住人"}, "10": {"name": "客B"}},
             "player_data": {"name": "次の主人公"}}
    loading = modnpc.names_in_use(app4, world=world5, save_data_dict=save5)
    ok &= check("world= の名簿から拾う", "新しい住人" in loading)
    ok &= check("save_data_dict= の素データと主人公から拾う",
                "客B" in loading and "次の主人公" in loading)
    ok &= check("渡したときは app 側の名簿・素データ・主人公を数えない",
                "宿の主" not in loading and "前の主人公" not in loading)
    modnpc.unregister("330_real_estate", ellen, app=app3)

    print("鍵: keyed の間だけ控えの鍵が立ち、抜けると元へ戻る")
    with modnpc.keyed("鍵の検査A"):
        outer = modnpc._current_key(app3)
        with modnpc.keyed("鍵の検査B"):
            inner = modnpc._current_key(app3)
        back_to_outer = modnpc._current_key(app3)
        with modnpc.keyed(None):
            empty = modnpc._current_key(app3)
    ok &= check("立っている間はその鍵", outer == "鍵の検査A" and inner == "鍵の検査B")
    ok &= check("入れ子を抜けると外側の鍵に戻る", back_to_outer == "鍵の検査A")
    ok &= check("空の鍵は何も立てない", empty == "鍵の検査A")
    ok &= check("抜けると鍵は消える", not hasattr(sys, modnpc._KEY_OVERRIDE_ATTR))
    keyed_id = modnpc.register("229_probe", key="keyed", fields={"name": "鍵の人"})
    with modnpc.keyed("鍵の検査A"):
        modnpc.spawn(app3, keyed_id)
        in_keyed = modnpc._persisted_entry(app3, "229_probe", keyed_id)
    ok &= check("keyed の間の spawn はその鍵の控えへ書く",
                (in_keyed or {}).get("spawned") is True
                and os.path.isfile(modnpc.store().path("鍵の検査A")))
    ok &= check("app から決まる鍵の控えには書かない",
                modnpc._persisted_entry(app3, "229_probe", keyed_id) is None)
    modnpc.unregister("229_probe", keyed_id, app=app3)

    ok &= check_hireable()
    ok &= check_kept()
    ok &= check_speech()
    ok &= check_saving()
    ok &= check_talk(state_root)
    ok &= check_load_order(state_root)

    print("片付け: purge で登録簿が空になる")
    modnpc.register("229_probe", key="clerk", fields={"name": "受付"})
    modnpc.spawn(app3, npc_id)
    modnpc.purge(app3)
    ok &= check("登録簿が空", modnpc.registry() == {})
    ok &= check("世界からも降りた", npc_id not in world3.characters)

    # 保存の間に名簿から隠すかはローダの設定（`settings/loader.json`）で決める。
    # 元は `229_` の設定がモジュールの旗を書き換えていた。
    import tempfile
    with tempfile.TemporaryDirectory() as base:
        runtime = os.path.join(base, "runtime")
        os.makedirs(os.path.join(base, "settings"))
        flag_ctx = FakeCtx(os.path.join(base, "state"))
        flag_ctx.runtime_dir = runtime
        modnpc._read_lift_roster(flag_ctx, None)
        ok &= check("loader.json が無ければ隠す", modnpc.LIFT_ROSTER is True)
        with io.open(os.path.join(base, "settings", "loader.json"), "w",
                     encoding="utf-8") as fh:
            json.dump({"modnpc_lift_roster": False}, fh)
        modnpc._read_lift_roster(flag_ctx, None)
        ok &= check("loader.json で切れる", modnpc.LIFT_ROSTER is False)
        with io.open(os.path.join(base, "settings", "loader.json"), "w",
                     encoding="utf-8") as fh:
            json.dump({"modnpc_lift_roster": "no"}, fh)
        modnpc._read_lift_roster(flag_ctx, None)
        ok &= check("真偽値でなければ既定へ戻る", modnpc.LIFT_ROSTER is True)
    modnpc.LIFT_ROSTER = True

    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
