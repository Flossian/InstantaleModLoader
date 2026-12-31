# -*- coding: utf-8 -*-
"""街に盗賊や疫病などの困り事や、祝祭や豊作などの良い出来事が起き、日を追って移り変わる。

日数が進むと、訪れたことのあるギルドのある街に、表（`incidents.default.json` と `kinds\\`）の出来事が起きることがある。
困り事は放っておくと 兆し → 悪化 → 深刻 と進み、最後は自然に収まる。その街の掲示板の依頼で片付けられ、
ほかの冒険者（ライバルなど）が先に片付けることもある（ローダの窓口 `quest_claims`）。良い出来事は依頼を作らず、出来事ごとの段を進んで収まる。
遊び方は DOC.md、決めた仕様と控えの形（他の MOD との取り決め）は VERIFICATION.md §3.97。

##### ゲームのどこに触るか

- 値段はローダの関所に段を置く（品は `prices.adjust`、宿代は `prices.adjust_inn`）。どちらも保存の前に外れる
- 会話には `modnpc` の窓口から文を足す。情景描写は narrator の `player_profile` に素材として足す（`317_` の形）
- 街の案内文（`Area.descriptions`）と依頼の難易度には触らない（`321_` と `318_` が持つ）
- 依頼は、その街の掲示板を開いたときと、街の人の頼みを引き受けたときに、ゲーム自身の生成で作らせる（`336_` の裏の仕事と同じく、
  `random_quest_generator` の `area_description` に足す）。自然に収まったら、残った依頼を世界から片付ける
  （`ui.remove_quest`。セーブの辞書とダンジョンの土地まで）
- 呼び名や情景の文は、発生のときに LLM に1回だけ書かせる（背景の待ち行列。`354_` の登場の語りと同じ形）
- 状況を見るウィンドウは、画面左下のゲームのアイコンの列に足したアイコンから開く（ローダの `hudicons`）

版4: `random_quest_generator` のフックは、引数を受け取った形のまま元の関数へ渡し、`area_description` だけを
来た側に合わせて差し替える（名前付きで受けて位置引数に直さない。TECH.md の規則の表）。
"""

import os
import random
import re
import sys
import types

from instantale_modloader import (arrivals, choices, durations, frames, hudicons, i18n, jobs, llm, loads, modnpc,
                                  panels, prices, quest_claims, quest_clients, quest_ends, quest_generation,
                                  shopping, state as loader_state, town_events, ui)

from . import incidents, pleas, window

t = i18n.translator(__file__)

#: 値段の内訳に出す見出し（ローダの `prices.breakdown`）。
PRICE_NOTE = i18n.mark("街の出来事")

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
ROLL_DAYS = 30                 # 抽選の間隔（日）
ROLL_SPREAD_DAYS = 15          # 抽選の間隔を前後にずらすランダムな日数の幅（抽選のたびに引き直す）
ROLL_PERCENT = 25              # 抽選で起きる確率（%）
MAX_ACTIVE = 3                 # 世界で同時に起きる数の上限
REST_DAYS = 180                # 収まった街が次に起きるまでの休み（日）
STAGE_DAYS = 60                # 段が上がる間隔（日）
SETTLE_DAYS = 90               # 3段目から自然に収まるまで（日）
STEPS_PER_ELAPSE = 1           # 1回の日数送りで上がる段の上限
PRICE_STRENGTH_PERCENT = 100   # 値段の効き目の強さ（表の率に掛ける %）
SIZE_WEIGHTING = True          # 街の規模で起こりやすさを変える
USE_LLM = True                 # 呼び名と情景の文を LLM に書かせる
FIT_CHECK = True               # 世界に合うかを LLM に確かめさせる
ARRIVAL_NOTICE = True          # 街に着いたときに情勢の1行を出す
GUIDE_NOTICE = True            # 様子の1行に、ギルドへの案内を添える（依頼がまだ出ていない間だけ）
SHOP_NOTICE = True             # 店に入ったときに値段の理由の1行を出す
ASK_PARTY = True               # 悪化したら、当事者の施設の主が解決を頼みに来る
ASK_TOWN = True                # 深刻になったら、宿屋・ギルド・役所の主も頼みに来る
WINDOW_DAYS = "日数"           # 窓の日付の出し方（日数／あいまい）
WINDOW_EFFECTS = "数字"        # 窓に出す値段の影響（数字／言葉／出さない）

# ---- 文（ゲーム画面の文は常体）--------------------------------------------
BOARD_TEXT = i18n.mark("掲示板に、{name}にまつわる依頼が新しく貼り出されている。")
#: 掲示板で出来事の依頼のボタンの題の後ろに付ける印（写しの文言だけ。セーブには素の題が残る）。
#: 題は同じになることがあるので、どれを片付ければ出来事が終わるかはこの印で見分ける（VERIFICATION.md §3.97）。
QUEST_MARK = i18n.mark("（街の出来事）")
#: 急ぎの依頼に添える種類の名前と、放っておくとどうなるか（窓口 `quest_claims`）。
URGENT_KIND = i18n.mark("街の出来事")
URGENT_NOTE = i18n.mark("放っておくと、さらに悪くなる")
URGENT_LAST = i18n.mark("いまがいちばん悪い。依頼を片付ければ収まる")
#: 掲示板の依頼のボタンが呼ぶクラス（`QuestChoiceManager(app, quest_type, quest_id)`。GAME.md §2.9）。
QUEST_CHOICE_CLS = "QuestChoiceManager"
SETTLEMENT_QUEST = "settlement_quest"    # その第1引数。ストーリークエストは "story_quest"
SOLVED_TEXT = i18n.mark("{town}の{name}は、これで収まるだろう。")
#: 街での行動（窓口 `town_events` の nudge）で困り事の段が動いたとき。知らせは頼んだ MOD でなくここが出す。
#: 良い出来事の段の動きには文を出さない。
EASED_TEXT = i18n.mark("{town}の{name}は、収まる方へ向かった。")
WORSENED_TEXT = i18n.mark("{town}の{name}は、悪い方へ進んだ。")
RIVAL_SOLVED_TEXT = i18n.mark("{town}の{name}は、冒険者の{rival}が片付けたらしい。")
#: 片付けた冒険者の名前が無いとき（`RIVAL_SOLVED_TEXT` の `{rival}`）。
SOMEONE_TEXT = i18n.mark("誰か")
OUTBREAK_TEXT = "{line}"
GUIDE_TEXT = i18n.mark("{guild}に行けば、この件で人手を求める依頼が出ているかもしれない。")
GUILD_FALLBACK = i18n.mark("ギルド")
#: 会話の文脈・語りの素材・依頼の生成の頼みと、文の終わりの句点。どれもゲームのその言語のプロンプトに入る。
#: ほかの言語の文は `lang/<言語>.json`（プロンプトの言語で引く。表に無い言語は英語。TECH.md §5.17）。
#: 英語の見出しはゲームの英語のプロンプトの角括弧の形。前はコードの英語の表（`NOTES_BY_LANGUAGE`）で、表に無い言語は原文だった。
LOCAL_NOTE = i18n.mark("いまこの土地では「{name}」が起きている（{stage}）。{line}")
RUMOR_NOTE = i18n.mark("噂: {line}")
PROFILE_NOTE = i18n.mark("【この土地の情勢】{name}（{stage}）。{line}")
BRIEF = i18n.mark("\n\n【この街でいま起きている出来事】{name}（{stage}）: {what}。\n"
                  "今回の依頼は、次の内容にすること: {quest}。")
