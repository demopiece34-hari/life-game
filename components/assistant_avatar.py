from __future__ import annotations
import streamlit as st
from pathlib import Path
from services.storage_service import StorageService

def show_avatar(settings, size=None):
    ref=settings.get("assistant_avatar_ref","assets/assistant_avatar/default_assistant.jpg")
    size=size or settings.get("avatar",{}).get("size",112)
    source=StorageService().resolve(ref)
    if source is None and Path(ref).exists(): source=str(ref)
    if source is None: source=str(Path(__file__).resolve().parents[1]/"assets/assistant_avatar/default_assistant.jpg")
    shape=settings.get("avatar",{}).get("shape","circle")
    radius="50%" if shape=="circle" else ("18px" if shape=="rounded" else "0")
    st.markdown(f"""
      <style>
      .lg4-avatar img {{ width:{int(size)}px; height:{int(size)}px; object-fit:cover;
      border-radius:{radius}; background:{settings.get('avatar',{}).get('background','#F1ECFF')};
      border:{'3px solid #7654D6' if settings.get('avatar',{}).get('border',True) else 'none'};
      }}
      </style><div class="lg4-avatar">
    """,unsafe_allow_html=True)
    st.image(source,width=int(size))
    st.markdown("</div>",unsafe_allow_html=True)
