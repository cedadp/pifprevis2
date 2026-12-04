"""Fonctions pures des principales règles métier AF/ADP."""
import math
import re
from datetime import datetime, time
from typing import Any

import numpy as np
import pandas as pd

from .config import ADP_TERMINALS


def map_adp_terminals(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Mappe chaque code terminal ADP complet et retourne les codes inconnus."""
    out = frame.copy(); codes = out["Libellé terminal"].astype("string")
    unknown = sorted(set(codes.dropna()) - ADP_TERMINALS.keys())
    out["Libellé terminal"] = codes.map(ADP_TERMINALS).fillna(codes)
    return out, unknown

def truncate_period(af: pd.DataFrame | None, adp: pd.DataFrame | None, start: Any = None, end: Any = None) -> tuple[pd.DataFrame | None, pd.DataFrame | None, list[str]]:
    """Utilise l'intersection si deux sources se recouvrent; sinon poursuit sans troncature commune."""
    msgs: list[str] = []
    if af is not None and adp is not None:
        a0,a1 = pd.to_datetime(af["Local Date"]).min(),pd.to_datetime(af["Local Date"]).max()
        b0,b1 = pd.to_datetime(adp["Local Date"]).min(),pd.to_datetime(adp["Local Date"]).max()
        lo,hi=max(a0,b0),min(a1,b1)
        if lo>hi: msgs.append("Les périodes AF et ADP ne se recouvrent pas : traitement poursuivi sans troncature commune.")
        else:
            af=af.loc[pd.to_datetime(af["Local Date"]).between(lo,hi)].copy()
            adp=adp.loc[pd.to_datetime(adp["Local Date"]).between(lo,hi)].copy()
    for label,frame in (("AF",af),("ADP",adp)):
        if frame is None or (start is None and end is None): continue
        dates=pd.to_datetime(frame["Local Date"])
        if start is not None: frame=frame.loc[dates>=pd.Timestamp(start)].copy(); dates=pd.to_datetime(frame["Local Date"])
        if end is not None: frame=frame.loc[dates<=pd.Timestamp(end)].copy()
        if label=="AF": af=frame
        else: adp=frame
    return af,adp,msgs

def drop_adp_airfrance_terminals(frame: pd.DataFrame) -> tuple[pd.DataFrame,int]:
    """En double-source, retire les vols ADP en 2E/2F/2G."""
    mask=frame["Libellé terminal"].isin(["Terminal 2E","Terminal 2F","Terminal 2G"])
    return frame.loc[~mask].copy(),int(mask.sum())

def parse_time(value: Any) -> time | None:
    """Accepte datetime/time/heure texte; rejette proprement les valeurs numériques ambiguës."""
    if value is None or value is pd.NaT or (isinstance(value,float) and math.isnan(value)): return None
    if isinstance(value,time): return value.replace(second=0,microsecond=0)
    if isinstance(value,(datetime,pd.Timestamp,np.datetime64)):
        try: return pd.Timestamp(value).time().replace(second=0,microsecond=0)
        except (ValueError,TypeError,OverflowError): return None
    if isinstance(value,(int,float,np.integer,np.floating)):
        if isinstance(value,(float,np.floating)) and 0<=float(value)<1:
            mins=round(float(value)*1440); return time(mins//60%24,mins%60)
        return None
    text=str(value).strip()
    if not text or text.lower() in {"nat","nan","none"}: return None
    match=re.fullmatch(r"(?:\d{4}-\d{2}-\d{2}[ T])?(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?",text)
    if not match: return None
    try: return time(int(match.group(1)),int(match.group(2)))
    except ValueError: return None

def normalize_hour(frame: pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame]:
    """Retourne séparément les heures normalisées et les lignes invalides."""
    out=frame.copy(); parsed=out["Horaire théorique"].map(parse_time)
    rejected=out.loc[parsed.isna()].copy(); out=out.loc[parsed.notna()].copy()
    out["Horaire théorique"]=parsed.loc[parsed.notna()]
    return out,rejected

def drop_missing_local_pax(frame: pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame]:
    """Conserve la suppression historique des passagers locaux manquants et les journalise."""
    mask=frame["Pax LOC TOT"].isna()
    return frame.loc[~mask].copy(),frame.loc[mask].copy()

def fill_missing_range(frame: pd.DataFrame) -> pd.DataFrame:
    """Remplace une plage manquante par P4."""
    out=frame.copy(); out["Plage"]=out["Plage"].fillna("P4") if "Plage" in out else "P4"
    return out

def recalculate_connections(frame: pd.DataFrame) -> pd.DataFrame:
    """CNT=PAX-LOC pour LOC non nul; CNT=0 pour LOC nul (choix métier confirmé)."""
    out=frame.copy(); out["Pax CNT TOT"]=0
    mask=out["Pax LOC TOT"].ne(0)&out["Pax LOC TOT"].notna()
    out.loc[mask,"Pax CNT TOT"]=out.loc[mask,"PAX TOT"]-out.loc[mask,"Pax LOC TOT"]
    return out

def apply_satellite_dispatch(frame: pd.DataFrame, config: dict[str,list[str]]) -> pd.DataFrame:
    """Affecte sat6 puis sat5; sat5 a priorité sur sat6."""
    out=frame.copy()
    out.loc[out["Cie Ope"].isin(config.get("sat6",[])),"Libellé terminal"]="Terminal 1_6"
    out.loc[out["Cie Ope"].isin(config.get("sat5",[])),"Libellé terminal"]="Terminal 1_5"
    return out
