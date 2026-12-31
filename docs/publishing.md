# Publishing to GitHub

The intended repository name is **PageTrace-RAG**. The commands below are for the owner. Publication requires separate approval.

## Local verification

On 31 December 2026 the Windows regression command in the [README](../README.md) passed dependency, lint and formatting checks. Pytest reported **115 passed in 400.37 seconds**. The corresponding local JUnit file, `logs/phase6-20261231-204631-903.xml`, lists zero failures, errors or skips. Historical benchmarks and the resource profile are preserved in [Phase 6](phase-6-results.md). They were not rerun for this branding change.

An isolated checkout named `PageTrace-RAG` used a fresh Python 3.12.8 environment, a populated pip cache and newly downloaded MiniLM files. Both SHA-256 checks passed. Ollama was running with `llama3.2:1b` installed, so the optional model pull was skipped. The launchers, three loopback links, OpenAPI snapshot and light and dark dashboard checks passed. The local test did not install Ollama or Python, start Docker or contact a GitHub remote.

The [eight screenshots](screenshots/README.md) came from a headless Edge session using four synthetic PDFs. The Juniper conversation produced quotations checked against pages 2 and 3 of the original PDF. A subsequent request in the same thread for the director's name returned insufficient evidence with no citation. Mermaid 11.17.2 rendered both README diagrams locally. GitHub-hosted rendering remains untested.

The sidebar and browser title use PageTrace. Older fixtures still include the original test author label, and the existing `FOLIO_API_PORT` environment variable remains valid. The physical development folder stays unchanged.

## 1. Review the release

- Run [Windows verification](installation.md) and review the [release record](phase-7-results.md).
- Decide visibility. Start private if there is any uncertainty. Review the distribution terms of PyMuPDF, model weights and other dependencies before redistributing. No project license has been chosen.
- Inspect screenshots, transcripts, PDF examples, benchmark files and historical documentation. They include synthetic text and local test metadata. Never stage private uploads, model files, access tokens, exports or local logs.
- The supplied author credit includes a name and college. Review that attribution before making the repository public.
- Confirm the release contains only the intended files. Ignore rules are a safety net and do not protect already-tracked files. Do not use `git add -f`.
- Install Git if needed and make sure your local Git author identity and GitHub sign-in are configured. Keep credentials out of repository URLs.

## 2. Stage locally

From PowerShell, use `git init` only for a new repository. The path below is the original development folder. For a clone, open its actual root instead. In an existing repository inspect its root, current branch and remotes before making any changes.

```powershell
Set-Location C:\AI-Powered-Document-Intelligence
git init -b main
git add -- .gitignore .gitattributes .dockerignore .streamlit/config.toml Dockerfile compose.yaml README.md config.toml pyproject.toml requirements.txt requirements backend frontend scripts tests docs evaluation
git status --short
git diff --cached --check
git diff --cached --stat
git ls-files -- data models logs .cache .venv .env .streamlit/secrets.toml
git ls-files -- "*.pdf"
git diff --cached
```

Expect no output for the private-path check. The PDF list should contain exactly `docs/phase6-qa/Juniper.pdf` and `docs/phase6-qa/Orchid.pdf`. Stop and review any unexpected files, whitespace errors or secrets. Inspect binary files separately. After your review, create the local commit.

```powershell
git commit -m "Add PageTrace document intelligence and research assistant"
git status --short
```

## 3. Publish only after explicit authorization

Create an empty GitHub repository named `PageTrace-RAG` without a generated README, license or ignore file. Replace `YOUR_ACCOUNT` with the owner. Use these commands only for a new remote after approving the destination and visibility. See [GitHub's instructions for local projects](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github).

```powershell
git remote add origin https://github.com/YOUR_ACCOUNT/PageTrace-RAG.git
git remote -v
git push -u origin main
```

Confirm the owner and URL before the push. If `origin` already exists, inspect it first. Avoid force pushing. After publication inspect the README, screenshots and diagram on GitHub and repeat setup from a clean clone.
