import streamlit as st
from components.assistant_avatar import show_avatar
from services.ai_coach_service import coach_question
from services.ai_provider import AIProviderError, create_ai_provider
from services.record_service import make_record, queue_record
from datetime import date

def render(ctx):
    st.title("AI Personal Coach")
    c1,c2=st.columns([1,4])
    with c1: show_avatar(ctx["settings"],96)
    with c2:
        st.markdown(f"### {ctx['settings'].get('assistant_name','Life Coach')}")
        st.caption("Supportive analysis from the records you chose to save. AI suggestions never change data automatically.")
    presets={
        "today":("today","Analyse today's activity and suggest one manageable next step."),
        "week":("last 7 days","Ennoda weekly performance analyse panni next week improvement plan kudu."),
        "month":("last 30 days","Ennoda monthly progress, positive changes and improvement areas explain pannu."),
        "all":("all available data","Analyse my full available life history across all selected categories.")
    }
    pending=st.session_state.pop("lg4_pending_coach_preset",None)
    if pending in presets:
        st.session_state["lg4_coach_period"]=presets[pending][0]
        st.session_state["lg4_coach_question"]=presets[pending][1]
    st.selectbox("Analysis period",["today","last 7 days","last 30 days","last 90 days","last 6 months","last 1 year","all available data","custom range"],
                 index=1,key="lg4_coach_period")
    period=st.session_state["lg4_coach_period"]
    custom_start=custom_end=None
    if period=="custom range":
        from datetime import timedelta
        d1,d2=st.columns(2)
        custom_start=d1.date_input("From date",value=date.today()-timedelta(days=29),key="ai_custom_from")
        custom_end=d2.date_input("To date",value=date.today(),key="ai_custom_to")
        if custom_start>custom_end:
            st.error("Start date must be on or before end date.")
    q1,q2,q3,q4=st.columns(4)
    with q1:
        if st.button("Analyse today"): st.session_state["lg4_pending_coach_preset"]="today"; st.rerun()
    with q2:
        if st.button("Weekly review"): st.session_state["lg4_pending_coach_preset"]="week"; st.rerun()
    with q3:
        if st.button("Monthly review"): st.session_state["lg4_pending_coach_preset"]="month"; st.rerun()
    with q4:
        if st.button("Full life analysis"): st.session_state["lg4_pending_coach_preset"]="all"; st.rerun()
    question=st.text_area("Ask your coach",placeholder="Example: Ennoda last 30 days performance analyse pannu.",height=100,key="lg4_coach_question")
    if st.button("Ask AI Coach",type="primary",use_container_width=True):
        if not question.strip(): st.warning("Enter a question first.")
        else:
            with st.spinner("Analysing the selected records..."):
                try:
                    cache=st.session_state.setdefault("lg4_ai_cache",{})
                    if period=="custom range" and (custom_start is None or custom_end is None or custom_start>custom_end):
                        st.error("Choose a valid custom date range.")
                        st.stop()
                    result=coach_question(list(ctx["records_by_id"].values()),ctx["settings"],question,period,
                                           cache=cache,custom_start=custom_start,custom_end=custom_end)
                    st.session_state["last_ai_answer"]=result["answer"]
                    st.session_state["last_ai_cached"]=result.get("cached",False)
                    st.session_state["last_ai_question"]=question
                    st.session_state["last_ai_context"]=result["context"]
                except AIProviderError as exc: st.error(str(exc))
                except Exception as exc: st.error(f"Analysis could not be completed: {exc}")
    answer=st.session_state.get("last_ai_answer")
    if answer:
        st.markdown("#### Coach response")
        st.markdown(answer)
        st.caption("This response was served from cache." if st.session_state.get("last_ai_cached") else "This response used one AI API call.")
        with st.expander("See the compact data summary sent for this analysis"):
            st.json(st.session_state.get("last_ai_context",{}))
        suggestion=st.text_area("Optional: write a suggestion to save for your approval inbox",key="suggestion_draft")
        if st.button("Save suggestion for approval",key="save_ai_suggestion"):
            if suggestion.strip():
                rec=make_record("ai_suggestion","AI Coach suggestion",record_date=date.today().isoformat(),
                    status="pending",notes_text=suggestion,details={"question":st.session_state.get("last_ai_question",""),
                    "approval_required":True})
                queue_record(ctx,rec)
                st.success("Saved as pending. Open AI Life Analysis to accept or reject it.")
            else: st.warning("Write a suggestion first.")
    st.caption("Privacy: AI receives compact metrics and a small sample of recent selected records. Personal notes are excluded unless enabled in Settings.")
