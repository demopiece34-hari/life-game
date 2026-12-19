# LIFE GAME V4 Google Sheets schema

Only two worksheets are created by default. Both are added only when missing; other spreadsheet tabs are left untouched.

## LG4_LIFE_DATA

| Column | Purpose |
|---|---|
| record_id | Unique UUID for each record |
| record_type | Type key, such as `task`, `habit_attendance`, `study_record` |
| parent_id | Optional link to a definition or parent record |
| record_date | ISO date (`YYYY-MM-DD`) |
| title | Human-readable record title |
| category | User-defined category |
| status | User-controlled status |
| numeric_value | Optional numeric measurement |
| unit | Optional unit label |
| target_value | Optional target |
| start_time | Optional start time |
| end_time | Optional end time |
| duration_minutes | Optional duration |
| tags_json | JSON array string |
| notes_text | Optional free text |
| details_json | JSON object string for flexible custom fields |
| created_at | UTC creation timestamp |
| updated_at | UTC last-update timestamp |

Record types include `daily_activity`, `daily_review`, `habit_definition`, `habit_attendance`, `routine_definition`, `routine_attendance`, `task`, `task_completion`, `walking_record`, `study_record`, `focus_record`, `goal`, `goal_progress`, `personal_note`, `journal_entry`, `ai_approved_action`, and `ai_suggestion`.

## LG4_CONFIG

| Column | Purpose |
|---|---|
| config_key | Configuration item key |
| config_value_json | JSON-encoded value |
| updated_at | UTC last-update timestamp |

Configuration includes assistant identity and preferences, enabled modules/order, dashboard preferences, categories, custom fields, units, statuses, AI provider model/base URL, avatar file reference, and display preferences.

## Safe initialization

- The app reads spreadsheet metadata to see which V4 tabs already exist.
- Missing V4 tabs are created.
- It reads the two V4 ranges together using one `values.batchGet`.
- If a V4 tab is empty, its header is initialized.
- If a V4 tab contains a different header, V4 stops rather than overwriting existing data.
- It never calls deleteSheet, clear, or rename on other tabs.

Do not manually rename the required headers after setup.

## Large history

The first load reads the configuration sheet and up to 10,000 life records in one batchGet. When that page is full, the sidebar offers **LOAD NEXT HISTORY PAGE**, which reads the next 10,000 rows with one batchGet. Loaded pages are merged into the local cache, and pages are not fetched during normal navigation.
