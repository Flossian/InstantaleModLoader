# -*- coding: utf-8 -*-
"""MOD とローダの文を、ゲームの画面の言語に合わせて訳す（TECH.md §5.17）。

    from instantale_modloader import i18n

    t = i18n.translator(__file__)          # モジュールの先頭で1回
    t("宿に泊まった。")
    t("{name}は{days}日働いた。", name=name, days=days)
    t.pick({"ja": "回復", "en": "recovery"})
    KIND = i18n.mark("飲み物")              # 定数に置く原文。使う所で t(KIND)
    t("素材", _ctx="札")                    # 同じ原文に場所で別の訳を付ける（文脈つきのキー）
    i18n.game("攻撃力")                     # ゲームの訳の表（scripts.languages:tr）で引く
    i18n.game_forms("<行動: 話しかける>")   # 照合用。原文とゲームの訳の全部（重なりなし）
    i18n.game_patterns(STAY_PATTERN)        # ゲームの正規表現（pattern_dict の原文）の、原文と今の言語の形

訳は MOD のフォルダの `lang/<言語コード>.json`（日本語の原文 → 訳の平らな辞書、UTF-8）。
ローダ自身の文は `runtime/instantale_modloader/lang/` に置く。
引く順は「今の言語 → en → 日本語の原文」で、空文字列の訳は訳が無いものとして扱う。
原文が日本語でない MOD は、`mod.json` の `"source_lang"` に原文の言語を書く（`"en"` なら英語の原文 → 訳の表。
日本語の表は `lang/ja.json`）。その言語では表を引かず、en の表へも落とさない。
文脈つきの呼び出しは、それぞれの言語で文脈つきのキーを先に引く。
抽出と検査は `tools/i18n_extract.py` と `tools/check_mods.py`。

`ctx` を取らないのは、`ctx.mod_dir` が `apply()` の間しか使えず、
副モジュールのモジュール定数やフックの中から引けないため（TECH.md §5.17）。
ゲームの外（tools・tests）でも import でき、`scripts.languages` が無ければ
環境変数 `IML_LANG`、それも無ければ日本語のまま返す。
"""

import datetime
import json
import os
import re
import sys
import threading

from . import frames

#: ゲームの言語の在り処（`scripts.languages.language`。GAME.md §2.29）。
LANGUAGE_MODULE = "scripts.languages"

#: ゲームの訳の関数の名前（`scripts.languages:tr`。GAME.md §2.29）。
GAME_TR_FUNC = "tr"

#: ゲームの完全一致の訳の表（`{原文: {言語コード: 文}}`）と、正規表現の訳の表
#: （`[(コンパイル済みの原文の正規表現, {言語コード: 置き換えの文})]`）の名前（GAME.md §2.29）。
GAME_TEXT_TABLE = "translate_dict"
GAME_PATTERN_TABLE = "pattern_dict"

#: `game_patterns` が訳の形に付ける組の名前（`g1` は原文の `\1` に当たる）。
GAME_GROUP_NAME = "g{}"

#: ゲームの外（設定画面などの道具）で言語を決める環境変数。ゲームの中では見ない。
LANG_ENV = "IML_LANG"

#: 文脈を渡す予約のキーワード（`t("素材", _ctx="札")`）。埋め込みの値にはしない。
CONTEXT_KEYWORD = "_ctx"

#: 翻訳関数で、引く言語を名指しするキーワード（埋め込みの値にしない）。
#: ゲームのプロンプトに足す文は、画面の言語ではなくそのプロンプトの言語（`prompts.Prompt.lang`）で引く（TECH.md §5.18）。
LANG_KEYWORD = "_lang"

#: `pick` で、空文字列を値として受けるキーワード（埋め込みの値にしない。1.24.0）。
EMPTY_KEYWORD = "_empty"

#: 文脈つきのキーの区切り（`原文 + CONTEXT_SEP + 文脈`）。`tools/i18n_extract.py` にも同じ値がある。
CONTEXT_SEP = "\n#"

#: 原文の言語の既定。MOD が `mod.json` の `SOURCE_LANG_KEY` で別の言語を書かなければこの言語。原文の言語では表を引かない。
SOURCE_LANG = "ja"

#: `mod.json` の、原文の言語を書く項目の名前（`"source_lang": "en"`）。無い・空なら `SOURCE_LANG`。
SOURCE_LANG_KEY = "source_lang"

#: 今の言語に訳が無いときに次に引く言語。
FALLBACK_LANG = "en"

#: 表を置くフォルダの名前（MOD のフォルダの直下）。
LANG_DIRNAME = "lang"

#: MOD のフォルダの目印。
MANIFEST_NAME = "mod.json"

#: 訳の抜けを書く `out/` のファイル。
MISSING_LOG = "i18n_missing.log"

