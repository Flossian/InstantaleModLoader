# -*- coding: utf-8 -*-
"""251_probe_language をゲーム抜きで通す。

    python tools/tests/test_language_probe.py

確認するもの:

  字の割合   … ひらがな・カタカナ（半角も）・漢字・英字の数と、日本語の字の割合
  訳の表     … 完全一致の表と正規表現の表の書き出し（正規表現は `.pattern` の文字列）、言語ごとの件数
  形の違い   … 表が想定と違う形（並びの完全一致の表、辞書の正規表現の表、壊れた要素）でも落ちず、型を書く
  tr         … 素通り。言語と入力の組が初めての物だけ録り、上限を超えたら数だけ数える。同じ／違うの数
  送信       … 書き換える前の全文を1行、書き換えられたら違ったメッセージだけをもう1行。上限。
               送り口の言語（`req.send_lang`）・本文の言語（`req.lang`）・借りた頼みか（`req.borrowed`）と、
               送信関数のモジュール（日本語用か言語別か）
  選択肢     … ほかの MOD が登録しているときだけ窓口に載る。同じ言語で同じ並びは1回だけ
"""
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "251_probe_language")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "language_probe"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

# ゲームの設定（config.json）を読みに行く先を、検査の置き場へ向ける
os.environ["IML_INSTANTALE_DATA"] = os.path.join(OUT_DIR, "data")

import instantale_modloader as ml                      # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ------------------------------------------------------------ 偽のゲーム
languages = types.ModuleType("scripts.languages")
languages.language = "ja"
languages.translate_dict = {
    "出る": {"ja": "出る", "en": "Leave", "zh-Hant": "離開"},
    "会話する": {"ja": "会話する", "en": "Talk"},
}
languages.pattern_dict = [
    (re.compile("(.+)はいまや仲間と呼べる。"), {"ja": "\\1はいまや仲間と呼べる。", "en": "\\1 is now a companion."}),
]


def tr(text):
    table = languages.translate_dict.get(text) if isinstance(languages.translate_dict, dict) else None
    if isinstance(table, dict):
        return table.get(languages.language, text)
    return text


languages.tr = tr
sys.modules["scripts.languages"] = languages


# ------------------------------------------------------------ 偽の窓口
class FakeLlm(object):
    def __init__(self):
        self.registered = {}

    def on_request(self, owner, ctx, fn=None, *, managers=None, targets=None, after=None, write=None):
        self.registered[owner] = {"fn": fn, "after": after}

    def request_owners(self):
        return list(self.registered)


class FakeLoads(object):
    LOAD, NEW_GAME, TITLE = "load", "new_game", "title"

    def __init__(self):
        self.calls = []

    def on(self, owner, ctx, kinds, before=None, after=None, always=False, write=None, catch_up=False):
        self.calls.append((owner, tuple(kinds), after))


class FakeChoices(object):
    def __init__(self, others):
        self.others = others
        self.provided = []

    def providers(self):
        return list(self.others)

    def provide(self, ctx, screen=None, after=None, owner=None, **kw):
        self.provided.append({"owner": owner, "after": after, "kw": kw})
        return owner

    @staticmethod
    def ours(entry):
        return isinstance(entry, dict) and isinstance(entry.get("mod_choices"), dict)


class Request(object):
    def __init__(self, message, manager="conversation_facilitator",
                 target="scripts.llm.llm_manager:send_request", lang="ja", send_lang=None, borrowed=False):
        self.manager_name = manager
        self.message = message
        self.structure = dict
        self.ns = False
        self.target = target
        self.lang = lang
        self.send_lang = send_lang or lang
        self.borrowed = borrowed
        self.provider = "claude"
        self.result = None
        self.memo = {}
        self.app = None


class Spec(object):
    def __init__(self, cls_name, args):
        self.cls_name, self.args = cls_name, args


# ------------------------------------------------------------ 偽の ctx
class FakeCtx(object):
    _mod = "251_probe_language"
    generation = 7

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.errors = []
        self.targets = []
        self.ready = []
        self.stop = False

    def superseded(self):
        return self.stop

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def jsonl(self, name, **kw):
        return ml.ModContext.jsonl(self, name, **kw)

    def write_json(self, path, data, indent=1):
        return ml.write_json(path, data, indent=indent, report=self.log_exc)

    def on_ready(self, fn, key=None, **kw):
        self.ready.append((key, fn))
        return True

    def log(self, msg, level="INFO"):
        pass

    def log_exc(self, msg):
        self.errors.append(msg)

    def wrap(self, target, **kw):
        """本物と同じく、対象を差し替えて `func(orig, ...)` を呼ばせる（無い対象は飛ばす）。"""
        def decorator(func):
            module_name, _, path = target.partition(":")
            owner = sys.modules.get(module_name)
            parts = path.split(".")
            for part in parts[:-1]:
                owner = getattr(owner, part, None) if owner is not None else None
            if owner is None or not hasattr(owner, parts[-1]):
                return func
            old = getattr(owner, parts[-1])
            old = getattr(old, "__original__", old)

            def wrapper(*args, **kwargs):
                return func(old, *args, **kwargs)
            wrapper.__original__ = old
            setattr(owner, parts[-1], wrapper)
            self.targets.append(target)
            return func
        return decorator


