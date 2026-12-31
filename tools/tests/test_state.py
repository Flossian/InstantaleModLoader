# -*- coding: utf-8 -*-
"""`state/` の保存先の決め方と、壊れない書き込みを通す。ゲーム不要。

    python tools/tests/test_state.py

見ているのは2つ。
どちらも**ローダの語彙**で、MOD 側に写すとドリフトする（TECH.md §3.2.3）。

  保存先 … `world_key(app)` と `world_filename(key)`
  周回   … `playthrough_key(app)`（世界×主人公。セーブと同じ寿命のもの用）と、
           世界名だけの控えを周回へ移す `WorldStore.playthrough` / `adopt`
  書込   … `write_json` / `write_text`（隣に書いてから差し替える）

保存先の検査が厚いのは、ここが**複数の MOD にまたがる取り決め**だから。
`301_` は `311_` が書いた `state/npc_profiles/<世界>.json` を読む
― 名前の作り方が1文字でも違えば「相手のデータが無い」ことになる。
以前は MOD ごとに写していて、実際に `312_` がずれた。
"""

import codecs
import json
import os
import shutil
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "runtime"))

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import state as st           # noqa: E402

_FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        _FAILS.append(msg)


class _World(object):
    def __init__(self, name):
        self.name = name


class _App(object):
    """世界名の在り処だけを持つ偽の app。"""

    def __init__(self, world_dict=None, world=None):
        if world_dict is not None:
            self.world_dict = world_dict
        if world is not None:
            self.world = world


def test_world_key():
    print("=== world_key: 世界の見分け方 ===")
    check(st.world_key(_App({"world_data": {"world_name": "灰の街"}})) == "灰の街",
          "world_data の world_name を最優先で読む")
    check(st.world_key(_App({"world_data": {"title": "題名だけ"}})) == "題名だけ",
          "world_name が無ければ name / title の順に落ちる")
    # セーブ側を先に見るのは、ロード直後に
    # app.world がまだ組み上がっていない場合があるため。
    check(st.world_key(_App({"world_data": {"world_name": "セーブ側"}},
                            _World("実行時側"))) == "セーブ側",
          "両方あればセーブ側を採る")
    check(st.world_key(_App(world=_World("実行時の名"))) == "実行時の名",
          "セーブ側が読めなければ app.world.name を使う")
    check(st.world_key(_App()) == st.UNKNOWN_WORLD,
          "どこからも読めなければ既定の鍵に倒す")
    check(st.world_key(_App({"world_data": {"world_name": ""}})) == st.UNKNOWN_WORLD,
          "空文字は「読めた」に数えない")


def test_playthrough_key():
    """周回の鍵は 世界×主人公。主人公が死んで同じ世界で作り直したとき、
    前の主人公の建物や契約を新しい主人公に引き継がないため。"""
    print("=== playthrough_key: 世界×主人公 ===")
    sep = st.PLAYTHROUGH_SEP
    save = {"world_data": {"name": "灰の街"}, "player_data": {"name": "ミツバ"}}
    check(st.playthrough_key_of_dict(save) == "灰の街" + sep + "ミツバ",
          "セーブの辞書から 世界×主人公")
    check(st.playthrough_key_of_dict({"world_data": {"name": "灰の街"}}) == "灰の街",
          "主人公の名が無ければ世界名だけ（前と同じファイル）")
    check(st.playthrough_key_of_dict({"player_data": {"name": "ミツバ"}}, "x") == "x",
          "世界名が読めなければ fallback")
    check(st.playthrough_key_of_dict({"world_data": {"name": "灰の街"},
                                      "player_data": {"name": "  "}}) == "灰の街",
          "空白だけの名は無いのと同じ")
    app = _App({"world_data": {"world_name": "灰の街"}})
    app.save_data_dict = save
    app.player = _World("ムツハ")          # 実行時の主人公（名だけ要る）
    check(st.playthrough_key(app) == "灰の街" + sep + "ミツバ",
          "app ではセーブの辞書の名を先に見る")
    app.save_data_dict = {"world_data": {"name": "灰の街"}}
    check(st.playthrough_key(app) == "灰の街" + sep + "ムツハ",
          "辞書に無ければ実行時の player.name")
    check(st.playthrough_key(_App()) == st.UNKNOWN_WORLD,
          "世界名が読めなければ既定の鍵（名は付けない）")
    check(st.world_filename("灰の街" + sep + "ミツバ") == "灰の街" + sep + "ミツバ.json",
          "区切りの文字はファイル名にそのまま使える（印が付かない）")


def test_other_save():
    """待つ間に別のセーブか同じセーブを読み込んだことが分かるか。"""
    print()
    print("=== other_save: 待つ間の読み込み ===")
    app = _App(world=_World("灰の街"))
    changed = st.other_save(app)
    check(changed() is None, "読み込みが無ければ None")
    app.world = _World("灰の街")
    check(bool(changed()), "同じ世界を開き直しても理由が返る")
    changed = st.other_save(app)
    app.world = _World("砂の港")
    check("another" in str(changed()), "別の世界を開けば、別のセーブだと分かる")


