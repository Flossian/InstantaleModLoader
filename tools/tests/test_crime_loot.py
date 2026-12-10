# -*- coding: utf-8 -*-
"""336_crime_overhaul の盗みの稼ぎ（loot.py）の、行動の開け閉めをゲーム抜きで通す。

    python tools/tests/test_crime_loot.py

  閉じ忘れ … 要約まで届かずに開いたままの行動を、店に入るとき・ロードのときに閉じる
             （行動の始めの所持金を次の行動へ持ち越さない）
  閉じた後 … 閉じている行動には何もしない（行を書かない）
"""
import importlib
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import llm, loads, ui  # noqa: E402


def load_loot():
    matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_crime_overhaul"))
    if len(matches) != 1:
        raise SystemExit("cannot find exactly one *_crime_overhaul: {}".format(matches))
    package = types.ModuleType("crime_overhaul_loot_parts")
    package.__path__ = [os.path.join(MODS_DIR, matches[0])]
    sys.modules[package.__name__] = package
    return importlib.import_module(package.__name__ + ".loot")


loot = load_loot()
failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name,
                              " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


class FakeCtx(object):
    def __init__(self):
        self.hooks = {}

    def wrap(self, target, **options):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate

    def log_exc(self, msg):
        raise AssertionError(msg)


class Cfg(object):
    LOOT_ENABLED = True


class App(object):
    gold = 1000
    save_data_dict = {"world_data": {"world_name": "W"}, "player_data": {"name": "P"}}
    world_dict = {"world_data": {"world_name": "W"}}


app = App()
lines = []
ctx = FakeCtx()
# owner は本物の env（common.py）と同じく MOD のフォルダ名。窓口への登録の持ち主に使う
env = types.SimpleNamespace(ctx=ctx, owner="336_crime_overhaul",
                            write=lines.append, screen=None, cfg=Cfg(),
                            area_difficulty=lambda a: 1, quest_reward=lambda d: 100,
                            refresh_gold=lambda a: None)
saved = (ui.find_app, ui.gold_of, llm.watch_aliases)
ui.find_app = lambda: app
ui.gold_of = lambda a: a.gold
watched = []
llm.watch_aliases = lambda ctx_, targets, install, **k: watched.append(list(targets)) or []
try:
    loot.install(env)
    print("言語別のモジュール")
    EN_SEND = "scripts.llm.english.llm_manager:send_request"
    # 英語の文は MOD の lang/en.json（原文がキー。TECH.md §5.17）
    with io.open(os.path.join(os.path.dirname(loot.__file__), "lang", "en.json"), encoding="utf-8") as fh:
        EN = json.load(fh)
    check("送信関数は日本語用と英語のモジュールの両方を見張る",
          watched and loot.SEND_TARGET in watched[0] and EN_SEND in watched[0], watched)
    check("日本語用の送信関数には日本語の判定の文", loot.instruction_for(loot.SEND_TARGET) == loot.INSTRUCTION)
    check("英語のモジュールの送信関数には英語の判定の文（項目名は同じ）",
          loot.instruction_for(EN_SEND) == EN[loot.INSTRUCTION]
          and EN[loot.INSTRUCTION].startswith("[Additional Judgment]")
          and all(word in EN[loot.INSTRUCTION] for word in ("loot_reason", "loot_scale", "summary")))
    check("表に無い言語のモジュールは英語の文（前の版は日本語の原文だった）",
          loot.instruction_for("scripts.llm.traditional_chinese.llm_manager:send_request") == EN[loot.INSTRUCTION])
    facilitator = next(fn for target, fn in ctx.hooks.items()
                       if target.endswith(loot.FACILITATOR_TARGETS[0]))
    shop = ctx.hooks["__main__:ShoppingStartManagerRemake.execute"]
    # ロードは自分で包まず、ローダの窓口 `loads` に登録する。ここで呼ぶのは窓口の関所
    check("ロードの前の処理を窓口 loads に登録する",
          "336_crime_overhaul:loot" in loads.owners(loads.LOAD), loads.owners(loads.LOAD))
    load = ctx.hooks["__main__:InstantaleApp.load_game_new"]

    print("閉じ忘れ")
    facilitator(lambda *a, **k: {"process": []})      # 行動が始まり、要約まで届かない（戦闘から逃げた など）
    shop(lambda *a, **k: "shop", None)
    check("店に入るとき、開いたままの行動を閉じる",
          any("closed the action left open (a shop opened; gold at its start 1000)" in line
              for line in lines), lines)
    del lines[:]
    shop(lambda *a, **k: "shop", None)
    check("閉じている行動には何もしない", lines == [], lines)

    facilitator(lambda *a, **k: {"process": []})
    load(lambda *a, **k: "loaded", None)
    check("ロードのとき、開いたままの行動を閉じる",
          any("a save was loaded" in line for line in lines), lines)
    check("包みは元の処理を素通しする", shop(lambda *a, **k: "shop", None) == "shop"
          and load(lambda *a, **k: "loaded", None) == "loaded")
finally:
    ui.find_app, ui.gold_of, llm.watch_aliases = saved

print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
