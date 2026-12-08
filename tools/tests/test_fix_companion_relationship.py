# -*- coding: utf-8 -*-
"""宿で交流した好感度50以上の同行者を仲間にする（`150_fix_companion_relationship`）をゲーム抜きで通す。

    python tools/tests/test_fix_companion_relationship.py

ゲームは交流の締めで好感度が50を跨いだときだけ関係の印に `仲間` を足す（GAME.md §2.25.2）。
交流の締めが終わった後に、交流した相手のうち同行者で好感度50以上、印に `仲間` の無い人物へ足す。

  足す       … 同行者・50以上・印に無い。実行時の人物とセーブの素データに足し、世界の骨格には書かない。一言を出して保存し直す
  境目       … 50 ちょうどは足す。49 は足さない
  ゲーム済み … 締めの中でゲームが足した人物には、一言も保存も重ねない
  外す       … `初対面` が残っていれば外す
  足さない   … 同行者でない・死んでいる・印のリストが無い
  訳         … 一言はゲームの訳の表（`scripts.languages.tr`）に通す。引けなければ日本語のまま
  引数       … `npc_id_list` は位置でも名前でも読む。id が数でも文字列にする
  読めない   … 組み立てを包めなかったマネージャは WARN を出すだけで、締めの結果はそのまま返す
"""
import copy
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import gates  # noqa: E402

MOD_FILE = os.path.join(RUNTIME_DIR, "mods", "150_fix_companion_relationship",
                        "fix_companion_relationship.py")
INIT = "__main__:VacationSocializeResolveManager.__init__"
EXECUTE = "__main__:VacationSocializeResolveManager.execute"

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  {!r}".format(detail)))
    if not cond:
        failures.append(name)


class FakeCtx(object):
    def __init__(self):
        self.hooks = {}
        self.errors = []
        self.lines = []
        self.mod_dir = os.path.dirname(MOD_FILE)
        self.mod_name = os.path.basename(self.mod_dir)

    def logger(self, _name, **_options):
        return self.lines.append

    def log(self, _text, level="INFO"):
        pass

    def log_exc(self, text):
        self.errors.append(text)

    def superseded(self):
        return False

    def wrap(self, target, **_options):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate


def row(affinity, labels):
    return {"affinity": affinity, "affinity_text": ["多少の好意がある"], "relationship": labels,
            "conversation_count": 3}


class Person(object):
    def __init__(self, name, affinity, labels, dead=False):
        self.name = name
        self.relationship = {"player": row(affinity, list(labels))}
        self.config = {"is_dead": dead}


class FakeApp(object):
    def __init__(self, people, party, raw_only=()):
        """`people` は `{id: Person}`。`raw_only` の id は実行時の名簿に載せず、素データにだけ置く。"""
        self.world = types.SimpleNamespace(characters={i: p for i, p in people.items() if i not in raw_only})
        npcs_raw = {i: {"name": p.name, "id": i, "ability_scores": {"strength": 10},
                        "relationship": copy.deepcopy(p.relationship)}
                    for i, p in people.items()}
        self.save_data_dict = {"npcs": npcs_raw}
        self.world_dict = {"npcs": copy.deepcopy(npcs_raw)}
        self.party = {"player": None}
        self.party.update({i: None for i in party})
        self.texts = []
        self.saves = 0

    def add_text(self, text):
        self.texts.append(text)

    def save_game(self):
        self.saves += 1


