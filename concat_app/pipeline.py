"""Orchestration indépendante de Streamlit pour traiter une ou deux sources."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .config import OUTPUT_COLUMNS
from .rules import (
    apply_satellite_dispatch,
    drop_adp_airfrance_terminals,
    drop_missing_local_pax,
    fill_missing_range,
    map_adp_terminals,
    normalize_hour,
    recalculate_connections,
    truncate_period,
)


@dataclass
class PipelineResult:
    """Sorties, exclusions explicites et messages informatifs du traitement."""
    data: pd.DataFrame
    rejected: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)

def _flight_key(frame: pd.DataFrame, adp: bool) -> pd.Series:
    """Clé rapprochement sensible au sens/date/compagnie/vol, sans zéros initiaux."""
    date = pd.to_datetime(frame["Local Date"], errors="coerce").dt.strftime("%Y-%m-%d")
    airline = frame["Cie Ope"].fillna("").astype(str).str.upper().str.strip()
    raw = frame["Num Vol"].fillna("").astype(str).str.upper().str.strip().str.replace(r"\.0$", "", regex=True)
    if adp:
        number = raw.str.replace(r"^[A-Z]+", "", regex=True)
    else:
        number = raw
    number = number.str.lstrip("0").replace("", "0")
    direction = frame["A/D"].fillna("").astype(str).str.upper().str.strip()
    return date + "|" + direction + "|" + airline + "|" + number

def compare_programs(af: pd.DataFrame | None, adp: pd.DataFrame | None) -> tuple[list[str], int]:
    """Signale les différences d'inventaire et d'heure sans dédoublonner les entrées."""
    if af is None or adp is None: return [], 0
    warnings: list[str] = []
    ka, kd = _flight_key(af, False), _flight_key(adp, True)
    set_a, set_d = set(ka), set(kd)
    only_a, only_d = len(set_a-set_d), len(set_d-set_a)
    if only_a: warnings.append(f"Comparaison AF/ADP : {only_a} clé(s) de vol AF sans correspondance ADP.")
    if only_d: warnings.append(f"Comparaison AF/ADP : {only_d} clé(s) de vol ADP sans correspondance AF (avant filtre 2E/2F/2G).")
    # Le métier demande de signaler les vols AF hors 2E/2F/2G présents aussi dans ADP
    # et de prendre en compte le programme ADP : la sortie garde ses deux lignes,
    # mais ce constat est explicite pour éviter une double-comptabilisation invisible.
    af_term = af["Libellé terminal"].fillna("").astype(str).str.upper()
    outside = ~af_term.isin(["F", "EL", "G", "2E", "2F", "2G", "TERMINAL 2E", "TERMINAL 2F", "TERMINAL 2G"])
    out_common = int((outside & ka.isin(set_d)).sum())
    if out_common:
        warnings.append(f"Attention : {out_common} vol(s) AF hors affectations 2E/2F/2G apparaissent aussi dans ADP; le programme ADP est à prendre en compte (les lignes source restent visibles).")
    # Comparaison d'horaire pour les clés communes uniques.
    left = pd.DataFrame({"key":ka, "time":af["Horaire théorique"].map(lambda x: str(x)[:5])}).drop_duplicates("key")
    right = pd.DataFrame({"key":kd, "time":adp["Horaire théorique"].map(lambda x: str(x)[11:16] if len(str(x)) > 10 else str(x)[:5])}).drop_duplicates("key")
    common = left.merge(right, on="key", suffixes=("_AF", "_ADP"))
    diffs = int((common["time_AF"] != common["time_ADP"]).sum())
    if diffs: warnings.append(f"Comparaison horaire : {diffs} vol(s) commun(s) présentent un horaire différent.")
    return warnings, diffs

def _shape(frame: pd.DataFrame, source: str) -> pd.DataFrame:
    """Aligne chaque source sur les colonnes exportées, sans colonnes ADP imprévues."""
    out = frame.copy()
    if "Etat du vol" not in out: out["Etat du vol"] = pd.NA
    for col in OUTPUT_COLUMNS:
        if col not in out: out[col] = pd.NA
    return out.loc[:, OUTPUT_COLUMNS]

def run_pipeline(af: pd.DataFrame | None, adp: pd.DataFrame | None,
                 satellite_config: dict[str, list[str]], start: Any = None, end: Any = None) -> PipelineResult:
    """Exécute la concaténation, les filtres validés, la comparaison et le suivi des rejets."""
    if af is None and adp is None: raise ValueError("Charger au moins un programme AF ou ADP.")
    warnings: list[str] = []
    if adp is not None:
        adp, unknown = map_adp_terminals(adp)
        if unknown: warnings.append("Codes de terminaux ADP non mappés : " + ", ".join(unknown))
    af, adp, date_warnings = truncate_period(af, adp, start, end)
    warnings.extend(date_warnings)
    diff_warnings, time_diff = compare_programs(af, adp)
    warnings.extend(diff_warnings)
    rejected_parts: list[pd.DataFrame] = []
    stats = {"lignes_af_initiales": 0 if af is None else len(af), "lignes_adp_initiales": 0 if adp is None else len(adp),
             "adp_terminaux_exclus": 0, "pax_loc_manquants": 0, "horaires_invalides": 0,
             "ecarts_horaires_communs": time_diff}
    frames: list[pd.DataFrame] = []
    if af is not None:
        af, miss = drop_missing_local_pax(af)
        stats["pax_loc_manquants"] = len(miss)
        if len(miss): miss = miss.copy(); miss["Motif rejet"] = "Pax LOC TOT manquant"; rejected_parts.append(miss)
        frames.append(af)
    if adp is not None:
        if af is not None:
            adp, excluded = drop_adp_airfrance_terminals(adp)
            stats["adp_terminaux_exclus"] = excluded
        frames.append(adp)
    if stats["pax_loc_manquants"]:
        warnings.append(f"{stats['pax_loc_manquants']} ligne(s) supprimée(s) : Pax LOC TOT manquant.")
    processed: list[pd.DataFrame] = []
    for frame in frames:
        # Cette règle est sans effet si la source possède déjà une Plage.
        frame = fill_missing_range(frame)
        frame = recalculate_connections(frame)
        frame = apply_satellite_dispatch(frame, satellite_config)
        frame, bad = normalize_hour(frame)
        if len(bad):
            bad = bad.copy(); bad["Motif rejet"] = "Horaire théorique invalide"; rejected_parts.append(bad)
            stats["horaires_invalides"] += len(bad)
        processed.append(frame)
    if stats["horaires_invalides"]:
        warnings.append(f"{stats['horaires_invalides']} ligne(s) supprimée(s) : horaire invalide.")
    combined = pd.concat(processed, ignore_index=True) if processed else pd.DataFrame(columns=OUTPUT_COLUMNS)
    combined = combined.reset_index(drop=True)
    result = _shape(combined, "concat")
    rejected = pd.concat(rejected_parts, ignore_index=True, sort=False) if rejected_parts else pd.DataFrame(columns=[*OUTPUT_COLUMNS, "Motif rejet"])
    stats["lignes_sortie"] = len(result)
    stats["lignes_rejetees"] = len(rejected)
    return PipelineResult(result, rejected, warnings, stats)
