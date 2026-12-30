# -*- coding: utf-8 -*-
"""英語版の docs が日本語の原文と同じ作りかを見る（TECH.md §2.7）。

    python tools/check_docs_en.py               全部の組を見る（リリースの前に make_dist が呼ぶ）
    python tools/check_docs_en.py JA EN         1組だけ見る
    python tools/check_docs_en.py --stamp EN    作りが揃っていれば、原文の節ごとの印を EN の末尾に書く
    python tools/check_docs_en.py --stamp-from JA EN
                                                訳したときの原文の写し JA で印を書く（訳している間に原文が直されたとき）

組は `docs/README.md`・`TECH.md`・`GAME.md`・`CONTRIBUTING.md`・`tech/*.md`・`game/*.md` と `docs/en/` の同じ名前、各 MOD の `DOC.md` と `DOC.en.md`。
`docs/en/MODS.md`・`MODLIST.md` は `build_mods.py`・`list_mods.py` が組む生成物なのでここでは見ない。

見ること:
- 見出しの数・深さ・番号（`5.17` など）。`DOC.md` の1行目はフォルダ名
- コードの塊の数と行数。日本語を含まない行は1字も変えない（コメントの和文だけ訳してよい）
- 英数字だけのインラインコード（識別子・パス）は英語版にも残す
- リンク先と § の参照の集合。英語版のリンクは、行き先に英語版が在れば英語版を、無ければ原文と同じファイルを指す。
  `DOC.md` は `docs/MODS.md`、`DOC.en.md` は `docs/en/MODS.md` に綴じられるので、そこから見たリンクで書く
- 表の行数
- 設定の表の1列目が、設定画面に出る英語の名前（`mod.json` の `label`）と同じか
- 英語版の地の文に日本語が残っていない（残すならインラインコードに入れる）
- 末尾の印（`--stamp`）と今の原文の食い違い。原文を直した後に訳し直していない節を挙げる

日本語版の挙動と配布物の中身は変えない。英語版は原文の後を追う控えで、
直す時期はリリースごと。
止めるのは make_dist で、CI の配布物のビルドも make_dist を呼ぶので、遅れたまま push すると CI が落ちる。
"""
from __future__ import annotations

import json
import hashlib
import io
import os
import posixpath
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(ROOT, "docs")
#: 英語版の docs の置き場（原文と同じ名前で置く）。
EN_DIR = os.path.join(DOCS_DIR, "en")
MODS_DIR = os.path.join(ROOT, "runtime", "mods")

#: 英語版を持つ docs。MODS・MODLIST は生成物、VERIFICATION は日本語だけ。
DOC_PAIRS = ("README", "TECH", "GAME", "CONTRIBUTING")
#: 中の `*.md` の全部が英語版を持つフォルダ。
DOC_DIRS = ("tech", "game")

STAMP = re.compile(r"^<!-- ja-source: (.*) -->\s*$")
JP = re.compile(r"[　-ヿ㐀-鿿＀-￯]")
HEAD = re.compile(r"^(#{1,6})\s+(.*)$")
NUMBER = re.compile(r"^(\d+(?:\.\d+)*)\.?(?:\s|$)")
FOLDER = re.compile(r"^`([^`]+)`")
INLINE = re.compile(r"`[^`\n]+`")
LINK = re.compile(r"\]\(([^)\s]+)\)")
SECTION_REF = re.compile(r"§\s?(\d+(?:\.\d+)*)")
#: 日英の版を行き来するリンクの行（`English: [en/README.md]…` / `日本語: [README.md](../README.md)`）。
#: 互いに相手を指すので、リンク先と地の文の日本語の検査から外す。
LANG_LINK = re.compile(r"^(English|日本語): \[")


def read(path: str) -> str:
    return io.open(path, encoding="utf-8").read()


def body_of(text: str) -> str:
    """末尾の印の行を除いた本文。"""
    lines = text.rstrip("\n").split("\n")
    while lines and (STAMP.match(lines[-1]) or lines[-1] == ""):
        lines.pop()
    return "\n".join(lines) + "\n"


def stamp_of(text: str) -> dict:
    for line in reversed(text.rstrip("\n").split("\n")[-3:]):
        m = STAMP.match(line)
        if m:
            return dict(item.split("=", 1) for item in m.group(1).split() if "=" in item)
    return {}


