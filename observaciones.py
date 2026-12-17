# ==================================================
# LICITADOR IA
# DETECTOR Y GENERADOR DE OBSERVACIONES
# ==================================================

import re
import unicodedata

from rapidfuzz import fuzz

from fuentes_juridicas import (
    FUENTES_JURIDICAS,
    validar_referencia
)


# ==================================================
# FUENTES NORMATIVAS
# ==================================================

FUENTES_NORMATIVAS = {
    "ley": "Ley N.º 32069",
    "reglamento": "Reglamento de la Ley N.º 32069",
    "bases": "Bases estándar aplicables al procedimiento",
    "tribunal": "Tribunal de Contrataciones Públicas",
    "oece": (
        "Organismo Especializado para las "
        "Contrataciones Públicas Eficientes"
    )
}


# ==================================================
# REGLAS DE DETECCIÓN PRELIMINAR
# ==================================================

REGLAS = [
    {
        "id": "EXP_POSTOR",
        "tema": "Experiencia del postor",
        "contextos": [
            "experiencia del postor",
            "experiencia en la especialidad",
            "monto facturado"
        ],
        "senales": [
            "exclusivamente",
            "unicamente",
            "solo se acept",
            "solo se considerar"
        ],
        "problema": (
            "Posible restricción en la forma de acreditar "
            "la experiencia o en los servicios similares."
        ),
        "solicitud": (
            "Solicitamos precisar la justificación de la "
            "restricción y evaluar una redacción que admita "
            "experiencia equivalente conforme a las bases "
            "estándar aplicables."
        )
    },
    {
        "id": "PERSONAL",
        "tema": "Personal clave",
        "contextos": [
            "personal clave",
            "capataz",
            "conductor",
            "supervisor",
            "jefe de servicio"
        ],
        "senales": [
            "exclusivamente",
            "unicamente",
            "solo se acept",
            "experiencia en la entidad"
        ],
        "problema": (
            "Posible exigencia restrictiva en la experiencia "
            "o calificación del personal clave."
        ),
        "solicitud": (
            "Solicitamos sustentar la necesidad de esta "
            "condición y aclarar las experiencias o "
            "acreditaciones equivalentes que serán aceptadas."
        )
    },
    {
        "id": "EQUIPO",
        "tema": "Equipamiento o infraestructura estratégica",
        "contextos": [
            "equipamiento estrategico",
            "infraestructura estrategica",
            "maquinaria",
            "vehiculos"
        ],
        "senales": [
            "propiedad obligatoria",
            "de su propiedad",
            "marca especifica",
            "marca exclusiva",
            "exclusivamente"
        ],
        "problema": (
            "Posible limitación de la competencia por la "
            "forma de disponibilidad o especificación "
            "del equipamiento."
        ),
        "solicitud": (
            "Solicitamos aclarar si se admiten medios "
            "alternativos de disponibilidad y justificar "
            "las características técnicas exigidas."
        )
    },
    {
        "id": "CONSORCIO",
        "tema": "Participación en consorcio",
        "contextos": [
            "consorcio",
            "promesa de consorcio",
            "integrantes del consorcio"
        ],
        "senales": [
            "prohibido",
            "no se permite",
            "no se admite",
            "exclusivamente"
        ],
        "problema": (
            "Posible restricción de participación en "
            "consorcio que requiere sustento."
        ),
        "solicitud": (
            "Solicitamos precisar la base normativa "
            "y justificación de la condición aplicable "
            "a los consorcios."
        )
    },
    {
        "id": "DOCUMENTOS",
        "tema": "Documentos de admisión",
        "contextos": [
            "documentos para la admision",
            "documentacion obligatoria",
            "anexo"
        ],
        "senales": [
            "original obligatorio",
            "exclusivamente en original",
            "no se admitiran copias"
        ],
        "problema": (
            "Posible formalidad documental que requiere "
            "revisión frente a las bases estándar."
        ),
        "solicitud": (
            "Solicitamos aclarar la necesidad de la "
            "formalidad y su concordancia con las "
            "bases estándar vigentes."
        )
    }
]


# ==================================================
# NORMALIZACIÓN
# ==================================================

def normalizar_texto(texto):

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


# ==================================================
# COMPARAR TEXTOS
# ==================================================

def comparar_textos(texto_original, texto_referencia):

    if not texto_original or not texto_referencia:
        return 0.0

    similitud = fuzz.ratio(
        normalizar_texto(texto_original),
        normalizar_texto(texto_referencia)
    )

    return round(similitud / 100, 4)


# ==================================================
# IDENTIFICAR FUENTE JURÍDICA
# ==================================================

def identificar_fuente(nombre):

    objetivo = normalizar_texto(nombre)

    for clave, descripcion in FUENTES_JURIDICAS.items():

        if objetivo in (
            normalizar_texto(clave),
            normalizar_texto(descripcion)
        ):
            return descripcion

    for clave, descripcion in FUENTES_NORMATIVAS.items():

        if objetivo in (
            normalizar_texto(clave),
            normalizar_texto(descripcion)
        ):
            return descripcion

    return None


# ==================================================
# COMPROBAR REFERENCIA
# ==================================================

