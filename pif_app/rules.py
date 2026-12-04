"""Règles métier pures ou sans effets de bord pour normaliser les programmes."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import time

import pandas as pd

from . import config


def normalize_af(frame: pd.DataFrame) -> pd.DataFrame:
    """Applique le renommage et l'ajustement des départs AF."""
    df = frame.copy().rename(columns=config.AF_RENAME)
    mask = df["A/D"].astype(str).str.upper().eq("D") & df["Affectation"].astype(str).eq(
        "F"
    )
    df.loc[mask, "Libellé terminal"] = "F"
    df["Source"] = "AF"
    return df


def normalize_adp(frame: pd.DataFrame) -> pd.DataFrame:
    """Renomme ADP, crée les colonnes de comptage et harmonise les terminaux."""
    df = frame.copy().rename(columns=config.ADP_RENAME)
    df["Pax LOC TOT"] = 0
    df["Pax CNT TOT"] = 0
    df["Libellé terminal"] = df["Libellé terminal"].map(
        lambda value: (
            config.TERMINAL_MAP.get(str(value), value) if pd.notna(value) else value
        )
    )
    df["Source"] = "ADP"
    return df


def canonical_flight(company: object, flight: object) -> str:
    """Produit un identifiant compagnie+vol stable, y compris si le vol est numérique."""
    comp = "" if pd.isna(company) else str(company).strip().upper()
    raw = "" if pd.isna(flight) else str(flight).strip().upper()
    if raw.endswith(".0") and raw[:-2].isdigit():
        raw = raw[:-2]
    if re.match(r"^[A-Z]{2,3}\d+$", raw):
        return raw
    if raw.isdigit():
        raw = raw.zfill(3)
    return f"{comp}{raw}"


def normalize_datetime(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Normalise l'heure en HH:MM:SS et sépare les lignes invalides du résultat."""
    df = frame.copy()
    good_times: list[time | None] = []
    reasons: list[str | None] = []
    for value in df["Horaire théorique"]:
        try:
            if pd.isna(value):
                raise ValueError("horaire vide")
            if hasattr(value, "hour") and hasattr(value, "minute"):
                h, m = int(value.hour), int(value.minute)
            else:
                text = str(value).strip().split()[-1]
                pieces = text.split(":")
                if len(pieces) < 2:
                    raise ValueError("format HH:MM attendu")
                h, m = int(pieces[0]), int(pieces[1])
            if not (0 <= h <= 23 and 0 <= m <= 59):
                raise ValueError("heure hors plage")
            good_times.append(time(h, m, 0))
            reasons.append(None)
        except (ValueError, TypeError, IndexError, OverflowError):
            good_times.append(None)
            reasons.append("Horaire théorique invalide")
    df["Horaire théorique"] = good_times
    rejected = df.loc[pd.Series(reasons, index=df.index).notna()].copy()
    if not rejected.empty:
        rejected["Motif écart"] = "Horaire théorique invalide"
    return df.loc[pd.Series(reasons, index=df.index).isna()].copy(), rejected


def enrich_flight_numbers(frame: pd.DataFrame) -> pd.DataFrame:
    """Ajoute une clé lisible respectant les zéros de tête des numéros de vol."""
    df = frame.copy()
    df["Num Vol complet"] = [
        canonical_flight(c, n) for c, n in zip(df["Cie Ope"], df["Num Vol"])
    ]
    return df


def fill_range_and_counts(frame: pd.DataFrame) -> pd.DataFrame:
    """Applique Plage=P4 et recalcule les correspondances selon la règle validée."""
    df = frame.copy()
    if "Plage" not in df.columns:
        df["Plage"] = "P4"
    else:
        df["Plage"] = df["Plage"].fillna("P4")
    loc = pd.to_numeric(df["Pax LOC TOT"], errors="coerce")
    pax = pd.to_numeric(df["PAX TOT"], errors="coerce")
    df["Pax CNT TOT"] = (pax - loc).where(loc.ne(0) & loc.notna(), 0)
    return df


def apply_satellites(
    frame: pd.DataFrame, sat5: Iterable[str] | None, sat6: Iterable[str] | None
) -> pd.DataFrame:
    """Affecte les satellites T1; sat5 est prioritaire."""
    df = frame.copy()
    sat6_set, sat5_set = set(sat6 or []), set(sat5 or [])
    df.loc[df["Cie Ope"].astype(str).isin(sat6_set), "Libellé terminal"] = (
        "Terminal 1_6"
    )
    df.loc[df["Cie Ope"].astype(str).isin(sat5_set), "Libellé terminal"] = (
        "Terminal 1_5"
    )
    return df
