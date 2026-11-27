"""Keep learner content away from religious and political topics.

Two checks:
* vocabulary: religious and political words (with Arabic prefixes such as و، ف، ب، ل، ال);
* quotation: any four-word phrase shared with a religious reference text (the Qur'an from
  Tanzil, and the classical religious book recorded in ClArTTS). The reference texts live in the
  local raw cache (``data/raw_cache/reference/``, not committed); without them only the vocabulary
  check runs, and :func:`reference_loaded` says so.

The filter errs on the side of removing too much; selected items still get a human read.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.config import PROJECT_ROOT
from app.services.arabic_text import comparison_text

REFERENCE_DIR = PROJECT_ROOT / "data" / "raw_cache" / "reference"
# Sentences a reviewer rejected for a political or religious undertone the vocabulary check misses.
REVIEW_FILE = PROJECT_ROOT / "app" / "data" / "learning_content" / "manifests" / "topic_review.json"

RELIGION = set("""
الله لله بالله والله تالله اللهم القران قران القراان قراان قرءان القرءان سوره ايه ايات النبي نبي الانبياء رسول الرسول
صلي صلاه الصلاه يصلي الاسلام اسلام الاسلاميه اسلامي مسلم المسلمين مسلمون المسجد مسجد مساجد الكنيسه كنيسه المسيح
المسيحي مسيحي الدين دين ديني الدينيه ايمان الايمان مومن المومنين الجنه تعالي سبحان الرب ربه ربك ربي ربنا
عباده العباده الحج رمضان الصيام الصوم ملائكه الملائكه الشيطان شيطان الفقه الشريعه شرعي حلال حرام الحرام الاله
اليهود يهود يهودي البابا الفاتيكان القس الشيخ الصحابه الخليفه الوحي التوبه الذنوب الدعاء دعاء الزكاه الكعبه
مكه المكرمه الناسك ناسك النساك العابد عابد العباد الزاهد زاهد الزهاد الصوامع صومعه الصوام البراهمه
""".split())
POLITICS = set("""
الرئيس رئيس الحكومه حكومه الحكومي البرلمان برلمان النواب مجلس الانتخابات انتخابات الانتخابيه انتخاب حزب الحزب
الاحزاب وزير الوزير وزراء الوزراء سياسي السياسي السياسيه السياسه سياسه المعارضه معارضه احتجاج احتجاجات مظاهرات
تظاهرات الجيش جيش عسكري العسكريه القوات قوات الحرب حرب حروب هجوم هجمات قتلي قتل مقتل ارهاب الارهاب ارهابي اغتيال
انقلاب الامم المتحده دبلوماسي سفير السفاره عقوبات الاحتلال احتلال مسلح مسلحين المسلحين صاروخ صواريخ قصف اشتباكات
الثوره ثوره النظام الانفصاليين المتمردين الشرطه الامن الامنيه السجن معتقل اسري اسرائيل الاسرائيلي الفلسطيني فلسطين
غزه سوريا العراق ليبيا اليمن ايران الكونغرس ترامب اوباما بوتين الناتو المفاوضات الاستبداد السلطان
الملك الامير
""".split())
PREFIXES = ("وال", "فال", "بال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك")
# Stems that mark a topic in any inflected form (الفلسطينيين، الإسرائيلية، الانتخابية ...).
RELIGION_STEMS = ("اسلام", "مسيح", "مصحف", "مصاحف", "معبد", "محجب", "حجاب", "يهود", "قران", "قراان", "صلوات", "مساجد", "كنائس", "انبياء")
POLITICS_STEMS = ("ديمقراط", "فلسطين", "اسرائيل", "اسراييل", "صهيون", "نزاع", "ناشط", "رقابه", "ذخير", "معتقل", "رياسي", "احتلال", "ارهاب", "انتخاب", "برلمان", "عسكري", "سياسي",
                  "سياسه", "حكوم", "دبلوماس", "انقلاب", "معارض", "مظاهر", "متظاهر", "احتجاج", "مسلح", "جيوش")
ENGLISH_RELIGION = re.compile(r"\b(god|allah|lord|prophet|quran|koran|bible|church|mosque|pray(?:er|ed|ing|s)?|"
                              r"islam\w*|muslim\w*|christian\w*|jesus|jew(?:s|ish)?|religio\w*|heaven|hell|"
                              r"ramadan|fasting|imam|priest|sin(?:s|ful)?)\b", re.I)
ENGLISH_POLITICS = re.compile(r"\b(palestin\w*|israel\w*|gaza|west bank|zionis\w*|occupation|president|"
                              r"government\w*|parliament\w*|election\w*|vot(?:e|es|ed|ing)|army|armies|military|"
                              r"soldier\w*|war(?:s|fare)?|terror\w*|politic\w*|minister\w*|protest\w*|"
                              r"revolution\w*|coup|sanction\w*|troops|bomb\w*|missile\w*|killed)\b", re.I)


# Other topics unsuitable for a general learning app (sexuality, alcohol, drugs, violence).
ENGLISH_SENSITIVE = re.compile(r"\b(gay|lesbian\w*|homosexual\w*|sex\w*|naked|nude|kiss(?:ed|es|ing)?|"
                               r"beer|wine|vodka|whisk(?:e)?y|alcohol\w*|drunken|drugs?|cocaine|"
                               r"murder\w*|suicide|kill(?:s|ing)?|gun|guns|weapon\w*)\b", re.I)
SENSITIVE = set("""
مثلية مثليين خمر نبيذ سكران مخدرات قتل انتحار مسدس سلاح
""".split())


def _fold_set(words) -> frozenset:
    return frozenset(t for w in words for t in tokens(w))


def tokens(text: str) -> list[str]:
    """Letters-only tokens with hamza, ta marbuta and alif maqsura folded."""
    t = comparison_text(text)
    t = re.sub(r"[إأآا]", "ا", t).replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    return re.findall(r"[ء-ي]+", t)


QUOTE_N = 4  # four-word overlap marks a quotation; three words catch everyday phrases ("ثم رجعت إلى")


def _ngrams(toks: list[str], n: int = QUOTE_N) -> set[str]:
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


@lru_cache(maxsize=1)
def _folded_lists() -> tuple[frozenset, frozenset, tuple, tuple]:
    return (_fold_set(RELIGION), _fold_set(POLITICS),
            tuple(sorted(_fold_set(RELIGION_STEMS))), tuple(sorted(_fold_set(POLITICS_STEMS))))


@lru_cache(maxsize=1)
def _quran_trigrams(directory: Path = REFERENCE_DIR) -> frozenset:
    """Three-word phrases of the Qur'an, used only for whole sentences of exactly three words."""
    quran = directory / "quran.txt"
    grams: set[str] = set()
    if quran.is_file():
        for line in quran.read_text(encoding="utf-8").splitlines():
            if line.count("|") >= 2:
                grams |= _ngrams(tokens(line.split("|", 2)[2]), 3)
    return frozenset(grams)


