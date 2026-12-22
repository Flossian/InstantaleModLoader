# -*- coding: utf-8 -*-
"""TECH と GAME の目次と `§` のリンクを作り、参照の行き先を確かめる。

    python tools/build_docs.py           目次とリンクを書き出す
    python tools/build_docs.py --check   ずれと行き先の無い参照があれば 1 で終わる（書かない）

本文は話題ごとに `docs/tech/*.md`・`docs/game/*.md` へ分け、`docs/TECH.md`・`docs/GAME.md` は入口と目次にしてある
（英語版は `docs/en/` の下に同じ名前で置く）。
番号の付いた見出し（`# 3.3.14 …` / `## 5.1 …`）が節で、どのファイルに在ってもよい。
ソースやほかの文書は `TECH.md §3.3.14` の形で番号だけを書く。節をほかのファイルへ移しても参照は直さなくてよい。

作るもの:
- 入口の `<!-- section-index: 3 -->` と `<!-- section-index: end -->` の間に、その章の節の一覧。
  手で書き換えても次の生成で消える
- 上の文書と README・CONTRIBUTING の中の `§3.9` を、その節のファイルへのリンクに置き換える。
  文書名の無い番号は自分の文書（tech なら TECH）、`GAME.md §2.9`・`VERIFICATION.md §3.88` は名指しの文書と読む。
  見出し・コード・同じファイルの中の節には付けない

確かめること（git が管理する全部のテキスト）:
- `TECH.md §x`・`GAME.md §x`・`README.md §x` の番号の見出しが在る
- `§3.9「見出し」` のように名前を添えた参照は、その節のファイルにその文が在る
- 同じ番号の見出しが2つ無い。英語版の番号が原文と同じ

検証の記録（`docs/verification/`）の側は `build_verification.py` が見る。
"""
from __future__ import annotations

import os
import posixpath
import re
import sys

import build_verification as bv

ROOT = bv.ROOT
DOCS_DIR = bv.DOCS_DIR
#: 入口の文書と、本文を置くフォルダ。
BOOKS = {"TECH": "tech", "GAME": "game"}
#: 1ファイルの文書。リンクを付け、番号を確かめるだけ（目次は作らない）。
SINGLE = ("README", "CONTRIBUTING")

HEAD = re.compile(r"^(#{1,6}) (\d+(?:\.\d+)*)\.? +(.*)$")
BEGIN = re.compile(r"^<!-- section-index: (\d+) -->$")
END = "<!-- section-index: end -->"
FENCE = bv.FENCE
#: この道具が付けたリンク。作り直す前に外す。
LINKED = re.compile(r"\[(§\d+(?:\.\d+)*)\]\([^)]*\)")
#: 行の終わりの文書名と、次の行の頭の番号（コメントの印は飛ばす）。
WRAPPED = re.compile(r"\b([A-Z][A-Z_]+)\.md`?\s*$")
WRAPPED_NEXT = re.compile(r"^[\s#:]*§")
#: 目次に載せる深さ（`3.3.14` まで。`2.13.1.1` は親の節から辿る）。
DEPTH = 3


def slug(title):
    """GitHub の見出しのアンカー。違う作りの表示でも、ファイルの先頭は開く。"""
    text = re.sub(r"[^\w\- ]", "", title.strip().lower())
    return text.replace(" ", "-")


class Book:
    """1つの文書（入口と、分けた本文）。`sections` は 番号 → (docs からのパス, 題, アンカー)。"""

    def __init__(self, name, lang=""):
        self.name, self.lang = name, lang
        base = "en/" if lang else ""
        self.entry = f"{base}{name}.md"
        self.files = [self.entry]
        folder = BOOKS.get(name)
        if folder:
            path = os.path.join(DOCS_DIR, base + folder)
            if os.path.isdir(path):
                self.files += [f"{base}{folder}/{n}" for n in sorted(os.listdir(path)) if n.endswith(".md")]
        self.sections, self.text, self.problems = {}, {}, []
        for rel in self.files:
            with open(os.path.join(DOCS_DIR, rel), encoding="utf-8", newline="") as f:
                self.text[rel] = f.read()
            fenced = False
            for i, line in enumerate(self.text[rel].split("\n")):
                if FENCE.match(line):
                    fenced = not fenced
                m = None if fenced else HEAD.match(line)
                if not m:
                    continue
                number, title = m.group(2), m.group(3).strip()
                if number in self.sections:
                    self.problems.append(f"docs/{rel}: §{number} が docs/{self.sections[number][0]} と重なる")
                anchor = "" if i == 0 else slug(line.lstrip("#"))
                self.sections[number] = (rel, title, anchor)

    def index_lines(self, chapter):
        here = posixpath.dirname(self.entry)
        out = []
        for number in sorted(self.sections, key=lambda n: [int(p) for p in n.split(".")]):
            rel, title, anchor = self.sections[number]
            parts = number.split(".")
            if parts[0] != str(chapter) or not 2 <= len(parts) <= DEPTH or rel == self.entry:
                continue
            target = posixpath.relpath(rel, here or ".") + (f"#{anchor}" if anchor else "")
            out.append(f"{'  ' * (len(parts) - 2)}- [{number} {title}]({target})")
        return out


def refs_in(line, own):
    """行の中の § 参照を (match, 文書名) で返す。文書名の無い番号は `own`（None なら飛ばす）。"""
    ctx, prev_end = None, 0
    for m in bv.TOKEN.finditer(line):
        doc = m.group(1) or m.group(2)
        if doc:
            ctx, prev_end = doc, m.end()
            continue
        if ctx is None or not bv.CHAIN.match(line[prev_end:m.start()]):
            ctx = None
        prev_end = m.end()
        name = ctx or own
        if name:
            yield m, name


