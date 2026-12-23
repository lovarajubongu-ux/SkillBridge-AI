# SkillBridge AI

SkillBridge AI is a Flask learning and career-development application. It provides student accounts, skill tracking, career-path comparisons, learning roadmaps, AI-agent chat, interview practice, PDF resume feedback, coding-solution storage, and activity summaries.

## Current functionality

- Flask application factory with modular blueprints and SQLAlchemy models.
- PostgreSQL configuration through `DATABASE_URL`; SQLite is the local zero-setup fallback.
- Password hashing, Flask-Login sessions, CSRF protection, per-account data ownership, upload size/type checks, and AI request rate limits.
- Time-limited password reset tokens with optional SMTP delivery. Configure SMTP before offering account recovery to real users.
- Eight specialized AI agents behind a central coordinator, each with a dedicated system prompt and provider-independent backend service.
- Gemini is the default provider. Groq can be configured as the primary or an explicitly enabled fallback. Hugging Face Inference Providers are disabled unless explicitly enabled because free accounts do not include inference credits.
- If no live/local AI provider is configured, AI requests return a clear service error instead of demo or fabricated success responses. The curated career-learning knowledge base is used only to ground live model prompts.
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

3. Edit `.env`. Set a unique random `SECRET_KEY`, paste the Supabase connection string into `DATABASE_URL`, and add your Gemini API key. Example:

   ```text
   DATABASE_URL=postgresql://postgres.PROJECT_REF:URL_ENCODED_PASSWORD@POOLER_HOST:5432/postgres
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=
   GEMINI_MODEL=gemini-helium
   GROQ_API_KEY=
   LLM_FALLBACK_PROVIDERS=
   ```

   The example URL is illustrative: use Supabase's copied connection string, replacing the password placeholder locally. The app normalizes `postgres://`/`postgresql://` URLs to the installed psycopg driver and requires SSL for remote PostgreSQL connections. Percent-encode reserved characters in the database password. Supabase direct connections can require IPv6; prefer the **Session pooler** URL for local development.

   Create a Gemini key in [Google AI Studio](https://aistudio.google.com/apikey) and a Groq key in [GroqCloud](https://console.groq.com/keys). Provider free tiers, models, and rate limits change and depend on account/project settings; verify the active quotas in [Google AI Studio](https://aistudio.google.com/rate-limit) and the [Groq Limits page](https://console.groq.com/settings/limits). See the current [Gemini models](https://ai.google.dev/gemini-api/docs/models), [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [Gemini pricing and data-use terms](https://ai.google.dev/gemini-api/docs/pricing), and [Groq rate limits](https://console.groq.com/docs/rate-limits) before use. The Gemini free tier may use prompts and responses to improve Google products, so do not submit sensitive information without considering the provider terms. Groq can be enabled as a fallback by setting `LLM_FALLBACK_PROVIDERS=groq`; fallback is otherwise disabled. Model IDs are configurable and must match what the provider currently allows on your account.

   Hugging Face Inference Providers are pay-as-you-go for free accounts and include no monthly credits for free users. Do not enable them unless you have credits/subscription and explicitly intend to use them; create a token at [Hugging Face settings](https://huggingface.co/settings/tokens), then set `HUGGINGFACE_ENABLED=true`, `HUGGINGFACE_ALLOW_PAID=true`, a model, and the token to opt in. For local inference without a hosted API, install Ollama and run `ollama pull qwen2.5:1.5b`; set `LLM_PROVIDER=ollama`, `AI_BASE_URL=http://127.0.0.1:11434/v1`, and `AI_MODEL=qwen2.5:1.5b`. Resume analysis still requires explicit consent. For password-reset email, configure `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `MAIL_FROM`. Keep `.env` private; it is ignored by Git.

4. Apply the included initial schema and run the app:

   ```powershell
   flask --app run.py db upgrade
   flask --app run.py seed-career-data
   flask --app run.py run --debug
   ```

   The seed command is safe to rerun: it adds missing career and skill reference records without deleting student data. Open `http://127.0.0.1:5000`. The initial migration is included in `migrations/`. After changing models, generate and apply a new migration with `flask --app run.py db migrate -m "Describe change"` and `flask --app run.py db upgrade`. Keep migration files under version control.

   Check integration status at `http://127.0.0.1:5000/api/health`. PostgreSQL should report `"database": "connected"` and `"database_engine": "postgresql"`; AI reports `"local"`, `"configured"`, or `"unconfigured"`. SQLite reports its engine explicitly.

### SQLite fallback

If `DATABASE_URL` is empty, the app uses `instance/skillbridge.db`; this is for development/testing only. With Supabase configured, the same Flask-Migrate command applies the schema to the hosted PostgreSQL database.

## Tests

```powershell
pytest
```

Tests use a temporary SQLite database and mocked provider responses; they do not require a running PostgreSQL server, API keys, or external AI calls.

## Agent API

All agent endpoints require an authenticated session and CSRF protection. The browser sends requests to Flask; provider keys stay on the server. Agent responses are stored in the signed-in student's conversation history.

| Agent | Endpoint |
| --- | --- |
| Tutor | `POST /api/agents/tutor/chat` |
| Career advisor | `POST /api/agents/career/recommend` |
| Skill gap analyzer | `POST /api/agents/skills/analyze` |
| Learning roadmap | `POST /api/agents/roadmap/generate` |
| Interview question | `POST /api/agents/interview/start` |
| Interview feedback | `POST /api/agents/interview/evaluate` |
| Resume analyzer | `POST /api/agents/resume/analyze` (multipart form) |
| Coding assistant | `POST /api/agents/coding/assist` |
| Placement preparation | `POST /api/agents/placement/generate` |

The generic `POST /api/ai/<agent_type>` chat endpoint remains available. Continue a conversation by including its `conversation_id`; list and retrieve the signed-in user's history at `GET /api/ai/<agent_type>/conversations` and `GET /api/ai/<agent_type>/conversations/<id>`.

Example JSON body for a tutor request:

```json
{"message":"Explain Python loops with a beginner-friendly example"}
```

Successful conversational agent requests return `answer`, `mode`, and `conversation_id`; resume analysis returns `analysis`. A request without an available provider returns `503` with a clear error; it never substitutes a static response. Skill readiness is calculated transparently as the mean of `min(self-reported level, 70) / 70` across the selected career's required skills. It is a planning estimate, not a formal assessment.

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
- Restrict database credentials and AI keys to the server environment. Do not put secrets in frontend code. Route AI traffic through the Flask backend.
- Review each provider's current data-use, pricing, model-access, and quota terms before enabling it. Gemini free-tier inputs/outputs may be used to improve Google's products; the resume form explicitly discloses Gemini when it is in the configured provider chain and requires consent. The configured chain is not a guarantee of free availability.
- Resume files are stored under `uploads/` using generated names and are not served through a public route. Uploaded documents can contain sensitive personal data; configure retention/deletion policies before production use.
- Code submitted for practice is never run. A real code runner requires a separate isolated sandbox/container service with strict resource and network limits.
- AI output can be inaccurate. Review advice before relying on it for career or hiring decisions.
- Configure database backups, HTTPS, monitoring, and a production WSGI server (for example, Waitress or Gunicorn on a supported platform) before public launch.