def walk(text: str):
    """(行, コードの塊の中か) を順に返す。フェンスの行は塊の中に数える。"""
    fence = False
    for line in text.split("\n"):
        if line.startswith("```"):
            yield line, True
            fence = not fence
            continue
        yield line, fence


def headings(text: str) -> list:
    out = []
    for line, code in walk(text):
        m = None if code else HEAD.match(line)
        if m:
            title = m.group(2).strip()
            num = NUMBER.match(title)
            folder = FOLDER.match(title)
            out.append((len(m.group(1)), num.group(1) if num else "",
                        folder.group(1) if folder and len(out) == 0 else ""))
    return out


def code_blocks(text: str) -> list:
    blocks, cur, fence = [], None, False
    for line in text.split("\n"):
        if line.startswith("```"):
            if fence:
                blocks.append(cur)
                cur = None
            else:
                cur = []
            fence = not fence
            continue
        if fence:
            cur.append(line.rstrip())
    return blocks


def prose(text: str) -> list:
    """コードの塊の外の行。"""
    return [line for line, code in walk(text) if not code]


def inline_ascii(text: str) -> set:
    found = set()
    for line in prose(text):
        for span in INLINE.findall(line):
            if not JP.search(span):
                found.add(span)
    return found


def links(text: str, base: str, english: bool) -> set:
    """リンク先の集合（`docs/` から見たパス）。原文の側は、英語版が指すべき先に読み替える。"""
    out = set()
    for line in prose(text):
        if LANG_LINK.match(line):
            continue
        for target in LINK.findall(line):
            path = target.split("#", 1)[0]
            if not path or path.startswith(("http://", "https://", "mailto:")):
                continue
            full = posixpath.normpath(posixpath.join(base, path))
            if not english and os.path.exists(os.path.join(EN_DIR, full)):
                full = "en/" + full
            out.add(full)
    return out


def link_base(path: str) -> str:
    """そのファイルのリンクの起点（`docs/` から見たフォルダ）。綴じて使う `DOC*.md` は綴じた先。"""
    if os.path.basename(path).startswith("DOC."):
        return "en" if path.endswith(".en.md") else ""
    rel = os.path.relpath(os.path.dirname(os.path.abspath(path)), DOCS_DIR)
    return "" if rel == "." else rel.replace("\\", "/")


def section_refs(text: str) -> set:
    return set(SECTION_REF.findall("\n".join(prose(text))))


def table_rows(text: str) -> int:
    return sum(1 for line in prose(text) if line.lstrip().startswith("|"))


def sections(text: str) -> list:
    """見出しで切った (鍵, 本文の印)。鍵は見出しの通し番号と番号（在れば）。"""
    parts, cur, key, n = [], [], "0", 0
    for line, code in walk(text):
        m = None if code else HEAD.match(line)
        if m:
            parts.append((key, cur))
            n += 1
            num = NUMBER.match(m.group(2).strip())
            key = "%d:%s" % (n, num.group(1)) if num else str(n)
            cur = []
        cur.append(line)
    parts.append((key, cur))
    return [(k, hashlib.sha1("\n".join(lines).encode("utf-8")).hexdigest()[:10])
            for k, lines in parts]


def has_title(text: str) -> bool:
    """`DOC.md` の1行目が「# `フォルダ名`：題」か（計測の DOC は題を持たない）。"""
    first = text.split("\n", 1)[0]
    return bool(re.match(r"^#\s+`[^`]+`\s*[:：]\s*\S", first))


def _first_cells(text: str) -> list:
    """表の行の1列目（見出しの下の線も1行に数える）。"""
    return [line.strip().strip("|").split("|")[0].strip() for line in prose(text) if line.lstrip().startswith("|")]


def _plain(name: str) -> str:
    """設定の名前を比べる形。飾りと空白と、英語版が添える日本語の名前（`` (`…`) ``）を外す。"""
    name = INLINE.sub(lambda m: "" if JP.search(m.group(0)) else m.group(0), name).replace("()", "")
    return re.sub(r"[\s`*\"“”]", "", name).lower()


