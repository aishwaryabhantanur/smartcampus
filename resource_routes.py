import hashlib
import mimetypes
from pathlib import Path
import re
from uuid import uuid4

import mysql.connector
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from werkzeug.utils import secure_filename

from auth import login_required, role_required
from db import get_db_connection
from engagement_utils import (
    create_notification,
    notify_admins,
    record_activity,
)
from smart_features import classify_resource, parse_resource_search, title_similarity

resources_bp = Blueprint("resources", __name__)
RESOURCE_TYPES = {
    "notes": "Notes",
    "previous_questions": "Previous Questions",
    "solved_problems": "Solved Problems",
    "reference_material": "Reference Material",
}
ALLOWED_EXTENSIONS = {"pdf", "txt", "doc", "docx", "ppt", "pptx"}
OFFICE_BINARY_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")


def _catalog():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, code, name FROM subjects WHERE semester = 5 ORDER BY code"
            )
            subjects = cursor.fetchall()
            cursor.execute(
                """
                SELECT t.id, t.subject_id, t.name, s.code AS subject_code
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


def _render_upload_form(status=200, linked_request=None):
    subjects, topics = _catalog()
    return render_template(
        "resources/upload.html",
        subjects=subjects,
        topics=topics,
        resource_types=RESOURCE_TYPES,
        linked_request=linked_request,
    ), status


def _valid_file_content(upload, extension):
    upload.stream.seek(0)
    signature = upload.stream.read(8)
    upload.stream.seek(0)

    if not signature:
        return False
    if extension == "pdf":
        return signature.startswith(b"%PDF-")
    if extension in {"docx", "pptx"}:
        return signature.startswith(b"PK\x03\x04")
    if extension in {"doc", "ppt"}:
        return signature.startswith(OFFICE_BINARY_SIGNATURE)
    if extension == "txt":
        try:
            upload.stream.read(8192).decode("utf-8")
        except UnicodeDecodeError:
            upload.stream.seek(0)
            return False
        upload.stream.seek(0)
        return True
    return False


def _file_sha256(stream):
    digest = hashlib.sha256()
    stream.seek(0)
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    stream.seek(0)
    return digest.hexdigest()


def _clean_tags(value):
    tags = []
    for tag in value.split(","):
        normalized = tag.strip().lower()
        if not normalized:
            continue
        if len(normalized) > 64 or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", normalized):
            return None
        if normalized not in tags:
            tags.append(normalized)
    if len(tags) > 10:
        return None
    return tags


def _load_pending_request(request_id, contributor_id, allow_requester=False):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT rr.id, rr.requester_id, rr.subject_id, rr.topic_id,
                       rr.resource_type, rr.title, t.name AS topic_name,
                       s.code AS subject_code
                FROM resource_requests AS rr
                JOIN subjects AS s ON s.id = rr.subject_id
                JOIN topics AS t ON t.id = rr.topic_id
                WHERE rr.id = %s AND rr.status = 'pending'
                """,
                (request_id,),
            )
            linked_request = cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()

    if (
        linked_request is None
        or (
            not allow_requester
            and linked_request["requester_id"] == contributor_id
        )
    ):
        abort(404)
    return linked_request


@resources_bp.post("/resources/classify")
@login_required
def suggest_resource_classification():
    if g.current_user["role"] not in {"student", "admin"}:
        abort(403)
    upload = request.files.get("resource_file")
    content_text = ""
    if upload and Path(upload.filename or "").suffix.lower() == ".txt":
        content_text = upload.stream.read(8192).decode("utf-8", errors="ignore")
        upload.stream.seek(0)

    subjects, topics = _catalog()
    suggestions = classify_resource(
        {
            "title": request.form.get("title", ""),
            "description": request.form.get("description", ""),
            "filename": upload.filename if upload else "",
            "text": content_text,
        },
        subjects,
        topics,
    )
    return jsonify(suggestions=suggestions)


