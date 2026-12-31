"""Run with python -m streamlit run frontend/app.py from the project root."""

import streamlit as st

from frontend import analysis, chat, dashboard, documents, evaluation, ui
from frontend.client import ApiError, connect


def main():
    st.set_page_config(
        page_title="PageTrace · AI-Powered Document Intelligence & Research Assistant",
        page_icon=":material/layers:",
        layout="wide",
        initial_sidebar_state="auto",
    )
    page = ui.shell()
    with connect() as api:
        if page == "Dashboard":
            dashboard.show(api)
        elif page == "Evaluation":
            evaluation.show(api)
        else:
            with st.spinner("Opening library…"):
                docs = api.pages("documents")
            views = {
                "Documents": documents.show,
                "AI Chat": chat.show,
                "Summaries": analysis.summary,
                "Compare": analysis.compare,
                "Research": analysis.research,
            }
            views[page](api, docs)


try:
    main()
except ApiError as exc:
    st.error(ui.literal_notice(exc), icon=":material/error:")
    st.button("Retry connection", icon=":material/refresh:", key="retry")
