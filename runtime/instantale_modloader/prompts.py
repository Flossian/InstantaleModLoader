# -*- coding: utf-8 -*-
"""ゲームのプロンプトを言語によらず書き換える窓口（TECH.md §5.18）。

    from instantale_modloader import prompts

    conv = prompts.window(OWNER, ctx, "conversation_facilitator", write=write)

    @conv.edit
    def add_trade_rule(p):                       # p は Prompt。送る前に1回
        p.line("- 売買の提案の場合:").after(t("  - 値段を必ず添える。", _ctx="prompt"))
        p.section("【クエスト情報】").append(t("…", _ctx="prompt"))
        p.rule(t("…", _ctx="prompt"))             # 先頭の system の末尾に足す

ゲームはプロンプトを作る関数を言語ごとに別のモジュールに持ち、同じ関数でも言語で文の書き方が違う（GAME.md §2.12.3）。
窓口はその違いを引き受ける:

- 窓口はゲームの関数（頼みの名前）ごとに開く。日本語用・英語・繁体字のどのモジュールの送り口を通っても、同じ `edit` が呼ばれる。
- 場所は日本語の目印で指す。ローダが今の言語の文に引き直す。引き直す順は
  「目印そのもの → 手で直した表（`data/prompt_map_fixes.json`）→ プロンプトの地図（`data/prompt_map.json`。
  `tools/prompt_map.py` が exe から作る）→ ゲームの訳の表（`i18n.game_forms`。プロンプトに tr を通した文が入る所）」。
- 目印が見つからなければ、その操作だけ何もしない。`modloader.log` に `prompts: … could not find …; that edit was skipped` の1行を、
  持ち主・頼み・言語・目印の組ごとに1回書き、`misses()` で数える。

足す文の言語は `p.lang`（この送信のプロンプトの言語。ru 表示では en）で選ぶ。
`t(文, _ctx="prompt")` で引けば、MOD の `lang/<言語>.json` から引き、表に無い言語は英語に落ちる（TECH.md §5.17）。
"""

import io
import json
import os
import re
import threading

#: 地図と手で直した表の置き場（ローダのフォルダの下）。
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MAP_FILE = "prompt_map.json"
FIXES_FILE = "prompt_map_fixes.json"
#: 読める地図の形の版（`tools/prompt_map.py` の `FORMAT`）。
MAP_FORMAT = 1

#: 頼みの名前（`send_request` の `manager_name`）が、プロンプトを作る関数の名前と違うもの → 関数の名前。
#: 地図は関数の名前で引くので、窓口はこの表で頼みの名前を関数の名前に直してから引く（GAME.md §2.9・§2.12.3）。
MANAGER_FUNCTIONS = {
    "field_event_evaluator": "quest_referee_event_evaluate_new",
    "background_image_creator": "background_image_creator_new_2",
}

#: 節の見出しの行（`【…】` か、行頭の `[` + 大文字）。
HEADING_RE = re.compile(r"^\s*(?:【|\[[A-Z])")

_LOCK = threading.RLock()
_DATA = {}
_MISSES = {}


