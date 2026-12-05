# StudyMate-AI – Your Personal Assistant Agent

**StudyMate-AI** is a full-stack, responsive AI personal assistant web application built with **Flask**, **SQLite**, **Chart.js**, and **HTML5/CSS3/JavaScript**. Unlike generic chatbots that forget user context, StudyMate-AI persists your profile, goals, habits, preferences, and progress in SQLite and uses them to personalize every chat response, daily schedule, and proactive recommendation.

## Features

- **User Profile & Onboarding**: Collects and updates name, age range, interests, goals, preferences, daily routine, and focus hours.
- **Long-Term AI Memory (SQLite)**: Stores categorized memories (`goal`, `preference`, `habit`, `progress`, `context`), retrieves relevant memories for AI replies, and provides a full **My Memory** dashboard to search, filter, add, edit, and delete memories.
- **Privacy Shield**: Automatically detects sensitive personal information (IDs, financial numbers, credentials, medical records) and blocks saving without explicit user permission.
- **Personalized AI Chatbot**: Generates tailored responses using saved memories, profile attributes, conversation history, and today's task progress. Works with **OpenAI** or **Google Gemini** via `.env`, or runs in clearly labelled **Demo Mode** when no API key is set.
- **Smart Daily Planner**: Generates adaptive daily schedules based on user goals, routine, available hours, and completion trends, with full task CRUD.
- **Progress Tracker**: Tracks daily/weekly completion, streaks, achievements, and compares this week vs. last week using **Chart.js**, plus one-click adaptive planning for tomorrow.
- **Proactive Suggestions**: Real-time reminders for incomplete tasks, memory-aligned advice, and motivation grounded in actual achievements.

## Project Structure

```text
StudyMate-AI/
├── app.py                  # Flask application, pages, and REST API routes
├── config.py               # Environment configuration & AI mode detection
├── database.py             # SQLite schema, CRUD operations, and demo seed data
├── ai_engine.py            # Memory retrieval, PII guard, chat & planner engine
├── requirements.txt        # Python dependencies
├── .env.example            # Sample environment configuration
├── static/
│   ├── css/style.css       # Purple/blue/dark SaaS responsive stylesheet
│   └── js/
│       ├── main.js         # Interactive UI, modals, fetch API handlers
│       └── charts.js       # Chart.js progress & comparison charts
└── templates/
    ├── base.html           # App shell & sidebar navigation
    ├── auth.html           # Login / Registration & demo persona selector
    ├── onboarding.html     # Onboarding & Profile Setup
    ├── dashboard.html      # Main Dashboard
    ├── chat.html           # AI Assistant Chat
    ├── memory.html         # My Memory Dashboard
    ├── planner.html        # Smart Daily Planner
    ├── progress.html       # Progress Tracker
    └── settings.html       # Settings & Profile Update
```

## Installation & Execution (Windows PowerShell)

1. **Create and activate a virtual environment** (if not already created):
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
   *(If `python` points to the Microsoft Store stub, use your installed Python path, e.g. `C:\Users\HP\AppData\Local\Programs\Python\Python313\python.exe -m venv venv`.)*

2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure environment variables (optional)**:
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` to add `OPENAI_API_KEY` or `GEMINI_API_KEY` if you want live cloud LLM responses. Leave blank to run in clearly labelled **Demo Mode**.

4. **Run the application**:
   ```powershell
   .\venv\Scripts\python.exe app.py
   ```
   Keep this terminal running. Open the website in a browser; do not paste the URL directly into PowerShell:
   ```powershell
   Start-Process "http://127.0.0.1:5000/chat"
   ```
   You can also paste `http://127.0.0.1:5000/chat` into Chrome or Edge's address bar.

   If the virtual environment is activated, `python app.py` works as well.

## Production Deployment

Set production-only secrets in the environment; never commit them to the repository:

```bash
export ENVIRONMENT=production
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export DATABASE_PATH=/secure/path/studymate-ai.db
export RATELIMIT_STORAGE_URI=redis://:password@localhost:6379/0
gunicorn --bind 0.0.0.0:$PORT backend.wsgi:app
```

Production startup fails if `SECRET_KEY` is missing or shorter than 32 characters. Use Redis (or another shared backend) for rate-limit storage when running more than one application process. Gunicorn is installed on supported Unix-like deployment environments; Windows local development should continue using `python app.py`.

## Demo Accounts

### Backend and frontend layout

The application implementation is separated into two folders:

- `backend/` contains Flask routes, configuration, SQLite operations, AI logic, and the WSGI entry point.
- `frontend/` contains Jinja templates, CSS, JavaScript, and Chart.js assets.

The root `app.py`, `wsgi.py`, and compatibility modules remain as small entry points so existing commands and integrations continue to work.

You can register your own account or click a one-click demo persona on the Login page to compare how StudyMate-AI adapts to different users:

| Persona | Email | Password | Profile Focus |
|---|---|---|---|
| **Alex Rivera** | `alex@persona.ai` | `demo1234` | Developer & Fitness • Morning Deep Work |
| **Maya Chen** | `maya@persona.ai` | `demo1234` | Medical Student • Visual Study & Illustration |
