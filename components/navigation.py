from __future__ import annotations
import streamlit as st

NAV_ITEMS = [
    ("🏠", "Dashboard", None), ("✅", "Tasks", "Tasks"), ("🌱", "Habits", "Habits"),
    ("🎯", "Goals", "Goals"), ("🏅", "Challenges", "Challenges"), ("⏱️", "Focus", "Focus"), ("🗓️", "Planner", "Planner"),
    ("📊", "Analytics", "Analytics"), ("📄", "Reports", "Reports"),
    ("💧", "Water & Mood", "Water & Mood"), ("💳", "Budget", "Budget"),
    ("🧭", "Life Wheel", "Life Wheel"), ("👤", "Profile", None), ("⚙️", "Settings", None),
    ("🗄️", "Google Sheets Data Control", None), ("🔧", "Setup & Maintenance", None),
]


def navigation(enabled_modules: list[str]) -> str:
    # One private owner account: no role-based or team navigation.
    visible = [(icon, name, module) for icon, name, module in NAV_ITEMS if module is None or module in enabled_modules]
    labels = [f"{icon}  {name}" for icon, name, _ in visible]
    selected = st.sidebar.radio("Workspace", labels, label_visibility="collapsed")
    return selected.split("  ", 1)[1]
