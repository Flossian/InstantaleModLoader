# -*- coding: utf-8 -*-
"""更新の後の片付け。前の版の MOD のフォルダ・順序ファイルの行・選んだ設定の値を、今の版の形へ移す。

入口は `drop_renamed`（GUI の起動・更新の展開・watcher の起動で呼ぶ）。中身は表で持つ。

    RENAMED_MODS      改名した MOD。古いフォルダを消し、入切を新しい名前へ移す
    ABSORBED_MODS     ローダに取り込んだ MOD。古いフォルダ・順序ファイルの行・設定値を外す
    MERGED_MODS       別の MOD に取り込んだ MOD。設定の値と入切を取り込んだ MOD へ移す（`merge_settings`）
    DROPPED_SETTINGS  MOD から外した設定。残った値を外す
    REPLACED_VALUES   選択肢から外した値。代わりの値へ書き換える

v1.24.1 までは `__init__.py` に在った。表も関数も、パッケージから同じ名前で引ける
（`instantale_modloader.drop_renamed` など。`__init__.py` が読み込んで並べる）。
"""

from __future__ import annotations

import os
import shutil

from . import MANIFEST_NAME, log, log_exc, order_path, read_json, write_json

#: 改名した MOD（古いフォルダ名 → 新しいフォルダ名）。
#: 更新の zip も手で展開した zip も古いフォルダを消さないので、残ると「順序ファイルに無い MOD」として
#: 新しい名前と一緒に読み込まれ、一覧に2つ並ぶ。前に切っていた入切も古い名前にしか残らない。
RENAMED_MODS = {
    "406_gemini_user_role_fix": "406_user_role_fix",        # v1.16.0（Claude でも効くようにした）
}

#: ローダに取り込んだ MOD（フォルダ名 → 取り込んだローダのモジュール）。
#: 残る理由は `RENAMED_MODS` と同じで、残ると取り込んだ機能と二重に当たる。
#: 取り込んだ機能は設定を持たないので、`settings/mod_settings.json` の値も外す。
ABSORBED_MODS = {
    "126_ui_title_version": "title_version",                # v1.21.1（切ると注入の確かめ方が成り立たない）
}


