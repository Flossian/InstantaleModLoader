# -*- coding: utf-8 -*-
"""412_miniboss_before_boss をゲーム抜きで通す。

    python tools/tests/test_miniboss_before_boss.py

確認するもの:

  替える     … 邂逅（encounter_final_boss）・最終ボスを含む戦闘を、残りの中ボス1体との戦闘にする。
               地の文は決まりの一文、仲間の発言は空、移動先はそのまま。元の返答は書き換えない
  替えない   … 最終ボスへ進まない返答・中ボスが残っていない・戦闘に中ボスが既に居る
  複数       … 中ボスが複数なら1ターンに1体ずつ、一覧の順に出す
  繰り返さない … 一度替えた中ボスが一覧に残っていても2度目は替えない。依頼の実体が替われば覚えを捨てる
  型         … その回の型が中ボスを弾く・戦闘の型が無い・写しを作れないときは、返答をそのまま返す
  形         … 返答が pydantic v2 風・v1 風・素の辞書のどれでも同じ答え。依頼が辞書でも読める
  包み       … 対象の名前・引数は素通し（位置でもキーワードでも）・返答が None なら触らない
  言語       … 地の文は世界の言語で出す。訳の表に原文が在る
"""
import importlib.util
import io
import json
import os
import sys
import typing

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test",
                                        "miniboss_before_boss"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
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
        entry = json.load(fh)["entry"]
    return folder, os.path.join(folder, entry)


FOLDER, ENTRY = find_mod("_miniboss_before_boss")
spec = importlib.util.spec_from_file_location("miniboss_before_boss_under_test", ENTRY)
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

    def __init__(self, **values):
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


def turn_models(enemy_names, old=False, with_battle=True):
    """その回の返答の型。敵の候補は `enemy_names` だけ（ゲームは毎ターン組み直す）。"""
    base, info, key = (OldModel, OldInfo, "__fields__") if old else (Model, Info, "model_fields")
    enemy = typing.Literal[tuple(enemy_names)]

    def make(name, **fields):
        return type(name, (base,), {key: {k: info(v) for k, v in fields.items()}})

    battle = make("Battle", type=typing.Literal["battle"], enemies=typing.List[enemy])
    final = make("EncounterFinalBoss", type=typing.Literal["encounter_final_boss"],
                 enemies=typing.List[enemy])
    event = make("FieldEvent", type=typing.Literal["field_event"], event_name=str)
    kinds = (battle, final, event) if with_battle else (final, event)
    statement = make("Statement", narration=str, move_to=str,
                     turn_resolution=typing.Union[kinds])
    result = make("Result", game_master_statement=statement, party_member_statements=list)
    return {"battle": battle, "final": final, "event": event,
            "statement": statement, "result": result}


class Quest(object):
    def __init__(self, minibosses, bosses=("主",)):
        self.remaining_miniboss_list = list(minibosses)
        self.remaining_boss_list = list(bosses)


ALL = ("雑魚", "中ボスA", "中ボスB", "主")
TALK = [{"speaker": "仲間", "statement": "あれが親玉か"}]


def answer(models, resolution, narration="主が姿を現す", move_to="奥"):
    statement = models["statement"](narration=narration, move_to=move_to,
                                    turn_resolution=resolution)
    return models["result"](game_master_statement=statement,
                            party_member_statements=list(TALK))


def final_of(models, names=("主",)):
    return models["final"](type="encounter_final_boss", enemies=list(names))


def battle_of(models, names):
    return models["battle"](type="battle", enemies=list(names))


def resolution_of(result):
    return mod.field(mod.field(result, "game_master_statement"), "turn_resolution")


def shape(result):
    r = resolution_of(result)
    return mod.field(r, "type"), mod.field(r, "enemies")


LINE = "<決まりの一文>"

# ------------------------------------------------------------------ 替える
print("replace:")
m = turn_models(ALL)
src = answer(m, final_of(m))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("邂逅を中ボス戦に替える", shape(new) == ("battle", ["中ボスA"]), shape(new))
check("替えた中ボスの名前を返す", name == "中ボスA", name)
check("戦闘はその回の戦闘の型", type(resolution_of(new)) is m["battle"], type(resolution_of(new)))
check("地の文は決まりの一文", new.game_master_statement.narration == LINE)
check("移動先はそのまま", new.game_master_statement.move_to == "奥")
check("仲間の発言は空", new.party_member_statements == [])
check("元の返答は書き換えない",
      shape(src) == ("encounter_final_boss", ["主"])
      and src.game_master_statement.narration == "主が姿を現す"
      and src.party_member_statements == TALK)
check("ログに何から何へを書く", "encounter_final_boss -> battle" in detail and "中ボスA" in detail,
      detail)

