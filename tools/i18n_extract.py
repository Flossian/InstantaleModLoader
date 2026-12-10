# -*- coding: utf-8 -*-
"""MOD とローダのソースから訳す原文を拾い、`lang/<言語>.json` を揃える（TECH.md §5.17）。ゲーム不要。

    python tools/i18n_extract.py                    表の在る MOD に足りないキーを "" で足す（en）
    python tools/i18n_extract.py --check            書き換えずに食い違いを出す。あれば終了コード 1
    python tools/i18n_extract.py --prune            ソースから消えたキーを表から消す
    python tools/i18n_extract.py --lang zh-Hant     別の言語の表
    python tools/i18n_extract.py --init 409_fix_crafted_item_type   表の無い MOD に表を作る
    python tools/i18n_extract.py 409_fix_crafted_item_type          その MOD だけ（ローダは instantale_modloader）
    python tools/i18n_extract.py tools              道具の画面（tools の直下の .py。表は tools/lang/）
    python tools/i18n_extract.py --lang ja --init my_mod   原文が英語の MOD（mod.json の "source_lang": "en"）に日本語の表を作る

原文の言語（`mod.json` の `"source_lang"`。無ければ ja）の表は作らない。在れば使われない表として問題に数える。

拾うもの（MOD のコードは import せず、ast で読む）:

  * `i18n.translator(...)` を代入した名前への呼び出しの第1引数の文字列リテラル
  * その名前を同じ MOD の別のモジュールから import した名前（`from .rules import t`）と、
    import したモジュール越しの呼び出し（`from . import rules` → `rules.t("…")`）
  * `i18n.mark("…")` の引数
  * i18n を読まない素のモジュールが直下に持つ `def mark(text): return text` の呼び出しの引数（`i18n.mark` と同じ印）
  * `_ctx="…"` のある呼び出しは文脈つきのキー（`原文 + "\\n#" + 文脈`）

表で引けない呼び方も問題に数える（`dynamic`）:

  * 第1引数が f-string・`.format(...)`・`%` の整形・文字列リテラルを含む `+` の連結
  * 第1引数が、同じ MOD のモジュール直下の、印（`mark`）の無い日本語の文字列の定数
    （辞書・組・リストの定数は、中の日本語の文字列が1つでも印なしなら）
  * 呼び出しのキーワードと原文の埋め所（`{name}`）の名前が違う。原文の `{}`・`{0}` はそれ自体
  * `_ctx` が文字列リテラルでない。印の文脈と使う所の文脈が違う
  * 原文の埋め所の名前が予約の `_ctx`・`_lang`（翻訳関数が取り去るので埋められない）

並びは原文の出現順（ファイルの相対パス順 → 行順）。既存の訳は保つ。
検査の本体（`check_folder`）は `tools/check_mods.py` も使う。
"""

import argparse
import ast
import io
import json
import os
import re
import string
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
MODS_DIR = os.path.join(ROOT, "runtime", "mods")
LOADER_DIR = os.path.join(ROOT, "runtime", "instantale_modloader")
LOADER_NAME = "instantale_modloader"
# 道具の画面（gui.py・modtool.py）の文。直下の .py だけを見る（tests・drive の下は見ない）
TOOLS_NAME = "tools"
LANG_DIRNAME = "lang"
MANIFEST_NAME = "mod.json"
DEFAULT_LANG = "en"
# 原文の言語の既定と、mod.json でそれを替える項目。i18n.py の SOURCE_LANG / SOURCE_LANG_KEY と同じ値
SOURCE_LANG = "ja"
SOURCE_LANG_KEY = "source_lang"

# 翻訳関数を作る関数・印の関数の名前（runtime/instantale_modloader/i18n.py）。
TRANSLATOR_FUNC = "translator"
MARK_FUNC = "mark"
I18N_MODULE = "instantale_modloader.i18n"
MOD_PACKAGE_PREFIX = "instantale_mod_"

# 文脈つきのキーの決まり。i18n.py の CONTEXT_KEYWORD / CONTEXT_SEP と同じ値
# （ここは MOD のソースを ast で読むだけで、定数はローダから借りない。一致は tools/tests/test_i18n_extract.py が確かめる）。
CONTEXT_KEYWORD = "_ctx"
CONTEXT_SEP = "\n#"

# 原文の埋め所に使えない名前（翻訳関数が埋め込みの値にせず取り去るキーワード）。
LANG_KEYWORD = "_lang"
RESERVED_FIELDS = frozenset([CONTEXT_KEYWORD, LANG_KEYWORD])

# 「日本語を含む」の判定に使う字（かな・漢字・全角の記号と英数）。
_JAPANESE = re.compile("[　-ヿ㐀-䶿一-鿿豈-﫿＀-￯]")

# 定数の別名を辿る深さの上限（`A = B`、別のモジュールからの import の連鎖）。
_MAX_DEPTH = 8

