# -*- coding: utf-8 -*-
"""パーティの名簿（`app.party` など、仲間の id の入れ物）を探す・読む・直す処理。

`ui.py` の一部で、MOD は `ui.party_ids` のように引く（このモジュールを直に読まない）。
`ui` の名前は、差し替えた値が効くように `ui.<名前>` で引く。
"""
from __future__ import annotations

from . import ui


def party_stores(app):
    """メンバーの名簿になりうる入れ物を、心当たりのある場所から全部集める。

    `(どこから取ったか, その入れ物)` の一覧で返す。
    書くときは同じ
    id を持つ入れ物**すべて**を直す（片方だけ直すと画面とセーブがずれる）。
    """
    stores, seen = [], set()

    def add(label, value):
        if not isinstance(value, (list, dict)) or id(value) in seen:
            return
        seen.add(id(value))
        stores.append((label, value))

    add("app.party", getattr(app, "party", None))
    variables = getattr(app, "game_variables", None)
    if isinstance(variables, dict):
        add("app.game_variables['party']", variables.get("party"))
    world_dict = getattr(app, "world_dict", None)
    if isinstance(world_dict, dict):
        add("world_dict['party']", world_dict.get("party"))
        inner = world_dict.get("game_variables")
        if isinstance(inner, dict):
            add("world_dict['game_variables']['party']", inner.get("party"))
    world = getattr(app, "world", None)
    if world is not None:
        add("world.party", getattr(world, "party", None))
    player = getattr(app, "player", None)
    if player is not None:
        add("player.party", getattr(player, "party", None))

    # 心当たりが全部空振りしたときの最後の網。
    # **名前に party が入っている属性・キーだけ**を見る。
    # 何でも拾うと `escaped_member_in_battle` や
    # `surrendered_characters` のような「'player' が入りうる別の配列」を名簿と誤認する。
    # `original_party`（差し替えの控え）と
    # `accompany`（クエスト同行者）は名簿ではないので外す。
    def sweep(container, label_for):
        if not isinstance(container, dict):
            return
        for key, value in list(container.items()):
            if not isinstance(key, str) or "party" not in key:
                continue
            if "original" in key or "accompany" in key:
                continue
            add(label_for(key), value)

    sweep(getattr(app, "__dict__", None), lambda key: "app." + key)
    sweep(variables if isinstance(variables, dict) else None,
          lambda key: "game_variables[{!r}]".format(key))
    return stores


def whole_store(store):
    """名簿の辞書の中身を全部。ふだんは `store` そのもの。

    保存の間、`app.party` などは反復で MOD の人物を隠す辞書（`modnpc._RosterView`）に替わっている。
    並べ替えや数え上げで隠した分まで要る側は、ここを通して元の辞書を読む。
    """
    source = getattr(store, "source", None)
    return source if isinstance(store, dict) and isinstance(source, dict) else store


def empty_store(store):
    """名簿の辞書を、保存の間に隠している分も含めて空にする。"""
    getattr(store, "clear_all", store.clear)()


def store_ids(store):
    """名簿の中身を id の一覧にする。配列でも辞書でも同じ形で返す。

    辞書のときは**キー**が id（`{id: Character}` の形を想定）。
    キーが id に見えないときだけ値から引く。
    """
    if isinstance(store, dict):
        ids = []
        for key, value in whole_store(store).items():
            found = ui.element_id(key)
            if not found or found.startswith("<"):
                found = ui.element_id(value)
            ids.append(found)
        return ids
    return [ui.element_id(value) for value in store]


def drop_from_store(store, member_id):
    """名簿から1人落とす。配列でも辞書でも扱えるようにする。"""
    if isinstance(store, dict):
        for key in [k for k in list(whole_store(store)) if ui.element_id(k) == member_id]:
            store.pop(key, None)
        return
    store[:] = [value for value in store if ui.element_id(value) != member_id]


