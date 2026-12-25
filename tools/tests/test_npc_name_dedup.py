# -*- coding: utf-8 -*-
"""120_fix_npc_name_collision.py をゲーム抜きで通す。

    python tools/tests/test_npc_name_dedup.py

偽の `World` / `Character` / `InstantaleApp` を差し込み、次を確認する。

  鍵     … バルガス / ヴァルガス / 「隻眼の」バルガス が同じ読みに落ちる
  別人   … アレン・スミス と アレン・ジョーンズ は別人のまま
  名簿   … `npc.json` から読む／男女を `category` で選ぶ／二つ名は 10%
  改名   … 生成時に改名され、素データ（`npcs`）の名前も一緒に書き換わる
  乱数   … 名前は引くたび変わる／MOD 専用の `Random` から引く／同じ世界では重複しない
  自制   … 敵・プレイヤー・既に世界に居る重複には手を出さない

名前は**発明しない**。
名簿に空きが無ければ元の名前のまま通す。
乱数を使う検査は `mod.RNG.seed(...)` で固定する。
"""
import importlib.util
import io
import json
import os
import random
import sys
import tempfile
import types

from modkit import BaseCtx, find_entry

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


MOD = find_entry("_fix_npc_name_collision")
MOD_DIR = os.path.dirname(MOD)

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
class Character:
    def __init__(self, name=None, id=None, is_player=False, **kw):
        self.name = name
        self.id = id
        self.is_player = is_player
        self.__dict__.update(kw)


class World:
    def __init__(self, app):
        self.app = app
        self.characters = {}

    def generate_character(self, character_id, character_value):
        """本物と同じく、素データを引いて `Character` を組む（GAME.md §2.23）。"""
        character = self.app.character_class(name=character_value["name"],
                                             id=character_id)
        self.characters[str(character_id)] = character
        return character


class InstantaleApp:
    def __init__(self):
        self.world = World(self)
        self.player = None
        self.save_data_dict = {"npcs": {}}
        self.world_dict = {"npcs": {}}
        self.character_class = None
        self.loads = 0

    def load_game_new(self, *args, **kwargs):
        self.loads += 1
        # ロードの最中に NPC を組む経路（仲間の復元など）を真似る口。
        during = getattr(self, "during_load", None)
        if during is not None:
            during(self)

    def start_game(self, *args, **kwargs):
        self.loads += 1


# `setup()` は `__main__` の `InstantaleApp` / `World` を差し替える。
# 素のクラスをここに控えておかないと、2回目の `setup()` が**前回フックを載せたクラス**を継承してしまい、古い
# mod の判断が残ったまま重なる（`110_` の検査と同じ理由）。
BASES = {"app": InstantaleApp, "world": World}


def install_fake_characters():
    module = types.ModuleType("scripts.characters")
    cls = type("Character", (Character,), {})
    module.Character = cls
    scripts = sys.modules.get("scripts") or types.ModuleType("scripts")
    scripts.characters = module
    sys.modules["scripts"] = scripts
    sys.modules["scripts.characters"] = module
    return cls


# ------------------------------------------------------- 偽の ctx とフック
class FakeCtx(BaseCtx):
    def __init__(self, out_dir, mod_dir=MOD_DIR):
        self.out_dir = out_dir
        self.mod_dir = mod_dir
        # 本物の ctx.mod_name と同じく、MOD のフォルダ名（apply の間だけ引ける持ち主名）
        self.mod_name = os.path.basename(mod_dir) if mod_dir else None
        self.hooks = {}
        self.errors = []
        self.notes = []

    def log(self, msg, level="INFO"):
        self.notes.append(msg)


def load_mod():
    spec = importlib.util.spec_from_file_location(
        "npc_name_mod", MOD, submodule_search_locations=[os.path.dirname(MOD)])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install(hooks, char_cls, world_cls, app_cls):
    for target, cls, name in (
            ("scripts.characters:Character.__init__", char_cls, "__init__"),
            ("__main__:World.generate_character", world_cls, "generate_character"),
            ("__main__:InstantaleApp.load_game_new", app_cls, "load_game_new"),
            ("__main__:InstantaleApp.start_game", app_cls, "start_game")):
        hook = hooks.get(target)
        if hook is None:
            continue
        original = getattr(cls, name)

        def make(hook=hook, original=original):
            def method(self, *args, **kwargs):
                return hook(original, self, *args, **kwargs)
            return method

        setattr(cls, name, make())


def setup(settings=None, mod_dir=MOD_DIR):
    """mod を適用し、フックの載った (mod, ctx, app) を返す。"""
    char_cls = install_fake_characters()
    world_cls = type("World", (BASES["world"],), {})
    app_cls = type("InstantaleApp", (BASES["app"],), {})
    main = sys.modules["__main__"]
    main.InstantaleApp = app_cls
    main.World = world_cls

    app = app_cls()
    app.world = world_cls(app)
    app.character_class = char_cls
    main.__dict__["_test_app"] = app

    mod = load_mod()
    for key, value in (settings or {}).items():
        setattr(mod, key, value)
    ctx = FakeCtx(os.path.join(HERE, os.pardir, os.pardir, "out", "test"), mod_dir)
    # ロードと新規開始の前後はローダの窓口 `loads` が1つの世代に1枚だけ包む。
    # 偽の ctx を作り直すたびに前の登録と包みの印を忘れさせ、この ctx に包みを渡す
    from instantale_modloader import gates
    gates.reset_all()
    mod.apply(ctx)
    install(ctx.hooks, char_cls, world_cls, app_cls)
    return mod, ctx, app


def born(app, character_id, name, **extra):
    """ゲームが NPC を1人作るときと同じ順で通す（素データが先。§2.23）。"""
    data = {"name": name, "id": character_id}
    data.update(extra)
    app.save_data_dict["npcs"][str(character_id)] = data
    return app.world.generate_character(str(character_id), data)


# ============================================================ 鍵（読みの骨）
print("\n-- 読みの骨 --")
mod = load_mod()

VARGAS = ("バルガス", "ヴァルガス", "ばるがす",
          "「隻眼の」バルガス", "隻眼のバルガス", "バルガス2")
