"""Constantes et contrat de données AF/ADP."""
AF_SHEET = "Programme brut"
CONFIG_SHEET = "dispatch_sat"
OUTPUT_SHEET = "pgrm_complet"
ADP_TERMINALS = {"C2A":"Terminal 2A", "C2B":"Terminal 2B", "C2C":"Terminal 2C", "C2D":"Terminal 2D", "C2E":"Terminal 2E", "C2F":"Terminal 2F", "C2G":"Terminal 2G", "C1":"Terminal 1", "CT":"Terminal 3"}
AF_REQUIRED = ["A/D", "Cie Ope", "Num Vol", "Porteur", "Type Avion", "Prov Dest", "Affectation", "Service emb/deb", "Local Date", "Semaine", "Jour", "Scheduled Local Time 2", "Plage", "Pax LOC TOT", "Pax CNT TOT", "PAX TOT"]
ADP_RENAME = {"sens":"A/D", "Jour":"Local Date", "Nombre de passagers prévisionnels":"PAX TOT", "Terminal_format_saria":"Libellé terminal", "Numéro de vol":"Num Vol", "Code IATA compagnie":"Cie Ope", "Code aéroport IATA proche":"Prov Dest"}
ADP_REQUIRED = list(ADP_RENAME) + ["Horaire théorique", "Sous-type avion"]
# Schéma de sortie explicite; index conservé sans nom comme dans le fichier aval historique.
OUTPUT_COLUMNS = ["A/D", "Cie Ope", "Num Vol", "Porteur", "Sous-type avion", "Prov Dest", "Affectation", "Libellé terminal", "Local Date", "Semaine", "Jour (nb)", "Horaire théorique", "Plage", "Pax LOC TOT", "Pax CNT TOT", "PAX TOT", "Etat du vol"]
