# -*- coding: utf-8 -*-
"""バランス調整: 戦闘を複数手の駆け引きにする。

素の戦闘は「先に殴ったほうが一手で終わらせる」になっている。
原因は実測で3つに割れた（GAME.md §2.10.2 / VERIFICATION_LOG.md §2.68）:

  1. 最終ダメージ ＝ 素点 − 防御 の**引き算**。
     素点（2×√(能力側×武器)）と防御と HP の帯が食い違うと、
     一撃で終わるか無傷かの二択になる。乱数もゼロ
  2. 審判 LLM が付けた状態異常の中身（`intensity` / `effects_per_turn`）を
     変換（`convert_llm_output_to_instruction_dict`）が**捨てている**。
     `AttributeEffect`（能力のバフ・デバフ）は影も形も残らない
  3. 自由入力の防御的な手は narration になるだけで、数には落ちない

この MOD は3つとも数の側から直す。審判 LLM の判断（power の列挙・状態異常の
発案）はそのまま使い、**捨てられているものを拾って効かせる**。
新しい判定は発明しない。

## 1. ダメージの作り直し（引き算 → 割り算）

`resolve_*` が呼ぶ `get_instant_damage(素点, 防御)` を包み、
1手の文脈（誰が誰へ・power・倍率）が揃っているときだけ結果を置き換える。
素点と防御はゲームが計算した値をそのまま使い、効き方だけを変える（版18）:

    1発 = Σ multiplier × r × r ÷ (r + 防御)   r はその裁きの素点
         × レベル差の倍率                     格上の側の与ダメだけ伸びる
         × 防御の構え・状態異常の倍率
         × 敵の一撃の強さ（敵の手と、味方側の手が味方に当たった分）
    下限は受け側 max_hp の 1%。上限は無い
    敵の HP は戦闘の開始で「敵の体力」の率を掛ける

素点はゲームの `calculate_battle_effect` の値（GAME.md §2.10.4）。
プレイヤー 2×√(attack_power×武器)×k、敵と仲間 2×attack_power×k（魔法は magic_power）、
k は審判の power で決まる（weak 1.0 〜 extreme 約 2.45）。
防御もゲームが渡す値（敵は `get_npc_defense`、プレイヤーは防具の防御力）。
ゲームは同じ相手への2本目の裁きで素点を上書きし、`multiplier` はどこでも掛けない
（GAME.md §2.10.4）ので、最後の裁きの素点から k で割り戻して1本ずつ組み直す。

割り算にしたのは、素点・防御・HP がどれも「能力値 × レベル係数」で伸びるため。
防御が素点と同じなら半分が通り、NPC どうしの手数はレベルに依らない。
プレイヤーの素点は √(レベル係数 × 武器) なので装備で差がつく。
版17までは火力を独自に組んでいた（プレイヤーは k の前の基礎値 × 帯、敵と仲間は max_hp）ので、
敵と仲間の筋力もゲームの k も効いていなかった。
既定の率（敵の体力 250%・敵の一撃の強さ 12%）の試算は VERIFICATION.md §3.77。

## 2. 捨てられた効果の復元

変換を包んで、審判の生の戻りから落ちる前の
`TextStatusEffect`（`intensity`・`effects_per_turn`）と `AttributeEffect` を控える。

  * 毎ターンの継続ダメージ・回復: `reduce_status_turns_and_log` の直前に
    最大HP比で適用する（弱3% 〜 極18%、`intensity` で伸縮）。
    **継続ダメージでは死なない**（HP 1 で止める。倒すのは手番の側の仕事）
  * `AttributeEffect`: 対象の `status` へ普通の状態異常として書き
    （筋力低下 など、期限つき）、その間の与ダメ・被ダメに倍率を掛ける。
    筋・敏・知・魅 は与える側、耐・賢 は受ける側
  * スキルの強化・弱体（効果が `buff` / `debuff` のスキル）も同じ形で書く（版18。主人公のスキルは版26 から）。
  * スキルが付ける状態異常の毎ターンの効果も、審判が足したものと同じに扱う（版26）。
    期限はスキルの `duration`。変換はスキル側の強化・弱体も捨てていて、
    NPC の手の4割がこれを選んでいたのに数は1つも動いていなかった（GAME.md §2.10.4）

状態異常の入れ物はゲーム自身の `Character.status`
（`{status_name, description, duration}`。審判由来の「泥濘の拘束」と同じ形・同じ場所）。
期限の減算と削除はゲームがやるので、**MOD を外せば文章だけの状態異常に戻る**だけで
残骸は増えない（TECH.md §6.4 の趣旨。倍率の帳簿は MOD 内にしか無い）。

## 3. 防御

  * 自由入力に防御の言葉（防御・構え・盾・守る・受け流し・回避）があれば、
    審判の戻りに関わらず**防御の構え**が付く（次の自分の手番まで被ダメ半減）。
    審判の narration はそのまま活きる
  * `GUARD_BUTTON` が ON なら、戦闘画面のスキルのボタンを**「スキル・防御」**に
    改名し、開いた一覧の「やめる」の手前に「防御」を入れる
    （スキル1・（スキル2）・防御・やめる の並び）。
    戦闘画面そのものには足さない ― 枠は4つで埋まっていて、
    5つ目は画面右へあふれて右側の UI と重なる（実機。版4までの置き方）。
    押すと自由入力と同じ経路（`function_correspond_to_input` の `PhaseSpec`）に
    防御の文を流すので、**1手をちゃんと消費して**敵の手番が来る。
    経路が読めない画面では、構えだけ付けてその旨をログに残す
    （ボタンはローダの窓口 `choices` の宣言型の口が組む。TECH.md §3.3.14。
    押下は窓口がボタンに持たせた処理を呼び、セーブには残らない。
    改名した text はセーブに焼かれうるが、MOD 無しで読んでも押せば普通に
    スキル一覧が開き、次の画面の組み直しで素の名前に戻る）

## 4. 回避と見切り（版18）

素のゲームは必中で、主人公の敏捷・判断（賢さ）は戦闘の数に効いていなかった。
受ける側の敏捷が高いほど攻撃を完全にかわし（回避）、判断が高いほど半分で済ませる（見切り）。
格下の攻撃は容易く、格上の攻撃は避けにくい。既定は味方だけで、敵も避ける設定がある。

審判の描写と数を合わせるため、**審判を呼ぶ前に**対象になりうる全員ぶんを振り、
かわす者を頼み文の末尾に「確定済み」として書き足す（窓口 `prompts` の後の段 `late`。手番の者の名前入りの目印「である'<名前>'の行動ターン」を含む送信だけ）。
前の版は `llm.wrap_outgoing` で足していた。後の段はそれと同じく、ほかの窓口の書き換えの後に登録の新しい順で走る（TECH.md §5.18）。
攻撃の重さでは率を変えない（重さで分けると、当てたい審判が大技へ寄る）。
その手のダメージは同じ判定で 0 か半分にし、地の文の後ろに「（〇〇は攻撃をかわした）」を出す。
味方側が全部かわした手では、被弾の画面の揺れ（`InstanTaleHUD.shake_window`）も止める。

## 5. 攻撃とスキルの対象

審判が選べる対象には手番の側の名前も入っていて、地の文では敵を斬りながら、
対象だけ仲間や自分にした戻りがある。そのまま仲間が斬られる（GAME.md §2.10.1）。
スキルでも、全体攻撃が仲間に当たる戻りと、自分や味方への強化が敵に掛かる戻りがある。
主人公の通常攻撃とスキル、仲間の手の戻りで、`skill_effects` の対象を効果の `target_type` に合う側へ、
ゲームが変換する前に揃える:

  * 敵向け（`single_enemy` / `all_enemies`）で敵が居なければ、1体なら地の文に名前が出た敵か先頭の敵、
    全体なら敵全員にする。書くのは敵の辞書の鍵
  * 味方向け（`self` / `single_ally` / `all_allies`）に敵が入っていれば落とし、誰も残らなければ
    手番の者（全体なら味方全員）にする

`additional_effects`（反撃や武器の反動の描写が多い）、自由入力の手、敵の手番は触らない。

残した味方への分には、敵の一撃と同じ率を掛ける（`backlash_of`）。味方側の火力は、敵の体力を
何倍にもした上で釣り合う大きさなので、そのまま味方に当たると自分の技の反動だけで倒れる。
自分に返った分は体力 1 で止める（反動で倒れるのは手番の側の望む終わり方ではない）。
自由入力で仲間へ向けた手は、書いたとおりに当てる（自分に返った分だけ同じに扱う）。

## 触らないもの

即時回復・逃走・`physical_integrity`・経験値・戦利品はゲームのまま。
セーブに MOD 独自の鍵は増やさない（敵の HP は戦闘中のセーブに入るが、戦闘の終わりに敵ごと消える）。

## 英語の世界

審判の関数は言語ごとに別のモジュールにある（GAME.md §2.12.3）。包みはローダの `llm.wrap_prompt` で
言語別のモジュールの同じ関数にも当てる（TECH.md §5.3）。
通常攻撃の頼みは窓口 `prompts` で日本語の目印から当てる（TECH.md §5.18）。
回避の判定の目印は手番の者の名前を埋めるので言語ごとの表に持ち、英語の行は英語の審判のプロンプトの実物の文面から写した。
足す文・状態異常の名前と説明・防御のボタンが流す文は、日本語の原文を定数に置き、ほかの言語は `lang/` の表から
今のプロンプトの言語で引く（表に無い言語は英語。TECH.md §5.17）。
防御とみなす言葉は語の並びなので言語ごとの表のまま `t.pick` で引く。
前の版は `llm.for_language` の日本語の落とし先で引いていた。
通常攻撃のスキル名は `i18n.game_forms` の形の全部と比べる（英語の世界は `Normal Attack`。TECH.md §5.17）。
ゲームは英語の審判にも陣営の値を日本語（`敵側`）で渡すので、`GAME_ENEMY_SIDE` はそのまま比べる。
"""

import math
import random
import re
import time

from instantale_modloader import battle_effects, battles, choices, combat, frames, i18n, llm, prompts, ui

#: 訳の表（`lang/<言語>.json`。TECH.md §5.17）。画面の文は画面の言語で引く。
#: 状態異常の名前と説明・防御の文・審判への文はセーブと審判のプロンプトに入るので、`_lang` にプロンプトの言語を渡して引く。
t = i18n.translator(__file__)

# 回避の判定の乱数。グローバルの `random` から引くとゲーム自身の乱数列がずれる（TECH.md §6.1）。
_RNG = random.Random()

LOG_BASENAME = "battle_tactics.log"
LOG_TAG = "battle tactics"
#: 窓口（`combat`）に名乗る持ち主の名前。
OWNER = "319_battle_tactics"

# 版19までの防御のボタンの印のキー。いまは窓口が組むので付けない。
# セーブから戻った前の版の印のボタンを落とすためだけに残す（`refresh_choice_buttons`）。
MARK = "mod_battle_tactics"

ENEMY_SIDE = "enemy"
ALLY_SIDE = "ally"

# ---------------------------------------------------------------- 設定
# GUI から変えられる値（同じ名前と既定値が mod.json にもある。TECH.md §3.8）。

# 敵の体力（%）。戦闘の開始で敵の max_hp に掛ける。100 でゲームのまま。
# ゲームの素点は HP に比べて大きく（NPC の weak 1発が HP の半分前後）、割り算の防御だけでは
# 雑魚が1〜2発で倒れる。与ダメを削らずに HP の側で手数を作る（ダメージの数字が小さく
# 見えると強くなった感が薄れる）。250 で雑魚は主人公だけで3発。
ENEMY_HP = 250