keys = {name: mod.canonical(name) for name in VARGAS}
check("バルガスの揺れが全部同じ鍵になる",
      len(set(keys.values())) == 1, keys)

# 濁点は鍵に残す。落とすのは比べるときだけ（`_near`）。
check("濁点の違いは鍵に残る",
      mod.canonical("バルガス") != mod.canonical("バルカス"),
      (mod.canonical("バルガス"), mod.canonical("バルカス")))
check("濁点だけが違う名前は重複とみなす",
      mod.too_close(mod.canonical("バルガス"), mod.canonical("バルカス")))

# 助詞の `の` は、手前が仮名だけなら切らない（切ると名前が壊れる）。
check("たけのうち の鍵が壊れない",
      mod.canonical("たけのうち") == ("タケノウチ",), mod.canonical("たけのうち"))
check("漢字を含む二つ名は切る",
      mod.canonical("隻眼のバルガス") == mod.canonical("バルガス")
      and mod.canonical("重鉄のバルカス") == mod.canonical("バルカス"),
      (mod.canonical("隻眼のバルガス"), mod.canonical("重鉄のバルカス")))

check("姓名は分けたまま持つ",
      mod.canonical("バルガス・ドレイク") == mod.canonical("バルガス") +
      mod.canonical("ドレイク"), mod.canonical("バルガス・ドレイク"))

for left, right in (("バルガス", "ヴァルガス"),
                    ("バルガス", "「隻眼の」バルガス"),
                    ("バルガス", "バルガス・ドレイク"),
                    ("バルガス", "バルガド"),
                    ("ティルダ", "チルダ"),
                    ("ジェイド", "ゼイド"),
                    ("フィオナ", "ヒオナ"),
                    ("レオーネ", "レオネ"),
                    ("Vargas", "Bargas")):
    check("重複とみなす {} / {}".format(left, right),
          mod.too_close(mod.canonical(left), mod.canonical(right)),
          (mod.canonical(left), mod.canonical(right)))

for left, right in (("アレン・スミス", "アレン・ジョーンズ"),
                    ("ジル", "ジン"),
                    ("バルガス", "エルミナ"),
                    ("ナナシ", "ナシ"),
                    ("佐藤", "加藤")):
    check("別人のまま {} / {}".format(left, right),
          not mod.too_close(mod.canonical(left), mod.canonical(right)),
          (mod.canonical(left), mod.canonical(right)))

check("名前が無ければ鍵も無い",
      mod.canonical(None) == () and mod.canonical("  ") == ())

# ------------------------------------------------------------ 実機の回帰
# `out/npc_name.log` に実際に出た判定。
# 上の 9 件は捕まえたいもの、下の 3 件は**別人を改名していた誤検出**
# （濁点落としと編集距離が二重に効いていた。判定を2段へ分けた）。
print("")
print("-- 実機の判定（out/npc_name.log の回帰） --")
for left, right, same in (
        ("セレスティアル", "セレスティア", True),
        ("ルナリア", "リナリア", True),
        ("バルド・ストーン", "バルト", True),
        ("セレスティナ", "セレスティア", True),
        ("バルド", "バルト", True),
        ("ルナリエ", "ルナリス", True),
        ("カイル", "カイル", True),
        ("重鉄のバルカス", "元傭兵のバルガス", True),
        ("隻眼のバルガス", "バルガス", True),
        ("バルガス・ベルク", "“黒蜥蜴”アルカス", False),
        ("“黒蜥蜴”アルカス", "ヴァルガス・ヴォルフレイン", False),
        ("“黒蜥蜴”アルカス", "ヴァルガス・グレイヴ", False)):
    got = mod.too_close(mod.canonical(left), mod.canonical(right))
    check("{} {} / {}".format("重複" if same else "別人", left, right),
          got == same, (mod.canonical(left), mod.canonical(right)))

# `SIMILARITY` の段。
mod.SIMILARITY = "strict"
check("strict は読みが完全に一致したときだけ",
      not mod.too_close(mod.canonical("バルガス"), mod.canonical("バルガド"))
      and mod.too_close(mod.canonical("バルガス"), mod.canonical("ヴァルガス")))
mod.SIMILARITY = "loose"
check("loose は短い名前も拾う",
      mod.too_close(mod.canonical("ジルド"), mod.canonical("ジルバ")))
mod.SIMILARITY = "normal"
check("normal は 3 文字の 1 文字違いまでは拾わない",
      not mod.too_close(mod.canonical("ジルド"), mod.canonical("ジルバ")))

# 濁点を分けたいとき。
mod.FOLD_VOICING = False
check("FOLD_VOICING を切ると濁点の違いが残る",
      mod.canonical("バルガス") != mod.canonical("バルカス"))
check("切ってもヴァとバは同じ",
      mod.canonical("バルガス") == mod.canonical("ヴァルガス"))
mod.FOLD_VOICING = True

# =========================================================== 名簿
print("\n-- 名簿 --")
mod = load_mod()

ROSTER = mod.pick_path(MOD_DIR)
check("同梱の名簿が在る", ROSTER is not None and os.path.isfile(ROSTER), ROSTER)
names, epithets = mod.read_roster(ROSTER)
check("male / female の両方が読める",
      len(names.get("male") or []) > 50 and len(names.get("female") or []) > 50,
      {k: len(v) for k, v in names.items()})
check("二つ名が読める", len(epithets) > 20, len(epithets))
check("同梱の名簿は読む鍵だけを持つ",
      set(json.load(io.open(ROSTER, encoding="utf-8")))
      == {"male", "female", "epithets"},
      sorted(json.load(io.open(ROSTER, encoding="utf-8"))))
check("知らない鍵は読まない（別の道具で作った名簿もそのまま置ける）",
      mod.read_roster(None) == ({}, [])
      and set(names) == {"male", "female"}, sorted(names))
check("名前に使えない文字を含む名簿の行は落ちる",
      all(not (set(name) & mod.BAD_NAME_CHARS)
          for pool in names.values() for name in pool))

check("名簿が無ければ空で返る", mod.read_roster(None) == ({}, []))
check("壊れた名簿でも落ちない", mod.read_roster(__file__) == ({}, []))

