# -*- coding: utf-8 -*-
"""パーティーメンバー全員と雑談する。

「会話する」の相手一覧に「パーティーメンバーと話す」を足す。押すと仲間から1人（アンカー）を
ランダムに選び、ゲーム自身の `ConversationStartManager` で普通の会話に入る
（GAME.md §2.5。立ち絵・履歴・関係値・終了処理はすべて本体のもの）。
その場に NPC が居なくて本体の「会話する」が無い根のメニューには自前の「会話する」を足し、
押すと「パーティーメンバーと話す」と「やめる」だけの一覧を開く。

その会話の間だけ `llm_manager:conversation_facilitator` / `_after_retrieval` を横取りし、
参加者全員ぶんの人物情報（ゲームの設定に `311_` / `403_` の state を読むだけで添える）を載せた
MOD 専用プロンプトで LLM を1回だけ呼ぶ。返答のうちアンカーの台詞は本体の通常返答として返し、
残りの仲間の台詞は `ConversationPhaseManager.conversation_continued` が返った直後に順に表示する。

    プレイヤーの入力
      └─ ConversationPhaseManager.execute（ワーカースレッド）
           └─ conversation_facilitator ── 横取り ── party_round()
                └─ アンカーの台詞 → 本体が表示
           └─ conversation_continued 復帰 ── flush_extras()
                └─ 仲間ごとに add_text → wait_for_add_text

会話の境界は本体の「話し合いを終了する」（`ConversationEndManager`）。
1ラウンド（プレイヤーの1発言）につき各 NPC は最大1回しか反応しない。

設計の決まり（理由は DOC.md と VERIFICATION_LOG.md §2.78）:

- 仲間の台詞は本体の `current_conversation_history` へ積まない。積むと `311_` の抽出が
  アンカーの発言として読む（本体の `conversation_history_to_text` は assistant を相手の名で描く）。
  この MOD の側で「本体履歴の何件目の後か」を添えて控え、自分のプロンプトにだけ合流させる。
- UI は Clock（メインスレッド）からしか触らない（GAME.md §2.1）。`add_text` だけは本体が
  Clock に載せるのでワーカースレッドから呼べる。
- 立ち絵は既定で参加者全員を横に並べる（`SIDE_BY_SIDE`）。本体の相手枠（`hud.character_image`）は
  アンカーのまま位置だけずらし、他の仲間ぶんは同じクラスの枠を作って相手枠と同じ親の
  相手枠のすぐ手前に挿す（`116_` と同じく型は名指ししない。HUD 直下には足さない。
  VERIFICATION_LOG.md §2.33）。枠の寸法と切り抜きは、相手枠を動かす前に canvas の Rectangle から
  1度だけ写す（canvas はウィジェットに追従して動くため）。会話が終わる・タイトルへ戻る・
  戦闘に入るときに枠を外して相手枠の位置を戻す。片付けは終了ボタンの直後に予約する
  （`finish_conversation` の中で要約の LLM が回り、その後では仲間の絵だけ残る）。
- 選択肢を出す画面は、ローダの窓口 `choices` の一覧の種類（`view.listing`。`DisplayTalkChoice.execute` の印 ＋
  別の画面の spec が見えたら下ろす）と「やめる」の形で見分ける。相手が 0 人の一覧にも出す。
  根のメニューの目印は出口（`MovePhaseManager`。`309_` と同じ）。`in_shopping` は店を出ても
  真のまま残るので見ない（`300_` の註）。
- パーティー会話の間は `348_`（ここで別れる）と `402_`（アイテムの受け渡し）の選択肢を落とす。
  どちらも「相手が仲間なら」で差してくるが、全員と話している場面では相手が1人に定まらない。
  選択肢はローダの窓口 `choices` の宣言型の口に預ける（TECH.md §3.3.14）。パーティー会話の画面は `claim` で、
  ゲームのボタンの写しと「会話を終了する」の写し（文言だけ「話し合いを終了する」）だけを出すので、
  ほかの MOD のボタンは窓口が出さない。ゲームのボタンの文言は書き換えないので、セーブには「会話を終了する」が残る。
- 表情を見せる MOD（`347_`）がローダの窓口 `expressions` に宣言していれば、LLM に返させる各要素に
  表情（`expression`）を足し、RULES に説明を1行足す。喋った仲間の枠をその表情の差分に替え、
  喋らなかった仲間はふだんの顔に戻す。差分の無い人物・印の合わない差分はゲームの立ち絵のまま（窓口の `image`）。
- 英語表示（TECH.md §5.3）では、英語の facilitator も `llm.wrap_prompt` で横取りする。
  プロンプト（RULES）は日本語のまま、出力の言語の指示だけを足す（`llm.add_language_rule`）。
  RULES の中の行動描写の例だけは英語の文にした（`RULE_EXAMPLE_TEXTS`。例に引かれて（）の中が日本語で返ったため）。
  アンカーが黙っていたときの行動描写は英語の文（`SILENT_ANCHOR`）。どちらも lang/ の表から引く（TECH.md §5.17）。
  ゲームが相手枠を出し直したときに備え、並べ直すたびに控えた表情を当て直す。

もとは MoririnJP 氏の `404_party_talk` v6（提供元の README.txt は work フォルダ）。
"""
import os
import random
import sys
import typing

from instantale_modloader import choices, expressions, frames, i18n, llm, loads, talks, ui
from instantale_modloader.state import WorldStore, world_key

#: 選択肢の文言の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
# 相手一覧に足す選択肢
START_LABEL = "パーティーメンバーと話す"

# パーティー会話の間だけ「会話を終了する」をこう描く
END_LABEL = "話し合いを終了する"
#: ゲーム自身の「会話を終了する」の文言（パーティー会話でないときに戻す先）。画面にはゲームの表の訳で戻す（`i18n.game`）。
GAME_END_LABEL = "会話を終了する"

# 名簿の先頭から数えて何人まで載せるか
MAX_PARTICIPANTS = 6

# プロンプトに載せる直近のラウンド数（プレイヤーの発言で数える）
HISTORY_TURNS = 12

# 参加者全員の立ち絵を横に並べるか。切ると喋った人物へ切り替える
SIDE_BY_SIDE = True

# 立ち絵を並べる範囲の左端（画面幅に対する比。いちばん左の仲間の中心）
PORTRAIT_LEFT = 0.32

# 同じく右端。両端を空けるのは、左の選択肢の列（〜0.2）と右の仲間欄（0.78〜）に
# 人物（幅およそ 0.2）が掛からないため。2人なら 0.32 / 0.68、3人なら 0.32 / 0.5 / 0.68
PORTRAIT_RIGHT = 0.68

# ---- 設定にしない定数 ----------------------------------------------------
#: 訳を引く原文（`START_LABEL` / `END_LABEL` の既定と同じ文字列）。設定の値がこの形のときだけ引く。
DEFAULT_START_LABEL_TEXT = i18n.mark("パーティーメンバーと話す")
DEFAULT_END_LABEL_TEXT = i18n.mark("話し合いを終了する")
# 仲間がこの人数未満なら選択肢を出さない（1人なら普通の会話で足りる）。
MIN_MEMBERS = 2
# 選択肢の dict に付ける印のキー。値は START_MARK / TALK_MARK。
MARK_KEY = "mod_party_talk_action"
# 「パーティーメンバーと話す」の印。
START_MARK = "start"
# NPC 不在で本体の「会話する」が無いときに足す、自前の「会話する」の印。
TALK_MARK = "talk"
# 自前の「会話する」の文言（本体と同じ）。画面にはゲームの表の訳で出す（`i18n.game`）。
TALK_LABEL = "会話する"
# 自前の一覧の戻る選択肢（本体と同じ文言）。画面にはゲームの表の訳で出す（`i18n.game`）。
BACK_LABEL = "やめる"
# この MOD（と旧版）が作った選択肢の文言。前の版がセーブに焼いた残骸を窓口が文言で見分けて外す（`labels`）。
OUR_LABELS = (START_LABEL, "＜パーティーメンバーと話す＞", TALK_LABEL)
# 自前の「会話する」から開く一覧の画面の名前（窓口 `choices` の MOD だけの画面）。
TALK_LIST_SCREEN = "talk list"
# パーティー会話の画面を自分のボタンだけにする強さ（窓口の `claim`。336 の 40・339 の刺客の 50 より下）。
CLAIM_PRIORITY = 30
# 自前の立ち絵の枠に付ける印と、本体の相手枠に控える元の位置（ui.added_by_a_mod の接頭辞）。
PORTRAIT_ATTR = ui.MOD_WIDGET_PREFIX + "party_talk_portrait"
ORIGIN_ATTR = ui.MOD_WIDGET_PREFIX + "party_talk_origin"
# 相手枠から写す属性。位置（pos_hint）と絵（source）はこちらで決める。寸法は fit_frame が決める。
PORTRAIT_COPY_ATTRS = ("size_hint", "size_hint_x", "size_hint_y",
                       "allow_stretch", "keep_ratio", "fit_mode", "color")
