# -*- coding: utf-8 -*-
r"""ゲームの exe から「プロンプトの地図」を作る（TECH.md §5.18）。

    python tools/prompt_map.py                  # settings\gui.json の game_path の exe から作って書く
    python tools/prompt_map.py --exe <exe>      # exe を名指し
    python tools/prompt_map.py --check          # 書いてある地図が今の exe と同じ版か確かめる（違えば 1 で終わる）

地図は、プロンプトを作るゲームの関数ごとに「日本語用のモジュールの行 → 言語別のモジュールの行」の対を持つ。
ローダの窓口（`instantale_modloader.prompts`）は、MOD が日本語の目印で指した行を、この地図で今の言語の行に引き直す。

作り方（VERIFICATION.md §3.152）:
  1. exe の Nuitka の定数の塊から、言語ごとのプロンプトのモジュールの文字列を出てくる順に取り出す。
  2. 関数の名前（`out\recon\targets.txt` の日本語用の関数）と `<関数>.<locals>.` の名前で、文字列を関数ごとに切る。
  3. 関数ごとに、日本語と各言語の定数の並びを対応づける（Needleman-Wunsch。同じ識別子と、共有する英字の語・数字を点にする）。
  4. 対になった文の定数を行に分け、行の並びを同じやり方で対応づけ、日本語を含む行の対だけを残す。

自動の対応づけは、手で書いた英語の目印で測って 8 割前後が当たった。
外れる所は `data/prompt_map_fixes.json`（手で直した表）に書く。この道具は手で直した表を書き換えない。
"""

import argparse
import array
import io
import json
import mmap
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir))
MAP_PATH = os.path.join(ROOT, "runtime", "instantale_modloader", "data", "prompt_map.json")
TARGETS_PATH = os.path.join(ROOT, "out", "recon", "targets.txt")
BUILD_PATH = os.path.join(ROOT, "out", "recon", "build.json")
GUI_JSON = os.path.join(ROOT, "settings", "gui.json")

#: 日本語用のパッケージと、言語別のパッケージ（`llm.PROMPT_PACKAGES` と同じ並び）。
BASE_PACKAGE = "scripts.llm"
LANGUAGE_PACKAGES = {"en": "scripts.llm.english", "zh-Hant": "scripts.llm.traditional_chinese"}
#: 言語別のモジュールを持つ部品（`llm.LANGUAGE_PARTS`）。
PARTS = ("llm_manager", "llm_manager_battle", "llm_manager_world_generate", "llm_manager_character_create")

#: 地図の形の版。形を変えたら上げる（ローダは知らない版の地図を読まない）。
FORMAT = 1

ID_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PURE_ID = re.compile(r"[A-Za-z_][\w.<>]*")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
BULLET = re.compile(r"^\s*-\s*([A-Za-z_][A-Za-z0-9_]*)\s*[:：]")
QUALNAME = re.compile(r"([^\s.<>]+)\.<locals>\.")
STOP = {"a", "an", "the", "is", "of", "to", "in", "and", "or", "for", "on", "be", "it", "as", "at", "by", "if",
        "no", "do"}
NOT_NAMES = {"send_request", "send_request_with_no_structure", "create_model", "Field"}


# ----------------------------------------------------------------- exe の定数
def module_strings(exe_path, modules):
    """exe の定数の塊から、モジュールごとの文字列を出てくる順に `{モジュール名: [文字列]}` で返す。

    塊の頭は `b'.' + モジュール名 + b'\\0' + uint32 長さ`。中身の文字列は型の印 `a`/`u` の後ろに NUL 終端で並ぶ。
    厳密な復号はせず、NUL と制御文字で切って先頭の型の印を落とす。同じ名前の塊が複数あれば最後の物を使う。
    """
    found = {}
    with open(exe_path, "rb") as fh:
        data = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            for name in modules:
                header = b"." + name.encode("ascii") + b"\x00"
                best = None
                for match in re.finditer(re.escape(header), data):
                    end = match.end()
                    size = struct.unpack("<I", data[end:end + 4])[0]
                    if 0 < size < 5000000:
                        best = (end + 4, end + 4 + size)
                if best is None:
                    continue
                strings = []
                for piece in re.split(rb"[\x00-\x08\x0b-\x1f]", data[best[0]:best[1]]):
                    if len(piece) < 2:
                        continue
                    try:
                        text = piece.decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                    if text[0] in "au" and len(text) > 1:
                        strings.append(text[1:])
                found[name] = strings
        finally:
            data.close()
    return found


