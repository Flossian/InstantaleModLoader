# -*- coding: utf-8 -*-
"""ローダの窓口 `sheet_text`（人物欄の箱に MOD の項目を足す）をゲーム抜きで通す。

    python tools/tests/test_sheet_text.py

  置く・読む … 項目に持ち主を足して返す。1件でも並びでもよい。None は出さない。人物と app を関数に渡す
  並び       … order の小さい順、同じなら登録の古い順。同じ持ち主の登録し直しは差し替えて後ろへ回る
  形         … 行の無い項目は捨てる。説明の効果の文字列は {"text"} にそろえ、文の無い効果と中身の無い説明は落とす
  用済み     … 登録した ctx が superseded になった登録は呼ばない
  例外       … 関数が投げたら出さなかったものとみなし、errors に残し、WARN は持ち主ごとに1回
  守り       … 関数でない・order が数でない・知らない箱は登録で弾く。off で下げる
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import sheet_text  # noqa: E402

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
    sheet_text.reset()
    app, hero, other = object(), object(), object()
    check("誰も置いていなければ空", sheet_text.entries(app, hero) == [])

    print("置く・読む")
    seen = []
    fists = Ctx()

    def fist_entry(a, character):
        seen.append((a, character))
        if character is not hero:
            return None
        return {"line": "格闘 ★1(21/60)",
                "detail": {"name": "格闘の熟練 ★1", "effects": ["素手の攻撃 +33", {"text": "次", "condition": "battle"}],
                           "text": "説明"}}

    sheet_text.on("353_unarmed_combat", fists, fist_entry)
    rows = sheet_text.entries(app, hero)
    check("関数に app と人物を渡す", seen[-1] == (app, hero), seen)
    check("項目に持ち主と行を足して返す",
          [(r["owner"], r["line"]) for r in rows] == [("353_unarmed_combat", "格闘 ★1(21/60)")], rows)
    check("効果の文字列は {text} にそろえ、辞書の効果はほかの鍵ごと残す",
          rows[0]["detail"]["effects"] == [{"text": "素手の攻撃 +33"}, {"text": "次", "condition": "battle"}], rows)
    check("説明の名前と文", rows[0]["detail"]["name"] == "格闘の熟練 ★1" and rows[0]["detail"]["text"] == "説明", rows)
    check("None を返した人物には出さない", sheet_text.entries(app, other) == [])

    print("並び")
    later, early = Ctx(), Ctx()
    sheet_text.on("410_weapon_skill_chance", later, lambda a, c: [{"line": "剣 ★2"}, {"line": "槍 ★1"}])
    sheet_text.on("900_early", early, lambda a, c: {"line": "先頭"}, order=-5)
    check("order の小さい順、同じなら登録の古い順。並びを返せば全部",
          [r["line"] for r in sheet_text.entries(app, hero)] == ["先頭", "格闘 ★1(21/60)", "剣 ★2", "槍 ★1"],
          [r["line"] for r in sheet_text.entries(app, hero)])
    check("説明を持たない項目の detail は None",
          [r["detail"] for r in sheet_text.entries(app, hero) if r["line"] == "剣 ★2"] == [None])
    sheet_text.on("353_unarmed_combat", fists, fist_entry)
    check("同じ持ち主の登録し直しは差し替えて後ろへ回る",
          sheet_text.owners() == ["900_early", "410_weapon_skill_chance", "353_unarmed_combat"], sheet_text.owners())

    print("形")
    shape = Ctx()
    sheet_text.reset()
    sheet_text.on("shape", shape, lambda a, c: [
        {"line": ""}, {"line": "  "}, {"text": "行が無い"}, "文字列", None,
        {"line": "残る", "detail": {"effects": ["", {"x": 1}, 3]}},
        {"line": "効果だけ", "detail": {"effects": ["a"]}}])
    rows = sheet_text.entries(app, hero)
    check("行の無い項目は捨てる", [r["line"] for r in rows] == ["残る", "効果だけ"], rows)
    check("中身の無い説明は None", rows[0]["detail"] is None, rows)
    check("効果だけの説明は残す（名前と文は空文字）",
          rows[1]["detail"] == {"name": "", "effects": [{"text": "a"}], "text": ""}, rows)

    print("用済み")
    sheet_text.reset()
    gone = Ctx()
    sheet_text.on("gone", gone, lambda a, c: {"line": "前の世代"})
    gone.old = True
    check("superseded の登録は呼ばない", sheet_text.entries(app, hero) == [] and sheet_text.owners() == [])

    print("例外")
    sheet_text.reset()
    said = []
    boom = Ctx()

    def broken(a, c):
        raise RuntimeError("壊れた")

    sheet_text.on("boom", boom, broken, write=said.append)
    sheet_text.on("fine", Ctx(), lambda a, c: {"line": "残り"})
    rows = sheet_text.entries(app, hero)
    sheet_text.entries(app, hero)
    check("投げた MOD は出さず、残りは出す", [r["line"] for r in rows] == ["残り"], rows)
    check("errors に残す", any("boom" in line and "壊れた" in line for line in sheet_text._store()["errors"]),
          sheet_text._store()["errors"])
    check("WARN は持ち主ごとに1回、その MOD の write へ",
          len(said) == 1 and said[0].startswith("WARN sheet_text:") and "boom" in said[0], said)

    print("守り")
    for label, call in (("関数でない", lambda: sheet_text.on("x", Ctx(), "fn")),
                        ("order が数でない", lambda: sheet_text.on("x", Ctx(), broken, order="1")),
                        ("知らない箱", lambda: sheet_text.on("x", Ctx(), broken, section="traits"))):
        try:
            call()
            ok = False
        except (TypeError, ValueError):
            ok = True
        check("{}は登録で弾く".format(label), ok)
    check("off で下げる", sheet_text.off("fine") is True and sheet_text.owners() == ["boom"]
          and sheet_text.off("fine") is False, sheet_text.owners())
    sheet_text.reset()

    print()
    if failures:
        print("FAILED: {} 件".format(len(failures)))
        return 1
    print("all ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
