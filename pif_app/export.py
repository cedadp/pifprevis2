"""Exports Excel générés uniquement en mémoire."""

from __future__ import annotations

from io import BytesIO

import pandas as pd

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def make_workbook(
    result: pd.DataFrame,
    rejected: pd.DataFrame,
    reconciliation: dict[str, pd.DataFrame] | None = None,
) -> bytes:
    """Crée un classeur résultat/rejets/rapprochement en mémoire."""
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        result.to_excel(writer, sheet_name="pgrm_complet", index=False)
        rejected.to_excel(writer, sheet_name="vols_ecartes", index=False)
        for name, frame in (reconciliation or {}).items():
            frame.to_excel(writer, sheet_name=name[:31], index=False)
    return buffer.getvalue()
