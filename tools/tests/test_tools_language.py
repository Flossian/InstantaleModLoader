# -*- coding: utf-8 -*-
"""道具の画面（`tools/gui.py`・`tools/modtool.py`）の言語を偽のデータの置き場で通す（TECH.md §5.17）。

    python tools/tests/test_tools_language.py

  決め方  … `IML_LANG` が在ればそれ。無ければゲームの `config.json` の `ui_setting.language`、それも無ければ ja。
             決めた値を `IML_LANG` に入れる。`config.json` のほかの項（API 鍵）は出力に出さない
  日本語  … 画面の文は原文と1字も変わらない（設定の理由の文は HEAD と同じ字）
  英語    … 主な文が英語になる。mod.json の名前は en を引く。ログ用の理由の文は日本語のまま
  他言語  … 表の無い言語は英語の表へ落ちる
  表      … tools/lang/en.json の訳は全部埋まっていて、埋め所が原文と同じ
  抽出    … tools は直下の .py だけを見る（tests の下は拾わない）
  画面    … 下の欄（SettingsFooter）のボタンの字。開いたウィンドウは時間切れでも閉じる
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
TOOLS_DIR = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS_DIR)
sys.path.insert(0, os.path.join(ROOT, "runtime"))

import modtool                                       # noqa: E402
import gui                                           # noqa: E402
import i18n_extract                                  # noqa: E402
from instantale_modloader import config, i18n        # noqa: E402

failures = []


def check(label, ok, detail=""):
    if ok:
        print("  ok    {}".format(label))
    else:
        failures.append(label)
        print("  FAIL  {} {}".format(label, detail))


@contextlib.contextmanager
def environ(**values):
    """環境変数を一時だけ替える。None は消す。抜けると元へ戻す。"""
    saved = dict((key, os.environ.get(key)) for key in values)
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


SECRET = "sk-test-SECRET-0123456789"


def write_config(folder, data):
    with io.open(os.path.join(folder, modtool.GAME_CONFIG), "w", encoding="utf-8") as fh:
        if isinstance(data, str):
            fh.write(data)
        else:
            json.dump(data, fh)


# ---------------------------------------------------------------- 決め方
print("[決め方] IML_LANG → config.json の ui_setting.language → ja")
work = tempfile.mkdtemp(prefix="iml_toolslang_")
try:
    data = os.path.join(work, "data")
    os.makedirs(data)
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
        write_config(data, {"api_key": SECRET, "ui_setting": {"language": "en", "font": "x"}})
        with environ(IML_LANG=None, IML_INSTANTALE_DATA=data):
            got_en = modtool.use_game_language(root=ROOT)
            env_en = os.environ.get("IML_LANG")
            locale_en = i18n.locale()
        with environ(IML_LANG="ja", IML_INSTANTALE_DATA=data):
            got_kept = modtool.use_game_language(root=ROOT)
        with environ(IML_LANG=None, IML_INSTANTALE_DATA=os.path.join(work, "none")):
            got_missing = modtool.use_game_language(root=ROOT)
        write_config(data, "{ broken")
        with environ(IML_LANG=None, IML_INSTANTALE_DATA=data):
            got_broken = modtool.use_game_language(root=ROOT)
        write_config(data, {"api_key": SECRET, "ui_setting": "en"})
        with environ(IML_LANG=None, IML_INSTANTALE_DATA=data):
            got_flat = modtool.use_game_language(root=ROOT)
        write_config(data, {"api_key": SECRET, "ui_setting": {"language": " zh-Hant "}})
        with environ(IML_LANG=None, IML_INSTANTALE_DATA=data):
            got_other = modtool.use_game_language(root=ROOT)
            other_label = modtool.label_lang()
            other_text = gui.t("すべて有効にする")
        # MOD のフォルダから（tool.py の入口と同じ呼び方）。root は IML_ROOT から
        write_config(data, {"api_key": SECRET, "ui_setting": {"language": "en"}})
        mod_dir = os.path.join(ROOT, "runtime", "mods", "129_balance_item_price")
        with environ(IML_LANG=None, IML_INSTANTALE_DATA=data, IML_ROOT=ROOT):
            got_mod = modtool.use_game_language(mod_dir)
        language_only = modtool.game_language(data)
    check("config.json が en なら en", got_en == "en", got_en)
    check("決めた言語を IML_LANG に入れる", env_en == "en", env_en)
    check("ローダの i18n.locale() がその言語を返す", locale_en == "en", locale_en)
    check("IML_LANG が在れば config.json より優先", got_kept == "ja", got_kept)
    check("config.json が無ければ ja", got_missing == "ja", got_missing)
    check("読めない config.json は ja", got_broken == "ja", got_broken)
    check("ui_setting が辞書でなければ ja", got_flat == "ja", got_flat)
    check("前後の空白を落とす", got_other == "zh-Hant", got_other)
    check("表の無い言語の宣言の名前は en", other_label == "en", other_label)
    check("表の無い言語は英語の表へ落ちる", other_text == "Enable All", other_text)
    check("MOD のフォルダからも決められる", got_mod == "en", got_mod)
    check("game_language は言語の文字列だけを返す", language_only == "en", language_only)
    check("API 鍵を出力に出さない", SECRET not in captured.getvalue(), captured.getvalue()[:200])
finally:
    shutil.rmtree(work, ignore_errors=True)

# ---------------------------------------------------------------- GUI のメニューで選ぶ言語
print("[GUI の言語メニュー] IML_LANG → gui.json の language → ゲームの表示言語")
work = tempfile.mkdtemp(prefix="iml_toolslang_menu_")
try:
    data = os.path.join(work, "data")
    os.makedirs(data)
    write_config(data, {"api_key": SECRET, "ui_setting": {"language": "en"}})
    with environ(IML_INSTANTALE_DATA=data):
        with environ(IML_LANG=None):
            menu_ja = gui.decide_language({"language": "ja"})
            menu_ja_env = os.environ.get("IML_LANG")
        with environ(IML_LANG=None):
            menu_game = gui.decide_language({"language": "game"})
        with environ(IML_LANG=None):
            menu_unset = gui.decide_language({})
        with environ(IML_LANG=None):
            menu_odd = gui.decide_language({"language": "xx"})
        with environ(IML_LANG="en"):
            menu_env = gui.decide_language({"language": "ja"})
    check("メニューで ja を選べばゲームが en でも ja", menu_ja == "ja", menu_ja)
    check("選んだ言語を IML_LANG に入れる（設定画面へ継ぐ）", menu_ja_env == "ja", menu_ja_env)
    check("game はゲームの表示言語", menu_game == "en", menu_game)
    check("未設定はゲームの表示言語", menu_unset == "en", menu_unset)
    check("知らない値はゲームの表示言語", menu_odd == "en", menu_odd)
    check("IML_LANG が在ればメニューより優先", menu_env == "en", menu_env)
    check("選び方の読み", [gui.chosen_language(c) for c in ({}, {"language": "en"}, {"language": 3})]
          == ["game", "en", "game"])
    check("メニューの見出しは訳さない", gui.LANGUAGE_MENU == "言語 / Language")
    with environ(IML_LANG="en"):
        check("ゲームに合わせるの英語", gui.t(gui.LANGUAGE_CHOICES[0][1]) == "Match the Game")
finally:
    shutil.rmtree(work, ignore_errors=True)

# ---------------------------------------------------------------- 日本語
DECLS = config.normalize_decls({
    "COUNT": {"type": "int", "default": 3, "min": 0, "max": 10,
              "label": {"ja": "数", "en": "Count"}, "note": {"ja": "", "en": ""}},
    "RATE": {"type": "float", "default": 0.5,
             "label": {"ja": "割合", "en": "Rate"}, "note": {"ja": "", "en": ""}},
    "LOUD": {"type": "bool", "default": True,
             "label": {"ja": "大きく", "en": "Loud"}, "note": {"ja": "", "en": ""}},
    "SHAPE": {"type": "choice", "default": "a", "values": ["a", "b"],
              "label": {"ja": "形", "en": "Shape"}, "note": {"ja": "", "en": ""}},
})
DECL_INT = DECLS["COUNT"]
DECL_ODD = dict(DECL_INT, type="list")      # 均した後に型が壊れた宣言（normalize_decls は落とす）

#: (宣言, 値, HEAD の config.coerce が返していた理由の文)
REASONS = [
    (DECL_INT, 11, "上限を外れています（max 10）"),
    (DECL_INT, -1, "下限を外れています（min 0）"),
    (DECL_INT, "x", "int として読めません: 'x'"),
    (DECL_INT, None, "null は許されていません"),
    (DECLS["RATE"], "inf", "有限の数ではありません: 'inf'"),
    (DECLS["LOUD"], "maybe", "真偽値として読めません: 'maybe'"),
    (DECLS["SHAPE"], "c", "選択肢にありません: 'c'（'a' / 'b'）"),
    (DECL_ODD, 1, "type が不明です: 'list'"),
]

print("[日本語] 画面の文は原文のまま")
with environ(IML_LANG=None), i18n.override("ja"):
    check("一覧の結果の字", gui.t(gui.RESULT_TEXT["ok"]) == "適用")
    check("絞り込みの字", [gui.t(text) for text in gui.App.FILTERS]
          == ["すべて", "有効のみ", "無効のみ", "前回失敗", "設定あり"])
    check("列の見出し（文脈つき）", gui.t("有効", _ctx="列") == "有効")
    check("件数の行", gui.t("{count} 個の MOD（有効 {on} / 無効 {off}）", count=3, on=2, off=1)
          == "3 個の MOD（有効 2 / 無効 1）")
    check("メニューの字", gui.t("MOD を注入してゲームを起動") == "MOD を注入してゲームを起動")
    check("一覧の区切り", gui.t(gui.LIST_SEP) == "、")
    check("既定に戻す", modtool.default_text(modtool.RESET_LABEL, modtool.RESET_LABEL) == "既定に戻す")
    check("道具が渡した字はそのまま", modtool.default_text("戻す", modtool.RESET_LABEL) == "戻す")
    check("保存した後の文", modtool.t("保存しました {time}  {path}", time="12:00:00", path="x")
          == "保存しました 12:00:00  x")
    check("mod.json の名前は ja", modtool.text_of({"ja": "名前", "en": "Name"}) == "名前")
    check("ja が空なら en", modtool.text_of({"ja": "", "en": "Name"}) == "Name")
    check("宣言の名前は ja", modtool.label_lang() == "ja")
    check("宣言の表示名", config.full_label(DECL_INT, modtool.label_lang()).startswith("数"),
          config.full_label(DECL_INT, modtool.label_lang()))
    for decl, value, head in REASONS:
        ok_shown, _, shown = config.coerce(decl, value, shown=True)
        ok_log, _, logged = config.coerce(decl, value)
        check("理由の文が HEAD と同じ: " + head,
              not ok_shown and not ok_log and shown == head and logged == head, (shown, logged))
    found = gui.read_mods()["mods"]
    both = [m for m in found if m["name_ja"] != m["name_en"]]
    check("一覧の名前は ja", both and all(gui.mod_title(m) == m["name_ja"] for m in both),
          [m["dir"] for m in both if gui.mod_title(m) != m["name_ja"]][:3])

# ---------------------------------------------------------------- 英語
print("[英語] 主な文が英語になる")
with environ(IML_LANG="en"):
    check("一覧の結果の字", gui.t(gui.RESULT_TEXT["ok"]) == "Applied", gui.t(gui.RESULT_TEXT["ok"]))
    check("種別の字", [gui.t(gui.KIND_LABELS[key]) for key in ("core", "fix", "probe", "feature")]
          == ["Core", "Fix", "Probe", "Feature"])
    check("絞り込みの字", [gui.t(text) for text in gui.App.FILTERS]
          == ["All", "Enabled", "Disabled", "Failed", "Has settings"])
    check("列の見出し（文脈つき）と右の枠の状態は別の訳",
          gui.t("有効", _ctx="列") == "On" and gui.t("有効") == "Enabled")
    check("件数の行", gui.t("{count} 個の MOD（有効 {on} / 無効 {off}）", count=3, on=2, off=1)
          == "3 MODs (enabled 2 / disabled 1)")
    check("メニューの字", gui.t("MOD を注入してゲームを起動") == "Inject MODs and Start Game")
    check("未保存の確認の動詞を文に埋める",
          gui.t("未保存の変更があります。保存してから{doing}か？", doing=gui.t("閉じます"))
          == "You have unsaved changes. Save before you close?")
    check("既定に戻す", modtool.default_text(modtool.RESET_LABEL, modtool.RESET_LABEL) == "Reset to Defaults")
    check("閉じる前に聞く文", modtool.default_text(modtool.UNSAVED_QUESTION, modtool.UNSAVED_QUESTION)
          == "Save your changes before closing?")
    check("道具が渡した字はそのまま", modtool.default_text("戻す", modtool.RESET_LABEL) == "戻す")
    check("保存した後の文", modtool.t("保存しました {time}  {path}", time="12:00:00", path="x")
          == "Saved 12:00:00  x")
    check("mod.json の名前は en", modtool.text_of({"ja": "名前", "en": "Name"}) == "Name")
    check("en が空なら ja", modtool.text_of({"ja": "名前", "en": ""}) == "名前")
    check("宣言の名前は en", modtool.label_lang() == "en")
    check("宣言の表示名", config.full_label(DECL_INT, modtool.label_lang()).startswith("Count"),
          config.full_label(DECL_INT, modtool.label_lang()))
    ok_shown, _, shown = config.coerce(DECL_INT, 11, shown=True)
    ok_log, _, logged = config.coerce(DECL_INT, 11)
    check("画面の理由の文は英語", shown == "Above the upper limit (max 10)", shown)
    check("ログの理由の文は日本語のまま", logged == "上限を外れています（max 10）", logged)
    found = gui.read_mods()["mods"]
    both = [m for m in found if m["name_ja"] != m["name_en"]]
    check("一覧の名前は en", both and all(gui.mod_title(m) == m["name_en"] for m in both),
          [m["dir"] for m in both if gui.mod_title(m) != m["name_en"]][:3])

# ---------------------------------------------------------------- 表
print("[表] tools/lang/en.json")
with io.open(os.path.join(TOOLS_DIR, "lang", "en.json"), encoding="utf-8") as fh:
    table = json.load(fh)
empty = [key for key, value in table.items() if not value]
check("訳が全部埋まっている", not empty, empty[:5])
fields = [key for key, value in table.items()
          if i18n_extract.placeholders(key.split(i18n.CONTEXT_SEP)[0]) != i18n_extract.placeholders(value)]
check("埋め所が原文と同じ", not fields, fields[:5])
check("英語の訳に ― を使わない", not [k for k, v in table.items() if "―" in v])
# 除くのは、MOD の作者に出す検査の文（check_mods.py）にある、ローダの「窓口」と旗の説明の「売買の窓」だけ
check("「窓」と書かない（検査の文の「窓口」「売買の窓」は除く）",
      not [k for k in table if "窓" in k.replace("窓口", "").replace("売買の窓", "")])

# ---------------------------------------------------------------- 抽出
print("[抽出] tools は直下の .py だけ")
work = tempfile.mkdtemp(prefix="iml_toolsextract_")
try:
    tools = os.path.join(work, "tools")
    os.makedirs(os.path.join(tools, "tests"))
    os.makedirs(os.path.join(tools, "lang"))
    src = ("from instantale_modloader import i18n\n"
           "t = i18n.translator(__file__)\n"
           "t({!r})\n")
    with io.open(os.path.join(tools, "screen.py"), "w", encoding="utf-8") as fh:
        fh.write(src.format("画面の文"))
    with io.open(os.path.join(tools, "tests", "test_x.py"), "w", encoding="utf-8") as fh:
        fh.write(src.format("検査の文"))
    keys = [key for key, _p, _l in i18n_extract.extract(tools, flat=True)["keys"]]
    check("直下の文を拾う", "画面の文" in keys, keys)
    check("tests の下は拾わない", "検査の文" not in keys, keys)
    names = [name for name, _f in i18n_extract.targets(os.path.join(work, "mods"), None, tools)]
    check("targets に tools が入る", names == ["tools"], names)
    with io.open(os.path.join(tools, "lang", "en.json"), "w", encoding="utf-8") as fh:
        json.dump({"画面の文": "Screen text"}, fh, ensure_ascii=False)
    out = io.StringIO()
    rc = i18n_extract.main(["--check"], mods_dir=os.path.join(work, "mods"), loader_dir=None,
                           out=out, tools_dir=tools)
    check("--check が tools の表を見て通る", rc == 0, out.getvalue())
    with io.open(os.path.join(tools, "lang", "en.json"), "w", encoding="utf-8") as fh:
        json.dump({"画面の文": ""}, fh, ensure_ascii=False)
    out = io.StringIO()
    rc = i18n_extract.main(["--check"], mods_dir=os.path.join(work, "mods"), loader_dir=None,
                           out=out, tools_dir=tools)
    check("--check が tools の空の訳を数える", rc != 0 and "訳が空" in out.getvalue(), out.getvalue())
finally:
    shutil.rmtree(work, ignore_errors=True)

# ---------------------------------------------------------------- 文字列の既定値
print("[設定ダイアログ] 文字列の既定値は画面の言語で見せ、保存は原文のまま")


class FakeVar(object):
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


work = tempfile.mkdtemp(prefix="iml_tools_default_")
try:
    folder = os.path.join(work, "999_sample")
    os.makedirs(os.path.join(folder, "lang"))
    with open(os.path.join(folder, "mod.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": {"ja": "見本", "en": "Sample"}}, fh)
    with open(os.path.join(folder, "lang", "en.json"), "w", encoding="utf-8") as fh:
        json.dump({"拡張": "Expand"}, fh, ensure_ascii=False)
    decls = {
        "LABEL": {"type": "str", "default": "拡張", "label": {"ja": "字", "en": "Text"}},
        "NOTE": {"type": "str", "default": "訳の無い文", "label": {"ja": "文", "en": "Note"}},
    }

    def dialog(lang, values):
        made = gui.SettingsDialog.__new__(gui.SettingsDialog)    # 窓は作らず、欄の値の行き来だけを見る
        made.tr = i18n.translator(folder)
        made.lang = lang
        made.vars = dict((name, (decl, FakeVar(values.get(name, decl["default"]))))
                         for name, decl in decls.items())
        made._close = lambda: None
        return made

    with environ(IML_LANG="en"):
        en = dialog("en", {})
        check("英語: 訳のある既定値は訳で見せる", en._default_text(decls["LABEL"]) == "Expand",
              en._default_text(decls["LABEL"]))
        check("英語: 訳の無い既定値は原文", en._default_text(decls["NOTE"]) == "訳の無い文")
        en._reset()
        check("英語: 既定に戻すと欄は訳", en.vars["LABEL"][1].get() == "Expand", en.vars["LABEL"][1].get())
        en._ok()
        check("英語: 訳のままなら書かない（既定値のまま）", en.result == {}, en.result)
        en.vars["LABEL"][1].set("Grow")
        en._ok()
        check("英語: 書き換えた字はそのまま保存", en.result == {"LABEL": "Grow"}, en.result)
    with environ(IML_LANG="ja"):
        ja = dialog("ja", {})
        check("日本語: 既定値は原文", ja._default_text(decls["LABEL"]) == "拡張")
        ja._ok()
        check("日本語: 未編集なら書かない", ja.result == {}, ja.result)

    # 同梱の設定画面（modtool.Form）が使う口
    label = decls["LABEL"]
    with environ(IML_LANG="en"):
        check("modtool 英語: 既定値は訳で見せる", modtool.shown_default(label, "拡張", folder) == "Expand")
        check("modtool 英語: 既定値でない字はそのまま", modtool.shown_default(label, "広げる", folder) == "広げる")
        check("modtool 英語: 訳は原文に戻す", modtool.stored_default(label, "Expand", folder) == "拡張")
        check("modtool 英語: 書き換えた字はそのまま", modtool.stored_default(label, "Grow", folder) == "Grow")
        check("modtool: MOD のフォルダが無ければ原文", modtool.shown_default(label, "拡張", None) == "拡張")
    with environ(IML_LANG="ja"):
        check("modtool 日本語: 既定値は原文", modtool.shown_default(label, "拡張", folder) == "拡張")
        check("modtool 日本語: 欄の字はそのまま", modtool.stored_default(label, "Expand", folder) == "Expand")
finally:
    shutil.rmtree(work, ignore_errors=True)

# ---------------------------------------------------------------- 画面
print("[画面] 下の欄のボタンの字")
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:                 # 画面の無い環境では見ない
    print("  skip  tk が使えない: {}".format(type(exc).__name__))
    root = None
if root is not None:
    timer = None
    try:
        root.withdraw()
        timer = root.after(20000, root.destroy)   # 何かで止まっても閉じる

        def footer_texts(lang):
            with environ(IML_LANG=lang):
                window = tk.Toplevel(root)
                try:
                    frame = tk.Frame(window)
                    frame.pack()
                    footer = modtool.SettingsFooter(window, frame, ROOT, ROOT, {}, {},
                                                    lambda: {}, lambda values: None)
                    texts = [child.cget("text") for child in frame.winfo_children()]
                    return footer.status.cget("text"), texts
                finally:
                    window.destroy()

        note_ja, buttons_ja = footer_texts("ja")
        check("日本語: 一言", note_ja == "ゲームを起動し直すと効きます", note_ja)
        check("日本語: ボタン", buttons_ja[1:] == ["閉じる", "保存", "既定に戻す"], buttons_ja)
        note_en, buttons_en = footer_texts("en")
        check("英語: 一言", note_en == "Takes effect after you restart the game", note_en)
        check("英語: ボタン", buttons_en[1:] == ["Close", "Save", "Reset to Defaults"], buttons_en)
    finally:
        try:
            if timer is not None:
                root.after_cancel(timer)
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass

print()
if failures:
    print("失敗 {} 件".format(len(failures)))
    sys.exit(1)
print("すべて通った")
