# -*- coding: utf-8 -*-
"""同梱 MOD の説明（`docs/MODS.md`）を各 MOD の `DOC.md` から綴じる。

    python tools/build_mods.py           docs/MODS.md を書き出す
    python tools/build_mods.py --check   ずれていたら 1 で終わる（書かない）

1本ずつの説明はその MOD のフォルダの `DOC.md` に置く。コードの隣に在れば、
MOD を1本足すのに 2000 行の正しい位置を探さずに済み、番号を振り直すときも
文書がついてくる。`docs/MODS.md` はそれを綴じ直したもので、配布物も README も
ソースのコメントも今までどおりここを指す（手で書き換えても次の生成で消える）。

並びは下の `BANDS`。`1xx` はフォルダ名順ではなく読む順に手で並べてあるので、
規則では出せない。`load_order.json` と突き合わせるので、MOD を足して
ここへ書き忘れれば `--check` が止める。

計測（2xx）だけは節ではなく表の1行になる。見出しに説明を続けず、
本文の1行がそのままセルになる。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

import mods_meta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODS_DIR = os.path.join(ROOT, "runtime", "mods")
DOCS_DIR = os.path.join(ROOT, "docs")
OUT_NAME = "MODS.md"
DOC_NAME = "DOC.md"

#: `DOC.md` の1行目。`tools/list_mods.py` の `HEADING` と同じ形（見出しの深さだけ違う）。
#: 説明が続かないのは計測（2xx）だけ。
HEADING = re.compile(r"^#\s+`([^`]+)`(?:\s*[:：]\s*(.+?))?\s*$")

PREAMBLE = r"""# MODS: 同梱している MOD

何がどこまで直るか・何が増えるかの一覧。
1行ずつ見渡したいときは [MODLIST.md](MODLIST.md)。
ローダと GUI の使い方は [README.md](README.md)。

**この文書は `tools/build_mods.py` が各 MOD の `DOC.md` を綴じたもの。**
手で書き換えても次の生成で消える。
直す先はその MOD のフォルダの `DOC.md`。

フォルダ名の先頭の番号が種類と適用順を表す。

| 番号帯 | 種類 | 中身 |
| --- | --- | --- |
| `000`-`0xx` | 調査・記録 | ゲームは変えない。構造の書き出しとクラッシュ記録 |
| `100`-`1xx` | 修正 | ゲームのバグ・不便の修正 |
| `200`-`2xx` | 計測 | ゲームは変えない。原因を測るための道具。デバッグモードのときだけ動く |
| `300`-`3xx` | 追加 | ゲームに無かった遊びの追加 |
| `400`-`4xx` | 提供 | 提供を受けて取り込んだ MOD。この帯だけは中身ではなく出どころを表す |

