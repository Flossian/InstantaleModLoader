# -*- coding: utf-8 -*-
"""修正: 身分のエピローグを見終えた後、同じ起動で次の人生を始めても、前の主人公の画面が残らない。

## 原因（GAME.md §2.37、VERIFICATION.md §3.92）

遊ぶ画面（ScreenManager の `hud`）は、人生を始めるか読み込むたびに新しく作られて足される。
ゲームオーバーの画面とタイトルへ戻る操作は、戻るときに古い `hud` を外す。
エピローグの画面の「終わる」は外さないので、次の人生では同じ名前の画面が2つになる。
ScreenManager は名前で先に見つかったほうを出すので、前の主人公の画面が前に出たままになる。

## 直し方

人生を始める処理と読み込みの手前で、いま出ていない古い `hud` を外す。
「終わる」の押下はゲームの起動時に結ばれていて、後から包んでも届かない。
"""

from instantale_modloader import loads, ui

OWNER = "152_fix_small_bugs:epilogue_screen"
LOG_BASENAME = "epilogue_screen.log"

#: 遊ぶ画面の、ゲームの ScreenManager での名前。
PLAY_SCREEN = "hud"


def drop_old_screens(app):
    """出ていない古い遊ぶ画面を外し、外した数を返す。遊ぶ画面が出ている間は触らない。"""
    root = getattr(app, "root", None)
    if root is None or ui.screen_name(app) in (None, PLAY_SCREEN):
        return 0
    old = [screen for screen in list(getattr(root, "screens", None) or ()) if screen.name == PLAY_SCREEN]
    for screen in old:
        root.remove_widget(screen)
    return len(old)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)

    def before(*_args, **_kwargs):
        count = drop_old_screens(ui.find_app())
        if count:
            write("removed {} old play screen(s) before the new life".format(count))

    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), before=before, write=write)
