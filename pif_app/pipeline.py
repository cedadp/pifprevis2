"""Orchestration du traitement, rapprochement et journal des rejets."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pandas as pd

from . import config
from .rules import (
    apply_satellites,
    enrich_flight_numbers,
    fill_range_and_counts,
    normalize_adp,
    normalize_af,
    normalize_datetime,
)


@dataclass
class PipelineResult:
    data: pd.DataFrame
    rejected: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    period: tuple[date | None, date | None] = (None, None)
    reconciliation: dict[str, pd.DataFrame] = field(default_factory=dict)


def _empty_rejected() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "Source",
            "A/D",
            "Cie Ope",
            "Num Vol",
            "Num Vol complet",
            "Local Date",
            "Horaire théorique",
            "Motif écart",
        ]
    )


def _key_set(frame: pd.DataFrame) -> set[tuple[str, ...]]:
    cols = ["Local Date", "Num Vol complet", "A/D"]
    if frame.empty:
        return set()
    return set(map(tuple, frame[cols].astype(str).to_numpy()))


def _reconcile(af: pd.DataFrame, adp: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Tableaux informatifs, établis sur ADP avant filtre de terminaux."""
    keys = ["Local Date", "Num Vol complet", "A/D"]
    af_idx = af.drop_duplicates(keys).set_index(keys, drop=False)
    adp_idx = adp.drop_duplicates(keys).set_index(keys, drop=False)
    common = af_idx.index.intersection(adp_idx.index)
    differences: list[dict[str, Any]] = []
    comparisons = [
        ("Libellé terminal", "terminal"),
        ("Horaire théorique", "horaire"),
        ("PAX TOT", "PAX TOT"),
        ("Sous-type avion", "sous-type avion"),
    ]
    for key in common:
        arow, drow = af_idx.loc[key], adp_idx.loc[key]
        if isinstance(arow, pd.DataFrame):
            arow = arow.iloc[0]
        if isinstance(drow, pd.DataFrame):
            drow = drow.iloc[0]
        base = {"Local Date": key[0], "Num Vol complet": key[1], "A/D": key[2]}
        for col, label in comparisons:
            av, dv = arow.get(col, pd.NA), drow.get(col, pd.NA)
            if pd.isna(av) and pd.isna(dv):
                continue
            if str(av) != str(dv):
                differences.append({**base, "Champ": label, "AF": av, "ADP": dv})
    af_keys, adp_keys = _key_set(af), _key_set(adp)
    af_missing = af.loc[
        [tuple(row) not in adp_keys for row in af[keys].astype(str).to_numpy()]
    ].copy()
    outside_af = af.loc[
        ~af["Libellé terminal"].isin(config.ADP_EXCLUDED_TERMINALS)
    ].copy()
    outside_keys = _key_set(outside_af)
    adp_outside = adp.loc[~adp["Libellé terminal"].isin(config.ADP_EXCLUDED_TERMINALS)]
    matches = adp_outside.loc[
        [tuple(row) in outside_keys for row in adp_outside[keys].astype(str).to_numpy()]
    ].copy()
    adp_restricted = adp.loc[
        adp["Libellé terminal"].isin(config.ADP_EXCLUDED_TERMINALS)
    ]
    restricted_no_af = adp_restricted.loc[
        [
            tuple(row) not in af_keys
            for row in adp_restricted[keys].astype(str).to_numpy()
        ]
    ].copy()
    return {
        "AF_ADP_hors_2EFG": matches.reset_index(drop=True),
        "Differences_vols_communs": pd.DataFrame(
            differences,
            columns=["Local Date", "Num Vol complet", "A/D", "Champ", "AF", "ADP"],
        ),
        "AF_absents_ADP": af_missing.reset_index(drop=True),
        "ADP_2EFG_absents_AF": restricted_no_af.reset_index(drop=True),
    }


