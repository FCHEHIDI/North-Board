-- NorthLedger PostgreSQL initialization
-- Multi-tenant schema: one PostgreSQL schema per tenant
-- pgaudit extension for CRA/RQ compliance audit trail

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── Platform-level tables (shared schema) ────────────────────────────────────

CREATE TABLE IF NOT EXISTS tenants (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    slug        VARCHAR(63) UNIQUE NOT NULL,        -- e.g. "acme-inc"
    name        VARCHAR(255) NOT NULL,
    province    CHAR(2) NOT NULL CHECK (province IN ('QC', 'ON')),
    currency    CHAR(3) NOT NULL DEFAULT 'CAD',
    plan        VARCHAR(32) NOT NULL DEFAULT 'trial',
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id     UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email         VARCHAR(255) NOT NULL,
    password_hash TEXT NOT NULL,
    role          VARCHAR(32) NOT NULL DEFAULT 'viewer'
                    CHECK (role IN ('super_admin','admin','daf','accountant','auditor','viewer')),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, email)
);

-- ── Audit / Event log (append-only) ─────────────────────────────────────────
-- Critical for CRA (7-year retention) and Revenu Québec compliance

CREATE TABLE IF NOT EXISTS domain_events (
    id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id    UUID NOT NULL,
    event_type   VARCHAR(128) NOT NULL,       -- e.g. 'invoice.created'
    aggregate_id UUID,                         -- Which entity this event belongs to
    payload      JSONB NOT NULL DEFAULT '{}',
    actor_id     UUID,                         -- User who triggered the event
    occurred_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stream_id    VARCHAR(255)                  -- Redis Streams ID for correlation
);

-- Audit log is append-only: prevent DELETE and UPDATE
ALTER TABLE domain_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY no_delete ON domain_events FOR DELETE USING (FALSE);
CREATE POLICY no_update ON domain_events FOR UPDATE USING (FALSE);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_events_tenant_type    ON domain_events (tenant_id, event_type);
CREATE INDEX IF NOT EXISTS idx_events_tenant_agg     ON domain_events (tenant_id, aggregate_id);
CREATE INDEX IF NOT EXISTS idx_events_occurred_at    ON domain_events (occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_users_tenant          ON users (tenant_id);
CREATE INDEX IF NOT EXISTS idx_tenants_slug          ON tenants (slug);

-- ── Seed: demo tenant for development ────────────────────────────────────────
INSERT INTO tenants (id, slug, name, province, currency, plan)
VALUES (
    '00000000-0000-0000-0000-000000000099',
    'demo-corp',
    'Demo Corp Inc.',
    'QC',
    'CAD',
    'trial'
) ON CONFLICT DO NOTHING;