def setting_names(ja: str, en: str, manifest: str) -> list:
    """設定の表で、英語版の名前が設定画面と違う行の文。日本語版の1列目が設定の名前と同じ行だけを見る。"""
    try:
        settings = json.loads(read(manifest)).get("settings") or {}
    except (OSError, ValueError):
        return []
    norm = lambda name: re.sub(r"[\s`*「」]", "", name)    # noqa: E731
    labels = {}
    for decl in settings.values():
        label = decl.get("label")
        if isinstance(label, dict) and label.get("ja") and label.get("en"):
            labels.setdefault(norm(label["ja"]), label["en"])
    return ["%s → %s" % (b, labels[norm(a)]) for a, b in zip(_first_cells(ja), _first_cells(en))
            if norm(a) in labels and _plain(b) != _plain(labels[norm(a)])]


def compare(ja_path: str, en_path: str) -> list:
    """食い違いの文の一覧。空なら揃っている。"""
    if not os.path.isfile(en_path):
        return ["英語版が無い"]
    if not os.path.isfile(ja_path):
        return ["原文が無い"]
    ja, en_text = read(ja_path), read(en_path)
    en = body_of(en_text)
    problems = []

    hj, he = headings(ja), headings(en)
    if len(hj) != len(he):
        problems.append("見出しの数が違う（日本語 %d / 英語 %d）" % (len(hj), len(he)))
    for i, (a, b) in enumerate(zip(hj, he)):
        if a != b:
            problems.append("見出し %d 個目の深さ・番号が違う（%r / %r）" % (i + 1, a, b))
            break

    cj, ce = code_blocks(ja), code_blocks(en)
    if len(cj) != len(ce):
        problems.append("コードの塊の数が違う（%d / %d）" % (len(cj), len(ce)))
    for i, (a, b) in enumerate(zip(cj, ce)):
        if len(a) != len(b):
            problems.append("コードの塊 %d 個目の行数が違う（%d / %d）" % (i + 1, len(a), len(b)))
            continue
        for la, lb in zip(a, b):
            if not JP.search(la) and la != lb:
                problems.append("コードの塊 %d 個目の日本語の無い行が変わった: %r" % (i + 1, la[:80]))
                break

    lost = sorted(inline_ascii(ja) - inline_ascii(en))
    if lost:
        problems.append("インラインコードが消えた: %s" % " ".join(lost[:8])
                        + (" ほか %d 件" % (len(lost) - 8) if len(lost) > 8 else ""))

    lj, le = links(ja, link_base(ja_path), False), links(en, link_base(en_path), True)
    if lj != le:
        problems.append("リンク先が違う（日本語だけ: %s / 英語だけ: %s）"
                        % (sorted(lj - le), sorted(le - lj)))

    sj, se = section_refs(ja), section_refs(en)
    if sj != se:
        problems.append("§ の参照が違う（日本語だけ: %s / 英語だけ: %s）"
                        % (sorted(sj - se), sorted(se - sj)))

    tj, te = table_rows(ja), table_rows(en)
    if tj != te:
        problems.append("表の行数が違う（%d / %d）" % (tj, te))
    elif os.path.basename(ja_path) == "DOC.md":
        wrong = setting_names(ja, en, os.path.join(os.path.dirname(ja_path), "mod.json"))
        if wrong:
            problems.append("設定の名前が設定画面と違う（%d 行）: %s" % (len(wrong), " / ".join(wrong[:5])))

    left = []
    for line in prose(en):
        if LANG_LINK.match(line):
            continue
        bare = INLINE.sub("", line)
        if JP.search(bare):
            left.append(line.strip()[:60])
    if left:
        problems.append("地の文に日本語が残っている（%d 行。残すならインラインコードに）: %s"
                        % (len(left), " / ".join(left[:3])))

    if os.path.basename(ja_path) == "DOC.md" and not has_title(ja):
        # 計測（2xx）の DOC は見出しに説明が続かず、本文の1行が MODS.md の表の1セルになる
        body_en = [line for line in en.split("\n")[1:] if line.strip()]
        if len(body_en) != 1:
            problems.append("計測の DOC は説明を1行で書く（今 %d 行）" % len(body_en))
        if en.split("\n", 1)[0] != ja.split("\n", 1)[0]:
            problems.append("計測の DOC の1行目はフォルダ名だけ（原文と同じ）")
    elif os.path.basename(ja_path) == "DOC.md" and not has_title(en):
        problems.append("1行目が「# `フォルダ名`: 英語の題」になっていない")

    stamp = stamp_of(en_text)
    if not problems and stamp:
        now = dict(sections(ja))
        if set(now) != set(stamp):
            problems.append("原文の節の並びが訳したときと違う（訳し直す）")
        else:
            stale = [k for k in now if now[k] != stamp[k]]
            if stale:
                problems.append("訳した後に原文が変わった節: %s" % " ".join(stale[:12])
                                + (" ほか %d 節" % (len(stale) - 12) if len(stale) > 12 else ""))
    elif not problems and not stamp:
        problems.append("末尾の印が無い（作りを確かめてから --stamp で書く）")
    return problems


