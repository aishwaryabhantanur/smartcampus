from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from auth import role_required
from db import get_db_connection
from engagement_utils import record_activity

academic_bp = Blueprint("academic", __name__)


def _required_text(field, label, maximum):
    value = request.form.get(field, "").strip()
    if not value or len(value) > maximum:
        abort(400, description=f"{label} must be 1 to {maximum} characters.")
    return value


def _optional_text(field, label, maximum):
    value = request.form.get(field, "").strip() or None
    if value and len(value) > maximum:
        abort(400, description=f"{label} must be {maximum} characters or fewer.")
    return value


def _optional_subject_id():
    value = request.form.get("subject_id", "").strip()
    if not value:
        return None
    try:
        subject_id = int(value)
    except ValueError:
        abort(400, description="Choose a valid subject.")
    if subject_id < 1:
        abort(400, description="Choose a valid subject.")
    return subject_id


def _validate_subject(cursor, subject_id):
    if subject_id is None:
        return
    cursor.execute(
        "SELECT id FROM subjects WHERE id = %s AND semester = 5",
        (subject_id,),
    )
    if cursor.fetchone() is None:
        abort(400, description="Choose a valid fifth-semester subject.")


def _admin_updates_data():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id, code, name
                FROM subjects
                WHERE semester = 5
                ORDER BY code
                """
            )
            subjects = cursor.fetchall()
            cursor.execute(
                """
                SELECT a.id, a.title, a.description, a.due_date, a.created_at,
                       s.code AS subject_code
                FROM assignments AS a
                LEFT JOIN subjects AS s ON s.id = a.subject_id
                ORDER BY a.due_date DESC, a.id DESC
                LIMIT 100
                """
            )
            assignments = cursor.fetchall()
            cursor.execute(
                """
                SELECT a.id, a.title, a.message, a.created_at,
                       s.code AS subject_code
                FROM announcements AS a
                LEFT JOIN subjects AS s ON s.id = a.subject_id
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT 100
                """
            )
            announcements = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return subjects, assignments, announcements


@academic_bp.get("/admin/academic")
@role_required("admin")
def admin_updates():
    subjects, assignments, announcements = _admin_updates_data()
    return render_template(
        "admin/academic_updates.html",
        subjects=subjects,
        assignments=assignments,
        announcements=announcements,
    )


@academic_bp.post("/admin/academic/assignments")
@role_required("admin")
def create_assignment():
    title = _required_text("title", "Assignment title", 200)
    description = _optional_text("description", "Description", 5000)
    due_date_input = request.form.get("due_date", "").strip()
    try:
        due_date = date.fromisoformat(due_date_input)
    except ValueError:
        abort(400, description="Enter a valid assignment due date.")
    subject_id = _optional_subject_id()

    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            _validate_subject(cursor, subject_id)
            cursor.execute(
                """
                INSERT INTO assignments
                    (subject_id, title, description, due_date, created_by)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (subject_id, title, description, due_date, g.current_user["id"]),
            )
            assignment_id = cursor.lastrowid
            record_activity(
                cursor,
                g.current_user["id"],
                "assignment_created",
                "assignment",
                assignment_id,
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()

    flash("Assignment published.", "success")
    return redirect(url_for("academic.admin_updates"))


@academic_bp.post("/admin/academic/assignments/<int:assignment_id>/delete")
@role_required("admin")
def delete_assignment(assignment_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute("DELETE FROM assignments WHERE id = %s", (assignment_id,))
            deleted = cursor.rowcount
            if deleted:
                record_activity(
                    cursor,
                    g.current_user["id"],
                    "assignment_deleted",
                    "assignment",
                    assignment_id,
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()

    flash(
        "Assignment removed." if deleted else "Assignment was not found.",
        "success" if deleted else "error",
    )
    return redirect(url_for("academic.admin_updates"))


@academic_bp.post("/admin/academic/announcements")
@role_required("admin")
def create_announcement():
    title = _required_text("title", "Announcement title", 200)
    message = _required_text("message", "Announcement message", 5000)
    subject_id = _optional_subject_id()

    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            _validate_subject(cursor, subject_id)
            cursor.execute(
                """
                INSERT INTO announcements (subject_id, title, message, created_by)
                VALUES (%s, %s, %s, %s)
                """,
                (subject_id, title, message, g.current_user["id"]),
            )
            announcement_id = cursor.lastrowid
            record_activity(
                cursor,
                g.current_user["id"],
                "announcement_created",
                "announcement",
                announcement_id,
            )
            cursor.execute(
                """
                INSERT INTO notifications
                    (user_id, notification_type, message, target_url)
                SELECT id, 'announcement',
                       %s, %s
                FROM users
                WHERE role = 'student' AND is_active = TRUE
                """,
                (f"New announcement: {title}", url_for("auth.student_dashboard")),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()

    flash("Announcement published.", "success")
    return redirect(url_for("academic.admin_updates"))


@academic_bp.post("/admin/academic/announcements/<int:announcement_id>/delete")
@role_required("admin")
def delete_announcement(announcement_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "DELETE FROM announcements WHERE id = %s",
                (announcement_id,),
            )
            deleted = cursor.rowcount
            if deleted:
                record_activity(
                    cursor,
                    g.current_user["id"],
                    "announcement_deleted",
                    "announcement",
                    announcement_id,
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()

    flash(
        "Announcement removed." if deleted else "Announcement was not found.",
        "success" if deleted else "error",
    )
    return redirect(url_for("academic.admin_updates"))


@academic_bp.get("/academic")
@role_required("student")
def student_updates():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT a.id, a.title, a.description, a.due_date,
                       s.code AS subject_code
                FROM assignments AS a
                LEFT JOIN subjects AS s ON s.id = a.subject_id
                WHERE a.due_date >= CURRENT_DATE
                ORDER BY a.due_date, a.id DESC
                LIMIT 100
                """
            )
            assignments = cursor.fetchall()
            cursor.execute(
                """
                SELECT a.id, a.title, a.message, a.created_at,
                       s.code AS subject_code
                FROM announcements AS a
                LEFT JOIN subjects AS s ON s.id = a.subject_id
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT 100
                """
            )
            announcements = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template(
        "academic_updates.html",
        assignments=assignments,
        announcements=announcements,
    )
