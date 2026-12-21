# -*- coding: utf-8 -*-
"""服装の連携 API（outfits）と 413_quest_outfit_portraits をゲーム抜きで通す。

    python tools/tests/test_outfits.py

確認するもの:

  パス       … 人物の絵のパスを、人物のフォルダ・服装・表情に分ける。人物の絵でないものは読まない
  登録なし   … 登録が無ければ、どの関数も何も替えない
  服装       … 立ち絵・顔の絵・表情を、在るファイルだけ服装のものに替える。脱いだらふだんの絵へ戻す
  表情       … `expressions.show` が服装の表情を引く。無い表情は服装の立ち絵（ふだんの服の表情を混ぜない）
  登録       … 用済みの登録・例外を送出する登録・使えない名前・フォルダの無い服装は数えない
  413        … 依頼中か戦闘中だけ答える。絵を載せる入口と切り替わりの後に、見えている部品を替える
"""
import importlib.util
import io
import os
import json
import shutil
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "outfits"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                                   # noqa: E402
from instantale_modloader import battles, expressions, loads, outfits, quest_ends, ui   # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def write(path, body=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "wb") as fh:
        fh.write(body)


class Widget(object):
    def __init__(self, source="", children=()):
        self.source = source
        self.children = list(children)
        self.reloads = 0

    def reload(self):
        self.reloads += 1


class Box(object):
    def __init__(self, children=()):
        self.children = list(children)


class Ctx(object):
    mod_name = "413_quest_outfit_portraits"
    _mod = None

    def __init__(self):
        self.old = False
        self.hooks = {}
        self.errors = []
        self.notes = []
        self.generation = "test"

    def superseded(self):
        return self.old

    def out_path(self, *parts):
        path = os.path.join(OUT_DIR, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name, **kw):
        real = ml.ModContext.logger(self, name, **kw)

        def note(message):
            self.notes.append(str(message))
            return real(message)
        return note

    def log(self, message, level="INFO"):
        pass

    def log_exc(self, message):
        self.errors.append(message)

    def wrap(self, target, required=True, safe=False, alias_scan=True):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate


def same(a, b):
    return a is not None and b is not None and os.path.normcase(os.path.normpath(a)) == os.path.normcase(
        os.path.normpath(b))


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix) and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    return os.path.join(MODS_DIR, matches[0])


