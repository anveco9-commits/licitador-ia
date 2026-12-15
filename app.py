import streamlit as st
import fitz
import pytesseract
from PIL import Image
from supabase import create_client

import io
import re
import hmac
import hashlib
import unicodedata


# ==================================================
# CONFIGURACIÓN
# ==================================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)


# ==================================================
# AUTENTICACIÓN
# ==================================================

def verificar_acceso():

    if st.session_state.get("autenticado", False):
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

        correcta = st.secrets.get("APP_PASSWORD", "")

        if correcta and hmac.compare_digest(
            password, correcta
        ):
            st.session_state.autenticado = True
            st.rerun()

        else:
            st.error(
                "Contraseña incorrecta o no configurada."
            )

    return False


if not verificar_acceso():
    st.stop()


with st.sidebar:

    st.success("Sesión iniciada")

    if st.button("Cerrar sesión"):
        st.session_state.clear()
        st.rerun()


# ==================================================
# CONEXIÓN CON SUPABASE
# ==================================================

@st.cache_resource
def conectar_supabase():

    url = st.secrets["SUPABASE_URL"]
    clave = st.secrets["SUPABASE_SECRET_KEY"]

    if not url or not clave:
        raise ValueError(
            "Faltan credenciales de Supabase."
        )

    return create_client(url, clave)


# ==================================================
# FASE 3 - ESTRUCTURA DEFINITIVA
# ==================================================

APARTADOS = [

    (
        "Documentos para admisión de ofertas",
        [
            "Documentos y anexos"
        ]
    ),

    (
        "Documentos para acreditar los requisitos de calificación",
        [
            "Experiencia del postor en la especialidad",
            "Experiencia del personal clave",
            "Calificaciones del personal clave",
            "Equipamiento estratégico",
            "Infraestructura estratégica",
            "Participación en consorcio"
        ]
    ),

    (
        "Documentación de presentación facultativa",
        [
            "Documentos para factores de evaluación",
            "Documentos para bonificaciones"
        ]
    ),

    (
        "Perfeccionamiento del contrato",
        [
            "Documentos posteriores a la buena pro"
        ]
    )

]


# ==================================================
# NORMALIZACIÓN
# ==================================================

def normalizar(texto):

    texto = unicodedata.normalize(
        "NFD",
        texto.lower()
    )

    texto = "".join(
        caracter
        for caracter in texto
        if unicodedata.category(caracter) != "Mn"
    )

    return re.sub(
        r"\s+",
        " ",
        texto
    ).strip()


def limpiar_encabezado(texto):

    texto = normalizar(texto)

    texto = re.sub(
        r"^\s*(?:\d+(?:\.\d+)*\.?|[a-z]\)|[a-z]\.)\s*",
        "",
        texto
    )

    return texto.strip(" .:-")


# ==================================================
# PATRONES DE REQUISITOS
# ==================================================

PATRONES = {

    "admision": [
        r"documentos para la admision de (?:la |las )?ofertas?",
        r"documentos para la admision"
    ],

    "acreditacion": [
        r"documentos para acreditar (?:los )?requisitos de calificacion"
    ],

    "facultativa": [
        r"documentacion de presentacion facultativa",
        r"documentos de presentacion facultativa"
    ],

    "contrato": [
        r"requisitos para perfeccionar el contrato",
        r"requisitos para el perfeccionamiento del contrato"
    ],

    "experiencia_postor": [
        r"experiencia del postor en la especialidad"
    ],

    "experiencia_personal": [
        r"experiencia del personal clave"
    ],

    "calificaciones_personal": [
        r"calificaciones del personal clave",
        r"calificacion del personal clave",
        r"formacion academica del personal clave",
        r"capacitacion del personal clave"
    ],

    "equipamiento": [
        r"equipamiento estrategico"
    ],

    "infraestructura": [
        r"infraestructura estrategica"
    ],

    "consorcio": [
        r"participacion en consorcio",
        r"condiciones de los consorcios",
        r"condiciones para la participacion en consorcio"
    ],

    "factores": [
        r"documentos para (?:acreditar )?(?:los )?factores de evaluacion"
    ],

    "bonificaciones": [
        r"documentos para (?:acreditar )?bonificaciones"
    ]

}


# ==================================================
# RELACIÓN DE REQUISITOS Y APARTADOS
# ==================================================

MAPA = {

    "admision": (0, 0),

    "experiencia_postor": (1, 0),

    "experiencia_personal": (1, 1),

    "calificaciones_personal": (1, 2),

    "equipamiento": (1, 3),

    "infraestructura": (1, 4),

    "consorcio": (1, 5),

    "factores": (2, 0),

    "bonificaciones": (2, 1),

    "contrato": (3, 0)

}


# ==================================================
# IDENTIFICAR ENCABEZADOS
# ==================================================

def detectar_encabezado(linea):

    texto = limpiar_encabezado(linea)

    for clave, patrones in PATRONES.items():

        for patron in patrones:

            if re.fullmatch(patron, texto):
                return clave

    return None


# ==================================================
# EXTRAER REQUISITOS SIN MEZCLAR SECCIONES
# ==================================================

