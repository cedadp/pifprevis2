"""Lecture des fichiers, validation de schéma et mise en cache par contenu."""

from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from io import BytesIO

import pandas as pd

from . import config


class SchemaError(ValueError):
    """Erreur de schéma d'entrée explicite et présentable à l'utilisateur."""


@lru_cache(maxsize=8)
def _read_excel_cached(content_hash: str, data: bytes, source: str) -> pd.DataFrame:
    """Lit les octets identifiés par leur hash; la clé change avec le fichier."""
    del content_hash
    if source == "AF":
        return pd.read_excel(
            BytesIO(data), sheet_name=config.AF_SHEET, usecols=config.AF_INPUT_COLUMNS
        )
    return pd.read_excel(
        BytesIO(data),
        sheet_name=config.ADP_SHEET,
        usecols=[
            "sens",
            "Jour",
            "Horaire théorique",
            "Code IATA compagnie",
            "Numéro de vol",
            "Code aéroport IATA proche",
            "Sous-type avion",
            "Terminal_format_saria",
            "Nombre de passagers prévisionnels",
        ],
    )


def read_source(data: bytes, source: str) -> pd.DataFrame:
    """Lit une source et vérifie ses colonnes essentielles."""
    digest = sha256(data).hexdigest()
    try:
        frame = _read_excel_cached(digest, data, source).copy()
    except (ValueError, KeyError, ImportError) as exc:
        raise SchemaError(f"Lecture {source} impossible : {exc}") from exc
    expected = set(config.AF_INPUT_COLUMNS if source == "AF" else config.ADP_RENAME)
    missing = sorted(expected.difference(frame.columns))
    if missing:
        raise SchemaError(
            f"Schéma {source} incomplet; colonnes manquantes : {', '.join(missing)}"
        )
    if frame.empty:
        raise SchemaError(f"Le fichier {source} ne contient aucune ligne de données.")
    return frame


def read_satellites(
    upload: bytes | None = None,
) -> tuple[list[str] | None, list[str] | None, str | None]:
    """Charge la configuration satellites facultative; renvoie aussi un avertissement."""
    path = config.SATELLITE_CONFIG_PATH
    try:
        if upload is not None:
            frame = pd.read_excel(
                BytesIO(upload), sheet_name=config.SATELLITE_CONFIG_SHEET
            )
        elif path.exists():
            frame = pd.read_excel(path, sheet_name=config.SATELLITE_CONFIG_SHEET)
        else:
            return (
                None,
                None,
                "Configuration satellites absente : règle satellite ignorée.",
            )
        if not {"sat5", "sat6"}.issubset(frame.columns):
            return (
                None,
                None,
                "Configuration satellites invalide (colonnes sat5/sat6 absentes) : règle ignorée.",
            )
        return (
            frame["sat5"].dropna().astype(str).tolist(),
            frame["sat6"].dropna().astype(str).tolist(),
            None,
        )
    except (
        OSError,
        ValueError,
        KeyError,
        ImportError,
        TypeError,
    ) as exc:  # fichier optionnel
        return (
            None,
            None,
            f"Configuration satellites inutilisable : {exc}; règle ignorée.",
        )
