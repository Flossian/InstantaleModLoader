# -*- coding: utf-8 -*-
"""ローダの窓口 `crimes`（罪の記録）・`absences`（不在）・`bonds`（仲間の受け止め方と決別）をゲーム抜きで通す。

    python tools/tests/test_crimes_bonds.py

  罪を書く   … 段階と知れ渡り方が決まった値だけを受け、通し番号は周回の中で重ならない
  誰が知るか … 居合わせた仲間は秘密の罪も、ほかの人物は発覚と噂だけを知っている
  重さ       … 知られていて償っていない罪だけを数える。償い・噂・上限・1度だけの引き継ぎ
  不在       … 日数が過ぎれば戻る。早く戻すこともできる
  受け止め方 … 重い段階で納得した人は軽い段階を話さない。不満を持たない人物は不服にならない
  決別       … 知っている秘密の罪が噂になる。戻ってきたら記録を消し、不服も解ける
  再加入     … 償いと好感度で決め方の文が変わる。何も変わらない間は前の断りを使う
"""
import os
import shutil
import sys
import tempfile
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import absences, bonds, crimes, npcs, rumors, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


class Ctx(BaseCtx):
    def __init__(self, state_dir):
        self.state_dir = state_dir

    def log_exc(self, msg):
        raise AssertionError(msg)


NOW = {"day": 100, "party": ["1", "2"], "affinity": {}}
PEOPLE = {key: types.SimpleNamespace(id=key, name="人物" + key, config={}, current_hp=1, max_hp=10)
          for key in ("1", "2", "3")}
app = types.SimpleNamespace(world=types.SimpleNamespace(characters=PEOPLE), in_conversation=None)
FAKES = {
    "game_day": lambda a: NOW["day"], "party_member_ids": lambda a: ["player"] + NOW["party"],
    "current_area": lambda a: "5", "area_id_of": lambda area: area, "area_name": lambda a, area: "土地" + str(area),
    "character_of": lambda a, npc_id: PEOPLE.get(str(npc_id)), "player_name": lambda a, fallback="": "主人公",
    "character_name": lambda a, npc_id: "人物" + str(npc_id)}


