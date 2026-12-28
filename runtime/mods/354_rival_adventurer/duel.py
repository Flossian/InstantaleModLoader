# -*- coding: utf-8 -*-
"""ライバルとの勝負をゲームへ結び付ける。台帳と判定は `contest.py`、画面の中身は `view.py`、描くのは `window.py`。

`build(ctx, env)` が入口（`rival_adventurer.py`）から呼ばれ、入口が使う関数を束ねて返す。
`env` は入口の道具（世界の読み方・控え・画面）で、設定は `env.setting(名前)` で読む。

##### 流れ

1. 間（`CONTEST_GAP_DAYS`）が過ぎたら勝負を用意する（`prepare`）。賭けの品と挑む一言は背景で LLM に書かせる
2. ライバルの居る街のギルドに入ると、ライバルが勝負を持ちかける（入口の声かけ。話の種 `TOPIC`）
3. 会話中のボタンか画面左下の一覧から画面を開き、受けるか断るかを決める
4. 主人公が依頼を片付けたとき（`quest_cleared`）と、日を過ごしたとき（`stayed` / `days_passed`）にライバルが1回挑む
5. 先に着いた方の勝ち。品は勝ったときにゲームの `generate_item_from_item_data` で作る（それまでは控えの中だけ）

##### 決まり

- 勝負は全員で1つ。誰かと勝負をしている間と、決着か断った後の間（`CONTEST_GAP_DAYS`）は、ほかのライバルも持ちかけない。
  用意（`prepare`）は1人ずつ済ませておき、着いた街に居る人が持ちかける。`bucket` を受ける処理は、その人を
  `rivalry.focused` で前に出してから呼ぶ
- 控えを触る関数は、呼ぶ側が控えの錠を持ったまま呼ぶ。品を作る処理（`hand_over`）だけは錠の外で呼ぶ
  （生成の入口には品の絵を選ぶ処理などが乗り、時間がかかりうる）
- MOD なしのゲームの冒険者は持ち物が空なので、賭けの品は LLM に「その人の持ち物」として書かせる
- 金の額は、主人公の Lv と同じ難易度の依頼1件の報酬（ゲームの `get_quest_reward`）× 割合
"""
import sys
import types

from instantale_modloader import (absences, choices, frames, hudicons, i18n, ids, items, llm, modfacility, panels, stays,
                                  ui, value_limits)
from instantale_modloader import state as loader_state

from . import contest as contests
from . import pick
from . import rivalry
from . import view as view_mod
from . import window

t = i18n.translator(__file__)

ICON_KEY = "rival_adventurer"
ICON_FILES = ("icon_rival.png", "icon_rival_hover.png", "icon_rival_click.png")
ICON_ORDER = 35
#: ギルドでの声かけの種（持ちかける前の勝負。控えの `topics` には積まない）。
TOPIC = "contest"
#: 宿泊のほかで、ライバルが1回挑むまでに過ぎる日数（街の移動・労働・訓練など）。
IDLE_DAYS = 7
MANAGER_OFFER = "mod_rival_adventurer_contest"
MANAGER_LINE = "mod_rival_adventurer_line"
LLM_TIMEOUT = 90
#: 一言の暴走よけ（字）。超えたら文型にする。
LINE_RUNAWAY_CHARS = 600
#: 品の名前がこれより長ければ品にしない（答えの暴走よけ）。英語は日本語の1字がおよそ2〜3字に当たる。
ITEM_NAME_LIMITS = {"ja": 40, "en": 80}
#: 賭けの品の種類と珍しさ（身に着ける物か武器。並の品では賭けにならないので common は入れない）。
STAKE_KINDS = ("weapon", "wearable")
STAKE_RARITIES = ("rare", "magical", "epic")
FUNCTIONS_MODULE = "scripts.functions"
#: 報酬が読めないときの、Lv 1 あたりの額。
GOLD_PER_LEVEL = 40
GUILD_TYPE = "guild"
BOARD_CLASS = "DisplayQuestChoice"

# ---- 画面の文 ------------------------------------------------------------
TALK_LABEL = i18n.mark("勝負の話をする")
GUILD_LABEL = i18n.mark("ライバルと勝負する")
#: 画面左下の一覧の題。ライバルが居ても居なくても同じ。
MENU_LABEL = i18n.mark("ライバル冒険者")
#: 「ライバルと勝負する」を押した後の、相手を選ぶ一覧（窓口 `choices` の MOD だけの画面）の名前。
OPPONENTS_SCREEN = "rival_opponents"
#: 相手を選ばずに閉じる選択肢（ゲームの語。`i18n.game` で訳す）。
CANCEL_LABEL = "やめる"
SUFFIX = i18n.mark("（{name}が挑んでいる）")
START_TEXT = i18n.mark("{name}との勝負が始まった。依頼を先に{goal}件片付けた方の勝ち。")
DECLINE_TEXT = i18n.mark("{name}との勝負を断った。")
CLEARED_TEXT = i18n.mark("{name}との勝負で1件進めた（{me}対{him}）。")
BLOCKED_TEXT = i18n.mark("{name}が挑んでいた「{title}」を先に片付けた。{name}の1回は空振りに終わった。")
SCORED_TEXT = i18n.mark("{name}が「{title}」を片付けた（{me}対{him}）。")
FAILED_TEXT = i18n.mark("{name}は「{title}」にしくじった（{me}対{him}）。")
WIN_TEXT = i18n.mark("{name}との勝負に勝った（{me}対{him}）。")
LOSS_TEXT = i18n.mark("{name}との勝負に負けた（{me}対{him}）。")
QUIT_TEXT = i18n.mark("{name}との勝負を降りた（{me}対{him}）。")
VOID_TEXT = i18n.mark("{name}が仲間になったので、勝負は流れた。")
PRIZE_ITEM_TEXT = i18n.mark("約束の「{item}」を{name}から受け取った。")
PRIZE_GOLD_TEXT = i18n.mark("約束の{gold}ゴールドを{name}から受け取った。")
PAID_TEXT = i18n.mark("賭けていた{gold}ゴールドを{name}に払った。")

#: 掲示板に依頼が残っていないとき、ライバルが片付ける掲示板の外の仕事。世界観を選ばない言い方だけを置く。
UNLISTED = (i18n.mark("荷物の護送"), i18n.mark("夜通しの見張り"), i18n.mark("行方の分からない者の捜索"),
            i18n.mark("揉め事の仲裁"), i18n.mark("街の外れの見回り"), i18n.mark("旅人の用心棒"))

