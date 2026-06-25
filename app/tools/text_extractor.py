"""Text extraction utilities — sentence selection and HTML cleaning."""

import re


class TextExtractor:
    """
    Stateless text processing tool.

    Selects the most information-dense sentences from raw text snippets
    without making any LLM calls — all logic is deterministic.
    """

    # Regex patterns compiled once at class level
    _HTML_TAG_RE = re.compile(r"<[^>]+>")
    _WHITESPACE_RE = re.compile(r"\s+")
    _SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
    _PROPER_NOUN_RE = re.compile(r"\b[A-Z][a-z]{2,}\b")
    _NUMBER_DATE_RE = re.compile(r"\b(\d{4}|\d+[%$]|\$\d+|\d+\.\d+)\b")

    def clean_text(self, text: str) -> str:
        """
        Strip HTML tags, collapse whitespace, and remove non-ASCII control chars.

        Args:
            text: Raw text that may contain HTML markup.

        Returns:
            Clean plain-text string.
        """
        if not text:
            return ""
        text = self._HTML_TAG_RE.sub(" ", text)
        text = re.sub(r"[^\x20-\x7E\n]", " ", text)
        text = self._WHITESPACE_RE.sub(" ", text)
        return text.strip()

    def extract_key_sentences(self, text: str, max_sentences: int = 5) -> list[str]:
        """
        Extract the most informative sentences from the provided text.

        Sentences are scored by:
          - Length (longer = more informative, up to a ceiling)
          - Presence of numbers or dates (signals factual content)
          - Presence of proper nouns (signals named entities)

        Args:
            text:          Source text to process.
            max_sentences: Maximum number of sentences to return.

        Returns:
            List of up to `max_sentences` high-score sentences.
        """
        cleaned = self.clean_text(text)
        if not cleaned:
            return []

        raw_sentences = self._SENTENCE_SPLIT_RE.split(cleaned)
        candidates = [s.strip() for s in raw_sentences if len(s.strip()) >= 20]

        if not candidates:
            return []

        scored = [(s, self._score_sentence(s)) for s in candidates]
        scored.sort(key=lambda x: x[1], reverse=True)

        return [s for s, _ in scored[:max_sentences]]

    def _score_sentence(self, sentence: str) -> float:
        """Compute an informativeness score for a single sentence."""
        length_score = min(len(sentence) / 200.0, 1.0)
        number_score = min(len(self._NUMBER_DATE_RE.findall(sentence)) * 0.15, 0.45)
        proper_noun_score = min(
            len(self._PROPER_NOUN_RE.findall(sentence)) * 0.10, 0.30
        )
        return length_score + number_score + proper_noun_score