src = answer(m, battle_of(m, ["主"]))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("最終ボスとの戦闘を中ボス戦に替える", shape(new) == ("battle", ["中ボスA"]), shape(new))
check("戦闘の写しは元を書き換えない", shape(src) == ("battle", ["主"]))

src = answer(m, battle_of(m, ["雑魚", "主"]))
new, name, _ = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("雑魚と最終ボスの戦闘も替える", shape(new) == ("battle", ["中ボスA"]), shape(new))

# ------------------------------------------------------------------ 替えない
print("pass:")
src = answer(m, battle_of(m, ["雑魚"]))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("雑魚との戦闘は触らない", new is src and name is None and detail is None, detail)

src = answer(m, m["event"](type="field_event", event_name="罠"))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("出来事は触らない", new is src and name is None and detail is None, detail)

src = answer(m, final_of(m))
new, name, detail = mod.rewrite(src, Quest([]), set(), LINE)
check("中ボスが残っていなければ通す", new is src and name is None)
check("通した理由をログに書く", detail and "no miniboss remains" in detail, detail)

src = answer(m, battle_of(m, ["主", "中ボスA"]))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("戦闘に中ボスが居れば通す", new is src and "already includes" in (detail or ""), detail)

src = answer(m, battle_of(m, ["中ボスA"]))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("中ボスだけの戦闘は触らない", new is src and detail is None, detail)

new, name, detail = mod.rewrite(object(), Quest(["中ボスA"]), set(), LINE)
check("形の違う返答は触らない", name is None and detail is None)

# ------------------------------------------------------------------ 複数
print("several:")
quest = Quest(["中ボスA", "中ボスB"])
tried = set()
new, name, _ = mod.rewrite(answer(m, final_of(m)), quest, tried, LINE)
check("1体目は一覧の先頭", name == "中ボスA" and shape(new) == ("battle", ["中ボスA"]), name)
tried.add(name)
quest.remaining_miniboss_list.remove(name)      # ゲームが戦闘で一覧から抜く
new, name, _ = mod.rewrite(answer(m, final_of(m)), quest, tried, LINE)
check("次のターンは2体目", name == "中ボスB" and shape(new) == ("battle", ["中ボスB"]), name)
tried.add(name)
quest.remaining_miniboss_list.remove(name)
src = answer(m, final_of(m))
new, name, _ = mod.rewrite(src, quest, tried, LINE)
check("出し切ったら最終ボスを通す", new is src and name is None)

# ------------------------------------------------------------------ 繰り返さない
print("no repeat:")
quest = Quest(["中ボスA"])
src = answer(m, final_of(m))
new, name, detail = mod.rewrite(src, quest, {"中ボスA"}, LINE)
check("一度替えた中ボスが残っていても2度目は通す", new is src and name is None)
check("理由をログに書く", "still listed" in (detail or ""), detail)
quest = Quest(["中ボスA", "中ボスB"])
new, name, _ = mod.rewrite(answer(m, final_of(m)), quest, {"中ボスA"}, LINE)
check("まだ替えていない中ボスは出す", name == "中ボスB", name)

# ------------------------------------------------------------------ 型
print("schema:")
narrow = turn_models(("雑魚", "主"))             # 中ボスが候補に無い回
src = answer(narrow, final_of(narrow))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("型が中ボスを弾けば通す", new is src and name is None)
check("弾かれたことをログに書く", "refused" in (detail or ""), detail)

nobattle = turn_models(ALL, with_battle=False)
src = answer(nobattle, final_of(nobattle))
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("戦闘の型が無ければ通す", new is src and "no battle model" in (detail or ""), detail)


class Frozen(object):
    """写しを作れない返答。"""

    def __init__(self, statement):
        self.game_master_statement = statement
        self.party_member_statements = list(TALK)


src = Frozen(answer(m, final_of(m)).game_master_statement)
new, name, detail = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("写しを作れなければ通す", new is src and name is None and "could not be copied" in detail,
      detail)
check("通したときは元のまま", shape(src) == ("encounter_final_boss", ["主"])
      and src.party_member_statements == TALK)

# ------------------------------------------------------------------ 形
print("shapes:")
old = turn_models(ALL, old=True)
src = answer(old, final_of(old))
new, name, _ = mod.rewrite(src, Quest(["中ボスA"]), set(), LINE)
check("v1 風の型でも替える", shape(new) == ("battle", ["中ボスA"])
      and type(resolution_of(new)) is old["battle"]
      and new.game_master_statement.narration == LINE
      and new.party_member_statements == [], shape(new))

src = {"game_master_statement": {"narration": "主が姿を現す", "move_to": "奥",
                                 "turn_resolution": {"type": "encounter_final_boss",
                                                     "enemies": ["主"]}},
       "party_member_statements": list(TALK)}