#: 別の MOD に取り込んだ MOD（古いフォルダ名 → (取り込んだ MOD, 入切の設定名, {古い設定名: 新しい設定名})）。
#: 新しい設定名が None の項目は、取り込むときに外した設定で、値は移さずに捨てる。
#: 古いフォルダは `"superseded"` で伏せて残す（`RENAMED_MODS` と違って消さない。105 と同じ扱い）。
#: 選んだ設定の値は取り込んだ MOD の新しい名前へ移し、順序ファイルで切っていたら取り込んだ機能の入切を切る。
#: 入切の設定名が None の行は、取り込んだ機能に入切が無い（古い MOD を切っていても何も切らない）。
#: 移すのは1回だけ（`settings/loader.json` の `MERGED_FLAG` に済んだ名前を残す）。
#: 何度も移すと、デバッグモードで古い MOD を切ったときに、取り込んだ機能まで切ってしまう。
MERGED_MODS = {
    "309_office_pardon": ("336_crime_overhaul", "PARDON_ENABLED", {
        "PRICE_PER_POINT": "PARDON_PRICE_PER_POINT",
        "WANTED_THRESHOLD": None,                           # 外した（境目は窓口 `wanted` の値）。値は移さない
        "RESTORE_TO": "PARDON_RESTORE_TO",
        "ANNOUNCE_ON_ARRIVAL": "PARDON_ANNOUNCE_ON_ARRIVAL",
    }),                                                     # v1.22.0
    "316_bounty_hunter": ("336_crime_overhaul", "HUNTER_ENABLED", {
        "START_WANTED": "HUNTER_START_WANTED",
        "START_TOTAL": "HUNTER_START_TOTAL",
        "CHANCE_PERCENT": "HUNTER_CHANCE_PCT",
        "COOLDOWN_DAYS": "HUNTER_COOLDOWN_DAYS",
        "DIFFICULTY_BASE": "HUNTER_DIFFICULTY_BASE",
        "DIFFICULTY_PER_WANTED": "HUNTER_DIFFICULTY_PER_WANTED",
        "DIFFICULTY_MAX": "HUNTER_DIFFICULTY_MAX",
        "ON_AREA_ARRIVAL": "HUNTER_ON_AREA_ARRIVAL",
        "ON_FACILITY_ARRIVAL": "HUNTER_ON_FACILITY_ARRIVAL",
        "ON_DAYS": "HUNTER_ON_DAYS",
        "ON_FREE_ACTION": "HUNTER_ON_FREE_ACTION",
        "HUNTER_NAME": "HUNTER_NAME",
        "KEEP_WANTED": "HUNTER_KEEP_WANTED",
        "BOUNTY_ENABLED": "BOUNTY_ENABLED",
        "BOUNTY_PURSE_PCT": "BOUNTY_PURSE_PCT",
        "YIELD_TO_GUARDS": "HUNTER_YIELD_TO_GUARDS",
        "ANNOUNCE": "HUNTER_ANNOUNCE",
    }),                                                     # v1.22.0
    # 3本を1本へ。同じ新しい名前へ2本が移すものは先に移した値が残るので、並びは 304 → 303 → 302。
    # 「近くに残す」は 303 を切っていれば切、そうでなければ 302 の「雇った場所に戻す」の値になる。
    "304_quest_end_keep_party": ("348_party_departure", "KEEP_PARTY", {
        "KEEP_TEXT": "KEEP_TEXT",
        "ALSO_ON_QUEST_RETIRE": "ALSO_ON_QUEST_RETIRE",
    }),                                                     # v1.22.0
    "303_quest_end_party_to_guild": ("348_party_departure", "STAY_NEARBY", {
        "ANNOUNCE_DESTINATION": "ANNOUNCE_DESTINATION",
        "ALSO_ON_QUEST_RETIRE": "ALSO_ON_QUEST_RETIRE",
    }),                                                     # v1.22.0
    "302_leave_party_in_conversation": ("348_party_departure", "FAREWELL_ENABLED", {
        "RETURN_TO_INITIAL_LOCATION": "STAY_NEARBY",
    }),                                                     # v1.22.0
    # v1.23.0（406 は設定を持たない）。v1.24.0 で 136 の `USER_ROLE_FIX` を外し、補いはいつも効く
    "406_user_role_fix": ("136_cloud_model_override", None, {}),
    # v1.24.1（3本とも設定を持たず、遊び方を変えない修正なので、切っていても引き継がない）
    "140_fix_busy_dots_speed": ("152_fix_small_bugs", None, {}),
    "148_fix_enemy_panel_crash": ("152_fix_small_bugs", None, {}),
    "149_fix_injury_after_load": ("152_fix_small_bugs", None, {}),
}

#: `settings/loader.json` の、設定を移し終えた古いフォルダ名の一覧のキー。
MERGED_FLAG = "merged_mods"

#: 128 が画像の組を分類ごとに選ばせていた頃の設定名（`SET_` の後ろ）。v1.18.0 で大きな分類にまとめた。
_ITEM_IMAGE_SETS = """
    CREATURE_MATERIAL CREATURE_MUTANT FOOD_GENERAL FOOD_MEAT FOOD_SEAFOOD FOOD_SEASIA FOOD_SWEETS FOOD_TRAVEL
    FOOD_WESTERN GUN_CORP_BIO GUN_CORP_BULLPUP GUN_CORP_CHEAP GUN_CORP_HEAVY GUN_CORP_LASER GUN_CORP_LUXURY
    GUN_CORP_MELEE GUN_CORP_MILITARY GUN_CORP_PRINT GUN_CORP_RAIL GUN_CORP_SPACE GUN_CORP_WHITE GUN_CORP_YAKUZA
    GUN_CYBER2 MAGIC_ESSENCE MAGIC_RELIC MAG_CYBER MAG_EXTRA MAG_ONEHANDED MAG_POSTAPOC MAG_SF MAG_STAFF_POLEARM
    MAG_STEAM MAG_TWOHANDED MAG_WA MED_BLUNT_STAFF MED_BOW MED_ONEHANDED MED_POLEARM MED_SHIELD_ARMOR
    MED_SHORT_THROWING MED_TWOHANDED MODERN_DOCUMENT MODERN_GEAR MODERN_INDUSTRIAL MODERN_MEDICINE
    MODERN_TREASURE SF_ARMOR SF_MELEE SF_ONEHANDED SF_POLEARM SF_SHORT_THROWING SF_TWOHANDED TOOL_MODERN
    TOOL_ODDITIES TOOL_POSTAPOC TOOL_SF TOOL_TRAVEL TOOL_WA TOOL_WESTERN TREASURE_COIN TREASURE_CROWN
    WASTELAND_GEAR WA_ARMOR WA_GOODS WA_SWORDS WA_WEAPONS WEAR_CYBER1 WEAR_CYBER2 WEAR_DARKFANTASY1
    WEAR_DARKFANTASY2 WEAR_EARLYMODERN_ARMOR WEAR_EARLYMODERN_CLOTHES WEAR_MEDIEVAL_ARMOR WEAR_MEDIEVAL_CLOTHES
    WEAR_MODERN_ARMOR WEAR_MODERN_CASUAL WEAR_MODERN_HARD WEAR_POSTAPOC_ARMOR WEAR_SCHOOL_BOYS
    WEAR_SCHOOL_CASUAL WEAR_SCHOOL_COAT WEAR_SCHOOL_DRESS WEAR_SCHOOL_GIRLS WEAR_SCHOOL_UNIFORM WEAR_SF_ARMOR
    WEAR_WA_ARMOR WEAR_WESTERN_ARMOR WEAR_WIZARD
""".split()

