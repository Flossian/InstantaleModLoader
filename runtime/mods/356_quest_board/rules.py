# -*- coding: utf-8 -*-
"""依頼掲示板の決まりのうち、ゲームにも画面にも触らない部分（ゲーム抜きで検査できる）。"""
import os

#: 手ごわさの段。依頼の難易度から主人公のレベルを引いた差で決める。
EASY, EVEN, HARD, DEADLY = "easy", "even", "hard", "deadly"
EVEN_GAP = 10                   # 差がこの幅に収まれば互角
DEADLY_GAP = 20                 # これを超えたら危険
#: 行き先の入口の名前は「<行き先> - 入口」。「入口」はゲームの訳の表に通した語で、作った時の言語で残る。
ENTRANCE = "{} - {}"
ENTRANCES = ("入口", "Entrance", "Вход")
BULLETS = "-・*•●‐–"


def danger(difficulty, level):
    """手ごわさの段。どちらかが読めなければ None。"""
    if difficulty is None or level is None:
        return None
    gap = difficulty - level
    if gap < -EVEN_GAP:
        return EASY
    if gap <= EVEN_GAP:
        return EVEN
    return HARD if gap <= DEADLY_GAP else DEADLY


def game_cost(now, most):
    """素のゲームで、片付けたときに主人公から減るスタミナ（`round(今 − 上限/2)` との差）。"""
    return max(0, now - max(0, int(round(now - most / 2.0))))


def statements(text):
    """依頼人の言葉を箇条書きの行に分ける。行頭の印は外す。"""
    if not isinstance(text, str):
        return []
    rows = []
    for line in text.replace("\\n", "\n").splitlines():
        line = line.strip().lstrip(BULLETS).strip()
        if line:
            rows.append(line)
    return rows


def quoted(text, form):
    """依頼人の言葉を、`form`（`「{text}」` の形）の括弧で囲む。全体がもう囲まれていればそのまま。"""
    for head, tail in (tuple(form.split("{text}")), ("「", "」"), ("“", "”")):
        # 途中で閉じる物（「甲」と「乙」）は、全体が囲まれているのではない
        if head and tail and text.startswith(head) and text.find(tail, len(head)) == len(text) - len(tail):
            return text
    if form[:1] == "「":
        text = text.replace("「", "『").replace("」", "』").rstrip("。")
    return form.format(text=text)


def entrances(area):
    """行き先の絵を探すフォルダ名（入口の名前を、言語ごとに）。

    奥の場所の絵は使わない。名前がほかの依頼の場所と重なり、違う場所の絵が出る。
    """
    name = area.get("name") if isinstance(area, dict) else None
    return [ENTRANCE.format(name, word) for word in ENTRANCES] if isinstance(name, str) and name else []


def inside(base, *parts):
    """`base` の下のパス。名前に区切りや `..` が混じって外へ出るなら None。"""
    if any(not isinstance(part, str) or not part or part in (".", "..") or "/" in part or "\\" in part
           for part in parts):
        return None
    return os.path.join(base, *parts)
