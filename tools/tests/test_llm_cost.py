# -*- coding: utf-8 -*-
"""LLM の使用量の警告（`mod.json` の `"cost"`）。TECH.md §3.1.6・§3.8。

- 宣言が均されて、設定画面と MOD の一覧に渡る形になる
- LLM を呼ぶ同梱の MOD には、MOD か設定のどちらかに警告がある（書き忘れを止める）
- 警告の文は日英が揃い、`cost_line` が付ける頭の言葉を含まない
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
for path in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "runtime")):
    sys.path.insert(0, path)
os.environ.setdefault("IML_LANG", "ja")

import build_mods  # noqa: E402
import instantale_modloader as ml  # noqa: E402
import modtool  # noqa: E402

MODS_DIR = os.path.join(ROOT, "runtime", "mods")
failed = []


def check(name, ok, detail=""):
    print("{} {}{}".format("OK " if ok else "NG ", name, "" if ok else "  " + str(detail)))
    if not ok:
        failed.append(name)


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


found = ml.discover(MODS_DIR)
manifests = found["manifests"]
bundled = sorted(name for name in os.listdir(MODS_DIR) if re.match(r"\d{3}_", name))

# ---- 均した形
top = manifests["311_npc_profile_memory"]
check("MOD の警告が均される", top["cost"]["ja"] and top["cost"]["en"], top.get("cost"))
check("頭の言葉は cost_line が付ける", modtool.cost_line(top, "ja").startswith("⚠ LLM の使用量が増える: 会話で"),
      modtool.cost_line(top, "ja"))
check("宣言が無ければ空", modtool.cost_line(manifests["345_date_display"], "ja") == "")
decl = manifests["132_npc_variety"]["settings"]["REWRITE"]
check("設定の警告が均される", "1人につき" in modtool.cost_line(decl, "ja") and "per resident" in decl["cost"]["en"], decl["cost"])

# ---- 入力欄の組（警告の行が増えても、続きに置く部品と重ならない）
import tkinter as tk  # noqa: E402

root = tk.Tk()
root.withdraw()
try:
    settings = manifests["354_rival_adventurer"]["settings"]
    keys = [key for key in settings if settings[key]["cost"]["ja"]][:2] + ["MAX_RIVALS"]
    holder = tk.Frame(root)
    form = modtool.Form(holder, dict((key, settings[key]) for key in keys if key in settings), lambda _key: "既定: 1")
    texts = [str(widget.cget("text")) for widget in holder.winfo_children() if widget.winfo_class() == "TLabel"]
    check("設定画面に警告の行が出る", sum(text.startswith("⚠ LLM の使用量が増える: ") for text in texts) == 2, texts)
    check("使った行の数が格子の行の数と一致する", form.rows == holder.grid_size()[1], (form.rows, holder.grid_size()))
finally:
    root.destroy()

# ---- 同梱の MOD
calls = re.compile(r"\bllm\.ask\(|\bask_llm\(")
silent, broken, asking = [], [], 0
for name in bundled:
    data = json.loads(read(os.path.join(MODS_DIR, name, "mod.json")))
    costs = [("", data.get("cost"))] + [(key, spec.get("cost")) for key, spec in (data.get("settings") or {}).items()]
    costs = [(key, cost) for key, cost in costs if cost is not None]
    for key, cost in costs:
        if not (isinstance(cost, dict) and cost.get("ja") and cost.get("en")) or any(
                "⚠" in text or text.endswith(("。", ".")) for text in cost.values()):
            broken.append((name, key))
    if data.get("kind") == "probe" or data.get("debug") or data.get("superseded"):
        continue
    sources = [os.path.join(folder, f) for folder, _dirs, files in os.walk(os.path.join(MODS_DIR, name))
               for f in files if f.endswith(".py")]
    if any(calls.search(read(path)) for path in sources):
        asking += 1
        if not costs:
            silent.append(name)
check("LLM を呼ぶ MOD には警告がある", asking > 20 and not silent, (asking, silent))
check("警告は日英が揃い、頭の言葉も句点も無い", not broken, broken)

# ---- MODS.md の節
lines = build_mods.cost_lines("311_npc_profile_memory", "ja")
check("MODS.md の節は MOD と設定の両方を並べる",
      lines[1] == "## LLM の使用量" and sum(line.startswith("- 設定「") for line in lines) == 2
      and any(line.startswith("- MOD を有効にすると: ") for line in lines), lines)
check("英語の節", build_mods.cost_lines("311_npc_profile_memory", "en")[1] == "## LLM usage")
check("警告の無い MOD には節を足さない", build_mods.cost_lines("345_date_display", "ja") == [])

print("\n{} failed".format(len(failed)))
sys.exit(1 if failed else 0)
