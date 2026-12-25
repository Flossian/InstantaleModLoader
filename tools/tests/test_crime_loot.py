# -*- coding: utf-8 -*-
"""336_crime_overhaul の盗みの稼ぎ（loot.py）の、行動の開け閉めをゲーム抜きで通す。

    python tools/tests/test_crime_loot.py

  閉じ忘れ … 要約まで届かずに開いたままの行動を、店に入るとき・ロードのときに閉じる
             （行動の始めの所持金を次の行動へ持ち越さない）
  閉じた後 … 閉じている行動には何もしない（行を書かない）
  欠けた欄 … 判定を書かなかった要約は「不法に得ていない」で埋めて1回で受け取り、所持金に触らない
"""
import importlib
import io
import json
import os
import sys
import types

from modkit import BaseCtx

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


class FakeCtx(BaseCtx):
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
senders = []
llm.watch_aliases = lambda ctx_, targets, install, **k: (watched.append(list(targets)), senders.append(install)) and []
try:
    loot.install(env)
    print("言語別のモジュール")
    EN_SEND = "scripts.llm.english.llm_manager:send_request"
    # 英語の文は MOD の lang/en.json（原文がキー。TECH.md §5.17）
    with io.open(os.path.join(os.path.dirname(loot.__file__), "lang", "en.json"), encoding="utf-8") as fh:
        EN = json.load(fh)
    check("送信関数は日本語用と英語のモジュールの両方を見張る",
          watched and loot.SEND_TARGET in watched[0] and EN_SEND in watched[0], watched)
    check("日本語用の送信関数には日本語の判定の文", loot.instruction_for(loot.SEND_TARGET)
          == loot.INSTRUCTION + "\n\n" + loot.CRIME_INSTRUCTION)
    check("盗みの稼ぎを切っていれば罪の判定だけ",
          loot.instruction_for(loot.SEND_TARGET, loot=False) == loot.CRIME_INSTRUCTION)
    check("英語のモジュールの送信関数には英語の判定の文（項目名は同じ）",
          loot.instruction_for(EN_SEND) == EN[loot.INSTRUCTION] + "\n\n" + EN[loot.CRIME_INSTRUCTION]
          and EN[loot.INSTRUCTION].startswith("[Additional Judgment]")
          and all(word in EN[loot.INSTRUCTION] for word in ("loot_reason", "loot_scale", "summary")))
    check("表に無い言語のモジュールは英語の文（前の版は日本語の原文だった）",
          loot.instruction_for("scripts.llm.traditional_chinese.llm_manager:send_request")
          == EN[loot.INSTRUCTION] + "\n\n" + EN[loot.CRIME_INSTRUCTION])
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

    print("欠けた欄")

    class Summary(object):
        model_fields = {"summary": str, "lawfulness_loss": int}

    def create_model(name, __base__=None, __validators__=None, **fields):
        # 本物は classmethod にはクラスを渡し、素の関数には (答え, ValidationInfo) を渡す。classmethod だけを受ける
        fills = [fn.__get__(None, __base__) for fn in (__validators__ or {}).values() if isinstance(fn, classmethod)]
        return type(name, (__base__,), {"model_fields": dict(__base__.model_fields, **fields), "fills": fills})

    saved_pydantic = sys.modules.get("pydantic")
    sys.modules["pydantic"] = types.ModuleType("pydantic")
    sys.modules["pydantic"].create_model = create_model
    sys.modules["pydantic"].model_validator = lambda mode: lambda fn: fn
    try:
        senders[0](loot.SEND_TARGET)
        sent = []

        def backend(manager_name, message, structure):
            """判定の欄を書かない LLM。型の検証と同じく、埋めても欄が足りなければ落ちる。"""
            sent.append(structure)
            answer = {"summary": "財布をすった", "lawfulness_loss": 0}
            for fill in getattr(structure, "fills", ()):
                answer = fill(answer)
            if set(structure.model_fields) - set(answer):
                raise ValueError("missing")
            return answer

        summarizer = ctx.hooks[next(t for t in ctx.hooks if t.endswith(":" + loot.SUMMARIZER_TARGETS[0]))]
        message = [{"role": "system", "content": "要約しろ"}]
        del lines[:]
        got = summarizer(lambda *a, **k: ctx.hooks[loot.SEND_TARGET](backend, "summary", message, Summary))
        check("判定の無い要約も1回の送信で受け取り、足した欄は返さない",
              got == {"summary": "財布をすった", "lawfulness_loss": 0} and len(sent) == 1
              and loot.SCALE_FIELD in sent[0].model_fields, (got, len(sent), lines))
        check("所持金に触らない", app.gold == 1000 and not any(line.startswith("loot:") for line in lines), lines)
    finally:
        if saved_pydantic is None:
            del sys.modules["pydantic"]
        else:
            sys.modules["pydantic"] = saved_pydantic
finally:
    ui.find_app, ui.gold_of, llm.watch_aliases = saved

print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
