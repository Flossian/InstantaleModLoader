# -*- coding: utf-8 -*-
"""修正: 好感度50以上の同行者は、宿で交流すると仲間になる。

## 原因（GAME.md §2.25.2）

関係の印（`relationship["player"]["relationship"]`）に `仲間` を足すのは、宿の「他者と交流」の締め
（`VacationSocializeResolveManager`）で好感度が 50 を跨いだときだけ。
好感度がいちばん動くのは依頼のクリア（同行者に一律 +20）で、そこには印を足す処理が無い。
交流の外で先に 50 を超えた人物は、その後に交流しても跨ぐことが無く、仲間にならなかった。

## 直し方

交流の締めが終わった後に、交流した相手のうち同行者で好感度が 50 以上、印に `仲間` が無い人物へ足す。
ゲームが跨いだときに足した人物は、もう印があるので何もしない。
画面の一言もゲームと同じ「〈名前〉はいまや仲間と呼べる。」で、ゲームの訳の表（`scripts.languages:tr`）に通す。

交流の相手は締めの組み立ての引数 `npc_id_list` から読む。
`327_inn_quality` がこの引数を同行者に差し替えるので、差し替えた後の値を読めるよう 327 より内側に入る
（mod.json の `before`）。

`初対面` が残っていれば外す。ゲームが印を足した人物（`['同行中', '仲間']`）に `初対面` は残っていない。
印を足したら保存し直す。締めの中でゲームの保存が済んでいても、次の行動の前にゲームを閉じても印が残るように。

英語の世界のセーブの印は英語で書かれる（`Stranger` / `Companion`。TECH.md §5.17）。
印を探すときはゲームの訳の表の形の全部（`i18n.game_forms`）と比べ、足すときはゲームの訳（`i18n.game`）を書く。
"""
import sys

from instantale_modloader import i18n

LOG_BASENAME = "companion_relationship.log"

#: ゲームが関係の印に足す語と、外す語（GAME.md §2.25.2）。
COMPANION = "仲間"
STRANGER = "初対面"
#: ゲームが印を足す好感度の境目。
THRESHOLD = 50
#: ゲームが印を足したときに出す一言。ゲームの訳の表に同じ形の行があり、`tr` で今の言語になる。
MESSAGE = "{name}はいまや仲間と呼べる。"

RESOLVE = "__main__:VacationSocializeResolveManager"
#: `__init__(app, months, quality, life_overview_narration, event_choice_text,
#: event_scene_depiction, location_name, npc_id_list)` の `npc_id_list`。
IDS_ARG = ("npc_id_list", 7)
#: 交流の相手を控えるマネージャの属性。マネージャはセーブに入らない。
IDS_ATTR = "_instantale_companion_relationship_ids"


def labels_of(row):
    """欄の関係の印（リスト）。欄が無い・リストでなければ None。"""
    labels = row.get("relationship") if isinstance(row, dict) else None
    return labels if isinstance(labels, list) else None


def has_label(labels, word):
    """印のリストに `word`（日本語の原文）のどれかの言語の形が在るか。"""
    if not labels:
        return False
    forms = i18n.game_forms(word)
    return any(label in forms for label in labels)


def add_companion(labels):
    """印のリストに `仲間` を足し、`初対面` を外す。リストを書き換えたら True。

    外す・在るかを見るのはどの言語の形でも、足すのはゲームの言語の形（日本語の世界では原文のまま）。
    """
    if labels is None:
        return False
    changed = False
    strangers = i18n.game_forms(STRANGER)
    kept = [label for label in labels if label not in strangers]
    if len(kept) != len(labels):
        labels[:] = kept
        changed = True
    if not has_label(labels, COMPANION):
        labels.append(i18n.game(COMPANION))
        changed = True
    return changed


def ids_of(value):
    """`npc_id_list` を id の文字列のリストにする。読めなければ空。"""
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [str(npc_id) for npc_id in value
            if isinstance(npc_id, (str, int)) and not isinstance(npc_id, bool) and str(npc_id).strip()]


