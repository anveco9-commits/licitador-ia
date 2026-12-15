import streamlit as st
import fitz
import pytesseract
from PIL import Image
import io
import hmac
import hashlib
import re
import unicodedata
from supabase import create_client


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

    if "autenticado" not in st.session_state:
        st.session_state.autenticado = False

    if st.session_state.autenticado:
        return True

    st.title("🔐 LICITADOR IA")
    st.subheader("Acceso al sistema")

    with st.form("acceso"):

        password = st.text_input(
            "Contraseña",
            type="password"
        )

        ingresar = st.form_submit_button("Ingresar")

    if ingresar:

        correcta = st.secrets.get(
            "APP_PASSWORD", ""
        )

        if not correcta:
            st.error("Contraseña no configurada.")

        elif hmac.compare_digest(
            password,
            correcta
        ):

            st.session_state.autenticado = True
            st.rerun()

        else:
            st.error("Contraseña incorrecta.")

    return False


if not verificar_acceso():
    st.stop()


with st.sidebar:

    st.success("Sesión iniciada")

    if st.button("Cerrar sesión"):
        st.session_state.clear()
        st.rerun()


# ==================================================
# SUPABASE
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
# FASE 3 - ANALIZADOR DE REQUISITOS
# ==================================================

APARTADOS = [
    "Documentos para admisión de ofertas",
    "Documentos para acreditar los requisitos de calificación",
    "Documentación de presentación facultativa",
    "Perfeccionamiento del contrato"
]


SUBCATEGORIAS = {

    APARTADOS[0]: [
        "Documentos y anexos"
    ],

    APARTADOS[1]: [
        "Experiencia del postor en la especialidad",
        "Experiencia del personal clave",
        "Calificaciones del personal clave",
        "Equipamiento estratégico",
        "Infraestructura estratégica",
        "Participación en consorcio"
    ],

    APARTADOS[2]: [
        "Documentos para factores de evaluación",
        "Documentos para bonificaciones"
    ],

    APARTADOS[3]: [
        "Documentos para perfeccionar el contrato"
    ]
}


# ==================================================
# NORMALIZACIÓN
# ==================================================

def normalizar(texto):

    texto = unicodedata.normalize(
        "NFD",
        texto.lower()
    )

    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    texto = re.sub(r"\s+", " ", texto)

    return texto.strip()


# ==================================================
# PATRONES DE ENCABEZADOS
# ==================================================

ENCABEZADOS = {

    "admision": [
        r"documentos para la admision de (?:la |las )?ofertas?",
        r"documentacion de presentacion obligatoria",
        r"documentos para la admision"
    ],

    "acreditacion": [
        r"documentos para acreditar los requisitos de calificacion",
        r"documentos para acreditar requisitos de calificacion"
    ],

    "facultativa": [
        r"documentacion de presentacion facultativa",
        r"documentos de presentacion facultativa"
    ],

    "perfeccionamiento": [
        r"requisitos para perfeccionar el contrato",
        r"requisitos para el perfeccionamiento del contrato",
        r"documentos para el perfeccionamiento del contrato"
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
        r"documentos para acreditar los factores de evaluacion",
        r"factores de evaluacion"
    ],

    "bonificaciones": [
        r"bonificaciones",
        r"bonificacion"
    ]
}


# ==================================================
# IDENTIFICAR ENCABEZADOS
# ==================================================

def detectar_encabezado(linea):

    texto = normalizar(linea)

    texto = re.sub(
        r"^[\d.()a-zA-Z\s-]+?(?=[a-z])",
        "",
        texto
    ) if False else texto

    # Eliminar numeración inicial
    texto = re.sub(
        r"^\s*(?:\d+(?:\.\d+)*\.?|[a-z]\.|[a-z]\))\s*",
        "",
        texto
    )

    for clave, patrones in ENCABEZADOS.items():

        for patron in patrones:

            if re.fullmatch(
                patron + r"\s*:?",
                texto
            ):
                return clave

    return None


# ==================================================
# CONVERTIR TEXTO EN LÍNEAS CON PÁGINAS
# ==================================================

def obtener_lineas(texto):

    lineas = []
    pagina_actual = None

    for linea in texto.splitlines():

        marcador = re.search(
            r"--- PÁGINA (\d+)(?: \(OCR\))? ---",
            linea
        )

        if marcador:

            pagina_actual = int(
                marcador.group(1)
            )

            continue

        if linea.strip():

            lineas.append({
                "pagina": pagina_actual,
                "texto": linea.strip()
            })

    return lineas


# ==================================================
# LOCALIZAR SECCIONES
# ==================================================

def localizar_secciones(lineas):

    secciones = []

    for indice, linea in enumerate(lineas):

        clave = detectar_encabezado(
            linea["texto"]
        )

        if clave:

            secciones.append({
                "clave": clave,
                "inicio": indice,
                "pagina": linea["pagina"]
            })

    return secciones


# ==================================================
# IDENTIFICAR REQUISITOS
# ==================================================

