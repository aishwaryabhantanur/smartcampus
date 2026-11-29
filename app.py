import hmac
import logging
import secrets
from datetime import timedelta

from flask import Flask, abort, g, render_template, request, session
from werkzeug.exceptions import RequestEntityTooLarge

from config import Config
from db import get_db_connection


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.logger.setLevel(logging.INFO)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is missing. Set it in the project .env file."
        )

    from routes import main_bp
    from auth_routes import auth_bp
    from admin_routes import admin_bp
    from academic_routes import academic_bp
    from engagement_routes import engagement_bp
    from gap_routes import gaps_bp
    from phase5_routes import phase5_bp
    from request_routes import requests_bp
    from resource_routes import resources_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(academic_bp)
    app.register_blueprint(engagement_bp)
    app.register_blueprint(gaps_bp)
    app.register_blueprint(phase5_bp)
    app.register_blueprint(requests_bp)
    app.register_blueprint(resources_bp)

    @app.before_request
    def load_logged_in_user():
        g.current_user = None
        token = session.get("_csrf_token")
        if token is None:
            token = secrets.token_urlsafe(32)
            session["_csrf_token"] = token
        g.csrf_token = token

        user_id = session.get("user_id")
        if user_id is not None:
            connection = get_db_connection()
            try:
                cursor = connection.cursor(dictionary=True)
                try:
                    cursor.execute(
                        """
                        SELECT u.id, u.full_name, u.email, u.role, u.is_active,
                               (SELECT COUNT(*)
                                FROM notifications AS n
                                WHERE n.user_id = u.id AND n.is_read = FALSE)
                                   AS unread_notifications
                        FROM users AS u
                        WHERE u.id = %s
                        """,
                        (user_id,),
                    )
                    user = cursor.fetchone()
                finally:
                    cursor.close()
            finally:
                connection.close()

            if user is None or not user["is_active"]:
                session.clear()
            else:
                g.current_user = user

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            submitted_token = request.form.get("csrf_token")
            if submitted_token is None:
                submitted_token = request.headers.get("X-CSRF-Token", "")
            if (
                not submitted_token
                or not submitted_token.isascii()
                or not hmac.compare_digest(token, submitted_token)
            ):
                abort(400, description="The form expired. Refresh the page and try again.")

    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token": g.csrf_token}

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("errors/400.html", error=error), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(error):
        return render_template("errors/413.html"), 413

    @app.errorhandler(500)
    def internal_server_error(_error):
        return render_template("errors/500.html"), 500

    return app