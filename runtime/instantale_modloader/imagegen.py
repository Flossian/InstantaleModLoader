# -*- coding: utf-8 -*-
"""画像生成の方式（sdcpp の cuda / vulkan / cpu と diffusers_openvino）を MOD から隠す共有部品。

人物の絵を描くモジュール（`image_generation_creature`）は方式ごとに別のパッケージに居る（GAME.md §2.33）。
4つは排他で、ゲームは `config.json` の `ai_setting.local_model_setting.sd_backend.name` で選ばれた
1つだけを import する。名前は組み立てられない（`image_generation.` の下では `sdcpp_*` の下線が落ち、
`diffusers_openvino` は残る）。

この表と読み取りが `131_` / `138_` / `335_` / `408_` に1字違わず写されていた。
MOD は関数の名前だけを渡し、どの方式かは意識しない:

    @imagegen.wrap_creature(ctx, "generate_character_image", safe=True)
    def generated(orig, *args, **kwargs): ...

    imagegen.creature_targets("pixel_art_process")   # 包む対象の名前（`モジュール:関数`）
    imagegen.creature_module()                       # 読み込まれている方の実体（無ければ None）

方式が読めない・知らない方式なら4つとも包む（入っていない方式は保留のまま待つだけ）。
方式を切り替えるとゲームは再起動するので、注入のときに1回読めば足りる。

後半は、描き直すときの描き方（txt2img / img2img / txt2img→img2img）を MOD どうしで分け合う窓口（TECH.md §3.3.24）と、
場所の絵を MOD の都合で裏から描く口（`draw_background`。TECH.md §5.11）。
"""
import os
import sys
import threading

from . import frames, llm, prompts, saves, state, window_call, window_entries, window_put

#: `sd_backend.name` → `image_generation.` の下のパッケージ名。
FAMILIES = {
    "sdcpp_cuda": "sdcppcuda",
    "sdcpp_vulkan": "sdcppvulkan",
    "sdcpp_cpu": "sdcppcpu",
    "diffusers_openvino": "diffusers_openvino",
}

#: 人物・敵・モンスターの絵を描くモジュール。
CREATURE_FORMAT = "image_generation.{}.image_generation_creature"
#: 場所の絵（背景）を描くモジュール。
BACKGROUND_FORMAT = "image_generation.{}.image_generation_background"

#: `backend` の既定の引数（「config.json から読む」）。None は「読めなかった」の意味で使う。
_READ = object()


def backend(path=None):
    """ゲームが選んでいる画像生成の方式（`sd_backend.name`）。読めなければ None。"""
    setting = saves._game_ai_setting(path)
    try:
        return setting["local_model_setting"]["sd_backend"]["name"]
    except Exception:
        return None


#: 種類ごとの、`config.json` の `sd_backend` の画質の欄（GAME.md §2.33）。
QUALITY_KEYS = {"portrait": "character_generation_quality",
                "enemy": "monster_generation_quality",
                "background": "background_generation_quality"}


def quality(kind="portrait", path=None):
    """ゲームの画質の設定（`highres_faster` など）。種類は `portrait` / `enemy` / `background`。読めなければ None。

    呼ぶたびに `config.json` を読み直す（方式と違って、注入のときの値を持ち続けない）。
    """
    setting = saves._game_ai_setting(path)
    try:
        got = setting["local_model_setting"]["sd_backend"][QUALITY_KEYS[kind]]
    except Exception:
        return None
    return got if isinstance(got, str) and got else None


def _resolve(name):
    return backend() if name is _READ else name


def known(name=_READ):
    """その方式を知っているか（知っていれば包むのはその1つ）。"""
    return _resolve(name) in FAMILIES


def families(name=_READ):
    """包むパッケージ名。方式が分からなければ4つとも。"""
    family = FAMILIES.get(_resolve(name))
    return [family] if family else list(FAMILIES.values())


