from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from auth import role_required
from db import get_db_connection
from engagement_utils import notify_admins, record_activity
from resource_routes import RESOURCE_TYPES

requests_bp = Blueprint("requests", __name__)


@requests_bp.post("/requests")
@role_required("student")
def create_request():
    try:
        subject_id = int(request.form.get("subject_id", ""))
        topic_id = int(request.form.get("topic_id", ""))
    except ValueError:
        abort(400, description="Choose a valid subject and topic.")
    if subject_id < 1 or topic_id < 1:
        abort(400, description="Choose a valid subject and topic.")

    resource_type = request.form.get("resource_type", "").strip()
    if resource_type not in RESOURCE_TYPES:
        abort(400, description="Choose a valid resource category.")
    details = request.form.get("details", "").strip() or None
    if details and len(details) > 2000:
        abort(400, description="Request details must be 2,000 characters or fewer.")

    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT t.id, t.name AS topic_name
                FROM topics AS t
                JOIN subjects AS s ON s.id = t.subject_id
                WHERE t.id = %s AND t.subject_id = %s
                  AND s.semester = 5
                """,
                (topic_id, subject_id),
            )
            topic = cursor.fetchone()
            if topic is None:
                abort(400, description="The topic does not belong to that subject.")

            cursor.execute(
                """
                SELECT COUNT(*) AS resource_count
                FROM resources
                WHERE subject_id = %s AND topic_id = %s
                  AND resource_type = %s AND status = 'approved'
                """,
                (subject_id, topic_id, resource_type),
            )
            resource_count = cursor.fetchone()["resource_count"]
            if resource_count >= 2:
                flash("This category is already marked available for the topic.", "info")
                return redirect(url_for("gaps.topic_gap", topic_id=topic_id))

            cursor.execute(
                """
                SELECT id FROM resource_requests
                WHERE requester_id = %s AND topic_id = %s
                  AND resource_type = %s AND status = 'pending'
                LIMIT 1
                """,
                (g.current_user["id"], topic_id, resource_type),
            )
            if cursor.fetchone() is not None:
                flash("You already have a pending request for this category.", "info")
                return redirect(url_for("gaps.topic_gap", topic_id=topic_id))

            title = f"{RESOURCE_TYPES[resource_type]} for {topic['topic_name']}"
            cursor.execute(
                """
                INSERT INTO resource_requests
                    (requester_id, subject_id, topic_id, resource_type, title, details)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    g.current_user["id"],
                    subject_id,
                    topic_id,
                    resource_type,
                    title,
                    details,
                ),
            )
            request_id = cursor.lastrowid
            notify_admins(
                cursor,
                "request_new",
                f"New resource request: {title}",
                url_for("admin.resource_requests"),
            )
            record_activity(
                cursor,
                g.current_user["id"],
                "resource_request_created",
                "request",
                request_id,
            )
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()

    flash("Your resource request was posted.", "success")
    return redirect(url_for("gaps.topic_gap", topic_id=topic_id))


@requests_bp.get("/requests")
@role_required("student")
def request_board():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT rr.id, rr.title, rr.details, rr.resource_type, rr.status,
                       rr.created_at, s.code AS subject_code, s.name AS subject_name,
                       t.name AS topic_name, r.title AS fulfilled_title
                FROM resource_requests AS rr
                JOIN subjects AS s ON s.id = rr.subject_id
                LEFT JOIN topics AS t ON t.id = rr.topic_id
                LEFT JOIN resources AS r ON r.id = rr.fulfilled_resource_id
                WHERE rr.requester_id = %s
                ORDER BY rr.created_at DESC
                LIMIT 100
                """,
                (g.current_user["id"],),
            )
            my_requests = cursor.fetchall()
            cursor.execute(
                """
                SELECT rr.id, rr.title, rr.details, rr.resource_type, rr.created_at,
                       s.code AS subject_code, s.name AS subject_name,
                       t.name AS topic_name, u.full_name AS requester_name
                FROM resource_requests AS rr
                JOIN subjects AS s ON s.id = rr.subject_id
                LEFT JOIN topics AS t ON t.id = rr.topic_id
                JOIN users AS u ON u.id = rr.requester_id
                WHERE rr.status = 'pending' AND rr.requester_id != %s
                ORDER BY rr.created_at DESC
                LIMIT 100
                """,
                (g.current_user["id"],),
            )
            open_requests = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template(
        "requests/board.html",
        my_requests=my_requests,
        open_requests=open_requests,
        resource_types=RESOURCE_TYPES,
    )


@requests_bp.get("/requests/<int:request_id>/contribute")
@role_required("student")
def contribute_to_request(request_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id, requester_id, status
                FROM resource_requests
                WHERE id = %s
                """,
                (request_id,),
            )
            resource_request = cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()

    if (
        resource_request is None
        or resource_request["status"] != "pending"
        or resource_request["requester_id"] == g.current_user["id"]
    ):
        abort(404)
    return redirect(
        url_for("resources.upload_resource", request_id=resource_request["id"])
    )
