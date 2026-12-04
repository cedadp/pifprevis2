"""Lecture en mémoire et contrôle des fichiers sources."""
from collections.abc import Iterable
from io import BytesIO

import pandas as pd

from .config import ADP_RENAME, ADP_REQUIRED, AF_REQUIRED, AF_SHEET, CONFIG_SHEET


class SchemaError(ValueError):
    """Fichier lisible mais incompatible avec le schéma attendu."""

def _check_columns(frame: pd.DataFrame, expected: Iterable[str], source: str) -> None:
    missing = [col for col in expected if col not in frame.columns]
    if missing:
        raise SchemaError(f"{source} : colonnes obligatoires manquantes : {', '.join(missing)}.")

def read_af(content: bytes) -> pd.DataFrame:
    """Lit la feuille Programme brut, vérifie ses champs et normalise leurs noms."""
    try:
        frame = pd.read_excel(BytesIO(content), sheet_name=AF_SHEET)
    except Exception as exc:
        raise SchemaError(f"Impossible de lire la feuille AF « {AF_SHEET} » : {exc}") from exc
    _check_columns(frame, AF_REQUIRED, "AF")
    frame = frame.loc[:, AF_REQUIRED].copy()
    frame.rename(columns={"Type Avion":"Sous-type avion", "Jour":"Jour (nb)", "Service emb/deb":"Libellé terminal", "Scheduled Local Time 2":"Horaire théorique"}, inplace=True)
    frame.loc[(frame["A/D"] == "D") & (frame["Affectation"] == "F"), "Libellé terminal"] = "F"
    return frame

def read_adp(content: bytes) -> pd.DataFrame:
    """Lit la première feuille ADP selon les noms de colonnes confirmés."""
    try:
        frame = pd.read_excel(BytesIO(content), sheet_name=0)
    except Exception as exc:
        raise SchemaError(f"Impossible de lire la première feuille ADP : {exc}") from exc
    _check_columns(frame, ADP_REQUIRED, "ADP")
    frame = frame.rename(columns=ADP_RENAME).copy()
    frame["Pax LOC TOT"] = 0
    frame["Pax CNT TOT"] = 0
    return frame

def read_config(content: bytes) -> dict[str, list[str]]:
    """Lit une fois les listes sat5/sat6 après vérification de la feuille et des champs."""
    try:
        frame = pd.read_excel(BytesIO(content), sheet_name=CONFIG_SHEET)
    except Exception as exc:
        raise SchemaError(f"Configuration satellites illisible (feuille « {CONFIG_SHEET} ») : {exc}") from exc
    _check_columns(frame, ["sat5", "sat6"], "Configuration")
    return {col: frame[col].dropna().astype(str).str.strip().loc[lambda s: s.ne("")].tolist() for col in ["sat5", "sat6"]}
