import unittest

from flask import Flask, g

from academic_routes import academic_bp


class AcademicUpdateAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-academic-updates-secret"
        self.app.register_blueprint(academic_bp)

        @self.app.before_request
        def set_test_user():
            g.current_user = self.app.config.get("TEST_USER")

        self.client = self.app.test_client()

    def test_students_cannot_open_admin_update_management(self):
        self.app.config["TEST_USER"] = {"id": 8, "role": "student"}

        response = self.client.get("/admin/academic")

        self.assertEqual(response.status_code, 403)

    def test_assignment_requires_title_and_due_date(self):
        self.app.config["TEST_USER"] = {"id": 7, "role": "admin"}

        missing_title = self.client.post(
            "/admin/academic/assignments",
            data={"title": "", "due_date": "2030-01-01"},
        )
        invalid_due_date = self.client.post(
            "/admin/academic/assignments",
            data={"title": "Project", "due_date": "not-a-date"},
        )

        self.assertEqual(missing_title.status_code, 400)
        self.assertEqual(invalid_due_date.status_code, 400)

    def test_announcement_requires_a_message(self):
        self.app.config["TEST_USER"] = {"id": 7, "role": "admin"}

        response = self.client.post(
            "/admin/academic/announcements",
            data={"title": "Notice", "message": ""},
        )

        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
