# -*- coding: utf-8 -*-
"""ローダの `imagegen`（画像生成の方式を MOD から隠す共有部品）のオフライン検証。

    方式の読み取り  config.json の `sd_backend.name`。無い・壊れたファイルは None
    包む先          知っている方式はその1つ、知らない・読めないなら4つとも。名前は下線の落ち方まで表どおり
    包み方          同じ関数を対象の数だけ登録する。required は方式が分かっているときだけ立つ
    実体            読み込まれている方のモジュールを返す
    描き方の窓口    出す MOD の登録を合わせ、用済みは数えない。選んだ描き方はスレッドごと
    背景を裏で描く  ゲームと同じ引数でプロンプトを作り、語をつないで描く。描画は1枚ずつ、待つ間に描けた同じ場所は描かない
    立ち絵を裏で描く  ゲームと同じ引数で描き、もう在れば描かない。待つ間に描けた同じ人物は描かない
"""
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.join(HERE, os.pardir, os.pardir, "runtime")
sys.path.insert(0, os.path.abspath(RUNTIME))

from instantale_modloader import imagegen  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name,
                              "" if cond else " -- {!r}".format(detail)))
    if not cond:
        failures.append(name)


class FakeCtx(object):
    def __init__(self):
        self.wraps = {}

    def wrap(self, target, **options):
        def decorate(fn):
            self.wraps[target] = (fn, options)
            return fn
        return decorate


print("[方式の読み取り]")
tmp = tempfile.mkdtemp()
config = os.path.join(tmp, "config.json")
with open(config, "w", encoding="utf-8") as fh:
    json.dump({"ai_setting": {"local_model_setting": {"sd_backend": {"name": "sdcpp_vulkan"}}}}, fh)
check("config.json の方式を読む", imagegen.backend(config) == "sdcpp_vulkan")
check("無いファイルは None", imagegen.backend(os.path.join(tmp, "missing.json")) is None)
broken = os.path.join(tmp, "broken.json")
with open(broken, "w", encoding="utf-8") as fh:
    fh.write("{")
check("壊れたファイルは None", imagegen.backend(broken) is None)

print("[画質の読み取り]")
quality_config = os.path.join(tmp, "quality.json")
with open(quality_config, "w", encoding="utf-8") as fh:
    json.dump({"ai_setting": {"local_model_setting": {"sd_backend": {
        "name": "sdcpp_cuda", "character_generation_quality": "highres_faster",
        "monster_generation_quality": "highres_upscale", "background_generation_quality": ""}}}}, fh)
check("種類ごとの画質の欄を読む（既定は立ち絵）",
      imagegen.quality(path=quality_config) == "highres_faster"
      and imagegen.quality("enemy", quality_config) == "highres_upscale")
check("空・欄が無い・知らない種類・読めないファイルは None",
      imagegen.quality("background", quality_config) is None
      and imagegen.quality("portrait", config) is None
      and imagegen.quality("item", quality_config) is None
      and imagegen.quality("portrait", broken) is None)

print("[包む先]")
check("sdcpp_* は下線を落とした1つだけ",
      imagegen.creature_modules("sdcpp_cpu") == ["image_generation.sdcppcpu.image_generation_creature"])
check("diffusers_openvino は下線を残す",
      imagegen.creature_modules("diffusers_openvino")
      == ["image_generation.diffusers_openvino.image_generation_creature"])
check("方式が分からなければ4つとも",
      len(imagegen.creature_modules(None)) == 4 and len(imagegen.creature_modules("new")) == 4)
check("関数の対象はモジュール:関数",
      imagegen.creature_targets("pixel_art_process", "sdcpp_cuda")
      == ["image_generation.sdcppcuda.image_generation_creature:pixel_art_process"])
check("知っている方式か", imagegen.known("sdcpp_cuda") and not imagegen.known(None)
      and not imagegen.known("new"))

print("[包み方]")
ctx = FakeCtx()


