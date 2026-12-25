# -*- coding: utf-8 -*-
"""勢力の刺客。主人公を敵とみなす勢力の街を歩いていると、その勢力の者が呼び止めて勝負を挑む。

仕様は DOC.md「勢力の刺客」、決めたことと根拠は VERIFICATION.md §3.98「勢力の刺客」。

- 現れるのは、見られ方が敵対（設定で緊張も）の勢力が治める街に着いたとき。確率と、次に現れるまでの日数を設定で決める
- 刺客は新しく作る（LLM に人物を書かせ、雇えない ModNPC として世界に入れ、
  `generate_npc_detail` で HP・スキル・立ち絵を埋める。埋めないまま戦闘に出すと落ちる。GAME.md §2.23）。
  セーブにも世界の骨格にも書かず、ローダが控えからロードのたびに戻す（TECH.md §5.7）。
  前の版は `npcs.make_npc` でセーブに残る人物にしていた。その刺客（id が数字）は今も前と同じに扱う。
  役職は勢力の種類と説明から LLM が決める
- 作るのは移動の処理の中で、作る間は待機表示を出す（`336_` の同房の囚人が刑の始まりの中で作るのと同じ）。
  背景の仕事で作ると、ゲームの保存が人物の一覧を舐めている間に人物が増えうる。
  できたら手が空くのを待って呼び止める（`300_` と同じ、ゲーム本来の会話の始め方。到着の取り合いはローダの `arrivals`）。
  勢力の街を出た・会話中・施設の画面でない（衛兵に見つかった）ときは、次にその勢力の街に着いたときに呼び止める
- 会話の「会話を終了する」は文言を「受けて立つ」に変え、ほかのボタンは外す。押すと会話をゲーム自身の経路で閉じてから、
  その刺客との戦闘（`BattleStartManager(app, 'specific', [id])`。ゲームが自由行動で特定の相手と戦うときと同じ形）に入る
- 勝ったら刺客は世界から消え、討ったことは台帳に残る（前の版の刺客は `config['is_dead']`。GAME.md §2.22）。その勢力からの見られ方と、その街の手配度が下がる。
  逃げたら刺客は生きていて、次に同じ勢力の街に着いたときにまた現れる。負けたらゲームオーバー（ゲームのまま）。
  ゲームは依頼の外の戦闘を衛兵との戦闘として扱うので、手配度と戦闘の締めの語りをここで直す（GAME.md §2.20「特定のキャラクターとの戦闘」）
- 第一声・相手の profile に足す文は足す先のプロンプトの言語の文にする（`lang/<言語>.json`。TECH.md §5.17）。
  会話の記法は世界の言語の記法にする（`i18n.action_text`。TECH.md §5.17）。
  人物を考えるプロンプトは日本語のまま、項目の言語と出力の言語の指示だけを替える。
  戦闘の締めのプロンプトの差し替え（`SUMMARY_LINES`）は、ローダの窓口（`prompts.window`。TECH.md §5.18）で
  日本語の目印から今の言語の文を引き直し、差し替える文もそのプロンプトの言語で入れる。
  前の版は送り口（`llm.wrap_outgoing`）で日本語の文だけを差し替えていて、英語のプロンプトには当たらなかった
"""
import random
import sys
import time
import types

from instantale_modloader import (arrivals, battles, choices, combat, frames, i18n, llm, loads, modfacility, modnpc, npcs,
                                  prompts, showdown, ui)

from . import adventurers

#: 画面の文（ボタン・押した字・物語欄の行）の翻訳関数（TECH.md §5.17）。プロンプトと照合の文は通さない。
t = i18n.translator(__file__)

ARRIVAL_PRIORITY = 20           # 300（0）・354（10）より先に呼び止める
CLAIM_PRIORITY = 50             # 刺客との会話は「受けて立つ」だけ（窓口 `choices` の `claim`）
FIGHT_LABEL = i18n.mark("受けて立つ")
FIGHT_CHOICE = i18n.mark("{name}の挑戦を受けて立つ")
#: 会話を閉じるときの行動の本文。記法の頭（`<行動: ` / `<Action: `）は世界の言語でローダが付ける（TECH.md §5.17）。
END_BODY = i18n.mark("{name}の挑戦を受けて立ち、戦いになった")
END_TEXT = "<行動: " + END_BODY + ">"
APPEAR_TEXT = i18n.mark("{faction}の{title}、{name}が行く手を塞いだ。")
WIN_TEXT = i18n.mark("{faction}の{title}を討ったことは、{faction}の者たちにもすぐに伝わるだろう。")
#: 刺客の肩書きの予備（LLM が肩書きを返さなかったとき）。台帳とプロンプトには原文のまま書き、
#: 物語欄に出すときだけ、既定と同じなら引く（`shown_title`）。
DEFAULT_TITLE = i18n.mark("刺客")
# 第一声・相手の profile に足す文・プロンプトに入る呼び名の予備は、足す先のプロンプトの言語の文にする
# （`prompt_text`。`lang/<言語>.json`。表に無い言語は英語。v1.24.0 までは英語の文を `*_EN` に別に持っていた）。
# 英語の肩書きは画面の訳（`{faction}'s {title}`）と同じ形でつなぐ。
OPENING = i18n.mark("<状況: {player}が{town}にいると、あなたが行く手を塞いだ。"
                    "あなたは{faction}の{title}として、{faction}の敵である{player}を討ちに来た。{close}>")
OPENING_FIRST = i18n.mark("名乗りと共に勝負を挑む第一声を述べよ")
#: 前に戦って逃げられた刺客（同じ人物がまた現れる）。
OPENING_AGAIN = i18n.mark("あなたは以前にも{player}に勝負を挑んだが、逃げられている。再び相まみえたことを告げ、勝負を挑む第一声を述べよ")
#: 戦闘の締めの頼み（`guard_battle_summarizer`）は、街での戦闘を衛兵との戦闘と決め打ちしている（実機の頼み）。
#: 刺客との戦闘の間だけ、決め打ちの2文を差し替える。`(ゲームの文の日本語の目印, 差し替える文の原文)`。
#: 目印の今の言語の形は窓口が引き直す（英語の文は手で直した表 `data/prompt_map_fixes.json`）。
SUMMARY_MANAGER = "guard_battle_summarizer"
SUMMARY_LINES = (
    ("プレイヤーキャラはこのエリアで犯罪者として指名手配されている。",
     i18n.mark("プレイヤーキャラは{faction}から敵とみなされている。")),
    ("先ほど衛兵に発見されて戦闘が始まり、そして終了した。",
     i18n.mark("先ほど{faction}の{title}である{name}に勝負を挑まれ、受けて立って戦闘が始まり、そして終了した。")))