def translate(text):
    """ゲームの訳の表に通す。表が引けなければ日本語のまま。"""
    module = sys.modules.get("scripts.languages")
    tr = getattr(module, "tr", None) if module is not None else None
    if not callable(tr):
        return text
    try:
        result = tr(text)
    except Exception:
        return text
    return result if isinstance(result, str) and result else text


def apply(ctx):
    from instantale_modloader import frames, npcs, ui

    write = ctx.logger(LOG_BASENAME)

    def rows_of(app, npc_id):
        """その人物の `relationship["player"]` の欄を全部。先頭が仲間かどうかを決める欄。

        決めるのは実行時の人物の欄で、名簿に居なければセーブの素データの欄。
        ゲームは締めの中で実行時の人物にだけ印を足し、素データへは次の保存で写すので、
        素データで決めるとゲームが足した回に一言と保存を重ねる。
        書くのは全部の欄（`npcs.set_affinity` と同じ置き場。世界の骨格には書かない）。
        """
        rows = [npcs.player_row(ui.character_of(app, npc_id))]
        for where, store in npcs.npc_stores(app):
            if "characters" in where.rsplit(".", 1)[-1] or "world_dict" in where:
                continue
            rows.append(npcs.player_row(store.get(npc_id) if isinstance(store, dict) else None))
        seen, unique = set(), []
        for row in rows:
            if row is not None and id(row) not in seen:
                seen.add(id(row))
                unique.append(row)
        return unique

    def promote(app, npc_id, party):
        """交流した1人を見て、仲間にしたら True。"""
        name = ui.character_name(app, npc_id)
        if npc_id not in party:
            write("{} ({}): 同行者ではない".format(name, npc_id))
            return False
        if npcs.is_dead(ui.character_of(app, npc_id)):
            write("{} ({}): 死んでいる".format(name, npc_id))
            return False
        affinity = npcs.affinity_of(app, npc_id)
        if affinity is None or affinity < THRESHOLD:
            write("{} ({}): 好感度 {} は {} 未満".format(name, npc_id, affinity, THRESHOLD))
            return False
        rows = rows_of(app, npc_id)
        main = labels_of(rows[0]) if rows else None
        if main is None:
            write("{} ({}): WARN 関係の印のリストが無い".format(name, npc_id))
            return False
        if has_label(main, COMPANION):
            write("{} ({}): 好感度 {}、もう仲間".format(name, npc_id, affinity))
            return False
        lists = [labels for labels in (labels_of(row) for row in rows) if labels is not None]
        before = list(main)
        changed = sum(1 for labels in lists if add_companion(labels))
        write("{} ({}): 好感度 {}、関係の印 {} -> {}（{} 欄）".format(
            name, npc_id, affinity, before, main, changed))
        app.add_text(translate(MESSAGE.format(name=name)))
        return True

    @ctx.wrap(RESOLVE + ".__init__", required=False)
    def resolve_init(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            setattr(self, IDS_ATTR, ids_of(frames.arg(args, kwargs, *IDS_ARG)))
        except Exception:
            ctx.log_exc("companion relationship: cannot keep npc_id_list")
        return result

    @ctx.wrap(RESOLVE + ".execute", required=False)
    def resolve_execute(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            app = getattr(self, "app", None) or ui.find_app()
            ids = frames.attr(self, IDS_ATTR, None)
            if app is None or not isinstance(ids, list):
                write("WARN 交流の相手を読めなかった（app {} / npc_id_list {}）".format(
                    app is not None, isinstance(ids, list)))
                return result
            party = set(str(member) for member in ui.party_member_ids(app))
            promoted = [npc_id for npc_id in ids if promote(app, npc_id, party)]
            if promoted:
                app.save_game()
                write("保存し直した（{} 人を仲間にした）".format(len(promoted)))
        except Exception:
            ctx.log_exc("companion relationship: cannot add the companion label")
        return result
