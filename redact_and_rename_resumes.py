#!/usr/bin/env python3
"""
redact_and_rename_resumes.py

- Reads an applications CSV and builds a map: Full Name -> Applicant #.
  * If "Applicant #" column exists, uses it.
  * Else auto-numbers by CSV row order, starting at 1, and writes applicant_map.csv.

- Scans a folder of resumes (.pdf, .docx), matches each file's name to a CSV Full Name
  using normalization + fuzzy matching (difflib).

- Redacts personally identifying info in each resume:
  * Email addresses
  * LinkedIn URLs
  * The applicant's name (robust variants: "First Last", "Last, First", middle initials, etc.)

- Writes redacted files to out_dir named as "applicant ###.pdf" or ".docx"
  and saves a run_log.csv with details.

Requires:
    pip install pymupdf python-docx
"""

import argparse
import csv
import difflib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Third-party libraries
try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    from docx import Document
except ImportError:
    Document = None


# ----------------------------
# Helpers: CSV + Name Handling
# ----------------------------

NAME_COL = "Full Name"
APPLICANT_COL = "Applicant #"

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", re.I)
LINKEDIN_RE = re.compile(
    r"(https?://(www\.)?linkedin\.com/[^\s)]+|(?<!@)\blinked?in\.com/[^\s)]+)",
    re.I,
)

# Replace token
REDACT = "[REDACTED]"


@dataclass
class Applicant:
    name: str
    number: int


def read_csv_build_map(csv_path: Path) -> Dict[str, Applicant]:
    """
    Read the CSV and build a mapping from normalized name -> Applicant(number).
    If APPLICANT_COL absent, assign by row order, starting at 1.
    """
    import pandas as pd

    df = pd.read_csv(csv_path)
    if NAME_COL not in df.columns:
        raise ValueError(f'Expected column "{NAME_COL}" in CSV.')

    # Determine applicant numbers
    if APPLICANT_COL in df.columns:
        # Clean applicant numbers to int
        def to_int(x):
            try:
                return int(str(x).strip())
            except Exception:
                return None

        nums = df[APPLICANT_COL].apply(to_int)
        if nums.isnull().any():
            # Fallback: assign order where missing
            assigned = []
            next_num = 1
            for i, v in enumerate(nums):
                if v is None:
                    assigned.append(next_num)
                else:
                    assigned.append(v)
                next_num += 1
            df[APPLICANT_COL] = assigned
    else:
        df[APPLICANT_COL] = list(range(1, len(df) + 1))
        # Save a helpful map next to the CSV
        mapping_out = csv_path.with_name("applicant_map.csv")
        df[[NAME_COL, APPLICANT_COL]].to_csv(mapping_out, index=False)
        print(f'[info] "{APPLICANT_COL}" missing; wrote auto-numbered map to: {mapping_out}')

    mapping: Dict[str, Applicant] = {}
    for _, row in df.iterrows():
        name_raw = str(row[NAME_COL]).strip()
        if not name_raw:
            continue
        number = int(row[APPLICANT_COL])
        mapping[normalize_name(name_raw)] = Applicant(name=name_raw, number=number)
    return mapping


