import streamlit as st
import fitz
import pytesseract
from PIL import Image
import io
import hmac
import hashlib
import re
import unicodedata
import bisect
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

        ingresar = st.form_submit_button(
            "Ingresar"
        )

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

            st.error(
                "Contraseña incorrecta."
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

        st.session_state.clear()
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
# FASE 3
# ANALIZADOR DE REQUISITOS
# ==========================================

def normalizar_texto(texto):

    texto = unicodedata.normalize(
        "NFD",
        texto.lower()
    )

    texto = "".join(
        caracter
        for caracter in texto
        if unicodedata.category(caracter) != "Mn"
    )

    return texto


# ==========================================
# ORGANIZACIÓN DE CATEGORÍAS
# ==========================================

CATEGORIAS = [

    "Documentos para la admisión de ofertas",

    "Experiencia del postor en la especialidad",

    "Experiencia del personal clave",

    "Calificación y capacitación del personal clave",

    "Equipamiento estratégico",

    "Participación en consorcio",

    "Documentación de presentación facultativa",

    "Requisitos para el perfeccionamiento del contrato"

]


# ==========================================
# PATRONES DE SECCIONES
# ==========================================

# Los patrones identifican encabezados, no
# simples menciones dentro de párrafos.

PATRONES = {

    "contenido": (
        r"(?im)^\s*2\.2\.?\s+"
        r"CONTENIDO\s+DE\s+LAS\s+OFERTAS\b"
    ),

    "admision": (
        r"(?im)^\s*2\.2\.1\.1\.?\s+"
        r"DOCUMENTOS\s+PARA\s+LA\s+"
        r"ADMISI[ÓO]N\s+DE\s+LA\s+OFERTA\b"
    ),

    "acreditacion": (
        r"(?im)^\s*2\.2\.1\.2\.?\s+"
        r"DOCUMENTOS\s+PARA\s+ACREDITAR\s+"
        r"LOS\s+REQUISITOS\s+DE\s+"
        r"CALIFICACI[ÓO]N\b"
    ),

    "facultativa": (
        r"(?im)^\s*2\.2\.2\.?\s+"
        r"DOCUMENTACI[ÓO]N\s+DE\s+"
        r"PRESENTACI[ÓO]N\s+FACULTATIVA\b"
    ),

    "contrato": (
        r"(?im)^\s*2\.3\.?\s+"
        r"REQUISITOS\s+PARA\s+"
        r"PERFECCIONAR\s+EL\s+CONTRATO\b"
    ),

    "contrato_fin": (
        r"(?im)^\s*2\.4\.?\s+"
        r"PERFECCIONAMIENTO\s+DEL\s+CONTRATO\b"
    ),

    "calificacion": (
        r"(?im)^\s*3\.3\.?\s+"
        r"REQUISITOS\s+DE\s+CALIFICACI[ÓO]N\b"
    ),

    "calificacion_fin": (
        r"(?im)^\s*CAP[ÍI]TULO\s+IV\s*$"
    ),

    "obligatorios": (
        r"(?im)^\s*3\.\d+\.1\.?\s+"
        r"REQUISITOS\s+DE\s+CALIFICACI[ÓO]N\s+"
        r"OBLIGATORIOS?\b"
    ),

    "facultativos": (
        r"(?im)^\s*3\.\d+\.2\.?\s+"
        r"REQUISITOS\s+DE\s+CALIFICACI[ÓO]N\s+"
        r"FACULTATIVOS?\b"
    ),

    "experiencia_postor": (
        r"(?im)^\s*(?:[A-Z]\.\s*)?"
        r"EXPERIENCIA\s+DEL\s+POSTOR\s+"
        r"EN\s+LA\s+ESPECIALIDAD\b"
    ),

    "experiencia_personal": (
        r"(?im)^\s*(?:C\.1\.?\s*)?"
        r"EXPERIENCIA\s+DEL\s+PERSONAL\s+CLAVE\b"
    ),

    "capacitacion": (
        r"(?im)^\s*(?:C\.2(?:\.1)?\.?\s*)?"
        r"(?:CAPACITACI[ÓO]N\s+DEL\s+PERSONAL\s+CLAVE"
        r"|CALIFICACIONES\s+DEL\s+PERSONAL\s+CLAVE)\b"
    ),

    "equipamiento": (
        r"(?im)^\s*(?:C\.3\.?\s*)?"
        r"EQUIPAMIENTO\s+ESTRAT[ÉE]GICO\b"
    )

}


# ==========================================
# LOCALIZAR ENCABEZADOS
# ==========================================

def buscar_encabezado(texto, nombre, inicio=0, fin=None):

    patron = PATRONES[nombre]

    if fin is None:
        fin = len(texto)

    return re.search(
        patron,
        texto[inicio:fin]
    )


def localizar_seccion(
    texto,
    inicio_patron,
    fin_patrones,
    inicio_busqueda=0,
    limite=None
):

    if limite is None:
        limite = len(texto)

    coincidencia = buscar_encabezado(
        texto,
        inicio_patron,
        inicio_busqueda,
        limite
    )

    if not coincidencia:
        return None

    inicio = (
        inicio_busqueda
        + coincidencia.start()
    )

    fin = limite

    for nombre in fin_patrones:

        siguiente = buscar_encabezado(
            texto,
            nombre,
            inicio + 1,
            limite
        )

        if siguiente:

            posicion = (
                inicio + 1
                + siguiente.start()
            )

            fin = min(fin, posicion)

    return {
        "inicio": inicio,
        "fin": fin,
        "texto": texto[inicio:fin].strip()
    }


# ==========================================
# IDENTIFICAR PÁGINAS
# ==========================================

def crear_indice_paginas(texto):

    patron = re.compile(
        r"--- PÁGINA (\d+)(?: \(OCR\))? ---"
    )

    posiciones = []
    paginas = []

    for coincidencia in patron.finditer(texto):

        posiciones.append(
            coincidencia.start()
        )

        paginas.append(
            int(coincidencia.group(1))
        )

    return posiciones, paginas


def obtener_pagina(indice_paginas, posicion):

    posiciones, paginas = indice_paginas

    if not posiciones:
        return None

    indice = bisect.bisect_right(
        posiciones,
        posicion
    ) - 1

    if indice < 0:
        return None

    return paginas[indice]


# ==========================================
# LIMPIAR FRAGMENTOS
# ==========================================

def limpiar_fragmento(texto):

    texto = re.sub(
        r"--- PÁGINA \d+(?: \(OCR\))? ---",
        " ",
        texto
    )

    texto = re.sub(
        r"[ \t]+",
        " ",
        texto
    )

    texto = re.sub(
        r"\n{3,}",
        "\n\n",
        texto
    )

    return texto.strip()


# ==========================================
# EXTRAER DOCUMENTOS ENUMERADOS
# ==========================================

def extraer_documentos(
    texto_completo,
    seccion,
    categoria,
    condicion_base,
    indice_paginas
):

    resultados = []

    if seccion is None:
        return resultados

    contenido = seccion["texto"]

    # Detecta literales a), b), c), etc.
    patron = re.compile(
        r"(?m)^\s*([a-z])\)\s+"
    )

    coincidencias = list(
        patron.finditer(contenido)
    )

    for indice, coincidencia in enumerate(
        coincidencias
    ):

        inicio = coincidencia.start()

        if indice + 1 < len(coincidencias):

            fin = coincidencias[
                indice + 1
            ].start()

        else:

            fin = len(contenido)

        fragmento = limpiar_fragmento(
            contenido[inicio:fin]
        )

        if not fragmento:
            continue

        # Evitar incluir advertencias extensas
        # dentro de un requisito.
        fragmento = re.split(
            r"(?im)^\s*(?:Advertencia|Importante)\s*$",
            fragmento
        )[0].strip()

        if not fragmento:
            continue

        condicion = condicion_base

        texto_normalizado = normalizar_texto(
            fragmento
        )

        if (
            "de ser el caso" in texto_normalizado
            or "cuando corresponda" in texto_normalizado
            or "en caso de" in texto_normalizado
        ):

            condicion = "Condicionado"

        posicion_absoluta = (
            seccion["inicio"]
            + inicio
        )

        pagina = obtener_pagina(
            indice_paginas,
            posicion_absoluta
        )

        resultados.append({

            "categoria": categoria,

            "nombre": (
                f"Documento "
                f"{coincidencia.group(1)})"
            ),

            "condicion": condicion,

            "pagina": pagina,

            "descripcion": fragmento,

            "acreditacion": "",

            "origen": "Sección específica"

        })

    return resultados


# ==========================================
# EXTRAER BLOQUES DE CALIFICACIÓN
# ==========================================

def extraer_bloque_calificacion(
    seccion,
    categoria,
    condicion,
    indice_paginas
):

    if seccion is None:
        return None

    contenido = limpiar_fragmento(
        seccion["texto"]
    )

    if not contenido:
        return None

    # Separar requisitos y acreditación.
    coincidencia = re.search(
        r"(?im)^\s*Acreditaci[óo]n\s*:?\s*$",
        contenido
    )

    if coincidencia:

        requisitos = contenido[
            :coincidencia.start()
        ].strip()

        acreditacion = contenido[
            coincidencia.end():
        ].strip()

    else:

        requisitos = contenido
        acreditacion = ""

    pagina = obtener_pagina(
        indice_paginas,
        seccion["inicio"]
    )

    return {

        "categoria": categoria,

        "nombre": categoria,

        "condicion": condicion,

        "pagina": pagina,

        "descripcion": requisitos,

        "acreditacion": acreditacion,

        "origen": "Requisitos de calificación"

    }


# ==========================================
# DETECTAR MONTOS Y PLAZOS
# ==========================================

def extraer_datos_relevantes(texto):

    datos = []

    montos = re.findall(
        r"S/\s*[\d,.]+",
        texto,
        flags=re.IGNORECASE
    )

    for monto in dict.fromkeys(montos):
        datos.append(
            f"Monto mencionado: {monto}"
        )

    plazos = re.findall(
        r"\b\d+\s*\(\d+\)\s*"
        r"(?:años|meses|días|horas)\b",
        texto,
        flags=re.IGNORECASE
    )

    for plazo in dict.fromkeys(plazos):
        datos.append(
            f"Plazo mencionado: {plazo}"
        )

    return datos


# ==========================================
# ANALIZADOR PRINCIPAL
# ==========================================

def identificar_requisitos(texto):

    resultados = []

    indice_paginas = crear_indice_paginas(
        texto
    )

    # --------------------------------------
    # 1. CONTENIDO DE LAS OFERTAS
    # --------------------------------------

    contenido_ofertas = localizar_seccion(
        texto,
        "contenido",
        ["contrato_fin"]
    )

    if contenido_ofertas:

        inicio = contenido_ofertas["inicio"]
        limite = contenido_ofertas["fin"]

        admision = localizar_seccion(
            texto,
            "admision",
            ["acreditacion"],
            inicio,
            limite
        )

        resultados.extend(
            extraer_documentos(
                texto,
                admision,
                "Documentos para la admisión de ofertas",
                "Obligatorio",
                indice_paginas
            )
        )

        facultativa = localizar_seccion(
            texto,
            "facultativa",
            ["contrato"],
            inicio,
            limite
        )

        if facultativa:

            fragmento = limpiar_fragmento(
                facultativa["texto"]
            )

            resultados.append({

                "categoria": (
                    "Documentación de presentación facultativa"
                ),

                "nombre": (
                    "Documentación facultativa"
                ),

                "condicion": "Facultativo",

                "pagina": obtener_pagina(
                    indice_paginas,
                    facultativa["inicio"]
                ),

                "descripcion": fragmento,

                "acreditacion": "",

                "origen": "Contenido de las ofertas"

            })

        contrato = localizar_seccion(
            texto,
            "contrato",
            ["contrato_fin"],
            inicio,
            limite
        )

        resultados.extend(
            extraer_documentos(
                texto,
                contrato,
                "Requisitos para el perfeccionamiento del contrato",
                "Posterior a la buena pro",
                indice_paginas
            )
        )

    # --------------------------------------
    # 2. REQUISITOS DE CALIFICACIÓN
    # --------------------------------------

    calificacion = localizar_seccion(
        texto,
        "calificacion",
        ["calificacion_fin"]
    )

    if calificacion:

        inicio = calificacion["inicio"]
        limite = calificacion["fin"]

        obligatorios = localizar_seccion(
            texto,
            "obligatorios",
            ["facultativos"],
            inicio,
            limite
        )

        facultativos = localizar_seccion(
            texto,
            "facultativos",
            ["calificacion_fin"],
            inicio,
            limite
        )

        # ----------------------------------
        # EXPERIENCIA DEL POSTOR
        # ----------------------------------

        if obligatorios:

            experiencia = localizar_seccion(
                texto,
                "experiencia_postor",
                ["facultativos"],
                obligatorios["inicio"],
                obligatorios["fin"]
            )

            resultado = extraer_bloque_calificacion(
                experiencia,
                "Experiencia del postor en la especialidad",
                "Obligatorio",
                indice_paginas
            )

            if resultado:
                resultados.append(resultado)

        # ----------------------------------
        # PERSONAL Y EQUIPAMIENTO
        # ----------------------------------

        if facultativos:

            inicio_f = facultativos["inicio"]
            fin_f = facultativos["fin"]

            experiencia_personal = localizar_seccion(
                texto,
                "experiencia_personal",
                ["capacitacion"],
                inicio_f,
                fin_f
            )

            capacitacion = localizar_seccion(
                texto,
                "capacitacion",
                ["equipamiento"],
                inicio_f,
                fin_f
            )

            equipamiento = localizar_seccion(
                texto,
                "equipamiento",
                ["calificacion_fin"],
                inicio_f,
                fin_f
            )

            bloques = [

                (
                    experiencia_personal,
                    "Experiencia del personal clave"
                ),

                (
                    capacitacion,
                    "Calificación y capacitación del personal clave"
                ),

                (
                    equipamiento,
                    "Equipamiento estratégico"
                )

            ]

            for seccion, categoria in bloques:

                resultado = extraer_bloque_calificacion(
                    seccion,
                    categoria,
                    "Calificación facultativa",
                    indice_paginas
                )

                if resultado:
                    resultados.append(resultado)

    # --------------------------------------
    # 3. PARTICIPACIÓN EN CONSORCIO
    # --------------------------------------

    # Se extrae la promesa de consorcio
    # desde admisión, sin crear una
    # exigencia adicional inexistente.

    for resultado in list(resultados):

        if resultado["categoria"] != (
            "Documentos para la admisión de ofertas"
        ):
            continue

        descripcion = normalizar_texto(
            resultado["descripcion"]
        )

        if "promesa de consorcio" in descripcion:

            resultados.append({

                "categoria": "Participación en consorcio",

                "nombre": "Promesa de consorcio",

                "condicion": "Condicionado",

                "pagina": resultado["pagina"],

                "descripcion": resultado["descripcion"],

                "acreditacion": "",

                "origen": "Admisión de ofertas"

            })

    return resultados


# ==========================================
# PANTALLA PRINCIPAL
# ==========================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y análisis de "
    "bases de licitaciones públicas"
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
        # FASE 3: ANALIZADOR DE REQUISITOS
        # ==================================

        st.divider()

        st.header(
            "🔎 ANALIZADOR DE REQUISITOS"
        )

        st.write(
            "Análisis estructurado del contenido "
            "de las ofertas y los requisitos de "
            "calificación."
        )

        if st.button(
            "Identificar requisitos"
        ):

            with st.spinner(
                "Identificando secciones y requisitos..."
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

            st.success(
                f"Se identificaron {len(requisitos)} "
                "apartados o documentos para revisión."
            )

            st.info(
                "El análisis se basa en encabezados "
                "y reglas de extracción. "
                "Los resultados deben verificarse "
                "contra las bases originales."
            )

            categoria_elegida = st.selectbox(
                "Seleccionar categoría",
                ["Todas"] + CATEGORIAS
            )

            filtrados = []

            for requisito in requisitos:

                if (
                    categoria_elegida == "Todas"
                    or requisito["categoria"]
                    == categoria_elegida
                ):

                    filtrados.append(requisito)

            st.write(
                f"Resultados mostrados: {len(filtrados)}"
            )

            for numero, requisito in enumerate(
                filtrados,
                start=1
            ):

                pagina = requisito["pagina"]

                if pagina is None:
                    pagina_texto = "No identificada"
                else:
                    pagina_texto = str(pagina)

                with st.expander(
                    f"{numero}. {requisito['categoria']} "
                    f"| Página {pagina_texto}"
                ):

                    st.write(
                        f"**Documento o requisito:** "
                        f"{requisito['nombre']}"
                    )

                    st.write(
                        f"**Clasificación:** "
                        f"{requisito['condicion']}"
                    )

                    st.write(
                        f"**Página del PDF:** "
                        f"{pagina_texto}"
                    )

                    st.write(
                        f"**Origen:** "
                        f"{requisito['origen']}"
                    )

                    st.markdown(
                        "**Requisito identificado:**"
                    )

                    st.text(
                        requisito["descripcion"]
                    )

                    if requisito["acreditacion"]:

                        st.markdown(
                            "**Forma de acreditación:**"
                        )

                        st.text(
                            requisito["acreditacion"]
                        )

                    datos = extraer_datos_relevantes(
                        requisito["descripcion"]
                    )

                    if datos:

                        st.markdown(
                            "**Datos relevantes detectados:**"
                        )

                        for dato in datos:
                            st.write(f"- {dato}")

            if not filtrados:

                st.warning(
                    "No se encontraron requisitos "
                    "en esta categoría con las "
                    "reglas actuales."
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
