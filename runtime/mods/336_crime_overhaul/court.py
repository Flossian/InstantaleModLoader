# -*- coding: utf-8 -*-
"""裁判。釈明の入れ方を知らせ、弁護人・司法取引・判事の買収・情状を足す。仕様は DOC.md「裁判の改修」、決まりは `trial`。

素のゲームの裁判は、検察の求刑の後に「わかりました」「濡れ衣だ」の2つのボタンが出るだけに見える。
実際は、その画面で入力欄に書いて送った言葉がそのまま釈明として判事の頼みに渡る
（自由入力の行き先が裁判の段 `TrialPhaseManager` になっている。押したボタンの文言も同じ欄に渡る）。
判事の頼み文は、反省の色があれば情状酌量し、ふざけていれば重くするよう指示している（GAME.md §2.20）。

- 釈明: 画面にそのことが出ないので、裁判の画面に1度だけ知らせる
- 弁護人・司法取引・判事の買収: 裁判の画面に自前のボタンを足す（ローダの窓口 `choices` の `offer`）。
  押しても判決へは進まない（同じ画面に戻る）。
  効き目は判事の頼みへの一文と、判決のボタンの直し（`trial.adjust`）の両方で確かにする
- 判決のボタンの直しはゲームのデータ（セーブに残る判決）を直す処理なので、組み直しの前（`refresh`）で行う。
  無罪放免は判決の画面を「無罪放免」1つにする（窓口の `claim`。ゲームの判決のボタンは書き換えない）
- 情状: 検察と判事の頼みに手配の重さとこの土地での活躍を足し、壊れた「人生ログの全体象」をゲーム自身の
  `context_manager.get_life_log_text` の文に置き換える

いまの裁判の効き目は、世界×主人公の控え（`court`）にも持つ。ゲームは裁判の段ごとに保存するので、
メモリだけだと、払った後や裁判が始まった後にロードすると効き目が消え、ボタンがまた出た。
介入を押した後と判決を直した後は、ゲーム自身の保存を呼ぶ（払った額・効き目・直した判決を同じ保存に入れる）。
"""
from instantale_modloader import abilities, choices, i18n, llm, prompts, ui, wanted

from . import common, trial

t = i18n.translator(__file__)

HINT_TEXT = i18n.mark("入力欄に書いて送った言葉が、そのまま判事への釈明になる。\nボタンを押せば、その文言が釈明になる。")
#: 裁判の頼みが通る送り口（ローダの窓口 `prompts.window` の下の `llm.on_request` が1か所で包む）。
SEND_TARGETS = llm.send_targets("llm_manager", ns=False)
SEND_TARGET = SEND_TARGETS[0]
#: 置き換える人生の記録の上限（字）。None は切らない（版6。ゲームがまとめ直して伸びすぎない。VERIFICATION.md §3.95）。
LIFE_LOG_LIMIT = None


def trial_args(buttons):
    """裁判の画面なら、そのボタンの引数（求刑・罪状・出来事）。違えば None。"""
    for entry in buttons or []:
        if ui.spec_cls_name(entry) == trial.TRIAL_SPEC:
            return ui.spec_args(entry) or []
    return None


