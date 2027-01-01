# -*- coding: utf-8 -*-
"""132_npc_variety をゲーム抜きで通す。

    python tools/tests/test_npc_variety.py

確認するもの:

  見分け     単体（【生成するNPC】＋型に look_description）と町（【NPCの生成要素】＋settlement_name）と
             さいころの主人公（プレイヤーキャラクター・ランダムに・才能点）だけ。
             衛兵・闘技場（型が look）と 320 の募集、さいころの後の立ち絵の要素は触らない。
             種が付いた本文は2度目は触らない
  主人公     同梱の表では年齢と、土地に住む人の軸（ここにいる理由・今の悩み・町での評判）が付かない
  組み立て   外見→性格→来歴の順で、各節の中は順が混ざる。鍵=値の形も軸の名前も載らない。
             軸の本数は設定どおり。割合 0 で何も足さない
  町         必須施設の主5人＋住民＋冒険者を番号で名指しし、人数は設定どおり
  表         同梱の表が読める。手元の seeds.json が優先される。壊れた句はその1件だけ捨てる。
             知らない鍵は無視。表が無ければ何も足さない。ファイルが変わったら読み直す
  人でない   単体生成の名前か概要が人形・魔物・竜などを指すなら触らない（[SKIP] を残す）。
             見るのは名前と概要の行だけ
  経路       偽の LlamaCppClient の chat に流すと user 本文だけが伸び、system は変わらず、
             送られた本文に種があり、[SEED] がログに残る
  小さな表   注入時の自己検証だった確かめ（単体・衛兵・人でない・町・主人公・割合0）を固定の入力で通す
  年齢       見た目の語（look と look_description）から幅を決め、同じ人物はいつも同じ年齢になる。
             20歳以外の人物・詳細がまだ無い人物・年齢の分からない人物は変えない。セーブと画面の人物の両方へ書く
  英語表示   英語のプロンプトの印（【NPC to generate】・[NPC Generation Elements]・one player character）で見分け、
             英語の見出し・添え書き・呼び方・句の繋ぎで足す。人でない語は語の境目で見る。
             日本語の頼みは英語表示で、英語の頼みは日本語表示で触らない。表に無い言語は何もしない。
             同梱の英語の表は日本語の表と同じ形（軸・句の数・割合・drops・not_for）で、性別の語が無い。
             表は seeds.en.json → seeds.default.en.json → 日本語の表の順。1句の上限は言語ごと
"""

import importlib.util
import io
import json
import os
import random
import shutil
import sys
import tempfile
import time
import types
import typing

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import i18n, llm             # noqa: E402


MOD_DIR, MOD_PATH = find_mod("_npc_variety")


def load_mod():
    spec = importlib.util.spec_from_file_location(
        "mod_npc_variety", MOD_PATH, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module           # 同じフォルダの twists・worldfit を読めるように
    spec.loader.exec_module(module)
    return module


mod = load_mod()

failures = []
passed = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + (("  -- " + str(detail)[:300]) if (detail and not cond) else ""))
    (passed if cond else failures).append(name)


# ---------------------------------------------------------------- 年齢
def check_ages():
    ages = sys.modules[mod.__name__ + ".ages"]
    for look, text, span in (
            (["young woman", "red hair"], "", ages.YOUNG), (["middle-aged man"], "", ages.MIDDLE),
            (["(middle aged woman:1.3),"], "", ages.MIDDLE), (["old man."], "", ages.OLD),
            (["old rugged man"], "", ages.OLD), (["1old woman, 1female doctor,"], "", ages.OLD),
            (["teenage girl,"], "", ages.TEEN), (["young_girl"], "", ages.CHILD),
            (["cyberpunk", "large build young man"], "", ages.YOUNG),
            (["1girl, solo, young woman, old book"], "", ages.YOUNG),
            (["full body, 1girl, 17 years old"], "", (17, 17)), (["17-year-old girl"], "", (17, 17)),
            (["muscular man"], "煤けた肌。", ages.ADULT), (["muscular man"], "皺だらけの老人。", ages.OLD),
            (["middle-aged man"], "四十路の疲れが顔に出ている。", (40, 49)),
            (["young man"], "Looks barely twenty.", (19, 22)),
            (["old scars across the back", "worn leather"], "", None), (["armored guard"], "重厚な鎧。", None),
            ([], "", None), (None, None, None)):
        got = ages.span_of(look, text)
        check("年齢: {!r} / {!r}".format(look, text), got == span, got)

    class Person(object):
        def __init__(self, npc_id):
            self.id, self.age = npc_id, 20

    def npc(name, look, age=20, detail=2):
        return {"name": name, "look": look, "look_description": "", "age": age, "config": {"level_of_detail": detail}}

    def new_app():
        app = type("App", (), {})()
        app.save_data_dict = {"npcs": {"1": npc("甲", ["old man"]), "2": npc("乙", ["old man"], age=46),
                                       "3": npc("丙", ["old man"], detail=1), "4": npc("丁", ["stone golem"])}}
        app.world = type("World", (), {})()
        app.world.characters = {key: Person(key) for key in ("1", "2", "3", "4")}
        return app

    app, other = new_app(), new_app()
    changed = ages.settle(app)
    ages.settle(other)
    npcs = app.save_data_dict["npcs"]
    check("年齢: 変えるのは、20歳で詳細があり、見た目から分かる人物だけ",
          [name for name, _age in changed] == ["甲"] and 60 <= npcs["1"]["age"] <= 76
          and [npcs[key]["age"] for key in "234"] == [46, 20, 20], npcs)
    check("年齢: 画面の人物にも書く", app.world.characters["1"].age == npcs["1"]["age"])
    check("年齢: 同じ人物はいつも同じ年齢", other.save_data_dict["npcs"]["1"]["age"] == npcs["1"]["age"])
    check("年齢: 2回目は変えない", ages.settle(app) == [])
    check("年齢: 詳細が作られた直後の1人は、まだ level_of_detail が 1 でも決める", [name for name, _age in ages.settle(app, "3", {"3": app.world.characters["3"]})] == ["丙"]
          and app.world.characters["3"].age == npcs["3"]["age"] >= 60)
    ctx = BaseCtx()
    ctx.patches = lambda: {}
    aging = ages.install(ctx, "132_npc_variety", lambda: True, lambda line: None)
    decrease, old, hero = ctx.hooks[ages.DECREASE_TARGET], Person("1"), Person(None)
    old.age = hero.age = 75
    check("年齢: NPC の強さは年齢で落ちず、主人公はゲームのまま",
          decrease(lambda one: -0.37, old) == 1 and decrease(lambda one: -0.37, hero) == -0.37)
    app.save_data_dict = None
    check("年齢: セーブが無ければ何もしない", ages.settle(app) == [])

    # 生成の時。返答の年齢を控えて、人物が世界に入った時に書く
    def made(category, look, age=None):
        return dict({"name": look, "category": category, "look_description": look}, **({} if age is None else {"age": age}))

    rng = random.Random(1)
    for person, adult, want, by_ai in (
            (made("old man", "白い髭", 71), False, (71, 71), True), (made("old woman", "背が曲がる", 92), False, (92, 92), True),
            (made("young man", "細身", 24), False, (24, 24), True), (made("young man", "細身", 20), False, (21, 34), False),
            (made("old woman", "皺", 22), False, (60, 76), False), (made("middle-aged man", "髭"), False, (36, 58), False),
            (made("middle-aged man", "髭", 0), False, (36, 58), False), (made("young woman", "四十路の疲れ", 44), False, (44, 44), True),
            (made("teenage girl", "そばかす", 16), False, (16, 16), True), (made("young woman", "尖った耳", 18), True, (21, 34), False),
            (made("teenage girl", "尖った耳", 16), True, (21, 34), False), (made("young man", "細身", 300), False, (21, 34), False),
            (made("young man", "細身", True), False, (21, 34), False)):
        age, said = ages.born_age(person, rng, adult)
        check("年齢: 返答 {}{}".format(person, "（成人だけの種類）" if adult else ""), want[0] <= age <= want[1] and age != 20 and said == by_ai, age)
    check("年齢: 年頃の分からない返答は決めない", ages.born_age(made("golem", "石の体"), rng) == (None, False))
    check("年齢: 幅の中から 20 は選ばない", all(ages.pick(random.Random(seed), (19, 21)) != 20 for seed in range(40))
          and ages.pick(rng, (20, 20)) is None)

    aging.remember([(made("old man", "白い髭", 71), False)])
    world = {"npcs": {"7": npc("別名", ["old man"], detail=1), "8": npc("他人", ["old man"], detail=1),
                      "9": npc("手で直した", ["old man"], age=33, detail=1)}}
    for key in ("7", "9"):
        world["npcs"][key]["look_description"] = "白い髭"
    aging.settle(world)
    check("年齢: 倍率のフックが当たっていなければ、生まれる人物に書かない", world["npcs"]["7"]["age"] == 20)
    here = new_app()
    aging.after_detail(here, here.world.characters["1"])
    check("年齢: 倍率のフックが当たっていなければ、既に居る人物にも書かない", here.save_data_dict["npcs"]["1"]["age"] == 20)
    ctx.patches = lambda: {ages.DECREASE_TARGET: ["132_npc_variety"]}
    aging.after_detail(here, here.world.characters["1"])
    check("年齢: 当たっていれば、詳細が作られた直後に書く", here.save_data_dict["npcs"]["1"]["age"] >= 60)
    copy = {"npcs": {"7": dict(world["npcs"]["7"])}}
    aging.settle(world)
    check("年齢: 生まれる人物に、名前が変わっていても外見の文で結び付けて書く", [world["npcs"][key]["age"] for key in "789"] == [71, 20, 33], world)
    aging.settle(copy)
    check("年齢: 世界とセーブの両方に書ける", copy["npcs"]["7"]["age"] == 71)
    value = dict(npc("別名", ["old man"], detail=1), look_description="白い髭")
    seen = ctx.hooks[ages.GENERATE_TARGET](lambda one, key, character_value: character_value["age"], object(), "7", character_value=value)
    check("年齢: Character を組む前に書く", seen == 71)
    for index in range(ages.BORN_LIMIT + 5):
        aging.born.remember("外見{}".format(index), 30)
    check("年齢: 控えは増え続けない", len(aging.born.ages) == ages.BORN_LIMIT)
    check("年齢: pydantic の型でなければ欄を足さない", ages.with_age(None, "ja") is None and ages.with_age(dict, "ja") is None)

    # 役ごとの句の出やすさ
    rows = {"rows": ["若い", "老いた", "幼い"], "weights": {"guild": {"若い": 0, "老いた": 3}, "owner": {"若い": 9, "知らない句": 5},
                                                   "adventurer": {"若い": 0, "老いた": 0, "幼い": 0}},
            "not_for": {"owner": ["幼い"]}}
    folder = tempfile.mkdtemp(prefix="npc_variety_weights_")
    try:
        path = os.path.join(folder, "seeds.json")
        with io.open(path, "w", encoding="utf-8") as handle:
            json.dump({"look": {"年頃": rows}}, handle, ensure_ascii=False)
        tables = mod.read_seeds(path, "ja")
        with io.open(path, "w", encoding="utf-8") as handle:
            json.dump({"look": {"年頃": rows["rows"], "髪": ["黒"]}}, handle, ensure_ascii=False)
        mine = mod.read_seeds(path, "ja")
    finally:
        shutil.rmtree(folder, ignore_errors=True)

    def drawn(tables, role, place):
        rng = random.Random(5)
        found = [mod.draw_person(tables, rng, role=role, place=place)[0][1] for _ in range(400)]
        return {row: found.count(row) for row in rows["rows"]}

    guild, inn, other = drawn(tables, "owner", "guild"), drawn(tables, "owner", "inn"), drawn(tables, "adventurer", "adventurer1")
    check("出やすさ: 施設の種別の指定を先に見る。0 の句は出ず、not_for も効く", guild == {"若い": 0, "老いた": 400, "幼い": 0}, guild)
    check("出やすさ: 種別に指定が無ければ役の指定。書いていない句は 1", inn["若い"] > 330 and 10 < inn["老いた"] < 80, inn)
    check("出やすさ: 全部 0 なら指定が無いのと同じ", min(other.values()) > 90, other)
    check("出やすさ: 指定の無い手元の表に、同梱の表の指定を同じ名前の軸にだけ当てる",
          mod.inherit_weights(mine, tables) == ["look/年頃"] and drawn(mine, "owner", "guild")["若い"] == 0
          and mod.inherit_weights(mine, tables) == [])
    for lang, names in (("ja", "seeds.default.json"), ("en", "seeds.default.en.json")):
        got = mod.read_seeds(os.path.join(MOD_DIR, names), lang)
        axis, by_role = next(iter(got["_weights"]["look"].items()))
        phrases = next(rows for name, rows, _chance in got["look"] if name == axis)
        check("出やすさ: 同梱の表（{}）は全部の句に数を書いてある".format(lang),
              set(by_role) == {"owner", "guild", "administrative_office", "adventurer"}
              and all(set(table) >= set(phrases[:-1]) for table in by_role.values()), by_role)