#: ローダ自身の表の持ち主の名前（抜けの記録に出る）。
LOADER_NAME = "instantale_modloader"

_LOADER_DIR = os.path.dirname(os.path.abspath(__file__))

_LOCK = threading.RLock()
# (フォルダ, 言語) -> 表の辞書。表が無い・読めないときは None。
_TABLES: dict = {}
# フォルダ -> Translator（同じ MOD のフォルダは同じものを返し、表も共有する）。
_TRANSLATORS: dict = {}
# 記録済みの (持ち主, 言語, 原文)。原文が None の行は「表が無い・読めない」。
_NOTED: set = set()
# override() が積んだ (目印, 言語)。後に積んだものが勝つ。言語は空でない文字列だけ積む。
_OVERRIDES: list = []


def _clean_lang(lang):
    """空でない文字列なら前後の空白を落として返す。それ以外は None。"""
    if isinstance(lang, str) and lang.strip():
        return lang.strip()
    return None


def locale() -> str:
    """画面の言語コード（`ja` / `en` / `zh-Hant` / `ru` …）をそのまま返す。

    決める順は「`override()` → ゲームの `scripts.languages.language` → 環境変数 `IML_LANG` → `ja`」。
    `IML_LANG` を見るのは `scripts.languages` が無いとき（ゲームの外）だけで、
    ゲームの中で言語が読めなければ `ja`。設定画面で途中から変わるので、呼ぶたびに読む。
    `en` 以外を `ja` に丸める `ui.language()` とは別物（あちらは戻り値をそのまま保つ）。
    """
    # 画面を組むたびに何度も呼ばれるので錠を取らない（外れた直後の読み違いは IndexError で拾う）
    try:
        return _OVERRIDES[-1][1]
    except IndexError:
        pass
    try:
        module = sys.modules.get(LANGUAGE_MODULE)
        if module is None:
            return _clean_lang(os.environ.get(LANG_ENV)) or SOURCE_LANG
        lang = getattr(module, "language", None)
    except Exception:
        return SOURCE_LANG
    return _clean_lang(lang) or SOURCE_LANG


#: 画面の言語 → ゲームがプロンプトを作る部品の言語（TECH.md §5.17「言語の文脈」・GAME.md §2.12.3）。
#: ru は言語別の部品を持たず、english の部品に出力の言語の指示を足して使っていた。
#: ここに無い言語は `FALLBACK_LANG` の部品と見なす（測っていない）。
PROMPT_MODULE_LANGUAGES = {"ja": "ja", "en": "en", "zh-Hant": "zh-Hant", "ru": "en"}


class Language(tuple):
    """`context()` の戻り値。4つの言語コードを名前で引ける組（`screen, module, output, world`）。"""

    __slots__ = ()
    _fields = ("screen", "module", "output", "world")

    def __new__(cls, screen, module, output, world):
        return tuple.__new__(cls, (screen, module, output, world))

    screen = property(lambda self: self[0], doc="画面の言語（`locale()`）")
    module = property(lambda self: self[1], doc="ゲームが今使うプロンプトの部品の言語")
    output = property(lambda self: self[2], doc="LLM に書かせる言語")
    world = property(lambda self: self[3], doc="今の世界の言語（セーブに書く語の言語）")

    def __repr__(self):
        return "Language(screen={!r}, module={!r}, output={!r}, world={!r})".format(*self)


def prompt_module_language(screen=None) -> str:
    """画面の言語 `screen`（省けば `locale()`）で、ゲームがプロンプトを作る部品の言語。

    `ja` / `en` / `zh-Hant` のどれか。ru は `en`（`PROMPT_MODULE_LANGUAGES`）。
    """
    lang = _clean_lang(screen) or locale()
    return PROMPT_MODULE_LANGUAGES.get(lang, FALLBACK_LANG)


def _world_language():
    """読み込んだ世界の言語（`app.world_dict["language"]`）。世界がまだ無い・ゲームの外なら None。"""
    try:
        app_module = sys.modules.get("kivy.app")
        app = app_module.App.get_running_app() if app_module is not None else None
        world_dict = getattr(app, "world_dict", None)
        return _clean_lang(world_dict.get("language")) if isinstance(world_dict, dict) else None
    except Exception:
        return None


def context() -> Language:
    """今の言語の文脈（TECH.md §5.17「言語の文脈」）。呼ぶたびに読み直す。

        lang = i18n.context()
        lang.screen    # 画面の言語。ja / en / zh-Hant / ru …
        lang.module    # ゲームが今使うプロンプトの部品の言語。ja / en / zh-Hant（ru は en）
        lang.output    # LLM に書かせる言語。画面の言語と同じ（ru なら ru）
        lang.world     # 今の世界の言語。世界がまだ無ければ画面の言語

    ゲームの英語の部品のプロンプトに文を足すなら `module` の言語で書き、
    答えの言語を決めるのは `output`、セーブに書く語は `world` の言語で書く。
    """
    screen = locale()
    return Language(screen, prompt_module_language(screen), screen, _world_language() or screen)


