from datetime import date
import sqlite3
from pathlib import Path

from app import app
import database as db
from config import Config


PRIMARY_EMAIL = "integration.primary@example.com"
OTHER_EMAIL = "integration.other@example.com"
PROJECT_ROOT = Path(__file__).resolve().parent


def cleanup():
    with sqlite3.connect("persona_ai.db") as connection:
        connection.execute(
            "DELETE FROM users WHERE email IN (?, ?)",
            (PRIMARY_EMAIL, OTHER_EMAIL),
        )


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"PASS {name}")


def run():
    cleanup()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    primary = app.test_client()
    other = app.test_client()
    try:
        check("register", primary.post("/register", data={
            "name": "Integration User", "email": PRIMARY_EMAIL, "password": "secret123"
        }).status_code == 302)
        check("onboarding", primary.post("/onboarding", data={
            "name": "Integration User", "age_range": "18-24",
            "interests": "Robotics, reading", "goals": "Build robotics portfolio, exercise weekly",
            "preferences": "Concise morning plans", "daily_routine": "Morning focus block, evening review",
            "available_hours": "3", "allow_auto_memory": "on",
        }).status_code == 302)
        user = db.authenticate_user(PRIMARY_EMAIL, "secret123")
        check("profile persisted", user["goals"].startswith("Build robotics"))
        check("profile update", primary.post("/api/profile", json={
            "name": "Integration QA", "available_hours": 4
        }).status_code == 200)
        check("profile database update", db.get_user_by_id(user["id"])["name"] == "Integration QA")

        created = primary.post("/api/memories", json={
            "category": "preference", "content": "I prefer concise robotics study plans", "importance": 5
        })
        check("memory create", created.status_code == 201)
        memory_id = created.get_json()["memory"]["id"]
        check("memory list persistence", any(
            memory["id"] == memory_id for memory in db.list_memories(user["id"], search="robotics")
        ))
        check("memory edit", primary.put(f"/api/memories/{memory_id}", json={
            "category": "goal", "content": "Finish robotics portfolio milestone", "importance": 5
        }).status_code == 200)
        check("memory edit database", any(
            memory["content"] == "Finish robotics portfolio milestone"
            for memory in db.list_memories(user["id"])
        ))

        chat = primary.post("/api/chat", json={
            "message": "How should I plan my robotics portfolio work?"
        })
        check("chat response", chat.status_code == 200)
        chat_data = chat.get_json()
        check("chat uses memories", bool(chat_data["assistant_message"]["used_memories"]))
        reported_mode = chat_data["assistant_message"]["mode"]
        if Config.OPENAI_API_KEY or Config.GEMINI_API_KEY:
            # A configured provider is preferred, but network/API failures must
            # safely fall back to the personalized demo engine.
            check("demo/live mode", reported_mode in {"live", "demo"})
        else:
            check("demo/live mode", reported_mode == "demo")
        check("chat history", len(primary.get("/api/chat").get_json()["messages"]) >= 2)
        check("clear chat", primary.post("/api/chat/clear").status_code == 200)
        check("chat clear persisted", primary.get("/api/chat").get_json()["messages"] == [])
        private_chat = primary.post("/api/chat", json={
            "message": "My medical diagnosis is private and should not be stored"
        })
        check("sensitive chat notice", bool(private_chat.get_json()["privacy_notice"]))
        check("sensitive chat not persisted", db.list_chat_messages(user["id"]) == [])

        today = date.today().isoformat()
        generated = primary.post("/api/planner/generate", json={
            "date": today, "replace_pending": True
        })
        check("plan generation", generated.status_code == 200 and bool(generated.get_json()["tasks"]))
        task_response = primary.post("/api/tasks", json={
            "title": "Integration task", "description": "Test planner", "task_date": today,
            "time_slot": "09:00 AM", "duration_mins": 30, "priority": "high", "category": "focus",
        })
        check("task create", task_response.status_code == 201)
        task_id = task_response.get_json()["task"]["id"]
        check("task edit", primary.put(f"/api/tasks/{task_id}", json={
            "title": "Edited integration task", "time_slot": "05:30 PM"
        }).status_code == 200)
        completed = primary.put(f"/api/tasks/{task_id}", json={"status": "completed"})
        check("task complete", completed.status_code == 200 and completed.get_json()["task"]["status"] == "completed")
        check("progress count update", db.get_progress_stats(user["id"])["today"]["completed"] >= 1)
        check("task delete", primary.delete(f"/api/tasks/{task_id}").status_code == 200)

        progress_response = primary.get("/api/progress")
        progress_data = progress_response.get_json()
        check("progress API", progress_response.status_code == 200)
        check("chart series", len(progress_data["stats"]["daily_series"]) == 7)
        check("goal progress", isinstance(progress_data["stats"]["goal_progress"], list))
        check("adaptive suggestions", bool(progress_data["insights"]["suggestions"]))
        progress_html = primary.get("/progress").get_data(as_text=True)
        check("progress page charts", all(marker in progress_html for marker in (
            "Goal Progress", "Today’s Task Outcomes", "weeklyProgressChart",
            "weekComparisonChart", "categoryBreakdownChart",
        )))

        for path in ("/dashboard", "/chat", "/memory", "/planner", "/progress", "/settings", "/onboarding"):
            check(f"page {path}", primary.get(path).status_code == 200)
        check("unauthenticated memories", other.get("/api/memories").status_code == 401)
        check("unauthenticated tasks", other.get("/api/tasks").status_code == 401)
        check("invalid memory input", primary.post("/api/memories", json={"content": ""}).status_code == 400)
        check("invalid task input", primary.post("/api/tasks", json={
            "title": "bad", "duration_mins": "invalid"
        }).status_code == 400)

        check("other user registration", other.post("/register", data={
            "name": "Other User", "email": OTHER_EMAIL, "password": "secret123"
        }).status_code == 302)
        check("other user onboarding", other.post("/onboarding", data={
            "name": "Other User", "goals": "Study safely", "interests": "Reading",
            "age_range": "18-24", "available_hours": "2",
        }).status_code == 302)
        check("cross-user memory isolation", other.delete(f"/api/memories/{memory_id}").status_code == 404)
        check("export excludes password", "password_hash" not in primary.get("/api/export").get_data(as_text=True))

        css = (PROJECT_ROOT / "frontend" / "static" / "css" / "style.css").read_text(encoding="utf-8")
        chart_js = (PROJECT_ROOT / "frontend" / "static" / "js" / "charts.js").read_text(encoding="utf-8")
        check("responsive breakpoints", all(
            f"@media (max-width: {width}px)" in css for width in (1120, 820, 520)
        ))
        check("chart responsive config", "responsive: true" in chart_js)
        print("INTEGRATION SUITE PASS")
    finally:
        cleanup()


if __name__ == "__main__":
    run()
