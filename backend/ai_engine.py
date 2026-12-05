import json
import re
from datetime import date
import requests
from backend.config import Config

STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "to", "of", "and", "or",
    "in", "on", "for", "with", "that", "this", "it", "i", "my", "me", "you",
    "your", "we", "can", "could", "would", "should", "what", "how", "when",
    "why", "do", "does", "did", "have", "has", "had", "be", "been", "am",
    "at", "by", "from", "about", "as", "into", "like", "just", "please",
    "help", "need", "want", "today", "give", "make", "tell",
}

SENSITIVE_PATTERNS = [
    (r"\b\d{3}-\d{2}-\d{4}\b", "Social Security Number pattern"),
    (r"\b(?:\d[ -]*?){13,19}\b", "payment card or account number"),
    (r"\b(?:password|passcode|pin\s*code|secret\s*key|api[_\s-]*key|cvv|ssn)\s*(?:is|:|=)\s*\S+", "credentials or secret key"),
    (r"\b(?:bank account|routing number|credit card|debit card|passport number|driver'?s license)\b", "financial or government ID reference"),
    (r"\b(?:diagnosis|prescription|medical record|blood pressure|medication)\b", "private health information"),
]

CATEGORY_KEYWORDS = {
    "goal": {"goal", "target", "aim", "achieve", "ship", "launch", "exam", "pass", "plan", "milestone", "finish"},
    "preference": {"prefer", "like", "style", "tone", "bullet", "visual", "format", "pomodoro", "short", "detailed"},
    "habit": {"habit", "routine", "morning", "evening", "night", "daily", "always", "usually", "sleep", "workout", "gym", "read"},
    "progress": {"progress", "completed", "finished", "streak", "score", "recall", "achieved", "done", "week"},
    "context": {"work", "study", "interest", "hobby", "project", "class", "schedule", "time"},
}


def _tokenize(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if w not in STOP_WORDS and len(w) > 1}


def contains_sensitive_info(text):
    """Detect sensitive personal information that must not be saved without explicit permission."""
    if not text:
        return False, ""
    lowered = text.lower()
    for pattern, reason in SENSITIVE_PATTERNS:
        if re.search(pattern, lowered):
            return True, reason
    return False, ""


def retrieve_relevant_memories(query, memories, top_k=4):
    """Rank saved SQLite memories by relevance to query + category match + importance."""
    if not memories:
        return []

    query_tokens = _tokenize(query)
    scored = []

    for mem in memories:
        mem_tokens = _tokenize(mem["content"])
        overlap = len(query_tokens & mem_tokens)

        cat_boost = 0.0
        cat_words = CATEGORY_KEYWORDS.get(mem["category"], set())
        if query_tokens & cat_words:
            cat_boost = 1.5

        importance_weight = (mem.get("importance", 3) or 3) * 0.45
        score = (overlap * 2.5) + cat_boost + importance_weight
        scored.append((score, mem))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [m for _, m in scored[:top_k]]


