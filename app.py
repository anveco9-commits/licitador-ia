import streamlit as st

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)

st.title("📄 LICITADOR IA")

archivo_pdf = st.file_uploader(
    "Seleccione las Bases Integradas en PDF",
    type=["pdf"]
)

if archivo_pdf is not None:
    st.success(f"Archivo cargado: {archivo_pdf.name}")
