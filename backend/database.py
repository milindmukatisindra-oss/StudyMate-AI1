from contextlib import contextmanager
import json
import re
import sqlite3
from datetime import date, datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from backend.config import Config


@contextmanager
def get_db():
    """Yield a SQLite connection that commits/rolls back and always closes cleanly."""
    conn = sqlite3.connect(Config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _now_iso():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    """Initialize SQLite tables and seed demo accounts if empty."""
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                name TEXT NOT NULL,
                age_range TEXT DEFAULT '25-34',
                interests TEXT DEFAULT '',
                goals TEXT DEFAULT '',
                preferences TEXT DEFAULT '',
                daily_routine TEXT DEFAULT '',
                available_hours REAL DEFAULT 4.0,
                allow_auto_memory INTEGER DEFAULT 1,
                onboarding_complete INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                importance INTEGER DEFAULT 3,
                source TEXT DEFAULT 'manual',
                is_sensitive INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                task_date TEXT NOT NULL,
                time_slot TEXT DEFAULT '09:00 AM',
                duration_mins INTEGER DEFAULT 30,
                priority TEXT DEFAULT 'medium',
                category TEXT DEFAULT 'focus',
                status TEXT DEFAULT 'pending',
                is_ai_generated INTEGER DEFAULT 0,
                completed_at TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                used_memories TEXT DEFAULT '[]',
                mode TEXT DEFAULT 'demo',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                action_type TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed demo users if users table is empty
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            _seed_demo_users(conn)


def _seed_demo_users(conn):
    """Create two distinct demo user personas with realistic history."""
    today = date.today()
    now = _now_iso()

    # Demo User 1: Alex Rivera (Developer & Fitness Enthusiast)
    cur = conn.execute(
        """
        INSERT INTO users (
            email, password_hash, name, age_range, interests, goals,
            preferences, daily_routine, available_hours, allow_auto_memory,
            onboarding_complete, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?)
        """,
        (
            "alex@persona.ai",
            generate_password_hash("demo1234"),
            "Alex Rivera",
            "25-34",
            "Full-Stack AI, Strength Training, Deep Work, Sci-Fi Reading",
            "Launch SaaS MVP in 6 weeks, Train 4x per week, Read 20 pages daily",
            "Morning deep work, concise actionable bullet points, 50/10 focus blocks",
            "Wake 6:30 AM, Deep Work 7:30-11:30 AM, Gym 5:30 PM, Read & Wind Down 9:30 PM",
            4.5,
            now,
        ),
    )
    alex_id = cur.lastrowid

    alex_memories = [
        ("goal", "Primary objective: Ship the StudyMate-AI SaaS MVP within 6 weeks.", 5, "onboarding"),
        ("goal", "Fitness goal: Complete 4 strength training workouts each week.", 4, "onboarding"),
        ("preference", "Prefers concise, bulleted advice and 50-minute deep-work sprints.", 5, "onboarding"),
        ("habit", "Most productive between 7:30 AM and 11:30 AM before checking Slack or email.", 4, "chat"),
        ("progress", "Completed backend authentication and database schema ahead of schedule last week.", 4, "system"),
        ("context", "Enjoys hard sci-fi novels before sleep to reduce screen time.", 3, "chat"),
    ]
    alex_mem_rows = []
    for cat, content, imp, src in alex_memories:
        mcur = conn.execute(
            """
            INSERT INTO memories (user_id, category, content, importance, source, is_sensitive, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (alex_id, cat, content, imp, src, now, now),
        )
        alex_mem_rows.append({"id": mcur.lastrowid, "category": cat, "content": content})

    # 14-day history for Alex (showing upward momentum from last week to this week)
    alex_history = [
        # Last week (days -13 to -7): ~62% completion
        (-13, "API endpoint scaffolding", "focus", "high", 50, "completed"),
        (-13, "Upper body strength session", "health", "medium", 45, "completed"),
        (-13, "Read 20 pages Dune", "personal", "low", 25, "pending"),
        (-12, "Database indexing review", "focus", "high", 45, "completed"),
        (-12, "Evening mobility stretch", "health", "low", 20, "pending"),
        (-11, "UI wireframe polish", "focus", "medium", 60, "completed"),
        (-11, "Read 20 pages", "personal", "low", 25, "completed"),
        (-10, "Lower body workout", "health", "high", 50, "pending"),
        (-10, "Write unit tests", "focus", "high", 50, "completed"),
        (-9, "Refactor auth middleware", "focus", "medium", 40, "completed"),
        (-8, "5km recovery jog", "health", "medium", 35, "pending"),
        (-7, "Weekly sprint retrospective", "routine", "medium", 30, "completed"),
        # This week (days -6 to -1): ~83% completion
        (-6, "Build memory retrieval scorer", "focus", "high", 50, "completed"),
        (-6, "Push-day gym workout", "health", "high", 45, "completed"),
        (-5, "Optimize dashboard CSS grid", "focus", "medium", 45, "completed"),
        (-5, "Read 20 pages sci-fi", "personal", "low", 25, "completed"),
        (-4, "Pull-day strength training", "health", "high", 50, "completed"),
        (-4, "Test API error states", "focus", "medium", 40, "completed"),
        (-3, "Draft launch landing copy", "focus", "medium", 45, "pending"),
        (-3, "Evening hydration & stretch", "health", "low", 15, "completed"),
        (-2, "Integrate Chart.js metrics", "focus", "high", 60, "completed"),
        (-2, "Leg day workout", "health", "high", 50, "completed"),
        (-1, "Code review & bug bash", "focus", "high", 50, "completed"),
        (-1, "Read 20 pages before bed", "personal", "low", 25, "pending"),
    ]
    for offset, title, cat, prio, mins, status in alex_history:
        tdate = (today + timedelta(days=offset)).isoformat()
        comp_at = f"{tdate} 18:00:00" if status == "completed" else None
        conn.execute(
            """
            INSERT INTO tasks (user_id, title, description, task_date, time_slot, duration_mins, priority, category, status, is_ai_generated, completed_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (alex_id, title, f"Scheduled {cat} block aligned with your weekly goals.", tdate, "09:00 AM", mins, prio, cat, status, comp_at, now),
        )

    # Today's tasks for Alex
    today_str = today.isoformat()
    alex_today = [
        ("Deep Work: Finalize SaaS MVP onboarding flow", "Use a 50/10 Pomodoro block during your peak morning window.", "07:30 AM", 50, "high", "focus", "completed"),
        ("Review AI memory retrieval accuracy", "Test how saved preferences shape daily planner output.", "09:00 AM", 45, "high", "focus", "pending"),
        ("Strength Training: Upper Body & Core", "Hit compound lifts at 5:30 PM as planned in your routine.", "05:30 PM", 50, "high", "health", "pending"),
        ("Read 20 pages of your sci-fi novel", "Screen-free wind-down habit before 10:00 PM.", "09:30 PM", 25, "low", "personal", "pending"),
    ]
    for title, desc, slot, mins, prio, cat, status in alex_today:
        comp_at = now if status == "completed" else None
        conn.execute(
            """
            INSERT INTO tasks (user_id, title, description, task_date, time_slot, duration_mins, priority, category, status, is_ai_generated, completed_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (alex_id, title, desc, today_str, slot, mins, prio, cat, status, comp_at, now),
        )

    conn.execute(
        """
        INSERT INTO chat_messages (user_id, role, content, used_memories, mode, created_at)
        VALUES (?, 'assistant', ?, ?, 'demo', ?)
        """,
        (
            alex_id,
            "Welcome back, Alex! I checked your morning schedule and saved goals. Since your peak focus window is 7:30–11:30 AM and you already knocked out the onboarding flow, want to tackle the AI memory retrieval review next using a 50/10 block?",
            json.dumps([alex_mem_rows[0], alex_mem_rows[3]]),
            now,
        ),
    )

    alex_activities = [
        ("task_completed", "Completed 'Deep Work: Finalize SaaS MVP onboarding flow'"),
        ("memory_saved", "Saved habit: Peak productivity between 7:30 AM and 11:30 AM"),
        ("plan_generated", "Generated personalized morning-first daily schedule"),
    ]
    for act_type, desc in alex_activities:
        conn.execute(
            "INSERT INTO activities (user_id, action_type, description, created_at) VALUES (?, ?, ?, ?)",
            (alex_id, act_type, desc, now),
        )

    # Demo User 2: Maya Chen (Medical Student & Digital Illustrator)
    cur2 = conn.execute(
        """
        INSERT INTO users (
            email, password_hash, name, age_range, interests, goals,
            preferences, daily_routine, available_hours, allow_auto_memory,
            onboarding_complete, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?)
        """,
        (
            "maya@persona.ai",
            generate_password_hash("demo1234"),
            "Maya Chen",
            "18-24",
            "Clinical Anatomy, Digital Illustration, Mindfulness, Lo-fi Study Music",
            "Score 90%+ on clinical anatomy exams, Complete 3 digital illustrations per month, Sleep 8 hours nightly",
            "Visual study techniques, warm encouraging tone, spaced repetition flashcards",
            "Wake 7:30 AM, Lectures 9 AM-2 PM, Study Blocks 3-6 PM, Sketching & Relax 8 PM",
            3.5,
            now,
        ),
    )
    maya_id = cur2.lastrowid

    maya_memories = [
        ("goal", "Target 90%+ in upcoming clinical anatomy exams using spaced repetition.", 5, "onboarding"),
        ("goal", "Maintain consistent 8-hour sleep schedule and wind down by 10:30 PM.", 4, "onboarding"),
        ("preference", "Prefers warm, encouraging explanations and visual/diagrammatic study tips.", 5, "onboarding"),
        ("habit", "Sketches digital illustrations at 8:00 PM to decompress after heavy study days.", 4, "chat"),
        ("progress", "Mastered cranial nerve flashcards with 92% recall rate this week.", 4, "system"),
    ]
    maya_mem_rows = []
    for cat, content, imp, src in maya_memories:
        mcur = conn.execute(
            """
            INSERT INTO memories (user_id, category, content, importance, source, is_sensitive, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (maya_id, cat, content, imp, src, now, now),
        )
        maya_mem_rows.append({"id": mcur.lastrowid, "category": cat, "content": content})

    maya_history = [
        (-10, "Review thoracic anatomy diagrams", "learning", "high", 45, "completed"),
        (-9, "Anki spaced repetition deck", "learning", "high", 30, "completed"),
        (-8, "Mindfulness breathing break", "health", "low", 15, "pending"),
        (-5, "Cranial nerve flashcard quiz", "learning", "high", 40, "completed"),
        (-4, "Digital portrait color study", "personal", "medium", 45, "completed"),
        (-2, "Cardiovascular system summary", "learning", "high", 50, "completed"),
        (-1, "10-minute guided meditation", "health", "medium", 15, "completed"),
    ]
    for offset, title, cat, prio, mins, status in maya_history:
        tdate = (today + timedelta(days=offset)).isoformat()
        comp_at = f"{tdate} 19:00:00" if status == "completed" else None
        conn.execute(
            """
            INSERT INTO tasks (user_id, title, description, task_date, time_slot, duration_mins, priority, category, status, is_ai_generated, completed_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (maya_id, title, "Personalized study & creative wellness block.", tdate, "03:30 PM", mins, prio, cat, status, comp_at, now),
        )

    maya_today = [
        ("Spaced Repetition: Neuroanatomy Flashcards", "Focus on visual pathways with lo-fi study music.", "03:00 PM", 45, "high", "learning", "completed"),
        ("Sketch Anatomical Heart Diagram", "Combine visual learning with illustration practice.", "04:30 PM", 40, "high", "learning", "pending"),
        ("Evening Digital Illustration Session", "Unwind creatively after afternoon study blocks.", "08:00 PM", 45, "medium", "personal", "pending"),
        ("Digital Sunset & Sleep Prep", "Step away from screens by 10:00 PM for 8 hours rest.", "10:00 PM", 20, "medium", "health", "pending"),
    ]
    for title, desc, slot, mins, prio, cat, status in maya_today:
        comp_at = now if status == "completed" else None
        conn.execute(
            """
            INSERT INTO tasks (user_id, title, description, task_date, time_slot, duration_mins, priority, category, status, is_ai_generated, completed_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (maya_id, title, desc, today_str, slot, mins, prio, cat, status, comp_at, now),
        )

    conn.execute(
        """
        INSERT INTO chat_messages (user_id, role, content, used_memories, mode, created_at)
        VALUES (?, 'assistant', ?, ?, 'demo', ?)
        """,
        (
            maya_id,
            "Hi Maya! Amazing work reaching 92% recall on your cranial nerve flashcards! For your 3–6 PM study block today, I balanced visual heart diagram sketching with your 8:00 PM creative illustration break so you stay energized for an 8-hour night of sleep.",
            json.dumps([maya_mem_rows[2], maya_mem_rows[4]]),
            now,
        ),
    )

    conn.execute(
        "INSERT INTO activities (user_id, action_type, description, created_at) VALUES (?, 'task_completed', 'Completed Neuroanatomy Flashcards session', ?)",
        (maya_id, now),
    )


# --- User Operations ---

def create_user(email, password, name):
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email.lower().strip(),)).fetchone()
        if existing:
            return None, "An account with this email already exists."
        now = _now_iso()
        cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, name, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (email.lower().strip(), generate_password_hash(password), name.strip(), now),
        )
        return cur.lastrowid, None


def authenticate_user(email, password):
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email.lower().strip(),)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return None
        return dict(user)