提供を受けた MOD は `4xx` だけではない。
この帯が出来る前に取り込んだものは種別どおりの帯に入っている
（番号を振り直すと、遊んでいる人の `state\` と設定が行方不明になるため動かしていない）。
どの節にも、提供があればその名乗りを節の頭に置いてある。
一覧は [MODLIST.md の「提供を受けた MOD」](MODLIST.md#提供を受けた-mod)、
権利の所在は [NOTICE](../NOTICE)。

**提供と提案は分けてある。** MOD そのものを提供されたものが上の「提供」で、
こちらの MOD へ機能の提案（PR）を取り込んだものは
[MODLIST.md の「提案を取り込んだ MOD」](MODLIST.md#提案を取り込んだ-mod)。
節の頭の名乗りも別の文になる。

各項の「設定」は GUI の `設定` 列から変えられるもの。
変え方は [README.md の「MOD の選択と設定」](README.md#22-mod-の選択と設定)。

各項の「LLM の使用量」は、MOD か設定を有効にすると増える分。
回数とトークン数は Claude での目安で、モデルとワールドによって変わる。"""

#: 提供の帯の見出し。`render` が導入を差し込む目印にする。
CONTRIB_HEAD = "## 提供（4xx）"

#: 提供の帯の導入。番号帯の意味が他と違う（中身ではなく出どころ）ので、
#: 節の頭で一度だけ言う。
#: **末尾の名乗りは `mod.json` の `author` から組む**（`contrib_credit`）。
#: 以前ここは「この節の3本は MoririnJP 様の提供」という固定の文字列で、
#: 4本目（`404_party_talk`）が入った時点で嘘になっていた。
CONTRIB_INTRO = r"""外部の MOD 作者から提供を受けて取り込んだ MOD。
`4xx` の番号は出どころを表すもので、中身の種別は他の帯と同じく
`mod.json` の `"kind"` が名乗る（提供された計測 MOD は 2xx に入る。`223_` がそれ）。
取り込みの際にこちらの環境へ合わせて調整しており、経緯は各 MOD の説明にある。"""

#: 計測の帯だけは節を持たないので、導入をここに置く。
PROBE_INTRO = r"""いずれもゲームは変更しない。
原因を測って `out\` にログを残すだけの道具。

遊ぶだけなら要らないので、既定では動かない。
`mod.json` に `"debug": true` と書いてあり、
デバッグモード（`実行` メニュー）を入れているあいだだけ一覧に出て読み込まれる。
切っているあいだは同梱されているだけで、何も起きない。"""

#: 綴じる順。帯ごとに、その帯に入る MOD をフォルダ名で並べる。
#: 計測（2xx）は節を持たないので `None`（表を組む）。
BANDS = (
    ("core", "## 調査・記録（0xx）", (
        "000_recon",
        "001_crash_recorder",
    )),
    ("fix", "## 修正（1xx）", (
        "100_fix_kivy_shutdown",
        "101_fix_npc_employ_price",
        "102_fix_prompt_dedup",
        "103_fix_eventlog_trim",
        "104_balance_area_bgm",
        "105_fix_schema_compact",
        "139_fix_quest_generation_runaway",
        "153_fix_prompt_errors",
        "106_fix_battle_bgm_restore",
        "107_fix_battle_flag_stuck",
        "147_fix_party_flee",
        "152_fix_small_bugs",
        "148_fix_enemy_panel_crash",
        "149_fix_injury_after_load",
        "150_fix_companion_relationship",
        "151_fix_language_gaps",
        "108_fix_shop_inventory_overflow",
        "109_fix_item_detail_autosize",
        "110_fix_character_name_path",
        "120_fix_npc_name_collision",
        "123_fix_new_character_level",
        "125_balance_charisma_impression",
        "128_item_image_variety",
        "129_balance_item_price",
        "134_balance_item_effects",
        "142_balance_quest_stamina",
        "135_fix_inn_button_order",
        "137_fix_npc_skill_uses",
        "138_fix_character_image_refresh",
        "140_fix_busy_dots_speed",
        "130_currency_unit",
        "131_sharp_portrait",
        "132_npc_variety",
        "144_fix_hardcoded_worldview",
        "143_fix_random_character",
        "145_fix_world_overview",
        "146_fix_save_only_entities",
        "111_llm_prompt_replace",
        "117_message_text_integrity",
        "127_llm_response_speed",
        "136_cloud_model_override",
        "112_ui_text_spacing",
        "113_ui_text_expand",
        "114_ui_input_focus",
        "115_ui_item_list_fit",
        "124_ui_craft_window_fit",
        "116_ui_party_expand",
        "121_ui_character_sheet",
        "118_batch_message_render",
        "122_ui_conversation_log",
        "141_ui_free_input_echo",
        "133_ui_area_difficulty",
        "119_fix_crime_attribution",
    )),
    ("probe", "## 計測（2xx）", None),
    ("feature", "## 追加（3xx）", (
        "300_event_facility_arrival",
        "301_quest_from_conversation",
        "302_leave_party_in_conversation",
        "303_quest_end_party_to_guild",
        "304_quest_end_keep_party",
        "348_party_departure",
        "306_party_train_exp",
        "307_area_move_dungeon",
        "308_battle_damage_display",
        "309_office_pardon",
        "311_npc_profile_memory",
        "312_shop_restock",
        "313_event_ability_check",
        "314_area_move_custom",
        "315_vacation_custom",
        "316_bounty_hunter",
        "317_reputation",
        "318_area_difficulty_growth",
        "319_battle_tactics",
        "320_guild_adventurer_recruit",
        "321_area_chronicle",
        "322_battle_bgm",
        "323_npc_carryover",
        "324_place_bgm",
        "325_road_opening",
        "326_npc_travel",
        "327_inn_quality",
        "328_quest_from_world",
        "329_area_move_with_party",
        "330_real_estate",
        "331_facility_investment",
        "332_training_custom",
        "333_equipment_slots",
        "334_colosseum_custom",
        "335_player_portrait_regenerate",
        "336_crime_overhaul",
        "337_conversation_affinity",
        "338_town_incidents",
        "339_town_factions",
        "340_shop_lineup",
        "341_shopkeeper_attitude",
        "342_attack_animations",
        "343_stable_diffusion",
        "344_quest_return_days",
        "345_date_display",
        "346_player_trait_effects",
        "347_conversation_expressions",
        "349_labor_overhaul",
        "350_body_augmentation",
        "351_blacksmith_overhaul",
        "352_craft_overhaul",
        "353_unarmed_combat",
        "354_rival_adventurer",
        "355_trade_overhaul",
        "356_quest_board",
        "357_world_map",
        "358_personal_requests",
        "359_side_stories",
    )),
    #: 提供（4xx）は出どころの帯なので kind を固定しない（TECH.md §3.2.2）。
    (None, CONTRIB_HEAD, (
        "401_battle_character_context",
        "402_party_inventory_transfer",
        "403_npc_social_memory",
        "404_party_talk",
        "405_regional_economy",
        "406_user_role_fix",
        "407_npc_starting_equipment",
        "408_visual_changes_based_on_equipment",
        "409_fix_crafted_item_type",
        "410_weapon_skill_chance",
        "411_equipment_bonuses",
        "412_miniboss_before_boss",
        "413_quest_outfit_portraits",
        "414_quest_dungeon_route",
        "415_party_status_outfits",
    )),
)


def cell(s: str) -> str:
    """表の中で `|` が列の区切りに化けないようにする。"""
    return s.replace("|", r"\|")


# --------------------------------------------------------------------------
# 英語版（`docs/en/MODS.md`）
# --------------------------------------------------------------------------
# 各 MOD の `DOC.en.md` を同じ並びで綴じる。`DOC.en.md` が無い MOD は
# `mod.json` の英語の名前と説明で節を埋める（`tools/check_docs_en.py` がリリースの前に無いものを挙げる）。
# 末尾の印（`<!-- ja-source: … -->`）は綴じるときに落とす。
OUT_NAME_EN = "en/MODS.md"
DOC_NAME_EN = "DOC.en.md"
STAMP_PREFIX = "<!-- ja-source:"

PREAMBLE_EN = r"""# MODS: The Bundled MODs

What each MOD fixes or adds, and how far.
For a one-line overview of each, see [MODLIST.md](MODLIST.md).
For how to use the loader and its window, see [README.md](README.md).

**This document is assembled by `tools/build_mods.py` from each MOD's `DOC.en.md`.**
Edits made here by hand are lost the next time it is generated.
Edit the `DOC.en.md` in that MOD's folder instead.
The English versions follow the Japanese `DOC.md` and are updated at each release.
The Japanese original is [MODS.md](../MODS.md).

The number at the start of a folder name shows its kind and the order it is applied in.

| Number band | Kind | Contents |
| --- | --- | --- |
| `000`-`0xx` | Recon and logging | Does not change the game. Dumps the game's structure and records crashes |
| `100`-`1xx` | Fixes | Fixes bugs and inconveniences in the game |
| `200`-`2xx` | Probes | Does not change the game. Tools for measuring causes. Run only in debug mode |
| `300`-`3xx` | Features | Adds gameplay the game did not have |
| `400`-`4xx` | Contributed | MODs received from other authors and taken in. Only this band shows where a MOD came from rather than what it does |

Contributed MODs are not only in `4xx`.
Those taken in before this band existed sit in the band for their kind
(renumbering them would lose players' `state\` data and settings, so they have not been moved).
Every section names its contributors at its start, if it has any.
The list is in [MODLIST.md, "MODs received from other authors"](MODLIST.md#mods-received-from-other-authors),
and who holds the rights is in [NOTICE](../../NOTICE).

**Contributions and proposals are kept apart.** MODs received as a whole are the "Contributed" above;
MODs of ours that took in a feature proposal (PR) from outside are in
[MODLIST.md, "MODs with accepted proposals"](MODLIST.md#mods-with-accepted-proposals).
The credit at the start of a section is worded differently for each.

"Settings" in each entry are the ones you can change from the `Settings` column of the MOD list window.
How to change them is in [README.md, "Choosing and configuring MODs"](README.md#22-choosing-and-configuring-mods).

"LLM usage" in each entry is what enabling the MOD or the setting adds.
The number of requests and tokens are rough estimates for Claude, and vary with the model and the world."""

#: 帯の見出しの英語。並びと中身は `BANDS` のまま、見出しの字だけ替える。
BAND_HEADS_EN = {
    "## 調査・記録（0xx）": "## Recon and logging (0xx)",
    "## 修正（1xx）": "## Fixes (1xx)",
    "## 計測（2xx）": "## Probes (2xx)",
    "## 追加（3xx）": "## Features (3xx)",
    CONTRIB_HEAD: "## Contributed (4xx)",
}

CONTRIB_INTRO_EN = r"""MODs received from outside MOD authors and taken in.
The `4xx` number shows where a MOD came from; what kind of MOD it is,
as in the other bands, is given by `"kind"` in `mod.json` (a contributed probe goes into 2xx; `223_` is one).
Each was adjusted to fit this environment when it was taken in; the details are in each MOD's description."""

PROBE_INTRO_EN = r"""None of these change the game.
They are tools that measure causes and leave logs in `out\`.

They are not needed just to play, so they do not run by default.
Their `mod.json` says `"debug": true`,
and they appear in the list and are loaded only while debug mode (the `Run` menu) is on.
While it is off they are bundled but do nothing."""


def band_credit_en(folders) -> str:
    """`band_credit` の英語版。数え方と文の分け方は同じ。"""
    folders = list(folders)
    rows = mods_meta.contributed(folders)
    if not rows:
        return ""
    groups = []
    for folder, names, kind in rows:
        key = (tuple(names), kind == mods_meta.PROPOSED)
        for got in groups:
            if got[0] == key:
                got[1].append((folder, kind))
                break
        else:
            groups.append((key, [(folder, kind)]))

    lines = []
    for (names, proposed), items in groups:
        who_names = ", ".join(names)
        if len(items) == len(folders):
            who = ("The %d MODs in this section" % len(items) if len(items) > 1
                   else "The MOD in this section")
        else:
            who = "In this section, " + ", ".join("`%s`" % f for f, _k in items)
        if proposed:
            lines.append("%s %s ours, and took in a proposal (PR) from %s." % (
                who, "are" if len(items) > 1 else "is", who_names))
            continue
        shared = [f for f, kind in items if kind == mods_meta.SHARED]
        verb = "were" if len(items) > 1 else "was"
        if shared and len(shared) == len(items):
            line = "%s %s contributed by %s (finished jointly with us)." % (who, verb, who_names)
        else:
            line = "%s %s contributed by %s." % (who, verb, who_names)
            if shared:
                line += " Of these, %s %s finished jointly with us." % (
                    ", ".join("`%s`" % f for f in shared),
                    "were" if len(shared) > 1 else "was")
        lines.append(line)
    return " ".join(lines)


def mod_text_en(data: dict, key: str) -> str:
    value = data.get(key)
    if isinstance(value, dict):
        return value.get("en") or value.get("ja") or ""
    return value or ""


def doc_en(folder: str):
    """その MOD の `DOC.en.md`（末尾の印を除く）。無ければ None。"""
    path = os.path.join(MODS_DIR, folder, DOC_NAME_EN)
    if not os.path.isfile(path):
        return None
    lines = io.open(path, encoding="utf-8").read().split("\n")
    lines = [line for line in lines if not line.startswith(STAMP_PREFIX)]
    while lines and lines[-1] == "":
        lines.pop()
    m = HEADING.match(lines[0]) if lines else None
    if not m:
        raise SystemExit("%s の1行目が「# `フォルダ名`」で始まっていない。" % path)
    if m.group(1) != folder:
        raise SystemExit("%s の見出しが %s を名乗っている。" % (path, m.group(1)))
    return lines


def missing_en(folder: str) -> str:
    return ("_No English description yet. See this MOD in the Japanese [MODS.md](MODS.md)._")


def section_en(folder: str) -> list:
    lines = doc_en(folder)
    if lines is None:
        data = mod_json(folder)
        lines = ["# `%s`: %s" % (folder, mod_text_en(data, "name") or folder), "",
                 mod_text_en(data, "description"), "", missing_en(folder)]
    elif not HEADING.match(lines[0]).group(2):
        raise SystemExit("%s は見出しに説明が続いていない（計測の帯だけの書き方）。"
                         % os.path.join(MODS_DIR, folder, DOC_NAME_EN))
    return promote(lines + cost_lines(folder, "en"))


def probe_rows_en() -> list:
    rows = ["| Folder | What it measures |", "| --- | --- |"]
    for f in probe_folders():
        lines = doc_en(f)
        if lines is None:
            body = [mod_text_en(mod_json(f), "description")]
        else:
            body = [line for line in lines[1:] if line != ""]
        if len(body) != 1:
            raise SystemExit("%s は表の1セルになるので説明は1行で書く（今 %d行）。"
                             % (os.path.join(MODS_DIR, f, DOC_NAME_EN), len(body)))
        rows.append("| `%s` | %s |" % (f, cell(body[0])))
    return rows


def render_en() -> str:
    check_order()
    out = PREAMBLE_EN.split("\n")
    for n, (key, head, folders) in enumerate(BANDS):
        if n:
            out += ["", "---"]
        out += ["", BAND_HEADS_EN[head]]
        if head == CONTRIB_HEAD:
            out += [""] + CONTRIB_INTRO_EN.split("\n")
        elif key == "probe":
            out += [""] + PROBE_INTRO_EN.split("\n")
        credit = band_credit_en(probe_folders() if key == "probe" else folders)
        if credit:
            out += ["", credit]
        if key == "probe":
            out += [""] + probe_rows_en()
            continue
        for f in folders:
            out += [""] + section_en(f)
    return "\n".join(out) + "\n"


def band_credit(folders) -> str:
    """その節の名乗り。`mod.json` の `author` から**数えて**組む。

    帯ごとに出すのは、**提供が `4xx` の帯だけに居るわけではない**ため。
    `4xx` は出どころを表す帯だが、それが出来る前に取り込んだものは種別どおりの帯に
    入っていて（`117_` / `118_` / `119_` は修正、`311_` は追加、`223_` は計測）、
    「提供」節を読んだだけでは見つからない。

    節の全部がその種別なら本数で、一部なら名指しで言う。
    提供者ごと・種別ごとに1文に分ける（誰が何を出したかを混ぜない）。
    **提供（MOD そのもの）と提案（こちらの MOD への PR）は別の文にする**
    ― 混ぜると「提供を受けた MOD」の本数が実態と合わなくなる（`mods_meta` の冒頭）。
    どちらも1本も無い節は空文字（そのときは何も足さない）。
    """
    folders = list(folders)
    rows = mods_meta.contributed(folders)
    if not rows:
        return ""
    # 提供（`GIVEN` / `SHARED`）は1文に畳み、提案（`PROPOSED`）は別の文にする。
    groups = []
    for folder, names, kind in rows:
        key = (tuple(names), kind == mods_meta.PROPOSED)
        for got in groups:
            if got[0] == key:
                got[1].append((folder, kind))
                break
        else:
            groups.append((key, [(folder, kind)]))

    lines = []
    for (names, proposed), items in groups:
        if len(items) == len(folders):
            who = "この節の{}本".format(len(items))
        else:
            # 名指しのときは末尾がバッククォートなので、後ろにも空白を置く
            # （docs の他の箇所と同じ、欧文・コードは前後を空ける書き方）。
            who = ("この節の "
                   + "・".join("`%s`" % f for f, _k in items) + " ")
        if proposed:
            lines.append("{}は自作で、{}の提案（PR）を取り込んでいる。".format(
                who, mods_meta.credit(names)))
            continue
        shared = [f for f, kind in items if kind == mods_meta.SHARED]
        if shared and len(shared) == len(items):
            # 全部が共同なら、名指しを繰り返さずに1文へ畳む
            # （1本しかない節で「`311_` は提供。うち `311_` は共同」になる）。
            line = "{}は {}の提供（こちらとの共同）。".format(
                who, mods_meta.credit(names))
        else:
            line = "{}は {}の提供。".format(who, mods_meta.credit(names))
            if shared:
                line += "うち {} はこちらとの共同。".format(
                    "・".join("`%s`" % f for f in shared))
        lines.append(line)
    return " ".join(lines)


def probe_folders() -> list:
    """計測の帯に入る MOD。この帯だけ `BANDS` が並びを持たない（表を組む）。"""
    return sorted(f for f in load_order() if kind_of(f) == "probe")


def mod_json(folder: str) -> dict:
    path = os.path.join(MODS_DIR, folder, "mod.json")
    return json.load(io.open(path, encoding="utf-8"))


def cost_lines(folder: str, lang: str) -> list:
    """「LLM の使用量」の節。`mod.json` の `"cost"`（MOD と設定）から組む。どちらも無ければ空。

    画面に出す警告と同じ文を `DOC.md` にも手で書くと、片方だけ直したときに食い違う。
    """
    data = mod_json(folder)

    def pick(value):
        return (value.get(lang) or value.get("ja") or "") if isinstance(value, dict) else (value or "")

    rows = []
    if pick(data.get("cost")):
        rows.append((None, pick(data["cost"])))
    for key, spec in (data.get("settings") or {}).items():
        if pick(spec.get("cost")):
            group, label = pick(spec.get("group")), pick(spec.get("label")) or key
            rows.append((group + " / " + label if group else label, pick(spec["cost"])))
    if not rows:
        return []
    if lang == "ja":
        return ["", "## LLM の使用量", ""] + [
            "- %s: %s" % ("設定「%s」" % name if name else "MOD を有効にすると", cost) for name, cost in rows]
    return ["", "## LLM usage", ""] + [
        "- %s: %s" % ('Setting "%s"' % name if name else "With the MOD enabled", cost) for name, cost in rows]


def promote(lines: list) -> list:
    """`#` -> `###`、`##` -> `####`。コードフェンスの中は触らない。"""
    out, fence = [], False
    for l in lines:
        if l.startswith("```"):
            fence = not fence
            out.append(l)
            continue
        out.append("##" + l if not fence and re.match(r"^#{1,4} ", l) else l)
    return out


