# -*- coding: utf-8 -*-
"""裁判への介入（弁護人・司法取引・判事の買収・情状）の決まり。ゲームに触らない部品。

裁判の流れは GAME.md §2.20「逮捕・裁判・服役」。
判決の画面のボタンは、懲役なら `ImprisonmentStartManager(app, 年数, 罪状, 出来事)`、
死刑なら `ExecutionPhaseManager(app)`。介入の効き目はこのボタンを直して確かにする
（判事の頼みにも書き足すが、LLM が守るとは限らない）。
"""
import math
import re

from instantale_modloader import frames, i18n, llm, prompts

from . import rules

t = i18n.translator(__file__)

#: 裁判の画面・判決の画面の目印（ボタンが呼ぶクラス）。
TRIAL_SPEC = "TrialPhaseManager"
PRISON_SPEC = "ImprisonmentStartManager"
DEATH_SPEC = "ExecutionPhaseManager"
#: 懲役の判決のボタンの文言（ゲームのまま。置くときにゲームの訳の表で引く。`court`）。
PRISON_TEXTS = ("はい", "嫌だ...")

LAWYER_LABEL = i18n.mark("弁護人を雇う（{cost}G）")
PLEA_LABEL = i18n.mark("司法取引（裏の事務所を売る）")
BRIBE_LABEL = i18n.mark("袖の下を渡す（{cost}G・成功率 {chance}%）")
#: 画面に残った自前ボタンの残骸を見分ける頭（前方一致。前の版がセーブに焼いたのは原文だけ）。
LABEL_HEADS = ("弁護人を雇う", "司法取引（", "袖の下を渡す")

LAWYER_TEXT = i18n.mark("{cost}ゴールドで弁護人を雇った。弁護人が被告の側に立ち、情状を訴えはじめた。")
PLEA_TEXT = i18n.mark("検察に裏の事務所の内情を売った。\n見返りに刑は軽くなるが、裏の世界にはしばらく顔を出せない。")
BRIBE_OK_TEXT = i18n.mark("判事の袖に{cost}ゴールドを滑り込ませた。\n判事は素知らぬ顔で受け取った。")
BRIBE_CAUGHT_TEXT = i18n.mark("{cost}ゴールドの袖の下は突き返された。\n「贈賄の罪も裁きに加える」")
VERDICT_TEXT = i18n.mark("（{reasons}、判決は{before}から{after}に改められた）")
CAUGHT_TEXT = i18n.mark("（贈賄の罪が加わり、刑は{before}から{after}に延びた）")
BOTH_TEXT = i18n.mark("（{reasons}、判決は{before}から{middle}に改められた。\nだが贈賄の罪が加わり、刑は{after}に延びた）")
#: 理由を並べる区切り（画面の文だけ）。
REASON_SEP = i18n.mark("、")

#: 理由。`adjust` が並びに入れ、`verdict_line` が画面に出すときに訳す（並びの値は原文）。
REASON_LAWYER = i18n.mark("弁護人の異議が通り")
REASON_PLEA = i18n.mark("司法取引が酌まれ")
REASON_BRIBE = i18n.mark("判事が手心を加え")
REASON_CAUGHT = i18n.mark("贈賄の罪が加わり")
#: 刑の言い方（画面の文。ログは `sentence_text` の原文）。
DEATH_SENTENCE = i18n.mark("死刑")
PRISON_SENTENCE = i18n.mark("懲役{years}年")

#: 判事の頼みと検察の頼みの名前（ゲームのプロンプトを作る関数の名前。GAME.md §2.20）。
JUDGE_MANAGER = "sentence_generator"
PROSECUTOR_MANAGER = "get_sentence_sought"
TRIAL_MANAGERS = (JUDGE_MANAGER, PROSECUTOR_MANAGER)
#: 判事の頼みと検察の頼みの目印（日本語。ほかの言語の形はローダの `prompts.forms` が地図から引く。TECH.md §5.18）。
JUDGE_MARK = "の釈明は'"
PROSECUTOR_MARK = "検察官の求刑内容を設定してください"
#: 判事・検察の頼みの「人生ログの全体象」に、文ではなく人物の実体の表記が入るゲームの不具合（GAME.md §2.20）。
LIFE_LOG_RE = re.compile(r"(人生ログの全体象: )<[^<>\n]*Character object at 0x[0-9A-Fa-f]+>")

