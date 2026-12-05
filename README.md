# 🗂️ Sandboxed AI File Organizer Agent

An AI-powered file management agent built for **CS 4680 (Prompt Engineering)**. Rather than granting a Large Language Model direct shell access to a user's filesystem, this application decouples **probabilistic LLM planning** (`gemini-3.8-flash`) from **deterministic Python execution** using a custom Domain-Specific Language (DSL), a path-jailed sandbox workspace, and a human-in-the-loop safety gate.


## 🏗️ System Architecture

The agent follows a four-layer modular pipeline separating user interaction, LLM reasoning, command validation, and filesystem mutation:

```text
┌────────────────────┐     Natural Language      ┌──────────────────────────┐
│   Streamlit UI     │ ────────────────────────► │    LLM Planner Agent     │
│     (app.py)       │                           │     (llm_agent.py)       │
└─────────▲──────────┘                           └────────────┬─────────────┘
          │                                                   │
          │ Execution Status,                                 │ Raw DSL Plan
          │ ZIP Export & Audit Log                            ▼
┌─────────┴──────────┐     Validated Commands    ┌──────────────────────────┐
│ Deterministic Actor│ ◄──────────────────────── │ DSL Parser & Safety Gate │
│    (actor.py)      │                           │    (dsl_executor.py)     │
└────────────────────┘                           └──────────────────────────┘
'''

Prompt Engineering Techniques
To prevent hallucinated file paths or arbitrary code generation, llm_agent.py applies four structured prompt engineering strategies:

Persona & Role Assignment: Configures gemini-3.8-flash as a deterministic file-organization planner operating at low temperature (0.1) for repeatable command syntax.

Context Grounding: Injects a live snapshot of sandbox_workspace/—including relative paths, byte sizes, and the first 120 characters of text-based files (.txt, .md, .csv, .py, .json)—so files are classified by semantic content rather than file extension alone.

Strict DSL Grammar Constraints: Restricts model output to four line-by-line commands (MKDIR, RENAME, MOVE, DELETE) with double-quoted relative paths and # reasoning comments, stripping accidental Markdown fences.

Few-Shot Prompting: Supplies multi-step input/output examples demonstrating proper operation ordering (e.g., RENAME before MOVE) and safe handling of filenames containing spaces.

**Support DSL command**

```
    MKDIR "<folder_path>"                       # Create top-level or nested folders
    RENAME "<current_rel_path>" "<new_name>"    # Rename a file in place (filename only)
    MOVE "<source_rel_path>" "<dest_folder>"    # Move a file into a target folder
    DELETE "<target_rel_path>"                  # Remove a file or folder (requires confirmation)
```

Error Handling & Safety Checks
Path-Traversal Sandbox Jail (_safe_path): Every path is resolved against sandbox_workspace/ using os.path.commonpath(). Any attempt to escape the sandbox using ../ or leading slashes raises a Security Violation before touching disk.

Human-in-the-Loop Confirmation Gate: parse_and_validate_dsl() scans every generated plan for DELETE commands. When detected, the UI displays a warning banner and blocks deletion (status: BLOCKED) unless the user explicitly checks the confirmation box.

Pre-Execution Syntax Validation: Commands are parsed with shlex.split and checked against an allowlist (MKDIR, RENAME, MOVE, DELETE) and strict argument-count rules before execution begins.

API Rate-Limit Resilience: generate_dsl_plan() catches transient 429 (rate limit) and 503 (service unavailable) API errors and retries up to 3 times using exponential backoff (2s → 4s → 8s).

Persistent Audit Trail: Every SUCCESS, BLOCKED, and ERROR action is recorded with a UTC timestamp in audit.log.

**🚀 Local Setup & Installation**
**1. Clone the Repository**

```
    git clone [https://github.com/Shimpling/File_Organize_AI_Agent.git](https://github.com/Shimpling/File_Organize_AI_Agent.git)
    cd File_Organize_AI_Agent
```

**2. Create and Activate a Virtual Environment**
Windows (PowerShell):
```
    PowerShell

    python -m venv venv
    .\venv\Scripts\Activate.ps1
```
macOS / Linux / Git Bash:
```
    Bash

    python3 -m venv venv
    source venv/bin/activate
```

**3. Install Dependencies**
```
    Bash

    python -m pip install -r requirements.txt
```
**4. Configure Your Gemini API Key**
```
    Create a .env file in the project root directory and add your Google AI Studio API key:

    Code snippet
    your_api_key
```
**5. Run the Application**
```
    Bash
    streamlit run app.py
```
Open http://localhost:8501 in your browser, use the sidebar to load sample messy files (or upload your own), generate a DSL plan, confirm execution, and download organized_bundle.zip