# -*- coding: utf-8 -*-
"""特質を効果へ置き換える決まり（ゲームに触らない部分）。DOC.md。

入口（`player_trait_effects.py`）が設定をまとめて渡す。ここは設定もゲームも読まない。

    効果の一覧   ability（能力値の補正。常に／条件つき）・price（店の買値と売値）・
                 battle（戦闘の効果。ローダの窓口 `battle_effects` の種類のうち特質に開くもの。
                 代償の種類 `BATTLE_COSTS` も percent は正で持ち、重さを負に数える）
    頼み文       build_messages(player, traits, severity_mode)
    返答の検算   normalize(data, traits, ...)   一覧に無いもの・範囲の外を捨てる
    重さ         weight(effects)                 severity と比べる（記録と「寄せる」に使う）
    表示         effect_text / summary / note_block
"""

import hashlib
import json
import math

from instantale_modloader import battle_effects, frames, i18n, llm

t = i18n.translator(__file__)

#: 能力値の鍵（`ability_scores` の綴り。窓口 `abilities` と同じ）。
STATS = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")

#: 能力値の名前。頼み文はこの原文のまま使い、表示は `lang` の言語で引く（英語は lang/en.json）。
STAT_LABELS = {"strength": i18n.mark("筋力"), "dexterity": i18n.mark("器用"), "constitution": i18n.mark("耐久"),
               "intelligence": i18n.mark("知力"), "wisdom": i18n.mark("判断"), "charisma": i18n.mark("魅力")}

#: 能力値の補正が効く条件。並びは頼み文と表示の順。名前は窓口の場面（`abilities.SITUATIONS`）と同じ。
CONDITIONS = ("always", "quest", "battle", "boss", "low_hp")

#: 前の版の条件 → 今の条件。ダンジョンは依頼の中にしか無く、遊ぶ側に依頼中との違いが見えないのでまとめた。
#: 置き換え済みの控えに残る `dungeon` は読むときに `quest` として扱う。
LEGACY_CONDITIONS = {"dungeon": "quest"}

#: 条件の重さ（常に効く補正を 1 とした割合）。効く場面が狭いほど軽い。
#: 能力値が効く場面（戦闘・依頼の出来事）はほとんど依頼と戦闘の中なので、その2つは大きくは割り引かない
#: （0.5 / 0.75 だった版は、AI が量を大きくして特質1つが mythic の装備並みになった。見本の変換の実測）。
CONDITION_WEIGHT = {"always": 1.0, "quest": 0.8, "battle": 0.8, "boss": 0.4, "low_hp": 0.6}

#: 条件つきの補正の表示。`{stat}` は能力値の名前、`{amount}` は符号つきの量。常に効く補正は `ABILITY_FORMAT`。
CONDITION_FORMATS = {"quest": i18n.mark("依頼中{stat}{amount}"), "battle": i18n.mark("戦闘中{stat}{amount}"),
                     "boss": i18n.mark("ボス戦で{stat}{amount}"), "low_hp": i18n.mark("体力半分以下で{stat}{amount}")}
ABILITY_FORMAT = i18n.mark("{stat}{amount}")

#: 頼み文での条件の説明。
CONDITION_TEXT = {
    "always": "常に",
    "quest": "依頼の最中（道中・ダンジョン・戦闘・出来事）",
    "battle": "戦闘中",
    "boss": "ボス戦",
    "low_hp": "体力が最大の半分以下のとき",
}


def condition_of(effect):
    """効果の条件（前の版の名前は今の名前に直す）。"""
    raw = effect.get("condition") if isinstance(effect, dict) else None
    return LEGACY_CONDITIONS.get(raw, raw) if raw else "always"

PRICE_SIDES = ("buy", "sell")
#: 値段の効果の表示。`{percent}` は符号つきの割合。
PRICE_FORMATS = {"buy": i18n.mark("買値{percent}%"), "sell": i18n.mark("売値{percent}%")}
#: 効果をつなぐ区切り（人物欄の1行・作成画面の箱の下・頼み文の効果の一覧）。
LIST_SEP = i18n.mark("・")

