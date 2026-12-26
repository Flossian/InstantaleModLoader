# -*- coding: utf-8 -*-
r"""ライバル冒険者の設定画面。設定を役割ごとのタブに分け、ライバルの様子も見せる。

    python runtime/mods/354_rival_adventurer/tool.py

TECH.md §3.12 の契約で動く。ローダの設定画面（`tools/gui.py`）が `mod.json` の `"tool"` を見て
このファイルを別プロセスで開き、場所は環境変数で渡す。直接起動したときは自分で探す。

なぜ独自の画面か: 宣言の設定は 59 項目で、半分以上が文面。1行の入力欄に長い日本語を並べると読めず、
態度の4段の文が8項目にばらける（34件は既存の設定画面では使いづらい）。

| タブ | 中身 | 書く先 |
|---|---|---|
| 登場 / 張り合い / 勝負 / 対決 / 態度 / 声かけ / 文面 | 宣言の設定。文は複数行の欄に、使える変数と見本を添える | `settings/mod_settings.json`（`modtool.save_settings`） |
| 様子 | `state\rival_adventurer\` の控えを読んで並べる。控えを消すボタン | 読むだけ（消すときだけファイルを消す） |

**一括設定だけ。** MOD 本体がモジュールのグローバルしか読まないので、ワールド個別のタブは出さない。
項目の名前・型・既定値・上下限は `mod.json` の `"settings"` が唯一の出所（`modtool.decls`）。
"""
import os
import sys

MOD_DIR = os.path.dirname(os.path.abspath(__file__))

# 共有の土台（`tools/modtool.py`）を import できるようにする。
# `IML_ROOT` が指す先に `tools/` が無いこと（オフラインの検査）と、
# 環境変数の無い直接起動の両方があるので、3つ上も候補に入れる。
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # 見つかった最初の候補で止める（両方を先頭へ足すと、後の3つ上が IML_ROOT より先になる）
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import modtool  # noqa: E402

# 画面の文は MOD の表（`lang/<言語>.json`）で引く。言語は `main()` が決める（TECH.md §5.17）。
modtool.add_loader_path(_IML_ROOT, MOD_DIR)
from instantale_modloader import i18n  # noqa: E402

t = i18n.translator(__file__)

# 台帳の扱い（選び直し・並べ方）は本体と同じ `rivalry.py` を使う。道具は単独で起動されるので場所から読む。
import importlib.util as _importlib_util  # noqa: E402
_spec = _importlib_util.spec_from_file_location("rival_adventurer_rivalry", os.path.join(MOD_DIR, "rivalry.py"))
rivalry = _importlib_util.module_from_spec(_spec)
_spec.loader.exec_module(rivalry)

#: 控えのフォルダ（本体の `STATE_DIRNAME`）。
STATE_DIRNAME = "rival_adventurer"

