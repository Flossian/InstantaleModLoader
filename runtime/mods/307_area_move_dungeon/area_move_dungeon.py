# -*- coding: utf-8 -*-
"""機能追加: エリア移動の第3の手段「危険な道を行く」。

土地から土地へ移る確認画面（`AreaMoveCofirmation`。
徒歩と馬車が並ぶところ）に「危険な道を行く」 を1つ足す。
押すと、その2つの土地を繋ぐ道中を舞台にしたクエストが1件その場で作られ、
受注画面に入る。
踏破すれば目的地に着く。

    [確認画面]  徒歩(3ヵ月) / 馬車(1000G) / 危険な道を行く
                                              ↓
                道中を舞台にしたクエストを生成 → ゲーム本来の受注画面
                                              ↓
                踏破 → 目的地へ移動        放棄 → 移動しない（出発地に留まる）

## ファイルの分かれ方

| ファイル | 中身 |
|---|---|
| `area_move_dungeon.py`（ここ） | 設定・文言・この MOD の方針・フックの設置 |
| `journey.py` | 道中の控え（段階・保存・渡した日数の記録）。ゲームには触らない |
| `world.py` | ゲームのデータの読み書き。この MOD の方針は持たない |

設定（`mod.json` から変えられる値）は必ずこのファイルの定数にすること。
ローダは入口モジュールのグローバルへ書き込むので、
他のファイルへ移すと GUI から変えても効かなくなる（TECH.md §3.8）。

## 難易度は移動元と移動先の間から選ぶ

    scripts.functions:get_area_average_difficulty(area, world, ...)

ゲーム自身が持っている「その土地の依頼はどのくらいの難易度か」を移動元と移動先の両方に聞き、
その間から1つ選ぶ（`DIFFICULTY_MODE`）。
式を発明しないで済むうえ、世界の作り方が変わっても追随する。
引けなかったときの落とし方は `world.area_level`。

## 値の語彙を推測しない（`mode` を発明しない）

    __main__:AreaMoveManager.__init__(self, app, target_area_id, mode)

`mode` の実値は `'on_foot'` / `'coach'`（実測）だが、組み立てには使わない。
**確認画面に既に並んでいるゲーム自身のボタンから `args` をそのまま写す**。
値の意味を知らなくても正しく起こせる（TECH.md §6.2）。
実測値は「どれが徒歩か」の照合にだけ使い、
当たらなければ文字列 → 並び順の順に下がる（`world.pick_option`）。

## ボタンはローダの窓口が組む

「危険な道を行く」はローダの窓口 `choices` の宣言型の口（`offer`）に預ける（TECH.md §3.3.14）。
確認画面が組み直されるたびに窓口が足し、押下は窓口がボタンに持たせた処理を呼ぶ。
ボタンはセーブに残らない（窓口が保存の間だけ外す）。
ほかの MOD が見分けられるよう、印（`MARK` = mod_road_action）を `marks` で付ける。
印のキーは他の MOD と別にすること（`301_`=mod_action / `302_`=mod_party_action /
`305_`=mod_mini_action / ここ=mod_road_action）。

## 移動を起こすのは帰還処理が済んだ直後

**戦利品（`LootPhaseManager`）はクエスト完了より前**にあるので（GAME.md §2.9）、
`QuestEndManager.execute` が返った時点で取りこぼすものは無い。
手が空くのを待って（報酬のテキストを流している最中に割り込まない）すぐ移動する。

「選択肢が集落のものに戻ってから」では遅い。
帰還先はエリアの入口で、そこの選択肢は隣の施設への `MovePhaseManager` だけなので、**一度元の街に戻され、
出口まで歩いて初めて移動する**ことになる。
集落の画面を見る経路は保険として残してある（完了の瞬間を捉えられなかったときの受け皿。
目印に `MovePhaseManager` も入れたので入口でも拾える）。

## 状態はゲーム自身に聞く（一瞬の合図に頼らない）

道と受注を
`QuestStartManager.__init__` だけで結び付けると、**その一瞬で注入し直されたとき永久に結び付かない**。
判定の根拠は `app.current_quest_data` の id。
いつ見ても答えが返る。
`QuestStartManager` の経路も残してあるが、もう必須ではない。
控えが注入をまたぐ仕組みは `journey.py`。

## 危険だが早い（移動にかかる日数を決める）

    __main__:InstantaleApp.elapse_days(self, days)

`__main__` にある唯一の日数送りの入口。
最後のエリア移動のときだけローダの関所へ望みを出し、**渡る数を `TRAVEL_DAYS` 日
（既定14＝馬車と同じ）に差し替える**。上限ではなく、この日数になる。
包むのは関所1枚（TECH.md §3.3.3）で、`orig` はそこが必ず呼ぶ。
暦の進め方も日次処理もゲームのまま。

道中のクエストは日数を進めない（GAME.md §2.18）ので、差し替えるのは最後の移動の1回だけ
（全段階を予算で切り詰める形を捨てた経緯は VERIFICATION.md §3.13）。

これが無いと最後の移動で徒歩ぶん（実測3ヵ月）が乗り、**徒歩より遅くて危険なだけの道**になる。
差し替えるのは最後の移動の1回だけで、
道中のクエスト・訓練・休養・他の依頼の日数送りには一切触らない。

## 体力（スタミナ）が3分の1を切っていたら断る

`Character.physical_integrity` / `max_physical_integrity`（実測。
`world.stamina_of` と GAME.md §2.19）。
`STAMINA_MIN_PERCENT` を下回っていたら押された時点で断る。
クエストの生成にも世界のデータにも一切触らない。
読めなかったときは通す（値が読めないことを理由に遊びを止めない。WARN は残す）。
"""

import random
import time

from instantale_modloader import (arrivals, choices, durations, frames, i18n, llm, loads, quest_ends,
                                  quest_generation, text_filters, ui)
from instantale_modloader import state as state_api

from . import world
from .journey import Journey

#: 画面の文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)


LOG_BASENAME = "road_travel.log"

# 進行中の道中の控え。
# セーブには書かない。
# 置き場は `state/`（`ctx.state_path`）。
# 道中の途中で消えると、着くはずの街へ着けなくなる。
STATE_BASENAME = "road_travel.json"

# 確認画面に足すボタンの文字列。
# 原文のまま控えと掃除の文言（`OUR_LABELS`）に使い、画面に出す所でだけ `t()` で引く。
ROAD_LABEL = i18n.mark("危険な道を行く")

