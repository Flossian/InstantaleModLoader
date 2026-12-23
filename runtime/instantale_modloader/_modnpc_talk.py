# -*- coding: utf-8 -*-
"""MOD の NPC と会話している途中のセーブ。会話の続きを書き出す写しから外して別に記録し、ロードの後に戻す。

`modnpc.py` の一部で、呼ぶのは `modnpc` の保存とロードの包みだけ（MOD は直に読まない）。
`modnpc` の名前は、差し替えた値が効くように `modnpc.<名前>` で引く。
"""
from __future__ import annotations

import copy
import hashlib
import json

from . import i18n, modnpc, state

#: セーブの `game_variables` のうち、MOD の人物を指しうる項目。
TALK_LIST_KEYS = ("buttons", "buttons_backup", "buttons_backup_for_shopping")
TALK_SPEC_KEYS = ("function_dict_correspond_to_input", "input_backup", "input_backup_for_shopping")
TALK_FLAG_KEYS = ("in_conversation", "in_action_in_conversation", "current_conversation_history")
TALK_OTHER_KEYS = ("pending_employment",)
TALK_KEYS = TALK_LIST_KEYS + TALK_SPEC_KEYS + TALK_FLAG_KEYS + TALK_OTHER_KEYS
#: 会話の外の自由入力（会話の前の `function_dict_correspond_to_input`。実セーブ）。
FREE_INPUT_SPEC = {"cls_name": "FreeInputStart", "args": []}
#: 会話の前の選択肢が1つも残らないときに置くボタン（ゲームの「やめる」。施設の選択肢へ戻る）。
BACK_BUTTON = {"text": "やめる", "spec": {"cls_name": "JustSetButtonToNormalPhase", "args": []}}
#: 引数に人物の id を取る、会話の `PhaseSpec`。登録簿に居ない `mod:` の id でも人物として扱う。
TALK_SPEC_PREFIX = "Conversation"
#: 書き出す写しから外す段の名前と順（`_savecopy`）。`modfacility` の立ち位置の段より先に外し、後に戻す。
TALK_STAGE = "talk"
TALK_STAGE_ORDER = 10

def _saved_npc_ids(spec):
    """セーブの形の `PhaseSpec`（`{"cls_name", "args"}`）が指す MOD の人物の id。"""
    if not isinstance(spec, dict):
        return []
    args = spec.get("args")
    if not isinstance(args, (list, tuple)):
        return []
    talking = str(spec.get("cls_name") or "").startswith(TALK_SPEC_PREFIX)
    known = modnpc.registry()
    return [arg for arg in args
            if isinstance(arg, str) and modnpc.is_mod_npc(arg) and (arg in known or talking)]


def _saved_ids_of(key, value):
    """`game_variables` の1項目が指す MOD の人物の id（重複なし、出た順）。"""
    found = []
    if key in TALK_LIST_KEYS:
        for entry in value if isinstance(value, list) else ():
            found.extend(_saved_npc_ids(entry.get("spec") if isinstance(entry, dict) else None))
    elif key in TALK_SPEC_KEYS:
        found.extend(_saved_npc_ids(value))
    elif key == modnpc.CONVERSATION_ATTR:
        if isinstance(value, str) and modnpc.is_mod_npc(value):
            found.append(value)
    elif key in TALK_OTHER_KEYS and value is not None:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            text = ""
        found.extend(npc_id for npc_id in modnpc.registry() if modnpc.is_mod_npc(npc_id) and npc_id in text)
    return list(dict.fromkeys(found))


def _without_mod_entries(entries):
    """ボタンの並びから、MOD の人物を指すものを除いた並び。"""
    return [entry for entry in entries
            if not _saved_npc_ids(entry.get("spec") if isinstance(entry, dict) else None)]


def strip_talk_from(data):
    """書き出す辞書から、MOD の人物を指す会話の続きと選択肢を外した**写し**を返す。`(辞書, 外した分)`。

    外すものが無ければ元の辞書と空の辞書。元の辞書は触らない。
    MOD の人物と会話している最中なら、会話の前の形にする
    （選択肢は `buttons_backup`、自由入力は `input_backup`。ゲームが会話の終わりに戻すのと同じ値。VERIFICATION.md §3.162）。
    """
    variables = data.get("game_variables") if isinstance(data, dict) else None
    if not isinstance(variables, dict):
        return data, {}
    new = dict(variables)
    if _saved_ids_of(modnpc.CONVERSATION_ATTR, variables.get(modnpc.CONVERSATION_ATTR)):
        before = variables.get("buttons_backup")
        new["buttons"] = list(before) if isinstance(before, list) else []
        spec = variables.get("input_backup")
        new["function_dict_correspond_to_input"] = spec if isinstance(spec, dict) else dict(FREE_INPUT_SPEC)
        new[modnpc.CONVERSATION_ATTR] = False
        new["in_action_in_conversation"] = False
        new["current_conversation_history"] = []
    for key in TALK_LIST_KEYS:
        if isinstance(new.get(key), list):
            kept = _without_mod_entries(new[key])
            if len(kept) != len(new[key]):
                new[key] = kept
    if not new.get("buttons") and variables.get("buttons"):
        # 字はゲームの訳の表で引く（英語の表示のセーブに日本語の字を残さない）
        back = copy.deepcopy(modnpc.BACK_BUTTON)
        back["text"] = i18n.game(back["text"])
        new["buttons"] = [back]
    for key in TALK_SPEC_KEYS:
        if _saved_npc_ids(new.get(key)):
            new[key] = dict(FREE_INPUT_SPEC)
    for key in TALK_OTHER_KEYS:
        if _saved_ids_of(key, new.get(key)):
            new[key] = None
    kept = {key: variables[key] for key in TALK_KEYS
            if key in variables and new.get(key) != variables[key]}
    if not kept:
        return data, {}
    out = dict(data)
    out["game_variables"] = new
    return out, kept


