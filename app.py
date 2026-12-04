"""Interface Streamlit PIF."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pif_app.export import XLSX_MIME, make_workbook
from pif_app.io import SchemaError, read_satellites, read_source
from pif_app.pipeline import run_pipeline

st.set_page_config(
    page_title="Concaténation des programmes", page_icon="✈️", layout="wide"
)
st.title("✈️ Concaténation des programmes de vol")
st.caption("Application unique — les résultats restent en mémoire de session.")
step = st.radio(
    "Étape",
    ["Concaténation", "Traitement", "Visualisation", "Export métier"],
    horizontal=True,
)
if step == "Concaténation":
    st.subheader("Charger les programmes")
    af_file = st.file_uploader(
        "Programme AF (feuille « Programme brut »)", type=["xlsx", "xls"], key="af"
    )
    adp_file = st.file_uploader(
        "Programme ADP (première feuille)", type=["xlsx", "xls"], key="adp"
    )
    satellite_file = st.file_uploader(
        "Configuration satellites facultative", type=["xlsx"], key="sat"
    )
    af_df = adp_df = None
    try:
        af_df = read_source(af_file.getvalue(), "AF") if af_file else None
        adp_df = read_source(adp_file.getvalue(), "ADP") if adp_file else None
    except SchemaError as exc:
        st.error(str(exc))
    bounds = []
    for frame in (af_df, adp_df):
        if frame is not None:
            col = "Local Date" if "Local Date" in frame else "Jour"
            parsed = pd.to_datetime(frame[col], errors="coerce").dropna()
            if not parsed.empty:
                bounds.extend([parsed.min().date(), parsed.max().date()])
    selected_period = None
    if bounds:
        lower, upper = min(bounds), max(bounds)
        selected = st.date_input(
            "Période de traitement",
            value=(lower, upper),
            min_value=lower,
            max_value=upper,
        )
        if isinstance(selected, tuple) and len(selected) == 2:
            selected_period = selected
    if st.button(
        "Lancer le traitement",
        disabled=af_file is None and adp_file is None,
        type="primary",
    ):
        sat5, sat6, sat_message = read_satellites(
            satellite_file.getvalue() if satellite_file else None
        )
        kwargs = {"sat5": sat5, "sat6": sat6}
        if selected_period:
            kwargs.update(start_date=selected_period[0], end_date=selected_period[1])
        try:
            result = run_pipeline(af_df, adp_df, **kwargs)
            st.session_state["pipeline_result"] = result
            st.session_state["satellite_notice"] = sat_message
            st.success("Concaténation terminée.")
        except (SchemaError, ValueError, KeyError) as exc:
            st.error(str(exc))
if step == "Traitement":
    st.subheader("Traitement")
    st.info("Lancez la concaténation pour consulter le résultat en session.")
if step == "Visualisation":
    st.subheader("Visualisation")
    st.info("Les tableaux de rapprochement sont disponibles après traitement.")
if step == "Export métier":
    st.subheader("Export métier")
    st.info("L’export métier complémentaire est à venir.")
result = st.session_state.get("pipeline_result")
if result is not None:
    st.divider()
    st.subheader("Résumé de concaténation")
    st.write(f"Période sélectionnée : {result.period[0]} → {result.period[1]}")
    st.json(result.metrics)
    for warning in result.warnings:
        st.warning(warning)
    satellite_notice = st.session_state.get("satellite_notice")
    if satellite_notice:
        st.warning(satellite_notice)
    st.dataframe(result.data.head(100), use_container_width=True)
    if not result.rejected.empty:
        st.warning(f"{len(result.rejected)} ligne(s) écartée(s)")
        st.dataframe(
            result.rejected.groupby("Motif écart", dropna=False)
            .size()
            .rename("Nombre")
            .reset_index(),
            use_container_width=True,
        )
    for name, frame in result.reconciliation.items():
        with st.expander(f"Rapprochement — {name} ({len(frame)})"):
            st.dataframe(frame, use_container_width=True)
    workbook = make_workbook(result.data, result.rejected, result.reconciliation)
    st.download_button(
        "Télécharger le programme complet et le contrôle",
        workbook,
        file_name=f"pgrm_complet_{date.today().isoformat()}.xlsx",
        mime=XLSX_MIME,
    )
