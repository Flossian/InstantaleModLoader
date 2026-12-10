# -*- coding: utf-8 -*-
"""機能調整: 宿の宿泊（期間・部屋の名前・宿代）を設定で変えられるようにする。

素のゲームの宿泊は、期間が3か月+年齢加算、部屋が4つに固定されている。
宿泊の流れ・`quality` の実値・日数と宿代が `VacationStartManager.execute` の中で
1回ずつ動くこと・LLM の本文に月数が焼き込まれていることが判明している(GAME.md
§2.17)。
この MOD は期間・部屋の呼び名・宿代を mod.json の設定から変えられるようにする。
既定値はすべて素のゲームの値（期間は「デフォルト」＝ゲームのまま）で、
そのままなら挙動は何も変わらない。
変えた項目だけが効く。

変更点は7つ。

| 何を変えるか | どこで変えるか |
|---|---|
| 部屋の名前・宿代・ボタンの表示 | ローダの窓口 `prices` に答え（額・呼び名・ボタンの形）を置く。ボタンの書き直し・手持ちの断り・前払い調整はローダの宿代の関所（`prices.install_inn`。TECH.md §3.3.4）が持つ |
| 宿泊期間（月単位） | `DisplayVacationChoice.__init__` に渡る `period_months` を差し替える |
| 宿泊期間（週単位） | `period_months` は 1 にして、宿泊の窓の間だけローダの日数送りの関所へ「残りは何日か」を出す |
| LLM の描写の月数 | 窓の間だけ、ゲームの頼みの本文の `数ヵ月の宿泊` を実際の期間へ（ローダの窓口 `prompts.window` の後の段） |
| 宿の主への指示文 | `conversation_facilitator` と `_after_retrieval` の `response_prompt_instruction` の一文を、今の期間・部屋の名前・宿代へ（ローダの `modnpc` の `prompt` の口。日本語の文も英語の文も） |
| 宿の主の記録 | `VacationStartManager.execute` の間（ローダの窓口 `stays`）に主の `life_log` へ増えた記録の期間・部屋の名前・日付の範囲を実際の値へ |
| 主人公の活動の記録 | 宿泊の各段の間に主人公の `life_log` へ増えた `生活の記憶` の日付の範囲を、週単位の日数へ |

ボタンに出す期間・料金は設定値そのもので、ゲームに渡す値も同じ設定値。
年齢の加算まで含めて`compute_stay` の1か所から出すので食い違わない。

留意点:

- 週単位は「`months=1` ＋ 日数の予算」で作る。
  ゲームの宿泊は月単位しか無いので、部屋代1回ぶんの最小の宿泊として進めさせ、
  窓の間に進む日数の合計だけを設定の日数へ切り詰める。
  切り詰めるのは**ローダの関所**（`durations`。TECH.md §3.3.3）で、
  `elapse_days` はこちらでは包まない。こちらは窓の間だけ「残りの予算まで」と望みを出す。
  予算は `VacationStartManager.execute` ごとに積み直すので、
  連泊（`まだ宿泊する`）の2周目も同じ日数になる。
  日数送りが `elapse_days` を通らないビルドへの保険として活動マネージャにも窓を張ってあり（`STAY_WINDOW_MANAGERS`）、
  1日も消費されないまま終わったら WARN を残す。
  窓の外の日数送り（エリア移動・依頼）には1バイトも触らない
- 年齢の加算はゲームの仕様に寄せる。
  ゲーム自身の期間が年齢の変動式なので、
  選んだ期間にも加算を掛けられる（`AGE_BONUS`。既定 ON）。
  `app.player.age` が数字として読めなければ加算なしに倒してログに残す
- 週単位のときは LLM の描写の月数も直す。
  錨は後ろの語（`の宿泊` / `の滞在` / `の休暇`）に打つので、
  人生ログや会話の記憶に混じった「数ヵ月」には当たらない。
  `の休暇` は交流の締めの「このエリアで数ヵ月の休暇におけるある一日の行動として」（VERIFICATION.md §3.147）。
  月単位のときは触らない。
  宿泊の途中のセーブを読み込んだ回は、宿泊の開始（日数の予算を積む所）を通らない。
  そのときは活動の窓の間だけ、設定の期間を文の書き替えにだけ使う（日数は宿泊の開始で進み終わっている）
  仕掛け口はローダの窓口 `prompts.window` の後の段（`late`。TECH.md §5.18）。
  ローカルもクラウドも、日本語用も言語別のモジュールも同じ送り口を通る。
  前の版は `llm.wrap_outgoing` だった（`LlamaCppClient.chat` だけに仕掛けるとクラウド実行で丸ごと落ちる。`119_` が踏んだ）。
  当たらなかった本文はその一節だけログへ残す
- 部屋の見分け・ラベルの素の料金の控え・前払い調整・精算は、ローダの宿代の関所が持つ
  （`prices.install_inn`）。
  街の出来事（`338_`）のような宿代へ倍率を掛ける MOD が、この MOD の答えの上に段を重ねられるようにするため。
  こちらは部屋ごとの答え（額・呼び名・ボタンの形）を置くだけで、素のままの部屋では答えない
- 宿泊のボタンは、ゲームのボタンと同じ spec の写しを今の期間の文言で出す（窓口 `choices` の宣言型の口、`replace`）。
  ゲームのボタンは書き換えないので、セーブにはゲームの文言が残り、この MOD を外しても押下の挙動は壊れない。
  `306_party_train_exp` も `VacationTrainManager.execute` を包むが、
  こちらは外側から重なるだけ

遊び方の説明は MODS.md の `315_` の項、検証の経過は VERIFICATION.md §3.28。

宿の主に渡る2つの文も今の設定に揃える（GAME.md §2.17、VERIFICATION.md §3.28）。
会話の指示文（`response_prompt_instruction`）の期間・部屋の名前・宿代と、宿泊のたびに主の `life_log` へ入る記録。
主人公の活動の記録（文に期間は無い）も、週単位なら日付の範囲を実際の日数へ縮める。
"""

import sys
import re
import time

from instantale_modloader import choices, durations, frames, i18n, llm, modnpc, prices, prompts, stays, text_filters, ui

#: 画面の文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

LOG_BASENAME = "vacation_custom.log"

#: 控えの置き場（`sys` の属性名）。注入し直しをまたいで残す。
STATE_STORE_ATTR = "__instantale_vacation_custom_store__"

# `choices.provide` に渡す `ui.Screen` の印。キーは他の MOD と別にして持つ（TECH.md §3.3）。
MARK = "mod_vacation_custom"

