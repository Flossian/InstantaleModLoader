# -*- coding: utf-8 -*-
"""935_town_residents（開発中）をゲーム抜きで通す。

    python tools/tests/test_wip_town_residents.py

  名前     … 「村の老人」のような呼び方だけの人を外し、「義男」「安達」は残す
  抽選     … 1か所の上限を守る。割合 0 では動かない。無くなった場所の人は必ず移る
  下書き   … 町の生成の返答から住民を拾い、街の名前と施設名が合う街だけへ移す
  置く     … 街に着くと雇えない ModNPC として、入口・裏の事務所・自由生成施設・別ノード以外へ置く
  移る     … 7日未満は動かない。90日進んでも抽選は1回。日が進むだけでは何も起きない
  居続ける … 着いた直後と読み込み直後は、主人公が居る場所の人を出し入れしない
  留守     … 抽選した人の一部は街に居なくなり、次の抽選で戻る。動かない設定・割合 0 では全員が街に居る
  一覧     … 「会話する」の一覧で、この MOD の人だけ名前の後ろに「（住人）」が付く
  補う     … 足りない分だけ1回頼む。失敗しても繰り返さない。別のセーブを開いたら置かない
  次の周回 … 同じ世界の別の主人公にも同じ住民が出て、もう頼まない
  控え     … ModNPC の控えが消えたら置き直す。死んだ人は動かさず、代わりも置かない
"""
import importlib.util
import json
import os
import random
import shutil
import sys
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
STATE_DIR = os.path.join(ROOT, "out", "test", "state_town_residents")
OUT_DIR = os.path.join(ROOT, "out", "test", "town_residents")
sys.path.insert(0, os.path.join(ROOT, "runtime"))

from instantale_modloader import llm as real_llm  # noqa: E402
from instantale_modloader import talk_affinity  # noqa: E402

MOD_DIR, MOD = find_mod("_town_residents")
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
class Facility:
    def __init__(self, facility_id, facility_type, name):
        self.id, self.facility_type, self.name = facility_id, facility_type, name
        self.owner, self.characters = None, []


class Area:
    def __init__(self, area_id, name, nodes):
        self.id, self.name = area_id, name
        self.nodes = {str(i): types.SimpleNamespace(facilities={f.id: f for f in node}) for i, node in enumerate(nodes)}


class Character:
    def __init__(self, name, location=None, level=None):
        self.name, self.location = name, location
        self.config = {"is_dead": False, "difficulty_level": level}


class InstantaleApp:
    in_conversation = None


KINDS = (("1", "entrance", "門"), ("2", "ward", "商業区"), ("3", "inn", "灯り亭"), ("4", "general_store", "雑貨屋"),
         ("5", "backroom_office", "裏の事務所"), ("6", "free", "見世物小屋"), ("7", "guild", "会館"))
OPEN = {"2", "3", "4", "7"}


def make_app(hero="主人公", town="パハ", world="住民の検査世界"):
    here = [Facility(*one) for one in KINDS] + [Facility("mod:x:1", "ward", "MODの区画")]
    twin = [Facility("1" + key, kind, name) for key, kind, name in KINDS]
    app = InstantaleApp()
    area = Area("0", town, [here, twin])
    owner = Character("宿の主", here[2], level=6)
    here[2].owner = "50"
    app.world = types.SimpleNamespace(areas={"0": area}, characters={"50": owner}, days_elapsed=10)
    app.player = types.SimpleNamespace(name=hero, current_area=area, location=here[0])
    app.save_data_dict = {"world_data": {"world_name": world, "days_elapsed": 10, "overview": "干上がった海の世界"},
                          "player_data": {"name": hero}, "npcs": {}, "areas": {"0": {"size": "town"}}}
    app.world_dict = {"world_data": {"world_name": world}}
    return app


def days(app, count):
    app.world.days_elapsed += count
    app.save_data_dict["world_data"]["days_elapsed"] += count


def go(app, facility_id):
    """主人公が場所を移る。窓口が呼ぶ順（移る直前に `before`）を再現する。"""
    HOOKS["facility"](types.SimpleNamespace(app=app))
    app.player.location = next(f for node in app.player.current_area.nodes.values()
                               for f in node.facilities.values() if f.id == facility_id)


# ---------------------------------------------------------------- 窓口の代わり
HOOKS, CREATED, PLACED, ASKS, ANSWER, LAYERS = {}, [], [], [], {}, set()
HIDDEN = [False]            # 保存のために隠している最中か


