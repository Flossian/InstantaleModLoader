# -*- coding: utf-8 -*-
"""414_quest_dungeon_route をゲーム抜きで通す。

    python tools/tests/test_quest_dungeon_route.py

確認するもの:

  順路       … 地点2つ以上・重なり無しだけ読む。入口は -1、順路の外は None
  移動       … 審判が移動を返した回は行き先を順路の次に直す（飛ばし・戻り）。移動の無い回は触らない
  進むボタン … 押した回は移動が無くても順路の次へ。降りる・上位の GM を呼ぶ返答は何も起きない回に替える
  撤退       … 最終ボスが残っている間、選択肢を押しただけの回の撤退は保留（最後の地点でも）。自由入力の回は通す
  保留       … 最後の地点より前の邂逅・最終ボスを含む戦闘・最終ボスを残した帰還を、何も起きない回に替える。
               最終ボスの残っていない帰還は通す。元の返答は書き換えない
  通す       … 最後の地点・次の地点が型の候補に無い（保留もしない）・型を組めない
  選択肢     … 地点の名前そのものの選択肢を外す。全部が地点なら代わりを1つ残す
  形         … 返答が pydantic v2 風・v1 風・素の辞書のどれでも同じ答え
  1体化      … 最終ボスだけの複数体を最初の1体に。ほかの敵が混ざる・もう1体なら触らない
  まとめる   … ただ進むだけの選択肢（先へ進む・奥へ進むなど）は1つにして進むボタンに置き換える。最後の地点では残す
  ボタン     … 選択肢のいちばん上に出す。既定は地点の名前なし、設定 SHOW_PLACE で名前つき
  包み       … 現在地を読んで書き換える・GM コールと依頼の食い違いは通す・ボタンの出し方・戦闘の開始
  無限ループ … どんな返答が続いても、進むボタンだけ押せば地点の数の手で最後の地点に着く
  進む選択肢の文 … 返答の型に欄を足して AI に書かせ、進むボタンに出す。押下は目印で見分ける。
               欄が空・地点の名前入り・保留した回・別の依頼では使わない
  言語・並び … 文言は世界の言語。訳の表に原文が在る。`412_` より先に適用する
"""
import importlib.util
import io
import itertools
import json
import os
import sys
import types
import typing

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test",
                                        "quest_dungeon_route"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import i18n                  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("cannot find one *{} in {}: {}".format(suffix, MODS_DIR, matches))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    return folder, os.path.join(folder, manifest["entry"]), manifest, matches[0]


FOLDER, ENTRY, MANIFEST, FOLDER_NAME = find_mod("_quest_dungeon_route")
spec = importlib.util.spec_from_file_location("quest_dungeon_route_under_test", ENTRY)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


# ------------------------------------------------------------------ 返答の型の代わり
class Info(object):
    """pydantic v2 の FieldInfo の代わり。"""

    def __init__(self, annotation):
        self.annotation = annotation


class OldInfo(object):
    """pydantic v1 の ModelField の代わり。"""

    def __init__(self, annotation):
        self.outer_type_ = annotation


def validate(annotation, value):
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Literal:
        if value not in args:
            raise ValueError("{!r} is not one of {}".format(value, args))
    elif origin in (list, typing.List):
        for item in value:
            validate(args[0], item)


class Model(object):
    """v2 風。`model_fields` と `model_copy(update=)`。"""
    model_fields = {}
    before = ()

    def __init__(self, **values):
        for fill in self.before:
            # 本物と同じ渡し方。classmethod にはクラスを、素の関数には ValidationInfo を2つ目に渡す
            values = fill.__get__(None, type(self))(values) if isinstance(fill, classmethod) else fill(values, object())
        for name, info in self.model_fields.items():
            if name not in values:
                raise ValueError("missing " + name)
            validate(info.annotation, values[name])
            setattr(self, name, values[name])

    def model_copy(self, update=None):
        new = type(self).__new__(type(self))
        new.__dict__.update(self.__dict__)
        new.__dict__.update(update or {})
        return new


class OldModel(object):
    """v1 風。`__fields__` と `copy(update=)`。"""
    __fields__ = {}

    def __init__(self, **values):
        for name, info in self.__fields__.items():
            if name not in values:
                raise ValueError("missing " + name)
            validate(info.outer_type_, values[name])
            setattr(self, name, values[name])

    def copy(self, update=None):
        new = type(self).__new__(type(self))
        new.__dict__.update(self.__dict__)
        new.__dict__.update(update or {})
        return new


ROUTE = ["一の間", "二の間", "三の間", "奥の間"]
ENEMIES = ("雑魚", "主")
KINDS = ("battle", "encounter_final_boss", "field_event", "take_a_rest", "retire_from_the_quest",
         "return_after_completion", "call_free_action", "nothing_happens")


def turn_models(places=ROUTE, old=False, with_nothing=True, without=()):
    """その回の返答の型。移動先の候補は `places` と None。"""
    base, info, key = (OldModel, OldInfo, "__fields__") if old else (Model, Info, "model_fields")
    enemy = typing.Literal[ENEMIES]

    def make(name, **fields):
        return type(name, (base,), {key: {k: info(v) for k, v in fields.items()}})

    made = {
        "battle": make("Battle", type=typing.Literal["battle"], enemies=typing.List[enemy]),
        "encounter_final_boss": make("EncounterFinalBoss", type=typing.Literal["encounter_final_boss"],
                                     enemies=typing.List[enemy]),
        "field_event": make("FieldEvent", type=typing.Literal["field_event"]),
        "take_a_rest": make("TakeARest", type=typing.Literal["take_a_rest"]),
        "retire_from_the_quest": make("Retire", type=typing.Literal["retire_from_the_quest"]),
        "return_after_completion": make("Return", type=typing.Literal["return_after_completion"]),
        "call_free_action": make("CallFree", type=typing.Literal["call_free_action"]),
        "nothing_happens": make("NothingHappens", type=typing.Literal["nothing_happens"],
                                next_choices=typing.List[str]),
    }
    kinds = tuple(model for name, model in made.items() if (with_nothing or name != "nothing_happens")
                  and name not in without)
    made["statement"] = make("Statement", narration=str,
                             move_to=typing.Optional[typing.Literal[tuple(places)]],
                             turn_resolution=typing.Union[kinds])
    made["result"] = make("Result", game_master_statement=made["statement"],
                          party_member_statements=list)
    return made


class Area(object):
    def __init__(self, locations, name="迷宮"):
        self.locations = locations
        self.name = name


class Quest(object):
    def __init__(self, locations=ROUTE, bosses=("主",), quest_area_id="7"):
        self.area = Area(list(locations) if isinstance(locations, (list, tuple)) else locations)
        self.remaining_boss_list = list(bosses)
        self.remaining_miniboss_list = []
        self.remaining_normal_battle_count = 0
        # 実物の形（GAME.md §2.9）。最終ボスが複数の依頼は見ていないので、並びで代える
        entries = [{"type": "boss", "data": {"name": name, "description": "", "race": "beast"}} for name in bosses]
        self.boss = entries[0] if len(entries) == 1 else entries
        self.quest_area_id = quest_area_id


TALK = [{"speaker": "仲間", "statement": "あれが親玉か"}]


def resolution(models, kind, **values):
    if kind in ("battle", "encounter_final_boss"):
        values.setdefault("enemies", ["主"] if kind == "encounter_final_boss" else ["雑魚"])
    if kind == "nothing_happens":
        values.setdefault("next_choices", ["調べる", "休む"])
    return models[kind](type=kind, **values)


def answer(models, kind, move_to=None, narration="語り", **values):
    statement = models["statement"](narration=narration, move_to=move_to,
                                    turn_resolution=resolution(models, kind, **values))
    return models["result"](game_master_statement=statement, party_member_statements=list(TALK))


def shape(result):
    statement = mod.field(result, "game_master_statement")
    return mod.field(mod.field(statement, "turn_resolution"), "type"), mod.field(statement, "move_to")


TEXTS = {"hold": "<保留>", "move": "<進む>", "look": "<調べる>", "advance": "次へ"}


def run(result, index, pressed=False, quest=None, route=ROUTE, chosen=False):
    return mod.rewrite(result, quest or Quest(), index, route, pressed, TEXTS, chosen)


# ------------------------------------------------------------------ 順路
print("route:")
check("順路を読む", mod.route_of(Quest()) == ROUTE)
check("地点1つは読まない", mod.route_of(Quest(["一の間"])) is None)
check("重なりのある並びは読まない", mod.route_of(Quest(["一の間", "一の間"])) is None)
check("文字列でない並びは読まない", mod.route_of(Quest(["一の間", 3])) is None)
check("辞書の並びは読まない", mod.route_of(Quest({"一の間": 1, "二の間": 2})) is None)
check("辞書の依頼も読む", mod.route_of({"area": {"locations": ROUTE}}) == ROUTE)
check("順路の中の位置", mod.position(ROUTE, "三の間") == 2)
check("種類が入口なら -1", mod.position(ROUTE, "門", "entrance") == -1)
check("「エリアの名前 - 」で始まる名前は入口", mod.position(ROUTE, "迷宮 - 入口", "dungeon_location", "迷宮") == -1)
check("英語の入口の名前も入口", mod.position(ROUTE, "Maze - Entrance", "dungeon_location", "Maze") == -1)
check("順路にも入口にも当たらなければ None", mod.position(ROUTE, "別の間", "dungeon_location", "迷宮") is None)
check("名前が無ければ None", mod.position(ROUTE, None, "entrance") is None)