#: MOD から外した設定（フォルダ名 → 外した設定名のタプル）。
#: `settings/mod_settings.json` に値が残ると、起動のたびに「宣言されていない」の WARN が出るので、`drop_renamed` が値を外す。
#: その MOD の `mod.json` がまだ宣言していれば外さない（古い版の zip で戻したとき）。
DROPPED_SETTINGS = {
    "127_llm_response_speed": ("LOG_LIMIT",),               # v1.9.0
    "128_item_image_variety": ("LOG_LIMIT",) + tuple("SET_" + name for name in _ITEM_IMAGE_SETS),   # v1.9.0 と v1.18.0
    "130_currency_unit": ("LOG_LIMIT",),                    # v1.9.0
    "132_npc_variety": ("TOWN_RESIDENTS",),                 # v1.25.0
    "136_cloud_model_override": ("USER_ROLE_FIX",),         # v1.24.0（補いはいつも効く。406 の引き継ぎで切れていた）
    "211_probe_text_speed": ("FPS_DELTA", "HEARTBEAT_SECONDS", "LEN_DELTA", "POLL_SECONDS"),        # v1.14.0
    "229_probe_mod_npc": ("LIFT_ROSTER",),                  # v1.14.0（`settings/loader.json` の `modnpc_lift_roster` へ）
    "300_event_facility_arrival": ("COOLDOWN_MOVES",),      # v1.5.0
    "301_quest_from_conversation": ("MAX_LISTED", "CONVERSATION_CHARS"),     # v1.15.0 と v1.21.0
    "317_reputation": ("LOG_MATERIAL",),                    # v1.23.0
    "319_battle_tactics": ("MAX_FRACTION", "WEAPON_IMPACT",                  # v1.10.0
                           "BAND_WEAK", "BAND_NORMAL", "BAND_STRONG", "BAND_VERY_STRONG", "BAND_EXTREME",
                           "DAMAGE_WOBBLE", "ENEMY_POWER", "MITIGATION_PIVOT"),      # v1.14.0
    "321_area_chronicle": ("LOG_MATERIAL",),                # v1.23.0
    "343_stable_diffusion": ("CUTOUT_MODEL",),              # v1.20.0
}

#: 選択肢から外した値と、代わりに選ぶ値（フォルダ名 → {設定名: {外した値: 代わりの値}}）。
#: `settings/mod_settings.json` に外した値が残ると既定に戻るので、`drop_renamed` が代わりの値へ書き換える。
#: その MOD の `mod.json` が外した値をまだ並べているとき・代わりの値を並べていないときは書き換えない。
REPLACED_VALUES = {
    "136_cloud_model_override": {
        "GEMINI_MODEL": {"gemini-4-argon": "gemini-4-carbon"},   # v1.24.2（Google が提供を終えた。後継は Carbon）
    },
}