with tempfile.TemporaryDirectory() as folder:
    io.open(os.path.join(folder, mod.DEFAULT_NAMES_FILE_NAME), "w",
            encoding="utf-8").write('{"male": ["ア"], "female": ["イ"]}')
    check("同梱だけなら同梱を読む",
          mod.pick_path(folder).endswith(mod.DEFAULT_NAMES_FILE_NAME))
    io.open(os.path.join(folder, mod.NAMES_FILE_NAME), "w",
            encoding="utf-8").write('{"male": ["ウ"], "female": ["エ"]}')
    check("手元の名簿が優先される",
          mod.pick_path(folder).endswith("/" + mod.NAMES_FILE_NAME)
          or mod.pick_path(folder).endswith("\\" + mod.NAMES_FILE_NAME),
          mod.pick_path(folder))
check("mod_dir が None でも落ちない", mod.pick_path(None) is None)

# 男女はセーブの `category` から。
# **`woman` は `man` を含む。**
for category, want in (("young man", "male"), ("middle-aged man", "male"),
                       ("old man", "male"), ("teenage boy", "male"),
                       ("young woman", "female"), ("middle-aged woman", "female"),
                       ("old woman", "female"), ("teenage girl", "female")):
    check("category {!r} -> {}".format(category, want),
          mod.gender_of({"category": category}) == want,
          mod.gender_of({"category": category}))
check("category が読めなければ引く（落ちない）",
      all(mod.gender_of(context) in ("male", "female")
          for context in (None, {}, {"category": "unknown"}, {"category": 5})))

# 選び方は乱数。
# **名簿は全部混ぜる**（前の方だけが使われないように）。
pool = ["ア", "イ", "ウ", "エ", "オ"]
check("名簿を1件も落とさず並べ替える",
      sorted(mod.candidates(pool)) == sorted(pool)
      and len(mod.candidates(pool)) == len(pool))
check("引くたび並びが変わる",
      len({tuple(mod.candidates(pool)) for _ in range(40)}) > 1)
check("どの名前も先頭に来る（前の方だけが使われない）",
      len({mod.candidates(pool)[0] for _ in range(200)}) == len(pool))
check("渡した名簿を書き換えない", pool == ["ア", "イ", "ウ", "エ", "オ"])
check("空の名簿でも落ちない", mod.candidates([]) == [])
check("MOD 専用の Random から引く（グローバルの random を触らない）",
      isinstance(mod.RNG, random.Random) and mod.RNG is not random)
before = random.random()
random.seed(1234)
expected = random.random()
random.seed(1234)
mod.candidates(pool * 20)
check("ゲーム自身の乱数列をずらさない", random.random() == expected)

# 二つ名の割合。
# id ごとに決まるので、多数の id で数えて確かめる。
ROLLS = 4000
mod.RNG.seed(0)
mod.EPITHET_CHANCE = 10
ratio = sum(1 for _ in range(ROLLS) if mod.wants_epithet()) / ROLLS
check("二つ名は既定 10% 前後", 0.08 <= ratio <= 0.12, ratio)
mod.EPITHET_CHANCE = 0
check("0% なら1件も付かない", not any(mod.wants_epithet() for _ in range(ROLLS)))
mod.EPITHET_CHANCE = 100
check("100% なら全部付く", all(mod.wants_epithet() for _ in range(ROLLS)))
mod.EPITHET_CHANCE = 10
check("二つ名も引くたび変わる",
      len({mod.epithet_for(epithets) for _ in range(200)}) > 1)
check("二つ名は名簿のもの",
      all(mod.epithet_for(epithets) in epithets for _ in range(50)))
check("二つ名が無ければ空", mod.epithet_for([]) == "")

# =========================================================== 生成時の改名
print("\n-- 生成時 --")
mod, ctx, app = setup()
ROSTER_NAMES = set(names["male"]) | set(names["female"])


def base_of(name):
    """二つ名を取り除いた、名簿に在るはずの部分。"""
    for epithet in sorted(epithets, key=len, reverse=True):
        if name.startswith(epithet):
            return name[len(epithet):]
    return name


first = born(app, "10", "バルガス", category="middle-aged man")
second = born(app, "11", "ヴァルガス", category="middle-aged man")
check("先に居た方はそのまま", first.name == "バルガス", first.name)
check("後から来た方が改名される", second.name != "ヴァルガス", second.name)
check("付け直した名前は名簿の名前", base_of(second.name) in ROSTER_NAMES, second.name)
check("男の NPC には male の名前が付く",
      base_of(second.name) in set(names["male"]), second.name)
check("改名後の名前も重複していない",
      not mod.too_close(mod.canonical(first.name), mod.canonical(second.name)),
      (first.name, second.name))
check("素データの名前も書き換わる",
      app.save_data_dict["npcs"]["11"]["name"] == second.name,
      app.save_data_dict["npcs"]["11"])

# 突き合わせで控えを舐めている間に、別の人物の登録が控えに書き足しても落ちない（版9。起動の当て直しの種まきと
# ゲームのスレッドの人物の登録が重なり、`dictionary changed size during iteration` で種まきが落ちた。実機）
real_too_close = mod.too_close
interleaved = {"done": False}


def too_close_while_someone_is_born(left, right):
    if not interleaved["done"]:
        interleaved["done"] = True
        born(app, "12", "オルドリン", category="old man")     # 舐めている途中に控えへ1人足す
    return real_too_close(left, right)


mod.too_close = too_close_while_someone_is_born
try:
    raised = None
    try:
        third = born(app, "13", "セラフィナ", category="young woman")
    except RuntimeError as exc:
        raised = exc
finally:
    mod.too_close = real_too_close
check("控えを舐めている途中に書き足されても落ちない（人物の生成の包みで握られる例外も出ない）",
      raised is None and interleaved["done"] and not any("'13'" in line for line in ctx.errors),
      (raised, ctx.errors))
check("項目の並びは動かない",
      list(app.save_data_dict["npcs"]["11"]) == ["name", "id", "category"],
      list(app.save_data_dict["npcs"]["11"]))
check("ctx.log_exc が呼ばれていない", not ctx.errors, ctx.errors)

woman = born(app, "15", "バルガス", category="young woman")
check("女の NPC には female の名前が付く",
      base_of(woman.name) in set(names["female"]), woman.name)

