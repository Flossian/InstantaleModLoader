# -*- coding: utf-8 -*-
"""街の勢力。

世界の設定に書かれた勢力を台帳に起こし、勢力ごとに主人公の見られ方を持つ。
見られ方は NPC の会話の構えに出る（どこでも誰にでも同じに好かれるのを避ける）。
遊び方と決まりは DOC.md、決めた仕様と根拠は VERIFICATION.md §3.98。

| 場面 | すること |
|---|---|
| 世界を読み込んだ・会話・日数が進んだ | 台帳が無ければ作る（背景で LLM を2回。抽出と初回の判定） |
| 会話の頼み（5関数） | 相手の街の勢力の構えと、最近の情勢の噂を足す（ローダの `modnpc` の `notes`） |
| 会話を閉じたときの要約 | 見られ方がどう動いたかを相乗りで判定させる（ローダの `talk_summary`） |
| 台帳ができた・住人が増えた | 勢力の街の住人の立場（一員・従う住人・面従腹背・無関心・他の勢力寄り）を街ごとに決める（背景で LLM を街ごとに1回） |
| 依頼から帰った・日数が進んだ | 338 の出来事を主人公が片付けていれば、依頼の中身から勢力ごとの見られ方を上げ下げする（背景で LLM を出来事ごとに1回） |
| 掲示板を開いた | 主人公を友好以上に見ている勢力からの指名の依頼を、ゲームに1件作らせる（`commission.py`） |
| 日数が進んだ | 間隔が来たら情勢を1回進める（背景で LLM を1回） |

勢力が2つ以上書かれていない世界（統一された世界・勢力の話が無い世界）では台帳を作らない（VERIFICATION.md §3.98「勢力は設定に書かれたものだけ」）。

ゲームの関数を包む場面（戦闘の組み立てと終わり・会話の第一声・世界の生成の頼み・ロード・日数）は、
ローダの窓口（`battles` / `arrivals.opening` / `prompts.window` / `loads` / `durations` / `quest_ends`）に前後の処理を預ける（TECH.md §3.3.21・§5.18）。
世界の書き出し（`write_world`）だけは、`orig` の前にファイルがあったかを見て新しい世界を見分けるので自分で包む。

英語表示（TECH.md §5.3）では、会話のプロンプトと要約に足す文（構え・噂・判定・刺客）・世界の生成の【勢力】の段・
刺客との戦闘の締めの差し替えを英語の文にする。
台帳を作る・情勢を進めるプロンプトは MOD 自身のものなので日本語のまま、出力の言語の指示だけを足す（`llm.add_language_rule`）。
答えの読み（一般の呼び名・段の名前・文の区切り・根拠の長さ）は英語の答えも読む（rules.py）。
"""

import json
import os
import random
import sys
import types

from instantale_modloader import (board, choices, durations, factions, frames, hudicons, i18n, jobs, llm, loads, modnpc,
                                  panels, prompts, quest_ends, rumors, talk_summary, ui)
from instantale_modloader import state as loader_state
from instantale_modloader.state import UNKNOWN_WORLD, WorldStore

from . import commission, hunter, material, rules, view, window

#: 画面の文の翻訳関数（TECH.md §5.17）。プロンプトに足す文（`RUMOR_NOTE`・`TALK_INSTRUCTION` など）は
#: 画面の言語でなくプロンプトの言語で引く（`rules.prompt_text`）。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
ENABLED = False               # この世界で勢力を使う（ワールド個別で入れる）
GAIN_PER_STEP = 5             # 会話の判定 +1 あたりに上がる点
LOSS_PER_STEP = 8             # 会話の判定 -1 あたりに下がる点
INCIDENT_GAIN = 10            # 338 の出来事を主人公が片付けたとき、勢力ごとに上がる・下がる点（向きは依頼の中身から決める）
QUEST_GAIN = 5                # 勢力の名前が出てくる普通の依頼を果たしたとき、勢力ごとに上がる・下がる点（向きの決め方は同じ）
COMMISSION_GAP_DAYS = 30      # 友好以上の勢力から、前の指名の依頼が片付いてから次の指名が来るまでの日数。0 で来ない
COMMISSION_RIVAL_PERCENT = 70  # 張り合う勢力（緊張・敵対）が居るとき、指名の依頼がその勢力を相手にするものになる割合（％）
COMMISSION_GAIN = 10          # 指名の依頼を果たしたとき、依頼した勢力から上がり、相手にした勢力から下がる点
RUMOR_LOSS_PERCENT = 50       # 証拠の無い行いが噂になったとき、その街の勢力の見られ方が下がる割合（行いの重さの％）
TREND_DAYS = 30               # 情勢を進める間隔（日）。0 で進めない
TREND_SPREAD_DAYS = 15        # 間隔を前後にずらすランダムな日数の幅（情勢が動くたびに -これ〜+これを引き直す）
HUNTER_HOSTILE_RATE = 10       # 敵対の勢力の街の中で移動するたび（着く・施設に入る・出る）に、刺客が現れる確率（％）
HUNTER_WARY_RATE = 0          # 緊張の勢力の街での同じ確率（％）。0 で現れない
HUNTER_ADVENTURER_PCT = 50    # 刺客を、世界に居る冒険者（かつての仲間も含む）から選ぶ割合（％）。外れたら・合う人物が居なければ新しく作る
HUNTER_GAP_DAYS = 90          # 刺客が現れてから、次の刺客が現れうるまでの日数の基準
HUNTER_GAP_SPREAD_DAYS = 30   # その基準を前後にずらすランダムな日数の幅（刺客が現れるたびに引き直す）
HUNTER_GAP_MIN_DAYS = 60      # ずらしても空ける最低の日数（宿泊期間を1ヵ月にしたときの2泊ぶん。10-25）
HUNTER_LEVEL_OFFSET = 0       # 刺客のレベルは主人公のレベルにこれを足したもの（土地から決まる強さより弱くはしない）
HUNTER_WANTED_LEVEL = 1       # その街の手配度が 10 下がるごとに、刺客のレベルに足す分
HUNTER_PARTY_HP_PERCENT = 75  # 仲間1人につき、その戦闘の間の刺客の HP を増やす割合（％）
HUNTER_HP_PERCENT = 125       # 敵の体力と一撃に率を掛ける MOD（319_）が居るとき、その敵の体力の率の代わりに使う刺客の体力（％。仲間の分は別に掛かる）
HUNTER_DAMAGE_PERCENT = 20    # 敵の体力と一撃に率を掛ける MOD（319_）が居るとき、その敵の一撃の強さの代わりに使う刺客の一撃（％）
HUNTER_LEVEL_MAX_ABOVE = 15   # 刺客のレベルの上限（主人公のレベル + これ。土地から決まる強さより優先する）
HUNTER_STANDING_LOSS = 10     # 刺客を討ったとき、その勢力からの見られ方が下がる量
HUNTER_WANTED_LOSS = 10       # 刺客を討ったとき、その街の手配度が下がる量
RUMOR_DAYS = 90              # 情勢の噂を会話に足しておく日数
ORGANIZE_NEW_WORLDS = False   # 新しく作る世界に組織を設ける（全世界共通。世界ごとの設定では効かない）
ADD_ORGANIZATIONS = False     # 設定に勢力が無い既存の世界に組織を設ける（ワールド個別で入れる）

SETTING_NAMES = ("ENABLED", "ADD_ORGANIZATIONS", "GAIN_PER_STEP", "LOSS_PER_STEP", "INCIDENT_GAIN", "QUEST_GAIN",
                 "COMMISSION_GAP_DAYS", "COMMISSION_RIVAL_PERCENT", "COMMISSION_GAIN", "RUMOR_LOSS_PERCENT",
                 "TREND_DAYS", "TREND_SPREAD_DAYS", "RUMOR_DAYS", "HUNTER_HOSTILE_RATE", "HUNTER_WARY_RATE",
                 "HUNTER_ADVENTURER_PCT",
                 "HUNTER_GAP_DAYS", "HUNTER_GAP_SPREAD_DAYS", "HUNTER_GAP_MIN_DAYS", "HUNTER_LEVEL_OFFSET",
                 "HUNTER_WANTED_LEVEL", "HUNTER_LEVEL_MAX_ABOVE", "HUNTER_PARTY_HP_PERCENT", "HUNTER_HP_PERCENT",
                 "HUNTER_DAMAGE_PERCENT", "HUNTER_STANDING_LOSS",
                 "HUNTER_WANTED_LOSS")

