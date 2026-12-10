# -*- coding: utf-8 -*-
"""リリースノートの言語ごとの節（gui.py の split_note_languages ほか、tools/release_body.py）をネット抜きで通す。

    python tools/tests/test_release_notes_lang.py

  分ける   … 区切りの無い本文（v1.24.0 より前）は全体が ja。区切りの行と畳む行は本文に残さない
  選ぶ     … 画面の言語 → en → ja の順。版ごとに選ぶ（古い版は ja、新しい版は en のように混ざってよい）
  取り直す … メニューから開いたとき、控えの今の版に画面の言語の節が無ければ1回だけ取り直す。
             取れなければ控えから出す。起動時（refresh_missing なし）と ja は取り直さない
  つなぐ   … 訳を畳んで先頭、日本語を最後。分け直すと元のファイルに戻る。
             見出し・箇条書きの数・3桁の数・インラインコード・仮名の残りの食い違いで止まり、本文を書かない
"""
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))
import gui  # noqa: E402
import release_body  # noqa: E402

JA = "# InstantaleModLoader v9.9.0\n\n## 新規追加\n\n- **351_x 鍛冶** 説明\n  - 細目\n\n## バグ修正\n\n- 318・321: 直した `status.json`\n"
EN = "# InstantaleModLoader v9.9.0\n\n## New\n\n- **351_x Forge** text\n  - detail\n\n## Bug fixes\n\n- 318, 321: fixed `status.json`\n"

# --- 分ける ---------------------------------------------------------------
assert gui.split_note_languages("# v1.23.0\n本文") == {"ja": "# v1.23.0\n本文"}
body = release_body.build(JA, {"en": EN})
assert body.startswith("<!-- lang:en -->\n\n<details><summary>English</summary>")
assert body.index("<!-- lang:en -->") < body.index("<!-- lang:ja -->")      # 訳が先、日本語が最後
parts = gui.split_note_languages(body)
assert list(parts) == ["en", "ja"]
assert parts["en"].strip("\n") == EN.strip("\n") and parts["ja"].strip("\n") == JA.strip("\n")
assert "details" not in parts["en"] and "summary" not in parts["en"] and "lang:" not in parts["en"]
# CRLF の本文（GitHub の画面で直すと CRLF になる）も同じに分ける
assert gui.split_note_languages(body.replace("\n", "\r\n")) == parts
# 区切りより前の文は、ja の節が無いときだけ ja
assert gui.split_note_languages("前の文\n\n<!-- lang:en -->\nEnglish\n") == {"en": "English\n", "ja": "前の文\n"}
assert gui.split_note_languages("前の文\n<!-- lang:ja -->\n日本語\n")["ja"] == "日本語\n"
# 同じコードが2回あれば前の節
assert gui.split_note_languages("<!-- lang:en -->\nA\n<!-- lang:en -->\nB\n")["en"] == "A\n"
# 空の節は無いものとして扱う（落とし先へ行く）
assert "ru" not in gui.split_note_languages("<!-- lang:ru -->\n<details><summary>Русский</summary>\n\n</details>\n<!-- lang:ja -->\nX\n")

# --- 選ぶ -----------------------------------------------------------------
assert gui.note_in_language(body, "en") == (parts["en"], "en")
assert gui.note_in_language(body, "ja") == (parts["ja"], "ja")
assert gui.note_in_language(body, "ru")[1] == "en"                        # 無い言語は英語へ
assert gui.note_in_language("<!-- lang:ja -->\nX\n", "ru")[1] == "ja"     # 英語も無ければ原文
assert gui.note_in_language("<!-- lang:fr -->\nY\n", "ru") == ("Y\n", "fr")  # どれも無ければ最初の節

RELEASES = [{"tag_name": "v9.9.0", "body": body, "html_url": "u"},
            {"tag_name": "v9.8.0", "body": "# InstantaleModLoader v9.8.0\n\n旧"}]
got = gui.pick_notes(RELEASES, "9.7.0", "9.9.0", lang="en")
assert [n["tag"] for n in got] == ["v9.9.0", "v9.8.0"]
assert [n["lang"] for n in got] == ["en", "ja"]                          # 窓は ja 以外を語の切れ目で折り返す
assert got[1]["body"].endswith("旧")                                      # 区切りの無い古い版は原文のまま
assert got[0]["body"].startswith("# InstantaleModLoader v9.9.0") and "## New" in got[0]["body"]
assert gui.pick_notes(RELEASES, "9.7.0", "9.9.0", lang="ja")[0]["body"] == parts["ja"]

