import re
from collections import Counter


SUBJECT_TERMS = {
    "DBMS": (
        "dbms",
        "database",
        "database management",
        "database management system",
        "relational database",
        "sql",
        "relational",
        "normalization",
        "normalisation",
        "transaction",
        "transactions",
        "query processing",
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
        "software development",
        "sdlc",
        "agile",
        "software testing",
        "requirements engineering",
        "project management",
        "software design",
    ),
    "PE": (
        "prompt engineering",
        "prompt design",
        "prompting",
        "large language model",
        "large language models",
        "generative ai",
        "generative artificial intelligence",
        "few shot prompting",
        "zero shot prompting",
    ),
    "FAFL": (
        "fafl",
        "finite automata",
        "finite automaton",
        "formal languages",
        "formal language",
        "regular expression",
        "regular expressions",
        "context free grammar",
        "context free grammars",
        "pushdown automata",
        "turing machine",
        "turing machines",
    ),
    "WT": (
        "wt",
        "web technology",
        "web technologies",
        "web development",
        "html",
        "css",
        "javascript",
        "http",
        "web application",
        "web applications",
        "client server",
    ),
    "SS": (
        "ss",
        "soft skills",
        "soft skill",
        "communication skills",
        "teamwork",
        "interview skills",
        "presentation skills",
        "professional skills",
        "leadership",
    ),
    "EVS": (
        "evs",
        "environmental studies",
        "environmental science",
        "environment",
        "ecosystem",
        "ecosystems",
        "biodiversity",
        "pollution",
        "sustainability",
        "climate change",
        "natural resources",
    ),
}

TYPE_TERMS = {
    "previous_questions": (
        "previous question",
        "previous questions",
        "previous paper",
        "previous papers",
        "previous exam",
        "previous exams",
        "past paper",
        "past papers",
        "past exam",
        "past exams",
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
        "solved problems",
        "solved example",
        "solved examples",
        "worked example",
        "worked examples",
        "solution",
        "solutions",
        "answer key",
        "numerical problems",
        "practice problems",
    ),
    "reference_material": (
        "reference material",
        "reference materials",
        "reference",
        "references",
        "textbook",
        "text book",
        "textbooks",
        "reference book",
        "reference books",
        "manual",
    ),
    "notes": ("notes", "note", "lecture summary", "lecture"),
}

STOP_WORDS = {
    "a", "an", "and", "are", "about", "can", "for", "find", "from",
    "in", "is", "it", "me", "of", "on", "please", "resource", "resources",
    "search", "show", "the", "to", "with", "give", "want", "need",
    "where", "find", "provide", "display",
}


