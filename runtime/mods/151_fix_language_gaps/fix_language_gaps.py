# -*- coding: utf-8 -*-
"""修正: 英語表示で闘技場が止まらず、ゲームが訳し漏らした文も英語で出る。

## 原因

1. 言語別のプロンプトのモジュールに、ゲームが呼ぶ関数が3つ無い（GAME.md §2.12.3）。
   英語表示のゲームは `scripts.llm.english.llm_manager` の `colosseum_enemy_generator`（試合の申し込み）・
   `colosseum_battle_summarizer`（勝った試合の締め）・`russian_roulette_dealer`（ロシアンルーレットの主の台詞）を呼び、
   `AttributeError` で止まった。繁体字のモジュールにも同じ3つが無い。
2. ゲームの訳の表（`scripts.languages`）に英語の行が無い文がある（GAME.md §2.29.1）。
   ゲームのロシア語版は、同じ文を `scripts.russian_text` の `EXTRA_TRANSLATIONS` / `EXTRA_PATTERNS` で補っている。
   英語表示では闘技場の受付・賭け事の画面・宿の部屋の名前などが日本語のまま出た。
3. 正規表現の表で、前の行に隠れて届かない行がある（GAME.md §2.29.1）。
   `14日前-7日前` が `(.+)日前` に当たって `14日前-7 days ago` になった。

## 直し方

1. 欠けた関数を、言語別のモジュールにだけ足す（ローダの `patch(create=True)`。ゲームが持つ版では何もしない）。
   中身は日本語用の同じ関数を呼ぶ。呼んでいる間だけ、日本語用のモジュールの送信関数（英語表示では None）に
   その言語のモジュールの送信関数を貸す（ローダの `llm.lend_senders`）。ゲームのロシア語版が英語のプロンプトを
   使い回すのと同じ形で、リクエストには出力の言語の指示（`llm.add_language_rule`）を足す。
   日本語用の関数は呼ぶたびに名前で引くので、日本語用を包んだ MOD（`334_` など）の包みもそのまま効く。
   本文は日本語用の関数が組むので、ローダの窓口にはこのリクエストが日本語の頼み（`req.lang` は `ja`、送り口の言語
   `req.send_lang` はその言語）として届き、ほかの MOD は日本語の目印で探して日本語の文を足す。
2. `scripts.languages:tr` を包み、ゲームの表に無い文を `TEXTS` / `PATTERNS` で訳す。
   通常の文はゲームの完全一致の表に無いときだけ、正規表現はゲームの表のどの行も当たらなかったときだけ使う。
   訳はゲームのロシア語版の補いの範囲から、英語表示で日本語のまま出ていたものを選んだ。
   表に行の無い言語（繁体字など）は英語の訳を使う（`FALLBACK_LANGUAGE`。TECH.md §5.17 の落とし先と同じ）。
3. 前の行に隠れた行は、文がその行に合えばその行の訳を先に返す（`PREFERRED_GAME_ROWS`）。
   ゲームの行の訳を使うので、英語以外の言語にも効く。
4. 正規表現の表に、数字の所を `(\\d+)` と二重に逃がして書いた行がある（宿の主の指示文の宿泊の行。GAME.md §2.29.1）。
   この行は数字に当たらず、英語表示の会話にも宿泊の決まりが日本語のまま届いた。
   どの行も当たらなかった文は、二重の逃がしを1つに直したゲームの行で訳す（`escaped_rows`。ゲームの行の訳を使う）。
5. ゲームは宿泊の休養の記録と、宿の主の宿泊の記録を、訳の表に通さず日本語で人生の記録に書く（GAME.md §2.17）。
   英語の世界にも `〈生活の記憶〉…しばらく休暇をとり、回復につとめた。` が入った。ほかの活動の記録は訳の表を通る。
   宿泊の始まりと休養の後（ローダの窓口 `stays`）に、主人公と宿の主の記録に増えた行を `LIFE_RECORDS` で世界の言語へ訳す。
"""
import re
import sys
import threading