# 画面（標準出力）の文の訳。日本語の原文をキーに `tools/lang/<言語>.json` を引く（TECH.md §5.17）。
# ローダの翻訳関数を借りるので、import した時点で `runtime/` を載せる（tests が import しても落ちない）。
# 言語は `main()` が決める。import しただけでは決めない。
_RUNTIME_DIR = os.path.join(ROOT, "runtime")
if os.path.isdir(os.path.join(_RUNTIME_DIR, LOADER_NAME)) and _RUNTIME_DIR not in sys.path:
    sys.path.insert(0, _RUNTIME_DIR)
from instantale_modloader import i18n  # noqa: E402

t = i18n.translator(__file__)


def context_key(text, context=None):
    """表のキー。i18n.context_key と同じ規則（文脈が空なら原文そのもの）。"""
    if isinstance(context, str) and context:
        return text + CONTEXT_SEP + context
    return text


# --------------------------------------------------------------------------
# ソースを読む
# --------------------------------------------------------------------------
def source_files(folder, flat=False):
    """フォルダの中の .py を相対パス順に返す（`__pycache__` を除き、サブフォルダも辿る）。

    `flat` なら直下のファイルだけ（`tools` は直下の道具だけを見て、`tests`・`drive` の下は見ない）。
    """
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [] if flat else sorted(d for d in dirnames if d != "__pycache__")
        found.extend(os.path.join(dirpath, f) for f in filenames if f.endswith(".py"))
    return sorted(found, key=lambda p: os.path.relpath(p, folder).replace(os.sep, "/"))


