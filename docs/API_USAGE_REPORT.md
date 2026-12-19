# API usage design report

## Google Sheets

- Schema setup: one spreadsheet metadata read on the first connection.
- First-time tab creation: one batchUpdate request if one or both V4 worksheets are missing.
- Initial data read: one `values.batchGet` request for `LG4_LIFE_DATA` (first 10,000 records) and `LG4_CONFIG`.
- Additional history pages: one batchGet request per deliberately requested 10,000-row page.
- Header initialization: one `values.batchUpdate` request only when an empty V4 sheet is first initialized.
- Normal page navigation: zero Google Sheets requests.
- Individual add/edit/archive actions: zero immediate Google Sheets requests; they update cache and queue changes.
- Sync: one `values.batchUpdate` request for queued targeted record/config updates when the loaded history reaches the sheet end. If unloaded historical rows remain, new records use one `values.append` request and existing/config changes use one batchUpdate request, avoiding overwriting unseen rows.
- Refresh: one batchGet request for both V4 tabs.

The sidebar Read Activity panel reports actual worksheet reads, timestamps, worksheet names, row counts, API read/write request counts, and pending changes. Setup metadata calls are included in the total API request count.

## AI provider

- AI calls occur only when the user submits a question or explicitly requests a report.
- Repeated identical analyses are cached for the current Streamlit session while relevant data/settings are unchanged.
- Python computes metrics before prompts are sent.
- The prompt contains compact aggregates and at most 25 recent sample records.
- Personal notes are excluded unless the user enables their inclusion.
- No API call is made for ordinary page navigation or local record edits.

Actual request costs depend on the chosen Google and AI provider plans. This report describes the application's request pattern, not a provider billing estimate.
