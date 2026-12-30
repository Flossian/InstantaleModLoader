# -*- coding: utf-8 -*-
"""勢力からの指名依頼。主人公を友好以上に見ている勢力が、ギルドの掲示板に主人公あての依頼を出す。

仕様は DOC.md「勢力からの指名依頼」、決めたことと根拠は VERIFICATION.md §3.98「指名依頼」。

- 依頼はゲームに作らせる（ローダの `quest_generation.on_board`。TECH.md §3.3.30）。種類ごとの注文（`KINDS`）を生成の頼みに足す
- 種類は2組。張り合う勢力を相手にするもの（`rival` が真。討伐・破壊工作・荷の奪取など）と、
  その勢力の中や周りの揉め事。前者は、依頼主と緊張か敵対の勢力があるときだけ選ばれる
- 果たしたときの向きは種類から決まっているので、LLM には聞かない。依頼主から上がり、相手にした勢力から下がる。
  普通の依頼の判定（`judge_quests`）にはかけない（`owns`）
- 出した依頼は台帳の `commissions` に控える。期限が過ぎた・友好でなくなったら世界から片付ける
"""
import types

from instantale_modloader import (arrivals, board, choices, durations, i18n, quest_claims, quest_ends, quest_generation, state,
                                  ui)

from . import rules

t = i18n.translator(__file__)

#: 張り合う勢力の選ばれやすさ（依頼主との関係の段階 → 重み）。
RIVAL_WEIGHTS = {-2: 3, -1: 1}
QUEST_CHOICE_CLS = "QuestChoiceManager"
SETTLEMENT_QUEST = "settlement_quest"    # その第1引数。ストーリークエストは "story_quest"