# ---------------------------------------------------------------- 設定（mod.json）
# ここの定数だけが GUI から変えられる（ローダは入口モジュールのグローバルへ書き込む。TECH.md
# §3.8）。
# 他のファイルへ移さないこと。
# 既定値はすべて素のゲームの値。
# 素の値のままなら、この MOD はその項目に一切触らない。
# 変えた項目だけが効く。
# 素の値との照合は下の GAME_* 定数。
# 宿泊期間。
# 選択式で、**「デフォルト」でゲームのまま**（素の期間は年齢の変動式。
# モジュール docstring を参照）。
STAY_LENGTH = "デフォルト"

# 年齢による期間の加算（ON/OFF）。
# 「デフォルト」以外を選んだときだけ意味を持つ。
AGE_SCALING = True

# 部屋の名前と宿代。
# 部屋は4つで、料金の素の値は実測（ボタンのラベル 0/10/100/1000。
# 犬小屋は実機で見つかった）。
KENNEL_NAME = "犬小屋"
KENNEL_PRICE = 0
SIMPLE_NAME = "簡易寝台"
SIMPLE_PRICE = 10
PRIVATE_NAME = "個室"
PRIVATE_PRICE = 100
LUXURY_NAME = "高級個室"
LUXURY_PRICE = 1000

# ボタンの表示テンプレート。
# 名前か料金を変えた部屋だけこれで表示し直す（素のままならゲームの表示をそのまま残す）。
ROOM_BUTTON = "{name}({price}G)"

# 宿泊期間のボタンの表示。
# 期間が「デフォルト」以外のときだけこれで表示し直す。
# {length} は加算後の期間（`2週間` / `4ヵ月`）。
STAY_BUTTON = "宿泊する({length})"

# 週単位のときの「Nヵ月泊まることにした。」の置き換え。
# 空でゲームのまま（そのときは文言が `1ヵ月`、実際の日数が設定値、
# という食い違いを承知の上）。
# 月単位のときはゲームが正しい月数を言うので触らない。
STAY_TEXT = "{length}泊まることにした。"

# AI に渡る文の宿泊の話を、実際の期間・部屋の名前・宿代に揃えるか。
# ゲームは「このエリアで数ヵ月の宿泊をし」（週単位の描写）、宿の主への指示文、
# 主の記録に素の値を焼き込んでいるので（実測）、
# これを切ると**描写と宿の主だけが素の期間と値段を言い続ける**。
LLM_STAY_WORDING = True

# 訳を引く原文（`STAY_BUTTON` / `STAY_TEXT` の既定値と同じ文字列。TECH.md §5.17）。
# 設定の値がこの形のときだけ画面の言語で引く。手で書き換えた形は書いたまま出す。
DEFAULT_STAY_BUTTON_TEXT = i18n.mark("宿泊する({length})")
DEFAULT_STAY_TEXT_TEXT = i18n.mark("{length}泊まることにした。")
# 画面に出す期間の呼び名（`compute_stay` の `length` と同じ形）。`length` そのものは
# LLM へ渡る文と記録にも入るので原文のまま持ち、画面に出す所でだけこれで引き直す。
WEEKS_TEXT = i18n.mark("{n}週間")
MONTHS_TEXT = i18n.mark("{n}ヵ月")
# 1 のときの呼び名（1 と 2 以上で語形が変わる言語のために分けて持つ。日本語では上と同じ字になる）。
WEEK_TEXT = i18n.mark("1週間")
MONTH_TEXT = i18n.mark("1ヵ月")
LENGTH_RE = re.compile(r"^(\d+)(週間|ヵ月)$")

# ---------------------------------------------------------------- コード側の設定
# 期間の選択肢。
# 値は (単位, 数)。
# 「デフォルト」だけ None（ゲームのまま）。
STAY_CHOICES = {
    "デフォルト": None,
    "1週間": ("week", 1),
    "2週間": ("week", 2),
    "1ヵ月": ("month", 1),
    "2ヵ月": ("month", 2),
    "3ヵ月": ("month", 3),
    "4ヵ月": ("month", 4),
    "6ヵ月": ("month", 6),
}

# 年齢による加算。
# (年齢の下限, 加算) を上から見る。
# 20代までは加算なし。
# 週単位なら週数に、月単位なら月数に足す（仕様情報。docstring を参照）。
AGE_BONUS = ((50, 3), (40, 2), (30, 1))

# 加算後の上限。
WEEK_MAX = 4
MONTH_MAX = 6

# 1週間＝7日。
# 1ヵ月＝30日は実測（`徒歩(3ヵ月)` = `elapse_days(90)`。GAME.md §2.18）。
WEEK_DAYS = 7

# 素のゲームの部屋。
# **`quality` の実値 → 部屋**（実機で観測。
# `VacationStartManager` の `args` の2番目。GAME.md §2.17）。
# **実機で観測できたものだけ書くこと**。
# ゲームの更新で語彙が変わったらここを書き直す。
GAME_QUALITIES = {"kennel": "kennel", "bunk": "simple",
                  "private_room": "private", "luxury_suite": "luxury"}

# 印（`i18n.mark`）は設定画面が既定値を画面の言語で見せるための訳のキー（ゲームの英語の部屋名）。本体は訳さない
GAME_NAMES = {"kennel": i18n.mark("犬小屋"), "simple": i18n.mark("簡易寝台"), "private": i18n.mark("個室"),
              "luxury": i18n.mark("高級個室")}
GAME_PRICES = {"kennel": 0, "simple": 10, "private": 100, "luxury": 1000}

# 「Nヵ月泊まることにした。」を見分ける手掛かり（実測の文言）。
STAY_TEXT_MARK = "泊まることにした"
# 同じ文のゲームの訳の表の原文（`pattern_dict`）。英語のゲームでは本文の1行に訳した文
# （`You decided to stay for 1 months.`）が届くので、表の今の言語の形でも見分ける（`i18n.game_patterns`。TECH.md §5.17）。
STAY_TEXT_PATTERN = r"(\d+)ヵ月泊まることにした。"

# LLM へ出ていく本文の中の月数。
# 後ろの語で錨を打つので、人生ログや会話の記憶に混じった「数ヵ月」には当たらない（実測の文言は
# `今プレイヤーキャラの…はこのエリアで数ヵ月の宿泊をし、疲労を回復した。` と、交流の締めの
# `今プレイヤーキャラはこのエリアで数ヵ月の休暇におけるある一日の行動として`）。
# 数字入りの `1ヵ月の宿泊` も拾う。
# 週単位ではゲームに 1 を渡しているため。
PROMPT_MONTHS_RE = re.compile(
    r"(?:数|[0-9０-９]+)[ヵヶカか]月(?=の(?:宿泊|滞在|休暇))")

