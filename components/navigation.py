import streamlit as st

def navigation(settings):
    order=settings.get("module_order",[])
    enabled=settings.get("enabled_modules",{})
    labels=[]
    for name in order:
        if enabled.get(name,True):
            labels.append(settings.get("module_names",{}).get(name,name))
    if not labels: labels=["Life Dashboard"]
    return st.sidebar.radio("Navigate",labels,index=0)