# ---------------------------------------------------------------- 年齢の欄
class Info(object):
    """pydantic の FieldInfo の代わり。"""

    def __init__(self, annotation=None, description=None):
        self.annotation, self.description = annotation, description


class Model(object):
    """pydantic の BaseModel の代わり。`model_fields` と属性だけ。"""
    model_fields = {}

    def __init__(self, **values):
        for name, value in values.items():
            setattr(self, name, value)


def model(title, base=Model, **fields):
    return type(title, (base,), {"model_fields": dict(base.model_fields, **{key: Info(kind) for key, kind in fields.items()})})


def create_model(name, __base__=None, __validators__=None, **fields):
    child = type(name, (__base__,), {})
    child.model_fields = dict(__base__.model_fields, **{
        key: Info(kind, getattr(info, "description", None)) for key, (kind, info) in fields.items()})
    return child


def check_age_field():
    """町の入れ子の型と単体の型に年齢の欄を足し、返答の年齢を世界へ書くまでを通す。"""
    ages = sys.modules[mod.__name__ + ".ages"]
    fake = types.ModuleType("pydantic")
    fake.Field, fake.create_model = (lambda default, description=None: Info(None, description)), create_model
    fake.model_validator = lambda mode: lambda func: func
    one = dict(category=str, description=str, personality=str, look_description=str, image_generation_prompt=typing.List[str])
    Npc = model("NPC", name=str, **one)
    Single = model("NPCDetail", job=str, **one)
    Facility = model("Facility", type=typing.Literal["inn", "guild"], name=str, owner=Npc)
    Place = model("Place", type=typing.Literal["location"], name=str)
    Ward = model("Ward", type=typing.Literal["ward"], locations=typing.List[typing.Union[Facility, Place]])
    Area = model("Area", settlement_structure=typing.List[typing.Union[Ward, Facility, Place]],
                 residents=typing.List[Npc], adventurers=typing.List[Npc])
    out_dir = tempfile.mkdtemp(prefix="npc_variety_age_")
    had, sys.modules["pydantic"] = sys.modules.get("pydantic"), fake
    try:
        town = ages.with_age(Area, "ja")
        ward, facility, place = typing.get_args(typing.get_args(town.model_fields["settlement_structure"].annotation)[0])
        inner = typing.get_args(typing.get_args(ward.model_fields["locations"].annotation)[0])[0]
        people = [facility.model_fields["owner"].annotation, inner.model_fields["owner"].annotation,
                  typing.get_args(town.model_fields["adventurers"].annotation)[0]]
        check("年齢の欄: 町の入れ子のどの人物にも足し、型は1つ",
              issubclass(town, Area) and place is Place and len(set(people)) == 1 and issubclass(people[0], Npc)
              and people[0].model_fields["age"].annotation is int, people)
        check("年齢の欄: 元の型は変わらない", "age" not in Npc.model_fields and Facility.model_fields["owner"].annotation is Npc)
        check("年齢の欄: 説明は頼みの言語", "見た目の年齢" in people[0].model_fields["age"].description and "Apparent age" in
              ages.with_age(Single, "en").model_fields["age"].description)
        check("年齢の欄: 同じ型には同じ物を返す", ages.with_age(Area, "ja") is town)
        check("年齢の欄: 人物の居ない型と、もう年齢を持つ型には足さない",
              ages.with_age(Place, "ja") is None and ages.with_age(model("Mine", Npc, age=int), "ja") is None)

        ctx = FakeCtx(FakeClient(), out_dir, MOD_DIR)
        ctx.patches = lambda: {ages.DECREASE_TARGET: ["132_npc_variety"]}
        ctx.mod_name = "132_npc_variety"
        mod.RNG = random.Random(7)
        mod.apply(ctx)
        got = []

        def ask(texts, structure, result):
            def orig(manager_name, message, structure=None):
                got.append((structure, message[-1]["content"]))
                return result
            messages = [{"role": "system", "content": texts[0]}, {"role": "system", "content": texts[1]},
                        {"role": "user", "content": texts[2]}] if len(texts) == 3 else [
                            {"role": "system", "content": texts[0]}, {"role": "user", "content": texts[-1]}]
            llm.send_through(JA_SEND, False, orig, ("test", messages, structure), {})
            return got[-1]

        def person(category, look, **more):
            return Model(name=look, category=category, description="町の人。", personality="静か。", look_description=look, **more)

        owner, rookie = person("old man", "白い髭の男", age=68), person("young woman", "赤毛の女", age=0)
        sent = ask(TOWN, Area, Model(settlement_structure=[Model(type="ward", locations=[Model(type="guild", name="組合", owner=owner)])],
                                     residents=[], adventurers=[rookie]))
        check("年齢の欄: 町の頼みで型が替わり、句も付く", sent[0] is town and mod.HEAD_TOWN in sent[1])
        ask(SINGLE, Single, person("teenage girl", "そばかすの娘", age=17))
        check("年齢の欄: 単体の頼みでも型が替わる", "age" in got[-1][0].model_fields and got[-1][0] is not Single)
        for texts, name in ((GUARD, "衛兵"), (DOLL, "人でない単体"), (PLAYER, "ランダム作成の主人公")):
            check("年齢の欄: {}の型は変えない".format(name), ask(texts, Single, person("young man", name))[0] is Single)
        world = {"npcs": {str(index): {"name": look, "look_description": look, "look": [], "age": 20}
                          for index, look in enumerate(("白い髭の男", "赤毛の女", "そばかすの娘", "衛兵"))}}
        saved = []
        ctx.hooks["save_world_json:write_obfuscated_json_file"](
            lambda path, data: saved.extend(npc["age"] for npc in data["npcs"].values()), "x.json", world)
        check("年齢の欄: 世界を保存する前に、返答の年齢（無ければ年頃から）が入る",
              saved[0] == 68 and 21 <= saved[1] <= 34 and saved[2:] == [17, 20], saved)
        mod.MATCH_AGE = False
        check("年齢の欄: 設定がオフなら型は変えない", ask(TOWN, Area, None)[0] is Area)
        check("年齢の欄: 例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        mod.MATCH_AGE = True
        if had is None:
            sys.modules.pop("pydantic", None)
        else:
            sys.modules["pydantic"] = had
        shutil.rmtree(out_dir, ignore_errors=True)


# ---------------------------------------------------------------- 見本の本文
SINGLE = ["必ず日本語で、以下のjson形式で出力すること: {'properties': {'category': ..., "
          "'look_description': ...}}\n- look_description: 見た目",
          "あなたはダークファンタジーRPGのキャラクター生成AIだ。",
          "【生成するNPC】\n- 名前: 宿屋の主人\n- 概要: 宿場の古い宿を一人で切り盛りしている。\n- 強さのランク: 8\n"]
# 実機の衛兵の頼み文の形。system に `- look_description:` が**ある**。
GUARD = ["必ず日本語で、以下のjson形式で出力すること: {'properties': {'look': ...}}",
         "あなたはダークファンタジーRPGのキャラクター生成AIだ。\nプレイヤーが犯罪を行ったときに逮捕や戦闘のために出現する衛兵NPCをデザインしろ。\n"
         "【出力要素】\n- category: 老若男女のカテゴリ。- personality: 性格というか兵としての行動方針。\n- look_description: そのキャラクターの外見、特徴、服装などを自然言語で記述。",
         "【世界の情報】…\n【エリアの情報】\n- エリア名: 錆びた槌の村\n【生成するNPC】\n- 強さのランク: 20\n"]
COLOSSEUM = ["型", "あなたはダークファンタジーRPGのキャラクター生成AIだ。\n闘技場で戦う人またはモンスターを設定しろ。\n- look_description: 外見",
             "【闘技場の情報】\n【生成するNPC】\n- 強さのランク: 30\n"]
GUARD_NAMED = ["型 - look_description:", "衛兵NPCをデザインしろ", "【生成するNPC】\n- 名前: 門番\n- 概要: 村の門番\n- 強さのランク: 20\n"]
TOWN = ["必ず日本語で、以下のjson形式で出力すること: {'$defs': {'NPC': {'look_description': ...}}}",
        "あなたはダークファンタジーRPGのワールドマップジェネレーターです。",
        "エリアの詳細を生成してください。\n【NPCの生成要素】\n- 名前: NPCの名前を記入。\n"
        "【生成対象エリアのデータ】\n- settlement_name: 風の村\n- settlement_size: village\n"]
QUEST = ["型", "指示", "【生成対象エリアのデータ】\n- settlement_name: 風の村\n依頼を作れ"]
# 自由入力の generate_npc から来る単体生成。名前か概要が人でない存在を指す。
DOLL = SINGLE[:2] + ["【生成するNPC】\n- 名前: 石の番人\n- 概要: 遺跡を守る古いゴーレム。\n- 強さのランク: 30\n"]
DOLL_BY_NAME = SINGLE[:2] + ["【生成するNPC】\n- 名前: 戦闘用人形\n- 概要: 剣の稽古の相手をする。\n- 強さのランク: 30\n"]
RECRUIT = ["あなたはRPGの世界に新しく登場する冒険者NPCを1人考える係です。\n- look_description: 日本語。見た目"]
# キャラを作る画面のさいころ（create_character）。実機の頼み文の書き出しと才能点の行。
PLAYER = ["あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』のキャラクター生成AIです。\n",
          "以下の仕様に基づいて、**1体のプレイヤーキャラクター**を**ランダムに**生成してください。\n"
          "【指示】\n- キャラクターの作成は「才能点」を消費して行われます。\n- 今回利用可能な才能点：**30**\n"]
# さいころの後に来る立ち絵の要素の頼み（create_look）。種は付けない。
PLAYER_LOOK = ["あなたはダークファンタジーRPGの管理者です。物語の主人公の外見のカテゴリと立ち絵の英語の画像生成プロンプトを設定してください。",
               "【設定】- 主人公の名前: 見本\n- 外見: 見本の外見\n"]

# 英語表示の頼み。ゲームの英語のプロンプトの書き出しと印の行の形。
EN_SINGLE = ["Output in the following JSON format: {'properties': {'category': ..., 'look_description': ...}}",
             "You are a character generation AI for a dark fantasy RPG.\nBased on the given character name, overview, "
             "and the following specifications, define the character details.",
             "【NPC to generate】\n- Name: Innkeeper\n- Overview: Runs an old roadside inn alone.\n- Strength rank: 8\n"]
EN_GUARD = ["type", "You are a character generation AI for a dark fantasy RPG.\nDesign a guard NPC who appears to "
            "arrest or fight the player when a crime is committed.\n- look_description: Describe the character's appearance",
            "【World information】\n- Worldview: Sample\n【NPC to generate】\n- Strength rank: 20\n"]
EN_GUARD_NAMED = ["type", "Design a guard NPC who appears to arrest or fight the player",
                  "【NPC to generate】\n- Name: Gatekeeper\n- Overview: Guards the gate\n- Strength rank: 20\n"]
EN_TOWN = ["Output in the following JSON format: {'$defs': {'NPC': {'look_description': ...}}}",
           "You are a world map generator for a dark fantasy RPG. Following the given world overview and instructions, "
           "generate detailed information for a single area.",
           "Please generate detailed information for an area.\n[NPC Generation Elements]\n- Name: Write the NPC's name.\n"
           "[World Data]\n- World overview: Sample\n\n[Target Area Data]\n- settlement_name: Windvale\n"
           "- settlement_size: village\n"]
EN_QUEST = ["type", "instructions", "[Target Area Data]\n- settlement_name: Windvale\nCreate a quest"]
EN_PLAYER = ["You are the character generation AI for the mature, rugged, and merciless dark fantasy RPG 'Instantale'.\n",
             "Based on the specifications below, please generate **one player character** **at random**.\n"
             "【Instructions】\n- Character creation is done by spending 'talent points'.\n"
             "- Talent points available this time: **30**\n"]
EN_PLAYER_LOOK = ["You are the overseer of a dark fantasy RPG. Set the appearance category and an English image "
                  "generation prompt for the protagonist's standing portrait.",
                  "【Settings】- Protagonist's name: Sample\n- Appearance: Sample appearance\n"]
EN_DOLL = EN_SINGLE[:2] + ["【NPC to generate】\n- Name: Stone Warden\n- Overview: An ancient Golem guarding the ruins.\n"
                           "- Strength rank: 30\n"]
EN_DOLL_BY_NAME = EN_SINGLE[:2] + ["【NPC to generate】\n- Name: Training Puppets\n- Overview: Sparring partners.\n"
                                   "- Strength rank: 30\n"]
EN_SPIRITED = EN_SINGLE[:2] + ["【NPC to generate】\n- Name: Lute Player\n- Overview: A free-spirited machinist who "
                               "plays in taverns.\n- Strength rank: 5\n"]
# 英語の見出しと添え書き（lang/en.json の文を空白1つでつないだ形。英語の町の見出しは [ … ]）
#: 必須施設以外の主の呼び方（日本語・英語）。
OTHER_JA = ("blacksmith・specialty_shop・training_facility・underworld_office・slave_market・colosseum・free"
            " の施設のうち{}つ目の owner（あれば）")
OTHER_EN = ("owner of facility no. {} among blacksmith, specialty_shop, training_facility, underworld_office, "
            "slave_market, colosseum, free (if any)")
EN_HEADS = ("【Already decided about this character】", "[Already decided about the characters]")
_EN_FIT = ("If any of these phrases names a creature, occupation, place, or tool that cannot naturally be "
           "associated with this world's overview and atmosphere, replace it with something that can. "
           "Do not force it to fit. Do not use phrases that cannot be replaced. "
           "Do not copy the wording of the phrases as is; rewrite them with the specific names, things, "
           "and places used in this world.")
EN_FOOTS = ("Work these into the text of description, personality, and look_description. "
            "Do not write headings or the \"=\" form. " + _EN_FIT,
            "Work these into backstory and look (description, image_generation_prompt). "
            "Do not write headings or the \"=\" form. " + _EN_FIT
            + " Make the skills and traits match the content after any replacement.",
            "For each of the following characters, work what is decided into the text of description, "
            "personality, and look_description. Do not write headings or the \"=\" form. " + _EN_FIT
            + " Characters not listed here are up to you.")
EN_TABLES = {
    "look": [("hair", ["Short reddish-brown hair"], 100), ("eyes", ["Russet-brown eyes"], 100), ("skin", ["Fair skin"], 100)],
    "personality": [("talk", ["Taciturn"], 100)],
    "description": [("origin", ["A drifter"], 100)],
}

TABLES = {
    "look": [("髪", ["赤茶の髪を短く刈っている"], 100), ("瞳", ["鳶色の瞳"], 100), ("肌", ["色白"], 100)],
    "personality": [("口数", ["無口"], 100), ("距離", ["慇懃"], 100), ("大事", ["金より義理"], 100)],
    "description": [("出自", ["川向こうの漁村の生まれ"], 100), ("一件", ["火事で店を失った"], 100)],
}
CHANCY = {
    "look": [("髪", ["赤茶の髪"], 100), ("特徴", ["片目に眼帯"], 25), ("無い", ["出ない"], 0)],
    "personality": [], "description": [],
}


# ---------------------------------------------------------------- 偽のゲーム側
#: 偽の送信の送り口（日本語用の名前。言語別は `llm.language_target` で引く）。
JA_SEND = "scripts.llm.llm_manager:send_request"


class FakeClient(object):
    def __init__(self):
        self.sent = []

    def chat(self, model, messages, format=None, lang=None):
        """送り口（ローダの窓口の包みの中身 `llm.send_through`）を通して送る。窓口の後の段の書き換えはここで当たる
        （TECH.md §5.18）。`lang` は送り口のモジュールの言語（省けば今のプロンプトの言語）。"""
        target = llm.language_target(JA_SEND, lang or llm.prompt_language()) or JA_SEND
        return llm.send_through(target, False, lambda manager_name, message, structure=None: self._send(model, message),
                                ("test", messages, None), {})

    def _send(self, model, messages):
        prompt = self._apply_chat_template(model, messages)
        return self._post_with_model_loading_retry("/completion", {"prompt": prompt})

    def _apply_chat_template(self, model, messages, timeout=None):
        self.sent.append([dict(m) for m in messages])
        return "\n".join(m.get("content") or "" for m in messages)

    def _post_with_model_loading_retry(self, url, payload, timeout=None):
        return {"content": "ok"}


_PRISTINE = {name: FakeClient.__dict__[name]
             for name in ("chat", "_apply_chat_template", "_post_with_model_loading_retry")}


class FakeCtx(BaseCtx):
    def __init__(self, client, out_dir, mod_dir):
        self.client = client
        self.out_dir = out_dir
        self.mod_dir = mod_dir
        self.api = 1
        self.lines = []
        self.errors = []
        self._mod = None

    def log(self, msg, level="INFO"):
        self.lines.append("{} {}".format(level, msg))

    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())

    def wrap(self, target, required=True, safe=False):
        name = target.partition(":")[2].rsplit(".", 1)[-1]
        if "llm_manager" in target or not hasattr(type(self.client), name):
            return lambda fn: self.hooks.setdefault(target, fn)          # クラウド別名は無い（ローカル経路だけ見る）。書き直しのフックは test_npc_variety_twists.py

        def decorate(fn):
            original = getattr(type(self.client), name)

            def wrapper(client_self, *args, **kwargs):
                return fn(original, client_self, *args, **kwargs)
            setattr(type(self.client), name, wrapper)
            return fn
        return decorate

    def resolve(self, target):
        name = target.partition(":")[2].rsplit(".", 1)[-1]
        if "llm_manager" in target:
            return None, name, None
        return type(self.client), name, getattr(type(self.client), name, None)


