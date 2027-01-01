# -*- coding: utf-8 -*-
"""ギルドの冒険者が1人ライバルになり、掲示板の依頼を先に片付けていく。

素のゲームの冒険者は、雇われるまで何もしない。
このMODは、プレイヤーが依頼をいくつか片付けたところで冒険者の1人をライバルに据え、
日数が進むたびに掲示板の依頼を1件狙わせる。
期限までにプレイヤーが片付ければプレイヤーの勝ち、
期限が来ればライバルが挑み、成功すればその依頼は掲示板から消える。
仕様は DOC.md、決めた経緯は VERIFICATION.md §3.184。

##### ゲームのどこに触るか

- **依頼の `status` は書かない。**
  `317_` は `completed` の依頼をプレイヤーの手柄として評判に編む（VERIFICATION.md §3.184）ので、
  片付けた依頼は台帳（`state\\rival_adventurer\\`）に控え、掲示板から隠すだけにする。
  MOD を外せば依頼は掲示板に戻る
- 掲示板に出さない依頼（他の MOD がローダの窓口 `board` に置いたもの。`336_` の裏の仕事など）は、
  狙わない・隠さない・未完了の数から引かない。窓口が無いころは裏の仕事を狙って片付けたことにし、
  裏の依頼掲示板からも消していた（2026-10-05 の実機）
- 掲示板は「未完了の依頼が2件以上あると『クエストを探す』を出さない」
  （GAME.md §2.9）。隠した依頼もゲームは未完了として数えるので、
  `DisplayQuestChoice.get_active_quest_count` の答えからも引く
- ライバルの Lv は勝つたびに上げる（実行時の Character と素データの両方）。
  これだけはセーブに残る。上げた Lv が何に効くかは VERIFICATION.md §3.184 の #11
- 会話には `modnpc` の窓口（`register(owner, ANY, notes=...)`）から文を足す。
  ライバル本人には張り合う理由・態度・勝敗・最近の取り合い・今の狙い、その土地の住人には噂
- 登場の語りは背景の待ち行列で LLM に1回書かせる（`jobs.Worker`）。
  依頼の終わりは要約などで既に長いので、そこで待たせない
- ライバルの居る街のギルドに入ると、話の種（初対面・指名・先を越した・越された・尻拭い・勝負）があれば
  ライバルの方から声をかける（`300_` と同じ、ゲーム本来の会話の起こし方）。
  同じ到着で `300_` も話しかけようとしたら、ローダの窓口 `arrivals` で譲ってもらう
- 英語表示（TECH.md §5.3）では、会話に足す文と第一声の状況を英語の文にする（`PROMPT_SETTING_DEFAULTS` の訳ほか）。
  設定の文は既定のままのときだけ替える。登場の語りのプロンプトは日本語のまま、出力の言語の指示だけを足す
- 「依頼を先に3件片付けた方の勝ち」の勝負は `duel.py`（台帳と判定は `contest.py`、画面は `view.py` と `window.py`）。
  勝負の間は、期限つきの狙いを付けない
- 主人公の罪が重なると、ライバルが止めに来る（`reckoning.py`）。ふだんの日もライバルを主人公に寄せて育てる
- ライバルは 3 人まで。抽選で現れるのは最初の1人だけで、加える・外すのは画面から（`pick.py`）。
  狙い・勝負・対決は全員で1つずつ動く。1人用の処理は `rivalry.focused` でその人を前に出してから呼ぶ
"""

import os
import random
import re
import types

from instantale_modloader import (absences, arrivals, choices, durations, frames, i18n, jobs, llm, loads, modfacility, modnpc,
                                  npcs, quest_claims, quest_clients, quest_ends, state as loader_state, talk_affinity, ui)
from instantale_modloader import board as quest_board   # 包みの関数 `board`（掲示板を開く）と名前が重なるので別名
from instantale_modloader.npcs import save_npcs, save_stores

from . import contest as contests
from . import duel as duels
from . import reckoning as reckonings
from . import rivalry

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
RIVAL_AFTER_QUESTS = 2        # ライバルの抽選を始めるまでに片付ける依頼の数
RIVAL_CHANCE_PERCENT = 50     # 依頼を片付けるたびにライバルが現れる確率（%）
INTRO_USE_LLM = True          # 登場の語りと張り合う理由を LLM に書かせる
FAILURE_ENABLED = True        # ライバルが依頼にしくじることがある
SUCCESS_BASE_PERCENT = 60     # Lv と難易度が同じときの成功率（%）
SUCCESS_SLOPE_PERCENT = 3     # Lv が難易度を1上回るごとに足す成功率（%）
DUE_DAYS_MIN = 20             # 狙いを付けてから挑むまでの日数（下限）
DUE_DAYS_MAX = 40             # 同 上限
COOLDOWN_DAYS = 10            # 片付けてから次に狙うまでの日数
INJURY_DAYS = 30              # しくじったあと休む日数
REACH_LEVELS = 10             # 狙う依頼の難易度の上限（ライバルの Lv + この値）
URGENT_FIRST = True           # 急ぎの依頼（街の出来事など）があれば、どの土地のものでも先に狙う
LEVEL_STEP = 1                # 片付けるたびに上がる Lv
LEVEL_MAX = 99                # ライバルの Lv の上限
WINS_PER_STANCE = 1           # 態度が1段和らぐまでに先に片付ける回数
CLEANUP_SOFTENS = True        # ライバルがしくじった依頼を片付けると態度が1段和らぐ
AFFINITY_PER_STANCE = 30      # 態度が1段和らぐ好感度の幅
TALK_AFFINITY_CEILING = 30    # ライバルとの会話だけで上げられる好感度の上限
RUMOR_DAYS = 90               # 住人が噂にする日数
APPROACH_CHANCE_PERCENT = 30  # 話の種があるとき、ギルドでライバルが声をかける確率（%）
CONTEST_ENABLED = True        # ライバルが「先に〇件」の勝負を持ちかけてくる
GUILD_BUTTON_ENABLED = False  # ギルドの選択肢に「ライバルと勝負する」を出す
CONTEST_GOAL = 3              # 勝負に勝つまでに片付ける依頼の数
CONTEST_GAP_DAYS = 30         # 勝負が終わってから次を持ちかけるまでの日数
CONTEST_CHANCE_MIN = 40       # 勝負の間、ライバルが1回で片付ける確率の下限（%）
CONTEST_CHANCE_MAX = 75       # 同 上限（%）
CONTEST_STAKE_PERCENT = 50    # 賭ける金（主人公の Lv と同じ難易度の依頼1件の報酬に対する割合。%）
RIVAL_STOP_ENABLED = True     # 主人公の罪が重なると、ライバルが止めに来る
RIVAL_STOP_WEIGHT = 15        # 止めに来る罪の重さ（知られていて償っていない罪。盗み3・破壊工作5・強盗8・殺し12 の合計）
RIVAL_REST_DAYS = 30          # 負かしたライバルが姿を見せない日数
RIVAL_GROWS = True            # ライバルのレベルと能力値が、日が経つほど主人公に近づく
RIVAL_HP_PERCENT = 125        # 対決でのライバルの体力（主人公と同じ強さに揃えた値に対する割合。%）
RIVAL_PARTY_HP_PERCENT = 75   # 主人公の仲間1人につき増やす体力（%）
RIVAL_DAMAGE_PERCENT = 20     # 敵の一撃に率を掛ける MOD（319_）が居るとき、その敵の一撃の率の代わりに使う値（%）
CONTEST_USE_LLM = True        # 賭けの品とライバルの一言を LLM に書かせる
APPROACH_INTRO = "張り合う相手として{player}の前に初めて現れ、名乗りを上げに来た"
APPROACH_CALLED = "{player}が自分を張り合う相手に名指ししたと聞き、受けて立つと告げに来た"
APPROACH_TAKEN = "「{title}」を先に片付けたことを、{player}に見せつけに来た"
APPROACH_LOST = "狙っていた「{title}」を{player}に先に片付けられ、そのことで声をかけてきた"
APPROACH_CLEANUP = "自分がしくじった「{title}」を{player}が片付けたと聞き、そのことで声をかけてきた"
APPROACH_CONTEST = "依頼を先に{goal}件片付けた方の勝ちという勝負を{player}に挑みに来た。自分が負ければ{stake}を渡し、勝てば{gold}ゴールドを受け取ると言う"
APPROACH_BEATEN = "依頼の数を競う勝負で{player}に負けた（賭けの払いはもう済んでいる）。そのことで声をかけてきた"
APPROACH_TRIUMPH = "依頼の数を競う勝負で{player}に勝った（賭けの払いはもう済んでいる）。それを見せつけに来た"
INTRO_FALLBACK = "ギルドの片隅で、冒険者の{name}が{player}を値踏みするように眺めている。{known}を聞きつけ、張り合う気でいるらしい。"
REASON_FALLBACK = "{known}を聞き、格の違いを見せつけてやろうと思っている"
TARGET_SUFFIX = "（{name}が狙っている・あと{days}日）"
TARGET_ANNOUNCE = "冒険者の{name}が、掲示板の「{title}」に目を付けたようだ。"
TAKEN_ANNOUNCE = "掲示板から「{title}」の貼り紙が剥がされている。{name}が片付けたらしい。"
FAILED_ANNOUNCE = "「{title}」に挑んだ{name}がしくじって怪我を負ったと、掲示板の前で噂されている。"
WIN_ANNOUNCE = "{name}が狙っていた依頼を、先に片付けた。"
CLEANUP_ANNOUNCE = "{name}がしくじった「{title}」を、代わりに片付けた。"
STANCE_ANNOUNCE_1 = "{name}の態度から、わずかに棘が抜けたようだ。"
STANCE_ANNOUNCE_2 = "{name}は、もう{player}を格下とは見ていないらしい。"
STANCE_ANNOUNCE_3 = "{name}は、すっかり{player}に一目置いているようだ。"
RIVAL_NOTE = ("あなたは同じ冒険者として{player}を張り合う相手と見ている。理由は、{reason}から。"
              "依頼の取り合いはこれまで、あなたが{rival_wins}回、{player}が{player_wins}回先に片付けた。")
STANCE_NOTE_0 = "{player}のことは格下だと見下していて、口を開けば嫌味や挑発が出る。"
STANCE_NOTE_1 = "口では張り合っているが、{player}の腕は認め始めていて、嫌味にも以前ほどの棘は無い。"
STANCE_NOTE_2 = "{player}を対等な好敵手と認め、敬意を持って競い合っている。"
STANCE_NOTE_3 = "{player}の実力にすっかり感服していて、張り合うより認められたがり、何かと持ち上げる。"
RIVAL_AIM_NOTE = "いまは「{title}」を狙っていて、{days}日ほどのうちに片付けるつもりでいる。"
RIVAL_AWAY_NOTE = "先日「{title}」にしくじって怪我を負い、あと{days}日ほどは依頼を受けずに休んでいる。"
RUMOR_NOTE = "この土地では、冒険者の{name}が「{title}」を片付けたと噂になっている（{days}日前）。"

# ---- 画面に出る設定の既定の原文（訳を引く印）-------------------------------
# 設定の値が既定と同じときだけ訳を引き、手で書き換えた文は書いたまま出す（`localized`）。
# 設定の定数そのものには印を付けない（check_mods の既定値の突き合わせから外れるため）。
# プロンプトに入る設定（APPROACH_*・REASON_FALLBACK・*_NOTE）は画面の言語でなくプロンプトの言語の訳を引く（`prompt_setting`）。
DEFAULT_INTRO_FALLBACK_TEXT = i18n.mark(
    "ギルドの片隅で、冒険者の{name}が{player}を値踏みするように眺めている。{known}を聞きつけ、張り合う気でいるらしい。")