def identificar_requisitos(texto):

    lineas = obtener_lineas(texto)

    secciones = localizar_secciones(lineas)

    resultados = []

    # ------------------------------------------------
    # IDENTIFICAR BLOQUES PRINCIPALES
    # ------------------------------------------------

    principales = {
        "admision",
        "acreditacion",
        "facultativa",
        "perfeccionamiento"
    }

    posiciones_principales = [
        (i, s["clave"])
        for i, s in enumerate(secciones)
        if s["clave"] in principales
    ]

    # ------------------------------------------------
    # MAPEO DE CATEGORÍAS
    # ------------------------------------------------

    mapa = {

        "admision": (
            APARTADOS[0],
            "Documentos y anexos"
        ),

        "experiencia_postor": (
            APARTADOS[1],
            "Experiencia del postor en la especialidad"
        ),

        "experiencia_personal": (
            APARTADOS[1],
            "Experiencia del personal clave"
        ),

        "calificaciones_personal": (
            APARTADOS[1],
            "Calificaciones del personal clave"
        ),

        "equipamiento": (
            APARTADOS[1],
            "Equipamiento estratégico"
        ),

        "infraestructura": (
            APARTADOS[1],
            "Infraestructura estratégica"
        ),

        "consorcio": (
            APARTADOS[1],
            "Participación en consorcio"
        ),

        "factores": (
            APARTADOS[2],
            "Documentos para factores de evaluación"
        ),

        "bonificaciones": (
            APARTADOS[2],
            "Documentos para bonificaciones"
        ),

        "facultativa": (
            APARTADOS[2],
            "Documentos para factores de evaluación"
        ),

        "perfeccionamiento": (
            APARTADOS[3],
            "Documentos para perfeccionar el contrato"
        )
    }

    # ------------------------------------------------
    # EXTRAER BLOQUES
    # ------------------------------------------------

    for indice, seccion in enumerate(secciones):

        clave = seccion["clave"]

        if clave not in mapa:
            continue

        inicio = seccion["inicio"]

        if indice + 1 < len(secciones):
            fin = secciones[indice + 1]["inicio"]
        else:
            fin = len(lineas)

        # Limitar extensión para evitar capturar
        # capítulos enteros por encabezados ausentes.
        fin = min(fin, inicio + 180)

        bloque = lineas[inicio:fin]

        if not bloque:
            continue

        apartado, subcategoria = mapa[clave]

        # Evitar clasificar menciones del índice:
        # se conserva la evidencia, pero el usuario
        # deberá revisar si es un encabezado real.
        contenido = "\n".join(
            item["texto"]
            for item in bloque
        )

        if len(contenido.strip()) < 20:
            continue

        resultados.append({

            "apartado": apartado,

            "subcategoria": subcategoria,

            "pagina": seccion["pagina"],

            "texto": contenido,

            "origen": clave
        })

    # ------------------------------------------------
    # IDENTIFICAR CONSORCIO EN ADMISIÓN
    # ------------------------------------------------

    for resultado in list(resultados):

        if resultado["apartado"] != APARTADOS[0]:
            continue

        contenido = normalizar(
            resultado["texto"]
        )

        if "promesa de consorcio" in contenido:

            resultados.append({

                "apartado": APARTADOS[1],

                "subcategoria": "Participación en consorcio",

                "pagina": resultado["pagina"],

                "texto": (
                    "Referencia a promesa de consorcio "
                    "en documentos de admisión.\n\n"
                    + resultado["texto"]
                ),

                "origen": "consorcio_admision"
            })

    # ------------------------------------------------
    # ELIMINAR DUPLICADOS EXACTOS
    # ------------------------------------------------

    unicos = []
    vistos = set()

    for resultado in resultados:

        clave = (
            resultado["apartado"],
            resultado["subcategoria"],
            resultado["pagina"],
            normalizar(resultado["texto"])
        )

        if clave not in vistos:

            vistos.add(clave)
            unicos.append(resultado)

    return unicos


# ==================================================
# EXTRAER DATOS RELEVANTES
# ==================================================

def extraer_datos(texto):

    datos = []

    montos = re.findall(
        r"S/\s*[\d.,]+",
        texto,
        re.IGNORECASE
    )

    porcentajes = re.findall(
        r"\b\d+(?:[.,]\d+)?\s*%",
        texto
    )

    plazos = re.findall(
        r"\b\d+\s*(?:\(\d+\)\s*)?"
        r"(?:años|meses|días|horas)\b",
        texto,
        re.IGNORECASE
    )

    for monto in dict.fromkeys(montos):
        datos.append(
            f"Monto mencionado: {monto}"
        )

    for porcentaje in dict.fromkeys(porcentajes):
        datos.append(
            f"Porcentaje mencionado: {porcentaje}"
        )

    for plazo in dict.fromkeys(plazos):
        datos.append(
            f"Plazo mencionado: {plazo}"
        )

    return datos


# ==================================================
# PRESENTACIÓN DE LOS CUATRO APARTADOS
# ==================================================