# 版5までがセーブに焼いた自前のボタンの文言（ローダの窓口 `choices` の `labels`。無害な spec で印の無いものを外す）。
# 版5までは自前のボタンを一覧に物として置いていたので、セーブに文言と spec が残りえた。
# 掃除に使う文言はこちらにしか無いものだけ（汎用語を入れると他
# MOD やゲームのボタンを巻き込む。`302_` の項を参照）。
OUR_LABELS = (ROAD_LABEL,)

# 「危険な道を行く」に付ける印（ほかの MOD が見分けるため。窓口 `choices` の `marks`）。
# 押下の振り分けには使わない（窓口がボタンに持たせた処理を呼ぶ）。
# 他の MOD と別のキーにすること。
MARK = "mod_road_action"

# ---------------------------------------------------------------- 設定（mod.json）
# ここの定数だけが GUI から変えられる（ローダは入口モジュールのグローバルへ
# 書き込む）。他のファイルへ移さないこと。
#
# 難易度の決め方。
#   "between"     移動元と移動先の間から一様に選ぶ（既定）
#   "destination" 移動先に合わせる
#   "harder"      高いほうに合わせる
DIFFICULTY_MODE = "between"

# 選んだ難易度に足す下駄。
# 危険な道を素の依頼より重くしたいときに使う。
DIFFICULTY_OFFSET = 0

# 危険な道の**エリア移動**にかかる日数。上限ではなく、この日数になる。
# 道中のクエストは日数を進めない（GAME.md §2.18）ので、日数が動くのはここだけ。
# 既定 14 は馬車と同じ（実測の確認画面が `馬車(1000G)`＝14日）。
# 0 なら日数を1日も進めない。
TRAVEL_DAYS = 14

# 踏破した後、実際の移動に**どのボタンの `args` を借りるか**。
#   "walk"     徒歩（既定。所持金が要らない。日数は上の設定になる）
#   "carriage" 馬車（所持金が要る。足りないときの挙動は未確認）
ARRIVAL_MODE = "walk"

# 体力（スタミナ）がこの割合を下回っていたら道を断る。
# 既定 33 ＝ 3分の1。
# 0 にすると体力を見ない（いつでも行ける）。
STAMINA_MIN_PERCENT = 33

# 到着の移動中、ゲームが出す「徒歩で目指す。長旅だ...」を伏せるか。
HIDE_TRAVEL_TEXT = True

# 道の険しさ（難易度）を出発時に画面へ出すか。
ANNOUNCE_DIFFICULTY = True

# 依頼概要（`request_summary`）の末尾に「クリアすると移動する」と書き足すか。
# 掲示板に残った道を後から受けたときにも、それが移動の依頼だと分かる。
NOTE_IN_SUMMARY = True

# ---------------------------------------------------------------- コード側の設定
# `AreaMoveManager` の `mode` の実測値。
# **実機で観測できたものだけ書くこと**（GAME.md §2.18）。
# 空にしてもボタンの文字列 → 並び順、の順で下がるので動く。
# 観測した対は毎回ログに出るので、ゲームの更新で変わったらここを書き直す。
WALK_MODES = ("on_foot",)
CARRIAGE_MODES = ("coach",)

# 文字列で見分けるときの手掛かり（`mode` が当たらないときだけ使う）。
WALK_WORDS = ("徒歩", "歩")
CARRIAGE_WORDS = ("馬車", "馬")

# 到着の移動中だけ伏せる文言（`HIDE_TRAVEL_TEXT`）。
# `徒歩で目指す。長旅だ...` は実測値。
# 馬車側の文言は未実測なので、当たらなければ何も起きないというだけの当て。
# **伏せるのはこちらが起こした移動の最中だけ**で、
# 普通の徒歩・馬車の移動や到着の合図（`辿り着いた。`）・待機表示の点には触らない。
MUTED_MOVE_TEXTS = ("徒歩で目指す", "長旅だ", "馬車で目指す")
# 伏せる文のうち、ゲームの訳の表に行がある文（原文）。英語の世界の文はこの行の訳の形で探す（`i18n.game_forms`）。
# 表に無い文（馬車の側）は英語の形を測っていないので、日本語の手掛かりだけで探す。
GAME_MUTED_MOVE_TEXTS = ("徒歩で目指す。長旅だ...",)


def is_muted_move_text(text):
    """到着の移動中に伏せる文か。日本語の手掛かり（`MUTED_MOVE_TEXTS`）か、表に行のある文のどれかの言語の形を含めば True。"""
    if not isinstance(text, str):
        return False
    if any(word in text for word in MUTED_MOVE_TEXTS):
        return True
    return any(form and form in text for original in GAME_MUTED_MOVE_TEXTS for form in i18n.game_forms(original))

# 画面に出す文言。
REFUSE_TEXT = i18n.mark("この道を行くには、今は体力が無い。")
REFUSE_DETAIL = i18n.mark("（体力 {value}/{limit} ― 休むか、医者にかかるかだ）")
LOOKING_TEXT = i18n.mark("――{target}へ抜ける道の話を聞いている……")
FOUND_TEXT = i18n.mark("「{title}」――{target}へ抜ける道は、そう呼ばれている。")
DANGER_TEXT = i18n.mark("（この道のりの危険度: {difficulty} ／ かかる日数: {days}日）")
ARRIVE_TEXT = i18n.mark("――道は抜けた。{target}が見えてくる。")
RETIRE_TEXT = i18n.mark("危険な道を引き返した。{origin}に留まっている。")
NO_ROAD_TEXT = i18n.mark("（その道は今は見つからない）")
NO_QUEST_TEXT = i18n.mark("（道の話はまとまらなかった）")
BUSY_TEXT = i18n.mark("……いま道の話を聞いているところだ。")
LOST_TEXT = i18n.mark("（道の先で行き方を見失った）")
NAMELESS_ROAD = i18n.mark("名も無い道")
# ゲームのボタンと同じ字。ゲームの訳の表で引く（`i18n.game`）。
BOARD_LABEL = "クエスト掲示板"

# 土地の名前が引けないときの呼び名。
# 控えと生成のプロンプトには原文のまま入り、画面に出す所でだけ `shown_place()` で引く。
TARGET_FALLBACK = i18n.mark("その土地")
ORIGIN_FALLBACK = i18n.mark("この土地")
DESTINATION_FALLBACK = i18n.mark("目的地")
HOME_FALLBACK = i18n.mark("元の土地")
PLACE_FALLBACKS = (TARGET_FALLBACK, ORIGIN_FALLBACK, DESTINATION_FALLBACK, HOME_FALLBACK)