check("最終ボスの名前を実物の形から読む", mod.boss_names(Quest(bosses=("主",))) == ["主"], mod.boss_names(Quest()))
check("最終ボスの並びも読む", mod.boss_names(Quest(bosses=("主", "副", "主"))) == ["主", "副"])
check("最終ボスが読めなければ残りの並び", mod.boss_names({"boss": None, "remaining_boss_list": ["主"]}) == ["主"])

# ------------------------------------------------------------------ 移動
print("move:")
m = turn_models()
src = answer(m, "battle", move_to="奥の間")
new, detail = run(src, 0)
check("飛ばしは順路の次に直す", shape(new) == ("battle", "二の間"), shape(new))
check("戦闘はそのまま", new.game_master_statement.turn_resolution is src.game_master_statement.turn_resolution)
check("地の文と仲間の発言はそのまま",
      new.game_master_statement.narration == "語り" and new.party_member_statements == TALK)
check("元の返答は書き換えない", shape(src) == ("battle", "奥の間"))
check("ログに元の行き先と直した先", "'奥の間' -> '二の間'" in detail, detail)

new, _ = run(answer(m, "field_event", move_to="一の間"), 2)
check("戻りは順路の次に直す", shape(new) == ("field_event", "奥の間"), shape(new))

src = answer(m, "nothing_happens", move_to="二の間")
new, detail = run(src, 0)
check("順路の次への移動は触らない", new is src and detail is None, detail)

src = answer(m, "battle", move_to=None)
new, detail = run(src, 1)
check("移動の無い回は触らない", new is src and detail is None, detail)

src = answer(m, "take_a_rest", move_to="二の間")
new, detail = run(src, 1)
check("現在地と同じ移動先は移動と数えない", new is src and detail is None, detail)

new, _ = run(answer(m, "battle", move_to="三の間"), -1)
check("入口からの移動は最初の地点へ", shape(new) == ("battle", "一の間"), shape(new))

for kind in ("retire_from_the_quest", "call_free_action"):
    src = answer(m, kind, move_to=None)
    new, detail = run(src, 1)
    check("押していない回の {} は触らない".format(kind), new is src and detail is None, detail)

# ------------------------------------------------------------------ 進むボタン
print("advance:")
for kind in ("battle", "field_event", "take_a_rest", "nothing_happens"):
    new, detail = run(answer(m, kind, move_to=None), 1, pressed=True)
    check("押した回は移動が無くても次へ（{}）".format(kind), shape(new) == (kind, "三の間"), shape(new))
new, _ = run(answer(m, "battle", move_to="一の間"), 1, pressed=True)
check("押した回の戻りも次へ", shape(new) == ("battle", "三の間"), shape(new))
src = answer(m, "battle", move_to="三の間")
new, detail = run(src, 1, pressed=True)
check("押した回に次の地点が返っていれば触らない", new is src and detail is None, detail)
for kind in ("retire_from_the_quest", "call_free_action"):
    new, detail = run(answer(m, kind, move_to=None), 1, pressed=True)
    check("押した回の {} は何も起きない回に替えて次へ".format(kind),
          shape(new) == ("nothing_happens", "三の間")
          and new.game_master_statement.narration == "<進む>"
          and new.game_master_statement.turn_resolution.next_choices == ["<調べる>"]
          and new.party_member_statements == [], (shape(new), detail))
src = answer(m, "return_after_completion", move_to=None)
new, detail = run(src, 1, pressed=True, quest=Quest(bosses=()))
check("最終ボスの残っていない帰還は、押した回でも触らない", new is src and detail is None, detail)
for kind in ("retire_from_the_quest", "call_free_action"):
    src = answer(m, kind, move_to="奥の間")
    new, detail = run(src, 1)
    check("押していない回の {} は、移動先が付いていても触らない".format(kind), new is src and detail is None, detail)

# ------------------------------------------------------------------ 保留
print("hold:")
src = answer(m, "encounter_final_boss", move_to=None)
new, detail = run(src, 1)
check("邂逅を何も起きない回に替える", shape(new) == ("nothing_happens", None), shape(new))
check("替えた回はその回の型", type(new.game_master_statement.turn_resolution) is m["nothing_happens"])
check("地の文は保留の文", new.game_master_statement.narration == "<保留>")
check("選択肢は代わりの1つ", new.game_master_statement.turn_resolution.next_choices == ["<調べる>"])
check("仲間の発言は空", new.party_member_statements == [])
check("元の返答は書き換えない",
      shape(src) == ("encounter_final_boss", None) and src.party_member_statements == TALK
      and src.game_master_statement.narration == "語り")
check("ログに保留", "encounter_final_boss held" in detail, detail)

new, _ = run(answer(m, "battle", move_to=None, enemies=["雑魚", "主"]), 0)
check("最終ボスを含む戦闘を保留", shape(new) == ("nothing_happens", None), shape(new))
src = answer(m, "battle", move_to=None, enemies=["雑魚"])
new, detail = run(src, 0)
check("最終ボスの居ない戦闘は通す", new is src and detail is None, detail)
new, _ = run(answer(m, "return_after_completion", move_to=None), 2, chosen=True)
check("最終ボスを残した帰還を保留", shape(new) == ("nothing_happens", None), shape(new))
src = answer(m, "return_after_completion", move_to=None)
new, detail = run(src, 2, quest=Quest(bosses=()))
check("最終ボスの残っていない帰還は通す", new is src and detail is None, detail)

new, _ = run(answer(m, "encounter_final_boss", move_to="奥の間"), 0)
check("移動つきの邂逅は、保留して順路の次へ",
      shape(new) == ("nothing_happens", "二の間") and new.game_master_statement.narration == "<進む>",
      (shape(new), new.game_master_statement.narration))
for kind in ("encounter_final_boss", "battle"):
    new, detail = run(answer(m, kind, move_to="奥の間", enemies=["主"]), 2)
    check("最後の地点へ移る回の {} は保留しない".format(kind), new.game_master_statement.narration == "語り"
          and shape(new) == (kind, "奥の間"), (shape(new), detail))
    new, _ = run(answer(m, kind, move_to=None, enemies=["主"]), 2, pressed=True)
    check("最後の地点へのボタンを押した回の {} は保留せず移る".format(kind), shape(new) == (kind, "奥の間"),
          shape(new))
    new, _ = run(answer(m, kind, move_to=None, enemies=["主"]), 2)
    check("最後の1つ手前でも、移らない回の {} は保留".format(kind), shape(new) == ("nothing_happens", None),
          shape(new))
new, _ = run(answer(m, "return_after_completion", move_to="奥の間"), 2, chosen=True)
check("最後の地点へ移る回でも、最終ボスを残した帰還は保留して移る",
      shape(new) == ("nothing_happens", "奥の間"), shape(new))
new, _ = run(answer(m, "encounter_final_boss", move_to=None), 0, pressed=True)
check("押した回の邂逅は、保留して順路の次へ", shape(new) == ("nothing_happens", "二の間"), shape(new))

# ------------------------------------------------------------------ 頼んでいない撤退
print("unasked retire:")
for at in (-1, 1, 3):
    src = answer(m, "retire_from_the_quest", move_to=None)
    new, detail = run(src, at, chosen=True)
    check("選択肢を押した回の撤退は保留（位置 {}）".format(at),
          shape(new) == ("nothing_happens", None) and new.game_master_statement.narration == "<保留>"
          and new.game_master_statement.turn_resolution.next_choices == ["<調べる>"]
          and new.party_member_statements == [] and "held" in detail, (shape(new), detail))
    check("保留しても元は書き換えない（位置 {}）".format(at), shape(src) == ("retire_from_the_quest", None))
    new, detail = run(src, at, chosen=False)
    check("自由入力の回の撤退は通す（位置 {}）".format(at), new is src and detail is None, detail)
    new, detail = run(src, at, chosen=True, quest=Quest(bosses=()))
    check("最終ボスが残っていなければ、押した回の撤退も通す（位置 {}）".format(at), new is src, detail)
    # 帰還（return_after_completion）。最終ボスが残っている間は、押した回は保留、自由入力の回は撤退として通す
    src = answer(m, "return_after_completion", move_to=None)
    new, detail = run(src, at, chosen=True)
    check("選択肢を押した回の帰還は保留（位置 {}）".format(at),
          shape(new) == ("nothing_happens", None) and "held" in detail, (shape(new), detail))
    new, detail = run(src, at)
    check("自由入力の回の帰還は撤退として通す（位置 {}）".format(at),
          shape(new) == ("retire_from_the_quest", None)
          and type(new.game_master_statement.turn_resolution) is m["retire_from_the_quest"]
          and new.game_master_statement.narration == "語り" and new.party_member_statements == TALK
          and shape(src) == ("return_after_completion", None) and "typed" in detail, (shape(new), detail))
    for chosen in (True, False):
        new, detail = run(src, at, chosen=chosen, quest=Quest(bosses=()))
        check("最終ボスを倒した後の帰還は触らない（位置 {}・押下 {}）".format(at, chosen), new is src, detail)
no_retire = turn_models(without=("retire_from_the_quest",))
src = answer(no_retire, "return_after_completion", move_to="奥の間")
new, detail = run(src, 0)
check("撤退の型が無ければ帰還は保留し、先へは進めない",
      shape(new) == ("nothing_happens", None) and new.game_master_statement.narration == "<保留>", (shape(new), detail))
new, detail = run(src, 0, pressed=True)
check("進むボタンを押した回の帰還は、保留して次へ", shape(new) == ("nothing_happens", "二の間"), (shape(new), detail))
src = answer(m, "battle", move_to=None)
new, detail = run(src, 3, chosen=True)
check("最後の地点の撤退でない返答は、押した回でも触らない", new is src and detail is None, detail)
src = answer(turn_models(with_nothing=False), "retire_from_the_quest")
new, detail = run(src, 3, chosen=True)
check("何も起きない回の型が無ければ撤退を通す", new is src and "passed" in (detail or ""), detail)

