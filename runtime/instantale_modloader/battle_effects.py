# -*- coding: utf-8 -*-
"""戦闘の効果（会心・吸収・軽減・不屈など）の窓口。TECH.md §3.3.28。

装備の効果（`411_equipment_bonuses`）や主人公の特質（`346_player_trait_effects`）のように、
戦闘の一撃に効く効果を持つ MOD が「この人物の効果」を答え、ローダが戦闘の中で効かせる。
効かせる処理はここに1つだけあるので、答える MOD どうしは互いを入れていなくても働く
（処理の共有のために MOD を依存させない）。

    置く側   battle_effects.declare(owner, fn, on_kill=None)
             # fn(app, holder) -> {"critical": 15, "slayer": {"boss": 30}, …} | None
             # on_kill(app, actor, defender) -> [本文に出す行]（倒したときに呼ぶ。無くてよい）
    読む側   battle_effects.effects_for(app, holder)   # 全員の答えを足した辞書

答えの鍵は `KINDS`、値は % の数（特効だけは `{相手: %}`）。数でない値は無視する。
持ち主ごとの答えは足し、確率と割合は `CAPS` で止める。同じ持ち主の中の足し方（全部足す・最大の1品）は答える側が決める。

## 効かせ方

1手（`handle_battle_situation`）の中で、手番の者の効果を読み、ゲームの計算の入口と出口に足す。
攻める側の効果は味方（主人公と仲間）の手だけで、敵の効果は聞かない。

    会心   `calculate_battle_effect` の前に、敵に当たる裁きを1段上げる
    貫通   `get_instant_damage(素点, 防御)` に渡る敵の防御を減らす
    特効・呪い・成長・連携   `get_instant_damage` の戻り（その一撃のダメージ）に上乗せする（足してから1回掛ける）
    処刑   上乗せの後、敵の残りが割合以下なら敵の体力ぶんに引き上げる
    吸収   敵に当てるたびに、その手で与えたダメージ（敵の残りの体力まで）の割合を戻す
    呪い   当てた手で1回、自分の最大体力の割合を失う（体力 1 で止まる）
    成長   倒すたびに `on_kill` を呼ぶ（数えるのは答えた MOD）
    毒刃   命中した敵の `status` にゲームと同じ形で書き、毎手の減算の前に体力を削る
    怯み   命中した敵の `status` に書き、その敵の一撃を弱める
    隙     手の最初の一撃でこの確率を引き、当たればその手の敵への一撃をすべて 0 にする（代償）

受ける側の効果は、敵の手で味方が受ける一撃に効く。

    軽業   一撃を無効にする
    軽減・重装・呪縛・火事場   受けるダメージを減らす。足さずに順に掛ける（足すと種類が違うだけで 100% に届く）
    脆さ   軽減の後のダメージに上乗せする（代償）
    守護   仲間への一撃を、別の者がこの確率で肩代わりする（その者の効果で受け、倒れるなら肩代わりしない）
    不屈   倒れる一撃を体力 1 で耐える（戦闘に1回）
    棘     受けたダメージの割合を、その敵に返す（敵は体力 1 で止まる。手番の中で敵を消さない）
    再生   毎手の減算の前に、最大体力の割合を戻す
    耐性   敵の手で新しく付いた状態異常を外す。良い効果（`boons`）は外さない。付く所は2つあり、どちらの直後にも引く
           `convert_llm_output_to_instruction_dict` … `319_` が能力の低下を書く。手が始まる前で、
                                                      ここで外せば同じ手のダメージに倍率が掛からない
           `resolve_battle_effect`                  … ゲームが審判の状態異常を書く

回復と戦闘の終わりに効く効果。

    回復促進・回復阻害   受ける回復を増やす・減らす（差し引きで1つの割合）。
                             ゲームの回復は `resolve_battle_effect` の前後の体力の増えから、窓口の吸収・再生は戻す量で直す
    反動   `check_battle_end` が戦闘の終わりを返したとき、最大体力の割合を失う（体力 1 で止まる。戦闘に1回）

重装の器用の低下、呪縛の与えるダメージの低下（ここで引く）、威光の買値は、品の効果の代償・付録。
器用と買値は答えた MOD が能力値と値段の窓口に置く。
代償の種類（`COST_KINDS`）も値は正の %。大きいほど不利になる。

ダメージの経路は GAME.md §2.10.2。敵の防御は `get_npc_defense` で聞かれた直後に
`get_instant_damage` へ渡るので、直前に聞かれた敵を受け側とする（`319_` と同じ見分け方）。
味方の受け側は、防御の値で分からないとき（主人公は防具の値で来る）、
`calculate_battle_effect` の戻り（対象 → 素点）を素点で照らす。これも `319_` と同じ。
`319_` は `get_instant_damage` の戻りを自分の式に差し替える。この窓口はローダが MOD の層より後
（能力値の窓口の内側）に当てるので、差し替えた後のダメージに足す。

体力を動かす効果は、1手の報告（`308_`）より先に動かし、`ui.note_damage` で出どころを控える。行は 308 が出す。
行のログは `out/battle_effects.log`。

切った MOD の答えは、`boot()` が外す（`durations.forget` の片付け）。置き場は `sys` の属性で、注入し直しをまたいで残る。
"""
import random
import sys
import threading

from . import _kinds, abilities, durations, frames, i18n, log, log_exc, state, ui

#: 画面の文の訳（ローダの表 `lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

# ---------------------------------------------------------------------------
# 種類と決まり
# ---------------------------------------------------------------------------
#: 攻める側の効果（手番の者の効果）。
WEAPON_KINDS = ("slayer", "critical", "lifesteal", "pierce", "venom", "daunt",
                "curse", "growth", "execute", "teamwork")
#: 受ける側の効果（`presence` は値段の効果で、戦闘では使わない）。
ARMOR_KINDS = ("endure", "thorns", "regen", "heavy", "guardian",
               "resist", "evade", "desperate", "binding", "presence")
#: 品に付かない種類（特質など）。`reduce` は代償の無い軽減、`mend` は受ける回復の上乗せ。
#: `COST_KINDS` は不利な効果（値は正の %）。
COST_KINDS = ("fragile", "falter", "unmend", "backlash")
EXTRA_KINDS = ("reduce", "mend") + COST_KINDS
KINDS = WEAPON_KINDS + ARMOR_KINDS + EXTRA_KINDS

#: 特効の相手。どれも戦闘の画面で見分けられるもの（敵の段と型は Character に残らない）。
#:   boss      … ボス戦（`in_boss_battle`）
#:   higher    … 自分よりレベルが上の敵
#:   wounded   … 体力が半分以下の敵
#:   unhurt    … 体力が満タンの敵
SLAYER_TARGETS = ("boss", "higher", "wounded", "unhurt")

#: 効果の名前の原文。画面に出す所で `t()` で引く（訳はローダの表）。
_LABEL_TEXTS = {
    "slayer": i18n.mark("特効"), "critical": i18n.mark("会心"), "lifesteal": i18n.mark("吸収"),
    "pierce": i18n.mark("貫通"), "venom": i18n.mark("毒"), "daunt": i18n.mark("怯み"),
    "curse": i18n.mark("呪い"), "growth": i18n.mark("成長"), "execute": i18n.mark("処刑"),
    "teamwork": i18n.mark("連携"), "endure": i18n.mark("不屈"), "thorns": i18n.mark("棘"),
    "regen": i18n.mark("再生"), "heavy": i18n.mark("重装"), "guardian": i18n.mark("守護"),
    "resist": i18n.mark("耐性"), "evade": i18n.mark("軽業"), "desperate": i18n.mark("火事場"),
    "binding": i18n.mark("呪縛"), "presence": i18n.mark("威光"), "reduce": i18n.mark("軽減"),
    "mend": i18n.mark("回復促進"), "fragile": i18n.mark("脆さ"), "falter": i18n.mark("隙"),
    "unmend": i18n.mark("回復阻害"), "backlash": i18n.mark("反動"),
}

