# -*- coding: utf-8 -*-
"""修正: ゲーム本体の細かい不具合をまとめて直す。

ここに入れるのは、次を全部満たす修正だけ。

- ゲーム本体の明らかな不具合で、直しても遊び方が変わらない
- 設定が要らない（いつも効かせる）
- 小さく、1ファイルで閉じている
- 他の MOD がフォルダの名前で頼っていない

1つの不具合が1ファイルで、どれも `apply(ctx)` を持つ。原因と直し方はそのファイルに書く。
足すときは `FIXES` に1行足す。

1件ずつ囲んで当てるので、1つが失敗しても残りは効く。
ゲーム本体が直したら、その行の `retired` に取り込まれた版（`"main_027"` など）を書く。
その修正だけ当てなくなる（MOD ごとの `"superseded"` に当たる。TECH.md §3.2.5）。
"""
from . import (busy_dots, enemy_panel, epilogue_screen, facility_numbering, injury_after_load, list_back_button,
               missing_portrait, shop_shelf, story_quest_kind, world_alias, world_list)

#: 当てる順の (ログに出す名前, モジュール, ゲーム本体が取り込んだ版。まだなら None)。
FIXES = (
    ("busy dots", busy_dots, None),                     # 元の 140_fix_busy_dots_speed
    ("enemy panel", enemy_panel, None),                 # 元の 148_fix_enemy_panel_crash
    ("injury after load", injury_after_load, None),     # 元の 149_fix_injury_after_load
    ("facility numbering", facility_numbering, None),
    ("shop shelf", shop_shelf, None),
    ("world list", world_list, None),
    ("world alias", world_alias, None),
    ("epilogue screen", epilogue_screen, None),
    ("missing portrait", missing_portrait, None),
    ("story quest kind", story_quest_kind, None),
    ("list back button", list_back_button, None),
)


def apply_all(ctx, fixes):
    """修正を1件ずつ当てる。`(当てた名前, 取り込み済みの名前, 失敗した名前)` を返す。"""
    applied, retired, failed = [], [], []
    for name, module, version in fixes:
        if version:
            retired.append("{} ({})".format(name, version))
            continue
        try:
            module.apply(ctx)
        except Exception:
            ctx.log_exc("small bugs: cannot apply {}".format(name))
            failed.append(name)
        else:
            applied.append(name)
    return applied, retired, failed


def apply(ctx):
    applied, retired, failed = apply_all(ctx, FIXES)
    ctx.log("small bugs: applied {}{}{}".format(
        ", ".join(applied) or "none",
        "; fixed in the game: " + ", ".join(retired) if retired else "",
        "; FAILED: " + ", ".join(failed) if failed else ""),
        level="WARN" if failed else "INFO")
