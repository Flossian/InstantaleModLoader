# -*- coding: utf-8 -*-
"""343_stable_diffusion の下絵の渡し方（`initimage.py`）をゲーム抜きで通す。

    python tools/tests/test_sd_initimage.py

見ているもの: 1バイトずつ詰める処理と同じポインタ・寸法・中身になる、比べるのは1回だけ、
形や中身が違えばゲームの処理のまま、読めない絵はゲームの処理の例外を出す、配列が先に消えない。
"""
import ctypes
import gc
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, os.pardir, os.pardir, "runtime", "mods", "343_stable_diffusion", "initimage.py")
spec = importlib.util.spec_from_file_location("initimage_under_test", PATH)
II = importlib.util.module_from_spec(spec)
spec.loader.exec_module(II)

try:
    from PIL import Image
except ImportError:
    print("Pillow が無いので飛ばす")
    raise SystemExit(0)

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Game(object):
    """sdcpp のラッパーの同じ部分。`calls` はゲームの処理が呼ばれた回数。"""

    tuple_format = True

    def __init__(self):
        self.calls = []

    def _format_image(self, image, channel=3):
        if isinstance(image, str):
            raise FileNotFoundError(image)
        image = image.convert("L" if channel == 1 else "RGB")
        return (image, image.width, image.height) if self.tuple_format else image

    def _cast_image(self, image, channel=3):
        self.calls.append(getattr(image, "size", image))
        got = self._format_image(image, channel)
        image = got[0] if isinstance(got, tuple) else got
        data = image.tobytes()
        return (ctypes.cast((ctypes.c_byte * len(data))(*data), ctypes.POINTER(ctypes.c_uint8)),
                image.width, image.height)


def picture(mode="RGB", size=(96, 64)):
    count = size[0] * size[1] * len(mode)
    return Image.frombytes(mode, size, bytes((i * 7) % 256 for i in range(count)))


def run(cls, orig=None):
    told = []
    hook = II.make_hook(lambda *args: told.append(args))
    game = cls()
    return game, told, lambda *args, **kwargs: hook(orig or cls._cast_image, game, *args, **kwargs)


def content(got, channel=3):
    return ctypes.string_at(got[0], got[1] * got[2] * channel)


for as_tuple in (True, False):
    class Shape(Game):
        tuple_format = as_tuple

    label = "整えた絵を組で返す版" if as_tuple else "整えた絵だけを返す版"
    game, told, call = run(Shape)
    for mode in ("RGB", "RGBA", "L"):
        image = picture(mode)
        for channel in (3, 1):
            want = Game()._cast_image(image, channel)
            got = call(image, channel=channel)
            check("{}: {} を {} チャンネルで渡して同じ結果".format(label, mode, channel),
                  type(got[0]) is type(want[0]) and got[1:] == want[1:]
                  and content(got, channel) == content(want, channel))
    check(label + ": 比べるのはチャンネル数ごとに1回、小さな絵だけ",
          game.calls == [II.SAMPLE_SIZE] * 2 and told == [(3, True, None), (1, True, None)], (game.calls, told))

game, told, call = run(Game)
got = call(picture())
want = content(Game()._cast_image(picture()))
gc.collect()
junk = [bytes(96 * 64 * 3) for _ in range(50)]
check("ポインタを持っている間は配列が残る", content(got) == want)


class Swapped(Game):
    def _cast_image(self, image, channel=3):
        data, width, height = Game._cast_image(self, image, channel)
        return data, height, width


class Pair(Game):
    def _cast_image(self, image, channel=3):
        return Game._cast_image(self, image, channel)[:2]


class Flipped(Game):
    def _cast_image(self, image, channel=3):
        return Game._cast_image(self, image.transpose(Image.Transpose.FLIP_TOP_BOTTOM), channel)


class Broken(Game):
    def _format_image(self, image, channel=3):
        raise AttributeError("gone")

    def _cast_image(self, image, channel=3):
        return "game"


for cls, label in ((Swapped, "縦横の順が違う"), (Pair, "戻り値の数が違う"), (Flipped, "中身が違う"),
                   (Broken, "整える処理が使えない")):
    game, told, call = run(cls)
    image = picture()
    got, want = call(image), cls()._cast_image(image)
    call(image)
    check(label + "ときはゲームの処理のまま、知らせは1回",
          (got == want if cls is Broken else got[1:] == want[1:] and type(got) is type(want))
          and [t[:2] for t in told] == [(3, False)], (got, told))

game, told, call = run(Game)
call(picture())
try:
    call("無い絵.png")
    check("読めない絵はゲームの処理の例外を出す", False)
except FileNotFoundError:
    check("読めない絵はゲームの処理の例外を出す", game.calls[-1] == "無い絵.png", game.calls)

print("\n失敗 {} 件".format(len(failures)))
if failures:
    raise SystemExit(1)
print("すべて通った")