# ---- 設定にしない定数 ----------------------------------------------------
#: 窓口に名乗る持ち主の名前の予備（`apply()` の中は `ctx.mod_name` を先に使う）。
OWNER = "339_town_factions"
LOG_BASENAME = "town_factions.log"
#: 周回の控え（世界×主人公）。ワールド個別の設定とは別のフォルダに置く
#: （同じフォルダだと、周回の鍵へ移す処理が `<世界>.json` の設定を控えとして移してしまう）。
STATE_DIRNAME = "town_factions_ledger"
#: ワールド個別の設定（`tools\modtool.py` がフォルダ名から決める名前）。
SETTINGS_DIRNAME = "town_factions"
#: 338 の控え（読むだけ。VERIFICATION.md §3.97「保存データの形」）。
INCIDENTS_DIRNAME = "town_incidents"
STORE_ATTR = "_instantale_town_factions"
SETTINGS_STORE_ATTR = "_instantale_town_factions_settings"
MANAGER_EXTRACT = "mod_town_factions_extract"
MANAGER_STANDING = "mod_town_factions_standing"
MANAGER_TREND = "mod_town_factions_trend"
MANAGER_DESIGN = "mod_town_factions_design"
MANAGER_PEOPLE = "mod_town_factions_people"
MANAGER_INCIDENT = "mod_town_factions_incident"
MANAGER_QUEST = "mod_town_factions_quest"
# 世界の生成の頼みは `llm_manager_world_generate` から送られる。main_026 から部品ごとに別の関数になり、
# `llm_manager` だけを包む形では届かなくなった（VERIFICATION.md §3.100）。両方の構造つきの送り口に当てる
# （ローダの窓口 `prompts.window` の `targets`）。
GENERATE_TARGETS = llm.send_targets("llm_manager", "llm_manager_world_generate", ns=False)
WORLD_MANAGER = material.WORLD_MANAGER        # 世界の生成の頼み（概要の有無によらずこの名前。GAME.md §2.27）
WORLD_SAVE_TARGET = "save_world_json:write_obfuscated_json_file"
WORLD_FILE = "world_data.json"
#: ロードの入口（ローダの窓口 `loads`。TECH.md §3.3.21）。
LOAD_KINDS = (loads.LOAD,)
TIMEOUT = 300
CHANGE_FIELD = "faction_change"
REASON_FIELD = "faction_reason"
RECONCILE_FIELD = "faction_reconcile"
#: 画面左下の MOD 用のボタンの一覧に出す行（ローダの `hudicons`）。並びは 338 の「各地の出来事」の後。
ICON_KEY = "town_factions"
ICON_FILES = ("icon_flag.png", "icon_flag_hover.png", "icon_flag_click.png")
ICON_ORDER = 20
#: 情勢の間隔に足す日数を引く乱数。ゲームが使う `random` の並びを動かさないように別に持つ。
RNG = random.Random()
#: 住人の立場を1回に聞く人数（街の住人がこれより多ければ分けて聞く）。
PEOPLE_BATCH = 20
#: 抽出の並びの件数の上限（ローカル LLM が書き足し続けないように。139 と同じ穴）。grammar で縛る経路のときだけ付ける。
LIST_LIMITS = {"factions": 8, "towns": 40, "relations": 28, "standings": 8, "people": PEOPLE_BATCH, "results": 8}

# 噂は会話の相手の profile に、判定は会話の要約（`conversation_resolver`）に入る。
# 足す先のプロンプトの言語の文にする（`rules.prompt_text`。`lang/<言語>.json`。表に無い言語は英語）。
# 英語の見出しは英語の会話の要約のプロンプトと同じ【…】の形（v1.24.0 までは英語の文をここに別に持っていた）。
RUMOR_NOTE = i18n.mark("【各地の噂】{rumor}\nこれは各地に広まっている噂で、あなたも耳にしている。")

TALK_INSTRUCTION = i18n.mark("""【追加の判定：勢力】
{name}は{faction}に属している。{faction}は{kind}{note}
要約とは別に、この会話での{player}の言動によって、{faction}の者たちから見た{player}の印象がどう動いたかを判定し、
faction_change に -2〜+2 の整数で答えること。
- 0: 変わらない。用件だけのやり取りや普通の雑談は 0
- +1 / +2: {faction}の考えや利益に沿う言動、{faction}への敬意や協力を示した
- -1 / -2: {faction}の考えや利益に反する言動、{faction}への敵意や侮辱を示した
{name}個人の好き嫌いではなく、{faction}の者として見た印象で判断すること。口先だけの媚びでは上げないこと。
faction_reason には判定の理由を1文で書くこと。
faction_reconcile は、下に指示が無ければ "false" にすること。
summary にはこの判定のことを書かないこと。""")
#: 敵対が外れなくなった勢力の相手と話すときだけ足す（VERIFICATION.md §3.98「手配と敵対の上限」）。
RECONCILE_INSTRUCTION = i18n.mark("""
{faction}の者たちは、{player}を許しがたい敵とみなしている。
この会話で{player}が、{faction}がその敵意を改めるに足る理由（誤解を解く確かな証し・償い・{faction}のためになした行い・筋の通った説得など）を示し、
{name}が{faction}の者として本当に納得したと言えるときだけ、faction_reconcile を "true" にすること。
謝罪や言い訳だけ、口先の約束、媚び、脅しでは "false" にすること。迷ったら "false"。""")
#: 判定の文に入れる勢力の種類の予備（説明の前の区切りは `NOTE_JOINER`。ほかの言語は文の間の空白）。
KIND_FALLBACK = i18n.mark("勢力")
NOTE_JOINER = "。"
NOTE_JOINER_OTHER = ". "
#: 片付けた街の出来事の呼び名（来歴の `incident`。画面の「{incident}を解決したことで、」に入る）と、その予備。
#: 台帳に書く語なので、引く言語は前の版と同じ今のプロンプトの言語。
INCIDENT_NAME = i18n.mark("{area}の{name}")
INCIDENT_AREA_FALLBACK = i18n.mark("街")
INCIDENT_NAME_FALLBACK = i18n.mark("出来事")
#: 噂で下がる見られ方の、受ける前の画面に出す見出し（ローダの窓口 `rumors` の `preview`）。
RUMOR_ROW = i18n.mark("{name}の評価")


def json_copy(value):
    """台帳の写し（窓に渡す。鍵の外で読んでも、背景の仕事の書き込みと混ざらない）。"""
    return json.loads(json.dumps(value, ensure_ascii=False))