new, name, _ = mod.rewrite(src, {"remaining_miniboss_list": ["中ボスA"],
                                 "remaining_boss_list": ["主"]}, set(), LINE)
check("辞書の返答と辞書の依頼でも替える",
      new["game_master_statement"]["turn_resolution"] == {"type": "battle", "enemies": ["中ボスA"]}
      and new["game_master_statement"]["narration"] == LINE
      and new["game_master_statement"]["move_to"] == "奥"
      and new["party_member_statements"] == [], new)
check("辞書の元の返答は書き換えない",
      src["game_master_statement"]["turn_resolution"]["type"] == "encounter_final_boss"
      and src["party_member_statements"] == TALK)

check("名前の並び: 文字列", mod.names_of(["a", "b"]) == ["a", "b"])
check("名前の並び: 名前を鍵にした辞書", mod.names_of({"a": {}, "b": {}}) == ["a", "b"])
check("名前の並び: name を持つ辞書", mod.names_of([{"name": "a"}, {"data": 1}]) == ["a"])
check("名前の並び: 入れ子", mod.names_of([["a"], ["b", "c"]]) == ["a", "b", "c"])
check("名前の並び: 無い・別の形", mod.names_of(None) == [] and mod.names_of("a") == []
      and mod.names_of(3) == [])
check("一覧の無い依頼は中ボス無しとして読む",
      mod.remaining_minibosses(object()) == [] and mod.remaining_bosses(object()) == [])


# ------------------------------------------------------------------ 包み
class FakeCtx:
    _mod = os.path.basename(FOLDER)
    mod_name = _mod

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.hooks = {}
        self.kw = {}
        self.logs = []

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append(msg)

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            self.kw[target] = kw
            return func
        return decorator


def log_lines(ctx):
    path = os.path.join(ctx.out_dir, mod.LOG_BASENAME)
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8") as fh:
        return [line.rstrip("\n") for line in fh if line.strip()]


print("hook:")
if os.path.isdir(OUT_DIR):
    for leftover in os.listdir(OUT_DIR):
        os.remove(os.path.join(OUT_DIR, leftover))
ctx = FakeCtx(OUT_DIR)
real_context = i18n.context
try:
    i18n.context = lambda: i18n.Language("ja", "ja", "ja", "ja")
    mod.apply(ctx)
    check("包むのは審判の関数", mod.TARGET in ctx.hooks, sorted(ctx.hooks))
    check("包みは safe で required=False",
          ctx.kw[mod.TARGET].get("safe") is True and ctx.kw[mod.TARGET].get("required") is False,
          ctx.kw.get(mod.TARGET))
    hook = ctx.hooks[mod.TARGET]

    quest = Quest(["中ボスA"])
    calls = []

    def orig(*args, **kwargs):
        calls.append((args, kwargs))
        return answer(m, final_of(m))

    out = hook(orig, quest, "log", {}, [], "", {}, {}, "奥へ")
    check("位置で来た依頼を読んで替える", shape(out) == ("battle", ["中ボスA"]), shape(out))
    check("引数は素通し", calls == [((quest, "log", {}, [], "", {}, {}, "奥へ"), {})], calls)
    check("地の文は日本語の原文", out.game_master_statement.narration == mod.NARRATION,
          out.game_master_statement.narration)
    check("ログに1行", len(log_lines(ctx)) == 1 and "-> battle" in log_lines(ctx)[0], log_lines(ctx))

    out = hook(orig, quest, "log", {}, [], "", {}, {}, "奥へ")
    check("同じ依頼で同じ中ボスは2度替えない", shape(out) == ("encounter_final_boss", ["主"]),
          shape(out))

    other = Quest(["中ボスA"])
    out = hook(orig, quest_data=other, player_action="奥へ")
    check("別の依頼ならキーワードの依頼を読んで替える", shape(out) == ("battle", ["中ボスA"]),
          shape(out))

    out = hook(lambda *a, **k: None, Quest(["中ボスA"]))
    check("返答が None なら触らない", out is None)

    before = len(log_lines(ctx))
    plain = answer(m, battle_of(m, ["雑魚"]))
    out = hook(lambda *a, **k: plain, Quest(["中ボスA"]))
    check("関わりのない返答はそのまま・ログも書かない",
          out is plain and len(log_lines(ctx)) == before)

    i18n.context = lambda: i18n.Language("en", "en", "en", "en")
    out = hook(orig, Quest(["中ボスA"]))
    english = out.game_master_statement.narration
    check("英語の世界では地の文が英語", english != mod.NARRATION and english.isascii(), english)
finally:
    i18n.context = real_context

print("lang:")
with io.open(os.path.join(FOLDER, "lang", "en.json"), encoding="utf-8") as fh:
    table = json.load(fh)
check("訳の表に地の文が在る", mod.NARRATION in table and table[mod.NARRATION].strip())

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OK")
