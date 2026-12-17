# -*- coding: utf-8 -*-
"""ローダの `npcs.make_npc` をゲーム抜きで通す。

    python tools/tests/test_npc_make.py

偽の `app` を差し込み、次を確認する。

  採番   … 実在する id の最大値+1 と `index['npc']` の大きいほうから採る
  台帳   … 作ったあと `world_dict` / `save_data_dict` 両方の `index['npc']` が id+1 に進む
  戻さない … 台帳のほうが先に進んでいれば触らない
  並び   … 33項目の並びが崩れない
  名簿空 … ロード直後で `world.characters` が空でも素データの辞書を見つける

背景: 実在 id だけ見て採ると台帳が追いつかず、次の町の生成でゲームが
同じ番号を踏む（ある世界の街で実際に起きた。GAME.md §2.23）。
"""
import copy
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import npcs  # noqa: E402


def existing(npc_id, area="0", facility="2"):
    data = copy.deepcopy(npcs.NEW_NPC_TEMPLATE)
    data.update({"name": "npc{}".format(npc_id), "id": str(npc_id),
                 "initial_location": {"area": area, "node": None,
                                      "facility": facility}})
    return data


class FakeWorld:
    def __init__(self, save):
        self.save_data_dict = save
        self.characters = {k: object() for k in save["npcs"]}
        self.built = []

    def generate_character(self, npc_id, value):
        assert npc_id in self.save_data_dict["npcs"], npc_id
        self.built.append(npc_id)
        self.characters[npc_id] = object()
        return self.characters[npc_id]


def make_app(ids, index_npc):
    save = {"npcs": {str(i): existing(i) for i in ids},
            "index": {"area": 9, "npc": index_npc}}
    world_dict = {"npcs": copy.deepcopy(save["npcs"]),
                  "index": {"area": 9, "npc": index_npc}}
    app = types.SimpleNamespace(save_data_dict=save, world_dict=world_dict)
    app.world = FakeWorld(save)
    return app


def check(label, cond):
    print("  {} {}".format("ok  " if cond else "FAIL", label))
    return bool(cond)


