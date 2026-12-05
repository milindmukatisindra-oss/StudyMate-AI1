import re
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, Response, flash, jsonify, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFError, CSRFProtect
from markupsafe import Markup, escape
from backend.config import Config, PROJECT_DIR
from backend import database as db
from backend import ai_engine

app = Flask(
    __name__,
    template_folder=str(PROJECT_DIR / "frontend" / "templates"),
    static_folder=str(PROJECT_DIR / "frontend" / "static"),
)
app.config.from_object(Config)
csrf = CSRFProtect(app)
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=Config.RATELIMIT_DEFAULT,
    storage_uri=Config.RATELIMIT_STORAGE_URI,
)

with app.app_context():
    db.init_db()


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "CSRF validation failed. Refresh the page and try again."}), 400
    return "CSRF validation failed. Refresh the page and try again.", 400


@app.template_filter("format_chat")
def format_chat_filter(text):
    """Safely format basic markdown (**bold**, *italic*, newlines) for chat bubbles."""
    escaped = str(escape(text or ""))
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*(.+?)\*", r"<em>\1</em>", escaped)
    escaped = escaped.replace("\n", "<br>")
    return Markup(escaped)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login"))
        user = db.get_user_by_id(user_id)
        if not user:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "User not found"}), 401
            return redirect(url_for("login"))
        return view(user, *args, **kwargs)

    return wrapped


@app.context_processor
def inject_globals():
    return {
        "ai_status": Config.get_ai_mode(),
        "today_iso": date.today().isoformat(),
        "tomorrow_iso": (date.today() + timedelta(days=1)).isoformat(),
    }


def _task_period(time_slot):
    """Return the planner section for a human-readable time slot."""
    value = str(time_slot or "").strip().upper()
    for pattern in ("%I:%M %p", "%I %p", "%H:%M"):
        try:
            hour = datetime.strptime(value, pattern).hour
            if hour < 12:
                return "morning"
            if hour < 17:
                return "afternoon"
            return "evening"
        except ValueError:
            continue
    return "morning"


# --- Authentication & Onboarding Routes ---

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    if session.get("user_id") and db.get_user_by_id(session["user_id"]):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = db.authenticate_user(email, password)
        if not user:
            flash("Invalid email or password. Try one of the demo accounts or register.", "error")
            return render_template("auth.html", mode="login")
        session["user_id"] = user["id"]
        if not user["onboarding_complete"]:
            return redirect(url_for("onboarding"))
        return redirect(url_for("dashboard"))

    return render_template("auth.html", mode="login")


@app.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute")
def register():
    if session.get("user_id") and db.get_user_by_id(session["user_id"]):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if len(name) < 2 or "@" not in email or len(password) < 6:
            flash("Please provide a valid name, email, and password (6+ chars).", "error")
            return render_template("auth.html", mode="register")

        user_id, err = db.create_user(email, password, name)
        if err:
            flash(err, "error")
            return render_template("auth.html", mode="register")

        session["user_id"] = user_id
        flash("Account created! Let's personalize your assistant.", "success")
        return redirect(url_for("onboarding"))

    return render_template("auth.html", mode="register")


@app.route("/demo-login/<persona>")
def demo_login(persona):
    email_map = {"alex": "alex@persona.ai", "maya": "maya@persona.ai"}
    email = email_map.get(persona.lower())
    if not email:
        return redirect(url_for("login"))
    user = db.authenticate_user(email, "demo1234")
    if user:
        session["user_id"] = user["id"]
        flash(f"Signed in as demo persona {user['name']}.", "success")
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


