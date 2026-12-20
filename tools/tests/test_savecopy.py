# -*- coding: utf-8 -*-
"""セーブのファイルに書かないものを写しから外して控える段（`_savecopy`）と、建物の中の立ち位置をゲーム抜きで通す。

    python tools/tests/test_savecopy.py

  順     … 書き出しは `order` の小さい段から外し、読み込みは大きい段から戻す。
           2つの包みのどちらが外側でも、通すのは外側の1回だけ
  立ち位置 … MOD の建物の中のセーブを、写しでは入口に立って何もしていない形にする。元の辞書は触らない。
           控えの印が合い、建物が街に在れば読み込みで戻す
  併せて … MOD の建物の中で MOD の人物と会話している途中のセーブが、ファイルには建物の id も人物の id も
           残さず、読み込みで建物の中の会話の続きへ戻る（`modnpc` の段と `modfacility` の段）

背景: ローダなしで起動したゲームは、MOD の建物の id が立ち位置に残ったセーブを読むと落ちる
（VERIFICATION.md §3.163）。外した側にはフックが無いので、書く中身の側で守る。
"""
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import _savecopy, modfacility, modnpc  # noqa: E402

WORLD_NAME = "立ち位置の世界"
PLAYER_NAME = "立つ人"
KEY = WORLD_NAME + "×" + PLAYER_NAME