#: 特効の相手の原文。
_TARGET_TEXTS = {"boss": i18n.mark("ボス戦"), "higher": i18n.mark("格上"),
                 "wounded": i18n.mark("手負い"), "unhurt": i18n.mark("無傷")}

#: 命中時に付く効果の値の前置きの原文。
_ON_HIT_TEXT = i18n.mark("命中時 ")


def _by_lang(texts):
    """`{"ja": 原文, "en": 訳}` の形の写し（ほかから読まれる `LABELS` などの形を保つ）。en はローダの表から引く。"""
    if isinstance(texts, dict):
        return {"ja": dict(texts),
                "en": {key: t.lookup(text, i18n.FALLBACK_LANG) for key, text in texts.items()}}
    return {"ja": texts, "en": t.lookup(texts, i18n.FALLBACK_LANG)}


#: 言語ごとの効果の名前（`LABELS[lang][kind]`。`346_` が読む）。
#: 中では `_LABEL_TEXTS` を `t()` で引く。ここは ja と en だけを持つ形のまま残してある。
LABELS = _by_lang(_LABEL_TEXTS)

#: 言語ごとの特効の相手の呼び名（`LABELS` と同じ形）。
TARGET_LABELS = _by_lang(_TARGET_TEXTS)

#: 命中時に付く効果の値の前置き（`LABELS` と同じ形）。
ON_HIT = _by_lang(_ON_HIT_TEXT)

#: 効果の値の表記の原文（`text_of`。種類ごと。特効・毒刃・怯みと知らない種類は `text_of` の中で組む）。
_VALUE_TEXTS = {
    "curse": i18n.mark("+{amount}%・当てると体力 -{cost}%"),
    "growth": i18n.mark("+{amount}% / {step}体（討伐 0）"),
    "execute": i18n.mark("残り体力 {amount}% 以下"),
    "teamwork": i18n.mark("味方の後 +{amount}%"),
    "endure": i18n.mark("{amount}% 戦闘に1回"),
    "thorns": i18n.mark("受けたダメージの {amount}%"),
    "regen": i18n.mark("毎ターン 最大体力の {amount}%"),
    "heavy": i18n.mark("受けるダメージ -{amount}%・器用 -{dex}"),
    "guardian": i18n.mark("仲間をかばう {amount}%"),
    "resist": i18n.mark("状態異常を防ぐ {amount}%"),
    "evade": i18n.mark("一撃をかわす {amount}%"),
    "desperate": i18n.mark("受けるダメージ -{amount}%（体力 {at}% 以下）"),
    "binding": i18n.mark("受けるダメージ -{amount}%・与えるダメージ -{cost}%"),
    "presence": i18n.mark("店の買値 -{amount}%"),
    "reduce": i18n.mark("受けるダメージ -{amount}%"),
    "mend": i18n.mark("受ける回復 +{amount}%"),
    "fragile": i18n.mark("受けるダメージ +{amount}%"),
    "falter": i18n.mark("攻撃が空を切る {amount}%"),
    "unmend": i18n.mark("受ける回復 -{amount}%"),
    "backlash": i18n.mark("戦闘の後 最大体力の {amount}% を失う"),
}

#: 1手の終わりと戦闘の終わりに本文の欄へ足す行。
SLAYER_NOTE = i18n.mark("（特効: {targets}）")
LIST_SEP = i18n.mark("・")
TEAMWORK_NOTE = i18n.mark("（連携）")
CRITICAL_NOTE = i18n.mark("（{name}の会心の一撃）")
FALTER_NOTE = i18n.mark("（{name}の攻撃は空を切った）")
EXECUTE_NOTE = i18n.mark("（{name}を処刑した）")
EVADE_NOTE = i18n.mark("（{name}は身軽にかわした）")
GUARD_NOTE = i18n.mark("（{guard}が{name}をかばった）")
ENDURE_NOTE = i18n.mark("（{name}は不屈で踏みとどまった）")
MEND_NOTE = i18n.mark("（{name}への回復が促進され、{amount} 増えた）")
UNMEND_NOTE = i18n.mark("（{name}への回復が阻害され、{amount} 減った）")
RESIST_NOTE = i18n.mark("（{name}は{status}を防いだ）")
BACKLASH_NOTE = i18n.mark("（{name}は反動で体力を {amount} 失った）")

#: 足した後の上限（%）。確率と割合は 100 を超えても意味が無い。軽減は 90 で止める（全部を消さない）。
#: 代償は、隙と反動を 50 で止める（毎手空振り・1戦で体力が尽きる形にしない）。回復阻害は 90（回復を全部は消さない）。
CAPS = {"critical": 100, "lifesteal": 100, "pierce": 100, "venom": 100, "daunt": 100,
        "execute": 100, "endure": 100, "thorns": 100, "regen": 100, "heavy": 100, "guardian": 100,
        "resist": 100, "evade": 100, "desperate": 100, "binding": 100, "presence": 100, "reduce": 90,
        "mend": 100, "fragile": 100, "falter": 50, "unmend": 90, "backlash": 50}

#: 毒: 毎ターン最大体力のこの割合（%）を削る。この手数だけ続く。毒では倒れない（体力 1 で止まる）。
VENOM_RATE = 4
VENOM_TURNS = 3
#: 怯み: 怯んだ敵の一撃をこの割合（%）だけ弱める。この手数だけ続く。
DAUNT_CUT = 30
DAUNT_TURNS = 2
#: 呪い: 当てた手で、自分の最大体力のこの割合（%）を失う。呪いでは倒れない（体力 1 で止まる）。
CURSE_COST = 3
#: 成長: この数を倒すごとに伸びる。上乗せはこの % で止める。
GROWTH_STEP = 10
GROWTH_CAP = 100
#: 重装: 下がる器用（答えた MOD が能力値の窓口に置く）。
HEAVY_DEX = 4
#: 火事場: 体力がこの割合（%）以下の間に効く。
DESPERATE_AT = 30
#: 呪縛: 与えるダメージがこの割合（%）下がる。
BINDING_COST = 20

#: 状態異常の名前と説明（ゲームの `Character.status` に同じ形で書く）。
#: 名前は入れ物の鍵で、書いた後の照合（`_marked`）にも使うデータなので、ローダの表には移さず言語ごとの辞書のまま持つ。
STATUS_NAMES = {"ja": {"venom": "毒刃", "daunt": "怯み"},
                "en": {"venom": "Venom", "daunt": "Daunted"}}
STATUS_TEXTS = {
    "ja": {"venom": "毎ターン最大体力の{}%のダメージ".format(VENOM_RATE),
           "daunt": "与えるダメージが{}%下がる".format(DAUNT_CUT)},
    "en": {"venom": "Loses {}% of max HP each turn".format(VENOM_RATE),
           "daunt": "Deals {}% less damage".format(DAUNT_CUT)},
}

#: 審判の裁き（GAME.md §2.10.4）。会心はこの並びで1段上げる。
POWERS = ("weak", "normal", "strong", "very_strong", "extreme")

#: 窓口専用の乱数（ゲームの乱数の並びを動かさない）。
RNG = random.Random()

#: 1手の帳簿の名前（ゲームの値）。
ALLY_SIDE = "味方陣営"
ENEMY_SIDE = "敵側"

#: 毒刃・怯みの帳簿の上限（戦闘の始めに空にする。取りこぼしても溜めない）。
MARK_LIMIT = 200

#: 行のログの名前。
LOG_BASENAME = "battle_effects.log"

_REGISTRY_ATTR = "_instantale_battle_effects"


def _num(value):
    """数ならその値、そうでなければ None（`abilities._number` と同じ答え）。

    `frames.to_number` にしないのは、文字列の数（`"3"`）を数にしないため。
    効果の値も人物の体力も、型の崩れた値は数えない（写しのときの答えのまま）。
    """
    return value if frames.is_number(value) else None


