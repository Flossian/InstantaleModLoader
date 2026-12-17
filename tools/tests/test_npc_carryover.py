# -*- coding: utf-8 -*-
"""323_npc_carryover を窓抜き・ゲーム抜きで通す。

    python tools/tests/test_wip_npc_carryover.py

  復号    … 素の JSON も XOR も読める。読めないものは None（例外にしない）
  名前    … 使えない字は潰す。世界の控えと違って**短い印は付けない**（ゲームの
            書いたフォルダ名と同じ文字列でなければ画像が見つからない）
  往復    … 書き出した zip を読み返すと 33項目が同じ順で戻る。画像と記憶も入る
  予約    … pending.json を書いて読める。同名の検査が効く。
            画面を開いたままでも、本体が書いた placed / saved を古い控えで消さない
  絞込    … 名前は部分一致、エリア・施設・職・分類・親密度は選択、レベルは下限
  立ち絵  … `image_src` は書いた機械の絶対パス。別の機械の世界を持ってきても
            `%LOCALAPPDATA%` から繋ぎ直して見つける
  居場所  … エクスポートの一覧は名前の隣に滞在中のエリア名と施設名を出す。
            同じものが zip にも入る（zip だけで誰だったか分かる）
  持ち物  … 持ち込まない（inventory / equipments は空で入る）
  改名    … 他の MOD（`120_`）に改名されたら、記録に残して実際の名前で知らせる
  社会関係… `403_` の相手の id を、置き先の世界の id へ名前で引き直す。
            置き先に居ない相手の項は落とす。
            書いたものは **403 自身のコード**（`normalize_bucket` と
            同じ引き方）で読み返せることまで見る
  取込    … ロードのフック（実行時の名簿がまだ空の状態）で NPC が
            雇える ModNPC として入り、adventurer_npcs に載り、記憶が写り、
            `status` が `placed` になる。2度目のロードでは増えない
  控え    … 保存の間はセーブにも世界の骨格にも出ない。ゲームの台帳を進めない。
            起動し直しても控えから戻り、次の主人公の世界には居ない
  外す    … 画面の「この世界から外す」は印だけ。ロードの後に外し、仲間・会話中などは次のロードまで待つ
  見送り  … 同名が居るときは作らず `skipped` にして、ゲーム内に1度出す
  保存    … 置いただけでは果たされていない。ゲームが保存したら印を付け、
            保存せずに終えた予約は次のロードで置き直す
"""
import collections
import importlib.util
import codecs
import io
import json
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
RUNTIME_DIR = os.path.join(ROOT, "runtime")
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "323_npc_carryover")
sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import gates, loads, modnpc        # noqa: E402
from instantale_modloader import npcs as npc_tools          # noqa: E402

failures = []


def check(label, ok, detail=""):
    if ok:
        print("  ok    {}".format(label))
    else:
        failures.append(label)
        print("  FAIL  {} {}".format(label, detail))


def load(name, path, package_dir=None):
    spec = importlib.util.spec_from_file_location(
        name, path,
        submodule_search_locations=[package_dir] if package_dir else None)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# `carryover` は tool.py と本体の両方が読む。単体で読めることも要件。
carryover = load("carryover", os.path.join(MOD_DIR, "carryover.py"))


# ---- ゲームの代役 ---------------------------------------------------------

class Facility:
    def __init__(self, facility_id, facility_type, name=None):
        self.id = facility_id
        self.facility_type = facility_type
        # 名前を持たない個体も居る（到着の知らせは種別の語に落とす）。
        if name is not None:
            self.name = name
        self.characters = []


class Node:
    def __init__(self, facilities):
        self.facilities = {f.id: f for f in facilities}


class Area:
    def __init__(self, area_id, name, size, facilities):
        self.id = area_id
        self.name = name
        self.size = size
        self.nodes = {"0": Node(facilities)}
        self.adventurer_npcs = []
        self.resident_npcs = []


class Character:
    def __init__(self, character_id, data):
        self.id = character_id
        self.name = data.get("name")
        self.config = dict(data.get("config") or {})
        self.job = data.get("job")


class World:
    def __init__(self, areas, save_data_dict):
        self.areas = areas
        self.characters = {}
        self._save = save_data_dict

    def generate_character(self, character_id, character_value):
        data = self._save["npcs"][character_id]      # 無い id は KeyError
        scores = data["ability_scores"]
        for key in ("strength", "dexterity", "constitution",
                    "intelligence", "wisdom", "charisma"):
            scores[key]
        character = Character(str(character_id), data)
        self.characters[str(character_id)] = character
        return character


class Player:
    def __init__(self, name):
        self.name = name


class App:
    def __init__(self, world, world_dict, save_data_dict):
        self.world = world
        self.world_dict = world_dict
        self.save_data_dict = save_data_dict
        self.player = Player("アーダ")
        self.game_variables = {"party": ["player"]}
        self.said = []
        self.moved = []
        self.saves = 0

    def add_text(self, context=None, *args, **kwargs):
        self.said.append(context)

    def move_npc_to_facility(self, character_id, character_instance,
                             target_facility, target_node=None,
                             register_facility=True):
        self.moved.append((str(character_id), getattr(target_facility, "id", None)))
        target_facility.characters.append(str(character_id))
        # 本体も居場所を実体に据える
        character_instance.location = target_facility
        character_instance.current_area = next(
            (area for area in self.world.areas.values()
             if any(target_facility in node.facilities.values() for node in area.nodes.values())), None)

    def save_game(self, *args, **kwargs):
        self.saves += 1


class FakeCtx:
    def __init__(self, out_dir, state_dir):
        self.out_dir = out_dir
        self.state_dir = state_dir
        self.hooks = {}
        self.errors = []
        self.logs = []

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    # ログは本物の `ctx.logger` をそのまま借りる。
    _mod = None
    # 本物の ctx は apply() の間、フォルダ名を返す（窓口に名乗る名前）。
    mod_name = os.path.basename(MOD_DIR)

    def logger(self, name, **kw):
        import instantale_modloader as _ml
        return _ml.ModContext.logger(self, name, **kw)

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        import instantale_modloader as _ml
        return _ml.read_json(path, default, report=self.log_exc)

    def write_json(self, path, data):
        import instantale_modloader as _ml
        return _ml.write_json(path, data, report=self.log_exc)

    def resolve(self, target):
        return None, None, None

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        # 例外の中身まで控える。名前だけだと、落ちた検査から原因へ辿れない。
        self.errors.append("{}: {}".format(msg, traceback.format_exc().strip()
                                           .splitlines()[-1]))

    def wrap(self, target, **kw):
        """本物と同じく包みを重ねる（後から包んだものが外側）。ローダの窓口 `choices` も保存を包むため。"""
        def decorator(func):
            inner = self.hooks.get(target)
            if inner is None:
                self.hooks[target] = func
            else:
                def layered(orig, *args, _outer=func, _inner=inner, **kwargs):
                    return _outer(lambda *a, **k: _inner(orig, *a, **k), *args, **kwargs)
                self.hooks[target] = layered
            return func
        return decorator


def npc_record(name, npc_id, job="adventure", level=30, inventory=None,
               image_src=None):
    """セーブの形（33項目・この順）で1体。"""
    data = json.loads(json.dumps(npc_tools.NEW_NPC_TEMPLATE))
    data.update({
        "name": name, "id": str(npc_id), "category": "young man",
        "profile": "{}の経歴。".format(name), "personality": "静か。",
        "look_description": "背が高い。", "speech_style": "淡々と話す。",
        "job": job, "experience_level": level, "age": 20,
        "inventory": dict(inventory or {}),
        "image_src": dict(image_src or {"base_normal": None,
                                        "base_upscaled": None,
                                        "fullbody": None, "opponent": None,
                                        "face": None}),
        "relationship": {"player": {"affinity": 40,
                                    "affinity_text": ["仲間だと感じている", "魅力を感じている"],
                                    "relationship": ["初対面"],
                                    "conversation_count": 3}},
        "life_log": ["旅に出た"],
        "config": {"level_of_detail": 2, "is_player": False,
                   "is_dead": False, "difficulty_level": 20},
    })
    for key in ("strength", "dexterity", "constitution",
                "intelligence", "wisdom", "charisma"):
        data["ability_scores"][key] = 10
    return data