def test_world_filename_is_stable():
    """**同じ鍵からは必ず同じ名前。** 複数の MOD が同じファイルを指すため。"""
    print("=== world_filename: 同じ鍵からは同じ名前 ===")
    check(st.world_filename("灰の街") == st.world_filename("灰の街"),
          "同じ鍵からは同じ名前")
    check(st.world_filename(" 灰の街 ") == st.world_filename(" 灰の街 "),
          "均される鍵でも毎回同じ（印は鍵から作る。hash() は使わない）")
    check(st.world_filename("灰の街", ".jsonl").endswith(".jsonl"),
          "拡張子は呼ぶ側が決める（122_ は1行1レコードなので .jsonl）")

    print("=== world_filename: 使えない名前を直す ===")
    check(st.world_filename("斜線_入り") == "斜線_入り.json",
          "そのまま使える名前は触らない")
    check(st.world_filename("末尾ドット.").startswith("末尾ドット"),
          "末尾の . を落とす（Windows が黙って切るため）")
    check(st.world_filename("末尾空白 ").startswith("末尾空白"),
          "末尾の空白も落とす")
    for bad in ("", ".", ".."):
        made = st.world_filename(bad)
        check(made.endswith(".json") and made != ".json",
              "ファイル名にできない鍵でも名前になる: {!r} -> {!r}".format(bad, made))
    long_name = st.world_filename("あ" * 300)
    check(len(long_name) - len(".json") <= st.MAX_STEM,
          "長すぎる鍵は上限に収める: {}".format(len(long_name) - len(".json")))

    print("=== world_filename: 予約デバイス名 ===")
    # 不正な文字が1つも無いのに作れない別種。
    # 素通しすると open() が失敗し、広い except に吸われて控えが黙って空に倒れる（知識は
    # 110_ から）。
    for reserved in ("CON", "nul", "COM3", "LPT9"):
        made = st.world_filename(reserved)
        stem = made.split(".")[0]
        check(stem.upper() not in st.RESERVED,
              "予約名をそのまま使わない: {!r} -> {!r}".format(reserved, made))
        check(reserved in made,
              "予約名でも元の名前が読み取れる: {!r}".format(made))
    check(st.world_filename("CONTAINER") == "CONTAINER.json",
          "予約名で始まるだけの名前は触らない")
    # Windows は拡張子が付いても予約名として扱う（`CON.foo.json` は作れない）。
    # 語幹全体で見ると素通りする。コンソールの `CONIN$` / `CONOUT$` も同じ。
    for reserved in ("CON.foo", "nul.x", "Aux .txt", "CONIN$", "conout$", "COM1.a.b"):
        made = st.world_filename(reserved)
        head = made.split(".")[0].rstrip(" ").upper()
        check(head not in st.RESERVED,
              "拡張子付き・コンソールの予約名もそのまま使わない: {!r} -> {!r}".format(
                  reserved, made))
    check({"CONIN$", "CONOUT$"} <= st.RESERVED, "コンソールの予約名も表に在る")
    check(st.world_filename("CONTAINER.foo") == "CONTAINER.foo.json",
          "予約名で始まるだけなら拡張子付きでも触らない")


def test_world_filename_is_injective():
    """**違う鍵からは違う名前。** 別の世界の控えを自分のものとして読まないため。

    使える文字に均すだけでは単射にならない。
    均した結果が元と違うときだけ、鍵そのものから作った印を後ろに付けて分ける。
    """
    print("=== world_filename: 違う鍵は必ず違う名前 ===")
    pairs = [
        ("a/b", "a\\b", "区切り文字が違うだけの2つ"),
        ("CON", "_CON", "予約名を避けた印と、実在する同じ名前"),
        ("あ" * 130 + "X", "あ" * 130 + "Y", "先頭が同じで上限を超える2つ"),
        (" 灰の街", "灰の街 ", "前後の空白の位置だけが違う2つ"),
        ("灰の街", " 灰の街", "空白の有無だけが違う2つ"),
    ]
    for left, right, label in pairs:
        check(st.world_filename(left) != st.world_filename(right),
              "{}が同じファイルに落ちない".format(label))

    # 総当たりでも重ならないこと（取りこぼしの網）。
    keys = ["灰の街", " 灰の街", "灰の街 ", "灰/の街", "灰\\の街", "灰:の街",
            "CON", "_CON", "con", "NUL", "", ".", "..", "_",
            "CON.foo", "_CON.foo", "CONIN$", "_CONIN$",
            "あ" * 130 + "X", "あ" * 130 + "Y", "A" * 200, "A" * 201]
    made = [st.world_filename(k) for k in keys]
    dupes = {n for n in made if made.count(n) > 1}
    check(not dupes, "重なった名前: {}".format(sorted(dupes)))


def test_plain_names_keep_their_file():
    """普通の世界名には印が付かない。**置き場所を分ける前のファイルを引くため。**"""
    print("=== world_filename: 普通の名前は印が付かない ===")
    for name in ("灰の街", "Ashfall", "世界F", "灰の街_東", "第2世界",
                 "Ash Fall", "世界(2)"):
        made = st.world_filename(name)
        check(made == name + ".json",
              "印が付かない: {!r} -> {!r}".format(name, made))