def language():
    """ゲームの表示言語（`ui.language` と同じ答え。en 以外は ja）。

    v1.23.0 で配った名前なので働きは前のまま残し、v2.0.0 で外す（TECH.md §3.9「次の API（v2.0.0）で外すもの」）。
    MOD のファイルから呼ばれたら、MOD ごとに1回 `modloader.log` へ移行を促す WARN を書く（1.24.0）。
    """
    ui._warn_old_language("battle_effects.language")
    return ui._rounded_language()


def _write_language():
    """キャラクターに書く状態異常の名前の言語。世界の言語が日本語なら `"ja"`、ほかは `"en"`（TECH.md §5.17「言語の文脈」）。

    前は `language`（`ui.language`。en 以外を ja に丸める）で、繁体字・ru の世界にも日本語の名前を書いていた。
    `language` は v1.23.0 で配った名前なので、そのまま残した。
    """
    return "ja" if i18n.context().world == "ja" else "en"


def text_of(kind, amount, target, lang):
    """効果の値の表記。`ボス戦 +30%`・`15%`・`命中時 30%`。名前（`LABELS`）は含まない。

    `lang` は `ja` か `en`（ほかは `ja` として扱う）。en の文はローダの表から引く。
    """
    lang = lang if lang in LABELS else "ja"
    if kind == "slayer":
        return "{} +{}%".format(TARGET_LABELS[lang].get(target, target), amount)
    if kind in ("venom", "daunt"):
        return "{}{}%".format(ON_HIT[lang], amount)
    template = _VALUE_TEXTS.get(kind)
    if template is None:
        return "{}%".format(amount)
    extra = {"curse": {"cost": CURSE_COST}, "growth": {"step": GROWTH_STEP}, "heavy": {"dex": HEAVY_DEX},
             "desperate": {"at": DESPERATE_AT}, "binding": {"cost": BINDING_COST}}.get(kind, {})
    return frames.safe_format(t.lookup(template, lang), amount=amount, **extra)


def label_text(kind):
    """効果の名前を今の言語で（`i18n.locale()`。表に無い言語は英語）。知らない種類はそのまま返す。"""
    text = _LABEL_TEXTS.get(kind)
    return t(text) if text else kind


def value_text(kind, amount, target=None):
    """効果の値の表記を今の言語で（`text_of` の言語を `i18n.locale()` から決める。日本語以外は英語）。"""
    return text_of(kind, amount, target, "ja" if i18n.locale() == "ja" else "en")


# ---------------------------------------------------------------------------
# 状態異常の良し悪し
# ---------------------------------------------------------------------------
# 状態異常の入れ物（`Character.status`）には、スキルの強化や防御の構えのような良い効果も同じ形で入る。
# 入った後の1件は `{status_name, description, duration}` だけで、効果は残らない。
# そこで付く時に効果を見て、良いものの名前だけを人物ごとに控える。
# 良いのは、毎ターンの回復があってダメージの無いものと、書いた MOD が良いと言ったもの（`mark_boon`）。
# 控えの無いものは悪い側に数える（名前や説明の言葉からは決めない）。
# 状態異常はセーブに残らないので、控えもプロセスの中だけに置く。
# 控えの形は `{人物の鍵: {名前: 書いた MOD が良いと言ったか}}`（偽は審判の返答の毎ターンの回復）。
_BOONS_ATTR = "_instantale_battle_good_statuses"


def _held_boons(app, holder):
    """`holder` の控え。いま付いていない名前はここで落とす。人物か状態異常が読めなければ None。

    消えた後に同じ名前が別の効果で付いたときに、前の答えを使わないため。
    読むたびのほかに、期限の減算の後と戦闘の始まりにも通す。
    """
    who, current = abilities.holder_key(app, holder), _statuses_of(holder)
    if who is None or current is None:
        return None
    held = state.process_store(_BOONS_ATTR, {}).setdefault(who, {})
    for name in [name for name in held if name not in current]:
        held.pop(name, None)
    return held


def mark_boon(app, holder, name, good=True):
    """`holder` に付けた状態異常 `name` の良し悪しを控える。`Character.status` に書いた後に呼ぶ。"""
    return _record_boon(app, holder, name, good, True)


def _record_boon(app, holder, name, good, by_mod):
    held = _held_boons(app, holder)
    if held is None:
        return False
    if good:
        held[str(name)] = by_mod
    else:
        held.pop(str(name), None)
    return True


def boons(app, holder):
    """`holder` にいま付いている状態異常のうち、良い効果の名前（`Character.status` の鍵）の集合。"""
    return set(_held_boons(app, holder) or ())


def used_effects(skills, skill, response):
    """審判の返答で使われた、スキルの表の効果 `[(効果, [対象の名前])]`。

    `skills` は手番の者の `Character.skills`。`skill_effects` の `effect_id`（1 始まり）で効果を引く。
    スキルの名前は敵と仲間の返答にだけあり、主人公の返答には無い。
    そこで返答に無ければ、`convert_llm_output_to_instruction_dict` の引数の `skill`（名前か表の1件）で引く。
    """
    used = frames.field(response, "skill") or skill
    effects = frames.field(used, "effects") if not isinstance(used, str) else None
    if not isinstance(effects, list):
        name = used if isinstance(used, str) else frames.field(used, "name")
        effects = frames.field(skills.get(name), "effects") if isinstance(skills, dict) else None
    found = []
    entries = frames.field(response, "skill_effects")
    for entry in entries if isinstance(effects, list) and isinstance(entries, (list, tuple)) else ():
        try:
            index = int(frames.field(entry, "effect_id"))
        except (TypeError, ValueError):
            continue
        if 0 < index <= len(effects) and isinstance(effects[index - 1], dict):
            targets = frames.field(entry, "targets") or []
            found.append((effects[index - 1], [str(name) for name in
                                               ([targets] if isinstance(targets, str) else targets)]))
    return found


def reply_statuses(actor, skill, response):
    """審判の返答が付ける状態異常 `{名前: ({毎ターンの効果の種類}, {対象の名前})}`。

    審判が足した `additional_effects` と、使ったスキルの効果（`used_effects`）の `text_status` を見る。
    同じ名前が2つあれば、種類と対象を合わせる。
    """
    added = frames.field(response, "additional_effects")
    effects = [(effect, frames.field(effect, "target") or ())
               for effect in (added if isinstance(added, (list, tuple)) else ())]
    found = {}
    for effect, targets in effects + used_effects(frames.attr(actor, "skills", None), skill, response):
        name = frames.field(effect, "status_name")
        if frames.field(effect, "type") != "text_status" or not name:
            continue
        kinds = {frames.field(tick, "type") for tick in frames.field(effect, "effects_per_turn") or ()}
        targets = [targets] if isinstance(targets, str) else targets
        before = found.get(str(name), (set(), set()))
        found[str(name)] = (before[0] | kinds, before[1] | {str(target) for target in targets})
    return found