def mostrar_analisis(resultados):

    st.header("🔎 ANALIZADOR DE REQUISITOS")

    st.caption(
        "Resultados preliminares basados en "
        "encabezados y fragmentos del documento."
    )

    for numero, apartado in enumerate(
        APARTADOS,
        start=1
    ):

        st.divider()

        st.subheader(
            f"{numero}. {apartado.upper()}"
        )

        subcategorias = SUBCATEGORIAS[
            apartado
        ]

        for subcategoria in subcategorias:

            # ----------------------------------
            # SUBTÍTULOS DE CALIFICACIÓN
            # ----------------------------------

            if apartado == APARTADOS[1]:

                if subcategoria == (
                    "Experiencia del postor en la especialidad"
                ):

                    st.markdown(
                        "### A. Experiencia del postor "
                        "en la especialidad"
                    ) elif subcategoria == (
                    "Experiencia del personal clave"
                ):

                    st.markdown(
                        "### B. Capacidad técnica y profesional"
                    )

                    st.markdown(
                        "**B.1. Experiencia del personal clave**"
                    )

                elif subcategoria == (
                    "Calificaciones del personal clave"
                ):

                    st.markdown(
                        "**B.2. Calificaciones del personal clave**"
                    )

                elif subcategoria == (
                    "Equipamiento estratégico"
                ):

                    st.markdown(
                        "### C. Requisitos de calificación adicionales"
                    )

                    st.markdown(
                        "**C.1. Equipamiento estratégico**"
                    )

                elif subcategoria == (
                    "Infraestructura estratégica"
                ):

                    st.markdown(
                        "**C.2. Infraestructura estratégica**"
                    )

                elif subcategoria == (
                    "Participación en consorcio"
                ):

                    st.markdown(
                        "**C.3. Participación en consorcio**"
                    )

            else:

                st.markdown(
                    f"### {subcategoria}"
                )

            # ----------------------------------
            # FILTRAR RESULTADOS
            # ----------------------------------

            encontrados = [

                resultado

                for resultado in resultados

                if (
                    resultado["apartado"] == apartado
                    and resultado["subcategoria"] == subcategoria
                )

            ]

            if not encontrados:

                st.info(
                    "No identificado en el documento "
                    "con las reglas actuales."
                )

                continue

            st.write(
                f"Fragmentos encontrados: "
                f"{len(encontrados)}"
            )

            # ----------------------------------
            # MOSTRAR REQUISITOS
            # ----------------------------------

            for indice, requisito in enumerate(
                encontrados,
                start=1
            ):

                pagina = requisito["pagina"]

                if pagina is None:
                    pagina_texto = "No identificada"
                else:
                    pagina_texto = str(pagina)

                with st.expander(
                    f"Requisito {indice} "
                    f"| Página {pagina_texto}"
                ):

                    st.write(
                        f"**Página del PDF:** "
                        f"{pagina_texto}"
                    )

                    st.markdown(
                        "**Texto identificado en las bases:**"
                    )

                    st.text_area(
                        "Contenido",
                        value=requisito["texto"],
                        height=260,
                        key=(
                            f"texto_{numero}_"
                            f"{subcategoria}_{indice}"
                        )
                    )

                    datos = extraer_datos(
                        requisito["texto"]
                    )

                    if datos:

                        st.markdown(
                            "**Datos detectados:**"
                        )

                        for dato in datos:
                            st.write(f"- {dato}")

    st.info(
        "Los resultados son preliminares. "
        "La ausencia de coincidencias no significa "
        "que el requisito no exista. "
        "Verifique las exigencias y su carácter "
        "obligatorio, facultativo o condicionado "
        "contra las bases originales."
    )


# ==================================================
# PANTALLA PRINCIPAL
# ==================================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y análisis "
    "de bases de licitaciones públicas"
)


# ==================================================
# VERIFICACIÓN OCR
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

    st.success(
        f"Archivo cargado: {archivo_pdf.name}"
    )

    st.write(
        f"Tamaño: "
        f"{round(archivo_pdf.size / 1024, 2)} KB"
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

    identificador = hashlib.sha256(
        pdf_bytes
    ).hexdigest()

    if st.session_state.get(
        "archivo_procesado"
    ) != identificador:

        st.session_state.pop(
            "texto_extraido", None
        )

        st.session_state.pop(
            "requisitos_detectados", None
        )

        st.session_state.archivo_procesado = (
            identificador
        )

    # ======================================
    # LECTURA DEL PDF
    # ======================================

    st.subheader(
        "Lectura automática del PDF"
    )

    if st.button("Analizar PDF"):

        texto_completo = ""

        paginas_digitales = 0
        paginas_escaneadas = 0
        paginas_sin_resultado = 0

        st.session_state.pop(
            "texto_extraido", None
        )

        st.session_state.pop(
            "requisitos_detectados", None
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
    # RESULTADOS DEL PDF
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

                requisitos = identificar_requisitos(
                    texto
                )

                st.session_state.requisitos_detectados = (
                    requisitos
                )

        if "requisitos_detectados" in st.session_state:

            requisitos = (
                st.session_state.requisitos_detectados
            )

            mostrar_analisis(
                requisitos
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

                except Exception:

                    st.error(
                        "No se pudo guardar la licitación. "
                        "Revise la conexión y los permisos "
                        "de Supabase."
                    )