from instantale_modloader import i18n
from instantale_modloader import llm
from instantale_modloader import patch
from instantale_modloader import stays
from instantale_modloader import ui

OWNER = "151_fix_language_gaps"
LOG_BASENAME = "language_gaps.log"

# ------------------------------------------------------------ 1. 言語別のモジュールに欠けた関数
BASE_MANAGER = "scripts.llm.llm_manager"
MANAGER_PART = "llm_manager"
#: 言語別のモジュールに無く、ゲームが呼ぶ関数（GAME.md §2.12.3）。
MISSING_MANAGERS = ("colosseum_enemy_generator", "colosseum_battle_summarizer", "russian_roulette_dealer")
#: 足した関数を呼んでいるスレッドの深さ。言語の指示はこの間に出たリクエストにだけ足す。
#: 関数の名前とリクエストの名前は同じとは限らない（`colosseum_battle_summarizer` は `guard_battle_summarizer`
#: の名前で送る。VERIFICATION.md §3.151）。
_CALLING = threading.local()


def calling(_manager_name=None):
    """今のスレッドが足した関数の中なら真（`llm.on_request` の `managers`）。"""
    return getattr(_CALLING, "depth", 0) > 0


def make_manager(lang, module_name, name, write):
    """言語 `lang` のモジュール `module_name` に足す、関数 `name` の代わり。

    日本語用の同じ関数を、その言語の送信関数を借りて走らせる（`llm.lend_senders`）。
    """
    def manager(*args, **kwargs):
        base = sys.modules.get(BASE_MANAGER)
        func = getattr(base, name, None) if base is not None else None
        if sys.modules.get(module_name) is None or not callable(func):
            raise AttributeError("module {!r} has no attribute {!r}".format(module_name, name))
        _CALLING.depth = getattr(_CALLING, "depth", 0) + 1
        try:
            with llm.lend_senders(MANAGER_PART, lang):
                result = func(*args, **kwargs)
        finally:
            _CALLING.depth -= 1
        write("{} ran through the Japanese prompt for {}".format(name, module_name))
        return result
    manager.__name__ = manager.__qualname__ = name
    return manager


def add_language_rule(req):
    """足した関数の中で出たリクエストに、出力の言語の指示を足す（`llm.on_request` の `fn`）。

    日本語用の送信関数を通る（日本語表示の）リクエストには何もしない。
    足す言語は LLM に書かせる言語（`llm.output_language()`。ru 表示ではロシア語。ゲームの送信関数も同じ向きの指示を足す）。
    """
    if req.send_lang == llm.BASE_PROMPT_LANGUAGE:
        return None
    return llm.add_language_rule(req.message)


def install_managers(ctx, write):
    base = patch.await_module(BASE_MANAGER, *MISSING_MANAGERS)
    if base is None:
        return          # 来たらローダが当て直す
    for lang, package in llm.PROMPT_PACKAGES.items():
        module_name = "{}.{}".format(package, MANAGER_PART)
        if sys.modules.get(module_name) is None:
            continue    # その言語のモジュールは読み込まれていない（使われていない）
        for name in MISSING_MANAGERS:
            ctx.patch("{}:{}".format(module_name, name), create=True, required=False)(
                make_manager(lang, module_name, name, write))
    llm.on_request(OWNER, ctx, add_language_rule, managers=calling, write=write)


# ------------------------------------------------------------ 2・3. ゲームの訳の表の抜けと隠れた行
LANGUAGES_MODULE = "scripts.languages"
TR_TARGET = "scripts.languages:tr"
TEXT_TABLE = "translate_dict"
PATTERN_TABLE = "pattern_dict"
SOURCE_LANGUAGE = "ja"
#: 訳の表（`TEXTS` / `PATTERNS` / `LIFE_RECORDS`）に行の無い言語が使う訳（TECH.md §5.17 の落とし先と同じ）。
FALLBACK_LANGUAGE = "en"