def life_log_text(app, character):
    """ゲーム自身の作り方の人生の記録を、頼みに載せる文にする（`common.life_log_text`）。"""
    return common.life_log_text(app, character, LIFE_LOG_LIMIT)


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg
    save_soon = ui.saver(ctx, write, "court")
    #: いまの裁判。`key` は求刑ごとに変わる（同じ裁判の画面が組み直されても同じ）。控えの `court` と同じ中身。
    #: `acquit` は無罪の道（None: 閉じている / "open": 判事に無罪の一文を渡した / "done": 無罪放免を出した）。
    court = {"key": None, "args": None, "effects": {}, "told": False, "applied": False, "acquit": None,
             "playthrough": None}

    def load_court(app):
        """ロードでメモリが空になっていたら、控えから戻す。周回が替わっていたら、その周回の控えを読み直す。"""
        playthrough = worlds.playthrough(app)
        if court["key"] is not None and court["playthrough"] == playthrough:
            return
        court.update(key=None, args=None, effects={}, told=False, applied=False, acquit=None,
                     playthrough=playthrough)
        with worlds.lock:
            stored = worlds.load(playthrough).get("court")
        if isinstance(stored, dict) and stored.get("key") is not None:
            court.update(key=stored.get("key"), args=list(stored.get("args") or []),
                         effects=dict(stored.get("effects") or {}),
                         told=bool(stored.get("told")), applied=bool(stored.get("applied")),
                         acquit=stored.get("acquit"))
            write("court: restored the trial from the record (effects {})".format(court["effects"]))

    def store_court(app):
        playthrough = worlds.playthrough(app)
        with worlds.lock:
            bucket = worlds.load(playthrough)
            bucket["court"] = {"key": court["key"], "args": court["args"], "effects": court["effects"],
                               "told": court["told"], "applied": court["applied"], "acquit": court["acquit"]}
            worlds.save(playthrough)

    def new_trial(app, key, args):
        effects = {"lawyer": False, "plea": False, "bribe": None}
        # 捕まる前の出来事（衛兵の買収が突き返された）を、この裁判へ持ち越す（`encounter`）。
        effects.update(env.take_carry(app))
        court.update(key=key, args=list(args), effects=effects, told=False, applied=False, acquit=None,
                     playthrough=worlds.playthrough(app))
        store_court(app)

    def fee_of(app, pct):
        return trial.fee(env.quest_reward(env.area_difficulty(app)), pct)

    def can_pay(app, cost):
        gold = ui.gold_of(app)
        return cost > 0 and isinstance(gold, int) and gold >= cost

    def plea_open(app):
        """司法取引を持ちかけられるか（裏の仕事を1つでも片付けたことがある）。"""
        with worlds.lock:
            bucket = worlds.load(worlds.playthrough(app))
            done = bucket.get("underworld_done") or 0
        return isinstance(done, int) and done > 0

    def bribe_odds(app):
        player = getattr(app, "player", None)
        return trial.bribe_chance(abilities.score(app, player, "charisma"),
                                  cfg.TRIAL_BRIBE_BASE_PCT, cfg.TRIAL_BRIBE_PER_POINT)

    # ---------------------------------------------------- 裁判の画面
    def intervention_choices(app):
        """裁判の画面に足す介入のボタン（使った介入は出さない）。"""
        effects = court["effects"]
        texts = []
        if cfg.TRIAL_LAWYER_ENABLED and not effects.get("lawyer"):
            cost = fee_of(app, cfg.TRIAL_LAWYER_PCT)
            if can_pay(app, cost):
                texts.append(("lawyer", ui.rewrite_coins(
                    t(trial.LAWYER_LABEL, cost=ui.money(cost)))))
        if cfg.TRIAL_PLEA_ENABLED and not effects.get("plea") and plea_open(app):
            texts.append(("plea", t(trial.PLEA_LABEL)))
        if cfg.TRIAL_BRIBE_ENABLED and effects.get("bribe") is None:
            cost = fee_of(app, cfg.TRIAL_BRIBE_PCT)
            if can_pay(app, cost):
                texts.append(("bribe", ui.rewrite_coins(t(trial.BRIBE_LABEL,
                    cost=ui.money(cost), chance=bribe_odds(app)))))
        return [choices.Choice(text, on_press=lambda app, key=key: press(app, key)) for key, text in texts]

    def on_trial_screen(app, buttons, args):
        load_court(app)
        key = repr(args)[:400]
        if key != court["key"]:
            new_trial(app, key, args)
        elif court["applied"] or court["acquit"] is not None:
            # 判決の後に、同じ裁判の画面のセーブを読んだ。判決はまだ出ていないので、出し直しを受けられる形に戻す
            # （使った介入はそのまま。`applied` が残ると、判事がまた0年を返しても無罪放免へ差し替えない）
            court.update(applied=False, acquit=None)
            store_court(app)
            write("court: back on the trial screen; the verdict will be read again")
        if cfg.TRIAL_HINT and not court["told"]:
            court["told"] = True
            store_court(app)
            write("court: told how to plead ({})".format(
                (args[0] or {}).get("sentencing_request") if args and isinstance(args[0], dict)
                else None))
            screen.schedule(lambda: screen.say(app, t(HINT_TEXT)))

    # ---------------------------------------------------- 判決の画面
    def on_verdict_screen(app, buttons, verdict):
        load_court(app)
        effects = court["effects"]
        kind, years = verdict
        if not court["applied"] and court["acquit"] == "open" and trial.acquitted(kind, years):
            acquit_screen(app)
            return
        if court["applied"] or court["args"] is None or not any(effects.values()):
            return
        court["applied"] = True
        store_court(app)
        sought, charges, details = (court["args"] + [None, None, None])[:3]
        # 死刑の求刑は年数を持たないので、判決が懲役でも `TRIAL_DEATH_YEARS` を基に数える（DOC.md「裁判の改修」）。
        requested = trial.requested_years(sought)
        if requested is None and trial.demanded_death(sought):
            requested = int(cfg.TRIAL_DEATH_YEARS)
        new_kind, new_years, reasons = trial.adjust(
            kind, years, requested, effects,
            {"lawyer": cfg.TRIAL_LAWYER_CUT_PCT, "plea": cfg.TRIAL_PLEA_CUT_PCT,
             "bribe": cfg.TRIAL_BRIBE_CUT_PCT},
            cfg.TRIAL_DEATH_YEARS, cfg.TRIAL_BRIBE_PENALTY_YEARS)
        write("court: verdict {} -> {} (effects {}; requested {})".format(
            trial.sentence_text(kind, years), trial.sentence_text(new_kind, new_years),
            effects, requested))
        if not reasons:
            return
        if new_kind == "imprisonment":
            entries = []
            for text in trial.PRISON_TEXTS:
                spec = screen.make_spec(trial.PRISON_SPEC, [new_years, charges, details])
                if spec is None:
                    write("WARN court: cannot build the prison verdict; leaving the game's")
                    return
                entries.append({"text": i18n.game(text), "spec": spec})     # ゲームの判決のボタンと同じ字
            buttons[:] = entries
        line = trial.verdict_line(kind, years, new_kind, new_years, reasons,
                                  cfg.TRIAL_BRIBE_PENALTY_YEARS)
        screen.schedule(lambda: screen.say(app, line))
        save_soon(app, "verdict adjusted")      # 直した判決のボタンを保存に入れる（控えの「直した」と揃える）

    def acquit_screen(app):
        """判事が懲役0年（無罪）を返した。判決の画面を「無罪放免」1つにする（`claim` が出す）。"""
        court["applied"] = True
        court["acquit"] = "done"
        store_court(app)
        write("court: acquitted (the judge gave 0 years)")
        save_soon(app, "acquitted")

    def release(app):
        """無罪放免。この土地の手配度を平常へ戻し（同じ罪は二度と問われない）、居る場所の画面へ戻す。"""
        player = getattr(app, "player", None)
        area = ui.current_area(app)
        area_id = ui.area_id_of(area)
        entry = ui.area_record(player, area_id) if area_id else None
        before = ui.lawfulness_of(entry)
        after = before
        if before is not None and before < trial.NORMAL_LAWFULNESS \
                and ui.set_lawfulness(entry, trial.NORMAL_LAWFULNESS):
            after = trial.NORMAL_LAWFULNESS
        write("court: released; area {} lawfulness {} -> {}".format(area_id, before, after))
        court["acquit"] = None
        store_court(app)
        env.atone(app, area_id, "acquitted")
        # 司法取引を持ちかけていれば、締め出しは放免の日から数える（服役の後と同じ。`prison.start_ban`）
        start_ban = getattr(env, "start_ban", None)
        if callable(start_ban):
            start_ban(app)
        screen.say(app, t(trial.ACQUIT_TEXT, area=env.area_label(app, area_id), before=before, after=after))
        redraw = getattr(app, "change_background_image_to_current_location", None)
        normal = getattr(app, "set_buttons_to_normal", None)
        for step, name in ((redraw, "background"), (normal, "buttons")):
            if callable(step):
                try:
                    step()
                except Exception:
                    ctx.log_exc("crime incentive: the game's {} reset failed after the acquittal".format(name))
        save_soon(app, "released")

    def on_refresh(app, buttons):
        args = trial_args(buttons)
        if args is not None:
            on_trial_screen(app, buttons, args)
            return
        verdict = trial.verdict_of(buttons, ui.spec_cls_name, ui.spec_args)
        if verdict is not None:
            on_verdict_screen(app, buttons, verdict)

    def offer(app, view):
        """裁判の画面に弁護人・司法取引・判事の買収を足す（`on_trial_screen` が裁判の控えを揃えた後）。"""
        if trial_args(view.buttons) is None:
            return None
        load_court(app)
        return intervention_choices(app)

    def claim(app, view):
        """無罪放免を出した判決の画面は「無罪放免」1つだけ（ロードの後も控えの `acquit` から組む）。"""
        if trial.verdict_of(view.buttons, ui.spec_cls_name, ui.spec_args) is None:
            return None
        load_court(app)
        if court["acquit"] != "done":
            return None
        return [choices.Choice(t(trial.ACQUIT_LABEL), on_press=lambda app: press(app, "acquit"))]

    # ---------------------------------------------------- 介入を押した
    def press(app, key):
        load_court(app)
        if key == "acquit":
            release(app)
            return None
        effects = court["effects"]
        line = None
        if key == "lawyer" and not effects.get("lawyer"):
            cost = fee_of(app, cfg.TRIAL_LAWYER_PCT)
            if can_pay(app, cost) and ui.add_gold(app, -cost) is not None:
                effects["lawyer"] = True
                line = t(trial.LAWYER_TEXT, cost=ui.money(cost))
        elif key == "plea" and not effects.get("plea") and plea_open(app):
            effects["plea"] = True
            # 締め出しは牢を出てから数える（刑期は年単位なので、売った日から数えると服役の間に明ける）。
            # 日数は釈放・脱獄のときに `prison` が締め出しの期限に直す。
            playthrough = worlds.playthrough(app)
            with worlds.lock:
                bucket = worlds.load(playthrough)
                bucket["underworld_ban_after"] = max(0, int(cfg.TRIAL_PLEA_BAN_DAYS))
                worlds.save(playthrough)
            line = t(trial.PLEA_TEXT)
        elif key == "bribe" and effects.get("bribe") is None:
            cost = fee_of(app, cfg.TRIAL_BRIBE_PCT)
            if can_pay(app, cost) and ui.add_gold(app, -cost) is not None:
                chance = bribe_odds(app)
                ok = cfg._RNG.random() * 100 < chance
                effects["bribe"] = "ok" if ok else "caught"
                template = trial.BRIBE_OK_TEXT if ok else trial.BRIBE_CAUGHT_TEXT    # どちらも印つき
                line = t(template, cost=ui.money(cost))
                write("court: bribe {} (chance {}%)".format(effects["bribe"], chance))
        write("court: pressed {} -> effects {}".format(key, effects))
        if line:
            store_court(app)
            env.refresh_gold(app)
            screen.say(app, ui.rewrite_coins(line))
        choices.repaint(app)            # 使った介入のボタンを消す（組み直すと今の控えで並ぶ）
        if line:
            save_soon(app, "court " + key)
        return None

    # ---------------------------------------------------- 検察と判事の頼み
    def rewrite_prompt(p, app, judge):
        """頼み `p`（窓口の `prompts.Prompt`）の最後の user の発言に情状と介入を足し、人生の記録を直す。

        `p.lang` はその頼みのプロンプトの言語。釈明と人生ログの形と足す文はその言語のもの（`trial` の表）。
        本文は丸ごと組み直して最後に1回だけ差し替える（`p.set`。途中で落ちたら何も替えない）。
        足す文の区切りは空行1つ（前の版の手書きと同じ字）。
        """
        lang = p.lang
        player = getattr(app, "player", None) if app is not None else None
        changed = False
        for index in range(len(p.messages) - 1, -1, -1):
            turn = p.messages[index]
            if not (isinstance(turn, dict) and turn.get("role") == "user"
                    and isinstance(turn.get("content"), str)):
                continue
            content = p.content(index)
            if cfg.TRIAL_CONTEXT:
                fixed, did = trial.fix_life_log(content, life_log_text(app, player), lang)
                if did:
                    content, changed = fixed, True
                    write("court: fixed the life log in the {} request".format(
                        "judge's" if judge else "prosecutor's"))
                area_id = ui.area_id_of(ui.current_area(app)) if app is not None else ""
                record = ui.area_record(player, area_id) or {}
                values = ui.lawfulness_by_area(player)
                here = wanted.weight_of(values.get(str(area_id)))
                content = content.rstrip() + "\n\n" + trial.circumstances(
                    here, wanted.total_of(values),
                    record.get("achievements") if isinstance(record, dict) else None, lang=lang)
                changed = True
            if judge:
                if app is not None:
                    load_court(app)         # 別の周回の介入を判事に渡さない
                notes = trial.judge_notes(court["effects"], lang)
                if cfg.TRIAL_ACQUITTAL_ENABLED and app is not None:
                    sought = (court["args"] or [None])[0]
                    is_open, why = trial.acquittal_open(trial.plea_of(content, lang), sought, court["effects"],
                                                        cfg.TRIAL_ACQUITTAL_MIN_CHARS, lang)
                    write("court: acquittal {} ({})".format("open" if is_open else "closed", why))
                    if is_open:
                        notes = "\n".join(note for note in (notes, trial.acquit_note(lang)) if note)
                        court["acquit"] = "open"
                        store_court(app)
                    elif court["acquit"] == "open":
                        # 前の送り（落ちる前・読み直す前）で開いた道は、今回の判事には渡していない
                        court["acquit"] = None
                        store_court(app)
                if notes:
                    content = content.rstrip() + "\n\n" + notes
                    changed = True
            if changed:
                p.set(index, content)
            return

    # 送り口は前に自分で包んでいたもの（`llm_manager` の `send_request`）だけに当てる。
    # 前の版は全部の頼みを本文の印だけで見分けていた（`llm.on_request`）。今は頼みの名前で絞り、印でも確かめる。
    trial_window = prompts.window(env.owner + ":court", ctx, trial.TRIAL_MANAGERS, write=write,
                                  targets=SEND_TARGETS)

    @trial_window.edit
    def trial_request(p):
        """検察と判事の頼みに文を足す（ローダの窓口 `prompts`。TECH.md §5.18）。

        印はその頼みのプロンプトの言語（`p.lang`）の形（`trial.judge_marks` など）。本文をつないで探す（`trial.request_text`）。
        """
        blob = trial.request_text(p.messages)
        judge = p.manager == trial.JUDGE_MANAGER and trial.is_judge_request(blob, p.lang)
        if not judge and not (p.manager == trial.PROSECUTOR_MANAGER and trial.is_prosecutor_request(blob, p.lang)):
            return
        try:
            rewrite_prompt(p, ui.find_app(), judge)
        except Exception:
            ctx.log_exc("crime incentive: cannot add to the trial request")
    env.on_refresh(on_refresh)
    env.on_offer(offer)
    env.on_claim(claim)
    env.on_labels(lambda app: trial.LABEL_HEADS)