def shown_place(name):
    """画面に出す土地の名前。既定の呼び名のときだけ訳す（本物の地名は `t()` に通さない）。"""
    return t(name) if name in PLACE_FALLBACKS else name

# 依頼概要に書き足す一文（`NOTE_IN_SUMMARY`）。
# **LLM が書いた文の末尾に足す** だけで、生成された本文には手を入れない。
# `ARRIVAL_NOTE_MARK` は「もう足してある」の目印。
# 生成の直後は片方の格納先にしか居ないことがあるので受注の時点でもう一度足しに行く（GAME.md
# §2.9）。
# 目印で見るので、何度呼んでも二重にならない。
# 紐付けが切れたら消す（`drop_road`）。
# もう移動しない依頼が「移動します」と言い続けないように。
ARRIVAL_NOTE = "\n\n※このクエストをクリアすると「{target}」に移動します。"
ARRIVAL_NOTE_MARK = "※このクエストをクリアすると"
# 言語別のプロンプトのモジュールが書いた依頼に足す一文と目印（言語コード → (一文, 目印)）。
# 依頼概要はその世界の言語で書かれ、後の依頼のプロンプトにも入るので、世界の言語で足す。表に無い言語は日本語の一文。
ARRIVAL_NOTES = {
    "en": ("\n\nNote: Clearing this quest will take you to \"{target}\".", "Note: Clearing this quest will take you"),
}


def arrival_note(lang=None):
    """依頼概要に足す一文と目印 `(一文, 目印)`。`lang` を省けば今のプロンプトの言語（`llm.prompt_language()`）。"""
    return llm.for_language(ARRIVAL_NOTES, lang) or (ARRIVAL_NOTE, ARRIVAL_NOTE_MARK)


def arrival_note_marks():
    """足した一文を外すときに探す目印の全部（日本語と表の言語）。"""
    return (ARRIVAL_NOTE_MARK,) + tuple(mark for _note, mark in ARRIVAL_NOTES.values())

# `QuestChoiceManager(app, quest_type, quest_id)` の `quest_type`。
# **`world.quests` に対して通るのはこれだけ**（`206_` の総当たりで確定。
# GAME.md §2.9）。
# 他の値は `story_quests` 側の分岐に落ちて `KeyError` になる。
QUEST_TYPE = "settlement_quest"

# 控えの寿命（秒）。
# これを過ぎた道中は忘れる（7日）。
PENDING_TTL = 7 * 24 * 3600.0

# 最後の移動を起こしてから控えを外すまでの実時間（秒）。
# 移動は
# `process_choice` に渡した先の別スレッドで走るので、**渡した直後に控えを消すと日数の切り詰めが間に合わない**。
# かといって残したままにすると、
# 移動が失敗したときに無関係な日数送り（訓練・休養）まで切り詰め続ける。
# 目的地に着いたことが確認できたらすぐ外し、確認できなくてもここで必ず外す。
MOVE_TIMEOUT = 300.0

# 生成・完了の後、画面を触るまでの落ち着き待ち。
SETTLE = 0.4

# 難易度の下限。
# ゲーム側の上限は分からないので、上は抑えない。
MIN_DIFFICULTY = 1

# 集落の画面と見なす目印。
# 文字列ではなく spec のクラス名で見る。
# `MovePhaseManager` が要る。
# 帰還先はエリアの入口で、そこの選択肢は隣の施設への移動だけ。
SETTLEMENT_MARKS = ("MovePhaseManager", "DisplayTalkChoice", "DisplayAreaMoveChoice")

# 乱数は MOD 専用のものを使う。
# グローバルの `random` から引くとゲーム自身の乱数列がずれる（TECH.md §6.1）。
_RNG = random.Random()


#: 言語別のプロンプトのモジュールで生成するときに足す文（言語コード → 書式）。ゲームの英語の依頼生成のプロンプトの途中に入る。
#: 埋めるのは `{origin}` / `{target}` / `{difficulty}`。表に無い言語は日本語の文（`road_brief` の本体）。
ROAD_BRIEFS = {
    "en": (
        "\n\n【Nature of This Quest: Reflect This With Top Priority】\n"
        "This is not an errand taken up in town; it is **the dangerous road from \"{origin}\" to \"{target}\", "
        "the journey itself**.\n"
        "- Set it on the way between the two places (a highway, a mountain pass, an old underground passage, "
        "a forest, a marsh, ruins, or the like). Do not set it inside a town.\n"
        "- Design the area as a single path that advances along that way.\n"
        "- Make the quest_title show that it is about taking the road from \"{origin}\" to \"{target}\".\n"
        "- Write the request_summary with the goal of \"getting through the dangerous road and reaching "
        "'{target}'\".\n"
        "- Make the boss the presence blocking that road (its master, the leader of a pack, whatever brought "
        "on a collapse). The story should be that driving it off makes the road passable.\n"
        "- Make the client_statement the words of a local who urges (or warns against) the journey.\n"
        "- The danger level of this journey is {difficulty}. Place opponents to match it."
    ),
}
#: 書式の `{origin}` / `{target}` に入れる、名前が無いときの呼び名（言語コード → (出発地, 目的地)）。
ROAD_BRIEF_FALLBACKS = {"en": ("the starting point", "the destination")}


