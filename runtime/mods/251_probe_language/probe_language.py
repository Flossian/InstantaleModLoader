# -*- coding: utf-8 -*-
r"""計測: ゲームの表示言語と、MOD のフックに届く文の言語。ゲームは変えない。

MOD の英語対応の下調べ。日本語表示（`scripts.languages.language == 'ja'`）の記録しか無く、
英語表示で次がどうなるかが分かっていない。

    1. LLM へ送る指示文が、MOD のフックの段で日本語か英語か。ゲームは指示文も
       `scripts.languages:tr` に通す（GAME.md §2.29）。MOD はゲームの日本語の指示文や選択肢の文言を
       正規表現・比較で照合しているので、英語表示では黙って外れるおそれがある
    2. 画面の言語（`scripts.languages.language`・config.json の `ui_setting.language`）と、
       `app.language`（`japanese` / `english` の形）・世界とセーブの `language` の関係
    3. ゲームの訳の表の中身（MOD の訳語をゲームの訳語に揃える用語集にする）

録るもの。

    言語の設定   起動時・言語を選んだ・設定を保存した・`set_language` の後・世界を開いた後・
                タイトルへ戻った後に1行。送信や選択肢の組み直しのときも、言語が変わっていれば1行
    訳の表       `translate_dict`（完全一致）と `pattern_dict`（正規表現）を起動後に1回書き出す。
                Jev の訳の表と一括生成の画面の文言の表（`scripts.world_bulk_text.TEXT`）も、読めれば一緒に
    tr の入出力  `scripts.languages:tr` を通った（入力, 出力）の組を、言語と入力の組が初めての物だけ。
                上限を超えたら数だけ数える。フックの中は辞書の確認と追加だけで、書き出しは裏のスレッド
    プロンプト   LLM への送信ごとに、部品・頼みの名前・送信の言語と送信関数のモジュール（日本語用か言語別か）・
                本文の言語と、日本語用の関数を借りた頼みか（`151_`）・
                メッセージごとの role と字数と日本語の字の割合・全文。
                送信口の窓口（`llm.on_request`）に登録の新しい側と古い側の2つで載せ、ほかの MOD が書き換える
                前の messages を全文で1行、書き換えられた後の messages を違ったときだけ別の1行に残す。
                API 鍵・ヘッダは窓口に来ないので録らない
    選択肢       選択肢の窓口（`choices.provide` の `after`）で、組み直した後の `app.buttons` の文言・spec・
                MOD の印と、`app.to_display_buttons`。言語と文言の並びが初めての物だけ

`llm.wrap_outgoing` は使わない。書き換えなくても drift の書き換えの集計に「当たらなかった」として混ざる
（`241_` の docstring と同じ理由）。送信関数も自分では包まない（TECH.md §5.3）。

選択肢の窓口は、ほかの MOD が登録しているときだけ使う。この MOD だけが登録すると、窓口が組み直しと押下と
保存の包みを新しく立てる（右の欄の閉じ直しなどが走る）ので、測るだけの決まりに反する。

    out\language_probe.log                   読む用（言語の設定・表の件数・まとめ）
    out\language_tr.jsonl                    tr の組。1組1行
    out\language_prompts.jsonl               送信。1回1行（書き換えられた回はもう1行）
    out\language_choices.jsonl               選択肢。1画面1行
    out\language_probe\translate_dict.json   完全一致の表
    out\language_probe\pattern_dict.json     正規表現の表
    out\language_probe\other_tables.json     Jev と一括生成の画面の表
    out\language_probe\summary.json          tr・送信・選択肢の数（書き出しのたびに上書き）

読み取りだけ。引数は受け取ったまま `orig` へ渡す。乱数・state\・セーブ・設定を動かさない。
"""
import datetime
import json
import os
import re
import sys
import threading
import time

from instantale_modloader import choices, frames, llm, loads, read_json, saves, ui