@app.route("/onboarding", methods=["GET", "POST"])
@login_required
def onboarding(user):
    if request.method == "POST":
        data = {
            "name": request.form.get("name") or user["name"],
            "age_range": request.form.get("age_range", "25-34"),
            "interests": request.form.get("interests", ""),
            "goals": request.form.get("goals", ""),
            "preferences": request.form.get("preferences", ""),
            "daily_routine": request.form.get("daily_routine", ""),
            "available_hours": request.form.get("available_hours", 4),
            "allow_auto_memory": request.form.get("allow_auto_memory") == "on",
        }
        db.update_user_profile(user["id"], data)
        updated_user = db.get_user_by_id(user["id"])

        # Seed starter memories from onboarding (respecting PII guard)
        existing = db.list_memories(user["id"])
        if not existing:
            candidates = [
                ("goal", f"Core goals: {data['goals']}", 5),
                ("preference", f"Assistant & style preferences: {data['preferences']}", 4),
                ("habit", f"Daily routine: {data['daily_routine']}", 4),
            ]
            for cat, content, imp in candidates:
                raw_val = content.split(":", 1)[1].strip()
                if raw_val:
                    is_sens, _ = ai_engine.contains_sensitive_info(raw_val)
                    if not is_sens:
                        db.create_memory(user["id"], cat, content, importance=imp, source="onboarding")

        # Seed initial today's plan if user has no tasks today
        today_str = date.today().isoformat()
        if not db.list_tasks(user["id"], today_str):
            stats = db.get_progress_stats(user["id"])
            mems = db.list_memories(user["id"])
            plan = ai_engine.generate_daily_plan(updated_user, mems, stats, today_str)
            for item in plan["tasks"]:
                db.create_task(
                    user["id"],
                    item["title"],
                    item["description"],
                    item["task_date"],
                    item["time_slot"],
                    item["duration_mins"],
                    item["priority"],
                    item["category"],
                    is_ai_generated=1,
                )

        flash("Profile saved! StudyMate-AI is now tailored to you.", "success")
        return redirect(url_for("dashboard"))

    return render_template("onboarding.html", user=user, active_page="onboarding")


# --- Core Application Pages ---

@app.route("/dashboard")
@login_required
def dashboard(user):
    if not user["onboarding_complete"]:
        return redirect(url_for("onboarding"))

    today_str = date.today().isoformat()
    today_tasks = db.list_tasks(user["id"], today_str)
    all_tasks = db.list_tasks(user["id"])
    memories = db.list_memories(user["id"])
    stats = db.get_progress_stats(user["id"])
    insights = ai_engine.generate_proactive_insights(user, memories, today_tasks, stats, all_tasks=all_tasks)
    activities = db.list_activities(user["id"], limit=6)
    chat_history = db.list_chat_messages(user["id"], limit=6)

    return render_template(
        "dashboard.html",
        user=user,
        active_page="dashboard",
        today_tasks=today_tasks,
        memories=memories[:5],
        memory_count=len(memories),
        stats=stats,
        insights=insights,
        activities=activities,
        chat_history=chat_history,
    )


@app.route("/")
def index():
    if session.get("user_id") and db.get_user_by_id(session["user_id"]):
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/chat")
@login_required
def chat_page(user):
    messages = db.list_chat_messages(user["id"], limit=50)
    memories = db.list_memories(user["id"])
    return render_template(
        "chat.html",
        user=user,
        active_page="chat",
        messages=messages,
        memories=memories[:6],
    )


@app.route("/memory")
@login_required
def memory_page(user):
    memories = db.list_memories(user["id"])
    counts = {"all": len(memories), "goal": 0, "preference": 0, "habit": 0, "progress": 0, "context": 0}
    for m in memories:
        if m["category"] in counts:
            counts[m["category"]] += 1
    return render_template(
        "memory.html",
        user=user,
        active_page="memory",
        memories=memories,
        counts=counts,
    )


