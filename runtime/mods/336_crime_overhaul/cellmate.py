# -*- coding: utf-8 -*-
"""同房の囚人。服役の始まりに新しく作った囚人が同じ房に入り、年ごとに親しくなる。仕様は DOC.md「同房の囚人」。

決めた仕様（2026-10-05）:
- 既存の冒険者ではなく、新しく作る。服役の始まりに確率で現れる
- 牢の中では会話できる（ゲームの会話。年は進まない）。服役で1年過ごすたびに好感度が上がる
- 好感度が高ければ、脱獄の決行の戦闘に仲間として加勢する。勝つか逃げれば仲間のまま外へ。
  主人公が倒れればゲームオーバー（決行の決まりのまま）。囚人だけが倒れたら、ゲームが仲間の死として退場させる
- 主人公が牢を出たら（釈放・脱獄・処刑場からの脱出）、街のギルドの冒険者に加わり、雇える

作り方は `320_` と同じ（LLM に人物を書かせ、ローダの `modnpc.create` で雇える ModNPC にする。TECH.md §5.7）。
名前は `naming` がその土地の人名に合わせて先に決め、年恰好は `naming.LOOKS` から引く（名前の男女と食い違わないように）。
セーブにも世界の骨格にも書かない。MOD を外すと居なくなり、入れ直すと戻る。
版9までは `npcs.make_npc` でセーブに残る本物として作っていた。その人たちはそのまま扱う（`enroll` / `place_at_guild` の分岐）。
牢の場所は無いので、服役の間は街のギルドに置き、冒険者の一覧（`adventurer_npcs`）には載せない。
出所のときに一覧へ載せる（雇えるのは一覧に載った冒険者。仲間に入れるにも要る）。
作った直後にゲーム自身の `generate_npc_detail` で HP・スキル・立ち絵を埋める
（埋めないまま戦闘に出すと落ちる。GAME.md §2.23）。
控えは `state\\crime_overhaul\\<世界×主人公>.json` の `cellmates`（{id: {name, crime, area, guild, status, years}}）。
`status` は "jailed"（牢の中）/ "breaking"（決行の戦闘に加勢中）/ "party"（一緒に外へ出て仲間）/ "free"（ギルドの冒険者）/
"dead"（決行の戦闘で倒れた。ゲームは倒れた仲間を死なせる（`config['is_dead']`。GAME.md §2.22）。実機）。
"""

from instantale_modloader import choices, confinement, frames, i18n, llm, modnpc, npcs, state, ui

from . import jailbreak, naming

t = i18n.translator(__file__)

TALK_LABEL = i18n.mark("{name}と話す")
MANAGER_NAME = "mod_crime_cellmate"
OWNER = "336_crime_overhaul"        # ModNPC の持ち主の名乗り。id と控えに入るので変えない
COMPOSE_TIMEOUT = 90.0
COMPOSE_MAX_TOKENS = 900
DIFFICULTY_MAX = 76                 # get_npc_employ_price の定義域（`320_` と同じ）
CONVERSATION_SPEC = "ConversationStartManager"
#: 作るときの関係の印（`relationship.player.relationship` の並び。ゲームは「家族」「同行中」などをここに足す）。
RELATION_TAG = "同房の囚人"

