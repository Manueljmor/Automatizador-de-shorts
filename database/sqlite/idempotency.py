import hashlib
import json

from database.sqlite.connection import get_connection


def initialize_idempotency():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS api_requests (
                request_id TEXT PRIMARY KEY,
                operation TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                status TEXT NOT NULL
                    CHECK (
                        status IN (
                            'processing',
                            'completed',
                            'failed'
                        )
                    ),
                result TEXT,
                error TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

    finally:
        connection.close()


def calculate_request_hash(request):
    canonical_request = json.dumps(
        request,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        canonical_request.encode("utf-8")
    ).hexdigest()


def register_request(request_id, operation, request_hash):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        existing = connection.execute(
            """
            SELECT *
            FROM api_requests
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()

        if existing is not None:
            if (
                existing["operation"] != operation
                or existing["request_hash"] != request_hash
            ):
                raise ValueError(
                    "request_id reutilizado con otra petición."
                )

            connection.commit()
            record = dict(existing)
            record["_created"] = False
            return record

        connection.execute(
            """
            INSERT INTO api_requests (
                request_id,
                operation,
                request_hash,
                status
            )
            VALUES (?, ?, ?, 'processing')
            """,
            (request_id, operation, request_hash),
        )

        connection.commit()

        return {
            "request_id": request_id,
            "operation": operation,
            "request_hash": request_hash,
            "status": "processing",
            "result": None,
            "error": None,
            "_created": True,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def complete_request(request_id, result):
    serialized_result = json.dumps(
        result,
        ensure_ascii=False,
        default=str,
    )

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE api_requests
            SET status = 'completed',
                result = ?,
                error = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ?
              AND status = 'processing'
            """,
            (serialized_result, request_id),
        )

        connection.commit()

        return cursor.rowcount == 1

    finally:
        connection.close()


def fail_request(request_id, error):
    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE api_requests
            SET status = 'failed',
                error = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ?
              AND status = 'processing'
            """,
            (str(error)[:1000], request_id),
        )

        connection.commit()

        return cursor.rowcount == 1

    finally:
        connection.close()
