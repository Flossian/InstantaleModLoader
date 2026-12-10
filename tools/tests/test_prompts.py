# -*- coding: utf-8 -*-
"""ローダの窓口 `prompts`（TECH.md §5.18）の検査。

  引き直し … 目印そのもの → 手で直した表 → 地図（頼みの関数が先）→ ゲームの訳の表の順。日本語では目印だけ
  行       … 目印を含む行の after / before / replace / append。見つからなければ何もせず、見落としを1回だけ記録
  節       … 見出しの次から次の見出しの手前まで。【】と [] の見出し
  足す     … rule は先頭の system（無ければ先頭の user）、append は最後の user。同じ文は二度足さない
  写し     … ゲームの messages の list と dict は書き換えない
  窓口     … llm.on_request に持ち主ごとの鍵で載り、変えた時だけ messages を返す
  地図の版 … 知らない版の地図は読まない。配布する地図は読める
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "runtime"))
from instantale_modloader import llm, prompts  # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    if ok:
        print("  ok   " + label)
    else:
        FAILURES.append(label)
        print("  FAIL " + label + ((" :: " + repr(detail)) if detail else ""))


def use_tables(index, fixes):
    prompts.reset()
    prompts._DATA["map"] = index
    prompts._DATA["fixes"] = fixes


def req(message, lang="en", manager="conversation_facilitator"):
    return types.SimpleNamespace(message=message, lang=lang, manager_name=manager, structure=None, memo={})


print("[引き直し]")
TABLES = ({"en": {"conversation_facilitator": [("- 売買の提案の場合: 返答を記述。", "- For trade offers: write it.")],
                  "other_fn": [("【クエスト情報】", "[Quest Information]"),
                               ("- 売買の提案の場合: 返答を記述。", "- Trade (other fn)")]}},
          {"en": {"*": {"主人公の外見": "appearance category"},
                  "conversation_facilitator": {"主人公の外見": ["appearance (fn)"]}}})
use_tables(*TABLES)
found = prompts.candidates("- 売買の提案の場合:", "en", "conversation_facilitator")
check("目印そのものが先、地図は頼みの関数が先", found[:3] == ["- 売買の提案の場合:", "- For trade offers: write it.",
                                                   "- Trade (other fn)"], found)
found = prompts.candidates("主人公の外見", "en", "conversation_facilitator")
check("手で直した表は頼みの名前の行が先", found[:3] == ["主人公の外見", "appearance (fn)", "appearance category"], found)
check("日本語では目印だけ（訳の表はゲームの外で空）", prompts.candidates("【クエスト情報】", "ja") == ["【クエスト情報】"])
check("空の目印は候補なし", prompts.candidates("  ", "en") == [])
check("地図に行の全体が同じ物は含む物より先",
      prompts.candidates("【クエスト情報】", "en")[1] == "[Quest Information]")
check("exact では目印を含むだけの行の相手を出さない",
      prompts.candidates("- 売買の提案の場合:", "en", "conversation_facilitator", exact=True) == ["- 売買の提案の場合:"])
check("forms は日本語の目印を外し、ほかの形を含む長い形も外す",
      prompts.forms("【クエスト情報】", "en") == ["[Quest Information]"], prompts.forms("【クエスト情報】", "en"))
use_tables({"en": {"quest_referee_event_evaluate_new": [("- get_item: 品を得る。", "- get_item: gets an item.")],
                   "other_fn": [("- get_item: 品を得る。", "- get_item: other.")]}}, {})
check("頼みの名前が関数の名前と違うときは別名の関数が先（field_event_evaluator）",
      prompts.candidates("- get_item: 品を得る。", "en", "field_event_evaluator")[1] == "- get_item: gets an item.")
use_tables(*TABLES)

print("[行]")
logged = []
saved_log = prompts.__dict__.get("_note_miss")
import instantale_modloader as ml  # noqa: E402
saved_ml_log = ml.log
ml.log = lambda msg, **kw: logged.append(msg)
try:
    game_list = [{"role": "system", "content": "You are GM.\n- For trade offers: write it.\n- other: x"},
                 {"role": "user", "content": "hello"}]
    p = prompts.Prompt(req(game_list), owner="t")
    spot = p.line("- 売買の提案の場合:")
    check("英語の行が見つかる", spot.found and spot.text == "- For trade offers: write it.", spot.text)
    spot.after("  - Always add a price.")
    check("after は次の行", p.messages[0]["content"] == "You are GM.\n- For trade offers: write it.\n  - Always add a price.\n- other: x",
          p.messages[0]["content"])
    check("ゲームの list と dict は書き換えない", game_list[0]["content"].count("\n") == 2 and p.messages is not game_list)
    p.line("- other:").replace("- other: y")
    check("replace は行ごと", p.messages[0]["content"].endswith("- other: y"))
    p.line("You are").before("[Top]")
    check("before は前の行", p.messages[0]["content"].startswith("[Top]\nYou are GM."))
    p.line("hello").append(" world")
    check("append は行の末尾", p.messages[1]["content"] == "hello world")
    miss = p.line("無い目印")
    miss.after("x")
    p.line("無い目印")
    check("見つからなければ何もしない", not miss.found and "x" not in p.messages[0]["content"])
    check("見落としは1回だけ記録して数える", len([m for m in logged if "無い目印" in m]) == 1
          and prompts.misses()[("t", "conversation_facilitator", "en", "無い目印")] == 2, logged)
    check("find は数えない", p.find("また無い") is None and not any("また無い" in m for m in logged))

    print("[節]")
    text = "Intro\n[Quest Information]\n- title: A\n- area: B\n\n[Rules]\n- r1"
    p = prompts.Prompt(req([{"role": "system", "content": text}]), owner="t")
    sec = p.section("【クエスト情報】")
    check("節の中身", sec.text == "- title: A\n- area: B", sec.text)
    sec.append("- note: C")
    check("節の最後の行の次に足す（空行と次の見出しは残す）",
          p.messages[0]["content"] == "Intro\n[Quest Information]\n- title: A\n- area: B\n- note: C\n\n[Rules]\n- r1",
          p.messages[0]["content"])
    p = prompts.Prompt(req([{"role": "system", "content": "【規則】\n- a\n【次】\n- b"}], lang="ja"), owner="t")
    p.section("【規則】").append("- 足した")
    check("日本語の【】の節", p.messages[0]["content"] == "【規則】\n- a\n- 足した\n【次】\n- b", p.messages[0]["content"])
    p = prompts.Prompt(req([{"role": "system", "content": "x\n[Quest Information]\n- t: A"}]), owner="t")
    p.section("【クエスト情報】").append("- n")
    check("最後の節なら本文の末尾", p.messages[0]["content"].endswith("- t: A\n- n"))

    print("[足す]")
    p = prompts.Prompt(req([{"role": "user", "content": "u1"}, {"role": "user", "content": "u2"}]), owner="t")
    check("system が無ければ先頭の user", p.rule("R") and p.messages[0]["content"] == "u1\nR")
    check("同じ文は二度足さない", not p.rule("R"))
    check("append は最後の user", p.append("A") and p.messages[1]["content"] == "u2\nA")
    check("replace は目印の形だけ", p.replace("u2", "U2") and p.messages[1]["content"] == "U2\nA")
    check("append の区切りと削り方を選べる",
          p.append("B", sep="\n\n", strip="\n", unless="B") and p.messages[1]["content"] == "U2\nA\n\nB")
    check("strip=False なら末尾を削らない",
          p.append("C", sep="", strip=False) and p.messages[1]["content"] == "U2\nA\n\nBC")
    check("set は本文を丸ごと差し替える", p.set(0, "X") and p.messages[0]["content"] == "X" and p.changed)
    check("set は範囲の外と文字列でない値を受けない", not p.set(5, "Y") and not p.set(0, None))
    p = prompts.Prompt(req([{"role": "system", "content": "a1 a2"}, {"role": "user", "content": "a3"}]), owner="t")
    check("sub は全部の発言に正規表現を当てて数を返す",
          p.sub(r"a(\d)", r"b\1") == 3 and p.messages[0]["content"] == "b1 b2" and p.messages[1]["content"] == "b3")
    check("sub は role で絞り、count は発言ごとの上限",
          p.sub("b", "c", role="system", count=1) == 1 and p.messages[0]["content"] == "c1 b2"
          and p.messages[1]["content"] == "b3")
    check("each は文字列を返した発言だけ替えて数を返す",
          p.each(lambda text: text.upper() if text.startswith("b") else None) == 1
          and p.messages[1]["content"] == "B3" and p.messages[0]["content"] == "c1 b2")
    check("insert は前に1件差し込む（末尾も可）",
          p.insert(1, "user", "mid") and p.insert(len(p.messages), "user", "end")
          and [m["content"] for m in p.messages] == ["c1 b2", "mid", "B3", "end"])
    check("insert は範囲の外と文字列でない値を受けない", not p.insert(9, "user", "x") and not p.insert(0, "user", None))
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": ""}, {"role": "user", "content": "u"},
            {"role": "assistant", "content": None}]
    p = prompts.Prompt(req(msgs), owner="t")
    seen = []
    check("batch は空でない本文だけを並びで渡し、替わった発言だけ替えて数を返す",
          p.batch(lambda texts: seen.append(list(texts)) or ["s", "U"]) == 1 and seen == [["s", "u"]]
          and [m["content"] for m in p.messages] == ["s", "", "U", None] and msgs[2]["content"] == "u", (seen, p.messages))
    check("batch は role で絞る", p.batch(lambda texts: [t + "!" for t in texts], role="system") == 1
          and p.messages[0]["content"] == "s!" and p.messages[2]["content"] == "U")
    check("batch は None・長さの違う並び・文字列でない要素では替えない",
          p.batch(lambda texts: None) == 0 and p.batch(lambda texts: ["x"]) == 0
          and p.batch(lambda texts: [None, "U"]) == 0 and [m["content"] for m in p.messages] == ["s!", "", "U", None])
    calls = []
    p = prompts.Prompt(req([{"role": "user", "content": ""}]), owner="t")
    check("batch は本文が無ければ fn を呼ばない", p.batch(lambda texts: calls.append(texts)) == 0 and calls == [])
    check("site はプロバイダ名と構造の無い送信の印",
          prompts.Prompt(types.SimpleNamespace(message=[], provider="claude", ns=True), owner="t").site == "claude_ns"
          and prompts.Prompt(types.SimpleNamespace(message=[], provider="openai", ns=False), owner="t").site == "openai"
          and prompts.Prompt(req([]), owner="t").site == "-")
    use_tables({"en": {"conversation_facilitator": [("- 売買: 書く。", "- Trade: write it.")]}}, {})
    p = prompts.Prompt(req([{"role": "user", "content": "x\n- Trade: write it.\ny"}]), owner="t")
    check("replace は目印を含むだけの行の相手では替えない（行全体を消さない）",
          not p.replace("- 売買:", "- 取引:") and p.messages[0]["content"] == "x\n- Trade: write it.\ny")
    check("line は目印を含むだけの行の相手でも引ける", p.line("- 売買:").text == "- Trade: write it.")

    print("[窓口]")
    calls = {}
    saved_on = llm.on_request

    def fake_on_request(owner, ctx, fn=None, **kw):
        calls[owner] = (fn, kw)
    llm.on_request = fake_on_request
    try:
        win = prompts.window("300_x", object(), "conversation_facilitator")

        @win.edit
        def edit(p):
            p.rule("RULE")
        key = "300_x@prompts:conversation_facilitator"
        fn, kw = calls[key]
        check("持ち主ごとの鍵で載る", kw["managers"] == "conversation_facilitator" and kw["after"] is None
              and kw["late"] is False)
        late_win = prompts.window("300_x", object(), "conversation_facilitator", late=True)
        late_win.edit(lambda p: None)
        check("late の窓口は別の鍵で late=True で載る",
              calls["300_x@prompts:late:conversation_facilitator"][1]["late"] is True)
        out = fn(req([{"role": "system", "content": "S"}]))
        check("変えたら messages を返す", out == [{"role": "system", "content": "S\nRULE"}], out)
        check("変えなければ None", fn(req([{"role": "system", "content": "S\nRULE"}])) is None)
        win2 = prompts.window("300_x", object(), ("b", "a"))

        @win2.answer
        def answer(r):
            r.memo["seen"] = True
        fn2, kw2 = calls["300_x@prompts:a,b"]
        r = req([])
        kw2["after"](r)
        check("answer は after に載る", fn2 is None and r.memo.get("seen"))
    finally:
        llm.on_request = saved_on
finally:
    ml.log = saved_ml_log

print("[地図の版]")
prompts.reset()
index, fixes = prompts._tables()
check("配布する地図が読める", "en" in index and any(index["en"].values()) and "en" in fixes)
check("配布する地図の英語に会話の進行がある", "conversation_facilitator" in index["en"], sorted(index["en"])[:5])
saved_read = prompts._read
prompts._read = lambda name: {"format": 999, "parts": {"x": {"f": {"en": [["あ", "a"]]}}}} if name == prompts.MAP_FILE else {}
prompts.reset()
check("知らない版の地図は読まない", prompts._tables()[0] == {})
prompts._read = saved_read
prompts.reset()

if FAILURES:
    print("\nFAILED: {}".format(len(FAILURES)))
    for label in FAILURES:
        print("  - " + label)
    sys.exit(1)
print("\nall ok")
