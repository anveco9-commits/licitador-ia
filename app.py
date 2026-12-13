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
# AUTENTICACIÓN
# ==========================================

def verificar_acceso():

    if "autenticado" not in st.session_state:
        st.session_state.autenticado = False

    if st.session_state.autenticado:
        return True

    st.title("🔐 LICITADOR IA")
    st.subheader("Acceso al sistema")

    with st.form("formulario_acceso"):

        password = st.text_input(
            "Contraseña",
            type="password"
        )

        ingresar = st.form_submit_button("Ingresar")

    if ingresar:

        password_correcta = st.secrets.get(
            "APP_PASSWORD", ""
        )

        if not password_correcta:

            st.error(
                "APP_PASSWORD no está configurada."
            )

        elif hmac.compare_digest(
            password,
            password_correcta
        ):

            st.session_state.autenticado = True
            st.rerun()

        else:

            st.error("Contraseña incorrecta.")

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

        st.session_state.pop(
            "texto_extraido", None
        )

        st.session_state.pop(
            "archivo_procesado", None
        )

        st.rerun()


# ==========================================
# CONEXIÓN CON SUPABASE
# ==========================================

@st.cache_resource
def conectar_supabase():

    url = st.secrets["SUPABASE_URL"]

    clave = st.secrets["SUPABASE_SECRET_KEY"]

    if not url or not clave:
        raise ValueError(
            "Faltan credenciales de Supabase."
        )

    return create_client(url, clave)


# ==========================================
# PANTALLA PRINCIPAL
# ==========================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y almacenamiento "
    "de bases de licitaciones públicas"
)


# ==========================================
# VERIFICACIÓN DEL OCR
# ==========================================

st.subheader("Estado del motor OCR")

try:

    version = pytesseract.get_tesseract_version()

    idiomas = pytesseract.get_languages(
        config=""
    )

    st.success(
        f"Tesseract OCR instalado. Versión: {version}"
    )

    if "spa" in idiomas:

        st.success("Idioma español disponible")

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

    pdf_bytes = archivo_pdf.getvalue()

    st.success(
        f"Archivo cargado: {archivo_pdf.name}"
    )

    st.write(
        f"Tamaño: {round(archivo_pdf.size / 1024, 2)} KB"
    )

    st.download_button(
        "Descargar PDF original",
        data=pdf_bytes,
        file_name=archivo_pdf.name,
        mime="application/pdf"
    )

    # ======================================
    # IDENTIFICACIÓN DEL DOCUMENTO
    # ======================================

    import hashlib

    identificador = hashlib.sha256(
        pdf_bytes
    ).hexdigest()

    if st.session_state.get(
        "archivo_procesado"
    ) != identificador:

        st.session_state.pop(
            "texto_extraido", None
        )

        st.session_state.archivo_procesado = (
            identificador
        )

    # ======================================
    # ANÁLISIS DEL PDF
    # ======================================

    st.subheader("Lectura automática del PDF")

    if st.button("Analizar PDF"):

        texto_completo = ""

        paginas_digitales = 0
        paginas_escaneadas = 0
        paginas_sin_resultado = 0

        st.session_state.pop(
            "texto_extraido", None
        )

        try:

            with st.spinner(
                "Procesando documento..."
            ):

                with fitz.open(
                    stream=pdf_bytes,
                    filetype="pdf"
                ) as pdf:

                    total_paginas = len(pdf)

                    if total_paginas == 0:
                        raise ValueError(
                            "El PDF no contiene páginas."
                        )

                    progreso = st.progress(0)

                    for numero, pagina in enumerate(pdf):

                        texto_pagina = pagina.get_text(
                            "text"
                        )

                        if texto_pagina.strip():

                            texto_completo += (
                                f"\n\n--- PÁGINA {numero + 1} ---\n"
                                + texto_pagina
                            )

                            paginas_digitales += 1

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
                f"Páginas OCR: {paginas_escaneadas}"
            )

            st.write(
                f"Páginas sin texto: {paginas_sin_resultado}"
            )

            if texto_completo.strip():

                st.session_state.texto_extraido = (
                    texto_completo
                )

            else:

                st.warning(
                    "No se pudo extraer texto."
                )

        except Exception as e:

            st.error(
                f"Error al procesar PDF: {e}"
            )

    # ======================================
    # RESULTADOS Y GUARDADO
    # ======================================

    if st.session_state.get("texto_extraido"):

        texto = st.session_state.texto_extraido

        st.subheader("Texto extraído")

        st.text_area(
            "Contenido del documento",
            value=texto[:10000],
            height=450
        )

        st.download_button(
            "Descargar texto completo",
            data=texto.encode("utf-8"),
            file_name="texto_extraido.txt",
            mime="text/plain"
        )

        # ==================================
        # REGISTRO DE LICITACIÓN
        # ==================================

        st.subheader(
            "Guardar licitación en Supabase"
        )

        with st.form("formulario_licitacion"):

            nombre = st.text_input(
                "Nombre de la licitación"
            )

            entidad = st.text_input(
                "Entidad contratante"
            )

            codigo = st.text_input(
                "Código del procedimiento"
            )

            guardar = st.form_submit_button(
                "Guardar licitación"
            )

        if guardar:

            if not nombre.strip():

                st.warning(
                    "Ingrese el nombre de la licitación."
                )

            else:

                try:

                    supabase = conectar_supabase()

                    datos = {
                        "nombre_licitacion": nombre.strip(),
                        "entidad": entidad.strip(),
                        "codigo_proceso": codigo.strip(),
                        "nombre_archivo": archivo_pdf.name,
                        "texto_extraido": texto,
                        "estado": "Pendiente"
                    }

                    respuesta = (
                        supabase.table("licitaciones")
                        .insert(datos)
                        .execute()
                    )

                    if respuesta.data:

                        st.success(
                            "Licitación guardada "
                            "correctamente en Supabase."
                        )

                        st.write(
                            f"ID registrado: "
                            f"{respuesta.data[0]['id']}"
                        )

                    else:

                        st.warning(
                            "No se confirmó el registro."
                        )

                except Exception as e:

                    st.error(
                        "No se pudo guardar la licitación. "
                        "Revise la conexión y los permisos "
                        "de Supabase."
                    )