def load_mod():
    folder = find_mod("_quest_outfit_portraits")
    spec = importlib.util.spec_from_file_location("quest_outfit_portraits_under_test",
                                                  os.path.join(folder, "quest_outfit_portraits.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    base = tempfile.mkdtemp(prefix="outfits_")
    outfits.reset()
    expressions.reset()
    try:
        chars = os.path.join(base, "worlds", "w", "characters")
        anna = os.path.join(chars, "anna")
        full, face = os.path.join(anna, outfits.FULLBODY), os.path.join(anna, outfits.FACE)
        smile = os.path.join(anna, "expressions", "smile.png")
        for path in (full, face, smile, os.path.join(anna, "generated_image.png")):
            write(path)
        suit = os.path.join(anna, "battlecostume")
        suit_full, suit_face = os.path.join(suit, outfits.FULLBODY), os.path.join(suit, outfits.FACE)
        suit_smile = os.path.join(suit, "expressions", "smile.png")
        suit_angry = os.path.join(suit, "expressions", "angry.png")

        print("パス")
        check("人物のフォルダの直下", outfits.parse(full) == (anna, None, None, outfits.FULLBODY), outfits.parse(full))
        check("表情の置き場", outfits.parse(smile) == (anna, None, "smile", "smile.png"), outfits.parse(smile))
        check("服装のフォルダ", outfits.parse(suit_face) == (anna, "battlecostume", None, outfits.FACE))
        check("服装の表情", outfits.parse(suit_smile) == (anna, "battlecostume", "smile", "smile.png"))
        check("人物の絵でないパスは読まない",
              outfits.parse(os.path.join(base, "worlds", "w", "monsters", "rat", "a.png")) is None
              and outfits.parse(os.path.join(anna, "a", "b", "c", "d.png")) is None
              and outfits.parse(os.path.join(anna, "Bad Name", "a.png")) is None
              and outfits.parse(os.path.join(anna, "expressions", "note.txt")) is None
              and outfits.parse("") is None and outfits.parse(None) is None and outfits.parse("a.png") is None)
        odd = os.path.join(chars, "characters")
        check("characters という名前の人物を読み違えない",
              outfits.parse(os.path.join(odd, "battlecostume", outfits.FULLBODY))
              == (odd, "battlecostume", None, outfits.FULLBODY)
              and outfits.parse(os.path.join(odd, outfits.FULLBODY)) == (odd, None, None, outfits.FULLBODY))
        check("characters という名前の世界・worlds の外のパスは人物の絵と読まない",
              outfits.parse(os.path.join(base, "worlds", "characters", "monsters", "rat", "a.png")) is None
              and outfits.parse(os.path.join(base, "characters", "anna", outfits.FULLBODY)) is None
              and outfits.parse("http://x/characters/a/b.png") is None)
        check("フォルダ名とファイル名の大文字小文字を区別しない",
              outfits.parse(os.path.join(base, "Worlds", "w", "Characters", "anna", "BattleCostume",
                                         "Expressions", "smile.PNG"))
              == (os.path.join(base, "Worlds", "w", "Characters", "anna"), "battlecostume", "smile", "smile.PNG"))
        check("服装の立ち絵と表情だけを服装の絵と数える",
              outfits.shows(suit_full, anna) and outfits.shows(suit_smile, anna)
              and not outfits.shows(suit_face, anna) and not outfits.shows(full, anna)
              and not outfits.shows(os.path.join(suit, "pic.png"), anna)
              and not outfits.shows(suit_full, os.path.join(chars, "bob")))
        check("その人物の絵かを見分ける", outfits.owns(suit_smile, anna) and outfits.owns(full, anna)
              and not outfits.owns(full, os.path.join(chars, "bob")))
        check("服装の名前に使える形", outfits.is_valid_name("battlecostume") and not outfits.is_valid_name("expressions")
              and not outfits.is_valid_name("A") and not outfits.is_valid_name(None))

        print("登録なし")
        for path in (suit_full, suit_face, suit_smile, suit_angry):
            write(path)
        widget = Widget(full)
        check("登録が無ければ今の服装は無い", outfits.current(anna, app=object()) is None and outfits.owners() == [])
        check("登録が無ければパスはそのまま", outfits.resolve(full, app=object()) == full
              and outfits.resolve(suit_full, app=object()) == suit_full)
        check("登録が無ければ部品を替えない", outfits.dress(widget, app=object()) is None and widget.source == full)
        check("登録が無ければ表情の引き先もそのまま", outfits.route(anna, full, app=object()) == (anna, full))
        check("登録が無ければ show は前と同じ（ふだんの服の表情）",
              same(expressions.show(widget, anna, "smile", full), smile))
        other = Widget(suit_full)
        check("登録が無ければ、服装の絵を出している部品に show は触らない",
              expressions.show(other, anna, "smile", full) is None and other.source == suit_full)

        print("服装")
        mode = {"outfit": "battlecostume"}
        ctx = Ctx()

        class App(object):
            current_enemy_dict = {}

        app = App()
        outfits.offer("test", ctx, lambda _app, _folder: mode["outfit"])
        check("今の服装", outfits.current(anna, app=app) == "battlecostume" and outfits.owners() == ["test"])
        check("立ち絵を服装のものに", same(outfits.resolve(full, app=app), suit_full))
        check("描いたままの絵の名前で載っていても服装の立ち絵に",
              same(outfits.resolve(os.path.join(anna, "generated_image.png"), app=app), suit_full))
        check("顔の絵を服装のものに", same(outfits.resolve(face, app=app), suit_face))
        check("表情を服装の同じ表情に", same(outfits.resolve(smile, app=app), suit_smile))
        check("服装に無い表情は服装の立ち絵に",
              same(outfits.resolve(os.path.join(anna, "expressions", "sad.png"), app=app), suit_full))
        check("もう服装の絵ならそのまま", same(outfits.resolve(suit_face, app=app), suit_face))
        check("大文字で載っている服装の絵も読む",
              same(outfits.resolve(os.path.join(anna, "BattleCostume", "Expressions", "sad.png"), app=app), suit_full))
        write(os.path.join(suit, "expressions", "neutral.png"))
        write(os.path.join(suit, "expressions", "wink.png"))
        check("服装の表情は一覧に在る名前だけ（ふだんの顔・一覧に無い名前は服装の立ち絵）",
              same(outfits.variant(suit, "smile"), suit_smile) and outfits.variant(suit, "neutral") is None
              and outfits.variant(suit, "wink") is None and outfits.variant(suit, "sad") is None
              and outfits.variant(None, "smile") is None
              and same(outfits.resolve(os.path.join(anna, "expressions", "wink.png"), app=app), suit_full))
        widget = Widget(face)
        check("部品の絵を替える", same(outfits.dress(widget, app=app), suit_face) and same(widget.source, suit_face))
        check("合っている部品は替えない", outfits.dress(widget, app=app) is None and widget.reloads == 0)
        twin = Widget(suit_face)
        check("同じ絵を出している別の部品も替えない", outfits.dress(twin, app=app) is None and twin.reloads == 0)
        stamp = os.stat(suit_face).st_mtime_ns + 5 * 10 ** 9
        os.utime(suit_face, ns=(stamp, stamp))
        check("書き直された絵は、合っていても読み直す",
              same(outfits.dress(widget, app=app), suit_face) and widget.reloads == 1)
        check("同じ絵を出している別の部品も読み直す",
              same(outfits.dress(twin, app=app), suit_face) and twin.reloads == 1)
        check("読み直した後は替えない", outfits.dress(widget, app=app) is None and widget.reloads == 1)
        fresh = Widget(face)
        stamp += 5 * 10 ** 9
        os.utime(suit_face, ns=(stamp, stamp))
        check("書き直された絵へ替える部品は、キャッシュの古い絵を受け取らない",
              same(outfits.dress(fresh, app=app), suit_face) and fresh.reloads == 1)
        check("人物の絵でない部品は替えない", outfits.dress(Widget("icon.png"), app=app) is None
              and outfits.dress(None, app=app) is None)

        mode["outfit"] = None
        check("脱いだら立ち絵をふだんの絵へ", same(outfits.resolve(suit_full, app=app), full))
        check("脱いだら顔をふだんの絵へ", same(outfits.resolve(suit_face, app=app), face))
        expressions.reset()
        check("脱いだら表情をふだんの服の同じ表情へ", same(outfits.resolve(suit_smile, app=app), smile))
        check("ふだんの服に無い表情はふだんの立ち絵へ", same(outfits.resolve(suit_angry, app=app), full))
        check("ふだんの絵はそのまま", outfits.resolve(full, app=app) == full and outfits.resolve(smile, app=app) == smile)

        # 一部だけ置いた人物
        mode["outfit"] = "battlecostume"
        bob = os.path.join(chars, "bob")
        bob_full, bob_face = os.path.join(bob, outfits.FULLBODY), os.path.join(bob, outfits.FACE)
        bob_smile = os.path.join(bob, "expressions", "smile.png")
        for path in (bob_full, bob_face, bob_smile):
            write(path)
        check("服装のフォルダの無い人物は替えない", outfits.current(bob, app=app) is None
              and outfits.resolve(bob_full, app=app) == bob_full)
        write(os.path.join(bob, "battlecostume", outfits.FACE))
        check("顔だけ置いた人物は顔だけ替える",
              same(outfits.resolve(bob_face, app=app), os.path.join(bob, "battlecostume", outfits.FACE))
              and outfits.resolve(bob_full, app=app) == bob_full and outfits.resolve(bob_smile, app=app) == bob_smile
              and outfits.route(bob, bob_full, app=app) == (bob, bob_full))
        carl = os.path.join(chars, "carl")
        carl_face = os.path.join(carl, outfits.FACE)
        write(carl_face)
        write(os.path.join(carl, "battlecostume", outfits.FULLBODY))
        check("立ち絵だけ置いた人物の顔はふだんのまま", outfits.resolve(carl_face, app=app) == carl_face)
        check("ふだんの立ち絵が無くても服装の立ち絵に替える",
              same(outfits.resolve(os.path.join(carl, outfits.FULLBODY), app=app),
                   os.path.join(carl, "battlecostume", outfits.FULLBODY)))

        print("表情")
        expressions.reset()
        widget = Widget(suit_full)
        check("服装の表情を見せる", same(expressions.show(widget, anna, "smile", full), suit_smile))
        check("服装に無い表情は服装の立ち絵（ふだんの服の表情を混ぜない）",
              same(expressions.show(widget, anna, "sad", full), suit_full))
        widget = Widget(full)
        check("ふだんの絵を出している部品も、服装の場面では服装の表情へ",
              same(expressions.show(widget, anna, "angry", full), suit_angry))
        check("ふだんの顔は服装の立ち絵", same(expressions.show(widget, anna, expressions.NEUTRAL, full), suit_full))
        check("ほかの人物の絵を出している部品には触らない",
              expressions.show(Widget(bob_full), anna, "smile", full) is None)
        stray = Widget(os.path.join(suit, "pic.png"))
        check("人物のフォルダの下の、服装の絵でない絵を出している部品には触らない",
              expressions.show(stray, anna, "smile", full) is None and stray.source == os.path.join(suit, "pic.png"))
        # 描く側に描かせた表情をフォルダごと移した形（`source.json` に名前が載っている）
        with io.open(os.path.join(suit, "expressions", "source.json"), "w", encoding="utf-8") as fh:
            json.dump({"source": "generated_image.png", "sha1": "0" * 40, "expressions": ["smile", "angry"],
                       "complete": True}, fh)
        expressions.reset()
        check("服装のフォルダに source.json が在っても、置いてある表情を出す（show と resolve が同じ絵）",
              same(expressions.show(Widget(suit_full), anna, "angry", full), suit_angry)
              and same(outfits.resolve(os.path.join(anna, "expressions", "angry.png"), app=app), suit_angry))
        os.remove(os.path.join(suit, "expressions", "source.json"))
        mode["outfit"] = None
        check("脱いだ後の show はふだんの服の表情へ戻す", same(expressions.show(widget, anna, "smile", full), smile))
        check("脱いだ後、ふだんの服に無い表情はふだんの立ち絵", same(expressions.show(widget, anna, "angry", full), full))

        print("登録")
        mode["outfit"] = "battlecostume"
        ctx.old = True
        check("用済みの登録は数えない", outfits.current(anna, app=app) is None and outfits.owners() == [])
        ctx.old = False

        def broken(_app, _folder):
            raise RuntimeError("boom")

        bad = Ctx()
        outfits.offer("a_broken", bad, broken)
        check("例外を送出する登録は飛ばして次へ聞く", outfits.current(anna, app=app) == "battlecostume" and bad.errors)
        for _ in range(5):
            outfits.current(anna, app=app)
        check("同じ登録の例外は1回だけ記録する", len(bad.errors) == 1, bad.errors)
        outfits.withdraw("a_broken")
        outfits.offer("a_first", Ctx(), lambda _app, _folder: "expressions")
        check("使えない名前の答えは飛ばす", outfits.current(anna, app=app) == "battlecostume")
        outfits.offer("a_first", Ctx(), lambda _app, _folder: "nightwear")
        check("フォルダの無い服装の答えは飛ばす", outfits.current(anna, app=app) == "battlecostume")
        write(os.path.join(anna, "nightwear", outfits.FULLBODY))
        check("持ち主の名前の順で最初の答えを使う", outfits.current(anna, app=app) == "nightwear")
        outfits.withdraw("a_first")
        outfits.withdraw("test")

        print("413")
        mod = load_mod()
        state = {"quest": None, "flags": []}
        portrait, sheet, cell_face = Widget(full), Widget(full), Widget(face)
        other_face = Widget(bob_face)

        class Hud(object):
            character_image = portrait
            character_image_right = sheet
            party_cells = [Box([Box([cell_face])]), Box([Box([other_face])])]

        hud = Hud()
        got = {"ends": [], "battles": [], "loads": []}
        real = (ui.find_app, ui.find_hud, ui.current_quest_id, ui.battle_flags,
                quest_ends.on, quest_ends.on_retire, battles.on, loads.on, ui.scheduler)
        later = []
        ui.scheduler = lambda _ctx, _tag="mod": later.append
        ui.find_app = lambda: app
        ui.find_hud = lambda _app: hud
        ui.current_quest_id = lambda _app: state["quest"]
        ui.battle_flags = lambda _app: list(state["flags"])
        quest_ends.on = lambda owner, c, **kw: got["ends"].append(("end", kw))
        quest_ends.on_retire = lambda owner, c, **kw: got["ends"].append(("retire", kw))
        battles.on = lambda owner, c, kinds, **kw: got["battles"].append((kinds, kw))
        loads.on = lambda owner, c, kinds, **kw: got["loads"].append((kinds, kw))
        try:
            ctx = Ctx()
            mod.apply(ctx)
            check("服装を答える関数を登録する", outfits.owners() == ["413_quest_outfit_portraits"])
            check("絵を載せる入口と依頼の開始を包む",
                  set(ctx.hooks) == set((mod.IMAGE_TARGET, mod.SHEET_TARGET, mod.QUEST_START_TARGET,
                                         mod.PARTY_TARGET)), sorted(ctx.hooks))
            check("ゲームが 0.1 秒ごとに呼ぶ関数は包まない",
                  not [target for target in ctx.hooks if target.endswith("update_party_member")])
            ends = dict(got["ends"])
            check("依頼の終了と放棄は、失敗した回も塗り直す（always）",
                  ends["end"].get("always") is True and ends["retire"].get("always") is True
                  and callable(ends["retire"].get("after")), got["ends"])
            check("戦闘の終了は、失敗した回も塗り直す（always）", got["battles"][1][1].get("always") is True)
            check("依頼の終了・放棄と戦闘の開始・終了に載せる",
                  [kind for kind, _kw in got["ends"]] == ["end", "retire"]
                  and [kinds for kinds, _kw in got["battles"]] == [(battles.START,), (battles.END,)], got)
            calls = []
            puts = {}

            def orig(self, *args, **kwargs):
                calls.append((args, kwargs))
                for widget, path in puts.items():       # ゲームが絵を載せ直す
                    widget.source = path
                return "result"

            check("街ではふだんの絵のまま。引数と戻り値は素通し",
                  ctx.hooks[mod.IMAGE_TARGET](orig, app, 5, key=1) == "result" and calls == [((5,), {"key": 1})]
                  and portrait.source == full)
            state["quest"] = "6"
            ctx.hooks[mod.QUEST_START_TARGET](orig, app)
            check("依頼の開始で、立ち絵・シート・仲間欄を戦闘服に",
                  same(portrait.source, suit_full) and same(sheet.source, suit_full)
                  and same(cell_face.source, suit_face))
            check("戦闘服の顔を置いた人物の顔だけ替える",
                  same(other_face.source, os.path.join(bob, "battlecostume", outfits.FACE)))
            check("替えた人物をログに1回書く",
                  [n for n in ctx.notes if "anna" in n] == ["anna: outfit battlecostume"], ctx.notes)
            puts[portrait] = full
            check("ゲームが立ち絵を載せ直した後に戦闘服へ（orig の後に替える）",
                  ctx.hooks[mod.IMAGE_TARGET](orig, app, 5) == "result" and same(portrait.source, suit_full)
                  and same(sheet.source, suit_full))
            puts.clear()
            puts[sheet] = full
            check("キャラクターシートを開いた後に戦闘服へ",
                  ctx.hooks[mod.SHEET_TARGET](orig, app, 0) == "result" and same(sheet.source, suit_full))
            puts.clear()
            puts[cell_face] = face
            check("仲間欄を塗り直した後に戦闘服の顔へ",
                  ctx.hooks[mod.PARTY_TARGET](orig, hud) == "result" and same(cell_face.source, suit_face))
            puts.clear()
            check("依頼の開始のフックも戻り値を素通しする", ctx.hooks[mod.QUEST_START_TARGET](orig, app) == "result")

            # ワーカーから呼ばれたら、その場では替えずに次のフレームへ送る
            portrait.source = full
            del later[:]
            worker = threading.Thread(target=lambda: ctx.hooks[mod.IMAGE_TARGET](orig, app, 5))
            worker.start()
            worker.join()
            check("メインスレッドの外から呼ばれたら、その場では部品に触らない",
                  portrait.source == full and len(later) == 1, later)
            later[0]()
            check("次のフレームで戦闘服へ", same(portrait.source, suit_full))
            state["quest"] = None
            ends["end"]["after"](object())
            check("依頼の終了でふだんの絵へ",
                  same(portrait.source, full) and same(sheet.source, full) and same(cell_face.source, face)
                  and same(other_face.source, bob_face))
            check("ふだんの服へ戻したこともログに書く",
                  [n for n in ctx.notes if "anna" in n] == ["anna: outfit battlecostume", "anna: usual clothes"],
                  ctx.notes)
            state["quest"] = "7"
            ctx.hooks[mod.QUEST_START_TARGET](orig, app)
            state["quest"] = None
            ends["retire"]["after"](object())
            check("依頼の放棄でもふだんの絵へ", same(portrait.source, full) and same(cell_face.source, face))
            check("2回目の着替えもログに書く",
                  [n for n in ctx.notes if "anna" in n] == ["anna: outfit battlecostume", "anna: usual clothes"] * 2,
                  ctx.notes)
            state["flags"] = ["in_colosseum_battle"]
            got["battles"][0][1]["after"](object())
            check("敵の居ない戦闘の旗（下ろし忘れ）は戦闘と数えない",
                  same(portrait.source, full) and same(cell_face.source, face))
            state["flags"] = ["in_battle"]
            app.current_enemy_dict = ["rat"]
            got["battles"][0][1]["after"](object())
            check("敵の置き場が辞書でなければ戦闘と数えない", same(portrait.source, full))
            app.current_enemy_dict = {"rat": object()}
            got["battles"][0][1]["after"](object())
            check("依頼の外でも戦闘の開始で戦闘服へ", same(portrait.source, suit_full) and same(cell_face.source, suit_face))
            app.current_enemy_dict = {}
            got["battles"][1][1]["after"](object())
            check("戦闘の終了で、旗が残っていても敵が空ならふだんの絵へ",
                  same(portrait.source, full) and same(cell_face.source, face))
            state["flags"] = []
            check("ロードの後にも載せる", [kinds for kinds, _kw in got["loads"]] == [(loads.LOAD, loads.NEW_GAME)])
            cell_face.source = suit_face
            got["loads"][0][1]["after"](object())
            check("ロードの後、残っていた戦闘服の絵をふだんの絵へ", same(cell_face.source, face))
            state["quest"] = "6"
            ctx.old = True
            outfits.offer("zz_other", Ctx(), lambda _app, _folder: "battlecostume")
            ctx.hooks[mod.IMAGE_TARGET](orig, app, 5)
            check("用済みの世代は、ほかの登録が生きていても替えない", portrait.source == full)
            outfits.withdraw("zz_other")
            check("例外の記録は無い", ctx.errors == [], ctx.errors)
            check("元になった MOD が居なければ知らせない", not [n for n in ctx.notes if "WARN" in n], ctx.notes)

            real_show = expressions.show

            def former(widget, folder, expression, base):
                return real_show(widget, folder, expression, base)

            former._instantale_quest_costume_show = True
            late = Ctx()
            mod.apply(late)
            expressions.show = former
            try:
                check("apply() の後で差し替えられても、まだ知らせていない",
                      not [n for n in late.notes if "WARN" in n])
                late.hooks[mod.IMAGE_TARGET](orig, app, 5)
                late.hooks[mod.IMAGE_TARGET](orig, app, 5)
                check("元になった MOD も有効なら1回だけ知らせる",
                      len([n for n in late.notes if "WARN" in n and "quest_costume_portraits" in n]) == 1,
                      late.notes)
                early = Ctx()
                mod.apply(early)
                check("apply() の時に居れば、その場で知らせる",
                      len([n for n in early.notes if "WARN" in n]) == 1, early.notes)
            finally:
                expressions.show = real_show
        finally:
            (ui.find_app, ui.find_hud, ui.current_quest_id, ui.battle_flags,
             quest_ends.on, quest_ends.on_retire, battles.on, loads.on, ui.scheduler) = real
    finally:
        shutil.rmtree(base, ignore_errors=True)
        outfits.reset()
        expressions.reset()

    print("")
    if failures:
        print("FAILED: {}".format(len(failures)))
        for name in failures:
            print("  " + name)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