# 敵の一撃の強さ（%）。敵の一撃と、味方側の手が味方に当たった分に掛かる（`backlash_of`）。
# 敵の HP を伸ばすと敵が手番を持つ回数が増えるので、1発を小さくして1クエストの消耗を合わせる。
# 12 で、ソロはレベル相応の装備では倒れ・価値 +10 の装備で通り（Lv5〜45）、
# 仲間1人なら1クエストの消耗が3割強（VERIFICATION.md §3.77 の試算）。
ENEMY_DAMAGE = 12

# 防御の構えの軽減（%）。次の自分の手番までの被ダメに掛かる。
GUARD_CUT = 50

# レベル差の段。攻める側が受け側より高いとき、差に応じて与ダメに倍率が乗る。
# 低い側の与ダメは割らない（両方に掛けた版17までは、差15で消耗が4倍になり、どのレベルでも
# 格上が即死の相手になった。VERIFICATION.md §3.77 の試算）。
#     差 ≤ FAIR         適正。倍率なし
#     差 = ELITE        強敵の域。LEVEL_ELITE_MULT（既定 ×1.5）
#     差 ≥ OUTCLASS     格が違う。LEVEL_OUTCLASS_MULT（既定 ×2）
# 間は直線でつなぐ（1レベルで挙動が跳ねる崖を作らない）。
# ゲームの素点・防御・HP もレベル係数で伸びるので、格上は倍率が無くても手強い。
# 倍率はその差が小さくなる終盤でも「強敵」を残すためのもの。
LEVEL_FAIR_GAP = 10
LEVEL_ELITE_GAP = 15
LEVEL_OUTCLASS_GAP = 20
LEVEL_ELITE_MULT = 150
LEVEL_OUTCLASS_MULT = 200

# 仲間の装備の効き（%）。仲間の素点に 2×√(能力 × 武器) × k × この率を足し、
# 仲間の防御（本人の get_npc_defense）に防具の防御力 × この率を足す。
# 能力は物理なら attack_power、魔法なら magic_power（プレイヤーの素点と同じ組み方）。
# 0 で素のゲームどおり（仲間の装備は数に乗らない）。
ALLY_GEAR_PERCENT = 50

# 審判が付けた状態異常の中身（毎ターンの効果・能力の増減）を復元して効かせる。
RESTORE_EFFECTS = True

# 戦闘の選択肢に「防御」ボタンを足す。
GUARD_BUTTON = True

# 主人公の通常攻撃の審判に「一撃の重さは修正で表し、追加効果にダメージを重ねない」と頼む。
# 通常攻撃の定義は `instant_damage weak`（セーブのスキル表）。ローカルのモデルは通常の武器でも
# 9割の手で `additional_effects` に `instant_damage`（多くは extreme）を重ね、通常攻撃が
# スキル並みになっていた（クラウドのモデルは重ねなかった。VERIFICATION.md §3.77）。
# 敵の体力と敵の一撃の強さの既定値は重ねない出し方で決めたので、この頼みと組で効く。
STEADY_BASIC_ATTACK = True

# 回避と見切り。受ける側の敏捷が攻める側より高いほど攻撃を完全にかわし（回避）、
# 判断（賢さ）が高いほど急所を外して半分で済ませる（見切り）。素のゲームは必中で、
# 主人公の敏捷・判断は戦闘の数に1つも効いていなかった（防御は防具の値そのもの）。
#     率 ＝ min(能力差の上限, 能力差1あたり × 能力差) ＋ レベル差1あたり × 格下のレベル差
#     格上の攻撃は同じ率で避けにくくなる（EVASION_UPHILL）。合計は 0〜EVASION_CEILING
# 2.5% で、敏捷と判断を 30 に振った作りと耐久を 30 に振った作りが同じくらい戦いやすい
# （VERIFICATION.md §3.77 の試算）。能力差の上限 50% で回避だけの無敵は作れない。
# 格下の攻撃はレベル差で加算して容易く避ける（10 下で3回に1回）。
EVASION = True                 # 味方が回避・見切りをする
ENEMY_EVASION = False          # 敵も回避・見切りをする
EVASION_PER_POINT = 2.5        # 能力差1あたり（%）
EVASION_STAT_CAP = 50          # 能力差の部分の上限（%）
EVASION_PER_LEVEL = 3.0        # レベル差1あたり（%）
EVASION_UPHILL = True          # 格上の攻撃は避けにくい

# ---------------------------------------------------------------- 定数
# 回避・見切りの合計の天井。どれだけ差があっても1割は当たる。
EVASION_CEILING = 0.90

# 攻撃の重さ（power）では率を変えない。重さで分けると審判に「大技は当たる」と伝えることになり、
# 当てたい審判が大技へ寄る。ボスの大技は使用回数（`137_fix_npc_skill_uses`）と
# ボス自身の高い敏捷・判断で既に絞られている（VERIFICATION.md §3.77）。

# 見切りで残るダメージの割合。
GRAZE_KEEP = 0.5

# 1手を閉じた後、何秒までに来た画面の揺れをその手のものとみなすか。
# 敵の手と次の手の間は LLM の待ちで数秒あるので、隣の手と取り違えない。
SHAKE_AFTER_ACTION = 1.5

# ゲームの素点の係数 k（power → 倍率。GAME.md §2.10.4 の実測）。
# 同じ相手に裁きが2本あると、ゲームは最後の1本の素点しか残さないので、
# 素点を k で割り戻して1本ずつ組み直すのに使う。
GAME_K = {"weak": 1.0, "normal": 1.2, "strong": 1.5,
          "very_strong": 1.95, "extreme": 2.45}

# 1発の下限割合。「1点」だけが延々続く状態を作らない。
MIN_FRACTION = 0.01

# 敵の HP を掛けたかどうかの見分けの幅。ゲームの HP は 耐久 × 4 × レベル係数 を
# 四捨五入の範囲（±2）で守る（GAME.md §2.10.4）。掛けた後はこの幅から外れる。
HP_FORMULA_SLACK = 2

# 毎ターンの継続効果の基準割合（%）。intensity 3 を等倍とする。
PER_TURN_BANDS = {"weak": 3, "normal": 5, "strong": 8,
                  "very_strong": 12, "extreme": 18}

# AttributeEffect の倍率の振れ幅。enhancement は有利に、reduction は不利に。
ATTR_EFFECT_MULTS = {"weak": 0.10, "normal": 0.15, "strong": 0.20,
                     "very_strong": 0.30, "extreme": 0.40}

# どの能力がどちら側の倍率になるか。
# 筋・敏・知・魅 は与える側（攻撃の質）、耐・賢 は受ける側（守りの質）。
ATTR_SIDE = {"str": "out", "dex": "out", "int": "out", "cha": "out",
             "con": "in", "wis": "in"}

# 状態異常の名前と説明は、ゲームの `Character.status` に書くデータ（セーブと審判のプロンプトに入る）なので
# 画面の言語では引かず、書くときのプロンプトの言語で `t(…, _lang=…)` で引く（ローダの battle_effects の STATUS_NAMES と同じ扱い）。
# ほかの言語の文は lang/ の表（無い言語は英語）。
ATTR_LABELS = {"str": i18n.mark("筋力"), "dex": i18n.mark("敏捷"), "con": i18n.mark("耐久"),
               "int": i18n.mark("知力"), "wis": i18n.mark("賢さ"), "cha": i18n.mark("魅力")}
# 能力の名前の後ろに付ける語（強化・低下）。英語の表の語は前に空白を持つ（空白を置いてつなぐ）。
ATTR_SUFFIXES = {"enhancement": i18n.mark("強化", _ctx="能力の状態異常"),
                 "reduction": i18n.mark("低下", _ctx="能力の状態異常")}
# 倍率の説明。(与える側か受ける側, 増えるか) → 文。
ATTR_DESCRIPTIONS = {("out", True): i18n.mark("与えるダメージが増加"), ("out", False): i18n.mark("与えるダメージが減少"),
                     ("in", True): i18n.mark("受けるダメージが減少"), ("in", False): i18n.mark("受けるダメージが増加")}

# 復元した AttributeEffect に付ける期限（審判のスキーマに期限が無いため）。
ATTR_DURATION = 3

# 防御の構え。状態異常としても見えるようにする（表示と審判のプロンプト用）。
# ほかの言語の文は lang/ の表から、書くときのプロンプトの言語で引く。
GUARD_STATUS_NAME = i18n.mark("防御の構え")
GUARD_STATUS_DESCRIPTION = i18n.mark("身を固めて次の行動まで受けるダメージを抑えている。")

# 自由入力を防御と見なす言葉。
GUARD_WORDS = ("防御", "構え", "盾", "守る", "守り", "受け流", "回避", "かわす")
# 言語ごとの言葉。英語は小文字にした入力と比べる（語の頭の部分一致。defens は defense / defensive）。
GUARD_WORDS_BY_LANG = {
    "ja": GUARD_WORDS,
    "en": ("guard", "defend", "defens", "block", "brace", "shield", "protect", "parry", "evade", "dodge", "stance"),
}


def is_guard_input(command, lang):
    """自由入力 `command` が防御の言葉を含むか。日本語の言葉は部分一致、英字の言葉は語の頭の一致。

    英字の言葉を部分一致で探していた版では、`embrace`（brace）や `distance`（stance）でも構えが付いた。
    """
    if not isinstance(command, str):
        return False
    text = command.lower()
    for word in t.pick(GUARD_WORDS_BY_LANG, _lang=lang or llm.prompt_language()) or ():
        if word.isascii() and word.isalpha():
            if re.search(r"(?<![a-z])" + re.escape(word), text):
                return True
        elif word in text:
            return True
    return False


# 防御ボタンが流す自由入力の文。
# ほかの言語の文は lang/ の表からプロンプトの言語で引く。英語の文も `GUARD_WORDS_BY_LANG` の言葉を含む（自由入力の検出でも構えになる）。
GUARD_COMMAND = i18n.mark("防御に徹して身を守る")
# ボタンの文言の原文。画面には `t()` で引いた字を出す。
# 窓口 `choices` の `labels`（前の版がセーブに焼いたボタンの見分け）には原文のまま渡す。
GUARD_BUTTON_LABEL = i18n.mark("防御")

# 防御の置き場所はスキル一覧の中（先頭）。
# 戦闘画面のボタンは4つで枠が埋まっていて、5つ目は画面右へあふれて
# 右側の UI と重なる（実機）。戦闘画面には足さず、
# スキルのボタンの名前をこれに変えて、開いた一覧の先頭に防御を入れる。
SKILL_MENU_LABEL = i18n.mark("スキル・防御")

# スキル一覧の画面を組んでいるマネージャ（out/recon/targets.txt）。
# 戦闘画面のスキルのボタンもこのクラス名を spec に持つ。
SKILL_MANAGER_CLS = "SkillChoicePhaseManager"

# スキル一覧の「やめる」。防御はこの手前に入れる
# （並びを スキル1・（スキル2）・防御・やめる にする。
# 見分けは文字列ではなく spec のクラス名で行う。GAME.md §2.5）。
CANCEL_MANAGER_CLS = "CancelBattleActionManager"


# 通常攻撃の審判の頼みの名前（`referee_player_attack_new_new`）。
BASIC_ATTACK_MANAGER = "referee_player_attack_new_new"
# 通常攻撃の審判の頼み文にだけある行。
# 仲間・敵の審判は「スキル詳細とは別の」、スキルと自由入力の審判にはこの行が無い（output_data の実記録）。
BASIC_ATTACK_LINE = ("- additional_effects: 戦闘の状況や流れから本来とは別の追加効果が"
                     "発生すると考えられる場合、その内容を記入する。追加が無い場合は空のリストを返す。")
# 行を指す目印。ほかの言語の形は窓口 `prompts` が引き直す（英語は手で直した表。TECH.md §5.18）。
BASIC_ATTACK_MARKER = "- additional_effects: 戦闘の状況や流れから本来とは別の追加効果が"
# 行の末尾に足す頼み。ほかの言語の文は lang/ の表から引く（無い言語は英語）。
BASIC_ATTACK_RULE = i18n.mark("通常攻撃そのもののダメージは skill_effects で既に発動するので、"
                              "ここに instant_damage として重ねて書かない。一撃の重さは modifications で表す。")