# ------------------------------------------------------------------ 通す
print("pass:")
LEAVING = ("retire_from_the_quest", "call_free_action", "return_after_completion")
for kind in KINDS:
    for move_to in (None, "奥の間"):
        src = answer(m, kind, move_to=move_to)
        new, detail = run(src, 3, pressed=True)
        check("最後の地点は触らない（{}・移動先 {}）".format(kind, move_to), new is src and detail is None, detail)
    # 最終ボスが残っている間、最後の地点から前の地点へは戻さない
    src = answer(m, kind, move_to="一の間")
    new, detail = run(src, 3)
    if kind == "return_after_completion":
        check("最後の地点: 自由入力の回の帰還は撤退として通し、移動先は触らない",
              shape(new) == ("retire_from_the_quest", "一の間"), (shape(new), detail))
    elif kind in LEAVING:
        check("最後の地点: 依頼を出る回・上位の GM に渡す回の移動先は触らない（{}）".format(kind),
              new is src and detail is None, detail)
    else:
        check("最後の地点から前の地点へ戻る移動を無しにする（{}）".format(kind),
              shape(new) == (kind, None) and shape(src) == (kind, "一の間")
              and "stays at the last location" in detail, (shape(new), detail))
    new, detail = run(src, 3, quest=Quest(bosses=()))
    check("最終ボスを倒した後は、最後の地点からの移動を触らない（{}）".format(kind), new is src and detail is None, detail)
src = answer(m, "nothing_happens", move_to=None, next_choices=["次へ（一の間）", "一の間", "調べる"])
new, detail = run(src, 3)
check("最後の地点でも、進むボタンを真似た選択肢だけ外す",
      new.game_master_statement.turn_resolution.next_choices == ["一の間", "調べる"]
      and shape(new) == ("nothing_happens", None) and "look-alikes" in detail, detail)
new, _ = run(answer(m, "nothing_happens", move_to=None, next_choices=["次へ（一の間）", "次へ"]), 3)
check("最後の地点で全部が真似なら代わりを1つ残す",
      new.game_master_statement.turn_resolution.next_choices == ["<調べる>"])

narrow = turn_models(places=["一の間", "奥の間"])
src = answer(narrow, "encounter_final_boss", move_to="奥の間")
new, detail = run(src, 0, pressed=True)
check("次の地点が候補に無ければ、保留も移動もしない",
      new is src and "is not a destination" in (detail or ""), detail)

no_nothing = turn_models(with_nothing=False)
src = answer(no_nothing, "encounter_final_boss", move_to=None)
new, detail = run(src, 1)
check("何も起きない回の型が無ければ通す", new is src and "passed" in (detail or ""), detail)

check("statement の無い返答は触らない", run({"x": 1}, 0) == ({"x": 1}, None))

# ------------------------------------------------------------------ 選択肢
print("choices:")
src = answer(m, "nothing_happens", move_to=None, next_choices=["調べる", "三の間", "奥の間"])
new, detail = run(src, 1)
check("地点の名前の選択肢を外す",
      new.game_master_statement.turn_resolution.next_choices == ["調べる"] and shape(new)[1] is None, detail)
check("外しても元は書き換えない",
      src.game_master_statement.turn_resolution.next_choices == ["調べる", "三の間", "奥の間"])
new, _ = run(answer(m, "nothing_happens", move_to=None, next_choices=["三の間"]), 1)
check("全部が地点の名前なら代わりを1つ残す",
      new.game_master_statement.turn_resolution.next_choices == ["<調べる>"])
src = answer(m, "take_a_rest", move_to=None)
src.game_master_statement.turn_resolution.next_choices = ["帰る", "次へ", " 次へ（地点） "]
new, detail = run(src, 1)
check("進むボタンと同じ文の選択肢を外す",
      new.game_master_statement.turn_resolution.next_choices == ["帰る"], detail)
new, detail = run(answer(m, "nothing_happens", move_to=None, next_choices=["先へ進む", "慎重に進む", "さらに奥へ進む"]), 1)
check("審判の選択肢からも、ただ進むだけの文を外す",
      new.game_master_statement.turn_resolution.next_choices == ["慎重に進む"], detail)
src = answer(m, "nothing_happens", move_to=None, next_choices=["先へ進む", "調べる"])
new, detail = run(src, 3)
check("最後の地点では、ただ進むだけの選択肢を残す", new is src and detail is None, detail)
for text, same in (("次の地点へ向かう", True), ("次の地点へと進む", True), ("次の場所へ移動する", True),
                   ("先へ向かう", True), ("塔へ向かう", False), ("Head to the next location", True),
                   ("Go on to the next area.", True), ("Go to the tower", False),
                   ("先へ進む", True), ("奥へ進む", True), ("さらに奥へ進む", True), ("進む", True),
                   ("先に進む", True), ("Go on", True), ("Press onward", True),
                   ("慎重に進む", False), ("塔の奥へ進む", False), ("周囲を調べる", False),
                   ("Go to the chapel", False), ("Proceed carefully", False), (None, False)):
    check("ただ進むだけの文の見分け: {!r}".format(text), mod.same_as_advance(text, "次へ") is same)
stem = mod.ADVANCE_PLAIN
for text, same in ((stem, True), (" " + stem + "。", True), (stem + "（三の間）", True), (stem + "(三の間)", True),
                   (stem + "（旧街道（東）） ", True),
                   (stem + "前に周囲を調べる", False), (stem + "のはやめて休む", False),
                   (stem + "前に傷を手当てする", False), (stem + "（三の間）前に休む", False), (stem + "か迷う", False)):
    check("ボタンの文とその真似の見分け: {!r}".format(text),
          mod.like_advance(text, stem) is same and mod.same_as_advance(text, stem) is same)
english = "Go on to the next location"
for text, same in ((english, True), (english + " (Tower)", True), (english + " after resting", False)):
    check("英語のボタンの文とその真似の見分け: {!r}".format(text), mod.same_as_advance(text, english) is same)
src = answer(m, "nothing_happens", move_to=None, next_choices=["次へ行く前に傷を手当てする"])
new, detail = run(src, 1)
check("ボタンの文で始まるだけの別の行動は外さない", new is src and detail is None, detail)
# 最後の地点へ移る回: 選択肢は着いた先で並ぶ
for pressed, move_to in ((True, None), (False, "奥の間")):
    src = answer(m, "nothing_happens", move_to=move_to, next_choices=["奥へ進む", "次へ", "一の間"])
    new, detail = run(src, 2, pressed=pressed)
    check("最後の地点へ移る回は、先へ向かう選択肢を残して真似だけ外す（押下 {}）".format(pressed),
          new.game_master_statement.turn_resolution.next_choices == ["奥へ進む", "一の間"]
          and shape(new)[1] == "奥の間", (shape(new), detail))
new, detail = run(answer(m, "nothing_happens", move_to=None, next_choices=["奥へ進む", "調べる"]), 2)
check("最後の地点の1つ手前に留まる回は、ただ進むだけの文を外す",
      new.game_master_statement.turn_resolution.next_choices == ["調べる"], detail)
src = answer(m, "nothing_happens", move_to=None, next_choices=["三の間へ急ぐ"])
new, detail = run(src, 1)
check("地点の名前を含むだけの選択肢は触らない", new is src and detail is None, detail)

# ------------------------------------------------------------------ 形
print("shapes:")
old = turn_models(old=True)
new, _ = run(answer(old, "encounter_final_boss", move_to="奥の間"), 0)
check("v1 風の型でも同じ答え",
      shape(new) == ("nothing_happens", "二の間")
      and type(new.game_master_statement.turn_resolution) is old["nothing_happens"], shape(new))
plain = {"game_master_statement": {"narration": "語り", "move_to": "奥の間",
                                   "turn_resolution": {"type": "encounter_final_boss", "enemies": ["主"]}},
         "party_member_statements": list(TALK)}
new, _ = run(plain, 0, quest={"area": {"locations": ROUTE}, "remaining_boss_list": ["主"]})
check("素の辞書でも同じ答え",
      shape(new) == ("nothing_happens", "二の間") and new["party_member_statements"] == []
      and plain["game_master_statement"]["move_to"] == "奥の間", new)

# ------------------------------------------------------------------ 1体化
print("single boss:")
first, second = {"name": "主1", "hp": 9}, {"name": "主2", "hp": 5}
enemies = {"主1": first, "主2": second}
changed, detail = mod.singularize(enemies, ["主"])
check("複数体を最初の1体に", changed and list(enemies) == ["主"] and enemies["主"] is first, enemies)
check("残した個体の名前は番号なし・能力値はそのまま", first == {"name": "主", "hp": 9}, first)
enemies = {"主1": {"name": "主1"}}
changed, _ = mod.singularize(enemies, ["主"])
check("番号つきの1体は番号なしの鍵に", changed and list(enemies) == ["主"])
enemies = {"主": {"name": "主"}}
check("番号なしの1体は触らない", mod.singularize(enemies, ["主"]) == (False, None) and list(enemies) == ["主"])
enemies = {"主1": {}, "雑魚": {}}
check("ほかの敵が混ざれば触らない", mod.singularize(enemies, ["主"])[0] is False and len(enemies) == 2)
enemies = {"主1": {}, "副1": {}}
check("最終ボスが2種類なら触らない", mod.singularize(enemies, ["主", "副"])[0] is False and len(enemies) == 2)
enemies = {"主の影1": {}, "主の影2": {}}
check("名前が前方一致するだけの敵は個体と数えない", mod.singularize(enemies, ["主"])[0] is False)
check("敵が辞書でなければ触らない", mod.singularize(None, ["主"]) == (False, None))