#: 依頼の種類。`rival` が真なら張り合う勢力を相手にする。`worst` はその種類を選べる関係の段階の上限
#: （-2 なら敵対のときだけ、-1 なら緊張でも）。`weight` は選ばれやすさ。
#: `name` は画面と生成の頼みの両方に出る。文は舞台の物に寄せない（どの世界観でも使えるように）。
KINDS = (
    {"key": "strike", "name": i18n.mark("拠点の襲撃"), "rival": True, "worst": -2, "weight": 3,
     "brief": i18n.mark("{rival}の拠点へ正面から攻め込み、そこを預かる者を討つ"),
     "enemies": i18n.mark("拠点を守る{rival}の戦闘員や見張り"), "boss": i18n.mark("拠点を預かる{rival}の幹部")},
    {"key": "hunt", "name": i18n.mark("敵対者の討伐"), "rival": True, "worst": -1, "weight": 3,
     "brief": i18n.mark("{faction}の者を手にかけた{rival}の一隊を追い、率いる者を討つ"),
     "enemies": i18n.mark("{rival}の戦闘員"), "boss": i18n.mark("一隊を率いる{rival}の手練れ")},
    {"key": "sabotage", "name": i18n.mark("破壊工作"), "rival": True, "worst": -1, "weight": 2,
     "brief": i18n.mark("{rival}の大事な設備や蓄えのある場所へ忍び込み、使い物にならなくする"),
     "enemies": i18n.mark("その場所を守る{rival}の見張りや番人"), "boss": i18n.mark("守りを任された{rival}の者")},
    {"key": "raid", "name": i18n.mark("荷の奪取"), "rival": True, "worst": -1, "weight": 2,
     "brief": i18n.mark("{rival}が運んでいる荷を途中で襲い、奪って{faction}へ届ける"),
     "enemies": i18n.mark("荷を護る{rival}の護衛"), "boss": i18n.mark("荷を預かる{rival}の護衛の長")},
    {"key": "foil", "name": i18n.mark("企ての阻止"), "rival": True, "worst": -1, "weight": 2,
     "brief": i18n.mark("{rival}が{faction}に仕掛けようとしている企ての現場を押さえ、実行される前に潰す"),
     "enemies": i18n.mark("企てに加わる{rival}の者や雇われた荒くれ者"), "boss": i18n.mark("企てを指揮する{rival}の者")},
    {"key": "rescue", "name": i18n.mark("捕虜の奪還"), "rival": True, "worst": -1, "weight": 2,
     "brief": i18n.mark("{rival}に捕らえられた{faction}の者を、閉じ込められている場所から連れ帰る"),
     "enemies": i18n.mark("捕虜を見張る{rival}の者"), "boss": i18n.mark("捕虜を預かる{rival}の者")},
    {"key": "traitor", "name": i18n.mark("離反者の追討"), "rival": False, "weight": 3,
     "brief": i18n.mark("{faction}を裏切り、秘密や財を持って逃げた者を追い、手勢ごと討つ"),
     "enemies": i18n.mark("離反者に付いた者や雇われた用心棒"), "boss": i18n.mark("{faction}を裏切った者")},
    {"key": "gang", "name": i18n.mark("荒らす一味の掃討"), "rival": False, "weight": 3,
     "brief": i18n.mark("{faction}の縄張りを荒らし、手下を襲っている小さな一味の根城へ乗り込み、潰す"),
     "enemies": i18n.mark("一味の手下"), "boss": i18n.mark("一味の頭")},
    {"key": "recover", "name": i18n.mark("奪われた品の奪還"), "rival": False, "weight": 2,
     "brief": i18n.mark("{faction}から奪われた大切な品のありかへ踏み込み、取り戻す"),
     "enemies": i18n.mark("品を奪った者たち"), "boss": i18n.mark("品を手にしている者")},
    {"key": "escort", "name": i18n.mark("使者の護衛"), "rival": False, "weight": 2,
     "brief": i18n.mark("{faction}の使者を、襲撃が予想される道の先まで護り抜く"),
     "enemies": i18n.mark("使者を狙う襲撃者"), "boss": i18n.mark("襲撃を率いる者")},
    {"key": "coverup", "name": i18n.mark("表に出せない後始末"), "rival": False, "weight": 2,
     "brief": i18n.mark("{faction}が世間に知られたくない不始末の現場へ赴き、人目につく前に片付ける"),
     "enemies": i18n.mark("不始末から生まれた脅威や、秘密を握って居座る者"), "boss": i18n.mark("不始末の元凶")},
    {"key": "menace", "name": i18n.mark("脅威の排除"), "rival": False, "weight": 1,
     "brief": i18n.mark("{faction}の活動を妨げている危険な生き物や怪異を討つ"),
     "enemies": i18n.mark("その生き物や怪異の群れ"), "boss": i18n.mark("群れの主")},
)
KIND_BY_KEY = {kind["key"]: kind for kind in KINDS}

#: 生成の頼み（`area_description`）の末尾に足す文。
#: 主人公の名前は入れない（入れると、相手の一族の家名に使われた。VERIFICATION.md §3.98「指名依頼」）。
BRIEF = i18n.mark(
    "\n\n【勢力からの指名依頼】この依頼は、{faction}が、腕を見込んだ冒険者を名指しして頼む依頼として作ること。"
    "依頼を受ける冒険者の名前は書かないこと。"
    "{faction}は{about}。"
    "種類は「{name}」：{brief}。"
    "{side}"
    "client_name は{faction}に属する人物の名前と役職にすること。"
    "request_summary には、{named}をそのままの名前で書くこと。"
    "enemies には{enemies}を、boss には{boss}を立てること。"
    "依頼人の言葉（client_statement）は、{faction}の立場と思惑から、見込んだ相手に頼む口ぶりにすること。")
