"""
v78 — SHATS HUNTER (desktop dastur) hisob ulash: token, obuna, tashqi sertifikat.

Hech qanday yangi huquq yoki vosita ochmaydi — faqat profil/sertifikat/obuna
holatini ko'rsatish uchun ma'lumot jadvallari.
"""


def migrate(db_path):
    import sqlite3
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    try:
        c.execute("""
            CREATE TABLE IF NOT EXISTS hunter_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                token TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                last_used_at TEXT
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_hunter_tokens_token ON hunter_tokens(token)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_hunter_tokens_user ON hunter_tokens(user_id)")

        c.execute("""
            CREATE TABLE IF NOT EXISTS hunter_subscriptions (
                user_id INTEGER PRIMARY KEY REFERENCES users(id),
                status TEXT NOT NULL DEFAULT 'none',
                valid_until TEXT,
                note TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS hunter_external_certs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                issuer TEXT NOT NULL,
                cert_number TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                reviewed_by INTEGER,
                reviewed_at TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_hunter_ext_certs_user ON hunter_external_certs(user_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_hunter_ext_certs_status ON hunter_external_certs(status)")

        conn.commit()
    except Exception as e:
        print("v78 error:", e)
    finally:
        conn.close()