class Widget(object):
    def __init__(self, pos_hint):
        self.pos_hint = pos_hint


w = Widget({"x": 0.1, "y": 0.2})
check("絵を中央に置く", mod.center(w) and w.pos_hint == {"y": 0.2, "center_x": 0.5}, w.pos_hint)

# ------------------------------------------------------------------ 包み
class FakeCtx(BaseCtx):
    _mod = FOLDER_NAME
    mod_name = FOLDER_NAME
    # 送り口の持ち主（ローダの窓口 prompts が包む先）
    manager = types.SimpleNamespace(
        send_request=lambda *a, **k: None,
        send_request_with_no_structure=lambda *a, **k: None)

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.hooks = {}
        self.kw = {}
        self.logs = []

    def log(self, msg, level="INFO"):
        self.logs.append(msg)

    def log_exc(self, msg):
        self.logs.append(msg)

    def resolve(self, target):
        name = target.rpartition(":")[2].rsplit(".", 1)[-1]
        owner = self.manager if "llm_manager" in target else None
        return owner, name, getattr(owner, name, None)

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            self.kw[target] = kw
            return func
        return decorator


class Facility(object):
    def __init__(self, name, facility_type="dungeon_location"):
        self.name = name
        self.facility_type = facility_type


class AreaNow(object):
    def __init__(self, id):
        self.id = id


class App(object):
    def __init__(self, quest, here, area_id="7", facility_type="dungeon_location"):
        self.current_quest_data = quest
        self.facility = Facility(here, facility_type)
        self.area = AreaNow(area_id)
        self.in_boss_battle = False
        self.current_enemy_dict = {}


class View(object):
    def __init__(self, buttons):
        self.buttons = buttons

    def find(self, cls_name):
        for entry in self.buttons:
            if entry["spec"] == cls_name:
                return entry
        return None


def with_place(text, place):
    return mod.LABEL_WITH_PLACE.format(label=text, place=place)


def field_spec(default, description=None):
    """pydantic の `Field` の代わり。"""
    return Info(description)


def create_model(name, __base__=None, __validators__=None, **fields):
    """pydantic の `create_model` の代わり。欄を足した子の型を返す。検証は `mode="before"` の形だけ。"""
    have = dict(__base__.model_fields)
    have.update({key: Info(spec[0]) for key, spec in fields.items()})
    return type(name, (__base__,), {"model_fields": have, "specs": fields,
                                     "before": tuple((__validators__ or {}).values())})


PYDANTIC = types.ModuleType("pydantic")
PYDANTIC.Field, PYDANTIC.create_model = field_spec, create_model
PYDANTIC.model_validator = lambda mode: lambda fill: fill


class Structure(Model):
    """選択肢を書かせる頼みの返却型の代わり。"""
    model_fields = {"narration": Info(str), "choices": Info(typing.List[str])}

    def model_dump(self):
        return dict(self.__dict__)


class Call(object):
    def __init__(self, app):
        self.app = app


def log_lines(ctx):
    path = os.path.join(ctx.out_dir, mod.LOG_BASENAME)
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8") as fh:
        # 送り口の登録の1行（ローダが書く）は数えない
        return [line.rstrip("\n") for line in fh if line.strip() and "llm requests:" not in line]


print("hook:")
if os.path.isdir(OUT_DIR):
    for leftover in os.listdir(OUT_DIR):
        os.remove(os.path.join(OUT_DIR, leftover))
ctx = FakeCtx(OUT_DIR)
state = {"app": None}
provided, battle_hooks = {}, {}
real = (i18n.context, mod.ui.find_app, mod.ui.current_area, mod.ui.current_facility,
        mod.choices.provide, mod.battles.on, mod.ui.spec_cls_name)
