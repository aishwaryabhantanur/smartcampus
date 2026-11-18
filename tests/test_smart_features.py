import unittest

from smart_features import (
    classify_resource,
    parse_resource_search,
    title_similarity,
)


class SmartFeatureTests(unittest.TestCase):
    def setUp(self):
        self.subjects = [
            {"id": 1, "code": "DBMS", "name": "Database Management Systems"},
            {"id": 2, "code": "OS", "name": "Operating Systems"},
        ]
        self.topics = [
            {"id": 11, "subject_id": 1, "name": "Normalization"},
            {"id": 12, "subject_id": 2, "name": "Process Scheduling"},
        ]

    def test_classifier_suggests_subject_topic_category_and_tags(self):
        result = classify_resource(
            {
                "title": "DBMS Normalization notes",
                "description": "A study summary",
                "filename": "normalization.txt",
                "text": "Normalization forms",
            },
            self.subjects,
            self.topics,
        )

        self.assertEqual(result["subject_id"], 1)
        self.assertEqual(result["topic_id"], 11)
        self.assertEqual(result["resource_type"], "notes")
        self.assertIn("normalization", result["tags"])

    def test_search_parser_extracts_filters_and_leaves_keywords(self):
        result = parse_resource_search(
            "find DBMS normalization notes semester 3", self.subjects
        )

        self.assertEqual(result["subject_id"], 1)
        self.assertEqual(result["resource_type"], "notes")
        self.assertEqual(result["semester"], 3)
        self.assertEqual(result["keywords"], "normalization")

    def test_search_parser_consumes_plural_category_phrases(self):
        result = parse_resource_search("previous question papers", self.subjects)

        self.assertEqual(result["resource_type"], "previous_questions")
        self.assertEqual(result["keywords"], "")

    def test_search_keeps_subject_alias_as_a_topic_keyword(self):
        result = parse_resource_search("Normalization notes", self.subjects)

        self.assertEqual(result["subject_id"], 1)
        self.assertEqual(result["resource_type"], "notes")
        self.assertEqual(result["keywords"], "normalization")

    def test_title_similarity_uses_token_overlap(self):
        self.assertEqual(
            title_similarity("DBMS normalization notes", "notes DBMS normalization"),
            1,
        )
        self.assertEqual(title_similarity("", "normalization"), 0)


if __name__ == "__main__":
    unittest.main()
