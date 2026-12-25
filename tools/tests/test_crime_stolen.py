# -*- coding: utf-8 -*-
"""336_crime_overhaul の盗品の記録（theft.py）を、ゲーム抜きで通す。

    python tools/tests/test_crime_stolen.py

  売る     … 売れた品の記録だけを捨てる。ほかの盗品の記録は残る
  預ける   … 手持ちに無い間に別の品を売っても記録は残り、引き出すと盗品に戻る
  渡す     … 店の中で仲間に渡した品は、売れたことにしない
  番号     … 離れていた間に番号を使い回した別の品は、盗品にしない
  数       … 戻らない品の記録は上限で古いものから捨てる
"""
import importlib
import os
import sys
import threading
import types

from modkit import BaseCtx, mod_folder

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

PACKAGE = "crime_overhaul_stolen_parts"
package = types.ModuleType(PACKAGE)
package.__path__ = [mod_folder("_crime_overhaul")]
sys.modules[PACKAGE] = package
theft = importlib.import_module(PACKAGE + ".theft")
failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


class FakeCtx(BaseCtx):
    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())


class Worlds(object):
    """`state.WorldStore` の代わり（1つの周回だけ）。"""

    def __init__(self):
        self.lock = threading.RLock()
        self.bucket = {}
        self.saves = 0

    def playthrough(self, _app):
        return "世界×主人公"

    def load(self, _key):
        return self.bucket

    def save(self, _key, *_args):
        self.saves += 1
        return True


def thing(name):
    return types.SimpleNamespace(name=name, attributes={})


def holder(**inventory):
    return types.SimpleNamespace(inventory=types.SimpleNamespace(inventory=dict(inventory)), name="誰か")


SHOP = types.SimpleNamespace(id="5", owner="7", choices={theft.SHOP_CHOICE: None}, name="店")
HOME = types.SimpleNamespace(id="mod:330:0", owner=None, choices={}, name="家")


def setup():
    """ナイフ（1）と指輪（2）を店「9/5」から盗み、パン（3）は普通に持っている。"""
    knife, ring, bread = thing("ナイフ"), thing("指輪"), thing("パン")
    player, keeper, mate = holder(item_1=knife, item_2=ring, item_3=bread), holder(), holder()
    app = types.SimpleNamespace(player=player, world=types.SimpleNamespace(characters={"7": keeper, "20": mate}))
    ctx, worlds, here, moves = FakeCtx(), Worlds(), {"facility": SHOP}, {}
    worlds.bucket["stolen"] = {"item_1": {"shop": "9/5", "name": "ナイフ"}, "item_2": {"shop": "9/5", "name": "指輪"}}
    theft.ui.find_app = lambda: app
    theft.ui.facility_owner = lambda _app, facility: (facility.owner, keeper)
    theft.ui.area_id_of = lambda _area: "8"               # 盗んだ店とは別の土地
    theft.ui.current_area = lambda _app: None
    theft.ui.party_member_ids = lambda _app: ["20"]
    theft.shop_info.provide = lambda *a, **k: None
    theft.twin_windows.on = lambda owner, _ctx, _kinds, before=None, after=None, write=None: moves.update(
        before=before, after=after)
    theft.loads.on = lambda _owner, _ctx, _kinds, after=None, write=None: moves.update(loaded=after)
    env = types.SimpleNamespace(
        ctx=ctx, write=lambda _line: None, screen=types.SimpleNamespace(schedule=lambda fn: fn()), worlds=worlds,
        cfg=types.SimpleNamespace(THEFT_ENABLED=True, STOLEN_SELL_PCT=50, FENCE_PCT=70), owner="336_crime_overhaul",
        fence={"broker": None}, price_layers=[], refresh_gold=lambda _app: None, call_guards=lambda *a: None,
        current_facility=lambda _app: here["facility"], on_text=lambda *a, **k: None, stolen_entry=None)
    theft.install(env)

    def move(item, source, target, key=None):
        """ゲームの `change_inventory`（品を持ち物から持ち物へ動かす）。"""
        call = types.SimpleNamespace(app=app, item=item, memo=None)
        call.memo = moves["before"](call)
        found = theft_key(source, item)
        if found is not None:
            del source.inventory.inventory[found]
        target.inventory.inventory[key or found] = item
        moves["after"](call)

    def sell(item):
        """売りの承認。ゲームはこの中で品を店の主へ移す。"""
        ctx.hooks["scripts.hud.new_hud:InventoryItem.sell_item"](
            lambda _self, *_a, **_k: move(item, player, keeper), types.SimpleNamespace(item_instance=item))

    return types.SimpleNamespace(app=app, env=env, ctx=ctx, worlds=worlds, here=here, move=move, sell=sell, player=player,
                                 keeper=keeper, mate=mate, knife=knife, ring=ring, bread=bread,
                                 load=lambda: moves["loaded"](types.SimpleNamespace(app=app)))