def doc(folder: str) -> list:
    """その MOD の `DOC.md` を読む。名乗りがフォルダ名と合うかもここで見る。"""
    path = os.path.join(MODS_DIR, folder, DOC_NAME)
    if not os.path.isfile(path):
        raise SystemExit("%s が無い。1本ずつの説明はここに置く。" % path)
    lines = io.open(path, encoding="utf-8").read().split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    m = HEADING.match(lines[0]) if lines else None
    if not m:
        raise SystemExit("%s の1行目が「# `フォルダ名`」で始まっていない。" % path)
    if m.group(1) != folder:
        raise SystemExit("%s の見出しが %s を名乗っている。" % (path, m.group(1)))
    return lines


def section(folder: str) -> list:
    """その MOD の `DOC.md` を、綴じる形（`###` 始まり）で返す。"""
    lines = doc(folder)
    if not HEADING.match(lines[0]).group(2):
        raise SystemExit("%s は見出しに説明が続いていない（計測の帯だけの書き方）。"
                         % os.path.join(MODS_DIR, folder, DOC_NAME))
    return promote(lines + cost_lines(folder, "ja"))


def probe_rows() -> list:
    """計測の表。並びはフォルダ名順（MODLIST.md と同じ）。"""
    rows = ["| フォルダ | 何を測るか |", "| --- | --- |"]
    for f in probe_folders():
        body = [l for l in doc(f)[1:] if l != ""]
        if len(body) != 1:
            raise SystemExit("%s は表の1セルになるので説明は1行で書く（今 %d行）。"
                             % (os.path.join(MODS_DIR, f, DOC_NAME), len(body)))
        rows.append("| `%s` | %s |" % (f, cell(body[0])))
    return rows