def creature_modules(name=_READ):
    """人物の絵を描くモジュールの名前。方式が分からなければ4つとも。"""
    return [CREATURE_FORMAT.format(family) for family in families(name)]


def creature_targets(func, name=_READ):
    """`func` を包む対象（`モジュール:関数`）。方式が分からなければ4つとも。"""
    return [module + ":" + func for module in creature_modules(name)]


def creature_module(name=_READ):
    """読み込まれている方の `image_generation_creature`。どれも読み込まれていなければ None。"""
    for module_name in creature_modules(name):
        module = sys.modules.get(module_name)
        if module is not None:
            return module
    return None


def wrap_creature(ctx, func, name=_READ, **options):
    """`func` を、選ばれた方式（分からなければ4つ）の同じ関数として包むデコレータ。

    `required` を渡さなければ、方式が分かっているときだけ要る（その一族に関数が無いことを知らせる）。
    分からないときは入っていない一族を待つだけなので要らない。
    同じ関数を対象の数だけ登録する（`ctx.wrap` は関数に印を1つ立てるだけなので重ねて登録できる）。
    """
    chosen = _resolve(name)
    options.setdefault("required", chosen in FAMILIES)
    targets = creature_targets(func, chosen)

    def decorate(fn):
        for target in targets:
            ctx.wrap(target, **options)(fn)
        return fn
    return decorate


# ---------------------------------------------------------------- 描き方の窓口
#
# 立ち絵・敵・背景を描き直すときに、描き方（ゲームのままの txt2img・今の絵を下絵にする img2img・
# 2つのモデルで続けて描く chain）を選べる。描き方を出すのは `343_` で、選ぶ口を持つのは
# `343_`（ゲームの設定の画面の「画像の再生成」）と `335_`（主人公の描き直し）。
# MOD どうしは import しない（TECH.md §3.2.3）ので、ここで仲介する。
#
#     出す側（apply() の中）   imagegen.declare_methods(owner, ctx, fn)
#                              fn(種類) -> 使える描き方の並び（"img2img" / "chain"）
#     選ぶ側                   imagegen.methods("portrait")      # 先頭は必ず "txt2img"
#                              with imagegen.drawing_method("img2img"):
#                                  ...描く関数を呼ぶ（同じスレッドの中で）
#     描く側                   imagegen.method_now()             # 選ばれていなければ None
#
# 登録は持ち主ごとに1つ。登録した ctx が用済みになった登録は数えない（`board` と同じ）。
# 置き場は `sys` の属性（`_instantale_imagegen_methods`）。注入し直しをまたいで残る。

#: 描き方の並び（この順で出す）と、選ぶ口に出す名前。
METHODS = ("txt2img", "img2img", "chain")
METHOD_LABELS = {"txt2img": "txt2img", "img2img": "img2img", "chain": "txt2img→img2img"}

#: 描き方を選べる絵の種類。
KINDS = ("portrait", "enemy", "background")

METHODS_ATTR = "_instantale_imagegen_methods"

#: いま描いているスレッドの描き方（`drawing_method` の中だけ）。
_DRAWING = threading.local()


def _method_store():
    return state.process_store(METHODS_ATTR, {"providers": {}, "errors": []})


def declare_methods(owner, ctx, fn):
    """`owner` が出せる描き方を返す関数を登録する。同じ持ち主の登録は差し替える（新しい登録として後ろへ）。"""
    window_put(_method_store()["providers"], owner, (ctx, fn))


def withdraw_methods(owner):
    """登録を下げる。"""
    _method_store()["providers"].pop(str(owner), None)


def methods(kind):
    """その種類で選べる描き方。先頭は必ず "txt2img"。出す MOD が居なければ txt2img だけ。

    `fn` が投げた例外は握り、その MOD は何も出さなかったものとみなす（`errors` に残す）。
    """
    store = _method_store()
    found = set()
    for owner, (_ctx, fn) in window_entries(store["providers"]):
        ok, got = window_call(store, owner, lambda: [str(method) for method in (fn(kind) or ())])
        if ok:
            found.update(got)
    return ["txt2img"] + [method for method in METHODS[1:] if method in found]