def road_brief(origin_name, target_name, difficulty, lang=None):
    """生成プロンプトの `area_description` に足す文。

    引数を足すのではなく既存の自由記述欄に載せるだけなので、
    出力スキーマ（`QuestStructure`）にも呼び出し側にも影響しない（`301_` と同じ手口）。
    英語などのプロンプトの言語（`lang`。省けば `llm.prompt_language()`）では `ROAD_BRIEFS` の文で足す。
    """
    template = llm.for_language(ROAD_BRIEFS, lang)
    if template is not None:
        fallback = llm.for_language(ROAD_BRIEF_FALLBACKS, lang) or ("", "")
        return template.format(origin=shown_place(origin_name) if origin_name else fallback[0],
                               target=shown_place(target_name) if target_name else fallback[1],
                               difficulty=difficulty)
    origin = origin_name or "出発地"
    target = target_name or "目的地"
    return (
        "\n\n【この依頼の性質 ― 最優先で反映すること】\n"
        "これは町で受ける雑事ではなく、**「{origin}」から「{target}」へ抜ける"
        "危険な道のり、その旅路そのもの**である。\n"
        "- 舞台は2つの土地を繋ぐ道中（街道・峠道・古い地下道・森・湿地・廃墟など）"
        "とすること。町の中を舞台にしてはならない。\n"
        "- area は、その道中を進んでいく一本道として設計すること。\n"
        "- quest_title は「{origin}」から「{target}」への道を行くことが分かるもの"
        "とすること。\n"
        "- request_summary は「危険な道を抜けて『{target}』へ到達する」ことを"
        "目的として書くこと。\n"
        "- boss は、その道を塞いでいる存在（主・群れの長・崩落を招いた何か）"
        "とすること。討ち払えば道が通れるようになる、という筋にすること。\n"
        "- client_statement は、道行きを勧める（あるいは止める）土地の者の言葉"
        "とすること。\n"
        "- この道のりの危険度は {difficulty} である。それに見合う相手を配置すること。"
    ).format(origin=origin, target=target, difficulty=difficulty)


