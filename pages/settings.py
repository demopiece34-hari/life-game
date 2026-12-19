import streamlit as st
from pathlib import Path
from config import DEFAULT_SETTINGS
from services.record_service import save_config
from services.storage_service import StorageService
from components.read_activity import render_read_activity

MODULES=DEFAULT_SETTINGS["module_order"]

def render(ctx):
    st.title("Customization & Settings")
    settings=ctx["settings"]
    tabs=st.tabs(["AI Coach","Assistant photo","Modules & dashboard","Custom data","Google Sheets activity","Privacy"])
    with tabs[0]:
        st.subheader("Assistant identity")
        name=st.text_input("Assistant display name",settings.get("assistant_name","Life Coach"))
        language=st.selectbox("Response language",["Thanglish","Tamil","English"],index=["Thanglish","Tamil","English"].index(settings.get("assistant_language","Thanglish")) if settings.get("assistant_language","Thanglish") in ["Thanglish","Tamil","English"] else 0)
        tone=st.selectbox("Personality",["friendly","professional","calm","coach-like"],index=["friendly","professional","calm","coach-like"].index(settings.get("assistant_tone","friendly")) if settings.get("assistant_tone","friendly") in ["friendly","professional","calm","coach-like"] else 0)
        detail=st.selectbox("Response detail",["brief","balanced","detailed"],index=["brief","balanced","detailed"].index(settings.get("assistant_detail","balanced")) if settings.get("assistant_detail","balanced") in ["brief","balanced","detailed"] else 1)
        include_notes=st.checkbox("Allow selected personal notes in AI analysis",value=settings.get("assistant_include_notes",False))
        from config import RECORD_TYPES
        included=st.multiselect("Record types available to AI",RECORD_TYPES,
                                default=settings.get("assistant_modules",[]))
        if st.button("Save AI Coach settings"):
            for k,v in [("assistant_name",name),("assistant_language",language),("assistant_tone",tone),
                        ("assistant_detail",detail),("assistant_include_notes",include_notes),("assistant_modules",included)]:
                save_config(ctx,k,v)
            st.success("AI settings saved locally. Sync changes to LG4_CONFIG.")
        ai_cfg=settings.get("ai",{})
        st.subheader("AI provider (non-secret settings)")
        model=st.text_input("Model",ai_cfg.get("model","gpt-4o-mini"))
        base=st.text_input("OpenAI-compatible API base URL",ai_cfg.get("base_url","https://api.openai.com/v1"))
        st.caption("Keep the API key in Streamlit Secrets under [ai].api_key. Never save it in Google Sheets.")
        weekly_report=st.checkbox("Enable weekly AI review reminder setting",value=ai_cfg.get("weekly_report",True))
        monthly_report=st.checkbox("Enable monthly AI review reminder setting",value=ai_cfg.get("monthly_report",True))
        if st.button("Save AI provider settings"):
            new=dict(ai_cfg); new.update({"model":model,"base_url":base,
                                           "weekly_report":weekly_report,"monthly_report":monthly_report})
            save_config(ctx,"ai",new); st.success("Provider settings queued for sync.")
    with tabs[1]:
        st.subheader("Upload assistant photo")
        st.caption("Your uploaded assistant image is included as the initial default avatar. Replace it here any time.")
        from components.assistant_avatar import show_avatar
        show_avatar(settings,120)
        up=st.file_uploader("Upload PNG, JPG, JPEG or WEBP",type=["png","jpg","jpeg","webp"])
        if up: st.image(up,width=180,caption="New assistant photo preview")
        if up and st.button("Save assistant photo"):
            try:
                ref=StorageService().save_avatar(up)
                save_config(ctx,"assistant_avatar_ref",ref)
                st.success("Avatar saved. Sync changes to save its reference in LG4_CONFIG.")
            except Exception as exc: st.error(f"Avatar save failed: {exc}")
        if st.button("Remove custom photo and restore uploaded default avatar"):
            save_config(ctx,"assistant_avatar_ref","assets/assistant_avatar/default_assistant.jpg")
            st.success("Default uploaded avatar restored. Sync to save.")
        avatar_cfg=settings.get("avatar",{})
        shape=st.selectbox("Avatar shape",["circle","rounded","square"],index=["circle","rounded","square"].index(avatar_cfg.get("shape","circle")))
        size=st.slider("Avatar size",64,220,int(avatar_cfg.get("size",112)))
        border=st.checkbox("Show avatar border",value=avatar_cfg.get("border",True))
        bg=st.color_picker("Avatar background",avatar_cfg.get("background","#F1ECFF"))
        if st.button("Save avatar appearance"):
            save_config(ctx,"avatar",{"shape":shape,"size":size,"border":border,"background":bg})
            st.success("Appearance preferences queued.")
        if str(settings.get("assistant_avatar_ref","")).startswith("data/uploads/") or str(settings.get("assistant_avatar_ref","")).startswith("assistant_avatar_"):
            st.warning("This avatar is stored locally. Streamlit Cloud local storage can be temporary. Set [storage].drive_folder_id and share that Drive folder with the service-account email for persistent storage.")
        st.markdown("Persistent options: set `LIFE_GAME_STORAGE_DIR` to a persistent disk, or configure `[storage].drive_folder_id` in Secrets.")
    with tabs[2]:
        st.subheader("Module visibility and order")
        enabled=dict(settings.get("enabled_modules",{}))
        for module in MODULES:
            enabled[module]=st.checkbox(module, value=enabled.get(module,True), key="module_"+module)
        order_text=st.text_area("Navigation order (one module name per line)",value="\n".join(settings.get("module_order",MODULES)))
        renames=st.text_area("Rename labels (JSON object)",value=__import__("json").dumps(settings.get("module_names",{}),ensure_ascii=False,indent=2))
        if st.button("Save navigation"):
            import json
            try: rename_dict=json.loads(renames)
            except Exception: st.error("Rename labels must be a JSON object."); return
            if not isinstance(rename_dict,dict): st.error("Rename labels must be a JSON object."); return
            order=[x.strip() for x in order_text.splitlines() if x.strip() in MODULES]
            for module in MODULES:
                if module not in order: order.append(module)
            save_config(ctx,"enabled_modules",enabled); save_config(ctx,"module_order",order); save_config(ctx,"module_names",rename_dict)
            st.success("Navigation settings queued.")
        dash=dict(settings.get("dashboard",{}))
        visible_widgets=st.text_area("Visible dashboard widgets (one per line)",value="\n".join(dash.get("visible_widgets",[])))
        accent=st.color_picker("Dashboard accent",dash.get("accent","#7654D6"))
        graph=st.selectbox("Default graph type",["line","bar","area"],index=["line","bar","area"].index(dash.get("graph_type","line")) if dash.get("graph_type") in ["line","bar","area"] else 0)
        theme=st.selectbox("App appearance",["light","dark"],index=["light","dark"].index(dash.get("theme","light")) if dash.get("theme","light") in ["light","dark"] else 0)
        if st.button("Save dashboard preferences"):
            dash.update({"accent":accent,"graph_type":graph,"theme":theme,
                         "visible_widgets":[x.strip() for x in visible_widgets.splitlines() if x.strip()]})
            save_config(ctx,"dashboard",dash)
            st.success("Dashboard preferences queued.")
    with tabs[3]:
        st.subheader("Custom categories, units and fields")
        categories=st.text_area("Categories (one per line)",value="\n".join(settings.get("categories",[])))
        units=st.text_area("Units (one per line)",value="\n".join(settings.get("units",[])))
        statuses=st.text_area("Statuses (one per line)",value="\n".join(settings.get("statuses",[])))
        custom_fields=st.text_area("Custom field definitions (JSON object)",value=__import__("json").dumps(settings.get("custom_fields",{}),ensure_ascii=False,indent=2))
        if st.button("Save custom data settings"):
            import json
            try: cf=json.loads(custom_fields)
            except Exception as exc: st.error(f"Invalid JSON: {exc}"); return
            if not isinstance(cf,dict): st.error("Custom fields must be a JSON object."); return
            save_config(ctx,"categories",[x.strip() for x in categories.splitlines() if x.strip()])
            category_values=[x.strip() for x in categories.splitlines() if x.strip()]
            unit_values=[x.strip() for x in units.splitlines() if x.strip()]
            status_values=[x.strip() for x in statuses.splitlines() if x.strip()]
            if not category_values or not unit_values or not status_values:
                st.error("Keep at least one category, one unit and one status.")
                return
            save_config(ctx,"categories",category_values)
            save_config(ctx,"units",unit_values)
            save_config(ctx,"statuses",status_values)
            save_config(ctx,"custom_fields",cf)
            st.success("Custom data settings queued.")
    with tabs[4]:
        render_read_activity(ctx)
        st.info("LOAD LIFE DATA performs one batch read of both V4 worksheets. Normal page navigation uses the cached copy.")
    with tabs[5]:
        st.subheader("Data and AI privacy")
        st.write("- Daily entries are manual. No GPS, phone sensors or background monitoring are used.")
        st.write("- AI requests use compact metrics plus a small recent-record sample.")
        st.write("- Personal notes are excluded unless you enable their inclusion.")
        st.write("- API keys and service-account credentials belong in Streamlit Secrets, not Google Sheets.")
        st.write("- AI suggestions do not modify data until you approve an action.")