#: タブごとの数の項目（宣言の入力欄をそのまま使う）と文の項目。
TABS = (
    (i18n.mark("登場"), ("RIVAL_AFTER_QUESTS", "RIVAL_CHANCE_PERCENT", "INTRO_USE_LLM"),
     ("INTRO_FALLBACK", "REASON_FALLBACK"),
     i18n.mark("依頼をいくつか片付けると、片付けるたびにライバルの抽選をする。\n"
               "当たったら、登場の語りと張り合う理由をLLMに1回書かせる（下の文型はLLMを使わないとき）。")),
    (i18n.mark("張り合い"), ("FAILURE_ENABLED", "SUCCESS_BASE_PERCENT", "SUCCESS_SLOPE_PERCENT",
                  "DUE_DAYS_MIN", "DUE_DAYS_MAX", "COOLDOWN_DAYS", "INJURY_DAYS",
                  "REACH_LEVELS", "URGENT_FIRST", "LEVEL_STEP", "LEVEL_MAX", "RUMOR_DAYS"), (),
     i18n.mark("ライバルは掲示板の依頼に狙いを付け、期限が来たら挑む。\n"
               "成功率はLvと難易度の差で決まり、10〜95%に収める。")),
    (i18n.mark("勝負"), ("CONTEST_ENABLED", "GUILD_BUTTON_ENABLED", "CONTEST_GOAL", "CONTEST_GAP_DAYS",
                  "CONTEST_CHANCE_MIN", "CONTEST_CHANCE_MAX", "CONTEST_STAKE_PERCENT", "CONTEST_USE_LLM"), (),
     i18n.mark("ギルドで会うと「依頼を先に〇件片付けた方の勝ち」と持ちかけてくる。\n"
               "ライバルは、主人公が依頼を1件片付けるか、日を過ごす（宿泊・街の移動など）たびに1回挑む。")),
    (i18n.mark("対決"), ("RIVAL_STOP_ENABLED", "RIVAL_STOP_WEIGHT", "RIVAL_REST_DAYS", "RIVAL_GROWS",
                  "RIVAL_HP_PERCENT", "RIVAL_PARTY_HP_PERCENT", "RIVAL_DAMAGE_PERCENT"), (),
     i18n.mark("主人公の罪が知れ渡って重なると、ライバルが止めに来る。1度目に負けると裁判、2度目の対決は1度目の勝ち負けによらず命懸けで、負ければゲームオーバー、勝てばライバルが死ぬ。\n"
               "罪は、罰金を納めるか刑期を務めると償ったことになり、数えなくなる。")),
    (i18n.mark("態度"), ("WINS_PER_STANCE", "CLEANUP_SOFTENS", "AFFINITY_PER_STANCE",
              "TALK_AFFINITY_CEILING"), (),
     i18n.mark("態度は「見下す→一目置く→認める→慕う」の4段で、上がるだけで下がらない。\n"
               "上がる機会は、狙われた依頼を先に片付けたとき・ライバルがしくじった依頼を片付けたとき・"
               "ライバルの好感度が上がったとき（同行してのクリアなど）・勝負に勝ったとき。")),
    (i18n.mark("声かけ"), ("APPROACH_CHANCE_PERCENT",),
     ("APPROACH_INTRO", "APPROACH_CALLED", "APPROACH_TAKEN", "APPROACH_LOST", "APPROACH_CLEANUP"),
     i18n.mark("ライバルの居る街のギルドに入ったとき、話の種があればライバルの方から声をかけてくる。\n"
               "話の種は、初対面・指名された・先を越した・先を越された・尻拭いされたの5つに、勝負の話と結果を加えたもので、1つにつき1回使う。\n"
               "下の文は、声をかけてきた用件として第一声のプロンプトに入る。")),
    (i18n.mark("文面"), (), ("TARGET_SUFFIX", "TARGET_ANNOUNCE", "TAKEN_ANNOUNCE", "FAILED_ANNOUNCE",
                  "WIN_ANNOUNCE", "CLEANUP_ANNOUNCE", "RIVAL_NOTE", "RIVAL_AIM_NOTE",
                  "RIVAL_AWAY_NOTE", "RUMOR_NOTE"),
     i18n.mark("画面に出す文と、会話の文脈に足す文（画面には出ない）。\n"
               "{braces}の中は差し込まれる値。")),
)
#: タブの一言の `{braces}` に入れる字（中括弧そのものを見せる。位置の埋め所 `{}` は表で引けない）。
BRACES = "{}"

#: 態度の表。`(段の名前, 会話に渡す文の設定, 段が上がったときの一文の設定)`。
STANCES = ((i18n.mark("0 見下す"), "STANCE_NOTE_0", None),
           (i18n.mark("1 一目置く"), "STANCE_NOTE_1", "STANCE_ANNOUNCE_1"),
           (i18n.mark("2 認める"), "STANCE_NOTE_2", "STANCE_ANNOUNCE_2"),
           (i18n.mark("3 慕う"), "STANCE_NOTE_3", "STANCE_ANNOUNCE_3"))

#: 見本に入れる仮の値。
SAMPLE = {"name": "リオ", "player": "主人公", "title": "古城の亡霊", "days": 12,
          "known": "「秩序の剣」の二つ名", "reason": "噂ばかり先行する新顔に格の違いを見せつけたい",
          "rival_wins": 2, "player_wins": 1}
#: 画面の言語ごとの見本の値（英語の `{known}` の形は本体の訳 `the epithet "…"` と同じ）。
#: `t.pick` で引き、無い言語は英語（TECH.md §5.17）。前の版は無い言語が `SAMPLE` だった。
SAMPLE_BY_LANG = {"ja": SAMPLE,
                  "en": {"name": "Rio", "player": "the hero", "title": "Ghost of the Old Castle", "days": 12,
                         "known": "the epithet \"Sword of Order\"",
                         "reason": "wanting to show a newcomer who rides on rumors what real skill looks like",
                         "rival_wins": 2, "player_wins": 1}}

STANCE_NAMES = (i18n.mark("見下す"), i18n.mark("一目置く"), i18n.mark("認める"), i18n.mark("慕う"))
OUTCOME_WORDS = {"rival": i18n.mark("ライバルが先に片付けた"), "player": i18n.mark("プレイヤーが先に片付けた"),
                 "failed": i18n.mark("ライバルがしくじった"), "cleanup": i18n.mark("しくじった後をプレイヤーが片付けた")}
