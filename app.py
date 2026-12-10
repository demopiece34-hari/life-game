from __future__ import annotations

import json
import os
import re
import time
import tempfile
import calendar as pycalendar
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from config import APP_NAME, APP_VERSION, MODULES
from components.charts import daily_productivity, simple_bar, simple_line, donut, habit_heatmap
from components.navigation import navigation
from components.widgets import metric_row, empty_state
from services.google_sheets import GoogleSheetsStore, LocalJSONStore, StorageError
from services.authentication import AuthService
from services.task_service import TaskService
from services.habit_service import HabitService
from services.goal_service import GoalService
from services.focus_service import FocusService
from services.analytics_service import AnalyticsService
from services.report_service import ReportService
from services.migration_service import MigrationService
from services.settings_service import SettingsService
from services.user_service import UserService
from services.challenge_service import ChallengeService
from services.notification_service import NotificationService
from utils.ids import stable_id, new_id
from utils.dates import today_for_timezone, now_iso
from utils.calculations import xp_for_next_level, level_threshold, completion_rate

st.set_page_config(page_title=APP_NAME, page_icon="🎮", layout="wide", initial_sidebar_state="expanded")


# ----------------------------- Shared helpers -----------------------------
def _secrets_section(name: str) -> dict:
    try:
        return dict(st.secrets.get(name, {}))
    except Exception:
        return {}


@st.cache_data(ttl=86400, show_spinner=False)
def _cached_sheet_read(_store, sheet_name: str, generation: int):
    # The underscore-prefixed store object is intentionally excluded from the
    # Streamlit cache key; spreadsheet identity is fixed by the cached resource.
    return _store._fetch_sheet_uncached(sheet_name)


@st.cache_resource(show_spinner=False)
def _google_store_resource():
    return GoogleSheetsStore.from_secrets(st.secrets)


@st.cache_resource(show_spinner=False)
def _local_store_resource(path: str):
    return LocalJSONStore(path)


def build_store():
    app_cfg = _secrets_section("app")
    backend = os.getenv("LIFE_GAME_STORAGE_BACKEND", app_cfg.get("storage_backend", "google_sheets")).lower()
    if backend == "local":
        path = os.getenv("LIFE_GAME_LOCAL_DB", app_cfg.get("local_database", "local_dev_data.json"))
        store = _local_store_resource(path)
        return store, {"note": "Local mode is for development only."}
    if backend != "google_sheets":
        raise StorageError("Unknown storage backend. Choose google_sheets or local.")
    # Do not scan worksheets during app startup. Sheets are loaded lazily by page.
    store = _google_store_resource()
    store.set_cache_loader(_cached_sheet_read)
    return store, {"note": "Lazy sheet access enabled; schema setup is explicit in Data Control."}


def get_json(value, fallback):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value) if value else fallback
    except Exception:
        return fallback


def as_int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def theme_css(theme: str, accent_color: str = "#5b7cfa") -> str:
    light = theme == "Light"
    bg = "#f5f7fb" if light else "#0b1220"
    surface = "#ffffff" if light else "#121d2e"
    text = "#172033" if light else "#e8eef8"
    muted = "#64748b" if light else "#99a9c1"
    border = "#dce3ed" if light else "#27364c"
    accent = accent_color if re.fullmatch(r"#[0-9a-fA-F]{6}", str(accent_color or "")) else "#5b7cfa"
    return f"""
    <style>
      :root {{ color-scheme: {'light' if light else 'dark'}; }}
      .stApp {{ background: {bg}; color: {text}; }}
      [data-testid="stSidebar"] {{ background: {surface}; border-right: 1px solid {border}; }}
      [data-testid="stMetric"] {{ background: {surface}; border: 1px solid {border}; padding: 15px 16px; border-radius: 14px; }}
      div[data-testid="stVerticalBlockBorderWrapper"] {{ border-color: {border}; border-radius: 14px; }}
      .stButton button, .stDownloadButton button {{ border-radius: 10px; border: 1px solid {border}; min-height: 2.45rem; }}
      .stButton button[kind="primary"] {{ background: {accent}; border-color: {accent}; }}
      h1, h2, h3 {{ letter-spacing: -0.025em; }}
      .lg-muted {{ color: {muted}; font-size: .88rem; }}
      .lg-kicker {{ color: {muted}; font-size: .75rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; }}
      .lg-progress-label {{ color: {muted}; font-size: .86rem; }}
      @media(max-width: 768px) {{ .block-container {{ padding: 1rem .8rem 2rem .8rem; }} h1 {{ font-size: 1.8rem; }} }}
    </style>
    """


def records_for(store, sheet, user_id):
    return store.list_records(sheet)