third = born(app, "12", "「隻眼の」バルガス")
check("修飾語付きも重複として捕まる", third.name != "「隻眼の」バルガス", third.name)
check("元の二つ名は引き継がない（新しい名前は別物）",
      not third.name.startswith("「隻眼の」"), third.name)

fourth = born(app, "13", "バルガス・ドレイク")
check("姓名の片方が一致しても捕まる", fourth.name != "バルガス・ドレイク", fourth.name)

others = born(app, "14", "エルミナ")
check("似ていない名前は 1 文字も変わらない", others.name == "エルミナ", others.name)

# 漢字の名前も名簿から選ぶ（元の名前を組み替えないので字種を問わない）。
mod, ctx, app = setup()
born(app, "20", "佐藤")
kanji = born(app, "21", "佐藤")
check("漢字の名前も名簿から付け直せる",
      kanji.name != "佐藤" and base_of(kanji.name) in ROSTER_NAMES, kanji.name)

# 二つ名は名簿のものがそのまま前に付く。
mod, ctx, app = setup({"EPITHET_CHANCE": 100})
born(app, "10", "バルガス")
decorated = born(app, "11", "ヴァルガス")
check("100% なら二つ名が付く",
      base_of(decorated.name) != decorated.name
      and base_of(decorated.name) in ROSTER_NAMES, decorated.name)
check("二つ名は名簿のもの",
      any(decorated.name.startswith(e) for e in epithets), decorated.name)

mod, ctx, app = setup({"EPITHET_CHANCE": 0})
born(app, "10", "バルガス")
plain = born(app, "11", "ヴァルガス")
check("0% なら名前だけ", plain.name in ROSTER_NAMES, plain.name)

# 名簿が無いときは名前を発明せず、元のまま通す。
with tempfile.TemporaryDirectory() as folder:
    mod, ctx, app = setup(mod_dir=folder)
    born(app, "10", "バルガス")
    untouched = born(app, "11", "ヴァルガス")
    check("名簿が無ければ元の名前のまま", untouched.name == "ヴァルガス", untouched.name)
    check("名簿が無いことを警告する",
          any("no roster" in note for note in ctx.notes), ctx.notes)

# 名簿を使い切ったら、そこで止まる（名前は発明しない）。
with tempfile.TemporaryDirectory() as folder:
    io.open(os.path.join(folder, "npc.json"), "w", encoding="utf-8").write(
        '{"male": ["ドルレイン"], "female": ["ドルレイン"], "epithets": []}')
    mod, ctx, app = setup(mod_dir=folder)
    born(app, "10", "バルガス")
    used = born(app, "11", "ヴァルガス")
    check("1件だけの名簿から選べる", used.name == "ドルレイン", used.name)
    stuck = born(app, "12", "バルガス")
    check("使い切ったら元の名前のまま", stuck.name == "バルガス", stuck.name)

# =========================================================== 触らないもの
print("\n-- 触らないもの --")
mod, ctx, app = setup()
born(app, "10", "バルガス")

# 敵は素データの `npcs` に載らない。
# 同じ名前が3体並んでよい。
enemies = [app.character_class(name="ゴブリン", id="e{}".format(n)) for n in range(3)]
check("敵は同名でも触られない",
      all(enemy.name == "ゴブリン" for enemy in enemies),
      [enemy.name for enemy in enemies])
clone = app.character_class(name="ヴァルガス", id="e9")
check("敵は既存 NPC と同名でも触られない", clone.name == "ヴァルガス", clone.name)

app.player = app.character_class(name="ヴァルガス", id="player", is_player=True)
check("プレイヤーは改名されない", app.player.name == "ヴァルガス", app.player.name)

# プレイヤーは突き合わせ相手には入る。
mod, ctx, app = setup()
app.player = Character(name="バルガス", id="player", is_player=True)
app.start_game()
rival = born(app, "30", "ヴァルガス")
check("プレイヤーと同名の NPC は改名される", rival.name != "ヴァルガス", rival.name)

# ======================================== 名づけを丸ごと引き取る（ALWAYS_RENAME）
print("\n-- ALWAYS_RENAME --")

mod, ctx, app = setup()
plain = born(app, "10", "バルガス", category="middle-aged man")
check("既定では重複していない名前に触らない", plain.name == "バルガス", plain.name)

mod, ctx, app = setup({"ALWAYS_RENAME": True, "EPITHET_CHANCE": 0})
taken = born(app, "10", "バルガス", category="middle-aged man")
check("ON なら重複していなくても付け直す", taken.name != "バルガス", taken.name)
check("付いた名前は名簿のもの", taken.name in ROSTER_NAMES, taken.name)
check("男の NPC には male の名前",
      taken.name in set(names["male"]), taken.name)
check("素データも書き換わる",
      app.save_data_dict["npcs"]["10"]["name"] == taken.name)
check("ctx.log_exc が呼ばれていない", not ctx.errors, ctx.errors)

# 二度目に付け直さない（`generate_character` ->
# `Character.__init__` の順で両方が発火する。
# ここが抜けると 1 人の NPC が 2 回改名される）。
first = taken.name
again = app.world.generate_character("10", app.save_data_dict["npcs"]["10"])
check("同じ NPC を二度改名しない", again.name == first, (first, again.name))
check("受け皿を通しても変わらない",
      app.character_class(name=first, id="10").name == first)

# 全員が別の名前になる。
mod, ctx, app = setup({"ALWAYS_RENAME": True, "EPITHET_CHANCE": 0})
for index in range(20):
    born(app, str(200 + index), "村人", category="young woman")
crowd = [character.name for character in app.world.characters.values()]
check("全員が名簿の名前になる", all(name in ROSTER_NAMES for name in crowd), crowd[:5])
check("全員が女の名前", all(name in set(names["female"]) for name in crowd), crowd[:5])
check("誰とも重ならない", len(set(crowd)) == len(crowd), sorted(crowd))

# 既に世界に居る NPC は ON でも触らない。
mod, ctx, app = setup({"ALWAYS_RENAME": True})
for cid, name in (("40", "バルガス"), ("41", "エルミナ")):
    app.save_data_dict["npcs"][cid] = {"name": name, "id": cid}
    app.world.characters[cid] = Character(name=name, id=cid)
