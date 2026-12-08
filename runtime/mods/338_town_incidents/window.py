# -*- coding: utf-8 -*-
"""各地の出来事の窓を描く（Kivy）。中身は `incidents.view_model` が組んだものをそのまま描く。

部品はローダの `panels`（TECH.md §3.3.17）で、`339_` の勢力と情勢の窓と同じ作り。
左に進行中の出来事の札（段階の札と3段の目盛り・日数・概要・影響・依頼）、右に「この1年に終わったもの」。
どちらもスクロールできる。見た目は VERIFICATION.md §3.97「各地の出来事のウィンドウ」。
"""
from instantale_modloader import i18n, panels

from . import incidents

t = i18n.translator(__file__)

TITLE = i18n.mark("各地の出来事")
#: 段の調子（`incidents.stage_tones`）の色。困り事は 黄・橙・赤、良い出来事は 若草・緑、収束などの静かな段は灰。
TONE_COLORS = {"bad1": (0.886, 0.769, 0.353, 1), "bad2": (0.91, 0.588, 0.251, 1),
               "bad3": (0.886, 0.329, 0.282, 1), "good1": (0.588, 0.804, 0.471, 1),
               "good2": (0.376, 0.769, 0.588, 1), "calm": (0.647, 0.647, 0.647, 1)}
GREEN = (0.376, 0.769, 0.588, 1)
AMBER = (0.91, 0.659, 0.282, 1)
RED = (0.886, 0.329, 0.282, 1)
#: 影響の数字の色。主人公から見て得は緑、損は赤、売り買いが同じ向きに動く（半々）は橙。
EFFECT_COLORS = {incidents.GOOD: GREEN, incidents.BAD: RED, incidents.MIXED: AMBER}
QUEST_COLORS = {incidents.QUEST_PLAIN: panels.TEXT, incidents.QUEST_PENDING: panels.DIM,
                incidents.QUEST_RIVAL: AMBER, incidents.QUEST_GONE: panels.DIM}
END_COLORS = {incidents.END_PLAYER: GREEN, incidents.END_RIVAL: AMBER, incidents.END_NATURAL: panels.DIM}
EMPTY_ACTIVE = i18n.mark("いま、各地で目立った出来事は起きていない。")
EMPTY_ENDED = i18n.mark("この1年に終わった出来事はない。")
STAGE_CAPTION = i18n.mark("段階")
EFFECTS_HEAD = i18n.mark("影響")
QUEST_HEAD = i18n.mark("依頼")
#: 見出しと中身の間の空き。
GAP = i18n.mark("　")
ENDED_ROW = i18n.mark("{town}　{name}")
ENDED_TITLE = i18n.mark("この1年に終わったもの")
HERE_TEXT = i18n.mark("現在地　{here}")

#: ウィンドウの中身の文（`incidents.VIEW_WORDS` と同じ鍵・同じ原文）。incidents.py は設定画面（tool.py）が
#: ローダ抜きで読むので、訳はここで引いて `incidents.view_model(words=…)` に渡す。
#: 品の並びの区切り（`goods_sep`）だけは文脈つきのキーなので `GOODS_SEP` に分けてある。
VIEW_WORDS = {
    "since_unknown": i18n.mark("いつからかは分からない"),
    "since_new": i18n.mark("起きたばかり"),
    "since_while": i18n.mark("少し前から続いている"),
    "since_long": i18n.mark("長く続いている"),
    "next_unknown": i18n.mark("先は分からないが、"),
    "next_soon": i18n.mark("じきに"),
    "next_later": i18n.mark("しばらく先に"),
    "next_far": i18n.mark("まだ先に"),
    "ago_unknown": i18n.mark("いつか"),
    "ago_recent": i18n.mark("最近"),
    "ago_while": i18n.mark("少し前"),
    "ago_long": i18n.mark("だいぶ前"),
    "days_vague": i18n.mark("{since}。{when}{verb}かもしれない。"),
    "days_number": i18n.mark("発生から{since}日。{verb}まで約{left}日。"),
    "all_goods": i18n.mark("全品"),
    "some_goods": i18n.mark("ある品"),
    "buy_up": i18n.mark("{what}が値上がり"),
    "buy_down": i18n.mark("{what}が値下がり"),
    "sell_up": i18n.mark("{what}が高く売れる"),
    "sell_down": i18n.mark("{what}が安くしか売れない"),
    "both_up": i18n.mark("{what}が値上がり（売っても高い）"),
    "both_down": i18n.mark("{what}が値下がり（売っても安い）"),
    "buy_rate": i18n.mark("{what}の買値"),
    "sell_rate": i18n.mark("{what}の売値"),
    "both_rate": i18n.mark("{what}の売り買い"),
    "inn_up": i18n.mark("宿代が値上がり"),
    "inn_down": i18n.mark("宿代が値下がり"),
    "inn_rate": i18n.mark("宿代"),
    "effect_sep": i18n.mark("、"),
    "quest_pending": i18n.mark("まだ出ていない（{guild}で掲示板を開くと出る）。"),
    "town_guild": i18n.mark("その街のギルド"),
    "quest_rival": i18n.mark("冒険者の{name}が解決に向けて動き始めた。"),
    "someone": i18n.mark("誰か"),
    "quest_gone": i18n.mark("掲示板から消えている。"),
    "posted_titled": i18n.mark("掲示板に出ている（「{title}」）。"),
    "posted": i18n.mark("掲示板に出ている。"),
    "ended_player": i18n.mark("解決した"),
    "ended_rival": i18n.mark("冒険者の{name}が解決した"),
    "ended_other": i18n.mark("ほかの冒険者が解決した"),
    "ended_unknown": i18n.mark("終わった"),
    "today": i18n.mark("今日"),
    "days_ago": i18n.mark("{days}日前"),
    "here_some": i18n.mark("（この街で{names}が進行中）"),
    "here_none": i18n.mark("（この街で進行中の出来事はない）"),
    "names_sep": i18n.mark("・"),
    "period": i18n.mark("。"),
    "goods_weapon": i18n.mark("武器"),
    "goods_wearable": i18n.mark("防具"),
    "goods_medicine": i18n.mark("薬の類"),
    "goods_food": i18n.mark("食べ物の類"),
    "goods_utility": i18n.mark("道具"),
    "goods_material": i18n.mark("素材"),
}
#: 品の種類を並べる区切り。名前の並び（`names_sep`）と同じ「・」だが、英語では「/」にする。
GOODS_SEP = i18n.mark("・", _ctx="品の並び")