# ---------------------------------------------------------------------------
# 戦闘の数（ゲームに触らない）
# ---------------------------------------------------------------------------
def growth_percent(rate, kills):
    """成長の上乗せ（%）。"""
    return min(GROWTH_CAP, rate * (kills // GROWTH_STEP))


def slayer_bonus(table, boss_fight, actor_level, enemy_level, enemy_hp, enemy_max_hp):
    """特効の上乗せ（%）と当てはまった相手の並び。当てはまる相手が複数なら足す。"""
    if not table:
        return 0, []
    hits = []
    if boss_fight:
        hits.append("boss")
    if _num(actor_level) is not None and _num(enemy_level) is not None \
            and enemy_level > actor_level:
        hits.append("higher")
    if _num(enemy_hp) is not None and _num(enemy_max_hp) and enemy_max_hp > 0:
        if enemy_hp * 2 <= enemy_max_hp:
            hits.append("wounded")
        elif enemy_hp >= enemy_max_hp:
            hits.append("unhurt")
    matched = [target for target in hits if table.get(target)]
    return sum(table[target] for target in matched), matched


def raise_power(power):
    """裁きを1段上げる。extreme・知らない語はそのまま（上げられないので None）。"""
    if power not in POWERS or power == POWERS[-1]:
        return None
    return POWERS[POWERS.index(power) + 1]


def pierced(defense, percent):
    """貫通の後の防御。"""
    if _num(defense) is None or not percent:
        return defense
    return defense * max(0.0, 1.0 - percent / 100.0)


def scaled(damage, percent):
    """ダメージに上乗せ（負の % なら引く）。整数のダメージは整数に戻す。0 は 0 のまま。

    小数のダメージは3桁で丸める（掛け算の誤差 489.99999… が体力と画面へ漏れないように）。
    """
    if _num(damage) is None or not damage or not percent:
        return damage
    value = damage * (1.0 + percent / 100.0)
    return max(1, int(round(value))) if isinstance(damage, int) else max(1.0, round(value, 3))


def drained(dealt, percent):
    """吸収で戻す体力。"""
    if _num(dealt) is None or dealt <= 0 or not percent:
        return 0
    return int(round(dealt * percent / 100.0))


def share_of_max(max_hp, percent):
    """最大体力の割合（少なくとも 1）。毒・呪い・再生の量。"""
    if _num(max_hp) is None or max_hp <= 0 or not percent:
        return 0
    return max(1, int(round(max_hp * percent / 100.0)))


def venom_tick(max_hp):
    """毒の1手ぶんのダメージ。"""
    return share_of_max(max_hp, VENOM_RATE)


def after_cuts(damage, cuts):
    """軽減の割合（%）の並びを順に掛けた後のダメージ。足さないので、種類が違っても 0 にはならない。"""
    factor = 1.0
    for cut in cuts:
        if cut:
            factor *= max(0.0, 1.0 - cut / 100.0)
    return scaled(damage, (factor - 1.0) * 100.0) if factor < 1.0 else damage


def is_desperate(hp, max_hp):
    """火事場が効く体力か。"""
    return _num(hp) is not None and _num(max_hp) is not None and max_hp > 0 \
        and 0 < hp and hp * 100 <= max_hp * DESPERATE_AT


def should_execute(hp, dealt, max_hp, percent):
    """当てた後の敵の体力が割合以下で、まだ倒れていないか。"""
    if not percent or _num(hp) is None or _num(dealt) is None or _num(max_hp) is None or max_hp <= 0:
        return False
    left = hp - dealt
    return 0 < left and left * 100 <= max_hp * percent


def heal_rate(found):
    """受ける回復の増減（%）。回復促進から回復阻害を引いたもの。"""
    found = found or {}
    return (_num(found.get("mend")) or 0) - (_num(found.get("unmend")) or 0)


def healed(amount, rate):
    """回復の量 `amount` に増減 `rate`（%）を掛けた量（0 より下げない。整数に丸める）。"""
    if _num(amount) is None or amount <= 0 or not rate:
        return amount
    return max(0, int(round(amount * (1.0 + rate / 100.0))))


# ---------------------------------------------------------------------------
# 置く側
# ---------------------------------------------------------------------------
#: `{持ち主: {"fn", "on_kill"}}`（置いた順）の登録簿（`_kinds`。`abilities` と同じ形）。
#: 倒した時の行（`on_kill`）はこの順に並ぶ。
_owners = _kinds.OwnerRegistry(_REGISTRY_ATTR, "battle_effects")
_registry = _owners.table


def declare(owner, fn, on_kill=None, write=None):
    """人物の戦闘の効果を答える関数を置く。持ち主ごとに1つで、置き直すと差し替わる。

    `fn(app, holder)` は `{種類: %}`（特効は `{"slayer": {相手: %}}`）か、効果が無ければ None を返す。
    戦闘の計算の中から毎回呼ばれるので、重い処理を置かない。
    `on_kill(app, actor, defender)` は、`actor` の手で敵を倒したときに呼ぶ（成長の討伐数など）。
    本文に出す行の並びを返してよい。
    """
    if not callable(fn):
        raise TypeError("declare() needs a callable, got {!r}".format(type(fn)))
    if on_kill is not None and not callable(on_kill):
        raise TypeError("on_kill must be callable, got {!r}".format(type(on_kill)))
    _owners.put(owner, {"fn": fn, "on_kill": on_kill})
    if write:
        write("battle effects: {!r} answers the battle effects".format(owner))


def forget(owner, write=None):
    """その持ち主の `declare` を外す。外した種類を返す（`durations.forget` の片付け）。"""
    gone = _owners.drop(owner)
    if gone and write:
        write("battle effects: {!r} no longer answers the battle effects".format(owner))
    return gone


# 片付けの入口は `durations.forget` の1本に保つ（`combat` / `abilities` と同じ）。
durations.on_forget(forget)


def owners():
    return _owners.owners()


_failed = set()


def _answer(owner, entry, app, holder):
    try:
        found = entry["fn"](app, holder)
    except Exception:
        if owner not in _failed:
            _failed.add(owner)
            log_exc("battle effects: the answer of {!r} failed (logged once)".format(owner))
        return None
    return found if isinstance(found, dict) else None


def merge(answers):
    """答えの並びを足して1つの辞書にする（特効は相手ごとに足す）。確率と割合は `CAPS` で止める。"""
    total = {}
    for found in answers:
        for kind, value in (found or {}).items():
            if kind == "slayer" and isinstance(value, dict):
                table = total.setdefault("slayer", {})
                for target, percent in value.items():
                    if target in SLAYER_TARGETS and _num(percent) and percent > 0:
                        table[target] = table.get(target, 0) + percent
                continue
            if kind in KINDS and kind != "slayer" and _num(value) and value > 0:
                total[kind] = total.get(kind, 0) + value
    for kind, cap in CAPS.items():
        if kind in total:
            total[kind] = min(total[kind], cap)
    if not total.get("slayer"):
        total.pop("slayer", None)
    return total


def effects_for(app, holder):
    """`holder` の戦闘の効果（全員の答えを足したもの）。誰も答えなければ空。"""
    if holder is None:
        return {}
    return merge([_answer(owner, entry, app, holder) for owner, entry in list(_registry().items())])


def _on_kill(app, actor, defender):
    lines = []
    for owner, entry in list(_registry().items()):
        hook = entry.get("on_kill")
        if hook is None:
            continue
        try:
            found = hook(app, actor, defender)
        except Exception:
            log_exc("battle effects: on_kill of {!r} failed".format(owner))
            continue
        if isinstance(found, (list, tuple)):
            lines.extend(str(line) for line in found if line)
    return lines


# ---------------------------------------------------------------------------
# 効かせる（ローダが1つの世代に1回 `install` する）
# ---------------------------------------------------------------------------
#: `own_gains` … `resolve_battle_effect` の間に窓口が戻した体力（`{id: 量}`。ゲームの回復と分ける）
#: `backlashed` … この戦闘で反動を払ったか（次の戦闘の最初の手で戻す）
#: `early` … 手が始まる前に防いだ状態異常の行（`(手番の敵, [行])`。その敵の手が始まったら本文の行に入れる）
#: `reply` … 今の手の返答が付ける状態異常（`reply_statuses`。`resolve_battle_effect` で良し悪しを控えて空にする）
_state = {"action": None, "last_defense": None, "marks": {}, "last_hit": None, "endured": set(),
          "write": None, "own_gains": None, "backlashed": False, "early": None, "reply": {}}


def _write(text):
    writer = _state.get("write")
    try:
        (writer or log)(text)
    except Exception:
        pass


def _dry_run():
    """計測 MOD の試し打ちの最中か（GAME.md §2.10.4 の印）。"""
    return getattr(sys, "_instantale_probe_dry_run_thread", None) == threading.get_ident()


def _say(app, text):
    try:
        app.add_text(text)
    except Exception:
        log_exc("battle effects: add_text failed")


def _enemies_of(app):
    found = frames.attr(app, "current_enemy_dict", None)
    return found if isinstance(found, dict) else {}


def _is_enemy(app, holder):
    return any(found is holder for found in _enemies_of(app).values())


def _enemy_names(app):
    names = set()
    for key, holder in _enemies_of(app).items():
        names.add(str(key))
        name = frames.attr(holder, "name", None)
        if name:
            names.add(str(name))
    return names


def _actor_of(app, character_key, character_side):
    """1手の主。敵は `current_enemy_dict` の鍵、味方は表示名で引く（`319_` と同じ）。"""
    if character_side == ENEMY_SIDE:
        return _enemies_of(app).get(character_key)
    player = frames.attr(app, "player", None)
    if player is not None and str(frames.attr(player, "name", "")) == str(character_key):
        return player
    for member_id in ui.party_member_ids(app):
        member = ui.character_of(app, member_id)
        if member is not None and str(frames.attr(member, "name", "")) == str(character_key):
            return member
    return None


def _allies_of(app):
    """戦闘に出ている味方（逃げて一覧から外れた主人公は入らない）。"""
    found = []
    player = frames.attr(app, "player", None)
    party = frames.attr(app, "party", None)
    if player is not None and (not isinstance(party, dict) or "player" in party):
        found.append(player)
    for member_id in ui.party_member_ids(app):
        member = ui.character_of(app, member_id)
        if member is not None:
            found.append(member)
    return found


def _name_of(holder, fallback="?"):
    name = frames.attr(holder, "name", None)
    return str(name) if name else str(fallback)


def _shown_name(holder, fallback="?"):
    """画面とログに出す名前。同じ名前の敵が並ぶと、ゲームの敵の欄と本文は連番付きの鍵（`<名前>2`）で呼ぶ。

    `308_` の `enemy_label` と同じ決まり。`ui.note_damage` の控えは、308 がこの名前で引く。
    """
    name = _name_of(holder, fallback)
    for key, found in _enemies_of(ui.find_app()).items():
        if found is holder:
            key = str(key).strip()
            return key if key.startswith(name) else name
    return name


def _field(holder, name):
    """`battle_action` とその中身は dict（変換後の形。GAME.md §2.10.2）。属性でも読む。"""
    return holder.get(name) if isinstance(holder, dict) else frames.attr(holder, name, None)


def _hp_of(holder):
    return _num(frames.attr(holder, "current_hp", None)), _num(frames.attr(holder, "max_hp", None))


def _label(kind):
    return t(_LABEL_TEXTS[kind])


def _lose_hp(holder, amount, kind):
    """`kind` の出どころで体力を減らす。体力 1 で止まり、これでは倒れない。減らした量を返す。"""
    hp = _num(frames.attr(holder, "current_hp", None))
    if hp is None or hp <= 1 or not amount:
        return 0
    new_hp = int(max(1, hp - amount))
    ui.note_damage(_shown_name(holder), hp - new_hp, _label(kind))
    holder.current_hp = new_hp
    return hp - new_hp


def _gain_hp(holder, amount, kind, app=None):
    """`kind` の出どころで体力を戻す（最大まで。倒れている者は戻さない）。戻した量を返す。

    `app` を渡すと、`holder` の回復促進・回復阻害で量を直す。
    ゲームの回復の直し（`_resolve_battle_effect`）が窓口の分を数えないように、戻した量を控える。
    """
    hp, top = _hp_of(holder)
    if hp is None or hp <= 0 or not amount:
        return 0
    if app is not None:
        amount = healed(amount, heal_rate(effects_for(app, holder)))
    new_hp = int(min(top, hp + amount)) if top else int(hp + amount)
    if new_hp <= hp:
        return 0
    ui.note_damage(_shown_name(holder), new_hp - hp, _label(kind))
    holder.current_hp = new_hp
    own = _state.get("own_gains")
    if isinstance(own, dict):
        own[id(holder)] = own.get(id(holder), 0) + new_hp - hp
    return new_hp - hp


# ------------------------------------------------------------ 毒刃・怯み
def _status_name(kind):
    return STATUS_NAMES[_write_language()][kind]


def _marked(holder, kind):
    """`holder` に、この窓口が付けた `kind` がまだ乗っているか。"""
    key = (id(holder), kind)
    if _state["marks"].get(key) is not holder:
        return False
    statuses = frames.attr(holder, "status", None)
    if isinstance(statuses, dict) and _status_name(kind) in statuses:
        return True
    del _state["marks"][key]           # ゲームが期限で消した
    return False


def _mark(holder, kind, turns):
    """ゲーム自身の入れ物（`Character.status`）へ同じ形で書く。期限の減算と削除はゲームに任せる。"""
    statuses = frames.attr(holder, "status", None)
    if not isinstance(statuses, dict):
        return False
    lang = _write_language()
    name = STATUS_NAMES[lang][kind]
    statuses[name] = {"status_name": name,
                      "description": STATUS_TEXTS[lang][kind],
                      "duration": int(turns)}
    if len(_state["marks"]) >= MARK_LIMIT:
        _state["marks"].clear()
    _state["marks"][(id(holder), kind)] = holder
    return True


# ------------------------------------------------------------ 1手
def _open_action(app, character_key, character_side):
    side = ENEMY_SIDE if character_side == ENEMY_SIDE else ALLY_SIDE
    actor = _actor_of(app, character_key, character_side)
    found = effects_for(app, actor) if side == ALLY_SIDE and actor is not None else {}
    _state["action"] = {"app": app, "side": side, "actor": actor,
                        "name": _name_of(actor, character_key), "effects": found,
                        "notes": [], "dealt": 0, "drained": 0, "slayer": [],
                        "plan": {},       # 対象 → 素点（calculate_battle_effect の戻り）
                        "foes": [],       # この手で当てた敵
                        "critical": None,  # 会心の行の控え（{at, foes: [(敵, 手の前の体力)], note}）
                        "teamwork": False, "cursed": False,
                        "faltered": None}  # 隙を引いたか（手の最初の一撃で1回だけ引く）
    early, _state["early"] = _state["early"], None
    if early is not None and actor is not None and early[0] is actor:
        _state["action"]["notes"].extend(early[1])
    _state["last_defense"] = None
    _state["backlashed"] = False       # 手が来たのは戦闘の中（前の戦闘の反動の印を戻す）


def _close_action():
    action, _state["action"] = _state["action"], None
    _state["last_defense"] = None
    if action is None:
        return
    critical = action.get("critical")
    if critical:
        # 体力の読めない相手が居れば、当たったかは分からないので出す
        landed = not critical["foes"] or any(
            before is None or _hp_of(holder)[0] is None or _hp_of(holder)[0] < before
            for holder, before in critical["foes"])
        if landed:
            action["notes"].insert(critical["at"], critical["note"])
        else:
            _write("critical: {} dealt no damage; the line is not shown".format(action["name"]))
    if action["slayer"]:
        labels = [t(_TARGET_TEXTS[target]) for target in action["slayer"]]
        action["notes"].append(t(SLAYER_NOTE, targets=t(LIST_SEP).join(labels)))
    if action["teamwork"]:
        action["notes"].append(t(TEAMWORK_NOTE))
    if action["foes"]:
        _state["last_hit"] = (action["actor"], action["foes"])
    if action["notes"]:
        _say(action["app"], "\n".join(action["notes"]))


def _drain(action):
    """吸収の体力を戻す。戻す量は1手の累計から決める（小さな当たりが続いても端数を捨てない）。"""
    owed = drained(action["dealt"], action["effects"].get("lifesteal")) - action["drained"]
    if action["actor"] is None or owed <= 0:
        return
    action["drained"] += owed
    gained = _gain_hp(action["actor"], owed, "lifesteal", action["app"])
    if gained:
        _write("lifesteal: {} dealt {} -> +{}".format(action["name"], action["dealt"], gained))


def _pay_curse(action):
    """呪いの代償。当てた手で1回だけ。"""
    if action["cursed"] or not action["effects"].get("curse") or action["actor"] is None:
        return
    action["cursed"] = True
    cost = share_of_max(_num(frames.attr(action["actor"], "max_hp", None)), CURSE_COST)
    lost = _lose_hp(action["actor"], cost, "curse")
    if lost:
        _write("curse: {} loses {}".format(action["name"], lost))


def _count_kill(action, defender):
    """倒したことを答えた MOD に知らせる（成長の討伐数など）。返った行を本文に出す。"""
    action["notes"].extend(_on_kill(action["app"], action["actor"], defender))


def _guarded(fn, *args):
    try:
        fn(*args)
    except Exception:
        log_exc("battle effects: {} failed".format(getattr(fn, "__name__", "effect")))


def _handle_battle_situation(orig, self, *args, **kwargs):
    if _dry_run():
        return orig(self, *args, **kwargs)
    try:
        _open_action(getattr(self, "app", None) or ui.find_app(),
                     frames.arg(args, kwargs, "character_key", 0),
                     frames.arg(args, kwargs, "character_side", 1))
    except Exception:
        _state["action"] = None
        log_exc("battle effects: cannot open the action")
    try:
        return orig(self, *args, **kwargs)
    finally:
        try:
            _close_action()
        except Exception:
            log_exc("battle effects: cannot close the action")


# ------------------------------------------------------------ 会心・素点の控え
def _calculate_battle_effect(orig, self, *args, **kwargs):
    action = _state["action"] if not _dry_run() else None
    try:
        chance = action["effects"].get("critical") if action else None
        if chance and RNG.random() * 100 < chance:
            battle_action = frames.arg(args, kwargs, "battle_action", 0)
            names = _enemy_names(action["app"])
            raised = []
            for entry in _field(battle_action, "instant_damage") or []:
                target, power = _field(entry, "target"), _field(entry, "power")
                higher = raise_power(power)
                if str(target) not in names or higher is None:
                    continue
                if isinstance(entry, dict):
                    entry["power"] = higher
                else:
                    setattr(entry, "power", higher)
                raised.append("{} {}->{}".format(target, power, higher))
            if raised:
                # 行は手の終わりに、上げた相手の体力が減っていたときだけ出す（`_close_action`）。
                # 審判は防御や逃走の手にも敵へのダメージの欄を付けるので、ここで出すと当たっていない手に行が出る。
                # 減ったかは体力で見る。一撃の戻りが 0 なのに敵の体力が減った手があった（VERIFICATION.md §3.130）
                hit = {str(entry_target) for entry_target in
                       (_field(entry, "target") for entry in _field(battle_action, "instant_damage") or [])}
                foes = [(holder, _hp_of(holder)[0]) for key, holder in _enemies_of(action["app"]).items()
                        if str(key) in hit or _name_of(holder, key) in hit]
                action["critical"] = {"at": len(action["notes"]), "foes": foes,
                                      "note": t(CRITICAL_NOTE, name=action["name"])}
                _write("critical: {} ({}%) {}".format(action["name"], chance, "; ".join(raised)))
    except Exception:
        log_exc("battle effects: critical failed")
    result = orig(self, *args, **kwargs)
    if action is not None and isinstance(result, (list, tuple)) and result and isinstance(result[0], dict):
        action["plan"] = {str(target): raw for target, raw in result[0].items()
                          if _num(raw) is not None}
    return result


# ------------------------------------------------------------ 受け側の見分け
def _get_npc_defense(orig, self, *args, **kwargs):
    result = orig(self, *args, **kwargs)
    if _state["action"] is not None:
        _state["last_defense"] = (self, result)
    return result


def _enemy_hit_by(action, defense):
    """味方の手で受ける敵。分からなければ None。"""
    last = _state["last_defense"]
    if last is not None and last[1] == defense and _is_enemy(action["app"], last[0]):
        return last[0]
    return None


def _ally_hit_by(action, attack, defense):
    """敵の手で受ける味方。分からなければ None。"""
    plan, app = action["plan"], action["app"]
    target = next((name for name, raw in plan.items() if raw == attack), None)
    if target is not None:
        del plan[target]
    last = _state["last_defense"]
    if last is not None and last[1] == defense and any(last[0] is ally for ally in _allies_of(app)):
        return last[0]
    return _actor_of(app, target, ALLY_SIDE) if target is not None else None


def _get_instant_damage(orig, *args, **kwargs):
    action = _state["action"]
    if action is None or _dry_run():
        return orig(*args, **kwargs)
    try:
        attack = frames.arg(args, kwargs, "attack", 0)
        defense = frames.arg(args, kwargs, "defense", 1)
        if action["side"] == ENEMY_SIDE:
            ally = _ally_hit_by(action, attack, defense)
        else:
            foe = _enemy_hit_by(action, defense)
    except Exception:
        log_exc("battle effects: cannot read the hit")
        return orig(*args, **kwargs)
    if action["side"] == ENEMY_SIDE:
        return _enemy_turn_hit(action, ally, orig(*args, **kwargs))
    if foe is None:
        return orig(*args, **kwargs)
    return _ally_turn_hit(action, foe, defense, orig, args, kwargs)


# ------------------------------------------------------------ 味方の手
def _faltered(action):
    """隙。手の最初の一撃で1回だけ引き、当たればその手の敵への一撃をすべて空振りにする。"""
    chance = action["effects"].get("falter")
    if not chance:
        return False
    if action["faltered"] is None:
        action["faltered"] = RNG.random() * 100 < chance
        if action["faltered"]:
            action["notes"].append(t(FALTER_NOTE, name=action["name"]))
            _write("falter: {} misses ({}%)".format(action["name"], chance))
    return action["faltered"]


def _ally_turn_hit(action, defender, defense, orig, args, kwargs):
    found = action["effects"]
    if _faltered(action):
        result = orig(*args, **kwargs)
        _write("falter: {} -> {} dmg={} -> 0".format(action["name"], _shown_name(defender), result))
        return 0 if isinstance(result, int) else 0.0
    hp, top = _hp_of(defender)
    pierce = found.get("pierce")
    if pierce and _num(defense) is not None:
        # 来た側（位置かキーワード）のまま差し替える（TECH.md の規則の表「包みは受けた引数をそのまま」）
        args, kwargs, _ = frames.replace_arg(args, kwargs, "defense", 1, pierced(defense, pierce))
    result = orig(*args, **kwargs)
    try:
        app = action["app"]
        dealt = result
        percent, matched = slayer_bonus(
            found.get("slayer"), bool(frames.attr(app, "in_boss_battle", False)),
            _num(frames.attr(action["actor"], "experience_level", None)),
            _num(frames.attr(defender, "experience_level", None)), hp, top)
        percent += found.get("curse", 0) + found.get("growth", 0)
        if found.get("binding"):
            percent -= BINDING_COST
        last = _state["last_hit"]
        teamed = found.get("teamwork") and last is not None and last[0] is not action["actor"] \
            and any(foe is defender for foe in last[1])
        if teamed:
            percent += found["teamwork"]
        if percent and _num(result):
            dealt = scaled(result, percent)
            for target in matched:
                if target not in action["slayer"]:
                    action["slayer"].append(target)
            action["teamwork"] = action["teamwork"] or bool(teamed)
        executed = _num(dealt) and dealt > 0 and should_execute(hp, dealt, top, found.get("execute"))
        if executed:
            dealt = hp
            action["notes"].append(t(EXECUTE_NOTE, name=_shown_name(defender)))
        if _num(dealt) and dealt > 0:
            action["foes"].append(defender)
            action["dealt"] += min(dealt, hp) if hp is not None and hp > 0 else dealt
            _guarded(_drain, action)
            _guarded(_pay_curse, action)
            if hp is not None and 0 < hp <= dealt:
                _guarded(_count_kill, action, defender)
            for kind, turns in (("venom", VENOM_TURNS), ("daunt", DAUNT_TURNS)):
                chance = found.get(kind)
                if chance and RNG.random() * 100 < chance and _mark(defender, kind, turns):
                    _write("{}: {} -> {} ({}%)".format(kind, action["name"], _shown_name(defender), chance))
        if found:
            _write("hit: {} -> {} def={}{} dmg={} -> {}{}{}".format(
                action["name"], _shown_name(defender), defense,
                " pierced to {:g}".format(pierced(defense, pierce)) if pierce and _num(defense) is not None else "",
                result, dealt, " +{}% {}".format(percent, matched) if percent else "",
                " executed" if executed else ""))
        return dealt
    except Exception:
        log_exc("battle effects: the attacking effects failed; damage left as is")
        return result


# ------------------------------------------------------------ 敵の手（怯み・受ける側）
def _enemy_turn_hit(action, ally, result):
    dealt = _weakened(action, result)
    if ally is None or not _num(dealt) or dealt <= 0:
        return dealt
    try:
        return _defend(action, ally, dealt)
    except Exception:
        log_exc("battle effects: the defending effects failed; damage left as is")
        return dealt


def _defend(action, ally, dealt):
    """受ける側の効果を通した、ゲームが `ally` に当てるダメージ。"""
    app = action["app"]
    worn = effects_for(app, ally)
    chance = worn.get("evade")
    if chance and RNG.random() * 100 < chance:
        action["notes"].append(t(EVADE_NOTE, name=_name_of(ally)))
        _write("evade: {} dodges {}".format(_name_of(ally), dealt))
        return 0 if isinstance(dealt, int) else 0.0
    guard = _guard_for(app, ally, dealt)
    if guard is not None:
        amount = _reduced(app, guard, dealt)
        lost = _lose_hp(guard, amount, "guardian")
        action["notes"].append(t(GUARD_NOTE, guard=_name_of(guard), name=_name_of(ally)))
        _write("guardian: {} takes {} for {}".format(_name_of(guard), lost, _name_of(ally)))
        _give_thorns(action, effects_for(app, guard), amount)
        return 0 if isinstance(dealt, int) else 0.0
    amount = _reduced(app, ally, dealt)
    hp = _num(frames.attr(ally, "current_hp", None))
    chance = worn.get("endure")
    if chance and hp is not None and 0 < hp <= amount and id(ally) not in _state["endured"] \
            and RNG.random() * 100 < chance:
        _state["endured"].add(id(ally))
        amount = max(0, hp - 1)
        action["notes"].append(t(ENDURE_NOTE, name=_name_of(ally)))
        _write("endure: {} {} -> {} (hp {})".format(_name_of(ally), dealt, amount, hp))
    _give_thorns(action, worn, amount)
    return amount


def _reduced(app, holder, dealt, quiet=False):
    """軽減・重装・呪縛・火事場の後に、脆さを上乗せしたダメージ。"""
    worn = effects_for(app, holder)
    hp, top = _hp_of(holder)
    cuts = [worn.get("reduce"), worn.get("heavy"), worn.get("binding"),
            worn.get("desperate") if is_desperate(hp, top) else None]
    amount = after_cuts(dealt, cuts)
    fragile = worn.get("fragile")
    if fragile:
        amount = scaled(amount, fragile)
    if amount != dealt and not quiet:
        _write("cut: {} {} -> {} {}{}".format(_name_of(holder), dealt, amount, [c for c in cuts if c],
                                             " fragile +{}%".format(fragile) if fragile else ""))
    return amount


def _guard_for(app, ally, dealt):
    """`ally` への一撃を肩代わりする者。受けても倒れない者だけ。"""
    for other in _allies_of(app):
        if other is ally:
            continue
        chance = effects_for(app, other).get("guardian")
        hp = _num(frames.attr(other, "current_hp", None))
        if chance and hp is not None and hp > _reduced(app, other, dealt, quiet=True) \
                and RNG.random() * 100 < chance:
            return other
    return None


def _give_thorns(action, worn, taken):
    """棘。受けた量の割合を手番の敵へ返す。"""
    rate = worn.get("thorns")
    enemy = action["actor"]
    if not rate or enemy is None or not _num(taken) or taken <= 0:
        return
    lost = _lose_hp(enemy, max(1, int(round(taken * rate / 100.0))), "thorns")
    if lost:
        _write("thorns: {} loses {}".format(_shown_name(enemy), lost))


def _weakened(action, result):
    """怯んだ敵の一撃を弱める。"""
    actor = action["actor"]
    if actor is None or not _num(result) or not _marked(actor, "daunt"):
        return result
    lowered = scaled(result, -DAUNT_CUT)
    _write("daunt: {} {} -> {}".format(action["name"], result, lowered))
    return lowered


# ------------------------------------------------------------ 耐性
def _statuses_of(holder):
    found = frames.attr(holder, "status", None)
    return found if isinstance(found, dict) else None


def _watch_statuses(app):
    """耐性を持つ味方と、いま付いている状態異常の名前。`[(味方, 確率, {名前})]`。"""
    watched = []
    for ally in _allies_of(app):
        chance = effects_for(app, ally).get("resist")
        current = _statuses_of(ally)
        if chance and current is not None:
            watched.append((ally, chance, set(current)))
    return watched


def _note_boons(app, before, reply):
    """ゲームが審判の状態異常を書いた後に、良し悪しを控える。`before` は書く前の `[(味方, {名前})]`。

    MOD が良いと控えたもの（`319_` の強化など）に、審判が毎ターンの効果の無い同じ名前を付け直しても、
    MOD の効き目は続くので良いままにする。
    """
    for ally, names in before:
        held = _held_boons(app, ally) or {}
        for name in _statuses_of(ally) or {}:
            kinds, targets = reply.get(name, (None, ()))
            if kinds is None or (name in names and _name_of(ally) not in targets):
                continue
            if not kinds and name in names and held.get(name):
                continue
            _record_boon(app, ally, name, "instant_heal" in kinds and "instant_damage" not in kinds, False)


def _resist(app, watched):
    """`_watch_statuses` の後に新しく付いた状態異常を、耐性の確率で外す。本文に出す行を返す。"""
    notes = []
    for ally, chance, before in watched:
        current = _statuses_of(ally) or {}
        good = boons(app, ally)
        for name in [key for key in current if key not in before and key not in good]:
            if RNG.random() * 100 < chance:
                del current[name]
                notes.append(t(RESIST_NOTE, name=_name_of(ally), status=name))
                _write("resist: {} blocks {}".format(_name_of(ally), name))
    return notes


def _convert_llm_output(orig, self, *args, **kwargs):
    """審判の戻りを平らにする所。`319_` がここで能力の低下を書くので、敵の手なら直後に耐性を引く。

    手（`handle_battle_situation`）はまだ始まっていないので、行は `early` に控える。
    引くのはここと `resolve_battle_effect` の一方だけ（ここで残ったものは、あちらでは前から在ったものになる）。
    """
    if _dry_run():
        return orig(self, *args, **kwargs)
    actor, app, watched = None, None, []
    _state["early"], _state["reply"] = None, {}
    try:
        _state["reply"] = reply_statuses(frames.arg(args, kwargs, "actor", 0), frames.arg(args, kwargs, "skill", 1),
                                         frames.arg(args, kwargs, "referee_response", 2))
    except Exception:
        log_exc("battle effects: cannot read the reply")
    try:
        app = getattr(self, "app", None) or ui.find_app()
        actor = frames.arg(args, kwargs, "actor", 0)
        if actor is not None and _is_enemy(app, actor):
            watched = _watch_statuses(app)
    except Exception:
        log_exc("battle effects: cannot read the statuses")
    result = orig(self, *args, **kwargs)
    if watched:
        try:
            notes = _resist(app, watched)
            if notes:
                _state["early"] = (actor, notes)
        except Exception:
            log_exc("battle effects: resist failed")
    return result


def _adjust_heals(action, healers, own):
    """ゲームの回復を、回復促進・回復阻害で直す。

    増えた体力から窓口の吸収など（`own`）を引いた分をゲームの回復とみる。
    同じ手で減ってもいれば増えは小さく見え、その分は直さない。
    """
    for ally, rate, before in healers:
        after, top = _hp_of(ally)
        if after is None or after <= 0:
            continue
        gained = after - before - own.get(id(ally), 0)
        if gained <= 0:
            continue
        change = healed(gained, rate) - gained
        new_hp = after + change
        if change > 0 and top:
            new_hp = min(top, new_hp)
        new_hp = int(max(1, new_hp))
        if new_hp == after:
            continue
        ally.current_hp = new_hp
        if new_hp > after:
            note = t(MEND_NOTE, name=_name_of(ally), amount=new_hp - after)
        else:
            note = t(UNMEND_NOTE, name=_name_of(ally), amount=after - new_hp)
        action["notes"].append(note)
        _write("heal: {} +{} -> +{} ({:+}%)".format(_name_of(ally), gained, gained + new_hp - after, rate))


def _resolve_battle_effect(orig, self, *args, **kwargs):
    action = _state["action"]
    if action is None or _dry_run():
        return orig(self, *args, **kwargs)
    reply, _state["reply"] = _state["reply"], {}
    before = []    # 良し悪しの控え（返答が状態異常を付ける手だけ）
    watched = []   # 耐性（敵の手だけ）
    healers = []   # 回復促進・回復阻害（どちらの手でも。味方の回復の手で効く）
    try:
        if reply:
            before = [(ally, set(_statuses_of(ally) or ())) for ally in _allies_of(action["app"])]
        if action["side"] == ENEMY_SIDE:
            watched = _watch_statuses(action["app"])
        for ally in _allies_of(action["app"]):
            rate = heal_rate(effects_for(action["app"], ally))
            hp = _hp_of(ally)[0]
            if rate and hp is not None and hp > 0:
                healers.append((ally, rate, hp))
    except Exception:
        log_exc("battle effects: cannot read the statuses")
    _state["own_gains"] = {} if healers else None
    try:
        result = orig(self, *args, **kwargs)
    finally:
        own, _state["own_gains"] = _state["own_gains"] or {}, None
    if healers:
        _guarded(_adjust_heals, action, healers, own)
    if before:
        _guarded(_note_boons, action["app"], before, reply)
    if not watched:
        return result
    try:
        action["notes"].extend(_resist(action["app"], watched))
    except Exception:
        log_exc("battle effects: resist failed")
    return result


# ------------------------------------------------------------ 毎手の減算の前（毒刃・再生）
def _reduce_status_turns_and_log(orig, self, *args, **kwargs):
    # ゲームの減算より先に動かす（`319_` の継続ダメージと同じ置き方。期限0で消える前の手も削る）
    try:
        character = frames.arg(args, kwargs, "character", 0)
        # 試し打ち（計測 MOD が数だけ測る呼び出し）では体力を動かさない（再生と同じ）
        if character is not None and not _dry_run() and _marked(character, "venom"):
            hp = _num(frames.attr(character, "current_hp", None))
            amount = venom_tick(_num(frames.attr(character, "max_hp", None)))
            if hp is not None and hp > 1 and amount:
                new_hp = int(max(1, hp - amount))      # 毒刃では倒れない
                try:
                    ui.note_damage(_shown_name(character), hp - new_hp, _status_name("venom"))
                except Exception:
                    pass
                character.current_hp = new_hp
                _write("venom tick: {} {} -> {}".format(_shown_name(character), hp, new_hp))
        if character is not None and not _dry_run():
            app = getattr(self, "app", None) or ui.find_app()
            rate = effects_for(app, character).get("regen")
            top = _num(frames.attr(character, "max_hp", None))
            gained = _gain_hp(character, share_of_max(top, rate), "regen", app) if rate else 0
            if gained:
                _write("regen: {} +{}".format(_name_of(character), gained))
    except Exception:
        log_exc("battle effects: status tick failed")
    try:
        return orig(self, *args, **kwargs)
    finally:
        # 期限で消えた分の良し悪しの控えを落とす
        _guarded(_drop_gone_boons, self, frames.arg(args, kwargs, "character", 0))


def _drop_gone_boons(manager, *holders):
    app = getattr(manager, "app", None) or ui.find_app()
    for holder in holders or _allies_of(app):
        _held_boons(app, holder)


def _start_battle(orig, self, *args, **kwargs):
    _guarded(_drop_gone_boons, self)
    _state["marks"].clear()
    _state["endured"].clear()
    _state["action"] = None
    _state["last_defense"] = None
    _state["last_hit"] = None
    _state["backlashed"] = False
    _state["early"], _state["reply"] = None, {}
    return orig(self, *args, **kwargs)


# ------------------------------------------------------------ 戦闘の終わり（反動）
def _fighters_of(app):
    """戦闘に出ていた味方。逃げて預かり（`escaped_member_in_battle`）に入った者も数える。"""
    found = _allies_of(app)
    escaped = frames.attr(app, "escaped_member_in_battle", None)
    for holder in (escaped.values() if isinstance(escaped, dict) else ()):
        if holder is not None and not any(holder is other for other in found):
            found.append(holder)
    return found


def _backlash(app):
    """反動。戦闘の終わりに1回、最大体力の割合を失う（体力 1 で止まる）。"""
    lines = []
    for ally in _fighters_of(app):
        rate = effects_for(app, ally).get("backlash")
        if not rate:
            continue
        lost = _lose_hp(ally, share_of_max(_num(frames.attr(ally, "max_hp", None)), rate), "backlash")
        if lost:
            lines.append(t(BACKLASH_NOTE, name=_name_of(ally), amount=lost))
            _write("backlash: {} loses {} ({}%)".format(_name_of(ally), lost, rate))
    if lines:
        _say(app, "\n".join(lines))


def _check_battle_end(orig, self, *args, **kwargs):
    result = orig(self, *args, **kwargs)
    # 真を返すと戦闘の繰り返しを抜ける（GAME.md §2.10 の「逃げたときと倒れたとき」）。終わり方の本文より先に出す
    if result and not _state["backlashed"] and not _dry_run():
        _state["backlashed"] = True
        try:
            _backlash(getattr(self, "app", None) or ui.find_app())
        except Exception:
            log_exc("battle effects: backlash failed")
    return result


#: 包む対象と包み。
TARGETS = (
    ("__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict", _convert_llm_output),
    ("__main__:BattlePhaseManager.handle_battle_situation", _handle_battle_situation),
    ("__main__:BattlePhaseManager.calculate_battle_effect", _calculate_battle_effect),
    ("scripts.characters:Character.get_npc_defense", _get_npc_defense),
    ("scripts.functions:get_instant_damage", _get_instant_damage),
    ("__main__:BattlePhaseManager.resolve_battle_effect", _resolve_battle_effect),
    ("__main__:BattlePhaseManager.reduce_status_turns_and_log", _reduce_status_turns_and_log),
    ("__main__:BattleStartManager.start_battle", _start_battle),
    ("__main__:BattlePhaseManager.check_battle_end", _check_battle_end),
)


def install(ctx):
    """1つの世代に1回。`boot()` が MOD の適用の後、能力値の窓口の前に呼ぶ（MOD の層の外、能力値の内）。

    答える MOD が居なくても包む（どの手でも、効果が空なら何もしない）。
    """
    _state.update({"action": None, "last_defense": None, "last_hit": None,
                   "own_gains": None, "backlashed": False, "early": None, "reply": {}})
    _state["marks"] = {}
    _state["endured"] = set()
    logger = getattr(ctx, "logger", None)
    try:
        _state["write"] = logger(LOG_BASENAME) if callable(logger) else None
    except Exception:
        _state["write"] = None
    for target, hook in TARGETS:
        ctx.wrap(target, required=False, safe=True)(hook)
    log("battle effects: {} answer(s) ({})".format(len(_registry()), ", ".join(owners()) or "none"))
    return len(TARGETS)
