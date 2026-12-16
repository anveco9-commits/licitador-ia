# LICITADOR IA
# Fuentes jurídicas del detector de observaciones

FUENTES_JURIDICAS = {
    "ley": "Ley N.º 32069",
    "reglamento": "Reglamento de la Ley N.º 32069",
    "bases_estandar": "Bases estándar del MEF",
    "tribunal": "Tribunal de Contrataciones Públicas",
    "acuerdos": "Acuerdos de Sala Plena",
    "resoluciones": "Resoluciones del Tribunal",
    "oece": "Pronunciamientos y opiniones del OECE"
}


def validar_referencia(referencia):
    campos = [
        "organismo",
        "numero",
        "fecha",
        "fuente_oficial",
        "criterio"
    ]

    return all(
        referencia.get(campo)
        for campo in campos
    )