def main():
    ctx = Ctx(tempfile.mkdtemp(prefix="crimes_bonds_"))
    for module in (crimes, absences, bonds):
        setattr(sys, module._KEY_OVERRIDE_ATTR, "W×P")
        module._stores.bind(ctx, None)

    print("罪を書く")
    first = crimes.record(app, "香辛料の横流し", crimes.THEFT, target="香辛料商")
    check("省いた欄は、今日・今いる土地・今の同行者", (first["day"], first["area"], first["place"], first["seen"])
          == (100, "5", "土地5", ["1", "2"]), first)
    check("何も言わなければ秘密の罪", first["spread"] == crimes.SECRET and first["settled"] is None)
    check("決まっていない段階・知れ渡り方・空の行いは書かない",
          crimes.record(app, "x", 9) is None and crimes.record(app, "x", 1, spread="?") is None
          and crimes.record(app, " ", 1) is None and len(crimes.rows(app)) == 1)
    second = crimes.record(app, "商隊の襲撃", crimes.ROBBERY, spread=crimes.FOUND, seen=["1", "player"], area="6")
    check("番号は重ならず、主人公は居合わせた人に数えない", second["id"] == 2 and second["seen"] == ["1"], second)

    print("誰が知るか")
    check("居合わせた仲間は秘密も知っている", [r["id"] for r in crimes.known_to(app, "2")] == [1, 2])
    check("ほかの人物は発覚と噂だけ", [r["id"] for r in crimes.known_to(app, "3")] == [2])
    check("土地で絞る", crimes.public(app, area="5") == [] and len(crimes.public(app, area=6)) == 1)

    print("重さ")
    check("秘密の罪は数えない", crimes.weight(app) == crimes.WEIGHTS[crimes.ROBBERY], crimes.weight(app))
    check("目印より後だけを数えられる", crimes.weight(app, since_id=2) == 0 and crimes.last_id(app) == 2)
    text = crimes.story(app, crimes.rows(app), "ja")
    check("プロンプトの文は起きた順で、知れ渡り方が付く",
          text.splitlines()[0].startswith("・今日、土地5で香辛料の横流し（相手: 香辛料商。世間には知られていない）")
          and "発覚している" in text.splitlines()[1], text)
    check("その土地の知られた罪だけを償う", crimes.settle(app, area="6", how="fine") == 1
          and crimes.settle(app, how="fine") == 0 and crimes.weight(app) == 0, crimes.rows(app))
    check("償った罪も記録には残り、文に出る", "償いは済んでいる" in crimes.story(app, crimes.rows(app), "ja"))
    check("知っている人の口から噂になる", [r["id"] for r in crimes.leak(app, "2")] == [1]
          and crimes.weight(app) == crimes.WEIGHTS[crimes.THEFT] and crimes.leak(app, "2") == [])
    build = lambda a: [{"what": "昔の悪事", "stage": crimes.PETTY, "spread": crimes.RUMOR,  # noqa: E731
                        "area": "7", "day": crimes.UNKNOWN_DAY, "settled": 100}]
    check("前からの罪は持ち主ごとに1度だけ引き継ぐ",
          (crimes.import_once(app, "m", build), crimes.import_once(app, "m", build)) == (1, 0))
    old = crimes.rows(app)[-1]
    check("償い済みとして引き継いだ罪は重さに数えず、時期は「以前」、居合わせた人は居ない",
          old["settled"] == 100 and crimes.weight(app) == 3 and old["seen"] == []
          and crimes.line(app, old, "ja").startswith("・以前、"), old)
    kept, crimes.ROWS_MAX = crimes.ROWS_MAX, 3
    crimes.record(app, "無銭飲食", crimes.PETTY)
    crimes.ROWS_MAX = kept
    check("上限を超えたら、償い終えた古い行から落とす", [r["id"] for r in crimes.rows(app)] == [1, 3, 4],
          [r["id"] for r in crimes.rows(app)])

    print("不在")
    absences.rest(app, "3", 30, why="injury", by="m")
    check("休んでいる", absences.is_away(app, "3") and absences.days_left(app, "3") == 30
          and list(absences.away_ids(app)) == ["3"])
    NOW["day"] = 130
    check("日数が過ぎれば戻る", not absences.is_away(app, "3") and not list(absences.away_ids(app)))
    absences.rest(app, "3", 30)
    absences.end(app, "3")
    check("早く戻せる", not absences.is_away(app, "3"))

    print("受け止め方")
    bonds.note_party(app)
    check("30日経つまでは話さない", bonds.unspoken(app, "1", 31) is None)
    found = bonds.unspoken(app, "1", 30)
    check("居合わせた罪のうち、軽微でないもの", found is not None and found["stage"] == crimes.THEFT, found)
    bonds.set_view(app, "1", crimes.KILLING, bonds.ACCEPT)
    check("重い段階で納得した人は、軽い段階を話さない", bonds.unspoken(app, "1") is None)
    bonds.set_view(app, "2", crimes.THEFT, bonds.RESENT, "盗みは嫌いです")
    check("不服の段階", bonds.resented(app, "2") == crimes.THEFT and bonds.resented(app, "1") is None)
    bonds.set_view(app, "2", crimes.ROBBERY, bonds.ACCEPT)
    check("後で重い段階に納得すれば、軽い段階の不服も解ける", bonds.resented(app, "2") is None)
    bonds.set_view(app, "2", crimes.ROBBERY, bonds.RESENT)
    bonds.exempt("m", ctx, lambda a, npc_id: npc_id == "2")
    check("不満を持たない人物は不服にならない", bonds.resented(app, "2") is None and bonds.is_exempt(app, "2"))
    bonds.exempt("m", ctx, lambda a, npc_id: False)
    bonds.declare_topic("m", ctx, lambda a, npc_id: {"key": "faction:f1", "scene": lambda lang: ""}
                        if npc_id == "1" else None)
    check("罪のほかの話題は、話すまで残る", [row["key"] for row in bonds.topics(app, "1")] == ["faction:f1"])
    bonds.set_topic_view(app, "1", "faction:f1", bonds.RESENT)
    check("話した話題はもう出ない", bonds.topics(app, "1") == []
          and bonds.topic_view(app, "1", "faction:f1") == bonds.RESENT)

    print("決別")
    secret = crimes.record(app, "宿の主人の殺害", crimes.KILLING, seen=["2"])
    heard = []
    saved, rumors.spread = rumors.spread, lambda *args: heard.append(args)
    try:
        leaked = bonds.leave(app, "2", "受け入れられなかった", "もう行けません")
    finally:
        rumors.spread = saved
    check("離れた人が知る秘密の罪は噂になり、窓口 rumors に流れる",
          secret["id"] in [r["id"] for r in leaked]
          and [row[3] for row in heard] == ["無銭飲食", "宿の主人の殺害"], [row[3] for row in heard])
    check("噂の重さは手配度の目盛りで渡す（対決のきっかけの重さとは別）", [row[2] for row in heard] == [5, 30]
          and crimes.weight_of(secret) == 12, [row[2] for row in heard])
    NOW["party"] = ["1"]
    bonds.note_party(app)
    check("かつての仲間になる", bonds.former(app) == ["2"] and bonds.was_companion(app, "2"), bonds.former(app))
    PEOPLE["2"].config["is_dead"] = True
    check("亡くなった人は数えない", bonds.former(app) == [])
    PEOPLE["2"].config["is_dead"] = False
    note = bonds.parting_note(app, "2", "ja")
    check("会話の文に、理由・その時の言葉・知っている罪が入る",
          all(word in note for word in ("受け入れられなかった", "もう行けません", "宿の主人の殺害")), note)

    print("再加入")
    check("償っていない罪を知っていれば「まだ償われていない」", "まだ償われていない" in bonds.rule_text(app, "2", "ja"))
    bonds.answered(app, "2", False, "お断りします")
    check("何も変わらない間は前の断りを使う", bonds.refusal(app, "2") == "お断りします"
          and "お断りします" in bonds.parting_note(app, "2", "ja"))
    crimes.settle(app, how="prison", only_public=False)
    check("償えば聞き直す", bonds.refusal(app, "2") is None)
    check("償い済みでも、わだかまりは残っている", "まだ許せずに断るか" in bonds.rule_text(app, "2", "ja"))
    NOW["affinity"]["2"] = bonds.EASED_AFFINITY
    check("好感度が高ければ、わだかまりは薄れている", "もう薄れている" in bonds.rule_text(app, "2", "ja"))
    bonds._write_person(app, "2", {"left": dict(bonds.parting(app, "2"), attacked=True)})
    check("命を狙った人は、もっと高い好感度が要る", "もう薄れている" not in bonds.rule_text(app, "2", "ja"))
    check("雇用の返事を読む（1段内側の形も）",
          bonds.decision_of({"type": "recruitment_response", "accepted": False, "statement": "嫌だ"}) == (False, "嫌だ")
          and bonds.decision_of({"action": {"type": "recruitment_response", "accepted": True, "statement": "ああ"}})
          == (True, "ああ"))
    check("誘いへの答えでなければ None", bonds.decision_of({"type": "casual_response", "accepted": None}) is None
          and bonds.decision_of(None) is None)
    bonds.set_view(app, "2", crimes.KILLING, bonds.RESENT)
    bonds.set_topic_view(app, "2", "faction:f1", bonds.RESENT)
    NOW["party"] = ["1", "2"]
    bonds.note_party(app)
    check("戻ってきたら決別の記録が消え、不服も解ける", bonds.parting(app, "2") is None
          and bonds.resented(app, "2") is None and bonds.refusal(app, "2") is None, bonds.person(app, "2"))
    check("勢力との板挟みなど、罪のほかの話題の不服も解ける",
          bonds.topic_view(app, "2", "faction:f1") == bonds.ACCEPT, bonds.person(app, "2"))
    check("台詞の括弧と末尾の「。」は1組にそろえる", bonds.spoken(app, "1", "「行こう。」") == "人物1「行こう」",
          bonds.spoken(app, "1", "「行こう。」"))
    check("控えの無い周回では何も書かず、空を返す", _no_world())
    shutil.rmtree(ctx.state_dir, ignore_errors=True)


