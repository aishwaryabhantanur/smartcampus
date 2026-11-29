from flask import Blueprint, g, render_template

from db import get_db_connection

phase5_bp = Blueprint("phase5", __name__)


def recommendation_reason(resource, preferred_subjects, preferred_topics):
    if resource["topic_id"] in preferred_topics:
        return "Because you viewed this topic"
    if resource["subject_id"] in preferred_subjects:
        return "Based on your subject searches and views"
    return "Popular across campus"


@phase5_bp.get("/recommendations")
def recommendations():
    preferred_subjects = []
    preferred_topics = []
    if g.current_user is not None:
        connection = get_db_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    """
                    SELECT subject_id, SUM(signal_count) AS interest_score
                    FROM (
                        SELECT r.subject_id, COUNT(*) AS signal_count
                        FROM resource_views AS rv
                        JOIN resources AS r ON r.id = rv.resource_id
                        WHERE rv.viewer_id = %s
                          AND rv.viewed_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 90 DAY)
                          AND r.status = 'approved'
                        GROUP BY r.subject_id
                        UNION ALL
                        SELECT al.entity_id AS subject_id, COUNT(*) * 2 AS signal_count
                        FROM activity_logs AS al
                        WHERE al.actor_id = %s
                          AND al.action = 'resource_search'
                          AND al.entity_type = 'subject'
                          AND al.entity_id IS NOT NULL
                          AND al.created_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 90 DAY)
                        GROUP BY al.entity_id
                    ) AS subject_signals
                    GROUP BY subject_id
                    ORDER BY interest_score DESC
                    LIMIT 3
                    """,
                    (g.current_user["id"], g.current_user["id"]),
                )
                preferred_subjects = [row[0] for row in cursor.fetchall()]
                cursor.execute(
                    """
                    SELECT r.topic_id, COUNT(*) AS topic_views
                    FROM resource_views AS rv
                    JOIN resources AS r ON r.id = rv.resource_id
                    WHERE rv.viewer_id = %s
                      AND rv.viewed_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 90 DAY)
                      AND r.status = 'approved'
                      AND r.topic_id IS NOT NULL
                    GROUP BY r.topic_id
                    ORDER BY topic_views DESC, r.topic_id
                    LIMIT 5
                    """,
                    (g.current_user["id"],),
                )
                preferred_topics = [row[0] for row in cursor.fetchall()]
            finally:
                cursor.close()
        finally:
            connection.close()

    parameters = []
    ordering_parts = []
    if preferred_topics:
        placeholders = ", ".join(["%s"] * len(preferred_topics))
        ordering_parts.append(f"CASE WHEN r.topic_id IN ({placeholders}) THEN 0 ELSE 1 END")
        parameters.extend(preferred_topics)
    if preferred_subjects:
        placeholders = ", ".join(["%s"] * len(preferred_subjects))
        ordering_parts.append(
            f"CASE WHEN r.subject_id IN ({placeholders}) THEN 0 ELSE 1 END"
        )
        parameters.extend(preferred_subjects)
    ordering = ", ".join(ordering_parts)
    if ordering:
        ordering += ", "

    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                f"""
                SELECT r.id, r.subject_id, r.topic_id, r.title, r.description, r.resource_type,
                       r.original_filename, s.code AS subject_code,
                       s.name AS subject_name, t.name AS topic_name,
                       COUNT(rv.id) AS view_count,
                       COALESCE(download_stats.download_count, 0) AS download_count,
                       COALESCE(rating_stats.average_rating, 0) AS average_rating,
                       COALESCE(rating_stats.rating_count, 0) AS rating_count,
                       r.created_at
                FROM resources AS r
                JOIN subjects AS s ON s.id = r.subject_id
                LEFT JOIN topics AS t ON t.id = r.topic_id
                LEFT JOIN resource_views AS rv ON rv.resource_id = r.id
                LEFT JOIN (
                    SELECT entity_id AS resource_id, COUNT(*) AS download_count
                    FROM activity_logs
                    WHERE action = 'resource_download'
                      AND entity_type = 'resource'
                    GROUP BY entity_id
                ) AS download_stats ON download_stats.resource_id = r.id
                LEFT JOIN (
                    SELECT resource_id, AVG(rating) AS average_rating,
                           COUNT(*) AS rating_count
                    FROM resource_ratings
                    GROUP BY resource_id
                ) AS rating_stats ON rating_stats.resource_id = r.id
                WHERE r.status = 'approved' AND s.semester = 5
                GROUP BY r.id, r.subject_id, r.topic_id, r.title, r.description, r.resource_type,
                         r.original_filename, s.code, s.name, t.name,
                         download_stats.download_count, rating_stats.average_rating,
                         rating_stats.rating_count, r.created_at
                ORDER BY {ordering} view_count DESC, download_count DESC,
                         average_rating DESC, rating_count DESC,
                         r.created_at DESC
                LIMIT 12
                """,
                tuple(parameters),
            )
            resources = cursor.fetchall()
            for resource in resources:
                resource["recommendation_reason"] = recommendation_reason(
                    resource,
                    preferred_subjects,
                    preferred_topics,
                )
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template(
        "smart/recommendations.html",
        resources=resources,
        personalized=bool(preferred_subjects or preferred_topics),
    )
