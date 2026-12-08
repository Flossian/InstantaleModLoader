# -*- coding: utf-8 -*-
"""脱獄（服役中の毎年の画面で備え、決行する）の決まり。ゲームに触らない部品。

服役の流れは GAME.md §2.20「逮捕・裁判・服役」（`238_probe_prison` の実機）。
年ごとの画面の「服役する」は `ImprisonmentPhaseManager(app, 残り年数, 罪状, 出来事, 刑期)` を
ボタンに載せていて、押すと1年進む（`elapse_days(365)`・年齢 +1）。
備えはこのボタンと同じ引数でゲームの服役を1年進め、見つかったときは残り年数と刑期を延ばして渡す。
"""

from instantale_modloader import frames, i18n, items, llm

from . import rules

#: 年ごとの画面の目印（ゲームの「服役する」のボタンが呼ぶクラス）。
SERVE_SPEC = "ImprisonmentPhaseManager"
#: 備えの後にゲームの服役を進めるときに `process_choice` へ渡す字（ゲームの「服役する」の字。画面には出さない）。
SERVE_TEXT = "服役する"

#: 備えの種類。`ability` は判定に使う能力値（None は金で買う）。
#: 並びは画面に出す順。文はどれも画面に出す所で訳す（`prison`）。
PREPS = (
    {"key": "dig", "ability": "dexterity", "label": i18n.mark("壁を削る（器用 {chance}%・露見 {detect}%）"),
     "ok": i18n.mark("夜ごと寝台の下の壁を削り、腕が通るほどの穴をあけた。"),
     "fail": i18n.mark("壁は思いのほか固く、爪が割れただけだった。")},
    {"key": "bribe", "ability": None, "label": i18n.mark("看守を手懐ける（{cost}G）"),
     "ok": i18n.mark("看守に{cost}ゴールドを握らせた。見回りの刻限を漏らしてくれるようになった。"),
     "fail": ""},
    {"key": "scout", "ability": "wisdom", "label": i18n.mark("抜け道を探る（判断 {chance}%・露見 {detect}%）"),
     "ok": i18n.mark("労役の行き帰りに目を配り、見張りの手薄な通路を見つけた。"),
     "fail": i18n.mark("牢の造りを探ったが、抜け道は見つからなかった。")},
)
PREP_BY_KEY = {prep["key"]: prep for prep in PREPS}

BREAK_LABEL = i18n.mark("脱獄を決行する（備え {prep}/{max}）")
#: 年ごとの画面に1つだけ足す入口。押すと備えと決行の一覧（2026-10-05）。
MENU_LABEL = i18n.mark("脱獄を試みる（備え {prep}/{max}）")
#: 一覧から年ごとの画面へ戻る。ゲームの「やめる」と同じ字（ゲームの訳の表で引く。`i18n.game`）。
BACK_LABEL = "やめる"
#: 前の版がセーブに焼いた自前ボタンの残骸を見分ける頭（窓口 `choices` の `labels`。前方一致。焼かれたのは原文だけ）。
#: 「やめる」は他の画面にもある文言なので入れない。
LABEL_HEADS = ("脱獄を試みる", "壁を削る", "看守を手懐ける", "抜け道を探る", "脱獄を決行する")

PREP_TEXT = i18n.mark("（備え {prep}/{max}）")
DETECTED_TEXT = i18n.mark("看守の抜き打ちで企てが露見した。備えは潰され、刑期が{years}年延びた。")
BREAK_TEXT = i18n.mark("鉄格子を抜け、闇に紛れて走り出した。看守たちが追ってくる！")
ESCAPED_TEXT = i18n.mark("追っ手を振り切り、牢獄の外へ出た。")
ESCAPED_LAW_TEXT = i18n.mark("{town}の官憲が、脱獄囚を追い始めた。（手配度 {before} → {after}）")

#: 決行の戦闘の相手の強さの下限（土地の難易度に対する %）。備えをいくら積んでもここより弱くしない。
EASE_FLOOR_PCT = 20

