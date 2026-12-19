import streamlit as st

def render_read_activity(ctx):
    service=ctx.get("sheets_service")
    st.subheader("Google Sheets Read Activity")
    meta=ctx.get("load_meta",{})
    if not meta:
        st.info("No live cloud read has happened in this session. Cached data is not a fresh read.")
    else:
        st.success("Last actual cloud read: "+str(meta.get("read_at","unknown")))
        st.write("Worksheets read: "+", ".join(meta.get("worksheet_names",[])))
        st.metric("Records read",meta.get("record_count",0))
        st.metric("Configuration items read",meta.get("config_count",0))
    c1,c2,c3=st.columns(3)
    c1.metric("Total API requests",getattr(service,"api_requests",0))
    c2.metric("Batch reads / writes",f"{getattr(service,'api_reads',0)} / {getattr(service,'api_writes',0)}")
    c3.metric("Pending local changes",len(ctx.get("pending_records",{}))+len(ctx.get("pending_configs",{})))
    if ctx.get("dirty"): st.warning("Unsynced changes are held locally and will remain pending if a write fails.")

    history=ctx.get("read_history",[])
    if history:
        st.markdown("**Actual cloud reads in this session**")
        import pandas as pd
        st.dataframe(pd.DataFrame(history),use_container_width=True,hide_index=True)