#: ゲームの完全一致の表に無い文の訳（言語コード → 文）。
TEXTS = {
    "申し込む": {"en": "Sign Up"},
    "APIキーを入力": {"en": "Enter API key"},
    "必ず日本語で、以下のjsonスキーマに準拠した構造で出力すること": {
        "en": "Always respond in English, following the JSON schema below. "
              "Do not translate keys, enum values or other machine-readable values; keep image prompts in English."},
    "  - プレイヤーの最後の発言が雇用意思の喪失を意味するもの('やっぱやめます', '一旦考えさせてくれ'等)であった場合: "
    "rejected_responseとして返答を記述。\n": {
        "en": "  - If the player's last remark means they no longer want to hire (e.g. 'Never mind', "
              "'Let me think it over'): write the reply as rejected_response.\n"},
    "  - 試合について聞かれたとき: casual_responseとしてふさわしい返答を記述。この場では受理せず、受付で申込をすれば出場できることを伝える。"
    "質問応答のための知識: [申込をすればすぐに試合が始まる, 装備は自由, 報酬は勝者のみ客の賭け金から分配される]\n": {
        "en": "  - When asked about matches: write a fitting reply as casual_response. Do not accept an entry here; "
              "tell them they can fight once they sign up at the reception desk. Knowledge for answering questions: "
              "[the match starts as soon as you sign up, any equipment is allowed, "
              "only the winner gets a share of the spectators' bets as the reward]\n"},
    "APIキー入力済みのプロバイダが存在しません。": {"en": "No provider has an API key entered."},
    "GM: またね。": {"en": "GM: See you."},
    "GM: デモのプレイ時間である10分が経過しました。": {"en": "GM: The 10-minute demo play time is over."},
    "このクエストは既に攻略済みだ。": {"en": "This quest has already been completed."},
    "もう一度": {"en": "Again"},
    "やろう": {"en": "Let's Play"},
    "カチッ。": {"en": "Click."},
    "クエストを探す": {"en": "Look for Quests"},
    "クラウド プロバイダ: ": {"en": "Cloud Provider: "},
    "クラウドLLMの利用にはサブスクリプション契約が必要です。": {"en": "A subscription is required to use the cloud LLM."},
    "ディーラー: お前の負けだ。": {"en": "Dealer: \"You lose.\""},
    "ディーラー: チッ...持っていけ。": {"en": "Dealer: \"Tch... Take it.\""},
    "ディーラー: ハイ&ローだ。やるか？": {"en": "Dealer: \"High & Low. Want to play?\""},
    "ディーラー: 参加費は10G、賞金は2Gから始まって当てるたびに倍々。同じ数字なら引き直し。降りて賞金を受け取るのはいつでも自由だ。": {
        "en": "Dealer: \"The entry fee is 10G. The prize starts at 2G and doubles with every correct call. "
              "If the numbers match, we draw again. You can drop out and take the prize any time.\""},
    "ドォン......": {"en": "BANG......"},
    "ハイ": {"en": "High"},
    "ロー": {"en": "Low"},
    "ハイ&ロー": {"en": "High & Low"},
    "モデルを削除しました": {"en": "Model deleted"},
    "リボルバーに実弾が1発込められ、シリンダーが回された。": {
        "en": "A single live round was loaded into the revolver, and the cylinder was spun."},
    "ルール説明を": {"en": "Explain the Rules"},
    "ロシアンルーレット": {"en": "Russian Roulette"},
    "乞食の記録": {"en": "Begging Record"},
    "使い込まれたカードテーブルで、ディーラーが暇そうにカードを切っている。": {
        "en": "At a well-worn card table, a bored dealer is shuffling cards."},
    "個室": {"en": "Private Room"},
    "先攻はあなただ。": {"en": "You go first."},
    "出番だ。": {"en": "Your turn."},
    "労働の記録": {"en": "Work Record"},
    "勝負は始まらなかった。": {"en": "The game never started."},
    "卓の向こうに座る者はいない。": {"en": "No one is sitting across the table."},
    "卓を立つ": {"en": "Leave the Table"},
    "受付: おめでとう！": {"en": "Receptionist: \"Congratulations!\""},
    "受付: はっ！臆病者が。さっさと失せろ！": {"en": "Receptionist: \"Hah! Coward. Get lost!\""},
    "受付: 試合に出たいのか？誰でも歓迎だ。装備は持ち込み自由、対戦相手の組み合わせはランダム。報酬は客の賭け具合で決まる。"
    "それでいいなら申込書にサインしな。": {
        "en": "Receptionist: \"Want to fight? Anyone is welcome. Bring any equipment you like; opponents are drawn "
              "at random. The reward depends on how the crowd bets. If that suits you, sign the entry form.\""},
    "売却できない...": {"en": "You can't sell this..."},
    "引き金を引く": {"en": "Pull the Trigger"},
    "戦闘の要約": {"en": "Battle Summary"},
    "新しい依頼が見つかった。": {"en": "A new quest was found."},
    "服役の記録": {"en": "Prison Record"},
    "気づけば卓の向こうに相手の姿はなかった。賭け金を回収した。": {
        "en": "Before you knew it, your opponent was gone from across the table. You took back your stake."},
    "犬小屋": {"en": "Doghouse"},
    "現在サーバーと接続中です。通信状況を確認するか、しばらくしてからもう一度お試しください。": {
        "en": "Connecting to the server. Check your connection, or try again in a little while."},
    "生活の記憶": {"en": "Life Memories"},
    "簡易寝台": {"en": "Simple Bed"},
    "終わる": {"en": "Finish"},
    "経緯": {"en": "Background"},
    "続ける": {"en": "Continue"},
    "解約する": {"en": "Cancel Subscription"},
    "試合への申し込みを済ませた...": {"en": "You signed up for the match..."},
    "賭場での出来事": {"en": "Events at the Gambling Den"},
    "購入できない...": {"en": "You can't buy this..."},
    "金がない...": {"en": "No money..."},
    "銃口をこめかみに当て、引き金を引いた。": {"en": "You pressed the muzzle to your temple and pulled the trigger."},
    "闘技場試合の要約": {"en": "Colosseum Match Summary"},
    "降りる": {"en": "Fold"},
    "駄目だ。": {"en": "No good."},
    "高級個室": {"en": "Luxury Room"},
    # 選択肢が8枠を超えたときのページ送りの枠（GAME.md §2.2。戻る側の `戻る` はゲームの表に在る）
    "次": {"en": "Next"},
    # 敵の手番の審判の指示文に埋める陣営の語（`referee_npc`。英語の文は `who belongs to the player's …`）
    "味方陣営": {"en": "allies"},
    "敵側": {"en": "enemies"},
}

