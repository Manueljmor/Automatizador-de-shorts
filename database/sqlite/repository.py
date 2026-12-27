from urllib.parse import urlparse
import json
from database.sqlite.connection import get_connection

def save_investigation(investigation):
    connection = get_connection()

    try:
        result = connection.execute(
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

        return result.lastrowid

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

def update_investigation_script(investigation_id, script):
    if not isinstance(script, str) or not script.strip():
        raise ValueError("El guion no puede estar vacío.")

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE investigations
            SET script = ?, script_status = 'awaiting_approval'
            WHERE id = ?
            """,
            (script, investigation_id)
        )

        connection.commit()

        return cursor.rowcount > 0

    finally:
        connection.close()

def approve_investigation_script(investigation_id):
    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE investigations
            SET script_status = 'script_approved'
            WHERE id = ?
              AND status = 'completed'
              AND script IS NOT NULL
              AND TRIM(script) != ''
              AND script_status = 'awaiting_approval'
            """,
            (investigation_id,)
        )

        connection.commit()

        return cursor.rowcount > 0

    finally:
        connection.close()

def get_investigation_script(investigation_id):
    connection = get_connection()

    try:
        result = connection.execute(
            """
            SELECT script
            FROM investigations
            WHERE id = ?
            """,
            (investigation_id,)
        ).fetchone()

        if result is None:
            return None

        return result["script"]

    finally:
        connection.close()


def save_research_source(investigation_id, source, extraction_status="completed"):

    title = source.get("title")
    url = source.get("url")
    content = source.get("raw_content", "")

    allowed_statuses = ["pending", "completed", "failed"]

    if extraction_status not in allowed_statuses:
        raise ValueError("Estado de extracción no válido.")

    if not title or not url:
        raise ValueError("La fuente necesita título y URL.")

    domain = urlparse(url).netloc

    connection = get_connection()

    try:
        investigation = connection.execute(
            "SELECT id FROM investigations WHERE id = ?",
            (investigation_id,)
        ).fetchone()

        if not investigation:
            raise ValueError("La investigación no existe.")

        connection.execute(
            """
            INSERT INTO research_sources (
                investigation_id,
                title,
                url,
                domain,
                content,
                extraction_status
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (investigation_id, url)
            DO UPDATE SET
                title = excluded.title,
                domain = excluded.domain,
                content = excluded.content,
                extraction_status = excluded.extraction_status
            """,
            (
                investigation_id,
                title,
                url,
                domain,
                content,
                extraction_status
            )
        )

        connection.commit()

        result = connection.execute(
            """
            SELECT id
            FROM research_sources
            WHERE investigation_id = ? AND url = ?
            """,
            (investigation_id, url)
        ).fetchone()

        return result["id"]

    finally:
        connection.close()


def get_research_sources(investigation_id):

    connection = get_connection()

    try:
        results = connection.execute(
            """
            SELECT *
            FROM research_sources
            WHERE investigation_id = ?
            ORDER BY created_at DESC
            """,
            (investigation_id,)
        ).fetchall()

        return [dict(row) for row in results]

    finally:
        connection.close()


def save_research_finding(investigation_id, claim, explanation=None):

    if not isinstance(claim, str) or not claim.strip():
        raise ValueError("La afirmación histórica no puede estar vacía.")

    connection = get_connection()

    try:
        investigation = connection.execute(
            "SELECT id FROM investigations WHERE id = ?",
            (investigation_id,)
        ).fetchone()

        if not investigation:
            raise ValueError("La investigación no existe.")

        result = connection.execute(
            """
            INSERT INTO research_findings (
                investigation_id,
                claim,
                explanation,
                verification_status
            )
            VALUES (?, ?, ?, 'pending')
            """,
            (investigation_id, claim.strip(), explanation)
        )

        connection.commit()

        return result.lastrowid

    finally:
        connection.close()