def test_safe_writes():
    print("=== 壊れない書き方（write_json / write_text） ===")
    sandbox = tempfile.mkdtemp(prefix="instantale_state_")
    try:
        ctx = ml.ModContext(os.path.join(sandbox, "out"),
                            os.path.join(_ROOT, "runtime"),
                            os.path.join(sandbox, "state"))
        target = ctx.state_path("atomic.json")
        check(ctx.write_json(target, {"a": 1}) is True, "書けたら True を返す")
        with open(target, encoding="utf-8") as fh:
            check(json.load(fh) == {"a": 1}, "書いた内容がそのまま読める")

        # 素直に書けない値でも default=str が文字列にして通す。
        # **書けないより、文字列になってでも残る方がよい**という判断なので、
        # 成功が正しい。
        check(ctx.write_json(target, {"odd": {1, 2}}) is True,
              "JSON にできない値も文字列にして書く（default=str）")

        # 循環参照は default でも救えない。
        # 直列化の時点で失敗し、書き込みまで到達しない ＝ 本体は無傷のまま。
        loop = {}
        loop["self"] = loop
        before = open(target, encoding="utf-8").read()
        check(ctx.write_json(target, loop) is False,
              "書けなければ False を返す（例外を投げない）")
        check(open(target, encoding="utf-8").read() == before,
              "失敗しても元のファイルは無傷（切り詰められていない）")
        check(not os.path.exists(target + ml.TEMP_SUFFIX), "書きかけの .tmp を残さない")

        # 置き換えであって追記ではない。
        ctx.write_json(target, {"long": "x" * 200})
        ctx.write_json(target, {"s": 1})
        with open(target, encoding="utf-8") as fh:
            check(json.load(fh) == {"s": 1}, "短い内容で上書きしても前の内容が残らない")

        # **いちばん危ない窓**: 仮ファイルは書けたのに差し替えで落ちる場合。
        # ここで本体が壊れると、隣に書く意味そのものが無くなる。
        ctx.write_json(target, {"keep": "me"})
        kept = open(target, encoding="utf-8").read()
        saved_replace = ml.os.replace
        ml.os.replace = lambda src, dst: (_ for _ in ()).throw(OSError("差し替え失敗"))
        try:
            check(ctx.write_json(target, {"lost": 1}) is False,
                  "差し替えに失敗したら False")
        finally:
            ml.os.replace = saved_replace
        check(open(target, encoding="utf-8").read() == kept,
              "差し替えに失敗しても本体は前のまま")
        check(not os.path.exists(target + ml.TEMP_SUFFIX),
              "差し替えに失敗しても書きかけを片付ける")

        # JSON 文書1つではない記録（1行1レコード）は write_text 側。
        lines = ctx.state_path("lines.jsonl")
        check(ctx.write_text(lines, '{"a":1}\n{"a":2}\n') is True,
              "write_text も書けたら True")
        with open(lines, encoding="utf-8") as fh:
            check(len(fh.read().splitlines()) == 2, "1行1レコードで書ける")

        # 親フォルダが無くても自分で作る（呼び出し側に makedirs を強いない）。
        nested = os.path.join(sandbox, "state", "deep", "er", "n.json")
        check(ml.write_json(nested, {"n": 1}) and os.path.isfile(nested),
              "親フォルダが無ければ作ってから書く")

        # 同じ path へ2本が同時に書く（`write_status` は boot・見張り・MOD から呼ばれる）。
        # 一時ファイルの名前が固定だと、片方が切り詰めている最中の中身を
        # もう片方が差し替えで正本に入れる。
        import threading
        shared = ctx.state_path("shared.json")
        bodies = [{"who": who, "pad": who * 20000} for who in ("a", "b")]
        results = []

        def hammer(body):
            for _ in range(40):
                results.append(ml.write_json(shared, body))

        threads = [threading.Thread(target=hammer, args=(body,)) for body in bodies]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        with open(shared, encoding="utf-8") as fh:
            final = json.load(fh)
        check(final in bodies, "同時に書いても正本はどちらか一方の完全な中身")
        leftovers = [name for name in os.listdir(os.path.dirname(shared))
                     if name.endswith(ml.TEMP_SUFFIX)]
        check(not leftovers, "書きかけを残さない: {}".format(leftovers))
        # Windows では読み手が正本を開いている間、差し替えが一時的に拒まれる。
        # 失敗して 1 回で諦めると (False)、控えの更新が黙って1回落ちる。
        # 押し合いの中でも、拒まれたのは差し替えを数回やり直して通す。
        refused = results.count(False)
        check(refused == 0, "押し合っても差し替えを諦めない（False {} 回）".format(refused))

        denied = [2]
        real_replace = ml.os.replace

        def flaky_replace(src, dst):
            if denied[0]:
                denied[0] -= 1
                raise PermissionError("読み手が開いている")
            return real_replace(src, dst)

        ml.os.replace = flaky_replace
        try:
            check(ml.write_json(shared, {"after": "retry"}) is True,
                  "PermissionError は短くやり直して書き切る")
        finally:
            ml.os.replace = real_replace
        with open(shared, encoding="utf-8") as fh:
            check(json.load(fh) == {"after": "retry"}, "やり直した中身が正本に入る")
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def test_store_survives_reload():
    """注入し直すと state モジュールが読み直され、前の世代の控えは**古い型**の実体になる。"""
    print("=== SysWorldStore: 読み直しをまたいで控えを引き継ぐ ===")
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "instantale_state_reloaded", st.__file__)
    older = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(older)
    check(older.WorldStore is not st.WorldStore, "（前提）読み直した型は別物")

    sandbox = tempfile.mkdtemp(prefix="instantale_store_")
    attr = "_instantale_test_reloaded_store"
    try:
        ctx = ml.ModContext(os.path.join(sandbox, "out"),
                            os.path.join(_ROOT, "runtime"),
                            os.path.join(sandbox, "state"))
        kept = older.WorldStore(ctx, "reload_test")
        setattr(sys, attr, kept)
        link = st.SysWorldStore(attr, "reload_test", attr + "_override")
        check(link.bind(ctx) is kept,
              "bind は前の世代の控えを繋ぎ直す（作り直してキャッシュと錠を捨てない）")
        check(getattr(sys, attr) is kept, "sys の控えは差し替わらない")
        check(link.store() is kept, "store() も前の世代の控えを返す（None にしない）")
        setattr(sys, attr, {"not": "a store"})
        check(link.store() is None, "控えでないものは控えとして扱わない")
    finally:
        if hasattr(sys, attr):
            delattr(sys, attr)
        shutil.rmtree(sandbox, ignore_errors=True)


