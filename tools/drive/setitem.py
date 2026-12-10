# -*- coding: utf-8 -*-
# 主人公の持ち物の品の欄を書き換える。ARGS {"key": 鍵, "set": {欄: 値}, "attrs": {属性: 値}}


def main(say):
    from instantale_modloader import items
    it = (items.inventory_of(app().player) or {})[ARGS["key"]]
    for k, v in (ARGS.get("set") or {}).items():
        setattr(it, k, v)
    attrs = getattr(it, "attributes", None)
    if isinstance(attrs, dict):
        attrs.update(ARGS.get("attrs") or {})
    d = items.to_dict(it) or {}
    say("{} {} lv {} v{} {} {}".format(ARGS["key"], d.get("name"), d.get("upgrade_level"), d.get("value"), d.get("rarity"), d.get("attributes")))
