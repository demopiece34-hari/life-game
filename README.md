# LIFE GAME V3 — Productivity & Gamification

A modular Streamlit productivity app built from the uploaded LIFE GAME source project. The active application uses Google Sheets as its default persistent backend, with user-scoped tasks, habits, goals, focus sessions, XP, achievements, planning, analytics, daily reviews, exports, water/mood logs, budgeting, and a life-balance wheel.

**Version:** 3.0.0  
**Primary entry point:** `app.py`  
**Python:** 3.10+ (Python 3.11 recommended)

## What changed from the uploaded project

The original archive contained a primary `app.py`, a second experimental `Demo` application, and `data.json`. The primary app wrote to one local JSON file and contained a hardcoded fallback login. LIFE GAME V3 replaces that runtime storage and login path with a Google Sheets service layer and password hashes. Useful history is migrated explicitly; the old `data.json` is not deleted or modified.

The experimental script has been moved to `archive/experimental_demo.py` so it is no longer mistaken for a second active app. Punishment missions, strict-control penalties, CAPTCHA gates, locked-day final submission, and the old spendable shop mechanic are not active in V3. Their historic JSON content remains in the original file. The previous points balance is preserved as `USER_STATS.Legacy Points Balance`; old badges are imported as zero-reward legacy achievements.

## Features

- **Dashboard:** today's schedule, progress, level/XP, streaks, focus metrics, active goals, and configurable visible widgets.
- **Tasks:** create, edit, search, filter, duplicate, archive/restore, safe delete, templates, subtasks, custom categories, priorities, difficulty, duration, deadlines, goal links, recurring daily/weekly/weekday/monthly/custom-interval schedules, and per-date completion/skip records.
- **Habits:** custom targets/frequency, daily logs, history, streak/consistency views, and an activity heatmap.
- **Goals:** time horizons, target/current values, deadlines, priority, task-linked progress, milestones, and progress history.
- **Gamification:** centralized XP ledger, configurable base rewards, XP multiplier, linear/quadratic/cubic level curve and level cap, achievements, streaks, personal records, weekly task challenge, and monthly focus-minute challenge.
- **Focus:** Pomodoro-style/custom-duration sessions, pause/resume, task/category links, persisted elapsed time across reloads, interrupted-session handling, session history, and XP for qualifying completed sessions.
- **Planner:** date-based weekly schedule, monthly overview, deadlines, and weekly review context.
- **Analytics:** real-data Plotly charts for daily/weekly/monthly/yearly patterns, categories, habit heatmap, XP progression, focus, goal progress, productivity score, and conditional insights.
- **Reports:** one updatable daily review per account/date, CSV task-history export, Excel workbook, scoped JSON backup, and pre-validated non-destructive backup merge.
- **Additional trackers:** water, mood/energy, budget income/expenses, and life-balance wheel.
- **Authentication:** first-admin setup, admin-created additional accounts, salted PBKDF2-SHA256 password hashes, role-aware navigation, account status, a 5-failed-attempt / 15-minute username lockout, and an 8-hour inactive-session timeout.
- **In-app alerts:** idempotent sidebar notifications for overdue, due-today, and near-deadline tasks, with per-user enable/disable and lead-time settings.

See `docs/IMPLEMENTATION_REPORT.md` for what is implemented, what is intentionally not claimed, and verification details.

## Installation

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Google Sheets setup (production/default mode)

1. Create a Google Cloud project and enable **Google Sheets API**.
2. Create a service account and generate a JSON key.
3. Create a private Google spreadsheet. Share it with the service account's `client_email` and grant **Editor** access. Do not publish the spreadsheet to the web.
4. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the spreadsheet ID and service-account fields. Never commit the real secrets file or expose the private key.
5. Create and validate the worksheets:

   ```bash
   python scripts/setup_google_sheets.py
   ```

   The script creates missing tabs and appends missing header columns. It reports duplicate stable IDs but does not delete data.
