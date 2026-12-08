# -*- coding: utf-8 -*-
"""品の属性の鍵を言語によらず読み書きする口（`items.attr_names` / `attr_key` / `attr_get` / `attr_set` / `attr_spelling` / `attr_is`。TECH.md §3.3.40）。

    python tools/tests/test_item_attr_keys.py

確認するもの:

  綴りの組   … 原文・ゲームの訳・表の綴りの順。同じ綴りは1つ。ゲームの外でも落ちない
  日本語     … 原文の鍵の品では、今までの `name in attributes` と同じ答え（画面が英語でも）
  英語       … ゲームの訳（`Buy Price`）・表の綴り（`recovery`）・大文字小文字の違い（`Buy price`）を同じ鍵と読む
  読む       … 鍵が無い・辞書でない・ハッシュできない名前は既定値（None）
  書く       … 在る綴りへ書き、綴りは直さない。無ければ品のほかの鍵の書き方に合わせる
  繁体字     … 訳が原文と同じ鍵（回復）は書き方の決め手にしない
  装備       … `equipment.GAME_KEYS` の名前で英語の品の能力値も引ける
"""

import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
sys.path.insert(0, os.path.join(ROOT, "runtime"))

from instantale_modloader import equipment, i18n, items, prices  # noqa: E402

FAILURES = []

#: ゲームの訳の表の、品の属性の鍵の分（英語・繁体字。GAME.md §2.29 の `translate_dict` と同じ綴り）。
GAME_EN = {"攻撃力": "Attack", "防御力": "Defense", "買価": "Buy Price", "売価": "Sell Price",
           "回復": "Heal", "疲労負荷": "Fatigue", "スキル": "Skill"}
GAME_ZH = {"攻撃力": "攻擊力", "防御力": "防禦力", "買価": "買入價", "売価": "賣出價",
           "回復": "回復", "疲労負荷": "疲勞負荷", "スキル": "技能"}


def check(label, ok, detail=""):
    if ok:
        print("  ok   " + label)
    else:
        FAILURES.append(label)
        print("  FAIL " + label + ((" :: " + repr(detail)) if detail else ""))


def use_game(lang=None, table=None):
    """偽のゲームの言語を差し込む。`lang` が None なら `scripts.languages` を外す（ゲームの外）。"""
    if lang is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = types.SimpleNamespace(
            language=lang, tr=lambda text: (table or {}).get(text, text))


def names_main():
    print("[綴りの組]")
    use_game(None)
    check("ゲームの外は原文と表の綴り", items.attr_names("攻撃力") == ("攻撃力", "Attack"),
          items.attr_names("攻撃力"))
    check("表に無い鍵は原文だけ", items.attr_names("item_detail") == ("item_detail",))
    check("文字列でなければそのまま1つ", items.attr_names(5) == (5,))
    use_game("en", GAME_EN)
    check("ゲームの訳が2番目", items.attr_names("買価") == ("買価", "Buy Price", "buy price", "Buy price"),
          items.attr_names("買価"))
    check("訳と表の同じ綴りは1つ", items.attr_names("回復") == ("回復", "Heal", "recovery", "Recovery"),
          items.attr_names("回復"))
    use_game("zh-Hant", GAME_ZH)
    check("繁体字の訳", items.attr_names("買価")[:2] == ("買価", "買入價"), items.attr_names("買価"))
    check("訳が原文と同じなら原文の1つ", items.attr_names("回復")[:2] == ("回復", "Heal"),
          items.attr_names("回復"))
    use_game("en", {"攻撃力": None})
    check("文字列でない訳は使わない", items.attr_names("攻撃力") == ("攻撃力", "Attack"),
          items.attr_names("攻撃力"))


def japanese_main():
    print("[日本語の鍵の品は今までと同じ答え]")
    samples = [
        {"攻撃力": 12, "買価": 100, "item_detail": "small_weapon"},
        {"防御力": 0, "売価": 40},
        {"回復": "25%", "疲労負荷": 3, "スキル": "火球"},
        {"item_detail": "plant"},
        {},
    ]
    for lang, table in ((None, None), ("ja", {}), ("en", GAME_EN)):
        use_game(lang, table)
        same = []
        for attributes in samples:
            for name in tuple(items.ATTR_SPELLINGS) + ("item_detail", "無い鍵"):
                old_key = name if name in attributes else None
                if (items.attr_key(attributes, name) != old_key
                        or items.attr_get(attributes, name, "既定") != attributes.get(name, "既定")):
                    same.append((attributes, name))
        check("今までの name in attributes と同じ（言語={}）".format(lang), not same, same)
    mixed = {"買価": 100, "Buy Price": 999}
    check("原文と訳の両方が在れば原文", items.attr_key(mixed, "買価") == "買価"
          and items.attr_get(mixed, "買価") == 100)
    use_game(None)
    check("日本語の品に無い鍵は None", items.attr_key({"攻撃力": 1}, "防御力") is None)
    check("日本語の品に無い鍵は既定値", items.attr_get({"攻撃力": 1}, "防御力", 0) == 0)
    plain = {"攻撃力": 1, "買価": 100}
    check("日本語の品に足す鍵は原文", items.attr_set(plain, "防御力", 5) == "防御力"
          and plain == {"攻撃力": 1, "買価": 100, "防御力": 5}, plain)
    use_game("ja", {})
    bare = {}
    check("鍵の無い品で日本語の画面なら原文", items.attr_set(bare, "攻撃力", 3) == "攻撃力"
          and bare == {"攻撃力": 3}, bare)