# ================================================================ 純関数
# 数の芯はモジュール直下に置く。オフラインの検査（tools/tests/）から直接叩ける。

def steady_basic_attack(p):
    """通常攻撃の審判のプロンプト `p`（窓口 `prompts` の `Prompt`）の `additional_effects` の行の末尾に頼みを足す。

    足したら True。行が無い・もう足してあるなら何もしない。
    日本語は行にそのまま続け、ほかの言語は空白1つを挟む。
    """
    rule = t(BASIC_ATTACK_RULE, _lang=p.lang)
    spot = p.line(BASIC_ATTACK_MARKER)
    if not spot or rule in spot.text:
        return False
    return spot.append(rule if p.lang == "ja" else " " + rule)


# 通常攻撃のスキル名（セーブのスキル表と、仲間の審判の戻りの `skill`）。
BASIC_ATTACK_SKILL = "通常攻撃"
# 審判 `referee_npc` の `side` と 1手の `character_side` で、敵の手番を表す語（GAME.md §2.10）。
GAME_ENEMY_SIDE = "敵側"


def write_field(holder, name, value):
    """`read_field` の書く側。辞書でも pydantic のモデルでも同じように書く。"""
    if isinstance(holder, dict):
        holder[name] = value
    else:
        setattr(holder, name, value)


# 効果の `target_type`（スキルの表の値）→ 対象が居るべき側。表に無い語の効果は触らない。
ENEMY_TARGET_TYPES = {"single_enemy": "one", "all_enemies": "all"}
ALLY_TARGET_TYPES = {"self": "self", "single_ally": "one", "all_allies": "all"}


def _target_list(targets):
    if isinstance(targets, str):
        targets = [targets]
    return [str(t) for t in (targets or [])]


def _opponent_pairs(opponents):
    return [(str(key), str(name or key)) for key, name in opponents if key]


def enemy_targets(targets, opponents, narration="", everyone=False):
    """敵向けの効果の対象を敵へ寄せた列。直さなくてよければ None。

    審判が選べる対象には手番の側の名前も入っていて、地の文では敵を斬りながら
    対象だけ仲間や自分にした戻りがある（GAME.md §2.10.1）。
    `opponents` は敵の `[(鍵, 表示名)]`（生きている者が先）。審判の対象は敵の辞書の鍵
    （同じ名前の敵が並ぶと `<名前>2` のような連番付き）で書くので、寄せ先も鍵にする。
    敵が1人でも入っていれば、味方の名前だけを落とす。
    1人も入っていなければ、`everyone`（全体の効果）なら先頭から並べた敵全員にする。
    1体の効果なら、地の文に鍵か表示名が出た敵（先に出た者、同じ位置なら長い語、
    それも同じなら並びの先）、出ていなければ先頭の敵1人にする。
    対象が空の戻りは触らない（効果を外した手）。
    """
    targets = _target_list(targets)
    opponents = _opponent_pairs(opponents)
    if not targets or not opponents:
        return None
    accepted = set(key for key, _name in opponents) | set(name for _key, name in opponents)
    kept = [t for t in targets if t in accepted]
    if kept:
        return kept if len(kept) != len(targets) else None
    if everyone:
        return [key for key, _name in opponents]
    text = narration if isinstance(narration, str) else ""
    named = sorted((text.find(word), -len(word), index, key)
                   for index, (key, name) in enumerate(opponents)
                   for word in set((key, name)) if word in text)
    return [named[0][3] if named else opponents[0][0]]


def ally_targets(targets, opponents, fallback=()):
    """味方向けの効果（強化・回復・逃走）の対象から敵を落とした列。直さなくてよければ None。

    敵を落として誰も残らなければ `fallback`（自分向けなら手番の者、全体なら味方全員）にする。
    `fallback` も空なら空の列を返す（敵を強化するよりは効果を外すほうがまし）。
    """
    targets = _target_list(targets)
    opponents = _opponent_pairs(opponents)
    enemy_words = set(key for key, _name in opponents) | set(name for _key, name in opponents)
    if not targets or not any(t in enemy_words for t in targets):
        return None
    kept = [t for t in targets if t not in enemy_words]
    return kept or [str(name) for name in fallback if name]


def effect_targets(targets, target_type, opponents, narration="", actor_name=None, allies=()):
    """味方側の手の効果1件の対象を、効果の `target_type` に合う側へ揃える。直さなくてよければ None。

    敵向け（`single_enemy` / `all_enemies`）は `enemy_targets`、味方向け（`self` / `single_ally` /
    `all_allies`）は `ally_targets`。`allies` は味方の表示名（主人公と仲間）。表に無い語は触らない。
    """
    reach = ENEMY_TARGET_TYPES.get(target_type)
    if reach is not None:
        return enemy_targets(targets, opponents, narration, everyone=(reach == "all"))
    reach = ALLY_TARGET_TYPES.get(target_type)
    if reach is None:
        return None
    if reach == "all":
        fallback = list(allies)
    else:
        fallback = [actor_name] if actor_name else []
    return ally_targets(targets, opponents, fallback)


def game_k(power):
    """power の列挙 → ゲームの素点の係数 k。知らない語は normal 扱い（黙って 0 にしない）。"""
    return GAME_K.get(power, GAME_K["normal"])


def _number(value, default):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return value if value == value else default      # NaN も読めない値として扱う


def _ramp(value, low, high, at_low, at_high):
    """`low`〜`high` の間を直線でつなぐ。外側は端の値。"""
    if high <= low or value <= low:
        return at_low
    if value >= high:
        return at_high
    return at_low + (at_high - at_low) * (value - low) / (high - low)


def level_gap(attacker_level, defender_level):
    """レベル差（攻める側 − 受け側）。読めなければ 0（＝適正扱い）。"""
    try:
        return int(attacker_level) - int(defender_level)
    except Exception:
        return 0


def level_multiplier(gap):
    """レベル差の倍率。攻める側が高いときだけ与ダメに掛かる（低い側は 1.0）。

    FAIR まで 1.0、ELITE で LEVEL_ELITE_MULT、OUTCLASS で LEVEL_OUTCLASS_MULT。間は直線。
    """
    if gap <= LEVEL_FAIR_GAP:
        return 1.0
    elite = max(1.0, LEVEL_ELITE_MULT / 100.0)
    outclass = max(elite, LEVEL_OUTCLASS_MULT / 100.0)
    if gap <= LEVEL_ELITE_GAP:
        return _ramp(gap, LEVEL_FAIR_GAP, LEVEL_ELITE_GAP, 1.0, elite)
    return _ramp(gap, LEVEL_ELITE_GAP, LEVEL_OUTCLASS_GAP, elite, outclass)


def hit_damage(entries, raw, defense, defender_max_hp,
               out_mult=1.0, in_mult=1.0,
               attacker_level=None, defender_level=None,
               enemy=False, bonus=0.0, enemy_percent=None):
    """1発の最終ダメージ。

    `entries` はその対象への `[(power, multiplier), ...]`（1手で同じ相手に複数乗ることがある）。
    `raw` はゲームがその対象に渡した素点で、`entries` の**最後**の裁きの値
    （ゲームは同じ相手の2本目で素点を上書きする）。そこから k で割り戻した基礎に、
    裁き1本ずつの k を掛けて r を作り、`multiplier × r × r ÷ (r + 防御)` を足し合わせる。
    `bonus` は基礎への上乗せ（仲間の武器。`ally_gear_bonus`）。
    `enemy` なら敵の一撃の強さ（`ENEMY_DAMAGE`。その敵を受け持つ MOD の率があれば `enemy_percent`）を掛ける。
    """
    entries = list(entries) or [("normal", 1)]
    raw = max(0.0, _number(raw, 0.0))
    defense = max(0.0, _number(defense, 0.0))
    base = raw / game_k(entries[-1][0]) + max(0.0, _number(bonus, 0.0))
    damage = 0.0
    for power, multiplier in entries:
        r = base * game_k(power)
        if r > 0:
            damage += _number(multiplier, 1.0) * r * r / (r + defense)
    damage *= level_multiplier(level_gap(attacker_level, defender_level))
    damage *= _number(out_mult, 1.0) * _number(in_mult, 1.0)
    if enemy:
        damage *= (ENEMY_DAMAGE if enemy_percent is None else enemy_percent) / 100.0
    defender_max_hp = _number(defender_max_hp, 0.0)
    if defender_max_hp > 0:
        damage = max(damage, defender_max_hp * MIN_FRACTION)
    return max(1, int(round(damage)))


def evasion_chance(defender_stat, attacker_stat, defender_level=None, attacker_level=None):
    """回避（敏捷）か見切り（判断）の率 [0, EVASION_CEILING]。能力値とレベルが読めなければ 0 として扱う。"""
    diff = _number(defender_stat, 0.0) - _number(attacker_stat, 0.0)
    stat = min(EVASION_STAT_CAP / 100.0, max(0.0, EVASION_PER_POINT / 100.0 * diff))
    gap = level_gap(defender_level, attacker_level)          # 正 ＝ 攻める側が格下
    if gap < 0 and not EVASION_UPHILL:
        gap = 0
    return max(0.0, min(EVASION_CEILING, stat + EVASION_PER_LEVEL / 100.0 * gap))


def evasion_outcome(roll):
    """先に振った判定 `roll`（`(u_回避, u_見切り, 回避率, 見切り率)`）から結果を出す。

    "evade"（0）・"graze"（半分）・None（当たる）。攻撃の重さでは変えない。
    """
    u_evade, u_graze, evade, graze = roll
    if u_evade < evade:
        return "evade"
    if u_graze < graze:
        return "graze"
    return None


# 審判に伝える文。ほかの言語の文は lang/ の表から審判のプロンプトの言語で引く。
EVASION_WORDS = {"evade": i18n.mark("身のこなしで完全にかわす（傷を負わない）"),
                 # 「見切って」と書いた版では、審判が完全にかわした描写にした（傷は入っていた。VERIFICATION.md §3.77）
                 "graze": i18n.mark("当たるが、急所を外して浅い傷で済む（かわしはしない。傷は負う）")}
# 1人ぶんの行の形（`{name}` と `{words}` を埋める）。
EVASION_LINE = i18n.mark("- {name}: この手番に受ける攻撃は{words}")


def evasion_hint(name, roll, lang=None):
    """1人ぶんの審判への指示。何も起きなければ None。

    `lang` は審判のプロンプトの言語。省けば日本語の文（前の版と同じ答え）。表に無い言語は英語の文。
    """
    outcome = evasion_outcome(roll)
    if outcome is None:
        return None
    lang = lang or "ja"
    return t(EVASION_LINE, _lang=lang).format(
        name=name, words=t(EVASION_WORDS[outcome], _lang=lang))


# 審判のプロンプトの目印（手番の者の名前入り。`output_data` の実記録の文面）。回避の文はこれを含む送信にだけ足す。
NPC_TURN_MARKER = "である'{}'の行動ターン"
PLAYER_TURN_MARKER = "今、プレイヤーである{}は"
# 言語ごとの目印（日本語の行は上の定数）。英語は英語の審判のプロンプトの実物の文面
# （`referee_npc` の「It is now the action turn of '<名前>', who belongs to …」と、
# `referee_player_attack_new_new` の「Right now, the player <名前> has used the skill …」）から写した。
# 名前を埋める目印で地図に相手が無いので、窓口に載せず言語ごとの表のまま `t.pick` で引く（TECH.md §5.18）。
NPC_TURN_MARKERS = {"ja": NPC_TURN_MARKER, "en": "It is now the action turn of '{}'"}
PLAYER_TURN_MARKERS = {"ja": PLAYER_TURN_MARKER, "en": "Right now, the player {} "}