#: 言語ごとの月数の形（`t.pick` で引き、その言語の行が無ければ英語。前は日本語の原文だった）。
#: 英語はゲームの英語のプロンプトの実物の2つに錨を打つ（TECH.md §5.3。数字入りは日本語と同じく拾う）。
#: `has spent several months staying in this area`（活動の段の始まりと交流の場面の生成）と、
#: `during several months of vacation spent in this area`（交流の締め）。
#: 休養の描写の英語の文はまだ測っていない（当たらなければ下の印でログに残る）。
PROMPT_MONTHS_PATTERNS = {
    "ja": PROMPT_MONTHS_RE,
    "en": re.compile(r"\b(?:several|[0-9]+) months?(?= (?:staying in this area|of vacation))"),
}

#: 本文へ入れる期間の呼び名は、画面の呼び名と同じ原文（`WEEK_TEXT` など）をプロンプトの言語で引く（`prompt_length`）。
#: 日本語は `length` をそのまま入れる。前はコードの英語の表（`PROMPT_LENGTH_FORMS`）で、`lang/en.json` と同じ字だった。

# 宿泊の話に見えるのに手掛かりへ当たらなかった本文の印。
# 活動ごとのプロンプトの実文言は、
# まだ全部を読めていない（`out/events.log` は長い行を途中で切る）。
# だから**当たらなかった側を実機から拾う**ための口を置く。
PROMPT_MISS_MARKS = ("の宿泊", "の滞在")
#: 言語ごとの印（`t.pick` で引き、その言語の行が無ければ英語。前は日本語の原文だった）。
PROMPT_MISS_MARKS_BY_LANG = {"ja": PROMPT_MISS_MARKS, "en": ("several months",)}

# 宿の主との会話の LLM（`response_prompt_instruction` を受ける2本。recon の signatures.json）。
# 引数はローダの `modnpc` の `prompt` の口が名前で渡す。
KEEPER_TALK_SITES = ("conversation_facilitator", "conversation_facilitator_after_retrieval")

# 宿の主への指示文の一文（exe の定数。GAME.md §2.17）。
# 金額の後ろは見ない。`130_` が `scripts.languages:tr` の段で `10G` を `10円` へ直していることがあるため。
INN_TERMS_RE = re.compile(
    r"(\d+)ヵ月単位の宿泊が可能であり、前払いで簡易寝台.*?、個室.*?、高級個室.*?が必要な事")
INN_TERMS = i18n.mark("{length}単位の宿泊が可能であり、前払いで{simple}{simple_price}G、"
                      "{private}{private_price}G、{luxury}{luxury_price}Gが必要な事")
INN_TERMS_MARK = "宿泊をしたいと伝えられた場合"
INN_KENNEL_TEXT = "犬小屋なら宿泊無料であることも"
INN_KENNEL_FREE = i18n.mark("{name}なら宿泊無料であることも")
INN_KENNEL_PAID = i18n.mark("{name}なら{price}Gで泊まれることも")
#: 指示文の言語ごとの目印・一文の正規表現・犬小屋の句（`INN_TERMS_MARK` / `INN_TERMS_RE` / `INN_KENNEL_TEXT` の組）。
#: 指示文はゲームが訳の表（`scripts.languages:tr`）に通してから会話の関数へ渡すので、言語は文に在る目印で見分ける。
#: 英語の文はゲームの訳の表の正規表現の行の英語（`out/language_probe/pattern_dict.json`）:
#: `explain that stays are available in units of \1 months, and that upfront payment is required: 10G for a simple bunk, ...`。
#: ただしゲームのその行は月数の所が `(\\d+)` で数字に当たらず、今の版の英語表示では日本語の文のまま届くと読める
#: （その日本語の文は日本語の行で直す）。英語の行は、文が英語で届いたときのため。
#: 書き換える一文と犬小屋の句は `INN_TERMS` などの原文を、見分けた言語で引く（`lang/en.json`）。
INN_TERMS_ROWS = {
    "ja": (INN_TERMS_MARK, INN_TERMS_RE, INN_KENNEL_TEXT),
    "en": ("When told they want lodging",
           re.compile(r"stays are available in units of (\d+ months?), and that upfront payment is required: "
                      r".*? for a simple bunk, .*? for a private room, and .*? for a luxury private room"),
           "that the doghouse is free"),
}
#: 指示文に書く部屋の呼び名の、素のままの部屋の形（文脈つきのキー。英語はゲームの指示文の語 `a simple bunk` など）。
#: 名前を設定で変えた部屋は、設定の名前をそのまま書く。日本語は設定の名前（素なら原文と同じ字）。
INN_ROOM_WORDS = {"kennel": i18n.mark("犬小屋", _ctx="指示文"), "simple": i18n.mark("簡易寝台", _ctx="指示文"),
                  "private": i18n.mark("個室", _ctx="指示文"), "luxury": i18n.mark("高級個室", _ctx="指示文")}

# 宿泊のたびに宿の主の `life_log` へ入る記録（exe の定数と `out/npc_memory.log` の実物）。
# `〈生活の記憶〉<主人公>を高級個室に1ヵ月間宿泊させた。\n`
KEEPER_MEMORY_RE = re.compile(
    r"(〈生活の記憶〉.*?を)(犬小屋|簡易寝台|個室|高級個室)に(\d+ヵ月間)宿泊させた")
# 主人公の活動の記録の印（`〈生活の記憶〉…しばらく休暇をとり`、`<生活の記憶>…自己鍛錬に費やした`）。
KEEPER_MEMORY_MARK = "生活の記憶"
# 日本語でない世界で組み直す宿の主の記録（`mark` は印のゲームの訳）。ゲームはこの記録の部屋の名前だけを訳して書き、
# `KEEPER_MEMORY_RE` に合わない（英語の世界では `〈生活の記憶〉…をPrivate Roomに1ヵ月間宿泊させた。`。GAME.md §2.17）。
KEEPER_RECORD_TEXT = i18n.mark("〈{mark}〉{name}を{room}に{length}宿泊させた。")