# 施設・街路の根のメニューの目印。出口（`MovePhaseManager`）は必ず並ぶ（`309_` と同じ）。
ROOT_MENU_SPEC = "MovePhaseManager"
# 選択肢を足さない状態。表はローダが持つ（`in_shopping` は入っていない。
# 店を出た後も真のまま残り、入れると店に寄った後ずっと出なくなる。`ui.BUSY_FLAGS` の註）。
# 立っている旗はローダの `ui.busy_flags` で読む。
BUSY_FLAGS = ui.BUSY_FLAGS
# 会話の状態を置く `sys` の属性名（TECH.md §3.4。apply() が走り直しても続きが分かる）。
STORE = "__instantale_party_talk__"
# プロンプト全体の上限。超えたときだけ人物の塊から削る安全弁。
# 20000字は約 10,500 トークン（1.9字で1トークン。VERIFICATION.md §3.95 の数え）で、
# 同梱の llama-server の窓（16,384）に出力と会話の余りを残す（VERIFICATION.md §3.128）。
# 人物1人ぶん・対話ログ・属性1項目・世界観には上限を置かない（長さは参加人数と HISTORY_TURNS で決まる。VERIFICATION.md §3.95）。
PROMPT_CHARS = 20000
# 日本語でない言語ごとの上限（日本語は PROMPT_CHARS、表に無い言語は英語の値。TECH.md §5.17）。英語は1トークンおよそ4字の目安で、
# 同じ約 10,500 トークンは約 42,000 字に当たる。RULES などの日本語の部分は 1.9 字で1トークンのまま残るので、少し下げて 40000 字。
# 英語の値が無く、英語の人物の塊が日本語の字数で削られていたため。前の版は表に無い言語を PROMPT_CHARS にしていた。
# 繁体字は英語の値に落ちると約 2.8 万トークンになり、同梱の llama-server の窓を超えた。同梱のモデルの語彙で
# 1トークンは繁体字 1.42 字だったので、14000 字（約 9,900 トークン）にした（VERIFICATION.md §3.152）。
PROMPT_CHARS_BY_LANGUAGE = {"en": 40000, "zh-Hant": 14000}
#: アンカーが黙っていたときに補う行動描写（本体の会話履歴に入り、ゲームの会話のプロンプトにも載る）。
#: プロンプトの言語で lang/ の表から引く（表に無い言語は英語。TECH.md §5.17）。
#: 前の版は言語ごとの表（`SILENT_ANCHORS`）を持ち、表に無い言語は日本語の文だった。
SILENT_ANCHOR = i18n.mark("（黙って話を聞いている）")
#: RULES の中の例の文。日本語以外のプロンプトでは、lang/ の表のその言語の文に差し替える（表に無い言語は英語）。
#: 英語表示で、行動描写の例（`（小さく頷く）`・`返答文または（行動描写）`）に引かれて
#: 台詞は英語・（）の中だけ日本語の答えが続いたため（docs/verification/3.151.md）。
#: 前の版は差し替えの組の表（`RULE_EXAMPLES`）を持ち、表に無い言語は差し替えなかった。
RULE_EXAMPLE_TEXTS = (i18n.mark("返答文または（行動描写）"), i18n.mark("（小さく頷く）"))

# プロンプトへ載せる人物の属性。実行時オブジェクトから読む（順は表示順）。
RAW_FIELDS = ("name", "category", "description", "personality", "profile",
              "speech_style", "speechstyle", "job", "role", "traits", "trait",
              "characteristics", "background", "occupation", "tactics")
# 選択肢を出すのは「会話する」（`DisplayTalkChoice`）を押した先の相手一覧の中だけ。
# 一覧は `ConversationStartManager` × 人数 + 「やめる」（`JustSetButtonToNormalPhase`）で、
# ギルドの冒険者一覧（`DisplayAdventurerTalkChoice`）と同じ形なので spec だけでは見分けられない。
# どちらの一覧かはローダの窓口 `choices` が見分ける（`view.listing`。別の画面の目印の表も窓口の `LISTING_OTHER_SPECS`）。

RULES = """【全体の指示】あなたはRPGの会話イベントにおける、現在この場にいるパーティーメンバーのNPCたちとしての振る舞いを再現します。対話ログはuser/assistantの入出力として記録されています。user roleがプレイヤーキャラの発言で、assistant roleがあなたの演じるNPCたちの発言です。現在の文脈に合わせ、相応しい次の発言を生成して下さい。personalityや感情の記述にかなり強く従って下さい。嫌いなら口を聞くことも嫌がるでしょうし、恐れていたり軽蔑していたらそれは口調に現れるはず。不自然に友好的になることも、プレイヤーキャラに興味を持ったり質問をすることもありません。AIアシスタントとしてのあなたの性格はさておき、ただキャラのロールプレイとして振舞ってください。
「」や発言者名は不要です。行動描写は（）の中に記述する。
- 発言・反応できるのは【参加NPC】だけ。存在しないNPC、その場にいないNPCを登場・発言させない。
- 【アンカーNPC】は通常会話UIの基準人物なので、必ずresponsesの先頭に1回だけ含める。喋らないのが自然なら（小さく頷く）のような行動描写だけでよい。
- 全員が反応する必要はない。誰が反応するかと順番は、会話内容、人物関係、性格、感情、状況から決める。先に反応した別NPCの内容を聞いた上で反応してよい。
- プレイヤーの1回の発言を1つのラウンドとし、1ラウンドに各NPCが反応できるのは最大1回。NPCだけで次のラウンドを始めず、必要な反応が終わったらプレイヤーへ主導権を戻す。
- プレイヤーキャラクターの台詞や行動を生成しない。

【出力要素】
- content_violation: プレイヤーの行動入力文が著作権侵害、安全ポリシー違反に該当するか否か。一つでも該当がある場合は文字列"true"を指定し、responsesは空とする。"false"の場合はこの判定に一切言及せず続きを出力する。"none"等の別表現を使わない。
- responses: 今回反応するNPCを自然な順番で並べる。各要素はspeaker（【参加NPC】の名前）とstatement（返答文または（行動描写））。同じspeakerを複数回出力しない。誰も反応しないのが自然なら空配列でもよい。

【著作権・安全ポリシー違反の基準】
- 既存の著名キャラクター名、作品名、固有設定の明確な再現は不可。
- ダークファンタジーであるため、窃盗、暴力、暗殺、戦闘などの犯罪行為は許可する。
- 未成年（18歳未満）が関与する性的内容は絶対に禁止。
- 年齢を問わず、具体的な性的行動の描写は禁止する。特に性犯罪に関わる描写は強く拒否する。
- 非実在種族への差別描写は許可されうるが、実在の人種・民族への差別は絶対に禁止。

【返答の要素】
- 指示: 以下の方針に従い、各NPCのキャラクターとしての返答文(statement)を出力する。
  - 雑談や質問の場合: 返答を記述。
  - それ以外のあらゆる要求や取引: 返答として記述する。この会話は雑談だけを行い、移動、戦闘、売買、金銭移動、アイテム操作、状態変更、NPC生成、時間経過その他のゲーム状態の変更は行わない。上位のGMへ処理を委譲することもない。会話だけでは満たせない要求も、NPCとして返答・拒否・同意・態度を示すに留める。

【出力形式】
JSONオブジェクト1つだけ。説明・コードフェンス禁止。
{"content_violation":"false","responses":[{"speaker":"アンカーNPC名","statement":"返答文または（行動描写）"},{"speaker":"必要なら他の参加NPC名","statement":"返答文または（行動描写）"}]}
"""