def merge_settings(mods_dir: str) -> list[str]:
    """別の MOD に取り込んだ MOD の設定の値と入切を、取り込んだ MOD へ移す。移した古いフォルダ名を返す。

    取り込んだ MOD（`mod.json`）が無いときと、古いフォルダが取り込む前の版（`"superseded"` が違う）のときは何もしない
    （古い版の zip で戻したときは、古い MOD がまだ単独で動く）。
    取り込んだ MOD の側で既に選んでいる値は上書きしない。移した古い名前の値は `mod_settings.json` から外す。
    `drop_renamed` と同じ所（GUI の起動・更新の展開・watcher の起動）で呼ぶ。
    """
    from . import config as _config
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    moved = []
    for old, (into, switch, renames) in MERGED_MODS.items():
        if not os.path.isfile(os.path.join(mods_dir, into, MANIFEST_NAME)):
            continue
        old_manifest = read_json(os.path.join(mods_dir, old, MANIFEST_NAME))
        if isinstance(old_manifest, dict) and old_manifest.get("superseded") != into:
            continue
        try:
            # 読めない loader.json を `{}` として書き戻すと、デバッグモードなど他の項と移した記録が消える。
            flags = _config.load_flags_for_write(runtime_dir)
        except ValueError:
            log_exc("cannot read the record of merged mods before moving {}".format(old))
            continue
        done = flags.get(MERGED_FLAG)
        done = [name for name in done if isinstance(name, str)] if isinstance(done, list) else []
        if old in done:
            continue
        try:
            store = _config.load_store_for_write(runtime_dir)
        except ValueError:
            log_exc("cannot move the settings of the merged mod {}".format(old))
            continue
        before = store.get(into) if isinstance(store.get(into), dict) else {}
        target = dict(before)
        values = store.get(old) if isinstance(store.get(old), dict) else {}
        carried = []
        for name, value in values.items():
            new = renames.get(name)
            if new and new not in target:
                target[new] = value
                carried.append(new)
        order = read_json(order_path(mods_dir))
        disabled = order.get("disabled") if isinstance(order, dict) else None
        if switch and isinstance(disabled, list) and old in disabled and switch not in target:
            target[switch] = False
            carried.append(switch)
        if target != before or old in store:
            store.pop(old, None)
            if target:
                store[into] = target
            try:
                _config.save_store(runtime_dir, store)
            except Exception:
                log_exc("cannot move the settings of the merged mod {}".format(old))
                continue
        try:
            _config.save_flags(runtime_dir, dict(flags, **{MERGED_FLAG: done + [old]}))
        except Exception:
            log_exc("cannot record that the settings of {} were moved".format(old))
        log("merged mod {}: settings moved into {} ({})".format(
            old, into, ", ".join(carried) if carried else "nothing to move"))
        moved.append(old)
    return moved


def _drop_retired_settings(mods_dir: str) -> list[str]:
    """MOD から外した設定（`DROPPED_SETTINGS`）の値を `settings/mod_settings.json` から外す。外した `MOD.設定名` を返す。

    その MOD の `mod.json` が無いとき・まだその設定を宣言しているときは外さない。
    """
    from . import config as _config
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    try:
        store = _config.load_store_for_write(runtime_dir)
    except ValueError:
        log_exc("cannot drop the retired settings")
        return []
    dropped = []
    for mod_name, names in DROPPED_SETTINGS.items():
        values = store.get(mod_name)
        if not isinstance(values, dict):
            continue
        manifest = read_json(os.path.join(mods_dir, mod_name, MANIFEST_NAME))
        if not isinstance(manifest, dict):
            continue
        declared = manifest.get("settings") if isinstance(manifest.get("settings"), dict) else {}
        gone = [name for name in names if name in values and name not in declared]
        if not gone:
            continue
        kept = {name: value for name, value in values.items() if name not in gone}
        if kept:
            store[mod_name] = kept
        else:
            store.pop(mod_name)
        dropped.extend("{}.{}".format(mod_name, name) for name in gone)
    if dropped:
        try:
            _config.save_store(runtime_dir, store)
        except Exception:
            log_exc("cannot drop the retired settings")
            return []
        log("retired settings dropped: {}".format(", ".join(dropped)))
    return dropped


def _replace_retired_values(mods_dir: str) -> list[str]:
    """選択肢から外した値（`REPLACED_VALUES`）を、代わりの値へ書き換える。書き換えた `MOD.設定名` を返す。

    その MOD の `mod.json` の選択肢に、外した値がまだ在るとき・代わりの値が無いときは書き換えない。
    """
    from . import config as _config
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    try:
        store = _config.load_store_for_write(runtime_dir)
    except ValueError:
        log_exc("cannot replace the retired values")
        return []
    replaced, notes = [], []
    for mod_name, table in REPLACED_VALUES.items():
        values = store.get(mod_name)
        if not isinstance(values, dict):
            continue
        manifest = read_json(os.path.join(mods_dir, mod_name, MANIFEST_NAME))
        declared = manifest.get("settings") if isinstance(manifest, dict) else None
        if not isinstance(declared, dict):
            continue
        for name, pairs in table.items():
            old = values.get(name)
            new = pairs.get(old) if isinstance(old, str) else None
            spec = declared.get(name)
            choices = spec.get("values") if isinstance(spec, dict) else None
            if new is None or not isinstance(choices, list) or old in choices or new not in choices:
                continue
            values[name] = new
            replaced.append("{}.{}".format(mod_name, name))
            notes.append("{}.{} {} -> {}".format(mod_name, name, old, new))
    if replaced:
        try:
            _config.save_store(runtime_dir, store)
        except Exception:
            log_exc("cannot replace the retired values")
            return []
        log("retired values replaced: {}".format(", ".join(notes)))
    return replaced