# 週単位の日数の予算を数える宿泊のマネージャ（すべて targets.txt の実在クラス）。
# `VacationStartManager` は自前の窓（宿代）で数えるのでここには入れない。
STAY_WINDOW_MANAGERS = (
    "VacationRestManager",
    "VacationTrainManager",
    "VacationLaborManager",
    "VacationSocializeManager",
    "VacationSocializeResolveManager",
    "VacationBeggingManager",
    "VacationEndManager",
)
#: そのうちローダの窓口 `stays` が包むもの（`REST` / `END`）。残りはこの MOD が自分で包む。
STAY_GATED_MANAGERS = ("VacationRestManager", "VacationEndManager")

#: 設定のテンプレートを埋める（知らない変数名は残し、通貨の表記を今の表記へ直す）。
#: ローダの語彙（`314_` / `315_` / `332_` で共有）。
fmt = ui.fill_template


def parse_age(value):
    """`app.player.age` から年齢を読む。型が未実測なので数字ならなんでも拾う。"""
    if value is None:
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        match = re.search(r"\d+", str(value))
        if match is None:
            return None
        try:
            return int(match.group(0))
        except ValueError:
            return None


def compute_stay(choice, age, scaling):
    """選んだ期間と年齢から、実際の期間を出す。「デフォルト」なら None。

    ボタンの表示・`period_months` の差し替え・日数の予算の**全部がこの1つの計算から出る**（表示と実態の一致）。
    年齢が読めないときは加算なし（`age=None`）。

    返り値: {"unit", "count", "months", "days", "length"}。
    `months` はゲームに渡す `period_months`（週単位は 1）。
    `days` は週単位の日数の予算（月単位は None ＝ ゲームの日数送りに触らない）。
    """
    base = STAY_CHOICES.get(str(choice).strip())
    if base is None:
        return None
    unit, count = base
    if scaling and age is not None:
        for floor, add in AGE_BONUS:
            if age >= floor:
                count += add
                break
    count = min(count, WEEK_MAX if unit == "week" else MONTH_MAX)
    if unit == "week":
        return {"unit": unit, "count": count, "months": 1,
                "days": count * WEEK_DAYS,
                "length": "{}週間".format(count)}
    return {"unit": unit, "count": count, "months": count, "days": None,
            "length": "{}ヵ月".format(count)}


def shown_length(length):
    """`compute_stay` の `length`（`2週間` / `4ヵ月`）を画面の言語の呼び名にする。

    日本語では同じ文字列が返る。形が違えばそのまま返す。
    """
    match = LENGTH_RE.match(str(length))
    if match is None:
        return length
    count = int(match.group(1))
    if count == 1:
        return t(WEEK_TEXT if match.group(2) == "週間" else MONTH_TEXT)
    return t(WEEKS_TEXT if match.group(2) == "週間" else MONTHS_TEXT, n=count)


def prompt_length(length, lang=None):
    """`compute_stay` の `length` を、LLM へ出ていく本文の言語 `lang`（省けばプロンプトの言語）の呼び名にする。

    日本語と、形の違う値はそのまま返す。ほかの言語は `lang/<言語>.json`（表に無い言語は英語。TECH.md §5.17）。
    """
    lang = lang or llm.prompt_language()
    match = LENGTH_RE.match(str(length))
    if lang == "ja" or match is None:
        return length
    count = int(match.group(1))
    if count == 1:
        return t(WEEK_TEXT if match.group(2) == "週間" else MONTH_TEXT, _lang=lang)
    return t(WEEKS_TEXT if match.group(2) == "週間" else MONTHS_TEXT, n=count, _lang=lang)


def is_stay_text(text):
    """本文の1行が「Nヵ月泊まることにした。」か。日本語の文は手掛かりの語で、訳した文はゲームの訳の表の形で見る。"""
    if not isinstance(text, str):
        return False
    if STAY_TEXT_MARK in text:
        return True
    return any(regex.search(text) for regex in i18n.game_patterns(STAY_TEXT_PATTERN))


def is_life_memory(content):
    """主人公の記録が `生活の記憶` の印を持つか（ゲームの訳の表に訳があればその字でも見る。TECH.md §5.17）。"""
    text = str(content)
    return any(mark in text for mark in i18n.game_forms(KEEPER_MEMORY_MARK))


def stay_button_text(length, months):
    """宿泊期間のボタンの字。設定が既定の形なら画面の言語で引く。"""
    template = str(STAY_BUTTON)
    if template == DEFAULT_STAY_BUTTON_TEXT:
        return fmt(t(DEFAULT_STAY_BUTTON_TEXT), length=shown_length(length), months=months)
    return fmt(template, length=length, months=months)


def stay_text_for(length):
    """「Nヵ月泊まることにした。」の置き換えの字。設定が既定の形なら画面の言語で引く。空ならゲームのまま。"""
    template = str(STAY_TEXT)
    if not template:
        return ""
    if template == DEFAULT_STAY_TEXT_TEXT:
        return fmt(t(DEFAULT_STAY_TEXT_TEXT), length=shown_length(length))
    return fmt(template, length=length)


def room_conf(slot):
    """その部屋の設定値。"""
    return {
        "kennel": {"name": str(KENNEL_NAME), "price": int(KENNEL_PRICE)},
        "simple": {"name": str(SIMPLE_NAME), "price": int(SIMPLE_PRICE)},
        "private": {"name": str(PRIVATE_NAME), "price": int(PRIVATE_PRICE)},
        "luxury": {"name": str(LUXURY_NAME), "price": int(LUXURY_PRICE)},
    }[slot]


def price_changed(slot):
    """その部屋の宿代が設定で変えられているか。素の値のままなら触らない。"""
    return room_conf(slot)["price"] != GAME_PRICES[slot]


