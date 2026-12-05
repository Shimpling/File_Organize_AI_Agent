import shlex
from datetime import datetime, timezone
from pathlib import Path
import actor

ALLOWED_COMMANDS = {"MKDIR", "RENAME", "MOVE", "DELETE"}
AUDIT_LOG_PATH = Path("audit.log")


def log_audit(action: str, status: str, detail: str) -> None:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    entry = f"[{timestamp}] [{status}] {action} | {detail}\n"
    with AUDIT_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(entry)


def parse_and_validate_dsl(dsl_text: str) -> tuple[list[dict], list[str], bool]:
    """
    Parse LLM-generated DSL lines into validated operations.
    Returns: (parsed_ops, validation_errors, has_destructive_ops)
    """
    parsed_ops = []
    errors = []
    has_destructive = False

    for line_num, raw_line in enumerate(dsl_text.strip().splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("```"):
            continue

        try:
            tokens = shlex.split(line)
        except ValueError as e:
            errors.append(f"Line {line_num}: Syntax error ({e}) -> {line}")
            continue

        cmd = tokens[0].upper()
        args = tokens[1:]

        if cmd not in ALLOWED_COMMANDS:
            errors.append(f"Line {line_num}: Unsupported command '{cmd}'")
            continue

        expected_argc = {"MKDIR": 1, "DELETE": 1, "RENAME": 2, "MOVE": 2}[cmd]
        if len(args) != expected_argc:
            errors.append(f"Line {line_num}: '{cmd}' expects {expected_argc} args, got {len(args)}")
            continue

        if cmd == "DELETE":
            has_destructive = True

        parsed_ops.append({"line": line_num, "cmd": cmd, "args": args, "raw": line})

    return parsed_ops, errors, has_destructive


def execute_plan(
    parsed_ops: list[dict],
    allow_destructive: bool = False,
    sandbox_root: Path = actor.DEFAULT_SANDBOX,
) -> list[dict]:
    """Execute validated DSL operations and record every outcome in audit.log."""
    results = []
    for op in parsed_ops:
        cmd, args, raw = op["cmd"], op["args"], op["raw"]

        if cmd == "DELETE" and not allow_destructive:
            msg = "Blocked: Destructive DELETE not confirmed by user."
            log_audit(raw, "BLOCKED", msg)
            results.append({"command": raw, "status": "BLOCKED", "message": msg})
            continue

        try:
            if cmd == "MKDIR":
                msg = actor.create_folder(args[0], sandbox_root)
            elif cmd == "RENAME":
                msg = actor.rename_item(args[0], args[1], sandbox_root)
            elif cmd == "MOVE":
                msg = actor.move_item(args[0], args[1], sandbox_root)
            elif cmd == "DELETE":
                msg = actor.delete_item(args[0], sandbox_root)

            log_audit(raw, "SUCCESS", msg)
            results.append({"command": raw, "status": "SUCCESS", "message": msg})
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            log_audit(raw, "ERROR", err_msg)
            results.append({"command": raw, "status": "ERROR", "message": err_msg})

    return results