def load_mod():
    name = "language_probe_mod"
    sys.modules.pop(name, None)
    with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    spec = importlib.util.spec_from_file_location(name, os.path.join(MOD_DIR, entry))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def rows_of(name):
    path = os.path.join(OUT_DIR, name)
    if not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def json_of(name):
    with io.open(os.path.join(OUT_DIR, "language_probe", name), encoding="utf-8") as fh:
        return json.load(fh)


def log_text():
    path = os.path.join(OUT_DIR, "language_probe.log")
    if not os.path.exists(path):
        return ""
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


shutil.rmtree(OUT_DIR, ignore_errors=True)
os.makedirs(OUT_DIR, exist_ok=True)
module = load_mod()
if hasattr(sys, module.STORE_ATTR):
    delattr(sys, module.STORE_ATTR)

# ------------------------------------------------------------ 字の割合
print("字の割合")
counts = module.script_counts("ひらがなカタカナ漢字 abc")
check("ひらがな・カタカナ・漢字・英字を数える",
      (counts["hiragana"], counts["katakana"], counts["kanji"], counts["latin"]) == (4, 4, 2, 3), counts)
check("割合は空白を除いた字数で割る", counts["ja_ratio"] == round(10 / 13.0, 3), counts)
check("半角カタカナもカタカナ", module.script_counts("ｶﾀｶﾅ")["katakana"] == 4)
check("英語だけなら 0", module.script_counts("Hello, world.")["ja_ratio"] == 0.0)
check("空・文字列でない物も落ちない", module.script_counts("")["chars"] == 0
      and module.script_counts(None)["ja_ratio"] == 0.0)
rows = module.message_rows([{"role": "system", "content": "あなたは語り手である。"},
                            {"role": "user", "content": [{"type": "text", "text": "Go"}, "north"]},
                            {"role": "user", "content": 12}, "odd"])
check("メッセージごとに role と本文", [row["role"] for row in rows] == ["system", "user", "user", None]
      and rows[1]["text"] == "Go\nnorth" and rows[2]["text"] is None and rows[0]["ja_ratio"] > 0.9, rows)
check("並びでない messages は空", module.message_rows("text") == [] and module.message_rows(None) == [])

# ------------------------------------------------------------ 形の違い
print("形の違い")
data, counts, line = module.dump_translate(["出る"])
check("並びの完全一致の表は型を書いて落ちない", data["type"] == "list" and counts == {} and "list" in line, line)
data, counts, line = module.dump_translate({"出る": "Leave", 3: {"en": 5}})
check("辞書でない値・文字列でない鍵も写す", data["odd_value_types"] == {"str": 1}
      and data["entries"]["3"] == {"en": 5} and counts == {"en": 1}, data)
data, counts, line = module.dump_patterns([1, (re.compile("x"), "no dict"), ("plain", {"en": "y"}),
                                           (re.compile("z", re.I), {"en": "Z"})])
check("壊れた要素を数えて残りを写す", data["count"] == 4 and data["odd"].get("item:int") == 1
      and data["odd"].get("texts:str") == 1 and data["entries"][3]["pattern"] == "z"
      and data["entries"][3]["flags"] & re.I and counts == {"en": 2}, data)
data, counts, line = module.dump_patterns({re.compile("a"): {"en": "A"}})
check("辞書の正規表現の表も読む", data["type"] == "dict" and data["entries"][0]["pattern"] == "a", data)
data, counts, line = module.dump_patterns(None)
check("表が無くても落ちない", data["type"] == "NoneType" and "NoneType" in line, line)

# ------------------------------------------------------------ 仕掛け
fake_llm, fake_loads, fake_choices = FakeLlm(), FakeLoads(), FakeChoices(["106_fix_battle_bgm_restore"])
module.llm, module.loads, module.choices = fake_llm, fake_loads, fake_choices
module.TR_LIMIT = 4
module.PROMPT_LIMIT = 2
ctx = FakeCtx(OUT_DIR)
module.apply(ctx)
store = getattr(sys, module.STORE_ATTR)
flush = store["flush"]

