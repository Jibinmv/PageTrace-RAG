"""Shared shell, safe text rendering and source components."""

import re
from base64 import b64encode
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

HERE = Path(__file__).parent
PAGES = [
    ("Dashboard", "space_dashboard"),
    ("Documents", "folder_open"),
    ("AI Chat", "forum"),
    ("Summaries", "article"),
    ("Compare", "compare_arrows"),
    ("Research", "travel_explore"),
    ("Evaluation", "monitoring"),
]
LOGO = """<svg viewBox="0 0 42 42" width="40" height="40" aria-hidden="true">
<rect width="42" height="42" rx="12" fill="#6052E5"/>
<path d="M9 13L20 8L33 13L21 19Z" fill="white"/>
<path d="M9 18L21 24L33 18V23L21 29L9 23Z" fill="#d8d5ff"/>
<path d="M9 27L21 33L33 27" fill="none" stroke="white" stroke-width="2.3" stroke-linejoin="round"/>
</svg>"""


def go(page, **state):
    st.session_state.update(page=page, **state)


def jump(label, page, icon, key, primary=False, **state):
    st.button(
        label,
        key=key,
        icon=f":material/{icon}:",
        type="primary" if primary else "secondary",
        on_click=go,
        args=(page,),
        kwargs=state,
    )


def shell():
    art = b64encode((HERE / "library.svg").read_bytes()).decode()
    st.html(f'<style>.stApp{{--art:url("data:image/svg+xml;base64,{art}")}}</style>')
    st.html(HERE / "style.css")
    current = st.session_state.setdefault("page", "Dashboard")
    with st.sidebar:
        st.html(f'<div class="brand">{LOGO}<span>PageTrace</span></div>')
        for i, (page, icon) in enumerate(PAGES):
            if i in (0, 3):
                section = "Workspace" if i == 0 else "Analysis"
                st.html(f'<div class="navlabel">{section}</div>')
            st.button(
                page,
                icon=f":material/{icon}:",
                type="primary" if page == current else "tertiary",
                key=f"nav_{i}",
                on_click=go,
                args=(page,),
                width="stretch",
            )
        st.html(
            '<div class="sidefoot"><b>Local workspace</b><br>Files stay on this computer.</div>'
        )
        st.caption("Choose a theme in the top-right menu.")
    return current


def title(name, caption):
    st.html(f'<div class="heading"><h1>{escape(name)}</h1><p>{escape(caption)}</p></div>')


def text(value, css="copy"):
    st.html(f'<div class="{css}">{escape(str(value))}</div>')


def literal_notice(message):
    """Keep filenames and server error details literal in Streamlit Markdown alerts."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|~$])", r"\\\1", " ".join(str(message).split()))


def stamp(value):
    return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y · %H:%M")


def labels(docs):
    names = Counter(d["filename"] for d in docs)
    return {
        d["id"]: d["filename"] + (f" · {d['id'][:8]}" if names[d["filename"]] > 1 else "")
        for d in docs
    }


def choose(names, label="Document", key=None):
    return st.selectbox(label, list(names), format_func=names.get, key=key)


def require(docs, n=1):
    if len(docs) < n:
        st.info(
            "Upload a PDF to get started." if n == 1 else "Add at least two PDFs to compare them."
        )
        jump("Upload PDFs", "Documents", "upload", "empty_docs", True)
        st.stop()


def source(item, body=None, *, highlight=False):
    filename = escape(item["filename"])
    quote = escape(body if body is not None else item["quote"])
    marker = " &nbsp; · &nbsp; Model highlight" if highlight else ""
    st.html(
        f'<div class="source"><b>{filename} &nbsp; · &nbsp; p. {item["page_number"]}{marker}</b>'
        f"<div>{quote}</div></div>"
    )


def stats(items):
    cards = []
    for i, (label, value, icon) in enumerate(items):
        cards.append(
            f'<div class="stat tone{i}"><span class="symbol">{icon}</span>'
            f'<div><div class="metriclabel">{escape(label)}</div><strong>{escape(str(value))}</strong></div></div>'
        )
    st.html('<div class="stats">' + "".join(cards) + "</div>")


def result(key, signature, action, run, message):
    """Keep results through widget reruns, scoped to the exact submitted inputs."""
    if action:
        st.session_state.pop(key, None)
        with st.spinner(message, show_time=True):
            st.session_state[key] = (signature, run())
    saved = st.session_state.get(key)
    if saved and saved[0] == signature:
        return saved[1]
