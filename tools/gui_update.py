# -*- coding: utf-8 -*-
"""設定画面（`gui.py`）の更新まわり。新しい版の確認・リリースノートの取得・zip の展開。画面の部品は触らない。

`gui.py` が読み込んで同じ名前で並べる（`gui.newer_release` など）。`gui.py` は直に起動されるので、こちらからは読まない。
ネットに出る関数（`newer_release`・`fetch_releases`・`fetch_notes`）は、別スレッドから呼ぶ（`App._check_update` ほか）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME_DIR = os.path.join(ROOT, "runtime")
OUT_DIR = os.path.join(ROOT, "out")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import modtool                                   # noqa: E402
import instantale_modloader as ml                # noqa: E402


# 取った Release の本文の控え（`fetch_notes`）。
# 一度取れたら、次からはネットに出ずに読める。
# out/ に置くのは、消しても次に読むときに取り直すだけだから（ログの世代送りは *.log と *.jsonl しか触らない）。
NOTES_CACHE = os.path.join(OUT_DIR, "release_notes.json")

# 更新の確認先。起動のたびに別スレッドで1回だけ見る（`App._check_update`）。
RELEASE_API = ("https://api.github.com/repos/Flossian/InstantaleModLoader"
               "/releases/latest")
# 更新後に出す本文の取り先（`App._check_notes`）。
# 版が変わった後の起動で1回だけ見る。
# 何版も飛ばして上げた人にも間の分を出すので、最新1件ではなく一覧を取る。
RELEASES_API = ("https://api.github.com/repos/Flossian/InstantaleModLoader"
                "/releases?per_page=30")

# 大きいアセット（128_ の絵と辞書）の指紋の控え。full と assets の zip に入り、lite には入らない（大きいアセットのフォルダを増やした版だけは lite にも入る。make_dist.bat）。
# 手元に在るのは、いま入っているアセットの指紋。
ASSETS_MANIFEST = os.path.join(RUNTIME_DIR, "assets.json")
# 上書きで消えないもの。確認の文に出す（zip に入らないので展開は触らない）。
UPDATE_KEEPS = ("settings\\・state\\・local\\・手元で足した MOD\n"
                "（書き換えた *.default.txt / *.default.json は "
                "手元の名前に改名して残す）")

# 同梱の既定ファイル（`*.default.<拡張子>`。TECH.md §3.1.1.1）の、配った版の中身（空白を除いた sha1）。
# 手元の default がこのどれとも違えば、default の方を書き換えて使っていたということなので、
# 上書きの前に手元の名前（`.default` を抜いた名前）へ改名して残す（`keep_edited_default`）。
# 新しい zip の中身と比べる形にすると、こちらが default を更新するたびに
# 手を付けていない人まで旧ルールに固定されるので、履歴で持つ。
# default を変えて配るときはここへ値を足す（tools/tests/test_update.py が git の履歴と突き合わせる）。
# 新しく足す default は、次に配る版の中身を足す（版の印は次の版。リリースまでに中身を変えたら、その指紋も足す）。
SHIPPED_DEFAULTS = {
    "llm_replacements.default.txt": {                   # 111_
        "ef1b44300f470d97c740fc54a058c878a50d3264",     # v1.1.0
        "eed09e88fadb113baf3e96b795c53a0b00c1e447",     # v1.4.0
        "91d670b9ca9f81c0fdd453ba2b1007a1afcca6cb",     # v1.6.0
        "cab6170e4b537e29014cbe171703bf047c2f9b36",     # v1.7.1
        "2f67004e1b1fba4541ab38608e29847f5c8c07e7",     # v1.15.0
        "cd5d840b44a381d37d7c7322b79f143935ba9a4f",     # v1.20.0
    },
    "llm_replacements.default.en.txt": {                # 111_（英語表示のルール）
        "7716238024b2706dbaa92005c27a5797057dab75",     # v1.24.0
    },
    "npc.default.json": {                               # 120_
        "3986fdec474b1280e5acf34f6727b3706a8ebc71",     # v1.3.1
        "c4279b19eb4fc6f93919fdc1ff82f2f3e06a2bb6",     # v1.6.0
    },
    "npc.default.en.json": {                            # 120_（英語の世界の名簿）
        "327aa451913913a302723f3aa0b1323c98b58e21",     # v1.24.0
    },
    "seeds.default.json": {                             # 132_
        "285b98a366715f380345f9de53a9da29357187b0",     # v1.10.0
        "953f661242a0386c611af7ffc92a3c4b8f08398e",     # v1.16.0（説明欄を直す前）
        "32365bacaed81311de5166f4eefaa14d245843aa",     # v1.16.0
        "294bf6eaa3d6b01a9c9a3b7beb184abeb13a5e95",     # v1.25.0（平穏な句を足す前）
        "a666dc1a55a5a1c5f8c26e744d9959f15abc8a91",     # v1.25.0
        "ce365dfaf95fc169504531a4a714ce32690ba52c",     # v1.26.0
    },
    "seeds.default.en.json": {                          # 132_（英語の世界の表）
        "64ce554b1a4556b3386a643494e7fb05b7f33128",     # v1.24.0
        "38f00aff93ecc6dd9f5bcbab112c2955669e2248",     # v1.25.0（平穏な句を足す前）
        "dbaa38f524e30504728e6a629bae7ba459533551",     # v1.25.0
        "eae5df441e7098e205fb81aa0a7b20f9fd302bcb",     # v1.26.0
    },
    "twists.default.json": {                            # 132_（裏の顔の表）
        "b437f4d536fb484f519f2d4fa2bea860c9dbf43d",     # v1.25.0（最初のコミット）
        "e41509a68cd1c1346af5c7bba45a15d18003e4fe",     # v1.25.0（極端な人物を足す前）
        "70b0e2608e868520793ec16ac8fbb993be3cbee7",     # v1.25.0（接し方の句を足す前）
        "ffefcec06c13423ccf65c2dcd6a43dc9c8501e63",     # v1.25.0（平穏な句を足す前）
        "32f8f4265793168764354063c0cc5a849e096bf7",     # v1.25.0
    },
    "twists.default.en.json": {                         # 132_（裏の顔の表。英語の世界）
        "40c85413813797b1801913fdb488d6a56c1abd37",     # v1.25.0（最初のコミット）
        "b31672bceb7488bc0386cb3922a76209539a283c",     # v1.25.0（極端な人物を足す前）
        "659dc8cfbedd5c1f39693e6fa9223efa113f2c49",     # v1.25.0（接し方の句を足す前）
        "51a7719e41184bcf38b8ab7db4256b185fe36f9a",     # v1.25.0（平穏な句を足す前）
        "ce9c8b5e5eb566fa1c6396736c6df2c0ec20b7ad",     # v1.25.0
    },
    "incidents.default.json": {                         # 338_
        "76a134d36f37e00dae3b1d51f9cc78ea53b3a253",     # v1.16.0
        "1f0fe555f81041cba1bef6fb6bb38f6822734232",     # v1.26.0
    },
    "incidents.default.en.json": {                      # 338_（英語の世界の文）
        "93aeb87dffcfe61d092944936a5f5c68ead37991",     # v1.24.0
    },
}


def default_hash(data: bytes) -> str:
    """改行の種類（git の LF・手元の CRLF）で別物にしない。"""
    return hashlib.sha1(b"".join(data.split())).hexdigest()


def user_name(default_name: str) -> str | None:
    """`npc.default.json` → `npc.json`（`npc.default.en.json` → `npc.en.json`）。同梱の既定でなければ None。"""
    stem, dot, ext = default_name.rpartition(".default.")
    return stem + "." + ext if dot else None


def keep_edited_default(path: str) -> bool:
    """`path` が書き換えられた同梱の既定なら手元の名前に改名する。上書きの前に呼ぶ。

    手元のファイルが既に在れば触らない（そちらが優先で読まれていて、default は死んでいる）。
    """
    name = os.path.basename(path)
    if name not in SHIPPED_DEFAULTS or not os.path.isfile(path):
        return False
    user = os.path.join(os.path.dirname(path), user_name(name))
    if os.path.exists(user):
        return False
    with open(path, "rb") as f:
        if default_hash(f.read()) in SHIPPED_DEFAULTS[name]:
            return False
    os.replace(path, user)
    return True


def _vtuple(ver: str) -> tuple[int, ...]:
    # 数字だけを拾う。
    # タグには `v1.9.0a` のような字の付いたものがあり、`int("0a")` で落ちる。
    return tuple(int(x) for x in re.findall(r"\d+", ver))


def local_assets_digest(path: str = ASSETS_MANIFEST) -> str | None:
    """手元のアセットの指紋（`runtime\\assets.json` の digest）。無い・読めないなら None。

    手元のファイルは数えも測りもしない。`128_` は要らない分類の絵と辞書を消してよいことにしていて、
    手元を見ると、消した人が更新のたびに full を落とす（消した絵も戻る）。
    絵が欠けて戻したいときは `assets.json` を消せば、次の更新は full になる（README.md §2.4）。
    """
    data = ml.read_json(path, default=None)
    digest = data.get("digest") if isinstance(data, dict) else None
    return digest if isinstance(digest, str) and digest else None


def pick_package(assets: list, local_digest: str | None) -> dict | None:
    """Release の添付から落とす zip を選ぶ: `{"kind", "url", "size"}`。full が無ければ None。

    アセットの zip（`…-assets-<指紋>.zip`）の指紋が手元と同じで、lite が在れば lite。
    それ以外（手元に指紋が無い・違う・lite が無い・アセットの zip の指紋が2種類以上）は full。
    """
    full = lite = None
    remotes = set()
    for asset in assets or []:
        name = str(asset.get("name", ""))
        if name.endswith("-full.zip"):
            full = asset
        elif name.endswith("-lite.zip"):
            lite = asset
        else:
            m = re.search(r"-assets-([0-9a-f]+)\.zip$", name)
            if m:
                remotes.add(m.group(1))
    if full is None:
        return None
    chosen, kind = full, "full"
    # 指紋が2種類以上（前の版のアセットの zip の消し忘れ）なら、どれが今の版のものか分からないので full。
    if lite is not None and len(remotes) == 1 and local_digest in remotes:
        chosen, kind = lite, "lite"
    return {"kind": kind, "url": chosen["browser_download_url"], "size": int(chosen.get("size") or 0)}


def newer_release(current: str = ml.__version__,
                  local_digest: str | None = None) -> tuple[str, dict] | None:
    """GitHub の最新 Release が今より新しければ (版, 落とす zip)。無ければ None。

    落とす zip は `pick_package`（アセットが変わっていなければ lite、変わっていれば full）。
    `local_digest` を渡さなければ手元の `runtime\\assets.json` を読む。
    ネットが無い・API の形が違う・版が数字でない、はどれも例外のまま返す。
    呼ぶ側（別スレッド）が握って黙る。
    """
    import urllib.request
    with urllib.request.urlopen(RELEASE_API, timeout=5) as r:
        data = json.load(r)
    ver = str(data["tag_name"]).lstrip("v")
    if _vtuple(ver) <= _vtuple(current):
        return None
    if local_digest is None:
        local_digest = local_assets_digest()
    package = pick_package(data.get("assets", []), local_digest)
    return (ver, package) if package else None


def _mb(size: int) -> str:
    """確認の文に出す大きさ（MB、小数1桁）。"""
    return "{:.1f}MB".format(size / 2 ** 20)


# Release の本文の言語ごとの節（`tools/release_body.py` が組む。TECH.md §2.7 の「リリースノート」）。
# 節は `<!-- lang:<コード> -->` の行で始まり、日本語以外は `<details>` で畳んである。
# コードはローダの `i18n.locale()` と同じ（`ja` / `en` / `zh-Hant` / `ru`）。
NOTES_LANG_LINE = "<!-- lang:{} -->"
_NOTES_LANG = re.compile(r"^<!--\s*lang:([A-Za-z]+(?:-[A-Za-z]+)*)\s*-->[ \t]*$", re.M)
# 畳むための行。節の中から外して、GUI には本文だけを出す。
_NOTES_FOLD = re.compile(r"^\s*(?:<details>\s*(?:<summary>.*?</summary>)?|<summary>.*?</summary>|</details>)\s*$")
#: 画面の言語の節が無いときに探す順（MOD の文と同じく英語、次に原文）。
NOTES_FALLBACK = ("en", "ja")


def split_note_languages(body: str) -> dict[str, str]:
    """本文を言語ごとの節に分ける。`{コード: 本文}`、並びは本文の順。

    区切りが1つも無い本文（v1.24.0 より前の Release）は、全体を `ja` の節とする。
    最初の区切りより前に文があれば、`ja` の節が無いときだけ `ja` とする。
    同じコードが2回あれば前の節を使う。
    """
    text = body.replace("\r\n", "\n")
    marks = list(_NOTES_LANG.finditer(text))
    if not marks:
        return {"ja": text}
    sections = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        lines = [ln for ln in text[m.end():end].split("\n") if not _NOTES_FOLD.match(ln)]
        part = "\n".join(lines).strip("\n")
        if part.strip():
            sections.setdefault(m.group(1), part + "\n")
    head = text[:marks[0].start()].strip("\n")
    if head.strip() and "ja" not in sections:
        sections["ja"] = head + "\n"
    return sections


def note_in_language(body: str, lang: str) -> tuple[str, str]:
    """本文から出す節を選ぶ。`(本文, 選んだコード)`。

    探す順は `lang` → `NOTES_FALLBACK`。どれも無ければ最初の節。
    """
    sections = split_note_languages(body)
    for code in (lang,) + NOTES_FALLBACK:
        if code in sections:
            return sections[code], code
    code = next(iter(sections), "ja")
    return sections.get(code, body), code


def pick_notes(releases: list, since: str | None,
               current: str = ml.__version__, lang: str | None = None) -> list[dict]:
    """Release の一覧から、`since` より新しく `current` 以下のものを新しい順に返す。

    `since` が None なら `current` と同じ版だけ（前の版を覚えていない。`App._check_notes`）。
    下書きと pre-release は出さない（更新ボタンも `/releases/latest` なので拾わない）。
    並びは GitHub の返す順（新しい順）のまま。上げた先の版が一番上に来る。
    本文は版ごとに `lang`（省くと画面の言語）の節を選ぶ（`note_in_language`）。
    """
    if lang is None:
        lang = modtool.screen_language()
    cur = _vtuple(current)
    low = _vtuple(since) if since else None
    picked = []
    for r in releases:
        if r.get("draft") or r.get("prerelease"):
            continue
        ver = _vtuple(str(r.get("tag_name", "")))
        if not ver or ver > cur:
            continue
        if low is None:
            if ver != cur:
                continue
        elif ver <= low:
            continue
        tag = str(r["tag_name"])
        body, code = note_in_language(r.get("body") or "", lang)
        # 続けて出したときの境目。
        # v1.8.0 から本文は `# InstantaleModLoader v…` で始めているが、それより前は見出しが無い。
        if not body.lstrip().startswith("# "):
            body = "# {}\n\n{}".format(tag, body)
        picked.append({"tag": tag, "body": body, "url": r.get("html_url") or "", "lang": code})
    return picked


def fetch_releases() -> list:
    """GitHub の Release の一覧（新しい順）。ネットが無い等は例外のまま返す。"""
    import urllib.request
    with urllib.request.urlopen(RELEASES_API, timeout=5) as r:
        data = json.load(r)
    if not isinstance(data, list):
        raise ValueError("Release の一覧ではありません")
    return data


def fetch_notes(since: str | None, current: str = ml.__version__,
                cache: str | None = None, fetch=fetch_releases,
                lang: str | None = None, refresh_missing: bool = False) -> list[dict]:
    """`pick_notes` を Release の一覧に掛ける。一覧は控え（`NOTES_CACHE`）を先に見る。

    控えに `current` の Release があれば、ネットに出ずに控えから選ぶ。
    `current` が控えにあるなら、それより前の版も同じ一覧に入っている（新しい順に 30 件取っている）ので、
    何版か飛ばした起動時の分も控えで足りる。
    無ければ取り直して控えを置き換える。
    GitHub で後から本文を直しても、控えに今の版がある間は取り直さない（窓の「GitHub で開く」で最新を読める）。
    例外は `refresh_missing`（メニューから開いたとき）で、控えの今の版に `lang` の節が無ければ1回取り直す。
    リリースの後で Release に言語を足したとき、控えを持つ人にも届くように。
    取り直せなければ控えから選ぶ。
    """
    cache = cache or NOTES_CACHE
    if lang is None:
        lang = modtool.screen_language()
    cur = _vtuple(current)
    kept = _read_json(cache)
    mine = [r for r in kept if isinstance(r, dict) and _vtuple(str(r.get("tag_name", ""))) == cur] \
        if isinstance(kept, list) else []
    if mine:
        if not (refresh_missing and lang not in split_note_languages(mine[0].get("body") or "")):
            return pick_notes(kept, since, current, lang)
        try:
            data = fetch()
        except Exception:
            return pick_notes(kept, since, current, lang)
    else:
        data = fetch()
    # 窓に出すのに要る分だけ残す（一覧の生の形は assets や作者の情報で 10 倍ほど重い）。
    keys = ("tag_name", "body", "html_url", "draft", "prerelease")
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    ml.write_json(cache, [{k: r.get(k) for k in keys} for r in data], indent=1)
    return pick_notes(data, since, current, lang)


# 本文の Markdown のうち、リリースノートで使っている分だけを読む。
# 見出し（#・##・###）、箇条書き（- ）、行の中の **太字** と `コード`。
# それ以外（リンク・表）は書いたままの字で出る。
_BOLD_MD = re.compile(r"\*\*(.+?)\*\*")
_CODE_MD = re.compile(r"`([^`]+)`")


def _inline_runs(text: str, tags: tuple[str, ...]) -> list[tuple[str, tuple[str, ...]]]:
    """行の中の **太字** と `コード` を分ける。

    太字で先に切ってから、それぞれの中のコードを切る。
    見出しの項目は「**…を足しました（`combat`）**」のように太字の中にコードを書くので、
    1本の正規表現で左から拾うと太字が先に取ってバッククォートが字のまま残る。
    """
    runs = []
    pos = 0
    for m in list(_BOLD_MD.finditer(text)) + [None]:
        plain = text[pos:m.start() if m else len(text)]
        for piece, extra in _split_code(plain):
            runs.append((piece, tags + extra))
        if m:
            for piece, extra in _split_code(m.group(1)):
                runs.append((piece, tags + ("bold",) + extra))
            pos = m.end()
    return [r for r in runs if r[0]]


def _split_code(text: str) -> list[tuple[str, tuple[str, ...]]]:
    parts = _CODE_MD.split(text)
    # split は括弧の中身を奇数番目に挟んで返す。
    return [(p, ("code",) if i % 2 else ()) for i, p in enumerate(parts)]


def markdown_runs(body: str) -> list[tuple[str, tuple[str, ...]]]:
    """本文を (字, Text の tag) の並びにする。Tk を使わないのでテストで通せる。

    tag は行の種類（h1 / h2 / item / cont / para / gap）と、行の中の bold / code。
    箇条書きの下に続く行（空行まで）は `cont` で、項目と同じ深さに下げる。
    本文は「- **見出し**」の次の行から説明を書く形なので、下げないと説明がどの項目の物か読めない。
    空行は `gap`（続けて何行あっても1つ）。
    本文は一文一行なので、行の間隔だけでは段落の切れ目が見えない。
    """
    runs: list[tuple[str, tuple[str, ...]]] = []
    in_item = False
    for line in body.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if not stripped:
            in_item = False
            if runs and runs[-1][1] != ("gap",):
                runs.append(("\n", ("gap",)))
            continue
        m = re.match(r"(#{1,6})\s+(.*)", stripped)
        if m:
            kind, text = ("h1" if len(m.group(1)) == 1 else "h2"), m.group(2)
            in_item = False
        elif stripped[:2] in ("- ", "* "):
            kind, text = "item", "・" + stripped[2:]
            in_item = True
        else:
            kind, text = ("cont" if in_item else "para"), stripped
        runs.extend(_inline_runs(text, (kind,)))
        runs.append(("\n", (kind,)))
    return runs


#: 展開で後に書くファイル（前から順に。ここに無いものは先に書く）。
#: 途中で落ちたときに、設定画面とローダが前の版のまま揃って動き、版の表示も前のままで「更新」が出るようにする。
#: アセットの指紋を先に書いて落ちると、絵と辞書が古いまま指紋だけ新しくなり、次の更新から lite が選ばれて直らない。
WRITE_LAST = ("tools/", "runtime/instantale_modloader/", "runtime/instantale_modloader/__init__.py", "runtime/assets.json")


def _write_rank(filename: str) -> int:
    """zip の要素を書く順（小さいほど先）。"""
    path = filename.partition("/")[2]
    return max([i + 1 for i, last in enumerate(WRITE_LAST)
                if path == last or last.endswith("/") and path.startswith(last)], default=0)


def extract_release(zip_path: str, dest: str = ROOT) -> int:
    """Release の zip（full か lite）を dest へ上書き展開して、書いたファイルの数を返す。

    zip の頭一段（`InstantaleModLoader-<ver>/`）は剥がす。
    zip に無いものは消さない ― 手元で作っている MOD を巻き込むので。
    書き換えられた `*.default.*` は上書きの前に手元の名前へ改名して残す（`keep_edited_default`）。
    新しい版で無くなった MOD は、配る側がデバッグモード限定か読み込まない形にして
    出す約束（消す判断をここでしない）。ただし改名した MOD（`ml.RENAMED_MODS`）の古いフォルダは、
    新しい名前のフォルダが届いたら消し、入切を新しい名前へ移す（`ml.drop_renamed`）。
    ローダに取り込んだ MOD（`ml.ABSORBED_MODS`）のフォルダも同じ所で消す。

    開発の作業ツリーで押すと、配布物の中身で作業中の変更が上書きされる
    （実際に起きた。git で戻せるが、戻す前に何を失ったか見ること）。
    """
    count = 0
    # 書き先は絶対パスにして dest の中かを確かめる（`install_from_zip` と同じ）。
    # `..` を見るだけでは、Windows でドライブ名（`C:`）や `\` を含む名前が dest の外を指す。
    base = os.path.abspath(dest)
    # 比べる頭は区切りで終わる形にする（`base + os.sep` は、ドライブ直下では区切りが2つ続いて何にも当たらず、全部を飛ばした）。
    prefix = os.path.join(base, "")
    # 配布物の `load_order.json` は上書きされるので、手元の入切と足した MOD を先に控える。
    # 控えはファイルにも置く。展開が途中で落ちると `load_order.json` は新しい版に替わっているので、
    # やり直したときにそれを「前の版」と読むと、入切と足した MOD が戻らない。
    # 使うのは同じ zip のやり直しだけ。別の版の更新では、その後に変えた入切を古い控えで戻してしまう。
    order_file = os.path.join(base, "runtime", "mods", ml.ORDER_NAME)
    carried = os.path.join(base, "out", UPDATE_ORDER_NAME)
    with zipfile.ZipFile(zip_path) as z:
        # 壊れた要素は書き始める前に見つける（途中で落ちると新旧が混ざる）。
        broken = z.testzip()
        if broken is not None:
            raise RuntimeError("zip の中身が壊れています: {}".format(broken))
        # zip の頭一段（`InstantaleModLoader-<ver>`）を、どの版の控えかの印にする
        package = next((info.filename.split("/")[0] for info in z.infolist()), "")
        left = _read_json(carried)
        retry = isinstance(left, dict) and left.get("package") == package
        old_order = _read_order(carried) if retry else None
        if old_order is None:
            old_order = _read_order(order_file)
            if old_order is not None:
                os.makedirs(os.path.dirname(carried), exist_ok=True)
                if not ml.write_json(carried, dict(old_order, package=package), indent=2):
                    raise OSError("cannot write {}".format(carried))
        for info in sorted(z.infolist(), key=lambda i: _write_rank(i.filename)):
            parts = info.filename.split("/")[1:]
            if info.is_dir() or not parts or ".." in parts:
                continue
            path = os.path.abspath(os.path.join(base, *parts))
            if not path.startswith(prefix):
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            keep_edited_default(path)
            with z.open(info) as src, open(path, "wb") as dst:
                shutil.copyfileobj(src, dst)
            count += 1
    if old_order is not None:
        carry_order(order_file, old_order)
    # 引き継ぎの後に呼ぶ（`carry_order` は古いフォルダを手で足した MOD として末尾へ足す）。
    ml.drop_renamed(os.path.dirname(order_file))
    try:
        os.remove(carried)
    except OSError:
        pass
    return count


#: 更新の展開の前に控える順序ファイルの写し（`out\` の下。`package` は展開していた zip）。展開を終えたら消す。
UPDATE_ORDER_NAME = "update_order.json"

def _read_order(path: str):
    """順序ファイルを `{"order", "disabled"}` で読む。無い・読めなければ None。"""
    try:
        with open(path, encoding="utf-8-sig") as fh:         # 手で直して BOM が付いても読む
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {key: [name for name in data.get(key) or [] if isinstance(name, str)]
            for key in ("order", "disabled")}


def carry_order(path: str, old: dict) -> bool:
    """展開し直した `load_order.json` へ、前のファイルの入切と手元で足した MOD を書き戻す。書いたら真。

    `"disabled"` は前に切っていて今も在る MOD を足す（新しい版で配る側が切ったものはそのまま）。
    前の `"order"` にだけ在る名前（手で入れた MOD。9xx は順序ファイルに載らないと読まれない）は、
    フォルダが在れば末尾へ足す。
    並べ替えは戻さない。配る側が順序を直した版では、前の並びが新しい `after` の宣言とぶつかる。
    """
    new = _read_order(path)
    if new is None:
        return False
    mods_dir = os.path.dirname(path)
    # `local\` の MOD も順序ファイルに載らないと読まれない（`discover`）。
    homes = (mods_dir, ml._local_mods_dir(mods_dir))

    def present(name):
        return name in new["order"] or any(
            os.path.isfile(os.path.join(home, name, ml.MANIFEST_NAME)) for home in homes)

    order = list(new["order"])
    order += [name for name in old["order"] if name not in order and present(name)]
    off = set(new["disabled"]) | {name for name in old["disabled"] if present(name)}
    # `write_order` と同じく、無効一覧は順序の並びで書く（順序に無い名前は後ろ）。
    disabled = [name for name in order if name in off]
    disabled += sorted(off - set(disabled))
    if order == new["order"] and set(disabled) == set(new["disabled"]):
        return False
    return ml.write_json(path, {"order": order, "disabled": disabled}, indent=2)

def _read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:    # 手で直して BOM が付いても読む
            return json.load(fh)
    except Exception:
        return None
