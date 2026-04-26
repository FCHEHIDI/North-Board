-- NorthLedger — Dev seed data (run AFTER alembic migrations)
-- Tenant: Demo Corp Inc. (00000000-0000-0000-0000-000000000099)
-- Run with: docker compose exec -T postgres psql -U northledger -d northledger < infra/db/seed_dev.sql

\set QUIET 1
\set ON_ERROR_STOP on

-- ── Bank accounts ─────────────────────────────────────────────────────────────

INSERT INTO bank_accounts (id, tenant_id, name, institution, account_number_masked, account_type, currency, current_balance, is_active)
VALUES
  ('aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   'Opération principale',    'Desjardins', '****4821', 'chequing', 'CAD', 1847250.00, true),
  ('aa000000-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000099',
   'Épargne exploitation',    'RBC',         '****7734', 'savings',  'CAD',  520000.00, true),
  ('aa000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000099',
   'USD Business',            'RBC',         '****3391', 'chequing', 'USD',  485400.00, true)
ON CONFLICT DO NOTHING;

-- ── Bank transactions (recent — some unreconciled) ────────────────────────────

INSERT INTO bank_transactions (id, account_id, tenant_id, transaction_date, amount, transaction_type, description, reference, reconciliation_status, import_hash)
VALUES
  -- Desjardins CAD credits (inflows)
  ('bb000001-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 2,  142500.00, 'credit', 'VIR ENTRANT — Beauchamp Métal inc.',       'REF-2026-0412', 'reconciled',   'seed_bb0001_01'),
  ('bb000001-0000-0000-0000-000000000002', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 4,   87300.00, 'credit', 'VIR ENTRANT — Dufresne & Associés SENC',   'REF-2026-0411', 'reconciled',   'seed_bb0001_02'),
  ('bb000001-0000-0000-0000-000000000003', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 1,  213750.00, 'credit', 'VIR ENTRANT — Groupe Fortin Construction', 'REF-2026-0415', 'unreconciled', 'seed_bb0001_03'),
  ('bb000001-0000-0000-0000-000000000004', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE,       95000.00, 'credit', 'VIR ENTRANT — 9476-2021 Québec inc.',       'REF-2026-0419', 'unreconciled', 'seed_bb0001_04'),
  -- Desjardins CAD debits (outflows)
  ('bb000001-0000-0000-0000-000000000005', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 3,   48200.00, 'debit',  'PMT FOURNISSEUR — TechSys Solutions',       'PAY-2026-0320', 'reconciled',   'seed_bb0001_05'),
  ('bb000001-0000-0000-0000-000000000006', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 5,  124800.00, 'debit',  'PMT FOURNISSEUR — Fournitures Bureau Plus', 'PAY-2026-0318', 'reconciled',   'seed_bb0001_06'),
  ('bb000001-0000-0000-0000-000000000007', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 1,   22400.00, 'debit',  'MASSE SALARIALE — Paie quinzaine',          'PAYROLL-Q2-07', 'reconciled',   'seed_bb0001_07'),
  ('bb000001-0000-0000-0000-000000000008', 'aa000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE,       18750.00, 'debit',  'TPS/TVQ — Remise Revenu Québec Q1',         'RQ-2026-Q1',    'unreconciled', 'seed_bb0001_08'),

  -- RBC USD transactions
  ('bb000002-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 6,   75000.00, 'credit', 'WIRE IN — Maple Leaf Partners LLC',        'WIRE-ML-0421',  'reconciled',   'seed_bb0002_01'),
  ('bb000002-0000-0000-0000-000000000002', 'aa000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000099',
   CURRENT_DATE - 2,   32500.00, 'debit',  'WIRE OUT — AWS Canada Services',           'AWS-APR-2026',  'unreconciled', 'seed_bb0002_02')
ON CONFLICT DO NOTHING;

-- ── Invoices — Receivable (AR) ────────────────────────────────────────────────

INSERT INTO invoices (id, tenant_id, invoice_number, invoice_type, status, province, counterparty_name, issue_date, due_date, currency, subtotal, tax_snapshot, total_tax, total_amount, amount_paid)
VALUES
  -- Current (0–30 days overdue)
  ('cc000001-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   'FAC-2026-0142', 'receivable', 'SENT', 'QC', 'Beauchamp Métal inc.',
   CURRENT_DATE - 10, CURRENT_DATE + 20, 'CAD',
   125000.00, '{"tps":6250.00,"tvq":12468.75}', 18718.75, 143718.75, 0),

  ('cc000001-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000099',
   'FAC-2026-0143', 'receivable', 'SENT', 'QC', 'Dufresne & Associés SENC',
   CURRENT_DATE - 8, CURRENT_DATE + 22, 'CAD',
   82000.00, '{"tps":4100.00,"tvq":8179.50}', 12279.50, 94279.50, 0),

  -- 31–60 days overdue
  ('cc000001-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000099',
   'FAC-2026-0118', 'receivable', 'OVERDUE', 'QC', 'Construction Labonté inc.',
   CURRENT_DATE - 70, CURRENT_DATE - 40, 'CAD',
   215000.00, '{"tps":10750.00,"tvq":21446.25}', 32196.25, 247196.25, 0),

  ('cc000001-0000-0000-0000-000000000004', '00000000-0000-0000-0000-000000000099',
   'FAC-2026-0121', 'receivable', 'OVERDUE', 'ON', 'Ontario Tech Solutions',
   CURRENT_DATE - 65, CURRENT_DATE - 35, 'CAD',
   98500.00, '{"hst":12805.00}', 12805.00, 111305.00, 0),

  -- 61–90 days overdue
  ('cc000001-0000-0000-0000-000000000005', '00000000-0000-0000-0000-000000000099',
   'FAC-2026-0102', 'receivable', 'OVERDUE', 'QC', 'Groupe Pelletier LTÉE',
   CURRENT_DATE - 105, CURRENT_DATE - 75, 'CAD',
   167500.00, '{"tps":8375.00,"tvq":16703.06}', 25078.06, 192578.06, 0),

  -- Over 90 days overdue
  ('cc000001-0000-0000-0000-000000000006', '00000000-0000-0000-0000-000000000099',
   'FAC-2025-0387', 'receivable', 'OVERDUE', 'QC', 'Industries Langlois',
   CURRENT_DATE - 145, CURRENT_DATE - 115, 'CAD',
   320000.00, '{"tps":16000.00,"tvq":31920.00}', 47920.00, 367920.00, 0),

  ('cc000001-0000-0000-0000-000000000007', '00000000-0000-0000-0000-000000000099',
   'FAC-2025-0361', 'receivable', 'OVERDUE', 'QC', '9201-4432 Québec inc.',
   CURRENT_DATE - 165, CURRENT_DATE - 135, 'CAD',
   89000.00, '{"tps":4450.00,"tvq":8875.50}', 13325.50, 102325.50, 0),

  -- Paid
  ('cc000001-0000-0000-0000-000000000008', '00000000-0000-0000-0000-000000000099',
   'FAC-2026-0109', 'receivable', 'PAID', 'QC', 'Beauchamp Métal inc.',
   CURRENT_DATE - 45, CURRENT_DATE - 15, 'CAD',
   142500.00, '{"tps":7125.00,"tvq":14221.88}', 21346.88, 163846.88, 163846.88)

ON CONFLICT DO NOTHING;

-- ── Invoices — Payable (AP) ───────────────────────────────────────────────────

INSERT INTO invoices (id, tenant_id, invoice_number, invoice_type, status, province, counterparty_name, issue_date, due_date, currency, subtotal, tax_snapshot, total_tax, total_amount, amount_paid)
VALUES
  -- Current
  ('dd000001-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000099',
   'FOUR-2026-0221', 'payable', 'SENT', 'QC', 'TechSys Solutions',
   CURRENT_DATE - 5, CURRENT_DATE + 25, 'CAD',
   48200.00, '{"tps":2410.00,"tvq":4808.03}', 7218.03, 55418.03, 0),

  ('dd000001-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000099',
   'FOUR-2026-0222', 'payable', 'SENT', 'ON', 'Microsoft Canada',
   CURRENT_DATE - 3, CURRENT_DATE + 27, 'CAD',
   24900.00, '{"hst":3237.00}', 3237.00, 28137.00, 0),

  -- 31–60 days overdue
  ('dd000001-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000099',
   'FOUR-2026-0198', 'payable', 'OVERDUE', 'QC', 'Fournitures Bureau Plus',
   CURRENT_DATE - 68, CURRENT_DATE - 38, 'CAD',
   124800.00, '{"tps":6240.00,"tvq":12454.80}', 18694.80, 143494.80, 0),

  -- 61–90 days overdue
  ('dd000001-0000-0000-0000-000000000004', '00000000-0000-0000-0000-000000000099',
   'FOUR-2026-0175', 'payable', 'OVERDUE', 'QC', 'Bell Canada',
   CURRENT_DATE - 100, CURRENT_DATE - 70, 'CAD',
   36800.00, '{"tps":1840.00,"tvq":3671.52}', 5511.52, 42311.52, 0),

  -- Over 90 days overdue
  ('dd000001-0000-0000-0000-000000000005', '00000000-0000-0000-0000-000000000099',
   'FOUR-2025-0512', 'payable', 'OVERDUE', 'QC', 'Assurance Intact Entreprise',
   CURRENT_DATE - 140, CURRENT_DATE - 110, 'CAD',
   58400.00, '{"tps":2920.00,"tvq":5826.48}', 8746.48, 67146.48, 0),

  -- Paid
  ('dd000001-0000-0000-0000-000000000006', '00000000-0000-0000-0000-000000000099',
   'FOUR-2026-0185', 'payable', 'PAID', 'QC', 'Hydro-Québec',
   CURRENT_DATE - 40, CURRENT_DATE - 10, 'CAD',
   12300.00, '{"tps":615.00,"tvq":1227.44}', 1842.44, 14142.44, 14142.44)

ON CONFLICT DO NOTHING;

\echo 'Seed completed — Demo Corp Inc. data loaded.'
