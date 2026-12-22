# SkillBridge AI

SkillBridge AI is a Flask learning and career-development application. It provides student accounts, skill tracking, career-path comparisons, learning roadmaps, AI-agent chat, interview practice, PDF resume feedback, coding-solution storage, and activity summaries.

## Current functionality

- Flask application factory with modular blueprints and SQLAlchemy models.
- PostgreSQL configuration through `DATABASE_URL`; SQLite is the local zero-setup fallback.
- Password hashing, Flask-Login sessions, CSRF protection, per-account data ownership, upload size/type checks, and AI request rate limits.
- Time-limited password reset tokens with optional SMTP delivery. Configure SMTP before offering account recovery to real users.
- Eight specialized AI prompt roles behind a central coordinator, grounded by a curated career-learning knowledge base. Supports OpenAI-compatible APIs and local Ollama; without a configured provider, relevant dataset guidance is returned in demo mode.
- A curated career-learning knowledge base grounds agent prompts and supplies relevant demo guidance for common questions without an API key.
- A curated starter catalog of 12 career paths and their foundational skills, used by skill-gap analysis and dashboard recommendations.
- `GET /api/health` reports database connectivity and whether an OpenAI key is configured; it never exposes credentials.
- Roadmaps and self-reported skill levels are stored in the database.
- Coding submissions are stored but never executed by the Flask server.
- PDF text extraction and AI feedback are implemented for text-based PDFs. Scanned-image OCR is not included.

## Stack

Python, Flask, Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Flask-WTF, Flask-Limiter, PostgreSQL, Bootstrap 5, vanilla JavaScript, and Chart.js assets.

## Setup on Windows

1. Install Python 3.10+ and create a hosted PostgreSQL project in [Supabase](https://supabase.com/dashboard). In the project, open **Connect**, choose **Session pooler**, and copy its connection string. A pooler connection works from typical IPv4-only desktop networks; use the exact host and username Supabase provides.

2. From PowerShell in the project directory:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Edit `.env`. Set a unique random `SECRET_KEY`, paste the Supabase connection string into `DATABASE_URL`, and add your OpenAI key when available. Example:

   ```text
   DATABASE_URL=postgresql://postgres.PROJECT_REF:URL_ENCODED_PASSWORD@POOLER_HOST:5432/postgres
   OPENAI_API_KEY=
   AI_PROVIDER=openai
   AI_MODEL=gpt-4.1-mini
   ```

   The example URL is illustrative: use Supabase's copied connection string, replacing the password placeholder locally. The app normalizes `postgres://`/`postgresql://` URLs to the installed psycopg driver and requires SSL for remote PostgreSQL connections. Percent-encode reserved characters in the database password. Supabase direct connections can require IPv6; prefer the **Session pooler** URL for local development.

   `OPENAI_API_KEY` is a secret; do not share it in chat or commit it. The model defaults to `gpt-4.1-mini`. For local inference without a paid API key, install Ollama and run `ollama pull qwen2.5:1.5b`. Set `AI_PROVIDER=ollama`, `AI_BASE_URL=http://127.0.0.1:11434/v1`, and `AI_MODEL=qwen2.5:1.5b` in `.env`; leave `OPENAI_API_KEY` blank. The local model uses your computer's resources and is available only where Ollama is running. Resume analysis still requires explicit consent. For password-reset email, configure `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `MAIL_FROM`. Keep `.env` private; it is ignored by Git.

4. Apply the included initial schema and run the app:

   ```powershell
   flask --app run.py db upgrade
   flask --app run.py seed-career-data
   flask --app run.py run --debug
   ```

   The seed command is safe to rerun: it adds missing career and skill reference records without deleting student data. Open `http://127.0.0.1:5000`. The initial migration is included in `migrations/`. After changing models, generate and apply a new migration with `flask --app run.py db migrate -m "Describe change"` and `flask --app run.py db upgrade`. Keep migration files under version control.

   Check integration status at `http://127.0.0.1:5000/api/health`. PostgreSQL should report `"database": "connected"` and `"database_engine": "postgresql"`; AI reports `"local"` for Ollama, `"configured"` for a keyed API, or `"demo"` otherwise. SQLite reports its engine explicitly.

### SQLite fallback

If `DATABASE_URL` is empty, the app uses `instance/skillbridge.db`; this is for development/testing only. With Supabase configured, the same Flask-Migrate command applies the schema to the hosted PostgreSQL database.

## Tests

```powershell
pytest
```

Tests use a temporary SQLite database and do not require a running PostgreSQL server or external AI service.

## Project layout

```text
app/
  agents/       Agent coordinator and specialized prompts
  models/       Authentication, learning, and activity models
  routes/       Auth, dashboard, learning, AI, and activity blueprints
  services/     Provider integration
  static/       CSS and JavaScript
  templates/    Jinja pages
config.py       Environment configuration
run.py          Flask application entry point
tests/          Pytest suite
uploads/        Private resume uploads (ignored by Git)
```

## Security and production notes

- Set `APP_ENV=production` behind HTTPS and provide a cryptographically random `SECRET_KEY` of at least 32 characters; production mode requires PostgreSQL and rejects placeholder secrets.
- Set `SESSION_COOKIE_SECURE=true` when serving over HTTPS.
- Configure a persistent rate-limit backend for multi-process production deployments; the default in-memory limiter is for development.
- Restrict database credentials and AI keys to the server environment. Do not put secrets in frontend code.
- Resume files are stored under `uploads/` using generated names and are not served through a public route. Uploaded documents can contain sensitive personal data; configure retention/deletion policies before production use.
- Code submitted for practice is never run. A real code runner requires a separate isolated sandbox/container service with strict resource and network limits.
- AI output can be inaccurate. Review advice before relying on it for career or hiring decisions.
- Configure database backups, HTTPS, monitoring, and a production WSGI server (for example, Waitress or Gunicorn on a supported platform) before public launch.
