from flask import Blueprint, flash, g, redirect, render_template, url_for

from auth import login_required, role_required
from db import get_db_connection

engagement_bp = Blueprint("engagement", __name__)


@engagement_bp.get("/notifications")
@login_required
def notification_list():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id, notification_type, message, target_url,
                       is_read, created_at
                FROM notifications
                WHERE user_id = %s
                ORDER BY created_at DESC, id DESC
                LIMIT 100
                """,
                (g.current_user["id"],),
            )
            notifications = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template(
        "notifications.html",
        notifications=notifications,
    )


@engagement_bp.post("/notifications/<int:notification_id>/read")
@login_required
def mark_notification_read(notification_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                """
                UPDATE notifications
                SET is_read = TRUE, read_at = CURRENT_TIMESTAMP
                WHERE id = %s AND user_id = %s AND is_read = FALSE
                """,
                (notification_id, g.current_user["id"]),
            )
            changed = cursor.rowcount
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()
    if changed:
        flash("Notification marked as read.", "success")
    else:
        flash("Notification was not found or is already read.", "info")
    return redirect(url_for("engagement.notification_list"))


@engagement_bp.post("/notifications/read-all")
@login_required
def mark_all_notifications_read():
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(
                """
                UPDATE notifications
                SET is_read = TRUE, read_at = CURRENT_TIMESTAMP
                WHERE user_id = %s AND is_read = FALSE
                """,
                (g.current_user["id"],),
            )
            changed = cursor.rowcount
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()
    flash(
        "All notifications marked as read."
        if changed
        else "There are no unread notifications.",
        "success" if changed else "info",
    )
    return redirect(url_for("engagement.notification_list"))


@engagement_bp.get("/admin/analytics")
@role_required("admin")
def admin_analytics():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM users
                     WHERE role = 'student' AND is_active = TRUE) AS student_count,
                    (SELECT COUNT(*) FROM resources
                     WHERE status = 'approved') AS approved_resource_count,
                    (SELECT COUNT(*) FROM resources
                     WHERE status = 'pending') AS pending_resource_count,
                    (SELECT COUNT(*) FROM resource_requests
                     WHERE status = 'pending') AS pending_request_count,
                    (SELECT COUNT(*) FROM resource_views
                     WHERE viewed_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 30 DAY))
                        AS recent_view_count,
                    (SELECT COUNT(*) FROM activity_logs
                     WHERE action = 'resource_download'
                       AND created_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 30 DAY))
                        AS recent_download_count,
                    (SELECT COALESCE(AVG(rating), 0) FROM resource_ratings)
                        AS average_rating,
                    (SELECT COUNT(*) FROM resource_ratings) AS rating_count
                """
            )
            metrics = cursor.fetchone()
            cursor.execute(
                """
                SELECT r.id, r.title, s.code AS subject_code,
                       COALESCE(view_stats.view_count, 0) AS view_count,
                       COALESCE(download_stats.download_count, 0) AS download_count,
                       COALESCE(rating_stats.rating_count, 0) AS rating_count,
                       rating_stats.average_rating
                FROM resources AS r
                JOIN subjects AS s ON s.id = r.subject_id
                LEFT JOIN (
                    SELECT resource_id, COUNT(*) AS view_count
                    FROM resource_views
                    GROUP BY resource_id
                ) AS view_stats ON view_stats.resource_id = r.id
                LEFT JOIN (
                    SELECT entity_id AS resource_id, COUNT(*) AS download_count
                    FROM activity_logs
                    WHERE action = 'resource_download'
                      AND entity_type = 'resource'
                    GROUP BY entity_id
                ) AS download_stats ON download_stats.resource_id = r.id
                LEFT JOIN (
                    SELECT resource_id, COUNT(*) AS rating_count,
                           AVG(rating) AS average_rating
                    FROM resource_ratings
                    GROUP BY resource_id
                ) AS rating_stats ON rating_stats.resource_id = r.id
                WHERE r.status = 'approved'
                ORDER BY view_count DESC, download_count DESC,
                         rating_count DESC, r.created_at DESC
                LIMIT 10
                """
            )
            popular_resources = cursor.fetchall()
            cursor.execute(
                """
                SELECT al.action, al.entity_type, al.entity_id, al.created_at,
                       COALESCE(u.full_name, 'System or former user') AS actor_name
                FROM activity_logs AS al
                LEFT JOIN users AS u ON u.id = al.actor_id
                ORDER BY al.created_at DESC, al.id DESC
                LIMIT 50
                """
            )
            recent_activity = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()
    return render_template(
        "admin/analytics.html",
        metrics=metrics,
        popular_resources=popular_resources,
        recent_activity=recent_activity,
    )
