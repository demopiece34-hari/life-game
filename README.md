# LIFE GAME V3 — Single-owner productivity system

A Streamlit productivity, planning and gamification app using one private Google Sheets workbook as cloud storage. The active app is designed for **one owner account**: it has no team workspace, role system, or per-user row partitioning. A simple owner login remains available for private access.

**Version:** 3.1.0 (single-owner targeted-storage update)  
**Entry point:** `app.py`  
**Python:** 3.10+ (3.11 recommended)

## Main features

- Task management with recurrence, categories, priorities, subtasks, task history, archive/restore, and optional templates.
- Task completion records with stable IDs and duplicate XP prevention.
- XP ledger, configurable rewards and level formula, streaks, challenges and achievements.
- Habit tracking, goals and milestones, focus timer/session history, weekly planner and calendar views.
- Dashboard summaries, Plotly analytics, daily reviews, reports, water/mood, budget and life-balance modules.
- Light/dark theme, customizable dashboard widgets and settings.
- Google Sheets Data Control page for API/cache counters, selected-sheet reads, sync retries, explicit refresh and backups.
- Local JSON adapter for development/tests only.

The experimental second Streamlit script from the uploaded archive is preserved under `archive/experimental_demo.py` and is not included in active navigation. The distributable ZIP intentionally excludes the personal legacy `data.json` file. Keep your original source `data.json` locally and import it after deployment through **Setup & Maintenance → Legacy data migration**. Do not upload that file to GitHub.

## Install

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Google Sheets setup

1. Create a Google Cloud project and enable **Google Sheets API**.
2. Create a service account and download its JSON key securely.
3. Create a private spreadsheet and share it with the service account `client_email` as **Editor**. Do not publish it to the web.
4. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and enter your spreadsheet ID and service-account fields.
5. Set `[app].cache_ttl_seconds` to the desired cache lifetime (default: 60 seconds).
6. Create/validate the tabs **once** using:

   ```bash
   python scripts/setup_google_sheets.py
   ```

   Normal app startup does not call `worksheets()` or scan every worksheet. Schema creation/validation is an explicit setup action.
7. Start the app:

   ```bash
   streamlit run app.py
   ```

8. Create the first and only owner account. Additional accounts and role management are disabled.

See `docs/GOOGLE_SHEETS_SETUP.md`, `docs/SCHEMA.md`, `docs/API_OPTIMIZATION.md`, and `docs/DEPLOYMENT.md`.

## Streamlit Community Cloud

1. Push the project to GitHub. Do not upload `.streamlit/secrets.toml`, service-account JSON/key files, or the personal `data.json`.
2. In Streamlit Community Cloud, connect the repository and set the main file to `app.py`.
3. Paste the private TOML secrets into the app's **Settings → Secrets** field.
4. Deploy, then create the owner account.
5. Open **Setup & Maintenance** to validate the schema if it was not initialized locally before deployment.
6. Open **Google Sheets Data Control** to inspect request counters, cached tabs and manual refresh controls.

## Single-user storage rules

- A single workbook is used by one owner. User ID columns that already exist in legacy-compatible records are retained where useful for data migration and stable relationships, but `GoogleSheetsStore.list_records()` deliberately ignores `User ID` filters. New account/team/role features are disabled.
- The old `Account Role` column is not required for the new USERS schema; an existing legacy column is left in place and not used.
- One page/module loads only its required worksheets, on demand. Worksheet records are cached in memory and through `st.cache_data`; the Google Sheets client/workbook is held by `st.cache_resource`.
- Dashboard uses `DAILY_SUMMARIES` with `TASKS` for scheduled task counts. Detailed analytics loads raw history only when Analytics is opened. Daily review uses its summary row, then writes only `DAILY_REVIEWS` when submitted.
- Task completion reuses cached `TASKS`, `TASK_COMPLETIONS`, `SETTINGS`, and relevant XP/stat/summary ledgers. With caches warm and no linked goal, the tested write set is `TASK_COMPLETIONS`, `XP_HISTORY`, `USER_STATS`, and `DAILY_SUMMARIES`.
- Routine task create/edit writes `TASKS` only. Routine task audit appends are disabled to avoid unnecessary writes; legacy `AUDIT_LOG` data is retained and can be inspected in Setup & Maintenance.
- Templates are loaded only when the user explicitly chooses **Load templates from Google Sheets**. Reports/Excel/JSON export data is loaded only after the respective **Prepare** action.
- Deadline notifications are not generated during every app rerun. Use the sidebar's **READ NOTIFICATIONS** or **CHECK DEADLINES** controls when needed.

## Data control operations

Open **Google Sheets Data Control**:

- `READ GOOGLE SHEETS`: force-read only the selected worksheet.
- `REFRESH SELECTED SHEET`: bypass cache for the selected worksheet only.
- `REFRESH ALL DATA`: explicit full refresh of all configured sheets; requires acknowledgement because it uses more API requests.
- `SYNC CHANGES`: retry writes that failed and were queued by the storage adapter.
- `Prepare JSON backup`: read the export tabs and prepare a downloadable backup.

Normal navigation uses cached data; no full workbook reload is performed just because the app reruns. The in-memory cache TTL is configurable in Secrets. Cache invalidation/generation changes are worksheet-specific.

## Local development

```bash
LIFE_GAME_STORAGE_BACKEND=local streamlit run app.py
```

This uses `local_dev_data.json`. It is for development/tests and does not sync across devices. Google Sheets remains the default deployment backend.

## Existing data migration

Do not commit personal `data.json` to GitHub. After deployment, open **Setup & Maintenance → Legacy data migration**, upload the file, confirm and migrate. The uploaded file is processed temporarily and removed after import. Deterministic IDs make the importer repeatable; it does not delete the original source file. See `docs/MIGRATION.md`.

## Tests

```bash
python -m py_compile app.py config.py services/*.py utils/*.py components/*.py scripts/*.py tests/*.py
pytest -q
```

Tests use local/mock storage and a fake Google Sheets workbook. They do not prove a live service-account connection or Streamlit Cloud deployment.

## Security and reliability

- Never commit `.streamlit/secrets.toml`, service-account keys, `.env` files or personal data.
- The spreadsheet should remain private and be shared only with the app's service account.
- Owner login passwords are stored as PBKDF2-SHA256 hashes; the app has no default password.
- Stable unique record IDs are stored in records. Row numbers are temporary update coordinates only.
- Google Sheets is not a transactional database. Related writes across worksheets are not atomic. The app uses controlled writes, stable IDs, duplicate checks, retries and a pending retry queue, but an uncertain network response can still require review. Do not run multiple concurrent app deployments writing the same workbook.
- The adapter reads one complete worksheet on its first cold load/cache expiry (plus worksheet metadata if not already known), then reuses cached rows for lookups. It does not fetch only a single physical row from the Sheets API on a cold lookup. For large histories, use Analytics date ranges and summary tabs; consider PostgreSQL/Supabase if the workbook grows significantly.