def comprobar_referencia(referencia):

    if not isinstance(referencia, dict):
        return False

    return validar_referencia(referencia)


# ==================================================
# CREAR OBSERVACIÓN
# ==================================================

def crear_observacion(
    requisito,
    pagina,
    posible_problema,
    fundamento,
    solicitud,
    referencia_verificada=None,
    tema="General"
):

    return {
        "tema": tema,
        "requisito": requisito,
        "pagina": pagina,
        "posible_problema": posible_problema,
        "fundamento": fundamento,
        "solicitud": solicitud,
        "referencia_verificada": referencia_verificada,
        "estado": "Pendiente de revisión jurídica"
    }


# ==================================================
# PREPARAR PÁGINAS
# ==================================================

def preparar_paginas(documento):

    if isinstance(documento, str):

        partes = re.split(
            r"--- PÁGINA (\d+)(?: \(OCR\))? ---",
            documento
        )

        if len(partes) > 1:

            return [
                (int(partes[i]), partes[i + 1])
                for i in range(1, len(partes), 2)
            ]

        return [(1, documento)]

    if isinstance(documento, (list, tuple)):

        paginas = []

        for item in documento:

            if (
                isinstance(item, (list, tuple))
                and len(item) == 2
                and isinstance(item[0], int)
                and isinstance(item[1], str)
            ):
                paginas.append(
                    (item[0], item[1])
                )

        return paginas

    return []


# ==================================================
# EXTRAER FRAGMENTOS CORTOS
# ==================================================

def fragmentos_pagina(texto):

    lineas = [
        linea.strip()
        for linea in texto.splitlines()
        if linea.strip()
    ]

    for indice in range(len(lineas)):

        bloque = " ".join(
            lineas[indice:indice + 3]
        )

        if 25 <= len(bloque) <= 700:
            yield bloque


# ==================================================
# DETECTOR AUTOMÁTICO DE OBSERVACIONES
# ==================================================

def detectar_observaciones(
    documento,
    max_resultados=30
):

    paginas = preparar_paginas(documento)

    encontrados = []
    vistos = set()

    for pagina, texto in paginas:

        for fragmento in fragmentos_pagina(texto):

            normal = normalizar_texto(fragmento)

            for regla in REGLAS:

                contexto_detectado = any(
                    contexto in normal
                    for contexto in regla["contextos"]
                )

                if not contexto_detectado:
                    continue

                senales = [
                    senal
                    for senal in regla["senales"]
                    if senal in normal
                ]

                if not senales:
                    continue

                clave = (
                    pagina,
                    regla["id"],
                    normal
                )

                if clave in vistos:
                    continue

                vistos.add(clave)

                fundamento = (
                    "Indicio textual: "
                    + ", ".join(senales)
                    + ". Verificar con las bases estándar, "
                    "la Ley N.º 32069 y el Reglamento "
                    "aplicables a la fecha del procedimiento."
                )

                observacion = crear_observacion(
                    requisito=fragmento,
                    pagina=pagina,
                    posible_problema=regla["problema"],
                    fundamento=fundamento,
                    solicitud=regla["solicitud"],
                    tema=regla["tema"]
                )

                encontrados.append(observacion)

                if len(encontrados) >= max_resultados:
                    return encontrados

    return encontrados


# ==================================================
# GENERADOR DE BORRADORES
# ==================================================

def generar_borrador(observacion):

    if not isinstance(observacion, dict):

        raise ValueError(
            "La observación debe ser un diccionario."
        )

    texto = (
        "BORRADOR DE OBSERVACIÓN A LAS BASES\n\n"

        f"Tema: {observacion.get('tema', 'General')}\n"

        f"Página del PDF: "
        f"{observacion.get('pagina', 'No identificada')}\n\n"

        "1. TEXTO OBSERVADO\n"
        f"{observacion.get('requisito', '')}\n\n"

        "2. POSIBLE PROBLEMA\n"
        f"{observacion.get('posible_problema', '')}\n\n"

        "3. FUNDAMENTO PARA REVISIÓN\n"
        f"{observacion.get('fundamento', '')}\n\n"

        "4. SOLICITUD PROPUESTA\n"
        f"{observacion.get('solicitud', '')}\n\n"
    )

    referencia = observacion.get(
        "referencia_verificada"
    )

    if comprobar_referencia(referencia):

        texto += (
            "5. REFERENCIA PROPORCIONADA\n"

            "Pendiente de confirmación externa.\n"

            f"Organismo: {referencia['organismo']}\n"

            f"Número: {referencia['numero']}\n"

            f"Fecha: {referencia['fecha']}\n"

            f"Fuente: {referencia['fuente_oficial']}\n"

            f"Criterio: {referencia['criterio']}\n\n"
        )

    else:

        texto += (
            "5. REFERENCIA JURÍDICA\n"
            "Pendiente de verificación "
            "en fuente oficial.\n\n"
        )

    texto += (
        "ESTADO: BORRADOR.\n"
        "No presentar sin verificar la normativa vigente, "
        "la pertinencia de la observación, "
        "la etapa del procedimiento "
        "y la evidencia original."
    )

    return texto
