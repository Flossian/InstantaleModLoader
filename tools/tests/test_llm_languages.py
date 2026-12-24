# -*- coding: utf-8 -*-
"""ローダの LLM の窓口を、言語別のプロンプトのモジュール（`scripts.llm.english` など）に届かせる部品をゲーム抜きで通す。

    python tools/tests/test_llm_languages.py

  定数       … `MANAGER_SEND_TARGETS` と `MANAGER_MODULE` は前のまま。`LANGUAGE_SEND_TARGETS` は言語ごとに同じ並び
  対象の名前 … `target_language` / `language_target` / `base_target` / `language_targets`（読み込み済みのモジュールで
               無いと分かる関数と、日本語用だけ読み込まれた言語を外す）
  今の言語   … `prompt_language`（ru は en の部品）・`output_language`（画面の言語）・`prompt_module`・`resolve_send` が今の言語のモジュールを先に見る。
               `manager()` は日本語用のまま
  日本語だけ … 言語別のモジュールが無い・送信関数が None なら包まない。自分で包む MOD より外側で、当たり方は前のまま
  英語       … 日本語用の送信関数が None で英語用に在れば、窓口に届く。`req.lang` / `req.part`。
               `targets=` の日本語用の名前は英語の同じ部品にも効き、英語の名前なら英語だけ
  作り直し   … ゲームが英語の送信関数を新しい関数で置き直した後、`rearm_watches` で包み直す
  見張り     … 諦めるとき、使われていない言語の送信関数は WARN にしない
  集計       … `wrap_outgoing` は英語の頼みの書き換えを `manager@en` の鍵で数える
  部品       … `items` / `quest_generation` / `guards` / `talk_summary` / `modnpc` の会話の関数は英語の同じ関数にも立つ
               （英語に無い関数・読み込まれていない言語には立てない）。`install` の戻り値は前と同じ中身で、
               言語別の対象は `wrapped_language_targets()` / `Gate.wrapped_also()` で引く
  名指しの包み … `prompt_targets`（読み込まれた言語だけ・英語版に無い関数は1回だけ記録して飛ばす・日本語用の関数をそのまま
               持つ言語は飛ばす）と `wrap_prompt`（日本語用は渡したとおり、ほかは `required=False`。英語のモジュールが無ければ1つだけ）
  出力の言語 … `language_name` / `language_rule` / `add_language_rule` / `for_language`（日本語へ落とさない）。
               `source="en"`（プロンプトを英語で書いた MOD）は英語の文面で、英語では足さない
  第一声     … `arrivals.install_opening` は英語の `conversation_starter` にも立ち、英語の合図の1行目を差し替える。
               日本語用だけなら前と同じ1つ
"""
import os
import sys
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "runtime"))
from instantale_modloader import drift, gates, llm  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print("  {}  {}{}".format("ok  " if ok else "FAIL", name, "  " + str(detail) if not ok and detail else ""))
    if not ok:
        failures.append(name)


JA = "scripts.llm.llm_manager"
EN = "scripts.llm.english.llm_manager"
ZH = "scripts.llm.traditional_chinese.llm_manager"
JA_BATTLE = "scripts.llm.llm_manager_battle"
EN_BATTLE = "scripts.llm.english.llm_manager_battle"
FAKE_MODULES = []


