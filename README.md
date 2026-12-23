<p align="center">
  <img src="assets/full_logo.png" alt="Job Journal" width="240" />
</p>

<p align="center">
  <strong>Local-first desktop app for managing career experiences, tracking job applications, and generating tailored resumes &amp; cover letters.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue?logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/UI-Flet-orange" alt="Flet" />
  <img src="https://img.shields.io/badge/AI-LangGraph%20%2B%20Pydantic-4A6FA5" alt="LangGraph + Pydantic" />
  <img src="https://img.shields.io/badge/code%20style-ruff-000000?logo=ruff&logoColor=white" alt="Ruff" />
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey" alt="Cross-platform" />
</p>

<p align="center">
  <a href="#features">Features</a> &bull;
  <a href="#quick-start">Quick Start</a> &bull;
  <a href="#data-storage--privacy">Storage &amp; Privacy</a> &bull;
  <a href="#project-structure">Architecture</a> &bull;
  <a href="#building-desktop-releases">Releases</a>
</p>

---

## Features

- **Experience Library:** Write and organize work history, projects, education, courses, extracurriculars, and teams as Markdown + JSON documents in a folder you own. Supports nested experiences, inline image uploads, wikilink suggestions, autosave, and optional **GitHub Sync** (OAuth device flow).
- **Application Tracker:** Track roles on a Kanban board (`Saved`, `Applied`, `Interviewing`, `Offer`) with a `Rejected` archive view, deadlines, notes, and pasted job descriptions.
- **AI Document Generation:** Parse job postings and generate tailored **Resumes** (via a parallel **LangGraph** DAG with bounded concurrency) and **Cover Letters** grounded strictly in your real experiences.
  - Background FIFO generation queue (up to 3 queued/running tasks) with live progress in the sidebar.
  - No heuristic or template fallbacks — missing/failing AI calls surface explicit errors.
- **Conversational Document Builder:** Click any line on the generated resume or cover letter to edit directly (with undo/redo), or chat with a **LangGraph tool-calling editing agent** that searches your experiences and applies validated, immutable edits. The paper locks while the AI is editing so manual edits can't be overwritten.
- **Clean Exports:** Export resumes and cover letters to **DOCX** (`python-docx`) or **PDF** (`PyMuPDF`) with matching typography and layout via a native Save File dialog.
- **Custom Prompts & Usage Tracking:** Edit all 8 system prompts (JD parser, rankers, writers, editing agent) and inspect cumulative token usage under **Settings → Advanced**.

---

## Quick Start

### 1. Create a virtual environment and install dependencies

```bash
python3.11 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -e ".[dev]"
```

*(Or with `uv`: `uv pip install --python ./venv/bin/python -e ".[dev]"`.)*

### 2. Launch the app

```bash
python -m src
```

### 3. Configure an AI endpoint (optional for browsing/editing experiences)

Open **Settings → AI Pipeline** and enter any OpenAI-compatible endpoint:
- **Base URL** (e.g. OpenAI, Gemini OpenAI-compatible URL, Groq, or a local server like `http://localhost:11434/v1`)
- **Model** name
- **API Key** (optional for `localhost` / local endpoints)

API keys are stored securely in your **OS Keychain** (`keyring`) — never in plaintext `settings.json` and never read from environment variables.

---

## Data Storage & Privacy

| Data | Dev path | Installed app path | Synced to GitHub? |
|---|---|---|---|
| **Experiences** | `experiences/` (or custom folder) | `<AppData>/experiences/` | Optional (Push/Pull) |
| **Applications DB** | `data/applications.db` (or custom folder) | `<AppData>/applications.db` | No (local only) |
| **Settings & token usage** | `data/settings.json` | `<AppData>/settings.json` | No (local only) |
| **Custom prompt overrides** | `data/prompts/` | `<AppData>/prompts/` | No (local only) |
| **LLM API key** | OS Keychain (`job-journal`) | OS Keychain (`job-journal`) | No |
| **Exported PDF / DOCX** | `output/` | `~/Documents/JobJournal` | No |