def english_main():
    print("[英語の鍵の品]")
    use_game("en", GAME_EN)
    english = {"Attack": 12, "Buy Price": 100, "Heal": 30, "Fatigue": 9, "item_detail": "small_weapon"}
    check("ゲームの訳で引く", items.attr_key(english, "買価") == "Buy Price")
    check("値も引ける", items.attr_get(english, "攻撃力") == 12 and items.attr_get(english, "回復") == 30)
    check("無い鍵は None", items.attr_key(english, "売価") is None and items.attr_get(english, "売価", -1) == -1)
    ready = {"recovery": 20, "fatigue burden": 2}
    check("同梱の既製品の綴り", items.attr_key(ready, "回復") == "recovery"
          and items.attr_key(ready, "疲労負荷") == "fatigue burden")
    odd = {"Buy price": 100, " SELL PRICE ": 40}
    check("大文字小文字の違いも同じ鍵", items.attr_key(odd, "買価") == "Buy price", odd)
    check("前後の空白の違いも同じ鍵", items.attr_key(odd, "売価") == " SELL PRICE ", odd)
    both = {"buy price": 1, "Buy Price": 2}
    check("完全一致が大文字小文字の違いより先", items.attr_key(both, "買価") == "Buy Price")

    print("[英語の品へ書く]")
    sword = {"Attack": 12, "Sell Price": 40}
    check("在る綴りへ書く", items.attr_set(sword, "攻撃力", 15) == "Attack" and sword["Attack"] == 15
          and "攻撃力" not in sword, sword)
    check("足す鍵はゲームの訳", items.attr_set(sword, "防御力", 4) == "Defense" and sword.get("Defense") == 4,
          sword)
    lower = {"Buy price": 100}
    check("在る綴りは直さない", items.attr_set(lower, "買価", 120) == "Buy price"
          and lower == {"Buy price": 120}, lower)
    bare = {}
    check("鍵の無い品で英語の画面ならゲームの訳", items.attr_set(bare, "回復", 10) == "Heal"
          and bare == {"Heal": 10}, bare)

    print("[ゲームの外・画面の言語と食い違う品]")
    use_game(None)
    check("ゲームの外でも英語の鍵を読む", items.attr_key(english, "買価") == "Buy Price")
    gear = {"Attack": 12}
    check("英語の品に足す鍵は表の先頭の綴り", items.attr_set(gear, "防御力", 3) == "Defense"
          and gear == {"Attack": 12, "Defense": 3}, gear)
    use_game("ja", {})
    herb = {"recovery": 20}
    check("日本語の画面でも英語の品には英語で足す", items.attr_set(herb, "HP増減", "10%") == "HP change"
          and herb.get("HP change") == "10%", herb)
    use_game("en", GAME_EN)
    old = {"攻撃力": 12}
    check("英語の画面でも日本語の品には原文で足す", items.attr_set(old, "防御力", 3) == "防御力"
          and old == {"攻撃力": 12, "防御力": 3}, old)

    print("[繁体字]")
    use_game("zh-Hant", GAME_ZH)
    potion = {"回復": 30}
    check("訳が原文と同じ鍵は決め手にしない（ゲームの訳で足す）",
          items.attr_set(potion, "疲労負荷", 2) == "疲勞負荷" and potion == {"回復": 30, "疲勞負荷": 2}, potion)
    blade = {"攻擊力": 5}
    check("繁体字の品は繁体字で読む", items.attr_get(blade, "攻撃力") == 5)
    check("繁体字の品に足す鍵も繁体字", items.attr_set(blade, "買価", 50) == "買入價", blade)


