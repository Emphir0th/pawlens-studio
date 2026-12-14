from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from app.config import is_c_storage_clean

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_no_playwright_binaries_on_c_drive() -> None:
    if os.name == "nt":
        c_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
        assert not (c_pw.exists() and any(c_pw.iterdir())), f"Playwright browser cache must NOT exist on C:: {c_pw}"
        pw_path = os.getenv("PLAYWRIGHT_BROWSERS_PATH", "").strip()
        if pw_path:
            assert not pw_path.upper().startswith("C:"), f"PLAYWRIGHT_BROWSERS_PATH points to C:: {pw_path}"


def test_no_weights_or_caches_in_project_workspace() -> None:
    forbidden_dir_names = {
        "hf_cache",
        "pip_cache",
        "pw_browsers",
        "ollama_models",
    }
    forbidden_weight_suffixes = {
        ".tflite",
        ".safetensors",
        ".pt",
        ".pth",
        ".onnx",
        ".gguf",
        ".ckpt",
    }

    for path in REPO_ROOT.rglob("*"):
        if ".git" in path.parts or ".venv" in path.parts:
            continue
        if path.is_dir():
            assert path.name.lower() not in forbidden_dir_names, f"Forbidden cache dir in workspace: {path}"
        elif path.is_file():
            assert path.suffix.lower() not in forbidden_weight_suffixes, f"Forbidden model weight in workspace: {path}"


def test_runtime_environment_and_storage_clean() -> None:
    assert Path(sys.executable).exists()
    assert is_c_storage_clean() is True


def test_r1_assessment_and_quota_docs_complete() -> None:
    r1_md = REPO_ROOT / "docs" / "R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md"
    quota_json = REPO_ROOT / "docs" / "quota_model.json"
    review_md = REPO_ROOT / "docs" / "R1_ASSESSMENT_REVIEW.md"

    assert r1_md.is_file(), "Missing R1 assessment Markdown"
    assert quota_json.is_file(), "Missing quota_model.json"
    assert review_md.is_file(), "Missing R1_ASSESSMENT_REVIEW.md"

    md_text = r1_md.read_text(encoding="utf-8")
    for required_section in (
        "Complexity",
        "Quota",
        "Unit-Cost",
        "Projection",
        "Assumptions",
        "Risk",
        "Cat Vocalization",
    ):
        assert required_section.lower() in md_text.lower(), f"Missing section/topic '{required_section}' in R1 doc"

    model = json.loads(quota_json.read_text(encoding="utf-8"))
    for key in ("reference_inventory", "formulas", "unit_cost_parameters"):
        assert key in model, f"Missing '{key}' in quota_model.json"
    assert model["reference_inventory"]["aggregates"]["first_visit_cat_uncompressed_bytes"] > 40_000_000

    review_text = review_md.read_text(encoding="utf-8")
    assert "PASS" in review_text
    assert "Rubric" in review_text
