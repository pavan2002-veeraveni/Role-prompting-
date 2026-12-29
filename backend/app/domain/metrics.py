import re

JARGON_LIST_VERSION = "1.0"
JARGON_TERMS = [
    "telemetry",
    "idempotency",
    "hallucination",
    "quarantine",
    "orchestration",
    "backpressure",
    "determinism",
    "provenance",
    "attestation",
    "reconciliation",
    "mitigation",
    "schema",
    "latency",
    "sla",
    "rbac",
]


def count_syllables(word: str) -> int:
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    if len(word) <= 3:
        return 1
    vowels = "aeiouy"
    count = 0
    prev_is_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_is_vowel:
            count += 1
        prev_is_vowel = is_vowel
    if word.endswith("e") and count > 1:
        count -= 1
    return max(count, 1)


def compute_text_metrics(text: str) -> dict:
    words = re.findall(r"[A-Za-z0-9'-]+", text)
    word_count = len(words)
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
    sentence_count = max(len(sentences), 1)
    syllables = sum(count_syllables(w) for w in words)

    reading_level: float | None = None
    reading_level_note = "Flesch-Kincaid Grade Level estimate (heuristic, not a quality score)."
    if word_count >= 10:
        reading_level = round(
            0.39 * (word_count / sentence_count) + 11.8 * (syllables / word_count) - 15.59,
            2,
        )
    else:
        reading_level_note = "Text too short (<10 words) for reliable Flesch-Kincaid estimate."

    lower_text = text.lower()
    jargon_hits = {}
    for term in JARGON_TERMS:
        matches = re.findall(rf"\b{re.escape(term)}\b", lower_text)
        if matches:
            jargon_hits[term] = len(matches)

    return {
        "word_count": word_count,
        "sentence_count": sentence_count,
        "syllable_count": syllables,
        "reading_level_fk": reading_level,
        "reading_level_note": reading_level_note,
        "jargon_list_version": JARGON_LIST_VERSION,
        "jargon_count": sum(jargon_hits.values()),
        "jargon_terms_found": jargon_hits,
    }
