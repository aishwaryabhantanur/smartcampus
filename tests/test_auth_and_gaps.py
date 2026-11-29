import re
import unittest
from unittest.mock import patch

from flask import Blueprint, Flask, g, session
from werkzeug.security import generate_password_hash

from app import create_app
from auth import role_required
from config import Config
from gap_routes import _gap_score, _status_for_count
from resource_routes import RESOURCE_TYPES


class AdminRequestUploadTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-admin-upload-secret"
        from resource_routes import resources_bp

        self.app.register_blueprint(resources_bp)

        @self.app.before_request
        def set_admin_user():
            g.current_user = {"id": 7, "role": "admin"}

        self.client = self.app.test_client()

    def test_admin_can_open_upload_form_for_a_pending_request(self):
        linked_request = {"id": 17, "requester_id": 8}
        with patch(
            "resource_routes._load_pending_request", return_value=linked_request
        ) as load_request, patch(
            "resource_routes._render_upload_form", return_value=("upload form", 200)
        ):
            response = self.client.get("/resources/upload?request_id=17")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "upload form")
        load_request.assert_called_once_with(17, 7, allow_requester=True)

    def test_admin_must_choose_a_request_to_upload_for(self):
        response = self.client.get("/resources/upload")

        self.assertEqual(response.status_code, 403)


class GapDetectorTests(unittest.TestCase):
    def test_resource_count_status_thresholds(self):
        self.assertEqual(_status_for_count(0), "missing")
        self.assertEqual(_status_for_count(1), "partial")
        self.assertEqual(_status_for_count(2), "available")

    def test_gap_score_for_empty_partial_and_complete_coverage(self):
        empty_counts = {resource_type: 0 for resource_type in RESOURCE_TYPES}
        partial_counts = {resource_type: 1 for resource_type in RESOURCE_TYPES}
        complete_counts = {resource_type: 2 for resource_type in RESOURCE_TYPES}

        self.assertEqual(_gap_score(empty_counts), 100)
        self.assertEqual(_gap_score(partial_counts), 50)
        self.assertEqual(_gap_score(complete_counts), 0)


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-session-secret"
        auth_bp = Blueprint("auth", __name__)

        @auth_bp.get("/login")
        def login():
            return "login"

        self.app.register_blueprint(auth_bp)

        @self.app.before_request
        def load_test_user():
            g.current_user = session.get("test_user")

        @self.app.get("/admin-only")
        @role_required("admin")
        def admin_only():
            return "admin"

        self.client = self.app.test_client()

    def test_admin_route_requires_login_and_admin_role(self):
        anonymous_response = self.client.get("/admin-only")
        self.assertEqual(anonymous_response.status_code, 302)
        self.assertEqual(anonymous_response.headers["Location"], "/login")

        with self.client.session_transaction() as user_session:
            user_session["test_user"] = {"role": "student"}
        student_response = self.client.get("/admin-only")
        self.assertEqual(student_response.status_code, 403)

        with self.client.session_transaction() as user_session:
            user_session["test_user"] = {"role": "admin"}
        admin_response = self.client.get("/admin-only")
        self.assertEqual(admin_response.status_code, 200)

    def test_post_without_a_valid_csrf_token_is_rejected(self):
        with patch.object(Config, "SECRET_KEY", "test-csrf-secret"):
            app = create_app()
        app.config.update(TESTING=True)
        client = app.test_client()

        login_page = client.get("/student/login")
        self.assertEqual(login_page.status_code, 200)
        self.assertRegex(login_page.get_data(as_text=True), re.compile(r'name="csrf_token"'))
        for token in ("", "not-a-token-\N{EM DASH}"):
            response = client.post(
                "/student/login",
                data={
                    "csrf_token": token,
                    "email": "student@example.test",
                    "password": "example-password",
                },
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn("form expired", response.get_data(as_text=True).lower())

    def test_login_checks_the_password_hash_and_sets_a_session(self):
        with patch.object(Config, "SECRET_KEY", "test-login-secret"):
            app = create_app()
        app.config.update(TESTING=True)
        client = app.test_client()
        login_page = client.get("/student/login")
        self.assertEqual(login_page.status_code, 200)
        with client.session_transaction() as user_session:
            csrf_token = user_session["_csrf_token"]

        class FakeCursor:
            def execute(self, _sql, _values):
                pass

            def fetchone(self):
                return {
                    "id": 42,
                    "password_hash": generate_password_hash("correct-password"),
                    "is_active": True,
                }

            def close(self):
                pass

        class FakeConnection:
            def cursor(self, **_kwargs):
                return FakeCursor()

            def close(self):
                pass

        with patch("auth_routes.get_db_connection", return_value=FakeConnection()):
            response = client.post(
                "/student/login",
                data={
                    "csrf_token": csrf_token,
                    "email": "student@example.test",
                    "password": "correct-password",
                },
            )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/student"))
        with client.session_transaction() as user_session:
            self.assertEqual(user_session["user_id"], 42)


if __name__ == "__main__":
    unittest.main()
