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

人物の状態を画面に出す MOD（`121_` / `416_`）が使う語（怪我の部位と段階・能力値・属性の名前）と怪我の読み方も、ここに置く。

置き場は `sys` の属性（`_instantale_sheet_text`）。注入し直しをまたいで残る。
"""
import sys

from . import frames, i18n, log, state, window_call, window_entries, window_put

t = i18n.translator(__file__)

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


# ------------------------------------------------------------ 人物欄の語（部位・段階・能力値・属性の名前）
#: 部位の名前。並びはゲームが能力値へ倍率を掛ける順（`body_parts` の並び）。
PART_NAMES = {"head": i18n.mark("頭"), "body": i18n.mark("胴体"), "arms": i18n.mark("腕"),
              "legs": i18n.mark("脚"), "organs": i18n.mark("内臓"), "sanity": i18n.mark("精神")}

#: 段階の言葉は部位の性質で3組に分ける。
#: ゲームの `lost` は倍率がいちばん重いだけの段階で、欠損にも死亡にもならない。
#: 治っても不自然でない言葉にしてある。
PART_GROUPS = {"arms": "limb", "legs": "limb", "head": "vital", "body": "vital", "organs": "vital",
               "sanity": "mind"}
STAGE_NAMES = {
    "limb": {"hurt": i18n.mark("軽傷"), "damaged": i18n.mark("重傷"), "disabled": i18n.mark("麻痺"),
             "lost": i18n.mark("使用不能")},
    "vital": {"hurt": i18n.mark("軽傷"), "damaged": i18n.mark("重傷"), "disabled": i18n.mark("重体"),
              "lost": i18n.mark("危篤")},
    "mind": {"hurt": i18n.mark("軽い不調"), "damaged": i18n.mark("重い不調"), "disabled": i18n.mark("衰弱"),
             "lost": i18n.mark("錯乱")},
}

#: 能力値の名前。ゲーム自身の語なので MOD の表に入れず、画面にはゲームの訳の表で引いて出す（`ability_name`）。
ABILITY_NAMES = {"strength": "筋力", "dexterity": "器用", "constitution": "耐久",
                 "intelligence": "知力", "wisdom": "判断", "charisma": "魅力"}

#: スキルの属性の英語の鍵（ゲームのデータに英語のまま入っていることがある。実機で `physical`）。
#: `物理` と `魔法` はゲーム自身の語なので印を付けず、画面にはゲームの訳の表で引いて出す（`element_name`）。
ELEMENT_NAMES = {"physical": "物理", "magical": "魔法", "magic": "魔法", "fire": i18n.mark("火"),
                 "water": i18n.mark("水"), "ice": i18n.mark("氷"), "lightning": i18n.mark("雷"),
                 "thunder": i18n.mark("雷"), "wind": i18n.mark("風"), "earth": i18n.mark("土"),
                 "dark": i18n.mark("闇"), "darkness": i18n.mark("闇"), "light": i18n.mark("光"),
                 "holy": i18n.mark("聖"), "poison": i18n.mark("毒", _ctx="属性")}


def _whole(value):
    """整数として読めた値。読めなければ None（`bool` は数にしない。ローダの `frames.is_number`）。"""
    if not frames.is_number(value):
        return None
    return int(value) if float(value) == int(value) else value


def injured_parts(body_parts):
    """怪我のある部位 `[(部位, 段階, 怪我の重さ)]`。並びは `body_parts` のまま。

    段階が `intact` の部位と、形の読めない部位は入れない。
    """
    if not isinstance(body_parts, dict):
        return []
    found = []
    for part, info in body_parts.items():
        stage = info.get("stage") if isinstance(info, dict) else getattr(info, "stage", None)
        if not isinstance(stage, str) or not stage.strip() or stage == "intact":
            continue
        injury = info.get("injury") if isinstance(info, dict) else getattr(info, "injury", None)
        found.append((str(part), stage, _whole(injury)))
    return found


def part_name(part):
    """部位の表示名（今の言語）。表に無い部位はゲームの値のまま。"""
    name = PART_NAMES.get(part)
    return t(name) if name is not None else part


def stage_name(part, stage):
    """段階の表示名（今の言語）。表に無い部位・段階はゲームの値のまま。"""
    name = STAGE_NAMES.get(PART_GROUPS.get(part), {}).get(stage)
    return t(name) if name is not None else stage


def ability_name(ability):
    """能力値の表示名（ゲームの訳の表で引く）。表に無い能力値はゲームの値のまま。"""
    name = ABILITY_NAMES.get(ability)
    return i18n.game(name) if name is not None else ability


def element_name(element):
    """属性の表示名。英語の鍵なら今の言語の名前（ゲームの訳を先に引き、ゲームに無い語は MOD の表）。

    鍵でない値（ゲームのデータに日本語で入っている属性など）は、そのまま返す。
    """
    name = ELEMENT_NAMES.get(element.lower())
    if name is None:
        return element
    shown = i18n.game(name)
    # 「毒」はローダの表に別の意味（`Venom`）でもあるので、文脈つきで引く。文脈つきの訳が無い語は文脈なしの訳になる
    return shown if shown != name else t(name, _ctx="属性")