def _store():
    """世代をまたぐ入れ物。プロセスに1つ（TECH.md §3.5）。足りない鍵と型の変わった鍵は埋め直す（`state.process_store`）。"""
    return loader_state.process_store(STORE_ATTR, {
        "worlds": None, "incidents": None, "worker": None, "busy": set(), "failed": set(), "structures": {}})


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    quiet = ctx.logger(LOG_BASENAME, dedup=True)
    owner = ctx.mod_name or OWNER
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, default=rules.empty_ledger,
                                                  write=write)
    worlds = store["worlds"].rebind(ctx, write)
    if store["incidents"] is None:
        store["incidents"] = loader_state.WorldStore(ctx, INCIDENTS_DIRNAME, own=False)
    incidents_store = store["incidents"].rebind(ctx)

    # ------------------------------------------------------------ ワールド個別の設定
    # 書くのは組織を設けて作った世界の ENABLED だけ（`write_world`）。この器は書く側で、読むのは下の `world_settings`。
    settings_store = getattr(sys, SETTINGS_STORE_ATTR, None)
    if not isinstance(settings_store, WorldStore):
        settings_store = WorldStore(ctx, SETTINGS_DIRNAME, default=dict, write=write)
        setattr(sys, SETTINGS_STORE_ATTR, settings_store)
    else:
        settings_store.rebind(ctx, write)
    # 注入のたびにモジュールは作り直され、一括設定を注入してからここへ来る（TECH.md §3.8）。
    # 読み手はローダの `state.WorldSettings`（型の照合と読み直しの決まりはそちら）。
    world_settings = loader_state.WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=write)

    def enabled(app):
        """いまの世界の個別設定をモジュールの定数へ反映してから、有効かを返す。"""
        world_settings.refresh(app, globals())
        return bool(ENABLED)

    # ------------------------------------------------------------ 型（構造化出力）
    def structure(name):
        """抽出・判定・情勢の返却型。作れなければ None。"""
        grammar = llm.is_grammar_runtime()
        known = store["structures"].get(name)
        module = llm.manager()
        if known is not None and known[0] is module and known[2] == grammar:
            return known[1]
        factory = getattr(module, "create_model", None) if module is not None else None
        if not callable(factory):
            return None
        pydantic = sys.modules.get("pydantic")
        field = getattr(pydantic, "Field", None)
        try:
            from typing import Annotated
        except ImportError:                 # pragma: no cover
            Annotated = None

        def listed(item, key):
            # 件数の上限は grammar で縛る経路（内蔵の llama.cpp と OpenAI 互換サーバー）だけに付ける
            # （139 と同じ穴。クラウドの型の対応は測っていない）。
            if grammar and callable(field) and Annotated is not None:
                return (Annotated[list[item], field(max_length=LIST_LIMITS[key])], ...)
            return (list[item], ...)

        try:
            if name == "extract":
                faction = factory("Faction", name=(str, ...), name_type=(str, ...), kind=(str, ...),
                                  note=(str, ...), evidence=(str, ...))
                town = factory("TownFaction", town_id=(str, ...), faction=(str, ...),
                               evidence=(str, ...))
                relation = factory("FactionRelation", a=(str, ...), b=(str, ...),
                                   stage=(int, ...), evidence=(str, ...))
                made = factory("FactionExtract", factions=listed(faction, "factions"),
                               towns=listed(town, "towns"), relations=listed(relation, "relations"),
                               peaceful=(str, ...))
            elif name == "standing":
                row = factory("FactionStanding", faction=(str, ...), stage=(int, ...),
                              title=(str, ...), reason=(str, ...))
                made = factory("FactionStandings", standings=listed(row, "standings"))
            elif name == "adjust":
                row = factory("FactionAdjust", faction=(str, ...), adjust=(int, ...),
                              title=(str, ...), reason=(str, ...))
                made = factory("FactionAdjusts", standings=listed(row, "standings"))
            elif name == "people":
                # 理由を先に書かせる（役の後に理由を書かせると、理由と役が食い違った。2026-10-14、Haiku 5.5）
                person = factory("FactionPerson", id=(str, ...), reason=(str, ...), role=(str, ...),
                                 faction=(str, ...), open=(str, ...))
                made = factory("FactionPeople", people=listed(person, "people"))
            elif name == "incident":
                # 理由を先に書かせるのは住人の立場と同じ理由
                row = factory("FactionIncident", faction=(str, ...), reason=(str, ...), change=(int, ...))
                made = factory("FactionIncidents", results=listed(row, "results"))
            elif name == "quest":
                row = factory("FactionQuest", faction=(str, ...), touched=(str, ...), reason=(str, ...),
                              change=(int, ...))
                made = factory("FactionQuests", results=listed(row, "results"))
            elif name == "design":
                organization = factory("Organization", name=(str, ...), kind=(str, ...),
                                       note=(str, ...), towns=(list[str], ...))
                relation = factory("OrganizationRelation", a=(str, ...), b=(str, ...),
                                   stage=(int, ...))
                made = factory("OrganizationDesign", factions=listed(organization, "factions"),
                               relations=listed(relation, "relations"), peaceful=(str, ...))
            else:
                made = factory("FactionTrend", happened=(str, ...), a=(str, ...), b=(str, ...),
                               direction=(str, ...), rumor=(str, ...), reason=(str, ...))
        except Exception:
            ctx.log_exc("town factions: cannot build the structure {!r}".format(name))
            return None
        store["structures"][name] = (module, made, grammar)
        return made

    def ask(manager_name, messages, kind):
        shape = structure(kind)
        if shape is None:
            write("{}: no structure (the LLM is not ready)".format(kind))
            return None
        # プロンプトは日本語のまま、出力の言語の指示だけを足す（日本語表示では何も足さない。TECH.md §5.3）
        answer = llm.ask(ctx, manager_name, llm.add_language_rule(messages), timeout=TIMEOUT, structure=shape,
                         label="town factions", write=write)
        return answer if isinstance(answer, dict) else None

    # ------------------------------------------------------------ 台帳
    def load(key):
        return worlds.load(key)

    def save_data(app):
        data = getattr(app, "save_data_dict", None)
        return data if isinstance(data, dict) else {}

    def same_world(app, key):
        """背景の仕事を積んだときの周回のままか（LLM を待つ間に別のセーブを読んでいないか）。"""
        return loader_state.playthrough_key(app) == key

    def load_of(app, key):
        """周回と、その回の読み込みを見分ける鍵（世界の実体は読み込むたびに作り直される）。

        同じ周回を開き直したときに、前の読み込みで積んだ仕事がまだ動いていても、新しい仕事を積めるようにする。
        """
        return key, id(getattr(app, "world", None))

    def ended_incidents(key):
        """338 の控えで、もう終わっている出来事 `{id: 終えた人}`（台帳を作る前に終わった分は数えない）。"""
        bucket = incidents_store.load(key, fresh=True) or {}
        return {str(event.get("id")): event.get("end_by") for event in bucket.get("events") or []
                if isinstance(event, dict) and event.get("status") == "ended"}

    def build(job):
        """台帳を作る（背景スレッド）。抽出 → 初回の判定。"""
        try:
            make(job)
        finally:
            store["busy"].discard(job["load"])

    def make(job):
        app, key, changed = job["app"], job["key"], job["changed"]
        if changed():
            write("build: {} skipped (another save was loaded)".format(key))
            return
        data = save_data(app)
        text = material.extract_material(data)
        towns = material.towns_of(data)
        day = ui.game_day(app)
        extracted = ask(MANAGER_EXTRACT, material.extract_messages(text), "extract")
        if changed():
            # 待つ間に別のセーブを読んだ。いまの app の主人公や日付で書かない（その世界を読み込み直したら作り直す）
            write("build: {} dropped (another save was loaded while asking)".format(key))
            return
        if extracted is None:
            with worlds.lock:
                bucket = load(key)
                bucket["status"], bucket["why"] = rules.FAILED, "the extraction did not answer"
                worlds.save(key)
            store["failed"].add(key)
            write("build: {} failed (no answer); will try again after the next load".format(key))
            return
        ledger, dropped = rules.build_ledger(extracted, text, [t[0] for t in towns], day=day,
                                             town_names={t[0]: t[1] for t in towns})
        for line in dropped:
            write("build: dropped {}".format(line))
        if ledger["status"] == rules.NONE and ADD_ORGANIZATIONS:
            # 設定に勢力が無い世界に、組織を後から設ける（世界ごとの設定。VERIFICATION.md §3.98「設定に勢力が無い既存の世界に組織を設ける」）
            designed = ask(MANAGER_DESIGN, material.design_messages(text), "design")
            if changed():
                write("build: {} dropped (another save was loaded while asking)".format(key))
                return
            if designed is None:
                # 答えが無いのは「勢力なし」ではない。読み込み直したら試し直す
                with worlds.lock:
                    bucket = load(key)
                    bucket["status"], bucket["why"] = rules.FAILED, "the design did not answer"
                    worlds.save(key)
                store["failed"].add(key)
                write("build: {} the design did not answer; will try again after the next load".format(key))
                return
            ledger = rules.build_designed_ledger(
                designed, [t[0] for t in towns], day=day,
                peaceful=llm.truthy(extracted.get("peaceful"), unknown=False),
                town_names={t[0]: t[1] for t in towns})
            ledger["organize_asked"] = True
            write("build: {} designed {} organization(s)".format(key, len(ledger["factions"])))
        if ledger["status"] == rules.READY:
            if not first_standing(app, key, data, ledger, changed):
                return
            ledger["trend"]["last_day"] = day
            ledger["trend"]["extra"] = roll_extra()
            # 台帳より前に終わった 338 の出来事は数えない（途中導入の土台が功績から出している）
            ledger["trend"]["incidents"] = ended_incidents(key)
        with worlds.lock:
            bucket = load(key)
            bucket.clear()
            bucket.update(ledger)
            worlds.save(key)
        if ledger["status"] == rules.READY:
            write("build: {} ready: {}".format(key, describe(ledger)))
        else:
            write("build: {} no factions ({})".format(key, ledger["why"]))

    def first_standing(app, key, data, ledger, changed):
        """最初の立ち位置。新しいキャラは出自だけから、途中導入は規則の土台を LLM が ±1 段階まで動かす。

        待つ間に別のセーブを読んだら偽（台帳を書かない）。
        """
        player = getattr(app, "player", None)
        records = rules.town_records(ui.area_history_of(player) or {})
        name = talk_summary.player_name(app)
        profile = getattr(player, "profile", "") or ""
        if rules.is_new_character(records):
            text = material.standing_material(data, ledger, player_name=name, profile=profile,
                                              lawfulness={}, achievements={}, life_log="")
            judged = ask(MANAGER_STANDING, material.standing_messages(text), "standing")
            if changed():
                write("build: {} dropped (another save was loaded while asking)".format(key))
                return False
            rules.apply_initial_standing(ledger, judged)
            write("build: {} first standing from the background{}".format(
                key, "" if judged is not None else " (no answer; everyone starts neutral)"))
            return True
        baseline = rules.baseline_scores(ledger, records)
        text = material.adjust_material(data, ledger, baseline, records, player_name=name,
                                        profile=profile, rules=rules)
        judged = ask(MANAGER_STANDING, material.adjust_messages(text), "adjust")
        if changed():
            write("build: {} dropped (another save was loaded while asking)".format(key))
            return False
        rules.apply_adjusted_standing(ledger, baseline, judged)
        write("build: {} first standing from the deeds: {}{}".format(
            key, ", ".join("{} base {} {:+d}".format(fid, row.get("baseline"), row.get("adjust", 0))
                           for fid, row in ledger["standing"].items()),
            "" if judged is not None else " (no answer; the baseline stays)"))
        return True

    def describe(ledger):
        parts = []
        for faction in ledger["factions"]:
            row = ledger["standing"].get(faction["id"], {})
            towns = [t for t, r in ledger["towns"].items() if r.get("faction") == faction["id"]]
            parts.append("{} [{}] towns {} standing {} {}{}".format(
                faction["name"], faction["id"], towns, row.get("score"),
                rules.STANDING_NAMES[rules.standing_stage(row.get("score", 0))],
                " 「{}」".format(row["title"]) if row.get("title") else ""))
        return "; ".join(parts)

    def ensure(app):
        """台帳が無ければ作る仕事を積む。台帳（作ってあれば）を返す。"""
        if app is None or not enabled(app):
            return None
        key = worlds.playthrough(app)
        if key == UNKNOWN_WORLD:
            return None                     # 世界をまだ読んでいない（タイトル画面の注入など）
        day = ui.game_day(app)
        with worlds.lock:
            bucket = load(key)
            status = bucket.get("status")
            if status == rules.READY:
                rewound = rules.rewind(bucket, day)
                if rewound == "rebuild":
                    bucket.clear()
                    bucket.update(rules.empty_ledger())
                    status = None
                    write("rewind: {} the ledger was made after day {}; building it again".format(key, day))
                elif rewound:
                    write("rewind: {} forgot what happened after day {} (older save)".format(key, day))
                if rewound:
                    worlds.hold(key)    # 見ただけで元のセーブに戻せるように、書くのは次のゲームの保存のとき
                    worlds.save(key)
            if status == rules.READY:
                # 手で直した台帳の書き漏らし（組・見られ方）を埋める（rules.repair）
                fixed = rules.repair(bucket)
                if fixed:
                    worlds.save(key)
                    write("repair: {} {}".format(key, "; ".join(fixed)))
        if status == rules.READY:
            queue_people(app, key, bucket)
            return bucket
        # 勢力の無い世界。組織を設ける設定を後から入れたなら、設計を聞くために作り直す
        if status == rules.NONE and not (ADD_ORGANIZATIONS and not bucket.get("organize_asked")):
            return bucket
        # 積んである・作っている途中なら積まない。作れなかった周回は、読み込み直すまで試し直さない
        # （LLM が答えない間、会話のたびに聞き直さないように）。
        loaded = load_of(app, key)
        if loaded in store["busy"] or key in store["failed"]:
            return None
        store["busy"].add(loaded)
        write("build: {} queued".format(key))
        worker.enqueue({"kind": "build", "app": app, "key": key, "load": loaded, "changed": loader_state.other_save(app)})
        return None

    # ------------------------------------------------------------ 情勢
    def trend(job):
        """情勢を1回進める（背景スレッド）。"""
        app, key, day, changed = job["app"], job["key"], job["day"], job["changed"]
        if changed():
            write("trend: {} skipped (another save was loaded)".format(key))
            return
        with worlds.lock:
            ledger = load(key)
            if ledger.get("status") != rules.READY:
                return
            since, told = ledger["trend"].get(rules.SINCE, ledger["trend"].get("last_day")), ledger["trend"].get(rules.TOLD)
            snapshot = {"factions": list(ledger["factions"]), "towns": dict(ledger["towns"]),
                        "relations": {k: dict(v) for k, v in ledger["relations"].items()},
                        "events": list(ledger["events"]), "standing": dict(ledger["standing"])}
            fought = material.commissions_since(ledger, since, {k["key"]: k["name"] for k in commission.KINDS}, told)
        data = save_data(app)
        towns = material.towns_of(data)
        happened_here = material.incidents_since(
            incidents_store.load(key, fresh=True) or {}, since, towns, told) + fought
        standings = ["- {}: {}".format(f["name"], rules.STANDING_NAMES[rules.standing_stage(
            snapshot["standing"].get(f["id"], {}).get("score", 0))]) for f in snapshot["factions"]]
        text = material.trend_material(data, snapshot, incidents=happened_here, standings=standings)
        days = day - since if isinstance(since, (int, float)) else TREND_DAYS
        answer = ask(MANAGER_TREND, material.trend_messages(text, days), "trend")
        if changed():
            # 待つ間に別のセーブを読んだ。前の周回の台帳は動かさない（間隔が来ていれば次の日数送りでまた進める）
            write("trend: {} dropped (another save was loaded while asking)".format(key))
            return
        with worlds.lock:
            ledger = load(key)
            ledger["trend"]["last_day"] = day
            ledger["trend"]["extra"] = roll_extra()
            if answer is None:
                ledger["trend"][rules.SINCE] = since        # 今回の材料は、次の回にもう一度渡す
                worlds.save(key)
                write("trend: day {} no answer".format(day))
                return
            ledger["trend"].pop(rules.SINCE, None)
            ledger["trend"][rules.TOLD] = happened_here
            names = {f["name"]: f["id"] for f in ledger["factions"]}
            a, b = rules.faction_id_of(names, answer.get("a")), rules.faction_id_of(names, answer.get("b"))
            direction = rules.to_int(answer.get("direction"), -1, 1)
            # happened に出来事の文を書く答えがある（2026-10-11、Haiku 5.5）。"false" と書いたときだけ起きなかったとみなし、
            # 起きたかどうかは勢力の組と向きが読めるかで決める
            if not llm.truthy(answer.get("happened"), unknown=True) or a is None or b is None \
                    or a == b or not direction:
                worlds.save(key)
                write("trend: day {} nothing happened ({!r})".format(day, answer))
                return
            plan = rules.plan_trend(ledger, a, b, direction)
            if plan is None:
                worlds.save(key)
                write("trend: day {} no relation between {} and {}".format(day, a, b))
                return
            rules.apply_trend(ledger, a, b, plan, day=day)
            # 噂は台帳と画面には全文。プロンプトに入れるときだけ切る（`rules.rumor_for_prompt`）。
            # 理由は台帳だけに残る（画面にもプロンプトにも出さない）
            rumor = str(answer.get("rumor") or "").strip()
            rules.add_event(ledger, {"day": day, "a": a, "b": b, "direction": direction,
                                     "before": plan["before"], "after": plan["after"],
                                     "rumor": rumor,
                                     "reason": str(answer.get("reason") or "").strip()})
            worlds.save(key)
        if rumor:
            hudicons.notify(ICON_KEY, playthrough=key)
        write("trend: day {} {}-{} {:+d} {} -> {} ({}) rumor: {}".format(
            day, a, b, direction, rules.RELATION_NAMES[plan["before"]],
            rules.RELATION_NAMES[plan["after"]], plan["why"], rumor))

    # ------------------------------------------------------------ 住人の立場
    def queue_people(app, key, ledger):
        """立場を決めていない住人がいれば、決める仕事を積む（周回に1つ。住人の数が変わったときだけ数え直す）。"""
        npcs = save_data(app).get("npcs")
        count = len(npcs) if isinstance(npcs, dict) else 0
        mark = (key, count, len(ledger.get("people") or {}))
        if store.get("people_checked") == mark:
            return
        store["people_checked"] = mark
        failed = store.setdefault("people_failed", set())
        pending = {town: ids for town, ids in
                   rules.unjudged(ledger, material.residents_of(save_data(app))).items()
                   if (key, town) not in failed}
        if pending:
            write("people: {} queued {} town(s) {}".format(
                key, len(pending), {town: len(ids) for town, ids in pending.items()}))
            worker.enqueue({"kind": "people", "app": app, "key": key})

    def judge_people(job):
        """勢力の街ごとに、住人の立場を LLM に決めさせる（背景スレッド）。"""
        app, key = job["app"], job["key"]
        failed = store.setdefault("people_failed", set())
        while same_world(app, key):
            data = save_data(app)
            with worlds.lock:
                ledger = load(key)
                if ledger.get("status") != rules.READY:
                    return
                snapshot = json_copy(ledger)
            pending = [(town, ids) for town, ids in sorted(
                rules.unjudged(snapshot, material.residents_of(data)).items())
                if (key, town) not in failed]
            if not pending:
                return
            town, ids = pending[0]
            ids = ids[:PEOPLE_BATCH]
            towns = material.towns_of(data)
            answer = ask(MANAGER_PEOPLE, material.people_messages(
                material.people_material(data, snapshot, towns, town, ids)), "people")
            if not same_world(app, key):
                write("people: {} dropped (another save was loaded while asking)".format(key))
                return
            if answer is None:
                # 答えが無い街は、読み込み直すまで聞き直さない（会話のたびに聞き直さないように）
                failed.add((key, town))
                write("people: {} town {} no answer; will try again after the next load".format(key, town))
                continue
            rows, problems = rules.read_people(answer, snapshot, town, ids)
            with worlds.lock:
                ledger = load(key)
                if ledger.get("status") != rules.READY:
                    return
                ledger.setdefault("people", {}).update(rows)
                worlds.save(key)
            counts = {}
            for row in rows.values():
                counts[row["role"]] = counts.get(row["role"], 0) + 1
            write("people: {} town {} {}{}".format(key, town, counts,
                                                   " problems {}".format(problems) if problems else ""))

    # ------------------------------------------------------------ 片付けた街の出来事
    def judge_incidents(job):
        """判定を待っている出来事を1件ずつ、依頼の中身から勢力ごとの向きを LLM に決めさせて点を動かす（背景スレッド）。

        答えが無ければ点を動かさずに待ちのまま残し、次の日数送りで聞き直す（`after_days`）。
        答えは来たが読めない1件は、残したまま次の1件へ進む（`rules.JUDGE_TRIES` 回読めなければ、動かさずに外す）。
        """
        app, key, passed = job["app"], job["key"], []
        changed_save = loader_state.other_save(app)
        while same_world(app, key):
            with worlds.lock:
                ledger = load(key)
                waiting = [row for row in rules.incidents_to_judge(ledger) if row not in passed] \
                    if ledger.get("status") == rules.READY else []
                snapshot = json_copy(ledger)
            if not waiting:
                return
            event_id = waiting[0]
            event = next((row for row in (incidents_store.load(key, fresh=True) or {}).get("events") or []
                          if isinstance(row, dict) and str(row.get("id")) == event_id
                          and row.get("status") == "ended"), None)
            changes = {}
            if event is None or INCIDENT_GAIN <= 0:
                write("incident: #{} dropped ({})".format(
                    event_id, "the gain is 0" if event is not None else "no longer in the records"))
            else:
                # 敵の形を確かめてあるのはセーブの辞書（GAME.md §2.9）。無いときだけ実行中の依頼を読む
                quest_id = str(event.get("quest"))
                quest = (save_data(app).get("quests") or {}).get(quest_id) or ui.quest_of(app, quest_id)
                towns = material.towns_of(save_data(app))
                text = material.incident_text(snapshot, towns, event, quest)
                answer = ask(MANAGER_INCIDENT, material.incident_messages(snapshot, towns, text), "incident")
                if not same_world(app, key) or changed_save():
                    write("incident: {} dropped (another save was loaded while asking)".format(key))
                    return
                changes = rules.read_incident(answer, snapshot, rules.named_factions(snapshot, text))
                if changes is None:
                    given_up = False
                    if answer is not None:
                        passed.append(event_id)
                        with worlds.lock:
                            ledger = load(key)
                            if event_id in rules.incidents_to_judge(ledger):
                                given_up = rules.count_unreadable(
                                    ledger["trend"].setdefault(rules.TRIES, {}), event_id)
                                if given_up:
                                    rules.settle_incident(ledger, event_id, ui.game_day(app))
                                worlds.save(key)
                    write("incident: #{} no readable answer; {} ({!r})".format(
                        event_id, "given up" if given_up else "will ask again when days pass", answer))
                    if answer is None:
                        return
                    continue
            laws = ui.lawfulness_by_area(getattr(app, "player", None))
            with worlds.lock:
                ledger = load(key)
                waiting = rules.incidents_to_judge(ledger)
                if ledger.get("status") != rules.READY or event_id not in waiting:
                    continue                # 待つ間に古いセーブを読み直して、片付ける前へ戻った
                rules.settle_incident(ledger, event_id, ui.game_day(app))
                moved = settle_judged(app, ledger, changes, laws, INCIDENT_GAIN, rules.INCIDENT,
                                      incident_label(event)) if changes else []
                worlds.save(key)
            if any(changed for _moves, changed in moved):
                hudicons.notify(ICON_KEY, playthrough=key)
            if event is not None:
                write("incident: {} in {} solved by the player: {}".format(
                    event.get("kind"), event.get("area"), moved_text(moved)))

    def moved_text(moved):
        """ログに出す動き。どの勢力も動かなければ `no move`。"""
        return ", ".join("{} {} {}->{}".format(f, why, b, a)
                         for moves, _c in moved for f, b, a, why in moves) or "no move"

    def incident_label(event):
        name = str((event.get("text") or {}).get("name") or rules.prompt_text(INCIDENT_NAME_FALLBACK))
        return rules.prompt_text(INCIDENT_NAME).format(
            area=event.get("area_name") or rules.prompt_text(INCIDENT_AREA_FALLBACK), name=name)

    def settle_judged(app, ledger, changes, laws, amount, kind, label):
        """判定（`rules.read_incident`）を点数と来歴に書く。`[(動き, 段階が変わったか)]`。錠の中で呼ぶ。"""
        moved = []
        # 勢力ごとに書いてから次を計算する（響きが同じ勢力に重なっても、前の点から数える）
        for faction_id, (change, reason) in changes.items():
            moves = rules.plan_incident(ledger, faction_id, change, amount, changes, kind=kind,
                                        ceiling=rules.gain_ceiling(ledger, faction_id, laws))
            rules.apply_moves(ledger, moves)
            _written, changed = rules.record_moves(ledger, moves, day=ui.game_day(app), kind=kind,
                                                   reason=reason, incident=label)
            moved.append((moves, changed))
        return moved

    # ------------------------------------------------------------ 果たした普通の依頼
    def judge_quests(job):
        """判定を待っている依頼を1件ずつ、名前の出る勢力だけ LLM に向きを決めさせて点を動かす（背景スレッド）。

        答えが無いとき・読めないときの扱いは、出来事と同じ。
        """
        app, key, passed = job["app"], job["key"], []
        changed_save = loader_state.other_save(app)
        while same_world(app, key):
            with worlds.lock:
                ledger = load(key)
                waiting = [row for row in rules.quests_to_judge(ledger) if rules.quest_key(row) not in passed] \
                    if ledger.get("status") == rules.READY else []
                snapshot = json_copy(ledger)
            if not waiting:
                return
            row = dict(waiting[0])
            quest_id, text = str(row.get("id")), str(row.get("text") or "")
            involved = rules.named_factions(snapshot, text)
            changes, dropped = {}, ""
            # 古いセーブを読み直して片付ける前へ戻った依頼は、暦が同じ日でも数えない
            if ui.quest_status(ui.quest_of(app, quest_id)) not in (None, ui.QUEST_COMPLETED):
                dropped = "not completed in this save"
            elif QUEST_GAIN <= 0:
                dropped = "the gain is 0"
            elif involved:
                towns = material.towns_of(save_data(app))
                answer = ask(MANAGER_QUEST, material.quest_messages(snapshot, towns, text, involved), "quest")
                if not same_world(app, key) or changed_save():
                    write("quest: {} dropped (another save was loaded while asking)".format(key))
                    return
                changes = rules.read_incident(answer, snapshot, involved)
                if changes is None:
                    given_up = False
                    if answer is not None:
                        passed.append(rules.quest_key(row))
                        with worlds.lock:
                            ledger = load(key)
                            found = rules.waiting_quest(ledger, row)
                            if found is not None:
                                given_up = rules.count_unreadable(found, rules.TRIES)
                                if given_up:
                                    rules.settle_quest(ledger, found, ui.game_day(app))
                                worlds.save(key)
                    write("quest: #{} no readable answer; {} ({!r})".format(
                        quest_id, "given up" if given_up else "will ask again when days pass", answer))
                    if answer is None:
                        return
                    continue
            laws = ui.lawfulness_by_area(getattr(app, "player", None))
            with worlds.lock:
                ledger = load(key)
                found = rules.waiting_quest(ledger, row)
                if ledger.get("status") != rules.READY or found is None:
                    continue                # 待つ間に古いセーブを読み直して、片付ける前へ戻った
                if dropped:
                    rules.quests_to_judge(ledger).remove(found)     # 判定していないので、果たし直したら数える
                else:
                    rules.settle_quest(ledger, found, ui.game_day(app))
                moved = settle_judged(app, ledger, changes, laws, QUEST_GAIN, rules.QUEST,
                                      str(row.get("title") or "")) if changes else []
                worlds.save(key)
            if any(changed for _moves, changed in moved):
                hudicons.notify(ICON_KEY, playthrough=key)
            write("quest: #{} {}".format(quest_id, "dropped ({})".format(dropped) if dropped else moved_text(moved)))

    def run(job):
        {"build": build, "trend": trend, "people": judge_people, "incidents": judge_incidents,
         "quests": judge_quests}[job["kind"]](job)

    worker = store["worker"] = jobs.rebind(
        store["worker"] or jobs.Worker(ctx, run, name="town_factions", label="town factions",
                                       write=write, key=lambda job: (job["kind"],) + load_of(job["app"], job["key"])),
        ctx, run, write)

    # ------------------------------------------------------------ 相手の勢力
    def home_town(app, npc_id):
        """相手の街。住人・冒険者として名簿に載っている街、無ければ生まれた街（店や施設の主は名簿に載らない）。"""
        for area_id, area in (ui.world_areas(app) or {}).items():
            ids = list(getattr(area, "resident_npcs", None) or []) \
                + list(getattr(area, "adventurer_npcs", None) or [])
            if str(npc_id) in [str(x) for x in ids]:
                return str(area_id)
        return material.home_of(save_data(app), npc_id)

    def faction_for(app, ledger, npc_id):
        """相手の `(勢力の id, 立場)`。勢力と関わらない相手は `(None, None)`。

        街は名簿か生まれた街、どちらも無ければ主人公がいま居る街。立場は台帳の住人の立場
        （判定前・その街の住人でない相手は従う住人。VERIFICATION.md §3.98「住人の立場」）。
        """
        hunted = rules.hunter_of(ledger, npc_id)
        if hunted is not None and hunted.get("status") in rules.HUNTER_ALIVE:
            return hunted.get("faction"), rules.MEMBER      # 刺客はその勢力の一員（どの街で会っても）
        if not npc_id or modnpc.is_unhireable(npc_id) or npc_id == "player":
            return None, None
        if npc_id in [str(x) for x in ui.party_member_ids(app)]:
            return None, None               # 仲間は主人公を個人として知っている
        home = home_town(app, npc_id)
        town_faction = rules.faction_of_town(ledger, home or ui.area_id_of(ui.current_area(app)))
        row = rules.person_of(ledger, npc_id)
        if row is not None and row.get("town") != home:
            row = None                      # 別の街で決めた立場（住まいが変わった）
        if row is None:
            return (town_faction, rules.FOLLOWER) if town_faction else (None, None)
        faction_id, role = rules.role_for(ledger, npc_id, town_faction)
        return (faction_id, role) if faction_id else (None, None)

    # ------------------------------------------------------------ 会話の構えと噂
    def notes(info):
        app = info.get("app") or ui.find_app()
        ledger = ensure(app)
        if not ledger or ledger.get("status") != rules.READY:
            return None
        npc_id = str(info.get("npc_id") or "")
        # 足す文の言語はローダが渡すリクエストの言語（包んだ会話の関数のモジュールの言語）。
        # 前の版のローダには無いので今のプロンプトの言語
        lang = info.get("lang")
        player = talk_summary.player_name(app)
        lines = []
        faction_id, role = faction_for(app, ledger, npc_id)
        mission = hunter_note(app, ledger, npc_id, player, lang)
        if mission:
            lines.append(mission)
        if faction_id:
            stance = rules.stance_text(ledger, faction_id, player, role, lang)
            if stance:
                lines.append(stance)
                quiet("stance: {} ({}) {} {} -> {}".format(
                    info.get("site"), npc_id, faction_id, role, stance[:40]))
        day = ui.game_day(app)
        latest = (ledger.get("events") or [])[-1:]
        if latest and latest[0].get("rumor") and day is not None \
                and 0 <= day - (latest[0].get("day") or 0) <= RUMOR_DAYS:
            lines.append(rules.prompt_text(RUMOR_NOTE, lang).format(
                rumor=rules.rumor_for_prompt(latest[0]["rumor"], lang)))
        return "\n\n".join(lines) or None

    modnpc.install(ctx, write=write)
    modnpc.register(owner, modnpc.ANY, notes=notes, write=write)
    modnpc.adopt(owner, ctx, hireable=False, write=write)      # 刺客（hunter.py）をロードのたびに控えから戻す

    # ------------------------------------------------------------ 勢力の刺客（hunter.py）
    hunter_note = hunter.install(types.SimpleNamespace(
        ctx=ctx, write=write, worlds=worlds, ensure=ensure, rules=rules, owner=owner, rng=RNG,
        cfg=lambda: {name: globals()[name] for name in SETTING_NAMES},
        notify=lambda key: hudicons.notify(ICON_KEY, playthrough=key)))

    # ------------------------------------------------------------ 勢力からの指名依頼（commission.py）
    commissions = commission.install(types.SimpleNamespace(
        ctx=ctx, write=write, worlds=worlds, ensure=ensure, enabled=enabled, owner=owner, rng=RNG, settle=settle_judged,
        cfg=lambda: {name: globals()[name] for name in SETTING_NAMES},
        notify=lambda key: hudicons.notify(ICON_KEY, playthrough=key)))

    # ------------------------------------------------------------ 会話の要約への相乗り
    def begin(talk):
        app = talk["app"]
        ledger = ensure(app)
        if not ledger or ledger.get("status") != rules.READY:
            return None
        if rules.hunter_of(ledger, talk["npc_id"]) is not None:
            return None             # 刺客との会話では動かさない（動くのは討ったときだけ。VERIFICATION.md §3.98「勢力の刺客」）
        faction_id, role = faction_for(app, ledger, talk["npc_id"])
        # 勢力の者として主人公を見ている相手（一員・他の勢力寄り）との会話だけが見られ方を動かす
        if not faction_id or role not in rules.JUDGING_ROLES or not talk_summary.player_engaged(talk["messages"]):
            return None
        faction = rules.faction_by_id(ledger, faction_id)
        if faction is None:
            return None
        talk["faction"] = faction_id
        # 要約のプロンプトの言語の文（`rules.prompt_text`）。説明の前の区切りは、日本語のほかは文の間の空白。
        # 言語はローダが渡す要約のプロンプトの言語（`talk["lang"]`）。無ければ今のプロンプトの言語
        lang = rules.prompt_lang(talk.get("lang"))
        joiner = NOTE_JOINER if lang == "ja" else NOTE_JOINER_OTHER
        text = rules.prompt_text(TALK_INSTRUCTION, lang).format(
            name=talk["name"], player=talk["player"], faction=faction["name"],
            kind=faction.get("kind") or rules.prompt_text(KIND_FALLBACK, lang),
            note=joiner + faction["note"] if faction.get("note") else joiner.strip() or joiner)
        talk["locked"] = rules.is_locked(ledger, faction_id)
        if talk["locked"]:
            text += rules.prompt_text(RECONCILE_INSTRUCTION, lang).format(
                name=talk["name"], player=talk["player"], faction=faction["name"])
        return text

    def settle(talk, answer):
        faction_id = talk.get("faction")
        if not faction_id:
            return
        if answer is None:
            write("judge: {} ({}) {} skipped ({})".format(talk["name"], talk["npc_id"], faction_id,
                                                          talk["status"]))
            return
        step = rules.to_int(answer.get(CHANGE_FIELD), -2, 2)
        # 理由の行き先は勢力の画面の来歴の「理由」の行だけ（行は中身に合わせて伸びる）なので切らない
        reason = str(answer.get(REASON_FIELD) or "").strip()
        if step is None:
            write("judge: {} ({}) unreadable change {!r}".format(
                talk["name"], talk["npc_id"], answer.get(CHANGE_FIELD)))
            return
        app = talk["app"]
        day = ui.game_day(app)
        key = worlds.playthrough(app)
        laws = ui.lawfulness_by_area(getattr(app, "player", None))
        # 敵対が外れない印は、印のある相手に聞いたときの "true" でだけ外す（VERIFICATION.md §3.98「手配と敵対の上限」）
        reconciled = bool(talk.get("locked")) and llm.truthy(answer.get(RECONCILE_FIELD), unknown=False)
        with worlds.lock:
            ledger = load(key)
            if ledger.get("status") != rules.READY:
                return
            if reconciled:
                reconciled = rules.lift_lock(ledger, faction_id)
            if reconciled:
                score = (ledger["standing"].get(faction_id) or {}).get("score", 0)
                rules.add_history(ledger, {"day": day, "faction": faction_id, "before": score,
                                           "after": score, "kind": rules.RECONCILE, "by": None,
                                           "reason": reason, "incident": ""})
            gained_today = day is not None and ledger["gained"].get(faction_id) == day
            moves = rules.plan_talk(ledger, faction_id, step, gain_per_step=GAIN_PER_STEP,
                                    loss_per_step=LOSS_PER_STEP, gained_today=gained_today,
                                    ceiling=rules.gain_ceiling(ledger, faction_id, laws))
            rules.apply_moves(ledger, moves)
            _written, changed = rules.record_moves(ledger, moves, day=day, kind=rules.TALK, reason=reason)
            if changed or reconciled:
                hudicons.notify(ICON_KEY, playthrough=key)
            if any(why == "gain" for _f, _b, _a, why in moves) and day is not None:
                ledger["gained"][faction_id] = day
            worlds.save(key)
        write("judge: {} ({}) {} step {:+d}{} {} ({})".format(
            talk["name"], talk["npc_id"], faction_id, step, " lock lifted" if reconciled else "",
            ", ".join("{} {} {}->{}".format(f, why, b, a) for f, b, a, why in moves) or "no move",
            reason))

    talk_summary.install(ctx, write)
    talk_summary.ride(owner, ctx, begin, settle,
                      {CHANGE_FIELD: int, REASON_FIELD: str, RECONCILE_FIELD: str})

    # ------------------------------------------------------------ 日数が進んだ後
    def credit_incidents(key, ledger):
        """338 の出来事を主人公が片付けていれば、判定を待つ並びに入れる。数えた出来事が在れば真。

        見られ方は、依頼の中身を読む判定（`judge_incidents`）が動かす。
        """
        counted = False
        bucket = incidents_store.load(key, fresh=True) or {}
        seen = ledger["trend"].setdefault("incidents", {})
        waiting = rules.incidents_to_judge(ledger)
        # 古いセーブを読んで 338 が進行中へ戻した出来事は、数えた印を外す（もう一度片付けたら数える）
        live = {str(event.get("id")) for event in bucket.get("events") or []
                if isinstance(event, dict) and event.get("status") != "ended"}
        for event_id in [event_id for event_id in seen if event_id in live]:
            seen.pop(event_id, None)
            for name in (rules.TRIES, rules.INCIDENTS_JUDGED):
                (ledger["trend"].get(name) or {}).pop(event_id, None)
            if event_id in waiting:
                waiting.remove(event_id)
        for event in bucket.get("events") or []:
            if not isinstance(event, dict) or event.get("status") != "ended":
                continue
            event_id = str(event.get("id"))
            if event_id in seen:
                continue
            seen[event_id] = event.get("end_by")
            counted = True
            if event.get("end_by") == "player" and INCIDENT_GAIN > 0 and event_id not in waiting:
                waiting.append(event_id)
        return counted

    def queue_incidents(app, key):
        """判定を待っている出来事があれば、判定の仕事を積む。錠の外で呼ぶ。"""
        with worlds.lock:
            ledger = load(key)
            waiting = list(rules.incidents_to_judge(ledger)) if ledger.get("status") == rules.READY else []
        if waiting:
            write("incident: queued {}".format(", ".join("#" + event_id for event_id in waiting)))
            worker.enqueue({"kind": "incidents", "app": app, "key": key})

    def credit_now(app):
        """日が進むのを待たずに、片付けた出来事を数えて判定に回す（依頼から帰ったとき・画面を開くとき）。"""
        key = worlds.playthrough(app)
        with worlds.lock:
            ledger = load(key)
            counted = bool(ledger) and ledger.get("status") == rules.READY and credit_incidents(key, ledger)
            if counted:
                worlds.save(key)
        if counted:
            queue_incidents(app, key)

    def credit_quest(app, quest_id, title):
        """果たした普通の依頼に勢力の名前が出ていれば、判定の待ちに入れる。入れたら真。

        数えないのは、338 の出来事として数えた依頼と、指名の依頼（向きが決まっている。`commission.py`）と、
        ストーリークエスト（街の依頼と id が重なるので題名で見分ける。GAME.md §2.9）。
        """
        if commissions.owns(app, quest_id, title):
            return False
        # 敵の形を確かめてあるのはセーブの辞書（出来事の判定と同じ）
        quest = (save_data(app).get("quests") or {}).get(quest_id) or ui.quest_of(app, quest_id)
        if ui.quest_status(quest) != ui.QUEST_COMPLETED or ui.quest_value(quest, "quest_title") != title:
            return False
        key = worlds.playthrough(app)
        for event in (incidents_store.load(key, fresh=True) or {}).get("events") or []:
            # 依頼の id は古いセーブを読むと振り直されるので、題も見る（控えに題の無い出来事は id だけ）
            if isinstance(event, dict) and str(event.get("quest")) == quest_id and event.get("end_by") == "player" \
                    and event.get("quest_title") in (None, "", title):
                return False
        text = material.quest_text(quest)
        with worlds.lock:
            ledger = load(key)
            if not ledger or ledger.get("status") != rules.READY:
                return False
            if rules.quest_counted(ledger, quest_id, title):
                write("quest: #{} was already counted".format(quest_id))
                return False
            named = rules.named_factions(ledger, text)
            if not named:
                write("quest: #{} names no faction; no move".format(quest_id))
                return False
            waiting = rules.quests_to_judge(ledger)
            waiting[:] = [row for row in waiting if str(row.get("id")) != quest_id]
            waiting.append({"id": quest_id, "title": str(title or ""), "day": ui.game_day(app), "text": text})
            worlds.save(key)
        write("quest: #{} names {}".format(quest_id, ", ".join(sorted(named))))
        return True

    def queue_quests(app, key):
        """判定を待っている依頼があれば、判定の仕事を積む。錠の外で呼ぶ。"""
        with worlds.lock:
            ledger = load(key)
            waiting = list(rules.quests_to_judge(ledger)) if ledger.get("status") == rules.READY else []
        if waiting:
            worker.enqueue({"kind": "quests", "app": app, "key": key})

    def quest_end_before(call):
        """終わる依頼の題名。誰がやったか知られない依頼（336 の裏の仕事など）なら None。ゲームが片付ける前に読む。

        裏の仕事で動く見られ方は、噂（`hear_rumor`）が受け持つ。
        """
        if call.app is None or call.quest_id is None or not enabled(call.app) or QUEST_GAIN <= 0:
            return None
        quest_id = str(call.quest_id)
        if quest_id in board.secret(call.app):
            return None
        return quest_id, ui.quest_value(call.quest, "quest_title")

    def quest_end_after(call):
        """依頼から帰った。338 が同じ窓口で先に出来事を終えている（`after` は登録の古い順）。"""
        try:
            if call.app is not None and enabled(call.app):
                credit_now(call.app)
                if call.memo and credit_quest(call.app, *call.memo):
                    queue_quests(call.app, worlds.playthrough(call.app))
        except Exception:
            ctx.log_exc("town factions: cannot credit the quest")

    quest_ends.on(owner, ctx, before=quest_end_before, after=quest_end_after, write=write)

    # ------------------------------------------------------------ 証拠の無い行いの噂
    def rumor_moves(app, ledger, rumor):
        """噂で動く見られ方（`rules.plan_rumor`）。その街に勢力が無い・もう下がらないなら空。"""
        if not ledger or ledger.get("status") != rules.READY:
            return []
        loss = int(round(rumor["weight"] * max(0, RUMOR_LOSS_PERCENT) / 100.0))
        return rules.plan_rumor(ledger, rules.faction_of_town(ledger, rumor["area"]), loss)

    def preview_rumor(app, rumor):
        """噂が流れたら下がる見られ方の行（ローダの窓口 `rumors`）。何も動かないなら None。"""
        if not enabled(app):
            return None
        with worlds.lock:
            ledger = load(worlds.playthrough(app))
            moves = rumor_moves(app, ledger, rumor)
            rows = [(t(RUMOR_ROW, name=(rules.faction_by_id(ledger, f) or {}).get("name", "")),
                     "{:+d}".format(after - before), "loss") for f, before, after, _why in moves]
        return rows or None

    def hear_rumor(app, rumor):
        """噂で、その街の勢力の見られ方を下げる（ローダの窓口 `rumors`）。動いたら真。"""
        if not enabled(app):
            return False
        key = worlds.playthrough(app)
        with worlds.lock:
            ledger = load(key)
            moves = rumor_moves(app, ledger, rumor)
            if not moves:
                return False
            rules.apply_moves(ledger, moves)
            _written, changed = rules.record_moves(ledger, moves, day=ui.game_day(app), kind=rules.RUMOR,
                                                   incident=rumor["what"])
            worlds.save(key)
        if changed:
            hudicons.notify(ICON_KEY, playthrough=key)
        write("rumor: {} in {} (weight {}, from {}): {}".format(
            rumor["what"], rumor["area"], rumor["weight"], rumor["by"],
            ", ".join("{} {}->{}".format(f, b, a) for f, b, a, _why in moves)))
        return True

    rumors.listen(owner, ctx, hear_rumor, preview_rumor)

    def after_days(app):
        ledger = ensure(app)
        if not ledger or ledger.get("status") != rules.READY:
            return
        key = worlds.playthrough(app)
        day = ui.game_day(app)
        commissions.after_days(app)
        with worlds.lock:
            ledger = load(key)
            credit_incidents(key, ledger)
            trend = ledger["trend"]
            if type(trend.get("extra")) is not int:
                trend["extra"] = roll_extra()   # 版4 までの台帳（足す日数を持っていない）
            worlds.save(key)
            # 引いた後に幅を狭めたら、前後とも狭めた幅の中で見る
            spread = max(0, int(TREND_SPREAD_DAYS))
            due = rules.trend_due(trend.get("last_day"), day, TREND_DAYS,
                                  extra=max(-spread, min(trend["extra"], spread)))
        # 答えの無かった判定もここで聞き直す。情勢より先に積む（同じ日に片付けた分を、情勢の材料の見られ方に入れる）
        queue_incidents(app, key)
        queue_quests(app, key)
        if due:
            write("trend: day {} queued".format(day))
            worker.enqueue({"kind": "trend", "app": app, "key": key, "day": day, "changed": loader_state.other_save(app)})

    def roll_extra():
        """次の情勢までの間隔をずらす日数（-`TREND_SPREAD_DAYS`〜+`TREND_SPREAD_DAYS`）。ゲームの乱数の並びは動かさない。

        前は 0〜幅を足すだけで、間隔が決めた日数より短くならなかった（10-21）。
        """
        spread = max(0, int(TREND_SPREAD_DAYS))
        return RNG.randint(-spread, spread)

    def days_end(call):
        """日数が進んだ後（ローダの日数の関所 `durations.on_days`。TECH.md §3.3.21）。"""
        try:
            after_days(call.app)
        except Exception:
            ctx.log_exc("town factions: after elapse_days failed")

    durations.on_days(owner, ctx, after=days_end, write=write)

    # ------------------------------------------------------------ 勢力と情勢の窓
    # 絵のパスは apply() の間に組む（`ctx.mod_dir` はフックの中では読めない）。
    icon_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    icon_images = tuple(os.path.join(icon_dir, name) for name in ICON_FILES)

    # 画面は `store["view"]` に1枚だけ持ち、もう一度押したら閉じる（ローダの `panels.Toggle`）。
    view_toggle = panels.Toggle(store, "view", log_exc=lambda text: ctx.log_exc("town factions: " + text))
    close_view = view_toggle.close

    def view_model(app):
        key = worlds.playthrough(app)
        with worlds.lock:
            ledger = json_copy(load(key))
        areas = ui.world_areas(app) or {}
        names = {str(area_id): str(getattr(area, "name", "") or area_id) for area_id, area in areas.items()}
        return view.build(ledger, day=ui.game_day(app), here=ui.area_id_of(ui.current_area(app)),
                          area_names=names, laws=ui.lawfulness_by_area(getattr(app, "player", None)),
                          asks=commissions.lines(app, ledger, names))

    def outline(app):
        """窓口 `factions` への答え（街の勢力と、主人公への態度の段階）。台帳を作り始めはしない。"""
        if app is None or not enabled(app):
            return None
        key = worlds.playthrough(app)
        if key == UNKNOWN_WORLD:
            return None
        with worlds.lock:
            return view.outline(load(key), window.STAGE_COLORS)

    factions.provide(owner, ctx, outline)

    def open_view(app, on_dismiss):
        ensure(app)                     # 台帳が無ければ作り始めてから開く
        try:
            credit_now(app)
        except Exception:
            ctx.log_exc("town factions: cannot credit the incidents before opening the view")
        return window.open_window(app, view_model(app), write=write, on_dismiss=on_dismiss)

    toggle_view = view_toggle.on_press(open_view)

    def listed(app):
        """一覧に「勢力と情勢」の行を出すか（いまの世界で有効か）。ローダが並べるたびに聞く。

        世界ごとの設定はファイルから読むので、注入の世代と周回ごとに1回だけ読んで覚える（読み込み直したら読み直す）。
        """
        if app is None:
            return False
        key = worlds.playthrough(app)
        if key == UNKNOWN_WORLD:
            return False
        # 覚えは注入の世代ごと（設定を変えるとローダが注入し直すので、そのときに読み直す）
        stamp = (getattr(ctx, "generation", None), key)
        known = store.get("listed")
        if not (isinstance(known, tuple) and known[0] == stamp):
            known = (stamp, enabled(app))
            store["listed"] = known
        return known[1]

    # 行の名前は関数で渡し、一覧を開くたびに今の言語で引き直させる
    hudicons.add(ctx, ICON_KEY, toggle_view, images=icon_images, order=ICON_ORDER, label=lambda: t(window.TITLE),
                 write=write, visible=listed)

    # ------------------------------------------------------------ ロード
    def on_load(call):
        worlds.forget()
        store["failed"].clear()         # 作れなかった台帳は、読み込み直したらもう一度試す
        store.setdefault("people_failed", set()).clear()    # 答えの無かった街の住人も聞き直す
        store["people_checked"] = None
        store["checked"] = None
        store["listed"] = None          # 一覧の行を出すかは、次に聞かれたときに読み直す
        try:
            close_view()
            ensure(call.obj)            # 読み込んだらすぐ作り始める（会話や日数の経過を待たない）
        except Exception:
            ctx.log_exc("town factions: cannot check the ledger after loading")

    loads.on(owner, ctx, LOAD_KINDS, after=on_load, write=write)

    def refresh_choice_buttons(app, _buttons):
        """読み込みの包みが読み込みを拾えなかったときの保険。

        起動直後の注入が2回入り、2回目の掛け替えと世界の読み込みが重なると、
        読み込みの包みが呼ばれないまま遊べる画面になる（2026-10-11 の実機）。
        選択肢を組み直すたびに、まだ見ていない周回なら台帳を確かめる。
        """
        key = worlds.playthrough(app)
        if key == UNKNOWN_WORLD or key == store.get("checked"):
            return
        store["checked"] = key
        ensure(app)

    choices.provide(ctx, None, refresh=refresh_choice_buttons, owner=owner)

    # ------------------------------------------------------------ 世界を作るとき
    # 世界の生成の頼みはローダの窓口（`prompts.window`。TECH.md §5.18）。足す先の目印と段はプロンプトの言語で引く。
    # 前の版は送り口の窓口（`llm.on_request`）で日本語の目印だけを見ていて、英語の頼みには足さなかった。
    # 窓口は `on_request` と同じ段（`late` でない）なので、同じ頼みに書き足すほかの MOD との前後は前と同じ
    generate = prompts.window(owner, ctx, WORLD_MANAGER, write=write, targets=GENERATE_TARGETS)

    @generate.edit
    def generate_request(p):
        """世界の生成の頼みに【勢力】の段を足す（設定を入れているときだけ）。

        足すのは最初に段を足せた user の発言1件だけ（前の版の `llm.edit_turn` と同じ。窓口は写しを書き換える）。
        """
        # 印は世界を作るたびに付け直す（前の生成が途中で止まった印を、次に書く世界へ持ち越さない）
        store["organized"] = False
        if not ORGANIZE_NEW_WORLDS:
            return
        try:
            done = False
            for index, turn in enumerate(p.messages):
                if not isinstance(turn, dict) or turn.get("role") != "user":
                    continue
                added = material.with_world_organizations(p.content(index), p.lang)
                if added is not None and p.set(index, added):
                    done = True
                    break
        except Exception:
            ctx.log_exc("town factions: cannot add the organizations to the world generation")
            return
        if not done:
            write("generate: WARN the world generation prompt had no place for the "
                  "organizations (left untouched; {})".format(p.lang))
            return
        store["organized"] = True
        write("generate: asked the world generation for 2-4 organizations ({})".format(p.lang))

    @ctx.wrap(WORLD_SAVE_TARGET, required=False, safe=True)
    def write_world(orig, *args, **kwargs):
        """組織を設けて作った世界は、339 の世界ごとの設定を有効にしておく。

        有効にするのは、まだ無かった `world_data.json` を書いたとき（新しく作った世界）だけ。
        遊んでいる間の保存も同じ関数を通るので、生成が途中で止まった後に別の世界を遊んでも、その世界を有効にしない。
        """
        path = frames.arg(args, kwargs, "file_path", 0) if store.get("organized") else None
        try:
            fresh = bool(path) and not os.path.exists(str(path))
        except Exception:
            fresh = False
        result = orig(*args, **kwargs)
        if not store.get("organized") or not fresh:
            return result
        try:
            data = frames.arg(args, kwargs, "data", 1)
            if os.path.basename(str(path or "")) == WORLD_FILE and isinstance(data, dict):
                name = (data.get("world_data") or {}).get("name")
                if isinstance(name, str) and name:
                    store["organized"] = False
                    record = settings_store.load(name)
                    record["ENABLED"] = True
                    settings_store.save(name)
                    write("generate: turned factions on for the new world {!r}".format(name))
        except Exception:
            ctx.log_exc("town factions: cannot turn factions on for the new world")
        return result

    def initial():
        try:
            ensure(ui.find_app())
        except Exception:
            ctx.log_exc("town factions: cannot check the ledger after injection")

    ctx.on_ready(initial)

    ctx.log("town factions: installed (enabled {}, gain {}/step, loss {}/step, incident {}, quest {}, "
            "commission every {} day(s) {}% against rivals {}, rumor loss {}%, "
            "trend every {}+-{} day(s), rumor {} day(s), organize new worlds {}, state {})".format(
                ENABLED, GAIN_PER_STEP, LOSS_PER_STEP, INCIDENT_GAIN, QUEST_GAIN,
                COMMISSION_GAP_DAYS, COMMISSION_RIVAL_PERCENT, COMMISSION_GAIN, RUMOR_LOSS_PERCENT,
                TREND_DAYS, TREND_SPREAD_DAYS,
                RUMOR_DAYS, ORGANIZE_NEW_WORLDS,
                worlds.dir_path()))