@resources_bp.get("/resources")
def list_resources():
    query = request.args.get("q", "").strip()
    if len(query) > 100:
        abort(400, description="Search text must be 100 characters or fewer.")

    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, code, name FROM subjects WHERE semester = 5 ORDER BY code"
            )
            subjects = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()

    parsed_search = parse_resource_search(query, subjects)
    subject_input = request.args.get("subject_id", "").strip()
    semester_input = request.args.get("semester", "").strip()
    resource_type = request.args.get("type", "").strip()

    filters = ["r.status = 'approved'", "s.semester = 5"]
    values = []

    if subject_input:
        try:
            subject_id = int(subject_input)
        except ValueError:
            abort(400, description="Invalid subject filter.")
        if subject_id < 1:
            abort(400, description="Invalid subject filter.")
        filters.append("r.subject_id = %s")
        values.append(subject_id)
    elif parsed_search["subject_id"] is not None:
        filters.append("r.subject_id = %s")
        values.append(parsed_search["subject_id"])

    if semester_input:
        try:
            semester = int(semester_input)
        except ValueError:
            abort(400, description="Invalid semester filter.")
        if not 1 <= semester <= 12:
            abort(400, description="Invalid semester filter.")
        filters.append("r.semester = %s")
        values.append(semester)
    elif parsed_search["semester"] is not None:
        filters.append("r.semester = %s")
        values.append(parsed_search["semester"])

    if resource_type:
        if resource_type not in RESOURCE_TYPES:
            abort(400, description="Invalid resource type filter.")
        filters.append("r.resource_type = %s")
        values.append(resource_type)
    elif parsed_search["resource_type"]:
        filters.append("r.resource_type = %s")
        values.append(parsed_search["resource_type"])

    interest_subject_id = parsed_search["subject_id"]
    if subject_input:
        interest_subject_id = subject_id

    keywords = parsed_search["keywords"]
    if keywords:
        for keyword in keywords.split():
            filters.append(
                "(r.title LIKE %s OR r.description LIKE %s "
                "OR s.name LIKE %s OR s.code LIKE %s OR t.name LIKE %s "
                "OR EXISTS (SELECT 1 FROM resource_tags AS rt "
                "WHERE rt.resource_id = r.id AND rt.tag LIKE %s))"
            )
            like_query = f"%{keyword}%"
            values.extend([like_query] * 6)

    sql = f"""
        SELECT r.id, r.subject_id, r.title, r.description, r.resource_type, r.semester,
               r.original_filename, r.created_at, s.code AS subject_code,
               s.name AS subject_name, t.name AS topic_name,
               u.full_name AS uploader_name
        FROM resources AS r
        JOIN subjects AS s ON s.id = r.subject_id
        LEFT JOIN topics AS t ON t.id = r.topic_id
        JOIN users AS u ON u.id = r.uploader_id
        WHERE {' AND '.join(filters)}
        ORDER BY r.created_at DESC
        LIMIT 100
    """

    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(sql, tuple(values))
            resources = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()

    if (
        g.current_user is not None
        and g.current_user["role"] == "student"
        and (query or subject_input or semester_input or resource_type)
    ):
        searched_subject_ids = (
            [interest_subject_id]
            if interest_subject_id is not None
            else list(dict.fromkeys(resource["subject_id"] for resource in resources))[:3]
        )
        if searched_subject_ids:
            connection = get_db_connection()
            try:
                cursor = connection.cursor()
                try:
                    cursor.executemany(
                        """
                        INSERT INTO activity_logs
                            (actor_id, action, entity_type, entity_id)
                        VALUES (%s, 'resource_search', 'subject', %s)
                        """,
                        [
                            (g.current_user["id"], searched_subject_id)
                            for searched_subject_id in searched_subject_ids
                        ],
                    )
                    connection.commit()
                finally:
                    cursor.close()
            finally:
                connection.close()

    return render_template(
        "resources/list.html",
        resources=resources,
        subjects=subjects,
        resource_types=RESOURCE_TYPES,
        parsed_search=parsed_search,
    )