def _tokens(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _weighted_match_score(phrases, metadata):
    score = 0
    matched_terms = []
    field_weights = {"title": 4, "filename": 3, "description": 2, "text": 1}
    ordered_phrases = sorted(
        set(phrases),
        key=lambda item: (-len(_tokens(item)), item),
    )
    for field, weight in field_weights.items():
        field_tokens = _tokens(metadata.get(field, ""))
        matched_indexes = set()
        for phrase in ordered_phrases:
            phrase_tokens = _tokens(phrase)
            width = len(phrase_tokens)
            for start in range(len(field_tokens) - width + 1):
                if field_tokens[start : start + width] != phrase_tokens:
                    continue
                indexes = set(range(start, start + width))
                if indexes & matched_indexes:
                    continue
                matched_indexes.update(indexes)
                score += weight
                matched_terms.append(phrase)
    return score, matched_terms


def _confidence_percent(top_score, runner_up_score):
    if top_score <= 0:
        return 0
    margin = (top_score - runner_up_score) / top_score
    return round(min(96, 55 + margin * 35 + min(top_score, 12) * 0.5))


def classify_resource(metadata, subjects, topics):
    normalized_metadata = {
        field: str(metadata.get(field, "") or "").lower()
        for field in ("title", "description", "filename", "text")
    }
    subject_scores = []
    for subject in subjects:
        code = subject["code"].upper()
        phrases = set(SUBJECT_TERMS.get(code, ()))
        phrases.update((subject["code"].lower(), subject["name"].lower()))
        score, matched_terms = _weighted_match_score(phrases, normalized_metadata)
        if score:
            subject_scores.append((score, subject, matched_terms))

    topic_scores = []
    for topic in topics:
        score, matched_terms = _weighted_match_score(
            (topic["name"],),
            normalized_metadata,
        )
        if score:
            topic_scores.append((score, topic, matched_terms))
            matching_subject = next(
                (subject for subject in subjects if subject["id"] == topic["subject_id"]),
                None,
            )
            if matching_subject is not None:
                existing = next(
                    (item for item in subject_scores if item[1]["id"] == matching_subject["id"]),
                    None,
                )
                if existing is None:
                    subject_scores.append((score * 2, matching_subject, matched_terms))
                else:
                    subject_scores.remove(existing)
                    subject_scores.append(
                        (existing[0] + score * 2, matching_subject, existing[2] + matched_terms)
                    )

    subject_scores.sort(key=lambda item: (-item[0], item[1]["code"]))
    selected_subject = subject_scores[0][1] if subject_scores else None
    selected_subject_terms = subject_scores[0][2] if subject_scores else []
    selected_subject_score = subject_scores[0][0] if subject_scores else 0
    runner_up_score = subject_scores[1][0] if len(subject_scores) > 1 else 0

    selected_topic = None
    if selected_subject:
        matching_topics = [
            item for item in topic_scores
            if item[1]["subject_id"] == selected_subject["id"]
        ]
        if matching_topics:
            selected_topic = max(matching_topics, key=lambda item: (item[0], item[1]["name"]))[1]

    type_scores = []
    for resource_type, phrases in TYPE_TERMS.items():
        score, _ = _weighted_match_score(phrases, normalized_metadata)
        if score:
            type_scores.append((score, resource_type))
    type_scores.sort(key=lambda item: (-item[0], item[1]))
    selected_type = type_scores[0][1] if type_scores else None

    common_tags = {
        "about", "after", "also", "and", "are", "can", "chapter", "course",
        "from", "have", "into", "lecture", "notes", "please", "resource",
        "student", "study", "that", "their", "this", "with", "your",
    }
    counts = Counter(
        token for token in _tokens(" ".join(normalized_metadata.values()))
        if len(token) >= 3 and token not in STOP_WORDS and token not in common_tags
    )
    tags = [word for word, _ in counts.most_common(8)]

    subject_confidence = _confidence_percent(selected_subject_score, runner_up_score)
    type_confidence = (
        _confidence_percent(
            type_scores[0][0],
            type_scores[1][0] if len(type_scores) > 1 else 0,
        )
        if type_scores
        else 0
    )
    return {
        "subject_id": selected_subject["id"] if selected_subject else None,
        "topic_id": selected_topic["id"] if selected_topic else None,
        "resource_type": selected_type,
        "tags": tags,
        "subject_confidence": subject_confidence,
        "type_confidence": type_confidence,
        "matched_terms": list(dict.fromkeys(selected_subject_terms))[:5],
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
    normalized_keywords = []
    for index, token in enumerate(tokens):
        if index not in remaining or token in STOP_WORDS:
            continue
        normalized = token
        if len(normalized) > 5 and normalized.endswith("ies"):
            normalized = normalized[:-3] + "y"
        elif len(normalized) > 4 and normalized.endswith("s") and not normalized.endswith("ss"):
            normalized = normalized[:-1]
        normalized_keywords.append(normalized)
    parsed["keywords"] = " ".join(dict.fromkeys(normalized_keywords))
    return parsed


def title_similarity(first_title, second_title):
    first = set(_tokens(first_title))
    second = set(_tokens(second_title))
    if not first or not second:
        return 0
    return len(first & second) / len(first | second)


