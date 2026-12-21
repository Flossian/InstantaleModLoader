# -*- coding: utf-8 -*-
r"""依頼中と戦闘中は、用意した戦闘服の絵に替える（DOC.md）。

人物のフォルダの下の `battlecostume\` に置いた立ち絵・顔の絵・表情を、依頼中と戦闘中だけ見せる。
絵は遊ぶ側が置く。この MOD は描かない。

    服装の答え     ローダの連携 API `outfits` に、依頼中か戦闘中なら `battlecostume` と答える関数を登録する
    絵を載せる入口 ゲームが会話の立ち絵・キャラクターシート・仲間欄に絵を載せた直後に、同じ呼び出しの中で
                   部品の絵を今の服装のものに替える（`outfits.dress`）。
                   仲間欄は `update_party_display`（仲間の一覧が変わったときに走る）だけを包む。
                   ゲームが 0.1 秒ごとに呼ぶ `update_party_member` は包まない
    切り替わり     依頼の開始・終了・放棄、戦闘の開始・終了、ロードの後に、見えている部品を塗り直す

- 表情（`347_`・`404_`）は `expressions.show` が `outfits` を通して服装の表情を引く。この MOD は表情を扱わない
- ゲームの人物のデータ（`image_src`）は書き換えない。替えるのは画面の部品の絵だけ
- 画面の部品を周期的に調べない。替えるのは上の入口と切り替わりの時だけ
"""
import os
import threading

from instantale_modloader import battles, expressions, frames, loads, outfits, quest_ends, ui

LOG_BASENAME = "quest_outfit_portraits.log"

#: 連携 API に名乗る名前（ctx.mod_name が無いときの予備）。
OWNER = "413_quest_outfit_portraits"

#: 戦闘服のフォルダ名（人物のフォルダの下）。
OUTFIT = "battlecostume"

#: ゲームが絵を載せる入口。
IMAGE_TARGET = "__main__:InstantaleApp.update_character_image"
SHEET_TARGET = "__main__:InstantaleApp.toggle_character_sheet_window"
PARTY_TARGET = "scripts.hud.new_hud:InstanTaleHUD.update_party_display"

#: 依頼の開始（終了と放棄はローダの連携 API `quest_ends`）。
QUEST_START_TARGET = "__main__:QuestStartManager.start_quest"

#: 立ち絵の部品（HUD の属性。GAME.md §2.5）と、仲間欄の枠の並び（GAME.md §2.6）。
PORTRAIT_WIDGETS = ("character_image", "character_image_right")
PARTY_CELLS = "party_cells"

#: この MOD の元になった MOD（`quest_costume_portraits`）が `expressions.show` に付ける印。
#: 両方が有効だと、表情の引き先が元の MOD の決まりに戻る（DOC.md「困ったとき」）。
FORMER_MARKS = ("_instantale_quest_costume_show", "_mod633_quest_costume_show", "_mod348_quest_costume_show")


def former_loaded():
    """元になった MOD が `expressions.show` を差し替えているか。"""
    return any(getattr(expressions.show, mark, False) for mark in FORMER_MARKS)


def in_quest_or_battle(app):
    """依頼中か戦闘中か。

    戦闘の旗は、敵が居るときだけ戦闘と数える。ゲームは戦闘が終わっても旗を残す経路を持っていて、
    そのとき敵（`current_enemy_dict`）は空になっている（GAME.md §2.10）。旗は下ろさない（`107_` の仕事）。
    """
    if app is None:
        return False
    if ui.current_quest_id(app) is not None:
        return True
    if not ui.battle_flags(app):
        return False
    enemies = frames.attr(app, "current_enemy_dict", None)
    return isinstance(enemies, dict) and bool(enemies)


def images_in(widget, limit=64):
    """部品とその下の、絵（`source`）を持つ部品。"""
    found, pending, seen = [], [widget], set()
    while pending and len(seen) < limit:
        node = pending.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(frames.attr(node, "source", None), str):
            found.append(node)
        children = frames.attr(node, "children", None)
        if isinstance(children, (list, tuple)):
            pending.extend(children)
    return found


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, tag="outfits:")
    owner = ctx.mod_name or OWNER
    schedule = ui.scheduler(ctx, "quest outfit portraits")
    worn = {}
    warned = []

    def warn_former():
        """元になった MOD も有効なら、1回だけ知らせる（読み込みの順によっては apply() の後で付く）。"""
        if warned or not former_loaded():
            return
        warned.append(True)
        message = ("quest_costume_portraits is also enabled; it takes over the expressions of outfits. "
                   "Remove it and keep only this mod")
        write("WARN: " + message)
        ctx.log("{}: {}".format(owner, message), level="WARN")

    def choose(app, character_folder):
        return OUTFIT if in_quest_or_battle(app) else None

    outfits.offer(owner, ctx, choose)

    def note(path):
        """替えた絵から、人物の服装が変わったときだけログに書く。"""
        got = outfits.parse(path)
        if got is None:
            return
        key, outfit = os.path.normcase(got[0]), got[1]
        if key not in worn and outfit is None:
            worn[key] = None            # まだ着替えていない人物の、ふだんの絵の読み直し
            return
        if key in worn and worn[key] == outfit:
            return
        if len(worn) > 256:
            worn.clear()
        worn[key] = outfit
        write("{}: {}".format(os.path.basename(got[0]), "outfit " + outfit if outfit else "usual clothes"))

    def dress(names=PORTRAIT_WIDGETS, party=True):
        """見えている人物の絵を今の服装のものに替える。メインスレッドで呼ぶ。"""
        if ctx.superseded():
            return
        warn_former()
        app = ui.find_app()
        hud = ui.find_hud(app) if app is not None else None
        if hud is None:
            return
        widgets = [frames.attr(hud, name, None) for name in names]
        if party:
            cells = frames.attr(hud, PARTY_CELLS, None)
            for cell in cells if isinstance(cells, (list, tuple)) else ():
                widgets.extend(images_in(cell))
        for widget in widgets:
            shown = outfits.dress(widget, app)
            if shown:
                note(shown)

    def on_main(fn):
        """メインスレッドならその場で、違えば次のフレームで。"""
        if threading.current_thread() is threading.main_thread():
            fn()
        else:
            schedule(fn)

    def after(target, names, party):
        @ctx.wrap(target, required=False, safe=True)
        def wrapped(orig, self, *args, **kwargs):
            result = orig(self, *args, **kwargs)
            on_main(lambda: dress(names, party))
            return result
        return wrapped

    after(IMAGE_TARGET, PORTRAIT_WIDGETS[:1], False)
    after(SHEET_TARGET, PORTRAIT_WIDGETS[1:], False)
    after(PARTY_TARGET, (), True)

    # 切り替わり。ゲームが絵を載せ直さない部品（開いたままのキャラクターシート・仲間欄）も替える
    after(QUEST_START_TARGET, PORTRAIT_WIDGETS, True)

    def changed(_call):
        on_main(dress)

    quest_ends.on(owner, ctx, after=changed, always=True, write=write)
    quest_ends.on_retire(owner, ctx, after=changed, always=True, write=write)
    battles.on(owner, ctx, (battles.START,), after=changed, write=write)
    battles.on(owner, ctx, (battles.END,), after=changed, always=True, write=write)
    # ロードの後。`107_` が残った戦闘の旗と敵を片付けた後（適用順で後ろなので `after` も後）に塗り直す
    loads.on(owner, ctx, (loads.LOAD, loads.NEW_GAME), after=changed, write=write)

    warn_former()
    write("ready (outfit folder {})".format(OUTFIT))
