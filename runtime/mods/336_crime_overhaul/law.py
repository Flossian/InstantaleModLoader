# -*- coding: utf-8 -*-
"""手配への反応。店が委縮して値を下げる・時効。仕様は DOC.md の同じ名前の節。

##### 店が委縮して値を下げる（手配中の土地で値段が動く）

- その土地で手配されていると、店の買値が下がり、売値が上がる。率は手配の重さ × 1点あたりの率（上限あり）
- 店の主の好感度が設定の値以上なら委縮しない（値段はそのまま。気づいたうえで応じる1行を出す）
- 率はローダの窓口 `wanted` に置く（店の値の圧）。店主ごとに向きを決める MOD が引き受けていれば、値段と知らせはそちらが出す
- 値段はローダの関所（`prices.adjust`）へ一時の段として置く。保存の直前には外れる（セーブへ焼き付けない）

##### 時効（離れている土地の手配が戻る）

- 離れている土地だけ、離れていた日数 3ヵ月ごとに手配度が 10 戻る。戻るのは平常の 10 まで
- ただし全ての土地の手配の重さの合計が全域手配の線以上の間は、
  合計がその線に届いたところで止める（追手は続く。そこから先は役場の罰金）。
  線は追手（`hunter`）がローダの窓口 `wanted` に置く。置かれていなければ全域手配は無いので止めない。
  同じ 336 の中だが窓口から読む（ほかの MOD が線を置いたときも同じ形で効く。いちばん低い線が返る）
- 新しい罪は、戻った後の値にそのまま足される（数え直さない）
- 日数は `elapse_days` の前後の暦の差。エリア移動の日数は出発地からも目的地からも離れていた日数として数える

追手を倒したときの前金は追手（`hunter`）が払う（追手を出す機能が、その戦闘の報酬も持つ）。
"""
import threading

from instantale_modloader import arrivals, durations, i18n, npcs, prices, shopping, ui, wanted

from . import rules

t = i18n.translator(__file__)

#: 値段の内訳に出す見出し。
WANTED_NOTE = i18n.mark("手配")
STOLEN_NOTE = i18n.mark("盗品")