def get_user_by_id(user_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def update_user_profile(user_id, data):
    try:
        available_hours = float(data.get("available_hours") or 4.0)
    except (TypeError, ValueError):
        available_hours = 4.0
    available_hours = max(0.5, min(16.0, available_hours))

    with get_db() as conn:
        conn.execute(
            """
            UPDATE users
            SET name = ?, age_range = ?, interests = ?, goals = ?,
                preferences = ?, daily_routine = ?, available_hours = ?,
                allow_auto_memory = ?, onboarding_complete = 1
            WHERE id = ?
            """,
            (
                str(data.get("name") or "").strip(),
                str(data.get("age_range") or "25-34").strip(),
                str(data.get("interests") or "").strip(),
                str(data.get("goals") or "").strip(),
                str(data.get("preferences") or "").strip(),
                str(data.get("daily_routine") or "").strip(),
                available_hours,
                1 if data.get("allow_auto_memory", True) else 0,
                user_id,
            ),
        )
        log_activity(user_id, "profile_updated", "Updated personal profile & routine preferences", conn=conn)


# --- Memory Operations ---

def list_memories(user_id, category=None, search=None):
    query = "SELECT * FROM memories WHERE user_id = ?"
    params = [user_id]
    if category and category != "all":
        query += " AND category = ?"
        params.append(category)
    if search:
        query += " AND LOWER(content) LIKE ?"
        params.append(f"%{search.lower().strip()}%")
    query += " ORDER BY importance DESC, updated_at DESC"
    with get_db() as conn:
        return [dict(r) for r in conn.execute(query, params).fetchall()]


def create_memory(user_id, category, content, importance=3, source="manual", is_sensitive=0):
    now = _now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO memories (user_id, category, content, importance, source, is_sensitive, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, category, content.strip(), int(importance), source, int(is_sensitive), now, now),
        )
        log_activity(user_id, "memory_saved", f"Saved {category} memory: {content.strip()[:60]}", conn=conn)
        return dict(conn.execute("SELECT * FROM memories WHERE id = ?", (cur.lastrowid,)).fetchone())