NOTE = i18n.mark("【刺客】あなたは{faction}の{title}。{faction}の命を受け、{faction}の敵である{player}を討つために来た。"
                 "言葉で引き下がることはなく、話が済めば力ずくで決着をつけるつもりでいる。")

# 前の版は会話の記法の英語（`END_TEXT_EN`）を別に持っていた。今は本文を lang/ から引き、頭はローダが付ける（`end_text`）。
#: プロンプトに入る呼び名の予備（主人公・街。肩書きの予備は `DEFAULT_TITLE` で、台帳には原文のまま書く）。
PLAYER_FALLBACK = i18n.mark("旅人")
TOWN_FALLBACK = i18n.mark("この街")
#: 刺客の profile の頭（勢力と肩書き）と、来歴の `incident` の刺客の呼び名。
#: 人物と台帳に書く語なので、引く言語は前の版と同じ今のプロンプトの言語。
PROFILE_HEAD = i18n.mark("{faction}の{title}。{profile}")
HUNTER_NAME = i18n.mark("{faction}の{title}")
#: 肩書きと口調の上限（字）。英語は日本語の1字がおよそ2.5字に当たる見積もり（16 → 40、120 → 300）。
#: 表に無い言語は英語の値（`prompt_pick`）。
TITLE_MAX_BY_LANGUAGE = {"ja": 16, "en": 40}
SPEECH_STYLE_CHARS = {"ja": 120, "en": 300}
#: 答えの名前と人物の欄を切る字数（言語コード → 欄 → 字数）。日本語の値は前の版の値（ローダの `npcs` の既定）。
#: 英語の値は `320_` の `TEXT_LIMITS` と同じ（英語の答えが日本語の字数で切れて欠けていたため）。
#: 名前は立ち絵のフォルダ名になるので上限を残す。表に無い言語は英語の値（日本語より短い字数で切らないため）。
TEXT_LIMITS = {
    "ja": {"name": 24, "profile": 400, "personality": 400, "look_description": 400},
    "en": {"name": 40, "profile": 900, "personality": 500, "look_description": 600},
}
MANAGER_NAME = "mod_town_factions_hunter"
COMPOSE_TIMEOUT = 90.0
COMPOSE_MAX_TOKENS = 900
TITLE_MAX = 16
TAKEN_NAMES_MAX = 20
#: ゲームが人物の難易度を切る上限（`scripts.functions.clamp_npc_difficulty_value`。10-21 に実測）
DIFFICULTY_MAX = 76
OPENING_TTL = 120.0
IDLE_TIMEOUT = 60.0
#: 呼び止めの待ちを「まだ待っている」とみなす長さ（秒）。待ちの上限に、取りやめを確かめる間のゆとりを足す
WAITING_TTL = IDLE_TIMEOUT + 10.0
#: 戦闘の印のうち、台帳の刺客の行にも写す鍵（起動し直し・注入し直しの後に戦闘の続きで印を立て直す）
FIGHT_KEYS = ("npc", "faction", "area", "wanted", "faction_name", "title", "name", "base_hp")
BATTLE_CLS = "BattleStartManager"
SPECIFIC_ENEMY = "specific"
CATEGORIES = npcs.LOOK_CATEGORIES   # 立ち絵の見た目の種類（ローダの npcs が持つ）

PROMPT = (
    "あなたはゲームの世界で、ある勢力が主人公のもとへ差し向ける刺客の人物を1人考える係です。\n"
    "勢力: {faction}（{kind}）\n"
    "勢力の説明: {note}\n"
    "この勢力は主人公「{player}」を敵とみなしている。{title_line}\n"
    "舞台となる街: {town}\n"
    "街の様子: {notes}\n"
    "この土地の強さの目安: 難易度{difficulty}（0〜76。大きいほど強い）\n"
    "既にいる人物（名前をかぶらせない）: {taken}\n"
    "\n"
    "次の項目を考えてください。\n"
    "- title: {language}。勢力の中での役職や肩書き。勢力の種類と説明に合わせる（例の形式:「異端審問官」「回収官」「執行人」）\n"
    "- name: {language}。この人物の名前。役職は含めない\n"
    "- profile: {language}。経歴と、勢力の命で主人公を討ちに来た経緯。2〜3文\n"
    "- personality: {language}。性格。1〜2文\n"
    "- speech_style: {language}。口調の特徴。1文\n"
    "- look_description: {language}。見た目。1〜2文\n"
    "- category: 英語。次のどれか1つ: {categories}\n"
    "- look: 英語。外見を表す短い句を5つ、カンマ区切り。1つ目は category と同じ語にする\n"
)


clean_text = npcs.clean_text


clean_name = npcs.clean_name


clean_category = npcs.clean_category


clean_look = npcs.clean_look


def end_text(name, lang=None):
    """刺客の会話を閉じるときの end_text。`lang` を省けば世界の言語。本文の訳の無い言語は英語。"""
    lang = lang or i18n.context().world
    return i18n.action_text(t(END_BODY, name=name, _lang=lang), lang)


def prompt_text(text, lang=None):
    """ゲームのプロンプトに足す文 `text`（原文）の、言語 `lang`（省けば今のプロンプトの言語）の形（埋めない）。

    第一声・会話の notes では、`lang` にリクエストの言語を渡す。表に無い言語は英語（TECH.md §5.17）。
    """
    return t(text, _lang=lang or llm.prompt_language())


def prompt_pick(table, lang=None):
    """言語ごとの値の表（字数）から言語 `lang`（省けば今のプロンプトの言語）の値。表に無い言語は英語の値。"""
    return t.pick(table, _lang=lang or llm.prompt_language())


def text_limit(field, lang=None):
    """答えの欄 `field` を切る字数。`lang` を省けば今のプロンプトの言語。"""
    return prompt_pick(TEXT_LIMITS, lang)[field]


def prompt_title(title, lang=None):
    """プロンプトに入れる肩書き。既定の予備（`DEFAULT_TITLE`）のときだけ言語 `lang` の語にする。"""
    return prompt_text(DEFAULT_TITLE, lang) if title == DEFAULT_TITLE else title


def summary_lines(fight, lang="ja"):
    """刺客との戦闘の締めの頼みで差し替える `(ゲームの文の日本語の目印, 埋めた文)` の並び。

    文は言語 `lang`（足す先のプロンプトの言語）の形で引き、肩書きは `prompt_title` で同じ言語にする。
    """
    title = prompt_title(fight["title"], lang)
    return [(old, prompt_text(new, lang).format(faction=fight["faction_name"], title=title, name=fight["name"]))
            for old, new in SUMMARY_LINES]


def shown_title(title):
    """物語欄に出す肩書き。既定の予備（`DEFAULT_TITLE`）のときだけ画面の言葉で引く（LLM が付けた肩書きは書いたまま）。"""
    return t(DEFAULT_TITLE) if title == DEFAULT_TITLE else title