ARRIVE_TEXT = i18n.mark("同じ房に、もう一人の囚人がいた。{name}。{crime}で捕まったという。")
YEAR_TEXT = i18n.mark("{name}と同じ房で一年を過ごした。（好感度 {before} → {after}）")
NO_ACTION_TEXT = i18n.mark("（牢の中では、話すことしかできない）")
#: 牢の中の会話から外すゲームの選択肢（雇う）。spec は `ConversationPhaseManager(app, '雇いたい')`。
#: ボタンの字は原文とゲームの訳の表で引いた字（`i18n.game`）の両方を受ける。
HIRE_TEXT = "雇いたい"
CONFINED_TEXT = "牢の中で同房の囚人と話している"
JAIL_SCREEN_TEXT = "牢の中で脱獄の備えを選んでいる"
CUSTODY_TEXT = "牢に入っている"
ASSIST_TEXT = i18n.mark("{name}が隣で身を起こした。置いていくなと言わんばかりに、拳を固めている。")
ASSIST_FREE_TEXT = i18n.mark("{name}も共に牢を抜け出した。")
ASSIST_DEAD_TEXT = i18n.mark("{name}は看守たちの刃に倒れ、もう起き上がらなかった。")
RELEASE_TEXT = i18n.mark("{name}も、ほどなく牢を出たらしい。{town}のギルドで顔を見かけるかもしれない。")
#: 土地の名前が引けないときの呼び名（画面に出す文と会話の文脈。会話の文脈ではプロンプトの言語で引く）。
TOWN_FALLBACK = i18n.mark("この街")
#: 会話の文脈（ゲームのその言語のプロンプトに入る）。ほかの言語の文は lang/ の表から引く（表に無い言語は英語。
#: TECH.md §5.17）。英語の表の見出しはゲームの英語のプロンプトの角括弧の形にしてある。
#: 土地の名前が引けないときは `TOWN_FALLBACK`、主人公の名前が引けないときと罪状が空のときは下の語。
NOTE_JAILED = i18n.mark("【同房】あなたは今、{town}の牢に入っている囚人で、{player}と同じ房にいる。"
                        "罪状は{crime}。{player}とはこれまでに{years}年を同じ房で過ごした。"
                        "看守の目を盗んで小声で話している。牢の外へは出られない。")
NOTE_FREE = i18n.mark("【かつての同房】あなたは{town}の牢で{player}と同じ房にいた元囚人（罪状は{crime}）。"
                      "{player}とは{years}年を共に過ごし、今は牢を出ている。")
NOTE_PLAYER_FALLBACK = i18n.mark("主人公")
NOTE_CRIME_FALLBACK = i18n.mark("不明")
#: 言語ごとの関係の印（セーブの `relationship` に書く語。`t.pick` で引き、表に無い言語は英語の語。
#: 前の版は `llm.for_language` で引き、表に無い言語は原文だった）。
RELATION_TAGS = {"ja": RELATION_TAG, "en": "Cellmate"}
#: 罪状と口調の長さの上限（字）。英語は日本語の1字がおよそ2〜3字に当たる見込みで広げる。
#: 罪状は控えと物語欄には全文で書き、会話の文脈（`NOTE_JAILED` / `NOTE_FREE`）に入れるときだけこの字数で切る。
#: 表に無い言語は英語の値（`t.pick`。前の版の罪状と口調は日本語の値だった）。
CRIME_LIMITS = {"ja": 60, "en": 150}
SPEECH_LIMITS = {"ja": 120, "en": 300}
#: 答えの名前と人物の欄を切る字数（言語コード → 欄 → 字数）。日本語の値は前の版の値（ローダの `npcs` の既定）。
#: 英語の値は `320_` の `TEXT_LIMITS` と同じ（英語の答えが日本語の字数で切れて欠けていたため）。
#: 名前は立ち絵のフォルダ名になるので上限を残す。表に無い言語は英語の値（日本語より短い字数で切らないため）。
TEXT_LIMITS = {
    "ja": {"name": 24, "profile": 400, "personality": 400, "look_description": 400},
    "en": {"name": 40, "profile": 900, "personality": 500, "look_description": 600},
}


def text_limit(field, lang=None):
    """答えの欄 `field` を切る字数。`lang` を省けば今のプロンプトの言語。"""
    return t.pick(TEXT_LIMITS, _lang=lang or llm.prompt_language())[field]


def crime_for_note(crime, lang=None):
    """会話の文脈に入れる罪状（言語 `lang` の `CRIME_LIMITS` の字数で切る。表に無い言語は英語の値）。"""
    return str(crime or "")[:t.pick(CRIME_LIMITS, _lang=lang or llm.prompt_language())]

#: 人への構え。任せると、情に厚い囚人ばかりになる（VERIFICATION.md §3.181）。
STANCES = ("同じ房の者の寝床や食べ物を気にかけ、自分の分を分ける", "牢の決まりや看守の癖を、訊かれる前から教えたがる",
           "面倒見は良いが口うるさく、寝起きや行儀まで直させようとする",
           "他人に興味が無く、同じ房の者が替わっても気にしない", "必要なこと以外は話さず、一人の時間を邪魔されるのを嫌う",
           "罪を認めていて、言い訳も自慢もせず淡々と過ごす", "陽気で、牢の中でも冗談と作り話が絶えない",
           "見栄っ張りで、小さな罪を大仕事のように話す", "気が小さく、物音や足音にいちいち身を固くする",
           "負けず嫌いで、暇さえあれば力比べや賭けを持ちかける", "疑い深く、親切にされると何が目当てかを訊く",
           "貸し借りに細かく、もらった物は必ず同じだけ返し、返さない者を嫌う",
           "自分は悪くないと言い続け、誰にでも身の上の不満を聞かせる", "抜け目が無く、誰と親しくすれば得かを考えてから口をきく",
           "気に入らない相手には口が悪く、弱いと見れば雑用を押し付ける", "騙されるほうが悪いと思っていて、人をかついだ話を得意げにする")
