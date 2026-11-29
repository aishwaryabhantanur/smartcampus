import re

import mysql.connector
from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from auth import login_required, role_required
from db import get_db_connection

auth_bp = Blueprint("auth", __name__)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _dashboard_url(role):
    endpoint = "auth.admin_dashboard" if role == "admin" else "auth.student_dashboard"
    return url_for(endpoint)


@auth_bp.route("/register", methods=("GET", "POST"))
def register():
    if g.current_user is not None:
        return redirect(_dashboard_url(g.current_user["role"]))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        department = request.form.get("department", "").strip() or None
        semester_input = request.form.get("semester", "").strip()

        errors = []
        if not full_name or len(full_name) > 120:
            errors.append("Enter your name (up to 120 characters).")
        if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
            errors.append("Enter a valid email address.")
        if len(password) < 8 or len(password) > 128:
            errors.append("Password must be between 8 and 128 characters.")
        if password != confirm_password:
            errors.append("The passwords do not match.")
        if department and len(department) > 120:
            errors.append("Department must be 120 characters or fewer.")

        semester = None
        if semester_input:
            try:
                semester = int(semester_input)
            except ValueError:
                errors.append("Semester must be a number from 1 to 12.")
            else:
                if not 1 <= semester <= 12:
                    errors.append("Semester must be a number from 1 to 12.")

        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("auth/register.html")

        connection = get_db_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    """
                    INSERT INTO users
                        (full_name, email, password_hash, role, department, semester)
                    VALUES (%s, %s, %s, 'student', %s, %s)
                    """,
                    (
                        full_name,
                        email,
                        generate_password_hash(password),
                        department,
                        semester,
                    ),
                )
                connection.commit()
            except mysql.connector.IntegrityError as error:
                connection.rollback()
                if error.errno == 1062:
                    flash("An account with that email already exists.", "error")
                    return render_template("auth/register.html")
                raise
            finally:
                cursor.close()
        finally:
            connection.close()

        flash("Your student account is ready. Please log in.", "success")
        return redirect(url_for("auth.student_login"))

    return render_template("auth/register.html")


@auth_bp.get("/login")
def login():
    if g.current_user is not None:
        return redirect(_dashboard_url(g.current_user["role"]))
    return render_template("auth/login.html")


def _login_for_role(role):
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if (
            len(email) > 254
            or not EMAIL_PATTERN.fullmatch(email)
            or not password
            or len(password) > 128
        ):
            flash(f"{role.title()} email or password is incorrect.", "error")
            return render_template(f"auth/{role}_login.html")

        connection = get_db_connection()
        try:
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    """
                    SELECT id, password_hash, is_active
                    FROM users
                    WHERE email = %s AND role = %s
                    """,
                    (email, role),
                )
                user = cursor.fetchone()
            finally:
                cursor.close()
        finally:
            connection.close()

        if (
            user is None
            or not user["is_active"]
            or not check_password_hash(user["password_hash"], password)
        ):
            flash(f"{role.title()} email or password is incorrect.", "error")
            return render_template(f"auth/{role}_login.html")

        session.clear()
        session["user_id"] = user["id"]
        session.permanent = True
        flash("Welcome back!", "success")
        return redirect(_dashboard_url(role))

    return render_template(f"auth/{role}_login.html")


@auth_bp.route("/student/login", methods=("GET", "POST"))
def student_login():
    if g.current_user is not None:
        return redirect(_dashboard_url(g.current_user["role"]))
    return _login_for_role("student")


@auth_bp.route("/admin/login", methods=("GET", "POST"))
def admin_login():
    if g.current_user is not None:
        return redirect(_dashboard_url(g.current_user["role"]))
    return _login_for_role("admin")


@auth_bp.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.index"))


@auth_bp.get("/dashboard")
@login_required
def dashboard():
    return redirect(_dashboard_url(g.current_user["role"]))


@auth_bp.get("/student")
@role_required("student")
def student_dashboard():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM resources
                     WHERE uploader_id = %s AND status = 'approved')
                        AS approved_uploads,
                    (SELECT COUNT(*) FROM resources
                     WHERE uploader_id = %s AND status = 'pending')
                        AS pending_uploads,
                    (SELECT COUNT(*) FROM resource_requests
                     WHERE requester_id = %s AND status = 'pending')
                        AS open_requests
                """,
                (
                    g.current_user["id"],
                    g.current_user["id"],
                    g.current_user["id"],
                ),
            )
            metrics = cursor.fetchone()
            cursor.execute(
                """
                SELECT id, message, target_url, is_read, created_at
                FROM notifications
                WHERE user_id = %s
                ORDER BY created_at DESC, id DESC
                LIMIT 5
                """,
                (g.current_user["id"],),
            )
            recent_notifications = cursor.fetchall()
            cursor.execute(
                """
                SELECT a.id, a.title, a.description, a.due_date,
                       s.code AS subject_code
                FROM assignments AS a
                LEFT JOIN subjects AS s ON s.id = a.subject_id
                WHERE a.due_date >= CURRENT_DATE
                ORDER BY a.due_date, a.id DESC
                LIMIT 5
                """
            )
            upcoming_assignments = cursor.fetchall()
            cursor.execute(
                """
                SELECT a.id, a.title, a.message, a.created_at,
                       s.code AS subject_code
                FROM announcements AS a
                LEFT JOIN subjects AS s ON s.id = a.subject_id
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT 5
                """
            )
            recent_announcements = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template(
        "auth/student_dashboard.html",
        metrics=metrics,
        recent_notifications=recent_notifications,
        upcoming_assignments=upcoming_assignments,
        recent_announcements=recent_announcements,
    )


@auth_bp.get("/admin")
@role_required("admin")
def admin_dashboard():
    return render_template("auth/admin_dashboard.html")
