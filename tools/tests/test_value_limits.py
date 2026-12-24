# -*- coding: utf-8 -*-
"""窓口 value_limits（価値と難易度の上限値。TECH.md §3.3.26）をゲーム抜きで通す。

    python tools/tests/test_value_limits.py

  窓口         … 誰もいなければ 76。用済み・投げた登録は数えない。いちばん大きい値。76 より下にはしない
  品を作る MOD … 153 の「価値として「N」を指定」は窓口の上限で切る
"""
import importlib.util
import os
import sys
import types

from modkit import mod_folder

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import value_limits  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def test_window():
    value_limits.reset()
    sys.modules.pop("scripts.functions", None)
    alive = types.SimpleNamespace(superseded=lambda: False)
    gone = types.SimpleNamespace(superseded=lambda: True)
    check("窓口: 誰もいなければ 76", value_limits.value_max() == 76 and value_limits.raised_by() is None)
    value_limits.provide("a", alive, lambda: 90)
    value_limits.provide("b", gone, lambda: 120)
    value_limits.provide("c", alive, lambda: 1 / 0)
    value_limits.provide("d", alive, lambda: 50)
    check("窓口: 生きている中でいちばん大きい値", value_limits.value_max() == 90 and value_limits.raised_by() == "a")
    check("窓口: 投げた登録は errors に", value_limits._store()["errors"])
    value_limits.withdraw("a")
    check("窓口: 76 より下にはしない", value_limits.value_max() == 76)
    value_limits.reset()


def test_prompt_errors():
    path = os.path.join(mod_folder("_fix_prompt_errors"), "fix_prompt_errors.py")
    spec = importlib.util.spec_from_file_location("fix_prompt_errors_for_value_limits", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    value_limits.reset()
    check("153: 素は 76 で切る", module.fix_value_request("価値として「83」を指定") == "価値として「76」を指定")
    value_limits.provide("raiser", types.SimpleNamespace(superseded=lambda: False), lambda: 100)
    check("153: 上限が 100 なら 83 のまま", module.fix_value_request("価値として「83」を指定") == "価値として「83」を指定")
    check("153: 100 を超えれば 100", module.fix_value_request("価値として「130」を指定") == "価値として「100」を指定")
    value_limits.reset()


def main():
    test_window()
    test_prompt_errors()
    print()
    if failures:
        print("{} FAILED: {}".format(len(failures), ", ".join(failures)))
        sys.exit(1)
    print("all passed")


if __name__ == "__main__":
    main()
