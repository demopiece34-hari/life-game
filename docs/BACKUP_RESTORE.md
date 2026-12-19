# Backup and restore

- Export CSV, Excel or JSON from Reports & Analytics.
- JSON backup includes record objects and configuration values.
- Restore validates required record fields and duplicate IDs before any import.
- The app shows the record count and duplicates before import.
- Restore adds non-duplicate records to the local pending queue; it does not immediately overwrite Google Sheets.
- Review the preview and tick the approval checkbox before restoring.
- Press SYNC CHANGES to write the imported records and configuration.
- Existing cloud records are not deleted as part of restore.
