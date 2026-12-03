"""Description preparation (normalisation + stopword removal)."""
from utils.text_cleaner import normalize_text, stopwords_for


def tokenize(text, *langs: str) -> list[str]:
    sw = stopwords_for(*langs)
    return [w for w in normalize_text(text).split() if w not in sw]


def prepare(text, *langs: str) -> str:
    return " ".join(tokenize(text, *langs))