SIDE_RIVAL = i18n.mark("相手は、{faction}と{relation}の関係にある{rival}（{about}）。依頼の中で戦うのは{rival}の者で、魔物退治や街の困りごとの解決にはしないこと。")
SIDE_OWN = i18n.mark("ほかの勢力（{others}）は関わらせず、名前も出さないこと。")
NAMED_RIVAL = i18n.mark("依頼主が{faction}であることと、相手が{rival}であること")
NAMED_OWN = i18n.mark("依頼主が{faction}であること")
ABOUT = i18n.mark("{kind}：{note}")
#: 種類も説明も分からない勢力。
ABOUT_UNKNOWN = i18n.mark("この土地で力を持つ勢力の一つ")
PLAYER_FALLBACK = i18n.mark("旅人")
#: 来歴の理由。台帳に書く語なので、`INCIDENT_NAME` と同じく今のプロンプトの言語で引く。
REASON_FACTION = i18n.mark("名指しで頼んだ「{name}」を果たした")
REASON_RIVAL = i18n.mark("{faction}の側に立ち、「{name}」を請け負った")

POSTED_TEXT = i18n.mark("掲示板に、{faction}から{player}を名指しした依頼が貼り出されている。")
WAITING_TEXT = i18n.mark("{faction}が{player}に頼みたいことがあるという。{guild}の掲示板で、指名の依頼を受けられる。")
GUILD_FALLBACK = i18n.mark("ギルド")
WITHDRAWN_TEXT = i18n.mark("{faction}からの指名の依頼「{title}」は、取り下げられた。")
QUEST_MARK = i18n.mark("（指名）")
TAG = i18n.mark("指名依頼：{kind}")
TAG_PLAIN = i18n.mark("指名依頼")
ROW_FACTION = i18n.mark("依頼主")
ROW_RIVAL = i18n.mark("相手")
ROW_STANDING = i18n.mark("{name}の評価")
CARD_WAITING = i18n.mark("主人公に頼みたいことがある（{towns}のギルドの掲示板）")
CARD_OPEN = i18n.mark("{town}の掲示板に、指名の依頼「{title}」を出している（あと{days}日）")
ANY_TOWN = i18n.mark("この勢力と争っていない街")
FREE_TOWNS = i18n.mark("どの勢力も治めていない街")
TOWN_SEP = i18n.mark("、")


# ============================================================ 規則（ゲームに触らない）
def serves(ledger, faction_id, town_id):
    """その勢力の依頼が、その街の掲示板に出るか。

    治めている街と、どの勢力も治めていない街。治める街を持たない勢力は、争っていない勢力の街にも出す。
    """
    owner = rules.faction_of_town(ledger, town_id)
    if owner is None or owner == faction_id:
        return True
    owns_town = any(row.get("faction") == faction_id for row in (ledger.get("towns") or {}).values()
                    if isinstance(row, dict))
    return not owns_town and rules.relation_stage(ledger, faction_id, owner) >= 0


def trusted(ledger, faction_id, laws):
    """指名してくる相手か。友好以上で、その勢力の街で手配されていないとき（手配中は果たしても評価が上がらない）。"""
    score = ((ledger.get("standing") or {}).get(faction_id) or {}).get("score", 0)
    return rules.standing_stage(score) >= 1 and rules.gain_ceiling(ledger, faction_id, laws) == rules.STANDING_MAX


def due(ledger, faction_id, day, gap):
    """次の指名が来る頃か。前の依頼が片付いてから `gap` 日。初めてならすぐ。`gap` が 0 なら来ない。"""
    if day is None or gap <= 0 or rules.open_commission(ledger, faction=faction_id) is not None:
        return False
    last = rules.last_commission_day(ledger, faction_id)
    return last is None or day - last >= gap


def caller(ledger, town_id, day, gap, laws):
    """その街の掲示板に指名の依頼を出す勢力の id。無ければ None。

    1つの街に同時に出るのは1件。何組も待っていれば、いちばん長く待っている勢力から。
    """
    if town_id is None or rules.open_commission(ledger, town=town_id) is not None:
        return None
    found = []
    for index, faction in enumerate(ledger.get("factions") or []):
        faction_id = faction["id"]
        if trusted(ledger, faction_id, laws) and serves(ledger, faction_id, town_id) and due(ledger, faction_id, day, gap):
            last = rules.last_commission_day(ledger, faction_id)
            found.append((last is not None, last or 0, index, faction_id))
    return min(found)[3] if found else None


