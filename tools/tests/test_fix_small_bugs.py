# -*- coding: utf-8 -*-
"""細かい修正のまとめ（`152_fix_small_bugs`）をゲーム抜きで通す。

    python tools/tests/test_fix_small_bugs.py

確認するもの:

  まとめ … 1件ずつ当てる・1つが失敗しても残りは当たる・取り込み済みの修正は当てない
  採番   … 遊んでいる最中のダンジョンで `index['facility']` が進み、次のダンジョンと id が重ならない
           （ゲームは `World.generate_quest_area` でカウンタを進め忘れる。GAME.md §2.28）
  棚     … 売買の画面を開く手前で、前に開いてから生まれた品が棚の 4×6 に入らなければ外す
           （売買の処理の中で組まれた品と、生成の入口の品）。置く順はセーブに残ったゲームの位置と合う
           （ゲームは品を作るとき棚の空きを見ない。GAME.md §2.13.1.6）
  一覧   … 世界の一覧の画面を組む間、世界のデータかセーブが読めない世界を飛ばし、読めなかったファイルを画面に出す。
           画面を組んでいない間の読み込みは元どおり
           （ゲームは読めないファイルが1つあると一覧の画面で落ちる。GAME.md §2.31）
  切り離し … 保存の直前に、世界のデータとセーブが同じ実体で持つ辞書・リストを、世界のデータの側だけ写しに替える。
           採番カウンタと MOD の人物は替えない（ゲームは生成したものを両方に同じ実体で入れる。GAME.md §2.32）

  戻る   … 一覧の画面の「戻る」にだけ不透過の塗りを敷く。塗れなくても画面は開く
  依頼の種類 … ストーリークエストの途中で読み込んだ後に、既定に落ちた種類（`quest_type`）を戻す。街の依頼は触らない
           （ゲームは受けている依頼の種類をセーブに書かない。GAME.md §2.9.1）

移してきた3本の中身は `test_fix_busy_dots_speed.py`・`test_fix_enemy_panel_crash.py`・
`test_fix_injury_after_load.py` が見る。
"""
import importlib.util
import os
import sys
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "152_fix_small_bugs")
PACKAGE = "_small_bugs_under_test"

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  {!r}".format(detail)))
    if not cond:
        failures.append(name)


def load():
    """ローダと同じに、フォルダをパッケージとして読む（入口が `from . import …` で隣を読む）。"""
    spec = importlib.util.spec_from_file_location(
        PACKAGE, os.path.join(MOD_DIR, "fix_small_bugs.py"), submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)
    return module


class FakeCtx(BaseCtx):
    def __init__(self):
        self.hooks = {}
        self.options = {}
        self.lines = []
        self.errors = []
        self.logs = []

    def logger(self, _name, **_options):
        return self.lines.append

    mod_name = "152_fix_small_bugs"

    def wrap(self, target, **options):
        def decorate(fn):
            self.hooks[target] = fn
            self.options[target] = options
            return fn
        return decorate


def area_of(first, count):
    """ゲームが返すエリアの辞書の形。施設の id は `first` からの連番。"""
    return {"size": "dungeon", "nodes": {"9": {"facilities": {
        str(number): {} for number in range(first, first + count)}}}}


class FakeWorld(object):
    """カウンタを読むだけで進めない `World.generate_quest_area`（ゲームの不具合の形）。"""

    def __init__(self, app, sizes):
        self.app = app
        self.sizes = list(sizes)

    def generate_quest_area(self, _quest_value, next_area_id):
        area = area_of(self.app.save_data_dict["index"]["facility"], self.sizes.pop(0))
        self.app.save_data_dict["areas"][next_area_id] = area
        return area


def make_app(counter, areas):
    save = {"areas": dict(areas), "index": {"facility": counter}, "npcs": {}}
    world_dict = {"areas": {}, "index": {"facility": counter}, "npcs": {}}
    return types.SimpleNamespace(save_data_dict=save, world_dict=world_dict, world=None)


def ids_of(area):
    return sorted(int(key) for node in area["nodes"].values() for key in node["facilities"])


#: 実セーブの鍛冶屋の14品（持ち物の順の 幅・高さ と、ゲームが画面を開いたときに置いた位置）。GAME.md §2.13.1.6。
SHELF = [((1, 1), (0, 5)), ((1, 1), (1, 5)), ((2, 2), (2, 4)), ((1, 3), (0, 2)), ((2, 2), (1, 2)),
         ((1, 1), (1, 4)), ((1, 1), (3, 3)), ((1, 1), (3, 2)), ((1, 1), (0, 1)), ((2, 2), (1, 0)),
         ((1, 1), (3, 1)), ((1, 1), (0, 0)), ((1, 4), None), ((1, 1), (3, 0))]