class drawing_method(object):
    """このスレッドで描く絵の描き方を立てる（`with` の間だけ）。知らない描き方は txt2img。"""

    def __init__(self, method):
        self.method = method if method in METHODS else "txt2img"
        self.before = None

    def __enter__(self):
        self.before = getattr(_DRAWING, "method", None)
        _DRAWING.method = self.method
        return self.method

    def __exit__(self, *_exc):
        _DRAWING.method = self.before
        return False


def method_now():
    """このスレッドで選ばれている描き方。選ばれていなければ None。"""
    return getattr(_DRAWING, "method", None)


# ---------------------------------------------------------------- 場所の絵を裏で描く
#
# ゲームが場所の絵を描くのは、主人公がそこへ着いた時。行く前に見せたい MOD（依頼の掲示板など）は、
# 同じ手順（生成 AI にプロンプトを作らせ、場所の名前のフォルダへ描く）を裏のスレッドから呼ぶ。
# ゲームは次からその絵を使うので、描く枚数は増えない。
#
#     apply() の中         imagegen.take_turns(ctx)
#     裏のスレッドの中     path = imagegen.draw_background(世界の名前, エリアの名前, 場所の名前)

TURN_ATTR = "_instantale_imagegen_turn"
#: 1枚を描く間、順番を持つ入口（その中で縮小や減色まで済む）。
BACKGROUND_ENTRANCE = "generate_background_image"
PORTRAIT_ENTRANCE = "generate_character_image"
#: ゲームが会話に出す立ち絵と、仲間の欄に出す顔の絵のファイル名。
PORTRAIT_FILE, FACE_FILE = "reduced_color_image.png", "face_image.png"
CREATURE_ENTRANCES = ("generate_character_image", "generate_character_image_from_enemy",
                      "generate_enemy_image", "generate_enemy_image_from_character")
#: 背景のプロンプトを作る頼みの名前。
BACKGROUND_PROMPT = "background_image_creator"


def _turn():
    """描く順番の錠と、いちばん新しく描いた背景と立ち絵 `((世界, 名前), 戻り値)`。プロセスに1つ。"""
    return state.process_store(TURN_ATTR, {"lock": threading.RLock(), "last": None, "portrait": None})


def background_module(name=_READ):
    """読み込まれている方の `image_generation_background`。どれも読み込まれていなければ None。"""
    for family in families(name):
        module = sys.modules.get(BACKGROUND_FORMAT.format(family))
        if module is not None:
            return module
    return None


def take_turns(ctx, name=_READ):
    """ゲームと MOD の描画を1枚ずつにする。`draw_background` / `draw_portrait` を使う MOD が `apply()` の中で呼ぶ。

    描く部品（モデルと GPU）は1つなので、裏で描いている間にゲームが次の絵を描き始めると重なる。
    ゲームの描画は別スレッドで走り、ここで待っても画面は止まらない。
    何本の MOD が呼んでもよい（同じスレッドの中では錠を重ねて取れる）。
    """
    def creature(orig, *args, **kwargs):
        with _turn()["lock"]:
            return orig(*args, **kwargs)

    def shared(slot, second, orig, args, kwargs):
        turn = _turn()
        key = (frames.arg(args, kwargs, "world_name", 0), frames.arg(args, kwargs, second, 1))
        before = turn[slot]                     # 待つ前に描けていた分。これは使い回さない（再生成のボタン）
        with turn["lock"]:
            last = turn[slot]
            if last is not None and last is not before and last[0] == key:
                return last[1]                  # 待っている間に同じ場所・人物が描けた
            turn[slot] = None
            got = orig(*args, **kwargs)
            turn[slot] = (key, got)
            return got

    def background(orig, *args, **kwargs):
        return shared("last", "location", orig, args, kwargs)

    def portrait(orig, *args, **kwargs):
        return shared("portrait", "name", orig, args, kwargs)

    for family in families(name):
        ctx.wrap("{}:{}".format(BACKGROUND_FORMAT.format(family), BACKGROUND_ENTRANCE), required=False)(background)
    for func in CREATURE_ENTRANCES:
        wrap_creature(ctx, func, name, required=False)(portrait if func == PORTRAIT_ENTRANCE else creature)