TOPIC_WORDS = {"intro": i18n.mark("初対面"), "called": i18n.mark("指名された"), "taken": i18n.mark("先を越した"), "lost": i18n.mark("先を越された"),
               "cleanup": i18n.mark("尻拭いされた"), "beaten": i18n.mark("勝負に負けた"),
               "triumph": i18n.mark("勝負に勝った")}


def text_keys():
    """複数行の欄で扱う設定名（タブの文と態度の表）。"""
    keys = [key for _name, _numbers, texts, _blurb in TABS for key in texts]
    for _label, note, announce in STANCES:
        keys.append(note)
        if announce:
            keys.append(announce)
    return keys


def number_keys():
    return [key for _name, numbers, _texts, _blurb in TABS for key in numbers]


def sample_of(template):
    """文型に仮の値を入れた見本。鍵が足りなくても落とさない。"""
    class _Missing(dict):
        def __missing__(self, key):
            return "{" + key + "}"
    try:
        return str(template).format_map(_Missing(t.pick(SAMPLE_BY_LANG)))
    except (ValueError, IndexError, KeyError, AttributeError, TypeError):
        # 属性・添字つきの書き方（`{title.x}`・`{title[x]}`）は AttributeError / TypeError になる
        return t("（{ } の対応が崩れています）")


def one_line(text):
    """欄の中の改行を落とす（文型は1行の文。改行はそのままプロンプトに入ってしまう）。"""
    return "".join(str(text).splitlines()).strip()


# ---------------------------------------------------------------- 様子
#: 様子の欄で、LLM がまだ書いていない文の代わり。
NOT_WRITTEN = i18n.mark("（まだ書かれていない）")

#: 様子のタブのボタンと、その確認の題。
REDRAW_LABEL = i18n.mark("ライバルを選び直す")

#: 記録を消す前の確認（`{name}` は `modtool.RecordsPage` が記録の表示名で埋める）。
ERASE_QUESTION = i18n.mark("「{name}」の記録を消しますか？\nライバル・勝敗・隠している依頼がすべて最初に戻ります。\n"
                           "ゲームは閉じていますか？")


def word_of(table, key):
    """控えの鍵（`outcome`・`kind`）の画面の言い方。知らない鍵はそのまま出す。"""
    return t(table[key]) if key in table else key


def describe(bucket):
    """控え1つを読む用の文にする。"""
    if not isinstance(bucket, dict):
        return t("（読めませんでした）")
    people, former = rivalry.everyone(bucket), rivalry.former_of(bucket)
    declined = [npc_id for npc_id in rivalry.declined_of(bucket) if npc_id not in former]
    tail = t("\n選び直した人（二度と選ばない）: {count}人", count=len(declined)) if declined else ""
    if former:
        tail += t("\nライバルから外した人（態度と戦績は残っている）: {names}",
                  names=t("、").join(str(row["rival"].get("name")) for row in former.values()))
    if not people:
        if bucket.get("redraw"):
            return t("ライバルを選び直す。次にこの世界を読み込んだとき、別の冒険者を選ぶ。") + tail
        return t("ライバルはまだ現れていない。\n依頼を片付けるたびに抽選する（設定の「登場」）。") + tail
    lines = []
    for row in people:
        if lines:
            lines.append("")
        lines.extend(person_lines(row, bucket.get("next_day")))
    taken = bucket.get("taken") or {}
    lines.append("")
    lines.append(t("ライバルが片付けて掲示板から隠している依頼: {count}件", count=len(taken)))
    lines.extend(t("  依頼 {quest} 「{title}」（土地 {area}・{day}日目）", quest=qid, title=row.get("title"),
                   area=row.get("area"), day=row.get("day"))
                 for qid, row in taken.items() if isinstance(row, dict))
    return "\n".join(lines) + tail