# --- 取り直す -------------------------------------------------------------
calls = []
OLD = [{"tag_name": "v9.9.0", "body": JA, "html_url": "u"}]      # 訳を足す前に控えた本文
NEW = [{"tag_name": "v9.9.0", "body": body, "html_url": "u"}]


def fetch_new():
    calls.append(1)
    return NEW


def offline():
    calls.append(1)
    raise OSError("offline")


with tempfile.TemporaryDirectory() as tmp:
    cache = os.path.join(tmp, "out", "release_notes.json")
    os.makedirs(os.path.dirname(cache))
    gui.ml.write_json(cache, OLD, indent=1)
    # 起動時は控えから（英語の節が無くても取りに行かない）
    got = gui.fetch_notes(None, "9.9.0", cache=cache, fetch=fetch_new, lang="en")
    assert calls == [] and got[0]["body"].strip("\n") == JA.strip("\n")
    # ja は原文がいつも在るので、メニューからでも取りに行かない
    gui.fetch_notes(None, "9.9.0", cache=cache, fetch=fetch_new, lang="ja", refresh_missing=True)
    assert calls == []
    # 取れなければ控えから出す（頼まれた操作でも、控えがあるなら知らせるより出す）
    got = gui.fetch_notes(None, "9.9.0", cache=cache, fetch=offline, lang="en", refresh_missing=True)
    assert calls == [1] and got[0]["body"].strip("\n") == JA.strip("\n")
    # メニューから開くと、英語の節が無いので取り直し、控えを置き換える
    got = gui.fetch_notes(None, "9.9.0", cache=cache, fetch=fetch_new, lang="en", refresh_missing=True)
    assert calls == [1, 1] and "## New" in got[0]["body"]
    assert "lang:en" in gui._read_json(cache)[0]["body"]
    # 置き換えた後は、節が在るので取りに行かない
    gui.fetch_notes(None, "9.9.0", cache=cache, fetch=fetch_new, lang="en", refresh_missing=True)
    assert calls == [1, 1]

# --- つなぐ（照合） -------------------------------------------------------
assert release_body.compare(JA, EN) == []
bad = release_body.compare(JA, EN.replace("## Bug fixes\n", "### Bug fixes\n"))
assert any("見出し" in p for p in bad), bad
assert any("箇条書き" in p for p in release_body.compare(JA, EN.replace("  - detail\n", ""))), "細目の数"
assert any("3桁の数が訳に無い" in p for p in release_body.compare(JA, EN.replace("318, ", ""))), "番号の抜け"
assert any("インラインコード" in p for p in release_body.compare(JA, EN.replace("`status.json`", "status.json"))), "コード"
assert any("仮名" in p for p in release_body.compare(JA, EN.replace("text", "テキスト"))), "仮名の残り"
# 桁区切りのカンマは数の一部。列挙のカンマは区切り
assert release_body.NUM3.findall("1,000 and 318, 321") == ["318", "321"]
# 繁体字の漢字は仮名ではない
assert release_body.compare(JA, EN.replace("text", "說明")) == []
assert release_body.ordered({"ru", "en", "fr", "zh-Hant"}) == ["en", "zh-Hant", "ru", "fr"]

with tempfile.TemporaryDirectory() as tmp:
    def put(name, text):
        with io.open(os.path.join(tmp, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    put("release_notes_v9.9.0.md", JA)
    put("release_notes_v9.9.0.en.md", EN)
    out = os.path.join(tmp, "release_body_v9.9.0.md")
    assert release_body.main(["9.9.0", "--dir", tmp]) == 0
    assert io.open(out, encoding="utf-8").read() == body
    os.remove(out)
    # 食い違えば本文を書かない
    put("release_notes_v9.9.0.en.md", EN.replace("318, ", ""))
    assert release_body.main(["9.9.0", "--dir", tmp]) == 1 and not os.path.exists(out)
    # 訳が無ければ日本語だけの本文（区切りは付く）
    os.remove(os.path.join(tmp, "release_notes_v9.9.0.en.md"))
    assert release_body.main(["9.9.0", "--dir", tmp]) == 0
    assert gui.split_note_languages(io.open(out, encoding="utf-8").read()) == {"ja": JA}

print("test_release_notes_lang: ok")
