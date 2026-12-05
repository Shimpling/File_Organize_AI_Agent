import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

load_dotenv()

MODEL_ID = "gemini-3.8-flash"

SYSTEM_PROMPT = """You are a deterministic file-organization planner for a sandboxed workspace.
Your job is to translate a user's natural-language request and the current workspace file listing into a sequence of valid Domain-Specific Language (DSL) commands.

### STRICT DSL GRAMMAR (ONE COMMAND PER LINE)
1. MKDIR "<folder_path>"
   - Creates a folder (and any parent folders) relative to the workspace root.
2. RENAME "<current_rel_path>" "<new_filename_only>"
   - Renames a file in place. The second argument MUST be a filename only (no slashes).
3. MOVE "<source_rel_path>" "<destination_folder_path>"
   - Moves an existing file into a destination folder.
4. DELETE "<target_rel_path>"
   - Permanently deletes a file or folder. ONLY emit DELETE when the user explicitly asks to remove, clean up, or delete files.

### CRITICAL RULES
- Output ONLY valid DSL commands and brief `#` reasoning comments. Do NOT output markdown code fences (```), prose explanations, or JSON.
- Always wrap file and folder paths in double quotes `"..."` so paths with spaces parse safely.
- Every path MUST be relative to the workspace root. NEVER use leading slashes (`/`) or parent traversal (`..`).
- Do not invent filenames that do not exist in the provided workspace snapshot.
- If renaming AND moving a file, RENAME it first at its current path, then MOVE the renamed path.

### FEW-SHOT EXAMPLES

Example 1:
Workspace files:
- report_final_v2.pdf (file, 2048 bytes)
- budget_2026.csv (file, 512 bytes)
- scratch_notes.tmp (file, 64 bytes)
User request: "Group documents and spreadsheets into folders, and delete temporary files."
Output:
# Create target category folders
MKDIR "Documents"
MKDIR "Spreadsheets"
# Move files into their matching folders
MOVE "report_final_v2.pdf" "Documents"
MOVE "budget_2026.csv" "Spreadsheets"
# Remove temporary scratch file as requested
DELETE "scratch_notes.tmp"

Example 2:
Workspace files:
- img1.png (file, 4096 bytes)
- lecture1.txt (file, 1024 bytes, preview: "CS4680 AI Agent notes...")
User request: "Rename lecture1.txt to cs4680_notes.txt and put everything into neat folders."
Output:
# Rename file first, then organize into folders
MKDIR "Notes"
MKDIR "Images"
RENAME "lecture1.txt" "cs4680_notes.txt"
MOVE "cs4680_notes.txt" "Notes"
MOVE "img1.png" "Images"
"""


def format_workspace_context(workspace_items: list[dict]) -> str:
    """Serialize sandbox file metadata and previews for prompt injection."""
    if not workspace_items:
        return "(Workspace is currently empty)"

    lines = []
    for item in workspace_items:
        if item["type"] == "folder":
            lines.append(f'- {item["path"]}/ (folder)')
        else:
            preview_str = f' | preview: "{item["preview"]}"' if item["preview"] else ""
            lines.append(f'- {item["path"]} (file, {item["size"]} bytes{preview_str})')
    return "\n".join(lines)


def _clean_llm_output(raw_text: str) -> str:
    """Strip accidental markdown fences if the model includes them."""
    lines = [
        line for line in raw_text.strip().splitlines()
        if not line.strip().startswith("```")
    ]
    return "\n".join(lines).strip()


def generate_dsl_plan(
    user_request: str,
    workspace_items: list[dict],
    api_key: str | None = None,
    max_retries: int = 3,
) -> str:
    """
    Send workspace context and user prompt to Gemini with exponential backoff
    for rate-limit (429) or transient server errors.
    """
    resolved_key = api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_key:
        raise ValueError("Missing GEMINI_API_KEY. Set it in .env, Streamlit secrets, or the sidebar.")

    client = genai.Client(api_key=resolved_key)
    workspace_summary = format_workspace_context(workspace_items)

    user_prompt = (
        f"### CURRENT WORKSPACE SNAPSHOT\n"
        f"{workspace_summary}\n\n"
        f"### USER REQUEST\n"
        f"{user_request.strip()}\n\n"
        f"### DSL ACTION PLAN"
    )

    backoff_seconds = 2
    last_error = None

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=MODEL_ID,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.1,  # Low temperature for deterministic command syntax
                ),
            )
            if not response.text:
                raise RuntimeError("Gemini returned an empty response.")
            return _clean_llm_output(response.text)

        except APIError as err:
            last_error = err
            # Retry on rate limit (429) or temporary server overload (503)
            if err.code in {429, 503} and attempt < max_retries:
                time.sleep(backoff_seconds)
                backoff_seconds *= 2
                continue
            raise RuntimeError(f"Gemini API Error (HTTP {err.code}): {err.message}") from err

        except Exception as err:
            last_error = err
            if attempt < max_retries:
                time.sleep(backoff_seconds)
                backoff_seconds *= 2
                continue
            raise RuntimeError(f"Failed to generate action plan after {max_retries} attempts: {err}") from err

    raise RuntimeError(f"Unexpected LLM failure: {last_error}")