def extraer_requisitos(paginas):

    lineas = []

    for numero_pagina, contenido in paginas:

        for linea in contenido.splitlines():

            if linea.strip():

                lineas.append(
                    {
                        "pagina": numero_pagina,
                        "texto": linea.strip()
                    }
                )

    eventos = []

    # ------------------------------------------
    # IDENTIFICAR ENCABEZADOS Y LÍMITES
    # ------------------------------------------

    for indice, elemento in enumerate(lineas):

        linea = elemento["texto"]

        clave = detectar_encabezado(linea)

        texto_limpio = limpiar_encabezado(linea)

        numeracion = re.match(
            r"^\s*(\d+(?:\.\d+){1,3})\.?\s+",
            normalizar(linea)
        )

        numero = (
            numeracion.group(1)
            if numeracion
            else ""
        )

        limite = bool(
            re.fullmatch(
                r"(?:capitulo\s+[ivxlcdm]+|"
                r"seccion\s+\w+|"
                r"contenido de las ofertas|"
                r"requisitos de calificacion|"
                r"factores de evaluacion|"
                r"terminos de referencia|"
                r"otras penalidades|"
                r"anexos?)",
                texto_limpio
            )
        )

        if numero:

            if (
                numero.startswith("2.2.")
                or numero.startswith("2.3")
                or numero.startswith("2.4")
                or numero.startswith("3.3")
            ):
                limite = True

        if clave or limite:

            eventos.append(
                {
                    "indice": indice,
                    "clave": clave,
                    "numero": numero
                }
            )

    # ------------------------------------------
    # EXTRAER CADA BLOQUE POR SEPARADO
    # ------------------------------------------

    resultados = []

    vistos = set()

    for posicion, evento in enumerate(eventos):

        clave = evento["clave"]

        if clave not in MAPA and clave != "facultativa":
            continue

        inicio = evento["indice"]

        if posicion + 1 < len(eventos):

            fin = eventos[
                posicion + 1
            ]["indice"]

        else:

            fin = len(lineas)

        bloque = lineas[inicio:fin]

        if len(bloque) < 2:
            continue

        contenido = "\n".join(
            elemento["texto"]
            for elemento in bloque
        )

        if len(contenido.strip()) < 70:
            continue

        # --------------------------------------
        # CLASIFICACIÓN
        # --------------------------------------

        if clave == "facultativa":

            apartado = 2
            subcategoria = 0

        else:

            apartado, subcategoria = MAPA[clave]

        pagina = lineas[inicio]["pagina"]

        identificador = (
            apartado,
            subcategoria,
            pagina,
            normalizar(contenido)
        )

        if identificador in vistos:
            continue

        vistos.add(identificador)

        resultados.append(
            {
                "apartado": apartado,
                "subcategoria": subcategoria,
                "pagina": pagina,
                "texto": contenido
            }
        )

    return resultados


# ==================================================
# EXTRAER MONTOS, PLAZOS Y PORCENTAJES
# ==================================================

def extraer_datos(texto):

    patrones = [

        r"S/\s*[\d.,]+",

        r"\b\d+(?:[.,]\d+)?\s*%",

        (
            r"\b\d+\s*(?:\(\d+\)\s*)?"
            r"(?:años|meses|días|horas)\b"
        )

    ]

    resultados = []

    for patron in patrones:

        encontrados = re.findall(
            patron,
            texto,
            flags=re.IGNORECASE
        )

        resultados.extend(encontrados)

    return list(
        dict.fromkeys(resultados)
    )[:25]


# ==================================================
# MOSTRAR LOS CUATRO APARTADOS
# ==================================================

def mostrar_resultados(resultados):

    st.header("🔎 ANALIZADOR DE REQUISITOS")

    for numero, (
        apartado,
        subcategorias
    ) in enumerate(APARTADOS):

        st.subheader(
            f"{numero + 1}. {apartado.upper()}"
        )

        for indice, subcategoria in enumerate(
            subcategorias
        ):

            # ----------------------------------
            # ORGANIZACIÓN INTERNA
            # ----------------------------------

            if numero == 1 and indice == 1:

                st.markdown(
                    "### Capacidad técnica y profesional"
                )

            if numero == 1 and indice == 3:

                st.markdown(
                    "### Requisitos de calificación adicionales"
                )

            st.markdown(
                f"**{subcategoria}**"
            )

            # ----------------------------------
            # FILTRAR RESULTADOS
            # ----------------------------------

            encontrados = [

                requisito

                for requisito in resultados

                if (
                    requisito["apartado"] == numero
                    and requisito["subcategoria"] == indice
                )

            ]

            if not encontrados:

                st.info(
                    "No identificado con las reglas actuales. "
                    "Revisar las bases originales."
                )

                continue

            # ----------------------------------
            # MOSTRAR REQUISITOS
            # ----------------------------------

            for posicion, requisito in enumerate(
                encontrados,
                start=1
            ):

                pagina = requisito["pagina"]

                with st.expander(
                    f"Fragmento {posicion} "
                    f"| Página {pagina}"
                ):

                    st.write(
                        f"**Página del PDF:** {pagina}"
                    )

                    st.text_area(
                        "Texto original del requisito",
                        value=requisito["texto"],
                        height=250,
                        key=(
                            f"requisito_{numero}_"
                            f"{indice}_{posicion}"
                        )
                    )

                    datos = extraer_datos(
                        requisito["texto"]
                    )

                    if datos:

                        st.markdown(
                            "**Datos identificados:**"
                        )

                        for dato in datos:

                            st.write(
                                f"- {dato}"
                            )

        if numero < 3:
            st.divider()

    st.info(
        "Resultados preliminares. "
        "Verifique los requisitos, su obligatoriedad "
        "y las formas de acreditación contra las "
        "bases originales."
    )