#: LLM を使わないときの一言の代わり（様子を1文で）。出来事ごと。
LINES = {
    "offer": i18n.mark("{name}は勝負の返事を待っている。"),
    contests.STARTED: i18n.mark("{name}は一度だけうなずき、もう掲示板の方を見ている。"),
    contests.CLEARED: i18n.mark("{name}は、先に進まれたと聞いて黙り込んだ。"),
    contests.BLOCKED: i18n.mark("{name}は、狙った依頼を取られて舌打ちしたという。"),
    contests.SCORED: i18n.mark("{name}は、片付けた依頼の報告を済ませて次へ向かった。"),
    contests.FAILED: i18n.mark("{name}は、しくじった依頼のことを話したがらない。"),
    contests.WIN: i18n.mark("{name}は約束を守り、賭けたものを差し出した。"),
    contests.LOSS: i18n.mark("{name}は勝ちを隠そうともしない。"),
    contests.QUIT: i18n.mark("{name}は、降りられた勝負に肩をすくめた。"),
    contests.DECLINED: i18n.mark("{name}は、つまらなそうに背を向けた。"),
}

# ---- プロンプトに入る文（プロンプトの言語の訳を引く。TECH.md §5.3）--------------
NOTE_OFFER = i18n.mark("あなたは{player}に、依頼を先に{goal}件片付けた方の勝ちという勝負を持ちかけ、返事を待っている。"
                       "負ければ{stake}を渡し、勝てば{gold}ゴールドを受け取る約束でいる。")
NOTE_ON = i18n.mark("いまは{player}と、依頼を先に{goal}件片付けた方の勝ちという勝負の最中で、"
                    "あなたが{him}件、{player}が{me}件片付けている。負ければ{stake}を渡し、勝てば{gold}ゴールドを受け取る約束でいる。")
NOTE_CURRENT = i18n.mark("いま挑んでいるのは「{title}」。")
NOTE_RECORD = i18n.mark("勝負はこれまで、あなたが{losses}回、{player}が{wins}回勝っている。")
RUMOR_WIN = i18n.mark("この土地では、{player}が冒険者の{name}と依頼の数を競い、{me}対{him}で勝ったと噂になっている（{days}日前）。")
RUMOR_LOSS = i18n.mark("この土地では、{player}が冒険者の{name}と依頼の数を競い、{me}対{him}で負けたと噂になっている（{days}日前）。")
RUMOR_QUIT = i18n.mark("この土地では、{player}が冒険者の{name}との勝負を途中で降りたと噂になっている（{days}日前）。")
STAKE_WORDS = i18n.mark("自分の持ち物の「{item}」")
STAKE_GOLD_WORDS = i18n.mark("{gold}ゴールド")

OFFER_PROMPT = """あなたはRPGの語り手です。
冒険者「{name}」が、張り合う相手の冒険者「{player}」に勝負を挑む場面を書いてください。

# 世界
{world}

# {name}（挑む冒険者）
{rival}

# {name}から見た{player}
{stance}

# 勝負の決まり
- 依頼を先に{goal}件片付けた方の勝ち
- {name}が負けたら、自分の持ち物を1つ{player}に渡す
- {player}が負けたら、{name}に{gold}ゴールドを払う
{given}
# 書くこと
- line: {name}が勝負を挑む台詞。1〜2文。{name}の話し方で。かぎ括弧は付けない。金額は書かない
- item_name: {name}が賭ける持ち物の名前。{name}の経歴や戦い方にちなみ、この世界にありそうな物。{language}で
- item_description: その品の説明。{name}がどう手に入れ、どう使ってきたかが分かるように。1〜2文。{language}で
- item_type と item_sub_type: 次の組から選ぶ。{types}
- item_appearance: 品の見た目。英語で短い一文（画像の選択に使う）
- rarity: {rarities} のいずれか
"""

LINE_PROMPT = """あなたはRPGの語り手です。
冒険者「{name}」が、張り合う相手の冒険者「{player}」との勝負について漏らす一言を書いてください。

# {name}
{rival}

# {name}から見た{player}
{stance}

# 勝負
依頼を先に{goal}件片付けた方の勝ち。{name}が{him}件、{player}が{me}件片付けた。

# いま起きたこと
{scene}

# 書くこと
- line: いま起きたことを受けた{name}の台詞。1〜2文。{name}の話し方で。かぎ括弧は付けない。件数や依頼の名前は、上に書いたもの以外を出さない。金額は書かない
"""
#: 前の勝負で渡した品があるときに、勝負の決まりへ足す行。似た品が続かないように。
GIVEN_LINE = "- {name}が前の勝負で{player}に渡した物: {items}（もう手元に無い。今度は別の種類の物を賭ける）\n"
#: 一言を頼むときの場面の言い方。
SCENES = {
    contests.STARTED: "{player}が勝負を受けた。",
    contests.CLEARED: "{player}が依頼「{title}」を片付けた。",
    contests.BLOCKED: "{name}が挑んでいた依頼「{title}」を、{player}が先に片付けた。{name}は無駄足を踏んだ。",
    contests.SCORED: "{name}が依頼「{title}」を片付けた。",
    contests.FAILED: "{name}が依頼「{title}」にしくじった。",
    contests.WIN: "勝負は{player}の勝ちに終わった。{name}は約束どおり{stake}を渡す。",
    contests.LOSS: "勝負は{name}の勝ちに終わった。{player}は約束の{gold}ゴールドを払う。",
    contests.QUIT: "{player}が途中で勝負を降りた。{name}の勝ちになり、{player}は約束の{gold}ゴールドを払う。",
    contests.DECLINED: "{player}が勝負を断った。",
}


#: 最後に組んだ束（`build` の戻り値）。検査と実機の道具が引く。
BUILT = None


#: 台詞の括弧（画面の言語の形）。
SPEECH = i18n.mark("「{text}」")


def quoted(text):
    return t(SPEECH, text=text.strip().strip("「」\"“”").strip()) if text and text.strip() else ""


