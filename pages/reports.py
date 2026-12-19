from components.assistant_avatar import show_avatar
import streamlit as st
from services.report_service import export_csv, export_excel, export_json
from services.backup_service import parse_backup
from services.record_service import queue_record, save_config
from datetime import date

def render(ctx):
    st.title("Reports, Backup & Restore")
    show_avatar(ctx.get("settings",{}),72)
    records=list(ctx["records_by_id"].values())
    st.write("Export only the information you choose. Backups contain your saved records and configuration.")
    st.download_button("Download CSV",export_csv(records),"life_game_v4_data.csv","text/csv",use_container_width=True)
    st.download_button("Download Excel",export_excel(records,ctx["settings"]),"life_game_v4_export.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",use_container_width=True)
    st.download_button("Download JSON backup",export_json(records,ctx["settings"]),"life_game_v4_backup.json",
                       "application/json",use_container_width=True)
    st.divider()
    st.subheader("Restore from JSON backup")
    upload=st.file_uploader("Choose a LIFE GAME V4 JSON backup",type=["json"])
    if upload:
        try:
            data=parse_backup(upload.getvalue())
            st.write(f"Preview: {len(data['records'])} records and {len(data['settings'])} settings.")
            existing=set(ctx["records_by_id"])
            duplicates=[r["record_id"] for r in data["records"] if r["record_id"] in existing]
            st.write(f"Duplicate record IDs that will be skipped: {len(duplicates)}")
            if st.checkbox("I reviewed the import preview and approve adding non-duplicate records."):
                if st.button("Restore non-duplicate records",type="primary"):
                    for record in data["records"]:
                        if record["record_id"] not in existing: queue_record(ctx,record)
                    # Imported configuration is previewed and applied only after explicit approval.
                    for key,value in data["settings"].items():
                        save_config(ctx,key,value)
                    st.success("Restore queued locally. Press SYNC CHANGES to write to Sheets.")
        except Exception as exc: st.error(f"Backup validation failed: {exc}")
