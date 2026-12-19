# Deployment guide

## Local setup

- Python 3.11
- `pip install -r requirements.txt`
- Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`
- Fill in Google service-account and AI provider secrets
- `streamlit run app.py`

## Google Sheets access

The service account must have Editor permission on the spreadsheet. The spreadsheet ID is the portion between `/d/` and `/edit` in its URL. Do not share credentials publicly.

## Streamlit Cloud

- Push the extracted `LIFE_GAME_V4` folder contents to a new GitHub repository.
- Create a Streamlit app with main file path `app.py`.
- Paste secret sections in Streamlit app settings.
- Deploy, open app and press `LOAD LIFE DATA`.

## Persistent files

For permanent images and imported attachments in Streamlit Cloud, create a Drive folder, enable Drive API, share the folder with the service-account email, and set `[storage].drive_folder_id`. Otherwise local uploaded files can be lost on a deployment restart.

## First launch validation

- The sidebar should show a `LOAD LIFE DATA` button.
- After a successful load, `LG4_LIFE_DATA` and `LG4_CONFIG` should exist.
- `Read Activity` should show the live read timestamp and both worksheet names.
- Add a test record and press `SYNC CHANGES`.
- Confirm the row appears in `LG4_LIFE_DATA`.
- Change pages; no new cloud read should occur.
- Use `REFRESH DATA` only when you intentionally want to reread the cloud worksheets.