def render_login(store):
    auth = AuthService(store)
    users = auth.users()
    st.markdown("<div class='lg-kicker'>Personal productivity workspace</div>", unsafe_allow_html=True)
    st.title("🎮 LIFE GAME V3")
    st.caption("Build routines, track meaningful progress, and review your week with clear data.")
    left, right = st.columns([1.2, 1])
    with left:
        st.markdown("### Your workspace")
        st.write("Tasks, habits, goals, focus sessions, calendar planning, analytics and reports in one place.")
        st.write("Your records are stored in the configured database. Account passwords are stored as salted PBKDF2 hashes.")
        if not users:
            st.info("First-time setup: create the single owner account for this private LIFE GAME workspace.")
    with right:
        if not users:
            with st.form("first_owner_form"):
                st.subheader("Create owner account")
                username = st.text_input("Username", max_chars=40)
                display_name = st.text_input("Display name", max_chars=80)
                email = st.text_input("Email (optional)")
                password = st.text_input("Password (10+ characters)", type="password")
                confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("Create owner account", type="primary", use_container_width=True)
            if submitted:
                if password != confirm:
                    st.error("Passwords do not match.")
                else:
                    try:
                        user = auth.create_user(username, password, display_name, email)
                        st.session_state["lg_user"] = user
                        st.session_state["lg_last_activity"] = time.time()
                        st.success("Owner account created.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        else:
            with st.form("login_form"):
                st.subheader("Sign in")
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
            if submitted:
                user = auth.authenticate(username, password)
                if user:
                    st.session_state["lg_user"] = user
                    st.session_state["lg_last_activity"] = time.time()
                    st.session_state.pop("login_attempts", None)
                    st.rerun()
                else:
                    st.session_state["login_attempts"] = st.session_state.get("login_attempts", 0) + 1
                    st.error("Invalid username or password, or the account is inactive.")
                    if st.session_state["login_attempts"] >= 5:
                        st.warning("Too many failed attempts in this browser session. Reloading the app clears this temporary counter; use a stronger gateway or identity provider for public deployments.")


def refresh_after(message: str):
    st.success(message)
    st.rerun()


@st.fragment(run_every="1s")
def render_live_focus_timer(session_record: dict, focus_service: FocusService):
    elapsed = focus_service.elapsed_seconds(session_record)
    target_seconds = as_int(session_record.get("Target Minutes"), 25) * 60
    minutes, seconds = divmod(elapsed, 60)
    st.metric("Elapsed time", f"{minutes:02d}:{seconds:02d}", f"Target {as_int(session_record.get('Target Minutes'),25)} min")
    st.progress(min(1.0, elapsed / max(1, target_seconds)), text="Timer progress · elapsed time updates live")


def active_task_map(task_service: TaskService, user_id: str, day: date):
    result = {}
    for task in task_service.scheduled_tasks(user_id, day):
        completion = task_service.completion(user_id, task["Task ID"], day)
        result[task["Task ID"]] = (task, completion)
    return result


def weekly_range(day: date, week_start="Monday"):
    start_index = 0 if week_start == "Monday" else 6
    start = day - timedelta(days=(day.weekday() - start_index) % 7)
    return start, start + timedelta(days=6)


# ----------------------------- Connect storage ----------------------------
try:
    if "lg_store" not in st.session_state:
        st.session_state["lg_store"], st.session_state["lg_schema_report"] = build_store()
    store = st.session_state["lg_store"]
    schema_report = st.session_state.get("lg_schema_report", {})
except Exception as exc:
    st.title("🎮 LIFE GAME V3 — Setup required")
    st.error(str(exc))
    st.markdown("Configure `.streamlit/secrets.toml` with a Google service account and spreadsheet ID. Do not publish the spreadsheet or commit secrets.")
    st.code('''[app]\nstorage_backend = "google_sheets"\n\n[google_sheets]\nspreadsheet_id = "YOUR_SPREADSHEET_ID"\n\n[gcp_service_account]\ntype = "service_account"\nproject_id = "YOUR_PROJECT_ID"\nprivate_key_id = "YOUR_KEY_ID"\nprivate_key = "-----BEGIN PRIVATE KEY-----\\nYOUR_PRIVATE_KEY\\n-----END PRIVATE KEY-----\\n"\nclient_email = "YOUR_SERVICE_ACCOUNT_EMAIL"\nclient_id = "YOUR_CLIENT_ID"\nauth_uri = "https://accounts.google.com/o/oauth2/auth"\ntoken_uri = "https://oauth2.googleapis.com/token"\nauth_provider_x509_cert_url = "https://www.googleapis.com/oauth2/v1/certs"\nclient_x509_cert_url = "YOUR_CERT_URL"''', language="toml")
    st.stop()

if "lg_user" not in st.session_state:
    render_login(store)
    st.stop()

user = st.session_state["lg_user"]
now_epoch = time.time()
last_activity = float(st.session_state.get("lg_last_activity", now_epoch) or now_epoch)
if now_epoch - last_activity > 8 * 60 * 60:
    st.session_state.pop("lg_user", None)
    st.session_state.pop("lg_last_activity", None)
    st.warning("Your session expired after 8 hours of inactivity. Please sign in again.")
    render_login(store)
    st.stop()
st.session_state["lg_last_activity"] = now_epoch
current_user = store.get("USERS", {"User ID": user.get("User ID", "")})
if not current_user or current_user.get("Account Status", "Active") != "Active":
    st.session_state.pop("lg_user", None)
    st.session_state.pop("lg_last_activity", None)
    st.error("This owner account is inactive. Please sign in again or check the account setup.")
    st.stop()
user_id = current_user["User ID"]
user = {k: v for k, v in current_user.items() if k != "Password Hash"}
settings_service = SettingsService(store)
settings = settings_service.get(user_id)
task_service = TaskService(store)
habit_service = HabitService(store)
goal_service = GoalService(store)
focus_service = FocusService(store)
challenge_service = ChallengeService(store)
analytics_service = AnalyticsService(store)
report_service = ReportService(store)
user_service = UserService(store)
auth_service = AuthService(store)
user_timezone = settings.get("Timezone") or user.get("Timezone") or "Asia/Kolkata"
today = today_for_timezone(user_timezone)
notification_service = NotificationService(store)
today_str = today.isoformat()
# Notifications/deadline scanning is opt-in from the sidebar, not an automatic
# worksheet read/write on every new day or page rerun.
st.markdown(theme_css(settings.get("Theme", "Dark"), settings.get("Accent Color", "#5b7cfa")), unsafe_allow_html=True)

# ----------------------------- Sidebar / header ---------------------------
with st.sidebar:
    st.markdown("# 🎮 LIFE GAME V3")
    st.caption(f"v{APP_VERSION} · {store.backend_name}")
    st.divider()
    st.write(f"{user.get('Avatar', '🙂')} **{user.get('Display Name', user.get('Username'))}**")
    st.caption(f"@{user.get('Username')} · Personal workspace")
    with st.expander("🔔 Notifications (load on demand)"):
        load_notice_col, deadline_col = st.columns(2)
        if load_notice_col.button("READ NOTIFICATIONS"):
            st.session_state["lg_notifications"] = notification_service.list_notifications(user_id, unread_only=True)
        if deadline_col.button("CHECK DEADLINES"):
            notification_service.generate_deadline_alerts(
                user_id, task_service.list_tasks(user_id), settings.get("Reminder Preferences", {})
            )
            st.session_state["lg_notifications"] = notification_service.list_notifications(user_id, unread_only=True)
        alerts = st.session_state.get("lg_notifications")
        if alerts is None:
            st.caption("Not loaded. Read notifications or run a deadline check when needed.")
        elif not alerts:
            st.caption("No unread deadline alerts.")
        else:
            st.caption(f"{len(alerts)} unread")
            for alert in alerts[:8]:
                st.write(alert.get("Message", "Notification"))
                if st.button("Mark read", key=f"notification_read_{alert['Notification ID']}"):
                    notification_service.mark_read(user_id, alert["Notification ID"])
                    st.session_state.pop("lg_notifications", None)
                    st.rerun()
    enabled = settings.get("Enabled Modules", MODULES)
    page = navigation(enabled)
    st.divider()
    if st.button("↪ Log out", use_container_width=True):
        st.session_state.pop("lg_user", None)
        st.session_state.pop("lg_last_activity", None)
        for key in list(st.session_state.keys()):
            if key.startswith("focus_"):
                st.session_state.pop(key, None)
        st.rerun()

# USER_STATS is loaded only on the dashboard (or inside the XP module service).
stats = {"Total XP": 0, "Current Level": 1, "Current Streak": 0, "Best Streak": 0,
         "Total Tasks Completed": 0, "Total Focus Minutes": 0, "Total Habits Completed": 0}
total_xp, level, level_progress, level_span = 0, 1, 0, 100

# -------------------------------- Dashboard -------------------------------
if page == "Dashboard":
    stats = store.get("USER_STATS", {"User ID": user_id}) or stats
    try:
        total_xp = as_int(stats.get("Total XP"))
        level, level_progress, level_span = xp_for_next_level(total_xp, as_int(settings.get("Level Base XP"),100), as_int(settings.get("Level Curve"),2), as_int(settings.get("Level Cap"),100))
    except Exception:
        total_xp, level, level_progress, level_span = 0, 1, 0, 100
    st.markdown(f"<div class='lg-kicker'>{today.strftime('%A, %d %B %Y')}</div>", unsafe_allow_html=True)
    st.title(f"Welcome back, {user.get('Display Name', 'there')} 👋")
    st.caption("A clear overview of what is planned, what is moving, and what matters next.")

    today_tasks = task_service.scheduled_tasks(user_id, today)
    today_completions = [task_service.completion(user_id, t["Task ID"], today) for t in today_tasks]
    completed_count = sum(1 for c in today_completions if c and c.get("Completion Status") == "Completed")
    pending_count = max(0, len(today_tasks) - completed_count)
    overdue = [t for t in task_service.list_tasks(user_id) if t.get("Deadline") and t.get("Deadline")[:10] < today_str and t.get("Status") not in {"Completed", "Archived"}]
    completion_pct = completion_rate(completed_count, len(today_tasks))
    dashboard_widgets = set(settings.get("Dashboard Layout") or ["Today's tasks", "Level progression", "Active goals", "Last 7 days"])
    metric_row([
        ("Today's progress", f"{completion_pct:.0f}%", f"{completed_count}/{len(today_tasks)} tasks"),
        ("Total XP", f"{total_xp:,}", f"Level {level}"),
        ("Current streak", str(as_int(stats.get("Current Streak"))), f"Best {as_int(stats.get('Best Streak'))} days"),
        ("Focus time", f"{as_int(stats.get('Total Focus Minutes')) // 60}h {as_int(stats.get('Total Focus Minutes')) % 60}m", "All time"),
    ])
    st.progress(min(1.0, max(0.0, completion_pct / 100)), text=f"{completed_count} of {len(today_tasks)} scheduled tasks completed")
    a, b = st.columns([1.35, 1])
    with a:
        if "Today's tasks" in dashboard_widgets:
            st.subheader("Today's tasks")
            if today_tasks:
                for task in sorted(today_tasks, key=lambda t: {"Urgent":0,"High":1,"Medium":2,"Low":3}.get(t.get("Priority"), 4))[:8]:
                    done = task_service.completion(user_id, task["Task ID"], today)
                    status = "✅" if done and done.get("Completion Status") == "Completed" else "◻️"
                    st.write(f"{status} **{task.get('Task Name')}** · {task.get('Category', 'Personal')} · {task.get('Priority', 'Medium')}")
            else:
                empty_state("No tasks planned for today", "Add a task or create a recurring routine from the Tasks page.")
        if overdue:
            st.warning(f"{len(overdue)} task(s) have an overdue deadline. Review them on the Tasks page.")
    with b:
        if "Level progression" in dashboard_widgets:
            st.subheader("Level progression")
            rank = "Legend" if level >= 80 else "Master" if level >= 60 else "Elite" if level >= 40 else "Warrior" if level >= 20 else "Beginner"
            st.metric("Current level", f"{level} · {rank}")
            st.progress(min(1.0, level_progress / max(1, level_span)), text=f"{level_progress:,} / {level_span:,} XP in this level")
            if level >= as_int(settings.get("Level Cap"),100):
                st.caption("Maximum configured level reached. Missed days do not remove XP.")
            else:
                st.caption(f"Next level at {level_threshold(level + 1, as_int(settings.get('Level Base XP'),100), as_int(settings.get('Level Curve'),2)):,} total XP. Missed days do not remove XP.")
        if "Active goals" in dashboard_widgets:
            goals = [g for g in goal_service.list_goals(user_id) if g.get("Status") != "Completed"]
            if goals:
                st.subheader("Active goals")
                for goal in sorted(goals, key=lambda g: g.get("Deadline") or "9999-12-31")[:3]:
                    pct = min(100, max(0, as_float(goal.get("Progress"))))
                    st.write(f"**{goal.get('Goal Name')}** · {pct:.0f}%")
                    st.progress(pct / 100)
    if "Last 7 days" in dashboard_widgets:
        st.subheader("Last 7 days")
        week_start = today - timedelta(days=6)
        daily = analytics_service.daily_summary_frame(user_id, week_start, today)
        fig = daily_productivity(daily)
        if fig:
            st.plotly_chart(fig, use_container_width=True)
        else:
            empty_state("Your trend will appear here", "Complete or log a few tasks to begin building a productivity history.")


# ---------------------------------- Tasks ----------------------------------
elif page == "Tasks":
    st.title("✅ Task management")
    selected_day = st.date_input("Schedule date", value=today, key="tasks_selected_day")
    all_tasks = task_service.list_tasks(user_id, include_archived=True)
    # Task page is isolated to TASKS and TASK_COMPLETIONS. A goal can be linked
    # by stable Goal ID without loading the GOALS worksheet on every task render.
    goal_labels = {}
    query = st.text_input("Search tasks", placeholder="Search task name or description")
    categories = sorted({t.get("Category", "Other") for t in all_tasks if t.get("Category")})
    c1, c2, c3 = st.columns(3)
    category_filter = c1.selectbox("Category", ["All"] + categories)
    priority_filter = c2.selectbox("Priority", ["All", "Urgent", "High", "Medium", "Low"])
    status_filter = c3.selectbox("View", ["Scheduled date", "Today", "Tomorrow", "This Week", "Overdue", "High Priority", "Completed", "Pending", "All active", "Archived"])
    filter_day = selected_day
    task_dates = {}
    if status_filter == "Scheduled date":
        filtered = task_service.scheduled_tasks(user_id, selected_day)
        task_dates = {t["Task ID"]:selected_day for t in filtered}
    elif status_filter == "Today":
        filter_day = today
        filtered = task_service.scheduled_tasks(user_id, today)
        task_dates = {t["Task ID"]:today for t in filtered}
    elif status_filter == "Tomorrow":
        filter_day = today + timedelta(days=1)
        filtered = task_service.scheduled_tasks(user_id, filter_day)
        task_dates = {t["Task ID"]:filter_day for t in filtered}
    elif status_filter == "This Week":
        start_w, end_w = weekly_range(selected_day, settings.get("Week Start Day", "Monday"))
        filtered, task_dates = [], {}
        for offset in range(7):
            scheduled_day = start_w + timedelta(days=offset)
            for t in task_service.scheduled_tasks(user_id, scheduled_day):
                occurrence = {**t, "_Scheduled Date":scheduled_day}
                filtered.append(occurrence)
                task_dates[f"{t['Task ID']}::{scheduled_day.isoformat()}"] = scheduled_day
    elif status_filter == "Overdue":
        filtered = [t for t in all_tasks if t.get("Deadline") and t.get("Deadline", "")[:10] < today_str and t.get("Status") not in {"Completed", "Archived"} and str(t.get("Archived", "")).lower() != "true"]
    elif status_filter == "High Priority":
        filtered = [t for t in all_tasks if t.get("Priority") in {"High", "Urgent"} and t.get("Status") != "Archived" and str(t.get("Archived", "")).lower() != "true"]
    elif status_filter == "Archived":
        filtered = [t for t in all_tasks if str(t.get("Archived", "")).lower() in {"true", "1", "yes"} or t.get("Status") == "Archived"]
    else:
        active_tasks = [t for t in all_tasks if t.get("Status") != "Archived" and str(t.get("Archived", "")).lower() != "true"]
        filtered = active_tasks
        if status_filter in {"Completed", "Pending"}:
            filtered = []
            for t in active_tasks:
                completion = task_service.completion(user_id, t["Task ID"], selected_day)
                is_complete = bool(completion and completion.get("Completion Status") == "Completed")
                if (status_filter == "Completed" and is_complete) or (status_filter == "Pending" and not is_complete and t in task_service.scheduled_tasks(user_id, selected_day)):
                    filtered.append(t)
            task_dates = {t["Task ID"]:selected_day for t in filtered}
    if category_filter != "All":
        filtered = [t for t in filtered if t.get("Category") == category_filter]
    if priority_filter != "All":
        filtered = [t for t in filtered if t.get("Priority") == priority_filter]
    if query.strip():
        filtered = [t for t in filtered if query.lower() in (t.get("Task Name", "") + " " + t.get("Description", "")).lower()]
    priority_order = {"Urgent":0,"High":1,"Medium":2,"Low":3}
    filtered.sort(key=lambda t: (priority_order.get(t.get("Priority"), 4), t.get("Deadline", "9999-12-31")))

    for task in filtered:
        scheduled_for_task = task.get("_Scheduled Date") or task_dates.get(task["Task ID"], selected_day)
        has_scheduled_occurrence = bool(task.get("_Scheduled Date") or task.get("Task ID") in task_dates)
        completion = task_service.completion(user_id, task["Task ID"], scheduled_for_task) if has_scheduled_occurrence else None
        is_done = bool(completion and completion.get("Completion Status") == "Completed")
        with st.container(border=True):
            left, right = st.columns([4, 1.2])
            with left:
                st.markdown(f"**{'✅ ' if is_done else ''}{task.get('Task Name')}**")
                st.caption(f"{task.get('Category', 'Personal')} · {task.get('Priority', 'Medium')} priority · {task.get('XP Reward', 0)} XP · {task.get('Repeat Type', 'One-time')} · {scheduled_for_task.isoformat() if has_scheduled_occurrence else 'Not scheduled'}")
                if task.get("Description"):
                    st.write(task.get("Description"))
                if task.get("Deadline"):
                    st.caption(f"Deadline: {task.get('Deadline')}")
                if task.get("Goal ID") in goal_labels:
                    st.caption(f"Linked goal: {goal_labels[task.get('Goal ID')]}")
            with right:
                if has_scheduled_occurrence:
                    if is_done:
                        st.success("Completed")
                    else:
                        if st.button("Mark complete", key=f"task_done_{task['Task ID']}_{scheduled_for_task.isoformat()}", use_container_width=True):
                            try:
                                created, _ = task_service.complete(user_id, task["Task ID"], scheduled_for_task)
                                refresh_after("Task completed and XP recorded." if created else "This task already has a completion record; XP was not duplicated.")
                            except Exception as exc:
                                st.error(str(exc))
                        if st.button("Skip for date", key=f"task_skip_{task['Task ID']}_{scheduled_for_task}", use_container_width=True):
                            try:
                                task_service.mark_skipped(user_id, task["Task ID"], scheduled_for_task)
                                refresh_after("Task marked skipped for this date. No XP penalty applied.")
                            except Exception as exc:
                                st.error(str(exc))
                else:
                    st.caption(f"State: {task.get('Status', 'Active')}")

    if not filtered:
        empty_state("No matching tasks", "Create a task below or adjust your filters.")

    st.divider()
    st.subheader("Create a task")
    task_defaults = settings.get("Task Defaults") or {}
    with st.form("create_task_form", clear_on_submit=True):
        name = st.text_input("Task name", max_chars=120)
        description = st.text_area("Description", max_chars=2000)
        col_a, col_b, col_c = st.columns(3)
        category = col_a.text_input("Category", value=task_defaults.get("Category", "Personal"), help="Enter an existing or new category")
        priority = col_b.selectbox("Priority", ["Low", "Medium", "High", "Urgent"], index=["Low", "Medium", "High", "Urgent"].index(task_defaults.get("Priority", "Medium")) if task_defaults.get("Priority") in ["Low", "Medium", "High", "Urgent"] else 1)
        difficulty = col_c.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=["Easy", "Medium", "Hard"].index(task_defaults.get("Difficulty", "Medium")) if task_defaults.get("Difficulty") in ["Easy", "Medium", "Hard"] else 1)
        col_a, col_b, col_c = st.columns(3)
        xp_reward = col_a.number_input("XP reward", min_value=0, max_value=10000, value=as_int(task_defaults.get("XP Reward"),25), step=5)
        duration = col_b.number_input("Estimated duration (minutes)", min_value=0, max_value=1440, value=as_int(task_defaults.get("Estimated Duration"),25), step=5)
        repeat_options = ["One-time", "Daily", "Weekly", "Selected weekdays", "Monthly", "Custom interval", "Deadline-based"]
        repeat = col_c.selectbox("Repeat", repeat_options, index=repeat_options.index(task_defaults.get("Repeat Type", "One-time")) if task_defaults.get("Repeat Type") in repeat_options else 0)
        weekdays = st.multiselect("Scheduled weekdays", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], default=[])
        col_a, col_b, col_c = st.columns(3)
        start_date = col_a.date_input("Start date", value=selected_day)
        end_date = col_b.date_input("End date (optional)", value=None)
        deadline = col_c.date_input("Deadline (optional)", value=None)
        col_a, col_b = st.columns(2)
        interval_days = col_a.number_input("Custom interval (days)", min_value=1, max_value=365, value=2)
        contribution = col_b.number_input("Goal progress on completion", min_value=0.0, value=1.0, step=1.0)
        goal_choice = st.text_input("Linked goal ID (optional)", help="Copy a Goal ID from the Goals page; this avoids loading GOALS during task-page rendering.")
        parent_options = ["None"] + [f"{t.get('Task Name')} · {t['Task ID']}" for t in all_tasks if t.get("Status") != "Archived"]
        parent_choice = st.selectbox("Parent task (subtask)", parent_options)
        submitted = st.form_submit_button("Create task", type="primary")
    if submitted:
        try:
            goal_id = goal_choice.strip()
            parent_id = parent_choice.rsplit(" · ", 1)[1] if parent_choice != "None" else ""
            task_service.save_task(user_id, {"Task Name":name,"Description":description,"Category":category,
                "Priority":priority,"Difficulty":difficulty,"XP Reward":xp_reward,"Estimated Duration":duration,
                "Repeat Type":repeat,"Scheduled Weekdays":weekdays,"Start Date":start_date,
                "End Date":end_date.isoformat() if end_date else "", "Deadline":deadline.isoformat() if deadline else "",
                "Repeat Interval Days":interval_days,"Goal Progress Value":contribution,"Goal ID":goal_id,"Parent Task ID":parent_id})
            refresh_after("Task created.")
        except Exception as exc:
            st.error(str(exc))

    st.divider()
    st.subheader("Edit, duplicate, archive or restore")
    editable = all_tasks
    if editable:
        labels = {f"{t.get('Task Name')} · {t['Task ID']}": t for t in editable}
        selected_label = st.selectbox("Choose task", list(labels))
        selected_task = labels[selected_label]
        with st.form(f"edit_task_{selected_task['Task ID']}"):
            ename = st.text_input("Task name", value=selected_task.get("Task Name", ""))
            edescription = st.text_area("Description", value=selected_task.get("Description", ""))
            ea, eb, ec = st.columns(3)
            ecategory = ea.text_input("Category", value=selected_task.get("Category", "Personal"))
            epriority = eb.selectbox("Priority", ["Low", "Medium", "High", "Urgent"], index=["Low", "Medium", "High", "Urgent"].index(selected_task.get("Priority", "Medium")) if selected_task.get("Priority") in ["Low", "Medium", "High", "Urgent"] else 1)
            exp_reward = ec.number_input("XP reward", min_value=0, max_value=10000, value=as_int(selected_task.get("XP Reward"), 10))
            e_repeat_options = ["One-time", "Daily", "Weekly", "Selected weekdays", "Monthly", "Custom interval", "Deadline-based"]
            e_repeat = st.selectbox("Repeat type", e_repeat_options, index=e_repeat_options.index(selected_task.get("Repeat Type", "One-time")) if selected_task.get("Repeat Type") in e_repeat_options else 0)
            e_status = st.selectbox("Task status", ["Active", "In Progress"], index=1 if selected_task.get("Status") == "In Progress" else 0)
            e_weekdays = st.multiselect("Scheduled weekdays", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], default=get_json(selected_task.get("Scheduled Weekdays", "[]"), []))
            e_start = st.date_input("Start date", value=date.fromisoformat(selected_task.get("Start Date", today_str)[:10]))
            e_deadline_text = selected_task.get("Deadline", "")
            e_deadline = st.date_input("Deadline", value=date.fromisoformat(e_deadline_text[:10]) if e_deadline_text else None, key=f"edit_deadline_{selected_task['Task ID']}")
            save_edit = st.form_submit_button("Save changes")
        if save_edit:
            try:
                task_service.save_task(user_id, {"Task Name":ename,"Description":edescription,"Category":ecategory,
                    "Priority":epriority,"XP Reward":exp_reward,"Repeat Type":e_repeat,"Scheduled Weekdays":e_weekdays,"Status":e_status,
                    "Start Date":e_start,"Deadline":e_deadline.isoformat() if e_deadline else "",
                    "Difficulty":selected_task.get("Difficulty", "Medium"),"Estimated Duration":selected_task.get("Estimated Duration", 0),
                    "End Date":selected_task.get("End Date", ""),"Goal ID":selected_task.get("Goal ID", ""),
                    "Parent Task ID":selected_task.get("Parent Task ID", ""),"Repeat Interval Days":selected_task.get("Repeat Interval Days", 1),
                    "Goal Progress Value":selected_task.get("Goal Progress Value", 1)}, task_id=selected_task["Task ID"])
                refresh_after("Task updated. Historical XP transactions remain unchanged.")
            except Exception as exc:
                st.error(str(exc))
        ca, cb, cc, cd = st.columns(4)
        if ca.button("Duplicate", key="duplicate_task"):
            task_service.duplicate(user_id, selected_task["Task ID"])
            refresh_after("Task duplicated.")
        is_archived = str(selected_task.get("Archived", "false")).lower() == "true" or selected_task.get("Status") == "Archived"
        if cb.button("Restore" if is_archived else "Archive", key="archive_task"):
            task_service.archive(user_id, selected_task["Task ID"], archived=not is_archived)
            refresh_after("Task restored." if is_archived else "Task archived. Its history was preserved.")
        with cd:
            delete_ack = st.checkbox("Confirm delete", key="delete_task_ack")
            if st.button("Delete task", disabled=not delete_ack, key="delete_task_btn"):
                try:
                    task_service.delete(user_id, selected_task["Task ID"])
                    refresh_after("Task deleted.")
                except Exception as exc:
                    st.error(str(exc))
        st.caption("Tasks with completion history can only be archived, not permanently deleted.")

    with st.expander("Task templates · load only when needed"):
        template_name = st.text_input("Template name", key="template_name")
        template_task = st.selectbox("Save this task as a template", ["None"] + [f"{t.get('Task Name')} · {t['Task ID']}" for t in all_tasks], key="template_task")
        if st.button("Save selected task as template") and template_task != "None":
            t = next(x for x in all_tasks if x["Task ID"] == template_task.rsplit(" · ",1)[1])
            store.upsert("TASK_TEMPLATES", {"Template ID":new_id(),"User ID":user_id,"Template Name":template_name or t.get("Task Name"),
                "Description":t.get("Description",""),"Category":t.get("Category","Personal"),"Priority":t.get("Priority","Medium"),
                "XP Reward":t.get("XP Reward",10),"Estimated Duration":t.get("Estimated Duration",0),"Repeat Type":t.get("Repeat Type","One-time"),"Created Date":now_iso()})
            st.session_state.pop("lg_task_templates", None)
            refresh_after("Template saved.")
        if st.button("Load templates from Google Sheets"):
            st.session_state["lg_task_templates"] = store.list_records("TASK_TEMPLATES")
        templates = st.session_state.get("lg_task_templates", [])
        if templates:
            tmpl_labels = {f"{x.get('Template Name')} · {x['Template ID']}": x for x in templates}
            chosen = st.selectbox("Apply template", list(tmpl_labels), key="apply_template_select")
            if st.button("Create task from template"):
                t = tmpl_labels[chosen]
                task_service.save_task(user_id, {"Task Name":t.get("Template Name"),"Description":t.get("Description"),
                    "Category":t.get("Category"),"Priority":t.get("Priority"),"XP Reward":t.get("XP Reward"),
                    "Estimated Duration":t.get("Estimated Duration"),"Repeat Type":t.get("Repeat Type"),"Start Date":selected_day})
                refresh_after("Task created from template.")