DEFAULT_TARGET_SUFFIX_TEXT = i18n.mark("（{name}が狙っている・あと{days}日）")
DEFAULT_TARGET_ANNOUNCE_TEXT = i18n.mark("冒険者の{name}が、掲示板の「{title}」に目を付けたようだ。")
DEFAULT_TAKEN_ANNOUNCE_TEXT = i18n.mark("掲示板から「{title}」の貼り紙が剥がされている。{name}が片付けたらしい。")
DEFAULT_FAILED_ANNOUNCE_TEXT = i18n.mark("「{title}」に挑んだ{name}がしくじって怪我を負ったと、掲示板の前で噂されている。")
DEFAULT_WIN_ANNOUNCE_TEXT = i18n.mark("{name}が狙っていた依頼を、先に片付けた。")
DEFAULT_CLEANUP_ANNOUNCE_TEXT = i18n.mark("{name}がしくじった「{title}」を、代わりに片付けた。")
DEFAULT_STANCE_ANNOUNCE_1_TEXT = i18n.mark("{name}の態度から、わずかに棘が抜けたようだ。")
DEFAULT_STANCE_ANNOUNCE_2_TEXT = i18n.mark("{name}は、もう{player}を格下とは見ていないらしい。")
DEFAULT_STANCE_ANNOUNCE_3_TEXT = i18n.mark("{name}は、すっかり{player}に一目置いているようだ。")
#: 文型の `{known}` の形。画面には画面の言語、プロンプトにはプロンプトの言語の訳を引く（`known_text`）。
KNOWN_EPITHET_TEXT = i18n.mark("「{epithet}」の二つ名")
KNOWN_DEEDS_TEXT = i18n.mark("{player}の活躍の噂")
#: 主人公が指名した人の、登場の語り（画面）と張り合う理由（プロンプト）の文型。LLM を使わないときに出す。
CALLED_FALLBACK_TEXT = i18n.mark("{player}が張り合う相手に{name}の名を挙げたと、ギルドで評判になっている。それを聞いた{name}は、鼻で笑って腕を組んだ。")
CALLED_REASON_TEXT = i18n.mark("{player}に張り合う相手として名指しされ、格の違いを見せつけてやろうと思っている")
#: 主人公の名前が引けないときの呼び名（プロンプトには原文、画面には訳）。
PLAYER_FALLBACK = "プレイヤー"
PLAYER_FALLBACK_TEXT = i18n.mark("プレイヤー")
#: プロンプトに入る呼び名の予備（主人公・ギルド・旅人）。ほかの言語の語は lang/ の表から引く（無い言語は英語）。
#: 画面の訳（`PLAYER_FALLBACK_TEXT`）と別の語なので文脈 "prompt" で分ける。
PROMPT_PLAYER_FALLBACK = i18n.mark("プレイヤー", _ctx="prompt")
PROMPT_GUILD_FALLBACK = i18n.mark("ギルド", _ctx="prompt")
PROMPT_TRAVELER_FALLBACK = i18n.mark("旅人", _ctx="prompt")


def localized(value, default):
    """設定の値が既定の原文と同じときだけ訳を引く。手で書いた形はそのまま。"""
    return t(default) if value == default else value


# ---- プロンプトに入る設定の既定の原文（訳を引く印。TECH.md §5.3）---------------
# ライバルと住人の会話の profile、第一声の状況はゲームのプロンプトに入るので、プロンプトの言語の訳を引く。
# 訳は lang/<言語>.json。設定画面の既定値の表示も同じ表を引く。
# 設定の文は値が既定のままのときだけ替える（手で書いた文は書いたまま。`prompt_setting`）。
#: 設定の名前 → 既定の原文。
PROMPT_SETTING_DEFAULTS = {
    "RIVAL_NOTE": i18n.mark("あなたは同じ冒険者として{player}を張り合う相手と見ている。理由は、{reason}から。"
                            "依頼の取り合いはこれまで、あなたが{rival_wins}回、{player}が{player_wins}回先に片付けた。"),
    "STANCE_NOTE_0": i18n.mark("{player}のことは格下だと見下していて、口を開けば嫌味や挑発が出る。"),
    "STANCE_NOTE_1": i18n.mark("口では張り合っているが、{player}の腕は認め始めていて、嫌味にも以前ほどの棘は無い。"),
    "STANCE_NOTE_2": i18n.mark("{player}を対等な好敵手と認め、敬意を持って競い合っている。"),
    "STANCE_NOTE_3": i18n.mark("{player}の実力にすっかり感服していて、張り合うより認められたがり、何かと持ち上げる。"),
    "RIVAL_AIM_NOTE": i18n.mark("いまは「{title}」を狙っていて、{days}日ほどのうちに片付けるつもりでいる。"),
    "RIVAL_AWAY_NOTE": i18n.mark("先日「{title}」にしくじって怪我を負い、あと{days}日ほどは依頼を受けずに休んでいる。"),
    "RUMOR_NOTE": i18n.mark("この土地では、冒険者の{name}が「{title}」を片付けたと噂になっている（{days}日前）。"),
    "REASON_FALLBACK": i18n.mark("{known}を聞き、格の違いを見せつけてやろうと思っている"),
    "APPROACH_INTRO": i18n.mark("張り合う相手として{player}の前に初めて現れ、名乗りを上げに来た"),
    "APPROACH_CALLED": i18n.mark("{player}が自分を張り合う相手に名指ししたと聞き、受けて立つと告げに来た"),
    "APPROACH_TAKEN": i18n.mark("「{title}」を先に片付けたことを、{player}に見せつけに来た"),
    "APPROACH_LOST": i18n.mark("狙っていた「{title}」を{player}に先に片付けられ、そのことで声をかけてきた"),
    "APPROACH_CLEANUP": i18n.mark("自分がしくじった「{title}」を{player}が片付けたと聞き、そのことで声をかけてきた"),
    "APPROACH_CONTEST": i18n.mark("依頼を先に{goal}件片付けた方の勝ちという勝負を{player}に挑みに来た。"
                                  "自分が負ければ{stake}を渡し、勝てば{gold}ゴールドを受け取ると言う"),
    "APPROACH_BEATEN": i18n.mark("依頼の数を競う勝負で{player}に負けた（賭けの払いはもう済んでいる）。そのことで声をかけてきた"),
    "APPROACH_TRIUMPH": i18n.mark("依頼の数を競う勝負で{player}に勝った（賭けの払いはもう済んでいる）。それを見せつけに来た"),
}
#: 態度の段ごとの設定の名前（`STANCE_NOTE_0` 〜 `STANCE_NOTE_3`）。
STANCE_NOTE_NAMES = ("STANCE_NOTE_0", "STANCE_NOTE_1", "STANCE_NOTE_2", "STANCE_NOTE_3")
# 前の版は英語の文（取り合いの結末・第一声の状況・`{known}`・呼び名の予備）をコードの言語ごとの表に持ち、
# 表に無い言語は日本語の文だった。今は lang/ の表から引く（TECH.md §5.17）。
#: 文と文、取り合いの項目のつなぎ（英語は空白と「, 」）。以下の表は `t.pick` で引き、表に無い言語は英語の値
#: （文が英語に落ちるので。TECH.md §5.17）。日本語の文のつなぎは空文字なので `_empty=True` で引く。
#: 前の版は MOD の中の `for_language` に英語の既定を渡していた（理由の上限と句点は日本語の値に落ちていた）。
NOTE_JOINERS = {"ja": "", "en": " "}
ITEM_JOINERS = {"ja": "、", "en": ", "}
#: 理由をライバルとの会話のプロンプトに入れるときの上限（字）。控えには全文を入れる。
#: 英語は日本語の1字がおよそ2.5字に当たる見積もり（80 → 200）。
REASON_CHARS_BY_LANGUAGE = {"ja": 80, "en": 200}
#: 理由の末尾から落とす字。句点（英語の答えは「.」で終わる。英語の組は日本語の句点も含む）と、
#: 頼み文の「文末は「〜」で止める」をそのまま書き写した波線（ローカルのモデル）。
REASON_STOPS = {"ja": "。〜～", "en": "。.〜～~"}


def prompt_setting(name, lang=None):
    """プロンプトに入る設定の文。既定のままなら言語 `lang`（省けば今のプロンプトの言語）の文、手で書いた文は書いたまま。"""
    value = globals()[name]
    if value != PROMPT_SETTING_DEFAULTS.get(name):
        return value
    return t.lookup(value, lang or llm.prompt_language())


# ---- 設定にしない定数 ----------------------------------------------------
OWNER = "354_rival_adventurer"         # modnpc の層の持ち主（フォルダ名）
LOG_BASENAME = "rival_adventurer.log"
STATE_DIRNAME = "rival_adventurer"
STORE_ATTR = "_instantale_rival_adventurer"
SETTLEMENT_QUEST = "settlement_quest"  # 掲示板の QuestChoiceManager の第1引数（GAME.md §2.9）
CHOICE_SPEC = "QuestChoiceManager"
STORY_QUEST_FIELD = "story_quest"
RUMOR_LIMIT = 2                        # 1回の会話に足す噂の件数
HISTORY_LIMIT = 3                      # ライバル本人に渡す最近の取り合いの件数
#: 取り合いの結末を本人に渡す言い方（`rivalry.RIVAL_WON` など）。
#: ほかの言語の文は lang/ の表から引く（`rival_note`）。
HISTORY_WORDS = {"rival": i18n.mark("「{title}」はあなたが先に片付けた"),
                 "player": i18n.mark("「{title}」は{player}に先を越された"),
                 "failed": i18n.mark("「{title}」はあなたがしくじった"),
                 "cleanup": i18n.mark("「{title}」はあなたがしくじった後、{player}に片付けられた")}
HISTORY_NOTE = i18n.mark("最近の取り合い: {items}。")
#: `301_quest_from_conversation` の控え（周回の鍵（世界×主人公） → {依頼id: 依頼人}）。
#: 会話から頼んで作ってもらった依頼は狙わない（読むだけ。DOC.md「決まり」）。
CONVERSATION_QUESTS_FILE = "quest_clients.json"
#: `317_reputation` の控えのフォルダ（周回の鍵ごと）。二つ名を読むだけ。
REPUTATION_DIRNAME = "reputation"
#: 登場の語りの頼み。`output_data\` に別々に残るよう MOD 専用の名前。
MANAGER_INTRO = "mod_rival_adventurer_intro"
INTRO_TIMEOUT = 90                     # 秒。返らなければ文型の語りに降りる
# 語りは控えと物語欄に出るだけなので字数で捨てない。これは答えの暴走よけで、超えたときだけ文型に降りる
# （2〜3文の語りは英語でも 1000 字に届かない）。英語の語りが 750 字の上限で捨てられていたため。
INTRO_RUNAWAY_CHARS = 4000
REASON_CHARS = 80                      # 理由をプロンプトに入れるときの日本語の上限（`REASON_CHARS_BY_LANGUAGE` の ja と同じ値）
DEED_CHARS = None                      # プロンプトに渡す功績1件の上限（None は切らない。VERIFICATION.md §3.95）
PROFILE_CHARS = None                   # プロンプトに渡す人物の素性の上限（同上）

