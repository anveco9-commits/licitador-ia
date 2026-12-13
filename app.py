import streamlit as st
import fitz
import pytesseract
from PIL import Image
import io

# ==========================================
# IMPORTACIÓN DE SUPABASE
# ==========================================

from supabase import create_client


# ==========================================
# CONFIGURACIÓN DE LA APLICACIÓN
# ==========================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura de bases de licitaciones públicas"
)


# ==========================================
# VERIFICACIÓN DEL MOTOR OCR
# ==========================================

st.subheader("Estado del motor OCR")

try:
    version = pytesseract.get_tesseract_version()

    idiomas = pytesseract.get_languages(
        config=""
    )

    st.success(
        f"Tesseract OCR instalado correctamente. Versión: {version}"
    )

    if "spa" in idiomas:
        st.success(
            "Idioma español disponible"
        )
    else:
        st.warning(
            "Idioma español no disponible"
        )

except Exception as e:
    st.error(
        f"Error al verificar OCR: {e}"
    )


# ==========================================
# CARGA DEL PDF
# ==========================================

st.subheader("Cargar bases de licitación")

archivo_pdf = st.file_uploader(
    "Seleccione las Bases Integradas en PDF",
    type=["pdf"]
)


if archivo_pdf is not None:

    st.success(
        f"Archivo cargado: {archivo_pdf.name}"
    )

    st.subheader(
        "Información del archivo"
    )

    st.write(
        f"Nombre: {archivo_pdf.name}"
    )

    st.write(
        f"Tamaño: {round(archivo_pdf.size / 1024, 2)} KB"
    )

    pdf_bytes = archivo_pdf.getvalue()

    st.download_button(
        label="Descargar PDF original",
        data=pdf_bytes,
        file_name=archivo_pdf.name,
        mime="application/pdf"
    )

    # ======================================
    # PROCESAMIENTO DEL PDF
    # ======================================

    st.subheader(
        "Lectura automática del PDF"
    )

    if st.button("Analizar PDF"):

        texto_completo = ""

        paginas_digitales = 0
        paginas_escaneadas = 0
        paginas_sin_resultado = 0

        try:

            with st.spinner(
                "Procesando documento. Espere..."
            ):

                with fitz.open(
                    stream=pdf_bytes,
                    filetype="pdf"
                ) as pdf:

                    total_paginas = len(pdf)

                    progreso = st.progress(0)

                    for numero, pagina in enumerate(pdf):

                        texto_pagina = pagina.get_text(
                            "text"
                        )

                        # ==========================
                        # PDF CON TEXTO DIGITAL
                        # ==========================

                        if texto_pagina.strip():

                            texto_completo += (
                                f"\n\n--- PÁGINA {numero + 1} ---\n"
                                + texto_pagina
                            )

                            paginas_digitales += 1

                        # ==========================
                        # PDF ESCANEADO
                        # ==========================

                        else:

                            pix = pagina.get_pixmap(
                                matrix=fitz.Matrix(2, 2),
                                alpha=False
                            )

                            imagen = Image.open(
                                io.BytesIO(
                                    pix.tobytes("png")
                                )
                            )

                            texto_ocr = (
                                pytesseract.image_to_string(
                                    imagen,
                                    lang="spa",
                                    config="--psm 3"
                                )
                            )

                            if texto_ocr.strip():

                                texto_completo += (
                    