print("仕掛け")
check("tr を包んだ", "scripts.languages:tr" in ctx.targets, ctx.targets)
check("ロード・新規・タイトルの後に登録", fake_loads.calls and fake_loads.calls[0][1] == ("load", "new_game", "title"))
check("送信口の窓口に apply の側を登録", module.OWNER in fake_llm.registered
      and fake_llm.registered[module.OWNER]["after"] is not None)
check("一番先の側と選択肢は on_ready まで待つ", module.OWNER_FIRST not in fake_llm.registered
      and not fake_choices.provided and len(ctx.ready) == 1 and "7" in ctx.ready[0][0], ctx.ready)

# ------------------------------------------------------------ 訳の表
print("訳の表")
flush()
translate = json_of(module.TRANSLATE_DUMP)
patterns = json_of(module.PATTERN_DUMP)
check("完全一致の表を写す", translate["count"] == 2 and translate["entries"]["出る"]["en"] == "Leave"
      and translate["languages"] == {"ja": 2, "en": 2, "zh-Hant": 1}, translate)
check("正規表現は .pattern の文字列", patterns["entries"][0]["pattern"] == "(.+)はいまや仲間と呼べる。"
      and patterns["entries"][0]["texts"]["en"] == "\\1 is now a companion.", patterns)
check("言語の一覧をログへ", "language codes ['en', 'ja', 'zh-Hant']" in log_text(), log_text())
others = json_of(module.OTHER_DUMP)
check("ほかの表は無くても落ちない", others["scripts.world_bulk_text.TEXT"] == {"missing": "module not loaded"}, others)
languages.translate_dict["増えた"] = {"ja": "増えた"}
flush()
check("表は1回だけ書く", json_of(module.TRANSLATE_DUMP)["count"] == 2)

# ------------------------------------------------------------ tr
print("tr")
check("素通り", languages.tr("出る") == "出る" and languages.tr("知らない文") == "知らない文")
languages.tr("出る")
languages.tr(None)
languages.language = "en"
check("英語の訳もそのまま", languages.tr("出る") == "Leave")
languages.tr("会話する")
languages.tr("あふれる文")
languages.tr("あふれる文")
flush()
pairs = rows_of(module.TR_BASENAME)
check("言語と入力の組が初めての物だけ", [(row["lang"], row["in"], row["out"]) for row in pairs]
      == [("ja", "出る", "出る"), ("ja", "知らない文", "知らない文"), ("en", "出る", "Leave"),
          ("en", "会話する", "Talk")], pairs)
summary = json_of(module.SUMMARY_DUMP)
check("呼んだ数・上限の後の数・文字列でない数", summary["tr"]["calls"] == 8 and summary["tr"]["over_limit_calls"] == 2
      and summary["tr"]["non_str_calls"] == 1 and summary["tr"]["recorded"] == 4, summary["tr"])
check("同じ／違うの数を言語ごとに", summary["tr"]["by_language"] == {
    "ja": {"unique": 2, "same": 2, "changed": 0}, "en": {"unique": 2, "same": 0, "changed": 2}},
    summary["tr"]["by_language"])
flush()
check("書いた組は2回書かない", len(rows_of(module.TR_BASENAME)) == 4)

# ------------------------------------------------------------ 送信
print("送信")
_key, ready = ctx.ready[0]
ready()
check("on_ready で一番先の側を登録", module.OWNER_FIRST in fake_llm.registered)
check("ほかの MOD が居れば選択肢の窓口へ", len(fake_choices.provided) == 1
      and fake_choices.provided[0]["owner"] == module.OWNER, fake_choices.provided)
first = fake_llm.registered[module.OWNER_FIRST]["fn"]
probe_fn = fake_llm.registered[module.OWNER]["fn"]
after = fake_llm.registered[module.OWNER]["after"]

original = [{"role": "system", "content": "あなたはTRPGの内部システムである。"},
            {"role": "user", "content": "Leave the town."}]
req = Request(original)
check("先の側は None を返す（書き換えない）", first(req) is None)
check("後の側は何も書かない", probe_fn(req) is None)
req.message = [original[0], {"role": "user", "content": "Leave the town.\n【追加】"}]
after(req)
# 151_ が日本語用の関数を借りて英語の送り口から送った頼み（本文は日本語）
req2 = Request("not a list", target="scripts.llm.english.llm_manager:send_request", lang="ja", send_lang="en",
               borrowed=True)
