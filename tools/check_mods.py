# -*- coding: utf-8 -*-
"""mod の静的検査。ゲーム不要。注入する前に必ず通すこと。

    python tools/check_mods.py
    python tools/check_mods.py --only 404     名前に 404 を含む mod だけを見る

`python -m compileall` は**構文しか見ない**。
実際にゲームを落としたのはどれも構文としては正しいコードだった:

  * `@ctx.wrap("...InstantaleApp.process_choice")` が、コード移動の巻き添えで
    **別の関数（`snapshot()`）に付く**。`process_choice` が `snapshot` に
    差し替わり、ボタンを押すたびに
    `TypeError: snapshot() got an unexpected keyword argument 'function'`
  * `@ctx.wrap` が飾る関数の第1引数は `orig`、メソッド対象なら第2引数は `self`。
    ここがずれると引数が1つずつ食い違ったまま本体が呼ばれる

どちらも「デコレータの対象名」と「関数の引数の並び」を突き合わせれば静的に捕まる。
ソースが読めない環境では、こういう機械的な検査ほど効く。

同じ考えで、**宣言と実体のずれ**も注入前に捕まえる。

  * `mod.json` の `"entry"` が指すファイルが無い（mod が黙って読み込まれない）
  * `"api"` がこのローダで扱えない
  * `load_order.json` と実体の食い違い、`"after"` / `"before"` の循環
  * `"settings"` の宣言と、コード側の定数のずれ（**既定値が2箇所にある**ため）
  * 提供を受けた MOD の作者が `NOTICE` に載っていない（**配ると表示が欠けたまま
    再配布される**。MIT は著作権表示が複製に付いて回ることを要求する）
  * MOD どうしで名前がぶつかっている（ボタンの印・ウィジェットの属性・`state/` の
    フォルダ名。**例外は出ず、片方の機能が黙って効かなくなる**）
  * 名前のとおりに動かないゲームの旗（`in_shopping`）を条件に読んでいる
    （**店に寄った後、機能が黙って出なくなる**）
  * `sys.modules` を直に回している（**ほかのスレッドの import と重なったときだけ
    `RuntimeError` になり、そのフックや見張りが当たらない**）
  * `lang/*.json` の訳の表がソースの原文とずれている（抜け・不要・空の訳・埋め所の違い）か、
    翻訳関数に表で引けない形で渡している（印の無い定数・埋めた後やつないだ後の文・
    キーワードと埋め所の食い違い。本体は `i18n_extract.check_folder`。TECH.md §5.17）

探索と適用順の判定は**ローダ本体の `discover()` を呼ぶ**。
以前はここに同じ規則を書き写していたので、片方だけ直すと検査と実際の適用順がずれた。
"""

import ast
import io
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "runtime"))

import instantale_modloader as ml            # noqa: E402
from instantale_modloader import config as C  # noqa: E402

from instantale_modloader import i18n         # noqa: E402

import i18n_extract                           # noqa: E402
import modtool                                # noqa: E402
import mods_meta                              # noqa: E402

# 画面（標準出力）の文の訳。日本語の原文をキーに `tools/lang/<言語>.json` を引く（TECH.md §5.17）。
# 言語は `main()` が `modtool.use_game_language()` で決める。import しただけでは決めない（tests が import する）。
t = i18n.translator(__file__)

MODS_DIR = os.path.join(_ROOT, "runtime", "mods")
MANIFEST_NAME = "mod.json"
ORDER_NAME = "load_order.json"


def _target_of(call):
    """`ctx.wrap("mod:Cls.meth")` の対象文字列。定数でなければ None。"""
    if not call.args:
        return None
    first = call.args[0]
    return first.value if isinstance(first, ast.Constant) else None


def _decorators(node):
    """この関数に付いている ctx.wrap / ctx.patch を (種類, 対象) で返す。"""
    found = []
    for dec in node.decorator_list:
        if not isinstance(dec, ast.Call):
            continue
        func = dec.func
        if isinstance(func, ast.Attribute) and func.attr in ("wrap", "patch"):
            found.append((func.attr, _target_of(dec)))
    return found


# ゲームに埋まっている CPython の版。
# MOD はこのインタプリタの中で動くので、
# ここより新しい構文を書くと**注入した瞬間に SyntaxError で落ちる**。
# 手元の python は 3.13 しか無く、`compileall` は 3.13 として通してしまうため、
# パーサに版を指定して 3.11 以降の構文を弾く。
# 捕まるのは**構文だけ**。
# 3.11 以降で追加された標準ライブラリの関数を使った場合はここでは分からない（CI で実際に
# 3.10 を動かす方でしか捕まらない）。
GAME_PYTHON = (3, 10)


def _parse(path):
    """AST を返す。読めなければ `(None, 問題)`。"""
    source = None
    try:
        source = io.open(path, encoding="utf-8").read()
        return ast.parse(source, feature_version=GAME_PYTHON), None
    except SyntaxError as exc:
        # 手元の版では通るのに 3.10 では通らない、を見分けて言い分ける。
        # 「動いているのに怒られた」と受け取られると、この検査ごと無視されるため。
        if source is not None:
            try:
                ast.parse(source)
            except SyntaxError:
                pass
            else:
                return None, (path, "<file>",
                              t("ゲームの Python {major}.{minor} には無い構文: {message}",
                                major=GAME_PYTHON[0], minor=GAME_PYTHON[1], message=exc.msg))
        return None, (path, "<file>", "syntax error: {}".format(exc))
    except Exception as exc:
        return None, (path, "<file>", t("読めない: {error}", error=exc))