@resources_bp.route("/resources/upload", methods=("GET", "POST"))
@login_required
def upload_resource():
    user_role = g.current_user["role"]
    if user_role not in {"student", "admin"}:
        abort(403)

    if request.method == "GET":
        request_input = request.args.get("request_id", "").strip()
        if user_role == "admin" and not request_input:
            abort(403)
        linked_request = None
        if request_input:
            try:
                request_id = int(request_input)
            except ValueError:
                abort(400, description="Invalid resource request.")
            if request_id < 1:
                abort(400, description="Invalid resource request.")
            linked_request = _load_pending_request(
                request_id,
                g.current_user["id"],
                allow_requester=user_role == "admin",
            )
        return _render_upload_form(linked_request=linked_request)

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip() or None
    subject_input = request.form.get("subject_id", "").strip()
    topic_input = request.form.get("topic_id", "").strip()
    resource_type = request.form.get("resource_type", "").strip()
    semester_input = request.form.get("semester", "").strip()
    tags_input = request.form.get("tags", "")
    request_input = request.form.get("request_id", "").strip()
    upload = request.files.get("resource_file")

    errors = []
    linked_request = None
    request_id = None
    if user_role == "admin" and not request_input:
        abort(403)
    if request_input:
        try:
            request_id = int(request_input)
        except ValueError:
            errors.append("Invalid resource request.")
        else:
            if request_id < 1:
                request_id = None
                errors.append("Invalid resource request.")
            else:
                linked_request = _load_pending_request(
                    request_id,
                    g.current_user["id"],
                    allow_requester=user_role == "admin",
                )

    if not title or len(title) > 200:
        errors.append("Enter a title of 1 to 200 characters.")
    if description and len(description) > 5000:
        errors.append("Description must be 5,000 characters or fewer.")

    try:
        subject_id = int(subject_input)
        if subject_id < 1:
            raise ValueError
    except ValueError:
        subject_id = None
        errors.append("Choose a valid subject.")

    topic_id = None
    if topic_input:
        try:
            topic_id = int(topic_input)
            if topic_id < 1:
                raise ValueError
        except ValueError:
            topic_id = None
            errors.append("Choose a valid topic.")

    if resource_type not in RESOURCE_TYPES:
        errors.append("Choose a valid resource category.")

    tags = _clean_tags(tags_input)
    if tags is None:
        errors.append("Tags must be comma-separated letters, numbers, or hyphens (up to 10).")

    semester = None
    if semester_input:
        try:
            semester = int(semester_input)
        except ValueError:
            errors.append("Semester must be a number from 1 to 12.")
        else:
            if not 1 <= semester <= 12:
                errors.append("Semester must be a number from 1 to 12.")

    safe_original_name = secure_filename(upload.filename) if upload else ""
    extension = Path(safe_original_name).suffix.lower().lstrip(".")
    if upload is None or not safe_original_name:
        errors.append("Choose a file to upload.")
    elif extension not in ALLOWED_EXTENSIONS:
        errors.append("Allowed files: PDF, TXT, DOC, DOCX, PPT, and PPTX.")
    else:
        upload.stream.seek(0, 2)
        file_size = upload.stream.tell()
        upload.stream.seek(0)
        if file_size > current_app.config["RESOURCE_MAX_BYTES"]:
            errors.append("The file must be 16 MB or smaller.")
        elif not _valid_file_content(upload, extension):
            errors.append("The file content does not match its file type.")
        if len(safe_original_name) > 255:
            errors.append("The file name is too long.")

    if errors:
        for error in errors:
            flash(error, "error")
        return _render_upload_form(400, linked_request)

    file_hash = _file_sha256(upload.stream)
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT id FROM subjects WHERE id = %s AND semester = 5",
                (subject_id,),
            )
            if cursor.fetchone() is None:
                flash("That subject is no longer available.", "error")
                return _render_upload_form(400)
            if topic_id is not None:
                cursor.execute(
                    "SELECT id FROM topics WHERE id = %s AND subject_id = %s",
                    (topic_id, subject_id),
                )
                if cursor.fetchone() is None:
                    flash("Choose a topic that belongs to the selected subject.", "error")
                    return _render_upload_form(400, linked_request)
            if linked_request is not None and (
                subject_id != linked_request["subject_id"]
                or topic_id != linked_request["topic_id"]
                or resource_type != linked_request["resource_type"]
            ):
                flash("A request contribution must match its subject, topic, and category.", "error")
                return _render_upload_form(400, linked_request)

            cursor.execute(
                """
                SELECT id FROM resources
                WHERE file_hash = %s AND status IN ('pending', 'approved')
                LIMIT 1
                """,
                (file_hash,),
            )
            duplicate = cursor.fetchone()
            if duplicate is not None:
                flash(
                    "An identical file has already been uploaded and is pending or approved.",
                    "error",
                )
                return _render_upload_form(409, linked_request)

            cursor.execute(
                """
                SELECT title FROM resources
                WHERE subject_id = %s AND status = 'approved'
                ORDER BY created_at DESC
                LIMIT 100
                """,
                (subject_id,),
            )
            similar_titles = [
                row[0]
                for row in cursor.fetchall()
                if title_similarity(title, row[0]) >= 0.65
            ]
            if similar_titles:
                flash(
                    "Similar resource title found: "
                    + ", ".join(similar_titles[:3])
                    + ". Check before submitting.",
                    "warning",
                )
        finally:
            cursor.close()
    finally:
        connection.close()

    storage_name = f"{uuid4().hex}.{extension}"
    storage_path = Path(current_app.config["UPLOAD_FOLDER"]) / storage_name
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    connection = None
    cursor = None
    try:
        upload.save(storage_path)
        connection = get_db_connection()
        cursor = connection.cursor()
        if linked_request is not None:
            if user_role == "admin":
                cursor.execute(
                    """
                    SELECT id
                    FROM resource_requests
                    WHERE id = %s AND status = 'pending'
                    FOR UPDATE
                    """,
                    (request_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT id
                    FROM resource_requests
                    WHERE id = %s AND status = 'pending' AND requester_id != %s
                    FOR UPDATE
                    """,
                    (request_id, g.current_user["id"]),
                )
            if cursor.fetchone() is None:
                connection.rollback()
                storage_path.unlink()
                flash("That request is no longer open for contributions.", "error")
                if user_role == "admin":
                    return redirect(url_for("admin.resource_requests"))
                return redirect(url_for("requests.request_board"))
        cursor.execute(
            """
            INSERT INTO resources
                (uploader_id, subject_id, topic_id, title, description,
                 resource_type, semester, original_filename, storage_path,
                 mime_type, file_size_bytes, file_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                g.current_user["id"],
                subject_id,
                topic_id,
                title,
                description,
                resource_type,
                semester,
                safe_original_name,
                storage_name,
                mimetypes.guess_type(safe_original_name)[0]
                or "application/octet-stream",
                file_size,
                file_hash,
            ),
        )
        resource_id = cursor.lastrowid
        record_activity(
            cursor,
            g.current_user["id"],
            "resource_uploaded",
            "resource",
            resource_id,
        )
        notify_admins(
            cursor,
            "resource_pending",
            f"New resource awaiting review: {title}",
            url_for("admin.pending_resources"),
        )
        if tags:
            cursor.executemany(
                "INSERT INTO resource_tags (resource_id, tag) VALUES (%s, %s)",
                [(resource_id, tag) for tag in tags],
            )
        if linked_request is not None:
            cursor.execute(
                """
                INSERT INTO resource_contributions
                    (request_id, resource_id, contributor_id, contributor_note)
                VALUES (%s, %s, %s, %s)
                """,
                (request_id, resource_id, g.current_user["id"], description),
            )
            create_notification(
                cursor,
                linked_request["requester_id"],
                "request_contribution",
                f"A contribution for your request '{linked_request['title']}' is awaiting review.",
                url_for("requests.request_board"),
            )
            record_activity(
                cursor,
                g.current_user["id"],
                "request_contribution_submitted",
                "resource",
                resource_id,
            )
        connection.commit()
    except (OSError, mysql.connector.Error):
        if storage_path.exists():
            storage_path.unlink()
        if connection is not None:
            connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()

    if linked_request is not None:
        if user_role == "admin":
            flash("Resource uploaded for review.", "success")
            flash("Review the upload to approve it and fulfill the request.", "info")
            return redirect(url_for("admin.pending_resources"))
        flash("Your contribution was submitted for admin review.", "success")
        return redirect(url_for("requests.request_board"))
    flash("Resource uploaded for admin review.", "success")
    return redirect(url_for("resources.list_resources"))


def _get_visible_resource(resource_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT r.*, s.code AS subject_code, s.name AS subject_name,
                       t.name AS topic_name, u.full_name AS uploader_name
                FROM resources AS r
                JOIN subjects AS s ON s.id = r.subject_id
                LEFT JOIN topics AS t ON t.id = r.topic_id
                JOIN users AS u ON u.id = r.uploader_id
                WHERE r.id = %s
                """,
                (resource_id,),
            )
            resource = cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()

    if resource is None:
        abort(404)
    if resource["status"] != "approved" and (
        g.current_user is None or g.current_user["role"] != "admin"
    ):
        abort(404)
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT tag FROM resource_tags WHERE resource_id = %s ORDER BY tag",
                (resource_id,),
            )
            resource["tags"] = [row[0] for row in cursor.fetchall()]
        finally:
            cursor.close()
    finally:
        connection.close()
    return resource


@resources_bp.get("/resources/<int:resource_id>")
def resource_detail(resource_id):
    resource = _get_visible_resource(resource_id)
    resource.update(
        average_rating=0,
        rating_count=0,
        reviews=[],
        my_rating=None,
    )
    if resource["status"] == "approved":
        connection = get_db_connection()
        try:
            cursor = connection.cursor(dictionary=True)
            try:
                viewer_id = (
                    g.current_user["id"] if g.current_user is not None else None
                )
                cursor.execute(
                    "INSERT INTO resource_views (resource_id, viewer_id) VALUES (%s, %s)",
                    (resource_id, viewer_id),
                )
                cursor.execute(
                    """
                    SELECT COALESCE(AVG(rating), 0) AS average_rating,
                           COUNT(*) AS rating_count
                    FROM resource_ratings
                    WHERE resource_id = %s
                    """,
                    (resource_id,),
                )
                resource.update(cursor.fetchone())
                cursor.execute(
                    """
                    SELECT rr.rating, rr.feedback, rr.updated_at,
                           u.full_name AS reviewer_name
                    FROM resource_ratings AS rr
                    JOIN users AS u ON u.id = rr.user_id
                    WHERE rr.resource_id = %s AND rr.feedback IS NOT NULL
                      AND rr.feedback != ''
                    ORDER BY rr.updated_at DESC, rr.id DESC
                    LIMIT 20
                    """,
                    (resource_id,),
                )
                resource["reviews"] = cursor.fetchall()
                if g.current_user is not None and g.current_user["role"] == "student":
                    cursor.execute(
                        """
                        SELECT rating, feedback
                        FROM resource_ratings
                        WHERE resource_id = %s AND user_id = %s
                        """,
                        (resource_id, g.current_user["id"]),
                    )
                    resource["my_rating"] = cursor.fetchone()
                connection.commit()
            finally:
                cursor.close()
        finally:
            connection.close()
    return render_template("resources/detail.html", resource=resource)


@resources_bp.post("/resources/<int:resource_id>/rating")
@role_required("student")
def rate_resource(resource_id):
    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        flash("Choose a rating from 1 to 5.", "error")
        return redirect(url_for("resources.resource_detail", resource_id=resource_id))
    if not 1 <= rating <= 5:
        flash("Choose a rating from 1 to 5.", "error")
        return redirect(url_for("resources.resource_detail", resource_id=resource_id))

    feedback = request.form.get("feedback", "").strip() or None
    if feedback and len(feedback) > 2000:
        flash("Feedback must be 2,000 characters or fewer.", "error")
        return redirect(url_for("resources.resource_detail", resource_id=resource_id))

    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT id FROM resources WHERE id = %s AND status = 'approved'",
                (resource_id,),
            )
            if cursor.fetchone() is None:
                abort(404)
            cursor.execute(
                """
                INSERT INTO resource_ratings (resource_id, user_id, rating, feedback)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    rating = VALUES(rating),
                    feedback = VALUES(feedback),
                    updated_at = CURRENT_TIMESTAMP
                """,
                (resource_id, g.current_user["id"], rating, feedback),
            )
            record_activity(
                cursor,
                g.current_user["id"],
                "resource_rated",
                "resource",
                resource_id,
            )
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()

    flash("Your rating and feedback were saved.", "success")
    return redirect(url_for("resources.resource_detail", resource_id=resource_id))


@resources_bp.get("/resources/<int:resource_id>/download")
def download_resource(resource_id):
    resource = _get_visible_resource(resource_id)
    response = send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        resource["storage_path"],
        as_attachment=True,
        download_name=resource["original_filename"],
    )
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            actor_id = (
                g.current_user["id"] if g.current_user is not None else None
            )
            record_activity(
                cursor,
                actor_id,
                "resource_download",
                "resource",
                resource_id,
            )
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()
    return response