def link_target(name, number, rel, books, verification):
    """§ の行き先を `rel` から見たパスで返す。同じファイルか、行き先が無ければ None。"""
    if name in books:
        found = books[name].sections.get(number)
        if not found or found[0] == rel:
            return None
        path, _, anchor = found
    elif name in bv.SERIES:
        major, _, rest = number.partition(".")
        found = verification.get((int(major), int(rest.split(".")[0]))) if rest else None
        if not found:
            return None
        path, anchor = f"verification/{found[0]}.md", ""
    else:
        return None
    return posixpath.relpath(path, posixpath.dirname(rel) or ".") + (f"#{anchor}" if anchor else "")


def render(book, rel, books, verification):
    """目次とリンクを作り直した本文。"""
    out, fenced, skip = [], False, False
    for line in book.text[rel].split("\n"):
        if skip:
            if line != END:
                continue
            skip = False
        if FENCE.match(line):
            fenced = not fenced
        out.append(line)
        if fenced:
            continue
        m = BEGIN.match(line)
        if m:
            out += book.index_lines(int(m.group(1)))
            skip = True
            continue
        if line.startswith(("#", "<!--")) or "§" not in line:
            continue
        line = LINKED.sub(r"\1", line)
        spans = [(p.start(), p.end()) for p in bv.PROTECT.finditer(line)]
        done, last = [], 0
        for ref, name in refs_in(line, book.name):
            if any(a <= ref.start() < b for a, b in spans):
                continue
            target = link_target(name, ref.group(3), rel, books, verification)
            if target:
                done += [line[last:ref.start()], f"[§{ref.group(3)}]({target})"]
                last = ref.end()
        out[-1] = "".join(done) + line[last:]
    if skip:
        book.problems.append(f"docs/{rel}: 目次の終わりの印（{END}）が無い")
    return "\n".join(out)


def check_refs(books, files, verification):
    """git が管理するテキストの中の参照の行き先を確かめる。"""
    own = {f"docs/{rel}": book.name for book in books.values() for rel in book.files}
    own.update({f"docs/en/{rel}": name for rel, name in
                ((r[len("docs/"):], n) for r, n in list(own.items()))})
    bad = []
    for rel in files:
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except UnicodeDecodeError:
            continue
        if "§" not in text:
            continue
        lines = text.split("\n")
        for lineno, line in enumerate(lines, 1):
            # 文書名と番号が行をまたいで離れた参照（コメントの折り返し）は、番号の行で見る。
            broken = WRAPPED.search(lines[lineno - 2]) if lineno > 1 else None
            if broken and WRAPPED_NEXT.match(line):
                line = f"{broken.group(1)}.md {WRAPPED_NEXT.sub('§', line)}"
            if rel in own:
                line = LINKED.sub(r"\1", line)
            for m, name in refs_in(line, own.get(rel)):
                if name in bv.SERIES and rel in own:
                    # リンクにした後の行は build_verification から見えないので、ここで見る。
                    if "." in m.group(3) and not link_target(name, m.group(3), rel[len("docs/"):], books, verification):
                        bad.append(f"{rel}:{lineno}: {name}.md §{m.group(3)} の行き先が無い")
                    continue
                book = books.get(name)
                if book is None:
                    continue
                found = book.sections.get(m.group(3))
                if found is None:
                    bad.append(f"{rel}:{lineno}: {name}.md §{m.group(3)} の行き先が無い")
                    continue
                named = bv.NAMED.match(re.sub(r"^\s*の\s*", "", line[m.end():]))
                if named and named.group(1) not in book.text[found[0]]:
                    bad.append(f"{rel}:{lineno}: {name}.md §{m.group(3)}「{named.group(1)}」が無い")
    return bad


def main(argv):
    check = "--check" in argv
    verification, _ = bv.load_sections()
    problems, stale, count = [], [], 0
    by_lang = {}
    for lang in ("", "en"):
        books = by_lang[lang] = {name: Book(name, lang) for name in (*BOOKS, *SINGLE)}
        for name, book in books.items():
            for rel in book.files:
                new = render(book, rel, books, verification)
                if new == book.text[rel]:
                    continue
                if check:
                    stale.append(rel)
                else:
                    with open(os.path.join(DOCS_DIR, rel), "w", encoding="utf-8", newline="") as f:
                        f.write(new)
                    book.text[rel] = new
                    print(f"  wrote docs/{rel}")
            if not lang and name in BOOKS:
                count += len(book.sections)
        for book in books.values():
            problems += book.problems
    if stale:
        shown = ", ".join(stale[:5]) + (f" ほか {len(stale) - 5} 件" if len(stale) > 5 else "")
        problems.append(f"目次かリンクが古い: {shown}（python tools/build_docs.py で作り直す）")
    for name, book in by_lang[""].items():
        other = by_lang["en"][name]
        lost = sorted(set(book.sections) ^ set(other.sections))
        if lost:
            problems.append(f"{name}: 原文と英語版で番号が違う: {' '.join(lost[:12])}")
    # 生成の途中でまだ git に載っていない本文も見る。
    files = {f"docs/{rel}" for books in by_lang.values() for b in books.values() for rel in b.files}
    problems += check_refs(by_lang[""], sorted(files | set(bv.tracked_files())), verification)
    for p in problems:
        print("  " + p)
    print(f"  {count} 節 / 問題 {len(problems)} 件")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
