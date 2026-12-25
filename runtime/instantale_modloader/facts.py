# -*- coding: utf-8 -*-
"""LLM が書いた短い事実の、言い換えの重複を見分ける。TECH.md §3.2.3。

会話から事実を抜き出して溜める MOD（311/403）は、同じ文字列だけを重複として落としていた。
LLM は同じ事実を毎回少し違う言い回しで書くので、件数の上限が言い換えで埋まり、古い事実が押し出された。

    if not facts.restates(text, [entry["text"] for entry in log]):
        log.append(...)

落とすのは、溜めてある1件とほとんど同じ字で書かれ、新しい内容（漢字・固有名・数）を1つも足していない文だけ。
「鉄の剣を買った」と「銀の剣を買った」、「AがBを助けた」と「BがAを助けた」、「行く」と「行かない」、「買った」と「買うつもりだ」は別の事実のまま残す。
LLM は呼ばない。
"""
import collections
import re

#: 同じ事実とみなす字の重なり（Dice 係数）。実際の控え 96,882 件で、下の条件と合わせて落ちる組は言い回しの違いだけだった
SAME_RATIO = 0.7

_NOISE = re.compile(r"[\s、。，．・,.;:「」『』（）()!！?？_]+")
_NAMES = re.compile(r"[ァ-ヴー]{2,}|[A-Z][\w'-]*|\d+|[〇一二三四五六七八九十百千万]+")
_KANJI = re.compile(r"[㐀-鿿々]")
_WORDS = re.compile(r"[a-z][a-z'-]*")
_JAPANESE = re.compile(r"[ぁ-ヴ㐀-鿿]")
_NEGATION = re.compile(r"ない|なか|なく|ませ|ずに|ず、|ぬ|\bnot\b|\bcannot\b|n't\b|\bnever\b|\bno\b")
#: まだしていないこと（つもり・望み・予定）を表す言い方。
_INTENT = re.compile(r"つもり|予定|意向|(?<![冷重眠煙])たい|たがっ|[おこごそぞとのぼもよろ]う(?=と(?:思|おも|考|決|し|す|試)|[。」]|$)"
                     r"|\b(?:want|intend|plan|hope|wish)(?:s|ed|ned|ning|ing)?\b|\bwill\b|\bgoing to\b|\bwould like\b", re.I)


def _units(text):
    """重なりを数える単位。日本語・中国語は2字の並び、ほかは単語。"""
    if _JAPANESE.search(text):
        plain = _NOISE.sub("", text)
        return collections.Counter(plain[i:i + 2] for i in range(len(plain) - 1))
    return collections.Counter(_WORDS.findall(text.lower()))


def _content(text):
    """内容を担う字（漢字）か単語（4字以上）の集合。"""
    if _JAPANESE.search(text):
        return set(_KANJI.findall(text))
    return {word for word in _WORDS.findall(text.lower()) if len(word) > 3}


def _in_order(names, held):
    """`names` が `held` の中に同じ順で現れるか（誰が誰にの取り違えを防ぐ）。"""
    rest = iter(held)
    return all(name in rest for name in names)


def same(text, held) -> bool:
    """`text` が `held` の言い換えで、新しい内容を足していないか。"""
    text, held = (str(one or "").strip().replace("\u2019", "'") for one in (text, held))
    if not text or not held:
        return False
    if text == held:
        return True
    a, b = _units(text), _units(held)
    total = sum(a.values()) + sum(b.values())
    if not total or 2.0 * sum((a & b).values()) / total < SAME_RATIO:
        return False
    return (_content(text) <= _content(held)
            and _in_order(_NAMES.findall(text), _NAMES.findall(held))
            and len(_NEGATION.findall(text)) == len(_NEGATION.findall(held))
            and bool(_INTENT.search(text)) == bool(_INTENT.search(held)))


def restates(text, known) -> bool:
    """`text` が、溜めてある文 `known`（文字列の並び）のどれかの言い換えか。"""
    return any(same(text, held) for held in known if isinstance(held, str))