#: ゲームの正規表現の表のどの行も当たらなかった文の訳（上から順に試す）。
PATTERNS = (
    (r"残り時間: (\d+)秒", {"en": r"Time left: \1 seconds"}),
    (r"報酬:90ゴールド\n期間:(\d+)ヵ月\n労働内容は不明。", {"en": r"Reward: 90 gold\nDuration: \1 months\nWork details unknown."}),
    (r"報酬として(\d+)Gを貰った。", {"en": r"You received \1G as a reward."}),
    (r"ディーラー: 次のカードは......\n「(.+)」だ。同じ数字なので引き直しだ。",
     {"en": r'Dealer: "The next card is......\n\1. Same number, so we draw again."'}),
    (r"ディーラー: (?:最初|次)のカードは......\n「(.+)」だ。", {"en": r'Dealer: "The card is......\n\1."'}),
    (r"ディーラー: 賞金は(\d+)Gだ。", {"en": r'Dealer: "The prize is \1G."'}),
    (r"(\d+)Gを受け取った。", {"en": r"You received \1G."}),
    (r"(\d+)G受け取る", {"en": r"Take \1G"}),
    (r"(.+)は銃口をこめかみに当て、引き金を引いた。", {"en": r"\1 pressed the muzzle to their temple and pulled the trigger."}),
    (r"(.+)は銃を卓に置いた。降参だ。", {"en": r"\1 set the gun down on the table and gave up."}),
    (r"(.+)は椅子から崩れ落ちた。", {"en": r"\1 slumped out of the chair."}),
    (r"(\d+)Gを卓に置いた。", {"en": r"You put \1G on the table."}),
    (r"<賭け事>(.+)とのロシアンルーレットで降参し、全財産(\d+)Gを失った。",
     {"en": r"<Gambling>You gave up at Russian Roulette against \1 and lost everything you had, \2G."}),
    (r"<賭け事>ハイ&ローで遊び、(\d+)Gを稼いだ。", {"en": r"<Gambling>You played High & Low and earned \1G."}),
    (r"<賭け事>ハイ&ローで遊び、(-?\d+)Gを失った。", {"en": r"<Gambling>You played High & Low and lost \1G."}),
    (r"<賭け事>(.+)とロシアンルーレットで対決し、生き残って(\d+)Gを手に入れた。(.+)は死んだ。",
     {"en": r"<Gambling>You faced \1 at Russian Roulette, survived, and won \2G. \3 died."}),
    (r"<賭け事>(.+)とロシアンルーレットで対決し、(.+)が降参して(\d+)Gを手に入れた。",
     {"en": r"<Gambling>You faced \1 at Russian Roulette; \2 gave up, and you won \3G."}),
    (r"(.+)とロシアンルーレットで対決したが、最後の一発を前に降参し、(\d+)Gを支払った。",
     {"en": r"You faced \1 at Russian Roulette but gave up before the last shot and paid \2G."}),
    (r"(.+)とロシアンルーレットで対決し、相手が降参して(\d+)Gを手に入れた。",
     {"en": r"You faced \1 at Russian Roulette; your opponent gave up, and you won \2G."}),
    (r"全財産\((\d+)G\)を賭ける", {"en": r"Bet Everything (\1G)"}),
    (r"先攻は(.+)だ。", {"en": r"\1 goes first."}),
    (r"闘技場における(.+)の試合を観戦した記録", {"en": r"Record of watching \1's match at the colosseum"}),
    (r"治療する\((\d+)G\)", {"en": r"Receive treatment for \1G"}),
    (r"(.+)の所持金は足りなかったので、支払わなかった。", {"en": r"\1 didn't have enough money, so they didn't pay."}),
    (r"休憩をとった。スタミナを(\d+)失い、HPを(\d+)回復した。",
     {"en": r"You took a rest, lost \1 stamina, and recovered \2 HP."}),
    (r"(\d+)ヵ月\((.+)\)", {"en": r"\1 months (\2)"}),
    (r"(?!.*キー)(.+)を入力\.\.\.", {"en": r"Enter \1..."}),
)

