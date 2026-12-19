from __future__ import annotations
import os

APP_NAME = "LIFE GAME V4"
DATA_SHEET = "LG4_LIFE_DATA"
CONFIG_SHEET = "LG4_CONFIG"
DATA_HEADERS = [
    "record_id", "record_type", "parent_id", "record_date", "title", "category",
    "status", "numeric_value", "unit", "target_value", "start_time", "end_time",
    "duration_minutes", "tags_json", "notes_text", "details_json", "created_at", "updated_at"
]
CONFIG_HEADERS = ["config_key", "config_value_json", "updated_at"]
RECORD_TYPES = [
    "daily_activity", "daily_review", "habit_definition", "habit_attendance",
    "routine_definition", "routine_attendance", "task", "task_completion",
    "walking_record", "study_record", "focus_record", "goal", "goal_progress",
    "personal_note", "journal_entry", "ai_approved_action", "ai_suggestion"
]
DEFAULT_SETTINGS = {
    "assistant_name": "Life Coach",
    "assistant_avatar_ref": "assets/assistant_avatar/default_assistant.jpg",
    "assistant_tone": "friendly",
    "assistant_language": "Thanglish",
    "assistant_detail": "balanced",
    "assistant_include_notes": False,
    "assistant_modules": ["daily_activity", "daily_review", "habit_attendance", "routine_attendance",
                          "task", "task_completion", "walking_record", "study_record", "focus_record",
                          "goal", "goal_progress"],
    "enabled_modules": {
        "AI Personal Coach": True, "Life Dashboard": True, "Daily Life Monitor": True,
        "Morning Routine": True, "Habit Tracker": True, "Task Manager": True,
        "Walking & Step Monitor": True, "Study & Productivity": True, "Goals & Improvement": True,
        "Weekly Planner": True, "Focus Manager": True, "Daily Journal & Notes": True,
        "AI Life Analysis": True, "Smart Search Recommendations": True,
        "Reports & Analytics": True, "Customization & Settings": True,
    },
    "module_order": ["AI Personal Coach", "Life Dashboard", "Daily Life Monitor", "Morning Routine",
                     "Habit Tracker", "Task Manager", "Walking & Step Monitor", "Study & Productivity",
                     "Goals & Improvement", "Weekly Planner", "Focus Manager", "Daily Journal & Notes",
                     "AI Life Analysis", "Smart Search Recommendations", "Reports & Analytics",
                     "Customization & Settings"],
    "module_names": {},
    "categories": ["Personal", "Study", "Health & Fitness", "Work", "Home", "Other"],
    "custom_fields": {},
    "dashboard": {"visible_widgets": ["today", "habits", "tasks", "study", "walking", "goals"],
                  "graph_type": "line", "accent": "#7654D6", "theme": "light"},
    "ai": {"provider": "openai_compatible", "model": "gpt-4o-mini", "base_url": "https://api.openai.com/v1",
           "daily_recommendations": False, "weekly_report": True, "monthly_report": True},
    "avatar": {"shape": "circle", "size": 112, "border": True, "background": "#F1ECFF"},
    "units": ["minutes", "hours", "steps", "km", "pages", "items"],
    "statuses": ["active", "completed", "pending", "paused", "archived"],
    "home_page": "Life Dashboard",
}
def get_secret(section: str, key: str, default=None):
    try:
        import streamlit as st
        return st.secrets.get(section, {}).get(key, default)
    except Exception:
        return os.getenv(f"{section}_{key}".upper(), default)