first(req2)
after(req2)
req3 = Request([{"role": "user", "content": "x"}])
probe_fn(req3)
after(req3)
prompts = rows_of(module.PROMPT_BASENAME)
kinds = [row["kind"] for row in prompts]
check("書き換える前を1行、書き換えられた後をもう1行", kinds == ["request", "rewritten", "request"], kinds)
head = prompts[0]
check("部品・role・字数・割合・全文", head["manager"] == "conversation_facilitator" and head["order"] == "first"
      and [m["role"] for m in head["messages"]] == ["system", "user"]
      and head["messages"][0]["text"] == original[0]["content"] and head["messages"][1]["ja_ratio"] == 0.0
      and head["structure"] == "dict" and head["lang"] == "en", head)
check("鍵やヘッダの欄は無い", not any(key in head for key in ("api_key", "headers")))
check("違ったメッセージだけ", prompts[1]["changed"] == [1] and prompts[1]["id"] == head["id"]
      and prompts[1]["messages"][0]["text"].endswith("【追加】"), prompts[1])
check("並びでない messages も落ちずに1行", prompts[2]["messages"] == [] and prompts[2]["message_type"] == "str",
      prompts[2])
check("送信の言語と送信関数のモジュール（日本語用）", head["send_lang"] == "ja"
      and head["module"] == "scripts.llm.llm_manager" and head["language_module"] is False
      and head["prompt_lang"] == "ja" and head["borrowed"] is False, head)
check("送信の言語と送信関数のモジュール（言語別）", prompts[2]["send_lang"] == "en"
      and prompts[2]["module"] == "scripts.llm.english.llm_manager" and prompts[2]["language_module"] is True,
      prompts[2])
check("借りた頼みは本文の言語が日本語", prompts[2]["prompt_lang"] == "ja" and prompts[2]["borrowed"] is True,
      prompts[2])
flush()
summary = json_of(module.SUMMARY_DUMP)
check("上限を超えた送信は数だけ", summary["prompts"]["requests"] == 3 and summary["prompts"]["recorded"] == 2
      and summary["prompts"]["over_limit"] == 1 and summary["prompts"]["rewritten"] == 1, summary["prompts"])

# ------------------------------------------------------------ 選択肢
print("選択肢")
after_refresh = fake_choices.provided[0]["after"]
app = types.SimpleNamespace(buttons=[
    {"text": "Attack", "spec": Spec("BattlePhaseManager", ["攻撃"])},
    {"text": "盗品を売る", "spec": Spec("ShoppingStartManagerRemake", [object()]), "mod_crime": "x"},
    "odd",
], to_display_buttons=["Attack", "盗品を売る"], language="english")
after_refresh(app)
after_refresh(app)
flush()
picks = rows_of(module.CHOICE_BASENAME)
check("同じ言語で同じ並びは1回", len(picks) == 1, picks)
buttons = picks[0]["buttons"] if picks else []
check("文言・spec・引数・MOD の印", len(buttons) == 3 and buttons[0]["spec"] == "BattlePhaseManager"
      and buttons[0]["args"] == ["攻撃"] and buttons[1]["mod_marks"] == ["mod_crime"]
      and buttons[2]["entry_type"] == "str" and picks[0]["shown"] == ["Attack", "盗品を売る"]
      and picks[0]["app_language"] == "english", buttons)

alone = FakeChoices([module.OWNER])
module.choices = alone
ready()
check("ほかの MOD が居なければ窓口に載らない", not alone.provided and "no other provider" in log_text())

# ------------------------------------------------------------ 言語の設定
print("言語の設定")
fake_loads.calls[0][2](types.SimpleNamespace(label="load_game_new", app=types.SimpleNamespace(
    language="english", world_dict={"language": "english"}, world=types.SimpleNamespace(language="english"))))
text = log_text()
check("世界を開いた後に1行", "language [load_game_new]" in text and "'world_dict': 'english'" in text
      and "'world_attrs': {'language': 'english'}" in text, text[-600:])
check("起動時の行に config.json の言語（読めなければ印）", "language [startup]" in text and "<unreadable>" in text)

languages.translate_dict = ["broken"]
languages.pattern_dict = "broken"
store["dumped"] = False
flush()
check("想定と違う形の表でも落ちずに型を書く", "translate_dict is list" in log_text()
      and "pattern_dict is str" in log_text() and not ctx.errors, ctx.errors)

ctx.stop = True
check("包みのエラーは無い", not ctx.errors, ctx.errors)

print("\n失敗 {} 件".format(len(failures)))
for name in failures:
    print("  - " + name)
if failures:
    sys.exit(1)
print("すべて通った")