#: ゲームの正規表現の表の、前の行に隠れて届かない行（行の正規表現の文字列。同じ文字列の行が2つ以上なら最後の行）。
#: 文がこの行に合えば、ゲームのその行の訳を先に返す。
PREFERRED_GAME_ROWS = (
    r"(.+)日前-(.+)日前",
    r"行動: プレイヤーは雇用費を支払い、(.+)はパーティに加入した。",
    r"(.+)はいまや仲間と呼べる。",
)

#: ゲームの表の前の行に隠れる文の訳（ゲームの表に行が無い）。文がこの行に合えば先に返す。
#: 訳の無い言語は英語に落とさず、ゲームの前の行の訳に任せる（その言語の字で大半が出るため）。
PREFERRED_PATTERNS = (
    (r"プレイヤーは(.+)から(.+)に移動した。", {"en": r"The player moved from \1 to \2."}),
    (r"<行動: (.+)を購入した。>", {"en": r"<Action: Purchased \1.>"}),
)

JAPANESE = re.compile(r"[぀-ヿ㐀-鿿]")

_COMPILED = [(re.compile(pattern), forms) for pattern, forms in PATTERNS]
_PREFERRED = [(re.compile(pattern), forms) for pattern, forms in PREFERRED_PATTERNS]
# (正規表現の表の id, 行の数) -> [(コンパイル済み, {言語: 置き換え}), …]（PREFERRED_GAME_ROWS の順）
_GAME_ROWS = {}
#: ゲームの行の正規表現の文字列の中の、二重に逃がした数字（`\\d`）。1つに直して当てる（直し方の 4）。
DOUBLE_ESCAPED_DIGIT = "\\\\d"
# (正規表現の表の id, 行の数) -> [(直したコンパイル済み, {言語: 置き換え}), …]
_ESCAPED_ROWS = {}


