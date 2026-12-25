# -*- coding: utf-8 -*-
r"""闘技場の相手の強さと懸賞金を設定で決める。

素の闘技場は、勝つほど相手が際限なく強くなり、負けるとゲームオーバーになる。
懸賞金のほうは逆に、強い相手ほど伸びが鈍る。
どこで打ち止めるか・どれだけ払うかを設定で決められるようにする。

## 素の仕組み（`233_probe_colosseum` の実機。GAME.md §2.11）

相手の強さ（ランク）は、その土地の依頼の難易度から決まる。

    rank(n) = round(D * (9 + 4n) / 18)     D = 土地の依頼の難易度、n = current_phase / 2

初戦は D の半分、1試合勝つごとに D の 2/9 ずつ増え、**頭打ちは無い**（実機で格97まで）。
プレイヤーのレベルには依らない（レベル1の主人公でも格30から始まる）。
`current_phase` は施設の `config` に焼かれるので、この伸びはセーブをまたいで続く。

懸賞金に乱数は乗っていない（同じ格で2回やると同額）。
伸びは高い格で鈍り、格70を超えると頭打ちになる。式そのものは当てていない。
格だけでも決まらず、施設に焼いた格も読まない（上限で下げても素の格の額が出る。実測の値は GAME.md §2.11）。

## この MOD の当て所

| やること | 包む先 |
|---|---|
| 相手の**実際の強さ** | `scripts.functions:get_enemy_exp_lvl` / `get_enemy_attributes_base_point` の第2引数。レベルは難易度 + 1（GAME.md §2.20）。ゲームは施設に焼いた格をここへ渡すので、焼く格を揃えれば済む。この包みは揃える前の値が来たときの控え |
| 相手の**描写** | `llm_manager:colosseum_enemy_generator` の第4引数（頼み文に載る格） |
| 保存される格 | `ColosseumMatchStart.generate_enemy_data` の戻りの `data.rank` |
| 懸賞金 | `BattleEndInColosseum.end_phase`。所持金はこの中で動く（`instantale.py:8105`） |
| 相手の格を告げる | `EntryColosseumMatchManager.method` の後 |
| 負けても死なない | ローダの窓口 `defeat`（TECH.md §3.3.11。脱獄の決行を持つ `336_` と共有）に、闘技場の試合で倒れたら引き受けると登録する。窓口が `BattlePhaseManager.check_battle_end` の前（ここから `GameOverManager` が作られる）で体力を戻し、ゲーム自身の逃走と同じ状態にして `BattleEndManager(app, 'escaped')` を起こす。試合の途中で倒れた仲間はこの MOD が扱い、終わり方（`BattleEndManager` / `BattleEndInColosseum` の `end_phase`）の前に体力1で預かりへ入れ、後で戻っていなければ手で戻し、空になった居場所も戻す |
| 逃げて手配されない | `ColosseumMatchStart.execute` で手配度を控え、逃げて終わった試合（`BattleEndManager.end_phase`）の後と、その後の画面が整った合図（`refresh_choice_buttons`）で下がっていれば戻す。勝った試合では控えを捨てる |
| 死なずに退く描写 | 審判（`referee_*`）と試合の要約（`colosseum_battle_summarizer`）の送り口。最後の user message の末尾に一文を足す |

## 描写の出どころ

闘技場の試合の文章を書いているのは2か所で、どちらも LLM。
1手ごとの描写は戦闘の審判の `narration`（GAME.md §2.10.1）、
勝った後の締めは `colosseum_battle_summarizer`（GAME.md §2.11）。
審判の頼み文には闘技場かどうかが載らないので、敵の体力が尽きる手では
依頼の戦闘と同じく絶命や惨殺が書かれる。
審判は `in_colosseum_battle` が立っている間だけ、要約はその呼び出しの間だけ足す。
要約の頼みは `guard_battle_summarizer` の名前で送られる（ゲーム側の取り違え。GAME.md §2.11）ので、
名前だけでは衛兵戦の要約と見分けられず、呼び出しの間の印で見分ける。
送り口は `401_battle_character_context` と同じ所で、包むのはローダの窓口 `prompts.window`（TECH.md §5.18。下は `llm.on_request` で、後から生える別名も窓口が見張る）。

頼み文の難易度だけを変えても相手は弱くならない（GAME.md §2.11）。
ゲームは格を自分で計算し、**頼み文・保存・敵の数値の3か所で別々に使う**。
だから3か所とも同じ値に揃える。

揃える範囲は**試合を仕込んでいる間だけ**にする（`ColosseumMatchStart.execute` で開き、
`BattleStartManager.start_battle` で閉じる窓）。`get_enemy_*` は依頼の敵も作る共有の関数なので、
窓の外では指一本触れない。閉じ損ねても `WINDOW_SECONDS` で失効する。

**素の式から `D` を復元して組み直す。**
ゲームが渡してきた難易度と `current_phase` があれば `D = raw * 18 / (9 + 4n)` で戻せるので、
土地の難易度を別途引かなくてよく、設定が全部既定なら渡ってきた値がそのまま返る
（丸める前の値が一致するので、既定のままなら1ゴールドも1ランクも動かない）。

懸賞金は**倍率**で乗せる。素の式そのものは当てていない（頭打ちに向かう形までは測れているが、
ランク70〜90の点がまだ無い）ので、額を置き換えるのではなく、ゲームが出した額に掛ける。
画面の文（`報酬として<額>Gを貰った。`）も同じ額に書き換え、
**文を書き換えられたときだけ**差額を足す（表示と所持金が食い違わないように）。

## 効かせない場面

`in_colosseum_battle` が立っていない戦闘には触らない。
`331_facility_investment` が建てた闘技場も本物の闘技場も同じに扱う（どちらもゲームの経路）。
既出の闘士を頼み文に足す一文は 331 と同じ文面で、
どちらも既に入っていれば足さない（読む順ではこちらが外側の包みで、先に足す）。

難易度の関数・`generate_enemy_data`・試合の始め・`remove_party_member`・`add_text` のフックは、
引数を受け取った形のまま元の関数へ渡す（名前付きで受けて位置引数に直さない。TECH.md の規則の表）。
難易度と懸賞金の文は来た側に合わせて差し替える。
相手の名前は主人公や仲間と重ならないようにする（生成に伝え、それでも重なれば `generate_enemy_data` の戻りで改名する）。
"""

import sys
import threading
import time

from instantale_modloader import battles, choices, defeat, frames, i18n, llm, loads, prompts, text_filters, ui
from instantale_modloader.state import process_store

#: 画面の文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

LOG_BASENAME = "colosseum_custom.log"
MARK = "_mod_colosseum_custom"
#: ローダの窓口（`defeat`）での持ち主の名前（フォルダ名）。
OWNER = "334_colosseum_custom"