#: 1つの補正の量の上限（絶対値）。411 の装備の補正（1品で epic +1〜2・legendary +2〜3・mythic +3〜4）に揃える。
AMOUNT_MAX = 3
#: 値段の割合の上限（絶対値、％）。
PERCENT_MAX = 20
#: 値段の重さ（この％で 1）。
PERCENT_PER_WEIGHT = 5.0
#: 重さの目安 = severity × この値。severity 3 で常に +1〜2（epic 相当）、6 で +3（legendary 相当）。
SEVERITY_SCALE = 0.5
#: 戦闘の効果のうち特質に開く種類 → (上限の％, 重さ 1 あたりの％)。
#: 上限は 411 の装備の効果の legendary の強さ、重さは epic の強さの半分（epic の効果1つ ≈ 常に +2 の補正）。
#: 呪い・成長・処刑・連携・重装・呪縛・威光は品の性質（代償や討伐数を持つ）なので開かない。
BATTLE_EFFECTS = {
    "critical": (15, 5.0),
    "lifesteal": (10, 3.0),
    "pierce": (35, 10.0),
    "slayer": (30, 10.0),
    "venom": (30, 10.0),
    "daunt": (30, 10.0),
    "endure": (75, 25.0),
    "thorns": (30, 10.0),
    "regen": (3, 1.0),
    "guardian": (25, 10.0),
    "resist": (50, 15.0),
    "evade": (15, 5.0),
    "desperate": (30, 10.0),
    "reduce": (15, 5.0),
    "mend": (30, 10.0),
    # 代償（`BATTLE_COSTS`）。重さは負に数える。上限は量の上限（±3）に揃え、どれも重さ -3 で止まる
    "fragile": (15, 5.0),
    "falter": (15, 5.0),
    "unmend": (45, 15.0),
    "backlash": (15, 5.0),
}
#: 戦闘の効果のうち代償になる種類（窓口の `COST_KINDS`）。
BATTLE_COSTS = tuple(kind for kind in battle_effects.COST_KINDS if kind in BATTLE_EFFECTS)
#: 特効の相手の重さの割合（ボス戦は効く戦闘が少ない）。
SLAYER_FACTOR = {"boss": 0.4, "higher": 0.6, "wounded": 0.6, "unhurt": 0.6}
#: 頼み文での戦闘の効果の説明。
BATTLE_TEXT = {
    "critical": "会心。自分の攻撃が一段強く入る確率",
    "lifesteal": "吸収。与えたダメージのうち体力に戻す割合",
    "pierce": "貫通。敵の防御のうち無視する割合",
    "slayer": "特効。target の相手へのダメージの上乗せ。target は boss（ボス戦）・higher（自分より格上の敵）・"
              "wounded（体力が半分以下の敵）・unhurt（無傷の敵）のどれか",
    "venom": "毒。攻撃が当たったとき敵に毒を付ける確率（3ターン、毎ターン最大体力の4%）",
    "daunt": "怯み。攻撃が当たったとき敵を怯ませる確率（2ターン、敵の一撃が30%弱まる）",
    "endure": "不屈。倒れる一撃を体力1で耐える確率（戦闘に1回）",
    "thorns": "棘。受けたダメージのうち相手に返す割合",
    "regen": "再生。毎ターン戻る最大体力の割合",
    "guardian": "守護。仲間への一撃を代わりに受ける確率",
    "resist": "耐性。戦闘で敵に付けられた状態異常（毒・麻痺など）を防ぐ確率",
    "evade": "軽業。敵の一撃をかわす確率",
    "desperate": "火事場。体力が30%以下の間、受けるダメージを減らす割合",
    "reduce": "軽減。受けるダメージを減らす割合",
    "mend": "回復促進。戦闘中に受ける回復（回復の術・吸収・再生）を増やす割合",
    "fragile": "脆さ。受けるダメージが増える割合",
    "falter": "隙。自分の攻撃の手が止まり、空を切る確率",
    "unmend": "回復阻害。戦闘中に受ける回復（回復の術・吸収・再生）が減る割合",
    "backlash": "反動。戦闘が終わったときに失う最大体力の割合",
}
#: 決まりの版。量の物差しを変えたら上げる（古い版で置き換えた特質は、次の照合で置き換え直す）。
#: 3 で戦闘の効果を足した（前の版の特質は、戦闘の効果を選べる頼みで置き換え直す）。
#: 4 で戦闘の代償（脆さ・隙・回復阻害・反動）と回復促進を足した。
RULES_VERSION = 4
#: 1つの特質に付ける効果の数の上限。
EFFECTS_PER_TRAIT = 3
#: 数値にならない性質の文の長さの上限。
NOTE_CHARS = 80

#: 頼みの記録の分かれ目（`output_data/<世界>/<主人公>/<名前>/`）。
MANAGER = "mod_trait_effects"

