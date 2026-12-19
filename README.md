# LIFE GAME V4 – AI Personal Life Coach

A fresh Streamlit application for manually recording daily activities, managing habits/tasks/goals, reviewing personal trends, and asking an AI Coach for explanations in Thanglish.

This project was built from the V4 specification. The uploaded older ZIP was used only to identify the prior Google service-account authentication pattern; no old app code, app pages, old worksheet headers, old database schema, or old data model were reused.

## Default Google Sheets database

V4 creates only these two worksheets in the spreadsheet you configure:

1. `LG4_LIFE_DATA` – unified activity and life-record table.
2. `LG4_CONFIG` – application configuration stored as JSON values.

No old worksheet is deleted, renamed, cleared, or migrated. Existing unrelated worksheets are preserved. If either V4 worksheet name already exists with a different header, V4 stops with a schema error rather than overwriting it.

The uploaded ZIP did not contain the actual spreadsheet ID or service-account key values. Enter your real target spreadsheet ID and service-account details in Streamlit Secrets.

## Run locally

1. Install Python 3.11.
2. Extract the project folder.
3. Create and activate a virtual environment.
4. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`.
6. Replace the placeholders with your own Google service-account details and spreadsheet ID.
7. Add an AI API key in the `[ai]` section to enable AI Coach. The non-AI parts work without it.
8. Run:

   ```bash
   streamlit run app.py
   ```

9. Press **LOAD LIFE DATA** in the sidebar. The app creates the two V4 worksheets when needed and reads both with one batchGet call.

## Google Sheets setup

1. In Google Cloud Console, select or create a project.
2. Enable the Google Sheets API.
3. Create a service account and a JSON key.
4. Share the target Google spreadsheet with the service-account email and grant Editor access.
5. Copy the spreadsheet ID from its URL and add it to `[google_sheets].spreadsheet_id`.
6. Copy service-account fields into `[gcp_service_account]` in Streamlit Secrets.
7. Deploy and press **LOAD LIFE DATA**.

The app uses Google authentication and the Sheets API directly. The private key is read from Secrets and is never stored in Sheets or source code.

## Streamlit Community Cloud

1. Push the project folder contents to a new GitHub repository.
2. Create a Streamlit Community Cloud app using the repository and `app.py`.
3. Open App Settings → Secrets.
4. Paste the contents of your actual secrets file, replacing all placeholders.
5. Deploy.
6. Press **LOAD LIFE DATA**.

Do not upload `.streamlit/secrets.toml` or service-account JSON key files to GitHub.

## Assistant photo and file storage

The uploaded robot illustration is included as the initial assistant avatar at:

`assets/assistant_avatar/default_assistant.jpg`

It appears in the AI Coach and can be replaced in Customization & Settings.

For durable avatar and note-attachment storage on Streamlit Cloud, configure `[storage].drive_folder_id`, enable Google Drive API in the same Google Cloud project, and share that Drive folder with the service-account email. V4 stores the image/file in Drive and only keeps the file reference in `LG4_CONFIG` / `LG4_LIFE_DATA`.

Without Drive or another persistent volume, files are stored under `data/uploads`. Streamlit Cloud local storage may be temporary and should not be treated as permanent.

## AI provider

The AI Coach uses an OpenAI-compatible Chat Completions endpoint through `requests`.

Secrets:
- `[ai].api_key` – required to call your provider.
- In Settings, configure the model and base URL. Defaults are `gpt-4o-mini` and `https://api.openai.com/v1`.

The AI receives compact Python-generated metrics and a small recent-record sample. Personal-note text is excluded unless explicitly enabled in Settings. If the provider is unavailable, recording, analytics, exports and Sheets sync continue to work.

## Main modules

- AI Personal Coach and approval inbox
- Life Dashboard
- Daily Life Monitor and reviews
- Morning routines
- Habits and attendance
- Task manager
- Walking and step log
- Study and productivity log
- Goals and progress
- Weekly planner
- Focus sessions (user-operated start/stop)
- Personal notes, journal and PDF/DOCX/TXT import
- Analytics and PDF/Excel/CSV/JSON export
- Search recommendations
- Customization and settings
- Backup, restore and pending-write recovery

All daily activity records are entered manually. There is no GPS, phone sensor, or background surveillance feature.

## Google Sheets API behavior

- The initial cloud load makes one `values.batchGet` request for both V4 tabs (up to 10,000 life records in the first page), after schema metadata/setup if needed.
- If the history is larger, **LOAD NEXT HISTORY PAGE** deliberately loads another 10,000 rows in one batch read. All loaded pages are kept in the in-memory cache.
- Navigation and charts use the in-memory cache.
- User edits are queued locally.
- **SYNC CHANGES** sends queued targeted cell ranges in one `values.batchUpdate` request.
- Successful writes update the local cache; there is no automatic full-sheet reread after saving.
- Failed writes remain queued for retry and are also written to a local pending queue file under the configured storage directory.
- **REFRESH DATA** is an explicit cloud reread; the app warns before discarding pending changes.

Google Sheets is not a transactional database. This is a single-user, low-write design, not a multi-user concurrency system.

## Tests

Run:

```bash
pytest
```

Tests use local fixtures and mocked services. They do not prove live credentials, spreadsheet permissions, AI API availability, Drive configuration, or Streamlit Cloud deployment. See `docs/TEST_REPORT.md` after running the suite.
