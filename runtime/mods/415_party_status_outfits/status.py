# -*- coding: utf-8 -*-
"""話しかけずに、仲間のステータスを見る画面。替えられるのは衣装（`wardrobe.py`）だけで、セーブには何も書かない。

入口は2つ。左下の MOD 用のボタンの一覧（`hudicons`）と、仲間のカードのメニュー（`card.py`。窓口 `companions` の `STATUS`）。
中身は `sheet.py` が集め、`window.py` が描く。
装備の「インベントリ」は、アイテムの受け渡し（`402_`。窓口 `companions` の `TRANSFER`）と
装備欄（`333_`）の両方があるときだけ出す。
"""
import os

from instantale_modloader import companions, equipment, hudicons, i18n, panels, state as loader_state, ui

from . import sheet, window

t = i18n.translator(__file__)

STORE_ATTR = "_instantale_party_status_outfits"
ICON_KEY, ICON_ORDER = "party_status_outfits", 8
ICON_FILES = ("icon_party.png", "icon_party_hover.png", "icon_party_click.png")
ICON_LABEL = i18n.mark("仲間のステータス")


def ready(app):
    """画面を開けるか。仲間が居て、戦闘中でない。"""
    return app is not None and bool(sheet.members(app)) and not ui.in_battle(app)


def can_trade(app, npc_id):
    """「インベントリ」を出すか。"""
    return bool(equipment.source_of(equipment.TOGGLE)) and companions.available(companions.TRANSFER, app, npc_id)


def install(ctx, cfg, write, closet):
    """`closet` は衣装の控え（`wardrobe.Wardrobe`）。`cfg` は設定と `OWNER` を持つモジュール（`party_status_outfits.py`）。設定はその場で読む。"""
    schedule = ui.scheduler(ctx, "companions status")
    view = panels.Toggle(loader_state.process_store(STORE_ATTR, {"view": None}),
                         log_exc=lambda text: ctx.log_exc("companions status: " + text))

    def trade(app, npc_id):
        """画面を閉じて、その仲間との受け渡しを開く。"""
        view.close()
        write("items: {} {}".format(npc_id, "opened" if companions.show(companions.TRANSFER, app, npc_id) else "not opened"))

    def show(app, npc_id=None):
        """`npc_id` の仲間（省くと先頭）を選んだ形で開く。開けたら真。"""
        ids = sheet.members(app)
        chosen = str(npc_id) if npc_id is not None and str(npc_id) in ids else ids[0]

        def read(one):
            return dict(sheet.read(app, one, story=cfg.SHOW_STORY, hidden=cfg.SHOW_HIDDEN), outfit=closet.look(app, one))

        def opener(app, on_dismiss):
            return window.open_window(
                app, ids, chosen, read, on_wear=lambda one, name: closet.wear(app, one, name),
                on_dismiss=on_dismiss, can_trade=lambda one: can_trade(app, one),
                on_trade=lambda one: schedule(lambda: trade(app, one)),
                log_exc=lambda text: ctx.log_exc("companions status: " + text))

        opened = view.open(app, opener) is not None
        write("sheet: {} of {} {}".format(chosen, len(ids), "opened" if opened else "not opened"))
        return opened

    def press(app):
        if not view.close() and ready(app):
            show(app)

    hudicons.add(ctx, ICON_KEY, press, images=tuple(os.path.join(ctx.mod_dir, name) for name in ICON_FILES),
                 order=ICON_ORDER, label=lambda: t(ICON_LABEL), visible=ready, write=write)
    companions.provide(companions.STATUS, cfg.OWNER, ctx, show,
                       lambda app, npc_id: ready(app) and str(npc_id) in sheet.members(app))
