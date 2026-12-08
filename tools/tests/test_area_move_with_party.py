# -*- coding: utf-8 -*-
"""329_area_move_with_party をゲーム抜きで通す。

    python tools/tests/test_area_move_with_party.py

偽物の `execute` は本体の順（同行者の `relationship.player.relationship` を見る → 通れば `elapse_days`、駄目なら `area_move_rejector`）を写す。
見るのは、判定の間だけ関係の配列が `['家族']` になること・`elapse_days` と `save_game` の前に戻ること・拒否と不足でも戻ること・セーブ側の写しにも残らないこと。
"""
import copy
import importlib.util
import io
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml  # noqa: E402
from instantale_modloader import gates, ui  # noqa: E402

folder = os.path.join(MODS_DIR, [n for n in os.listdir(MODS_DIR)
                                 if n.endswith("_area_move_with_party")][0])
manifest = json.load(io.open(os.path.join(folder, "mod.json"), encoding="utf-8"))
spec = importlib.util.spec_from_file_location("area_move_with_party_under_test",
                                              os.path.join(folder, manifest["entry"]))
MOD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(MOD)


class FakeCtx:
    _mod = None
    # mod_dir を持たない偽物なので、持ち主名は MOD の予備の名前になる（本物の ctx.mod_name は apply の外で None）
    mod_name = None

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.hooks = {}
        self.errors = []

    def out_path(self, *parts):
        return os.path.join(self.out_dir, *parts)

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        pass

    def log_exc(self, msg):
        self.errors.append(msg)

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


class Character:
    def __init__(self, name, tags=None):
        self.name = name
        self.state = ""
        self.relationship = {"player": {"affinity": 0, "relationship": tags}}
        if tags is None:
            del self.relationship["player"]["relationship"]


def tags_of(character):
    return character.relationship["player"].get("relationship", "MISSING")


def make_app(*members):
    app = types.SimpleNamespace()
    app.party = ["player"] + [m for m, _ in members]
    app.world = types.SimpleNamespace(characters={m: c for m, c in members})
    app.save_data_dict = {"npcs": {m: {"relationship": copy.deepcopy(c.relationship)} for m, c in members}}
    app.player = types.SimpleNamespace(name="PC")
    return app


def run(members, gold_ok=True, family_passes=True, save_in_branch=False, errors=None, family_word="家族",
        rejector="scripts.llm.llm_manager:area_move_rejector"):
    """偽の本体。戻り値は (辿り着いたか, 判定時に見えた配列の一覧, 拒否回数, セーブ側)。

    `family_word` は本体の分岐が家族と読む語（英語の世界の形を確かめるとき `Family`）、`rejector` は拒否の一言を作る関数の名前。
    """
    ctx = FakeCtx(tempfile.mkdtemp())
    gates.reset_all()   # 窓口の包みは1つの世代に1枚。偽の ctx を作り直すたびに忘れさせる
    MOD.apply(ctx)
    app = make_app(*members)
    seen = {"tags": [], "rejected": 0, "days": []}

    def orig_save(self):
        # 本体の保存は Character の値をセーブ側へ写す
        for member_id in ui.party_member_ids(app):
            app.save_data_dict["npcs"][member_id]["relationship"] = copy.deepcopy(
                ui.character_of(app, member_id).relationship)

    def orig_rejector(life_log, player, character, worldview):
        seen["rejected"] += 1
        if save_in_branch:
            # 版1で踏んだ形: 拒否の途中で本体が写して保存する
            orig_save(app)
            ctx.hooks["__main__:InstantaleApp.save_game"](orig_save, app)
        return "no"

    def orig_elapse(self, days):
        seen["days"].append(days)

    def orig_execute(self, choice_text):
        for member_id in ui.party_member_ids(app):
            character = ui.character_of(app, member_id)
            tags = character.relationship["player"]["relationship"]
            seen["tags"].append(list(tags))
            if not (family_passes and family_word in tags):
                ctx.hooks[rejector](
                    orig_rejector, [], app.player, character, "")
                return
        if not gold_ok:
            return
        ctx.hooks["__main__:InstantaleApp.elapse_days"](orig_elapse, app, 14)
        for member_id in ui.party_member_ids(app):
            seen["tags"].append(tags_of(ui.character_of(app, member_id)))
        ctx.hooks["__main__:InstantaleApp.save_game"](orig_save, app)

    manager = types.SimpleNamespace(app=app)
    ctx.hooks["__main__:AreaMoveManager.execute"](orig_execute, manager, "馬車")
    if errors is None:
        assert not ctx.errors, ctx.errors
    else:
        errors.extend(ctx.errors)
    saved = {m: e["relationship"]["player"].get("relationship", "MISSING")
             for m, e in app.save_data_dict["npcs"].items()}
    return bool(seen["days"]), seen["tags"], seen["rejected"], saved


