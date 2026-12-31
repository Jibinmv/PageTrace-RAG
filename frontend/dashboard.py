from html import escape

import streamlit as st

from frontend.ui import jump, stamp, stats, title


def show(api):
    with st.spinner("Checking local services…"):
        health = api.call("/health")
        overview = api.call("workspace/overview")
    c = overview["counts"]
    left, right = st.columns([3, 1], vertical_alignment="center")
    with left:
        title("Dashboard", "Your document library and research activity at a glance.")
    with right, st.container(horizontal=True, horizontal_alignment="right"):
        st.button("Refresh", icon=":material/refresh:", key="reload")
    stats(
        [
            ("Documents", f"{c['documents']:,}", "description"),
            ("Processed", f"{c['processed']:,}", "task_alt"),
            ("Indexed chunks", f"{c['chunks']:,}", "layers"),
            ("Questions asked", f"{c['questions']:,}", "forum"),
        ]
    )
    with st.container(key="welcome"):
        if not c["documents"]:
            st.html(
                "<h2>Start with your first PDF</h2><p>Upload documents to ask questions, compare findings and trace answers back to the page.</p>"
            )
            jump("Upload PDFs", "Documents", "upload", "first_upload", True)
        else:
            st.html(
                "<h2>Ask your documents</h2><p>Find answers in your library with direct quotes and page references.</p>"
            )
            with st.container(horizontal=True):
                jump("New chat", "AI Chat", "add_comment", "new_from_home", True, thread=None)
                jump("Upload PDFs", "Documents", "upload", "more_upload")
    left, right = st.columns([1.55, 1], gap="medium")
    with left, st.container(key="recent"):
        st.subheader("Recent activity")
        if not overview["activity"]:
            st.html(
                '<div class="empty"><span class="symbol">history</span><b>No activity yet</b>'
                "<span>Uploads and chat questions will appear here.</span></div>"
            )
        for row in overview["activity"]:
            is_chat = row["kind"] == "chat"
            icon = "forum" if is_chat else "description"
            kind = "Asked" if is_chat else "Uploaded"
            st.html(
                f'<div class="activity"><span class="symbol">{icon}</span><div><b>{escape(row["label"])}</b>'
                f"<small>{kind} · {stamp(row['created_at'])}</small></div></div>"
            )
    with right, st.container(key="status"):
        st.subheader("System status")
        rows = [
            ("FastAPI", health["status"]),
            ("SQLite", health["sqlite"]),
            ("ChromaDB", health["chroma"]),
            ("Ollama · " + overview["model"], overview["ollama"]),
        ]
        for name, state in rows:
            good = state in ("ok", "Installed")
            status = "Online" if state == "ok" else state
            st.html(
                f'<div class="system"><span>{escape(name)}</span>'
                f'<b class="{"good" if good else "bad"}">{escape(status)}</b></div>'
            )
        if overview["ollama"] != "Installed":
            st.warning("Check Ollama and the configured model before running inference.")