# ---------------------------------- Habits ---------------------------------
elif page == "Habits":
    st.title("🌱 Habit tracker")
    habit_day = st.date_input("Tracking date", value=today, key="habit_day")
    habits = habit_service.list_habits(user_id, active_only=True)
    if habits:
        logs = records_for(store, "HABIT_LOGS", user_id)
        log_map = {(r.get("Habit ID"), r.get("Date")):r for r in logs}
        for habit in habits:
            with st.container(border=True):
                c1, c2, c3 = st.columns([2.1, 1.2, 1])
                c1.markdown(f"**{habit.get('Habit Name')}**")
                habit_done_dates = {r.get("Date") for r in logs if r.get("Habit ID") == habit["Habit ID"] and r.get("Completion Status") == "Completed"}
                c1.caption(f"{habit.get('Category')} · {habit.get('Frequency')} · Target {habit.get('Target')} {habit.get('Unit','times')} · {len(habit_done_dates)} completed days")
                current_log = log_map.get((habit["Habit ID"], habit_day.isoformat()), {})
                value = as_float(current_log.get("Value", 0))
                entered = c2.number_input("Value", min_value=0.0, value=value, step=1.0, key=f"habit_value_{habit['Habit ID']}_{habit_day}")
                if current_log.get("Completion Status") == "Completed":
                    c3.success("Done")
                if c3.button("Save log", key=f"habit_log_{habit['Habit ID']}_{habit_day}"):
                    try:
                        habit_service.log(user_id, habit["Habit ID"], habit_day, entered)
                        st.success(f"Saved {habit.get('Habit Name')}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
    else:
        empty_state("No habits created", "Add small, repeatable habits and track their progress without penalty-based streak resets.")

    st.divider()
    st.subheader("Create habit")
    with st.form("create_habit_form", clear_on_submit=True):
        hname = st.text_input("Habit name")
        ha, hb, hc = st.columns(3)
        hcategory = ha.text_input("Category", value="Personal")
        hfrequency = hb.selectbox("Frequency", ["Daily", "Weekly", "Selected weekdays", "Monthly"])
        htarget = hc.number_input("Target value", min_value=0.1, value=1.0, step=1.0)
        ha, hb, hc = st.columns(3)
        hunit = ha.text_input("Unit", value="times")
        hstart = hb.date_input("Start date", value=today)
        hxp = hc.number_input("XP reward", min_value=0, max_value=1000, value=5)
        hsubmit = st.form_submit_button("Create habit", type="primary")
    if hsubmit:
        try:
            habit_service.create(user_id, hname, hcategory, hfrequency, htarget, hstart, hunit, hxp)
            refresh_after("Habit created.")
        except Exception as exc:
            st.error(str(exc))
    if habits:
        with st.expander("Manage habits"):
            hlabels = {f"{h.get('Habit Name')} · {h['Habit ID']}":h for h in habits}
            hsel = st.selectbox("Select habit", list(hlabels))
            if st.button("Deactivate selected habit"):
                h = hlabels[hsel]
                h["Active Status"] = False
                store.upsert("HABITS", h)
                refresh_after("Habit deactivated. Historical logs were retained.")
    st.subheader("Habit activity")
    heat_start = today - timedelta(days=89)
    heat_logs = records_for(store, "HABIT_LOGS", user_id)
    heat_fig = habit_heatmap(heat_logs, habits, heat_start, today)
    if heat_fig:
        st.plotly_chart(heat_fig, use_container_width=True)
    elif habits:
        st.caption("The heatmap will populate as you log habit activity.")
    if heat_logs:
        st.dataframe(pd.DataFrame(heat_logs).sort_values("Date", ascending=False).head(30), use_container_width=True, hide_index=True)


# ----------------------------------- Goals ---------------------------------
elif page == "Goals":
    st.title("🎯 Goals and milestones")
    goals = goal_service.list_goals(user_id)
    if goals:
        for goal in goals:
            with st.container(border=True):
                st.markdown(f"**{goal.get('Goal Name')}** · {goal.get('Status')} · {goal.get('Priority')}")
                st.caption(f"{goal.get('Category')} · {goal.get('Goal Type')} · Deadline: {goal.get('Deadline') or 'Not set'}")
                progress = min(100, max(0, as_float(goal.get("Progress"))))
                st.progress(progress / 100, text=f"{progress:.1f}% · {goal.get('Current Value', 0)} / {goal.get('Target Value', 0)} {goal.get('Unit','')}")
                if goal.get("Description"):
                    st.write(goal.get("Description"))
    else:
        empty_state("No goals yet", "Create a goal and connect tasks to it to build progress automatically.")
    st.divider()
    st.subheader("Create goal")
    with st.form("create_goal_form", clear_on_submit=True):
        gname = st.text_input("Goal name")
        gdescription = st.text_area("Description")
        ga, gb, gc = st.columns(3)
        gcategory = ga.text_input("Category", value="Personal")
        gtype = gb.selectbox("Goal horizon", ["Short-term", "Weekly", "Monthly", "Yearly", "Long-term"])
        gpriority = gc.selectbox("Priority", ["Low", "Medium", "High", "Urgent"], index=2)
        ga, gb, gc = st.columns(3)
        gstart = ga.date_input("Start date", value=today)
        gdeadline = gb.date_input("Deadline (optional)", value=None)
        gtarget = gc.number_input("Target", min_value=0.1, value=10.0, step=1.0)
        gunit = st.text_input("Unit", value="steps")
        gsubmit = st.form_submit_button("Create goal", type="primary")
    if gsubmit:
        try:
            goal_service.create(user_id, gname, gdescription, gcategory, gstart, gdeadline, gtarget, gpriority, gtype, gunit)
            refresh_after("Goal created.")
        except Exception as exc:
            st.error(str(exc))
    if goals:
        st.divider()
        st.subheader("Update progress and milestones")
        goal_labels = {f"{g.get('Goal Name')} · {g['Goal ID']}":g for g in goals}
        chosen_goal = st.selectbox("Choose goal", list(goal_labels))
        goal = goal_labels[chosen_goal]
        with st.form("goal_progress_form"):
            new_progress = st.number_input("Current value", min_value=0.0, value=as_float(goal.get("Current Value")), step=1.0)
            save_progress = st.form_submit_button("Save progress")
        if save_progress:
            try:
                goal_service.update_progress(user_id, goal["Goal ID"], new_progress)
                refresh_after("Goal progress updated.")
            except Exception as exc:
                st.error(str(exc))
        with st.form("goal_milestone_form", clear_on_submit=True):
            milestone_name = st.text_input("Milestone name")
            milestone_target = st.number_input("Milestone target", min_value=0.0, value=1.0)
            milestone_deadline = st.date_input("Milestone deadline (optional)", value=None)
            milestone_submit = st.form_submit_button("Add milestone")
        if milestone_submit:
            try:
                goal_service.add_milestone(user_id, goal["Goal ID"], milestone_name, milestone_target, milestone_deadline)
                refresh_after("Milestone added.")
            except Exception as exc:
                st.error(str(exc))
        milestones = [m for m in records_for(store, "GOAL_MILESTONES", user_id) if m.get("Goal ID") == goal["Goal ID"]]
        if milestones:
            st.dataframe(pd.DataFrame(milestones), use_container_width=True, hide_index=True)


# -------------------------------- Challenges -----------------------------
elif page == "Challenges":
    st.title("🏅 Weekly and monthly challenges")
    st.caption("Achievement checks are on-demand so task, habit and focus saves do not trigger unrelated history reads.")
    if st.button("CHECK ACHIEVEMENTS NOW"):
        try:
            unlocked = XPService(store).check_achievements(user_id)
            st.success("New achievements: " + (", ".join(unlocked) if unlocked else "No new achievements."))
        except Exception as exc:
            st.error(f"Achievement check failed: {exc}")
    st.caption("Challenges are optional progress targets. Rewards are granted once per challenge ID; there are no penalties for unfinished challenges.")
    challenges = challenge_service.current(user_id)
    for challenge in challenges:
        target_value = max(1, as_int(challenge.get("Target"), 1))
        current_value = as_int(challenge.get("Current Value"))
        complete = challenge.get("Status") == "Completed"
        with st.container(border=True):
            left, right = st.columns([3,1])
            left.markdown(f"**{challenge.get('Title')}**")
            left.caption(f"{challenge.get('Challenge Type')} · Period {challenge.get('Period Key')}")
            left.progress(min(1.0,current_value/target_value), text=f"{current_value:,} / {target_value:,} {'tasks' if challenge.get('Challenge Type') == 'weekly_tasks' else 'focus minutes'}")
            right.metric("Reward", f"{challenge.get('Reward XP')} XP")
            right.success("Completed" if complete else "In progress")
    st.divider()
    challenge_stats = store.get("USER_STATS", {"User ID":user_id}) or {}
    session_rows = [r for r in records_for(store,"FOCUS_SESSIONS",user_id) if r.get("Session Status") == "Completed"]
    task_rows = [r for r in records_for(store,"TASK_COMPLETIONS",user_id) if r.get("Completion Status") == "Completed"]
    max_focus = max([as_int(r.get("Duration")) for r in session_rows] or [0])
    max_per_day = max([sum(1 for r in task_rows if r.get("Scheduled Date") == day) for day in {r.get("Scheduled Date") for r in task_rows}] or [0])
    st.subheader("Personal records")
    metric_row([("Best streak", f"{as_int(challenge_stats.get('Best Streak'))} days", None),
                ("Most tasks in one day", str(max_per_day), None),
                ("Longest focus session", f"{max_focus} min", None),
                ("Completed focus sessions", str(len(session_rows)), None)])


# ----------------------------------- Focus ---------------------------------
elif page == "Focus":
    st.title("⏱️ Focus timer")
    active_session = focus_service.active(user_id)
    if active_session:
        st.subheader(f"{active_session.get('Focus Category', 'Focus')} session")
        render_live_focus_timer(active_session, focus_service)
        if active_session.get("Related Task ID"):
            linked = store.get("TASKS", {"Task ID":active_session["Related Task ID"]})
            if linked and linked.get("User ID") == user_id:
                st.caption(f"Linked task: {linked.get('Task Name')}")
        fc1, fc2, fc3 = st.columns(3)
        if active_session.get("Session Status") == "Running":
            if fc1.button("Pause", type="primary"):
                focus_service.pause(user_id, active_session)
                st.rerun()
        else:
            if fc1.button("Resume", type="primary"):
                focus_service.resume(user_id, active_session)
                st.rerun()
        if fc2.button("Complete session"):
            try:
                focus_service.finish(user_id, active_session, completed=True)
                refresh_after("Focus session saved.")
            except Exception as exc:
                st.error(str(exc))
        if fc3.button("Stop as interrupted"):
            focus_service.finish(user_id, active_session, completed=False)
            refresh_after("Session saved as interrupted; no completion reward was added.")
        st.caption("The timer continues safely across page reloads. An interrupted session is not counted as completed.")
    else:
        task_options = ["None"] + [f"{t.get('Task Name')} · {t['Task ID']}" for t in task_service.list_tasks(user_id)]
        with st.form("start_focus_form"):
            focus_category = st.selectbox("Focus category", ["Study", "Work", "Learning", "Personal", "Reading", "Other"])
            target_minutes = st.number_input("Focus duration (minutes)", min_value=1, max_value=240, value=25, step=5)
            linked_task = st.selectbox("Related task (optional)", task_options)
            start = st.form_submit_button("Start focus session", type="primary")
        if start:
            task_id = linked_task.rsplit(" · ", 1)[1] if linked_task != "None" else ""
            try:
                focus_service.start(user_id, focus_category, target_minutes, task_id)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    st.divider()
    st.subheader("Focus history")
    focus_rows = records_for(store, "FOCUS_SESSIONS", user_id)
    if focus_rows:
        frame = pd.DataFrame(focus_rows)
        frame["Duration"] = pd.to_numeric(frame["Duration"], errors="coerce").fillna(0)
        metric_row([("Sessions", str(len(focus_rows)), None),
                    ("Completed minutes", f"{int(frame.loc[frame['Session Status']=='Completed','Duration'].sum())} min", None),
                    ("Interrupted", str(int((frame["Session Status"]=="Interrupted").sum())), None)])
        st.dataframe(frame.sort_values("Start Time", ascending=False).head(50), use_container_width=True, hide_index=True)
    else:
        empty_state("No focus sessions yet", "Start a short session and link it to a task for context.")


# ---------------------------------- Planner --------------------------------
elif page == "Planner":
    st.title("🗓️ Weekly planner and calendar")
    selected = st.date_input("Choose a date", value=today, key="planner_date")
    week_start_day = settings.get("Week Start Day", "Monday")
    week_start, week_end = weekly_range(selected, week_start_day)
    st.caption(f"Week: {week_start:%d %b} – {week_end:%d %b %Y}")
    weekly = analytics_service.daily_summary_frame(user_id, week_start, week_end)
    if not weekly.empty:
        st.plotly_chart(px.bar(weekly, x="date", y=["planned", "completed"], barmode="group", title="Weekly task plan"), use_container_width=True)
        st.dataframe(weekly, use_container_width=True, hide_index=True)
    else:
        empty_state("Nothing scheduled this week", "Add one-time or recurring tasks in Task management.")
    st.subheader(f"Plan for {selected:%A, %d %B}")
    scheduled = task_service.scheduled_tasks(user_id, selected)
    if scheduled:
        for task in scheduled:
            comp = task_service.completion(user_id, task["Task ID"], selected)
            mark = "✅" if comp and comp.get("Completion Status") == "Completed" else "◻️"
            st.write(f"{mark} {task.get('Task Name')} · {task.get('Priority')} · {task.get('Estimated Duration', 0)} min")
    else:
        st.info("No tasks scheduled for this day.")
    deadlines = [t for t in task_service.list_tasks(user_id) if t.get("Deadline") and selected.isoformat() <= t.get("Deadline", "")[:10] <= (selected + timedelta(days=30)).isoformat()]
    st.subheader("Upcoming deadlines · next 30 days")
    if deadlines:
        st.dataframe(pd.DataFrame([{ "Task":t.get("Task Name"), "Deadline":t.get("Deadline"), "Priority":t.get("Priority"), "Status":t.get("Status")} for t in sorted(deadlines,key=lambda x:x.get("Deadline"))]), use_container_width=True, hide_index=True)
    else:
        st.caption("No deadlines in the next 30 days.")
    st.subheader("Monthly calendar overview")
    year, month = selected.year, selected.month
    cal = pycalendar.Calendar(firstweekday=0 if week_start_day == "Monday" else 6)
    month_rows = []
    for week in cal.monthdatescalendar(year, month):
        row = {"Mon" if week_start_day == "Monday" else "Sun": ""}
        for d in week:
            row[d.strftime("%a")] = f"{d.day}" if d.month == month else ""
        month_rows.append(row)
    st.dataframe(pd.DataFrame(month_rows), use_container_width=True, hide_index=True)


# -------------------------------- Analytics -------------------------------
elif page == "Analytics":
    st.title("📊 Productivity analytics")
    chart_prefs = settings.get("Chart Preferences") or {"default_days":30}
    default_days = min(365, max(7, as_int(chart_prefs.get("default_days"),30)))
    default_start = today - timedelta(days=default_days - 1)
    date_values = st.date_input("Analysis range", value=(default_start, today), key="analytics_range")
    if isinstance(date_values, tuple) and len(date_values) == 2:
        start_date, end_date = date_values
    else:
        start_date, end_date = default_start, today
    if start_date > end_date:
        st.error("Start date must be before end date.")
        st.stop()
    if (end_date - start_date).days > 730:
        st.warning("For clearer performance, analytics are limited to a two-year range.")
        start_date = end_date - timedelta(days=730)
    daily = analytics_service.daily_frame(user_id, start_date, end_date)
    categories = analytics_service.category_frame(user_id, start_date, end_date)
    xp_daily = analytics_service.xp_frame(user_id, start_date, end_date)
    focus_categories = analytics_service.focus_category_frame(user_id, start_date, end_date)
    weights = settings.get("Productivity Weights") or {"tasks":.35,"habits":.2,"focus":.2,"goals":.15,"planning":.1}
    score, components = analytics_service.productivity_score(user_id, start_date, end_date, weights)
    active_days = daily[(daily["planned"] > 0) | (daily["focus_minutes"] > 0)]
    metric_row([("Productivity score", f"{score:.1f}/100", "Weighted, configurable"),
        ("Task completion", f"{daily['completed'].sum()}/{daily['planned'].sum()}", f"{daily['completion_rate'].mean():.1f}% avg" if not daily.empty else None),
        ("XP earned", f"{int(daily['xp'].sum()):,}", f"{len(daily)} days"),
        ("Focus time", f"{int(daily['focus_minutes'].sum())//60}h {int(daily['focus_minutes'].sum())%60}m", None)])
    st.subheader("Daily productivity")
    fig = daily_productivity(daily)
    if fig:
        st.plotly_chart(fig, use_container_width=True)
        st.plotly_chart(simple_line(daily, "date", "completion_rate", "Daily completion rate", "%"), use_container_width=True)
    else:
        empty_state("Not enough records", "Complete tasks and focus sessions to populate charts.")
    st.subheader("Weekly comparison")
    if not daily.empty:
        temp = daily.copy()
        temp["weekday"] = temp["date"].dt.day_name()
        order = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
        weekly = temp.groupby("weekday", as_index=False).agg(completed=("completed","sum"), xp=("xp","sum"), focus_minutes=("focus_minutes","sum"))
        weekly["weekday"] = pd.Categorical(weekly["weekday"], categories=order, ordered=True)
        weekly = weekly.sort_values("weekday")
        st.plotly_chart(px.bar(weekly, x="weekday", y=["completed","xp","focus_minutes"], barmode="group", title="Weekday tasks, XP and focus minutes"), use_container_width=True)
        current_start = end_date - timedelta(days=6)
        previous_start = current_start - timedelta(days=7)
        current_frame = analytics_service.daily_frame(user_id, current_start, end_date)
        previous_frame = analytics_service.daily_frame(user_id, previous_start, current_start - timedelta(days=1))
        cur_rate = current_frame["completion_rate"].mean() if not current_frame.empty else 0
        prev_rate = previous_frame["completion_rate"].mean() if not previous_frame.empty else 0
        metric_row([("Last 7-day rate", f"{cur_rate:.1f}%", f"{cur_rate-prev_rate:+.1f} pp vs previous week"),
                    ("Last 7-day XP", str(int(current_frame["xp"].sum())) if not current_frame.empty else "0", None),
                    ("Last 7-day focus", f"{int(current_frame['focus_minutes'].sum())} min" if not current_frame.empty else "0 min", None)])
    st.subheader("Monthly trends")
    if not daily.empty:
        monthly = daily.assign(month=daily["date"].dt.to_period("M").astype(str)).groupby("month", as_index=False).agg(completed=("completed","sum"), xp=("xp","sum"), focus_minutes=("focus_minutes","sum"), completion_rate=("completion_rate","mean"))
        st.plotly_chart(px.bar(monthly, x="month", y=["completed","xp"], barmode="group", title="Monthly task completions and XP"), use_container_width=True)
        st.plotly_chart(simple_line(monthly, "month", "focus_minutes", "Monthly focus time", "Minutes"), use_container_width=True)
    st.subheader("Yearly overview · 12-month view")
    year_start = end_date.replace(month=1, day=1)
    yearly = analytics_service.daily_frame(user_id, year_start, end_date)
    if not yearly.empty:
        yearly = yearly.assign(month=yearly["date"].dt.strftime("%b")).groupby("month", as_index=False).agg(completed=("completed","sum"), xp=("xp","sum"), focus_minutes=("focus_minutes","sum"), habits=("habits_completed","sum"))
        month_order = [date(end_date.year,m,1).strftime("%b") for m in range(1,13)]
        yearly["month"] = pd.Categorical(yearly["month"], month_order, ordered=True)
        yearly = yearly.sort_values("month")
        st.plotly_chart(px.line(yearly, x="month", y="completed", markers=True, title="Yearly task completion trend"), use_container_width=True)
        st.plotly_chart(px.bar(yearly, x="month", y=["xp","focus_minutes"], barmode="group", title="Yearly XP and focus trends"), use_container_width=True)
        st.plotly_chart(px.line(yearly, x="month", y="habits", markers=True, title="Yearly completed habit logs"), use_container_width=True)
    st.subheader("Category distribution")
    category_fig = donut(categories, "category", "completed", "Completed tasks by category")
    if category_fig:
        st.plotly_chart(category_fig, use_container_width=True)
    else:
        st.caption("No completed tasks in the selected range.")
    st.subheader("Habit heatmap")
    habits = habit_service.list_habits(user_id, active_only=False)
    logs = records_for(store, "HABIT_LOGS", user_id)
    heat = habit_heatmap(logs, habits, start_date, end_date)
    if heat:
        st.plotly_chart(heat, use_container_width=True)
    else:
        st.caption("Log habits to see daily consistency by habit.")
    st.subheader("XP progression")
    if not xp_daily.empty:
        st.plotly_chart(simple_line(xp_daily, "date", "total_xp", "Cumulative XP progression", "XP"), use_container_width=True)
        st.plotly_chart(simple_bar(xp_daily, "date", "xp_earned", "XP earned per day"), use_container_width=True)
    st.subheader("Focus analytics")
    if not daily.empty:
        st.plotly_chart(simple_line(daily, "date", "focus_minutes", "Daily focus minutes", "Minutes"), use_container_width=True)
    focus_fig = donut(focus_categories, "category", "minutes", "Focus time by category")
    if focus_fig:
        st.plotly_chart(focus_fig, use_container_width=True)
    st.subheader("Goal progress")
    goals = goal_service.list_goals(user_id)
    if goals:
        goal_frame = pd.DataFrame([{ "goal":g.get("Goal Name"), "progress":as_float(g.get("Progress")), "target":as_float(g.get("Target Value")), "current":as_float(g.get("Current Value")), "status":g.get("Status")} for g in goals])
        st.plotly_chart(px.bar(goal_frame, x="goal", y="progress", color="status", title="Goal progress (%)", range_y=[0,100]), use_container_width=True)
        goal_history = analytics_service.goal_progress_frame(user_id, start_date, end_date)
        if not goal_history.empty:
            st.plotly_chart(px.line(goal_history.sort_values("date"), x="date", y="progress", color="goal", markers=True, title="Goal progress timeline"), use_container_width=True)
            st.plotly_chart(px.bar(goal_frame, x="goal", y=["current","target"], barmode="group", title="Goal target vs actual"), use_container_width=True)
    st.subheader("Productivity score breakdown")
    st.write("Formula = weighted average of task completion, habit completion, focus-target attainment, average goal progress, and days with at least one planned task.")
    st.dataframe(pd.DataFrame([{"Component":k.title(),"Score":v,"Weight":as_float(weights.get(k,0))} for k,v in components.items()]), use_container_width=True, hide_index=True)
    insights = analytics_service.insights(daily, categories, user_id)
    st.subheader("Personal insights")
    if insights:
        for insight in insights:
            st.write(f"• {insight}")
    else:
        st.caption("Insights will appear when there is enough recorded activity. No values are guessed for empty periods.")


# ---------------------------------- Reports --------------------------------
elif page == "Reports":
    st.title("📄 Reports and daily review")
    report_day = st.date_input("Review date", value=today, key="daily_review_date")
    # Daily review consumes the compact summary row. TASKS is used only to
    # calculate today's planned count when it has not yet been stored in summary.
    summary_id = stable_id("daily-summary", report_day.isoformat())
    daily_summary = store.get("DAILY_SUMMARIES", {"Summary ID": summary_id}) or {}
    planned = as_int(daily_summary.get("Planned Tasks"))
    if planned <= 0:
        planned = len(task_service.scheduled_tasks(user_id, report_day))
    completed = as_int(daily_summary.get("Completed Tasks"))
    rate = completion_rate(completed, planned)
    xp_total = as_int(daily_summary.get("XP Earned"))
    focus_total = as_int(daily_summary.get("Focus Minutes"))
    habits_completed = as_int(daily_summary.get("Habits Completed"))
    metric_row([("Tasks", f"{completed}/{planned}", f"{rate:.0f}% completion"), ("XP earned", str(xp_total), None),
                ("Focus", f"{focus_total} min", None), ("Habits done", str(habits_completed), None)])
    existing_review = store.get("DAILY_REVIEWS", {"Review ID":stable_id("daily-review",user_id,report_day.isoformat())}) or {}
    with st.form("daily_review_form"):
        st.subheader("Official daily review")
        mood = st.selectbox("Mood", ["🙂 Good", "😄 Great", "😐 Neutral", "😟 Low", "😴 Tired"], index=["🙂 Good","😄 Great","😐 Neutral","😟 Low","😴 Tired"].index(existing_review.get("Mood")) if existing_review.get("Mood") in ["🙂 Good","😄 Great","😐 Neutral","😟 Low","😴 Tired"] else 0)
        reflection = st.text_area("Daily reflection", value=existing_review.get("Daily Reflection", ""), max_chars=2000)
        tomorrow_plan = st.text_area("Tomorrow's plan", value=existing_review.get("Tomorrow Plan", ""), max_chars=2000)
        save_review = st.form_submit_button("Save / update today's review", type="primary")
    if save_review:
        review_id = stable_id("daily-review", user_id, report_day.isoformat())
        store.upsert("DAILY_REVIEWS", {"Review ID":review_id,"User ID":user_id,"Date":report_day.isoformat(),
            "Completed Tasks":completed,"Planned Tasks":planned,"Completion Rate":rate,"XP Earned":xp_total,
            "Mood":mood,"Daily Reflection":reflection,"Tomorrow Plan":tomorrow_plan,"Focus Minutes":focus_total,
            "Habit Completion Rate":0,"Habits Completed":habits_completed})
        refresh_after("Daily review saved. Only one review record is kept per date.")
    st.divider()
    st.subheader("Weekly and monthly summaries")
    start_week, end_week = weekly_range(report_day, settings.get("Week Start Day","Monday"))
    week_df = analytics_service.daily_summary_frame(user_id, start_week, end_week)
    month_start = report_day.replace(day=1)
    month_df = analytics_service.daily_summary_frame(user_id, month_start, report_day)
    metric_row([("Weekly tasks", f"{int(week_df['completed'].sum())}/{int(week_df['planned'].sum())}" if not week_df.empty else "0/0", None),
                ("Weekly focus", f"{int(week_df['focus_minutes'].sum())} min" if not week_df.empty else "0 min", None),
                ("Monthly tasks", f"{int(month_df['completed'].sum())}/{int(month_df['planned'].sum())}" if not month_df.empty else "0/0", None),
                ("Monthly XP", str(int(month_df['xp'].sum())) if not month_df.empty else "0", None)])
    st.subheader("Exports and backups")
    st.caption("Exports read their required worksheets only after you request that export.")
    col1, col2, col3 = st.columns(3)
    if col1.button("Prepare task CSV"):
        st.session_state["lg_task_csv"] = report_service.csv_bytes(records_for(store, "TASK_COMPLETIONS", user_id))
    if col2.button("Prepare Excel workbook"):
        with st.spinner("Reading export worksheets..."):
            st.session_state["lg_excel_export"] = report_service.excel_bytes(user_id)
    if col3.button("Prepare JSON backup"):
        with st.spinner("Preparing backup..."):
            st.session_state["lg_json_export"] = report_service.json_bytes(user_id)
    if st.session_state.get("lg_task_csv"):
        st.download_button("Download task history CSV", st.session_state["lg_task_csv"], file_name="life_game_task_history.csv", mime="text/csv")
    if st.session_state.get("lg_excel_export"):
        st.download_button("Download Excel workbook", st.session_state["lg_excel_export"], file_name="life_game_report.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if st.session_state.get("lg_json_export"):
        st.download_button("Download JSON backup", st.session_state["lg_json_export"], file_name="life_game_backup.json", mime="application/json")
    st.caption("This is a single-owner backup. Keep exported files private.")
    with st.expander("Restore / merge a previous JSON backup"):
        backup_file = st.file_uploader("Choose a LIFE GAME V3 JSON backup", type=["json"], key="restore_backup_file")
        restore_confirm = st.checkbox("I understand this merges records into my account and may update records with matching IDs.", key="restore_backup_ack")
        if st.button("Restore backup", disabled=not (backup_file and restore_confirm)):
            try:
                payload = json.loads(backup_file.getvalue().decode("utf-8"))
                result = report_service.restore_merge(user_id, payload)
                st.success("Backup merged successfully. Existing data not present in the backup was left untouched.")
                st.json(result)
            except Exception as exc:
                st.error(f"Restore failed: {exc}")


# ------------------------------- Water & Mood -----------------------------
elif page == "Water & Mood":
    st.title("💧 Water and mood tracking")
    day = st.date_input("Tracking date", value=today, key="water_mood_day")
    water_id = stable_id("water", user_id, day.isoformat())
    water_record = store.get("WATER_TRACKER", {"Water Record ID":water_id}) or {"Target":8,"Total Intake":0}
    water_a, water_b = st.columns(2)
    with water_a:
        st.subheader("Water intake")
        target = st.number_input("Daily target (glasses / units)", min_value=1, max_value=30, value=as_int(water_record.get("Target"),8))
        intake = st.number_input("Total intake", min_value=0, max_value=100, value=as_int(water_record.get("Total Intake")), step=1)
        if st.button("Save water record"):
            store.upsert("WATER_TRACKER", {"Water Record ID":water_id,"User ID":user_id,"Date":day.isoformat(),"Target":target,"Total Intake":intake,"Progress":round(min(100,intake/target*100),1)})
            refresh_after("Water intake saved.")
        st.progress(min(1.0, intake/max(1,target)), text=f"{intake}/{target}")
    with water_b:
        st.subheader("Daily mood")
        mood_id = stable_id("mood", user_id, day.isoformat())
        mood_old = store.get("MOOD_LOGS", {"Mood Log ID":mood_id}) or {}
        mood_value = st.selectbox("Mood", ["😄 Great", "🙂 Good", "😐 Neutral", "😟 Low", "😴 Tired"], index=["😄 Great","🙂 Good","😐 Neutral","😟 Low","😴 Tired"].index(mood_old.get("Mood")) if mood_old.get("Mood") in ["😄 Great","🙂 Good","😐 Neutral","😟 Low","😴 Tired"] else 1)
        energy = st.slider("Energy level", 1, 10, as_int(mood_old.get("Energy Level"),5))
        mood_notes = st.text_area("Notes", value=mood_old.get("Notes", ""), key="mood_notes")
        if st.button("Save mood"):
            store.upsert("MOOD_LOGS", {"Mood Log ID":mood_id,"User ID":user_id,"Date":day.isoformat(),"Mood":mood_value,"Energy Level":energy,"Notes":mood_notes})
            refresh_after("Mood record saved.")
    water_rows = records_for(store,"WATER_TRACKER",user_id)
    if water_rows:
        water_frame = pd.DataFrame(water_rows)
        water_frame["Total Intake"] = pd.to_numeric(water_frame["Total Intake"], errors="coerce").fillna(0)
        st.plotly_chart(px.bar(water_frame.sort_values("Date").tail(30), x="Date", y="Total Intake", title="Water intake history"), use_container_width=True)


# ---------------------------------- Budget ---------------------------------
elif page == "Budget":
    st.title("💳 Budget tracker")
    budget = records_for(store,"BUDGET_TRACKER",user_id)
    income = sum(as_float(r.get("Amount")) for r in budget if r.get("Type") == "Income")
    expense = sum(as_float(r.get("Amount")) for r in budget if r.get("Type") == "Expense")
    metric_row([("Total income", f"₹{income:,.2f}", None), ("Total expenses", f"₹{expense:,.2f}", None), ("Balance", f"₹{income-expense:,.2f}", None)])
    with st.form("budget_form", clear_on_submit=True):
        ba, bb, bc = st.columns(3)
        btype = ba.selectbox("Type", ["Income", "Expense"])
        bamount = bb.number_input("Amount", min_value=0.01, value=100.0, step=50.0)
        bcategory = bc.text_input("Category", value="General")
        bdescription = st.text_input("Description")
        bdate = st.date_input("Date", value=today)
        bsubmit = st.form_submit_button("Add transaction", type="primary")
    if bsubmit:
        store.upsert("BUDGET_TRACKER", {"Transaction ID":new_id(),"User ID":user_id,"Date":bdate.isoformat(),"Type":btype,"Category":bcategory,"Amount":bamount,"Description":bdescription[:500]})
        refresh_after("Budget transaction added.")
    if budget:
        frame = pd.DataFrame(budget)
        frame["Amount"] = pd.to_numeric(frame["Amount"], errors="coerce").fillna(0)
        st.plotly_chart(px.pie(frame, names="Type", values="Amount", hole=.5, title="Income vs expenses"), use_container_width=True)
        st.dataframe(frame.sort_values("Date",ascending=False), use_container_width=True, hide_index=True)
        with st.expander("Delete a budget transaction"):
            ids = {f"{r.get('Date')} · {r.get('Type')} · ₹{r.get('Amount')} · {r.get('Description','')} · {r.get('Transaction ID')}":r for r in budget}
            chosen_tx = st.selectbox("Transaction", list(ids))
            confirm_delete = st.checkbox("Confirm transaction deletion", key="budget_delete_confirm")
            if st.button("Delete transaction", disabled=not confirm_delete):
                store.delete("BUDGET_TRACKER", {"Transaction ID":ids[chosen_tx]["Transaction ID"],"User ID":user_id})
                refresh_after("Budget transaction deleted.")


# -------------------------------- Life Wheel -------------------------------
elif page == "Life Wheel":
    st.title("🧭 Life balance wheel")
    areas = ["Health", "Learning", "Work", "Finance", "Relationships", "Personal growth", "Rest", "Environment"]
    old_rows = records_for(store,"LIFE_WHEEL",user_id)
    old_map = {r.get("Area"):as_int(r.get("Score"),5) for r in old_rows if r.get("Date") == today_str}
    st.caption("Rate each life area from 1 to 10. These are private self-reflections, not performance grades.")
    selected_scores = {}
    for area in areas:
        selected_scores[area] = st.slider(area, 1, 10, min(10,max(1,old_map.get(area,5))), key=f"wheel_{area}")
    if st.button("Save life wheel review", type="primary"):
        for area, score_value in selected_scores.items():
            store.upsert("LIFE_WHEEL", {"Record ID":stable_id("life-wheel",user_id,today_str,area),"User ID":user_id,"Date":today_str,"Area":area,"Score":score_value,"Notes":""})
        refresh_after("Life wheel saved.")
    fig = px.line_polar(pd.DataFrame([{"Area":k,"Score":v} for k,v in selected_scores.items()]), r="Score", theta="Area", line_close=True, range_r=[0,10], title="Current life balance")
    st.plotly_chart(fig, use_container_width=True)


# ---------------------------------- Profile --------------------------------
elif page == "Profile":
    st.title("👤 Profile")
    profile = user_service.get_profile(user_id, user)  # PROFILE is read only when this page is opened.
    st.write(f"Owner account: **{user.get('Username')}**")
    with st.form("profile_form"):
        display_name = st.text_input("Display name", value=profile.get("Display Name", user.get("Display Name", "")))
        email = st.text_input("Email", value=profile.get("Email", user.get("Email", "")))
        avatar = st.text_input("Avatar emoji", value=profile.get("Avatar", user.get("Avatar", "🙂")), max_chars=12)
        timezone = st.text_input("Timezone", value=profile.get("Timezone", user_timezone), help="IANA name such as Asia/Kolkata")
        profile_submit = st.form_submit_button("Save profile")
    if profile_submit:
        try:
            updated = user_service.update_profile(user_id, display_name, email, avatar, timezone)
            st.session_state["lg_user"] = {**user, **updated}
            refresh_after("Profile updated. Only the PROFILE worksheet was updated.")
        except Exception as exc:
            st.error(str(exc))
    st.divider()
    with st.form("password_change_form"):
        st.subheader("Change password")
        current_password = st.text_input("Current password", type="password")
        new_password = st.text_input("New password (10+ characters)", type="password")
        confirm_password = st.text_input("Confirm new password", type="password")
        password_submit = st.form_submit_button("Change password")
    if password_submit:
        if new_password != confirm_password:
            st.error("New passwords do not match.")
        else:
            try:
                user_service.change_password(user_id, current_password, new_password)
                st.success("Password updated. You can continue using this session.")
            except Exception as exc:
                st.error(str(exc))
    st.caption("Profile details are stored in the PROFILE worksheet. XP and achievement history remain in their own worksheets.")

# -------------------------------- Settings ---------------------------------
elif page == "Settings":
    st.title("⚙️ Settings and personalization")
    with st.form("settings_form"):
        theme = st.selectbox("Theme", ["Dark", "Light"], index=0 if settings.get("Theme") == "Dark" else 1)
        saved_accent = settings.get("Accent Color", "#5b7cfa")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(saved_accent or "")):
            saved_accent = "#5b7cfa"
        accent_color = st.color_picker("Accent color", value=saved_accent)
        enabled_modules = st.multiselect("Enabled modules", MODULES, default=[m for m in settings.get("Enabled Modules", MODULES) if m in MODULES])
        dashboard_widgets = st.multiselect("Dashboard widgets", ["Today's tasks", "Level progression", "Active goals", "Last 7 days", "Streak", "Focus time"], default=settings.get("Dashboard Layout") or ["Today's tasks","Level progression","Active goals","Last 7 days"])
        week_start = st.selectbox("Week starts on", ["Monday", "Sunday"], index=0 if settings.get("Week Start Day") == "Monday" else 1)
        timezone_setting = st.text_input("Timezone", value=settings.get("Timezone", user_timezone))
        date_format = st.selectbox("Date format", ["YYYY-MM-DD", "DD-MM-YYYY", "DD MMM YYYY"], index=["YYYY-MM-DD","DD-MM-YYYY","DD MMM YYYY"].index(settings.get("Date Format", "YYYY-MM-DD")) if settings.get("Date Format") in ["YYYY-MM-DD","DD-MM-YYYY","DD MMM YYYY"] else 0)
        xp_multiplier = st.number_input("XP multiplier", min_value=0.1, max_value=5.0, value=min(5.0,max(.1,as_float(settings.get("XP Multiplier"),1.0))), step=.1)
        xpa, xpb, xpc, xpd = st.columns(4)
        xp_easy = xpa.number_input("Easy XP", min_value=0, max_value=1000, value=as_int(settings.get("XP Easy"),10))
        xp_medium = xpb.number_input("Medium XP", min_value=0, max_value=2000, value=as_int(settings.get("XP Medium"),25))
        xp_hard = xpc.number_input("Hard XP", min_value=0, max_value=5000, value=as_int(settings.get("XP Hard"),50))
        xp_goal = xpd.number_input("Goal milestone XP", min_value=0, max_value=10000, value=as_int(settings.get("XP Goal Milestone"),100))
        st.markdown("**Level progression formula**")
        level_base = st.number_input("Base XP per level unit", min_value=10, max_value=10000, value=as_int(settings.get("Level Base XP"),100), step=10)
        curve_options = {"Linear":1,"Quadratic":2,"Cubic":3}
        curve_name = {v:k for k,v in curve_options.items()}.get(as_int(settings.get("Level Curve"),2), "Quadratic")
        level_curve_name = st.selectbox("Level curve", list(curve_options), index=list(curve_options).index(curve_name))
        level_cap = st.number_input("Maximum level", min_value=2, max_value=500, value=min(500,max(2,as_int(settings.get("Level Cap"),100))))
        st.markdown("**New task defaults**")
        task_defaults = settings.get("Task Defaults") or {}
        default_category = st.text_input("Default task category", value=task_defaults.get("Category", "Personal"))
        default_priority = st.selectbox("Default priority", ["Low","Medium","High","Urgent"], index=["Low","Medium","High","Urgent"].index(task_defaults.get("Priority", "Medium")) if task_defaults.get("Priority") in ["Low","Medium","High","Urgent"] else 1)
        default_difficulty = st.selectbox("Default difficulty", ["Easy","Medium","Hard"], index=["Easy","Medium","Hard"].index(task_defaults.get("Difficulty", "Medium")) if task_defaults.get("Difficulty") in ["Easy","Medium","Hard"] else 1)
        default_xp = st.number_input("Default task XP", min_value=0, max_value=10000, value=as_int(task_defaults.get("XP Reward"),25))
        default_duration = st.number_input("Default estimated duration (minutes)", min_value=0, max_value=1440, value=as_int(task_defaults.get("Estimated Duration"),25))
        repeat_defaults = ["One-time","Daily","Weekly","Selected weekdays","Monthly","Custom interval","Deadline-based"]
        default_repeat = st.selectbox("Default repeat schedule", repeat_defaults, index=repeat_defaults.index(task_defaults.get("Repeat Type", "One-time")) if task_defaults.get("Repeat Type") in repeat_defaults else 0)
        st.markdown("**In-app deadline reminders**")
        reminder_prefs = settings.get("Reminder Preferences") or {"enabled":True,"days_before":3}
        reminders_enabled = st.checkbox("Enable deadline reminders", value=bool(reminder_prefs.get("enabled", True)))
        reminder_days = st.number_input("Days before deadline to notify", min_value=0, max_value=30, value=min(30,max(0,as_int(reminder_prefs.get("days_before"),3))))
        chart_prefs = settings.get("Chart Preferences") or {"default_days":30}
        chart_default_days = st.selectbox("Default analytics range", [7,30,90,180,365], index=[7,30,90,180,365].index(as_int(chart_prefs.get("default_days"),30)) if as_int(chart_prefs.get("default_days"),30) in [7,30,90,180,365] else 1)
        focus_target = st.number_input("Daily focus target (minutes)", min_value=1, max_value=1440, value=as_int(settings.get("Daily Focus Target"),60))
        daily_task_target = st.number_input("Daily task target", min_value=1, max_value=100, value=as_int(settings.get("Daily Task Target"),5))
        weekly_challenge_target = st.number_input("Weekly challenge · completed tasks", min_value=1, max_value=200, value=as_int(settings.get("Weekly Challenge Task Target"),10))
        monthly_challenge_target = st.number_input("Monthly challenge · focus minutes", min_value=1, max_value=10000, value=as_int(settings.get("Monthly Challenge Focus Target"),600))
        st.markdown("**Productivity score weights**")
        weights = settings.get("Productivity Weights") or {"tasks":.35,"habits":.2,"focus":.2,"goals":.15,"planning":.1}
        wa, wb, wc, wd, we = st.columns(5)
        w_tasks = wa.number_input("Tasks", min_value=0.0, max_value=1.0, value=as_float(weights.get("tasks"),.35), step=.05)
        w_habits = wb.number_input("Habits", min_value=0.0, max_value=1.0, value=as_float(weights.get("habits"),.2), step=.05)
        w_focus = wc.number_input("Focus", min_value=0.0, max_value=1.0, value=as_float(weights.get("focus"),.2), step=.05)
        w_goals = wd.number_input("Goals", min_value=0.0, max_value=1.0, value=as_float(weights.get("goals"),.15), step=.05)
        w_planning = we.number_input("Planning", min_value=0.0, max_value=1.0, value=as_float(weights.get("planning"),.1), step=.05)
        save_settings = st.form_submit_button("Save preferences", type="primary")
    if save_settings:
        try:
            settings_service.save(user_id, {"Theme":theme,"Accent Color":accent_color,"Enabled Modules":enabled_modules,"Dashboard Layout":dashboard_widgets,
                "Week Start Day":week_start,"Timezone":timezone_setting,"Date Format":date_format,"XP Multiplier":xp_multiplier,
                "XP Easy":xp_easy,"XP Medium":xp_medium,"XP Hard":xp_hard,"XP Goal Milestone":xp_goal,
                "Daily Focus Target":focus_target,"Daily Task Target":daily_task_target,
                "Weekly Challenge Task Target":weekly_challenge_target,"Monthly Challenge Focus Target":monthly_challenge_target,
                "Productivity Weights":{"tasks":w_tasks,"habits":w_habits,"focus":w_focus,"goals":w_goals,"planning":w_planning},
                "Level Base XP":level_base,"Level Curve":curve_options[level_curve_name],"Level Cap":level_cap,
                "Task Defaults":{"Category":default_category or "Personal","Priority":default_priority,"Difficulty":default_difficulty,
                    "XP Reward":default_xp,"Estimated Duration":default_duration,"Repeat Type":default_repeat},
                "Reminder Preferences":{"enabled":reminders_enabled,"days_before":reminder_days},
                "Chart Preferences":{"default_days":chart_default_days}})
            st.session_state["lg_user"] = {**user, "Timezone": timezone_setting}
            refresh_after("Settings saved. Only the SETTINGS worksheet was updated.")
        except Exception as exc:
            st.error(str(exc))
    st.caption("Disabled modules are hidden from navigation; their historical data remains stored.")
    st.caption("Single-owner mode: this application supports one private account. Team and multi-user management are disabled.")


# ------------------------ Google Sheets Data Control ----------------------
elif page == "Google Sheets Data Control":
    from config import SHEETS
    st.title("🗄️ Google Sheets Data Control")
    st.caption("Single-owner storage · worksheet-specific reads · cached navigation · explicit refresh controls")
    status = store.api_status() if hasattr(store, "api_status") else store.status()
    if status.get("connected"):
        st.success(f"Connected: {status.get('spreadsheet', status.get('backend', 'storage'))}")
    else:
        st.error(status.get("error", "Storage connection is unavailable."))
    usage = status.get("usage", {})
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("API reads", usage.get("read_requests", 0))
    m2.metric("API writes", usage.get("write_requests", 0))
    m3.metric("Batch requests", usage.get("batch_requests", 0))
    m4.metric("Cache hits", usage.get("cache_hits", 0))
    m5, m6, m7 = st.columns(3)
    m5.metric("Cache misses", usage.get("cache_misses", 0))
    m6.metric("Estimated requests today", usage.get("daily_estimated_requests", 0))
    m7.metric("API errors", usage.get("api_errors", 0))
    st.caption(f"Last successful read: {status.get('last_read_at') or 'Not yet'} · Last successful write: {status.get('last_write_at') or 'Not yet'} · Cache TTL: {status.get('cache_ttl_seconds', 0)} sec")
    st.write("**Cached worksheets:** " + (", ".join(status.get("cached_sheets", [])) or "None loaded yet"))
    selected_sheet = st.selectbox("Select worksheet", list(SHEETS))
    read_col, sync_col, refresh_col = st.columns(3)
    with read_col:
        if st.button("READ GOOGLE SHEETS", type="primary", use_container_width=True):
            try:
                with st.spinner(f"Reading only {selected_sheet}..."):
                    rows = store.refresh_sheet(selected_sheet)
                st.session_state["lg_last_manual_read"] = {"sheet": selected_sheet, "time": datetime.now().isoformat(timespec="seconds"), "rows": len(rows)}
                st.success(f"Read {len(rows)} records from {selected_sheet} only.")
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            except Exception as exc:
                st.error(f"Read failed: {exc}")
    with sync_col:
        if st.button("SYNC CHANGES", use_container_width=True):
            result = store.sync_pending() if hasattr(store, "sync_pending") else {"pending": 0, "message": "Writes are immediate."}
            st.info(result.get("message", "Sync complete."))
    with refresh_col:
        if st.button("REFRESH SELECTED SHEET", use_container_width=True):
            try:
                rows = store.refresh_sheet(selected_sheet)
                st.success(f"{selected_sheet} refreshed successfully · {len(rows)} records.")
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            except Exception as exc:
                st.error(f"Refresh failed: {exc}")
    st.divider()
    full_ack = st.checkbox("I understand that FULL REFRESH reads every configured worksheet and uses more API requests.")
    if st.button("REFRESH ALL DATA", disabled=not full_ack):
        try:
            with st.spinner("Refreshing all configured worksheets..."):
                result = store.refresh_all()
            st.success("Full refresh complete. Each worksheet was read once.")
            st.json(result)
        except Exception as exc:
            st.error(f"Full refresh failed: {exc}")
    st.divider()
    st.subheader("Backup data")
    if st.button("Prepare JSON backup", use_container_width=True):
        try:
            backup_bytes = report_service.json_bytes(user_id)
            st.session_state["lg_backup_json"] = backup_bytes
            st.success("Backup prepared. Download it below.")
        except Exception as exc:
            st.error(f"Backup failed: {exc}")
    if st.session_state.get("lg_backup_json"):
        st.download_button("Download LIFE GAME backup", data=st.session_state["lg_backup_json"],
                           file_name=f"life_game_backup_{today_str}.json", mime="application/json")
    st.divider()
    st.subheader("API requests by module")
    by_module = usage.get("by_module", {})
    if by_module:
        st.dataframe(pd.DataFrame([{"Module": k, **v} for k, v in sorted(by_module.items())]), use_container_width=True, hide_index=True)
    else:
        st.caption("No Google Sheets API requests have been counted in this app session yet.")
    st.caption("Google Sheets writes are immediate, not queued. A successful message appears only after the corresponding write returns. Cross-worksheet writes are not atomic.")

# ------------------------------ Setup & Maintenance ----------------------
elif page == "Setup & Maintenance":
    st.title("🔒 Single-owner setup and maintenance")
    st.caption("Single-owner maintenance area. Run schema checks and history rebuilds only when needed.")
    status = store.status()
    if status.get("connected"):
        st.success(f"Storage connected: {status.get('backend')} · {status.get('spreadsheet', status.get('path',''))}")
    else:
        st.error(f"Storage check failed: {status.get('error')}")
    st.write(f"Schema worksheets: {len(__import__('config').SHEETS)}")
    if st.button("Validate / create missing Sheets tabs and columns"):
        try:
            result = store.ensure_schema()
            st.json(result)
            if result.get("errors"):
                st.error("Schema setup completed with errors; review the report.")
            else:
                st.success("Schema validation complete. Existing data was not deleted.")
        except Exception as exc:
            st.error(str(exc))
    st.divider()
    st.subheader("Dashboard summary maintenance")
    st.caption("Rebuild summaries is an explicit historical scan. It reads analytics worksheets on demand, then writes compact daily summaries for fast dashboard loading.")
    summary_start = st.date_input("Summary start date", value=today - timedelta(days=90), key="summary_rebuild_start")
    summary_end = st.date_input("Summary end date", value=today, key="summary_rebuild_end")
    summary_ack = st.checkbox("I understand this action reads historical task, completion, XP, focus and habit records.")
    if st.button("Rebuild daily summaries", disabled=(not summary_ack or summary_start > summary_end)):
        try:
            frame = analytics_service.daily_frame(user_id, summary_start, summary_end)
            summary_rows = []
            from utils.ids import stable_id as _summary_id
            for record in frame.to_dict("records"):
                day_key = pd.Timestamp(record["date"]).date().isoformat()
                summary_rows.append({"Summary ID": _summary_id("daily-summary", day_key), "Date": day_key,
                    "Planned Tasks": int(record["planned"]), "Completed Tasks": int(record["completed"]),
                    "Completion Rate": float(record["completion_rate"]), "XP Earned": int(record["xp"]),
                    "Focus Minutes": int(record["focus_minutes"]), "Habits Completed": int(record["habits_completed"]),
                    "Updated At": now_iso()})
            store.upsert_many("DAILY_SUMMARIES", summary_rows)
            st.success(f"Created or updated {len(summary_rows)} daily summary records.")
        except Exception as exc:
            st.error(f"Summary rebuild failed: {exc}")
    st.divider()
    st.subheader("Legacy data migration")
    st.caption("Do not upload your personal data.json file to GitHub. Choose it here after deployment; the file is processed temporarily and removed after import.")
    legacy_upload = st.file_uploader("Select your original data.json", type=["json"], key="legacy_data_upload")
    confirm_migration = st.checkbox("I understand this imports my old personal data into this spreadsheet.")
    if st.button("Migrate selected legacy data", disabled=not (legacy_upload and confirm_migration)):
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(prefix="life_game_legacy_", suffix=".json", delete=False) as handle:
                handle.write(legacy_upload.getvalue())
                temporary_path = Path(handle.name)
            result = MigrationService(store).migrate(temporary_path, user)
            st.success("Legacy migration finished. The uploaded temporary file was removed.")
            st.json(result)
        except Exception as exc:
            st.error(f"Migration failed: {exc}")
        finally:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)
    st.divider()
    st.subheader("Duplicate ID check")
    if st.button("Scan worksheet identifiers"):
        from config import SHEETS, KEY_COLUMNS
        report = {}
        for sheet, key_columns in KEY_COLUMNS.items():
            rows = store.list_records(sheet)
            keys = [tuple(str(r.get(k,"")) for k in key_columns) for r in rows]
            duplicates = sorted({k for k in keys if keys.count(k) > 1 and all(k)})
            report[sheet] = {"records":len(rows),"duplicates":len(duplicates)}
        st.json(report)
        st.caption("This is a diagnostic only. Duplicate records are not deleted automatically.")
    st.divider()
    st.subheader("Recent audit activity")
    audit = records_for(store,"AUDIT_LOG",user_id)
    if audit:
        st.dataframe(pd.DataFrame(audit).sort_values("Timestamp",ascending=False).head(50), use_container_width=True, hide_index=True)
    else:
        st.caption("No audit events recorded yet.")

else:
    st.title(page)
    st.info("This module is not available for the current account or is disabled in Settings.")

st.caption("LIFE GAME V3 · Keep progress measurable, flexible, and kind to yourself. Missed days do not reduce XP.")
