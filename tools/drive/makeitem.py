# -*- coding: utf-8 -*-
# 試し用の品を、手本の品の辞書を写して主人公の持ち物に作る。ARGS {"from": 鍵, "key": 新しい鍵, "set": {欄: 値}, "attrs": {属性: 値}}


def main(say):
    import json
    from instantale_modloader import items
    a = app(); p = a.player
    inv = items.inventory_of(p)
    src = items.to_dict(inv[ARGS["from"]])
    data = json.loads(json.dumps(src, default=str))
    data.update(ARGS.get("set") or {})
    attrs = dict(data.get("attributes") or {})
    attrs.update(ARGS.get("attrs") or {})
    data["attributes"] = attrs
    key = ARGS["key"]
    item = a.generate_item_from_dict(dict(data), key, p)
    inv = items.inventory_of(p)
    if inv.get(key) is None and item is not None:
        inv[key] = item
    d = items.to_dict(inv.get(key)) or {}
    say("made {} {} {} v{} {} {}".format(key, d.get("name"), d.get("item_type"), d.get("value"), d.get("rarity"), d.get("attributes")))
    say("keys {}".format(sorted(src.keys())))
