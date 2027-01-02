# -*- coding: utf-8 -*-
r"""主人公と仲間の衣装の手動の切り替え。絵の置き場と引き方はローダの `outfits`（TECH.md §3.3.46）が持つ。

- 選べる衣装は、人物のフォルダの `outfits\` に遊ぶ側が置いた絵（1枚で1着。ファイル名が衣装の名前）。
  同じ名前の `.txt` を置けば、その衣装の説明になる
- 選んだ衣装は `state\companion_outfits\<世界×主人公>.json` に `{人物のフォルダ名: 衣装の名前}` で残す。セーブには書かない
- 衣装を着ている間は、会話のプロンプトのその人物の紹介の後に、今の服装を1つ足す（`modnpc` の `notes`）。
  主人公の服装と衣装の説明は足さない。足すと返事が不自然になる（VERIFICATION.md §3.191）
- 選ぶ所は、仲間がステータスの画面（`window.py`）、主人公がキャラクターシート（`player.py`）
- ほかの MOD の服装（`413_` の戦闘服など）が先に答えている間は、そちらの絵が出る。プロンプトにも衣装を足さない
"""
import os

from instantale_modloader import expressions, i18n, modnpc, outfits, state as loader_state, ui

t = i18n.translator(__file__)

#: 主人公を指す id（ゲームの関係の表と同じ語）。
PLAYER = "player"
STATE_DIRNAME = "companion_outfits"
STORE_ATTR = "_instantale_companion_outfits"
#: 今の服装を足す会話。要約には足さない（服装が記憶に残る）。
TALKS = tuple(site for site in modnpc.CONVERSATION_SITES if site != "conversation_resolver")
#: ほかの MOD が足す人物像（`311_` ほか）にも服の説明があるので、それより後に置く。
NOTES_PRIORITY = 100
#: 会話のプロンプトに足す文（プロンプトの言語で引く）。2つ目の文が無いと、紹介に書かれた服を着たままと答える（VERIFICATION.md §3.191）。
NOTE = i18n.mark("【現在のあなたの服装】\n今は「{name}」を着ている。いつもの服は、今は着ていない。")


def folder_of(character):
    """人物の絵のフォルダ。絵が無ければ None。"""
    got = outfits.parse(expressions.portrait_path(character))
    return got[0] if got is not None else None


def person(app, npc_id):
    """`npc_id` の人物。`PLAYER` なら主人公。"""
    return getattr(app, "player", None) if npc_id == PLAYER else ui.character_of(app, npc_id)


def note(app, character, lang):
    """今着ている衣装を伝える文。衣装を着ていなければ空。"""
    name = outfits.costume_of(outfits.current(folder_of(character), app))
    return t(NOTE, _lang=lang, name=name) if name else ""


class Wardrobe(object):
    """選んだ衣装の控え。"""

    def __init__(self, ctx, owner, write):
        memory = loader_state.process_store(STORE_ATTR, {"worlds": None})
        memory["worlds"] = (memory["worlds"] or loader_state.WorldStore(ctx, STATE_DIRNAME)).rebind(ctx, write)
        self.worlds, self.write = memory["worlds"], write
        outfits.offer(owner, ctx, self.choice)
        outfits.follow(owner, ctx, write=write)
        modnpc.install(ctx, write=write)
        modnpc.register(owner, modnpc.ANY, notes=lambda info: note(info["app"], info["character"], info["lang"]),
                        sites=TALKS, priority=NOTES_PRIORITY, write=write)

    def choice(self, app, folder):
        """`outfits` への答え。この人物に選んである衣装。"""
        name = self.worlds.load(loader_state.playthrough_key(app)).get(os.path.basename(folder))
        return outfits.costume(name) if name else None

    def look(self, app, npc_id):
        """画面に出す衣装の欄の中身。衣装が1つも無い人物なら None。

        `names` は選べる衣装、`worn` は選んである衣装（いつもの服なら None）、`description` はその説明、`covered` はほかの MOD の服装が出ているか。
        """
        folder = folder_of(person(app, npc_id))
        names = outfits.costumes(folder)
        if not names:
            return None
        shown, chosen = outfits.current(folder, app), outfits.costume_of(self.choice(app, folder))
        worn = next((name for name in names if name.lower() == chosen.lower()), None) if chosen else None
        return {"names": names, "worn": worn, "description": outfits.description(folder, worn),
                "covered": shown is not None and outfits.costume_of(shown) is None}

    def wear(self, app, npc_id, name):
        """衣装を選び、見えている絵を替える。`name` が None ならいつもの服に戻す。"""
        folder = folder_of(person(app, npc_id))
        if folder is None:
            return
        who, key = os.path.basename(folder), loader_state.playthrough_key(app)
        with self.worlds.lock:
            bucket = self.worlds.load(key)
            if name is None:
                bucket.pop(who, None)
            else:
                bucket[who] = name
            self.worlds.save(key)
        self.write("outfit: {} -> {!r}".format(npc_id, name))
        outfits.paint(app)
