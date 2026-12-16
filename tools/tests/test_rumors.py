# -*- coding: utf-8 -*-
"""ローダの窓口 `rumors`（証拠の無い行いの噂）をゲーム抜きで通す。

    python tools/tests/test_rumors.py

  流す     … 聞く側に土地・重さ・行いの名前・持ち主が渡り、受け取った持ち主を返す
  先に聞く … 受け取る MOD が居れば行の並び（空でもよい）、誰も受け取らなければ None
  弾く     … 土地の無い噂と、1 以上の整数でない重さは誰にも渡さない
  用済み・例外 … superseded の登録は数えない。投げた登録は受け取らなかったものとみなし errors に残す
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import rumors  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Ctx:
    def __init__(self):
        self.old = False

    def superseded(self):
        return self.old


def main():
    rumors.reset()
    app, heard = object(), []
    check("誰も聞いていなければ、流しても空で、先に聞くと None",
          rumors.spread(app, "3", 10, "密輸", "a") == [] and rumors.preview(app, "3", 10, "密輸", "a") is None)

    first, second = Ctx(), Ctx()
    rumors.listen("317", first, lambda a, r: heard.append(r) or True, lambda a, r: [])
    check("見せる行が無くても、受け取るなら空の並び", rumors.preview(app, "3", 10, "密輸", "a") == [])
    rumors.listen("339", second, lambda a, r: r["area"] == "3",
                  lambda a, r: [("教会の評価", "-5", "loss"), "形の違う行"] if r["area"] == "3" else None)
    check("行を並べる（形の違う行は捨てる）", rumors.preview(app, 3, 10, "密輸", "a") == [("教会の評価", "-5", "loss")],
          rumors.preview(app, 3, 10, "密輸", "a"))
    check("先に聞いても噂は流れない", heard == [], heard)
    check("受け取った持ち主を返す", rumors.spread(app, 3, 10, "密輸", "a") == ["317", "339"]
          and rumors.spread(app, "4", 10, "密輸", "a") == ["317"])
    check("土地の id は文字列にそろえる", heard[0] == {"area": "3", "weight": 10, "what": "密輸", "by": "a"}, heard)

    del heard[:]
    check("土地の無い噂と、1 以上の整数でない重さは渡さない",
          all(rumors.spread(app, area, weight, "密輸", "a") == [] and rumors.preview(app, area, weight, "密輸", "a") is None
              for area, weight in (("", 10), (None, 10), ("3", 0), ("3", -5), ("3", True), ("3", 2.5))) and heard == [], heard)

    second.old = True
    check("用済みの登録は数えない", rumors.owners() == ["317"] and rumors.spread(app, "3", 10, "", "a") == ["317"])

    def broken(_app, _rumor):
        raise ValueError("boom")
    rumors.listen("317", first, broken, broken)
    check("投げた登録は受け取らなかったものとみなす", rumors.spread(app, "3", 10, "", "a") == []
          and rumors.preview(app, "3", 10, "", "a") is None and len(rumors._store()["errors"]) == 2, rumors._store()["errors"])
    rumors.withdraw("317")
    check("下げた登録は残らない", rumors.owners() == [])
    rumors.reset()

    print()
    if failures:
        print("FAILED: {}".format(failures))
        return 1
    print("all ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
