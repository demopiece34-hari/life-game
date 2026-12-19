# Test report

- Python compile check: PASS
- Automated tests: 24 passed, 0 failed.
- Google Sheets tests use mocked API responses only.
- AI tests use a mock provider only.
- Storage/export tests use local temporary files.

The suite does not prove live Google Sheets permissions, a real Google service-account connection, live AI API availability, Google Drive permissions, Streamlit Cloud deployment, or rendered UI behavior. Those require the user's own Secrets and deployment environment.