@lru_cache(maxsize=1)
def _reference_ngrams(directory: Path = REFERENCE_DIR) -> frozenset:
    grams: set[str] = set()
    quran = directory / "quran.txt"
    if quran.is_file():
        for line in quran.read_text(encoding="utf-8").splitlines():
            if line.count("|") >= 2:
                grams |= _ngrams(tokens(line.split("|", 2)[2]))
    classical = directory / "clartts_text.txt"
    if classical.is_file():
        for line in classical.read_text(encoding="utf-8").splitlines():
            grams |= _ngrams(tokens(line))
    return frozenset(grams)


@lru_cache(maxsize=1)
def _reviewed_rejections() -> frozenset:
    import json
    if not REVIEW_FILE.is_file():
        return frozenset()
    entries = json.loads(REVIEW_FILE.read_text(encoding="utf-8")).get("rejected", [])
    return frozenset(" " + " ".join(tokens(e["text"])) + " " for e in entries)


def reference_loaded() -> bool:
    return bool(_reference_ngrams())


def sensitive_topic(text: str) -> Optional[str]:
    """``"religion"``, ``"politics"`` or ``"sensitive"`` when the text touches one, else ``None``."""
    toks = tokens(text)
    joined = " " + " ".join(toks) + " "
    if toks and any(phrase in joined for phrase in _reviewed_rejections()):
        return "reviewed"
    if len(toks) >= QUOTE_N and _ngrams(toks) & _reference_ngrams():
        return "religion"
    if len(toks) == 3 and " ".join(toks) in _quran_trigrams():
        return "religion"
    religion, politics, religion_stems, politics_stems = _folded_lists()
    for tok in toks:
        forms = {tok} | {tok[len(p):] for p in PREFIXES if tok.startswith(p) and len(tok) - len(p) >= 2}
        # Add the article to catch e.g. "سياسة" via "السياسة" -- but never in front of a lam: "له"/"لهم"
        # ("for him/them") would become "الله"/"اللهم" and ordinary sentences would be rejected.
        forms |= {"ال" + f for f in list(forms) if not f.startswith("ل")}
        if forms & religion or any(f.startswith(st) for f in forms for st in religion_stems):
            return "religion"
        if forms & politics or any(f.startswith(st) for f in forms for st in politics_stems):
            return "politics"
    if ENGLISH_RELIGION.search(text):
        return "religion"
    if ENGLISH_POLITICS.search(text):
        return "politics"
    # Only the article prefixes are stripped here: single letters ("كبيرة" -> "بيرة") misfire.
    if ENGLISH_SENSITIVE.search(text) or any(f in _sensitive_folded() for tok in toks
                                             for f in {tok} | {tok[len(p):] for p in ("وال", "بال", "ال")
                                                               if tok.startswith(p)}):
        return "sensitive"
    return None


@lru_cache(maxsize=1)
def _sensitive_folded() -> frozenset:
    return _fold_set(SENSITIVE)


# Record fields that are metadata, not learner-facing text.
_METADATA_KEYS = {"id", "source", "source_id", "license", "attribution", "level_note", "created_at",
                  "review_status", "level", "level_basis", "skill", "task", "audio", "reference_audio",
                  "speaker", "speaker_note", "audio_kind", "language", "variety", "rubric",
                  "language_objectives", "objective", "duration_seconds", "min_words", "instructions"}


def record_topic(raw: dict) -> Optional[str]:
    """Topic check over every learner-facing string in a content record (any nesting)."""
    def strings(value, key=""):
        if key in _METADATA_KEYS:
            return
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for k, v in value.items():
                yield from strings(v, k)
        elif isinstance(value, (list, tuple)):
            for v in value:
                yield from strings(v, key)
    for text in strings(raw):
        topic = sensitive_topic(text)
        if topic:
            return topic
    return None
