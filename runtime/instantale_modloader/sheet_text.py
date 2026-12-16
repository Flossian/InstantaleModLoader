# -*- coding: utf-8 -*-
"""人物欄（キャラクターシート）の箱に MOD の項目を足す窓口。TECH.md §3.3.43。

人物欄のスキルの箱は人物欄を描く MOD（`121_ui_character_sheet`）が足した箱で、素のゲームには無い。
健康状態の箱はゲームの箱で、いま効いている効果（`STATUS`）の名前はその中に `121_` が並べる。
ほかの MOD がその箱に行を出すとき、箱の持ち主を import すると MOD どうしの依存になる（TECH.md §3.2.3）。
項目を出す MOD はここに登録し、人物欄を描く MOD がここから読んで描く。何も包まない。

    出す側（apply() の中）   sheet_text.on(owner, ctx, fn, section=sheet_text.SKILLS, order=0, write=write)
                             fn(app, character) -> None            … 出さない
                                              -> 項目 / [項目, …]
                             項目 = {"line": "格闘 ★1(21/60)",          … 箱に足す1行
                                     "detail": {"name": "格闘の熟練 ★1",  … マウスを乗せたときの説明の1件（省いてよい）
                                                "effects": ["素手の攻撃 +33", …],   … 効果の行（文字列か {"text", …}）
                                                "text": "説明の文"}}
    描く側                   sheet_text.entries(app, character, section=sheet_text.SKILLS)
                             -> [{"owner", "line", "detail"}, …]   … detail は {"name", "effects": [{"text", …}], "text"} か None

- `character` は人物欄に出ている人物（主人公とは限らない）。出す側が見て、出さない相手には None を返す
- 並びは `order` の小さい順、同じなら登録の古い順（同じ持ち主の登録し直しは後ろへ回る。`window_put`）
- `line` が空の項目は数えない。`detail` の `effects` の文字列は `{"text": 文字列}` にそろえ、`text` の無い効果は落とす
- `fn` の例外は握って `errors` に残し、その MOD は何も出さなかったものとみなす。持ち主ごとに1回だけログに WARN を出す
- 登録した ctx が用済み（`ctx.superseded()`）なら呼ばない

置き場は `sys` の属性（`_instantale_sheet_text`）。注入し直しをまたいで残る。
"""
import sys

from . import frames, log, state, window_call, window_entries, window_put

#: スキルの箱。
SKILLS = "skills"
#: 健康状態の箱。いま効いている良い効果を置く（状態異常は描く側が `Character.status` から読む）。
#: `line` は効果の名前だけにする。複数の効果が1行に並ぶ。
STATUS = "status"
SECTIONS = (SKILLS, STATUS)

STORE_ATTR = "_instantale_sheet_text"


def _empty():
    return {"sections": {section: {} for section in SECTIONS}, "errors": [], "said": set()}


def _store():
    store = state.process_store(STORE_ATTR, _empty())
    for section in SECTIONS:
        store["sections"].setdefault(section, {})
    return store


def _section(section):
    if section not in SECTIONS:
        raise ValueError("sheet_text: section must be among {}, got {!r}".format(SECTIONS, section))
    return section


def on(owner, ctx, fn, section=SKILLS, order=0, write=None):
    """項目を返す関数を登録する。`apply()` の中で呼ぶ。同じ持ち主の登録は（箱ごとに）差し替える。"""
    if not callable(fn):
        raise TypeError("sheet_text.on needs a callable, got {!r}".format(type(fn)))
    if not frames.is_number(order):
        raise TypeError("sheet_text.on needs a number for order, got {!r}".format(type(order)))
    window_put(_store()["sections"][_section(section)], owner, (ctx, fn, order, write))


def off(owner, section=SKILLS):
    """登録を下げる。下げたら True。"""
    return _store()["sections"][_section(section)].pop(str(owner), None) is not None


def _rows(section):
    rows = window_entries(_store()["sections"][_section(section)])
    # sort は安定なので、同じ order の中は登録の古い順のまま
    return sorted(rows, key=lambda row: row[1][2])


def owners(section=SKILLS):
    """生きている登録の持ち主（並べる順）。ログと検査用。"""
    return [owner for owner, _entry in _rows(section)]


def reset():
    """全部忘れる（検査用）。"""
    setattr(sys, STORE_ATTR, _empty())


def _warn_once(owner, entry, line):
    store = _store()
    if owner in store["said"]:
        return
    store["said"].add(owner)
    write = entry[3]
    try:
        (write or (lambda text: log("sheet_text: " + text, level="WARN")))(line)
    except Exception:
        pass


def _effects(value):
    out = []
    for effect in value if isinstance(value, (list, tuple)) else ():
        if isinstance(effect, str):
            effect = {"text": effect}
        if isinstance(effect, dict) and isinstance(effect.get("text"), str) and effect["text"]:
            out.append(dict(effect))
    return out


def _detail(value):
    if not isinstance(value, dict):
        return None
    name = value.get("name") if isinstance(value.get("name"), str) else ""
    text = value.get("text") if isinstance(value.get("text"), str) else ""
    effects = _effects(value.get("effects"))
    if not (name or text or effects):
        return None
    return {"name": name, "effects": effects, "text": text}


def entries(app, character, section=SKILLS):
    """その箱に足す項目の並び `[{"owner", "line", "detail"}]`。描く側が人物欄を塗るときに呼ぶ。"""
    store = _store()
    out = []
    for owner, entry in _rows(section):
        ok, got = window_call(store, owner, entry[1], app, character)
        if not ok:
            _warn_once(owner, entry, "WARN sheet_text: the entry of {} raised: {}".format(
                owner, store["errors"][-1] if store["errors"] else "?"))
            continue
        if got is None:
            continue
        for item in (got if isinstance(got, (list, tuple)) else [got]):
            line = item.get("line") if isinstance(item, dict) else None
            if not isinstance(line, str) or not line.strip():
                continue
            out.append({"owner": owner, "line": line, "detail": _detail(item.get("detail"))})
    return out