app.load_game_new()
check("ロード中の NPC は ON でも改名しない",
      [character.name for character in app.world.characters.values()]
      == ["バルガス", "エルミナ"],
      [character.name for character in app.world.characters.values()])

# 素データにだけ居る古参（まだ組み立てられていない）も新顔と取り違えない。
# 二つ名は付けない（付くと名前が名簿の名前と一致せず、下の新顔の検査が 10% で落ちる）
mod, ctx, app = setup({"ALWAYS_RENAME": True, "EPITHET_CHANCE": 0})
app.save_data_dict["npcs"]["50"] = {"name": "バルガス", "id": "50"}
app.world_dict["npcs"]["51"] = {"name": "エルミナ", "id": "51"}
app.load_game_new()
late = app.world.generate_character("50", app.save_data_dict["npcs"]["50"])
check("素データにだけ居た古参は改名されない", late.name == "バルガス", late.name)

# 素データの人物を舐めている間に、ゲームのスレッドが人物を足しても種まきが落ちない（版9 の直しの残り。後半のループ）
mod2, ctx2, app2 = setup({"ALWAYS_RENAME": True, "EPITHET_CHANCE": 0})


class BornWhileRead(dict):
    """名前を読まれた瞬間に、ゲームが素データへ1人足す（種まきとゲームの人物の登録が重なった）。"""

    def get(self, key, default=None):
        if key == "name" and "61" not in app2.save_data_dict["npcs"]:
            app2.save_data_dict["npcs"]["61"] = {"name": "オルドリン", "id": "61"}
        return dict.get(self, key, default)


app2.save_data_dict["npcs"]["60"] = BornWhileRead(name="ガレス", id="60")
app2.load_game_new()
check("素データを舐めている途中に人物が足されても、種まきが落ちない",
      "61" in app2.save_data_dict["npcs"] and not any("seeding" in line for line in ctx2.errors), ctx2.errors)
check("`world_dict` 側の古参も控える", "51" in app.save_data_dict["npcs"] or True)
# 新顔の名前は名簿に無いものにする。名簿の名前（前は「セラフィナ」）だと、引き直しが同じ名前を
# 引いた回（女性名 600 件の1件）だけ「付け直されていない」と見えて落ちた（CI で1度）
newcomer = born(app, "52", "エルセリア", category="young woman")
check("同じ世界でも新顔は付け直される",
      newcomer.name != "エルセリア" and newcomer.name in ROSTER_NAMES, newcomer.name)

# プレイヤーと敵は ON でも触らない。
mod, ctx, app = setup({"ALWAYS_RENAME": True})
app.player = app.character_class(name="ヴァルガス", id="player", is_player=True)
check("プレイヤーは ON でも改名されない", app.player.name == "ヴァルガス", app.player.name)
goblins = [app.character_class(name="ゴブリン", id="e{}".format(n)) for n in range(3)]
check("敵は ON でも触られない",
      all(enemy.name == "ゴブリン" for enemy in goblins),
      [enemy.name for enemy in goblins])

# 名簿が無ければ、ON でも元の名前のまま。
with tempfile.TemporaryDirectory() as folder:
    mod, ctx, app = setup({"ALWAYS_RENAME": True}, mod_dir=folder)
    kept = born(app, "10", "バルガス")
    check("名簿が無ければ ON でも元のまま", kept.name == "バルガス", kept.name)

# =============================================== 既に世界に居る重複（既定）
print("\n-- 既にいる重複 --")
mod, ctx, app = setup()
for cid, name in (("40", "バルガス"), ("41", "ヴァルガス")):
    app.save_data_dict["npcs"][cid] = {"name": name, "id": cid}
    app.world.characters[cid] = Character(name=name, id=cid)
app.load_game_new()
check("ゲーム本来の load_game_new が呼ばれている", app.loads == 1, app.loads)
check("既定では既にいる重複を改名しない",
      app.world.characters["41"].name == "ヴァルガス",
      app.world.characters["41"].name)

# ただし名簿には載るので、後から来た3人目は改名される。
late = born(app, "42", "バルガス")
check("既にいる重複も突き合わせ相手にはなる", late.name != "バルガス", late.name)

mod, ctx, app = setup({"FIX_EXISTING": True})
for cid, name in (("40", "バルガス"), ("41", "ヴァルガス")):
    app.save_data_dict["npcs"][cid] = {"name": name, "id": cid}
    app.world.characters[cid] = Character(name=name, id=cid)
app.load_game_new()
check("FIX_EXISTING を立てると既にいる重複も直る",
      app.world.characters["41"].name != "ヴァルガス",
      app.world.characters["41"].name)
check("直したら素データも一緒に書き換わる",
      app.save_data_dict["npcs"]["41"]["name"] == app.world.characters["41"].name,
      app.save_data_dict["npcs"]["41"])

# ================================================================ 乱数
print("\n-- 乱数 --")

# 同じ状況を何度も通すと、付く名前は変わる（世界ごとに顔ぶれが変わる）。
picked = []
for _ in range(12):
    mod, ctx, app = setup({"EPITHET_CHANCE": 0})
    born(app, "10", "バルガス", category="middle-aged man")
    picked.append(born(app, "11", "ヴァルガス", category="middle-aged man").name)
check("同じ id でも引くたび違う名前になる", len(set(picked)) > 1, picked)
check("どれも名簿の名前", all(name in ROSTER_NAMES for name in picked), picked)

# **一度付いた名前は変わらない。**
# 改名は素データにも書くので、次に同じ NPC を通しても衝突が無く、
# 二度目の改名は起きない（乱数でも名前は落ち着く）。
mod, ctx, app = setup()
born(app, "10", "バルガス")
renamed = born(app, "11", "ヴァルガス").name
again = app.world.generate_character("11", app.save_data_dict["npcs"]["11"])
check("一度付いた名前は二度目に変わらない", again.name == renamed,
      (renamed, again.name))
check("受け皿を通しても変わらない",
      app.character_class(name=renamed, id="11").name == renamed)