try:
    i18n.context = lambda: i18n.Language("ja", "ja", "ja", "ja")
    mod.ui.find_app = lambda: state["app"]
    mod.ui.current_area = lambda app: app.area
    mod.ui.current_facility = lambda app: app.facility
    mod.ui.spec_cls_name = lambda entry: entry.get("spec") if isinstance(entry, dict) else None
    mod.choices.provide = lambda ctx, screen=None, **kw: provided.update(kw, screen=screen)
    mod.battles.on = lambda owner, ctx, kinds, **kw: battle_hooks.update(kw, owner=owner, kinds=kinds)
    mod.apply(ctx)
    own = {mod.TARGET, mod.ENEMY_DISPLAY_TARGET}
    sends = set(ctx.hooks) - own
    check("包むのは審判の関数と敵の表示、ほかは送り口（ローダの窓口 prompts）",
          own <= set(ctx.hooks) and sends and all(name.rsplit(":", 1)[-1].startswith("send_request")
                                                  for name in sends), sorted(ctx.hooks))
    check("包みは safe で required=False",
          all(ctx.kw[name].get("safe") is True and ctx.kw[name].get("required") is False for name in own), ctx.kw)
    check("ボタンは宣言型で預ける・印は使わない・押下を先に見る・組み直しの前に整える",
          callable(provided.get("offer")) and provided.get("screen") is None
          and callable(provided.get("refresh"))
          and callable(provided.get("intercept")) and provided.get("owner") == FOLDER_NAME, provided)
    check("戦闘は開始の後だけ",
          battle_hooks.get("kinds") == (mod.battles.START,) and callable(battle_hooks.get("after"))
          and battle_hooks.get("owner") == FOLDER_NAME, battle_hooks)
    hook, offer = ctx.hooks[mod.TARGET], provided["offer"]

    quest = Quest()
    state["app"] = App(quest, "二の間")
    label = with_place(mod.ADVANCE_PLAIN, "三の間")
    calls = []

    def orig_of(result):
        def orig(*args, **kwargs):
            calls.append((args, kwargs))
            return result
        return orig

    out = hook(orig_of(answer(m, "battle", move_to="奥の間")), quest, "log", {}, [], "", {}, {}, "奥へ")
    check("現在地を読んで行き先を直す", shape(out) == ("battle", "三の間"), shape(out))
    check("引数は素通し", calls == [((quest, "log", {}, [], "", {}, {}, "奥へ"), {})], calls)
    check("ログに1行", len(log_lines(ctx)) == 1 and "step 2/4" in log_lines(ctx)[0], log_lines(ctx))

    out = hook(orig_of(answer(m, "take_a_rest")), quest_data=quest, player_action=label)
    check("ボタンの文が入力なら、移動が無くても次へ", shape(out) == ("take_a_rest", "三の間"), shape(out))
    out = hook(orig_of(answer(m, "take_a_rest")), quest_data=quest, player_action=" " + label + "\n")
    check("前後の空白は無視する", shape(out) == ("take_a_rest", "三の間"), shape(out))
    out = hook(orig_of(answer(m, "retire_from_the_quest", move_to="一の間")),
               quest_data=quest, player_action=mod.ADVANCE_PLAIN)
    check("地点の名前の無い文が入力でも押したと数える（撤退は替えて次へ）",
          shape(out) == ("nothing_happens", "三の間"), shape(out))
    plain = answer(m, "take_a_rest")
    out = hook(orig_of(plain), quest_data=quest, player_action=with_place(mod.ADVANCE_PLAIN, "一の間"))
    check("別の地点の名前が付いた文でも、押したと数えて順路の次へ", shape(out) == ("take_a_rest", "三の間"),
          shape(out))
    out = hook(orig_of(answer(m, "take_a_rest")), quest_data=quest, player_action="先へ進む")
    check("自由入力のただ進むだけの文も押した回と数える", shape(out) == ("take_a_rest", "三の間"), shape(out))
    out = hook(orig_of(plain), quest_data=quest, player_action="休む")
    check("ほかの入力で移動の無い回は触らない", out is plain)

    saw = provided["intercept"]
    retire = answer(m, "retire_from_the_quest")
    check("押下は止めない", saw(state["app"], {"text": "周囲を調べる", "spec": "QuestPhaseManager"}, 0) is None)
    out = hook(orig_of(retire), quest_data=quest, player_action="周囲を調べる")
    check("押した選択肢と同じ入力の撤退は保留", shape(out) == ("nothing_happens", None), shape(out))
    out = hook(orig_of(retire), quest_data=quest, player_action="周囲を調べる")
    check("押下の覚えは1回で使い切る（次の同じ文は自由入力）", out is retire)
    saw(state["app"], {"text": "周囲を調べる", "spec": "QuestPhaseManager"}, 0)
    out = hook(orig_of(retire), quest_data=quest, player_action="依頼を降りて街へ帰る")
    check("押した選択肢と違う入力（自由入力）の撤退は通す", out is retire)
    saw(App(None, "二の間"), {"text": "出る", "spec": "MovePhaseManager"}, 0)
    out = hook(orig_of(retire), quest_data=quest, player_action="出る")
    check("依頼の外の押下は覚えない", out is retire)

    saw(state["app"], {"text": "撤退する", "spec": "QuestEventManager"}, 0)
    out = hook(orig_of(retire), quest_data=quest, player_action="撤退する")
    check("審判を通らないボタン（出来事など）の文は覚えない", out is retire)
    saw(state["app"], {"text": "周囲を調べる", "spec": "QuestPhaseManager"}, 0)
    saw(state["app"], {"text": "漁る", "spec": "LootPhaseManager"}, 0)
    out = hook(orig_of(retire), quest_data=quest, player_action="周囲を調べる")
    check("審判を通らないボタンの押下で、前の覚えも消える", out is retire)
    saw(state["app"], {"text": "GMコール", "spec": "QuestPhaseManager"}, 0)
    hook(orig_of(retire), quest_data=quest, player_action="GMコール")
    saw_after = hook(orig_of(retire), quest_data=quest, player_action="GMコールの後の自由入力")
    check("GM コールの回でも覚えを使い切る", saw_after is retire)
    for name, call in (("別の依頼の回", lambda: hook(orig_of(retire), quest_data=Quest(), player_action="撤退")),
                       ("返答が None の回", lambda: hook(lambda *a, **k: None, quest_data=quest, player_action="撤退"))):
        saw(state["app"], {"text": "撤退", "spec": "QuestPhaseManager"}, 0)
        call()
        out = hook(orig_of(retire), quest_data=quest, player_action="撤退")
        check("{}でも覚えを使い切る（次の同じ文は自由入力）".format(name), out is retire)

    def failing(*args, **kwargs):
        raise RuntimeError("no answer")
    saw(state["app"], {"text": "撤退", "spec": "QuestPhaseManager"}, 0)
    try:
        hook(failing, quest_data=quest, player_action="撤退")
    except RuntimeError:
        pass
    out = hook(orig_of(retire), quest_data=quest, player_action="撤退")
    check("審判が失敗した回でも覚えを使い切る", out is retire)

    held = answer(m, "encounter_final_boss")
    out = hook(orig_of(held), quest_data=quest, player_action="奥へ")
    check("保留の地の文と選択肢は日本語の原文",
          out.game_master_statement.narration == mod.HOLD_NARRATION
          and out.game_master_statement.turn_resolution.next_choices == [mod.LOOK_AROUND],
          out.game_master_statement.narration)

    gm = answer(m, "encounter_final_boss", move_to="奥の間")
    out = hook(orig_of(gm), quest_data=quest, player_action="ＧＭコール：状況を整理して")
    check("GM コールは通す", out is gm)
    out = hook(orig_of(gm), quest_data=Quest(), player_action="奥へ")
    check("進めている依頼と違う依頼は通す", out is gm)
    out = hook(lambda *a, **k: None, quest_data=quest, player_action="奥へ")
    check("返答が None なら触らない", out is None)

    state["app"] = App(quest, "二の間", area_id="8")
    out = hook(orig_of(gm), quest_data=quest, player_action="奥へ")
    check("依頼のエリアの外は通す", out is gm)
    state["app"] = App(quest, "見知らぬ間")
    out = hook(orig_of(gm), quest_data=quest, player_action="奥へ")
    check("順路にも入口にも当たらない現在地は通す", out is gm)
    state["app"] = App(quest, "奥の間")
    out = hook(orig_of(gm), quest_data=quest, player_action="奥へ")
    check("最後の地点は通す", out is gm)
    fake = answer(m, "nothing_happens", next_choices=[with_place(mod.ADVANCE_PLAIN, "一の間"), "調べる"])
    out = hook(orig_of(fake), quest_data=quest, player_action="奥へ")
    check("最後の地点で審判が真似た選択肢を外す",
          out.game_master_statement.turn_resolution.next_choices == ["調べる"])
    state["app"] = App(quest, "迷宮 - 入口")
    out = hook(orig_of(gm), quest_data=quest, player_action="奥へ")
    check("入口の邂逅は保留して最初の地点へ", shape(out) == ("nothing_happens", "一の間"), shape(out))

    single = Quest(["一の間"])
    state["app"] = App(single, "一の間")
    out = hook(orig_of(gm), quest_data=single, player_action="奥へ")
    check("地点1つの依頼は通す", out is gm)

    # ---- ボタン
    base = {"text": "調べる", "spec": "QuestPhaseManager"}
    state["app"] = app = App(quest, "二の間")
    made = offer(app, View([base]))
    check("次の地点へのボタンを1つ出す・既定は地点の名前なし",
          len(made) == 1 and made[0].text == mod.ADVANCE_PLAIN, made)
    check("ボタンは選択肢のいちばん上", made[0].place == mod.choices.FIRST, made[0].place)
    mod.SHOW_PLACE = True
    try:
        check("設定を入れると地点の名前つき", offer(app, View([base]))[0].text == label)
        check("名前つきでもいちばん上", offer(app, View([base]))[0].place == mod.choices.FIRST)
        check("入口では最初の地点の名前",
              offer(App(quest, "迷宮 - 入口"), View([base]))[0].text == with_place(mod.ADVANCE_PLAIN, "一の間"))
    finally:
        mod.SHOW_PLACE = False
    check("ボタンはゲームの選択肢の写し・押下はゲームへ流す",
          made[0].base is base and made[0].on_press is None and made[0].replace is False)
    check("進むボタンに目印を付ける", made[0].marks == {mod.MARK: True}, made[0].marks)
    # ---- ただ進むだけの選択肢をまとめる
    tidy = provided["refresh"]

    def quest_buttons(*texts):
        return [{"text": text, "spec": "QuestPhaseManager"} for text in texts]

    buttons = quest_buttons("周囲を調べる", "先へ進む", "漁る", "奥へ進む")
    plain = buttons[1]
    tidy(app, buttons)
    check("ただ進むだけの選択肢は1つにして先頭へ",
          [b["text"] for b in buttons] == ["先へ進む", "周囲を調べる", "漁る"] and buttons[0] is plain, buttons)
    made = offer(app, View(buttons))
    check("先頭のただ進むだけの選択肢を進むボタンに置き換える（文は AI の書いたまま）",
          len(made) == 1 and made[0].replace is True and made[0].base is plain
          and made[0].text == "先へ進む" and made[0].marks == {mod.MARK: True}, made)
    made = offer(app, View(quest_buttons(with_place(mod.ADVANCE_PLAIN, "一の間"), "漁る")))
    check("審判が真似た文を置き換えるときは固定の文", made[0].replace is True and made[0].text == mod.ADVANCE_PLAIN,
          made[0].text)
    buttons = quest_buttons("先へ進む")
    tidy(app, buttons)
    check("ただ進むだけの選択肢しか無くても1つは残す", [b["text"] for b in buttons] == ["先へ進む"])
    buttons = quest_buttons("慎重に進む", "塔の奥へ進む", "周囲を調べる")
    before = list(buttons)
    tidy(app, buttons)
    check("進み方・行き先を書いた選択肢は残す", buttons == before)
    made = offer(app, View(buttons))
    check("置き換える物が無ければ先頭に足す",
          made[0].replace is False and made[0].place == mod.choices.FIRST)
    buttons = [{"text": "先へ進む", "spec": "QuestEventManager"}, {"text": "調べる", "spec": "QuestPhaseManager"}]
    before = list(buttons)
    tidy(app, buttons)
    check("依頼中の選択肢でない物は動かさない", buttons == before)
    last_app = App(quest, "奥の間")
    buttons = quest_buttons("周囲を調べる", "奥へ進む")
    before = list(buttons)
    tidy(last_app, buttons)
    check("最後の地点ではまとめない（奥へ進むを残す）", buttons == before and offer(last_app, View(buttons)) is None)
    plain = mod.ADVANCE_PLAIN
    buttons = [{"text": plain, "spec": "QuestPhaseManager"}, {"text": "先へ進む", "spec": "QuestPhaseManager"},
               {"text": "漁る", "spec": "Loot"}]
    tidy(last_app, buttons)
    check("最後の地点では、進むボタンを真似た選択肢だけ外す", [b["text"] for b in buttons] == ["先へ進む", "漁る"], buttons)
    buttons = [{"text": plain, "spec": "QuestPhaseManager"}, {"text": "漁る", "spec": "Loot"}]
    tidy(last_app, buttons)
    check("最後の地点で、依頼の選択肢が真似だけなら残す", [b["text"] for b in buttons] == [plain, "漁る"], buttons)
    buttons = quest_buttons("周囲を調べる", "先へ進む")
    before = list(buttons)
    tidy(App(None, "二の間"), buttons)
    check("依頼の外ではまとめない", buttons == before)
    tidy(app, None)
    check("一覧が無くても落ちない", True)

    check("依頼中の選択肢が無い画面には出さない",
          offer(app, View([{"text": "攻撃", "spec": "BattlePhaseManager"}])) is None)
    check("最後の地点では出さない", offer(App(quest, "奥の間"), View([base])) is None)
    check("入口でもボタンを出す",
          offer(App(quest, "迷宮 - 入口"), View([base]))[0].text == mod.ADVANCE_PLAIN)
    check("依頼の外では出さない", offer(App(None, "二の間"), View([base])) is None)
    check("地点1つの依頼では出さない", offer(App(single, "一の間"), View([base])) is None)
    check("順路の外の現在地では出さない", offer(App(quest, "見知らぬ間"), View([base])) is None)

    # ---- 最終ボス戦
    app = App(quest, "奥の間")
    app.in_boss_battle = True
    app.current_enemy_dict = {"主1": {"name": "主1"}, "主2": {"name": "主2"}}
    battle_hooks["after"](Call(app))
    check("最後の地点の最終ボス戦は1体に", list(app.current_enemy_dict) == ["主"], app.current_enemy_dict)
    app = App(quest, "三の間")
    app.in_boss_battle = True
    app.current_enemy_dict = {"主1": {}, "主2": {}}
    battle_hooks["after"](Call(app))
    check("最後の地点でなければ触らない", len(app.current_enemy_dict) == 2)
    app = App(quest, "奥の間")
    app.current_enemy_dict = {"主1": {}, "主2": {}}
    battle_hooks["after"](Call(app))
    check("最終ボス戦の旗が無ければ触らない", len(app.current_enemy_dict) == 2)

    class Hud(object):
        def __init__(self):
            self.enemy_images = {"主": Widget({"x": 0.3})}

    hud = Hud()
    state["app"] = app = App(quest, "奥の間")
    app.in_boss_battle = True
    app.current_enemy_dict = {"主": {}}
    ctx.hooks[mod.ENEMY_DISPLAY_TARGET](lambda self: "painted", hud)
    check("1体の最終ボスの絵を中央に", hud.enemy_images["主"].pos_hint == {"center_x": 0.5})
    hud = Hud()
    app.current_enemy_dict = {"主": {}, "雑魚": {}}
    out = ctx.hooks[mod.ENEMY_DISPLAY_TARGET](lambda self: "painted", hud)
    check("ほかの敵が居れば絵は動かさない・戻り値は素通し",
          hud.enemy_images["主"].pos_hint == {"x": 0.3} and out == "painted")

    # ---- 無限ループ
    # 審判がどの種類の返答を、どの移動先で返し続けても、進むボタンだけを押す遊び方は
    # 地点の数だけの手で最後の地点に着く（保留の回にもボタンが在り、押せば必ず移る）。
    print("no loop:")
    stuck = []
    moves = [None] + ROUTE
    for kind, move in itertools.product(KINDS, moves):
        for bosses in (("主",), ()):
            quest = Quest(bosses=bosses)
            app = App(quest, "迷宮 - 入口")
            state["app"] = app
            steps, ended = 0, False
            while app.facility.name != ROUTE[-1] and steps < 10:
                view = View([{"text": "調べる", "spec": "QuestPhaseManager"}])
                buttons = offer(app, view)
                if not buttons:
                    break
                out = hook(orig_of(answer(m, kind, move_to=move)),
                           quest_data=quest, player_action=buttons[0].text)
                where_to = out.game_master_statement.move_to
                got = out.game_master_statement.turn_resolution.type
                last_step = where_to == ROUTE[-1]
                if got == "return_after_completion" and not bosses:
                    ended = True               # 最終ボスを倒した後の帰還。依頼が終わる（留まり続けない）
                    break
                if got in ("retire_from_the_quest", "call_free_action") or (
                        got == "return_after_completion" and bosses) or (
                        got == "encounter_final_boss" and not last_step):
                    break                      # 保留されずに結末が通った
                if where_to:
                    app.facility = Facility(where_to)
                steps += 1
            if not ended and (app.facility.name != ROUTE[-1] or steps != len(ROUTE)):
                stuck.append((kind, move, bosses, app.facility.name, steps))
    check("どの返答が続いても、ボタンだけで地点の数の手で最後の地点に着く（倒した後の帰還は依頼が終わる）",
          not stuck, stuck[:5])

    # 保留の回は、ゲームの選択肢の代わりが1つ在る（ボタンの写しの元になる）
    quest = Quest()
    state["app"] = App(quest, "二の間")
    out = hook(orig_of(answer(m, "encounter_final_boss")), quest_data=quest, player_action="調べる")
    check("保留の回の選択肢は空でない", len(out.game_master_statement.turn_resolution.next_choices) == 1)

    i18n.context = lambda: i18n.Language("ja", "en", "en", "en")
    state["app"] = app = App(quest, "二の間")
    english = offer(app, View([base]))[0].text
    check("英語の世界ではボタンが英語", english == "Go on to the next location", english)
    mod.SHOW_PLACE = True
    try:
        named = offer(app, View([base]))[0].text
    finally:
        mod.SHOW_PLACE = False
    check("英語の世界で名前つきのボタン", named == "Go on to the next location (三の間)", named)
    out = hook(orig_of(answer(m, "take_a_rest")), quest_data=quest, player_action=english)
    check("英語のボタンの文でも押したと数える", shape(out) == ("take_a_rest", "三の間"), shape(out))

    # ---- 選択肢の指示: 送り口に、ゲームの形の messages を流す（GAME.md §2.9 の文面）
    print("prompts:")
    i18n.context = lambda: i18n.Language("ja", "ja", "ja", "ja")
    SEND = ctx.hooks["scripts.llm.llm_manager:send_request"]
    EN_SEND = ctx.hooks["scripts.llm.english.llm_manager:send_request"]
    ZH_SEND = ctx.hooks["scripts.llm.traditional_chinese.llm_manager:send_request"]
    REFEREE_JA = ("【強制事項】\n- battleとfield_eventは同時に実行できない。\n【情報】\n- 現在地: '二の間'\n\n"
                  "【プレイヤーのパーティ】\n- 主人公:")
    REFEREE_EN = "[Information]\n- Current location: '二の間'\n\n[Player's Party]\n- Hero:"
    BATTLE_JA = ("2. 戦闘後の様子を描写する。\n3. これからプレイヤーがクエストの続行としてとりうる1-2つの行動の選択肢を"
                 "それぞれ数文字で設定する(例: 先へ進む)。\n\n【戦闘ログ】")
    BATTLE_EN = ("2. Describe the aftermath.\n3. Set 1\u20132 options, each only a few words long, for actions the "
                 "player could take from here to continue the quest.\n\n[Battle Log]")
    EVALUATE_JA = ("  - event_endの場合: 結末までのナレーションを生成し、イベント結果として発生する実際の処理を確定させ、"
                   "次の行動として1から2個、数文字の選択肢(先へ進むなど)を生成する。n    - damage: プレイヤーのHPを減少させる。\n"
                   "  - event_continuedの場合: その行動が終了した時点までのナレーションを生成し、"
                   "イベント内での次の行動として1から2個、数文字の選択肢を生成する。")
    EVALUATE_EN = ("  - In the case of event_end: Generate narration leading up to the conclusion, fix the actual "
                   "processing that occurs as the outcome of the event, and generate 1\u20132 next options, each only "
                   "a few words long (such as 'move on').n    - damage: Reduce the player's HP.\n"
                   "  - In the case of event_continued: Generate narration up to the point where that action ends, "
                   "and within the event, generate 1\u20132 next options, each only a few words long.")
    RESOLVE_JA = ("  - event_summary: 要約を記述。\n  - choices: 本イベントの終了後、現在のクエスト下でプレイヤーがとりうる"
                  "1-2つの行動の選択肢をそれぞれ数文字で設定。ただし全ての選択肢はクエスト構造に定義済みのいずれかの移動や行動を示すものとする。\n"
                  "  - effects: 効果。")
    RESOLVE_EN = ("  - event_summary: Write a prose summary of \u3010Log Within This Event\u3011 and the outcome. "
                  "Describe concretely and objectively what kind of situation occurred, who did what, and how it ended.\n"
                  "  - choices: After this event ends, set 1\u20132 options, each only a few words long, representing "
                  "actions the player could take under the current quest. All options must indicate some movement or "
                  "action already defined in the quest structure.\n  - effects: Effects.")
    # 出来事が続く回の形（結末の選択肢の行が無い）
    RESOLVE_CONTINUED_EN = ("  - event_summary: Write a prose summary of \u3010Log Within This Event\u3011 and the outcome. "
                            "Describe concretely and objectively what kind of situation occurred, who did what, and how it ended.\n"
                            "  - choices: Write 1\u20132 options, each only a few words long, for actions the player could take next.")

    def request(manager, text, send=None):
        sent = []
        message = [{"role": "system", "content": "あなたはTRPGの内部システムである。"},
                   {"role": "user", "content": text}]
        (send or SEND)(lambda name, msgs, structure, *a, **k: sent.append(msgs), manager, message, dict)
        return sent[-1][-1]["content"], message[-1]["content"]

    state["app"] = App(quest, "二の間")
    before = len(log_lines(ctx))
    out, kept = request(mod.REFEREE_MANAGER, REFEREE_JA)
    check("審判: 現在地の次の行に順路と次の地点",
          "- 現在地: '二の間'\n- 地点の順路: '一の間' → '二の間' → '三の間' → '奥の間'。" in out
          and "移動先は'三の間'。\n- 選択肢(next_choices など)にはその場でできる行動だけを書く。" in out, out)
    check("審判: 足した後ろはゲームの文のまま", out.endswith("\n\n【プレイヤーのパーティ】\n- 主人公:")
          and out.startswith("【強制事項】\n- battleとfield_eventは同時に実行できない。\n【情報】\n"), out)
    check("ゲームの messages は書き換えない", kept == REFEREE_JA)
    out, _ = request(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA)
    check("戦闘の後: 3 の行を替える・前後はそのまま",
          out.startswith("2. 戦闘後の様子を描写する。\n3. これからプレイヤーがその場でとりうる") and "(例: 先へ進む)" not in out
          and "移動や前進を表す選択肢は書かない" in out and out.endswith("。\n\n【戦闘ログ】"), out)
    out, _ = request(mod.EVENT_EVALUATE_MANAGER, EVALUATE_JA)
    check("出来事の判定: 結末の選択肢の文だけを替える",
          "(先へ進むなど)" not in out and "その場でできる行動の数文字の選択肢(周囲を調べるなど)" in out
          and "n    - damage: プレイヤーのHPを減少させる。\n" in out
          and out.endswith("イベント内での次の行動として1から2個、数文字の選択肢を生成する。")
          and out.startswith("  - event_endの場合: 結末までのナレーションを生成し、"), out)
    out, _ = request(mod.EVENT_RESOLVE_MANAGER, RESOLVE_JA)
    check("出来事の結末: choices の行を替える・前後はそのまま",
          out.startswith("  - event_summary: 要約を記述。\n  - choices: 本イベントの終了後、プレイヤーがその場でとりうる")
          and "定義済みのいずれかの移動" not in out and out.endswith("\n  - effects: 効果。"), out)
    check("替えた回はログに1行ずつ",
          [line.split("replaced: ")[1].split(" |")[0] for line in log_lines(ctx)[before:]
           if "choices instruction replaced" in line]
          == ["{} (ja)".format(name) for name in (mod.REFEREE_MANAGER, mod.BATTLE_SUMMARY_MANAGER,
                                                   mod.EVENT_EVALUATE_MANAGER, mod.EVENT_RESOLVE_MANAGER)]
          and len(mod.CHOICE_MANAGERS) == 5,
          log_lines(ctx)[before:])
    START_JA = ("【指示2】\nクエストの開始導入文を50文字程度で記述しろ。\n"
                "また、それに対してプレイヤーがとりうる1-2つの行動の選択肢をそれぞれ数文字で設定しろ。\n\n【クエストの構造】")
    START_EN = ("Write the opening.\nAlso, provide 1\u20132 possible actions the player could take in response, "
                "each written in 5 words.\n\n[Quest Structure]")
    state["app"] = App(quest, "迷宮 - 入口", facility_type="dungeon_entrance")
    out, _ = request(mod.START_MANAGER, START_JA)
    check("依頼の開始: 選択肢の行を替える・前後はそのまま",
          out.startswith("【指示2】\nクエストの開始導入文を50文字程度で記述しろ。\nまた、それに対してプレイヤーがその場でとりうる")
          and "移動や前進を表す選択肢は書かない" in out and out.endswith("。\n\n【クエストの構造】"), out)
    out, _ = request(mod.START_MANAGER, START_EN, send=EN_SEND)
    check("英語: 依頼の開始",
          out.startswith("Write the opening.\nAlso, set 1\u20132 options, each only a few words long,")
          and "each written in 5 words" not in out and out.endswith(".\n\n[Quest Structure]"), out)
    state["app"] = App(quest, "二の間")
    out, _ = request("conversation_facilitator", BATTLE_JA)
    check("ほかの頼みは触らない", out == BATTLE_JA)

    # ---- 進む選択肢の文: 返答の型に足した欄を AI に書かせ、進むボタンに出す
    def ask(manager, text, send=None, structure=Structure, **answered):
        """(送られた型, 送られた本文)。AI は `answered` を欄に書いて返す。"""
        seen = []

        def sender(name, msgs, structure, *a, **k):
            seen.append((structure, msgs[-1]["content"]))
            values = {"narration": "語り", "choices": ["調べる"]}
            values.update(answered)
            return structure(**{key: values[key] for key in structure.model_fields if key in values})
        message = [{"role": "system", "content": "あなたはTRPGの内部システムである。"},
                   {"role": "user", "content": text}]
        (send or SEND)(sender, manager, message, structure)
        return seen[-1]

    FIELD = mod.LABEL_FIELD
    view = View([dict(base)])
    had, sys.modules["pydantic"] = sys.modules.get("pydantic"), PYDANTIC
    try:
        state["app"] = app = App(quest, "二の間")
        for manager, text in ((mod.REFEREE_MANAGER, REFEREE_JA), (mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA),
                              (mod.EVENT_EVALUATE_MANAGER, EVALUATE_JA), (mod.EVENT_RESOLVE_MANAGER, RESOLVE_JA),
                              (mod.START_MANAGER, START_JA)):
            sent, body = ask(manager, text, next_location_choice="穴の奥へ" + manager)
            check("欄を足し、説明を型とプロンプトの両方に置き、文をボタンに出す: " + manager,
                  FIELD in sent.model_fields and issubclass(sent, Structure)
                  and sent.specs[FIELD][1].annotation == mod.LABEL_RULE and body.count(mod.LABEL_RULE) == 1
                  and offer(app, view)[0].text == "穴の奥へ" + manager, (body, offer(app, view)[0].text))
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice=" 穴の奥へ\n進む ")
        made = offer(app, view)[0]
        check("改行と前後の空白は1つの空白にまとめる", made.text == "穴の奥へ 進む", made.text)
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="穴の奥へ進む")
        made = offer(app, view)[0]
        check("目印つきで、いちばん上に、ゲームの選択肢の写しとして出す",
              made.text == "穴の奥へ進む" and made.marks == {mod.MARK: True} and made.place == mod.choices.FIRST
              and made.base is view.buttons[0], made.text)
        mod.SHOW_PLACE = True
        try:
            check("設定を入れると、AI の文の後ろに地点の名前",
                  offer(app, view)[0].text == "穴の奥へ進む（三の間）", offer(app, view)[0].text)
        finally:
            mod.SHOW_PLACE = False

        pressed = {"text": "穴の奥へ進む", "spec": "QuestPhaseManager", mod.MARK: True}
        saw(app, pressed, 0)
        out = hook(orig_of(answer(m, "take_a_rest")), quest_data=quest, player_action="穴の奥へ進む")
        check("押した回は、文によらず順路の次へ", shape(out) == ("take_a_rest", "三の間"), shape(out))
        saw(app, pressed, 0)
        out = hook(orig_of(answer(m, "retire_from_the_quest")), quest_data=quest, player_action="穴の奥へ進む")
        check("押した回の撤退は替えて次へ", shape(out) == ("nothing_happens", "三の間"), shape(out))
        check("保留した回の後は固定の文に戻す", offer(app, view)[0].text == mod.ADVANCE_PLAIN, offer(app, view)[0].text)
        rest = answer(m, "take_a_rest")
        saw(app, {"text": "穴の奥へ進む", "spec": "QuestPhaseManager"}, 0)
        check("同じ文でも、目印の無い選択肢は押した回と数えない",
              hook(orig_of(rest), quest_data=quest, player_action="穴の奥へ進む") is rest)
        saw(app, pressed, 0)
        check("目印の覚えも、違う入力の回には効かない",
              hook(orig_of(rest), quest_data=quest, player_action="休む") is rest
              and hook(orig_of(rest), quest_data=quest, player_action="穴の奥へ進む") is rest)

        def asking(*args, **kwargs):
            bodies.append(ask(mod.REFEREE_MANAGER, REFEREE_JA, next_location_choice="闇の先へ向かう")[1])
            return rest
        bodies = []
        note = mod.PRESSED_NOTE.format(next="三の間")
        saw(app, pressed, 0)
        out = hook(asking, quest_data=quest, player_action="穴の奥へ進む")
        check("押した回は、移動であることを審判に伝える", bodies[-1].count(note) == 1, bodies[-1])
        check("審判が書いた文は次の画面のボタンに出る", offer(app, view)[0].text == "闇の先へ向かう")
        hook(asking, quest_data=quest, player_action="休む")
        check("押していない回は伝えない", note not in bodies[-1], bodies[-1])
        hook(asking, quest_data=quest, player_action="次の地点へ進む GMコール")
        check("GM コールの回は伝えない", note not in bodies[-1], bodies[-1])

        buttons = quest_buttons("周囲を調べる", "闇の先へ向かう", "壁の奥へ進む")
        tidy(app, buttons)
        made = offer(app, View(buttons))[0]
        check("欄と同じ文の選択肢は進むボタンに置き換え、違う文は残す",
              [b["text"] for b in buttons] == ["闇の先へ向かう", "周囲を調べる", "壁の奥へ進む"]
              and made.replace is True and made.text == "闇の先へ向かう", (buttons, made.text))
        buttons = quest_buttons("周囲を調べる", "先へ進む")
        tidy(app, buttons)
        made = offer(app, View(buttons))[0]
        check("ただ進むだけの選択肢は、欄の文のボタンに置き換える",
              made.replace is True and made.text == "闇の先へ向かう", made.text)

        other = App(Quest(), "二の間")
        check("別の依頼（読み直した後の依頼も）では固定の文", offer(other, view)[0].text == mod.ADVANCE_PLAIN)
        for name, value in (("空", ""), ("空白だけ", " \n"), ("地点の名前入り", "奥の間へ進む"),
                            ("次の地点の名前入り", "三の間へ")):
            ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="前の文")
            ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice=value)
            check("欄が{}なら固定の文（前の文も使わない）".format(name), offer(app, view)[0].text == mod.ADVANCE_PLAIN,
                  offer(app, view)[0].text)
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="前の文")
        ask(mod.REFEREE_MANAGER, REFEREE_JA)
        check("欄を書かない返答も通り、固定の文になる（前の文も使わない）",
              offer(app, view)[0].text == mod.ADVANCE_PLAIN, offer(app, view)[0].text)
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="前の文")
        sent, _body = ask(mod.EVENT_RESOLVE_MANAGER, "別の文面")
        check("指示を替えていない回は欄を足さず、前の場面の文も出さない",
              sent is Structure and offer(app, view)[0].text == mod.ADVANCE_PLAIN, offer(app, view)[0].text)
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="前の文")
        extend, mod.llm.extend_structure = mod.llm.extend_structure, lambda *a, **k: None
        try:
            sent, _body = ask(mod.REFEREE_MANAGER, REFEREE_JA)
        finally:
            mod.llm.extend_structure = extend
        check("型を広げられない回も、前の場面の文を出さない",
              sent is Structure and offer(app, view)[0].text == mod.ADVANCE_PLAIN, offer(app, view)[0].text)
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="前の文")
        try:
            SEND(lambda *a, **k: 1 / 0, mod.REFEREE_MANAGER,
                 [{"role": "system", "content": "s"}, {"role": "user", "content": REFEREE_JA}], Structure)
        except ZeroDivisionError:
            pass
        check("生成が失敗した回も、前の場面の文を出さない", offer(app, view)[0].text == mod.ADVANCE_PLAIN,
              offer(app, view)[0].text)
        ask("conversation_facilitator", BATTLE_JA)
        ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA, next_location_choice="今の文")
        ask("conversation_facilitator", BATTLE_JA)
        check("選択肢を書かせない生成では、控えた文を捨てない", offer(app, view)[0].text == "今の文")
        state["app"] = App(quest, "奥の間")
        sent, _body = ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA)
        check("最後の地点では欄を足さない", sent is Structure)
        state["app"] = app
        sent, body = ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_EN, send=EN_SEND, next_location_choice="Go deeper")
        check("英語: 欄の説明も英語", "In next_location_choice, write one option" in body
              and sent.specs[FIELD][1].annotation in body, body)
    finally:
        if had is None:
            sys.modules.pop("pydantic", None)
        else:
            sys.modules["pydantic"] = had
    sent, _body = ask(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA)
    check("pydantic が無ければ型は替えない", sent is Structure)

    # 英語の表示: 言語別の送り口。足す文は英語
    out, _ = request(mod.REFEREE_MANAGER, REFEREE_EN, send=EN_SEND)
    check("英語: 審判に順路と次の地点",
          "- Current location: '二の間'\n- Route of locations: '一の間' → '二の間' → '三の間' → '奥の間'." in out
          and "the destination is '三の間'.\n- In options (next_choices and the like)" in out
          and out.endswith("\n\n[Player's Party]\n- Hero:"), out)
    out, _ = request(mod.BATTLE_SUMMARY_MANAGER, BATTLE_EN, send=EN_SEND)
    check("英語: 戦闘の後",
          "\n3. Set 1\u20132 options, each only a few words long, for actions the player could take on the spot" in out
          and "to continue the quest" not in out and "Do not write options that mean moving" in out
          and out.endswith(".\n\n[Battle Log]"), out)
    out, _ = request(mod.EVENT_EVALUATE_MANAGER, EVALUATE_EN, send=EN_SEND)
    check("英語: 出来事の判定", "(such as 'move on')." not in out and "(such as 'look around')." in out
          and ".n    - damage: Reduce the player's HP.\n" in out
          and out.endswith("generate 1\u20132 next options, each only a few words long."), out)
    out, _ = request(mod.EVENT_RESOLVE_MANAGER, RESOLVE_EN, send=EN_SEND)
    check("英語: 出来事の結末",
          "\n  - choices: After this event ends, set 1\u20132 options, each only a few words long, for actions the "
          "player could take on the spot." in out and "already defined in the quest structure" not in out
          and out.startswith("  - event_summary: Write a prose summary") and out.endswith("\n  - effects: Effects."), out)
    out, _ = request(mod.EVENT_RESOLVE_MANAGER, RESOLVE_CONTINUED_EN, send=EN_SEND)
    check("英語: 結末の選択肢の行が無い回は、要約の行も触らない", out == RESOLVE_CONTINUED_EN, out)
    out, _ = request(mod.BATTLE_SUMMARY_MANAGER, "3. 設定接下來玩家可作為繼續任務所採取的1-2個行動選項，各以數個字表示。", send=ZH_SEND)
    check("訳の表に無い言語のプロンプトは触らない", out.startswith("3. 設定接下來"), out)

    # 働かない場面: 最後の地点・依頼の外・順路の無い依頼
    state["app"] = App(quest, "奥の間")
    last_ja = REFEREE_JA.replace("二の間", "奥の間")
    out, _ = request(mod.REFEREE_MANAGER, last_ja)
    check("最後の地点: 審判に、順路の最後で最終ボスが居ることだけを伝える",
          out == last_ja.replace("- 現在地: '奥の間'\n", "- 現在地: '奥の間'\n- '奥の間'は順路の最後の地点で、その先の地点は無い。"
                                 "ラスボス'主'が居るのは'奥の間'である。\n"), out)
    last_en = REFEREE_EN.replace("二の間", "奥の間")
    out, _ = request(mod.REFEREE_MANAGER, last_en, send=EN_SEND)
    check("英語: 最後の地点", "- Current location: '奥の間'\n- '奥の間' is the last location on the route; "
          "there is no location beyond it. The final boss '主' is at '奥の間'.\n\n" in out, out)
    for here, wants in (("三の間", True), ("二の間", False)):
        state["app"] = App(quest, here)
        heard = []

        def judge(*args, **kwargs):
            heard.append(request(mod.REFEREE_MANAGER, REFEREE_JA.replace("二の間", here))[0])
            return answer(m, "take_a_rest")

        saw(state["app"], {"text": "進む", "spec": "QuestPhaseManager", mod.MARK: True}, 0)
        hook(judge, quest_data=quest, player_action="進む")
        check("進むボタンで{}: 最後の地点の行を{}".format("最後の地点へ移る回" if wants else "途中の地点へ移る回",
                                                "足す" if wants else "足さない"),
              ("への移動である。\n- '奥の間'は順路の最後の地点で" in heard[0]) is wants
              and ("順路の最後の地点" in heard[0]) is wants and "への移動である。" in heard[0], heard)
    for name, value in (("remaining_normal_battle_count", 1), ("remaining_normal_battle_count", None),
                        ("remaining_miniboss_list", ["番人"])):
        busy = Quest()
        setattr(busy, name, value)
        state["app"] = App(busy, "奥の間")
        check("ほかの戦闘が残っている間・残りを読めない間は伝えない: {}={}".format(name, value),
              request(mod.REFEREE_MANAGER, last_ja)[0] == last_ja)
    state["app"] = App(Quest(bosses=()), "奥の間")
    check("最終ボスを倒した後は伝えない", request(mod.REFEREE_MANAGER, last_ja)[0] == last_ja)
    state["app"] = App(quest, "奥の間")
    check("最後の地点でも、審判のほかはゲームの文のまま",
          all(request(name, text)[0] == text for name, text in (
              (mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA),
              (mod.EVENT_EVALUATE_MANAGER, EVALUATE_JA), (mod.EVENT_RESOLVE_MANAGER, RESOLVE_JA))))
    state["app"] = App(None, "二の間")
    check("依頼の外では触らない", request(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA)[0] == BATTLE_JA)
    state["app"] = None
    check("app が読めなければ触らない", request(mod.BATTLE_SUMMARY_MANAGER, BATTLE_JA)[0] == BATTLE_JA)
    state["app"] = App(quest, "迷宮 - 入口", facility_type="dungeon_entrance")
    out, _ = request(mod.REFEREE_MANAGER, REFEREE_JA)
    check("入口では次の地点は順路の1つ目", "移動先は'一の間'。" in out, out)
    state["app"] = App(quest, "二の間")
    before = len(log_lines(ctx))
    check("目印の無い文面は触らず、出来事の判定は WARN を1回",
          request(mod.EVENT_EVALUATE_MANAGER, "別の文面")[0] == "別の文面"
          and request(mod.EVENT_EVALUATE_MANAGER, "別の文面")[0] == "別の文面"
          and len([line for line in log_lines(ctx)[before:] if "WARN" in line]) == 1, log_lines(ctx)[before:])