def talk_stamp(data):
    """セーブの辞書の、会話の続きの控えと突き合わせる印。読めなければ空。

    外した後の項目と経過日数から作る。MOD なしで遊んで保存し直したセーブでは合わなくなる。
    """
    variables = data.get("game_variables") if isinstance(data, dict) else None
    if not isinstance(variables, dict):
        return ""
    world = data.get("world_data")
    seen = {key: variables.get(key) for key in TALK_KEYS}
    seen["days_elapsed"] = world.get("days_elapsed") if isinstance(world, dict) else None
    try:
        text = json.dumps(seen, sort_keys=True, ensure_ascii=True, default=str)
    except Exception:
        return ""
    return hashlib.sha1(text.encode("ascii", "replace")).hexdigest()


def keep_talk(data, kept, write=None):
    """外した分を、書き出した辞書の印と一緒に控える。外した分が無ければ、前の控えを空にする。"""
    found = modnpc.talk_store()
    key = state.playthrough_key_of_dict(data, None) if isinstance(data, dict) else None
    if found is None or not key or key == state.UNKNOWN_WORLD:
        return False
    record = {"stamp": talk_stamp(data), "kept": copy.deepcopy(kept)} if kept else {}
    with found.lock:
        if found.load(key) == record:
            return False
        done = found.save(key, record)
    if write and done and modnpc._changed("talk", (key, tuple(sorted(kept)))):
        write("modnpc: save: kept {} out of the save of {!r}".format(
            ", ".join(sorted(kept)) or "nothing", key))
    return done


def put_talk_back(save_data_dict, characters, write=None):
    """読み込んだセーブの辞書へ、控えた会話の続きを戻す。戻した項目の名前を返す。

    印が合わないとき（MOD なしで保存し直した・別の周回）は戻さない。
    相手が世界に居ない項目は戻さない（その持ち主の MOD を外している）。選択肢は、居る相手の分だけ戻す。
    """
    found = modnpc.talk_store()
    variables = save_data_dict.get("game_variables") if isinstance(save_data_dict, dict) else None
    key = state.playthrough_key_of_dict(save_data_dict, None) if isinstance(variables, dict) else None
    if found is None or not key or key == state.UNKNOWN_WORLD:
        return []
    record = found.load(key, fresh=True)
    kept = record.get("kept") if isinstance(record, dict) else None
    if not isinstance(kept, dict) or not kept:
        return []
    if record.get("stamp") != talk_stamp(save_data_dict):
        if write:
            write("modnpc: load: the save of {!r} was written without the kept conversation; "
                  "left as it is".format(key))
        return []
    here = characters if isinstance(characters, dict) else {}

    def present(k):
        return all(npc_id in here for npc_id in _saved_ids_of(k, kept.get(k)))

    back = []
    # 会話の最中の値（旗・流れ・会話の選択肢・会話の自由入力）は、相手が居るときだけ一式で戻す
    in_talk = TALK_FLAG_KEYS + ("buttons", "function_dict_correspond_to_input")
    talking = modnpc.CONVERSATION_ATTR in kept and present(modnpc.CONVERSATION_ATTR)
    for k, value in kept.items():
        if k not in TALK_KEYS:
            continue
        if k in in_talk and modnpc.CONVERSATION_ATTR in kept and not talking:
            continue
        if k in TALK_LIST_KEYS and isinstance(value, list):
            value = [entry for entry in value
                     if all(npc_id in here for npc_id in
                            _saved_npc_ids(entry.get("spec") if isinstance(entry, dict) else None))]
        elif not present(k):
            continue
        variables[k] = copy.deepcopy(value)
        back.append(k)
    if write and back:
        write("modnpc: load: put {} back into the save of {!r}".format(", ".join(sorted(back)), key))
    return back