def draw_background(world_name, area_name, location_name, area_description=None, location_description=""):
    """場所の絵を1枚描き、できたファイルのパスを返す。描けなければ None。**裏のスレッドで呼ぶ**（10秒ほどかかる）。

    ゲームの関数を2つ続けて呼ぶ（プロンプトを作る生成 AI への頼み1回と、描画1回）。
    絵は、ゲームが着いた時に描くのと同じ `worlds\\<世界>\\backgrounds\\<場所の名前>` に置かれる。
    説明の既定値は、ゲームが依頼の行き先の入口を描くときに渡している値。
    その場所の絵がもう在れば、描かずにそのパスを返す（順番を待つ間や、プロンプトを待つ間にゲームが描いた分も）。
    生成 AI・画像生成の例外はそのまま投げる。
    """
    make = getattr(llm.prompt_module(), prompts.function_of(BACKGROUND_PROMPT), None)
    draw = getattr(background_module(), BACKGROUND_ENTRANCE, None)
    if not callable(make) or not callable(draw):
        return None
    ready = os.path.join(saves.worlds_dir(), str(world_name), "backgrounds", str(location_name), "image.png")
    with _turn()["lock"]:                       # 描いている途中のファイルを見ないよう、順番を持ってから確かめる
        if os.path.isfile(ready):
            return ready
    got = llm.as_dict(make(area_name, area_description, location_name, location_description)) or {}
    words = got.get("prompt")
    if isinstance(words, (list, tuple)):
        words = ", ".join(str(word).strip() for word in words if str(word).strip())
    if not isinstance(words, str) or not words.strip():
        return None
    with _turn()["lock"]:                       # プロンプトを待っている間に、ゲームが描いたかもしれない
        path = ready if os.path.isfile(ready) else draw(world_name, location_name, words)
    return path if isinstance(path, str) and path else None


def portrait_files(world_name, name):
    """人物の立ち絵と顔の絵 `{"fullbody": パス, "face": パス}`。どちらかが無ければ None。描いている途中は呼ばない。"""
    folder = os.path.join(saves.worlds_dir(), str(world_name), "characters", str(name))
    found = {"fullbody": os.path.join(folder, PORTRAIT_FILE), "face": os.path.join(folder, FACE_FILE)}
    return found if all(os.path.isfile(path) for path in found.values()) else None


def draw_portrait(world_name, name, category, words):
    """人物の立ち絵を1枚描き、`portrait_files` の形で返す。描けなければ None。**裏のスレッドで呼ぶ**。

    ゲームが立ち絵を描くのは、その人物と初めて話した時。話す前に顔を見せたい MOD が先に描く。
    `category` は見た目の種類（`Character.category`）、`words` は外見の語の並び（`Character.look`）。
    絵はゲームと同じ `worlds\\<世界>\\characters\\<名前>` に置かれ、ゲームは次からその絵を使う。
    もう在れば描かない。画像生成の例外はそのまま投げる。
    """
    draw = getattr(creature_module(), PORTRAIT_ENTRANCE, None)
    if not callable(draw) or not name or not words:
        return None
    with _turn()["lock"]:                       # 描いている途中のファイルを見ないよう、順番を持ってから確かめる
        if portrait_files(world_name, name) is None:
            draw(world_name, name, category, [str(word) for word in words])
        return portrait_files(world_name, name)