def get_memory_counts(user_id):
    counts = {"all": 0, "goal": 0, "preference": 0, "habit": 0, "progress": 0, "context": 0}
    with get_db() as conn:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS cnt FROM memories WHERE user_id = ? GROUP BY category",
            (user_id,),
        ).fetchall()
    for r in rows:
        counts["all"] += r["cnt"]
        if r["category"] in counts:
            counts[r["category"]] = r["cnt"]
    return counts


def update_memory(user_id, memory_id, category, content, importance, is_sensitive=None):
    now = _now_iso()
    imp = max(1, min(5, int(importance)))
    with get_db() as conn:
        if is_sensitive is None:
            res = conn.execute(
                """
                UPDATE memories
                SET category = ?, content = ?, importance = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (category, content.strip(), imp, now, memory_id, user_id),
            )
        else:
            res = conn.execute(
                """
                UPDATE memories
                SET category = ?, content = ?, importance = ?, is_sensitive = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (category, content.strip(), imp, int(is_sensitive), now, memory_id, user_id),
            )
        if res.rowcount == 0:
            return None
        log_activity(user_id, "memory_edited", f"Updated memory #{memory_id} ({category})", conn=conn)
        return dict(conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone())


def delete_memory(user_id, memory_id):
    with get_db() as conn:
        res = conn.execute("DELETE FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id))
        if res.rowcount > 0:
            log_activity(user_id, "memory_edited", f"Deleted memory #{memory_id}", conn=conn)
        return res.rowcount > 0


# --- Task & Planner Operations ---

def list_tasks(user_id, task_date=None):
    with get_db() as conn:
        if task_date:
            rows = conn.execute(
                """
                SELECT * FROM tasks WHERE user_id = ? AND task_date = ?
                ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,
                         CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                         id ASC
                """,
                (user_id, task_date),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE user_id = ? ORDER BY task_date DESC, id ASC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def create_task(user_id, title, description="", task_date=None, time_slot="09:00 AM", duration_mins=30, priority="medium", category="focus", is_ai_generated=0):
    tdate = task_date or date.today().isoformat()
    now = _now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (user_id, title, description, task_date, time_slot, duration_mins, priority, category, status, is_ai_generated, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (user_id, title.strip(), description.strip(), tdate, time_slot, int(duration_mins), priority, category, int(is_ai_generated), now),
        )
        log_activity(user_id, "task_added", f"Added task: {title.strip()[:60]}", conn=conn)
        return dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone())


def update_task(user_id, task_id, fields):
    allowed = {"title", "description", "task_date", "time_slot", "duration_mins", "priority", "category", "status"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if "title" in updates:
        updates["title"] = str(updates["title"]).strip()
        if not updates["title"]:
            return None
    if "description" in updates:
        updates["description"] = str(updates["description"]).strip()
    if "duration_mins" in updates:
        try:
            updates["duration_mins"] = max(5, min(480, int(updates["duration_mins"])))
        except (TypeError, ValueError):
            return None
    if "priority" in updates and updates["priority"] not in {"high", "medium", "low"}:
        return None
    if "status" in updates:
        if updates["status"] not in {"pending", "completed"}:
            return None
        updates["completed_at"] = _now_iso() if updates["status"] == "completed" else None
    if not updates:
        return None

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [task_id, user_id]
    with get_db() as conn:
        res = conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ? AND user_id = ?", values)
        if res.rowcount == 0:
            return None
        row = dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())
        if updates.get("status") == "completed":
            log_activity(user_id, "task_completed", f"Completed '{row['title'][:55]}'", conn=conn)
        return row


def export_user_data(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return None
    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
    return {
        "profile": safe_user,
        "memories": list_memories(user_id),
        "tasks": list_tasks(user_id),
        "chat_history": list_chat_messages(user_id, limit=200),
        "progress_summary": get_progress_stats(user_id),
    }


def delete_task(user_id, task_id):
    with get_db() as conn:
        res = conn.execute("DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id))
        return res.rowcount > 0


# --- Chat Operations ---

def list_chat_messages(user_id, limit=40):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        result = []
        for r in reversed(rows):
            item = dict(r)
            try:
                item["used_memories"] = json.loads(item["used_memories"] or "[]")
            except json.JSONDecodeError:
                item["used_memories"] = []
            result.append(item)
        return result


def save_chat_message(user_id, role, content, used_memories=None, mode="demo"):
    now = _now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO chat_messages (user_id, role, content, used_memories, mode, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, role, content, json.dumps(used_memories or []), mode, now),
        )
        if role == "user":
            log_activity(user_id, "chat", f"Asked StudyMate-AI: {content[:55]}", conn=conn)
        row = dict(conn.execute("SELECT * FROM chat_messages WHERE id = ?", (cur.lastrowid,)).fetchone())
        row["used_memories"] = used_memories or []
        return row


def clear_chat_history(user_id):
    with get_db() as conn:
        conn.execute("DELETE FROM chat_messages WHERE user_id = ?", (user_id,))


# --- Activity & Progress Analytics ---

def log_activity(user_id, action_type, description, conn=None):
    now = _now_iso()
    if conn is not None:
        conn.execute(
            "INSERT INTO activities (user_id, action_type, description, created_at) VALUES (?, ?, ?, ?)",
            (user_id, action_type, description, now),
        )
    else:
        with get_db() as c:
            c.execute(
                "INSERT INTO activities (user_id, action_type, description, created_at) VALUES (?, ?, ?, ?)",
                (user_id, action_type, description, now),
            )


def list_activities(user_id, limit=10):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM activities WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_progress_stats(user_id):
    """Compute daily, weekly, previous-week comparison, category breakdown, streaks & achievements."""
    today = date.today()
    today_str = today.isoformat()
    week_start = (today - timedelta(days=6)).isoformat()
    prev_week_start = (today - timedelta(days=13)).isoformat()
    prev_week_end = (today - timedelta(days=7)).isoformat()

    with get_db() as conn:
        user_row = conn.execute("SELECT goals FROM users WHERE id = ?", (user_id,)).fetchone()
        all_tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE user_id = ?", (user_id,)).fetchall()]

    today_tasks = [t for t in all_tasks if t["task_date"] == today_str]
    today_done = sum(1 for t in today_tasks if t["status"] == "completed")
    today_total = len(today_tasks)
    today_pct = round((today_done / today_total) * 100) if today_total else 0

    this_week = [t for t in all_tasks if week_start <= t["task_date"] <= today_str]
    tw_done = sum(1 for t in this_week if t["status"] == "completed")
    tw_total = len(this_week)
    tw_pct = round((tw_done / tw_total) * 100) if tw_total else 0

    prev_week = [t for t in all_tasks if prev_week_start <= t["task_date"] <= prev_week_end]
    pw_done = sum(1 for t in prev_week if t["status"] == "completed")
    pw_total = len(prev_week)
    pw_pct = round((pw_done / pw_total) * 100) if pw_total else 0

    delta_pct = tw_pct - pw_pct

    # 7-day chart series
    daily_series = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        d_str = d.isoformat()
        day_tasks = [t for t in all_tasks if t["task_date"] == d_str]
        done_c = sum(1 for t in day_tasks if t["status"] == "completed")
        pend_c = sum(1 for t in day_tasks if t["status"] == "pending")
        rate = round((done_c / len(day_tasks)) * 100) if day_tasks else 0
        daily_series.append({
            "date": d_str,
            "label": d.strftime("%a"),
            "completed": done_c,
            "pending": pend_c,
            "rate": rate,
        })

    # Category breakdown
    categories = {}
    for t in all_tasks:
        cat = t["category"] or "focus"
        if cat not in categories:
            categories[cat] = {"completed": 0, "pending": 0}
        if t["status"] == "completed":
            categories[cat]["completed"] += 1
        else:
            categories[cat]["pending"] += 1

    # Streak calculation (consecutive days ending today or yesterday with >=1 completed task)
    completed_dates = {t["task_date"] for t in all_tasks if t["status"] == "completed"}
    streak = 0
    cursor = today if today_str in completed_dates else today - timedelta(days=1)
    while cursor.isoformat() in completed_dates:
        streak += 1
        cursor -= timedelta(days=1)

    total_completed = sum(1 for t in all_tasks if t["status"] == "completed")
    total_pending = sum(1 for t in all_tasks if t["status"] == "pending")

    # Goal progress is based only on tasks whose title/description contains
    # meaningful terms from the saved goal. Goals without linked tasks remain
    # explicitly unmeasured instead of being presented as failed progress.
    goal_progress = []
    goal_text = (user_row["goals"] if user_row else "") or ""
    stop_words = {"the", "and", "for", "with", "from", "this", "that", "your", "week", "weeks", "per", "day", "daily"}

    def progress_tokens(text):
        tokens = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
        meaningful = {token for token in tokens if len(token) > 2 and token not in stop_words}
        normalized = set(meaningful)
        for token in meaningful:
            for suffix in ("ing", "ed", "es", "s"):
                if token.endswith(suffix) and len(token) - len(suffix) > 2:
                    normalized.add(token[: -len(suffix)])
                    break
        return normalized

    for goal in [item.strip() for item in re.split(r"[,;\n]+", goal_text) if item.strip()]:
        goal_tokens = progress_tokens(goal)
        linked_tasks = []
        for task in all_tasks:
            task_tokens = progress_tokens(
                f"{task.get('title', '')} {task.get('description', '')} {task.get('category', '')}"
            )
            if goal_tokens and goal_tokens.intersection(task_tokens):
                linked_tasks.append(task)
        linked_completed = sum(1 for task in linked_tasks if task["status"] == "completed")
        linked_total = len(linked_tasks)
        goal_progress.append({
            "goal": goal,
            "completed": linked_completed,
            "total": linked_total,
            "rate": round((linked_completed / linked_total) * 100) if linked_total else 0,
            "has_evidence": linked_total > 0,
            "linked_tasks": [task["title"] for task in linked_tasks[:4]],
        })

    # Dynamic achievements based on real DB metrics
    achievements = [
        {
            "id": "first_step",
            "title": "Momentum Starter",
            "desc": "Complete your first personalized task",
            "unlocked": total_completed >= 1,
            "icon": "rocket",
        },
        {
            "id": "streak_3",
            "title": "3-Day Consistency",
            "desc": "Complete tasks 3 days in a row",
            "unlocked": streak >= 3,
            "icon": "flame",
        },
        {
            "id": "weekly_70",
            "title": "Weekly Achiever",
            "desc": "Hit 70%+ weekly completion rate",
            "unlocked": tw_pct >= 70 and tw_total >= 3,
            "icon": "trophy",
        },
        {
            "id": "ten_tasks",
            "title": "Execution Pro",
            "desc": "Complete 10+ total tasks",
            "unlocked": total_completed >= 10,
            "icon": "award",
        },
    ]

    return {
        "today": {"completed": today_done, "pending": today_total - today_done, "total": today_total, "rate": today_pct},
        "this_week": {"completed": tw_done, "pending": tw_total - tw_done, "total": tw_total, "rate": tw_pct},
        "prev_week": {"completed": pw_done, "pending": pw_total - pw_done, "total": pw_total, "rate": pw_pct},
        "week_delta": delta_pct,
        "total_completed": total_completed,
        "total_pending": total_pending,
        "streak": streak,
        "daily_series": daily_series,
        "categories": categories,
        "achievements": achievements,
        "goal_progress": goal_progress,
    }