def theft_key(who, item):
    return next((key for key, value in who.inventory.inventory.items() if value is item), None)


def stolen(game):
    return sorted(game.worlds.bucket.get("stolen") or {})


print("売る")
game = setup()
check("前提: 盗んだ2品が盗品", game.env.stolen_entry(game.app, game.knife) is not None
      and game.env.stolen_entry(game.app, game.bread) is None)
game.sell(game.knife)
check("売れた品の記録だけを捨てる", stolen(game) == ["item_2"], game.worlds.bucket)
game.sell(game.bread)
check("盗品でない品を売っても、残りの盗品の記録は残る", stolen(game) == ["item_2"], game.worlds.bucket)
check("手持ちの盗品には離れた印を付けない", "away" not in game.worlds.bucket["stolen"]["item_2"], game.worlds.bucket)
game.move(game.ring, game.player, game.keeper)
check("確認を通らずに売れた品の記録も捨てる", stolen(game) == [], game.worlds.bucket)
check("例外を出していない（売る）", not game.ctx.errors, game.ctx.errors)

print("預ける")
game = setup()
storage = holder()
game.here["facility"] = HOME
game.move(game.knife, game.player, storage)
game.here["facility"] = SHOP
game.sell(game.bread)
check("預けた盗品の記録は、別の品を売っても残る", stolen(game) == ["item_1", "item_2"], game.worlds.bucket)
rebuilt = thing("ナイフ")                                  # 保管庫は開くたびに品を作り直す
storage.inventory.inventory["item_1"] = rebuilt
game.here["facility"] = HOME
game.move(rebuilt, storage, game.player)
check("引き出すと盗品に戻る", (game.env.stolen_entry(game.app, rebuilt) or {}).get("shop") == "9/5", game.worlds.bucket)
game.here["facility"] = SHOP
game.sell(game.ring)
check("戻った品の離れた印は外れる", game.worlds.bucket["stolen"] == {"item_1": {"shop": "9/5", "name": "ナイフ"}},
      game.worlds.bucket)
check("例外を出していない（預ける）", not game.ctx.errors, game.ctx.errors)

print("渡す")
game = setup()
game.move(game.knife, game.player, game.mate)
check("店の中で仲間に渡した品の記録は残る", stolen(game) == ["item_1", "item_2"], game.worlds.bucket)
game.move(game.knife, game.mate, game.player)
check("返ってくれば盗品のまま", game.env.stolen_entry(game.app, game.knife) is not None, game.worlds.bucket)

print("番号")
game = setup()
del game.player.inventory.inventory["item_1"]               # 使った
game.sell(game.bread)
other = thing("真珠")
game.player.inventory.inventory["item_1"] = other
check("離れていた間に番号を使い回した別の品は盗品にしない", game.env.stolen_entry(game.app, other) is None,
      game.worlds.bucket)
game.sell(game.ring)
check("その記録は次の売り買いで捨てる", stolen(game) == [], game.worlds.bucket)

game = setup()
del game.player.inventory.inventory["item_1"]               # 盗む前のセーブに戻した
game.load()
game.player.inventory.inventory["item_1"] = other
check("盗む前のセーブに戻した後、同じ番号で手に入れた別の品は盗品にしない",
      game.env.stolen_entry(game.app, other) is None and game.env.stolen_entry(game.app, game.ring) is not None,
      game.worlds.bucket)
game.player.inventory.inventory["item_1"] = game.knife      # 盗んだ後のセーブへ帰った
game.load()
check("盗んだ後のセーブへ帰れば盗品のまま", game.env.stolen_entry(game.app, game.knife) is not None, game.worlds.bucket)

print("数")
rows = {str(n): {"shop": "9/5", "name": "品"} for n in range(theft.AWAY_KEEP + 5)}
kept = theft.review(rows, {"0": "品"})
check("手持ちに無い記録は上限まで。古いものから捨てる", len(kept) == theft.AWAY_KEEP + 1 and "0" in kept and "1" not in kept
      and str(theft.AWAY_KEEP + 4) in kept, len(kept))
check("渡した記録は書き換えない", all("away" not in entry for entry in rows.values()))

print()
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    sys.exit(1)
print("all checks passed")