PROMPT = (
    "あなたはRPGの世界で、牢に入っている囚人NPCを1人考える係です。\n"
    "この囚人は、捕まった主人公と同じ房に入れられています。\n"
    "\n"
    "【この世界の概要】\n"
    "{overview}\n"
    "\n"
    "舞台となる土地: {area}\n"
    "土地の様子: {notes}\n"
    "この土地の強さの目安: 難易度{difficulty}（0〜76。大きいほど強い）\n"
    "この人物の名前: {name}\n"
    "この人物の年恰好: {look_ja}\n"
    "この人物の人への構え: {stance}\n"
    "\n"
    "次の項目を考えてください。\n"
    "- crime: {language}。捕まった罪状。この世界にある物・場所・決まりに即した短い句\n"
    "- profile: {language}。経歴と捕まった経緯。2〜3文。腕に覚えがあり、牢を出たら冒険者として身を立てるつもりでいる\n"
    "- personality: {language}。性格。1〜2文。人への構えを必ず含め、書かれていない優しさや冷酷さを足さない\n"
    "- speech_style: {language}。口調の特徴。1文\n"
    "- look_description: {language}。見た目。1〜2文。牢の中での身なりで書く\n"
    "- look: 英語。外見を表す短い句を5つ、カンマ区切り。1つ目は {look}\n"
)


clean_text = npcs.clean_text


clean_look = npcs.clean_look