def test_hold():
    """書き込みの保留（`hold`）。書くのは保存が通ったとき、`forget` なら捨てる。"""
    print("=== WorldStore: 書き込みの保留 ===")
    sandbox = tempfile.mkdtemp(prefix="instantale_hold_")
    try:
        ctx = ml.ModContext(os.path.join(sandbox, "out"), os.path.join(_ROOT, "runtime"), os.path.join(sandbox, "state"))
        store, side = st.WorldStore(ctx, "hold_test"), st.WorldStore(ctx, "hold_test", suffix=".side.json")
        reader = st.WorldStore(ctx, "hold_test", own=False)
        app, other = _App(), _App()
        for one, player in ((app, "P"), (other, "Q")):
            one.world_dict = {"world_data": {"name": "W"}}
            one.save_data_dict = {"world_data": {"name": "W"}, "player_data": {"name": player}}
        key = st.playthrough_key(app)
        check(key != st.playthrough_key(other), "（前提）周回の鍵が別")

        def disk():
            return ctx.read_json(store.path(key), None)
        store.save(key, {"n": 1})
        check(disk() == {"n": 1}, "ふだんはすぐ書く")
        check(st.write_held(app) == [], "保留が無ければ何も書かない")
        store.hold(key)
        check(reader.load(key, fresh=True) == {"n": 1}, "保留しただけなら、読む側はファイルの中身")
        store.load(key)["n"] = 2
        check(store.save(key) is True and disk() == {"n": 1}, "保留の間の save はファイルを変えない")
        check(reader.load(key, fresh=True) == {"n": 2} and reader.load(key) == {"n": 2}, "読む側には保留している中身が見える")
        store.load(key)["n"] = 3
        check(reader.load(key, fresh=True) == {"n": 2}, "読む側に見えるのは save した時点の写し")
        store.hold(key)
        check(reader.load(key, fresh=True) == {"n": 2}, "もう一度保留しても、前の写しは残る")
        side.save(key, {"s": 1})
        check(ctx.read_json(side.path(key), None) == {"s": 1}, "別の控えは保留しない")
        store.forget(key)
        check(store.load(key) == {"n": 1} and reader.load(key, fresh=True) == {"n": 1}, "forget で保留ごと捨て、ファイルの中身に戻る")
        store.save(key, {"n": 4})
        check(disk() == {"n": 4}, "捨てた後の save はすぐ書く")
        store.hold(key)
        store.save(key, {"n": 5})
        check(st.write_held(other) == [] and disk() == {"n": 4}, "別の周回の保存では書かない")
        real, ctx.write_json = ctx.write_json, lambda *a, **k: False
        check(st.write_held(app) == [], "書けなければ書いたことにしない")
        ctx.write_json = real
        check(st.write_held(app) == ["hold_test"] and disk() == {"n": 5}, "次の保存でもう一度書く")
        store.save(key, {"n": 6})
        check(disk() == {"n": 6}, "書いた後は、ふだんどおりすぐ書く")
        store.hold(key)
        check(st.write_held(app) == [] and disk() == {"n": 6}, "save の無い保留は、保存で解けるだけ")
        store.save(key, {"n": 7})
        check(disk() == {"n": 7}, "解けている")
        store.hold(key)
        store.save(key, {"n": 8})
        store.forget()
        check(store.load(key) == {"n": 7} and st.write_held(app) == [], "全部忘れても保留を捨てる")
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def test_adopt_world_file():
    """世界名だけの控えを、周回の鍵へ切り替えた MOD が見つけたときの移し方。"""
    print("=== WorldStore.playthrough: 世界名だけの控えを周回へ移す ===")
    sep = st.PLAYTHROUGH_SEP
    sandbox = tempfile.mkdtemp(prefix="instantale_adopt_")
    try:
        ctx = ml.ModContext(os.path.join(sandbox, "out"),
                            os.path.join(_ROOT, "runtime"),
                            os.path.join(sandbox, "state"))
        logged = []

        def fresh_store():
            return st.WorldStore(ctx, "adopt_test", write=logged.append)

        def app_of_world(world, player):
            app = _App({"world_data": {"world_name": world}})
            app.save_data_dict = {"world_data": {"name": world},
                                  "player_data": {"name": player}}
            return app

        def app_of(player):
            return app_of_world("灰の街", player)

        def exists(key):
            return os.path.exists(fresh_store().path(key))

        old = fresh_store()
        old.load("灰の街")["7"] = {"stays": 3}
        old.save("灰の街")

        worlds = fresh_store()
        key = worlds.playthrough(app_of("ミツバ"))
        check(key == "灰の街" + sep + "ミツバ", "鍵は 世界×主人公")
        check(worlds.load(key) == {"7": {"stays": 3}},
              "世界名だけの控えは、見つけた時点で遊んでいる主人公のものとして移る")
        check(not exists("灰の街"), "移した後、世界名だけのファイルは消える")
        check(any("移した" in line for line in logged), "移したことをログに残す")

        worlds = fresh_store()
        other = worlds.playthrough(app_of("ムツハ"))
        check(worlds.load(other) == {}, "同じ世界で作り直した次の主人公には渡らない")

        old = fresh_store()
        old.load("灰の街")["9"] = {"stays": 1}
        old.save("灰の街")
        worlds = fresh_store()
        worlds.playthrough(app_of("ミツバ"))
        check(worlds.load(key) == {"7": {"stays": 3}} and exists("灰の街"),
              "周回のファイルが既に在れば移さない（世界名のファイルも触らない）")

        worlds = fresh_store()
        logged[:] = []
        save = {"world_data": {"name": "灰の街"}, "player_data": {"name": "ナナセ"}}
        loading = app_of("ミツバ")      # World.__init__ の中では app がまだ前の周回
        got = worlds.playthrough(loading, save)
        check(got == "灰の街" + sep + "ナナセ" and worlds.load(got) == {} and exists("灰の街"),
              "別の主人公の周回（灰の街×ミツバ）が在る世界では、世界名だけの控えを移さない")
        check(any("移さなかった" in line and "灰の街" + sep + "ミツバ" in line for line in logged),
              "移さなかったことと、見つけた周回をログに残す")

        old = fresh_store()
        old.save("砂の港", {"3": {"stays": 2}})
        worlds = fresh_store()
        save = {"world_data": {"name": "砂の港"}, "player_data": {"name": "ナナセ"}}
        got = worlds.playthrough(app_of("ミツバ"), save)
        check(got == "砂の港" + sep + "ナナセ" and worlds.load(got) == {"3": {"stays": 2}},
              "セーブの辞書を渡せば、そちらの主人公へ移す")

        other_mod = os.path.join(sandbox, "state", "other_mod")
        os.makedirs(other_mod)
        with open(os.path.join(other_mod, "岩の里" + sep + "ムツハ.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        old = fresh_store()
        old.save("岩の里", {"1": {"stays": 1}})
        worlds = fresh_store()
        got = worlds.playthrough(app_of_world("岩の里", "ミツバ"))
        check(worlds.load(got) == {} and exists("岩の里"),
              "別の MOD の控えでも、別の主人公の周回が在れば移さない")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "岩の里" + sep + "ミツバ")
              == ["岩の里" + sep + "ムツハ"], "other_playthroughs は別の主人公の周回の語幹を返す")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "岩の里" + sep + "ムツハ") == [],
              "自分の周回は数えない")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "岩の里") == [],
              "鍵が世界名だけなら空")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "岩" + sep + "ミツバ") == [],
              "世界名の頭が同じだけの別の世界は数えない")
        # 末尾に空白のある世界名・長い世界名でも、ファイル名と同じ作りの頭で引く
        for odd_world in ("末尾空白の里 ", "長" * 115):
            odd_key = odd_world + sep + "イチ"
            with open(os.path.join(other_mod, st.world_filename(odd_key)), "w", encoding="utf-8") as f:
                f.write("{}")
            check(st.other_playthroughs(os.path.join(sandbox, "state"), odd_world + sep + "ニノ")
                  == [st.world_filename(odd_key, "")],
                  "別の主人公の周回を見つける: {!r}".format(odd_world[:8]))
            os.remove(os.path.join(other_mod, st.world_filename(odd_key)))
        side = os.path.join(sandbox, "state", "side_files")
        os.makedirs(side, exist_ok=True)
        for suffix in (".cast.json", ".reroll.json"):
            with open(os.path.join(side, "岩の里" + sep + "ミツバ" + suffix), "w",
                      encoding="utf-8") as handle:
                handle.write("{}")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "岩の里" + sep + "ミツバ")
              == ["岩の里" + sep + "ムツハ"],
              "同じ周回の副ファイル（.cast.json / .reroll.json）は別の主人公と読まない")
        # 主人公の名前の `.` を副ファイルの区切りと読まない
        for name in ("Al.json", "Al.place", "Al.json.bak", "Al.cast.json", "Al.notes.json", "Al.Bob.json", "Al.Bob.place"):
            with open(os.path.join(side, "点の里" + sep + name), "w", encoding="utf-8") as handle:
                handle.write("{}")
        st.WorldStore(ctx, "side_files", suffix=".notes.json")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "点の里" + sep + "Al")
              == ["点の里" + sep + "Al.Bob"],
              "名前が `Al.Bob` の主人公を、`Al` の副ファイルと読まない")
        check(st.other_playthroughs(os.path.join(sandbox, "state"), "点の里" + sep + "Al.Bob")
              == ["点の里" + sep + "Al", "点の里" + sep + "Al.cast", "点の里" + sep + "Al.json",
                  "点の里" + sep + "Al.notes"],
              "`Al.Bob` から見た `Al` は別の主人公")

        old = fresh_store()
        old.save("灰の街", {})
        worlds = fresh_store()
        empty = worlds.playthrough(app_of("ヤツカ"))
        check(worlds.load(empty) == {} and not exists(empty) and exists("灰の街"),
              "空の控えは移さない")

        worlds = fresh_store()
        nameless = _App({"world_data": {"world_name": "灰の街"}})
        check(worlds.playthrough(nameless) == "灰の街",
              "主人公の名が読めなければ鍵は世界名のまま（移しようがない）")

        old = fresh_store()
        old.save("霧の谷", {"x": 1})
        reader = st.WorldStore(ctx, "adopt_test", own=False)
        check(not reader.adopt("霧の谷" + sep + "ミツバ", "霧の谷") and exists("霧の谷"),
              "読むだけの控え（own=False）は移さない")

        worlds = fresh_store()
        check(worlds.adopt("霧の谷" + sep + "ミツバ", "霧の谷"), "（前提）1度目は移す")
        old = fresh_store()
        old.save("霧の谷", {"y": 2})
        check(not worlds.adopt("霧の谷" + sep + "ミツバ", "霧の谷") and exists("霧の谷"),
              "同じ鍵を確かめるのはプロセスで1度だけ")

        # どちらの控えもまだ無い間は「確かめた」にしない（後から現れた世界名だけの控えも移す）。
        worlds = fresh_store()
        check(not worlds.adopt("星の丘" + sep + "ミツバ", "星の丘"), "（前提）どちらも無ければ移さない")
        old = fresh_store()
        old.save("星の丘", {"z": 3})
        check(worlds.adopt("星の丘" + sep + "ミツバ", "星の丘") and not exists("星の丘"),
              "どちらも無かった鍵は、後から現れた世界名だけの控えを移す")
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def test_retire_world():
    """新しい主人公を始めたときの退避（`retire_world` / `retire_entries` / 退避済みの周回の数え方）。"""
    print("=== retire_world: 新しい主人公を始めたら、その世界の前の周回を退避する ===")
    sep = st.PLAYTHROUGH_SEP
    sandbox = tempfile.mkdtemp(prefix="instantale_retire_")
    try:
        state_dir = os.path.join(sandbox, "state")
        ctx = ml.ModContext(os.path.join(sandbox, "out"),
                            os.path.join(_ROOT, "runtime"), state_dir)

        def put(rel, data="{}"):
            path = os.path.join(state_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(data)

        def there(rel):
            return os.path.exists(os.path.join(state_dir, *rel.split("/")))

        put("marks/灰の街" + sep + "ミツバ.json", '{"105": {"generated": true}}')
        put("marks/灰の街" + sep + "ムツハ.json")                 # 別の名の前の主人公
        put("marks/灰の街" + sep + "ミツバ.cast.json")            # 同じ周回の副ファイル
        put("marks/灰の街.json")                                  # 宣言の無いフォルダの世界名だけ
        put("memory/灰の街.json", '{"7": {"profile": "x"}}')      # 宣言したフォルダの世界名だけ
        put("memory/灰の街.jsonl")
        put("memory/灰の街.b.json")                               # 別の世界「灰の街.b」
        put("memory/灰の街ほか.json")                             # 頭が同じだけの別の世界
        put("settings_dir/灰の街.json")                           # 世界ごとの設定（宣言なし）
        put("musics/place/灰の街.json")                           # 入れ子の宣言
        put("marks/砂の港" + sep + "ミツバ.json")                 # 別の世界

        store = st.WorldStore(ctx, "marks")
        key = "灰の街" + sep + "ミツバ"
        check(store.load(key) == {"105": {"generated": True}}, "（前提）控えを読んで覚えている")
        side = st.WorldStore(ctx, "marks", suffix=".cast.json")
        check(side.load(key) == {} and side.save(key, {"1": 1}), "（前提）同じフォルダの、拡張子の違う控えも覚えている")
        latest = st.owner_of("marks")
        logged = []
        moved = st.retire_world(state_dir, "灰の街", dirs=["memory", "musics/place"],
                                write=logged.append, now="20260101-000000")
        check(sorted(moved) == sorted([
            "marks/灰の街" + sep + "ミツバ.json", "marks/灰の街" + sep + "ムツハ.json",
            "marks/灰の街" + sep + "ミツバ.cast.json", "memory/灰の街.json",
            "memory/灰の街.jsonl", "musics/place/灰の街.json"]),
            "名前を問わず周回のファイルと、宣言したフォルダの世界名だけのファイルを移す: {}".format(moved))
        check(there("_retired/灰の街/20260101-000000/marks/灰の街" + sep + "ミツバ.json")
              and there("_retired/灰の街/20260101-000000/memory/灰の街.json"),
              "消さずに _retired/<世界>/<日時>/<元の相対パス> へ移す")
        check(there("marks/灰の街.json") and there("settings_dir/灰の街.json"),
              "宣言の無いフォルダの世界名だけのファイル（設定）は移さない")
        check(there("memory/灰の街.b.json") and there("memory/灰の街ほか.json"),
              "名前の頭が同じだけの別の世界のファイルは移さない")
        check(there("marks/砂の港" + sep + "ミツバ.json"), "別の世界のファイルは移さない")
        check(store.cached(key) is None and store.load(key) == {},
              "控えのキャッシュを捨て、同じ鍵を読み直すと空になる")
        check(side.cached(key) is None and side.load(key) == {}, "同じフォルダの控えは、拡張子が違っても全部捨てる")
        check(latest is side, "owner_of は、そのフォルダで後に作った控えを返す（前と同じ）")
        check(any("退避した" in line for line in logged), "退避したことをログに残す")

        check(st.other_playthroughs(state_dir, key) == ["_retired/灰の街/20260101-000000"],
              "退避した前の周回も、別の周回として数える（世界名だけの控えが新しい主人公へ移らない）")
        adopter = st.WorldStore(ctx, "marks", write=logged.append)
        check(not adopter.adopt(key, "灰の街") and there("marks/灰の街.json"),
              "退避の後に残った世界名だけの控えは、同じ名前の新しい主人公へ移らない")

        put("marks/灰の街" + sep + "ミツバ.json")
        again = st.retire_world(state_dir, "灰の街", dirs=[], now="20260101-000000")
        check(again == ["marks/灰の街" + sep + "ミツバ.json"]
              and there("_retired/灰の街/20260101-000000-2/marks/灰の街" + sep + "ミツバ.json"),
              "同じ秒にもう一度退避しても上書きしない（-2 を付ける）")
        check(st.retire_world(state_dir, "灰の街", dirs=[]) == [], "移すものが無ければ何もしない")
        check(st.retire_world(state_dir, st.UNKNOWN_WORLD) == [] and st.retire_world(state_dir, "") == [],
              "世界名が読めなければ何もしない")

        path = st.retire_entries(state_dir, "灰の街", "quest_clients.json",
                                 {key: {"3": {"npc_id": "7"}}}, now="20260101-000000")
        check(path is not None and os.path.isfile(path)
              and os.path.dirname(path) == os.path.join(state_dir, "_retired", "灰の街", "20260101-000000"),
              "1つのファイルの中の分は、同じ秒の退避のフォルダへ書き残す")
        with open(path, encoding="utf-8") as handle:
            check(json.load(handle) == {key: {"3": {"npc_id": "7"}}}, "書き残した中身が読める")
        second = st.retire_entries(state_dir, "灰の街", "quest_clients.json", {}, now="20260101-000000")
        check(second is not None and second != path, "同じ名前がもう在れば別の名で残す")

        check(st.key_in_world("灰の街", "灰の街") and st.key_in_world(key, "灰の街")
              and not st.key_in_world("灰の街ほか" + sep + "ミツバ", "灰の街")
              and not st.key_in_world(None, "灰の街"),
              "key_in_world は世界名だけの鍵とその世界の周回の鍵だけを拾う")
        check("modnpc" in st.declare_save_dirs(["memory", "/musics/place/", 3]) and
              "musics/place" in st.save_dirs() and "memory" in st.save_dirs(),
              "declare_save_dirs はローダの分を常に足し、区切りを均す")
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def test_new_game_key():
    """新しい主人公を始めている最中（`start_game` の中）の周回の鍵。"""
    print("=== new_game_player: start_game の間は作成画面の名前で周回の鍵を作る ===")
    sep = st.PLAYTHROUGH_SEP
    skeleton = {"world_data": {"world_name": "灰の街"}}          # 骨格から組んだセーブ（主人公の名前が無い）
    old = _App({"world_data": {"world_name": "砂の港"}})        # ゲームを閉じずに作り直すと前の周回のまま
    old.save_data_dict = {"world_data": {"world_name": "砂の港"}, "player_data": {"name": "前の主人公"}}
    try:
        check(st.playthrough_key_of_dict(skeleton) == "灰の街", "（前提）ふだんは名前が無ければ世界名だけ")
        check(not st.note_new_player("ミツバ"), "始めていないときは名前を控えない")
        st.begin_new_game("灰の街")
        check(st.playthrough_key_of_dict(skeleton) == "灰の街",
              "名前を控える前は世界名だけ（作成画面の名前がまだ無い）")
        check(st.note_new_player(" ミツバ "), "始めている最中は名前を控える")
        check(st.playthrough_key_of_dict(skeleton) == "灰の街" + sep + "ミツバ",
              "セーブに名前が無ければ作成画面の名前で鍵を作る")
        check(st.playthrough_key_of_dict({"world_data": {"world_name": "別の街"}}) == "別の街",
              "別の世界のセーブには作成画面の名前を使わない")
        check(st.playthrough_key(old) == "灰の街" + sep + "ミツバ",
              "app の辞書と player が前の周回を指していても、始めている世界と名前で返す")
        sandbox = tempfile.mkdtemp(prefix="instantale_newgame_")
        try:
            ctx = ml.ModContext(os.path.join(sandbox, "out"), os.path.join(_ROOT, "runtime"),
                                os.path.join(sandbox, "state"))
            store = st.WorldStore(ctx, "newgame_test")
            store.save("砂の港", {"x": 1})
            check(not store.adopt("灰の街" + sep + "ミツバ", "砂の港") and store.load("砂の港") == {"x": 1},
                  "別の世界の世界名だけの控えは移さない（鍵は新しい世界、world_key はまだ前の世界）")
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)
    finally:
        st.end_new_game()
    check(st.playthrough_key_of_dict(skeleton) == "灰の街" and st.new_game_player() is None,
          "始め終えたら作成画面の名前を使わない")
    check(st.playthrough_key(old) == "砂の港" + sep + "前の主人公", "始め終えたら app から引く")