SHOP_TARGET = shopping.TARGETS[shopping.ENTER]   # ローダの窓口 `shopping` が1枚だけ包む
#: ゲームの1ヵ月（`elapse_days(months * 30)`。GAME.md §2.17。ローダの `durations.DAYS_PER_MONTH`）。
DAYS_PER_MONTH = durations.DAYS_PER_MONTH
SHOP_NOTICE_TEXT = i18n.mark("手配書の顔に気づいた店主は、怯えたように値を改めた。（買値 -{pct}%{sell}）")
SHOP_NOTICE_SELL = i18n.mark("・売値 +{pct}%")
SHOP_FRIEND_TEXT = i18n.mark("{name}は手配書の顔に気づいたが、いつもどおりの値で応じてくれた。")
STATUTE_TEXT = i18n.mark("{area}では、騒ぎのほとぼりが冷めつつある。（手配度 {before} → {after}）")
#: 店の主の名前が引けないときの呼び名（画面に出すときだけ訳す。ログは原文）。
KEEPER_FALLBACK = i18n.mark("店主")


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg
    owner = env.owner
    here_lawfulness, area_label = env.here_lawfulness, env.area_label
    lock = threading.Lock()

    # -------------------------------------------------- 店が委縮して値を下げる
    # 率（手配の重さ × 1点あたり）はローダの窓口 `wanted` に置く（店の値の圧）。
    # 店主ごとに向きを決める MOD（`341_shopkeeper_attitude`）が引き受けていれば、値段も知らせもそちらに任せる。
    # 居なければここで掛ける。店の主の好感度が線以上なら委縮しない。
    def keeper_of(app):
        """いま居る施設の主（人物）。主がいなければ None。"""
        facility = env.current_facility(app)
        return ui.facility_owner(app, facility)[1] if facility is not None else None

    def friendly_keeper(app):
        """委縮しない店の主 `(主, 好感度)`。委縮するなら None。"""
        keeper = keeper_of(app)
        affinity = npcs.affinity_value(keeper) if keeper is not None else None
        if rules.keeper_unafraid(affinity, cfg.INTIMIDATION_FRIEND_AFFINITY):
            return keeper, affinity
        return None

    def pressure(app):
        """店の値の圧（窓口 `wanted` に置く関数）。切っていれば None。"""
        if not cfg.INTIMIDATION_ENABLED:
            return None
        return rules.intimidation_rate(here_lawfulness(app), cfg.INTIMIDATION_PER_POINT,
                                       cfg.INTIMIDATION_CAP)

    wanted.declare_shop_pressure(owner, ctx, pressure)

    def intimidation(item, key, price):
        """手配中の土地なら率を掛ける。引き受けた MOD が居る・触らないなら None。"""
        if not cfg.INTIMIDATION_ENABLED or wanted.shop_pressure_taker() is not None:
            return None
        app = ui.find_app()
        if app is None or friendly_keeper(app) is not None:
            return None
        return rules.intimidated_price(key, price, pressure(app) or 0.0, cfg.INTIMIDATION_SELL)

    def price_layer(item, key, price):
        """関所の段（336 の1枚）。「店が委縮して値を下げる」の後に、他のファイルの段（`env.price_layers`）を順に通す。触らないなら None。"""
        changed = None
        for layer in [intimidation] + list(env.price_layers):
            try:
                got = layer(item, key, price)
            except Exception:
                ctx.log_exc("crime incentive: a price layer failed")
                continue
            if got is not None:
                price = changed = got
        return changed

    prices.install(ctx, write)
    def price_note(item, _key):
        """値段の内訳に出す見出し（ローダの `prices.breakdown`）。"""
        stolen = getattr(env, "stolen_entry", None)
        return t(STOLEN_NOTE if stolen is not None and stolen(ui.find_app(), item) is not None else WANTED_NOTE)

    prices.adjust(owner, price_layer, temporary=True, write=write, note=price_note)

    def shop_start(call):
        """店に入ったときに委縮の度合いを1行知らせ、率をログに残す（店に入る前。ローダの窓口 `shopping`）。"""
        try:
            app = call.app
            if cfg.INTIMIDATION_ENABLED and app is not None:
                lawfulness = here_lawfulness(app)
                rate = pressure(app) or 0.0
                taker = wanted.shop_pressure_taker() if rate > 0 else None
                friend = friendly_keeper(app) if rate > 0 and taker is None else None
                if taker is not None:
                    write("shop: lawfulness {} -> rate {}% handed to {}".format(
                        lawfulness, int(round(rate * 100)), taker))
                elif friend is not None:
                    keeper, affinity = friend
                    name = getattr(keeper, "name", None) or KEEPER_FALLBACK
                    write("shop: lawfulness {} but {} has affinity {} -> no fear".format(
                        lawfulness, name, affinity))
                    if cfg.INTIMIDATION_NOTICE:
                        text = t(SHOP_FRIEND_TEXT, name=t(KEEPER_FALLBACK) if name == KEEPER_FALLBACK else name)
                        screen.schedule(lambda: screen.say(app, text))
                elif rate > 0:
                    pct = int(round(rate * 100))
                    write("shop: lawfulness {} -> buy -{}%{}".format(
                        lawfulness, pct, " sell +{}%".format(pct) if cfg.INTIMIDATION_SELL else ""))
                    if cfg.INTIMIDATION_NOTICE:
                        text = t(SHOP_NOTICE_TEXT,
                                 pct=pct, sell=t(SHOP_NOTICE_SELL, pct=pct)
                                 if cfg.INTIMIDATION_SELL else "")
                        screen.schedule(lambda: screen.say(app, text))
        except Exception:
            ctx.log_exc("crime incentive: cannot read the shop's fear")

    # `loot` が先に登録しているので、前の包み（`law` が外側）と同じく、こちらの前の処理が先に走る。
    shopping.on(owner + ":law", ctx, (shopping.ENTER,), before=shop_start, write=write)

    # -------------------------------------------------- 時効
    # 離れている土地の手配が、離れていた日数で戻る。日数はゲームが実際に進めた分
    # （`elapse_days` の前後の暦の差。他の MOD が日数を変えていれば変えた後の数）。
    # 控えは土地ごとの「まだ戻しに使っていない日数」だけで、手配度そのものはセーブの値を直に書く。
    #: エリア移動の最中か。移動の日数は出発地からも目的地からも離れている日数として数える。
    moving = {"depth": 0}

    # 街の移動の前後はローダの窓口 `arrivals`（`always=True`。前は try/finally。TECH.md §3.3.21）。
    def area_move_begin(call):
        with lock:
            moving["depth"] += 1

    def area_move_end(call):
        with lock:
            moving["depth"] -= 1

    arrivals.on(owner + ":law", ctx, (arrivals.AREA,), before=area_move_begin,
                after=area_move_end, always=True, write=write)

    def cool_down(app, before, here_before):
        after = ui.game_day(app)
        if before is None or after is None or after <= before:
            return
        days = after - before
        with lock:
            in_move = moving["depth"] > 0
        here_after = ui.area_id_of(ui.current_area(app))
        present = set() if in_move else {here_before, here_after} - {""}
        history = ui.area_history_of(getattr(app, "player", None))
        if not history:
            return
        period = max(1, int(cfg.STATUTE_PERIOD_MONTHS)) * DAYS_PER_MONTH
        entries = {str(raw_id): entry for raw_id, entry in history.items()}
        values = {area_id: ui.lawfulness_of(entry) for area_id, entry in entries.items()}
        # 全域手配かどうかは居る土地も含めた合計で見る（追手（`hunter`）と同じ数え方）。
        total = wanted.total_of(values)
        plans = []
        key = worlds.playthrough(app)
        with worlds.lock:
            bucket = worlds.load(key)
            away = bucket.setdefault("away", {})
            for area_id, lawfulness in values.items():
                if lawfulness is None or area_id in present:
                    continue
                new, rest, _times = rules.cool_down(lawfulness, away.get(area_id, 0), days,
                                                    period, cfg.STATUTE_STEP, cfg.STATUTE_RESTORE_TO)
                # 止められた回の日数も使い切る（溜めておくと、罰金で線を割った途端にまとめて戻る）。
                if rest:
                    away[area_id] = rest
                else:
                    away.pop(area_id, None)
                if new != lawfulness:
                    plans.append((area_id, lawfulness, new))
            worlds.save(key)
        # 全域手配の線は追手を出す MOD が窓口に置く。置かれていなければ全域手配は無い。
        line, line_by = wanted.hunted_line(app) if cfg.STATUTE_HOLD_HUNTED else (None, None)
        held = rules.hold_hunted(plans, total, line) if line else list(plans)
        wished = {area_id: after for area_id, _before, after in plans}
        changes = []
        for area_id, old, new in held:
            if new != wished[area_id]:
                write("statute: area {} ({}) held at {} (wanted total {} >= {} by {}; "
                      "would be {})".format(area_id, area_label(app, area_id), new, total,
                                            line, line_by, wished[area_id]))
            if new != old and ui.set_lawfulness(entries[area_id], new):
                changes.append((area_id, old, new))
        for area_id, old, new in changes:
            write("statute: area {} ({}) {} -> {} after {} day(s){}".format(
                area_id, area_label(app, area_id), old, new, days, " [moving]" if in_move else ""))
        if changes and cfg.STATUTE_NOTICE:
            lines = [t(STATUTE_TEXT, area=area_label(app, area_id), before=old, after=new)
                     for area_id, old, new in changes]
            def show():
                for line in lines:
                    screen.say(app, line)
            screen.schedule(show)

    # 日数が進んだ前後はローダの日数の関所（`durations.on_days`。TECH.md §3.3.21）。
    # 前の暦は関所が読む（`call.day_before`）。ここで控えるのは日数が進む前に居た土地だけ。
    def days_begin(call):
        if not cfg.STATUTE_ENABLED:
            return None
        try:
            return {"here": ui.area_id_of(ui.current_area(call.app))}
        except Exception:
            ctx.log_exc("crime incentive: cannot read the area before the days")
            return {"here": ""}

    def days_end(call):
        """日数が進んだ後に、離れている土地の手配を戻す（日数には触らない）。"""
        if call.memo is None:
            return
        try:
            cool_down(call.app, call.day_before, call.memo["here"])
        except Exception:
            ctx.log_exc("crime incentive: cannot cool down the wanted areas")

    durations.on_days(owner + ":law", ctx, before=days_begin, after=days_end, write=write)
