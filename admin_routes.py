import re

import mysql.connector
from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from auth import role_required
from db import get_db_connection
from engagement_utils import create_notification, record_activity

admin_bp = Blueprint("admin", __name__)
SUBJECT_CODE_PATTERN = re.compile(r"^[A-Z0-9_-]{2,20}$")


def _positive_id(value, field_name):
    try:
        result = int(value)
    except (TypeError, ValueError):
        abort(400, description=f"Invalid {field_name}.")
    if result < 1:
        abort(400, description=f"Invalid {field_name}.")
    return result


def _subject_form_values():
    code = request.form.get("code", "").strip().upper()
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip() or None
    if not SUBJECT_CODE_PATTERN.fullmatch(code):
        flash("Subject code must be 2–20 letters, numbers, underscores, or hyphens.", "error")
        return None
    if not name or len(name) > 120:
        flash("Subject name must be 1–120 characters.", "error")
        return None
    return code, name, description


def _topic_form_values():
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip() or None
    subject_id = _positive_id(request.form.get("subject_id"), "subject")
    try:
        display_order = int(request.form.get("display_order", "0"))
    except ValueError:
        flash("Topic order must be a number from 0 to 65535.", "error")
        return None
    if not name or len(name) > 160:
        flash("Topic name must be 1–160 characters.", "error")
        return None
    if not 0 <= display_order <= 65535:
        flash("Topic order must be a number from 0 to 65535.", "error")
        return None
    return subject_id, name, description, display_order


def _subject_and_topic_lists():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id, code, name, description
                FROM subjects
                WHERE semester = 5
                ORDER BY code
                """
            )
            subjects = cursor.fetchall()
            cursor.execute(
                """
                SELECT t.id, t.subject_id, t.name, t.description, t.display_order,
                       s.code AS subject_code, s.name AS subject_name
                FROM topics AS t
                JOIN subjects AS s ON s.id = t.subject_id
                WHERE s.semester = 5
                ORDER BY s.code, t.display_order, t.name
                """
            )
            topics = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return subjects, topics


def _change_catalog(sql, values, success_message, duplicate_message):
    connection = get_db_connection()
    changed = False
    error_shown = False
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(sql, values)
            changed = cursor.rowcount != 0
            connection.commit()
        except mysql.connector.IntegrityError as error:
            connection.rollback()
            if error.errno == 1062:
                flash(duplicate_message, "error")
                error_shown = True
            elif error.errno == 1451:
                flash("This item is in use and cannot be deleted.", "error")
                error_shown = True
            elif error.errno == 1452:
                flash("The selected subject does not exist.", "error")
                error_shown = True
            else:
                raise
        finally:
            cursor.close()
    finally:
        connection.close()
    if changed:
        flash(success_message, "success")
    elif not error_shown:
        flash("No matching item was found or no changes were made.", "error")


@admin_bp.route("/admin/subjects", methods=("GET", "POST"))
@role_required("admin")
def subjects():
    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "add_subject":
            values = _subject_form_values()
            if values is not None:
                _change_catalog(
                    """
                    INSERT INTO subjects (code, name, description, semester)
                    VALUES (%s, %s, %s, 5)
                    """,
                    values,
                    "Subject added.",
                    "That subject code or name already exists.",
                )
        elif action == "update_subject":
            subject_id = _positive_id(request.form.get("subject_id"), "subject")
            values = _subject_form_values()
            if values is not None:
                _change_catalog(
                    """
                    UPDATE subjects SET code = %s, name = %s, description = %s
                    WHERE id = %s
                    """,
                    (*values, subject_id),
                    "Subject updated.",
                    "That subject code or name already exists.",
                )
        elif action == "delete_subject":
            subject_id = _positive_id(request.form.get("subject_id"), "subject")
            _change_catalog(
                "DELETE FROM subjects WHERE id = %s",
                (subject_id,),
                "Subject deleted.",
                "Subject could not be deleted.",
            )
        elif action == "add_topic":
            values = _topic_form_values()
            if values is not None:
                _change_catalog(
                    """
                    INSERT INTO topics (subject_id, name, description, display_order)
                    VALUES (%s, %s, %s, %s)
                    """,
                    values,
                    "Topic added.",
                    "That topic already exists for the selected subject.",
                )
        elif action == "update_topic":
            topic_id = _positive_id(request.form.get("topic_id"), "topic")
            values = _topic_form_values()
            if values is not None:
                _change_catalog(
                    """
                    UPDATE topics
                    SET subject_id = %s, name = %s, description = %s, display_order = %s
                    WHERE id = %s
                    """,
                    (*values, topic_id),
                    "Topic updated.",
                    "That topic already exists for the selected subject.",
                )
        elif action == "delete_topic":
            topic_id = _positive_id(request.form.get("topic_id"), "topic")
            _change_catalog(
                "DELETE FROM topics WHERE id = %s",
                (topic_id,),
                "Topic deleted.",
                "Topic could not be deleted.",
            )
        else:
            abort(400, description="Invalid subject or topic action.")
        return redirect(url_for("admin.subjects"))

    subjects, topics = _subject_and_topic_lists()
    return render_template(
        "admin/subjects.html",
        subjects=subjects,
        topics=topics,
    )


@admin_bp.get("/admin/resources/pending")
@role_required("admin")
def pending_resources():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT r.id, r.title, r.description, r.resource_type, r.semester,
                       r.original_filename, r.created_at, s.code AS subject_code,
                       s.name AS subject_name, t.name AS topic_name,
                       u.full_name AS uploader_name, rr.id AS request_id,
                       rr.title AS request_title
                FROM resources AS r
                JOIN subjects AS s ON s.id = r.subject_id
                LEFT JOIN topics AS t ON t.id = r.topic_id
                JOIN users AS u ON u.id = r.uploader_id
                LEFT JOIN resource_contributions AS rc ON rc.resource_id = r.id
                LEFT JOIN resource_requests AS rr ON rr.id = rc.request_id
                WHERE r.status = 'pending'
                ORDER BY r.created_at ASC
                """
            )
            resources = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template("admin/pending_resources.html", resources=resources)


