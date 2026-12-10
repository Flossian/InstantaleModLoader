# -*- coding: utf-8 -*-
"""訳の表の抽出の道具（`tools/i18n_extract.py`）と `check_mods.check_lang` を偽の mods フォルダで通す。

    python tools/tests/test_i18n_extract.py

確認するもの:

  拾う       … translator を代入した名前・別のファイルから import した名前・モジュール越しの呼び出し・mark。
               `from instantale_modloader.i18n import translator` の形も。リテラルでない第1引数は拾わない
  並び       … ファイルの相対パス順 → 行順。同じ原文は初めの所だけ
  f-string   … 表で引けないので検査が数える
  追加       … 足りないキーを "" で足す。既存の訳は保つ。ソースに無いキーは残して知らせる
  prune      … ソースに無いキーを消す
  check      … 不足・不要・空の訳・埋め所の食い違い・壊れた JSON・平らでない表で非0。揃えば 0
  init       … 表の無い MOD には既定では作らない。--init で作る。翻訳関数が無い MOD には作らない
  改行       … 既存の CRLF を保ち、二重にしない
  ローダ     … `from . import i18n` の形を拾う
  check_mods … `check_lang` が同じ判定を返す。実物の 409 が通る
  呼び方     … 印の無い定数（名前・別のモジュールの定数・辞書や組の中・入れ子の辞書・別名）、
               埋めた後・つないだ後の文（.format・%・+・f-string）、キーワードと埋め所の食い違い、
               位置で埋める {} / {0}、`_ctx` の食い違いを数える。ローカル変数・引数・内包表記の変数・
               クラスの本体の名前・関数の戻り値・mark 済みの定数・`**kw`・キーワードの無い呼び出しは数えない。
               印の付いた行（`# P:…`）だけに、その種類の問題が出ることで確かめる
  文脈       … `_ctx` つきの呼び出しは文脈つきのキーを足し、文脈なしのキーは文脈なしの呼び出しがあるときだけ。
               文脈つきのキーの埋め所は原文の側で数える。キーの規則が i18n.py と同じ
  原文の言語 … mod.json の "source_lang" の言語の表は作らず、在れば使われない表として数える（check_mods も）。
               --lang ja で日本語の表を作れる。文字列でない source_lang は check_mods が問題に数える
"""

import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

import i18n_extract as X  # noqa: E402
import check_mods         # noqa: E402
from instantale_modloader import i18n as runtime_i18n  # noqa: E402  （check_mods が runtime を sys.path に足す）

FAILURES = []

# 呼び方の検査の種類と、問題の文に含まれる語。
SHAPE_WORDS = {
    "a": ("印の無い",),
    "b": ("埋めた後", "つないだ後", "f-string"),
    "c": ("埋め所と渡すキーワードが違う",),
    "pos": ("位置で埋める",),
    "ctx": ("文脈",),
    "badctx": ("_ctx は文字列リテラル",),
    "reserved": ("予約",),
}


def expected_shapes(text):
    """`# P:a,c` の印から {行: {種類}} を作る。"""
    want = {}
    for number, line in enumerate(text.splitlines(), 1):
        if "# P:" in line:
            want[number] = set(line.split("# P:", 1)[1].strip().split(","))
    return want


def check_shapes(label, folder, sources):
    """印の付いた行に、その種類の問題だけが出るか。sources は {相対パス: ソース}。"""
    got = X.extract(folder)
    by_file = {}
    for path, line, message in got["dynamic"]:
        by_file.setdefault(os.path.normcase(os.path.abspath(path)), {}).setdefault(line, []).append(message)
    for rel, text in sources.items():
        path = os.path.normcase(os.path.abspath(os.path.join(folder, rel)))
        found = by_file.get(path, {})
        want = expected_shapes(text)
        for line, kinds in sorted(want.items()):
            messages = found.get(line, [])
            for kind in sorted(kinds):
                check("{} {}:{} は {}".format(label, rel, line, kind),
                      any(word in message for message in messages for word in SHAPE_WORDS[kind]), messages)
            stray = [message for message in messages
                     if not any(word in message for kind in kinds for word in SHAPE_WORDS[kind])]
            check("{} {}:{} にほかの問題が出ない".format(label, rel, line), not stray, stray)
        extra = {line: messages for line, messages in found.items() if line not in want}
        check("{} {} の印の無い行には出ない".format(label, rel), not extra, extra)
    return got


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


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def read_json(path):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def run(*argv):
    out = io.StringIO()
    code = X.main(list(argv), mods_dir=MODS, loader_dir=LOADER, out=out)
    return code, out.getvalue()