def name_changed(slot):
    return room_conf(slot)["name"] != GAME_NAMES[slot]


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    write = ctx.logger(LOG_BASENAME)
    screen = ui.Screen(ctx, write, tag="vacation custom", mark=MARK)

    # **置き場は `sys`。** `apply()` は1プロセスで何度も走り、
    # 当て直しは背景スレッドの `boot()` から来る（未 import のモジュールが
    # 現れた時＝最初の LLM リクエストの時）。移動や滞在の最中にそれが挟まると、
    # ここで作り直した空の器を新しいラッパが握り、窓や予算が None のまま
    # 日数の頭打ちが効かなくなる。「2週間」の滞在が素の30日を、
    # 調整した徒歩が素の90日を消費する。
    # `311_` / `312_` が控えを `sys` に置いているのと同じ理由。
    state = getattr(sys, STATE_STORE_ATTR, None)
    if state is None:
        state = {
            # 週単位の宿泊の、いまの1泊ぶんの日数の予算。
            # {"left": 残り日数, "spent": 消費, "length": "2週間"}。
            # 月単位・デフォルトでは None。
            # `VacationStartManager.execute` ごとに積み直す。
            "block": None,
            # 宿泊のマネージャの `execute` の中に居る深さ。
            # 予算と文言の置き換えはこの窓の中でしか使わない（窓の外の日数送り・文言には
            # 1バイトも触らない）。
            "depth": 0,
            "age_warned": False,
            # 日数の予算が無いまま始まった活動の窓（宿泊の途中のセーブを読み込んだ回）で、
            # 文の書き替えにだけ使う期間（"1週間" など）。窓を全部閉じたら None。
            "wording": None,
        }
        setattr(sys, STATE_STORE_ATTR, state)
    state.setdefault("wording", None)   # 前の版の控えが `sys` に残っていても落ちない

    def slot_of_quality(quality):
        """部屋を見分ける。当たらなければ None（＝答えない）。

        `quality` はローダの宿代の関所がゲームの語彙へ直して渡す
        （語彙が変わったビルドの保険＝画面のラベルの素の額との対も、関所が持つ）。
        """
        return GAME_QUALITIES.get(str(quality))

    def player_age(app):
        """年齢。読めなければ None（加算なしに倒し、1回だけログに残す）。"""
        age = parse_age(getattr(getattr(app, "player", None), "age", None))
        if age is None and bool(AGE_SCALING) and not state["age_warned"]:
            state["age_warned"] = True
            write("age: cannot read app.player.age; staying without the "
                  "age bonus")
        return age

    def stay_for(app):
        """いまの設定と年齢での実際の期間。「デフォルト」なら None。"""
        return compute_stay(STAY_LENGTH, player_age(app), bool(AGE_SCALING))

    # 宿泊の長さはローダの窓口（`durations`）に答えを置く。
    # 読む側（自分の家の滞在を宿屋に合わせる MOD など）は窓口に聞くだけで、
    # この MOD の名前を知らない（TECH.md §3.3.2）。
    # 置くのは**関数**で、値ではない。年齢で変わるうえ、
    # 設定を変えたときに置き直す責任を読む側に持たせないため。
    # 「デフォルト」では None を返し、窓口がゲームの式へ落とす。
    # `ctx.mod_name` はフックの中では読めない（apply() の間だけ）ので、ここで控える。
    owner = ctx.mod_name or "vacation_custom"
    durations.declare(durations.INN_STAY, stay_for, owner=owner, write=write)

    # 宿代も同じ約束でローダの窓口へ置く（`prices`）。
    # 答えは額・呼び名・ボタンの形。ボタンの書き直し・手持ちの断り・前払い調整は
    # ローダの宿代の関所が引き受ける（TECH.md §3.3.4）。街の出来事（`338_`）のような段は、この額の上に掛かる。
    # 自分の建物での滞在を無料にする MOD は、ゲームに引かせてから返すのではなく、
    # 窓口で聞いた額を先に足しておく（前払い調整）。
    # 部屋が見分けられないときと、額も呼び名も素のままの部屋では None を返し、窓口がゲームの値へ落とす
    # （素の額は窓口がラベルから控える。ここで設定の額を答えると、ゲームが額を変えた版で旧い額へ書き換えてしまう）。
    def room_price_for(app, quality=None):
        slot = slot_of_quality(quality)
        if slot is None or not (price_changed(slot) or name_changed(slot)):
            return None
        conf = room_conf(slot)
        return {"price": int(conf["price"]), "name": conf["name"], "label": str(ROOM_BUTTON)}

    prices.declare(prices.INN_ROOM, room_price_for, owner=owner, write=write)
    prices.install_inn(ctx, write)

    # ============================================================ ボタンの表示
    noted = {"label": None}

    def offer(app, view):
        """`宿泊する(3ヵ月)` のボタンを今の期間の文言で出す（窓口 `choices` の `offer`。組み直しのたびに呼ばれる）。

        ゲームのボタンは書き換えず、同じ spec の写し（`replace`）を出す。押下はゲームへ流す（`on_press` 無し）。
        保存の間は窓口が写しを外すので、セーブにはゲームの文言が残る（TECH.md §3.3.14 の宣言型の口）。
        出す期間は加算後の実値（`compute_stay` の `length`）で、押したときに `period_months` へ渡す値と同じ計算から出ている。
        月単位でゲームの月数と同じになったときは文言が変わらないので出さない。
        """
        out, stay = [], None
        for entry in view.buttons:
            if not isinstance(entry, dict) or ui.spec_cls_name(entry) != "DisplayVacationChoice":
                continue
            if stay is None:
                stay = stay_for(app) or ()
            if not stay:
                break
            old = entry.get("text") or ""
            # 出すかどうかは原文の形でゲームの字と比べる（画面の言語で判断を変えない）。
            new = fmt(STAY_BUTTON, length=stay["length"], months=stay["months"])
            if new != old:
                label = stay_button_text(stay["length"], stay["months"])
                out.append(choices.Choice(label, base=entry, replace=True))
                if noted["label"] != (old, label):
                    noted["label"] = (old, label)
                    write("label: {!r} -> {!r} (stay {})".format(old, label, stay["length"]))
        return out

    # 選択肢はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。例外は窓口が捕まえて記録する。
    choices.provide(ctx, screen, offer=offer)

    # ============================================================ 宿泊期間
    @ctx.wrap("__main__:DisplayVacationChoice.__init__", required=False, safe=True)
    def vacation_choice_init(orig, self, *args, **kwargs):
        """`period_months` を設定の期間へ差し替える。渡す値を差し替えるだけ。

        部屋ボタンの `args` の月数も「Nヵ月泊まることにした。」
        の文言もここから流れるので、下流はすべて設定値で揃う。
        週単位は 1 を渡し、日数は宿泊の窓の中の予算で切り詰める（モジュール
        docstring）。
        型は来た値に合わせる（spec の args は文字列で来ることがある。
        GAME.md §2.18 の実測と同型）。
        """
        state["block"] = None               # 前の宿泊の予算はここで必ず捨てる
        # (app, period_months)。受け取った形のまま渡し、月数だけを来た側に合わせて差し替える。
        app = frames.arg(args, kwargs, "app", 0)
        period_months = frames.arg(args, kwargs, "period_months", 1)
        stay = stay_for(app)
        if stay is not None and period_months is not None:
            try:
                current = int(str(period_months))
            except (TypeError, ValueError):
                current = None
            if current is not None and current != stay["months"]:
                replacement = stay["months"]
                try:
                    replacement = type(period_months)(stay["months"])
                except Exception:
                    pass
                write("stay: period_months {!r} -> {!r} ({})".format(
                    period_months, replacement, stay["length"]))
                args, kwargs, _ = frames.replace_arg(args, kwargs, "period_months", 1, replacement)
        return orig(self, *args, **kwargs)

    # ============================================================ 宿代と予算
    # `execute` には月数と部屋が来ない。ローダの窓口 `stays` が `VacationStartManager.__init__` から控えて
    # `call.months` / `call.quality` で渡す（TECH.md §3.3.21）。

    # ------------------------------------------------ 宿の主の記録
    def keeper_memory_mark(app):
        """宿の主と、宿泊の前の記録の件数を控える。主が読めなければ None。"""
        if not LLM_STAY_WORDING:
            return None
        try:
            location = ui.current_facility(app)     # ロード直後の施設 id の文字列も引き当てる
            keeper = ui.character_of(app, getattr(location, "owner", None))
            logs = getattr(keeper, "life_log", None)
            if not isinstance(logs, list):
                return None
            return {"keeper": keeper, "size": len(logs)}
        except Exception:
            ctx.log_exc("vacation custom: cannot read the keeper's memory")
            return None

    def keeper_record(app, slot, length, lang):
        """日本語でない世界の、宿の主の記録の1行（世界の言語 `lang`）。主人公の名前か部屋が読めなければ None。"""
        name = getattr(getattr(app, "player", None), "name", None)
        if not isinstance(name, str) or not name or slot not in GAME_NAMES:
            return None
        room = room_conf(slot)["name"] if name_changed(slot) else i18n.game(GAME_NAMES[slot])
        return t(KEEPER_RECORD_TEXT, _lang=lang, mark=i18n.game(KEEPER_MEMORY_MARK), name=name, room=room,
                 length=prompt_length(length, lang)) + "\n"

    def correct_memory_range(entry, days, today):
        """週単位の記録の日付の範囲を実際の日数へ縮める。

        ゲームは宿泊を終えた日を `day_end`、その月数×30日前を `day_start` に書く（GAME.md §2.17）。
        """
        start, end = entry.get("day_start"), entry.get("day_end")
        if not isinstance(start, int) or not isinstance(end, int) or end - start <= days:
            return                          # 実際の日数に収まる記録（1日の出来事など）はそのまま
        if end == today:
            entry["day_start"] = end - days
        else:
            write("WARN memory: the range {}-{} does not end today ({}); kept as is".format(
                start, end, today))

    def correct_keeper_memory(app, mark):
        """宿泊の間に主の記録へ増えた1行を、実際の期間・部屋の名前・日付の範囲へ直す。

        増えた分だけを見るので、前からある記録には触らない。
        """
        if mark is None:
            return
        try:
            block = state["block"]
            logs = getattr(mark["keeper"], "life_log", None)
            added = logs[mark["size"]:] if isinstance(logs, list) else []
            names = {name: slot for slot, name in GAME_NAMES.items()}

            def reword(match):
                length = block["length"] if block is not None else match.group(3)
                return "{}{}に{}宿泊させた".format(
                    match.group(1), room_conf(names[match.group(2)])["name"], length)

            world = i18n.context().world
            for entry in added:
                content = entry.get("content") if isinstance(entry, dict) else None
                if not isinstance(content, str):
                    continue
                if KEEPER_MEMORY_RE.search(content) is None:
                    # 日本語でない世界は、週単位の宿泊の記録を実際の値で組み直す（`151_` が先に訳していても同じ）
                    rebuilt = None
                    if world != "ja" and block is not None and is_life_memory(content):
                        rebuilt = keeper_record(app, mark.get("slot"), block["length"], world)
                    if rebuilt is None:
                        continue
                    correct_memory_range(entry, int(block["days"]), ui.game_day(app))
                    entry["content"] = rebuilt
                    write("memory: {!r} {}-{}".format(rebuilt.strip(), entry.get("day_start"), entry.get("day_end")))
                    return
                replaced = KEEPER_MEMORY_RE.sub(reword, content)
                if block is not None:
                    correct_memory_range(entry, int(block["days"]), ui.game_day(app))
                if replaced != content:
                    entry["content"] = replaced
                write("memory: {!r} {}-{}".format(
                    replaced.strip(), entry.get("day_start"), entry.get("day_end")))
                return
            write("memory: no new stay record on the keeper ({} added)".format(len(added)))
        except Exception:
            ctx.log_exc("vacation custom: cannot correct the keeper's memory")

    # ------------------------------------------------ 主人公の活動の記録
    def player_memory_mark(app):
        """週単位の宿泊の活動の前に、主人公の記録の件数を控える。対象でなければ None。"""
        if not LLM_STAY_WORDING or state["block"] is None:
            return None
        logs = getattr(getattr(app, "player", None), "life_log", None)
        return len(logs) if isinstance(logs, list) else None

    def correct_player_memory(app, size):
        """活動の間に主人公の記録へ増えた `生活の記憶` の範囲を実際の日数へ縮める。文に期間は無い。"""
        block = state["block"]
        if size is None or block is None:
            return
        try:
            logs = getattr(getattr(app, "player", None), "life_log", None)
            for entry in logs[size:] if isinstance(logs, list) else ():
                if isinstance(entry, dict) and is_life_memory(entry.get("content")):
                    correct_memory_range(entry, int(block["days"]), ui.game_day(app))
                    write("memory: player {!r} {}-{}".format(
                        str(entry.get("content")).strip(), entry.get("day_start"), entry.get("day_end")))
        except Exception:
            ctx.log_exc("vacation custom: cannot correct the player's memory")

    def start_before(call):
        """宿泊の開始の間だけ窓を開け、週単位の予算を積み直す（宿代は関所が持つ。窓口 `stays` の `START` の前）。

        連泊（`まだ宿泊する`）も同じ窓を通るので、週単位の予算も積み直る。
        戻り値（宿の主の記録の控え）は `start_after` に `call.memo` で渡る。
        """
        app = call.app
        # ---- 週単位の予算。ゲームに渡した月数（=1）の宿泊にだけ積む。
        #      設定を途中で変えた・素の宿泊が進行中、という月数が合わない
        #      宿泊では積まない（文言も日数もゲームのまま）。
        try:
            stay = stay_for(app)
            if stay is not None and stay["days"] is not None \
                    and call.months == stay["months"]:
                state["block"] = {"left": int(stay["days"]), "spent": 0,
                                  "days": int(stay["days"]),
                                  "length": stay["length"],
                                  # この宿泊が始まった時刻（ローダの関所が
                                  # 「先に始まった事情が決める」で使う）。
                                  "since": time.time()}
                write("stay: block of {} day(s) for {} (quality {!r})".format(
                    stay["days"], stay["length"], call.quality))
            else:
                state["block"] = None
        except Exception:
            ctx.log_exc("vacation custom: cannot open the day budget")
            state["block"] = None
        memory = keeper_memory_mark(app)
        if memory is not None:
            memory["slot"] = GAME_QUALITIES.get(call.quality)
        state["depth"] += 1
        return memory

    def start_after(call):
        """抜けるときに、ゲームが宿の主へ書いた記録を実際の値へ直す（元の処理が投げても来る）。"""
        state["depth"] -= 1
        correct_keeper_memory(call.app, call.memo)

    stays.on(owner, ctx, (stays.START,), before=start_before, after=start_after, always=True, write=write)

    # ------------------------------------------------ 週単位の予算が効く窓
    def wording_for(app, months):
        """日数の予算が無い活動の窓で、文の書き替えに使う期間。週単位でなければ None。

        宿泊の途中のセーブを読み込むと、宿泊の開始を通らずに活動を選べる。
        そのときゲームのプロンプトは「数ヵ月」のままなので、設定の期間を文にだけ当てる。
        活動に渡った月数が読めて、設定の月数（週単位は 1）と違う宿泊には当てない（予算と同じ条件）。
        """
        stay = stay_for(app)
        if stay is None or stay["days"] is None:
            return None
        if months is not None and months != stay["months"]:
            return None
        return stay["length"]

    def window_open(app, months=None):
        """宿泊の各段の間だけ窓を開ける。日数の予算はこの窓の中だけ。主人公の記録の控えを返す。"""
        memory = player_memory_mark(app)
        if state["block"] is None and state["depth"] <= 0:
            try:
                state["wording"] = wording_for(app, months)
            except Exception:
                ctx.log_exc("vacation custom: cannot decide the wording of a stay under way")
                state["wording"] = None
            if state["wording"]:
                write("stay: no day budget (a stay under way at loading?); "
                      "the wording only uses {}".format(state["wording"]))
        state["depth"] += 1
        return memory

    def window_close(app, memory, ended):
        state["depth"] -= 1
        if state["depth"] <= 0:
            state["wording"] = None
        correct_player_memory(app, memory)
        if ended:
            block = state["block"]
            state["block"] = None
            if block is not None and block["spent"] == 0:
                write("WARN stay: the {} block ended with no "
                      "elapse_days call; this build may not elapse "
                      "the stay through elapse_days -- run "
                      "218_probe_vacation".format(block["length"]))

    # 休養と終わりはローダの窓口 `stays`（`REST` / `END`）。元の処理が投げても窓を閉じる（always）。
    stays.on(owner, ctx, (stays.REST, stays.END), before=lambda call: window_open(call.app, call.months),
             after=lambda call: window_close(call.app, call.memo, call.kind == stays.END),
             always=True, write=write)

    # 窓口の無い段（鍛錬・労働・交流・物乞い）は自分で包む。
    def install_stay_window(cls_name):
        @ctx.wrap("__main__:{}.execute".format(cls_name), required=False)
        def stay_window(orig, self, *args, **kwargs):
            app = getattr(self, "app", None) or ui.find_app()
            memory = window_open(app, stays.terms_of(self)[0])
            try:
                return orig(self, *args, **kwargs)
            finally:
                window_close(app, memory, False)

    for name in STAY_WINDOW_MANAGERS:
        if name not in STAY_GATED_MANAGERS:
            install_stay_window(name)

    # `elapse_days` はこちらでは包まない。包むのはローダの関所1枚だけで、
    # ここは「この宿泊であと何日進めてよいか」を答える側に回る（TECH.md §3.3.3）。
    def days_wish(app, days):
        """宿泊の窓の間だけ、**予算までの頭打ち**を望む。窓の外・月単位では None。"""
        block = state["block"]
        if block is None or state["depth"] <= 0:
            return None
        return {"days": max(0, min(int(days), block["left"])),
                "since": block.get("since")}

    def days_note(app, days, granted):
        """実際に進んだ日数を予算から引く。**他所が決めた回も来る**。"""
        block = state["block"]
        if block is None or state["depth"] <= 0:
            return
        block["left"] = max(0, block["left"] - max(0, int(granted)))
        block["spent"] += max(0, int(granted))
        if granted != days:
            write("stay: {} spent {} left {}".format(
                block["length"], block["spent"], block["left"]))

    durations.claim_days(owner, days_wish, note=days_note, write=write)
    durations.install(ctx, write)

    def stay_length():
        """いまの窓で文に当てる期間。日数の予算があればその期間、無ければ読み込んだ宿泊の期間。窓の外は None。"""
        if state["depth"] <= 0:
            return None
        block = state["block"]
        return block["length"] if block is not None else state.get("wording")

    def stay_text(context, app):
        """週単位のときだけ「1ヵ月泊まることにした。」を実際の期間に直す（ローダの窓口 `text_filters`）。

        窓の中で、名指しの手掛かりに当たった文言だけ。
        英語のゲームでは訳した文（`You decided to stay for 1 months.`）が届くので、ゲームの訳の表の形でも見る。
        テンプレートが空ならゲームのまま。
        月単位はゲームが正しい月数を言うので触らない。
        """
        length = stay_length()
        if not length:
            return None
        if is_stay_text(context) and str(STAY_TEXT):
            replaced = stay_text_for(length)
            if replaced != context:
                write("text: {!r} -> {!r}".format(context, replaced))
                return replaced
        return None

    text_filters.on(owner, ctx, stay_text, write=write)

    # ================================================ LLM へ出ていく文の月数
    def reword_months(p):
        """週単位の宿泊の間だけ、ゲームの頼みの本文の月数を実際の期間に直す（ローダの窓口 `prompts.window` の後の段）。

        窓（`state["depth"]`）はわざとスレッドをまたぐ形にしてある。
        宿泊の `execute` はワーカースレッドで走り、
        `send_request` はそこからさらに別のスレッドへ渡りうる。
        スレッドローカルにすると、渡った先で窓が閉じて見えて書き換えが落ちる。
        またいだぶん無関係な推論に当たりうるが、
        錨が `の宿泊` / `の滞在` なので実害は無い。

        書き換えに失敗しても本文はそのまま送られる（窓口が握る）。
        描写の月数がずれるだけで、遊びは止めないほうがよい。
        """
        length = stay_length()
        if not length:
            return
        # 錨と期間の呼び名はこの頼みのプロンプトの言語で選ぶ（行の無い言語は英語。TECH.md §5.17・§5.18）。
        pattern = t.pick(PROMPT_MONTHS_PATTERNS, _lang=p.lang)
        marks = t.pick(PROMPT_MISS_MARKS_BY_LANG, _lang=p.lang)
        said = prompt_length(length, p.lang)
        site = p.manager

        def reword(content):
            new = pattern.sub(said, content)
            if new != content:
                write("prompt at {}: months -> {}".format(site, said))
                return new
            # 活動ごとの実文言はまだ全部読めていない。
            # 当たらなかった側を実機から拾えるよう、
            # その一節だけ残す（前後 40 字）。
            for mark in marks:
                at = content.find(mark)
                if at >= 0:
                    write("prompt at {} kept as is: ...{}...".format(
                        site, content[max(0, at - 40):at + 40]))
                    break
            return None

        p.each(reword)

    if LLM_STAY_WORDING:
        # 週単位を選んでいなくても仕掛けておく（設定は遊んでいる最中に変わりうる）。
        # 窓の外・月単位では `reword_months` が即返るので、他の推論の邪魔はしない。
        # 宿泊の描写の頼みはどれもゲームの送り口（`llm.MANAGER_SEND_TARGETS` の `llm_manager`）を通る。
        # 前の版は `llm.wrap_outgoing` で、窓口の書き換えの後に本文を書き換えていた。同じ並びになるよう後の段（`late`）に置く。
        months = prompts.window(owner, ctx, None, write=write, late=True)
        months.edit(reword_months)

    # ================================================ 宿の主への指示文
    def room_words(app, slot, quality):
        """部屋の名前と、いま引かれる額（`338_` の段まで込み）。"""
        conf = room_conf(slot)
        price = prices.inn_room(app, quality, write=write)
        return conf["name"], conf["price"] if price is None else price

    def inn_language(text):
        """指示文の言語（`INN_TERMS_ROWS` の目印が在る最初の言語）。宿の主の文でなければ None。"""
        for lang, row in INN_TERMS_ROWS.items():
            if row[0] in text:
                return lang
        return None

    def inn_room_name(slot, lang):
        """指示文に書く部屋の呼び名。素のままの名前なら言語 `lang` の指示文の語、変えた名前は設定のまま。"""
        if lang == "ja" or name_changed(slot):
            return room_conf(slot)["name"]
        return t(INN_ROOM_WORDS[slot], _ctx="指示文", _lang=lang)

    def reword_inn_terms(app, text):
        """指示文の期間・部屋の名前・宿代を今の値にする。宿の主の文でなければそのまま返す。

        文の言語は目印で見分け、書き換える一文もその言語で書く（日本語の文なら前と同じ字）。
        素の設定なら同じ文ができるので、何も変わらない。
        """
        if not isinstance(text, str):
            return text
        lang = inn_language(text)
        if lang is None:
            return text
        mark, terms_re, kennel_source = INN_TERMS_ROWS[lang]
        match = terms_re.search(text)
        if match is None:
            if not state.get("terms_missed"):
                state["terms_missed"] = True
                write("WARN keeper: the inn terms did not match: ...{}...".format(
                    text[text.find(mark):][:120]))
            return text
        stay = stay_for(app)
        _simple, simple_price = room_words(app, "simple", "bunk")
        _private, private_price = room_words(app, "private", "private_room")
        _luxury, luxury_price = room_words(app, "luxury", "luxury_suite")
        if stay:
            length = prompt_length(stay["length"], lang)
        elif lang == "ja":
            length = "{}ヵ月".format(match.group(1))
        else:
            length = match.group(1)         # 素の期間はゲームの文の語のまま（`3 months`）
        terms = fmt(t(INN_TERMS, _lang=lang), length=length,
                    simple=inn_room_name("simple", lang), simple_price=simple_price,
                    private=inn_room_name("private", lang), private_price=private_price,
                    luxury=inn_room_name("luxury", lang), luxury_price=luxury_price)
        kennel_price = room_words(app, "kennel", "kennel")[1]
        kennel = inn_room_name("kennel", lang)
        kennel_text = (fmt(t(INN_KENNEL_PAID, _lang=lang), name=kennel, price=kennel_price) if kennel_price
                       else fmt(t(INN_KENNEL_FREE, _lang=lang), name=kennel))
        return (text[:match.start()] + terms + text[match.end():]).replace(kennel_source, kennel_text)

    def keeper_talk(info):
        """宿の主との会話の指示文を今の値にする（ローダの `modnpc` の `prompt`。誰と話していても呼ばれる）。

        引数は窓口が名前で渡すので、位置かキーワードかを見分けなくてよい。
        """
        site, args = info.get("site"), info.get("args")
        if site not in KEEPER_TALK_SITES or not isinstance(args, dict):
            return
        try:
            text = args.get("response_prompt_instruction")
            new = reword_inn_terms(info.get("app") or ui.find_app(), text)
            if new != text:
                args["response_prompt_instruction"] = new
                write("keeper: the inn terms were reworded for {}".format(site))
        except Exception:
            ctx.log_exc("vacation custom: cannot reword the inn terms")

    if LLM_STAY_WORDING:
        modnpc.install(ctx, write=write)
        modnpc.register(owner, modnpc.ANY, prompt=keeper_talk, write=write)
    elif modnpc.ANY in modnpc.entries(owner):
        # 登録簿は注入をまたいで残るので、設定を切った回は前の注入の層を外す。
        # 自分の層が無い回は呼ばない（`unregister` は自分の層が無くても、ほかの MOD の層があれば「外した」と記録に書くため）。
        modnpc.unregister(owner, modnpc.ANY, write=write)

    # ラベルの読み書きと期間の計算の確かめは固定の入力なので tools/tests/test_vacation_custom.py にある（TECH.md §6.1）。
    # ここに残すのは設定で変わる確かめだけ。
    if str(STAY_LENGTH).strip() not in STAY_CHOICES:
        ctx.log("STAY_LENGTH={!r} is not one of {}; staying with the game's "
                "own period".format(STAY_LENGTH, "/".join(STAY_CHOICES)),
                level="WARN")

    ctx.log("vacation custom: stay={!r} age_bonus={} rooms={}/{}G {}/{}G "
            "{}/{}G {}/{}G log={}".format(
                STAY_LENGTH, "on" if AGE_SCALING else "off",
                KENNEL_NAME, KENNEL_PRICE, SIMPLE_NAME, SIMPLE_PRICE,
                PRIVATE_NAME, PRIVATE_PRICE, LUXURY_NAME, LUXURY_PRICE,
                log_path))
