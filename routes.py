from flask import Blueprint, jsonify, render_template

from db import get_db_connection

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    return render_template("home.html")


@main_bp.get("/health")
def health():
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()

    return jsonify(status="ok", database="connected")