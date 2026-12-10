# -*- coding: utf-8 -*-
"""開いている ModalView をすべて閉じる。"""


def main(say):
    from kivy.uix.modalview import ModalView
    count = 0
    for child in list(Window.children):
        if isinstance(child, ModalView):
            child.dismiss()
            count += 1
    say("closed {}".format(count))
