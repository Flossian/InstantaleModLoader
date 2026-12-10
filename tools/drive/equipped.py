# -*- coding: utf-8 -*-
"""主人公の持ち物と装備を並べる（読むだけ）。"""
from instantale_modloader import items


def main(say):
    p = app().player
    inv = items.inventory_of(p) or {}
    say("inventory {} keys".format(len(inv)))
    for k, it in inv.items():
        say("  inv {} {} type={} upg={}".format(k, getattr(it, "name", None), getattr(it, "item_type", None),
                                               getattr(it, "upgrade_level", None)))
    eq = getattr(p, "equipments", None)
    say("equipments {}".format({k: getattr(v, "name", v) for k, v in (eq or {}).items()}))
