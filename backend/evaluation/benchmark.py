"""Run the labelled public fixture locally in a fresh, isolated library."""

import argparse
import csv
import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pymupdf
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.config import ROOT, settings
from backend.evaluation.metrics import Case, Evaluation, Reference, evaluate, norm
from backend.main import create_app

DATA = ROOT / "evaluation"


def fixture(client, dataset="questions.csv"):
    documents = {}
    for name, pages in json.loads((DATA / "corpus.json").read_text(encoding="utf-8")).items():
        with pymupdf.open() as pdf:
            for page in pages:
                if pdf.new_page().insert_textbox((45, 55, 550, 775), page, fontsize=12) < 0:
                    raise ValueError("Benchmark page is too long")
            binary = pdf.tobytes()
        original = PdfReader(BytesIO(binary))
        for number, page in enumerate(pages):
            if norm(original.pages[number].extract_text()) != norm(page):
                raise ValueError("Source PDF did not preserve its label text")
        response = client.post(
            "/api/v1/documents", files={"file": (name, binary, "application/pdf")}
        )
        documents[name] = response.raise_for_status().json()["id"]
    cases = []
    with (DATA / dataset).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            refs = []
            if row["document"]:
                refs.append(
                    Reference(
                        document_id=documents[row["document"]],
                        page_number=int(row["page"]),
                        evidence=row["evidence"],
                    )
                )
            cases.append(
                Case(
                    question=row["question"],
                    references=refs,
                    expected_answer=row["expected_answer"] or None,
                )
            )
    return Evaluation(cases=cases)


def save(report, directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = directory / f"benchmark-{stamp}.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Local RAG benchmark",
        "",
        f"Model `{report['model']}` with top-k {report['top_k']}.",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
    ]
    lines.extend(
        f"| {key.replace('_', ' ')} | {value} |" for key, value in report["summary"].items()
    )
    lines += [
        "",
        "## Per-question results",
        "",
        "| Question | Expected | Returned | First relevant rank | ms | Correct |",
        "| --- | --- | --- | ---: | ---: | --- |",
    ]
    for row in report["results"]:
        lines.append(
            f"| {row['question']} | {row['expected'] or 'Abstain'} | {row['answer']} | "
            f"{row['rank'] or '-'} | {row['latency_ms']} | {'Yes' if row['correct'] else 'No'} |"
        )
    target.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--holdout", action="store_true", help="Run the separately labelled question set."
    )
    dataset = "holdout.csv" if parser.parse_args().holdout else "questions.csv"
    work = ROOT / ".cache/evaluation" / uuid4().hex
    cfg = settings(data_dir=work / "data", log_dir=work / "logs")
    # In the isolated benchmark only, reuse CPU weights between successive requests.
    cfg = cfg.model_copy(update={"ollama": cfg.ollama.model_copy(update={"keep_alive": 15})})
    with TestClient(create_app(cfg)) as client:
        request = fixture(client, dataset)

        def progress(i, row):
            print(
                f"{i}/{len(request.cases)} correct={row['correct']} ms={row['latency_ms']}",
                flush=True,
            )

        report = evaluate(client.app.state.library, request, progress)
        report["dataset"] = dataset
        assert client.get("/api/v1/conversations").json() == []
        report["keep_alive_seconds"] = cfg.ollama.keep_alive
    print(json.dumps(report["summary"], indent=2))
    print(save(report, DATA / "reports"))


if __name__ == "__main__":
    main()