def check_file(path):
    problems = []
    tree, broken = _parse(path)
    if tree is None:
        return [broken]

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        args = [a.arg for a in node.args.args]
        for kind, target in _decorators(node):
            if target is None:
                continue                      # 動的な対象は検査しない
            if kind == "wrap":
                # 第1引数は必ず元の関数。
                # ここが違えば別の関数に付いている。
                if not args or args[0] != "orig":
                    problems.append((path, node.name,
                                     t("wrap({target!r}) の第1引数は 'orig' のはずが {args}",
                                       target=target, args=args[:3])))
                    continue
                # メソッドを包むなら第2引数は self。
                method = target.rsplit(":", 1)[-1]
                if "." in method and (len(args) < 2 or args[1] != "self"):
                    problems.append((path, node.name,
                                     t("wrap({target!r}) はメソッドなので (orig, self, ...) が要る。今は {args}",
                                       target=target, args=args[:3])))
    return problems


#: 名前のとおりに動かないゲームの旗と、代わりに見るもの。
#: 読むと条件が立ちっぱなしになり、機能が黙って出なくなる。
#: `in_shopping` は店を出ても下りず、セーブにも焼かれる（GAME.md §2.6 / §2.7）。
#: これを「忙しい」と読んで店に寄った後に黙る不具合を、5本が1本ずつ踏んだ。
UNTRUSTED_FLAGS = {
    "in_shopping": i18n.mark("店を出ても下りず、セーブにも焼かれる（GAME.md §2.6）。"
                             "忙しさは ui.BUSY_FLAGS、売買の窓は is_popup_window_opened で見る"),
}

#: 旗を条件にせず、下ろして戻すだけの行に付ける印（`330_` の保存の前後）。
FLAG_OK_MARK = "untrusted-flag-ok"


def check_flag_reads(path):
    """当てにならない旗を MOD が読んでいないか。

    捕まえるのは属性の読み（`app.in_shopping`）と、名前の文字列
    （`getattr(app, "in_shopping")`・旗の表への追加・表からの差し引き）。
    代入（`app.in_shopping = False`）は読みではないので通す。
    計測 MOD（`"debug": true`）は旗を記録するのが仕事なので、呼び出し側で外す。
    """
    tree, _problem = _parse(path)
    if tree is None:
        return []                 # 構文の問題は `check_file` が出す
    lines = io.open(path, encoding="utf-8").read().splitlines()
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            flag = node.attr
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            flag = node.value
        else:
            continue
        if flag not in UNTRUSTED_FLAGS:
            continue
        line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
        if FLAG_OK_MARK in line:
            continue
        problems.append((path, "line {}".format(node.lineno),
                         t("旗 {flag!r} を読んでいる。{reason}。下ろして戻すだけなら行に '# {mark}' を付ける",
                           flag=flag, reason=t(UNTRUSTED_FLAGS[flag]), mark=FLAG_OK_MARK)))
    return problems


def _is_sys_modules(node):
    """`sys.modules`（`import sys as _sys` の形も）を指す式か。"""
    return (isinstance(node, ast.Attribute) and node.attr == "modules"
            and isinstance(node.value, ast.Name) and node.value.id.lstrip("_") == "sys")


def check_module_scan(path):
    """`sys.modules` を直に回していないか（`patch.loaded_modules` を使う。TECH.md §2.3）。

    捕まえるのは `for` と内包表記で直に回す形と、`.items()` / `.values()` / `.keys()`。
    後ろの3つは `list()` で囲んでも、組を作る途中で割り込まれる。
    名前だけの写し `list(sys.modules)` と `sys.modules.copy()` は途中で割り込まれないので通す。
    """
    tree, _problem = _parse(path)
    if tree is None:
        return []
    lines = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)) and _is_sys_modules(node.iter):
            lines.add(node.iter.lineno)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr in ("items", "values", "keys") and _is_sys_modules(node.func.value)):
            lines.add(node.lineno)
    return [(path, "line {}".format(line),
             t("sys.modules を直に回している。ほかのスレッドの import と重なると RuntimeError になる。"
               "patch.loaded_modules() を使う（TECH.md §2.3）")) for line in sorted(lines)]


#: 選択肢の組み直しと押下。MOD は自分で包まず、ローダの窓口 `choices` に預ける（TECH.md §3.3.14）。
CHOICE_TARGETS = ("__main__:InstantaleApp.refresh_choice_buttons", "__main__:InstantaleApp.on_button_press")
#: 窓口の古い口。働きは v2.0.0 まで残るが、宣言型の口（offer / screens / claim）へ移す（TECH.md §3.9）。
OLDER_CHOICE_WAYS = ("presses", "trim")