#: この MOD が LLM へ足す文の見出し。二重に足さない目印にも使う。
#: LLM へ足す文（`NOTE_HEAD` / `NOTE_GUIDE` / `NOTE_SEP`）はゲームのプロンプトの途中に入るので、そのプロンプトの言語で引く。
#: ほかの言語の形は `lang/<言語>.json`（表に無い言語は英語。TECH.md §5.17）。英語の見出しはゲームの英語のプロンプトの【…】の形。
#: 前の版は言語ごとの表をコードに持ち、表に無い言語では日本語の形を足していた。
NOTE_HEAD = i18n.mark("【主人公の特質の効果】")
#: 見出しの下の説明の1文。
NOTE_GUIDE = i18n.mark("特質はゲームの数値に次のとおり反映されている（能力値はゲームが計算に足す）。"
                       "描写と判定はこれと食い違わないようにし、文の性質は関わる場面で判定と描写に反映する。")
#: 効果の文と性質の文の区切り。
NOTE_SEP = i18n.mark("／")
#: 変換の頼み文の目印（自分の頼みに効果の文を足さないため）。
CONVERTER_MARK = "【特質を効果に置き換える】"

#: `NOTE_CHARS` は全角の字数。ほかの言語で同じ中身が収まる長さにする倍率（言語コード → 倍率。表に無い言語は英語の値）。
#: ゲームの訳の表で、15字以上の文の英語は日本語の約 2.0〜2.2 倍、上位1割で 2.75 倍。その間の 2.5 倍（80字で英語 200字）。
#: 前の版は表に無い言語を日本語の値（1）にしていた。
NOTE_SCALE = {"ja": 1, "en": 2.5}

#: 変換のプロンプト（日本語のまま）に、日本語でない世界でだけ足す決まり。
#: 特質の名前を訳さず写させる決まりは、ローダの出力の言語の指示（`llm.LANGUAGE_RULE`）が持つ（TECH.md §5.3）。
NOTE_LANGUAGE_RULE = "- note は{language}で書く。\n"


def note_chars(lang="ja"):
    """性質の文の上限。`NOTE_CHARS` を言語 `lang` の長さにしたもの（`NOTE_SCALE`）。"""
    scale = (t.pick(NOTE_SCALE, _lang=lang) if lang else None) or 1
    return NOTE_CHARS if scale == 1 else int(round(NOTE_CHARS * scale))

#: severity の扱い。
SEVERITY_MODES = ("guide", "fit", "off")


# ================================================================== 特質の読み方
def trait_fields(trait):
    """特質1つを `(名前, 説明, severity)` にする。名前が無ければ None。"""
    # 辞書でも属性でも読む。読めなかった番人は None（ローダの `frames.field`）
    name, description, severity = (frames.field(trait, key) for key in ("name", "description", "severity"))
    if not isinstance(name, str) or not name.strip():
        return None
    if not isinstance(description, str):
        description = ""
    # NaN・無限大は int() が投げるので読めない値として扱う（_int と同じ）
    if not frames.is_number(severity) or not math.isfinite(severity):
        severity = None
    else:
        severity = int(severity)
    return name.strip(), description.strip(), severity


def read_traits(value):
    """人物の `traits` を `[(名前, 説明, severity)]` にする。入れ物の形を決めつけない。"""
    items = value if isinstance(value, (list, tuple)) else (
        list(value.values()) if isinstance(value, dict) else [])
    found = []
    for item in items:
        fields = trait_fields(item)
        if fields is not None:
            found.append(fields)
    return found


