# -*- coding: utf-8 -*-
"""盗品買取商。裏の事務所で盗品を売る。仕様は DOC.md「盗品買取商」。

決めた仕様（2026-10-05）: 盗品買取商は裏の事務所に置き、盗品の買い取り額は正規の7割。それ以外の店では正規の半分
（額の段は `theft.stolen_price`。盗んだ店では今までどおり売れない）。

- 事務所の選択肢に「盗品を売る」（盗品を持っているときだけ）。押すと、事務所の主を相手に
  ゲーム自身の売買の窓（`toggle_twin_inventory_window`）を開く。ドラッグ・確認の窓・支払いはゲームのまま
  （店でない施設でも開け、売れる。2026-10-05 の実機）。開くのはゲームの店と同じく `process_choice` を通した自前のフェーズから
- 店と同じく入力欄で値切れる。窓を開いたら、ゲームの店の「売買する」と同じく入力欄の行き先（`function_correspond_to_input`）を
  `ShoppingNegotiateManager` へ差し替え、閉じたら開く前の行き先へ戻す（GAME.md §2.13.1.4。窓を直に開くだけでは自由行動へ流れた。
  2026-11-03 の実機）。値切った額はローダの値段の関所が固定する
- 盗品でない品は主が押し返す（`theft.sell_item`）。主の棚から買うことはできない
- 窓が開いたかは、ゲームの関数が戻ったことでなく、2列の画面が見えた合図（ローダの `twin_windows.SHOWN`）で決める。
  `405_` は初めて見る品を LLM で分類する間（実機で約8秒）、窓を開くのを遅らせる。戻ったときに開いたとみなすと、
  その間の選択肢の組み直しで「閉じた」と判断し、売った品が主の持ち物に残った（VERIFICATION.md §3.181）
- 売った品はゲームが主の持ち物へ積む。窓を閉じたら（ゲームの後始末 `on_close_window` の後）、開く前に無かった品を主の持ち物から外す（セーブに積もらない）。
  閉じる前にゲームが落ちたときのために、開く前の主の持ち物の鍵を控えの `fence` に持ち、窓の開いていないときに選択肢を組んだら片付ける
- 「盗品を売る」は事務所の最初の画面にだけ出し、会話の間は開かない（入ったときの話しかけの選択肢に足され、会話の上に窓が開いた。実機）
- 窓を開いている間は、選択肢を「出る」「会話する」（と組み直しで付く「盗品を売る」）だけにし、閉じたらゲームの
  `set_buttons_to_normal` で事務所の選択肢に戻す。事務所の選択肢は左の4つに収まらず右の欄が開いていて、
  売った後の塗り直しで右の欄が窓の上に戻った（実機）。`process_choice` の待機表示で右の欄が閉じ、4つ以下なら開き直さない。
  ゲームの後始末（`on_close_window`）はこの開き方では選択肢を戻さず（`buttons_backup_for_shopping` は前に寄った店のものが残る）、
  2つに絞ったまま残った（実機）
- 司法取引で裏の事務所を売った締め出しの間は出さない（`office`）
"""
from instantale_modloader import choices, i18n, twin_windows, ui

from . import common, office, outlaw_rules

t = i18n.translator(__file__)

LABEL = i18n.mark("盗品を売る")
#: 売買の窓の左の見出し。ゲームは短い語しか出さない（主の名前を渡すと末尾だけが出た。実機）。
WINDOW_LABEL = i18n.mark("買取")
WINDOW_SITUATION = "shop"
OPEN_TEXT = i18n.mark("{broker}が帳場の奥から顔を上げた。\n「盗品なら引き取ってやる。相場の{rate}だ」")
NO_BUY_TEXT = i18n.mark("{broker}は品を引き寄せた。\n「買い取った品は売り物じゃねえ」")
#: 割合の言い方（10% 刻みなら「7割」。それ以外は言語に依らず「65%」）。
RATE_TENTHS = i18n.mark("{tenths}割")
#: 主の名前が引けないときの呼び名。
BROKER_FALLBACK = i18n.mark("事務所の主")
#: 窓を開いている間に残す選択肢（施設の「出る」「会話する」）。閉じたら `set_buttons_to_normal` で戻す。
KEEP_WHILE_OPEN = (common.FACILITY_MARK, "DisplayTalkChoice")
#: 入力欄の行き先（`PhaseSpec`）と、店の窓の間にゲームが入れる値切りのマネージャ（GAME.md §2.13.1.4）。
INPUT_SPEC_ATTR = "function_correspond_to_input"
INPUT_BACKUP_ATTR = "input_backup_for_shopping"
NEGOTIATE_CLS = "ShoppingNegotiateManager"


