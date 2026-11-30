# -*- coding: utf-8 -*-
"""当て直しの間、前の世代の登録を引き継ぐ（`graced`）のをゲーム抜きで通す。TECH.md §3.6.1。

    python tools/tests/test_reboot_grace.py

  判定   … 当て直しの間だけ、1つ前の世代の ctx を呼んでよい（alive）。今の世代か（current）は変わらない
  元     … 引き継ぐのは MOD の適用まで済んだ1つ前の世代だけ。途中で止まった世代・2つ前の世代は引き継がない
  関所   … 当て直しの途中の呼び出しが、まだ登録し直していない持ち主を素通りしない。並びは適用順のまま
  差替   … 登録し直した持ち主は新しい登録だけが呼ばれる（二重に呼ばない）
  終わり … 適用の終わりに、登録し直さなかった持ち主は呼ばれなくなる
  窓口   … window_entries・graced_last・choices の並びも適用順のまま
  立てる … 引き継いでいる世代は、包みや見張りを立てる側の判定（current）では用済みのまま
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as loader  # noqa: E402
from instantale_modloader import choices, gates, llm  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Ctx:
    """世代を持つ偽物。用済みかはローダの今の世代と比べる（本物の `ModContext.superseded` と同じ）。"""

    def __init__(self, generation):
        self.generation = generation
        self.hooks = {}

    def superseded(self):
        return loader._state.get("generation") != self.generation

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, []).append(func)
            return func
        return decorator

    def log(self, *args, **kwargs):
        pass


def start_boot(generation):
    """`_boot` の頭と同じ順で世代を切り替える。"""
    loader._begin_grace(loader._state.get("generation"))
    loader._state["generation"] = generation
    return Ctx(generation)


def finish_boot(generation):
    loader._end_grace(generation)


def fresh():
    loader._state["generation"] = None
    loader._state["settled_generation"] = None
    loader._state["grace"] = None


def judge():
    print("判定と元")
    fresh()
    one = start_boot("g1")
    check("最初の boot は引き継ぐ元が無い", loader._state["grace"] is None)
    finish_boot("g1")
    two = start_boot("g2")
    check("当て直しの間、1つ前の世代は呼んでよい", loader.alive(one) and loader.graced(one))
    check("今の世代かの判定は変わらない", not loader.current(one) and loader.current(two))
    check("今の世代は引き継ぎではない", loader.alive(two) and not loader.graced(two))
    check("世代を持たない偽物は今の世代のまま", loader.alive(object()) and not loader.graced(object()))
    finish_boot("g2")
    check("適用の終わりに前の世代は用済み", not loader.alive(one) and not loader.graced(one))

    # g3 は適用の途中で止まった（finish_boot に届かず、boot() の finally が引き継ぎだけ終える）
    three = start_boot("g3")
    check("止まる前の世代は引き継いでいた", loader.alive(two))
    loader._end_grace()
    four = start_boot("g4")
    check("途中で止まった世代は引き継がない", not loader.alive(three))
    check("2つ前の世代も引き継がない", not loader.alive(two))
    check("今の世代だけが生きている", loader.alive(four))
    finish_boot("g4")


def gate_keeps_serving():
    print("関所")
    fresh()
    gate = gates.Gate("grace", "m:f", "_instantale_test_grace_gate")
    gate.reset()
    seen = []

    def register(ctx, name, tag):
        gate.on(name, ctx,
                before=lambda call: seen.append("before {}{}".format(name, tag)),
                after=lambda call: seen.append("after {}{}".format(name, tag)))

    def run():
        del seen[:]
        gate.run(gates.Call("k", None, (), {}), lambda: seen.append("orig"))
        return list(seen)

    one = start_boot("g1")
    for name in ("A", "B", "C", "D"):
        register(one, name, "1")
    finish_boot("g1")
    full = ["before D1", "before C1", "before B1", "before A1", "orig",
            "after A1", "after B1", "after C1", "after D1"]
    check("当て直しの前は適用順", run() == full, seen)

    two = start_boot("g2")
    check("当て直しの頭（誰も登録し直していない）でも全員が呼ばれる", run() == full, seen)
    register(two, "A", "2")
    register(two, "B", "2")
    check("途中：登録し直した A・B は新しい登録、C・D は前の世代。並びは適用順",
          run() == ["before D1", "before C1", "before B2", "before A2", "orig",
                    "after A2", "after B2", "after C1", "after D1"], seen)
    check("持ち主は1回ずつ（二重に呼ばない）", sorted(gate.owners()) == ["A", "B", "C", "D"], gate.owners())
    register(two, "C", "2")
    finish_boot("g2")
    check("終わり：登録し直さなかった D は呼ばれない",
          run() == ["before C2", "before B2", "before A2", "orig", "after A2", "after B2", "after C2"], seen)

    three = start_boot("g3")
    check("次の当て直しで D（2つ前の世代）は戻らない", gate.owners() == ["A", "B", "C"], gate.owners())
    register(three, "A", "3")
    finish_boot("g3")
    gate.reset()


def window_order():
    print("窓口の並び")
    fresh()
    table = {}
    one = start_boot("g1")
    for name in ("A", "B", "C"):
        loader.window_put(table, name, (one, name + "1"))
    finish_boot("g1")
    two = start_boot("g2")
    loader.window_put(table, "A", (two, "A2"))
    check("window_entries：途中でも古い順は適用順",
          [entry[1] for _owner, entry in loader.window_entries(table)] == ["A2", "B1", "C1"],
          loader.window_entries(table))
    check("window_entries：新しい順はその逆",
          [entry[1] for _owner, entry in loader.window_entries(table, newest_first=True)] == ["C1", "B1", "A2"],
          loader.window_entries(table, newest_first=True))
    rows = [("B", {"ctx": one, "seq": 2}), ("C", {"ctx": one, "seq": 3}), ("A", {"ctx": two, "seq": 4})]
    check("graced_last：引き継いでいる登録を後ろへ",
          [owner for owner, _entry in loader.graced_last(rows)] == ["A", "B", "C"], loader.graced_last(rows))
    finish_boot("g2")
    check("終わり：登録し直さなかった持ち主は外れる",
          [owner for owner, _entry in loader.window_entries(table)] == ["A"], loader.window_entries(table))
    check("当て直しの間でなければ graced_last はそのまま", loader.graced_last(rows) is rows)


def choices_order():
    print("choices の並び")
    fresh()
    choices.reset()
    one = start_boot("g1")
    for name in ("A", "B", "C"):
        choices.provide(one, None, refresh=lambda app, buttons: None, owner=name)
    finish_boot("g1")
    check("当て直しの前は登録した順", choices.providers() == ["A", "B", "C"], choices.providers())
    two = start_boot("g2")
    check("当て直しの頭でも全員が居る", choices.providers() == ["A", "B", "C"], choices.providers())
    choices.provide(two, None, refresh=lambda app, buttons: None, owner="A")
    check("途中でも並びは適用順", choices.providers() == ["A", "B", "C"], choices.providers())
    choices.provide(two, None, refresh=lambda app, buttons: None, owner="B")
    finish_boot("g2")
    check("終わり：登録し直さなかった C は外れる", choices.providers() == ["A", "B"], choices.providers())
    choices.reset()


def install_side_stays_strict():
    print("立てる側の判定")
    fresh()
    one = start_boot("g1")
    finish_boot("g1")
    start_boot("g2")
    check("引き継いでいても、見張りの登録では用済み", loader.alive(one) and llm._superseded(one))
    finish_boot("g2")


def main():
    saved = {key: loader._state.get(key) for key in ("generation", "settled_generation", "grace")}
    try:
        judge()
        gate_keeps_serving()
        window_order()
        choices_order()
        install_side_stays_strict()
    finally:
        loader._state.update(saved)
    print()
    print("{} failure(s)".format(len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
