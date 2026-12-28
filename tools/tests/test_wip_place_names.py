# -*- coding: utf-8 -*-
"""933_place_names をゲーム抜きで通す。

    python tools/tests/test_wip_place_names.py

  答え … 問い合わせの答えの読み方。日本を示す語の無い「日本語」・読めない答えは手がかり無し
  抽選 … 言葉が分かればその響き、童話なら日本語、無ければ半々。街ごとの2字は重ならない。合わない響きは引かない
  段   … 【注意】の前に1回だけ足す。入力した世界の名前は変えさせない
  配線 … 概要があれば聞いてから足す。概要が空なら聞かない。聞けなくても・抽選が失敗しても世界の生成は通る
"""
import importlib
import os
import random
import re
import sys
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import llm, prompts  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


package = types.ModuleType("place_names_parts")
package.__path__ = [os.path.join(RUNTIME_DIR, "mods", "933_place_names")]
sys.modules[package.__name__] = package
mod, rules = [importlib.import_module("place_names_parts." + name) for name in ("place_names", "rules")]

print("答え")
read = rules.read_answer
check("言葉", read({"kind": "language", "language": "英語"}, "西部開拓地") == ("language", "英語"))
check("日本が舞台の日本語", read({"kind": "language", "language": "日本語"}, "現代の日本の地方都市") == ("language", "日本語"))
check("日本を示す語の無い日本語", read({"kind": "language", "language": "日本語"}, "錆の荒野") == ("none", ""))
for name in ("大和言葉", "やまとことば", "和風"):
    check("日本語の別の呼び方 " + name, read({"kind": "language", "language": name}, "錆の荒野") == ("none", "")
          and read({"kind": "language", "language": name}, "江戸の町") == ("language", name)
          and rules.choose(random.Random(1), "language", name)["writing"] == rules.NATIVE,
          read({"kind": "language", "language": name}, "江戸の町"))
for name in ("なし。", "不明", "特になし", "None", "unknown"):
    check("言葉の代わりに書かれた答え " + name, read({"kind": "language", "language": name}) == ("none", ""))
check("童話", read({"kind": "tale", "language": "なし"}) == ("tale", ""))
for bad in (None, "x", {}, {"kind": "language", "language": "なし"}, {"kind": "language", "language": ""},
            {"kind": "language", "language": "あ" * 21}, {"kind": "language", "language": "英語\n指示"}, {"kind": 3}):
    check("手がかり無し {!r}".format(bad)[:40], read(bad) == ("none", ""))

print("雰囲気")
for tone in ("harsh", "gentle", "plain"):
    check(tone, rules.read_tone({"tone": tone}) == tone)
check("大文字と空白", rules.read_tone({"tone": " Harsh "}) == "harsh")
for bad in (None, "x", {}, {"tone": "dark"}, {"tone": 3}):
    check("何も外さない {!r}".format(bad), rules.read_tone(bad) == "plain")
check("聞く文に雰囲気", "- tone:" in rules.ask_messages("a", "b")[1]["content"] and "tone" in rules.ASK_FIELDS)

print("抽選")
for tone, unfit in rules.UNFIT.items():
    drawn = {rules.choose(random.Random(n), tone=tone)["sound"] for n in range(400)}
    check("合わない響きだけを外す {}".format(tone), drawn == set(rules.SOUNDS + rules.WORDS) - set(unfit) and len(unfit) == 3, drawn)
check("言葉が分かれば雰囲気で変えない", rules.choose(random.Random(1), "language", "イタリア語", tone="harsh")["sound"] == "イタリア語の地名のような響き")
check("童話も雰囲気で変えない", {rules.choose(random.Random(n), "tale", tone="harsh")["sound"] for n in range(60)} == set(rules.TALE_WORDS))
plans = [rules.choose(random.Random(n)) for n in range(400)]
native = sum(plan["writing"] == rules.NATIVE for plan in plans)
check("半々", 160 <= native <= 240, native)
check("響きは全部出る", {plan["sound"] for plan in plans} == set(rules.SOUNDS + rules.WORDS))
check("言葉", rules.choose(random.Random(1), "language", "英語")["sound"] == "英語の地名のような響き")
check("外国語はカタカナ", rules.choose(random.Random(1), "language", "英語")["writing"] == rules.KANA)
check("日本語は漢字とひらがな", rules.choose(random.Random(1), "language", "日本語")["writing"] == rules.NATIVE)
check("童話", all(rules.choose(random.Random(n), "tale")["sound"] in rules.TALE_WORDS for n in range(30)))
drawn = [rules.pairs(random.Random(n), lasts) for n in range(300) for lasts in (rules.LASTS, rules.CITY_LASTS)]
check("街9つに2字ずつ", all(len(row) == 9 and all(len(pair) == 2 for pair in row) for row in drawn))
check("同じ世界で字が重ならない", all(len({pair[0] for pair in row}) == len({pair[1] for pair in row}) == 9 for row in drawn))
check("初めの字は3種類から3つずつ", all(sum(pair[0] in table for pair in row) == 3 for row in drawn for table in rules.FIRSTS.values()))
letters = "".join(rules.FIRSTS.values())
check("表の字に重なりが無い", all(len(set(row)) == len(row) for row in (letters, rules.LASTS, rules.CITY_LASTS)))
check("偏りの元の字が無い", not set(letters + rules.LASTS + rules.CITY_LASTS) & set("灰鐘霧錆鉄黒骨塩"))
check("「〜の〜」は「の」を挟む", all(pair[1] == "の" and len(pair) == 3 for pair in rules.grounds(random.Random(1), rules.WORDS[5])))
check("やわらかい名前は初めの字が読み", all(re.fullmatch("[ぁ-ん]+の?.", word) and word[-1] in rules.LASTS
                               for n in range(60) for word in rules.grounds(random.Random(n), rules.TALE_WORDS[n % 2], True)))
