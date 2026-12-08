# -*- coding: utf-8 -*-
"""ローダの訳の部品（`instantale_modloader.i18n`。TECH.md §5.17）をゲーム抜きで通す。

    python tools/tests/test_i18n.py

確認するもの:

  言語       … `scripts.languages` が無ければ ja。en / zh-Hant / ru はそのまま。呼ぶたびに読む
  ja         … 表を引かずに原文。値があれば埋めるだけ。文字列でない値はそのまま
  引く順     … 今の言語 → en → 原文。空の訳は訳なし
  埋め込み   … 引いてから埋める。知らない名前は残し、壊れた書式でも落ちない
  壊れた表   … 読めない JSON・辞書でない JSON でも原文で動く。str → str 以外の項目は飛ばす
  表なし     … 原文で動き、言語ごとに1行だけ記録する
  抜けの記録 … 表が在るのにキーが無いときだけ、キーごとに1回
  mark・pick … mark は素通し。pick は今の言語 → en → ja
  共有       … 同じ MOD のフォルダは同じ表。表は言語ごとに初めて引いたときに1回だけ読む
  読み込み   … ローダの読み込み方（`_load_mod_file`）で入口と副モジュールの両方に `__file__` が入り、訳が引ける
  ローダ     … ローダのパッケージの中からなら `runtime/instantale_modloader/lang/`
  文脈       … `_ctx` は埋め込みの値にしない。言語ごとに文脈つき → 文脈なしの順。ja では原文。
               文脈つきのキーが無いだけでは抜けに書かず、どちらも無ければ文脈つきのキーで書く
  game       … `scripts.languages:tr` に通す。無い・投げる・文字列でない答えなら元の文
  override   … `with` の間だけ言語を替える。入れ子・抜ける順の入れ違い・例外・None。表の控えを捨てない
  IML_LANG   … `scripts.languages` が無いときだけ見る。ゲームの言語と override が勝つ
  ui.language … 戻り値を変えていない（en 以外は ja）
"""

import io
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
sys.path.insert(0, os.path.join(ROOT, "runtime"))

import instantale_modloader as ml                 # noqa: E402
from instantale_modloader import i18n, ui         # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    if ok:
        print("  ok   " + label)
    else:
        FAILURES.append(label)
        print("  FAIL " + label + ((" :: " + str(detail)) if detail else ""))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def write_json(path, data):
    write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def set_lang(lang):
    if lang is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = types.SimpleNamespace(language=lang)


def log_lines(out_dir):
    path = os.path.join(out_dir, i18n.MISSING_LOG)
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8") as fh:
        return fh.read().splitlines()


def make_mods(base):
    """偽の MOD を3つ作る。表のある MOD・壊れた表の MOD・表の無い MOD。"""
    good = os.path.join(base, "mods", "500_fake_good")
    write_json(os.path.join(good, "mod.json"), {"entry": "main.py"})
    write(os.path.join(good, "main.py"), "")
    write(os.path.join(good, "parts", "view.py"), "")
    write_json(os.path.join(good, "lang", "en.json"), {
        "宿に泊まった。": "Stayed at the inn.",
        "{name}は{days}日働いた。": "{name} worked {days} days.",
        "空の訳": "",
        "英語だけ": "English only",
        "{name}の{typo}": "{name}'s {typo}",
        "壊れた{": "broken {",
    })
    write_json(os.path.join(good, "lang", "zh-Hant.json"), {
        "宿に泊まった。": "住進了旅店。",
    })
    broken = os.path.join(base, "mods", "501_fake_broken")
    write_json(os.path.join(broken, "mod.json"), {"entry": "main.py"})
    write(os.path.join(broken, "main.py"), "")
    write(os.path.join(broken, "lang", "en.json"), "{ not json")
    write(os.path.join(broken, "lang", "zh-Hant.json"), '["not", "a", "dict"]')
    write_json(os.path.join(broken, "lang", "ru.json"), {"宿に泊まった。": {"nested": 1},
                                                          "英語だけ": "Только"})
    bare = os.path.join(base, "mods", "502_fake_bare")
    write_json(os.path.join(bare, "mod.json"), {"entry": "main.py"})
    write(os.path.join(bare, "main.py"), "")
    return good, broken, bare