def mark(text, _ctx=None):
    """何もせずに `text` を返す。

    モジュール定数の表などに置いた原文を、`tools/i18n_extract.py` に拾わせる印。
    訳すのは使う所で `t(定数)` と書いたとき。
    `_ctx` を渡すと、抽出の道具が文脈つきのキー（`context_key`）を表に足す。
    使う所でも同じ文脈を `t(定数, _ctx=…)` で渡す。
    """
    return text


def context_key(text, context=None):
    """表のキー。文脈が空なら原文そのもの、あれば `原文 + CONTEXT_SEP + 文脈`。"""
    if isinstance(context, str) and context:
        return text + CONTEXT_SEP + context
    return text


class override(object):
    """`with i18n.override("en"):` の間だけ `locale()` の答えを替える。テストと道具用。

    入れ子にでき、抜けると元へ戻る（抜ける順が入った順と違っても、自分の分だけを外す）。
    スレッドごとではなくプロセス全体に効く。`None` や空文字列を渡すと何も替えない。
    表の控えは言語ごとに持っているので、入るときも出るときも捨てない。
    ゲームの中で使われても壊れないが、その間はゲームの言語より勝つ。
    """

    def __init__(self, lang):
        self.lang = _clean_lang(lang)
        self._token = None

    def __enter__(self):
        if self.lang is not None:
            self._token = object()
            with _LOCK:
                _OVERRIDES.append((self._token, self.lang))
        return self

    def __exit__(self, *exc):
        token, self._token = self._token, None
        if token is not None:
            with _LOCK:
                for index in range(len(_OVERRIDES) - 1, -1, -1):
                    if _OVERRIDES[index][0] is token:
                        del _OVERRIDES[index]
                        break
        return False


def game(text):
    """ゲームの訳の表（`scripts.languages:tr`）に通した文を返す。

    品の属性の鍵などゲームが訳す語を、ゲームの画面と同じ訳で出すための口。
    ゲームの言語で引く（`override()` は効かない）。
    モジュールや関数が無い・例外・文字列でない戻り値のときと、`text` が文字列でないときは `text` をそのまま返す。
    抜けの記録はしない。抽出の道具も拾わない。
    """
    if not isinstance(text, str):
        return text
    try:
        module = sys.modules.get(LANGUAGE_MODULE)
        func = getattr(module, GAME_TR_FUNC, None) if module is not None else None
        if not callable(func):
            return text
        got = func(text)
    except Exception:
        return text
    return got if isinstance(got, str) else text


# ---------------------------------------------------------------- ゲームの文の照合（TECH.md §5.17）
#: `game_translations` と `game_patterns` の控えの数の上限（超えたら全部捨てて作り直す）。
_GAME_CACHE_LIMIT = 1024
# (原文, 完全一致の表の id, 正規表現の表の id) -> {言語: 文}（表から引いた分だけ。tr の答えは控えない）
_GAME_TEXTS: dict = {}
# (原文の正規表現, 言語, 正規表現の表の id) -> コンパイル済みの正規表現のタプル
_GAME_PATTERNS: dict = {}
# (ゲームの言語の文, 見本, 埋める正規表現) -> コンパイル済みの正規表現のタプル（`game_shapes`）
_GAME_SHAPES: dict = {}


def _game_language():
    """ゲームの表を引く言語（`scripts.languages.language`。`override()` は効かない）。

    `scripts.languages` が無い（ゲームの外）・言語が読めないときは `locale()`。
    """
    try:
        module = sys.modules.get(LANGUAGE_MODULE)
        lang = _clean_lang(getattr(module, "language", None)) if module is not None else None
    except Exception:
        lang = None
    return lang or locale()


def _game_tables():
    """ゲームの訳の表 `(完全一致の表, 正規表現の表)`。無い・形の違う表は None。"""
    try:
        module = sys.modules.get(LANGUAGE_MODULE)
        if module is None:
            return None, None
        texts = getattr(module, GAME_TEXT_TABLE, None)
        patterns = getattr(module, GAME_PATTERN_TABLE, None)
    except Exception:
        return None, None
    return (texts if isinstance(texts, dict) else None,
            patterns if isinstance(patterns, (list, tuple)) else None)


def _pattern_rows(patterns):
    """正規表現の表の行を `(コンパイル済みの正規表現, {言語: 置き換えの文})` で並べる。形の違う行は飛ばす。"""
    for row in patterns or ():
        try:
            compiled, templates = row
        except (TypeError, ValueError):
            continue
        if isinstance(compiled, str):
            try:
                compiled = re.compile(compiled)
            except re.error:
                continue
        if not callable(getattr(compiled, "fullmatch", None)) or not isinstance(templates, dict):
            continue
        yield compiled, templates