#: ロードの入口（ローダの窓口 `loads`。TECH.md §3.3.21）。
LOAD_KINDS = (loads.LOAD, loads.NEW_GAME)

#: 声をかける場所（施設の種類）と、ローダの窓口 `arrivals` での優先度（`300_` は 0）。
GUILD_TYPE = "guild"
APPROACH_PRIORITY = 10
TOPIC_LIMIT = 3                        # 溜めておく話の種の数
APPROACH_TTL = 60.0                    # 第一声の読み替えの予約の寿命（秒。ローダの窓口 `arrivals.opening`）
#: 第一声の頼み文の最後の1件をこれに差し替える（`300_` と同じ手）。ほかの言語の文は lang/ の表から引く。
APPROACH_LINE = i18n.mark("<状況: {facility}に入ってきた{player}を見つけ、あなたの方から声をかけた。"
                          "用件: {topic}。呼び止める第一声を述べよ>")

INTRO_PROMPT = """あなたはRPGの語り手です。
{scene}

# 世界
{world}

# {name}（ライバルになる冒険者）
{rival}

# {player}について{name}が耳にしていること
{known}

# 書くこと
- narration: その場面の語り。2〜3文、常体。{name}の台詞を1つ含めてよい。{name}は{player}を格下と見下している。{player}の台詞や行動は書かない
- reason: {name}が{player}と張り合う理由。{name}の経歴・性格と、耳にしていることのどれかを結び付けて、この人だけの理由にする。{name}の内心として1文で言い切る（「から」や「〜」で終えない）
"""
#: 場面の指定。抽選で現れたときと、主人公が指名したとき。
#: 理由の見本は置かない（見本の文がそのまま返り、誰の理由も同じになる。VERIFICATION.md §3.184）。
INTRO_SCENE = "冒険者「{name}」が、同じ冒険者「{player}」を張り合う相手と見定めた場面を書いてください。"
CALLED_SCENE = ("冒険者「{player}」が、同じ冒険者「{name}」を張り合う相手に名指ししました。"
                "それを聞いた{name}が、受けて立つと決める場面を書いてください。")


def _store():
    """世代をまたぐ入れ物。プロセスに1つ（TECH.md §3.5。旧い版の入れ物に足りない鍵の埋め方はローダの `state.process_store`）。"""
    store = loader_state.process_store(STORE_ATTR, {"worlds": None, "reputation": None, "worker": None,
                                                    "rng": None})
    # 乱数は型で照合しない（既定値 None の鍵は無いときだけ埋まる）。差し替えた乱数（検査の固定値）を作り直さないため
    if store["rng"] is None:
        store["rng"] = random.Random()
    return store


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def suffix_pattern(template, names=()):
    """`TARGET_SUFFIX` で付けた添え字を見つける正規表現。値が何でも剥がせるように。

    値の部分は括弧をまたがせない。またがせると、題名に全角の括弧がある依頼で
    題名の括弧から末尾までを1つの添え字と読んで、題名を削る。
    括弧の入った名前は、`names` に渡した名前そのものとだけ照らし合わせる。
    """
    parts = re.split(r"(\{[^{}]*\})", template or "")     # 奇数番目が値の欄
    if not any(parts[::2]):
        return None
    value = "[^（）()]*?"
    known = "(?:{})".format("|".join([re.escape(name) for name in names] + [value]))
    return re.compile("".join(re.escape(part) if index % 2 == 0 else known if part == "{name}" else value
                              for index, part in enumerate(parts)) + r"$")


def order_bucket(bucket):
    """控えを書く直前に並びを固定する。勝負の3つの鍵は `contest.py` が持つ。"""
    out = rivalry.order_bucket(bucket)
    out["contest"] = contests.order_contest(out["contest"])
    out["contests"] = contests.order_contests(out["contests"])
    out["record"] = contests.order_record(out["record"])
    return out


