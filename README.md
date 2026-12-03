<<<<<<< HEAD
﻿# Khelpulse Sports Intelligence Platform

Backend for collecting athletics data and records from official sources. It uses MongoDB for raw source data and PostgreSQL for future validated structured data. The initial directory importer is resumable; PostgreSQL tables are not created until the athlete model is defined.

## Backend structure

- `backend/app/core/` — application settings and shared configuration.
- `backend/app/db/` — reusable MongoDB client and SQLAlchemy engine/session helpers.
- `backend/app/models/` — future structured database models.
- `backend/app/schemas/` — API input and output schemas.
- `backend/app/repositories/` — database access operations.
- `backend/app/ingestion/sources/indian_athletics/` — importer for the official Indian athletics directory.
- `backend/app/services/` — business logic.
- `backend/app/api/v1/endpoints/` — HTTP endpoints, including health checks.
- `backend/tests/` — automated tests.

## Install and run on Windows

Open PowerShell at the project root:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

If PowerShell blocks activation, use Command Prompt:

```bat
.venv\Scripts\activate.bat
```

## Database configuration

Copy the example file to `backend/.env` and edit the connection values:

```powershell
Copy-Item .env.example .env
```

- `MONGODB_URI` is a PyMongo connection URI.
- `MONGODB_DATABASE` is `sports_intelligence_platform` by default.
- `MONGODB_RAW_ATHLETES_COLLECTION` is `raw_athletes` by default.
- `POSTGRESQL_URL` is a SQLAlchemy URL using the psycopg driver and the `sports_intelligence_platform` database.

Settings load from `backend/.env`; matching environment variables can also override them. Keep credentials private and do not commit `.env`.

## Check the API

- `GET http://127.0.0.1:8000/health` checks whether the API is responding.
- `GET http://127.0.0.1:8000/health/databases` checks MongoDB and PostgreSQL connectivity.
- `http://127.0.0.1:8000/docs` opens interactive API documentation.

No PostgreSQL tables are created. The `get_db_session` helper is available for future API endpoints.

## Import the official athlete directory

The importer saves public directory listing text, the profile URL, source identifiers, and collection timestamps into MongoDB. It does not fetch each individual profile page or copy detailed profile fields such as date of birth. Existing records are updated on reruns, and a MongoDB checkpoint lets interrupted runs resume.

From `backend`, run the complete directory import:

```powershell
python -m app.ingestion.sources.indian_athletics.athlete_directory
```

The crawler requests pages sequentially with a 1.5 second delay. A full directory crawl can take hours. To limit a run:

```powershell
python -m app.ingestion.sources.indian_athletics.athlete_directory --max-pages 2
```

The previous crawl was stopped during the database rename. Its checkpoint and collected records were migrated, so running the command resumes after the last saved page. Use `--start-page 1` to restart from page one; records are upserted rather than duplicated. Increase the request pause with `--delay 3` if needed.
=======
# sports-intelligence-platform
Sports Intelligence Platform - Athlete data collection, backend and frontend
>>>>>>> d7fa13748ffeeca0e1f3cdcc12c8458cb11c052f