def _remember(cache, key, value):
    with _LOCK:
        if len(cache) >= _GAME_CACHE_LIMIT:
            cache.clear()
        cache[key] = value
    return value


def _table_translations(text, texts, patterns):
    """表から引いた `{言語: 文}`。完全一致の表を先に見て、無ければ正規表現の表で原文に全体が合う最初の行。"""
    key = (text, id(texts), id(patterns))
    with _LOCK:
        known = _GAME_TEXTS.get(key)
    if known is not None:
        return known
    found = {}
    row = texts.get(text) if texts is not None else None
    if isinstance(row, dict):
        for lang, value in row.items():
            if isinstance(lang, str) and isinstance(value, str) and value:
                found.setdefault(lang, value)
    elif patterns is not None:
        for compiled, templates in _pattern_rows(patterns):
            try:
                match = compiled.fullmatch(text)
            except Exception:
                match = None
            if match is None:
                continue
            for lang, template in templates.items():
                if not isinstance(lang, str) or not isinstance(template, str):
                    continue
                try:
                    value = match.expand(template)
                except (re.error, IndexError):
                    continue
                if value:
                    found.setdefault(lang, value)
            break
    return _remember(_GAME_TEXTS, key, found)


def game_translations(text):
    """`text`（ゲームの日本語の原文）の、言語コード → ゲームの文の辞書。照合と、言語を指定して書く所に使う。

        i18n.game_translations("<行動: 話しかける>")
        # -> {"ja": "<行動: 話しかける>", "en": "<Action: Talk>", "zh-Hant": "<行動: 交談>", "ru": ...}

    原文は `SOURCE_LANG`（`ja`）の鍵で必ず入る。ほかの言語はゲームの表から引く:

    - 完全一致の表（`translate_dict`）に原文が在ればその行の全部
    - 無ければ正規表現の表（`pattern_dict`）で、原文の全体に合う最初の行の置き換えを全言語ぶん埋めたもの
    - ゲームの言語の文は `game(text)`（`tr` の答え。`tr` を包む MOD の書き換えも入る）が原文と違えばそれで上書きする

    表に無い言語は入らない（日本語や英語へ落とさない）。
    `text` が文字列でなければ空の辞書。`override()` は効かない（`game` と同じ）。
    """
    if not isinstance(text, str):
        return {}
    texts, patterns = _game_tables()
    found = {SOURCE_LANG: text}
    for lang, value in _table_translations(text, texts, patterns).items():
        if lang != SOURCE_LANG:
            found[lang] = value
    lang = _game_language()
    if lang != SOURCE_LANG:
        got = game(text)
        if got != text:
            found[lang] = got
    return found


def game_forms(text):
    """`text`（ゲームの日本語の原文）と、ゲームの訳の全部を重なりなく並べたタプル。照合用。

        if label in i18n.game_forms("会話を終了する"): ...
        if i18n.squash(line) in {i18n.squash(f) for f in i18n.game_forms("<行動: 話しかける>")}: ...

    並びは原文 → ゲームの言語の文 → 表のほかの言語（`game_translations` の順）。
    ゲームが画面・会話ログ・セーブに書いた字（ボタンの字・`choices` の鍵・`<Action: Talk>` の記法・関係の語）を、
    どの言語で書かれていても見分けるための口。書くときは `game(text)` を使う。
    `text` が文字列でなければ空のタプル。
    """
    if not isinstance(text, str):
        return ()
    found = game_translations(text)
    forms = [text]
    for value in [found.get(_game_language())] + list(found.values()):
        if isinstance(value, str) and value and value not in forms:
            forms.append(value)
    return tuple(forms)


def squash(text):
    """空白を全部落とした文（記法の照合用。`<Action: Talk>` と `<Action:Talk>` を同じに見る）。文字列でなければ空文字列。"""
    return "".join(text.split()) if isinstance(text, str) else ""


#: 会話の記録の行動の記法（`<行動: …>`）の見本。ゲームの訳の表に在る行で、言語ごとの記法の頭をここから取る。
ACTION_SAMPLE = "<行動: 話しかける>"
#: ゲームの表が読めないときの、言語ごとの記法の頭（2026-12 のゲームの訳の表の `<行動: …>` の5行から写した）。
ACTION_HEADS = {"ja": "<行動: ", "en": "<Action: ", "zh-Hant": "<行動: ", "ru": "<Действие: "}
ACTION_TAIL = ">"
_ACTION_HEAD_RE = re.compile(r"^<[^<>:：]+[:：]\s*")