class FakeCtx:
    """控え（`state.WorldStore`）が要るものだけ。"""

    def __init__(self, root):
        self.state_dir = root
        self.logs = []

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        try:
            with io.open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return default

    def write_json(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with io.open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return True

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.logs.append(("ERROR", msg))


def check(label, cond):
    print("  {} {}".format("ok  " if cond else "FAIL", label))
    return bool(cond)


def make_town(building_id):
    """入口（`0`）・区画（`1`）・宿（`2`）と、区画に繋いだ MOD の建物の街。"""
    entrance = types.SimpleNamespace(id="0", name="街の入口", facility_type="entrance",
                                     connections=["1", "2"])
    ward = types.SimpleNamespace(id="1", name="広場", facility_type="ward",
                                 connections=["0", building_id])
    inn = types.SimpleNamespace(id="2", name="宿屋", facility_type="inn", connections=["0"])
    building = types.SimpleNamespace(id=building_id, name="建てた店", facility_type="general_store",
                                     connections=["1"])
    node = types.SimpleNamespace(id="10", entrance_facility="0",
                                 facilities={"0": entrance, "1": ward, "2": inn,
                                             building_id: building})
    area = types.SimpleNamespace(id="1", nodes={"10": node})
    world = types.SimpleNamespace(areas={"1": area}, characters={})
    app = types.SimpleNamespace(world=world)
    return app, world, node


def save_of(location, variables, days=12):
    return {"world_data": {"name": WORLD_NAME, "days_elapsed": days},
            "player_data": {"name": PLAYER_NAME, "location": location,
                            "current_area": "1", "current_node": "10"},
            "npcs": {"95": {"current_location": location}},
            "game_variables": variables}


def check_order():
    """段の順と、入れ子のどちらが外側でも1回だけ通ること。"""
    ok = True
    print("順: 書き出しは小さい段から、読み込みは大きい段から")
    box = _savecopy._box()
    kept_stages = dict(box["stages"])
    box["stages"].clear()
    calls = []
    try:
        def stage(name, order, live=True):
            def strip(data):
                calls.append(("strip", name))
                return dict(data, **{name: "out"}), {name: data.get(name)}

            def keep(cleaned, kept):
                calls.append(("keep", name, cleaned.get(name), tuple(sorted(kept))))

            def back(save_data_dict, _world, _app):
                calls.append(("back", name))

            _savecopy.stage(name, order, strip=strip, keep=keep, back=back, live=lambda: live)

        stage("place", 20)
        stage("talk", 10)
        stage("gone", 5, live=False)

        def writer(file_path, data):
            calls.append(("orig", sorted(k for k in data if data[k] == "out")))
            return "written"

        def wrap(inner):
            def wrapped(file_path, data):
                cleaned, token = _savecopy.outgoing(data)
                try:
                    result = inner(file_path, cleaned)
                except BaseException:
                    _savecopy.written(token, done=False)
                    raise
                _savecopy.written(token)
                return result
            return wrapped

        source = {"talk": "in", "place": "in"}
        result = wrap(wrap(writer))("save", source)
        ok &= check("外す順は 会話の続き → 立ち位置",
                    [row[1] for row in calls if row[0] == "strip"] == ["talk", "place"])
        ok &= check("2重の包みでも外すのは1回ずつ",
                    len([row for row in calls if row[0] == "strip"]) == 2)
        ok &= check("書き手には外した後の写しが渡る",
                    ("orig", ["place", "talk"]) in calls and result == "written")
        ok &= check("元の辞書は触らない", source == {"talk": "in", "place": "in"})
        ok &= check("控えるのは書き出しの後で1回ずつ",
                    [row[1] for row in calls if row[0] == "keep"] == ["talk", "place"]
                    and calls.index(("orig", ["place", "talk"]))
                    < min(i for i, row in enumerate(calls) if row[0] == "keep"))
        ok &= check("段は自分が外した時点の写しを控える（後の段の分は入らない）",
                    ("keep", "talk", "out", ("talk",)) in calls)
        ok &= check("関所の立っていない段は通さない", not any(row[1] == "gone" for row in calls))
        ok &= check("入れ子の深さは戻る", _savecopy._depths()["write"] == 0)

        calls[:] = []

        def broken(file_path, data):
            raise IOError("書けない")

        try:
            wrap(wrap(broken))("save", source)
            raised = False
        except IOError:
            raised = True
        ok &= check("書き手が投げたら控えない（例外はそのまま通す）",
                    raised and not any(row[0] == "keep" for row in calls)
                    and _savecopy._depths()["write"] == 0)

        calls[:] = []

        def world_init(save_data_dict):
            calls.append(("orig",))

        def wrap_load(inner, tag):
            def wrapped(save_data_dict):
                _savecopy.entering_load()
                done = False
                try:
                    inner(save_data_dict)
                    calls.append(("rebuilt", tag))
                    done = True
                finally:
                    _savecopy.loaded(save_data_dict, None, None, done)
            return wrapped

        wrap_load(wrap_load(world_init, "inner"), "outer")({})
        ok &= check("戻す順は 立ち位置 → 会話の続き",
                    [row[1] for row in calls if row[0] == "back"] == ["place", "talk"])
        ok &= check("戻すのは外側の包みの建て直しの後",
                    calls.index(("rebuilt", "outer")) < calls.index(("back", "place")))
        ok &= check("入れ子の深さは戻る（読み込み）", _savecopy._depths()["load"] == 0)

        calls[:] = []

        def failing(save_data_dict):
            raise RuntimeError("読めない")

        try:
            wrap_load(wrap_load(failing, "inner"), "outer")({})
        except RuntimeError:
            pass
        ok &= check("読み込みが投げたら戻さない",
                    not any(row[0] == "back" for row in calls)
                    and _savecopy._depths()["load"] == 0)
    finally:
        box["stages"].clear()
        box["stages"].update(kept_stages)
    return ok


def check_place(state_root):
    """建物の中の立ち位置: 写しでは入口に立たせ、控えから戻す。"""
    ok = True
    print("立ち位置: MOD の建物の中のセーブを、写しでは入口に立たせる")
    shutil.rmtree(os.path.join(state_root, "modfacility"), ignore_errors=True)
    ctx = FakeCtx(state_root)
    modfacility.bind_place_store(ctx)
    fid = modfacility.make_id("915_invest", "shop")
    app, world, node = make_town(fid)
    modfacility._state()["saved_inside"] = None
    inside_buttons = [{"text": "売買する", "spec": {"cls_name": "ShoppingStartManagerRemake", "args": []}},
                      {"text": "出る", "spec": {"cls_name": "JustSetButtonToNormalPhase", "args": []}}]
    free = {"cls_name": "FreeInputStart", "args": []}
    variables = {"buttons": inside_buttons, "function_dict_correspond_to_input": dict(free),
                 "in_conversation": False, "in_action_in_conversation": False,
                 "current_conversation_history": [], "in_shopping": True,
                 "in_battle": "normal", "in_colosseum_battle": True, "in_boss_battle": False,
                 "current_enemy_data": {"相手": {"name": "相手"}}, "location_image": "",
                 "buttons_backup": [], "party": ["player", "95"]}
    data = save_of(fid, variables)
    before = copy.deepcopy(data)
    cleaned, kept = modfacility.strip_place_from(data, app)
    saved = cleaned["game_variables"]
    ok &= check("元の辞書は触らない", data == before)
    ok &= check("写しの立ち位置は入口", cleaned["player_data"]["location"] == "0")
    ok &= check("写しに建物の id の立ち位置は残らない",
                "mod:" not in json.dumps([cleaned["player_data"], saved], ensure_ascii=False))
    ok &= check("選択肢は入口の移動（MOD の建物への道は入れない）",
                [entry["spec"]["args"][1] for entry in saved["buttons"]] == ["1", "2"]
                and all(entry["spec"]["cls_name"] == "MovePhaseManager" for entry in saved["buttons"]))
    ok &= check("売買・戦闘の旗を下ろし、敵のデータを空にする",
                saved["in_shopping"] is False and saved["in_battle"] is False
                and saved["in_colosseum_battle"] is False and saved["current_enemy_data"] == {})
    ok &= check("関わらない項目はそのまま",
                saved["party"] == ["player", "95"] and saved["buttons_backup"] == []
                and cleaned["npcs"] == data["npcs"])
    ok &= check("外した分は建物の id と元の値",
                kept.get("inside") == fid and kept.get("hub") == "0"
                and kept["variables"]["buttons"] == inside_buttons
                and kept["variables"]["current_enemy_data"] == {"相手": {"name": "相手"}}
                and "in_boss_battle" not in kept["variables"])
    outside = save_of("2", dict(variables))
    ok &= check("ゲームの施設に居るセーブは触らない",
                modfacility.strip_place_from(outside, app) == (outside, {}))
    ok &= check("セーブでない辞書（世界のデータ）は触らない",
                modfacility.strip_place_from({"areas": {}}, app) == ({"areas": {}}, {}))
    cut = save_of("mod", dict(variables))
    modfacility._state()["saved_inside"] = fid
    cut_cleaned, cut_kept = modfacility.strip_place_from(cut, app)
    modfacility._state()["saved_inside"] = None
    ok &= check("ゲームが id を切って書いていても、保存の関所の控えから建物の id を取る",
                cut_cleaned["player_data"]["location"] == "0" and cut_kept.get("inside") == fid)

    print("立ち位置: 控えて戻す")
    log = []
    ok &= check("控える", modfacility.keep_place(cleaned, kept, write=log.append))
    ok &= check("同じ中身なら書き直さない", not modfacility.keep_place(cleaned, kept))
    loaded = copy.deepcopy(cleaned)
    ok &= check("印が合い、建物が在れば戻す",
                modfacility.put_place_back(loaded, world, write=log.append))
    ok &= check("立ち位置と項目が保存した時の値に戻る",
                loaded["player_data"]["location"] == fid
                and all(loaded["game_variables"][name] == variables[name]
                        for name in modfacility.PLACE_KEYS if name in variables))
    replayed = copy.deepcopy(cleaned)
    replayed["world_data"]["days_elapsed"] = 13
    log[:] = []
    ok &= check("MOD なしで保存し直したセーブ（印が合わない）には戻さない",
                not modfacility.put_place_back(replayed, world, write=log.append)
                and replayed["player_data"]["location"] == "0"
                and any("without the kept place" in row for row in log))
    del node.facilities[fid]
    gone = copy.deepcopy(cleaned)
    log[:] = []
    ok &= check("建物が街に無ければ戻さない（入口から始まる）",
                not modfacility.put_place_back(gone, world, write=log.append)
                and gone["player_data"]["location"] == "0"
                and any("is not in the town" in row for row in log))
    ok &= check("外した分が無くなったら控えを空にする",
                modfacility.keep_place(outside, {}) and modfacility.place_store().load(KEY, fresh=True) == {})
    ok &= check("空の控えからは戻さない",
                not modfacility.put_place_back(copy.deepcopy(cleaned), world))
    return ok


def check_both(state_root):
    """MOD の建物の中で MOD の人物と会話している途中のセーブ。2つの段を通して書き、読み戻す。"""
    ok = True
    print("併せて: 建物の中で MOD の人物と会話している途中")
    for name in ("modfacility", "modnpc"):
        shutil.rmtree(os.path.join(state_root, name), ignore_errors=True)
    ctx = FakeCtx(state_root)
    modfacility.bind_place_store(ctx)
    modnpc.bind_talk_store(ctx)
    fid = modfacility.make_id("915_invest", "shop")
    npc_id = modnpc.make_id("915_invest", "keeper")
    app, world, node = make_town(fid)
    world.characters[npc_id] = object()
    modfacility._state()["saved_inside"] = None
    free = {"cls_name": "FreeInputStart", "args": []}
    facility_buttons = [{"text": "売買する", "spec": {"cls_name": "ShoppingStartManagerRemake", "args": []}}]
    variables = {
        "buttons": [{"text": "会話を終了する",
                     "spec": {"cls_name": "ConversationEndManager", "args": [npc_id, "user", "<行動>"]}}],
        "function_dict_correspond_to_input": {"cls_name": "ConversationPhaseManager", "args": ["自由入力"]},
        "buttons_backup": facility_buttons, "input_backup": dict(free),
        "buttons_backup_for_shopping": [], "input_backup_for_shopping": dict(free),
        "in_conversation": npc_id, "in_action_in_conversation": False,
        "current_conversation_history": [{"role": "user", "content": "<行動: 話しかける>"}],
        "pending_employment": None, "in_shopping": False, "in_battle": False,
        "in_colosseum_battle": False, "in_boss_battle": False, "current_enemy_data": {},
        "location_image": "",
    }
    data = save_of(fid, variables)
    before = copy.deepcopy(data)
    box = _savecopy._box()
    kept_stages = dict(box["stages"])
    box["stages"].clear()
    written = {}
    try:
        _savecopy.stage(modnpc.TALK_STAGE, modnpc.TALK_STAGE_ORDER, strip=modnpc.strip_talk_from,
                        keep=lambda cleaned, kept: modnpc.keep_talk(cleaned, kept),
                        back=lambda d, w, _a: modnpc.put_talk_back(d, w.characters))
        _savecopy.stage(modfacility.PLACE_STAGE, modfacility.PLACE_STAGE_ORDER,
                        strip=lambda d: modfacility.strip_place_from(d, app),
                        keep=lambda cleaned, kept: modfacility.keep_place(cleaned, kept),
                        back=lambda d, w, _a: modfacility.put_place_back(d, w))
        ok &= check("会話の続きの段は立ち位置の段より先", modnpc.TALK_STAGE_ORDER < modfacility.PLACE_STAGE_ORDER)

        def writer(file_path, payload):
            written["data"] = copy.deepcopy(payload)

        # 包みの入れ子がどちらでも同じ結果になる。ここでは `modfacility` の包みが内側の形で通す
        def inner(file_path, payload):
            cleaned, token = _savecopy.outgoing(payload)
            writer(file_path, cleaned)
            _savecopy.written(token)

        cleaned, token = _savecopy.outgoing(data)
        inner("save", cleaned)
        _savecopy.written(token)
        on_disk = written["data"]
        text = json.dumps([on_disk["player_data"], on_disk["game_variables"]], ensure_ascii=False)
        ok &= check("元の辞書は触らない", data == before)
        ok &= check("ファイルに建物の id も人物の id も残らない（立ち位置と game_variables）",
                    "mod:" not in text)
        ok &= check("ファイルは入口に立って会話していない形",
                    on_disk["player_data"]["location"] == "0"
                    and on_disk["game_variables"]["in_conversation"] is False
                    and on_disk["game_variables"]["current_conversation_history"] == []
                    and on_disk["game_variables"]["function_dict_correspond_to_input"] == free)

        def load(payload, the_world):
            _savecopy.entering_load()
            _savecopy.entering_load()
            _savecopy.loaded(payload, the_world, None)      # 内側の包み。まだ戻さない
            middle = copy.deepcopy(payload)
            _savecopy.loaded(payload, the_world, None)      # 外側の包み。ここで戻す
            return middle

        loaded = copy.deepcopy(on_disk)
        middle = load(loaded, world)
        ok &= check("内側の包みの時点では戻さない", middle == on_disk)
        ok &= check("読み込みで建物の中の会話の続きへ戻る",
                    loaded["player_data"]["location"] == fid
                    and all(loaded["game_variables"][name] == variables[name] for name in variables))

        del world.characters[npc_id]
        no_keeper = copy.deepcopy(on_disk)
        load(no_keeper, world)
        ok &= check("相手が世界に居なければ、建物の中の会話の前の画面へ戻る",
                    no_keeper["player_data"]["location"] == fid
                    and no_keeper["game_variables"]["in_conversation"] is False
                    and no_keeper["game_variables"]["buttons"] == facility_buttons)
        world.characters[npc_id] = object()

        del node.facilities[fid]
        no_building = copy.deepcopy(on_disk)
        load(no_building, world)
        ok &= check("建物が街に無ければ、入口に立ったまま会話も戻さない",
                    no_building == on_disk)
    finally:
        box["stages"].clear()
        box["stages"].update(kept_stages)
    return ok


def main():
    state_root = tempfile.mkdtemp(prefix="iml_savecopy_")
    try:
        ok = check_order()
        ok &= check_place(state_root)
        ok &= check_both(state_root)
    finally:
        shutil.rmtree(state_root, ignore_errors=True)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
