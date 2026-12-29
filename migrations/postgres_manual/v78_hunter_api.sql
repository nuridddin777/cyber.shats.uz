-- v78 — SHATS HUNTER hisob ulash (Postgres uchun QO'LDA ishga tushiriladi).
-- Sabab: app.py'dagi avtomatik migratsiyalar faqat sqlite uchun ishlaydi
-- (USE_POSTGRES bo'lsa butunlay o'tkazib yuboriladi — mavjud 77 ta
-- migratsiya ham xuddi shunday). Agar production Postgres'da bo'lsa,
-- shu faylni to'g'ridan-to'g'ri bazaga qo'llang: psql $DATABASE_URL -f migrations/postgres_manual/v78_hunter_api.sql

CREATE TABLE IF NOT EXISTS hunter_tokens (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    token TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_hunter_tokens_token ON hunter_tokens(token);
CREATE INDEX IF NOT EXISTS idx_hunter_tokens_user ON hunter_tokens(user_id);

CREATE TABLE IF NOT EXISTS hunter_subscriptions (
    user_id BIGINT PRIMARY KEY REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'none',
    valid_until TIMESTAMP,
    note TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hunter_external_certs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    issuer TEXT NOT NULL,
    cert_number TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    reviewed_by BIGINT,
    reviewed_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_hunter_ext_certs_user ON hunter_external_certs(user_id);
CREATE INDEX IF NOT EXISTS idx_hunter_ext_certs_status ON hunter_external_certs(status);