#: 試合1回ぶんの控えの置き場（`sys` の属性名）。注入し直しをまたいで残す。
STATE_STORE_ATTR = "__instantale_colosseum_custom_state__"

#: 闘技場の `facility_type`。
ARENA_TYPE = "colosseum"

#: 素のランクの式（GAME.md §2.11）。`rank(n) = round(D * (BASE + GAIN * n) / DIV)`。
RANK_BASE, RANK_GAIN, RANK_DIV = 9, 4, 18

#: 懸賞金の文の目印と、格を告げる文。文体はゲーム画面なので常体。
#: 目印はゲームの文との照合なので原文のまま。画面の文は出す所で `t()` に通す。
REWARD_MARK = "報酬として"
#: 懸賞金の文の原文（ゲームが `tr` に通す日本語。`{}` は額）。日本語表示のほかの形はここから作る（`is_prize_text`）。
REWARD_SOURCE = "報酬として{}Gを貰った。"
ANNOUNCE_TEXT = i18n.mark("受付: 次の相手は{word}。腕試しにはちょうどいいだろう。")
ANNOUNCE_RISK_TEXT = i18n.mark("受付: 次の相手は{word}。あんたの腕では命がいくつあっても足りんぞ。")
#: 「倒れてもゲームオーバーにしない」が入のときの、危ない相手の口上（命は取られないので）。
ANNOUNCE_RISK_SAFE_TEXT = i18n.mark("受付: 次の相手は{word}。あんたの腕では担ぎ出されるのが落ちだぞ。")
DEFEAT_TEXT = i18n.mark("膝をついた。これ以上は続けられない。門番に肩を借り、闘技場の外へ退いた。")

#: 倒れた仲間を預かりへ入れるときに残す体力。
SURVIVE_HP = 1

#: `app.party` の主人公の鍵（仲間は id。実機のログ `party=['player', '78']`）。
PLAYER_KEY = "player"

#: 倒れた仲間の居場所。一覧に居る仲間はもともと居場所を持たない（area / node / facility とも None）ので、
#: 普段は控えも空で何もしない。外されたときに居場所を持っていた場合だけ、空になっていれば戻す。
MEMBER_PLACE_ATTRS = ("location", "current_area", "current_node")

#: 逃げて終わった後、下がった手配度を見張る「画面が整った」合図の回数。
#: 長いと試合の外で犯した罪まで戻してしまう（316 の `PROTECT_MAX_SIGNALS` と同じ考え）。
LAWFUL_WATCH_SIGNALS = 10

#: 格の言い換え。ゲーム自身の頼み文の説明（ランク1が凡人や雑魚動物、
#: ランク70が伝説の勇者や魔王、半神の怪物）に合わせてある。
#: 語は原文で持ち（ログにも書く）、画面に出す所で `t()` に通す。
RANK_WORDS = ((10, i18n.mark("駆け出しの闘士")), (25, i18n.mark("腕に覚えのある程度の相手")),
              (45, i18n.mark("一角の闘士")), (70, i18n.mark("歴戦の猛者")),
              (100, i18n.mark("伝説に並ぶ強者")), (None, i18n.mark("神話の域の化け物")))

#: 敵の数値を作る関数（`scripts.functions`。GAME.md §2.20）。
#: 闘技場の相手の**実際の強さ**はここで決まる。依頼の敵も同じ関数を通るので、
#: 触るのは試合を仕込んでいる窓の中だけ。
ENEMY_NUMBER_FNS = ("get_enemy_exp_lvl", "get_enemy_attributes_base_point")

#: 窓の寿命（秒）。戦闘が始まらずに終わった回で閉じ損ねても、ここで失効する。
WINDOW_SECONDS = 300

#: 危ないと告げる境目。相手の格がプレイヤーのレベルのこの倍を超えたら一言足す
#: （相手のレベルは格 + 1 なので、等倍が「互角」に当たる）。
RISK_RATIO = 1.2

#: 初戦の相手を何に合わせるか（`mod.json` の "values" と同じ語）。
BASIS_AREA, BASIS_PLAYER, BASIS_HIGHER = "土地の難易度", "プレイヤーのレベル", "高いほう"

# 設定（`mod.json` の "settings"）。**既定はすべて素のゲームの値**で、
# ローダが選ばれた値でこの定数を上書きする（TECH.md §3.2.2）。
RANK_START_SCALE = 1.0
RANK_STEP_SCALE = 1.0
RANK_CAP = 0
RANK_BASIS = BASIS_AREA
RANK_PLAYER_RATIO = 1.0
REWARD_SCALE = 1.0
REWARD_PER_LEVEL = 0.0
REWARD_PER_RANK = 0.0
ANNOUNCE_RANK = True
SURVIVE_DEFEAT = False
NO_WANTED_ON_ESCAPE = False
VARY_OPPONENT = True
NONLETHAL_NARRATION = False

#: 審判と要約へ足す一文。見出しは同じ message に2度足さないための印も兼ねる。
#: 審判には**判定は普段どおり・決着は体力**を必ず添える。
#: 「殺し合いではない」だけを渡した版では、審判が描写の中で「審判が試合を止めた」と書いて
#: ダメージを付けず、以後の手も戦闘ログのその一文を引き継いで効果を出さなくなった
#: （敵の体力が残ったまま、試合が終わらなくなった。実機）。
NONLETHAL_MARK = i18n.mark("【闘技場の試合】")
#: 最後の user の本文と一文の区切り（本文の末尾は削らない）。
NONLETHAL_SEP = "\n\n"
#: 一文はプロンプトの言語で足す（`p.lang`。英語は `lang/en.json`、表に無い言語は英語。TECH.md §5.17）。
#: 見出しは `NONLETHAL_MARK` と同じ字で始める。前の版はどの言語のプロンプトにも日本語の文を足していた。
NONLETHAL_TEXT = i18n.mark(
    "【闘技場の試合】\n"
    "これは観客の前で行う闘技場の試合で、殺し合いではない。"
    "これは描写の言葉づかいだけの指示で、攻撃・ダメージ・効果の判定は普段どおり出すこと。"
    "試合の決着はゲームが体力で判定する。"
    "体力が残っている者を描写の中で倒したり、試合を止めたり、決着させたりしない"
    "（戦闘ログにそう書かれていても、体力が残っていれば試合は続いている）。"
    "体力が尽きた者も死なず、気を失う・降参する・膝をついて退く・担ぎ出されるなどして試合から退く。"
    "絶命・惨殺・致命傷・遺体の描写はしない。")
NONLETHAL_NOTE = NONLETHAL_SEP + NONLETHAL_TEXT
#: 試合の要約へ足す一文。要約は決着の後なので判定の話は要らない。
NONLETHAL_SUMMARY_TEXT = i18n.mark(
    "【闘技場の試合】\n"
    "これは観客の前で行う闘技場の試合で、殺し合いではない。"
    "敗れた者も死なず、気を失う・降参する・担ぎ出されるなどして退いた。"
    "絶命・惨殺・致命傷・遺体の描写はしない。")