6. Start the app:

   ```bash
   streamlit run app.py
   ```

7. On the first launch, create the first administrator account in the app. There is no default username/password. Once the first admin exists, public self-registration closes; admins create further accounts from **Settings**.

Full instructions and troubleshooting are in:

- `docs/GOOGLE_SHEETS_SETUP.md`
- `docs/SCHEMA.md`
- `docs/DEPLOYMENT.md`

## Local development mode (not cloud storage)

Google Sheets is the default backend. A local JSON adapter is included only for tests and offline development. To select it explicitly:

```bash
LIFE_GAME_STORAGE_BACKEND=local streamlit run app.py
```

Optionally set `LIFE_GAME_LOCAL_DB=local_dev_data.json`. Local development mode does **not** synchronize devices and must not be described as Google Sheets storage. The original `data.json` is reserved as the legacy migration source.

## Migrating the uploaded `data.json`

1. Configure Google Sheets, launch V3, and create/sign in to the admin account.
2. Open **Admin Setup** and choose **Migrate legacy data.json**, then confirm.
3. Alternatively, use the command line after obtaining the existing user's `User ID` from the `USERS` sheet:

   ```bash
   python scripts/migrate_legacy_data.py data.json --user-id YOUR_EXISTING_USER_ID
   ```

The migration is repeatable and uses stable IDs. It imports built-in/custom/dream-step tasks, available daily checkbox completions, daily score history as review records, XP balance as a snapshot ledger entry, legacy points balance, badges (without re-awarding their old XP), mood, water, income/expenses, and the dream as a goal. The legacy file is kept unchanged. Historical fields that did not contain enough information are not invented; old punishments/control penalties and shop purchases are not recreated as active mechanics.

More detail: `docs/MIGRATION.md`.

## Testing

```bash
python -m py_compile app.py config.py services/*.py utils/*.py components/*.py scripts/*.py tests/*.py
pytest -q
```

The test suite uses a local mock store and a fake Google Sheets workbook. It does not require a live spreadsheet. A successful mock test is not proof that the real service-account connection or Streamlit Cloud deployment is configured.

## Security and reliability notes

- Store real credentials only in Streamlit Secrets or a local ignored `.streamlit/secrets.toml`.
- The service account only needs access to the specific spreadsheet; keep that spreadsheet private.
- Passwords are stored as PBKDF2-SHA256 hashes, never as plaintext.
- Records have stable IDs; sheet row numbers are used only as temporary coordinates for update/delete operations.
- Services check account ownership for task, goal, habit, focus-session, notification, and backup operations.
- Google Sheets is **not a transactional database**. The app uses stable IDs, serialized adapter writes within the current Python process, idempotent reward IDs, controlled writes, and retries, but cross-process simultaneous writes cannot provide database-grade transaction guarantees. Use PostgreSQL/Supabase for high-concurrency or larger deployments.
- In-app deadline alerts appear in the sidebar. No SMS, WhatsApp, email, browser push, or scheduled external reminder delivery is configured.
- Dashboard widgets can be selected/hidden; true drag-and-drop ordering is not provided by standard Streamlit controls. Accent color, default task fields, analytics default range, reminder lead time, and the XP level curve are configurable. The selected date-format preference is stored, but the current UI does not yet reformat every date label consistently.

## Project map

```text
app.py
config.py
requirements.txt
.streamlit/secrets.toml.example
services/
  google_sheets.py
  authentication.py
  task_service.py
  xp_service.py
  habit_service.py
  goal_service.py
  focus_service.py
  challenge_service.py
  notification_service.py
  analytics_service.py
  report_service.py
  migration_service.py
  settings_service.py
  user_service.py
components/
  charts.py
  navigation.py
  widgets.py
utils/
  calculations.py
  dates.py
  ids.py
  validation.py
scripts/
  setup_google_sheets.py
  migrate_legacy_data.py
tests/
docs/
archive/experimental_demo.py
```
