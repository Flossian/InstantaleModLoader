# -*- coding: utf-8 -*-
"""キャラクターシートの立ち絵の下に出す、主人公の衣装を選ぶ段。

- 段の見た目と動きは、仲間のステータスの画面と同じ（`window.picker`）。衣装を置いていなければ何も出さない
- 置き場所は、立ち絵の左右の中央で、足元にある仲間欄のすぐ上。`121_` が広げるのは左の枠だけなので、有無によらず同じ場所に出る
- 同じ高さに出る `113_`・`116_`・`122_` のアイコンは、シートの間は外れている。`116_` が広げた仲間欄も元の高さに戻っている
"""
from instantale_modloader import frames, hud as hud_window, outfits, panels, state as loader_state, ui

from . import wardrobe, window

STORE_ATTR = "_instantale_player_outfit"
#: 段に付けるマーク（ほかの MOD が、MOD の足した部品と見分ける）。
MARK_ATTR = ui.MOD_WIDGET_PREFIX + "player_outfit"

PORTRAIT = "character_image_right"
#: 仲間欄の上端との間。
GAP = 4.0


def _party_rect(hud):
    """仲間欄の矩形。無ければ None。"""
    cells = frames.attr(hud, outfits.PARTY_CELLS, None)
    cell = cells[0] if isinstance(cells, (list, tuple)) and cells else None
    return ui.rect_of(frames.attr(cell, "parent", None))


def _shows_player(app, hud):
    """キャラクターシートに主人公の立ち絵が出ているか。"""
    image = frames.attr(hud, PORTRAIT, None)
    opacity = frames.attr(image, "opacity", 0)
    folder = wardrobe.folder_of(wardrobe.person(app, wardrobe.PLAYER))
    return frames.is_number(opacity) and opacity > 0 and folder is not None \
        and outfits.owns(frames.attr(image, "source", None), folder)


def install(ctx, owner, write, closet):
    """`closet` は衣装の控え（`wardrobe.Wardrobe`）。"""
    schedule = ui.scheduler(ctx, "player outfit")
    store = loader_state.process_store(STORE_ATTR, {"row": None, "binds": [], "look": None})

    def take_off():
        row, store["row"], store["look"] = store["row"], None, None
        parent = frames.attr(row, "parent", None)
        if parent is not None:
            panels.hide_tip()
            parent.remove_widget(row)

    def wear(name):
        closet.wear(ui.find_app(), wardrobe.PLAYER, name)
        refresh()

    def refresh():
        """今の画面に合わせて、段を出す・描き直す・外す。"""
        app = ui.find_app()
        hud = ui.find_hud(app) if app is not None else None
        rect = _party_rect(hud) if hud is not None else None
        image = ui.rect_of(frames.attr(hud, PORTRAIT, None))
        look = closet.look(app, wardrobe.PLAYER) if rect and image and _shows_player(app, hud) else None
        if look is None:
            take_off()
            return
        center = image[0] + image[2] / 2.0
        shown = (look, rect, center, id(hud))
        if store["row"] is not None and store["look"] == shown:
            return
        take_off()
        kit = panels.Kit(app)
        kit.base *= window.TEXT_SCALE
        row = window.picker(kit, look, wear, frame=True)
        setattr(row, MARK_ATTR, True)
        row.size_hint = (None, None)
        row.width = rect[2]
        row.pos = (center - rect[2] / 2.0, rect[1] + rect[3] + ui.upx(GAP))
        ui.overlay_host(hud).add_widget(row)
        store["row"], store["look"] = row, shown

    def changed(*_args):
        """立ち絵か仲間欄が変わった。"""
        schedule(refresh)

    def follow(hud):
        """立ち絵と仲間欄の変化を見張る。前に結んだもの（前の注入・前の画面）は外す。"""
        for widget, events, fn in store["binds"]:
            widget.unbind(**{name: fn for name in events})
        store["binds"] = []
        cells = frames.attr(hud, outfits.PARTY_CELLS, None)
        panel = frames.attr(cells[0], "parent", None) if isinstance(cells, (list, tuple)) and cells else None
        for widget, events in ((frames.attr(hud, PORTRAIT, None), ("opacity", "source", "pos", "size")), (panel, ("pos", "size"))):
            if widget is not None:
                widget.bind(**{name: changed for name in events})
                store["binds"].append((widget, events, changed))

    def toggled(call):
        """シートを開け閉めした後。衣装の絵を足していれば、ここで読み直す。"""
        follow(call.obj)
        refresh()

    def renew():
        """前の注入が足した段と見張りを、今の注入のものに替える。"""
        take_off()
        app = ui.find_app()
        hud = ui.find_hud(app) if app is not None else None
        if hud is not None:
            follow(hud)
            refresh()

    schedule(renew)      # 適用はメインスレッドの外で走り、そこで部品を外すと Kivy が例外を出す
    hud_window.on(owner, ctx, (hud_window.SHEET,), after=toggled, write=write)