NONLETHAL_SUMMARY_NOTE = NONLETHAL_SEP + NONLETHAL_SUMMARY_TEXT

#: 審判と要約の送り口（`401_battle_character_context` と同じ所）。
#: 審判は `llm_manager_battle`、要約は `llm_manager` を通る。選び方はローダの `llm.send_targets`。
NARRATION_SEND_TARGETS = llm.send_targets("llm_manager_battle", "llm_manager")
#: 審判の manager_name の頭。
REFEREE_PREFIX = "referee_"
#: 試合の要約の manager_name（ゲームは衛兵戦の名前で送る。GAME.md §2.11）。
SUMMARY_MANAGERS = ("colosseum_battle_summarizer", "guard_battle_summarizer")

#: 既に出た闘士を頼み文へ足す一文。`331_facility_investment` と同じ文面
#: （どちらが先に足しても二重にしないため、頭の句で見分ける）。
#: 文はプロンプトの言語で引く（英語は `lang/en.json`。331 の `catalog.ARENA_VARIETY_NOTES` の英語と同じ字）。
#: 頭の句は `{names}` の前の部分（`note_head`）。前の版はどの言語のプロンプトにも日本語の文を足していた。
VARIETY_NOTE = i18n.mark("この闘技場には既に {names} が出場している。"
                         "名前も出自も戦い方もこれらとは重ならない、別の闘士を作ること。")
VARIETY_HEAD = "この闘技場には既に"
VARIETY_LIMIT = 8

#: 名前の括り方と並べ方（言語ごと。`t.pick` で引き、表に無い言語は英語）。331 の `catalog.ARENA_NAME_FORMS` と同じ表。
#: 名前そのものに読点を含むことがあるので1人ずつ括る（331 の実機）。
NAME_LIST_FORMS = {"ja": ("「{}」", ""), "en": ('"{}"', ", ")}

#: 主人公の一行の名前を相手に使わせない一文と、それでも重なったときの名前。
#: 街の概要に主人公の名が載ると、LLM が相手にその名を付けることがある（実機）。
#: 同じ名前だと審判の攻撃先が主人公にも当たる（VERIFICATION.md §3.126）。
OWN_NAMES_NOTE = i18n.mark("闘士の名前に {names} を使ってはならない（挑戦者の一行の名前である）。")
OWN_NAMES_HEAD = "闘士の名前に"
#: 改名した名前は施設の `enemy_data` に保存されるので、世界の言語で書く（`i18n.context().world`。表に無い言語は英語）。
SAME_NAME_RENAME = i18n.mark("{name}の名を騙る闘士")


def note_head(template, lang="ja"):
    """一文 `template`（原文）の、言語 `lang` の形の頭の句（`{names}` の前）。二重に足さないための目印。"""
    return t(template, _lang=lang).split("{names}")[0].strip()


def name_list(names, lang="ja"):
    """名前を言語 `lang` の形で括って並べた文字列。"""
    wrap, sep = t.pick(NAME_LIST_FORMS, _lang=lang)
    return sep.join(wrap.format(name) for name in names)


#: 相手を作る包みに入っている深さ（スレッドごと）。英語表示では、言語別のモジュールに `151_` が足した関数と、
#: それが呼ぶ日本語用の関数の両方をこの MOD が包む（`llm.wrap_prompt`）。内側の包みは素通しにして、
#: 格の組み直しを二重に掛けない。
_GENERATING = threading.local()


def rank_word(rank):
    """格を言い換えた語。"""
    for edge, word in RANK_WORDS:
        if edge is None or rank < edge:
            return word
    return RANK_WORDS[-1][1]


def plain_rank(difficulty, index):
    """素の式（GAME.md §2.11）。"""
    return int(round(difficulty * (RANK_BASE + RANK_GAIN * index) / float(RANK_DIV)))


def difficulty_from(raw, index):
    """渡ってきた難易度と試合数から、その土地の難易度 `D` を戻す。"""
    return raw * float(RANK_DIV) / (RANK_BASE + RANK_GAIN * index)


def variety_note(names, lang="ja"):
    """既に出た闘士を並べた一文（言語 `lang` の形）。名前が無ければ空。"""
    names = [str(n).strip() for n in names if isinstance(n, str) and str(n).strip()]
    if not names:
        return ""
    return t(VARIETY_NOTE, _lang=lang).format(names=name_list(names[-VARIETY_LIMIT:], lang))


def own_names_note(names, lang="ja"):
    """主人公の一行の名前を使わせない一文（言語 `lang` の形）。名前が無ければ空。"""
    names = [str(n).strip() for n in names if isinstance(n, str) and str(n).strip()]
    if not names:
        return ""
    return t(OWN_NAMES_NOTE, _lang=lang).format(names=name_list(names, lang))


def renamed(name, lang="ja"):
    """主人公の一行と重なった相手の名前の付け直し（言語 `lang` の形）。"""
    return t(SAME_NAME_RENAME, _lang=lang).format(name=name)


def name_key(name):
    """同じ名前かを比べる形（空白と中黒の違いは同じ名前に数える）。"""
    if not isinstance(name, str):
        return ""
    return "".join(ch for ch in name if not ch.isspace() and ch not in "・･.").casefold()


def is_prize_text(text):
    """懸賞金の文か。日本語の目印か、ゲームの今の言語の文の形（ローダの `i18n.game_shapes`）に当たれば真。

    日本語の目印だけを見ていた間は、英語表示で懸賞金の設定が効かなかった（VERIFICATION.md §3.151）。
    """
    if REWARD_MARK in text:
        return True
    return any(regex.search(text) for regex in i18n.game_shapes(REWARD_SOURCE))


def replace_amount(text, base, want):
    """文の中の額だけを置き換える。書けなければ `None`。

    桁区切りの有無は元の書き方に合わせる（`130_currency_unit` が単位を
    書き換えていても、数の部分は素のまま残る）。
    """
    if not isinstance(text, str) or base is None or want is None:
        return None
    for form in ("{:,}".format(base), str(base)):
        if form in text:
            new = "{:,}".format(want) if "," in form else str(want)
            return text.replace(form, new, 1)
    return None


class _LocationView(object):
    """`location` の身代わり。`description` だけ差し替え、ほかは本物へ素通しする。

    頼み文に足したい一文を本物の施設に書くと、セーブに焼かれて残ってしまう。
    """

    def __init__(self, target, description):
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "description", description)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_target"), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_target"), name, value)