saved_lang = sys.modules.get("scripts.languages")
saved_out = ml._state.get("out_dir")
# 手元で IML_LANG を置いていても、ゲームの外の既定（ja）を前提にした確認が揺れないように外す
saved_env = os.environ.pop(i18n.LANG_ENV, None)
tmp = tempfile.mkdtemp(prefix="i18n_test_")
out_dir = os.path.join(tmp, "out")
try:
    ml._state["out_dir"] = out_dir
    i18n.reset()
    good, broken, bare = make_mods(tmp)
    t = i18n.translator(os.path.join(good, "main.py"))

    print("言語")
    set_lang(None)
    check("scripts.languages が無ければ ja", i18n.locale() == "ja")
    for code in ("en", "zh-Hant", "ru", "ja"):
        set_lang(code)
        check("{} はそのまま".format(code), i18n.locale() == code and t.lang() == code)
    set_lang(3)
    check("文字列でなければ ja", i18n.locale() == "ja")
    set_lang("")
    check("空なら ja", i18n.locale() == "ja")
    set_lang("en")
    first = t("宿に泊まった。")
    set_lang("ja")
    check("呼ぶたびに読む（途中で言語が変わる）",
          first == "Stayed at the inn." and t("宿に泊まった。") == "宿に泊まった。")

    print("ja")
    i18n.reset()
    t = i18n.translator(os.path.join(good, "main.py"))
    set_lang("ja")
    check("原文のまま", t("宿に泊まった。") == "宿に泊まった。")
    check("値は埋める", t("{name}は{days}日働いた。", name="アン", days=3) == "アンは3日働いた。")
    check("値が無ければ書式も触らない", t("{name}は来た") == "{name}は来た")
    check("文字列でない値はそのまま", t(None) is None and t(5) == 5 and t(["a"]) == ["a"])
    check("ja では表を読まない", not i18n._TABLES, list(i18n._TABLES))

    print("引く順")
    set_lang("en")
    check("en の訳", t("宿に泊まった。") == "Stayed at the inn.")
    check("en に無ければ原文", t("どこにも無い") == "どこにも無い")
    check("空の訳は訳なし", t("空の訳") == "空の訳")
    set_lang("zh-Hant")
    check("今の言語の訳", t("宿に泊まった。") == "住進了旅店。")
    check("今の言語に無ければ en", t("英語だけ") == "English only")
    check("どちらにも無ければ原文", t("どこにも無い") == "どこにも無い")
    set_lang("ru")
    check("表の無い言語は en", t("英語だけ") == "English only")
    check("en にも無ければ原文", t("どこにも無い") == "どこにも無い")
    check("lookup は埋めない", t.lookup("{name}は{days}日働いた。", "en") == "{name} worked {days} days.")

    print("埋め込み")
    set_lang("en")
    check("引いてから埋める",
          t("{name}は{days}日働いた。", name="Ann", days=3) == "Ann worked 3 days.")
    check("知らない名前は残す", t("{name}の{typo}", name="Ann") == "Ann's {typo}")
    check("壊れた書式でも落ちない", t("壊れた{", name="x") == "broken {")
    check("原文が壊れていても落ちない", t("壊{れた", name="x") == "壊{れた")

    print("壊れた表")
    tb = i18n.translator(os.path.join(broken, "main.py"))
    set_lang("en")
    check("読めない JSON なら原文", tb("宿に泊まった。") == "宿に泊まった。")
    set_lang("zh-Hant")
    check("辞書でない JSON なら en（これも読めない）→ 原文", tb("宿に泊まった。") == "宿に泊まった。")
    set_lang("ru")
    check("str → str でない項目は飛ばす", tb("宿に泊まった。") == "宿に泊まった。"
          and tb("英語だけ") == "Только")
    lines = log_lines(out_dir)
    check("読めない表を記録する（言語ごとに1行）",
          sum(1 for line in lines if "unreadable-table" in line and "501_fake_broken en" in line) == 1
          and sum(1 for line in lines
                  if "unreadable-table" in line and "501_fake_broken zh-Hant" in line) == 1,
          lines)

    print("表なし")
    tn = i18n.translator(os.path.join(bare, "main.py"))
    for code in ("en", "en", "zh-Hant", "zh-Hant"):
        set_lang(code)
        tn("宿に泊まった。")
        tn("別の文")
    check("原文で動く", tn("宿に泊まった。") == "宿に泊まった。")
    lines = log_lines(out_dir)
    bare_lines = [line for line in lines if "502_fake_bare" in line]
    check("言語ごとに1行だけ（キーごとには書かない）",
          len(bare_lines) == 2
          and any("no-table 502_fake_bare en" in line for line in bare_lines)
          and any("no-table 502_fake_bare zh-Hant" in line for line in bare_lines),
          bare_lines)

    print("抜けの記録")
    for _ in range(3):
        set_lang("en")
        t("抜けた文")
        t("宿に泊まった。")
    lines = log_lines(out_dir)
    missing = [line for line in lines if "missing 500_fake_good en" in line and "抜けた文" in line]
    check("キーごとに1回", len(missing) == 1, missing)
    check("訳のあるキーは書かない",
          not any("missing 500_fake_good" in line and "宿に泊まった" in line for line in lines), lines)
    check("文字列でない訳は抜けとして書く",
          any("missing 501_fake_broken ru" in line and "宿に泊まった" in line for line in lines), lines)
    check("行は [時刻] 本文", missing and missing[0].startswith("[") and '"抜けた文"' in missing[0],
          missing)
    set_lang("zh-Hant")
    t("英語だけ")
    lines = log_lines(out_dir)
    check("今の言語の表に無ければその言語の抜けとして書く（en で引けても）",
          any("missing 500_fake_good zh-Hant" in line and "英語だけ" in line for line in lines))
    check("en で引けたキーは en の抜けに書かない",
          not any("missing 500_fake_good en" in line and "英語だけ" in line for line in lines))
    ml._state["out_dir"] = None
    set_lang("en")
    check("out/ が決まっていなくても落ちない", t("ローダの外の抜け") == "ローダの外の抜け")
    ml._state["out_dir"] = os.path.join(tmp, "file_not_dir")
    write(os.path.join(tmp, "file_not_dir"), "x")
    check("書けなくても落ちない", t("書けない抜け") == "書けない抜け")
    ml._state["out_dir"] = out_dir

    print("mark・pick")
    check("mark は素通し", i18n.mark("印") == "印" and i18n.mark(None) is None)
    choices = {"ja": "回復", "en": "recovery", "zh-Hant": "回復量"}
    set_lang("en")
    check("pick: 今の言語", t.pick(choices) == "recovery")
    set_lang("zh-Hant")
    check("pick: zh-Hant", t.pick(choices) == "回復量")
    set_lang("ru")
    check("pick: 無い言語は en", t.pick(choices) == "recovery")
    check("pick: en も無ければ ja", t.pick({"ja": "回復"}) == "回復")
    check("pick: 空文字列は飛ばす", t.pick({"ru": "", "en": "", "ja": "回復"}) == "回復")
    set_lang("ja")
    check("pick: ja", t.pick(choices) == "回復")
    check("pick: ja が無ければ en", t.pick({"en": "recovery"}) == "recovery")
    check("pick: どれも無ければ空でない最初の値", t.pick({"fr": "récup"}) == "récup")
    check("pick: 空の辞書は空文字列", t.pick({}) == "")
    check("pick: 辞書でなければそのまま", t.pick("x") == "x" and t.pick(None) is None)
    check("pick: 文字列以外の値も返す",
          t.pick({"ja": ("回復", "疲労負荷"), "en": ("recovery", "fatigue")}) == ("回復", "疲労負荷"))
    set_lang("en")
    check("pick: 値を埋める", t.pick({"ja": "{n}個", "en": "{n} pcs"}, n=2) == "2 pcs")
    check("pick: 埋め所の名前に choices を使える",
          t.pick({"en": "{choices} left"}, choices=3) == "3 left")
    check("埋め所の名前に text を使える（原文は位置専用）",
          t("「{text}」と書いた。", text="x") == "「x」と書いた。")

    print("共有")
    i18n.reset()
    ta = i18n.translator(os.path.join(good, "main.py"))
    tv = i18n.translator(os.path.join(good, "parts", "view.py"))
    check("副フォルダのファイルも同じ MOD", ta.folder == tv.folder and ta.owner == tv.owner == "500_fake_good",
          (ta.folder, tv.folder))
    set_lang("en")
    ta("宿に泊まった。")
    write_json(os.path.join(good, "lang", "en.json"), {"宿に泊まった。": "changed"})
    check("表は1回だけ読む（副モジュールも同じ表）",
          tv("宿に泊まった。") == "Stayed at the inn." and list(i18n._TABLES) == [(ta.folder, "en")],
          list(i18n._TABLES))
    i18n.reset()
    check("reset で読み直す", i18n.translator(os.path.join(good, "main.py"))("宿に泊まった。") == "changed")
    check("モジュールも渡せる", i18n.translator(types.SimpleNamespace(
        __file__=os.path.join(good, "main.py"))).owner == "500_fake_good")
    check("場所が分からなくても落ちない", i18n.translator(None)("宿に泊まった。") == "宿に泊まった。")

    print("読み込み")
    real = os.path.join(tmp, "mods", "503_fake_loaded")
    write_json(os.path.join(real, "mod.json"), {"entry": "entry.py"})
    write(os.path.join(real, "entry.py"),
          "from instantale_modloader import i18n\n"
          "from . import sub\n"
          "t = i18n.translator(__file__)\n"
          "WHERE = __file__\n"
          "def hello():\n"
          "    return t('こんにちは')\n")
    write(os.path.join(real, "sub.py"),
          "from instantale_modloader import i18n\n"
          "t = i18n.translator(__file__)\n"
          "GREETING = t('こんにちは')\n"
          "def bye():\n"
          "    return t('さようなら')\n")
    write_json(os.path.join(real, "lang", "en.json"), {"こんにちは": "Hello", "さようなら": "Bye"})
    i18n.reset()
    set_lang("en")
    loaded = ml._load_mod_file(os.path.join(real, "entry.py"), "503_fake_loaded")
    check("入口に __file__ が入る", os.path.normcase(loaded.WHERE)
          == os.path.normcase(os.path.join(real, "entry.py")), getattr(loaded, "WHERE", None))
    check("入口の t が引ける", loaded.hello() == "Hello")
    check("副モジュールのモジュール定数でも引ける", loaded.sub.GREETING == "Hello")
    set_lang("ja")
    check("副モジュールのフックの中でも今の言語で引く", loaded.sub.bye() == "さようなら")
    for name in [key for key in sys.modules if key.startswith("instantale_mod_503_fake_loaded")]:
        sys.modules.pop(name, None)

    print("ローダ")
    tl = i18n.translator(i18n.__file__)
    check("ローダのパッケージの中からならローダの lang/",
          tl.owner == i18n.LOADER_NAME
          and os.path.normcase(tl.folder) == os.path.normcase(os.path.dirname(i18n.__file__)))
    check("ローダの別のモジュールからも同じ", i18n.translator(ui.__file__).owner == i18n.LOADER_NAME)

    print("文脈")
    check("context_key", i18n.context_key("素材", "札") == "素材\n#札"
          and i18n.context_key("素材") == "素材" and i18n.context_key("素材", "") == "素材")
    check("mark は文脈を渡しても原文", i18n.mark("素材", _ctx="札") == "素材")
    ctx_mod = os.path.join(tmp, "mods", "504_fake_context")
    write_json(os.path.join(ctx_mod, "mod.json"), {"entry": "main.py"})
    write(os.path.join(ctx_mod, "main.py"), "")
    write_json(os.path.join(ctx_mod, "lang", "en.json"), {
        "素材": "Material",
        "素材\n#札": "Mat.",
        "札だけ\n#見出し": "Tag only",
        "{n}個\n#数": "{n} pcs",
        "空の札\n#欄": "",
        "空の札": "Empty tag plain",
    })
    write_json(os.path.join(ctx_mod, "lang", "zh-Hant.json"), {"素材": "材料"})
    i18n.reset()
    tc = i18n.translator(os.path.join(ctx_mod, "main.py"))
    set_lang("ja")
    check("ja では文脈に関わらず原文", tc("素材", _ctx="札") == "素材" and tc("{n}個", _ctx="数", n=2) == "2個")
    set_lang("en")
    check("文脈つきのキーを先に引く", tc("素材", _ctx="札") == "Mat.")
    check("文脈つきのキーが無ければ文脈なし", tc("素材", _ctx="ほかの札") == "Material")
    check("文脈なしの呼び出しは文脈なしのキー", tc("素材") == "Material")
    check("_ctx は埋め込みの値にしない", tc("{n}個", _ctx="数", n=3) == "3 pcs")
    check("{_ctx} の埋め所にも入れない", tc("{_ctx}の札", _ctx="欄") == "{_ctx}の札")
    check("空の文脈つきの訳は飛ばして文脈なし", tc("空の札", _ctx="欄") == "Empty tag plain")
    check("lookup も文脈を取る", tc.lookup("素材", "en", _ctx="札") == "Mat." and tc.lookup("素材", "en") == "Material")
    set_lang("zh-Hant")
    check("今の言語の文脈なしが en の文脈つきより先", tc("素材", _ctx="札") == "材料")
    check("今の言語に無ければ en の文脈つき", tc("札だけ", _ctx="見出し") == "Tag only")
    set_lang("en")
    tc("見つからない", _ctx="欄")
    tc("見つからない", _ctx="欄")
    lines = log_lines(out_dir)
    ctx_lines = [line for line in lines if "504_fake_context" in line]
    check("文脈なしで引けたら抜けに書かない",
          not any("素材" in line or "空の札" in line for line in ctx_lines), ctx_lines)
    check("どちらも無ければ文脈つきのキーで1回書く",
          sum(1 for line in ctx_lines if "missing 504_fake_context en" in line
              and json.dumps("見つからない\n#欄", ensure_ascii=False) in line) == 1, ctx_lines)
    check("pick は _ctx を値にしない", tc.pick({"en": "{_ctx}x"}, _ctx="札") == "{_ctx}x")

    print("game")
    set_lang(None)
    check("scripts.languages が無ければ元の文", i18n.game("攻撃力") == "攻撃力")
    sys.modules["scripts.languages"] = types.SimpleNamespace(language="en")
    check("tr が無ければ元の文", i18n.game("攻撃力") == "攻撃力")
    sys.modules["scripts.languages"] = types.SimpleNamespace(
        language="en", tr=lambda text: {"攻撃力": "Attack"}.get(text, text))
    check("tr に通す", i18n.game("攻撃力") == "Attack" and i18n.game("ほか") == "ほか")
    check("文字列でない値はそのまま", i18n.game(None) is None and i18n.game(3) == 3)

    def broken_tr(text):
        raise RuntimeError("boom")

    sys.modules["scripts.languages"] = types.SimpleNamespace(language="en", tr=broken_tr)
    check("tr が投げたら元の文", i18n.game("攻撃力") == "攻撃力")
    sys.modules["scripts.languages"] = types.SimpleNamespace(language="en", tr=lambda text: 5)
    check("文字列でない答えなら元の文", i18n.game("攻撃力") == "攻撃力")
    sys.modules["scripts.languages"] = types.SimpleNamespace(language="en", tr="not callable")
    check("呼べない tr なら元の文", i18n.game("攻撃力") == "攻撃力")

    print("override")
    set_lang("ja")
    tables_before = dict(i18n._TABLES)
    with i18n.override("en") as outer:
        check("with の間は替わる", i18n.locale() == "en" and tc.lang() == "en"
              and tc("素材") == "Material")
        with i18n.override("zh-Hant"):
            check("入れ子", i18n.locale() == "zh-Hant")
            with i18n.override(None):
                check("None は替えない", i18n.locale() == "zh-Hant")
            with i18n.override(""):
                check("空文字列も替えない", i18n.locale() == "zh-Hant")
        check("内側を抜けると外側", i18n.locale() == "en")
    check("抜けると元", i18n.locale() == "ja" and outer.lang == "en")
    check("表の控えを捨てない", all(key in i18n._TABLES for key in tables_before))
    try:
        with i18n.override("en"):
            raise ValueError("inside")
    except ValueError:
        pass
    check("例外で抜けても元", i18n.locale() == "ja")
    first_ov, second_ov = i18n.override("en"), i18n.override("ru")
    first_ov.__enter__()
    second_ov.__enter__()
    first_ov.__exit__(None, None, None)
    check("抜ける順が入れ違っても自分の分だけ外す", i18n.locale() == "ru")
    second_ov.__exit__(None, None, None)
    second_ov.__exit__(None, None, None)
    check("2回抜けても壊れない", i18n.locale() == "ja" and not i18n._OVERRIDES)
    with i18n.override("en"):
        set_lang("zh-Hant")
        check("ゲームの言語より勝つ", i18n.locale() == "en")
        set_lang("ja")
        check("override は ui.language を替えない", ui.language() == "ja")

    print("IML_LANG")
    os.environ[i18n.LANG_ENV] = "en"
    set_lang(None)
    check("scripts.languages が無ければ IML_LANG", i18n.locale() == "en")
    set_lang("ja")
    check("ゲームの中では IML_LANG を見ない", i18n.locale() == "ja")
    set_lang(3)
    check("ゲームの言語が読めなくても IML_LANG を見ない", i18n.locale() == "ja")
    set_lang(None)
    with i18n.override("zh-Hant"):
        check("override が IML_LANG より勝つ", i18n.locale() == "zh-Hant")
    os.environ[i18n.LANG_ENV] = "  zh-Hant "
    check("前後の空白を落とす", i18n.locale() == "zh-Hant")
    os.environ[i18n.LANG_ENV] = " "
    check("空なら ja", i18n.locale() == "ja")
    os.environ.pop(i18n.LANG_ENV, None)
    check("無ければ ja", i18n.locale() == "ja")

    print("ui.language")
    for code, want in (("en", "en"), ("ja", "ja"), ("zh-Hant", "ja"), ("ru", "ja")):
        set_lang(code)
        check("ui.language({}) は {}".format(code, want), ui.language() == want)
    set_lang(None)
    check("ui.language は scripts.languages が無ければ ja", ui.language() == "ja")
finally:
    ml._state["out_dir"] = saved_out
    if saved_env is None:
        os.environ.pop(i18n.LANG_ENV, None)
    else:
        os.environ[i18n.LANG_ENV] = saved_env
    del i18n._OVERRIDES[:]
    if saved_lang is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved_lang
    i18n.reset()
    shutil.rmtree(tmp, ignore_errors=True)

if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("OK")