def normalize_name(s: str) -> str:
    """
    Normalize a name for matching: lowercase, remove punctuation and extra spaces.
    """
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def filename_to_name_guess(path: Path) -> str:
    """
    Prefer the right-hand segment of ' - ' (common pattern: '... - First Last').
    Strip resume-y noise and normalize.
    """
    raw = path.stem
    # Prefer trailing " - Name"
    if " - " in raw:
        raw = raw.split(" - ")[-1]

    noise = r"(resume|cv|curriculum\s*vitae|final|draft|copy|v\d+|" \
            r"\d{1,2}[_-]\d{1,2}[_-]\d{2,4}|fall\s*20\d{2}|spring\s*20\d{2})"
    raw = re.sub(noise, " ", raw, flags=re.I)
    raw = re.sub(r"[^A-Za-z0-9\s]", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip().lower()
    return raw



def fuzzy_match_name(name_guess: str, candidates: List[str], cutoff: float = 0.65) -> Optional[str]:
    """
    Fuzzy match name_guess to normalized candidate names using difflib.
    Returns best normalized candidate if above cutoff, else None.
    """
    if not candidates or not name_guess:
        return None
    matches = difflib.get_close_matches(name_guess, candidates, n=1, cutoff=cutoff)
    return matches[0] if matches else None


# ----------------------------
# Redaction Patterns (Names)
# ----------------------------

def name_variants_regex(full_name: str) -> List[re.Pattern]:
    """
    Build regex patterns to catch common written variants of the person's name:
    - First Last
    - Last, First
    - Middle names/initials optional
    - Word boundaries, case-insensitive
    """
    full = full_name.strip()
    parts = re.split(r"\s+", full)
    if len(parts) == 1:
        first = parts[0]
        last = ""
    else:
        first, *middle, last = parts
    # Simple escapes
    f = re.escape(first)
    l = re.escape(last) if last else None

    patterns = []

    if l:
        # First (M.)* Last
        pat1 = r"\b" + f + r"(?:\s+[A-Za-z]\.?)?(?:\s+[A-Za-z]\.?)?\s+" + re.escape(last) + r"\b"
        patterns.append(re.compile(pat1, re.I))
        # Last, First
        pat2 = r"\b" + re.escape(last) + r"\s*,\s*" + f + r"\b"
        patterns.append(re.compile(pat2, re.I))
        # First Last without middles
        pat3 = r"\b" + f + r"\s+" + re.escape(last) + r"\b"
        patterns.append(re.compile(pat3, re.I))
    else:
        # Single name
        pat = r"\b" + f + r"\b"
        patterns.append(re.compile(pat, re.I))

    # Also include plain first name alone (common in headers)
    patterns.append(re.compile(r"\b" + f + r"\b", re.I))

    # And plain last name alone if present
    if l:
        patterns.append(re.compile(r"\b" + re.escape(last) + r"\b", re.I))

    return patterns


# ----------------------------
# DOCX Redaction
# ----------------------------

def _replace_text_in_runs(paragraph, patterns: List[re.Pattern]):
    """
    Replace across runs by reconstructing the paragraph text and then re-splitting.
    Simpler approach: join all runs, apply replacements, then assign as a single run.
    This loses per-run styling but is far more reliable for redaction.
    """
    from docx.text.run import Run
    full_text = "".join(run.text for run in paragraph.runs)
    if not full_text:
        return

    redacted = full_text
    # Apply regexes
    for pat in patterns:
        redacted = pat.sub(REDACT, redacted)

    # Emails & LinkedIn
    redacted = EMAIL_RE.sub(REDACT, redacted)
    redacted = LINKEDIN_RE.sub(REDACT, redacted)

    # If nothing changed, skip
    if redacted == full_text:
        return

    # Clear all runs, then set one run with redacted text
    for _ in range(len(paragraph.runs)):
        paragraph.runs[0]._element.getparent().remove(paragraph.runs[0]._element)
    paragraph.add_run(redacted)


def redact_docx(in_path: Path, out_path: Path, full_name: str) -> None:
    if Document is None:
        raise RuntimeError('python-docx is not installed. Run: pip install python-docx')

    doc = Document(str(in_path))
    name_patterns = name_variants_regex(full_name)

    # Body paragraphs
    for p in doc.paragraphs:
        _replace_text_in_runs(p, name_patterns)

    # Tables
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_text_in_runs(p, name_patterns)

    # Headers/Footers
    for section in doc.sections:
        if section.header:
            for p in section.header.paragraphs:
                _replace_text_in_runs(p, name_patterns)
        if section.footer:
            for p in section.footer.paragraphs:
                _replace_text_in_runs(p, name_patterns)

    doc.save(str(out_path))


# ----------------------------
# PDF Redaction (true redaction via PyMuPDF)
# ----------------------------

import tempfile
import subprocess

def _page_has_text(page) -> bool:
    # 'text' extractor returns empty string for image-only pages
    txt = page.get_text("text") or ""
    return bool(txt.strip())

def _search_boxes(page, s: str):
    # Handle old/new PyMuPDF APIs
    boxes = []
    try:
        boxes = page.search_for(s)  # modern
    except TypeError:
        boxes = page.searchFor(s)   # legacy
    return boxes or []

def redact_pdf(in_path: Path, out_path: Path, full_name: str) -> None:
    if fitz is None:
        raise RuntimeError('PyMuPDF is not installed. Run: pip install pymupdf')

    # Build regexes (names + email + LinkedIn)
    name_patterns = name_variants_regex(full_name)
    regexes = name_patterns + [EMAIL_RE, LINKEDIN_RE]

    def _apply_redactions(pdf_path: Path) -> Tuple[bool, Optional[str]]:
        """Return (ok, note)."""
        doc = fitz.open(str(pdf_path))
        try:
            any_text = any(_page_has_text(p) for p in doc)
            if not any_text:
                return (False, "scanned_pdf_no_text_layer")

            for page in doc:
                page_text = page.get_text("text") or ""
                for pat in regexes:
                    # Find all substrings via regex in page text
                    for m in pat.finditer(page_text):
                        sub = m.group(0)
                        if not sub.strip():
                            continue
                        # Try multiple casings so search_for can find layout boxes
                        cands = {sub, sub.lower(), sub.upper(), sub.title()}
                        for s in cands:
                            for rect in _search_boxes(page, s):
                                page.add_redact_annot(rect, fill=(1, 1, 1))
                page.apply_redactions()

            doc.save(str(out_path), deflate=True, clean=True)
            return (True, None)
        finally:
            doc.close()

    ok, note = _apply_redactions(in_path)
    if ok:
        return

    # If no text layer, try OCR if 'ocrmypdf' is available
    if note == "scanned_pdf_no_text_layer":
        try:
            # Is ocrmypdf installed?
            subprocess.run(["ocrmypdf", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except Exception:
            # Write a placeholder copy so the pipeline continues, but mark need_ocr
            raise RuntimeError("scanned_pdf_requires_ocr: install ocrmypdf (and tesseract/ghostscript) to auto-OCR.")

        with tempfile.TemporaryDirectory() as td:
            ocr_out = Path(td) / "ocr.pdf"
            # Force OCR to create a text layer
            cmd = ["ocrmypdf", "--force-ocr", "--quiet", str(in_path), str(ocr_out)]
            subprocess.run(cmd, check=True)
            ok2, note2 = _apply_redactions(ocr_out)
            if not ok2:
                raise RuntimeError(f"OCR failed to produce searchable text: {note2}")



# ----------------------------
# Pipeline
# ----------------------------

def process_resumes(csv_path: Path, resumes_dir: Path, out_dir: Path, cutoff: float = 0.65) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    mapping = read_csv_build_map(csv_path)

    normalized_candidates = list(mapping.keys())

    log_rows = []
    log_headers = ["input_file", "matched_name", "applicant_number", "output_file", "status", "note"]

    for f in sorted(resumes_dir.iterdir()):
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        if ext not in (".pdf", ".docx"):
            continue

        guess = filename_to_name_guess(f)
        matched_norm = fuzzy_match_name(guess, normalized_candidates, cutoff=cutoff)

        if not matched_norm:
            log_rows.append([str(f), "", "", "", "skipped", "no matching applicant found (low similarity)"])
            continue

        applicant = mapping[matched_norm]
        num_str = f"{applicant.number:03d}"
        out_name = f"applicant {num_str}{ext}"
        out_path = out_dir / out_name

        try:
            if ext == ".pdf":
                redact_pdf(f, out_path, applicant.name)
            elif ext == ".docx":
                redact_docx(f, out_path, applicant.name)
            status = "ok"
            note = ""
        except Exception as e:
            status = "error"
            note = f"{type(e).__name__}: {e}"
            out_path = Path("")

        log_rows.append([str(f), applicant.name, applicant.number, str(out_path) if out_path else "", status, note])

    # Write log
    log_path = out_dir / "run_log.csv"
    with open(log_path, "w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(log_headers)
        writer.writerows(log_rows)

    print(f"[done] Wrote outputs to: {out_dir}")
    print(f"[done] Run log: {log_path}")


# ----------------------------
# CLI
# ----------------------------

def main():
    parser = argparse.ArgumentParser(description="Redact & rename resumes to 'applicant ###'")
    parser.add_argument("--csv", required=True, type=Path, help="Path to applications CSV")
    parser.add_argument("--resumes_dir", required=True, type=Path, help="Folder containing resumes (.pdf, .docx)")
    parser.add_argument("--out_dir", required=True, type=Path, help="Folder to write redacted outputs")
    parser.add_argument("--cutoff", type=float, default=0.65, help="Fuzzy match cutoff (0-1). Default 0.65")

    args = parser.parse_args()

    if not args.csv.exists():
        print(f"CSV not found: {args.csv}", file=sys.stderr)
        sys.exit(1)
    if not args.resumes_dir.exists():
        print(f"Resumes folder not found: {args.resumes_dir}", file=sys.stderr)
        sys.exit(1)

    process_resumes(args.csv, args.resumes_dir, args.out_dir, cutoff=args.cutoff)


if __name__ == "__main__":
    main()
