# -*- coding: utf-8 -*-
"""ゲームの訳の表で照合する口（`i18n.game_forms` / `game_translations` / `game_patterns` / `game_shapes`。TECH.md §5.17）と、
それを使うローダの部品をゲーム抜きで通す。

    python tools/tests/test_i18n_game_match.py

確認するもの:

  表が無い     … `scripts.languages` が無い・表が無いときは原文だけ。文字列でない値は空
  game_translations … 完全一致の表の行の全部。無ければ正規表現の表で原文の全体に合う最初の行を全言語ぶん埋める。
                 ゲームの言語の文は `tr` の答えで上書きする。表に無い言語は入れない
  game_forms   … 原文 → ゲームの言語 → ほかの言語の順で重なりなし
  game_patterns … 原文と今の言語の形。組の名前は原文の番号。順の入れ替え・同じ組の2回目・入れ子の組・`\\g<1>`。
                 日本語表示・表に無い原文・置き換えが無い言語は原文だけ。読めない原文は `re.error`
  game_shapes  … 文型に見本を埋めて `tr` に通した答えから、見本を額の形に替えた正規表現。`tr` を包む書き換えも入る。
                 日本語表示・訳されない・見本が残らない・読めない文型は空
  ui.choice_key … 施設の choices の鍵を原文 → 訳の順で探す
  talk_summary … 英語の開け閉めだけの会話は「関わっていない」。日本語の答えは前と同じ
  durations    … 英語の世界の旅の記録の日数を英語の言い方で直す。日本語の形の記録は英語の文にしてから直す。
                 日本語表示では前と同じ
  modnpc       … `default_relationship` はゲームの訳。`DEFAULT_RELATIONSHIP` の値は前のまま
  expressions  … `guide()` は前と同じ日本語。`guide("en")` は英語の文
"""
import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "runtime"))
from instantale_modloader import durations, expressions, i18n, modnpc, talk_summary, ui  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print("  {}  {}{}".format("ok  " if ok else "FAIL", name, "  " + str(detail) if not ok and detail else ""))
    if not ok:
        failures.append(name)


BS = chr(92)
WALK = r"<旅の記録>(.+)は徒歩で、3ヵ月の時間をかけて「(.+)」から「(.+)」へと移動した。"
COACH = r"<旅の記録>(.+)は馬車を利用し、14日間の時間をかけて「(.+)」から「(.+)」へと移動した。"
STAY = r"(\d+)ヵ月泊まることにした。"
DAMAGE = r"(.+)は(\d+)のダメージを受けた。"
TEXTS = {
    "<行動: 話しかける>": {"ja": "<行動: 話しかける>", "en": "<Action: Talk>", "zh-Hant": "<行動: 交談>"},
    "<行動: 会話を終了する>": {"ja": "<行動: 会話を終了する>", "en": "<Action: End Conversation>"},
    "<行動: 取引を終了する>": {"ja": "<行動: 取引を終了する>", "en": "<Action: End Trade>"},
    "会話を終了する": {"ja": "会話を終了する", "en": "Finish Conversation"},
    "売買する": {"ja": "売買する", "en": "Trade", "zh-Hant": "買賣"},
    "初対面": {"ja": "初対面", "en": "Stranger"},
    "警戒心がある": {"ja": "警戒心がある", "en": "Wary"},
    "空": {"ja": "空", "en": ""},
}
ROWS = [
    (STAY, {"ja": BS + "1ヵ月泊まることにした。", "en": "You decided to stay for " + BS + "1 months."}),
    (WALK, {"ja": "", "en": "<Travel log>" + BS + "1 traveled on foot, taking 3 months to go from \"" + BS + "2\" to \""
            + BS + "3\"."}),
    (COACH, {"en": "<Travel log>" + BS + "1 traveled by carriage, taking 14 days to go from \"" + BS + "2\" to \""
             + BS + "3\"."}),
    (DAMAGE, {"en": "You suffered " + BS + "2 damage to " + BS + "1. (" + BS + "g<2>)"}),
    (r"(.+)ヵ月", {"en": BS + "1 months", "zh-Hant": BS + "1個月"}),
    (r"(.+)日", {"en": BS + "1 days"}),
    (r"((\d+)人)が来た。", {"en": BS + "1 came."}),
    (r"(.+)と(.+)", {"en": BS + "1 and " + BS + "1"}),
    (r"(\d+)枚", {"en": ""}),
]
PATTERNS = [(re.compile(pattern), texts) for pattern, texts in ROWS]


def tr(text):
    """ゲームの `tr` の偽物（完全一致 → 正規表現の先頭から部分一致で1回置き換える）。"""
    lang = languages.language
    row = TEXTS.get(text)
    if row is not None:
        return row.get(lang) or text
    for compiled, templates in PATTERNS:
        if compiled.search(text) and templates.get(lang):
            return compiled.sub(templates[lang], text, count=1)
    return text