def person_lines(bucket, next_day):
    """ライバル1人ぶんの行。`next_day` は次に狙いを付けてよい日（全員で共通）。"""
    lines, rival = [], bucket["rival"]
    stance = rival.get("stance") if isinstance(rival.get("stance"), int) else 0
    stance = max(0, min(len(STANCE_NAMES) - 1, stance))
    lines.append(t("ライバル: {name}（id {id}）  {day}日目に現れた",
                   name=rival.get("name"), id=rival.get("id"), day=rival.get("chosen_day")))
    lines.append(t("態度: {stance} {name}", stance=stance, name=t(STANCE_NAMES[stance])))
    lines.append(t("張り合う理由: {reason}", reason=rival.get("reason") or t(NOT_WRITTEN)))
    lines.append(t("登場の語り: {intro}{told}", intro=rival.get("intro") or t(NOT_WRITTEN),
                   told="" if rival.get("intro_told") else t("  ※まだ画面に出していない")))
    score = bucket.get("score") or {}
    lines.append(t("勝敗: ライバル {rival} / プレイヤー {player} / しくじり {failed}",
                   rival=score.get("rival", 0), player=score.get("player", 0), failed=score.get("failed", 0)))
    target = bucket.get("target")
    if isinstance(target, dict):
        lines.append(t("いまの狙い: 「{title}」（依頼 {quest}・土地 {area}）{set_day}日目に狙い、{due_day}日目に挑む",
                       title=target.get("title"), quest=target.get("quest"), area=target.get("area"),
                       set_day=target.get("set_day"), due_day=target.get("due_day")))
    else:
        lines.append(t("いまの狙い: なし") if next_day is None
                     else t("いまの狙い: なし（次に狙ってよい日: {day}）", day=next_day))
    if bucket.get("away_until") is not None:
        lines.append(t("休み: {day}日目まで", day=bucket.get("away_until")))
    failure = bucket.get("failure")
    if isinstance(failure, dict):
        lines.append(t("最後のしくじり: 「{title}」（{day}日目）{cleaned}",
                       title=failure.get("title"), day=failure.get("day"),
                       cleaned=t("  尻拭い済み") if failure.get("cleaned") else ""))
    contest = bucket.get("contest")
    record = bucket.get("record") or {}
    lines.append(t("勝負: プレイヤーの{win}勝{loss}敗", win=record.get("win", 0), loss=record.get("loss", 0)))
    if isinstance(contest, dict) and contest.get("state") == "on":
        lines.append(t("  いまの勝負: 先に{goal}件。プレイヤー {me} / ライバル {him}", goal=contest.get("goal"),
                       me=len(contest.get("player") or []), him=len(contest.get("rival") or [])))
    history = bucket.get("history") or []
    lines.append("")
    lines.append(t("最近の取り合い:"))
    lines.extend(t("  {day}日目 「{title}」 {outcome}", day=row.get("day"), title=row.get("title"),
                   outcome=word_of(OUTCOME_WORDS, row.get("outcome")))
                 for row in history if isinstance(row, dict))
    if not history:
        lines.append(t("  （まだ無い）"))
    topics = [row for row in bucket.get("topics") or [] if isinstance(row, dict)]
    lines.append("")
    lines.append(t("ギルドで声をかけるときの話の種: {topics}", topics=t("、").join(
        t("{kind}（「{title}」）", kind=word_of(TOPIC_WORDS, row.get("kind")), title=row.get("title"))
        if row.get("title") else word_of(TOPIC_WORDS, row.get("kind"))
        for row in topics) or t("（無し）")))
    return lines


