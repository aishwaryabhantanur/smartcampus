import re
from collections import Counter


SUBJECT_TERMS = {
    "DBMS": (
        "dbms",
        "database",
        "database management",
        "database management system",
        "sql",
        "relational",
        "normalization",
        "transaction",
    ),
    "OS": (
        "os",
        "operating system",
        "operating systems",
        "process",
        "memory management",
        "scheduling",
        "deadlock",
        "linux",
    ),
    "CN": (
        "cn",
        "computer network",
        "computer networks",
        "network",
        "tcp",
        "ip address",
        "routing",
        "osi",
    ),
    "DSA": (
        "dsa",
        "data structure",
        "data structures",
        "algorithm",
        "algorithms",
        "sorting",
        "searching",
        "linked list",
        "tree traversal",
    ),
    "SE": (
        "se",
        "software engineering",
        "sdlc",
        "agile",
        "software testing",
        "requirements engineering",
    ),
}

TYPE_TERMS = {
    "previous_questions": (
        "previous question",
        "previous questions",
        "previous paper",
        "previous papers",
        "past paper",
        "past papers",
        "past question",
        "past questions",
        "question paper",
        "question papers",
        "exam paper",
        "exam papers",
        "pyq",
    ),
    "solved_problems": (
        "solved problem",
        "worked example",
        "solution",
        "solutions",
        "answer key",
    ),
    "reference_material": (
        "reference material",
        "reference materials",
        "reference",
        "references",
        "textbook",
        "text book",
        "manual",
    ),
    "notes": ("notes", "note", "lecture summary", "lecture"),
}

STOP_WORDS = {
    "a", "an", "and", "are", "about", "can", "for", "find", "from",
    "in", "is", "it", "me", "of", "on", "please", "resource", "resources",
    "search", "show", "the", "to", "with",
}


def _tokens(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _contains_phrase(text, phrase):
    return re.search(
        rf"(?<![a-z0-9]){re.escape(phrase.lower())}(?![a-z0-9])",
        text.lower(),
    ) is not None


def _matched_token_indexes(tokens, phrases):
    matched = set()
    for phrase in sorted(phrases, key=len, reverse=True):
        phrase_tokens = _tokens(phrase)
        if not phrase_tokens:
            continue
        width = len(phrase_tokens)
        for start in range(len(tokens) - width + 1):
            if tokens[start : start + width] == phrase_tokens:
                matched.update(range(start, start + width))
    return matched


def classify_resource(metadata, subjects, topics):
    source_text = " ".join(
        str(metadata.get(field, "") or "")
        for field in ("title", "description", "filename", "text")
    ).lower()
    scores = []
    for subject in subjects:
        code = subject["code"].upper()
        phrases = set(SUBJECT_TERMS.get(code, ()))
        phrases.update((subject["code"].lower(), subject["name"].lower()))
        score = sum(_contains_phrase(source_text, phrase) for phrase in phrases)
        if score:
            scores.append((score, subject))
    selected_subject = max(scores, key=lambda item: item[0])[1] if scores else None

    selected_topic = None
    if selected_subject:
        topic_scores = []
        for topic in topics:
            if topic["subject_id"] != selected_subject["id"]:
                continue
            phrase = topic["name"].lower()
            if _contains_phrase(source_text, phrase):
                topic_scores.append((len(_tokens(phrase)), topic))
        if topic_scores:
            selected_topic = max(topic_scores, key=lambda item: item[0])[1]

    type_scores = []
    for resource_type, phrases in TYPE_TERMS.items():
        score = sum(_contains_phrase(source_text, phrase) for phrase in phrases)
        if score:
            type_scores.append((score, resource_type))
    selected_type = max(type_scores, key=lambda item: item[0])[1] if type_scores else None

    common_tags = {
        "about", "after", "also", "and", "are", "can", "chapter", "course",
        "from", "have", "into", "lecture", "notes", "please", "resource",
        "student", "study", "that", "their", "this", "with", "your",
    }
    counts = Counter(
        token for token in _tokens(source_text)
        if len(token) >= 3 and token not in STOP_WORDS and token not in common_tags
    )
    tags = [word for word, _ in counts.most_common(8)]

    return {
        "subject_id": selected_subject["id"] if selected_subject else None,
        "topic_id": selected_topic["id"] if selected_topic else None,
        "resource_type": selected_type,
        "tags": tags,
    }


def parse_resource_search(query, subjects):
    tokens = _tokens(query)
    remaining = set(range(len(tokens)))
    parsed = {
        "subject_id": None,
        "subject_name": None,
        "resource_type": None,
        "semester": None,
        "keywords": "",
    }

    subject_matches = []
    for subject in subjects:
        canonical_phrases = {subject["code"].lower(), subject["name"].lower()}
        phrases = set(SUBJECT_TERMS.get(subject["code"].upper(), ()))
        phrases.update(canonical_phrases)
        for phrase in sorted(phrases):
            phrase_tokens = _tokens(phrase)
            for start in range(len(tokens) - len(phrase_tokens) + 1):
                if tokens[start : start + len(phrase_tokens)] == phrase_tokens:
                    subject_matches.append(
                        (
                            phrase in canonical_phrases,
                            len(phrase_tokens),
                            subject["code"],
                            subject,
                            set(range(start, start + len(phrase_tokens))),
                        )
                    )
    if subject_matches:
        is_canonical, _, _, subject, indexes = max(
            subject_matches, key=lambda item: (item[0], item[1], item[2])
        )
        parsed["subject_id"] = subject["id"]
        parsed["subject_name"] = subject["code"]
        if is_canonical:
            remaining.difference_update(indexes)

    category_matches = []
    for resource_type, phrases in TYPE_TERMS.items():
        for phrase in phrases:
            phrase_tokens = _tokens(phrase)
            for start in range(len(tokens) - len(phrase_tokens) + 1):
                if tokens[start : start + len(phrase_tokens)] == phrase_tokens:
                    category_matches.append(
                        (len(phrase_tokens), resource_type, set(range(start, start + len(phrase_tokens))))
                    )
    if category_matches:
        _, resource_type, _ = max(category_matches, key=lambda item: item[0])
        parsed["resource_type"] = resource_type
        indexes = set()
        for phrase in TYPE_TERMS[resource_type]:
            phrase_tokens = _tokens(phrase)
            for start in range(len(tokens) - len(phrase_tokens) + 1):
                if tokens[start : start + len(phrase_tokens)] == phrase_tokens:
                    indexes.update(range(start, start + len(phrase_tokens)))
        remaining.difference_update(indexes)

    semester_match = re.search(
        r"\b(?:(?:semester|sem)\s*(\d{1,2})|(\d{1,2})(?:st|nd|rd|th)?\s*(?:semester|sem))\b",
        (query or "").lower(),
    )
    if semester_match:
        semester = int(semester_match.group(1) or semester_match.group(2))
        if 1 <= semester <= 12:
            parsed["semester"] = semester
            for index, token in enumerate(tokens):
                if token in {"semester", "sem"} or re.fullmatch(
                    rf"{semester}(?:st|nd|rd|th)?", token
                ):
                    remaining.discard(index)
    parsed["keywords"] = " ".join(
        token
        for index, token in enumerate(tokens)
        if index in remaining and token not in STOP_WORDS
    )
    return parsed


def title_similarity(first_title, second_title):
    first = set(_tokens(first_title))
    second = set(_tokens(second_title))
    if not first or not second:
        return 0
    return len(first & second) / len(first | second)


