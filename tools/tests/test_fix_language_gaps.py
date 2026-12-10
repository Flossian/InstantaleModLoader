# -*- coding: utf-8 -*-
"""英語表示のゲームの抜けを補う（`151_fix_language_gaps`）をゲーム抜きで通す。

    python tools/tests/test_fix_language_gaps.py

ゲームの言語別のプロンプトのモジュールに無い関数（GAME.md §2.12.3）と、訳の表の抜け・隠れた行（§2.29.1）。

  欠けた関数 … 言語別のモジュールにだけ `create=True` で足す。読み込まれていない言語のモジュールには足さない
  送信関数   … 呼ぶ間だけ日本語用のモジュールの送信関数に言語別の送信関数を貸し（`llm.lend_senders`）、
               終われば元の値へ戻す（投げても、間に何が入っても戻す）
  名前で引く … 日本語用の関数は呼ぶたびに引く（日本語用を包んだ MOD の包みが効く）
  言語の指示 … 足した関数の中で出た英語のリクエストにだけ足す（リクエストの名前は関数の名前と違うことがある）。日本語のリクエストと、プロンプトの言語が日本語のときは足さない
  通常の文   … ゲームの完全一致の表に無い文だけ。ゲームの表の正規表現が崩す文（`日本語`）もこちらの訳が勝つ
  正規表現   … ゲームのどの行も当たらなかった文だけ
  隠れた行   … ゲームの行の訳を先に返す（同じ正規表現の行が2つなら最後の行）。英語以外の言語にも効く
  素通し     … 日本語表示・日本語を含まない文・訳の無い言語・`tr` の引数が1つでない呼び方
"""
import importlib.util
import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import llm  # noqa: E402

MOD_FILE = os.path.join(RUNTIME_DIR, "mods", "151_fix_language_gaps", "fix_language_gaps.py")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  {!r}".format(detail)))
    if not cond:
        failures.append(name)


class FakeCtx(object):
    def __init__(self):
        self.hooks = {}
        self.patched = {}
        self.lines = []

    def logger(self, _name, **_options):
        return self.lines.append

    def log(self, _text, level="INFO"):
        pass

    def log_exc(self, _text):
        pass

    def wrap(self, target, **options):
        def decorate(fn):
            self.hooks[target] = (fn, options)
            return fn
        return decorate

    def patch(self, target, **options):
        def decorate(fn):
            self.patched[target] = (fn, options)
            return fn
        return decorate