@app.route("/planner")
@login_required
def planner_page(user):
    selected_date = request.args.get("date") or date.today().isoformat()
    tasks = db.list_tasks(user["id"], selected_date)
    stats = db.get_progress_stats(user["id"])
    memories = db.list_memories(user["id"])
    insights = ai_engine.generate_proactive_insights(user, memories, tasks, stats)
    task_groups = {"morning": [], "afternoon": [], "evening": []}
    for task in tasks:
        task_groups[_task_period(task.get("time_slot"))].append(task)
    completed_count = sum(1 for task in tasks if task["status"] == "completed")
    completion = {
        "completed": completed_count,
        "pending": len(tasks) - completed_count,
        "total": len(tasks),
        "rate": round((completed_count / len(tasks)) * 100) if tasks else 0,
    }
    return render_template(
        "planner.html",
        user=user,
        active_page="planner",
        selected_date=selected_date,
        tasks=tasks,
        task_groups=task_groups,
        completion=completion,
        stats=stats,
        insights=insights,
    )


@app.route("/progress")
@login_required
def progress_page(user):
    stats = db.get_progress_stats(user["id"])
    memories = db.list_memories(user["id"])
    today_tasks = db.list_tasks(user["id"], date.today().isoformat())
    all_tasks = db.list_tasks(user["id"])
    insights = ai_engine.generate_proactive_insights(user, memories, today_tasks, stats, all_tasks=all_tasks)
    return render_template(
        "progress.html",
        user=user,
        active_page="progress",
        stats=stats,
        insights=insights,
        today_tasks=today_tasks,
    )


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings_page(user):
    if request.method == "POST":
        data = {
            "name": request.form.get("name") or user["name"],
            "age_range": request.form.get("age_range", "25-34"),
            "interests": request.form.get("interests", ""),
            "goals": request.form.get("goals", ""),
            "preferences": request.form.get("preferences", ""),
            "daily_routine": request.form.get("daily_routine", ""),
            "available_hours": request.form.get("available_hours", 4),
            "allow_auto_memory": request.form.get("allow_auto_memory") == "on",
        }
        db.update_user_profile(user["id"], data)
        flash("Settings and personal profile updated.", "success")
        return redirect(url_for("settings_page"))

    return render_template("settings.html", user=user, active_page="settings")


# --- JSON API Endpoints ---

@app.route("/api/memories", methods=["GET", "POST"])
@login_required
def api_memories(user):
    if request.method == "GET":
        cat = request.args.get("category", "all")
        q = request.args.get("q", "")
        return jsonify({
            "memories": db.list_memories(user["id"], category=cat, search=q),
            "counts": db.get_memory_counts(user["id"]),
        })

    payload = request.get_json(silent=True) or {}
    content = str(payload.get("content") or "").strip()
    category = payload.get("category", "context")
    try:
        importance = max(1, min(5, int(payload.get("importance") or 3)))
    except (TypeError, ValueError):
        importance = 3
    confirm_sensitive = bool(payload.get("confirm_sensitive", False))

    if not content:
        return jsonify({"error": "Memory content is required."}), 400
    if category not in {"goal", "preference", "habit", "progress", "context"}:
        category = "context"

    is_sens, reason = ai_engine.contains_sensitive_info(content)
    if is_sens and not confirm_sensitive:
        return jsonify({
            "requires_permission": True,
            "reason": reason,
            "message": f"Sensitive personal info detected ({reason}). Confirm explicit permission to save.",
        }), 409

    mem = db.create_memory(
        user["id"],
        category,
        content,
        importance=importance,
        source=payload.get("source", "manual"),
        is_sensitive=1 if is_sens else 0,
    )
    return jsonify({"memory": mem, "counts": db.get_memory_counts(user["id"])}), 201


