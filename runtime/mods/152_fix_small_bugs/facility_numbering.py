# -*- coding: utf-8 -*-
"""修正: 遊んでいる最中に依頼のダンジョンができると、施設の採番カウンタが進まない。

## 原因（GAME.md §2.28、VERIFICATION.md §3.153）

ゲームは施設の id をセーブの `index['facility']` から連番で振る。
街の初期依頼のダンジョンではカウンタも進むが、遊んでいる最中に作る `World.generate_quest_area` は、
`area` と `node` だけを進めて `facility` を進めない。
次のダンジョンも同じ番号から始まり、別々のダンジョンの施設が同じ id を持つ。

## 直し方

できたダンジョン（返り値の辞書）の施設の最大の id の次まで、カウンタを進める。
作る前にも、セーブに在る施設の最大の id の次まで進める。
この修正より前に作られたダンジョンのぶんの遅れが、ここで追いつく。

既に重なっている id は振り直さない（道・居場所・入口が id で施設を指している）。
"""
from instantale_modloader import ids, ui

LOG_BASENAME = "facility_numbering.log"

TARGET = "__main__:World.generate_quest_area"
KIND = "facility"


def facility_numbers(area):
    """エリアの素データに在る施設の番号の集合。数字でない id（MOD の施設）は入れない。"""
    found = set()
    nodes = area.get("nodes") if isinstance(area, dict) else None
    for node in (nodes.values() if isinstance(nodes, dict) else ()):
        facilities = node.get("facilities") if isinstance(node, dict) else None
        for key in (facilities if isinstance(facilities, dict) else ()):
            if str(key).isdecimal():
                found.add(int(key))
    return found


def catch_up(app, numbers, write=None):
    """カウンタを `numbers` の最大の次まで進める。進めた場所の並びを返す（戻しはしない）。"""
    if app is None or not numbers:
        return []
    return ids.advance(app, KIND, max(numbers), write)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)

    @ctx.wrap(TARGET, required=False)
    def generate_quest_area(orig, self, *args, **kwargs):
        try:
            app = ui.find_app()
            catch_up(app, ids.existing(app, KIND), write)
        except Exception:
            ctx.log_exc("facility numbering: cannot catch up before a dungeon")
        area = orig(self, *args, **kwargs)
        try:
            catch_up(ui.find_app(), facility_numbers(area), write)
        except Exception:
            ctx.log_exc("facility numbering: cannot advance the counter after a dungeon")
        return area
