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

    st.write("### Información del archivo")

    st.write(f"Nombre: {archivo_pdf.name}")

    st.write(f"Tamaño: {round(archivo_pdf.size / 1024,2)} KB")

    st.write(f"Tipo: {archivo_pdf.type}")

st.write(f"Tipo: {archivo_pdf.type}")
st.write("### Vista previa del PDF")

st.download_button(
    label="Descargar PDF",
    data=archivo_pdf,
    file_name=archivo_pdf.name,
    mime="application/pdf"
)
