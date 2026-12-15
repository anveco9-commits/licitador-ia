import io
import re
import hmac
import hashlib
import unicodedata

import fitz
import pytesseract
import streamlit as st
from PIL import Image
from supabase import create_client

st.set_page_config(page_title='LICITADOR IA', page_icon='📄', layout='wide')


def normalizar(valor):
    valor = unicodedata.normalize('NFD', valor.lower())
    return ''.join(c for c in valor if unicodedata.category(c) != 'Mn')


def titulo_limpio(valor):
    valor = normalizar(valor).strip()
    valor = re.sub(r'^\s*(?:\d+(?:\.\d+)*\.?|[a-z]\)|[a-z]\.)\s*', '', valor)
    return re.sub(r'\s+', ' ', valor).strip(' .:-')


APARTADOS = [
    ('Documentos para admisión de ofertas', ['Documentos y anexos']),
    ('Documentos para acreditar los requisitos de calificación', [
        'Experiencia del postor en la especialidad',
        'Experiencia del personal clave',
        'Calificaciones del personal clave',
        'Equipamiento estratégico',
        'Infraestructura estratégica',
        'Participación en consorcio',
    ]),
    ('Documentación de presentación facultativa', [
        'Documentos para factores de evaluación',
        'Documentos para bonificaciones',
    ]),
    ('Perfeccionamiento del contrato', ['Documentos posteriores a la buena pro']),
]

PATRONES = {
    'admision': [r'documentos para la admision de (?:la |las )?ofertas?', r'documentos para la admision'],
    'acreditacion': [r'documentos para acreditar (?:los )?requisitos de calificacion'],
    'facultativa': [r'documentacion de presentacion facultativa', r'documentos de presentacion facultativa'],
    'contrato': [r'requisitos para (?:el )?perfeccionamiento del contrato', r'requisitos para perfeccionar el contrato'],
    'postor': [r'experiencia del postor en la especialidad'],
    'personal_exp': [r'experiencia del personal clave'],
    'personal_cal': [r'calificaciones del personal clave', r'calificacion del personal clave', r'formacion academica del personal clave', r'capacitacion del personal clave'],
    'equipamiento': [r'equipamiento estrategico'],
    'infraestructura': [r'infraestructura estrategica'],
    'consorcio': [r'participacion en consorcio', r'condiciones de los consorcios', r'condiciones para la participacion en consorcio'],
    'factores': [r'documentos para (?:acreditar )?(?:los )?factores de evaluacion'],
    'bonificaciones': [r'documentos para (?:acreditar )?bonificaciones'],
}

MAPA = {
    'admision': (0, 0),
    'postor': (1, 0),
    'personal_exp': (1, 1),
    'personal_cal': (1, 2),
    'equipamiento': (1, 3),
    'infraestructura': (1, 4),
    'consorcio': (1, 5),
    'factores': (2, 0),
    'bonificaciones': (2, 1),
    'contrato': (3, 0),
}


def detectar_encabezado(linea):
    valor = titulo_limpio(linea)
    for clave, opciones in PATRONES.items():
        if any(re.fullmatch(p, valor) for p in opciones):
            return clave
    return None


def extraer_requisitos(paginas):
    lineas = []
    for pagina, contenido in paginas:
        for linea in contenido.splitlines():
            if linea.strip():
                lineas.append((pagina, linea.strip()))

    encabezados = []
    for i, (_, linea) in enumerate(lineas):
        clave = detectar_encabezado(linea)
        if clave:
            encabezados.append((i, clave))

    resultados = []
    vistos = set()
    for n, (inicio, clave) in enumerate(encabezados):
        if clave not in MAPA:
            continue
        fin = encabezados[n + 1][0] if n + 1 < len(encabezados) else len(lineas)
        # Una sección termina en el siguiente encabezado reconocido.
        # Se limita la longitud para evitar arrastrar capítulos enteros.
        fin = min(fin, inicio + 150)
        bloque = lineas[inicio:fin]
        contenido = '\n'.join(linea for _, linea in bloque).strip()
        if len(contenido) < 25:
            continue
        apartado, subcategoria = MAPA[clave]
        pagina = lineas[inicio][0]
        firma = (apartado, subcategoria, pagina, normalizar(contenido))
        if firma not in vistos:
            vistos.add(firma)
            resultados.append({
                'apartado': apartado,
                'subcategoria': subcategoria,
                'pagina': pagina,
                'texto': contenido,
            })

    # Los apartados principales también pueden contener listas de documentos
    # sin encabezados individuales. Se muestran solo dentro de su apartado.
    for clave, apartado, subcategoria in [('facultativa', 2, 0), ('acreditacion', 1, 0)]:
        if clave == 'acreditacion':
            continue  # Es encabezado contenedor, no un requisito por sí mismo.
        for n, (inicio, encontrado) in enumerate(encabezados):
            if encontrado != clave:
                continue
            fin = encabezados[n + 1][0] if n + 1 < len(encabezados) else len(lineas)
            fin = min(fin, inicio + 100)
            contenido = '\n'.join(linea for _, linea in lineas[inicio:fin]).strip()
            if len(contenido) < 25:
                continue
            pagina = lineas[inicio][0]
            firma = (apartado, subcategoria, pagina, normalizar(contenido))
            if firma not in vistos:
                vistos.add(firma)
                resultados.append({'apartado': apartado, 'subcategoria': subcategoria, 'pagina': pagina, 'texto': contenido})

    return resultados


