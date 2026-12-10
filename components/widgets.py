from __future__ import annotations
import streamlit as st


def metric_row(values: list[tuple[str, str, str | None]]):
    cols = st.columns(len(values))
    for col, (label, value, delta) in zip(cols, values):
        col.metric(label, value, delta)


def empty_state(title: str, body: str):
    st.info(f"**{title}**\n\n{body}")


def section_heading(title: str, subtitle: str | None = None):
    st.subheader(title)
    if subtitle:
        st.caption(subtitle)