def load_order() -> list:
    path = os.path.join(MODS_DIR, "load_order.json")
    return json.load(io.open(path, encoding="utf-8")).get("order") or []


_KIND = {}


def kind_of(folder: str) -> str:
    if folder not in _KIND:
        _KIND[folder] = (mod_json(folder).get("kind") or "").lower()
    return _KIND[folder]


def check_order() -> None:
    """並びと `load_order.json` を突き合わせる。書き忘れ・余りをここで止める。"""
    listed = []
    for key, _head, folders in BANDS:
        for f in folders or ():
            listed.append(f)
            if not os.path.isdir(os.path.join(MODS_DIR, f)):
                raise SystemExit("実体が無い: %s" % f)
            if key is not None and kind_of(f) != key:
                raise SystemExit("%s は %s の帯に居るが kind は %s。"
                                 % (f, key, kind_of(f)))
    dup = [f for f in set(listed) if listed.count(f) > 1]
    if dup:
        raise SystemExit("並びに重複: %s" % " ".join(sorted(dup)))

    order = load_order()
    probes = [f for f in order if kind_of(f) == "probe"]
    missing = [f for f in order if f not in listed and f not in probes]
    if missing:
        raise SystemExit("並びに書き忘れ: %s\n"
                         "  tools/build_mods.py の BANDS へ足すこと。"
                         % " ".join(missing))
    extra = [f for f in listed if f not in order]
    if extra:
        raise SystemExit("load_order.json に無いのに並びに居る: %s"
                         % " ".join(extra))


