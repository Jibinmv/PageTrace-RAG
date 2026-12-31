"""Display measured Phase 4 reports and submit new labels to FastAPI."""

import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from frontend.ui import choose, labels, require, result, stats, text, title

REPORTS = Path(__file__).resolve().parents[1] / "evaluation" / "reports"


def percent(v):
    return "N/A" if v is None else f"{v:.1%}"


def display(data):
    s = data["summary"]
    st.caption(
        f"{data['model']} · Top {data['top_k']} · {s['answerable']} answerable · {s['answered']} answered"
    )
    stats(
        [
            ("Questions", s["questions"], "quiz"),
            ("Accuracy", percent(s["overall_accuracy"]), "task_alt"),
            ("Faithfulness", percent(s["extractive_faithfulness"]), "verified"),
            ("Median latency", f"{s['median_latency_ms'] / 1000:.2f} s", "schedule"),
        ]
    )
    left, right = st.columns(2)
    with left, st.container(key="panel_relevance"):
        st.subheader("Evidence quality")
        for label, key in [
            ("Retrieval hit rate", "hit_at_k"),
            ("Mean reciprocal rank", "mrr"),
            ("Context precision", "context_precision"),
            ("Context recall", "context_recall"),
            ("Answer accuracy", "answer_accuracy"),
            ("Abstention accuracy", "abstention_accuracy"),
        ]:
            v = s[key]
            if v is None:
                st.caption(label + " · N/A")
            else:
                st.progress(
                    float(v),
                    text=f"{label} · {v:.3f}" if key == "mrr" else label + " · " + percent(v),
                )
    rows = data["results"]
    with right, st.container(key="panel_latency"):
        st.subheader("Response time")
        text(f"Median retrieval   ·   {s['median_retrieval_ms']:,.1f} ms")
        text(f"95th percentile   ·   {s['p95_latency_ms'] / 1000:.2f} s")
        peak = max(1, max(r["latency_ms"] for r in rows))
        bars = []
        for i, r in enumerate(rows, 1):
            ms = float(r["latency_ms"])
            color = "var(--accent)" if r["correct"] else "var(--amber)"
            bars.append(
                f'<div title="Q{i} · {ms:.1f} ms" style="flex:1;max-width:32px;height:{max(1, 100 * ms / peak):.2f}%;background:{color};border-radius:4px 4px 0 0"></div>'
            )
        st.html(
            f'<div class="muted">{peak / 1000:.2f} s</div><div style="height:144px;display:flex;align-items:end;gap:3px;border-bottom:1px solid var(--edge)">'
            + "".join(bars)
            + '</div><div class="muted">0 s · Questions in run order</div>'
        )
        st.caption("Purple bars show correct responses. Amber bars mark misses.")
    st.caption(
        "Faithfulness checks exact quotes and citations. A correctly quoted passage may still be irrelevant."
    )
    st.subheader("Question results")
    if st.checkbox("Only show misses"):
        rows = [r for r in rows if not r["correct"]]
    if rows:
        q = st.selectbox(
            "Inspect question", range(len(rows)), format_func=lambda i: rows[i]["question"]
        )
        row = rows[q]
        text("Correct" if row["correct"] else "Miss", "question")
        text(row["answer"])
        text("Expected · " + (row["expected"] or "Abstain"), "muted")
        text(
            f"Relevant rank · {row['rank'] or '—'}    |    Retrieval · {row['retrieval_ms']:.1f} ms    |    Total · {row['latency_ms']:.1f} ms",
            "muted",
        )
        with st.expander("Evidence and scoring details"):
            st.json(row)
    else:
        st.caption("No misses in this run.")
    st.download_button(
        "Download results",
        json.dumps(data, indent=2, ensure_ascii=False),
        "evaluation.json",
        "application/json",
        on_click="ignore",
        icon=":material/download:",
    )


def saved():
    options = {}
    for path in sorted(REPORTS.glob("benchmark-*.json"), reverse=True):
        try:
            when = datetime.strptime(path.stem, "benchmark-%Y%m%d-%H%M%S-%f")
            with path.open(encoding="utf8") as f:
                count = json.load(f)["summary"]["questions"]
            options[path.name] = f"{when:%d %b %Y · %H:%M:%S} · {count} questions"
        except (ValueError, KeyError, TypeError, OSError):
            st.warning("Skipped an unreadable benchmark file.")
    if not options:
        st.info("No saved reports yet. Run the local benchmark or evaluate a question.")
        return
    selected = choose(options, "Saved benchmark")
    st.caption(
        "Isolated test PDFs · These questions informed development. Scores describe that run only."
    )
    with (REPORTS / selected).open(encoding="utf8") as f:
        display(json.load(f))


def live(api):
    docs = api.pages("documents")
    require(docs)
    with st.container(key="panel_case"):
        st.caption(
            "Test a labelled question across the current library. This will leave your chats unchanged."
        )
        question = st.text_input("Test question", max_chars=500)
        negative = st.checkbox("The documents do not answer this question")
        case = {"question": question}
        if not negative:
            uid = choose(labels(docs), "Reference document")
            page = st.number_input(
                "Reference page", 1, next(d["page_count"] for d in docs if d["id"] == uid), 1
            )
            with st.expander("Reference page text"):
                text(api.call(f"documents/{uid}/pages/{page}")["text"])
            evidence = st.text_area("Exact evidence from the page", max_chars=500)
            expected = st.text_input("Expected answer text", max_chars=500)
            case.update(
                expected_answer=expected,
                references=[dict(document_id=uid, page_number=page, evidence=evidence)],
            )
        k = st.number_input("Retrieval depth", 1, 10, 4)
        valid = question.strip() and (negative or (expected.strip() and evidence.strip()))
        action = st.button(
            "Evaluate question", type="primary", disabled=not valid, icon=":material/play_arrow:"
        )
    data = result(
        "live_eval",
        (case, k),
        action,
        lambda: api.post("evaluations", cases=[case], top_k=k),
        "Running retrieval and scoring the response…",
    )
    if data:
        display(data)


def show(api):
    title("RAG evaluation", "Inspect benchmark scores and check evidence against your library.")
    mode = st.radio(
        "Evaluation mode",
        ["Benchmark reports", "Live evaluation"],
        horizontal=True,
        label_visibility="collapsed",
    )
    if mode == "Live evaluation":
        live(api)
    else:
        try:
            saved()
        except (OSError, ValueError, KeyError, TypeError):
            st.error("The selected report is incomplete or unreadable. Choose another benchmark.")