def fingerprint(fields):
    """特質の印。名前・説明・severity のどれかが変われば変わる（変換し直す合図）。"""
    name, description, severity = fields
    raw = json.dumps([name, description, severity], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# ================================================================== 頼み文
def build_messages(player_name, profile, traits, severity_mode="guide", profile_chars=None, previous=None,
                   lang="ja"):
    """変換の頼み文。`traits` は `[(名前, 説明, severity)]`。

    `profile_chars` は主人公の経歴を切る字数。既定の None は切らない（経歴はプロンプトの材料。英語の経歴が
    400 字で欠けていた）。

    `previous` は `{名前: 前の控え}`。作成画面の「効果を再生成」で渡し、前と違う置き換えを頼む
    （同じ頼み文では同じ答えが返った。実機）。
    `lang` は世界の言語（省けば日本語）。プロンプトは日本語のまま、日本語でない世界では note の言語と字数を
    その言語にし、出力の言語の指示を足す（`llm.add_language_rule`）。
    """
    stat_lines = "\n".join("  - {}（{}）".format(key, STAT_LABELS[key]) for key in STATS)
    condition_lines = "\n".join("  - {}: {}".format(key, CONDITION_TEXT[key]) for key in CONDITIONS)
    trait_lines = []
    for name, description, severity in traits:
        line = "- 名前: {}\n  説明: {}".format(name, description or "（説明なし）")
        if severity_mode != "off" and severity is not None:
            line += "\n  severity: {}".format(severity)
        before = (previous or {}).get(name)
        if isinstance(before, dict):
            line += "\n  前の置き換え: {}（これとは違う組み合わせにする。説明に沿う範囲で、効果の種類か場面を変える）".format(
                summary(before, "ja") or "効果なし")
        trait_lines.append(line)
    profile = (profile or "").strip()
    if profile_chars is not None and len(profile) > profile_chars:
        profile = profile[:profile_chars] + "…"
    severity_rules = ""
    if severity_mode != "off":
        severity_rules = (
            "- severity は特質の強さの目安（-10〜+10）。正なら利点が代償より重く、負なら代償が利点より重い。\n"
            "  効果の重さの合計（利点を正、代償を負として足したもの）が severity の半分に近くなるようにする"
            "（severity 4 なら 2、-2 なら -1）。severity が正なら合計を正に、負なら合計を負にする。\n"
            "  利点と代償の両方を付けるときは、severity の向きの側を主にし、反対の側はそれより軽くする"
            "（打ち消し合って合計が 0 にならないようにする）。\n"
            "  重さ: 常に効く能力値の補正は量の絶対値。条件つきは量の絶対値に、依頼の最中は {quest:g}、"
            "戦闘中は {battle:g}、体力が半分以下は {low_hp:g}、ボス戦は {boss:g} を掛ける。"
            "値段は割合の絶対値を {per:g} で割る。"
            "戦闘の効果は percent を次の数で割る: {battle_units}（特効はさらに boss なら {boss_factor:g}、"
            "それ以外の target なら {other_factor:g} を掛ける）。"
            "戦闘の代償（{costs}）の重さは負に数える。\n"
        ).format(per=PERCENT_PER_WEIGHT, costs="・".join(BATTLE_COSTS),
                 battle_units="、".join("{} {:g}".format(key, unit) for key, (_m, unit) in BATTLE_EFFECTS.items()),
                 boss_factor=SLAYER_FACTOR["boss"], other_factor=SLAYER_FACTOR["higher"], **CONDITION_WEIGHT)
    if llm.language_rule(lang):
        severity_rules += NOTE_LANGUAGE_RULE.format(language=llm.language_name(lang))
    battle_lines = "\n".join("  - {}: {}（1〜{}）".format(key, BATTLE_TEXT[key], top)
                              for key, (top, _unit) in BATTLE_EFFECTS.items() if key not in BATTLE_COSTS)
    cost_lines = "\n".join("  - {}: {}（1〜{}）".format(key, BATTLE_TEXT[key], BATTLE_EFFECTS[key][0])
                            for key in BATTLE_COSTS)
    user = (
        CONVERTER_MARK + "\n"
        "ゲームのキャラクターの特質（文で書かれた性質）を、ゲームが数値で処理できる効果に置き換える。\n\n"
        "【キャラクター】\n- 名前: {name}\n- 経歴: {profile}\n\n"
        "【置き換える特質】\n{traits}\n\n"
        "【使える効果】\n"
        "1. ability（能力値の補正）\n"
        "  stat は次の6つのどれか:\n{stats}\n"
        "  amount は -{amax}〜+{amax} の整数（0 は使わない）。\n"
        "  condition は効く場面。次のどれか:\n{conditions}\n"
        "  能力値が効く場面: 筋力は物理攻撃の威力、知力は魔法攻撃の威力、器用は戦闘で動く順番、"
        "6つすべてが受けるダメージの軽さと依頼の出来事（罠・探索・交渉・説得など）の成否、"
        "魅力は会話や依頼の後に相手が抱く印象。\n"
        "  察知・知識・勘は判断か知力、身のこなしは器用、体の丈夫さは耐久、人あたりや交渉は魅力に置く。\n"
        "2. price（店での値段）\n"
        "  side は buy（店から買う値段）か sell（店に売る値段）。\n"
        "  percent は -{pmax}〜+{pmax} の整数。buy の負は安く買える、sell の正は高く売れる。\n"
        "3. battle（戦闘の効果。主人公の戦闘にだけ効く）\n"
        "  effect は次のどれか。percent は括弧の範囲の整数。\n"
        "  利点:\n{battle}\n"
        "  代償（percent は正の数で書く。大きいほど不利）:\n{costs}\n"
        "  戦闘の場面に結びついた性質（攻撃をかわす・倒れない・傷が癒える・急所を突く・状態異常に強い、"
        "傷を負いやすい・手が止まる・治療が効きにくい・無理の反動が来る など）は、能力値より battle の効果に置く。\n"
        "  battle の効果は、その場面が説明に書かれているときだけ付ける（敵を怯ませる話の無い特質に daunt を付けない、"
        "治療や回復の話の無い特質に unmend を付けない など）。重さを合わせるために、説明に無い代償を足さない。\n"
        "  戦闘の外の環境（瘴気・寒さ・毒の沼など）への強さは resist にせず、依頼の最中の耐久などにする。\n\n"
        "【決まり】\n"
        "- 説明に書かれていることだけを効果にする。書かれていない利点を足さない。\n"
        "- 「ただし」「その代わり」などの代償は、不利になる場面が説明に書かれているときだけ効果にする。"
        "能力値は負の量にして condition をその場面に合わせ、戦闘の場面なら battle の代償を使う。\n"
        "- 不利になる場面の書かれていない代償（見た目・噂・本人にも分からない・体の徴が広がる など）は"
        "数値にせず、note に書く。\n"
        "- 1つの特質に付ける効果は 0〜{per} 個。数値にならない性質しか無い特質は effects を空にする。\n"
        "- 同じ能力値を、重なって同時に効く条件（依頼の最中と戦闘中、戦闘中とボス戦 など）に分けて付けない。"
        "1つの条件にまとめる。\n"
        "- 効果にできない性質（特定の相手の態度、特定の属性への弱さなど）は、note に場面と結果を1文で書く"
        "（{note}字まで）。無ければ空にする。\n"
        "  note はキャラクターの性質だけを書く。置き換えの説明（「効果にしていない」など）や、説明に無い出来事は書かない。\n"
        "{severity}"
        "\n【出力】\n"
        "次の JSON だけを出力する。特質の名前はそのまま写す。\n"
        '{{"traits": [{{"name": "特質の名前", "effects": ['
        '{{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "always"}}, '
        '{{"kind": "price", "side": "buy", "percent": -5}}, '
        '{{"kind": "battle", "effect": "slayer", "percent": 20, "target": "boss"}}], "note": ""}}]}}'
    ).format(name=player_name or "（不明）", profile=profile or "（なし）",
             traits="\n".join(trait_lines), stats=stat_lines, conditions=condition_lines, battle=battle_lines,
             costs=cost_lines,
             amax=AMOUNT_MAX, pmax=PERCENT_MAX, per=EFFECTS_PER_TRAIT, note=note_chars(lang),
             severity=severity_rules)
    system = "あなたはTRPGのルールの設計者。文で書かれた性質を、ゲームの決まった効果の組み合わせに置き換える。"
    return llm.add_language_rule([{"role": "system", "content": system}, {"role": "user", "content": user}], lang)


# ================================================================== 返答の検算
def _int(value):
    """LLM が答えた量を四捨五入した整数にする。読めない・NaN・無限大は None。

    数への直しはローダの `frames.to_number`。`llm.whole` は切り捨てなので使わない（答えが変わる）。
    """
    if isinstance(value, str):
        value = value.strip().lstrip("+")
    number = frames.to_number(value)
    if number is None or not math.isfinite(number):
        return None
    return int(round(number))


def clean_effect(raw):
    """返答の効果1つを決まった形にする。使えなければ None。"""
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    if kind == "ability":
        stat = str(raw.get("stat") or "").strip().lower()
        amount = _int(raw.get("amount"))
        condition = str(raw.get("condition") or "always").strip().lower()
        condition = LEGACY_CONDITIONS.get(condition, condition)
        if stat not in STATS or not amount or condition not in CONDITIONS:
            return None
        amount = max(-AMOUNT_MAX, min(AMOUNT_MAX, amount))
        return {"kind": "ability", "stat": stat, "amount": amount, "condition": condition}
    if kind == "price":
        side = str(raw.get("side") or "").strip().lower()
        percent = _int(raw.get("percent"))
        if side not in PRICE_SIDES or not percent:
            return None
        percent = max(-PERCENT_MAX, min(PERCENT_MAX, percent))
        return {"kind": "price", "side": side, "percent": percent}
    if kind == "battle":
        effect = str(raw.get("effect") or "").strip().lower()
        percent = _int(raw.get("percent"))
        if effect not in BATTLE_EFFECTS or not percent or percent < 0:
            return None
        found = {"kind": "battle", "effect": effect, "percent": min(BATTLE_EFFECTS[effect][0], percent)}
        if effect == "slayer":
            target = str(raw.get("target") or "").strip().lower()
            if target not in SLAYER_FACTOR:
                return None
            found["target"] = target
        return found
    return None


def _field_limit(effect):
    """効果の量の欄と上限。"""
    if effect["kind"] == "ability":
        return "amount", AMOUNT_MAX
    if effect["kind"] == "battle":
        return "percent", BATTLE_EFFECTS[effect["effect"]][0]
    return "percent", PERCENT_MAX


def _merge(effects):
    """同じ能力値・同じ条件、同じ値段の側の効果を1つに足す（足した結果が 0 なら落とす）。"""
    merged = {}
    order = []
    for effect in effects:
        key = (effect["kind"], effect.get("stat"), effect.get("condition"), effect.get("side"),
               effect.get("effect"), effect.get("target"))
        if key not in merged:
            merged[key] = dict(effect)
            order.append(key)
            continue
        field, limit = _field_limit(effect)
        total = merged[key][field] + effect[field]
        merged[key][field] = max(-limit, min(limit, total))
    return [merged[key] for key in order
            if merged[key].get("amount" if key[0] == "ability" else "percent")]


def _one_per_stat(effects):
    """1つの特質の中で、同じ能力値の利点と代償をそれぞれ1つまでにする（量の大きい方を残す）。

    条件はどれも同時に立ちうる（依頼の中の戦闘、体力が減った戦闘）ので、`依頼中判断+3・戦闘中判断+2`
    は依頼の中の戦闘で +5 になっていた（見本の変換で 159件中 25件。頼み文で止めても 14件残った）。
    同じ量なら効く場面の広い方（重さの割合が大きい方）を残す。並びは元のまま。
    """
    best = {}
    for index, effect in enumerate(effects):
        if effect.get("kind") != "ability":
            continue
        key = (effect["stat"], effect["amount"] > 0)
        rank = (abs(effect["amount"]), CONDITION_WEIGHT.get(effect.get("condition"), 0))
        if key not in best or rank > best[key][0]:
            best[key] = (rank, index)
    keep = {index for _rank, index in best.values()}
    return [effect for index, effect in enumerate(effects)
            if effect.get("kind") != "ability" or index in keep]


def clean_note(value, lang="ja"):
    """性質の文を1行に畳み、上限（言語 `lang` の長さ。`note_chars`）を超えたら切って「…」を付ける（ローダの `frames.short`）。"""
    if not isinstance(value, str):
        return ""
    return frames.short(value, note_chars(lang), collapse=True)


def normalize(data, traits, lang="ja"):
    """返答を `{名前: {"effects": [...], "note": str}}` にする。読めなければ None。

    `traits` は頼んだ特質（`[(名前, 説明, severity)]`）。名前が合わない返答は捨てる。
    名前の揺れ（前後の空白・括弧書き）は、頼んだ名前が1つに決まるときだけ拾う。
    `lang` は頼んだときの世界の言語（性質の文の上限。省けば日本語）。
    """
    if not isinstance(data, dict):
        return None
    entries = data.get("traits")
    if not isinstance(entries, list):
        return None
    wanted = [name for name, _d, _s in traits]
    found = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        name = name.strip() if isinstance(name, str) else ""
        if name not in wanted:
            close = [w for w in wanted if name and (name in w or w in name)]
            if len(close) != 1:
                continue
            name = close[0]
        effects = [clean_effect(raw) for raw in (entry.get("effects") or [])
                   if isinstance(entry.get("effects"), list)]
        effects = _one_per_stat(_merge([effect for effect in effects if effect is not None]))[:EFFECTS_PER_TRAIT]
        found[name] = {"effects": effects, "note": clean_note(entry.get("note"), lang)}
    return found


# ================================================================== 重さ
def effect_weight(effect):
    """効果1つの重さ（利点は正、代償は負）。"""
    if effect.get("kind") == "ability":
        return effect["amount"] * CONDITION_WEIGHT.get(condition_of(effect), 1.0)
    if effect.get("kind") == "price":
        sign = -1 if effect.get("side") == "buy" else 1
        return sign * effect["percent"] / PERCENT_PER_WEIGHT
    if effect.get("kind") == "battle" and effect.get("effect") in BATTLE_EFFECTS:
        unit = BATTLE_EFFECTS[effect["effect"]][1]
        factor = SLAYER_FACTOR.get(effect.get("target"), 1.0) if effect["effect"] == "slayer" else 1.0
        sign = -1 if effect["effect"] in BATTLE_COSTS else 1
        return sign * effect["percent"] / unit * factor
    return 0.0


def weight(effects):
    """効果の重さの合計。severity と比べる値。"""
    return round(sum(effect_weight(effect) for effect in effects or ()), 2)


def target_weight(severity):
    """severity に見合う重さの合計（目安）。"""
    return round(severity * SEVERITY_SCALE, 2)


def fit_to_severity(effects, severity):
    """効果の重さを severity の目安（`target_weight`）に寄せる（severity の扱い「寄せる」）。

    重さと severity の向きが同じときだけ、量を同じ割合で縮める・伸ばす（各量の上限は守る）。
    向きが違う（利点だけの文に負の severity が付いた など）・重さが 0・severity が無いときは触らない。
    戻り値は `(効果, 寄せたか)`。
    """
    total = weight(effects)
    if severity is None or not severity or not total or (total > 0) != (severity > 0):
        return list(effects), False
    rate = target_weight(severity) / total
    if abs(rate - 1.0) < 0.15:
        return list(effects), False
    fitted = []
    for effect in effects:
        effect = dict(effect)
        field, limit = _field_limit(effect)
        value = int(round(effect[field] * rate))
        if value == 0:
            value = 1 if effect[field] > 0 else -1
        effect[field] = max(-limit, min(limit, value))
        fitted.append(effect)
    return fitted, True


# ================================================================== 効かせる
def ability_totals(records, active, cap):
    """効いている条件 `active` のもとでの能力値の補正の合計 `{能力値: 量}`。

    `records` は特質ごとの控え（`effects` を持つ辞書）の並び。`cap` は能力値ごとの上限（0 で無し）。
    """
    totals = {}
    for record in records:
        for effect in record.get("effects") or ():
            if effect.get("kind") != "ability" or condition_of(effect) not in active:
                continue
            totals[effect["stat"]] = totals.get(effect["stat"], 0) + effect["amount"]
    if cap:
        totals = {key: max(-cap, min(cap, value)) for key, value in totals.items()}
    return {key: value for key, value in totals.items() if value}


def price_percent(records, side, cap):
    """値段の割合の合計（％）。`cap` は上限（0 で無し）。"""
    total = 0
    for record in records:
        for effect in record.get("effects") or ():
            if effect.get("kind") == "price" and effect.get("side") == side:
                total += effect["percent"]
    if cap:
        total = max(-cap, min(cap, total))
    return total


def battle_totals(records):
    """戦闘の効果の合計（窓口 `battle_effects` へ答える形）。`{種類: %, "slayer": {相手: %}}`。"""
    totals = {}
    for record in records:
        for effect in record.get("effects") or ():
            if effect.get("kind") != "battle" or effect.get("effect") not in BATTLE_EFFECTS:
                continue
            if effect["effect"] == "slayer":
                table = totals.setdefault("slayer", {})
                table[effect["target"]] = table.get(effect["target"], 0) + effect["percent"]
            else:
                totals[effect["effect"]] = totals.get(effect["effect"], 0) + effect["percent"]
    return totals


def priced(price, percent):
    """`price` に `percent`％を掛けた額（1 より下げない）。"""
    return max(1, int(round(price * (1.0 + percent / 100.0))))


# ================================================================== 表示
def effect_text(effect, lang="ja"):
    """効果1つの表示の文。`lang` は `ja` か `en`。

    `ja` は表を引かず原文のまま（頼み文・記録も `ja` で読む）。ほかの言語は lang/<言語>.json で引く
    （今の言語ではなく渡した `lang` で引く。`t.lookup`）。
    """
    if effect.get("kind") == "ability":
        template = CONDITION_FORMATS.get(condition_of(effect), ABILITY_FORMAT)
        return frames.safe_format(t.lookup(template, lang), stat=t.lookup(STAT_LABELS[effect["stat"]], lang),
                                  amount="{:+d}".format(effect["amount"]))
    if effect.get("kind") == "price":
        return frames.safe_format(t.lookup(PRICE_FORMATS[effect["side"]], lang),
                                  percent="{:+d}".format(effect["percent"]))
    if effect.get("kind") == "battle" and effect.get("effect") in BATTLE_EFFECTS:
        lang = "ja" if lang == "ja" else "en"
        return "{} {}".format(battle_effects.LABELS[lang][effect["effect"]],
                              battle_effects.text_of(effect["effect"], effect["percent"], effect.get("target"), lang))
    return ""


def display_condition(effect):
    """説明の窓で灰色にする場面の名前（窓口の場面 `abilities.situations`）。"""
    if effect.get("kind") == "ability":
        return condition_of(effect)
    if effect.get("kind") == "battle":
        return "boss" if effect.get("effect") == "slayer" and effect.get("target") == "boss" else "battle"
    return "always"


def summary(record, lang="ja"):
    """特質1つの効果の短い文（人物欄に出す）。効果が無ければ空。"""
    texts = [effect_text(effect, lang) for effect in record.get("effects") or ()]
    return t.lookup(LIST_SEP, lang).join(text for text in texts if text)


def note_block(entries, lang="ja"):
    """LLM へ足す文。`entries` は `[(名前, 控え)]`。効果も性質の文も無ければ空。

    `lang` は足す先のプロンプトの言語（省けば日本語）。見出し・説明・効果の文をその言語で書く
    （lang/<言語>.json で引く。表に無い言語は英語の形）。
    """
    lang = lang or "ja"
    lines = []
    for name, record in entries:
        parts = []
        text = summary(record, lang)
        if text:
            parts.append(text)
        note = record.get("note")
        if note:
            parts.append(note)
        if parts:
            lines.append("- {}: {}".format(name, t(NOTE_SEP, _lang=lang).join(parts)))
    if not lines:
        return ""
    return "\n".join([t(NOTE_HEAD, _lang=lang), t(NOTE_GUIDE, _lang=lang)] + lines)


def add_note_block(p, fields, records):
    """プロンプト `p`（窓口 `prompts` の `Prompt`）の、主人公の特質が載った本文の後ろに効果の一覧を足す。足した字数を返す（足さなければ 0）。

    `fields` はいまの主人公の特質 `[(名前, 説明, severity)]`、`records()` は控え `[(名前, 控え)]` を返す関数
    （特質の載った本文が見つかったときだけ呼ぶ）。足す文は `p.lang` の形（`note_block`）。
    特質の名前と説明の頭12字を両方含む最初の本文の末尾の改行を削り、空行1つで続ける。
    もう足してある頼み・変換の頼み（`has_note`）には足さない。
    前の版の `llm.wrap_outgoing` の書き換えと同じ当て方（空でない本文だけを見る）。
    """
    filled = [index for index in range(len(p.messages)) if p.content(index)]
    if has_note("\n".join(p.content(index) for index in filled), p.lang):
        return 0
    found = None
    for index in filled:
        text = p.content(index)
        for name, description, _severity in fields:
            head = description.split("\n")[0][:12]
            if name in text and (not head or head in text):
                found = index
                break
        if found is not None:
            break
    if found is None:
        return 0
    block = note_block(records(), p.lang)
    if not block:
        return 0
    p.set(found, p.content(found).rstrip("\n") + "\n\n" + block)
    return len(block)


def has_note(text, lang=None):
    """`text` にこの MOD が足した文の見出しか、変換の頼みの目印が在るか。

    見出しは日本語の形・英語の形（表に無い言語の落とし先）・`lang`（省けば今のプロンプトの言語）の形を見る。
    """
    heads = {NOTE_HEAD, t(NOTE_HEAD, _lang=i18n.FALLBACK_LANG), t(NOTE_HEAD, _lang=lang or llm.prompt_language())}
    return CONVERTER_MARK in text or any(head in text for head in heads)


def display_row(name, record, lang="ja"):
    """人物欄（`121_`）が読む1行 `{"name", "text", "effects"}`。DOC.md の「記録の置き場」。

    `text` は効果をつないだ1文、`effects` は効果ごとの `{"text", "condition"}` の並び。
    説明の窓は1行ずつ出し、`condition` が窓口の場面（`abilities.situations`）に無ければ灰色にする。
    値段の効果の条件は `always`、戦闘の効果は `battle`（ボス戦の特効は `boss`）。
    """
    effects = []
    for effect in (record or {}).get("effects") or ():
        text = effect_text(effect, lang)
        if text:
            effects.append({"text": text, "condition": display_condition(effect)})
    return {"name": name, "text": summary(record or {}, lang), "effects": effects}