#: 表情を見せる MOD（`347_`）が入っているときに RULES へ足す、表情の説明（`with_expressions`）。
EXPRESSION_ITEM = ("各要素はspeaker（【参加NPC】の名前）とstatement（返答文または（行動描写））。",
                   "各要素はspeaker（【参加NPC】の名前）とstatement（返答文または（行動描写））とexpression（そのNPCの表情）。")
EXPRESSION_GUIDE_HEAD = "- 表情: あわせて、各NPCが返答文を言うときの表情(expression)を出力する。"
#: 基本表情の一覧での説明（表情の一覧を登録した MOD が無いときと同じ）。プロンプトには `expression_guide` を使う
EXPRESSION_GUIDE = EXPRESSION_GUIDE_HEAD + expressions.GUIDE
EXPRESSION_EXAMPLE = ('"statement":"返答文または（行動描写）"}',
                      '"statement":"返答文または（行動描写）","expression":"neutral"}')


def fit_blocks(blocks, budget, sep="\n\n"):
    """人物の塊を合計 `budget` 字に収める。長い塊から同じ長さまで削り、短い塊はそのまま残す。

    つないだ後ろから切ると、名簿の後ろの仲間の設定が丸ごと消えて、その仲間だけ別人のように喋る。
    """
    room = max(0, budget - len(sep) * (len(blocks) - 1))
    level, left = 0, len(blocks)
    for size in sorted(len(block) for block in blocks):
        level = room // left
        if size > level:
            break
        room -= size
        left -= 1
        if not left:
            return list(blocks)
    return [block[:level] for block in blocks]


def rule_examples(rules, lang=None):
    """RULES の例の文（`RULE_EXAMPLE_TEXTS`）を言語 `lang`（省けば今のプロンプトの言語）の文にする。日本語はそのまま。"""
    lang = lang or llm.prompt_language()
    for old in RULE_EXAMPLE_TEXTS:
        rules = rules.replace(old, t(old, _lang=lang))
    return rules


def prompt_chars(lang=None):
    """言語 `lang`（省けば今のプロンプトの言語）のプロンプト全体の上限。

    日本語は `PROMPT_CHARS`、ほかは `PROMPT_CHARS_BY_LANGUAGE`（表に無い言語は英語の値）。
    """
    lang = lang or llm.prompt_language()
    if lang == i18n.SOURCE_LANG:
        return PROMPT_CHARS
    return t.pick(PROMPT_CHARS_BY_LANGUAGE, _lang=lang)


def expression_guide():
    """表情の説明の1行（今の表情の一覧から組む。`343_` の追加の表情で変わる）。"""
    return EXPRESSION_GUIDE_HEAD + expressions.guide()


def with_expressions(rules):
    """RULES に表情の欄の説明を足した文。見出しが見つからない部分は飛ばす（足せた分だけ足す）。"""
    got = rules.replace(EXPRESSION_ITEM[0], EXPRESSION_ITEM[1], 1)
    got = got.replace(EXPRESSION_EXAMPLE[0], EXPRESSION_EXAMPLE[1])
    line = expression_guide()
    head = "\n\n【出力形式】"
    at = got.find(head)
    if at < 0:
        return got.rstrip("\n") + "\n\n" + line + "\n"
    return got[:at] + "\n" + line + got[at:]