def fake_create(app, owner, fields, area_id, facility_id, *, config=None, enrolled=True, hireable=True, write=None):
    npc_id = "mod:{}:{}".format(owner, len(CREATED))
    CREATED.append({"id": npc_id, "fields": fields, "config": config, "hireable": hireable, "at": facility_id})
    LAYERS.add(npc_id)
    character = Character(fields["name"])
    character.config.update(config)
    app.world.characters[npc_id] = character
    fake_place(app, npc_id, area_id, facility_id, first=True)
    return npc_id


def fake_place(app, npc_id, area_id, facility_id, write=None, first=False):
    app.world.characters[npc_id].location = next(
        f for node in app.world.areas[area_id].nodes.values() for f in node.facilities.values() if f.id == facility_id)
    if not first:
        PLACED.append((npc_id, facility_id))
    return True


def fake_unplace(app, npc_id):
    app.world.characters[npc_id].location = None
    return True


def fake_ask(ctx, manager, messages, **kw):
    ASKS.append((manager, messages, kw))
    if callable(ANSWER.get("before")):
        ANSWER["before"]()
    return ANSWER.get("data")


class Ctx(BaseCtx):
    mod_name = os.path.basename(MOD_DIR)


def start(keep_state=False, **settings):
    """MOD を読み込み直して `apply` する。戻り値はモジュール。"""
    for name in [one for one in sys.modules if one.startswith("town_residents_mod")]:
        del sys.modules[name]
    spec = importlib.util.spec_from_file_location("town_residents_mod", MOD, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules["town_residents_mod"] = module
    spec.loader.exec_module(module)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    if not keep_state:
        shutil.rmtree(STATE_DIR, ignore_errors=True)
        del CREATED[:]
        LAYERS.clear()
    del PLACED[:], ASKS[:]
    ANSWER.clear()
    module.RNG = random.Random(3)
    for key, value in dict({"AWAY_CHANCE_PERCENT": 0}, **settings).items():
        setattr(module, key, value)
    real = module.modnpc
    module.modnpc = types.SimpleNamespace(
        install=lambda ctx, write=None: None, create=fake_create, place=fake_place, unplace=fake_unplace,
        is_mod_npc=real.is_mod_npc, owner_of_id=real.owner_of_id,
        adopt=lambda owner, ctx, hireable=True, write=None: HOOKS.update(adopt=hireable),
        layers=lambda npc_id: [1] if npc_id in LAYERS else [], default_relationship=real.default_relationship,
        is_hidden=lambda app: HIDDEN[0],
        names_in_use=lambda app: [c.name for c in app.world.characters.values()] + [app.player.name])
    module.arrivals = types.SimpleNamespace(FACILITY="facility", AREA="area", on=lambda owner, ctx, kinds, before=None,
                                            after=None, write=None: HOOKS.update({kinds[0]: before or after}))
    module.choices = types.SimpleNamespace(
        Choice=module.choices.Choice, provide=lambda ctx, screen, offer=None: HOOKS.update(offer=offer))
    module.loads = types.SimpleNamespace(
        LOAD="load", NEW_GAME="new", on=lambda owner, ctx, kinds, after=None, write=None: HOOKS.update(load=after),
        on_settled=lambda owner, ctx, fn, **kw: HOOKS.update(settled=fn))
    module.jobs = types.SimpleNamespace(
        Worker=lambda ctx, run, **kw: types.SimpleNamespace(enqueue=run),
        rebind=lambda worker, ctx, run, write: types.SimpleNamespace(enqueue=run))
    module.llm = types.SimpleNamespace(
        as_dict=real_llm.as_dict, language_name=real_llm.language_name, add_language_rule=lambda m, lang: m,
        output_language=lambda: "ja", create_structure=lambda *a, **kw: dict, ask=fake_ask,
        on_request=lambda owner, ctx, **kw: HOOKS.update(town=kw["after"], managers=kw["managers"]))
    ctx = Ctx(out_dir=OUT_DIR, state_dir=STATE_DIR)
    module.apply(ctx)
    module.ctx = ctx
    return module


def row(name, **more):
    return dict({"name": name, "category": "old man", "description": name + "の紹介。", "personality": "穏やか",
                 "look_description": "痩せている", "image_generation_prompt": ["old man", "robe"]}, **more)


def answer_row(name):
    return {"name": name, "category": "woman", "description": name + "の暮らし。", "personality": "陽気",
            "look_description": "赤い頭巾", "look": "woman, red hood, apron"}


def town_answer(names, town="パハ", facilities=("商業区", "灯り亭", "雑貨屋")):
    HOOKS["town"](types.SimpleNamespace(
        message=[{"role": "user", "content": "- settlement_name: {}\n- size: town".format(town)}],
        result={"settlement_structure": [{"name": facilities[0], "locations": [{"name": n} for n in facilities[1:]]}],
                "residents": [row(name) for name in names]}))


def arrive(app):
    HOOKS["area"](types.SimpleNamespace(app=app))


def spots(app):
    return {key: c.location.id if c.location else None
            for key, c in app.world.characters.items() if key.startswith("mod:")}


def state_file(*parts):
    path = os.path.join(STATE_DIR, *parts)
    return json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else None


# ================================================================ 名前と抽選
module = start()
rules = module.rules
for name in ("村の老人", "無名の住民", "塩の掘り手", "村の子供たち", "an old man", "", "見張りの男", "老練の商人", "しおの家の使い", "町のお喋り役",
             "見習いの青年", "門番", "宿屋の女将", "老紳士", "吟遊詩人", "Village Elder", "Old Fisherman", "widow"):
    check("呼び方だけの名前を外す: {!r}".format(name), not rules.has_own_name(name))
for name in ("塩掘りのバシル", "義男", "綾女", "安達", "マーサ", "ヨハン老人", "老婆ハンナ", "Old Tom", "バシル青年", "Tom Baker", "土屋", "守屋"):
    check("固有の名前は残す: {!r}".format(name), rules.has_own_name(name))

check("名前の後ろの読み仮名を外す", rules.person_of({"name": "潮見 凪（しおみ なぎ）", "description": "x"})["name"] == "潮見 凪")

rng = random.Random(1)
now = {"a": "2", "b": "2", "c": "9", "d": None}
for _ in range(300):
    drawn = rules.draw(now, ["2", "3", "4"], 50, 2, rng)
    if set(drawn) != set(now) or max(list(drawn.values()).count(p) for p in "234") > 2 or "9" in drawn.values():
        check("抽選は上限2人を守り、無い場所を選ばない", False, drawn)
        break
else:
    check("抽選は上限2人を守り、無い場所を選ばない", True)
still = rules.draw(now, ["2", "3", "4"], 0, 2, rng)
check("割合 0 では今の場所に居続ける", still["a"] == still["b"] == "2")
check("空きが無くても全員の居場所が決まる", len(rules.draw(dict.fromkeys("abcde"), ["2"], 50, 2, rng)) == 5)
drawn = [rules.draw({"a": "2", "b": rules.HOME, "c": rules.HOME, "d": None}, ["2", "3", "4"], 50, 2, rng, away=40)
         for _ in range(4000)]
share = sum(list(one.values()).count(rules.HOME) for one in drawn[:]) / 16000
check("留守の人も抽選で戻り、留守になる人も出る", {one["b"] for one in drawn} == {rules.HOME, "2", "3", "4"}
      and {one["a"] for one in drawn} == {rules.HOME, "2", "3", "4"} and 0.3 < share < 0.6, share)
check("留守の割合が 0 なら必ず戻る", all(rules.draw({"b": rules.HOME}, ["2"], 0, 2, rng)["b"] == "2" for _ in range(50)))
people = dict.fromkeys("abcd", "2")
for _ in range(400):
    people = rules.draw(people, ["2", "3", "4"], 50, 2, rng, away=40)
    share = share * 0.99 + 0.01 * list(people.values()).count(rules.HOME) / 4
check("続けて抽選しても留守の割合に落ち着く", 0.2 < share < 0.6, share)
check("日付が戻ったら抽選する", rules.is_due(50, 10, 7) and not rules.is_due(10, 16, 7) and rules.is_due(10, 17, 7))

# ================================================================ 拾って置く
check("雇えない人物として名乗る", HOOKS["adopt"] is False and HOOKS["managers"] == "create_settlement_detail")
town_answer(["バシル", "村の老人", "ハリマ", "ナディア", "オマル"], facilities=("商業区", "灯り亭", "雑貨屋"))
town_answer(["別人A", "別人B", "別人C", "別人D"], facilities=("港", "酒場", "市場"))
app = make_app()
arrive(app)
names = sorted(one["fields"]["name"] for one in CREATED)
check("施設名の合う返答の住民だけが置かれる", names == sorted(["バシル", "ハリマ", "ナディア", "オマル"]), names)
check("足りているので頼まない", not ASKS)
check("居てよい場所だけに居る（別ノード・入口・裏・自由生成・MOD の建物は除く）", set(spots(app).values()) <= OPEN, spots(app))
made = CREATED[0]
check("雇えず、強さは街の主に揃える", made["hireable"] is False and made["config"]["difficulty_level"] == 6
      and isinstance(made["fields"]["look"], list) and made["fields"]["job"] == "resident", made)
check("移した下書きは消え、別の街の分は残る", len(state_file("town_residents_drafts.json")) == 1)
check("セーブの辞書には書かない", app.save_data_dict["npcs"] == {})

# ================================================================ 居場所
before = spots(app)
go(app, "2")
days(app, 6)
go(app, "3")
check("7日未満は動かない", spots(app) == before and not PLACED)
days(app, 90)
check("日が進むだけでは動かない", not PLACED)
arrive(app)
check("着いた直後は、主人公の居る場所（3）の人を出し入れしない",
      all(spots(app)[key] == where for key, where in before.items() if where == "3")
      and not any(where == "3" for _key, where in PLACED), PLACED)
del PLACED[:]
go(app, "2")
go(app, "4")
check("同じ日にもう一度移っても抽選しない", not PLACED)
days(app, 90)
HIDDEN[0] = True
go(app, "2")
check("保存の最中は居場所が読めないので、抽選しない", not PLACED)
HIDDEN[0] = False
go(app, "2")
count = len(PLACED)
check("90日後に移ると1人につき1回まで", 0 < count <= 4 and len({key for key, _w in PLACED}) == count, PLACED)
check("同じ所への置き直しをしない・上限2人", max(list(spots(app).values()).count(p) for p in OPEN) <= 2)
module.MOVE_CHANCE_PERCENT = 0
del PLACED[:]
days(app, 30)
go(app, "3")
check("割合 0 の設定では動かない", not PLACED)

# 死んだ人は動かさず、代わりも置かない。控えの消えた人は置き直す
module.MOVE_CHANCE_PERCENT = 100
dead, lost = CREATED[0]["id"], CREATED[1]["id"]
app.world.characters[dead].config["is_dead"] = True
days(app, 30)
go(app, "4")
check("死んだ住民は動かない", dead not in {key for key, _w in PLACED} and len(CREATED) == 4 and not ASKS)
LAYERS.discard(lost)
del app.world.characters[lost]
go(app, "2")
check("ModNPC の控えが消えた人は置き直す", len(CREATED) == 5
      and CREATED[-1]["fields"]["name"] == CREATED[1]["fields"]["name"])

# ================================================================ 留守
module = start(AWAY_CHANCE_PERCENT=40, MOVE_CHANCE_PERCENT=100)
town_answer(["バシル", "ハリマ", "ナディア", "オマル"])
app = make_app()
arrive(app)
seen_home, seen_back, wrong, last = 0, 0, [], spots(app)
for _ in range(40):
    days(app, 10)
    go(app, "2")
    now, home = spots(app), []
    for part in state_file("town_residents", os.listdir(os.path.join(STATE_DIR, "town_residents"))[0])["areas"].values():
        home = part["home"]
    if sorted(home) != sorted(key for key, where in now.items() if where is None):
        wrong.append((home, now))
    seen_home += sum(where is None and last[key] is not None for key, where in now.items())
    seen_back += sum(where is not None and last[key] is None for key, where in now.items())
    last = now
check("留守になる人と戻る人が出て、控えと合う", seen_home > 5 and seen_back > 5 and not wrong, (seen_home, seen_back, wrong[:1]))
check("留守の間も同じ人のまま、作り直しも補充もしない", len(CREATED) == 4 and not ASKS)
module.MOVE_CHANCE_PERCENT = 0
go(app, "3")
check("動かない設定にすると、留守の人が戻る", None not in spots(app).values(), spots(app))
start(AWAY_CHANCE_PERCENT=100, MOVE_CHANCE_PERCENT=0)
town_answer(["バシル", "ハリマ", "ナディア", "オマル"])
app = make_app()
arrive(app)
check("動かない設定では、最初から留守にしない", len(CREATED) == 4 and None not in spots(app).values())

# ================================================================ 「会話する」の一覧
def talk_button(text, npc_id, cls_name="ConversationStartManager"):
    return {"text": text, "spec": types.SimpleNamespace(cls_name=cls_name, args=[npc_id])}


buttons = [talk_button("バシル", CREATED[0]["id"]), talk_button("宿の主", "50"), talk_button("教官", "mod:331_x:keeper"),
           talk_button("やめる", None, "JustSetButtonToNormalPhase"), {"text": "壊れたボタン"}]
got = HOOKS["offer"](app, types.SimpleNamespace(buttons=buttons))
check("この MOD の人だけに印を付け、元のボタンの場所に出す", len(got) == 1 and got[0].replace
      and got[0].base is buttons[0] and got[0].text.startswith("バシル") and got[0].text != "バシル"
      and got[0].on_press is None, got)
check("この MOD の人だけ、会話で好感度が動く相手として知らせる", talk_affinity.included(app, CREATED[0]["id"])
      and not talk_affinity.included(app, "mod:331_x:keeper") and not talk_affinity.included(app, "50"))
check("元のボタンの文字は変えない", buttons[0]["text"] == "バシル")
check("住民の居ない一覧には何もしない", HOOKS["offer"](app, types.SimpleNamespace(buttons=buttons[1:])) is None)

# ================================================================ 足りない分を書かせる
module = start()
town_answer(["バシル", "村の老人"])
ANSWER["data"] = {"residents": [answer_row("ザイナブ"), answer_row("村人たち"), answer_row("宿の主"),
                                answer_row("カリム"), answer_row("ライラ"), answer_row("余分な人")]}
app = make_app()
arrive(app)
check("足りない3人を1回で頼む", len(ASKS) == 1 and "ちょうど3人" in ASKS[0][1][0]["content"], ASKS)
text = ASKS[0][1][0]["content"]
check("プロンプトに世界・街・施設・使えない名前が入る",
      all(word in text for word in ("干上がった海の世界", "パハ", "灯り亭", "宿の主")), text)
check("呼び方だけの人と名前の重なる人を除いて4人そろう", sorted(o["fields"]["name"] for o in CREATED)
      == sorted(["バシル", "ザイナブ", "カリム", "ライラ"]), [o["fields"]["name"] for o in CREATED])
check("英語タグはリストになる", CREATED[-1]["fields"]["look"][0] == "woman" or "woman" in CREATED[-1]["fields"]["look"])
check("書かせた住民も、主人公の居る場所には置かない", app.player.location.id not in spots(app).values())
go(app, "2")
go(app, "3")
check("そろった後は頼まない", len(ASKS) == 1)

# 次の主人公
start(keep_state=True)
del CREATED[:]
app = make_app(hero="次の主人公")
arrive(app)
check("同じ世界の次の主人公にも同じ住民が出る", sorted(o["fields"]["name"] for o in CREATED)
      == sorted(["バシル", "ザイナブ", "カリム", "ライラ"]) and not ASKS)
check("周回ごとの控えは主人公ごとに分かれる", len(os.listdir(os.path.join(STATE_DIR, "town_residents"))) == 2
      and len(os.listdir(os.path.join(STATE_DIR, "town_residents_pool"))) == 1)

# 失敗・切・別のセーブ
start()
app = make_app()
for _ in range(3):
    arrive(app)
check("答えが無くても繰り返さない", len(ASKS) == 1 and not CREATED)
HOOKS["load"](None)
arrive(app)
check("読み込み直したらもう一度だけ頼む", len(ASKS) == 2)
start(FILL_MISSING=False)
arrive(make_app())
check("オフなら頼まない", not ASKS and not CREATED)
start()
app = make_app()
ANSWER.update(data={"residents": [answer_row("ザイナブ")]}, before=lambda: setattr(app, "world", make_app().world))
arrive(app)
check("待つ間に読み込み直されたら置かず、控えには残す", len(ASKS) == 1 and not CREATED
      and os.listdir(os.path.join(STATE_DIR, "town_residents_pool")))
start()
app = make_app()
app.save_data_dict["areas"]["0"]["size"] = "dungeon"
arrive(app)
go(app, "2")
check("街でない土地では何もしない", not ASKS and not CREATED)
app = make_app()
app.world_dict = {}
arrive(app)
check("世界の名前が読めなければ何もしない", not ASKS and not CREATED)

# ================================================================ 宣言
data = json.load(open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8"))
wrong = [key for key, one in data["settings"].items() if getattr(module, key, None) is None]
fresh = start(**{key: one["default"] for key, one in data["settings"].items() if key == "AWAY_CHANCE_PERCENT"})
source = open(MOD, encoding="utf-8").read()
check("留守の割合の既定値がコードと同じ",
      "AWAY_CHANCE_PERCENT = {} ".format(data["settings"]["AWAY_CHANCE_PERCENT"]["default"]) in source)
check("mod.json の既定値がコードと同じ", not wrong and all(
    getattr(fresh, key) == one["default"] for key, one in data["settings"].items()))
check("例外の記録が無い", not fresh.ctx.errors, fresh.ctx.errors)

print("\n{} failure(s)".format(len(failures)))
sys.exit(1 if failures else 0)