def render() -> str:
    check_order()
    out = PREAMBLE.split("\n")
    for n, (key, head, folders) in enumerate(BANDS):
        if n:
            out += ["", "---"]
        out += ["", head]
        if head == CONTRIB_HEAD:
            out += [""] + CONTRIB_INTRO.split("\n")
        elif key == "probe":
            out += [""] + PROBE_INTRO.split("\n")
        # 提供の名乗りは**どの節にも**出す（`band_credit` の説明を参照）。
        credit = band_credit(probe_folders() if key == "probe" else folders)
        if credit:
            out += ["", credit]
        if key == "probe":
            out += [""] + probe_rows()
            continue
        for f in folders:
            out += [""] + section(f)
    return "\n".join(out) + "\n"


def main(argv) -> int:
    stale = 0
    for name, body in ((OUT_NAME, render()), (OUT_NAME_EN, render_en())):
        path = os.path.join(DOCS_DIR, name)
        if "--check" in argv:
            old = io.open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
            if old != body:
                print("%s が古い。`python tools/build_mods.py` で作り直すこと。" % name)
                stale = 1
            else:
                print("%s は最新。" % name)
            continue
        io.open(path, "w", encoding="utf-8", newline="\n").write(body)
        print("%s を書き出した。" % path)
    return stale


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