# 見出しと前置き。英語の表の見出しの形は英語の審判のプロンプトの【Caution】などに揃えた。
EVASION_HEADER = i18n.mark("【回避の判定（ゲームが確定済み。必ずこのとおりに描写する）】\n"
                           "この手番の攻撃の対象になった者のうち、次の者は攻撃をかわすか浅い傷で済ませる。"
                           "対象に選ぶかどうかはいつもどおり判断してよい。")


def tell_evasion(p, hints):
    """プロンプト `p`（窓口 `prompts` の `Prompt`）に、回避の判定 `hints`（目印 → 文）を足す。足した目印の並びを返す。

    目印を含む送信だけ、末尾の本文（空でない本文のうち最後の物。役は問わない）に空行1つで続ける。
    その文がもう末尾の本文に在れば足さない（再送で二重にしない）。
    前の版の `llm.wrap_outgoing` の書き換えと同じ当て方（あちらも空でない本文だけを並べて渡していた）。
    """
    told = []
    for marker, hint in list(hints.items()):
        filled = [index for index in range(len(p.messages)) if p.content(index)]
        if not filled:
            break
        last = filled[-1]
        if any(marker in p.content(index) for index in filled) and hint not in p.content(last):
            p.set(last, p.content(last) + "\n\n" + hint)
            told.append(marker)
    return told


def ally_gear_bonus(ability, weapon, percent=None):
    """仲間の武器の上乗せ（素点の基礎＝k を掛ける前の値へ足す）。

    プレイヤーと同じ 2×√(能力 × 武器) に率（`ALLY_GEAR_PERCENT`）を掛ける。
    能力は物理なら attack_power、魔法なら magic_power。読めなければ 0（ゲームのまま）。
    """
    rate = (ALLY_GEAR_PERCENT if percent is None else percent) / 100.0
    ability, weapon = _number(ability, 0.0), _number(weapon, 0.0)
    if ability <= 0 or weapon <= 0 or rate <= 0:
        return 0.0
    return 2.0 * math.sqrt(ability * weapon) * rate


def level_factor(level):
    """ゲームのレベル係数 m = (レベル + 5) ÷ 5（GAME.md §2.10.4）。"""
    return (_number(level, 0.0) + 5.0) / 5.0


def game_max_hp(constitution, level):
    """ゲームの式どおりの max_hp（耐久 × 4 × m）。読めなければ None。"""
    constitution = _number(constitution, None)
    if constitution is None or constitution <= 0 or _number(level, None) is None:
        return None
    return constitution * 4.0 * level_factor(level)


def scaled_hp(hp, constitution, level, percent=None):
    """敵の HP を「敵の体力」の率で伸ばした値。掛けない（掛け済み・読めない・100%）なら None。

    `hp` がゲームの式どおりのときだけ掛ける。掛けた後は式から外れるので二度掛けにならない
    （戦闘中のセーブから読み直した敵も同じ判定で素通りする）。
    """
    percent = ENEMY_HP if percent is None else percent
    hp = _number(hp, None)
    expected = game_max_hp(constitution, level)
    if hp is None or hp <= 0 or expected is None or percent == 100:
        return None
    if abs(hp - expected) > HP_FORMULA_SLACK:
        return None
    return max(1, int(round(hp * percent / 100.0)))


def gear_defense(defense, gear=None, percent=None):
    """受け側の防御。本体が渡した値（仲間は `get_npc_defense`）に装備の防御力 × 率を足す。"""
    rate = (ALLY_GEAR_PERCENT if percent is None else percent) / 100.0
    try:
        gear = float(gear)
        base = float(defense)
    except (TypeError, ValueError):
        return defense
    if gear <= 0 or rate <= 0:
        return defense
    return base + gear * rate


def per_turn_amount(max_hp, power, intensity):
    """毎ターンの継続効果の点数。intensity 3 を等倍に、1〜5 で 2/3〜4/3 倍。"""
    band = PER_TURN_BANDS.get(power, PER_TURN_BANDS["normal"]) / 100.0
    try:
        scale = (2.0 + max(1, min(5, int(intensity)))) / 5.0
    except Exception:
        scale = 1.0
    return max(1, int(round(max_hp * band * scale)))


def read_field(holder, name, default=None):
    """辞書でも pydantic のモデルでも同じように読む。"""
    if holder is None:
        return default
    if isinstance(holder, dict):
        return holder.get(name, default)
    return getattr(holder, name, default)


def status_extra(effect, targets):
    """`text_status` の効果1件 → 復元に使う形（`extract_extras` の status）。"""
    per_turn = []
    for tick in read_field(effect, "effects_per_turn") or []:
        tick_kind = read_field(tick, "type")
        if tick_kind in ("instant_damage", "instant_heal"):
            per_turn.append((tick_kind, str(read_field(tick, "power", "normal"))))
    return {"kind": "status", "targets": targets,
            "status_name": str(read_field(effect, "status_name", "")),
            "per_turn": per_turn,
            "intensity": read_field(effect, "intensity", 3),
            "duration": read_field(effect, "duration", 3)}


def extract_extras(referee_response):
    """審判の生の戻りから、変換が捨てる効果を抜き出す。

    戻りは `[{"kind": "status", "targets": [...], "status_name": ...,
    "per_turn": [(種別, power), ...], "intensity": n, "duration": n}, ...]` と
    `[{"kind": "attribute", "targets": [...], "type": "enhancement"|"reduction",
    "attribute_type": "str".., "power": ...}]` の混在リスト。
    読めない項目は黙って飛ばす（復元は上乗せであって、失敗しても素の戦闘は動く）。
    """
    found = []
    effects = read_field(referee_response, "additional_effects") or []
    if not isinstance(effects, (list, tuple)):
        return found
    for effect in effects:
        kind = read_field(effect, "type")
        targets = read_field(effect, "target") or []
        if isinstance(targets, str):
            targets = [targets]
        targets = [str(t) for t in targets]
        if kind == "text_status":
            found.append(status_extra(effect, targets))
        elif kind in ("enhancement", "reduction"):
            found.append({
                "kind": "attribute", "targets": targets, "type": kind,
                "attribute_type": str(read_field(effect, "attribute_type", "")),
                "power": str(read_field(effect, "power", "normal")),
            })
    return found


def skill_extras(skills, referee_response, skill=None):
    """使ったスキルの強化・弱体（`buff` / `debuff`）と状態異常を、`extract_extras` と同じ形で返す。

    `skills` は手番の者の `Character.skills`、`skill` は変換の引数のスキル。
    どの効果が誰に掛かったかは、ローダの `battle_effects.used_effects` で読む。
    強化・弱体の期限はスキルの `duration`（`"duration"` の鍵。無ければ呼び出し側が既定を使う）。
    """
    found = []
    for effect, targets in battle_effects.used_effects(skills, skill, referee_response):
        if effect.get("type") == "text_status":
            found.append(status_extra(effect, targets))
        if effect.get("type") not in ("buff", "debuff"):
            continue
        duration = effect.get("duration")
        found.append({
            "kind": "attribute", "targets": targets,
            "type": "enhancement" if effect["type"] == "buff" else "reduction",
            "attribute_type": str(effect.get("attribute_type", "")),
            "power": str(effect.get("power", "normal")),
            "duration": duration if isinstance(duration, int) and not isinstance(duration, bool)
            and duration > 0 else None,
        })
    return found


# 継続効果の説明に使う強さの語。画面では `308_` が「泥の浸食(毎ターン小ダメージ)」と添える。
# ほかの言語の語は lang/ の表から、書くときのプロンプトの言語で引く。
PER_TURN_LABELS = {"weak": i18n.mark("小", _ctx="毎ターンの強さ"), "normal": i18n.mark("中", _ctx="毎ターンの強さ"),
                   "strong": i18n.mark("大", _ctx="毎ターンの強さ"),
                   "very_strong": i18n.mark("特大", _ctx="毎ターンの強さ"),
                   "extreme": i18n.mark("極大", _ctx="毎ターンの強さ")}
# 1件の形（`{label}` を埋める。ダメージと回復）とつなぎの字。
PER_TURN_FORMS = {"instant_damage": i18n.mark("毎ターン{label}ダメージ"),
                  "instant_heal": i18n.mark("毎ターン{label}回復")}
PER_TURN_JOINER = i18n.mark("・", _ctx="毎ターンの効果のつなぎ")


def per_turn_description(per_turn, lang=None):
    """継続効果の帳簿 `[(種別, power), ...]` → 短い説明文。

    審判の `description` は「泥が足元から這い上がってくる」のような描写で、
    何が起きるかが読めない。
    数字は出さず「毎ターン小ダメージ」の粒度に留める（実数は毎巡の行で出る）。
    `lang` は書くときのプロンプトの言語。省けば日本語の文（前の版と同じ答え）。
    """
    lang = lang or "ja"
    parts = []
    for tick_kind, power in per_turn:
        label = t(PER_TURN_LABELS.get(power, PER_TURN_LABELS["normal"]), _ctx="毎ターンの強さ", _lang=lang)
        form = t(PER_TURN_FORMS["instant_damage" if tick_kind == "instant_damage" else "instant_heal"], _lang=lang)
        parts.append(form.format(label=label))
    return t(PER_TURN_JOINER, _ctx="毎ターンの効果のつなぎ", _lang=lang).join(parts)


