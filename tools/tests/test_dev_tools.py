# -*- coding: utf-8 -*-
"""開発用の道具（`tools/`）のうち、ゲームを使わずに確かめられる関数の検査。

    python tools/tests/test_dev_tools.py

  quest_gen_probe … 記録の選び方。`latest` と `all` は型の読めない記録を飛ばし、番号で選んだ記録が読めなければ止まる
  check_docs_en   … 設定の表で、英語版の名前が設定画面（`mod.json` の `label`）と違う行を挙げる
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))
import check_docs_en  # noqa: E402
import quest_gen_probe as probe  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class Compact:
    """型の取り出し。プロンプトの `SCHEMA` から後ろを型と読む。"""

    @staticmethod
    def find_schema_start(text):
        return text.find("SCHEMA")

    @staticmethod
    def parse_literal(text, start):
        return {"type": "object"}, len(text)

    @staticmethod
    def compact_embedded_schema(text):
        return None


def probe_checks(tmp):
    print("[quest_gen_probe] 記録の選び方")
    folder = probe.records_dir(tmp, "m")

    def record(number, text):
        write(os.path.join(folder, "{}.json".format(number)),
              json.dumps({"messages": [{"role": "user", "content": text}]}))

    def numbers(which):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rows = probe.read_requests(tmp, which, "m", Compact, None)
        return [int(os.path.basename(row[0]).split(".")[0]) for row in rows], out.getvalue()

    record(2, "SCHEMA")
    record(9, "SCHEMA")
    record(10, "型の無い記録")
    check("latest は、いちばん新しい読める記録", numbers("latest")[0] == [9] and numbers(None)[0] == [9], numbers("latest"))
    check("  → 飛ばした件数を出す", "1 件" in numbers("latest")[1], numbers("latest")[1])
    check("all は、読める記録の全部（番号の順）", numbers("all")[0] == [2, 9], numbers("all"))
    check("番号で選ぶ", numbers("2")[0] == [2] and numbers("9,2")[0] == [9, 2] and numbers("2")[1] == "")
    for which in ("10", "2,10", "3"):
        try:
            numbers(which)
            check("番号で選んだ記録が無い・読めないなら止まる（{}）".format(which), False)
        except SystemExit:
            check("番号で選んだ記録が無い・読めないなら止まる（{}）".format(which), True)
    os.remove(os.path.join(folder, "2.json"))
    os.remove(os.path.join(folder, "9.json"))
    try:
        numbers("latest")
        check("読める記録が1つも無ければ止まる", False)
    except SystemExit:
        check("読める記録が1つも無ければ止まる", True)


def docs_checks(tmp):
    print("[check_docs_en] 設定の表の名前")
    manifest = os.path.join(tmp, "mod.json")
    write(manifest, json.dumps({"settings": {
        "A": {"label": {"ja": "噂になる確率", "en": "Rumor chance"}},
        "B": {"label": {"ja": "上限", "en": "Limit"}},
        "C": {"label": "訳の無い名前"}}}))
    ja = "# 題\n\n| 設定 | 既定 |\n|---|---|\n| **噂になる確率** | 50 |\n| 上限 | 3 |\n| 設定でない行 | x |\n"
    good = "# t\n\n| Setting | Default |\n|---|---|\n| **Rumor chance** (`噂になる確率`) | 50 |\n| Limit | 3 |\n| other row | x |\n"
    wrong = lambda text: check_docs_en.setting_names(ja, text, manifest)        # noqa: E731
    check("設定画面と同じ名前なら挙げない（飾りと、添えた日本語の名前は見ない）", wrong(good) == [], wrong(good))
    bad = good.replace("Rumor chance", "Chance of rumors")
    check("違う名前の行だけを挙げる", len(wrong(bad)) == 1 and "Rumor chance" in wrong(bad)[0], wrong(bad))
    check("mod.json が無い文書では見ない", check_docs_en.setting_names(ja, bad, manifest + ".none") == [])
    write(os.path.join(tmp, "DOC.md"), ja)
    write(os.path.join(tmp, "DOC.en.md"), bad)
    found = check_docs_en.compare(os.path.join(tmp, "DOC.md"), os.path.join(tmp, "DOC.en.md"))
    check("compare の食い違いに入る", any("設定の名前が設定画面と違う（1 行）" in line for line in found), found)


workdir = tempfile.mkdtemp(prefix="dev_tools_")
try:
    probe_checks(workdir)
    docs_checks(workdir)
finally:
    shutil.rmtree(workdir, ignore_errors=True)
print("FAILED: {}".format(failures) if failures else "all ok")
sys.exit(1 if failures else 0)
