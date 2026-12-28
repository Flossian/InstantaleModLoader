# -*- coding: utf-8 -*-
"""405_regional_economy をゲーム抜きで通す。

    python tools/tests/test_regional_economy.py

LLM もゲームも要らない部分だけを見る。

  規模     … 街かダンジョンかを素データの `areas[*]["size"]` から決める。
             **実行時の `Area.size` は読めない**（`324_` の実機 38/38）ので
             `save_data_dict` / `world_dict` から取る
  門       … 街はプロフィールを作り、ダンジョンは作らない。
             世界構造（`World.structure`）は保存されないので条件にしない
  倍率     … 需給スコア 1〜5 と、強い変動 / 弱い変動 の対応
  矢印     … プレイヤー側は需要過多が上向き。店主側は 6-score で引き直すので、
             表が対称であれば必ず逆を向く
  スコア   … 名指しの品がジャンルより先。どちらにも当たらなければ 3
"""
import importlib.util
import io
import os
import sys

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir,
                                        "out", "test"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


MOD_DIR, MOD = find_mod("_regional_economy")

spec = importlib.util.spec_from_file_location(
    "regional_economy_mod", MOD, submodule_search_locations=[MOD_DIR])
mod = importlib.util.module_from_spec(spec)
sys.modules["regional_economy_mod"] = mod
spec.loader.exec_module(mod)


# ---------------------------------------------------------------- 偽ゲーム
class App:
    """`world_dict` と `save_data_dict` だけの app（405 が読むのはここ）。"""

    def __init__(self, world=None, save=None):
        if world is not None:
            self.world_dict = world
        if save is not None:
            self.save_data_dict = save


def world(name, areas):
    return {"world_data": {"name": name}, "areas": areas}


#: 実セーブを復号して確かめた形（3世界とも街9件、残りは全部 dungeon）。
AREAS = {
    "0": {"name": "土地F0", "size": "city", "connections": ["1", "4"]},
    "1": {"name": "土地F1", "size": "town", "connections": ["0"]},
    "4": {"name": "土地F4", "size": "village", "connections": ["0"]},
    "9": {"name": "土地F9", "size": "dungeon", "connections": []},
}