def main():
    ok = True
    log = []

    print("採番: 台帳が先行しているとき")
    app = make_app(range(0, 47), index_npc=50)
    ok &= check("free_id -> 50 (index 50 > max 46 + 1)", npcs.free_id(app) == "50")
    made = npcs.make_npc(app, {"name": "外套の女", "job": "adventure"}, "0", "2",
                         write=log.append)
    ok &= check("made 50", made == "50")
    ok &= check("index advanced in save", app.save_data_dict["index"]["npc"] == 51)
    ok &= check("index advanced in world_dict", app.world_dict["index"]["npc"] == 51)
    ok &= check("index logged", any("index['npc'] -> 51" in line for line in log))

    print("採番: 実在 id が先行しているとき（台帳が追いついていない古いセーブ）")
    app = make_app(range(0, 64), index_npc=50)
    ok &= check("free_id -> 64 (max 63 + 1 > index 50)", npcs.free_id(app) == "64")
    made = npcs.make_npc(app, {"name": "泥濘のニナ", "job": "adventure"}, "0", "6")
    ok &= check("made 64", made == "64")
    ok &= check("index caught up to 65", app.save_data_dict["index"]["npc"] == 65
                and app.world_dict["index"]["npc"] == 65)

    print("戻さない: 台帳が id より先なら触らない")
    app = make_app(range(0, 3), index_npc=100)
    made = npcs.make_npc(app, {"name": "x"}, "0", "2")
    ok &= check("made 100", made == "100")
    ok &= check("index -> 101", app.save_data_dict["index"]["npc"] == 101)
    ok &= check("advance_index(5) leaves 101", npcs.advance_index(app, "5") == []
                and app.save_data_dict["index"]["npc"] == 101)

    print("連続で作ると id が進む")
    app = make_app(range(0, 3), index_npc=3)
    a = npcs.make_npc(app, {"name": "a"}, "0", "2")
    b = npcs.make_npc(app, {"name": "b"}, "0", "2")
    ok &= check("3 then 4", (a, b) == ("3", "4"))
    ok &= check("index 5", app.world_dict["index"]["npc"] == 5)

    print("台帳が無くても落ちない")
    app = make_app(range(0, 3), index_npc=0)
    del app.save_data_dict["index"]; del app.world_dict["index"]
    ok &= check("free_id -> 3", npcs.free_id(app) == "3")
    ok &= check("make_npc works", npcs.make_npc(app, {"name": "c"}, "0", "2") == "3")

    print("並び順")
    app = make_app(range(0, 3), index_npc=3)
    made = npcs.make_npc(app, {"name": "d", "job": "inn"}, "0", "2")
    ok &= check("33 fields in order",
                tuple(app.save_data_dict["npcs"][made]) == npcs.NPC_FIELD_ORDER)

    print("世界の骨格には写しが入る")
    row = app.world_dict["npcs"][made]
    ok &= check("同じ中身", row == app.save_data_dict["npcs"][made])
    app.save_data_dict["npcs"][made]["config"]["is_dead"] = True
    app.save_data_dict["npcs"][made]["current_area"] = "9"
    ok &= check("セーブの側を書き換えても骨格は変わらない",
                not row["config"].get("is_dead") and row["current_area"] == "0")

    print("主人公と関わった記録がある人を数える（読むだけ）")
    def person(affinity=0, marks=("初対面",), count=0, here=("0", "2"), home=("0", "2"), **extra):
        return dict({"name": "n", "job": "adventure",
                     "relationship": {"player": {"affinity": affinity, "affinity_text": ["嫌いではない", "魅力を感じている"],
                                                 "relationship": list(marks), "conversation_count": count},
                                      "7": {"affinity": 9}},
                     "life_log": [], "current_log": [],
                     "memory": {"life_log": "", "memory_archive": [], "session_log": [],
                                "prior_area_summary": "", "brief_summary": "ゲーム開始"},
                     "initial_location": {"area": home[0], "node": None, "facility": home[1]},
                     "current_area": here[0], "current_location": here[1]}, **extra)
    skeleton = {
        "1": person(20, ["同行中", "仲間"], 2, life_log=[{"content": "…"}], current_log=["<会話>…"]),
        "2": person(),
        "4": {"relationship": person(-8)["relationship"], "current_log": []},
        "5": {"relationship": None}, "6": None,
        "8": person(0, [], 1),
        "9": person(0, ["Stranger"]),
        "10": person(0, []),
        "11": person(memory={"life_log": "…", "memory_archive": ["…"], "brief_summary": "ゲーム開始"}),
        "12": person(here=("5", "90")),
        "13": person(here=("61", "415")),
        "14": person(here=("1", "20")),
        "15": person(here=("5", "90"), home=("5", "90")),
        "16": person(here=("5", "90"), initial_location=None),
        "mod:x:1": person(30, ["同行中"], 3, current_log=["…"], here=("5", "90"))}
    areas = {"0": {"size": "city"}, "1": {"size": "town"}, "5": {"size": "dungeon"}}
    before = copy.deepcopy(skeleton)
    from instantale_modloader import i18n
    real_forms, i18n.game_forms = i18n.game_forms, lambda text: (text, "Stranger") if text == "初対面" else (text,)
    try:
        found = npcs.player_traces({"npcs": skeleton, "areas": areas})
    finally:
        i18n.game_forms = real_forms
    ok &= check("記録のある人だけ数える", found == {"relationship": ["1", "4", "8"],
                                       "memory": ["1", "11"], "place": ["12", "13"]})
    ok &= check("何も書き換えない", skeleton == before)
    ok &= check("エリアの表が読めなければ居場所は数えない",
                npcs.player_traces({"npcs": {"1": person(here=("5", "90"))}})["place"] == [])
    ok &= check("人物の表が無くても落ちない", npcs.player_traces({}) == npcs.player_traces(None)
                == {"relationship": [], "memory": [], "place": []})

    print("記録が初めから入っている世界で始めたら、ログに出す")
    from instantale_modloader import gates, loads, state
    hooks, lines = {}, []
    real_on, loads.on = loads.on, lambda owner, ctx, kinds, before=None, after=None, **k: hooks.update(
        {kind: (before, after) for kind in kinds})
    try:
        npcs.install_trace_notice(None, lines.append)
    finally:
        loads.on = real_on
    ok &= check("見るのは世界の組み立ての前だけ", list(hooks) == [loads.WORLD] and hooks[loads.WORLD][1] is None)

    def start(data, new=True):
        del lines[:]
        if new:
            state.begin_new_game("w")
        try:
            hooks[loads.WORLD][0](gates.Call(loads.WORLD, None, (), {}, app=None, save_data=data))
        finally:
            if new:
                state.end_new_game()
        return len(lines)
    data = {"npcs": {"1": person(20, ["同行中"], 1, current_log=["…"])}}
    kept = copy.deepcopy(data)
    ok &= check("続きを読むときは出さない", start(data, new=False) == 0)
    ok &= check("新しい主人公なら1行出し、データは変えない", start(data) == 1 and "'1'" in lines[0] and data == kept)
    ok &= check("記録が無ければ出さない", start({"npcs": {"1": person()}}) == 0 and start(None) == 0)

    print("実行時の名簿が空のとき（ロードの直後）")
    # 実機（`323_` の作業で踏んだ）: ロード直後の `world.characters` は
    # 1件しかなく、`npc_stores` が突き合わせる相手を持てずに `<none>` を返した。
    # `save_data_dict['npcs']` へ何も書かれないまま `generate_character` が
    # `KeyError` で落ちている。素データは中身の形でも見分ける。
    app = make_app(range(0, 44), index_npc=44)
    app.world.characters.clear()
    where = [name for name, _store in npcs.npc_stores(app)]
    ok &= check("save_data_dict['npcs'] を見つける",
                any("save_data_dict" in name for name in where))
    ok &= check("world_dict['npcs'] も見つける",
                any("world_dict" in name for name in where))
    made = npcs.make_npc(app, {"name": "ジョゼット", "job": "adventure"}, "0", "2")
    ok &= check("素データがセーブ側に入る",
                made in app.save_data_dict["npcs"])
    ok &= check("generate_character が通る（最後の手段に落ちない）",
                made in app.world.built)

    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
