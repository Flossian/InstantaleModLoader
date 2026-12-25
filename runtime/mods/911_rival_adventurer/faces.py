# -*- coding: utf-8 -*-
"""人物の立ち絵から切り出した顔を並べる部品（`pick.py` の一覧と `window.py` の切り替え）。

立ち絵は 512×1024 や 704×1408 で、選ぶ画面には冒険者全員が並ぶ。
そのまま Kivy に読ませると画面が開くまで止まるので、別のスレッドで顔の辺りだけを切り出して小さくし、
出来た順に貼る。切り出した顔は、絵が描き直されるまで使い回す。
"""
import os
import threading
import weakref

from instantale_modloader import log_exc

#: 切り出した顔の大きさ（px）と、立ち絵のどこを切るか（幅に対する割合・上端の高さに対する割合）。
#: ゲームの立ち絵は縦長の全身で、頭は上から1割ほどの中央にある。
SIZE = (240, 208)
CROP_WIDTH, CROP_TOP = 0.62, 0.025
#: 選んでいない顔の明るさ。
DIMMED = 0.5

#: (パス, 更新時刻) → テクスチャ。
_CACHE = {}
_CLASSES = {}


def crop_box(width, height):
    """立ち絵の大きさから、顔を切り出す範囲 `(左, 上, 右, 下)`。"""
    w = width * CROP_WIDTH
    h = min(height * (1 - CROP_TOP), w * SIZE[1] / SIZE[0])
    left, top = (width - w) / 2.0, height * CROP_TOP
    return tuple(int(round(value)) for value in (left, top, left + w, top + h))


def cut(path):
    """顔の辺りを切り出した RGB のバイト列（`SIZE` の大きさ）。"""
    from PIL import Image
    with Image.open(path) as image:
        face = image.convert("RGBA").crop(crop_box(*image.size)).resize(SIZE, Image.LANCZOS)
    ground = Image.new("RGBA", SIZE, (15, 15, 20, 255))
    ground.alpha_composite(face)
    return ground.convert("RGB").tobytes()


def _key(path):
    """使い回すときの鍵。絵が無ければ None。"""
    try:
        return (path, os.stat(path).st_mtime_ns) if isinstance(path, str) and path else None
    except OSError:
        return None


def _face_class():
    """顔を枠いっぱいに敷く部品。Kivy はゲームの中でだけ読む。"""
    if "face" not in _CLASSES:
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget

        class Face(Widget):
            def __init__(self, key, dim=False, **kwargs):
                super().__init__(**kwargs)
                self.key, self.whole = key, None
                level = DIMMED if dim else 1
                with self.canvas:
                    self.tint = Color(level, level, level, 0)
                    self.rect = Rectangle()
                self.bind(pos=self.place, size=self.place)
                if key in _CACHE:
                    self.wear(_CACHE[key])

            def wear(self, texture):
                self.whole, self.tint.a = texture, 1
                self.place()

            def place(self, *_args):
                self.rect.pos, self.rect.size = self.pos, self.size
                texture = self.whole
                if texture is None or self.width <= 0 or self.height <= 0:
                    return
                scale = max(self.width / float(texture.width), self.height / float(texture.height))
                w, h = self.width / scale, self.height / scale
                self.rect.texture = texture.get_region((texture.width - w) / 2.0, texture.height - h, w, h)

        _CLASSES["face"] = Face
    return _CLASSES["face"]


def face(path, dim=False):
    """顔の部品。絵が無ければ None。まだ切り出していなければ、`fill_in` に渡すまで空のまま。"""
    key = _key(path)
    return _face_class()(key, dim) if key is not None else None


def fill_in(widgets):
    """まだ空の顔を別のスレッドで切り出し、出来た順に貼る。"""
    waiting = {}
    for widget in widgets:
        if widget is not None and widget.whole is None:
            waiting.setdefault(widget.key, []).append(weakref.ref(widget))
    if not waiting:
        return
    from kivy.clock import Clock

    def paste(key, data):
        from kivy.graphics.texture import Texture
        if key not in _CACHE:
            texture = Texture.create(size=SIZE, colorfmt="rgb")
            texture.blit_buffer(data, colorfmt="rgb", bufferfmt="ubyte")
            texture.flip_vertical()
            _CACHE[key] = texture
        for ref in waiting[key]:
            widget = ref()
            if widget is not None:
                widget.wear(_CACHE[key])

    def work():
        for key in waiting:
            try:
                data = cut(key[0])
            except Exception:
                log_exc("rival adventurer: cannot read a portrait")
                continue
            Clock.schedule_once(lambda _dt, key=key, data=data: paste(key, data), 0)
    threading.Thread(target=work, name="rival_faces", daemon=True).start()