# ============================================================ 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(
            ctx, STATE_DIRNAME, default=rivalry.new_bucket,
            order=order_bucket, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    if store["reputation"] is None:
        store["reputation"] = loader_state.WorldStore(ctx, REPUTATION_DIRNAME, own=False)
    reputation = store["reputation"].rebind(ctx)
    rng = store["rng"]
    screen = ui.Screen(ctx, write, tag="rival adventurer")
    # 添え字を剥がすための控え。使った文型・添え字に付けた括弧入りの名前・組んだ正規表現（文型と名前の組ごとに1回だけ組む）。
    suffix_templates, bracketed, suffix_patterns = [TARGET_SUFFIX], set(), {}
    stance_announces = (None, STANCE_ANNOUNCE_1, STANCE_ANNOUNCE_2, STANCE_ANNOUNCE_3)
    stance_defaults = (None, DEFAULT_STANCE_ANNOUNCE_1_TEXT, DEFAULT_STANCE_ANNOUNCE_2_TEXT,
                       DEFAULT_STANCE_ANNOUNCE_3_TEXT)

    def ledger(app):
        key = worlds.playthrough(app)
        return key, worlds.load(key)

    def left_behind(job):
        """背景の仕事を頼んだ周回が、もう開かれていないか。人物も世界も `app` から読むので、別の周回の中身で書いてしまう。

        捨てた仕事は、その周回を次に読み込んだとき `reconcile` が頼み直す。
        """
        return worlds.playthrough(job["app"]) != job["key"]

    # ------------------------------------------------------------ 世界を読む
    def live_quests(app):
        """生きた一覧（`world.quests`）。掲示板が読むのはこちら（GAME.md §2.9.1）。"""
        quests = getattr(getattr(app, "world", None), "quests", None)
        return quests if isinstance(quests, dict) else {}

    def quest_title(quest, fallback=""):
        title = ui.quest_value(quest, "quest_title", "")
        return title.strip() if isinstance(title, str) and title.strip() else fallback

    def is_completed(quest):
        return ui.quest_status(quest) == ui.QUEST_COMPLETED

    def cleared_count(app):
        """プレイヤーが片付けた掲示板の依頼の数（`world.quests` の `completed`）。

        ストーリークエスト・会話から作った依頼・掲示板に出さない依頼（窓口 `board`）は数えない（DOC.md「決まり」）。
        会話から受けた依頼は、片付けた後に `kept_off` から外れる（`358_`）ので、依頼人の窓口でも見る。
        """
        skip = conversation_quests(app) | quest_board.kept_off(app) \
            | {row["quest"] for row in quest_clients.clients(app)}
        return sum(1 for quest_id, quest in live_quests(app).items()
                   if quest is not None and is_completed(quest) and str(quest_id) not in skip
                   and ui.quest_value(quest, "quest_type", None) != STORY_QUEST_FIELD)

    def not_for_rivals(app):
        """ライバルが狙わず、片付けもしない依頼の id。掲示板に出さない依頼（窓口 `board`）と、
        主人公だけの依頼（窓口 `quest_claims`。片付けると移動する道の依頼など）。"""
        return quest_board.kept_off(app) | quest_claims.reserved(app)

    def is_story(app, quest):
        """ストーリークエストか（`318_` の `story_reason` と同じ見分け方）。

        ストーリークエストは別の表にあり、id（0〜4）が掲示板の依頼と重なる。
        種類の項目が欠けた物があるので、id が掲示板の依頼の一覧に無いときもストーリークエストとみなす。
        """
        if quest is None:
            return False
        if ui.quest_value(quest, "quest_type", None) == STORY_QUEST_FIELD:
            return True
        quest_id = ui.quest_value(quest, "id", None)
        return quest_id is not None and str(quest_id) not in {str(key) for key in live_quests(app)}

    def conversation_quests(app):
        """`301_` が会話から作った依頼の id。読めなければ空。

        `301_` の控えは周回の鍵で引く（TECH.md §5.4）。世界名だけの鍵は読まない。
        移すのは `301_` の仕事で、移す前に読むと同じ世界の前の主人公の依頼 id を除きうる
        （依頼の id は作り直した周回で振り直される）。移されるまでは除く依頼が無いだけで済む。
        """
        try:
            path = os.path.join(ctx.state_dir, CONVERSATION_QUESTS_FILE)
            if not os.path.isfile(path):
                return set()
            data = ctx.read_json(path, {})
            mine = (data or {}).get(loader_state.playthrough_key(app))
            return {str(qid) for qid in mine} if isinstance(mine, dict) else set()
        except Exception:
            ctx.log_exc("rival adventurer: cannot read {}".format(CONVERSATION_QUESTS_FILE))
            return set()

    def open_quests(app, area_id, bucket):
        """その土地でライバルが狙える依頼 `[(id, 難易度)]`。

        掲示板に出る条件（その土地の依頼で未完了）から、ストーリークエスト・隠した依頼・
        プレイヤーが受けている依頼・会話から作った依頼・ライバルが片付けない依頼（`not_for_rivals`）を除く。
        """
        taken = rivalry.taken_of(bucket)
        current = ui.current_quest_id(app)
        skip = conversation_quests(app) | not_for_rivals(app)
        rows = []
        for quest_id, quest in live_quests(app).items():
            quest_id = str(quest_id)
            if quest is None or quest_id in taken or quest_id == current or quest_id in skip:
                continue
            if str(ui.quest_value(quest, "neighboring_settlement_id", "")) != str(area_id):
                continue
            if ui.quest_value(quest, "quest_type", None) == STORY_QUEST_FIELD:
                continue
            if is_completed(quest):
                continue
            rows.append((quest_id, _int(ui.quest_value(quest, "difficulty", None))))
        return rows

    def level_of(app, npc_id):
        for value in (getattr(ui.character_of(app, npc_id), "experience_level", None),
                      (save_npcs(app).get(str(npc_id)) or {}).get("experience_level")):
            if _int(value) is not None:
                return value
        return None

    def raw_of(app, npc_id, name):
        """人物の項目。実行時の Character を先に、無ければ素データ。"""
        value = getattr(ui.character_of(app, npc_id), name, None)
        if value is None:
            value = (save_npcs(app).get(str(npc_id)) or {}).get(name)
        return value

    def is_dead(app, npc_id):
        """実行時の Character を先に、無ければ素データで見る（ロード直後は名簿が空）。

        死の印の読み方はローダの `npcs.is_dead`（Character でも素データの辞書でも読み、modnpc の人物の属性も見る）。
        """
        character = ui.character_of(app, npc_id)
        return npcs.is_dead(character if character is not None else save_npcs(app).get(str(npc_id)))

    def exists(app, npc_id):
        return ui.character_of(app, npc_id) is not None or str(npc_id) in save_npcs(app)

    def in_party(app, npc_id):
        return str(npc_id) in {str(member) for member in ui.party_member_ids(app)}

    def adventurers(app):
        """名簿（`Area.adventurer_npcs`）に載っている冒険者の id。土地の順。"""
        found = []
        for _area_id, area in sorted((ui.world_areas(app) or {}).items(),
                                     key=lambda item: ui.id_sort_key(item[0])):
            for raw in getattr(area, "adventurer_npcs", None) or []:
                if str(raw) not in found:
                    found.append(str(raw))
        return found

    def home_area(app, npc_id):
        """その冒険者が名簿に載っている土地。無ければ ""。"""
        for area_id, area in (ui.world_areas(app) or {}).items():
            if str(npc_id) in [str(raw) for raw in getattr(area, "adventurer_npcs", None) or []]:
                return str(area_id)
        return ""

    def player_level(app):
        return _int(getattr(getattr(app, "player", None), "experience_level", None))

    def player_name(app, fallback=PLAYER_FALLBACK):
        return ui.player_name(app, fallback=fallback)

    def shown_player_name(app):
        """画面に出す文に埋める主人公の名前。引けないときの呼び名だけ訳す。"""
        name = player_name(app)
        return t(PLAYER_FALLBACK_TEXT) if name == PLAYER_FALLBACK else name

    def prompt_player_name(app, lang=None):
        """プロンプトに埋める主人公の名前。引けないときの呼び名は言語 `lang`（省けば今のプロンプトの言語）の語（日本語は `PLAYER_FALLBACK`）。"""
        return player_name(app, fallback=t(PROMPT_PLAYER_FALLBACK, _ctx="prompt",
                                           _lang=lang or llm.prompt_language()))

    def rival_name(app, bucket):
        rival = bucket.get("rival") or {}
        return ui.character_name(app, rival.get("id"), fallback=rival.get("name") or "")

    def epithet_of(app):
        """`317_` の二つ名。入っていない・まだ編まれていなければ ""。

        `317_` の控えは周回の鍵で引く（`conversation_quests` と同じく、世界名だけの鍵は読まない）。
        """
        try:
            bucket = reputation.load(loader_state.playthrough_key(app), fresh=True)
        except Exception:
            ctx.log_exc("rival adventurer: cannot read the epithet")
            return ""
        record = bucket.get("epithet") if isinstance(bucket, dict) else None
        text = record.get("epithet") if isinstance(record, dict) else None
        return text.strip() if isinstance(text, str) and text.strip() else ""

    def deeds_of(app, limit=2):
        """プレイヤーの功績の文（`area_history` の `achievements`）。土地ごとの最新を `limit` 件。"""
        history = getattr(getattr(app, "player", None), "area_history", None)
        if not isinstance(history, dict):
            data = getattr(app, "save_data_dict", None)
            player = data.get("player_data") if isinstance(data, dict) else None
            history = player.get("area_history") if isinstance(player, dict) else None
        found = []
        for _area_id, row in (history or {}).items() if isinstance(history, dict) else ():
            deeds = row.get("achievements") if isinstance(row, dict) else None
            if isinstance(deeds, list) and deeds and isinstance(deeds[-1], str):
                found.append(frames.short(deeds[-1].strip(), DEED_CHARS))
        return found[-limit:]

    def known_text(app, shown=False):
        """ライバルが耳にしているプレイヤーの評判の一言（文型の `{known}`）。

        `shown` が真なら画面に出す文（登場の語り）向けに訳す。既定はプロンプト向けの原文。
        """
        epithet = epithet_of(app)
        if shown:
            if epithet:
                return t(KNOWN_EPITHET_TEXT, epithet=epithet)
            return t(KNOWN_DEEDS_TEXT, player=shown_player_name(app))
        lang = llm.prompt_language()
        if epithet:
            return t(KNOWN_EPITHET_TEXT, epithet=epithet, _lang=lang)
        return t(KNOWN_DEEDS_TEXT, player=prompt_player_name(app, lang), _lang=lang)

    # ------------------------------------------------------------ ライバルを選ぶ
    def rival_alive(app, bucket):
        """ライバルがまだ居るか。居なくなっていれば（死亡・消去）台帳を空にして False。"""
        rival = bucket.get("rival")
        if not isinstance(rival, dict) or not rival.get("id"):
            return False
        npc_id = str(rival["id"])
        if exists(app, npc_id) and not is_dead(app, npc_id):
            return True
        write("rival: {} ({}) is gone; the next rival is drawn on a quest clear".format(
            rival.get("name"), npc_id))
        rivalry.reset_rival(bucket)
        return False

    def drop_gone(app, bucket):
        """居なくなった人（死亡・消去）を台帳から外す。外したら True。"""
        gone = False
        for npc_id in rivalry.ids(bucket):
            with rivalry.focused(bucket, npc_id):
                gone = not rival_alive(app, bucket) or gone
        return gone

    def choosable(app, bucket):
        """ライバルに選べる冒険者の id。ライバル・仲間・亡くなった人・旅や休養で居ない人を除く。"""
        skip = {str(member) for member in ui.party_member_ids(app)} | set(rivalry.ids(bucket))
        return [npc_id for npc_id in adventurers(app)
                if npc_id not in skip and exists(app, npc_id) and not absences.is_away(app, npc_id)
                and not is_dead(app, npc_id)]

    def nearest(app, bucket):
        """抽選と「おまかせ」で選ぶ1人 `(id か None, 候補の数)`。前に外した人・選び直した人は選ばない。"""
        declined = set(rivalry.declined_of(bucket))
        candidates = [(npc_id, level_of(app, npc_id)) for npc_id in choosable(app, bucket) if npc_id not in declined]
        here = ui.area_id_of(ui.current_area(app))
        return rivalry.pick_rival(candidates, player_level(app), rng, local=[
            row[0] for row in candidates if here and home_area(app, row[0]) == str(here)]), len(candidates)

    def draw_rival(app, bucket, day, forced=False):
        """依頼を片付けたときの抽選。当たってライバルを選べたら True。

        `forced` は設定画面で選び直した後の読み込み（`redraw`）。件数と確率の抽選を飛ばしてすぐ選ぶ。
        選び直した人（`declined`）はどちらでも選ばない。
        """
        clears = cleared_count(app)
        if not forced:
            if not rivalry.may_draw(clears, RIVAL_AFTER_QUESTS):
                write("draw: {} quest(s) cleared, waiting for {}".format(clears, RIVAL_AFTER_QUESTS))
                return False
            roll = rng.random()
            if roll >= RIVAL_CHANCE_PERCENT / 100.0:
                write("draw: missed ({:.2f} >= {}%), {} quest(s) cleared".format(
                    roll, RIVAL_CHANCE_PERCENT, clears))
                return False
        chosen, count = nearest(app, bucket)
        if chosen is None:
            write("draw: hit but no adventurer to choose")
            return False
        row = rivalry.new_person()
        row["rival"] = {"id": chosen, "name": ui.character_name(app, chosen),
                        "chosen_day": day, "stance": 0, "stance_told": True,
                        "reason": "", "intro": "", "intro_told": False}
        rivalry.push_topic(row, rivalry.TOPIC_INTRO, "", day, TOPIC_LIMIT)
        rivalry.enter(bucket, row, day)
        declined = rivalry.declined_of(bucket)
        write("draw{}: chose {} ({}) Lv{} for player Lv{} among {} adventurer(s){}".format(
            "[redraw]" if forced else "", bucket["rival"]["name"], chosen, level_of(app, chosen),
            player_level(app), count,
            ", {} declined".format(len(declined)) if declined else ""))
        return True

    # ------------------------------------------------------------ 登場の語り
    def intro_messages(app, rival_id, called=False):
        rival_lines = []
        for label, name in (("経歴", "profile"), ("性格", "personality"),
                            ("話し方", "speech_style")):
            value = raw_of(app, rival_id, name)
            if isinstance(value, str) and value.strip():
                rival_lines.append("{}: {}".format(label, frames.short(value.strip(),
                                                                       PROFILE_CHARS)))
        rival_lines.append("Lv: {}".format(level_of(app, rival_id)))
        known = []
        epithet = epithet_of(app)
        if epithet:
            known.append("「{}」の二つ名で知られている".format(epithet))
        known.extend(deeds_of(app))
        if not known:
            known.append("最近名を上げ始めた冒険者だという噂")
        name, player = ui.character_name(app, rival_id), prompt_player_name(app)
        prompt = INTRO_PROMPT.format(
            name=name, player=player,
            scene=(CALLED_SCENE if called else INTRO_SCENE).format(name=name, player=player),
            world=ui.world_overview(app) or "（不明）",
            rival="\n".join(rival_lines), known="\n".join("- " + line for line in known))
        # プロンプトは日本語のまま、出力の言語の指示だけを足す（日本語表示では何も足さない。TECH.md §5.3）
        return llm.add_language_rule([{"role": "user", "content": prompt}])

    def write_intro(job):
        """背景で語りと理由を作り、台帳へ入れて出す。LLM が使えなければ文型。"""
        app = job["app"]
        rival_id = job["rival"]
        narration, reason = "", ""
        with worlds.lock:
            if left_behind(job):
                write("intro: another playthrough is open; dropped")
                return
            row = rivalry.person(worlds.load(job["key"]), rival_id)
            if row is None:
                write("intro: {} is no longer a rival; dropped".format(rival_id))
                return
            called = bool(row["rival"].get("called"))
        if INTRO_USE_LLM:
            structure = llm.create_structure(ctx, "RivalIntro", {
                "narration": (str, ...), "reason": (str, ...)}, label="rival adventurer")
            raw = None
            if structure is not None:
                raw = llm.ask(ctx, MANAGER_INTRO, intro_messages(app, rival_id, called),
                              timeout=INTRO_TIMEOUT, structure=structure,
                              label="rival adventurer", write=write)
            if isinstance(raw, dict):
                narration = str(raw.get("narration") or "").strip()
                # 英語の答えは「.」で終わるので、それも落とす（`REASON_STOPS`）
                reason = rivalry.bare_reason(raw.get("reason"), t.pick(REASON_STOPS, _lang=llm.prompt_language()))
            if len(narration) > INTRO_RUNAWAY_CHARS:
                write("intro: narration ran away ({} chars); using the template".format(len(narration)))
                narration = ""
            # 理由は全文を控える。会話のプロンプトに入れるときだけ切る（`rival_note`）。
            # 英語の理由が上限を超えて文型に戻されていたため。
        name = ui.character_name(app, rival_id)
        # 語りは画面に出す（控えには出す言語の文で入る）。理由はライバルとの会話に渡るので、英語表示では英語の文。
        narration = narration or rivalry.format_text(
            t(CALLED_FALLBACK_TEXT) if called else localized(INTRO_FALLBACK, DEFAULT_INTRO_FALLBACK_TEXT), name=name,
            player=shown_player_name(app), known=known_text(app, shown=True))
        reason = reason or rivalry.format_text(
            t(CALLED_REASON_TEXT, _lang=llm.prompt_language()) if called else prompt_setting("REASON_FALLBACK"),
            name=name, player=prompt_player_name(app), known=known_text(app))
        with worlds.lock:
            if left_behind(job):
                write("intro: another playthrough was opened while writing; dropped")
                return
            bucket = worlds.load(job["key"])
            with rivalry.focused(bucket, rival_id) as here:
                if not here:
                    write("intro: the rival changed while writing; dropped")
                    return
                bucket["rival"]["intro"] = narration
                bucket["rival"]["reason"] = reason
                duel.prepare(app, job["key"], bucket, ui.game_day(app))     # 名乗りの後に持ちかける勝負を先に用意する
            worlds.save(job["key"])
        write("intro: {!r} / reason {!r}".format(narration[:80], reason))
        screen.when_idle(app, lambda: tell_intro(app), cancel_if=lambda: busy_reason(app),
                         tag="rival adventurer intro")

    def run_job(job):
        """背景の仕事。勝負の頼み（`duel.py`）でなければ登場の語り。"""
        if not duel.run_job(job):
            write_intro(job)

    worker = store["worker"] = jobs.rebind(
        store["worker"]
        or jobs.Worker(ctx, run_job, name="rival_adventurer", label="rival adventurer",
                       key=lambda job: (job.get("kind", "intro"), job["key"], job.get("rival"), job.get("mark"))),
        ctx, run_job, write)

    def ask_intro(app, key, rival_id):
        worker.enqueue({"app": app, "key": key, "rival": str(rival_id)})

    def busy_reason(app):
        """語りを出すのを見送る理由。出してよければ None。

        旗の表はローダの `ui.BUSY_FLAGS`（戦闘・会話の最中には割り込まない。GAME.md §2.6）。依頼の最中も見送る。
        """
        return (ui.busy_flags(app, on_quest=True) or [None])[0]

    def tell_intro(app):
        """まだ出していない登場の語りを出す。出したら True。"""
        with worlds.lock:
            key, bucket = ledger(app)
            rows = [row["rival"] for row in rivalry.everyone(bucket)
                    if row["rival"].get("intro") and not row["rival"].get("intro_told")]
            for rival in rows:
                rival["intro_told"] = True
            if rows:
                worlds.save(key)
        for rival in rows:
            screen.say(app, rival["intro"])
        return bool(rows)

    # ------------------------------------------------------------ 態度
    def soften(app, bucket, floor, why):
        """態度を `floor` 段まで和らげる。和らいだら知らせる文（無ければ ""）。"""
        stance = rivalry.raise_stance(bucket, floor)
        if stance is None:
            return ""
        write("stance: {} -> {} ({})".format(rival_name(app, bucket), stance, why))
        return stance_announce(app, bucket, stance)

    def stance_announce(app, bucket, stance):
        """態度が `stance` 段になったことを知らせる画面の文。"""
        return rivalry.format_text(localized(stance_announces[stance], stance_defaults[stance]),
                                   name=rival_name(app, bucket), player=shown_player_name(app))

    def stance_line(app, bucket):
        """まだ知らせていない態度の変化の文。出すと印を付ける（錠は呼び側）。"""
        rival = bucket.get("rival")
        if not isinstance(rival, dict) or rival.get("stance_told", True):
            return ""
        rival["stance_told"] = True
        stance = rivalry.stance_of(bucket)
        return stance_announce(app, bucket, stance) if stance else ""

    def raise_level(app, npc_id):
        """Lv を `LEVEL_STEP` 上げる。実行時の Character とセーブの素データの両方へ（世界の骨格には書かない）。

        上げた後の Lv を返す。
        """
        before = level_of(app, npc_id)
        if before is None:
            return None
        after = min(int(LEVEL_MAX), before + max(0, int(LEVEL_STEP)))
        if after <= before:
            return before
        character = ui.character_of(app, npc_id)
        if character is not None:
            character.experience_level = after
        for _where, holder in save_stores(app):
            data = holder.get(str(npc_id))
            if isinstance(data, dict):
                data["experience_level"] = after
        return after

    # ------------------------------------------------------------ 狙う・挑む
    def urgent_targets(app, bucket):
        """急ぎの依頼（窓口 `quest_claims`）のうち、ライバルが狙える依頼 `[(id, 難易度, 土地)]`。

        狙える条件は普段の狙いと同じ（`open_quests`）。土地は問わない（出来事は世界各地で起きる）。
        """
        rows = []
        open_by_area = {}
        for row in quest_claims.urgent(app):
            area = row.get("area")
            if not area:
                continue
            if area not in open_by_area:
                open_by_area[area] = dict(open_quests(app, area, bucket))
            if row["quest"] in open_by_area[area]:
                rows.append((row["quest"], open_by_area[area][row["quest"]], area))
        return rows

    def aim(app, bucket, day, area_id, why):
        """依頼に狙いを付ける。付けたら True。

        急ぎの依頼（`URGENT_FIRST`）があれば、`area_id` に関わらずそちらを先に狙う。
        無ければ `area_id` の土地の依頼から選ぶ。
        """
        if not area_id or not rivalry.may_aim(bucket, day):
            return False
        rival_id = str((bucket.get("rival") or {}).get("id") or "")
        if not rival_id or in_party(app, rival_id):
            return False
        level = level_of(app, rival_id)
        quest_id = None
        if URGENT_FIRST:
            urgent = urgent_targets(app, bucket)
            quest_id = rivalry.pick_target([(qid, diff) for qid, diff, _area in urgent],
                                           level, REACH_LEVELS, rng, near=player_level(app))
            if quest_id is not None:
                area_id = {qid: area for qid, _diff, area in urgent}[quest_id]
                why = "{}+urgent".format(why)
        if quest_id is None:
            quests = open_quests(app, area_id, bucket)
            quest_id = rivalry.pick_target(quests, level, REACH_LEVELS, rng, near=player_level(app))
        if quest_id is None:
            return False
        quest = live_quests(app).get(quest_id)
        due = rivalry.due_day(day, rng, DUE_DAYS_MIN, DUE_DAYS_MAX)
        bucket["target"] = {"quest": quest_id, "area": str(area_id),
                            "title": quest_title(quest, quest_id),
                            "set_day": day, "due_day": due, "told": False}
        write("aim[{}]: {} -> quest {} {!r} in area {} (difficulty {}), due day {}".format(
            why, rival_name(app, bucket), quest_id, bucket["target"]["title"], area_id,
            ui.quest_value(quest, "difficulty", None), due))
        return True

    def settle(app, bucket, day):
        """狙いの決着。変えたら True。"""
        target = bucket.get("target")
        if not isinstance(target, dict):
            return False
        rival_id = str((bucket.get("rival") or {}).get("id") or "")
        quest_id = str(target.get("quest"))
        quest = live_quests(app).get(quest_id)
        if quest is None:
            bucket["target"] = None
            write("settle: quest {} is gone; target dropped".format(quest_id))
            return True
        if is_completed(quest):
            player_won(app, bucket, day, "found completed")
            return True
        if quest_id in not_for_rivals(app):
            bucket["target"] = None
            write("settle: quest {} is reserved for the player by another mod; target dropped".format(quest_id))
            return True
        if in_party(app, rival_id):
            # 同行中は張り合えない。狙いは取り下げる。
            bucket["target"] = None
            write("settle: {} joined the party; target {} dropped".format(
                rival_name(app, bucket), quest_id))
            return True
        if not rivalry.is_due(target, day):
            return False
        if ui.current_quest_id(app) == quest_id:
            write("settle: player is on quest {}; {} waits".format(
                quest_id, rival_name(app, bucket)))
            return False
        level = level_of(app, rival_id)
        difficulty = _int(ui.quest_value(quest, "difficulty", None))
        chance = (rivalry.success_chance(level, difficulty, SUCCESS_BASE_PERCENT,
                                         SUCCESS_SLOPE_PERCENT)
                  if FAILURE_ENABLED else 1.0)
        roll = rng.random()
        score = rivalry.score_of(bucket)
        row = {"area": target.get("area"), "title": target.get("title"),
               "day": day, "told": False, "by": rival_name(app, bucket)}
        bucket["target"] = None
        if roll < chance:
            rivalry.taken_of(bucket)[quest_id] = row
            for other in rivalry.everyone(bucket):
                failure = other.get("failure")
                if isinstance(failure, dict) and str(failure.get("quest")) == quest_id:
                    # しくじった依頼を、休み明けの当人かほかのライバルが片付けた。しくじりの知らせと尻拭いの機会はもう無い。
                    other["failure"] = None
            score["rival"] += 1
            rivalry.push_history(bucket, row["title"], rivalry.RIVAL_WON, day, HISTORY_LIMIT)
            rivalry.push_topic(bucket, rivalry.TOPIC_TAKEN, row["title"], day, TOPIC_LIMIT)
            after = raise_level(app, rival_id)
            bucket["next_day"] = day + max(0, int(COOLDOWN_DAYS))
            write("settle: {} cleared quest {} {!r} (Lv{} vs difficulty {}, chance {:.2f}, "
                  "roll {:.2f}) -> Lv{}".format(rival_name(app, bucket), quest_id,
                                                 row["title"], level, difficulty, chance,
                                                 roll, after))
        else:
            row["quest"] = quest_id
            bucket["failure"] = row
            score["failed"] += 1
            rivalry.push_history(bucket, row["title"], rivalry.RIVAL_FAILED, day,
                                 HISTORY_LIMIT)
            bucket["away_until"] = row["until"] = day + max(0, int(INJURY_DAYS))
            # 休むのはしくじった当人だけ（`away_until`）。ほかのライバルは、普段の間を置けば狙える
            bucket["next_day"] = min(bucket["away_until"], day + max(0, int(COOLDOWN_DAYS)))
            write("settle: {} failed quest {} {!r} (Lv{} vs difficulty {}, chance {:.2f}, "
                  "roll {:.2f}); away until day {}".format(
                      rival_name(app, bucket), quest_id, row["title"], level, difficulty,
                      chance, roll, bucket["away_until"]))
        return True

    def player_won(app, bucket, day, why):
        """狙われた依頼をプレイヤーが先に片付けた。態度が和らいだら知らせる文を返す。"""
        target = bucket.get("target") or {}
        score = rivalry.score_of(bucket)
        score["player"] += 1
        rivalry.push_history(bucket, target.get("title"), rivalry.PLAYER_WON, day,
                             HISTORY_LIMIT)
        rivalry.push_topic(bucket, rivalry.TOPIC_LOST, target.get("title"), day, TOPIC_LIMIT)
        bucket["target"] = None
        bucket["next_day"] = day + max(0, int(COOLDOWN_DAYS)) if day is not None else None
        write("settle[{}]: player cleared quest {} {!r} before {}".format(
            why, target.get("quest"), target.get("title"), rival_name(app, bucket)))
        # 知らせた印（`stance_told`）は呼び側が付ける。日数送りや掲示板で「既に片付いていた」と
        # 分かった経路（`settle`）は文を出さないので、印を付けずに次の掲示板（`tell_board`）へ回す。
        return soften(app, bucket, rivalry.stance_from_wins(score["player"], WINS_PER_STANCE),
                      "player won")

    def cleaned_up(app, bucket, failure, day):
        """ライバルがしくじった依頼をプレイヤーが片付けた（尻拭い）。出す文の並びを返す。

        1つのしくじりにつき1度だけ（`cleaned` の印）。
        """
        failure["cleaned"] = True
        rivalry.push_history(bucket, failure.get("title"), rivalry.PLAYER_CLEANED, day,
                             HISTORY_LIMIT)
        rivalry.push_topic(bucket, rivalry.TOPIC_CLEANUP, failure.get("title"), day, TOPIC_LIMIT)
        name = rival_name(app, bucket)
        write("cleanup: player cleared quest {} {!r} that {} failed".format(
            failure.get("quest"), failure.get("title"), name))
        lines = [rivalry.format_text(localized(CLEANUP_ANNOUNCE, DEFAULT_CLEANUP_ANNOUNCE_TEXT),
                                     name=name, title=failure.get("title"))]
        if CLEANUP_SOFTENS:
            line = soften(app, bucket, rivalry.stance_of(bucket) + 1, "cleanup")
            if line:
                bucket["rival"]["stance_told"] = True
                lines.append(line)
        return lines

    def tick(app, why):
        """日が進んだ後の見回り。決着を付け、狙いが無ければ付ける。"""
        if app is None or getattr(app, "world", None) is None:
            return
        day = ui.game_day(app)
        if day is None:
            return
        with worlds.lock:
            key, bucket = ledger(app)
            changed = drop_gone(app, bucket)
            for npc_id in rivalry.ids(bucket):
                with rivalry.focused(bucket, npc_id):
                    changed = settle(app, bucket, day) or changed
                    changed = duel.prepare(app, key, bucket, day) or changed
            changed = aim_someone(app, bucket, day, why) or changed
            if changed:
                worlds.save(key)

    def aim_someone(app, bucket, day, why, home_too=True):
        """誰か1人に狙いを付けさせる。付けたら True。主人公の居る街のライバルが先で、その後は加えた順。

        `home_too` が偽なら、主人公の居る街の依頼だけを見る（掲示板を開いたとき）。
        """
        here = ui.area_id_of(ui.current_area(app))
        for npc_id in sorted(rivalry.ids(bucket), key=lambda npc_id: home_area(app, npc_id) != str(here or "")):
            with rivalry.focused(bucket, npc_id):
                for area_id in (here, home_area(app, npc_id)) if home_too else (here,):
                    if aim(app, bucket, day, area_id, why):
                        return True
        return False

    # ------------------------------------------------------------ 掲示板
    def hidden_here(app, area_id):
        """その土地で隠している未完了の依頼の id。"""
        if not area_id:
            return set()
        _key, bucket = ledger(app)
        quests = live_quests(app)
        reserved = not_for_rivals(app)
        found = set()
        for quest_id, row in rivalry.taken_of(bucket).items():
            quest = quests.get(str(quest_id))
            if quest is None or is_completed(quest):
                continue
            if str(quest_id) in reserved:
                continue        # ライバルが片付けない依頼は、台帳に残っていても隠さない
            if str(ui.quest_value(quest, "neighboring_settlement_id", "")) == str(area_id):
                found.add(str(quest_id))
        return found

    def board_buttons(buttons):
        """掲示板の依頼のボタン `[(位置, 依頼id)]`。無ければ空（掲示板ではない）。"""
        found = []
        for index, entry in enumerate(buttons):
            if ui.spec_cls_name(entry) != CHOICE_SPEC:
                continue
            args = ui.spec_args(entry) or []
            if len(args) >= 2 and args[0] == SETTLEMENT_QUEST:
                found.append((index, str(args[1])))
        return found

    def strip_suffix(text):
        """前に付けた添え字を剥がす。

        設定の文型の形に加え、既定の文型なら今の言語の訳の形も剥がす。
        一度使った訳の形は覚えておき、途中で言語を替えた後も剥がす。
        """
        names = tuple(sorted(bracketed, key=lambda name: (-len(name), name)))
        current = t(DEFAULT_TARGET_SUFFIX_TEXT) if TARGET_SUFFIX == DEFAULT_TARGET_SUFFIX_TEXT else TARGET_SUFFIX
        for template in (current, t(duels.SUFFIX)):
            if template not in suffix_templates:
                suffix_templates.append(template)
        for template in suffix_templates:
            if (template, names) not in suffix_patterns:
                suffix_patterns[template, names] = suffix_pattern(template, names)
            pattern = suffix_patterns[template, names]
            if pattern is not None:
                text = pattern.sub("", text)
        return text

    def fix_board(app, buttons):
        """隠した依頼のボタンを外し、狙われている依頼に添え字を付ける。"""
        rows = board_buttons(buttons)
        if not rows:
            return
        area_id = ui.area_id_of(ui.current_area(app))
        aimed, contested = {}, {}       # 依頼の id → 狙っている人の名前と日数・勝負で挑んでいる人の名前
        with worlds.lock:
            hidden = hidden_here(app, area_id)
            day = ui.game_day(app)
            bucket = ledger(app)[1]
            # 保存した画面のボタンには、外した人の名前も残る
            bracketed.update(name for name in (rival_name(app, row) for row in
                                               rivalry.everyone(bucket) + list(rivalry.former_of(bucket).values()))
                             if re.search("[（）()]", name))
            for row in rivalry.everyone(bucket):
                name, target, current = rival_name(app, row), row.get("target"), duel.current_quest(row)
                if isinstance(target, dict):
                    aimed[str(target.get("quest"))] = {"name": name, "days": rivalry.days_left(target, day)}
                if current:
                    contested[str(current.get("quest"))] = name
        removed = []
        for index, quest_id in reversed(rows):
            if quest_id in hidden:
                removed.append(quest_id)
                del buttons[index]
                continue
            entry = buttons[index]
            if not isinstance(entry, dict):
                continue
            text = entry.get("text") if isinstance(entry.get("text"), str) else ""
            base = strip_suffix(text)
            if quest_id in aimed:
                fields = aimed[quest_id]
                if TARGET_SUFFIX == DEFAULT_TARGET_SUFFIX_TEXT:
                    # 既定の文型は訳を引く。訳は題名との間の空白から始まるので、空白を落とす
                    # `format_text` を通さない（日本語の結果は同じ）。
                    suffix = t(DEFAULT_TARGET_SUFFIX_TEXT, **fields)
                else:
                    suffix = rivalry.format_text(TARGET_SUFFIX, **fields)
                base = base + suffix
            elif quest_id in contested:
                base = base + t(duels.SUFFIX, name=contested[quest_id])
            if base != text:
                entry["text"] = base
        if removed:
            write("board: hid quest(s) {} in area {}".format(sorted(removed, key=ui.id_sort_key),
                                                             area_id))

    def board_news(app, bucket, area_id):
        """掲示板の前で知らせる文（片付けた・しくじった・狙いを付けた・態度が変わった）。出した印を付ける。"""
        lines = []
        name = rival_name(app, bucket) if isinstance(bucket.get("rival"), dict) else ""
        for kind, _quest_id, row in rivalry.untold_in(bucket, area_id):
            template = (localized(TAKEN_ANNOUNCE, DEFAULT_TAKEN_ANNOUNCE_TEXT) if kind == "taken"
                        else localized(FAILED_ANNOUNCE, DEFAULT_FAILED_ANNOUNCE_TEXT))
            lines.append(rivalry.format_text(template, name=row.get("by") or name, title=row.get("title")))
            row["told"] = True
        target = bucket.get("target")
        if isinstance(target, dict) and not target.get("told") and str(target.get("area")) == str(area_id):
            lines.append(rivalry.format_text(localized(TARGET_ANNOUNCE, DEFAULT_TARGET_ANNOUNCE_TEXT),
                                             name=name, title=target.get("title")))
            target["told"] = True
        lines.append(stance_line(app, bucket))
        return [line for line in lines if line]

    def tell_board(app):
        """掲示板を開いた土地の、まだ知らせていない出来事を本文に出す。

        登場の語りがまだ出ていなければ先に出す（出し損ねた分の受け皿）。
        態度の変化も、会話の好感度で和らいだ分はここで知らせる。
        """
        tell_intro(app)
        area_id = ui.area_id_of(ui.current_area(app))
        if not area_id:
            return
        lines = []
        with worlds.lock:
            key, bucket = ledger(app)
            for npc_id in rivalry.ids(bucket) or [None]:        # 居なくなった人の片付けた依頼も知らせる
                with rivalry.focused(bucket, npc_id):
                    lines.extend(board_news(app, bucket, area_id))
            if lines:
                worlds.save(key)
        for line in lines:
            screen.say(app, line)

    # ------------------------------------------------------------ 会話の文
    def rival_note(app, bucket, day):
        """ライバル本人に渡す文。理由・態度・勝敗・最近の取り合い・今の狙い。"""
        rival = bucket["rival"]
        player = prompt_player_name(app)
        score = rivalry.score_of(bucket)
        # 英語表示では英語の文（設定が既定のままのとき。`prompt_setting`）を空白でつなぐ
        # 理由は控えの全文を、プロンプトの言語の上限で切って入れる（`REASON_CHARS_BY_LANGUAGE`）。
        reason = frames.short(rival.get("reason"), t.pick(REASON_CHARS_BY_LANGUAGE, _lang=llm.prompt_language()))
        parts = [rivalry.format_text(prompt_setting("RIVAL_NOTE"), player=player,
                                     reason=reason or rivalry.format_text(
                                         prompt_setting("REASON_FALLBACK"), known=known_text(app)),
                                     rival_wins=score["rival"], player_wins=score["player"]),
                 rivalry.format_text(prompt_setting(STANCE_NOTE_NAMES[rivalry.stance_of(bucket)]), player=player)]
        lang = llm.prompt_language()
        items = [rivalry.format_text(t(HISTORY_WORDS.get(row.get("outcome"), ""), _lang=lang),
                                     title=row.get("title"), player=player)
                 for row in rivalry.history_of(bucket)]
        items = [item for item in items if item]
        if items:
            parts.append(rivalry.format_text(t(HISTORY_NOTE, _lang=lang),
                                             items=t.pick(ITEM_JOINERS, _lang=lang).join(items)))
        target = bucket.get("target")
        failure = rivalry.resting_failure(bucket, day)
        if isinstance(target, dict):
            parts.append(rivalry.format_text(prompt_setting("RIVAL_AIM_NOTE"), title=target.get("title"),
                                             days=rivalry.days_left(target, day)))
        elif failure is not None:
            parts.append(rivalry.format_text(
                prompt_setting("RIVAL_AWAY_NOTE"), title=failure.get("title"),
                days=max(0, int(bucket["away_until"]) - int(day))))
        parts.append(duel.note(app, bucket, lang))
        return t.pick(NOTE_JOINERS, _lang=lang, _empty=True).join(part for part in parts if part) or None

    def notes(info):
        """会話相手の素性に足す文。ライバル本人には `rival_note`、ほかの人には噂。

        ライバル本人と話すたびに好感度を見て、態度の段を上げる（下げない）。
        知らせる文は次に掲示板を開いたときに出す（会話の最中には割り込まない）。
        """
        app = info.get("app") or ui.find_app()
        if app is None:
            return None
        day = ui.game_day(app)
        with worlds.lock:
            key, bucket = ledger(app)
            partner = str(info.get("npc_id"))
            if partner in rivalry.ids(bucket):
                with rivalry.focused(bucket, partner):
                    floor = rivalry.stance_from_affinity(npcs.affinity_of(app, partner), AFFINITY_PER_STANCE)
                    if soften(app, bucket, floor, "affinity"):
                        worlds.save(key)
                    return rival_note(app, bucket, day)
            # 噂はライバルが居なくても出す（居なくなった前のライバルが片付けた依頼の噂も残る）。
            # 仲間にしているライバルの分だけ外す。
            rows = rivalry.everyone(bucket)
            free = [row for row in rows if not in_party(app, rivalry.id_of(row))]
            former = rivalry.former_of(bucket)
            away = [row for npc_id, row in former.items() if npc_id == partner or in_party(app, npc_id)]
            # 話し相手の噂も外す（ライバルから外した人に、当人のことを他人の噂として渡さない）
            joined = {rival_name(app, row) for row in [row for row in rows if row not in free] + away}
            name = rival_name(app, rows[0]) if rows else ""
            area_id = ui.area_id_of(ui.current_area(app))
            rumors = [row for row in rivalry.rumors_in(bucket, area_id, day, RUMOR_DAYS)
                      if (row[1].get("by") or name) not in joined][:RUMOR_LIMIT]
            lines = [duel.rumor(app, free + [row for row in former.values() if row not in away], area_id, day)]
            lines += [rivalry.format_text(prompt_setting("RUMOR_NOTE"), name=row.get("by") or name,
                                          title=row.get("title"), days=ago) for _quest_id, row, ago in rumors]
        return "\n".join(line for line in lines if line) or None

    modnpc.install(ctx, write=write)
    modnpc.register(OWNER, modnpc.ANY, notes=notes, write=write)

    # ------------------------------------------------------------ 会話で上がる好感度の上限
    def rival_talk_ceiling(app, npc_id):
        """ライバルなら会話で上げられる上限を返す。会話で好感度を動かす MOD が聞きに来る。

        態度は好感度でも和らぐので、会話だけで上がりきると張り合いの機会を飛ばしてしまう。
        既定の 30 は態度1段（一目置く）ぶんで、その先は張り合いと同行で進める。
        """
        with worlds.lock:
            found = str(npc_id) in rivalry.ids(ledger(app)[1])
        return TALK_AFFINITY_CEILING if found else None

    talk_affinity.limit(OWNER, ctx, rival_talk_ceiling)

    # ------------------------------------------------------------ 狙い・片付けた依頼を窓口へ
    def quest_claim_rows(app):
        """窓口 `quest_claims` に置く行（狙っている依頼と、片付けた依頼）。

        錠を待たない（読む側は自分の錠を持ったまま聞きに来る。窓口の決まり）。待たずに取れたとき
        （ほかのスレッドが控えを書いていない・このスレッドが持っている）だけ控えを読み、写しを残す。
        取れなければ前の写しで答える（別のスレッドと錠を逆の順に取り合って固まらないように）。
        """
        key = loader_state.playthrough_key(app)
        claims_copy = store.setdefault("claims", {})
        if not worlds.lock.acquire(blocking=False):
            return [dict(row) for row in claims_copy.get(key) or []]
        try:
            rows = claim_rows_of(app, worlds.load(key))
        finally:
            worlds.lock.release()
        claims_copy[key] = [dict(row) for row in rows]
        return rows

    def claim_rows_of(app, bucket):
        rows, people = [], rivalry.everyone(bucket)
        for person in people:
            name = rival_name(app, person)
            contested, target = duel.current_quest(person), person.get("target")
            if contested and name:
                rows.append({"quest": contested.get("quest"), "area": contested.get("area"),
                             "title": contested.get("title"), "by": name, "state": quest_claims.AIMING,
                             "day": person["contest"].get("start_day")})
            if isinstance(target, dict) and name:
                rows.append({"quest": target.get("quest"), "area": target.get("area"),
                             "title": target.get("title"), "by": name,
                             "state": quest_claims.AIMING, "day": target.get("set_day")})
        name = rival_name(app, people[0]) if people else ""
        for quest_id, row in list(rivalry.taken_of(bucket).items()):
            if isinstance(row, dict):
                rows.append({"quest": quest_id, "area": row.get("area"), "title": row.get("title"),
                             "by": row.get("by") or name, "state": quest_claims.DONE,
                             "day": row.get("day")})
        return rows

    quest_claims.declare(OWNER, ctx, quest_claim_rows)

    # ------------------------------------------------------------ 勝負
    def stance_note(app, bucket, lang=None):
        """態度の段の文（プロンプト用）。"""
        return rivalry.format_text(prompt_setting(STANCE_NOTE_NAMES[rivalry.stance_of(bucket)], lang),
                                   player=prompt_player_name(app, lang))

    duel = duels.build(ctx, types.SimpleNamespace(
        owner=OWNER, write=write, worlds=worlds, ledger=ledger, screen=screen, rng=rng, store=store,
        setting=lambda name: globals()[name], enqueue=lambda job: worker.enqueue(job), live_quests=live_quests,
        quest_title=quest_title, open_quests=open_quests, level_of=level_of, player_level=player_level,
        rival_name=rival_name, shown_player_name=shown_player_name, prompt_player_name=prompt_player_name,
        left_behind=left_behind, in_party=in_party, home_area=home_area, rival_alive=rival_alive, raise_level=raise_level, raw_of=raw_of,
        soften=soften, busy_reason=busy_reason, stance_note=stance_note, joiners=NOTE_JOINERS,
        topic_limit=TOPIC_LIMIT, choosable=choosable, nearest=nearest, ask_intro=ask_intro,
        locked=lambda app: reckoning["holds"](app)))

    # ------------------------------------------------------------ 罪を重ねた主人公を止めに来る
    absences.install(ctx, write)
    reckoning = reckonings.build(ctx, types.SimpleNamespace(
        owner=OWNER, write=write, worlds=worlds, ledger=ledger, screen=screen,
        setting=lambda name: globals()[name], rival_name=rival_name, drop_gone=drop_gone, in_party=in_party))

    # ------------------------------------------------------------ ギルドでの声かけ
    # 話の種ごとの設定の名前（文は第一声を組むときに `prompt_setting` で引く。英語表示では英語の文）
    topic_texts = {rivalry.TOPIC_INTRO: "APPROACH_INTRO", rivalry.TOPIC_CALLED: "APPROACH_CALLED",
                   rivalry.TOPIC_TAKEN: "APPROACH_TAKEN",
                   rivalry.TOPIC_LOST: "APPROACH_LOST", rivalry.TOPIC_CLEANUP: "APPROACH_CLEANUP",
                   rivalry.TOPIC_BEATEN: "APPROACH_BEATEN", rivalry.TOPIC_TRIUMPH: "APPROACH_TRIUMPH",
                   duels.TOPIC: "APPROACH_CONTEST"}

    def topic_of(app, bucket):
        """次に使う話の種。溜めた種が先で、無ければ持ちかける前の勝負。"""
        return rivalry.next_topic(bucket) or duel.pending_topic(bucket, ui.game_day(app))

    def speaker_at(app, bucket, area_id):
        """その街に居て話の種があるライバル `(id, 種)`。初対面の人が先で、その後は加えた順。居なければ None。"""
        found = []
        for npc_id in rivalry.ids(bucket):
            with rivalry.focused(bucket, npc_id):
                topic = topic_of(app, bucket)
                if topic is None or in_party(app, npc_id) or absences.is_away(app, npc_id):
                    continue
                if not bucket["rival"].get("intro"):
                    # 登場の語りが書き上がるまで声をかけない（声かけの後に語りが出ると順番が逆になる）。
                    # LLM が返らなくても文型の語りが入るので、待ち続けることはない。
                    write("approach: waiting for the entrance narration")
                    continue
                if area_id == home_area(app, npc_id):
                    found.append((npc_id, topic))
        found.sort(key=lambda row: row[1].get("kind") not in rivalry.FIRST_TOPICS)
        return found[0] if found else None

    def facility_name(app, facility):
        name = ui.facility_name(app, facility) if facility is not None else ""
        return name or t(PROMPT_GUILD_FALLBACK, _ctx="prompt", _lang=llm.prompt_language())

    def gone(app, facility):
        """声をかける前提が崩れたか。崩れたら理由（申し出も下げる）、無事なら None。"""
        reason = None
        if getattr(getattr(app, "player", None), "location", None) is not facility:
            reason = "player left"
        elif busy_reason(app):
            reason = "busy ({})".format(busy_reason(app))
        elif not modfacility.is_top_screen(getattr(app, "buttons", None)):
            reason = "not the facility's first screen"
        if reason:
            arrivals.withdraw(app, OWNER)
        return reason

    def decide_approach(app):
        """ギルドに着いた。話の種があればライバルが声をかける段取りをする。"""
        facility = getattr(getattr(app, "player", None), "location", None)
        if facility is None or ui.facility_type_of(facility) != GUILD_TYPE:
            return
        with worlds.lock:
            key, bucket = ledger(app)
            changed = drop_gone(app, bucket)
            for npc_id in rivalry.ids(bucket):
                with rivalry.focused(bucket, npc_id):
                    changed = duel.prepare(app, key, bucket, ui.game_day(app)) or changed
            if changed:
                worlds.save(key)
            found = speaker_at(app, bucket, ui.area_id_of(ui.current_area(app)))
            if found is None:
                return
            rival_id, topic = found
            name = rival_name(app, rivalry.person(bucket, rival_id))
        if busy_reason(app) or not modfacility.is_top_screen(getattr(app, "buttons", None)):
            write("approach: {} has {} to say but the player is busy".format(name, topic.get("kind")))
            return
        roll = rng.random()
        if roll >= APPROACH_CHANCE_PERCENT / 100.0:
            write("approach: {} keeps quiet this time (roll {:.2f})".format(name, roll))
            return
        arrivals.offer(app, OWNER, APPROACH_PRIORITY)
        write("approach: {} will speak about {} at {}".format(
            name, topic.get("kind"), facility_name(app, facility)))
        # 待ちきれなくても `start_approach` まで進め、そこで忙しければ申し出を下げる
        # （下げないと、譲った `300_` もこの到着で話さないまま終わる）。
        screen.when_idle(app, lambda: start_approach(app, facility, rival_id),
                         cancel_if=lambda: gone(app, facility), proceed_on_timeout=True,
                         tag="rival adventurer approach")

    def start_approach(app, facility, rival_id):
        """手が空いた。ほかの MOD に譲る必要が無ければ、ライバルとの会話を起こす。"""
        if gone(app, facility):
            return
        top = arrivals.winner(app)
        if top not in (None, OWNER):
            write("approach: yielded to {}".format(top))
            return
        manager_cls = ui.cls_of("ConversationStartManager")
        if manager_cls is None:
            write("approach: ConversationStartManager not found")
            arrivals.withdraw(app, OWNER)       # 始めない申し出は下げる（残すと 300 が譲って誰も話しかけない）
            return
        with worlds.lock:
            key, bucket = ledger(app)
            row = rivalry.person(bucket, rival_id)
            with rivalry.focused(bucket, rival_id) as here:
                topic = topic_of(app, bucket) if here else None
            if topic is None:
                arrivals.withdraw(app, OWNER)
                return
            name = rival_name(app, row)
            contest_fields = {lang: duel.topic_fields(row, lang) for lang in {"ja", "en", llm.prompt_language()}}
        tell_intro(app)                 # 登場の語りがまだなら、声をかける前に出す
        setting = topic_texts.get(topic.get("kind"))
        mark = {"seed": topic, "key": key, "rival": rival_id}
        place = facility_name(app, facility)

        def line(call):
            """第一声のプロンプトの最後の1件に入れる文（差し替えの時に組む）。ほかの言語のプロンプトには lang/ の表の文。

            言語は窓口が渡すリクエストの言語（`call.lang`。包んだ第一声の関数のモジュールの言語）。
            前の版のローダには無いので今のプロンプトの言語。話題の文も同じ言語で組む。
            """
            lang = getattr(call, "lang", None)
            text = rivalry.format_text(prompt_setting(setting, lang) if setting else "",
                                       player=prompt_player_name(app, lang), title=topic.get("title"),
                                       **(contest_fields.get(lang or llm.prompt_language()) or contest_fields["en"]))
            player = prompt_player_name(call.app, lang) if call.app is not None \
                else t(PROMPT_TRAVELER_FALLBACK, _ctx="prompt", _lang=lang or llm.prompt_language())
            return t(APPROACH_LINE, _lang=lang or llm.prompt_language()).format(
                facility=place, player=player, topic=text)

        # 第一声の読み替えはローダの窓口 `arrivals.opening` に予約する（相手の id を確かめるのも窓口）。
        # 種は第一声を読み替えられたとき（`done`）に下げる。`process_choice` は詳細生成（GAME.md §2.23）を
        # 別スレッドへ回して先に戻るので、戻った時点で下げると、予約が期限切れで捨てられたときに種だけが消える。
        arrivals.opening(app, OWNER, rival_id, line, ttl=APPROACH_TTL,
                         done=lambda call: spend_topic(app, mark), write=write)
        try:
            app.process_choice(manager_cls(app, rival_id), name)
        except Exception:
            arrivals.cancel_opening(OWNER)
            arrivals.withdraw(app, OWNER)
            ctx.log_exc("rival adventurer: cannot start the approach")
            return
        write("approach: {} will speak to the player about {}".format(name, topic.get("kind")))

    def spend_topic(app, mark):
        """第一声を読み替えて会話を始められた。使った種を下げる（始められなければ次の到着でまた使う）。"""
        try:
            with worlds.lock:
                row = rivalry.person(worlds.load(mark["key"]), mark["rival"])
                if row is None:
                    return
                if mark["seed"].get("kind") == duels.TOPIC:
                    duel.told(app, row)
                rivalry.drop_topic_like(row, mark["seed"])
                worlds.save(mark["key"])
        except Exception:
            ctx.log_exc("rival adventurer: cannot drop the spent topic")

    arrivals.install(ctx, write)
    # 第一声の包み（`conversation_starter`）はローダが1枚だけ立てる（本番は全 MOD の後に一番外側）。
    arrivals.install_opening(ctx, write)

    # ------------------------------------------------------------ ロードの突き合わせ
    def reconcile(app):
        day = ui.game_day(app)
        with worlds.lock:
            key, bucket = ledger(app)
            # 勝負が先。`rivalry.rewind` は後から加えた人を控えごと消すので、その人の勝負が決めた間を取り消せなくなる
            if contests.rewind_all(bucket, day) | rivalry.rewind(bucket, day):
                write("reconcile: forgot what happened after day {} (older save)".format(day))
                worlds.hold(key)        # 見ただけで元のセーブに戻せるように、書くのは次のゲームの保存のとき
                worlds.save(key)
            if bucket.get("redraw"):
                # 設定画面で選び直した。抽選を飛ばしてすぐ別の人を選ぶ（選び直した人は選ばない）。
                bucket["redraw"] = False
                if not isinstance(bucket.get("rival"), dict) and draw_rival(app, bucket, day, forced=True):
                    write("reconcile: chose a new rival after the settings screen asked for it")
                elif not isinstance(bucket.get("rival"), dict):
                    write("reconcile: asked to choose a new rival, but no adventurer is left to choose")
                worlds.save(key)
            for npc_id in rivalry.ids(bucket):
                with rivalry.focused(bucket, npc_id):
                    if not bucket["rival"].get("intro"):
                        # 語りを書き終える前に閉じた（選び直した直後もここで頼む）。もう一度頼む。
                        ask_intro(app, key, npc_id)
                    elif duel.prepare(app, key, bucket, day):
                        worlds.save(key)

    # ================================================================ フック
    def after_days(call):
        """日が進んだ後に見回る（ローダの日数の関所 `durations.on_days`）。日数の進め方には触らない。"""
        try:
            tick(call.app, "days")
            duel.days_passed(call.app, call.moved)
            reckoning["days"](call.app)
        except Exception:
            ctx.log_exc("rival adventurer: tick after elapse_days failed")

    durations.on_days(OWNER, ctx, after=after_days, write=write)

    @ctx.wrap("__main__:DisplayQuestChoice.__init__", required=False, safe=True)
    def board(orig, self, app, *args, **kwargs):
        """掲示板を開いた。ライバルが狙いを持っていなければ、この土地で付けさせる。"""
        try:
            day = ui.game_day(app)
            with worlds.lock:
                key, bucket = ledger(app)
                changed = drop_gone(app, bucket)
                if day is not None:
                    for npc_id in rivalry.ids(bucket):
                        with rivalry.focused(bucket, npc_id):
                            changed = settle(app, bucket, day) or changed
                    changed = aim_someone(app, bucket, day, "board", home_too=False) or changed
                if changed:
                    worlds.save(key)
        except Exception:
            ctx.log_exc("rival adventurer: cannot aim at the board")
        result = orig(self, app, *args, **kwargs)
        try:
            screen.when_idle(app, lambda: tell_board(app), proceed_on_timeout=True,
                             tag="rival adventurer board")
        except Exception:
            ctx.log_exc("rival adventurer: cannot tell the board news")
        return result

    @ctx.wrap("__main__:DisplayQuestChoice.get_active_quest_count",
              required=False, safe=True)
    def active_quest_count(orig, self, *args, **kwargs):
        """隠した依頼を未完了の数から引く（引かないと『クエストを探す』が出ない）。"""
        result = orig(self, *args, **kwargs)
        if _int(result) is None:
            return result
        app = getattr(self, "app", None) or ui.find_app()
        hidden = hidden_here(app, ui.area_id_of(ui.current_area(app)))
        if not hidden:
            return result
        fixed = max(0, result - len(hidden))
        write("board: active quests {} -> {} (hidden {})".format(result, fixed, len(hidden)))
        return fixed

    def score_quest(app, bucket, quest_id, day):
        """主人公の片付けた依頼を、そのライバルの狙い・しくじりと突き合わせる。出す行。関わりが無ければ None。"""
        target, failure = bucket.get("target"), bucket.get("failure")
        if quest_id is None:
            return None
        if isinstance(target, dict) and str(target.get("quest")) == quest_id:
            lines = [rivalry.format_text(localized(WIN_ANNOUNCE, DEFAULT_WIN_ANNOUNCE_TEXT),
                                         name=rival_name(app, bucket))]
            line = player_won(app, bucket, day, "quest end")
            if line:
                lines.append(line)
                bucket["rival"]["stance_told"] = True
            return lines
        if isinstance(failure, dict) and str(failure.get("quest")) == quest_id and not failure.get("cleaned"):
            return cleaned_up(app, bucket, failure, day)
        return None

    def quest_end(call):
        """依頼を片付けた（ローダの窓口 `quest_ends` の後の処理）。ライバルの狙っていた依頼ならプレイヤーの勝ち。
        ライバルがまだ居なければ抽選する。

        どの依頼が終わるのかは窓口が `orig` の前に読んである（終わった後は片付いている）。
        ストーリークエストは、id が掲示板の依頼と重なるので、狙い・しくじり・勝負のどれとも突き合わせない
        （ライバルを抽選するきっかけにはなる）。
        掲示板に出さない依頼（`call.memo`）は、勝負の1件に数えない。
        """
        app, quest_id = call.app, call.quest_id
        try:
            if app is None or call.error is not None:
                return
            lines, news, prize = [], [], None
            story = is_story(app, call.quest)
            title = quest_title(call.quest, "") or quest_title(live_quests(app).get(quest_id), "")
            if story:
                write("quest end: {!r} is a story quest; not matched against the rival".format(title))
                quest_id = None
            with worlds.lock:
                key, bucket = ledger(app)
                day = ui.game_day(app)
                changed = drop_gone(app, bucket)
                people = rivalry.ids(bucket)
                for npc_id in people:
                    with rivalry.focused(bucket, npc_id):
                        found = score_quest(app, bucket, quest_id, day)
                        lines.extend(found or [])
                        changed = changed or found is not None
                        if story or (call.memo and contests.of(bucket) is not None):
                            continue
                        if contests.of(bucket) is not None:
                            told, won = duel.quest_cleared(app, key, bucket, quest_id, title, day)
                            news, prize, changed = news + told, prize or won, True
                        else:
                            changed = duel.prepare(app, key, bucket, day) or changed
                if not people and day is not None and draw_rival(app, bucket, day):
                    changed = True
                    ask_intro(app, key, bucket["rival"]["id"])
                if changed:
                    worlds.save(key)
            lines = [line for line in lines if line]
            if lines:
                screen.when_idle(app, lambda: [screen.say(app, line) for line in lines],
                                 proceed_on_timeout=True, tag="rival adventurer win")
            if prize is not None:
                news = news + duel.hand_over(app, key, prize)
            duel.tell(app, news)
            duel.refresh(app)
        except Exception:
            ctx.log_exc("rival adventurer: cannot score the quest end")
        finally:
            duel.quest_ended(app)
            duel.save_moved(app)

    def before_quest_end(call):
        """依頼が終わる前。掲示板に出さない依頼なら True（終わった後では、出さない側の MOD が記録を片付けていることがある）。"""
        duel.quest_ending()
        return call.app is not None and call.quest_id is not None \
            and str(call.quest_id) in quest_board.kept_off(call.app)

    # 依頼の終わりはローダの窓口が1枚だけ包む（TECH.md §3.3.21）。ゲームの処理が例外で終わっても `quest_ended` を呼ぶ。
    quest_ends.on(OWNER, ctx, before=before_quest_end, after=quest_end, always=True, write=write)
    # 放棄した帰りの日数も、終えたときと同じく数えない
    quest_ends.on_retire(OWNER, ctx, before=lambda call: duel.quest_ending(),
                         after=lambda call: duel.quest_ended(call.app), always=True, write=write)

    def after_move(call):
        """施設に着いた後（ローダの窓口 `arrivals`）。止めに来るなら対決を、ギルドなら声かけを段取りする。"""
        try:
            if reckoning["arrived"](call.app):
                return
        except Exception:
            ctx.log_exc("rival adventurer: cannot arrange the showdown")
        try:
            decide_approach(call.app)
        except Exception:
            ctx.log_exc("rival adventurer: cannot arrange the approach")

    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), after=after_move, write=write)

    def on_load(call):
        worlds.forget()
        duel.close()
        write("{}: reconcile armed".format(call.label))

    loads.on(OWNER, ctx, LOAD_KINDS, after=on_load, write=write)

    def refresh_choice_buttons(self, _buttons):
        """掲示板の手当て（ロードの後の突き合わせは下の `settled`）。"""
        try:
            buttons = getattr(self, "buttons", None)
            if isinstance(buttons, list):
                fix_board(self, buttons)
        except Exception:
            ctx.log_exc("rival adventurer: cannot fix the quest board")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    choices.provide(ctx, screen, refresh=refresh_choice_buttons, offer=duel.offer_buttons, screens=duel.screens,
                    owner=OWNER)
    # 絵のパスは apply() の間に組む（`ctx.mod_dir` はフックの中では読めない）
    icon_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    duel.install(tuple(os.path.join(icon_dir, name) for name in duels.ICON_FILES))

    def settled(call):
        """ロードの後、人物が揃った最初の組み直しで1回だけ台帳を突き合わせる（ローダの窓口 `loads.on_settled`）。"""
        reconcile(call.app)

    # `choices.provide` の後で預けるので、掲示板の手当て（上の `refresh`）より先に突き合わせる（窓口の説明）。
    loads.on_settled(OWNER, ctx, settled, kinds=LOAD_KINDS, write=write)

    ctx.log("rival adventurer: installed (rival after {} clears at {}%, intro {}, "
            "failure {}, success {}%+{}%/Lv, due {}..{} days, state {})".format(
                RIVAL_AFTER_QUESTS, RIVAL_CHANCE_PERCENT,
                "llm" if INTRO_USE_LLM else "template",
                "on" if FAILURE_ENABLED else "off", SUCCESS_BASE_PERCENT,
                SUCCESS_SLOPE_PERCENT, DUE_DAYS_MIN, DUE_DAYS_MAX, worlds.dir_path()))