def spelling_main():
    print("[書かずに綴りを引く（attr_spelling）・1つの鍵を見る（attr_is）]")
    use_game("en", GAME_EN)
    medicine = {"item_detail": "medicine", "Buy Price": 50}
    check("鍵の無い英語の品は attr_set と同じ綴り（辞書は書かない）",
          items.attr_spelling(medicine, "回復") == "Heal" and medicine == {"item_detail": "medicine", "Buy Price": 50},
          medicine)
    check("在る綴りはその綴り", items.attr_spelling({"Buy price": 1}, "買価") == "Buy price")
    check("表の綴りの品は表の先頭", items.attr_spelling({"recovery": 20}, "HP増減") == "HP change")
    check("日本語の品は原文", items.attr_spelling({"攻撃力": 12}, "防御力") == "防御力")
    for attributes, name in (({"Attack": 1}, "防御力"), ({}, "回復"), ({"攻撃力": 1}, "買価"), ({"recovery": 2}, "疲労負荷")):
        copy = dict(attributes)
        check("attr_set の答えと同じ: {} {}".format(attributes, name),
              items.attr_spelling(attributes, name) == items.attr_set(copy, name, None), (attributes, name))
    check("辞書でなければ None", items.attr_spelling(None, "回復") is None and items.attr_spelling([], "回復") is None)
    check("原文の鍵の綴りか", items.attr_is("Heal", "回復") and items.attr_is("回復", "回復")
          and items.attr_is(" buy PRICE ", "買価") and items.attr_is("recovery", "回復"))
    check("ほかの鍵の綴りは偽", not items.attr_is("Attack", "回復") and not items.attr_is("item_detail", "買価"))
    check("attr_key の書き方と同じ答え", all(
        items.attr_is(key, name) == (items.attr_key({key: None}, name) is not None)
        for key in ("Heal", "Fatigue", "Buy Price", "x", 1, None) for name in ("回復", "疲労負荷", "買価")))
    check("ハッシュできない値は偽", items.attr_is(["Heal"], "回復") is False and items.attr_is("Heal", ["回復"]) is False)


def broken_main():
    print("[壊れた入力]")
    use_game("en", GAME_EN)
    check("辞書でなければ None", items.attr_key(None, "買価") is None and items.attr_key([("Buy Price", 1)], "買価") is None)
    check("辞書でなければ既定値", items.attr_get("text", "買価", 7) == 7)
    check("辞書でなければ書かずに None", items.attr_set(None, "買価", 1) is None)
    check("ハッシュできない名前は None", items.attr_key({"a": 1}, ["a"]) is None)
    check("文字列でない鍵が混ざっても落ちない", items.attr_key({1: "x", None: 2, "Buy Price": 3}, "買価") == "Buy Price")


def equipment_main():
    print("[装備の能力値（equipment.loan_value）]")
    holder = types.SimpleNamespace(name="主人公", equipments={})
    app = types.SimpleNamespace(player=None)
    if hasattr(sys, equipment._LOANS_ATTR):
        delattr(sys, equipment._LOANS_ATTR)
    blade = types.SimpleNamespace(name="blade", item_type="weapon", id="w",
                                  attributes={"Attack": 300, "item_detail": "small_weapon"})
    vest = types.SimpleNamespace(name="vest", item_type="wearable", id="a",
                                 attributes={"defense": "70", "item_detail": "body_armor"})
    equipment.lend(app, holder, {"weapon": blade, "wearable": vest}, owner="test", write=lambda line: None)
    use_game("en", GAME_EN)
    check("英語の画面で英語の品の攻撃力", equipment.loan_value(app, holder, "weapon") == 300.0)
    check("大文字小文字の違う防御力も読む", equipment.loan_value(app, holder, "wearable") == 70.0)
    use_game(None)
    check("ゲームの外でも英語の品を読む", equipment.loan_value(app, holder, "weapon") == 300.0)
    equipment.end_loan(app, holder, write=lambda line: None)
    old = types.SimpleNamespace(name="剣", item_type="weapon", id="j", attributes={"攻撃力": 80})
    equipment.lend(app, holder, {"weapon": old}, owner="test", write=lambda line: None)
    check("日本語の品は今までどおり", equipment.loan_value(app, holder, "weapon") == 80.0)
    check("貸していない種類は None", equipment.loan_value(app, holder, "wearable") is None)
    equipment.end_loan(app, holder, write=lambda line: None)
    check("公開の定数は原文のまま", equipment.GAME_KEYS == (("weapon", "攻撃力"), ("wearable", "防御力"))
          and prices.ITEM_PRICE_KEYS == ("買価", "売価"))


def main():
    saved = sys.modules.get("scripts.languages")
    try:
        names_main()
        japanese_main()
        english_main()
        spelling_main()
        broken_main()
        equipment_main()
    finally:
        if saved is None:
            sys.modules.pop("scripts.languages", None)
        else:
            sys.modules["scripts.languages"] = saved
        i18n.reset()
    print("all ok" if not FAILURES else "FAILED: {}".format(len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