PERIOD = i18n.mark("。", _ctx="文の終わり")

# ---- コード側の決まり -------------------------------------------------------
OWNER = "338_town_incidents"
LOG_BASENAME = "town_incidents.log"
STATE_DIRNAME = "town_incidents"
STORE_ATTR = "_instantale_town_incidents"
MARK = "mod_town_incidents"
ICON_KEY = "town_incidents"
MANAGER_TEXT = "mod_town_incidents_text"
TEXT_TIMEOUT = 90
NAME_CHARS = 20
LINE_CHARS = 90
#: 書かせる文の長さ（頼みの「12字まで」「60字まで」）と、会話・語り・依頼の生成のプロンプトに入れるときの上限
#: （`NAME_CHARS` / `LINE_CHARS`。`prompt_name` / `prompt_line`）の言語ごとの値。控えとウィンドウ・物語欄の文は全文。
#: 英語は日本語の1字がおよそ2〜3字に当たる見込みで、頼む長さ 12→30・60→150、入れるときの上限 20→48・90→220。
NAME_CHARS_BY_LANGUAGE = {"ja": NAME_CHARS, "en": 48}
LINE_CHARS_BY_LANGUAGE = {"ja": LINE_CHARS, "en": 220}
#: 控えに書くときの上限は、入れるときの上限のこの倍（`keep_line`）。
#: 暴走した答え（同じ句の繰り返しなど）で控えとウィンドウが膨らまないようにするためだけの上限で、ふつうの答えは切らない。
KEEP_TIMES = 4
#: 頼み（`TEXT_PROMPT`）の中の長さの句と、日本語でない世界で差し替える句。
PROMPT_LENGTHS = {"ja": ("呼び名。12字まで", "常体、60字まで"), "en": ("呼び名。30字まで", "常体、150字まで")}
FIT_TRIES = 2                  # 世界に合わないと言われたときに引き直す回数
RUMOR_LIMIT = 2
RUMOR_STAGE = 2                # よその街で噂になる段
ENDED_SHOWN_DAYS = 360         # 窓に出す「終わったもの」の日数
SIZES = ("village", "town", "city")
GUILD_TYPE = "guild"
COMPLETED = ui.QUEST_COMPLETED
#: ロードの入口（ローダの窓口 `loads`。TECH.md §3.3.21）。
LOAD_KINDS = (loads.LOAD,)
BUSY_FLAGS = ("in_battle", "in_boss_battle", "in_colosseum_battle", "in_conversation")
#: 窓のアイコン（注意の標識）。普段・乗せた時・押した時。`tools\draw_hud_icons.py` が描き出す。
ICON_FILES = ("icon_caution.png", "icon_caution_hover.png", "icon_caution_click.png")
#: 左下の一覧での並び（`339_` の勢力と情勢より前）。
ICON_ORDER = 10
#: 窓を開くときの音。キャラ情報と同じ（ゲームは開くときだけ鳴らし、閉じるときは鳴らさない）。
VIEW_TITLE = i18n.mark("各地の出来事")

#: 起こさない出来事の英名（カンマ区切り）。設定画面の「出来事の種類」タブが書く。
DISABLED_KINDS = ""
#: 版1 の出来事ごとの設定（`KIND_OUTLAWS` など）で切ってあった英名。起動のときに設定の控えから読んで足す。
_LEGACY_DISABLED = set()

TEXT_PROMPT = """あなたは RPG の語り手です。
次の世界の街「{town}」で起きた出来事を、この世界の言葉で書いてください。

# 世界
{world}

# 街「{town}」
{overview}

# 起きた出来事
{what}。
世界ごとの例: {examples}（例にすぎない。この世界と街に合う形に置き換える）

# 書くこと
- fits: この出来事がこの世界とこの街で起こりうるなら「はい」、世界観に合わないなら「いいえ」。迷ったら「はい」
- name: この世界での出来事の呼び名。12字まで
{summary_rule}
{arrive_rule}
- shop: 店に入ったときの1文。{shop_hint}
{shop_turn_rule}
- settled: 出来事が自然に収まったと耳にする1文（「〜らしい」で終える）
{quest_rule}
- rumor: よその街で聞く噂の1文（「〜らしい」で終える）。街の名前「{town}」を入れる

# 決まり
- どの文も1文、常体、60字まで
- 世界の設定のうち、住人が知らないはずのこと（秘密や真相）は書かない
- 主人公の台詞や行動は書かない
"""
TEXT_FIELDS = ("fits", "name", "summary_1", "summary_2", "summary_3", "summary_4",
               "arrive_1", "arrive_2", "arrive_3", "arrive_4", "shop", "shop_turn", "settled", "quest", "rumor")
SUMMARY_TROUBLE = "その段階のときに、この街で何が起き、誰がどう困っているかの概要を1文ずつ（遊ぶ人が一覧で読む）"
SUMMARY_GOOD = "その段階のときに、この街で何が起き、街がどうなっているかの概要を1文ずつ（遊ぶ人が一覧で読む）"
ARRIVE_RULE = "街に着いたときの情景を1文ずつ"
QUEST_TROUBLE = "- quest: この街のギルド（依頼を仲介する所）に出る、この出来事を解決する依頼の中身を1文で"
QUEST_GOOD = "- quest: 空にする（この出来事には依頼を出さない）"
SHOP_TURN_RULE = "- shop_turn: 値段の向きが途中で変わった後に店に入ったときの1文。{hint}"
SHOP_TURN_NONE = "- shop_turn: 空にする"


def stage_rule(prefix, what, kind):
    """頼み文の段ごとの欄（`summary_*` / `arrive_*`）の決まり。段の数だけ書かせ、残りは空にさせる。"""
    names = kind["stages"]
    fields = [n for n in TEXT_FIELDS if n.startswith(prefix + "_")]
    rule = "- {}: {}。{}".format(
        " / ".join(fields[:len(names)]), what, "、".join("{}は{}".format(i + 1, n) for i, n in enumerate(names)))
    if len(names) < len(fields):
        rule += "\n- {}: 空にする".format(" / ".join(fields[len(names):]))
    return rule


def arrive_rule(kind):
    return stage_rule("arrive", ARRIVE_RULE, kind)


def summary_rule(kind):
    return stage_rule("summary", SUMMARY_GOOD if incidents.is_good(kind) else SUMMARY_TROUBLE, kind)


def _store():
    """世代をまたぐ入れ物。プロセスに1つ（TECH.md §3.5。足りない鍵と型の変わった鍵を埋めるのはローダの `state.process_store`）。"""
    store = loader_state.process_store(STORE_ATTR, {
        "worlds": None, "worker": None, "rng": None, "view": None, "here": None,
        "shared": {}, "making": False})
    # 乱数は型を見ずに残す（検査が決まった値を返す物に差し替える）。無いときだけ作る
    if store["rng"] is None:
        store["rng"] = random.Random()
    return store


def disabled_keys():
    words = re.split(r"[\s,、]+", DISABLED_KINDS) if isinstance(DISABLED_KINDS, str) else []
    return {word.strip() for word in words if word.strip()} | set(_LEGACY_DISABLED)


def enabled_kinds():
    disabled = disabled_keys()
    return [kind for kind in incidents.KINDS if kind["key"] not in disabled]