def datos_destacados(texto):
    patrones = [r'S/\s*[\d.,]+', r'\b\d+(?:[.,]\d+)?\s*%', r'\b\d+\s*(?:\(\d+\)\s*)?(?:años|meses|días|horas)\b']
    encontrados = []
    for patron in patrones:
        encontrados.extend(re.findall(patron, texto, flags=re.IGNORECASE))
    return list(dict.fromkeys(encontrados))[:25]


def mostrar_resultados(resultados):
    st.header('🔎 ANALIZADOR DE REQUISITOS')
    for i, (apartado, subcategorias) in enumerate(APARTADOS):
        st.subheader(f'{i + 1}. {apartado.upper()}')
        for j, subcategoria in enumerate(subcategorias):
            if i == 1 and j == 1:
                st.markdown('**Capacidad técnica y profesional**')
            if i == 1 and j == 3:
                st.markdown('**Requisitos de calificación adicionales**')
            st.markdown(f'**{subcategoria}**')
            coincidencias = [r for r in resultados if r['apartado'] == i and r['subcategoria'] == j]
            if not coincidencias:
                st.info('No identificado con las reglas actuales; revisar las bases.')
            for k, requisito in enumerate(coincidencias, 1):
                with st.expander(f'Fragmento {k} | Página {requisito["pagina"]}'):
                    st.text_area('Texto original', requisito['texto'], height=220, key=f'req_{i}_{j}_{k}')
                    datos = datos_destacados(requisito['texto'])
                    if datos:
                        st.write('Datos mencionados: ' + '; '.join(datos))
        if i < 3:
            st.divider()
    st.caption('Extracción preliminar por encabezados. Validar obligaciones, condiciones y acreditación en las bases originales.')


def verificar_acceso():
    if st.session_state.get('autenticado', False):
        return True
    st.title('🔐 LICITADOR IA')
    with st.form('acceso'):
        clave = st.text_input('Contraseña', type='password')
        ingresar = st.form_submit_button('Ingresar')
    if ingresar:
        esperada = st.secrets.get('APP_PASSWORD', '')
        if esperada and hmac.compare_digest(clave, esperada):
            st.session_state.autenticado = True
            st.rerun()
        else:
            st.error('Contraseña incorrecta o no configurada.')
    return False


if not verificar_acceso():
    st.stop()

with st.sidebar:
    st.success('Sesión iniciada')
    if st.button('Cerrar sesión'):
        st.session_state.clear()
        st.rerun()


@st.cache_resource
def conectar_supabase():
    return create_client(st.secrets['SUPABASE_URL'], st.secrets['SUPABASE_SECRET_KEY'])


st.title('📄 LICITADOR IA')
st.write('Lectura y análisis de bases de licitaciones públicas')
st.subheader('Estado del motor OCR')
try:
    version = pytesseract.get_tesseract_version()
    idiomas = pytesseract.get_languages(config='')
    st.success(f'Tesseract OCR instalado. Versión: {version}')
    if 'spa' in idiomas:
        st.success('Idioma español disponible')
    else:
        st.warning('Idioma español no disponible')
except Exception as error:
    st.error(f'Error al verificar OCR: {error}')