def reloads():
    """ゲームが先に外した仲間と、返事を待つ間の読み込み。"""
    ctx = Ctx(tempfile.mkdtemp(prefix="crimes_bonds_"))
    for module in (crimes, absences, bonds):
        setattr(sys, module._KEY_OVERRIDE_ATTR, "W×Q")
        module._stores.bind(ctx, None)
    print("会話の中で離れた仲間")
    NOW["party"] = ["1"]
    bonds.note_party(app)
    bonds.set_view(app, "1", crimes.ROBBERY, bonds.RESENT)
    NOW["party"] = []                       # 会話の返事で、ゲームが先に外す
    bonds.leave(app, "1", "許せない", "さよなら")
    check("もう外れていれば、外したとは答えない", bonds.part_company(app, "1") is False)
    NOW["party"] = ["1"]                    # 移動も日送りもせずに雇い直す
    bonds.note_party(app)
    check("その場で雇い直しても、決別が消えて納得済みになる", bonds.parting(app, "1") is None
          and bonds.resented(app, "1") is None, bonds.person(app, "1"))

    print("家族の返事を待つ間の読み込み")
    offers, play, log = {}, {"key": "W×Q"}, []
    screen = types.SimpleNamespace(say=lambda a, text: log.append(text), busy_on=lambda a: log.append("busy"),
                                   busy_off=lambda a, restore=True: log.append("free"),
                                   start_phase=lambda *a, **k: log.append("join"),
                                   run_phase=lambda a, text, body, **k: body(a))
    nothing = lambda *a, **k: None  # noqa: E731
    window = types.SimpleNamespace(edit=nothing, answer=nothing)
    kept = [(bonds.ui, "Screen", lambda *a, **k: screen), (bonds.ui, "cls_of", lambda name: lambda a: object()),
            (bonds.crimes, "install", nothing), (bonds.arrivals, "install", nothing), (bonds.arrivals, "on", nothing),
            (bonds.durations, "on_days", nothing), (bonds.modnpc, "install", nothing), (bonds.modnpc, "register", nothing),
            (bonds.prompts, "window", lambda *a, **k: window), (bonds.choices, "repaint", lambda a: log.append("paint")),
            (bonds.choices, "provide", lambda c, s, offer=None, **k: offers.update(fn=offer)),
            (bonds.state, "playthrough_key", lambda a: play["key"])]
    saved = [(holder, name, getattr(holder, name)) for holder, name, _new in kept]
    real_ask = bonds._ask_family
    for holder, name, new in kept:
        setattr(holder, name, new)
    try:
        ctx.logger = None
        bonds.install(ctx, lambda text: None)
        NOW["party"] = []
        bonds.leave(app, "1", "許せない", "さよなら")
        view = types.SimpleNamespace(partner="1", buttons=[], find=lambda spec: {"text": "パーティに入れる"})
        for accepts in (False, True, None):
            def ask(*_a, **_k):
                play["key"] = "別×Q"
                return accepts, "返事"
            bonds._ask_family, play["key"] = ask, "W×Q"
            del log[:]
            offers["fn"](app, view)[0].on_press(app)
            check("別のセーブを読み込んだら、返事も加入も起こさない（{}）".format(accepts),
                  log == ["busy", "free", "paint"] and not bonds.person(app, "1").get("reply"), log)
        bonds._ask_family, play["key"] = lambda *a, **k: (True, "返事"), "W×Q"
        del log[:]
        offers["fn"](app, view)[0].on_press(app)
        check("読み込んでいなければ加わる", log[-1] == "join", log)
    finally:
        bonds._ask_family = real_ask
        for holder, name, old in saved:
            setattr(holder, name, old)


def _no_world():
    for module in (crimes, absences, bonds):
        setattr(sys, module._KEY_OVERRIDE_ATTR, None)
    blank = types.SimpleNamespace(world=None, player=None, in_conversation=None)
    return crimes.record(blank, "x", 1) is None and crimes.rows(blank) == [] and not absences.is_away(blank, "1") \
        and bonds.person(blank, "1") == {} and bonds.former(blank) == []


saved_ui = {name: getattr(ui, name) for name in FAKES}
saved_affinity = npcs.affinity_of
for fake_name, fake in FAKES.items():
    setattr(ui, fake_name, fake)
npcs.affinity_of = lambda a, npc_id: NOW["affinity"].get(str(npc_id), 0)
try:
    main()
    reloads()
finally:
    npcs.affinity_of = saved_affinity
    for fake_name, real in saved_ui.items():
        setattr(ui, fake_name, real)
print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
