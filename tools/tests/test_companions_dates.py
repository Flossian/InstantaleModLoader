# -*- coding: utf-8 -*-
"""ローダの窓口 `companions`（仲間の画面を別の MOD から開く）と `dates`（経過日数を日付の文にする）をゲーム抜きで通す。

    python tools/tests/test_companions_dates.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import companions, dates  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Ctx:
    old = False

    def superseded(self):
        return self.old


def raises(kind, fn):
    try:
        fn()
    except kind:
        return True
    return False


app, S = object(), companions.STATUS
companions.reset()
dates.reset()
print("[companions]")
check("登録が無ければ開けない", not companions.available(S, app, "7") and companions.show(S, app, "7") is False)
first, second, seen = Ctx(), Ctx(), []
companions.provide(S, "a", first, lambda *got: seen.append(("a",) + got) or True)
check("ready を省くといつでも開ける。app と id をそのまま渡す", companions.available(S, app, "7")
      and companions.show(S, app, "7") is True and seen == [("a", app, "7")], seen)
check("話題が違えば別の登録", not companions.available(companions.TRANSFER, app, "7"))
companions.provide(S, "b", second, lambda *_got: seen.append("b") or True, lambda _app, npc_id: npc_id == "8")
del seen[:]
companions.show(S, app, "8")
companions.show(S, app, "7")
check("新しい登録から聞き、開けない相手なら次の登録で開く。1つだけ開く", seen == ["b", ("a", app, "7")], seen)
companions.provide(S, "b", second, lambda *_got: 1 / 0)
del seen[:]
check("投げた登録は開けなかったものとみなす", companions.show(S, app, "7") is True and seen == [("a", app, "7")], seen)
companions.provide(S, "b", second, lambda *_got: True, lambda *_got: 1 / 0)
first.old = True
check("用済みの登録と、ready が投げた登録は使わない", not companions.available(S, app, "7"))
check("関数でない・知らない話題は弾く", raises(TypeError, lambda: companions.provide(S, "a", first, "x"))
      and raises(TypeError, lambda: companions.provide(S, "a", first, len, "x"))
      and raises(ValueError, lambda: companions.available("mood", app, "7")))
companions.provide(S, "c", Ctx(), lambda *_got: True)
companions.withdraw(S, "c")
check("下げた登録は使わない", not companions.available(S, app, "7"))
companions.reset()

print("[dates]")
check("暦の MOD が無ければ None", dates.text(app, 5) is None)
first, second = Ctx(), Ctx()
dates.provide("a", first, lambda _app, day: "{}日目".format(day))
check("経過日数を渡して文を返す", dates.text(app, 5) == "5日目")
check("数でない日は聞かない", dates.text(app, None) is None and dates.text(app, True) is None and dates.text(app, "5") is None)
dates.provide("b", second, lambda _app, day: "" if day < 10 else "新しい暦")
check("新しい登録から聞き、空なら次に聞く", dates.text(app, 5) == "5日目" and dates.text(app, 10) == "新しい暦")
dates.provide("b", second, lambda _app, _day: 1 / 0)
check("投げた登録は飛ばす", dates.text(app, 10) == "10日目")
first.old = True
check("用済みの登録には聞かない", dates.text(app, 10) is None)
check("関数でなければ弾く", raises(TypeError, lambda: dates.provide("a", first, "x")))
dates.provide("c", Ctx(), lambda _app, _day: "暦")
dates.withdraw("c")
check("下げた登録には聞かない", dates.text(app, 10) is None)
dates.reset()

if failures:
    print("{} check(s) failed".format(len(failures)))
    sys.exit(1)
print("all ok")
