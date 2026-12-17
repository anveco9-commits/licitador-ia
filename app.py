# ==========================================================
# LICITADOR IA
# APLICACION PRINCIPAL
# MOTOR DOCUMENTAL + GEMINI + OBSERVACIONES + SUPABASE
# ==========================================================

import io
import re
import hmac
import hashlib
import unicodedata

import fitz
import streamlit as st
import pytesseract

from PIL import Image
from supabase import create_client
from rapidfuzz import fuzz

from observaciones import detectar_observaciones

from gemini_ia import (
    analizar_requisitos_ia,
    detectar_observaciones_ia,
    validar_observaciones_ia
)


# ==========================================================
# CONFIGURACION GENERAL
# ==========================================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)


# ==========================================================
# CUATRO APARTADOS
# ==========================================================

SECCIONES = [
    (
        "DOCUMENTOS PARA ADMISIÓN DE OFERTAS",
        ["Documentos y anexos"]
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
        ["Documentos posteriores a la buena pro"]
    )
]


# ==========================================================
# ENCABEZADOS DEL ANALIZADOR ORIGINAL
# ==========================================================

TITULOS = {
    "admision": [
        "documentos para la admision de la oferta",
        "documentos para la admision de ofertas"
    ],
    "acreditacion": [
        "documentos para acreditar los requisitos de calificacion"
    ],
    "facultativa": [
        "documentacion de presentacion facultativa"
    ],
    "contrato": [
        "requisitos para perfeccionar el contrato",
        "requisitos para el perfeccionamiento del contrato"
    ],
    "fin_contrato": [
        "perfeccionamiento del contrato",
        "forma de pago"
    ],
    "calificacion": [
        "requisitos de calificacion"
    ],
    "obligatorios": [
        "requisitos de calificacion obligatorios"
    ],
    "adicionales": [
        "requisitos de calificacion facultativos",
        "requisitos de calificacion adicionales"
    ],
    "postor": [
        "experiencia del postor en la especialidad"
    ],
    "personal": [
        "experiencia del personal clave"
    ],
    "calificaciones": [
        "calificaciones del personal clave",
        "capacitacion del personal clave",
        "formacion academica del personal clave"
    ],
    "equipamiento": [
        "equipamiento estrategico"
    ],
    "infraestructura": [
        "infraestructura estrategica"
    ],
    "consorcio": [
        "participacion en consorcio",
        "condiciones para la participacion en consorcio"
    ]
}


# ==========================================================
# NORMALIZACION
# ==========================================================

