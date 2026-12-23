# -*- coding: utf-8 -*-
"""修正: 立ち絵の無い人物を映そうとしても、ゲームが落ちない。

## 原因（VERIFICATION.md §2.42）

`InstantaleApp.update_character_image` は、人物の立ち絵のパスを確かめずに画面の `image_portrait` へ入れる。
`image_portrait` は Kivy の `StringProperty` なので、立ち絵がまだ生成されていないか生成に失敗した人物では
`ValueError: None is not allowed` になる。
呼ぶのは Clock なので、例外はメインスレッドまで上がってゲームが終了する。

## 直し方

その例外だけを受け止め、ゲームの `remove_character_image` で立ち絵を消す。
消さないと、前に映していた人物の絵が残る。
立ち絵ができれば、ゲームが同じ関数で映し直す。
"""

from instantale_modloader import frames

LOG_BASENAME = "missing_portrait.log"
IMAGE_TARGET = "__main__:InstantaleApp.update_character_image"

#: 立ち絵のパスを受ける画面のプロパティ（例外の文に出る名前）。
PORTRAIT_PROPERTY = "image_portrait"


def is_missing_portrait(error):
    """立ち絵のパスが None だったための例外か。ほかの `ValueError` は受け止めない。"""
    text = str(error)
    return "None is not allowed" in text and PORTRAIT_PROPERTY in text


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)

    @ctx.wrap(IMAGE_TARGET, required=False, safe=True)
    def update_character_image(orig, self, *args, **kwargs):
        try:
            return orig(self, *args, **kwargs)
        except ValueError as error:
            if not is_missing_portrait(error):
                raise
        write("no portrait for {!r}; hid the picture".format(frames.arg(args, kwargs, "character_id", 0)))
        remove = getattr(self, "remove_character_image", None)
        if callable(remove):
            remove()
        return None