# 雇用（同行中）と欄の無い相手を連れて移動: 判定では 家族、到着後は元の値。セーブ側も元のまま
hired, blank = Character("A", ["同行中"]), Character("B", None)
arrived, tags, rejected, saved = run([("1", hired), ("2", blank)])
assert arrived and rejected == 0, (arrived, rejected)
assert tags == [["家族"], ["家族"], ["同行中"], "MISSING"], tags
assert tags_of(hired) == ["同行中"] and tags_of(blank) == "MISSING"
assert saved == {"1": ["同行中"], "2": "MISSING"}, saved

# もう家族の相手は触らない
family = Character("C", ["家族"])
arrived, tags, _, _ = run([("3", family)])
assert arrived and tags == [["家族"], ["家族"]] and tags_of(family) == ["家族"]

# 所持金不足: elapse_days を通らないが戻る
poor = Character("D", ["同行中"])
arrived, _, _, _ = run([("4", poor)], gold_ok=False)
assert not arrived and tags_of(poor) == ["同行中"]

# 分岐が配列を見ていない場合でも戻り、拒否の途中の保存にも 家族 が残らない（版1の漏れ）
other = Character("E", ["同行中"])
arrived, _, rejected, saved = run([("5", other)], family_passes=False, save_in_branch=True)
assert not arrived and rejected == 1 and tags_of(other) == ["同行中"]
assert saved == {"5": ["同行中"]}, saved

# 同行者なし: 何もしない
arrived, tags, _, _ = run([])
assert arrived and tags == []

# 書き換えの途中で落ちても（2人目の名前を引くところ）、それまでに書いた 家族 は戻り、セーブにも残らない
first, second = Character("F", ["同行中"]), Character("G", ["同行中"])
real_name = MOD.ui.character_name
asked = []


def failing_name(app, npc_id, *args, **kwargs):
    asked.append(npc_id)
    if len(asked) == 2:
        raise RuntimeError("name lookup failed")
    return real_name(app, npc_id, *args, **kwargs)


MOD.ui.character_name = failing_name
errors = []
try:
    arrived, tags, _, saved = run([("6", first), ("7", second)], errors=errors)
finally:
    MOD.ui.character_name = real_name
assert any("cannot lift" in e for e in errors), errors
assert tags_of(first) == ["同行中"] and tags_of(second) == ["同行中"], (tags_of(first), tags_of(second))
assert saved == {"6": ["同行中"], "7": ["同行中"]}, saved

# 英語の世界: 判定の間に置くのはゲームの訳（Family）。拒否の一言の包みは英語のモジュールにも当たる
from instantale_modloader import i18n  # noqa: E402
EN_REJECTOR = "scripts.llm.english.llm_manager:area_move_rejector"
saved_modules = {name: sys.modules.get(name) for name in ("scripts.languages", "scripts.llm.english.llm_manager")}
sys.modules["scripts.languages"] = types.SimpleNamespace(
    language="en", tr=lambda text: {"家族": "Family"}.get(text, text),
    translate_dict={"家族": {"ja": "家族", "en": "Family"}}, pattern_dict=[])
sys.modules["scripts.llm.english.llm_manager"] = types.SimpleNamespace(area_move_rejector=lambda *a, **k: "no")
i18n.reset()
try:
    assert MOD.family_marker() == ["Family"], MOD.family_marker()
    hired = Character("H", ["Companion"])
    arrived, tags, rejected, saved = run([("8", hired)], family_word="Family", rejector=EN_REJECTOR)
    assert arrived and rejected == 0, (arrived, rejected, tags)
    assert tags == [["Family"], ["Companion"]], tags
    assert tags_of(hired) == ["Companion"] and saved == {"8": ["Companion"]}, (tags_of(hired), saved)
    # 拒否されたら英語の包みでも WARN の元（rejected）が立ち、配列は戻る
    other = Character("I", ["Companion"])
    arrived, _, rejected, saved = run([("9", other)], family_passes=False, save_in_branch=True,
                                      family_word="Family", rejector=EN_REJECTOR)
    assert not arrived and rejected == 1 and tags_of(other) == ["Companion"] and saved == {"9": ["Companion"]}
finally:
    for name, module in saved_modules.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module
    i18n.reset()
assert MOD.family_marker() == ["家族"]

print("ok")