finally:
    (i18n.context, mod.ui.find_app, mod.ui.current_area, mod.ui.current_facility,
     mod.choices.provide, mod.battles.on, mod.ui.spec_cls_name) = real

print("lang / order:")
with io.open(os.path.join(FOLDER, "lang", "en.json"), encoding="utf-8") as fh:
    table = json.load(fh)
for text in (mod.LABEL_WITH_PLACE, mod.ADVANCE_PLAIN, mod.HOLD_NARRATION, mod.MOVE_NARRATION, mod.LOOK_AROUND):
    check("訳の表に在る: " + text, text in table and table[text].strip())
for text in (mod.START_CHOICES_RULE, mod.EVENT_END_CHOICES, mod.BATTLE_CHOICES_RULE, mod.EVENT_END_CHOICES_RULE, mod.EVENT_CHOICES_RULE,
             mod.ROUTE_NOTE, mod.REFEREE_CHOICES_RULE, mod.LABEL_RULE, mod.PRESSED_NOTE, mod.LAST_NOTE):
    key = i18n.context_key(text, "prompt")
    check("プロンプトの訳が表に在る: " + text[:24], key in table and table[key].strip())
check("順路の行の埋め所は英語でも同じ",
      all(mark in table[i18n.context_key(mod.ROUTE_NOTE, "prompt")] for mark in ("{route}", "{next}")))
check("最後の地点の行の埋め所は英語でも同じ",
      all(mark in table[i18n.context_key(mod.LAST_NOTE, "prompt")] for mark in ("{place}", "{bosses}")))
check("地点の名前を付ける形の埋め所は英語でも同じ",
      all(mark in table[mod.LABEL_WITH_PLACE] for mark in ("{label}", "{place}")))
setting = MANIFEST.get("settings", {}).get("SHOW_PLACE", {})
check("設定の既定はコードの定数と同じで、名前を出さない",
      setting.get("type") == "bool" and setting.get("default") is False and mod.SHOW_PLACE is False, setting)
check("`412_` より先に適用する", "412_miniboss_before_boss" in MANIFEST.get("before", []))
with io.open(os.path.join(MODS_DIR, "load_order.json"), encoding="utf-8") as fh:
    order = json.load(fh)
order = order if isinstance(order, list) else order.get("mods", order.get("order", []))
names = [entry if isinstance(entry, str) else entry.get("name") for entry in order]
check("読み込み順でも `412_` の前",
      FOLDER_NAME in names and names.index(FOLDER_NAME) < names.index("412_miniboss_before_boss"), names[-12:])

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OK")
