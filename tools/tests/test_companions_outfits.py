# -*- coding: utf-8 -*-
r"""415_companions_status の衣装（wardrobe.py）と、ローダの `outfits` の衣装の置き場をゲーム抜きで通す。

    python tools/tests/test_companions_outfits.py

  置き場 … `outfits\` の絵1枚を1着と数える。形式・日本語の名前・数えないもの。パスの読み分け
  絵     … 立ち絵・顔・表情を衣装のものに替える。別の衣装へ、いつもの服へ。無い絵はふだんの絵か衣装の立ち絵
  選択   … 選ぶと控えに残り、見えている絵が替わる。読み直しても残る。別の周回には渡らない。絵が消えたらいつもの服
  413    … 戦闘服が出ている間はそちらが先。終われば選んだ衣装に戻る
  文     … 衣装を着ている間だけ、会話のプロンプトの紹介の後に足す。要約には足さない
  入口   … ゲームが絵を載せた直後に替える。メインスレッドの外から呼ばれたら次のフレームで
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import threading

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "companions_outfits"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import expressions, modnpc, outfits, state as loader_state, ui  # noqa: E402

MOD_DIR, MOD = find_mod("_companions_status")
spec = importlib.util.spec_from_file_location("companions_status_mod", MOD, submodule_search_locations=[MOD_DIR])
mod = importlib.util.module_from_spec(spec)
sys.modules["companions_status_mod"] = mod
spec.loader.exec_module(mod)
wardrobe, watching = mod.wardrobe, mod.card.watching
OWNER = mod.OWNER
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Obj:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class FakeCtx(BaseCtx):
    generation, mod_name = 1, OWNER


def put(*parts):
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"x")
    return path


def same(a, b):
    return bool(a and b) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


base = tempfile.mkdtemp(prefix="companions_outfits_")
try:
    anna = os.path.join(base, "worlds", "w", "characters", "アンナ")
    bob = os.path.join(base, "worlds", "w", "characters", "bob")
    full, face, smile = put(anna, outfits.FULLBODY), put(anna, outfits.FACE), put(anna, "expressions", "smile.png")
    bob_full = put(bob, outfits.FULLBODY)
    travel, dress = put(anna, "outfits", "旅装.png"), put(anna, "outfits", "礼服.WEBP")
    travel_face, travel_smile = put(anna, "outfits", "旅装", outfits.FACE), put(anna, "outfits", "旅装", "expressions", "smile.png")
    for name in ("旅装.jpg", "メモ.txt", ".hidden.png", "expressions.png", "印刷/絵.png"):
        put(anna, "outfits", *name.split("/"))

    print("[置き場]")
    outfits.reset()
    check("絵1枚を1着と数え、同じ名前の別の形式・絵でない物・フォルダだけの物は数えない", outfits.costumes(anna) == ["旅装", "礼服"],
          outfits.costumes(anna))
    check("置き場の無い人物・フォルダの無い人物は0着", outfits.costumes(bob) == [] and outfits.costumes(None) == [])
    check("衣装の名前と服装の名前の変換", outfits.costume("旅装") == "outfits/旅装" and outfits.costume_of("outfits/旅装") == "旅装"
          and [outfits.costume_of(one) for one in (None, "battlecostume", "outfits", "outfits/", "outfits/..", "outfits/a/b", "outfits/expressions", 3)]
          == [None] * 8)
    check("置き場の名前は、場面ごとの服装の名前に使えない", not outfits.is_valid_name("outfits"))
    check("パスの読み分け", outfits.parse(travel) == (anna, "outfits/旅装", None, "旅装.png")
          and outfits.parse(travel_face) == (anna, "outfits/旅装", None, outfits.FACE)
          and outfits.parse(travel_smile) == (anna, "outfits/旅装", "smile", "smile.png"), outfits.parse(travel_smile))
    check("衣装の絵でないパスは読まない", [outfits.parse(os.path.join(anna, "outfits", *one.split("/"))) for one in
                                ("メモ.txt", "expressions/smile.png", "旅装/a/b.png", "旅装/expressions/x.txt")] == [None] * 4)

    print("[選択]")
    people = {"7": Obj(id="7", name="アンナ", profile="継ぎの服を着ている。", personality="静か", status={}, life_log=[], current_log=[],
                       relationship={}, image_src={"face": face, "fullbody": full}),
              "8": Obj(id="8", name="bob", image_src={"fullbody": bob_full}), "9": Obj(id="9", name="絵なし", image_src=None)}
    portrait, sheet_image, cell = (Obj(source=path, children=[], reload=lambda: None) for path in (full, bob_full, face))
    hud = Obj(character_image=portrait, character_image_right=sheet_image, party_cells=[Obj(children=[cell])])
    app, run = Obj(), {"key": "w×主人公"}
    ui.find_app, ui.find_hud = lambda: app, lambda _app: hud
    ui.character_of = lambda _app, npc_id: people.get(str(npc_id))
    loader_state.playthrough_key = lambda _app: run["key"]
    later = []
    ui.scheduler = lambda _ctx, _tag="mod": later.append
    layers = {}
    modnpc.install = lambda _ctx, write=None: None
    modnpc.register = lambda owner, npc_id, **kw: layers.update({(owner, npc_id): kw})
    ctx = FakeCtx(out_dir=OUT_DIR, state_dir=os.path.join(base, "state"))
    lines = []
    closet = wardrobe.Wardrobe(ctx, OWNER, lines.append)
    check("衣装のある人物だけに欄を出し、初めはいつもの服",
          closet.look(app, "7") == {"names": ["旅装", "礼服"], "worn": None, "covered": False}
          and closet.look(app, "8") is None and closet.look(app, "9") is None, closet.look(app, "7"))
    closet.wear(app, "7", "旅装")
    check("選ぶと、立ち絵と仲間欄の顔がその場で替わり、ほかの人物は替わらない",
          same(portrait.source, travel) and same(cell.source, travel_face) and same(sheet_image.source, bob_full))
    check("欄にも出る", closet.look(app, "7")["worn"] == "旅装")
    saved = os.listdir(os.path.join(base, "state", wardrobe.STATE_DIRNAME))
    check("世界×主人公の控えに残る", len(saved) == 1 and saved[0].startswith("w"), saved)
    none = put(bob, "outfits", "None.png")
    check("「None」という名前の衣装を、着ていないのに着ていると数えない", closet.look(app, "8") == {"names": ["None"], "worn": None, "covered": False},
          closet.look(app, "8"))
    os.remove(none)
    closet.worlds.forget()
    check("読み直しても残る", closet.look(app, "7")["worn"] == "旅装")
    run["key"] = "w×別の人"
    check("別の主人公の周回には渡らない", closet.look(app, "7")["worn"] is None and same(outfits.resolve(travel, app), full))
    run["key"] = "w×主人公"

    print("[絵]")
    check("表情は衣装の同じ表情、無ければ衣装の立ち絵", same(outfits.resolve(smile, app), travel_smile)
          and same(outfits.resolve(os.path.join(anna, "expressions", "sad.png"), app), travel))
    check("表情を見せる共通の部品も衣装の表情を引く", same(expressions.show(Obj(source=travel), anna, "smile", full), travel_smile)
          and same(expressions.show(Obj(source=travel_smile), anna, "sad", full), travel))
    portrait.source = travel_smile
    closet.wear(app, "7", "礼服")
    check("別の衣装へ。表情と顔の絵が無ければ、衣装の立ち絵とふだんの顔", same(portrait.source, dress) and same(cell.source, face),
          (portrait.source, cell.source))
    closet.wear(app, "7", "旅装")
    check("戻しても同じ", same(portrait.source, travel) and same(cell.source, travel_face))
    os.rename(dress, dress + ".bak")
    closet.wear(app, "7", "礼服")
    check("絵の無い衣装を選んだ控えは、いつもの服として扱う", closet.look(app, "7") == {"names": ["旅装"], "worn": None, "covered": False}
          and same(portrait.source, full) and same(cell.source, face))
    os.rename(dress + ".bak", dress)
    closet.wear(app, "7", "旅装")

    print("[文]")
    layer = layers[(OWNER, modnpc.ANY)]
    told = lambda lang="ja", who="7": layer["notes"]({"app": app, "character": people[who], "lang": lang})
    check("今の衣装と、いつもの服を着ていないことを伝える",
          told() == "【現在のあなたの服装】\n今は「旅装」を着ている。いつもの服は、今は着ていない。", told())
    check("英語のプロンプトには英語で", told("en") == "[What You Are Wearing Now]\nYou are now wearing \"旅装\". You are not wearing your usual clothes.", told("en"))
    check("衣装を着ていない人物・絵の無い人物には足さない", told(who="8") == "" and told(who="9") == "")
    check("要約には足さず、そのほかの会話には全部足す",
          set(modnpc.CONVERSATION_SITES) - set(layer["sites"]) == {"conversation_resolver"}, layer["sites"])
    for name, value in (("player_name", "主人公"), ("current_facility", None), ("current_area", None)):
        setattr(ui, name, lambda *_a, _value=value, **_k: _value)
    ui.character_name = lambda _app, npc_id, limit=None: people[str(npc_id)].name
    ask = lambda: watching.keep_messages(app, "7", [{"role": "assistant", "content": "（立っている）"}])[-1]["content"]
    check("「まだ様子を見る」の描写にも伝える", "継ぎの服を着ている。\n【現在のあなたの服装】\n今は「旅装」" in ask(), ask())

    print("[413]")
    battle = put(anna, "battlecostume", outfits.FULLBODY)
    fighting = {"on": True}
    other = FakeCtx(out_dir=OUT_DIR)
    outfits.offer("413_quest_outfit_portraits", other, lambda _app, _folder: "battlecostume" if fighting["on"] else None)
    outfits.paint(app)
    check("戦闘服が出ている間はそちらが先で、衣装は選べない", same(portrait.source, battle) and closet.look(app, "7")["covered"], portrait.source)
    check("その間は、衣装の文を足さない", told() == "")
    fighting["on"] = False
    outfits.paint(app)
    check("終われば選んだ衣装に戻る", same(portrait.source, travel) and not closet.look(app, "7")["covered"] and "旅装" in told())
    outfits.withdraw("413_quest_outfit_portraits")

    print("[入口]")
    check("絵を載せる3つの入口とロードを包み、0.1 秒ごとの関数は包まない",
          set(entry[0] for entry in outfits.ENTRIES.values()) < set(ctx.hooks) and "__main__:InstantaleApp.load_game_new" in ctx.hooks
          and not [one for one in ctx.hooks if one.endswith("update_party_member")], sorted(ctx.hooks))

    def reset_images(*_args, **_kwargs):
        portrait.source, cell.source = full, face
        return "result"

    image, party = ctx.hooks[outfits.ENTRIES["image"][0]], ctx.hooks[outfits.ENTRIES["party"][0]]
    check("ゲームが立ち絵を載せ直した直後に衣装へ。戻り値は素通し", image(reset_images, app, 1) == "result" and same(portrait.source, travel)
          and same(cell.source, face))
    check("仲間欄も同じ", party(reset_images, hud) == "result" and same(cell.source, travel_face) and same(portrait.source, full))
    del later[:]
    worker = threading.Thread(target=lambda: image(reset_images, app, 1))
    worker.start()
    worker.join()
    check("メインスレッドの外から呼ばれたら、その場では触らない", same(portrait.source, full) and len(later) == 1)
    later[0]()
    check("次のフレームで替える", same(portrait.source, travel))
    closet.wear(app, "7", None)
    check("いつもの服に戻すと、絵も文も元に戻り、控えからも消える", same(portrait.source, full) and same(cell.source, face) and told() == ""
          and closet.worlds.load(run["key"]) == {})
    check("記録に残った例外が無い", not ctx.errors and not other.errors, ctx.errors)
finally:
    outfits.reset()
    shutil.rmtree(base, ignore_errors=True)

if failures:
    print("{} check(s) failed".format(len(failures)))
    sys.exit(1)
print("all ok")
