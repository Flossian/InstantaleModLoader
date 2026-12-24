# -*- coding: utf-8 -*-
"""MOD 同梱の設定画面が共有する土台（`tools/modtool.py`）を偽の配布フォルダで通す。

    python tools/tests/test_modtool.py

6本の `tool.py` に写して回っていたものを1本にまとめた先（TECH.md §3.12）。
写しは既にずれていて、そのうち1つは**最大化した窓の寸法を壊していた**ので、
ここはその再発を捕まえる場所でもある。

  場所    … 環境変数が優先。無ければ MOD の3つ上。game_dir は gui.json の game_path から
  宣言    … 項目と既定値は mod.json の "settings" から。写しを持たない
  設定    … 既定と違う値だけ mod_settings.json に入る。他の MOD の項は触らない。
            在るのに読めない mod_settings.json には書かない
  窓      … 最大化中は normal に戻してから寸法を取り、最大化へ戻す。他の覚えごとを落とさない
  書込    … ローダの write_json（tmp → fsync → replace）。tmp を残さない
  無状態  … 1プロセスで2つの MOD を扱っても混ざらない
  試聴    … 無い曲は理由を返して鳴らさない。鳴っていないときの playing / stop は倒れない
  言語    … IML_LANG を継いだときも、use_game_language の後にローダを import できる
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "runtime"))

import modtool                                       # noqa: E402

failures = []


def check(label, ok, detail=""):
    if ok:
        print("  ok    {}".format(label))
    else:
        failures.append(label)
        print("  FAIL  {} {}".format(label, detail))


def gui_json(root):
    with io.open(os.path.join(root, "settings", "gui.json"), encoding="utf-8") as fh:
        return json.load(fh)


DECLS = {
    "COUNT": {"type": "int", "default": 3, "min": 0, "max": 10,
              "label": {"ja": "数", "en": "Count"}, "note": {"ja": "", "en": ""}},
    "LOUD": {"type": "bool", "default": True,
             "label": {"ja": "大きく", "en": "Loud"}, "note": {"ja": "", "en": ""}},
}

#: 未指定（`None`）を許す項目。既定が None のものと、既定に値があるもの。
NULL_DECLS = {
    "CHANCE": {"type": "float", "default": None, "allow_null": True, "min": 0.0, "max": 1.0,
               "label": {"ja": "確率", "en": "Chance"}, "note": {"ja": "", "en": ""}},
    "SCALE": {"type": "float", "default": 0.8, "allow_null": True,
              "label": {"ja": "倍率", "en": "Scale"}, "note": {"ja": "", "en": ""}},
}

tmp = tempfile.mkdtemp(prefix="modtool_")
try:
    # 偽の配布フォルダ。`runtime/instantale_modloader` は本物を指す（symlink は使わない）。
    root = os.path.join(tmp, "root")
    os.makedirs(os.path.join(root, "settings"))
    os.makedirs(os.path.join(root, "runtime"))
    mods = os.path.join(root, "runtime", "mods")
    first = os.path.join(mods, "801_first_mod")
    second = os.path.join(mods, "802_second_mod")
    third = os.path.join(mods, "803_null_mod")
    for path, decls, extra in ((first, DECLS, {}),
                               (second, {"COUNT": DECLS["COUNT"]}, {}),
                               (third, NULL_DECLS, {})):
        os.makedirs(path)
        manifest = {"name": {"ja": "偽の MOD", "en": "Fake"},
                    "description": {"ja": "検査用", "en": "for tests"},
                    "settings": decls}
        manifest.update(extra)
        with io.open(os.path.join(path, "mod.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False)
    with io.open(os.path.join(root, "settings", "gui.json"), "w", encoding="utf-8") as fh:
        json.dump({"game_path": "X:/games/instantale.exe",
                   "window": {"geometry": "1000x700"}}, fh)

    print("[名前と場所]")
    check("MOD の名前はフォルダ名", modtool.mod_name(first) == "801_first_mod")
    check("控えのフォルダ名は番号無し", modtool.state_dirname(first) == "first_mod")
    for key in ("IML_ROOT", "IML_STATE_DIR", "IML_GAME_DIR"):
        os.environ.pop(key, None)
    found_root, found_state, found_game = modtool.locate(first)
    check("root は MOD の3つ上",
          os.path.normcase(found_root) == os.path.normcase(root), found_root)
    check("state は root の下", found_state == os.path.join(root, "state"))
    check("game_dir は gui.json の game_path から",
          found_game == os.path.dirname("X:/games/instantale.exe"), found_game)
    os.environ["IML_ROOT"] = root
    os.environ["IML_STATE_DIR"] = os.path.join(tmp, "elsewhere")
    os.environ["IML_GAME_DIR"] = os.path.join(tmp, "game")
    check("環境変数が優先",
          modtool.locate(first) == (root, os.path.join(tmp, "elsewhere"), os.path.join(tmp, "game")))
    os.environ["IML_STATE_DIR"] = os.path.join(root, "state")
    os.environ.pop("IML_GAME_DIR", None)

    print("[宣言]")
    check("宣言は mod.json から", sorted(modtool.decls(first, root)) == ["COUNT", "LOUD"])
    check("既定値だけ取り出せる", modtool.defaults(first, root) == {"COUNT": 3, "LOUD": True})
    check("mod.json が無ければ空", modtool.decls(os.path.join(mods, "nope"), root) == {})
    check("2つ目の MOD は自分の宣言（混ざらない）",
          modtool.defaults(second, root) == {"COUNT": 3}, modtool.defaults(second, root))

    print("[設定]")
    check("最初は既定", modtool.load_settings(root, first) == {"COUNT": 3, "LOUD": True})
    check("保存できる", modtool.save_settings(root, first, {"COUNT": 7, "LOUD": True}))
    store_path = os.path.join(root, "settings", "mod_settings.json")
    with io.open(store_path, encoding="utf-8") as fh:
        store = json.load(fh)
    check("既定と違う値だけ入る", store == {"801_first_mod": {"COUNT": 7}}, store)
    check("読み返せる", modtool.load_settings(root, first) == {"COUNT": 7, "LOUD": True})
    modtool.save_settings(root, second, {"COUNT": 1})
    with io.open(store_path, encoding="utf-8") as fh:
        store = json.load(fh)
    check("他の MOD の項を触らない",
          store == {"801_first_mod": {"COUNT": 7}, "802_second_mod": {"COUNT": 1}}, store)
    modtool.save_settings(root, first, {"COUNT": 3, "LOUD": True})
    with io.open(store_path, encoding="utf-8") as fh:
        check("既定に戻せば項が消える", "801_first_mod" not in json.load(fh))
    check("上下限の外は既定に倒れる（resolve）",
          modtool.load_settings(root, first) == {"COUNT": 3, "LOUD": True})
    with io.open(store_path, "w", encoding="utf-8") as fh:
        json.dump({"801_first_mod": {"COUNT": 999, "LOUD": "yes"}}, fh)
    check("読めない値は宣言の既定へ",
          modtool.load_settings(root, first) == {"COUNT": 3, "LOUD": True},
          modtool.load_settings(root, first))
    # 在るのに読めないファイルに書くと、`{}` に1件足した形で丸ごと置き換わり、
    # 他の MOD の設定が全部消える。書かずに断る。
    broken_store = '{"802_second_mod": {"COUNT": 1},}'      # 末尾のカンマ1つ
    with io.open(store_path, "w", encoding="utf-8") as fh:
        fh.write(broken_store)
    check("壊れた設定ファイルには書かない（False）",
          modtool.save_settings(root, first, {"COUNT": 7, "LOUD": True}) is False)
    with io.open(store_path, encoding="utf-8") as fh:
        check("壊れた設定ファイルがそのまま残る", fh.read() == broken_store)
    try:
        modtool.save_settings(root, first, {"COUNT": 7, "LOUD": True}, strict=True)
        raised = None
    except ValueError as exc:
        raised = exc
    check("strict では理由を例外で返す（ファイルの場所を含む）",
          raised is not None and "mod_settings.json" in str(raised), raised)
    with io.open(store_path, "w", encoding="utf-8") as fh:
        fh.write("[1, 2]")
    check("オブジェクトでない設定ファイルにも書かない",
          modtool.save_settings(root, first, {"COUNT": 7, "LOUD": True}) is False)
    os.remove(store_path)
    check("ファイルが無ければ書ける",
          modtool.save_settings(root, first, {"COUNT": 7, "LOUD": True}))
    os.remove(store_path)

    print("[入力欄の値を整える]")
    values, bad = modtool.coerce_all(first, {"COUNT": "5", "LOUD": False}, root)
    check("文字列から型どおりに戻る", values == {"COUNT": 5, "LOUD": False} and not bad, (values, bad))
    values, bad = modtool.coerce_all(first, {"COUNT": "11", "LOUD": True}, root)
    check("上限の外は通さない", values is None and bad, bad)
    values, bad = modtool.coerce_all(first, {"COUNT": "", "LOUD": True}, root)
    check("未指定を許さない項目の空欄は今までどおり断る", values is None and bad, bad)

    print("[未指定（allow_null）]")
    # 入力欄は未指定を空欄で表す。空欄を None に戻し、None を "None" と出さない。
    values, bad = modtool.coerce_all(third, {"CHANCE": "", "SCALE": " "}, root)
    check("**空欄は未指定（None）として通る**",
          values == {"CHANCE": None, "SCALE": None} and not bad, (values, bad))
    values, bad = modtool.coerce_all(third, {"CHANCE": "0.5", "SCALE": "0.8"}, root)
    check("値を入れれば型どおり", values == {"CHANCE": 0.5, "SCALE": 0.8} and not bad, (values, bad))
    check("**比べる形でも None は空欄**（開いただけで未保存にならない）",
          modtool.as_shown({"CHANCE": None, "SCALE": 0.8}) == {"CHANCE": "", "SCALE": "0.8"}
          and modtool.shown_values({"CHANCE": None}) == {"CHANCE": ""},
          (modtool.as_shown({"CHANCE": None}), modtool.shown_values({"CHANCE": None})))
    null_decls = modtool.decls(third, root)
    world_file = os.path.join(tmp, "world_null.json")
    base = {"CHANCE": None, "SCALE": 0.8}
    for record, want, label in (
            ({"CHANCE": 0.5}, {"CHANCE": 0.5, "SCALE": 0.8}, "**既定が None の項目でも控えの値を読む**"),
            ({"SCALE": None}, {"CHANCE": None, "SCALE": None}, "控えに明示した null（この世界だけ未指定）を読む"),
            ({"CHANCE": "0.5", "SCALE": "x"}, base, "型の違う値は今までどおり捨てる"),
            ({"CHANCE": True}, base, "真偽値は数として通さない")):
        with io.open(world_file, "w", encoding="utf-8") as fh:
            json.dump(record, fh)
        got = modtool.load_world_settings(null_decls, world_file, base)
        check(label, got == want, (record, got))
    import tkinter as tk
    form_root = tk.Tk()
    form_root.withdraw()            # 欄に入る文字だけ見る。窓は出さない
    try:
        form = modtool.Form(tk.Frame(form_root), null_decls, lambda _key: "")
        form.set({"CHANCE": None, "SCALE": 0.8})
        check("**入力欄に \"None\" を出さない**（空欄にする）",
              form.get() == {"CHANCE": "", "SCALE": "0.8"}, form.get())
        values, bad = modtool.coerce_all(third, form.get(), root)
        check("欄に入れた値をそのまま保存できる",
              values == {"CHANCE": None, "SCALE": 0.8} and not bad, (values, bad))

        print("[選択肢の例の画像]")
        from instantale_modloader import config
        os.makedirs(os.path.join(tmp, "images"), exist_ok=True)
        for name, size in (("a_small", (60, 30)), ("a", (200, 100)), ("b_small", (60, 30)), ("b", (200, 100))):
            tk.PhotoImage(master=form_root, width=size[0], height=size[1]).write(
                os.path.join(tmp, "images", name + ".png"), format="png")
        view_decls = config.normalize_decls({"VIEW": {
            "type": "choice", "values": ["list", "window", "none"], "default": "list",
            "value_labels": {"list": "一覧", "window": "詳細"},
            "value_images": {"list": "images/a.png", "window": "images/b.png", "none": "images/missing.png"}}})
        page = tk.Frame(form_root)
        page.pack()
        form = modtool.Form(page, view_decls, lambda _key: "", mod_dir=tmp)
        form.set({"VIEW": "list"})
        pictures = form.images["VIEW"]
        edges = {value: edge for value, _cell, edge, _name in pictures.cells}
        check("画像のある選択肢だけ並べ、ファイルの無い画像は飛ばす", sorted(edges) == ["list", "window"], sorted(edges))
        chosen = pictures.colors[True]
        check("選んでいる値の画像を囲む",
              str(edges["list"]["background"]) == chosen and str(edges["window"]["background"]) != chosen)
        form.set({"VIEW": "window"})
        check("選び直すと囲みが移る",
              str(edges["window"]["background"]) == chosen and str(edges["list"]["background"]) != chosen)
        pictures._arrange(1)
        stacked = int(pictures.box["height"])
        pictures._arrange(2)
        check("幅が足りないときは縦に並べ、枠の高さも合わせる", stacked > int(pictures.box["height"]),
              (stacked, int(pictures.box["height"])))
        form_root.deiconify()
        form_root.update()
        value, path = "window", os.path.join(tmp, "images", "b.png")
        form_root.grab_set()
        big = pictures.open(value, path)
        check("大きい画像は別のウィンドウで開き、押しても選んだ値は変わらない",
              big.winfo_toplevel() is big and form.get() == {"VIEW": "window"} and big.title().endswith(": 詳細"),
              big.title())
        check("親が操作を止めていても押せる", form_root.grab_current() is big)
        check("同じ画像を2枚開かない", pictures.open(value, path) is big)
        big.event_generate("<Escape>")
        form_root.update()
        check("Esc で閉じ、操作の受け取りを親へ返す",
              not big.winfo_exists() and form_root.grab_current() is form_root)
        form_root.grab_release()
    finally:
        form_root.destroy()

    print("[書き込み]")
    target = os.path.join(tmp, "deep", "written.json")
    check("親フォルダごと作って書ける", modtool.write_json(root, target, {"a": 1}, indent=2))
    with io.open(target, encoding="utf-8") as fh:
        check("読み返せる", json.load(fh) == {"a": 1})
    check("tmp を残さない", not os.path.exists(target + ".tmp"))
    check("read_json で読み返せる", modtool.read_json(target) == {"a": 1})
    check("無いファイルは空の辞書", modtool.read_json(os.path.join(tmp, "none.json")) == {})
    broken = os.path.join(tmp, "broken.json")
    with io.open(broken, "w", encoding="utf-8") as fh:
        fh.write("{not json")
    listed = os.path.join(tmp, "listed.json")
    with io.open(listed, "w", encoding="utf-8") as fh:
        fh.write("[1, 2]")
    check("壊れたファイルも辞書でないものも空の辞書",
          modtool.read_json(broken) == {} and modtool.read_json(listed) == {})

    print("[窓の記憶]")
    import tkinter as tk
    window = tk.Tk()
    window.geometry("800x600+50+60")
    window.update_idletasks()
    check("覚えが無ければ空", modtool.load_window(root, first) == {})
    modtool.save_window(root, first, window)
    entry = modtool.load_window(root, first)
    check("素の窓はその寸法で残る",
          entry.get("geometry", "").startswith("800x600") and entry.get("maximized") is False, entry)
    # ---- ドリフトで壊れていた道: 最大化中の geometry() は画面いっぱいの寸法を返す。
    #      そのまま残すと、次に開いて「元に戻す」を押したときの大きさが壊れる。
    window.state("zoomed")
    window.update_idletasks()
    zoomed_geometry = window.geometry()
    modtool.save_window(root, first, window)
    entry = modtool.load_window(root, first)
    check("最大化を覚える", entry.get("maximized") is True, entry)
    check("最大化中でも残るのは元の寸法（画面いっぱいの値ではない）",
          entry.get("geometry", "").startswith("800x600")
          and not entry.get("geometry", "").startswith(zoomed_geometry.split("+")[0]),
          (entry.get("geometry"), zoomed_geometry))
    # 閉じる前に寸法を残し、その後の未保存の確認で取り消されることがある。
    # 最大化が解けたまま残らないこと。
    check("寸法を取った後は最大化に戻っている", window.state() == "zoomed", window.state())
    cfg = gui_json(root)
    check("他の覚えごとを落とさない",
          cfg.get("game_path") == "X:/games/instantale.exe"
          and cfg.get("window") == {"geometry": "1000x700"}, cfg)
    modtool.save_window(root, second, window)
    check("MOD ごとに分かれて残る",
          sorted(gui_json(root)["tool_window"]) == ["801_first_mod", "802_second_mod"],
          sorted(gui_json(root)["tool_window"]))
    window.destroy()
    # 外したモニタの位置（負の座標）が残っていても、画面の外へは開かない。位置を捨てて大きさだけ
    one = (0, 0, 1920, 1080)
    check("画面の外の位置は捨てる",
          modtool.visible_geometry("1030x867+-1105+469", one) == "1030x867"
          and modtool.visible_geometry("900x640+2500+100", one) == "900x640"
          and modtool.visible_geometry("900x640+100+1070", one) == "900x640")
    two = (-1920, 0, 3840, 1080)
    check("画面の中（2枚目のモニタを含む）はそのまま",
          modtool.visible_geometry("1030x867+-1105+469", two) == "1030x867+-1105+469"
          and modtool.visible_geometry("900x640+100+50", one) == "900x640+100+50")
    real_screen, modtool.virtual_screen = modtool.virtual_screen, lambda: None
    try:
        check("壊れた値と画面の分からないときはそのまま",
              modtool.visible_geometry("zoomed", one) == "zoomed"
              and modtool.visible_geometry("900x640+-5000+0") == "900x640+-5000+0")
    finally:
        modtool.virtual_screen = real_screen

    print("[壊れた gui.json]")
    with io.open(os.path.join(root, "settings", "gui.json"), "w", encoding="utf-8") as fh:
        fh.write("{ not json")
    check("読めなければ空を返す（例外にしない）", modtool.load_window(root, first) == {})
    check("locate も倒れない", modtool.locate(first)[0] == root)
    # ----------------------------------------------------------------- 書いた先
    # 保存の後に出す一行は、**実際に書いた先だけ**を並べる。
    # 一括設定だけ直したのに世界の控えのパスが出ると、その世界を保存したように読める
    # （実機で踏んだ）。
    print("[書いた先]")
    decls = {"A": {"default": 1}, "B": {"default": "x"}}
    shared_path, world_path = r"settings" + chr(92) + "mod_settings.json", \
        r"state" + chr(92) + "mod" + chr(92) + "世界.json"

    def targets(was_shared, was_world, now_shared, now_world, world=world_path):
        return modtool.saved_paths(
            decls, {"shared": was_shared, "world": was_world},
            {"shared": now_shared, "world": now_world}, shared_path, world)

    check("一括設定だけ変えたら一括設定だけ",
          targets({"A": 1}, {"A": 1}, {"A": 2}, {"A": 2}) == [shared_path],
          targets({"A": 1}, {"A": 1}, {"A": 2}, {"A": 2}))
    check("個別だけ変えたら控えだけ",
          targets({"A": 1}, {"A": 1}, {"A": 1}, {"A": 5}) == [world_path],
          targets({"A": 1}, {"A": 1}, {"A": 1}, {"A": 5}))
    check("両方変えたら両方",
          targets({"A": 1}, {"A": 5}, {"A": 2}, {"A": 9}) == [shared_path, world_path],
          targets({"A": 1}, {"A": 5}, {"A": 2}, {"A": 9}))
    check("何も変えなければ空", targets({"A": 1}, {"A": 1}, {"A": 1}, {"A": 1}) == [])
    check("世界が無ければ一括設定だけを見る",
          targets({"A": 1}, {"A": 1}, {"A": 2}, {"A": 2}, world="") == [shared_path])
    # 控えは差分なので、入力欄が同じままでも一括設定を動かすと中身が変わる。
    gone = targets({"A": 1}, {"A": 5}, {"A": 5}, {"A": 5})
    check("一括設定が個別に追いついたら控えは消える（その旨を出す）",
          len(gone) == 2 and gone[0] == shared_path
          and gone[1].startswith(world_path) and "削除" in gone[1], gone)
    born = targets({"A": 1}, {"A": 1}, {"A": 2}, {"A": 1})
    check("一括設定だけ動かして差が生まれたら控えも書く",
          born == [shared_path, world_path], born)
    check("宣言に無い項目は差分に数えない",
          modtool.world_record(decls, {"A": 1}, {"A": 1, "Z": 9}) == {},
          modtool.world_record(decls, {"A": 1}, {"A": 1, "Z": 9}))

    # ---- 試聴（音は出さない。鳴らす前に断る道と、何も鳴っていないときの道だけ）
    preview = modtool.Preview()
    reason = preview.play(os.path.join(tmp, "none.mp3"))
    check("無い曲は理由を返して鳴らさない", reason and not preview.path, (reason, preview.path))
    check("鳴っていなければ playing は False", preview.playing() is False)
    preview.stop()
    check("鳴っていなくても stop は倒れない", preview.path == "")

    # ------------------------------------------------------------ 言語
    # gui.py から開いた道具は IML_LANG を継ぐ。そのときも手本どおりの import が通ること。
    # このプロセスは runtime\ を sys.path に載せているので、載っていない別のプロセスで確かめる。
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1]); import modtool; "
        "print(modtool.use_game_language(sys.argv[2])); "
        "from instantale_modloader import i18n; print('imported')"
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith("IML_") and k != "PYTHONPATH"}
    env["IML_LANG"] = "en"
    done = subprocess.run(
        [sys.executable, "-c", probe, os.path.join(ROOT, "tools"),
         os.path.join(ROOT, "runtime", "mods", "130_currency_unit")],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    check("言語: IML_LANG を継いでもローダを import できる",
          done.returncode == 0 and done.stdout.split() == ["en", "imported"],
          (done.returncode, done.stdout, done.stderr[-300:]))

finally:
    for key in ("IML_ROOT", "IML_STATE_DIR", "IML_GAME_DIR"):
        os.environ.pop(key, None)
    shutil.rmtree(tmp, ignore_errors=True)

print("")
if failures:
    print("{} 件 失敗: {}".format(len(failures), ", ".join(failures)))
    sys.exit(1)
print("全て通った")