OWNER = "251_probe_language"
#: 送信口の窓口で一番先に呼ばれる側（全 MOD の適用の後に登録する）。
OWNER_FIRST = "251_probe_language:first"

LOG_BASENAME = "language_probe.log"
TR_BASENAME = "language_tr.jsonl"
PROMPT_BASENAME = "language_prompts.jsonl"
CHOICE_BASENAME = "language_choices.jsonl"
DUMP_DIR = "language_probe"
TRANSLATE_DUMP = "translate_dict.json"
PATTERN_DUMP = "pattern_dict.json"
OTHER_DUMP = "other_tables.json"
SUMMARY_DUMP = "summary.json"

#: tr の組を録る上限（言語と入力の組の数。1プロセスで）。超えたら数だけ数える。
TR_LIMIT = 5000
#: 送信を録る上限（1プロセスで）。超えたら数だけ数える。
PROMPT_LIMIT = 2000
#: 選択肢の画面を録る上限（1プロセスで）。超えたら数だけ数える。
CHOICE_LIMIT = 2000

#: 裏のスレッドが溜まった行を書き出す間隔（秒）。
FLUSH_SECONDS = 10
#: まとめの行をログへ書く最短の間隔（秒）。
SUMMARY_SECONDS = 300

#: 訳の表を持つモジュール。
LANGUAGES_MODULE = "scripts.languages"
#: 一緒に書き出す表（モジュール, 属性）。
OTHER_TABLES = (("scripts.jev.core", "_translations"),
                ("scripts.jev.core", "missing_translations"),
                ("scripts.jev.integration", "MESSAGES"),
                ("scripts.world_bulk_text", "TEXT"))

#: 字の種類。日本語の字の割合は（ひらがな＋カタカナ＋漢字）÷ 空白を除いた字数。
HIRAGANA = re.compile("[ぁ-ゟ]")
KATAKANA = re.compile("[゠-ヿㇰ-ㇿｦ-ﾟ]")
KANJI = re.compile("[㐀-䶿一-鿿豈-﫿]")
LATIN = re.compile("[A-Za-z]")
SPACE = re.compile(r"\s")

#: 送信の控えを置く `req.memo` の鍵。
MEMO_KEY = OWNER

#: 1プロセスの控え。注入し直しで消えないよう `sys` に置く。
STORE_ATTR = "_instantale_probe_language_store"
STORE_VERSION = 1

#: 表を写すときの深さの上限。
PLAIN_DEPTH = 6


def process_store():
    """1プロセスに1つの控え。形が違えば作り直す。"""
    store = getattr(sys, STORE_ATTR, None)
    if isinstance(store, dict) and store.get("version") == STORE_VERSION:
        return store
    store = {
        "version": STORE_VERSION,
        "started": datetime.datetime.now().isoformat(timespec="seconds"),
        "pid": os.getpid(),
        "lock": threading.Lock(),           # 書き出しを1本にする
        "count_lock": threading.Lock(),     # 送信の通し番号
        "dumped": False,
        "tr": {"seen": {}, "calls": 0, "non_str": 0, "over": 0, "by_language": {}, "pending": []},
        "prompts": {"seq": 0, "recorded": 0, "over": 0, "rewritten": 0, "by_language": {}},
        "choices": {"seen": set(), "over": 0, "recorded": 0, "pending": []},
        "fonts": set(),
        "language_last": None,
        "summary_key": None,
        "summary_logged": 0.0,
    }
    setattr(sys, STORE_ATTR, store)
    return store


def brief(value, limit=200):
    """ログと JSON に載せる短い形。文字列と数はそのまま、ほかは形だけ。"""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "…"
    return frames.repr_value(value)


