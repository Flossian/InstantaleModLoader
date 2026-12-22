# !/usr/bin/env python3 -*- coding: utf-8 -*-
"""Instantale ModLoader の GUI。

やることは6つ。

  1. `runtime/mods/` の mod を **適用順に**一覧で見せる
  2. 順序と有効/無効を編集して `load_order.json` に書き戻す
  3. **mod ごとの設定**を編集して `mod_settings.json` に書き戻す
  4. ゲームを起動して、準備が整った時点で注入する
  5. 注入の**結果**を出す（何本入ったか、何が失敗したか、どこが重なったか）
  6. mod を追加する / 外す

一覧の中身は `mod.json` から読む。
**mod のコードは一切 import しない**（一覧を作るためだけに他人の
mod のトップレベルを走らせない）。
並び順の意味は上が先で、上から順に適用される。

探索と適用順の判定は**ローダ本体の `discover()` を呼ぶ**。
以前はここに同じ規則（`_` で始まるフォルダを除く / `mod.json` を持つものだけ
/ 未記載は末尾）を書き写していたので、片方だけ直すと一覧と実際の適用順がずれた。

画面の文はメニューの「言語 / Language」で選んだ言語、既定ではゲームの表示言語に合わせる（`main()` が決める。`decide_language`）。
名前と説明は `mod.json` の `{"ja": …, "en": …}` から画面の言語の側を出し、
無い側はもう片方で埋める（`modtool.text_of`）。

有効/無効は `load_order.json` の `"disabled"` に入る。
フォルダ名を変えて切る方式（先頭に `_`）を GUI から使うと、
`"order"` の中の名前と食い違うため。

注入と起動は watcher.py の処理をそのまま呼ぶ。
GUI 側で条件判定を書き直すと `watch.bat` と挙動がずれるため、
待ち方（インタプリタの初期化＋ウィンドウの出現）は1か所へ置いたままにする。

使い方:
    python gui.py       （通常は ..\\InstantaleModLoader.bat から開く）
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import queue
import re
import threading
import time
import tkinter as tk
import zipfile
from tkinter import filedialog, font as tkfont, messagebox, ttk

# このファイルは tools/ にある。
# runtime/ と設定は1階層上（配布フォルダの根）。
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "runtime"))

import injector                                  # noqa: E402
import logrotate                                 # noqa: E402
import modtool                                   # noqa: E402
import watcher                                   # noqa: E402
import instantale_modloader as ml                # noqa: E402
from instantale_modloader import config as C     # noqa: E402
from instantale_modloader import drift as D      # noqa: E402
from instantale_modloader import i18n            # noqa: E402

# 画面の文の訳。日本語の原文をキーに `tools/lang/<言語>.json` を引く（`modtool.t` と同じ表。TECH.md §5.17）。
# 言語は `main()` が `decide_language()` で決める（メニューで選んだ言語、無ければゲームの表示言語。`IML_LANG` が在ればそれ）。
t = i18n.translator(__file__)

RUNTIME_DIR = os.path.join(ROOT, "runtime")
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
# 書き戻す先はローダに聞く。
# 手元用の `load_order.local.json` が在ればそちら（未公開の
# MOD を手元で動かしている間、配布用のファイルを書き換えないため）。
# ここで `ORDER_NAME` を直に組むと、GUI で保存するたびに手元の
# MOD が配布用の順序ファイルへ書き戻される。
OUT_DIR = os.path.join(ROOT, "out")
STATUS_PATH = os.path.join(OUT_DIR, ml.STATUS_NAME)
# 取った Release の本文の控え（`fetch_notes`）。
# 一度取れたら、次からはネットに出ずに読める。
# out/ に置くのは、消しても次に読むときに取り直すだけだから（ログの世代送りは *.log と *.jsonl しか触らない）。
NOTES_CACHE = os.path.join(OUT_DIR, "release_notes.json")

# MOD が持つ永続データ（進行中の道中、依頼の出所、NPC の控え）。
# out/ とは別。
# 場所はローダに聞く（`ml.state_dir`）― ゲームの中で書く側と
# GUI で開く側とで同じ場所を組み立てる規則を2箇所に書かないため。
STATE_DIR = ml.state_dir(RUNTIME_DIR)

# 選んだ値は全部 settings/ に集める（mod ごとの設定は
# instantale_modloader.config が同じフォルダへ mod_settings.json を書く）。
# ここに入るのは「このウィンドウの覚えていること」＝ゲームの場所と窓の大きさ。
SETTINGS_DIR = C.settings_dir(RUNTIME_DIR)
CONFIG_PATH = os.path.join(SETTINGS_DIR, "gui.json")

# ヘルプメニューの「GitHub を開く」。
REPO_URL = "https://github.com/Flossian/InstantaleModLoader"
# 更新の確認先。起動のたびに別スレッドで1回だけ見る（`App._check_update`）。
RELEASE_API = ("https://api.github.com/repos/Flossian/InstantaleModLoader"
               "/releases/latest")
# 更新後に出す本文の取り先（`App._check_notes`）。
# 版が変わった後の起動で1回だけ見る。
# 何版も飛ばして上げた人にも間の分を出すので、最新1件ではなく一覧を取る。
RELEASES_API = ("https://api.github.com/repos/Flossian/InstantaleModLoader"
                "/releases?per_page=30")
# 更新の zip を落とすときの、1回の読みを待つ上限（秒）。全体の所要時間の上限ではない。
UPDATE_TIMEOUT = 30
# 大きいアセット（128_ の絵と辞書）の指紋の控え。full と assets の zip に入り、lite には入らない（make_dist.bat）。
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
    },
    "seeds.default.en.json": {                          # 132_（英語の世界の表）
        "64ce554b1a4556b3386a643494e7fb05b7f33128",     # v1.24.0
    },
    "incidents.default.json": {                         # 338_
        "76a134d36f37e00dae3b1d51f9cc78ea53b3a253",     # v1.16.0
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
    order_file = os.path.join(base, "runtime", "mods", ml.ORDER_NAME)
    carried = os.path.join(base, "out", UPDATE_ORDER_NAME)
    old_order = _read_order(carried)
    if old_order is None:
        old_order = _read_order(order_file)
    with zipfile.ZipFile(zip_path) as z:
        # 壊れた要素は書き始める前に見つける（途中で落ちると新旧が混ざる）。
        broken = z.testzip()
        if broken is not None:
            raise RuntimeError("zip の中身が壊れています: {}".format(broken))
        if old_order is not None and not os.path.isfile(carried):
            os.makedirs(os.path.dirname(carried), exist_ok=True)
            if not ml.write_json(carried, old_order, indent=2):
                raise OSError("cannot write {}".format(carried))
        # アセットの指紋（`runtime/assets.json`）は最後に書く。
        # 先に書いて途中で落ちると、絵と辞書が古いまま指紋だけ新しくなり、次の更新から lite が選ばれて直らない。
        members = sorted(z.infolist(),
                         key=lambda i: i.filename.split("/")[1:] == ["runtime", "assets.json"])
        for info in members:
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


#: 更新の展開の前に控える順序ファイルの写し（`out\` の下）。展開を終えたら消す。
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


FIND_POLL = 1.0      # ゲームのプロセスを探す間隔（秒）
FIND_TRIES = 60      # 何回まで探すか（Epic 経由だと立ち上がりが遅いので長めに）

# 名前の並びの区切り（`、`。英語は `, `）。部品をつなぐだけの記号なので記号だけのキーにしてある（TECH.md §5.17）。
LIST_SEP = i18n.mark("、")

# 適用結果（status.json の ["mods"]）を画面の文にする。値は日本語の原文で、出す所で `t()` に通す。
RESULT_TEXT = {
    "ok": i18n.mark("適用"),
    "no-entry": i18n.mark("入口なし"),
    "load-error": i18n.mark("読込失敗"),
    "apply-error": i18n.mark("適用失敗"),
    "no-apply": i18n.mark("apply なし"),
    "api-too-new": i18n.mark("ローダが古い"),
    "api-too-old": i18n.mark("mod が古い"),
}


# --------------------------------------------------------------------------
# 配色とフォント
# --------------------------------------------------------------------------
# 色は全部ここに置く。
# 以前は widget を作る場所に "#666" のような文字列が直に書いてあって、
# 1色変えるのに散らばった箇所を追う必要があった。
# 名前は「何色か」ではなく「何に使うか」で付ける ― 後で暗い配色に振るときに、
# 使う側を書き換えずに済むように。
PALETTE = {
    "bg":         "#f4f5f7",   # 窓の地
    "surface":    "#ffffff",   # 一覧・入力欄。地より一段手前にあるもの
    "raised":     "#eceef2",   # 触れているボタン
    "pressed":    "#e0e3e9",   # 押されているボタン
    "border":     "#d4d7dd",   # 仕切り線・一覧の外枠
    # 押せるもの（ボタン・入力欄）の輪郭。
    # 地が #f4f5f7 で中が白だと、その差は 256 段階で 11 しかない ― 面の色では境目が出ないので、
    # 線で示すしかない。
    # 仕切り線と同じ濃さでは足りないため、一段濃い色を別に持つ。
    "control_edge": "#b0b8c4",
    "text":       "#1f2328",   # 本文
    "text_sub":   "#57606a",   # 補足（説明・状態・見出し）
    "text_faint": "#646b76",   # 既定値・無効な行・小見出し
    "accent":     "#2f6feb",   # 主操作（注入して起動）
    "accent_lit": "#4681f2",   # 主操作に触れている
    "accent_dim": "#1f57c3",   # 主操作を押している
    "accent_off": "#a8bfe8",   # 主操作が押せないとき
    "on_accent":  "#ffffff",   # 主操作の上に乗る字
    "on_accent_off": "#f2f6fd",
    "select":     "#dce7fb",   # 一覧の選択行
    "check":      "#2f6feb",   # 入っているチェックの地（主操作と同じ明るい青）
    "check_edge": "#9aa2ad",   # 入っていないチェックの枠
    "danger":     "#b3261e",   # 前回の注入で入らなかった mod
    "warn":       "#9a5b00",   # 警告の行
    # 普段の遊びの一覧に**並ばない**行の地。
    # 文字色は無効=灰・失敗=赤で使い切っているので、こちらは背景で分ける。
    # 伏せる理由ごとに色を変えてある ―
    # デバッグモードを入れると3種類が同時に並ぶので、
    # 1色だと「なぜ出ているのか」が混ざる。
    "dev_bg":     "#fdf3df",   # 計測。選択色（#dce7fb）と離すため暖色に振る
    "wip_bg":     "#e0f2dc",   # 開発中（9xx）。作りかけ＝これから育つ、で緑
    "taken_bg":   "#e7e9ec",   # 取込済。降ろしたものなので色味を抜く
    # `local/` から読んだ行の地（配る予定が無い MOD。TECH.md §2.6.2）。
    # 選択色も薄い青なので、そちらを青寄り・こちらをシアン寄りに離してある
    # （同じ青みだと、選んでいるのか `local/` なのかが読めない）。
    "local_bg":   "#dbf1f6",
}

# 日本語と英語が同じ列に並ぶので、両方が同じ太さで出る書体を選ぶ。
# 上から順に探して、入っていなければ Tk の既定のまま（環境によっては Yu Gothic UI が無い ― その場合に読めない字が出るより、
# 既定の書体で出る方がまだ良い）。
FONT_CANDIDATES = ("Yu Gothic UI", "Meiryo UI", "Segoe UI")
FONT_SIZE = 10


def setup_theme(root: tk.Tk) -> ttk.Style:
    """配色と書体を決める。窓を作った直後・中身を組む前に1回だけ呼ぶ。

    土台に **clam** を敷く。
    Windows の既定は `vista` で、これはボタンや入力欄を OS に描かせるため
    `style.configure` の色がほとんど効かない（配色を1か所にまとめても反映されないので、
    まとめる意味が無くなる）。
    clam は全部 Tk 側で描くので指定が通る。

    戻り値の `Style` は使わなくても良いが、
    後から名前付きの style を足したいときのために返しておく。
    """
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass            # clam が無い Tk。既定のテーマのまま先へ進む

    p = PALETTE

    # -- 書体。名前付きフォントを差し替えると、個別に font= を書いていない
    #    widget（一覧・ボタン・ラベル）が揃って追随する。
    families = set(tkfont.families(root))
    family = next((f for f in FONT_CANDIDATES if f in families), None)
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        try:
            font = tkfont.nametofont(name, root)
        except tk.TclError:
            continue
        if family:
            font.configure(family=family)
        font.configure(size=FONT_SIZE)

    root.configure(background=p["bg"])
    # コンボボックスの一覧は ttk ではなく素の Listbox なので、
    # style ではなく option データベース越しにしか色を渡せない。
    root.option_add("*TCombobox*Listbox.background", p["surface"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["text"])

    style.configure(".",
                    background=p["bg"], foreground=p["text"],
                    fieldbackground=p["surface"], bordercolor=p["border"],
                    lightcolor=p["border"], darkcolor=p["border"],
                    troughcolor=p["bg"], focuscolor=p["accent"],
                    selectbackground=p["select"], selectforeground=p["text"])
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("TSeparator", background=p["border"])

    # -- ラベルの役割。
    # 呼ぶ側は色ではなく「何のラベルか」を指定する。
    style.configure("Title.TLabel",
                    font=(family or "", FONT_SIZE + 5, "bold"))
    style.configure("Sub.TLabel", foreground=p["text_sub"])
    style.configure("Faint.TLabel", foreground=p["text_faint"])
    style.configure("Warn.TLabel", foreground=p["warn"])
    # ボタンの群に付ける小さな見出し。
    # 区切り線だけだと「なぜここで切れているか」が伝わらないので、群の名前を出す。
    style.configure("Group.TLabel", foreground=p["text_faint"],
                    font=(family or "", FONT_SIZE - 1, "bold"))
    # 右のパネルの見出し（選んでいる mod の名前）。一覧の字より一段大きくして、
    # 視線を一覧に戻さなくても「いまどれを見ているか」が分かるようにする。
    style.configure("InfoName.TLabel", foreground=p["text"],
                    font=(family or "", FONT_SIZE + 2, "bold"))

    # -- ボタン。既定は地に沈む見た目にして、主操作だけ色を持たせる
    #    （どれも同じ濃さで並ぶと、押すべきものを毎回探すことになる）。
    # relief は "solid"。clam は "flat" だと枠を描かないので、地と地色が近い
    # このボタンは輪郭ごと消えて、押せる物に見えなくなる。
    # lightcolor/darkcolor も枠と同じ色にする（片方でも地色のままだと、その辺
    # だけ線が切れる）。押下・ホバーで**動かすのは中の色だけ**にして、輪郭は
    # 常に残す ― ここを一緒に動かすと、触った瞬間に枠が消える。
    style.configure("TButton",
                    background=p["surface"], foreground=p["text"],
                    bordercolor=p["control_edge"], lightcolor=p["control_edge"],
                    darkcolor=p["control_edge"],
                    relief="solid", borderwidth=1, padding=(10, 5))
    style.map("TButton",
              background=[("pressed", p["pressed"]), ("active", p["raised"]),
                          ("disabled", p["bg"])],
              foreground=[("disabled", p["text_faint"])],
              bordercolor=[("focus", p["accent"]), ("disabled", p["border"])],
              lightcolor=[("focus", p["accent"]), ("disabled", p["border"])],
              darkcolor=[("focus", p["accent"]), ("disabled", p["border"])])

    style.configure("Accent.TButton",
                    background=p["accent"], foreground=p["on_accent"],
                    bordercolor=p["accent"], lightcolor=p["accent"],
                    darkcolor=p["accent"], padding=(14, 6))
    style.map("Accent.TButton",
              background=[("pressed", p["accent_dim"]),
                          ("active", p["accent_lit"]),
                          ("disabled", p["accent_off"])],
              foreground=[("disabled", p["on_accent_off"])],
              lightcolor=[("pressed", p["accent_dim"]),
                          ("active", p["accent_lit"]),
                          ("disabled", p["accent_off"])],
              darkcolor=[("pressed", p["accent_dim"]),
                         ("active", p["accent_lit"]),
                         ("disabled", p["accent_off"])],
              bordercolor=[("pressed", p["accent_dim"]),
                           ("active", p["accent_lit"]),
                           ("disabled", p["accent_off"])])

    # -- 一覧。
    # 行の高さは既定だと日本語が窮屈なので広げる。
    style.configure("Treeview",
                    background=p["surface"], fieldbackground=p["surface"],
                    foreground=p["text"], bordercolor=p["border"],
                    relief="flat", rowheight=26)
    style.map("Treeview",
              background=[("selected", p["select"])],
              foreground=[("selected", p["text"])])
    style.configure("Treeview.Heading",
                    background=p["bg"], foreground=p["text_sub"],
                    relief="flat", padding=(6, 7),
                    font=(family or "", FONT_SIZE - 1, "bold"))
    style.map("Treeview.Heading",
              background=[("active", p["raised"])],
              relief=[("active", "flat"), ("pressed", "flat")])

    # -- 入力まわり。
    # 触れている欄が分かるように、焦点だけ枠を色で示す。
    # 入力欄もボタンと同じ理由で輪郭を濃くする（白い中身が地に沈む）。
    style.configure("TEntry", fieldbackground=p["surface"],
                    bordercolor=p["control_edge"],
                    lightcolor=p["control_edge"], darkcolor=p["control_edge"],
                    insertcolor=p["text"], padding=4)
    style.map("TEntry",
              bordercolor=[("focus", p["accent"])],
              lightcolor=[("focus", p["accent"])],
              darkcolor=[("focus", p["accent"])])
    style.configure("TCombobox", fieldbackground=p["surface"],
                    background=p["surface"], bordercolor=p["control_edge"],
                    lightcolor=p["control_edge"], darkcolor=p["control_edge"],
                    arrowcolor=p["text_sub"], padding=3)
    # 字の色も決める。clam は読み取り専用の欄にフォーカスがある間の字を白にするので、
    # 地だけ白へ上書きすると、選ばずに一覧を閉じたときに白い欄に白い字で描かれて値が消えて見えた。
    style.map("TCombobox",
              fieldbackground=[("readonly", p["surface"])],
              foreground=[("disabled", p["text_faint"]), ("readonly", p["text"])],
              bordercolor=[("focus", p["accent"])],
              lightcolor=[("focus", p["accent"])],
              darkcolor=[("focus", p["accent"])])
    # チェックボタンの印は clam に描かせない。
    # clam の既定の印は、この大きさだと「入」が × に見える ― 有効にしているのに否定の記号が出るので、
    # 意味が逆に伝わる。
    # 一覧の行と**同じ絵**に差し替えて、塗りつぶしの有無で示す。
    style.configure("TCheckbutton", background=p["bg"], foreground=p["text"],
                    focuscolor=p["bg"], padding=2)
    on, off = check_images(root)
    try:
        style.element_create("Check.indicator", "image", off,
                             ("selected", on), border=0, sticky="")
    except tk.TclError:
        pass        # 既に作ってある（同じ過程を2度通った）
    try:
        style.layout("TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("Check.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w",
                                       "children": [
                                           ("Checkbutton.label",
                                            {"sticky": "nswe"}),
                                       ]}),
            ]}),
        ])
    except tk.TclError:
        pass        # 差し替えられず。clam の既定の印のまま出る（形は悪いが動く）

    # 作業中の帯。
    # 溝を地に近い色にして、動く部分だけが目に入るようにする。
    # （clam では thickness を下げても高さは変わらないので指定しない）
    style.configure("Thin.Horizontal.TProgressbar",
                    troughcolor=p["raised"], background=p["accent"],
                    bordercolor=p["raised"], lightcolor=p["accent"],
                    darkcolor=p["accent"], borderwidth=0)

    # タブ（同梱の設定画面が使う）。clam の既定は茶色がかった灰色で、他の部品の色から浮く。
    # 選んでいるタブは中身の地と同じ色にして、つながって見えるようにする。
    style.configure("TNotebook", background=p["bg"], bordercolor=p["border"],
                    lightcolor=p["border"], darkcolor=p["border"],
                    tabmargins=(2, 4, 2, 0))
    style.configure("TNotebook.Tab", background=p["pressed"], foreground=p["text_sub"],
                    bordercolor=p["border"], lightcolor=p["pressed"],
                    darkcolor=p["pressed"], padding=(12, 5))
    style.map("TNotebook.Tab",
              background=[("selected", p["bg"]), ("active", p["raised"])],
              foreground=[("selected", p["text"])],
              lightcolor=[("selected", p["bg"]), ("active", p["raised"])],
              darkcolor=[("selected", p["bg"]), ("active", p["raised"])],
              bordercolor=[("selected", p["control_edge"])])

    style.configure("Vertical.TScrollbar",
                    background=p["border"], troughcolor=p["bg"],
                    bordercolor=p["bg"], arrowcolor=p["text_sub"],
                    relief="flat")
    style.map("Vertical.TScrollbar",
              background=[("pressed", p["text_faint"]),
                          ("active", p["text_faint"])])
    return style


# --------------------------------------------------------------------------
# 一覧のチェックボックス
# --------------------------------------------------------------------------
# 以前は「☑」「☐」の**文字**を一覧に流し込んでいた。
# この2つは字形が似ていて、小さい字だと ☑ の中のチェックが × に潰れる ― 有効なのに「禁止」に見えるので、
# 意味が逆に伝わる。
# 字ではなく絵にして、入/切を塗りつぶしの有無で分ける。
# 描き方は素の tk だけで済ませる（PIL を要求すると、配布物に依存が増える）。
# 背景は透明のままにする。
# 行の色で塗ると、選択された行の上で四角が浮く。


def _stroke(img: tk.PhotoImage, color: str,
            x0: float, y0: float, x1: float, y1: float, weight: int) -> None:
    """2点を結ぶ線を置く。PhotoImage には線を引く手段が無いので点で埋める。

    太さは通る点を**中心**に広げる。
    左上を起点にすると、太くするほど線全体が右下へずれる
    ― 四角の中でチェックが右下に寄って見えるのはこれが原因だった。

    刻みは長さより細かく取る。
    点を等間隔に置くだけなので、粗いと斜めの線が切れて破線に見える。
    """
    half = weight / 2.0
    span = max(abs(x1 - x0), abs(y1 - y0))
    steps = max(1, int(math.ceil(span * 3)))
    for i in range(steps + 1):
        x = math.floor(x0 + (x1 - x0) * i / steps - half + 0.5)
        y = math.floor(y0 + (y1 - y0) * i / steps - half + 0.5)
        img.put(color, to=(x, y, x + weight, y + weight))


def _rounded(img: tk.PhotoImage, color: str,
             x0: float, y0: float, x1: float, y1: float, radius: float) -> None:
    """角を丸めた四角を塗る。行ごとに横線を置いて、両端を円弧の分だけ縮める。"""
    for y in range(int(y0), int(y1)):
        dy = 0.0
        if y < y0 + radius:
            dy = (y0 + radius) - y - 0.5
        elif y >= y1 - radius:
            dy = y - (y1 - radius) + 0.5
        inset = radius - math.sqrt(max(0.0, radius * radius - dy * dy)) if dy else 0.0
        xa, xb = int(round(x0 + inset)), int(round(x1 - inset))
        if xb > xa:
            img.put(color, to=(xa, y, xb, y + 1))


def make_check_image(master: tk.Misc, size: int, on: bool) -> tk.PhotoImage:
    """入/切のチェックボックスを1枚描く。`size` は辺の画素数。

    角を丸めるのは Windows 11 の見た目に寄せるため。
    直角のままだと、同じ画面に並ぶ OS 側の部品から浮く。
    """
    p = PALETTE
    img = tk.PhotoImage(master=master, width=size, height=size)
    radius = max(2, int(round(size * 0.22)))
    if not on:
        # 枠だけ。
        # 外周を枠色で塗ってから、1px 内側を地の色で抜く。
        _rounded(img, p["check_edge"], 0, 0, size, size, radius)
        _rounded(img, p["surface"], 1, 1, size - 1, size - 1, max(1, radius - 1))
        return img
    _rounded(img, p["check"], 0, 0, size, size, radius)
    # チェックは細めに、四角の中で余白を残す形で置く。
    # 太くすると中が詰まって、印ではなく「塗り」に見える
    # ― 入っているかどうかが形から読めなくなる。
    # 16px を基準にした比率。
    # 太さは点を中心に広がる（`_stroke`）ので、
    # この3点が描く形の外接がそのまま四角の中央に来る。
    # 左右・上下とも画素 4〜11 に収まり、
    # 中心が四角の中心（0〜15 の真ん中）と一致する。
    k = size / 16.0
    weight = max(2, int(round(size / 8)))
    _stroke(img, p["on_accent"], 4.5 * k, 8.0 * k, 6.8 * k, 10.5 * k, weight)
    _stroke(img, p["on_accent"], 6.8 * k, 10.5 * k, 11.0 * k, 5.0 * k, weight)
    return img


# 作った絵はここで抱えたままにする。
# PhotoImage は Python 側の参照が切れると中身ごと消える（Tk が握るのは名前だけ）ので、
# 貼った先から絵が消える。
_CHECKS: dict[bool, tk.PhotoImage] = {}


def _image_alive(img: tk.PhotoImage, master: tk.Misc) -> bool:
    """`img` が `master` の Tk にまだ在るか。

    PhotoImage は作られた Tk インタプリタに属する。
    窓を閉じて作り直すと、Python 側の参照は残るのに中身は消えていて、
    貼ろうとした所で落ちる。
    """
    try:
        master.tk.call("image", "type", str(img))
        return True
    except tk.TclError:
        return False


def check_images(master: tk.Misc) -> tuple[tk.PhotoImage, tk.PhotoImage]:
    """（入, 切）を返す。1度作って使い回す。

    一覧の行と、mod ごとの設定ウィンドウの両方がこれを使う。
    同じ「入」が場所によって違う形で出ると、どちらかが別の意味に見える。
    """
    if _CHECKS and not _image_alive(_CHECKS[True], master):
        _CHECKS.clear()          # 別の Tk になっている。作り直す
    if not _CHECKS:
        # 画面の拡大率に合わせる。
        # 字だけ大きくなって絵が取り残されると目立つ。
        try:
            scaling = float(master.tk.call("tk", "scaling"))
        except Exception:
            scaling = 1.0
        size = max(14, int(round(12 * scaling)))
        _CHECKS[True] = make_check_image(master, size, True)
        _CHECKS[False] = make_check_image(master, size, False)
    return _CHECKS[True], _CHECKS[False]


def _read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:    # 手で直して BOM が付いても読む
            return json.load(fh)
    except Exception:
        return None


# --------------------------------------------------------------------------
# mod の一覧・順序・設定
# --------------------------------------------------------------------------
# mod.json の "kind"（ローダの `KINDS`）に対応する表示名。ここに在るのは
# **表示名だけ**で、どの mod がどれに属するかは各 mod が自分の mod.json で
# 名乗る ― フォルダ名の番号帯からは導かない（帯は置き場の整理であって
# 分類の軸ではない。TECH.md §3.2.2）。
KIND_LABELS = {
    "core": i18n.mark("基盤"),       # リコン・クラッシュ記録。他が触る前の素の状態を押さえる
    "fix": i18n.mark("修正"),        # 既にある動作を直す・調整する
    "probe": i18n.mark("計測"),      # 読み取り専用。値を変えない
    "feature": i18n.mark("追加"),    # 元々無かったものを足す
}


def mod_kind(name: str, manifest: dict, local: bool = False) -> str:
    """一覧の「種別」列に出す文字。

    種別そのもの（`kind`）より、**状態を表す印を先に**見る。取込済と開発中は
    「本来の種別が何であれ、いまは普段の遊びから外れている」ことのほうが
    一覧では大事なため。`kind` はローダが語彙を検めた値（`_manifest`）。

    「ローカル」は `local/` に在る mod（配る予定が無い。TECH.md §2.6）。
    開発中と分けるのは、伏せ方が違うから ―
    あちらはデバッグモードのときだけ動くが、こちらは普段の遊びで動く。

    どれも名乗っていない mod は空 ― 無理に当てはめるより、
    規約の外に居ることがそのまま見える方が良い。
    返すのは日本語の原文（一覧の値と検索の材料）。画面に出す所で `t()` に通す。
    """
    if manifest.get("superseded"):
        return i18n.mark("取込済")
    # 在り処が番号に勝つ。`local/` へ移した mod は 9xx の番号を残したままなので
    # （`is_wip` が真になる）、先に見ないと全部「開発中」になる。
    if local:
        return i18n.mark("ローカル")
    if ml.is_wip(name):
        return i18n.mark("開発中")
    label = KIND_LABELS.get(manifest.get("kind") or "")
    if label:
        return label
    # kind を書いていない開発者向け mod の受け皿。旗はローダが読み込みに
    # 使う値なので、名乗りが無くても計測であることだけは確か。
    if manifest.get("debug"):
        return i18n.mark("計測")
    return ""


def read_mods() -> dict:
    """一覧に出すものを揃えて返す。判定はローダの `discover()` に任せる。

    **無効なものも一覧には出す**（消えたように見せない）。
    適用順の番号は有効なものだけに振る。

    開発者向けの MOD（`discover()` の `debug` / `superseded`
    / 順序ファイルに載っている 9xx）も**落とさずに返す**。
    デバッグモードが切のときに描画から外すのは `_matches()` の仕事で、
    `self.mods` からは消さない ― `save()` が `self.mods` の並びをそのまま
    `order` に書き戻すので、ここで落とすと保存した瞬間に
    `load_order.json` から記述ごと消える。
    """
    found = ml.discover(MODS_DIR)
    disabled = set(found["disabled"])

    local = found.get("local") or set()
    dirs = found.get("dirs") or {}

    mods = []
    for name in found["listed"]:
        manifest = found["manifests"].get(name) or {}
        mods.append({
            "dir": name,
            # フォルダを開くのも道具を起動するのも、この実在パスから引く。
            # `MODS_DIR` を決め打つと `local/` の mod だけ見つからない。
            "path": os.path.join(dirs.get(name) or MODS_DIR, name),
            "kind": mod_kind(name, manifest, name in local),
            "name_ja": (manifest.get("name") or {}).get("ja") or name,
            "name_en": (manifest.get("name") or {}).get("en") or name,
            "desc_ja": (manifest.get("description") or {}).get("ja") or "",
            "desc_en": (manifest.get("description") or {}).get("en") or "",
            # 画面の言語の名前と説明（無い側はもう片方。`modtool.text_of`）。一覧と右の枠と通知はこちらを出す
            "name": modtool.text_of(manifest.get("name"), name),
            "desc": modtool.text_of(manifest.get("description")),
            "version": manifest.get("version") or "",
            "author": manifest.get("author") or "",
            "entry": manifest.get("entry") or "mod.py",
            "api": manifest.get("api", ml.DEFAULT_API),
            "settings": manifest.get("settings") or {},
            "after": manifest.get("after") or [],
            "before": manifest.get("before") or [],
            "debug": bool(manifest.get("debug")),
            # 本体が取り込んだので降ろした mod。
            # 値は取り込まれた版（"main_024"）。
            # 読み込みの扱いは debug と同じだが、
            # 表示では分ける（伏せた理由が違う）。
            "superseded": manifest.get("superseded") or "",
            # 開発中（9xx）。
            # 読み込みの扱いは debug と同じ（デバッグモードのみ）。
            # 判定はローダの語彙（`is_wip`）を借りる ― 番号帯の規則をここに写すと、
            # 片方だけ直したとき読み込みと表示がずれる。
            # `local/` に居るものは開発中に数えない。
            # 移した MOD は 9xx の番号を残したままなので（TECH.md §2.6.2）、
            # 番号だけで見ると `_hidden()` がデバッグモードを要求してしまい、
            # 普段の遊びの一覧から消える。`discover()` の `wip` と同じ扱いに揃える。
            "wip": ml.is_wip(name) and name not in local,
            # `local/` に在る（配る予定が無い）。読み込みの条件は順序ファイルの
            # 記載だけで、デバッグモードは要らない。
            "local": name in local,
            # MOD 同梱の道具（`323_` §4）。GUI はボタンを出して別プロセスで開くだけ。
            "tool": manifest.get("tool"),
            # 記録の置き場所（`state/` からの相対）。行の右クリックの「記録を開く」が開く先。
            "state": manifest.get("state") or [],
        })
    return {"mods": mods, "disabled": disabled, "problems": found["problems"],
            "debug_mode": bool(found.get("debug_mode"))}


def mod_title(mod: dict) -> str:
    """画面に出す MOD の名前（`read_mods` の `name`）。`name` を持たない行は日本語の名前かフォルダ名。"""
    return mod.get("name") or mod.get("name_ja") or mod.get("dir") or ""


def state_targets(mod: dict) -> list[tuple[str, str]]:
    """MOD の記録のうち、いま在るもの: `(宣言の相対パス, 実パス)` の並び。

    宣言だけ在って中身が無い（まだ遊んでいない）ものは数えない。
    開いても空のフォルダが出るだけなので、項目を押せなくする方が伝わる。
    """
    found = []
    for rel in mod.get("state") or []:
        path = os.path.join(STATE_DIR, *rel.split("/"))
        if os.path.exists(path):
            found.append((rel, path))
    return found


def write_order(names: list[str], disabled: set[str]) -> None:
    """順序と無効一覧を書き戻す。

    `disabled` は `names` の並びで書く。
    差分を見たときに一覧と同じ順で並ぶ方が追いやすいのと、
    無効にした順で溜まっていくのを避けるため。
    """
    off = [n for n in names if n in disabled]
    # 落ちても壊れない書き方は `ml.write_json` に一本化してある。
    # ここは MOD の構成そのもの（適用順と有効/無効）なので、
    # 壊れると一覧が組み直せない。
    # 失敗は例外にする ― `save()` が捕まえてダイアログに出す（config.py の
    # `_save_settings_json` と同じ理由で、GUI の操作の結果だから）。
    path = ml.order_path(MODS_DIR)
    if not ml.write_json(path, {"order": names, "disabled": off}, indent=2):
        raise OSError("cannot write {}".format(path))


def read_config() -> dict:
    data = _read_json(CONFIG_PATH)
    return data if isinstance(data, dict) else {}


def write_config(data: dict) -> None:
    """`gui.json`（窓の位置など GUI だけの覚え書き）を書く。

    失っても既定値で開き直せるだけなので、書けなくても黙って続ける。
    書き方は他と揃える（規則は `ml.write_json` に一本化してある）。
    """
    os.makedirs(SETTINGS_DIR, exist_ok=True)
    ml.write_json(CONFIG_PATH, data, indent=2)


def warning_until(until, now: datetime.datetime | None = None) -> tuple[bool, str]:
    """期限付きの警告の `(まだ出すか, 「… まで表示」)`。期限が読めなければ `(True, "")`。

    ローダは期限を注入のときにしか見ないので、注入し直さないまま期限を過ぎた status.json の行もここで落とす。
    """
    try:
        moment = datetime.datetime.fromisoformat(str(until))
    except (TypeError, ValueError):
        return True, ""
    if (now or datetime.datetime.now()) >= moment:
        return False, ""
    return True, t("{moment} まで表示", moment="{:%Y-%m-%d %H:%M}".format(moment))


def update_config(**values) -> None:
    """`settings/gui.json` の一部だけ書き換える。

    覚えていることが増えても（窓の位置・ゲームの場所…）互いを消さないように、
    必ず読んでから書く。
    **書けなくても止めない** ― 設定を残せないことと、
    ウィンドウが使えないことは別の話なので。
    """
    try:
        cfg = read_config()
        cfg.update(values)
        write_config(cfg)
    except Exception:
        pass


# --------------------------------------------------------------------------
# 画面の言語（メニューの「言語 / Language」）
# --------------------------------------------------------------------------
# `gui.json` の `language`。`game` はゲームの表示言語に合わせる（既定）。
# メニューの見出しは訳さない。読めない言語の画面になっても戻る口を見つけられるように。
LANGUAGE_MENU = "言語 / Language"
LANGUAGE_GAME = "game"
LANGUAGE_CHOICES = (
    (LANGUAGE_GAME, i18n.mark("ゲームに合わせる")),
    ("ja", "日本語"),
    ("en", "English"),
)


def chosen_language(cfg: dict) -> str:
    """`gui.json` に覚えた言語の選び方。知らない値と未設定は `game`。"""
    value = cfg.get("language")
    if any(value == code for code, _label in LANGUAGE_CHOICES):
        return value
    return LANGUAGE_GAME


def decide_language(cfg: dict) -> str:
    """画面の言語を決めて `IML_LANG` に入れ、その言語コードを返す。

    決める順は「`IML_LANG` → `gui.json` の `language` → ゲームの表示言語 → `ja`」。
    後ろの2つは `modtool.use_game_language`。
    `IML_LANG` に入れるので、ここから開く MOD の設定画面（別プロセス）も同じ言語で開く。
    """
    if not (os.environ.get(modtool.LANG_ENV) or "").strip():
        choice = chosen_language(cfg)
        if choice != LANGUAGE_GAME:
            os.environ[modtool.LANG_ENV] = choice
    return modtool.use_game_language(root=ROOT)


# --------------------------------------------------------------------------
# ウィンドウの大きさと位置
# --------------------------------------------------------------------------
# 初めて開くときの大きさ。
# 一覧 15 行と、MOD を選んだときに伸びる説明欄（最大 5 行）と、
# 足元のボタンが全部入る高さを取る。
# 1000x620 では、選んだ瞬間に説明が伸びて一覧が潰れ、窓の下が詰まっていた。
GEOMETRY_DEFAULT = "1180x760"

#: 設定ダイアログの高さを決めるときに、画面の高さとして見る上限。
#: ダイアログの高さはこれと画面の高さの低いほうの 85% まで。超える分は巻き取りで見せる。
DIALOG_SCREEN_CAP = 1080


def _on_screen(root: tk.Misc, geom: str) -> bool:
    """`WxH+X+Y` が画面の中に居るか。

    覚えた位置をそのまま使うと、
    モニタを外した後などに**画面の外へ出て掴めない窓**になる。
    左上が仮想デスクトップの内側にあることだけ確かめて、
    外れていたら位置は捨てて大きさだけ使う。
    """
    try:
        size, x, y = geom.replace("+-", "+~").split("+")
        x, y = int(x.replace("~", "-")), int(y.replace("~", "-"))
        w, h = (int(v) for v in size.split("x"))
    except Exception:
        return False
    # 仮想デスクトップ（マルチモニタ全体）の範囲。
    # 左と上は負にもなりうる。
    vw, vh = root.winfo_vrootwidth(), root.winfo_vrootheight()
    vx, vy = root.winfo_vrootx(), root.winfo_vrooty()
    # タイトルバーを掴める程度に見えていれば良しとする。
    return (vx - w + 120 <= x <= vx + vw - 120) and (vy <= y <= vy + vh - 60)


def restore_geometry(root: tk.Tk, cfg: dict) -> None:
    """前回の大きさと位置に戻す。壊れた値なら既定で開く。"""
    geom = cfg.get("window")
    if isinstance(geom, str) and "x" in geom:
        root.geometry(geom if _on_screen(root, geom) else geom.split("+")[0])
    else:
        root.geometry(GEOMETRY_DEFAULT)
    if cfg.get("window_maximized"):
        root.state("zoomed")


def read_status() -> dict:
    """`out/status.json` を読む。無ければ空。

    これがこのウィンドウと「実際に動いたゲーム」の唯一の接点。
    ローダが boot の最後に書き出す（`instantale_modloader.write_status`）。
    注入が成功したかどうかと **mod が入ったかどうかは別の話**なので、
    ここを読まないと「28個中3個が失敗」を画面に出せない。
    """
    data = _read_json(STATUS_PATH)
    return data if isinstance(data, dict) else {}


# --------------------------------------------------------------------------
# mod の追加
# --------------------------------------------------------------------------
def install_from_zip(zip_path: str) -> list[str]:
    """zip を `runtime/mods/` へ展開する。入っている mod のフォルダ名を返す。

    `mod.json` を持つフォルダを mod とみなす（ローダの探索規則と同じ）。
    zip の作り方は2通りあるので両方受ける。

        mymod.zip/mod.json              中身だけを固めたもの → zip 名をフォルダ名にする
        mymod.zip/mymod/mod.json        フォルダごと固めたもの → その名前を使う

    展開先を絶対パスで検査してから書く。
    zip の中の名前は信用できない（`../` を含む細工で mods/ の外へ書ける）。
    """
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        if not names:
            raise ValueError("zip ファイルが空です")

        # mod.json の位置から、mod のフォルダがどこかを決める。
        roots = set()
        for name in names:
            parts = name.replace("\\", "/").split("/")
            if parts[-1] != ml.MANIFEST_NAME:
                continue
            roots.add("/".join(parts[:-1]))
        if not roots:
            raise ValueError("{} が見つかりません（MOD の zip ファイルではありません）".format(
                ml.MANIFEST_NAME))
        # 別の mod のフォルダの中にある mod.json は、その mod の中身として一緒に写す。
        # 独立した mod として mods/ 直下へもう1つ置くと、同じものが2回読み込まれる。
        roots = {r for r in roots
                 if not any(o != r and (o == "" or r.startswith(o + "/")) for o in roots)}

        installed = []
        for root in sorted(roots):
            if root == "":
                # 中身だけの zip。
                # zip のファイル名をフォルダ名にする。
                folder = os.path.splitext(os.path.basename(zip_path))[0]
            else:
                folder = root.split("/")[-1]
            dest = os.path.abspath(os.path.join(MODS_DIR, folder))
            if not dest.startswith(os.path.abspath(MODS_DIR) + os.sep):
                raise ValueError("展開先が mods/ の外を指しています: {}".format(folder))

            prefix = (root + "/") if root else ""
            members = [n for n in names if n.replace("\\", "/").startswith(prefix)]
            for member in members:
                rel = member.replace("\\", "/")[len(prefix):]
                if not rel or rel.startswith("../") or ".." in rel.split("/"):
                    continue
                target = os.path.abspath(os.path.join(dest, rel))
                if not target.startswith(dest + os.sep) and target != dest:
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                keep_edited_default(target)     # 書き換えた同梱の既定を手元の名前へ逃がす（更新と同じ）
                with zf.open(member) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)
            installed.append(folder)
        return installed


def install_from_folder(src: str) -> str:
    """フォルダを `runtime/mods/` へ複製する。フォルダ名を返す。"""
    src = os.path.abspath(src)
    if not os.path.isfile(os.path.join(src, ml.MANIFEST_NAME)):
        raise ValueError("{} がありません（MOD のフォルダではありません）".format(
            ml.MANIFEST_NAME))
    folder = os.path.basename(src.rstrip(os.sep))
    dest = os.path.join(MODS_DIR, folder)
    if os.path.abspath(dest) == src:
        return folder      # もう mods/ の中にある
    def copy(source, target, *, follow_symlinks=True):
        keep_edited_default(target)     # 書き換えた同梱の既定を手元の名前へ逃がす（更新と同じ）
        return shutil.copy2(source, target, follow_symlinks=follow_symlinks)
    shutil.copytree(src, dest, dirs_exist_ok=True, copy_function=copy)
    return folder


# --------------------------------------------------------------------------
# 設定のウィンドウ
# --------------------------------------------------------------------------
class SettingsDialog(tk.Toplevel):
    """1つの mod の設定を編集する。宣言（`mod.json` の "settings"）に従って組む。

    既定と同じ値は**書かない**。
    `mod_settings.json` に残すのは変えた値だけで、
    そうしておくと mod の既定値が新しい版で変わったときにその変更が届く（全部書き出すと、
    既定を上書きし続ける形になって永久に古い値で動く）。

    窓の幅と位置は覚える（`settings/gui.json` の `settings_window`）。
    **mod ごとではなく1つ**で、どの mod の設定を開いても同じ場所に出る
    ― 設定を見て回るときに毎回同じ所に出る方が追いやすい。
    高さは覚えない。
    設定の数で変わるので、覚えた高さを当てると項目が切れるか余白が空く。

    項目が画面に入り切らない
    mod があるので、**設定の並びだけを巻き取り可能**にしてある（ボタンの列は下に据え置き）。
    以前は中身の高さをそのまま窓の高さにしていたので、
    項目が多いと OK ボタンごと画面の外へ出て、設定を保存できなかった。
    巻き取りが出るのは入り切らないときだけで、収まる mod の見え方は変わらない。
    """

    def __init__(self, master: tk.Misc, mod: dict, chosen: dict):
        super().__init__(master)
        self.title(t("{name} の設定", name=mod_title(mod)))
        # Toplevel は素の tk widget なので、
        # ttk の
        # style ではなく直に地の色を渡す（渡さないと本体の窓と違う灰色が出る）。
        self.configure(background=PALETTE["bg"])
        self.transient(master)
        self.resizable(True, True)
        self.mod = mod
        # 文字列の既定値の訳を引く MOD の表（`_default_text`）。mod の辞書に実在パスが無ければ表は引かない
        self.tr = i18n.translator(mod["path"]) if mod.get("path") else None
        self.result: dict | None = None
        self.vars: dict[str, tuple[dict, tk.Variable]] = {}

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        # 設定の並びは Canvas に載せて巻き取れるようにする。
        # ボタンの列は `outer` の下の段に置くので、
        # どれだけ項目があっても画面から出ない。
        self.canvas = tk.Canvas(outer, borderwidth=0, highlightthickness=0,
                                background=PALETTE["bg"])
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scroll = ttk.Scrollbar(outer, orient="vertical",
                                    command=self.canvas.yview,
                                    style="Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.scroll.set)

        frame = ttk.Frame(self.canvas)
        self.body = frame
        self.body_id = self.canvas.create_window((0, 0), window=frame, anchor="nw")
        # 中身の幅は Canvas に合わせる（合わせないと説明の折り返しと入力欄の伸縮が効かず、
        # 窓を広げても左端に寄ったままになる）。
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self.body_id, width=e.width))
        frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        ttk.Label(frame, text=mod["dir"], style="Sub.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        row = 1
        group = ""
        # 説明の折り返しは枠の幅に合わせる（幅を決め打つと、ウィンドウを広げても細く折れたままになる）。
        notes = []
        frame.bind("<Configure>", lambda e: [
            label.configure(wraplength=max(240, e.width - frame.grid_bbox(0, 0)[2] - 24))
            for label in notes], add="+")
        # 宣言の表示名は画面の言語の側（`modtool.label_lang`）
        self.lang = lang = modtool.label_lang()
        for name, decl in mod["settings"].items():
            # 見出し（`"group"`）が変わる所で区切る。同じ見出しは並んでいる間だけまとまる。
            heading = decl.get("group", {}).get(lang, "")
            if heading and heading != group:
                # 2つ目からは線も引く。見出しの字は控えめなので、字だけだと境目が弱い。
                if row > 1:
                    ttk.Separator(frame).grid(row=row, column=0, columnspan=2,
                                              sticky="ew", pady=(12, 6))
                    row += 1
                ttk.Label(frame, text=heading, style="Group.TLabel").grid(
                    row=row, column=0, columnspan=2, sticky="w", pady=(0, 2))
                row += 1
            group = heading
            value = chosen.get(name, decl["default"])
            ttk.Label(frame, text=decl["label"][lang]).grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=3)
            widget, var = self._field(frame, decl, value)
            # 伸ばすのは文字列と選択肢だけ。数の欄は短いまま左に置く。
            widget.grid(row=row, column=1, pady=3,
                        sticky="ew" if decl["type"] in ("str", "choice") else "w")
            self.vars[name] = (decl, var)
            row += 1
            note = decl["note"][lang]
            if note:
                label = ttk.Label(frame, text=modtool.by_sentence(note), style="Sub.TLabel",
                                  wraplength=420, justify="left")
                label.grid(row=row, column=1, sticky="w", pady=(0, 2))
                notes.append(label)
                row += 1
            # 既定値を必ず見せる。
            # 「元に戻したい」ときに何に戻すのかが分かるように。
            # 書き方は同梱の設定画面と揃える（真偽は ON / OFF、空は（空）、選択肢は表示名）。
            ttk.Label(frame, text=t("既定: {value}", value=modtool.shown(self._default_text(decl), decl)),
                      style="Faint.TLabel").grid(row=row, column=1, sticky="w", pady=(0, 8))
            row += 1

        frame.columnconfigure(1, weight=1)
        bar = ttk.Frame(outer)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        # 並びと色は同梱の設定画面と揃える（書き込む操作に色を持たせ、右に寄せる）。
        ttk.Button(bar, text=t("既定に戻す"), command=self._reset).pack(side="left")
        ttk.Label(bar, text=t("次にゲームを起動したときから効きます"),
                  style="Faint.TLabel").pack(side="left", padx=12)
        ttk.Button(bar, text=t("キャンセル"), command=self._close).pack(side="right")
        ttk.Button(bar, text=t("保存"), style="Accent.TButton", command=self._ok).pack(
            side="right", padx=6)

        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._restore()
        self.grab_set()
        self.wait_window()

    # -- 窓の幅と位置 --------------------------------------------------------
    def _restore(self) -> None:
        geom = read_config().get("settings_window")
        # 中身を組み終えてからでないと、必要な寸法が分からない。
        height = self._fit_height()
        width = self.winfo_reqwidth()

        remembered = isinstance(geom, str) and "x" in geom
        if remembered:
            try:
                width = max(int(geom.split("x")[0]), width)
            except ValueError:
                pass

        # 覚えていなければ置き場所は Tk に任せる（大きさだけ指定する）。
        pos = ""
        if remembered:
            if "+" in geom and _on_screen(self, geom):
                pos = geom[geom.index("+"):]
            else:
                # 覚えた位置が画面の外。
                # 大きさだけ指定すると画面の左上に張り付くので、
                # 呼び出し元の窓に重ねる（Tk が transient に選ぶのと同じ）。
                master = self.master
                pos = "+{}+{}".format(master.winfo_rootx() + 60,
                                      master.winfo_rooty() + 60)
        self.geometry("{}x{}{}".format(width, height, pos))

    def _fit_height(self) -> int:
        """窓の高さを返し、入り切らなければ巻き取りを出す。

        Canvas は中の物に合わせて伸びないので、こちらから要求する高さを渡す。
        そうしないと「中身が収まる mod」でも
        Tk の既定の高さ（中身とは無関係）が窓の高さになる。
        """
        self.update_idletasks()
        content = self.body.winfo_reqheight()
        self.canvas.configure(width=self.body.winfo_reqwidth(), height=content)
        self.update_idletasks()

        natural = self.winfo_reqheight()        # 余白 + 中身 + ボタンの列
        # 画面が高くても、縦 1080 の画面と同じ高さで止める。
        # 画面の高さだけで決めていたので、縦 1440 の画面では 1224 まで伸び、
        # 設定の多い MOD は窓が縦 1080 を超えていた。
        limit = int(min(self.winfo_screenheight(), DIALOG_SCREEN_CAP) * 0.85)
        if natural <= limit:
            self.scroll.grid_remove()
            return natural
        self.scroll.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        # 窓を上限まで詰めたぶんだけ、見える中身も縮む。
        self.canvas.configure(height=max(content - (natural - limit), 80))
        return limit

    def _on_wheel(self, event: tk.Event) -> None:
        """巻き取りが出ているときだけホイールを効かせる。"""
        if not self.scroll.winfo_ismapped():
            return
        self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")

    def _close(self) -> None:
        update_config(settings_window=self.geometry())
        self.destroy()

    def _default_text(self, decl):
        """欄と「既定:」に出す既定値。文字列の既定値は MOD の表で画面の言語に引く（無ければ原文）。

        MOD は既定値と同じ文字列をゲームの言語で出す（`DEFAULT_… = i18n.mark(…)` と比べて `t()` で引く）ので、
        英語の画面で日本語の既定値を見せると、ゲームに出る文と食い違う。
        保存する値は原文のまま（`_ok` が欄の訳を原文へ戻す）。日本語の画面では原文がそのまま出る。
        """
        default = decl["default"]
        if decl["type"] != "str" or not isinstance(default, str) or self.tr is None:
            return default
        return self.tr.lookup(default)

    def _field(self, parent, decl, value):
        kind = decl["type"]
        if kind == "str" and value == decl["default"]:
            value = self._default_text(decl)
        if kind == "bool":
            var = tk.BooleanVar(value=bool(value))
            return ttk.Checkbutton(parent, variable=var), var
        if kind == "choice":
            # 欄には表示名（`value_labels`）を出す。値へ戻すのは `_ok` の `choice_value`。
            var = tk.StringVar(value=C.choice_text(decl, value, self.lang))
            box = ttk.Combobox(parent, textvariable=var, state="readonly",
                               values=[C.choice_text(decl, v, self.lang) for v in decl["values"]])
            return box, var
        # int / float / str。
        # int / float の空欄は「未指定」（allow_null の設定で許される）。
        # str の空欄は**空文字列という値**（`_ok` を参照）。
        var = tk.StringVar(value="" if value is None else str(value))
        if kind in ("int", "float"):
            return ttk.Entry(parent, textvariable=var, width=14), var
        return ttk.Entry(parent, textvariable=var), var

    def _reset(self) -> None:
        for name, (decl, var) in self.vars.items():
            default = decl["default"]
            if decl["type"] == "bool":
                var.set(bool(default))
            elif decl["type"] == "choice":
                var.set(C.choice_text(decl, default, self.lang))
            else:
                default = self._default_text(decl)
                var.set("" if default is None else str(default))

    def _ok(self) -> None:
        chosen, bad = {}, []
        for name, (decl, var) in self.vars.items():
            raw = var.get()
            if decl["type"] == "choice":
                raw = C.choice_value(decl, raw, self.lang)
            elif decl["type"] == "str" and raw == self._default_text(decl):
                # 欄に出した既定値の訳は、既定値（原文）として扱う（書かない）
                raw = decl["default"]
            if isinstance(raw, str) and raw.strip() == "" \
                    and decl["type"] != "str":
                # 空欄 = 未指定。
                # ただし str では**空文字列そのものが値**（「空でゲームのまま」のような設定がある。
                # `314_` の文言）。
                # None に変えると coerce が「null は許されていない」で弾き、
                # 既定が空の欄は未編集で OK を押しただけでエラーになる。
                raw = None
            ok, value, why = C.coerce(decl, raw, shown=True)
            if not ok:
                bad.append("{}: {}".format(C.full_label(decl, self.lang), why))
                continue
            # 既定と同じなら書かない（上記の docstring 参照）。
            if value != decl["default"]:
                chosen[name] = value
        if bad:
            messagebox.showerror(t("値が不正です"),"\n".join(bad), parent=self)
            return
        self.result = chosen
        self._close()


# --------------------------------------------------------------------------
# 更新内容のウィンドウ
# --------------------------------------------------------------------------
class ReleaseNotesDialog(tk.Toplevel):
    """上げた版の Release の本文を出す（`App._check_notes`）。

    更新ボタンを押すだけで GitHub も Discord も見ない人に、何が変わったかを届けるための窓。
    何版も飛ばしたときは、間の版を新しい順に続けて出す。
    モーダルにしない。読みながら一覧で新しい MOD を探せるように。
    """

    def __init__(self, master: tk.Misc, notes: list[dict]):
        super().__init__(master)
        if len(notes) == 1:
            self.title(t("{tag} の更新内容", tag=notes[0]["tag"]))
        else:
            self.title(t("{first} から {last} までの更新内容", first=notes[-1]["tag"], last=notes[0]["tag"]))
        self.configure(background=PALETTE["bg"])
        self.transient(master)
        self.url = notes[0]["url"]

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)
        box = ttk.Frame(outer)
        box.pack(fill="both", expand=True)
        # 書体と地の色は一覧の説明欄（`App._build_info`）と揃える。
        text = tk.Text(box, wrap="char", relief="flat", bd=0,
                       width=1, height=1, padx=12, pady=8,
                       font="TkDefaultFont",
                       background=PALETTE["surface"],
                       foreground=PALETTE["text"],
                       highlightthickness=1,
                       highlightbackground=PALETTE["control_edge"],
                       highlightcolor=PALETTE["control_edge"],
                       cursor="arrow")
        text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        scroll.pack(side="left", fill="y")
        text.configure(yscrollcommand=scroll.set)

        base = tkfont.nametofont("TkDefaultFont")
        h1 = base.copy()
        h1.configure(weight="bold", size=FONT_SIZE + 4)
        h2 = base.copy()
        h2.configure(weight="bold", size=FONT_SIZE + 1)
        bold = base.copy()
        bold.configure(weight="bold")
        gap = base.copy()
        gap.configure(size=max(4, FONT_SIZE // 2))
        # Python 側の Font が捨てられると Tk の font も消えて既定の字に戻るので、窓が持つ。
        self._fonts = (h1, h2, bold, gap)
        indent = base.measure("・")
        text.tag_configure("h1", font=h1, spacing1=14, spacing3=6)
        text.tag_configure("h2", font=h2, foreground=PALETTE["accent_dim"],
                           spacing1=10, spacing3=4)
        text.tag_configure("para", spacing2=3, spacing3=2)
        text.tag_configure("item", spacing1=4, spacing2=3, spacing3=2,
                           lmargin1=4, lmargin2=4 + indent)
        text.tag_configure("cont", spacing2=3, spacing3=2,
                           lmargin1=4 + indent, lmargin2=4 + indent)
        text.tag_configure("gap", font=gap)
        # 太字とコードは行の tag の後ろに足すので、後から作った方が勝つ（Tk の規則）。
        text.tag_configure("bold", font=bold)
        text.tag_configure("code", foreground=PALETTE["text_sub"],
                           background=PALETTE["raised"])
        # 日本語は字で、ほかの言語は語の切れ目で折り返す（一覧の説明欄と同じ。`App._build_info`）。
        # 版ごとに選んだ言語が違うことがあるので、窓全体でなく版の文に tag で掛ける。
        text.tag_configure("words", wrap="word")

        for note in notes:
            extra = ("words",) if note.get("lang", "ja") != modtool.SOURCE_LANG else ()
            for chunk, tags in markdown_runs(note["body"]):
                text.insert("end", chunk, tags + extra)
            text.insert("end", "\n", ("gap",))
        text.configure(state="disabled")
        self.text = text

        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Label(bar, text=t("GitHub の Release と同じ内容です"),
                  style="Faint.TLabel").pack(side="left")
        ttk.Button(bar, text=t("閉じる"), command=self.destroy).pack(side="right")
        if self.url:
            ttk.Button(bar, text=t("GitHub で開く"), command=self._open).pack(
                side="right", padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        # 一覧の窓に重ねて出す。
        # 窓の外に出ると気付かれないので、置き場所は覚えない。
        master.update_idletasks()
        w = min(760, max(480, master.winfo_width() - 120))
        h = min(680, max(360, master.winfo_height() - 80))
        x = master.winfo_rootx() + (master.winfo_width() - w) // 2
        y = master.winfo_rooty() + (master.winfo_height() - h) // 2
        self.geometry("{}x{}+{}+{}".format(w, h, max(0, x), max(0, y)))
        self.lift()
        self.focus_set()

    def _open(self) -> None:
        import webbrowser
        webbrowser.open(self.url)


# --------------------------------------------------------------------------
# 説明の吹き出し
# --------------------------------------------------------------------------
class Tooltip:
    """widget に説明を出す。

    一覧の「有効」「設定」の列は記号しか出ていない（チェック、● と ○）。
    何を表しているかも、押せることも、触ってみるまで判らない。
    列の意味を見出しに全部書くと幅が要るので、指した所だけ出す。

    `text` には文字列のほか、event を受けて文字列を返す関数を渡せる。
    列ごとに中身を変えるため ― 出す物が変わったら出し直し、空を返したらしまう。
    """

    DELAY = 550          # ms。動かしている最中に次々出さないための間

    def __init__(self, widget: tk.Misc, text) -> None:
        self.widget = widget
        self.text = text
        self.tip: tk.Toplevel | None = None
        self.pending: str | None = None
        self.showing = ""
        # add="+" で足す。
        # この widget には既に別の用途の割り当てがある（一覧のドラッグなど）ので、
        # 置き換えると壊れる。
        widget.bind("<Motion>", self._on_motion, add="+")
        widget.bind("<Leave>", lambda _e: self._hide(), add="+")
        widget.bind("<Button-1>", lambda _e: self._hide(), add="+")
        widget.bind("<Button-3>", lambda _e: self._hide(), add="+")

    def _resolve(self, event: tk.Event) -> str:
        if callable(self.text):
            try:
                return self.text(event) or ""
            except Exception:
                return ""       # 説明が出ないことと、一覧が使えないことは別の話
        return str(self.text)

    def _on_motion(self, event: tk.Event) -> None:
        text = self._resolve(event)
        if text == self.showing:
            return              # 同じ物の上を動いているだけ。出し直さない
        self._hide()
        if not text:
            return
        x, y = event.x_root + 16, event.y_root + 22
        self.pending = self.widget.after(
            self.DELAY, lambda: self._show(text, x, y))

    def _show(self, text: str, x: int, y: int) -> None:
        self.pending = None
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)            # 枠もタイトルも出さない
        tip.configure(background=PALETTE["border"])
        tk.Label(tip, text=text, justify="left", bd=0, padx=8, pady=5,
                 background=PALETTE["surface"],
                 foreground=PALETTE["text"]).pack(padx=1, pady=1)
        tip.wm_geometry("+{}+{}".format(x, y))
        self.tip = tip
        self.showing = text

    def _hide(self) -> None:
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None
        self.showing = ""


# --------------------------------------------------------------------------
# GUI 本体
# --------------------------------------------------------------------------
class App(ttk.Frame):
    # (キー, 見出し, 幅, 寄せ, 伸ばすか)「有効」はここに無い。
    # チェックは絵なので、Treeview で絵を置ける唯一の列（一番左の #0）に入れる。
    # 見出しは日本語の原文。出す所で `t()` に通す。
    COLUMNS = (
        ("order", i18n.mark("順"), 40, "center", False),
        ("kind", i18n.mark("種別"), 56, "center", False),
        ("name_ja", i18n.mark("名前"), 230, "w", True),
        # 設定の有無と前回の結果は名前のすぐ右に置く。一覧が狭いと右の列から
        # 枠の外へ出るので、切れてよい列（フォルダ名・版・作者）を右へ寄せる。
        ("cfg", i18n.mark("設定"), 44, "center", False),
        ("state", i18n.mark("前回"), 64, "center", False),
        # 英名（mod.json の name.en）ではなくフォルダ名を出す。ログ・
        # load_order.json・`after` の宣言はどれもフォルダ名で書かれるので、
        # 一覧と突き合わせるときはこちらのほうが役に立つ。英名は検索
        # （`_matches`）と mod.json には残っている。
        ("dir", i18n.mark("フォルダ名"), 170, "w", True),
        ("version", i18n.mark("版"), 40, "center", False),
        ("author", i18n.mark("作者"), 110, "w", False),
    )

    #: 名前の列をこれより狭くしない。一覧を狭めたときに名前が1文字幅まで潰れるのを止める。
    NAME_MIN = 150

    # 列に指したときに出す説明。
    # 記号だけの列（有効・設定）は、意味と「押せる」ことの両方を書く
    # ― 見出しの文字数では入りきらない。
    COLUMN_HELP = {
        "on": i18n.mark("この MOD を適用するかどうか。クリックで切り替え（Space キーでも同じ）"),
        "order": i18n.mark("適用される順番"),
        "kind": i18n.mark("修正 = 本体の挙動を直す ／ 計測 = 読み取り専用の記録（開発者向け）\n"
                          "追加 = 新しい機能 ／ 取込済 = 本体か別の MOD が同じ修正を取り込んだもの\n"
                          "基盤 = 他より先に動く土台 ／ 開発中 = 未公開（手元だけ）"),
        "name_ja": i18n.mark("行をドラッグすると適用順を変えられます"),
        "dir": i18n.mark("ログに出る MOD の名前"),
        "cfg": i18n.mark("● 変更あり ／ ○ 既定のまま。クリックで設定を開く"),
        "version": i18n.mark("mod.json に書かれた版"),
        "author": i18n.mark("mod.json に書かれた作者"),
        "state": i18n.mark("前回の注入の結果。「適用」以外だった行は赤で出ます"),
    }

    # 絞り込みの種類。
    # 並び順は「よく使う順」。
    # 値は日本語の原文で、絞り込みの判定（`_filter_key`）もこの字で行う。欄に出すのは `t()` に通した字。
    FILTERS = (i18n.mark("すべて"), i18n.mark("有効のみ"), i18n.mark("無効のみ"),
               i18n.mark("前回失敗"), i18n.mark("設定あり"))

    def __init__(self, master: tk.Tk) -> None:
        super().__init__(master, padding=10)
        self.pack(fill="both", expand=True)

        self.mods: list[dict] = []
        self.disabled: set[str] = set()
        self.problems: list[str] = []
        self.settings: dict = {}          # mod_settings.json の中身
        self.status: dict = {}            # out/status.json の中身
        self.drag: str | None = None      # ドラッグ中の mod のフォルダ名
        self.dirty = False
        self.busy = False
        # 新しい版（版, 落とす zip。`pick_package` の dict）。
        # `update` と名付けると tkinter の `Misc.update()` を覆うので別の名前にする。
        self.available_update: tuple[str, dict] | None = None
        self._status_text = ""            # 状態表示に今出ている文言
        self.shown_count = 0              # 絞り込みの結果、一覧に出ている数
        # デバッグモード。
        # 切のあいだ、開発者向けの MOD は一覧に出ないし読み込まれもしない。
        # 実体は settings/loader.json で、ローダも同じ値を読む。
        self.debug_mode = False
        # 絞り込みの条件。
        # widget より先に作る（`_build` の中で参照する）。
        self.query = tk.StringVar()
        self.filter_mode = tk.StringVar(value=t(self.FILTERS[0]))
        # メニューのチェックの見た目。
        # 実体は `self.debug_mode` の方で、こちらは表示専用（`reload` が毎回
        # `set` で揃える）。
        self.debug_var = tk.BooleanVar(value=False)
        # ログの世代管理。
        # こちらは GUI 側に控えを持たず、チェックの状態がそのまま今の値になる（`reload` が
        # logrotate に聞いて揃える）。
        # 実体は debug と同じ
        # settings/loader.json だが、**読むのはローダではなく注入する側**（tools/logrotate.py）。
        self.log_rotate_var = tk.BooleanVar(value=True)
        # 注入は別スレッドで動くので、進捗はキュー越しに受け取ってメインスレッドの
        # after で描く（tkinter は他スレッドから触れない）。
        # 中身は文言が主で、"notes" だけ Release の一覧（`_check_notes`）。
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        # 最大化していない状態の大きさと位置。
        # 最大化中の値を覚えると、
        # 次に開いたときに画面いっぱいの「普通の窓」になってしまうので分けて持つ。
        self.geom = master.geometry()

        # 改名した MOD とローダに取り込んだ MOD の古いフォルダは一覧を読む前に消す。
        # 前の版の GUI の「更新」と、zip の手での展開は古いフォルダを残すので、ここで片付ける。
        dropped = ml.drop_renamed(MODS_DIR)
        self._build()
        self.reload()
        if dropped:
            absorbed = [name for name in dropped if name in ml.ABSORBED_MODS]
            renamed = [name for name in dropped if name not in ml.ABSORBED_MODS]
            notes = []
            if renamed:
                notes.append(t("名前の変わった MOD の古いフォルダを消しました: {names}",
                               names=t(LIST_SEP).join(renamed)))
            if absorbed:
                notes.append(t("ローダに取り込んだ MOD のフォルダを消しました: {names}",
                               names=t(LIST_SEP).join(absorbed)))
            self._set_status(" / ".join(notes))
        threading.Thread(target=self._check_update, daemon=True).start()
        threading.Thread(target=self._check_notes, args=(read_config(),),
                         daemon=True).start()
        # 進捗を拾う繰り返し。
        # 閉じるときに止める（止めないと、消えた widget を相手に1回だけ走って
        # Tk がエラーを吐く）。
        self._tick = self.after(100, self._drain_events)

        master.bind("<Configure>", self._on_configure)
        master.protocol("WM_DELETE_WINDOW", self._on_close)

    # -- 組み立て ----------------------------------------------------------
    def _build(self) -> None:
        self._build_menu()

        head = ttk.Frame(self)
        head.pack(fill="x")
        ttk.Label(head, text="Instantale ModLoader",
                  style="Title.TLabel").pack(side="left")
        ttk.Label(head, text=t("上から順に適用。行のドラッグで並べ替え"),
                  style="Sub.TLabel").pack(side="left", padx=(12, 0))
        # 新しい版が在るときだけ pack する（`_drain_events` の "update"）。
        self.update_btn = ttk.Button(head, command=self._update)

        # 絞り込み。
        # MOD が 30 個を超えると、上から目で追うしか無くなる。
        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(10, 0))
        ttk.Label(filters, text=t("検索"), style="Sub.TLabel").pack(side="left")
        entry = ttk.Entry(filters, textvariable=self.query, width=28)
        entry.pack(side="left", padx=(6, 0))
        entry.bind("<Escape>", lambda _e: self.clear_filter())
        self.search_entry = entry
        ttk.Label(filters, text=t("表示"), style="Sub.TLabel").pack(
            side="left", padx=(16, 0))
        modes = [t(mode) for mode in self.FILTERS]
        # 幅は字数で決まる。訳の長い言語では一番長い条件が収まるまで広げる（日本語は 10 に収まる）
        ttk.Combobox(filters, textvariable=self.filter_mode, state="readonly",
                     values=modes, width=max(10, max(len(mode) for mode in modes) + 1)).pack(
            side="left", padx=(6, 0))
        ttk.Button(filters, text=t("解除"), width=6,
                   command=self.clear_filter).pack(side="left", padx=(8, 0))
        self.count_label = ttk.Label(filters, text="", style="Faint.TLabel")
        self.count_label.pack(side="left", padx=(12, 0))
        # 条件が変わったら組み直す。
        # 入力のたびに走るが、30 個程度なら気にならない。
        self.query.trace_add("write", self._on_filter_change)
        self.filter_mode.trace_add("write", self._on_filter_change)

        # body は作るだけで、置くのは最後。
        # pack は先に置いた物から場所を配り、
        # 足りなくなった分は後ろの物から削られる ― 一覧を先に置くと、
        # 窓が低いときに**足元のボタンごと消える**（MOD を選んで説明が伸びた瞬間に、
        # 起動ボタンが画面の外に出ていたのはこれ）。
        # 下に付く物を先に確保して、余りを一覧に渡す。
        # 一覧と MOD 情報を左右に分ける。境目はドラッグで動かせる。
        # 説明の量は mod によって 3 倍以上ちがう（実測 55〜293px）ので、
        # どこかに決め打ちの高さを置くより、見る側で配分を決められる方がいい。
        self.panes = ttk.PanedWindow(self, orient="horizontal")
        body = ttk.Frame(self.panes, width=self.LIST_MIN)
        # 中身の大きさを外へ伝えない。Treeview は「いまの列幅の合計」を自分の
        # 要求幅として出すので、枠が広がって列が伸びると**要求幅まで一緒に
        # 増える**。PanedWindow は要求幅より狭くは畳まないため、一度広げると
        # 境目が左へ戻せなくなり、右の枠を広げられなくなる（実測：右が 378px
        # で頭打ちになった）。ここで切っておけば、幅は境目だけが決める。
        body.pack_propagate(False)

        # `show` に "tree" を含めるのは、#0 の列にチェックの絵を置くため（"headings" だけだと #0 が隠れて、
        # 絵を出す場所が無くなる）。
        self.check_on, self.check_off = check_images(self)
        self.tree = ttk.Treeview(body, columns=[c[0] for c in self.COLUMNS],
                                 show="tree headings", selectmode="browse",
                                 height=15)
        self.tree.heading("#0", text=t("有効", _ctx="列"), anchor="center")
        self.tree.column("#0", width=52, minwidth=52, stretch=False,
                         anchor="center")
        # 見出しの字が列の幅より広い言語では、字が収まる幅まで広げる（日本語の見出しは元の幅に収まる）。
        heading_font = tkfont.nametofont("TkHeadingFont")
        for key, title, width, anchor, stretch in self.COLUMNS:
            # 見出しは中身と同じ側に寄せる。
            # ttk の既定は中央なので、左寄せの列（名前・作者）で見出しだけが中に浮いて、
            # 列の切れ目が読めなくなる。
            title = t(title)
            width = max(width, heading_font.measure(title) + 16)
            self.tree.heading(key, text=title, anchor=anchor)
            self.tree.column(key, width=width, anchor=anchor, stretch=stretch)
        self.tree.column("name_ja", minwidth=self.NAME_MIN)
        # 無効な行は灰色にする。
        # チェックだけだと、一覧を眺めたときに「効いていない
        # mod がある」ことに気付きにくい。
        self.tree.tag_configure("off", foreground=PALETTE["text_faint"])
        # 前回の注入で入らなかった mod は赤。
        # ログを開かずに気付けるように。
        self.tree.tag_configure("bad", foreground=PALETTE["danger"])
        # 本体が取り込んだので降ろした mod。
        # デバッグモードのときだけ並ぶので、**計測 MOD と一緒に見えることになる**。
        # 同じ見た目だと「なぜ出ているのか」が混ざるため、
        # こちらは文字色も変える（無効な行の灰色とも別にする ― 切ってあるのではなく、
        # 要らなくなったので降ろした、という違いがある）。地は下の `taken`。
        self.tree.tag_configure("superseded", foreground=PALETTE["text_sub"])
        # 背景は文字色とは**別の軸**で、同じ行に重なる
        # （無効にした計測 MOD は灰字＋計測の地）。
        # 選択中は style.map の選択色が勝つ ― off /
        # bad の文字色が選択で消えるのと同じ振る舞いに揃う。
        #
        # 伏せる理由ごとに地の色を分ける。
        # デバッグモードを入れると計測・開発中・取込済が同時に並ぶので、
        # 1色でまとめると「なぜ出ているのか」が読めない。
        self.tree.tag_configure("dev", background=PALETTE["dev_bg"])
        self.tree.tag_configure("wip", background=PALETTE["wip_bg"])
        self.tree.tag_configure("taken", background=PALETTE["taken_bg"])
        # `local/` から読んだ行（配る予定が無い MOD。TECH.md §2.6.2）。
        # `dev` と同じ「背景の軸」だが、こちらは**デバッグモードに関係なく常に並ぶ**。
        # 普段の遊びの一覧に混ざるので、配布物に入るものと地の色で分かれている必要がある。
        self.tree.tag_configure("local", background=PALETTE["local_bg"])
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show_detail())
        self.tree.bind("<Button-1>", self._on_press)
        self.tree.bind("<B1-Motion>", self._on_drag)
        self.tree.bind("<ButtonRelease-1>", self._on_release)
        self.tree.bind("<space>", lambda _e: self._toggle())
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Return>", lambda _e: self._edit_settings())
        self.tree.bind("<Button-3>", self._on_context)
        self._build_row_menu()
        self.tree_tip = Tooltip(self.tree, self._tip_for)

        bar = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)

        # 置く順で、幅が足りないときに何を守るかが決まる。スクロールバーを
        # 先に確保し、残りを一覧に渡す。
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)

        self._build_info(self.panes)

        # 宣言と実体のずれ（順序・依存・非互換）。
        # これは**一覧ぜんぶに関わる**話で、選んだ mod の話ではないので、
        # 右の MOD 情報ではなく窓の下に置いたままにする。
        # 何も無ければ行ごと出さない。
        self.warn = ttk.Label(self, text="", style="Warn.TLabel",
                              wraplength=860, justify="left")

        foot = ttk.Frame(self)
        # このウィンドウで押すものの中で、これだけが「実際にゲームが変わる」操作。
        # 他と同じ濃さで並べると毎回探すことになるので、
        # 色を持たせて1つだけ立たせる。
        self.launch_btn = ttk.Button(foot, text=t("MOD を注入してゲームを起動"),
                                     style="Accent.TButton", command=self.launch)
        self.launch_btn.pack(side="left")
        self.unload_btn = ttk.Button(foot, text=t("MOD を外す"), command=self.unload)
        self.unload_btn.pack(side="left", padx=6)
        # 保存は一覧の脇ではなく起動の隣に置く。
        # 「並べ替えて、保存して、起動する」が一続きの流れなので、
        # 最後の2つが同じ場所にある方が追える。
        # 押せるかどうかが未保存の有無をそのまま表す（`_update_actions`）。
        self.save_btn = ttk.Button(foot, text=t("保存"), command=self.save)
        self.save_btn.pack(side="left")
        self.status_label = ttk.Label(foot, text="", style="Sub.TLabel")
        self.status_label.pack(side="left", padx=10)
        # 作業中の帯。
        # 動いていないときは出さない。
        # 幅は決め打ちで短くする。
        # clam の動く部分は溝の長さに関わらず 30px 弱にしかならないので、
        # 行いっぱいに伸ばすと、長い溝の上を小さな点が滑るだけになって、
        # 動いていることが伝わらない。
        self.progress = ttk.Progressbar(foot, mode="indeterminate", length=180,
                                        style="Thin.Horizontal.TProgressbar")

        # ここで置く順が、窓が足りないときに何を守るかを決める。
        # 下から順に確保して、最後に残りを一覧へ渡す。
        # 一覧は縮んでも行が減るだけだが、ボタンは消えると押せなくなる。
        foot.pack(side="bottom", fill="x", pady=(6, 0))
        self.warn.pack(side="bottom", fill="x")
        self.panes.pack(side="top", fill="both", expand=True, pady=(8, 0))
        self.panes.add(body, weight=3)
        self.panes.add(self.info, weight=1)
        # 境目の位置は窓が出来てから入れる。この時点の幅はまだ 1 なので、
        # いま sashpos を呼んでも捨てられる。
        self.after_idle(self._restore_sash)

    # -- MOD 情報（右の枠）--------------------------------------------------
    INFO_WIDTH = 430          # 初めて開いたときの幅
    TOGGLE_IDLE = i18n.mark("有効 / 無効")    # 何も選んでいないときの切り替えボタンの字（出す所で t()）
    INFO_MIN = 260            # これより狭いと中身が読めなくなる
    LIST_MIN = 420            # 一覧側にも同じだけ最低限を残す

    @staticmethod
    def _button_width(texts, source_width: int) -> int:
        """ボタンの幅（`ttk.Button` の `width`。平均の字幅の数）。

        日本語の画面では `source_width` のまま。ほかの言語では字の幅から決める
        （日本語に合わせた幅のままだと、英語では右の枠の一行が枠より広くなり右端が切れた）。
        """
        if modtool.label_lang() == modtool.SOURCE_LANG:
            return source_width
        font = tkfont.nametofont("TkDefaultFont")
        unit = font.measure("0") or 1
        return max(math.ceil(font.measure(text) / unit) for text in texts) + 1

    def _build_info(self, parent) -> None:
        """選んでいる mod の情報を出す枠。

        以前は窓の下いっぱいに帯で出していた。説明の長さが mod ごとに 3 倍以上
        ちがう（実測 55〜293px）ので、選び直すたびに一覧の高さが変わり、次に
        押そうとした行が動いていた。縦に置けば、説明が伸びても一覧は動かない。
        """
        self.info = ttk.Frame(parent, padding=(12, 0, 0, 0))
        info = self.info

        # 一番よく押すものを一番上の一行にまとめる。切り替えと並べ替えは
        # どちらも「選んでいる MOD をどう扱うか」なので、離して置くと目と
        # 手が行き来する。
        top = ttk.Frame(info)
        top.pack(fill="x")
        # 字は選んだ行に合わせて「無効にする」「有効にする」に替える（`_show_detail`）。
        # 幅は3つの字の最長に揃える（替わるたびに右の並びが動かないように）。
        self.info_toggle = ttk.Button(
            top, text=t(self.TOGGLE_IDLE), command=self._toggle,
            width=self._button_width((t(self.TOGGLE_IDLE), t("有効にする"), t("無効にする")), 11))
        self.info_toggle.pack(side="left")
        ttk.Label(top, text=t("位置"), style="Group.TLabel").pack(
            side="left", padx=(14, 5))
        self.info_move = []
        # 1つずつ動かす方は矢印だけにする。何をするかは指せば出る（`Tooltip`）。
        # 端まで送る方は語で書く（⤒ ⤓ はこの書体だと潰れて読めなかった）。
        for label, tip, command in (
                ("▲", i18n.mark("1つ上へ"), lambda: self._move(-1)),
                ("▼", i18n.mark("1つ下へ"), lambda: self._move(1)),
                (i18n.mark("先頭へ"), i18n.mark("一番上へ"), lambda: self._move_to(0)),
                (i18n.mark("末尾へ"), i18n.mark("一番下へ"), lambda: self._move_to(-1))):
            label = t(label)
            button = ttk.Button(top, text=label, command=command,
                                width=3 if len(label) == 1 else self._button_width((label,), 6))
            button.pack(side="left", padx=1)
            Tooltip(button, t(tip))
            self.info_move.append(button)

        self.info_name = ttk.Label(info, text="", style="InfoName.TLabel",
                                   justify="left")
        self.info_name.pack(anchor="w", fill="x", pady=(10, 0))
        self.info_state = ttk.Label(info, text="", style="Faint.TLabel",
                                    justify="left")
        self.info_state.pack(anchor="w", fill="x")

        # フォルダ名は読み取り専用の入力欄にする。ログ・load_order.json・
        # `after` の宣言はどれもフォルダ名で書かれるので、**選んで写せる**のが
        # 効く（ラベルだと写せない）。
        ttk.Label(info, text=t("フォルダ名"), style="Group.TLabel").pack(
            anchor="w", pady=(12, 2))
        line = ttk.Frame(info)
        line.pack(fill="x")
        self.info_dir = ttk.Entry(line, state="readonly")
        self.info_dir.pack(side="left", fill="x", expand=True)
        self.info_open = ttk.Button(line, text=t("開く"), width=5,
                                    command=self.open_mod_dir)
        self.info_open.pack(side="left", padx=(6, 0))

        # 「設定…」は1つ。`mod.json` に "tool" を宣言した MOD では、
        # 宣言の設定ダイアログではなく同梱の設定画面を開く（`_edit_settings`）。
        self.info_cfg = ttk.Button(info, text=t("設定…"), width=12,
                                   command=self._edit_settings)
        self.info_cfg.pack(anchor="w", pady=(12, 0))

        # 出していない操作の在り処。減らしただけだと「できなくなった」
        # ように見える。折返し幅は枠に追従させる（`_build_info` の外で
        # 幅が決まるので、決め打ちにすると狭いときに右端が切れる）。
        self.info_hint = ttk.Label(
            info, text=t("ほかの操作は行の右クリックかメニューから"),
            style="Faint.TLabel", justify="left")
        self.info_hint.pack(anchor="w", fill="x", pady=(8, 0))
        info.bind("<Configure>", self._fit_hint)

        meta = ttk.Frame(info)
        meta.pack(fill="x", pady=(12, 0))
        meta.columnconfigure(1, weight=1)
        self.info_meta = {}
        for row, (key, title) in enumerate((("author", i18n.mark("作者")),
                                            ("version", i18n.mark("バージョン")))):
            ttk.Label(meta, text=t(title), style="Group.TLabel", width=10).grid(
                row=row, column=0, sticky="w", pady=1)
            value = ttk.Label(meta, text="", style="Sub.TLabel")
            value.grid(row=row, column=1, sticky="w", pady=1)
            self.info_meta[key] = value

        head = ttk.Frame(info)
        head.pack(fill="x", pady=(14, 3))
        ttk.Label(head, text=t("説明"), style="Group.TLabel").pack(side="left")
        # もう片方の言語の説明は既定で畳む。説明の総量の 7 割近く（実測 9,774 / 14,273 字）が
        # 英文で、しかも和文の訳なので、常に出すと読む所を探すことになる。
        # 検索（`_matches`）の対象には両方の言語を残してあるので、どちらの語でも見つかる。
        # 日本語の画面では英文を、ほかの言語の画面では和文を足す（覚えの鍵は前と同じ `show_en`）。
        self.show_en = tk.BooleanVar(value=bool(read_config().get("show_en")))
        self.show_en.trace_add("write", self._on_show_en)
        ttk.Checkbutton(head, text=t("English"), variable=self.show_en).pack(
            side="right")

        box = ttk.Frame(info)
        box.pack(fill="both", expand=True)
        # ラベルではなく Text にする。長い説明を**枠の中で**スクロールさせたい
        # ので、中身の高さで枠が伸びない入れ物が要る。width/height を 1 にして
        # おくのは、要求サイズで枠を押し広げさせないため（実寸は pack が決める）。
        # 書体は明示する。tk.Text の既定は **TkFixedFont**（Windows では
        # ＭＳ ゴシック）で、窓の他の場所とは別の書体になる ― 一番よく読む
        # 場所だけ字面が変わって、読みにくさの元になっていた。
        # 折り返しは、日本語の画面では字の単位。語の単位だと、和文の中の英字（NPC・MOD）の前後で行が切れる。
        # ほかの言語の画面では語の単位（字の単位だと英語の語の途中で切れる）。
        wrap = "char" if modtool.label_lang() == modtool.SOURCE_LANG else "word"
        self.desc = tk.Text(box, wrap=wrap, relief="flat", bd=0,
                            width=1, height=1, padx=8, pady=6,
                            font="TkDefaultFont",
                            background=PALETTE["surface"],
                            foreground=PALETTE["text"],
                            highlightthickness=1,
                            highlightbackground=PALETTE["control_edge"],
                            highlightcolor=PALETTE["control_edge"],
                            cursor="arrow")
        self.desc.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.desc.yview)
        scroll.pack(side="left", fill="y")
        self.desc.configure(yscrollcommand=scroll.set, state="disabled")
        # 濃さと間隔で段を分ける。全部同じ見た目だと、どこまでが説明で
        # どこからが付帯情報なのかが読めない。
        # spacing2 は「折り返した行どうし」の間。和文は字が詰まるので、
        # ここを空けると幅を変えずに読む速さが上がる。
        self.desc.tag_configure("body", spacing2=3, spacing3=8)
        self.desc.tag_configure("en", foreground=PALETTE["text_sub"],
                                spacing1=4, spacing2=3, spacing3=8)
        if wrap != "char":
            # ほかの言語の画面で足す段は和文なので、字の単位で折り返す
            self.desc.tag_configure("en", wrap="char")
        self.desc.tag_configure("note", foreground=PALETTE["warn"],
                                spacing2=3, spacing3=10)
        caption = tkfont.nametofont("TkDefaultFont").copy()
        caption.configure(weight="bold", size=max(7, FONT_SIZE - 1))
        self.desc.tag_configure("label", foreground=PALETTE["text_sub"],
                                font=caption, spacing1=10, spacing3=2)
        self.desc.tag_configure("meta", foreground=PALETTE["text"],
                                spacing2=3, lmargin1=10, lmargin2=10)

    def _fit_hint(self, event: tk.Event) -> None:
        """案内の折返しを枠の幅に合わせる。

        決め打ちにすると、境目を左へ寄せて枠を狭めたときに右端が切れる。
        """
        width = max(80, event.width - 24)
        if self.info_hint.cget("wraplength") != width:
            self.info_hint.configure(wraplength=width)

    def _on_show_en(self, *_args) -> None:
        """英文の出し入れ。次に開いたときも同じ状態で出す。"""
        update_config(show_en=bool(self.show_en.get()))
        self._show_detail()

    # -- 左右の配分 ----------------------------------------------------------
    def _info_width(self) -> int:
        """右の枠の幅。次に開くときに戻す（`_restore_sash`）。"""
        try:
            return max(0, self.panes.winfo_width() - self.panes.sashpos(0))
        except tk.TclError:
            return self.INFO_WIDTH

    def _restore_sash(self) -> None:
        """境目を前回の位置に戻す。窓の幅が決まってからでないと効かない。"""
        total = self.panes.winfo_width()
        if total <= 1:
            self.after(50, self._restore_sash)
            return
        want = read_config().get("info_width")
        width = want if isinstance(want, int) and want > 0 else self.INFO_WIDTH
        # 窓が狭いときは、両側に最低限を残せる範囲に丸める。覚えた幅をそのまま
        # 入れると、次に小さい画面で開いたときに一覧が潰れる。
        width = max(self.INFO_MIN, min(width, max(0, total - self.LIST_MIN)))
        try:
            self.panes.sashpos(0, max(0, total - width))
        except tk.TclError:
            pass

    # -- 絞り込み ------------------------------------------------------------
    def _hidden(self, mod: dict) -> bool:
        """デバッグモードが切のあいだ伏せる mod か。

        絞り込み（`_matches`）とは別物として扱う。
        絞り込みは今かけている条件で、解除すれば戻る。
        こちらは**存在しないものとして扱う**もので、件数の分母にも入れない。

        伏せる理由は3つあり、扱いは同じ（`discover()` の `hide`）:

          debug       計測用。開発者以外には意味が無い
          superseded  ゲーム本体か別の MOD が同じ修正を取り込んだので降ろした
          wip         開発中（9xx）。まだ配る形が決まっていない

        `local/` の mod はここに**入らない**（TECH.md §2.6.2）。
        配る予定が無いだけで作りかけではなく、普段の遊びで動かすために置いてある。
        番号が 9xx のままのものが在るので、`wip` の側で先に除いてある（`read_mods`）。

        どれもデバッグモードを入れれば出てくる。
        **表示だけは分ける**ので、
        ここで一緒にするのは「出すか出さないか」の判定だけに留める。
        """
        return (mod["debug"] or bool(mod.get("superseded")) or mod["wip"]) \
            and not self.debug_mode

    def _known_mods(self) -> list[dict]:
        """画面から見て「入っている」mod。件数の分母はこちら。"""
        return [m for m in self.mods if not self._hidden(m)]

    def _off_known(self) -> set[str]:
        """切られている mod のうち、一覧に出ているものだけ。

        伏せている mod の有効/無効は**画面に見えないので触らない**。
        まとめて有効にする操作がここを通ることで、見えないものまで巻き込まずに済む。
        """
        return self.disabled & {m["dir"] for m in self._known_mods()}

    def _matches(self, mod: dict) -> bool:
        """この mod を一覧に出すか。"""
        if self._hidden(mod):
            return False
        text = self.query.get().strip().lower()
        if text:
            # 説明も対象にする。
            # 「BGM」で探して、名前に入っていない mod まで見つかる方が、
            # 探している側の意図に近い。
            hay = " ".join((mod["dir"], mod["name_ja"], mod["name_en"],
                            mod["author"], mod["desc_ja"], mod["desc_en"])).lower()
            if text not in hay:
                return False
        mode = self._filter_key()
        if mode == "有効のみ":
            return mod["dir"] not in self.disabled
        if mode == "無効のみ":
            return mod["dir"] in self.disabled
        if mode == "前回失敗":
            result = (self.status.get("mods") or {}).get(mod["dir"], "")
            return bool(result) and result != "ok"
        if mode == "設定あり":
            return bool(mod["settings"] or mod.get("tool"))
        return True

    def _filter_key(self) -> str:
        """表示条件の欄の字を、日本語の原文（`FILTERS` の値）に戻す。欄には `t()` に通した字が入っている。"""
        shown = self.filter_mode.get()
        return next((mode for mode in self.FILTERS if shown in (mode, t(mode))), self.FILTERS[0])

    def _visible_mods(self) -> list[dict]:
        """今その順で一覧に並んでいるものだけ。"""
        return [m for m in self.mods if self._matches(m)]

    def _filtering(self) -> bool:
        return bool(self.query.get().strip()) or self._filter_key() != self.FILTERS[0]

    def _on_filter_change(self, *_args) -> None:
        keep = self.tree.selection()
        self._refresh(keep=keep[0] if keep else None)

    def focus_search(self) -> None:
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")

    def clear_filter(self) -> None:
        """検索語と表示条件を戻す。どちらも既定なら何もしない。"""
        if not self._filtering():
            return
        self.filter_mode.set(t(self.FILTERS[0]))
        self.query.set("")          # 2つ目の書き換えで `_on_filter_change` が走る

    def _tip_for(self, event: tk.Event) -> str:
        """指した場所に応じた説明。列の意味は見出しだけでは足りない。"""
        region = self.tree.identify_region(event.x, event.y)
        if region not in ("tree", "cell", "heading"):
            return ""
        # チェックの列は #0。
        # cell ではなく "tree" として来るが、見出しの上では "heading" になるので、
        # 列番号でも見る。
        if region == "tree" or self.tree.identify_column(event.x) == "#0":
            return t(self.COLUMN_HELP["on"])
        return t(self.COLUMN_HELP.get(self._column_key(event.x), ""))

    # -- メニュー ------------------------------------------------------------
    # 一覧の脇から外した操作の行き先。
    # ここに置くのは「たまにしか押さないが無いと困る」もの ― 出しっぱなしにすると、
    # よく使うものが埋もれる。
    # ショートカットも同じ場所で決める（メニューに出る表記と実際の割り当てが離れていると、
    # 片方だけ直したときに嘘になる）。
    MENU_KEYS = (
        ("<Control-o>", "add_mod"),
        ("<Control-s>", "save"),
        ("<Control-f>", "focus_search"),
        ("<F5>", "reload_from_disk"),
        ("<F9>", "launch"),
    )

    def _build_menu(self) -> None:
        master = self.winfo_toplevel()
        bar = tk.Menu(master, tearoff=0)

        m_file = tk.Menu(bar, tearoff=0)
        m_file.add_command(label=t("MOD を追加…"), accelerator="Ctrl+O",
                           command=self.add_mod)
        m_file.add_separator()
        m_file.add_command(label=t("保存"), accelerator="Ctrl+S", command=self.save)
        m_file.add_command(label=t("読み直す"), accelerator="F5",
                           command=self.reload_from_disk)
        m_file.add_separator()
        m_file.add_command(label=t("ゲームの場所を設定…"), command=self.choose_game)
        m_file.add_separator()
        m_file.add_command(label=t("終了"), command=self._on_close)
        bar.add_cascade(label=t("ファイル"), menu=m_file)

        # 開いた瞬間に押せる項目を揃える（postcommand）。
        # 選択が変わるたびに更新すると、
        # 見ていないメニューのために毎回書き換えることになる。
        self.mod_menu = tk.Menu(bar, tearoff=0, postcommand=self._sync_mod_menu)
        self.mod_menu.add_command(label=t("有効 / 無効"), accelerator="Space",
                                  command=self._toggle)
        self.mod_menu.add_command(label=t("すべて有効にする"), command=self._enable_all)
        self.mod_menu.add_command(label=t("設定…"), accelerator="Enter",
                                  command=self._edit_settings)
        self.mod_menu.add_separator()
        self.mod_menu.add_command(label=t("先頭へ"), command=lambda: self._move_to(0))
        self.mod_menu.add_command(label=t("上へ"), command=lambda: self._move(-1))
        self.mod_menu.add_command(label=t("下へ"), command=lambda: self._move(1))
        self.mod_menu.add_command(label=t("末尾へ"), command=lambda: self._move_to(-1))
        self.mod_menu.add_separator()
        self.mod_menu.add_command(label=t("MOD のフォルダを開く"),
                                  command=self.open_mod_dir)
        self.mod_menu.add_command(label=t("mods フォルダを開く"),
                                  command=self.open_mods_dir)
        bar.add_cascade(label="MOD", menu=self.mod_menu)

        m_run = tk.Menu(bar, tearoff=0)
        m_run.add_command(label=t("MOD を注入してゲームを起動"), accelerator="F9",
                          command=self.launch)
        m_run.add_command(label=t("MOD を外す"), command=self.unload)
        m_run.add_separator()
        # 失敗したときの案内文が out/bootstrap.log を指すのに、
        # そこへ行く手段がどこにも無かった。
        m_run.add_command(label=t("ログのフォルダを開く"),
                          command=self.open_out_dir)
        # 「out/ を消してください」と案内できるのは、
        # 消えては困るものが別に置いてあると示せるときだけ。
        # 開く手段もここに並べておく。
        m_run.add_command(label=t("MOD の記録のフォルダを開く"),
                          command=self.open_state_dir)
        m_run.add_separator()
        # 絞り込み（`FILTERS`）ではなくメニューに置く。
        # あちらは「表示だけ」の条件で揃えてあり、
        # 注入する中身まで変わる項目を混ぜると意味が濁る。
        m_run.add_checkbutton(label=t("デバッグモード"),
                              variable=self.debug_var,
                              command=self._toggle_debug_mode)
        # 切ると注入をまたいでログが積み上がる。
        # 複数回のプレイを追う検証で要る。
        m_run.add_checkbutton(label=t("注入のたびにログを新しくする"),
                              variable=self.log_rotate_var,
                              command=self._toggle_log_rotate)
        bar.add_cascade(label=t("実行"), menu=m_run)

        # 更新の直後に出る窓（`_check_notes`）を閉じた後で、もう一度読むための口。
        m_help = tk.Menu(bar, tearoff=0)
        m_help.add_command(label=t("このバージョンの更新内容…"), command=self.show_notes)
        m_help.add_command(label=t("GitHub を開く"), command=self.open_github)
        bar.add_cascade(label=t("ヘルプ"), menu=m_help)

        # 選ぶとウィンドウを開き直す（組んだ画面の字を後から全部差し替える口が無いため）。
        self.language_var = tk.StringVar(value=chosen_language(read_config()))
        m_lang = tk.Menu(bar, tearoff=0)
        for code, label in LANGUAGE_CHOICES:
            # 言語の名前はその言語の字のまま出す（`English` は説明欄のチェックの原文で、訳すと `Japanese` になる）
            m_lang.add_radiobutton(label=t(label) if code == LANGUAGE_GAME else label, value=code,
                                   variable=self.language_var,
                                   command=self._switch_language)
        bar.add_cascade(label=LANGUAGE_MENU, menu=m_lang)

        master.configure(menu=bar)

        for sequence, name in self.MENU_KEYS:
            master.bind(sequence, lambda _e, n=name: (getattr(self, n)(), "break")[1])

        # 一覧を選んだ状態で並べ替えるための割り当て。
        # Treeview 自身は Up/Down を「選択の移動」に使うので、
        # Ctrl を足して住み分ける。
        for sequence, command in (
                ("<Control-Up>", lambda: self._move(-1)),
                ("<Control-Down>", lambda: self._move(1)),
                ("<Control-Home>", lambda: self._move_to(0)),
                ("<Control-End>", lambda: self._move_to(-1))):
            master.bind(sequence, lambda _e, c=command: (c(), "break")[1])

    def _build_row_menu(self) -> None:
        """行の上での右クリック。その mod に対してできることだけを出す。

        一覧が出来てから呼ぶ（menu の親に tree を渡すので、
        `_build_menu` と一緒には作れない）。
        """
        self.row_menu = tk.Menu(self.tree, tearoff=0)
        self.row_menu.add_command(label=t("有効 / 無効"), command=self._toggle)
        self.row_menu.add_command(label=t("設定…"), command=self._edit_settings)
        self.row_menu.add_separator()
        self.row_menu.add_command(label=t("先頭へ"), command=lambda: self._move_to(0))
        self.row_menu.add_command(label=t("末尾へ"), command=lambda: self._move_to(-1))
        self.row_menu.add_separator()
        self.row_menu.add_command(label=t("フォルダを開く"), command=self.open_mod_dir)
        # 記録は MOD のフォルダではなく `state/` に在り、名前もフォルダ名と違う
        # （`320_guild_adventurer_recruit` → `adventurer_recruit`）。探さずに行けるように。
        self.row_menu.add_command(label=t("記録を開く"), command=self.open_mod_state)

    def _sync_mod_menu(self) -> None:
        """メニューバーの「MOD」を開く直前に、押せる項目だけを押せる状態にする。"""
        mod = self._selected()
        picked = "normal" if mod else "disabled"
        for label in (i18n.mark("有効 / 無効"), i18n.mark("先頭へ"), i18n.mark("上へ"), i18n.mark("下へ"),
                      i18n.mark("末尾へ"), i18n.mark("MOD のフォルダを開く")):
            # 項目は字で引くので、作るときと同じく訳した字で指す
            self.mod_menu.entryconfigure(t(label), state=picked)
        self.mod_menu.entryconfigure(
            t("設定…"),
            state="normal" if (mod and (mod["settings"] or mod.get("tool"))) else "disabled")
        self.mod_menu.entryconfigure(
            t("すべて有効にする"), state="normal" if self._off_known() else "disabled")

    def _on_context(self, event: tk.Event) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            return
        # 右クリックでは選択が動かないので、
        # 押した行を選んでから出す（見えている選択と、
        # メニューが効く相手を一致させる）。
        self.tree.selection_set(row)
        self.tree.focus(row)
        mod = self._selected()
        self.row_menu.entryconfigure(
            t("設定…"),
            state="normal" if (mod and (mod["settings"] or mod.get("tool"))) else "disabled")
        self.row_menu.entryconfigure(
            t("記録を開く"),
            state="normal" if (mod and state_targets(mod)) else "disabled")
        try:
            self.row_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.row_menu.grab_release()

    def _update_actions(self) -> None:
        """未保存かどうかを「保存」の押せる/押せないに反映する。

        押せない＝書き戻すものが無い。
        状態表示の行にも「（未保存）」は出るが、そちらは操作のたびに書き換わるので、
        常に見える印をボタン側にも置く。
        """
        self.save_btn.state(["!disabled"] if self.dirty else ["disabled"])

    # -- 一覧 --------------------------------------------------------------
    def reload(self, keep_edits: bool = False) -> None:
        """ディスクから読み直して一覧を作り直す。

        `keep_edits` は注入の後の追従（`_finish` / `_reload_while_deferred`）が使う。
        未保存の並び替えや有効/無効があるときは、一覧をディスクから作り直さず、
        結果（status.json）と設定だけを読み直す。
        追従は 10 秒ごとに 2 分ほど続くので、作り直すとその間の編集が黙って消える。
        人が押す再読み込みと MOD の追加は、先に `_settle_unsaved` で聞いてからここを呼ぶ。
        """
        if not (keep_edits and self.dirty):
            found = read_mods()
            self.mods = found["mods"]
            self.disabled = found["disabled"]
            self.problems = found["problems"]
            # 一覧を作り直すたびに読み直す。
            # GUI を開いたまま `settings/loader.json` を手で書き換えた場合にも、
            # F5 で追いつけるようにしておく。
            self.debug_mode = found["debug_mode"]
            self.debug_var.set(self.debug_mode)
            self.dirty = False
        # 世代管理は logrotate に聞く。
        # **GUI で覚えない**のが要点で、環境変数や logrotate.py の既定値でも変わるため、
        # こちらで持つと実際と食い違う。
        self.log_rotate_var.set(logrotate.enabled())
        self.settings = C.load_store(RUNTIME_DIR)
        self.status = read_status()
        selected = self.tree.selection()
        self._refresh(keep=selected[0] if selected else None)
        self._update_actions()

        known, off = len(self._known_mods()), len(self._off_known())
        msg = t("{count} 個の MOD（有効 {on} / 無効 {off}）", count=known, on=known - off, off=off)
        results = self.status.get("mods") or {}
        if results:
            bad = sorted(k for k, v in results.items() if v != "ok")
            ok = len(results) - len(bad)
            msg += t(" ｜ 前回の注入: {ok}/{total} 適用", ok=ok, total=len(results))
            if bad:
                msg += t("（失敗 {count}）", count=len(bad))
        # 「待たない」と決めた保留（ローダの `settle_deferred`）。
        # 件数だけ出す。
        # 黙って消すと、クラウド実行のときに `102_` などが何も当てていない理由が一覧から読めなくなる ― 失敗ではないので
        # ⚠ には出さない。
        skipped = (self.status.get("patches") or {}).get("skipped") or []
        # フックの数は作る側が見るものなので、デバッグモードのときだけ出す（下の on_demand も同じ）。
        if skipped and self.debug_mode:
            msg += t(" ｜ この実行では通らない経路のフック {count} 件", count=len(skipped))
        # 画面を開くまで来ないモジュール宛て（ローダの `ON_DEMAND_MODULES`）。
        # 待ちの途中ではないので「段階適用の途中」にも ⚠ にも出さず、件数だけ出す。
        on_demand = (self.status.get("patches") or {}).get("on_demand") or []
        if on_demand and self.debug_mode:
            msg += t(" ｜ 画面を開いたときに当たるフック {count} 件", count=len(on_demand))
        if self.dirty:
            msg += t(" ｜ 順序と有効/無効の変更は未保存")
        self._set_status(msg)
        self._show_warnings()

    def reload_from_disk(self) -> None:
        """F5 とメニューの「読み直す」。未保存の編集があれば先に聞く。"""
        if self._settle_unsaved(i18n.mark("読み直します")):
            self.reload()

    def _settle_unsaved(self, doing: str) -> bool:
        """未保存の並び替えや有効/無効があれば、保存するか捨てるかを聞く。

        続けてよければ True。
        「キャンセル」と、保存に失敗したときは False で、呼ぶ側は何もしない。
        一覧を作り直す操作（再読み込み・MOD の追加）と、窓を閉じる操作の前に呼ぶ。
        """
        if not self.dirty:
            return True
        # `doing` は日本語の原文（印つきの定数）。文全体を1つの原文にして、動詞だけ訳して埋める
        answer = messagebox.askyesnocancel(
            t("未保存の変更"),
            t("未保存の変更があります。保存してから{doing}か？", doing=t(doing)))
        if answer is None:
            return False
        if answer:
            self.save()
            return not self.dirty
        return True

    def _show_warnings(self) -> None:
        lines = list(self.problems)
        patches = self.status.get("patches") or {}
        unresolved = patches.get("unresolved") or []
        deferred = patches.get("deferred") or []
        if unresolved:
            # ゲームの起動直後に注入すると、まだ import されていないモジュールが多く、
            # 対象が「無い」ように見える。
            # ローダはそれを覚えていて、import された時点で掛け直す（段階適用）。
            # **その途中で status.json を読むと、
            # 後で解決する分まで unresolved に並ぶ**
            # ― 実際に「81 件」と出た直後の再適用で 0 件になった例がある。
            # ここでゲームの更新を疑わせると、正常な起動を毎回誤診することになる。
            # まだ待っている対象があるうちは「途中」と言い、
            # 本当に消えた可能性の話は待ちが無くなってからにする。
            if deferred:
                lines.append(t("注入の途中です。数十秒で揃います") + (
                    t("（未 import のモジュール待ち {deferred} 件、対象が見つからないフック {unresolved} 件）",
                      deferred=len(deferred), unresolved=len(unresolved)) if self.debug_mode else ""))
            else:
                lines.append(t("前回の注入で効かなかった箇所 {count} 件"
                               "（ゲームが更新された可能性があります）", count=len(unresolved)))
        # 名前は残っているのに効かなくなったもの（ローダの drift.py。詳しくは modloader.log の drift: の行）。
        # 確かめて直すのは作る側なので、デバッグモードのときだけ出す（普段の遊びでは不安を煽るだけ）
        drift = (self.status.get("drift") or {}) if self.debug_mode else {}
        update = drift.get("update")
        # 更新されたことと引数の変化は、recon が見つけてから期限（`drift.REPORT_DAYS`）までの表示。期限の日時も出す。
        # `until` の無い status.json（期限を書く前のローダ）は、見つけた日時からローダと同じ式で出す
        fallback = D.report_until(update) if update else None
        update_shown, update_until = warning_until((update or {}).get("until") or fallback)
        if update and update_shown:
            # 引数の変化が0件でも出す（中身だけの更新でも、前と同じに動くかを確かめる合図）
            lines.append(t("ゲームが更新されました（{since} から。{detected} に検出{until}）。"
                           "MOD が前と同じに動くか確かめてください",
                           since=update.get("since") or t("前の版"),
                           detected=str(update.get("detected_at") or "?")[:10],
                           until=t("。{text}", text=update_until) if update_until else ""))
        lost = drift.get("lost") or []
        if lost:
            healed = sum(1 for item in lost if item.get("healed"))
            lines.append(t("遊んでいる途中でゲームが関数を差し替え、MOD の処理が外れた箇所 {count} 件"
                           "（うち付け直した {healed} 件）", count=len(lost), healed=healed))
        signatures = [item for item in drift.get("signatures") or []
                      if warning_until(item.get("until") or fallback)[0]]
        if signatures:
            # 1回の注入で出る変化は同じ recon の比べから来るので、期限は揃っている。早い方を出す
            untils = sorted(text for text in (warning_until(item.get("until") or fallback)[1]
                                              for item in signatures) if text)
            lines.append(t("MOD が手を入れている箇所のうち、前の版から引数が変わった・無くなったもの {count} 件"
                           "（MOD が想定どおりに動かないおそれがあります{until}）",
                           count=len(signatures), until=t("。{text}", text=untils[0]) if untils else ""))
        rewrites = drift.get("rewrites") or []
        if rewrites:
            lines.append(t("前の版では効いていたプロンプトの書き換えが、今の版で効いていない MOD {count} 件"
                           "（ゲームのプロンプトが変わった可能性があります）",
                           count=len({item.get("label") for item in rewrites})))
        self.warn.configure(text="\n".join("⚠ " + line for line in lines))

    def _refresh(self, keep: str | None = None) -> None:
        self.tree.delete(*self.tree.get_children())
        results = self.status.get("mods") or {}
        n = 0
        shown = 0
        for mod in self.mods:
            name = mod["dir"]
            on = name not in self.disabled
            # 適用順の番号は**有効なものだけ**に振る。
            # 無効な行に番号があると、
            # 「何番目に読まれるか」が実際とずれて読めてしまう。
            # 伏せている mod も読み込まれないので、同じ理由で番号を食わせない。
            if on and not self._hidden(mod):
                n += 1
            # 番号を数えてから絞る。
            # 絞り込み中に振り直すと、見えている行の番号が実際の適用順とずれる ― 番号が飛ぶ方が、
            # 嘘の番号より読める。
            if not self._matches(mod):
                continue
            shown += 1
            result = results.get(name, "")
            tags = []
            if not on:
                tags.append("off")
            elif result and result != "ok":
                tags.append("bad")
            elif mod.get("superseded"):
                tags.append("superseded")
            # 背景は文字色と独立に付ける。
            # デバッグモードが切なら `_matches` が既に落としているので、
            # ここで改めてモードを見る必要は無い。
            # 1行に付く背景は1つ。
            # 2つ付けても片方しか出ず、どちらが勝つかは Tk の tag の並び次第で
            # 読んで分かる形にならないので、ここで順に振り分ける。
            # 並びは「その行が並んでいる理由」の強い順 ―
            # 取込済は降ろした事実が最優先、次に開発中、計測が最後。
            if mod.get("local"):
                tags.append("local")
            elif mod.get("superseded"):
                tags.append("taken")
            elif mod["wip"]:
                tags.append("wip")
            elif mod["debug"]:
                tags.append("dev")
            # 設定を持つ mod だけ印を出す。
            # 持たない mod で「設定…」を押しても何も無いことが、
            # 一覧の時点で分かるように。
            changed = bool(self.settings.get(name))
            cfg = ("●" if changed else "○") if (mod["settings"] or mod.get("tool")) else ""
            # 色だけでは「なぜ並んでいるのか」が伝わらないので、
            # 名前の後ろに取り込まれた版を出す。
            # 行そのものに書くのは、
            # 選ばないと分からない状態にしないため（一覧を眺めるだけで仕分けられる）。
            # **`mod` の名前は書き換えない** ― 絞り込みの対象は元の名前のまま。
            # 名前の列（列の鍵は前のまま `name_ja`）には画面の言語の名前を出す。
            label = mod_title(mod)
            if mod.get("superseded"):
                label += t("　〔{version} で本体が取込〕", version=mod["superseded"])
            self.tree.insert("", "end", iid=name, tags=tuple(tags),
                             image=self.check_on if on else self.check_off,
                             values=(n if on else "-", t(mod["kind"]) or "-",
                                     label, cfg,
                                     t(RESULT_TEXT[result]) if result in RESULT_TEXT else (result or "-"),
                                     mod["dir"],
                                     mod["version"] or "-", mod["author"] or "-"))
        self.shown_count = shown
        if self._filtering():
            self.count_label.configure(
                text=t("{shown} / {total} 件", shown=shown, total=len(self._known_mods())))
        else:
            self.count_label.configure(text="")
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)
            self.tree.see(keep)
        self._show_detail()

    @staticmethod
    def _set_entry(entry: ttk.Entry, text: str) -> None:
        """読み取り専用の欄に文字を入れる。書ける状態に戻してから入れ直す。"""
        entry.configure(state="normal")
        entry.delete(0, "end")
        entry.insert(0, text)
        entry.configure(state="readonly")

    def _set_desc(self, blocks) -> None:
        """説明の枠を書き替える。`blocks` は (見た目の種類, 文) の並び。"""
        self.desc.configure(state="normal")
        self.desc.delete("1.0", "end")
        for tag, text in blocks:
            self.desc.insert("end", text + "\n", tag)
        self.desc.configure(state="disabled")
        self.desc.yview_moveto(0.0)      # 選び直したら頭から読む

    def _show_detail(self) -> None:
        mod = self._selected()
        if not mod:
            self.info_name.configure(text=t("MOD を選んでください"))
            self.info_state.configure(text="")
            self.info_toggle.configure(text=t(self.TOGGLE_IDLE))
            self._set_entry(self.info_dir, "")
            for value in self.info_meta.values():
                value.configure(text="")
            for widget in ([self.info_toggle, self.info_open, self.info_cfg]
                           + self.info_move):
                widget.state(["disabled"])
            self._set_desc([])
            return

        for widget in [self.info_toggle, self.info_open] + self.info_move:
            widget.state(["!disabled"])
        # 設定を持たない mod で押せてしまうと、「設定がありません」を読むために
        # 押すことになる。持っているかどうかは一覧の「設定」列と同じ判断。
        # 同梱の設定画面（"tool"）を持つ mod も「設定がある」側。
        self.info_cfg.state(["!disabled"] if (mod["settings"] or mod.get("tool"))
                            else ["disabled"])

        off = mod["dir"] in self.disabled
        state = t("無効") if off else t("有効")
        self.info_name.configure(text=mod_title(mod))
        # 押したらどうなるかを字にする（「有効 / 無効」では、押すとどちらになるかが読めない）。
        self.info_toggle.configure(text=t("有効にする") if off else t("無効にする"))
        # 入口のファイル・API の版・当てた対象は作る側が見るものなので、デバッグモードのときだけ出す。
        self.info_state.configure(text=t("{kind} ／ {state}", kind=t(mod["kind"]) or "-", state=state) + (
            t(" ／ entry: {entry}", entry=mod["entry"]) if self.debug_mode else ""))
        self._set_entry(self.info_dir, mod["dir"])
        self.info_meta["author"].configure(text=mod["author"] or "-")
        self.info_meta["version"].configure(
            text=t("{version}　（API {api}）", version=mod["version"] or "-", api=mod["api"])
            if self.debug_mode else str(mod["version"] or "-"))

        blocks = []
        # 伏せられている理由は行の色だけでは伝わらないので、選んだら言葉で出す。
        # 「戻すかどうか」を判断する材料なので、取り込まれた版まで書く。
        if mod.get("superseded"):
            blocks.append(("note",
                           t("ゲーム本体が {version} で同じ修正を取り込みました。"
                             "デバッグモードのときだけ読み込まれます。", version=mod["superseded"])))
        elif mod["debug"]:
            blocks.append(("note", t("開発者向けの計測 MOD です。デバッグモードのときだけ読み込まれます。")))
        elif mod["wip"]:
            blocks.append(("note", t("開発中の MOD です。デバッグモードのときだけ読み込まれます。")))

        # 一文一行で出す（mod.json の説明は1段落に続けて書いてある）。
        # 本文は画面の言語の説明。チェックを入れると、もう片方の言語の説明を下に足す
        # （日本語の画面なら英文、ほかの画面なら和文）。
        japanese = modtool.label_lang() == modtool.SOURCE_LANG
        body = mod["desc_ja"] if japanese else (mod.get("desc") or mod["desc_ja"])
        other = mod["desc_en"] if japanese else mod["desc_ja"]
        blocks.append(("body", modtool.by_sentence(body) or t("（説明なし）")))
        if self.show_en.get() and other and other != body:
            blocks.append(("en", other if japanese else modtool.by_sentence(other)))

        # 適用順の制約は一覧の並びからは読めないので、選んだときに出す。
        for key, word in (("after", i18n.mark("これより後に適用")),
                          ("before", i18n.mark("これより先に適用"))):
            if mod[key]:
                blocks.append(("label", t(word)))
                blocks.append(("meta", t(LIST_SEP).join(mod[key])))
        chosen = self.settings.get(mod["dir"]) or {}
        if chosen:
            blocks.append(("label", t("変更済みの設定")))
            # 設定画面と同じ項目名と値の書き方で、設定画面と同じ順に出す
            # （キーと Python の値では読めない）。宣言から消えた項目だけ、キーのまま後ろに出す。
            decls = mod["settings"]
            order = list(decls)
            blocks.append(("meta", "\n".join(
                "{}: {}".format(C.full_label(decls[k], modtool.label_lang()), modtool.shown(v, decls[k]))
                if k in decls else "{}: {}".format(k, v)
                for k, v in sorted(chosen.items(),
                                   key=lambda kv: (order.index(kv[0]) if kv[0] in decls
                                                   else len(order), kv[0])))))
        # 前回の注入で当てた対象。どこを触る mod なのかは、これが一番確か。
        patches = self.status.get("patches") or {}
        targets = list((patches.get("by_mod") or {}).get(mod["dir"]) or [])
        # 関所に前後の処理を預けた対象は台帳に載らないので、関所の名前を添えて後ろに足す。
        # 持ち主の名前は `<フォルダ名>` か `<フォルダ名>:<用途>`（TECH.md §3.7.2）
        for target, gates in sorted((patches.get("gates") or {}).items()):
            for name, owners in sorted(gates.items()):
                if any(str(owner).split(":", 1)[0] == mod["dir"] for owner in owners):
                    targets.append("{} ({})".format(target, name))
        if targets and self.debug_mode:
            blocks.append(("label", t("前回適用した対象")))
            shown = t(LIST_SEP).join(targets[:4])
            if len(targets) > 4:
                shown += t(" ほか {count} 件", count=len(targets) - 4)
            blocks.append(("meta", shown))
        self._set_desc(blocks)

    def _selected(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return next((m for m in self.mods if m["dir"] == sel[0]), None)

    # -- 並べ替え ----------------------------------------------------------
    def _move(self, delta: int) -> None:
        """選んでいるものを1つ上 / 下へ。

        隣は**一覧に見えている隣**で数える。
        絞り込み中に全体の並びで1つ動かすと、隠れているものと入れ替わって、
        画面の上では何も起きていないように見える。
        絞り込んでいなければ見えている並び＝全体の並びなので、結果は変わらない。
        """
        mod = self._selected()
        if not mod:
            return
        shown = self._visible_mods()
        if mod not in shown:
            return
        k = shown.index(mod) + delta
        if not 0 <= k < len(shown):
            return
        other = shown[k]
        i, j = self.mods.index(mod), self.mods.index(other)
        self.mods[i], self.mods[j] = self.mods[j], self.mods[i]
        self._mark_dirty(mod["dir"])

    def _move_to(self, pos: int) -> None:
        mod = self._selected()
        if not mod:
            return
        self.mods.remove(mod)
        self.mods.insert(len(self.mods) if pos < 0 else pos, mod)
        self._mark_dirty(mod["dir"])

    def _mark_dirty(self, keep: str, what: str = "") -> None:
        """未保存の印を付けて一覧を描き直し、`what`（画面の言語の文。空なら「順序を変更しました」）を出す。"""
        self.dirty = True
        self._refresh(keep=keep)
        self._update_actions()
        self._set_status(what or t("順序を変更しました"))

    # -- ドラッグでの並べ替え ------------------------------------------------
    # 行を掴んで動かす。
    # Treeview には並べ替えの仕組みが無いので、
    # 「今どの行の上にいるか」を毎回引いて、その位置へ差し込み直す。
    def _on_press(self, event: tk.Event) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            self.drag = None
            return
        region = self.tree.identify_region(event.x, event.y)
        # チェックの列（#0）は Treeview の呼び方では "tree"。
        # 押したら切り替え。
        if region == "tree":
            self.drag = None
            self.tree.selection_set(row)
            self._toggle()
            return
        if region != "cell":
            self.drag = None
            return
        # 「設定」の列は設定を開く。
        # 列は番号ではなく名前で引く ― 番号を直に書くと、
        # 列を1つ増やしただけで別の列を押したことになる。
        if self._column_key(event.x) == "cfg":
            self.drag = None
            self.tree.selection_set(row)
            self._edit_settings()
            return
        self.drag = row

    def _column_key(self, x: int) -> str:
        """横位置から列のキーを引く。当たらなければ空。"""
        column = self.tree.identify_column(x)
        try:
            index = int(column.lstrip("#"))
        except ValueError:
            return ""
        if not 1 <= index <= len(self.COLUMNS):
            return ""          # #0（チェックの列）は "tree" 側で拾っている
        return self.COLUMNS[index - 1][0]

    def _on_drag(self, event: tk.Event) -> None:
        if not self.drag:
            return
        target = self.tree.identify_row(event.y)
        if not target or target == self.drag:
            return
        mod = next((m for m in self.mods if m["dir"] == self.drag), None)
        if mod is None:
            self.drag = None
            return
        dest = next(i for i, m in enumerate(self.mods) if m["dir"] == target)
        self.mods.remove(mod)
        self.mods.insert(dest, mod)
        self._mark_dirty(mod["dir"])

    def _on_release(self, _event: tk.Event) -> None:
        self.drag = None

    def _on_double(self, event: tk.Event) -> str | None:
        # 見出しのダブルクリックは列幅の自動調整に取られるので、行だけ拾う。
        if not self.tree.identify_row(event.y):
            return None
        # チェックの列は押した時点で切り替わっている。
        # ここで重ねると2度目の押下と合わせて3回切り替わり、
        # どちらに倒れたのか分からなくなる。
        if self.tree.identify_region(event.x, event.y) == "tree":
            return "break"
        self._toggle()
        return "break"

    # -- 有効 / 無効 --------------------------------------------------------
    def _toggle(self) -> None:
        mod = self._selected()
        if not mod:
            return
        name = mod["dir"]
        if name in self.disabled:
            self.disabled.discard(name)
            what = t("{name} を有効にしました", name=mod_title(mod))
        else:
            self.disabled.add(name)
            what = t("{name} を無効にしました", name=mod_title(mod))
        self._mark_dirty(name, what)

    def _enable_all(self) -> None:
        off = self._off_known()
        if not off:
            return
        keep = self.tree.selection()
        self.disabled -= off
        self._mark_dirty(keep[0] if keep else "", t("すべて有効にしました"))

    def _toggle_debug_mode(self) -> None:
        """デバッグモードの入切。`settings/loader.json` に書いて一覧を作り直す。

        書き先が `load_order.json` ではないのは、
        これが**構成ではなく手元の切り替え**だから。
        伏せている MOD は順序ファイルに載ったまま動かないだけで、
        入れ直せば宣言された位置に戻る。

        切り替えても、**動いているゲームには届かない**。
        効くのは次の注入からで、`discover()` を通るのがそこだけなため。
        """
        want = bool(self.debug_var.get())
        # 一覧を作り直すと未保存の並びが消える。
        # 再読み込みと同じ聞き方（キャンセルあり）で先に促し、
        # キャンセルと保存の失敗では切り替えない（捨ててよいと言われていない編集を消さない）。
        if not self._settle_unsaved(i18n.mark("切り替えます")):
            self.debug_var.set(self.debug_mode)
            return
        try:
            flags = C.load_flags_for_write(RUNTIME_DIR)
            flags["debug"] = want
            C.save_flags(RUNTIME_DIR, flags)
        except Exception as exc:
            # 書けなかったのにチェックだけ入った状態にしない。
            self.debug_var.set(self.debug_mode)
            messagebox.showerror(t("設定を保存できませんでした"),
                                 f"{type(exc).__name__}: {exc}")
            return

        self.reload()           # 状態表示は件数で上書きされるので、案内はこの後
        if self.debug_mode:
            self._set_status(t("デバッグモードを入れました。次の注入から効きます"))
        else:
            self._set_status(t("デバッグモードを切りました。次の注入から効きます"))

    def _toggle_log_rotate(self) -> None:
        """out/*.log と *.jsonl を注入のたびに新しくするかを切り替える。

        書き先はデバッグモードと同じ `settings/loader.json`。
        読むのは `tools/logrotate.py` で、優先順位はコマンドライン → 環境変数 → このファイル →
        logrotate.py の既定値。

        切ると注入をまたいでログが積み上がる。
        **複数回のプレイを突き合わせる検証**（前の版で出ていた印が出なくなったか、
        など）では、入れ替えられると比較の土台ごと消えるので、
        そのあいだは切っておく。

        `launch()` と違って未保存の並びには触らない。
        ログの設定は MOD の構成とは無関係で、
        ここで保存を促すと関係の無い操作を巻き込む。
        """
        want = bool(self.log_rotate_var.get())
        try:
            flags = C.load_flags_for_write(RUNTIME_DIR)
            flags[logrotate.SETTINGS_FLAG_KEY] = want
            C.save_flags(RUNTIME_DIR, flags)
        except Exception as exc:
            # 書けなかったのにチェックだけ動いた状態にしない。
            self.log_rotate_var.set(logrotate.enabled())
            messagebox.showerror(t("設定を保存できませんでした"),
                                 f"{type(exc).__name__}: {exc}")
            return

        # 環境変数の方が強いので、書けても効かないことがある。
        # 黙って食い違うと「切ったのに入れ替わる」と見えるため、その場で断っておく。
        actual = logrotate.enabled()
        self.log_rotate_var.set(actual)
        if actual != want:
            self._set_status(
                t("{file} に保存しましたが、環境変数 {env} が優先されるため今は{value}のままです",
                  file=C.FLAGS_NAME, env=logrotate.ENV_VAR, value="ON" if actual else "OFF"))
        elif actual:
            self._set_status(t("注入のたびにログを新しくします"))
        else:
            self._set_status(t("ログを追記し続けます"))

    def save(self) -> None:
        try:
            # 伏せている mod も**そのままの位置で**書く。
            # 一覧に出ていないだけで入っていることに変わりはないので、
            # 保存のたびに記述が消えるのは困る。
            write_order([m["dir"] for m in self.mods], self.disabled)
        except Exception as exc:
            messagebox.showerror(t("保存に失敗しました"), f"{type(exc).__name__}: {exc}")
            return
        self.dirty = False
        self._update_actions()
        known, off = len(self._known_mods()), len(self._off_known())
        self._set_status(t("保存しました（有効 {on} / 無効 {off}）", on=known - off, off=off))

    # -- MOD 同梱の道具 ----------------------------------------------------
    def _open_tool(self) -> None:
        """`mod.json` の "tool" を別プロセスで開く（`323_` §4 の契約）。

        MOD のコードをこのプロセスに import しない、という原則を守るため
        サブプロセスにする。場所は引数ではなく環境変数で渡す
        （引数だと道具側の書式を縛る）。
        """
        mod = self._selected()
        if not mod or not mod.get("tool"):
            return
        tool = mod["tool"]
        # 在り処は一覧の行が持っている（`local/` の mod も同じ形で開ける）。
        mod_dir = mod.get("path") or os.path.join(MODS_DIR, mod["dir"])
        entry = os.path.join(mod_dir, tool["entry"])
        if not os.path.isfile(entry):
            messagebox.showerror(t("道具が見つかりません"),
                                 t("{entry} がありません。", entry=tool["entry"]) + "\n" + mod_dir)
            return
        env = dict(os.environ)
        env["IML_ROOT"] = ROOT
        env["IML_STATE_DIR"] = STATE_DIR
        env["IML_GAME_DIR"] = os.path.dirname(read_config().get("game_path", "") or "")
        env["IML_MOD_SETTINGS"] = C.store_path(RUNTIME_DIR)
        try:
            subprocess.Popen([sys.executable, entry], cwd=mod_dir, env=env)
        except Exception as exc:
            messagebox.showerror(t("開けませんでした"), f"{type(exc).__name__}: {exc}")
            return
        self._set_status(t("{name} の設定画面を開きました（{label}）",
                           name=mod_title(mod), label=modtool.text_of(tool.get("label"), tool["entry"])))

    # -- 設定 --------------------------------------------------------------
    def _edit_settings(self) -> None:
        mod = self._selected()
        if not mod:
            return
        # 同梱の設定画面を持つ mod は、そちらを開く。
        # 宣言の設定（"settings"）もその画面が引き受ける約束
        # （`323_` §4。設定の入口が2つあると、どちらに何があるか覚えることになる）。
        if mod.get("tool"):
            self._open_tool()
            return
        if not mod["settings"]:
            messagebox.showinfo(
                t("設定がありません"),
                t("{name} に変更できる設定はありません。", name=mod_title(mod)))
            return
        chosen = dict(self.settings.get(mod["dir"]) or {})
        dialog = SettingsDialog(self.winfo_toplevel(), mod, chosen)
        if dialog.result is None:
            return          # キャンセル

        try:
            # 読めないファイルを `{}` として扱うと、1件足して書いた時点で他の MOD の設定が消える。
            store = C.load_store_for_write(RUNTIME_DIR)
            store[mod["dir"]] = dialog.result
            C.save_store(RUNTIME_DIR, store)
        except Exception as exc:
            messagebox.showerror(t("保存に失敗しました"), f"{type(exc).__name__}: {exc}")
            return
        self.settings = C.load_store(RUNTIME_DIR)
        self._refresh(keep=mod["dir"])
        if dialog.result:
            self._set_status(t("{name} の設定を保存しました", name=mod_title(mod)))
        else:
            self._set_status(t("{name} の設定を既定値に戻しました", name=mod_title(mod)))

    # -- mod の追加とフォルダ ------------------------------------------------
    def add_mod(self) -> None:
        # 追加の後は一覧を読み直して順序を書き戻すので、未保存の編集はその前に片付ける
        # （黙って読み直すと、捨てた編集の上にディスクの内容を書き戻すことになる）。
        if not self._settle_unsaved(i18n.mark("追加します")):
            return
        path = filedialog.askopenfilename(
            title=t("MOD の zip ファイルを選択（フォルダから追加する場合はキャンセル）"),
            filetypes=[("zip", "*.zip"), (t("すべて"), "*.*")])
        try:
            if path:
                added = install_from_zip(path)
            else:
                folder = filedialog.askdirectory(title=t("MOD のフォルダを選択"))
                if not folder:
                    return
                added = [install_from_folder(folder)]
        except Exception as exc:
            messagebox.showerror(t("追加に失敗しました"), f"{type(exc).__name__}: {exc}")
            return

        self.reload()
        # 置いただけで動く（順序ファイルに無い mod は末尾に回る）が、
        # 順序は保存しておかないと宣言されないままになる。
        self.save()
        self._set_status(t("追加しました: {names}", names=", ".join(added)))
        if added and self.tree.exists(added[0]):
            self.tree.selection_set(added[0])
            self.tree.see(added[0])

    def open_mod_dir(self) -> None:
        """選んでいる mod のフォルダをエクスプローラで開く。

        設定欄に載らない値（辞書やタプル）を直に編むときと、
        同梱データや `mod.json` を覗くときの入口。
        一覧で選んでいるものと同じ場所が開く。
        """
        mod = self._selected()
        if not mod:
            self._set_status(t("一覧から MOD を選択してください"))
            return
        self._open(mod.get("path") or os.path.join(MODS_DIR, mod["dir"]))

    def open_mods_dir(self) -> None:
        self._open(MODS_DIR)

    def open_out_dir(self) -> None:
        """ログと status.json の置き場。注入に失敗したときの案内先。"""
        os.makedirs(OUT_DIR, exist_ok=True)
        self._open(OUT_DIR)

    def open_state_dir(self) -> None:
        """MOD が持つ永続データの置き場。**ログとは別**（消すと遊びが巻き戻る）。"""
        os.makedirs(STATE_DIR, exist_ok=True)
        self._open(STATE_DIR)

    def open_mod_state(self) -> None:
        """選んでいる MOD の記録（`mod.json` の "state"）を開く。2つ以上在れば選ばせる。"""
        mod = self._selected()
        if not mod:
            self._set_status(t("一覧から MOD を選択してください"))
            return
        targets = state_targets(mod)
        if not targets:
            self._set_status(t("この MOD の記録はまだありません") if mod.get("state")
                             else t("この MOD は記録を持ちません"))
            return
        if len(targets) == 1:
            self._reveal(targets[0][1])
            return
        # ボタン・行の右クリック・メニューバーのどこから来ても、指している所に出す。
        menu = tk.Menu(self, tearoff=0)
        for rel, path in targets:
            menu.add_command(label="state/" + rel, command=lambda p=path: self._reveal(p))
        x, y = self.winfo_pointerxy()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _reveal(self, path: str) -> None:
        """フォルダならそれを開き、ファイルなら入っているフォルダを開いて選んだ状態にする。"""
        if os.path.isdir(path):
            self._open(path)
            return
        try:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        except Exception as exc:
            messagebox.showerror(t("開けませんでした"), f"{type(exc).__name__}: {exc}")

    def _open(self, path: str) -> None:
        try:
            os.startfile(path)              # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror(t("開けませんでした"), f"{type(exc).__name__}: {exc}")

    # -- 起動と注入 --------------------------------------------------------
    def choose_game(self) -> str:
        """ゲームの exe を選ばせて覚える。Epic の URL でも構わない。"""
        path = filedialog.askopenfilename(
            title=t("instantale.exe を選択"),
            filetypes=[(t("実行ファイル"), "*.exe"), (t("すべて"), "*.*")])
        if path:
            cfg = read_config()
            cfg["game_path"] = path
            write_config(cfg)
            self._set_status(t("ゲームの場所を設定しました: {path}", path=path))
        return path

    def launch(self) -> None:
        if self.busy:
            return
        if self.dirty and messagebox.askyesno(
                t("未保存の変更"),
                t("未保存の変更があります。保存してから起動しますか？")):
            self.save()

        running = injector.find_processes(injector.TARGET_EXE)
        game_path = ""
        if not running:
            game_path = read_config().get("game_path", "")
            if not game_path or not os.path.isfile(game_path):
                messagebox.showinfo(
                    t("ゲームの場所が未設定"),
                    t("instantale.exe を選択してください。"))
                game_path = self.choose_game()
                if not game_path:
                    return

        self._start(self._launch_worker, game_path)

    def unload(self) -> None:
        """当てたパッチを剥がす。ゲームは終了しない。

        「完全に元通り」ではないことを押す前に断る。
        剥がせるのは差し替えた関数だけで、
        既に起きた副作用やセーブに書かれた値は戻らない。
        """
        if self.busy:
            return
        procs = injector.find_processes(injector.TARGET_EXE)
        if not procs:
            messagebox.showinfo(t("MOD を外す"), t("ゲームが起動していません。"))
            return
        if len(procs) > 1:
            messagebox.showerror(t("ゲームが複数起動中"),
                                 t("instantale.exe が複数起動しています。"))
            return
        if not messagebox.askyesno(
                t("MOD を外す"),
                t("MOD を外しますか？ ゲームは終了しません。\n"
                  "MOD がセーブに書いた内容は元に戻りません。")):
            return
        self._start(self._unload_worker, procs[0][0])

    def _start(self, worker, arg) -> None:
        self.busy = True
        self.launch_btn.state(["disabled"])
        self.unload_btn.state(["disabled"])
        self._show_progress(True)
        threading.Thread(target=worker, args=(arg,), daemon=True).start()

    def _show_progress(self, active: bool) -> None:
        """作業中の帯を出す / しまう。

        注入は段階適用まで含めると実測 80 秒ほどかかる。
        文字が変わるだけだと、進んでいるのか固まっているのか判らない
        ― 動くものを1つ置いておく。
        止まっているときは出さない。
        ずっと居ると、動いていることの意味が薄れる。
        """
        if active:
            if not self.progress.winfo_ismapped():
                # `before` で状態表示より先に場所を取る。
                # 後ろに回すと、
                # 状態の文が長いとき（段階適用の待ち）に押し出されて幅が残らない。
                self.progress.pack(side="right", padx=(10, 0),
                                   before=self.status_label)
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.pack_forget()

    def _launch_worker(self, game_path: str) -> None:
        """別スレッド。tkinter には触らず、進捗はキューへ流す。"""
        def report(msg: str) -> None:
            self.events.put(("status", msg))

        try:
            if game_path:
                report(t("ゲームを起動中…"))
                # `InstantaleModLoader.bat` が GUI のために立てる `PYTHONUTF8` はゲームへ渡さない
                # （Epic から起動したときと同じ環境で動かす）。
                env = {k: v for k, v in os.environ.items() if k.upper() != "PYTHONUTF8"}
                subprocess.Popen([game_path], cwd=os.path.dirname(game_path), env=env)

            report(t("ゲームのプロセスを検索中…"))
            pid = None
            for attempt in range(1, FIND_TRIES + 1):
                procs = injector.find_processes(injector.TARGET_EXE)
                if len(procs) > 1:
                    # 複数動いていると取り違える。
                    # injector.py と同じく自動で選ばない。
                    self.events.put(("error", t("instantale.exe が複数起動しています。"
                                                "一つだけにしてください")))
                    return
                if procs:
                    pid = procs[0][0]
                    break
                # Epic 経由だと 1 分近く待つことがある。
                # 何回目かを出して、待っているのか見失ったのかが判るようにする。
                report(t("ゲームのプロセスを検索中…（{attempt}/{tries} 回）",
                         attempt=attempt, tries=FIND_TRIES))
                time.sleep(FIND_POLL)
            if pid is None:
                self.events.put(("error", t("ゲームのプロセスが見つかりません")))
                return

            who = f"pid {pid}: " if self.debug_mode else ""
            report(who + t("ゲームの準備を待っています…"))
            if not watcher.wait_until_ready(pid):
                self.events.put(("error", who + t("起動に失敗しました")))
                return

            report(who + t("注入中…"))
            injector.rotate_logs(None, log=report)
            result = watcher.inject_pid(pid)
            if result == watcher.INJECTED:
                self.events.put(("done", who + t("注入しました")))
            elif result == watcher.PENDING:
                # 失敗ではない。ゲームが処理中で GIL が空くのを待っているだけで、後から完走する。
                # 結果は status.json の追従（`_reload_while_deferred`）で拾う。
                self.events.put(("pending", who + t("ゲームの処理が終わると、自動で注入が完了します")))
            else:
                self.events.put(("error", who + t("注入に失敗しました"
                                                  "（ログのフォルダの bootstrap.log を確認してください）")))
        except Exception as exc:
            self.events.put(("error", f"{type(exc).__name__}: {exc}"))

    def _unload_worker(self, pid: int) -> None:
        who = f"pid {pid}: " if self.debug_mode else ""
        try:
            self.events.put(("status", who + t("MOD を外しています…")))
            payload = injector.make_bootstrap(
                injector.RUNTIME_DIR, injector.OUT_DIR, injector.BOOT_LOG,
                action="unload")
            mark = injector.boot_log_size()
            rc = injector.inject(pid, payload)
            if rc == 0 and injector.boot_failed_since(mark):
                self.events.put(("error", who + t("MOD を外せませんでした"
                                                  "（ログのフォルダの bootstrap.log を確認してください）")))
            elif rc == 0:
                self.events.put(("done", who + t("MOD を外しました")))
            elif rc == injector.INJECT_PENDING:
                self.events.put(("pending", who + t("ゲームの処理が終わると、自動で MOD が外れます")))
            else:
                # 戻り値は作る側が見るもの。
                self.events.put(("error", who + t("MOD を外せませんでした")
                                 + (t("（PyRun_SimpleString が {rc}）", rc=rc) if self.debug_mode else "")))
        except Exception as exc:
            self.events.put(("error", f"{type(exc).__name__}: {exc}"))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, msg = self.events.get_nowait()
                if kind == "status":
                    self._set_status(msg)
                elif kind == "done":
                    self._finish(msg, reload=True)
                elif kind == "pending":
                    self._finish(msg, reload=True)
                    messagebox.showinfo(t("完了待ち"), msg)
                elif kind == "error":
                    self._finish(msg)
                    messagebox.showerror(t("エラー"), msg)
                elif kind == "update":
                    self.update_btn.configure(text=t("更新 (v{version})", version=msg))
                    self.update_btn.pack(side="right")
                elif kind == "notes":
                    # 出したら覚える。空（この版の Release が無い）でも覚えて、次から取りに行かない。
                    update_config(seen_version=ml.__version__)
                    if msg:
                        ReleaseNotesDialog(self.winfo_toplevel(), msg)
                elif kind == "notes_menu":
                    # メニューから頼まれた分。
                    # 頼まれて何も出ないと押せていないように見えるので、無いときも知らせる。
                    if isinstance(msg, str):
                        messagebox.showerror(t("更新内容"), msg)
                    elif msg:
                        ReleaseNotesDialog(self.winfo_toplevel(), msg)
                    else:
                        messagebox.showinfo(
                            t("更新内容"),
                            t("この版（v{version}）の Release は GitHub にありません。",
                              version=ml.__version__))
                elif kind == "restart":
                    self._restart()
        except queue.Empty:
            pass
        self._tick = self.after(200, self._drain_events)

    def _finish(self, msg: str, reload: bool = False) -> None:
        self.busy = False
        self.launch_btn.state(["!disabled"])
        self.unload_btn.state(["!disabled"])
        if reload:
            # 結果（status.json）はローダが書き出す。
            # 少し待ってから読む ―注入が返った直後はまだ boot の途中のことがある。
            self.after(1500, lambda: self.reload(keep_edits=True))
            # 1.5 秒では足りないことがある。
            # ゲームの起動直後に注入すると、モジュールが出揃って段階適用が終わるまで実測で 80 秒ほどかかり、その間の
            # status.json は「対象が見つからない」が並んだ途中経過になる。
            # 待ちが残っているうちだけ、確定するまで数回読み直す。
            # 帯はここでは止めない。
            # 注入そのものは終わっていても、数字がまだ動いている ― 止めると「終わった」に見えて、
            # 後から数が変わる。
            self.after(6000, self._reload_while_deferred)
        else:
            self._show_progress(False)
        self._set_status(msg)

    # 段階適用が終わるまでの追従。
    # 待ちが無くなるか回数を使い切ったら止める。
    _SETTLE_CHECKS = 12          # 10 秒間隔で最大 2 分
    _SETTLE_INTERVAL = 10000

    def _reload_while_deferred(self, remaining: int | None = None) -> None:
        if remaining is None:
            remaining = self._SETTLE_CHECKS
        self.reload(keep_edits=True)   # 状態表示は reload が書く。続きはその後ろに足す
        patches = self.status.get("patches") or {}
        waiting = patches.get("deferred") or []
        if waiting and remaining > 0:
            # 残りの件数を出す。
            # 減っていくのが見えれば、止まっていないと判る。
            self._set_status(t("{status} ｜ 注入の途中（残り {count} 件）",
                               status=self._status_text, count=len(waiting)))
            self.after(self._SETTLE_INTERVAL,
                       lambda: self._reload_while_deferred(remaining - 1))
            return
        self._show_progress(False)

    def _set_status(self, msg: str) -> None:
        # 直前の文言を覚えておく。
        # 段階適用の待ちは reload が書いた内容の後ろに足したいが、
        # widget から読み戻すと足した分がまた足されて伸び続ける。
        self._status_text = msg
        self.status_label.configure(text=msg)

    # -- 窓の大きさと位置 ----------------------------------------------------
    def _on_configure(self, event: tk.Event) -> None:
        # 中の部品が動いたときにも飛んでくるので、窓そのものの分だけ拾う。
        master = self.winfo_toplevel()
        if event.widget is master and master.state() == "normal":
            self.geom = master.geometry()

    # -- 更新 --------------------------------------------------------------
    def _check_update(self) -> None:
        """別スレッド。新しい版が在ればボタンを出す。ネットが無い等は黙る。"""
        try:
            found = newer_release()
        except Exception:
            return
        if found:
            self.available_update = found
            self.events.put(("update", found[0]))

    def _check_notes(self, cfg: dict) -> None:
        """別スレッド。前に開いたときより版が上がっていれば、間の Release の本文を出す。

        更新ボタンで上げても、zip を手で上書きしても、次に開いたときに出る。
        前の版は `gui.json` の `seen_version`。
        これが無いときは2通りある。
          ・`window` も無い … 初めて開いた。出さずに今の版を覚える
          ・`window` はある … この仕組みより前の版から上げた。今の版の分だけ出す
        `window` は閉じるたびに書く（`_close`）ので、一度でも開いた人には必ずある。
        取れなかった（ネットが無い等）ときは覚えずに黙る。次に開いたときにまた取りに行く。
        """
        seen = cfg.get("seen_version")
        if seen is None and "window" not in cfg:
            self.events.put(("notes", []))
            return
        if seen is not None and _vtuple(str(seen)) >= _vtuple(ml.__version__):
            return
        try:
            notes = fetch_notes(seen)
        except Exception:
            return
        self.events.put(("notes", notes))

    def open_github(self) -> None:
        import webbrowser
        webbrowser.open(REPO_URL)

    def show_notes(self) -> None:
        """メニューの「このバージョンの更新内容」。今の版の Release だけを出す。"""
        threading.Thread(target=self._fetch_current_notes, daemon=True).start()

    def _fetch_current_notes(self) -> None:
        """別スレッド。取れなければ理由の文言を返す（起動時と違い、頼まれた操作なので黙らない）。

        控えに画面の言語の節が無ければ取り直す（`fetch_notes` の `refresh_missing`）。
        """
        try:
            notes = fetch_notes(None, refresh_missing=True)
        except Exception as e:
            self.events.put(("notes_menu", t("更新内容を取得できませんでした: {error}", error=e)))
            return
        self.events.put(("notes_menu", notes))

    def _update(self) -> None:
        if self.busy or not self.available_update:
            return
        ver, package = self.available_update
        if not messagebox.askokcancel(
                t("更新"),
                t("v{version}（{size}）をダウンロードして上書きし、このウィンドウを開き直します。\n"
                  "設定・記録・手元で足した MOD は残ります。", version=ver, size=_mb(package["size"]))):
            return
        self._start(self._update_worker, package["url"])

    def _update_worker(self, url: str) -> None:
        """別スレッド。full か lite の zip を out\\ へ落として展開し、開き直しを頼む。

        動いている .py を上書きしても平気（Windows は .py をロックしない。
        読み込み済みのものはメモリの上で動いている）。
        だから「次回起動時に差し替え」の二段構えは要らない。
        """
        import urllib.request
        path = os.path.join(OUT_DIR, "update.zip")
        try:
            self.events.put(("status", t("ダウンロード中…")))
            os.makedirs(OUT_DIR, exist_ok=True)
            # 待ちには上限を付ける（`urlretrieve` には無い）。
            # 通信が止まったまま戻らないと `busy` が落ちず、起動ボタンが押せないまま残る。
            with urllib.request.urlopen(url, timeout=UPDATE_TIMEOUT) as r, \
                    open(path, "wb") as f:
                shutil.copyfileobj(r, f)
            self.events.put(("status", t("展開中…")))
            if extract_release(path) == 0:
                raise RuntimeError("zip に展開できるファイルがありません")
            os.remove(path)
        except Exception as e:
            self.events.put(("error", t("更新に失敗しました: {error}", error=e)))
            return
        self.events.put(("restart", ""))

    def _restart(self) -> None:
        # 未保存の確認はしない。
        # ディスクは新しい版に置き換わった後で、手元の一覧は古い版のものなので、
        # ここで保存すると新しい版の順序ファイルを古い並びで上書きする。
        subprocess.Popen([sys.executable, os.path.abspath(__file__)], cwd=ROOT)
        self._close()

    def _switch_language(self) -> None:
        """メニューの「言語 / Language」。選び方を `gui.json` に書き、ウィンドウを開き直す。"""
        choice = self.language_var.get()
        current = chosen_language(read_config())
        if choice == current:
            return
        if self.busy:
            # 注入などの途中で開き直すと、別スレッドの結果を受け取る窓が無くなる
            self.language_var.set(current)
            self._set_status(t("処理の途中は言語を切り替えられません"))
            return
        if not self._settle_unsaved(i18n.mark("切り替えます")):
            self.language_var.set(current)
            return
        update_config(language=choice)
        # 今の `IML_LANG` は前の選び方で決めた値なので、開き直す側には渡さない
        env = dict(os.environ)
        env.pop(modtool.LANG_ENV, None)
        subprocess.Popen([sys.executable, os.path.abspath(__file__)], cwd=ROOT, env=env)
        self._close()

    def _on_close(self) -> None:
        """窓の ×・メニューの「終了」。未保存の編集があれば先に聞く。"""
        if not self._settle_unsaved(i18n.mark("閉じます")):
            return
        self._close()

    def _close(self) -> None:
        master = self.winfo_toplevel()
        maximized = master.state() == "zoomed"
        geom = self.geom
        if maximized:
            # 最大化のまま開いて閉じると、`_on_configure` は一度も普通の大きさを拾わず、
            # `self.geom` は描く前に取った `1x1` のまま残る。
            # `modtool.save_window` と同じく、普通の大きさに戻してから測る。
            try:
                master.state("normal")
                master.update_idletasks()
                geom = master.geometry()
            except tk.TclError:
                pass
        update_config(window=geom,
                      window_maximized=maximized,
                      info_width=self._info_width())
        if self._tick is not None:
            self.after_cancel(self._tick)
            self._tick = None
        master.destroy()


def main() -> int:
    if os.name != "nt":
        print("ERROR: Windows 専用です。", file=sys.stderr)
        return 2

    # 画面の言語。メニューで選んだ言語、無ければゲームの表示言語（`IML_LANG` が在ればそれ）。
    # 決めた値は環境変数に入るので、ここから開く MOD の設定画面（別プロセス）も同じ言語で開く。
    decide_language(read_config())

    # 32bit の Python では注入できない（`instantale.exe` は x64。
    # injector.py も同じことを確かめている）。
    # ここで先に止めるのは、**ランチャーが pythonw で起動していて画面が無いから** ―
    # injector が stderr に出す警告は誰にも見えず、
    # 「ボタンを押しても何も起きない」だけになる。
    # ランチャーは既定のインストール先が無ければ `pyw -3` や PATH へ倒れるので、
    # そこで 32bit を拾う可能性がある。
    if sys.maxsize <= 2 ** 32:
        tk.Tk().withdraw()
        messagebox.showerror(
            t("64bit の Python が必要です"),
            t("いま動いている Python は 32bit です。\n"
              "ゲーム（instantale.exe）は 64bit なので、注入できません。\n\n"
              "python.org から 64bit 版の Python をインストールしてください。\n\n"
              "いま動いている Python:\n") + sys.executable)
        return 2

    root = tk.Tk()
    root.title("Instantale ModLoader  (v{})".format(ml.__version__))
    root.minsize(820, 480)
    # 配色と書体は中身を組む前に決める。
    # 後から差し替えると、既に作られた widget が古い色のまま残る。
    setup_theme(root)
    # 大きさと位置は閉じるときに settings/gui.json へ入る（App._on_close）。
    restore_geometry(root, read_config())
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