def extract_memory_candidate(message, existing_memories):
    """
    Inspect a user chat message for new memorable facts (goals, preferences, habits, progress).
    Returns dict with {category, content, importance, is_sensitive, sensitive_reason} or None.
    """
    text = (message or "").strip()
    if len(text) < 12 or len(text) > 350 or text.endswith("?"):
        return None

    triggers = [
        (r"\b(?:remember(?:\s+that)?|note(?:\s+that)?|don't forget(?:\s+that)?)\b[:\s]*(.+)", "context", 4),
        (r"\b(?:my goal is|i want to|i aim to|i'm trying to|i plan to)\b\s*(.+)", "goal", 4),
        (r"\b(?:i prefer|i like|i love|please always|i learn best)\b\s*(.+)", "preference", 4),
        (r"\b(?:i usually|every morning|every evening|my routine is|i always|i work best)\b\s*(.+)", "habit", 4),
        (r"\b(?:i finished|i completed|i achieved|i scored)\b\s*(.+)", "progress", 3),
    ]

    matched_cat = None
    matched_imp = 3
    for pattern, cat, imp in triggers:
        if re.search(pattern, text, flags=re.IGNORECASE):
            matched_cat = cat
            matched_imp = imp
            break

    if not matched_cat:
        return None

    # Deduplicate against existing memories
    new_tokens = _tokenize(text)
    for mem in existing_memories:
        existing_tokens = _tokenize(mem["content"])
        if new_tokens and existing_tokens:
            similarity = len(new_tokens & existing_tokens) / max(len(new_tokens | existing_tokens), 1)
            if similarity >= 0.65:
                return None

    is_sens, reason = contains_sensitive_info(text)
    clean_content = text[0].upper() + text[1:]
    if not clean_content.endswith((".", "!", "?")):
        clean_content += "."

    return {
        "category": matched_cat,
        "content": clean_content,
        "importance": matched_imp,
        "is_sensitive": is_sens,
        "sensitive_reason": reason,
    }


def _build_system_prompt(user, relevant_memories, today_tasks, stats):
    mem_lines = "\n".join(f"- [{m['category'].upper()}] {m['content']}" for m in relevant_memories) or "- No saved memories yet."
    pending = [t["title"] for t in today_tasks if t["status"] == "pending"]
    completed = [t["title"] for t in today_tasks if t["status"] == "completed"]

    return (
        f"You are StudyMate-AI, a friendly, concise, and deeply personalized personal assistant agent for {user['name']}.\n"
        f"User Profile:\n"
        f"- Age Range: {user.get('age_range', 'Unspecified')}\n"
        f"- Interests: {user.get('interests') or 'General productivity'}\n"
        f"- Goals: {user.get('goals') or 'Stay organized'}\n"
        f"- Preferences: {user.get('preferences') or 'Friendly and clear'}\n"
        f"- Daily Routine: {user.get('daily_routine') or 'Flexible'}\n"
        f"- Available Focus Time Today: {user.get('available_hours', 4)} hours\n\n"
        f"Retrieved Long-Term Memories:\n{mem_lines}\n\n"
        f"Today's Planner Status:\n"
        f"- Completed today ({len(completed)}): {', '.join(completed) or 'None yet'}\n"
        f"- Pending today ({len(pending)}): {', '.join(pending) or 'All caught up!'}\n"
        f"- Weekly completion rate: {stats['this_week']['rate']}% (Last week: {stats['prev_week']['rate']}%), Streak: {stats['streak']} days.\n\n"
        "Instructions:\n"
        "1. Tailor advice specifically to this user's profile, preferences, and saved memories.\n"
        "2. Keep responses warm, simple, actionable, and grounded in their actual tasks/progress.\n"
        "3. Never claim to save sensitive personal data without explicit permission."
    )


