# ==========================================
# LICITADOR IA
# DETECTOR Y GENERADOR DE OBSERVACIONES
# Ley N.º 32069 y su Reglamento
# ==========================================

import re
import unicodedata

from rapidfuzz import fuzz

from fuentes_juridicas import (
    FUENTES_JURIDICAS,
    validar_referencia
)


# ==========================================
# FUENTES NORMATIVAS
# ==========================================

FUENTES_NORMATIVAS = {
    "ley": "Ley N.º 32069",
    "reglamento": "Reglamento de la Ley N.º 32069",
    "bases": "Bases estándar aplicables",
    "tribunal": "Tribunal de Contrataciones Públicas",
    "oece": (
        "Organismo Especializado para las "
        "Contrataciones Públicas Eficientes"
    )
}


# ==========================================
# NORMALIZACIÓN DE TEXTO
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

    return re.sub(
        r"\s+",
        " ",
        texto
    ).strip()


# ==========================================
# CREAR OBSERVACIÓN
# ==========================================

def crear_observacion(
    requisito,
    pagina,
    posible_problema,
    fundamento,
    solicitud,
    referencia_verificada=None
):

    return {
        "requisito": requisito,
        "pagina": pagina,
        "posible_problema": posible_problema,
        "fundamento": fundamento,
        "solicitud": solicitud,
        "referencia_verificada": referencia_verificada,
        "estado": "Pendiente de revisión jurídica"
    }


# ==========================================
# COMPROBAR REFERENCIAS JURÍDICAS
# ==========================================

def comprobar_referencia(referencia):

    if not isinstance(referencia, dict):
        return False

    return validar_referencia(referencia)


# ==========================================
# IDENTIFICAR FUENTE JURÍDICA
# ==========================================

def identificar_fuente(nombre):

    nombre_normalizado = normalizar_texto(nombre)

    for clave, descripcion in FUENTES_JURIDICAS.items():

        if normalizar_texto(clave) == nombre_normalizado:
            return descripcion

        if normalizar_texto(descripcion) == nombre_normalizado:
            return descripcion

    return None


# ==========================================
# COMPARAR TEXTOS
# ==========================================

def comparar_textos(texto_original, texto_referencia):

    if not texto_original or not texto_referencia:
        return 0.0

    original = normalizar_texto(texto_original)

    referencia = normalizar_texto(texto_referencia)

    similitud = fuzz.ratio(
        original,
        referencia
    )

    return round(
        similitud / 100,
        4
    )


# ==========================================
# GENERAR BORRADOR DE OBSERVACIÓN
# ==========================================

def generar_borrador(observacion):

    requisito = observacion.get(
        "requisito", ""
    )

    pagina = observacion.get(
        "pagina", "No identificada"
    )

    problema = observacion.get(
        "posible_problema", ""
    )

    fundamento = observacion.get(
        "fundamento", ""
    )

    solicitud = observacion.get(
        "solicitud", ""
    )

    referencia = observacion.get(
        "referencia_verificada"
    )

    texto = (
        "OBSERVACIÓN A LAS BASES\n\n"

        f"1. REQUISITO OBSERVADO\n"
        f"{requisito}\n\n"

        f"2. UBICACIÓN EN LAS BASES\n"
        f"Página: {pagina}\n\n"

        f"3. POSIBLE PROBLEMA IDENTIFICADO\n"
        f"{problema}\n\n"

        f"4. FUNDAMENTO\n"
        f"{fundamento}\n\n"

        f"5. SOLICITUD A LA ENTIDAD\n"
        f"{solicitud}\n\n"
    )

    if comprobar_referencia(referencia):

        texto += (
            "6. REFERENCIA JURÍDICA\n"
            f"Organismo: {referencia['organismo']}\n"
            f"Número: {referencia['numero']}\n"
            f"Fecha: {referencia['fecha']}\n"
            f"Fuente oficial: {referencia['fuente_oficial']}\n"
            f"Criterio: {referencia['criterio']}\n\n"
        )

    else:

        texto += (
            "6. REFERENCIA JURÍDICA\n"
            "Pendiente de verificación documental.\n\n"
        )

    texto += (
        "ESTADO: BORRADOR PARA REVISIÓN JURÍDICA.\n"
        "La posible irregularidad y la aplicabilidad "
        "de las normas deben verificarse antes "
        "de presentar la observación."
    )

    return texto