#: 実セーブの鍛冶屋の12品（合計21マス）。ゲームの順では最後の 1×3 が入らないが、並べ方を変えれば全部入る。
#: VERIFICATION.md §3.158。
TIGHT = [(1, 1), (2, 2), (1, 2), (1, 1), (1, 1), (1, 1), (1, 1), (1, 4), (1, 1), (1, 1), (1, 1), (1, 3)]
#: 実セーブの鍛冶屋の13品（合計27マス）。ゲームの順では2品が入らない。3マス外せば24マスにちょうど収まる。
OVER = [(1, 1), (1, 3), (1, 1), (1, 1), (2, 2), (1, 1), (1, 1), (1, 1), (1, 4), (2, 2), (1, 1), (2, 2), (1, 1)]


def ware(name, size, pos=None):
    return types.SimpleNamespace(name=name, width_slots=size[0], height_slots=size[1],
                                 grid_pos=list(pos) if pos else None)


def shelf_checks():
    shelf = sys.modules[PACKAGE + ".shop_shelf"]
    print("[棚]")
    stock = {"k{}".format(n): ware(n, size) for n, (size, _pos) in enumerate(SHELF)}
    got = shelf.misfits(stock, set(stock))
    check("位置の無い14品を置くと、ゲームが置けなかった1品だけが入らない", got == ["k12"], got)
    taken, placed = set(), []
    for size, _pos in SHELF:
        spot = shelf.find_spot(taken, *size)
        placed.append(spot)
        if spot:
            taken |= shelf._cells(spot[0], spot[1], *size)
    check("置く位置がゲームの置いた位置と全部合う", placed == [pos for _size, pos in SHELF],
          [(n, p, pos) for n, (p, (_s, pos)) in enumerate(zip(placed, SHELF)) if p != pos])

    def laid_out(stock, spots):
        """位置が重ならず、棚の中に収まるか。"""
        cells = set()
        for key, (x, y) in spots.items():
            here = shelf._cells(x, y, *shelf._size(stock[key]))
            if here & cells or any(not (0 <= cx < shelf.COLS and 0 <= cy < shelf.ROWS) for cx, cy in here):
                return False
            cells |= here
        return True

    stock = {"t{}".format(n): ware(n, size) for n, size in enumerate(TIGHT)}
    check("ゲームの順では最後の 1×3 が入らない", shelf.misfits(stock, set(stock)) == ["t11"])
    spots, drop = shelf.arrange(stock, set(stock))
    check("並べ方を探すと、21マスの12品が全部入る", not drop and sorted(spots) == sorted(stock) and laid_out(stock, spots),
          (spots, drop))

    stock = {"o{}".format(n): ware(n, size) for n, size in enumerate(OVER)}
    check("ゲームの順では2品が入らない", len(shelf.misfits(stock, set(stock))) == 2)
    spots, drop = shelf.arrange(stock, set(stock))
    check("27マスの棚は1品（3マス）だけ外し、残りは全部入る",
          drop == ["o1"] and sorted(spots) == sorted(set(stock) - {"o1"}) and laid_out(stock, spots), (spots, drop))

    stock = {"k{}".format(n): ware(n, size) for n, (size, _pos) in enumerate(SHELF)}
    spots, drop = shelf.arrange(stock, set(stock))
    check("28マスの棚は、4マスの品のうち持ち物の後ろの1品だけを外す", drop == ["k12"] and laid_out(stock, spots),
          (spots, drop))

    stock = {"t{}".format(n): ware(n, size) for n, size in enumerate(TIGHT[:-1])}
    check("ゲームの順で全部入る棚には位置を書かない", shelf.arrange(stock, set(stock)) == ({}, []))

    stock = {"t{}".format(n): ware(n, size) for n, size in enumerate(TIGHT)}
    spots, drop = shelf.arrange(stock, {"t0"})
    check("印の無い品の位置も探すが、外すのは印の付いた品だけ", not drop and len(spots) == 12, (spots, drop))

    full = {"k{}".format(n): ware(n, (1, 1), (n % 4, n // 4)) for n in range(23)}
    full["old"] = ware("old", (1, 4))
    full["new"] = ware("new", (1, 1))
    check("印の無い品だけでも入らない棚は、位置を書かずゲームの順に任せる",
          shelf.arrange(full, {"new"}) == ({}, []), shelf.arrange(full, {"new"}))

    from instantale_modloader import gates, items, shopping, twin_windows
    gates.reset_all()
    items.reset()
    shopping.reset()
    twin_windows.reset()
    ctx = FakeCtx()
    shelf.apply(ctx)
    enter = ctx.hooks.get(shopping.TARGETS[shopping.ENTER])
    build = ctx.hooks.get(items.TARGETS[items.BUILD])
    open_window = ctx.hooks.get(twin_windows.TARGETS[twin_windows.OPEN])
    maker = ctx.hooks.get(items.TARGETS[items.FROM_ITEM_DATA])
    check("売買の処理・品の組み立て・生成の入口・売買の画面を包む", None not in (enter, build, open_window, maker),
          sorted(ctx.hooks))
    player = types.SimpleNamespace(name="主人公", inventory=types.SimpleNamespace(inventory={}))
    app = types.SimpleNamespace(player=player)
    manager = types.SimpleNamespace(app=app)

    def keeper(stock=None):
        return types.SimpleNamespace(name="店主", inventory=types.SimpleNamespace(inventory=stock or {}))

    def init(item, name, size, obtainer=None):
        item.name, item.width_slots, item.height_slots, item.grid_pos = name, size[0], size[1], None
        item.attributes, item.obtainer = {}, obtainer

    def lay(owner, rows, prefix="w"):
        """ゲームが品を直に組んで店主の持ち物へ入れる（`Item.__init__` を通る）。"""
        for n, size in enumerate(rows):
            item = types.SimpleNamespace()
            build(init, item, "{}{}".format(prefix, n), size, obtainer=owner)
            owner.inventory.inventory["{}{}".format(prefix, n)] = item

    def shop(owner, rows, prefix="w"):
        enter(lambda _self: lay(owner, rows, prefix), manager)

    def show(owner, situation="shop"):
        open_window(lambda *_a, **_k: None, app, owner, player, "店", situation)
        return [item.name for item in owner.inventory.inventory.values()]

    sizes = [size for size, _pos in SHELF]
    owner = keeper()
    shop(owner, sizes)
    check("組んだ直後は外さない（画面を開く前に外す）", len(owner.inventory.inventory) == 14)
    names = show(owner)
    check("売買の処理で組まれた品のうち、入らない品だけを外す", names == ["w{}".format(n) for n in range(14) if n != 12],
          names)
    removed = [line for line in ctx.lines if line.startswith("removed")]
    check("外した品は記録に残る", len(removed) == 1 and "'w12'" in removed[0] and "1x4" in removed[0], ctx.lines)

    owner = keeper()
    shop(owner, TIGHT, prefix="t")
    names = show(owner)
    placed = {key: tuple(item.grid_pos) for key, item in owner.inventory.inventory.items() if item.grid_pos}
    check("並べれば入る棚は外さず、全部の品に位置を書く", len(names) == 12 and len(placed) == 12
          and laid_out(owner.inventory.inventory, placed), (names, placed))
    check("並べ直したことは記録に残る", any(line.startswith("arranged 12 goods") for line in ctx.lines), ctx.lines)

    owner = keeper()
    lay(owner, sizes)
    names = show(owner)
    check("売買の処理の外で組まれた品（セーブの読み込みなど）は外さない", len(names) == 14, names)

    full = {"k{}".format(n): ware(n, (1, 1), (n % 4, n // 4)) for n in range(24)}
    full["old"] = ware("old", (1, 1))
    owner = keeper(full)
    shop(owner, [(1, 1)], prefix="new")
    show(owner)
    check("満杯の棚に作った品は外し、前からあふれていた品は残す",
          "old" in full and "new0" not in full, sorted(full))

    def make(_app, name, _description, _type, _sub, _value, _appearance, _rarity, obtainer):
        key = "m_" + name
        obtainer.inventory.inventory[key] = item = ware(name, (1, 4))
        item.attributes = {}
        return item, key
    owner = keeper({"k{}".format(n): ware(n, (2, 2), (n % 2 * 2, n // 2 * 2)) for n in range(6)})
    maker(make, app, "槍", "", "weapon", "long_weapon", 10, "", "common", owner)
    names = show(owner)
    check("売買の処理の前に生成の入口で足した品（MOD の品）も、入らなければ外す", "槍" not in names and len(names) == 6, names)

    owner = keeper({"k{}".format(n): ware(n, (2, 2), (n % 2 * 2, n // 2 * 2)) for n in range(6)})
    shop(owner, [(1, 1)], prefix="預け")
    names = show(owner, situation="storage")
    check("売買でない2列の画面では外さない", "預け0" in names, names)
    names = show(owner)
    check("印は画面を開くたびに消える（次の売買でも外さない）", "預け0" in names, names)

    owner = keeper({"k{}".format(n): ware(n, (2, 2), (n % 2 * 2, n // 2 * 2)) for n in range(6)})
    try:
        enter(lambda _self: (lay(owner, [(1, 1)], prefix="落"), 1 / 0), manager)
    except ZeroDivisionError:
        pass
    lay(owner, [(1, 1)], prefix="後")
    names = show(owner)
    check("売買の処理が投げても、その後に組まれた品には印を付けない", "後0" in names and "落0" not in names, names)

    gates.reset_all()
    items.reset()
    shopping.reset()
    twin_windows.reset()


def world_list_checks():
    import pathlib
    import tempfile
    listing = sys.modules[PACKAGE + ".world_list"]
    print("[世界の一覧]")
    base = tempfile.mkdtemp(prefix="iml_world_list_")
    store = {}

    def put(kind, world, data):
        """`worlds` / `saves` の下にファイルを置く。`data` が None なら読めない中身（全部 0）。"""
        name = listing.WORLD_FILE if kind == listing.WORLDS_DIRNAME else listing.SAVE_FILE
        folder = os.path.join(base, kind, world)
        os.makedirs(folder)
        path = os.path.join(folder, name)
        with open(path, "wb") as fh:
            fh.write(b"\x00" * 64)
        store[os.path.normcase(os.path.abspath(path))] = data
        return pathlib.Path(path)

    calls = []

    def read(path):
        """ゲームの読み込みの関数の代わり。読めないファイルは、ゲームと同じに ValueError を投げる。"""
        key = os.path.normcase(os.path.abspath(str(path)))
        calls.append(key)
        data = store.get(key)
        if data is None:
            raise ValueError("unreadable")
        return data

    good = put("worlds", "good", {"language": "ja", "world_data": {"name": "good"}})
    good_save = put("saves", "good", {"player_data": {"name": "p"}})
    no_save = put("worlds", "no_save", {"language": "ja"})
    bad_world = put("worlds", "bad_world", None)
    put("saves", "bad_world", {"player_data": {"name": "q"}})
    bad_save = put("worlds", "bad_save", {"language": "ja"})
    put("saves", "bad_save", None)
    not_dict = put("worlds", "not_dict", [1, 2])
    try:
        check("世界のデータの場所から世界の名前を引く",
              listing.world_of(good) == (os.path.abspath(base), "good"), listing.world_of(good))
        check("セーブの場所・ほかのファイルは世界のデータと見ない",
              listing.world_of(good_save) is None
              and listing.world_of(os.path.join(base, "worlds", "good", "other.json")) is None
              and listing.world_of(os.path.join(base, "elsewhere", "good", listing.WORLD_FILE)) is None)

        cache, hidden = {}, []
        got = listing.read_for_list(read, good, cache, hidden)
        check("読める世界はそのまま返す", got is store[os.path.normcase(str(good))] and not hidden, (got, hidden))
        check("セーブを先に読んで控える", len(cache) == 1, cache)
        before = len(calls)
        got = listing.read_for_list(read, good_save, cache, hidden)
        check("ゲームがセーブを読みに来たら控えを返し、2度は読まない",
              got == {"player_data": {"name": "p"}} and len(calls) == before and not cache, (got, calls[before:]))

        got = listing.read_for_list(read, no_save, cache, hidden)
        check("セーブの無い世界はそのまま返し、控えも作らない", got == {"language": "ja"} and not cache and not hidden)

        got = listing.read_for_list(read, bad_world, cache, hidden)
        check("世界のデータが読めなければ、言語の合わない辞書を返す", got == {"language": listing.SKIP_LANGUAGE}, got)
        check("その世界のセーブは読まない", not cache and len(hidden) == 1 and hidden[0][0] == "bad_world", hidden)
        check("飛ばした理由に世界のデータの場所が入る",
              hidden[0][1] == os.path.join("worlds", "bad_world", listing.WORLD_FILE), hidden[0][1])

        got = listing.read_for_list(read, bad_save, cache, hidden)
        check("セーブが読めない世界も飛ばす", got == {"language": listing.SKIP_LANGUAGE} and not cache, got)
        check("飛ばした理由にセーブの場所が入る",
              hidden[1][:2] == ("bad_save", os.path.join("saves", "bad_save", listing.SAVE_FILE)), hidden[1][:2])

        got = listing.read_for_list(read, not_dict, cache, hidden)
        check("辞書でない中身も読めない扱い", got == {"language": listing.SKIP_LANGUAGE} and len(hidden) == 3, got)

        try:
            listing.read_for_list(read, os.path.join(base, "saves", "bad_save", listing.SAVE_FILE), cache, hidden)
            raised = False
        except ValueError:
            raised = True
        check("世界のデータでも控えでもない読み込みの失敗は、そのまま投げる", raised and len(hidden) == 3)

        text = listing.notice_text(hidden)
        check("知らせは見出しの後に読めなかったファイルを1行ずつ",
              text.split("\n") == [listing.t(listing.NOTICE_HEAD)] + [path for _w, path, _e in hidden], text)
        check("飛ばした世界が無ければ知らせは空", listing.notice_text([]) == "")

        print("[世界の一覧のフック]")
        ctx = FakeCtx()
        shown = []
        original_label = listing.ui.corner_label
        listing.ui.corner_label = lambda screen, attr, text, **options: shown.append((screen, attr, text, options))
        try:
            listing.apply(ctx)
            read_hook = ctx.hooks[listing.READ_TARGET]
            screen_hook = ctx.hooks[listing.SCREEN_TARGET]
            check("読み込みのフックは別名へ広げない", ctx.options[listing.READ_TARGET].get("alias_scan") is False,
                  ctx.options[listing.READ_TARGET])
            try:
                read_hook(read, bad_world)
                raised = False
            except ValueError:
                raised = True
            check("一覧の画面を組んでいない間は、読めないファイルで元どおり投げる", raised)

            screen = object()
            seen = []

            def build(self):
                for path in (good, good_save, bad_world, bad_save, no_save):
                    data = read_hook(read, path)
                    if data.get("language") == "ja":
                        seen.append(path.parent.name)
                return "built"

            ctx.lines[:] = []
            check("画面を組む処理の戻り値はそのまま", screen_hook(build, screen) == "built")
            check("読める世界だけが一覧に残る", seen == ["good", "no_save"], seen)
            check("知らせを画面の隅に出す",
                  len(shown) == 1 and shown[0][0] is screen and shown[0][1] == listing.NOTICE_ATTR
                  and shown[0][2].split("\n")[1:] == [os.path.join("worlds", "bad_world", listing.WORLD_FILE),
                                                      os.path.join("saves", "bad_save", listing.SAVE_FILE)], shown)
            check("飛ばした世界ごとにログを1行書く", len(ctx.lines) == 2 and "bad_world" in ctx.lines[0], ctx.lines)

            shown[:] = []
            store[os.path.normcase(str(bad_world))] = {"language": "ja"}
            store[os.path.normcase(os.path.join(base, "saves", "bad_save", listing.SAVE_FILE))] = {"player_data": {}}
            seen[:] = []
            screen_hook(build, screen)
            check("ファイルが直った後は全部が一覧に出て、知らせは出ない",
                  seen == ["good", "bad_world", "bad_save", "no_save"] and not shown, (seen, shown))

            def broken(self):
                read_hook(read, good)
                raise RuntimeError("the screen failed")
            try:
                screen_hook(broken, screen)
                raised = False
            except RuntimeError:
                raised = True
            try:
                read_hook(read, not_dict)
                passed = True
            except ValueError:
                passed = False
            check("画面を組む処理が投げたら投げ、その後の読み込みは元どおり", raised and passed and not ctx.errors,
                  (raised, passed, ctx.errors))
        finally:
            listing.ui.corner_label = original_label
    finally:
        import shutil
        shutil.rmtree(base, ignore_errors=True)


def world_alias_checks():
    """保存の直前に、世界のデータとセーブが同じ実体で持つ辞書・リストを、世界のデータの側だけ写しに替える。"""
    print("世界のデータとセーブの切り離し")
    alias = sys.modules[PACKAGE + ".world_alias"]

    npc = {"name": "new", "current_log": [], "memory": {"session_log": []}}
    old_skills = {"attack": {"current_uses": 3}}
    roster, index = [], {"npc": 5}
    mod_npc = {"name": "mod"}
    save = {"index": index,
            "npcs": {"1": {"name": "old", "skills": old_skills, "equipments": {}}, "2": npc, "mod:x:1": mod_npc},
            "areas": {"0": {"adventurer_npcs": roster, "nodes": {"3": {"facilities": {"7": {"config": {}}}}}}},
            "quests": [{"id": 1}]}
    world = {"index": index,
             "npcs": {"1": {"name": "old", "skills": old_skills, "equipments": {}}, "2": npc, "mod:x:1": mod_npc},
             "areas": {"0": {"adventurer_npcs": roster, "nodes": {"3": {"facilities": {"7": {"config": {}}}}}}},
             "quests": [save["quests"][0]]}
    app = types.SimpleNamespace(world_dict=world, save_data_dict=save)
    lines = []
    done = alias.separate(app, lines.append)
    check("同じ実体を3つ・リストの中の1つを替えた", sorted(done) == [
        "/areas/0/adventurer_npcs", "/npcs/1/skills", "/npcs/2", "/quests[0]"], done)
    check("人物の辞書は別の実体になる", world["npcs"]["2"] is not save["npcs"]["2"])
    check("中身は同じ", world["npcs"]["2"] == save["npcs"]["2"])
    check("入れ子も別の実体", world["npcs"]["2"]["memory"]["session_log"] is not npc["memory"]["session_log"])
    check("セーブの側の実体は替えない", save["npcs"]["2"] is npc and save["areas"]["0"]["adventurer_npcs"] is roster)
    check("採番カウンタは同じ実体のまま", world["index"] is save["index"])
    check("MOD の人物は同じ実体のまま", world["npcs"]["mod:x:1"] is save["npcs"]["mod:x:1"])
    check("替えたことを1行に書く", len(lines) == 1 and lines[0].startswith("separated 4 container(s)"), lines)

    save["npcs"]["2"]["current_log"].append("talk")
    save["npcs"]["1"]["skills"]["attack"]["current_uses"] = 0
    save["areas"]["0"]["adventurer_npcs"].append("9")
    save["quests"][0]["done"] = True
    check("その後のセーブへの書き込みは世界のデータに入らない",
          world["npcs"]["2"]["current_log"] == [] and world["npcs"]["1"]["skills"]["attack"]["current_uses"] == 3
          and world["areas"]["0"]["adventurer_npcs"] == [] and world["quests"] == [{"id": 1}], world)
    save["index"]["npc"] = 6
    check("採番は世界のデータにも届く", world["index"]["npc"] == 6)

    del lines[:]
    check("2回目は替えるものが無い", alias.separate(app, lines.append) == [] and not lines, lines)
    check("世界のデータかセーブが辞書でなければ何もしない",
          alias.separate(types.SimpleNamespace(world_dict=None, save_data_dict=save)) == []
          and alias.separate(types.SimpleNamespace(world_dict=world, save_data_dict=None)) == [])
    same = {"npcs": {}}
    check("両方が同じ辞書なら触らない",
          alias.separate(types.SimpleNamespace(world_dict=same, save_data_dict=same)) == [])

    registered = {}
    original_on = alias.saving.on
    alias.saving.on = lambda owner, ctx, **hooks: registered.update(owner=owner, **hooks)
    try:
        ctx = FakeCtx()
        alias.apply(ctx)
    finally:
        alias.saving.on = original_on
    check("保存の前の処理として登録する", callable(registered.get("before")) and registered.get("owner") == alias.OWNER,
          registered)
    shared = {"name": "late"}
    late = types.SimpleNamespace(world_dict={"npcs": {"3": shared}}, save_data_dict={"npcs": {"3": shared}})
    registered["before"](types.SimpleNamespace(app=late))
    check("保存の前に切り離す", late.world_dict["npcs"]["3"] is not shared and ctx.lines, ctx.lines)
    registered["before"](types.SimpleNamespace(app=None))
    check("app が無くても保存を止めない", not ctx.errors, ctx.errors)


def epilogue_screen_checks():
    """人生を始めるか読み込む前に、出ていない古い遊ぶ画面を外す。"""
    print("エピローグの後の画面")
    epilogue = sys.modules[PACKAGE + ".epilogue_screen"]

    def app_with(current, *names):
        root = types.SimpleNamespace(current=current, screens=[types.SimpleNamespace(name=name) for name in names])
        root.remove_widget = root.screens.remove
        return types.SimpleNamespace(root=root)

    def names_of(app):
        return [screen.name for screen in app.root.screens]
    app = app_with("character_create", "start", "hud", "epilogue_screen", "hud")
    check("古い遊ぶ画面だけを全部外す", epilogue.drop_old_screens(app) == 2
          and names_of(app) == ["start", "epilogue_screen"], names_of(app))
    app = app_with("hud", "start", "hud")
    check("遊ぶ画面が出ている間は触らない", epilogue.drop_old_screens(app) == 0 and names_of(app) == ["start", "hud"])
    check("画面を引けなければ何もしない", epilogue.drop_old_screens(None) == 0)

    registered = {}
    original_on, original_find = epilogue.loads.on, epilogue.ui.find_app
    epilogue.loads.on = lambda owner, ctx, events, **hooks: registered.update(owner=owner, events=events, **hooks)
    app = app_with("start", "start", "hud")
    epilogue.ui.find_app = lambda: app
    try:
        ctx = FakeCtx()
        epilogue.apply(ctx)
        check("人生の始まりと読み込みの前に登録する", registered.get("owner") == epilogue.OWNER
              and set(registered["events"]) == {epilogue.loads.LOAD, epilogue.loads.NEW_GAME}, registered)
        registered["before"]()
        registered["before"]()
    finally:
        epilogue.loads.on, epilogue.ui.find_app = original_on, original_find
    check("外したときだけ1行書く", names_of(app) == ["start"] and len(ctx.lines) == 1, ctx.lines)


def list_back_button_checks():
    """一覧の画面を組んだ直後に、画面の直下のボタンへ不透過の塗りを敷く。"""
    print("一覧の画面の「戻る」")
    back = sys.modules[PACKAGE + ".list_back_button"]
    button = types.SimpleNamespace(background_normal="transparent.png")
    row = types.SimpleNamespace(background_normal="")
    scroll = types.SimpleNamespace(children=[row])

    def build(screen, *_args):
        screen.children = [button, scroll]
        return "built"
    painted = []
    edged = []
    original_fill, original_edge = back.panels.fill, back.draw_bottom_edge
    back.draw_bottom_edge = edged.append
    back.panels.fill = lambda widget, color: painted.append((widget, color))
    try:
        ctx = FakeCtx()
        back.apply(ctx)
        check("4つの画面を包む", set(ctx.hooks) == set(back.SCREEN_TARGETS) and len(ctx.hooks) == 4, list(ctx.hooks))
        for target, hook in ctx.hooks.items():
            painted.clear()
            edged.clear()
            result = hook(build, types.SimpleNamespace(), "manager")
            check("「戻る」だけを塗る " + target.split(":")[1], result == "built" and painted == [(button, back.BACK_COLOR)],
                  painted)
            check("下の枠線を足すのはプリセットの削除だけ", edged == ([button] if "Preset" in target else []), edged)
        check("画面ごとに1行書く", len(ctx.lines) == 4 and all("filled 1 button(s)" in line for line in ctx.lines), ctx.lines)
        check("塗りは不透過", back.BACK_COLOR[3] == 1.0)

        def boom(*_args):
            raise RuntimeError("no canvas")
        back.panels.fill = boom
        hook = ctx.hooks[back.SCREEN_TARGETS[0]]
        check("塗れなくても画面は開く", hook(build, types.SimpleNamespace(), "manager") == "built" and len(ctx.errors) == 1,
              ctx.errors)
    finally:
        back.panels.fill, back.draw_bottom_edge = original_fill, original_edge


def missing_portrait_checks():
    """立ち絵の無い人物を映そうとした例外だけを受け止め、立ち絵を消す。"""
    print("立ち絵の無い人物")
    portrait = sys.modules[PACKAGE + ".missing_portrait"]
    ctx = FakeCtx()
    portrait.apply(ctx)
    hook = ctx.hooks[portrait.IMAGE_TARGET]
    removed = []
    app = types.SimpleNamespace(remove_character_image=lambda: removed.append(True))

    def failing(error):
        def orig(_self, *_args, **_kwargs):
            raise error
        return orig
    none = ValueError("None is not allowed for InstanTaleHUD.image_portrait")
    check("ゲームの例外を受け止める", hook(failing(none), app, "12") is None and removed == [True], removed)
    check("誰の立ち絵かを1行書く", len(ctx.lines) == 1 and "'12'" in ctx.lines[0], ctx.lines)
    check("キーワードで渡されても読む", hook(failing(none), app, character_id="13") is None and "'13'" in ctx.lines[-1],
          ctx.lines)
    for name, error in (("ほかの ValueError", ValueError("None is not allowed for InstanTaleHUD.image_background")),
                        ("ほかの例外", KeyError("12"))):
        raised = None
        try:
            hook(failing(error), app, "12")
        except Exception as exc:
            raised = exc
        check("{}はそのまま上げる".format(name), raised is error, raised)
    check("映せたときは何もしない", hook(lambda _self, *_args: "shown", app, "12") == "shown" and len(removed) == 2, removed)


def story_quest_kind_checks():
    """ストーリークエストの途中で読み込んだとき、種類だけを戻す。"""
    print("[依頼の種類]")
    kind = sys.modules[PACKAGE + ".story_quest_kind"]

    def quest(area, quest_type="normal_quest"):
        return types.SimpleNamespace(quest_area_id=area, quest_type=quest_type, id="0")

    def app_with(current, story, normal):
        return types.SimpleNamespace(current_quest_data=current, world=types.SimpleNamespace(
            story_quests=story, quests=normal))

    story = {"0": quest(46, "story_quest"), "1": quest(None, "story_quest")}
    normal = {"0": quest("51"), "1": quest(None)}
    now = quest("46")
    check("ストーリークエストの種類を戻す（id の型が違っても同じエリアなら合う）",
          kind.restore(app_with(now, story, normal)) == "0" and now.quest_type == "story_quest", now)
    check("戻した後と、途中で受けたときの正しい種類には触らない", kind.restore(app_with(now, story, normal)) is None)
    raw = {"quest_area_id": "46"}
    check("辞書の依頼でも戻す", kind.restore(app_with(raw, story, normal)) == "0" and raw["quest_type"] == "story_quest",
          raw)
    for name, current, stories, normals in (
            ("id が同じ街の依頼", quest("51"), story, normal),
            ("エリアの無い依頼", quest(None), story, normal),
            ("両方に同じエリアがある依頼", quest("46"), story, {"9": quest("46")}),
            ("ストーリークエストが読めないとき", quest("46"), None, normal)):
        check("{}は触らない".format(name), kind.restore(app_with(current, stories, normals)) is None
              and current.quest_type == "normal_quest", current)
    check("依頼を受けていない・app を引けなければ何もしない",
          kind.restore(app_with(None, story, normal)) is None and kind.restore(None) is None)

    ctx, registered = FakeCtx(), {}
    original_on = kind.loads.on
    kind.loads.on = lambda owner, ctx, events, **hooks: registered.update(owner=owner, events=events, **hooks)
    try:
        kind.apply(ctx)
    finally:
        kind.loads.on = original_on
    check("読み込みの後に登録する", registered.get("owner") == kind.OWNER and registered["events"] == (kind.loads.LOAD,),
          registered)
    registered["after"](types.SimpleNamespace(app=app_with(quest("46"), story, normal)))
    registered["after"](types.SimpleNamespace(app=app_with(quest("51"), story, normal)))
    check("戻したときだけ1行書く", len(ctx.lines) == 1 and "story quest 0" in ctx.lines[0] and not ctx.errors,
          (ctx.lines, ctx.errors))


def main():
    mod = load()
    numbering = sys.modules[PACKAGE + ".facility_numbering"]

    print("[まとめ]")
    ran = []

    def fix(name, broken=False):
        def apply(_ctx):
            if broken:
                raise RuntimeError("broken")
            ran.append(name)
        return types.SimpleNamespace(apply=apply)

    ctx = FakeCtx()
    result = mod.apply_all(ctx, (("a", fix("a"), None), ("b", fix("b", broken=True), None),
                                 ("c", fix("c"), "main_099"), ("d", fix("d"), None)))
    check("失敗した修正の後ろも当たり、取り込み済みは当てない", ran == ["a", "d"], ran)
    check("当てた・取り込み済み・失敗を分けて返す", result == (["a", "d"], ["c (main_099)"], ["b"]), result)
    check("失敗は記録に残る", len(ctx.errors) == 1 and "b" in ctx.errors[0], ctx.errors)
    check("並びの全部が apply を持つ", all(callable(getattr(module, "apply", None)) for _n, module, _v in mod.FIXES))
    names = [name for name, _module, _version in mod.FIXES]
    logs = [module.LOG_BASENAME for _name, module, _version in mod.FIXES]
    check("名前とログのファイル名が重ならない", len(set(names)) == len(names) and len(set(logs)) == len(logs),
          (names, logs))

    print("[採番]")
    ctx = FakeCtx()
    numbering.apply(ctx)
    hook = ctx.hooks.get("__main__:World.generate_quest_area")
    check("World.generate_quest_area を包む", hook is not None, list(ctx.hooks))
    original_find = numbering.ui.find_app

    def play(app, sizes, use_hook=True):
        world = FakeWorld(app, sizes)
        numbering.ui.find_app = lambda: app
        made = []
        try:
            for number in range(len(sizes)):
                args = ({}, str(100 + number))
                made.append(hook(FakeWorld.generate_quest_area, world, *args) if use_hook
                            else world.generate_quest_area(*args))
        finally:
            numbering.ui.find_app = original_find
        return made

    app = make_app(10, {"0": area_of(0, 10)})
    first, second = play(app, [5, 4], use_hook=False)
    check("修正なしでは2つのダンジョンの id が重なる（不具合の再現）",
          set(ids_of(first)) & set(ids_of(second)) and app.save_data_dict["index"]["facility"] == 10,
          (ids_of(first), ids_of(second)))

    app = make_app(10, {"0": area_of(0, 10)})
    first, second = play(app, [5, 4])
    check("修正ありでは続きの番号になる",
          ids_of(first) == [10, 11, 12, 13, 14] and ids_of(second) == [15, 16, 17, 18],
          (ids_of(first), ids_of(second)))
    check("カウンタは最大の次（世界の側も同じ）",
          app.save_data_dict["index"]["facility"] == 19 and app.world_dict["index"]["facility"] == 19,
          (app.save_data_dict["index"], app.world_dict["index"]))

    app = make_app(422, {"0": area_of(0, 10), "66": area_of(422, 8), "67": area_of(422, 10)})
    made, = play(app, [3])
    check("前から遅れていたカウンタは、作る前に追いつく", ids_of(made) == [432, 433, 434], ids_of(made))
    check("前から重なっている id は振り直さない",
          ids_of(app.save_data_dict["areas"]["66"])[0] == 422
          and ids_of(app.save_data_dict["areas"]["67"])[0] == 422)

    app = make_app(50, {"0": area_of(0, 10)})
    app.save_data_dict["areas"]["0"]["nodes"]["9"]["facilities"]["mod:330_real_estate:estate"] = {}
    check("カウンタが先に進んでいれば戻さない・MOD の施設の id は数えない",
          numbering.catch_up(app, numbering.facility_numbers(app.save_data_dict["areas"]["0"])) == []
          and app.save_data_dict["index"]["facility"] == 50, app.save_data_dict["index"])

    print("[読めないとき]")
    ctx.errors[:] = []
    numbering.ui.find_app = lambda: None
    try:
        for value in (None, {}, {"nodes": None}, {"nodes": {"1": None}}):
            got = hook(lambda _self, *_args: value, object(), {}, "1")
            check("返り値 {!r} をそのまま返す".format(value), got is value, got)
    finally:
        numbering.ui.find_app = original_find
    check("例外は出ていない", not ctx.errors, ctx.errors)

    def boom():
        raise RuntimeError("no app")
    numbering.ui.find_app = boom
    try:
        area = area_of(1, 1)
        check("app を引けなくてもゲームの処理は通す", hook(lambda _self, *_args: area, object(), {}, "1") is area)
    finally:
        numbering.ui.find_app = original_find
    check("そのときは記録に残る", len(ctx.errors) == 2, ctx.errors)

    shelf_checks()
    world_list_checks()
    world_alias_checks()
    epilogue_screen_checks()
    missing_portrait_checks()
    story_quest_kind_checks()
    list_back_button_checks()

    for name in [name for name in sys.modules if name == PACKAGE or name.startswith(PACKAGE + ".")]:
        sys.modules.pop(name)
    print()
    if failures:
        print("失敗 {} 件: {}".format(len(failures), ", ".join(failures)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
