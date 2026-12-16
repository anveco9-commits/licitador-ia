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


# ==========================================
# CONFIGURACIÓN
# ==========================================

st.set_page_config(
    page_title="LICITADOR IA",
    page_icon="📄",
    layout="wide"
)


# ==========================================
# CUATRO APARTADOS
# ==========================================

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


# ==========================================
# DICCIONARIO DE ENCABEZADOS
# ==========================================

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


# ==========================================
# DETECCIÓN FLEXIBLE DE ENCABEZADOS
# ==========================================

def encabezado_candidato(lineas, i):
    opciones = []

    for longitud in (1, 2, 3):

        if i + longitud > len(lineas):
            break

        piezas = lineas[i:i + longitud]

        if piezas[-1]["pagina"] != piezas[0]["pagina"]:
            break

        bruto = " ".join(
            x["normal"] for x in piezas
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
                fuzz.ratio(limpio, alt)
                for alt in alternativas
            )

            if puntuacion >= 87:
                opciones.append(
                    (puntuacion, clave, longitud)
                )

    return max(opciones, default=None)


def localizar_encabezados(lineas):
    candidatos = []
    i = 0

    while i < len(lineas):

        encontrado = encabezado_candidato(
            lineas,
            i
        )

        if encontrado:

            puntuacion, clave, longitud = encontrado

            candidatos.append({
                "clave": clave,
                "inicio": i,
                "fin": i + longitud,
                "pagina": lineas[i]["pagina"]
            })

            i += longitud

        else:
            i += 1

    return candidatos


# ==========================================
# DIVIDIR DOCUMENTOS
# ==========================================