@admin_bp.post("/admin/resources/<int:resource_id>/review")
@role_required("admin")
def review_resource(resource_id):
    decision = request.form.get("decision", "")
    reason = request.form.get("rejection_reason", "").strip()
    if decision not in {"approved", "rejected"}:
        abort(400, description="Choose approve or reject.")
    if decision == "rejected" and not reason:
        flash("Add a reason before rejecting a resource.", "error")
        return redirect(url_for("admin.pending_resources"))
    if len(reason) > 500:
        flash("Rejection reason must be 500 characters or fewer.", "error")
        return redirect(url_for("admin.pending_resources"))

    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                """
                SELECT uploader_id, title
                FROM resources
                WHERE id = %s AND status = 'pending'
                FOR UPDATE
                """,
                (resource_id,),
            )
            pending_resource = cursor.fetchone()
            updated = 0
            if pending_resource is not None:
                if decision == "approved":
                    cursor.execute(
                        """
                        UPDATE resources
                        SET status = 'approved', approved_by = %s,
                            approved_at = CURRENT_TIMESTAMP, rejection_reason = NULL
                        WHERE id = %s AND status = 'pending'
                        """,
                        (g.current_user["id"], resource_id),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE resources
                        SET status = 'rejected', approved_by = %s,
                            approved_at = NULL, rejection_reason = %s
                        WHERE id = %s AND status = 'pending'
                        """,
                        (g.current_user["id"], reason, resource_id),
                    )
                updated = cursor.rowcount
            if updated:
                uploader_id, resource_title = pending_resource
                create_notification(
                    cursor,
                    uploader_id,
                    "resource_review",
                    f"Your resource '{resource_title}' was {decision}.",
                    (
                        url_for("resources.resource_detail", resource_id=resource_id)
                        if decision == "approved"
                        else url_for("resources.list_resources")
                    ),
                )
                record_activity(
                    cursor,
                    g.current_user["id"],
                    f"resource_{decision}",
                    "resource",
                    resource_id,
                )
                cursor.execute(
                    """
                    SELECT request_id
                    FROM resource_contributions
                    WHERE resource_id = %s AND status = 'pending'
                    FOR UPDATE
                    """,
                    (resource_id,),
                )
                contribution = cursor.fetchone()
                if contribution is not None:
                    cursor.execute(
                        """
                        UPDATE resource_contributions
                        SET status = %s, reviewed_by = %s,
                            reviewed_at = CURRENT_TIMESTAMP
                        WHERE resource_id = %s AND status = 'pending'
                        """,
                        (decision, g.current_user["id"], resource_id),
                    )
                    request_id = contribution[0]
                    if request_id is not None and decision == "approved":
                        cursor.execute(
                            """
                            SELECT requester_id, title
                            FROM resource_requests
                            WHERE id = %s AND status = 'pending'
                            FOR UPDATE
                            """,
                            (request_id,),
                        )
                        resource_request = cursor.fetchone()
                        cursor.execute(
                            """
                            UPDATE resource_requests
                            SET status = 'fulfilled', fulfilled_resource_id = %s,
                                resolved_by = %s, resolved_at = CURRENT_TIMESTAMP
                            WHERE id = %s AND status = 'pending'
                            """,
                            (resource_id, g.current_user["id"], request_id),
                        )
                        if cursor.rowcount and resource_request is not None:
                            create_notification(
                                cursor,
                                resource_request[0],
                                "request_fulfilled",
                                f"Your request '{resource_request[1]}' has been fulfilled.",
                                url_for(
                                    "resources.resource_detail",
                                    resource_id=resource_id,
                                ),
                            )
                            record_activity(
                                cursor,
                                g.current_user["id"],
                                "resource_request_fulfilled",
                                "request",
                                request_id,
                            )
                    elif request_id is not None:
                        cursor.execute(
                            """
                            SELECT requester_id, title
                            FROM resource_requests
                            WHERE id = %s AND status = 'pending'
                            """,
                            (request_id,),
                        )
                        resource_request = cursor.fetchone()
                        if resource_request is not None:
                            create_notification(
                                cursor,
                                resource_request[0],
                                "request_contribution_rejected",
                                f"A contribution for your request '{resource_request[1]}' was not approved.",
                                url_for("requests.request_board"),
                            )
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()

    if updated:
        flash(f"Resource {decision}.", "success")
    else:
        flash("Resource was not found or has already been reviewed.", "error")
    return redirect(url_for("admin.pending_resources"))


@admin_bp.get("/admin/requests")
@role_required("admin")
def resource_requests():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT rr.id, rr.title, rr.details, rr.resource_type, rr.status,
                       rr.created_at, s.code AS subject_code, s.name AS subject_name,
                       t.name AS topic_name, u.full_name AS requester_name
                FROM resource_requests AS rr
                JOIN subjects AS s ON s.id = rr.subject_id
                LEFT JOIN topics AS t ON t.id = rr.topic_id
                JOIN users AS u ON u.id = rr.requester_id
                ORDER BY CASE rr.status WHEN 'pending' THEN 0 ELSE 1 END,
                         rr.created_at DESC
                LIMIT 200
                """
            )
            requests = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template("admin/requests.html", requests=requests)


@admin_bp.post("/admin/requests/<int:request_id>/reject")
@role_required("admin")
def reject_resource_request(request_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                """
                SELECT requester_id, title
                FROM resource_requests
                WHERE id = %s AND status = 'pending'
                FOR UPDATE
                """,
                (request_id,),
            )
            resource_request = cursor.fetchone()
            updated = 0
            if resource_request is not None:
                cursor.execute(
                    """
                    UPDATE resource_requests
                    SET status = 'rejected', resolved_by = %s,
                        resolved_at = CURRENT_TIMESTAMP
                    WHERE id = %s AND status = 'pending'
                    """,
                    (g.current_user["id"], request_id),
                )
                updated = cursor.rowcount
                if updated:
                    create_notification(
                        cursor,
                        resource_request[0],
                        "request_rejected",
                        f"Your resource request '{resource_request[1]}' was rejected.",
                        url_for("requests.request_board"),
                    )
                    record_activity(
                        cursor,
                        g.current_user["id"],
                        "resource_request_rejected",
                        "request",
                        request_id,
                    )
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()

    if updated:
        flash("Resource request rejected.", "success")
    else:
        flash("Request was not found or has already been resolved.", "error")
    return redirect(url_for("admin.resource_requests"))
