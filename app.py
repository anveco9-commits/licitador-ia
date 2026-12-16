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


# ==========================================
# CONFIGURACIÓN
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

    if st.session_state.get("autenticado", False):
        return True

    st.title("🔐 LICITADOR IA")

    with st.form("acceso"):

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
            st.error("Contraseña incorrecta.")

    return False


if not verificar_acceso():
    st.stop()


with st.sidebar:

    st.success("Sesión iniciada")

    if st.button("Cerrar sesión"):
        st.session_state.clear()
        st.rerun()


# ==========================================
# SUPABASE
# ==========================================

@st.cache_resource
def conectar_supabase():

    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_SECRET_KEY"]
    )


# ==========================================
# FASE 3: ESTRUCTURA
# ==========================================

APARTADOS = [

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


# ==========================================
# NORMALIZACIÓN
# ==========================================

def normalizar(texto):

    texto = unicodedata.normalize(
        "NFD",
        texto.lower()
    )

    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    return re.sub(r"\s+", " ", texto).strip()


# ==========================================
# PREPARAR LÍNEAS
# ==========================================

def preparar_lineas(paginas):

    lineas = []

    for pagina, contenido in paginas:

        for linea in contenido.splitlines():

            if linea.strip():

                lineas.append({
                    "pagina": pagina,
                    "texto": linea.strip(),
                    "normal": normalizar(linea)
                })

    return lineas


# ==========================================
# BUSCADOR FLEXIBLE DE ENCABEZADOS
# ==========================================

def buscar(
    lineas,
    patron,
    inicio=0,
    fin=None
):

    if fin is None:
        fin = len(lineas)

    expresion = re.compile(patron)

    for i in range(inicio, fin):

        # Reconocer encabezados distribuidos
        # entre una y cuatro líneas.

        for cantidad in range(1, 5):

            if i + cantidad > fin:
                break

            texto = " ".join(
                lineas[j]["normal"]
                for j in range(i, i + cantidad)
            )

            if expresion.fullmatch(texto):
                return i, i + cantidad

    return None


def buscar_ultimo(
    lineas,
    patron,
    inicio,
    fin
):

    ultimo = None
    posicion = inicio

    while posicion < fin:

        encontrado = buscar(
            lineas,
            patron,
            posicion,
            fin
        )

        if encontrado is None:
            break

        ultimo = encontrado
        posicion = encontrado[0] + 1

    return ultimo


# ==========================================
# CREAR REQUISITO
# ==========================================

def crear_requisito(
    apartado,
    subcategoria,
    bloque,
    condicion
):

    if not bloque:
        return None

    texto = "\n".join(
        elemento["texto"]
        for elemento in bloque
    ).strip()

    if len(texto) < 15:
        return None

    return {
        "apartado": apartado,
        "subcategoria": subcategoria,
        "pagina": bloque[0]["pagina"],
        "pagina_fin": bloque[-1]["pagina"],
        "texto": texto,
        "condicion": condicion
    }


# ==========================================
# DIVIDIR DOCUMENTOS ENUMERADOS
# ==========================================

def dividir_documentos(bloque):

    posiciones = []

    for i, elemento in enumerate(bloque):

        if re.match(
            r"^[a-z]\)\s+",
            elemento["normal"]
        ):
            posiciones.append(i)

    documentos = []

    for i, inicio in enumerate(posiciones):

        fin = (
            posiciones[i + 1]
            if i + 1 < len(posiciones)
            else len(bloque)
        )

        documentos.append(bloque[inicio:fin])

    return documentos


# ==========================================
# MOTOR DE ANÁLISIS
# ==========================================

def analizar_requisitos(paginas):

    lineas = preparar_lineas(paginas)

    resultados = []
    advertencias = []

    def agregar(apartado, subcategoria, bloque, condicion):

        requisito = crear_requisito(
            apartado,
            subcategoria,
            bloque,
            condicion
        )

        if requisito:
            resultados.append(requisito)

    # --------------------------------------
    # LOCALIZAR SECCIÓN ESPECÍFICA
    # --------------------------------------

    especifica = buscar(
        lineas,
        r"seccion especifica"
    )

    if especifica is None:

        advertencias.append(
            "No se identificó la Sección Específica."
        )

        return resultados, advertencias

    inicio = especifica[1]

    # --------------------------------------
    # ENCABEZADOS PRINCIPALES
    # --------------------------------------

    patrones = {

        "admision":
            r"2\.2\.1\.1\.?\s*documentos para "
            r"la admision de (?:la |las )?ofertas?",

        "acreditacion":
            r"2\.2\.1\.2\.?\s*documentos para "
            r"acreditar (?:los )?requisitos "
            r"de calificacion",

        "facultativa":
            r"2\.2\.2\.?\s*documentacion "
            r"de presentacion facultativa",

        "contrato":
            r"2\.3\.?\s*requisitos para "
            r"(?:el )?perfeccionamiento del contrato",

        "contrato_fin":
            r"2\.4\.?\s*perfeccionamiento del contrato"

    }

    posiciones = {}

    for nombre, patron in patrones.items():

        posiciones[nombre] = buscar(
            lineas,
            patron,
            inicio
        )

    adm = posiciones["admision"]
    acr = posiciones["acreditacion"]
    fac = posiciones["facultativa"]
    con = posiciones["contrato"]
    fin_con = posiciones["contrato_fin"]

    # ======================================
    # 1. ADMISIÓN DE OFERTAS
    # ======================================

    if adm and acr and adm[1] < acr[0]:

        bloque = lineas[adm[1]:acr[0]]

        for documento in dividir_documentos(bloque):

            contenido = normalizar(
                " ".join(x["texto"] for x in documento)
            )

            condicion = "Admisión"

            if any(
                x in contenido
                for x in [
                    "de ser el caso",
                    "cuando corresponda",
                    "en caso de consorcio"
                ]
            ):
                condicion = "Condicionado"

            agregar(0, 0, documento, condicion)

    else:

        advertencias.append(
            "No se pudo delimitar admisión de ofertas."
        )

    # ======================================
    # 3. DOCUMENTACIÓN FACULTATIVA
    # ======================================

    if fac and con and fac[1] < con[0]:

        bloque = lineas[fac[1]:con[0]]

        documentos = dividir_documentos(bloque)

        if not documentos and bloque:
            documentos = [bloque]

        for documento in documentos:

            contenido = normalizar(
                " ".join(x["texto"] for x in documento)
            )

            # No clasificar como bonificación
            # una simple mención dentro de otro
            # documento facultativo.

            primera_linea = documento[0]["normal"]

            if "bonificacion" in primera_linea:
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

    # ======================================
    # 4. PERFECCIONAMIENTO DEL CONTRATO
    # ======================================

    if con and fin_con and con[1] < fin_con[0]:

        bloque = lineas[con[1]:fin_con[0]]

        for documento in dividir_documentos(bloque):

            agregar(
                3,
                0,
                documento,
                "Posterior a la buena pro"
            )

    else:

        advertencias.append(
            "No se pudo delimitar perfeccionamiento."
        )

    # ======================================
    # 2. REQUISITOS DE CALIFICACIÓN
    # ======================================

    # Buscar capítulo de calificación
    # dentro de la sección específica.

    cal = buscar_ultimo(
        lineas,
        r"3\.\d+\.?\s*requisitos de calificacion",
        inicio,
        len(lineas)
    )

    if cal is None:

        advertencias.append(
            "No se encontró el capítulo de calificación."
        )

        return resultados, advertencias

    capitulo_iv = buscar(
        lineas,
        r"capitulo iv",
        cal[1]
    )

    if capitulo_iv is None:

        advertencias.append(
            "No se identificó el final de calificación."
        )

        return resultados, advertencias

    limite_cal = capitulo_iv[0]

    # --------------------------------------
    # SUBCATEGORÍAS
    # --------------------------------------

    patrones_calificacion = [

        r"(?:[a-z]\.?\s*)?"
        r"experiencia del postor en la especialidad",

        r"(?:c\.1\.?\s*)?"
        r"experiencia del personal clave",

        r"(?:c\.2\.?\s*)?"
        r"(?:calificaciones|capacitacion|"
        r"formacion academica) del personal clave",

        r"(?:c\.3\.?\s*)?"
        r"equipamiento estrategico",

        r"(?:c\.4\.?\s*)?"
        r"infraestructura estrategica",

        r"(?:c\.5\.?\s*)?"
        r"participacion en consorcio"

    ]

    puntos = []

    for subcategoria, patron in enumerate(
        patrones_calificacion
    ):

        encontrado = buscar(
            lineas,
            patron,
            cal[1],
            limite_cal
        )

        if encontrado:

            puntos.append(
                (
                    encontrado[0],
                    encontrado[1],
                    subcategoria
                )
            )

    puntos.sort(key=lambda x: x[0])

    # --------------------------------------
    # LÍMITES OBLIGATORIOS Y FACULTATIVOS
    # --------------------------------------

    limite_facultativo = buscar(
        lineas,
        r"(?:3\.\d+\.2\.?\s*)?"
        r"requisitos de calificacion facultativos",
        cal[1],
        limite_cal
    )

    limite_obligatorio = buscar(
        lineas,
        r"(?:3\.\d+\.1\.?\s*)?"
        r"requisitos de calificacion obligatorios",
        cal[1],
        limite_cal
    )

    # --------------------------------------
    # EXTRAER SIN MEZCLAR SUBCATEGORÍAS
    # --------------------------------------

    for i, (
        inicio_bloque,
        fin_titulo,
        subcategoria
    ) in enumerate(puntos):

        if i + 1 < len(puntos):
            fin_bloque = puntos[i + 1][0]
        else:
            fin_bloque = limite_cal

        # Impedir que un bloque incorpore
        # el siguiente grupo de calificación.

        for limite in [
            limite_obligatorio,
            limite_facultativo
        ]:

            if limite:

                if (
                    inicio_bloque < limite[0] < fin_bloque
                ):
                    fin_bloque = limite[0]

        bloque = lineas[
            inicio_bloque:fin_bloque
        ]

        if not bloque:
            continue

        condicion = "Según bases"

        if limite_facultativo:

            if inicio_bloque >= limite_facultativo[0]:
                condicion = "Calificación facultativa"
            else:
                condicion = "Calificación obligatoria"

        agregar(
            1,
            subcategoria,
            bloque,
            condicion
        )

    return resultados, advertencias


# ==========================================
# MOSTRAR RESULTADOS
# ==========================================

def mostrar_resultados(resultados, advertencias):

    for numero, (
        apartado,
        subcategorias
    ) in enumerate(APARTADOS, start=1):

        st.subheader(
            f"{numero}. {apartado}"
        )

        for indice, nombre in enumerate(subcategorias):

            if numero == 2 and indice == 1:
                st.markdown(
                    "### Capacidad técnica y profesional"
                )

            if numero == 2 and indice == 3:
                st.markdown(
                    "### Requisitos de calificación adicionales"
                )

            st.markdown(f"**{nombre}**")

            encontrados = [
                r for r in resultados
                if (
                    r["apartado"] == numero - 1
                    and r["subcategoria"] == indice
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

                pagina = requisito["pagina"]
                pagina_fin = requisito["pagina_fin"]

                if pagina != pagina_fin:
                    paginas = f"{pagina} a {pagina_fin}"
                else:
                    paginas = str(pagina)

                with st.expander(
                    f"Requisito {posicion} | Página {paginas}"
                ):

                    st.write(
                        f"**Condición:** {requisito['condicion']}"
                    )

                    st.text_area(
                        "Texto original de las bases",
                        value=requisito["texto"],
                        height=250,
                        key=f"req_{numero}_{indice}_{posicion}"
                    )

        if numero < 4:
            st.divider()

    for aviso in advertencias:
        st.warning(aviso)

    st.info(
        "Resultados preliminares. "
        "Verifique cada requisito contra las bases."
    )


# ==========================================
# PANTALLA PRINCIPAL
# ==========================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y análisis "
    "de bases de licitaciones públicas"
)


# ==========================================
# VERIFICACIÓN OCR
# ==========================================

st.subheader("Estado del motor OCR")

try:

    version = pytesseract.get_tesseract_version()
    idiomas = pytesseract.get_languages(config="")

    st.success(
        f"Tesseract OCR instalado. Versión: {version}"
    )

    if "spa" in idiomas:
        st.success("Idioma español disponible")
    else:
        st.warning("Idioma español no disponible")

except Exception as e:
    st.error(f"Error al verificar OCR: {e}")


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
            st.session_state.pop(clave, None)

        st.session_state.archivo_procesado = identificador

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
    # LECTURA PDF
    # ======================================

    st.subheader("Lectura automática del PDF")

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
            st.session_state.pop(clave, None)

        try:

            with st.spinner("Procesando documento..."):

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

                        texto = pagina.get_text("text")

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

                            texto = pytesseract.image_to_string(
                                imagen,
                                lang="spa",
                                config="--psm 3"
                            )

                            if texto.strip():
                                escaneadas += 1
                            else:
                                sin_texto += 1

                        paginas.append((numero, texto))

                        progreso.progress(
                            numero / total_paginas
                        )

            texto_completo = "".join(
                f"\n\n--- PÁGINA {n} ---\n{t}"
                for n, t in paginas
            )

            st.session_state.paginas_extraidas = paginas

            if any(t.strip() for _, t in paginas):
                st.session_state.texto_extraido = texto_completo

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
            st.error(f"Error al procesar PDF: {e}")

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
        # ANALIZADOR
        # ==================================

        st.divider()

        st.header(
            "FASE 3: ANALIZADOR DE REQUISITOS"
        )

        if st.button("Identificar requisitos"):

            with st.spinner(
                "Identificando requisitos..."
            ):

                resultados = analizar_requisitos(
                    st.session_state.paginas_extraidas
                )

                st.session_state.requisitos_detectados = resultados

        if "requisitos_detectados" in st.session_state:

            resultados, advertencias = (
                st.session_state.requisitos_detectados
            )

            mostrar_resultados(
                resultados,
                advertencias
            )

        # ==================================
        # GUARDADO SUPABASE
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