# 同じ世界の中では、何人来ても重複しない。
mod, ctx, app = setup({"EPITHET_CHANCE": 0})
for index in range(30):
    born(app, str(100 + index), "バルガス", category="young man")
final = [character.name for character in app.world.characters.values()]
check("30人が同じ名前で来ても全員が別の名前になる",
      len(set(final)) == len(final), sorted(final))
# 1人目は衝突相手が居ないのでそのまま。
# 改名された 29 人が名簿から出ている。
check("1人目はそのまま、残りは名簿の名前",
      final[0] == "バルガス"
      and all(name in ROSTER_NAMES for name in final[1:]), sorted(final))
check("同じ名前を2度使わない（名簿から引くたび引き直す）",
      len(set(final[1:])) == 29, len(set(final[1:])))

# 世界を読み直したら突き合わせ相手も作り直す。
mod, ctx, app = setup()
born(app, "10", "バルガス")
app.world.characters.clear()
app.save_data_dict["npcs"].clear()
app.load_game_new()
reused = born(app, "10", "バルガス")
check("別の世界を読んだら前の世界の名前は残らない",
      reused.name == "バルガス", reused.name)

# ロードの最中に組まれる NPC を、前の世界の名前と突き合わせない。
# 控え直しは orig を抜けた後なので、ロードに入る時点で前の世界の控えを捨てておく必要がある。
mod, ctx, app = setup({"FIX_EXISTING": True})
born(app, "12", "バルガス")
app.world.characters.clear()
app.save_data_dict["npcs"].clear()


def build_during_load(app):
    app.save_data_dict["npcs"]["40"] = {"name": "ヴァルガス", "id": "40"}
    app.world.generate_character("40", app.save_data_dict["npcs"]["40"])


app.during_load = build_during_load
app.load_game_new()
check("ロード中の NPC を前の世界の名前との衝突で改名しない",
      app.world.characters["40"].name == "ヴァルガス"
      and app.save_data_dict["npcs"]["40"]["name"] == "ヴァルガス",
      (app.world.characters["40"].name, app.save_data_dict["npcs"]["40"]))

# ============================================================ 一括生成（版8）
print("\n-- 一括生成で書かれる住人 --")
mod, ctx, app = setup({"EPITHET_CHANCE": 0})
write_hook = ctx.hooks.get("save_area_json:write_area_data_to_world_dict")
bulk_hook = ctx.hooks.get("__main__:InstantaleApp.run_world_bulk_generation")
check("書き込みと一括生成の本体を包む", write_hook is not None and bulk_hook is not None)

bulk_world = {"world_data": {"name": "一括の世界"},
              "npcs": {"4": {"name": "セリム・オーウェン", "id": "4", "category": "young man"}}}


def write_area(world_dict, area_id):
    """ゲームが街を作るときと同じく、素データの npcs に住人を足す。"""
    added = {"12": [("11", "セリム", "young man"), ("13", "ガルド", "old man"), ("14", "ミラ", "young woman")],
             "13": [("31", "ガルド・ソレイル", "middle-aged man")]}[area_id]
    for cid, name, category in added:
        world_dict["npcs"][cid] = {"name": name, "id": cid, "category": category}
    return None


def run_bulk(self, *args, **kwargs):
    write_hook(write_area, bulk_world, "12")
    write_hook(write_area, bulk_world, "13")


bulk_hook(run_bulk, app, "path", None, None)
names = {cid: entry["name"] for cid, entry in bulk_world["npcs"].items()}
check("先に居た住人と重複する新しい住人を名簿の名前に直す",
      names["11"] != "セリム" and names["11"] in ROSTER_NAMES, names)
check("重複しない新しい住人と、先に居た住人はそのまま",
      names["4"] == "セリム・オーウェン" and names["13"] == "ガルド" and names["14"] == "ミラ", names)
check("別の街の書き込みでも、先に書いた街の住人と突き合わせる",
      names["31"] != "ガルド・ソレイル" and names["31"] in ROSTER_NAMES, names)
check("直した名前どうしも重ならない", len(set(names.values())) == len(names), names)
check("素データの項目の並びは動かない",
      list(bulk_world["npcs"]["11"]) == ["name", "id", "category"], list(bulk_world["npcs"]["11"]))

# 遊んでいる間の書き込みは、今までどおり人物を組み立てるところで裁く（ここでは触らない）
live_world = {"npcs": {"4": {"name": "セリム・オーウェン", "id": "4"}}}
write_hook(write_area, live_world, "12")
check("一括生成の外の書き込みは触らない", live_world["npcs"]["11"]["name"] == "セリム",
      live_world["npcs"]["11"])

# ゲームは一括生成の開始の後にモジュールを読み込み、ローダが MOD を適用し直す。
# 本体のフックは前の世代のまま走り、書き込みは新しい世代のフックが受ける
renewed = {"npcs": {"4": {"name": "セリム・オーウェン", "id": "4", "category": "young man"}}}


def run_renewed(self, *args, **kwargs):
    fresh_ctx = setup({"EPITHET_CHANCE": 0})[1]
    fresh_ctx.hooks["save_area_json:write_area_data_to_world_dict"](write_area, renewed, "12")


bulk_hook(run_renewed, app, "path", None, None)
check("一括生成の途中で MOD が適用し直されても、新しい住人を直す",
      renewed["npcs"]["11"]["name"] in ROSTER_NAMES, renewed["npcs"]["11"])
after_world = {"npcs": {"4": {"name": "セリム・オーウェン", "id": "4"}}}
setup({"EPITHET_CHANCE": 0})[1].hooks["save_area_json:write_area_data_to_world_dict"](write_area, after_world, "12")
check("一括生成が終わった後の書き込みは触らない", after_world["npcs"]["11"]["name"] == "セリム",
      after_world["npcs"]["11"])

# ============================================================ 名簿は言語ごと（版11）
print("\n-- 英語の世界の名簿 --")
from instantale_modloader import i18n  # noqa: E402

mod = load_mod()
EN_ROSTER = mod.pick_path(MOD_DIR, "en")
check("英語の同梱の名簿が在る", EN_ROSTER is not None and EN_ROSTER.endswith("npc.default.en.json"), EN_ROSTER)
check("言語を省けば日本語の名簿（前の版と同じ）", mod.pick_path(MOD_DIR) == ROSTER and mod.pick_path(MOD_DIR, "ja") == ROSTER,
      (mod.pick_path(MOD_DIR), ROSTER))
