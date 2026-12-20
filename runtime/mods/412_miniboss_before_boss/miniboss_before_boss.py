# -*- coding: utf-8 -*-
"""中ボスが残っているのに最終ボスへ進む返答を、先に中ボス戦へ替える。

何が問題か
----------
依頼の毎ターンの進み先は、審判の返答（`quest_referee_with_free_action` の戻り値の
`game_master_statement.turn_resolution`）が決める（GAME.md §2.9）。
ゲームはプロンプトに「残り中ボス戦闘」を書き、「雑魚敵や中ボスがまだ残っている場合、プレイヤーが
ラスボスの元にたどり着く前に出来る限りそれらとの戦闘を発生させるよう試みること」と指示するが、型は縛らない。
LLM が従わないと、中ボスと戦わないまま最終ボスに着いて依頼が終わる。

何をするか
----------
審判の返答が最終ボスへ進む形で、依頼に中ボスが残っているとき、返答を中ボス1体との戦闘に替える。

    最終ボスへ進む形  … `encounter_final_boss`（邂逅）か、残りの最終ボスを含む `battle`
    残っている中ボス  … 依頼の `remaining_miniboss_list`（ゲームが持つ。プロンプトの「残り中ボス戦闘」の元）

出現済みかどうかは自分で覚えない。ゲームの一覧を読むので、依頼の途中でゲームを閉じても食い違わない。
替えた回は、地の文を決まりの一文に、仲間の発言を空にする（どちらも最終ボスとの場面を書いた文のため）。
移動先（`move_to`）は触らない。
次のターンに審判がもう一度最終ボスへ進めば、中ボスは残っていないのでそのまま通る。

替えない場合
------------
- 返答が最終ボスへ進む形でない（通常の戦闘・出来事・休憩・帰還など）
- 最終ボスとの戦闘に中ボスが既に入っている
- 同じ依頼で同じ中ボスを一度替えた後も、中ボスが一覧に残っている（逃げた・一覧が減らない。繰り返さない）
- 返答の型から戦闘を組めない・書き換えられない（ゲームの返答をそのまま通す）

戦闘は、その回の返答の型（`turn_resolution` の候補の中の `type` が `battle` の型）で組む。
ゲームは型を毎ターン組み直し、敵の候補は残りの敵だけになる（GAME.md §2.9）ので、
候補に無い中ボスは型が弾き、そのときも返答をそのまま通す。

英語の表示でも当たるよう、包みは `llm.wrap_prompt` で言語別のモジュールにも立てる（TECH.md §5.3）。
"""

import dataclasses
import typing

from instantale_modloader import frames, i18n, llm

t = i18n.translator(__file__)

LOG_BASENAME = "miniboss_before_boss.log"
TARGET = "scripts.llm.llm_manager:quest_referee_with_free_action"
#: 審判の関数の引数の並び（リコンの signatures）。読むのは依頼だけ。
REFEREE_ARGS = ("quest_data", "quest_log", "enemies_info", "party",
                "accompany_backgrounds", "skill_dict", "item_dict", "player_action")

KIND_BATTLE = "battle"
KIND_FINAL = "encounter_final_boss"

#: 替えた回の地の文。舞台の物を書かない（どの世界観でも通る）。
NARRATION = i18n.mark("その先へ進む前に、別の影が行く手を塞いだ――!")

_MISSING = object()


# --------------------------------------------------------------- 読む
def field(obj, name, default=None):
    """辞書でも属性でも読む。無ければ `default`。"""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return frames.attr(obj, name, default)


def names_of(value):
    """名前の並び。文字列の並び・名前を鍵にした辞書・`name` を持つ物の並びを受ける。"""
    if isinstance(value, dict):
        return [key for key in value if isinstance(key, str) and key]
    if not isinstance(value, (list, tuple)):
        return []
    found = []
    for item in value:
        if isinstance(item, (list, tuple)):
            found.extend(names_of(item))
            continue
        name = item if isinstance(item, str) else field(item, "name")
        if isinstance(name, str) and name:
            found.append(name)
    return found


def remaining_minibosses(quest):
    return names_of(field(quest, "remaining_miniboss_list"))


def remaining_bosses(quest):
    return names_of(field(quest, "remaining_boss_list"))


def parts_of(result):
    """(statement, resolution)。"""
    statement = field(result, "game_master_statement")
    return statement, field(statement, "turn_resolution")


def heads_for_boss(resolution, bosses):
    """返答が最終ボスへ進む形か。邂逅か、残りの最終ボスを含む戦闘。"""
    kind = field(resolution, "type")
    if kind == KIND_FINAL:
        return True
    if kind == KIND_BATTLE:
        return bool(set(names_of(field(resolution, "enemies"))) & set(bosses))
    return False


def pick_miniboss(resolution, minibosses, tried):
    """先に出す中ボスの名前。出さないなら (None, 理由)。戻りは (名前, 理由)。"""
    if not minibosses:
        return None, "no miniboss remains"
    if set(names_of(field(resolution, "enemies"))) & set(minibosses):
        return None, "the battle already includes a miniboss"
    for name in minibosses:
        if name not in tried:
            return name, None
    return None, "already brought out once and still listed"


