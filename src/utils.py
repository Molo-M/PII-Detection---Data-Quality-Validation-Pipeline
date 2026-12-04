"""
Small helpers shared by every step of the pipeline: loading the CSV,
spotting blank values, formatting tables and writing report files.
"""

from datetime import datetime

import pandas as pd


def load_csv_as_text(path):
    """
    Load a CSV with every value kept exactly as written, as text.

    Without dtype=str, pandas would guess types and quietly change values
    (e.g. an empty income becomes NaN, "007" becomes 7). For checking data
    quality we want to see the raw values, problems included.
    """
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def is_blank(series):
    """True for values that are empty or only spaces."""
    return series.str.strip() == ""


def line_label(index, df):
    """
    Describe a row by its line number in the CSV file and its customer_id,
    e.g. "line 136 (customer_id 135)". Line 1 is the header, so the first
    data row (index 0) is line 2. This lets you jump straight to the row in
    any text editor.
    """
    return f"line {index + 2} (customer_id {df.at[index, 'customer_id']})"


def format_table(headers, rows):
    """
    Format rows as a plain-text table with aligned columns, e.g.

        Column      Missing   Percent
        ----------  --------  -------
        email       4         1.8%
    """
    rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def make_line(cells):
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    lines = [make_line(headers), make_line(["-" * w for w in widths])]
    lines += [make_line(row) for row in rows]
    return lines


def section(title):
    """Lines for a section heading in a report."""
    return ["", title, "=" * len(title)]


def write_report(path, title, lines, source=None):
    """Write a report file: a standard header followed by the given lines."""
    header = [
        title,
        "#" * len(title),
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    if source:
        header.append(f"Source:    {source}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(header + lines) + "\n", encoding="utf-8")