def script_counts(text):
    """字の種類ごとの数と、日本語の字の割合。"""
    if not isinstance(text, str) or not text:
        return {"chars": 0, "hiragana": 0, "katakana": 0, "kanji": 0, "latin": 0, "ja_ratio": 0.0}
    hiragana = len(HIRAGANA.findall(text))
    katakana = len(KATAKANA.findall(text))
    kanji = len(KANJI.findall(text))
    visible = len(text) - len(SPACE.findall(text))
    japanese = hiragana + katakana + kanji
    return {"chars": len(text), "hiragana": hiragana, "katakana": katakana, "kanji": kanji,
            "latin": len(LATIN.findall(text)),
            "ja_ratio": round(float(japanese) / visible, 3) if visible else 0.0}


def message_text(message):
    """`(role, 本文, 本文の形)`。本文が部品の並びなら文の部品をつなぐ。読めなければ本文は None。"""
    if isinstance(message, dict):
        role, content = message.get("role"), message.get("content")
    else:
        role, content = getattr(message, "role", None), getattr(message, "content", None)
    role = role if isinstance(role, str) or role is None else brief(role)
    if isinstance(content, str):
        return role, content, "str"
    if isinstance(content, (list, tuple)):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return role, "\n".join(parts), "parts"
    return role, None, type(content).__name__


def message_rows(messages):
    """メッセージごとの `{role, form, chars, …, ja_ratio, text}`。並びでなければ空。"""
    if not isinstance(messages, (list, tuple)):
        return []
    rows = []
    for message in messages:
        role, text, form = message_text(message)
        row = {"role": role, "form": form}
        row.update(script_counts(text))
        row["text"] = text
        rows.append(row)
    return rows