#: セーブの `areas`（居場所の名前を引くのに要る形だけ）。
SAVE_AREAS = {
    "0": {"id": "0", "name": "始まりの泥濘", "size": "town",
          "nodes": {"0": {"facilities": {
              "1": {"id": "1", "name": "泥濘のギルド", "facility_type": "guild"},
              "2": {"id": "2", "name": "灯り亭", "facility_type": "inn"}}}}},
    "1": {"id": "1", "name": "忘れられた坑道", "size": "dungeon", "nodes": {}},
}


def new_process():
    """ゲームを起動し直した形にする（登録簿が空。控えのファイルは残る）。"""
    modnpc.purge()


def build_app(npcs, index=None, keep_state=False):
    """世界を1つ組む。`keep_state` は同じ周回の読み直し（ローダの控えを残す）。"""
    new_process()
    if not keep_state and modnpc.store() is not None:
        for key in list(STATE_KEYS):
            modnpc.store().save(key, {})
    save = {"npcs": {str(k): v for k, v in npcs.items()},
            "index": dict(index or {"npc": 40, "item": 100, "area": 3})}
    areas = {"0": Area("0", "始まりの泥濘", "town",
                       [Facility("0", "entrance"), Facility("1", "guild",
                                                           "泥濘のギルド"),
                        Facility("2", "inn", "灯り亭")]),
             "1": Area("1", "忘れられた坑道", "dungeon",
                       [Facility("3", "entrance")]),
             # 名前を持たない施設（到着の知らせが種別の語に落ちる側）。
             "2": Area("2", "灰の交易都市", "city",
                       [Facility("4", "inn")])}
    world = World(areas, save)
    # 実機ではロードの時点で `world.characters` が埋まっている。
    # ここが空だと `npcs.npc_stores` が素データの辞書を見分けられない
    # （既存の character id を鍵に持つ辞書か、で判別している）。
    for npc_id, record in save["npcs"].items():
        world.characters[str(npc_id)] = Character(str(npc_id), record)
    world_dict = {"npcs": dict(save["npcs"]),
                  "index": dict(save["index"]),
                  "areas": {"0": {"adventurer_npcs": [], "resident_npcs": []},
                            "1": {"adventurer_npcs": []},
                            "2": {"adventurer_npcs": [], "resident_npcs": []}}}
    return App(world, world_dict, save)


#: 検査で使う周回の鍵（`build_app` が控えを空に戻す先）。
STATE_KEYS = ["アルカディア×アーダ", "アルカディア×ベルタ"]

