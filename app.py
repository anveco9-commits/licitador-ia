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
# CONFIGURACIÓN DE LICITADOR IA
# ==================================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)


# ==================================================
# FUNCIONES DE NORMALIZACIÓN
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


def limpiar_pagina(texto):

    lineas = []

    for linea in texto.splitlines():

        contenido = normalizar(linea)

        if not contenido:
            continue

        lineas.append(linea.strip())

    return "\n".join(lineas)


def construir_lineas(paginas):

    salida = []

    for numero_pagina, texto in paginas:

        for linea in limpiar_pagina(texto).splitlines():

            salida.append({
                "pagina": numero_pagina,
                "texto": linea,
                "normalizado": normalizar(linea)
            })

    return salida


# ==================================================
# BUSCAR ENCABEZADOS
# ==================================================

def buscar_encabezado(
    lineas,
    patron,
    desde=0,
    hasta=None
):

    if hasta is None:
        hasta = len(lineas)

    expresion = re.compile(patron)

    for indice in range(desde, hasta):

        texto = lineas[indice]["normalizado"]

        if expresion.fullmatch(texto):
            return indice

    return None


def obtener_segmento(lineas, inicio, fin):

    if inicio is None or fin is None:
        return []

    if fin <= inicio:
        return []

    return lineas[inicio:fin]


# ==================================================
# CREAR RESULTADOS
# ==================================================

def crear_resultado(
    apartado,
    subcategoria,
    lineas,
    condicion="Según bases"
):

    if not lineas:
        return None

    texto = "\n".join(
        elemento["texto"]
        for elemento in lineas
    ).strip()

    if not texto:
        return None

    return {
        "apartado": apartado,
        "subcategoria": subcategoria,
        "pagina_inicio": lineas[0]["pagina"],
        "pagina_fin": lineas[-1]["pagina"],
        "texto": texto,
        "condicion": condicion
    }


# ==================================================
# DIVIDIR DOCUMENTOS ENUMERADOS
# ==================================================

def dividir_literales(lineas):

    posiciones = []

    for indice, elemento in enumerate(lineas):

        if re.match(
            r"^[a-z]\)\s+",
            elemento["normalizado"]
        ):

            posiciones.append(indice)

    if not posiciones:
        return [lineas] if lineas else []

    resultados = []

    for indice, inicio in enumerate(posiciones):

        if indice + 1 < len(posiciones):

            fin = posiciones[indice + 1]

        else:

            fin = len(lineas)

        resultados.append(
            lineas[inicio:fin]
        )

    return resultados