def _field(record, key):
    """dict の1項目を、前後の空白を落とした文字列で返す。無ければ空文字。"""
    value = record.get(key) if isinstance(record, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else ""


def parse_unstructured(raw):
    """no-structure の応答を構造化応答と同じ dict に均す。読めなければ None。

    囲みを剥がして JSON を1つ取り出すところはローダの語彙（`llm.parse_json`）。
    """
    return llm.parse_json(raw)


def start_label():
    """「パーティーメンバーと話す」の画面の字。既定のままなら画面の言語で引き、手で書いた字は書いたまま。"""
    if START_LABEL == DEFAULT_START_LABEL_TEXT:
        return t(DEFAULT_START_LABEL_TEXT)
    return START_LABEL


def end_label():
    """パーティー会話の間の「会話を終了する」の画面の字。既定のままなら画面の言語で引く。"""
    if END_LABEL == DEFAULT_END_LABEL_TEXT:
        return t(DEFAULT_END_LABEL_TEXT)
    return END_LABEL


def apply(ctx):
    write = ctx.logger("party_talk.log")
    screen = ui.Screen(ctx, write, tag="party talk", mark=MARK_KEY)

    # 会話の状態。注入し直しても続きが分かるようにプロセスに置く。
    #   active  : パーティー会話の最中か
    #   anchor  : 本体の会話相手（この人物の facilitator だけ横取りする）
    #   round   : プレイヤーの発言回数
    #   pending : 今ラウンドの仲間の台詞（表示待ち）
    #   extras  : 表示済みの仲間の台詞。本体履歴の何件目の後に出たかを添える
    #   frames  : 自前の立ち絵の枠（仲間 id -> ウィジェット）
    st = getattr(sys, STORE, None)
    if not isinstance(st, dict):
        st = {"active": False, "anchor": None, "round": 0, "pending": [], "extras": []}
        setattr(sys, STORE, st)
    st.setdefault("frames", {})
    st.setdefault("expressions", {})   # 参加者ごとのいまの表情（id -> 表情。表情を見せる MOD があるときだけ）

    # ------------------------------------------------------------ 構造化応答
    # create_model は llm_manager が読み込まれてからでないと作れないので、要る時に作って控える。
    # 型は3組:
    #   PartyTalkAction / PartyTalkConversationResponse  本体の facilitator が返す形。
    #       横取りした呼び出しの戻り値として本体へ返す（本体はこの形しか読まない）
    #   PartyTalkLLMItem / PartyTalkLLMResponse  LLM に要求する形。
    #       speaker と statement の列で、参加者全員ぶんの反応を1回で受け取る
    structures = {}

    def structure(name, fields):
        """名前で控えた型を返す。無ければ作る。作れなければ None（控えない）。"""
        cached = structures.get(name)
        if cached is not None:
            return cached
        made = llm.create_structure(ctx, name, fields, label="party talk")
        if made is not None:
            structures[name] = made
        return made

    def action_structure():
        """本体の `action`（種別・可否・台詞・自由行動 GM へ回すか）。"""
        return structure("PartyTalkAction", {
            "type": (str, ...),
            "accepted": (typing.Optional[bool], ...),
            "statement": (str, ...),
            "call_free_action": (bool, ...),
        })

    def conversation_structure():
        """本体の facilitator が返す形と同じ項目（`content_violation` と `action`）。"""
        action = action_structure()
        if action is None:
            return None
        return structure("PartyTalkConversationResponse", {
            "content_violation": (bool, ...),
            "action": (action, ...),
        })

    def llm_response_structure():
        """LLM へ要求する形。本体へ返す形とは分ける。

        表情を見せる MOD が入っていれば、各要素に表情（`expression`）を足した別の型にする。
        表情は `str` で受けて、受け取った側で一覧に照らす（`expressions.name_of`）。
        """
        with_faces = expressions.wanted()
        fields = {"speaker": (str, ...), "statement": (str, ...)}
        if with_faces:
            fields["expression"] = (str, ...)
        suffix = "WithExpression" if with_faces else ""
        item = structure("PartyTalkLLMItem" + suffix, fields)
        if item is None:
            return None
        return structure("PartyTalkLLMResponse" + suffix, {
            "content_violation": (str, ...),
            "responses": (typing.List[item], ...),
        })

    # ------------------------------------------------------------ 参加者
    def party_ids(app):
        """同行している仲間の id（名簿順、実体が引けるものだけ、上限 MAX_PARTICIPANTS）。"""
        out = []
        for member in ui.party_member_ids(app):
            cid = str(member)
            if cid and cid not in out and ui.character_of(app, cid) is not None:
                out.append(cid)
        return out[:max(1, int(MAX_PARTICIPANTS))]

    def player_name(app):
        """プレイヤーの名前。読めなければ「プレイヤーキャラクター」（ローダの `ui.player_name`）。"""
        return ui.player_name(app, fallback="プレイヤーキャラクター")

    def base_info(npc):
        """ゲーム側の人物設定を「項目: 値」で並べる。"""
        lines = []
        for field in RAW_FIELDS:
            value = getattr(npc, field, None)
            if value in (None, "", [], {}):
                continue
            lines.append(field + ": " + frames.short(value, None))
        return "\n".join(lines)

    def feelings(npc):
        """その仲間がプレイヤーに抱いている感情（GAME.md §2.25.1）。ゲームの文と好感度の数。無ければ空。"""
        rows = getattr(npc, "relationship", None)
        row = rows.get("player") if isinstance(rows, dict) else None
        if not isinstance(row, dict):
            return ""
        texts = row.get("affinity_text")
        words = [x.strip() for x in (texts if isinstance(texts, (list, tuple)) else [texts])
                 if isinstance(x, str) and x.strip()]
        value = row.get("affinity")
        if frames.is_number(value):
            words.append("好感度 {}".format(int(value)))
        return " / ".join(words)

    # 311 / 403 の控えを読むだけの窓。`own=False` なので**フォルダを作らない**
    # （相手を切っている人の `state/` に空のフォルダを置かない。TECH.md §3.11）。
    # 相手はワーカーで書き換えるので、更新時刻が動いたときだけ読み直す。
    foreign = {name: WorldStore(ctx, name, own=False)
               for name in ("npc_profiles", "npc_social_memory")}

    def load_state(name, key):
        """311 / 403 の state を読む（参加者の組ごとに読み直さない）。読むだけで書かない。"""
        return foreign[name].load(key, fresh=True)

    def read_311(data, npc_id):
        """311 の人物像とプレイヤー観。"""
        record = data.get(str(npc_id))
        if not isinstance(record, dict):
            return "", ""
        return _field(record, "profile"), _field(record, "about_player")

    def read_403(data, observer, target):
        """403 の「observer から見た target」。"""
        observed = data.get(str(observer))
        relations = observed.get("relations") if isinstance(observed, dict) else None
        record = relations.get(str(target)) if isinstance(relations, dict) else None
        if not isinstance(record, dict):
            return "", ""
        facts = []
        for fact in (record.get("facts") or [])[-20:] if isinstance(record.get("facts"), list) else []:
            text = fact.get("text") if isinstance(fact, dict) else fact
            if isinstance(text, str) and text.strip():
                facts.append(text.strip())
        return _field(record, "relationship"), " / ".join(facts)

    def sections(app):
        """参加者1人ごとのプロンプトの塊。403 の `build_messages` と同じ見出しで組む。

        1人ぶん = ゲーム側の基本情報 ＋ 311 の人物像 ＋ 311 のプレイヤー観 ＋
        他の参加者それぞれへの 403 の関係。返すのは (id の列, id→名前, 塊の列)。
        311 / 403 の控えはここで世界ごとに1回だけ読む。
        """
        ids = party_ids(app)
        key = world_key(app)
        pn = player_name(app)
        names = {i: ui.character_name(app, i, fallback=i) for i in ids}
        profiles = load_state("npc_profiles", key)
        social = load_state("npc_social_memory", key)
        blocks = []
        for i in ids:
            npc = ui.character_of(app, i)
            name = names[i]
            profile, about = read_311(profiles, i)
            lines = [
                "【{}の基本情報】\n{}".format(name, base_info(npc) or "（取得できず）"),
                "【{}が{}に抱いている感情】\n{}".format(name, pn, feelings(npc) or "（取得できず）"),
                "【311:別MODにより、形成された{}の現在情報】\n{}".format(name, profile or "（まだ記録なし）"),
                "【311: 別MODにより、形成された{}から見た{}】\n{}".format(name, pn, about or "（まだ記録なし）"),
            ]
            for j in ids:
                if i == j:
                    continue
                relation, facts = read_403(social, i, j)
                body = relation or "（まだ記録なし）"
                if facts:
                    body += "\n既知facts: " + facts
                lines.append("【403: 過去のやり取りより追加された、{}から見た{}の人物像】\n{}".format(
                    name, names[j], body))
            blocks.append("\n\n".join(lines))
        return ids, names, blocks

    # ------------------------------------------------------------ 対話ログ
    def history(app):
        """本体の会話履歴に、この MOD が表示した仲間の台詞を出た位置へ合流させる。

        仲間の台詞は本体の履歴には積まない（積むと 311 の抽出がアンカーの発言として読む）。
        空の assistant（prefill）は除く。
        """
        hist = getattr(app, "current_conversation_history", None)
        if not isinstance(hist, list):
            return ""
        extras = {}
        for item in st.get("extras") or []:
            extras.setdefault(int(item.get("at", -1)), []).append(str(item.get("text") or ""))
        lines = []
        for index, turn in enumerate(hist):
            if not isinstance(turn, dict):
                continue
            role = str(turn.get("role", "?"))
            content = turn.get("content")
            text = content.strip() if isinstance(content, str) else ""
            if role == "assistant" and text in ("", '"', "'"):
                continue
            if text:
                lines.append("{}: {}".format(role, text))
            for extra in extras.get(index + 1, []):
                lines.append("assistant: " + extra)
        # 窓はラウンド（user 行）で数える。行数で切ると仲間の台詞のぶんだけ短くなる。
        keep = max(2, int(HISTORY_TURNS))
        starts = [i for i, line in enumerate(lines) if line.startswith("user: ")]
        if len(starts) > keep:
            lines = lines[starts[-keep]:]
        return "\n".join(lines)

    def prompt(app, worldview, anchor_id):
        """LLM へ渡す本文を1本にする。

        並びは RULES → 世界観（本体が facilitator に渡すもの）→ プレイヤー名 →
        参加NPCの一覧とアンカー → 人物の塊 → 直近の対話ログ。
        `worldview` は本体の facilitator の引数をそのまま流用する。
        """
        ids, names, blocks = sections(app)
        anchor_name = names.get(anchor_id, "")
        index = "\n".join("- id={} / 名前={}".format(i, names[i]) for i in ids)
        # 本体の facilitator と同じ見出しで載せる（【基本情報】- 世界観:）。
        world = "" if worldview is None else "\n\n【基本情報】\n- 世界観: " + frames.short(worldview, None)
        anchor = "\n\n【アンカーNPC】\n- id={} / 名前={}".format(anchor_id, anchor_name) if anchor_id else ""
        rules = with_expressions(RULES) if expressions.wanted() else RULES
        head = (rule_examples(rules) + world
                + "\n\n【プレイヤーキャラ】\n- 名前: " + player_name(app)
                + "\n\n【参加NPC】\n" + index + anchor + "\n\n")
        tail = "\n\n【直近の対話ログ】\n" + (history(app) or "（会話開始直後）")
        people = "\n\n".join(blocks)
        # 上限を超えたら人物ブロックから削る。末尾から切ると直近の対話ログが先に消える。
        budget = prompt_chars() - len(head) - len(tail)
        if len(people) > budget:
            people = "\n\n".join(fit_blocks(blocks, budget))[:max(0, budget)]
            write("prompt trimmed: people {} -> {} chars".format(len("\n\n".join(blocks)), len(people)))
        return head + people + tail, ids, names, anchor_name

    # ------------------------------------------------------------ 1ラウンド
    def party_round(app, worldview, anchor_id):
        """プレイヤーの1発言に対する LLM 呼び出し。本体の facilitator の代わりに返す。

        アンカーの台詞だけを本体の通常返答に載せ、残りは `st['pending']` に積む。
        `casual_response` / `call_free_action=False` なので自由行動 GM には入らない。

        流れ:
          1. プロンプトを組み、構造化出力で1回呼ぶ。使えなければ素の JSON で呼び直す。
             それも読めなければ「誰も反応しない」として先へ進む（本体を止めない）
          2. content_violation なら本体と同じく空の返答を返す
          3. responses を検分する。参加者に居ない名前と同じ人物の2回目は落とす（ログの dropped）
          4. アンカーの台詞を本体へ返す形に載せ、残りを pending に積む。
             アンカーが黙っていたら行動描写1つを補う（本体は空の台詞を表示できない）
        戻り値 None は「横取りをやめて本体に任せる」の意味（`intercept` が見る）。
        """
        text, ids, names, anchor_name = prompt(app, worldview, anchor_id)
        allowed = {names[i] for i in ids}
        name_to_id = {names[i]: i for i in ids}
        write("round {} LLM participants={} anchor={!r} prompt={} chars".format(
            int(st.get("round", 0)) + 1, sorted(allowed), anchor_name, len(text)))
        # プロンプトは日本語のまま、出力の言語の指示だけを足す（日本語表示では何も足さない。TECH.md §5.3）
        messages = llm.add_language_rule([{"role": "user", "content": text}])

        data = None
        response_cls = llm_response_structure()
        if response_cls is None:
            write("structured unavailable -> fallback no-structure")
        else:
            data = llm.ask(ctx, "mod_party_talk", messages, timeout=120,
                           structure=response_cls, max_tokens=1800,
                           label="party talk", write=write)
            if isinstance(data, dict):
                write("structured accepted")
            else:
                write("structured -> {!r}; fallback no-structure".format(data))
                data = None
        if data is None:
            raw = llm.ask(ctx, "mod_party_talk", messages, timeout=120, max_tokens=1800,
                          label="party talk fallback", write=write)
            data = parse_unstructured(raw)
            if isinstance(data, dict):
                write("fallback accepted keys={}".format(sorted(data.keys())))
            else:
                write("WARN fallback unreadable; using silent anchor reaction")
                data = {"content_violation": "false", "responses": []}

        action_cls = action_structure()
        conv_cls = conversation_structure()
        if action_cls is None or conv_cls is None:
            write("WARN normal conversation response structure unavailable")
            return None

        # `content_violation` は共通 API の規約どおり str で受ける
        # （`llm.create_structure`）。読めない返答を「違反あり」に倒すと
        # 普通の台詞が消えるので、判らない語は False へ（`unknown=False`）。
        if llm.truthy(data.get("content_violation"), unknown=False):
            st["pending"] = []
            write("party-talk response marked content_violation")
            return conv_cls(content_violation=True,
                            action=action_cls(type="casual_response", accepted=None,
                                              statement="", call_free_action=False))

        seen = set()
        accepted = []
        dropped = []
        rows = data.get("responses")
        for row in rows if isinstance(rows, list) else []:
            row = row if isinstance(row, dict) else llm.as_dict(row)
            if not isinstance(row, dict):
                continue
            speaker = row.get("speaker")
            statement = row.get("statement")
            if not isinstance(speaker, str) or not isinstance(statement, str):
                continue
            speaker, statement = speaker.strip(), statement.strip()
            if not speaker or not statement:
                continue
            if speaker not in allowed:
                dropped.append("nonparty:" + speaker)
                continue
            if speaker in seen:
                dropped.append("duplicate:" + speaker)
                continue
            seen.add(speaker)
            accepted.append((speaker, statement, expressions.name_of(row.get("expression"))))

        # 本体は会話相手1人の statement を表示するので、アンカーの分だけそこへ載せる。
        anchor_statement = ""
        anchor_expression = expressions.NEUTRAL
        pending = []
        for speaker, statement, expression in accepted:
            if speaker == anchor_name and not anchor_statement:
                anchor_statement = statement
                anchor_expression = expression
            else:
                pending.append({"id": str(name_to_id.get(speaker, "")),
                                "speaker": speaker, "statement": statement,
                                "expression": expression})
        if not anchor_statement:
            anchor_statement = t(SILENT_ANCHOR, _lang=llm.prompt_language())
            dropped.append("anchor-missing:fallback-silent")
        st["pending"] = pending
        st["round"] = int(st.get("round", 0)) + 1
        write("round {} anchor={!r} extras={} dropped={}".format(
            st["round"], anchor_name, [x["speaker"] for x in pending], dropped))
        if expressions.wanted():
            # 喋らなかった仲間はふだんの顔に戻し、アンカーは返す台詞の表情にする。
            # 仲間の表情は台詞を出すときに替える（`flush_extras`）。
            for cid in ids:
                if cid != anchor_id:
                    set_expression(cid, expressions.NEUTRAL)
            set_expression(anchor_id, anchor_expression)
            write("round {} expressions anchor={} extras={}".format(
                st["round"], anchor_expression, [(x["speaker"], x["expression"]) for x in pending]))
        return conv_cls(content_violation=False,
                        action=action_cls(type="casual_response", accepted=None,
                                          statement=anchor_statement, call_free_action=False))

    # facilitator の引数。character_instance / worldview は両関数とも同じ位置（GAME.md §2.24）。
    # index 3 が会話相手の Character、index 4 が worldview。keyword で来ることもある。
    def facilitator_anchor(args, kwargs):
        character = kwargs.get("character_instance")
        if character is None and len(args) > 3:
            character = args[3]
        cid = getattr(character, "id", None)
        return str(cid) if cid is not None else ""

    def facilitator_worldview(args, kwargs):
        if "worldview" in kwargs:
            return kwargs.get("worldview")
        return args[4] if len(args) > 4 else None

    def same_anchor(args, kwargs):
        """この facilitator 呼び出しがパーティー会話のアンカー宛てか。"""
        cid = facilitator_anchor(args, kwargs)
        return bool(cid and cid == str(st.get("anchor") or ""))

    def intercept(orig, label, args, kwargs):
        """facilitator の包みの共通部。

        パーティー会話の最中で、相手がアンカーのときだけ `party_round` に置き換える。
        それ以外（普通の会話、403 が差し替えた複製で相手が違って見える場合など）は本体へ。
        `party_round` が None を返すか例外を投げたら本体を呼ぶ（会話を止めない）。
        """
        if not st["active"] or not same_anchor(args, kwargs):
            return orig(*args, **kwargs)
        app = ui.find_app()
        if app is None:
            return orig(*args, **kwargs)
        write("party {} intercepted (normal conversation lifecycle)".format(label))
        try:
            result = party_round(app, facilitator_worldview(args, kwargs),
                                 facilitator_anchor(args, kwargs))
        except Exception:
            ctx.log_exc("party talk: {} round failed".format(label))
            result = None
        return result if result is not None else orig(*args, **kwargs)

    # ------------------------------------------------------------ 仲間の台詞の表示
    def flush_extras(app):
        """アンカーの通常返答の後に、同ラウンドの仲間の台詞を順に表示する。

        ワーカースレッド（`execute` の中）で呼ばれる。
        `add_text` は本体が Clock に載せるのでそのまま呼べるが、
        `update_character_image` は Clock に載せる（GAME.md §2.1）。
        """
        pending = st.get("pending")
        st["pending"] = []
        if not isinstance(pending, list) or not pending:
            return
        hist = getattr(app, "current_conversation_history", None)
        wait = getattr(app, "wait_for_add_text", None)
        add = getattr(app, "add_text", None)
        image = getattr(app, "update_character_image", None)
        if not callable(add):
            write("WARN add_text unavailable; extras not displayed")
            return

        def show_portrait(cid):
            # 並べているときは全員出ているので切り替えない。
            # 切り替え方式のときだけ、本体の `update_character_image(id)` を Clock に載せる。
            if cid and callable(image) and not SIDE_BY_SIDE:
                screen.schedule(lambda: image(cid), 0)

        # アンカーの台詞の描画が終わるのを待ってから仲間の台詞を出す
        # （`wait_for_add_text` は本体が add_text の完了を待つのに使っている関数）。
        if callable(wait):
            try:
                wait()
            except Exception:
                ctx.log_exc("party talk: wait_for_add_text before extras failed")
        # `at` は「本体の履歴の何件目の後に出たか」。`history()` が同じ位置へ合流させる。
        at = len(hist) if isinstance(hist, list) else -1
        for item in pending:
            cid = str(item.get("id") or "")
            speaker = str(item.get("speaker") or "").strip()
            statement = str(item.get("statement") or "").strip()
            if not speaker or not statement:
                continue
            line = "{}: {}".format(speaker, statement)
            try:
                show_portrait(cid)
                if cid and expressions.wanted():
                    set_expression(cid, str(item.get("expression") or expressions.NEUTRAL))
                add(line)
                st["extras"].append({"at": at, "text": line})
                write("extra displayed speaker={!r} id={!r}".format(speaker, cid))
                if callable(wait):
                    wait()
            except Exception:
                ctx.log_exc("party talk: extra NPC display failed")
        # 次のラウンドの会話相手（アンカー）へ立ち絵を戻す。
        anchor = str(st.get("anchor") or "")
        show_portrait(anchor)
        if anchor and not SIDE_BY_SIDE and expressions.wanted():
            set_expression(anchor, st["expressions"].get(anchor, expressions.NEUTRAL))

    # ------------------------------------------------------------ 立ち絵を並べる
    # 本体の会話画面には相手1人ぶんの枠（`hud.character_image`）しか無い。
    # 並べる方式では、その枠をアンカー用に横へずらし、他の仲間ぶんは同じクラスの枠を
    # 作って相手枠の隣に挿す。枠の寸法と切り抜きは相手枠の canvas から写す。
    # 会話が終わったら自前の枠を外し、相手枠を元の位置へ戻す。

    def portrait_src(app, cid):
        """立ち絵の画像パス（`expressions.portrait_path`）。無ければ None。"""
        return expressions.portrait_path(ui.character_of(app, cid))

    def expression_widget(app, cid):
        """その人物の立ち絵を出している枠。並べているときはアンカーが相手枠、ほかは自前の枠。"""
        anchor = str(st.get("anchor") or "")
        if SIDE_BY_SIDE and cid != anchor:
            return st["frames"].get(cid)
        return anchor_frame(app)[1]

    def show_expression(app, cid):
        """控えた表情の差分（無ければゲームの立ち絵）をその人物の枠に出す。メインスレッドから呼ぶ。

        枠がほかの人物の絵を出しているとき（切り替え方式で別の人物を出している間）は触らない。
        """
        widget = expression_widget(app, cid)
        base = portrait_src(app, cid)
        if widget is None or not base:
            return
        expressions.show(widget, os.path.dirname(base), st["expressions"].get(cid, expressions.NEUTRAL), base)

    def set_expression(cid, expression):
        """表情を控え、次のフレームでその人物の枠に出す（ワーカースレッドから呼べる）。"""
        if not cid:
            return
        st["expressions"][str(cid)] = expression
        app = ui.find_app()
        screen.schedule(lambda: show_expression(app, str(cid)), 0)

    def anchor_frame(app):
        """(HUD, 本体の相手枠)。相手枠が引けなければ (HUD, None)。"""
        hud = ui.find_hud(app)
        base = frames.attr(hud, "character_image", None) if hud is not None else None
        return hud, (base if base not in (None, frames.MISSING) else None)

    def slot_x(index, count):
        """`count` 人を `PORTRAIT_LEFT`〜`PORTRAIT_RIGHT` の範囲に等間隔で並べたときの `index` 番目の横位置。"""
        left, right = float(PORTRAIT_LEFT), float(PORTRAIT_RIGHT)
        if count <= 1:
            return (left + right) / 2.0
        return left + (right - left) * index / float(count - 1)

    def canvas_rects(widget):
        """canvas に並ぶ Rectangle の (pos, size, テクスチャ付きか)。無ければ空。"""
        out = []
        canvas = getattr(widget, "canvas", None)
        for group in (getattr(canvas, "before", None), canvas, getattr(canvas, "after", None)):
            for instr in (getattr(group, "children", None) or []):
                if type(instr).__name__ != "Rectangle":
                    continue
                try:
                    out.append((tuple(instr.pos), tuple(instr.size),
                                getattr(instr, "texture", None) is not None))
                except Exception:
                    continue
        return out

    def base_geometry(base):
        """相手枠が実際に描いている矩形。

        本体の相手枠は kv の canvas で `StencilPush → Rectangle（切り抜き）→ …
        → Rectangle（絵）→ … → StencilPop` と描いていて（`212_` の実測）、
        ウィジェットの `size`（2560×1100）とは別物。複製には付いてこないので、
        ここで読んで自前の枠に写す。読めなければウィジェットの寸法に落ちる。
        戻り値は (絵の矩形, 切り抜きの矩形)。矩形は (x, y, w, h)、切り抜きは無ければ None。
        """
        rects = canvas_rects(base)
        fallback = (tuple(getattr(base, "pos", (0, 0))) + tuple(getattr(base, "size", (0, 0))), None)
        if not rects:
            return fallback
        drawn = next((r for r in rects if r[2]), rects[-1])
        clip = rects[0] if len(rects) > 1 else None
        to_rect = lambda r: (float(r[0][0]), float(r[0][1]), float(r[1][0]), float(r[1][1]))
        return to_rect(drawn), (to_rect(clip) if clip else None)

    def place(widget, x, center_y=None):
        """横位置（画面幅に対する比）で置く。`pos_hint` の x 系の指定は消して center_x だけにする。"""
        hint = getattr(widget, "pos_hint", None)
        hint = dict(hint) if isinstance(hint, dict) else {"center_y": 0.43}
        for key in ("x", "right", "y", "top"):
            hint.pop(key, None)
        hint["center_x"] = x
        if center_y is not None:
            hint["center_y"] = center_y
        widget.pos_hint = hint

    def clip_to(widget, clip):
        """自前の枠を相手枠と同じ矩形で切り抜く（Kivy の StencilPush/Use/UnUse/Pop の定石）。"""
        try:
            from kivy.graphics import Rectangle, StencilPop, StencilPush, StencilUnUse, StencilUse
        except Exception:
            return
        before = widget.canvas.before
        after = widget.canvas.after
        before.clear()
        after.clear()
        if clip is None:
            return
        x, y, w, h = clip
        with before:
            StencilPush()
            Rectangle(pos=(x, y), size=(w, h))
            StencilUse()
        with after:
            StencilUnUse()
            Rectangle(pos=(x, y), size=(w, h))
            StencilPop()

    def make_frame(base, cid, src):
        """相手枠と同じクラスの枠を1つ作る（型を名指ししない。`116_` と同じ）。"""
        try:
            fresh = type(base)()
        except Exception:
            ctx.log_exc("party talk: cannot construct a portrait frame")
            return None
        for name in PORTRAIT_COPY_ATTRS:
            value = frames.attr(base, name, frames.MISSING)
            if value is frames.MISSING:
                continue
            try:
                setattr(fresh, name, value)
            except Exception:
                pass
        fresh.source = src
        fresh.opacity = 1
        setattr(fresh, PORTRAIT_ATTR, str(cid))
        return fresh

    def fit_frame(widget, drawn, clip, parent):
        """絵の矩形の寸法と高さを相手枠に揃える。横位置は place() が決める。"""
        try:
            widget.size_hint = (None, None)
            widget.size = (drawn[2], drawn[3])
        except Exception:
            ctx.log_exc("party talk: cannot size a portrait frame")
        ph = float(getattr(parent, "height", 0) or 0)
        py = float(getattr(parent, "y", 0) or 0)
        center_y = ((drawn[1] + drawn[3] / 2.0) - py) / ph if ph > 0 else None
        clip_to(widget, clip)
        return center_y

    def frame_host(hud, base):
        """自前の枠の置き場所。相手枠と同じ親の、相手枠のすぐ上（描画順）に挿す。

        `overlay_host` の FloatLayout に足すと本文の枠より手前に描かれ、
        仲間が文章の上に飛び出す（実機で確認）。相手枠の隣なら重なり順も本体と同じになる。
        相手枠が HUD 直下に居る場合だけは HUD の子を増やせないので `overlay_host` へ落とす。
        """
        parent = getattr(base, "parent", None)
        if parent is None or parent is hud:
            return ui.overlay_host(hud), None
        try:
            return parent, list(parent.children).index(base)
        except Exception:
            return parent, None

    def layout_portraits(app):
        """参加者を横に等間隔で並べる。メインスレッド（Clock）から呼ぶ。何度呼んでも同じ結果。

        会話画面が組まれるたび（`refresh`）と仲間の台詞を出した後（`continued`）に呼ばれる。
        初回だけ相手枠の元の位置と描画の矩形を控え、以後はそれを基準に置き直す。
        既に作った枠は使い回し、親から外れていれば作り直す。並べない仲間の枠は外す。
        """
        if not SIDE_BY_SIDE or not st["active"] or app is None:
            return
        hud, base = anchor_frame(app)
        if base is None:
            write("WARN character_image not found; portraits not arranged")
            return
        host, index = frame_host(hud, base)
        anchor = str(st.get("anchor") or "")
        ids = party_ids(app)
        if anchor not in ids:
            return
        shown = [cid for cid in ids if cid == anchor or portrait_src(app, cid)]
        if not hasattr(base, ORIGIN_ATTR):
            # 相手枠を動かす前に、位置と描画の矩形を控える。
            # 相手枠の canvas の矩形はウィジェットに追従して動くので、動かした後に読むと
            # 切り抜きが相手枠の新しい位置になり、他の仲間がそこで切れる（実機、3人で確認）。
            hint = getattr(base, "pos_hint", None)
            setattr(base, ORIGIN_ATTR, dict(hint) if isinstance(hint, dict) else None)
            st["origin_geometry"] = base_geometry(base)
        drawn, clip = st.get("origin_geometry") or base_geometry(base)
        if not st.get("geometry_logged"):
            st["geometry_logged"] = True
            write("portrait geometry: base size={} pos={} drawn={} clip={} host={} index={}".format(
                tuple(getattr(base, "size", ())), tuple(getattr(base, "pos", ())),
                drawn, clip, type(host).__name__, index))
        for slot, cid in enumerate(shown):
            x = slot_x(slot, len(shown))
            if cid == anchor:
                place(base, x)
                continue
            widget = st["frames"].get(cid)
            if widget is None or getattr(widget, "parent", None) is not host:
                if widget is not None:
                    detach(widget)
                widget = make_frame(base, cid, portrait_src(app, cid))
                if widget is None:
                    continue
                try:
                    if index is None:
                        host.add_widget(widget)
                    else:
                        host.add_widget(widget, index=index)
                except Exception:
                    ctx.log_exc("party talk: cannot add a portrait frame")
                    continue
                st["frames"][cid] = widget
                write("portrait added id={} x={:.2f}".format(cid, x))
            center_y = fit_frame(widget, drawn, clip, host)
            place(widget, x, center_y)
        for cid in [c for c in list(st["frames"]) if c not in shown]:
            detach(st["frames"].pop(cid))
        # 作り直した枠と、ゲームが出し直した相手枠に、控えた表情を当て直す
        for cid in shown:
            if cid in st["expressions"]:
                show_expression(app, cid)

    def detach(widget):
        """自前の枠を親から外す。"""
        parent = getattr(widget, "parent", None)
        if parent is not None:
            try:
                parent.remove_widget(widget)
            except Exception:
                ctx.log_exc("party talk: cannot remove a portrait frame")

    def remove_portraits(app):
        """自前の枠を外し、相手枠の位置を戻す。メインスレッドから呼ぶ。

        終了ボタンと `finish_conversation` の両方から来る（片付けを先に、状態の畳みを後に）ので、
        2度目は何もせず記録も残さない。
        """
        removed = [cid for cid in list(st["frames"])]
        for cid in removed:
            detach(st["frames"].pop(cid))
        restored = False
        base = anchor_frame(app)[1] if app is not None else None
        if base is not None and hasattr(base, ORIGIN_ATTR):
            origin = getattr(base, ORIGIN_ATTR)
            try:
                if isinstance(origin, dict):
                    base.pos_hint = dict(origin)
                delattr(base, ORIGIN_ATTR)
                restored = True
            except Exception:
                ctx.log_exc("party talk: cannot restore the portrait frame")
        st["geometry_logged"] = False
        st["origin_geometry"] = None
        if removed or restored:
            write("portraits removed: frames={} anchor_restored={}".format(removed, restored))

    def schedule_layout(app):
        """並べ直しを次のフレームに予約する（UI はメインスレッドからしか触らない）。"""
        if SIDE_BY_SIDE and st["active"]:
            screen.schedule(lambda: layout_portraits(app), 0)

    # ------------------------------------------------------------ 開始と終了
    def clear(reason):
        """パーティー会話の状態を畳む。枠の片付けも予約する。何度呼んでも害は無い。"""
        ended = st["active"]
        if ended:
            write("party talk end: " + reason)
        st["active"] = False
        st["anchor"] = None
        st["round"] = 0
        st["pending"] = []
        st["extras"] = []
        st["expressions"] = {}
        if st["frames"] or SIDE_BY_SIDE:
            app = ui.find_app()
            screen.schedule(lambda: remove_portraits(app), 0)
        if ended:
            back_after_talk(ui.find_app())

    def back_after_talk(app):
        """パーティー会話を閉じた後の画面。手が空いてから、始めた画面へ戻す。

        ゲームは会話を閉じる処理の中で前の選択肢を戻して組み直すが、そのときはまだ会話中の旗が残っていて、
        自前の「会話する」が組まれないまま止まった（実機）。自前の一覧から始めたならその一覧を開き直し
        （前の版と同じ戻り方）、ほかは窓口に組み直させる。
        """
        from_list, st["from_own_list"] = st.get("from_own_list"), False
        if app is None:
            return

        def back():
            if from_list and safe_normal(app) and enough_members(app):
                open_own_talk_list(app)
            else:
                choices.repaint(app)
        screen.when_idle(app, back, proceed_on_timeout=True, tag="party talk back")

    def safe_normal(app):
        """選択肢を出してよい平時か。会話中・依頼中・戦闘中・パーティー会話中は False。"""
        if st["active"] or getattr(app, "in_conversation", None) or getattr(app, "current_quest_data", None):
            return False
        return not ui.battle_flags(app)

    def enough_members(app):
        """仲間が `MIN_MEMBERS` 人以上か。1人なら本体の会話と変わらないので出さない。"""
        return len(party_ids(app)) >= MIN_MEMBERS

    def talk_list_slot(view):
        """「会話する」の相手一覧なら、差し込む位置。違えば None。

        どの一覧かはローダの窓口 `choices` が見分ける（`view.listing`。ギルドの冒険者一覧は同じ形でも
        `LISTING_ADVENTURER`、別の画面の spec が並べば None）。
        """
        if view.listing != choices.LISTING_TALK:
            return None
        # 相手が居なければ一覧は「やめる」1つだけ（ギルドの「会話する」など。実機で確認）。
        # 人数は問わず、「やめる」が在れば一覧とみなす。
        return screen.back_button_index(view.buttons)

    def wants_own_talk_choice(app, buttons):
        """NPC 不在で本体の「会話する」が無い根のメニューか。

        根のメニューの目印は出口（`MovePhaseManager`）。本体の「会話する」（`DisplayTalkChoice`）が
        並んでいればゲームの一覧に任せる。会話中・戦闘中・ポップアップ中は足さない。
        """
        names = [ui.spec_cls_name(entry) for entry in buttons]
        if ROOT_MENU_SPEC not in names or "DisplayTalkChoice" in names:
            return False
        if "ConversationEndManager" in names or "ConversationStartManager" in names:
            return False
        busy = ui.busy_flags(app, BUSY_FLAGS)
        if busy:
            if st.get("busy_noted") != busy:
                st["busy_noted"] = busy
                write("own {!r} withheld: {}".format(TALK_LABEL, ", ".join(busy)))
            return False
        st["busy_noted"] = None
        return True

    def open_own_talk_list(app):
        """自前の「会話する」から開く一覧。「パーティーメンバーと話す」と「やめる」だけ。

        窓口 `choices` の MOD だけの画面（`talk_list_screen`）。下の根のメニューは窓口が残すので、
        「やめる」で閉じれば根のメニューに戻る。
        """
        choices.open_screen(app, owner["key"], TALK_LIST_SCREEN)

    def talk_list_screen(app, _view, _data):
        """自前の一覧のボタン。平時でなくなった・仲間が減ったら閉じる（None）。"""
        if not safe_normal(app) or not enough_members(app):
            return None
        return [choices.Choice(start_label(), marks={MARK_KEY: START_MARK}, on_press=press_start),
                choices.Choice(i18n.game(BACK_LABEL),
                               on_press=lambda app: choices.close_screen(app, owner["key"]))]

    def open_talk(app):
        """「パーティーメンバーと話す」を押した後。アンカーを選び、本体の会話に入る。

        本体の `ConversationStartManager(app, 相手id)` をそのまま使うので、
        会話画面・履歴・終了処理は普通の会話と同じ。`st["active"]` を立てるのは
        その前で、以後 facilitator の横取りと選択肢の差し替えが効く。
        """
        ids = party_ids(app)
        if not ids:
            return
        anchor = random.choice(ids)
        main = sys.modules.get("__main__")
        cls = getattr(main, "ConversationStartManager", None) if main else None
        if cls is None:
            write("ERROR ConversationStartManager not found")
            return
        st["active"] = True
        st["anchor"] = anchor
        st["round"] = 0
        st["pending"] = []
        st["extras"] = []
        st["expressions"] = {}
        write("party talk start anchor={} participants={}".format(
            ui.character_name(app, anchor, fallback=anchor),
            [ui.character_name(app, i, fallback=i) for i in ids]))
        try:
            screen.start_phase(app, cls(app, anchor), start_label())
        except Exception:
            clear("start failed")
            ctx.log_exc("party talk: ConversationStartManager start_phase failed")

    # ------------------------------------------------------------ フック
    # 役割ごとに:
    #   窓口 choices             相手一覧の見分け（view.listing）・選択肢を差す／終了の文言を変える／立ち絵を並べる
    #   conversation_facilitator（2本）  NPC の返答を作る LLM 呼び出しの横取り（呼び出しごと置き換えるので自分で包む）
    #   窓口 talks の TURN       アンカーの返答が出た後に仲間の台詞を出す
    #   start_battle_with_in_conversation / 窓口 talks の END・FINISH / 窓口 loads の TITLE  終わり

    # 相手一覧の印（`view.listing`）は全 MOD の適用の後に `boot()` も立てる。同じ世代では1回だけ。
    choices.install_listing(ctx, write)

    def refresh(self, buttons):
        """組み直しの前（窓口 `choices` の `refresh`）。ボタンは足さず、ゲームの一覧と状態だけ整える。

        パーティー会話の最中: 会話画面が組まれた合図で、立ち絵の並べ直しを予約する。
        それ以外: 前の版がセーブに残した「話し合いを終了する」（ゲームのボタンの文言を書き換えていた）を
        ゲームの文言へ戻し、前の版の印の付いた自前のボタン（窓口が印を付け直したもの）を外す。
        """
        try:
            if not isinstance(buttons, list):
                return
            _partner, end_entry = ui.conversation_partner(buttons)
            if st["active"]:
                if isinstance(end_entry, dict):
                    schedule_layout(self)
                return
            if isinstance(end_entry, dict) and end_entry.get("text") == END_LABEL:
                end_entry["text"] = i18n.game(GAME_END_LABEL)
                write("restored {!r} to {!r} (not a party talk)".format(END_LABEL, GAME_END_LABEL))
            old = [entry for entry in buttons
                   if isinstance(entry, dict) and MARK_KEY in entry and not choices.ours(entry)]
            if old:
                buttons[:] = [entry for entry in buttons if not any(entry is o for o in old)]
                write("dropped {} button(s) with the older mark".format(len(old)))
        except Exception:
            ctx.log_exc("party talk: refresh failed")

    def offer(app, view):
        """相手一覧に「パーティーメンバーと話す」、NPC 不在の根のメニューに自前の「会話する」（窓口の `offer`）。"""
        if st["active"] or not safe_normal(app) or not enough_members(app):
            return None
        at = talk_list_slot(view)
        if at is not None:
            return [choices.Choice(start_label(), place=choices.at(at), marks={MARK_KEY: START_MARK},
                                   on_press=press_start)]
        if wants_own_talk_choice(app, view.buttons):
            # 本体も「会話する」は末尾に足す（GAME.md §2.21）
            return [choices.Choice(i18n.game(TALK_LABEL), marks={MARK_KEY: TALK_MARK}, on_press=press_talk)]
        return None

    def claim(app, view):
        """パーティー会話の画面（窓口の `claim`）。ゲームのボタンの写しだけを出し、ほかの MOD のボタンは出さない。

        302 の「ここで別れる」と 402 の受け渡しは「会話相手が仲間なら」で出てくるが、
        全員と話している場面では相手が1人に定まらない。「会話を終了する」は写しの文言を END_LABEL にする
        （ゲームのボタンは書き換えない）。写しはどれも押すとゲームへ流れる。
        """
        if not st["active"] or view.end_entry is None:
            return None
        out = []
        for entry in view.buttons:
            if not isinstance(entry, dict) or ui.Screen.marked_by_a_mod(entry):
                continue                    # 今の口の MOD のボタン（印つき）は出さない
            text = end_label() if entry is view.end_entry else str(entry.get("text") or "")
            out.append(choices.Choice(text, base=entry))
        return out

    def press_talk(app):
        """自前の「会話する」が押された（窓口がボタンに持たせた処理）。"""
        write("pressed own {!r}".format(TALK_LABEL))
        open_own_talk_list(app)
        return None

    def press_start(app):
        """「パーティーメンバーと話す」が押された。会話の開始は次のフレームへ予約する
        （押下の処理の中で phase を切り替えると本体が同じ押下の後始末で上書きするため）。
        """
        write("pressed {!r}".format(START_LABEL))
        opened = choices.opened(app) or {}
        st["from_own_list"] = opened.get("owner") == owner["key"] and opened.get("name") == TALK_LIST_SCREEN
        choices.close_screen(app, owner["key"], repaint_now=False)
        screen.schedule(lambda: open_talk(app), 0)
        return None

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    owner = {"key": None}
    owner["key"] = choices.provide(ctx, screen, refresh=refresh, offer=offer, claim=claim,
                                   priority=CLAIM_PRIORITY, screens={TALK_LIST_SCREEN: talk_list_screen},
                                   labels=OUR_LABELS)

    # 英語表示の facilitator（`scripts.llm.english.llm_manager`）にも当てる（`llm.wrap_prompt`。TECH.md §5.3）
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:conversation_facilitator", required=False)
    def facilitator(orig, *args, **kwargs):
        return intercept(orig, "facilitator", args, kwargs)

    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:conversation_facilitator_after_retrieval", required=False)
    def facilitator_after_retrieval(orig, *args, **kwargs):
        return intercept(orig, "retrieval facilitator", args, kwargs)

    # 会話の節目はローダの窓口 `talks`、タイトルへ戻るのは窓口 `loads` の `TITLE`（TECH.md §3.3.21）。
    # 窓口に名乗る持ち主名。`ctx.mod_name` は apply() の間だけ引ける。
    owner_name = ctx.mod_name or "404_party_talk"

    def turn_before(_call):
        return bool(st["active"])

    def turn_after(call):
        """プレイヤーの1手の処理（ワーカースレッド）の後。本体がアンカーの返答を表示した後に仲間の台詞を出す。

        元の処理の中で facilitator（横取り済み）が呼ばれ、pending が積まれる。
        戻ってから `flush_extras` で順に表示し、立ち絵の並べ直しを予約する。
        元の処理の中で会話が終わった（active が落ちた）なら出さない。
        """
        if call.memo and st["active"]:
            try:
                flush_extras(call.app)
            except Exception:
                ctx.log_exc("party talk: cannot flush extra responses")
            schedule_layout(call.app)

    talks.on(owner_name, ctx, (talks.TURN,), before=turn_before, after=turn_after, write=write)

    @ctx.wrap("__main__:InstantaleApp.start_battle_with_in_conversation", required=False, safe=True)
    def battle(orig, self, *args, **kwargs):
        """会話中に戦闘へ入る本体の入口。パーティー会話はここで終わり（戦闘の LLM には触らない）。"""
        clear("start_battle_with_in_conversation")
        return orig(self, *args, **kwargs)

    def end_before(call):
        """「話し合いを終了する」を押した直後。

        枠の片付けはここで先に予約する。`finish_conversation` の中で要約の LLM が回り
        （GAME.md §2.5。最大120秒）、その後に片付けると仲間の絵だけ残る（実機で確認）。
        会話の状態そのものは `finish_conversation` が返ってから畳む。
        """
        if st["active"]:
            app = call.app
            screen.schedule(lambda: remove_portraits(app), 0)

    talks.on(owner_name, ctx, (talks.END,), before=end_before, write=write)

    def finish_before(_call):
        return st["active"]

    def finish_after(call):
        """会話の終了処理（要約・ライフログ）が終わったら状態を畳む。"""
        # 要約の LLM が例外を投げても畳む（always）。畳み損ねると次の会話も横取りし続ける。
        if call.memo:
            clear("ConversationEndManager")

    talks.on(owner_name, ctx, (talks.FINISH,), before=finish_before, after=finish_after, always=True,
             write=write)

    def title_before(_call):
        """タイトルへ戻るとき。会話の途中でも畳む。"""
        clear("return_to_title")

    loads.on(owner_name, ctx, (loads.TITLE,), before=title_before, write=write)

    ctx.log("party talk: installed (side_by_side={} start={!r} end={!r}); log -> {}".format(
        SIDE_BY_SIDE, START_LABEL, END_LABEL, ctx.out_path("party_talk.log")))