def put_module(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    FAKE_MODULES.append(name)
    return module


def clear_modules():
    for name in FAKE_MODULES:
        sys.modules.pop(name, None)
    del FAKE_MODULES[:]
    for name in list(sys.modules):
        if name.startswith("scripts.llm."):
            sys.modules.pop(name, None)


def set_language(code):
    module = sys.modules.get("scripts.languages") or put_module("scripts.languages")
    module.language = code


class Ctx(object):
    """`wrap` はモジュールの属性を本当に張り替える（後から当てたものが外側）。`resolve` は `sys.modules` を引く。"""
    seq = 0

    def __init__(self):
        Ctx.seq += 1
        self.generation = "lang-{}".format(Ctx.seq)
        self.dead = False
        self._mod = None
        self.wrapped = []
        self.logs = []

    def superseded(self):
        return self.dead

    def resolve(self, target):
        module_name, _, attr = target.partition(":")
        module = sys.modules.get(module_name)
        if module is None:
            raise LookupError(module_name)
        return module, attr, getattr(module, attr, None)

    def log(self, text, level="INFO", **kw):
        self.logs.append((level, text))

    def log_exc(self, text, **kw):
        self.logs.append(("ERROR", text))

    def wrap(self, target, **kw):
        def decorator(fn):
            module_name, _, attr = target.partition(":")
            if sys.modules.get(module_name) is None or "." in attr:
                # 読み込まれていないモジュール・クラスのメソッドは名前だけ控える（items の画面の関数など）
                self.wrapped.append(target)
                return fn
            module, attr, current = self.resolve(target)

            def wrapper(*args, **kwargs):
                return fn(current, *args, **kwargs)
            # ローダのラッパと同じく素の関数をたどれるようにする（`modnpc` は素の関数の署名で引数を名前に開く）
            wrapper.__original__ = getattr(current, "__original__", current)
            setattr(module, attr, wrapper)
            self.wrapped.append(target)
            return fn
        return decorator


SENT = []


def make_send(tag):
    def send(manager_name, message, structure=None, **kw):
        SENT.append((tag, manager_name, message, structure))
        return {"from": tag}
    return send


def make_send_ns(tag):
    def send(manager_name, message, **kw):
        SENT.append((tag, manager_name, message, None))
        return "text"
    return send


def senders(prefix, tag, present=True):
    """部品のモジュールを4つ作る。present が偽なら送信関数は None（使われていない言語の形）。"""
    for part in llm.LANGUAGE_PARTS:
        attrs = {"send_request": make_send("{}:{}".format(tag, part)) if present else None}
        if part != "llm_manager_character_create":
            attrs["send_request_with_no_structure"] = make_send_ns("{}:{}_ns".format(tag, part)) if present else None
        put_module("{}.{}".format(prefix, part), **attrs)


# ================================================================ 定数
print("[定数]")
check("MANAGER_SEND_TARGETS は前のまま", llm.MANAGER_SEND_TARGETS == (
    ("scripts.llm.llm_manager:send_request", False),
    ("scripts.llm.llm_manager:send_request_with_no_structure", True),
    ("scripts.llm.llm_manager_battle:send_request", False),
    ("scripts.llm.llm_manager_battle:send_request_with_no_structure", True),
    ("scripts.llm.llm_manager_world_generate:send_request", False),
    ("scripts.llm.llm_manager_world_generate:send_request_with_no_structure", True),
    ("scripts.llm.llm_manager_character_create:send_request", False)))
check("MANAGER_MODULE は前のまま", llm.MANAGER_MODULE == JA)
check("LANGUAGE_SEND_TARGETS は言語ごとに同じ並び",
      len(llm.LANGUAGE_SEND_TARGETS) == len(llm.PROMPT_PACKAGES) * len(llm.MANAGER_SEND_TARGETS)
      and llm.LANGUAGE_SEND_TARGETS[:7] == tuple(
          (target.replace("scripts.llm.", "scripts.llm.english.", 1), ns) for target, ns in llm.MANAGER_SEND_TARGETS),
      llm.LANGUAGE_SEND_TARGETS[:3])
check("all_send_targets は日本語用が先", llm.all_send_targets() == llm.MANAGER_SEND_TARGETS + llm.LANGUAGE_SEND_TARGETS)
check("send_targets は日本語用の名前だけ", all(target.startswith("scripts.llm.llm_manager")
                                            for target in llm.send_targets()))

# ================================================================ 対象の名前
print("[対象の名前]")
clear_modules()
check("target_language", llm.target_language(JA + ":conversation_starter") == "ja"
      and llm.target_language(EN_BATTLE + ":referee_npc") == "en"
      and llm.target_language(ZH + ":send_request") == "zh-Hant"
      and llm.target_language("scripts.llm.llm_manager_free_facility:x") is None
      and llm.target_language("__main__:InstantaleApp.add_text") is None
      and llm.target_language("scripts.llm.llm_manager") is None)
check("language_target と base_target",
      llm.language_target(JA + ":conversation_starter", "en") == EN + ":conversation_starter"
      and llm.language_target(EN + ":conversation_starter", "ja") == JA + ":conversation_starter"
      and llm.language_target(JA + ":x", "ru") is None
      and llm.base_target(EN_BATTLE + ":send_request") == JA_BATTLE + ":send_request"
      and llm.base_target(JA + ":x") == JA + ":x" and llm.base_target("__main__:x") is None)
check("どれも読み込まれていなければ空（日本語用の保留の当て直しでそろえる）",
      llm.language_targets(JA + ":conversation_starter") == (), llm.language_targets(JA + ":conversation_starter"))
put_module(JA, conversation_starter=lambda: None, quest_referee=lambda: None)
put_module(EN, conversation_starter=lambda: None)
check("読み込まれた言語だけ（繁体字は外す）", llm.language_targets(JA + ":conversation_starter")
      == (EN + ":conversation_starter",), llm.language_targets(JA + ":conversation_starter"))
check("英語版に無い関数は外す", llm.language_targets(JA + ":quest_referee") == ())
check("languages で絞る", llm.language_targets(JA + ":conversation_starter", languages=("zh-Hant",)) == ())
check("言語別の部品でなければ空", llm.language_targets("__main__:InstantaleApp.add_text") == ())

# ================================================================ 今の言語
print("[今の言語]")
clear_modules()
put_module(JA, send_request_with_no_structure=None, send_request=None)
english = put_module(EN, send_request_with_no_structure=make_send_ns("en:ask"), send_request=make_send("en:ask"))
set_language("ja")
check("ja は ja", llm.prompt_language() == "ja" and llm.prompt_module() is sys.modules[JA])
set_language("en")
check("en は en", llm.prompt_language() == "en" and llm.prompt_module() is english
      and llm.prompt_module("llm_manager", "ja") is sys.modules[JA])
check("manager() は日本語用のまま", llm.manager() is sys.modules[JA])
set_language("ru")
check("ru は english の部品", llm.prompt_language() == "en" and llm.prompt_module() is english)
check("ru の出力の言語は ru", llm.output_language() == "ru" and "ロシア語" in llm.language_rule())
found, where = llm.resolve_send()
check("ru の resolve_send も英語の llm_manager", where == EN, where)
set_language("xx")
check("知らない言語は en の部品", llm.prompt_language() == "en")
set_language("zh-Hant")
check("zh-Hant のモジュールが未読み込みなら None", llm.prompt_language() == "zh-Hant" and llm.prompt_module() is None)
try:
    llm.prompt_module("llm_manager_free_facility")
    check("知らない部品は ValueError", False)
except ValueError:
    check("知らない部品は ValueError", True)
set_language("en")
found, where = llm.resolve_send()
check("英語表示の resolve_send は英語の llm_manager", found is english.send_request_with_no_structure
      and where == EN, where)
sys.modules[JA].send_request_with_no_structure = make_send_ns("ja:ask")
set_language("ja")
found, where = llm.resolve_send()
check("日本語表示の resolve_send は日本語用", found is sys.modules[JA].send_request_with_no_structure and where == JA, where)

# ================================================================ 日本語だけ
print("[日本語だけ]")
clear_modules()
set_language("ja")
senders("scripts.llm", "ja")
llm.reset_requests()
gates.defer_outermost(False)
ctx = Ctx()
mod_seen = []


def mod_own(orig, *args, **kwargs):
    """自分で送り口を包む MOD。窓口より内側に居る。"""
    mod_seen.append(args[1][0]["content"])
    return orig(*args, **kwargs)


ctx.wrap(JA + ":send_request")(mod_own)
order = []
llm.on_request("300_old", ctx, lambda req: (order.append(("old", req.lang, req.part)),
                                            llm.edit_turn(req.message, lambda t: t + "+old"))[1])
llm.on_request("301_new", ctx, lambda req: (order.append(("new", req.lang, req.part)),
                                            llm.edit_turn(req.message, lambda t: t + "+new"))[1])
check("on_request が立てた後は1つの世代に1回", llm.install_requests(ctx) is False)
check("日本語用の7つだけを包む（言語別のモジュールが無い）",
      sorted(set(ctx.wrapped) - {JA + ":send_request"}) == sorted(t for t, _ns in llm.MANAGER_SEND_TARGETS
                                                                   if t != JA + ":send_request")
      and ctx.wrapped.count(JA + ":send_request") == 2, ctx.wrapped)
SENT.clear()
result = sys.modules[JA].send_request("talk", [{"role": "system", "content": "S"}], dict)
check("fn は新しい順・自分で包む MOD より外側", order == [("new", "ja", JA + ":send_request"),
                                                         ("old", "ja", JA + ":send_request")]
      and mod_seen == ["S+new+old"] and SENT[-1][2][0]["content"] == "S+new+old" and result == {"from": "ja:llm_manager"},
      (order, mod_seen, SENT[-1:]))
ctx.dead = True

# late の段と送信中の頼み（1.24.0）
clear_modules()
senders("scripts.llm", "ja")
llm.reset_requests()
ctx = Ctx()
inner_seen = []


def mod_inner(orig, *args, **kwargs):
    """送り口の内側（wrap_outgoing の層に当たる）。送っている頼みが引ける。"""
    got = llm.current_request()
    inner_seen.append((got.manager_name if got else None, llm.request_language()))
    return orig(*args, **kwargs)


ctx.wrap(JA + ":send_request")(mod_inner)
llm.on_request("300_late_old", ctx, lambda req: llm.edit_turn(req.message, lambda t: t + "+late_old"), late=True)
llm.on_request("301_plain", ctx, lambda req: llm.edit_turn(req.message, lambda t: t + "+plain"))
llm.on_request("302_late_new", ctx, lambda req: llm.edit_turn(req.message, lambda t: t + "+late_new"), late=True)
llm.on_request("303_plain_new", ctx, lambda req: llm.edit_turn(req.message, lambda t: t + "+plain_new"))
SENT.clear()
sys.modules[JA].send_request("talk", [{"role": "system", "content": "S"}], dict)
check("late の登録は、そうでない登録の後に新しい順で呼ぶ",
      SENT[-1][2][0]["content"] == "S+plain_new+plain+late_new+late_old", SENT[-1:])
check("送り口の内側で送っている頼みと言語が引ける", inner_seen == [("talk", "ja")], inner_seen)
check("送り口の外では頼みが無く、言語は prompt_language", llm.current_request() is None
      and llm.request_language() == llm.prompt_language())
after_order = []
for name, extra in (("310_a", {}), ("311_b", {}), ("312_first", {"first": True})):
    llm.on_request(name, ctx, managers="after_only", after=lambda req, name=name: after_order.append(name), **extra)
sys.modules[JA].send_request("after_only", [{"role": "system", "content": "S"}], dict)
check("after は登録の古い順。first の登録はそれより先", after_order == ["312_first", "310_a", "311_b"], after_order)
ctx.dead = True

# 言語別のモジュールは読み込まれているが送信関数が None（日本語表示で使われない言語の形）
clear_modules()
senders("scripts.llm", "ja")
senders("scripts.llm.english", "en", present=False)
llm.reset_requests()
ctx = Ctx()
llm.on_request("300_old", ctx, lambda req: order.append(req.lang))
llm.install_requests(ctx)
check("送信関数が None の言語は包まない", sorted(ctx.wrapped) == sorted(t for t, _ns in llm.MANAGER_SEND_TARGETS),
      ctx.wrapped)
ctx.dead = True

# ================================================================ 英語
print("[英語]")
clear_modules()
set_language("en")
senders("scripts.llm", "ja", present=False)
senders("scripts.llm.english", "en")
llm.reset_requests()
ctx = Ctx()
seen = []
llm.on_request("300_all", ctx, lambda req: seen.append(("all", req.lang, req.part, req.target, req.ns)))
llm.on_request("301_battle", ctx, lambda req: seen.append(("battle", req.target)),
               targets=llm.send_targets("llm_manager_battle"))
llm.on_request("302_en_only", ctx, lambda req: seen.append(("en_only", req.target)),
               targets=(EN + ":send_request",))
llm.on_request("303_after", ctx, after=lambda req: seen.append(("after", req.result)))
llm.install_requests(ctx)
check("英語の送信関数を包む", sorted(ctx.wrapped) == sorted(t for t, _ns in llm.LANGUAGE_SEND_TARGETS
                                                        if t.startswith("scripts.llm.english.")), ctx.wrapped)
SENT.clear()
sys.modules[EN].send_request("conversation_facilitator", [{"role": "user", "content": "u"}], dict)
check("窓口に届く・req.lang と req.part", ("all", "en", JA + ":send_request", EN + ":send_request", False) in seen
      and ("en_only", EN + ":send_request") in seen and ("after", {"from": "en:llm_manager"}) in seen
      and not any(row[0] == "battle" for row in seen), seen)
seen.clear()
sys.modules[EN_BATTLE].send_request_with_no_structure("referee_npc", [{"role": "user", "content": "u"}])
check("targets= の日本語用の名前は英語の同じ部品にも効く・英語の名前は英語のその送り口だけ",
      ("battle", EN_BATTLE + ":send_request_with_no_structure") in seen
      and not any(row[0] == "en_only" for row in seen)
      and seen[-1] == ("after", "text"), seen)
try:
    llm.on_request("309_bad", ctx, lambda req: None, targets=("scripts.llm.english.llm_manager:nowhere",))
    check("知らない名前は登録で投げる", False)
except ValueError:
    check("知らない名前は登録で投げる", True)

# ================================================================ 作り直し
print("[作り直し]")
seen.clear()
fresh = make_send("en:rebuilt")
sys.modules[EN].send_request = fresh          # ゲームが「開始する」で置き直した
sys.modules[EN].send_request("talk", [{"role": "user", "content": "u"}], dict)
check("置き直した直後は窓口を通らない", seen == [], seen)
again = llm.rearm_watches(ctx)
sys.modules[EN].send_request("talk", [{"role": "user", "content": "u"}], dict)
check("rearm_watches で英語も包み直す", again >= 1 and sys.modules[EN].send_request is not fresh
      and any(row[0] == "all" and row[1] == "en" for row in seen), (again, seen))
check("包み直しの1行が残る", any("rebuilt the senders" in text for _level, text in ctx.logs), ctx.logs[-3:])
ctx.dead = True

# ================================================================ 見張り
print("[見張り]")
saved = (llm.ALIAS_WATCH_SECONDS, llm.ALIAS_POLL_SECONDS)
llm.ALIAS_WATCH_SECONDS, llm.ALIAS_POLL_SECONDS = 0.2, 0.05
try:
    clear_modules()
    senders("scripts.llm", "ja", present=False)
    senders("scripts.llm.english", "en")
    wctx = Ctx()
    llm.watch_aliases(wctx, [t for t, _ns in llm.all_send_targets()], lambda target: wctx.wrap(target)(
        lambda orig, *a, **k: orig(*a, **k)), label="lang watch")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not any("stopped watching" in text for _l, text in wctx.logs):
        time.sleep(0.05)
    warns = [text for level, text in wctx.logs if level == "WARN"]
    quiet = [text for level, text in wctx.logs if "not used in this display language" in text]
    check("使われていない言語の送信関数は WARN にしない", not warns and quiet
          and JA + ":send_request" in quiet[0] and ZH + ":send_request" in quiet[0], (warns, quiet))
    wctx.dead = True

    clear_modules()
    senders("scripts.llm", "ja", present=False)
    wctx = Ctx()
    llm.watch_aliases(wctx, [t for t, _ns in llm.all_send_targets()], lambda target: wctx.wrap(target)(
        lambda orig, *a, **k: orig(*a, **k)), label="lang watch 2")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not any("gave up" in text for _l, text in wctx.logs):
        time.sleep(0.05)
    warns = [text for level, text in wctx.logs if level == "WARN"]
    check("どの言語にも当たらなければ日本語用は前と同じく WARN", len(warns) == 1
          and JA + ":send_request" in warns[0] and EN + ":send_request" not in warns[0], warns)
    wctx.dead = True
finally:
    llm.ALIAS_WATCH_SECONDS, llm.ALIAS_POLL_SECONDS = saved

# ================================================================ 貸し借り
print("[貸し借り]")
clear_modules()
senders("scripts.llm", "ja", present=False)
senders("scripts.llm.english", "en")
set_language("en")
ja_mod, en_mod = sys.modules[JA], sys.modules[EN]
with llm.lend_senders("llm_manager") as lent:
    inside = (ja_mod.send_request, ja_mod.send_request_with_no_structure, llm.lending())
    with llm.lend_senders("llm_manager"):
        nested = ja_mod.send_request
check("囲みの間は日本語用に英語の送信関数を貸す", lent is ja_mod and inside[0] is en_mod.send_request
      and inside[1] is en_mod.send_request_with_no_structure and inside[2], inside)
check("同じスレッドの入れ子は通す", nested is en_mod.send_request)
check("抜けたら元の None に戻し、旗も下ろす", ja_mod.send_request is None
      and ja_mod.send_request_with_no_structure is None and not llm.lending())
try:
    with llm.lend_senders("llm_manager", "en"):
        ja_mod.send_request = "rebuilt"           # 間に何かが入った
        raise RuntimeError("boom")
except RuntimeError:
    pass
check("投げても、間に何が入っていても元の値へ戻す", ja_mod.send_request is None and not llm.lending())
battle_before = sys.modules[JA_BATTLE].send_request
with llm.lend_senders("llm_manager"):
    check("ほかの部品には触らない", sys.modules[JA_BATTLE].send_request is battle_before)
with llm.lend_senders("llm_manager", "ja"):
    check("日本語なら何も貸さない", ja_mod.send_request is None and not llm.lending())
with llm.lend_senders("llm_manager", "zh-Hant"):
    check("読み込まれていない言語なら何も貸さない", ja_mod.send_request is None and not llm.lending())
try:
    llm.lend_senders("llm_manager_free_facility")
    check("知らない部品の名前は ValueError", False)
except ValueError:
    check("知らない部品の名前は ValueError", True)

saved = (llm.ALIAS_WATCH_SECONDS, llm.ALIAS_POLL_SECONDS)
llm.ALIAS_WATCH_SECONDS, llm.ALIAS_POLL_SECONDS = 3.0, 0.02
try:
    wctx = Ctx()
    llm.watch_aliases(wctx, [t for t, _ns in llm.all_send_targets()], lambda target: wctx.wrap(target)(
        lambda orig, *a, **k: orig(*a, **k)), label="lend watch")
    armed_before = list(wctx.wrapped)
    with llm.lend_senders("llm_manager"):
        time.sleep(0.3)                         # 見張りが何周もする
        lent_value = ja_mod.send_request
    time.sleep(0.2)
    late = [text for _level, text in wctx.logs if "late-armed" in text]
    check("貸している間、見張りは日本語用の名前を包まない", lent_value is en_mod.send_request
          and not [t for t in wctx.wrapped[len(armed_before):] if t.startswith(JA + ":")] and not late,
          (wctx.wrapped[len(armed_before):], late))
    check("貸した後も英語の送信関数は見張りが包んだ1枚のまま", JA + ":send_request" not in wctx.wrapped
          and en_mod.send_request is lent_value, wctx.wrapped)
    wctx.dead = True
finally:
    llm.ALIAS_WATCH_SECONDS, llm.ALIAS_POLL_SECONDS = saved

print("[借りた頼み]")
clear_modules()
set_language("en")
senders("scripts.llm", "ja", present=False)
senders("scripts.llm.english", "en")
llm.reset_requests()
ctx = Ctx()
seen = []
llm.on_request("300_all", ctx, lambda req: seen.append((req.lang, req.send_lang, req.borrowed)))
llm.install_requests(ctx)
ja_mod, en_mod = sys.modules[JA], sys.modules[EN]
en_mod.send_request("talk", [{"role": "user", "content": "u"}], dict)
check("英語の関数の頼みは本文も送り口も英語", seen == [("en", "en", False)], seen)
seen.clear()
with llm.lend_senders("llm_manager"):
    check("囲みの中は lending_here() が真", llm.lending_here())
    ja_mod.send_request("talk", [{"role": "user", "content": "u"}], dict)
    other = threading.Thread(target=lambda: en_mod.send_request("talk", [{"role": "user", "content": "u"}], dict))
    other.start()
    other.join()
check("借りた関数の頼みは本文が日本語・送り口が英語", seen[0] == ("ja", "en", True), seen)
check("囲みの外のスレッドの頼みは借りた頼みと見ない", seen[1:] == [("en", "en", False)], seen)
check("抜けたら lending_here() は偽", not llm.lending_here())
ctx.dead = True

# ================================================================ 集計
print("[集計]")
clear_modules()
senders("scripts.llm", "ja", present=False)
senders("scripts.llm.english", "en")
put_module("scripts.llm.request_llm_inference_claude", send_request=lambda *a, **k: None)
noted = []
saved_note = drift.note_rewrite
drift.note_rewrite = lambda label, manager, changed: noted.append((label, manager, changed))
try:
    octx = Ctx()
    llm.wrap_outgoing(octx, lambda texts, site: None, label="lang rewrite", local=False)
    sys.modules[EN].send_request("talk", [{"role": "user", "content": "u"}], dict)
    check("英語の頼みは manager@en で数える", noted == [("lang rewrite", "talk@en", False)], noted)
    octx.dead = True
finally:
    drift.note_rewrite = saved_note

# ================================================================ ローダの部品
print("[ローダの部品]")
from instantale_modloader import guards, modnpc, quest_generation, talk_summary  # noqa: E402

clear_modules()
calls = []
put_module("scripts.llm.llm_manager_world_generate", random_quest_generator=lambda *a, **k: calls.append(("ja", a, k)))
put_module("scripts.llm.english.llm_manager_world_generate",
           random_quest_generator=lambda *a, **k: calls.append(("en", a, k)) or "quest")
MISSING_SITE = "conversation_recruitment_negotiator"      # 英語に無い関数の代わり（検査用）
put_module(JA, guard_npc_generator=lambda *a, **k: None, send_request=make_send("ja"),
           **{name: (lambda *a, **k: None) for name in modnpc.CONVERSATION_SITES})
put_module(EN, guard_npc_generator=lambda *a, **k: None, send_request=make_send("en"),
           **{name: (lambda *a, **k: None) for name in modnpc.CONVERSATION_SITES if name != MISSING_SITE})
pctx = Ctx()
from instantale_modloader import items  # noqa: E402
gates.reset_all()
sys.modules[JA].master_ai_item_generate = lambda *a, **k: {}
sys.modules[EN].master_ai_item_generate = lambda *a, **k: {}
items.on_made(pctx, lambda call: None, owner="lang_items")
check("items.install の戻り値は前と同じ中身", items.install(pctx) == list(items.TARGETS.values()))
check("items.wrapped_language_targets で言語別の対象を引く",
      items.wrapped_language_targets() == [EN + ":master_ai_item_generate"]
      and EN + ":master_ai_item_generate" in pctx.wrapped, items.wrapped_language_targets())
check("Gate.wrapped_also と Gate.targets", items.GATES[items.MASTER_ITEM].wrapped_also() == [EN + ":master_ai_item_generate"]
      and items.GATES[items.MASTER_ITEM].targets() == [JA + ":master_ai_item_generate", EN + ":master_ai_item_generate"]
      and items.GATES[items.MASTER_ITEM].installed()["targets"] == [JA + ":master_ai_item_generate"])
gates.reset_all()
quest_generation.reset()
quest_generation.install(pctx)
check("quest_generation は英語の生成にも立つ", "scripts.llm.english.llm_manager_world_generate:random_quest_generator"
      in pctx.wrapped and "scripts.llm.traditional_chinese.llm_manager_world_generate:random_quest_generator"
      not in pctx.wrapped, pctx.wrapped)
quest_generation.offer("325_x", pctx, brief="+brief", difficulty=9)
got = sys.modules["scripts.llm.english.llm_manager_world_generate"].random_quest_generator(
    "w", "s", "o", "d", "area", 3)
check("英語の生成にも brief と難易度が渡る", got == "quest" and calls[-1][0] == "en"
      and calls[-1][1][4] == "area+brief" and calls[-1][1][5] == 9, calls[-1:])
guards.reset()
got = guards.install(pctx)
check("guards は英語の衛兵の生成にも立つ（戻り値は前と同じ中身）", EN + ":guard_npc_generator" in pctx.wrapped
      and got == [guards.START_TARGET, guards.DESCRIPTION_TARGET, guards.ENEMY_TARGET]
      and guards.wrapped_language_targets() == [EN + ":guard_npc_generator"], (got, guards.wrapped_language_targets()))
talk_summary.reset()
got = talk_summary.install(pctx)
check("talk_summary は英語の要約の関数と送信関数にも立つ（戻り値は前と同じ中身）", EN + ":send_request" in pctx.wrapped
      and EN + ":conversation_resolver" in pctx.wrapped
      and got == [talk_summary.RESOLVER_TARGET, talk_summary.SEND_TARGET]
      and EN + ":conversation_resolver" in talk_summary.wrapped_language_targets()
      and EN + ":send_request" in talk_summary.wrapped_language_targets(), (got, talk_summary.wrapped_language_targets()))
before = len(pctx.wrapped)
for name in modnpc.CONVERSATION_SITES:
    for each in (JA + ":" + name,) + llm.language_targets(JA + ":" + name):
        modnpc._wrap_prompt(pctx, each, name, None)
check("modnpc の会話の関数の言語別の対象（英語に無いものは外す）",
      EN + ":conversation_starter" in pctx.wrapped[before:]
      and EN + ":" + MISSING_SITE not in pctx.wrapped[before:]
      and len(pctx.wrapped) - before == 2 * len(modnpc.CONVERSATION_SITES) - 1, pctx.wrapped[before:])
pctx.dead = True
quest_generation.reset()
guards.reset()
talk_summary.reset()

# 層と相乗りの関数に渡る辞書のプロンプトの言語（包んだ関数のモジュールの言語。画面の言語ではない）
set_language("ja")
seen = []
partner = types.SimpleNamespace(profile="素性", name="相手")
fake_app = types.SimpleNamespace()
for module in (JA, EN):
    setattr(sys.modules[module], "conversation_starter",
            lambda messages=None, character_instance=None, _m=module: _m)
    setattr(sys.modules[module], "conversation_resolver",
            lambda summary=None, messages=None, structure=None, character_instance=None, _m=module: _m)
saved = (modnpc.ui.find_app, modnpc.npc_id_of, talk_summary.ui.find_app, talk_summary.npc_id_of)
lctx = Ctx()
try:
    modnpc.ui.find_app = talk_summary.ui.find_app = lambda: fake_app
    modnpc.npc_id_of = talk_summary.npc_id_of = lambda app, character: "7"
    modnpc.register("lang_test", modnpc.ANY, notes=lambda info: seen.append(("notes", info.get("lang"))) or None,
                    prompt=lambda info: seen.append(("prompt", info.get("lang"))))
    for target in (JA + ":conversation_starter", EN + ":conversation_starter"):
        modnpc._wrap_prompt(lctx, target, "conversation_starter", None)
    sys.modules[EN].conversation_starter(messages=[], character_instance=partner)
    sys.modules[JA].conversation_starter(messages=[], character_instance=partner)
    check("modnpc の prompt と notes の info に言語（英語のモジュールは en・日本語用は ja）",
          seen == [("prompt", "en"), ("notes", "en"), ("prompt", "ja"), ("notes", "ja")], seen)
    modnpc.unregister("lang_test")
    talk_summary.reset()
    del seen[:]
    talk_summary.ride("lang_test", lctx, lambda talk: seen.append(talk.get("lang")), lambda talk, answer: None,
                      {"x": int})
    talk_summary.install(lctx)
    sys.modules[EN].conversation_resolver("s", [], None, partner)
    sys.modules[JA].conversation_resolver("s", [], None, partner)
    check("talk_summary の talk に言語（英語の要約は en・日本語用は ja）", seen == ["en", "ja"], seen)
finally:
    modnpc.ui.find_app, modnpc.npc_id_of, talk_summary.ui.find_app, talk_summary.npc_id_of = saved
    lctx.dead = True
    modnpc.unregister("lang_test")
    talk_summary.reset()

# ================================================================ 名指しの包み
print("[名指しの包み]")
import instantale_modloader as ml  # noqa: E402

clear_modules()
set_language("ja")
llm._SKIPPED_PROMPTS.clear()
logged = []
saved_log = ml.log
ml.log = lambda text, **kw: logged.append(text)
try:
    shared = lambda *a, **k: "shared"      # noqa: E731
    put_module(JA, narrator=lambda *a, **k: "ja", colosseum_enemy_generator=lambda *a, **k: "ja",
               helper=shared)
    put_module(EN, narrator=lambda *a, **k: "en", helper=shared)
    check("prompt_targets は日本語用が先・読み込まれた言語だけ",
          llm.prompt_targets(JA + ":narrator") == (JA + ":narrator", EN + ":narrator"),
          llm.prompt_targets(JA + ":narrator"))
    check("英語の名前を渡しても日本語用が先", llm.prompt_targets(EN + ":narrator") == (JA + ":narrator", EN + ":narrator"))
    check("英語版に無い関数は飛ばす", llm.prompt_targets(JA + ":colosseum_enemy_generator") == (JA + ":colosseum_enemy_generator",))
    llm.prompt_targets(JA + ":colosseum_enemy_generator")
    check("飛ばした名前は1回だけ記録する", len([t for t in logged if "colosseum_enemy_generator" in t]) == 1
          and "not in the en prompts" in logged[0], logged)
    check("日本語用の関数をそのまま持つ言語は飛ばす（別名の張り替えで届く）",
          llm.prompt_targets(JA + ":helper") == (JA + ":helper",), llm.prompt_targets(JA + ":helper"))
    check("言語別の部品でなければそのまま", llm.prompt_targets("__main__:InstantaleApp.add_text")
          == ("__main__:InstantaleApp.add_text",) and llm.prompt_targets(None) == ())

    class KwCtx(Ctx):
        def __init__(self):
            Ctx.__init__(self)
            self.kws = []

        def wrap(self, target, **kw):
            self.kws.append((target, dict(kw)))
            return Ctx.wrap(self, target, **kw)

    kctx = KwCtx()
    heard = []

    @llm.wrap_prompt(kctx, JA + ":narrator", safe=True)
    def narrator(orig, *args, **kwargs):
        heard.append(orig())
        return orig() + "+mod"

    check("wrap_prompt は関数そのものを返す", callable(narrator) and narrator.__name__ == "narrator")
    check("wrap_prompt は日本語用を渡したとおり・英語は required=False で包む",
          kctx.kws == [(JA + ":narrator", {"safe": True}), (EN + ":narrator", {"safe": True, "required": False})],
          kctx.kws)
    check("英語の関数の呼び出しも包みを通る", sys.modules[EN].narrator() == "en+mod" and sys.modules[JA].narrator() == "ja+mod"
          and heard == ["en", "ja"], heard)
    kctx.dead = True

    # 日本語用だけが読み込まれている（英語のモジュールが無い）ときは ctx.wrap と同じ1つだけ
    clear_modules()
    put_module(JA, narrator=lambda *a, **k: "ja")
    kctx = KwCtx()
    llm.wrap_prompt(kctx, JA + ":narrator")(lambda orig, *a, **k: orig())
    check("英語のモジュールが無ければ日本語用だけを包む", kctx.kws == [(JA + ":narrator", {})], kctx.kws)
    kctx.dead = True
finally:
    ml.log = saved_log

# ================================================================ 出力の言語
print("[出力の言語]")
set_language("ja")
check("language_name", llm.language_name() == "日本語" and llm.language_name("en") == "英語"
      and llm.language_name("zh-Hant") == "繁体字中国語" and llm.language_name("xx") == llm.LANGUAGE_NAME_FALLBACK)
check("language_rule は日本語なら空", llm.language_rule() == "" and llm.language_rule("ja") == "")
check("language_rule は言語の名前を埋める", llm.language_rule("en") == llm.LANGUAGE_RULE.format(language="英語"))
message = [{"role": "system", "content": "SYS\n"}, {"role": "user", "content": "U"}]
check("add_language_rule は日本語ならそのまま", llm.add_language_rule(message) is message)
set_language("en")
check("省けば prompt_language", llm.language_name() == "英語" and llm.language_rule() == llm.language_rule("en"))
added = llm.add_language_rule(message)
check("add_language_rule は先頭の system の末尾に1行足した写し",
      added is not message and added[0]["content"] == "SYS\n" + llm.language_rule("en")
      and message[0]["content"] == "SYS\n" and added[1] is message[1], added)
check("add_language_rule は二重に足さない", llm.add_language_rule(added) is added)
only_user = [{"role": "user", "content": "U"}]
check("system が無ければ先頭の user", llm.add_language_rule(only_user)[0]["content"] == "U\n" + llm.language_rule("en"))
check("足す先が無ければそのまま", llm.add_language_rule("text") == "text" and llm.add_language_rule([]) == [])
table = {"ja": "目印", "en": "MARK"}
check("for_language は今の言語", llm.for_language(table) == "MARK" and llm.for_language(table, "ja") == "目印")
check("for_language は日本語へ落とさない", llm.for_language({"ja": "目印"}) is None
      and llm.for_language(table, "zh-Hant") is None and llm.for_language("x") is None)
check("for_language の fallback: 行が無ければその言語の行",
      llm.for_language(table, "zh-Hant", fallback="ja") == "目印"
      and llm.for_language({"ja": "目印"}, fallback="ja") == "目印"
      and llm.for_language(table, fallback="ja") == "MARK"
      and llm.for_language({"en": "MARK"}, "ru", fallback="ja") is None
      and llm.for_language("x", fallback="ja") is None)
check("for_language の fallback: 値が None の行は無いものとして落とす",
      llm.for_language({"ja": 1, "en": None}, "en", fallback="ja") == 1
      and llm.for_language({"ja": 1, "en": 0}, "en", fallback="ja") == 0)
check("LANGUAGE_RULE: 入力の名前と id は写し、新しく書く文と名前だけをその言語で",
      "そのまま写す" in llm.LANGUAGE_RULE and "新しく作る名前" in llm.LANGUAGE_RULE
      and llm.LANGUAGE_RULE.count("{language}") == 1 and "\n" not in llm.LANGUAGE_RULE, llm.LANGUAGE_RULE)
# プロンプトを英語で書いた MOD（source="en"）
check("source=en: 英語では空", llm.language_rule(source="en") == "" and llm.add_language_rule(message, source="en") is message)
set_language("ja")
check("source=en: 日本語では英語の文面で日本語を指示",
      llm.language_rule(source="en") == llm.LANGUAGE_RULE_EN.format(language="Japanese"), llm.language_rule(source="en"))
check("source=en: 名前は英語", llm.language_name("zh-Hant", source="en") == "Traditional Chinese"
      and llm.language_name("xx", source="en") == llm.LANGUAGE_NAME_FALLBACK_EN)
check("source=en: add_language_rule も同じ指示",
      llm.add_language_rule(message, source="en")[0]["content"] == "SYS\n" + llm.language_rule(source="en"))
check("source を省く・空なら日本語の原文のまま", llm.language_rule() == "" and llm.language_rule(source="") == ""
      and llm.language_rule("en", source=None) == llm.LANGUAGE_RULE.format(language="英語"))
check("LANGUAGE_RULE_EN は1行で埋め所が1つ",
      llm.LANGUAGE_RULE_EN.count("{language}") == 1 and "\n" not in llm.LANGUAGE_RULE_EN)
set_language("ja")

# ================================================================ 第一声
print("[第一声]")
from instantale_modloader import arrivals  # noqa: E402

clear_modules()
gates.defer_outermost(False)
arrivals.reset()
spoken = []


def starter(tag):
    def conversation_starter(messages, *args, **kwargs):
        spoken.append((tag, messages[-1]["content"]))
        return tag
    return conversation_starter


put_module(JA, conversation_starter=starter("ja"))
octx = Ctx()
check("日本語用だけなら1つだけ包む", arrivals.install_opening(octx) == [arrivals.OPENING_TARGET]
      and octx.wrapped == [arrivals.OPENING_TARGET] and arrivals.opening_language_targets() == [], octx.wrapped)
octx.dead = True
arrivals.reset()
put_module(EN, conversation_starter=starter("en"))
octx = Ctx()
lines = []
check("install_opening の戻り値は前と同じ中身", arrivals.install_opening(octx, lines.append) == [arrivals.OPENING_TARGET])
check("英語の conversation_starter にも立てる", octx.wrapped == [arrivals.OPENING_TARGET, EN + ":conversation_starter"]
      and arrivals.opening_language_targets() == [EN + ":conversation_starter"]
      and EN + ":conversation_starter" in lines[-1], (octx.wrapped, lines))
partner = types.SimpleNamespace(id=7)
arrivals.opening(None, "300_x", 7, "<Situation: X spoke first>", keep_rest=True)
sys.modules[EN].conversation_starter([{"role": "user", "content": "<Action: Talk>"}], None, None, partner)
check("英語の合図の1行目を差し替える", spoken[-1] == ("en", "<Situation: X spoke first>"), spoken)
langs = []


def opening_text(call):
    langs.append(call.lang)
    return "EN" if call.lang == "en" else "JA"


arrivals.opening(None, "300_x", 7, opening_text)
sys.modules[EN].conversation_starter([{"role": "user", "content": "<Action: Talk>"}], None, None, partner)
arrivals.opening(None, "300_x", 7, opening_text)
sys.modules[JA].conversation_starter([{"role": "user", "content": "<行動: 話しかける>"}], None, None, partner)
check("文の関数の call.lang は包んだモジュールの言語", langs == ["en", "ja"]
      and spoken[-2:] == [("en", "EN"), ("ja", "JA")], (langs, spoken[-2:]))
octx.dead = True
arrivals.reset()

clear_modules()
sys.modules.pop("scripts.languages", None)
llm.reset_requests()
print()
if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("all ok")