def main():
    print("[エリアの規模]")
    app = App(world("テスト", AREAS))
    check("都市が読める", mod._area_size(app, "0") == "city")
    check("町が読める", mod._area_size(app, "1") == "town")
    check("村が読める", mod._area_size(app, "4") == "village")
    check("ダンジョンが読める", mod._area_size(app, "9") == "dungeon")
    check("id は数でも文字列でも同じ", mod._area_size(app, 0) == "city")
    check("知らない id は None", mod._area_size(app, "99") is None)
    check("id が空なら None", mod._area_size(app, "") is None)
    check("app が無ければ None", mod._area_size(None, "0") is None)
    check("areas が無ければ None",
          mod._area_size(App({"world_data": {"name": "空"}}), "0") is None)
    check("大文字と空白は均す",
          mod._area_size(App(world("T", {"0": {"size": " CITY "}})), "0") == "city")
    check("size が文字列でなければ None",
          mod._area_size(App(world("T", {"0": {"size": 3}})), "0") is None)

    print("[遊んでいるセーブ側を優先する]")
    # 同じ id が別の世界で別の規模を持つことがある。
    # 世界名が食い違うときは、いま遊んでいるセーブ側を採る（405 の既存の決まり）。
    app = App(world("古い世界", {"0": {"size": "dungeon"}}),
              world("いまの世界", {"0": {"size": "city"}}))
    check("世界名が食い違えばセーブ側", mod._area_size(app, "0") == "city")
    app = App(world("同じ世界", {"0": {"size": "city"}}),
              world("同じ世界", {"0": {"size": "city"}}))
    check("一致していれば同じ答え", mod._area_size(app, "0") == "city")

    print("[プロフィールを作る門]")
    # **世界構造は条件にしない。** `World.structure` は保存される world_data の
    # 5項目に入らないので、ロードした世界では必ず読めない（GAME.md §2.27）。
    app = App(world("テスト", AREAS))
    for area_id, size in (("0", "city"), ("1", "town"), ("4", "village")):
        check("{} はプロフィールを作る".format(size),
              mod._area_size(app, area_id) in mod.SETTLEMENT_SIZES)
    check("ダンジョンは作らない",
          mod._area_size(app, "9") not in mod.SETTLEMENT_SIZES)
    check("読めないエリアは作らない",
          mod._area_size(app, "99") not in mod.SETTLEMENT_SIZES)
    check("街の規模は3語", tuple(mod.SETTLEMENT_SIZES) == ("village", "town", "city"),
          mod.SETTLEMENT_SIZES)
    check("構造を引く関数は残っていない",
          not hasattr(mod, "_active_world_structure"))

    print("[需給スコアの倍率]")
    mod.STRONG_FLUCTUATION_MULTIPLIER = 1.5
    mod.WEAK_FLUCTUATION_MULTIPLIER = 1.2
    check("5（需要過多）は強い変動", mod._regional_multiplier(5) == 1.5)
    check("4 は弱い変動", mod._regional_multiplier(4) == 1.2)
    check("3 は等倍", mod._regional_multiplier(3) == 1.0)
    check("2 は弱い変動の逆数", abs(mod._regional_multiplier(2) - 1 / 1.2) < 1e-9)
    check("1（供給過多）は強い変動の逆数",
          abs(mod._regional_multiplier(1) - 1 / 1.5) < 1e-9)
    check("知らないスコアは等倍", mod._regional_multiplier(9) == 1.0)
    mod.STRONG_FLUCTUATION_MULTIPLIER = "こわれた"
    check("設定が壊れていたら等倍", mod._regional_multiplier(5) == 1.0)
    mod.STRONG_FLUCTUATION_MULTIPLIER = 1.5

    print("[表示は値段の増減（%）]")
    # 既定は 強い変動 1.5 / 弱い変動 1.2。
    check("5（需要過多）は +50%", mod._score_percent(5) == "（価格+50%）",
          mod._score_percent(5))
    check("4 は +20%", mod._score_percent(4) == "（価格+20%）",
          mod._score_percent(4))
    check("3 は空（別のスイッチで `-`）", mod._score_percent(3) == "")
    check("変動なしには既定で何も出さない",
          mod.SCORE_MARK_3 is False and mod.configured_score_mark(3) == "",
          (mod.SCORE_MARK_3, mod.configured_score_mark(3)))
    mod.SCORE_MARK_3 = True
    check("スイッチをONにすると `-` が出る", mod.configured_score_mark(3) == "-")
    mod.SCORE_MARK_3 = False
    check("動いた品には常に表示が付く",
          all(mod.configured_score_mark(s) for s in (1, 2, 4, 5)))
    specialty = {"classification": "major_product", "score": 5}
    check("特産品の score は価格の印にしない",
          mod._classification_price_score(specialty) == 3
          and mod.configured_score_mark(mod._classification_price_score(specialty)) == "")
    with open(mod.__file__, encoding="utf-8") as handle:
        source = handle.read()
    check("説明欄の印も値段と同じ score を使う",
          "= _classification_display_score(" not in source)
    check("2 は -17%", mod._score_percent(2) == "（価格-17%）",
          mod._score_percent(2))
    check("1（供給過多）は -33%", mod._score_percent(1) == "（価格-33%）",
          mod._score_percent(1))
    mod.STRONG_FLUCTUATION_MULTIPLIER = 2.0
    check("設定を変えれば表示も変わる", mod._score_percent(5) == "（価格+100%）",
          mod._score_percent(5))
    mod.STRONG_FLUCTUATION_MULTIPLIER = 1.5
    check("符号が必ず付く",
          all(("+" in mod._score_percent(s)) or ("-" in mod._score_percent(s))
              for s in (1, 2, 4, 5)))
    # 品名の横に数字だけが出ると、何の%か読み取れない。
    check("何の%かが表示に書いてある",
          all("価格" in mod._score_percent(s) for s in (1, 2, 4, 5)),
          mod._score_percent(5))
    # 英語の画面では割合と特産品の印も英語。色の見分け（符号と %）はそのまま効く（lang/en.json。TECH.md §5.17）。
    from instantale_modloader import i18n
    with i18n.override("en"):
        check("英語: 割合の印", mod._score_percent(5) == "(Price +50%)"
              and mod._score_percent(1) == "(Price -33%)", mod._score_percent(5))
        check("英語: 割合の印でも値上がりと値下がりを見分ける",
              mod.GAIN_MARK_COLOR in mod.colored_mark(mod._score_percent(5))
              and mod.LOSS_MARK_COLOR in mod.colored_mark(mod._score_percent(1)))
        check("英語: 既定の特産品の印",
              mod.t(mod.DEFAULT_SPECIALTY_MARK_TEXT) == "(Specialty)")
    check("特産品の印の原文は設定の既定と同じ",
          mod.DEFAULT_SPECIALTY_MARK_TEXT == mod.SPECIALTY_MARK == mod.SPECIALTY_MARK_CHOICES[0])

    print("[割合と矢印を切り替える]")
    check("既定は割合", mod.MARK_STYLE == mod.MARK_STYLE_PERCENT, mod.MARK_STYLE)
    # 選ぶ画面で形が分かるよう、選択肢の綴りそのものに例を入れてある。
    check("選択肢に表示例が入っている",
          "+20%" in mod.MARK_STYLE_PERCENT and "↑↑" in mod.MARK_STYLE_ARROW,
          (mod.MARK_STYLE_PERCENT, mod.MARK_STYLE_ARROW))
    # 例の書き方を変えても保存済みの設定が効くよう、頭の語だけで見分ける。
    mod.MARK_STYLE = "矢印"
    check("例が付いていない綴りでも矢印になる",
          mod.configured_score_mark(5) == "↑↑", mod.configured_score_mark(5))
    mod.MARK_STYLE = mod.MARK_STYLE_ARROW
    check("矢印にすると矢印が出る", mod.configured_score_mark(5) == "↑↑",
          mod.configured_score_mark(5))
    check("矢印も値段の向き（値上がりが上）",
          mod.configured_score_mark(5) == "↑↑"
          and mod.configured_score_mark(1) == "↓↓")
    check("矢印でも変動なしは既定で出ない", mod.configured_score_mark(3) == "")
    # 形が変わっても色の意味は同じ。向きで決めているので両方に効く。
    for style in (mod.MARK_STYLE_PERCENT, mod.MARK_STYLE_ARROW):
        mod.MARK_STYLE = style
        up = mod.configured_score_mark(5)
        down = mod.configured_score_mark(1)
        check("{}: 自分の品の値上がりは得の色".format(style),
              mod.GAIN_MARK_COLOR in mod.colored_mark(up))
        check("{}: 店の品の値上がりは損の色".format(style),
              mod.LOSS_MARK_COLOR in mod.colored_mark(up, trade_owner=True))
        check("{}: 自分の品の値下がりは損の色".format(style),
              mod.LOSS_MARK_COLOR in mod.colored_mark(down))
    check("知らない綴りなら割合に倒れる",
          (setattr(mod, "MARK_STYLE", "なにか") or
           "価格" in mod.configured_score_mark(5)))
    mod.MARK_STYLE = mod.MARK_STYLE_PERCENT

    print("[プロフィールの中身]")
    # ジャンル別スコアは作るのをやめた。値付けは品ごとの検品が決めるので、
    # 誰も読まないものを毎回LLMに作らせていた。
    check("ジャンル表は残っていない", not hasattr(mod, "GENRES"))
    check("ジャンル別スコアを組む関数も無い", not hasattr(mod, "_genre_scores"))
    check("推測で値付けする関数も無い", not hasattr(mod, "_score_for_item"))
    prompt = mod._build_messages({
        "world_key": "W", "area_id": "1", "area_name": "街",
        "world_overview": "概要", "area_overview": "説明"})[0]["content"]
    check("頼み文にジャンルを求める文が無い", "genre" not in prompt)
    check("要約と品名は引き続き求める",
          all(word in prompt for word in ("regional_economy_summary",
                                          "major_products", "surplus_goods",
                                          "shortage_goods")))

    print("[揃ったプロフィールかの判定]")
    # ここでジャンル表を要求すると、新しく作った控えが毎回「未完成」になって
    # 作り直し続ける。
    check("要約があれば揃っている",
          mod._record_ready({"regional_economy_summary": "鉱山の街"}))
    check("要約が空なら揃っていない",
          not mod._record_ready({"regional_economy_summary": "  "}))
    check("ジャンル表だけでは揃っていない",
          not mod._record_ready({"genre_scores": {"ore": 2}}))
    check("辞書でなければ揃っていない", not mod._record_ready(None))

    print("[検品のプロンプトと突き合わせ]")
    # 固定の指示だけを system に置く。街や棚が変わっても前半が変わらない形。
    snap = {"world_key": "W", "area_id": "5", "area_name": "土地F5",
            "world_overview": "概要", "area_overview": "説明"}
    econ = {"regional_economy_summary": "鉱山の町。",
            "major_industries": ["採掘"], "major_products": ["魔導鋼"],
            "surplus_goods": ["鉄鉱石"], "shortage_goods": ["小麦"]}
    goods = [{"item_key": "k%d" % i, "content_key": "c%d" % i,
              "item_id": "i%d" % i, "name": name, "description": "",
              "item_type": "", "item_detail": "", "rarity": "common"}
             for i, name in enumerate(("鉄鉱石", "小麦", "謎の石"))]
    msgs = mod._build_classification_messages(snap, econ, goods)
    head = next(x["content"] for x in msgs if x["role"] == "system")
    body = next(x["content"] for x in msgs if x["role"] == "user")
    check("system は街や棚の中身を含まない",
          all(word not in head for word in ("土地F5", "鉄鉱石", "鉱山の町")), head[-80:])
    check("街も棚も user にある",
          all(word in body for word in ("土地F5", "鉄鉱石", "鉱山の町")))
    other = mod._build_classification_messages(
        {"world_key": "W2", "area_id": "9", "area_name": "別の街",
         "world_overview": "", "area_overview": ""}, econ, goods)
    check("街が変わっても system は同じ",
          next(x["content"] for x in other if x["role"] == "system") == head)
    check("内部の鍵は渡さない", "item_key" not in body and "item_id" not in body,
          body[:120])
    check("商品には連番が振られる", '"n": 1' in body and '"n": 3' in body)

    print("[英語の世界のプロンプト]")
    # 指示は日本語のまま、書かせる言語だけ世界の言語にする（TECH.md §5.3）。日本語の世界は1字も変えない。
    from instantale_modloader import llm
    rule_en = llm.language_rule("en")
    ja_profile = mod._build_messages(snap)[0]["content"]
    ja_specialty = mod._specialty_messages(snap, econ, "魔導鋼", 10)[0]["content"]
    check("日本語: プロフィールは日本語で 200 字程度・物品名も日本語",
          "概要として日本語で200文字程度記述" in ja_profile
          and "物品名は必ず日本語で書く" in ja_profile and '"要約"' in ja_profile
          and '"特産品1"' in ja_profile and rule_en not in ja_profile, ja_profile[:200])
    check("日本語: 検品の理由は日本語・言語の指示なし",
          "reason:判断理由を日本語で短く記載" in head and rule_en not in head)
    check("日本語: 特産品は一字一句同じ日本語", "一字一句同じ日本語にする" in ja_specialty
          and rule_en not in ja_specialty)
    long_summary = "あ" * 600
    profile_data = {"regional_economy_summary": long_summary,
                    "major_industries": ["採掘", "精錬"], "major_products": ["魔導鋼", "銅鍋"],
                    "surplus_goods": ["鉄鉱石", "石炭"], "shortage_goods": ["小麦", "塩"]}
    saved_count = mod.REGIONAL_ECONOMY_ITEM_COUNT
    mod.REGIONAL_ECONOMY_ITEM_COUNT = 2
    try:
        ja_cut = mod._normalize_profile(profile_data)["regional_economy_summary"]
        check("日本語: 要約は設定の 200 字で切る",
              ja_cut == mod.frames.short(long_summary, mod.REGIONAL_ECONOMY_SUMMARY_CHARS), len(ja_cut))
        with i18n.override("en"):
            en_profile = mod._build_messages(snap)
            en_classify = mod._build_classification_messages(snap, econ, goods)
            en_specialty = mod._specialty_messages(snap, econ, "starsteel", 10)
            en_text = en_profile[0]["content"]
            check("英語: プロフィールは英語で 500 字程度（設定 200 × 2.5）",
                  "概要として英語で500文字程度記述" in en_text and "物品名は必ず英語で書く" in en_text, en_text[:300])
            check("英語: 見本の仮の値も英語", '"summary"' in en_text and '"product 1"' in en_text
                  and "特産品1" not in en_text, en_text[-300:])
            check("英語: プロフィールの頼みの末尾に出力の言語の指示", en_text.endswith(rule_en), en_text[-80:])
            check("英語: 検品の理由は英語・末尾に言語の指示",
                  "reason:判断理由を英語で短く記載" in en_classify[0]["content"]
                  and en_classify[0]["content"].endswith(rule_en))
            check("英語: 特産品は一字一句同じ英語・末尾に言語の指示",
                  "一字一句同じ英語にする" in en_specialty[0]["content"]
                  and en_specialty[0]["content"].endswith(rule_en))
            en_cut = mod._normalize_profile(profile_data)["regional_economy_summary"]
            check("英語: 要約は 500 字まで残す", en_cut == mod.frames.short(long_summary, 500), len(en_cut))
        check("英語の後も日本語の頼みは元のまま", mod._build_messages(snap)[0]["content"] == ja_profile)
        # 表に無い言語は英語の倍率（TECH.md §5.17。前の版は日本語の字数のままだった）
        check("表に無い言語の要約の字数は英語の長さ",
              mod._summary_chars("zh-Hant") == mod._summary_chars("en")
              and mod._summary_chars("ja") == mod.REGIONAL_ECONOMY_SUMMARY_CHARS,
              (mod._summary_chars("zh-Hant"), mod._summary_chars("en")))
    finally:
        mod.REGIONAL_ECONOMY_ITEM_COUNT = saved_count

    print("[応答の突き合わせ]")

    def classify(rows):
        got = mod._normalize_batch({"items": rows}, goods, econ)
        return [(c["item_name"], c["classification"], c["score"]) for c in got]

    ordered = [
        {"n": 1, "classification": "surplus_good", "score": 1,
         "matched_goods": ["鉄鉱石"]},
        {"n": 2, "classification": "shortage_good", "score": 5,
         "matched_goods": ["小麦"]},
        {"n": 3, "classification": "unclassified", "score": 3,
         "matched_goods": []}]
    want = [("鉄鉱石", "surplus_good", 1), ("小麦", "shortage_good", 5),
            ("謎の石", "unclassified", 3)]
    check("順番どおりなら入力順に並ぶ", classify(ordered) == want, classify(ordered))
    check("順番が崩れても連番で拾う",
          classify(list(reversed(ordered))) == want,
          classify(list(reversed(ordered))))
    check("連番が文字列でも拾う",
          classify([{"n": "2", "classification": "shortage_good", "score": 5,
                     "matched_goods": ["小麦"]}])[1]
          == ("小麦", "shortage_good", 5))
    check("連番が無ければ名前で拾う",
          classify([{"item_name": "小麦", "classification": "shortage_good",
                     "score": 5, "matched_goods": ["小麦"]}])[1]
          == ("小麦", "shortage_good", 5))
    check("返って来なかった品は未分類",
          classify([])[0] == ("鉄鉱石", "unclassified", 3))
    # `matched_goods` は飾りではない。照合が空なら分類を捨てる。
    check("照合が空なら分類を採らない",
          classify([{"n": 1, "classification": "surplus_good", "score": 1}])[0]
          == ("鉄鉱石", "unclassified", 3))

    print("[検品の控えは内容で引く]")

    class Goods:
        """`scripts.items.Item` の、検品に関わるところだけ。"""

        def __init__(self, name="宝石", iid="item_1", desc="澄んだ石",
                     detail="gem", rarity="common"):
            self.name = name
            self.id = iid
            self.description = desc
            self.item_type = "material"
            self.rarity = rarity
            self.attributes = {"item_detail": detail}

    one = mod._item_snapshot(Goods(iid="item_1"))
    two = mod._item_snapshot(Goods(iid="item_2"))       # 買って棚に作り直された品
    other = mod._item_snapshot(Goods(iid="item_3", desc="濁った石"))
    check("1回の問い合わせでは品ごとに別の鍵",
          len({one["item_key"], two["item_key"], other["item_key"]}) == 3)
    check("内容が同じなら控えの鍵は同じ（内部IDを含めない）",
          one["content_key"] == two["content_key"],
          (one["content_key"], two["content_key"]))
    check("内容が違えば控えの鍵も違う",
          one["content_key"] != other["content_key"])

    print("[控えは state に残ったぶんも引く]")
    state = {"classification_lock": __import__("threading").RLock(),
             "classifications": {}}
    scope = ("テスト", "5")
    record = {"classifications": {one["content_key"]: {"score": 5}}}
    check("state の控えが引ける",
          mod._known_classification(state, scope, record,
                                    one["content_key"]) == {"score": 5})
    check("買って作り直された品も同じ答え",
          mod._known_classification(state, scope, record,
                                    two["content_key"]) == {"score": 5})
    check("知らない品は None",
          mod._known_classification(state, scope, record,
                                    other["content_key"]) is None)
    check("控えの無いエリアでも落ちない",
          mod._known_classification(state, scope, {}, one["content_key"]) is None)

    print("[聞くのは未検品のぶんだけ]")
    wanted = mod._unclassified(state, scope, record, [one, two, other])
    check("既知の2件は聞かない", [s["content_key"] for s in wanted]
          == [other["content_key"]], [s["name"] for s in wanted])
    check("全部既知なら空",
          mod._unclassified(state, scope, record, [one, two]) == [])
    check("エリアが分からなければ聞かない",
          mod._unclassified(state, None, record, [other]) == [])

    print("[実行中の控えが state より先]")
    state["classifications"][(scope, other["content_key"])] = {"score": 1}
    check("実行中の控えが引ける",
          mod._known_classification(state, scope, record,
                                    other["content_key"]) == {"score": 1})
    check("それも聞かなくなる",
          mod._unclassified(state, scope, record, [one, two, other]) == [])

    print("[矢印の色]")
    # 色は**向き**で決める。スコアで決めると、表記が反転する店主側だけ
    # 色と向きが食い違う（緑の下向き矢印が出る）。

    class Ctx(BaseCtx):
        """色付けに要るぶんだけの偽 ctx。"""
        generation = 1
        _mod = "405_regional_economy"
        mod_dir = MOD_DIR
        # 本物の ctx.mod_name と同じく MOD のフォルダ名（窓口に名乗る持ち主名）
        mod_name = os.path.basename(MOD_DIR)

        def out_path(self, *p):
            path = os.path.join(OUT_DIR, *p)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            return path

        state_path = out_path

        def on_ready(self, fn, **kw):
            return None


    holder = {}
    original_wrap = Ctx.wrap

    # `colored_mark` は apply() の中にあるので、包みの登録に相乗りして取り出す。
    def capture_wrap(self, target, **kw):
        holder.setdefault("ctx", self)
        return original_wrap(self, target, **kw)

    Ctx.wrap = capture_wrap
    ctx = Ctx()
    mod.apply(ctx)
    check("色付きで当てても例外が出ない", not ctx.errors, ctx.errors)

    # 品を並べ終えた直後にも検品する（売買画面を開く手前で待たない。VERIFICATION.md §3.114）。
    laid = "__main__:ShoppingStartManagerRemake.set_item_from_world_data"
    check("品を並べ終えた直後の入口を包む", laid in ctx.hooks, sorted(ctx.hooks))
    if laid in ctx.hooks:
        got = ctx.hooks[laid](lambda self, *a, **k: "laid", object(), None, 1)
        check("並べる処理の戻り値はそのまま（店が引けなくても）", got == "laid", got)
        check("引けない場面でも例外を出さない", not ctx.errors, ctx.errors)

    # 売買を押したとき（窓口 shopping の ENTER）。元の処理の間だけ在庫生成の印を立て、投げても戻す。
    enter = "__main__:ShoppingStartManagerRemake.execute"
    check("売買を押したときの入口を包む", enter in ctx.hooks, sorted(ctx.hooks))
    if enter in ctx.hooks:
        seen_batch = []
        manager = object()
        mod._store()["stock_batch"] = None

        def failing_enter(self, *a, **k):
            seen_batch.append(mod._store().get("stock_batch"))
            raise RuntimeError("enter failed")

        try:
            ctx.hooks[enter](failing_enter, manager, "売買する")
        except RuntimeError:
            pass
        check("元の処理の間は印が立ち、投げても前の印へ戻る",
              len(seen_batch) == 1 and isinstance(seen_batch[0], dict)
              and seen_batch[0].get("manager") == id(manager)
              and mod._store().get("stock_batch") is None, (seen_batch, mod._store().get("stock_batch")))
    check("売買画面を閉じる入口（窓口 twin_windows の CLOSE）を包む",
          "__main__:InstantaleApp.close_shopping_window_process" in ctx.hooks, sorted(ctx.hooks))
    check("説明欄の入口（窓口 items の DETAIL）を包む",
          "scripts.hud.new_hud:ItemDetailBox.update_content" in ctx.hooks, sorted(ctx.hooks))
    detail = ctx.hooks.get("scripts.hud.new_hud:ItemDetailBox.update_content")
    if detail is not None:
        got = detail(lambda self, *a, **k: "drawn", object(), object())
        check("説明欄の戻り値はそのまま（地点が引けなくても）", got == "drawn", got)
    check("窓口に載せても例外を出さない", not ctx.errors, ctx.errors)

    check("得と損で別の色", mod.GAIN_MARK_COLOR != mod.LOSS_MARK_COLOR)
    check("色は6桁のHTML色",
          all(len(c) == 7 and c.startswith("#")
              for c in (mod.GAIN_MARK_COLOR, mod.LOSS_MARK_COLOR)),
          (mod.GAIN_MARK_COLOR, mod.LOSS_MARK_COLOR))
    check("色の設定がモジュールに在る", hasattr(mod, "COLOR_SCORE_MARKS"))

    # 値段が上がることの意味は左右で逆。自分の品なら高く売れて得、
    # 店の品なら余計に払うので損。数字は同じで、色だけが分かれる。
    paint = mod.colored_mark
    if True:
        up, down = mod._score_percent(5), mod._score_percent(1)
        mine_up = paint(up, trade_owner=False)
        shop_up = paint(up, trade_owner=True)
        mine_down = paint(down, trade_owner=False)
        shop_down = paint(down, trade_owner=True)
        check("数字は左右で同じ",
              up in mine_up and up in shop_up, (mine_up, shop_up))
        check("自分の品が値上がり＝得の色", mod.GAIN_MARK_COLOR in mine_up, mine_up)
        check("店の品が値上がり＝損の色", mod.LOSS_MARK_COLOR in shop_up, shop_up)
        check("自分の品が値下がり＝損の色", mod.LOSS_MARK_COLOR in mine_down, mine_down)
        check("店の品が値下がり＝得の色", mod.GAIN_MARK_COLOR in shop_down, shop_down)
        check("等倍には色を付けない", paint("-", trade_owner=False) == "-")

        mod.REVERSE_TRADE_MARK = False
        check("反転を切ると色は値段の向きだけを表す",
              mod.GAIN_MARK_COLOR in paint(up, trade_owner=True))
        mod.REVERSE_TRADE_MARK = True

        mod.COLOR_SCORE_MARKS = False
        check("色を切れば素の文字", paint(up, trade_owner=True) == up)
        mod.COLOR_SCORE_MARKS = True

    print("[注入し直しで降りたワーカーの残した仕事]")
    # 前の世代のワーカーは `ctx.superseded()` で降り、待ち行列に残った仕事の
    # `pending` と Event はそのまま残る。同じ地点が積まれに来たら、積み直さずに
    # ワーカーを立て直して片付ける（品揃えが待ちの上限まで止まらない）。
    import threading
    import types as _types

    class GenCtx(Ctx):
        #: 作るたびに次の世代にする。ローダの窓口の関所（`arrivals` など）は1つの世代に1枚で、
        #: 同じ世代の2つ目の ctx には包みが渡らない（本番の注入し直しは世代が進む）。
        _last_generation = [Ctx.generation]

        def __init__(self):
            Ctx.__init__(self)
            self.gone = False
            GenCtx._last_generation[0] += 1
            self.generation = GenCtx._last_generation[0]

        def superseded(self):
            return self.gone

    area = _types.SimpleNamespace(id="0", name="土地F0")
    app = App(world("ワーカーの世界", AREAS))
    app.player = _types.SimpleNamespace(current_area=area)
    move = "__main__:MovePhaseManager.move_phase"
    asked = []
    original_ask = mod._ask_profile
    mod._ask_profile = lambda c, w, snap: asked.append(snap["area_id"]) or None

    def left_over(state, old_ctx, worker):
        """前の世代が降りた後の形を置く。`(scope, Event)`。"""
        snapshot = mod._snapshot(app)
        scope = (snapshot["world_key"], snapshot["area_id"])
        event = threading.Event()
        with state["data_lock"]:
            state["pending"].add(scope)
            state["profile_events"][scope] = event
        state["jobs"].put((snapshot, "left over"))
        state["worker"] = worker
        state["worker_ctx"] = old_ctx
        return scope, event

    try:
        for label, still_running in (("降りきった", False), ("まだ降りる途中", True)):
            if hasattr(sys, mod.STATE_STORE_ATTR):
                delattr(sys, mod.STATE_STORE_ATTR)
            old_ctx = GenCtx()
            mod.apply(old_ctx)
            old_ctx.gone = True
            hold = threading.Event()
            stuck = threading.Thread(target=hold.wait, daemon=True)
            if still_running:
                stuck.start()
            state = mod._store()
            scope, event = left_over(state, old_ctx, stuck if still_running else None)
            new_ctx = GenCtx()
            mod.apply(new_ctx)
            del asked[:]
            new_ctx.hooks[move](lambda self: None, _types.SimpleNamespace(app=app))
            done = event.wait(timeout=10)
            hold.set()
            check("{}: 残った仕事が片付く".format(label), done)
            check("{}: 積み直さない（1回だけ聞く）".format(label), asked == ["0"], asked)
            check("{}: pending が空く".format(label), scope not in state["pending"],
                  state["pending"])
            check("{}: 例外が出ない".format(label),
                  not new_ctx.errors and not old_ctx.errors, new_ctx.errors + old_ctx.errors)
            new_ctx.gone = True
            if done:                 # 片付かなかったときに検査ごと止まらないように
                state["jobs"].join()
    finally:
        mod._ask_profile = original_ask
        if hasattr(sys, mod.STATE_STORE_ATTR):
            delattr(sys, mod.STATE_STORE_ATTR)

    print("[検品を待つ間に別のセーブが開かれた]")
    # 答えは控えに残す（払った問い合わせを無駄にしない）。売買画面は前のセーブの品を並べるので、開かない。
    shop_scope = ("検品の世界", "0")
    fakes = {"_scope_of": lambda a: shop_scope, "_load_bucket": lambda *a: {}, "_record_of": lambda *a: {"id": "0"},
             "_record_ready": lambda record: True, "_snapshot": lambda a: {"world_key": shop_scope[0], "area_id": shop_scope[1]},
             "_item_snapshots": lambda *a: [{"content_key": "剣"}], "_unclassified": lambda st, sc, rec, items: list(items),
             "_remember_classifications": lambda st, sc, items, got: {"剣": got[0]},
             "_save_classifications": lambda c, st, w, name, area_id, fresh: kept.append(fresh)}
    originals = {name: getattr(mod, name) for name in list(fakes) + ["_ask_classification"]}
    clock = _types.ModuleType("kivy.clock")
    clock.Clock = _types.SimpleNamespace(schedule_once=lambda fn, delay=0: fn(0), schedule_interval=lambda fn, poll: None)
    real_kivy = {name: sys.modules.get(name) for name in ("kivy", "kivy.clock")}
    toggle = "__main__:InstantaleApp.toggle_twin_inventory_window"
    try:
        sys.modules.update({"kivy": _types.ModuleType("kivy"), "kivy.clock": clock})
        for name, fake in fakes.items():
            setattr(mod, name, fake)
        for label, reload_now, opens in (("そのまま", False, 1), ("別のセーブ", True, 0)):
            if hasattr(sys, mod.STATE_STORE_ATTR):
                delattr(sys, mod.STATE_STORE_ATTR)
            kept, opened, asking = [], [], threading.Event()
            shop_app = App(world(shop_scope[0], AREAS))
            shop_app.world, shop_app.is_button_enabled, shop_app.to_display_buttons = object(), True, ["売買する"]
            shop_app.buttons, shop_app.refresh_choice_buttons = [{"text": "売買する"}], lambda *a, **k: None

            def answer(*args):
                asking.wait(5)
                return ["武器"]

            mod._ask_classification = answer
            trade_ctx = GenCtx()
            mod.apply(trade_ctx)
            before = set(threading.enumerate())
            trade_ctx.hooks[toggle](lambda *a, **k: opened.append(a[1:]), shop_app, None, None, "店", mod.TRADE_SITUATION)
            held = list(opened)
            if reload_now:
                shop_app.world = object()
            asking.set()
            for worker in set(threading.enumerate()) - before:
                worker.join(5)
            check("{}: 検品の間は売買画面を開かず、答えは控えに残す".format(label), not held and kept == [{"剣": "武器"}], (held, kept))
            check("{}: 売買画面を{}".format(label, "開く" if opens else "開かない"), len(opened) == opens, opened)
            check("{}: 待機表示が残らず、もう一度検品できる".format(label), shop_app.is_button_enabled is not False
                  and not mod._store()["classification_pending"], shop_app.is_button_enabled)
            check("{}: 例外が出ない".format(label), not trade_ctx.errors, trade_ctx.errors)
            trade_ctx.gone = True
    finally:
        for name, real in originals.items():
            setattr(mod, name, real)
        for name, real in real_kivy.items():
            sys.modules.pop(name, None)
            if real is not None:
                sys.modules[name] = real
        if hasattr(sys, mod.STATE_STORE_ATTR):
            delattr(sys, mod.STATE_STORE_ATTR)

    print("[待ちの途中で注入し直された前の世代のワーカー]")
    # 前の世代のワーカーが `jobs.get` で待っている間に注入し直しが来ると、
    # 次の世代が積んだ仕事を前の世代が取る。捨てずに待ち行列へ戻して降りる。
    # 待ちから戻って降りるときは、次の世代のワーカーの登録を消さない。
    asked2 = []
    mod._ask_profile = lambda c, w, snap: asked2.append(snap["area_id"]) or None
    try:
        if hasattr(sys, mod.STATE_STORE_ATTR):
            delattr(sys, mod.STATE_STORE_ATTR)
        old_ctx = GenCtx()
        mod.apply(old_ctx)
        old_ctx.hooks[move](lambda self: None, _types.SimpleNamespace(app=app))
        state = mod._store()
        state["jobs"].join()                     # 1件目を片付けて、次の仕事を待っている
        old_worker = state["worker"]
        check("前の世代のワーカーが待っている",
              old_worker is not None and old_worker.is_alive() and asked2 == ["0"], asked2)
        old_ctx.gone = True
        scope, event = left_over(state, old_ctx, old_worker)
        old_worker.join(timeout=10)
        check("前の世代は降りる", not old_worker.is_alive())
        check("取った仕事を捨てない（Event を立てない）", not event.is_set())
        check("取った仕事を待ち行列へ戻す",
              state["jobs"].qsize() == 1 and scope in state["pending"],
              (state["jobs"].qsize(), state["pending"]))
        check("前の世代は仕事を処理しない", asked2 == ["0"], asked2)

        new_ctx = GenCtx()
        mod.apply(new_ctx)
        new_ctx.hooks[move](lambda self: None, _types.SimpleNamespace(app=app))
        done = event.wait(timeout=10)
        check("戻した仕事を次の世代が片付ける", done and asked2 == ["0", "0"], asked2)

        # 次の世代のワーカーを前の世代に見立て、さらに次の世代が登録された形にする。
        new_worker = state["worker"]
        newer = threading.Thread(target=threading.Event().wait, args=(15,), daemon=True)
        newer.start()
        with state["worker_lock"]:
            state["worker"] = newer
        if new_worker is not None:
            new_worker.join(timeout=10)          # 5秒の待ちが切れて降りる
        check("待ちから降りても次の世代の登録を消さない", state["worker"] is newer,
              state["worker"])
        check("例外が出ない", not new_ctx.errors and not old_ctx.errors,
              new_ctx.errors + old_ctx.errors)
        new_ctx.gone = True
    finally:
        mod._ask_profile = original_ask
        if hasattr(sys, mod.STATE_STORE_ATTR):
            delattr(sys, mod.STATE_STORE_ATTR)

    print("[繰り返し]")
    # apply のたびに同じ中身で出る `installed:` と関所の `adjusts item prices` は、
    # 注入の間に1回だけ書く（`ctx.logger(span="injection", unrepeated=True)`）。中身が変わったときと、
    # 注入し直した後（ログが世代送りされた後）は書く。
    log_path = os.path.join(OUT_DIR, "regional_economy.log")
    start = [os.path.getsize(log_path) if os.path.isfile(log_path) else 0]

    def counts():
        with io.open(log_path, encoding="utf-8") as fh:
            fh.seek(start[0])
            lines = fh.read().splitlines()
        return (sum(1 for line in lines if "] installed: " in line),
                sum(1 for line in lines if "adjusts item prices" in line))

    ctxs = []
    saved_strong = mod.STRONG_FLUCTUATION_MULTIPLIER
    # ローダの `prices.adjust` も、同じ持ち主・同じ種類の行は注入1回に1度しか書かない。
    # 本物では注入し直すとローダごと読み直されて空に戻るので、ここでは手で空にする。
    from instantale_modloader import prices as loader_prices
    import instantale_modloader as loader

    def reinjected():
        """注入し直しでローダが読み直された形（関所の書いた控えと、注入の間のログの覚えが空に戻る）。"""
        loader_prices._adjust_written.clear()
        for key in [k for k in loader._LOGGER_SPANS if k[0] == Ctx._mod]:
            del loader._LOGGER_SPANS[key]

    reinjected()
    try:
        if hasattr(sys, mod.STATE_STORE_ATTR):
            delattr(sys, mod.STATE_STORE_ATTR)
        for _ in range(3):                     # 最初の boot と、遅れて当て直す2回
            ctxs.append(GenCtx())
            mod.apply(ctxs[-1])
        check("同じ中身なら当て直しても1回だけ書く", counts() == (1, 1), counts())

        mod.STRONG_FLUCTUATION_MULTIPLIER = saved_strong + 0.5
        ctxs.append(GenCtx())
        mod.apply(ctxs[-1])
        check("中身が変われば書く", counts() == (2, 1), counts())

        # 注入のときにログが世代送りされた形。新しいログに書き直す。
        os.replace(log_path, log_path + ".1")
        start[0] = 0
        reinjected()
        for _ in range(2):
            ctxs.append(GenCtx())
            mod.apply(ctxs[-1])
        check("世代送りされたら新しいログに1回だけ書く", counts() == (1, 1), counts())
        os.remove(log_path + ".1")
        check("例外が出ない", not any(c.errors for c in ctxs),
              [c.errors for c in ctxs])
    finally:
        mod.STRONG_FLUCTUATION_MULTIPLIER = saved_strong
        for c in ctxs:
            c.gone = True
        if hasattr(sys, mod.STATE_STORE_ATTR):
            delattr(sys, mod.STATE_STORE_ATTR)

    print("")
    if failures:
        print("失敗: {}".format(", ".join(failures)))
        return 1
    print("すべて通った")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
