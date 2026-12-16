# ==========================================
# LICITADOR IA
# DETECTOR Y GENERADOR DE OBSERVACIONES
# ==========================================

import re
import unicodedata
from rapidfuzz import fuzz


# ==========================================
# FUENTES NORMATIVAS
# ==========================================

FUENTES_NORMATIVAS = {
    "ley": "Ley N.º 32069",
    "reglamento": "Reglamento de la Ley N.º 32069",
    "bases": "Bases estándar aplicables",
    "tribunal": "Tribunal de Contrataciones Públicas",
    "oece": "Organismo Especializado para las Contrataciones Públicas Eficientes"
}


# ==========================================
# NORMALIZACIÓN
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
# ESTRUCTURA DE OBSERVACIONES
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
from fuentes_juridicas import (
    FUENTES_JURIDICAS,
    validar_referencia
)