#: 決行の戦闘のあいだ持たせる即席の品（2026-10-08）。押収された装備は詰所にあり、牢から持ち出せない。
#: 能力値は今の装備の値から決める（`improvised_value`）。持っていない種類は持たせない。
#: 品は持ち物に入れない（ローダの窓口 `equipment.lend` で貸し、戦闘が終われば引き上げる）。
#: `stat` は品の属性の鍵の原文、`name` と `description` は日本語の世界の品のデータ（戦闘の LLM にも渡りうる）。
#: ほかの言語の品のデータは `IMPROVISED_BY_LANGUAGE`（`improvised_data`）。
#: `name` は物語欄の1行（`IMPROVISED_TEXT`）に出すときに訳す（`prison`）。
IMPROVISED = (
    {"key": "weapon", "stat": "攻撃力", "detail": "small_weapon", "name": i18n.mark("研いだ鉄片"),
     "description": "牢の壁から剥がした鉄の欠片を、石で研いで刃にしたもの。"},
    {"key": "wearable", "stat": "防御力", "detail": "clothing", "name": i18n.mark("囚人服"),
     "description": "粗い麻の囚人服。身を守る役にはほとんど立たない。"},
)
#: 日本語でない世界で品のデータに入れる名前と説明（ゲームのその言語の戦闘のプロンプトに渡りうる。`llm.for_language` で引き、
#: 表に無い言語は `IMPROVISED` の原文）。物語欄の1行は今までどおり `IMPROVISED` の `name` を訳して出す。
IMPROVISED_BY_LANGUAGE = {"en": {
    "weapon": {"name": "Sharpened iron shard",
               "description": "A scrap of iron pried from the cell wall and ground into a blade on a stone."},
    "wearable": {"name": "Prison clothes",
                 "description": "Coarse hemp prison clothes. They offer almost no protection."},
}}
#: 貸す品の鍵（持ち物の鍵と重ならない名前。持ち物にもセーブにも入れない）。
IMPROVISED_KEY = "jailbreak_{}"
IMPROVISED_TEXT = i18n.mark("押収された装備は看守の詰所にある。手にあるのは{items}だけだ。")
#: `IMPROVISED_TEXT` の品の名前をつなぐ語。
ITEM_JOIN = i18n.mark("と")
RECOVERED_TEXT = i18n.mark("逃げる途中で詰所に押し入り、押収されていた装備を取り戻した。")


#: int か float で bool ではない（ローダの `frames.is_number`）。
is_number = frames.is_number


def serve_args(args):
    """「服役する」のボタンの引数を `(残り年数, 罪状, 出来事, 刑期)` として読む。読めなければ None。

    実機の並び（`238_` の記録）: `[3, '指名手配者としての逮捕', '周辺地域で罪を重ね…', 3]`。
    """
    if not isinstance(args, (list, tuple)) or len(args) != 4:
        return None
    remaining, charges, details, term = args
    if not (is_number(remaining) and is_number(term)):
        return None
    return int(remaining), charges, details, int(term)


def extended(args, years):
    """残り年数と刑期を `years` 年延ばした引数。"""
    remaining, charges, details, term = args
    years = max(0, int(years))
    return [remaining + years, charges, details, term + years]


def prep_chance(score, base_pct, per_point_pct):
    """備えが実る確率（%）。能力値 15 で `base_pct`。"""
    return rules.ability_chance(score, base_pct, per_point_pct)


def detect_chance(prep, base_pct, per_prep_pct):
    """その年に企てが露見する確率（%）。積んだ備えが多いほど隠しにくい。"""
    pct = base_pct + max(0, int(prep)) * per_prep_pct
    return max(0, min(rules.CHANCE_CEILING, pct))


def eased_difficulty(difficulty, prep, ease_pct):
    """決行の戦闘の相手の難易度。備え1つごとに `ease_pct`% 弱くなり、下限は `EASE_FLOOR_PCT`%。"""
    if not is_number(difficulty):
        return None
    pct = max(EASE_FLOOR_PCT, 100 - max(0, int(prep)) * max(0, ease_pct))
    return max(1, int(round(difficulty * pct / 100.0)))


def improvised_value(worn, pct):
    """即席の品の能力値。今の装備の値 × `pct`%（1 以上）。装備が無ければ None（その種類は持たせない）。"""
    if not is_number(worn) or worn <= 0:
        return None
    return max(1, int(round(worn * max(0, pct) / 100.0)))


def improvised_data(spec, value, lang=None):
    """即席の品1つを、セーブの1件と同じ形の辞書にする（ゲームの `generate_item_from_dict` に渡す）。

    能力値の鍵はローダの `items.attr_set` で書く（日本語の世界は原文、ほかはゲームの訳の綴り）。
    名前と説明は言語 `lang`（省けばプロンプトの言語）の文。表に無い言語は原文。
    """
    words = (llm.for_language(IMPROVISED_BY_LANGUAGE, lang) or {}).get(spec["key"]) or spec
    attributes = {"item_detail": spec["detail"]}
    items.attr_set(attributes, spec["stat"], value)
    return {"name": words["name"], "item_type": spec["key"],
            "attributes": attributes,
            "description": words["description"], "value": 0, "rarity": "common", "skill": None,
            "upgrade_level": 0, "width_slots": 1, "height_slots": 1,
            "image_src": "Assets/images/item_candidates_dark/{}/1.png".format(spec["detail"]),
            "grid_pos": [0, 0]}


def bribe_cost(quest_reward, pct):
    """看守を手懐ける額。その土地の依頼1件の報酬 × 割合。"""
    return rules.guide_amount(quest_reward, pct)


def roll_prep(rng, prep, prep_max, chance, detect):
    """備え1年の結果。`(新しい備え, "ok"|"fail"|"detected")`。

    露見は備えが実ったかより先に引く（露見すれば、その年の手柄も含めて潰れる）。
    `chance` が None は金で買う備え（必ず実り、露見しない）。
    """
    if chance is not None and rng.random() * 100 < detect:
        return 0, "detected"
    if chance is None or rng.random() * 100 < chance:
        return min(prep_max, prep + 1), "ok"
    return prep, "fail"
