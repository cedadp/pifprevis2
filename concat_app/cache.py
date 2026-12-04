"""Caches Streamlit bornés dont les clés incluent les octets des fichiers."""
import streamlit as st

from .io import read_adp, read_af, read_config


@st.cache_data(show_spinner=False, max_entries=8)
def cached_af(content: bytes):
    """Cache AF clé par contenu; les remplacements de fichier invalidant la clé."""
    return read_af(content)

@st.cache_data(show_spinner=False, max_entries=8)
def cached_adp(content: bytes):
    """Cache ADP clé par contenu."""
    return read_adp(content)

@st.cache_data(show_spinner=False, max_entries=2)
def cached_config(content: bytes):
    """Cache de configuration clé par contenu, pour les reruns de l'interface."""
    return read_config(content)