def action_heads():
    """言語コード → 行動の記法の頭（`<Action: ` など）。ゲームの訳の表の見本の行から取り、無い言語は `ACTION_HEADS`。"""
    heads = dict(ACTION_HEADS)
    for lang, value in game_translations(ACTION_SAMPLE).items():
        found = _ACTION_HEAD_RE.match(value) if isinstance(value, str) else None
        if found:
            heads[lang] = found.group(0)
    return heads


def action_text(body, lang=None):
    """会話の記録に書く行動の記法 `<行動: 本文>` を、言語 `lang` の頭で組む。

        i18n.action_text(t("依頼の話を切り出した", _lang=lang), lang)   # 英語の世界では "<Action: …>"

    `lang` を省けば世界の言語（`context().world`）。頭の無い言語は英語の頭。
    本文の訳は MOD が持つ（ゲームの表に在る行動ならゲームの訳の表の文を `game_translations` で引く）。
    ゲームは同じ記法を言語ごとに別の頭で書く（GAME.md §2.29）。MOD が言語ごとの頭を持たずに済むよう、頭はゲームの表から取る。
    """
    lang = lang or context().world
    heads = action_heads()
    head = heads.get(lang) or heads.get(FALLBACK_LANG) or ACTION_HEADS[FALLBACK_LANG]
    return head + ("" if body is None else str(body)) + ACTION_TAIL


def action_body(text):
    """`text` がどれかの言語の行動の記法なら中身（前後の空白は外す）、違えば None。"""
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    found = _ACTION_HEAD_RE.match(stripped)
    if not found or not stripped.endswith(ACTION_TAIL):
        return None
    if squash(found.group(0)) not in {squash(head) for head in action_heads().values()}:
        return None
    return stripped[found.end():-len(ACTION_TAIL)].strip()


def _group_bodies(pattern):
    """正規表現の文字列の、捕まえる組の中身を組の番号順に並べたリスト。読めない形なら None。"""
    bodies = []
    stack = []
    index = 0
    in_class = False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            index += 2
            continue
        if in_class:
            if char == "]":
                in_class = False
            index += 1
            continue
        if char == "[":
            in_class = True
            index += 1
            if pattern.startswith("^", index):
                index += 1
            if pattern.startswith("]", index):
                index += 1
            continue
        if char == "(":
            if pattern.startswith("(?P<", index):
                end = pattern.find(">", index)
                if end < 0:
                    return None
                bodies.append(None)
                stack.append((len(bodies) - 1, end + 1))
                index = end + 1
                continue
            if pattern.startswith("(?", index):
                stack.append((None, index))
            else:
                bodies.append(None)
                stack.append((len(bodies) - 1, index + 1))
        elif char == ")":
            if not stack:
                return None
            number, start = stack.pop()
            if number is not None:
                bodies[number] = pattern[start:index]
        index += 1
    if stack or in_class or any(body is None for body in bodies):
        return None
    return bodies


def _uncapture(body):
    """組の中身の、入れ子の捕まえる組を捕まえない組（`(?:`）に替える（番号がずれないように）。"""
    out = []
    index = 0
    in_class = False
    while index < len(body):
        char = body[index]
        if char == "\\":
            out.append(body[index:index + 2])
            index += 2
            continue
        if in_class:
            in_class = char != "]"
        elif char == "[":
            in_class = True
        elif char == "(":
            if body.startswith("(?P<", index):
                end = body.find(">", index)
                if end >= 0:
                    out.append("(?:")
                    index = end + 1
                    continue
            elif not body.startswith("(?", index):
                out.append("(?:")
                index += 1
                continue
        out.append(char)
        index += 1
    return "".join(out)


#: 置き換えの文の、組の参照以外の逆スラッシュの組（`match.expand` と同じ読み方）。
_TEMPLATE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\"}


def _template_pattern(original, template):
    """原文の正規表現と、ある言語の置き換えの文から、その言語の文に合う正規表現を作る。作れなければ None。

    置き換えの文の地の字はそのまま合わせ、`\\1` などの参照は原文のその組の中身を `(?P<g1>…)` の組にする。
    同じ組を2回参照していれば2回目は `(?P=g1)`。
    """
    if not isinstance(template, str) or not template:
        return None
    bodies = _group_bodies(original.pattern)
    if bodies is None:
        return None
    parts, literal, used = [], [], set()
    index = 0
    while index < len(template):
        char = template[index]
        if char != "\\" or index + 1 >= len(template):
            literal.append(char)
            index += 1
            continue
        following = template[index + 1]
        number = None
        if following in "0123456789":
            digits = re.match(r"[0-9]{1,2}", template[index + 1:]).group(0)
            if len(digits) == 2 and int(digits) > len(bodies):
                digits = digits[0]
            number = int(digits)
            index += 1 + len(digits)
        elif template.startswith("\\g<", index):
            end = template.find(">", index)
            name = template[index + 3:end] if end >= 0 else ""
            if not name.isdigit():
                return None
            number = int(name)
            index = end + 1
        else:
            literal.append(_TEMPLATE_ESCAPES.get(following, following))
            index += 2
            continue
        if number < 1 or number > len(bodies):
            return None
        if literal:
            parts.append(re.escape("".join(literal)))
            literal = []
        name = GAME_GROUP_NAME.format(number)
        if number in used:
            parts.append("(?P={})".format(name))
        else:
            used.add(number)
            parts.append("(?P<{}>{})".format(name, _uncapture(bodies[number - 1])))
    if literal:
        parts.append(re.escape("".join(literal)))
    try:
        return re.compile("".join(parts), original.flags)
    except re.error:
        return None