@app.route("/api/memories/<int:memory_id>", methods=["PUT", "DELETE"])
@login_required
def api_memory_item(user, memory_id):
    if request.method == "DELETE":
        ok = db.delete_memory(user["id"], memory_id)
        if not ok:
            return jsonify({"error": "Memory not found."}), 404
        return jsonify({"deleted": True, "counts": db.get_memory_counts(user["id"])})

    payload = request.get_json(silent=True) or {}
    content = str(payload.get("content") or "").strip()
    category = payload.get("category", "context")
    if category not in {"goal", "preference", "habit", "progress", "context"}:
        category = "context"
    try:
        importance = max(1, min(5, int(payload.get("importance") or 3)))
    except (TypeError, ValueError):
        importance = 3
    confirm_sensitive = bool(payload.get("confirm_sensitive", False))

    if not content:
        return jsonify({"error": "Memory content cannot be empty."}), 400

    is_sens, reason = ai_engine.contains_sensitive_info(content)
    if is_sens and not confirm_sensitive:
        return jsonify({
            "requires_permission": True,
            "reason": reason,
            "message": f"Sensitive personal info detected ({reason}). Confirm explicit permission to save.",
        }), 409

    updated = db.update_memory(
        user["id"], memory_id, category, content, importance, is_sensitive=1 if is_sens else 0
    )
    if not updated:
        return jsonify({"error": "Memory not found."}), 404
    return jsonify({"memory": updated, "counts": db.get_memory_counts(user["id"])})