# --------------------------------------------------------------- 書き換える
def replaced(obj, **changes):
    """1つ以上の項目を替えた写し。作れなければ None。元の物は書き換えない。"""
    if isinstance(obj, dict):
        return dict(obj, **changes)
    if obj is None:
        return None
    for method in ("model_copy", "copy"):          # pydantic v2 / v1
        copier = frames.attr(obj, method, None)
        if callable(copier):
            try:
                return copier(update=changes)
            except Exception:
                pass
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        try:
            return dataclasses.replace(obj, **changes)
        except Exception:
            return None
    replace = frames.attr(obj, "_replace", None)   # namedtuple
    if callable(replace):
        try:
            return replace(**changes)
        except Exception:
            return None
    return None


def _fields(model):
    for name in ("model_fields", "__fields__"):
        fields = frames.attr(model, name, None)
        if isinstance(fields, dict) and fields:
            return fields
    return {}


def _annotations(field_info):
    for name in ("annotation", "outer_type_", "type_"):
        value = frames.attr(field_info, name, None)
        if value is not None:
            yield value


def _walk(annotation):
    """注釈の中の型と Literal の値を辿る。戻りは (型の並び, Literal の値の並び)。"""
    classes, literals, pending, seen = [], [], [annotation], set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, type):
            classes.append(node)
            continue
        args = typing.get_args(node)
        if typing.get_origin(node) is typing.Literal:
            literals.extend(args)
        else:
            pending.extend(args)
    return classes, literals


def battle_model(statement):
    """その回の返答の型のうち、`type` が `battle` で `enemies` を持つ型。無ければ None。"""
    info = _fields(type(statement)).get("turn_resolution")
    if info is None:
        return None
    for annotation in _annotations(info):
        for model in _walk(annotation)[0]:
            fields = _fields(model)
            if "enemies" not in fields or "type" not in fields:
                continue
            kinds = []
            for inner in _annotations(fields["type"]):
                kinds.extend(_walk(inner)[1])
            if KIND_BATTLE in kinds:
                return model
    return None


def build_battle(statement, resolution, name):
    """中ボス1体の戦闘。戻りは (戦闘, 理由)。組めなければ (None, 理由)。"""
    if isinstance(resolution, dict):
        return {"type": KIND_BATTLE, "enemies": [name]}, None
    if field(resolution, "type") == KIND_BATTLE:
        battle = replaced(resolution, enemies=[name])
        return battle, None if battle is not None else "the battle could not be copied"
    model = battle_model(statement)
    if model is None:
        return None, "no battle model in this turn's schema"
    try:
        return model(type=KIND_BATTLE, enemies=[name]), None
    except Exception as exc:
        return None, "the schema refused the miniboss ({})".format(type(exc).__name__)


def rewrite(result, quest, tried, narration):
    """審判の返答を中ボス戦に替える。戻りは (返答, 中ボスの名前か None, ログ用の説明)。

    替えないときは受け取った `result` をそのまま返す。`tried` はこの依頼で一度替えた中ボスの名前。
    """
    statement, resolution = parts_of(result)
    if resolution is None:
        return result, None, None
    if not heads_for_boss(resolution, remaining_bosses(quest)):
        return result, None, None
    kind = field(resolution, "type")
    name, why = pick_miniboss(resolution, remaining_minibosses(quest), tried)
    if name is None:
        return result, None, "{} passed: {}".format(kind, why)
    battle, why = build_battle(statement, resolution, name)
    if battle is None:
        return result, None, "{} passed: {}".format(kind, why)
    changes = {"turn_resolution": battle}
    if isinstance(field(statement, "narration"), str):
        changes["narration"] = narration
    new_statement = replaced(statement, **changes)
    if new_statement is None:
        return result, None, "{} passed: the statement could not be copied".format(kind)
    changes = {"game_master_statement": new_statement}
    if field(result, "party_member_statements", _MISSING) is not _MISSING:
        changes["party_member_statements"] = []
    new_result = replaced(result, **changes)
    if new_result is None:
        return result, None, "{} passed: the result could not be copied".format(kind)
    return new_result, name, "{} -> battle with {!r}".format(kind, name)


# ----------------------------------------------------------------- 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME)

    # 一度替えた中ボスの覚え。依頼の実体が替わったら捨てる（`id` は使い回されるので実体を持つ）。
    seen = {"quest": None, "tried": set()}

    def tried_for(quest):
        if seen["quest"] is not quest:
            seen["quest"] = quest
            seen["tried"] = set()
        return seen["tried"]

    @llm.wrap_prompt(ctx, TARGET, required=False, safe=True)
    def referee(orig, *args, **kwargs):
        result = orig(*args, **kwargs)
        quest = frames.arg(args, kwargs, "quest_data", REFEREE_ARGS)
        if result is None or quest is None:
            return result
        tried = tried_for(quest)
        narration = t(NARRATION, _lang=i18n.context().world)
        new_result, name, detail = rewrite(result, quest, tried, narration)
        if detail:
            write("{} | minibosses={} bosses={}".format(
                detail, remaining_minibosses(quest), remaining_bosses(quest)))
        if name is not None:
            tried.add(name)
        return new_result

    ctx.log("miniboss before boss: installed")