def _weighted(rows, rng):
    """`[(重み, 値)]` から1つ。"""
    pick = rng.random() * sum(weight for weight, _value in rows)
    for weight, value in rows:
        pick -= weight
        if pick < 0:
            return value
    return rows[-1][1]


def choose(ledger, faction_id, rival_percent, rng):
    """`(種類, 相手の勢力の id)`。相手の要らない種類なら相手は None。その勢力の前の依頼と同じ種類は続けない。"""
    rivals = [(RIVAL_WEIGHTS[stage], (other["id"], stage)) for other in ledger.get("factions") or []
              for stage in (rules.relation_stage(ledger, faction_id, other["id"]),)
              if other["id"] != faction_id and stage in RIVAL_WEIGHTS]
    rival, stage = None, 0
    if rivals and rng.random() * 100 < rival_percent:
        rival, stage = _weighted(rivals, rng)
    kinds = [kind for kind in KINDS if kind["rival"] == (rival is not None) and stage <= kind.get("worst", 0)]
    past = rules.commissions(ledger, faction=faction_id)
    before = past[-1].get("kind") if past else None
    fresh = [kind for kind in kinds if kind["key"] != before] or kinds
    return _weighted([(kind["weight"], kind) for kind in fresh], rng), rival


def _about(faction, lang):
    kind, note = faction.get("kind") or "", str(faction.get("note") or "").rstrip("。. ")
    if kind and note:
        return rules.prompt_text(ABOUT, lang).format(kind=kind, note=note)
    return kind or note or rules.prompt_text(ABOUT_UNKNOWN, lang)


def brief_text(ledger, faction_id, kind, rival_id, lang=None):
    """依頼の生成の頼みに足す文。`lang` はプロンプトの言語（省けば今の言語）。"""
    def words(text, **more):
        return rules.prompt_text(text, lang).format(faction=faction["name"], rival=rival["name"] if rival else "", **more)

    faction = rules.faction_by_id(ledger, faction_id)
    rival = rules.faction_by_id(ledger, rival_id) if rival_id else None
    others = [row["name"] for row in ledger.get("factions") or [] if row["id"] != faction_id]
    if rival is not None:
        stage = rules.relation_stage(ledger, faction_id, rival_id)
        side = words(SIDE_RIVAL, relation=rules.prompt_text(rules.RELATION_NAMES[stage], lang), about=_about(rival, lang))
    else:
        side = words(SIDE_OWN, others=rules.prompt_text(TOWN_SEP, lang).join(others)) if others else ""
    return words(BRIEF, about=_about(faction, lang), name=words(kind["name"]), brief=words(kind["brief"]),
                 side=side, named=words(NAMED_RIVAL if rival is not None else NAMED_OWN),
                 enemies=words(kind["enemies"]), boss=words(kind["boss"]))


def changes_of(ledger, row):
    """果たしたときの向き。`rules.read_incident` と同じ `{勢力の id: (向き, 理由)}`。"""
    faction = rules.faction_by_id(ledger, row.get("faction"))
    kind = KIND_BY_KEY.get(row.get("kind"))
    if faction is None:
        return {}
    name = rules.prompt_text(kind["name"]) if kind else str(row.get("title") or "")
    changes = {faction["id"]: (1, rules.prompt_text(REASON_FACTION).format(name=name))}
    if rules.faction_by_id(ledger, row.get("rival")) is not None:
        changes[row["rival"]] = (-1, rules.prompt_text(REASON_RIVAL).format(faction=faction["name"], name=name))
    return changes