def function_names(targets_path):
    """`targets.txt` の日本語用・繁体字のプロンプトの部品の関数の名前の集まり。"""
    names = set()
    pattern = re.compile(r"scripts\.llm\.(?:traditional_chinese\.|english\.)?llm_manager[a-z_]*:([^\s(]+)\(")
    with io.open(targets_path, encoding="utf-8") as fh:
        for line in fh:
            match = pattern.match(line)
            if match and not match.group(1)[0].isupper():
                names.add(match.group(1))
    return names - NOT_NAMES


def segment(strings, names):
    """モジュールの文字列の並びを関数ごとに切る。`[(関数の名前, [文字列])]`（同じ名前はつなげる）。

    関数の名前の文字列が来たらそこで閉じる。塊の中で `<F>.<locals>.` の F が替わったら、前の F の最後の qualname の直後で切る。
    """
    raw, current = [], []
    for text in strings:
        if text.startswith("<module "):
            break
        current.append(text)
        if text in names:
            raw.append((current, text))
            current = []
    if current:
        raw.append((current, None))
    pieces = []
    for current, close in raw:
        start, last_name, last_pos = 0, None, None
        for k, text in enumerate(current):
            match = QUALNAME.match(text)
            if match:
                name = match.group(1)
                if last_name is not None and name != last_name:
                    pieces.append((last_name, current[start:last_pos + 1]))
                    start = last_pos + 1
                last_name, last_pos = name, k
        rest = current[start:]
        if last_name and close and close != last_name and last_pos is not None:
            k = next((k for k in range(last_pos + 1, len(current)) if current[k] == "role"), None)
            if k is not None:
                pieces.append((last_name, current[start:k]))
                rest = current[k:]
                last_name = close
        pieces.append((last_name or close or "", rest))
    merged = {}
    order = []
    for name, part in pieces:
        if not name:
            continue
        if name not in merged:
            merged[name] = []
            order.append(name)
        merged[name].extend(part)
    return [(name, merged[name]) for name in order]


# ----------------------------------------------------------------- 対応づけ
def is_ident(text):
    return bool(PURE_ID.fullmatch(text)) and text.isascii()


def has_ja(text):
    return any(ord(ch) > 0x2fff for ch in text)


def _tokens(text):
    return {tok.lower() for tok in ID_RE.findall(text) if len(tok) >= 2 and tok.lower() not in STOP}


def _shared(first, second):
    return _tokens(first) & _tokens(second), set(NUM_RE.findall(first)) & set(NUM_RE.findall(second))


def _shape(text):
    return (text.startswith("\n"), text.endswith("\n"), text.endswith(": "), text.startswith("'"),
            text.endswith("'"), min(text.count("\n- "), 3), "【" in text or "[" in text)


def const_score(first, second):
    a_id, b_id = is_ident(first), is_ident(second)
    if a_id and b_id:
        return 4.0 if first == second else -2.0
    if a_id != b_id:
        return -3.0
    ids, nums = _shared(first, second)
    score = 0.5 + 1.5 * min(len(ids), 2) + 1.0 * min(len(nums), 2)
    return score + sum(x == y for x, y in zip(_shape(first), _shape(second))) / 7.0


def _line_shape(line):
    match = BULLET.match(line)
    return (line.lstrip().startswith("-"), line.startswith("  "),
            "【" in line or line.lstrip().startswith("["), match.group(1) if match else None)


def line_score(first, second):
    ids, nums = _shared(first, second)
    a_shape, b_shape = _line_shape(first), _line_shape(second)
    score = 0.2 + 1.5 * min(len(ids), 2) + 1.0 * min(len(nums), 2)
    score += 0.4 * (a_shape[0] == b_shape[0]) + 0.2 * (a_shape[1] == b_shape[1]) + 0.6 * (a_shape[2] == b_shape[2])
    if a_shape[3] and a_shape[3] == b_shape[3]:
        score += 2
    return score


