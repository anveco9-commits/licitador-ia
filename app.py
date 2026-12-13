import streamlit as st
import fitz
import pytesseract
from PIL import Image
import io
import hmac
from supabase import create_client


# ==========================================
# CONFIGURACIÓN DE LA APLICACIÓN
# ==========================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)


# ==========================================
# SISTEMA DE AUTENTICACIÓN
# ==========================================

def verificar_acceso():

    if "autenticado" not in st.session_state:
        st.session_state.autenticado = False

    if st.session_state.autenticado:
        return True

    st.title("🔐 LICITADOR IA")
    st.subheader("Acceso al sistema")

    st.write(
        "Ingrese su contraseña para acceder a la aplicación."
    )

    with st.form("formulario_acceso"):

        password = st.text_input(
            "Contraseña",
            type="password"
        )

        ingresar = st.form_submit_button(
            "Ingresar"
        )

    if ingresar:

        try:
            password_correcta = st.secrets["APP_PASSWORD"]

            if not password_correcta:
                st.error(
                    "La contraseña no está configurada."
                )

            elif hmac.compare_digest(
                password,
                password_correcta
            ):

                st.session_state.autenticado = True
                st.rerun()

            else:

                st.error(
                    "Contraseña incorrecta."
                )

        except KeyError:

            st.error(
                "No se encontró APP_PASSWORD en Secrets."
            )

    return False


if not verificar_acceso():
    st.stop()


# ==========================================
# CERRAR SESIÓN
# ==========================================

with st.sidebar:

    st.success("Sesión iniciada")

    if st.button("Cerrar sesión"):

        st.session_state.autenticado = False
        st.rerun()


# ==========================================
# PANTALLA PRINCIPAL
# ==========================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y análisis de bases "
    "de licitaciones públicas"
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
        f"Tesseract OCR instalado correctamente. "
        f"Versión: {version}"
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

    st.subheader("Información del archivo")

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

    st.subheader("Lectura automática del PDF")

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

                        # PDF DIGITAL
                        if texto_pagina.strip():

                            texto_completo += (
                                f"\n\n--- PÁGINA {numero + 1} ---\n"
                                + texto_pagina
                            )

                            paginas_digitales += 1

                        # PDF ESCANEADO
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
                                    f"\n\n--- PÁGINA {numero + 1} (OCR) ---\n"
                                    + texto_ocr
                                )

                                paginas_escaneadas += 1

                            else:

                                paginas_sin_resultado += 1

                        progreso.progress(
                            (numero + 1) / total_paginas
                        )

            # ==================================
            # RESULTADOS
            # ==================================

            st.success(
                "Procesamiento del PDF finalizado"
            )

            st.write(
                f"Total de páginas: {total_paginas}"
            )

            st.write(
                f"Páginas digitales: {paginas_digitales}"
            )

            st.write(
                f"Páginas leídas mediante OCR: "
                f"{paginas_escaneadas}"
            )

            st.write(
                f"Páginas sin texto detectado: "
                f"{paginas_sin_resultado}"
            )

            if texto_completo.strip():

                st.subheader("Texto extraído")

                st.text_area(
                    "Contenido del documento",
                    value=texto_completo[:10000],
                    height=450
                )

                st.download_button(
                    label="Descargar texto completo",
                    data=texto_completo.encode("utf-8"),
                    file_name="texto_extraido.txt",
                    mime="text/plain"
                )

            else:

                st.warning(
                    "No se pudo extraer texto del documento."
                )

        except Exception as e:

            st.error(
                f"Error durante el procesamiento: {e}"
            )