def game_rows(patterns):
    """`PREFERRED_GAME_ROWS` に当たるゲームの行。同じ文字列の行が2つ以上なら最後の行。"""
    key = (id(patterns), len(patterns))
    rows = _GAME_ROWS.get(key)
    if rows is not None:
        return rows
    found = {}
    for row in patterns:
        try:
            compiled, templates = row
        except (TypeError, ValueError):
            continue
        text = getattr(compiled, "pattern", compiled)
        if text in PREFERRED_GAME_ROWS and isinstance(templates, dict):
            if isinstance(compiled, str):
                compiled = re.compile(compiled)
            found[text] = (compiled, templates)
    rows = [found[text] for text in PREFERRED_GAME_ROWS if text in found]
    _GAME_ROWS.clear()
    _GAME_ROWS[key] = rows
    return rows


def form_of(forms, lang):
    """訳の表の1行から言語 `lang` の文。その言語の文が無ければ `FALLBACK_LANGUAGE` の文（それも無ければ None）。"""
    form = forms.get(lang)
    if not isinstance(form, str):
        form = forms.get(FALLBACK_LANGUAGE)
    return form if isinstance(form, str) else None


def expand(compiled, templates, text, lang):
    """`compiled` が `text` の全体に合えば、言語 `lang` の置き換えを埋めた文。合わない・訳が無ければ None。"""
    template = form_of(templates, lang)
    if template is None:
        return None
    match = compiled.fullmatch(text)
    if match is None:
        return None
    try:
        return match.expand(template)
    except (re.error, IndexError):
        return None


def escaped_rows(patterns):
    """数字の所を二重に逃がして書いたゲームの行を、1つの逃がしに直した物（表の順）。"""
    key = (id(patterns), len(patterns))
    rows = _ESCAPED_ROWS.get(key)
    if rows is not None:
        return rows
    rows = []
    for row in patterns:
        try:
            compiled, templates = row
        except (TypeError, ValueError):
            continue
        text = getattr(compiled, "pattern", compiled)
        if not isinstance(text, str) or DOUBLE_ESCAPED_DIGIT not in text or not isinstance(templates, dict):
            continue
        try:
            rows.append((re.compile(text.replace(DOUBLE_ESCAPED_DIGIT, "\\d")), templates))
        except re.error:
            continue
    _ESCAPED_ROWS.clear()
    _ESCAPED_ROWS[key] = rows
    return rows


def escaped(text, lang, patterns):
    """二重の逃がしを直したゲームの行の訳。どれにも合わなければ None。"""
    for compiled, templates in escaped_rows(patterns) if isinstance(patterns, list) else ():
        got = expand(compiled, templates, text, lang)
        if got is not None:
            return got
    return None


def preferred(text, lang, patterns):
    """前の行に隠れる文なら、その文の訳。そうでなければ None。"""
    for compiled, templates in game_rows(patterns) if isinstance(patterns, list) else ():
        got = expand(compiled, templates, text, lang)
        if got is not None:
            return got
    for compiled, forms in _PREFERRED:
        if lang not in forms:
            continue
        got = expand(compiled, forms, text, lang)
        if got is not None:
            return got
    return None