def vary_location(location, names, lang="ja"):
    """頼み文に渡す `location` に、既出の闘士の一文（言語 `lang` の形）を足したものを返す。

    ゲームの頼み文が読むのは施設の名前と概要だけ（GAME.md §2.11）なので概要の末尾に足す。
    既に同じ一文が入っていればそのまま返す。
    """
    return with_note(location, variety_note(names, lang), note_head(VARIETY_NOTE, lang))


def with_note(location, note, head):
    """`location` の概要の末尾に一文を足したものを返す。`head` が既に入っていればそのまま返す。"""
    if not note or location is None:
        return location
    if isinstance(location, dict):
        description = location.get("description") or ""
        if head in description:
            return location
        copied = dict(location)
        copied["description"] = "{}\n{}".format(description, note).strip()
        return copied
    description = getattr(location, "description", None) or ""
    if head in description:
        return location
    return _LocationView(location, "{}\n{}".format(description, note).strip())


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    screen = ui.Screen(ctx, write, tag="colosseum", mark=MARK)
    #: 試合1回ぶんの控え。`reward` は `end_phase` の間、
    #: `window` は相手を仕込んでいる間だけ入る。
    #: `summarizing` は試合の要約を頼んでいる最中の深さ。
    #:
    #: 置き場は `sys`（`332_` と同じ理由）。当て直しは最初の LLM の呼び出しのときに背景スレッドの
    #: `boot()` から来るので、相手を仕込んでいる最中に挟まることがある。ここで作り直した空の器を
    #: 新しいラッパが握ると、窓が見えないまま素の格で相手が作られ、そのまま保存される。
    #: 版が上がって足した項目は埋める（前の世代の器にはまだ無い。ローダの state.process_store）。
    state = process_store(STATE_STORE_ATTR, {
        "survived": False, "reward": None, "window": None,
        "summarizing": 0, "fallen": {}, "lawful_guard": None,
    })

    # ------------------------------------------------------------------ 設定
    def rank_untouched():
        """相手の強さの設定が全部素のままか。"""
        return (float(RANK_START_SCALE) == 1.0 and float(RANK_STEP_SCALE) == 1.0
                and int(RANK_CAP) <= 0 and RANK_BASIS == BASIS_AREA)

    def reward_multiplier(app, rank):
        """懸賞金に掛ける倍率。素のままなら 1.0。"""
        scale = float(REWARD_SCALE)
        if REWARD_PER_LEVEL:
            scale += float(REWARD_PER_LEVEL) * max(0, level_of(app) - 1)
        if REWARD_PER_RANK and rank:
            scale += float(REWARD_PER_RANK) * rank
        return scale * rank_prize_ratio(app, rank)

    def rank_prize_ratio(app, rank):
        """設定で強くした相手に見合う額にする倍率。素の格以下なら 1.0。

        ゲームの懸賞金は組み直す前の格で決まり、額は `get_labor_reward(格)` とほぼ同じ
        （VERIFICATION.md §3.69）。弱い土地で強い相手に合わせると、格77 に勝っても素の格1 の額だった。
        弱くした相手の額は下げない（素の額のまま）。
        """
        if rank_untouched() or not frames.is_number(rank):
            return 1.0
        difficulty = area_difficulty(app)
        prize = getattr(sys.modules.get("scripts.functions"), "get_labor_reward", None)
        if difficulty is None or not callable(prize):
            return 1.0
        plain = plain_rank(difficulty, match_index(app))
        if rank <= plain:
            return 1.0
        base, want = prize(max(1, plain)), prize(int(rank))
        if not frames.is_number(base) or not frames.is_number(want) or base <= 0:
            return 1.0
        return max(1.0, float(want) / float(base))

    # -------------------------------------------------------------- 写し取り
    def level_of(app):
        value = frames.attr(frames.attr(app, "player", None), "experience_level", None)
        if not frames.is_number(value):
            return 1
        return max(1, int(value))

    def arena_of(app):
        """立っている施設が闘技場ならそれ。よそなら None。"""
        facility = ui.current_facility(app)
        if facility is None or ui.facility_type_of(facility) != ARENA_TYPE:
            return None
        return facility

    def config_of(facility):
        config = getattr(facility, "config", None) if facility is not None else None
        return config if isinstance(config, dict) else {}

    def match_index(app):
        """この闘技場で何試合目か（`current_phase` / 2）。読めなければ 0。"""
        phase = config_of(arena_of(app)).get("current_phase")
        if not frames.is_number(phase):
            return 0
        return max(0, int(phase) // 2)

    def party_names(app):
        """主人公と仲間の名前。"""
        party = getattr(app, "party", None)
        members = list(party.values()) if isinstance(party, dict) else []
        player = getattr(app, "player", None)
        if player is not None and not any(member is player for member in members):
            members.append(player)
        names = [getattr(member, "name", None) for member in members]
        return [name for name in names if isinstance(name, str) and name.strip()]

    def fighters_so_far(app):
        """この闘技場に既に出た相手の名前（ゲームが貯める順）。"""
        enemies = config_of(arena_of(app)).get("enemy_data")
        if not isinstance(enemies, dict):
            return []

        def key_of(item):
            try:
                return int(item[0])
            except (TypeError, ValueError):
                return 0

        names = []
        for _key, entry in sorted(enemies.items(), key=key_of):
            data = entry.get("data") if isinstance(entry, dict) else None
            name = data.get("name") if isinstance(data, dict) else None
            if isinstance(name, str) and name.strip():
                names.append(name.strip())
        return names

    def area_difficulty(app):
        """その土地の依頼の難易度。ゲーム自身の関数に聞く（`133_` と同じ地点）。"""
        functions = sys.modules.get("scripts.functions")
        fn = getattr(functions, "get_quest_difficulties", None) if functions else None
        if fn is None or app is None:
            return None
        try:
            values = [v for v in (fn(ui.current_area(app), getattr(app, "world", None)) or ())
                      if frames.is_number(v)]
        except Exception:
            return None
        if not values:
            return None
        # ゲームは一覧の**平均を四捨五入してから**式に入れる。
        # 小数のままでも切り捨てでも、告げる格が1ずれる（GAME.md §2.11）。
        return int(round(sum(values) / float(len(values))))

    # ------------------------------------------------------ 相手の強さを決める
    def adjusted_rank(app, raw, index):
        """ゲームが決めた難易度を設定で組み直す。素のままなら `raw` をそのまま返す。"""
        if rank_untouched():
            return raw
        if not frames.is_number(raw) or raw <= 0:
            return raw
        difficulty = difficulty_from(raw, index)
        start = difficulty * RANK_BASE / float(RANK_DIV)
        if RANK_BASIS != BASIS_AREA:
            by_level = level_of(app) * float(RANK_PLAYER_RATIO)
            start = max(start, by_level) if RANK_BASIS == BASIS_HIGHER else by_level
        step = difficulty * RANK_GAIN / float(RANK_DIV)
        value = (start * float(RANK_START_SCALE)
                 + step * float(RANK_STEP_SCALE) * index)
        cap = int(RANK_CAP)
        if cap > 0:
            value = min(value, cap)
        return max(1, int(round(value)))

    def expected_rank(app, upcoming=False):
        """いまの試合の相手の格。まだ作られていなければ設定を当てて見積もる。

        `upcoming` は申し込む前。逃げた・負けた試合の後は `current_phase` が進まず、`enemy_data` に
        前の相手が残る。ゲームは申し込むたびに相手を作り直すので、残っている格は使わず見積もる。
        """
        config = config_of(arena_of(app))
        phase = config.get("current_phase")
        index = max(0, int(phase) // 2) if isinstance(phase, (int, float)) else 0
        enemies = config.get("enemy_data")
        if isinstance(enemies, dict) and not upcoming:
            # 鍵はセーブから読んだ分が文字列、読み込みの後に戦った分が数（GAME.md §2.11）。
            # 試合の直後の賞金は数の鍵の側を引くので、両方を見る。
            entry = None
            if frames.is_number(phase):
                entry = enemies.get(int(phase))
                if entry is None:
                    entry = enemies.get(str(int(phase)))
            data = entry.get("data") if isinstance(entry, dict) else None
            rank = data.get("rank") if isinstance(data, dict) else None
            if frames.is_number(rank):
                return int(rank)          # 既に作られている相手（調整後の値）
        difficulty = area_difficulty(app)
        if difficulty is None:
            return None
        return adjusted_rank(app, plain_rank(difficulty, index), index)

    # ------------------------------------------------- 相手を仕込んでいる間の窓
    def open_window(app):
        """`申し込む` から戦闘が始まるまでの窓。この間だけ敵の数値に手を入れる。"""
        state["window"] = {"index": match_index(app), "raw": None, "new": None,
                           "until": time.monotonic() + WINDOW_SECONDS}

    def close_window():
        state["window"] = None

    def window():
        """開いている窓。時間切れなら閉じて `None` を返す。"""
        opened = state.get("window")
        if opened is not None and time.monotonic() > opened["until"]:
            state["window"] = None
            return None
        return opened

    def remember(opened, raw, new, what, index):
        """組み直した値を窓に控え、動いたときだけ1行残す。"""
        if new != raw:
            if opened is not None:
                opened["raw"], opened["new"] = raw, new
            write("{}: {} -> {} (match {})".format(what, raw, new, index + 1))
        return new

    def adjust_difficulty(app, raw, what):
        """頼み文に載る格。窓が無ければ今の施設の試合数で組み直す。"""
        if rank_untouched():
            return raw
        opened = window()
        index = opened["index"] if opened is not None else match_index(app)
        return remember(opened, raw, adjusted_rank(app, raw, index), what, index)

    def adjust_in_window(app, raw, what):
        """敵の数値。**窓の中でしか触らない**（依頼の敵も同じ関数を通るため）。

        ゲームは敵の数値を施設に焼いた格から作る（実機。焼いた格が 16 なら 16 が渡る）。
        焼く格は `generate_enemy_data` で既に揃えてあるので、渡ってきたのがその値なら触らない。
        組み直した値をもう一度組み直すと、上限以外の設定では二重に掛かる（VERIFICATION.md §3.69 #3）。
        ここで組み直すのは、揃える前の素の値が渡ってきたときと、頼み文を見ていないときだけ。
        """
        opened = window()
        if opened is None or rank_untouched():
            return raw
        if opened.get("new") is not None:
            if raw == opened["raw"]:
                return remember(opened, raw, opened["new"], what, opened["index"])
            return raw
        return remember(opened, raw, adjusted_rank(app, raw, opened["index"]), what,
                        opened["index"])

    def install_enemy_number(name):
        @ctx.wrap("scripts.functions:{}".format(name), required=False, safe=True)
        def enemy_number(orig, *args, **kwargs):
            """相手の**実際の強さ**。レベルも能力値もこの難易度1つから決まる。

            引数は (enemy_tier, quest_difficulty)。受け取った形のまま渡し、`quest_difficulty` だけを
            来た側に合わせて差し替える。
            """
            try:
                quest_difficulty = frames.arg(args, kwargs, "quest_difficulty", 1)
                difficulty = adjust_in_window(ui.find_app(), quest_difficulty, name)
                if difficulty is not quest_difficulty:
                    args, kwargs, _ = frames.replace_arg(args, kwargs, "quest_difficulty", 1, difficulty)
            except Exception:
                ctx.log_exc("colosseum: cannot adjust {}".format(name))
            return orig(*args, **kwargs)

    for _name in ENEMY_NUMBER_FNS:
        install_enemy_number(_name)

    # 相手が出来上がったら窓を閉じる（戦闘の始まりの後。ローダの窓口 battles。投げた回も閉じる）。
    battles.on(OWNER, ctx, (battles.START,), after=lambda call: close_window(), always=True, write=write)

    @ctx.wrap("__main__:ColosseumMatchStart.generate_enemy_data", required=False,
              safe=True)
    def generate_enemy_data(orig, self, *args, **kwargs):
        """施設に焼かれる格も、こちらが決めた値へ揃える。

        ここで保存された `data.rank` は次の試合以降も残る。
        懸賞金はこの値では決まらない。上限で下げた試合でも、素の格の額が出た
        （素なら格65 → 40 に下げても 393。GAME.md §2.11）。
        """
        result = orig(self, *args, **kwargs)
        try:
            opened = window()
            data = result.get("data") if isinstance(result, dict) else None
            if (opened is not None and opened.get("new") is not None
                    and isinstance(data, dict) and data.get("rank") == opened["raw"]):
                data["rank"] = opened["new"]
                write("saved rank: {} -> {}".format(opened["raw"], opened["new"]))
        except Exception:
            ctx.log_exc("colosseum: cannot align the saved rank")
        try:
            data = result.get("data") if isinstance(result, dict) else None
            app = getattr(self, "app", None) or ui.find_app()
            if isinstance(data, dict) and name_key(data.get("name")) in \
                    set(name_key(name) for name in party_names(app)):
                new_name = renamed(data["name"], i18n.context().world)
                write("same name as the party: {!r} -> {!r}".format(data["name"], new_name))
                data["name"] = new_name
        except Exception:
            ctx.log_exc("colosseum: cannot check the opponent's name")
        return result

    # 英語表示のゲームは言語別のモジュールの関数を呼ぶ。今の版の英語のモジュールにはこの関数が無く、
    # `151_` が足した関数が日本語用の関数を呼ぶ（TECH.md §5.3 `lend_senders`）。ゲームが英語の関数を持つ版にも
    # 当たるよう、包みは言語別のモジュールにも当てる（`llm.wrap_prompt`）。両方に当たった回は内側を素通しにする。
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:colosseum_enemy_generator", required=False)
    def enemy_generator(orig, *args, **kwargs):
        """頼み文に載る格を組み直し、既出の闘士を足す。

        難易度は第4位置引数で渡る（実測）が、`kwargs` で来ても拾えるようにしてある。
        ここは**描写にしか効かない**（実際の強さは `get_enemy_*` の側）。
        引数は (location, area, world, npc_difficulty_level)。来た側に合わせて差し替える（`frames.arg` / `replace_arg`）。
        足す一文はプロンプトの言語（`llm.prompt_language()`）で書く。
        """
        if getattr(_GENERATING, "depth", 0) > 0:
            return orig(*args, **kwargs)
        try:
            app = ui.find_app()
            lang = llm.prompt_language()
            level = frames.arg(args, kwargs, "npc_difficulty_level", 3, frames.MISSING)
            if level is not frames.MISSING:
                args, kwargs, _ = frames.replace_arg(
                    args, kwargs, "npc_difficulty_level", 3,
                    adjust_difficulty(app, level, "prompt rank"))
            if VARY_OPPONENT:
                names = fighters_so_far(app)
                if names:
                    location = frames.arg(args, kwargs, "location", 0, frames.MISSING)
                    if location is not frames.MISSING:
                        args, kwargs, _ = frames.replace_arg(
                            args, kwargs, "location", 0, vary_location(location, names, lang))
                    write("variety: {} earlier fighter(s) told to the generator".format(
                        len(names)))
            note = own_names_note(party_names(app), lang)
            location = frames.arg(args, kwargs, "location", 0, frames.MISSING)
            if location is not frames.MISSING:
                args, kwargs, _ = frames.replace_arg(
                    args, kwargs, "location", 0,
                    with_note(location, note, note_head(OWN_NAMES_NOTE, lang)))
        except Exception:
            ctx.log_exc("colosseum: cannot adjust the opponent")
        _GENERATING.depth = getattr(_GENERATING, "depth", 0) + 1
        try:
            return orig(*args, **kwargs)
        finally:
            _GENERATING.depth -= 1

    # ------------------------------------------------------ 申し込む前の口上
    @ctx.wrap("__main__:EntryColosseumMatchManager.method", required=False, safe=True)
    def entry_method(orig, self, *args, **kwargs):
        """受付の口上の後に、次の相手の格を1行足す。"""
        result = orig(self, *args, **kwargs)
        try:
            if ANNOUNCE_RANK:
                app = getattr(self, "app", None) or ui.find_app()
                rank = expected_rank(app, upcoming=True)
                if rank:
                    risky = rank > level_of(app) * RISK_RATIO
                    risk_text = ANNOUNCE_RISK_SAFE_TEXT if SURVIVE_DEFEAT else ANNOUNCE_RISK_TEXT
                    text = risk_text if risky else ANNOUNCE_TEXT
                    screen.say(app, t(text, word=t(rank_word(rank))))
                    write("announce: rank {} ({}) vs level {}".format(
                        rank, rank_word(rank), level_of(app)))
        except Exception:
            ctx.log_exc("colosseum: cannot announce the opponent")
        return result

    # ------------------------------------------------------------ 試合の始め
    @ctx.wrap("__main__:ColosseumMatchStart.execute", required=False, safe=True)
    def match_start(orig, self, *args, **kwargs):
        """1試合ぶんの札を戻し、相手を仕込む窓を開ける。"""
        app = getattr(self, "app", None) or ui.find_app()
        state["survived"] = False
        state["fallen"].clear()
        try:
            guard_lawfulness(app)
        except Exception:
            ctx.log_exc("colosseum: cannot keep the lawfulness")
        open_window(app)
        try:
            return orig(self, *args, **kwargs)
        except Exception:
            close_window()
            raise

    # ------------------------------------------------------------ 倒れたとき
    # 死なせずに逃走と同じ終わり方で切り上げるのはローダの窓口 `defeat`（TECH.md §3.3.11）。
    # 逃げた扱いなので `current_phase` は進まず、懸賞金も出ない。
    # 次に申し込むと同じ格の相手が作り直される（素のゲームで撤退したときと同じ）。
    defeat.install(ctx)

    def spare(app):
        """闘技場の試合で倒れたら引き受ける（1試合に1度）。"""
        if not SURVIVE_DEFEAT or state["survived"] \
                or not getattr(app, "in_colosseum_battle", False):
            return None
        state["survived"] = True
        write("surrender: ending the match as an escape")
        return {"text": t(DEFEAT_TEXT), "then":lambda app: restore_lawfulness(app, "surrendered")}

    defeat.declare(OWNER, ctx, spare)

    # ---------------------------------------------- 負けて手配されないように
    def before_load(call):
        """ロード（と新しく始めたとき）。試合ごとの控えを作り直す。

        試合の途中のセーブから再開すると `ColosseumMatchStart.execute` を通らない（§3.63 #10e の実機）。
        前の試合の控えが残ると、負けの切り上げを済ませた印で次の負けをゲームオーバーにしたり、
        前の世界の手配度を書き戻したりした。闘技場の戦闘の途中なら、ロードの後に手配度を控え直す。
        前後ともローダの窓口 `loads` から呼ばれる（TECH.md §3.3.21）。
        """
        state["survived"] = False
        state["fallen"].clear()
        state["lawful_guard"] = None
        close_window()

    def after_load(call):
        try:
            if getattr(call.obj, "in_colosseum_battle", False):
                guard_lawfulness(call.obj)
        except Exception:
            ctx.log_exc("colosseum: cannot keep the lawfulness after the load")

    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), before=before_load, after=after_load, write=write)

    def guard_lawfulness(app):
        """申し込んだ時点のこの土地の手配度を控える（逃げて終わったら、下がった分を戻すため）。

        闘技場から逃げると、ゲームは衛兵戦と同じ終わり方を通り、その土地の手配度を 10 下げる
        （実機。自分で `逃げる` を押した1回で 0 → −10。逃走5回で 45 → −5 とも合う）。
        負けを逃走扱いで切り上げても同じ罰を受ける。どちらも戻す。
        下がる時機が終わり方の前か後かは測っていないので、控えるのは試合の前にする。
        勝った試合では控えを捨てる（勝つと +5 になるが、それには触らない）。
        """
        state["lawful_guard"] = None
        if not (SURVIVE_DEFEAT or NO_WANTED_ON_ESCAPE):
            return
        player = getattr(app, "player", None)
        area_id = ui.area_id_of(ui.current_area(app))
        before = ui.lawfulness_of(ui.area_record(player, area_id))
        if before is None:
            write("WARN lawfulness: cannot read it for area {!r}; a drop cannot be undone"
                  .format(area_id))
            state["lawful_guard"] = None
            return
        state["lawful_guard"] = {"area": area_id, "value": before, "signals": 0,
                                 "armed": False}

    def arm_lawfulness(why):
        """逃げて終わった試合で、控えた手配度を戻す見張りを始める。"""
        guard = state.get("lawful_guard")
        if guard is None:
            return
        if defeat.surrendering() and SURVIVE_DEFEAT:
            guard["armed"], guard["why"] = True, "losing the match"
        elif NO_WANTED_ON_ESCAPE and not defeat.surrendering():
            guard["armed"], guard["why"] = True, "fleeing the match"
        else:
            state["lawful_guard"] = None        # この終わり方では戻さない

    def restore_lawfulness(app, why):
        """控えより下がっていたら戻す。**下がった側だけ**（払って軽くなったのはそのまま）。"""
        guard = state.get("lawful_guard")
        if guard is None or app is None or not guard.get("armed"):
            return
        try:
            guard["signals"] += 1
            entry = ui.area_record(getattr(app, "player", None), guard["area"])
            now_value = ui.lawfulness_of(entry)
            if now_value is not None and now_value < guard["value"]:
                if ui.set_lawfulness(entry, guard["value"]):
                    write("lawfulness: {}: undid the drop from {}, area {} {} -> {}"
                          .format(why, guard.get("why"), guard["area"], now_value,
                                  guard["value"]))
                    state["lawful_guard"] = None
                    return
                write("WARN lawfulness: {}: cannot write it back, area {} {}".format(
                    why, guard["area"], now_value))
            if guard["signals"] > LAWFUL_WATCH_SIGNALS:
                write("lawfulness: stopped watching area {} (no drop seen)".format(guard["area"]))
                state["lawful_guard"] = None
        except Exception:
            ctx.log_exc("colosseum: cannot put the lawfulness back")
            state["lawful_guard"] = None

    def refresh_choice_buttons(self):
        """画面が整った合図。逃げて終わった後、下がった手配度をここで拾う（316 と同じ時機）。"""
        guard = state.get("lawful_guard")
        if guard is not None and guard.get("armed"):
            restore_lawfulness(self, "screen settled")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    choices.provide(ctx, screen, after=refresh_choice_buttons)

    @ctx.wrap("__main__:InstantaleApp.remove_party_member", required=False, safe=True)
    def remove_party_member(orig, self, *args, **kwargs):
        """闘技場の試合で一覧から外される仲間の値を控える（試合の終わりに戻すため）。

        主人公はローダの `defeat` が控えて切り上げで戻す。仲間は試合の終わり方の前後で戻す。
        仲間は倒れると一覧から外されたままで、一覧に居る仲間はもともと居場所を持たないので、
        世界のどこにも居なくなった（実機。素のゲームでも同じ。GAME.md §2.10）。
        外される前の居場所も控えるが、普段は空で使われない。
        逃げる者も同じ入口を通るが、そちらはゲームが戻すので、控えても使われない。
        """
        try:
            member_id = frames.arg(args, kwargs, "member_id", 0)
            if SURVIVE_DEFEAT and getattr(self, "in_colosseum_battle", False):
                party = getattr(self, "party", None)
                if isinstance(party, dict) and member_id in party \
                        and member_id != PLAYER_KEY:
                    value = party[member_id]
                    state["fallen"][member_id] = {
                        "value": value,
                        "places": dict((name, getattr(value, name, None))
                                       for name in MEMBER_PLACE_ATTRS)}
        except Exception:
            ctx.log_exc("colosseum: cannot keep a member leaving the party")
        return orig(self, *args, **kwargs)

    def hand_over_fallen(app):
        """倒れた仲間を体力 1 にして預かりへ入れ、ゲームに一覧へ戻させる（主人公と同じ手）。"""
        fallen = state.get("fallen") or {}
        party = getattr(app, "party", None)
        escaped = getattr(app, "escaped_member_in_battle", None)
        if not fallen or not isinstance(party, dict) or not isinstance(escaped, dict):
            return
        for member_id, kept in fallen.items():
            if member_id in party or member_id in escaped:
                continue
            value = kept["value"]
            hp = getattr(value, "current_hp", None)
            if frames.is_number(hp) and hp <= 0:
                value.current_hp = SURVIVE_HP
            escaped[member_id] = value
            write("fallen: handed {} ({}) to escaped_member_in_battle, hp {} -> {}".format(
                member_id, getattr(value, "name", "?"), hp, getattr(value, "current_hp", None)))

    def restore_fallen(app, where):
        """試合の終わり方の後、戻っていない仲間を戻し、空になった居場所を控えた値へ戻す。"""
        fallen = state.get("fallen") or {}
        if not fallen:
            return
        # 戻し方はローダの語彙（`107_` / `147_` / 窓口 `defeat` と同じ1つ）。
        back, _missing = ui.put_back_party(
            app, [(member_id, kept["value"]) for member_id, kept in fallen.items()])
        for member_id, kept in list(fallen.items()):
            value = kept["value"]
            if member_id in back:
                write("WARN fallen: {}: the game did not bring {} back; put back by hand".format(
                    where, member_id))
            else:
                write("fallen: {}: {} ({}) is back in the party".format(
                    where, member_id, getattr(value, "name", "?")))
            for name, before in kept["places"].items():
                if getattr(value, name, None) is None and before is not None:
                    try:
                        setattr(value, name, before)
                        write("fallen: {}: put {}.{} back".format(where, member_id, name))
                    except Exception:
                        ctx.log_exc("colosseum: cannot put {}.{} back".format(member_id, name))
        fallen.clear()

    # 試合の終わり方の前後はローダの窓口 battles（TECH.md §3.3.21）。後の処理は orig が投げても来る（always=True）。
    def escaped_before(call):
        """闘技場から逃げた（負けて切り上げた）試合の終わりの前。倒れた仲間を預ける。

        闘技場の旗は終わり方の後で下りるので、闘技場の試合かは orig の前に読んで後の処理へ渡す（`call.memo`）。
        """
        app = call.app
        arena = bool(getattr(app, "in_colosseum_battle", False))
        if arena:
            try:
                hand_over_fallen(app)
            except Exception:
                ctx.log_exc("colosseum: cannot hand over the fallen members")
            # 前の処理が投げると窓口が握って memo が None になり、預けた仲間を後の処理で戻さなくなる。
            try:
                arm_lawfulness("escaped")
            except Exception:
                ctx.log_exc("colosseum: cannot arm the lawfulness watch")
        return arena

    def escaped_after(call):
        """逃げた試合の終わりの後。倒れた仲間を連れて戻り、下がった手配度を拾う。"""
        if not call.memo:
            return
        app = call.app
        try:
            restore_fallen(app, "escaped")
        except Exception:
            ctx.log_exc("colosseum: cannot bring the fallen members back")
        restore_lawfulness(app, "escaped")

    battles.on(OWNER, ctx, (battles.END_NORMAL,), before=escaped_before, after=escaped_after,
               always=True, write=write)

    # -------------------------------------------------------------- 懸賞金
    def prize_text(context, app):
        """懸賞金の文の額を、こちらが払う額に書き換える（ローダの窓口 `text_filters`）。

        試合の終わりの間（`state["reward"]`）だけ働く。
        書き換えられた回だけ、後で所持金の差額を足す（食い違わせないため）。
        """
        pending = state.get("reward")
        if not pending or not isinstance(context, str) or not is_prize_text(context):
            return None
        base = ui.parse_coin(context)
        if base is None or base <= 0:
            return None
        want = max(0, int(round(base * pending["mult"])))
        rewritten = replace_amount(context, base, want)
        if rewritten is None:
            write("WARN reward: cannot rewrite the amount in {!r}".format(context))
            return None
        pending["base"], pending["want"] = base, want
        write("reward: {} -> {} (x{:.2f})".format(base, want, pending["mult"]))
        return rewritten

    text_filters.on(OWNER, ctx, prize_text, write=write)

    def settle(app, before):
        """ゲームが入れた額と、こちらが言った額の差を埋める。"""
        pending = state.get("reward") or {}
        want = pending.get("want")
        if want is None:
            return                      # 文が来なかった（勝っていない・書き換えられなかった）
        after = ui.gold_of(app)
        if not isinstance(before, int) or not isinstance(after, int):
            return
        moved = after - before
        if moved <= 0:
            write("WARN reward: the game paid {} but we promised {}".format(moved, want))
            return
        diff = want - moved
        if diff == 0:
            return
        ui.add_gold(app, diff, refresh=True, on_error=lambda msg:
                    write("WARN reward: cannot correct: {}".format(msg)))
        write("reward: the game paid {}, we promised {}; corrected {:+d}".format(
            moved, want, diff))

    def won_before(call):
        """勝った試合の終わりの前。倒れた仲間を預け、懸賞金に倍率を乗せる印を立てる。

        所持金は終わり方の中で動き（実機）、文の額は orig の中で `prize_text` が `state["reward"]` を見て書き換える。
        倍率を乗せる回は、控えた所持金を後の処理へ渡す（`call.memo`）。
        """
        app = call.app
        try:
            hand_over_fallen(app)
        except Exception:
            ctx.log_exc("colosseum: cannot hand over the fallen members")
        state["lawful_guard"] = None            # 勝った試合の手配度には触らない
        rank = None
        try:
            rank = expected_rank(app)
        except Exception:
            ctx.log_exc("colosseum: cannot read the opponent's rank")
        multiplier = 1.0
        try:
            multiplier = reward_multiplier(app, rank)
        except Exception:
            ctx.log_exc("colosseum: cannot work out the prize")
        if multiplier == 1.0:
            return None
        before = ui.gold_of(app)
        state["reward"] = {"mult": multiplier, "base": None, "want": None}
        return {"before": before}

    def won_after(call):
        """勝った試合の終わりの後。懸賞金の差を埋めてから、倒れた仲間を連れて戻る。"""
        app = call.app
        if call.memo is not None:
            try:
                settle(app, call.memo.get("before"))
            except Exception:
                ctx.log_exc("colosseum: cannot settle the prize")
            state["reward"] = None
        try:
            restore_fallen(app, "won")
        except Exception:
            ctx.log_exc("colosseum: cannot bring the fallen members back")

    battles.on(OWNER, ctx, (battles.END_COLOSSEUM,), before=won_before, after=won_after,
               always=True, write=write)

    # -------------------------------------------------------- 死なずに退く描写
    def narration_kind(manager_name):
        """足す相手なら `"referee"` / `"summary"`。それ以外は None。"""
        if not NONLETHAL_NARRATION or not isinstance(manager_name, str):
            return None
        if manager_name.startswith(REFEREE_PREFIX):
            app = ui.find_app()
            if getattr(app, "in_colosseum_battle", False):
                return "referee"
            return None
        if manager_name in SUMMARY_MANAGERS:
            # 勝った試合は `colosseum_battle_summarizer` の中から来る。
            # 逃げた試合（こちらが負けとして切り上げた試合も）は `BattleEndManager.end_phase` から
            # 衛兵戦の名前のまま直接来るので、闘技場の旗で見分ける（旗は `end_phase` の後で下りる）。
            # 足さなかった回は、主人公が消え去る締めが書かれた（実機）。
            if state["summarizing"] > 0:
                return "summary"
            if getattr(ui.find_app(), "in_colosseum_battle", False):
                return "summary"
        return None

    # 言語別のモジュールにも当てる（相手を作る包みと同じ理由）。両方に当たると深さが2になるだけで、見分けは同じ。
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:colosseum_battle_summarizer", required=False)
    def battle_summarizer(orig, *args, **kwargs):
        """試合の要約を頼んでいる間だけ印を立てる（送り口で衛兵戦と見分けるため）。"""
        state["summarizing"] += 1
        try:
            return orig(*args, **kwargs)
        finally:
            state["summarizing"] -= 1

    def narration_manager(manager_name):
        """審判か試合の要約の頼みの名前か（窓口の絞り。闘技場かどうかは `narration_kind` で見る）。"""
        return manager_name.startswith(REFEREE_PREFIX) or manager_name in SUMMARY_MANAGERS

    # 送り口はプロバイダの初期化後に生え、ゲームが作り直す。包むのはローダの1か所（TECH.md §5.18）。
    # 前の版は `llm.on_request` と `llm.edit_turn` で同じ字を足していた。
    narration = prompts.window(OWNER, ctx, narration_manager, write=write,
                               targets=NARRATION_SEND_TARGETS)

    @narration.edit
    def nonlethal_note(p):
        """審判と試合の要約の頼みの、最後の user の末尾に一文を足す（空行で区切り、本文の末尾は削らない）。

        一文と印はプロンプトの言語（`p.lang`）で引く。英語表示の要約は日本語用の関数のプロンプトを
        英語の送り口で送る（`151_`）ので、`p.lang` は英語になり、英語の一文を足す。
        既に印が入っていれば足さない（再送や別名の送り口が重なったときの保険）。
        """
        kind = narration_kind(p.manager)
        if kind is None:
            return
        text = NONLETHAL_SUMMARY_TEXT if kind == "summary" else NONLETHAL_TEXT
        if p.append(t(text, _lang=p.lang), role="user", last=True,
                    unless=t(NONLETHAL_MARK, _lang=p.lang), sep=NONLETHAL_SEP, strip=False):
            write("nonlethal: {} ({})".format(p.manager, kind))

    ctx.log("colosseum custom: ready")