def check_choice_ways(path):
    """選択肢の組み直し・押下を自分で包んでいないか、窓口の古い口を使っていないか。

    自分で包む MOD は、窓口が組んだボタンを外せず（`claim` でも残る）、塗り直しも2度走る。
    古い口（印で振り分ける `presses`、ほかの MOD のボタンまで絞る `trim`）は、印がロードで落ちた。
    捕まえるのは包みの対象の文字列（`ctx.wrap(...)` と、包む関数へ渡す文字列）、素の関数を
    `unwrap` で引く呼び出し、`choices.provide` の `presses=` / `trim=`。
    計測 MOD（`"debug": true`）は観察が仕事なので、呼び出し側で外す。
    """
    tree, _problem = _parse(path)
    if tree is None:
        return []
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value in CHOICE_TARGETS:
            problems.append((path, "line {}".format(node.lineno),
                             t("{target!r} を自分で包んでいる。ローダの窓口 choices.provide（offer / screens / claim。"
                               "ボタンを足さない合図なら after）に預ける（TECH.md §3.3.14）", target=node.value)))
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name == "unwrap" and any(
                    isinstance(sub, ast.Attribute) and sub.attr in ("refresh_choice_buttons", "on_button_press")
                    for arg in node.args for sub in ast.walk(arg)):
                problems.append((path, "line {}".format(node.lineno),
                                 t("素の組み直し・押下を unwrap で引いている。窓口 choices の宣言型の口"
                                   "（claim / offer）で組む（TECH.md §3.3.14）")))
            elif name == "provide" and isinstance(func, ast.Attribute) \
                    and isinstance(func.value, ast.Name) and func.value.id == "choices":
                for keyword in node.keywords:
                    if keyword.arg in OLDER_CHOICE_WAYS:
                        problems.append((path, "line {}".format(node.lineno),
                                         t("choices.provide の {way}= は古い口（v2.0.0 で外す）。"
                                           "ボタンは offer / screens / claim と choices.Choice の on_press で組む"
                                           "（TECH.md §3.3.14）", way=keyword.arg)))
    return problems


#: ローダの関所が1枚だけ包む対象と、代わりに使う窓口（TECH.md §3.3.21）。
#: MOD が自分で包むと、ゲームの更新で名前や引数が変わったときに直す所が MOD の数だけ増える。
GATE_TARGETS = {
    "__main__:InstantaleApp.load_game_new": "loads.on(owner, ctx, (loads.LOAD,), ...)",
    "__main__:InstantaleApp.start_game": "loads.on(owner, ctx, (loads.NEW_GAME,), ...)",
    "__main__:World.__init__": "loads.on(owner, ctx, (loads.WORLD,), ...)",
    "__main__:InstantaleApp.elapse_days": i18n.mark("durations.on_days(owner, ctx, ...)（日数を変えるなら claim_days）"),
    "__main__:MovePhaseManager.move_phase": "arrivals.on(owner, ctx, (arrivals.FACILITY,), ...)",
    "__main__:AreaMoveManager.execute": "arrivals.on(owner, ctx, (arrivals.AREA,), ...)",
    "__main__:InstantaleApp.save_game": "saving.on(owner, ctx, ...)",
    "scripts.llm.llm_manager_world_generate:random_quest_generator":
        i18n.mark("quest_generation.offer / on（引数を書き換える。TECH.md §3.3.30）"),
    "__main__:InstantaleApp.return_to_title": "loads.on(owner, ctx, (loads.TITLE,), ...)",
    "__main__:AreaMoveManager.__init__": "arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), ...)",
    "__main__:QuestRetireManager.execute": "quest_ends.on_retire(owner, ctx, ...)",
    "__main__:BattlePhaseManager.handle_battle_situation": "battles.on(owner, ctx, (battles.ACTION,), ...)",
    "__main__:ShoppingStartManagerRemake.set_item_from_world_data":
        "shopping.on(owner, ctx, (shopping.LAY,), ...)",
    "__main__:VacationStartManager.__init__": i18n.mark("stays.on(owner, ctx, (stays.START,), ...)（月数と部屋は stays が控える）"),
    "__main__:VacationRestManager.__init__": i18n.mark("stays.on(owner, ctx, (stays.REST,), ...)（月数と部屋は stays が控える）"),
    "__main__:VacationRestManager.execute": "stays.on(owner, ctx, (stays.REST,), ...)",
    "__main__:VacationEndManager.execute": "stays.on(owner, ctx, (stays.END,), ...)",
    "__main__:ConversationPhaseManager.conversation_continued": "talks.on(owner, ctx, (talks.TURN,), ...)",
    "__main__:ConversationInQuestPhase.conversation_continued":
        "talks.on(owner, ctx, (talks.TURN_IN_QUEST,), ...)",
    "scripts.hud.new_hud:InstanTaleHUD.update_button_texts": "hud.on(owner, ctx, (hud.BUTTONS,), ...)",
    "scripts.hud.new_hud:InstanTaleHUD.toggle_character_sheet_visibility": "hud.on(owner, ctx, (hud.SHEET,), ...)",
    "scripts.hud.new_hud:InstanTaleHUD.update_status_texts": "status_text.on(owner, ctx, ...)",
    "scripts.hud.new_hud:InventoryItem.change_inventory": "twin_windows.on(owner, ctx, (twin_windows.MOVE,), ...)",
    "__main__:InstantaleApp.close_shopping_window_process":
        "twin_windows.on(owner, ctx, (twin_windows.CLOSE,), ...)",
    "scripts.hud.new_hud:InstanTaleHUD.turnoff_window_visibility":
        "twin_windows.on(owner, ctx, (twin_windows.BACKDROP,), ...)",
    "__main__:InstantaleApp.generate_item_from_item_data": "items.on(owner, ctx, (items.FROM_ITEM_DATA,), ...)",
    "__main__:InstantaleApp.generate_item_from_dict": "items.on(owner, ctx, (items.FROM_DICT,), ...)",
    "__main__:InstantaleApp.generate_item_from_ready_made_data": "items.on(owner, ctx, (items.FROM_READY_MADE,), ...)",
    "scripts.items:Item.__init__": "items.on(owner, ctx, (items.BUILD,), ...)",
    "scripts.hud.new_hud:InstanTaleHUD.place_crafted_item": "items.on(owner, ctx, (items.PLACE_CRAFTED,), ...)",
    "scripts.llm.llm_manager:master_ai_item_generate": "items.on(owner, ctx, (items.MASTER_ITEM,), ...)",
    "__main__:InstantaleApp.toggle_center_inventory_window": "items.on(owner, ctx, (items.CENTER,), ...)",
    "__main__:DisplayTalkChoice.execute": i18n.mark("choices.listing() / View.listing（一覧の種類の印）"),
    "__main__:DisplayAdventurerTalkChoice.execute": i18n.mark("choices.listing() / View.listing（一覧の種類の印）"),
}
# 次の対象も窓口が包むが、窓口の前後の処理に載らない形の MOD（orig を止める・orig を呼び直す・引数を書き換える・
# ほかの MOD より先に効かせる）や、取込済の MOD（106・316・406）が自分で包んでいるので、ここには載せない。
# - `QuestEndManager.execute`（`quest_ends`）: 125 の評価の保ち方
# - `InstantaleApp.add_text`（`text_filters`）: 306 の行の後ろへの足し方
# - `BattleStartManager.__init__` / `start_battle`・`BattleEndManager` ほか2つの `end_phase`（`battles`）: 106・316
# - `BattlePhaseManager.resolve_battle_effect`（`battles.EFFECT`）: 342 の vfx の書き換え
# - `ShoppingStartManagerRemake.execute`（`shopping.ENTER`）: 331 の自分の建物での例外の握り
# - `VacationStartManager.execute`（`stays.START`）: 330・331 の自分の建物での例外の握り
# - `ConversationEndManager.execute` / `finish_conversation`（`talks`）: 125
# - `InstanTaleHUD.update_display_text`（`hud.TEXT`）: 118 の打ち切り
# - `InstantaleApp.toggle_twin_inventory_window`（`twin_windows.OPEN`）: 405 の検品
# - `ItemDetailBox.update_content`（`items.DETAIL`）: 109・410 の測り方の層
# - `llm_manager:conversation_starter`（`arrivals`）: 開発中の MOD の会話の始まり
# - 送信口の `send_request`（`llm.on_request`）: 406・153


