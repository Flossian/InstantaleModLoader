# -*- coding: utf-8 -*-
r"""下絵を sdcpp へ渡すときの停止を無くす部品。

ゲームの sdcpp のラッパー（`StableDiffusion._cast_image`）は、絵のバイト列を1つずつ数に直して C の配列へ入れる。
1024x1024 の下絵で約 0.23 秒かかり、その間は GIL を放さないので、ゲーム全体が止まっていた（VERIFICATION.md §3.186）。
同じ中身の配列を、まとめて写して作る。

戻り値の形はゲームの版で変わりうるので、最初の1回だけ小さな絵を両方の作り方に通し、
同じ結果になったときだけこちらを使う。違えばゲームの処理のまま。
"""
import ctypes

#: 作り方を比べる小さな絵の寸法。縦横を変えて、寸法の取り違えにも気づけるようにする。
SAMPLE_SIZE = (16, 8)

METHOD = "_cast_image"


def cast(owner, image, channel=3):
    """`owner._cast_image(image, channel)` と同じ `(ポインタ, 幅, 高さ)`。配列はポインタが持ち続ける。"""
    got = owner._format_image(image, channel)
    picture = got[0] if isinstance(got, tuple) else got
    data = picture.tobytes()
    width, height = picture.size
    if len(data) != width * height * channel:
        raise ValueError("{} byte(s) for {}x{}x{}".format(len(data), width, height, channel))
    array = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
    return ctypes.cast(array, ctypes.POINTER(ctypes.c_uint8)), width, height


def sample(channel):
    """比べるための、画素ごとに値の違う絵。"""
    from PIL import Image
    width, height = SAMPLE_SIZE
    count = width * height * 3
    picture = Image.frombytes("RGB", SAMPLE_SIZE, bytes(i % 251 for i in range(count)))
    return picture.convert("L") if channel == 1 else picture


def same(orig, owner, channel):
    """小さな絵で、ゲームの処理と `cast` の結果が同じか。"""
    theirs = orig(owner, sample(channel), channel)
    ours = cast(owner, sample(channel), channel)
    if type(theirs) is not type(ours) or len(theirs) != len(ours):
        return False
    size = SAMPLE_SIZE[0] * SAMPLE_SIZE[1] * channel
    return (type(theirs[0]) is type(ours[0]) and tuple(theirs[1:]) == tuple(ours[1:])
            and ctypes.string_at(theirs[0], size) == ctypes.string_at(ours[0], size))


def make_hook(on_checked):
    """`_cast_image` の包み。`on_checked(チャンネル数, 同じか, 例外)` を、チャンネル数ごとに1回呼ぶ。"""
    checked = {}

    def hook(orig, self, image, channel=3):
        if channel not in checked:
            error = None
            try:
                checked[channel] = same(orig, self, channel)
            except Exception as exc:
                checked[channel], error = False, exc
            on_checked(channel, checked[channel], error)
        if not checked[channel]:
            return orig(self, image, channel)
        try:
            return cast(self, image, channel)
        except Exception:
            return orig(self, image, channel)      # 読めない絵など。例外もゲームの処理のものを出す
    return hook