`<AppData>` resolves to:
- **macOS:** `~/Library/Application Support/JobJournal`
- **Windows:** `%APPDATA%\JobJournal`
- **Linux:** `$XDG_DATA_HOME/JobJournal` (default `~/.local/share/JobJournal`)

Both the **Experiences Folder** and **Applications Database Folder** can be changed in **Settings**.

---

## Project Structure

```text
src/
├── __main__.py                 # Entry point (`python -m src` / `flet build`)
├── application/                # Flet desktop UI (calls only backend.api)
│   ├── app.py                  # Shell, sidebar, background task queue, pickers
│   ├── ui/                     # Tokens, components, markdown blocks, async helper
│   └── views/                  # Applications, Builder, Experiences, Profile, Settings
└── backend/                    # Headless backend (zero flet/UI imports)
    ├── api.py                  # JobJournalAPI facade
    ├── models.py               # Unified Pydantic v2 domain models
    ├── errors.py               # AIError, AIConfigError, AIAuthError, AIRateLimitError
    ├── resources.py            # Dev vs packaged path resolution
    ├── codecs.py               # Formatting/slug/date/link helpers
    ├── storage/                # SQLite applications, JSON settings, OS keychain, experiences
    ├── github/                 # GitHub OAuth device flow & push/pull sync
    ├── ai/
    │   ├── client.py           # Single LLMClient (concurrency=2, retries, token tracking)
    │   ├── schemas.py          # Structured LLM output schemas
    │   ├── ranker.py           # Prompt-driven relevance ranking
    │   ├── sections.py         # JD parsing & resume section builders
    │   ├── cover_letter.py     # Cover letter generator
    │   ├── graph.py            # LangGraph resume generation DAG
    │   └── agent/              # LangGraph tool-calling editing agent & Pydantic ops
    ├── export/                 # Shared style constants, DOCX template, PDF renderer
    └── prompts/                # Default prompt templates (.prompt)

assets/                         # App logos & icon (required at repo root for bundling)
tests/                          # Isolated unit & integration tests (no live API calls)
.github/workflows/
├── ci.yml                      # Syntax check, Ruff lint, and unit tests on push/PR
└── release.yml                 # Cross-platform Flet builds on version tags (`v*`)
```

---

## Development & Testing

Run the full test suite (uses temporary directories, fake LLMs, and fake keyrings — no live API calls):

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
```

Lint backend and tests with **Ruff**:

```bash
ruff check src/backend tests
```

---

## Building Desktop Releases

### Automated builds (GitHub Actions)

Push a version tag to trigger cross-platform release builds via [`.github/workflows/release.yml`](.github/workflows/release.yml):

```bash
git tag v0.1.0
git push origin main v0.1.0
```

This creates a GitHub Release with:
- **macOS:** `JobJournal-macOS.dmg` (`arm64`, ad-hoc signed with entitlements preserved)
- **Windows:** `JobJournal-Windows.zip`
- **Linux:** `JobJournal-Linux.tar.gz`

### Building locally

**Prerequisites:**
- Python `3.11+`
- [Flutter](https://docs.flutter.dev/get-started/install) (stable channel)
- `flet-cli` (`pip install flet-cli`)
- **macOS:** Xcode Command Line Tools
- **Windows:** Visual Studio Build Tools with C++ desktop workload
- **Linux:** `clang cmake ninja-build pkg-config libgtk-3-dev liblzma-dev libstdc++-12-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev libmpv-dev mpv`

**1. Prepare the app icon (if not already present):**

```bash
cp assets/square_logo.png assets/icon.png
```

**2. Run `flet build` for your platform:**

```bash
# macOS (Apple Silicon)
flet build macos --yes --arch arm64 --module-name src.__main__ --project "Job Journal"

# Windows
flet build windows --yes --module-name src.__main__ --project "Job Journal"

# Linux
flet build linux --yes --module-name src.__main__ --project "Job Journal"
```

*(Outputs are placed under `build/<platform>/`.)*

> **macOS Gatekeeper note:** Ad-hoc signed builds show an "unidentified developer" warning on first launch. Right-click the app → **Open** (or allow it in **System Settings → Privacy & Security**). Keep `--preserve-metadata=entitlements` when re-signing so native folder pickers continue to work.
