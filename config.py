"""Application configuration and Google Sheets schema definitions."""
from __future__ import annotations

APP_NAME = "LIFE GAME V3"
APP_VERSION = "3.1.0"

SHEETS: dict[str, list[str]] = {
    "USERS": ["User ID", "Username", "Display Name", "Email", "Created Date", "Account Status", "Avatar", "Timezone", "Last Login", "Password Hash", "Failed Login Attempts", "Locked Until", "Password Updated At"],
    "TASKS": ["Task ID", "User ID", "Task Name", "Description", "Category", "Priority", "XP Reward", "Estimated Duration", "Difficulty", "Repeat Type", "Scheduled Weekdays", "Start Date", "End Date", "Deadline", "Status", "Archived", "Created Date", "Updated Date", "Goal ID", "Parent Task ID", "Repeat Interval Days", "Goal Progress Value", "Tags", "Is Template"],
    "TASK_COMPLETIONS": ["Completion ID", "User ID", "Task ID", "Scheduled Date", "Completed Date", "Completion Status", "XP Awarded", "Duration", "Notes", "Verification Status"],
    "HABITS": ["Habit ID", "User ID", "Habit Name", "Category", "Frequency", "Target", "Start Date", "Active Status", "Unit", "XP Reward"],
    "HABIT_LOGS": ["Log ID", "User ID", "Habit ID", "Date", "Value", "Completion Status", "Notes", "XP Awarded"],
    "GOALS": ["Goal ID", "User ID", "Goal Name", "Description", "Category", "Start Date", "Deadline", "Target Value", "Current Value", "Manual Base Value", "Progress", "Status", "Priority", "Goal Type", "Unit"],
    "GOAL_MILESTONES": ["Milestone ID", "User ID", "Goal ID", "Milestone Name", "Target Value", "Current Value", "Deadline", "Status", "Completed Date"],
    "XP_HISTORY": ["Transaction ID", "User ID", "Date", "Source", "Task ID", "XP Earned", "XP Deducted", "Description"],
    "USER_STATS": ["User ID", "Current Level", "Total XP", "Current Streak", "Best Streak", "Total Tasks Completed", "Total Focus Minutes", "Total Habits Completed", "Weekly Completion Rate", "Legacy Points Balance", "Updated At"],
    "FOCUS_SESSIONS": ["Session ID", "User ID", "Date", "Start Time", "End Time", "Duration", "Focus Category", "Related Task ID", "Session Status", "Target Minutes", "Accumulated Seconds", "Last Resumed At", "Interrupted Count", "Notes"],
    "MOOD_LOGS": ["Mood Log ID", "User ID", "Date", "Mood", "Energy Level", "Notes"],
    "WATER_TRACKER": ["Water Record ID", "User ID", "Date", "Target", "Total Intake", "Progress"],
    "BUDGET_TRACKER": ["Transaction ID", "User ID", "Date", "Type", "Category", "Amount", "Description"],
    "SETTINGS": ["User ID", "Theme", "Accent Color", "Dashboard Layout", "Week Start Day", "XP Multiplier", "Reminder Preferences", "Task Defaults", "Enabled Modules", "Chart Preferences", "XP Easy", "XP Medium", "XP Hard", "XP Goal Milestone", "Productivity Weights", "Date Format", "Timezone", "Daily Focus Target", "Daily Task Target", "Weekly Challenge Task Target", "Monthly Challenge Focus Target", "Level Base XP", "Level Curve", "Level Cap"],
    "DAILY_REVIEWS": ["Review ID", "User ID", "Date", "Completed Tasks", "Planned Tasks", "Completion Rate", "XP Earned", "Mood", "Daily Reflection", "Tomorrow Plan", "Focus Minutes", "Habit Completion Rate", "Habits Completed"],
    "NOTIFICATIONS": ["Notification ID", "User ID", "Created Date", "Notification Type", "Message", "Read Status"],
    "AUDIT_LOG": ["Event ID", "User ID", "Timestamp", "Action", "Entity", "Entity ID", "Details"],
    "TASK_TEMPLATES": ["Template ID", "User ID", "Template Name", "Description", "Category", "Priority", "XP Reward", "Estimated Duration", "Repeat Type", "Created Date"],
    "ACHIEVEMENTS": ["Achievement ID", "User ID", "Achievement Code", "Achievement Name", "Unlocked Date", "XP Reward"],
    "LIFE_WHEEL": ["Record ID", "User ID", "Date", "Area", "Score", "Notes"],
    "GOAL_PROGRESS_HISTORY": ["Snapshot ID", "User ID", "Goal ID", "Date", "Current Value", "Target Value", "Progress", "Source"],
    "CHALLENGES": ["Challenge ID", "User ID", "Challenge Type", "Period Key", "Title", "Target", "Current Value", "Reward XP", "Status", "Reward Claimed", "Updated At"],
    # Single-owner profile and compact dashboard summaries. Legacy USERS columns
    # remain for optional private login and safe migration compatibility.
    "PROFILE": ["Profile ID", "Display Name", "Email", "Avatar", "Timezone", "Updated At"],
    "DAILY_SUMMARIES": ["Summary ID", "Date", "Planned Tasks", "Completed Tasks", "Completion Rate", "XP Earned", "Focus Minutes", "Habits Completed", "Productivity Score", "Updated At"],
    "WEEKLY_SUMMARIES": ["Summary ID", "Week Start", "Week End", "Planned Tasks", "Completed Tasks", "Completion Rate", "XP Earned", "Focus Minutes", "Habits Completed", "Updated At"],
}

KEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "USERS": ("User ID",), "TASKS": ("Task ID",), "TASK_COMPLETIONS": ("Completion ID",),
    "HABITS": ("Habit ID",), "HABIT_LOGS": ("Log ID",), "GOALS": ("Goal ID",),
    "GOAL_MILESTONES": ("Milestone ID",), "XP_HISTORY": ("Transaction ID",),
    "USER_STATS": ("User ID",), "FOCUS_SESSIONS": ("Session ID",), "MOOD_LOGS": ("Mood Log ID",),
    "WATER_TRACKER": ("Water Record ID",), "BUDGET_TRACKER": ("Transaction ID",),
    "SETTINGS": ("User ID",), "DAILY_REVIEWS": ("Review ID",), "NOTIFICATIONS": ("Notification ID",),
    "AUDIT_LOG": ("Event ID",), "TASK_TEMPLATES": ("Template ID",), "ACHIEVEMENTS": ("Achievement ID",), "LIFE_WHEEL": ("Record ID",), "GOAL_PROGRESS_HISTORY": ("Snapshot ID",), "CHALLENGES": ("Challenge ID",),
    "PROFILE": ("Profile ID",), "DAILY_SUMMARIES": ("Summary ID",), "WEEKLY_SUMMARIES": ("Summary ID",),
}

MODULES = ["Tasks", "Habits", "Goals", "Challenges", "Focus", "Planner", "Analytics", "Reports", "Water & Mood", "Budget", "Life Wheel"]
DEFAULT_SETTINGS = {
    "Theme": "Dark",
    "Accent Color": "#5b7cfa",
    "Dashboard Layout": "[]",
    "Week Start Day": "Monday",
    "XP Multiplier": "1.0",
    "Reminder Preferences": '{"enabled":true,"days_before":3}',
    "Task Defaults": '{"Category":"Personal","Priority":"Medium","Difficulty":"Medium","XP Reward":25,"Estimated Duration":25,"Repeat Type":"One-time"}',
    "Enabled Modules": "[\"Tasks\",\"Habits\",\"Goals\",\"Challenges\",\"Focus\",\"Planner\",\"Analytics\",\"Reports\",\"Water & Mood\",\"Budget\",\"Life Wheel\"]",
    "Chart Preferences": '{"default_days":30}',
    "XP Easy": "10", "XP Medium": "25", "XP Hard": "50", "XP Goal Milestone": "100",
    "Productivity Weights": '{"tasks":0.35,"habits":0.20,"focus":0.20,"goals":0.15,"planning":0.10}',
    "Date Format": "YYYY-MM-DD", "Timezone": "Asia/Kolkata", "Daily Focus Target": "60", "Daily Task Target": "5", "Weekly Challenge Task Target": "10", "Monthly Challenge Focus Target": "600",
    "Level Base XP": "100", "Level Curve": "2", "Level Cap": "100",
}

LEGACY_TASKS: dict[str, tuple[str, list[str], int]] = {
    "Morning": ("Personal", ["Wake 5:30", "Brush", "Bath", "Prayer", "Washing"], 10),
    "Workout 💪": ("Fitness", ["Walking (40min) 🚶", "Exercise (30min) 🏋️", "Kegel Exercise 🧠", "Breathing 🌬️"], 25),
    "Learning 📚": ("Learning", ["Python (30min)", "English (15min)", "Reading (1hr)"], 20),
    "Health 🥗": ("Health", ["Water 2L 🌊", "No Junk Food 🌮"], 10),
    "Control 🎯": ("Personal", ["MA001", "PN002"], 10),
    "Limited Control ⏳": ("Personal", ["Instagram (20min)", "YouTube (20min)"], 5),
    "Weekend": ("Personal", ["Movie 🎬", "Oil Bath 🛁"], 5),
}