def pick_store(app):
    """本物の名簿を選ぶ。`(どこから, id の一覧)`。無ければ `(None, [])`。

    セーブの `party` は必ず `'player'` を含む
    `['player', '83']` の形なので、**`'player'` を含む入れ物を本物とみなす**。
    それが無ければ中身のある入れ物、それも無ければ空を返す。
    """
    candidates = party_stores(app)
    for label, store in candidates:
        ids = store_ids(store)
        if ui.PLAYER_ID in ids:
            return label, ids
    for label, store in candidates:
        ids = store_ids(store)
        if ids:
            return label, ids
    return None, []


def party_ids(app):
    """名簿の id の一覧（プレイヤーを含む）。"""
    return pick_store(app)[1]


def party_member_ids(app):
    """プレイヤーを除いた同行者の id。順序は名簿のまま。"""
    return [member_id for member_id in party_ids(app)
            if member_id and member_id != ui.PLAYER_ID]

def describe_stores(app):
    """名簿の在り処と中身を1行で。切り分けのときこれが頼りになる。"""
    return "; ".join("{}={}".format(label, store_ids(store))
                     for label, store in party_stores(app)) or "(no party store found)"

#: 戦闘で逃げた者の預かり。逃げる手で `app.party` から外した者を、ゲームはここへ入れる（GAME.md §2.10）。
ESCAPED_ATTR = "escaped_member_in_battle"


def put_back_party(app, members):
    """一覧（`app.party`）に居ない者を戻す。`(戻した id, 引けなかった id)` を返す。

    `members` は `(id, 実体)` の並び。実体が None か id のままなら、主人公は `app.player`、
    仲間は `character_of` で引く。
    戻した者は預かり（`ESCAPED_ATTR`。実行中は `{id: Character}`）から外す。
    主人公を戻したら一覧の先頭へ置く（セーブの並びを崩さない）。

    逃げる手で敵も倒し切ると、ゲームは勝ちの終わり方へ進み、預かりを一覧へ戻さない（GAME.md §2.10）。
    戦闘の終わりに預かりを使う MOD（`107_` / `147_` / `334_`）と窓口 `defeat` が、この1つで戻す。
    """
    party = getattr(app, "party", None) if app is not None else None
    if not isinstance(party, dict):
        return [], []
    escaped = getattr(app, ESCAPED_ATTR, None)
    back, missing = [], []
    for member_id, value in members:
        if member_id in party:
            continue
        if value is None or isinstance(value, (str, int)):
            value = (getattr(app, "player", None) if member_id == ui.PLAYER_ID
                     else ui.character_of(app, member_id))
        if value is None:
            missing.append(member_id)
            continue
        party[member_id] = value
        if isinstance(escaped, dict):
            escaped.pop(member_id, None)
        back.append(member_id)
    if ui.PLAYER_ID in back:
        player_to_front(app)
    return back, missing


def player_to_front(app):
    """主人公を一覧（`app.party`）の先頭へ置く。動かしたら True。

    ゲームは預かりから戻すときも一覧の末尾へ足す（GAME.md §2.10）。
    画面の並びもセーブの並びも一覧の順なので、戻した後はここで揃える。
    """
    party = getattr(app, "party", None) if app is not None else None
    if not isinstance(party, dict) or ui.PLAYER_ID not in party \
            or next(iter(whole_store(party))) == ui.PLAYER_ID:
        return False
    ordered = [(ui.PLAYER_ID, party[ui.PLAYER_ID])] + [
        (key, value) for key, value in whole_store(party).items() if key != ui.PLAYER_ID]
    empty_store(party)
    party.update(ordered)
    return True


def return_escaped(app):
    """預かりに残っている者を全部一覧へ戻し、預かりを空にする。`(戻した id, 引けなかった id)`。

    預かりは実行中は `{id: Character}`、セーブから戻ったときは id の並びなので、どちらも受ける。
    空にできなかったときは例外をそのまま投げる（戻した者は一覧に入ったまま。呼ぶ側が記録する）。
    """
    escaped = getattr(app, ESCAPED_ATTR, None) if app is not None else None
    if not isinstance(getattr(app, "party", None), dict) or not whole_store(escaped):
        return [], []
    if isinstance(escaped, dict):
        held = list(whole_store(escaped).items())
    elif isinstance(escaped, (list, tuple)):
        held = [(member_id, None) for member_id in escaped]
    else:
        return [], []
    result = put_back_party(app, held)
    empty_store(escaped)
    return result