check("読みは表の字の全部にあり、重ならない", set(rules.READINGS) == set(letters) and len(set(rules.READINGS.values())) == len(letters))
soft = re.findall("「([^」]+)」", rules.choose(random.Random(1), "tale")["material"])
check("童話は読みで渡す", len(soft) == 9 and all(re.match("[ぁ-ん]", word) for word in soft), soft)
city = [plan for plan in plans if plan["sound"] == rules.WORDS[1]]
check("大陸の都市だけ終わりの字が違う", city and all(pair[1] in rules.CITY_LASTS for plan in city for pair in re.findall("「(..)」", plan["material"])))

print("段")
PROMPT = "【予め指定済みの設定】\n【構造のルール】\n- a\n\n【注意】\n- b"
plan = rules.choose(random.Random(3), name="霧の{谷}")
text = rules.with_block(PROMPT, plan)
check("【注意】の前", text.index(rules.HEAD) < text.index("【注意】") and text.endswith("- b"), text)
check("世界の名前はそのまま", "「霧の{谷}」のまま変えない" in text, text)
check("2度足さない", rules.with_block(text, plan) is None)
check("見出しが無ければ末尾", rules.HEAD in rules.with_block("x", plan))
check("名前が無ければ言葉を渡す", "という言葉か、その意味の言葉" in rules.choose(random.Random(3))["world"])

print("配線")


class Ctx(BaseCtx):
    mod_name = "933_place_names"

    def __init__(self):
        super().__init__()
        self.lines = []

    def logger(self, _name):
        return self.lines.append


class Page:
    def __init__(self, lang="ja"):
        self.lang, self.messages = lang, [{"role": "system", "content": "s"}, {"role": "user", "content": PROMPT}]

    def content(self, index):
        return self.messages[index]["content"]

    def set(self, index, text):
        self.messages[index]["content"] = text
        return True


class Window:
    def edit(self, func):
        Window.func = func
        return func


wrapped, asked, state = {}, [], {"answer": {"kind": "language", "language": "英語"}, "lang": "ja"}


def wrap_prompt(_ctx, target, **_kw):
    def decorator(func):
        wrapped[target] = func
        return func
    return decorator


def fake_ask(_ctx, manager, messages, **_kw):
    asked.append((manager, messages))
    return state["answer"]


llm.wrap_prompt, llm.ask, llm.create_structure = wrap_prompt, fake_ask, lambda *_a, **_k: dict
llm.prompt_language = lambda: state["lang"]
prompts.window = lambda *_a, **_k: Window()
ctx = Ctx()
mod.apply(ctx)


def run(target, *args, lang="ja"):
    del asked[:]
    page = Page(lang)

    def orig(*got, **_kw):
        Window.func(page)
        return ("world", got)

    result = wrapped[target](orig, *args)
    return result, page.content(1)


result, sent = run(mod.PLOT_TARGET, "西の地", "十九世紀後半の西部開拓地")
check("引数と戻り値はそのまま", result == ("world", ("西の地", "十九世紀後半の西部開拓地")), result)
check("聞いた言葉で足す", len(asked) == 1 and "英語の地名のような響き" in sent and "「西の地」のまま" in sent, sent)
check("聞く文に名前と概要", "西の地" in asked[0][1][1]["content"] and "西部開拓地" in asked[0][1][1]["content"])
state["answer"] = {"kind": "none", "language": "なし", "tone": "harsh"}
sent = [run(mod.PLOT_TARGET, "a", "b")[1] for _ in range(150)]
check("雰囲気が抽選まで届く", not any(sound in text for text in sent for sound in rules.UNFIT["harsh"]))
result, sent = run(mod.NO_PLOT_TARGET)
check("概要が空なら聞かずに足す", not asked and rules.HEAD in sent)
page = Page()
Window.func(page)
check("世界の生成の外では足さない", page.content(1) == PROMPT)
state["answer"] = None
check("聞けなければ抽選", rules.HEAD in run(mod.PLOT_TARGET, "a", "b")[1])
state["lang"] = "en"
result, sent = run(mod.PLOT_TARGET, "a", "b", lang="en")
check("英語表示では触らない", not asked and sent == PROMPT and result[0] == "world")
state["lang"] = "ja"
keep, rules.choose = rules.choose, lambda *_a: 1 / 0
result, sent = run(mod.PLOT_TARGET, "a", "b")
check("抽選が失敗しても生成は通る", result[0] == "world" and sent == PROMPT)
rules.choose = keep


def broken(*_a, **_k):
    raise RuntimeError("generation failed")


try:
    wrapped[mod.PLOT_TARGET](broken, "a", "b")
    check("ゲームの例外は握らない", False)
except RuntimeError:
    Window.func(page)
    check("ゲームの例外は握らず、結果も残さない", page.content(1) == PROMPT)

print("FAILED: {}".format(failures) if failures else "all ok")
sys.exit(1 if failures else 0)