def plain(value, depth=0):
    """表を JSON に書ける形へ写す。正規表現は `.pattern`、知らない物は repr。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    pattern = getattr(value, "pattern", None)
    flags = getattr(value, "flags", None)
    if isinstance(pattern, (str, bytes)) and isinstance(flags, int):
        return {"pattern": pattern if isinstance(pattern, str) else repr(pattern), "flags": flags}
    if depth >= PLAIN_DEPTH:
        return repr(value)
    if isinstance(value, dict):
        return {(key if isinstance(key, str) else repr(key)): plain(item, depth + 1)
                for key, item in list(value.items())}
    if isinstance(value, (list, tuple)):
        return [plain(item, depth + 1) for item in list(value)]
    if isinstance(value, (set, frozenset)):
        return sorted((plain(item, depth + 1) for item in list(value)), key=repr)
    return repr(value)


def dump_translate(table):
    """完全一致の表の写し。`(JSON にする辞書, 言語ごとの件数, ログ用の要約)`。"""
    if not isinstance(table, dict):
        return ({"type": type(table).__name__, "repr": frames.short(repr(table), 4000)}, {},
                "translate_dict is {} (expected dict)".format(type(table).__name__))
    entries, counts, odd = {}, {}, {}
    for key, value in list(table.items()):
        name = key if isinstance(key, str) else repr(key)
        if isinstance(value, dict):
            texts = {}
            for language, text in list(value.items()):
                code = str(language)
                texts[code] = text if isinstance(text, str) else plain(text)
                counts[code] = counts.get(code, 0) + 1
            entries[name] = texts
        else:
            entries[name] = {"<value>": plain(value)}
            kind = type(value).__name__
            odd[kind] = odd.get(kind, 0) + 1
    key_types = sorted({type(key).__name__ for key in list(table)[:500]})
    data = {"count": len(entries), "languages": counts, "key_types": key_types,
            "odd_value_types": odd, "entries": entries}
    summary = "translate_dict: {} entries, languages {}, key types {}{}".format(
        len(entries), counts, key_types, ", odd values {}".format(odd) if odd else "")
    return data, counts, summary


def dump_patterns(table):
    """正規表現の表の写し。`(JSON にする辞書, 言語ごとの件数, ログ用の要約)`。

    `[(compiled, {言語: 文})]` を見込む。辞書（`{compiled: {…}}`）でも読む。
    """
    if isinstance(table, dict):
        items = list(table.items())
    elif isinstance(table, (list, tuple)):
        items = list(table)
    else:
        return ({"type": type(table).__name__, "repr": frames.short(repr(table), 4000)}, {},
                "pattern_dict is {} (expected list)".format(type(table).__name__))
    entries, counts, odd = [], {}, {}
    for item in items:
        if not (isinstance(item, (list, tuple)) and len(item) == 2):
            entries.append({"<item>": plain(item)})
            kind = "item:" + type(item).__name__
            odd[kind] = odd.get(kind, 0) + 1
            continue
        compiled, texts = item
        pattern = getattr(compiled, "pattern", compiled)
        if not isinstance(pattern, str):
            kind = "pattern:" + type(compiled).__name__
            odd[kind] = odd.get(kind, 0) + 1
            pattern = repr(pattern)
        entry = {"pattern": pattern, "flags": getattr(compiled, "flags", None)}
        if isinstance(texts, dict):
            entry["texts"] = {}
            for language, text in list(texts.items()):
                code = str(language)
                entry["texts"][code] = text if isinstance(text, str) else plain(text)
                counts[code] = counts.get(code, 0) + 1
        else:
            entry["texts"] = {"<value>": plain(texts)}
            kind = "texts:" + type(texts).__name__
            odd[kind] = odd.get(kind, 0) + 1
        entries.append(entry)
    data = {"count": len(entries), "type": type(table).__name__, "languages": counts,
            "odd": odd, "entries": entries}
    summary = "pattern_dict: {} entries ({}), languages {}{}".format(
        len(entries), type(table).__name__, counts, ", odd {}".format(odd) if odd else "")
    return data, counts, summary


def dump_others():
    """`OTHER_TABLES` の写し。`(JSON にする辞書, ログ用の要約の並び)`。"""
    data, lines = {}, []
    for module_name, attr in OTHER_TABLES:
        name = "{}.{}".format(module_name, attr)
        module = sys.modules.get(module_name)
        if module is None:
            data[name] = {"missing": "module not loaded"}
            lines.append("{}: module not loaded".format(name))
            continue
        value = getattr(module, attr, None)
        if value is None:
            data[name] = {"missing": "no attribute"}
            lines.append("{}: no attribute".format(name))
            continue
        try:
            size = len(value)
        except TypeError:
            size = None
        data[name] = {"type": type(value).__name__, "len": size, "value": plain(value)}
        lines.append("{}: {} len={}".format(name, type(value).__name__, size))
    return data, lines


class TrRecorder(object):
    """`tr` の（入力, 出力）を、言語と入力の組が初めての物だけ控える。

    フックの中から呼ぶので、仕事は辞書の確認と追加だけ。書き出しは `take` で引き取った側がする。
    数はスレッドをまたいで少しずれうる（錠を取らない）。
    """

    def __init__(self, store, limit, language_of):
        self.store = store
        self.limit = limit
        self.language_of = language_of

    def note(self, text, result):
        store = self.store
        store["calls"] += 1
        if not isinstance(text, str):
            store["non_str"] += 1
            return
        language = self.language_of()
        key = (language, text)
        seen = store["seen"]
        if key in seen:
            return
        if len(seen) >= self.limit:
            store["over"] += 1              # 上限の後に来た、まだ録っていない入力の呼び出し（繰り返しも数える）
            return
        same = result == text
        seen[key] = same
        stats = store["by_language"].get(language)
        if stats is None:
            stats = store["by_language"].setdefault(language, {"unique": 0, "same": 0, "changed": 0})
        stats["unique"] += 1
        stats["same" if same else "changed"] += 1
        store["pending"].append((time.time(), language, text, result, same))

    def take(self):
        """溜まった組を引き取る（並びの頭から、引き取った数だけ消す）。"""
        pending = self.store["pending"]
        rows = list(pending)
        del pending[:len(rows)]
        return rows


def tr_row(entry):
    at, language, text, result, same = entry
    return {"at": datetime.datetime.fromtimestamp(at).isoformat(timespec="seconds"),
            "lang": language, "in": text,
            "out": result if isinstance(result, str) else plain(result),
            "out_type": type(result).__name__, "same": same}


def choice_rows(app):
    """組み直した後の `app.buttons` の写し。`(ボタンの並び, 表示の並び)`。"""
    buttons = getattr(app, "buttons", None)
    rows = []
    for entry in list(buttons) if isinstance(buttons, (list, tuple)) else ():
        if not isinstance(entry, dict):
            rows.append({"text": brief(entry), "entry_type": type(entry).__name__})
            continue
        data = ui.spec_data(ui.spec_of(entry))
        cls_name = data.get("cls_name") if isinstance(data, dict) else None
        args = data.get("args") if isinstance(data, dict) else None
        rows.append({
            "text": entry.get("text") if isinstance(entry.get("text"), str) else brief(entry.get("text")),
            "spec": cls_name if isinstance(cls_name, str) else None,
            "args": [brief(arg) for arg in args] if isinstance(args, (list, tuple)) else None,
            "mod_marks": sorted(str(key) for key in entry if str(key).startswith("mod_")),
            "declared": choices.ours(entry),
        })
    shown = getattr(app, "to_display_buttons", None)
    shown = [brief(text) for text in shown] if isinstance(shown, (list, tuple)) else brief(shown)
    return rows, shown


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    record_tr = ctx.jsonl(TR_BASENAME)
    record_prompt = ctx.jsonl(PROMPT_BASENAME)
    record_choice = ctx.jsonl(CHOICE_BASENAME)
    store = process_store()
    # フックの中では ctx の apply の間だけの値を読まない（TECH.md §3.1.3）。使う値はここで控える
    generation = getattr(ctx, "generation", None)
    dump_paths = {name: ctx.out_path(DUMP_DIR, name)
                  for name in (TRANSLATE_DUMP, PATTERN_DUMP, OTHER_DUMP, SUMMARY_DUMP)}
    languages_ref = {"module": None}

    def now():
        return datetime.datetime.now().isoformat(timespec="seconds")

    def tr_language():
        module = languages_ref["module"]
        if module is None:
            module = sys.modules.get(LANGUAGES_MODULE)
            languages_ref["module"] = module
        return getattr(module, "language", None) if module is not None else None

    recorder = TrRecorder(store["tr"], TR_LIMIT, tr_language)

    # ------------------------------------------------------------ 言語の設定
    def language_brief(app):
        """安い読みだけ（送信・組み直しのたびに見る）。"""
        world_dict = getattr(app, "world_dict", None) if app is not None else None
        return {"tr": tr_language(),
                "app": brief(getattr(app, "language", None)) if app is not None else None,
                "world_dict": brief(world_dict.get("language")) if isinstance(world_dict, dict) else None}

    def named_scalars(obj, hints):
        """`obj` の属性のうち、名前に `hints` を含む文字列・数。"""
        found = {}
        if obj is None:
            return found
        try:
            names = list(vars(obj).keys())
        except TypeError:
            return found
        for name in names:
            lowered = str(name).lower()
            if not any(hint in lowered for hint in hints):
                continue
            value = frames.attr(obj, name, None)
            if value is None or isinstance(value, (bool, int, float, str)):
                found[str(name)] = brief(value)
        return found

    def hud_font(app):
        hud = ui.find_hud(app) if app is not None else None
        label = frames.attr(hud, "text_display", None) if hud is not None else None
        return brief(getattr(label, "font_name", None)) if label is not None else None

    def config_language():
        """ゲームの config.json の `ui_setting.language`（ほかの項目は読まない）。"""
        data = read_json(os.path.join(saves.data_dir(), "config.json"), None, report=lambda _text: None)
        setting = data.get("ui_setting") if isinstance(data, dict) else None
        if not isinstance(setting, dict):
            return "<unreadable>"
        return brief(setting.get("language"))

    def language_state(app, with_config):
        found = language_brief(app)
        world = getattr(app, "world", None) if app is not None else None
        found["world_attrs"] = named_scalars(world, ("lang",))
        found["app_attrs"] = named_scalars(app, ("lang", "font"))
        jev = sys.modules.get("scripts.jev.integration")
        found["jev"] = brief(getattr(jev, "_language", None)) if jev is not None else "<not loaded>"
        found["font"] = hud_font(app)
        if with_config:
            found["config"] = config_language()
        return found

    def note_language(reason, app=None, extra=None, with_config=False, implicit=False):
        """言語の設定を1行。`implicit` なら安い読みが前と同じときは書かない。"""
        try:
            if app is None:
                app = ui.find_app()
            key = json.dumps(language_brief(app), sort_keys=True, default=str)
            if implicit and key == store["language_last"]:
                return
            store["language_last"] = key
            found = language_state(app, with_config)
            write("language [{}] {}{}".format(reason, found, " {}".format(extra) if extra else ""))
        except Exception:
            ctx.log_exc("language probe: cannot read the language ({})".format(reason))

    @ctx.wrap("__main__:InstantaleApp.set_language", required=False, safe=True)
    def set_language(orig, self, *args, **kwargs):
        before = language_brief(self)
        result = orig(self, *args, **kwargs)
        note_language("set_language", self, with_config=True,
                      extra={"args": [brief(arg) for arg in args],
                             "kwargs": {str(k): brief(v) for k, v in kwargs.items()}, "before": before})
        return result

    @ctx.wrap("scripts.hud.hud_option:OptionUIScreen.on_language_choice", required=False, safe=True)
    def on_language_choice(orig, self, *args, **kwargs):
        before = language_brief(ui.find_app())
        result = orig(self, *args, **kwargs)
        note_language("on_language_choice", None, with_config=True,
                      extra={"choice": [brief(arg) for arg in args], "before": before})
        return result

    @ctx.wrap("scripts.hud.hud_option:OptionUIScreen.save_setting", required=False, safe=True)
    def save_setting(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        note_language("save_setting", None, with_config=True)
        return result

    def install_jev_language(target, head):
        @ctx.wrap(target, required=False, safe=True)
        def jev_language(orig, *args, **kwargs):
            result = orig(*args, **kwargs)
            note_language(head, None, extra={"args": [brief(arg) for arg in args]})
            return result

    install_jev_language("scripts.jev.core:set_language", "jev.core.set_language")
    install_jev_language("scripts.jev.integration:set_language", "jev.integration.set_language")

    @ctx.wrap("scripts.functions:get_default_font_for_language", required=False, safe=True)
    def default_font(orig, *args, **kwargs):
        result = orig(*args, **kwargs)
        try:
            key = (repr(brief(args[0] if args else kwargs.get("language"))), repr(brief(result)))
            if key not in store["fonts"]:
                store["fonts"].add(key)
                write("font: get_default_font_for_language({}) -> {}".format(*key))
        except Exception:
            pass
        return result

    def after_load(call):
        note_language(getattr(call, "label", "load"), getattr(call, "app", None))

    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME, loads.TITLE), after=after_load, write=write)

    # ------------------------------------------------------------ tr の入出力
    # 25 のモジュールへ from-import された写しは、ローダの別名の張り替えが既定で拾う（TECH.md §4.1）。
    # 先に読み込んだ `130_` も `tr` を包むので、ここで見える出力は `130_` の書き換えの後。
    @ctx.wrap("scripts.languages:tr", required=False, safe=True)
    def tr(orig, *args, **kwargs):
        result = orig(*args, **kwargs)
        recorder.note(args[0] if args else kwargs.get("text"), result)
        return result

    # ------------------------------------------------------------ プロンプト
    def capture(req, order):
        """送る前の messages を全文で1行。先に呼ばれた側だけが書く。"""
        memo = req.memo
        if MEMO_KEY in memo:
            return None
        rows = message_rows(req.message)
        memo[MEMO_KEY] = {"texts": [(row["role"], row["text"]) for row in rows], "id": None}
        prompts = store["prompts"]
        with store["count_lock"]:
            prompts["seq"] += 1
            seq = prompts["seq"]
            if prompts["recorded"] >= PROMPT_LIMIT:
                prompts["over"] += 1
                return None
            prompts["recorded"] += 1
        ident = "{}-{}".format(store["pid"], seq)
        memo[MEMO_KEY]["id"] = ident
        app = req.app
        languages = language_brief(app)
        total = script_counts("\n".join(row["text"] for row in rows if isinstance(row["text"], str)))
        by_language = prompts["by_language"].setdefault(str(languages["tr"]), {"requests": 0, "ja_ratio_sum": 0.0})
        by_language["requests"] += 1
        by_language["ja_ratio_sum"] = round(by_language["ja_ratio_sum"] + total["ja_ratio"], 3)
        structure = req.structure
        # 送信の言語は包んだ送信関数のモジュールで決まる（日本語用か言語別か。TECH.md §5.3）。
        # 本文の言語（`lang`）は、日本語用の関数を借りた頼み（`borrowed`）だけ日本語になる
        send_lang = getattr(req, "send_lang", None) or getattr(req, "lang", None)
        target = req.target if isinstance(req.target, str) else ""
        record_prompt({
            "kind": "request", "id": ident, "at": now(), "order": order,
            "manager": req.manager_name, "target": req.target, "provider": req.provider, "ns": req.ns,
            "send_lang": send_lang, "prompt_lang": getattr(req, "lang", None),
            "borrowed": bool(getattr(req, "borrowed", False)), "module": target.partition(":")[0] or None,
            "language_module": send_lang is not None and send_lang != getattr(llm, "BASE_PROMPT_LANGUAGE", "ja"),
            "structure": getattr(structure, "__name__", None) if structure is not None else None,
            "lang": languages["tr"], "app_language": languages["app"],
            "message_type": type(req.message).__name__,
            "total": total, "messages": rows,
            "owners": llm.request_owners(),
        })
        note_language("request", app, implicit=True)
        return None

    def capture_first(req):
        return capture(req, "first")

    def capture_probe(req):
        # 一番先に呼ばれる登録（全 MOD の適用の後に足す）がまだ無い間の受け皿。ここで書いた回は、
        # 先に読み込んだ MOD の書き換えの後の messages
        return capture(req, "probe")

    def after_send(req):
        """書き換えられた後の messages が送る前の控えと違えば、違ったメッセージだけを1行。"""
        held = req.memo.get(MEMO_KEY)
        if not isinstance(held, dict) or held.get("id") is None:
            return
        rows = message_rows(req.message)
        texts = [(row["role"], row["text"]) for row in rows]
        before = held["texts"]
        if texts == before:
            return
        changed = [index for index, pair in enumerate(texts)
                   if index >= len(before) or before[index] != pair]
        store["prompts"]["rewritten"] += 1
        record_prompt({"kind": "rewritten", "id": held["id"], "at": now(),
                       "count_before": len(before), "count_after": len(texts), "changed": changed,
                       "messages": [dict(rows[index], index=index) for index in changed]})

    llm.on_request(OWNER, ctx, capture_probe, after=after_send, write=write)

    # ------------------------------------------------------------ 選択肢
    def after_refresh(app):
        rows, shown = choice_rows(app)
        languages = language_brief(app)
        key = (languages["tr"], tuple(row.get("text") for row in rows))
        state = store["choices"]
        if key in state["seen"]:
            return
        if len(state["seen"]) >= CHOICE_LIMIT:
            state["over"] += 1
            return
        state["seen"].add(key)
        state["recorded"] += 1
        state["pending"].append({"at": now(), "lang": languages["tr"], "app_language": languages["app"],
                                 "buttons": rows, "shown": shown})
        note_language("choices", app, implicit=True)

    # ------------------------------------------------------------ 書き出し
    def dump_tables():
        module = sys.modules.get(LANGUAGES_MODULE)
        translate, t_counts, t_line = dump_translate(getattr(module, "translate_dict", None))
        patterns, p_counts, p_line = dump_patterns(getattr(module, "pattern_dict", None))
        ctx.write_json(dump_paths[TRANSLATE_DUMP], translate)
        ctx.write_json(dump_paths[PATTERN_DUMP], patterns)
        write(t_line)
        write(p_line)
        codes = sorted(set(t_counts) | set(p_counts))
        write("tables: language codes {} / scripts.languages.language={!r} / tr={}".format(
            codes, getattr(module, "language", None), type(getattr(module, "tr", None)).__name__))
        others, lines = dump_others()
        ctx.write_json(dump_paths[OTHER_DUMP], others)
        for line in lines:
            write("other table " + line)

    def summary():
        tr_state, prompts, picks = store["tr"], store["prompts"], store["choices"]
        return {
            "started": store["started"], "pid": store["pid"],
            "tr": {"calls": tr_state["calls"], "recorded": len(tr_state["seen"]), "limit": TR_LIMIT,
                   "over_limit_calls": tr_state["over"], "non_str_calls": tr_state["non_str"],
                   "by_language": tr_state["by_language"]},
            "prompts": {"requests": prompts["seq"], "recorded": prompts["recorded"], "limit": PROMPT_LIMIT,
                        "over_limit": prompts["over"], "rewritten": prompts["rewritten"],
                        "by_language": prompts["by_language"]},
            "choices": {"recorded": picks["recorded"], "limit": CHOICE_LIMIT, "over_limit": picks["over"]},
        }

    def flush(final=False):
        """溜まった行を書き、まとめを上書きする。表は起動後に1回。"""
        with store["lock"]:
            if not store["dumped"] and sys.modules.get(LANGUAGES_MODULE) is not None:
                store["dumped"] = True
                try:
                    dump_tables()
                except Exception:
                    ctx.log_exc("language probe: cannot dump the translation tables")
            for entry in recorder.take():
                record_tr(tr_row(entry))
            pending = store["choices"]["pending"]
            rows = list(pending)
            del pending[:len(rows)]
            for row in rows:
                record_choice(row)
            data = summary()
            key = json.dumps(data, sort_keys=True, default=str)
            if key == store["summary_key"]:
                return
            store["summary_key"] = key
            data["updated"] = datetime.datetime.now().isoformat(timespec="seconds")
            ctx.write_json(dump_paths[SUMMARY_DUMP], data)
            moment = time.time()
            if final or moment - store["summary_logged"] >= SUMMARY_SECONDS:
                store["summary_logged"] = moment
                write("summary: tr {} / prompts {} / choices {}".format(
                    data["tr"], {k: v for k, v in data["prompts"].items() if k != "by_language"},
                    data["choices"]))

    store["flush"] = flush

    def flusher():
        while not ctx.superseded():
            for _ in range(FLUSH_SECONDS):
                if ctx.superseded():
                    break
                time.sleep(1)
            try:
                flush(final=ctx.superseded())
            except Exception:
                ctx.log_exc("language probe: cannot write the records")

    def on_ready():
        note_language("startup", None, with_config=True)
        # 全 MOD の適用の後に登録する ＝ 送信口の窓口で一番先に呼ばれ、ほかの MOD が書き換える前を見る
        llm.on_request(OWNER_FIRST, ctx, capture_first, write=write)
        others = [key for key in choices.providers() if key != OWNER]
        if others:
            choices.provide(ctx, None, after=after_refresh, owner=OWNER)
            write("choices: reading the buttons after each refresh ({} other provider(s))".format(len(others)))
        else:
            write("choices: no other provider; not registering (the window would add its own hooks)")
        threading.Thread(target=flusher, name="language-probe-flush", daemon=True).start()

    ctx.on_ready(on_ready, key="{}:ready:{}".format(OWNER, generation))
    write("language probe: ready (generation {}, tr limit {}, prompt limit {}, choice limit {})".format(
        generation, TR_LIMIT, PROMPT_LIMIT, CHOICE_LIMIT))