@app.route("/api/tasks", methods=["GET", "POST"])
@login_required
def api_tasks(user):
    if request.method == "GET":
        tdate = request.args.get("date")
        return jsonify({"tasks": db.list_tasks(user["id"], tdate)})

    payload = request.get_json(silent=True) or {}
    title = str(payload.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Task title is required."}), 400

    try:
        duration_mins = max(5, min(480, int(payload.get("duration_mins") or 30)))
    except (TypeError, ValueError):
        return jsonify({"error": "Duration must be a number between 5 and 480 minutes."}), 400

    priority = payload.get("priority") or "medium"
    if priority not in {"high", "medium", "low"}:
        return jsonify({"error": "Priority must be high, medium, or low."}), 400

    task = db.create_task(
        user["id"],
        title=title,
        description=str(payload.get("description") or ""),
        task_date=payload.get("task_date") or date.today().isoformat(),
        time_slot=payload.get("time_slot") or "09:00 AM",
        duration_mins=duration_mins,
        priority=priority,
        category=payload.get("category") or "focus",
        is_ai_generated=0,
    )
    stats = db.get_progress_stats(user["id"])
    return jsonify({"task": task, "stats": stats}), 201


@app.route("/api/tasks/<int:task_id>", methods=["PUT", "DELETE"])
@login_required
def api_task_item(user, task_id):
    if request.method == "DELETE":
        ok = db.delete_task(user["id"], task_id)
        if not ok:
            return jsonify({"error": "Task not found."}), 404
        return jsonify({"deleted": True, "stats": db.get_progress_stats(user["id"])})

    payload = request.get_json(silent=True) or {}
    updated = db.update_task(user["id"], task_id, payload)
    if not updated:
        return jsonify({"error": "Task not found or invalid fields."}), 404
    return jsonify({"task": updated, "stats": db.get_progress_stats(user["id"])})


@app.route("/api/planner/generate", methods=["POST"])
@login_required
def api_generate_plan(user):
    payload = request.get_json(silent=True) or {}
    target_date = payload.get("date") or date.today().isoformat()
    replace_pending = bool(payload.get("replace_pending", False))

    if replace_pending:
        existing = db.list_tasks(user["id"], target_date)
        for t in existing:
            if t["status"] == "pending":
                db.delete_task(user["id"], t["id"])

    memories = db.list_memories(user["id"])
    stats = db.get_progress_stats(user["id"])
    plan = ai_engine.generate_daily_plan(user, memories, stats, target_date)

    created = []
    for item in plan["tasks"]:
        created.append(
            db.create_task(
                user["id"],
                item["title"],
                item["description"],
                item["task_date"],
                item["time_slot"],
                item["duration_mins"],
                item["priority"],
                item["category"],
                is_ai_generated=1,
            )
        )

    db.log_activity(user["id"], "plan_generated", f"Generated {len(created)} adaptive tasks for {target_date}")
    return jsonify({
        "tasks": created,
        "adaptation_mode": plan["adaptation_mode"],
        "adaptation_note": plan["adaptation_note"],
        "stats": db.get_progress_stats(user["id"]),
    })


@app.route("/api/chat", methods=["GET", "POST"])
@login_required
def api_chat(user):
    if request.method == "GET":
        return jsonify({"messages": db.list_chat_messages(user["id"], limit=50)})

    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Message cannot be empty."}), 400

    memories = db.list_memories(user["id"])
    history = db.list_chat_messages(user["id"], limit=12)
    today_tasks = db.list_tasks(user["id"], date.today().isoformat())
    stats = db.get_progress_stats(user["id"])
    message_is_sensitive, sensitive_reason = ai_engine.contains_sensitive_info(message)

    # Keep sensitive exchanges out of SQLite until the user explicitly saves a memory.
    if message_is_sensitive:
        user_msg_row = {
            "id": None,
            "user_id": user["id"],
            "role": "user",
            "content": message,
            "used_memories": [],
            "mode": "private",
        }
    else:
        user_msg_row = db.save_chat_message(user["id"], "user", message)

    # Check if message contains a memorable fact
    candidate = ai_engine.extract_memory_candidate(message, memories)
    memory_event = None
    if candidate:
        if candidate["is_sensitive"]:
            memory_event = {
                "status": "permission_required",
                "reason": candidate["sensitive_reason"],
                "candidate": candidate,
            }
        elif user.get("allow_auto_memory", 1):
            saved_mem = db.create_memory(
                user["id"],
                candidate["category"],
                candidate["content"],
                importance=candidate["importance"],
                source="chat",
                is_sensitive=0,
            )
            memories.insert(0, saved_mem)
            memory_event = {"status": "saved", "memory": saved_mem}
        else:
            memory_event = {"status": "suggested", "candidate": candidate}

    ai_result = ai_engine.generate_chat_response(
        user, message, memories, history, today_tasks, stats
    )
    assistant_row = db.save_chat_message(
        user["id"], "assistant", ai_result["reply"],
        used_memories=ai_result["used_memories"], mode=ai_result["mode"],
    ) if not message_is_sensitive else {
        "id": None,
        "user_id": user["id"],
        "role": "assistant",
        "content": ai_result["reply"],
        "used_memories": ai_result["used_memories"],
        "mode": ai_result["mode"],
    }

    return jsonify({
        "user_message": user_msg_row,
        "assistant_message": assistant_row,
        "memory_event": memory_event,
        "privacy_notice": (
            f"This sensitive message was kept out of chat history ({sensitive_reason})."
            if message_is_sensitive else None
        ),
    })


@app.route("/api/chat/clear", methods=["POST"])
@login_required
def api_chat_clear(user):
    db.clear_chat_history(user["id"])
    return jsonify({"cleared": True})


@app.route("/api/progress", methods=["GET"])
@login_required
def api_progress(user):
    stats = db.get_progress_stats(user["id"])
    memories = db.list_memories(user["id"])
    today_tasks = db.list_tasks(user["id"], date.today().isoformat())
    all_tasks = db.list_tasks(user["id"])
    insights = ai_engine.generate_proactive_insights(user, memories, today_tasks, stats, all_tasks=all_tasks)
    return jsonify({"stats": stats, "insights": insights})


@app.route("/api/profile", methods=["POST"])
@login_required
def api_profile(user):
    payload = request.get_json(silent=True) or {}
    profile_fields = (
        "name", "age_range", "interests", "goals", "preferences",
        "daily_routine", "available_hours", "allow_auto_memory",
    )
    profile = {
        field: payload.get(field) if payload.get(field) is not None else user.get(field)
        for field in profile_fields
    }
    db.update_user_profile(user["id"], profile)
    return jsonify({"user": db.get_user_by_id(user["id"])})


@app.route("/api/export", methods=["GET"])
@login_required
def api_export(user):
    import json as _json
    data = db.export_user_data(user["id"])
    return Response(
        _json.dumps(data, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment; filename=studymate-ai-export-user-{user['id']}.json"},
    )


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "False").lower() == "true"
    app.run(host="127.0.0.1", port=port, debug=debug)
