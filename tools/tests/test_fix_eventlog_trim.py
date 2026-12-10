# -*- coding: utf-8 -*-
"""103_fix_eventlog_trim をゲーム抜きで通す。

    python tools/tests/test_fix_eventlog_trim.py

確認するもの:

  刈り込み … 位置でも名前でも渡された event log を、直近3ターンに刈り込んで同じ渡し方で返す
  取り違え … 名前で `quest_event_log=None` が渡されたら、位置引数の3番目を event log と取り違えない
"""
import importlib.util
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_PATH = os.path.join(RUNTIME_DIR, "mods", "103_fix_eventlog_trim", "fix_eventlog_trim.py")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class FakeCtx(object):
    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.hooks = {}
        self.errors = []

    def wrap(self, target, **_kw):
        def decorator(fn):
            self.hooks[target] = fn
            return fn
        return decorator

    def logger(self, _name):
        return lambda line: None

    def log(self, *_a, **_k):
        pass

    def log_exc(self, msg):
        self.errors.append(msg)


def main():
    manager = types.ModuleType("scripts.llm.llm_manager")
    for name in ("quest_referee_event_evaluate_new", "quest_referee_event_resolve",
                 "quest_referee_event_rewrite"):
        setattr(manager, name, lambda *a, **k: None)
    sys.modules.setdefault("scripts", types.ModuleType("scripts"))
    sys.modules.setdefault("scripts.llm", types.ModuleType("scripts.llm"))
    sys.modules["scripts.llm.llm_manager"] = manager

    spec = importlib.util.spec_from_file_location("fix_eventlog_trim_mod", MOD_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ctx = FakeCtx(tempfile.mkdtemp())
    module.apply(ctx)
    hook = ctx.hooks.get("scripts.llm.llm_manager:quest_referee_event_resolve")
    check("対象を包む", hook is not None, sorted(ctx.hooks))

    sep = module.SEPARATOR
    long_log = "前置き" + "".join("{}ターン{}".format(sep, i) for i in range(6))
    seen = {}

    def orig(*args, **kwargs):
        seen["args"], seen["kwargs"] = args, kwargs
        return "ok"

    hook(orig, "a", "b", long_log)
    check("位置で渡された event log を刈り込む", seen["args"][2].count(sep) == module.KEEP_TURNS,
          seen["args"][2])
    hook(orig, "a", "b", quest_event_log=long_log)
    check("名前で渡された event log を刈り込む",
          seen["kwargs"]["quest_event_log"].count(sep) == module.KEEP_TURNS, seen["kwargs"])
    other = "別の引数" + "".join("{}x{}".format(sep, i) for i in range(6))
    hook(orig, "a", "b", other, quest_event_log=None)
    check("名前で None が渡されたら、位置の3番目を event log と取り違えない",
          seen["args"][2] == other and seen["kwargs"].get("quest_event_log") is None, seen)
    check("ゲームの外（日本語）の区切りは日本語の区切りだけ", module.separators() == (module.SEPARATOR,),
          module.separators())
    hook(orig, "a", "b", long_log)
    check("日本語の刈り込みは前の版と同じ字（前置き + 直近3ターン）",
          seen["args"][2] == "前置き" + "".join("{}ターン{}".format(sep, i) for i in (3, 4, 5)), seen["args"][2])
    check("例外を記録していない", not ctx.errors, ctx.errors)

    print("[英語] 英語表示の event log（区切りは 〈Player input〉）も刈り込む")
    english = types.ModuleType("scripts.llm.english.llm_manager")
    for name in ("quest_referee_event_evaluate_new", "quest_referee_event_resolve",
                 "quest_referee_event_rewrite"):
        setattr(english, name, lambda *a, **k: None)
    sys.modules["scripts.llm.english"] = types.ModuleType("scripts.llm.english")
    sys.modules["scripts.llm.english.llm_manager"] = english
    # 英語表示のゲームの訳の表（`プレイヤーの入力` の完全一致の行。out/language_probe/translate_dict.json と同じ訳）
    languages = types.ModuleType("scripts.languages")
    languages.language = "en"
    languages.translate_dict = {"プレイヤーの入力": {"ja": "プレイヤーの入力", "en": "Player input"}}
    languages.pattern_dict = []
    languages.tr = lambda text: languages.translate_dict.get(text, {}).get("en", text)
    sys.modules["scripts.languages"] = languages
    try:
        ctx = FakeCtx(tempfile.mkdtemp())
        module.apply(ctx)
        en_hook = ctx.hooks.get("scripts.llm.english.llm_manager:quest_referee_event_resolve")
        check("英語のモジュールの関数も包む", en_hook is not None, sorted(ctx.hooks))
        check("区切りはゲームの言語の語が先、日本語が後",
              module.separators() == ("〈Player input〉", module.SEPARATOR), module.separators())
        # 英語表示の実機の記録の形（【Log Within This Event】の中身）
        en_sep = "〈Player input〉"
        en_log = ("".join("{}Step {}\nThe fog thickens.\n<49% Chance: Success>\nShe goes on.\n".format(en_sep, i)
                          for i in range(5)))
        en_hook(orig, "a", "b", en_log)
        kept = seen["args"][2]
        check("英語の event log を直近3ターンに刈り込む",
              kept.count(en_sep) == module.KEEP_TURNS and kept.startswith(en_sep + "Step 2\n")
              and kept.endswith("She goes on.\n"), kept)
        ja_log_in_en = "前置き" + "".join("{}ターン{}".format(sep, i) for i in range(5))
        en_hook(orig, "a", "b", ja_log_in_en)
        check("日本語で書かれた event log も日本語の区切りで刈り込む（日本語表示で進めたイベント）",
              seen["args"][2].count(sep) == module.KEEP_TURNS, seen["args"][2])
        short = en_sep + "only one turn"
        en_hook(orig, "a", "b", short)
        check("3ターン以下はそのまま", seen["args"][2] is short)
        check("例外を記録していない（英語）", not ctx.errors, ctx.errors)
    finally:
        for name in ("scripts.languages", "scripts.llm.english.llm_manager", "scripts.llm.english"):
            sys.modules.pop(name, None)

    print("")
    if failures:
        print("失敗: {}".format(", ".join(failures)))
        return 1
    print("すべて通った")
    return 0


if __name__ == "__main__":
    sys.exit(main())