# ---------------------------------------------------------------- 窓
def build_window(mod_dir=MOD_DIR):
    """窓を組んで返す（`mainloop()` は呼ばない。検査が中を数えるため）。"""
    import tkinter as tk
    from tkinter import messagebox, ttk

    win = modtool.SettingsWindow(mod_dir, geometry="1000x760", minsize=(860, 600))
    root, found = win.root, win.found
    missing = [key for key in set(text_keys()) | set(number_keys()) if key not in found]
    text_style = win.text_style(6, 4)

    notebook = ttk.Notebook(win.outer)
    notebook.pack(fill="both", expand=True)

    forms = []
    texts = {}

    def text_field(parent, row, key, label=None, height=2):
        """複数行の欄1つと、変数の説明・見本の行。2行ぶん使う。"""
        decl = found.get(key)
        ttk.Label(parent, text=label or (decl["label"][modtool.label_lang()] if decl else key)).grid(
            row=row, column=0, sticky="nw", padx=(0, 12), pady=(8, 0))
        if decl is None:
            ttk.Label(parent, text=t("（宣言がありません）"), style="Faint.TLabel").grid(
                row=row, column=1, sticky="w", pady=(8, 0))
            return
        box = tk.Text(parent, height=height, wrap="char", undo=True, **text_style)
        box.grid(row=row, column=1, sticky="ew", pady=(8, 0))
        sample = ttk.Label(parent, style="Faint.TLabel", wraplength=700, justify="left")
        sample.grid(row=row + 1, column=1, sticky="w")
        note = decl["note"][modtool.label_lang()]

        def refresh(_event=None):
            box.edit_modified(False)
            sample.configure(text=t("{note}\n見本: {sample}", note=note,
                                    sample=sample_of(one_line(box.get("1.0", "end")))))

        box.bind("<<Modified>>", refresh)
        texts[key] = (box, refresh)

    for name, numbers, text_list, blurb in TABS:
        page = ttk.Frame(notebook, padding=(4, 8, 4, 4))
        notebook.add(page, text=t(name))
        ttk.Label(page, text=t(blurb, braces=BRACES), style="Sub.TLabel", wraplength=920, justify="left").pack(
            anchor="w", pady=(0, 6))
        body = modtool.scrollable(page)
        body.columnconfigure(1, weight=1)
        row = 0
        if numbers:
            # 文の欄と同じ格子に置く（別の枠にすると左の見出しの幅が揃わない）。
            # `Form` は 0 行目から1項目2行ずつ使う。
            form = win.form(body, numbers)
            forms.append(form)
            row += 2 * len(form.vars)
        if name == "態度":
            ttk.Label(body, text=t("段ごとの文"), style="Group.TLabel").grid(
                row=row, column=0, columnspan=2, sticky="w", pady=(12, 0))
            row += 1
            for label, note_key, announce_key in STANCES:
                ttk.Label(body, text=t(label), style="Group.TLabel").grid(
                    row=row, column=0, columnspan=2, sticky="w", pady=(10, 0))
                row += 1
                text_field(body, row, note_key, t("会話に渡す文"), height=2)
                row += 2
                if announce_key:
                    text_field(body, row, announce_key, t("上がったときの一文"), height=1)
                    row += 2
        for key in text_list:
            text_field(body, row, key, height=3 if "NOTE" in key or "FALLBACK" in key else 2)
            row += 2

    # ---- 様子
    def redraw_state(records):
        _name, path = records.selected()
        if path is None:
            return
        bucket = modtool.read_json(path)
        if not isinstance(bucket, dict) or not isinstance(bucket.get("rival"), dict):
            messagebox.showinfo(t(REDRAW_LABEL), t("この記録には、まだライバルがいません。"), parent=root)
            return
        if len(rivalry.ids(bucket)) > 1:
            messagebox.showinfo(t(REDRAW_LABEL), t("ライバルが2人以上いるので、ゲームの中の「ライバルを選ぶ」で外したり加えたりしてください。"),
                                parent=root)
            return
        name = bucket["rival"].get("name") or t("今のライバル")
        if not messagebox.askyesno(
                t(REDRAW_LABEL),
                t("「{name}」をライバルから外し、次にこの世界を読み込んだときに別の冒険者を選びます。\n"
                  "{name}は二度と選びません。勝敗・態度・取り合いの記録は最初に戻ります。\n"
                  "ゲームは閉じていますか？", name=name), parent=root):
            return
        rivalry.decline_rival(bucket)
        if not modtool.write_json(_IML_ROOT, path, rivalry.order_bucket(bucket)):
            messagebox.showerror(t("書けませんでした"), path, parent=root)
        records.reload()

    # `erase_question` の `{name}` は `RecordsPage` が埋める（ここでは訳だけ引く）。
    records = modtool.RecordsPage(
        notebook, root, win.state_dir, STATE_DIRNAME,
        lambda path: describe(modtool.read_json(path)),
        title=t("様子"), note=t("「ライバルを選び直す」「記録を消す」はゲームを閉じてから使う"),
        empty=t("記録がまだありません。"),
        erase_question=t(ERASE_QUESTION),
        extra_buttons=[(t(REDRAW_LABEL), redraw_state)], style=text_style)
    records.reload()

    # ---- 値の出し入れ
    def everything():
        values = {}
        for form in forms:
            values.update(form.get())
        for key, (box, _refresh) in texts.items():
            # 欄に出した既定値の訳は既定値（原文）に戻す（`modtool.shown_default`）
            values[key] = modtool.stored_default(found[key], one_line(box.get("1.0", "end")), mod_dir)
        return values

    def set_values(values):
        for form in forms:
            form.set(dict((k, values[k]) for k in form.vars))
        for key, (box, refresh) in texts.items():
            box.delete("1.0", "end")
            box.insert("1.0", str(modtool.shown_default(found[key], values.get(key, ""), mod_dir)))
            refresh()

    win.finish(everything, set_values, missing=missing)
    return root


def main():
    modtool.use_game_language(MOD_DIR)
    build_window().mainloop()


if __name__ == "__main__":
    main()