def rate_label(pct):
    """「7割」「65%」。"""
    pct = int(round(float(pct)))
    return t(RATE_TENTHS, tenths=pct // 10) if pct % 10 == 0 else "{}%".format(pct)


def install(env):
    ctx, write, screen, worlds, cfg = env.ctx, env.write, env.screen, env.worlds, env.cfg

    def window_open(app):
        """売買の窓が開いているか。閉じるとゲームの後始末（`on_close_window`）が `is_popup_window_opened` を下ろす
        （その印も見る。ローダの `twin_windows.is_open`）。"""
        return twin_windows.is_open(app, popup=True)

    def in_office(app):
        """いま裏の事務所に居るか。ボタンを出すのはこれだけで決める（主は押したときに引く）。

        ロードの途中の組み直しでは人物（`world.characters`）がまだ空で、主が引けない（実機）。
        主まで条件に入れると、事務所で保存したセーブを読んだときにボタンが出なかった。
        """
        return ui.facility_type_of(env.current_facility(app)) == office.OFFICE_FACILITY_TYPE

    def broker_here(app):
        """いま居る裏の事務所の `(主の id, 主)`。事務所でなければ None。"""
        facility = env.current_facility(app)
        if ui.facility_type_of(facility) != office.OFFICE_FACILITY_TYPE:
            return None
        owner_id, broker = ui.facility_owner(app, facility)
        if broker is None or not isinstance(getattr(broker, "inventory", None), dict):
            return None
        return owner_id, broker

    def holds_stolen(app):
        inventory = getattr(getattr(app, "player", None), "inventory", None)
        if not isinstance(inventory, dict):
            return False
        return any(env.stolen_entry(app, item) is not None for item in list(inventory.values()))

    def clear_bought(app):
        """主の持ち物から、窓を開く前に無かった品（売った盗品）を外す。控えの `fence` も消す。

        主が引けないとき（ロードの途中は人物がまだ空）は、控えを残して次の組み直しに回す。
        先に控えを捨てると、売った品が主の持ち物に残り続ける。
        """
        end_haggle(app)
        env.fence.update(broker=None, opening=False)
        playthrough = worlds.playthrough(app)
        with worlds.lock:
            record = worlds.load(playthrough).get("fence")
        if not isinstance(record, dict):
            if record is not None:
                with worlds.lock:
                    worlds.load(playthrough).pop("fence", None)
                    worlds.save(playthrough)
            return
        broker = ui.character_of(app, str(record.get("broker")))
        inventory = getattr(broker, "inventory", None)
        if not isinstance(inventory, dict):
            return              # 人物がまだ揃っていない。控えを残す
        with worlds.lock:
            worlds.load(playthrough).pop("fence", None)
            worlds.save(playthrough)
        keep = {str(key) for key in record.get("keep") or []}
        gone = [key for key in list(inventory) if str(key) not in keep]
        names = [getattr(inventory.pop(key), "name", None) for key in gone]
        write("fence: closed; cleared {} item(s) from {!r}: {}".format(
            len(gone), getattr(broker, "name", None), names))

    def on_refresh(app, buttons):
        """窓が閉じていれば、売った品を主の持ち物から片付ける（閉じる前にゲームが落ちた回の控えも）。"""
        if env.fence.get("opening") and not in_office(app):
            env.fence["opening"] = False        # 窓が開かないまま事務所を離れた（開く処理が途中で落ちた回）
        if not window_open(app) and not env.fence.get("opening"):
            with worlds.lock:
                pending = worlds.load(worlds.playthrough(app)).get("fence")
            if env.fence.get("broker") or pending is not None:
                clear_bought(app)

    def offer(app, view):
        """事務所の最初の画面に「盗品を売る」を出す（「出る」の手前）。"""
        if not common.is_facility_screen(view.buttons) or getattr(app, "in_conversation", False):
            return None         # 施設の最初の画面だけ（入ったときの話しかけの選択肢には足さない。実機）
        if not cfg.FENCE_ENABLED or not in_office(app) or env.underworld_banned(app):
            return None
        if not holds_stolen(app):
            return None
        return [choices.Choice(t(LABEL), place=choices.before(common.FACILITY_MARK), on_press=press)]

    class FencePhase(object):
        """自前のフェーズ。ゲームの店（`ShoppingStartManagerRemake`）と同じく `process_choice` を通して開く。

        `process_choice` の待機表示で、開いていた右の欄が閉じる（GAME.md §2.2）。
        通さずに開くと、事務所の選択肢で開いていた右の欄が、売った後の塗り直しで窓の上に戻った（実機）。
        値段を付けるのはこのスレッド、窓を開くのはメインスレッド（ゲームの店と同じ分け方）。
        """

        def __init__(self, app, broker_id):
            self.app = app
            self.broker_id = broker_id

        def execute(self, choice_text):
            app = self.app
            broker = ui.character_of(app, self.broker_id)
            player = getattr(app, "player", None)
            try:
                app.normalize_shop_inventory_prices(broker, player)
            except Exception:
                ctx.log_exc("crime incentive: cannot price the goods for the fence")
            try:
                screen.say(app, t(OPEN_TEXT, broker=getattr(broker, "name", None) or t(BROKER_FALLBACK),
                                  rate=rate_label(outlaw_rules.fence_pct(
                                      cfg.FENCE_PCT, outlaw_rules.along(env, app), cfg))))
                # ゲームのマネージャと同じく、終わりに選択肢を組み直す合図を出す。出さないと画面へ塗る一覧
                # （`to_display_buttons`）が絞る前の6つのまま残り、売った後の塗り直しで右の欄に「出る」「会話する」が出た（実機）。
                screen.refresh(app)
            finally:
                # 開くのに失敗しても `open_window` が `opening` を下ろして片付ける。下ろさないとどの店でも売り買いが止まる
                screen.schedule(lambda: open_window(app, self.broker_id))

    def open_window(app, broker_id):
        broker = ui.character_of(app, broker_id)
        try:
            app.toggle_twin_inventory_window(broker, getattr(app, "player", None), t(WINDOW_LABEL), WINDOW_SITUATION)
        except Exception:
            ctx.log_exc("crime incentive: cannot open the fence")
            env.fence["opening"] = False
            clear_bought(app)
            restore_choices(app)
            return
        if twin_windows.is_open(app):
            opened(app)
        else:
            write("fence: waiting for the window to show")      # `405_` が分類を待っている。続きは `shown`

    def opened(app):
        """窓が見えた。ここから「閉じた」を見始め、入力欄を値切りへ向ける。"""
        if not env.fence.get("broker") or not env.fence.get("opening"):
            return
        env.fence["opening"] = False
        write("fence: opened with {!r} ({})".format(
            getattr(ui.character_of(app, env.fence["broker"]), "name", None), env.fence["broker"]))
        allow_haggle(app)

    def shown(call):
        """2列の画面が見えた（ローダの窓口 `twin_windows.SHOWN`）。盗品買取商の窓なら `opened`。"""
        if call.situation == WINDOW_SITUATION and call.label_text == t(WINDOW_LABEL):
            opened(call.app)

    def spec_name(spec):
        data = ui.spec_data(spec)
        return data.get("cls_name") if isinstance(data, dict) else None

    def allow_haggle(app):
        """入力欄を値切りへ向ける。開く前の行き先は控えに持ち、閉じたら `end_haggle` で戻す。"""
        current = getattr(app, INPUT_SPEC_ATTR, None)
        if spec_name(current) == NEGOTIATE_CLS:
            return
        spec_cls = ui.cls_of("PhaseSpec")
        try:
            spec = spec_cls(NEGOTIATE_CLS, []) if spec_cls is not None else None
        except Exception:
            ctx.log_exc("crime incentive: cannot make the haggling spec for the fence")
            spec = None
        if spec is None:
            write("WARN fence: no haggling at the fence (PhaseSpec unavailable)")
            return
        env.fence["input"] = current
        setattr(app, INPUT_BACKUP_ATTR, current)
        setattr(app, INPUT_SPEC_ATTR, spec)

    def end_haggle(app):
        """入力欄を開く前の行き先へ戻す（値切りのままなら）。"""
        before = env.fence.pop("input", None)
        if before is not None and spec_name(getattr(app, INPUT_SPEC_ATTR, None)) == NEGOTIATE_CLS:
            setattr(app, INPUT_SPEC_ATTR, before)

    def restore_choices(app):
        """事務所の選択肢に戻す（ゲーム自身の `set_buttons_to_normal`。選択肢を組み直す合図で 336 のボタンも付き直る）。"""
        normal = getattr(app, "set_buttons_to_normal", None)
        if callable(normal):
            normal()
        else:
            choices.repaint(app)

    def press(app):
        found = broker_here(app)
        if found is None or getattr(app, "player", None) is None or getattr(app, "in_conversation", False):
            write("WARN fence: no broker here or in a conversation ({})".format(
                getattr(app, "in_conversation", None)))
            choices.repaint(app)
            return None
        broker_id, broker = found
        playthrough = worlds.playthrough(app)
        with worlds.lock:
            bucket = worlds.load(playthrough)
            bucket["fence"] = {"broker": broker_id, "keep": [str(key) for key in broker.inventory]}
            worlds.save(playthrough)
        env.fence.update(broker=broker_id, opening=True)
        # 窓を開いている間は「出る」「会話する」（と、組み直しで付く「盗品を売る」）だけにする。
        # 事務所の選択肢は左の4つに収まらず、塗り直すと右の欄が窓の上に開く（GAME.md §2.2）。
        # 閉じたら `restore_choices` で事務所の選択肢に戻す（ゲームの後始末は、この開き方では選択肢を戻さなかった。実機）。
        app.buttons = [entry for entry in choices.game_buttons(app)
                       if ui.spec_cls_name(entry) in KEEP_WHILE_OPEN]
        app.buttons_backup_for_shopping = list(app.buttons)
        if not screen.start_phase(app, FencePhase(app, broker_id), t(LABEL)):
            env.fence["opening"] = False
            clear_bought(app)
            restore_choices(app)
        return None

    @ctx.wrap("__main__:InstantaleApp.on_close_window", required=False, safe=True)
    def on_close_window(orig, self, *args, **kwargs):
        """窓の後始末（外側を押したとき・HUD の `on_backdrop_callback`）。盗品買取商の窓なら、主の持ち物を片付ける。

        選択肢の組み直しの合図だけに頼ると、閉じても片付かない回があった（会話の画面の上で閉じた回。実機）。
        """
        result = orig(self, *args, **kwargs)
        after_close(self)
        return result

    def turnoff_window_visibility(call):
        """窓を消した（外側を押した）。ゲームの後始末の後のフレームで、上と同じ片付けをする（ローダの窓口 `twin_windows.BACKDROP`）。

        HUD は作られたときの `on_close_window` を `on_backdrop_callback` に握るので、注入より前に作られた HUD では
        上の包みを通らなかった（閉じても選択肢が絞ったまま・入力欄が値切りのまま。2026-11-03 の実機）。
        """
        if env.fence.get("broker") and not env.fence.get("opening"):
            app = call.app
            if app is not None:
                screen.schedule(lambda: after_close(app))

    twin_windows.on(env.owner + ":fence", ctx, (twin_windows.BACKDROP,), after=turnoff_window_visibility,
                    write=write)
    twin_windows.on(env.owner + ":fence", ctx, (twin_windows.SHOWN,), after=shown, write=write)

    def after_close(app):
        """盗品買取商の窓が閉じていれば、主の持ち物を片付けて事務所の選択肢へ戻す（入力欄も `clear_bought` が戻す）。"""
        if not env.fence.get("broker") or env.fence.get("opening") or window_open(app):
            return
        try:
            clear_bought(app)
        except Exception:
            ctx.log_exc("crime incentive: cannot clear the fence")
        restore_choices(app)

    @ctx.wrap("scripts.hud.new_hud:InventoryItem.buy_item", required=False, safe=True)
    def buy_item(orig, self, *args, **kwargs):
        """盗品買取商の窓では、主の棚から買わせない。"""
        broker_id = env.fence.get("broker")
        if not broker_id:
            return orig(self, *args, **kwargs)
        app = ui.find_app()
        cancel = getattr(self, "cancel_trade_confirmation", None)
        if callable(cancel):
            try:
                cancel()
            except Exception:
                ctx.log_exc("crime incentive: cannot cancel the purchase at the fence")
        write("fence: refused a purchase of {!r}".format(getattr(getattr(self, "item_instance", None), "name", None)))
        broker = getattr(ui.character_of(app, broker_id), "name", None) if app is not None else None
        screen.say(app, t(NO_BUY_TEXT, broker=broker or t(BROKER_FALLBACK)))
        return None

    env.on_refresh(on_refresh)
    env.on_offer(offer)
    env.on_labels(lambda app: (LABEL,))
