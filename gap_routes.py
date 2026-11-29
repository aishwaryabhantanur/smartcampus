from flask import Blueprint, abort, render_template, request

from db import get_db_connection
from resource_routes import RESOURCE_TYPES

gaps_bp = Blueprint("gaps", __name__)
PARTIAL_RESOURCE_LIMIT = 1


def _status_for_count(count):
    if count == 0:
        return "missing"
    if count <= PARTIAL_RESOURCE_LIMIT:
        return "partial"
    return "available"


def _gap_score(counts):
    weights = {"missing": 1, "partial": 0.5, "available": 0}
    total = sum(weights[_status_for_count(count)] for count in counts.values())
    return round(total / len(RESOURCE_TYPES) * 100)


def _topic_resource_counts(cursor, topic_ids):
    if not topic_ids:
        return {}
    placeholders = ", ".join(["%s"] * len(topic_ids))
    cursor.execute(
        f"""
        SELECT topic_id, resource_type, COUNT(*) AS resource_count
        FROM resources
        WHERE status = 'approved'
          AND topic_id IN ({placeholders})
        GROUP BY topic_id, resource_type
        """,
        tuple(topic_ids),
    )
    counts = {}
    for row in cursor.fetchall():
        counts.setdefault(row["topic_id"], {})[row["resource_type"]] = row[
            "resource_count"
        ]
    return counts


@gaps_bp.get("/gaps")
def gap_index():
    selected_subject = request.args.get("subject_id", "").strip()
    subject_id = None
    if selected_subject:
        try:
            subject_id = int(selected_subject)
        except ValueError:
            abort(400, description="Invalid subject filter.")
        if subject_id < 1:
            abort(400, description="Invalid subject filter.")

    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, code, name FROM subjects WHERE semester = 5 ORDER BY code"
            )
            subjects = cursor.fetchall()
            selected = None
            topics = []
            if subject_id is not None:
                cursor.execute(
                    """
                    SELECT id, code, name
                    FROM subjects
                    WHERE id = %s AND semester = 5
                    """,
                    (subject_id,),
                )
                selected = cursor.fetchone()
                if selected is None:
                    abort(404)
                cursor.execute(
                    """
                    SELECT id, subject_id, name, display_order
                    FROM topics
                    WHERE subject_id = %s
                    ORDER BY display_order, name
                    """,
                    (subject_id,),
                )
                topics = cursor.fetchall()
                counts_by_topic = _topic_resource_counts(
                    cursor, [topic["id"] for topic in topics]
                )
                for topic in topics:
                    counts = {
                        resource_type: counts_by_topic.get(topic["id"], {}).get(
                            resource_type, 0
                        )
                        for resource_type in RESOURCE_TYPES
                    }
                    topic["gap_score"] = _gap_score(counts)
                    topic["missing_count"] = sum(
                        _status_for_count(count) == "missing"
                        for count in counts.values()
                    )
        finally:
            cursor.close()
    finally:
        connection.close()

    return render_template(
        "gaps/index.html",
        subjects=subjects,
        selected_subject=selected,
        topics=topics,
    )


@gaps_bp.get("/gaps/<int:topic_id>")
def topic_gap(topic_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT t.id, t.name AS topic_name, t.subject_id,
                       s.code AS subject_code, s.name AS subject_name
                FROM topics AS t
                JOIN subjects AS s ON s.id = t.subject_id
                WHERE t.id = %s AND s.semester = 5
                """,
                (topic_id,),
            )
            topic = cursor.fetchone()
            if topic is None:
                abort(404)
            cursor.execute(
                """
                SELECT resource_type, COUNT(*) AS resource_count
                FROM resources
                WHERE topic_id = %s AND status = 'approved'
                GROUP BY resource_type
                """,
                (topic_id,),
            )
            rows = cursor.fetchall()
            cursor.execute(
                """
                SELECT rr.id, rr.title, rr.status, rr.requester_id,
                       u.full_name AS requester_name
                FROM resource_requests AS rr
                JOIN users AS u ON u.id = rr.requester_id
                WHERE rr.topic_id = %s AND rr.status = 'pending'
                ORDER BY rr.created_at DESC
                LIMIT 20
                """,
                (topic_id,),
            )
            pending_requests = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()

    found_counts = {row["resource_type"]: row["resource_count"] for row in rows}
    categories = []
    counts = {}
    for resource_type, label in RESOURCE_TYPES.items():
        count = found_counts.get(resource_type, 0)
        counts[resource_type] = count
        categories.append(
            {
                "key": resource_type,
                "label": label,
                "count": count,
                "status": _status_for_count(count),
            }
        )
    return render_template(
        "gaps/topic.html",
        topic=topic,
        categories=categories,
        gap_score=_gap_score(counts),
        pending_requests=pending_requests,
    )
