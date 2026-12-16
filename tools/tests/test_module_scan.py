# -*- coding: utf-8 -*-
"""モジュールの一覧の走査（`patch.loaded_modules`・`rebind_aliases`）と、その静的検査をゲーム抜きで通す。

    python tools/tests/test_module_scan.py

  走査   … 回している間にモジュールが増減しても落ちない。範囲の外は引かない
  張り替え … 範囲の中の写しだけを張り替える
  検査   … `sys.modules` を直に回す形を拾い、名前だけの写しは通す（`check_mods.check_module_scan`）
"""
import os
import shutil
import sys
import tempfile
import types

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "runtime"))
sys.path.insert(0, os.path.join(_ROOT, "tools"))

import check_mods                                  # noqa: E402
from instantale_modloader import patch as P        # noqa: E402

failures = []


def check(label, ok, detail=""):
    if ok:
        print("  ok    {}".format(label))
    else:
        failures.append(label)
        print("  FAIL  {} {}".format(label, detail))


def put(name, **values):
    module = types.ModuleType(name)
    vars(module).update(values)
    sys.modules[name] = module
    return module


print("[走査]")
first, gone = put("scan_fake.a"), put("scan_fake.gone")
sys.modules["scan_fake.none"] = None
grown = []


def growing(name):
    # 走査の途中で、ほかのスレッドが import した・外した形を作る
    if len(grown) < 50:
        grown.append("scan_grown.m{}".format(len(grown)))
        put(grown[-1])
        sys.modules.pop("scan_fake.gone", None)
    return name.startswith("scan_fake.")


found = P.loaded_modules(growing)
check("回している間に増減しても落ちず、消えたものと None は入らない", found == [("scan_fake.a", first)], found)
check("条件を省くと全部", ("scan_fake.a", first) in P.loaded_modules() and len(P.loaded_modules()) > 50)

print("[張り替え]")


def old():
    pass


def new():
    pass


inside, owner, outside = put("scan_fake.b", copied=old, other=1), put("scan_fake.owner", fn=old), put("scan_other", copied=old)
rebound = P.rebind_aliases(old, new, skip=owner, scope={"scan_fake"})
check("範囲の中の写しだけを張り替える", rebound == ["scan_fake.b.copied"] and inside.copied is new
      and owner.fn is old and outside.copied is old, rebound)
# 範囲を省くとこの検査の変数 `old` も張り替わる（TECH.md §4.2）ので、並びの一致では見ない
check("範囲を省くと全部のモジュール", "scan_other.copied" in P.rebind_aliases(old, new, skip=owner)
      and outside.copied is new)

for name in [n for n in list(sys.modules) if n.startswith(("scan_fake", "scan_grown", "scan_other"))]:
    del sys.modules[name]

print("[検査]")
TMP = tempfile.mkdtemp(prefix="check_module_scan_")


def hits(source):
    path = os.path.join(TMP, "mod.py")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(source)
    return len(check_mods.check_module_scan(path))


for source in ("for n in sys.modules:\n    pass\n", "x = [n for n in sys.modules if n]\n",
               "x = sorted(n for n in _sys.modules)\n", "for n, m in list(sys.modules.items()):\n    pass\n",
               "x = list(sys.modules.values())\n"):
    check("拾う: " + source.split("\n")[0], hits(source) == 1, hits(source))
for source in ("for n in list(sys.modules):\n    pass\n", "x = sys.modules.copy().items()\n",
               "x = sys.modules.get('a')\n", "x = 'a' in sys.modules\n", "for n in app.modules:\n    pass\n"):
    check("通す: " + source.split("\n")[0], hits(source) == 0, hits(source))
shutil.rmtree(TMP, ignore_errors=True)

print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