def hook(orig, *args, **kwargs):
    return orig(*args, **kwargs)


imagegen.wrap_creature(ctx, "pixel_art_process", "sdcpp_vulkan", safe=True)(hook)
check("知っている方式はその1つだけを包み、required が立つ",
      list(ctx.wraps) == ["image_generation.sdcppvulkan.image_generation_creature:pixel_art_process"]
      and ctx.wraps[list(ctx.wraps)[0]][1] == {"safe": True, "required": True}, ctx.wraps)
ctx = FakeCtx()
imagegen.wrap_creature(ctx, "pixel_art_process", None)(hook)
check("分からなければ4つとも同じ関数で包み、required は立たない",
      len(ctx.wraps) == 4 and all(fn is hook and options == {"required": False}
                                  for fn, options in ctx.wraps.values()), ctx.wraps)
ctx = FakeCtx()
imagegen.wrap_creature(ctx, "detect_face_coordinates", "sdcpp_cpu", required=False)(hook)
check("required を渡せばそれを使う",
      ctx.wraps["image_generation.sdcppcpu.image_generation_creature:detect_face_coordinates"][1]
      == {"required": False})

print("[実体]")
name = "image_generation.sdcppcpu.image_generation_creature"
module = types.ModuleType(name)
sys.modules[name] = module
try:
    check("読み込まれている方を返す（方式が分からなくても）",
          imagegen.creature_module(None) is module and imagegen.creature_module("sdcpp_cpu") is module)
    check("別の方式を選んでいれば返さない", imagegen.creature_module("sdcpp_cuda") is None)
finally:
    sys.modules.pop(name, None)

print("描き方の窓口")
store = getattr(sys, imagegen.METHODS_ATTR, None)
if isinstance(store, dict):
    store["providers"].clear()
check("出す MOD が居なければ txt2img だけ", imagegen.methods("portrait") == ["txt2img"])


class AliveCtx(object):
    gone = False

    def superseded(self):
        return self.gone


live = AliveCtx()
imagegen.declare_methods("a", live, lambda kind: ["chain", "img2img"] if kind == "portrait" else ["chain"])
check("並びは txt2img・img2img・chain の順", imagegen.methods("portrait") == ["txt2img", "img2img", "chain"])
check("種類ごとに出す", imagegen.methods("background") == ["txt2img", "chain"])
imagegen.declare_methods("b", live, lambda kind: ["img2img", "unknown"])
check("複数の MOD の分を合わせ、知らない描き方は出さない",
      imagegen.methods("background") == ["txt2img", "img2img", "chain"])
imagegen.declare_methods("b", live, lambda kind: 1 / 0)
check("投げた MOD の分は出さず、誤りを残す",
      imagegen.methods("background") == ["txt2img", "chain"]
      and any("ZeroDivisionError" in e for e in getattr(sys, imagegen.METHODS_ATTR)["errors"]))
live.gone = True
check("用済みになった登録は数えない", imagegen.methods("portrait") == ["txt2img"])
imagegen.withdraw_methods("a")
imagegen.withdraw_methods("b")
check("下げた登録は残らない", getattr(sys, imagegen.METHODS_ATTR)["providers"] == {})

check("選ばれていなければ None", imagegen.method_now() is None)
with imagegen.drawing_method("img2img") as chosen:
    inner = imagegen.method_now()
    with imagegen.drawing_method("chain"):
        nested = imagegen.method_now()
    after_nested = imagegen.method_now()
check("with の間だけ立ち、入れ子は出ると戻る",
      (chosen, inner, nested, after_nested, imagegen.method_now()) == ("img2img", "img2img", "chain", "img2img", None))
with imagegen.drawing_method("nonsense") as chosen:
    pass
check("知らない描き方は txt2img", chosen == "txt2img")
import threading as _threading  # noqa: E402
seen = {}
with imagegen.drawing_method("img2img"):
    worker = _threading.Thread(target=lambda: seen.update(other=imagegen.method_now()))
    worker.start()
    worker.join()