def game_patterns(pattern):
    """ゲームの正規表現の訳の表（`pattern_dict`）の原文 `pattern` から、原文と今の言語の形の正規表現を引く。

        for regex in i18n.game_patterns(r"(\\d+)ヵ月泊まることにした。"):
            found = regex.search(line)        # 日本語の文にも英語の文（You decided to stay for 3 months.）にも合う

    戻り値はコンパイル済みの正規表現のタプル。先頭は原文のもの、2つ目はゲームの言語の置き換えの文から作ったもの。
    表に無い原文・日本語表示・その言語の置き換えが無い・作れないときは原文のもの1つだけ。
    `pattern` は表の原文と同じ字で渡す（コンパイル済みの正規表現も受ける）。表に無く、正規表現として読めなければ `re.error`。

    訳の形の組には名前 `g1`・`g2` …を付ける（原文の `\\1`・`\\2` に当たる）。
    訳で組の順が入れ替わる行（被ダメージの文など）は番号の読みが原文と食い違うので、名前で読む（`match.group("g1")`）。
    `override()` は効かない（`game` と同じ）。
    """
    if not isinstance(pattern, str):
        pattern = getattr(pattern, "pattern", None)
        if not isinstance(pattern, str):
            return ()
    _texts, patterns = _game_tables()
    lang = _game_language()
    key = (pattern, lang, id(patterns))
    with _LOCK:
        known = _GAME_PATTERNS.get(key)
    if known is not None:
        return known
    entry = None
    for compiled, templates in _pattern_rows(patterns):
        if compiled.pattern == pattern:
            entry = (compiled, templates)
            break
    if entry is None:
        return _remember(_GAME_PATTERNS, key, (re.compile(pattern),))
    original = entry[0]
    found = [original]
    if lang != SOURCE_LANG:
        translated = _template_pattern(original, entry[1].get(lang))
        if translated is not None and translated.pattern != original.pattern:
            found.append(translated)
    return _remember(_GAME_PATTERNS, key, tuple(found))


def game_shapes(template, sample="4096", fill=r"\d[\d,]*"):
    """日本語の文型 `template` を、ゲームの今の言語で書かれた文に照らす正規表現のタプル。照合用。

        for regex in i18n.game_shapes("報酬として{}Gを貰った。"):
            found = regex.search(line)        # 英語表示の You received 150G as a reward. にも合う

    `template` の `{}` に見本 `sample` を埋めて `game(text)`（ゲームの `tr`）に通し、答えの中の見本を `fill` に替えて作る。
    ゲームが組み立てた文を `tr` で訳していて、表の正規表現の行が分からない文（闘技場の報酬の文など）に使う。
    行が分かっていれば `game_patterns`。`tr` の答えを使うので、`tr` を包む MOD の書き換え（通貨の呼び名など）も入る。
    `{}` の無い文型は、ゲームの言語の文そのものに合う正規表現になる。
    日本語表示・訳されない・`{}` があるのに答えに見本が残らない・`template` が文字列でないときは空のタプル
    （原文の形は呼ぶ側が照らす）。`override()` は効かない（`game` と同じ）。
    """
    if not isinstance(template, str):
        return ()
    sample = str(sample)
    try:
        text = template.format(sample)
    except (IndexError, KeyError, ValueError):
        return ()
    shown = game(text)
    if shown == text or not shown.strip() or ("{}" in template and sample not in shown):
        return ()
    key = (shown, sample, fill)
    with _LOCK:
        known = _GAME_SHAPES.get(key)
    if known is not None:
        return known
    try:
        compiled = (re.compile(fill.join(re.escape(part) for part in shown.split(sample))),)
    except re.error:
        compiled = ()
    return _remember(_GAME_SHAPES, key, compiled)


