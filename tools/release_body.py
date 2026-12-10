# -*- coding: utf-8 -*-
"""リリースノートの各言語の版をつなぎ、GitHub の Release の本文を書き出す（TECH.md §2.7 の「リリースノート」）。

    python tools/release_body.py 1.24.0              dist\\1.24.0\\ の版をつなぐ
    python tools/release_body.py 1.24.0 --dir PATH   別のフォルダの版をつなぐ

読む物（`dist\\<版>\\`）:
  release_notes_v<版>.md          日本語の原文（要る）
  release_notes_v<版>.<コード>.md  訳（在る分だけ。コードは `en` / `zh-Hant` / `ru` …）
書く物:
  release_body_v<版>.md           Release の本文に貼る文

本文の形は、訳を `LANG_ORDER` の順に先頭へ並べて `<details>` で畳み、日本語を最後に開いて置く。
どの節も `<!-- lang:<コード> -->` の行で始める（読む側は `gui.split_note_languages`）。

訳ごとに原文と照合し、食い違えば本文を書かずに止まる:
  - 見出し（`#` `##` `###`）の数と深さの並び
  - 見出しの節ごとの、箇条書きの項目の数（字下げの深さごと）
  - 3桁の数（MOD の番号・本数）の集合
  - インラインコード（`…`）の集合
  - 地の文に日本語が残っていない（繁体字の訳は漢字を使うので、仮名だけを見る）
書いた本文を `split_note_languages` で分け直し、各言語の節が元のファイルと同じになるかも見る。
本文の字数が GitHub の上限の8割を超えたら知らせ、上限を超えたら止まる。
"""
from __future__ import annotations

import argparse
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

#: 訳を並べる順。ここに無いコードの訳は後ろにコード順で並べる。
LANG_ORDER = ("en", "zh-Hant", "ru")
#: 畳んだ見出しに出す言語の名前（その言語で書く）。
LANG_NAMES = {"en": "English", "zh-Hant": "繁體中文", "ru": "Русский"}
#: GitHub の Release の本文の上限（字）。
BODY_LIMIT = 125000
#: 上限のこの割合を超えたら知らせる（言語ごとの添付ファイルへ移る時期の目安）。
BODY_WARN = 0.8

SOURCE = "ja"
HEAD = re.compile(r"^(#{1,6})\s")
ITEM = re.compile(r"^( *)- ")
# 桁区切りのカンマ（数字に挟まれたもの）の前後は数の一部として除く。「318, 321」の列挙のカンマは区切り。
NUM3 = re.compile(r"(?<![\d.])(?<!\d,)(\d{3})(?![\d.])(?!,\d)")
CODE = re.compile(r"`([^`\n]+)`")
KANA = re.compile(r"[぀-ヿ]")


def notes_path(folder: str, version: str, code: str | None = None) -> str:
    name = "release_notes_v{}{}.md".format(version, "." + code if code else "")
    return os.path.join(folder, name)


def read(path: str) -> str:
    return io.open(path, encoding="utf-8").read().replace("\r\n", "\n")


def shape(text: str) -> dict:
    """照合に使う作り。"""
    heads, items = [], []
    for line in text.split("\n"):
        m = HEAD.match(line)
        if m:
            heads.append(len(m.group(1)))
            items.append({})
            continue
        m = ITEM.match(line)
        if m and items:
            depth = len(m.group(1)) // 2
            items[-1][depth] = items[-1].get(depth, 0) + 1
    return {"heads": heads, "items": items,
            "numbers": set(NUM3.findall(CODE.sub("", text))),
            "code": set(CODE.findall(text))}


def compare(ja: str, other: str) -> list[str]:
    """原文と訳の作りの食い違い。"""
    a, b = shape(ja), shape(other)
    problems = []
    if a["heads"] != b["heads"]:
        problems.append("見出しの数か深さが違う: 原文 {} / 訳 {}".format(a["heads"], b["heads"]))
    else:
        for i, (x, y) in enumerate(zip(a["items"], b["items"]), 1):
            if x != y:
                problems.append("{}個目の見出しの節で、箇条書きの数が違う: 原文 {} / 訳 {}".format(i, x, y))
    for label, key in (("3桁の数", "numbers"), ("インラインコード", "code")):
        lost, extra = a[key] - b[key], b[key] - a[key]
        if lost:
            problems.append("{}が訳に無い: {}".format(label, sorted(lost)))
        if extra:
            problems.append("{}が原文に無い: {}".format(label, sorted(extra)))
    left = [ln for ln in CODE.sub("", other).split("\n") if KANA.search(ln)]
    if left:
        problems.append("地の文に仮名が残っている: {}".format(left[0][:60]))
    return problems


def ordered(codes) -> list[str]:
    return [c for c in LANG_ORDER if c in codes] + sorted(c for c in codes if c not in LANG_ORDER)


def build(ja: str, translations: dict[str, str]) -> str:
    """Release の本文。訳を畳んで先頭に、日本語を最後に開いて置く。"""
    import gui
    parts = []
    for code in ordered(translations):
        parts += [gui.NOTES_LANG_LINE.format(code),
                  "<details><summary>{}</summary>".format(LANG_NAMES.get(code, code)),
                  translations[code].strip("\n"),
                  "</details>"]
    parts += [gui.NOTES_LANG_LINE.format(SOURCE), ja.strip("\n")]
    return "\n\n".join(parts) + "\n"


def find_translations(folder: str, version: str) -> dict[str, str]:
    prefix = "release_notes_v{}.".format(version)
    found = {}
    for name in sorted(os.listdir(folder)):
        if name.startswith(prefix) and name.endswith(".md"):
            code = name[len(prefix):-3]
            if code and code != SOURCE:
                found[code] = read(os.path.join(folder, name))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="リリースノートの各言語の版をつなぐ")
    ap.add_argument("version")
    ap.add_argument("--dir", help="版の置き場（既定は dist\\<版>）")
    args = ap.parse_args(argv)
    version = args.version.lstrip("v")
    folder = args.dir or os.path.join(ROOT, "dist", version)
    source = notes_path(folder, version)
    if not os.path.isfile(source):
        print("原文がありません: {}".format(source))
        return 1
    ja = read(source)
    translations = find_translations(folder, version)
    problems = []
    for code in ordered(translations):
        problems += ["{}: {}".format(code, p) for p in compare(ja, translations[code])]
        if code not in LANG_NAMES:
            problems.append("{}: 畳んだ見出しの言語の名前が LANG_NAMES に無い".format(code))
    body = build(ja, translations)
    import gui
    back = gui.split_note_languages(body)
    for code, text in [(SOURCE, ja)] + list(translations.items()):
        if back.get(code, "").strip("\n") != text.strip("\n"):
            problems.append("{}: 本文から分け直した節が元のファイルと違う".format(code))
    if len(body) > BODY_LIMIT:
        problems.append("本文が {} 字で、GitHub の上限 {} 字を超える".format(len(body), BODY_LIMIT))
    if problems:
        for p in problems:
            print(p)
        print("本文は書いていません。")
        return 1
    out = os.path.join(folder, "release_body_v{}.md".format(version))
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    print("{} を書き出した（{} 字、言語: {}）。".format(
        out, len(body), " / ".join(ordered(translations) + [SOURCE])))
    if len(body) > BODY_LIMIT * BODY_WARN:
        print("本文が上限の {:.0%} を超えた。言語ごとの添付ファイルへ移る時期の目安（TECH.md §2.7）。".format(BODY_WARN))
    return 0


if __name__ == "__main__":
    sys.exit(main())