# main() は道具の画面と同じく言語を決める（IML_LANG → ゲームの config.json）。
# 開発機のゲームの言語で出力の言語が変わらないよう、日本語に固定した
saved_lang_env = os.environ.get("IML_LANG")
os.environ["IML_LANG"] = "ja"
tmp = tempfile.mkdtemp(prefix="i18n_extract_test_")
MODS = os.path.join(tmp, "mods")
LOADER = os.path.join(tmp, "loader")
try:
    good = os.path.join(MODS, "500_good")
    write(os.path.join(good, "mod.json"), '{"entry": "main.py"}\n')
    write(os.path.join(good, "main.py"),
          "from instantale_modloader import frames, i18n\n"
          "from . import text\n"
          "t = i18n.translator(__file__)\n"
          "KIND = i18n.mark('印の原文')\n"
          "def apply(ctx):\n"
          "    t('一つ目')\n"
          "    t('{name}は来た', name='x')\n"
          "    t(KIND)\n"
          "    text.t('三つ目')\n"
          "    t('一つ目')\n"
          "    frames.short('拾わない')\n")
    write(os.path.join(good, "text.py"),
          "from instantale_modloader import i18n as _i18n\n"
          "t = _i18n.translator(__file__)\n"
          "TITLE = t('表の題')\n")
    write(os.path.join(good, "rules.py"),
          "from .text import t as tr\n"
          "from .relay import tt\n"
          "def rule():\n"
          "    return tr('二つ目'), tt('連鎖')\n")
    write(os.path.join(good, "relay.py"),
          "from .text import t as tt\n")
    write(os.path.join(good, "parts", "view.py"),
          "from instantale_modloader.i18n import translator, mark as m\n"
          "from .. import text\n"
          "tv = translator(__file__)\n"
          "HEAD = m('六つ目')\n"
          "def draw():\n"
          "    return tv('五つ目') + text.t('四つ目') + text.TITLE\n")

    plain = os.path.join(MODS, "501_plain")
    write(os.path.join(plain, "mod.json"), '{"entry": "main.py"}\n')
    write(os.path.join(plain, "main.py"), "def t(x):\n    return x\nt('拾わない')\n")

    fresh = os.path.join(MODS, "502_fresh")
    write(os.path.join(fresh, "mod.json"), '{"entry": "main.py"}\n')
    write(os.path.join(fresh, "main.py"),
          "from instantale_modloader import i18n\nt = i18n.translator(__file__)\nt('新しい')\n")

    dynamic = os.path.join(MODS, "503_dynamic")
    write(os.path.join(dynamic, "mod.json"), '{"entry": "main.py"}\n')
    write(os.path.join(dynamic, "main.py"),
          "from instantale_modloader import i18n\nt = i18n.translator(__file__)\n"
          "n = 1\nt(f'{n}個')\nt('固定')\n")
    write(os.path.join(dynamic, "lang", "en.json"), '{\n  "固定": "fixed"\n}\n')

    write(os.path.join(LOADER, "__init__.py"), "")
    write(os.path.join(LOADER, "part.py"),
          "from . import i18n\nt = i18n.translator(__file__)\nt('ローダの文')\n")

    print("拾う・並び")
    got = X.extract(good)
    keys = [key for key, _path, _line in got["keys"]]
    want = ["印の原文", "一つ目", "{name}は来た", "三つ目",   # main.py（mark の4行目が先）
            "六つ目", "五つ目", "四つ目",                   # parts/view.py
            "二つ目", "連鎖",                               # rules.py（relay.py は呼び出しが無い）
            "表の題"]                                       # text.py
    check("ファイルの相対パス順 → 行順、同じ原文は1回", keys == want, keys)
    check("translator を代入していない t は拾わない", X.extract(plain)["keys"] == [])
    check("ローダの from . import i18n", [k for k, _p, _l in X.extract(LOADER, is_loader=True)["keys"]]
          == ["ローダの文"])
    check("ローダの外では from . import i18n を i18n とみなさない",
          X.extract(LOADER, is_loader=False)["keys"] == [])
    got_dynamic = X.extract(dynamic)
    check("f-string は dynamic に", len(got_dynamic["dynamic"]) == 1
          and [k for k, _p, _l in got_dynamic["keys"]] == ["固定"], got_dynamic)

    print("init")
    code, text = run()
    check("既定では表の無い MOD に作らない", code == 0
          and not os.path.exists(X.table_path(fresh, "en"))
          and not os.path.exists(X.table_path(good, "en")), text)
    code, text = run("--init", "501_plain")
    check("翻訳関数の無い MOD には --init でも作らない（非0）", code != 0
          and not os.path.exists(X.table_path(plain, "en")), text)
    code, text = run("--init", "502_fresh")
    check("--init で作る", code == 0 and read_json(X.table_path(fresh, "en")) == {"新しい": ""}, text)
    code, text = run("no_such_mod")
    check("知らないフォルダ名は非0", code == 2, text)

    print("追加")
    write(X.table_path(good, "en"), json.dumps(
        {"古い": "old", "二つ目": "second", "一つ目": "first"}, ensure_ascii=False, indent=2) + "\n")
    code, text = run("500_good")
    table = read_json(X.table_path(good, "en"))
    check("足りないキーを空で足し、並びはソース順、ソースに無いキーは末尾に残す",
          list(table) == want + ["古い"], list(table))
    check("既存の訳は保つ", table["一つ目"] == "first" and table["二つ目"] == "second"
          and table["古い"] == "old" and table["三つ目"] == "")
    check("ソースに無いキーを知らせる", code == 0 and "古い" in text and "--prune" in text, text)
    before = read(X.table_path(good, "en"))
    run("500_good")
    check("2回目は何も変えない", read(X.table_path(good, "en")) == before)

    print("check")
    code, text = run("--check", "500_good")
    check("空の訳・不要なキーで非0", code != 0 and "訳が空" in text and "ソースに無い原文が表にある" in text,
          text)
    problems = X.check_folder(good)
    check("check_mods.check_lang は check_folder と同じ", check_mods.check_lang(good) == problems)

    print("prune")
    code, text = run("--prune", "500_good")
    table = read_json(X.table_path(good, "en"))
    check("ソースに無いキーを消す", "古い" not in table and list(table) == want, list(table))

    print("揃ったら 0")
    filled = {key: "EN " + key for key in want}
    filled["{name}は来た"] = "{name} came"
    write(X.table_path(good, "en"), json.dumps(filled, ensure_ascii=False, indent=2) + "\n")
    code, text = run("--check", "500_good")
    check("--check が 0", code == 0, text)
    check("check_lang も空", check_mods.check_lang(good) == [], check_mods.check_lang(good))

    print("食い違い")
    filled["{name}は来た"] = "{nam} came"
    write(X.table_path(good, "en"), json.dumps(filled, ensure_ascii=False, indent=2) + "\n")
    code, text = run("--check", "500_good")
    check("埋め所の食い違いで非0", code != 0 and "埋め所" in text, text)
    del filled["表の題"]
    filled["{name}は来た"] = "{name} came"
    write(X.table_path(good, "en"), json.dumps(filled, ensure_ascii=False, indent=2) + "\n")
    code, text = run("--check", "500_good")
    check("ソースのキーの抜けで非0", code != 0 and "表に無い" in text, text)
    code, text = run("--check", "503_dynamic")
    check("f-string で非0", code != 0 and "f-string" in text, text)
    zh = X.table_path(good, "zh-Hant")
    write(zh, "{ broken")
    msgs = [message for _p, _w, message in check_mods.check_lang(good)]
    check("check_lang は lang/*.json を全部見る（壊れた JSON）",
          any("JSON として読めない" in m for m in msgs), msgs)
    write(zh, json.dumps({"一つ目": {"nested": 1}}, ensure_ascii=False))
    msgs = [message for _p, _w, message in check_mods.check_lang(good)]
    check("平らでない表", any("文字列ではない" in m for m in msgs), msgs)
    write(zh, '{"一つ目": "a", "一つ目": "b"}')
    msgs = [message for _p, _w, message in check_mods.check_lang(good)]
    check("同じキーが2回", any("2回" in m for m in msgs), msgs)
    code, text = run("--lang", "zh-Hant", "500_good")
    check("壊れた表は書き換えずに非0", code != 0 and read(zh) == '{"一つ目": "a", "一つ目": "b"}', text)
    os.remove(zh)
    check("表の無い MOD は check_lang が何も見ない", check_mods.check_lang(plain) == [])

    print("改行")
    crlf = json.dumps({"新しい": "new", "消えた": "gone"}, ensure_ascii=False, indent=2) \
        .replace("\n", "\r\n") + "\r\n"
    write(X.table_path(fresh, "en"), crlf)
    run("502_fresh")
    raw = read(X.table_path(fresh, "en"))
    check("CRLF を保つ", "\r\n" in raw and "\r\r\n" not in raw and raw.count("\n") == raw.count("\r\n"),
          repr(raw))
    run("--prune", "502_fresh")
    check("CRLF のまま prune", read(X.table_path(fresh, "en")) == '{\r\n  "新しい": "new"\r\n}\r\n',
          repr(read(X.table_path(fresh, "en"))))

    print("埋め所の読み方")
    check("名前の集合", X.placeholders("{a}と{b}と{a}") == {"a", "b"})
    check("{{ }} は埋め所でない", X.placeholders("{{a}}") == set())
    check("壊れた書式でも落ちない", X.placeholders("{a") == set() and X.placeholders("{a}{") == {"a"})

    print("呼び方")
    shapes = os.path.join(MODS, "504_shapes")
    shape_main = (
        "from instantale_modloader import i18n\n"
        "from . import rules\n"
        "from .rules import IMPORTED_PLAIN, IMPORTED_MARK as RENAMED_MARK\n"
        "t = i18n.translator(__file__)\n"
        "PLAIN = '印なし'\n"
        "MARKED = i18n.mark('印あり')\n"
        "NAMES = {'a': i18n.mark('甲'), 'b': '乙', '鍵は見ない': i18n.mark('丙')}\n"
        "GOOD = {'a': i18n.mark('丁'), 'b': {'c': i18n.mark('戊')}, 'k': ('{x}', i18n.mark('己'))}\n"
        "NESTED_BAD = {'a': {'b': '庚'}}\n"
        "TEMPLATE = i18n.mark('{name}が来た')\n"
        "ALIAS = MARKED\n"
        "ALIAS_PLAIN = PLAIN\n"
        "ASCII = 'plain ascii'\n"
        "CTX_MARK = i18n.mark('素材', _ctx='札')\n"
        "if True:\n"
        "    BRANCH = '枝の印なし'\n"
        "\n"
        "\n"
        "def apply(ctx, arg, obj, **kw):\n"
        "    local = 'ローカル'\n"
        "    t(PLAIN)  # P:a\n"
        "    t(MARKED)\n"
        "    t(NAMES['a'])  # P:a\n"
        "    t(NAMES.get('a'))  # P:a\n"
        "    t(GOOD['a'])\n"
        "    t(GOOD['b']['c'])\n"
        "    t(GOOD['k'][1], x=1)\n"
        "    t(NESTED_BAD['a']['b'])  # P:a\n"
        "    t(rules.RULE_PLAIN)  # P:a\n"
        "    t(rules.RULE_MARK)\n"
        "    t(rules.RULE_NAMES[0])\n"
        "    t(IMPORTED_PLAIN)  # P:a\n"
        "    t(RENAMED_MARK)\n"
        "    t(ALIAS)\n"
        "    t(ALIAS_PLAIN)  # P:a\n"
        "    t(BRANCH)  # P:a\n"
        "    t(ASCII)\n"
        "    t(local)\n"
        "    t(arg)\n"
        "    t(rules.func())\n"
        "    t(obj.PLAIN)\n"
        "    t('{}は'.format(local))  # P:b\n"
        "    t('%sは' % local)  # P:b\n"
        "    t('前' + local)  # P:b\n"
        "    t(local + '後' + local)  # P:b\n"
        "    t(PLAIN.format(x=1))  # P:b\n"
        "    t(f'{local}')  # P:b\n"
        "    t(local + local)\n"
        "    t(rules.func().format(x=1))\n"
        "    t('{name}が来た', name=1)\n"
        "    t('{name}が来た', nam=1)  # P:c\n"
        "    t(TEMPLATE, name=1)\n"
        "    t(TEMPLATE, nam=1)  # P:c\n"
        "    t(TEMPLATE)\n"
        "    t('{name}と{age}', name=1)  # P:c\n"
        "    t('{name}が来た', **kw)\n"
        "    t('{name}が来た', **{'nam': 1})\n"
        "    t('{0}個')  # P:pos\n"
        "    t('{}個', n=1)  # P:pos,c\n"
        "    t('{who.name}の{items[0]}', who=1, items=2)\n"
        "    t(local, nam=1)\n"
        "    t('素材', _ctx='札')\n"
        "    t('{n}個', _ctx='数', n=1)\n"
        "    t(CTX_MARK, _ctx='札')\n"
        "    t(CTX_MARK)  # P:ctx\n"
        "    t(MARKED, _ctx='札')  # P:ctx\n"
        "    t('素材', _ctx=local)  # P:badctx\n"
        "\n"
        "    def inner(PLAIN):\n"
        "        return t(PLAIN)\n"
        "\n"
        "    def inner2():\n"
        "        PLAIN = '局所'\n"
        "        return t(PLAIN)\n"
        "    t(PLAIN)  # P:a\n"
        "    return [t(PLAIN) for PLAIN in ()], inner, inner2, (lambda NAMES: t(NAMES['b']))\n"
        "\n"
        "\n"
        "class Panel(object):\n"
        "    PLAIN = '属性'\n"
        "    LABEL = t(PLAIN)\n"
        "\n"
        "    def draw(self):\n"
        "        return t(PLAIN)  # P:a\n"
        "\n"
        "\n"
        "def uses_global():\n"
        "    global PLAIN\n"
        "    PLAIN = 'x'\n"
        "    return t(PLAIN)  # P:a\n")
    shape_rules = (
        "from instantale_modloader import i18n\n"
        "RULE_PLAIN = '規則の印なし'\n"
        "RULE_MARK = i18n.mark('規則の印あり')\n"
        "RULE_NAMES = (i18n.mark('規則一'), i18n.mark('規則二'))\n"
        "IMPORTED_PLAIN = '取り込みの印なし'\n"
        "IMPORTED_MARK = i18n.mark('取り込みの印あり')\n"
        "MARK_DYNAMIC = i18n.mark(f'{RULE_PLAIN}')  # P:b\n"
        "MARK_POSITIONAL = i18n.mark('{0}だ')  # P:pos\n"
        "MARK_BAD_CTX = i18n.mark('文', _ctx=RULE_PLAIN)  # P:badctx\n"
        "\n"
        "\n"
        "def func():\n"
        "    return 'x'\n")
    write(os.path.join(shapes, "mod.json"), '{"entry": "main.py"}\n')
    write(os.path.join(shapes, "main.py"), shape_main)
    write(os.path.join(shapes, "rules.py"), shape_rules)
    got_shapes = check_shapes("504", shapes, {"main.py": shape_main, "rules.py": shape_rules})
    shape_keys = [key for key, _p, _l in got_shapes["keys"]]
    write(X.table_path(shapes, "en"), json.dumps(
        {key: "x" for key in shape_keys}, ensure_ascii=False, indent=2) + "\n")
    lines = {line for _path, line, _message in got_shapes["dynamic"]}
    problems = check_mods.check_lang(shapes)
    check("check_lang に行つきで出る",
          {where for _p, where, _m in problems} >= {"line {}".format(line) for line in lines}, problems)
    code, text = run("--check", "504_shapes")
    check("--check が非0", code != 0 and "印の無い定数 PLAIN" in text, text)

    print("文脈")
    check("キーの規則が i18n.py と同じ",
          X.CONTEXT_KEYWORD == runtime_i18n.CONTEXT_KEYWORD and X.CONTEXT_SEP == runtime_i18n.CONTEXT_SEP
          and all(X.context_key(text, ctx) == runtime_i18n.context_key(text, ctx)
                  for text, ctx in (("素材", "札"), ("素材", None), ("素材", ""), ("{n}個", "数"))))
    check("文脈つきと文脈なしの呼び出しの両方があれば両方のキー",
          "素材\n#札" in shape_keys and "素材" in shape_keys, shape_keys)
    check("印の文脈もキーになる（同じキーは1回）", shape_keys.count("素材\n#札") == 1, shape_keys)
    ctx_mod = os.path.join(MODS, "505_context")
    write(os.path.join(ctx_mod, "mod.json"), '{"entry": "main.py"}\n')
    write(os.path.join(ctx_mod, "main.py"),
          "from instantale_modloader import i18n\n"
          "t = i18n.translator(__file__)\n"
          "HEAD = i18n.mark('印だけ', _ctx='欄')\n"
          "t('札だけ', _ctx='見出し')\n"
          "t('{n}個', _ctx='数', n=1)\n"
          "t(HEAD, _ctx='欄')\n")
    ctx_keys = [key for key, _p, _l in X.extract(ctx_mod)["keys"]]
    check("文脈なしのキーは文脈なしの呼び出しが無ければ足さない",
          ctx_keys == ["印だけ\n#欄", "札だけ\n#見出し", "{n}個\n#数"], ctx_keys)
    code, text = run("--init", "505_context")
    check("--init で文脈つきのキーを空で足す",
          code == 0 and read_json(X.table_path(ctx_mod, "en")) == {key: "" for key in ctx_keys}, text)
    code, text = run("--check", "505_context")
    check("文脈つきのキーの空の訳は問題", code != 0 and "訳が空" in text, text)
    write(X.table_path(ctx_mod, "en"), json.dumps(
        {"印だけ\n#欄": "Only mark", "札だけ\n#見出し": "Tag only", "{n}個\n#数": "{n} pcs"},
        ensure_ascii=False, indent=2) + "\n")
    check("文脈つきのキーの埋め所は原文の側で数える", check_mods.check_lang(ctx_mod) == [],
          check_mods.check_lang(ctx_mod))
    write(X.table_path(ctx_mod, "en"), json.dumps(
        {"印だけ\n#欄": "Only mark", "札だけ\n#見出し": "Tag only", "{n}個\n#数": "{m} pcs"},
        ensure_ascii=False, indent=2) + "\n")
    check("文脈つきのキーでも埋め所の食い違いは問題",
          any("埋め所" in message for _p, _w, message in check_mods.check_lang(ctx_mod)))

    print("素のモジュールの印・予約の名前")
    bare_mod = os.path.join(MODS, "506_bare_mark")
    write(os.path.join(bare_mod, "mod.json"), '{"entry": "main.py"}\n')
    bare_sources = {
        "catalog.py": ("def mark(text):\n"
                       "    \"\"\"印（i18n を読まない素のモジュール）。\"\"\"\n"
                       "    return text\n"
                       "KIND = mark('素の印')\n"
                       "NAMES = {'a': mark('素の辞書')}\n"
                       "PLAIN = '印なし'\n"),
        "other.py": ("def mark(text):\n"
                     "    return text + '!'\n"
                     "X = mark('拾わない印')\n"),
        "main.py": ("from instantale_modloader import i18n\n"
                    "from . import catalog, other\n"
                    "t = i18n.translator(__file__)\n"
                    "def apply(ctx):\n"
                    "    t(catalog.KIND)\n"
                    "    t(catalog.NAMES['a'])\n"
                    "    t(catalog.PLAIN)  # P:a\n"
                    "    t(other.X)\n"
                    "    t('{_ctx}の札')  # P:reserved\n"
                    "    i18n.mark('{_ctx}だけ')  # P:reserved\n"),
    }
    for rel, text in bare_sources.items():
        write(os.path.join(bare_mod, rel), text)
    got = check_shapes("素の印", bare_mod, bare_sources)
    bare_keys = [k for k, _p, _l in got["keys"]]
    check("素の def mark(text): return text の呼び出しを印として拾う（本体が別のことをする mark は拾わない）",
          bare_keys == ["素の印", "素の辞書", "{_ctx}の札", "{_ctx}だけ"], bare_keys)
    check("予約の名前は check_mods でも問題", any("予約" in message for _p, _w, message in check_mods.check_lang(bare_mod))
          or not os.path.exists(X.table_path(bare_mod, "en")))
    code, text = run("--init", "506_bare_mark")
    check("check_mods も素の印を表のキーに数える（表を作った後）",
          read_json(X.table_path(bare_mod, "en")) == {key: "" for key in bare_keys}
          and any("予約" in message for _p, _w, message in check_mods.check_lang(bare_mod)), text)
    check("予約の名前は i18n.py と同じ", X.RESERVED_FIELDS == frozenset([runtime_i18n.CONTEXT_KEYWORD,
                                                                      runtime_i18n.LANG_KEYWORD]))

    print("実物")
    real = os.path.join(X.MODS_DIR, [name for name in os.listdir(X.MODS_DIR)
                                     if name.endswith("_fix_crafted_item_type")][0])
    check("409 の原文", [k for k, _p, _l in X.extract(real)["keys"]] == ["回復", "疲労負荷"])
    check("409 の表が通る", check_mods.check_lang(real) == [], check_mods.check_lang(real))

    print("原文の言語")
    en_mod = os.path.join(MODS, "600_english")
    write(os.path.join(en_mod, "mod.json"), '{"entry": "main.py", "source_lang": "en"}\n')
    write(os.path.join(en_mod, "main.py"),
          "from instantale_modloader import i18n\n"
          "t = i18n.translator(__file__)\n"
          "def apply(ctx):\n"
          "    t('Stayed at the inn.')\n")
    check("source_lang_of は mod.json の値", X.source_lang_of(en_mod) == "en" and X.source_lang_of(good) == "ja")
    code, text = run("--init", "600_english")
    check("原文の言語（既定の en）の表は作らない",
          code == 1 and not os.path.isfile(os.path.join(en_mod, "lang", "en.json")) and "原文の言語" in text, text)
    code, text = run("--lang", "ja", "--init", "600_english")
    check("--lang ja --init で日本語の表を作る", code == 0
          and read_json(os.path.join(en_mod, "lang", "ja.json")) == {"Stayed at the inn.": ""}, text)
    write(os.path.join(en_mod, "lang", "ja.json"), '{"Stayed at the inn.": "宿に泊まった。"}\n')
    code, text = run("--check", "--lang", "ja", "600_english")
    check("日本語の表の検査が通る", code == 0, text)
    code, text = run("--check", "600_english")
    check("原文の言語の表が無ければ --check は何も言わない", code == 0 and "600_english" not in text, text)
    write(os.path.join(en_mod, "lang", "en.json"), '{"Stayed at the inn.": "x"}\n')
    found = check_mods.check_lang(en_mod)
    check("原文の言語の表は使われない表として問題に数える（check_mods も同じ）",
          [message for _p, _w, message in found] == ["原文の言語（en）の表は使われない"], found)
    code, text = run("--check", "600_english")
    check("--check も原文の言語の表を問題に数える", code == 1 and "原文の言語（en）の表は使われない" in text, text)
    code, text = run("--check", "--lang", "ja")
    check("原文が日本語の MOD には ja の表を求めない", "500_good" not in text, text)

    def manifest_problems(folder_name):
        saved_dir = check_mods.MODS_DIR
        check_mods.MODS_DIR = MODS
        try:
            found, _notes = check_mods.check_manifest(folder_name, check_mods.ml._manifest(MODS, folder_name))
        finally:
            check_mods.MODS_DIR = saved_dir
        return [message for _p, _w, message in found if "source_lang" in message]

    check("check_mods: 言語コードの source_lang は通す", manifest_problems("600_english") == [])
    bad_mod = os.path.join(MODS, "601_bad_source")
    write(os.path.join(bad_mod, "mod.json"), '{"entry": "main.py", "source_lang": 3}' + chr(10))
    write(os.path.join(bad_mod, "main.py"), "")
    got = manifest_problems("601_bad_source")
    check("check_mods: 文字列でない source_lang は問題", len(got) == 1, got)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
    if saved_lang_env is None:
        os.environ.pop("IML_LANG", None)
    else:
        os.environ["IML_LANG"] = saved_lang_env

if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("OK")