def test_world_key_of_dict():
    """**セーブの辞書から**引く入口（`104_` のように app を持たないフック用）。"""
    from instantale_modloader.state import world_key_of_dict

    for key in ("world_name", "name", "title"):
        check(world_key_of_dict({"world_data": {key: "灰の街"}}) == "灰の街",
              "world_data['{}'] から引ける".format(key))
    check(world_key_of_dict({}, "id:1") == "id:1",
          "読めなければ呼び側が決めた fallback")
    check(world_key_of_dict(None, "id:1") == "id:1", "辞書でなくても落ちない")
    check(world_key_of_dict({"world_data": {"name": ""}}, "x") == "x",
          "空文字は名前として採らない")
    # app 経由と辞書経由で**同じ鍵**が出ること（別々に持つとここがずれる）。
    from instantale_modloader.state import world_key

    class App(object):
        world_dict = {"world_data": {"world_name": "澱みの宿場町"}}
        world = None

    check(world_key(App()) == world_key_of_dict(App.world_dict),
          "app 経由と辞書経由で同じ鍵が出る")


def test_read_json_with_bom():
    print("=== 手で直した控え（BOM 付きの UTF-8） ===")
    sandbox = tempfile.mkdtemp(prefix="instantale_state_")
    try:
        ctx = ml.ModContext(os.path.join(sandbox, "out"),
                            os.path.join(_ROOT, "runtime"),
                            os.path.join(sandbox, "state"))
        bom = codecs.BOM_UTF8
        target = ctx.state_path("bom.json")
        with open(target, "wb") as fh:
            fh.write(bom + json.dumps({"name": "勢力"}, ensure_ascii=False).encode("utf-8"))
        # エディタが BOM を付けて保存すると読めず、default から作り直して上書きしていた
        check(ctx.read_json(target, None) == {"name": "勢力"}, "BOM 付きでも読める")
        store = st.WorldStore(ctx, "bomstore")
        with open(store.path("灰の街"), "wb") as fh:
            fh.write(bom + b'{"a": 1}')
        check(store.load("灰の街") == {"a": 1}, "世界ごとの控えも BOM 付きで読める")
        ctx.write_json(target, {"name": "勢力"})
        with open(target, "rb") as fh:
            check(not fh.read().startswith(bom), "書くときは BOM を付けない")
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def main():
    test_world_key()
    test_playthrough_key()
    test_world_key_of_dict()
    test_other_save()
    test_world_filename_is_stable()
    test_world_filename_is_injective()
    test_plain_names_keep_their_file()
    test_safe_writes()
    test_read_json_with_bom()
    test_store_survives_reload()
    test_hold()
    test_adopt_world_file()
    test_retire_world()
    test_new_game_key()
    print()
    if _FAILS:
        print("{} 件失敗: {}".format(len(_FAILS), _FAILS))
        return 1
    print("全て通過")
    return 0


if __name__ == "__main__":
    sys.exit(main())
