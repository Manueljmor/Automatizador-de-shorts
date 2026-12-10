import json
from database.sqlite.connection import get_connection


def save_investigation(investigation):
    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO investigations (
                topic,
                channel,
                status,
                sources,
                findings
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                investigation["topic"],
                investigation["channel"],
                investigation["status"],
                "[]",
                "[]"
            )
        )

        connection.commit()

    finally:
        connection.close()


def get_investigation(investigation_id):
    connection = get_connection()

    try:
        result = connection.execute(
            """
            SELECT *
            FROM investigations
            WHERE id = ?
            """,
            (investigation_id,)
        ).fetchone()

        return dict(result) if result else None

    finally:
        connection.close()

def get_all_investigations():
    connection = get_connection()

    try:
        results = connection.execute(
            """
            SELECT *
            FROM investigations
            ORDER BY created_at DESC
            """
        ).fetchall()

        return [dict(row) for row in results]

    finally:
        connection.close()


def update_investigation_status(investigation_id, new_status):
    allowed_statuses = [
        "pending",
        "researching",
        "completed"
    ]

    if new_status not in allowed_statuses:
        raise ValueError("Estado de investigación no válido.")

    connection = get_connection()

    try:
        result = connection.execute(
            """
            UPDATE investigations
            SET status = ?
            WHERE id = ?
            """,
            (new_status, investigation_id)
        )

        connection.commit()

        return result.rowcount > 0

    finally:
        connection.close()

def update_investigation_results(investigation_id, sources, findings):
    if not isinstance(sources, list) or not isinstance(findings, list):
        raise ValueError("Las fuentes y los hallazgos deben ser listas.")

    connection = get_connection()

    try:
        result = connection.execute(
            """
            UPDATE investigations
            SET sources = ?, findings = ?
            WHERE id = ?
            """,
            (
                json.dumps(sources, ensure_ascii=False),
                json.dumps(findings, ensure_ascii=False),
                investigation_id
            )
        )

        connection.commit()

        return result.rowcount > 0

    finally:
        connection.close()

def update_investigation_draft(investigation_id, draft):
    if not isinstance(draft, str) or not draft.strip():
        raise ValueError("El borrador no puede estar vacío.")

    connection = get_connection()

    try:
        result = connection.execute(
            """
            UPDATE investigations
            SET draft = ?
            WHERE id = ?
            """,
            (draft, investigation_id)
        )

        connection.commit()
        return result.rowcount > 0

    finally:
        connection.close()