#: 判事の頼みに書き足す文。ほかの言語の文はそのプロンプトの言語で lang/ の表から引く（表に無い言語は英語。
#: TECH.md §5.17）。英語の表の見出しはゲームの英語のプロンプトの【…】の形にしてある。
NOTE_LAWYER = i18n.mark("【弁護人】被告には弁護人が付き、情状を訴えている。"
                        "死刑は選ばず、懲役で裁くこと。検察の求刑より軽くすること。")
NOTE_PLEA = i18n.mark("【司法取引】被告は裏社会の内情を検察に提供した。"
                      "協力を酌んで死刑は選ばず、求刑の半分程度の懲役にすること。")
NOTE_BRIBE = i18n.mark("【判事の事情】判事は被告から賄賂を受け取っている。"
                       "表向きは厳しく装いながら、死刑は選ばず、ごく軽い懲役にすること。")
#: 贈賄の刑の加算は判決のボタンの直しで行う（`adjust` の `penalty_years`）。判事にも重くさせると二重になり、
#: 求刑25年が判事の50年＋5年＝55年になった（実機）。判事には事実だけ伝え、求刑を大きく超えないよう頼む。
NOTE_CAUGHT = i18n.mark("【贈賄】被告は役人に賄賂を渡そうとして露見した。判決で台詞に触れてよいが、"
                        "贈賄の分の刑は別に加えるので、求刑を大きく超えて重くしないこと。")


#: 無罪。ゲームの判決の型は懲役と死刑だけ（GAME.md §2.20）なので、判事が懲役0年を返したら無罪として扱う。
#: 道を開くのは、入力欄で書いた釈明があり、死刑の求刑でも贈賄の露見でもない回だけ（甘くなりすぎないように）。
#: 弁護人・司法取引・袖の下は刑を軽くするだけで、無罪の根拠にはしない。
ACQUIT_LABEL = i18n.mark("無罪放免")
ACQUIT_TEXT = i18n.mark("判決は無罪。被告は放免された。\n"
                        "{area}でのこの罪が再び問われることはない。（手配度 {before} → {after}）")
NOTE_ACQUIT = i18n.mark("【無罪の判断】被告の釈明が、罪そのものを覆す確かな根拠（濡れ衣であることの具体的な証明・正当防衛・"
                        "やむを得ない事情の裏付けなど）を示し、裁判官として疑いの余地なく得心した場合に限り、"
                        "懲役0年とすること。懲役0年は無罪を意味する。"
                        "反省・同情・謝罪・根拠の無い否認・言い逃れでは無罪にしないこと。"
                        "弁護人・司法取引・賄賂は無罪の根拠にならない。")
#: 素の裁判の画面のボタン（押した文言も釈明として判事に渡る）。これだけでは無罪の道を開かない。
PLEA_BUTTON_TEXTS = ("わかりました", "濡れ衣だ")
#: 判事の頼みの中の釈明（`'〈主人公〉'の釈明は'〈文〉'です`。GAME.md §2.20）。
PLEA_RE = re.compile(r"の釈明は'(.*?)'です", re.S)
#: 無罪で戻す手配度（ゲームの平常の値。釈放のときもここへ戻る。GAME.md §2.20）。
NORMAL_LAWFULNESS = 10

#: 情状の段（検察と判事の頼みの末尾に足す）。ほかの言語の文は lang/ の表から引く（`NOTE_LAWYER` と同じ）。
CIRCUMSTANCES_HEADING = i18n.mark("【情状】")
CIRCUMSTANCES_WANTED = i18n.mark("- 手配の重さ: この土地 {here}・全ての土地の合計 {total}（重いほど罪が重い）")
CIRCUMSTANCES_ACHIEVEMENTS = i18n.mark("- この土地での活躍: ")

