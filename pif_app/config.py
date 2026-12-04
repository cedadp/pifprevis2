"""Constantes et hypothèses métier de l'application PIF."""

from __future__ import annotations

from pathlib import Path

APP_TITLE = "Concaténation des programmes de vol"
AF_SHEET = "Programme brut"
ADP_SHEET = 0
AF_INPUT_COLUMNS = [
    "A/D",
    "Cie Ope",
    "Num Vol",
    "Porteur",
    "Type Avion",
    "Prov Dest",
    "Affectation",
    "Service emb/deb",
    "Local Date",
    "Semaine",
    "Jour",
    "Scheduled Local Time 2",
    "Plage",
    "Pax LOC TOT",
    "Pax CNT TOT",
    "PAX TOT",
]
AF_RENAME = {
    "Type Avion": "Sous-type avion",
    "Jour": "Jour (nb)",
    "Service emb/deb": "Libellé terminal",
    "Scheduled Local Time 2": "Horaire théorique",
}
ADP_RENAME = {
    "sens": "A/D",
    "Jour": "Local Date",
    "Nombre de passagers prévisionnels": "PAX TOT",
    "Terminal_format_saria": "Libellé terminal",
    "Numéro de vol": "Num Vol",
    "Code IATA compagnie": "Cie Ope",
    "Code aéroport IATA proche": "Prov Dest",
}
TERMINAL_MAP = {f"C2{letter}": f"Terminal 2{letter}" for letter in "ABCDEFG"} | {
    "C1": "Terminal 1",
    "CT": "Terminal 3",
}
ADP_EXCLUDED_TERMINALS = {"Terminal 2E", "Terminal 2F", "Terminal 2G"}
OUTPUT_COLUMNS = [
    "A/D",
    "Cie Ope",
    "Num Vol",
    "Num Vol complet",
    "Porteur",
    "Sous-type avion",
    "Prov Dest",
    "Affectation",
    "Libellé terminal",
    "Local Date",
    "Semaine",
    "Jour (nb)",
    "Plage",
    "Pax LOC TOT",
    "Pax CNT TOT",
    "PAX TOT",
]
SATELLITE_CONFIG_PATH = Path("fichier_config_PIF.xlsx")
SATELLITE_CONFIG_SHEET = "dispatch_sat"
# Hypothèse prudente: A/D est ajoutée à la clé pour ne pas fusionner une arrivée et un départ.
DEDUP_INCLUDE_DIRECTION = True
ADP_WINS_CROSS_SOURCE_DUPLICATES = True
KEEP_ADP_TERMINAL_FILTER_WHEN_ADP_ONLY = False
