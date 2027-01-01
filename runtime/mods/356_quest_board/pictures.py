# -*- coding: utf-8 -*-
"""掲示板に貼る行き先の絵。Kivy は関数の中でだけ読む。"""


class Shelf(object):
    """画面を開いている間に読んだ絵。左の貼り紙と右の詳細、描き直した後の画面で同じ1枚を使い回す。"""

    def __init__(self):
        self.textures = {}

    def texture(self, path):
        """その絵のテクスチャ。読めなければ None（次に聞かれたら読み直す）。"""
        if path not in self.textures:
            from kivy.uix.image import Image
            texture = Image(source=path).texture
            if texture is None or not texture.width or not texture.height:
                return None
            self.textures[path] = texture
        return self.textures[path]

    def cover(self, path, shade=1.0):
        """枠いっぱいに敷く絵の部品（はみ出す分は切る）。読めなければ None。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget
        texture = self.texture(path)
        if texture is None:
            return None
        widget = Widget()
        with widget.canvas:
            Color(shade, shade, shade, 1)
            rect = Rectangle()

        def place(*_args):
            rect.pos, rect.size = widget.pos, widget.size
            if widget.width <= 0 or widget.height <= 0:
                return
            scale = max(widget.width / float(texture.width), widget.height / float(texture.height))
            w, h = widget.width / scale, widget.height / scale
            rect.texture = texture.get_region((texture.width - w) / 2.0, (texture.height - h) / 2.0, w, h)
        widget.bind(pos=place, size=place)
        place()
        return widget
