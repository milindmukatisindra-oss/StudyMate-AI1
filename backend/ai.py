"""Public AI backend entry point for StudyMate-AI.

The application keeps its implementation in ``ai_engine.py``. This module
provides the simpler ``ai.py`` name without duplicating the memory, chat, or
planner logic.
"""

from backend.ai_engine import (
    contains_sensitive_info,
    extract_memory_candidate,
    generate_chat_response,
    generate_daily_plan,
    generate_proactive_insights,
    retrieve_relevant_memories,
)

__all__ = [
    "contains_sensitive_info",
    "extract_memory_candidate",
    "generate_chat_response",
    "generate_daily_plan",
    "generate_proactive_insights",
    "retrieve_relevant_memories",
]