def update_finding_verification_status(finding_id, new_status):

    allowed_statuses = [
        "pending",
        "corroborated",
        "disputed",
        "unverified"
    ]

    if new_status not in allowed_statuses:
        raise ValueError("Estado de verificación no válido.")

    connection = get_connection()

    try:
        result = connection.execute(
            """
            UPDATE research_findings
            SET verification_status = ?
            WHERE id = ?
            """,
            (new_status, finding_id)
        )

        if result.rowcount == 0:
            raise ValueError("La afirmación no existe.")

        connection.commit()

        return True

    finally:
        connection.close()

def get_research_findings(investigation_id):

    connection = get_connection()

    try:
        results = connection.execute(
            """
            SELECT *
            FROM research_findings
            WHERE investigation_id = ?
            ORDER BY created_at ASC, id ASC
            """,
            (investigation_id,)
        ).fetchall()

        return [dict(row) for row in results]

    finally:
        connection.close()

def link_finding_source(
    finding_id,
    source_id,
    evidence_excerpt,
    relationship
):

    allowed_relationships = [
        "supports",
        "contradicts",
        "context"
    ]

    if relationship not in allowed_relationships:
        raise ValueError("Relación documental no válida.")

    connection = get_connection()

    try:
        result = connection.execute(
            """
            SELECT
                f.id AS finding_id,
                s.id AS source_id
            FROM research_findings f
            JOIN research_sources s
                ON s.investigation_id = f.investigation_id
            WHERE f.id = ? AND s.id = ?
            """,
            (finding_id, source_id)
        ).fetchone()

        if not result:
            raise ValueError(
                "La afirmación y la fuente no pertenecen "
                "a la misma investigación."
            )

        connection.execute(
            """
            INSERT INTO research_finding_sources (
                finding_id,
                source_id,
                evidence_excerpt,
                relationship
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                finding_id,
                source_id,
                evidence_excerpt,
                relationship
            )
        )

        connection.commit()

        return True

    finally:
        connection.close()


def get_finding_evidence(finding_id):

    connection = get_connection()

    try:
        finding = connection.execute(
            """
            SELECT *
            FROM research_findings
            WHERE id = ?
            """,
            (finding_id,)
        ).fetchone()

        if not finding:
            return None

        evidence = connection.execute(
            """
            SELECT
                rfs.id,
                rfs.evidence_excerpt,
                rfs.relationship,
                rs.id AS source_id,
                rs.title,
                rs.url,
                rs.domain,
                rs.extraction_status
            FROM research_finding_sources rfs
            JOIN research_sources rs
                ON rs.id = rfs.source_id
            WHERE rfs.finding_id = ?
            ORDER BY rfs.id
            """,
            (finding_id,)
        ).fetchall()

        result = dict(finding)
        result["evidence"] = [dict(row) for row in evidence]

        return result

    finally:
        connection.close()


def save_document_chunk(
    source_id,
    chunk_index,
    content,
    summary=None,
    processing_status="pending"
):

    allowed_statuses = ["pending", "completed", "failed"]

    if processing_status not in allowed_statuses:
        raise ValueError("Estado de procesamiento no válido.")

    if not isinstance(content, str) or not content.strip():
        raise ValueError("El contenido del fragmento está vacío.")

    if chunk_index < 0:
        raise ValueError("El índice del fragmento no es válido.")

    connection = get_connection()

    try:
        source = connection.execute(
            "SELECT id FROM research_sources WHERE id = ?",
            (source_id,)
        ).fetchone()

        if not source:
            raise ValueError("La fuente documental no existe.")

        connection.execute(
            """
            INSERT INTO research_document_chunks (
                source_id,
                chunk_index,
                content,
                summary,
                processing_status
            )
            VALUES (?, ?, ?, ?, ?)

            ON CONFLICT (source_id, chunk_index)
            DO UPDATE SET
                summary = CASE
                    WHEN research_document_chunks.content
                         IS NOT excluded.content
                    THEN excluded.summary
                    WHEN excluded.summary IS NOT NULL
                    THEN excluded.summary
                    ELSE research_document_chunks.summary
                END,

                processing_status = CASE
                    WHEN research_document_chunks.content
                         IS NOT excluded.content
                    THEN CASE
                        WHEN excluded.processing_status = 'failed'
                        THEN 'failed'
                        WHEN excluded.summary IS NULL
                        THEN 'pending'
                        ELSE excluded.processing_status
                    END

                    WHEN excluded.summary IS NOT NULL
                    THEN excluded.processing_status

                    WHEN excluded.processing_status = 'failed'
                    THEN 'failed'

                    ELSE research_document_chunks.processing_status
                END,

                content = excluded.content
            """,
            (
                source_id,
                chunk_index,
                content,
                summary,
                processing_status
            )
        )

        connection.commit()

        result = connection.execute(
            """
            SELECT id
            FROM research_document_chunks
            WHERE source_id = ? AND chunk_index = ?
            """,
            (source_id, chunk_index)
        ).fetchone()

        return result["id"]

    finally:
        connection.close()


def get_document_chunks(source_id):

    connection = get_connection()

    try:
        results = connection.execute(
            """
            SELECT *
            FROM research_document_chunks
            WHERE source_id = ?
            ORDER BY chunk_index
            """,
            (source_id,)
        ).fetchall()

        return [dict(row) for row in results]

    finally:
        connection.close()


def save_document_summary(
    investigation_id,
    content,
    summary_type,
    source_id=None
):

    allowed_types = ["document", "investigation"]

    if summary_type not in allowed_types:
        raise ValueError("Tipo de resumen no válido.")

    if not isinstance(content, str) or not content.strip():
        raise ValueError("El resumen no puede estar vacío.")

    connection = get_connection()

    try:
        investigation = connection.execute(
            "SELECT id FROM investigations WHERE id = ?",
            (investigation_id,)
        ).fetchone()

        if not investigation:
            raise ValueError("La investigación no existe.")

        if source_id is not None:

            source = connection.execute(
                """
                SELECT id
                FROM research_sources
                WHERE id = ? AND investigation_id = ?
                """,
                (source_id, investigation_id)
            ).fetchone()

            if not source:
                raise ValueError(
                    "La fuente no pertenece a esta investigación."
                )

        if summary_type == "document" and source_id is None:
            raise ValueError(
                "Un resumen documental necesita una fuente."
            )

        if summary_type == "investigation" and source_id is not None:
            raise ValueError(
                "Un resumen de investigación no debe tener fuente individual."
            )

        if summary_type == "document":
            result = connection.execute(
                """
                INSERT INTO research_document_summaries (
                    investigation_id,
                    source_id,
                    summary_type,
                    content
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT (investigation_id, source_id)
                WHERE summary_type = 'document'
                DO UPDATE SET
                    content = excluded.content,
                    created_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                (
                    investigation_id,
                    source_id,
                    summary_type,
                    content.strip()
                )
            )
        else:
            result = connection.execute(
                """
                INSERT INTO research_document_summaries (
                    investigation_id,
                    source_id,
                    summary_type,
                    content
                )
                VALUES (?, NULL, ?, ?)
                ON CONFLICT (investigation_id)
                WHERE summary_type = 'investigation'
                DO UPDATE SET
                    content = excluded.content,
                    created_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                (
                    investigation_id,
                    summary_type,
                    content.strip()
                )
            )

        summary_id = result.fetchone()["id"]

        connection.commit()

        return summary_id

    finally:
        connection.close()


def get_document_summaries(investigation_id):

    connection = get_connection()

    try:
        results = connection.execute(
            """
            SELECT *
            FROM research_document_summaries
            WHERE investigation_id = ?
            ORDER BY created_at
            """,
            (investigation_id,)
        ).fetchall()

        return [dict(row) for row in results]

    finally:
        connection.close()
