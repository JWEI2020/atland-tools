# Application Processing Tools

A pair of Python scripts to help process job/internship applications by consolidating responses and redacting personally identifiable information (PII) from resumes.

## Overview

This toolkit contains two scripts:

1. **`generate_consolidated_md.py`** - Converts a Google Forms CSV export into a formatted Markdown file that can be imported into Google Docs
2. **`redact_and_rename_resumes.py`** - Automatically redacts names, emails, and LinkedIn URLs from resume files (PDF/DOCX) and renames them by applicant number

## Prerequisites

- **Python 3.7 or higher** - [Download Python](https://www.python.org/downloads/)
- **pip** (Python package manager - usually comes with Python)

## Installation

### 1. Clone this repository

```bash
git clone https://github.com/YOUR_USERNAME/application-processing-tools.git
cd application-processing-tools
```

### 2. Install required Python packages

```bash
pip install pandas pymupdf python-docx
```

**Package purposes:**
- `pandas` - For reading and processing CSV files
- `pymupdf` - For redacting PDF files
- `python-docx` - For redacting Word documents

### Optional: OCR Support for Scanned PDFs

If you need to process scanned PDFs (images without text), install OCR tools:

**macOS:**
```bash
brew install ocrmypdf tesseract ghostscript
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get install ocrmypdf tesseract-ocr ghostscript
```

**Windows:**
See [ocrmypdf installation guide](https://ocrmypdf.readthedocs.io/en/latest/installation.html)

## Usage

### Script 1: Generate Consolidated Markdown

This script converts your Google Forms responses into a formatted Markdown document.

#### Required Input

- A CSV file exported from Google Forms containing application responses
- Must have a "Full Name" column
- Other columns will be automatically included in the output

#### How to Run

```bash
python generate_consolidated_md.py --csv "path/to/responses.csv" --out "consolidated_applications.md"
```

**Example:**
```bash
python generate_consolidated_md.py --csv "AV Fall 2025 Application.csv" --out "applications.md"
```

#### Output

- A Markdown file with all applications formatted as tables
- Each applicant is numbered (Applicant #1, Applicant #2, etc.)
- Can be opened in any text editor or imported into Google Docs

#### Importing to Google Docs

1. Open the generated `.md` file in a text editor
2. Copy all contents
3. Paste into a new Google Doc
4. Google Docs will automatically format the tables

---

### Script 2: Redact and Rename Resumes

This script automatically removes personally identifiable information from resume files and renames them by applicant number for anonymous review.

#### What Gets Redacted

- Full names (including variations like "First Last", "Last, First", middle initials)
- Email addresses
- LinkedIn profile URLs

#### Required Inputs

1. **CSV file** - The same CSV from Google Forms (must contain "Full Name" column)
2. **Resumes folder** - A folder containing resume files (.pdf or .docx)
   - Files should be named with the applicant's name for matching
   - Common formats work: "John Doe Resume.pdf", "Resume - Jane Smith.docx", etc.

#### How to Run

```bash
python redact_and_rename_resumes.py --csv "path/to/responses.csv" --resumes_dir "path/to/resumes_folder" --out_dir "redacted_resumes"
```

**Example:**
```bash
python redact_and_rename_resumes.py --csv "AV Fall 2025 Application.csv" --resumes_dir "original_resumes" --out_dir "redacted_resumes"
```

#### Output

- **Redacted resume files** in the output directory named as `applicant 001.pdf`, `applicant 002.docx`, etc.
- **`run_log.csv`** - A log file showing which original file matched to which applicant number, plus any errors
- **`applicant_map.csv`** - A mapping file (created if not present in the CSV) showing Full Name → Applicant Number

#### Advanced Options

**Adjust matching sensitivity:**
```bash
python redact_and_rename_resumes.py --csv "responses.csv" --resumes_dir "resumes" --out_dir "output" --cutoff 0.7
```

The `--cutoff` parameter (default: 0.65) controls fuzzy matching sensitivity:
- Lower values (0.5) = more lenient matching (may match incorrectly)
- Higher values (0.8) = stricter matching (may miss valid matches)

## Complete Workflow

Here's the recommended end-to-end process:

### Step 1: Export from Google Forms

1. Open your Google Form responses in Google Sheets
2. Click **File → Download → Comma Separated Values (.csv)**
3. Save as `applications.csv`

### Step 2: Collect Resumes

1. Gather all resume files into a single folder
2. Ensure filenames contain applicant names (e.g., "John Doe Resume.pdf")

### Step 3: Generate Consolidated Document

```bash
python generate_consolidated_md.py --csv applications.csv --out consolidated.md
```

### Step 4: Redact Resumes

```bash
python redact_and_rename_resumes.py --csv applications.csv --resumes_dir original_resumes --out_dir redacted_resumes
```

### Step 5: Review Output

1. Check `redacted_resumes/run_log.csv` to verify all resumes matched correctly
2. Open the redacted resumes to spot-check that PII was removed

### Step 6: Import to Google Docs

1. Create a new Google Doc
2. Open `consolidated.md` and copy contents
3. Paste into Google Doc
4. Upload redacted resumes to Google Drive
5. Insert links/attachments next to each applicant's information

## Troubleshooting

### Issue: "No matching applicant found" in log

**Cause:** Resume filename doesn't closely match any name in the CSV

**Solution:**
- Rename the resume file to more closely match the applicant's full name
- Lower the `--cutoff` value (e.g., `--cutoff 0.55`)
- Check `applicant_map.csv` for the exact names from your CSV

### Issue: Scanned PDF error

**Cause:** PDF is an image without searchable text

**Solution:**
- Install OCR tools (see Optional Installation above)
- Or manually convert to searchable PDF using Adobe Acrobat or online tools

### Issue: "Column not found" error

**Cause:** CSV is missing expected column names

**Solution:**
- Ensure CSV has "Full Name" column header
- Check that CSV was exported correctly from Google Forms

### Issue: Python command not found

**Cause:** Python not installed or not in PATH

**Solution:**
- Install Python from [python.org](https://www.python.org/downloads/)
- On macOS/Linux, try `python3` instead of `python`

## Privacy & Security Notes

- These scripts are designed for **local processing only** - no data is sent to external servers
- Always verify redactions before sharing documents
- Keep original files backed up separately
- Do not commit sensitive CSV files or original resumes to version control

## Support & Contributing

Found a bug or have a feature request? Please open an issue on GitHub.

## License

MIT License - feel free to use and modify for your needs.