def normalizar(texto):

    texto = unicodedata.normalize(
        "NFD",
        str(texto).lower()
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


def lineas_pdf(paginas):

    return [
        {
            "pagina": pagina,
            "texto": linea.strip(),
            "normal": normalizar(linea)
        }
        for pagina, texto in paginas
        for linea in texto.splitlines()
        if linea.strip()
    ]


# ==========================================================
# DETECCION DE ENCABEZADOS
# ==========================================================

def encabezado_candidato(lineas, indice):

    opciones = []

    for longitud in (1, 2, 3):

        if indice + longitud > len(lineas):
            break

        piezas = lineas[indice:indice + longitud]

        if piezas[-1]["pagina"] != piezas[0]["pagina"]:
            break

        bruto = " ".join(
            elemento["normal"]
            for elemento in piezas
        )

        if len(bruto) > 110:
            break

        limpio = re.sub(
            r"^(?:\d+(?:[. ]\d+)*\.?|[a-z][.)]|c[. ]?\d+)\s*",
            "",
            bruto
        ).strip(" .:-")

        for clave, alternativas in TITULOS.items():

            puntuacion = max(
                fuzz.ratio(limpio, alternativa)
                for alternativa in alternativas
            )

            if puntuacion >= 87:

                opciones.append(
                    (puntuacion, clave, longitud)
                )

    return max(
        opciones,
        default=None
    )


def localizar_encabezados(lineas):

    candidatos = []
    indice = 0

    while indice < len(lineas):

        encontrado = encabezado_candidato(
            lineas,
            indice
        )

        if encontrado:

            puntuacion, clave, longitud = encontrado

            candidatos.append({
                "clave": clave,
                "inicio": indice,
                "fin": indice + longitud,
                "pagina": lineas[indice]["pagina"]
            })

            indice += longitud

        else:
            indice += 1

    return candidatos


# ==========================================================
# DIVISION DE DOCUMENTOS
# ==========================================================

def dividir_documentos(bloque):

    posiciones = [
        indice
        for indice, elemento in enumerate(bloque)
        if re.match(
            r"^[a-z]\)\s+",
            elemento["normal"]
        )
    ]

    if not posiciones:
        return [bloque] if bloque else []

    return [
        bloque[
            inicio:(
                posiciones[j + 1]
                if j + 1 < len(posiciones)
                else len(bloque)
            )
        ]
        for j, inicio in enumerate(posiciones)
    ]


# ==========================================================
# ANALIZADOR ORIGINAL DE REQUISITOS
# ==========================================================

def analizar_requisitos(paginas):

    lineas = lineas_pdf(paginas)
    titulos = localizar_encabezados(lineas)

    resultados = []
    avisos = []

    def guardar(apartado, sub, bloque, condicion):

        texto = "\n".join(
            elemento["texto"]
            for elemento in bloque
        ).strip()

        if len(texto) >= 20:

            resultados.append({
                "apartado": apartado,
                "sub": sub,
                "texto": texto,
                "pagina": bloque[0]["pagina"],
                "fin": bloque[-1]["pagina"],
                "condicion": condicion
            })

    def buscar(clave, despues=0, antes=None):

        limite = (
            len(lineas)
            if antes is None
            else antes
        )

        for evento in titulos:

            if (
                evento["clave"] == clave
                and despues <= evento["inicio"] < limite
            ):
                return evento

        return None

    adm = buscar("admision")

    acr = buscar(
        "acreditacion",
        adm["fin"] if adm else 0
    )

    fac = buscar(
        "facultativa",
        acr["fin"] if acr else 0
    )

    contrato = buscar(
        "contrato",
        fac["fin"] if fac else 0
    )

    fin_contrato = buscar(
        "fin_contrato",
        contrato["fin"] if contrato else 0
    )

    # ADMISION

    if adm and acr and adm["fin"] < acr["inicio"]:

        bloque = lineas[
            adm["fin"]:acr["inicio"]
        ]

        for documento in dividir_documentos(bloque):

            texto = normalizar(
                " ".join(
                    elemento["texto"]
                    for elemento in documento
                )
            )

            condiciones = (
                "de ser el caso",
                "cuando corresponda",
                "en caso de consorcio"
            )

            estado = (
                "Condicionado"
                if any(
                    condicion in texto
                    for condicion in condiciones
                )
                else "Admisión"
            )

            guardar(
                0, 0, documento, estado
            )

    else:

        avisos.append(
            "No se delimitó la sección de admisión."
        )

    # DOCUMENTACION FACULTATIVA

    if fac and contrato and fac["fin"] < contrato["inicio"]:

        bloque = lineas[
            fac["fin"]:contrato["inicio"]
        ]

        for documento in dividir_documentos(bloque):

            inicio = normalizar(
                " ".join(
                    elemento["texto"]
                    for elemento in documento[:2]
                )
            )

            sub = (
                1 if "bonificacion" in inicio
                else 0
            )

            guardar(
                2, sub, documento, "Facultativo"
            )

    else:

        avisos.append(
            "No se delimitó la documentación facultativa."
        )

    # PERFECCIONAMIENTO

    if (
        contrato
        and fin_contrato
        and contrato["fin"] < fin_contrato["inicio"]
    ):

        bloque = lineas[
            contrato["fin"]:fin_contrato["inicio"]
        ]

        for documento in dividir_documentos(bloque):

            guardar(
                3,
                0,
                documento,
                "Posterior a la buena pro"
            )

    else:

        avisos.append(
            "No se delimitó el perfeccionamiento del contrato."
        )

    # CALIFICACION

    candidatos = [
        evento
        for evento in titulos
        if evento["clave"] == "calificacion"
    ]

    for cal in candidatos:

        oblig = buscar(
            "obligatorios",
            cal["fin"]
        )

        adicional = buscar(
            "adicionales",
            oblig["fin"] if oblig else cal["fin"]
        )

        if (
            not oblig
            or not adicional
            or oblig["inicio"] >= adicional["inicio"]
        ):
            continue

        fin_cal = next(
            (
                indice
                for indice in range(
                    adicional["fin"],
                    len(lineas)
                )
                if re.fullmatch(
                    r"capitulo\s+iv",
                    lineas[indice]["normal"]
                )
            ),
            None
        )

        if fin_cal is None:
            continue

        mapa = {
            "postor": 0,
            "personal": 1,
            "calificaciones": 2,
            "equipamiento": 3,
            "infraestructura": 4,
            "consorcio": 5
        }

        grupos = [
            (
                oblig["fin"],
                adicional["inicio"],
                "Calificación obligatoria"
            ),
            (
                adicional["fin"],
                fin_cal,
                "Calificación facultativa/adicional"
            )
        ]

        for desde, hasta, condicion in grupos:

            internos = [
                evento
                for evento in titulos
                if (
                    desde <= evento["inicio"] < hasta
                    and evento["clave"] in mapa
                )
            ]

            for indice, evento in enumerate(internos):

                fin = (
                    internos[indice + 1]["inicio"]
                    if indice + 1 < len(internos)
                    else hasta
                )

                guardar(
                    1,
                    mapa[evento["clave"]],
                    lineas[evento["inicio"]:fin],
                    condicion
                )

        break

    if not any(
        resultado["apartado"] == 1
        for resultado in resultados
    ):

        avisos.append(
            "No se delimitaron requisitos de calificación."
        )

    return resultados, avisos


# ==========================================================
# MOSTRAR REQUISITOS
# ==========================================================

def mostrar_resultados(resultados, avisos):

    for numero, (apartado, subcategorias) in enumerate(
        SECCIONES
    ):

        st.subheader(
            f"{numero + 1}. {apartado}"
        )

        for indice, subcategoria in enumerate(
            subcategorias
        ):

            if numero == 1 and indice == 1:

                st.markdown(
                    "**Capacidad técnica y profesional**"
                )

            if numero == 1 and indice == 3:

                st.markdown(
                    "**Requisitos de calificación adicionales**"
                )

            st.markdown(
                f"**{subcategoria}**"
            )

            elementos = [
                resultado
                for resultado in resultados
                if (
                    resultado["apartado"] == numero
                    and resultado["sub"] == indice
                )
            ]

            if not elementos:

                st.info(
                    "No identificado con evidencia suficiente."
                )

            for j, resultado in enumerate(elementos):

                paginas = (
                    str(resultado["pagina"])
                    if resultado["pagina"] == resultado["fin"]
                    else (
                        f"{resultado['pagina']} "
                        f"a {resultado['fin']}"
                    )
                )

                with st.expander(
                    f"Requisito {j + 1} | Página {paginas}"
                ):

                    st.write(
                        f"**Condición:** {resultado['condicion']}"
                    )

                    st.text_area(
                        "Evidencia original",
                        value=resultado["texto"],
                        height=220,
                        key=f"evidencia_{numero}_{indice}_{j}"
                    )

        if numero < 3:
            st.divider()

    for aviso in avisos:
        st.warning(aviso)


# ==========================================================
# PREPARAR REQUISITOS PREVIOS PARA GEMINI
# ==========================================================

def preparar_requisitos_previos(resultados):

    previos = []

    for resultado in resultados:

        previos.append({
            "apartado": resultado["apartado"] + 1,
            "pagina": resultado["pagina"],
            "requisito": resultado["texto"],
            "condicion": resultado["condicion"]
        })

    return previos


# ==========================================================
# VALIDAR REQUISITOS DE GEMINI
# ==========================================================

def validar_requisitos_gemini(resultado, paginas):

    if not isinstance(resultado, dict):
        return []

    elementos = resultado.get(
        "requisitos",
        []
    )

    if not isinstance(elementos, list):
        return []

    paginas_validas = {
        numero
        for numero, _ in paginas
    }

    validos = []
    vistos = set()

    for elemento in elementos:

        if not isinstance(elemento, dict):
            continue

        apartado = elemento.get("apartado")
        pagina = elemento.get("pagina")
        requisito = elemento.get("requisito")
        evidencia = elemento.get("evidencia")

        if type(apartado) is not int:
            continue

        if apartado not in (1, 2, 3, 4):
            continue

        if type(pagina) is not int:
            continue

        if pagina not in paginas_validas:
            continue

        if not isinstance(requisito, str):
            continue

        if not isinstance(evidencia, str):
            continue

        if len(evidencia.strip()) < 15:
            continue

        clave = (
            apartado,
            pagina,
            normalizar(evidencia)
        )

        if clave in vistos:
            continue

        vistos.add(clave)

        validos.append({
            "apartado": apartado,
            "pagina": pagina,
            "requisito": requisito.strip(),
            "evidencia": evidencia.strip()
        })

    return validos


# ==========================================================
# MOSTRAR REQUISITOS CON IA
# ==========================================================

def mostrar_requisitos_ia(requisitos):

    for numero, (apartado, subcategorias) in enumerate(
        SECCIONES,
        start=1
    ):

        st.subheader(
            f"{numero}. {apartado}"
        )

        elementos = [
            requisito
            for requisito in requisitos
            if requisito["apartado"] == numero
        ]

        if not elementos:

            st.info(
                "No identificado con evidencia suficiente."
            )

        for indice, requisito in enumerate(
            elementos,
            start=1
        ):

            with st.expander(
                f"Requisito {indice} "
                f"| Página {requisito['pagina']}"
            ):

                st.write(
                    requisito["requisito"]
                )

                st.caption(
                    "Evidencia del documento:"
                )

                st.write(
                    requisito["evidencia"]
                )


# ==========================================================
# MOSTRAR OBSERVACIONES
# ==========================================================

def mostrar_observaciones(
    observaciones,
    prefijo
):

    if not observaciones:

        st.info(
            "No se identificaron posibles observaciones "
            "con las reglas actuales."
        )

        return

    for numero, observacion in enumerate(
        observaciones,
        start=1
    ):

        if not isinstance(observacion, dict):
            continue

        pagina = observacion.get(
            "pagina",
            "No identificada"
        )

        texto = observacion.get(
            "observacion"
        )

        if not texto:

            requisito = observacion.get(
                "requisito",
                ""
            )

            problema = observacion.get(
                "posible_problema",
                ""
            )

            fundamento = observacion.get(
                "fundamento",
                ""
            )

            solicitud = observacion.get(
                "solicitud",
                ""
            )

            texto = (
                "Se formula observación respecto "
                "del siguiente requisito:\n\n"
                f"{requisito}\n\n"
                f"{problema}\n\n"
                f"{fundamento}\n\n"
                f"{solicitud}"
            )

        with st.expander(
            f"Observación {numero}"
        ):

            st.write(
                f"**Página:** {pagina}"
            )

            st.write(
                "**Observación:**"
            )

            st.write(texto)

            descarga = (
                f"PÁGINA: {pagina}\n\n"
                f"OBSERVACIÓN:\n{texto}"
            )

            st.download_button(
                "Descargar observación",
                data=descarga.encode("utf-8"),
                file_name=(
                    f"{prefijo}_observacion_{numero}.txt"
                ),
                mime="text/plain",
                key=f"{prefijo}_descarga_{numero}"
            )


# ==========================================================
# AUTENTICACION
# ==========================================================

def verificar_acceso():

    if st.session_state.get(
        "autenticado",
        False
    ):

        return True

    st.title("🔐 LICITADOR IA")

    with st.form(
        "formulario_acceso"
    ):

        password = st.text_input(
            "Contraseña",
            type="password"
        )

        ingresar = st.form_submit_button(
            "Ingresar"
        )

    if ingresar:

        correcta = st.secrets.get(
            "APP_PASSWORD",
            ""
        )

        if correcta and hmac.compare_digest(
            password,
            correcta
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


# ==========================================================
# BARRA LATERAL
# ==========================================================

with st.sidebar:

    st.success(
        "Sesión iniciada"
    )

    if st.button(
        "Cerrar sesión"
    ):

        st.session_state.clear()

        st.rerun()

    st.divider()

    st.subheader(
        "Inteligencia artificial"
    )

    if st.secrets.get(
        "GEMINI_API_KEY",
        ""
    ):

        st.success(
            "Clave Gemini configurada"
        )

    else:

        st.warning(
            "Clave Gemini no configurada"
        )


# ==========================================================
# SUPABASE
# ==========================================================

@st.cache_resource
def conectar_supabase():

    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_SECRET_KEY"]
    )


# ==========================================================
# PANTALLA PRINCIPAL
# ==========================================================

st.title(
    "📄 LICITADOR IA"
)

st.write(
    "Sistema de análisis de bases "
    "de licitaciones públicas"
)


# ==========================================================
# ESTADO OCR
# ==========================================================

st.subheader(
    "Estado del motor OCR"
)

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

except Exception as error:

    st.error(
        f"Error al verificar OCR: {error}"
    )


# ==========================================================
# CARGA DEL PDF
# ==========================================================

st.subheader(
    "Cargar bases de licitación"
)

archivo_pdf = st.file_uploader(
    "Seleccione las Bases Integradas en PDF",
    type=["pdf"]
)


if archivo_pdf is not None:

    pdf_bytes = archivo_pdf.getvalue()

    identificador = hashlib.sha256(
        pdf_bytes
    ).hexdigest()

    claves_resultados = (
        "texto_extraido",
        "paginas_extraidas",
        "requisitos_detectados",
        "observaciones_detectadas",
        "requisitos_gemini",
        "observaciones_gemini"
    )

    if (
        st.session_state.get(
            "archivo_procesado"
        ) != identificador
    ):

        for clave in claves_resultados:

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

    # ======================================================
    # LECTURA PDF Y OCR
    # ======================================================

    st.subheader(
        "Lectura automática del PDF"
    )

    if st.button(
        "Analizar PDF"
    ):

        for clave in claves_resultados:

            st.session_state.pop(
                clave,
                None
            )

        paginas = []

        digitales = 0
        escaneadas = 0
        sin_texto = 0

        try:

            with st.spinner(
                "Procesando documento..."
            ):

                with fitz.open(
                    stream=pdf_bytes,
                    filetype="pdf"
                ) as pdf:

                    if len(pdf) == 0:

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
                            numero / len(pdf)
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
                f"Páginas digitales: {digitales} "
                f"| OCR: {escaneadas} "
                f"| Sin texto: {sin_texto}"
            )

        except Exception as error:

            st.error(
                f"Error al procesar PDF: {error}"
            )

    # ======================================================
    # RESULTADOS DEL DOCUMENTO
    # ======================================================

    if st.session_state.get(
        "texto_extraido"
    ):

        texto = st.session_state.texto_extraido

        paginas = (
            st.session_state.paginas_extraidas
        )

        st.subheader(
            "Texto extraído"
        )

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

        # ==================================================
        # ANALIZADOR DE REQUISITOS CON GEMINI
        # ==================================================

        st.divider()

        st.header(
            "ANALIZADOR DE REQUISITOS"
        )

        if st.button(
            "Identificar requisitos"
        ):

            with st.spinner(
                "Analizando requisitos..."
            ):

                resultados, avisos = (
                    analizar_requisitos(paginas)
                )

                st.session_state.requisitos_detectados = (
                    resultados,
                    avisos
                )

                clave_gemini = st.secrets.get(
                    "GEMINI_API_KEY",
                    ""
                )

                if clave_gemini:

                    try:

                        previos = preparar_requisitos_previos(
                            resultados
                        )

                        resultado_ia = analizar_requisitos_ia(
                            api_key=clave_gemini,
                            paginas=paginas,
                            requisitos_previos=previos
                        )

                        requisitos_ia = (
                            validar_requisitos_gemini(
                                resultado_ia,
                                paginas
                            )
                        )

                        st.session_state.requisitos_gemini = (
                            requisitos_ia
                        )

                    except Exception:

                        st.session_state.pop(
                            "requisitos_gemini",
                            None
                        )

                        st.warning(
                            "Gemini no pudo completar la revisión. "
                            "Se conservan los resultados "
                            "del analizador original."
                        )

                else:

                    st.warning(
                        "Gemini no está configurado. "
                        "Se utilizó el analizador original."
                    )

        if "requisitos_detectados" in st.session_state:

            resultados, avisos = (
                st.session_state.requisitos_detectados
            )

            mostrar_resultados(
                resultados,
                avisos
            )

        if "requisitos_gemini" in st.session_state:

            st.subheader(
                "Revisión y requisitos adicionales identificados por IA"
            )

            mostrar_requisitos_ia(
                st.session_state.requisitos_gemini
            )

        # ==================================================
        # DETECTOR Y GENERADOR DE OBSERVACIONES
        # ==================================================

        st.divider()

        st.header(
            "DETECTOR Y GENERADOR DE OBSERVACIONES"
        )

        if st.button(
            "Detectar y generar observaciones"
        ):

            with st.spinner(
                "Analizando posibles observaciones..."
            ):

                observaciones_base = (
                    detectar_observaciones(paginas)
                )

                st.session_state.observaciones_detectadas = (
                    observaciones_base
                )

                clave_gemini = st.secrets.get(
                    "GEMINI_API_KEY",
                    ""
                )

                if clave_gemini:

                    try:

                        resultado_ia = detectar_observaciones_ia(
                            api_key=clave_gemini,
                            paginas=paginas,
                            referencias_juridicas=(
                                "No se han incorporado "
                                "referencias jurídicas "
                                "individualmente verificadas. "
                                "No citar artículos ni "
                                "resoluciones específicas."
                            )
                        )

                        observaciones_ia = (
                            validar_observaciones_ia(
                                resultado_ia,
                                paginas
                            )
                        )

                        st.session_state.observaciones_gemini = (
                            observaciones_ia
                        )

                    except Exception:

                        st.session_state.pop(
                            "observaciones_gemini",
                            None
                        )

                        st.warning(
                            "Gemini no pudo completar "
                            "el análisis. Se conservan "
                            "las observaciones del "
                            "detector tradicional."
                        )

                else:

                    st.warning(
                        "Gemini no está configurado. "
                        "Se utilizó el detector tradicional."
                    )

        if "observaciones_detectadas" in st.session_state:

            st.subheader(
                "Observaciones del detector documental"
            )

            mostrar_observaciones(
                st.session_state.observaciones_detectadas,
                "detector"
            )

        if "observaciones_gemini" in st.session_state:

            st.subheader(
                "Observaciones generadas con inteligencia artificial"
            )

            mostrar_observaciones(
                st.session_state.observaciones_gemini,
                "gemini"
            )

        st.caption(
            "Las observaciones son preliminares. "
            "Antes de presentarlas en SEACE 3.0 "
            "deben verificarse la Ley N.º 32069, "
            "su Reglamento, las bases estándar, "
            "los criterios jurídicos aplicables "
            "y el cronograma del procedimiento."
        )

        # ==================================================
        # GUARDADO EN SUPABASE
        # ==================================================

        st.divider()

        st.subheader(
            "Guardar licitación en Supabase"
        )

        with st.form(
            "formulario_licitacion"
        ):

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