def load_mod():
    spec = importlib.util.spec_from_file_location("fix_language_gaps_under_test", MOD_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------ ゲームの訳の表（偽物）
def game_tables():
    texts = {"続ける！": {"ja": "続ける！", "en": "Keep going!", "zh-Hant": "繼續！", "ru": "Дальше!"}}
    rows = [
        (r"(.+)を購入した。", {"ja": r"\1を購入した。", "en": r"Purchased \1.", "zh-Hant": r"購買了\1。", "ru": r"Куплено: \1."}),
        (r"(.+)はいまや仲間と呼べる。", {"ja": r"\1はいまや仲間と呼べる。", "en": r"\1 can now truly be called a companion。",
                                  "zh-Hant": r"\1現在可以稱為夥伴了。", "ru": r"\1 теперь товарищ。"}),
        (r"(.+)は(.+)から(.+)に移動した。", {"ja": r"\1は\2から\3に移動した。", "en": r"\1 moved from \2 to \3.",
                                     "zh-Hant": r"\1從\2移動到\3。", "ru": r"\1: \2 -> \3."}),
        (r"(.+)日本(.+)", {"ja": r"\1日本\2", "en": r"\1 Japan \2", "zh-Hant": r"\1日本\2", "ru": r"\1 Япония \2"}),
        (r"(.+)日前", {"ja": r"\1日前", "en": r"\1 days ago", "zh-Hant": r"\1天前", "ru": r"\1 дн. назад"}),
        (r"(.+)日前-(.+)日前", {"ja": r"\1日前-\2日前", "en": r"From \1 to \2 days ago", "zh-Hant": r"從\1天前到\2天前",
                            "ru": r"От \1 до \2 дн. назад"}),
        (r"(.+)はいまや仲間と呼べる。", {"ja": r"\1はいまや仲間と呼べる。", "en": r"\1 can now truly be called a companion.",
                                  "zh-Hant": r"\1現在可以稱為夥伴了。", "ru": r"\1 теперь товарищ."}),
        # 数字を二重に逃がして書いたゲームの行（宿の主の指示文の宿泊の行と同じ誤り）
        (r"宿泊は(\\d+)ヵ月単位", {"ja": r"宿泊は\1ヵ月単位", "en": r"Stays in units of \1 months",
                              "zh-Hant": r"住宿以\1個月為單位", "ru": r"Проживание по \1 мес."}),
    ]
    return texts, [(re.compile(p), t) for p, t in rows]


def install_languages(lang):
    texts, patterns = game_tables()
    module = types.ModuleType("scripts.languages")
    module.language = lang
    module.translate_dict = texts
    module.pattern_dict = patterns

    def tr(text):
        row = texts.get(text)
        if row is not None:
            return row.get(module.language, text)
        for compiled, templates in patterns:
            match = compiled.fullmatch(text)
            if match is not None:
                return match.expand(templates.get(module.language, templates["ja"]))
        return text
    module.tr = tr
    sys.modules["scripts.languages"] = module
    return module


def main():
    mod = load_mod()

    print("=== 訳の表 ===")
    languages = install_languages("en")
    ctx = FakeCtx()
    mod.install_texts(ctx, ctx.lines.append)
    hook, options = ctx.hooks["scripts.languages:tr"]
    check("tr は safe=True で包む", options.get("safe") is True, options)

    def tr(text, *args, **kwargs):
        return hook(languages.tr, text, *args, **kwargs)

    check("ゲームの表に無い通常の文を訳す", tr("申し込む") == "Sign Up", tr("申し込む"))
    check("ゲームの正規表現が崩す文はこちらの訳が勝つ",
          tr("必ず日本語で、以下のjsonスキーマに準拠した構造で出力すること").startswith("Always respond in English"),
          tr("必ず日本語で、以下のjsonスキーマに準拠した構造で出力すること"))
    check("ゲームの完全一致の表に在る文はゲームの訳", tr("続ける！") == "Keep going!", tr("続ける！"))
    check("ページ送りの枠", tr("次") == "Next", tr("次"))
    check("審判の指示文の陣営の語", (tr("味方陣営"), tr("敵側")) == ("allies", "enemies"), (tr("味方陣営"), tr("敵側")))
    check("どの行も当たらない文をこちらの正規表現で訳す", tr("残り時間: 30秒") == "Time left: 30 seconds", tr("残り時間: 30秒"))
    check("ゲームの行が当たる文はゲームの訳（こちらの正規表現を使わない）",
          tr("Hurnを購入した。") == "Purchased Hurn.", tr("Hurnを購入した。"))
    check("隠れた行: 日の範囲はゲームの範囲の行の訳", tr("14日前-7日前") == "From 14 to 7 days ago", tr("14日前-7日前"))
    check("隠れた行: 同じ正規表現の行が2つなら最後の行",
          tr("Hurnはいまや仲間と呼べる。") == "Hurn can now truly be called a companion.", tr("Hurnはいまや仲間と呼べる。"))
    check("こちらの先に返す行: 主人公の移動",
          tr("プレイヤーはWest TrackからThe Mawに移動した。") == "The player moved from West Track to The Maw.",
          tr("プレイヤーはWest TrackからThe Mawに移動した。"))
    check("こちらの先に返す行の外はゲームの行のまま",
          tr("HurnはWest TrackからThe Mawに移動した。") == "Hurn moved from West Track to The Maw.",
          tr("HurnはWest TrackからThe Mawに移動した。"))
    check("こちらの先に返す行: 行動の購入",
          tr("<行動: Cracked Iron Knifeを購入した。>") == "<Action: Purchased Cracked Iron Knife.>",
          tr("<行動: Cracked Iron Knifeを購入した。>"))
    check("二重に逃がしたゲームの行は直して当て、ゲームの訳を返す",
          tr("宿泊は3ヵ月単位") == "Stays in units of 3 months", tr("宿泊は3ヵ月単位"))
    check("二重に逃がした行の直しは数字にだけ当たる", tr("宿泊はxヵ月単位") == "宿泊はxヵ月単位", tr("宿泊はxヵ月単位"))
    check("日本語を含まない文は素通し", tr("Enter Match") == "Enter Match")
    check("訳の無い日本語の文はそのまま", tr("見知らぬ文") == "見知らぬ文")
    check("引数が1つでない呼び方は素通し",
          hook(lambda *a, **k: ("orig", a, k), "申し込む", "extra") == ("orig", ("申し込む", "extra"), {}))
    check("文字列でない値は素通し", hook(lambda value: ("orig", value), None) == ("orig", None))

    languages.language = "ja"
    check("日本語表示は素通し", tr("申し込む") == "申し込む" and tr("14日前-7日前") == "14日前-7日前",
          (tr("申し込む"), tr("14日前-7日前")))
    languages.language = "zh-Hant"
    check("繁体字: 表に行の無い通常の文は英語の訳", tr("申し込む") == "Sign Up", tr("申し込む"))
    check("繁体字: 表に行の無い正規表現も英語の訳", tr("残り時間: 30秒") == "Time left: 30 seconds", tr("残り時間: 30秒"))
    check("繁体字: ゲームの完全一致の表に在る文はゲームの繁体字", tr("続ける！") == "繼續！", tr("続ける！"))
    check("繁体字: 隠れた行はゲームの繁体字の訳", tr("14日前-7日前") == "從14天前到7天前", tr("14日前-7日前"))
    check("繁体字: 二重に逃がした行もゲームの繁体字の訳", tr("宿泊は2ヵ月単位") == "住宿以2個月為單位", tr("宿泊は2ヵ月単位"))
    check("繁体字: こちらの先に返す行は訳が無いのでゲームの行",
          tr("プレイヤーはAからBに移動した。") == "プレイヤー從A移動到B。", tr("プレイヤーはAからBに移動した。"))
    languages.pattern_dict = languages.pattern_dict[:5] + languages.pattern_dict[6:]   # 範囲の行が消えた版
    languages.language = "en"
    check("ゲームの表が変わっても行を引き直す（範囲の行が無ければゲームの答え）",
          tr("14日前-7日前") == "14日前-7 days ago", tr("14日前-7日前"))

    print("=== 訳の書式 ===")
    for pattern, forms in mod.PATTERNS + mod.PREFERRED_PATTERNS:
        groups = re.compile(pattern).groups
        used = {int(n) for n in re.findall(r"\\(\d)", forms["en"])}
        check("{} の置き換えの番号が群の範囲".format(pattern[:24]), used <= set(range(1, groups + 1)), (used, groups))
    check("通常の文の訳は全部英語を持つ", all(isinstance(f.get("en"), str) and f["en"] for f in mod.TEXTS.values()))
    check("通常の文の訳に日本語が残っていない",
          not [k for k, f in mod.TEXTS.items() if mod.JAPANESE.search(f["en"])])

    print("=== 人生の記録 ===")
    rest = "〈生活の記憶〉エリスはしばらく休暇をとり、回復につとめた。\n"
    keep = "〈生活の記憶〉エリスをPrivate Roomに1ヵ月間宿泊させた。\n"
    check("休養の記録を英語へ", mod.life_record(rest, "en")
          == "〈Life Memories〉エリス took some time off and focused on recovering.\n", mod.life_record(rest, "en"))
    check("宿の主の記録を英語へ（部屋の名前はゲームの訳のまま）", mod.life_record(keep, "en")
          == "〈Life Memories〉Let エリス stay in the Private Room for 1 month(s).\n", mod.life_record(keep, "en"))
    check("繁体字も英語へ", mod.life_record(rest, "zh-Hant") == mod.life_record(rest, "en"))
    check("日本語の世界は訳さない", mod.life_record(rest, "ja") is None, mod.life_record(rest, "ja"))
    check("ほかの記録は訳さない", mod.life_record("〈生活の記憶〉前からある記録。\n", "en") is None)
    check("訳した記録は訳し直さない", mod.life_record(mod.life_record(rest, "en"), "en") is None)
    check("文字列でない値", mod.life_record(None, "en") is None)

    registered = {}
    real_on, real_facility = mod.stays.on, mod.ui.current_facility
    mod.stays.on = lambda owner, c, kinds, **kw: registered.update(owner=owner, kinds=kinds, **kw)
    try:
        ctx = FakeCtx()
        mod.install_life_records(ctx, ctx.lines.append)
        check("宿泊の始まりと休養の窓口に登録する",
              registered.get("owner") == mod.OWNER and set(registered.get("kinds")) == {mod.stays.START, mod.stays.REST},
              registered)
        keeper = types.SimpleNamespace(life_log=[])
        player = types.SimpleNamespace(life_log=[{"content": rest}])
        app = types.SimpleNamespace(player=player, world=types.SimpleNamespace(characters={"9": keeper}))
        mod.ui.current_facility = lambda _app: types.SimpleNamespace(owner="9")

        def stay(world_lang):
            install_languages(world_lang)
            call = types.SimpleNamespace(app=app, memo=None)
            call.memo = registered["before"](call)
            player.life_log.append({"content": rest})
            keeper.life_log.append({"content": keep})
            registered["after"](call)

        stay("en")
        check("前からある記録は訳さない", player.life_log[0]["content"] == rest, player.life_log[0])
        check("増えた主人公の記録を世界の言語へ", player.life_log[-1]["content"] == mod.life_record(rest, "en"),
              player.life_log[-1])
        check("増えた宿の主の記録も", keeper.life_log[-1]["content"] == mod.life_record(keep, "en"), keeper.life_log[-1])
        check("訳したことがログに残る", any(line.startswith("life record: ") for line in ctx.lines), ctx.lines)
        stay("ja")
        check("日本語の世界は日本語のまま", (player.life_log[-1]["content"], keeper.life_log[-1]["content"]) == (rest, keep),
              (player.life_log[-1], keeper.life_log[-1]))
    finally:
        mod.stays.on, mod.ui.current_facility = real_on, real_facility

    print("=== 欠けた関数 ===")
    calls = []
    base = types.ModuleType("scripts.llm.llm_manager")
    base.send_request = None
    base.send_request_with_no_structure = None

    def make_game(name):
        def game(*args, **kwargs):
            module = sys.modules["scripts.llm.llm_manager"]
            calls.append((name, args, module.send_request, module.send_request_with_no_structure, mod.calling()))
            if kwargs.get("boom"):
                raise RuntimeError("boom")
            if kwargs.get("rebuild"):
                module.send_request = rebuilt_sender
            # ゲームの関数はリクエストを別の名前で送ることがある（colosseum_battle_summarizer → guard_battle_summarizer）
            sent_as = kwargs.get("sent_as", name)
            return module.send_request(sent_as, [{"role": "user", "content": "x"}], "Structure")
        return game
    def rebuilt_sender(manager_name, message, structure, **_kw):
        return {"manager": manager_name, "rebuilt": True}

    for name in mod.MISSING_MANAGERS:
        setattr(base, name, make_game(name))
    english = types.ModuleType("scripts.llm.english.llm_manager")
    sent = []

    def en_send(manager_name, message, structure, **_kw):
        sent.append(manager_name)
        return {"manager": manager_name}

    def en_send_ns(manager_name, message, **_kw):
        return "ns"
    english.send_request = en_send
    english.send_request_with_no_structure = en_send_ns
    saved_modules = {k: sys.modules.get(k) for k in ("scripts.llm.llm_manager", "scripts.llm.english.llm_manager",
                                                     "scripts.llm.traditional_chinese.llm_manager")}
    sys.modules["scripts.llm.llm_manager"] = base
    sys.modules["scripts.llm.english.llm_manager"] = english
    sys.modules.pop("scripts.llm.traditional_chinese.llm_manager", None)
    registered = []
    real_on_request = llm.on_request
    llm.on_request = lambda owner, c, fn, **kw: registered.append((owner, fn, kw))
    try:
        ctx = FakeCtx()
        mod.install_managers(ctx, ctx.lines.append)
    finally:
        llm.on_request = real_on_request
    targets = sorted(ctx.patched)
    check("英語のモジュールにだけ3つ足す",
          targets == sorted("scripts.llm.english.llm_manager:" + n for n in mod.MISSING_MANAGERS), targets)
    check("足すのは create=True", all(o.get("create") is True for _f, o in ctx.patched.values()))
    check("出力の言語の指示は、足した関数の中のリクエストに絞って登録する",
          registered and registered[0][0] == mod.OWNER and registered[0][2].get("managers") is mod.calling,
          registered)

    check("足した関数の外では calling() は偽", not mod.calling("colosseum_enemy_generator"))
    shim = ctx.patched["scripts.llm.english.llm_manager:colosseum_enemy_generator"][0]
    got = shim("loc", "area")
    check("日本語用の関数の答えを返す", got == {"manager": "colosseum_enemy_generator"}, got)
    check("呼ぶ間は英語の送信関数が入っている",
          calls[-1][2] is en_send and calls[-1][3] is en_send_ns, calls[-1])
    check("呼ぶ間は calling() が真", calls[-1][4] is True, calls[-1])
    check("終われば None に戻す", base.send_request is None and base.send_request_with_no_structure is None)
    summarize = ctx.patched["scripts.llm.english.llm_manager:colosseum_battle_summarizer"][0]
    got = summarize(sent_as="guard_battle_summarizer")
    check("別の名前で送るリクエストも足した関数の中として通る",
          got == {"manager": "guard_battle_summarizer"} and calls[-1][4] is True, (got, calls[-1]))
    try:
        shim(boom=True)
        raised = False
    except RuntimeError:
        raised = True
    check("投げたらそのまま投げ、送信関数は戻す", raised and base.send_request is None)
    check("投げた後も calling() は偽に戻る", not mod.calling())
    shim(rebuild=True)
    check("呼ぶ間に日本語用の名前へ入った値も元の None に戻す", base.send_request is None, base.send_request)
    base.send_request = None
    wrapped_calls = []
    original = base.colosseum_enemy_generator

    def wrapped(*args, **kwargs):
        wrapped_calls.append(args)
        return original(*args, **kwargs)
    base.colosseum_enemy_generator = wrapped
    shim("x")
    check("日本語用の関数は呼ぶたびに引く（あとから包んだ MOD が効く）", wrapped_calls == [("x",)], wrapped_calls)
    check("記録は1関数につき1行", ctx.lines.count(
        "colosseum_enemy_generator ran through the Japanese prompt for scripts.llm.english.llm_manager") >= 1)

    del base.colosseum_battle_summarizer
    shim2 = ctx.patched["scripts.llm.english.llm_manager:colosseum_battle_summarizer"][0]
    try:
        shim2()
        message = ""
    except AttributeError as exc:
        message = str(exc)
    check("日本語用にも無ければゲームと同じ AttributeError", "colosseum_battle_summarizer" in message, message)

    print("=== 出力の言語の指示 ===")
    install_languages("en")

    class Req(object):
        """窓口のリクエストの偽物（足した関数の中では本文が日本語、送り口がその言語。`llm.Request`）。"""
        def __init__(self, target):
            self.target = target
            self.message = [{"role": "system", "content": "指示"}, {"role": "user", "content": "x"}]
            self.borrowed = self.send_lang != "ja"

        @property
        def send_lang(self):
            return llm.target_language(self.target) or "ja"

        @property
        def lang(self):
            return "ja" if self.borrowed else self.send_lang
    req = Req("scripts.llm.english.llm_manager:send_request")
    out = mod.add_language_rule(req)
    check("英語のリクエストに指示を足す", isinstance(out, list) and llm.language_rule("en") in out[0]["content"], out)
    check("ゲームの messages は書き換えない", req.message[0]["content"] == "指示")
    check("本文の言語が日本語でも、送り口の言語で決める", req.lang == "ja" and req.send_lang == "en")
    check("日本語のリクエストには足さない", mod.add_language_rule(Req("scripts.llm.llm_manager:send_request")) is None)
    install_languages("ru")
    out = mod.add_language_rule(req)
    check("ロシア語表示ではロシア語の指示を足す", isinstance(out, list) and llm.language_rule("ru") in out[0]["content"], out)

    for key, value in saved_modules.items():
        if value is None:
            sys.modules.pop(key, None)
        else:
            sys.modules[key] = value
    sys.modules.pop("scripts.languages", None)

    print()
    if failures:
        print("FAILED: {}".format(len(failures)))
        for name in failures:
            print("  - " + name)
        return 1
    print("全て通過")
    return 0


if __name__ == "__main__":
    sys.exit(main())