def main():
    # -- 見分け --------------------------------------------------------------
    print("[見分け]")
    check("単体", mod.classify(SINGLE) == ("single", 2), mod.classify(SINGLE))
    check("町", mod.classify(TOWN) == ("town", 2), mod.classify(TOWN))
    check("衛兵は触らない（look_description があっても名前と概要が無い）", mod.classify(GUARD) is None)
    check("闘技場の敵は触らない", mod.classify(COLOSSEUM) is None)
    check("衛兵の語があれば名前が有っても触らない", mod.classify(GUARD_NAMED) is None)
    check("名前だけで概要が無ければ触らない",
          mod.classify(["- look_description:", "指示", "【生成するNPC】\n- 名前: x\n- 強さのランク: 8\n"]) is None)
    check("依頼生成は触らない（settlement_name だけ）", mod.classify(QUEST) is None)
    check("320 の募集は触らない", mod.classify(RECRUIT) is None)
    check("さいころの主人公", mod.classify(PLAYER) == ("player", 1), mod.classify(PLAYER))
    check("さいころの後の立ち絵の要素は触らない", mod.classify(PLAYER_LOOK) is None)
    seeded_player, made_player = mod.inject(PLAYER, TABLES, random.Random(1))
    check("主人公: 種と添え書きが user 本文に付き、system は変わらない",
          seeded_player is not None and made_player and made_player[0][0] == "主人公"
          and mod.FOOT_PLAYER in seeded_player[1] and "赤茶の髪" in seeded_player[1]
          and seeded_player[0] == PLAYER[0], seeded_player)
    check("主人公: 種が付いた本文は2度目は触らない", mod.classify(seeded_player) is None)
    check("主人公: 世界に無いものは置き換え、置き換えられない句は使わないと言い切る",
          "連想できるものに置き換えて書く。こじつけて残さない。置き換えられない句は使わない。" in seeded_player[1]
          and "スキルと特質も、置き換えた後の内容に合わせる" in seeded_player[1]
          and "置き換えてよい" not in seeded_player[1], seeded_player[1][-200:])
    seeded_single, _m = mod.inject(SINGLE, TABLES, random.Random(1))
    seeded_town, _m = mod.inject(TOWN, TABLES, random.Random(1))
    check("単体と町にも同じ置き換えの添え書き", mod.FOOT_FIT in seeded_single[2] and mod.FOOT_FIT in seeded_town[2])
    check("主人公: 割合 0 なら触らない", mod.inject(PLAYER, TABLES, random.Random(1), chance=0)[0] is None)
    seeded, made = mod.inject(SINGLE, TABLES, random.Random(1))
    check("種が付いた本文は2度目は触らない", mod.classify(seeded) is None)
    check("空の並び", mod.classify([]) is None)

    # -- 組み立て ------------------------------------------------------------
    print("\n[組み立て]")
    line = mod.compose_person(TABLES, random.Random(3), look_axes=3, personality_axes=3,
                              description_axes=2)
    parts = line.rstrip("。").split("。")
    check("外見→性格→来歴の順", parts[:3] and set(parts[:3]) == {"赤茶の髪を短く刈っている", "鳶色の瞳", "色白"}
          and set(parts[3:6]) == {"無口", "慇懃", "金より義理"}
          and set(parts[6:]) == {"川向こうの漁村の生まれ", "火事で店を失った"}, line)
    check("鍵=値も軸の名前も載らない", "=" not in line and "髪" not in parts[3:] and "口数" not in line, line)
    check("句点で終わる", line.endswith("。"))
    orders = {mod.compose_person(TABLES, random.Random(i), look_axes=3, personality_axes=0,
                                 description_axes=0) for i in range(20)}
    check("節の中の順は混ざる", len(orders) > 1, orders)
    short = mod.compose_person(TABLES, random.Random(1), look_axes=1, personality_axes=1,
                               description_axes=0)
    check("軸の本数は指定どおり", short.count("。") == 2, short)
    check("全部 0 なら空", mod.compose_person(TABLES, random.Random(1), look_axes=0,
                                          personality_axes=0, description_axes=0) == "")
    check("表が空なら空", mod.compose_person({"look": [], "personality": [], "description": []},
                                        random.Random(1)) == "")
    hairy = {"look": [("髪色", ["黒い髪"], 100), ("髪の長さ", ["髪は肩まで"], 100), ("瞳", ["緑の瞳"], 100),
                      ("髪型", ["髪を束ねている"], 100), ("肌", ["色白"], 100)], "personality": [], "description": []}
    hair_lines = [mod.compose_person(hairy, random.Random(i)) for i in range(40)]
    check("髪の軸は隣り合い、表の順（色→長さ→型）",
          all("黒い髪。髪は肩まで。髪を束ねている。" in l for l in hair_lines), hair_lines[:3])
    check("髪以外の順は混ざる", len(set(hair_lines)) > 1, hair_lines[:3])
    droppy = {"look": [("髪の長さ", ["髪は短く刈っている"], 100), ("髪型", ["髪を三つ編みにしている"], 100),
                       ("瞳", ["緑の瞳"], 100)], "personality": [], "description": [],
              "_drops": {"look": {("髪の長さ", "髪は短く刈っている"): ["髪型"]}, "personality": {}, "description": {}}}
    drop_lines = [mod.compose_person(droppy, random.Random(i)) for i in range(30)]
    check("drops: 短い髪では髪型が省かれ、他の軸は残る",
          all("三つ編み" not in l and "緑の瞳" in l and "短く刈って" in l for l in drop_lines), drop_lines[:3])
    crossy = {"look": [("年齢", ["まだ子ども"], 100)], "personality": [],
              "description": [("家族", ["嫁いだ娘がいる"], 100), ("出自", ["漁村の生まれ"], 100)],
              "_drops": {"look": {("年齢", "まだ子ども"): ["家族"]}, "personality": {}, "description": {}}}
    cross_lines = [mod.compose_person(crossy, random.Random(i), description_axes=2) for i in range(20)]
    check("drops: 節をまたぐ（子どもの年齢で来歴の家族が省かれる）",
          all("嫁いだ娘" not in l and "漁村" in l and "まだ子ども" in l for l in cross_lines), cross_lines[:2])
    roly = {"look": [("年齢", ["まだ子ども", "三十路"], 100), ("肌", ["色白"], 100)], "personality": [], "description": [],
            "_not_for": {"look": {"年齢": {"owner": {"まだ子ども"}, "single": {"まだ子ども", "三十路"}}},
                         "personality": {}, "description": {}}}
    owner_lines = [mod.compose_person(roly, random.Random(i), role="owner") for i in range(40)]
    free_lines = [mod.compose_person(roly, random.Random(i), role="resident") for i in range(40)]
    single_lines = [mod.compose_person(roly, random.Random(i), role="single") for i in range(10)]
    check("not_for: 役に出さない句を引かない", all("まだ子ども" not in l and "三十路" in l for l in owner_lines), owner_lines[:2])
    check("not_for: 他の役には出る", any("まだ子ども" in l for l in free_lines))
    check("not_for: 句が全部消えた軸は付けない（他の軸は残る）",
          all("年齢" not in l and "三十路" not in l and "まだ子ども" not in l and "色白" in l for l in single_lines), single_lines[:2])
    check("役の名: owner / resident / adventurer",
          [mod.role_class(k) for k in ("inn", "guild", "resident2", "adventurer1")] == ["owner", "owner", "resident", "adventurer"])
    lines = [mod.compose_person(CHANCY, random.Random(i), look_axes=9) for i in range(200)]
    with_mark = sum(1 for l in lines if "眼帯" in l)
    check("付く割合 25 の軸は 4人に1人ほど（200人で 30〜70）", 30 <= with_mark <= 70, with_mark)
    check("割合 0 の軸は付かない・割合 100 は必ず付く",
          not any("出ない" in l for l in lines) and all("赤茶の髪" in l for l in lines))
    check("外れた軸のぶん本数は減らない（上限は残った軸で数える）",
          all(l.count("。") in (1, 2) for l in lines) and
          all(mod.compose_person(CHANCY, random.Random(i), look_axes=1).count("。") == 1 for i in range(50)))

    got, made = mod.inject(SINGLE, TABLES, random.Random(1), chance=100)
    check("単体: user 本文だけ伸びる", got[0] == SINGLE[0] and got[1] == SINGLE[1]
          and got[2].startswith(SINGLE[2]) and mod.HEAD_SINGLE in got[2], got)
    check("単体: 元の本文に足す前は改行で切れている", "\n" + mod.HEAD_SINGLE + "\n" in got[2])
    check("単体: 締めの指示が付く", mod.FOOT_SINGLE in got[2])
    check("単体: 付けた種が1本返る", len(made) == 1 and made[0][1] in got[2], made)
    check("割合 0 は触らない", mod.inject(SINGLE, TABLES, random.Random(1), chance=0) == (None, []))
    check("元のリストは変えない", SINGLE[2].endswith("ランク: 8\n"))
    check("表が空なら触らない", mod.inject(SINGLE, {"look": [], "personality": [],
                                                    "description": []}, random.Random(1)) == (None, []))
    check("衛兵は触らない", mod.inject(GUARD, TABLES, random.Random(1)) == (None, []))
    check("概要が人でない存在なら触らない", mod.inject(DOLL, TABLES, random.Random(1)) == (None, []))
    check("名前が人でない存在なら触らない", mod.inject(DOLL_BY_NAME, TABLES, random.Random(1)) == (None, []))
    check("人でない語を返す", mod.non_human_word(DOLL[2]) == "ゴーレム"
          and mod.non_human_word(DOLL_BY_NAME[2]) == "人形", mod.non_human_word(DOLL[2]))
    check("人なら語は無い", mod.non_human_word(SINGLE[2]) is None)
    check("名前と概要の行の外は見ない（前置きやランクの後の語で止めない）",
          mod.non_human_word("魔物の出る村\n【生成するNPC】\n- 名前: 宿屋の主人\n- 概要: 宿を営む\n"
                             "- 強さのランク: 8\n竜を倒せる強さ") is None)
    check("町は人でない語を見ない", mod.skipped_word(TOWN) is None and mod.skipped_word(DOLL) == "ゴーレム")

    # -- 町 --------------------------------------------------------------------
    print("\n[町]")
    got, made = mod.inject(TOWN, TABLES, random.Random(2), chance=100, residents=2, adventurers=1)
    labels = [label for label, _line in made]
    check("必須施設の主5人＋それ以外の主2（村）＋住民2＋冒険者1",
          labels == ["宿屋(inn)の owner", "ギルド(guild)の owner", "役所(administrative_office)の owner",
                     "医療施設(medical_facility)の owner", "雑貨屋(general_store)の owner",
                     OTHER_JA.format(1), OTHER_JA.format(2),
                     "residents の1人目", "residents の2人目", "adventurers の1人目"], labels)
    check("町: 1人1行で名指し", all("- {}: {}".format(l, t) in got[2] for l, t in made))
    check("町: system は変わらない", got[0] == TOWN[0] and got[1] == TOWN[1])
    check("町: 締めの指示", mod.FOOT_TOWN in got[2])
    got, made = mod.inject(TOWN, TABLES, random.Random(2), chance=100, residents=0, adventurers=0, other_owners=0)
    check("住民 0・冒険者 0・それ以外の主 0 なら主5人だけ", len(made) == 5, made)
    got, made = mod.inject(TOWN, TABLES, random.Random(5), chance=50, residents=4, adventurers=3)
    check("割合 50 は人数が減る（0 でも 14 でもない）", got is not None and 0 < len(made) < 14, len(made))
    check("既定の人数は 5+4+3（ワールドに入らない住人は名指ししない）", len(mod.town_roles()) == 12)
    sizes = [mod.other_owner_count("- settlement_size: {}\n".format(size)) for size in ("village", "town", "city", "hamlet")]
    check("それ以外の主の人数は規模で決まり、知らない規模と規模の無い本文は上限のまま",
          sizes == [2, 3, 4, 4] and mod.other_owner_count("本文") == 4, sizes)
    check("それ以外の主の人数は設定の上限を超えない",
          [mod.other_owner_count("settlement_size: city", n) for n in (0, 1, 4, -1)] == [0, 1, 4, 0])

    # -- 表 --------------------------------------------------------------------
    print("\n[表]")
    bundled = mod.read_seeds(os.path.join(MOD_DIR, mod.DEFAULT_SEEDS_FILE_NAME))
    axes, phrases = mod.table_size(bundled)
    check("同梱の表が読める（外見9軸・性格6軸・来歴9軸）",
          [len(bundled[s]) for s in mod.SECTIONS] == [9, 6, 9], [len(bundled[s]) for s in mod.SECTIONS])
    check("同梱の来歴は各軸 24句以上",
          all(len(rs) >= 24 for _a, rs, _c in bundled["description"]), [(a, len(rs)) for a, rs, _c in bundled["description"]])
    check("同梱の句に = や改行が無い", all(mod.usable(p) for s in mod.SECTIONS for _a, rows, _c in bundled[s] for p in rows))
    check("同梱の句は句点を含まない（繋ぐときに付ける）",
          not any("。" in p for s in mod.SECTIONS for _a, rows, _c in bundled[s] for p in rows))
    check("同梱: 短い髪では髪型を省く",
          bundled["_drops"]["look"].get(("髪の長さ", "髪は短く刈っている")) == ["髪型"], bundled["_drops"])
    bundled_lines = [mod.compose_person(bundled, random.Random(i)) for i in range(300)]
    owners = [mod.compose_person(bundled, random.Random(i), role="owner") for i in range(300)]
    singles = [mod.compose_person(bundled, random.Random(i), role="single") for i in range(300)]
    check("同梱: 施設の主に子どもが出ない（十代は出る）",
          not any("まだ子ども" in l for l in owners) and any("十代半ば" in l for l in owners))
    check("同梱: 単体生成には年齢の軸が付かない",
          not any(w in l for l in singles for w in ("まだ子ども", "十代半ば", "二十歳", "三十路", "四十路", "五十路", "老いて", "読めない顔")))
    check("同梱: 施設の主には年齢が付く", any("三十路" in l or "五十路" in l for l in owners))
    players = [mod.compose_person(bundled, random.Random(i), role="player") for i in range(300)]
    place_rows = {p for axis, rows, _c in bundled["description"]
                  if axis in ("ここにいる理由", "今の悩み", "町での評判") for p in rows}
    check("同梱: さいころの主人公には年齢の軸が付かない",
          not any(w in l for l in players for w in ("まだ子ども", "十代半ば", "二十歳", "三十路", "四十路", "五十路", "老いて", "読めない顔")))
    check("同梱: さいころの主人公には土地に住む人の軸（ここにいる理由・今の悩み・町での評判）が付かない",
          len(place_rows) > 60 and not any(p in l.split("。") for l in players for p in place_rows),
          [l for l in players if any(p in l.split("。") for p in place_rows)][:2])
    check("同梱: さいころの主人公にも外見と来歴は付く",
          all(l for l in players) and any("瞳" in l for l in players) and any("元は" in l for l in players))
    check("同梱: 住民には子どもが出る", any("まだ子ども" in l for l in bundled_lines))
    got, made = mod.inject(TOWN, bundled, random.Random(4), chance=100, residents=4, adventurers=3)
    check("町: owner の行に子どもが無い",
          not any("まだ子ども" in line for label, line in made if "owner" in label), made)
    import re as _re
    gendered=[p for s in mod.SECTIONS for _a, rs, _c in bundled[s] for p in rs
              if _re.search(r"妻|夫|娘|息子|嫁い|婿|男|女|少年|少女|母|父|髭", p) and "嫁いだ妹" not in p]
    check("同梱: 性別を決める語が無い（性別は名前と概要からモデルが決める）", not gendered, gendered)
    check("同梱: 子どもの年齢と前の生業が同じ人物に出ない",
          not any(("十代半ば" in l or "まだ子ども" in l) and "元は" in l for l in bundled_lines))
    check("同梱: 子どもの年齢と家族が同じ人物に出ない",
          not any(("十代半ば" in l or "まだ子ども" in l) and any(w in l for w in ("連れ合い", "嫁いだ妹", "親を養", "独り身", "犬を"))
                  for l in bundled_lines), [l for l in bundled_lines if "まだ子ども" in l][:2])
    check("同梱: 短髪と髪型（束ねる・編む・まとめる）が同じ人物に出ない",
          not any(("短く刈って" in l or "耳にかかる" in l) and any(w in l for w in ("束ね", "編", "まとめ", "三つ編み"))
                  for l in bundled_lines), [l for l in bundled_lines if "短く刈って" in l][:2])
    chances = {axis: chance for axis, _rows, chance in bundled["look"]}
    check("同梱の目立つ特徴だけ 25%、他は 100",
          chances.get("目立つ特徴") == 25 and all(c == 100 for a, c in chances.items() if a != "目立つ特徴"), chances)
    check("同梱の目立つ特徴は立ち絵で描ける大きさのものだけ（細部の語が無い）",
          not any(w in p for _a, rows, _c in bundled["look"] for p in rows
                  for w in ("前歯", "指が", "耳飾り", "唇", "嗄れ", "引きずる")))
    tmp = tempfile.mkdtemp(prefix="npc_variety_")
    try:
        with io.open(os.path.join(tmp, "seeds.default.json"), "w", encoding="utf-8") as fh:
            json.dump({"look": {"髪": ["黒い髪", "", 3, "黒い髪", "a=b", "x" * 61],
                                "特徴": {"chance": 30, "rows": ["眼帯"]},
                                "壊れた割合": {"chance": "多め", "rows": ["x"]},
                                "行が無い": {"chance": 50}},
                       "personality": {"口数": "壊れている"}, "unknown": {"x": ["y"]},
                       "description": {}}, fh, ensure_ascii=False)
        tables = mod.read_seeds(mod.seeds_path(tmp))
        check("壊れた句はその1件だけ捨て、重複は1度", tables["look"][0] == ("髪", ["黒い髪"], 100), tables)
        check("chance の形を読む。壊れた割合は 100、行の無い軸は捨てる",
              tables["look"][1:] == [("特徴", ["眼帯"], 30), ("壊れた割合", ["x"], 100)], tables)
        with io.open(os.path.join(tmp, "seeds.default.json"), "w", encoding="utf-8") as fh:
            json.dump({"look": {"長さ": {"rows": ["短い", "長い"], "drops": {"短い": ["型"], "無い句": ["型"], "長い": "壊れ"}},
                                "型": ["三つ編み"]}}, fh, ensure_ascii=False)
        tables = mod.read_seeds(mod.seeds_path(tmp))
        check("drops を読む（無い句・壊れた宛先は捨てる）",
              tables["_drops"]["look"] == {("長さ", "短い"): ["型"]}, tables["_drops"])
        with io.open(os.path.join(tmp, "seeds.default.json"), "w", encoding="utf-8") as fh:
            json.dump({"look": {"年齢": {"rows": ["子ども", "大人"], "not_for": {"owner": ["子ども", "無い句"], "single": "壊れ"}}}},
                      fh, ensure_ascii=False)
        tables = mod.read_seeds(mod.seeds_path(tmp))
        check("not_for を読む（無い句・壊れた役は捨てる）",
              tables["_not_for"]["look"] == {"年齢": {"owner": {"子ども"}}}, tables["_not_for"])
        with io.open(os.path.join(tmp, "seeds.default.json"), "w", encoding="utf-8") as fh:
            json.dump({"look": {"年齢": {"rows": ["子ども", "大人"], "not_for": {"single": True, "owner": "*"}},
                                "肌": ["色白"]}}, fh, ensure_ascii=False)
        tables = mod.read_seeds(mod.seeds_path(tmp))
        check("not_for: true / * は軸ごと", tables["_not_for"]["look"] == {"年齢": {"single": "*", "owner": "*"}}, tables["_not_for"])
        whole = [mod.compose_person(tables, random.Random(i), role="single") for i in range(20)]
        check("not_for: 軸ごと省かれ、他の軸は残る", all(l == "色白。" for l in whole), whole[:3])
        check("壊れた節は空、知らない鍵は無視", tables["personality"] == [] and tables["description"] == []
              and set(tables) == set(mod.SECTIONS) | {"_drops", "_not_for", "_dark", "_calm", "_weights", "_roles"}, tables)
        with io.open(os.path.join(tmp, "seeds.json"), "w", encoding="utf-8") as fh:
            json.dump({"look": {"髪": ["手元の髪"]}}, fh, ensure_ascii=False)
        check("手元の seeds.json が優先", mod.seeds_path(tmp).endswith("seeds.json")
              and mod.read_seeds(mod.seeds_path(tmp))["look"] == [("髪", ["手元の髪"], 100)])
        check("読めない JSON は空", mod.read_seeds(os.path.join(tmp, "none.json")) == {s: [] for s in mod.SECTIONS})
        check("mod_dir が無ければ None", mod.seeds_path(None) is None and mod.seeds_path(os.path.join(tmp, "x")) is None)
        reports = []
        seed_file = mod.SeedFile(tmp, reports.append)
        first = seed_file.current()
        check("SeedFile: 読んだ記録", reports and "[TABLE]" in reports[-1] and "seeds.json" in reports[-1], reports)
        time.sleep(0.05)
        with io.open(os.path.join(tmp, "seeds.json"), "w", encoding="utf-8") as fh:
            json.dump({"look": {"髪": ["書き直した髪"]}}, fh, ensure_ascii=False)
        os.utime(os.path.join(tmp, "seeds.json"), (time.time() + 5, time.time() + 5))
        second = seed_file.current()
        check("SeedFile: 変わったら読み直す", second["look"] == [("髪", ["書き直した髪"], 100)] and first is not second, second)
        os.remove(os.path.join(tmp, "seeds.json"))
        os.remove(os.path.join(tmp, "seeds.default.json"))
        empty = seed_file.current()
        check("SeedFile: 表が消えたら空になり記録が残る", mod.table_size(empty) == (0, 0)
              and "表が無い" in reports[-1], reports[-1])
        # v1.15.0 までの同梱の表（player の指定が無い）を書き換えて seeds.json にしていた場合
        shutil.copy(os.path.join(MOD_DIR, mod.DEFAULT_SEEDS_FILE_NAME), os.path.join(tmp, "seeds.default.json"))
        with io.open(os.path.join(MOD_DIR, mod.DEFAULT_SEEDS_FILE_NAME), encoding="utf-8") as fh:
            old_style = json.load(fh)
        for section in mod.SECTIONS:
            for rows in (old_style.get(section) or {}).values():
                if isinstance(rows, dict) and isinstance(rows.get("not_for"), dict):
                    rows["not_for"].pop("player", None)
        with io.open(os.path.join(tmp, "seeds.json"), "w", encoding="utf-8") as fh:
            json.dump(old_style, fh, ensure_ascii=False)
        reports = []
        tables = mod.SeedFile(tmp, reports.append).current()
        check("player を書いていない手元の表には、同梱の表の主人公の指定を同じ名前の軸に当てる",
              tables["_not_for"]["look"].get("年齢の見え方", {}).get("player") == "*"
              and any("player" in line and "当てた" in line for line in reports), reports)
        players = [mod.compose_person(tables, random.Random(i), role="player") for i in range(40)]
        check("当てた後は主人公に年齢の句が付かない", not any(
            row in line for line in players for row in dict(
                (axis, rows) for axis, rows, _c in tables["look"])["年齢の見え方"]), players[:3])
        old_style["look"]["年齢の見え方"].setdefault("not_for", {})["player"] = []
        with io.open(os.path.join(tmp, "seeds.json"), "w", encoding="utf-8") as fh:
            json.dump(old_style, fh, ensure_ascii=False)
        reports = []
        tables = mod.SeedFile(tmp, reports.append).current()
        check("player を一度でも書いていれば手元の表どおり（補わない）",
              not any("当てた" in line for line in reports), reports)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # -- 注入時の自己検証から移した確かめ（固定の入力。TECH.md §6.1） -------------
    print("\n[小さな表で通す]")
    sample_tables = {
        "look": [("髪", ["赤茶の髪を短く刈っている"], 100), ("瞳", ["鳶色の瞳"], 100),
                 ("特徴", ["片目に眼帯"], 0), ("年齢", ["まだ子ども"], 100)],
        "personality": [("口数", ["無口"], 100)],
        "description": [("出自", ["川向こうの漁村の生まれ"], 100)],
        "_not_for": {"look": {"年齢": {"single": {"まだ子ども"}, "owner": {"まだ子ども"},
                                      "player": "*"}},
                     "personality": {}, "description": {}},
    }
    sample_single = ["型: - look_description: 外見", "指示",
                     "【生成するNPC】\n- 名前: 宿屋の主人\n- 概要: 宿を営む\n- 強さのランク: 8\n"]
    sample_guard = ["型: - look_description: 外見", "衛兵NPCをデザインしろ",
                    "【生成するNPC】\n- 強さのランク: 8\n"]
    sample_doll = ["型: - look_description: 外見", "指示",
                   "【生成するNPC】\n- 名前: 石の番人\n- 概要: 遺跡を守る古いゴーレム\n- 強さのランク: 30\n"]
    sample_player = ["あなたはキャラクター生成AIです。",
                     "**1体のプレイヤーキャラクター**を**ランダムに**生成してください。\n"
                     "- 今回利用可能な才能点：**30**\n"]
    sample_town = ["型", "指示", "【NPCの生成要素】\n- 名前\n【生成対象エリアのデータ】\n"
                                 "- settlement_name: 風の村\n"]
    rng = random.Random(1)
    got, made = mod.inject(sample_single, sample_tables, rng, chance=100)
    check("単体: 種が1人ぶん付き、割合0の軸と単体に出さない句は付かない",
          got is not None and len(made) == 1 and mod.HEAD_SINGLE in got[2]
          and "赤茶の髪を短く刈っている" in got[2] and "眼帯" not in got[2]
          and "まだ子ども" not in got[2] and got[0] == sample_single[0], got)
    check("単体: 種の付いた本文は2度目は触らない",
          got is not None and mod.inject(got, sample_tables, rng, chance=100)[0] is None)
    check("単体: 衛兵の頼み文は触らない",
          mod.inject(sample_guard, sample_tables, rng, chance=100)[0] is None)
    check("単体: 人でない存在には付けない",
          mod.inject(sample_doll, sample_tables, rng, chance=100)[0] is None)
    got, made = mod.inject(sample_town, sample_tables, rng, chance=100, residents=2, adventurers=1)
    check("町: 主5人＋それ以外の主（規模の行が無いので上限の4人）＋住民2人＋冒険者1人。主に子どもは出さず、ほかには出る",
          got is not None and len(made) == len(mod.TOWN_OWNERS) + 4 + 3 and mod.HEAD_TOWN in got[2]
          and "宿屋(inn)の owner:" in got[2]
          and not any("まだ子ども" in line for label, line in made if "owner" in label)
          and all("まだ子ども" in line for label, line in made if "owner" not in label), made)
    got, made = mod.inject(sample_player, sample_tables, rng, chance=100)
    check("主人公: 種が付き、年齢の軸は付かない",
          got is not None and len(made) == 1 and made[0][0] == "主人公"
          and mod.FOOT_PLAYER in got[1] and "鳶色の瞳" in got[1] and "まだ子ども" not in got[1]
          and got[0] == sample_player[0], got)
    check("割合0なら何も足さない",
          mod.inject(sample_town, sample_tables, rng, chance=0)[0] is None)

    # -- 英語表示 ----------------------------------------------------------------
    print("\n[英語表示]")
    english = (EN_SINGLE, EN_GUARD, EN_TOWN, EN_PLAYER, EN_DOLL)
    check("日本語表示では英語の頼みを触らない",
          all(mod.classify(t) is None for t in english)
          and all(mod.inject(t, EN_TABLES, random.Random(1)) == (None, []) for t in english))
    with i18n.override("en"):
        check("英語: 単体", mod.classify(EN_SINGLE) == ("single", 2), mod.classify(EN_SINGLE))
        check("英語: 町", mod.classify(EN_TOWN) == ("town", 2), mod.classify(EN_TOWN))
        check("英語: ランダム作成の主人公", mod.classify(EN_PLAYER) == ("player", 1), mod.classify(EN_PLAYER))
        check("英語: 衛兵・衛兵の語のある単体・依頼生成・立ち絵の要素は触らない",
              all(mod.classify(t) is None for t in (EN_GUARD, EN_GUARD_NAMED, EN_QUEST, EN_PLAYER_LOOK)))
        check("英語: 名前だけで概要が無ければ触らない",
              mod.classify(["type", "instructions", "【NPC to generate】\n- Name: x\n- Strength rank: 8\n"]) is None)
        check("英語表示では日本語の頼みを触らない",
              all(mod.classify(t) is None for t in (SINGLE, TOWN, PLAYER, GUARD)))
        got, made = mod.inject(EN_SINGLE, EN_TABLES, random.Random(1), chance=100)
        head_single, head_town = EN_HEADS
        foot_single, foot_player, foot_town = EN_FOOTS
        check("英語の単体: user 本文だけ伸び、英語の見出しと添え書き。句は「. 」で繋ぎ「.」で終わる",
              got is not None and got[:2] == EN_SINGLE[:2] and got[2].startswith(EN_SINGLE[2])
              and "\n" + head_single + "\n" in got[2] and got[2].endswith(foot_single + "\n")
              and "Short reddish-brown hair. " in made[0][1] and made[0][1].endswith("A drifter.")
              and not any("　" <= ch <= "鿿" for ch in made[0][1]),
              got)
        check("英語の単体: 2度目は触らない", mod.classify(got) is None)
        check("英語の単体: 添え書きは置き換えの決まりまで英語",
              "replace it with something that can. Do not force it to fit. Do not use phrases that cannot be "
              "replaced." in got[2] and "置き換え" not in got[2])
        got, made = mod.inject(EN_PLAYER, EN_TABLES, random.Random(1), chance=100)
        check("英語の主人公: 種と添え書きが user 本文に付き、system は変わらない",
              got is not None and got[0] == EN_PLAYER[0] and made[0][0] == "主人公"
              and foot_player in got[1] and "\n" + head_single + "\n" in got[1]
              and "Make the skills and traits match the content after any replacement." in got[1], got)
        got, made = mod.inject(EN_TOWN, EN_TABLES, random.Random(2), chance=100, residents=2, adventurers=1)
        labels = [label for label, _line in made]
        check("英語の町: 主5人＋それ以外の主2＋住民2＋冒険者1を英語で名指し",
              labels == ["owner of the inn", "owner of the guild", "owner of the administrative_office",
                         "owner of the medical_facility", "owner of the general_store",
                         OTHER_EN.format(1), OTHER_EN.format(2),
                         "person 1 in residents", "person 2 in residents", "person 1 in adventurers"], labels)
        check("英語の町: [ … ] の見出し・添え書き・1人1行。日本語の言語の指示は足さない",
              got[2].startswith(EN_TOWN[2]) and "\n" + head_town + "\n" + foot_town + "\n- owner of the inn: " in got[2]
              and all("- {}: {}".format(l, t) in got[2] for l, t in made)
              and mod.FOOT_TOWN_LANG not in got[2] and "image_generation_prompt" not in foot_town, got[2][-400:])
        check("英語の町: 2度目は触らない", mod.classify(got) is None)
        check("英語: 概要・名前が人でない存在なら触らない（大文字・複数形も）",
              mod.inject(EN_DOLL, EN_TABLES, random.Random(1)) == (None, [])
              and mod.inject(EN_DOLL_BY_NAME, EN_TABLES, random.Random(1)) == (None, [])
              and mod.non_human_word(EN_DOLL[2]) == "Golem" and mod.non_human_word(EN_DOLL_BY_NAME[2]) == "Puppets"
              and mod.skipped_word(EN_DOLL) == "Golem", mod.non_human_word(EN_DOLL[2]))
        check("英語: 語の一部（free-spirited・machinist）には当てない",
              mod.non_human_word(EN_SPIRITED[2]) is None and mod.inject(EN_SPIRITED, EN_TABLES, random.Random(1))[0] is not None)
        check("英語: 名前と概要の行の外は見ない",
              mod.non_human_word("A village haunted by ghosts\n【NPC to generate】\n- Name: Innkeeper\n"
                                 "- Overview: Runs an inn\n- Strength rank: 8\nStrong enough to slay a dragon") is None)
        check("英語: lang を省くと表示の言語、渡せばその言語",
              mod.classify(EN_SINGLE, "ja") is None and mod.classify(SINGLE, "ja") == ("single", 2))
    check("表に無い言語は何もしない（日本語の印で探さない）",
          mod.classify(SINGLE, "zh-Hant") is None and mod.inject(TOWN, TABLES, random.Random(1), lang="zh-Hant") == (None, [])
          and mod.non_human_word(DOLL[2], "zh-Hant") is None)
    check("lang を渡せば表示の言語によらず英語の印", mod.classify(EN_TOWN, "en") == ("town", 2))

    # 同梱の英語の表
    en_path = mod.seeds_path(MOD_DIR, "en")
    check("英語の表は seeds.default.en.json", en_path and os.path.basename(en_path) == "seeds.default.en.json", en_path)
    bundled_en = mod.read_seeds(en_path, "en")
    bundled_ja = mod.read_seeds(os.path.join(MOD_DIR, mod.DEFAULT_SEEDS_FILE_NAME), "ja")
    check("英語の表も外見9軸・性格6軸・来歴9軸で、軸ごとの句の数と割合が日本語の表と同じ",
          all([(len(rows), c) for _a, rows, c in bundled_en[s]] == [(len(rows), c) for _a, rows, c in bundled_ja[s]]
              for s in mod.SECTIONS), [(len(bundled_en[s]), len(bundled_ja[s])) for s in mod.SECTIONS])
    en_names = {s: [a for a, _r, _c in bundled_en[s]] for s in mod.SECTIONS}
    ja_names = {s: [a for a, _r, _c in bundled_ja[s]] for s in mod.SECTIONS}
    rename = {ja: en for s in mod.SECTIONS for ja, en in zip(ja_names[s], en_names[s])}
    check("英語の表の not_for は日本語の表と同じ軸・同じ役",
          all({rename[a]: set(r) for a, r in bundled_ja["_not_for"][s].items()}
              == {a: set(r) for a, r in bundled_en["_not_for"][s].items()} for s in mod.SECTIONS)
          and bundled_en["_roles"] == bundled_ja["_roles"], bundled_en["_not_for"])
    check("英語の表の drops は日本語の表と同じ数で、宛先は英語の軸の名前",
          all(len(bundled_en["_drops"][s]) == len(bundled_ja["_drops"][s]) for s in mod.SECTIONS)
          and bundled_en["_drops"]["look"].get(("hair length", "Hair cropped short")) == ["hairstyle"]
          and all(t in en_names["description"] + en_names["look"] for s in mod.SECTIONS
                  for targets in bundled_en["_drops"][s].values() for t in targets), bundled_en["_drops"])
    en_rows = [p for s in mod.SECTIONS for _a, rows, _c in bundled_en[s] for p in rows]
    check("英語の表の句は日本語の字も句点も無く、末尾に . を付けない（繋ぐときに付ける）",
          not any(any("　" <= ch <= "鿿" for ch in p) or p.endswith(".") for p in en_rows),
          [p for p in en_rows if p.endswith(".")][:3])
    check("英語の表の句は上限 150 字に収まり、同梱の最長は 80 字以下",
          all(mod.usable(p, mod.PHRASE_LIMITS["en"]) for p in en_rows) and max(len(p) for p in en_rows) <= 80,
          max(en_rows, key=len))
    import re as _re
    gendered_en = [p for p in en_rows if _re.search(
        r"\b(?:he|she|his|her|him|man|woman|men|women|boy|girl|wife|husband|son|daughter|mother|father|"
        r"sister|brother|beard|bride|groom)\b", p, _re.I)]
    check("英語の表に性別を決める語が無い", not gendered_en, gendered_en)
    en_lines = [mod.compose_person(bundled_en, random.Random(i), lang="en") for i in range(300)]
    hair_rows = {p: a for a, rows, _c in bundled_en["look"] if "hair" in a for p in rows}
    def hair_adjacent(line):
        flags = [p in hair_rows for p in line.rstrip(".").split(". ")]
        first = flags.index(True) if True in flags else 0
        return all(flags[first:first + sum(flags)])
    check("英語の表: hair の軸は隣り合う", all(hair_adjacent(l) for l in en_lines), en_lines[:2])
    en_owners = [mod.compose_person(bundled_en, random.Random(i), role="owner", lang="en") for i in range(300)]
    en_players = [mod.compose_person(bundled_en, random.Random(i), role="player", lang="en") for i in range(300)]
    place_en = {p for a, rows, _c in bundled_en["description"]
                if a in ("reason for being here", "current worry", "reputation in town") for p in rows}
    age_en = {p for a, rows, _c in bundled_en["look"] if a == "apparent age" for p in rows}
    check("英語の表: 施設の主に子どもが出ない（十代は出る）",
          not any("still be called a child" in l for l in en_owners) and any("mid-teens" in l for l in en_owners))
    check("英語の表: 主人公には年齢と土地に住む人の軸が付かない",
          not any(p in l.rstrip(".").split(". ") for l in en_players for p in place_en | age_en)
          and any("eyes" in l for l in en_players), [l for l in en_players if any(p in l for p in age_en)][:2])
    check("英語の表: 子どもの年齢と前の生業が同じ人物に出ない",
          not any(("mid-teens" in l or "still be called a child" in l) and "Once " in l for l in en_lines))

    # 表のファイルの選び方（120_ の名簿と同じ決まり）
    tmp = tempfile.mkdtemp(prefix="npc_variety_en_")
    try:
        def put(name, data):
            with io.open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
        put("seeds.default.json", {"look": {"髪": ["黒い髪", "x" * 61]}})
        check("英語の表が無ければ日本語の表へ落ちる", os.path.basename(mod.seeds_path(tmp, "en")) == "seeds.default.json")
        check("1句の上限は言語ごと（日本語 60・英語 150）",
              mod.read_seeds(mod.seeds_path(tmp), "ja")["look"] == [("髪", ["黒い髪"], 100)]
              and mod.read_seeds(mod.seeds_path(tmp), "en")["look"] == [("髪", ["黒い髪", "x" * 61], 100)])
        check("表に無い言語の1句の上限は英語の 150（前は日本語の 60）",
              mod.read_seeds(mod.seeds_path(tmp), "zh-Hant")["look"] == [("髪", ["黒い髪", "x" * 61], 100)])
        check("表に無い言語の表のファイルは英語の名前を先に探す（前は日本語の名前だけ）",
              mod.seed_file_names("zh-Hant") == [mod.SEEDS_FILE_NAMES["en"],
                                                  (mod.SEEDS_FILE_NAME, mod.DEFAULT_SEEDS_FILE_NAME)]
              and mod.seed_file_names("ja") == mod.seed_file_names() == [(mod.SEEDS_FILE_NAME,
                                                                          mod.DEFAULT_SEEDS_FILE_NAME)])
        put("seeds.json", {"look": {"髪": ["手元の髪"]}})
        put("seeds.default.en.json", {"look": {"hair": ["Black hair"]}})
        check("英語では同梱の英語の表が日本語の手元の表より先",
              os.path.basename(mod.seeds_path(tmp, "en")) == "seeds.default.en.json"
              and os.path.basename(mod.seeds_path(tmp)) == "seeds.json"
              and os.path.basename(mod.seeds_path(tmp, "ja")) == "seeds.json")
        put("seeds.en.json", {"look": {"hair": ["My hair"]}})
        check("英語の手元の表 seeds.en.json が最優先", os.path.basename(mod.seeds_path(tmp, "en")) == "seeds.en.json")
        check("同梱の表の対応（手元 → 同じ言語の同梱）",
              os.path.basename(mod.bundled_path_of(tmp, os.path.join(tmp, "seeds.en.json"))) == "seeds.default.en.json"
              and os.path.basename(mod.bundled_path_of(tmp, os.path.join(tmp, "seeds.json"))) == "seeds.default.json"
              and mod.bundled_path_of(tmp, os.path.join(tmp, "other.json")) is None)
        reports = []
        seed_file = mod.SeedFile(tmp, reports.append)
        got_en = seed_file.current("en")
        got_ja = seed_file.current("ja")
        check("SeedFile: 言語が替われば読むファイルも替わる",
              got_en["look"] == [("hair", ["My hair"], 100)] and got_ja["look"] == [("髪", ["手元の髪"], 100)]
              and "seeds.en.json" in reports[0] and "seeds.json" in reports[-1], reports)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # -- 経路 --------------------------------------------------------------------
    print("\n[経路]")
    out_dir = tempfile.mkdtemp(prefix="npc_variety_out_")
    try:
        for name, fn in _PRISTINE.items():
            setattr(FakeClient, name, fn)
        client = FakeClient()
        ctx = FakeCtx(client, out_dir, MOD_DIR)
        mod.RNG = random.Random(7)
        mod.apply(ctx)
        check("注入でエラーを出さない", not any(l.startswith("ERROR") for l in ctx.lines), ctx.lines)
        check("仕掛かった記録", any("armed on" in l and "句 from seeds.default.json" in l for l in ctx.lines), ctx.lines)
        messages = [{"role": "system", "content": SINGLE[0]}, {"role": "system", "content": SINGLE[1]},
                    {"role": "user", "content": SINGLE[2]}]
        client.chat("m", messages)
        sent = client.sent[-1]
        check("chat: user 本文に種が載る", mod.HEAD_SINGLE in sent[2]["content"], sent[2]["content"][-200:])
        check("chat: system は変わらない", sent[0]["content"] == SINGLE[0] and sent[1]["content"] == SINGLE[1])
        check("chat: 元の messages は変わらない", messages[2]["content"] == SINGLE[2])
        client.chat("m", [{"role": "user", "content": GUARD[2]}, {"role": "system", "content": GUARD[0]}])
        check("chat: 衛兵はそのまま", client.sent[-1][0]["content"] == GUARD[2])
        client.chat("m", [{"role": "system", "content": DOLL[0]}, {"role": "system", "content": DOLL[1]},
                          {"role": "user", "content": DOLL[2]}])
        check("chat: 人でない単体はそのまま", client.sent[-1][2]["content"] == DOLL[2])
        town_messages = [{"role": "system", "content": TOWN[0]}, {"role": "system", "content": TOWN[1]},
                         {"role": "user", "content": TOWN[2]}]
        client.chat("m", town_messages)
        check("chat: 町は8人ぶん", client.sent[-1][2]["content"].count("\n- ") >= 8 + 2,
              client.sent[-1][2]["content"][-300:])
        client.chat("m", [{"role": "system", "content": PLAYER[0]}, {"role": "user", "content": PLAYER[1]}])
        check("chat: さいころの主人公に種が載る", mod.FOOT_PLAYER in client.sent[-1][1]["content"],
              client.sent[-1][1]["content"][-300:])
        with io.open(os.path.join(out_dir, mod.LOG_BASENAME), encoding="utf-8") as fh:
            log = fh.read()
        check("[SEED] が残る（単体1・町1・主人公1）", log.count("[SEED]") == 3 and "single" in log
              and "town" in log and "player" in log, log[-400:])
        check("[SKIP] が残る（人でない単体1）", log.count("[SKIP]") == 1 and "ゴーレム" in log, log[-400:])
        check("[SEED] に種の文","宿屋(inn)の owner:" in log and "この人物:" in log, log[-400:])
        # 言語は送り口のモジュールで決まる（窓口の `p.lang`。TECH.md §5.18）
        client.chat("m", [{"role": "system", "content": EN_SINGLE[1]}, {"role": "user", "content": EN_SINGLE[2]}], lang="en")
        check("chat: 英語のモジュールの送り口なら、日本語表示でも英語の頼みに英語の種",
              EN_HEADS[0] in client.sent[-1][1]["content"], client.sent[-1][1]["content"][-300:])
        client.chat("m", [{"role": "system", "content": SINGLE[1]}, {"role": "user", "content": SINGLE[2]}], lang="en")
        check("chat: 英語のモジュールの送り口では、日本語の印で探さない", client.sent[-1][1]["content"] == SINGLE[2])
        check("例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        for name, fn in _PRISTINE.items():
            setattr(FakeClient, name, fn)
        shutil.rmtree(out_dir, ignore_errors=True)

    print("\n[経路（英語表示）]")
    out_dir = tempfile.mkdtemp(prefix="npc_variety_out_en_")
    try:
        with i18n.override("en"):
            client = FakeClient()
            ctx = FakeCtx(client, out_dir, MOD_DIR)
            mod.RNG = random.Random(7)
            mod.apply(ctx)
            check("英語: 仕掛かった記録は英語の表", any("armed on" in l and "句 from seeds.default.en.json" in l
                                                  for l in ctx.lines), ctx.lines)
            head_single, head_town = EN_HEADS
            client.chat("m", [{"role": "system", "content": EN_SINGLE[0]}, {"role": "system", "content": EN_SINGLE[1]},
                              {"role": "user", "content": EN_SINGLE[2]}])
            sent = client.sent[-1]
            check("英語の chat: user 本文に英語の種が載り、system は変わらない",
                  head_single in sent[2]["content"] and sent[1]["content"] == EN_SINGLE[1]
                  and not any("぀" <= ch <= "鿿" for ch in sent[2]["content"]), sent[2]["content"][-300:])
            client.chat("m", [{"role": "system", "content": EN_TOWN[1]}, {"role": "user", "content": EN_TOWN[2]}])
            check("英語の chat: 町は8人ぶん", client.sent[-1][1]["content"].count("\n- ") >= 8 + 2
                  and head_town in client.sent[-1][1]["content"], client.sent[-1][1]["content"][-300:])
            client.chat("m", [{"role": "system", "content": EN_DOLL[1]}, {"role": "user", "content": EN_DOLL[2]}])
            check("英語の chat: 人でない単体はそのまま", client.sent[-1][1]["content"] == EN_DOLL[2])
            client.chat("m", [{"role": "system", "content": SINGLE[1]}, {"role": "user", "content": SINGLE[2]}])
            check("英語の chat: 日本語の頼みはそのまま", client.sent[-1][1]["content"] == SINGLE[2])
        with io.open(os.path.join(out_dir, mod.LOG_BASENAME), encoding="utf-8") as fh:
            log = fh.read()
        check("英語: [SEED] 2つと [SKIP] 1つ", log.count("[SEED]") == 2 and log.count("[SKIP]") == 1
              and "Golem" in log and "owner of the inn:" in log, log[-400:])
        check("英語: 例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        for name, fn in _PRISTINE.items():
            setattr(FakeClient, name, fn)
        shutil.rmtree(out_dir, ignore_errors=True)

    check_ages()
    check_age_field()

    print("\n{} check(s), {} failure(s)".format(len(passed) + len(failures), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
