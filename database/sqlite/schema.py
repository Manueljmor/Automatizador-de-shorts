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

        connection.commit()

    finally:
        connection.close()
