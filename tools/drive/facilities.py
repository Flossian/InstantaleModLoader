# -*- coding: utf-8 -*-
"""今いる土地の区画と施設を並べる（読むだけ）。"""


def main(say):
    a = app()
    area = ui.current_area(a)
    nodes = getattr(area, "nodes", None)
    say("area {} nodes type {}".format(getattr(area, "name", None), type(nodes).__name__))
    entries = nodes.items() if isinstance(nodes, dict) else enumerate(nodes or [])
    for key, node in entries:
        facs = getattr(node, "facilities", None)
        say("node {} {} facilities {}".format(key, getattr(node, "name", None), type(facs).__name__))
        fentries = facs.items() if isinstance(facs, dict) else enumerate(facs or [])
        for fkey, fac in fentries:
            say("  fac {} id={} {} ({}) choices={}".format(
                fkey, getattr(fac, "id", None), getattr(fac, "name", None),
                ui.facility_type_of(fac), getattr(fac, "choices", None)))
    p = a.player
    loc = getattr(p, "location", None)
    say("player node {}".format(getattr(p, "current_node", None) or getattr(p, "node", None)))
    say("buttons {}".format([b.get("text") if isinstance(b, dict) else b for b in (a.buttons or [])]))