def raised_affinity(before, step, ceiling=None):
    """1年ぶん上げた好感度。読めなければ 0 から。"""
    base = before if frames.is_number(before) else 0
    after = int(base) + max(0, int(step))
    return min(after, int(ceiling)) if ceiling is not None else after


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg

    # ---------------------------------------------------- 控え
    def mates(app):
        """`(周回の鍵, {id: 控え})`。書き換えたら `worlds.save` すること（錠は呼び側）。"""
        playthrough = worlds.playthrough(app)
        bucket = worlds.load(playthrough)
        found = bucket.get("cellmates")
        if not isinstance(found, dict):
            found = bucket["cellmates"] = {}
        return playthrough, found

    def jailed(app, statuses=("jailed",)):
        """牢の中（または決行に加勢中）の同房の囚人 `(id, 控え)`。いなければ None。

        世界に居ない人物の控えは数えない（ゲームオーバーの後に同じ名前で作り直すと、
        前の周回の控えが同じ鍵に残る。`drop_absent`）。
        """
        with worlds.lock:
            _key, found = mates(app)
            for npc_id, mate in found.items():
                if isinstance(mate, dict) and mate.get("status") in statuses \
                        and same_person(app, npc_id, mate):
                    return str(npc_id), dict(mate)
        return None

    def same_person(app, npc_id, mate):
        """控えの囚人が、今の世界のその id の人物か。

        ゲームオーバーの後に同じ名前で作り直すと、前の周回の控えが同じ鍵に残り、
        id は新しい周回の別の人物に使い回されうるので、名前も見る。
        """
        character = ui.character_of(app, str(npc_id))
        name = mate.get("name") if isinstance(mate, dict) else None
        return character is not None and (not name or getattr(character, "name", None) == name)

    def drop_absent(app):
        """牢の中・加勢中のまま世界に居ない人物の控えを捨てる。人物が揃っている刑の始まりでだけ呼ぶ。"""
        with worlds.lock:
            key, found = mates(app)
            gone = [npc_id for npc_id, mate in found.items()
                    if isinstance(mate, dict) and mate.get("status") in ("jailed", "breaking")
                    and not same_person(app, npc_id, mate)]
            for npc_id in gone:
                found.pop(npc_id, None)
            if gone:
                worlds.save(key)
        if gone:
            write("cellmate: dropped the record(s) of {} (not in this world; a previous playthrough)".format(gone))

    def is_dead(app, npc_id):
        """死の印はゲームの人物と modnpc の人物で置き場が違う（両方を `npcs.is_dead` が見る。GAME.md §2.22）。"""
        return npcs.is_dead(ui.character_of(app, npc_id))

    def set_mate(app, npc_id, **changes):
        with worlds.lock:
            playthrough, found = mates(app)
            mate = found.get(str(npc_id))
            if isinstance(mate, dict):
                mate.update(changes)
                worlds.save(playthrough)

    # ---------------------------------------------------- 作る
    exp_level_for = npcs.exp_level

    guild_of = ui.guild_of

    def compose(app, area, difficulty):
        """囚人1人ぶんの項目と罪状。書けなければ `(None, None)`。"""
        lang = llm.output_language()        # 項目は世界の言語で書かせる（TECH.md §5.3）
        category, look_ja, _young = cfg._RNG.choice(naming.LOOKS)
        name = naming.choose(ctx, app, area, look_ja, rng=cfg._RNG, lang=lang, limit=text_limit("name"),
                             manager_name=MANAGER_NAME, label="cellmate", write=write)
        if not name:
            return None, None
        structure = llm.create_structure(
            ctx, "ModCellmate",
            {"crime": (str, ...), "profile": (str, ...), "personality": (str, ...), "speech_style": (str, ...),
             "look_description": (str, ...), "look": (str, ...)},
            label="cellmate")
        prompt = PROMPT.format(name=name, look=category, look_ja=look_ja, difficulty=difficulty,
                               stance=cfg._RNG.choice(STANCES),
                               **naming.place_of(app, area, lang))
        data = llm.ask(ctx, MANAGER_NAME, llm.add_language_rule([{"role": "user", "content": prompt}], lang),
                       timeout=COMPOSE_TIMEOUT, structure=structure, max_tokens=COMPOSE_MAX_TOKENS,
                       label="cellmate", write=write)
        if not isinstance(data, dict):
            return None, None
        crime = clean_text(data.get("crime"), None)     # 控えには全文（会話の文脈に入れるときに切る）
        if not crime:
            return None, None
        fields = {"name": name,
                  "profile": clean_text(data.get("profile"), text_limit("profile")),
                  "personality": clean_text(data.get("personality"), text_limit("personality")),
                  "speech_style": clean_text(data.get("speech_style"),
                                             t.pick(SPEECH_LIMITS, _lang=llm.prompt_language())),
                  "look_description": clean_text(data.get("look_description"), text_limit("look_description")),
                  "category": category,
                  "look": clean_look(data.get("look"), category),
                  "job": "adventure",
                  "age": 20,
                  "experience_level": exp_level_for(difficulty),
                  # 関係の印は「初対面」ではなく「同房の囚人」（`320_` の「初対面」のままにすると、出所後の会話で
                  # 文脈に「同じ房にいた」と渡しても、相手が初対面の名乗りをした。実機）。
                  # 好感度の言葉はゲームの訳の表で、関係の印は言語の表で引く（英語の世界はゲームの英語のプロンプトに入る）。
                  "relationship": {"player": {
                      "affinity": 0, "affinity_text": i18n.game("警戒心がある"),
                      "relationship": [t.pick(RELATION_TAGS, _lang=llm.prompt_language())],
                      "conversation_count": 0}}}
        return fields, crime

    def make_cellmate(app, changed):
        """同房の囚人を作り、街のギルドに置く（一覧には載せない）。作れたら `(id, 控え)`。

        `changed` は `state.other_save`。項目を書かせる間に別のセーブが開かれていたら、何も置かない。
        詳細生成の間なら、置いた人は前のセーブの控えに残り、その刑を始め直したときに同じ房に居る。
        """
        area = ui.current_area(app)
        area_id = ui.area_id_of(area)
        guild_id, _guild = guild_of(area)
        if guild_id is None:
            write("cellmate: no guild in area {}; nobody joins the cell".format(area_id))
            return None
        difficulty = min(DIFFICULTY_MAX, max(0, int(env.area_difficulty(app) or 0)))
        fields, crime = compose(app, area, difficulty)
        if changed():
            return None
        if fields is None:
            write("cellmate: the LLM gave no usable cellmate")
            return None
        npc_id = modnpc.create(app, OWNER, fields, area_id, guild_id, enrolled=False,
                               config={"level_of_detail": 1, "difficulty_level": difficulty}, write=write)
        if npc_id is None:
            write("cellmate: modnpc.create failed")
            return None
        name = ui.character_name(app, npc_id, fallback=fields["name"])
        mate = {"name": name, "crime": crime, "area": str(area_id), "guild": guild_id,
                "status": "jailed", "years": 0}
        with worlds.lock:
            playthrough, found = mates(app)
            found[str(npc_id)] = mate
            worlds.save(playthrough)
        character = ui.character_of(app, npc_id)
        detail = getattr(app, "generate_npc_detail", None)
        if character is not None and callable(detail):
            try:
                detail(character)       # HP・スキル・立ち絵（埋めないまま戦闘に出すと落ちる）
            except Exception:
                ctx.log_exc("crime incentive: generate_npc_detail failed for the cellmate")
        if changed():
            return None
        write("cellmate: {} {!r} ({}) joined the cell in area {} (difficulty {}, Lv {})".format(
            npc_id, name, crime, area_id, difficulty, fields["experience_level"]))
        return str(npc_id), mate

    making = {"on": False}

    def arrive(app, changed):
        """刑の始まりの抽選。囚人を作れたら `(id, 控え)`。"""
        try:
            if app is None:
                return None
            drop_absent(app)
            if not cfg.CELLMATE_ENABLED or jailed(app, ("jailed", "breaking")) is not None:
                return None
            roll = cfg._RNG.random() * 100
            write("cellmate: roll {:.0f} < {}%?".format(roll, cfg.CELLMATE_PCT))
            if roll >= cfg.CELLMATE_PCT:
                return None
            # この時点でゲームは判決の「はい」を押せる状態に戻しているので、待つ間は待機表示を出す
            screen.busy_on(app)
            try:
                return make_cellmate(app, changed)
            finally:
                if changed():
                    screen.busy_leave(app)
                else:
                    screen.busy_off(app, restore=False)
        except Exception:
            ctx.log_exc("crime incentive: cannot make the cellmate")
            return None

    @ctx.wrap("__main__:ImprisonmentStartManager.execute", required=False, safe=True)
    def imprisonment_start(orig, self, *args, **kwargs):
        """新しい刑期。確率で同房の囚人を作る（LLM を待つのはこのスレッド）。

        待機表示が出る前に「はい」をもう一度押すと、ここへ重ねて来る。始めている間の2回目からは何もしない
        （通すと囚人が押した数だけでき、服役の画面も重ねて出る）。刑期は1回目が始める。

        待つ間に別のセーブが開かれたら、刑を始めない（続けると、開いた先の主人公が服役し、年が進んで保存される）。
        前のセーブは判決の画面のまま残っているので、開き直せば刑を始められる。
        """
        app = getattr(self, "app", None) or ui.find_app()
        changed = state.other_save(app)
        with worlds.lock:
            if making["on"]:
                write("cellmate: the sentence is already starting; ignored another start")
                return None
            making["on"] = True
        try:
            made = arrive(app, changed)
            if changed():
                write("cellmate: the sentence is not started ({})".format(changed()))
                return None
            result = orig(self, *args, **kwargs)
        finally:
            making["on"] = False
        if getattr(app, "text_input_disabled", None) is True:
            # ゲームが塞いだ自由入力を、待機表示の後始末（次のフレームで送信ボタンを開ける）が開けないように
            screen.set_send_button(app, False)
        if made is not None:
            screen.say(app, t(ARRIVE_TEXT, name=made[1]["name"], crime=made[1]["crime"]))
        return result

    # ---------------------------------------------------- 年ごとに親しくなる
    @ctx.wrap("__main__:ImprisonmentPhaseManager.execute", required=False, safe=True)
    def prison_year(orig, self, *args, **kwargs):
        """1年ぶん親しくなる。ゲームは年を進める中で保存するので、その前に上げる（後だと読み直しで戻る）。"""
        line = None
        try:
            app = getattr(self, "app", None) or ui.find_app()
            found = jailed(app) if app is not None else None
            if found is not None:
                npc_id, mate = found
                before = npcs.affinity_of(app, npc_id)
                after = raised_affinity(before, cfg.CELLMATE_AFFINITY_PER_YEAR)
                npcs.set_affinity(app, npc_id, after)
                set_mate(app, npc_id, years=int(mate.get("years") or 0) + 1)
                write("cellmate: a year with {} ({}); affinity {} -> {}".format(
                    npc_id, mate.get("name"), before, after))
                line = t(YEAR_TEXT, name=mate.get("name"), before=before if before is not None else 0, after=after)
        except Exception:
            ctx.log_exc("crime incentive: the cellmate's year failed")
        result = orig(self, *args, **kwargs)
        if line is not None:
            screen.say(app, line)
        return result

    # ---------------------------------------------------- 牢の中で話す
    def talking_in_cell(app):
        """牢の中の同房の囚人と会話している最中か。"""
        found = jailed(app)
        return found is not None and str(getattr(app, "in_conversation", "")) == found[0]

    def jail_screen(app):
        """脱獄の画面（「脱獄を試みる」の一覧。窓口の MOD だけの画面）が出ているか（`prison` が置く口）。"""
        is_open = getattr(env, "jail_screen_open", None)
        return bool(is_open(app)) if callable(is_open) else False

    def confined(app):
        """ローダの窓口 `confinement` に置く。

        牢の中の会話の間は、他の MOD も場を動かす選択肢を足さない（`301_`）。
        脱獄の一覧の間も牢の中だと知らせる。一覧はゲームの服役のボタンを持たないので、
        知らせないと選択肢から服役中と読む追手（`hunter`）が牢の外と取り違える。
        服役の始まりから牢を出るまで（処刑場からの脱出の最中も）も牢の中だと知らせる（`custody`）。
        借りている家の家賃を引き続ける MOD（`330_`）が、ここで契約を打ち切る。
        """
        if talking_in_cell(app):
            return CONFINED_TEXT
        if jail_screen(app):
            return JAIL_SCREEN_TEXT
        in_custody = getattr(env, "in_custody", None)
        return CUSTODY_TEXT if callable(in_custody) and in_custody(app) else None

    confinement.declare(env.owner, ctx, confined)

    def on_refresh(app, buttons):
        """牢の中の会話からはゲームの「雇いたい」を外す（ゲームの一覧の間引き）。"""
        if talking_in_cell(app):
            hire = (HIRE_TEXT, i18n.game(HIRE_TEXT))
            kept = [entry for entry in buttons
                    if not (isinstance(entry, dict) and entry.get("text") in hire)]
            if len(kept) != len(buttons):
                buttons[:] = kept
                write("cellmate: removed {!r} from the conversation in the cell".format(HIRE_TEXT))

    def offer(app, view):
        """服役の毎年の画面に「〈名前〉と話す」を足す。"""
        if talking_in_cell(app) or not cfg.CELLMATE_ENABLED \
                or not any(ui.spec_cls_name(entry) == jailbreak.SERVE_SPEC for entry in view.buttons):
            return None
        found = jailed(app)
        if found is None:
            return None
        _npc_id, mate = found
        return [choices.Choice(t(TALK_LABEL, name=mate.get("name")), on_press=press)]

    def labels(app):
        """前の版が焼いた「〈名前〉と話す」（名前は同房の囚人の控えから）。"""
        found = jailed(app) if app is not None else None
        return (TALK_LABEL.format(name=found[1].get("name")),) if found is not None else ()

    typing = {}     # 会話を始める前の、自由入力の塞がり方（`open_input`）

    def open_input(app):
        """自由入力を開ける。

        ゲームは選ぶだけの画面（服役の画面・闘技場の申し込み）で自由入力を塞ぐ（GAME.md §2.3）。
        会話の開始では開けないので、そのままだと囚人に文を送れない。会話が終わったら `conversation_end` で元に戻す。
        """
        button = getattr(ui.find_hud(app), "text_send_button", None)
        typing.update(blocked=getattr(app, "text_input_disabled", None) is True,
                      button=getattr(button, "disabled", None) is True)
        if typing["blocked"]:
            app.text_input_disabled = False
        if typing["button"]:
            screen.set_send_button(app, True)
        write("cellmate: opened the text input (was {})".format(typing))

    def conversation_end(info):
        """囚人との会話が終わったら、自由入力を会話の前の塞がり方に戻す。"""
        app = info["app"]
        found = jailed(app)
        if not typing or found is None or str(info.get("npc_id")) != found[0]:
            return
        if typing.pop("blocked", False):
            app.text_input_disabled = True
        if typing.pop("button", False):
            screen.set_send_button(app, False)

    def press(app):
        found = jailed(app)
        cls = ui.cls_of(CONVERSATION_SPEC)
        if found is None or cls is None:
            write("WARN cellmate: nobody to talk to ({})".format(found))
            choices.repaint(app)
            return None
        npc_id, mate = found
        write("cellmate: talk with {} ({})".format(npc_id, mate.get("name")))
        try:
            phase = cls(app, npc_id)
        except Exception:
            ctx.log_exc("crime incentive: cannot build the conversation with the cellmate")
            choices.repaint(app)
            return None
        open_input(app)
        screen.start_phase(app, phase, mate.get("name") or "")
        return None

    @ctx.wrap("__main__:InstantaleApp.toggle_to_action_in_conversation", required=False, safe=True)
    def action_menu(orig, self, *args, **kwargs):
        """牢の中の会話では「行動」（襲う・盗む・仲間に誘う など）を開かせない。"""
        if talking_in_cell(self):
            write("cellmate: blocked the action menu in the cell")
            screen.say(self, t(NO_ACTION_TEXT))
            return None
        return orig(self, *args, **kwargs)

    # ---------------------------------------------------- 会話の文脈
    def notes(info):
        app = info.get("app") or ui.find_app()
        npc_id = str(info.get("npc_id") or "")
        if app is None or not npc_id:
            return None
        with worlds.lock:
            _key, found = mates(app)
            mate = dict(found.get(npc_id) or {})
        if not mate or not same_person(app, npc_id, mate):
            return None
        # 文脈はゲームのプロンプトの言語の文（lang/ の表。表に無い言語は英語）。
        # 言語はローダが渡すリクエストの言語（送り口のモジュールの言語）。無ければ今のプロンプトの言語
        lang = info.get("lang") or llm.prompt_language()
        town = ui.area_name(app, str(mate.get("area")), fallback=t(TOWN_FALLBACK, _lang=lang), limit=None)
        player = ui.player_name(app, t(NOTE_PLAYER_FALLBACK, _lang=lang))
        template = NOTE_JAILED if mate.get("status") in ("jailed", "breaking") else NOTE_FREE
        return t(template, _lang=lang).format(
            town=town, player=player,
            crime=crime_for_note(mate.get("crime"), lang) or t(NOTE_CRIME_FALLBACK, _lang=lang),
            years=int(mate.get("years") or 0))

    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, hireable=True, write=write)    # ロードと注入し直しで控えから戻す
    modnpc.register(env.owner + ":cellmate", modnpc.ANY, notes=notes,
                    on={"conversation_end": conversation_end}, write=write)

    # ---------------------------------------------------- 決行・出所
    def enroll(app, npc_id, mate):
        area = ui.world_areas(app).get(str(mate.get("area")))
        if area is None:
            write("WARN cellmate: area {} not found to enroll {}".format(mate.get("area"), npc_id))
            return
        if modnpc.is_mod_npc(npc_id):
            rosters = modnpc.enroll(app, npc_id, mate.get("area"))
        else:
            rosters = npcs.enroll(app, area, str(mate.get("area")), npc_id)
        write("cellmate: enrolled {} at the guild of area {} ({})".format(npc_id, mate.get("area"), rosters))

    def place_at_guild(app, npc_id, mate):
        """ギルドへ戻す（ゲーム自身の `move_npc_to_facility`。セーブ側の居場所も合わせる。`326_` と同じ）。"""
        area_id = str(mate.get("area"))
        if modnpc.is_mod_npc(npc_id):
            modnpc.settle(app, npc_id, area_id, mate.get("guild"), write=write)
            return
        area = ui.world_areas(app).get(area_id)
        target, node = ui.find_facility(area, str(mate.get("guild")))
        mover = getattr(app, "move_npc_to_facility", None)
        character = ui.character_of(app, npc_id)
        if target is None or not callable(mover) or character is None:
            write("WARN cellmate: cannot place {} at the guild".format(npc_id))
            return
        mover(npc_id, character, target, node)
        npcs.set_location(app, npc_id, area_id, mate.get("guild"))

    def on_break(app):
        """決行。好感度が足りていれば仲間に加えて加勢させる。"""
        found = jailed(app)
        if found is None:
            return
        npc_id, mate = found
        affinity = npcs.affinity_of(app, npc_id)
        if affinity is None or affinity < cfg.CELLMATE_ASSIST_AFFINITY:
            write("cellmate: {} stays in the cell (affinity {} < {})".format(
                npc_id, affinity, cfg.CELLMATE_ASSIST_AFFINITY))
            return
        enroll(app, npc_id, mate)       # 仲間は冒険者の一覧に載っていることが前提（GAME.md §2.23）
        app.add_party_member(npc_id)
        screen.paint_party(app)
        set_mate(app, npc_id, status="breaking")
        write("cellmate: {} joins the break out (affinity {})".format(npc_id, affinity))
        screen.say(app, t(ASSIST_TEXT, name=mate.get("name")))

    def unenroll(app, npc_id, mate):
        """冒険者の一覧（`adventurer_npcs`）から外す。`enroll` の逆（実行時の Area と素データの両方）。"""
        area_id = str(mate.get("area"))
        lists = [frames.attr(ui.world_areas(app).get(area_id), "adventurer_npcs", None)]
        for root in (getattr(app, "world_dict", None), getattr(app, "save_data_dict", None)):
            if not isinstance(root, dict):
                continue
            for holder in (root, root.get("world_data")):
                areas = holder.get("areas") if isinstance(holder, dict) else None
                entry = areas.get(area_id) if isinstance(areas, dict) else None
                lists.append(entry.get("adventurer_npcs") if isinstance(entry, dict) else None)
        for roster in lists:
            while isinstance(roster, list) and str(npc_id) in roster:
                roster.remove(str(npc_id))

    def on_abort(app):
        """決行が始まらなかった（戦闘を起こせなかった・ロードで戦闘の続きに戻らなかった）。

        主人公は牢の中のまま。加勢に入った囚人を仲間から外し、一覧から外してギルドに置き、牢の中に戻す
        （仲間に入れたまま "breaking" で残すと、年ごとに親しくならず、話す選択肢も出ず、次の決行にも加勢しない）。
        """
        found = jailed(app, ("breaking",))
        if found is None:
            return
        npc_id, mate = found
        if npc_id in [str(member) for member in ui.party_member_ids(app)]:
            remove = getattr(app, "remove_party_member", None)
            if callable(remove):
                remove(npc_id)
                screen.paint_party(app)
            else:
                write("WARN cellmate: the game's party removal is not available")
        unenroll(app, npc_id, mate)
        place_at_guild(app, npc_id, mate)
        set_mate(app, npc_id, status="jailed")
        write("cellmate: the break out did not start; {} is back in the cell".format(npc_id))

    def on_exit(app, how=""):
        """主人公が牢を出た。加勢した囚人は仲間のまま、牢に残った囚人はギルドの冒険者になる。"""
        found = jailed(app, ("jailed", "breaking"))
        if found is None:
            return
        npc_id, mate = found
        town = ui.area_name(app, str(mate.get("area")), fallback=t(TOWN_FALLBACK), limit=None)
        in_party = npc_id in [str(member) for member in ui.party_member_ids(app)]
        if is_dead(app, npc_id):
            # 決行の戦闘で倒れた（主人公は勝つか逃げて外へ出た）。ゲームが退場させている。
            set_mate(app, npc_id, status="dead")
            write("cellmate: player left the prison ({}); {} fell in the break out".format(how, npc_id))
            screen.when_idle(app, lambda: screen.say(app, t(ASSIST_DEAD_TEXT, name=mate.get("name"))),
                             proceed_on_timeout=True, tag="cellmate exit")
            return
        if mate.get("status") == "breaking" and in_party:
            set_mate(app, npc_id, status="party")
            line = t(ASSIST_FREE_TEXT, name=mate.get("name"))
        else:
            if mate.get("status") == "breaking":
                place_at_guild(app, npc_id, mate)     # 戦闘で倒れて仲間から外れた（どこにも居なくなるのを防ぐ）
            else:
                enroll(app, npc_id, mate)
            set_mate(app, npc_id, status="free")
            line = t(RELEASE_TEXT, name=mate.get("name"), town=town)
        write("cellmate: player left the prison ({}); {} is now {}".format(
            how, npc_id, "in the party" if mate.get("status") == "breaking" and in_party else "at the guild"))
        screen.when_idle(app, lambda: screen.say(app, line), proceed_on_timeout=True, tag="cellmate exit")

    env.on_refresh(on_refresh)
    env.on_offer(offer)
    env.on_labels(labels)
    env.on_prison("break", on_break)
    env.on_prison("abort", on_abort)
    env.on_prison("exit", on_exit)