def _dotted(node):
    """`a.b.c` の形の式を文字列に。名前と属性だけでできていなければ None。"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


class _Module(object):
    """1ファイルぶんの読み取り結果。"""

    def __init__(self, path, tree):
        self.path = path
        self.tree = tree
        self.i18n_names = set()        # i18n モジュールを指す名前（`i18n` / `instantale_modloader.i18n`）
        self.translator_funcs = set()  # `translator` 関数を指す名前
        self.mark_funcs = set()        # `mark` 関数を指す名前
        self.local_t = set()           # このファイルで translator(...) を代入した名前
        self.imported_t = []           # (名前, 相手のファイル, 相手での名前)
        self.module_aliases = {}       # 名前 -> 同じ MOD の別のファイル
        self.t_names = set()
        self.constants = {}            # モジュール直下で代入した名前 -> [値のノード]


def _collect_constants(module):
    """モジュール直下の代入（`if`・`try`・`with` の中も）を名前ごとに集める。関数とクラスの中は見ない。"""
    def bind(target, value):
        if isinstance(target, ast.Name):
            module.constants.setdefault(target.id, []).append(value)
        elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) \
                and len(target.elts) == len(value.elts):
            for sub_target, sub_value in zip(target.elts, value.elts):
                bind(sub_target, sub_value)

    def visit(statements):
        for stmt in statements:
            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    bind(target, stmt.value)
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                bind(stmt.target, stmt.value)
            elif isinstance(stmt, ast.If):
                visit(stmt.body)
                visit(stmt.orelse)
            elif isinstance(stmt, ast.Try):
                visit(stmt.body)
                for handler in stmt.handlers:
                    visit(handler.body)
                visit(stmt.orelse)
                visit(stmt.finalbody)
            elif isinstance(stmt, ast.With):
                visit(stmt.body)

    visit(module.tree.body)


def _package_dir(folder, path):
    """そのファイルの `from . import` が指すフォルダ。MOD の直下のファイルは MOD のフォルダ。"""
    here = os.path.dirname(path)
    return folder if os.path.normcase(here) == os.path.normcase(folder) else here


def _module_file(base, dotted):
    """`base` から `a.b` を辿ったファイル（`a/b.py` か `a/b/__init__.py`）。無ければ None。"""
    path = os.path.join(base, *dotted.split(".")) if dotted else base
    for candidate in (path + ".py", os.path.join(path, "__init__.py")):
        if os.path.isfile(candidate):
            return os.path.normcase(os.path.abspath(candidate))
    return None


def _relative_base(folder, path, level):
    base = _package_dir(folder, path)
    for _ in range(max(0, level - 1)):
        base = os.path.dirname(base)
    return base


def _read_module(folder, path, is_loader, problems):
    try:
        with io.open(path, encoding="utf-8") as fh:
            source = fh.read()
        tree = ast.parse(source, filename=path)
    except Exception as exc:
        problems.append((path, "<file>", t("読めない: {error}", error=exc)))
        return None
    module = _Module(os.path.normcase(os.path.abspath(path)), tree)
    own_package = MOD_PACKAGE_PREFIX + os.path.basename(folder)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == I18N_MODULE:
                    module.i18n_names.add(alias.asname or I18N_MODULE)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _relative_base(folder, path, node.level)
                from_name = node.module or ""
            elif node.module and (node.module == own_package
                                  or node.module.startswith(own_package + ".")):
                base = folder
                from_name = node.module[len(own_package):].lstrip(".")
            else:
                base = None
                from_name = node.module or ""
            for alias in node.names:
                bound = alias.asname or alias.name
                # i18n 本体を指す import
                if node.level == 0 and node.module == "instantale_modloader" \
                        and alias.name == "i18n":
                    module.i18n_names.add(bound)
                    continue
                if is_loader and node.level == 1 and not node.module and alias.name == "i18n":
                    module.i18n_names.add(bound)
                    continue
                points_to_i18n = (node.level == 0 and node.module == I18N_MODULE) \
                    or (is_loader and node.level == 1 and node.module == "i18n")
                if points_to_i18n:
                    if alias.name == TRANSLATOR_FUNC:
                        module.translator_funcs.add(bound)
                    elif alias.name == MARK_FUNC:
                        module.mark_funcs.add(bound)
                    continue
                if base is None:
                    continue
                # 同じ MOD の別のファイル
                target = _module_file(base, ".".join(p for p in (from_name, alias.name) if p))
                if target is not None:
                    module.module_aliases[bound] = target
                    continue
                target = _module_file(base, from_name)
                if target is not None:
                    module.imported_t.append((bound, target, alias.name))
    # i18n を読まない素のモジュール（設定画面と共有するもの）の印: モジュール直下の `def mark(text): return text`
    for node in tree.body:
        if _is_plain_mark_def(node):
            module.mark_funcs.add(node.name)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call) \
                and _is_translator_call(module, node.value):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    module.local_t.add(target.id)
    module.t_names = set(module.local_t)
    _collect_constants(module)
    return module


def _is_plain_mark_def(node):
    """モジュール直下の素の印の関数か（`def mark(text, ...): return text`。説明の文字列は在ってよい）。

    名前は `mark`、本体は第1引数をそのまま返す1行だけ。i18n を import できない素の Python のモジュールが
    `i18n.mark` の代わりに持つ（TECH.md §5.17）。
    """
    if not isinstance(node, ast.FunctionDef) or node.name != MARK_FUNC or node.decorator_list:
        return False
    params = list(node.args.posonlyargs) + list(node.args.args)
    if not params:
        return False
    body = list(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    return len(body) == 1 and isinstance(body[0], ast.Return) \
        and isinstance(body[0].value, ast.Name) and body[0].value.id == params[0].arg


def _is_translator_call(module, call):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in module.translator_funcs
    if isinstance(func, ast.Attribute) and func.attr == TRANSLATOR_FUNC:
        return _dotted(func.value) in module.i18n_names
    return False


def _is_mark_call(module, call):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in module.mark_funcs
    if isinstance(func, ast.Attribute) and func.attr == MARK_FUNC:
        return _dotted(func.value) in module.i18n_names
    return False


def _is_t_call(module, call, modules):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in module.t_names
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        other = modules.get(module.module_aliases.get(func.value.id))
        return other is not None and func.attr in other.t_names
    return False


# --------------------------------------------------------------------------
# 呼び出しの形を見る（印の無い定数・埋めた後の文・埋め所とキーワード）
# --------------------------------------------------------------------------
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef,
           ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _bound_names(scope):
    """関数・クラス・内包表記がその中で束ねる名前（引数・代入・import・def・except・match の名前）。

    入れ子の関数・内包表記の中は見ない（そちらの名前は外へ漏れない）。`global` で宣言した名前は除く。
    """
    names = set()
    declared_global = set()
    if isinstance(scope, _FUNCTIONS):
        args = scope.args
        for arg in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
            if arg is not None:
                names.add(arg.arg)
        stack = list(scope.body) if isinstance(scope.body, list) else [scope.body]
    elif isinstance(scope, ast.ClassDef):
        stack = list(scope.body)
    else:
        stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        if isinstance(node, _SCOPES):
            if not isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                names.add(node.name)
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.Global):
            declared_global.update(node.names)
        elif type(node).__name__ in ("MatchAs", "MatchStar", "MatchMapping"):
            for attr in ("name", "rest"):
                bound = getattr(node, attr, None)
                if isinstance(bound, str):
                    names.add(bound)
        stack.extend(ast.iter_child_nodes(node))
    return names - declared_global


def _calls_with_scope(tree):
    """`(呼び出し, その場所で局所の名前の集合)` の一覧。再帰しない（長い式でも深さの上限に当たらない）。

    クラスの本体で束ねた名前は、その本体の式にだけ効かせる（メソッドの中からは見えない）。
    """
    found = []
    stack = [(tree, frozenset(), frozenset())]
    while stack:
        node, shadow, class_names = stack.pop()
        if isinstance(node, ast.ClassDef):
            class_names = frozenset(_bound_names(node))
        elif isinstance(node, _FUNCTIONS):
            shadow = shadow | frozenset(_bound_names(node))
            class_names = frozenset()
        elif isinstance(node, _SCOPES):
            shadow = shadow | frozenset(_bound_names(node))
        if isinstance(node, ast.Call):
            found.append((node, shadow | class_names))
        for child in ast.iter_child_nodes(node):
            stack.append((child, shadow, class_names))
    return found


def _str_literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _context_of(call):
    """呼び出しの `_ctx`。`(文脈 or None, 文字列リテラルでないか)`。"""
    for keyword in call.keywords:
        if keyword.arg == CONTEXT_KEYWORD:
            value = _str_literal(keyword.value)
            if value is None:
                return None, True
            return value or None, False
    return None, False


def _lookup_name(module, name, modules, seen):
    """モジュール直下の名前を `[(定義のモジュール, 値のノード)]` に。解決できなければ None。

    同じ MOD の別のモジュールから import した名前（`from .rules import X`）は相手で引き直す。
    """
    key = (module.path, name)
    if key in seen or len(seen) > _MAX_DEPTH:
        return None
    seen = seen | {key}
    if name in module.constants:
        return [(module, value) for value in module.constants[name]]
    for bound, target, original in module.imported_t:
        if bound == name:
            other = modules.get(target)
            return None if other is None else _lookup_name(other, original, modules, seen)
    return None


def _resolve(module, node, shadow, modules, seen=frozenset()):
    """名前（`X`）か、同じ MOD のモジュール越しの属性（`rules.X`）を値のノードの一覧に。"""
    if isinstance(node, ast.Name):
        if node.id in shadow:
            return None
        return _lookup_name(module, node.id, modules, seen)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id not in shadow:
        other = modules.get(module.module_aliases.get(node.value.id))
        if other is None:
            return None
        return _lookup_name(other, node.attr, modules, seen)
    return None


def _judge(module, node, modules, seen=frozenset(), depth=0):
    """値のノードの見立ての一覧。

    `("mark", 原文 or None, 文脈 or None)` … 印を通った値
    `("plain", 原文, パス, 行)`           … 印の無い日本語の文字列リテラル
    `("container", [("plain", …), …])`    … 辞書（値の側）・組・リスト・集合。中の印の無い日本語の文字列
    解決できない式は見立てなし（空の一覧）。
    """
    if depth > _MAX_DEPTH:
        return []
    if isinstance(node, ast.Call) and _is_mark_call(module, node):
        text = _str_literal(node.args[0]) if node.args else None
        context, _bad = _context_of(node)
        return [("mark", text, context)]
    text = _str_literal(node)
    if text is not None:
        return [("plain", text, module.path, node.lineno)] if _JAPANESE.search(text) else []
    if isinstance(node, (ast.Dict, ast.List, ast.Tuple, ast.Set)):
        elements = node.values if isinstance(node, ast.Dict) else node.elts
        unmarked = []
        for element in elements:
            if element is None:
                continue
            for got in _judge(module, element, modules, seen, depth + 1):
                if got[0] == "plain":
                    unmarked.append(got)
                elif got[0] == "container":
                    unmarked.extend(got[1])
        return [("container", unmarked)]
    if isinstance(node, (ast.Name, ast.Attribute)):
        values = _resolve(module, node, frozenset(), modules, seen)
        judged = []
        for owner, value in values or ():
            judged.extend(_judge(owner, value, modules, seen, depth + 1))
        return judged
    return []


def _container_base(node):
    """`X[a][b]`・`X.get(a)`・`rules.X[a]` の `X` / `rules.X`。その形でなければ None。"""
    while True:
        if isinstance(node, ast.Subscript):
            node = node.value
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            node = node.func.value
        else:
            break
    return node if isinstance(node, (ast.Name, ast.Attribute)) else None


def _is_text_value(module, node, shadow, modules):
    """文字列リテラルか、文字列の定数（印の有無を問わない）に解決できる式か。"""
    if _str_literal(node) is not None or isinstance(node, ast.JoinedStr):
        return True
    values = _resolve(module, node, shadow, modules)
    if not values:
        return False
    return any(got[0] in ("mark", "plain")
               for owner, value in values for got in _judge(owner, value, modules))


def _has_str_leaf(node):
    """`+` の連結の葉に文字列リテラル（f-string も）があるか。"""
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, ast.BinOp) and isinstance(current.op, ast.Add):
            stack.extend((current.left, current.right))
        elif _str_literal(current) is not None or isinstance(current, ast.JoinedStr):
            return True
    return False


def _dynamic_reason(module, first, shadow, modules):
    """表で引けない第1引数（埋めた後・つないだ後の文）なら理由。そうでなければ None。"""
    if isinstance(first, ast.JoinedStr):
        return t("f-string は表で引けない。原文を固定して値はキーワードで渡す")
    if isinstance(first, ast.Call) and isinstance(first.func, ast.Attribute) and first.func.attr == "format" \
            and _is_text_value(module, first.func.value, shadow, modules):
        return t("埋めた後の文（.format）は表で引けない。原文をそのまま渡し、値はキーワードで渡す")
    if isinstance(first, ast.BinOp) and isinstance(first.op, ast.Mod) \
            and _is_text_value(module, first.left, shadow, modules):
        return t("埋めた後の文（% の整形）は表で引けない。原文を {shape} の形にして値はキーワードで渡す",
                 shape="{name}")
    if isinstance(first, ast.BinOp) and isinstance(first.op, ast.Add) and _has_str_leaf(first):
        return t("つないだ後の文（+）は表で引けない。全体を1つの原文にして値はキーワードで渡すか、"
                 "部品ごとに t() に通してからつなぐ")
    return None


def _field_names(text):
    """書式の埋め所の名前（`{a.b}` → `a`、`{}` → 空文字列）の集合。書式として壊れていれば None。"""
    try:
        names = set()
        for _literal, field, _spec, _conversion in string.Formatter().parse(text):
            if field is not None:
                names.add(re.split(r"[.\[]", field, maxsplit=1)[0])
        return names
    except ValueError:
        return None


def positional_fields(text):
    """原文に位置で埋める `{}`・`{0}` があるか。"""
    names = _field_names(text)
    return bool(names) and any(name == "" or name.isdigit() for name in names)


def reserved_fields(text):
    """原文の埋め所のうち、翻訳関数の予約の名前（`_ctx`・`_lang`）と同じもの（並び）。"""
    names = _field_names(text) or set()
    return sorted(name for name in names if name in RESERVED_FIELDS)


def _keyword_reason(call, original):
    """呼び出しのキーワードと原文の埋め所の名前が違うなら理由。見ない形・揃っていれば None。

    `**kw` を渡す呼び出しと、キーワードが1つも無い呼び出し（後で別に埋める形）は見ない。
    """
    if any(keyword.arg is None for keyword in call.keywords):
        return None
    given = {keyword.arg for keyword in call.keywords if keyword.arg not in RESERVED_FIELDS}
    if not given:
        return None
    names = _field_names(original)
    if names is None:
        return None
    wanted = {name for name in names if name and not name.isdigit()}
    if wanted == given:
        return None
    return t("埋め所と渡すキーワードが違う: 原文 {wanted} / 渡す {given}",
             wanted=sorted(wanted), given=sorted(given))


def _label_of(path, line):
    return "{}:{}".format(os.path.basename(path), line)


def _check_t_call(module, call, shadow, modules, report):
    """翻訳関数の呼び出し1つの形を見る。原文のリテラルなら `(原文, 文脈)` を返す（拾う）。"""
    first = call.args[0]
    context, bad_context = _context_of(call)
    if bad_context:
        report(call.lineno, t("_ctx は文字列リテラルにする（表のキーが決まらない）"))
    literal = _str_literal(first)
    if literal is not None:
        reason = _keyword_reason(call, literal)
        if reason:
            report(call.lineno, reason)
        return literal, context
    reason = _dynamic_reason(module, first, shadow, modules)
    if reason:
        report(call.lineno, reason)
        return None
    if isinstance(first, (ast.Name, ast.Attribute)):
        values = _resolve(module, first, shadow, modules)
        if values is None:
            return None
        judged = [got for owner, value in values for got in _judge(owner, value, modules)]
        name = _dotted(first) or "?"
        for got in judged:
            if got[0] == "plain":
                report(call.lineno, t("印の無い定数 {name} を翻訳関数に渡している（{where} の {text}）。"
                                      "定数の原文を i18n.mark(...) で包む",
                                      name=name, where=_label_of(got[2], got[3]),
                                      text=json.dumps(short(got[1]), ensure_ascii=False)))
        marks = [got for got in judged if got[0] == "mark"]
        if marks and len(marks) == len(judged):
            texts = {got[1] for got in marks}
            if len(texts) == 1 and None not in texts:
                reason = _keyword_reason(call, marks[0][1])
                if reason:
                    report(call.lineno, reason)
            contexts = {got[2] for got in marks}
            if contexts != {context}:
                report(call.lineno, t("印の文脈 {marked} と呼び出しの文脈 {given} が違う（表のキーがずれて訳が引けない）",
                                      marked=" / ".join(sorted(c or t("なし") for c in contexts)),
                                      given=context or t("なし")))
        return None
    base = _container_base(first)
    if base is not None:
        values = _resolve(module, base, shadow, modules)
        for owner, value in values or ():
            for got in _judge(owner, value, modules):
                if got[0] != "container":
                    continue
                for plain in got[1]:
                    report(call.lineno, t("印の無い文字列を含む定数 {name} を引いて翻訳関数に渡している（{where} の {text}）。"
                                          "中の原文を i18n.mark(...) で包む",
                                          name=_dotted(base) or "?", where=_label_of(plain[2], plain[3]),
                                          text=json.dumps(short(plain[1]), ensure_ascii=False)))
    return None


def extract(folder, is_loader=None, flat=False):
    """フォルダのソースから原文を拾う。`flat` なら直下の .py だけ（`source_files`）。

    返すのは `{"keys": [(キー, パス, 行)], "dynamic": [(パス, 行, 説明)], "problems": [...],
    "texts": {キー: 原文}}`。`keys` は初めて出た所だけ（出現順）。文脈つきの呼び出しのキーは
    `context_key(原文, 文脈)`。`dynamic` は表で引けない呼び方（f-string・埋めた後の文・印の無い定数・
    埋め所とキーワードの食い違い。モジュールの先頭の説明を参照）。
    """
    folder = os.path.abspath(folder)
    if is_loader is None:
        is_loader = os.path.normcase(folder) == os.path.normcase(os.path.abspath(LOADER_DIR))
    result = {"keys": [], "dynamic": [], "problems": [], "texts": {}}
    paths = source_files(folder, flat=flat)
    # i18n を一度も書いていないフォルダは読まない（翻訳関数は i18n の import から始まる）
    texts = {}
    for path in paths:
        try:
            with io.open(path, encoding="utf-8") as fh:
                texts[path] = fh.read()
        except Exception as exc:
            result["problems"].append((path, "<file>", t("読めない: {error}", error=exc)))
    if not any("i18n" in text for text in texts.values()):
        return result
    modules = {}
    ordered = []
    for path in paths:
        if path not in texts:
            continue
        module = _read_module(folder, path, is_loader, result["problems"])
        if module is not None:
            modules[module.path] = module
            ordered.append(module)
    # 別のファイルから import した翻訳関数（import の連鎖も辿る）
    changed = True
    while changed:
        changed = False
        for module in ordered:
            for bound, target, name in module.imported_t:
                other = modules.get(target)
                if other is not None and name in other.t_names and bound not in module.t_names:
                    module.t_names.add(bound)
                    changed = True
    seen = set()
    for module in ordered:
        found = []
        dynamic = []

        def report(lineno, message, _path=module.path, _out=dynamic):
            _out.append((_path, lineno, message))

        for node, shadow in _calls_with_scope(module.tree):
            if not node.args:
                continue
            if _is_mark_call(module, node):
                first = node.args[0]
                context, bad_context = _context_of(node)
                if bad_context:
                    report(node.lineno, t("_ctx は文字列リテラルにする（表のキーが決まらない）"))
                literal = _str_literal(first)
                if literal is not None:
                    found.append((node.lineno, node.col_offset, literal, context))
                else:
                    reason = _dynamic_reason(module, first, shadow, modules)
                    if reason:
                        report(node.lineno, reason)
            elif _is_t_call(module, node, modules):
                got = _check_t_call(module, node, shadow, modules, report)
                if got is not None:
                    found.append((node.lineno, node.col_offset, got[0], got[1]))
        for lineno, _col, text, _context in found:
            if positional_fields(text):
                report(lineno, t("位置で埋める {bare} / {indexed} は使えない。{shape} の形にしてキーワードで渡す",
                                 bare="{}", indexed="{0}", shape="{name}"))
            for name in reserved_fields(text):
                report(lineno, t("埋め所の名前 {{{name}}} は予約（文脈か言語を渡すキーワード）なので埋められない。別の名前にする",
                                 name=name))
        for lineno, _col, text, context in sorted(found, key=lambda item: (item[0], item[1])):
            key = context_key(text, context)
            if key not in seen:
                seen.add(key)
                result["keys"].append((key, module.path, lineno))
                result["texts"][key] = text
        result["dynamic"].extend(sorted(dynamic, key=lambda item: item[1]))
    return result


def has_translator(folder, flat=False):
    """そのフォルダに翻訳関数の呼び出しか印が1つでもあるか。"""
    got = extract(folder, flat=flat)
    return bool(got["keys"] or got["dynamic"])


# --------------------------------------------------------------------------
# 表を読む・比べる
# --------------------------------------------------------------------------
def source_lang_of(folder):
    """フォルダの原文の言語（`mod.json` の `"source_lang"`）。mod.json が無い・読めない・空なら ja。"""
    try:
        with io.open(os.path.join(folder, MANIFEST_NAME), encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except Exception:
        return SOURCE_LANG
    value = data.get(SOURCE_LANG_KEY) if isinstance(data, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else SOURCE_LANG


def table_path(folder, lang):
    return os.path.join(folder, LANG_DIRNAME, lang + ".json")


def table_langs(folder):
    """フォルダに在る表の言語コード（`lang/*.json`）。"""
    lang_dir = os.path.join(folder, LANG_DIRNAME)
    if not os.path.isdir(lang_dir):
        return []
    return sorted(name[:-len(".json")] for name in os.listdir(lang_dir)
                  if name.endswith(".json") and os.path.isfile(os.path.join(lang_dir, name)))


def _table_shape():
    """表の形 `{原文: 訳}`（画面の言語で書く）。"""
    return "{" + t("原文") + ": " + t("訳") + "}"


def read_table(path):
    """表を読む。`(辞書 or None, 問題の一覧)`。辞書は読めた str → str の項目（並びはファイルのまま）。"""
    problems = []
    duplicates = []

    def pairs(items):
        data = {}
        for key, value in items:
            if key in data:
                duplicates.append(key)
            data[key] = value
        return data

    try:
        with io.open(path, encoding="utf-8") as fh:
            raw = fh.read()
        data = json.loads(raw, object_pairs_hook=pairs)
    except Exception as exc:
        return None, [(path, "<file>", t("JSON として読めない: {error}", error=exc))]
    if not isinstance(data, dict):
        return None, [(path, "<file>", t("中身が {shape} の辞書ではない", shape=_table_shape()))]
    table = {}
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, str):
            problems.append((path, short(key), t("訳が文字列ではない（平らな {shape} にする）", shape=_table_shape())))
            continue
        table[key] = value
    for key in duplicates:
        problems.append((path, short(key), t("同じキーが2回ある")))
    return table, problems


def short(text, limit=40):
    text = str(text).replace("\n", "\\n")
    return text if len(text) <= limit else text[:limit] + "…"


_FIELD = re.compile(r"\{([^{}]*)\}")


def placeholders(text):
    """書式の埋め所の名前の集合（`{name}` → `name`）。書式として壊れていれば、括弧の中身の集合。"""
    try:
        names = set()
        for _literal, field, _spec, _conversion in string.Formatter().parse(text):
            if field is not None:
                names.add(field)
        return names
    except ValueError:
        return set(_FIELD.findall(text.replace("{{", "").replace("}}", "")))


def compare(keys, table, path, texts=None):
    """ソースの原文とひとつの表を比べる。`(path, where, message)` の一覧。

    `texts` は キー → 原文（文脈つきのキーの埋め所は原文の側で数える）。無ければキーそのもの。
    """
    problems = []
    key_set = set(keys)
    texts = texts or {}
    for key in keys:
        source = texts.get(key, key)
        if key not in table:
            problems.append((path, short(key), t("ソースにある原文が表に無い")))
        elif table[key] == "":
            problems.append((path, short(key), t("訳が空")))
        elif placeholders(source) != placeholders(table[key]):
            problems.append((path, short(key), t("埋め所が原文と違う: 原文 {source} / 訳 {translated}",
                                                 source=sorted(placeholders(source)),
                                                 translated=sorted(placeholders(table[key])))))
    for key in table:
        if key not in key_set:
            problems.append((path, short(key), t("ソースに無い原文が表にある")))
    return problems


def check_folder(folder, langs=None, extracted=None, flat=False):
    """MOD（かローダ・道具）の表を検査する。`lang/*.json` が無ければ何も見ない。

    `(path, where, message)` の一覧を返す（`tools/check_mods.py` の問題の形）。
    `flat` は `extract` へ渡す（道具は直下の .py だけ）。
    """
    langs = table_langs(folder) if langs is None else langs
    if not langs:
        return []
    got = extracted or extract(folder, flat=flat)
    keys = [key for key, _path, _line in got["keys"]]
    problems = list(got["problems"])
    problems += [(path, "line {}".format(line), message) for path, line, message in got["dynamic"]]
    source = source_lang_of(folder)
    for lang in langs:
        path = table_path(folder, lang)
        if not os.path.isfile(path):
            continue
        if lang == source:
            # 翻訳関数は原文の言語では表を引かない（i18n.Translator.lookup）
            problems.append((path, "<file>", t("原文の言語（{lang}）の表は使われない", lang=lang)))
            continue
        table, table_problems = read_table(path)
        problems += table_problems
        if table is not None:
            problems += compare(keys, table, path, texts=got.get("texts"))
    return problems


# --------------------------------------------------------------------------
# 表を書く
# --------------------------------------------------------------------------
def _newline_of(path):
    try:
        with io.open(path, "rb") as fh:
            return "\r\n" if b"\r\n" in fh.read() else "\n"
    except OSError:
        return "\n"


def render(table):
    return json.dumps(table, ensure_ascii=False, indent=2) + "\n"


def update_table(path, keys, prune=False):
    """表に足りないキーを "" で足して書く。`(書いたか, 足したキー, ソースに無いキー)`。

    並びはソースの出現順。ソースに無いキーは、`prune` でなければ末尾に元の並びで残す。
    表が読めない・平らでない・同じキーが2回あるときは書かずに ValueError。
    改行は既存のファイルに合わせ、`newline=""` で書く（CRLF を二重にしない）。
    """
    existing = {}
    if os.path.isfile(path):
        table, problems = read_table(path)
        # 同じキーが2回・文字列でない訳がある表も書かない（書き直すと黙って消える）
        if table is None or problems:
            raise ValueError("; ".join("{} {}".format(where, message)
                                       for _p, where, message in problems) or t("読めない"))
        existing = table
    key_set = set(keys)
    added = [key for key in keys if key not in existing]
    stale = [key for key in existing if key not in key_set]
    new = {}
    for key in keys:
        new[key] = existing.get(key, "")
    if not prune:
        for key in stale:
            new[key] = existing[key]
    text = render(new)
    newline = _newline_of(path)
    if newline != "\n":
        text = text.replace("\n", newline)
    old = None
    if os.path.isfile(path):
        with io.open(path, encoding="utf-8", newline="") as fh:
            old = fh.read()
    if text == old:
        return False, added, stale
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return True, added, stale


# --------------------------------------------------------------------------
# コマンド
# --------------------------------------------------------------------------
def targets(mods_dir=MODS_DIR, loader_dir=LOADER_DIR, tools_dir=None):
    """(名前, フォルダ) の一覧。MOD（mod.json のあるフォルダ）を名前順に、ローダ、最後に道具（`tools_dir` を渡したとき）。"""
    found = []
    if os.path.isdir(mods_dir):
        for name in sorted(os.listdir(mods_dir)):
            folder = os.path.join(mods_dir, name)
            if os.path.isfile(os.path.join(folder, MANIFEST_NAME)):
                found.append((name, folder))
    if loader_dir and os.path.isdir(loader_dir):
        found.append((LOADER_NAME, loader_dir))
    if tools_dir and os.path.isdir(tools_dir):
        found.append((TOOLS_NAME, tools_dir))
    return found


def _label(path, base):
    try:
        return os.path.relpath(path, base).replace(os.sep, "/")
    except ValueError:
        return path


def main(argv=None, mods_dir=MODS_DIR, loader_dir=LOADER_DIR, out=None, tools_dir=None):
    """コマンドの本体。`tools_dir` を渡すと道具の画面（`tools`。直下の .py だけ）も対象に入れる。"""
    # 画面の言語を決める（IML_LANG → ゲームの config.json → ja）。import しただけでは決めない
    import modtool
    modtool.use_game_language(root=ROOT)
    out = out or sys.stdout

    def say(text):
        out.write(text + "\n")

    parser = argparse.ArgumentParser(description=t("lang/<言語>.json を MOD のソースに揃える"))
    parser.add_argument("mods", nargs="*", help=t("絞り込むフォルダ名（ローダは instantale_modloader、道具は tools）"))
    parser.add_argument("--lang", default=DEFAULT_LANG, help=t("表の言語コード（既定 en）"))
    parser.add_argument("--check", action="store_true", help=t("書き換えずに食い違いを出す"))
    parser.add_argument("--prune", action="store_true", help=t("ソースに無いキーを表から消す"))
    parser.add_argument("--init", action="append", default=[], metavar="MOD",
                        help=t("表の無いその MOD に表を作る（何度でも）"))
    args = parser.parse_args(argv)

    every = targets(mods_dir, loader_dir, tools_dir)
    names = [name for name, _folder in every]
    unknown = [name for name in list(args.mods) + list(args.init) if name not in names]
    if unknown:
        say(t("そのフォルダは無い: {names}", names=", ".join(unknown)))
        return 2
    chosen = set(args.mods) | set(args.init)
    if chosen:
        every = [(name, folder) for name, folder in every if name in chosen]
    base = os.path.dirname(os.path.abspath(mods_dir))

    failures = 0
    for name, folder in every:
        flat = name == TOOLS_NAME and os.path.normcase(folder) == os.path.normcase(tools_dir or "")
        path = table_path(folder, args.lang)
        exists = os.path.isfile(path)
        if args.lang == source_lang_of(folder):
            # 原文の言語の表は作らない。在れば使われない表として出す（check_folder と同じ判定）
            if exists:
                say("{}: {} :: {}".format(name, _label(path, base),
                                          t("原文の言語（{lang}）の表は使われない", lang=args.lang)))
                failures += 1
            elif name in args.init:
                say(t("{name}: 原文の言語（{lang}）の表は作らない（別の言語なら --lang）", name=name, lang=args.lang))
                failures += 1
            continue
        if not exists and name not in args.init:
            if not args.check and not chosen:
                continue
            if has_translator(folder, flat=flat):
                say(t("{name}: {path} が無い（作るなら --init {name}）", name=name, path=_label(path, base)))
            continue
        got = extract(folder, flat=flat)
        keys = [key for key, _p, _l in got["keys"]]
        if args.check:
            # 読めないファイルと f-string も check_folder が数える
            problems = check_folder(folder, langs=[args.lang], extracted=got)
            for entry_path, where, message in problems:
                say("{}: {} :: {} :: {}".format(name, _label(entry_path, base), where, message))
            failures += len(problems)
            continue
        for entry in got["problems"]:
            say("{}: {} :: {}".format(name, _label(entry[0], base), entry[2]))
            failures += 1
        if not exists and not (keys or got["dynamic"]):
            say(t("{name}: 翻訳関数の呼び出しが無いので表を作らない", name=name))
            failures += 1
            continue
        for entry_path, line, message in got["dynamic"]:
            say("{}: {}:{} :: {}".format(name, _label(entry_path, base), line, message))
        try:
            wrote, added, stale = update_table(path, keys, prune=args.prune)
        except ValueError as exc:
            say("{}: {} :: {}".format(name, _label(path, base), exc))
            failures += 1
            continue
        if wrote or added or stale:
            say(t("{name}: {path} ({count} 件足した{created})", name=name, path=_label(path, base),
                  count=len(added), created=t("、作った") if not exists else ""))
        if stale:
            say(t("  ソースに無いキー{how}: {keys}",
                  how=t("（消した）") if args.prune else t("（--prune で消す）"),
                  keys=", ".join(short(key) for key in stale)))
    if args.check:
        say("problems: {}".format(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(tools_dir=TOOLS_DIR))