def attribute_recipe(kind, attribute_type, power, lang=None):
    """AttributeEffect 1件 → (状態異常の名前, 説明, 倍率の帳簿)。対象外は None。

    `lang` は書くときのプロンプトの言語。省けば日本語の名前と説明（前の版と同じ答え）。
    """
    lang = lang or "ja"
    side = ATTR_SIDE.get(attribute_type)
    if side is None or attribute_type not in ATTR_LABELS:
        return None
    label = t(ATTR_LABELS[attribute_type], _lang=lang)
    amount = ATTR_EFFECT_MULTS.get(power, ATTR_EFFECT_MULTS["normal"])
    helpful = (kind == "enhancement")
    name = label + t(ATTR_SUFFIXES["enhancement" if helpful else "reduction"], _ctx="能力の状態異常", _lang=lang)
    description = t(ATTR_DESCRIPTIONS[(side, helpful)], _lang=lang)
    if side == "out":
        mult = 1.0 + amount if helpful else 1.0 - amount
        book = {"out_mult": mult}
    else:
        mult = 1.0 - amount if helpful else 1.0 + amount
        book = {"in_mult": mult}
    # 説明は短く。画面では `308_` が「筋力低下(与えるダメージが減少)」と添える。
    return name, description, book


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, tag=LOG_TAG + ":")
    # 敵の体力と一撃に率を掛けている MOD として、ローダの窓口に登録する。特定の敵を受け持つ MOD（`339_` の刺客）は、
    # ここが居れば自分で体力を伸ばさず、窓口に率を答える（`combat.enemy_percent`）
    combat.declare(combat.ENEMY_SCALER, lambda _app, _holder: True, owner=OWNER, write=write)
    warn = ctx.warner(LOG_TAG)

    state = {
        # 開いている1手。{"actor_key","side","attacker","entries","plan"}。
        "action": None,
        # 防御の構え。{表示名: True}。自分の手番が来たら消える。
        "guards": {},
        # 復元した効果の帳簿。{(持ち主の鍵, 状態異常名): recipe}。鍵は `recipe_owner`
        "recipes": {},
        # get_npc_defense の直近の呼び出し（防御値 → 持ち主の照合用）。
        "last_defense": None,
        # 防御ボタンで流す先の記録（画面の spec を1戦闘1回だけ写す）。
        "input_spec_logged": False,
        # スキル一覧を組んでいる最中か（防御を差し込む場面の印）。
        "skill_screen": False,
        # 回避の判定。審判を呼ぶ前に対象になりうる全員ぶん振り、その者の1手で使う。
        # {"actor": 手番の者, "rolls": {帳簿の持ち主の鍵（`owner_key`）: (u_回避, u_見切り, 回避率, 見切り率)}}
        "evasion": None,
        # 審判へ足す文。{頼み文の目印: 文}。目印はその手番の者の名前を含む一文
        # （審判の送信は審判を呼んだのとは別のスレッドで走るので、スレッドでは見分けられない。実機）
        "hints": {},
        # 防御ボタンを押してから次のスキル一覧が出るまで。二度目の押下は捨てる
        "guard_pending": False,
        # 防御ボタンの手番の者。その手のダメージは入れない（審判が敵の攻撃を描いて、
        # そのダメージを主人公の手の結果として出すことがある。VERIFICATION.md §3.77）
        "guard_turn": None,
        # 自由入力で動いている者（`watch_referee`）。その手が仲間に当たる分は書いたとおりに当てる
        "free_turn": None,
        # 1手の終わりに画面へ出す行（地の文の後ろ、`308_` の数字の前に付く）
        "notes": [],
        # 閉じた直後の1手の味方側の被弾。{"at": 時刻, "evaded": 全部かわしたか}。
        # 揺れが1手を閉じた後に来ても見分けられるように残す
        "last_ally_hits": None,
    }

    screen = ui.Screen(ctx, write, tag=LOG_TAG, mark=MARK)

    # ------------------------------------------------------------ 面々
    def enemy_dict(app):
        found = getattr(app, "current_enemy_dict", None)
        return found if isinstance(found, dict) else None

    def combatants(app):
        """[(side, key, 表示名, 持ち主)]。308_ と同じ読み方。"""
        found = []
        enemies = enemy_dict(app)
        if enemies:
            for key, holder in list(enemies.items()):
                name = frames.attr(holder, "name", None) or str(key)
                found.append((ENEMY_SIDE, str(key), str(name), holder))
        player = getattr(app, "player", None)
        if player is not None:
            name = frames.attr(player, "name", None) or ui.PLAYER_ID
            found.append((ALLY_SIDE, ui.PLAYER_ID, str(name), player))
        try:
            member_ids = ui.party_member_ids(app)
        except Exception:
            member_ids = []
        for member_id in member_ids:
            member = ui.character_of(app, member_id)
            if member is None:
                continue
            name = frames.attr(member, "name", None) or str(member_id)
            found.append((ALLY_SIDE, str(member_id), str(name), member))
        return found

    def label_of(side, key, name):
        """文に出す名前。同じ名前の敵が並ぶと、ゲームの画面も審判の文も連番付きの鍵（`<名前>2`）で呼ぶ。"""
        return key if side == ENEMY_SIDE and name and key.startswith(name) else name

    def shown_name(app, holder, fallback):
        """戦闘に居る `holder` の、文に出す名前。居なければ `fallback`。"""
        for side, key, display, found in combatants(app):
            if found is holder:
                return label_of(side, key, display)
        return fallback

    def holders_named(app, name):
        """表示名で持ち主を引く。同名の敵が並ぶことがあるので複数返す。"""
        name = str(name)
        found = []
        for _side, key, display, holder in combatants(app):
            if display == name or key == name:
                found.append(holder)
        return found

    def actor_holder(app, character_key, character_side):
        """1手の主。敵は `current_enemy_dict` の鍵、味方は名前で引く。"""
        if character_side == GAME_ENEMY_SIDE:
            enemies = enemy_dict(app)
            if enemies is not None:
                return enemies.get(character_key)
            return None
        for _side, _key, display, holder in combatants(app):
            if display == str(character_key):
                return holder
        return None

    def max_hp_of(holder):
        value = frames.attr(holder, "max_hp", None)
        if not frames.is_number(value) or value <= 0:
            value = frames.attr(holder, "current_hp", None)
        if not frames.is_number(value) or value <= 0:
            return None
        return float(value)

    def ability_of(holder, category):
        """素点の能力側。物理は attack_power、魔法は magic_power（ゲームの素点と同じ。GAME.md §2.10.4）。"""
        name = "magic_power" if category == "magical" else "attack_power"
        value = frames.attr(holder, name, None)
        return float(value) if frames.is_number(value) and value > 0 else None

    def name_of(holder, fallback="?"):
        name = frames.attr(holder, "name", None)
        return str(name) if name else str(fallback)

    # ------------------------------------------------------------ 状態異常
    def status_dict(holder):
        found = frames.attr(holder, "status", None)
        return found if isinstance(found, dict) else None

    def add_status(holder, name, description, duration):
        """ゲーム自身の入れ物（`Character.status`）へ同じ形で書く。

        審判由来の状態異常と同じ形・同じ場所なので、期限の減算も削除も
        ゲームに任せられる（GAME.md §2.10.2 の実測の形）。
        """
        statuses = status_dict(holder)
        if statuses is None:
            return False
        statuses[str(name)] = {"status_name": str(name),
                               "description": str(description),
                               "duration": int(duration)}
        return True

    def owner_key(side, display, holder):
        """帳簿の持ち主の鍵。敵は個体ごと、味方は表示名。

        敵の `Character.name` には連番が付かず、同名の敵が並ぶ（GAME.md §2.10）。
        名前で鍵を付けると、片方に付いた倍率がもう片方にも掛かり、
        もう片方の手番で帳簿ごと消える。
        味方は人名が世界で1つなので名前のまま（戦闘をまたいで残る状態異常の帳簿を、
        実体が作り直されても引き継ぐ）。
        """
        return (side, id(holder)) if side == ENEMY_SIDE else (side, display)

    def recipe_owner(app, holder):
        """戦闘に居る `holder` の帳簿の鍵。居なければ None。"""
        if holder is None:
            return None
        for side, _key, display, found in combatants(app):
            if found is holder:
                return owner_key(side, display, found)
        return None

    def status_mults(app, holder):
        """`holder` にいま乗っている倍率（与える側, 受ける側）。"""
        out_mult, in_mult = 1.0, 1.0
        owner = recipe_owner(app, holder)
        statuses = status_dict(holder)
        if owner is None or statuses is None:
            return out_mult, in_mult
        for (target, status_name), recipe in state["recipes"].items():
            # 状態異常が持ち主にもう無い帳簿は掛けない（帳簿を落とすのは次の期限の減算なので、
            # 見ないと期限0で消えた上げ下げが次の番まで、味方なら次の戦闘まで効き続けた）
            if target != owner or status_name not in statuses:
                continue
            out_mult *= recipe.get("out_mult", 1.0)
            in_mult *= recipe.get("in_mult", 1.0)
        return out_mult, in_mult

    def active_recipes(app, holder):
        """持ち主の status に残っている帳簿だけを返す。消えた分は落とす。"""
        statuses = status_dict(holder)
        owner = recipe_owner(app, holder)
        if statuses is None or owner is None:
            return []
        found, dead = [], []
        for key, recipe in state["recipes"].items():
            if key[0] != owner:
                continue
            if key[1] in statuses:
                found.append((key, recipe))
            else:
                dead.append(key)
        for key in dead:
            del state["recipes"][key]
        return found

    def describe_restored_statuses(app):
        """帳簿にある継続効果の `description` を短い説明文に書き換える。

        `text_status` はゲームが `resolve_battle_effect` の中で `status` へ書く
        （`convert_...` の時点ではまだ無い）ので、その直後に当てる。
        `308_` の報告は `handle_battle_situation` の外側なので、書き換え後の文が出る。
        """
        holders = {owner_key(side, display, holder): holder
                   for side, _key, display, holder in combatants(app)}
        lang = llm.prompt_language()
        for (owner, status_name), recipe in list(state["recipes"].items()):
            if not recipe.get("per_turn") or owner not in holders:
                continue
            statuses = status_dict(holders[owner])
            entry = statuses.get(status_name) if statuses else None
            if isinstance(entry, dict):
                entry["description"] = per_turn_description(recipe["per_turn"], lang)

    def say(app, text):
        try:
            app.add_text(text)
        except Exception:
            ctx.log_exc("battle tactics: add_text failed")

    # ------------------------------------------------------------ 回避
    def ability(holder, key):
        scores = frames.attr(holder, "ability_scores", None)
        return scores.get(key) if isinstance(scores, dict) else None

    def prepare_evasion(actor, marker, lang=None):
        """審判を呼ぶ前に、`actor` の攻撃の対象になりうる全員の回避・見切りを振る。

        結果は審判への文（`state["hints"][marker]`）と、その手のダメージ（`state["evasion"]`）の両方に使う。
        `marker` はその審判のプロンプトにだけある一文（手番の者の名前入り）。`lang` は審判のプロンプトの言語。
        味方は `EVASION`、敵は `ENEMY_EVASION` が ON のときだけ振る。
        """
        state["evasion"] = None
        app = ui.find_app()
        if app is None or actor is None:
            return
        enemies = list((enemy_dict(app) or {}).values())
        actor_is_enemy = any(holder is actor for holder in enemies)
        if actor_is_enemy and not EVASION:
            return
        if not actor_is_enemy and not ENEMY_EVASION:
            return
        wanted = ALLY_SIDE if actor_is_enemy else ENEMY_SIDE
        rolls, labels, lines = {}, {}, []
        for side, key, name, holder in combatants(app):
            # 敵は1体ずつ振る（名前で持つと、同じ名前の敵が1つの判定を分け合う）
            owner = owner_key(side, name, holder)
            if side != wanted or owner in rolls:
                continue
            level, own = frames.attr(holder, "experience_level", None), frames.attr(actor, "experience_level", None)
            roll = (_RNG.random(), _RNG.random(),
                    evasion_chance(ability(holder, "dexterity"), ability(actor, "dexterity"), level, own),
                    evasion_chance(ability(holder, "wisdom"), ability(actor, "wisdom"), level, own))
            rolls[owner], labels[owner] = roll, label_of(side, key, name)
            line = evasion_hint(labels[owner], roll, lang)
            if line:
                lines.append(line)
        state["evasion"] = {"actor": actor, "rolls": rolls}
        if lines and marker:
            state["hints"][marker] = t(EVASION_HEADER, _lang=lang or "ja") + "\n" + "\n".join(lines)
        if rolls:
            # 誰もかわさない回も書く（書かないと「振って外れた」と「振っていない」が見分けられない）
            write("evasion rolled for {}'s turn: {}{}".format(name_of(actor), "; ".join(
                "{} evade {:.0%} graze {:.0%}".format(labels[o], r[2], r[3]) for o, r in rolls.items()),
                "" if lines else " (nobody dodges)"))

    def evasion_for(app, attacker, holder, defender_name):
        """この手の攻め手に振ってあった、受け側の判定。無ければ None。"""
        evasion = state["evasion"]
        if not evasion or evasion["actor"] is not attacker:
            return None
        return evasion["rolls"].get(recipe_owner(app, holder) or (ALLY_SIDE, defender_name))

    def backlash_of(app, action, attacker, holder):
        """味方側の手が味方に当たった分か。自分なら `"self"`、仲間なら `"ally"`、違えば None。

        自由入力で仲間へ向けた手は数えない（プレイヤーが書いた手なので、そのまま当てる）。
        """
        if action["side"] != ALLY_SIDE or attacker is None or holder is None:
            return None
        if holder is attacker:
            return "self"
        if state["free_turn"] is attacker:
            return None
        return "ally" if any(side == ALLY_SIDE and found is holder
                             for side, _key, _name, found in combatants(app)) else None

    # ------------------------------------------------------------ 1手の文脈
    def open_action(app, character_key, character_side):
        side = ENEMY_SIDE if character_side == GAME_ENEMY_SIDE else ALLY_SIDE
        attacker = actor_holder(app, character_key, character_side)
        actor_name = name_of(attacker, character_key)
        # 構えは「武装済み」のものだけ、自分の手番が来たら終わる。
        # 立てたばかり（未武装）の構えはこの手そのもの。
        # ここで消すと、構えた手自身に食われて次の敵の手を守れない（VERIFICATION_LOG.md §2.70）。
        guard = state["guards"].get(actor_name)
        if guard is not None and guard.get("armed"):
            del state["guards"][actor_name]
            write("guard ended: {} acted".format(actor_name))
        state["action"] = {"app": app, "actor_key": str(character_key),
                           "side": side, "attacker": attacker,
                           "actor_name": actor_name,
                           "entries": {}, "categories": {}, "plan": {}}

    def close_action():
        action = state["action"]
        state["action"] = None
        state["last_defense"] = None
        if action is not None and action.get("ally_hits"):
            state["last_ally_hits"] = {"at": time.monotonic(),
                                       "evaded": all(action["ally_hits"])}
        # 回避の行は地の文の後ろに出す（ダメージの計算中に言うと地の文より先に出る）
        notes, state["notes"] = state["notes"], []
        if action is not None and notes:
            say(action["app"], "\n".join(notes))
        if action is not None and state["evasion"] and state["evasion"]["actor"] is action["attacker"]:
            state["evasion"] = None
        if action is not None and state["guard_turn"] is not None and state["guard_turn"] is action["attacker"]:
            state["guard_turn"] = None
        if action is not None and state["free_turn"] is not None and state["free_turn"] is action["attacker"]:
            state["free_turn"] = None
        # 構えを立てた手が閉じた。ここから次の自分の手まで構えが生きる。
        if action is not None:
            guard = state["guards"].get(action["actor_name"])
            if guard is not None and not guard.get("armed"):
                guard["armed"] = True
                write("guard armed: {} (until their next action)".format(
                    action["actor_name"]))

    def register_plan(battle_action, effect):
        """`calculate_battle_effect` の入出力から、素点 → 対象の照合表を作る。"""
        action = state["action"]
        if action is None:
            return
        entries, categories = {}, {}
        for entry in read_field(battle_action, "instant_damage") or []:
            target = read_field(entry, "target")
            if target is None:
                continue
            entries.setdefault(str(target), []).append(
                (str(read_field(entry, "power", "normal")),
                 read_field(entry, "multiplier", 1)))
            # 素点は最後の裁きのもの（ゲームが上書きする）なので、分類も最後のものを残す
            categories[str(target)] = str(read_field(entry, "category", "physical"))
        action["entries"] = entries
        action["categories"] = categories
        plan = {}
        if isinstance(effect, (list, tuple)) and effect:
            first = effect[0]
            if isinstance(first, dict):
                for target, raw in first.items():
                    if frames.is_number(raw):
                        plan[str(target)] = raw
        action["plan"] = plan

    def find_defender(app, raw, defense):
        """`get_instant_damage(素点, 防御)` の受け側を特定する。

        1手の照合表（素点 → 対象）を第一に、
        直前の `get_npc_defense` の持ち主（防御値が一致すれば確実）で裏を取る。
        どちらでも決まらなければ None ＝ 素通し。
        """
        action = state["action"]
        if action is None:
            return None, None
        last = state["last_defense"]
        # 防御値を聞くのは1発ごと（GAME.md §2.10.2）なので、読んだら消す。
        # 残すと、同じ手の後の1発（防具の値で来る主人公の被弾）が偶然同じ値のとき前の持ち主に当たる
        state["last_defense"] = None
        if last is not None and last[1] == defense:
            # 直前に防御値を聞かれた者が受け側（敵被弾の経路。GAME.md §2.10.2）。
            # 素点の照合が取れればその対象名、取れなくても持ち主は確かなので通す。
            holder = last[0]
            for target, value in list(action["plan"].items()):
                if value == raw:
                    del action["plan"][target]
                    return target, holder
            return name_of(holder), holder
        # 防御の裏が取れないとき（味方被弾は防具の値で来る。GAME.md §2.10.2）は
        # 素点の照合だけで決める。
        for target, value in list(action["plan"].items()):
            if value == raw:
                del action["plan"][target]
                holders = holders_named(app, target)
                return target, holders[0] if holders else None
        return None, None

    # ================================================================ 圧縮
    # 1手・1手の効果・戦闘の始まりはローダの窓口 `battles` に前後の処理として預ける（TECH.md §3.3.21）。
    # 前後の処理の例外は窓口が握って modloader.log と write に残し、ほかの処理と orig は続く。
    def action_before(call):
        # 1手の主は窓口が引数（名前でも位置でも）から読んだ値。ここでは読むだけ。
        open_action(call.app, call.character_key, call.character_side)

    def action_after(call):
        # 本体が投げても1手は必ず閉じる（always=True）。閉じないと古い `state["action"]` が残って
        # 手の外で呼ばれた `get_instant_damage` まで圧縮し、立てた構えも武装されない。
        close_action()

    battles.on(OWNER, ctx, (battles.ACTION,), before=action_before, after=action_after, always=True,
               write=write)

    @ctx.wrap("__main__:BattlePhaseManager.calculate_battle_effect",
              required=False, safe=True)
    def calculate_battle_effect(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            register_plan(frames.arg(args, kwargs, "battle_action", 0), result)
        except Exception:
            ctx.log_exc("battle tactics: cannot register the plan")
        return result

    @ctx.wrap("scripts.characters:Character.get_npc_defense",
              required=False, safe=True)
    def get_npc_defense(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        if state["action"] is not None:
            state["last_defense"] = (self, result)
        return result

    @ctx.wrap("scripts.functions:get_instant_damage", required=False, safe=True)
    def get_instant_damage(orig, *args, **kwargs):
        result = orig(*args, **kwargs)
        try:
            action = state["action"]
            if action is None:
                return result
            attack = frames.arg(args, kwargs, "attack", 0)
            defense = frames.arg(args, kwargs, "defense", 1)
            if not frames.is_number(attack):
                return result
            app = action["app"]
            target, holder = find_defender(app, attack, defense)
            if holder is None:
                if action["plan"]:
                    warn("unmatched",
                         "a damage roll did not match the plan (attack={}, "
                         "defense={}); left as is".format(attack, defense))
                return result
            defender_max = max_hp_of(holder)
            if defender_max is None:
                return result
            entries = action["entries"].get(target) or [("normal", 1)]
            attacker = action["attacker"]
            attacker_name = action["actor_name"]
            defender_name = name_of(holder, target)
            out_mult, _ = status_mults(app, attacker)
            _, in_mult = status_mults(app, holder)
            guard = state["guards"].get(defender_name)
            if guard:
                in_mult *= 1.0 - GUARD_CUT / 100.0
            attacker_level = frames.attr(attacker, "experience_level", None)
            defender_level = frames.attr(holder, "experience_level", None)
            player = getattr(app, "player", None)
            gear_note, bonus = "", 0.0
            if action["side"] == ALLY_SIDE and attacker is not None and attacker is not player:
                # 仲間の武器（窓口 `combat`。333_ が置く）。無ければゲームの素点のまま。
                # プレイヤーの武器はゲームが素点に入れている
                weapon = combat.attack(app, attacker)
                if weapon:
                    ability = ability_of(attacker, action["categories"].get(target))
                    bonus = ally_gear_bonus(ability, weapon)
                    gear_note += " weapon={:g}x{:g}".format(ability or 0, weapon)
            if holder is not player:
                # 仲間の防具（窓口 `combat`）。プレイヤーの防具は本体が渡す値に入っている
                gear = combat.defense(app, holder)
                if gear:
                    defense = gear_defense(defense, gear)
                    gear_note += " armor={:g}".format(gear)
            enemy = action["side"] == ENEMY_SIDE
            backlash = backlash_of(app, action, attacker, holder)
            enemy_pct = None
            if enemy:
                enemy_pct = combat.enemy_percent(combat.ENEMY_DAMAGE, app, attacker, ENEMY_DAMAGE)
            elif backlash:
                enemy_pct = ENEMY_DAMAGE
            final = hit_damage(entries, attack, defense, defender_max,
                               out_mult=out_mult, in_mult=in_mult,
                               attacker_level=attacker_level,
                               defender_level=defender_level,
                               enemy=enemy or bool(backlash), bonus=bonus, enemy_percent=enemy_pct)
            if backlash == "self":
                hp = frames.attr(holder, "current_hp", None)
                if frames.is_number(hp):
                    final = max(0, min(final, int(hp) - 1))
            guard_turn = state["guard_turn"] is not None and attacker is state["guard_turn"]
            if guard_turn:
                final = 0
                gear_note += " GUARD-TURN"
            roll = None if guard_turn else evasion_for(app, attacker, holder, defender_name)
            dodge = evasion_outcome(roll) if roll else None
            if dodge == "evade":
                final = 0
                state["notes"].append(t("（{name}は攻撃をかわした）",
                                        name=shown_name(app, holder, defender_name)))
                gear_note += " EVADED"
            elif dodge == "graze":
                final = max(1, int(round(final * GRAZE_KEEP)))
                state["notes"].append(t("（{name}は攻撃を見切り、傷を浅くした）",
                                        name=shown_name(app, holder, defender_name)))
                gear_note += " grazed"
            if enemy:
                # 敵の手の味方側の被弾。かわしたかを揺れの判断に使う（`shake_window` の包み）
                action.setdefault("ally_hits", []).append(dodge == "evade")
            write("hit: {} -> {} {} raw={:g} def={:g} vanilla={} lv={}->{} "
                  "final={} ({:.0%} of {}){}{}{}".format(
                      attacker_name, defender_name,
                      "+".join("{}x{}".format(p, m) for p, m in entries),
                      attack, _number(defense, 0.0), result,
                      attacker_level if attacker_level is not None else "?",
                      defender_level if defender_level is not None else "?",
                      final, final / defender_max, int(defender_max),
                      " {} x{:g}%".format("enemy" if enemy else "backlash-" + backlash, enemy_pct)
                      if enemy or backlash else "",
                      (" guard" if guard else "") + gear_note,
                      "" if out_mult == 1.0 and in_mult == 1.0 else
                      " mults=({:.2f},{:.2f})".format(out_mult, in_mult)))
            return final
        except Exception:
            ctx.log_exc("battle tactics: compression failed; vanilla damage")
            return result

    # ================================================================ 復元
    @ctx.wrap("__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict",
              required=False, safe=True)
    def convert_llm_output_to_instruction_dict(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        if not RESTORE_EFFECTS:
            return result
        try:
            # (actor, skill, referee_response)。受け取った形のまま渡し、ここでは読むだけ。
            actor = frames.arg(args, kwargs, "actor", 0)
            referee_response = frames.arg(args, kwargs, "referee_response", 2)
            app = getattr(self, "app", None) or ui.find_app()
            extras = extract_extras(referee_response) + skill_extras(
                frames.attr(actor, "skills", None), referee_response, frames.arg(args, kwargs, "skill", 1))
            # 同じ名前が2つあるときに効果のある方を残すため、毎ターンの効果の無いものから見る
            for extra in sorted(extras, key=lambda extra: bool(extra.get("per_turn"))):
                if extra["kind"] == "status":
                    if not extra["status_name"]:
                        continue
                    for target in extra["targets"]:
                        for holder in holders_named(app, target):
                            owner = recipe_owner(app, holder)
                            if owner is None:
                                continue
                            if not extra["per_turn"]:
                                # 効果の無い同じ名前で付き直した。前の毎ターンの効果は終わらせる
                                # （能力の増減の帳簿は残す。審判が名前だけをなぞって付け直すことがある）
                                old = state["recipes"].get((owner, extra["status_name"]))
                                if old is not None and old.get("per_turn"):
                                    del state["recipes"][(owner, extra["status_name"])]
                                    write("per-turn effects ended: {!r} on {} was put on again without them".format(
                                        extra["status_name"], name_of(holder, target)))
                                continue
                            state["recipes"][(owner, extra["status_name"])] = {
                                "per_turn": extra["per_turn"],
                                "intensity": extra["intensity"]}
                            write("restored per-turn effects: {!r} on {} {}x{}"
                                  .format(extra["status_name"], name_of(holder, target),
                                          extra["per_turn"], extra["intensity"]))
                elif extra["kind"] == "attribute":
                    recipe = attribute_recipe(extra["type"],
                                              extra["attribute_type"],
                                              extra["power"], llm.prompt_language())
                    if recipe is None:
                        continue
                    name, description, book = recipe
                    for target in extra["targets"]:
                        for holder in holders_named(app, target):
                            owner = recipe_owner(app, holder)
                            if owner is None or not add_status(
                                    holder, name, description,
                                    extra.get("duration") or ATTR_DURATION):
                                continue
                            battle_effects.mark_boon(app, holder, name, extra["type"] == "enhancement")
                            state["recipes"][(owner, name)] = book
                            # 画面の行は出さない。付与は `308_` が status の差で
                            # 「名前(効果) が付いた」と出す（審判由来と同じ扱い）。
                            write("restored attribute effect: {!r} on {} ({})"
                                  .format(name, name_of(holder, target), book))
        except Exception:
            ctx.log_exc("battle tactics: cannot restore the referee's effects")
        return result

    def effect_after(call):
        if RESTORE_EFFECTS:
            describe_restored_statuses(call.app)

    battles.on(OWNER, ctx, (battles.EFFECT,), after=effect_after, write=write)

    def shake_verdict():
        """画面の揺れを止めるか。(止めるか, どこで判断したか)。

        敵の手で味方側の被弾が全部かわした回だけ止める。見切り（傷あり）と被弾は揺らす。
        ゲームがどの時点で揺らすかは測っていないので、1手の中と、閉じた直後
        （`SHAKE_AFTER_ACTION` 秒）の両方を見る。
        """
        action = state["action"]
        if action is not None:
            hits = action.get("ally_hits")
            if not hits:
                return False, "in the action, no ally hit yet"
            return all(hits), "in the action"
        last = state["last_ally_hits"]
        if last is not None and time.monotonic() - last["at"] <= SHAKE_AFTER_ACTION:
            return last["evaded"], "just after the action"
        return False, "no recent ally hit"

    @ctx.wrap("scripts.hud.new_hud:InstanTaleHUD.shake_window",
              required=False, safe=True)
    def shake_window(orig, self, *args, **kwargs):
        """回避した手では画面を揺らさない（攻撃が当たっていないので）。"""
        try:
            skip, where = shake_verdict() if EVASION else (False, "evasion off")
            write("shake: {} ({}) from {}".format(
                "skipped, all evaded" if skip else "passed", where, frames.caller(depth=6)))
            if skip:
                return None
        except Exception:
            ctx.log_exc("battle tactics: cannot judge the shake")
        return orig(self, *args, **kwargs)

    @ctx.wrap("__main__:BattlePhaseManager.reduce_status_turns_and_log",
              required=False, safe=True)
    def reduce_status_turns_and_log(orig, self, *args, **kwargs):
        # 元の減算より先に適用する。
        # 内側（先に適用済み）の `308_` がこの回の報告で数字を出してくれる。
        character = frames.arg(args, kwargs, "character", 0)
        if RESTORE_EFFECTS and character is not None:
            try:
                max_hp = max_hp_of(character)
                name = name_of(character)
                app = getattr(self, "app", None) or ui.find_app()
                for (_owner, status_name), recipe in active_recipes(app, character):
                    per_turn = recipe.get("per_turn")
                    if not per_turn or max_hp is None:
                        continue
                    for tick_kind, power in per_turn:
                        amount = per_turn_amount(max_hp, power,
                                                 recipe.get("intensity", 3))
                        hp = frames.attr(character, "current_hp", None)
                        # 倒れた者は動かさない。下の max(1, ...) や回復が体力0を1以上へ戻してしまう
                        # （ローダの毒刃・再生も同じく除外する）
                        if not frames.is_number(hp) or hp <= 0:
                            continue
                        if tick_kind == "instant_damage":
                            # 継続ダメージでは死なない。HP 1 で止める。
                            new_hp = max(1, hp - amount)
                        else:
                            # `max_hp_of` は float を返すので、上限に当たった回に
                            # `1560.0` のような float が HUD とセーブへ漏れる。整数に戻す。
                            new_hp = int(min(max_hp, hp + amount))
                        if new_hp != hp:
                            # 出どころを控えてから動かす。
                            # 画面の行（308_）が「泥の浸食 で 29 の
                            # ダメージ」と言えるように（ui.note_damage）。
                            try:
                                ui.note_damage(name, abs(new_hp - hp),
                                               status_name)
                            except Exception:
                                pass
                            character.current_hp = new_hp
                            write("per-turn {}: {!r} on {} {} -> {}".format(
                                tick_kind, status_name, name, hp, new_hp))
            except Exception:
                ctx.log_exc("battle tactics: per-turn effects failed")
        return orig(self, *args, **kwargs)

    # ================================================================ 防御
    def begin_guard(app, holder, source):
        name = name_of(holder)
        fresh = state["guards"].get(name) is None
        # 既に構えていても未武装で立て直す。
        # 連続で防御した場合、前の構えは自分の手番（今の手）で消えるのが筋で、
        # この手の構えが改めて次の手まで生きる。
        state["guards"][name] = {"armed": False}
        if not fresh:
            write("guard refreshed: {} ({})".format(name, source))
            return
        lang = llm.prompt_language()
        status_name = t(GUARD_STATUS_NAME, _lang=lang)
        if add_status(holder, status_name, t(GUARD_STATUS_DESCRIPTION, _lang=lang), 1):
            battle_effects.mark_boon(app, holder, status_name)
        write("guard begins: {} ({})".format(name, source))
        say(app, t("（{name}は防御の構えを取った。次の行動まで受けるダメージが減る）", name=name))

    def skill_record(skill, actor):
        """スキル（名前か表の1件）→ 表の1件（`effects` を持つ辞書）。読めなければ None。"""
        if isinstance(skill, dict) and isinstance(skill.get("effects"), list):
            return skill
        name = read_field(skill, "name", None) if not isinstance(skill, str) else skill
        skills = frames.attr(actor, "skills", None)
        if not isinstance(name, str) or not isinstance(skills, dict):
            return None
        found = skills.get(name)
        return found if isinstance(found, dict) and isinstance(found.get("effects"), list) else None

    def target_type_of(record, effect_id):
        """表の1件と `effect_id`（1 始まり）→ その効果の `target_type`。読めなければ None。"""
        try:
            effect = record["effects"][int(effect_id) - 1]
        except (TypeError, ValueError, IndexError, KeyError):
            return None
        return effect.get("target_type") if isinstance(effect, dict) else None

    def keep_targets_on_side(result, actor, actor_name, enemies, side, skill):
        """味方側の手の効果の対象を、効果の `target_type` に合う側へ揃える。

        ゲームが審判の戻りを変換する前に書き換える。`skill` はスキルの名前か表の1件。
        通常攻撃はどの効果も `single_enemy` として扱い、ほかは表の `target_type` を引く。
        スキルが読めなければ触らない。
        敵の手番は触らない（地の文が敵の被弾を語る戻りもあり、味方へ移すと食い違う。GAME.md §2.10.1）。
        """
        if result is None or skill is None or not isinstance(enemies, dict) or not enemies:
            return
        if side == GAME_ENEMY_SIDE or any(holder is actor for holder in enemies.values()):
            return
        skill_name = skill if isinstance(skill, str) else read_field(skill, "name", "?")
        record = None
        # 仲間の手の戻りの `skill` は世界の言語のスキル名（英語の世界は Normal Attack）
        if skill_name not in i18n.game_forms(BASIC_ATTACK_SKILL):
            record = skill_record(skill, actor)
            if record is None:
                return
        alive, fallen = [], []
        for key, holder in list(enemies.items()):
            hp = frames.attr(holder, "current_hp", None)
            down = frames.is_number(hp) and hp <= 0
            (fallen if down else alive).append((str(key), name_of(holder, key)))
        actor_name = actor_name or name_of(actor)
        narration = read_field(result, "narration", "")
        allies = None
        for entry in read_field(result, "skill_effects") or []:
            effect_id = read_field(entry, "effect_id")
            target_type = "single_enemy" if record is None else target_type_of(record, effect_id)
            if target_type == "all_allies" and allies is None:
                allies = [name for team, _key, name, _holder in combatants(ui.find_app())
                          if team == ALLY_SIDE]
            before = read_field(entry, "targets")
            after = effect_targets(before, target_type, alive + fallen, narration,
                                   actor_name, allies or ())
            if after is None:
                continue
            write_field(entry, "targets", after)
            write("target fixed: {}'s {} #{} ({}) at {} moved to {}".format(
                actor_name, skill_name, effect_id, target_type, list(before or []), after))

    def watch_referee(target, actor_index, command_index=None, name_index=None,
                      enemies_index=None, side_index=None, skill_index=None):
        """審判の呼び出しを包む。呼ぶ前に回避を振って頼み文へ足し、自由入力なら防御の言葉を拾う。

        引数は名前を付け替えずにそのまま渡す（キーワードで呼ばれても二重にならない）。
        プロンプトの目印は、NPC なら「である'<actor_name>'の行動ターン」、主人公なら
        「今、プレイヤーである<名前>は」（`output_data` の実記録の文面）。英語は `NPC_TURN_MARKERS` /
        `PLAYER_TURN_MARKERS` の英語の行で、審判を呼んだときのプロンプトの言語の行を使う。
        `enemies_index` を渡した審判は、戻りの効果の対象を効果の向きに合う側へ揃える
        （`keep_targets_on_side`。スキルは `skill_index` の引数、仲間の手は戻りの `skill` で引く）。
        包みは言語別のモジュールの同じ関数にも当てる（`llm.wrap_prompt`。TECH.md §5.3）。
        """
        @llm.wrap_prompt(ctx, "scripts.llm.llm_manager_battle:{}".format(target),
                         required=False, safe=True)
        def referee(orig, *args, **kwargs):
            actor = frames.arg(args, kwargs, "actor", actor_index)
            lang = llm.prompt_language()
            if name_index is not None:
                marker = t.pick(NPC_TURN_MARKERS, _lang=lang).format(
                    frames.arg(args, kwargs, "actor_name", name_index))
            else:
                marker = t.pick(PLAYER_TURN_MARKERS, _lang=lang).format(name_of(actor))
            # 前の自由入力が手にならずに終わっていても、次の手へ持ち越さない
            state["free_turn"] = actor if command_index is not None else None
            try:
                prepare_evasion(actor, marker, lang)
            except Exception:
                ctx.log_exc("battle tactics: cannot roll the evasion")
            try:
                result = orig(*args, **kwargs)
            finally:
                state["hints"].pop(marker, None)
            if enemies_index is not None:
                try:
                    if name_index is not None:
                        skill = read_field(result, "skill")          # 仲間の手: 戻りの選んだスキル
                    elif skill_index is not None:
                        skill = frames.arg(args, kwargs, "skill", skill_index)
                    else:
                        skill = BASIC_ATTACK_SKILL                    # 主人公の通常攻撃
                    keep_targets_on_side(
                        result, actor,
                        frames.arg(args, kwargs, "actor_name", name_index) if name_index is not None else None,
                        frames.arg(args, kwargs, "current_enemy_dict", enemies_index),
                        frames.arg(args, kwargs, "side", side_index) if side_index is not None else None,
                        skill)
                except Exception:
                    ctx.log_exc("battle tactics: cannot check the targets")
            if command_index is not None:
                command = frames.arg(args, kwargs, "command", command_index)
                if isinstance(command, str) and command.strip() == t(GUARD_COMMAND, _lang=lang) \
                        and actor is not None:
                    state["guard_turn"] = actor
                try:
                    if actor is not None and is_guard_input(command, lang):
                        begin_guard(ui.find_app(), actor, "free input")
                except Exception:
                    ctx.log_exc("battle tactics: cannot read the free input")
            return result
        return referee

    # 審判の入口（GAME.md §2.10.1）。仲間と敵は referee_npc、主人公は通常攻撃・スキル・自由入力
    # 署名は recon の値: referee_npc (player, combat_log, actor_name, actor, side, party, current_enemy_dict)、
    # referee_player_attack_new_new (combat_log, actor, party, current_enemy_dict)、
    # referee_player_skill_new_new (combat_log, actor, skill, party, current_enemy_dict)。
    # 自由入力の審判は対象を揃えない（味方へ向ける手をプレイヤーが書くことがある）
    watch_referee("referee_npc", 3, name_index=2, enemies_index=6, side_index=4)
    watch_referee("referee_player_attack_new_new", 1, enemies_index=3)
    watch_referee("referee_player_skill_new_new", 1, enemies_index=4, skill_index=2)
    watch_referee("referee_player_any_input_new_new", 1, command_index=2)
    watch_referee("referee_player_any_input_new_new_with_skill", 1, command_index=2)

    # ---------------------------------------------------------------- ボタン
    def in_battle_screen(app):
        enemies = enemy_dict(app)
        return bool(getattr(app, "in_battle", 0)) and bool(enemies)

    # スキル一覧を組んでいる最中の印。
    # `display_skill_choices` が立て、何かボタンが押されたら降ろす。
    # 一覧の組み立ての中でゲームが `refresh_choice_buttons` を呼ぶので、
    # 差し込みは下の refresh の包みの側でやる（`app.buttons` を書いて
    # 自分で refresh を呼び直しても画面は塗り替わらない。GAME.md §2.3）。
    @ctx.wrap("__main__:SkillChoicePhaseManager.display_skill_choices",
              required=False, safe=True)
    def display_skill_choices(orig, self, *args, **kwargs):
        state["skill_screen"] = True
        state["guard_pending"] = False        # 新しいスキル一覧 ＝ 次の手番。防御をまた押せる
        return orig(self, *args, **kwargs)

    def refresh_choice_buttons(self, _buttons):
        """組み直しの前（窓口 `choices` の `refresh`）。戦闘の画面のスキルのボタンを「スキル・防御」に改名する。

        防御のボタンは `offer` が出す。ここはゲームのボタンの文言と場面の旗だけ。
        """
        if GUARD_BUTTON:
            try:
                buttons = getattr(self, "buttons", None)
                if isinstance(buttons, list):
                    # 版19までの印の付いた防御のボタン（窓口が印を付け直したもの）。いまは窓口が組むので落とす
                    old = [entry for entry in buttons if isinstance(entry, dict) and entry.get(MARK)
                           and ui.spec_cls_name(entry) == ui.SAFE_CLS]
                    if old:
                        buttons[:] = [entry for entry in buttons if not any(entry is d for d in old)]
                        write("dropped {} guard button(s) with the older mark".format(len(old)))
                    if not in_battle_screen(self):
                        state["skill_screen"] = False
                        state["input_spec_logged"] = False
                    else:
                        # 戦闘画面: スキルのボタンを「スキル・防御」に改名する
                        # だけで、ボタンは足さない（5つ目は画面右へあふれて
                        # 右側の UI と重なる。実機）。
                        skill_entry = ui.find_spec_button(buttons,
                                                          SKILL_MANAGER_CLS)
                        relabel = t(SKILL_MENU_LABEL)
                        if skill_entry is not None \
                                and skill_entry.get("text") != relabel:
                            skill_entry["text"] = relabel
            except Exception:
                ctx.log_exc("battle tactics: cannot relabel the skill button")

    def offer(app, view):
        """スキル一覧の「やめる」の手前に防御を出す（窓口 `choices` の `offer`）。

        スキル1・（スキル2）・防御・やめる の並び。「やめる」が見つからなければ末尾。
        """
        if not GUARD_BUTTON or not state["skill_screen"] or not in_battle_screen(app):
            return None
        if not state["input_spec_logged"]:
            # 自由入力の流し先を1戦闘1回だけ写す。
            # ボタンが1手を消費できない画面が来たとき、
            # この行が原因の切り分けになる。
            state["input_spec_logged"] = True
            spec = getattr(app, "function_correspond_to_input", None)
            write("battle input spec: {} {}".format(
                ui.spec_cls_name({"spec": spec}), ui.spec_args({"spec": spec})))
            write("guard into the skill list: {}".format(
                [(e.get("text"), ui.spec_cls_name(e)) for e in view.buttons if isinstance(e, dict)]))
        return [choices.Choice(t(GUARD_BUTTON_LABEL), place=choices.before(CANCEL_MANAGER_CLS),
                               on_press=on_button_press)]

    def look_at_press(self, entry, _button_index):
        """どのボタンが押されても先に通る（窓口 `choices` の `intercept`）。押下は握らない。"""
        # どのボタンでも、押した時点でスキル一覧の場面は終わる
        # （スキルを選んだ・防御した・やめた、のどれでも）。
        state["skill_screen"] = False
        return False

    def on_button_press(self):
        """防御のボタンが押された（窓口がボタンに持たせた処理として呼ぶ）。"""
        if state["guard_pending"]:
            # 前の押下の手番がまだ動いている。ゲームのボタンは本体が連打を止めるが、
            # 防御は本体を通さないので自前で捨てる（0.18 秒差の2発で1巡が丸ごと2回走り、
            # 並んだ2つの手番が1手の控えを奪い合った。実機）
            write("guard button ignored: the previous press is still running")
            return None
        state["guard_pending"] = True
        write("guard button pressed")
        player = getattr(self, "player", None)
        try:
            spec = getattr(self, "function_correspond_to_input", None)
            cls_name = ui.spec_cls_name({"spec": spec})
            if cls_name == "BattlePhaseManager":
                # 自由入力と同じ経路に防御の文を流す ＝ 1手をちゃんと消費する。
                # 構えは審判を待たずに立てる（言葉の検出はこの文にも効くが、
                # `begin_guard` は二重には積まない）。
                if player is not None:
                    begin_guard(self, player, "guard button")
                manager = getattr(ui.main_module(), cls_name)(
                    self, *(ui.spec_args({"spec": spec}) or []))
                self.process_choice(manager, t(GUARD_COMMAND, _lang=llm.prompt_language()))
            else:
                # 流し先が読めない画面。構えだけ立てて、手番は消費しない。
                # ログの `battle input spec:` 行が次の手掛かり。
                if player is not None:
                    begin_guard(self, player, "guard button (no turn)")
                write("guard button: input spec is {!r}; the turn was not spent"
                      .format(cls_name))
        except Exception:
            ctx.log_exc("battle tactics: the guard button failed")
        return None

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    # 防御のボタンは `offer`。どのボタンでもスキル一覧の場面を降ろすのは `intercept`（押下の処理より先に呼ばれる）
    choices.provide(ctx, screen, refresh=refresh_choice_buttons, offer=offer, intercept=look_at_press,
                    labels=(GUARD_BUTTON_LABEL,))

    # ---------------------------------------------------------------- 節目
    def start_after(call):
        app = call.app
        try:
            state["guards"] = {}
            state["input_spec_logged"] = False
            state["skill_screen"] = False
            state["guard_pending"] = False
            state["guard_turn"] = None
            # 前の戦闘の敵の帳簿を落とす（敵は戦闘ごとに別の個体で、消えた個体の id は使い回されうる）。
            # いま居る味方（プレイヤー・仲間の残留状態異常）の分は残す。
            alive = set(owner_key(side, name, holder)
                        for side, _k, name, holder in combatants(app) if side == ALLY_SIDE)
            for key in [k for k in state["recipes"] if k[0] not in alive]:
                del state["recipes"][key]
        except Exception:
            ctx.log_exc("battle tactics: cannot reset at the battle start")
        # 片付けに失敗しても伸ばしは行う（2つを別々に握る）。
        try:
            stretch_enemy_hp(app)
        except Exception:
            ctx.log_exc("battle tactics: cannot stretch the enemies' HP")

    # 敵が揃った後（orig が返った回だけ）。`308_` の台帳の取り直しより後に走る（登録の古い順）。
    battles.on(OWNER, ctx, (battles.START,), after=start_after, write=write)

    def stretch_enemy_hp(app):
        """敵の HP を「敵の体力」の率で伸ばす。HP は3つ組（current / max / original_max）で動かす。

        掛けるのはゲームの式どおりの HP だけ（`scaled_hp`）なので、戦闘中のセーブから
        読み直した敵には二度掛けしない。敵は戦闘の終わりに一覧ごと消える。
        """
        for key, holder in list((enemy_dict(app) or {}).items()):
            scores = frames.attr(holder, "ability_scores", None)
            constitution = scores.get("constitution") if isinstance(scores, dict) else None
            level = frames.attr(holder, "experience_level", None)
            original = frames.attr(holder, "original_max_hp", None)
            reference = original if frames.is_number(original) else frames.attr(holder, "max_hp", None)
            percent = combat.enemy_percent(combat.ENEMY_HP, app, holder, ENEMY_HP)
            target = scaled_hp(reference, constitution, level, percent)
            if target is None:
                continue
            ratio = target / float(reference)
            for field in ("original_max_hp", "max_hp", "current_hp"):
                value = frames.attr(holder, field, None)
                if frames.is_number(value):
                    setattr(holder, field, max(1, int(round(value * ratio))))
            write("enemy hp: {} {} -> {} (x{:g}%)".format(
                name_of(holder, key), int(reference), frames.attr(holder, "max_hp", "?"), percent))

    # ================================================================ 通常攻撃の頼み
    if STEADY_BASIC_ATTACK:
        attack = prompts.window(OWNER, ctx, BASIC_ATTACK_MANAGER, write=write)

        @attack.edit
        def ask_steady_attack(p):
            if steady_basic_attack(p):
                write("basic attack: asked the referee to weigh the blow by modifications ({})".format(p.lang))

    # ================================================================ 回避の判定の頼み
    # 窓口の後の段（late）。前の版の `llm.wrap_outgoing` と同じく、ほかの窓口の書き換えの後に登録の新しい順で走る
    # （同じ審判に足す 334・346・353 との並びが前と同じ。TECH.md §5.18）。
    # 頼みの名前では絞らない（前の版も全部の送信を目印で見ていた。判定は審判を呼んでいる間だけ在る）。
    evasion = prompts.window(OWNER, ctx, None, write=write, late=True)

    @evasion.edit
    def tell_referee(p):
        # 回避の判定は、その手番の者の審判の送信にだけ足す（目印は手番の者の名前入り）
        for marker in tell_evasion(p, state["hints"]):
            write("evasion: told the referee ({}, {})".format(marker, p.manager))

    ctx.log("battle tactics: enemy_hp={}% enemy_damage={}% level={}/{}/{} x{}%/x{}% "
            "guard_cut={}% ally_gear={}% restore={} button={} steady_attack={} "
            "evasion={}/{} {}%/pt cap={}% {}%/lv uphill={} (log -> {})".format(
                ENEMY_HP, ENEMY_DAMAGE, LEVEL_FAIR_GAP, LEVEL_ELITE_GAP, LEVEL_OUTCLASS_GAP,
                LEVEL_ELITE_MULT, LEVEL_OUTCLASS_MULT, GUARD_CUT, ALLY_GEAR_PERCENT,
                RESTORE_EFFECTS, GUARD_BUTTON, STEADY_BASIC_ATTACK,
                EVASION, ENEMY_EVASION, EVASION_PER_POINT, EVASION_STAT_CAP, EVASION_PER_LEVEL,
                EVASION_UPHILL, ctx.out_path(LOG_BASENAME)))