#: 裁判のプロンプトの釈明と人生ログの形（言語コード → 正規表現。`t.pick` で引き、表に無い言語は英語の表）。
#: ゲームは言語ごとに別のプロンプトのモジュールを使う（GAME.md §2.12.3）ので、形はその言語の判決
#: （`sentence_generator`）と求刑（`get_sentence_sought`）のプロンプトの字。
#: 英語の判事のプロンプトでは釈明は `'〈主人公〉's explanation is '〈文〉'.` の1行で、行末で閉じる。
#: 閉じ方が言語で違い、目印の地図からは作れないので、正規表現は言語ごとの表のまま持つ。
#: 前の版は頼みを見分ける目印もこの表に持っていた（今は `prompts.forms`）。表に無い言語は日本語の形だった。
MARKS_BY_LANGUAGE = {
    "ja": {"plea_re": PLEA_RE, "life_log_re": LIFE_LOG_RE},
    "en": {
        "plea_re": re.compile(r"'s explanation is '(.*?)'\.(?=\n|$)", re.S),
        "life_log_re": re.compile(r"(Overview of life log: )<[^<>\n]*Character object at 0x[0-9A-Fa-f]+>"),
    },
}
#: 無罪の道を開く釈明の字数（設定 `TRIAL_ACQUITTAL_MIN_CHARS`。日本語の字で決めた値）を、その言語の字数にする掛け目。
#: 英語は日本語の1字がおよそ3字に当たる見込み（既定の10字は英語で30字、6語ほど）。
#: 表に無い言語は英語の値（`t.pick`。前の版は設定の値のままだった）。
PLEA_LENGTH_FACTORS = {"ja": 1, "en": 3}


def prompt_lang(lang=None):
    """足す文と目印を引く言語。`lang`（その頼みのプロンプトの言語）を省けば今のプロンプトの言語。"""
    return lang or llm.prompt_language()


def _marks(lang=None):
    """言語 `lang`（省けばプロンプトの言語）の釈明と人生ログの形の表（`MARKS_BY_LANGUAGE`）。"""
    return t.pick(MARKS_BY_LANGUAGE, _lang=prompt_lang(lang))


def judge_marks(lang=None):
    """判事の頼み（`sentence_generator`）を見分ける、言語 `lang`（省けばプロンプトの言語）の目印の形の並び。"""
    return prompts.forms(JUDGE_MARK, prompt_lang(lang), JUDGE_MANAGER)


def prosecutor_marks(lang=None):
    """検察の頼み（`get_sentence_sought`）を見分ける、言語 `lang`（省けばプロンプトの言語）の目印の形の並び。"""
    return prompts.forms(PROSECUTOR_MARK, prompt_lang(lang), PROSECUTOR_MANAGER)


def judge_mark(lang=None):
    """判事の頼みの目印（`judge_marks` の最初の形。無ければ None）。"""
    marks = judge_marks(lang)
    return marks[0] if marks else None


def prosecutor_mark(lang=None):
    """検察の頼みの目印（`prosecutor_marks` の最初の形。無ければ None）。"""
    marks = prosecutor_marks(lang)
    return marks[0] if marks else None


def is_judge_request(text, lang=None):
    """本文 `text`（`request_text`）が、言語 `lang` の判事の頼みの目印を含むか。"""
    return isinstance(text, str) and any(mark in text for mark in judge_marks(lang))


def is_prosecutor_request(text, lang=None):
    """本文 `text`（`request_text`）が、言語 `lang` の検察の頼みの目印を含むか。"""
    return isinstance(text, str) and any(mark in text for mark in prosecutor_marks(lang))


def request_text(message):
    """頼みの messages の本文を改行でつないだ文（目印を探す用）。

    `str(message)` の表記で探すと、本文に `'` と `"` が両方入ったときに `'` が `\\'` に替わって目印が外れる
    （英語の判決の頼みは、検察の台詞のアポストロフィでほぼ毎回そうなる）ので、本文そのものをつなぐ。
    """
    if not isinstance(message, list):
        return ""
    parts = []
    for turn in message:
        content = turn.get("content") if isinstance(turn, dict) else None
        if isinstance(content, str):
            parts.append(content)
        elif content is not None:
            parts.append(str(content))
    return "\n".join(parts)


def plea_of(text, lang=None):
    """判事の頼みから釈明の文を取り出す。無ければ None。`lang` はプロンプトの言語（省けば今の言語）。"""
    if not isinstance(text, str):
        return None
    pattern = _marks(lang)["plea_re"]
    found = pattern.findall(text)
    return found[-1].strip() if found else None


