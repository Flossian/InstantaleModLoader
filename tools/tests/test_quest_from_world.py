# -*- coding: utf-8 -*-
"""328_quest_from_world をゲーム抜きで通す。

    python tools/tests/test_quest_from_world.py

見ているのは、この MOD が自分で決めている所だけ:
当たった回は街の3欄が差し替わり、外れた回は6引数が素通しになる。
`world_overview` / 街の名前 / 難易度はどちらでも変わらない。
"""
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

folder = [n for n in os.listdir(MODS_DIR) if n.endswith("_quest_from_world")][0]
folder = os.path.join(MODS_DIR, folder)
manifest = json.load(io.open(os.path.join(folder, "mod.json"), encoding="utf-8"))
spec = importlib.util.spec_from_file_location("quest_from_world_under_test",
                                              os.path.join(folder, manifest["entry"]))
MOD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(MOD)

# mod.json と定数の既定値が揃っている
for key, spec_ in manifest["settings"].items():
    assert getattr(MOD, key) == spec_["default"], key

# roll の両端
assert not MOD.roll(0, rnd=lambda: 0.0)
assert MOD.roll(100, rnd=lambda: 0.999)
assert MOD.roll(30, rnd=lambda: 0.29)
assert not MOD.roll(30, rnd=lambda: 0.30)


class Ctx(object):
    def __init__(self):
        self.hooks = {}
        self.lines = []
        # 窓口に名乗る持ち主の名前（本物は apply() の間だけフォルダ名）。
        self.mod_name = os.path.basename(folder)

    def logger(self, name):
        return self.lines.append

    def log(self, line):
        self.lines.append(line)

    def wrap(self, target, **kw):
        def deco(fn):
            self.hooks[target] = fn
            return fn
        return deco


ARGS = ("world", "town", "overview", "structure", "area", 7)


def orig(*a, **kw):
    return a, kw


ctx = Ctx()
MOD.apply(ctx)
hook = ctx.hooks["scripts.llm.llm_manager_world_generate:random_quest_generator"]

MOD.CHANCE_PERCENT = 0
a, kw = hook(orig, *ARGS, extra=1)
assert a == ARGS and kw == {"extra": 1}, a

MOD.CHANCE_PERCENT = 100
a, kw = hook(orig, *ARGS)
n = MOD.NOTE_WORLD_ONLY
assert a == ("world", "town", n, n, n, 7), a
assert any(l.startswith("world-only") for l in ctx.lines)

# 当たった回でも、よその MOD が置いた1回だけの指示（会話・道のり）は伏せた後の末尾に残る。
# 窓口が生成ごとの書き換え（`on`）を `offer` の指示より先に当てるので、読み込み順に依らない。
from instantale_modloader import quest_generation  # noqa: E402
quest_generation.offer("301_quest_from_conversation", ctx, brief="【会話の指示】")
a, kw = hook(orig, *ARGS)
assert a == ("world", "town", n, n, n + "【会話の指示】", 7), a

# ゲームがキーワード引数で呼んでも、受け取った形のまま3欄だけを差し替える（版4）。
names = ("world_overview", "settlement_name", "settlement_overview",
         "settlement_structure_description", "area_description", "quest_difficulty")
a, kw = hook(orig, **dict(zip(names, ARGS)))
assert a == () and kw == {"world_overview": "world", "settlement_name": "town",
                          "settlement_overview": n, "settlement_structure_description": n,
                          "area_description": n, "quest_difficulty": 7}, (a, kw)

# 英語表示では英語の文で伏せる（英語のプロンプトに日本語の1文を混ぜない）。英語の文は MOD の訳の表（lang/en.json）
from instantale_modloader import i18n  # noqa: E402
with i18n.override("en"):
    a, kw = hook(orig, *ARGS)
en = MOD.note_world_only("en")
assert a == ("world", "town", en, en, en, 7), a
assert en.startswith("(") and "world overview" in en and not any("぀" <= ch <= "鿿" for ch in en), en
assert MOD.note_world_only("ja") == n and MOD.note_world_only() == n
print("ok")
