# -*- coding: utf-8 -*-
"""ローダの窓口 `board`（掲示板に出さない依頼・依頼ごとの事情・MOD の一覧）をゲーム抜きで通す。

    python tools/tests/test_board.py

  出さない依頼 … 登録した MOD の答えを合わせる
  事情         … 誰も置いていなければ倍率 1.0 と空の行。倍率は掛け、日数は少ないほう、ほかは後の登録。行は並べる
  ストーリークエスト   … 街の依頼と id が重なるので、登録も聞き方も分ける
  一覧         … 出している MOD の辞書に持ち主を足して返す。出していなければ None
  差し替え     … withdraw で4つとも下げる。用済みの世代と、投げた・形の違う答えは数えない
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import board  # noqa: E402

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
    board.reset()
    app = object()
    plain = {"mult": 1.0, "stamina": None, "kind": None, "summary": None, "days": None, "rows": [], "options": []}
    check("誰も置いていなければ素の事情", board.notes(app, "1") == plain, board.notes(app, "1"))
    check("誰も出していなければ一覧は None", board.listing(app) is None)

    first, second = Ctx(), Ctx()
    asked = []

    def jobs(_app, quest_id):
        asked.append(quest_id)
        return {"mult": 5, "days": 12, "kind": "密輸", "summary": "運ぶ", "rows": [("手配度", "-10", "loss")]}
    board.declare_notes("jobs", first, jobs)
    board.declare_notes("cost", second, lambda a, q: {"stamina": 3, "mult": 2, "days": 4, "kind": " ",
                                                      "rows": [("天気", "雨", None), "x"]})
    got = board.notes(app, 7)
    check("依頼の id は文字列で聞く", asked == ["7"], asked)
    check("倍率は掛け、日数は少ないほう", got["mult"] == 10 and got["days"] == 4, got)
    check("空の文は前の答えを消さない", got["kind"] == "密輸" and got["summary"] == "運ぶ" and got["stamina"] == 3, got)
    board.declare_notes("bare", Ctx(), lambda a, q: {"summary": " "})
    check("空の概要は「見せる概要が無い」", board.notes(app, 7)["summary"] == "", board.notes(app, 7))
    board.withdraw("bare")
    check("行は並べ、形の違う行は捨てる", got["rows"] == [("手配度", "-10", "loss"), ("天気", "雨", None)], got["rows"])

    board.declare_notes("odd", Ctx(), lambda a, q: {"mult": 0, "stamina": -1, "days": True, "rows": None})
    check("読めない値は使わない", board.notes(app, "7") == got, board.notes(app, "7"))

    turned = []
    board.declare_notes("choice", Ctx(), lambda a, q: {"options": [
        {"text": "証拠隠滅", "note": 3, "pct": 250, "on": 1, "press": turned.append}, {"text": "押せない"}, "x"]})
    options = board.notes(app, 7)["options"]
    check("選べることは形を揃え、押せない物は捨てる", len(options) == 1 and options[0]["pct"] == 100.0
          and options[0]["on"] is True and options[0]["note"] == "", options)
    options[0]["press"](app)
    check("押すと置いた側の関数を呼ぶ", turned == [app])
    board.withdraw("choice")
    check("引く額は端数を切り捨て、読めない値は 0", [board.fee(*row) for row in
          ((163345, 10.0), (100, 30), (7, 100), (None, 10), (100, None), (100, -5), (-5, 10))]
          == [16334, 30, 7, 0, 0, 0, 0])

    def broken(*_args):
        raise KeyError("ledger")
    board.declare_notes("broken", Ctx(), broken)
    check("投げた登録は何も置かない", board.notes(app, "7") == got)
    check("投げた理由を残す", any("broken" in row for row in board._store()["errors"]), board._store()["errors"])

    check("街の依頼の登録は、id の同じストーリークエストには聞かない", board.notes(app, "7", story=True) == plain,
          board.notes(app, "7", story=True))
    board.declare_notes("jobs", first, lambda a, q: {"stamina": 9}, story=True)
    check("ストーリークエストは、その登録だけに聞く", board.notes(app, "7", story=True)["stamina"] == 9 and board.notes(app, "7") == got,
          board.notes(app, "7", story=True))

    board.declare_listing("jobs", first, lambda a: {"title": "裏", "search": "探す"})
    board.declare_listing("other", second, lambda a: None)
    check("一覧に持ち主を足す", board.listing(app) == {"title": "裏", "search": "探す", "owner": "jobs"})
    board.declare_kept_off("jobs", first, lambda a: ["3"])
    board.declare_kept_off("favor", first, lambda a: ["4"], secret=False)
    check("誰がやったか知られない依頼は、そう断らない限り入る", board.kept_off(app) == {"3", "4"} and board.secret(app) == {"3"})
    board.declare_kept_off("favor", first, lambda a: ["4"])
    check("登録し直せば、秘密の扱いも替わる", board.secret(app) == {"3", "4"})
    board.withdraw("favor")
    board.withdraw("jobs")
    check("withdraw で4つとも下げる", board.listing(app) is None and not board.kept_off(app)
          and board.notes(app, "7", story=True) == plain
          and board.notes(app, "7")["kind"] is None)
    second.old = True
    check("用済みの世代の登録は数えない", board.notes(app, "7") == plain, board.notes(app, "7"))
    board.reset()
    print("\n" + ("FAILED: {}".format(failures) if failures else "all ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