# ==================================================
# PANTALLA PRINCIPAL
# ==================================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y análisis de "
    "bases de licitaciones públicas"
)


# ==================================================
# VERIFICACIÓN DEL OCR
# ==================================================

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


# ==================================================
# CARGA DEL PDF
# ==================================================

st.subheader("Cargar bases de licitación")

archivo_pdf = st.file_uploader(
    "Seleccione las Bases Integradas en PDF",
    type=["pdf"]
)


if archivo_pdf is not None:

    pdf_bytes = archivo_pdf.getvalue()

    identificador = hashlib.sha256(
        pdf_bytes
    ).hexdigest()

    if st.session_state.get(
        "archivo_procesado"
    ) != identificador:

        for clave in [
            "texto_extraido",
            "paginas_extraidas",
            "requisitos_detectados"
        ]:

            st.session_state.pop(
                clave,
                None
            )

        st.session_state.archivo_procesado = (
            identificador
        )

    st.success(
        f"Archivo cargado: {archivo_pdf.name}"
    )

    st.write(
        f"Tamaño: {archivo_pdf.size / 1024:.2f} KB"
    )

    st.download_button(
        "Descargar PDF original",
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

        paginas = []

        paginas_digitales = 0
        paginas_ocr = 0
        paginas_sin_texto = 0

        for clave in [
            "texto_extraido",
            "paginas_extraidas",
            "requisitos_detectados"
        ]:

            st.session_state.pop(
                clave,
                None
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

                        texto = pagina.get_text(
                            "text"
                        )

                        if texto.strip():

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

                            texto = (
                                pytesseract.image_to_string(
                                    imagen,
                                    lang="spa",
                                    config="--psm 3"
                                )
                            )

                            if texto.strip():

                                paginas_ocr += 1

                            else:

                                paginas_sin_texto += 1

                        paginas.append(
                            (
                                numero + 1,
                                texto
                            )
                        )

                        progreso.progress(
                            (numero + 1) / total_paginas
                        )

            texto_completo = "".join(

                f"\n\n--- PÁGINA {numero} ---\n{texto}"

                for numero, texto in paginas

            )

            st.session_state.paginas_extraidas = (
                paginas
            )

            if any(
                texto.strip()
                for _, texto in paginas
            ):

                st.session_state.texto_extraido = (
                    texto_completo
                )

            st.success(
                "Procesamiento del PDF finalizado"
            )

            st.write(
                f"Páginas digitales: {paginas_digitales}"
            )

            st.write(
                f"Páginas OCR: {paginas_ocr}"
            )

            st.write(
                f"Páginas sin texto: {paginas_sin_texto}"
            )

        except Exception as e:

            st.error(
                f"Error al procesar PDF: {e}"
            )

    # ======================================
    # RESULTADOS
    # ======================================

    if st.session_state.get("texto_extraido"):

        texto = st.session_state.texto_extraido

        st.subheader("Texto extraído")

        st.text_area(
            "Contenido del documento",
            value=texto[:10000],
            height=350
        )

        st.download_button(
            "Descargar texto completo",
            data=texto.encode("utf-8"),
            file_name="texto_extraido.txt",
            mime="text/plain"
        )

        # ==================================
        # FASE 3: ANALIZADOR
        # ==================================

        st.divider()

        st.header(
            "FASE 3: ANALIZADOR DE REQUISITOS"
        )

        if st.button(
            "Identificar requisitos"
        ):

            with st.spinner(
                "Identificando requisitos..."
            ):

                requisitos = extraer_requisitos(
                    st.session_state.paginas_extraidas
                )

                st.session_state.requisitos_detectados = (
                    requisitos
                )

        if "requisitos_detectados" in st.session_state:

            mostrar_resultados(
                st.session_state.requisitos_detectados
            )

        # ==================================
        # GUARDADO EN SUPABASE
        # ==================================

        st.divider()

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

                    datos = {

                        "nombre_licitacion": nombre.strip(),

                        "entidad": entidad.strip(),

                        "codigo_proceso": codigo.strip(),

                        "nombre_archivo": archivo_pdf.name,

                        "texto_extraido": texto,

                        "estado": "Pendiente"

                    }

                    respuesta = (
                        conectar_supabase()
                        .table("licitaciones")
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

                except Exception:

                    st.error(
                        "No se pudo guardar la licitación. "
                        "Revise la conexión y los permisos "
                        "de Supabase."
                    )