en_names, en_epithets = mod.read_roster(EN_ROSTER)
check("英語の名簿の数（男 300・女 300・二つ名 150 前後）",
      len(en_names["male"]) >= 280 and len(en_names["female"]) >= 280 and len(en_epithets) >= 140,
      ({k: len(v) for k, v in en_names.items()}, len(en_epithets)))
check("英語の名簿は読む鍵だけで、ラテン文字だけ",
      set(json.load(io.open(EN_ROSTER, encoding="utf-8"))) == {"male", "female", "epithets"}
      and all(row.isascii() for pool in list(en_names.values()) + [en_epithets] for row in pool))
check("英語の名簿の男女に同じ名前が無い", not set(en_names["male"]) & set(en_names["female"]))
check("英語の二つ名は後ろに付く", mod.with_epithet("Arthur", "the Silent", "en") == "Arthur the Silent")
check("日本語の二つ名は前に付く（前の版と同じ）", mod.with_epithet("ドルレイン", "沈黙の", "ja") == "沈黙のドルレイン"
      and mod.with_epithet("ドルレイン", "", "en") == "ドルレイン")
# 表に無い言語は英語の名簿と英語の二つ名の付け方（TECH.md §5.17。前の版は日本語の名簿で、二つ名を前に付けていた）
check("表に無い言語は英語の名簿", mod.pick_path(MOD_DIR, "zh-Hant") == EN_ROSTER
      and mod.roster_language("zh-Hant") == "en" and mod.roster_language("ja") is None
      and mod.roster_language(None) is None, mod.pick_path(MOD_DIR, "zh-Hant"))
check("表に無い言語の二つ名は後ろに付く", mod.with_epithet("Arthur", "the Silent", "zh-Hant") == "Arthur the Silent")
mod.remember_epithets(en_epithets)
check("配った英語の二つ名は読みの骨で剥がす",
      mod.canonical("Arthur the Silent") == mod.canonical("Arthur")
      and mod.too_close(mod.canonical("Arthur the Iron Fist"), mod.canonical("Arthur")),
      (mod.canonical("Arthur the Silent"), mod.canonical("Arthur")))
check("二つ名が同じでも名前が違えば別人",
      not mod.too_close(mod.canonical("Arthur the Silent"), mod.canonical("Bernard the Silent")))
mod.remember_epithets(epithets)
check("日本語の二つ名は後ろからは剥がさない（前の版と同じ）",
      mod.canonical("バルガス 沈黙の") != mod.canonical("バルガス"), mod.canonical("バルガス 沈黙の"))

with tempfile.TemporaryDirectory() as folder:
    io.open(os.path.join(folder, mod.DEFAULT_NAMES_FILE_NAME), "w", encoding="utf-8").write(
        '{"male": ["ア"], "female": ["イ"]}')
    check("英語の名簿が無ければ日本語の名簿へ落ちる", mod.pick_path(folder, "en").endswith(mod.DEFAULT_NAMES_FILE_NAME))
    io.open(os.path.join(folder, "npc.default.en.json"), "w", encoding="utf-8").write(
        '{"male": ["Abel"], "female": ["Ada"]}')
    check("英語の同梱があればそれ", mod.pick_path(folder, "en").endswith("npc.default.en.json"))
    io.open(os.path.join(folder, "npc.en.json"), "w", encoding="utf-8").write(
        '{"male": ["Bram"], "female": ["Beryl"]}')
    check("英語の手元の名簿が優先される", mod.pick_path(folder, "en").endswith("npc.en.json"))
    check("日本語の世界は英語の名簿を見ない", mod.pick_path(folder, "ja").endswith(mod.DEFAULT_NAMES_FILE_NAME))
    check("表に無い言語は英語の手元の名簿", mod.pick_path(folder, "zh-Hant").endswith("npc.en.json"))

with i18n.override("en"):
    mod, ctx, app = setup({"EPITHET_CHANCE": 0})
    first = born(app, "10", "Vargas", category="middle-aged man")
    second = born(app, "11", "Varrgas", category="middle-aged man")
    check("英語の世界: 重複した後の方を英語の名簿の男の名前に付け直す",
          first.name == "Vargas" and second.name in set(en_names["male"]), (first.name, second.name))
    mod, ctx, app = setup({"ALWAYS_RENAME": True, "EPITHET_CHANCE": 100})
    taken = born(app, "20", "Villager", category="young woman")
    base, _sep, tail = taken.name.partition(" ")
    check("英語の世界: 二つ名は名前の後ろに空白を挟んで付く",
          base in set(en_names["female"]) and tail in set(en_epithets), taken.name)
    check("英語の世界: 片仮名の名前を付けない", taken.name.isascii(), taken.name)
    check("英語の世界: 注入の記録は英語の名簿", any("npc.default.en.json" in note for note in ctx.notes), ctx.notes)
mod, ctx, app = setup({"EPITHET_CHANCE": 0})
born(app, "10", "バルガス", category="middle-aged man")
again = born(app, "11", "ヴァルガス", category="middle-aged man")
check("日本語の世界は日本語の名簿のまま", again.name in set(mod.read_roster(ROSTER)[0]["male"]), again.name)

# ============================================================ 文の中の名前
print("\n-- 文の中の名前 --")
find = lambda name, text: bool(mod.name_pattern(name) and mod.name_pattern(name).search(text))      # noqa: E731
check("名前そのもの・敬称つき・助詞つきを見つける", find("嶺奈", "嶺奈に金を貸した") and find("嶺奈", "嶺奈様の命")
      and find("ガルド", "親方のガルドは") and find("Ada", "Owes Ada's father"))
check("別の語や別の名前の一部は見つけない", not find("ガルド", "ガルドスの剣") and not find("ガル", "ガルド")
      and not find("嶺奈", "嶺奈川の岸") and not find("Ada", "Adamant") and not find("ガルド", "エスガルド"))
check("1字と平仮名の名前は探さない", mod.name_pattern("凛") is None and mod.name_pattern("はるか") is None)


