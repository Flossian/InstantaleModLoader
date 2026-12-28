# -*- coding: utf-8 -*-
"""ローダの窓口 `factions`（街の勢力を、街を並べて見せる MOD へ渡す）をゲーム抜きで通す。

    python tools/tests/test_factions.py

  聞く     … 誰も置いていなければ None。app を渡し、呼ぶたびに今の答えを返す
  形       … 欠けた値を補い、名前の無い勢力と、一覧に無い勢力を指す街を除く
  並び     … 新しい登録から聞き、None なら次に聞く
  用済み   … 登録した ctx が superseded になった登録は聞かない
  例外     … 関数が投げたら答えなかったものとみなし、errors に残す
  守り     … 関数でない物は弾く。withdraw で下げる
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import factions  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Ctx:
    def __init__(self):
        self.old = False

    def superseded(self):
        return self.old


def main():
    factions.reset()
    app, seen = object(), []
    check("誰も置いていなければ None", factions.current(app) is None)

    print("聞く")
    first, second = Ctx(), Ctx()
    green = (0.5, 0.8, 0.4, 1)
    answer = {"factions": [{"id": "f1", "name": "教団", "stage": 1, "label": "友好", "color": list(green)}], "towns": {7: "f1"}}
    factions.provide("a", first, lambda got: seen.append(got) or answer)
    found = factions.current(app)
    check("app を渡し、持ち主を添えて返す", seen == [app] and found == {
        "factions": [{"id": "f1", "name": "教団", "stage": 1, "label": "友好", "color": green}], "towns": {"7": "f1"}, "by": "a"}, found)
    answer["factions"][0].update(stage=-2, label="敵対")
    check("呼ぶたびに今の答えを返す", factions.current(app)["factions"][0]["stage"] == -2)

    print("形")
    factions.provide("b", second, lambda _app: {
        "factions": [{"id": 1, "name": "甲", "stage": 9, "color": "red"}, {"id": 2}, {"name": "丙"}, None, {"id": 4, "name": "丁", "stage": True}],
        "towns": {"0": 1, "1": 2, "2": None}})
    found = factions.current(app)
    check("欠けた値・知らない値を補い、名前の無い勢力を除く", found["factions"] == [
        {"id": "1", "name": "甲", "stage": None, "label": "", "color": None}, {"id": "4", "name": "丁", "stage": None, "label": "", "color": None}], found)
    check("一覧に無い勢力を指す街を除く", found["towns"] == {"0": "1"}, found)
    factions.provide("b", second, lambda _app: {"factions": None, "towns": []})
    check("形の違う答えは空になる", factions.current(app) == {"factions": [], "towns": {}, "by": "b"}, factions.current(app))

    print("並び・用済み・例外")
    factions.provide("b", second, lambda _app: None)
    check("None なら次の登録に聞く", factions.current(app)["by"] == "a")
    factions.provide("b", second, lambda _app: 1 / 0)
    check("投げた登録は飛ばし、errors に残す", factions.current(app)["by"] == "a" and getattr(sys, factions.STORE_ATTR)["errors"])
    first.old = True
    check("用済みの登録は聞かない", factions.current(app) is None)

    print("守り")
    try:
        factions.provide("a", first, "x")
        check("関数でない物は弾く", False)
    except TypeError:
        check("関数でない物は弾く", True)
    factions.provide("a", Ctx(), lambda _app: answer)
    factions.withdraw("a")
    check("下げた登録は聞かない", factions.current(app) is None)
    factions.reset()


main()
print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