def check_gate_targets(path):
    """ローダの関所が包む対象を、MOD が自分で包んでいないか。

    捕まえるのは対象の文字列そのもの（`ctx.wrap(...)` に渡す文字列・対象の定数）。
    計測 MOD（`"debug": true`）は観察が仕事なので、呼び出し側で外す。
    """
    tree, _problem = _parse(path)
    if tree is None:
        return []
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value in GATE_TARGETS:
            problems.append((path, "line {}".format(node.lineno),
                             t("{target!r} を自分で包んでいる。ローダの窓口 {window} に前後の処理を預ける"
                               "（TECH.md §3.3.21）", target=node.value, window=t(GATE_TARGETS[node.value]))))
    return problems


def _mod_files(name):
    """mod フォルダの中の .py を全て返す（入口 + 分割した中身）。

    ローダは入口しか呼ばないが、検査は**フォルダの中身を全部**見る。
    `@ctx.wrap` は入口以外のファイルにも書けるので、
    そこだけ検査から漏れるとこの検査の意味（デコレータの対象と引数の食い違いを注入前に捕まえる）が無くなる。
    `data/` のようなサブフォルダも辿る。
    """
    root = os.path.join(MODS_DIR, name)
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        found.extend(os.path.join(dirpath, f)
                     for f in sorted(filenames) if f.endswith(".py"))
    return found


def _mod_source(name):
    """mod フォルダの .py を全部つないだ文字列。読めないファイルは飛ばす。"""
    chunks = []
    for path in _mod_files(name):
        try:
            with io.open(path, encoding="utf-8") as fh:
                chunks.append(fh.read())
        except Exception:
            pass
    return "\n".join(chunks)


def _module_constants(path):
    """モジュール直下の `NAME = 定数` を `{名前: 値}` で返す。

    設定の宣言（`mod.json`）と実体（コードの定数）を突き合わせるために使う。
    リテラルとして読めない代入（式・関数呼び出し）は入れない
    ― そこは「宣言された既定値と比べられない」であって、間違いではない。
    """
    tree, _broken = _parse(path)
    if tree is None:
        return {}, set()
    values, names = {}, set()
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name):
                continue
            names.add(target.id)
            try:
                values[target.id] = ast.literal_eval(node.value)
            except Exception:
                pass
    return values, names


