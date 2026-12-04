"""Interface Streamlit multi-étapes, légère et avec résultat conservé en session."""
from __future__ import annotations

import hashlib
from datetime import date
from io import BytesIO

import pandas as pd
import streamlit as st

from concat_app.cache import cached_adp, cached_af, cached_config
from concat_app.config import OUTPUT_SHEET
from concat_app.io import SchemaError
from concat_app.pipeline import run_pipeline

st.set_page_config(page_title="Concaténation des programmes", page_icon="📦", layout="wide")
st.title("📦 Concaténation des programmes de vol")
st.caption("Étapes : Concaténation → Affectation (scénarios à venir) → Traitement → Visualisation → Export métier.")
st.session_state.setdefault("resultat", None)
st.session_state.setdefault("rejets", None)
st.session_state.setdefault("warnings", [])
left, right = st.columns(2)
with left:
    af_upload = st.file_uploader("Programme AF (.xlsx)", type=["xlsx"], key="af")
with right:
    adp_upload = st.file_uploader("Programme ADP (.xlsx)", type=["xlsx"], key="adp")
period = st.expander("Période de traitement (facultatif)")
with period:
    c1, c2 = st.columns(2)
    start = c1.date_input("Du", value=None)
    end = c2.date_input("Au", value=None)
if st.button("Lancer le traitement", type="primary", disabled=(af_upload is None and adp_upload is None)):
    try:
        af_bytes = af_upload.getvalue() if af_upload else None
        adp_bytes = adp_upload.getvalue() if adp_upload else None
        # Empreinte du contenu pour identité/cache, plutôt qu'un cache sans argument.
        st.session_state["input_hashes"] = {k: hashlib.sha256(v).hexdigest() for k,v in (("AF",af_bytes),("ADP",adp_bytes)) if v is not None}
        af = cached_af(af_bytes) if af_bytes is not None else None
        adp = cached_adp(adp_bytes) if adp_bytes is not None else None
        try:
            with open("fichier_config_PIF.xlsx", "rb") as f: config_bytes = f.read()
            config = cached_config(config_bytes)
        except FileNotFoundError:
            st.error("Configuration absente : fichier_config_PIF.xlsx doit être fourni à côté de l'application.")
            st.stop()
        result = run_pipeline(af, adp, config, start=start, end=end)
        st.session_state["resultat"] = result.data
        st.session_state["rejets"] = result.rejected
        st.session_state["warnings"] = result.warnings
        st.session_state["stats"] = result.stats
    except (SchemaError, ValueError, KeyError) as exc:
        st.error(str(exc))
        st.stop()
if st.session_state["resultat"] is not None:
    for message in st.session_state["warnings"]: st.warning(message)
    st.success(f"Traitement terminé : {len(st.session_state['resultat'])} ligne(s) en sortie.")
    st.write("Comptages", st.session_state.get("stats", {}))
    display_data = st.session_state["resultat"].copy()
    for column in display_data.select_dtypes(include="object").columns:
        display_data[column] = display_data[column].astype("string")
    st.dataframe(display_data, width="stretch")
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        st.session_state["resultat"].to_excel(writer, sheet_name=OUTPUT_SHEET, index=True, index_label=None)
    filename = f"pgrm_complet_{date.today().isoformat()}.xlsx"
    st.download_button("Télécharger le programme complet", data=buffer.getvalue(), file_name=filename,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    rejects = st.session_state["rejets"]
    if rejects is not None and len(rejects):
        st.warning(f"{len(rejects)} ligne(s) écartée(s), détail exportable ci-dessous.")
        rb = BytesIO()
        with pd.ExcelWriter(rb, engine="xlsxwriter") as writer: rejects.to_excel(writer, sheet_name="lignes_ecartees", index=False)
        st.download_button("Télécharger les lignes écartées", data=rb.getvalue(), file_name="lignes_ecartees.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
st.divider()
st.subheader("Étapes suivantes")
st.info("Affectation / comparaison scénario A-B, traitement métier, visualisation et export métier sont des placeholders : elles ne modifient pas encore les données.")