check("描き方はスレッドごと（別のスレッドには移らない）", seen.get("other") is None, seen)
check("選ぶ口に出す名前", imagegen.METHOD_LABELS["chain"] == "txt2img→img2img")

print("背景を裏で描く")
from instantale_modloader import llm  # noqa: E402

calls, gate, entered = [], _threading.Event(), _threading.Event()


def fake_make(area_name, area_description, location_name, location_description):
    calls.append(("make", area_name, area_description, location_name, location_description))
    return types.SimpleNamespace(model_dump=lambda: {"prompt": words})


def fake_draw(world_name, location, prompt):
    calls.append(("draw", world_name, location, prompt))
    entered.set()
    gate.wait(5)
    return "{}/{}.png".format(world_name, location)


module_name = imagegen.BACKGROUND_FORMAT.format("sdcpp_cuda".replace("_", ""))
sys.modules[module_name] = types.SimpleNamespace(generate_background_image=fake_draw)
real_module = llm.prompt_module
llm.prompt_module = lambda *_a: types.SimpleNamespace(background_image_creator_new_2=fake_make)
try:
    words = ["outdoor", " gate ", ""]
    gate.set()
    got = imagegen.draw_background("世界", "森", "森 - 入口")
    check("ゲームと同じ引数で作り、語をつないで描く", got == "世界/森 - 入口.png" and calls
          == [("make", "森", None, "森 - 入口", ""), ("draw", "世界", "森 - 入口", "outdoor, gate")], (got, calls))
    words, calls[:] = [], []
    check("プロンプトが空なら描かない", imagegen.draw_background("世界", "森", "森") is None and len(calls) == 1, calls)

    ctx = FakeCtx()
    imagegen.take_turns(ctx, "sdcpp_cuda")
    check("包むのは描く入口5つ", sorted(target.split(":")[1] for target in ctx.wraps)
          == sorted((imagegen.BACKGROUND_ENTRANCE,) + imagegen.CREATURE_ENTRANCES), list(ctx.wraps))
    hook = ctx.wraps[module_name + ":" + imagegen.BACKGROUND_ENTRANCE][0]
    portrait = ctx.wraps[imagegen.creature_targets("generate_character_image", "sdcpp_cuda")[0]][0]
    calls[:] = []
    gate.clear()
    entered.clear()
    results, order = {}, []
    first = _threading.Thread(target=lambda: results.update(first=hook(fake_draw, "世界", "森", "a")))
    first.start()
    entered.wait(5)
    same = _threading.Thread(target=lambda: results.update(same=hook(fake_draw, "世界", "森", "b")))
    person = _threading.Thread(target=lambda: portrait(lambda *_a: order.append(len(calls)), "世界", "人"))
    same.start()
    person.start()
    person.join(0.2)
    check("描いている間、ほかの描画は待つ", person.is_alive() and order == [], order)
    gate.set()
    for thread in (first, same, person):
        thread.join(5)
    check("待つ間に描けた同じ場所は描き直さない", results == {"first": "世界/森.png", "same": "世界/森.png"}
          and len(calls) == 1 and order == [1], (results, calls, order))
    hook(fake_draw, "世界", "森", "c")
    check("待たずに来た頼みは描く（再生成のボタン）", len(calls) == 2, calls)

    gate.clear()
    entered.clear()
    person = _threading.Thread(target=lambda: portrait(fake_draw, "世界", "人", "p"))
    person.start()
    entered.wait(5)
    again = _threading.Thread(target=lambda: results.update(again=hook(fake_draw, "世界", "森", "再")))
    again.start()
    again.join(0.2)
    gate.set()
    person.join(5)
    again.join(5)
    check("人物の絵を待った再生成も描く（待つ前に描けていた分は使い回さない）", calls[-1] == ("draw", "世界", "森", "再"), calls)

    worlds = tempfile.mkdtemp()
    real_worlds, imagegen.saves.worlds_dir = imagegen.saves.worlds_dir, lambda *_a: worlds
    try:
        ready = os.path.join(worlds, "世界", "backgrounds", "森 - 入口", "image.png")

        def slow_make(*args):
            os.makedirs(os.path.dirname(ready))
            open(ready, "w").close()            # プロンプトを待っている間に、ゲームが描いた
            return fake_make(*args)
        llm.prompt_module = lambda *_a: types.SimpleNamespace(background_image_creator_new_2=slow_make)
        words, calls[:] = ["gate"], []
        check("プロンプトを待つ間にゲームが描いた場所は描かない", imagegen.draw_background("世界", "森", "森 - 入口") == ready
              and [row[0] for row in calls] == ["make"], calls)
        calls[:] = []
        check("もう絵の在る場所は、プロンプトも作らない", imagegen.draw_background("世界", "森", "森 - 入口") == ready
              and not calls, calls)
    finally:
        imagegen.saves.worlds_dir = real_worlds
    print("[立ち絵を裏で描く]")
    imagegen.saves.worlds_dir = lambda *_a: worlds
    creature_name = imagegen.creature_targets("generate_character_image", "sdcpp_cuda")[0].split(":")[0]
    folder = os.path.join(worlds, "世界", "characters", "人")

    def fake_portrait(world_name, name, category, prompt):
        calls.append(("portrait", world_name, name, category, prompt))
        entered.set()
        gate.wait(5)
        os.makedirs(folder, exist_ok=True)
        for file_name in (imagegen.PORTRAIT_FILE, imagegen.FACE_FILE):
            open(os.path.join(folder, file_name), "w").close()
        return "game"
    real_creature = sys.modules.get(creature_name)
    sys.modules[creature_name] = types.SimpleNamespace(
        generate_character_image=lambda *args: portrait(fake_portrait, *args))
    try:
        calls[:] = []
        gate.clear()
        entered.clear()
        drawing = _threading.Thread(target=lambda: results.update(
            mine=imagegen.draw_portrait("世界", "人", "old man", ("old man", "scar"))))
        drawing.start()
        entered.wait(5)
        talk = _threading.Thread(target=lambda: results.update(
            game=portrait(fake_portrait, "世界", "人", "old man", ["old man", "scar"])))
        talk.start()
        talk.join(0.2)
        gate.set()
        drawing.join(5)
        talk.join(5)
        check("ゲームと同じ引数で描く", calls == [("portrait", "世界", "人", "old man", ["old man", "scar"])], calls)
        check("描けた立ち絵と顔のパスを返す", results["mine"] == imagegen.portrait_files("世界", "人")
              and results["mine"]["face"].endswith("face_image.png"), results.get("mine"))
        check("描いている間に会話が始まっても、2枚目は描かない", results["game"] == "game" and len(calls) == 1, results)
        imagegen.draw_portrait("世界", "人", "old man", ["x"])
        check("もう在れば描かない", len(calls) == 1, calls)
        portrait(fake_portrait, "世界", "人", "old man", ["y"])
        check("再生成のボタンは描く", len(calls) == 2, calls)
        check("外見の語が無ければ描かない", imagegen.draw_portrait("世界", "別の人", "old man", None) is None
              and len(calls) == 2, calls)
    finally:
        imagegen.saves.worlds_dir = real_worlds
        if real_creature is None:
            sys.modules.pop(creature_name, None)
        else:
            sys.modules[creature_name] = real_creature
    calls[:] = [None, None]
    try:
        hook(lambda *_a: 1 / 0, "世界", "森", "d")
    except ZeroDivisionError:
        pass
    hook(fake_draw, "世界", "谷", "e")
    check("失敗しても錠を離す", len(calls) == 3, calls)
finally:
    llm.prompt_module = real_module
    sys.modules.pop(module_name, None)

print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