def setup():
    """MOD を当て、包みを通る交流の締めのマネージャのクラスを返す。"""
    spec = importlib.util.spec_from_file_location("fix_companion_relationship", MOD_FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    gates.reset_all()
    ctx = FakeCtx()
    mod.apply(ctx)

    class Resolve(object):
        def __init__(self, app, months, quality, life_overview_narration, event_choice_text,
                     event_scene_depiction, location_name, npc_id_list, game_adds=()):
            self.app = app
            self.game_adds = game_adds

        def execute(self, choice_text):
            # ゲームの締め: 跨いだ人物にだけ印を足し、一言を出す
            for npc_id in self.game_adds:
                person = self.app.world.characters[npc_id]
                person.relationship["player"]["relationship"].append("仲間")
                self.app.add_text("{}はいまや仲間と呼べる。".format(person.name))
            return "resolved"

    init_hook, exec_hook = ctx.hooks[INIT], ctx.hooks[EXECUTE]
    orig_init, orig_exec = Resolve.__init__, Resolve.execute
    Resolve.__init__ = lambda self, *a, **k: init_hook(orig_init, self, *a, **k)
    Resolve.execute = lambda self, *a, **k: exec_hook(orig_exec, self, *a, **k)
    return mod, ctx, Resolve


def socialize(Resolve, app, ids, by_name=False, game_adds=()):
    head = (app, 1, "luxury_suite", "一週間を過ごした。", "他者と交流", ["introduction: …"], "宿")
    if by_name:
        manager = Resolve(*head, npc_id_list=ids, game_adds=game_adds)
    else:
        manager = Resolve(*head, ids, game_adds=game_adds)
    return manager.execute("答え")


def labels(app, npc_id, where="runtime"):
    if where == "runtime":
        return app.world.characters[npc_id].relationship["player"]["relationship"]
    store = app.save_data_dict if where == "save" else app.world_dict
    return store["npcs"][npc_id]["relationship"]["player"]["relationship"]


print("[足す] 同行者・好感度64・印に仲間が無い")
mod, ctx, Resolve = setup()
app = FakeApp({"31": Person("甲", 64, ["同行中"])}, ["31"])
result = socialize(Resolve, app, ["31"])
check("締めの戻り値はそのまま", result == "resolved", result)
check("実行時の人物に足す", labels(app, "31") == ["同行中", "仲間"], labels(app, "31"))
check("セーブの素データにも足す", labels(app, "31", "save") == ["同行中", "仲間"], labels(app, "31", "save"))
check("世界の骨格には書かない", labels(app, "31", "world") == ["同行中"], labels(app, "31", "world"))
check("ゲームと同じ一言", app.texts == ["甲はいまや仲間と呼べる。"], app.texts)
check("保存し直す", app.saves == 1, app.saves)
check("例外なし", not ctx.errors, ctx.errors)

print("[境目] 50 は足す、49 は足さない")
mod, ctx, Resolve = setup()
app = FakeApp({"1": Person("乙", 50, ["同行中"]), "2": Person("丙", 49, ["同行中"])}, ["1", "2"])
socialize(Resolve, app, ["1", "2"])
check("50 は仲間", labels(app, "1") == ["同行中", "仲間"], labels(app, "1"))
check("49 はそのまま", labels(app, "2") == ["同行中"], labels(app, "2"))
check("一言は1人分", app.texts == ["乙はいまや仲間と呼べる。"], app.texts)
check("保存は1回", app.saves == 1, app.saves)
check("49 の理由をログに出す", any("未満" in line for line in ctx.lines), ctx.lines)

print("[ゲーム済み] 締めの中でゲームが跨いで足した")
mod, ctx, Resolve = setup()
app = FakeApp({"31": Person("甲", 52, ["同行中"])}, ["31"])
socialize(Resolve, app, ["31"], game_adds=["31"])
check("印は1つだけ", labels(app, "31") == ["同行中", "仲間"], labels(app, "31"))
check("一言はゲームの1回だけ", app.texts == ["甲はいまや仲間と呼べる。"], app.texts)
check("保存し直さない", app.saves == 0, app.saves)

print("[外す] 初対面が残っている同行者")
mod, ctx, Resolve = setup()
app = FakeApp({"5": Person("丁", 70, ["初対面", "同行中"])}, ["5"])
socialize(Resolve, app, ["5"])
check("初対面を外して仲間を足す", labels(app, "5") == ["同行中", "仲間"], labels(app, "5"))

print("[足さない] 同行者でない・死んでいる・印のリストが無い")
mod, ctx, Resolve = setup()
broken = Person("己", 90, [])
broken.relationship["player"]["relationship"] = None
app = FakeApp({"7": Person("戊", 80, ["初対面"]), "8": Person("庚", 80, ["同行中"], dead=True), "9": broken},
              ["8", "9"])
app.save_data_dict["npcs"]["9"]["relationship"]["player"]["relationship"] = None
socialize(Resolve, app, ["7", "8", "9"])
check("同行者でない相手はそのまま", labels(app, "7") == ["初対面"], labels(app, "7"))
check("死んだ同行者はそのまま", labels(app, "8") == ["同行中"], labels(app, "8"))
check("リストが無ければ作らない", labels(app, "9") is None, labels(app, "9"))
check("一言も保存も無い", app.texts == [] and app.saves == 0, (app.texts, app.saves))
check("リストが無いことを WARN で出す", any("WARN" in line and "己" in line for line in ctx.lines), ctx.lines)

print("[名簿に居ない] 実行時の名簿に居ない同行者は素データに足す")
mod, ctx, Resolve = setup()
app = FakeApp({"4": Person("辛", 60, ["同行中"])}, ["4"], raw_only=["4"])
socialize(Resolve, app, ["4"])
check("素データに足す", labels(app, "4", "save") == ["同行中", "仲間"], labels(app, "4", "save"))
check("骨格には書かない", labels(app, "4", "world") == ["同行中"], labels(app, "4", "world"))

print("[訳] ゲームの訳の表に通す")
mod, ctx, Resolve = setup()
saved_module = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = types.SimpleNamespace(
    tr=lambda text: text.replace("はいまや仲間と呼べる。", " can now truly be called a companion."))
try:
    app = FakeApp({"31": Person("Ko", 70, ["同行中"])}, ["31"])
    socialize(Resolve, app, ["31"])
    check("訳した一言", app.texts == ["Ko can now truly be called a companion."], app.texts)
    sys.modules["scripts.languages"] = types.SimpleNamespace(tr=lambda text: 1 / 0)
    check("訳が投げたら日本語のまま", mod.translate("甲はいまや仲間と呼べる。") == "甲はいまや仲間と呼べる。")
finally:
    if saved_module is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved_module
check("表が無ければ日本語のまま", mod.translate("甲はいまや仲間と呼べる。") == "甲はいまや仲間と呼べる。")

print("[英語の世界] 印は英語で読み書きする")
EN_WORDS = {"仲間": "Companion", "初対面": "Stranger"}


def en_tr(text):
    if text in EN_WORDS:
        return EN_WORDS[text]
    return text.replace("はいまや仲間と呼べる。", " can now truly be called a companion.")


saved_module = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = types.SimpleNamespace(
    language="en", tr=en_tr,
    translate_dict={key: {"ja": key, "en": value} for key, value in EN_WORDS.items()}, pattern_dict=[])
from instantale_modloader import i18n  # noqa: E402
i18n.reset()
try:
    mod, ctx, Resolve = setup()
    app = FakeApp({"31": Person("Ko", 70, ["Stranger", "同行中"]), "32": Person("Otsu", 80, ["Companion"])},
                  ["31", "32"])
    socialize(Resolve, app, ["31", "32"])
    check("英語の Stranger を外して Companion を足す", labels(app, "31") == ["同行中", "Companion"], labels(app, "31"))
    check("素データも英語", labels(app, "31", "save") == ["同行中", "Companion"], labels(app, "31", "save"))
    check("英語の Companion がもう在れば足さない", labels(app, "32") == ["Companion"], labels(app, "32"))
    check("一言は1人分（英語）", app.texts == ["Ko can now truly be called a companion."], app.texts)
    check("日本語の印も外す（どの言語の形でも）", mod.add_companion(["初対面"]) is True)
finally:
    if saved_module is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved_module
    i18n.reset()

print("[引数] npc_id_list を名前で受け、id が数")
mod, ctx, Resolve = setup()
app = FakeApp({"12": Person("壬", 75, ["同行中"])}, ["12"])
socialize(Resolve, app, [12], by_name=True)
check("名前で受けても足す", labels(app, "12") == ["同行中", "仲間"], labels(app, "12"))
check("ids_of は数を文字列に", mod.ids_of([12, "3", True, None, ""]) == ["12", "3"], mod.ids_of([12, "3", True, None, ""]))
check("ids_of は1つの値も受ける", mod.ids_of(7) == ["7"] and mod.ids_of(None) == [], mod.ids_of(7))

print("[読めない] 組み立てを包めなかったマネージャ")
mod, ctx, Resolve = setup()
app = FakeApp({"31": Person("甲", 64, ["同行中"])}, ["31"])
manager = object.__new__(Resolve)
manager.app = app
manager.game_adds = ()
result = Resolve.execute(manager, "答え")
check("締めの戻り値はそのまま", result == "resolved", result)
check("WARN を出す", any(line.startswith("WARN") for line in ctx.lines), ctx.lines)
check("何も足さない", labels(app, "31") == ["同行中"] and app.saves == 0, labels(app, "31"))
check("例外なし", not ctx.errors, ctx.errors)

print()
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    sys.exit(1)
print("all passed")