def legacy_disabled(raw):
    """設定の控え（この MOD の分の辞書）から、版1 の `KIND_*` で切ってあった英名を拾う。"""
    if not isinstance(raw, dict):
        return set()
    return {name[len("KIND_"):].lower() for name, value in raw.items()
            if isinstance(name, str) and name.startswith("KIND_") and value is False}


def pattern_words(kind, pattern, goods=None):
    """値段の向きの組（`incidents.shop_patterns` の1つ）を言葉にする。"""
    parts = []
    for (target, side, _rates), sign in zip(kind["effects"], pattern):
        if not sign:
            continue
        if target is incidents.ALL:
            what = "品"
        elif target == incidents.GOODS:
            what = incidents.GOODS_NAMES.get(goods, "ある品")
        else:
            what = "・".join(incidents.GOODS_NAMES.get(name, name) for name in target)
        side_text = {"buy": "店の売る値が", "sell": "店の買い取る値が", "both": "売り買いの値が"}[side]
        parts.append("{}の{}{}".format(what, side_text, "上がる" if sign > 0 else "下がる"))
    if pattern and pattern[-1]:
        parts.append("宿代が{}".format("上がる" if pattern[-1] > 0 else "下がる"))
    return "、".join(parts)


def effect_hint(kind, goods=None):
    """プロンプトの `shop` / `shop_turn` の手掛かり `(shop の手掛かり, shop_turn の決まり)`。

    値段の向きが途中で変わる出来事（にわか景気の崩れなど）は、変わった後の1文を `shop_turn` に書かせる。
    店では、いまの段の向きに合う方を出す（`incidents.shop_field`）。
    """
    patterns = incidents.shop_patterns(kind)
    if not patterns:
        return "店の値段は動かないので、空でよい", SHOP_TURN_NONE
    first = "値段の動き（{}）の理由になる、店の様子を書く".format(pattern_words(kind, patterns[0], goods))
    if len(patterns) < 2:
        return first, SHOP_TURN_NONE
    turn = "値段の動き（{}）の理由になる、店の様子を書く".format(pattern_words(kind, patterns[1], goods))
    return first, SHOP_TURN_RULE.format(hint=turn)


