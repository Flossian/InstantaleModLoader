# -*- coding: utf-8 -*-
"""同梱 MOD の早見表（`docs/MODLIST.md`）を `mod.json` から組む。

    python tools/list_mods.py            docs/MODLIST.md を書き出す
    python tools/list_mods.py --check    ずれていたら 1 で終わる（書かない）

一覧が手書きだと、MOD を足したときに更新し忘れる。
名乗り・種別・設定の数はすべて `mod.json` に在るので、そこから組めば
ずれようが無い（[MODS.md](../docs/MODS.md) は説明の本体で、こちらは索引）。

「何をするか」の1行は MODS.md の見出しから採る。
2箇所に同じ文を置かずに済み、詳細への行き先もその見出しへ張れる。
見出しの無い MOD（計測のほとんど）は `mod.json` の説明の1文目に落ちる。

作者は `mod.json` の `author`。**外部が絡む MOD だけ**を末尾の2節に出す
（提供を受けた MOD と、こちらの MOD へ提案を取り込んだもの。`mods_meta` の冒頭）
（欄にすると 8 割が空になるうえ、`author` はほとんどの MOD で同じ1名になる）。
誰の著作物かは NOTICE が持つ ― こちらはその索引で、
`tools/check_mods.py` が両者の食い違いを見る。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

import mods_meta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODS_DIR = os.path.join(ROOT, "runtime", "mods")
DOCS_DIR = os.path.join(ROOT, "docs")
OUT_NAME = "MODLIST.md"

#: 種別の並びと見出し。語彙はローダの `KINDS`（TECH.md §3.2.2）。
GROUPS = (
    ("core", "基盤", "ゲームは変えない。他が触る前の素の状態を押さえる。"),
    ("fix", "修正", "ゲームのバグ・不便を直す。"),
    ("feature", "追加", "ゲームに無かった遊びを足す。"),
    ("probe", "計測", "ゲームは変えない。`out\\` にログを残すだけ。"
                      "デバッグモードのときだけ読み込まれる。"),
)

HEADING = re.compile(r"^###\s+`([^`]+)`\s*[:：]\s*(.+?)\s*$")
TABLE_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*(.+?)\s*\|\s*$")


def anchor(heading: str) -> str:
    """GitHub が見出しに振る id。記号を落とし、空白を `-` にする。"""
    s = heading.lower()
    s = "".join(c for c in s if c.isalnum() or c in " -_")
    return s.strip().replace(" ", "-")


def mods_md(name: str = "MODS.md") -> tuple:
    """MODS.md から「フォルダ -> (1行, 見出しの id)」と、計測の表を読む（英語版は `en/MODS.md`）。"""
    path = os.path.join(DOCS_DIR, name)
    lines = io.open(path, encoding="utf-8").read().split("\n")
    head, table = {}, {}
    for line in lines:
        m = HEADING.match(line)
        if m:
            folder, tail = m.group(1), m.group(2)
            head[folder] = (tail, anchor("`%s`: %s" % (folder, tail)))
            continue
        m = TABLE_ROW.match(line)
        if m and re.match(r"^\d{3}_", m.group(1)):
            table[m.group(1)] = m.group(2)
    return head, table


def text(value) -> str:
    """`{"ja":..., "en":...}` でも素の文字列でも読む。"""
    if isinstance(value, dict):
        return value.get("ja") or value.get("en") or ""
    return value or ""


def first_sentence(s: str) -> str:
    s = s.strip()
    i = s.find("。")
    return s[:i] if i > 0 else s


def collect() -> list:
    order = json.load(io.open(os.path.join(MODS_DIR, "load_order.json"),
                              encoding="utf-8"))
    head, table = mods_md()
    out = []
    for n, folder in enumerate(order.get("order") or [], 1):
        path = os.path.join(MODS_DIR, folder, "mod.json")
        if not os.path.isfile(path):
            print("実体が無い: %s" % folder, file=sys.stderr)
            continue
        data = json.load(io.open(path, encoding="utf-8"))
        tail, link = head.get(folder, ("", ""))
        # 早見表なので1文で足りる。続きは MODS.md にある。
        what = tail or first_sentence(
            table.get(folder) or text(data.get("description")))
        out.append({
            "order": n,
            "folder": folder,
            "kind": (data.get("kind") or "").lower(),
            "name": text(data.get("name")) or folder,
            "what": what,
            "settings": len(data.get("settings") or {}),
            "debug": bool(data.get("debug")),
            "superseded": data.get("superseded") or "",
            "link": link,
            # 提供者（`SELF` 以外の作者）。自分の MOD では空。
            "contributors": mods_meta.contributors(data),
            "credit": mods_meta.credit_kind(data),
        })
    return out


def cell(s: str) -> str:
    """表の中で `|` が列の区切りに化けないようにする。"""
    return s.replace("|", "\\|")


def render(mods: list) -> str:
    counts = {}
    for m in mods:
        counts[m["kind"]] = counts.get(m["kind"], 0) + 1
    tally = " / ".join("%s %d" % (label, counts.get(key, 0))
                       for key, label, _ in GROUPS)

    L = []
    add = L.append
    add("# MOD 一覧")
    add("")
    add("同梱している MOD の早見表。")
    add("1本ずつの説明・設定・困ったときは [MODS.md](MODS.md)、")
    add("ローダと GUI の使い方は [README.md](README.md)。")
    add("")
    add("**この表は `tools/list_mods.py` が `mod.json` から組む。**")
    add("手で書き換えても次の生成で消える。")
    add("直す先は各 MOD の `mod.json` か MODS.md の見出し。")
    add("")
    add("同梱 %d 本（%s）。" % (len(mods), tally))
    given = [m for m in mods if m["credit"] in (mods_meta.GIVEN, mods_meta.SHARED)]
    proposed = [m for m in mods if m["credit"] == mods_meta.PROPOSED]
    if given:
        add("うち %d 本は外部の MOD 作者からの提供（下の「提供を受けた MOD」）。"
            % len(given))
    if proposed:
        add("ほかに %d 本は自作だが、外部からの提案を取り込んでいる"
            "（下の「提案を取り込んだ MOD」）。" % len(proposed))
    add("")
    add("並びはフォルダ名順。")
    add("適用順はこれとは別で、GUI の `順` 列（`load_order.json`）が持つ。")
    add("")
    add("「GUI の名前」は GUI の一覧に出る文字（`mod.json` の名乗り）で、")
    add("「何をするか」は MODS.md の見出し。")
    add("同じ文字になっている MOD もある。")
    add("")
    add("「設定」は GUI の `設定` 列から変えられる項目の数。")
    add("「状態」の空欄は、入れれば普通に効くもの。")
    add("`取込済` はゲーム本体がその版で同じ修正を取り込んだので降ろしたもので、")
    add("デバッグモードのときだけ読み込まれる（TECH.md §3.2.5）。")
    add("")

    for key, label, note in GROUPS:
        group = sorted((m for m in mods if m["kind"] == key),
                       key=lambda m: m["folder"])
        if not group:
            continue
        add("---")
        add("")
        add("## %s（%d本）" % (label, len(group)))
        add("")
        add(note)
        add("")
        if key == "probe":
            add("| フォルダ | 何を測るか |")
            add("|---|---|")
            for m in group:
                add("| `%s` | %s |" % (m["folder"], cell(m["what"])))
        else:
            add("| フォルダ | GUI の名前 | 何をするか | 設定 | 状態 |")
            add("|---|---|---|---|---|")
            for m in group:
                folder = ("[`%s`](MODS.md#%s)" % (m["folder"], m["link"])
                          if m["link"] else "`%s`" % m["folder"])
                state = "取込済 %s" % m["superseded"] if m["superseded"] else ""
                add("| %s | %s | %s | %s | %s |" % (
                    folder, cell(m["name"]), cell(m["what"]),
                    m["settings"] or "-", state))
        add("")

    if given:
        add("---")
        add("")
        # 見出しに本数を入れない。ここは MODS.md から名指しで張られる節で、
        # 本数を入れると**提供が1本増えるたびに行き先が変わる**。
        # 他の節（種別ごと）が本数を持っているのは、張られていないため。
        add("## 提供を受けた MOD")
        add("")
        add("外部の MOD 作者から提供を受けて同梱している %d 本。" % len(given))
        add("")
        add("番号の帯では数えられない。")
        add("いま提供を取り込む先は出どころの帯（`4xx`）だが、")
        add("その帯が出来る前に取り込んだものは種別どおりの帯に入っており、")
        add(r"番号を振り直すと遊んでいる人の `state\` と設定が"
            r"行方不明になるので動かしていない。")
        add("数える先は `mod.json` の `author` で、この表もそこから組む。")
        add("")
        add("権利の所在は [NOTICE](../NOTICE) が持つ。")
        add("提供者がここに居て NOTICE に居なければ `tools/check_mods.py` が止める。")
        add("")
        add("| フォルダ | 提供 | 取り込み |")
        add("|---|---|---|")
        for m in sorted(given, key=lambda m: m["folder"]):
            folder = ("[`%s`](MODS.md#%s)" % (m["folder"], m["link"])
                      if m["link"] else "`%s`" % m["folder"])
            note = ("提供者と共同" if m["credit"] == mods_meta.SHARED
                    else "そのまま取り込み")
            add("| %s | %s | %s |" % (
                folder, cell(mods_meta.credit(m["contributors"])), note))
        add("")

    if proposed:
        add("---")
        add("")
        add("## 提案を取り込んだ MOD")
        add("")
        add("MOD 自体はこちらの著作物で、機能の一部を外部からの提案（PR）で"
            "取り込んだ %d 本。" % len(proposed))
        add("上の「提供を受けた MOD」とは分けてある（出どころが違う）。")
        add("")
        add("権利の所在は [NOTICE](../NOTICE) が持つ。")
        add("")
        add("| フォルダ | 提案 |")
        add("|---|---|")
        for m in sorted(proposed, key=lambda m: m["folder"]):
            folder = ("[`%s`](MODS.md#%s)" % (m["folder"], m["link"])
                      if m["link"] else "`%s`" % m["folder"])
            add("| %s | %s |" % (
                folder, cell(mods_meta.credit(m["contributors"]))))
        add("")
    return "\n".join(L)


# --------------------------------------------------------------------------
# 英語版（`docs/en/MODLIST.md`）
# --------------------------------------------------------------------------
# 名前と説明は `mod.json` の英語、「何をするか」は `MODS.md` の見出し（`build_mods.py` が組む）。
OUT_NAME_EN = "en/MODLIST.md"

GROUPS_EN = {
    "core": ("Core", "Does not change the game. Captures the original state before other MODs touch it."),
    "fix": ("Fixes", "Fixes the game's bugs and inconveniences."),
    "feature": ("Features", "Adds gameplay the game did not have."),
    "probe": ("Probes", "Does not change the game. Only leaves logs in `out\\`. "
                        "Loaded only in debug mode."),
}


def text_en(value) -> str:
    """`text` の英語版。英語が無ければ日本語に落ちる。"""
    if isinstance(value, dict):
        return value.get("en") or value.get("ja") or ""
    return value or ""


def first_sentence_en(s: str) -> str:
    s = s.strip()
    i = s.find(". ")
    return s[:i] if i > 0 else s.rstrip(".")


def collect_en() -> list:
    """`collect` の英語版。並び・数・提供者は同じで、字だけ英語の側を読む。"""
    head, table = mods_md("en/MODS.md")
    out = []
    for m in collect():
        data = json.load(io.open(os.path.join(MODS_DIR, m["folder"], "mod.json"),
                                 encoding="utf-8"))
        tail, link = head.get(m["folder"], ("", ""))
        what = tail or first_sentence_en(
            table.get(m["folder"]) or text_en(data.get("description")))
        out.append(dict(m, name=text_en(data.get("name")) or m["folder"],
                        what=what, link=link))
    return out


def render_en(mods: list) -> str:
    counts = {}
    for m in mods:
        counts[m["kind"]] = counts.get(m["kind"], 0) + 1
    tally = " / ".join("%s %d" % (GROUPS_EN[key][0], counts.get(key, 0))
                       for key, _label, _ in GROUPS)

    L = []
    add = L.append
    add("# MOD List")
    add("")
    add("A quick reference of the bundled MODs.")
    add("For each MOD's description, settings, and troubleshooting, see [MODS.md](MODS.md);")
    add("for how to use the loader and its window, see [README.md](README.md).")
    add("")
    add("**This table is assembled by `tools/list_mods.py` from `mod.json`.**")
    add("Edits made here by hand are lost the next time it is generated.")
    add("Edit each MOD's `mod.json` or the heading of its `DOC.en.md` instead.")
    add("The Japanese original is [MODLIST.md](../MODLIST.md).")
    add("")
    add("%d bundled MODs (%s)." % (len(mods), tally))
    given = [m for m in mods if m["credit"] in (mods_meta.GIVEN, mods_meta.SHARED)]
    proposed = [m for m in mods if m["credit"] == mods_meta.PROPOSED]
    if given:
        add("%d of them were contributed by outside MOD authors "
            "(see \"MODs received from other authors\" below)." % len(given))
    if proposed:
        add("%d more are our own but took in proposals from outside "
            "(see \"MODs with accepted proposals\" below)." % len(proposed))
    add("")
    add("They are listed in folder name order.")
    add("The order they are applied in is separate, and is held by the `#` column of the MOD list window (`load_order.json`).")
    add("")
    add("\"Name in the window\" is the text shown in the MOD list window (the name in `mod.json`),")
    add("and \"What it does\" is the heading in MODS.md.")
    add("For some MODs the two are the same.")
    add("")
    add("\"Settings\" is the number of settings you can change from the `Settings` column of the window.")
    add("A blank \"State\" means the MOD simply works once enabled.")
    add("`Merged` means the game itself took in the same fix in that version, so the MOD was retired;")
    add("it is loaded only in debug mode (TECH.md §3.2.5).")
    add("")

    for key, _label, _note in GROUPS:
        label, note = GROUPS_EN[key]
        group = sorted((m for m in mods if m["kind"] == key),
                       key=lambda m: m["folder"])
        if not group:
            continue
        add("---")
        add("")
        add("## %s (%d)" % (label, len(group)))
        add("")
        add(note)
        add("")
        if key == "probe":
            add("| Folder | What it measures |")
            add("|---|---|")
            for m in group:
                add("| `%s` | %s |" % (m["folder"], cell(m["what"])))
        else:
            add("| Folder | Name in the window | What it does | Settings | State |")
            add("|---|---|---|---|---|")
            for m in group:
                folder = ("[`%s`](MODS.md#%s)" % (m["folder"], m["link"])
                          if m["link"] else "`%s`" % m["folder"])
                state = "Merged in %s" % m["superseded"] if m["superseded"] else ""
                add("| %s | %s | %s | %s | %s |" % (
                    folder, cell(m["name"]), cell(m["what"]),
                    m["settings"] or "-", state))
        add("")

    if given:
        add("---")
        add("")
        add("## MODs received from other authors")
        add("")
        add("The %d MODs bundled here that were contributed by outside MOD authors." % len(given))
        add("")
        add("They cannot be counted by number band.")
        add("Contributions now go into the band for their origin (`4xx`),")
        add("but those taken in before that band existed sit in the band for their kind,")
        add(r"and renumbering them would lose players' `state\` data and settings,"
            r" so they have not been moved.")
        add("What is counted is `author` in `mod.json`, and this table is built from it too.")
        add("")
        add("Who holds the rights is in [NOTICE](../../NOTICE).")
        add("If a contributor is listed here but not in NOTICE, `tools/check_mods.py` stops.")
        add("")
        add("| Folder | Contributed by | How it was taken in |")
        add("|---|---|---|")
        for m in sorted(given, key=lambda m: m["folder"]):
            folder = ("[`%s`](MODS.md#%s)" % (m["folder"], m["link"])
                      if m["link"] else "`%s`" % m["folder"])
            note = ("Finished jointly with the contributor" if m["credit"] == mods_meta.SHARED
                    else "Taken in as is")
            add("| %s | %s | %s |" % (folder, cell(", ".join(m["contributors"])), note))
        add("")

    if proposed:
        add("---")
        add("")
        add("## MODs with accepted proposals")
        add("")
        add("The %d MODs that are our own work but took in part of their features "
            "from an outside proposal (PR)." % len(proposed))
        add("They are kept apart from \"MODs received from other authors\" above (their origin differs).")
        add("")
        add("Who holds the rights is in [NOTICE](../../NOTICE).")
        add("")
        add("| Folder | Proposed by |")
        add("|---|---|")
        for m in sorted(proposed, key=lambda m: m["folder"]):
            folder = ("[`%s`](MODS.md#%s)" % (m["folder"], m["link"])
                      if m["link"] else "`%s`" % m["folder"])
            add("| %s | %s |" % (folder, cell(", ".join(m["contributors"]))))
        add("")
    return "\n".join(L)


def main(argv) -> int:
    stale = 0
    for name, build in ((OUT_NAME, lambda: render(collect())),
                        (OUT_NAME_EN, lambda: render_en(collect_en()))):
        path = os.path.join(DOCS_DIR, name)
        body = build()
        if "--check" in argv:
            old = io.open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
            if old != body:
                print("%s が古い。`python tools/list_mods.py` で作り直すこと。" % name)
                stale = 1
            else:
                print("%s は最新。" % name)
            continue
        io.open(path, "w", encoding="utf-8", newline="\n").write(body)
        print("%s を書き出した。" % path)
    return stale


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