def run_pipeline(
    af: pd.DataFrame | None = None,
    adp: pd.DataFrame | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    sat5: list[str] | None = None,
    sat6: list[str] | None = None,
) -> PipelineResult:
    if af is None and adp is None:
        raise ValueError("Chargez au moins un programme AF ou ADP.")
    frames: dict[str, pd.DataFrame] = {}
    rejects: list[pd.DataFrame] = []
    warnings: list[str] = []
    for source, raw in (("AF", af), ("ADP", adp)):
        if raw is None:
            continue
        df = normalize_af(raw) if source == "AF" else normalize_adp(raw)
        df = enrich_flight_numbers(df)
        parsed = pd.to_datetime(df["Local Date"], errors="coerce").dt.normalize()
        if parsed.isna().any():
            bad = df.loc[parsed.isna()].copy()
            bad["Motif écart"] = "Date locale invalide"
            rejects.append(bad)
        df["Local Date"] = parsed
        df = df.loc[parsed.notna()].copy()
        frames[source] = df
    bounds = {
        name: (df["Local Date"].min(), df["Local Date"].max())
        for name, df in frames.items()
        if not df.empty
    }
    if not bounds:
        raise ValueError("Aucune date valide dans les programmes chargés.")
    if len(bounds) == 2:
        af_start, af_end = bounds["AF"]
        adp_start, adp_end = bounds["ADP"]
        if max(af_start, adp_start) > min(af_end, adp_end):
            warnings.append(
                "Les programmes AF et ADP ne se recouvrent pas; traitement poursuivi."
            )
        min_default, max_default = (
            min(x[0] for x in bounds.values()),
            max(x[1] for x in bounds.values()),
        )
    else:
        min_default, max_default = next(iter(bounds.values()))
    start = pd.Timestamp(start_date or min_default.date()).normalize()
    end = pd.Timestamp(end_date or max_default.date()).normalize()
    if start > end:
        raise ValueError(
            "La date de début doit être antérieure ou égale à la date de fin."
        )
    loaded_counts = {name: len(df) for name, df in frames.items()}
    frames = {
        name: df.loc[df["Local Date"].between(start, end)].copy()
        for name, df in frames.items()
    }
    period_counts = {name: len(df) for name, df in frames.items()}
    reconciliation = (
        _reconcile(frames["AF"], frames["ADP"])
        if "AF" in frames and "ADP" in frames
        else {}
    )

    # Terminal ADP inconnu: avertir et conserver sans transformation.
    if "ADP" in frames:
        raw_terminal = (
            adp.rename(columns=config.ADP_RENAME)["Libellé terminal"]
            if adp is not None
            else pd.Series(dtype=object)
        )
        unknown = sorted(
            {str(v) for v in raw_terminal.dropna() if str(v) not in config.TERMINAL_MAP}
        )
        if unknown:
            warnings.append(
                "Codes terminal ADP inconnus conservés tels quels : "
                + ", ".join(unknown)
            )
    if "AF" in frames:
        df = frames["AF"]
        missing = df["Pax LOC TOT"].isna()
        if missing.any():
            bad = df.loc[missing].copy()
            bad["Motif écart"] = "Pax LOC TOT vide"
            rejects.append(bad)
        frames["AF"] = df.loc[~missing].copy()

    if "ADP" in frames and "AF" in frames:
        df = frames["ADP"]
        removed = df["Libellé terminal"].isin(config.ADP_EXCLUDED_TERMINALS)
        if removed.any():
            bad = df.loc[removed].copy()
            bad["Motif écart"] = "Terminal ADP 2E/2F/2G (périmètre AF)"
            rejects.append(bad)
            warnings.append(
                f"{int(removed.sum())} vol(s) ADP des terminaux 2E/2F/2G écarté(s) (périmètre AF)."
            )
        frames["ADP"] = df.loc[~removed].copy()
    elif "ADP" in frames and config.KEEP_ADP_TERMINAL_FILTER_WHEN_ADP_ONLY:
        df = frames["ADP"]
        removed = df["Libellé terminal"].isin(config.ADP_EXCLUDED_TERMINALS)
        if removed.any():
            bad = df.loc[removed].copy()
            bad["Motif écart"] = "Terminal ADP 2E/2F/2G"
            rejects.append(bad)
        frames["ADP"] = df.loc[~removed].copy()

    duplicates = 0
    if "AF" in frames and "ADP" in frames:
        adp_keys = _key_set(frames["ADP"])
        keys = (
            frames["AF"][["Local Date", "Num Vol complet", "A/D"]]
            .astype(str)
            .apply(tuple, axis=1)
        )
        mask = keys.isin(adp_keys)
        duplicates = int(mask.sum())
        if duplicates:
            bad = frames["AF"].loc[mask].copy()
            bad["Motif écart"] = "Doublon AF/ADP — ADP prioritaire"
            rejects.append(bad)
            frames["AF"] = frames["AF"].loc[~mask].copy()
        if duplicates:
            warnings.append(
                f"{duplicates} vol(s) AF également présent(s) dans ADP hors 2E/2F/2G; ADP conservé."
            )

    combined = pd.concat(list(frames.values()), ignore_index=True, sort=False)
    combined = fill_range_and_counts(combined)
    combined = apply_satellites(combined, sat5, sat6)
    combined, bad_times = normalize_datetime(combined)
    if not bad_times.empty:
        rejects.append(bad_times)
        warnings.append(
            f"{len(bad_times)} vol(s) écarté(s) : horaire théorique invalide."
        )
    if sat5 is None and sat6 is None:
        warnings.append(
            "Configuration satellites absente ou invalide : règle satellite ignorée."
        )
    out_columns = config.OUTPUT_COLUMNS + ["Horaire théorique", "Source"]
    for col in out_columns:
        if col not in combined:
            combined[col] = pd.NA
    combined = combined.loc[:, out_columns].reset_index(drop=True)
    rejected_all = (
        pd.concat(rejects, ignore_index=True, sort=False)
        if rejects
        else _empty_rejected()
    )
    metrics = {
        "lues": loaded_counts,
        "après_période": period_counts,
        "écartées_par_motif": rejected_all.get("Motif écart", pd.Series(dtype=str))
        .value_counts()
        .to_dict(),
        "lignes_sortie": len(combined),
        "doublons_AF_ADP": duplicates,
    }
    return PipelineResult(
        combined,
        rejected_all,
        warnings,
        metrics,
        (start.date(), end.date()),
        reconciliation,
    )