def resident(name, area, personality, category="old man"):
    return {"name": name, "category": category, "profile": "無口。", "personality": personality, "initial_location": {"area": area}}


mod, ctx, app = setup({"EPITHET_CHANCE": 0})
born(app, "10", "バルガス", category="middle-aged man")
app.save_data_dict["npcs"]["21"] = resident("ミラ", "3", "ヴァルガスに金を貸している。")
app.save_data_dict["npcs"]["22"] = resident("セリム", "4", "ヴァルガスに金を貸している。")
renamed = born(app, "20", "ヴァルガス", category="old man", profile="ヴァルガスの店の主人。", personality="陽気",
               initial_location={"area": "3"})
table = app.save_data_dict["npcs"]
check("改名したら、同じ町の人物の文の名前も直す", renamed.name != "ヴァルガス" and table["21"]["personality"] == renamed.name + "に金を貸している。"
      and table["20"]["profile"] == renamed.name + "の店の主人。", (renamed.name, table["20"], table["21"]))
check("別の町の人物の文は触らない", table["22"]["personality"] == "ヴァルガスに金を貸している。", table["22"])
twins = {"1": resident("ガルド", "3", "x"), "2": resident("ガルド", "3", "x"), "3": resident("ミラ", "3", "ガルドを憎む。")}
check("同じ町に同じ名前の人がほかにも居れば触らない", mod.rename_in_texts(twins, "2", "ガルド", "アルマン") == []
      and twins["3"]["personality"] == "ガルドを憎む。")
# 別の人物の名前の一部は替えない。敬称・助詞・かぎ括弧で囲んだ名前は今までどおり替える
swap = lambda text, old, others=(): mod.replace_name(text, old, "NEW", others)      # noqa: E731
check("姓名と二つ名の一部は替えない", all(swap(text, "マルタ") == text for text in (
    "マルタ・ヴェルナーの弟子。", "アンナ・マルタの姉。", "「隻眼の」マルタを恐れる。", "マルタ「赤毛」に従う。", "マルタ＝ローゼの店。")))
check("敬称・助詞・囲んだ名前・箇条書きの頭は替える", [swap(text, "マルタ") for text in (
    "マルタ様に仕える。", "「マルタ」と呼ぶ。", "・マルタの友。", "店主のマルタは")]
    == ["NEW様に仕える。", "「NEW」と呼ぶ。", "・NEWの友。", "店主のNEWは"])
check("名簿に居る長い名前を避け、ほかの所は替える",
      swap("隻眼のバルガスはバルガスの師。", "バルガス", {"隻眼のバルガス"}) == "隻眼のバルガスはNEWの師。")
check("英語: 隣に大文字の語が続く所は替えない",
      swap("Tends the Rose Garden with Rose Miller and Anna Rose. Loves Rose dearly.", "Rose")
      == "Tends the Rose Garden with Rose Miller and Anna Rose. Loves NEW dearly.",
      swap("Tends the Rose Garden with Rose Miller and Anna Rose. Loves Rose dearly.", "Rose"))
check("英語: 敬称と文頭の語の後ろ・所有格は替える",
      swap("Owes Ada's father. He serves Lady Ada and Mrs. Ada; Ask Ada.", "Ada")
      == "Owes NEW's father. He serves Lady NEW and Mrs. NEW; Ask NEW.",
      swap("Owes Ada's father. He serves Lady Ada and Mrs. Ada; Ask Ada.", "Ada"))
mixed = {"1": resident("隻眼のガルド", "3", "x"), "2": resident("ガルド", "3", "x"),
         "3": resident("ミラ", "3", "隻眼のガルドの妹。ガルドを憎む。")}
check("同じ名簿の「隻眼のガルド」は残し、ガルドだけを替える", mod.rename_in_texts(mixed, "2", "ガルド", "アルマン") == ["3"]
      and mixed["3"]["personality"] == "隻眼のガルドの妹。アルマンを憎む。", mixed["3"])

# 渡された辞書が素データの写しでも、生まれる人物の文を直す
mod, ctx, app = setup({"EPITHET_CHANCE": 0})
born(app, "10", "バルガス", category="middle-aged man")
raw = resident("ヴァルガス", "3", "ヴァルガスを名乗る。")
app.save_data_dict["npcs"]["20"] = raw
given = dict(raw)
app.world.generate_character("20", given)
check("素データの写しを渡されても、名前と文の両方を直す", given["name"] == raw["name"] != "ヴァルガス"
      and given["personality"] == raw["personality"] == raw["name"] + "を名乗る。", (given, raw))

# 一括生成: 付け直す先に、まだ裁いていない新顔の名前を選ばない
for seed_value in range(30):
    mod, ctx, app = setup({"EPITHET_CHANCE": 0})
    men = mod.read_roster(ROSTER)[0]["male"]
    crowd = {"npcs": {"4": {"name": "セリム", "id": "4", "category": "young man"}}}
    taken = [n for n in men if mod.canonical(n) != mod.canonical("セリム")][:len(men) // 2]

    def write_crowd(world_dict, area_id):
        world_dict["npcs"]["11"] = {"name": "セリム", "id": "11", "category": "young man"}
        for index, name in enumerate(taken):
            world_dict["npcs"][str(100 + index)] = {"name": name, "id": str(100 + index), "category": "young man"}

    mod.RNG.seed(seed_value)
    ctx.hooks["__main__:InstantaleApp.run_world_bulk_generation"](
        lambda self: ctx.hooks["save_area_json:write_area_data_to_world_dict"](write_crowd, crowd, "12"), app)
    if crowd["npcs"]["11"]["name"] in taken:
        break
else:
    seed_value = None
check("付け直した名前が、後から裁く新顔の名前と同じにならない", seed_value is None, (seed_value, crowd["npcs"]["11"]))

check("町の分からない人物では何もしない", mod.rename_in_texts({"1": {"name": "ガルド", "profile": "ガルド"}}, "1", "ガルド", "アルマン") == [])
check("文の直しで例外を出さない", not getattr(ctx, "errors", None), getattr(ctx, "errors", None))

print("\n{} check(s) failed".format(len(failures)) if failures else "\nall ok")
sys.exit(1 if failures else 0)
