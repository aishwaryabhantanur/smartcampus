import unittest
from unittest.mock import patch

from flask import Flask, g

from phase5_routes import recommendation_reason
from resource_routes import resources_bp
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
        self.assertGreater(result["subject_confidence"], 0)
        self.assertGreater(result["type_confidence"], 0)

    def test_classifier_recognizes_active_fifth_semester_subject_terms(self):
        subjects = [
            {"id": 5, "code": "PE", "name": "Prompt Engineering"},
            {"id": 6, "code": "FAFL", "name": "Finite Automata and Formal Languages"},
            {"id": 7, "code": "WT", "name": "Web Technologies"},
            {"id": 8, "code": "SS", "name": "Soft Skill"},
            {"id": 9, "code": "EVS", "name": "Environmental Studies"},
        ]
        examples = (
            ("Design effective prompts for large language models", 5),
            ("Finite automata and context free grammars", 6),
            ("Build web applications with HTML and CSS", 7),
            ("Communication skills and teamwork", 8),
            ("Biodiversity and climate change", 9),
        )

        for title, expected_subject_id in examples:
            with self.subTest(title=title):
                result = classify_resource(
                    {"title": title},
                    subjects,
                    [],
                )
                self.assertEqual(result["subject_id"], expected_subject_id)
                self.assertGreaterEqual(result["subject_confidence"], 55)

    def test_classifier_prefers_title_matches_and_can_infer_subject_from_topic(self):
        title_result = classify_resource(
            {
                "title": "Prompt engineering overview",
                "description": "Database management systems",
            },
            [
                {"id": 1, "code": "DBMS", "name": "Database Management Systems"},
                {"id": 3, "code": "PE", "name": "Prompt Engineering"},
            ],
            [],
        )
        topic_result = classify_resource(
            {"title": "Prompt injection examples"},
            [{"id": 3, "code": "PE", "name": "Prompt Engineering"}],
            [{"id": 31, "subject_id": 3, "name": "Prompt Injection"}],
        )

        self.assertEqual(title_result["subject_id"], 3)
        self.assertEqual(topic_result["subject_id"], 3)
        self.assertEqual(topic_result["topic_id"], 31)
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

    def test_search_parser_understands_new_phrases_and_basic_plural_keywords(self):
        subjects = [
            {"id": 7, "code": "WT", "name": "Web Technologies"},
        ]

        result = parse_resource_search(
            "Find past exam papers for web technology algorithms",
            subjects,
        )

        self.assertEqual(result["subject_id"], 7)
        self.assertEqual(result["resource_type"], "previous_questions")
        self.assertIn("algorithm", result["keywords"])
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

    def test_recommendation_explains_personalized_and_popular_results(self):
        resource = {"topic_id": 12, "subject_id": 1}

        self.assertEqual(
            recommendation_reason(resource, [1], [12]),
            "Because you viewed this topic",
        )
        self.assertEqual(
            recommendation_reason(resource, [1], []),
            "Based on your subject searches and views",
        )
        self.assertEqual(
            recommendation_reason(resource, [], []),
            "Popular across campus",
        )


class ResourceClassificationRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "classification-route-test"
        self.app.register_blueprint(resources_bp)

        @self.app.before_request
        def set_admin_user():
            g.current_user = {"id": 7, "role": "admin"}

        self.client = self.app.test_client()

    def test_admin_can_get_local_classification_suggestions(self):
        subjects = [{"id": 5, "code": "PE", "name": "Prompt Engineering"}]
        topics = [{"id": 51, "subject_id": 5, "name": "Prompt Injection"}]
        with patch("resource_routes._catalog", return_value=(subjects, topics)):
            response = self.client.post(
                "/resources/classify",
                data={
                    "title": "Prompt injection examples",
                    "description": "Examples of prompt injection",
                },
            )

        self.assertEqual(response.status_code, 200)
        suggestions = response.get_json()["suggestions"]
        self.assertEqual(suggestions["subject_id"], 5)
        self.assertEqual(suggestions["topic_id"], 51)
        self.assertGreater(suggestions["subject_confidence"], 0)


if __name__ == "__main__":
    unittest.main()