def is_button_plea(plea):
    """釈明が素の裁判の画面のボタンの文言か（原文とゲームの訳のどれか。ローダの `i18n.game_forms`）。"""
    if not isinstance(plea, str):
        return False
    return any(plea in i18n.game_forms(text) for text in PLEA_BUTTON_TEXTS)


def plea_min_chars(min_chars, lang=None):
    """設定の字数（日本語の字）を、言語 `lang`（省けばプロンプトの言語）の釈明の字数にする（`PLEA_LENGTH_FACTORS`）。"""
    factor = t.pick(PLEA_LENGTH_FACTORS, _lang=prompt_lang(lang)) or 1
    return max(0, int(min_chars)) * factor


def acquittal_open(plea, sought, effects, min_chars, lang=None):
    """無罪の道を開くか。`(開くか, 理由)`。

    入力欄で書いた釈明が `min_chars` 字以上あり（素のボタンの文言だけでは開かない）、
    死刑の求刑でも、贈賄の露見でもないこと。
    `min_chars` は日本語の字数で、`lang`（省けばプロンプトの言語）の字数に直して比べる（`plea_min_chars`）。
    """
    if not plea or is_button_plea(plea):
        return False, "no written plea"
    needed = plea_min_chars(min_chars, lang)
    if len(plea) < needed:
        return False, "plea shorter than {}".format(needed)
    if demanded_death(sought):
        return False, "death was demanded"
    if (effects or {}).get("bribe") == "caught":
        return False, "bribery was caught"
    return True, "open"


def acquitted(kind, years):
    """判事の判決が無罪（懲役0年）か。"""
    return kind == "imprisonment" and years == 0


def verdict_of(buttons, spec_name, spec_args):
    """判決の画面なら `("death", None)` か `("imprisonment", 年数)`。違えば None。"""
    for entry in buttons or []:
        name = spec_name(entry)
        if name == DEATH_SPEC:
            return "death", None
        if name == PRISON_SPEC:
            args = spec_args(entry) or []
            years = args[0] if args else None
            if frames.is_number(years):
                return "imprisonment", int(years)
    return None


#: 求刑の型（ゲームの `get_sentence_sought` のスキーマの `DeathPenalty.type` の const）。
DEATH_PENALTY_TYPE = "death_penalty"


def requested_years(sought):
    """検察の求刑の年数。死刑の求刑・読めなければ None。"""
    request = (sought or {}).get("sentencing_request") if isinstance(sought, dict) else None
    years = request.get("years") if isinstance(request, dict) else None
    if frames.is_number(years) and years > 0:
        return int(years)
    return None


def demanded_death(sought):
    """検察が死刑を求めたか。ゲームの型では `{"type": "death_penalty"}`（年数は無い）。"""
    request = (sought or {}).get("sentencing_request") if isinstance(sought, dict) else None
    return isinstance(request, dict) and request.get("type") == DEATH_PENALTY_TYPE


def adjust(kind, years, requested, effects, cuts, death_years, penalty_years):
    """介入を当てた判決。`(種類, 年数, 理由の並び)`。変わらなければ理由は空。

    `effects` は `{"lawyer": bool, "plea": bool, "bribe": None|"ok"|"caught"}`、
    `cuts` は `{"lawyer": %, "plea": %, "bribe": %}`（求刑から減らす割合）。
    死刑を外す介入（弁護人・司法取引・買収の成功）があれば死刑は懲役に改め、
    年数は「求刑（死刑の求刑なら `death_years`）× 減らす割合を掛け合わせたもの」を上限にする。
    判事が既にそれより軽くしていれば、判事の年数のまま（二重に減らさない）。
    買収が露見したら `penalty_years` を足す。
    """
    reasons = []
    multiplier = 1.0
    for key, reason in (("lawyer", REASON_LAWYER), ("plea", REASON_PLEA)):
        if effects.get(key):
            multiplier *= max(0.0, 1.0 - max(0, cuts.get(key, 0)) / 100.0)
            reasons.append(reason)
    if effects.get("bribe") == "ok":
        multiplier *= max(0.0, 1.0 - max(0, cuts.get("bribe", 0)) / 100.0)
        reasons.append(REASON_BRIBE)
    spared = bool(reasons)
    base = requested or (years if kind == "imprisonment" else None) or death_years
    ceiling = max(1, int(math.ceil(base * multiplier))) if spared else None
    new_kind, new_years = kind, years
    if kind == "death" and spared:
        new_kind, new_years = "imprisonment", ceiling
    elif kind == "imprisonment" and spared and years is not None and years > ceiling:
        new_years = ceiling
    if (new_kind, new_years) == (kind, years):
        # 判事が既に上限より軽くしていて、減らす介入は効いていない。知らせる文に「改められた」と書かない
        reasons = []
    if effects.get("bribe") == "caught" and new_kind == "imprisonment" and penalty_years > 0:
        new_years = (new_years or 0) + int(penalty_years)
        reasons.append(REASON_CAUGHT)
    if (new_kind, new_years) == (kind, years):
        return kind, years, []
    return new_kind, new_years, reasons


