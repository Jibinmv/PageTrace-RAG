"""Manage PDFs through the document API. Process each batch sequentially."""

from html import escape

import streamlit as st

from frontend.client import ApiError
from frontend.ui import choose, jump, labels, literal_notice, result, source, stamp, text, title


def upload(api):
    key = st.session_state.get("batch", 0)
    files = st.file_uploader(
        "Add PDFs",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"files_{key}",
        help="Files are indexed one at a time on this computer.",
    )
    if st.button("Upload and index", type="primary", disabled=not files, icon=":material/upload:"):
        progress = st.progress(0)
        notices = []
        for i, f in enumerate(files):
            progress.progress(i / len(files), text=f"Processing PDF {i + 1} of {len(files)}")
            try:
                f.seek(0)
                doc = api.call("documents", "POST", files={"file": (f.name, f, "application/pdf")})
                notices.append(
                    ("success", f"{doc['filename']} indexed · {doc['chunk_count']} chunks")
                )
            except ApiError as exc:
                level = "warning" if exc.code == "duplicate" else "error"
                notices.append((level, f"{f.name} — {exc}"))
        progress.progress(1.0)
        st.session_state.batch = key + 1
        st.session_state.notices = notices
        st.rerun()


def information(api, uid):
    data = result(
        "extracted",
        uid,
        st.button("Extract key information", icon=":material/data_object:"),
        lambda: api.call(f"documents/{uid}/information"),
        "Finding names, dates and measurements…",
    )
    if data:
        counts = data["counts"]
        group = st.selectbox(
            "Category", list(counts), format_func=lambda k: f"{k.title()} ({counts[k]})"
        )
        if not data[group]:
            st.caption("No matches in this category.")
        if counts[group] > len(data[group]):
            st.caption(f"Showing the first {len(data[group])} matches.")
        for entry in data[group]:
            text(
                " · ".join(
                    v for v in (entry["value"], entry.get("kind"), entry.get("meaning")) if v
                )
            )
            source(entry["source"])


def show(api, docs):
    title("Documents", "Upload PDFs, inspect their contents and manage your local index.")
    with st.container(key="panel_upload"):
        upload(api)
    for level, message in st.session_state.pop("notices", []):
        getattr(st, level)(literal_notice(message))
    st.subheader(f"Library · {len(docs)}")
    if not docs:
        st.caption("Your indexed PDFs will appear here.")
        return
    names = labels(docs)
    search = (
        st.text_input(
            "Search library",
            placeholder="Search by filename or title",
            icon=":material/search:",
            label_visibility="collapsed",
        )
        .strip()
        .casefold()
    )
    matched = [d for d in docs if search in (d["filename"] + " " + d["title"]).casefold()]
    if not matched:
        st.info("No matching documents.")
        return
    page = (
        st.number_input("Library page", 1, (len(matched) + 9) // 10, 1) if len(matched) > 10 else 1
    )
    subset = matched[(page - 1) * 10 : page * 10]
    rows = []
    for d in subset:
        rows.append(
            f'<div class="docrow"><span class="symbol">description</span>'
            f'<div><b>{escape(names[d["id"]])}</b><div class="muted">'
            f"{d['page_count']} pages · {d['chunk_count']} chunks · {d['size_bytes'] / 1024:,.1f} KB"
            f' · {stamp(d["created_at"])}</div></div><span class="chip">Indexed</span></div>'
        )
    st.html('<div class="panel">' + "".join(rows) + "</div>")
    with st.container(key="panel_manage"):
        uid = choose({d["id"]: names[d["id"]] for d in subset}, "Manage document")
        selected = next(d for d in subset if d["id"] == uid)
        with st.expander("Document metadata", icon=":material/info:"):
            st.json(selected)
        if st.toggle("Preview page text", key=f"preview_{uid}"):
            n = st.number_input("Page", 1, selected["page_count"], 1, key=f"page_{uid}")
            text(api.call(f"documents/{uid}/pages/{n}")["text"] or "No text on this page.")
        with st.container(horizontal=True):
            jump("Ask this PDF", "AI Chat", "forum", "ask_doc", thread=None, scope=uid)
            st.link_button(
                "Original PDF",
                str(api.client.base_url) + f"/api/v1/documents/{uid}/file",
                icon=":material/download:",
            )
        information(api, uid)
        with st.expander("Delete document", icon=":material/delete:"):
            st.warning(
                "Deleting this PDF also removes its index, scoped chats and answers citing it."
            )
            confirmed = st.checkbox("I understand this cannot be undone", key=f"confirm_{uid}")
            if st.button("Delete permanently", key=f"delete_{uid}", disabled=not confirmed):
                api.call(f"documents/{uid}", "DELETE")
                for key in (
                    "extracted",
                    "brief",
                    "pairs",
                    "report",
                    "live_eval",
                    "retrieval",
                    "scope",
                    "thread",
                ):
                    st.session_state.pop(key, None)
                st.session_state.notices = [("success", "Document deleted.")]
                st.rerun()
