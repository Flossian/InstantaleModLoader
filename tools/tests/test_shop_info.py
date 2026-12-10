# -*- coding: utf-8 -*-
"""ローダの窓口 `shop_info`（店の事情を売買の画面を作る MOD へ渡す）をゲーム抜きで通す。

    python tools/tests/test_shop_info.py

  聞く     … 誰も置いていなければ None と空。app と残りの引数をそのまま渡す
  ask      … 登録の新しいものから聞き、最初の None でない答えを返す（0 と空文字は答えのうち）
  ask_all  … 古いものから聞き、並びは繋ぎ、1件の答えはそのまま足す
  差し替え … 同じ話題・同じ持ち主の登録は差し替える。話題が違えば別の登録
  用済み   … 登録した ctx が superseded になった登録は聞かない
  例外     … 関数が投げたら口を出さなかったものとみなし、errors に残す
  守り     … 関数でない・知らない話題は弾く。withdraw で下げる
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import shop_info  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Ctx:
    def __init__(self):
        self.old = False

    def superseded(self):
        return self.old


def raises(kind, fn):
    try:
        fn()
    except kind:
        return True
    return False


def main():
    shop_info.reset()
    app, widget = object(), object()
    check("誰も置いていなければ ask は None", shop_info.ask(shop_info.STANCE, app) is None)
    check("誰も置いていなければ ask_all は空", shop_info.ask_all(shop_info.ACTIONS, app, widget) == [])

    print("聞く")
    first, second = Ctx(), Ctx()
    seen = []
    shop_info.provide(shop_info.RESTOCK, "a", first, lambda *got: seen.append(got) or 5)
    check("app を渡して答えを返す", shop_info.ask(shop_info.RESTOCK, app) == 5 and seen == [(app,)], seen)
    shop_info.provide(shop_info.RESTOCK, "b", second, lambda _app: 0)
    check("新しい登録から聞く。0 は答えのうち", shop_info.ask(shop_info.RESTOCK, app) == 0)
    shop_info.provide(shop_info.RESTOCK, "b", second, lambda _app: None)
    check("None なら次の登録に聞く", shop_info.ask(shop_info.RESTOCK, app) == 5)
    check("話題が違えば別の登録", shop_info.ask(shop_info.REFUSAL, app, widget) is None)

    print("全部に聞く")
    shop_info.provide(shop_info.ACTIONS, "a", first, lambda a, w: [{"key": "steal", "widget": w}])
    shop_info.provide(shop_info.ACTIONS, "b", second, lambda a, w: {"key": "look"})
    rows = shop_info.ask_all(shop_info.ACTIONS, app, widget)
    check("古い登録から繋ぐ", [row["key"] for row in rows] == ["steal", "look"], rows)
    check("残りの引数も渡す", rows[0]["widget"] is widget, rows)

    print("用済み・例外")
    second.old = True
    check("用済みの登録は聞かない",
          [row["key"] for row in shop_info.ask_all(shop_info.ACTIONS, app, widget)] == ["steal"])
    shop_info.provide(shop_info.ACTIONS, "c", Ctx(), lambda a, w: 1 / 0)
    check("投げた登録は飛ばす",
          [row["key"] for row in shop_info.ask_all(shop_info.ACTIONS, app, widget)] == ["steal"])
    check("errors に残す", bool(getattr(sys, shop_info.STORE_ATTR)["errors"]))

    print("守り")
    check("関数でない物は弾く", raises(TypeError, lambda: shop_info.provide(shop_info.STANCE, "a", first, "x")))
    check("知らない話題は弾く（置く側）", raises(ValueError, lambda: shop_info.provide("mood", "a", first, len)))
    check("知らない話題は弾く（聞く側）", raises(ValueError, lambda: shop_info.ask("mood", app)))
    shop_info.withdraw(shop_info.RESTOCK, "a")
    check("下げた登録は聞かない", shop_info.ask(shop_info.RESTOCK, app) is None)
    shop_info.reset()


main()
print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("OK")