def check_manifest(name, manifest):
    """`mod.json` の中身を見る。

    フォルダ名も入口のファイル名も自由なので、**入口がどれかは
    mod.json だけが知っている**。
    ここが食い違うと mod が黙って読み込まれないので、注入前に静的に捕まえる。

    名乗り（name / description / version / author）は**仕様では任意**なので、
    欠けていても「問題」にはしない（外部の
    mod が任意の項目で検査に落ちるのは筋が通らない）。
    同梱 mod は全部揃えておきたいので、`--strict` のときだけ見落としとして数える。
    """
    problems, notes = [], []
    path = os.path.join(MODS_DIR, name, MANIFEST_NAME)
    try:
        data = json.load(io.open(path, encoding="utf-8"))
    except Exception as exc:
        return [(path, MANIFEST_NAME, t("読めない: {error}", error=exc))], []
    if not isinstance(data, dict):
        return [(path, MANIFEST_NAME, t("オブジェクトではない"))], []

    entry = data.get("entry")
    entry_path = os.path.join(MODS_DIR, name, entry) if entry else None
    if not entry:
        problems.append((path, MANIFEST_NAME, t('"entry" が無い')))
    elif not os.path.isfile(entry_path):
        problems.append((path, MANIFEST_NAME,
                         t('"entry" が指す {entry!r} が無い', entry=entry)))

    # 同梱の設定画面（§3.12）。`gui.py` は「設定…」を押した瞬間まで欠落に気付けない。
    tool = data.get("tool")
    if isinstance(tool, dict) and tool.get("entry"):
        tool_path = os.path.join(MODS_DIR, name, tool["entry"])
        if not os.path.isfile(tool_path):
            problems.append((path, MANIFEST_NAME,
                             t('"tool.entry" が指す {entry!r} が無い', entry=tool["entry"])))

    # 記録の置き場所（GUI の行の右クリック「state/ を開く」が開く先）。ローダは外へ出る宣言を黙って捨てるので、
    # 書いた意図と違って開けないことにここで気付く。名前の打ち間違いは、
    # 区切った各段が MOD のソースに文字列として在るかで見る（`("musics", "battle")` の形でも通る）。
    raw_state = data.get("state")
    if raw_state is not None:
        listed = [raw_state] if isinstance(raw_state, str) else raw_state
        if not isinstance(listed, list) or len(manifest.get("state") or []) != len(listed):
            problems.append((path, MANIFEST_NAME,
                             t('"state" は state/ の中の相対パスの並びで書く: {value!r}', value=raw_state)))
        source = _mod_source(name)
        for rel in manifest.get("state") or []:
            missing = [seg for seg in rel.split("/")
                       if '"{}"'.format(seg) not in source and "'{}'".format(seg) not in source]
            if missing:
                problems.append((path, MANIFEST_NAME,
                                 t('"state" の {rel!r} がソースに無い（{missing}）',
                                   rel=rel, missing=", ".join(missing))))

    # 記録の寿命（"save" は新しい主人公を始めたときに世界名だけの控えも退避する。TECH.md §3.11）。
    # ローダは読めない項目を黙って捨てるので、退避されないまま前の周回が渡ることにここで気付く。
    raw_lifetime = data.get("state_lifetime")
    if raw_lifetime is not None:
        if not isinstance(raw_lifetime, dict) \
                or len(manifest.get("state_lifetime") or {}) != len(raw_lifetime):
            problems.append((path, MANIFEST_NAME,
                             t('"state_lifetime" は {{"state のパス": "{kinds}"}} の形で書く: {value!r}',
                               kinds='" / "'.join(ml.STATE_LIFETIMES), value=raw_lifetime)))
        for rel in manifest.get("state_lifetime") or {}:
            if rel not in (manifest.get("state") or []):
                problems.append((path, MANIFEST_NAME,
                                 t('"state_lifetime" の {rel!r} が "state" に無い', rel=rel)))

    # ローダ API。
    # ここで撥ねられる mod は注入しても読み込まれない。
    verdict, reason = ml.api_status(manifest)
    if verdict:
        problems.append((path, MANIFEST_NAME,
                         t("{verdict}: {reason}（このローダは API {api}）",
                           verdict=verdict, reason=reason, api=ml.API)))
    if "api" not in data:
        notes.append((path, MANIFEST_NAME,
                      t('"api" が無い（{api} として扱う）', api=ml.DEFAULT_API)))

    # 表示用の項目。
    # 無くても動くので、報告はするが問題として数えない。
    for key in ("name", "description", "version", "author"):
        if not data.get(key):
            notes.append((path, MANIFEST_NAME, t("{key!r} が空（表示だけの項目）", key=key)))

    # 種別の名乗り（"kind"）。GUI の「種別」列がこれを読む。
    # 無いのは他の表示項目と同じく note（外部の mod が任意の項目で落ちない）。
    # **書いてあるのに語彙の外**は問題 ― ローダが無指定に均すので、
    # 書いた意図と違って「-」が出続けることになる。
    kind = data.get("kind")
    if kind is None:
        notes.append((path, MANIFEST_NAME,
                      t('"kind" が無い（種別の列に「-」が出る）')))
    elif str(kind).strip().lower() not in ml.KINDS:
        problems.append((path, MANIFEST_NAME,
                         t('"kind" が語彙に無い: {kind!r}（使えるのは {kinds}）',
                           kind=kind, kinds=" / ".join(ml.KINDS))))

    # 原文の言語（"source_lang"。TECH.md §5.17）。書くなら空でない文字列。
    # 文字列でない値は翻訳関数が黙って ja に戻すので、書いた意図と違う言語で表が引かれる。
    if "source_lang" in data:
        source = data.get("source_lang")
        if not isinstance(source, str) or not source.strip():
            problems.append((path, MANIFEST_NAME,
                             t('"source_lang" は言語コードの文字列にする: {value!r}', value=source)))

    # 依存の宣言が自分自身を指していないか（循環は discover() が見る）
    for key in ("after", "before", "conflicts"):
        for other in manifest.get(key) or []:
            if other == name:
                problems.append((path, MANIFEST_NAME,
                                 t('"{key}" が自分自身を指している', key=key)))

    # 文字列の中の制御文字。`"out\random.log"` のように `\` を1つで書くと、JSON は `\r` を復帰として
    # 黙って読み、設定画面の注記が崩れる（143 の注記で起きた）。改行（`\n`）は意図して使うので除く。
    for where, text in _strings_of(data):
        bad = sorted({repr(ch) for ch in text if ch in CONTROL_CHARS})
        if bad:
            problems.append((path, MANIFEST_NAME,
                             t("{where} に制御文字 {chars}（パスの \\ は \\\\ と書く）",
                               where=where, chars=", ".join(bad))))

    problems += check_settings(name, data, manifest, entry_path)
    return problems, notes


