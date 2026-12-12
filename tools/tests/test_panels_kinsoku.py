# -*- coding: utf-8 -*-
"""ローダの `panels.break_lines`（禁則処理をした行組み）をゲーム抜きで通す。

    python tools/tests/test_panels_kinsoku.py

Kivy は読まない（字の幅は決め打ちの関数で測る。Label への当て方は実機で見る）。次を確認する。

  幅     … どの行も幅に収まる。字を落とさず、足さない（空白の折り目を除く）
  禁則   … 句読点・閉じ括弧は行の頭に来ない（前の字を次の行へ送る）。開き括弧は行の末に来ない
  英語   … 語の途中で切らない。行の頭の空白は捨てる。幅より長い語だけ字で切る
  改行   … 元の改行は残す。空の文は空の1行
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import panels  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}   {}{}".format("ok" if cond else "FAIL", name, "" if cond else " -- {}".format(detail)))
    if not cond:
        failures.append(name)


def measure(text):
    """全角は1、英数字と記号は0.5。"""
    return sum(0.5 if ch.isascii() else 1 for ch in text)


def lines_of(text, room):
    return panels.break_lines(text, room, measure)


print("[幅と禁則]")
LINE = "だめだめ、それじゃ話にならないよ。もう少し何か言ってくれないと、こっちも動けないね。"
for room in range(4, 42):
    got = lines_of(LINE, room)
    check("幅 {} で収まり、字が変わらない".format(room),
          all(measure(line) <= room for line in got) and "".join(got) == LINE, got)
    check("幅 {} で句読点が行の頭に来ない".format(room),
          all(line[0] not in panels.NO_LINE_START for line in got[1:]), got)
got = lines_of("最近は夜道の灯りを落とした客が多くてさ、光を集める石がちょっと欲しいんだよね。", 19)
check("「、」の前の字を次の行へ送る", got[0].endswith("て") and got[1].startswith("さ、"), got)
check("最後の「。」も前の字と一緒に送る", got[-1] == "ね。", got)
got = lines_of("店主・ミラは「ふぅん、いらっしゃい。」と言った", 7)
check("開き括弧は行の末に来ない", all(line[-1] not in panels.NO_LINE_END for line in got), got)
check("「。」」が続いても行の頭に来ない", all(line[0] not in panels.NO_LINE_START for line in got[1:]), got)
got = lines_of("あいうえ「ABCDEFGHI」", 5)
check("送ると次の行が幅を超えるときは送らない", all(measure(line) <= 5 for line in got)
      and "".join(got) == "あいうえ「ABCDEFGHI」", got)
RUN = "そうだな、まさか……！？」と思ったよ"
got = lines_of(RUN, 11)
check("続く句読点はまとめて前の字と送る", got == ["そうだな、まさ", "か……！？」と思ったよ"], got)
for room in range(6, 20):
    got = lines_of(RUN, room)
    check("幅 {} で「……！？」」が行の頭に来ない".format(room),
          all(line[0] not in panels.NO_LINE_START for line in got[1:]) and "".join(got) == RUN, got)
got = lines_of(RUN, 4)
check("句読点の並びが幅より長くても1字だけの行を作らない", all(len(line) > 1 for line in got[:-1]), got)
got = lines_of("ab cd 。ef", 3)
check("句読点の前の空白は飛ばして送る", got == ["ab", "cd 。", "ef"], got)

print("[英語]")
got = lines_of("Refusals left before haggling ends today: 2", 10)
check("語の途中で切らない", got == ["Refusals left before", "haggling ends today:", "2"], got)
got = lines_of("Supercalifragilisticexpialidocious word", 6)
check("幅より長い語だけ字で切る", got[-1] == "word" and all(measure(line) <= 6 for line in got)
      and "".join(got[:-1]) == "Supercalifragilisticexpialidocious", got)

print("[改行]")
check("元の改行は残す", lines_of("一行目\n二行目", 10) == ["一行目", "二行目"])
check("空の文は空の1行", lines_of("", 5) == [""])
check("1字も入らない幅でも止まらない", lines_of("あいう", 0.5) == ["あ", "い", "う"], lines_of("あいう", 0.5))

print()
if failures:
    print("FAILED: {} 件".format(len(failures)))
    sys.exit(1)
print("all passed")
