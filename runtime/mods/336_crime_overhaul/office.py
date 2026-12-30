# -*- coding: utf-8 -*-
"""裏の仕事。裏の事務所で違法な依頼を受ける。仕様は DOC.md「裏の仕事」、種類の表は `underworld`。

- 裏の事務所の公式の「裏の依頼掲示板」（未実装の枠）を入口にする。押すとギルドの掲示板と同じ形の一覧
  （片付けていない裏の仕事 / 少なければ「裏の仕事を探す」 / 「やめる」）が出る。種類（密輸・盗掘・破壊工作・脱獄の手引き・強盗・暗殺）は
  片付けた裏の仕事の件数（その主人公の合計）で解禁され、ゲーム自身の依頼の生成に種類ごとの指示を差し込んで作る
- 報酬は種類ごとの倍率（5〜10倍）、片付けると依頼の街の手配度が下がる。受ける前に「証拠隠滅を頼む」を入れておくと、
  報酬の一部を回して手配度を下げない。入れ切りは仕事ごとの控え（`coverup`）に持ち、新しい仕事は最後に選んだほうで始まる。
  手配されない代わりに、確率（`outlaw_rules.rumor_chance`）でローダの窓口 `rumors` へ噂を流す
  （聞く MOD が見られ方を下げる。`339_` と `317_`）。
  出す場所は、掲示板の画面（窓口 `board` の `options`）と、ゲームの受注の選択肢。ギルドの掲示板からは隠し、
  掲示板に出さない依頼としてローダの窓口 `board` に置く（他の MOD が掲示板の依頼として拾わないように）
- 作ったときに決めた日数（ローダの `durations.quest_deadline_days`）で取り下げる（受注期限）。見回りは日数が進んだ後と、事務所の一覧を組むとき
- 公式の「裏の依頼掲示板」（`NotImplementedManager`）と同じ役割なので、公式が未実装のあいだだけ枠を乗っ取る
  （方針の例外。はじめは別のボタンだったが、選択肢が増えたので枠を使う形にした）。
  ローダの窓口 `choices` の `replace` で同じ場所に差し替えるだけで、ゲームのボタン（spec は公式のまま）は書き換えない。
  公式が実装したら触らない
- 一覧は窓口の MOD だけの画面（`BOARD_SCREEN`）。下の事務所の選択肢は窓口が残すので、一覧で保存して読み直しても
  一覧に戻り、「やめる」で事務所の選択肢に戻る。依頼のボタンはゲームの `QuestChoiceManager` の写しで、押下はゲームへ流す
"""

from instantale_modloader import (board, choices, durations, i18n, quest_clients, quest_ends, quest_generation,
                                  rumors, state, ui)

from . import common, outlaw_rules, theft, underworld

t = i18n.translator(__file__)