def dividir_documentos(bloque):

    posiciones = [
        i
        for i, x in enumerate(bloque)
        if re.match(
            r"^[a-z]\)\s+",
            x["normal"]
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


# ==========================================
# ANALIZADOR DE REQUISITOS
# ==========================================

def analizar_requisitos(paginas):

    lineas = lineas_pdf(paginas)
    titulos = localizar_encabezados(lineas)

    resultados = []
    avisos = []

    def guardar(apartado, sub, bloque, condicion):

        texto = "\n".join(
            x["texto"] for x in bloque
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

    # ======================================
    # 1. ADMISIÓN
    # ======================================

    if adm and acr and adm["fin"] < acr["inicio"]:

        bloque = lineas[
            adm["fin"]:acr["inicio"]
        ]

        for documento in dividir_documentos(bloque):

            texto = normalizar(
                " ".join(
                    x["texto"] for x in documento
                )
            )

            condiciones = (
                "de ser el caso",
                "cuando corresponda",
                "en caso de consorcio"
            )

            estado = (
                "Condicionado"
                if any(x in texto for x in condiciones)
                else "Admisión"
            )

            guardar(
                0,
                0,
                documento,
                estado
            )

    else:
        avisos.append(
            "No se delimitó la sección de admisión "
            "con evidencia suficiente."
        )

    # ======================================
    # 3. DOCUMENTACIÓN FACULTATIVA
    # ======================================

    if (
        fac
        and contrato
        and fac["fin"] < contrato["inicio"]
    ):

        bloque = lineas[
            fac["fin"]:contrato["inicio"]
        ]

        for documento in dividir_documentos(bloque):

            inicio = normalizar(
                " ".join(
                    x["texto"]
                    for x in documento[:2]
                )
            )

            sub = (
                1 if "bonificacion" in inicio
                else 0
            )

            guardar(
                2,
                sub,
                documento,
                "Facultativo"
            )

    else:
        avisos.append(
            "No se delimitó la documentación "
            "facultativa con evidencia suficiente."
        )

    # ======================================
    # 4. PERFECCIONAMIENTO
    # ======================================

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
            "No se delimitó el perfeccionamiento "
            "del contrato con evidencia suficiente."
        )

    # ======================================
    # 2. REQUISITOS DE CALIFICACIÓN
    # ======================================

    candidatos = [
        e for e in titulos
        if e["clave"] == "calificacion"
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
                i
                for i in range(
                    adicional["fin"],
                    len(lineas)
                )
                if re.fullmatch(
                    r"capitulo\s+iv",
                    lineas[i]["normal"]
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
                e for e in titulos
                if (
                    desde <= e["inicio"] < hasta
                    and e["clave"] in mapa
                )
            ]

            for j, e in enumerate(internos):

                fin = (
                    internos[j + 1]["inicio"]
                    if j + 1 < len(internos)
                    else hasta
                )

                guardar(
                    1,
                    mapa[e["clave"]],
                    lineas[e["inicio"]:fin],
                    condicion
                )

        break

    if not any(
        r["apartado"] == 1
        for r in resultados
    ):

        avisos.append(
            "No se delimitaron requisitos de "
            "calificación. No se asignó texto "
            "de otras secciones."
        )

    return resultados, avisos


# ==========================================
# MOSTRAR RESULTADOS
# ==========================================

def mostrar_resultados(resultados, avisos):

    for numero, (
        apartado,
        subcategorias
    ) in enumerate(SECCIONES):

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
                r for r in resultados
                if (
                    r["apartado"] == numero
                    and r["sub"] == indice
                )
            ]

            if not elementos:

                st.info(
                    "No identificado con evidencia suficiente. "
                    "Revisar las bases."
                )

            for j, r in enumerate(elementos):

                paginas = (
                    str(r["pagina"])
                    if r["pagina"] == r["fin"]
                    else f"{r['pagina']} a {r['fin']}"
                )

                with st.expander(
                    f"Requisito {j + 1} | Página {paginas}"
                ):

                    st.write(
                        f"**Condición:** {r['condicion']}"
                    )

                    st.text_area(
                        "Evidencia original",
                        value=r["texto"],
                        height=220,
                        key=f"evidencia_{numero}_{indice}_{j}"
                    )

        if numero < 3:
            st.divider()

    for aviso in avisos:
        st.warning(aviso)

    st.caption(
        "Resultados preliminares: revisar los "
        "requisitos y su acreditación en las "
        "bases originales."
    )


# ==========================================
# AUTENTICACIÓN
# ==========================================

def verificar_acceso():

    if st.session_state.get("autenticado", False):
        return True

    st.title("🔐 LICITADOR IA")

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


# ==========================================
# CERRAR SESIÓN
# ==========================================

with st.sidebar:

    st.success("Sesión iniciada")

    if st.button("Cerrar sesión"):
        st.session_state.clear()
        st.rerun()


# ==========================================
# CONEXIÓN SUPABASE
# ==========================================

@st.cache_resource
def conectar_supabase():

    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_SECRET_KEY"]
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

        for clave in (
            "texto_extraido",
            "paginas_extraidas",
            "requisitos_detectados"
        ):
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
        pdf_bytes,
        file_name=archivo_pdf.name,
        mime="application/pdf"
    )

    st.subheader("Lectura automática del PDF")

    if st.button("Analizar PDF"):

        for clave in (
            "texto_extraido",
            "paginas_extraidas",
            "requisitos_detectados"
        ):
            st.session_state.pop(clave, None)

        paginas = []

        digitales = 0
        escaneadas = 0
        sin_texto = 0

        try:

            with st.spinner("Procesando documento..."):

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
                            numero / len(pdf)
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
                f"Páginas digitales: {digitales} "
                f"| OCR: {escaneadas} "
                f"| Sin texto: {sin_texto}"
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
            texto.encode("utf-8"),
            file_name="texto_extraido.txt",
            mime="text/plain"
        )

        # ==================================
        # ANALIZADOR DE REQUISITOS
        # ==================================

        st.divider()

        st.header(
            "FASE 3: ANALIZADOR DE REQUISITOS"
        )

        if st.button("Identificar requisitos"):

            with st.spinner(
                "Identificando requisitos..."
            ):

                st.session_state.requisitos_detectados = (
                    analizar_requisitos(
                        st.session_state.paginas_extraidas
                    )
                )

        if "requisitos_detectados" in st.session_state:

            resultados, avisos = (
                st.session_state.requisitos_detectados
            )

            mostrar_resultados(
                resultados,
                avisos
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
