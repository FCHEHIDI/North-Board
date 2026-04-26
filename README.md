# NorthLedger

> **Suite DAF — Gestion financière pour PME canadiennes**

![Dashboard NorthLedger](docs/screenshots/dashboard.png)

[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-14-000000?logo=nextdotjs)](https://nextjs.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql)](https://postgresql.org)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-cc2927)](https://www.sqlalchemy.org)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker)](https://docs.docker.com/compose)

---

## Aperçu

NorthLedger est une application de gestion financière full-stack conçue pour les PME canadiennes. Elle couvre la trésorerie multi-devises, la facturation AR/AP avec taxes canadiennes (TPS/TVQ/HST), l'analyse de l'âge des créances et la consolidation multi-entités.

---

## Captures d'écran

### Tableau de bord DAF — KPIs en temps réel

| Métrique | Valeur (démo) |
|---|---|
| Trésorerie CAD | 2 367 250,00 $ |
| DSO | 66 jours |
| DPO | 53 jours |
| Créances en souffrance | 1 021 324,81 $ |
| AR Total | 1 259 323,06 $ |

![KPI Cards](docs/screenshots/kpi-cards.png)

![Aging Charts](docs/screenshots/kpi-charts.png)

---

## Architecture

```
Client
  └─► Next.js 14 (port 3003)
        └─► /api/* proxy
              └─► FastAPI (port 8010)
                    ├─► PostgreSQL 16 (asyncpg + SQLAlchemy 2.0)
                    └─► Redis 7 (cache / sessions)
```

### Modules backend

| Module | Endpoints | Description |
|---|---|---|
| `auth` | `POST /auth/login` | OAuth2 form + JWT RS256 |
| `treasury` | `GET /treasury/summary` | Soldes multi-devises, comptes bancaires |
| `invoicing` | `GET /invoices/reports/aging` | Aging AR/AP, TPS/TVQ/HST |
| `budget` | — | Plans budgétaires par exercice |
| `consolidation` | — | Multi-entités (full / proportionnel / équité) |

---

## Stack technique

| Couche | Technologies |
|---|---|
| Frontend | Next.js 14, React 18, React Query v5, Recharts, Tailwind CSS |
| Backend | Python 3.12, FastAPI 0.111, SQLAlchemy 2.0 async, Alembic |
| Base de données | PostgreSQL 16, asyncpg, enums natifs PG |
| Cache | Redis 7 |
| Infra | Docker Compose, multi-stage Dockerfile |

---

## Démarrage rapide

### Prérequis

- Docker Desktop ≥ 4.x
- Node.js ≥ 20 (pour le frontend en local)

### Lancement

```bash
# 1. Cloner
git clone https://github.com/FCHEHIDI/North-Board.git
cd North-Board

# 2. Démarrer la stack backend (PostgreSQL + Redis + API)
docker compose up -d

# 3. Appliquer les migrations + charger les données de démo
docker compose run --rm backend alembic upgrade head
docker compose exec northledger-postgres psql -U northledger -d northledger -f /docker-entrypoint-initdb.d/seed_dev.sql

# 4. Démarrer le frontend
cd frontend && npm install && npm run dev
```

Ouvrir **http://localhost:3003/dashboard**

### Credentials de démo

| Champ | Valeur |
|---|---|
| Email | `demo@northledger.ca` |
| Mot de passe | `demo` |
| Tenant | Les Industries Roy inc. (QC) |

---

## Structure du projet

```
North-Board/
├── backend/
│   ├── app/
│   │   ├── core/          # DB session, JWT, middleware tenant
│   │   └── modules/
│   │       ├── auth/
│   │       ├── treasury/
│   │       ├── invoicing/
│   │       ├── budget/
│   │       └── consolidation/
│   └── alembic/versions/  # 0001_initial → 0003_invoice_extra_columns
├── frontend/
│   └── src/app/
│       └── dashboard/     # Page principale DAF
├── infra/
│   └── db/seed_dev.sql    # Données de démo (Demo Corp Inc.)
├── docker-compose.yml
└── Makefile
```

---

## Variables d'environnement

Copier `.env.example` → `.env` à la racine (optionnel — les valeurs par défaut fonctionnent en local avec Docker Compose).

| Variable | Défaut | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Connexion PostgreSQL async |
| `REDIS_URL` | `redis://northledger-redis:6379` | Redis |
| `JWT_PRIVATE_KEY` | généré au build | Clé RS256 pour JWT |
| `JWT_PUBLIC_KEY` | généré au build | Vérification JWT |

---

## API

La documentation interactive Swagger est disponible en mode développement à **http://localhost:8010/docs**.

Exemple — obtenir un token :

```bash
curl -X POST http://localhost:8010/api/v1/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=demo@northledger.ca&password=demo"
```

Exemple — résumé trésorerie :

```bash
curl http://localhost:8010/api/v1/treasury/summary \
  -H "Authorization: Bearer <token>" \
  -H "X-Tenant-ID: 00000000-0000-0000-0000-000000000099"
```

---

## Roadmap

- [ ] Import OFX/QFX (rapprochement bancaire automatisé)
- [ ] Rapports financiers PDF (états financiers CPA Canada)
- [ ] Intégration Revenu Québec (production déclarations TVQ)
- [ ] Multi-devise avancé (couverture FX, gains/pertes latents)
- [ ] Module paie (DAS, T4/Relevé 1)

---

## Licence

MIT — voir [LICENSE](LICENSE)