def _call_openai(system_prompt, history, user_message):
    url = f"{Config.OPENAI_BASE_URL.rstrip('/')}/chat/completions"
    messages = [{"role": "system", "content": system_prompt}]
    for msg in history[-8:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {Config.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": Config.OPENAI_MODEL,
            "messages": messages,
            "temperature": 0.65,
            "max_tokens": 450,
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def _call_gemini(system_prompt, history, user_message):
    url = (
        f"{Config.GEMINI_BASE_URL.rstrip('/')}/models/"
        f"{Config.GEMINI_MODEL}:generateContent"
    )
    transcript = "\n".join(f"{m['role'].capitalize()}: {m['content']}" for m in history[-6:])
    prompt = f"{system_prompt}\n\nRecent Conversation:\n{transcript}\n\nUser: {user_message}\nAssistant:"
    try:
        resp = requests.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": Config.GEMINI_API_KEY,
            },
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except requests.RequestException as error:
        raise RuntimeError(f"Gemini request failed: {type(error).__name__}") from error
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise RuntimeError("Gemini returned an invalid response format") from error


def _generate_demo_response(user, user_message, relevant_memories, history, today_tasks, stats):
    """
    Deterministic, profile- and memory-aware Demo Mode response engine.
    Produces genuinely tailored answers per user without needing an external API key.
    """
    msg = user_message.lower()
    name = (user.get("name") or "there").split()[0]
    prefs = (user.get("preferences") or "").lower()
    goals = user.get("goals") or "your core goals"
    interests = user.get("interests") or "your interests"
    routine = user.get("daily_routine") or "your usual schedule"

    pending = [t for t in today_tasks if t["status"] == "pending"]
    completed = [t for t in today_tasks if t["status"] == "completed"]
    wants_bullets = any(w in prefs for w in ("bullet", "concise", "short", "pomodoro"))
    wants_warm = any(w in prefs for w in ("warm", "encouraging", "gentle", "visual"))

    mem_highlight = relevant_memories[0]["content"] if relevant_memories else f"Goal: {goals}"

    # Conversational continuity check
    prev_topic = ""
    if len(history) >= 2:
        last_user = next((h["content"] for h in reversed(history) if h["role"] == "user"), "")
        if last_user and last_user.lower() != msg:
            prev_topic = last_user[:55]

    if any(k in msg for k in ("plan", "schedule", "today", "next", "what should i do", "focus")):
        if pending:
            top_task = pending[0]
            second_task = pending[1]["title"] if len(pending) > 1 else "a short wind-down review"
            if wants_bullets:
                reply = (
                    f"Here is your focused action plan, {name} (aligned with *{mem_highlight}*):\n\n"
                    f"• **Priority #1 ({top_task['time_slot']}):** {top_task['title']} ({top_task['duration_mins']}m)\n"
                    f"• **Up Next:** {second_task}\n"
                    f"• **Momentum:** You've completed {len(completed)}/{len(today_tasks)} tasks today and sit at {stats['this_week']['rate']}% this week.\n\n"
                    f"Want me to adjust today's workload or start a focus sprint?"
                )
            else:
                tone_intro = f"You're doing wonderfully, {name}! " if wants_warm else f"Great question, {name}. "
                reply = (
                    f"{tone_intro}Keeping your routine (*{routine}*) and memory (*{mem_highlight}*) in mind, "
                    f"your best next step is **{top_task['title']}** at **{top_task['time_slot']}** ({top_task['duration_mins']} mins). "
                    f"After that, ease into **{second_task}**. You've already finished {len(completed)} task(s) today!"
                )
        else:
            reply = (
                f"Amazing job, {name} — you've completed every task scheduled for today! "
                f"With your {stats['streak']}-day streak, I recommend enjoying your interests ({interests}) guilt-free or opening the Daily Planner to generate tomorrow's adaptive schedule."
            )

    elif any(k in msg for k in ("progress", "stats", "week", "how am i doing", "streak", "achieve")):
        delta = stats["week_delta"]
        trend = f"up {delta}% from last week" if delta > 0 else (f"down {abs(delta)}% from last week" if delta < 0 else "steady compared to last week")
        reply = (
            f"Here's your progress snapshot, {name}:\n\n"
            f"• **This Week:** {stats['this_week']['rate']}% completion ({stats['this_week']['completed']}/{stats['this_week']['total']} tasks) — {trend}.\n"
            f"• **Current Streak:** {stats['streak']} consecutive day(s).\n"
            f"• **Goal Alignment:** Connected to *{mem_highlight}*.\n\n"
            + ("Keep riding this momentum!" if delta >= 0 else "Let's trim tomorrow's task durations slightly so you win back an easy streak.")
        )

    elif any(k in msg for k in ("memory", "remember", "know about me", "profile", "goal")):
        mem_list = "\n".join(f"• [{m['category'].title()}] {m['content']}" for m in relevant_memories[:3])
        if not mem_list:
            mem_list = f"• [Profile] Goals: {goals}"
        reply = (
            f"Here is what I remember most about you, {name}:\n\n"
            f"{mem_list}\n\n"
            f"I also keep your interests ({interests}) and routine ({routine}) in mind whenever we plan. You can edit or delete any memory anytime on the **My Memory** page."
        )

    elif any(k in msg for k in ("tired", "overwhelmed", "stressed", "burnout", "busy", "low energy")):
        first_pending = pending[0]["title"] if pending else "a single 15-minute priority"
        reply = (
            f"I hear you, {name}. Let's adapt to your energy rather than forcing a heavy schedule.\n\n"
            f"• Keep just **one** high-value win today: *{first_pending}* (cut it to 20 minutes if needed).\n"
            f"• Lean on your recharge interests: {interests.split(',')[0].strip()}.\n"
            f"• Remember your preference (*{user.get('preferences') or 'balanced pacing'}*) — rest protects tomorrow's streak."
        )

    else:
        continuation = f" Building on our chat about *\"{prev_topic}\"*, " if prev_topic else " "
        if wants_bullets:
            reply = (
                f"Got it, {name}.{continuation}Based on your goal (*{goals.split(',')[0].strip()}*) and saved memory (*{mem_highlight}*):\n\n"
                f"• **Recommendation:** Connect this directly to your {user.get('available_hours', 4)}h focus budget.\n"
                f"• **Next Action:** "
                + (f"Knock out *{pending[0]['title']}* first." if pending else "Add a quick task in your Daily Planner.")
                + "\n• **Tip:** Tell me *\"Remember that ...\"* anytime to update your long-term memory."
            )
        else:
            reply = (
                f"Thanks for sharing, {name}!{continuation}Keeping your goals (*{goals.split(',')[0].strip()}*) "
                f"and your saved context (*{mem_highlight}*) in mind, I'd approach this step-by-step during your best routine window ({routine.split(',')[0]}). "
                + (f"Since **{pending[0]['title']}** is still open today, pairing it with your interest in {interests.split(',')[0].strip()} could make it much easier to start." if pending else "Would you like me to add a tailored task to your Daily Planner?")
            )

    return reply


def generate_chat_response(user, user_message, all_memories, history, today_tasks, stats):
    """
    Generate a personalized AI assistant response using retrieved SQLite memories,
    user profile, conversation history, and current tasks.
    """
    relevant_memories = retrieve_relevant_memories(user_message, all_memories, top_k=4)
    ai_info = Config.get_ai_mode()
    mode = ai_info["mode"]
    system_prompt = _build_system_prompt(user, relevant_memories, today_tasks, stats)

    reply_text = None
    if Config.OPENAI_API_KEY:
        try:
            reply_text = _call_openai(system_prompt, history, user_message)
            mode = "live"
        except Exception:
            reply_text = None
    elif Config.GEMINI_API_KEY:
        try:
            reply_text = _call_gemini(system_prompt, history, user_message)
            mode = "live"
        except Exception:
            reply_text = None

    if not reply_text:
        mode = "demo"
        reply_text = _generate_demo_response(
            user, user_message, relevant_memories, history, today_tasks, stats
        )

    used_memories = [
        {"id": m["id"], "category": m["category"], "content": m["content"]}
        for m in relevant_memories
    ]
    return {"reply": reply_text, "used_memories": used_memories, "mode": mode}


def generate_daily_plan(user, memories, stats, target_date=None):
    """
    Generate personalized daily tasks based on user goals, routine, available hours,
    saved memories, and adaptive progress performance.
    """
    tdate = target_date or date.today().isoformat()
    available_hours = float(user.get("available_hours") or 4.0)
    total_mins = int(available_hours * 60)
    weekly_rate = stats["this_week"]["rate"]

    # Adaptive difficulty scaling based on recent completion performance
    if stats["this_week"]["total"] >= 3 and weekly_rate < 60:
        adaptation_mode = "Gentle Recovery Mode"
        block_duration = 30
        max_tasks = 3
        adaptation_note = (
            f"Your weekly completion is {weekly_rate}%, so I scheduled shorter {block_duration}-min "
            "focused wins to rebuild momentum without overload."
        )
    elif stats["this_week"]["total"] >= 3 and weekly_rate >= 80:
        adaptation_mode = "Peak Momentum Mode"
        block_duration = 50
        max_tasks = 5
        adaptation_note = (
            f"You're hitting {weekly_rate}% completion! I scheduled deep {block_duration}-min focus blocks "
            "plus an extra stretch goal."
        )
    else:
        adaptation_mode = "Balanced Growth Mode"
        block_duration = 40
        max_tasks = 4
        adaptation_note = "Balanced schedule matched to your available hours and core priorities."

    goals = [g.strip() for g in re.split(r"[,;\n]+", user.get("goals") or "") if g.strip()]
    interests = [i.strip() for i in re.split(r"[,;\n]+", user.get("interests") or "") if i.strip()]
    routine = (user.get("daily_routine") or "").lower()

    # Determine preferred peak time from routine/memories
    is_evening_learner = "evening" in routine or "3-6 pm" in routine or "lectures" in routine
    slots = (
        ["03:00 PM", "04:15 PM", "05:30 PM", "08:00 PM", "09:30 PM"]
        if is_evening_learner
        else ["07:30 AM", "09:00 AM", "11:00 AM", "05:30 PM", "09:00 PM"]
    )

    plan_items = []
    used_mins = 0

    # 1. Primary goal task
    main_goal = goals[0] if goals else "Advance your top personal priority"
    plan_items.append({
        "title": f"Deep Focus: {main_goal[:55]}",
        "description": "Tailored to your primary goal and peak productivity routine.",
        "time_slot": slots[0],
        "duration_mins": min(block_duration, total_mins),
        "priority": "high",
        "category": "focus",
        "task_date": tdate,
    })
    used_mins += min(block_duration, total_mins)

    # 2. Secondary goal or memory-backed learning/habit task
    second_goal = goals[1] if len(goals) > 1 else (memories[0]["content"][:50] if memories else "Skill-building session")
    cat2 = "health" if any(k in second_goal.lower() for k in ("gym", "train", "exercise", "sleep", "run", "health")) else "learning"
    if len(plan_items) < max_tasks and used_mins + 30 <= total_mins + 30:
        plan_items.append({
            "title": f"Action Block: {second_goal[:55]}",
            "description": "Scheduled from your saved goals and long-term memory.",
            "time_slot": slots[1],
            "duration_mins": block_duration,
            "priority": "high",
            "category": cat2,
            "task_date": tdate,
        })
        used_mins += block_duration

    # 3. Interest / recharge block
    top_interest = interests[0] if interests else "Mindful recharge"
    if len(plan_items) < max_tasks:
        plan_items.append({
            "title": f"Recharge & Explore: {top_interest[:45]}",
            "description": "Keeps consistency sustainable by blending personal interests into your day.",
            "time_slot": slots[2],
            "duration_mins": 30,
            "priority": "medium",
            "category": "personal",
            "task_date": tdate,
        })
        used_mins += 30

    # 4. Daily reflection & memory review
    if len(plan_items) < max_tasks:
        plan_items.append({
            "title": "Evening Progress Check-In",
            "description": "Log completed wins and update StudyMate-AI on what worked today.",
            "time_slot": slots[3],
            "duration_mins": 15,
            "priority": "low",
            "category": "routine",
            "task_date": tdate,
        })

    # 5. Stretch goal in Peak Momentum Mode
    if max_tasks >= 5:
        stretch = goals[2] if len(goals) > 2 else "Bonus stretch milestone"
        plan_items.append({
            "title": f"Stretch Goal: {stretch[:50]}",
            "description": "Unlocked automatically because your completion rate is above 80%.",
            "time_slot": slots[4],
            "duration_mins": 30,
            "priority": "medium",
            "category": "focus",
            "task_date": tdate,
        })

    return {
        "tasks": plan_items,
        "adaptation_mode": adaptation_mode,
        "adaptation_note": adaptation_note,
    }


def generate_proactive_insights(user, memories, today_tasks, stats, all_tasks=None):
    """Build proactive daily suggestions, reminders, adaptive tips, and real-achievement motivation."""
    name = (user.get("name") or "Friend").split()[0]
    pending = [t for t in today_tasks if t["status"] == "pending"]
    completed = [t for t in today_tasks if t["status"] == "completed"]
    history_tasks = all_tasks if all_tasks is not None else today_tasks
    today_iso = date.today().isoformat()
    overdue = [
        task for task in history_tasks
        if task["status"] == "pending" and task.get("task_date", "") < today_iso
    ]
    top_goal = next((m["content"] for m in memories if m["category"] == "goal"), user.get("goals") or "your main goal")
    top_habit = next((m["content"] for m in memories if m["category"] == "habit"), user.get("daily_routine") or "your daily routine")

    suggestions = []

    # 1. Reminder for incomplete or overdue tasks, based on stored task dates.
    if overdue:
        suggestions.append({
            "type": "reminder",
            "title": "Overdue Tasks to Re-plan",
            "message": f"You have {len(overdue)} unfinished task(s) from earlier dates. Move only the most important one into a new realistic plan instead of carrying everything forward.",
        })
    elif pending:
        high_prio = [t for t in pending if t["priority"] == "high"]
        focus_task = high_prio[0] if high_prio else pending[0]
        suggestions.append({
            "type": "reminder",
            "title": "Pending Priority Reminder",
            "message": f"You still have {len(pending)} open task(s) today. Start with \"{focus_task['title']}\" at {focus_task['time_slot']}.",
        })
    else:
        suggestions.append({
            "type": "reminder",
            "title": "All Caught Up Today",
            "message": "Every task on today's planner is complete. Generate tomorrow's schedule or take a well-earned break!",
        })

    # 2. Memory-based personalized suggestion
    suggestions.append({
        "type": "personalized",
        "title": "Aligned With Your Memory",
        "message": f"Remembering your habit ({top_habit[:75]}), protect your best focus block for: {top_goal[:75]}.",
    })

    # 3. Progress-based adaptive improvement
    delta = stats["week_delta"]
    if stats["this_week"]["total"] > 0 and delta < 0:
        suggestions.append({
            "type": "improvement",
            "title": "Adaptive Pacing Suggestion",
            "message": f"Completion dipped {abs(delta)}% vs last week ({stats['this_week']['rate']}% vs {stats['prev_week']['rate']}%). Try Regenerating a lighter 30-min block plan.",
        })
    else:
        suggestions.append({
            "type": "improvement",
            "title": "Weekly Momentum Insight",
            "message": f"You're at {stats['this_week']['rate']}% completion this week ({'+' if delta >= 0 else ''}{delta}% vs last week). Keep tasks grouped by energy level.",
        })

    # 4. Motivation grounded in actual achievements
    unlocked = [a["title"] for a in stats["achievements"] if a["unlocked"]]
    if stats["total_completed"] > 0:
        badge_text = f" Unlocked badge: {unlocked[-1]}." if unlocked else ""
        motivation = (
            f"Way to go, {name}! You've completed {stats['total_completed']} total task(s) "
            f"and built a {stats['streak']}-day streak.{badge_text}"
        )
    else:
        motivation = f"Fresh start, {name}! Complete just one 20-minute task today to ignite your first streak."

    return {
        "suggestions": suggestions,
        "motivation": motivation,
        "completed_today": len(completed),
        "pending_today": len(pending),
    }