def _drop_absorbed(mods_dir: str) -> list[str]:
    """ローダに取り込んだ MOD の古いフォルダ・順序ファイルの行・設定値を外す。消したフォルダ名を返す。

    取り込んだモジュールがこのローダに無ければ何もしない（`RENAMED_MODS` の「新しいフォルダが在るか」と同じ守り）。
    """
    from . import config as _config
    dropped = []
    here = os.path.dirname(os.path.abspath(__file__))
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    for old, module in ABSORBED_MODS.items():
        if not os.path.isfile(os.path.join(here, module + ".py")):
            continue
        source = os.path.join(mods_dir, old)
        if os.path.isdir(source):
            try:
                shutil.rmtree(source)
            except OSError:
                log_exc("cannot remove the absorbed mod {}".format(source))
                continue
            dropped.append(old)
        path = order_path(mods_dir)
        data = read_json(path)
        if isinstance(data, dict):
            order = [name for name in data.get("order") or [] if name != old]
            disabled = [name for name in data.get("disabled") or [] if name != old]
            if order != (data.get("order") or []) or disabled != (data.get("disabled") or []):
                write_json(path, dict(data, order=order, disabled=disabled), indent=2)
        try:
            store = _config.load_store_for_write(runtime_dir)
        except ValueError:
            log_exc("cannot drop the settings of the absorbed mod {}".format(old))
            continue
        if old in store:
            store.pop(old)
            try:
                _config.save_store(runtime_dir, store)
            except Exception:
                log_exc("cannot drop the settings of the absorbed mod {}".format(old))
    return dropped


def drop_renamed(mods_dir: str) -> list[str]:
    """改名した MOD の古いフォルダを消し、順序ファイルの入切を新しい名前へ移す。消した古い名前を返す。

    新しい名前のフォルダ（`mod.json`）が無ければ何もしない（古い版の zip で戻したときなど）。
    古い名前を切っていたら新しい名前も切り、順序ファイルから古い名前を外す。
    ローダに取り込んだ MOD（`ABSORBED_MODS`）の古いフォルダも同じ所で消し、名前を戻りに含める。
    別の MOD に取り込んだ MOD（`MERGED_MODS`）の設定もここで移す（フォルダは消さないので、戻りには含めない）。
    MOD から外した設定（`DROPPED_SETTINGS`）の値もここで外す（戻りには含めない）。
    選択肢から外した値（`REPLACED_VALUES`）もここで代わりの値へ書き換える（戻りには含めない）。
    GUI の起動・更新の展開・watcher の起動で呼ぶ。v1.15.0 の GUI の更新はこれを持たないので、
    更新の後に開き直した GUI が片付ける。
    """
    try:
        merge_settings(mods_dir)
    except Exception:
        log_exc("cannot move the settings of the merged mods")
    try:
        _drop_retired_settings(mods_dir)
    except Exception:
        log_exc("cannot drop the retired settings")
    try:
        _replace_retired_values(mods_dir)
    except Exception:
        log_exc("cannot replace the retired values")
    dropped = _drop_absorbed(mods_dir)
    for old, new in RENAMED_MODS.items():
        if not os.path.isfile(os.path.join(mods_dir, new, MANIFEST_NAME)):
            continue
        source = os.path.join(mods_dir, old)
        if os.path.isdir(source):
            try:
                shutil.rmtree(source)
            except OSError:
                log_exc("cannot remove the renamed mod {}".format(source))
                continue
            dropped.append(old)
        path = order_path(mods_dir)
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        order = [name for name in data.get("order") or [] if name != old]
        disabled = list(data.get("disabled") or [])
        if old in disabled:
            disabled = [new if name == old else name for name in disabled]
            disabled = [name for i, name in enumerate(disabled) if name not in disabled[:i]]
        if order != (data.get("order") or []) or disabled != (data.get("disabled") or []):
            write_json(path, dict(data, order=order, disabled=disabled), indent=2)
    return dropped