#: 裏の事務所（GAME.md §2.7 の `facility_type`）。
OFFICE_FACILITY_TYPE = "underworld_office"
#: 公式が「※未実装」として並べる枠のマネージャ。
NOT_IMPLEMENTED_SPEC = "NotImplementedManager"
#: 裏の事務所の公式の枠（実機。2026-10-04 の時点で `NotImplementedManager`）。
#: 裏の仕事はこれと同じ役割なので、**公式が未実装のあいだだけ**この枠を乗っ取って入口にする
#: （方針の例外。2026-10-05 に、選択肢が増えてきたので別のボタンをやめて枠を使う形にした）。
#: 乗っ取りは印を付けるだけで、spec は公式の `NotImplementedManager` のまま（印が消えれば素のゲームのボタンに戻る）。
#: 公式が実装したら（spec が未実装でなくなったら）触らない ＝ 二重にならない。
#: ゲームのボタンと同じ字。画面にはゲームの訳の表で引いた字を出し、探すときは原文と訳の両方を受ける（`i18n.game`）。
OFFICIAL_BOARD_LABEL = "裏の依頼掲示板"
#: 一覧の中の、裏の仕事を作るボタン（素の掲示板の「クエストを探す」に当たる）。
SEARCH_LABEL = i18n.mark("裏の仕事を探す")
#: 一覧を閉じるボタン。素の掲示板と同じ文言（2026-08-26 の `206_` の記録）。ゲームの訳の表で引く（`i18n.game`）。
BACK_LABEL = "やめる"
#: 一覧（窓口の MOD だけの画面）の名前。
BOARD_SCREEN = "underworld board"
#: 版1の途中まで足していたボタン（「裏の仕事：〈題名〉」と、枠に題名を付けた形）。セーブに焼かれた残骸を消すためだけに残す。
JOB_LABEL_HEAD = "裏の仕事："
#: `QuestChoiceManager(app, quest_type, quest_id)` の `quest_type`。`world.quests` に通るのはこれだけ（GAME.md §2.9）。
QUEST_TYPE = "settlement_quest"
QUEST_CHOICE_SPEC = "QuestChoiceManager"
#: 受注の選択肢の「受ける」。`args` は `QuestChoiceManager` と同じ `(quest_type, quest_id)`。
QUEST_START_SPEC = "QuestStartManager"
#: 期限の控え（`limit`）が無い、前の版の仕事の受注期限（日）。依頼の概要にもこの日数が書いてある。
OLD_DEADLINE_DAYS = 30
LOOKING_TEXT = i18n.mark("{broker}が帳面をめくり、回せる仕事を探している……")
JOB_FOUND_TEXT = i18n.mark("「{name}の仕事だ。報酬は表の相場の{mult}倍。下手を打てば{town}には居られなくなる」{broker}が声を潜めた。")
NO_JOB_TEXT = i18n.mark("「今は回せる仕事が無い」")
JOB_DONE_TEXT = i18n.mark("{town}の官憲が、{name}の下手人を追い始めた。（手配度 {before} → {after}）")
#: 掲示板の画面（窓口 `board`）へ渡す、片付けたときに下がる手配度の行。
LOSS_LABEL = i18n.mark("手配度")
#: 掲示板の画面へ渡す、組織に納める分の行（組織の者を連れているとき。`outlaws`）。
TITHE_LABEL = i18n.mark("組織への上納")
TITHE_TEXT = i18n.mark("報酬のうち{fee}ゴールドが、{name}の組織へ渡った。")
#: 得意な仕事だったので手配されなかったとき（玄人を連れているとき。`outlaws`）。
SPARED_TEXT = i18n.mark("{name}の手際で、{town}の官憲は何も掴めなかった。")
#: 証拠隠滅の入れ切り（掲示板の画面のチェック欄と、ゲームの受注の選択肢）。
COVERUP_LABEL = i18n.mark("証拠隠滅を頼む")
COVERUP_NOTE = i18n.mark("片付けても手配されない")
COVERUP_RUMOR_NOTE = i18n.mark("手配されないが、{pct}%で噂になる")
COVERUP_ON_LABEL = i18n.mark("証拠隠滅：頼む（-{fee}ゴールド・手配されない）")
COVERUP_ON_RUMOR_LABEL = i18n.mark("証拠隠滅：頼む（-{fee}ゴールド・手配されないが{pct}%で噂になる）")
COVERUP_OFF_LABEL = i18n.mark("証拠隠滅：頼まない（手配度 -{loss}）")
COVERUP_DONE_TEXT = i18n.mark("証拠隠滅の費用に{fee}ゴールドを払った。{town}の官憲は何も掴めなかった。")
COVERUP_QUIET_TEXT = i18n.mark("証拠隠滅の費用に{fee}ゴールドを払った。{town}の官憲は何も掴めず、噂にもならなかった。")
COVERUP_RUMOR_TEXT = i18n.mark("証拠隠滅の費用に{fee}ゴールドを払った。{town}の官憲は何も掴めなかったが、街には噂が流れた。")
#: 噂で下がるものの行の値に、噂になる確率を添える（必ず噂になるなら添えない）。
RUMOR_VALUE = i18n.mark("{value}（{pct}%）")
#: 片付けた件数で種類が増えたとき。事務所の主からの一言。
UNLOCKED_TEXT = i18n.mark("{broker}から言伝が届いた。「いい腕だ。次からは{names}の仕事も回してやる」")
NAME_JOINT = i18n.mark("・", _ctx="種類の並び")
#: 名前が引けないときの呼び名（画面に出す文にだけ入れる。生成のプロンプトに入る街の名前は原文のまま）。
UNTITLED_JOB = i18n.mark("名も無い仕事")
TOWN_FALLBACK = i18n.mark("この街")
BROKER_FALLBACK = i18n.mark("事務所の主")
#: 控えの種類が表に無いときの呼び名。
UNKNOWN_KIND = i18n.mark("裏の仕事")
#: セーブから復元された印の無い残骸を見分けるラベル（窓口の `labels`。前方一致）。
#: 店で盗むの外した「盗みを働く」も施設の選択肢に焼かれていたので、ここで一緒に消す。
OUR_LABELS = (theft.THEFT_LABEL, SEARCH_LABEL, JOB_LABEL_HEAD)


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg
    current_facility, back_to_shop = env.current_facility, env.back_to_shop

    # -------------------------------------------------- 裏の仕事
    # 裏の事務所の「裏の依頼掲示板」の一覧に「裏の仕事を探す」を出す。押すとゲーム自身の依頼の生成（`generate_random_quest`）を
    # 呼び、その内側の `random_quest_generator` の頼み文へ種類ごとの指示を差し込む（`307_` と同じ形）。
    # 依頼の id と作った日は控え（`state\` の `underworld`）に持ち、依頼の辞書には鍵を足さない（GAME.md §2.9）。
    # ギルドの掲示板からは隠し、帰還のときに報酬へ倍率を掛け、依頼の街の手配度を下げる。
    #: 公式の枠が実装されたことを1度だけ記録するための印。`board` は最後に記録した一覧の並び。
    office_notes = {}

    def jobs_of(app):
        """`(周回の鍵, {依頼の id: 控え})`。控えは書き換えたら `worlds.save` すること。"""
        playthrough = worlds.playthrough(app)
        bucket = worlds.load(playthrough)
        jobs = bucket.get("underworld")
        if not isinstance(jobs, dict):
            jobs = bucket["underworld"] = {}
        return playthrough, jobs

    def job_open(app, quest_id):
        """まだ片付いていない依頼か（生きた一覧に在り、`status` が `incomplete`）。"""
        return ui.quest_status(ui.quest_of(app, str(quest_id))) == ui.QUEST_INCOMPLETE

    def limit_of(job):
        """仕事の受注期限（作ってからの日数）。"""
        limit = job.get("limit")
        return limit if isinstance(limit, int) and not isinstance(limit, bool) else OLD_DEADLINE_DAYS

    def withdraw_stale(app):
        """受注期限の過ぎた裏の仕事を取り下げる（`ui.remove_quest` で世界から片付ける）。

        受けている最中の仕事は帰還を待つ（次の見回りで取り下げる）。版3までの控えには作った日が無いので、初めて見た日を作った日とする。
        """
        day = ui.game_day(app)
        if day is None:
            return
        with worlds.lock:
            playthrough, jobs = jobs_of(app)
            changed = False
            for quest_id, job in list(jobs.items()):
                if not isinstance(job, dict):
                    continue
                made = job.get("day")
                if isinstance(made, bool) or not isinstance(made, int):
                    job["day"] = day
                    changed = True
                    continue
                if day - made < limit_of(job) or not job_open(app, quest_id) \
                        or ui.current_quest_id(app) == str(quest_id):
                    continue
                gone = ui.remove_quest(app, quest_id)
                if not gone:
                    continue
                jobs.pop(quest_id, None)
                changed = True
                write("underworld: withdrew job {} made on day {} (day {}; removed from {})".format(
                    quest_id, made, day, gone))
            if changed:
                worlds.save(playthrough)

    def open_jobs_here(app, area_id, sweep=True):
        """この街の、まだ片付いていない裏の仕事の id（古い順）。片付いた控えはここで捨てる。

        `sweep` なら先に期限の過ぎた仕事を取り下げる。ゲームが依頼を数えた後（`active_quest_count`）では取り下げない
        （数えた後に消すと、引く数が合わなくなる）。
        """
        with worlds.lock:
            if sweep:
                withdraw_stale(app)
            playthrough, jobs = jobs_of(app)
            gone = [qid for qid in jobs if not job_open(app, qid)]
            for qid in gone:
                jobs.pop(qid, None)
            if gone:
                worlds.save(playthrough)
            return sorted((qid for qid, job in jobs.items() if job.get("area") == area_id),
                          key=ui.id_sort_key)

    def office_of(app):
        """いま居る裏の事務所の `(施設, 主の名前)`。事務所でなければ None。"""
        facility = current_facility(app)
        if ui.facility_type_of(facility) != OFFICE_FACILITY_TYPE:
            return None
        broker = getattr(ui.facility_owner(app, facility)[1], "name", None)
        return facility, broker if isinstance(broker, str) and broker else None

    def banned(app):
        """裁判の司法取引で裏の事務所を売り、まだ締め出されている間か（`court`）。"""
        day = ui.game_day(app)
        with worlds.lock:
            until = worlds.load(worlds.playthrough(app)).get("underworld_ban")
        if day is None or not isinstance(until, int):
            return False
        if day < until:
            if office_notes.get("banned") != until:
                office_notes["banned"] = until
                write("underworld: shut out until day {} (sold the office out in court)".format(until))
            return True
        playthrough = worlds.playthrough(app)
        with worlds.lock:
            worlds.load(playthrough).pop("underworld_ban", None)   # 明けたら控えを残さない
            worlds.save(playthrough)
        return False

    def board_slot(app, buttons):
        """裏の事務所の公式の「裏の依頼掲示板」（未実装の枠）を乗っ取るなら、そのゲームのボタン。

        受けられる仕事が無い・締め出し中・公式が実装済みなら None（素のゲームのボタンのまま）。
        """
        if not cfg.UNDERWORLD_ENABLED or office_of(app) is None:
            return None
        heads = (OFFICIAL_BOARD_LABEL, i18n.game(OFFICIAL_BOARD_LABEL))
        found = next((entry for entry in buttons if isinstance(entry, dict)
                      and str(entry.get("text") or "").startswith(heads)), None)
        if found is None:
            if not office_notes.get("no_board"):
                office_notes["no_board"] = True
                write("underworld: no official {!r} among the choices; no way in".format(OFFICIAL_BOARD_LABEL))
            return None
        official = ui.spec_cls_name(found)
        if official != NOT_IMPLEMENTED_SPEC:
            # 公式の裏の依頼掲示板が実装された。こちらは手を引く。
            if not office_notes.get("official"):
                office_notes["official"] = True
                write("underworld: the official {!r} is implemented ({}); leaving it alone".format(
                    OFFICIAL_BOARD_LABEL, official))
            return None
        if banned(app):
            return None             # 裁判で裏の事務所を売った。しばらく仕事は回ってこない
        area_id = ui.area_id_of(ui.current_area(app))
        if not open_jobs_here(app, area_id) and not unlocked_kinds(app):
            return None             # 受けられる仕事も、作れる仕事も無い
        return found

    def done_count(app):
        """この主人公が片付けた裏の仕事の件数。

        控えの数（`underworld_done`）と、セーブに残っている片付いた裏の仕事の数の多いほう。
        版4までは件数を控えていなかったので、その頃に片付けた分はセーブから数える。
        """
        with worlds.lock:
            bucket = worlds.load(worlds.playthrough(app))
            stored = bucket.get("underworld_done")
            past = common.past_of(app, bucket)
            known = set(past) | {str(quest_id) for quest_id in (bucket.get("underworld") or {})}
        # 処刑場からの脱出も同じ控えに居る。名前（手引き役）が入っているのはそちらだけ（`rescue`）
        kept = sum(1 for record in past.values() if not record.get("name"))
        return max(stored if isinstance(stored, int) else 0, kept + len(older_jobs(app, known)))

    def unlocked_kinds(app):
        return underworld.unlocked(done_count(app), cfg.UNDERWORLD_UNLOCK_PCT)

    # ---- 証拠隠滅
    def loss_of(job):
        return max(0, int(job.get("loss") or 0))

    def with_party(app, job):
        """控え `job` に、いま連れている裏稼業の冒険者（`outlaws`）の効果を載せた写し。

        `loss` は得意な仲間が居れば減らした値、`base_loss` は元の値、`spared_by` はその仲間の名前、
        `tithe` は組織に納める割合（%）、`tithe_to` は納める相手の名前、
        `rumor_pct` は証拠隠滅を頼んでも噂になる確率（%）。控えには書かない。
        """
        along = outlaw_rules.along(env, app)
        base = loss_of(job)
        loss, skilled = outlaw_rules.job_loss(base, job.get("kind"), along, cfg)
        tithe, member = outlaw_rules.tithe_of(along, cfg)
        return dict(job, loss=loss, base_loss=base, spared_by=(skilled or {}).get("name"),
                    tithe=tithe, tithe_to=(member or {}).get("name"), rumor_pct=outlaw_rules.rumor_chance(along, cfg))

    def covered(job):
        """この仕事に証拠隠滅を頼んであるか。"""
        return bool(cfg.UNDERWORLD_COVERUP_ENABLED and loss_of(job) and job.get("coverup"))

    def coverup_pct(job):
        return underworld.coverup_pct(loss_of(job), cfg.UNDERWORLD_COVERUP_PCT)

    def rumor_args(job):
        """証拠隠滅を頼んで片付けたときに流れる噂（ローダの窓口 `rumors` に渡す土地・重さ・行いの名前・持ち主）。"""
        kind = underworld.KIND_BY_KEY.get(job.get("kind")) or {"name": UNKNOWN_KIND}
        return str(job.get("area") or ""), loss_of(job), underworld.prompt_name(kind), env.owner

    def rumor_rows(app, job):
        """噂になったら下がるものの行（確率つき）。噂にならない（確率 0）・誰も聞かないなら None。`job` は `with_party` の写し。"""
        pct = job["rumor_pct"]
        rows = rumors.preview(app, *rumor_args(job)) if pct else None
        if rows is None or pct >= 100:
            return rows
        return [(label, t(RUMOR_VALUE, value=value, pct=pct), tone) for label, value, tone in rows]

    def turn_coverup(app, quest_id):
        """証拠隠滅を頼む・頼まないを替える。次に作る仕事もこの選び方で始める。"""
        with worlds.lock:
            playthrough, jobs = jobs_of(app)
            job = jobs.get(str(quest_id))
            if not isinstance(job, dict):
                return
            job["coverup"] = worlds.load(playthrough)["underworld_coverup"] = not job.get("coverup")
            worlds.save(playthrough)
            write("underworld: job {} cover-up {}".format(quest_id, "on" if job["coverup"] else "off"))

    def start_choices(app, view):
        """ゲームの受注の選択肢（受ける / やめとく）に、証拠隠滅の入れ切りを足す。

        掲示板の画面（窓口 `board` の `options`）と同じ控えを替えるので、どちらから受けても出ているとおりになる。
        """
        start = view.find(QUEST_START_SPEC)
        args = (ui.spec_args(start) or []) if start is not None else []
        if not cfg.UNDERWORLD_ENABLED or not cfg.UNDERWORLD_COVERUP_ENABLED or len(args) < 2 or str(args[0]) != QUEST_TYPE:
            return None
        quest_id = str(args[1])
        with worlds.lock:
            job = dict(jobs_of(app)[1].get(quest_id) or {})
        job = with_party(app, job) if job else job
        if not job or not loss_of(job):
            return None
        base = env.quest_reward(ui.quest_value(ui.quest_of(app, quest_id), "difficulty"))
        fee = board.fee(int(round((base or 0) * float(job.get("mult") or 1.0))), coverup_pct(job))
        if covered(job):
            talked = rumor_rows(app, job) is not None
            text = t(COVERUP_ON_RUMOR_LABEL if talked else COVERUP_ON_LABEL, fee=ui.money(fee), pct=job["rumor_pct"])
        else:
            text = t(COVERUP_OFF_LABEL, loss=loss_of(job))

        def press(app):
            turn_coverup(app, quest_id)
            choices.repaint(app)
            return None
        return [choices.Choice(ui.rewrite_coins(text), on_press=press, place=choices.after(QUEST_START_SPEC))]

    def board_choices(app):
        """裏の依頼掲示板の一覧。素の掲示板（`DisplayQuestChoice`）と同じ並び:
        片付けていない裏の仕事（ゲームの `QuestChoiceManager` の写し。押下はゲームへ流す）/
        少なければ「裏の仕事を探す」/ 「やめる」。
        """
        area_id = ui.area_id_of(ui.current_area(app))
        out = []
        pending = open_jobs_here(app, area_id)
        for quest_id in pending:
            title = ui.quest_value(ui.quest_of(app, quest_id), "quest_title", "") or t(UNTITLED_JOB)
            spec = screen.make_spec(QUEST_CHOICE_SPEC, (QUEST_TYPE, str(quest_id)))
            if spec is not None:
                out.append(choices.Choice(title, base={"text": title, "spec": spec}))
        if len(pending) < cfg.UNDERWORLD_SEARCH_BELOW and unlocked_kinds(app):
            out.append(choices.Choice(t(SEARCH_LABEL), on_press=press_search))
        out.append(choices.Choice(i18n.game(BACK_LABEL), on_press=close_board))
        texts = [choice.text for choice in out]
        if office_notes.get("board") != texts:
            office_notes["board"] = texts
            write("underworld: board {}".format(texts))
        return out

    def board_screen(app, view, _data):
        """一覧（窓口の MOD だけの画面）。事務所を離れていたら閉じる（None）。"""
        if office_of(app) is None or not common.is_facility_screen(view.buttons):
            return None
        return board_choices(app)

    def show_board(app):
        """一覧を開く（窓口が次のフレームで組み直して塗る）。開いているなら組み直すだけ。"""
        env.open_screen(app, BOARD_SCREEN, {})

    def listing(app):
        """いま裏の依頼掲示板の一覧を出しているか。掲示板を画面で見せる MOD のために、ローダの窓口 `board` に置く。"""
        row = choices.opened(app)
        if row is None or row.get("owner") != env.choices_owner or row.get("name") != BOARD_SCREEN \
                or office_of(app) is None:
            return None
        return {"title": i18n.game(OFFICIAL_BOARD_LABEL), "search": t(SEARCH_LABEL)}

    def quest_note(app, quest_id):
        """裏の仕事の種類・報酬の倍率・取り下げまでの日数・下がる手配度か噂で下がるもの。ローダの窓口 `board` に置く。"""
        with worlds.lock:
            job = dict(jobs_of(app)[1].get(str(quest_id)) or {})
        if not job:
            return None
        job = with_party(app, job)
        kind = underworld.KIND_BY_KEY.get(job.get("kind")) or {"name": UNKNOWN_KIND}
        day, made = ui.game_day(app), job.get("day")
        loss, coverup = loss_of(job), covered(job)
        rows = []
        if job["base_loss"]:
            safe = coverup or not loss
            rows.append((t(LOSS_LABEL), "±0" if safe else "-{}".format(loss), "gain" if safe else "loss"))
        if job["tithe"]:
            rows.append((t(TITHE_LABEL), "-{}%".format(job["tithe"]), "loss"))
        talked = rumor_rows(app, job) if loss and cfg.UNDERWORLD_COVERUP_ENABLED else None
        options = [{"text": t(COVERUP_LABEL),
                    "note": t(COVERUP_NOTE if talked is None else COVERUP_RUMOR_NOTE, pct=job["rumor_pct"]),
                    "pct": coverup_pct(job), "on": coverup,
                    "press": lambda app: turn_coverup(app, quest_id)}] if loss and cfg.UNDERWORLD_COVERUP_ENABLED else []
        return {"options": options, "kind": t(kind["name"]), "mult": float(job.get("mult") or 1.0),
                "days": max(0, made + limit_of(job) - day) if isinstance(made, int) and day is not None else None,
                "summary": underworld.without_note(ui.quest_value(ui.quest_of(app, str(quest_id)),
                                                                  "request_summary", "")),
                "rows": rows + (list(talked or ()) if coverup else [])}

    def close_board(app):
        write("underworld: closed the board")
        env.close_screen(app)
        return None

    def hide_from_board(app, buttons):
        """ギルドの掲示板（`QuestChoiceManager` の並び）から裏の仕事を外す。"""
        rows = [(index, str((ui.spec_args(entry) or [None, None])[1]))
                for index, entry in enumerate(buttons)
                if ui.spec_cls_name(entry) == QUEST_CHOICE_SPEC
                and len(ui.spec_args(entry) or []) >= 2]
        if not rows:
            return
        with worlds.lock:
            _playthrough, jobs = jobs_of(app)
            ours = set(jobs)
        removed = [qid for index, qid in reversed(rows) if qid in ours]
        for index, qid in reversed(rows):
            if qid in ours:
                del buttons[index]
        if removed:
            write("underworld: hid job(s) {} from the quest board".format(removed))

    def search_job(app):
        """裏の仕事を1つ作って受注画面を出す。**別スレッドに投げずここで最後までやる**（`307_`）。"""
        found = office_of(app)
        if found is None:
            write("underworld: not at the office any more")
            back_to_shop(app, "not at the office")
            return
        _facility, broker = found
        kinds = unlocked_kinds(app)
        if not kinds:
            screen.when_idle(app, lambda: show_board(app), proceed_on_timeout=True, tag="underworld board")
            return
        kind = cfg._RNG.choice(kinds)
        area = ui.current_area(app)
        area_id = ui.area_id_of(area)
        town = ui.area_name(app, area, fallback=TOWN_FALLBACK, limit=None)   # 生成のプロンプトにも入るので原文
        display_cls = ui.cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("WARN underworld: DisplayQuestChoice is not available")
            screen.say(app, t(NO_JOB_TEXT))
            screen.when_idle(app, lambda: show_board(app), proceed_on_timeout=True, tag="underworld board")
            return
        screen.busy_on(app)
        screen.say(app, t(LOOKING_TEXT, broker=broker or t(BROKER_FALLBACK)))
        changed = state.other_save(app)
        # 生成に種類ごとの指示を足す（ローダの窓口。TECH.md §3.3.30）。
        quest_id = quest_generation.make(app, env.owner, ctx, brief=underworld.brief(kind, town, broker),
                                         tag="underworld", write=write)
        if changed():
            screen.busy_leave(app)
            return
        if quest_id is None:
            write("underworld: no quest was generated ({})".format(kind["name"]))
            screen.busy_off(app, restore=False)
            screen.say(app, t(NO_JOB_TEXT))
            screen.when_idle(app, lambda: show_board(app), proceed_on_timeout=True, tag="underworld board")
            return
        mult = underworld.multiplier(kind, cfg.UNDERWORLD_REWARD_PCT)
        loss = underworld.scaled(kind["loss"], cfg.UNDERWORLD_LOSS_PCT)
        limit = durations.quest_deadline_days(app, write=write)
        with worlds.lock:
            playthrough, jobs = jobs_of(app)
            jobs[quest_id] = {"kind": kind["key"], "area": area_id, "mult": mult, "loss": loss,
                              "client": ui.facility_owner(app, _facility)[0] or "", "day": ui.game_day(app), "limit": limit,
                              "coverup": bool(worlds.load(playthrough).get("underworld_coverup"))}
            worlds.save(playthrough)
        quest = ui.quest_of(app, quest_id)
        summary = ui.quest_value(quest, "request_summary", "") or ""
        if isinstance(summary, str) and not underworld.has_note(summary):
            ui.set_quest_value(app, quest_id, "request_summary",
                               summary + underworld.note(kind, town, mult, loss, limit))
        write("underworld: made job {} {!r} kind {} x{} loss {} ({} done)".format(
            quest_id, ui.quest_value(quest, "quest_title", ""), kind["name"], mult, loss,
            done_count(app)))
        screen.busy_off(app, restore=False)
        screen.say(app, t(JOB_FOUND_TEXT, name=t(kind["name"]), mult=underworld.mult_text(mult),
                          town=t(TOWN_FALLBACK) if town == TOWN_FALLBACK else town,
                          broker=broker or t(BROKER_FALLBACK)))
        # 探すのはフェーズの中（生成が重い）。塗るのはフェーズが終わって手が空いてから（前の受注画面の出し方と同じ）。
        screen.when_idle(app, lambda: show_board(app), cancel_if=changed, proceed_on_timeout=True, tag="underworld board")

    # 生成への差し込みはローダの窓口が1枚だけ包む（裏の仕事と処刑場からの脱出が `offer` で置く。TECH.md §3.3.30）。
    quest_generation.install(ctx, write)

    @ctx.wrap("__main__:DisplayQuestChoice.get_active_quest_count", required=False, safe=True)
    def active_quest_count(orig, self, *args, **kwargs):
        """掲示板から隠した裏の仕事を未完了の数から引く（引かないと『クエストを探す』が出ない。`354_` と同じ）。"""
        result = orig(self, *args, **kwargs)
        if isinstance(result, bool) or not isinstance(result, int):
            return result
        app = getattr(self, "app", None) or ui.find_app()
        hidden = len(open_jobs_here(app, ui.area_id_of(ui.current_area(app)), sweep=False)) if app else 0
        return max(0, result - hidden) if hidden else result

    # 帰還の報酬に倍率を掛ける（`334_` の懸賞金と同じ形）。窓は `QuestEndManager.execute` の間だけ。
    reward = {"pending": None}

    def rewrite_reward(context):
        """帰還の窓の間だけ、報酬の文の額をこちらが払う額に書き換える。"""
        pending = reward["pending"]
        if pending is not None and pending.get("want") is None:
            base = underworld.reward_amount(context)
            if base:
                want = int(round(base * pending["mult"]))
                rewritten = underworld.replace_amount(context, base, want)
                if rewritten is not None:
                    pending.update(base=base, want=want)
                    context = rewritten
        return context, False

    env.on_text(rewrite_reward)

    def quest_end_before(call):
        """裏の仕事を片付ける前。終わる依頼が裏の仕事なら報酬の倍率を置く（`after` に控えを渡す）。"""
        app, quest_id = call.app, call.quest_id
        if not cfg.UNDERWORLD_ENABLED or quest_id is None or app is None:
            return None
        with worlds.lock:
            job = dict(jobs_of(app)[1].get(quest_id) or {}) or None
        if job is None:
            return None
        job = with_party(app, job)      # 帰還の中でパーティは解散するので、連れているうちに決める
        memo = {"quest_id": quest_id, "job": job, "gold": ui.gold_of(app), "done": done_count(app),
                "seen": [npc_id for npc_id in ui.party_member_ids(app) if str(npc_id) != "player"]}
        reward["pending"] = {"mult": float(job.get("mult") or 1.0), "base": None, "want": None}
        return memo

    def quest_end_after(call):
        """裏の仕事を片付けた。報酬に倍率を掛け、証拠隠滅の費用を引くか依頼の街の手配度を下げ、控えを捨てる（ローダの窓口 `quest_ends`。投げた回も）。"""
        memo = call.memo
        if memo is None:
            return
        pending, reward["pending"] = reward["pending"], None
        settle_job(call.app, memo["quest_id"], memo["job"], pending, memo["gold"], memo["done"], memo["seen"])

    quest_ends.on(env.owner + ":underworld", ctx, before=quest_end_before, after=quest_end_after,
                  always=True, write=write)

    def settle_job(app, quest_id, job, pending, before_gold, before_done, seen):
        kind = underworld.KIND_BY_KEY.get(job.get("kind")) or {"name": UNKNOWN_KIND}
        after_gold = ui.gold_of(app)
        moved = (after_gold - before_gold) if isinstance(after_gold, int) and \
            isinstance(before_gold, int) else None
        want = pending.get("want") if pending else None
        paid_up = want is not None and moved is not None and moved > 0
        fee = board.fee(want if paid_up else moved, coverup_pct(job)) if covered(job) else 0
        tithe = board.fee(want if paid_up else moved, job.get("tithe"))
        change = (want - moved if paid_up else 0) - fee - tithe
        if change:
            ui.add_gold(app, change, refresh=True)
        write("underworld: job {} ({}) done; reward {} -> {} (x{}), the game paid {}".format(
            quest_id, kind["name"], pending.get("base") if pending else None, want,
            job.get("mult"), moved))
        player = getattr(app, "player", None)
        area_id = str(job.get("area") or "")
        entry = ui.area_record(player, area_id)
        before = ui.lawfulness_of(entry)
        loss = loss_of(job)
        lines = []
        lowered, heard = False, None
        town = ui.area_name(app, area_id, fallback=t(TOWN_FALLBACK), limit=None)
        if covered(job):
            write("underworld: cover-up {} kept the lawfulness of {} at {}".format(fee, area_id, before))
            pct, roll = job["rumor_pct"], cfg._RNG.random() * 100
            rumored = roll < pct
            if rumored:
                heard = rumors.spread(app, *rumor_args(job))
                text = COVERUP_RUMOR_TEXT if heard else COVERUP_DONE_TEXT
            else:
                text = COVERUP_DONE_TEXT if rumor_rows(app, job) is None else COVERUP_QUIET_TEXT
            write("underworld: rumor of {} in {} chance {}% roll {:.0f} -> {}".format(
                kind["name"], area_id, pct, roll, "heard by {}".format(heard or "no one") if rumored else "quiet"))
            lines.append(ui.rewrite_coins(t(text, fee=ui.money(fee), town=town)))
        elif not loss and job.get("spared_by"):
            write("underworld: {!r} kept the lawfulness of {} at {}".format(job["spared_by"], area_id, before))
            lines.append(t(SPARED_TEXT, name=job["spared_by"], town=town))
        elif before is not None and loss and ui.set_lawfulness(entry, before - loss):
            lowered = True
            write("underworld: lawfulness of {} {} -> {}".format(area_id, before, before - loss))
            lines.append(t(JOB_DONE_TEXT, town=town, name=t(kind["name"]), before=before,
                           after=before - loss))
        env.job_done(app, job, area_id, seen, rumored=bool(heard), lowered=lowered)
        if tithe:
            write("underworld: {} goes to the syndicate of {!r}".format(tithe, job.get("tithe_to")))
            lines.append(ui.rewrite_coins(t(TITHE_TEXT, fee=ui.money(tithe), name=job.get("tithe_to"))))
        with worlds.lock:
            playthrough, jobs = jobs_of(app)
            jobs.pop(quest_id, None)
            bucket = worlds.load(playthrough)
            # 片付いた後も、依頼人と表に出さない依頼の印を残す（`client_rows` / `kept_off`）。
            common.remember_past(bucket, quest_id, ui.quest_value(ui.quest_of(app, quest_id), "quest_title", ""),
                                 client=job.get("client"))
            # 片付けた件数。種類の解禁（`done_count`）と、裁判で司法取引を持ちかけられるか（`court`）に使う。
            bucket["underworld_done"] = before_done + 1
            worlds.save(playthrough)
        known = [row["key"] for row in underworld.unlocked(before_done, cfg.UNDERWORLD_UNLOCK_PCT)]
        fresh = [t(row["name"]) for row in underworld.unlocked(before_done + 1, cfg.UNDERWORLD_UNLOCK_PCT)
                 if row["key"] not in known]
        if fresh:
            broker = ui.character_name(app, job.get("client"), limit=None, fallback=t(BROKER_FALLBACK))
            write("underworld: {} job(s) done; new kinds {}".format(before_done + 1, fresh))
            lines.append(t(UNLOCKED_TEXT, broker=broker, names=t(NAME_JOINT, _ctx="種類の並び").join(fresh)))
        if lines:
            screen.when_idle(app, lambda: [screen.say(app, line) for line in lines],
                             proceed_on_timeout=True, tag="underworld done")

    def on_refresh(app, buttons):
        """事務所の外の一覧（ギルドの掲示板）から裏の仕事を隠す（ゲームの一覧の間引き）。"""
        if office_of(app) is None:
            hide_from_board(app, buttons)

    def offer(app, view):
        """事務所の選択肢の、公式の「裏の依頼掲示板」の枠を同じ場所で差し替える。"""
        if not common.is_facility_screen(view.buttons):
            return None
        if env.fence.get("broker"):
            # 盗品の窓を開いている間は、`fence` が選択肢を「出る」「会話する」に絞っている（閉じたら戻す）。
            # 絞った並びを見て「公式の枠が無い」と記録すると、1度きりの記録が本当に消えたときに出なくなった。
            return None
        slot = board_slot(app, view.buttons)
        if slot is None:
            return None
        return [choices.Choice(i18n.game(OFFICIAL_BOARD_LABEL), base=slot, replace=True, on_press=press_board)]

    def press_board(app):
        write("pressed {!r}".format(OFFICIAL_BOARD_LABEL))
        show_board(app)
        return None

    def press_search(app):
        write("pressed {!r}".format(SEARCH_LABEL))
        # 使い捨てのフェーズはローダの `Screen.run_phase`（`PhaseSpec` には載せない）。投げたら待機表示を解く。
        screen.run_phase(app, t(SEARCH_LABEL), search_job, label="searching a job", busy_off_on_error=True)
        return None

    def kept_off(app):
        """ギルドの掲示板に出さない依頼（裏の仕事と処刑場からの脱出。片付いた分も）。ローダの窓口 `board` に置く。

        掲示板の依頼を拾う MOD（`354_` のライバル）が、裏の仕事を自分の獲物にしないように（実機で起きた）。
        """
        with worlds.lock:
            bucket = worlds.load(worlds.playthrough(app))
            ids = [str(quest_id) for quest_id in (bucket.get("underworld") or {})]
            ids.extend(common.past_of(app, bucket))
            rescue = bucket.get("rescue")
        if isinstance(rescue, dict) and rescue.get("quest") is not None:
            ids.append(str(rescue["quest"]))
        ids.extend(older_jobs(app, set(ids)))
        return ids

    def office_owners(app):
        """世界の裏の事務所の主の `{名前: 人物の id}`。"""
        owners = {}
        for area in ui.world_areas(app).values():
            for node in ui.nodes_of(area):
                for facility in ui.facilities_of(node).values():
                    if ui.facility_type_of(facility) != OFFICE_FACILITY_TYPE:
                        continue
                    owner_id, keeper = ui.facility_owner(app, facility)
                    name = getattr(keeper, "name", None)
                    if owner_id and isinstance(name, str) and name.strip():
                        owners[name.strip()] = owner_id
        return owners

    def older_jobs(app, known):
        """控えに無い、片付いた裏の仕事 `{依頼の id: 事務所の主の id}`（版3までに片付けた分）。

        版3までは片付けると控えから消し、`kept_past` も無かった。
        裏の仕事の依頼人の欄は最初の版から事務所の主の名前にさせている（`underworld.BRIEF_TEXT`）ので、それで見分ける。
        片付いた分だけを数える（進行中の仕事は控えに在る）。VERIFICATION.md §3.115。
        """
        owners = office_owners(app)
        if not owners:
            return {}
        found = {}
        for quest_id in ui.quest_ids(app):
            if str(quest_id) in known:
                continue
            quest = ui.quest_of(app, quest_id)
            if ui.quest_status(quest) != ui.QUEST_COMPLETED:
                continue
            client = ui.quest_value(quest, "client_name", "")
            if isinstance(client, str) and client.strip() in owners:
                found[str(quest_id)] = owners[client.strip()]
        return found

    #: 依頼人の行の写し（周回の鍵ごと）。錠が取れなかったときはこれで答える。
    clients_copy = {}

    def client_rows(app):
        """裏の仕事と処刑場からの脱出の依頼人。ローダの窓口 `quest_clients` に置く（TECH.md §3.3.23）。

        依頼人は裏の事務所の主と手引き役で、依頼の行方を知っている。
        錠は待たない。読む側（`301_`）は会話の組み立ての最中に聞きに来る（`quest_claims` と同じ決まり）。
        """
        playthrough = worlds.playthrough(app)
        if not worlds.lock.acquire(blocking=False):
            return [dict(row) for row in clients_copy.get(playthrough) or []]
        try:
            bucket = worlds.load(playthrough)
            rows = [{"quest": quest_id, "npc_id": job.get("client")}
                    for quest_id, job in (bucket.get("underworld") or {}).items()
                    if isinstance(job, dict) and job.get("client")]
            rows.extend({"quest": quest_id, "npc_id": record.get("client"), "npc_name": record.get("name")}
                        for quest_id, record in common.past_of(app, bucket).items()
                        if record.get("client") or record.get("name"))
            rescue = bucket.get("rescue")
        finally:
            worlds.lock.release()
        if isinstance(rescue, dict) and rescue.get("quest") is not None and (rescue.get("client") or rescue.get("name")):
            rows.append({"quest": rescue["quest"], "npc_id": rescue.get("client"), "npc_name": rescue.get("name")})
        rows.extend({"quest": quest_id, "npc_id": owner_id}
                    for quest_id, owner_id in older_jobs(app, {str(row["quest"]) for row in rows}).items())
        clients_copy[playthrough] = [dict(row) for row in rows]
        return rows

    def after_days(call):
        """日数が進んだ後に、期限の過ぎた裏の仕事を取り下げる（ローダの日数の関所 `durations.on_days`。TECH.md §3.3.21）。"""
        try:
            withdraw_stale(call.app)
        except Exception:
            ctx.log_exc("crime incentive: cannot withdraw the stale underworld jobs")

    durations.on_days(env.owner + ":underworld", ctx, after=after_days, write=write)
    board.declare_kept_off(env.owner, ctx, kept_off)
    board.declare_listing(env.owner, ctx, listing)
    board.declare_notes(env.owner, ctx, quest_note)
    quest_clients.declare(env.owner, ctx, client_rows)
    env.underworld_banned = banned
    env.on_refresh(on_refresh)
    env.on_offer(offer)
    env.on_offer(start_choices)
    env.on_screen(BOARD_SCREEN, board_screen)
    env.on_labels(lambda app: OUR_LABELS)
