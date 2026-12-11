import streamlit as st
import fitz
import pytesseract
from PIL import Image
import io

# ==========================================
# CONFIGURACIÓN DE LA APLICACIÓN
# ==========================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)

st.title("📄 LICITADOR IA")

st.write("Sistema de gestión y lectura de bases de licitaciones públicas")

# ==========================================
# VERIFICACIÓN DEL MOTOR OCR
# ==========================================

st.subheader("Estado del motor OCR")

try:
    version = pytesseract.get_tesseract_version()

    idiomas = pytesseract.get_languages(config="")

    st.success(f"Tesseract OCR instalado correctamente. Versión: {version}")

    if "spa" in idiomas:
        st.success("Idioma español disponible")
    else:
        st.warning("El idioma español no está disponible")

except Exception as e:
    st.error(f"No se pudo verificar Tesseract OCR: {e}")

# ==========================================
# CARGA DEL PDF
# ==========================================

st.subheader("Cargar bases de licitación")

archivo_pdf = st.file_uploader(
    "Seleccione las Bases Integradas en PDF",
    type=["pdf"]
)

if archivo_pdf is not None:

    st.success(f"Archivo cargado: {archivo_pdf.name}")

    # ======================================
    # INFORMACIÓN DEL ARCHIVO
    # ======================================

    st.subheader("Información del archivo")

    st.write(f"Nombre: {archivo_pdf.name}")

    st.write(
        f"Tamaño: {round(archivo_pdf.size / 1024, 2)} KB"
    )

    # ======================================
    # DESCARGAR PDF
    # ======================================

    st.subheader("Descargar PDF")

    pdf_bytes = archivo_pdf.getvalue()

    st.download_button(
        label="Descargar PDF",
        data=pdf_bytes,
        file_name=archivo_pdf.name,
        mime="application/pdf"
    )

    # ======================================
    # EXTRAER TEXTO DEL PDF
    # ======================================

    st.subheader("Texto extraído del PDF")

    try:

        with fitz.open(
            stream=pdf_bytes,
            filetype="pdf"
        ) as pdf:

            st.write(f"Número de páginas: {len(pdf)}")

            texto = ""

            paginas_sin_texto = 0

            for pagina in pdf:

                contenido = pagina.get_text()

                if contenido.strip():

                    texto += contenido + "\n"

                else:

                    paginas_sin_texto += 1

            # ==================================
            # RESULTADOS
            # ==================================

            if texto.strip():

                st.success(
                    "Texto digital extraído correctamente"
                )

                st.text_area(
                    "Contenido detectado",
                    value=texto[:5000],
                    height=400
                )

            else:

                st.warning(
                    "Este PDF parece escaneado o no contiene texto seleccionable."
                )

            if paginas_sin_texto > 0:

                st.info(
                    f"Páginas sin texto digital: {paginas_sin_texto}"
                )

    except Exception as e:

        st.error(f"Error al procesar el PDF: {e}")
