# -*- coding: utf-8 -*-
"""仲間のステータスの画面と、仲間のカードを押したときのメニュー。遊び方は DOC.md。

このファイルは設定を持ち、3つの部分を組み込む。

    status.py   ステータスの画面（中身は sheet.py、描くのは window.py）
    wardrobe.py 衣装の切り替え（選ぶ段は window.py）
    card.py     仲間のカードのメニューと「様子を見る」（画面は menu.py、文とプロンプトは watching.py）
"""
import sys

from . import card, status, wardrobe

# ---- 設定（既定値は mod.json の "settings" と一致させること）------------------
CARD_MENU = True               # 仲間のカードを押したらメニューを出す
SHOW_PORTRAIT = True           # メニューに立ち絵を出す
DESCRIBE = True                # 様子を文章で描く
SHOW_OTHER_BUTTONS = False     # 様子を見ている間に、ほかのボタンも出す
SHOW_STORY = True              # 性格と経歴を出す
SHOW_HIDDEN = False            # 外見・口調・攻撃力・魔力・防御力を出す

OWNER = "415_companions_status"
LOG_BASENAME = "companions_status.log"


def apply(ctx):
    cfg, write = sys.modules[__name__], ctx.logger(LOG_BASENAME)
    status.install(ctx, cfg, write, wardrobe.Wardrobe(ctx, OWNER, write))
    if CARD_MENU:
        card.install(ctx, cfg, write)
    ctx.log("companions status: installed (card menu {})".format("on" if CARD_MENU else "off"))