# ==================================================
# ESTRUCTURA DEFINITIVA DE LOS CUATRO APARTADOS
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
# MOTOR PRINCIPAL DEL ANALIZADOR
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

        requisito = crear_resultado(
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

    seccion_especifica = buscar_encabezado(
        lineas,
        r"seccion especifica"
    )

    if seccion_especifica is None:

        advertencias.append(
            "No se encontró la Sección Específica. "
            "No se clasificaron requisitos para "
            "evitar mezclar información."
        )

        return resultados, advertencias

    # ==============================================
    # LOCALIZAR LOS APARTADOS PRINCIPALES
    # ==============================================

    admision = buscar_encabezado(
        lineas,
        r"2\.2\.1\.1\.?\s*documentos para la "
        r"admision de (?:la |las )?ofertas?",
        seccion_especifica
    )

    acreditacion = buscar_encabezado(
        lineas,
        r"2\.2\.1\.2\.?\s*documentos para acreditar "
        r"(?:los )?requisitos de calificacion",
        seccion_especifica
    )

    facultativa = buscar_encabezado(
        lineas,
        r"2\.2\.2\.?\s*documentacion de "
        r"presentacion facultativa",
        seccion_especifica
    )

    contrato = buscar_encabezado(
        lineas,
        r"2\.3\.?\s*requisitos para "
        r"(?:el )?perfeccionamiento del contrato",
        seccion_especifica
    )

    contrato_fin = buscar_encabezado(
        lineas,
        r"2\.4\.?\s*perfeccionamiento del contrato",
        seccion_especifica
    )

    # ==============================================
    # APARTADO 1
    # DOCUMENTOS PARA ADMISIÓN DE OFERTAS
    # ==============================================

    if (
        admision is not None
        and acreditacion is not None
        and admision < acreditacion
    ):

        bloque = obtener_segmento(
            lineas,
            admision + 1,
            acreditacion
        )

        primer_literal = None

        for indice, elemento in enumerate(bloque):

            if re.match(
                r"^[a-z]\)\s+",
                elemento["normalizado"]
            ):

                primer_literal = indice
                break

        if primer_literal is not None:

            documentos = dividir_literales(
                bloque[primer_literal:]
            )

            for documento in documentos:

                agregar(
                    0,
                    0,
                    documento,
                    "Documento de admisión"
                )

        else:

            advertencias.append(
                "No se identificaron documentos "
                "enumerados en admisión de ofertas."
            )

    else:

        advertencias.append(
            "No se pudo delimitar correctamente "
            "la sección 2.2.1.1 a 2.2.1.2."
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

        bloque = obtener_segmento(
            lineas,
            facultativa + 1,
            contrato
        )

        for documento in dividir_literales(bloque):

            if not documento:
                continue

            texto = normalizar(
                "\n".join(
                    elemento["texto"]
                    for elemento in documento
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
            "No se pudo delimitar la documentación "
            "facultativa entre 2.2.2 y 2.3."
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

        bloque = obtener_segmento(
            lineas,
            contrato + 1,
            contrato_fin
        )

        primer_literal = None

        for indice, elemento in enumerate(bloque):

            if re.match(
                r"^[a-z]\)\s+",
                elemento["normalizado"]
            ):

                primer_literal = indice
                break

        if primer_literal is not None:

            documentos = dividir_literales(
                bloque[primer_literal:]
            )

            for documento in documentos:

                agregar(
                    3,
                    0,
                    documento,
                    "Posterior a la buena pro"
                )

    else:

        advertencias.append(
            "No se pudo delimitar el perfeccionamiento "
            "del contrato entre 2.3 y 2.4."
        )

    # ==============================================
    # APARTADO 2
    # REQUISITOS DE CALIFICACIÓN
    # ==============================================

    calificacion = buscar_encabezado(
        lineas,
        r"3\.3\.?\s*requisitos de calificacion",
        seccion_especifica
    )

    if calificacion is None:

        advertencias.append(
            "No se encontró el numeral 3.3 "
            "Requisitos de Calificación."
        )

        return resultados, advertencias

    capitulo_iv = buscar_encabezado(
        lineas,
        r"capitulo iv",
        calificacion + 1
    )

    if capitulo_iv is None:

        advertencias.append(
            "No se encontró el Capítulo IV. "
            "No se extrajeron requisitos de calificación "
            "para evitar mezclar capítulos."
        )

        return resultados, advertencias

    # ==============================================
    # IDENTIFICAR SUBCATEGORÍAS
    # ==============================================

    def buscar_subcategoria(patron):

        return buscar_encabezado(
            lineas,
            patron,
            calificacion + 1,
            capitulo_iv
        )

    experiencia_postor = buscar_subcategoria(
        r"(?:b\.?\s*)?experiencia del postor "
        r"en la especialidad"
    )

    experiencia_personal = buscar_subcategoria(
        r"(?:c\.1\.?\s*)?experiencia del personal clave"
    )

    calificaciones_personal = buscar_subcategoria(
        r"(?:c\.2\.?\s*)?"
        r"(?:calificaciones|capacitacion) "
        r"del personal clave"
    )

    equipamiento = buscar_subcategoria(
        r"(?:c\.3\.?\s*)?equipamiento estrategico"
    )

    infraestructura = buscar_subcategoria(
        r"(?:c\.4\.?\s*)?infraestructura estrategica"
    )

    consorcio = buscar_subcategoria(
        r"(?:c\.5\.?\s*)?participacion en consorcio"
    )

    # ==============================================
    # IDENTIFICAR INICIO DE REQUISITOS FACULTATIVOS
    # ==============================================

    inicio_facultativos = buscar_subcategoria(
        r"3\.\d+\.2\.?\s*requisitos de "
        r"calificacion facultativos"
    )

    # ==============================================
    # ORGANIZAR LOS PUNTOS IDENTIFICADOS
    # ==============================================

    puntos = [

        (experiencia_postor, 0),

        (experiencia_personal, 1),

        (calificaciones_personal, 2),

        (equipamiento, 3),

        (infraestructura, 4),

        (consorcio, 5)

    ]

    puntos = [
        punto
        for punto in puntos
        if punto[0] is not None
    ]

    puntos.sort(
        key=lambda elemento: elemento[0]
    )

    # ==============================================
    # EXTRAER CADA SUBCATEGORÍA
    # ==============================================

    for indice, (
        inicio,
        subcategoria
    ) in enumerate(puntos):

        if indice + 1 < len(puntos):

            fin = puntos[indice + 1][0]

        else:

            fin = capitulo_iv

        # Evitar que experiencia del postor
        # incorpore el encabezado facultativo.

        if (
            subcategoria == 0
            and inicio_facultativos is not None
            and inicio < inicio_facultativos < fin
        ):

            fin = inicio_facultativos

        bloque = obtener_segmento(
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
# PRESENTAR LOS CUATRO APARTADOS
# ==================================================

def mostrar_analisis(resultados, advertencias):

    for numero, (
        apartado,
        subcategorias
    ) in enumerate(APARTADOS, start=1):

        st.subheader(
            f"{numero}. {apartado.upper()}"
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
                    "No identificado con las reglas actuales. "
                    "Revisar las bases originales."
                )

                continue

            for posicion, requisito in enumerate(
                encontrados,
                start=1
            ):

                pagina_inicio = requisito[
                    "pagina_inicio"
                ]

                pagina_fin = requisito[
                    "pagina_fin"
                ]

                if pagina_inicio == pagina_fin:

                    pagina = str(pagina_inicio)

                else:

                    pagina = (
                        f"{pagina_inicio} a {pagina_fin}"
                    )

                with st.expander(
                    f"Requisito {posicion} "
                    f"| Página {pagina}"
                ):

                    st.write(
                        f"**Condición:** "
                        f"{requisito['condicion']}"
                    )

                    st.write(
                        f"**Página del PDF:** {pagina}"
                    )

                    st.text_area(
                        "Texto original de las bases",
                        value=requisito["texto"],
                        height=250,
                        key=(
                            f"requisito_{numero}_"
                            f"{indice}_{posicion}"
                        )
                    )

        if numero < 4:
            st.divider()

    # ==============================================
    # ADVERTENCIAS
    # ==============================================

    for advertencia in advertencias:

        st.warning(advertencia)

    st.info(
        "Los resultados son preliminares. "
        "Verifique los requisitos y su forma "
        "de acreditación contra las bases originales. "
        "No identificado no significa no exigido."
    )


# ==================================================
# AUTENTICACIÓN
# ==================================================

def verificar_acceso():

    if st.session_state.get(
        "autenticado",
        False
    ):

        return True

    st.title("🔐 LICITADOR IA")

    st.subheader("Acceso al sistema")

    with st.form("formulario_acceso"):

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


# ==================================================
# CERRAR SESIÓN
# ==================================================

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

    return create_client(
        url,
        clave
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

    # ==============================================
    # IDENTIFICAR CAMBIO DE DOCUMENTO
    # ==============================================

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

    # ==============================================
    # PROCESAMIENTO DEL PDF
    # ==============================================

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

                    for numero, pagina in enumerate(
                        pdf,
                        start=1
                    ):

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
                                numero,
                                texto
                            )
                        )

                        progreso.progress(
                            numero / total_paginas
                        )

            # ======================================
            # CONSTRUIR TEXTO COMPLETO
            # ======================================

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

    # ==============================================
    # RESULTADOS DEL PDF
    # ==============================================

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

        # ==========================================
        # FASE 3: ANALIZADOR DE REQUISITOS
        # ==========================================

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

        # ==========================================
        # GUARDADO EN SUPABASE
        # ==========================================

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
