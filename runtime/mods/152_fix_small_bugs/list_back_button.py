# -*- coding: utf-8 -*-
"""修正: 一覧の画面の「戻る」に、後ろの一覧の枠や文字が透けない。

## 原因（VERIFICATION.md §3.190）

世界の一覧と、世界・主人公・プリセットの削除の画面は、画面いっぱいの一覧の上に「戻る」を重ねて置く。
ゲームは「戻る」に半透明の暗い塗りと枠を付けるが、この4つの画面だけは枠しか付けていない。
一覧が画面の下まで届くと、最後の行の枠や文字がボタンの中に透ける。
プリセットの削除の画面では、下の枠線の代わりに左の枠線を2本引いていて、下の線が無い。

## 直し方

画面を組んだ直後に、「戻る」の下へ不透過の塗りを敷く。
色は、ほかの画面の「戻る」が黒い背景の上で見える色に合わせる。
プリセットの削除の画面だけ、足りない下の枠線をゲームと同じ色と太さで引く。
場所と大きさ、押したときの動きは変えない。
"""

from instantale_modloader import panels

LOG_BASENAME = "list_back_button.log"

#: 一覧の上に「戻る」を重ねる画面。どれも開くたびに組み直される。
SCREEN_TARGETS = (
    "scripts.hud.hud_world_choice:WorldChoiceScreen.__init__",
    "scripts.hud.hud_world_delete:WorldDeleteScreen.__init__",
    "scripts.hud.hud_character_delete:CharacterDeleteScreen.__init__",
    "scripts.hud.hud_preset_delete:PresetDeleteScreen.__init__",
)

#: ゲームの塗り (0.07, 0.06, 0.05, 不透明度 0.5) を黒に重ねた色。
BACK_COLOR = (0.035, 0.03, 0.025, 1.0)

#: 「戻る」に下の枠線が無い画面。
NO_BOTTOM_EDGE = "PresetDeleteScreen"
#: ゲームがボタンの枠線に使う色と太さ（px）。
EDGE_COLOR = (0.8, 0.78, 0.76, 1.0)
EDGE = 2


def back_buttons(screen):
    """画面の直下に置かれたボタン。一覧の行は ScrollView の中に在るので入らない。"""
    return [child for child in list(getattr(screen, "children", None) or ())
            if hasattr(child, "background_normal")]


def paint(screen):
    """「戻る」に塗りを敷き、敷いた数を返す。"""
    buttons = back_buttons(screen)
    for button in buttons:
        panels.fill(button, BACK_COLOR)
    return len(buttons)


def draw_bottom_edge(button):
    """ボタンの下の枠線を引く。Kivy はこの関数の中でだけ読む。"""
    from kivy.graphics import Color, Rectangle
    with button.canvas.after:
        Color(*EDGE_COLOR)
        line = Rectangle()

    def place(*_args):
        line.pos, line.size = button.pos, (button.width, EDGE)

    button.bind(pos=place, size=place)
    place()


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, unrepeated=True)

    def hook(target):
        name = target.split(":", 1)[1].split(".", 1)[0]

        @ctx.wrap(target, required=False)
        def list_screen(orig, self, *args, **kwargs):
            result = orig(self, *args, **kwargs)
            try:
                write("{}: filled {} button(s)".format(name, paint(self)))
                if name == NO_BOTTOM_EDGE:
                    for button in back_buttons(self):
                        draw_bottom_edge(button)
            except Exception:
                ctx.log_exc("list back button: cannot fill the button of {}".format(name))
            return result

    for target in SCREEN_TARGETS:
        hook(target)
