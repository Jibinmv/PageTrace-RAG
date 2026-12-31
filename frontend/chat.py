"""The backend owns conversation IDs, scope, turn order and history."""

import streamlit as st

from frontend.ui import choose, labels, require, source, stamp, text, title


def view_turn(api, turn, index):
    text(turn["question"], "question")
    with st.chat_message("assistant", avatar=":material/layers:"):
        text(turn["answer"])
        metrics = turn["metrics"]
        text(
            f"{stamp(turn['created_at'])}  ·  {metrics['total_ms'] / 1000:.2f} s  ·  {metrics['retrieved']} retrieved",
            "muted",
        )
        for item in turn["citations"]:
            source(item)
        ids = turn["retrieved_chunk_ids"]
        if ids:
            if st.toggle("Show retrieved chunks", key=f"chunk_{turn['conversation_id']}_{index}"):
                chunks = api.call("workspace/chunks", params={"ids": ids})
                cited = {s["chunk_id"] for s in turn["citations"]}
                for row in chunks:
                    text(
                        f"Rank {row['rank']}"
                        + (" · Cited" if row["id"] in cited else " · Retrieved"),
                        "muted",
                    )
                    source(row, row["text"])
                if len(chunks) != len(ids):
                    st.caption("Some retrieved documents have since been deleted.")
        elif metrics["retrieved"]:
            st.caption("This older conversation only saved cited evidence.")


def show(api, docs):
    title("AI Chat", "Ask about your PDFs and inspect the passages behind each answer.")
    threads = api.pages("conversations")
    by_id = {c["id"]: c for c in threads}
    names = {None: "All documents", **labels(docs)}
    current = st.session_state.get("thread")
    if current not in by_id:
        current = None
    if st.session_state.get("history") and st.session_state.history not in by_id:
        st.session_state.pop("history", None)
    choices = {None: "New conversation"}
    for c in threads:
        choices[c["id"]] = (
            f"{names.get(c['document_id'], 'PDF')} · {stamp(c['created_at'])} · {c['turns']} Q · {c['id'][:6]}"
        )
    if "history" not in st.session_state or st.session_state.get("active_thread") != current:
        st.session_state.history = current
        st.session_state.active_thread = current
    with st.container(key="panel_chat"):
        left, right = st.columns([3, 1], vertical_alignment="bottom")
        with left:
            cid = choose(choices, "Chat history", key="history")
            st.session_state.thread = cid
            st.session_state.active_thread = cid
        with right:
            if st.button("New chat", icon=":material/add:", width="stretch"):
                st.session_state.thread = None
                st.session_state.scope = None
                st.session_state.pop("scope_picker", None)
                st.rerun()
        left, right = st.columns([3, 1])
        with left:
            if cid:
                scope = by_id[cid]["document_id"]
                text("Document scope", "muted")
                text(names.get(scope, "Unavailable document"))
            else:
                initial = st.session_state.pop("scope", None)
                if initial in names and initial:
                    st.session_state.scope_picker = initial
                scope = choose(names, "Document scope", "scope_picker")
        with right:
            k = st.number_input("Top k", 1, 10, 4, key="chat_k")
    if cid:
        count = by_id[cid]["turns"]
        window = st.session_state.get(f"window_{cid}", 10)
        if window < count and st.button("Show earlier questions"):
            st.session_state[f"window_{cid}"] = window + 10
            st.rerun()
        turns = []
        for offset in range(0, min(window, count), 100):
            turns = (
                api.call(
                    f"conversations/{cid}",
                    params={"limit": min(100, window - offset), "offset": offset},
                )
                + turns
            )
        for i, turn in enumerate(turns):
            view_turn(api, turn, i + count - len(turns))
    else:
        st.caption("Start a conversation, or select a saved chat to ask a follow-up.")
    require(docs)
    if prompt := st.chat_input("Ask a question about your documents…", max_chars=500):
        text(prompt, "question")
        with st.spinner("Retrieving passages and checking the evidence…", show_time=True):
            turn = api.post(
                "chat", question=prompt, conversation_id=cid, document_id=scope, top_k=k
            )
        st.session_state.thread = turn["conversation_id"]
        st.rerun()
