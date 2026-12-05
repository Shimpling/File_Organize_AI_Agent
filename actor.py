import os
import shutil
import zipfile
from pathlib import Path

DEFAULT_SANDBOX = Path("sandbox_workspace")


def _safe_path(sandbox_root: Path, rel_path: str) -> Path:
    """Resolve a relative path strictly inside sandbox_root."""
    root = sandbox_root.resolve()
    target = (root / rel_path.strip("/\\")).resolve()
    if os.path.commonpath([str(root), str(target)]) != str(root):
        raise ValueError(f"Security Violation: Path escapes sandbox -> {rel_path}")
    return target


def seed_sample_files(sandbox_root: Path = DEFAULT_SANDBOX) -> None:
    """Reset sandbox and populate realistic messy files for 1-click testing."""
    if sandbox_root.exists():
        shutil.rmtree(sandbox_root)
    sandbox_root.mkdir(parents=True, exist_ok=True)

    samples = {
        "cs4680_lecture12_notes.txt": "AI Agent architecture: LLM brain + DSL + deterministic actor.",
        "quantum_paper_draft.md": "# Abstract\nQuantum error correction benchmarks for 2026.",
        "rent_receipt_nov2026.txt": "Invoice #8841 - Monthly apartment rent payment confirmation.",
        "tax_summary_2026.csv": "category,amount\nutilities,420.50\ninternet,85.00",
        "diagram_architecture.png": "FAKE_PNG_HEADER_FOR_DEMO",
        "old_installer_temp.tmp": "temporary cache bytes",
        "debug_dump.bak": "backup scratch file",
    }
    for name, content in samples.items():
        (sandbox_root / name).write_text(content, encoding="utf-8")


def list_workspace(sandbox_root: Path = DEFAULT_SANDBOX) -> list[dict]:
    """Return file metadata and short text snippets for LLM classification."""
    sandbox_root.mkdir(parents=True, exist_ok=True)
    items = []
    for path in sorted(sandbox_root.rglob("*")):
        rel = path.relative_to(sandbox_root).as_posix()
        if path.is_dir():
            items.append({"path": rel, "type": "folder", "size": 0, "preview": ""})
        else:
            preview = ""
            if path.suffix.lower() in {".txt", ".md", ".csv", ".py", ".json"}:
                preview = path.read_text(encoding="utf-8", errors="ignore")[:120].replace("\n", " ")
            items.append({
                "path": rel,
                "type": "file",
                "size": path.stat().st_size,
                "preview": preview,
            })
    return items


def create_folder(folder_rel_path: str, sandbox_root: Path = DEFAULT_SANDBOX) -> str:
    target = _safe_path(sandbox_root, folder_rel_path)
    target.mkdir(parents=True, exist_ok=True)
    return f"Created folder: {folder_rel_path}"


def rename_item(src_rel_path: str, new_name: str, sandbox_root: Path = DEFAULT_SANDBOX) -> str:
    src = _safe_path(sandbox_root, src_rel_path)
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {src_rel_path}")
    if "/" in new_name or "\\" in new_name:
        raise ValueError("new_name must be a filename, not a path.")
    dest = _safe_path(sandbox_root, str(src.parent.relative_to(sandbox_root.resolve()) / new_name))
    src.rename(dest)
    return f"Renamed '{src_rel_path}' -> '{new_name}'"


def move_item(src_rel_path: str, dest_folder_rel: str, sandbox_root: Path = DEFAULT_SANDBOX) -> str:
    src = _safe_path(sandbox_root, src_rel_path)
    dest_dir = _safe_path(sandbox_root, dest_folder_rel)
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {src_rel_path}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    shutil.move(str(src), str(dest))
    return f"Moved '{src_rel_path}' -> '{dest_folder_rel}/{src.name}'"


def delete_item(target_rel_path: str, sandbox_root: Path = DEFAULT_SANDBOX) -> str:
    target = _safe_path(sandbox_root, target_rel_path)
    if target == sandbox_root.resolve():
        raise ValueError("Cannot delete sandbox root.")
    if not target.exists():
        raise FileNotFoundError(f"Target not found: {target_rel_path}")
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return f"Deleted '{target_rel_path}'"


def export_zip(sandbox_root: Path = DEFAULT_SANDBOX, zip_path: Path = Path("organized_bundle.zip")) -> Path:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in sandbox_root.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(sandbox_root))
    return zip_path