"""
SEC EDGAR accession-number extraction helper.

SEC accession numbers are globally unique identifiers for filings (format:
`XXXXXXXXXX-XX-XXXXXX` — 10-digit CIK of the filer, 2-digit year, 6-digit
sequence). They are the canonical dedupe key across any URL representation.

Our two SEC ingestion paths store different URL shapes for the same filing:

- FMP `finalLink`  → per-document URL, e.g.
  ``https://www.sec.gov/Archives/edgar/data/1040971/000104097126000056/slg-...-10q.htm``
  (accession appears as the 18-digit folder name ``000104097126000056``)

- EDGAR Atom feed ``<link href>`` → index URL, e.g.
  ``https://www.sec.gov/Archives/edgar/data/1040971/000104097126000056/0001040971-26-000056-index.htm``
  (accession appears with dashes as the filename stem)

``extract_accession_number`` normalises either shape to the canonical
``0001040971-26-000056`` form so both paths collapse to one row when we
``ON CONFLICT`` on the column.
"""

from __future__ import annotations

import re


_DASHED_ACCESSION_RE = re.compile(r"(\d{10}-\d{2}-\d{6})")
_ARCHIVES_PATH_MARKER = "/Archives/edgar/data/"


def extract_accession_number(url: str | None) -> str | None:
    """
    Return the canonical ``XXXXXXXXXX-XX-XXXXXX`` accession number for *url*,
    or ``None`` if no accession can be recovered.

    Accepts either:
    - EDGAR Atom/index URLs that already contain the dashed form anywhere in
      the path or filename (e.g. ``.../0001040971-26-000056-index.htm``).
    - FMP ``finalLink`` URLs that contain the un-dashed 18-digit folder under
      ``/Archives/edgar/data/{CIK}/{18-digit-folder}/...``.

    Unparseable inputs (including ``None``, empty strings, and relative paths
    that don't match either pattern) return ``None`` — callers should store
    NULL and leave dedupe to the existing ``filing_url`` unique index.
    """
    if not url:
        return None
    candidate = url.strip()
    if not candidate:
        return None

    dashed = _DASHED_ACCESSION_RE.search(candidate)
    if dashed:
        return dashed.group(1)

    if _ARCHIVES_PATH_MARKER in candidate:
        tail = candidate.split(_ARCHIVES_PATH_MARKER, 1)[1]
        parts = tail.split("/")
        if len(parts) >= 2:
            folder = parts[1]
            if len(folder) == 18 and folder.isdigit():
                return f"{folder[:10]}-{folder[10:12]}-{folder[12:]}"

    return None
