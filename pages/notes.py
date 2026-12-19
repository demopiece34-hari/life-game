import streamlit as st
from datetime import date
from services.notes_service import extract_text
from services.storage_service import StorageService
from services.record_service import make_record, queue_record, list_records, archive_record

def render(ctx):
    st.title("Daily Journal & Notes")
    with st.form("new_note"):
        title=st.text_input("Note title")
        category=st.selectbox("Category",ctx["settings"].get("categories",["Personal"]))
        tags=st.text_input("Tags (comma separated)")
        body=st.text_area("Write a note",height=170)
        submitted=st.form_submit_button("Save note")
    if submitted:
        if title.strip() and body.strip():
            rec=make_record("personal_note",title,record_date=date.today().isoformat(),category=category,
                            status="active",notes_text=body,tags=[x.strip() for x in tags.split(",") if x.strip()])
            queue_record(ctx,rec); st.success("Note saved in local cache. Sync to Sheets.")
        else: st.warning("Add a title and note text.")
    uploaded=st.file_uploader("Import PDF, DOCX or TXT as a searchable note",type=["pdf","docx","txt"])
    if uploaded and st.button("Extract and save imported note"):
        try:
            payload=uploaded.getvalue()
            text=extract_text(uploaded.name,payload)
            attachment_ref=StorageService().save_file(uploaded.name,payload,uploaded.type or "application/octet-stream")
            rec=make_record("personal_note",uploaded.name,record_date=date.today().isoformat(),
                            category="Imported",notes_text=text,
                            details={"source_filename":uploaded.name,"imported":True,
                                     "attachment_ref":attachment_ref})
            queue_record(ctx,rec); st.success(f"Extracted {len(text)} characters and saved locally. Sync to Sheets.")
        except Exception as exc: st.error(f"Import failed: {exc}")
    query=st.text_input("Search saved notes")
    notes=list_records(ctx,"personal_note")
    filtered=[n for n in notes if query.lower() in (n.get("title","")+" "+n.get("notes_text","")).lower()] if query else notes
    for note in filtered:
        with st.expander(f'{note.get("record_date")} · {note.get("title")}'):
            st.write(note.get("notes_text",""))
            if st.button("Archive note",key="archive_note_"+note["record_id"]):
                archive_record(ctx,note); st.success("Archived locally; sync to save.")
    st.divider()
    st.subheader("Journal entry")
    with st.form("journal"):
        mood=st.selectbox("Optional mood label",["Not selected","Calm","Focused","Tired","Motivated","Other"])
        entry=st.text_area("Journal",height=120)
        save=st.form_submit_button("Save journal entry")
    if save and entry.strip():
        rec=make_record("journal_entry","Daily journal",record_date=date.today().isoformat(),
                        notes_text=entry,details={"mood_label":mood})
        queue_record(ctx,rec); st.success("Journal saved locally. Sync to save.")
    for r in list_records(ctx,"journal_entry")[:10]:
        with st.expander(f'{r.get("record_date")} · Journal'):
            st.write(r.get("notes_text",""))