#: mod.json の文字列に紛れると表示が崩れる制御文字（改行は除く）。
CONTROL_CHARS = set(chr(code) for code in range(32)) - {"\n"}


def _strings_of(value, where=""):
    """入れ子の JSON の中の文字列を `(場所, 文字列)` で並べる。"""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _strings_of(item, "{}.{}".format(where, key) if where else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings_of(item, "{}[{}]".format(where, index))
    elif isinstance(value, str):
        yield where, value


def check_settings(name, raw, manifest, entry_path):
    """`"settings"` の宣言を見る。

    **既定値が2箇所に書かれている**のがこの検査の存在理由。
    実際に使われるのはコードの定数で、GUI が表示に使うのは `mod.json` の `"default"`（GUI は mod のコードを
    import しない決まりなので定数を読めない）。
    ずれると「GUI では既定 3 と出るのに実際は 5 で動く」という、
    最も気付きにくい形になる。
    """
    problems = []
    path = os.path.join(MODS_DIR, name, MANIFEST_NAME)
    declared_raw = raw.get("settings")
    if declared_raw is None:
        return problems
    if not isinstance(declared_raw, dict):
        return [(path, MANIFEST_NAME, t('"settings" がオブジェクトではない'))]

    decls = manifest.get("settings") or {}
    # normalize_decls が落とした宣言＝書き方が壊れているもの。
    for key in declared_raw:
        if key not in decls:
            problems.append((path, MANIFEST_NAME,
                             t('設定 {key!r} の宣言が読めない（type / values を確認）', key=key)))
            continue
        # 選択肢に無い値への表示名は均すときに落ちる＝画面には値の綴りのまま出る。
        for field in ("value_labels", "value_images"):
            labels = (declared_raw[key] or {}).get(field)
            if isinstance(labels, dict):
                known = set(str(v) for v in (decls[key]["values"] or []))
                for value in labels:
                    if str(value) not in known:
                        problems.append((path, MANIFEST_NAME,
                                         t('設定 {key!r} の {field} に選択肢に無い値 {value!r}',
                                           key=key, field=field, value=value)))
        # 例の画像は、大きい画像と `<名前>_small.png` の両方が要る。無い画像は設定画面に黙って出ない。
        missing = set()
        for value in decls[key].get("value_images") or {}:
            for lang in ("ja", "en"):
                missing.update(image for image in C.choice_images(decls[key], value, lang)
                               if not os.path.isfile(os.path.join(MODS_DIR, name, *image.split("/"))))
        for image in sorted(missing):
            problems.append((path, MANIFEST_NAME, t('設定 {key!r} の画像が無い: {image}', key=key, image=image)))

    if not entry_path or not os.path.isfile(entry_path):
        return problems      # 入口が無いことは既に報告済み

    constants, names = _module_constants(entry_path)
    for key, decl in decls.items():
        # 宣言した既定値そのものが自分の宣言を満たしているか
        # 理由の文は画面の言語で受ける（ログ用の原文は日本語のまま）
        ok, _value, why = C.coerce(decl, decl["default"], shown=True)
        if not ok:
            problems.append((path, MANIFEST_NAME,
                             t('設定 {key!r} の "default" が宣言に合わない（{why}）', key=key, why=why)))
        if key not in names:
            # ローダは「宣言だけあってコードに無い名前」を作らない。
            # つまりこの設定は GUI に出るが**何も効かない**。
            problems.append((path, MANIFEST_NAME,
                             t('設定 {key!r} に対応する定数が {file} に無い',
                               key=key, file=os.path.basename(entry_path))))
            continue
        if key in constants and constants[key] != decl["default"]:
            problems.append((path, MANIFEST_NAME,
                             t('設定 {key!r} の既定値がコードとずれている（コード {code!r} / mod.json {declared!r}）',
                               key=key, code=constants[key], declared=decl["default"])))
    return problems


def check_order(found):
    """`load_order.json` と実体、`after` / `before` の突き合わせ。

    判定そのものはローダの `discover()` が持っている（同じ規則を2箇所に書かない）。
    ここはその報告を検査の書式に移し替えるだけ。
    適用順は動作の前提なので、**宣言と実体のずれは黙って通さない**。
    """
    path = ml.order_path(MODS_DIR)
    name = os.path.basename(path)
    problems = [(path, name, line) for line in found["problems"]]
    # `notes` は「直すべきずれではない知らせ」（手元用の順序ファイルを使っている、
    # など）。
    # **問題として数えない** ― 数えると、未公開の MOD を手元で動かしている間ずっと赤が出ることになり、
    # 本当のずれが埋もれる。
    # `--strict` では呼び出し側が問題に格上げする。
    notes = [(path, name, line) for line in found.get("notes", [])]
    return problems, notes


#: 名前がぶつかると静かに壊れるもの。値の先頭で見分ける。
#:
#:   mod_          自前ボタンの印（`ui.MARK_PREFIX`）と LLM の `manager_name`
#:   _instantale   ウィジェットや `sys` に付ける属性
NAMESPACE_PREFIXES = ("mod_", "_instantale")

#: 値では見分けられないので**定数の名前**で拾うもの。
#: `state/` のフォルダ名は `"npc_profiles"` のような普通の語なので、
#: 値だけを見ても他の文字列と区別が付かない。
NAMESPACE_SUFFIXES = ("STATE_DIRNAME", "_DIRNAME")

#: 「この名前は自分のものではない」と `mod.json` で断る鍵。
SHARES_KEY = "shares"


def _module_names(path):
    """1ファイルのモジュール直下の文字列定数を `{値: [定数名, ...]}` で返す。

    見るのはモジュール直下だけ。
    関数の中で組み立てる名前（`404_` の読み取り先など）は追わない ―
    **見えるものだけを確かめる**のがこの検査の立場で、
    見えないものまで拾おうとすると誤検知でこの検査自体が信用されなくなる。
    """
    out = {}
    tree, _problem = _parse(path)
    if tree is None:
        return out
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not (isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            continue
        names = [target.id for target in node.targets if isinstance(target, ast.Name)]
        value = node.value.value
        wanted = value.startswith(NAMESPACE_PREFIXES) or any(
            n == NAMESPACE_SUFFIXES[0] or n.endswith(NAMESPACE_SUFFIXES[1])
            for n in names)
        if wanted and value:
            out.setdefault(value, []).extend(names)
    return out


def check_namespaces(found):
    """MOD どうしで名前がぶつかっていないか。

    ぶつかると**例外は出ない**。
    ボタンの印を共有すれば相手の `on_button_press` が自分のボタンを握り潰し、
    `state/` のフォルダ名を共有すれば2本が同じ控えを書き合う。
    どちらも「なぜか効かない」としてしか現れないので、静的に捕まえる。

    **共有そのものは禁じない。**
    他の MOD の控えを読む・相手が置いた印を見る、はこのローダの正しい繋がり方で
    （MOD どうしは import しない。TECH.md §3.2.3）、実際に4本がそうしている。
    区別するのは**断ってあるかどうか**だけ:

        "shares": ["npc_profiles"]      この名前は自分のものではない、の意思表示

    同じ名前を使う MOD のうち、断っていないものが**ちょうど1本**なら持ち主が
    決まっていて正常。0本（誰も名乗らない）と2本以上（取り合い）は問題。
    """
    installed = found["installed"]
    owners, users = {}, {}
    for name in installed:
        # ローダの `_manifest()` は知っている鍵だけを写すので、`shares` は
        # 素の `mod.json` から読む。
        declared = mods_meta.manifest(name, MODS_DIR).get(SHARES_KEY)
        declared = set(declared) if isinstance(declared, (list, tuple)) else set()
        for path in _mod_files(name):
            for value, consts in _module_names(path).items():
                users.setdefault(value, {})[name] = consts
                if value not in declared:
                    owners.setdefault(value, set()).add(name)

    problems, notes = [], []
    for value, mods in sorted(users.items()):
        if len(mods) < 2:
            continue
        holders = sorted(owners.get(value, ()))
        if len(holders) == 1:
            continue
        where = ", ".join(t("{mod}（{consts}）", mod=m, consts="/".join(sorted(set(c))))
                          for m, c in sorted(mods.items()))
        if not holders:
            message = t('名前 {value!r} を持つ MOD が居ない（{where}）。全部が "{key}" で断っている',
                        value=value, where=where, key=SHARES_KEY)
        else:
            message = t('名前 {value!r} を {count} 本が取り合っている（{where}）。持ち主以外は mod.json の "{key}" に書くこと',
                        value=value, count=len(holders), where=where, key=SHARES_KEY)
        entry = (os.path.join(MODS_DIR, holders[0] if holders else
                              sorted(mods)[0], MANIFEST_NAME),
                 MANIFEST_NAME, message)
        # 開発中の mod（9xx）が絡むものは note。理由は `main` の分岐と同じ。
        (notes if any(ml.is_wip(m) for m in mods) else problems).append(entry)
    return problems, notes


def check_notice(found):
    """提供を受けた MOD の作者が `NOTICE` に載っているか。

    `LICENSE` は MIT の原文で、著作権表示は「複製に付いて回る」ことを要求する。
    同梱物の一部が他者の著作物なら、その旨が配布物の中に無ければならない。
    `mod.json` の `author` は名乗りであって権利の表示ではないので、
    そこに書いてあることは根拠にならない。

    ここで見るのは**名前が NOTICE の本文に在るか**だけ。
    文面の良し悪しは機械では見られないが、
    「新しい提供者が増えたのに NOTICE を直し忘れた」は必ず捕まる
    ― 実際 `404_party_talk` が入ったとき、NOTICE は
    「同梱 MOD はすべて本プロジェクトの著作物」と言ったままだった。

    開発中の MOD（9xx）は配布物に入らないので見ない（TECH.md §2.6）。
    """
    path = os.path.join(_ROOT, "NOTICE")
    name = "NOTICE"
    try:
        with io.open(path, encoding="utf-8") as fh:
            body = fh.read()
    except OSError:
        return [(path, name, t("NOTICE が読めない"))], []

    shipped = [n for n in found["installed"] if not ml.is_wip(n)]
    rows = mods_meta.contributed(shipped, MODS_DIR)
    problems, notes = [], []
    # 雛形の見本の名前（`your name here`）を消し忘れたまま取り込むと、
    # `contributed()` がそれを作者として数えないので、
    # **提供なのに提供として現れない**。名前が要ることだけ知らせる。
    for name in shipped:
        data = mods_meta.manifest(name, MODS_DIR)
        left = [who for who in mods_meta.authors(data)
                if who in mods_meta.PLACEHOLDER_AUTHORS]
        if left:
            notes.append((os.path.join(MODS_DIR, name, "mod.json"), "mod.json",
                          t('"author" が雛形のまま（{names}）。誰の著作物かが決まらない',
                            names=", ".join(left))))
    for who in mods_meta.names_of(rows):
        if who in body:
            continue
        where = [folder for folder, names, _shared in rows if who in names]
        problems.append((path, name,
                         t('提供者 "{who}" が NOTICE に載っていない（{folders}）。'
                           "同梱物の一部が他者の著作物であることは"
                           "配布物の中に書いてあること", who=who, folders=", ".join(where))))
    return problems, notes


def check_lang(folder):
    """MOD（かローダ）の `lang/*.json` をソースの原文と突き合わせる。表が無ければ何も見ない。

    JSON として読める・平らな str → str・ソースに無いキーが無い・ソースのキーが抜けていない・
    空の訳が無い・原文と訳で埋め所（`{name}`）の集合が同じ。
    翻訳関数の呼び方（印の無い定数・埋めた後やつないだ後の文・キーワードと埋め所の食い違い・
    位置で埋める `{}`・`_ctx` の食い違い）も、表のある MOD では同じく問題に数える。
    本体は `tools/i18n_extract.py` の `check_folder`（抽出の道具と同じ判定。TECH.md §5.17）。
    """
    return i18n_extract.check_folder(folder)


def _only(argv):
    """`--only <文字列>` / `--only=<文字列>`。フォルダ名の部分一致。

    提供を受けた1本を見るときに、87本ぶんの出力を読まずに済ませるためのもの。
    **全体の検査（並び・NOTICE・名前の取り合い）は同時に外れる** ―
    どれも「他の mod との関係」を見るもので、1本だけ見ても答えが出ないため。
    """
    for n, arg in enumerate(argv):
        if arg.startswith("--only="):
            return arg.split("=", 1)[1]
        if arg == "--only" and n + 1 < len(argv):
            return argv[n + 1]
    return None


def main():
    # 画面の言語を決める（IML_LANG → ゲームの config.json → ja）。import しただけでは決めない
    modtool.use_game_language(root=_ROOT)
    strict = "--strict" in sys.argv
    only = _only(sys.argv[1:])
    # デバッグモードの設定に関わらず、入っている mod を全部見る。
    # 切っている間だけ計測 mod の `after` が誰にも確かめられない、
    # という穴を作らないため。
    found = ml.discover(MODS_DIR, debug=True)
    # `local/` の mod は検査しない（TECH.md §2.6）。
    # 配布物にも CI にも入らないもので、この検査が見ているのは
    # 「配る形になっているか」だから、当てる意味が無い。
    # `installed` から先に落とすので、以降の全体検査（NOTICE・名前空間・順序）
    # にも現れない。
    local = found.get("local") or set()
    if local:
        found = dict(found, installed=[n for n in found["installed"]
                                       if n not in local])
    mods = found["installed"]
    if only:
        mods = [name for name in mods if only in name]
        if not mods:
            print(t("--only {value!r} に当たる mod が無い。", value=only))
            return 1

    problems, notes = [], []
    for name in mods:
        mod_problems, mod_notes = check_manifest(name, found["manifests"][name])
        probe = bool((found["manifests"][name] or {}).get("debug"))
        for path in _mod_files(name):
            mod_problems += check_file(path)
            mod_problems += check_module_scan(path)
            if not probe:
                mod_problems += check_flag_reads(path)
                # 選択肢を自分で包む・古い口を使うのは note（`--strict` の CI では問題に数える）
                mod_notes += check_choice_ways(path)
                # ローダの関所が包む対象を自分で包むのも同じ扱い
                mod_notes += check_gate_targets(path)
        mod_problems += check_lang(os.path.join(MODS_DIR, name))
        # 開発中の mod（9xx。TECH.md §2.6）は**見るが、赤にはしない**。
        # 配布物にも `load_order.json` にも入らないものなので、
        # 書きかけの一本で CI が止まると、リリースする側の検査が使えなくなる。
        # 検査そのものを飛ばさないのは、直しどきに手掛かりが無くなるため ―
        # `note` として出す。
        # `--strict` は今までどおり note も問題に格上げする。
        if ml.is_wip(name):
            notes += mod_problems + mod_notes
        else:
            problems += mod_problems
            notes += mod_notes
    if not only:
        # ローダ本体も旗を読まない。`ui.BUSY_FLAGS` に入っていた頃は、
        # 表を写した MOD が静的には何も読まずに踏んでいた（309_）。
        loader_dir = os.path.dirname(os.path.abspath(ml.__file__))
        for filename in sorted(os.listdir(loader_dir)):
            if filename.endswith(".py"):
                problems += check_flag_reads(os.path.join(loader_dir, filename))
                problems += check_module_scan(os.path.join(loader_dir, filename))
        # ローダ自身の訳の表（`runtime/instantale_modloader/lang/`）
        problems += check_lang(loader_dir)
        # ここから下は**全体を見る検査**。`--only` のときは走らせない
        # （1本だけ見ても答えが出ない。`_only` の説明を参照）。
        for check in (check_order, check_notice, check_namespaces):
            got_problems, got_notes = check(found)
            problems += got_problems
            notes += got_notes

    if strict:
        problems += notes
        notes = []

    def show(entries, head):
        for path, func, message in entries:
            # フォルダ名を残す。
            # ファイル名だけだと、どの mod の話か分からなくなる。
            label = os.path.relpath(path, MODS_DIR).replace(os.sep, "/")
            print("{} {} :: {}\n    {}".format(head, label, func, message))

    show(problems, "MISMATCH")
    show(notes, "note    ")
    print("checked {} mod(s){}; problems: {}{}".format(
        len(mods), t("（--only {value}。全体の検査は外れている）", value=only) if only else "",
        len(problems),
        "; notes: {}".format(len(notes)) if notes else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