# ============================================================ 流れ
def install(env):
    """`env`: ctx, write, worlds, ensure(app), cfg(), notify(key), rng, owner, settle(app, 台帳, 向き, 手配, 種類, 題名)。

    戻り値は `after_days(app)`・`owns(app, quest_id, title)`・`lines(app, 台帳, {街の id: 名前})`。
    """
    ctx, write, worlds, rng = env.ctx, env.write, env.worlds, env.rng
    owner = env.owner + ":commission"
    screen = ui.Screen(ctx, write, tag="commission")
    snapshot = {}               # `{周回: 出ている依頼の id}`。窓口 `quest_claims` は錠を待たずに読む
    moving = {"depth": 0}       # 街から街への移動の最中か（日数は、いる街が替わる前に進む）

    def laws_of(app):
        return ui.lawfulness_by_area(getattr(app, "player", None))

    def here_id(app):
        found = ui.area_id_of(ui.current_area(app))
        return None if found in (None, "") else str(found)

    def ready(app):
        """いまの周回の `(鍵, 台帳)`。勢力が使えなければ `(None, None)`。"""
        ledger = env.ensure(app)
        if not ledger or ledger.get("status") != rules.READY:
            return None, None
        return worlds.playthrough(app), ledger

    def publish(key, ledger):
        """錠なしで答える写しを作り直す（控えを書くたびに、錠の中で呼ぶ）。"""
        snapshot[key] = tuple(str(row["quest"]) for row in rules.commissions(ledger, status=rules.OPEN))

    def quest_state(app, row):
        """控えの依頼の状態。世界に無い・同じ id の別の依頼なら None。"""
        quest = ui.quest_of(app, str(row.get("quest")))
        if quest is None or ui.quest_value(quest, "quest_title") != row.get("title"):
            return None
        return ui.quest_status(quest)

    def when_idle(app, then, tag):
        changed = state.other_save(app)
        screen.when_idle(app, then, cancel_if=lambda: changed() or (ui.busy_flags(app, on_quest=True) or [None])[0],
                         proceed_on_timeout=True, tag="commission " + tag)

    def say_when_idle(app, lines, tag):
        if lines:
            when_idle(app, lambda: [screen.say(app, line) for line in lines], tag)

    def finish(app, key, ledger, row):
        """果たした依頼を数える。錠の中で呼ぶ。段階が変わった勢力があれば真。"""
        row["status"], row["ended"] = rules.DONE, ui.game_day(app)
        if row.get("counted") is not None:
            write("commission: #{} done again; already counted".format(row["quest"]))
            return False
        moved = env.settle(app, ledger, changes_of(ledger, row), laws_of(app), env.cfg()["COMMISSION_GAIN"],
                           rules.COMMISSION, str(row.get("title") or ""))
        write("commission: #{} {} of {} done: {}".format(
            row["quest"], row["kind"], row["faction"],
            ", ".join("{} {}->{}".format(f, b, a) for moves, _c in moved for f, b, a, _why in moves) or "no move"))
        return any(changed for _moves, changed in moved)

    def tidy(app, key):
        """出ている依頼を見回る。果たした分を数え、期限切れと友好でなくなった勢力の分を世界から片付ける。"""
        if getattr(app, "world", None) is None:
            return
        day, lines, changed = ui.game_day(app), [], False
        with worlds.lock:
            ledger = worlds.load(key)
            for row in rules.commissions(ledger, status=rules.DONE):
                # 果たした日の、果たす前のセーブを読んだ（日付では見分けられない）。動かした点は残るので、二度は数えない
                if quest_state(app, row) not in (None, ui.QUEST_COMPLETED):
                    row.update(status=rules.OPEN, ended=None, counted=row.get("ended"))
                    write("commission: #{} is open again (older save)".format(row["quest"]))
            for row in rules.commissions(ledger, status=rules.OPEN):
                status = quest_state(app, row)
                if status is None:
                    ledger["commissions"].remove(row)       # 消された（ほかの MOD・エディタ）。また指名が来る
                    write("commission: #{} is gone from the world; forgotten".format(row["quest"]))
                    continue
                if status == ui.QUEST_COMPLETED:
                    changed = finish(app, key, ledger, row) or changed
                    continue
                late = day is not None and days_left(app, row, day) <= 0
                if not late and trusted(ledger, row["faction"], laws_of(app)):
                    continue
                if not ui.remove_quest(app, row["quest"]):
                    continue                                # 受けている最中。帰ってから見る
                row["status"], row["ended"] = rules.WITHDRAWN, day
                write("commission: #{} withdrawn ({})".format(row["quest"], "late" if late else "no longer trusted"))
                if here_id(app) == row["town"]:
                    lines.append(t(WITHDRAWN_TEXT, title=row.get("title") or "",
                                   faction=(rules.faction_by_id(ledger, row["faction"]) or {}).get("name", "")))
            for row in rules.commissions(ledger, status=rules.WITHDRAWN):
                # 取り下げた後、ゲームの保存の前に終わったセーブには依頼が残っている
                if quest_state(app, row) not in (None, ui.QUEST_COMPLETED) and ui.remove_quest(app, row["quest"]):
                    write("commission: #{} was already withdrawn; removed again".format(row["quest"]))
            publish(key, ledger)
            worlds.save(key)
        if changed:
            env.notify(key)
        say_when_idle(app, lines, "withdrawn")

    def days_left(app, row, day):
        """取り下げまでの日数。期限の控えが無い行は、いまの宿泊の期間から出す。"""
        limit = row.get("limit") or durations.quest_deadline_days(app)
        return limit - (day - (row.get("day") or 0))

    # -------------------------------------------------------- 掲示板
    def plan(app):
        """掲示板を開いた。この街に指名してくる勢力があれば、依頼を作らせる関数を返す。"""
        key, ledger = ready(app)
        if key is None:
            return None
        tidy(app, key)
        cfg, town = env.cfg(), here_id(app)
        with worlds.lock:
            ledger = worlds.load(key)
            faction_id = caller(ledger, town, ui.game_day(app), cfg["COMMISSION_GAP_DAYS"], laws_of(app))
            if faction_id is None:
                return None
            kind, rival = choose(ledger, faction_id, cfg["COMMISSION_RIVAL_PERCENT"], rng)
            faction = rules.faction_by_id(ledger, faction_id)["name"]
            brief = brief_text(ledger, faction_id, kind, rival)

        def make():
            write("commission: {} asks for {} against {} in area {}".format(faction_id, kind["key"], rival, town))
            quest_id = quest_generation.make(app, owner, ctx, brief=brief, tag="commission", write=write)
            if quest_id is None:
                return None
            title = str(ui.quest_value(ui.quest_of(app, quest_id), "quest_title") or "")
            limit = durations.quest_deadline_days(app, write=write)
            with worlds.lock:
                book = worlds.load(key)
                rules.add_commission(book, {
                    "quest": quest_id, "title": title, "faction": faction_id, "rival": rival, "kind": kind["key"],
                    "town": town, "day": ui.game_day(app), "limit": limit, "status": rules.OPEN, "ended": None})
                publish(key, book)
                worlds.save(key)
            write("commission: made #{} {!r}".format(quest_id, title))
            return t(POSTED_TEXT, faction=faction, player=ui.player_name(app, t(PLAYER_FALLBACK)))
        return make

    quest_generation.on_board(owner, ctx, plan, write=write)

    # -------------------------------------------------------- 知らせ
    def tell(app):
        """いる街に指名してくる勢力があれば、1件につき1回だけ知らせる。"""
        key, ledger = ready(app)
        town = here_id(app)
        if key is None or town is None:
            return
        area = (ui.world_areas(app) or {}).get(town)
        guild = ui.find_guild(area)[0]
        if guild is None:
            return
        def untold():
            """まだ知らせていない指名 `(台帳, 勢力の id, 前の指名の日)`。錠の中で呼ぶ。"""
            book = worlds.load(key)
            faction_id = caller(book, town, ui.game_day(app), env.cfg()["COMMISSION_GAP_DAYS"], laws_of(app))
            told = book.setdefault("commission_told", {})
            stamp = rules.last_commission_day(book, faction_id) if faction_id else None
            if faction_id is None or (faction_id in told and told[faction_id] == stamp):
                return None
            return book, faction_id, stamp

        with worlds.lock:
            if untold() is None:
                return

        def show():
            # 知らせた印は出すときに付ける。待つ間に取りやめたら、次の機会にまた知らせる
            if here_id(app) != town:
                return
            with worlds.lock:
                found = untold()
                if found is None:
                    return
                book, faction_id, stamp = found
                book["commission_told"][faction_id] = stamp
                worlds.save(key)
                faction = rules.faction_by_id(book, faction_id)["name"]
            screen.say(app, t(WAITING_TEXT, faction=faction, player=ui.player_name(app, t(PLAYER_FALLBACK)),
                              guild=ui.facility_name(app, guild) or t(GUILD_FALLBACK)))

        when_idle(app, show, "waiting")

    def after_days(app):
        # 移動の間に進んだ日数の分は、着いてから見る。ここで見ると、出発した街の知らせになる
        if moving["depth"] > 0:
            return
        key, _ledger = ready(app)
        if key is not None:
            tidy(app, key)
            tell(app)

    def leave_town(_call):
        with worlds.lock:
            moving["depth"] += 1

    def reach_town(_call):
        with worlds.lock:
            moving["depth"] = max(0, moving["depth"] - 1)

    arrivals.on(owner, ctx, (arrivals.AREA,), enter=leave_town, leave=reach_town,
                after=lambda call: after_days(call.app), write=write)

    # -------------------------------------------------------- 果たした
    def end_before(call):
        return None if call.quest_id is None else (str(call.quest_id), ui.quest_value(call.quest, "quest_title"))

    def leave_uncounted(app, quest_id, title):
        """この世界で勢力を切っている間に果たした依頼の行を閉じる（入れ直したときに、さかのぼって数えない）。"""
        key = worlds.playthrough(app)
        with worlds.lock:
            ledger = worlds.load(key)
            for row in rules.commissions(ledger, status=rules.OPEN):
                if str(row["quest"]) == str(quest_id) and row.get("title") == title \
                        and quest_state(app, row) == ui.QUEST_COMPLETED:
                    row["status"], row["ended"] = rules.UNCOUNTED, ui.game_day(app)
                    publish(key, ledger)
                    worlds.save(key)
                    write("commission: #{} done while the factions are off; not counted".format(quest_id))

    def end_after(call):
        if call.app is None or not call.memo:
            return
        if not env.enabled(call.app):
            leave_uncounted(call.app, *call.memo)
            return
        key, ledger = ready(call.app)
        if key is not None and owns(call.app, *call.memo):
            tidy(call.app, key)

    quest_ends.on(owner, ctx, before=end_before, after=end_after, write=write)

    def owns(app, quest_id, title):
        """指名の依頼か（ストーリークエストは街の依頼と id が重なるので題名も見る。GAME.md §2.9）。"""
        key = worlds.playthrough(app)
        with worlds.lock:
            return any(str(row["quest"]) == str(quest_id) and row.get("title") == title
                       for row in rules.commissions(worlds.load(key)))

    # -------------------------------------------------------- 画面とほかの MOD へ
    def reserved(app):
        """主人公だけの依頼（窓口 `quest_claims`）。

        錠を待たない（338 の `urgent_quests` と同じ。窓口の決まり）。待たずに取れたときだけ控えを読み、取れなければ写しで答える。
        この世界で勢力を切ってあれば無し（果たしても数えないので、札も「（指名）」も出さない）。
        """
        if not env.enabled(app):
            return ()
        key = state.playthrough_key(app)
        if worlds.lock.acquire(blocking=False):
            try:
                publish(key, worlds.load(key))
            finally:
                worlds.lock.release()
        return snapshot.get(key) or ()

    quest_claims.declare_reserved(owner, ctx, reserved)

    def open_row(app, quest_id):
        """`(台帳, 出ている依頼の行)`。錠の中で呼ぶ。指名の依頼でなければ行は None。"""
        ledger = worlds.load(worlds.playthrough(app))
        for row in rules.commissions(ledger, status=rules.OPEN):
            if str(row["quest"]) == str(quest_id):
                return ledger, row
        return ledger, None

    def notes(app, quest_id):
        """掲示板の依頼に添える事情（窓口 `board`）。"""
        if str(quest_id) not in reserved(app):
            return None
        with worlds.lock:
            ledger, row = open_row(app, quest_id)
            if row is None:
                return None
            faction, rival = (rules.faction_by_id(ledger, row.get(name)) for name in ("faction", "rival"))
            rows = [(t(ROW_FACTION), faction["name"] if faction else "?", None)]
            kind = KIND_BY_KEY.get(row.get("kind"))
            if rival:
                rows.append((t(ROW_RIVAL), rival["name"], None))
            laws, changes = laws_of(app), changes_of(ledger, row)
            for faction_id, (change, _reason) in changes.items():
                for moved, before, after, _why in rules.plan_incident(
                        ledger, faction_id, change, env.cfg()["COMMISSION_GAIN"], changes, kind=rules.COMMISSION,
                        ceiling=rules.gain_ceiling(ledger, faction_id, laws)):
                    if after != before:
                        rows.append((t(ROW_STANDING, name=rules.faction_by_id(ledger, moved)["name"]),
                                     "{:+d}".format(after - before), "gain" if after > before else "loss"))
            day = ui.game_day(app)
            left = None if day is None else max(0, days_left(app, row, day))
        return {"kind": t(TAG, kind=t(kind["name"])) if kind else t(TAG_PLAIN), "rows": rows, "days": left}

    board.declare_notes(owner, ctx, notes)

    def offer(app, view):
        """ゲームの掲示板で、指名の依頼のボタンに印を付けた写しを出す（338 の「（街の出来事）」と同じ形）。"""
        ours = reserved(app)
        if not ours:
            return None
        out, mark = [], t(QUEST_MARK)
        for entry in view.buttons:
            if ui.spec_cls_name(entry) != QUEST_CHOICE_CLS:
                continue
            args, text = ui.spec_args(entry), entry.get("text") or ""
            # ストーリークエストは街の依頼と id が重なる（GAME.md §2.9）
            if isinstance(args, (list, tuple)) and len(args) >= 2 and args[0] == SETTLEMENT_QUEST and str(args[1]) in ours \
                    and not text.endswith((QUEST_MARK, mark)):
                out.append(choices.Choice(text + mark, base=entry, replace=True))
        return out or None

    choices.provide(ctx, screen, offer=offer, owner=owner)

    def lines(app, ledger, area_names):
        """「勢力と情勢」のカードに出す行 `{勢力の id: 文}`。出している依頼か、頼みたいことがある旨。"""
        out, day, laws, gap = {}, ui.game_day(app), laws_of(app), env.cfg()["COMMISSION_GAP_DAYS"]
        for faction in ledger.get("factions") or []:
            faction_id = faction["id"]
            row = rules.open_commission(ledger, faction=faction_id)
            if row is not None:
                left = days_left(app, row, day or 0)
                out[faction_id] = t(CARD_OPEN, town=area_names.get(row["town"], row["town"]),
                                    title=row.get("title") or "", days=max(0, left))
            elif trusted(ledger, faction_id, laws) and due(ledger, faction_id, day, gap):
                own = [town for town, found in (ledger.get("towns") or {}).items()
                       if isinstance(found, dict) and found.get("faction") == faction_id]
                # ほかの勢力の指名が出ている街では受けられない（1つの街に1件）
                free = [area_names.get(town, town) for town in own if rules.open_commission(ledger, town=town) is None]
                if own and any(rules.faction_of_town(ledger, str(town)) is None and ui.find_guild(area)[0] is not None
                               and rules.open_commission(ledger, town=str(town)) is None
                               for town, area in (ui.world_areas(app) or {}).items()):
                    free.append(t(FREE_TOWNS))
                if free or not own:
                    out[faction_id] = t(CARD_WAITING, towns=t(TOWN_SEP).join(free) or t(ANY_TOWN))
        return out

    return types.SimpleNamespace(after_days=after_days, owns=owns, lines=lines)
