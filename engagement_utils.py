def record_activity(cursor, actor_id, action, entity_type=None, entity_id=None):
    cursor.execute(
        """
        INSERT INTO activity_logs
            (actor_id, action, entity_type, entity_id)
        VALUES (%s, %s, %s, %s)
        """,
        (actor_id, action, entity_type, entity_id),
    )


def create_notification(cursor, user_id, notification_type, message, target_url):
    cursor.execute(
        """
        INSERT INTO notifications
            (user_id, notification_type, message, target_url)
        VALUES (%s, %s, %s, %s)
        """,
        (user_id, notification_type, message, target_url),
    )


def notify_admins(cursor, notification_type, message, target_url):
    cursor.execute(
        """
        INSERT INTO notifications
            (user_id, notification_type, message, target_url)
        SELECT id, %s, %s, %s
        FROM users
        WHERE role = 'admin' AND is_active = TRUE
        """,
        (notification_type, message, target_url),
    )