def align(first, second, score, gap=-1.0):
    """Needleman-Wunsch。`[(i か None, j か None)]`。"""
    n, m = len(first), len(second)
    table = [array.array("d", [0.0]) * (m + 1) for _ in range(n + 1)]
    moves = [bytearray(m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        table[i][0] = i * gap
        moves[i][0] = 1
    for j in range(1, m + 1):
        table[0][j] = j * gap
        moves[0][j] = 2
    for i in range(1, n + 1):
        a = first[i - 1]
        row, prev, move = table[i], table[i - 1], moves[i]
        for j in range(1, m + 1):
            diag = prev[j - 1] + score(a, second[j - 1])
            up = prev[j] + gap
            left = row[j - 1] + gap
            if diag >= up and diag >= left:
                row[j] = diag
                move[j] = 0
            elif up >= left:
                row[j] = up
                move[j] = 1
            else:
                row[j] = left
                move[j] = 2
    i, j, path = n, m, []
    while i > 0 or j > 0:
        step = moves[i][j]
        if i > 0 and j > 0 and step == 0:
            path.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i > 0 and (j == 0 or step == 1):
            path.append((i - 1, None))
            i -= 1
        else:
            path.append((None, j - 1))
            j -= 1
    return path[::-1]


def _lines(text):
    return [line.strip() for line in text.split("\n") if line.strip()]


def line_pairs(base_strings, other_strings):
    """1つの関数の日本語と別の言語の定数の並びから、日本語を含む行の対 `[[日本語の行, その言語の行]]` を作る。"""
    pairs = []
    seen = set()
    for i, j in align(base_strings, other_strings, const_score):
        if i is None or j is None:
            continue
        first, second = base_strings[i], other_strings[j]
        if is_ident(first) or is_ident(second) or not has_ja(first):
            continue
        a_lines, b_lines = _lines(first), _lines(second)
        if not a_lines or not b_lines:
            continue
        if len(a_lines) == len(b_lines):
            matched = list(zip(a_lines, b_lines))
        else:
            matched = [(a_lines[x], b_lines[y]) for x, y in align(a_lines, b_lines, line_score, gap=-0.6)
                       if x is not None and y is not None]
        for a_line, b_line in matched:
            if has_ja(a_line) and a_line != b_line and (a_line, b_line) not in seen:
                seen.add((a_line, b_line))
                pairs.append([a_line, b_line])
    return pairs


# ----------------------------------------------------------------- 地図
def build(exe_path, targets_path, build_info=None):
    """地図の辞書を作る。"""
    modules = []
    for part in PARTS:
        modules.append("{}.{}".format(BASE_PACKAGE, part))
        modules.extend("{}.{}".format(package, part) for package in LANGUAGE_PACKAGES.values())
    strings = module_strings(exe_path, modules)
    names = function_names(targets_path)
    result = {"format": FORMAT, "game": {}, "parts": {}}
    for key in ("app_version", "game_version", "exe_size", "exe_sha256"):
        if build_info and key in build_info:
            result["game"][key] = build_info[key]
    result["game"].setdefault("exe_size", os.path.getsize(exe_path))
    for part in PARTS:
        base = segment(strings.get("{}.{}".format(BASE_PACKAGE, part), []), names)
        functions = {}
        for lang, package in LANGUAGE_PACKAGES.items():
            other = dict(segment(strings.get("{}.{}".format(package, part), []), names))
            for name, base_strings in base:
                if name not in other:
                    continue
                pairs = line_pairs(base_strings, other[name])
                if pairs:
                    functions.setdefault(name, {})[lang] = pairs
        result["parts"][part] = functions
    return result


def _read_json(path):
    try:
        with io.open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def default_exe():
    data = _read_json(GUI_JSON)
    path = data.get("game_path") if isinstance(data, dict) else None
    return path if isinstance(path, str) and path else ""


def write_map(data, path=MAP_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=0, sort_keys=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")


def summary(data):
    rows = []
    for part, functions in sorted(data["parts"].items()):
        counts = {}
        for langs in functions.values():
            for lang, pairs in langs.items():
                counts[lang] = counts.get(lang, 0) + len(pairs)
        rows.append("{}: {} functions, {}".format(
            part, len(functions), ", ".join("{} {} lines".format(k, v) for k, v in sorted(counts.items()))))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the prompt map from the game's exe.")
    ap.add_argument("--exe", help="instantale.exe (default: game_path in settings/gui.json)")
    ap.add_argument("--targets", default=TARGETS_PATH, help="recon targets.txt (function names)")
    ap.add_argument("--out", default=MAP_PATH)
    ap.add_argument("--check", action="store_true", help="only check that the written map matches the exe")
    args = ap.parse_args(argv)
    exe_path = args.exe or default_exe()
    if not exe_path or not os.path.isfile(exe_path):
        print("ERROR: instantale.exe not found (use --exe)", file=sys.stderr)
        return 2
    build_info = _read_json(BUILD_PATH)
    if build_info and os.path.normcase(os.path.abspath(build_info.get("executable", ""))) != \
            os.path.normcase(os.path.abspath(exe_path)):
        build_info = None
    if args.check:
        written = _read_json(args.out)
        if not isinstance(written, dict):
            print("prompt map: missing")
            return 1
        size = os.path.getsize(exe_path)
        if written.get("game", {}).get("exe_size") != size:
            print("prompt map: made from another exe (size {} vs {})".format(
                written.get("game", {}).get("exe_size"), size))
            return 1
        print("prompt map: matches the exe")
        return 0
    if not os.path.isfile(args.targets):
        print("ERROR: {} not found (run recon first)".format(args.targets), file=sys.stderr)
        return 2
    data = build(exe_path, args.targets, build_info)
    write_map(data, args.out)
    for row in summary(data):
        print(row)
    print("wrote {}".format(os.path.relpath(args.out, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