#: 同梱の出来事の表（`incidents.default.json`）と `incidents.py` の既定の、段の名前・移るときの言い方・
#: 終わった欄の言い方。ウィンドウではこれと同じ語だけ訳す（足した出来事 `kinds\` の語は書いたまま出す）。
#: 表に語を足したら、ここにも足す（tools/tests/test_town_incidents.py が見る）。
TABLE_WORDS = (
    i18n.mark("兆し"), i18n.mark("悪化"), i18n.mark("深刻"), i18n.mark("予兆"), i18n.mark("過熱"),
    i18n.mark("崩壊"), i18n.mark("収束"), i18n.mark("盛況"),
    i18n.mark("悪化する"), i18n.mark("過熱する"), i18n.mark("弾ける"), i18n.mark("落ち着き始める"),
    i18n.mark("盛り上がる"), i18n.mark("終わる"), i18n.mark("収まる"), i18n.mark("移る"),
    i18n.mark("収束した"), i18n.mark("落ち着いた"), i18n.mark("自然に収まった"),
)


def view_words():
    """ウィンドウの文の、今の言語の形（`incidents.view_model` の `words`）。言語は呼ぶたびに読む。"""
    words = {key: t(text) for key, text in VIEW_WORDS.items()}
    words["goods_sep"] = t(GOODS_SEP, _ctx="品の並び")
    return words


def table_word(text):
    """表から来る語を画面に出す形にする（`incidents.view_model` の `term`）。同梱の表の語だけ訳す。"""
    return t(text) if isinstance(text, str) and text in TABLE_WORDS else text


def open_window(app, model, *, on_dismiss=None, write=None):
    """窓を開いて返す。"""

    def labeled(kit, head, text, color=panels.TEXT):
        line = panels.markup([(head, panels.DIM), (t(GAP) + text, color)])
        return kit.label(line, use_markup=True)

    def card(kit, data):
        names, tones = data["stages"], data["tones"]
        index = min(max(data["stage"], 1), len(names)) - 1
        color = TONE_COLORS.get(tones[index], panels.TEXT)
        box = kit.card()
        # 出来事の名前は全文（長い名前は右の段階の札の手前で折り返す）
        box.add_widget(kit.head(data["town"], sub=data["name"], badge=(data["stage_name"], color),
                                caption=t(STAGE_CAPTION), wrap_sub=True))
        box.add_widget(kit.gauge(names, index, color, lit=lambda i: i < index,
                                 colors=[TONE_COLORS.get(tone, panels.TEXT) for tone in tones]))
        box.add_widget(kit.label(data["days"], panels.META, panels.DIM))
        if data["summary"]:
            box.add_widget(kit.label(data["summary"]))
        if data["effects"]:
            pieces = [(t(EFFECTS_HEAD), panels.DIM), (t(GAP), None)] + list(data["effects"])
            box.add_widget(kit.label(panels.markup(pieces, EFFECT_COLORS), use_markup=True))
        if data["quest"] is not None:                  # 良い出来事は依頼を作らないので行も出さない
            text, tone = data["quest"]
            box.add_widget(labeled(kit, t(QUEST_HEAD), text, QUEST_COLORS.get(tone, panels.TEXT)))
        return box

    def ended(kit, row):
        words = kit.stack(spacing=2)
        words.add_widget(kit.label(t(ENDED_ROW, town=row["town"], name=row["name"])))
        words.add_widget(kit.label(row["how"], panels.META, END_COLORS.get(row["by"], panels.DIM)))
        return kit.dated(row["when"], words)

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        cards = kit.column()
        for data in model["cards"]:
            cards.add_widget(card(kit, data))
        if not model["cards"]:
            cards.add_widget(kit.label(t(EMPTY_ACTIVE), panels.BODY, panels.DIM))
        left = kit.scroller(cards)
        left.size_hint_x = 0.6
        right = kit.section(t(ENDED_TITLE), [ended(kit, row) for row in model["ended"]], t(EMPTY_ENDED))
        right.size_hint_x = 0.4
        body.add_widget(left)
        body.add_widget(right)
        return body

    return panels.open_window(app, t(TITLE), build,
                              subtitle=t(HERE_TEXT, here=model["here_name"] + model["here"])
                              if model.get("here_name") else "",
                              on_dismiss=on_dismiss,
                              log_exc=(lambda msg: write("WARN " + msg)) if write is not None else None)
