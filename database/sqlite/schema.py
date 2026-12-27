
from database.sqlite.connection import get_connection


def initialize_database():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                channel TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                sources TEXT NOT NULL DEFAULT '[]',
                findings TEXT NOT NULL DEFAULT '[]',
                draft TEXT,
                script TEXT,
                script_status TEXT NOT NULL DEFAULT 'not_generated',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        columns = connection.execute(
            "PRAGMA table_info(investigations)"
        ).fetchall()

        column_names = [column["name"] for column in columns]

        if "draft" not in column_names:
            connection.execute(
                "ALTER TABLE investigations ADD COLUMN draft TEXT"
            )

        if "script" not in column_names:
            connection.execute(
                "ALTER TABLE investigations ADD COLUMN script TEXT"
            )

        if "script_status" not in column_names:
            connection.execute(
              """
              ALTER TABLE investigations
              ADD COLUMN script_status TEXT NOT NULL
              DEFAULT 'not_generated'
              """
            )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS research_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                domain TEXT,
                content TEXT NOT NULL DEFAULT '',
                extraction_status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id)
                    REFERENCES investigations(id),
                UNIQUE (investigation_id, url)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS research_findings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER NOT NULL,
                claim TEXT NOT NULL,
                explanation TEXT,
                verification_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (
                        verification_status IN (
                            'pending',
                            'corroborated',
                            'disputed',
                            'unverified'
                        )
                    ),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id)
                    REFERENCES investigations(id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS research_finding_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                finding_id INTEGER NOT NULL,
                source_id INTEGER NOT NULL,
                evidence_excerpt TEXT,
                relationship TEXT NOT NULL
                    CHECK (
                        relationship IN (
                            'supports',
                            'contradicts',
                            'context'
                        )
                    ),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (finding_id)
                    REFERENCES research_findings(id),
                FOREIGN KEY (source_id)
                    REFERENCES research_sources(id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_research_findings_investigation
            ON research_findings(investigation_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_finding_sources_finding
            ON research_finding_sources(finding_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_finding_sources_source
            ON research_finding_sources(source_id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS research_document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                summary TEXT,
                processing_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (
                        processing_status IN (
                            'pending',
                            'completed',
                            'failed'
                        )
                    ),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (source_id)
                    REFERENCES research_sources(id),
                UNIQUE (source_id, chunk_index)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS research_document_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER NOT NULL,
                source_id INTEGER,
                summary_type TEXT NOT NULL
                    CHECK (
                        summary_type IN (
                            'document',
                            'investigation'
                        )
                    ),
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id)
                    REFERENCES investigations(id),
                FOREIGN KEY (source_id)
                    REFERENCES research_sources(id)
            )
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_document_summary_unique
            ON research_document_summaries(
                investigation_id,
                source_id
            )
            WHERE summary_type = 'document'
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_investigation_summary_unique
            ON research_document_summaries(
                investigation_id
            )
            WHERE summary_type = 'investigation'
        """)
        connection.commit()

    finally:
        connection.close()
