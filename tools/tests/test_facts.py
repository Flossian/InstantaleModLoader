# -*- coding: utf-8 -*-
"""LLM が書いた事実の、言い換えの見分け（`instantale_modloader.facts`）をゲーム抜きで通す。

    python tools/tests/test_facts.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime")))

from instantale_modloader import facts  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


HELD = "ガロは井戸の水を汲んで宿へ運ぶ仕事を請け負っていると話した"
for text in (HELD, HELD + "。", "ガロが井戸の水を汲んで宿へ運ぶ仕事を請け負っていると話した",
             "ガロは井戸の水を汲んで宿へ運ぶ仕事を請け負っている"):
    check("言い回しの違いは同じ事実: " + text, facts.same(text, HELD))
for text, held in (("鉄の剣を買った", "銀の剣を買った"),
                   ("報酬は300ゴールドで合意した", "報酬は500ゴールドで合意した"),
                   ("前払い三千ゴールドで応じた", "前払い五千ゴールドで応じた"),
                   ("ガロはミナの店で働くことを約束した", "ミナはガロの店で働くことを約束した"),
                   ("ガロは街を出るつもりだと言った", "ガロは街を出るつもりはないと言った"),
                   ("主人公は王都の鍛冶屋で鉄の剣を買った", "主人公は王都の鍛冶屋で鉄の剣を買うつもりだ"),
                   ("主人公は王都の鍛冶屋で鉄の剣を買うつもりだ", "主人公は王都の鍛冶屋で鉄の剣を買った"),
                   ("主人公は村長の依頼で洞窟の魔物を倒した", "主人公は村長の依頼で洞窟の魔物を倒したい"),
                   ("主人公は村長の依頼で洞窟の魔物を倒した", "主人公は村長の依頼で洞窟の魔物を倒そうとしている"),
                   ("主人公は村長に借りた金を返した", "主人公は村長に借りた金を返す予定でいる"),
                   ("She can enter the royal castle", "She cannot enter the royal castle"),
                   ("The blacksmith is married to Rosa", "The blacksmith isn\u2019t married to Rosa"),
                   ("Mina bought the old mill by the river", "Mina plans to buy the old mill by the river"),
                   (HELD + "が、妹の薬代のためだと明かした", HELD),
                   ("Garo agreed to guard the caravan", "Garo refused to guard the caravan"),
                   ("Mina owes Garo forty gold coins", "Garo owes Mina forty gold coins")):
    check("別の事実は残す: {} / {}".format(text, held), not facts.same(text, held))
check("英語の言い回しの違い", facts.same("The fee is 40 gold, paid up front before leaving the hall.",
                                          "The fee is 40 gold, to be paid up front before leaving the hall."))
check("つもりの話どうしの言い回しの違いは同じ事実", facts.same("ミナは北の街で小さな薬屋を開くつもりだ", "ミナは北の街で小さな薬屋を開くつもりでいる"))
check("「冷たい」「もう」は、つもりの話に数えない", not facts._INTENT.search("冷たい水をもう一度汲んだように見えた"))
check("曲がったアポストロフィは同じ字とみなす", facts.same("Mina doesn\u2019t trust the old miller", "Mina doesn't trust the old miller"))
check("溜めた文のどれかに当たれば真", facts.restates(HELD + "。", ["別の話", None, HELD]))
check("空は当たらない", not facts.restates("", ["", HELD]) and not facts.restates(HELD, []))

print("FAILED: " + ", ".join(failures) if failures else "all checks passed")
sys.exit(1 if failures else 0)