def _same_or_inside(path: str, folder: str) -> bool:
    path = os.path.normcase(os.path.normpath(path))
    folder = os.path.normcase(os.path.normpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _owner_of(where):
    """`translator()` に渡された場所から (表のフォルダの親, 持ち主の名前) を決める。"""
    if not isinstance(where, str):
        where = getattr(where, "__file__", None)
    if not isinstance(where, str) or not where:
        return None, "?"
    path = os.path.abspath(where)
    start = path if os.path.isdir(path) else os.path.dirname(path)
    if _same_or_inside(start, _LOADER_DIR):
        return _LOADER_DIR, LOADER_NAME
    current = start
    while True:
        if os.path.isfile(os.path.join(current, MANIFEST_NAME)):
            return current, os.path.basename(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    # mod.json が見つからない（MOD の外から呼んだ）。呼んだファイルの隣の lang/ を見る
    return start, os.path.basename(start) or start


def _out_dir():
    """ローダが決めた `out/`。ローダが boot していなければ None。"""
    package = sys.modules.get(__package__ or LOADER_NAME)
    state = getattr(package, "_state", None)
    if isinstance(state, dict):
        return state.get("out_dir")
    return None


def _note(owner: str, lang: str, text, what: str) -> None:
    """抜けを `out/i18n_missing.log` へ (持ち主, 言語, 原文) ごとに1回だけ書く。投げない。

    行の形は `ctx.logger` と同じ（`[時刻] 本文`）。`out/` が決まっていない（ローダの外）なら書かない。
    """
    try:
        key = (owner, lang, text)
        with _LOCK:
            if key in _NOTED:
                return
            _NOTED.add(key)
        out_dir = _out_dir()
        if not out_dir:
            return
        body = "{} {} {}".format(what, owner, lang)
        if text is not None:
            body += " " + json.dumps(text, ensure_ascii=False)
        line = "[{}] {}".format(datetime.datetime.now().isoformat(timespec="milliseconds"), body)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, MISSING_LOG), "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _manifest_source_lang(folder):
    """`folder/mod.json` の `SOURCE_LANG_KEY`。無い・読めない・空なら `SOURCE_LANG`。"""
    if not folder:
        return SOURCE_LANG
    try:
        with open(os.path.join(folder, MANIFEST_NAME), encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except Exception:
        return SOURCE_LANG
    if not isinstance(data, dict):
        return SOURCE_LANG
    return _clean_lang(data.get(SOURCE_LANG_KEY)) or SOURCE_LANG


def source_lang(where) -> str:
    """`where`（ふつうは `__file__`）の MOD の原文の言語コード。`translator(where).source` と同じ。

    `mod.json` の `"source_lang"` を読む。書いていない MOD・ローダ・MOD の外は `SOURCE_LANG`（`ja`）。
    """
    return translator(where).source


def _read_table(folder: str, lang: str, owner: str):
    """`lang/<lang>.json` を読む。無ければ None、読めなければ記録して None。str → str の項目だけ残す。"""
    path = os.path.join(folder, LANG_DIRNAME, lang + ".json")
    if not os.path.isfile(path):
        _note(owner, lang, None, "no-table")
        return None
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except Exception as exc:
        _note(owner, lang, None, "unreadable-table ({})".format(type(exc).__name__))
        return None
    if not isinstance(data, dict):
        _note(owner, lang, None, "unreadable-table (not an object)")
        return None
    return {key: value for key, value in data.items()
            if isinstance(key, str) and isinstance(value, str)}


class Translator(object):
    """1つの MOD（またはローダ）の訳を引く関数。`i18n.translator()` が作る。

    `t(原文, **値)` で訳を返す。`t(原文, _ctx=文脈)` で文脈つきのキーを先に引く。
    `t(原文, _lang=言語コード)` で今の言語の代わりにその言語で引く（ゲームのプロンプトに足す文。`p.lang` を渡す）。
    `t.pick(辞書)` と `t.lang()` も持つ。
    """

    def __init__(self, folder, owner):
        self.folder = folder
        self.owner = owner
        self._source = None

    @property
    def source(self):
        """原文の言語コード（`mod.json` の `"source_lang"`。無ければ `ja`）。初めて引いたときに1回だけ読む。"""
        if self._source is None:
            is_mod = self.folder is not None and self.owner != LOADER_NAME
            self._source = _manifest_source_lang(self.folder) if is_mod else SOURCE_LANG
        return self._source

    def _table(self, lang):
        if self.folder is None:
            return None
        key = (self.folder, lang)
        with _LOCK:
            if key not in _TABLES:
                _TABLES[key] = _read_table(self.folder, lang, self.owner)
            return _TABLES[key]

    def lookup(self, text, lang=None, _ctx=None):
        """訳だけを引く（埋めない）。`lang` を省くと今の言語。見つからなければ原文。

        `_ctx` を渡すと、言語ごとに文脈つきのキーを先に引き、無ければ文脈なしのキーを引く
        （今の言語の文脈つき → 文脈なし → en の文脈つき → 文脈なし → 原文）。
        文脈つきのキーが無いだけでは抜けとして書かない。
        原文の言語（`source`）では表を引かない。原文が en の MOD は en の表へも落とさない。
        """
        lang = lang or locale()
        source = self.source
        if lang == source or not text:
            return text
        keyed = context_key(text, _ctx)
        order = (lang,) if FALLBACK_LANG in (lang, source) else (lang, FALLBACK_LANG)
        for code in order:
            table = self._table(code)
            if table is None:
                continue
            if keyed != text:
                got = table.get(keyed)
                if got:
                    return got
            got = table.get(text)
            if got:
                return got
            # 表は在るのにキーが無い（空の訳も含む）。文脈つきなら、抽出の道具が足すキーで書く
            _note(self.owner, code, keyed, "missing")
        return text

    def __call__(self, text, /, **values):
        # 原文は位置専用（埋め所の名前に `text` を使っても埋め込みの値として受ける）
        context = values.pop(CONTEXT_KEYWORD, None)
        lang = _clean_lang(values.pop(LANG_KEYWORD, None))
        if not isinstance(text, str):
            return text
        template = self.lookup(text, lang, _ctx=context)
        if values:
            return frames.safe_format(template, **values)
        return template

    def pick(self, choices, /, **values):
        """`{"ja":…, "en":…, …}` を今の言語 → en → ja の順で引く。

        None と空文字列は無いものとして飛ばす。どれも無ければ、空でない最初の値か `""`。
        辞書でなければそのまま返す。値を渡すと、引いた文字列に埋める。
        辞書は位置専用（埋め所の名前に `choices` を使っても埋め込みの値として受ける）。
        `_ctx` は表を引かないので使わない（埋め込みの値にもしない）。`_lang` で今の言語の代わりに引く言語を名指しできる。
        `_empty=True` なら空文字列も値として受ける（`{"ja": "", "en": " "}` のようなつなぎの表。1.24.0）。
        """
        values.pop(CONTEXT_KEYWORD, None)
        lang = _clean_lang(values.pop(LANG_KEYWORD, None)) or locale()
        empty_ok = bool(values.pop(EMPTY_KEYWORD, False))
        if not isinstance(choices, dict):
            return choices

        def usable(value):
            return value is not None and (empty_ok or value != "")

        got = None
        for code in (lang, FALLBACK_LANG, SOURCE_LANG):
            value = choices.get(code)
            if usable(value):
                got = value
                break
        if got is None:
            got = next((value for value in choices.values() if usable(value)), "")
        if values and isinstance(got, str):
            return frames.safe_format(got, **values)
        return got

    @staticmethod
    def lang():
        """`i18n.locale()` と同じ。"""
        return locale()

    def languages(self):
        """この MOD が訳の表（`lang/<言語>.json`）を持つ言語コードの並び（名前の順）。原文の言語は入らない。

        MOD が前の版でセーブやプロンプトに書いた文を、どの言語の形でも見分けるときに使う（表の言語を決め打ちしない）。
        """
        if self.folder is None:
            return []
        folder = os.path.join(self.folder, LANG_DIRNAME)
        try:
            names = os.listdir(folder)
        except OSError:
            return []
        codes = sorted(name[:-5] for name in names if name.endswith(".json"))
        return [code for code in codes if code and code != self.source]

    def __repr__(self):
        return "<i18n.Translator {}>".format(self.owner)


def translator(where) -> Translator:
    """`where`（ふつうは `__file__`）の MOD の表を引く翻訳関数を返す。

    `where` から上へたどって `mod.json` のあるフォルダを MOD のフォルダとし、
    その `lang/<言語コード>.json` を引く。ローダのパッケージの中からなら
    `runtime/instantale_modloader/lang/`。モジュール（`__file__` を持つもの）も渡せる。
    表は言語ごとに初めて引いたときに1回だけ読む。同じフォルダには同じ関数を返す。
    """
    folder, owner = _owner_of(where)
    key = os.path.normcase(folder) if folder else None
    with _LOCK:
        made = _TRANSLATORS.get(key)
        if made is None:
            made = Translator(folder, owner)
            _TRANSLATORS[key] = made
        return made


def reset() -> None:
    """読んだ表・作った翻訳関数・抜けの記録の覚え・ゲームの表から引いた控えを捨てる（検査と、表を直した後の読み直し用）。

    `override()` の積み上げは捨てない（`with` を抜けたときに外れる）。
    """
    with _LOCK:
        _TABLES.clear()
        _TRANSLATORS.clear()
        _NOTED.clear()
        _GAME_TEXTS.clear()
        _GAME_PATTERNS.clear()
        _GAME_SHAPES.clear()
