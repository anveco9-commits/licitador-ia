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
            st.error("APP_PASSWORD no está configurada.")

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
# MOTOR ANALIZADOR DE REQUISITOS
# ==========================================

CATEGORIAS = {
    "Requisitos legales": [
        "representante legal",
        "vigencia de poder",
        "registro unico de contribuyentes",
        "ruc",
        "habilitacion",
        "inscripcion en el rnp",
        "registro nacional de proveedores",
        "impedimento para contratar"
    ],

    "Experiencia del postor": [
        "experiencia del postor",
        "experiencia en la especialidad",
        "servicios similares",
        "prestaciones similares",
        "monto facturado",
        "facturacion acumulada",
        "contratos ejecutados"
    ],

    "Personal clave": [
        "personal clave",
        "personal profesional",
        "residente",
        "supervisor",
        "jefe de servicio",
        "formacion academica",
        "colegiatura",
        "experiencia del personal"
    ],

    "Equipamiento estratégico": [
        "equipamiento estrategico",
        "maquinaria",
        "equipos minimos",
        "vehiculos",
        "camioneta",
        "volquete",
        "motoniveladora",
        "rodillo",
        "disponibilidad de equipos"
    ],

    "Requisitos económicos": [
        "garantia de fiel cumplimiento",
        "garantia",
        "oferta economica",
        "precio de la oferta",
        "valor estimado",
        "monto ofertado",
        "forma de pago",
        "adelanto"
    ],

    "Documentación obligatoria": [
        "documentos para la admision",
        "documentacion obligatoria",
        "documentos obligatorios",
        "declaracion jurada",
        "anexo",
        "documentos de presentacion",
        "requisitos de calificacion",
        "documentos para acreditar"
    ]
}


def normalizar_texto(texto):
    texto = unicodedata.normalize(
        "NFD",
        texto.lower()
    )

    return "".join(
        caracter
        for caracter in texto
        if unicodedata.category(caracter) != "Mn"
    )


def identificar_requisitos(texto):
    resultados = []
    encontrados = set()

    patron_paginas = re.compile(
        r"--- PÁGINA (\d+)(?: \(OCR\))? ---"
    )

    partes = patron_paginas.split(texto)

    indicadores = [
        "debera",
        "deben",
        "debe",
        "obligatorio",
        "obligatoria",
        "se requiere",
        "se exige",
        "acreditar",
        "presentar",
        "contar con",
        "minimo",
        "requisito",
        "se admitira",
        "el postor"
    ]

    for indice in range(1, len(partes), 2):
        pagina = int(partes[indice])
        contenido = partes[indice + 1]

        bloques = re.split(
            r"\n\s*\n",
            contenido
        )

        for bloque in bloques:
            bloque = bloque.strip()

            if not bloque:
                continue

            fragmentos = re.split(
                r"(?<=[.;])\s+|\n",
                bloque
            )

            for fragmento in fragmentos:
                fragmento = fragmento.strip()

                if len(fragmento) < 15:
                    continue

                texto_normalizado = normalizar_texto(
                    fragmento
                )

                categorias_detectadas = []

                for categoria, palabras in CATEGORIAS.items():
                    for palabra in palabras:
                        patron = (
                            r"(?<!\w)"
                            + re.escape(palabra)
                            + r"(?!\w)"
                        )

                        if re.search(
                            patron,
                            texto_normalizado
                        ):
                            categorias_detectadas.append(
                                categoria
                            )
                            break

                if not categorias_detectadas:
                    continue

                es_obligatorio = any(
                    re.search(
                        r"(?<!\w)"
                        + re.escape(indicador)
                        + r"(?!\w)",
                        texto_normalizado
                    )
                    for indicador in indicadores
                )

                estado = (
                    "Posible exigencia"
                    if es_obligatorio
                    else "Mención relacionada"
                )

                for categoria in categorias_detectadas:
                    clave = (
                        pagina,
                        categoria,
                        texto_normalizado
                    )

                    if clave in encontrados:
                        continue

                    encontrados.add(clave)

                    resultados.append({
                        "categoria": categoria,
                        "pagina": pagina,
                        "descripcion": fragmento,
                        "estado": estado
                    })

    return resultados


# ==========================================
# PANTALLA PRINCIPAL
# ==========================================

st.title("📄 LICITADOR IA")

st.write(
    "Sistema de lectura y análisis "
    "de bases de licitaciones públicas"
)


# ==========================================
# VERIFICACIÓN DEL OCR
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
        st.session_state.archivo_procesado = identificador

    # ======================================
    # LECTURA DEL PDF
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
        st.session_state.pop(
            "requisitos_detectados", None
        )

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

        st.header("🔎 ANALIZADOR DE REQUISITOS")

        st.write(
            "Identificación preliminar de requisitos "
            "en las bases de licitación."
        )

        if st.button("Identificar requisitos"):
            with st.spinner(
                "Analizando requisitos..."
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
                f"Se encontraron {len(requisitos)} "
                "coincidencias para revisión."
            )

            if requisitos:
                categorias = sorted(
                    set(
                        requisito["categoria"]
                        for requisito in requisitos
                    )
                )

                categoria_elegida = st.selectbox(
                    "Filtrar por categoría",
                    ["Todas"] + categorias
                )

                estado_elegido = st.selectbox(
                    "Filtrar por tipo de coincidencia",
                    [
                        "Todos",
                        "Posible exigencia",
                        "Mención relacionada"
                    ]
                )

                filtrados = []

                for requisito in requisitos:
                    coincide_categoria = (
                        categoria_elegida == "Todas"
                        or requisito["categoria"]
                        == categoria_elegida
                    )

                    coincide_estado = (
                        estado_elegido == "Todos"
                        or requisito["estado"]
                        == estado_elegido
                    )

                    if coincide_categoria and coincide_estado:
                        filtrados.append(requisito)

                st.write(
                    f"Coincidencias mostradas: "
                    f"{len(filtrados)}"
                )

                for numero, requisito in enumerate(
                    filtrados,
                    start=1
                ):
                    with st.expander(
                        f"{numero}. "
                        f"{requisito['categoria']} "
                        f"- Página {requisito['pagina']}"
                    ):
                        st.write(
                            f"**Categoría:** "
                            f"{requisito['categoria']}"
                        )

                        st.write(
                            f"**Página del PDF:** "
                            f"{requisito['pagina']}"
                        )

                        st.write(
                            f"**Clasificación preliminar:** "
                            f"{requisito['estado']}"
                        )

                        st.write(
                            "**Fragmento encontrado:**"
                        )

                        st.write(
                            requisito["descripcion"]
                        )

            else:
                st.warning(
                    "No se identificaron coincidencias "
                    "con las reglas actuales."
                )

            st.info(
                "Los resultados son preliminares. "
                "Verifique cada requisito contra "
                "las bases originales."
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