def install(env):
    """`env`: ctx, write, worlds, ensure(app), cfg()（いまの世界の設定）, notify(key), rules, owner, rng。

    戻り値は会話に足す文を返す関数（`note(app, 台帳, 相手の id, 主人公の名前)`。`notes` の中から呼ぶ）。
    """
    ctx, write, worlds, rules = env.ctx, env.write, env.worlds, env.rules
    screen = ui.Screen(ctx, write, tag="hunter")
    rng = getattr(env, "rng", None) or random.Random()
    owner = env.owner + ":hunter"
    state = {"fight": None, "waiting": None, "making": False, "accepting": False}
    arrivals.install(ctx, write)
    # 刺客が起こした会話の第一声の差し替えは、ローダの第一声の予約（`arrivals.opening`）に預ける（TECH.md §3.3.21）。
    arrivals.install_opening(ctx, write)

    # 世界に居る冒険者の刺客と、作った刺客の前での仲間の反応（`adventurers.py`。進行はローダの窓口 `showdown`）
    def appeared(app):
        """刺客が現れた。次の刺客までの日数は現れた日から数え、ここで引き直す（基準から増減し、最低の日数は空ける）。"""
        key, cfg = worlds.playthrough(app), env.cfg()
        with worlds.lock:
            ledger = worlds.load(key)
            ledger["hunter_day"] = ui.game_day(app)
            ledger["hunter_gap"] = rules.roll_hunter_gap(cfg["HUNTER_GAP_DAYS"], cfg["HUNTER_GAP_SPREAD_DAYS"],
                                                         cfg["HUNTER_GAP_MIN_DAYS"], rng)
            worlds.save(key)

    def met(app, npc_id):
        """作った刺客が呼び止めた。会話の中と控え、次の刺客までの日数を引き直す。"""
        key = worlds.playthrough(app)
        with worlds.lock:
            row = rules.hunter_of(worlds.load(key), npc_id)
            if row is not None:
                row["status"] = rules.HUNTER_MET
                worlds.save(key)
        appeared(app)

    env.appeared, env.met, env.pick_rng, env.prompt_text = appeared, met, rng, prompt_text
    env.opening = lambda app, mark, lang: opening_text(
        types.SimpleNamespace(app=app, lang=lang), dict(mark, faction=mark["faction_name"]))
    env.situation = lambda app, npc_id, lang: note(
        app, env.ensure(app) or {}, npc_id, ui.player_name(app, prompt_text(PLAYER_FALLBACK, lang)), lang) or ""
    sent = adventurers.install(env)

    # ------------------------------------------------------------ 読む
    def character(app, npc_id):
        return ui.character_of(app, npc_id)

    def alive(app, npc_id):
        """引ける人物で、死の印が無い（人物が引けなければ生きていないとみなす）。"""
        found = character(app, npc_id)
        return found is not None and not npcs.is_dead(found)

    def place_of(app):
        """`(土地, 土地の id, 施設の id)`。読めなければ None。"""
        facility = ui.current_facility(app)     # ロード直後の施設 id の文字列も引き当てる
        facility_id = getattr(facility, "id", None)
        area = ui.current_area(app)
        area_id = ui.area_id_of(area)
        if area is None or area_id in (None, "") or facility_id in (None, ""):
            return None
        return area, str(area_id), str(facility_id)

    def area_difficulty(app, area):
        functions = sys.modules.get("scripts.functions")
        average = getattr(functions, "get_area_average_difficulty", None)
        try:
            value = average(area, getattr(app, "world", None)) if callable(average) else None
        except Exception:
            ctx.log_exc("town factions: get_area_average_difficulty failed")
            value = None
        if not frames.is_number(value):
            return 20
        return min(DIFFICULTY_MAX, max(1, int(round(value))))

    exp_level_for = npcs.exp_level

    def faction_here(app, ledger):
        """いまの街の勢力 `(勢力, 段階)`。勢力の街でなければ `(None, None)`。"""
        found = place_of(app)
        if found is None:
            return None, None
        faction_id = rules.faction_of_town(ledger, found[1])
        faction = rules.faction_by_id(ledger, faction_id) if faction_id else None
        if faction is None:
            return None, None
        row = (ledger.get("standing") or {}).get(faction_id) or {}
        return faction, rules.standing_stage(row.get("score", 0))

    busy = ui.busy_flags                # 立っている忙しさの旗（ゲームの旗の表はローダの ui.BUSY_FLAGS）

    def waiting_now():
        """呼び止めを待っている刺客の id。待っていなければ None（取りやめ・時間切れで戻らなかった印は古くなったら捨てる）。"""
        held = state["waiting"]
        if held is None:
            return None
        if _now() - held[1] > WAITING_TTL:
            state["waiting"] = None
            return None
        return held[0]

    # ------------------------------------------------------------ 着いたとき
    def arrived(app):
        ledger = env.ensure(app)
        if not ledger or ledger.get("status") != rules.READY:
            return
        faction, stage = faction_here(app, ledger)
        if faction is None:
            return
        cfg = env.cfg()
        rate = rules.hunter_rate(stage, cfg["HUNTER_HOSTILE_RATE"], cfg["HUNTER_WARY_RATE"])
        if rate <= 0:
            return
        if waiting_now() is not None:
            return                  # 前の到着で呼び止めを待っている
        if showdown.engaged(app):
            return                  # ほかの対決（ライバルなど）がある。続けて2人に襲われないよう、この回は見送る
        key = worlds.playthrough(app)
        day = ui.game_day(app)
        with worlds.lock:
            waiting = rules.waiting_hunter(ledger, faction["id"], lambda npc_id: alive(app, npc_id))
            row = rules.hunter_of(ledger, waiting) if waiting else None
        if row is not None and row.get("status") == rules.HUNTER_READY:
            # 作ってある刺客は、勢力の街に着いたらすぐに呼び止める（抽選は作るときに済んでいる）
            launch(app, waiting)
            return
        gap = rules.hunter_gap_of(ledger, cfg["HUNTER_GAP_DAYS"], cfg["HUNTER_GAP_SPREAD_DAYS"],
                                  cfg["HUNTER_GAP_MIN_DAYS"])
        if not rules.hunter_due(ledger.get("hunter_day"), day, gap):
            return
        if state["making"]:
            return                  # 前の到着で作っている途中
        roll = rng.randint(1, 100)
        if roll > rate:
            write("hunter: {} roll {} > {}% ({}, {})".format(
                key, roll, rate, faction["name"], rules.STANDING_NAMES[stage]))
            return
        # 次の刺客までの日数（`hunter_day`）は、実際に現れたとき（`launch` の `start`）に書く。
        # ここで書くと、作るのに失敗した・呼び止めを取りやめたときも次まで待たされた
        if waiting:
            write("hunter: {} {} comes back ({})".format(key, waiting, faction["name"]))
            launch(app, waiting)
            return
        found = place_of(app)
        if rng.randint(1, 100) <= cfg["HUNTER_ADVENTURER_PCT"]:
            here = faction["id"]

            def left_town():
                now, _stage = faction_here(app, env.ensure(app) or {})
                return None if now is not None and now["id"] == here else "left the town of the faction"
            if sent["send"](app, ledger, faction, ARRIVAL_PRIORITY, left_town):
                write("hunter: {} roll {} <= {}%; an adventurer comes for {}".format(key, roll, rate, faction["name"]))
                return
        write("hunter: {} roll {} <= {}%; making a hunter of {} in area {}".format(
            key, roll, rate, faction["name"], found[1]))
        # 作る前に申し出る。作る間に、同じ到着で `300_` が店の主に話しかけさせていた（実機）
        arrivals.offer(app, owner, ARRIVAL_PRIORITY)
        # 作る間は待機表示を出す。移動の処理の中でも、ゲームはもう選択肢を押せる状態に戻しており、
        # 作っている間に次の移動ができて2人目を作り始めた（実機）。人物を足す間に保存が走らないようにもする
        state["making"] = True
        screen.busy_on(app)
        made = False
        try:
            made = make({"app": app, "key": key, "faction": faction["id"], "area": found[1],
                         "facility": found[2]})
        finally:
            state["making"] = False
            screen.busy_off(app)
            if not made:
                arrivals.withdraw(app, owner)

    def make(job):
        """刺客を作る（移動の処理のスレッドで。LLM を待つ間ゲームは待機表示のまま）。できたら呼び止める。"""
        app, key = job["app"], job["key"]
        if worlds.playthrough(app) != key:
            write("hunter: {} skipped (another save was loaded)".format(key))
            return False
        ledger = env.ensure(app)
        faction = rules.faction_by_id(ledger or {}, job["faction"])
        if faction is None:
            return False
        area = ui.world_areas(app).get(job["area"]) if isinstance(ui.world_areas(app), dict) else None
        area = area or ui.current_area(app)
        difficulty = area_difficulty(app, area)
        level, boost, target = strength_of(app, job["area"], difficulty)
        # 人物の詳細を作る難易度もレベルに合わせる（ゲームが人物の難易度を切る上限まで）
        difficulty = min(DIFFICULTY_MAX, max(difficulty, level - 1))
        fields = compose(app, ledger, faction, area, difficulty)
        if fields is None:
            write("hunter: the LLM gave no usable hunter")
            return False
        if worlds.playthrough(app) != key:
            write("hunter: {} dropped (another save was loaded while asking)".format(key))
            return False
        title = fields.pop("title")
        fields["experience_level"] = level
        npc_id = modnpc.create(app, env.owner, fields, job["area"], job["facility"], hireable=False,
                               config={"level_of_detail": 1, "difficulty_level": difficulty}, write=write)
        if npc_id is None:
            write("hunter: cannot put the hunter into the world")
            return False
        made = character(app, npc_id)
        detail = getattr(app, "generate_npc_detail", None)
        if made is not None and callable(detail):
            try:
                detail(made)            # HP・スキル・立ち絵（埋めないまま戦闘に出すと落ちる）
            except Exception:
                ctx.log_exc("town factions: generate_npc_detail failed for the hunter")
            made = character(app, npc_id)       # ゲームは詳細を埋めた後に実体を作り直すことがある
        if made is not None:
            strengthen(made, level, boost)
        modnpc.snapshot_all(app, write=write)   # 次の保存より前に落ちても、詳細を埋める前の姿で戻らないように
        name = ui.character_name(app, npc_id, fallback=fields["name"])
        with worlds.lock:
            ledger = worlds.load(key)
            rules.hunters_of(ledger)[str(npc_id)] = {
                "faction": faction["id"], "name": name, "title": title, "town": job["area"],
                "status": rules.HUNTER_READY, "day": ui.game_day(app)}
            worlds.save(key)
        write("hunter: {} made {} {!r} ({}の{}) in area {} (difficulty {}, Lv {}, target Lv {}, boost x{:.2f}; "
              "hp {} atk {} mag {})".format(
                  key, npc_id, name, faction["name"], title, job["area"], difficulty, level, target, boost,
                  getattr(made, "max_hp", None), getattr(made, "attack_power", None),
                  getattr(made, "magic_power", None)))
        launch(app, str(npc_id))
        return True

    def strength_of(app, area_id, difficulty):
        """`(付けるレベル, 強さの倍率, 目標のレベル)`。主人公のレベルとその街の手配度から決める（`rules.hunter_target_level`）。"""
        cfg = env.cfg()
        player = getattr(app, "player", None)
        wanted = ui.lawfulness_of(ui.area_record(player, str(area_id)))
        target = rules.hunter_target_level(getattr(player, "experience_level", None), wanted,
                                           cfg["HUNTER_LEVEL_OFFSET"], cfg["HUNTER_WANTED_LEVEL"],
                                           floor_level=exp_level_for(difficulty),
                                           max_above=cfg["HUNTER_LEVEL_MAX_ABOVE"])
        level, boost = rules.hunter_level_and_boost(target)
        return level, boost, target

    def strengthen(made, level, boost):
        """作った刺客にレベルを付け、上限を超えた分の倍率を能力値と戦闘の値に掛ける。

        能力値は元の能力値（`original_ability_scores`）から、HP は `original_max_hp` から組み直されるので、
        両方に掛ける（10-21 に実測。`update_ability_scores` は元の能力値で上書きした）。
        """
        if getattr(made, "experience_level", None) != level:
            write("hunter: the detail set Lv {}; set to Lv {}".format(getattr(made, "experience_level", None), level))
            made.experience_level = level
        if boost <= 1.0:
            return
        for attr in ("original_ability_scores", "ability_scores"):
            scores = getattr(made, attr, None)
            if isinstance(scores, dict):
                setattr(made, attr, {k: int(round(v * boost)) if frames.is_number(v)
                                     else v for k, v in scores.items()})
        for attr in ("original_max_hp", "max_hp", "attack_power", "magic_power"):
            value = getattr(made, attr, None)
            if frames.is_number(value):
                setattr(made, attr, int(round(value * boost)))
        if isinstance(getattr(made, "max_hp", None), int):
            made.current_hp = made.max_hp

    def compose(app, ledger, faction, area, difficulty):
        structure = llm.create_structure(
            ctx, "ModFactionHunter",
            {"title": (str, ...), "name": (str, ...), "profile": (str, ...), "personality": (str, ...),
             "speech_style": (str, ...), "look_description": (str, ...), "category": (str, ...),
             "look": (str, ...)},
            label="faction hunter")
        player = ui.player_name(app, "主人公")
        standing = (ledger.get("standing") or {}).get(faction["id"]) or {}
        # 勢力内での呼び名は台帳には全文。プロンプトに入れるときだけ切る（`rules.title_for_prompt`）
        title_line = "勢力の者たちは主人公を「{}」と呼んでいる。".format(rules.title_for_prompt(standing["title"])) \
            if standing.get("title") else ""
        # 頼みに見せる既存の名前も、答えを弾く判定（下）と同じ集め方にする（`modnpc.names_in_use`）
        taken = list(modnpc.names_in_use(app))[-TAKEN_NAMES_MAX:]
        # プロンプトは日本語のまま。項目の言語の名前と出力の言語の指示だけを今のプロンプトの言語にする（TECH.md §5.3）
        prompt = PROMPT.format(
            faction=faction["name"], kind=faction.get("kind") or "勢力", note=faction.get("note") or "",
            player=player, title_line=title_line, town=getattr(area, "name", "") or "",
            notes=clean_text(area_notes(area), None), difficulty=difficulty,     # 街の様子は材料なので切らない
            taken="、".join(taken) or "なし", categories=", ".join(CATEGORIES),
            language=llm.language_name())
        data = llm.ask(ctx, MANAGER_NAME, llm.add_language_rule([{"role": "user", "content": prompt}]),
                       timeout=COMPOSE_TIMEOUT, structure=structure, max_tokens=COMPOSE_MAX_TOKENS,
                       label="faction hunter", write=write)
        if not isinstance(data, dict):
            return None
        name = clean_name(data.get("name"), text_limit("name"))
        title = clean_name(data.get("title"), prompt_pick(TITLE_MAX_BY_LANGUAGE)) or "刺客"
        # かぶりは実行時の名簿・セーブの素データ・MOD の人物まで見る（`modnpc.names_in_use`）。
        # 名簿だけだと、まだ実体になっていない人や 330/331 の主と同じ名前ができ、名前で引く所で別人に当たる
        if not name or name in modnpc.names_in_use(app):        # 答えを待つ間に増えた名前も見る
            write("hunter: unusable name {!r}".format(data.get("name")))
            return None
        category = clean_category(data.get("category"))
        return {"name": name, "title": title,
                "profile": prompt_text(PROFILE_HEAD).format(
                    faction=faction["name"], title=prompt_title(title),
                    profile=clean_text(data.get("profile"), text_limit("profile"))),
                "personality": clean_text(data.get("personality"), text_limit("personality")),
                "speech_style": clean_text(data.get("speech_style"), prompt_pick(SPEECH_STYLE_CHARS)),
                "look_description": clean_text(data.get("look_description"), text_limit("look_description")),
                "category": category, "look": clean_look(data.get("look"), category),
                "job": "adventure", "age": 30, "experience_level": exp_level_for(difficulty)}

    area_notes = npcs.area_notes

    # ------------------------------------------------------------ 呼び止める
    def launch(app, npc_id):
        manager_cls = ui.cls_of("ConversationStartManager")
        if manager_cls is None:
            write("hunter: ConversationStartManager not found")
            return
        arrivals.offer(app, owner, ARRIVAL_PRIORITY)
        state["waiting"] = (npc_id, _now())

        def gone():
            reason = why_gone()
            if reason:
                state["waiting"] = None
            return reason

        def why_gone():
            ledger = env.ensure(app)
            row = rules.hunter_of(ledger or {}, npc_id)
            if row is None or not alive(app, npc_id):
                return "the hunter is gone"
            faction, _stage = faction_here(app, ledger)
            if faction is None or faction["id"] != row.get("faction"):
                return "left the town of the faction"
            buttons = getattr(app, "buttons", None)
            if not modfacility.is_top_screen(buttons):
                # 着いた先で衛兵に見つかった画面（大人しく捕まる／抵抗する！）の上から呼び止めていた（実機。`300_` と同じ判定）
                return "not on the facility screen {}".format([ui.spec_cls_name(entry) for entry in buttons or []])
            return None

        def start():
            state["waiting"] = None
            reason = gone()
            if reason:
                write("hunter: {} not launched ({}); waits for the next arrival".format(npc_id, reason))
                arrivals.withdraw(app, owner)
                return
            doing = busy(app)
            if doing:
                write("hunter: {} not launched (busy {}); waits for the next arrival".format(npc_id, doing))
                arrivals.withdraw(app, owner)
                return
            top = arrivals.winner(app)
            if top not in (None, owner):
                write("hunter: {} yielded to {}; waits for the next arrival".format(npc_id, top))
                return
            key = worlds.playthrough(app)
            with worlds.lock:
                ledger = worlds.load(key)
                row = rules.hunter_of(ledger, npc_id)
                faction = rules.faction_by_id(ledger, row.get("faction")) or {}
                again = row.get("status") == rules.HUNTER_ESCAPED
            name = row.get("name") or ui.character_name(app, npc_id)
            area = ui.current_area(app)
            mark = {"npc": npc_id, "town": getattr(area, "name", "") or "",
                    "faction": faction.get("name", ""), "title": row.get("title") or "刺客", "again": again}
            appear = t(APPEAR_TEXT, faction=faction.get("name", ""),
                       title=shown_title(row.get("title") or DEFAULT_TITLE), name=name)
            if sent["split"](app, row.get("faction")):
                # 同じ勢力に属する仲間が不服のまま同行している。仲間の反応を見せるので `showdown` に進めてもらう
                arrivals.withdraw(app, owner)
                # 現れたと控えるのも登場の文も、会話が始まるときに任せる（待つ間に取りやめたら、次の到着でまた来る）
                sent["launch_made"](app, npc_id, dict(mark, faction=row.get("faction"), faction_name=mark["faction"]),
                                    appear, ARRIVAL_PRIORITY, why_gone)
                return
            met(app, npc_id)
            screen.say(app, appear)
            # 第一声は、この刺客との会話（相手の id が同じ）のときだけ「呼び止めて勝負を挑む」に差し替える。
            # 始まらなかった会話の予約は、次の会話の始まりで窓口が捨てる（別の相手の第一声を書き替えない）
            arrivals.opening(app, owner, npc_id, lambda call: opening_text(call, mark), ttl=OPENING_TTL,
                             write=write)
            write("hunter: {} launch process_choice(ConversationStartManager, {!r})".format(npc_id, name))
            try:
                app.process_choice(manager_cls(app, npc_id), name)
            except Exception:
                ctx.log_exc("town factions: cannot start the hunter's conversation")
                arrivals.cancel_opening(owner)
                arrivals.withdraw(app, owner)

        screen.when_idle(app, start, timeout=IDLE_TIMEOUT, cancel_if=gone, tag="hunter")

    def opening_text(call, mark):
        """刺客が起こした会話の第一声（窓口 `arrivals.opening` が差し替えの時に呼ぶ。`300_` と同じ形）。"""
        # 第一声のプロンプトの言語の文を入れる（`prompt_text`）。言語は窓口が渡すリクエストの言語
        # （`call.lang`。包んだ第一声の関数のモジュールの言語）。前の版のローダには無いので今のプロンプトの言語
        lang = getattr(call, "lang", None)
        player = ui.player_name(call.app, prompt_text(PLAYER_FALLBACK, lang))
        close = prompt_text(OPENING_AGAIN if mark.get("again") else OPENING_FIRST, lang)
        text = prompt_text(OPENING, lang).format(
            player=player, town=mark["town"] or prompt_text(TOWN_FALLBACK, lang),
            faction=mark["faction"], title=prompt_title(mark["title"], lang), close=close.format(player=player))
        write("hunter: opening for {} -> {!r}".format(mark["npc"], text[:60]))
        return text

    def note(app, ledger, npc_id, player, lang=None):
        """会話に足す文（`notes` の中から呼ぶ。`lang` はリクエストの言語）。刺客でなければ None。"""
        row = rules.hunter_of(ledger, npc_id)
        if row is None or row.get("status") not in rules.HUNTER_ALIVE:
            return None
        faction = rules.faction_by_id(ledger, row.get("faction")) or {}
        return prompt_text(NOTE, lang).format(
            faction=faction.get("name", ""), title=prompt_title(row.get("title") or DEFAULT_TITLE, lang),
            player=player)

    # ------------------------------------------------------------ 「会話を終了する」を「受けて立つ」に
    # 刺客との会話は、ゲームの「会話を終了する」（spec はそのまま）を「受けて立つ」の文言で出すだけにする
    # （窓口 `choices` の `claim`。TECH.md §3.3.14）。ほかの MOD のボタンも窓口が出さない。
    # 窓口はゲームのボタンを書き換えないので、セーブには「会話を終了する」が残り、ロードの後は組み直しで
    # 「受けて立つ」に戻る。MOD の無い起動では普通に会話が閉じる。
    # 自前の無害な spec のボタンにした版は、ロードの後に印と相手が消え、押すとゲームが素の spec
    # （JustSetButtonToNormalPhase）を動かして会話が半端に抜けた（実機）
    def hunter_partner(app, entry):
        """そのボタンが生きている刺客との会話の「会話を終了する」なら相手の id。"""
        if ui.spec_cls_name(entry) != "ConversationEndManager":
            return None
        args = ui.spec_args(entry) or []
        partner = str(args[0]) if args else None
        if partner is None or not alive(app, partner):
            return None
        row = rules.hunter_of(env.ensure(app) or {}, partner)
        return partner if row is not None and row.get("status") in rules.HUNTER_ALIVE else None

    def claim(app, view):
        end_entry = view.end_entry
        npc_id = hunter_partner(app, end_entry) if end_entry is not None else None
        if npc_id is None:
            return None
        # 雇うのような会話のボタンも出さない（受けて立つほかに道を残さない）
        return [choices.Choice(t(FIGHT_LABEL), on_press=lambda app: accept(app, npc_id, end_entry), base=end_entry)]

    def accept(app, npc_id, entry):
        name = ui.character_name(app, npc_id)
        write("hunter: {} accepted the challenge".format(npc_id))

        def fight(app):
            cls = ui.cls_of(BATTLE_CLS)
            if cls is None:
                write("hunter: BattleStartManager not found")
                state["accepting"] = False
                screen.busy_off(app)
                return
            try:
                phase = cls(app, SPECIFIC_ENEMY, [str(npc_id)])
            except Exception:
                ctx.log_exc("town factions: cannot build the hunter's battle")
                state["accepting"] = False
                screen.busy_off(app)
                return
            write("hunter: {} battle starts".format(npc_id))
            # 待機表示を解いてから戦闘へ。元の選択肢は塗り直さない（戦闘が自分の選択肢を組む）
            state["accepting"] = False
            screen.busy_off(app, restore=False)
            screen.start_phase(app, phase, t(FIGHT_CHOICE, name=name))

        def abort(reason):
            write("hunter: could not close the talk ({})".format(reason))
            state["accepting"] = False
            screen.busy_off(app)

        # 会話を閉じると、ゲームは会話の前の一覧（街の選択肢）を組み直す。戦闘を始めるまでの間にそれが一瞬見えた。
        # 閉じる前から待機表示で覆い、戦闘を始めるところで解く（`301_` が掲示板へ移るときと同じ）。
        # 会話の終了処理が選択肢を組み直して塗るときも覆い直す（`cover_after_refresh`。覆うだけでは 0.8 秒ほど見えた。実機）
        state["accepting"] = True
        screen.busy_on(app)
        screen.end_conversation(app, entry, fight, end_text=end_text(name),
                                on_abort=abort)
        return None

    # 「受けて立つ」だけにするのは `claim`。ほかの MOD の足すボタンも出ない
    # （`301_` が「依頼を受ける（話を切り上げる）」を足し、戦わずに抜けられた。実機）
    def rearm_in_battle(app, why):
        """戦闘中で印が無ければ、台帳から立て直す（`rearm`）。

        ロードの直後（`load_game_new` を抜けた時点）には、まだ敵が戻っていない。続きの戦闘の画面では
        `current_enemy_dict` に刺客が名前の鍵で居て、`id` は None だった。続きの戦闘の画面は組み直しを通らず、
        読み込んですぐ「逃げる」を押すと、ゲームが敵を空にしてから戦闘を終え、決着が付かなかった（10-21 の実機）。
        戦闘の画面でボタンが押されたとき（窓口の `intercept`。敵はまだ居る）と、組み直すときに見る。
        """
        if state["fight"] is not None or not getattr(app, "in_battle", None):
            return
        try:
            rearm(app, why)
        except Exception:
            ctx.log_exc("town factions: cannot re-arm the hunter's fight ({})".format(why))

    def rearm_on_refresh(app, buttons):
        rearm_in_battle(app, "battle screen")

    def cover_after_refresh(app):
        """受けて立ってから戦闘を始めるまでに組み直された選択肢を、待機表示で覆い直す（塗られる前のフレームで）。"""
        if state["accepting"]:
            screen.busy_on(app)

    def rearm_on_press(app, entry, button_index):
        rearm_in_battle(app, "press")
        return None                     # 押下は握らない

    choices.provide(ctx, screen, refresh=rearm_on_refresh, after=cover_after_refresh, intercept=rearm_on_press,
                    claim=claim,
                    priority=CLAIM_PRIORITY, owner=owner)

    # ------------------------------------------------------------ 戦闘
    def battle_start(call):
        """戦闘を組んだ後（窓口 `battles` の `BUILD` の after。TECH.md §3.3.21）。

        刺客との戦闘を見分ける（受けて立った戦闘も、会話の自由行動から入った戦闘も）。
        引数（app・enemy_type・enemy_content）は窓口が名前でも位置でも読んで `call` に載せる。
        """
        app, enemy_type, content = call.app, call.enemy_type, call.enemy_content
        state["fight"] = None             # 前の戦闘の印を持ち越さない（ゲームオーバーの後など）
        if enemy_type != SPECIFIC_ENEMY or not isinstance(content, (list, tuple)) or app is None:
            return
        ledger = env.ensure(app)
        for npc_id in content:
            row = rules.hunter_of(ledger or {}, npc_id)
            if row is None or row.get("status") not in rules.HUNTER_ALIVE:
                continue
            area = ui.current_area(app)
            area_id = str(ui.area_id_of(area))
            record = ui.area_record(getattr(app, "player", None), area_id)
            faction = rules.faction_by_id(ledger, row.get("faction")) or {}
            wanted = ui.lawfulness_of(record)
            if wanted is None:
                # 記録が無い街。戦闘でゲームが記録を作って下げても、逃げた後に素の平常値へ戻せるように控える
                wanted = rules.NORMAL_LAWFULNESS
            state["fight"] = {"npc": str(npc_id), "faction": row.get("faction"), "area": area_id,
                              "wanted": wanted, "faction_name": faction.get("name", ""),
                              "title": row.get("title") or "刺客", "name": row.get("name") or ""}
            state["fight"].update(raise_for_party(app, npc_id))
            key = worlds.playthrough(app)
            with worlds.lock:
                row = rules.hunter_of(worlds.load(key), npc_id)
                row["status"] = rules.HUNTER_FIGHTING
                row["fight"] = {name: state["fight"][name] for name in FIGHT_KEYS if name in state["fight"]}
                worlds.save(key)
            write("hunter: {} fight armed in area {} (wanted {})".format(npc_id, area_id, state["fight"]["wanted"]))
            break

    battles.on(owner, ctx, (battles.BUILD,), after=battle_start, write=write)

    def party_factor(app):
        companions = len(list(ui.party_member_ids(app)))
        return companions, rules.party_hp_factor(companions, env.cfg()["HUNTER_PARTY_HP_PERCENT"])

    def raise_for_party(app, npc_id):
        """戦闘の始まり。刺客の元の HP を控え、敵の体力と一撃に率を掛ける MOD が居なければ、仲間の数だけ HP を増やす。

        一撃の重さは変えないので、ソロの釣り合いは崩さない。仲間がいると刺客は1〜2手で倒れていた（10-21 の試算）。
        仲間の数は戦うたびに変わりうるので、作るときではなく戦闘の始まりに掛け、決着で戻す（`lower_after_fight`）。
        率を掛ける MOD（`319_`）が居るときは、その MOD が窓口に率を聞いて掛ける（`hunter_hp_percent`）。
        ここでも掛けると二重に伸びた（実機。1392 → 3480 → 8700）。
        """
        found = character(app, npc_id)
        base = getattr(found, "original_max_hp", None)
        if not isinstance(base, int) or isinstance(base, bool) or base <= 0:
            base = getattr(found, "max_hp", None)
        if not isinstance(base, int) or isinstance(base, bool) or base <= 0:
            return {}
        kept = {"base_hp": base}
        if combat.enemy_scaler():
            return kept
        companions, factor = party_factor(app)
        if factor <= 1.0:
            return kept
        current = getattr(found, "current_hp", base)
        boosted = int(round(base * factor))
        found.max_hp = boosted
        if frames.is_number(current) and current > 0:
            found.current_hp = max(1, int(round(boosted * min(1.0, current / float(base)))))
        write("hunter: {} hp x{:.2f} for {} companion(s): {} -> {}".format(npc_id, factor, companions, base, boosted))
        return kept

    def lower_after_fight(found, fight, won):
        """戦闘の間に伸ばした HP（こちらの仲間の分も、率を掛ける MOD の分も）を戻す。生き残ったら減った割合を保つ。

        刺客は戦闘の後も世界に残る人物なので、率を掛ける MOD が元の HP（`original_max_hp`）まで伸ばしたまま残ると、
        逃げた刺客は次の戦闘で伸びた値から始まる。
        """
        base = fight.get("base_hp")
        if found is None or not isinstance(base, int) or isinstance(base, bool) or base <= 0:
            return
        current, top = getattr(found, "current_hp", None), getattr(found, "max_hp", None)
        found.max_hp = base
        if isinstance(getattr(found, "original_max_hp", None), int):
            found.original_max_hp = base
        if not won and frames.is_number(current) and isinstance(top, (int, float)) and top > 0:
            found.current_hp = max(1, int(round(base * max(0.0, min(1.0, current / float(top))))))

    def fighting_hunter(app, enemy):
        """いま戦っている刺客なら True（敵の一覧の人物そのものか、名前が同じ。読み直した敵は id が None だった。実機）。"""
        fight = state["fight"]
        if fight is None or enemy is None:
            return False
        if enemy is character(app, fight["npc"]):
            return True
        name = enemy.get("name") if isinstance(enemy, dict) else getattr(enemy, "name", None)
        return bool(name) and name == fight.get("name")

    def hunter_hp_percent(app, enemy):
        """窓口 `combat`: 刺客の体力の率（刺客の率 × 仲間の分）。刺客でなければ None。"""
        if not fighting_hunter(app, enemy):
            return None
        companions, factor = party_factor(app)
        percent = env.cfg()["HUNTER_HP_PERCENT"] * factor
        write("hunter: {} hp x{:g}% ({} companion(s))".format(state["fight"]["npc"], percent, companions))
        return percent

    def hunter_damage_percent(app, enemy):
        """窓口 `combat`: 刺客の一撃の強さの率。刺客でなければ None。"""
        if not fighting_hunter(app, enemy):
            return None
        return env.cfg()["HUNTER_DAMAGE_PERCENT"]

    # 窓口の持ち主は MOD のフォルダ名（ローダが起動のたびに、適用されなかった MOD の分をこの名前で外す）
    combat.declare_enemy(combat.ENEMY_HP, hunter_hp_percent, owner=env.owner, write=write)
    combat.declare_enemy(combat.ENEMY_DAMAGE, hunter_damage_percent, owner=env.owner, write=write)

    def enemy_ids(app):
        """いまの戦闘の敵の id と名前（`current_enemy_dict`。特定の人物との戦闘では敵はその人物そのもの）。"""
        enemies = getattr(app, "current_enemy_dict", None)
        found = set()
        if not isinstance(enemies, dict):
            return found
        for name, enemy in list(enemies.items()):
            found.add(str(name))
            npc_id = enemy.get("id") if isinstance(enemy, dict) else getattr(enemy, "id", None)
            if npc_id is not None:
                found.add(str(npc_id))
        return found

    def rearm(app, why):
        """戦闘の印が無いのに、戦っている刺客がいまの戦闘の敵に居れば、台帳から印を立て直す。

        印はメモリにしか無いので、刺客との戦闘の途中で起動し直す・注入し直すと消える。続きの戦闘はセーブのボタンから
        始まり `BattleStartManager.__init__` を通らないので、立て直さないと決着（討った・逃げた）が付かない。
        """
        if state["fight"] is not None or app is None:
            return
        present = enemy_ids(app)
        if not present:
            return
        ledger = env.ensure(app) or {}
        here = str(ui.area_id_of(ui.current_area(app)))
        for npc_id, row in list((ledger.get("hunters") or {}).items()):
            if not isinstance(row, dict) or row.get("status") != rules.HUNTER_FIGHTING:
                continue
            saved = row.get("fight")
            if not isinstance(saved, dict):
                continue
            # 名前だけの一致は、戦った街に居るときに限る（別の戦闘の同じ名前の敵に印を立てない）
            by_name = (row.get("name") or "") in present and str(saved.get("area")) == here
            if not (str(npc_id) in present or by_name):
                continue
            state["fight"] = dict(saved, npc=str(npc_id))
            write("hunter: {} fight re-armed ({}; wanted {})".format(npc_id, why, saved.get("wanted")))
            return

    def after_load(call):
        """ロードの後（ローダの窓口 `loads`。TECH.md §3.3.21）。"""
        state["fight"] = None             # 読み込む前の周回の印を持ち越さない
        try:
            rearm(call.obj, "load")
        except Exception:
            ctx.log_exc("town factions: cannot re-arm the hunter's fight after the load")

    loads.on(owner, ctx, (loads.LOAD,), after=after_load, write=write)

    # 戦闘の終わり（ふつうの戦闘と自由行動からの戦闘。闘技場は刺客と戦わない）は窓口 `battles` に預ける（TECH.md §3.3.21）。
    def battle_end_before(call):
        try:
            rearm(call.app, "battle end")
        except Exception:
            ctx.log_exc("town factions: cannot re-arm the hunter's fight at the battle end")

    def battle_end_after(call):
        """`orig` が返った後だけ（投げた回は印を残す。前と同じ）。`call.end_type` は `orig` の後に読み直した値。"""
        fight, state["fight"] = state["fight"], None
        if fight is not None:
            try:
                settle(call.app, fight, call.end_type)
            except Exception:
                ctx.log_exc("town factions: cannot settle the hunter's battle")

    battles.on(owner, ctx, (battles.END_NORMAL, battles.END_FREE), before=battle_end_before,
               after=battle_end_after, write=write)

    # 戦闘の締めの頼みの差し替えはローダの窓口の後の段（`prompts.window(late=True)`。TECH.md §5.18）。
    # 前の版は送り口（`llm.wrap_outgoing`）で全部の頼みの本文を見ていた。後の段は窓口の書き換えの後に
    # 登録の新しい順で呼ばれるので、同じ頼みに書き足すほかの MOD との前後は前と同じ
    summary = prompts.window(owner, ctx, SUMMARY_MANAGER, write=write, late=True)

    @summary.edit
    def rewrite_summary(p):
        """刺客との戦闘の締めの頼みを、衛兵との戦闘の決め打ちから刺客との勝負に直す（`SUMMARY_LINES`）。"""
        fight = state["fight"]
        if fight is None:
            return
        hits = sum(1 for old, new in summary_lines(fight, p.lang) if p.replace(old, new))
        if hits:
            write("hunter: {} the battle summary told as the hunter's challenge ({}@{})".format(
                fight["npc"], p.manager, p.lang))

    def settle(app, fight, end_type):
        npc_id = fight["npc"]
        found = character(app, npc_id)
        hp = getattr(found, "current_hp", None)
        won = end_type == "won" or (frames.is_number(hp) and hp <= 0)
        lower_after_fight(found, fight, won)
        key = worlds.playthrough(app)
        cfg = env.cfg()
        with worlds.lock:
            ledger = worlds.load(key)
            row = rules.hunter_of(ledger, npc_id) or {}
            row.pop("fight", None)        # 決着が付いたら写した印は要らない
            faction = rules.faction_by_id(ledger, fight["faction"]) or {}
            if not won:
                row["status"] = rules.HUNTER_ESCAPED
                worlds.save(key)
                # ゲームは街での戦闘を衛兵との戦闘として扱い、逃げても手配度を 10 下げる（実機）。
                # 手配度が動くのは討ったときだけなので、戦闘の前へ戻す
                record = ui.area_record(getattr(app, "player", None), fight["area"])
                current = ui.lawfulness_of(record)
                after = rules.wanted_after_escape(fight["wanted"], current)
                if record is not None and current is not None and after != current:
                    ui.set_lawfulness(record, after)
                write("hunter: {} survived ({}, hp {}); comes back later; wanted {} -> {}".format(
                    npc_id, end_type, hp, current, after))
                return
            row["status"] = rules.HUNTER_DEAD
            # 前の版の刺客（セーブに居るゲームの人物）は印を立てるだけ（GAME.md §2.22）。今の刺客は下で世界から消す
            config = getattr(found, "config", None)
            if isinstance(config, dict):
                config["is_dead"] = True
            moves = rules.hunter_loss(ledger, fight["faction"], cfg["HUNTER_STANDING_LOSS"])
            rules.apply_moves(ledger, moves)
            _written, changed = rules.record_moves(
                ledger, moves, day=ui.game_day(app), kind=rules.HUNTER,
                incident=prompt_text(HUNTER_NAME).format(
                    faction=faction.get("name", ""), title=prompt_title(row.get("title") or DEFAULT_TITLE)))
            worlds.save(key)
        record = ui.area_record(getattr(app, "player", None), fight["area"])
        current = ui.lawfulness_of(record)
        after = rules.wanted_after(fight["wanted"], current, cfg["HUNTER_WANTED_LOSS"])
        if record is not None and current is not None and after != current:
            ui.set_lawfulness(record, after)
        write("hunter: {} defeated ({}); dead, standing {} wanted {} -> {} (before the fight {})".format(
            npc_id, end_type, moves, current, after, fight["wanted"]))
        if modnpc.is_mod_npc(npc_id):
            modnpc.unregister(env.owner, npc_id, app=app, write=write)
        if changed:
            env.notify(key)
        screen.say(app, t(WIN_TEXT, faction=faction.get("name", ""),
                          title=shown_title(row.get("title") or DEFAULT_TITLE)))

    def after_move(call):
        """施設に着いた後（ローダの窓口 `arrivals`。TECH.md §3.3.21）。"""
        try:
            if call.app is not None:
                arrived(call.app)
        except Exception:
            ctx.log_exc("town factions: hunter arrival failed")

    arrivals.on(owner, ctx, (arrivals.FACILITY,), after=after_move, write=write)

    return note


def _now():
    return time.monotonic()
