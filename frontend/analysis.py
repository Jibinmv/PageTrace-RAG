"""Present Phase 4 responses without reimplementing document analysis."""

import streamlit as st

from frontend.ui import choose, labels, require, result, source, text, title


def summary(api, docs):
    title("Summaries", "Choose a reading format and review the supporting pages.")
    require(docs)
    modes = {
        "full": "Full document",
        "sections": "By section",
        "key_points": "Key points",
        "executive": "Executive",
    }
    with st.container(key="panel_summary"):
        uid = choose(labels(docs), key="summary_doc")
        mode = st.radio("Format", list(modes), format_func=modes.get, horizontal=True)
        maximum = 3 if mode in ("sections", "executive") else 15
        limit = st.number_input(
            "Points per section" if mode == "sections" else "Maximum points",
            1,
            maximum,
            min(6, maximum),
            key=f"limit_{mode}",
        )
        action = st.button("Generate summary", type="primary", icon=":material/auto_awesome:")
    data = result(
        "brief",
        (uid, mode, limit),
        action,
        lambda: api.post(f"documents/{uid}/summary", mode=mode, max_points=limit),
        "Reading pages and selecting passages…",
    )
    if not data:
        return
    st.subheader(modes[mode])
    st.caption(f"{data['pages_read']} pages reviewed · {data['sections_read']} sections")
    highlight = data["model_highlight"]
    if mode == "sections":
        for group in data["sections"]:
            text(group["section"])
            for item in group["points"]:
                source(item, highlight=item == highlight)
    else:
        for i, item in enumerate(data["points"], 1):
            source(
                item,
                (f"{i}. " if mode == "key_points" else "") + item["quote"],
                highlight=item == highlight,
            )
    st.download_button(
        "Download summary",
        data["summary"],
        "summary.txt",
        "text/plain",
        icon=":material/download:",
        on_click="ignore",
    )


def multi(docs, key):
    names = labels(docs)
    ids = st.multiselect(
        "Documents",
        list(names),
        format_func=names.get,
        max_selections=8,
        placeholder="Choose up to eight PDFs",
        key=key,
    )
    return names, ids


def compare(api, docs):
    title("Compare", "Review agreements, differences and possible conflicts across PDFs.")
    require(docs, 2)
    with st.container(key="panel_compare"):
        names, ids = multi(docs, "compare_docs")
        n = st.number_input("Results per category and pair", 1, 12, 5)
        action = st.button(
            "Compare documents",
            type="primary",
            icon=":material/compare_arrows:",
            disabled=len(ids) < 2,
        )
    data = result(
        "pairs",
        (ids, n),
        action,
        lambda: api.post("compare", document_ids=ids, max_results=n),
        "Aligning statements across documents…",
    )
    if not data:
        return
    pair = st.selectbox(
        "Document pair",
        data["pairs"],
        format_func=lambda p: "  ↔  ".join(names[x] for x in p["documents"]),
    )
    for uid in pair["documents"]:
        counts = data["coverage"][uid]
        text(
            f"{names[uid]} · {counts['compared']} of {counts['total']} statements compared", "muted"
        )
    if pair["status"] != "compared":
        st.warning("There was too little evidence to compare this pair.")
        return
    groups = {
        "similarities": "Similarities",
        "differences": "Differences",
        "conflicts": "Possible conflicts",
    }
    tabs = st.tabs([f"{v} ({len(pair[g])})" for g, v in groups.items()])
    for tab, key in zip(tabs, groups, strict=True):
        with tab:
            if key == "conflicts" and pair[key]:
                st.warning("Review both passages before treating a difference as a contradiction.")
            if not pair[key]:
                st.caption("No matches in this category.")
            for match in pair[key]:
                text(match["reason"])
                cols = st.columns(len(match["sources"]))
                for col, item in zip(cols, match["sources"], strict=True):
                    with col:
                        source(item)


def research(api, docs):
    title("Research", "Investigate a question across sources and export a cited report.")
    require(docs)
    with st.container(key="panel_research"):
        names, ids = multi(docs, "research_docs")
        question = st.text_area(
            "Research question",
            max_chars=500,
            height=105,
            placeholder="What changed across these studies, and where do their findings disagree?",
        )
        with st.expander("Research settings"):
            parts = st.text_area("Optional subquestions · one per line, up to four", max_chars=964)
            k = st.number_input("Top k per document", 1, 10, 4)
        aspects = [line.strip() for line in parts.splitlines() if line.strip()]
        action = st.button(
            "Generate report",
            type="primary",
            disabled=not ids or len(question.strip()) < 2,
            icon=":material/travel_explore:",
        )
    data = result(
        "report",
        (ids, question, aspects, k),
        action,
        lambda: api.post("research", question=question, document_ids=ids, aspects=aspects, top_k=k),
        "Checking each document and assembling the report…",
    )
    if not data:
        return
    if not data["grounded"]:
        st.warning("The selected documents did not supply enough evidence.")
    answer, notes, report = st.tabs(["Findings", "Research notes", "Cited report"])
    with answer:
        if data["model_highlight"]:
            text("Key finding", "muted")
            source(data["model_highlight"])
        text(data["answer"])
    with notes:
        for note in data["notes"]:
            text(note["topic"], "question")
            for item in note["findings"]:
                source(item)
            for link in note["relationships"]:
                text(
                    link["reason"]
                    + " · "
                    + " / ".join(
                        f"{s['filename']}, p. {s['page_number']}" for s in link["sources"]
                    ),
                    "muted",
                )
            if note["missing_documents"]:
                text(
                    "No matching evidence in "
                    + ", ".join(names[i] for i in note["missing_documents"]),
                    "muted",
                )
    with report:
        # Keep PDF-provided Markdown inert in the browser.
        text(data["report_markdown"])
        st.download_button(
            "Download Markdown",
            data["report_markdown"],
            "research-report.md",
            "text/markdown",
            icon=":material/download:",
            on_click="ignore",
        )