def build(ctx, env):
    """勝負の処理を組み、入口が使う関数を束ねて返す。"""
    write, worlds, screen, rng, setting = env.write, env.worlds, env.screen, env.rng, env.setting
    #: `who` は画面で見ている人の id、`back` は「ライバルを選ぶ」を閉じたら勝負の画面へ戻るか。
    shelf = env.store.setdefault("contest_view", {"view": None, "update": None})
    roster = pick.build(ctx, env)
    toggle = panels.Toggle(shelf, "view", log_exc=lambda text: ctx.log_exc("rival adventurer: " + text))
    save_soon = ui.saver(ctx, write, "rival adventurer")
    schedule = ui.scheduler(ctx, "rival adventurer")
    #: 宿泊の処理の最中か。中の日数送りを、宿泊と日数の両方で数えないため。
    resting = {"on": False}
    #: 依頼を片付けている最中か。帰りにかかる日数（344 や行き先の変わる依頼）は、その依頼の1件に含める。
    returning = {"on": False}
    #: 決着で金か品が動いて、まだ保存を頼んでいないか。
    moved = {"on": False}

    def named(app, bucket):
        return env.rival_name(app, bucket)

    def tell(app, lines):
        """勝負の知らせを本文に出し、画面左下の一覧に印を付ける。"""
        lines = [line for line in lines if line]
        if not lines:
            return
        hudicons.notify(ICON_KEY, True, playthrough=loader_state.playthrough_key(app))
        screen.when_idle(app, lambda: [screen.say(app, line) for line in lines], proceed_on_timeout=True,
                         tag="rival adventurer contest")

    # ------------------------------------------------------------ 用意する
    def stake_gold(app):
        level = env.player_level(app) or 1
        reward = getattr(sys.modules.get(FUNCTIONS_MODULE), "get_quest_reward", None)
        gold = None
        if callable(reward):
            try:
                gold = reward(level)
            except Exception:
                ctx.log_exc("rival adventurer: get_quest_reward failed")
        if not frames.is_number(gold) or gold <= 0:
            gold = level * GOLD_PER_LEVEL
        gold = gold * max(0, int(setting("CONTEST_STAKE_PERCENT"))) / 100.0
        return int(round(gold / 10.0)) * 10

    def resting_now(app, row, day):
        """休んでいるか、姿を見せない間か。"""
        return rivalry.is_away(row, day) or absences.is_away(app, rivalry.id_of(row))

    def withdrawn(app, bucket, day):
        """休みに入った人の、始める前の話を取り下げる（明けたら用意し直す）。取り下げたら True。"""
        if (contests.of(bucket) or {}).get("state") != contests.OFFER or not resting_now(app, bucket, day):
            return False
        bucket["contest"] = None
        write("contest: the offer was dropped (the rival is resting)")
        return True

    def prepare(app, key, bucket, day):
        """次の勝負を用意する。用意したら True（呼ぶ側が控えを書く）。"""
        rival = bucket.get("rival")
        if not setting("CONTEST_ENABLED"):
            if (contests.of(bucket) or {}).get("state") != contests.OFFER:
                return False
            bucket["contest"] = None        # 設定を切った。用意してあった話は取り下げる（途中の勝負は続ける）
            write("contest: the offer was dropped (contests are turned off)")
            return True
        if not isinstance(rival, dict) or not rival.get("intro"):
            return False
        if withdrawn(app, bucket, day):
            return True
        now = contests.of(bucket)
        if now is not None:
            if now.get("state") == contests.OFFER and not now.get("ready"):
                ask_offer(app, key, rival)      # 書き終える前に閉じた。もう一度頼む
            return False
        if not contests.may_offer(bucket, day) or not contests.may_talk(bucket, day) \
                or resting_now(app, bucket, day) or env.in_party(app, rival.get("id")):
            return False
        bucket["contest"] = contests.new_contest(setting("CONTEST_GOAL"), env.home_area(app, rival.get("id")), day,
                                                 stake_gold(app))
        write("contest: preparing (first to {}, {} gold)".format(bucket["contest"]["goal"],
                                                                 bucket["contest"]["stake"]["gold"]))
        if setting("CONTEST_USE_LLM"):
            ask_offer(app, key, rival)
        else:
            bucket["contest"].update(ready=True, line=t(LINES["offer"], name=named(app, bucket)))
        return True

    def ask_offer(app, key, rival):
        env.enqueue({"kind": "offer", "app": app, "key": key, "rival": str(rival.get("id"))})

    def about(app, rival_id):
        """プロンプトに渡すライバルの素性。"""
        lines = []
        for label, name in (("経歴", "profile"), ("性格", "personality"), ("話し方", "speech_style")):
            value = env.raw_of(app, rival_id, name)
            if isinstance(value, str) and value.strip():
                lines.append("{}: {}".format(label, value.strip()))
        lines.append("Lv: {}".format(env.level_of(app, rival_id)))
        return "\n".join(lines)

    def write_offer(job):
        """背景で賭けの品と挑む一言を書かせる。書けなければ金を賭ける。"""
        app, key = job["app"], job["key"]
        with worlds.lock:
            if env.left_behind(job):
                write("contest: another playthrough is open; dropped")
                return
            person = rivalry.person(worlds.load(key), job["rival"])
            contest = contests.of(person)
            if contest is None or contest.get("ready"):
                return
            stance, name = env.stance_note(app, person, "ja"), named(app, person)
            goal, gold = contest["goal"], contest["stake"]["gold"]
            given = [row["item"] for row in contests.past(person) if row.get("item")]
        prompt = OFFER_PROMPT.format(
            name=name, player=env.prompt_player_name(app), world=ui.world_overview(app) or "（不明）",
            rival=about(app, job["rival"]), stance=stance, goal=goal, gold=gold,
            given=GIVEN_LINE.format(name=name, player=env.prompt_player_name(app), items="、".join(given)) if given
            else "", language=llm.language_name(),
            types="、".join("{}: {}".format(kind, "/".join(items.ITEM_TYPES[kind])) for kind in STAKE_KINDS),
            rarities="/".join(STAKE_RARITIES))
        structure = llm.create_structure(ctx, "RivalContest", {
            name_: (str, ...) for name_ in ("line", "item_name", "item_description", "item_type", "item_sub_type",
                                            "item_appearance", "rarity")}, label="rival adventurer")
        raw = llm.ask(ctx, MANAGER_OFFER, llm.add_language_rule([{"role": "user", "content": prompt}]),
                      timeout=LLM_TIMEOUT, structure=structure, label="rival adventurer", write=write) \
            if structure is not None else None
        item, line = None, ""
        if isinstance(raw, dict):
            level = env.level_of(app, job["rival"]) or env.player_level(app) or 1
            item = contests.tidy_item(
                dict(raw, description=raw.get("item_description")), min(level, value_limits.value_max()),
                {kind: items.ITEM_TYPES[kind] for kind in STAKE_KINDS}, STAKE_RARITIES,
                t.pick(ITEM_NAME_LIMITS, _lang=llm.prompt_language()))
            line = clean_line(raw.get("line"))
        with worlds.lock:
            if env.left_behind(job):
                write("contest: another playthrough was opened while writing; dropped")
                return
            contest = contests.of(rivalry.person(worlds.load(key), job["rival"]))
            if contest is None or contest.get("ready") or contest.get("state") != contests.OFFER:
                write("contest: the rival or the contest changed while writing; dropped")
                return
            contest["stake"]["item"] = item
            contest["line"] = line or t(LINES["offer"], name=name)
            contest["ready"] = True
            worlds.save(key)
        write("contest: ready; stake {!r} / {} gold; line {!r}".format(
            (item or {}).get("name"), gold, contest["line"][:80]))

    def clean_line(value):
        text = str(value or "").strip()
        return quoted(text) if text and len(text) <= LINE_RUNAWAY_CHARS else ""

    # ------------------------------------------------------------ 一言
    def stake_words(contest_stake, lang):
        item = (contest_stake or {}).get("item")
        if item:
            return t(STAKE_WORDS, item=item["name"], _lang=lang)
        return t(STAKE_GOLD_WORDS, gold=(contest_stake or {}).get("gold", 0), _lang=lang)

    def ask_line(app, key, bucket, events, target, stake):
        """出来事 `[(種類, 題名)]` を受けた一言を頼む。`target` は一言を書き込む勝負（途中の勝負か、終わった行）。

        書き上がるまでは文型の文を出しておく。
        """
        name = named(app, bucket)
        target["line"] = t(LINES[events[-1][0]], name=name)
        if not setting("CONTEST_USE_LLM"):
            return
        me, him = len(target.get("player") or []), len(target.get("rival") or [])
        facts = {"name": name, "player": env.prompt_player_name(app), "stake": stake_words(stake, "ja"),
                 "gold": (stake or {}).get("gold", 0)}
        prompt = LINE_PROMPT.format(
            rival=about(app, bucket["rival"]["id"]), stance=env.stance_note(app, bucket, "ja"), goal=target["goal"],
            me=me, him=him, scene="\n".join(SCENES[kind].format(title=title, **facts) for kind, title in events),
            name=facts["name"], player=facts["player"])
        env.enqueue({"kind": "line", "app": app, "key": key, "rival": rivalry.id_of(bucket), "prompt": prompt, "was": target["line"],
                     "day": target.get("start_day", target.get("day")), "mark": "{}:{}:{}".format(events, me, him)})

    def write_line(job):
        """背景で一言を書かせ、頼んだときの勝負がまだ同じ文を出していれば差し替える（後の出来事の文は上書きしない）。"""
        structure = llm.create_structure(ctx, "RivalLine", {"line": (str, ...)}, label="rival adventurer")
        raw = llm.ask(ctx, MANAGER_LINE, llm.add_language_rule([{"role": "user", "content": job["prompt"]}]),
                      timeout=LLM_TIMEOUT, structure=structure, label="rival adventurer", write=write) \
            if structure is not None else None
        line = clean_line(raw.get("line")) if isinstance(raw, dict) else ""
        if not line:
            return
        app, key = job["app"], job["key"]
        with worlds.lock:
            person = rivalry.person(worlds.load(key), job["rival"])
            targets = [contests.running(person)] + contests.past(person)[:1]
            target = next((row for row in targets if row is not None and row.get("line") == job["was"]), None)
            if target is None:
                return
            target["line"] = line
            worlds.save(key)
        refresh(app)

    def run_job(job):
        """背景の仕事を種類で分ける（入口の待ち行列に相乗りする）。引き受けたら True。"""
        if job.get("kind") == "offer":
            write_offer(job)
        elif job.get("kind") == "line":
            write_line(job)
        else:
            return False
        return True

    # ------------------------------------------------------------ 挑む依頼
    def choose_current(app, bucket, contest, skip=None):
        """ライバルが次に挑む依頼を決める。主人公の居る土地・勝負を持ちかけた土地の順に掲示板から選び、
        無ければ掲示板の外の仕事にする。`skip` はしくじったばかりの依頼（ほかに在れば選ばない）。"""
        level = env.level_of(app, bucket["rival"]["id"])
        near = env.player_level(app)
        areas = []
        for area_id in (ui.area_id_of(ui.current_area(app)), contest.get("area")):
            if area_id and str(area_id) not in areas:
                areas.append(str(area_id))
        rows = [(area_id, [row for row in env.open_quests(app, area_id, bucket)]) for area_id in areas]
        for avoid in ((skip,) if skip is not None else ()) + (None,):
            for area_id, quests in rows:
                quest_id = rivalry.pick_target([row for row in quests if row[0] != avoid], level,
                                               setting("REACH_LEVELS"), rng, near=near)
                if quest_id is not None:
                    contest["current"] = {"quest": quest_id, "area": area_id, "difficulty": dict(quests)[quest_id],
                                          "title": env.quest_title(env.live_quests(app).get(quest_id), quest_id)}
                    return
        used = {row.get("title") for row in contest["rival"]}
        titles = [t(text) for text in UNLISTED]
        fresh = [title for title in titles if title not in used] or titles
        contest["current"] = {"quest": None, "area": areas[0] if areas else None, "difficulty": near or level or 1,
                              "title": fresh[int(rng.random() * len(fresh)) % len(fresh)]}

    def still_open(app, bucket, current):
        """挑んでいる依頼がまだ挑めるか（片付いた・消えた・掲示板から外された依頼は選び直す）。"""
        if not isinstance(current, dict):
            return False
        quest_id = current.get("quest")
        if quest_id is None:
            return True
        return str(quest_id) == ui.current_quest_id(app) \
            or any(str(quest_id) == row[0] for row in env.open_quests(app, current.get("area"), bucket))

    def percent_of(app, bucket, current):
        level = env.level_of(app, bucket["rival"]["id"])
        usual = rivalry.success_chance(level, current.get("difficulty"), setting("SUCCESS_BASE_PERCENT"),
                                       setting("SUCCESS_SLOPE_PERCENT"))
        return int(round(100 * contests.chance(usual * 100.0, setting("CONTEST_CHANCE_MIN"),
                                               setting("CONTEST_CHANCE_MAX"))))

    # ------------------------------------------------------------ 進める
    def counts(app, bucket, row):
        return {"name": named(app, bucket), "me": len(row["player"]), "him": len(row["rival"])}

    def conclude(app, key, bucket, result, day, events):
        """勝負を終える。`(本文に出す行, 渡す品か None)`。品は錠の外で `hand_over` が渡す。"""
        contest = contests.of(bucket)
        stake, item, gold = contest["stake"], None, contest["stake"]["gold"]
        lines = [t({contests.WIN: WIN_TEXT, contests.LOSS: LOSS_TEXT, contests.QUIT: QUIT_TEXT}[result],
                   **counts(app, bucket, contest))]
        if result == contests.WIN:
            item = stake.get("item")
            gold = 0 if item else pay(app, gold)
            if gold:
                lines.append(ui.rewrite_coins(t(PRIZE_GOLD_TEXT, gold=ui.money(gold), name=named(app, bucket))))
        else:
            gold = -pay(app, -gold)
            if gold:
                lines.append(ui.rewrite_coins(t(PAID_TEXT, gold=ui.money(gold), name=named(app, bucket))))
        row = contests.finish(bucket, result, day, setting("CONTEST_GAP_DAYS"), gold=gold,
                              item=(item or {}).get("name"))
        # 噂になるのは決着した土地（主人公の居る所）
        row["area"] = str(ui.area_id_of(ui.current_area(app)) or row.get("area") or "")
        if day is not None:
            bucket["next_day"] = day + max(0, int(setting("COOLDOWN_DAYS")))
        rivalry.push_topic(bucket, rivalry.TOPIC_BEATEN if result == contests.WIN else rivalry.TOPIC_TRIUMPH, "", day,
                           env.topic_limit)
        if result == contests.WIN:
            softer = env.soften(app, bucket, rivalry.stance_of(bucket) + 1, "contest")
            if softer:
                bucket["rival"]["stance_told"] = True
                lines.append(softer)
        write("contest: {} {}:{} (gold {}, item {!r}); next from day {}".format(
            result, len(row["player"]), len(row["rival"]), gold, row["item"], bucket.get("next_contest_day")))
        ask_line(app, key, bucket, events + [(result, "")], row, stake)
        return lines, ({"item": item, "gold": stake["gold"], "day": day, "name": named(app, bucket),
                        "rival": rivalry.id_of(bucket)} if item else None)

    def pay(app, amount):
        """所持金を動かす。実際に動いた額を返す（取るときは手持ちまで）。"""
        amount = int(amount)
        if amount < 0:
            amount = -min(-amount, max(0, int(ui.gold_of(app) or 0)))
        if not amount:
            return 0
        if ui.add_gold(app, amount, refresh=True) is None:
            write("WARN contest: cannot write player.gold; {} was not moved".format(amount))
            return 0
        moved["on"] = True
        return amount

    def save_moved(app):
        """決着で金か品が動いていたら、手が空いてから保存する（控えだけ進むと、読み直したときに金と品が決着の前へ戻る）。"""
        if app is None or not moved["on"]:
            return
        moved["on"] = False
        screen.when_idle(app, lambda: save_soon(app, "contest"), proceed_on_timeout=True,
                         tag="rival adventurer contest save")

    def hand_over(app, key, prize):
        """賭けの品を作って主人公に渡す（錠の外で呼ぶ）。作れなければ同じ勝負の金を渡す。出す行を返す。"""
        item = prize["item"]
        if make_item(app, item):
            moved["on"] = True
            write("contest: handed over {!r} ({} {}, value {})".format(
                item["name"], item["rarity"], item["item_sub_type"], item["value"]))
            return [t(PRIZE_ITEM_TEXT, item=item["name"], name=prize["name"])]
        gold = pay(app, prize["gold"])
        with worlds.lock:
            row = next((row for row in contests.past(rivalry.person(worlds.load(key), prize["rival"]))
                        if row.get("item") == item["name"]), None)
            if row is not None:
                row["item"], row["gold"] = "", gold
                worlds.save(key)
        return [ui.rewrite_coins(t(PRIZE_GOLD_TEXT, gold=ui.money(gold), name=prize["name"]))] if gold else []

    def make_item(app, item):
        """ゲームの `generate_item_from_item_data` で品を作り、主人公の持ち物に入れる。入ったら True。"""
        player = getattr(app, "player", None)
        maker = getattr(app, "generate_item_from_item_data", None)
        held = items.inventory_of(player)
        if not callable(maker) or not isinstance(held, dict):
            write("WARN contest: cannot make an item here")
            return False
        before = set(held)
        args = contests.maker_args(item) + (player,)
        try:
            made = items.made_item("generate_item_from_item_data", maker(*args), args, {})
        except Exception:
            ctx.log_exc("rival adventurer: generate_item_from_item_data failed")
            return False
        held = items.inventory_of(player) or {}
        if set(held) - before:
            return True
        if made is None:
            write("WARN contest: generate_item_from_item_data made nothing for {!r}".format(item["name"]))
            return False
        held[ids.claim(app, "item", write=write)] = made      # ゲームが入れない作りなら台帳の鍵で入れる
        return True

    def attempt(app, key, bucket, day, why, events=()):
        """ライバルが1回挑む。出す行を返す。"""
        contest = contests.running(bucket)
        if not still_open(app, bucket, contest.get("current")):
            choose_current(app, bucket, contest)
        percent = percent_of(app, bucket, contest["current"])
        roll = rng.random()
        outcome, tried = contests.attempt(contest, roll * 100.0 < percent, day)
        if outcome != contests.FAILED:
            if tried.get("quest") is not None:
                # 知らせはここで出すので、掲示板の「貼り紙が剥がされている」は出さない（told）
                rivalry.taken_of(bucket)[str(tried["quest"])] = {
                    "area": tried.get("area"), "title": tried.get("title"), "day": day, "told": True,
                    "by": named(app, bucket)}
            env.raise_level(app, bucket["rival"]["id"])
        write("contest[{}]: {} at quest {} {!r} (chance {}%, roll {:.2f}); now {}:{}".format(
            why, outcome, tried.get("quest"), tried.get("title"), percent, roll, *contests.score(contest)))
        text = t(FAILED_TEXT if outcome == contests.FAILED else SCORED_TEXT, title=tried.get("title"),
                 **counts(app, bucket, contest))
        events = list(events) + [(contests.FAILED if outcome == contests.FAILED else contests.SCORED,
                                  tried.get("title"))]
        if outcome == contests.LOSS:
            lines, _prize = conclude(app, key, bucket, contests.LOSS, day, events)
            return [text] + lines
        choose_current(app, bucket, contest, skip=tried.get("quest") if outcome == contests.FAILED else None)
        ask_line(app, key, bucket, events, contest, contest["stake"])
        return [text]

    def void_if_joined(app, bucket, day):
        """ライバルが仲間になったら勝負を流す。流したら出す行、そうでなければ None。"""
        if contests.of(bucket) is None or not env.in_party(app, (bucket.get("rival") or {}).get("id")):
            return None
        if contests.running(bucket) is None:
            bucket["contest"] = None        # 始める前の話が消えただけ。記録に残さず、ほかの人の話も待たせない
            write("contest: the offer was dropped (the rival joined the party)")
            return []
        contests.finish(bucket, contests.VOID, day, setting("CONTEST_GAP_DAYS"))
        write("contest: void (the rival joined the party)")
        return [t(VOID_TEXT, name=named(app, bucket))]

    def quest_cleared(app, key, bucket, quest_id, title, day):
        """主人公が依頼を片付けた。`(出す行, 渡す品か None)`。勝負をしていなければ `([], None)`。"""
        gone = void_if_joined(app, bucket, day)
        if gone is not None:
            return gone, None
        contest = contests.running(bucket)
        if contest is None:
            return [], None
        outcome = contests.player_cleared(contest, quest_id, title, day)
        if outcome == contests.WIN:
            return conclude(app, key, bucket, contests.WIN, day, [(contests.CLEARED, title)])
        lines = [t(CLEARED_TEXT, **counts(app, bucket, contest))]
        if outcome == contests.BLOCKED:
            write("contest: the player cleared the quest {} the rival was at; {}:{}".format(
                quest_id, *contests.score(contest)))
            lines.append(t(BLOCKED_TEXT, title=title, name=named(app, bucket)))
            choose_current(app, bucket, contest)
            ask_line(app, key, bucket, [(contests.BLOCKED, title)], contest, contest["stake"])
            return lines, None
        return lines + attempt(app, key, bucket, day, "quest", [(contests.CLEARED, title)]), None

    def spent_time(app, why, due):
        """日を過ごした。`due(contest)` が真ならライバルが1回挑む。"""
        if app is None or getattr(app, "world", None) is None:
            return
        try:
            advance(app, why, due)
        finally:
            save_moved(app)

    def advance(app, why, due):
        """勝負をしているライバルを1回挑ませる（`spent_time` の中身）。"""
        day = ui.game_day(app)
        with worlds.lock:
            key, bucket = env.ledger(app)
            lines, changed = [], False
            for npc_id in rivalry.ids(bucket):
                with rivalry.focused(bucket, npc_id):
                    if contests.of(bucket) is None or not env.rival_alive(app, bucket):
                        continue
                    said = void_if_joined(app, bucket, day)
                    if said is None:
                        contest = contests.running(bucket)
                        if contest is None:
                            continue
                        said = attempt(app, key, bucket, day, why) if due(contest) else []
                    lines, changed = lines + said, True
            if not changed:
                return
            worlds.save(key)
        tell(app, lines)
        refresh(app)

    def days_passed(app, moved):
        """宿泊のほかで日が過ぎた（日数の関所の後）。"""
        if resting["on"] or returning["on"]:
            return
        spent_time(app, "days", lambda contest: contests.pass_days(contest, moved, IDLE_DAYS))

    def quest_ending():
        """依頼の終わり（放棄も）の処理が始まる。"""
        returning["on"] = True

    def quest_ended(app):
        """依頼の終わりの処理を終えた。ほかの MOD が帰りの日数を進めるのはこの後のこともあるので、手が空くまで待つ。"""
        if app is None:
            returning["on"] = False
            return
        screen.when_idle(app, lambda: returning.update(on=False), proceed_on_timeout=True,
                         tag="rival adventurer quest end")

    def before_stay(call):
        resting["on"], returning["on"] = True, False
        return ui.game_day(call.app) if call.app is not None else None

    def after_stay(call):
        resting["on"] = False
        if getattr(call, "error", None) is not None or call.app is None or ui.game_day(call.app) == call.memo:
            return                  # 泊まれなかった（日が進んでいない）
        try:
            spent_time(call.app, "stay", lambda contest: True)
        except Exception:
            ctx.log_exc("rival adventurer: cannot advance the contest after a stay")

    # ------------------------------------------------------------ 画面
    def here_with_rival(app, bucket):
        """ライバルに会える街に居るか（休んでいる間は会えない）。"""
        return not resting_now(app, bucket, ui.game_day(app)) and str(ui.area_id_of(ui.current_area(app)) or "") == env.home_area(app, bucket["rival"].get("id"))

    def board_slot(app):
        """いま画面に出ている「掲示板」のボタンの位置。無ければ None。"""
        if env.busy_reason(app):
            return None
        for index in range(len(getattr(app, "buttons", None) or [])):
            if ui.spec_cls_name(ui.pressed_entry(app, index) or {}) == BOARD_CLASS:
                return index
        return None

    def portrait_of(app, rival_id):
        source = getattr(ui.character_of(app, rival_id), "image_src", None)
        path = source.get("fullbody") if isinstance(source, dict) else source
        return path if isinstance(path, str) and path.strip() else None

    def area_name(app, area_id):
        """街の名前。読めなければ ""。"""
        return str(getattr((ui.world_areas(app) or {}).get(str(area_id)), "name", "") or "")

    def quest_area_of(app, contest):
        """ライバルの挑んでいる依頼が、主人公の居ない街の掲示板のものなら、その街の名前。"""
        area_id = str(((contest or {}).get("current") or {}).get("area") or "")
        return area_name(app, area_id) if area_id and area_id != str(ui.area_id_of(ui.current_area(app)) or "") else ""

    def shown(bucket):
        """画面に出してよいライバルの控え（登場の語りを出し終えた人と、主人公が指名した人。加えた順）。"""
        return [row for row in rivalry.everyone(bucket) if row["rival"].get("intro_told") or row["rival"].get("called")]

    def looked_at(app, bucket):
        """画面で見ている人の id。選んでいなければ、勝負の相手・この街で話のある人・この街に居る人・先頭の順。"""
        rows = shown(bucket)
        if not rows:
            return ""
        if shelf.get("who") in [rivalry.id_of(row) for row in rows]:
            return shelf["who"]
        talk = contests.may_talk(bucket, ui.game_day(app))

        def order(row):
            here = here_with_rival(app, row)
            return (contests.running(row) is None, not (here and talk and contests.offered(row)), not here)
        return rivalry.id_of(min(rows, key=order))

    def model_of(app):
        """画面の中身。ライバルが居なければ None。"""
        with worlds.lock:
            key, bucket = env.ledger(app)
            running = contests.anyone_running(bucket)
            people = [{"id": rivalry.id_of(row), "name": named(app, row), "portrait": portrait_of(app, rivalry.id_of(row)),
                       "home": area_name(app, env.home_area(app, rivalry.id_of(row))), "running": row is running}
                      for row in shown(bucket)]
            busy_with, busy_name = rivalry.id_of(running), named(app, running) if running is not None else ""
            with rivalry.focused(bucket, looked_at(app, bucket)) as here:
                if not here:
                    return None
                rival_id = rivalry.id_of(bucket)
                if withdrawn(app, bucket, ui.game_day(app)):
                    worlds.save(key)
                contest = contests.running(bucket)
                if contest is not None and not still_open(app, bucket, contest.get("current")):
                    choose_current(app, bucket, contest)
                    worlds.save(key)
                return view_mod.build(
                    bucket, ui.game_day(app), name=named(app, bucket), level=env.level_of(app, rival_id),
                    player=env.shown_player_name(app), player_level=env.player_level(app),
                    portrait=portrait_of(app, rival_id),
                    percent=percent_of(app, bucket, contest["current"]) if contest is not None else None,
                    can_ask=here_with_rival(app, bucket) and not env.in_party(app, rival_id),
                    can_board=board_slot(app) is not None, home=area_name(app, env.home_area(app, rival_id)),
                    quest_area=quest_area_of(app, contest), npc_id=rival_id, people=people,
                    other=busy_name if busy_with and busy_with != rival_id else "",
                    rule=setting("CONTEST_GOAL") if len(people) > 1 and setting("CONTEST_ENABLED") else None)

    def turn_to(app, npc_id):
        """画面で見る人を替える。"""
        shelf["who"] = str(npc_id)
        return model_of(app)

    def refresh(app):
        """開いている画面を新しい中身で描き直す（どのスレッドからでも呼んでよい）。"""
        def later():
            update = shelf.get("update")
            if toggle.current() is None or not callable(update):
                return
            model = model_of(app)
            if model is not None:
                update(model)
        if toggle.current() is not None:
            schedule(later)

    def hear(app):
        """見ている人の持ちかけた話を聞いたことにする（画面に受ける・断るが出る）。"""
        with worlds.lock:
            key, bucket = env.ledger(app)
            contest = contests.offered(rivalry.person(bucket, looked_at(app, bucket)))
            if contest is not None and not contest.get("told") and contests.may_talk(bucket, ui.game_day(app)):
                mark_told(app, contest)
                worlds.save(key)
        return model_of(app)

    def accept(app):
        with worlds.lock:
            key, bucket = env.ledger(app)
            with rivalry.focused(bucket, looked_at(app, bucket)):
                contest = contests.offered(bucket)
                if contest is None or contests.anyone_running(bucket) is not None \
                        or resting_now(app, bucket, ui.game_day(app)) \
                        or env.in_party(app, bucket["rival"].get("id")):
                    return model_of(app)
                contests.start(contest, ui.game_day(app))
                contests.shelve_others(bucket)
                rivalry.drop_contest_topics(bucket)
                target = bucket.get("target")
                for row in rivalry.everyone(bucket):
                    row["target"] = None            # 勝負の間は、ほかの人も狙いを取り下げる
                quests = dict(env.open_quests(app, (target or {}).get("area"), bucket)) \
                    if isinstance(target, dict) else {}
                if isinstance(target, dict) and str(target.get("quest")) in quests:
                    # 前から狙っていた依頼から始める
                    quest_id = str(target["quest"])
                    contest["current"] = {"quest": quest_id, "area": target.get("area"), "title": target.get("title"),
                                          "difficulty": quests[quest_id]}
                else:
                    choose_current(app, bucket, contest)
                line = t(START_TEXT, name=named(app, bucket), goal=contest["goal"])
                write("contest: started (first to {}); the rival goes for {!r}".format(
                    contest["goal"], contest["current"].get("title")))
                ask_line(app, key, bucket, [(contests.STARTED, "")], contest, contest["stake"])
            worlds.save(key)
        screen.say(app, line)
        save_soon(app, "contest")
        return model_of(app)

    def decline(app):
        with worlds.lock:
            key, bucket = env.ledger(app)
            with rivalry.focused(bucket, looked_at(app, bucket)):
                contest = contests.offered(bucket)
                if contest is None:
                    return model_of(app)
                stake = contest["stake"]
                contests.shelve_others(bucket)
                row = contests.finish(bucket, contests.DECLINED, ui.game_day(app), setting("CONTEST_GAP_DAYS"))
                write("contest: declined; next from day {}".format(bucket.get("next_contest_day")))
                line = t(DECLINE_TEXT, name=named(app, bucket))
                ask_line(app, key, bucket, [(contests.DECLINED, "")], row, stake)
            worlds.save(key)
        screen.say(app, line)
        return model_of(app)

    def give_up(app):
        with worlds.lock:
            key, bucket = env.ledger(app)
            with rivalry.focused(bucket, looked_at(app, bucket)):
                if contests.running(bucket) is None:
                    return model_of(app)
                lines, _prize = conclude(app, key, bucket, contests.QUIT, ui.game_day(app), [])
            worlds.save(key)
        for line in lines:
            screen.say(app, line)
        moved["on"] = False
        save_soon(app, "contest")
        return model_of(app)

    def to_board(app):
        """画面を閉じ、ゲームの「掲示板」のボタンを押す。"""
        index = board_slot(app)
        if index is not None:
            schedule(lambda: app.on_button_press(index), 0.1)
        return None

    def opener(app, on_dismiss):
        """画面左下の一覧から。ライバルが居れば勝負の画面、居なければ「ライバルを選ぶ」。"""
        model = model_of(app)
        if model is None:
            return pick_opener(app, on_dismiss)
        hudicons.notify(ICON_KEY, False, playthrough=loader_state.playthrough_key(app))
        shelf["who"] = model["id"]      # 選び直すと、受ける・降りるを押した後に別の人の画面へ替わる

        def closed():
            shelf["update"] = shelf["who"] = None
            on_dismiss()
        view, shelf["update"] = window.open_window(
            app, model, on_accept=lambda: accept(app), on_decline=lambda: decline(app),
            on_quit=lambda: give_up(app), on_ask=lambda: hear(app), on_board=lambda: to_board(app),
            on_pick=lambda: open_pick(app), on_turn=lambda npc_id: turn_to(app, npc_id),
            on_dismiss=closed, write=write)
        return view

    def pick_opener(app, on_dismiss):
        """「ライバルを選ぶ」。勝負の画面から開いたときは、閉じると勝負の画面へ戻る。"""
        def closed():
            back, shelf["back"] = shelf.get("back"), False
            on_dismiss()
            if back:
                schedule(lambda: back_to_view(app))
        return pick.open_window(
            app, roster.model_of(app), on_add=lambda npc_id: roster.add(app, npc_id), on_auto=lambda: roster.auto(app),
            on_remove=lambda npc_id: roster.bench(app, npc_id), stances=[t(text) for text in window.STANCES],
            on_dismiss=closed, write=write)

    def open_pick(app):
        shelf["back"] = False           # 前に開いていた画面を閉じるときに戻らせない
        if toggle.open(app, pick_opener) is not None:
            shelf["back"] = True

    def open_view(app, npc_id=None):
        toggle.close()                  # 閉じるときに見ている人を忘れるので、先に閉じる
        shelf["who"] = npc_id
        toggle.open(app, opener)

    def back_to_view(app):
        """「ライバルを選ぶ」を閉じた後。全員を外していれば、出す画面が無いので開かない。"""
        with worlds.lock:
            left = bool(shown(env.ledger(app)[1]))
        if left:
            open_view(app)

    def open_talk(app, npc_id):
        """会話中のボタンから。持ちかけられていれば、その話を聞いたことにして開く。"""
        toggle.close()
        shelf["who"] = npc_id
        hear(app)
        toggle.open(app, opener)

    def close():
        """画面を閉じる（ロードのとき。勝負の画面へは戻らない）。"""
        shelf["back"] = False
        toggle.close()

    def listed(app):
        """画面左下の一覧に出すか。抽選で現れたライバルは、登場の語りを出すまで伏せておく。"""
        if app is None or getattr(app, "world", None) is None:
            return False
        with worlds.lock:
            bucket = env.ledger(app)[1]
            return bool(shown(bucket)) or not rivalry.ids(bucket)

    def opponents(app, view, bucket):
        """ギルドの選択肢を出しているときに、勝負の画面を開ける相手。この街に居る人と、勝負の途中の人（加えた順）。

        設定でボタンを切っていれば誰も返さない（開いたままの一覧もこれで閉じる）。
        """
        if not setting("GUILD_BUTTON_ENABLED"):
            return []
        facility = getattr(getattr(app, "player", None), "location", None)
        if facility is None or ui.facility_type_of(facility) != GUILD_TYPE \
                or not ui.is_facility_screen(view.buttons) or not modfacility.is_top_screen(view.buttons):
            return []
        running = contests.anyone_running(bucket)
        return [row for row in shown(bucket) if row is running or here_with_rival(app, row)]

    def opponents_screen(app, view, _data):
        """相手を選ぶ一覧。名前を押すと、その人の勝負の画面を開く。"""
        if app is None or getattr(app, "world", None) is None or view.partner is not None:
            return None
        with worlds.lock:
            rows = opponents(app, view, env.ledger(app)[1])
            found = [choices.Choice(named(app, row), on_press=lambda app, npc_id=rivalry.id_of(row): face(app, npc_id))
                     for row in rows]
        return found + [choices.Choice(i18n.game(CANCEL_LABEL), on_press=leave_opponents)] if found else None

    def ask_opponent(app):
        choices.open_screen(app, env.owner, OPPONENTS_SCREEN)

    def leave_opponents(app):
        choices.close_screen(app, env.owner)

    def face(app, npc_id):
        leave_opponents(app)
        # 施設の選択肢が戻るのは次のフレーム。その後に開かないと「掲示板を見る」が出ない（`board_slot`）
        screen.schedule(lambda: open_view(app, npc_id))

    def offer_buttons(app, view):
        """会話の相手がライバルなら「勝負の話をする」、ライバルの居るギルドなら「ライバルと勝負する」を足す。"""
        if app is None or getattr(app, "world", None) is None:
            return None
        with worlds.lock:
            bucket = env.ledger(app)[1]
            rows = shown(bucket)
            if not rows:
                return None
            running = contests.anyone_running(bucket)
            if view.partner is not None:
                row = rivalry.person(bucket, view.partner)
                if row in rows and view.end_entry is not None and (
                        row is running or contests.offered(row) and contests.may_talk(bucket, ui.game_day(app))
                        and not resting_now(app, row, ui.game_day(app))):
                    return [choices.Choice(t(TALK_LABEL), on_press=lambda app, npc_id=rivalry.id_of(row):
                                           open_talk(app, npc_id), place=choices.before("ConversationEndManager"))]
                return None
            if env.busy_reason(app) or not opponents(app, view, bucket):
                return None
            return [choices.Choice(t(GUILD_LABEL), on_press=ask_opponent, place=choices.before("MovePhaseManager"))]

    # ------------------------------------------------------------ 会話の文
    def note(app, bucket, lang):
        """ライバル本人の会話に足す、勝負の様子。無ければ ""。"""
        player = env.prompt_player_name(app, lang)
        parts = []
        contest = contests.of(bucket)
        if contest is not None and (contest["state"] == contests.ON or contest.get("told")):
            # まだ持ちかけていない勝負は書かない。前の勝負の話をするときに、次に賭ける品と取り違える
            me, him = contests.score(contest)
            parts.append(t(NOTE_ON if contest["state"] == contests.ON else NOTE_OFFER, player=player,
                           goal=contest["goal"], me=me, him=him, stake=stake_words(contest["stake"], lang),
                           gold=contest["stake"]["gold"], _lang=lang))
            if contest["state"] == contests.ON and contest.get("current"):
                parts.append(t(NOTE_CURRENT, title=contest["current"].get("title"), _lang=lang))
        record = contests.record_of(bucket)
        if record["win"] or record["loss"]:
            parts.append(t(NOTE_RECORD, player=player, wins=record["win"], losses=record["loss"], _lang=lang))
        return t.pick(env.joiners, _lang=lang, _empty=True).join(parts)

    def rumor(app, people, area_id, day):
        """その土地の住人が噂にしている勝負の結果（`people` の控えのうち、いちばん新しい1件）。無ければ ""。"""
        found = [(contests.rumors_in(person, area_id, day, setting("RUMOR_DAYS")), person) for person in people]
        found = [(row, ago, person) for (row, ago), person in ((hit, person) for hit, person in found if hit)]
        if not found:
            return ""
        row, ago, person = min(found, key=lambda hit: hit[1])
        lang = llm.prompt_language()
        text = {contests.WIN: RUMOR_WIN, contests.LOSS: RUMOR_LOSS}.get(row["result"], RUMOR_QUIT)
        return t(text, player=env.prompt_player_name(app, lang), name=named(app, person), me=len(row["player"] or []),
                 him=len(row["rival"] or []), days=ago, _lang=lang)

    def pending_topic(bucket, day):
        """持ちかける前の勝負があれば、声かけの種。"""
        contest = contests.offered(bucket)
        if contest is None or contest.get("told") or not contests.may_talk(bucket, day):
            return None
        return {"kind": TOPIC, "title": ""}

    def topic_fields(bucket, lang):
        contest = contests.of(bucket)
        if contest is None:
            return {}
        return {"goal": contest["goal"], "gold": contest["stake"]["gold"], "stake": stake_words(contest["stake"], lang)}

    def mark_told(app, contest):
        """持ちかけたことにする。用意した後にライバルが別の街へ移っていることがあるので、勝負の街もここで決める。"""
        contest["told"] = True
        contest["area"] = str(ui.area_id_of(ui.current_area(app)) or contest.get("area") or "")

    def told(app, bucket):
        contest = contests.offered(bucket)
        if contest is not None:
            mark_told(app, contest)

    def current_quest(bucket):
        """ライバルが勝負で挑んでいる掲示板の依頼。無ければ None。"""
        current = (contests.running(bucket) or {}).get("current")
        return current if isinstance(current, dict) and current.get("quest") is not None else None

    def install(icon_paths):
        stays.on(env.owner, ctx, (stays.START,), before=before_stay, after=after_stay, always=True, write=write)
        hudicons.add(ctx, ICON_KEY, toggle.on_press(opener), order=ICON_ORDER, label=lambda: t(MENU_LABEL),
                     write=write, images=icon_paths, visible=listed)

    global BUILT
    BUILT = types.SimpleNamespace(
        prepare=prepare, run_job=run_job, quest_cleared=quest_cleared, hand_over=hand_over, days_passed=days_passed,
        quest_ending=quest_ending, quest_ended=quest_ended, save_moved=save_moved,
        void_if_joined=void_if_joined, tell=tell, refresh=refresh, offer_buttons=offer_buttons,
        screens={OPPONENTS_SCREEN: opponents_screen}, note=note, rumor=rumor,
        pending_topic=pending_topic, topic_fields=topic_fields, told=told, current_quest=current_quest,
        install=install, close=close, model_of=model_of, hear=hear, accept=accept, decline=decline,
        give_up=give_up, turn_to=turn_to, roster=roster, listed=listed, opener=opener, pick_opener=pick_opener,
        shelf=shelf)
    return BUILT
