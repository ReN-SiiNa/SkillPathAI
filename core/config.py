"""One place to read settings, from environment variables or Streamlit secrets.

Environment wins over secrets, so a shell export can override a committed-by-accident file.
Nothing here ever raises: a missing secrets.toml just means "not configured".
"""
import os


def setting(key: str, default: str = "") -> str:
    val = os.environ.get(key)
    if val:
        return val
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default
