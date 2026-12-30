# -*- coding: utf-8 -*-
"""勢力と情勢の窓を描く（Kivy）。中身は `view.build` が組んだものをそのまま描く。

見た目と言葉は VERIFICATION.md §3.98「勢力と情勢のウィンドウ」。部品はローダの `panels`（TECH.md §3.3.17）で、
`338_` の各地の出来事の窓と同じ作り。左に勢力の札、右に「最近の噂」と「主人公への態度の推移」。
どれもスクロールできる。
画面の文は日本語の原文を `i18n.mark` で持ち、出す所で `t()` に通す（TECH.md §5.17）。
「最近の噂」はゲームにも同じ見出しがあるので、ゲームの訳の表で引く（`i18n.game`）。
"""
from instantale_modloader import i18n, panels

from . import rules, view

t = i18n.translator(__file__)

TITLE = i18n.mark("勢力と情勢")
#: 段階（-2〜+2）の色。見られ方と勢力どうしの関係で同じ並び。
STAGE_COLORS = {-2: (0.886, 0.329, 0.282, 1), -1: (0.91, 0.659, 0.282, 1), 0: (0.647, 0.647, 0.647, 1),
                1: (0.588, 0.804, 0.471, 1), 2: (0.376, 0.769, 0.588, 1)}
CAUTION = STAGE_COLORS[-1]
EMPTY_RUMORS = i18n.mark("まだ噂は聞こえてこない。")
EMPTY_HISTORY = i18n.mark("まだ態度は動いていない。")
STAGES = (-2, -1, 0, 1, 2)
STANDING_CAPTION = i18n.mark("主人公への態度")
TITLE_LINE = i18n.mark("勢力内での呼び名　「{title}」")
TOWNS_LINE = i18n.mark("影響下の街　{towns}")
#: 影響下の街の区切り。街の名前に「・」が入ると区切りと見分けられないので「、」（VERIFICATION.md §3.98）。
TOWN_SEP = i18n.mark("、")
RELATIONS_HEAD = i18n.mark("他勢力との関係")
RELATION_OTHER = i18n.mark("　{other}と")
RELATION_STAGE = i18n.mark("{relation}関係")
REASON_LINE = i18n.mark("理由　{reason}")
RUMORS_TITLE = "最近の噂"           # ゲームの訳の表で引く（i18n.game）
HISTORY_TITLE = i18n.mark("主人公への態度の推移")
HERE_LINE = i18n.mark("現在地　{place}")


def open_window(app, model, *, on_dismiss=None, write=None):
    """窓を開いて返す。"""

    def card(kit, data):
        stage = data["stage"]
        color = STAGE_COLORS[stage]
        box = kit.card()
        box.add_widget(kit.head(data["name"], sub=data["kind"], sub_scale=panels.META,
                                badge=(t(rules.STANDING_NAMES[stage]), color), caption=t(STANDING_CAPTION)))
        current = STAGES.index(stage)
        center = STAGES.index(0)
        box.add_widget(kit.gauge([t(rules.STANDING_NAMES[s]) for s in STAGES], current, color,
                                 lit=lambda i: min(current, center) <= i <= max(current, center)))
        if data["title"]:
            box.add_widget(kit.label(t(TITLE_LINE, title=data["title"]), panels.META, color))
        if data["note"]:
            box.add_widget(kit.label(data["note"]))
        if data["towns"]:
            box.add_widget(kit.label(t(TOWNS_LINE, towns=t(TOWN_SEP).join(data["towns"])), panels.META, panels.DIM))
        if data["relations"]:
            pieces = [(t(RELATIONS_HEAD), panels.DIM)]
            for other, rel in data["relations"]:
                pieces += [(t(RELATION_OTHER, other=other), None),
                           (t(RELATION_STAGE, relation=view.stage_name(rules.RELATION_NAMES, rel)),
                            STAGE_COLORS[rel])]
            box.add_widget(kit.label(panels.markup(pieces), use_markup=True))
        if data["ask"]:
            box.add_widget(kit.barred(kit.label(data["ask"], panels.META, color), color, width=4))
        for text in data["cautions"]:
            box.add_widget(kit.barred(kit.label(text, panels.META, CAUTION), CAUTION, width=4))
        return box

    def rumor(kit, item):
        box = kit.stack(spacing=4)
        box.add_widget(kit.label(item["when"], panels.META, panels.DIM))
        box.add_widget(kit.barred(kit.label(item["text"]), panels.QUOTE))
        box.add_widget(kit.label(panels.markup(item["follow"], STAGE_COLORS), panels.META, use_markup=True))
        return box

    def history(kit, item):
        words = kit.stack(spacing=2)
        words.add_widget(kit.label(panels.markup(item["pieces"], STAGE_COLORS), panels.META, use_markup=True))
        if item["reason"]:
            words.add_widget(kit.label(t(REASON_LINE, reason=item["reason"]), panels.TICK, panels.DIM))
        return kit.dated(item["when"], words)

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        if model.get("status") != rules.READY:
            box = BoxLayout(orientation="vertical")
            box.add_widget(kit.label(model.get("message") or ""))
            box.add_widget(Widget())
            return box
        body = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        cards = kit.column()
        for data in model["cards"]:
            cards.add_widget(card(kit, data))
        left = kit.scroller(cards)
        left.size_hint_x = 0.6
        right = BoxLayout(orientation="vertical", spacing=kit.px(14), size_hint_x=0.4)
        right.add_widget(kit.section(i18n.game(RUMORS_TITLE), [rumor(kit, item) for item in model["rumors"]],
                                     t(EMPTY_RUMORS)))
        right.add_widget(kit.section(t(HISTORY_TITLE), [history(kit, item) for item in model["history"]],
                                     t(EMPTY_HISTORY)))
        body.add_widget(left)
        body.add_widget(right)
        return body

    return panels.open_window(app, t(TITLE), build,
                              subtitle=t(HERE_LINE, place=model["here"]) if model.get("here") else "",
                              on_dismiss=on_dismiss,
                              log_exc=(lambda msg: write("WARN " + msg)) if write is not None else None)
