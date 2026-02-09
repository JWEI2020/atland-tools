#!/usr/bin/env python3
"""
Generate consolidated markdown from AV Fall 2025 Application CSV
"""

import pandas as pd
from pathlib import Path

def build_markdown(df: pd.DataFrame) -> str:
    """Build markdown from the dataframe"""
    
    # Clean up the dataframe
    df = df.fillna("")
    
    # Get the correct column names
    columns = df.columns.tolist()
    print(f"Available columns: {columns}")
    
    # Map the columns correctly
    # The CSV has duplicate "Intended Major & Minors" columns - the second one contains graduation info
    major_col = columns[3]  # First "Intended Major & Minors" 
    graduation_col = columns[4]  # Second "Intended Major & Minors" (actually graduation)
    
    md_lines = []
    
    for idx, row in df.iterrows():
        applicant_num = idx + 1
        
        # Get the values, handling potential NaN
        full_name = str(row.get('Full Name', '')).strip()
        major = str(row.get(major_col, '')).strip()
        graduation = str(row.get(graduation_col, '')).strip()
        how_heard = str(row.get('How did you hear about Atland Ventures?', '')).strip()
        
        # Skip if no name
        if not full_name or full_name == 'nan':
            continue
        
        # Clean up values to prevent table breaking
        def clean_text(text):
            return ' '.join(text.replace('\n', ' ').replace('\r', ' ').replace('|', '&#124;').split())
        
        graduation = clean_text(graduation)
        major = clean_text(major)
        how_heard = clean_text(how_heard)
            
        md_lines.append(f"Applicant #{applicant_num}")
        md_lines.append("")
        md_lines.append("| Semester & Year of Graduation | " + graduation + " |")
        md_lines.append("| :---- | :---- |")
        md_lines.append("| **Intended Major & Minors** | " + major + " |")
        md_lines.append("| **How did you hear about Atland Ventures?** | " + how_heard + " |")
        
        # Add all other columns
        for col in df.columns:
            if col in ['Full Name', 'Email Address', 'Timestamp', major_col, graduation_col, 'How did you hear about Atland Ventures?']:
                continue
                
            value = str(row.get(col, '')).strip()
            if value and value != 'nan':
                # Clean up column names for display
                clean_col = col.replace('\n', ' ').strip()
                # Clean up values to prevent table breaking
                clean_value = clean_text(value)
                md_lines.append(f"| **{clean_col}** | {clean_value} |")
        
        md_lines.append("")
    
    return '\n'.join(md_lines)

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Convert AV Fall 2025 responses CSV to consolidated Markdown.")
    parser.add_argument("--csv", type=Path, required=True, help="Path to the CSV exported from the form")
    parser.add_argument("--out", type=Path, required=True, help="Path to write the consolidated .md")
    args = parser.parse_args()

    # Read CSV with proper handling of multi-line headers
    df = pd.read_csv(args.csv)
    md = build_markdown(df)
    args.out.write_text(md, encoding="utf-8")
    print(f"Wrote {args.out} with {len(df)} applicants.")

if __name__ == "__main__":
    main()