def roll_difficulty(origin_level, target_level):
    """移動元と移動先の間から1つ選ぶ。"""
    low, high = sorted((int(origin_level), int(target_level)))
    if DIFFICULTY_MODE == "destination":
        value = int(target_level)
    elif DIFFICULTY_MODE == "harder":
        value = high
    else:
        value = _RNG.randint(low, high)
    return max(MIN_DIFFICULTY, value + int(DIFFICULTY_OFFSET))


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    write = ctx.logger(LOG_BASENAME)

    screen = ui.Screen(ctx, write, tag="road travel", mark=MARK)

    # 道中の控え。
    # 注入し直しても前の層が書いたものを引き継ぐ（`journey.py`）。
    journey = Journey(ctx.state_path(STATE_BASENAME), write,
                      ttl=PENDING_TTL, move_timeout=MOVE_TIMEOUT)
    journey.reload()

    state = {
        "generating": False,
        "departing": False,  # 自分が起こした AreaMoveManager かどうかの印
        # 確認画面で読み取ったゲーム自身の移動ボタン（`(entry, args)` の一覧）。
        # 押下の処理はここから `args` を写す。
        # 値を発明しないため。
        "options": None,
    }

    def road_of(app, *stages):
        """いま有効な控え。段階か周回が合わなければ None。

        鍵は周回（世界×主人公）。同じ世界で主人公を作り直すと依頼の id が振り直され、
        前の周回の控えが別の依頼を道として扱う。
        世界名だけの鍵は v1.15.0 より前の版が書いた控えで、同じ世界なら受ける。
        """
        record = journey.current(stages)
        if record is None or app is None or not record.get("world"):
            return record
        if record.get("world") in (world.playthrough_key(app), world.world_key(app)):
            return record
        return None

    def drop_road(app, why, clear_note=True):
        """道の紐付けを外す。依頼概要に足した一文もここで消す。

        紐付けが切れた依頼は普通の討伐依頼として終わるので、
        「クリアすると移動します」が残っていると嘘になる。
        踏破して着いた後（`arrived`）だけは消さない。
        あの一文はその時点では本当だったから。

        取りこぼす場合が1つある: 控えの寿命（`PENDING_TTL`、7日）で消えたとき。
        その経路は控えを読む前に落とすので、どのクエストの話だったか分からない。
        7日のあいだ別の依頼も移動も1度もしなければ、
        という条件なので実際には起きにくい。
        """
        record = journey.record
        if record is None:
            return False
        if clear_note and app is not None and record.get("quest_id"):
            removed = sum(world.strip_quest_value(
                app, str(record["quest_id"]), "request_summary", mark,
                on_error=lambda msg: write("WARN note: " + msg)) for mark in arrival_note_marks())
            if removed:
                write("note: removed the arrival line from quest {!r} "
                      "({} store(s))".format(record["quest_id"], removed))
        return journey.drop(why)

    def settle(app, then):
        screen.when_idle(app, then, settle=SETTLE, proceed_on_timeout=True,
                         tag="settle")

    # ============================================================ 断る条件
    def stamina_refusal(app):
        """体力が足りずに道を断るなら出す文言。行けるなら None。

        読めなかったときは通す。
        値を読めないことを理由に遊びを止めない（そのときは WARN を残すので、
        原因は後から追える）。
        """
        percent = max(0, min(100, int(STAMINA_MIN_PERCENT)))
        if percent <= 0:
            return None
        value, limit = world.stamina_of(app)
        if value is None:
            write("WARN stamina: cannot read physical_integrity; "
                  "letting the road through")
            return None
        write("stamina: {}/{} ({:.0f}%) threshold={}% exhausted={!r}".format(
            value, limit, 100.0 * value / limit, percent,
            getattr(getattr(app, "player", None), "exhausted", "<missing>")))
        if value * 100 >= limit * percent:
            return None
        return t(REFUSE_DETAIL, value=int(value), limit=int(limit))

    # ============================================================ 出発する
    def start_road(app, choice_text):
        """「危険な道を行く」が押されたとき。道中のクエストを1件作って受注へ。"""
        if state["generating"]:
            screen.say(app, t(BUSY_TEXT))
            return
        # 体力が足りないならここで断る。
        # 生成（LLM で数十秒〜数分）にも世界のクエスト一覧にも一切触らない。
        refusal = stamina_refusal(app)
        if refusal is not None:
            write("refused: not enough stamina {}".format(refusal))
            screen.say(app, t(REFUSE_TEXT))
            screen.say(app, refusal)
            # 確認画面はそのまま残っている。
            # 組み直して塗り、徒歩・馬車を選べる状態に戻す。
            choices.repaint(app)
            return

        options = state["options"] or world.move_options(getattr(app, "buttons", None))
        state["options"] = None
        if not options:
            write("start: no AreaMoveManager button on this screen; aborting")
            screen.say(app, t(NO_ROAD_TEXT))
            return
        entry, args, how = world.pick_option(
            options,
            WALK_MODES if ARRIVAL_MODE == "walk" else CARRIAGE_MODES,
            WALK_WORDS if ARRIVAL_MODE == "walk" else CARRIAGE_WORDS,
            first=(ARRIVAL_MODE == "walk"))

        target_id = str(args[0])
        target = world.area_of(app, target_id)
        origin = ui.current_area(app)
        origin_id = ui.area_id_of(origin)
        target_name = ui.area_name(app, target, TARGET_FALLBACK)
        origin_name = ui.area_name(app, origin, ORIGIN_FALLBACK)

        origin_level = world.area_level(app, origin, write,
                                        "origin {!r}".format(origin_name),
                                        MIN_DIFFICULTY)
        target_level = world.area_level(app, target, write,
                                        "target {!r}".format(target_name),
                                        MIN_DIFFICULTY)
        difficulty = roll_difficulty(origin_level, target_level)

        write("=" * 78)
        write("start: {!r}({}) -> {!r}({}) mode={!r} via {} label={!r}".format(
            origin_name, origin_id, target_name, target_id, args[1], how,
            entry.get("text")))
        write("start: levels origin={} target={} -> difficulty={} (mode={} offset={})"
              .format(origin_level, target_level, difficulty,
                      DIFFICULTY_MODE, DIFFICULTY_OFFSET))

        settled = False
        try:
            quest_id, quest = generate(app, origin_name, target_name, difficulty)
            if quest_id is None:
                settled = True
                return

            # 前の道が残っていたら、ここで紐付けと一文を外す。
            # 上書きするだけだと、
            # もう移動しない依頼が「移動します」と言い続けることになる。
            if journey.record is not None:
                drop_road(app, "replaced by a new road")

            journey.start({
                "stage": "offered",
                "quest_id": str(quest_id),
                "cls_name": "AreaMoveManager",
                "args": [str(a) for a in args],
                "label": entry.get("text") or ROAD_LABEL,
                "target_area_id": target_id,
                "target_area_name": target_name,
                "origin_area_id": origin_id,
                "origin_area_name": origin_name,
                "difficulty": difficulty,
                "world": world.playthrough_key(app),
                "at": time.time(),
                # 最後の移動でゲームへ渡した日数。0 のまま着いたら
                # `elapse_days` を通らなかった合図（`arrived_check` が WARN に出す）。
                "days_spent": 0,
                "moving_at": 0.0,
            })

            # 依頼名は物語欄の文と受注画面へ渡す文（ゲーム自身も依頼名を切らずに渡す）にだけ使うので切らない。
            title = world.short(world.quest_value(quest, "quest_title", ""), None)
            # `restore=False` ＝ この後すぐ受注画面を開くので、
            # 元の選択肢は塗り直さない（塗ると一瞬だけ古い画面が見える。
            # `301_` の教訓）。
            screen.busy_off(app, restore=False)
            settle(app, lambda: open_acceptance(app, quest_id, title, target_name,
                                                difficulty))
            settled = True
        finally:
            if not settled:
                # `busy_on` の後に投げた回。生成中の印が残ると次の「危険な道」が
                # 「いま道の話を聞いている」で断られ、待機表示が残ると画面が押せない。
                state["generating"] = False
                quest_generation.cancel(owner)
                if screen.is_busy():
                    screen.busy_off(app)

    def generate(app, origin_name, target_name, difficulty):
        """ゲーム自身の生成経路を、道中の性質を添えて呼ぶ。`(id, quest)`。

        **別スレッドに投げない。ここで最後までやりきる**（`301_` の教訓）。
        `process_choice` は `execute` が返るまで待機表示を出しっぱなしにする。
        """
        display_cls = ui.cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("start: DisplayQuestChoice not found")
            screen.say(app, t(NO_ROAD_TEXT))
            return None, None

        state["generating"] = True
        # 生成に道中の性質と選んだ難易度を渡す（ローダの窓口。1回で使い切る。TECH.md §3.3.30）。
        quest_generation.offer(owner, ctx, brief=road_brief(origin_name, target_name, difficulty),
                               difficulty=difficulty, after=generated, tag="inject", write=write)
        screen.busy_on(app)
        screen.say(app, t(LOOKING_TEXT, target=shown_place(target_name)))

        started = time.monotonic()
        before = set(world.quest_ids(app))
        try:
            display_cls(app).generate_random_quest()
        except Exception:
            ctx.log_exc("road travel: generate_random_quest failed")
            state["generating"] = False
            quest_generation.cancel(owner)
            screen.busy_off(app)
            settle(app, lambda: screen.say(app, t(NO_QUEST_TEXT)))
            return None, None
        added = sorted(set(world.quest_ids(app)) - before, key=world.id_sort)
        state["generating"] = False
        quest_generation.cancel(owner)
        write("start: took {:.1f}s; new quest ids={}".format(
            time.monotonic() - started, added))

        if not added:
            screen.busy_off(app)
            settle(app, lambda: screen.say(app, t(NO_QUEST_TEXT)))
            return None, None

        quest_id = added[-1]
        write_difficulty(app, quest_id, difficulty, first=True)
        note_arrival(app, quest_id, target_name)
        return quest_id, world.quest_of(app, quest_id)

    def note_arrival(app, quest_id, target_name):
        """依頼概要の末尾に「クリアすると移動する」を足す。

        LLM が書いた文には手を入れず、後ろに1行足すだけ。
        掲示板に残った道を後から受けたときにも、
        それが移動の依頼だと分かるようにするため。
        目印で見るので何度呼んでも二重にならない（`world.append_quest_value`）。
        """
        if not NOTE_IN_SUMMARY or not target_name:
            return 0
        note, mark = arrival_note()
        # 日本語の一文には控えの名前をそのまま入れる（前の版と同じ）。ほかの言語は既定の呼び名だけ訳す
        target = target_name if mark == ARRIVAL_NOTE_MARK else shown_place(target_name)
        written = world.append_quest_value(
            app, str(quest_id), "request_summary",
            note.format(target=target), mark=mark,
            on_error=lambda msg: write("WARN note: " + msg))
        if written:
            write("note: added the arrival line to request_summary "
                  "({} store(s), target={!r})".format(written, target_name))
        return written

    def write_difficulty(app, quest_id, difficulty, first=False):
        """選んだ難易度を両方の格納先へ書く（片方だけだと表示と保存がずれる）。

        生成した直後はセーブの中身（`save_data_dict['quests']`）にまだ現れていないことがある。
        だから受注の時点でもう一度書く。
        同じ値を書くだけなので何度でも安全。
        """
        quest = world.quest_of(app, quest_id)
        before = world.quest_value(quest, "difficulty", None)
        stores = len(world.quest_stores(app))
        written = world.set_quest_value(
            app, str(quest_id), "difficulty", difficulty,
            on_error=lambda msg: ctx.log_exc("road travel: " + msg))
        if first:
            write("start: quest {!r} {!r} difficulty {!r} -> {} ({} store(s))".format(
                quest_id, world.short(world.quest_value(quest, "quest_title", ""), 40),
                before, difficulty, written))
        else:
            write("armed: difficulty {} written to {} store(s)".format(
                difficulty, written))
        if not written:
            write("WARN: could not write the difficulty; "
                  "the road keeps the game's own value")
        elif first and written < stores:
            write("start: only {} of {} store(s) had the quest yet; "
                  "will write it again when the road is accepted".format(
                      written, stores))
        return written

    def open_acceptance(app, quest_id, title, target_name, difficulty):
        """ゲーム本来の受注画面へ渡す。落ちたら掲示板へ下がる。"""
        screen.say(app, t(FOUND_TEXT, title=title or t(NAMELESS_ROAD),
                          target=shown_place(target_name)))
        if ANNOUNCE_DIFFICULTY:
            screen.say(app, t(DANGER_TEXT, difficulty=difficulty,
                              days=max(0, int(TRAVEL_DAYS))))
        choice_cls = ui.cls_of("QuestChoiceManager")
        if choice_cls is not None:
            try:
                manager = choice_cls(app, QUEST_TYPE, str(quest_id))
            except Exception:
                # `quest_type` の語彙が変わったときはここに来る（`301_` が一度これでゲームを落としている）。
                # 掲示板なら語彙を知らずに済む。
                ctx.log_exc("road travel: QuestChoiceManager({!r}, {!r}) failed"
                            .format(QUEST_TYPE, quest_id))
                manager = None
            if manager is not None:
                write("acceptance: process_choice(QuestChoiceManager, {!r})".format(
                    quest_id))
                screen.start_phase(app, manager, title or t(ROAD_LABEL))
                return
        display_cls = ui.cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("acceptance: no way to open the quest; the road is still listed")
            return
        write("acceptance: falling back to the quest board")
        screen.start_phase(app, display_cls(app), i18n.game(BOARD_LABEL))

    # ============================================================ 段階を進める
    def observe_quest(app):
        """ゲームが道中のクエストを進めているなら、控えを本決まりにする。

        受注を `QuestStartManager` で捕まえる経路の取りこぼしを埋める。
        あちらは一瞬しか来ないので、その瞬間に注入し直されていると永久に
        armed にならない。
        こちらは画面が組み直されるたびに見るので、いつ入ってきても拾える。
        """
        record = road_of(app, "offered")
        if record is None or world.current_quest_id(app) != record.get("quest_id"):
            return False
        journey.advance("armed", at=time.time())
        write("armed: the game is running quest {!r}; {!r} is waiting at the end"
              .format(record.get("quest_id"), record.get("target_area_name")))
        return True

    def arrived_check(app):
        """目的地に着いていたら控えを外す（＝日数の切り詰めもここで終わる）。"""
        record = journey.record
        if record is None or record.get("stage") != "moving":
            return False
        if ui.area_id_of(ui.current_area(app)) != record.get("target_area_id"):
            return False
        write("arrived: {!r} reached; the road took {} day(s) (set to {})".format(
            record.get("target_area_name"), journey.days_spent(), TRAVEL_DAYS))
        if not record.get("days_noted") and not journey.days_spent():
            # 日数の差し替えが効いていない可能性そのもの。
            # ここは黙って通さない。
            write("WARN arrived: elapse_days was never seen; "
                  "the {}-day setting did not apply to this build".format(TRAVEL_DAYS))
        # 着いた後は消さない。
        # あの一文はその時点では本当だったから。
        drop_road(app, "arrived", clear_note=False)
        return True

    def in_settlement(buttons):
        """いま集落の選択肢が出ているか。文字列ではなく spec で見る。"""
        if not isinstance(buttons, (list, tuple)):
            return False
        return any(ui.spec_cls_name(entry) in SETTLEMENT_MARKS for entry in buttons)

    # ============================================================ 到着する
    def depart(app):
        """控えたゲーム自身の `args` で移動を起こす。"""
        record = road_of(app, "ready")
        if record is None:
            return
        cls = ui.cls_of(record.get("cls_name") or "AreaMoveManager")
        if cls is None:
            write("arrive: AreaMoveManager not found; the road stays pending")
            return
        args = list(record.get("args") or [])
        if len(args) < 2:
            write("arrive: the recorded args are incomplete {!r}".format(args))
            drop_road(app, "incomplete args")
            return
        journey.advance("moving", moving_at=time.time())
        screen.say(app, t(ARRIVE_TEXT, target=shown_place(
            record.get("target_area_name") or DESTINATION_FALLBACK)))
        write("arrive: process_choice({}, {!r}) args={!r} days_spent={}".format(
            record.get("cls_name"), record.get("label"), args, journey.days_spent()))
        state["departing"] = True
        try:
            manager = cls(app, *args)
        except Exception:
            ctx.log_exc("road travel: cannot build the area move")
            state["departing"] = False
            drop_road(app, "area move failed")
            screen.say(app, t(LOST_TEXT))
            return
        try:
            screen.start_phase(app, manager, record.get("label") or t(ROAD_LABEL))
        finally:
            state["departing"] = False
        # ここで控えを消さない。
        # 移動は `process_choice` の先の別スレッドで走ることがあるので、
        # 消すと日数の切り詰めが間に合わない。
        # 目的地に着いたのを見てから外す（`arrived_check`。
        # 見えなくても `MOVE_TIMEOUT`）。
        arrived_check(app)

    # ================================================================ フック
    def offer(app, view):
        """移動の確認画面に「危険な道を行く」を1つ出す（窓口 `choices` の `offer`。組み直しのたびに呼ばれる）。

        ゲームが作った移動のボタンには一切触らない。
        読むだけ（`args` を控える）。置くのは「やめる」の手前。無ければ末尾。
        """
        options = world.move_options(view.buttons)
        if not options:
            return None             # 移動の確認画面ではない（or 構成が変わった）
        seen = [(entry.get("text"), opts) for entry, opts in options]
        if state.get("offered") != seen:
            state["offered"] = seen
            write("confirm: options {}".format(seen))
        state["options"] = options
        return [choices.Choice(t(ROAD_LABEL), place=choices.before(ui.SAFE_CLS), marks={MARK: "road"},
                               on_press=on_press)]

    def on_press(app):
        """「危険な道を行く」が押された（窓口がボタンに持たせる処理）。"""
        write("pressed {!r}".format(ROAD_LABEL))
        # 使い捨てのフェーズはローダが作る（`PhaseSpec` に載せない注意も `ui.Screen.run_phase` の側）。
        screen.run_phase(app, t(ROAD_LABEL), start_road, ROAD_LABEL)
        return None

    def refresh_choice_buttons(self, _buttons):
        """集落の選択肢に戻ったら、待っている移動を起こす（保険の経路。窓口 `choices` から、組み直しの前に）。

        本来は完了した瞬間に動く（`quest_end`）。
        ここが働くのは、完了の瞬間を捉えられなかったとき。
        ゲームを再起動して控えだけが残っている場合や、
        `when_idle` が待ちきれずに取り消された場合。
        """
        try:
            journey.sync()
            observe_quest(self)
            arrived_check(self)
            record = road_of(self, "ready")
            if record is not None and in_settlement(getattr(self, "buttons", None)):
                journey.advance("arriving")
                write("arrive: back in a settlement; leaving for {!r}".format(
                    record.get("target_area_name")))

                def go():
                    # 読み直しで入れ物が入れ替わっていることがあるので、
                    # 掴んだ参照ではなく今の控えを見る。
                    if journey.record is not None and \
                            journey.record.get("stage") == "arriving":
                        journey.advance("ready")   # depart() が読む段階に戻す
                    depart(self)

                screen.when_idle(self, go, settle=SETTLE, proceed_on_timeout=True,
                                 tag="arrive")
        except Exception:
            ctx.log_exc("road travel: cannot start the pending move")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    # 「危険な道を行く」は `offer`。集落に戻ったときの移動の起こし直しは状態の更新なので `refresh`
    choices.provide(ctx, screen, refresh=refresh_choice_buttons, offer=offer, labels=OUR_LABELS)

    @ctx.wrap("__main__:QuestStartManager.__init__", required=False)
    def quest_start(orig, self, *args, **kwargs):
        """道中のクエストが実際に始まったら控えを本決まりにする。

        受注しなかった（「やめる」を押した）道は、
        ここに来ないので `offered` のまま残り、別のクエストが始まった時点で落ちる。

        この経路だけに頼らない。
        受注の瞬間に注入し直されていると、この層はまだ控えを読めていない。
        `observe_quest` が `app.current_quest_data` を見て後から埋める。
        """
        try:
            # (app, quest_type, quest_id)。受け取った形のまま元の関数へ渡す。
            app = frames.arg(args, kwargs, "app", 0)
            quest_type = frames.arg(args, kwargs, "quest_type", 1)
            quest_id = frames.arg(args, kwargs, "quest_id", 2)
            journey.sync()
            record = road_of(app, "offered", "armed")
            if record is not None:
                # 物語の依頼（`story_quests`）の id は `world.quests` の id と重なる（GAME.md §2.9.1）。種類も見る
                if str(quest_id) == record.get("quest_id") and quest_type == QUEST_TYPE:
                    journey.advance("armed", at=time.time())
                    write("armed: quest {!r} started; {!r} is waiting at the end"
                          .format(quest_id, record.get("target_area_name")))
                    difficulty = record.get("difficulty")
                    if isinstance(difficulty, int):
                        write_difficulty(app, quest_id, difficulty)
                    # 生成の直後に片方の格納先しか無かったぶんをここで埋める。
                    note_arrival(app, quest_id, record.get("target_area_name"))
                else:
                    drop_road(app, "another quest started ({})".format(quest_id))
        except Exception:
            ctx.log_exc("road travel: cannot arm the road")
        return orig(self, *args, **kwargs)

    def quest_end_before(call):
        """踏破の前。道中の控えを寄せる（どの依頼が終わるかは窓口が `orig` の前に読む）。"""
        journey.sync()

    def quest_end_after(call):
        """踏破。帰還処理が済んだその場で移動する（ローダの窓口 `quest_ends`。登録は `owner` の後）。

        戦利品（`LootPhaseManager`）はこれより前なので、
        ここで動かしても取りこぼすものは無い（GAME.md §2.9）。
        報酬・才能のテキストを流している最中には割り込まないよう
        `when_idle` を通す。
        """
        app, ended = call.app, call.quest_id
        record = road_of(app, "offered", "armed")
        # id で一致したなら段階は問わない。
        # `armed` を取りこぼしていても、
        # 終わったのが道中のクエストであることはゲーム自身が言っている。
        if record is not None and (ended == record.get("quest_id")
                                   or (ended is None
                                       and record.get("stage") == "armed")):
            journey.advance("ready", at=time.time())
            write("cleared: quest {!r} ended; the road to {!r} is open".format(
                ended or record.get("quest_id"), record.get("target_area_name")))
            if app is not None:
                settle(app, lambda: depart(app))
        elif record is not None:
            write("quest {!r} ended but the road is for {!r}; not moving".format(
                ended, record.get("quest_id")))

    def quest_retire_before(call):
        """放棄の前。道中の控えを寄せる（放棄する依頼の id は窓口が `orig` の前に読む）。"""
        journey.sync()

    def quest_retire_after(call):
        """放棄。移動しない。危険な道を引き返した、が正しい（ローダの窓口 `quest_ends.on_retire`）。

        id が読めなかった回（`call.quest_id` が None）も、段階で判断する。
        """
        app, ended = call.app, call.quest_id
        record = road_of(app, "offered", "armed", "ready")
        if record is not None and ended is not None \
                and ended != record.get("quest_id"):
            write("quest {!r} was abandoned but the road is for {!r}; "
                  "leaving it alone".format(ended, record.get("quest_id")))
        elif record is not None and (ended is not None
                                     or record.get("stage") != "offered"):
            origin = record.get("origin_area_name") or HOME_FALLBACK
            drop_road(app, "the quest was abandoned")
            if app is not None:
                settle(app, lambda: screen.say(
                    app, t(RETIRE_TEXT, origin=shown_place(origin))))

    def arrival_text(context, app):
        """到着の移動中だけ、ゲームの「徒歩で目指す。長旅だ...」を伏せる（ローダの窓口 `text_filters`。登録は `owner` の後）。

        危険な道は道中をクエストとして踏破しているので、
        そこから改めて長旅だと言われると筋が合わない（出発の一言はこちらが出している）。

        **伏せる窓は自分が起こした移動の最中（`moving`）だけ**で、
        しかも名指しした文言に限る。
        普通の徒歩・馬車の移動、到着の合図（`辿り着いた。`）、
        待機表示の点はそのまま通す。
        """
        record = journey.record
        if HIDE_TRAVEL_TEXT and isinstance(context, str) \
                and isinstance(record, dict) \
                and record.get("stage") == "moving" \
                and is_muted_move_text(context):
            write("muted while arriving: {!r}".format(context))
            return text_filters.DROP
        return None

    # `elapse_days` はこちらでは包まない。包むのはローダの関所1枚だけで
    # （TECH.md §3.3.3）、ここは「この道は何日か」を答える側に回る。
    def days_wish(app, days):
        """危険な道の**エリア移動**にかかる日数（`TRAVEL_DAYS`）を望む。

        道を行っていないときは何も望まない（None）。

        **望むのは段階 `moving`（最後のエリア移動）の、しかも最初の1回だけ。**
        道中のクエストは日数を進めない（GAME.md §2.18）ので、
        切り詰める相手はこの1回しか無い。
        2回目以降を素通しするのは、到着の検出が外れたときの保険。
        控えは `MOVE_TIMEOUT` まで残るので、その間の日数送りを見境なく
        差し替えると、宿泊も休暇も1回ごとに `TRAVEL_DAYS` を課すことになる。

        `since` は移動が始まった時刻。同じ移動に `314_`（街移動の設定）も
        望みを出すが、**この移動を起こしたのはこちら**なので日数はこちらが決め、
        あちらは頭打ちだけを掛ける（決めるのはローダの1か所）。
        """
        journey.sync()
        observe_quest(app)
        record = road_of(app, "moving")
        if record is None:
            return None
        spent = journey.days_spent()
        if record.get("days_noted") or spent > 0:
            # この道ではもう渡している（0 日を渡した回も含む。日数だけでは「まだ」と見分けられない）
            # ＝これはエリア移動の日数送りではない。素通しする。
            write("days: {} left alone (the road to {!r} already took "
                  "{} day(s))".format(
                      days, record.get("target_area_name"), spent))
            return None
        return {"days": max(0, int(TRAVEL_DAYS)),
                "since": record.get("moving_at")}

    def days_note(app, days, granted):
        """道が実際に取った日数を控える（`arrived_check` が読む）。"""
        record = road_of(app, "moving")
        if record is None or record.get("days_noted") or journey.days_spent() > 0:
            return
        journey.advance("moving", days_spent=max(0, int(granted)), days_noted=True)
        write("road: the road to {!r} takes {} day(s)".format(
            record.get("target_area_name"), granted))

    owner = ctx.mod_name or "area_move_dungeon"
    durations.claim_days(owner, days_wish, note=days_note, write=write)
    durations.install(ctx, write)

    def travels_after_quest(app, quest_id):
        """片付けるとこの道の先へ移動する依頼か（`quest_end` と同じ見分け方）。"""
        journey.sync()
        record = road_of(app, "offered", "armed")
        return record is not None and (quest_id == record.get("quest_id")
                                       or (quest_id is None and record.get("stage") == "armed"))

    durations.declare_quest_travel(owner, travels_after_quest)

    def new_game_before(call):
        """新しい主人公を始める前に、その世界の前の周回の道を外す（TECH.md §5.4）。

        控えのファイル（`road_travel.json`）は世界を問わず1つなので、ローダの退避が届かない。
        同じ名前で作り直すと周回の鍵が同じになり、前の主人公の依頼の id が新しい依頼を道として扱う。
        外した記録は消さずに `_retired` へ書き残す（`state.retire_entries`）。
        """
        place = getattr(call, "world", None)
        journey.sync()
        record = journey.record
        if not place or record is None or not state_api.key_in_world(record.get("world"), place):
            return
        if state_api.retire_entries(ctx.state_dir, place, STATE_BASENAME, {"pending": record},
                                    write=write) is None:
            return
        journey.drop("a new protagonist started in {!r}".format(place))

    loads.on(owner + ":new_game", ctx, (loads.NEW_GAME,), before=new_game_before, write=write)
    # 依頼の終わり（踏破）はローダの窓口が1枚だけ包む（前後の処理は上の `quest_end_before` / `quest_end_after`）。
    quest_ends.on(owner, ctx, before=quest_end_before, after=quest_end_after, write=write)
    # 依頼の放棄も同じ窓口が1枚だけ包む（前後の処理は上の `quest_retire_before` / `quest_retire_after`）。
    quest_ends.on_retire(owner, ctx, before=quest_retire_before, after=quest_retire_after, write=write)
    # 到着の移動中の文言はローダの窓口が1枚だけ包む（上の `arrival_text`）。
    text_filters.on(owner, ctx, arrival_text, write=write)

    def area_move(call):
        """自分が起こしたのでない移動が始まったら、待っている道は捨てる（ローダの窓口 `arrivals.AREA_SETUP`）。

        普通に徒歩・馬車で移動してしまったなら、その道はもう関係が無い。
        `depart` が組み立てる移動は `state["departing"]` が立っている間に来るので捨てない。
        """
        journey.sync()
        if not state["departing"] and road_of(call.app) is not None:
            drop_road(call.app, "the player travelled by other means "
                      "(mode={!r})".format(call.mode))

    # 街の移動の組み立て（`AreaMoveManager.__init__`）はローダの窓口が1枚だけ包み、行き先と手段を読んで渡す。
    arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), before=area_move, write=write)

    # ---------------------------------------- 生成プロンプトに道中の性質を差し込む
    # 生成への差し込みはローダの窓口が1枚だけ包む（`generate` が `offer` で置く。TECH.md §3.3.30）。
    quest_generation.install(ctx, write)

    def generated(result):
        """差し込んだ生成が返したもの（窓口の `after`）。"""
        if isinstance(result, dict):
            write("inject: generated {!r}".format(result.get("quest_title")))

    ctx.log("area move dungeon: difficulty={} offset={} days<={} stamina>={}% "
            "arrival={} log={}".format(DIFFICULTY_MODE, DIFFICULTY_OFFSET,
                                       TRAVEL_DAYS, STAMINA_MIN_PERCENT,
                                       ARRIVAL_MODE, log_path))