tmp = tempfile.mkdtemp(prefix="npc_carryover_test_")
try:
    data_root = os.path.join(tmp, "game")
    state_dir = os.path.join(tmp, "state")
    out_dir = os.path.join(tmp, "out")
    os.environ["IML_INSTANTALE_DATA"] = data_root
    os.environ["IML_ROOT"] = ROOT
    os.environ["IML_STATE_DIR"] = state_dir

    # ---- 世界を2つこしらえる（元と置き先）---------------------------------
    source = {"0": npc_record("重装のハンス", 0,
                              inventory={"item_27": {"name": "使い古された短剣"},
                                         "item_28": {"name": "薬草"}}),
              "1": npc_record("星読みのリリア", 1, job="inn", level=12)}
    source["0"]["equipments"] = {"weapon": "item_27"}
    source["0"]["current_area"] = "0"
    source["0"]["current_location"] = "1"          # 泥濘のギルド
    # リリアは current_* が空で initial_location にだけ入っている個体
    source["1"]["initial_location"] = {"area": "0", "node": None, "facility": "2"}
    target = {"0": npc_record("先住のバルガス", 0)}

    for world, npcs, counters in (("世界H", source, {"npc": 2, "item": 30}),
                                  ("アルカディア", target, {"npc": 1, "item": 5})):
        folder = os.path.join(carryover.saves_dir(), world)
        os.makedirs(folder, exist_ok=True)
        payload = json.dumps({"npcs": npcs, "index": counters,
                              "areas": SAVE_AREAS,
                              "world_data": {"world_name": world}},
                             ensure_ascii=False).encode("utf-8")
        with io.open(carryover.save_path(world), "wb") as fh:
            fh.write(carryover.xor(payload))       # 実物と同じ難読化
        # 立ち絵を置く
        chars = carryover.characters_dir(world, "重装のハンス")
        os.makedirs(chars, exist_ok=True)
        for image in ("face_image.png", "fullbody.png"):
            with io.open(os.path.join(chars, image), "wb") as fh:
                fh.write(b"\x89PNG" + image.encode("ascii"))
    # image_src は絶対パス（実セーブと同じ形）
    hans_dir = carryover.characters_dir("世界H", "重装のハンス")
    source["0"]["image_src"] = {
        "base_normal": None, "base_upscaled": None,
        "fullbody": os.path.join(hans_dir, "fullbody.png"),
        "opponent": None,
        "face": os.path.join(hans_dir, "face_image.png")}
    payload = json.dumps({"npcs": source, "index": {"npc": 2, "item": 30},
                          "areas": SAVE_AREAS,
                          "world_data": {"world_name": "世界H"}},
                         ensure_ascii=False).encode("utf-8")
    with io.open(carryover.save_path("世界H"), "wb") as fh:
        fh.write(carryover.xor(payload))

    print("-- 復号と場所")
    check("XOR のセーブを読める",
          len(carryover.npcs_of(carryover.read_save("世界H"))) == 2)
    plain = os.path.join(carryover.saves_dir(), "素", "savedata.json")
    os.makedirs(os.path.dirname(plain), exist_ok=True)
    io.open(plain, "w", encoding="utf-8").write('{"npcs": {}}')
    check("素の JSON も読める", carryover.read_save("素") == {"npcs": {}})
    io.open(plain, "wb").write(b"\x00\x01\x02")
    check("読めないセーブは None（例外にしない）", carryover.read_save("素") is None)
    check("世界の一覧に出る",
          set(carryover.list_worlds()) == {"世界H", "アルカディア", "素"},
          carryover.list_worlds())

    print("-- 好感度の読み方")
    check("float の好感度は切り捨てた int で読む（ローダの npcs.affinity_value と同じ）",
          carryover.affinity_of({"relationship": {"player": {
              "affinity": 42.7, "affinity_text": ["好意がある", "魅力"]}}}) == (42, "好意がある"),
          carryover.affinity_of({"relationship": {"player": {"affinity": 42.7}}}))
    check("真偽値は好感度として読まない",
          carryover.affinity_of({"relationship": {"player": {"affinity": True}}}) == (None, ""))

    print("-- 名前をファイル名に")
    check("普通の名前はそのまま", carryover.safe_name("重装のハンス") == "重装のハンス")
    check("使えない字は潰す", carryover.safe_name('a/b:c') == "a_b_c",
          carryover.safe_name("a/b:c"))
    check("短い印は付けない（世界の控えとは別）",
          "-" not in carryover.safe_name("a/b"), carryover.safe_name("a/b"))
    check("予約デバイス名は避ける", carryover.safe_name("CON") == "_CON")

    print("-- 書き出しと読み返し")
    export_dir = os.path.join(carryover.carryover_dir(state_dir), "世界H")
    dest = carryover.free_path(export_dir, "重装のハンス")
    carryover.export(source["0"], "世界H", "0", dest,
                     extra={"profile": {"name": "重装のハンス", "profile": "覚えた人物像"}})
    package = carryover.read_package(dest)
    check("読み返せる", package is not None and package.name == "重装のハンス")
    check("33項目が同じ順で戻る",
          list(package.npc) == list(source["0"]),
          list(package.npc)[:5])
    check("画像も入る", sorted(package.images) == ["face_image.png", "fullbody.png"],
          sorted(package.images))
    check("記憶も入る", package.extra.get("profile", {}).get("profile") == "覚えた人物像")
    check("元の辞書は触られていない",
          source["0"]["display_position_in_battle"] is None
          and source["0"]["relationship"]["player"]["affinity"] == 40)
    check("親密度を読める（配列の先頭）",
          package.affinity == (40, "仲間だと感じている"), package.affinity)
    check("レベルと職を読める",
          (package.level, package.job) == (30, "adventure"))
    second = carryover.free_path(export_dir, "重装のハンス")
    check("同じ名前は連番になる", second.endswith("(2).zip"), second)
    bad = os.path.join(export_dir, "壊れもの.zip")
    io.open(bad, "wb").write(b"not a zip")
    check("壊れた zip は None（一覧を止めない）", carryover.read_package(bad) is None)
    # 世界名とフォルダ名が食い違う世界。image_src の無い人物の立ち絵はフォルダ名の側で探す
    unnamed = json.loads(json.dumps(source["0"]))
    unnamed["name"] = "絵の在りかの検査"
    unnamed["image_src"] = {"base_normal": None, "fullbody": None, "face": None}
    picture_dir = carryover.characters_dir("食い違うフォルダ", "絵の在りかの検査")
    os.makedirs(picture_dir, exist_ok=True)
    io.open(os.path.join(picture_dir, "face_image.png"), "wb").write(b"png")
    split_dest = carryover.free_path(os.path.join(state_dir, "split_export_check"), "絵の在りかの検査")   # 一覧の検査と分ける
    carryover.export(unnamed, "食い違う世界名", "9", split_dest, image_world="食い違うフォルダ")
    split = carryover.read_package(split_dest)
    check("立ち絵はフォルダ名の側から入り、書き出し元は世界名のまま（image_world）",
          split is not None and "face_image.png" in split.images
          and split.source_world == "食い違う世界名",
          (split and sorted(split.images), split and split.source_world))
    check("一覧は読めるものだけ（壊れた zip を飛ばす）",
          [p.name for p in carryover.list_packages(
              carryover.carryover_dir(state_dir))] == ["重装のハンス"],
          [p.name for p in carryover.list_packages(
              carryover.carryover_dir(state_dir))])

    print("-- 立ち絵の在り処")
    hans_folder = carryover.characters_dir("世界H", "重装のハンス")
    check("記録どおりの場所を見つける",
          carryover.image_dir_of(source["0"], "世界H") == hans_folder,
          carryover.image_dir_of(source["0"], "世界H"))
    # 別の機械で作られた世界を持ってきた形（`image_src` が他人のユーザー名を指す）。
    # 実データがこの形で、ある世界では 95人中 93人が別の機械のユーザーフォルダを指していた。
    foreign = json.loads(json.dumps(source["0"]))
    foreign["image_src"] = {
        key: (value.replace(data_root, r"C:\Users\Owner\AppData\Local\Darmabeko\Instantale")
              if isinstance(value, str) and value else value)
        for key, value in foreign["image_src"].items()}
    check("別の機械のパスは繋ぎ直して見つける",
          carryover.image_dir_of(foreign, "世界H") == hans_folder,
          carryover.image_dir_of(foreign, "世界H"))
    check("繋ぎ直しは worlds から後ろを残す",
          carryover.local_path(
              r"C:\Users\Owner\AppData\Local\Darmabeko\Instantale"
              r"\worlds\X\characters\Y\face_image.png").endswith(
                  os.path.join("worlds", "X", "characters", "Y", "face_image.png")))
    check("目印の無いパスはそのまま",
          carryover.local_path(r"D:\somewhere\a.png") == r"D:\somewhere\a.png")
    check("繋ぎ直しても在る画像だけを持ち出す",
          sorted(name for _p, name in carryover.image_files("世界H", foreign))
          == ["face_image.png", "fullbody.png"])
    check("絵の無い NPC はフォルダ無し（空文字）",
          carryover.image_dir_of({"name": "まだ絵の無い者",
                                  "image_src": {"face": None}}, "世界H") == "")

    print("-- 居た場所")
    save_v = carryover.read_save("世界H")
    check("current_* から引ける",
          carryover.location_of(save_v, source["0"]) == ("始まりの泥濘", "泥濘のギルド"),
          carryover.location_of(save_v, source["0"]))
    check("initial_location からも引ける",
          carryover.location_of(save_v, source["1"]) == ("始まりの泥濘", "灯り亭"),
          carryover.location_of(save_v, source["1"]))
    check("引けないものは空",
          carryover.location_of(save_v, {"name": "どこにも居ない"}) == ("", ""))

    print("-- 画面（tool.py）")
    sys.path.insert(0, MOD_DIR)
    tool = load("carryover_tool", os.path.join(MOD_DIR, "tool.py"))
    # フォルダ名とセーブの中の世界名が食い違う世界（ゲームの中の本体は世界名で照らす）
    renamed_folder = os.path.join(carryover.saves_dir(), "改名前")
    os.makedirs(renamed_folder, exist_ok=True)
    with io.open(os.path.join(renamed_folder, "savedata.json"), "wb") as fh:
        fh.write(carryover.xor(json.dumps(
            {"npcs": {"0": {"name": "改名の先住者"}}, "index": {"npc": 1},
             "world_data": {"world_name": "改名後の世界"}}, ensure_ascii=False).encode("utf-8")))
    model = tool.Model()
    check("世界の一覧はセーブの中の世界名で出す（フォルダ名ではない）",
          "改名後の世界" in model.worlds and "改名前" not in model.worlds, model.worlds)
    check("世界名で選んでもフォルダのセーブを読む",
          model.collides("改名の先住者", "改名後の世界") is True
          and model.open_world("改名後の世界") and model.folder == "改名前")
    check("世界を開ける", model.open_world("世界H"))
    rows = model.rows()
    check("一覧が出る", len(rows) == 2, rows)
    hans_row = next(r for r in rows if r[1] == "重装のハンス")
    check("名前の隣に居場所が並ぶ",
          (hans_row[2], hans_row[3]) == ("始まりの泥濘", "泥濘のギルド"), hans_row)
    check("エリアと施設の選択肢を集める",
          model.places() == (["始まりの泥濘"], ["泥濘のギルド", "灯り亭"]),
          model.places())
    check("エリアで絞れる",
          [r for r in rows if tool.same(r[2], "始まりの泥濘")] == rows)
    check("施設で絞れる",
          len([r for r in rows if tool.same(r[3], "泥濘のギルド")]) == 1)
    check("名前は部分一致", tool.matches("重装のハンス", "ハンス")
          and not tool.matches("重装のハンス", "リリア"))
    keys = sorted(["64", "7", "", "100 盟友だと思っている", "40 多少の好意がある", "adventure"],
                  key=tool.sort_value)
    check("見出しの並べ替えは数字で始まる欄を数で、空欄を末尾に",
          keys == ["7", "40 多少の好意がある", "64", "100 盟友だと思っている", "adventure", ""], keys)
    check("職は選択", tool.same("adventure", "adventure")
          and tool.same("adventure", tool.ANY) and not tool.same("inn", "adventure"))
    check("レベルは下限", tool.at_least(30, "30") and not tool.at_least(12, "30")
          and tool.at_least(12, ""))
    check("親密度の語彙はセーブから拾う",
          model.affinity_texts() == ["仲間だと感じている"], model.affinity_texts())
    done, failed = model.export(["1"])
    check("チェックした分を書き出せる", done == 1 and not failed, failed)
    model.reload_packages()
    check("書き出したものが一覧に出る",
          "星読みのリリア" in [p.name for p in model.packages])
    lilia = next(p for p in model.packages if p.name == "星読みのリリア")
    check("zip にも居場所が入る（誰だったかが zip だけで分かる）",
          lilia.where == ("始まりの泥濘", "灯り亭"), lilia.where)

    check("元の世界には同名が居る（検査が効く）",
          model.collides("星読みのリリア", "世界H") is True)
    check("置き先には居ない", model.collides("星読みのリリア", "アルカディア") is False)
    check("読めない世界は検査できない（None）",
          model.collides("だれか", "素") is None)
    model.reserve(lilia, "アルカディア",
                  {"memory": True, "relationship": True, "life_log": False})
    check("予約が書かれる", os.path.isfile(carryover.pending_path(state_dir)))
    check("予約を読み返せる",
          carryover.load_pending(state_dir)[0]["target_world"] == "アルカディア")
    pending_file = carryover.pending_path(state_dir)
    with io.open(pending_file, "rb") as fh:
        pending_bytes = fh.read()
    with io.open(pending_file, "wb") as fh:
        fh.write(codecs.BOM_UTF8 + pending_bytes)
    check("BOM 付きでも読める",
          carryover.load_pending(state_dir, strict=True)[0]["target_world"] == "アルカディア")
    with io.open(pending_file, "wb") as fh:
        fh.write(pending_bytes[:len(pending_bytes) // 2])          # 書きかけで壊れた控え
    broken = io.open(pending_file, "rb").read()
    try:
        model.reserve(lilia, "アルカディア", {"memory": False})
        refused = False
    except carryover.PendingUnreadable:
        refused = True
    check("在るのに読めない控えには予約を書き足さない（空に倒して消さない）",
          refused and io.open(pending_file, "rb").read() == broken)
    check("  → strict でなければ空として読む（表示の側）", carryover.load_pending(state_dir) == [])
    with io.open(pending_file, "wb") as fh:
        fh.write(pending_bytes)

    print("-- 取り込み（ゲームの中）")
    hans = next(p for p in model.packages if p.name == "重装のハンス")
    model.reserve(hans, "アルカディア",
                  {"memory": True, "relationship": True, "life_log": True})
    # 記憶の受け皿（311_ が入っている世界を演じる）
    os.makedirs(os.path.join(state_dir, "npc_profiles"), exist_ok=True)
    # 311_ はこの世界の控えを既に読んで覚えている（同じプロセスで遊んでいた）。
    # 323 がファイルを直に書くと、311_ が次に保存したとき持ち込んだ記憶が消える
    from instantale_modloader import state as loader_state

    class StoreCtx:
        def __init__(self, root):
            self.state_dir = root

        def state_path(self, *parts):
            path = os.path.join(self.state_dir, *parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            return path

        def read_json(self, path, default=None):
            try:
                return json.load(io.open(path, encoding="utf-8"))
            except (OSError, ValueError):
                return default

        def write_json(self, path, data, **kw):
            io.open(path, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False))
            return True

    profile_owner = loader_state.WorldStore(StoreCtx(state_dir), "npc_profiles")
    profile_owner.load("アルカディア")["0"] = {"profile": "先住の記録"}
    check("自分の控えは台帳に載る", loader_state.owner_of("npc_profiles") is profile_owner)
    check("読むだけの控えは載らない",
          loader_state.WorldStore(StoreCtx(state_dir), "npc_profiles", own=False)
          is not None and loader_state.owner_of("npc_profiles") is profile_owner)

    ctx = FakeCtx(out_dir, state_dir)
    mod = load("npc_carryover_mod", os.path.join(MOD_DIR, "npc_carryover.py"),
               package_dir=MOD_DIR)
    # ローダの窓口 `loads` の包みは1つの世代に1枚。この偽の ctx に包みを渡すため、前の登録を忘れさせる
    gates.reset_all()
    # 保存の関所はゲームの `save_game` に当てるもので、偽の環境には無い。立っていることにする。
    modnpc.gate_is_live = lambda: True
    mod.apply(ctx)
    check("ロードと新規開始の両方で窓口 loads に登録する",
          all("323_npc_carryover" in loads.owners(kind) for kind in mod.LOAD_KINDS)
          and all(loads.TARGETS[kind] in ctx.hooks for kind in mod.LOAD_KINDS),
          ([loads.owners(kind) for kind in mod.LOAD_KINDS], sorted(ctx.hooks)))

    app = build_app(target, index={"npc": 1, "item": 5})
    app.world_dict["world_data"] = {"world_name": "アルカディア"}
    app.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    # 実機のロード直後は `world.characters` がまだ埋まっていない
    # （1回目は1件だけだった）。素データを見分けられるかは
    # ローダ側の `npc_stores` の仕事だが、ここを空にしておかないと
    # その経路を通らない。
    app.world.characters.clear()
    hook = ctx.hooks[loads.TARGETS[loads.NEW_GAME]]
    hook(lambda _self, *a, **k: None, app)

    made = [npc_id for npc_id in app.save_data_dict["npcs"] if npc_id != "0"]
    check("2人とも世界に入る", len(made) == 2, sorted(app.save_data_dict["npcs"]))
    brought = {app.save_data_dict["npcs"][i]["name"]: i for i in made}
    check("名前で引ける", set(brought) == {"重装のハンス", "星読みのリリア"}, sorted(brought))
    hans_id = brought["重装のハンス"]
    record = app.save_data_dict["npcs"][hans_id]
    check("雇える ModNPC として入る",
          all(modnpc.owner_of_id(i) == mod.OWNER and modnpc.is_hireable(i) for i in made), made)
    check("遊んでいる間は素データの両方に居る（骨格に居ないと詳細の生成で落ちる。§3.106）",
          all(i in app.save_data_dict["npcs"] and i in app.world_dict["npcs"] for i in made),
          (sorted(app.save_data_dict["npcs"]), sorted(app.world_dict["npcs"])))
    check("最後の手段に落ちずに generate_character が通る",
          all(i in app.world.characters for i in made),
          sorted(app.world.characters))
    check("項目の並びが崩れない",
          list(record) == list(npc_tools.NEW_NPC_TEMPLATE), list(record)[:6])
    check("ゲームの採番の台帳を進めない",
          app.save_data_dict["index"]["npc"] == 1 and app.world_dict["index"]["npc"] == 1,
          (app.save_data_dict["index"], app.world_dict["index"]))
    # 持ち物と装備は持ち込まない（アイテムの id は世界ごとの台帳で振られる。
    # 実データ369体の `equipments` は全て空だった）。
    check("持ち物は持ち込まない", record["inventory"] == {}, record["inventory"])
    check("装備も持ち込まない", record["equipments"] == {}, record["equipments"])
    check("好感度を引き継ぐ", record["relationship"]["player"]["affinity"] == 40)
    check("経歴を引き継ぐ", record["life_log"] == ["旅に出た"])
    lilia_id = brought["星読みのリリア"]
    check("経歴を切ったほうは空",
          app.save_data_dict["npcs"][lilia_id]["life_log"] == [])
    check("いま居る場所は空に戻す",
          record["location"] == {"area": None, "node": None, "facility": None})
    check("画像を置き先の世界へ展開する",
          os.path.isfile(os.path.join(
              carryover.characters_dir("アルカディア", "重装のハンス"),
              "face_image.png")))
    check("image_src を貼り替える",
          (record["image_src"]["face"] or "").startswith(
              carryover.characters_dir("アルカディア", "重装のハンス")),
          record["image_src"]["face"])
    placed_areas = {a for a in ("0", "2")
                    if hans_id in app.world_dict["areas"][a]["adventurer_npcs"]}
    check("adventurer_npcs に載る", placed_areas, app.world_dict["areas"])
    check("ダンジョンには置かない",
          hans_id not in app.world_dict["areas"]["1"]["adventurer_npcs"])
    check("ギルドか宿に置く",
          all(f in ("1", "2", "4") for _c, f in app.moved), app.moved)
    # 到着の知らせは「〈エリア名〉の〈場所名〉へ」。
    # 場所は種別の語（「ギルド」）ではなく施設そのものの名前を出す。
    refresh = ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"]
    refresh(lambda _self, *a, **k: None, app)
    arrivals = [text for text in app.said if "流れて来た" in (text or "")]
    # 置き先は乱数なので施設は決め打たない。
    # 見るのは「エリア名 + 施設そのものの名前」で書かれていること。
    check("到着の知らせは〈エリア名〉の〈場所名〉で書く",
          len(arrivals) == 2
          and all(any(spot in text for spot in
                      ("始まりの泥濘の泥濘のギルドへ", "始まりの泥濘の灯り亭へ",
                       "灰の交易都市の宿へ"))
                  for text in arrivals),
          arrivals)
    profiles = json.load(io.open(
        os.path.join(state_dir, "npc_profiles", "アルカディア.json"),
        encoding="utf-8"))
    check("記憶を新しい id で写す",
          profiles.get(hans_id, {}).get("profile") == "覚えた人物像", profiles)
    check("311_ の覚えている控えにも載る（次に 311_ が保存しても消えない）",
          profile_owner.cached("アルカディア").get(hans_id, {}).get("profile") == "覚えた人物像"
          and profile_owner.cached("アルカディア").get("0") == {"profile": "先住の記録"},
          profile_owner.cached("アルカディア"))
    profile_owner.save("アルカディア")
    profiles = json.load(io.open(
        os.path.join(state_dir, "npc_profiles", "アルカディア.json"), encoding="utf-8"))
    check("311_ が保存した後も持ち込んだ記憶が残る",
          profiles.get(hans_id, {}).get("profile") == "覚えた人物像" and "0" in profiles,
          sorted(profiles))
    rows = carryover.load_pending(state_dir)
    check("予約が placed になる",
          all(row["status"] == carryover.PLACED for row in rows),
          [row["status"] for row in rows])

    print("-- 保存に残らない・読み直しで戻る")

    def on_disk(app_):
        """保存の間に見える形（ゲームが書き出すもの）。"""
        hidden = modnpc.hide(app_)
        try:
            return json.dumps([app_.save_data_dict, app_.world_dict,
                               list(app_.world.characters),
                               [area.adventurer_npcs for area in app_.world.areas.values()]],
                              ensure_ascii=False)
        finally:
            modnpc.restore(app_, hidden)

    check("保存の間はセーブにも世界の骨格にも出ない",
          "mod:" not in on_disk(app) and "重装のハンス" not in on_disk(app), on_disk(app)[:200])
    check("保存の後は居る", all(i in app.save_data_dict["npcs"] for i in made))
    app.world.characters[hans_id].relationship = {
        "player": {"affinity": 77, "affinity_text": ["信頼している"],
                   "relationship": ["初対面"], "conversation_count": 4}}
    modnpc.snapshot_all(app)

    def reloaded(player_name):
        """起動し直して、同じ世界を読んだ形。"""
        app_ = build_app({"0": npc_record("先住のバルガス", 0)},
                         index={"npc": 1, "item": 5}, keep_state=True)
        app_.player = Player(player_name)
        for data in (app_.world_dict, app_.save_data_dict):
            data["world_data"] = {"world_name": "アルカディア"}
        ctx.hooks[loads.TARGETS[loads.LOAD]](lambda _self, *a, **k: None, app_)
        return app_

    again = reloaded("アーダ")
    check("起動し直しても、控えから同じ id で戻る（置き直しで増えない）",
          sorted(i for i in again.save_data_dict["npcs"] if i != "0") == sorted(made),
          sorted(again.save_data_dict["npcs"]))
    check("好感度も続きから", (again.save_data_dict["npcs"].get(hans_id) or {}).get(
        "relationship", {}).get("player", {}).get("affinity") == 77, again.save_data_dict["npcs"].get(hans_id))
    check("名簿にも戻る", any(hans_id in area.adventurer_npcs for area in again.world.areas.values()))
    rows = carryover.load_pending(state_dir)
    check("戻った人の予約は保存済みの印が付く", all(row.get("saved") for row in rows), rows)
    other = reloaded("ベルタ")
    check("次の主人公の世界には居ない", list(other.save_data_dict["npcs"]) == ["0"],
          sorted(other.save_data_dict["npcs"]))
    for row in rows:
        row.pop("saved", None)
    carryover.save_pending(state_dir, rows)

    print("-- この世界から外す")
    refresh = ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"]
    kept_before = json.loads(json.dumps(rows))

    def show(app_, buttons=()):
        """選択肢の組み直し。ロードの後の最初の1回は `from_save`（窓口）なので外れない。"""
        app_.buttons = list(buttons) or [{"text": "待つ", "spec": {"cls_name": "Wait", "args": []}}]
        app_.party = getattr(app_, "party", {"player": None})
        refresh(lambda _self, *a, **k: None, app_)

    def hans_row():
        return next(row for row in carryover.load_pending(state_dir) if row.get("npc_id") == hans_id)

    model.reload_pending()
    model.worlds = [w for w in model.worlds if w != "アルカディア"] + ["アルカディア"]
    target_row = next(row for row in model.pending if row.get("npc_id") == hans_id)
    check("世界に居る人の記録は消せない", model.drop([target_row]) == 0 and hans_row())
    asked = model.ask_to_leave(next(r for r in model.pending if r.get("npc_id") == hans_id))
    check("印を付けられる", asked and hans_row().get(carryover.LEAVE_KEY) is True, hans_row())
    model.ask_to_leave(next(r for r in model.pending if r.get("npc_id") == hans_id), False)
    check("ロードの前なら取り消せる", carryover.LEAVE_KEY not in hans_row(), hans_row())
    model.ask_to_leave(next(r for r in model.pending if r.get("npc_id") == hans_id))
    old_style = {"status": carryover.PLACED, "npc_id": "41", "target_world": "アルカディア"}
    check("版8までに置いた人（数字の id）は対象にしない",
          not carryover.can_leave(old_style) and not model.in_world(old_style))

    blockers = (
        ("仲間", lambda a: setattr(a, "party", {"player": None, hans_id: object()}), ()),
        ("会話の相手", lambda a: setattr(a, "in_conversation", hans_id), ()),
        ("戦闘中", lambda a: setattr(a, "in_battle", True), ()),
        ("預かり", lambda a: setattr(a, "original_party", {hans_id: object()}), ()),
        ("保存の途中", lambda a: setattr(a, modnpc.SAVING_ATTR, {"depth": 1}), ()),
        ("選択肢に出ている", lambda a: None,
         [{"text": "話す", "spec": {"cls_name": "ConversationStartManager", "args": [hans_id]}}]),
    )
    for label, prepare_app, buttons in blockers:
        busy = reloaded("アーダ")
        prepare_app(busy)
        show(busy, buttons)
        show(busy, buttons)
        if getattr(busy, modnpc.SAVING_ATTR, None):
            setattr(busy, modnpc.SAVING_ATTR, None)
        check("{}なら外さず、知らせて印を残す".format(label),
              hans_id in busy.save_data_dict["npcs"] and hans_row().get(carryover.LEAVE_KEY)
              and sum("まだこの世界から外していない" in (x or "") for x in busy.said) == 1, busy.said)

    leaving_app = reloaded("アーダ")
    show(leaving_app)
    check("ロードで戻った選択肢の組み直しでは外さない（人物の組み直しが続いている）",
          hans_id in leaving_app.save_data_dict["npcs"])
    show(leaving_app)
    check("その次の組み直しで、素データ・名簿・冒険者の一覧から居なくなる",
          hans_id not in leaving_app.save_data_dict["npcs"] and hans_id not in leaving_app.world_dict["npcs"]
          and hans_id not in leaving_app.world.characters
          and not any(hans_id in area.adventurer_npcs for area in leaving_app.world.areas.values()))
    check("ほかの持ち込んだ人は残る", all(i in leaving_app.save_data_dict["npcs"] for i in made if i != hans_id))
    check("知らせが1度出る", [x for x in leaving_app.said if x == "「重装のハンス」はこの世界を去った。"]
          == ["「重装のハンス」はこの世界を去った。"], leaving_app.said)
    check("予約は「外した」になる", hans_row()["status"] == carryover.LEFT
          and carryover.LEAVE_KEY not in hans_row(), hans_row())
    check("写した記憶も消し、ほかの人の記憶は残す",
          hans_id not in profile_owner.load("アルカディア") and "0" in profile_owner.load("アルカディア"),
          profile_owner.load("アルカディア"))
    gone = reloaded("アーダ")
    show(gone)
    show(gone)
    check("読み直しても戻らず、置き直しもしない",
          "重装のハンス" not in [n.get("name") for n in gone.save_data_dict["npcs"].values()] and not gone.said,
          (sorted(gone.save_data_dict["npcs"]), gone.said))
    model.reload_pending()
    check("外した人は、また予約できる", model.collides("重装のハンス", "アルカディア") is False)
    check("外した行の記録は消せる",
          model.drop([next(r for r in model.pending if r.get("npc_id") == hans_id)]) == 1)
    check("ここまで例外なし", not ctx.errors, ctx.errors)
    carryover.save_pending(state_dir, kept_before)
    model.reload_pending()

    print("-- 他の MOD に改名されたとき")
    # `120_fix_npc_name_collision` は `World.generate_character` を包んで、
    # **似た名前**（表記ゆれ・修飾語付き）なら改名する。
    # 完全一致はこちらが先に見送るので当たらないが、修飾語付きは通る
    # （実データ5世界で、完全一致ではないが 120_ が同一視する組は 384組）。
    #
    # 改名するかどうかは 120_ の管轄で、こちらが決めることではない。
    # 323 の担当は**気づいて知らせる**ところだけなので、そこを見る。
    renaming = build_app({"0": npc_record("先住のバルガス", 0)},
                         index={"npc": 1, "item": 5})
    renaming.world_dict["world_data"] = {"world_name": "アルカディア"}
    renaming.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    renaming.world.characters.clear()

    def rename_on_build(character_id, character_value, _orig=renaming.world.generate_character):
        # 120_ と同じ形: `orig` の前に素データの名前を書き換える。
        record = renaming.save_data_dict["npcs"].get(str(character_id))
        if isinstance(record, dict) and record.get("name") == "星読みのリリア":
            record["name"] = "アドリアナ"
        return _orig(character_id, character_value)

    renaming.world.generate_character = rename_on_build
    # この節は予約を1件足す。前の節から在る行まで消さないよう、
    # 中身を控えておいて最後にそのまま戻す。
    kept_rows = json.loads(json.dumps(carryover.load_pending(state_dir)))
    model.pending = carryover.load_pending(state_dir)
    model.reserve(lilia, "アルカディア", {"memory": False})
    del ctx.logs[:]
    hook(lambda _self, *a, **k: None, renaming)
    names = {n.get("name") for n in renaming.save_data_dict["npcs"].values()}
    check("改名されても置くことは置く", "アドリアナ" in names, sorted(names))
    check("改名されたことを記録に残す",
          any("renamed" in line for line in
              io.open(os.path.join(out_dir, "npc_carryover.log"),
                      encoding="utf-8").read().splitlines()),
          "log")
    check("ローダのログにも出す",
          any(level == "WARN" and "renamed" in text for level, text in ctx.logs),
          ctx.logs)
    ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"](
        lambda _self, *a, **k: None, renaming)
    check("到着の知らせは実際の名前で出す",
          any("アドリアナ" in (text or "") for text in renaming.said),
          renaming.said)
    carryover.save_pending(state_dir, kept_rows)
    model.pending = kept_rows
    del mod._store()["words"][:]

    print("-- 元の世界で死んでいた人・仲間だった人")
    # 死んでいた人は生き返らせず、見送って1度知らせる。仲間だった人は「同行中」を外して置く。
    # 予約は書き出した zip から読み直されるので、zip の中の npc.json を書き換える。
    import zipfile

    def edit_zip(path, edit):
        with zipfile.ZipFile(path) as zf:
            entries = [(info.filename, zf.read(info.filename)) for info in zf.infolist()]
        out = []
        for name, data in entries:
            if name == "npc.json":
                wrapper = json.loads(data.decode("utf-8"))
                edit(wrapper["npc"])
                data = json.dumps(wrapper, ensure_ascii=False).encode("utf-8")
            out.append((name, data))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in out:
                zf.writestr(name, data)

    kept_rows = json.loads(json.dumps(carryover.load_pending(state_dir)))
    original_zip = open(lilia.path, "rb").read()

    def fresh_app():
        app_ = build_app({"0": npc_record("先住のバルガス", 0)}, index={"npc": 1, "item": 5})
        app_.world_dict["world_data"] = {"world_name": "アルカディア"}
        app_.save_data_dict["world_data"] = {"world_name": "アルカディア"}
        app_.world.characters.clear()
        return app_

    try:
        edit_zip(lilia.path, lambda npc: npc["config"].update(is_dead=True))
        carryover.save_pending(state_dir, [])
        model.pending = []
        model.forget_names()
        model.reserve(lilia, "アルカディア", {"memory": False})
        dead_app = fresh_app()
        hook(lambda _self, *a, **k: None, dead_app)
        check("死んでいた人は作らない", list(dead_app.save_data_dict["npcs"]) == ["0"],
              sorted(dead_app.save_data_dict["npcs"]))
        died = [row for row in carryover.load_pending(state_dir)
                if row["status"] == carryover.SKIPPED and row.get("reason") == "死亡"]
        check("見送りの理由を「死亡」で残す", len(died) == 1, carryover.load_pending(state_dir))
        ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"](
            lambda _self, *a, **k: None, dead_app)
        check("ゲーム内に1度知らせる",
              any("亡くなっている" in (text or "") for text in dead_app.said), dead_app.said)

        open(lilia.path, "wb").write(original_zip)
        edit_zip(lilia.path, lambda npc: npc["relationship"]["player"].update(
            relationship=["同行中", "仲間"]))
        carryover.save_pending(state_dir, [])
        model.pending = []
        model.forget_names()
        model.reserve(lilia, "アルカディア", {"memory": False})
        party_app = fresh_app()
        hook(lambda _self, *a, **k: None, party_app)
        placed = [n for n in party_app.save_data_dict["npcs"].values()
                  if n.get("name") == "星読みのリリア"]
        marks = [n["relationship"]["player"]["relationship"] for n in placed]
        check("仲間だった人も置く", len(placed) == 1, sorted(party_app.save_data_dict["npcs"]))
        check("関係から「同行中」を外し、ほかの印は残す",
              bool(marks) and "同行中" not in marks[0] and "仲間" in marks[0], marks)
        open(lilia.path, "wb").write(original_zip)
        edit_zip(lilia.path, lambda npc: npc["relationship"]["player"].update(
            relationship=["同行中"]))
        carryover.save_pending(state_dir, [])
        model.pending = []
        model.forget_names()
        model.reserve(lilia, "アルカディア", {"memory": False})
        only_app = fresh_app()
        hook(lambda _self, *a, **k: None, only_app)
        marks = [n["relationship"]["player"]["relationship"]
                 for n in only_app.save_data_dict["npcs"].values()
                 if n.get("name") == "星読みのリリア"]
        check("外して空になったら「初対面」", marks == [["初対面"]], marks)
    finally:
        open(lilia.path, "wb").write(original_zip)
        carryover.save_pending(state_dir, kept_rows)
        model.pending = kept_rows
        del mod._store()["words"][:]

    print("-- 社会関係の付け替え")
    # `403_` の記録は相手の id を鍵に持つ。元の世界の id のまま写すと、
    # 置き先では別人（か不在）を指す。名前で引き直して付け替える。
    social_app = build_app({"0": npc_record("先住のバルガス", 0),
                            "7": npc_record("重装のハンス", 7)},
                           index={"npc": 8, "item": 5})
    social_app.world_dict["world_data"] = {"world_name": "アルカディア"}
    social_app.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    social_app.world.characters.clear()
    os.makedirs(os.path.join(state_dir, "npc_social_memory"), exist_ok=True)
    io.open(os.path.join(state_dir, "npc_social_memory", "アルカディア.json"),
            "w", encoding="utf-8").write("{}")
    # 元の世界での関係: id 9 = 重装のハンス（置き先では 7）、
    #                   id 3 = 誰それ（置き先に居ない）。
    social_zip = carryover.free_path(
        os.path.join(carryover.carryover_dir(state_dir), "世界H"),
        "社交のリナ")
    carryover.export(
        npc_record("社交のリナ", 5), "世界H", "5", social_zip,
        extra={"social": {"name": "社交のリナ", "relations": {
            "9": {"name": "重装のハンス", "relationship": "同行した"},
            "3": {"name": "居ないはずの誰か", "relationship": "見かけた"}}}})
    model.reload_packages()
    rina = next(p for p in model.packages if p.name == "社交のリナ")
    model.reserve(rina, "アルカディア", {"memory": True})
    hook(lambda _self, *a, **k: None, social_app)
    social = json.load(io.open(
        os.path.join(state_dir, "npc_social_memory", "アルカディア.json"),
        encoding="utf-8"))
    rina_id = next((i for i, n in social_app.save_data_dict["npcs"].items()
                    if n.get("name") == "社交のリナ"), None)
    carried = social.get(str(rina_id)) or {}
    check("社会関係を写す", carried.get("name") == "社交のリナ", social)
    check("相手の id を置き先のものへ付け替える",
          list(carried.get("relations") or {}) == ["7"],
          carried.get("relations"))
    check("居ない相手の項は落とす",
          len(carried.get("relations") or {}) == 1,
          carried.get("relations"))
    check("落としたことを記録に残す",
          any("dropped 1 relation" in line for line in
              io.open(os.path.join(out_dir, "npc_carryover.log"),
                      encoding="utf-8").read().splitlines()),
          "log")
    # ここまでは「323 が何を書いたか」。
    # 相手（`403_`）がそれを読めるかは別の話なので、**403 自身のコードで**引く。
    # 書式を外すと 403 は黙って無視するので、書く側の責任として見ておく。
    social_mod = load(
        "social_memory_reader",
        os.path.join(RUNTIME_DIR, "mods", "403_npc_social_memory",
                     "npc_social_memory.py"))
    bucket, _changed = social_mod.normalize_bucket(
        json.load(io.open(os.path.join(state_dir, "npc_social_memory",
                                       "アルカディア.json"), encoding="utf-8")))
    hans_id = next((i for i, n in social_app.save_data_dict["npcs"].items()
                    if n.get("name") == "重装のハンス"), None)

    def relation_record(observer_id, target_id):
        """`403_` の `relation_record` と同じ引き方。"""
        observer = bucket.get(str(observer_id), {})
        relations = observer.get("relations", {}) if isinstance(observer, dict) else {}
        record = relations.get(str(target_id), {}) if isinstance(relations, dict) else {}
        return record if isinstance(record, dict) else {}

    found = relation_record(rina_id, hans_id)
    check("403 の引き方で新しい id から引ける",
          found.get("relationship") == "同行した", found)
    check("403 の正規化を通しても消えない", bucket.get(str(rina_id)) is not None,
          sorted(bucket))

    # この節で足した予約は片付ける。残すと後の節の人数と件数が変わる。
    rest = [row for row in carryover.load_pending(state_dir)
            if row.get("name") != "社交のリナ"]
    carryover.save_pending(state_dir, rest)
    model.pending = rest

    print("-- 置き先の引き方")
    # 代役の世界: area 0 にギルド(1)と宿(2)、area 2 に宿(4)だけ、area 1 はダンジョン。
    spread = collections.Counter()
    for seed in range(300):
        mod._rng.seed(seed)
        fresh = build_app({"0": npc_record("先住のバルガス", 0)})
        fresh.world_dict["world_data"] = {"world_name": "アルカディア"}
        fresh.save_data_dict["world_data"] = {"world_name": "アルカディア"}
        fresh.world.characters.clear()
        rows = carryover.load_pending(state_dir)
        for row in rows:
            row["status"] = carryover.PENDING
            row.pop("saved", None)
        carryover.save_pending(state_dir, rows)
        hook(lambda _self, *a, **k: None, fresh)
        for _cid, fid in fresh.moved:
            spread[fid] += 1
    check("ギルドにも宿にも置かれる",
          spread["1"] > 0 and (spread["2"] + spread["4"]) > 0, dict(spread))
    check("ダンジョンには置かない", spread["3"] == 0, dict(spread))
    check("同じ土地のギルドと宿がほぼ半々（宿の数に引きずられない）",
          0.7 < spread["1"] / max(spread["2"], 1) < 1.4, dict(spread))
    # この節は 300回ぶんの到着の知らせを積む。言付けはプロセスに置いてあるので
    # （世代を跨ぐため）、片付けないと後の節の画面へ溢れる。
    del mod._store()["words"][:]

    print("-- 保存されるまでは果たされていない")
    rows = carryover.load_pending(state_dir)
    check("置いただけでは saved の印が付かない",
          all(not row.get("saved") for row in rows), rows)
    save_hook = ctx.hooks[mod.SAVE_TARGET]
    save_hook(lambda _self, *a, **k: None, app)
    rows = carryover.load_pending(state_dir)
    check("ゲームが保存したら印が付く",
          all(row.get("saved") for row in rows), rows)

    # 置いたが保存せずに終えた形。次のロードで予約が戻り、置き直される。
    lonely = build_app({"0": npc_record("先住のバルガス", 0)})
    lonely.world_dict["world_data"] = {"world_name": "アルカディア"}
    lonely.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    lonely.world.characters.clear()
    for row in carryover.load_pending(state_dir):
        pass
    rows = carryover.load_pending(state_dir)
    for row in rows:
        row.pop("saved", None)           # 保存しないまま終えた状態にする
    carryover.save_pending(state_dir, rows)
    hook(lambda _self, *a, **k: None, lonely)
    names = {n.get("name") for n in lonely.save_data_dict["npcs"].values()}
    check("保存されずに終えた予約は置き直される",
          {"重装のハンス", "星読みのリリア"} <= names, sorted(names))
    check("置き直したら status は placed に戻る",
          all(row["status"] == carryover.PLACED
              for row in carryover.load_pending(state_dir)),
          [row["status"] for row in carryover.load_pending(state_dir)])

    # 保存済みの予約は、その NPC を後から消しても戻さない。
    saved_rows = carryover.load_pending(state_dir)
    for row in saved_rows:
        row["saved"] = "2026-08-30T15:00:00"
    carryover.save_pending(state_dir, saved_rows)
    empty = build_app({"0": npc_record("先住のバルガス", 0)})
    empty.world_dict["world_data"] = {"world_name": "アルカディア"}
    empty.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    empty.world.characters.clear()
    hook(lambda _self, *a, **k: None, empty)
    check("保存済みの予約は勝手に戻さない",
          list(empty.save_data_dict["npcs"]) == ["0"],
          sorted(empty.save_data_dict["npcs"]))

    # `save_game` を包む前に置いた回は `saved` の控えを持たない。
    # その NPC が世界に居るなら保存は済んでいるので、控えを追いつかせる。
    late = carryover.load_pending(state_dir)
    for row in late:
        row.pop("saved", None)
    carryover.save_pending(state_dir, late)
    hook(lambda _self, *a, **k: None, lonely)      # ハンスたちが居る世界
    check("居るのに控えが無い予約は saved を付けて済ませる",
          all(row.get("saved") for row in carryover.load_pending(state_dir)),
          carryover.load_pending(state_dir))
    check("そのとき置き直しはしない",
          len(lonely.save_data_dict["npcs"]) == 3,
          sorted(lonely.save_data_dict["npcs"]))

    print("-- 2度目のロードとぶつかったとき")
    before = len(app.save_data_dict["npcs"])
    hook(lambda _self, *a, **k: None, app)
    check("繰り返しロードしても増えない",
          len(app.save_data_dict["npcs"]) == before)

    model.pending = carryover.load_pending(state_dir)
    model.forget_names()
    model.reserve(hans, "アルカディア", {"memory": False})
    app2 = build_app({"0": npc_record("重装のハンス", 0)})   # 同名が先に居る
    app2.world_dict["world_data"] = {"world_name": "アルカディア"}
    app2.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    hook(lambda _self, *a, **k: None, app2)
    check("同名が居たら作らない", list(app2.save_data_dict["npcs"]) == ["0"],
          sorted(app2.save_data_dict["npcs"]))
    skipped = [row for row in carryover.load_pending(state_dir)
               if row["status"] == carryover.SKIPPED]
    check("見送りを理由ごと残す",
          len(skipped) == 1 and skipped[0]["reason"] == "同名の人物が居る", skipped)
    # 実機の1回目は、ロードの後・画面が出る前に注入し直しが走っていた
    # （out/modloader.log。ロード 14:03:37 → 適用 14:03:39）。
    # 言付けを閉包に持たせていると、その瞬間に消える。
    mod.apply(ctx)
    refresh = ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"]
    refresh(lambda _self, *a, **k: None, app2)
    check("注入し直しを跨いでも言付けが残る",
          any("同名" in (text or "") for text in app2.said), app2.said)
    refresh(lambda _self, *a, **k: None, app2)
    check("言付けは1度きり",
          sum(1 for text in app2.said if "同名" in (text or "")) == 1, app2.said)
    print("-- 施設に名前が無いとき")
    # 名前を持たない個体に当たった回だけ、種別の語（「ギルド」「宿」）で埋める。
    model.pending = carryover.load_pending(state_dir)
    model.forget_names()
    model.reserve(lilia, "アルカディア", {"memory": False})
    # 先住を1人置いておく。素データの置き場は「既存の id を鍵に持つ辞書か」で
    # 見分けるので、空の世界では `make_npc` が書き先を選べない。
    plain = build_app({"0": npc_record("先住のバルガス", 0)},
                      index={"npc": 1, "item": 5})
    plain.world_dict["world_data"] = {"world_name": "アルカディア"}
    plain.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    for area in plain.world.areas.values():
        for node in area.nodes.values():
            for facility in node.facilities.values():
                facility.__dict__.pop("name", None)
    ctx.hooks[loads.TARGETS[loads.NEW_GAME]](lambda _self, *a, **k: None, plain)
    ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"](
        lambda _self, *a, **k: None, plain)
    plain_said = [text for text in plain.said if "流れて来た" in (text or "")]
    check("施設の名前が読めない回は種別の語で埋める",
          any(("始まりの泥濘のギルドへ" in text or "始まりの泥濘の宿へ" in text
               or "灰の交易都市の宿へ" in text) for text in plain_said),
          plain_said)

    print("-- 英語の画面")
    # 知らせは画面の言語で出す（lang/en.json。TECH.md §5.17）。人名と地名は書いたまま。
    from instantale_modloader import i18n
    model.pending = carryover.load_pending(state_dir)
    model.forget_names()
    model.reserve(lilia, "アルカディア", {"memory": False})
    english = build_app({"0": npc_record("先住のバルガス", 0)},
                        index={"npc": 1, "item": 5})
    english.world_dict["world_data"] = {"world_name": "アルカディア"}
    english.save_data_dict["world_data"] = {"world_name": "アルカディア"}
    for area in english.world.areas.values():
        for node in area.nodes.values():
            for facility in node.facilities.values():
                facility.__dict__.pop("name", None)
    with i18n.override("en"):
        ctx.hooks[loads.TARGETS[loads.NEW_GAME]](lambda _self, *a, **k: None, english)
    ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"](
        lambda _self, *a, **k: None, english)
    english_said = [text for text in english.said if "drifted into" in (text or "")]
    check("英語の画面では知らせも英語（名前は引用符、場所は「施設 in エリア」）",
          any(text.startswith('"') and " seems to have drifted into the " in text
              and (" in 始まりの泥濘 " in text or " in 灰の交易都市 " in text)
              for text in english_said),
          english.said)
    with i18n.override("en"):
        check("英語の名前の括りと見送りの文",
              mod.t(mod.SKIPPED, name=mod.t(mod.QUOTED_NAME, name="リリア"))
              == '"リリア" did not appear because someone with the same name already lives in this world.')

    print("-- 画面を開いたままゲームが書いたとき")
    # 本体は同じ pending.json に placed / saved を書く。
    # 画面が開いたときの控えで丸ごと書き戻すと、その印が消える。
    kept_rows = json.loads(json.dumps(carryover.load_pending(state_dir)))
    carryover.save_pending(state_dir, [])
    model.pending = []
    model.reserve(lilia, "アルカディア", {"memory": False})
    model.reserve(lilia, "アルカディア", {"memory": False})     # 同じ組を2つ
    stale = list(model.pending)
    game_rows = carryover.load_pending(state_dir)
    game_rows[0].update(status=carryover.PLACED, npc_id="9",
                        saved="2026-08-30T15:00:00")
    game_rows[1].update(status=carryover.SKIPPED, reason="同名の人物が居る")
    carryover.save_pending(state_dir, game_rows)
    model.pending = stale
    model.reserve(hans, "アルカディア", {"memory": False})
    rows = carryover.load_pending(state_dir)
    check("予約を足しても本体が書いた印を消さない",
          [row["status"] for row in rows]
          == [carryover.PLACED, carryover.SKIPPED, carryover.PENDING]
          and rows[0].get("saved"), rows)
    model.pending = stale                    # 画面はまだ古い控えを持っている
    model.drop([stale[1]])
    rows = carryover.load_pending(state_dir)
    check("古い控えの行で消しても、同じ組の何番目かで同じ行を消す",
          [row["status"] for row in rows] == [carryover.PLACED, carryover.PENDING]
          and rows[0].get("saved"), rows)
    model.pending = stale
    model.recheck()
    check("検査し直すと読み直す",
          [row["status"] for row in model.pending]
          == [carryover.PLACED, carryover.PENDING], model.pending)
    carryover.save_pending(state_dir, kept_rows)
    model.pending = kept_rows

    print("-- 新しい主人公を始めたとき")
    rows = [{"name": "置いた人", "target_world": "アルカディア", "status": carryover.PLACED, "saved": "x"},
            {"name": "未保存の人", "target_world": "アルカディア", "status": carryover.PLACED},
            {"name": "待機の人", "target_world": "アルカディア", "status": carryover.PENDING},
            {"name": "別の世界の人", "target_world": "世界H", "status": carryover.PLACED}]
    ended = carryover.end_reservations(rows, "アルカディア", "T")
    check("その世界で置いた予約だけを終了にする（保存の有無を問わない）",
          ended == ["置いた人", "未保存の人"]
          and [row["status"] for row in rows]
          == [carryover.ENDED, carryover.ENDED, carryover.PENDING, carryover.PLACED], rows)
    check("終えた理由と時刻を残す",
          rows[1].get("reason") == carryover.ENDED_REASON and rows[1].get("ended_at") == "T", rows[1])
    entry = dict(loads.GATES[loads.NEW_GAME].entries()).get("323_npc_carryover:new_game")
    check("新規開始の前の処理を、後の処理とは別の名で登録する",
          entry is not None and entry.get("before") is not None
          and "323_npc_carryover" in loads.owners(loads.NEW_GAME), loads.owners(loads.NEW_GAME))
    carryover.save_pending(state_dir, [
        {"name": "未保存の人", "target_world": "アルカディア", "status": carryover.PLACED},
        {"name": "待機の人", "target_world": "アルカディア", "status": carryover.PENDING}])
    entry["before"](gates.Call(loads.NEW_GAME, None, ("アルカディア",), {}, world="アルカディア"))
    after = carryover.load_pending(state_dir)
    check("新規開始の前に、置いた予約を終了にして書き戻す（待機はそのまま）",
          [row["status"] for row in after] == [carryover.ENDED, carryover.PENDING], after)
    carryover.save_pending(state_dir, kept_rows)

    print("-- 英語の世界の関係の語")
    # 初対面に戻すときの語はゲームの訳（英語の世界のセーブは Wary / Stranger）。定数の値は日本語のまま
    import types
    from instantale_modloader import i18n as _i18n
    en_words = {"警戒心がある": "Wary", "初対面": "Stranger"}
    saved_languages = sys.modules.get("scripts.languages")
    sys.modules["scripts.languages"] = types.SimpleNamespace(
        language="en", tr=lambda text: en_words.get(text, text),
        translate_dict={key: {"ja": key, "en": value} for key, value in en_words.items()}, pattern_dict=[])
    _i18n.reset()
    try:
        fresh = mod.fresh_relationship()
        check("英語の世界では Wary / Stranger", fresh["player"]["affinity_text"] == ["Wary"]
              and fresh["player"]["relationship"] == ["Stranger"], fresh)
        check("定数は日本語のまま", mod.FRESH_RELATIONSHIP["player"]["relationship"] == ["初対面"],
              mod.FRESH_RELATIONSHIP)
    finally:
        if saved_languages is None:
            sys.modules.pop("scripts.languages", None)
        else:
            sys.modules["scripts.languages"] = saved_languages
        _i18n.reset()
    check("日本語の世界では定数と同じ中身", mod.fresh_relationship() == mod.FRESH_RELATIONSHIP,
          mod.fresh_relationship())

    check("記録に例外が残っていない", not ctx.errors, ctx.errors)
finally:
    os.environ.pop("IML_INSTANTALE_DATA", None)
    shutil.rmtree(tmp, ignore_errors=True)

print("")
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    sys.exit(1)
print("all ok")
