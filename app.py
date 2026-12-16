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

        correcta = st.secrets.get(
            "APP_PASSWORD", ""
        )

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
        "DOCUMENTOS PARA ADMISIÓN DE OFERTAS",
        [
            "Documentos y anexos"
        ]
    ),

    (
        "DOCUMENTOS PARA ACREDITAR LOS REQUISITOS DE CALIFICACIÓN",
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
        "DOCUMENTACIÓN DE PRESENTACIÓN FACULTATIVA",
        [
            "Documentos para factores de evaluación",
            "Documentos para bonificaciones"
        ]
    ),

    (
        "PERFECCIONAMIENTO DEL CONTRATO",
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
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    return re.sub(
        r"\s+",
        " ",
        texto
    ).strip()


# ==================================================
# CONSTRUIR LÍNEAS CON PÁGINAS
# ==================================================

def construir_lineas(paginas):

    lineas = []

    for pagina, contenido in paginas:

        for linea in contenido.splitlines():

            if not linea.strip():
                continue

            lineas.append({
                "pagina": pagina,
                "texto": linea.strip(),
                "normal": normalizar(linea)
            })

    return lineas


# ==================================================
# DETECCIÓN FLEXIBLE DE ENCABEZADOS
# ==================================================

def buscar_encabezado(
    lineas,
    patrones,
    inicio=0,
    fin=None
):

    if fin is None:
        fin = len(lineas)

    if isinstance(patrones, str):
        patrones = [patrones]

    for i in range(inicio, fin):

        # Permite encabezados divididos
        # hasta en tres líneas consecutivas.

        for cantidad in (1, 2, 3):

            if i + cantidad > fin:
                continue

            texto = " ".join(
                lineas[j]["normal"]
                for j in range(i, i + cantidad)
            )

            for patron in patrones:

                if re.fullmatch(patron, texto):
                    return i

    return None


# ==================================================
# ENCABEZADOS PRINCIPALES
# ==================================================

PATRONES_PRINCIPALES = {

    "admision": [
        r"2\.2\.1\.1\.?\s*documentos para la admision de (?:la |las )?ofertas?"
    ],

    "acreditacion": [
        r"2\.2\.1\.2\.?\s*documentos para acreditar (?:los )?requisitos de calificacion"
    ],

    "facultativa": [
        r"2\.2\.2\.?\s*documentacion de presentacion facultativa"
    ],

    "contrato": [
        r"2\.3\.?\s*requisitos para (?:el )?perfeccionamiento del contrato"
    ],

    "contrato_fin": [
        r"2\.4\.?\s*perfeccionamiento del contrato"
    ]

}


# ==================================================
# DELIMITAR SECCIONES
# ==================================================

def delimitar(
    lineas,
    inicio,
    fin
):

    if inicio is None or fin is None:
        return []

    if inicio >= fin:
        return []

    return lineas[inicio:fin]


# ==================================================
# CREAR REQUISITO
# ==================================================

def crear_requisito(
    apartado,
    subcategoria,
    bloque,
    condicion="Según bases"
):

    if not bloque:
        return None

    texto = "\n".join(
        linea["texto"]
        for linea in bloque
    ).strip()

    if not texto:
        return None

    return {

        "apartado": apartado,

        "subcategoria": subcategoria,

        "pagina_inicio": bloque[0]["pagina"],

        "pagina_fin": bloque[-1]["pagina"],

        "texto": texto,

        "condicion": condicion

    }


# ==================================================
# DIVIDIR DOCUMENTOS ENUMERADOS
# ==================================================

def dividir_documentos(bloque):

    posiciones = []

    for i, linea in enumerate(bloque):

        if re.match(
            r"^[a-z]\)\s+",
            linea["normal"]
        ):
            posiciones.append(i)

    if not posiciones:
        return []

    documentos = []

    for i, inicio in enumerate(posiciones):

        if i + 1 < len(posiciones):
            fin = posiciones[i + 1]
        else:
            fin = len(bloque)

        documentos.append(
            bloque[inicio:fin]
        )

    return documentos


# ==================================================
# MOTOR PRINCIPAL
# ==================================================

def analizar_requisitos(paginas):

    lineas = construir_lineas(paginas)

    resultados = []
    advertencias = []

    def agregar(
        apartado,
        subcategoria,
        bloque,
        condicion="Según bases"
    ):

        requisito = crear_requisito(
            apartado,
            subcategoria,
            bloque,
            condicion
        )

        if requisito:
            resultados.append(requisito)

    # ==============================================
    # IDENTIFICAR SECCIÓN ESPECÍFICA
    # ==============================================

    especifica = buscar_encabezado(
        lineas,
        r"seccion especifica"
    )

    if especifica is None:

        advertencias.append(
            "No se identificó la Sección Específica."
        )

        return resultados, advertencias

    # ==============================================
    # IDENTIFICAR LÍMITES PRINCIPALES
    # ==============================================

    posiciones = {}

    for clave, patrones in PATRONES_PRINCIPALES.items():

        posiciones[clave] = buscar_encabezado(
            lineas,
            patrones,
            especifica
        )

    admision = posiciones["admision"]
    acreditacion = posiciones["acreditacion"]
    facultativa = posiciones["facultativa"]
    contrato = posiciones["contrato"]
    contrato_fin = posiciones["contrato_fin"]

    # ==============================================
    # APARTADO 1
    # ADMISIÓN DE OFERTAS
    # ==============================================

    if (
        admision is not None
        and acreditacion is not None
        and admision < acreditacion
    ):

        bloque = delimitar(
            lineas,
            admision + 1,
            acreditacion
        )

        documentos = dividir_documentos(bloque)

        for documento in documentos:

            texto = normalizar(
                " ".join(
                    x["texto"]
                    for x in documento
                )
            )

            condicion = "Documento de admisión"

            if any(
                frase in texto
                for frase in [
                    "de ser el caso",
                    "cuando corresponda",
                    "en caso de consorcio"
                ]
            ):
                condicion = "Condicionado"

            agregar(
                0,
                0,
                documento,
                condicion
            )

    else:

        advertencias.append(
            "No se pudo delimitar admisión de ofertas."
        )

    # ==============================================
    # APARTADO 3
    # DOCUMENTACIÓN FACULTATIVA
    # ==============================================

    if (
        facultativa is not None
        and contrato is not None
        and facultativa < contrato
    ):

        bloque = delimitar(
            lineas,
            facultativa + 1,
            contrato
        )

        documentos = dividir_documentos(bloque)

        for documento in documentos:

            texto = normalizar(
                " ".join(
                    x["texto"]
                    for x in documento
                )
            )

            if "bonificacion" in texto:
                subcategoria = 1
            else:
                subcategoria = 0

            agregar(
                2,
                subcategoria,
                documento,
                "Facultativo"
            )

    else:

        advertencias.append(
            "No se pudo delimitar documentación facultativa."
        )

    # ==============================================
    # APARTADO 4
    # PERFECCIONAMIENTO DEL CONTRATO
    # ==============================================

    if (
        contrato is not None
        and contrato_fin is not None
        and contrato < contrato_fin
    ):

        bloque = delimitar(
            lineas,
            contrato + 1,
            contrato_fin
        )

        documentos = dividir_documentos(bloque)

        for documento in documentos:

            agregar(
                3,
                0,
                documento,
                "Posterior a la buena pro"
            )

    else:

        advertencias.append(
            "No se pudo delimitar perfeccionamiento del contrato."
        )

    # ==============================================
    # APARTADO 2
    # REQUISITOS DE CALIFICACIÓN
    # ==============================================

    # Se localiza el último encabezado real
    # de requisitos de calificación antes
    # del capítulo de evaluación.

    candidatos = []

    for i in range(especifica, len(lineas)):

        texto = lineas[i]["normal"]

        if re.fullmatch(
            r"3\.\d+\.?\s*requisitos de calificacion",
            texto
        ):
            candidatos.append(i)

    if not candidatos:

        advertencias.append(
            "No se encontró el capítulo de requisitos de calificación."
        )

        return resultados, advertencias

    calificacion = candidatos[-1]

    capitulo_iv = buscar_encabezado(
        lineas,
        r"capitulo iv",
        calificacion + 1
    )

    if capitulo_iv is None:

        advertencias.append(
            "No se encontró el final del capítulo de calificación."
        )

        return resultados, advertencias

    # ==============================================
    # SUBCATEGORÍAS DE CALIFICACIÓN
    # ==============================================

    PATRONES_CALIFICACION = [

        [
            r"(?:[a-z]\.?\s*)?experiencia del postor en la especialidad"
        ],

        [
            r"(?:c\.1\.?\s*)?experiencia del personal clave"
        ],

        [
            r"(?:c\.2\.?\s*)?calificaciones del personal clave",
            r"(?:c\.2\.?\s*)?capacitacion del personal clave",
            r"(?:c\.2\.?\s*)?formacion academica del personal clave"
        ],

        [
            r"(?:c\.3\.?\s*)?equipamiento estrategico"
        ],

        [
            r"(?:c\.4\.?\s*)?infraestructura estrategica"
        ],

        [
            r"(?:c\.5\.?\s*)?participacion en consorcio"
        ]

    ]

    puntos = []

    for subcategoria, patrones in enumerate(
        PATRONES_CALIFICACION
    ):

        posicion = buscar_encabezado(
            lineas,
            patrones,
            calificacion + 1,
            capitulo_iv
        )

        if posicion is not None:

            puntos.append(
                (posicion, subcategoria)
            )

    puntos.sort()

    # ==============================================
    # LÍMITES INTERNOS DE CALIFICACIÓN
    # ==============================================

    inicio_facultativos = buscar_encabezado(
        lineas,
        [
            r"3\.\d+\.2\.?\s*requisitos de calificacion facultativos",
            r"requisitos de calificacion facultativos"
        ],
        calificacion + 1,
        capitulo_iv
    )

    inicio_obligatorios = buscar_encabezado(
        lineas,
        [
            r"3\.\d+\.1\.?\s*requisitos de calificacion obligatorios",
            r"requisitos de calificacion obligatorios"
        ],
        calificacion + 1,
        capitulo_iv
    )

    # ==============================================
    # EXTRAER SUBCATEGORÍAS
    # ==============================================

    for i, (
        inicio,
        subcategoria
    ) in enumerate(puntos):

        if i + 1 < len(puntos):

            fin = puntos[i + 1][0]

        else:

            fin = capitulo_iv

        # Evitar incorporar encabezados
        # de requisitos obligatorios
        # o facultativos dentro del
        # requisito anterior.

        for limite in [
            inicio_facultativos,
            inicio_obligatorios
        ]:

            if (
                limite is not None
                and inicio < limite < fin
            ):

                fin = limite

        bloque = delimitar(
            lineas,
            inicio,
            fin
        )

        if not bloque:
            continue

        condicion = "Según bases"

        if inicio_facultativos is not None:

            if inicio >= inicio_facultativos:

                condicion = (
                    "Calificación facultativa"
                )

            else:

                condicion = (
                    "Calificación obligatoria"
                )

        agregar(
            1,
            subcategoria,
            bloque,
            condicion
        )

    return resultados, advertencias


# ==================================================
# MOSTRAR LOS CUATRO APARTADOS
# ==================================================

def mostrar_analisis(resultados, advertencias):

    for numero, (
        apartado,
        subcategorias
    ) in enumerate(APARTADOS, start=1):

        st.subheader(
            f"{numero}. {apartado}"
        )

        for indice, subcategoria in enumerate(
            subcategorias
        ):

            if numero == 2 and indice == 1:

                st.markdown(
                    "### Capacidad técnica y profesional"
                )

            if numero == 2 and indice == 3:

                st.markdown(
                    "### Requisitos de calificación adicionales"
                )

            st.markdown(
                f"**{subcategoria}**"
            )

            encontrados = [

                requisito

                for requisito in resultados

                if (
                    requisito["apartado"] == numero - 1
                    and requisito["subcategoria"] == indice
                )

            ]

            if not encontrados:

                st.info(
                    "No identificado con las reglas actuales."
                )

                continue

            for posicion, requisito in enumerate(
                encontrados,
                start=1
            ):

                inicio = requisito["pagina_inicio"]
                fin = requisito["pagina_fin"]

                pagina = (
                    str(inicio)
                    if inicio == fin
                    else f"{inicio} a {fin}"
                )

                with st.expander(
                    f"Requisito {posicion} | Página {pagina}"
                ):

                    st.write(
                        f"**Condición:** {requisito['condicion']}"
                    )

                    st.write(
                        f"**Página del PDF:** {pagina}"
                    )

                    st.text_area(
                        "Texto original de las bases",
                        value=requisito["texto"],
                        height=250,
                        key=f"req_{numero}_{indice}_{posicion}"
                    )

        if numero < 4:
            st.divider()

    for advertencia in advertencias:
        st.warning(advertencia)

    st.info(
        "Resultados preliminares. "
        "Verifique los requisitos y las formas "
        "de acreditación contra las bases originales."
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
        st.success("Idioma español disponible")
    else:
        st.warning("Idioma español no disponible")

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
    # LECTURA DEL PDF
    # ======================================

    st.subheader(
        "Lectura automática del PDF"
    )

    if st.button("Analizar PDF"):

        paginas = []

        digitales = 0
        escaneadas = 0
        sin_texto = 0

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

                    for numero, pagina in enumerate(
                        pdf,
                        start=1
                    ):

                        texto = pagina.get_text(
                            "text"
                        )

                        if texto.strip():

                            digitales += 1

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
                                escaneadas += 1
                            else:
                                sin_texto += 1

                        paginas.append(
                            (numero, texto)
                        )

                        progreso.progress(
                            numero / total_paginas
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
                f"Páginas digitales: {digitales}"
            )

            st.write(
                f"Páginas OCR: {escaneadas}"
            )

            st.write(
                f"Páginas sin texto: {sin_texto}"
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
        # FASE 3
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

                resultados = analizar_requisitos(
                    st.session_state.paginas_extraidas
                )

                st.session_state.requisitos_detectados = (
                    resultados
                )

        if "requisitos_detectados" in st.session_state:

            resultados, advertencias = (
                st.session_state.requisitos_detectados
            )

            mostrar_analisis(
                resultados,
                advertencias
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
