"""Split tossups into individual clues and normalize answers."""

import re
from collections import defaultdict
from hashlib import md5

from rapidfuzz import fuzz

from qb_canon.config import FUZZY_MATCH_THRESHOLD
from qb_canon.models import Clue

# Patterns to remove before splitting
_POWER_MARK = re.compile(r"\(\*\)\s*")
_FTP = re.compile(
    r",?\s*[Ff]or\s+(?:10|ten)\s+points\s*,?\s*", re.IGNORECASE
)
# Sentence boundary: period/!/? followed by space + uppercase letter
_SENT_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")

# Answer cleaning patterns
_BOLD_UNDERLINE = re.compile(r"</?[bu]>")
_ACCEPT_BLOCK = re.compile(
    r"\[.*?\]|\(.*?\)", re.DOTALL
)  # [accept ...] or (accept ...)
_ARTICLES = re.compile(r"^(the|a|an)\s+", re.IGNORECASE)


def _question_id(tossup: dict) -> str:
    """Generate a stable ID for a tossup."""
    key = f"{tossup['set']}|{tossup['number']}|{tossup['answer_sanitized']}"
    return md5(key.encode()).hexdigest()[:12]


def split_clues(tossup: dict) -> list[Clue]:
    """Split a tossup into individual clue sentences."""
    text = tossup["question_sanitized"]
    qid = _question_id(tossup)

    # Clean up
    text = _POWER_MARK.sub("", text)
    text = _FTP.sub(". ", text)
    text = text.strip()

    # Split into sentences
    sentences = _SENT_BOUNDARY.split(text)
    sentences = [s.strip().rstrip(".") for s in sentences if s.strip()]

    if not sentences:
        return []

    clues = []
    for i, sent in enumerate(sentences):
        if len(sent) < 10:  # skip tiny fragments
            continue
        position = i / max(len(sentences) - 1, 1)
        clues.append(
            Clue(
                text=sent,
                position=position,
                source_question_id=qid,
                answer_raw=tossup["answer"],
            )
        )

    return clues


def extract_required_answer(answerline: str) -> str:
    """Extract the bolded/underlined required portion from an answerline."""
    # Strip accept/prompt blocks first so we only extract the main answer
    main_answer = _ACCEPT_BLOCK.sub("", answerline).strip()

    # First try to get bold+underlined text
    bold_parts = re.findall(r"<b><u>(.*?)</u></b>", main_answer)
    if bold_parts:
        return " ".join(bold_parts)

    # Try underlined only
    underline_parts = re.findall(r"<u>(.*?)</u>", main_answer)
    if underline_parts:
        return " ".join(underline_parts)

    # Try bold only
    bold_only = re.findall(r"<b>(.*?)</b>", main_answer)
    if bold_only:
        return " ".join(bold_only)

    # Fallback: use sanitized answer, strip brackets
    clean = _ACCEPT_BLOCK.sub("", answerline)
    clean = _BOLD_UNDERLINE.sub("", clean)
    return clean.strip()


def normalize_answer(answer: str) -> str:
    """Normalize an answer string for grouping."""
    answer = _BOLD_UNDERLINE.sub("", answer)
    answer = _ACCEPT_BLOCK.sub("", answer)
    answer = _ARTICLES.sub("", answer)
    answer = re.sub(r"\s+", " ", answer).strip().lower()
    return answer


def group_clues_by_answer(
    clues: list[Clue],
) -> dict[str, list[Clue]]:
    """Group clues by normalized answer using fuzzy matching."""
    # First pass: normalize each clue's answer
    answer_to_clues: dict[str, list[Clue]] = defaultdict(list)
    for clue in clues:
        required = extract_required_answer(clue.answer_raw)
        norm = normalize_answer(required)
        answer_to_clues[norm].append(clue)

    # Second pass: merge similar normalized answers with fuzzy matching
    canonical: dict[str, list[Clue]] = {}
    canon_keys: list[str] = []

    for norm_answer, group in sorted(
        answer_to_clues.items(), key=lambda x: -len(x[1])
    ):
        merged = False
        for existing_key in canon_keys:
            score = fuzz.token_sort_ratio(norm_answer, existing_key)
            if score >= FUZZY_MATCH_THRESHOLD:
                canonical[existing_key].extend(group)
                merged = True
                break
        if not merged:
            canonical[norm_answer] = group
            canon_keys.append(norm_answer)

    return canonical


def get_answer_variants(clues: list[Clue]) -> list[str]:
    """Get all distinct raw answerline forms for a set of clues."""
    seen = set()
    variants = []
    for c in clues:
        req = extract_required_answer(c.answer_raw)
        if req not in seen:
            seen.add(req)
            variants.append(req)
    return variants