def stamp(en_path: str, ja_path: str = "") -> int:
    """印を書く。`ja_path` を渡すと、その原文（訳したときの写し）で書く。

    訳している間に原文が直されたとき、訳した時点の写しで印を書けば、
    その後に直された節を次の検査が挙げる（今の原文で書くと、訳していない直しまで済んだことになる）。
    """
    ja_path = ja_path or ja_of(en_path)
    problems = [p for p in compare(ja_path, en_path) if not p.startswith("末尾の印が無い")
                and not p.startswith("訳した後に") and not p.startswith("原文の節の並び")]
    if problems:
        for p in problems:
            print("  %s" % p)
        print("作りが揃っていないので印は書かない: %s" % en_path)
        return 1
    body = body_of(read(en_path))
    mark = " ".join("%s=%s" % kv for kv in sections(read(ja_path)))
    io.open(en_path, "w", encoding="utf-8", newline="\n").write(
        body + "\n<!-- ja-source: %s -->\n" % mark)
    print("印を書いた: %s" % en_path)
    return 0


def ja_of(en_path: str) -> str:
    """英語版のパスから原文のパス（`docs/en/X.md` → `docs/X.md`、`DOC.en.md` → `DOC.md`）。"""
    full = os.path.abspath(en_path)
    rel = os.path.relpath(full, EN_DIR)
    if not rel.startswith(".."):
        return os.path.join(DOCS_DIR, rel)
    if en_path.endswith(".en.md"):
        return en_path[: -len(".en.md")] + ".md"
    raise SystemExit("英語版は docs/en/ の中か *.en.md: %s" % en_path)


def pairs() -> list:
    out = [(os.path.join(DOCS_DIR, n + ".md"), os.path.join(EN_DIR, n + ".md"))
           for n in DOC_PAIRS]
    for folder in DOC_DIRS:
        # どちらかにしか無いファイルも挙げる
        names = {n for d in (DOCS_DIR, EN_DIR) if os.path.isdir(os.path.join(d, folder))
                 for n in os.listdir(os.path.join(d, folder)) if n.endswith(".md")}
        out += [(os.path.join(DOCS_DIR, folder, n), os.path.join(EN_DIR, folder, n)) for n in sorted(names)]
    # 配布する MOD だけ（`load_order.json` に在るもの。`build_mods.py` が綴じるのと同じ範囲）
    with io.open(os.path.join(MODS_DIR, "load_order.json"), encoding="utf-8") as fh:
        order = json.load(fh).get("order") or []
    for folder in sorted(order):
        ja = os.path.join(MODS_DIR, folder, "DOC.md")
        if os.path.isfile(ja):
            out.append((ja, ja[: -len(".md")] + ".en.md"))
    return out


def main(argv) -> int:
    if argv[:1] == ["--stamp"]:
        return max([stamp(p) for p in argv[1:]] or [0])
    if argv[:1] == ["--stamp-from"] and len(argv) == 3:
        return stamp(argv[2], argv[1])
    if len(argv) == 2:
        todo = [(argv[0], argv[1])]
    else:
        todo = pairs()
    bad = 0
    for ja, en in todo:
        problems = compare(ja, en)
        if problems:
            bad += 1
            print(os.path.relpath(en, ROOT))
            for p in problems:
                print("  %s" % p)
    print("checked %d pair(s); problems: %d" % (len(todo), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
