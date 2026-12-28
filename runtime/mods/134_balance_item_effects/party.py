# -*- coding: utf-8 -*-
"""回復アイテムを使う相手に、同行中の仲間を選べるようにする。

品の右クリックの「消費」の下に「仲間」を足し（`menu.py`）、押すと横に「〇〇に使う」を並べる。
ここは相手を選んでゲームの「消費」を呼ぶところまで。効き目は `balance_item_effects.py` の `consume_item` が付ける。

品を減らす・セルを空ける・保存する・戦闘の手番を進める手順は、ゲームの「消費」が持っている。
写しを作らず、使う相手だけを控えて `ItemPopupMenu.on_consume_item` を呼ぶ。
`Item.consume` を直接呼ぶと、文が出るだけで品が減らない（VERIFICATION.md §3.51）。

選んだ相手は `take` で1回だけ渡す。
使われずに残ると、次に自分で飲んだ品が仲間に効くので、自分で「消費」を押したとき・`EXPIRE` 秒を過ぎたとき・
ロードとタイトルで消す。
"""
import time

from instantale_modloader import i18n, items, ui

from . import healing, menu

t = i18n.translator(__file__)

#: 押してからゲームの処理が始まるまで待つ秒数。過ぎた相手は渡さない。
EXPIRE = 10.0

TEXTS = {
    "ally": i18n.mark("仲間"),
    "use_on": i18n.mark("{name}に使う"),
}


def companions(app):
    """使う相手に選べる仲間 `[(id, 人物)]`（一覧の順）。倒れた者と逃げた者はゲームが一覧から外している。"""
    found = []
    for member_id in ui.party_member_ids(app):
        member = ui.character_of(app, member_id)
        if member is not None and (healing.num(getattr(member, "current_hp", 1)) or 0) > 0:
            found.append((member_id, member))
    return found


def held_by_player(app, item):
    bag = items.inventory_of(getattr(app, "player", None)) or {}
    return any(one is item for one in bag.values())


class Party(object):
    """`prepare(item)` は使う前に品を作り直す。`busy(item)` は、その品がいま使われている途中か。

    使われている途中の品は、消えるまで1秒ほど持ち物に残る（GAME.md §2.13.2）。その間は選ばせない。
    """

    def __init__(self, ctx, note, prepare, busy):
        self.note, self.prepare, self.busy = note, prepare, busy
        self.screen = ui.Screen(ctx, note, tag="use item on party")
        self.picked = {}        # {id(品): (品, 相手, 選んだ時刻)}。品も持つのは、id の使い回しを防ぐため
        self.pressing = []      # 仲間に使うために、ここから「消費」を呼んでいる品
        self.side = menu.Menu(self.screen, lambda: t(TEXTS["ally"]), self.choices)

        chooser = self

        # どちらも required=False。ゲームの更新で名前が変わっても、止まるのは「仲間」だけで、品の効き目は残す
        @ctx.wrap("scripts.hud.new_hud:InventoryItem.show_popup_menu", required=False, safe=True)
        def show_popup_menu(orig, self, *args, **kwargs):
            """品の右クリック。popup の位置が決まる次のフレームで「仲間」を足す。"""
            result = orig(self, *args, **kwargs)
            chooser.screen.schedule(lambda: chooser.side.decorate(self))
            return result

        @ctx.wrap("scripts.hud.new_hud:ItemPopupMenu.on_consume_item", required=False, safe=True)
        def on_consume_item(orig, self, *args, **kwargs):
            """自分で「消費」を押したら、残っている相手を消す。"""
            item = items.unwrap(getattr(self, "item", None))
            if not any(one is item for one in chooser.pressing):
                chooser.picked.pop(id(item), None)
            return orig(self, *args, **kwargs)

    def usable(self, app, item):
        """仲間に使える品か。注入し直した後に残った前の popup では偽。

        効き目を付けるのは新しい世代の `consume_item` で、こちらの `picked` を読まない。通すと主人公に効く。
        """
        return (app is not None and not self.screen.ctx.superseded() and healing.kind_of(item) is not None
                and not self.busy(item) and held_by_player(app, item))

    def choices(self, widget):
        app, item = ui.find_app(), items.unwrap(widget)
        if not self.usable(app, item):
            return []
        return [(t(TEXTS["use_on"], name=ui.character_name(app, member_id, fallback=str(getattr(member, "name", "?")))),
                 lambda member_id=member_id: self.use_on(widget, member_id))
                for member_id, member in companions(app)]

    def use_on(self, widget, member_id):
        """仲間を選んで押したとき（メインスレッド）。"""
        app, item, popup = ui.find_app(), items.unwrap(widget), getattr(widget, "popup_menu", None)
        member = dict(companions(app)).get(member_id) if app is not None else None
        if member is None or popup is None or not self.usable(app, item):
            self.note("use_on skipped: {!r} on {} (no longer there)".format(getattr(item, "name", "?"), member_id))
            return
        # ゲームは押した時点の `疲労負荷` で使えるかを決める。`consume_item` での作り直しでは間に合わない
        self.prepare(item)
        self.picked[id(item)] = (item, member, time.time())
        self.pressing.append(item)
        try:
            popup.on_consume_item(popup.use_button)
        except Exception:
            self.picked.pop(id(item), None)
            raise
        finally:
            self.pressing.remove(item)

    def take(self, item):
        """選ばれた相手を1回だけ渡す。選ばれていなければ None（持ち主が使う）。別スレッドから呼ばれる。"""
        _item, member, at = self.picked.pop(id(item), (None, None, 0.0))
        return member if time.time() - at <= EXPIRE else None

    def drop(self, _call=None):
        """ロード・新規開始・タイトル。前の周回の相手を残さない。"""
        self.side.close()
        self.picked.clear()
