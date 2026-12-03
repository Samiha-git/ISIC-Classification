"""Unicode-safe normalisation for English, French and Arabic text."""
import re
import unicodedata

_AR_DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)

STOPWORDS = {
    "en": {"of", "and", "the", "for", "in", "to", "a", "an", "or", "with", "by", "on",
           "at", "as", "from", "nec", "not", "elsewhere", "classified"},
    "fr": {"de", "du", "des", "la", "le", "les", "et", "en", "au", "aux", "un", "une",
           "pour", "dans", "sur", "par", "a", "d", "l", "ou"},
    "ar": {"في", "من", "و", "على", "الي", "عن", "مع", "او", "ان", "التي", "الذي"},
}


def normalize_text(text) -> str:
    """Lowercase, strip Latin accents and Arabic diacritics, unify Arabic letter
    variants, remove punctuation, collapse spaces. Preserves Arabic letters."""
    if text is None or (isinstance(text, float) and text != text):
        return ""
    t = unicodedata.normalize("NFKC", str(text)).lower()
    t = _AR_DIAC.sub("", t)
    t = re.sub("[إأآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    t = _NON_WORD.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def stopwords_for(*langs: str) -> set:
    out = set()
    for lg in langs:
        out |= STOPWORDS.get(lg, set()) if lg != "auto" else set().union(*STOPWORDS.values())
    return out