def sentence_text(kind, years, shown=False):
    """刑の言い方。`shown` なら画面に出す文として今の言語で引く（既定はログ用の原文）。"""
    if not shown:
        return "死刑" if kind == "death" else "懲役{}年".format(years)
    return t(DEATH_SENTENCE) if kind == "death" else t(PRISON_SENTENCE, years=years)


def verdict_line(kind, years, new_kind, new_years, reasons, penalty_years):
    """改めた判決を知らせる一文（画面に出す文）。減らした分と、贈賄で足した分を分けて書く。"""
    before, after = sentence_text(kind, years, shown=True), sentence_text(new_kind, new_years, shown=True)
    spared = [reason for reason in reasons if reason != REASON_CAUGHT]
    spared_text = t(REASON_SEP).join(t(reason) for reason in spared)
    if REASON_CAUGHT not in reasons:
        return t(VERDICT_TEXT, reasons=spared_text, before=before, after=after)
    if not spared:
        return t(CAUGHT_TEXT, before=before, after=after)
    middle = sentence_text(new_kind, new_years - int(penalty_years), shown=True)
    return t(BOTH_TEXT, reasons=spared_text, before=before, middle=middle, after=after)


def judge_notes(effects, lang=None):
    """判事の頼みに書き足す介入の一文。無ければ空。`lang` はプロンプトの言語（省けば今の言語）。"""
    lang = prompt_lang(lang)
    notes = []
    if effects.get("lawyer"):
        notes.append(t(NOTE_LAWYER, _lang=lang))
    if effects.get("plea"):
        notes.append(t(NOTE_PLEA, _lang=lang))
    if effects.get("bribe") == "ok":
        notes.append(t(NOTE_BRIBE, _lang=lang))
    elif effects.get("bribe") == "caught":
        notes.append(t(NOTE_CAUGHT, _lang=lang))
    return "\n".join(notes)


def acquit_note(lang=None):
    """判事の頼みに書き足す無罪の判断の一文（`NOTE_ACQUIT` の言語版）。"""
    return t(NOTE_ACQUIT, _lang=prompt_lang(lang))


def circumstances(here, total, achievements, limit=3, lang=None):
    """情状の段。手配の重さとこの土地での活躍。`lang` はプロンプトの言語（省けば今の言語）。"""
    lang = prompt_lang(lang)
    done = [str(a) for a in (achievements or []) if a][-limit:]
    lines = [t(CIRCUMSTANCES_HEADING, _lang=lang),
             t(CIRCUMSTANCES_WANTED, _lang=lang).format(here=here, total=total)]
    if done:
        lines.append(t(CIRCUMSTANCES_ACHIEVEMENTS, _lang=lang) + " / ".join(done))
    return "\n".join(lines)


def fix_life_log(text, replacement, lang=None):
    """「人生ログの全体象」の壊れた表記を置き換える。置き換えたら `(文, True)`。`lang` はプロンプトの言語。"""
    if not isinstance(text, str) or not replacement:
        return text, False
    pattern = _marks(lang)["life_log_re"]
    fixed, count = pattern.subn(lambda m: m.group(1) + replacement, text)
    return fixed, bool(count)


def bribe_chance(score, base_pct, per_point_pct):
    """判事が袖の下を受け取る確率（%）。魅力 15 で `base_pct`。"""
    return rules.ability_chance(score, base_pct, per_point_pct)


def fee(quest_reward, pct):
    """弁護人・袖の下の額。その土地の依頼1件の報酬 × 割合。"""
    return rules.guide_amount(quest_reward, pct)
