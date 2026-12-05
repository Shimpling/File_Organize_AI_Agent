import os
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv

import actor
import dsl_executor
import llm_agent

load_dotenv()

st.set_page_config(
    page_title="Sandboxed AI File Organizer Agent",
    page_icon="🗂️",
    layout="wide",
)


def get_api_key() -> str:
    """Resolve Gemini API key from environment, Streamlit Cloud secrets, or sidebar input."""
    env_key = os.getenv("GEMINI_API_KEY", "")
    if env_key:
        return env_key
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return st.session_state.get("manual_api_key", "")


def init_session_state() -> None:
    defaults = {
        "initialized": False,
        "dsl_plan": "",
        "parsed_ops": [],
        "validation_errors": [],
        "has_destructive": False,
        "execution_results": [],
        "prompt_input": "Organize my files into clean category folders (School, Finance, Media) and delete temporary or backup files.",
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

    # Seed sample files on first launch so the workspace is immediately testable
    if not st.session_state.initialized:
        if not actor.DEFAULT_SANDBOX.exists() or not any(actor.DEFAULT_SANDBOX.iterdir()):
            actor.seed_sample_files()
        st.session_state.initialized = True


init_session_state()

# --- SIDEBAR: Configuration & Sandbox Controls ---
with st.sidebar:
    st.header("⚙️ Agent Controls")

    resolved_key = get_api_key()
    if resolved_key:
        st.success("Gemini API Key loaded")
    else:
        st.warning("No API Key found in .env or Secrets")
        st.text_input(
            "Enter Gemini API Key",
            type="password",
            key="manual_api_key",
            help="Get a free key from Google AI Studio.",
        )

    st.divider()
    st.subheader("🧪 Sandbox Workspace")

    if st.button("Reset & Load Sample Messy Files", use_container_width=True):
        actor.seed_sample_files()
        st.session_state.dsl_plan = ""
        st.session_state.parsed_ops = []
        st.session_state.validation_errors = []
        st.session_state.execution_results = []
        st.rerun()

    uploaded_files = st.file_uploader(
        "Upload custom files to sandbox",
        accept_multiple_files=True,
    )
    if uploaded_files:
        actor.DEFAULT_SANDBOX.mkdir(parents=True, exist_ok=True)
        for uf in uploaded_files:
            safe_name = Path(uf.name).name
            (actor.DEFAULT_SANDBOX / safe_name).write_bytes(uf.getbuffer())
        st.success(f"Uploaded {len(uploaded_files)} file(s) to sandbox.")

    st.divider()
    with st.expander("🧠 Prompt Engineering & Safety Design"):
        st.markdown(
            """
            - **Role & Grammar Constraints:** Forces `gemini-2.5-flash` to emit strict line-by-line DSL commands (`MKDIR`, `RENAME`, `MOVE`, `DELETE`).
            - **Few-Shot Prompting:** Provides multi-step examples including `#` reasoning comments and safe filename quoting.
            - **Context Grounding:** Injects live file metadata and text snippets before planning.
            - **Sandbox Jail + Confirmation Gate:** Blocks `../` traversal and requires explicit approval before any `DELETE` executes.
            """
        )

# --- MAIN HEADER ---
st.title("🗂️ Sandboxed AI File Organizer Agent")
st.caption("CS 4680 AI Agent Project — LLM Planner + Deterministic DSL Actor + Safety Gate")

col_left, col_right = st.columns([1.05, 1.15], gap="large")

# --- LEFT COLUMN: Live Workspace State & ZIP Export ---
with col_left:
    st.subheader("1. Sandboxed Workspace State")
    workspace_items = actor.list_workspace()

    if not workspace_items:
        st.info("Workspace is empty. Click **Reset & Load Sample Messy Files** in the sidebar.")
    else:
        tree_lines = ["sandbox_workspace/"]
        for item in workspace_items:
            depth = item["path"].count("/")
            indent = "    " * depth
            name = Path(item["path"]).name
            if item["type"] == "folder":
                tree_lines.append(f"{indent}├── 📁 {name}/")
            else:
                tree_lines.append(f"{indent}├── 📄 {name} ({item['size']} B)")

        st.code("\n".join(tree_lines), language="text")

        with st.expander("Inspect File Metadata & Content Previews"):
            st.dataframe(workspace_items, use_container_width=True, hide_index=True)

        zip_file = actor.export_zip()
        with zip_file.open("rb") as f:
            st.download_button(
                label="📦 Download Organized Workspace (.zip)",
                data=f.read(),
                file_name="organized_bundle.zip",
                mime="application/zip",
                use_container_width=True,
            )

# --- RIGHT COLUMN: Natural Language Input, Plan Preview & Safety Gate ---
with col_right:
    st.subheader("2. Natural Language Instruction")

    preset_col1, preset_col2 = st.columns(2)
    if preset_col1.button("Preset: Categorize & Clean", use_container_width=True):
        st.session_state.prompt_input = (
            "Organize my files into clean category folders (School, Finance, Media) "
            "and delete temporary or backup files."
        )
        st.rerun()
    if preset_col2.button("Preset: Standardize Names", use_container_width=True):
        st.session_state.prompt_input = (
            "Rename all files to lowercase with underscores, group them into subfolders by file type, "
            "and keep all files without deleting anything."
        )
        st.rerun()

    user_prompt = st.text_area(
        "Tell the agent what to do with your files:",
        key="prompt_input",
        height=100,
    )

    if st.button("✨ Generate DSL Action Plan", type="primary", use_container_width=True):
        st.session_state.execution_results = []
        if not get_api_key():
            st.error("Please provide a Gemini API key in `.env` or the sidebar first.")
        elif not user_prompt.strip():
            st.warning("Please enter an instruction first.")
        else:
            with st.spinner("Gemini is analyzing workspace files and generating DSL commands..."):
                try:
                    raw_dsl = llm_agent.generate_dsl_plan(
                        user_request=user_prompt,
                        workspace_items=workspace_items,
                        api_key=get_api_key(),
                    )
                    ops, errors, destructive = dsl_executor.parse_and_validate_dsl(raw_dsl)
                    st.session_state.dsl_plan = raw_dsl
                    st.session_state.parsed_ops = ops
                    st.session_state.validation_errors = errors
                    st.session_state.has_destructive = destructive
                except Exception as exc:
                    st.error(f"Agent Error: {exc}")

    # --- STEP 3: Validation, Safety Gate & Execution ---
    if st.session_state.dsl_plan:
        st.divider()
        st.subheader("3. Generated DSL Plan & Safety Gate")
        st.code(st.session_state.dsl_plan, language="bash")

        if st.session_state.validation_errors:
            st.error("DSL Validation Failed — Execution Blocked:")
            for err in st.session_state.validation_errors:
                st.write(f"- {err}")
        elif st.session_state.parsed_ops:
            allow_delete = True
            if st.session_state.has_destructive:
                st.warning(
                    "⚠️ **Safety Check Triggered:** This plan contains `DELETE` commands that "
                    "will permanently remove files from the sandbox."
                )
                allow_delete = st.checkbox(
                    "I have reviewed the plan and confirm executing destructive DELETE operations.",
                    value=False,
                )

            if st.button("🚀 Confirm & Execute Plan", use_container_width=True):
                results = dsl_executor.execute_plan(
                    parsed_ops=st.session_state.parsed_ops,
                    allow_destructive=allow_delete,
                )
                st.session_state.execution_results = results
                st.rerun()

    if st.session_state.execution_results:
        st.subheader("4. Execution Feedback")
        for res in st.session_state.execution_results:
            if res["status"] == "SUCCESS":
                st.success(f"`{res['command']}` → {res['message']}")
            elif res["status"] == "BLOCKED":
                st.warning(f"`{res['command']}` → {res['message']}")
            else:
                st.error(f"`{res['command']}` → {res['message']}")

# --- BOTTOM PANEL: Persistent Audit Log ---
st.divider()
with st.expander("📜 Audit Log (audit.log)", expanded=False):
    if dsl_executor.AUDIT_LOG_PATH.exists():
        log_text = dsl_executor.AUDIT_LOG_PATH.read_text(encoding="utf-8")
        st.code(log_text if log_text.strip() else "(Log is empty)", language="log")
        if st.button("Clear Audit Log"):
            dsl_executor.AUDIT_LOG_PATH.write_text("", encoding="utf-8")
            st.rerun()
    else:
        st.caption("No actions logged yet. Execute a plan to populate `audit.log`.")