saved = sys.modules.get("scripts.languages")
languages = types.SimpleNamespace(language="en", tr=tr, translate_dict=TEXTS, pattern_dict=PATTERNS)
try:
    # ================================================================ 表が無い
    print("[表が無い]")
    sys.modules.pop("scripts.languages", None)
    i18n.reset()
    check("game_translations は原文だけ", i18n.game_translations("売買する") == {"ja": "売買する"})
    check("game_forms は原文だけ", i18n.game_forms("売買する") == ("売買する",))
    check("game_patterns は原文だけ", [regex.pattern for regex in i18n.game_patterns(STAY)] == [STAY])
    check("文字列でない値", i18n.game_translations(None) == {} and i18n.game_forms(5) == () and i18n.game_patterns(5) == ())
    check("squash", i18n.squash(" <Action:  Talk>\n") == "<Action:Talk>" and i18n.squash(None) == "")

    sys.modules["scripts.languages"] = languages
    i18n.reset()
    # ================================================================ game_translations
    print("[game_translations]")
    check("完全一致の表の行の全部（空の訳は入れない）",
          i18n.game_translations("<行動: 話しかける>") == {"ja": "<行動: 話しかける>", "en": "<Action: Talk>",
                                                           "zh-Hant": "<行動: 交談>"}
          and i18n.game_translations("空") == {"ja": "空"}, i18n.game_translations("空"))
    check("正規表現の表で全体に合う行を全言語ぶん埋める", i18n.game_translations("5ヵ月")
          == {"ja": "5ヵ月", "en": "5 months", "zh-Hant": "5個月"}, i18n.game_translations("5ヵ月"))
    check("全体に合わない行は使わない（20日間は (.+)日 に全体では合わない）",
          i18n.game_translations("20日間").get("zh-Hant") is None
          and i18n.game_translations("20日") == {"ja": "20日", "en": "20 days"}, i18n.game_translations("20日間"))
    languages.tr = lambda text: tr(text).replace("Trade", "Barter")       # tr を包む MOD の書き換え
    check("ゲームの言語の文は tr の答えで上書きする", i18n.game_translations("売買する")["en"] == "Barter"
          and i18n.game_translations("売買する")["zh-Hant"] == "買賣")
    languages.tr = tr
    check("表に無い文は原文だけ", i18n.game_translations("知らない文") == {"ja": "知らない文"})

    # ================================================================ game_forms
    print("[game_forms]")
    check("原文 → ゲームの言語 → ほかの言語", i18n.game_forms("売買する") == ("売買する", "Trade", "買賣"))
    languages.language = "zh-Hant"
    check("ゲームの言語が2番目", i18n.game_forms("売買する") == ("売買する", "買賣", "Trade"), i18n.game_forms("売買する"))
    languages.language = "en"
    with i18n.override("ja"):
        check("override は効かない", i18n.game_forms("売買する")[1] == "Trade")

    # ================================================================ game_patterns
    print("[game_patterns]")
    got = i18n.game_patterns(STAY)
    check("原文と英語の形", len(got) == 2 and got[0].pattern == STAY
          and got[1].fullmatch("You decided to stay for 4 months.") is not None
          and got[1].fullmatch("You decided to stay for 4 months.").group(1) == "4"
          and got[1].fullmatch("You decided to stay for four months.") is None, [regex.pattern for regex in got])
    check("コンパイル済みの正規表現も受ける", len(i18n.game_patterns(PATTERNS[0][0])) == 2)
    got = i18n.game_patterns(DAMAGE)
    found = got[1].fullmatch("You suffered 12 damage to Kai. (12)") if len(got) == 2 else None
    check("順が入れ替わる行は名前で読む・同じ組の2回目は同じ字・\\g<2> も参照", found is not None
          and found.group("g1") == "Kai" and found.group("g2") == "12"
          and got[1].fullmatch("You suffered 12 damage to Kai. (13)") is None, [regex.pattern for regex in got])
    got = i18n.game_patterns(r"((\d+)人)が来た。")
    found = got[1].fullmatch("3人 came.") if len(got) == 2 else None
    check("入れ子の組は番号をずらさない", found is not None and found.group("g1") == "3人" and len(found.groups()) == 1,
          [regex.pattern for regex in got])
    got = i18n.game_patterns(r"(.+)と(.+)")
    check("同じ組の2回目は同じ字", len(got) == 2 and got[1].fullmatch("A and A") is not None
          and got[1].fullmatch("A and B") is None)
    check("置き換えが空の言語は原文だけ", len(i18n.game_patterns(r"(\d+)枚")) == 1 and len(i18n.game_patterns(WALK)) == 2)
    languages.language = "ja"
    check("日本語表示は原文だけ", len(i18n.game_patterns(STAY)) == 1)
    languages.language = "zh-Hant"
    check("置き換えの無い言語は原文だけ", len(i18n.game_patterns(STAY)) == 1)
    languages.language = "en"
    check("表に無い原文は原文だけ", [regex.pattern for regex in i18n.game_patterns(r"(\d+)人")] == [r"(\d+)人"])
    try:
        i18n.game_patterns("(")
        check("読めない原文は re.error", False)
    except re.error:
        check("読めない原文は re.error", True)

    # ================================================================ game_shapes
    print("[game_shapes]")
    shapes = i18n.game_shapes("{}日")
    check("tr の答えの見本を額の形に替える", len(shapes) == 1 and shapes[0].search("Stay 1,200 days") is not None
          and shapes[0].search("Stay many days") is None, [regex.pattern for regex in shapes])
    check("見本と額の形を渡せる", i18n.game_shapes("{}日", sample=7, fill=r"\d")[0].fullmatch("3 days") is not None)
    check("{} の無い文型はゲームの言語の文そのもの",
          [regex.pattern for regex in i18n.game_shapes("売買する")] == [re.escape("Trade")])
    languages.tr = lambda text: tr(text).replace("days", "suns")       # tr を包む MOD の書き換え
    check("tr を包む MOD の書き換えも入る", i18n.game_shapes("{}日")[0].fullmatch("5 suns") is not None)
    languages.tr = lambda text: "Some days" if text.endswith("日") else tr(text)
    check("答えに見本が残らなければ空", i18n.game_shapes("{}日") == ())
    languages.tr = tr
    check("訳されない文は空", i18n.game_shapes("知らない{}文") == ())
    check("文字列でない・読めない文型は空", i18n.game_shapes(None) == () and i18n.game_shapes("{0}{1}") == ())
    languages.language = "ja"
    check("日本語表示は空", i18n.game_shapes("{}日") == ())
    languages.language = "en"

    # ================================================================ ui.choice_key
    print("[ui.choice_key]")
    check("英語の店の鍵", ui.choice_key({"Trade": 1, "Leave": 2}, "売買する") == "Trade")
    check("原文の鍵が先", ui.choice_key({"Trade": 1, "売買する": 2}, "売買する") == "売買する")
    check("ボタンの字の並びも受ける", ui.choice_key(["Leave", "買賣"], "売買する") == "買賣")
    check("無ければ None", ui.choice_key({"Leave": 1}, "売買する") is None and ui.choice_key(None, "売買する") is None
          and ui.choice_key(5, "売買する") is None and ui.choice_key({"x": 1}, None) is None)

    # ================================================================ talk_summary
    print("[talk_summary]")

    def user(*lines):
        return [{"role": "user", "content": line} for line in lines]

    check("英語の開け閉めだけなら関わっていない", talk_summary.player_engaged(
        user("<Action: Talk>", "<Action:End Conversation>")) is False)
    check("英語の取引の終わりも開け閉め", talk_summary.player_engaged(user("<Action: Talk>", "<Action: End Trade>")) is False)
    check("英語で何か言えば関わった", talk_summary.player_engaged(user("<Action: Talk>", "Hello")) is True)
    check("ボタンの字は記法ではない", talk_summary.player_engaged(user("Finish Conversation")) is True)
    check("日本語の開け閉めだけ（全角の印も）", talk_summary.player_engaged(
        user("<行動: 話しかける>", "＜行動：会話を終了する＞")) is False)
    check("日本語のほかの行動は関わった", talk_summary.player_engaged(user("<行動: 話しかける>", "<行動: 品物を渡した>")) is True)
    check("公開の定数は前のまま", talk_summary.TRIVIAL_ACTIONS == ("話しかける", "会話を終了する", "取引を終了する")
          and talk_summary.action_of("<Action: Talk>") is None)

    # ================================================================ durations
    print("[durations]")
    walk_en = '<Travel log>Kai traveled on foot, taking 3 months to go from "A" to "B".'
    coach_ja = "<旅の記録>カイは馬車を利用し、14日間の時間をかけて「甲」から「乙」へと移動した。"
    other = "<Travel log>Kai took 3 months."
    player = types.SimpleNamespace(life_log=[
        {"content": other, "day_start": 0, "day_end": 150},
        {"content": walk_en, "day_start": 0, "day_end": 150},
        {"content": coach_ja, "day_start": 0, "day_end": 20},
    ])
    app = types.SimpleNamespace(party={}, player=player)
    lines = []
    check("英語の世界の記録を2件直す", durations.correct_travel_records(app, lines.append) == 2, lines)
    check("英語の記録は英語の言い方で", player.life_log[1]["content"]
          == '<Travel log>Kai traveled on foot, taking 5 months to go from "A" to "B".', player.life_log[1]["content"])
    check("日本語の形の記録は英語の文にしてから直す", player.life_log[2]["content"]
          == '<Travel log>カイ traveled by carriage, taking 20 days to go from "甲" to "乙".', player.life_log[2]["content"])
    check("旅の記録でない文は触らない", player.life_log[0]["content"] == other)
    check("直した記録は直し直さない", durations.correct_travel_records(app) == 0)
    # ゲームは記録の末尾に改行を付けて書く（実機）。改行を除いて見分け、直した文に付け戻す
    coach_en_nl = '<Travel log>Kai traveled by carriage, taking 14 days to go from "A" to "B".\n'
    player.life_log = [{"content": coach_en_nl, "day_start": 43, "day_end": 50},
                       {"content": coach_ja + "\n", "day_start": 0, "day_end": 20}]
    check("末尾に改行のある英語の記録も直す", durations.correct_travel_records(app) == 2
          and player.life_log[0]["content"]
          == '<Travel log>Kai traveled by carriage, taking 7 days to go from "A" to "B".\n', player.life_log)
    check("末尾に改行のある日本語の形の記録も英語の文にして改行を残す", player.life_log[1]["content"]
          == '<Travel log>カイ traveled by carriage, taking 20 days to go from "甲" to "乙".\n', player.life_log)
    languages.language = "ja"
    i18n.reset()
    player.life_log = [{"content": coach_ja, "day_start": 0, "day_end": 20},
                       {"content": walk_en, "day_start": 0, "day_end": 150}]
    check("日本語表示は日本語の記録だけを前と同じに直す", durations.correct_travel_records(app) == 1
          and player.life_log[0]["content"] == coach_ja.replace("14日間", "20日間")
          and player.life_log[1]["content"] == walk_en, player.life_log)
    languages.language = "en"
    i18n.reset()

    # ================================================================ modnpc
    print("[modnpc]")
    made = modnpc.default_relationship()
    check("default_relationship はゲームの訳", made["player"]["affinity_text"] == "Wary"
          and made["player"]["relationship"] == ["Stranger"] and made["player"]["conversation_count"] == 0, made)
    check("DEFAULT_RELATIONSHIP の値は前のまま", modnpc.DEFAULT_RELATIONSHIP == {
        "player": {"affinity": 0, "affinity_text": "警戒心がある", "relationship": ["初対面"], "conversation_count": 0}})
    check("plain_data は訳した関係を書く", modnpc.plain_data({})["relationship"]["player"]["relationship"] == ["Stranger"])
    languages.language = "ja"
    check("日本語表示は前と同じ中身", modnpc.default_relationship() == modnpc.DEFAULT_RELATIONSHIP)
    languages.language = "en"

    # ================================================================ expressions
    print("[expressions]")
    check("guide() は前と同じ日本語", expressions.guide() == expressions.GUIDE and expressions.GUIDE.startswith("neutral=普段の顔")
          and expressions.guide("ja") == expressions.GUIDE)
    english = expressions.guide("en")
    check("guide('en') は英語の文", english.startswith("neutral=usual face, smile=") and english.endswith("If unclear, neutral")
          and not re.search("[ぁ-んァ-ン一-龥]", english), english)
    check("表に無い言語は英語の文（ローダの言語ごとの表の落とし先。TECH.md §5.3）",
          expressions.guide("ru") == english)
    check("追加の表情の意味は登録された文のまま", "blush=照れる" in expressions.guide_of(
        [("neutral", "普段の顔"), ("blush", "照れる")], "en"))

    # ================================================================ 行動の記法
    print("[行動の記法]")
    heads = i18n.action_heads()
    check("記法の頭はゲームの表の見本の行から（表に無い言語は控えの頭）",
          heads["en"] == "<Action: " and heads["zh-Hant"] == "<行動: " and heads["ja"] == "<行動: "
          and heads["ru"] == "<Действие: ", heads)
    check("日本語の記法は前と同じ字", i18n.action_text("依頼の話を切り出した", "ja") == "<行動: 依頼の話を切り出した>")
    check("英語の記法", i18n.action_text("Brought up a job", "en") == "<Action: Brought up a job>")
    check("頭の無い言語は英語の頭", i18n.action_text("x", "xx") == "<Action: x>")
    check("記法の中身を読む（どの言語の頭でも・空白の違いも）",
          i18n.action_body(" <Action: Talk>\n") == "Talk" and i18n.action_body("<行動:話しかける>") == "話しかける"
          and i18n.action_body("<Действие: Заговорить>") == "Заговорить")
    check("記法でなければ None", i18n.action_body("<Note: x>") is None and i18n.action_body("Talk") is None
          and i18n.action_body(None) is None and i18n.action_body("<Action: x") is None)
finally:
    if saved is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved
    i18n.reset()

print()
if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("all ok")