# ----------------------------------------------------------------- 地図
def _read(name):
    try:
        with io.open(os.path.join(DATA_DIR, name), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _tables():
    """`(地図の parts, 手で直した表)`。読めなければ空。1回だけ読む。"""
    with _LOCK:
        if "map" not in _DATA:
            data = _read(MAP_FILE)
            if data is None or data.get("format") != MAP_FORMAT:
                data = {}
            parts = data.get("parts") if isinstance(data.get("parts"), dict) else {}
            index = {}
            for part, functions in parts.items():
                if not isinstance(functions, dict):
                    continue
                for name, langs in functions.items():
                    if not isinstance(langs, dict):
                        continue
                    for lang, pairs in langs.items():
                        rows = [tuple(pair) for pair in pairs if isinstance(pair, list) and len(pair) == 2
                                and all(isinstance(x, str) for x in pair)] if isinstance(pairs, list) else []
                        index.setdefault(lang, {}).setdefault(name, []).extend(rows)
            fixes = _read(FIXES_FILE) or {}
            _DATA["map"] = index
            _DATA["fixes"] = fixes
        return _DATA["map"], _DATA["fixes"]


def reset():
    """読んだ地図と見落としの数を忘れる（検査用）。"""
    with _LOCK:
        _DATA.clear()
        _MISSES.clear()


def _fix_rows(fixes, lang, manager):
    """手で直した表の、言語 `lang` の行 `{日本語の目印: 文 か [文]}`。頼みの名前の行が先、`*` の行が後。"""
    langs = fixes.get(lang)
    if not isinstance(langs, dict):
        return []
    rows = []
    for key in (manager, "*"):
        table = langs.get(key) if key else None
        if isinstance(table, dict):
            rows.append(table)
    return rows


def _key_line(marker):
    lines = [line.strip() for line in marker.split("\n") if line.strip()]
    return max(lines, key=len) if lines else marker.strip()


def function_of(manager):
    """頼みの名前に当たる、プロンプトを作る関数の名前（`MANAGER_FUNCTIONS`。無ければ同じ名前）。"""
    return MANAGER_FUNCTIONS.get(manager, manager)


def candidates(marker, lang, manager=None, *, exact=False):
    """日本語の目印 `marker` を、言語 `lang` のプロンプトで探す文の候補（探す順。重なりなし）。

    | 順 | 出どころ |
    |---|---|
    | 1 | 目印そのもの（日本語のプロンプトと、`- vfx:` のような言語によらない目印） |
    | 2 | 手で直した表 `data/prompt_map_fixes.json` の `{言語: {頼みの名前か "*": {目印: 文か [文]}}}` |
    | 3 | プロンプトの地図の、目印を含む日本語の行の相手の行（頼みの名前の関数が先、ほかの関数が後） |
    | 4 | ゲームの訳の表（`i18n.game_forms`） |

    3 の地図の相手は、目印と同じ日本語の行の相手（そのまま目印の訳）と、目印を含む日本語の行の相手（行全体）の2通り。
    `exact=True` なら前の方だけにする（目印の所だけを置き換える `Prompt.replace` が行全体を替えないため）。
    `manager` は頼みの名前でも関数の名前でもよい（`function_of`）。
    """
    if not isinstance(marker, str) or not marker.strip():
        return []
    found = [marker]

    def add(value):
        if isinstance(value, str) and value.strip() and value not in found:
            found.append(value)

    if lang and lang != "ja":
        index, fixes = _tables()
        function = function_of(manager)
        seen = set()
        for key_name in (manager, function):
            if key_name in seen:
                continue
            seen.add(key_name)
            for table in _fix_rows(fixes, lang, key_name):
                value = table.get(marker)
                for item in (value if isinstance(value, list) else [value]):
                    add(item)
        key = _key_line(marker)
        functions = index.get(lang, {})
        names = ([function] if function in functions else []) + [n for n in functions if n != function]
        same, inside = [], []
        for name in names:
            for base, other in functions[name]:
                if base == key:
                    same.append(other)
                elif key in base and not exact:
                    inside.append(other)
        for value in same + inside:
            add(value)
    try:
        from . import i18n
        for value in i18n.game_forms(marker):
            add(value)
    except Exception:
        pass
    return found


def forms(marker, lang, manager=None, *, exact=False):
    """`candidates` から、言語 `lang` のプロンプトで探す形だけを返す（窓口の外で目印を探す・数える MOD 用）。

    `lang` が日本語でなければ日本語の目印そのものを外す。ほかの形を含む長い形（地図の、目印を含む行の相手）は外す。
    """
    found = candidates(marker, lang, manager, exact=exact)
    if lang and lang != "ja" and found and found[0] == marker:
        found = found[1:]
    return [form for form in found if not any(other != form and other in form for other in found)]


def _note_miss(owner, manager, lang, marker):
    key = (owner, manager, lang, marker)
    with _LOCK:
        first = key not in _MISSES
        _MISSES[key] = _MISSES.get(key, 0) + 1
    if first:
        from . import log
        log("prompts: {} could not find {!r} in {}@{}; that edit was skipped".format(
            owner or "?", marker[:60], manager or "?", lang or "?"))


def misses():
    """見つからなかった目印の数 `{(持ち主, 頼み, 言語, 目印): 回数}` の写し。"""
    with _LOCK:
        return dict(_MISSES)


# ----------------------------------------------------------------- プロンプト
def _content(turn):
    if isinstance(turn, dict) and isinstance(turn.get("content"), str):
        return turn["content"]
    return None


class Spot(object):
    """`Prompt.line` / `Prompt.section` の戻り値。見つからなければどの操作も何もしない（`found` が False）。"""

    def __init__(self, prompt, index, start, end, form):
        self._prompt = prompt
        self.index = index        # messages の何件目か（見つからなければ None）
        self.start = start        # 本文の中の始まり
        self.end = end            # 本文の中の終わり（行なら改行の手前、節なら次の見出しの手前の空行を除いた所）
        self.form = form          # 本文に在った目印の形（今の言語の文）

    @property
    def found(self):
        return self.index is not None

    def __bool__(self):
        return self.found

    @property
    def text(self):
        """行（節なら見出しの次から節の終わりまで）の文。見つからなければ空文字列。"""
        if not self.found:
            return ""
        return self._prompt.content(self.index)[self.start:self.end]

    def _splice(self, start, end, new):
        content = self._prompt.content(self.index)
        self._prompt._set(self.index, content[:start] + new + content[end:])
        return True

    def after(self, text):
        """次の行に `text` を足す（節なら節の最後の行の次）。"""
        return self.found and self._splice(self.end, self.end, "\n" + text)

    def before(self, text):
        """前の行に `text` を足す（節なら見出しの次の行、節の中身の前）。"""
        return self.found and self._splice(self.start, self.start, text + "\n")

    def replace(self, text):
        """行を `text` に替える（節なら見出しの次から節の終わりまで）。"""
        return self.found and self._splice(self.start, self.end, text)

    def append(self, text):
        """行の末尾に `text` を続ける（節なら `after` と同じ）。"""
        return self.found and self._splice(self.end, self.end, text if self._line else "\n" + text)

    _line = True


class Prompt(object):
    """窓口の `edit` に渡る、1回の送信のプロンプト。

    | 属性 | |
    |---|---|
    | `manager` | 頼みの名前（ゲームの関数の名前） |
    | `lang` | このプロンプトの本文の言語（`llm.Request.lang`。ふつうは送り口のモジュールの言語 `ja` / `en` / `zh-Hant`。
    日本語用の関数を借りた頼みは `ja`） |
    | `site` | ログ用の送り先の名前（プロバイダ名。構造の無い送信は末尾に `_ns`。前の `wrap_outgoing` の `site` と同じ形） |
    | `context` | `i18n.context()`（画面・部品・出力・世界の言語） |
    | `req` | 元の `llm.Request`（`structure`・`memo`・`app` など） |
    | `messages` | 今の messages（写し。ゲームの list と dict は書き換えない） |
    """

    def __init__(self, req, owner=None):
        self.req = req
        self.owner = owner
        self.manager = getattr(req, "manager_name", None)
        self.lang = getattr(req, "lang", None) or "ja"
        self.site = "{}{}".format(getattr(req, "provider", None) or "-", "_ns" if getattr(req, "ns", False) else "")
        from . import i18n
        self.context = i18n.context()
        message = getattr(req, "message", None)
        self.messages = list(message) if isinstance(message, list) else []
        self.changed = False

    # -- 本文
    def content(self, index):
        """`index` 件目の発言の本文（無ければ空文字列）。"""
        return _content(self.messages[index]) or ""

    def set(self, index, text):
        """`index` 件目の発言の本文を `text` に替える（丸ごと差し替える形。場所を目印で指せるなら `line` などを使う）。"""
        if not isinstance(text, str) or not -len(self.messages) <= index < len(self.messages):
            return False
        if _content(self.messages[index]) is None:
            return False
        self._set(index, text)
        return True

    def _set(self, index, new):
        turn = self.messages[index]
        if _content(turn) != new:
            self.messages[index] = dict(turn, content=new)
            self.changed = True

    def _locate(self, marker, role=None, exact=False):
        """`(何件目, 位置, 形)`。見つからなければ `(None, -1, None)`。"""
        for form in candidates(marker, self.lang, self.manager, exact=exact):
            for index, turn in enumerate(self.messages):
                content = _content(turn)
                if content is None or (role is not None and turn.get("role") != role):
                    continue
                pos = content.find(form)
                if pos >= 0:
                    return index, pos, form
        return None, -1, None

    def find(self, marker, *, role=None):
        """目印の今の言語の形が本文に在ればその文、無ければ None（見落としに数えない）。"""
        return self._locate(marker, role)[2]

    def has(self, marker, *, role=None):
        return self.find(marker, role=role) is not None

    def _miss(self, marker):
        _note_miss(self.owner, self.manager, self.lang, marker)
        return Spot(self, None, 0, 0, None)

    def line(self, marker, *, role=None):
        """目印を含む行。`Spot` を返す（`after` / `before` / `replace` / `append`）。"""
        index, pos, form = self._locate(marker, role)
        if index is None:
            return self._miss(marker)
        content = self.content(index)
        start = content.rfind("\n", 0, pos) + 1
        end = content.find("\n", pos + len(form))
        return Spot(self, index, start, len(content) if end < 0 else end, form)

    def section(self, heading, *, role=None):
        """見出し（`【クエスト情報】` など）の節。見出しの次の行から、次の見出しの手前まで。"""
        index, pos, form = self._locate(heading, role)
        if index is None:
            return self._miss(heading)
        content = self.content(index)
        head_end = content.find("\n", pos + len(form))
        if head_end < 0:
            spot = Spot(self, index, len(content), len(content), form)
            spot._line = False
            return spot
        start = head_end + 1
        end = len(content)
        offset = start
        for line in content[start:].split("\n"):
            if HEADING_RE.match(line):
                end = offset
                break
            offset += len(line) + 1
        body = content[start:end]
        end = start + len(body.rstrip("\n"))
        spot = Spot(self, index, start, end, form)
        spot._line = False
        return spot

    def replace(self, marker, text, *, role=None):
        """目印の今の言語の形を `text` に替える。替えたら True。

        地図の、目印を含むだけの行（行全体）では探さない（`candidates(exact=True)`）。行ごと替えるなら `line(…).replace`。
        """
        index, pos, form = self._locate(marker, role, exact=True)
        if index is None:
            self._miss(marker)
            return False
        content = self.content(index)
        self._set(index, content[:pos] + text + content[pos + len(form):])
        return True

    def sub(self, pattern, repl, *, role=None, count=0):
        """全部の発言（`role` を渡せばその発言だけ）の本文に、正規表現の置き換え `re.subn(pattern, repl, …)` を当てる。
        置き換えた数を返す（1.24.0）。

        目印を言語ごとの正規表現で持つ MOD 用（`p.lang` で引いた形を渡す）。地図での引き直しはしない。
        `count` は発言ごとの上限（0 は全部）。当たらなくても見落としには数えない。
        """
        regex = re.compile(pattern) if isinstance(pattern, str) else pattern
        total = 0
        for index, turn in enumerate(self.messages):
            content = _content(turn)
            if content is None or (role is not None and turn.get("role") != role):
                continue
            new, hits = regex.subn(repl, content, count=count)
            if hits:
                self._set(index, new)
                total += hits
        return total

    def each(self, fn, *, role=None):
        """全部の発言（`role` を渡せばその発言だけ）の本文を `fn(text)` に通す。文字列を返せばそれに替える
        （None は替えない）。替えた発言の数を返す（1.24.0）。

        前に `llm.wrap_outgoing` の `rewrite(texts, site)` で本文を1つずつ書き換えていた MOD が、窓口へ移るときの口。
        """
        changed = 0
        for index, turn in enumerate(self.messages):
            content = _content(turn)
            if content is None or (role is not None and turn.get("role") != role):
                continue
            new = fn(content)
            if isinstance(new, str) and new != content:
                self._set(index, new)
                changed += 1
        return changed

    def batch(self, fn, *, role=None):
        """空でない発言の本文（`role` を渡せばその発言だけ）を並びのまま `fn(texts)` に通し、同じ長さの並びが返れば
        替わった発言だけを替える。替えた発言の数を返す。本文が1つも無ければ `fn` を呼ばない（1.24.0）。

        前に `llm.wrap_outgoing` の `rewrite(texts, site)` で本文を頼み全体で見分けて書き換えていた MOD が、窓口へ移るときの口
        （`132_` / `143_` / `144_`）。並びでない・長さの違う戻り値は替えない。
        """
        spots = []
        for index, turn in enumerate(self.messages):
            content = _content(turn)
            if content and (role is None or turn.get("role") == role):
                spots.append((index, content))
        if not spots:
            return 0
        new_texts = fn([content for _index, content in spots])
        if not isinstance(new_texts, (list, tuple)) or len(new_texts) != len(spots):
            return 0
        changed = 0
        for (index, before), after in zip(spots, new_texts):
            if isinstance(after, str) and after != before:
                self._set(index, after)
                changed += 1
        return changed

    def insert(self, index, role, text):
        """`index` 件目の前に、`role` の発言 `text` を1件差し込む（`len(p.messages)` なら末尾に足す）。差し込んだら True（1.24.0）。"""
        if not isinstance(text, str) or not isinstance(role, str) or not isinstance(index, int):
            return False
        if not -len(self.messages) <= index <= len(self.messages):
            return False
        self.messages.insert(index, {"role": role, "content": text})
        self.changed = True
        return True

    def rule(self, text, *, role="system", unless=None, sep="\n", strip=True):
        """先頭の `role` の発言の末尾に `text` を足す（無ければ先頭の user）。`unless` の印が在れば足さない。"""
        return self.append(text, role=role, last=False, unless=unless, fallback="user", sep=sep, strip=strip)

    def append(self, text, *, role="user", last=True, unless=None, fallback=None, sep="\n", strip=True):
        """`role` の発言（`last` なら最後の発言）の末尾に、`sep`（既定は改行1つ）で区切って `text` を足す。足したら True。

        `strip` は足す前に本文の末尾から削る物。True なら空白と改行（`rstrip()`）、文字列ならその字（`rstrip(strip)`）、
        False なら削らない。
        """
        mark = unless if unless is not None else text
        if any(mark in (_content(turn) or "") for turn in self.messages):
            return False
        for wanted in (role, fallback):
            if wanted is None:
                continue
            order = range(len(self.messages) - 1, -1, -1) if last else range(len(self.messages))
            for index in order:
                turn = self.messages[index]
                if _content(turn) is not None and turn.get("role") == wanted:
                    body = self.content(index)
                    if strip is True:
                        body = body.rstrip()
                    elif isinstance(strip, str) and strip:
                        body = body.rstrip(strip)
                    self._set(index, body + sep + text)
                    return True
        return False


# ----------------------------------------------------------------- 窓口
class Window(object):
    """`window()` の戻り値。`edit` / `answer` をデコレータで登録する。"""

    def __init__(self, owner, ctx, managers, write, targets, late=False):
        self.owner = owner
        self.ctx = ctx
        self.managers = managers
        self.write = write
        self.targets = targets
        self.late = bool(late)
        self._edit = None
        self._answer = None

    def _key(self):
        names = self.managers
        if names is None:
            label = "*"
        elif isinstance(names, str):
            label = names
        elif callable(names):
            label = getattr(names, "__name__", "fn")
        else:
            label = ",".join(sorted(names))
        # `late` の窓口は同じ頼みの名前でも別の登録（1本の MOD が両方の段に開ける）
        return "{}@prompts{}:{}".format(self.owner, ":late" if self.late else "", label)

    def _register(self):
        from . import llm
        edit, answer = self._edit, self._answer
        owner = self.owner

        def before(req):
            if edit is None:
                return None
            prompt = Prompt(req, owner)
            edit(prompt)
            return prompt.messages if prompt.changed else None

        def after(req):
            answer(req)

        llm.on_request(self._key(), self.ctx, before if edit is not None else None,
                       managers=self.managers, targets=self.targets,
                       after=after if answer is not None else None, write=self.write, late=self.late)

    def edit(self, func):
        """送る前に `func(p)`（`p` は `Prompt`）を呼ぶ。返却型を替えるなら `p.req.structure` に入れる。"""
        self._edit = func
        self._register()
        return func

    def answer(self, func):
        """答えが返った後に `func(req)` を呼ぶ（`llm.on_request` の `after`。`req.result` が答え）。"""
        self._answer = func
        self._register()
        return func


def window(owner, ctx, managers=None, *, write=None, targets=None, late=False):
    """ゲームの関数 `managers`（頼みの名前1つ・名前の集まり・`fn(name) -> bool`・None で全部）の窓口を開く。

    言語別のモジュールの送り口にも当たる（`llm.on_request` と同じ）。`targets` は `llm.send_targets(...)` で絞るとき。
    同じ持ち主・同じ `managers` で開き直すと差し替える（注入し直すたびに `apply()` が走るため）。
    `late=True` は、ほかの窓口の書き換えの後に呼ぶ段（`llm.on_request` の `late`。1.24.0）。
    前に `llm.wrap_outgoing` で書き換えていた MOD が移るときに使う（書き換えの重なりが前と同じになる）。
    """
    return Window(owner, ctx, managers, write, targets, late)