def own_pattern(text, lang):
    for compiled, forms in _COMPILED:
        got = expand(compiled, forms, text, lang)
        if got is not None:
            return got
    return None


def translate(orig, text):
    """`tr` の包みの中身。"""
    module = sys.modules.get(LANGUAGES_MODULE)
    lang = getattr(module, "language", None)
    if not isinstance(lang, str) or lang == SOURCE_LANGUAGE or not JAPANESE.search(text):
        return orig(text)
    texts = getattr(module, TEXT_TABLE, None)
    in_table = isinstance(texts, dict) and text in texts
    if not in_table:
        got = preferred(text, lang, getattr(module, PATTERN_TABLE, None))
        if got is not None:
            return got
        form = form_of(TEXTS.get(text) or {}, lang)
        if form is not None:
            return form
    result = orig(text)
    if in_table or result != text:
        return result
    got = escaped(text, lang, getattr(module, PATTERN_TABLE, None))
    if got is None:
        got = own_pattern(text, lang)
    return result if got is None else got


def install_texts(ctx, write):
    @ctx.wrap(TR_TARGET, safe=True)
    def tr(orig, text, *args, **kwargs):
        if args or kwargs or not isinstance(text, str):
            return orig(text, *args, **kwargs)
        return translate(orig, text)


# ------------------------------------------------------------ 5. ゲームが訳さずに書く人生の記録
#: ゲームが訳の表に通さずに書く人生の記録の行（印と改行を含まない本文の全体に合う正規表現 → {言語: 置き換え}）。
#: 宿の主の記録の部屋の名前は、ゲームが訳の表に通して書く（英語の世界では `Private Room`）。
LIFE_RECORDS = (
    (r"〈生活の記憶〉(.+)はしばらく休暇をとり、回復につとめた。",
     {"en": r"〈Life Memories〉\1 took some time off and focused on recovering."}),
    (r"〈生活の記憶〉(.+)を(.+)に(\d+)ヵ月間宿泊させた。",
     {"en": r"〈Life Memories〉Let \1 stay in the \2 for \3 month(s)."}),
)
_LIFE_RECORDS = [(re.compile(pattern), forms) for pattern, forms in LIFE_RECORDS]


def life_record(content, lang):
    """人生の記録の1行を言語 `lang` へ訳した文。`LIFE_RECORDS` のどれにも合わなければ None。末尾の改行は残す。"""
    if not isinstance(content, str) or lang == SOURCE_LANGUAGE:
        return None
    body = content.rstrip("\n")
    for compiled, forms in _LIFE_RECORDS:
        got = expand(compiled, forms, body, lang)
        if got is not None:
            return got + content[len(body):]
    return None


def _life_logs(app):
    """記録を足されうる人物（主人公と、いる施設の主）の `life_log`。"""
    logs = [getattr(getattr(app, "player", None), "life_log", None)]
    try:
        facility = ui.current_facility(app)
        logs.append(getattr(ui.character_of(app, getattr(facility, "owner", None)), "life_log", None))
    except Exception:
        pass
    return [log for log in logs if isinstance(log, list)]


def install_life_records(ctx, write):
    def before(call):
        """宿泊の段の前の、主人公と宿の主の記録の件数。"""
        return [(log, len(log)) for log in _life_logs(call.app)]

    def after(call):
        """段の間に増えた記録のうち、ゲームが日本語で書いた行を世界の言語へ訳す。"""
        lang = i18n.context().world
        if lang == SOURCE_LANGUAGE or not call.memo:
            return
        for log, size in call.memo:
            for entry in log[size:]:
                content = entry.get("content") if isinstance(entry, dict) else None
                got = life_record(content, lang)
                if got is not None:
                    entry["content"] = got
                    write("life record: {!r} -> {!r}".format(content.strip(), got.strip()))

    stays.on(OWNER, ctx, (stays.START, stays.REST), before=before, after=after, write=write)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, unrepeated=True, span="injection")
    install_texts(ctx, write)
    install_managers(ctx, write)
    install_life_records(ctx, write)