# ============================================================ 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    # 出来事の表は同梱の `incidents.default.json` と `kinds\`（足した出来事）から読む（VERIFICATION.md §3.97「出来事の表」）
    mod_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    for problem in incidents.reload_kinds(mod_dir):
        write("WARN kinds: {}".format(problem))
    try:
        from instantale_modloader import config as loader_config
        raw = loader_config.load_store(os.path.dirname(os.path.dirname(mod_dir))).get(os.path.basename(mod_dir))
        _LEGACY_DISABLED.clear()
        _LEGACY_DISABLED.update(legacy_disabled(raw))
    except Exception:
        ctx.log_exc("town incidents: cannot read the old per-kind settings")
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(
            ctx, STATE_DIRNAME, default=incidents.new_bucket,
            order=incidents.order_bucket, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    rng = store["rng"]
    screen = ui.Screen(ctx, write, tag="town incidents", mark=MARK)

    def ledger(app):
        key = worlds.playthrough(app)
        return key, worlds.load(key)

    def save(key, bucket):
        """控えを書き、ほかの MOD へ答える行の写しを作り直す（錠が取れないときに窓口へ答える写し。`shared`）。"""
        worlds.save(key)
        store["shared"][key] = shared_rows(bucket)

    def same_world(app, key):
        """背景の仕事を積んだときの周回のままか（LLM を待つ間に別のセーブを読んでいないか）。"""
        return loader_state.playthrough_key(app) == key

    # ------------------------------------------------------------ 世界を読む
    def size_of(app, area_id):
        """土地の規模（小文字）。実行時の `Area.size` は読めないのでセーブ側の表から引く（ローダの `ui.area_size`）。"""
        return ui.area_size(app, area_id)

    def guild_of(area):
        """その街のギルド（施設）。無ければ None（ローダの `ui.find_guild`）。"""
        return ui.find_guild(area, GUILD_TYPE)[0]

    def has_guild(area):
        return guild_of(area) is not None

    def guide_line(app, event):
        """様子の1行に添えるギルドへの案内。依頼がもう掲示板に出ていれば空（くどくしない）。"""
        if not GUIDE_NOTICE or event is None or event.get("quest") or incidents.is_good(event):
            return ""
        return t(GUIDE_TEXT, guild=guild_name(app, event.get("area")))

    def guild_name(app, area_id=None):
        """その街（省けばいまいる街）のギルドの名前。引けなければ「ギルド」。"""
        area = (ui.world_areas(app) or {}).get(str(here_id(app) if area_id is None else area_id))
        return (ui.facility_name(app, guild_of(area)) if area is not None else "") or t(GUILD_FALLBACK)

    def towns(app):
        """起きる候補の街 `[(id, 名前, 規模)]`。訪れたことがあり、ギルドのある街。

        滞在の記録が読めないときは、訪れたかどうかで絞らない（出来事が1つも起きなくなるのを避ける）。
        """
        visited = ui.visited_area_ids(app)
        if visited is None and not store.get("visits_unread"):
            store["visits_unread"] = True
            write("WARN towns: the stay records could not be read; every town with a guild is a candidate")
        rows = []
        for area_id, area in sorted((ui.world_areas(app) or {}).items(),
                                    key=lambda item: ui.id_sort_key(item[0])):
            size = size_of(app, area_id)
            if size not in SIZES or not has_guild(area):
                continue
            if visited is not None and str(area_id) not in visited:
                continue
            rows.append((str(area_id), getattr(area, "name", "") or "", size))
        return rows

    def here_id(app):
        return ui.area_id_of(ui.current_area(app))

    def area_overview(app, area_id):
        area = (ui.world_areas(app) or {}).get(str(area_id))
        descriptions = getattr(area, "descriptions", None)
        text = descriptions.get("overview") if isinstance(descriptions, dict) else None
        return text.strip() if isinstance(text, str) and text.strip() else "（不明）"

    def lang():
        """表の文と、ゲームのプロンプトへ足す文の言語（ローダの `llm.prompt_language`。日本語は原文の表）。"""
        return llm.prompt_language()

    def stage_name(event, code=None):
        """いまの段の名前の、言語 `code`（省けば今の言語）の形（控えに書く名前は `incidents.stage_name` の原文のまま）。"""
        return incidents.stage_label(event, code or lang())

    def name_of(event, code=None):
        return incidents.text_of(event, "name", code or lang())

    def name_limit(code=None):
        """呼び名をプロンプトに入れるときの上限（言語 `code`。省けば今のプロンプトの言語。表に無い言語は英語の値）。"""
        return t.pick(NAME_CHARS_BY_LANGUAGE, _lang=code or lang())

    def line_limit(code=None):
        """文をプロンプトに入れるときの上限（`name_limit` と同じ引き方）。"""
        return t.pick(LINE_CHARS_BY_LANGUAGE, _lang=code or lang())

    def prompt_name(event, code=None):
        """プロンプトに入れる呼び名。控えと画面は全文のまま、入れるときだけ上限で切る。"""
        return frames.short(name_of(event, code), name_limit(code))

    def prompt_line(text, code=None):
        """プロンプトに入れる文（情景・噂・依頼の中身）。入れるときだけ上限で切る。"""
        return frames.short(text, line_limit(code))

    def claims_by_quest(app):
        """ほかの冒険者が狙っている・片付けた依頼 `{依頼 id: {"state", "by"}}`（窓口 `quest_claims`）。"""
        found = {}
        for row in quest_claims.claims(app):
            if row["quest"] not in found or row.get("state") == quest_claims.DONE:
                found[row["quest"]] = {"state": row.get("state"), "by": row.get("by") or ""}
        return found

    def quest_status(app, quest_id):
        """依頼の状態。依頼が無ければ None（呼ぶ側は「消された」と読む。状態の読みはローダの `ui.quest_status`）。"""
        return ui.quest_status(ui.quest_of(app, str(quest_id)) if quest_id else None)

    def quest_title(app, quest_id):
        return ui.quest_value(ui.quest_of(app, str(quest_id)), "quest_title", "") or ""

    def busy(app):
        """手が空いていない理由（最初の1つ）。依頼の最中も忙しいとみなす（ローダの `ui.busy_flags`）。

        旗の表は自前の4つのまま（自由入力の最中と会話の中の行動の最中には止めない。前からの動き）。
        """
        return (ui.busy_flags(app, flags=BUSY_FLAGS, on_quest=True) or [None])[0]

    def say_when_idle(app, lines, tag):
        lines = [line for line in lines if line]
        if lines:
            screen.when_idle(app, lambda: [screen.say(app, line) for line in lines],
                             cancel_if=lambda: busy(app), proceed_on_timeout=True,
                             tag="town incidents " + tag)

    # ------------------------------------------------------------ 文を書かせる
    def text_messages(app, event, kind):
        shop_hint, shop_turn_rule = effect_hint(kind, event.get("goods"))
        prompt = TEXT_PROMPT.format(
            town=event.get("area_name") or "その街", world=ui.world_overview(app) or "（不明）",
            overview=area_overview(app, event.get("area")), what=kind["what"],
            examples=kind["examples"], shop_hint=shop_hint, shop_turn_rule=shop_turn_rule,
            summary_rule=summary_rule(kind),
            arrive_rule=arrive_rule(kind),
            quest_rule=QUEST_GOOD if incidents.is_good(kind) else QUEST_TROUBLE)
        # 指示は日本語のまま、書かせる言語と長さだけ世界の言語に合わせる（TECH.md §5.3）。
        # 長さの句の英語の行も日本語の句で原文の訳ではないので、`lang/` に置かず表のまま引く（表に無い言語は英語の値）
        lengths = t.pick(PROMPT_LENGTHS, _lang=llm.prompt_language())
        if lengths and lengths != PROMPT_LENGTHS["ja"]:
            for old, new in zip(PROMPT_LENGTHS["ja"], lengths):
                prompt = prompt.replace(old, new)
        return llm.add_language_rule([{"role": "user", "content": prompt}])

    def keep_line(value, limit):
        """LLM の答えの1欄を控えに書く形にする（空白・改行を畳む）。空なら空文字。

        上限を超えた欄も捨てずに残す（英語の答えが上限を超えて捨てられ、表の文に替わっていたため）。
        `limit` は暴走よけの上限で、超えた分だけ切る（`KEEP_TIMES`）。
        """
        return frames.short(value if isinstance(value, str) else str(value or ""), limit, collapse=True)

    def write_text(job):
        """背景で文を書かせ、出来事を始める。合わないと言われたら別の種類で書かせ直す。"""
        app, key, event_id = job["app"], job["key"], job["event"]
        answer = None
        for _attempt in range(FIT_TRIES + 1):
            if not same_world(app, key):
                # 別の世界を読み込んだ。その世界の材料で書かせない（答え待ちのまま残し、読み込み直したときに頼み直す）
                write("text: #{} left pending (another save was loaded)".format(event_id))
                return
            with worlds.lock:
                bucket = worlds.load(key)
                event = incidents.event_by_id(bucket, event_id)
                if event is None or event.get("status") != incidents.PENDING:
                    return
                kind = incidents.KIND_BY_KEY.get(event.get("kind"))
                if kind is None:
                    retire(bucket, event, ui.game_day(app))
                    save(key, bucket)
                    return
                messages = text_messages(app, event, kind)
            answer = ask_text(messages)
            if not same_world(app, key):
                write("text: #{} left pending (another save was loaded)".format(event_id))
                return
            if answer is None:
                break                       # LLM が使えない。表の文で始める
            raw_fits = str(answer.get("fits") or "").strip().rstrip("。")
            if llm.prompt_language() == "en":
                raw_fits = raw_fits.rstrip(".!").strip()      # 英語の答え（"No."）も読む
            fits = llm.truthy(raw_fits) if raw_fits else True      # 空は「合う」（迷ったら はい の頼み方）
            if fits or not FIT_CHECK:
                break
            with worlds.lock:
                bucket = worlds.load(key)
                event = incidents.event_by_id(bucket, event_id)
                if event is None:
                    return
                other = incidents.pick_kind(rng, enabled_kinds(), size_of(app, event.get("area")),
                                            SIZE_WEIGHTING, exclude=event.get("tries") or ())
                write("text: {} does not fit the world for {} ({})".format(
                    kind["key"], event.get("area_name"), "retry with " + other["key"]
                    if other and len(event.get("tries") or ()) <= FIT_TRIES else "dropped"))
                if other is None or len(event.get("tries") or ()) > FIT_TRIES:
                    incidents.drop(bucket, event)
                    save(key, bucket)
                    return
                incidents.change_kind(event, other, rng)
                save(key, bucket)
            answer = None
        activate(app, key, event_id, answer)

    def ask_text(messages):
        if not USE_LLM:
            return None
        structure = llm.create_structure(ctx, "TownIncidentText", {
            name: (str, ...) for name in TEXT_FIELDS}, label="town incidents")
        if structure is None:
            return None
        raw = llm.ask(ctx, MANAGER_TEXT, messages, timeout=TEXT_TIMEOUT, structure=structure,
                      label="town incidents", write=write)
        return raw if isinstance(raw, dict) else None

    def activate(app, key, event_id, answer):
        with worlds.lock:
            bucket = worlds.load(key)
            event = incidents.event_by_id(bucket, event_id)
            if event is None or event.get("status") != incidents.PENDING:
                return
            text = {}
            if isinstance(answer, dict):
                for name in incidents.TEXT_KEYS:
                    limit = (name_limit() if name == "name" else line_limit()) * KEEP_TIMES
                    line = keep_line(answer.get(name), limit)
                    if line:
                        text[name] = line
            event["text"] = text
            event["status"] = incidents.ACTIVE
            save(key, bucket)
            write("start: {} #{} {} at {} ({}) stage 1 day {} text {}".format(
                event.get("kind"), event_id, name_of(event), event.get("area_name"),
                event.get("area"), event.get("started"), "llm" if text else "table"))
            hudicons.notify(ICON_KEY, playthrough=key)  # 左下の MOD 用のボタンと一覧の行に印（一覧の行を押すと消える）
            here = same_world(app, key) and here_id(app) == event.get("area")
            line = incidents.arrive_text(event, lang()) if here else ""
            guide = guide_line(app, event) if here else ""
        prices.refresh("town incidents start")
        if line and ARRIVAL_NOTICE:
            # 移動で日を送った先で始まると、着いたときの知らせ（area_arrival）がこの後に同じ様子の1行を出していた
            store["start_told"] = (key, event_id, event.get("started"))
            say_when_idle(app, [OUTBREAK_TEXT.format(line=line), guide], "start")

    worker = store["worker"] = jobs.rebind(
        store["worker"]
        or jobs.Worker(ctx, write_text, name="town_incidents", label="town incidents",
                       key=lambda job: (job["key"], job["event"])),
        ctx, write_text, write)

    def ask_later(app, key, event_id):
        worker.enqueue({"app": app, "key": key, "event": event_id})

    # ------------------------------------------------------------ 日数が進んだ
    def check_rival(app, bucket, day):
        """ほかの冒険者が片付けた依頼（窓口 `quest_claims` の DONE）の出来事を終える。`[(出来事, 片付けた人)]`。"""
        done_rows = {row["quest"]: row for row in quest_claims.claims(app, quest_claims.DONE)}
        if not done_rows:
            return []
        done = []
        for event in incidents.events_of(bucket, incidents.ACTIVE):
            quest = event.get("quest")
            row = done_rows.get(str(quest)) if quest else None
            if row is None:
                continue
            by = row.get("by") or ""
            # 名前は終えたときのものを残す（後で片付ける人が替わっても、終わった欄はこの名前で書く）
            incidents.end(bucket, event, day, incidents.END_RIVAL, REST_DAYS, by_name=by)
            # 依頼は世界から片付ける（自然に収まったときと同じ。片付けた側の MOD を外しても掲示板に戻らない）
            if quest_status(app, quest) != COMPLETED:
                bucket.setdefault("cleanup", []).append(str(quest))
            write("end: #{} {} at {} was taken by {} ({}, quest {})".format(
                event.get("id"), name_of(event), event.get("area_name"), by or "someone",
                row.get("owner"), quest))
            done.append((event, by))
        return done

    def urgent_rows(bucket):
        rows = []
        for event in incidents.events_of(bucket, incidents.ACTIVE):
            quest = event.get("quest")
            if quest and not incidents.is_good(event):
                rows.append({"quest": str(quest), "area": str(event.get("area")),
                             "kind": t(URGENT_KIND),
                             "why": "{}（{}）".format(name_of(event), stage_name(event)),
                             "note": t(URGENT_NOTE if int(event.get("stage") or 1) < incidents.last_stage(event) else URGENT_LAST)})
        return rows

    def shared_rows(bucket):
        """ほかの MOD へ窓口で答える行。

        `urgent` は急ぎの依頼、`reserved` は頼みを引き受けた進行中の依頼（ほかの冒険者に片付けさせない）、
        `held` は頼みごとの相手（会話から別の依頼を作らせない）。
        """
        reserved, held = [], []
        for event in incidents.events_of(bucket, incidents.ACTIVE):
            taken = incidents.taken_of(event)
            if taken is not None and event.get("quest"):
                reserved.append(str(event["quest"]))
            held += [taken["npc"]] if taken is not None else [
                row["npc"] for row in incidents.pleas_of(event) if incidents.open_plea(event, row.get("npc"))]
        return {"urgent": urgent_rows(bucket), "reserved": reserved, "held": held}

    def shared(app, name):
        """ほかの MOD へ答える行（`shared_rows` の1つ）。

        錠を待たない（ほかの MOD が自分の錠を持ったまま窓口に聞きに来る。窓口の決まり）。待たずに取れたとき
        （ほかのスレッドが控えを書いていない・このスレッドが持っている）だけ控えを読む。取れなければ、
        控えを書くたびに作る写し（`save`）で答える（別のスレッドと錠を逆の順に取り合って固まらないように）。
        """
        key = loader_state.playthrough_key(app)
        if worlds.lock.acquire(blocking=False):
            try:
                store["shared"][key] = shared_rows(worlds.load(key))
            finally:
                worlds.lock.release()
        rows = (store["shared"].get(key) or {}).get(name) or []
        return [dict(row) if isinstance(row, dict) else row for row in rows]

    # 困り事の依頼は放っておくと段階が進むので、ほかの冒険者に先に狙わせる。
    # 頼みを引き受けた依頼は、主人公だけのものにする
    quest_claims.declare_urgent(OWNER, ctx, lambda app: shared(app, "urgent"))
    quest_claims.declare_reserved(OWNER, ctx, lambda app: shared(app, "reserved"))
    quest_clients.hold(OWNER, ctx, lambda app, npc_id: "a plea about a town incident"
                       if npc_id in shared(app, "held") else None)

    def retire(bucket, event, day):
        """表から消した出来事（`kinds\\` のファイルを消した）。種類の中身が無いので続けられない。

        進行中なら自然に収まった扱いで終え、依頼は片付ける。文を書かせる前なら捨てる
        （VERIFICATION.md §3.97「出来事の表」）。
        """
        if event.get("status") == incidents.PENDING:
            incidents.drop(bucket, event)
            write("retire: dropped pending #{} ({} is no longer in the table)".format(
                event.get("id"), event.get("kind")))
            return
        incidents.end(bucket, event, day, incidents.END_NATURAL, REST_DAYS)
        event.setdefault("told", {})["settled"] = True      # 種類の文が無いので「収まった」は知らせない
        if event.get("quest"):
            bucket.setdefault("cleanup", []).append(str(event["quest"]))
        write("retire: ended #{} ({} is no longer in the table)".format(event.get("id"), event.get("kind")))

    held_back = {"noted": None}

    def retire_unknown(bucket, day):
        """表に無い種類の出来事を片付ける。片付けたら真。

        表のどれかが読めなかった起動では片付けない。読めないだけで進行中の出来事と依頼を終わらせると、
        控えに書かれて、表を直しても戻らない。
        """
        gone = [event for event in incidents.events_of(bucket)
                if event.get("status") in (incidents.PENDING, incidents.ACTIVE) and not incidents.known(event)]
        if gone and incidents.UNREADABLE:
            noted = tuple(incidents.UNREADABLE)
            if held_back["noted"] != noted:
                held_back["noted"] = noted
                write("WARN retire: kept {} event(s) not in the table, because some table file(s) "
                      "could not be read: {}".format(len(gone), ", ".join(os.path.basename(p) for p in noted)))
            return False
        for event in gone:
            retire(bucket, event, day)
        return bool(gone)

    def clean_up(app, bucket):
        """自然に収まった出来事の依頼を世界から片付ける。受けている最中なら次の機会へ回す。"""
        left = []
        for quest_id in list(bucket.get("cleanup") or []):
            status = quest_status(app, quest_id)
            if status is None or status == COMPLETED:
                continue                    # もう無い／プレイヤーが片付けた（手柄として残す）
            gone = ui.remove_quest(app, quest_id)
            if gone:
                write("cleanup: removed quest {} from {}".format(quest_id, gone))
            else:
                left.append(str(quest_id))
        bucket["cleanup"] = left

    def tick(app):
        day = ui.game_day(app)
        if day is None:
            return
        lines = []
        refresh = False
        with worlds.lock:
            key, bucket = ledger(app)
            refresh = retire_unknown(bucket, day)
            for event, by in check_rival(app, bucket, day):
                refresh = True
                if here_id(app) == event.get("area"):
                    lines.append(t(RIVAL_SOLVED_TEXT, town=event.get("area_name"), name=name_of(event),
                                   rival=by or t(SOMEONE_TEXT)))
            for event, what, stage in incidents.advance(
                    bucket, day, stage_days=STAGE_DAYS, settle_days=SETTLE_DAYS,
                    steps_per_elapse=STEPS_PER_ELAPSE, rest_days=REST_DAYS):
                refresh = True
                if what == "stage":
                    write("stage: #{} {} at {} -> {} day {}".format(
                        event.get("id"), name_of(event), event.get("area_name"), stage, day))
                    hudicons.notify(ICON_KEY, playthrough=key)
                else:
                    write("end: #{} {} at {} settled by itself day {}".format(
                        event.get("id"), name_of(event), event.get("area_name"), day))
                    if here_id(app) == event.get("area"):
                        # その街に居るならその場で知らせる（着いたときの知らせは土地を移るまで出ない）
                        event.setdefault("told", {})["settled"] = True
                        if ARRIVAL_NOTICE:
                            lines.append(incidents.text_of(event, "settled", lang()))
                    if event.get("quest") and quest_status(app, event["quest"]) != COMPLETED:
                        bucket.setdefault("cleanup", []).append(str(event["quest"]))
            clean_up(app, bucket)
            new = incidents.roll(
                bucket, day, towns(app), rng, enabled_kinds(), chance_percent=ROLL_PERCENT,
                interval_days=ROLL_DAYS, max_active=MAX_ACTIVE, by_size=SIZE_WEIGHTING,
                spread_days=ROLL_SPREAD_DAYS)
            if new is not None:
                write("roll: {} at {} ({}) day {}; asking for the text".format(
                    new.get("kind"), new.get("area_name"), new.get("area"), day))
            save(key, bucket)
        if new is not None:
            ask_later(app, key, new["id"])
        if refresh:
            prices.refresh("town incidents")
        say_when_idle(app, lines, "tick")

    # ------------------------------------------------------------ 値段
    def live_here(app):
        if app is None:
            return None
        try:
            with worlds.lock:
                _key, bucket = ledger(app)
                return incidents.live_in(bucket, here_id(app))
        except Exception:
            ctx.log_exc("town incidents: cannot read the ledger")
            return None

    def price_layer(item, key, price):
        event = live_here(ui.find_app())
        if event is None:
            return None
        field, attributes = prices.read_item(item)
        category = incidents.category_of(field("item_type"), attributes.get("item_detail"))
        rate = incidents.price_rate(event, category, key, PRICE_STRENGTH_PERCENT)
        return incidents.scaled(price, rate)

    def inn_layer(app, quality, price):
        event = live_here(app)
        if event is None:
            return None
        return incidents.scaled(price, incidents.inn_rate(event, PRICE_STRENGTH_PERCENT))

    prices.install(ctx, write)
    prices.adjust(OWNER, price_layer, temporary=True, write=write, note=lambda _item, _key: t(PRICE_NOTE))
    prices.adjust_inn(OWNER, inn_layer, write=write)
    prices.install_inn(ctx, write)

    # ------------------------------------------------------------ 会話と情景
    def notes(info):
        app = info.get("app") or ui.find_app()
        if app is None:
            return None
        here = here_id(app)
        with worlds.lock:
            _key, bucket = ledger(app)
            local = incidents.live_in(bucket, here)
            rumors = [event for event in incidents.events_of(bucket, incidents.ACTIVE)
                      if str(event.get("area")) != here
                      and (event.get("stage") or 1) >= RUMOR_STAGE][:RUMOR_LIMIT]
        lines = []
        # 会話の文脈はゲームのプロンプトの言語の文（`lang/`。表に無い言語は英語）。
        # 言語はローダが渡すリクエストの言語（送り口のモジュールの言語）。無ければ今のプロンプトの言語。
        # LLM が書いた文は控えに全文があり、ここで言語ごとの上限で切る（`prompt_name` / `prompt_line`）
        code = info.get("lang") or lang()
        if local is not None:
            lines.append(t(LOCAL_NOTE, _lang=code,
                           name=prompt_name(local, code), stage=stage_name(local, code),
                           line=prompt_line(incidents.arrive_text(local, code), code)))
        for event in rumors:
            lines.append(t(RUMOR_NOTE, _lang=code,
                           line=prompt_line(incidents.text_of(event, "rumor", code), code)))
        plea = env.notes(app, str(info.get("npc_id") or ""), code)
        if plea:
            lines.append(plea)              # いまの会話の用件なので最後に置く
        return "\n".join(lines) or None

    modnpc.install(ctx, write=write)
    modnpc.register(OWNER, modnpc.ANY, notes=notes, write=write)

    # 言語別のモジュールの同じ関数にも当てる（`llm.wrap_prompt`。TECH.md §5.3）
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:narrator", required=False)
    def narrator(orig, *args, **kwargs):
        """`player_profile`（第3引数）にこの土地の情勢を素材として足す（`317_` と同じ形）。"""
        # 組み直すのは引数だけ。orig は try の外で1回だけ呼ぶ（orig 自身の例外で推論を二度走らせない）。
        call_args, call_kwargs = args, kwargs
        try:
            event = live_here(ui.find_app())
            if event is not None:
                addition = t(PROFILE_NOTE, _lang=lang(), name=prompt_name(event), stage=stage_name(event),
                             line=prompt_line(incidents.arrive_text(event, lang())))
                # 位置でもキーワードでも来うる（来た側に合わせて差し替える。frames.arg / replace_arg）
                profile = frames.arg(args, kwargs, "player_profile", 2)
                if isinstance(profile, str):
                    call_args, call_kwargs, _done = frames.replace_arg(
                        args, kwargs, "player_profile", 2, profile.rstrip() + "\n\n" + addition)
        except Exception:
            ctx.log_exc("town incidents: cannot add the situation to the narration")
            call_args, call_kwargs = args, kwargs
        return orig(*call_args, **call_kwargs)

    # ------------------------------------------------------------ 依頼
    def needs_quest(app, event):
        if incidents.is_good(event):
            return False                    # 良い出来事は依頼を作らない
        quest = event.get("quest")
        if not quest:
            return True
        status = quest_status(app, quest)
        if status is None:
            return True                     # 消された（他の MOD・エディタ）。作り直す
        return False

    def quest_words(event, code):
        """`(何が起きているか, 解決の依頼の中身)`。プロンプトに入れる言語 `code` の文で、中身は上限で切る。

        文の終わりの句点は、切る前に外す（言語 `code` の句点と「。」）。表から消した出来事では使わない。
        """
        kind = incidents.KIND_BY_KEY[event.get("kind")]
        if code == "ja":
            what, quest = kind["what"], incidents.text_of(event, "quest")
        else:
            what, quest = incidents.localized(kind, code)["what"], incidents.text_of(event, "quest", code)
        return what, prompt_line(quest.rstrip("。").rstrip(t(PERIOD, _ctx="文の終わり", _lang=code)))

    def make_quest(app, event_id):
        """この街の掲示板に、出来事を片付ける依頼を1つ作らせる。作れたら id。

        作っている間に届いた2つめは作らずに捨てる。
        """
        with worlds.lock:
            if store["making"]:
                write("quest: #{} is already being made".format(event_id))
                return None
            store["making"] = True
        try:
            return _make_quest(app, event_id)
        finally:
            store["making"] = False

    def _make_quest(app, event_id):
        with worlds.lock:
            key, bucket = ledger(app)
            event = incidents.event_by_id(bucket, event_id)
            if event is None:
                return None
            if incidents.KIND_BY_KEY.get(event.get("kind")) is None:
                return None                 # 表から消した出来事（次の日数送りで片付く）
            # 依頼の生成の頼みはゲームのプロンプトの言語の文（`lang/`。表に無い言語は英語）
            code = lang()
            what, quest = quest_words(event, code)
            brief = t(BRIEF, _lang=code, name=prompt_name(event), stage=stage_name(event), what=what, quest=quest)
        # 生成に出来事の説明を足す（ローダの窓口。TECH.md §3.3.30）。
        quest_id = quest_generation.make(app, OWNER, ctx, brief=brief, tag="quest", write=write)
        if quest_id is None:
            write("quest: no quest was generated for #{}".format(event_id))
            return None
        with worlds.lock:
            key, bucket = ledger(app)
            event = incidents.event_by_id(bucket, event_id)
            if event is None or event.get("status") != incidents.ACTIVE:
                # 作っている間に出来事が終わった。片付ける相手の居ない依頼を掲示板に残さない
                bucket.setdefault("cleanup", []).append(str(quest_id))
                clean_up(app, bucket)
                save(key, bucket)
                write("quest: #{} ended while its quest was being made".format(event_id))
                return None
            event["quest"], event["quest_title"] = quest_id, quest_title(app, quest_id)
            save(key, bucket)
        write("quest: made {} {!r} for #{}".format(
            quest_id, ui.quest_value(ui.quest_of(app, quest_id), "quest_title", ""), event_id))
        return quest_id

    def plan_quest(app):
        """掲示板を開いた（ローダの窓口 `quest_generation.on_board`）。この街の出来事の依頼がまだ無ければ、作らせる関数を返す。

        待機表示・重なった押下の捨て方・開き直しは窓口が受け持つ。
        """
        day = ui.game_day(app)
        if day is None:
            return None
        with worlds.lock:
            key, bucket = ledger(app)
            for event, _by in check_rival(app, bucket, day):
                pass
            save(key, bucket)
            event = incidents.live_in(bucket, here_id(app))
            if event is None or not needs_quest(app, event):
                return None
            target, name = event.get("id"), name_of(event)
        return lambda: t(BOARD_TEXT, name=name) if make_quest(app, target) is not None else None

    quest_generation.on_board(OWNER, ctx, plan_quest, write=write)

    def quest_end_after(call):
        """依頼から帰った。出来事の依頼を片付けていれば、その出来事は終わる（ローダの窓口 `quest_ends`）。"""
        app, quest_id = call.app, call.quest_id
        if quest_id is None or quest_status(app, quest_id) != COMPLETED:
            return
        lines = []
        with worlds.lock:
            key, bucket = ledger(app)
            day = ui.game_day(app)
            for event in incidents.events_of(bucket, incidents.ACTIVE):
                if str(event.get("quest")) == str(quest_id):
                    incidents.end(bucket, event, day, incidents.END_PLAYER, REST_DAYS)
                    write("end: #{} {} at {} was solved by the player (quest {})".format(
                        event.get("id"), name_of(event), event.get("area_name"), quest_id))
                    lines.append(t(SOLVED_TEXT, town=event.get("area_name"), name=name_of(event)))
            bucket["cleanup"] = [qid for qid in bucket.get("cleanup") or []
                                 if str(qid) != str(quest_id)]
            save(key, bucket)
        if lines:
            prices.refresh("town incidents solved")
            say_when_idle(app, lines, "solved")

    quest_ends.on(OWNER, ctx, after=quest_end_after, write=write)

    def after_days(call):
        """日が進んだ後に見回る。日数の進め方には触らない（ローダの日数の関所 `durations.on_days`）。

        例外は窓口が記録する（TECH.md §3.3.21）。
        """
        tick(call.app)

    durations.on_days(OWNER, ctx, after=after_days, write=write)

    # ------------------------------------------------------------ ほかの MOD から読む・動かす
    def current_for(app, area_id):
        """その街でいま効いている出来事（ローダの窓口 `town_events`。TECH.md §3.3.32）。"""
        with worlds.lock:
            _key, bucket = ledger(app)
            event = incidents.live_in(bucket, area_id)
            if event is None:
                return None
            return {"name": name_of(event), "kind": event.get("kind"),
                    "good": incidents.is_good(event), "stage": event.get("stage"),
                    "last_stage": incidents.last_stage(event), "tone": incidents.stage_tone(event)}

    def nudged(app, area_id, steps, by):
        """街での行動（人手を出した・裏の仕事をした）で、その街の出来事の段を動かす（窓口 `town_events`）。"""
        lines = []
        with worlds.lock:
            key, bucket = ledger(app)
            event = incidents.live_in(bucket, area_id)
            if event is None:
                return None
            day = ui.game_day(app)
            before = event.get("stage")
            what = incidents.nudge(bucket, event, day, steps, REST_DAYS)
            write("nudge: #{} {} at {} by {!r} steps={} -> {} (stage {} -> {}) day {}".format(
                event.get("id"), name_of(event), event.get("area_name"), by, steps, what,
                before, event.get("stage"), day))
            if what == "ended":
                event.setdefault("told", {})["settled"] = True
                lines.append(t(SOLVED_TEXT, town=event.get("area_name"), name=name_of(event)))
                if event.get("quest") and quest_status(app, event["quest"]) != COMPLETED:
                    bucket.setdefault("cleanup", []).append(str(event["quest"]))
                clean_up(app, bucket)
            elif what == "stage" and not incidents.is_good(event):
                # 文は困り事の向き（収まる・悪くなる）で書いてある。良い出来事の段の動きは知らせない
                template = EASED_TEXT if steps < 0 else WORSENED_TEXT
                lines.append(t(template, town=event.get("area_name"), name=name_of(event)))
            if what != "held":
                hudicons.notify(ICON_KEY, playthrough=key)
            save(key, bucket)
            result = {"name": name_of(event), "stage": event.get("stage"), "ended": what == "ended"}
        if what != "held":
            prices.refresh("town incidents nudged")
        say_when_idle(app, lines, "nudge")
        return result

    town_events.declare_current(OWNER, ctx, current_for)
    town_events.on_nudge(OWNER, ctx, nudged)

    # ------------------------------------------------------------ 着いた・店に入った
    def area_arrival(call):
        """街に着いた後（ローダの窓口 `arrivals`。TECH.md §3.3.21）。例外は窓口が記録する。"""
        app = call.app
        here = here_id(app)
        if store.get("here") != here:
            store["here"] = here
            prices.refresh("town incidents arrival")
        lines = []
        with worlds.lock:
            key, bucket = ledger(app)
            event = incidents.live_in(bucket, here)
            told, store["start_told"] = store.get("start_told"), None
            if event is not None and told == (key, event.get("id"), ui.game_day(app)) \
                    and event.get("started") == told[2]:
                # 着いた日に始まった出来事は、始まったときにもう同じ1行を出した（write_text）
                write("arrival: #{} was told when it started today".format(event.get("id")))
            elif event is not None and ARRIVAL_NOTICE:
                lines.append(incidents.arrive_text(event, lang()))
                lines.append(guide_line(app, event))
            for ended in incidents.events_of(bucket, incidents.ENDED):
                if str(ended.get("area")) == here and ended.get("end_by") == incidents.END_NATURAL \
                        and not (ended.get("told") or {}).get("settled"):
                    ended.setdefault("told", {})["settled"] = True
                    if ARRIVAL_NOTICE:
                        lines.append(incidents.text_of(ended, "settled", lang()))
            save(key, bucket)
        say_when_idle(app, lines, "arrival")

    arrivals.on(OWNER, ctx, (arrivals.AREA,), after=area_arrival, write=write)

    def shop_enter(call):
        """売買を押した（ローダの窓口 `shopping` の `ENTER` の前。ワーカースレッドなので1行は `screen.schedule` で積む）。

        例外は窓口が記録する。
        """
        app = call.app
        event = live_here(app)
        if SHOP_NOTICE and event is not None:
            # いまの段で値段が動いていなければ出さない（強さ 0% のときも）。向きが変わる出来事は段の向きで選ぶ
            line = incidents.shop_text(event, PRICE_STRENGTH_PERCENT, lang())
            if line:
                screen.schedule(lambda: screen.say(app, line))

    shopping.on(OWNER, ctx, (shopping.ENTER,), before=shop_enter, write=write)

    # ------------------------------------------------------------ 状況を見る窓
    def view_model(app):
        day = ui.game_day(app)
        with worlds.lock:
            _key, bucket = ledger(app)
            events = [dict(event) for event in incidents.events_of(bucket)]
        claims = claims_by_quest(app)
        areas = ui.world_areas(app) or {}
        guilds = {}
        for event in events:
            area = areas.get(str(event.get("area")))
            name = ui.facility_name(app, guild_of(area)) if area is not None else ""
            if name:
                guilds[str(event.get("area"))] = name
        here = here_id(app)
        model = incidents.view_model(events, day, claims, stage_days=STAGE_DAYS, guild_names=guilds,
                                     settle_days=SETTLE_DAYS, ended_days=ENDED_SHOWN_DAYS,
                                     in_words=(WINDOW_DAYS == incidents.DAYS_VAGUE),
                                     quest_status=lambda qid: quest_status(app, qid),
                                     effects=WINDOW_EFFECTS, strength_percent=PRICE_STRENGTH_PERCENT,
                                     here=here,
                                     quest_title=lambda qid: ui.quest_value(ui.quest_of(app, str(qid)),
                                                                            "quest_title", None),
                                     words=window.view_words(), term=window.table_word, lang=lang())
        area = areas.get(str(here)) if here is not None else None
        model["here_name"] = str(getattr(area, "name", "") or "") if area is not None else ""
        return model

    # 画面は1枚だけ持ち、もう一度押したら閉じる（ローダの `panels.Toggle`。置き場は `sys` の入れ物の "view"）。
    view = panels.Toggle(store, "view", log_exc=lambda text: ctx.log_exc("town incidents: " + text))

    def open_view(app, on_dismiss):
        return window.open_window(app, view_model(app), write=write, on_dismiss=on_dismiss)

    # 絵のパスは apply() の間に組む（`ctx.mod_dir` はフックの中では読めない）。
    icon_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    hudicons.add(ctx, ICON_KEY, view.on_press(open_view), order=ICON_ORDER, label=lambda: t(VIEW_TITLE),
                 images=tuple(os.path.join(icon_dir, name) for name in ICON_FILES), write=write)

    # ------------------------------------------------------------ ロードの突き合わせ
    def reconcile(app):
        day = ui.game_day(app)
        with worlds.lock:
            key, bucket = ledger(app)
            if incidents.rewind(bucket, day, rest_days=REST_DAYS,
                                roll_gap=ROLL_DAYS + ROLL_SPREAD_DAYS):
                worlds.hold(key)        # 見ただけで元のセーブに戻せるように、書くのは次のゲームの保存のとき
                write("reconcile: forgot what happened after day {} (older save)".format(day))
            if retire_unknown(bucket, day):
                clean_up(app, bucket)
            for event in incidents.events_of(bucket, incidents.ACTIVE):
                quest = event.get("quest")
                # 依頼を作る前のセーブを読んだ。残した id はゲームが別の依頼に振るので、題も見て、違えば忘れる
                if quest and (quest_status(app, quest) is None
                              or event.setdefault("quest_title", quest_title(app, quest)) != quest_title(app, quest)):
                    worlds.hold(key)
                    write("reconcile: #{} lost its quest {}".format(event.get("id"), quest))
                    quest = event["quest"] = event["quest_title"] = None
                # 引き受けた日の、引き受ける前のセーブを読んだ。引き受けていないことにする
                if quest is None and incidents.forget_taken(event):
                    worlds.hold(key)
                    write("reconcile: #{} has no quest for the accepted plea; forgot it".format(event.get("id")))
            save(key, bucket)
            pending = [event["id"] for event in incidents.events_of(bucket, incidents.PENDING)]
        for event_id in pending:
            ask_later(app, key, event_id)       # 文を書き終える前に閉じた。もう一度頼む
        store["here"] = here_id(app)
        prices.refresh("town incidents load")

    def on_load(call):
        worlds.forget()

    loads.on(OWNER, ctx, LOAD_KINDS, after=on_load, write=write)

    def settled(call):
        """ロードの後、人物が揃った最初の選択肢の組み直しで1回だけ突き合わせる（ローダの `loads.on_settled`）。

        揃ったかの判断（人物が2人以上・会話の相手が人物に居る）と1回だけの印はローダが持つ。例外は窓口が記録する。
        """
        reconcile(call.app)

    loads.on_settled(OWNER, ctx, settled, kinds=LOAD_KINDS, write=write)

    def offer(app, view):
        """掲示板で出来事の依頼のボタンに印を付け、頼んできた人物との会話に答えの選択肢を出す。

        窓口 `choices` の `offer`。組み直しのたびに呼ばれる。ゲームのボタンは書き換えず、同じ spec の写し（`replace`）を出す。押下はゲームへ流す（`on_press` 無し）。
        """
        rows = [(entry, ui.spec_args(entry)) for entry in view.buttons
                if ui.spec_cls_name(entry) == QUEST_CHOICE_CLS]
        if not rows:
            return env.offer(app, view)
        with worlds.lock:
            _key, bucket = ledger(app)
            ours = {str(event.get("quest")) for event in incidents.events_of(bucket)
                    if event.get("quest") and not incidents.is_good(event)}
        out = []
        mark = t(QUEST_MARK)
        for entry, args in rows:
            # ストーリークエストは街の依頼と id が重なる（GAME.md §2.9）
            quest_id = str(args[1]) if isinstance(args, (list, tuple)) and len(args) >= 2 \
                and args[0] == SETTLEMENT_QUEST else None
            text = entry.get("text") or ""
            # 付いているかは原文と今の言語の印の両方で見る（言語を替える前に付けた印にも重ねない）
            if quest_id in ours and not text.endswith((QUEST_MARK, mark)):
                out.append(choices.Choice(text + mark, base=entry, replace=True))
        return out or None

    choices.provide(ctx, screen, offer=offer)

    # ------------------------------------------------------------ 街の人の頼み
    # `env` に `offer` / `notes` を置く（上の関数は、呼ばれたときに `env` から引く）
    env = types.SimpleNamespace(
        ctx=ctx, write=write, screen=screen, worlds=worlds, ledger=ledger, save=save, cfg=sys.modules[__name__],
        owner=OWNER, here_id=here_id, guild_name=guild_name, lang=lang, quest_status=quest_status, prompt_name=prompt_name,
        stage_name=stage_name, quest_words=quest_words, make_quest=make_quest)
    pleas.install(env)

    ctx.log("town incidents: installed ({} kind(s), roll every {}+-{} day(s) at {}%, up to {}, stage "
            "every {} day(s), settles {} day(s) after stage 3, text {}, state {})".format(
                len(enabled_kinds()), ROLL_DAYS, ROLL_SPREAD_DAYS, ROLL_PERCENT, MAX_ACTIVE, STAGE_DAYS,
                SETTLE_DAYS, "llm" if USE_LLM else "table", worlds.dir_path()))