st.subheader('Cargar bases de licitación')
archivo_pdf = st.file_uploader('Seleccione las Bases Integradas en PDF', type=['pdf'])

if archivo_pdf is not None:
    pdf_bytes = archivo_pdf.getvalue()
    identificador = hashlib.sha256(pdf_bytes).hexdigest()
    if st.session_state.get('archivo_procesado') != identificador:
        for clave in ('texto_extraido', 'paginas_extraidas', 'requisitos_detectados'):
            st.session_state.pop(clave, None)
        st.session_state.archivo_procesado = identificador

    st.success(f'Archivo cargado: {archivo_pdf.name}')
    st.write(f'Tamaño: {archivo_pdf.size / 1024:.2f} KB')
    st.download_button('Descargar PDF original', pdf_bytes, file_name=archivo_pdf.name, mime='application/pdf')
    st.subheader('Lectura automática del PDF')

    if st.button('Analizar PDF'):
        for clave in ('texto_extraido', 'paginas_extraidas', 'requisitos_detectados'):
            st.session_state.pop(clave, None)
        paginas = []
        digitales = 0
        escaneadas = 0
        sin_texto = 0
        try:
            with st.spinner('Procesando documento...'):
                with fitz.open(stream=pdf_bytes, filetype='pdf') as pdf:
                    if len(pdf) == 0:
                        raise ValueError('El PDF no contiene páginas.')
                    progreso = st.progress(0)
                    for i, pagina in enumerate(pdf):
                        texto = pagina.get_text('text')
                        if texto.strip():
                            digitales += 1
                        else:
                            pix = pagina.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                            imagen = Image.open(io.BytesIO(pix.tobytes('png')))
                            texto = pytesseract.image_to_string(imagen, lang='spa', config='--psm 3')
                            if texto.strip():
                                escaneadas += 1
                            else:
                                sin_texto += 1
                        paginas.append((i + 1, texto))
                        progreso.progress((i + 1) / len(pdf))
            texto_completo = ''.join(f'\n\n--- PÁGINA {n} ---\n{texto}' for n, texto in paginas)
            st.session_state.paginas_extraidas = paginas
            if any(texto.strip() for _, texto in paginas):
                st.session_state.texto_extraido = texto_completo
            st.success('Procesamiento del PDF finalizado')
            st.write(f'Páginas digitales: {digitales} | OCR: {escaneadas} | Sin texto: {sin_texto}')
        except Exception as error:
            st.error(f'Error al procesar PDF: {error}')

    if st.session_state.get('texto_extraido'):
        texto = st.session_state.texto_extraido
        st.subheader('Texto extraído')
        st.text_area('Contenido del documento', texto[:10000], height=350)
        st.download_button('Descargar texto completo', texto.encode('utf-8'), file_name='texto_extraido.txt', mime='text/plain')

        st.divider()
        st.header('FASE 3: ANALIZADOR DE REQUISITOS')
        if st.button('Identificar requisitos'):
            with st.spinner('Identificando requisitos...'):
                st.session_state.requisitos_detectados = extraer_requisitos(st.session_state.paginas_extraidas)
        if 'requisitos_detectados' in st.session_state:
            mostrar_resultados(st.session_state.requisitos_detectados)

        st.divider()
        st.subheader('Guardar licitación en Supabase')
        with st.form('formulario_licitacion'):
            nombre = st.text_input('Nombre de la licitación')
            entidad = st.text_input('Entidad contratante')
            codigo = st.text_input('Código del procedimiento')
            guardar = st.form_submit_button('Guardar licitación')
        if guardar:
            if not nombre.strip():
                st.warning('Ingrese el nombre de la licitación.')
            else:
                try:
                    datos = {
                        'nombre_licitacion': nombre.strip(),
                        'entidad': entidad.strip(),
                        'codigo_proceso': codigo.strip(),
                        'nombre_archivo': archivo_pdf.name,
                        'texto_extraido': texto,
                        'estado': 'Pendiente',
                    }
                    respuesta = conectar_supabase().table('licitaciones').insert(datos).execute()
                    if respuesta.data:
                        st.success('Licitación guardada correctamente en Supabase.')
                        st.write(f'ID registrado: {respuesta.data[0]["id"]}')
                    else:
                        st.warning('No se confirmó el registro.')
                except Exception:
                    st.error('No se pudo guardar la licitación. Revise la conexión y los permisos de Supabase.')
