# ==================================================
# LICITADOR IA
# DETECTOR DE OBSERVACIONES PARA SEACE 3.0
# ==================================================

import re
import unicodedata
from datetime import date, datetime


# ==================================================
# NORMALIZACIÓN
# ==================================================

def normalizar_texto(texto):

    texto = unicodedata.normalize(
        "NFD",
        str(texto).lower()
    )

    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    return re.sub(r"\s+", " ", texto).strip()


# ==================================================
# REGLAS DE DETECCIÓN
# ==================================================

REGLAS = [
    {
        "id": "EXPERIENCIA",
        "contextos": [
            "experiencia del postor",
            "experiencia en la especialidad",
            "servicios similares"
        ],
        "restricciones": [
            "exclusivamente",
            "unicamente",
            "solo se aceptaran",
            "solo se consideraran"
        ],
        "problema": (
            "La condición podría restringir "
            "injustificadamente la acreditación "
            "de experiencia equivalente."
        ),
        "solicitud": (
            "Se solicita sustentar técnicamente "
            "la restricción y, de no existir "
            "justificación suficiente, modificar "
            "el requisito para admitir experiencia "
            "equivalente conforme a las bases "
            "estándar aplicables."
        )
    },
    {
        "id": "PERSONAL",
        "contextos": [
            "personal clave",
            "experiencia del personal",
            "jefe de servicio",
            "supervisor"
        ],
        "restricciones": [
            "exclusivamente",
            "unicamente",
            "solo se aceptaran",
            "experiencia en la entidad"
        ],
        "problema": (
            "La exigencia podría limitar "
            "injustificadamente la participación "
            "de profesionales con experiencia equivalente."
        ),
        "solicitud": (
            "Se solicita justificar la necesidad "
            "de la exigencia y evaluar su modificación "
            "para admitir experiencia equivalente "
            "relacionada con las prestaciones contratadas."
        )
    },
    {
        "id": "EQUIPAMIENTO",
        "contextos": [
            "equipamiento estrategico",
            "maquinaria",
            "vehiculos",
            "infraestructura estrategica"
        ],
        "restricciones": [
            "de su propiedad",
            "propiedad obligatoria",
            "marca exclusiva",
            "marca especifica"
        ],
        "problema": (
            "La condición podría restringir "
            "la concurrencia de proveedores "
            "que disponen de equipamiento adecuado "
            "mediante otros mecanismos."
        ),
        "solicitud": (
            "Se solicita justificar la exigencia "
            "y evaluar la aceptación de medios "
            "alternativos de disponibilidad, "
            "cuando corresponda."
        )
    },
    {
        "id": "CONSORCIO",
        "contextos": [
            "consorcio",
            "integrantes del consorcio",
            "promesa de consorcio"
        ],
        "restricciones": [
            "no se permite",
            "no se admite",
            "prohibido"
        ],
        "problema": (
            "La condición podría restringir "
            "la participación de proveedores "
            "mediante consorcios."
        ),
        "solicitud": (
            "Se solicita precisar el fundamento "
            "normativo de la restricción y modificarla "
            "si no corresponde al régimen aplicable."
        )
    },
    {
        "id": "DOCUMENTACION",
        "contextos": [
            "documentos para la admision",
            "documentacion obligatoria",
            "presentacion de documentos"
        ],
        "restricciones": [
            "original obligatorio",
            "exclusivamente en original",
            "no se admitiran copias"
        ],
        "problema": (
            "La formalidad documental podría "
            "constituir una exigencia restrictiva "
            "que requiere justificación."
        ),
        "solicitud": (
            "Se solicita revisar la exigencia "
            "y adecuarla a las bases estándar "
            "y disposiciones aplicables."
        )
    }
]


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

        resultado = []

        for item in documento:

            if (
                isinstance(item, (list, tuple))
                and len(item) == 2
                and isinstance(item[0], int)
                and isinstance(item[1], str)
            ):

                resultado.append(
                    (item[0], item[1])
                )

        return resultado

    return []


# ==================================================
# IDENTIFICAR FRAGMENTOS
# ==================================================

def fragmentos_pagina(texto):

    lineas = [
        linea.strip()
        for linea in texto.splitlines()
        if linea.strip()
    ]

    for indice in range(len(lineas)):

        fragmento = " ".join(
            lineas[indice:indice + 3]
        )

        if 25 <= len(fragmento) <= 700:
            yield fragmento


# ==================================================
# VERIFICAR CRONOGRAMA
# ==================================================

def verificar_cronograma(
    fecha_inicio=None,
    fecha_fin=None,
    fecha_actual=None
):

    if not fecha_inicio or not fecha_fin:

        return {
            "habilitado": False,
            "motivo": "Cronograma no verificado"
        }

    try:

        inicio = date.fromisoformat(
            str(fecha_inicio)
        )

        fin = date.fromisoformat(
            str(fecha_fin)
        )

        actual = (
            date.fromisoformat(str(fecha_actual))
            if fecha_actual
            else date.today()
        )

        return {
            "habilitado": inicio <= actual <= fin,
            "motivo": (
                "Dentro del intervalo de fechas"
                if inicio <= actual <= fin
                else "Fuera del intervalo de fechas"
            )
        }

    except (ValueError, TypeError):

        return {
            "habilitado": False,
            "motivo": "Fechas inválidas"
        }


# ==================================================
# GENERAR OBSERVACIÓN FORMAL
# ==================================================

def generar_observacion_formal(
    requisito,
    problema,
    solicitud
):

    return (
        "Se formula observación respecto del "
        "siguiente requisito establecido en las bases:\n\n"

        f"«{requisito}»\n\n"

        f"{problema}\n\n"

        "En ese sentido, se solicita a la entidad "
        "revisar la razonabilidad y proporcionalidad "
        "de la exigencia, considerando los principios "
        "y disposiciones aplicables de la Ley N.º 32069, "
        "su Reglamento y las bases estándar "
        "correspondientes al procedimiento.\n\n"

        f"{solicitud}\n\n"

        "Asimismo, se solicita que la entidad "
        "fundamente su decisión y, de corresponder, "
        "incorpore la modificación pertinente "
        "en las bases integradas."
    )


# ==================================================
# DETECTOR AUTOMÁTICO
# ==================================================

def detectar_observaciones(
    documento,
    max_resultados=30
):

    paginas = preparar_paginas(documento)

    observaciones = []
    detectados = set()

    for pagina, contenido in paginas:

        for fragmento in fragmentos_pagina(contenido):

            texto = normalizar_texto(fragmento)

            for regla in REGLAS:

                contexto = any(
                    palabra in texto
                    for palabra in regla["contextos"]
                )

                restriccion = any(
                    palabra in texto
                    for palabra in regla["restricciones"]
                )

                if not contexto or not restriccion:
                    continue

                clave = (
                    regla["id"],
                    normalizar_texto(fragmento)
                )

                if clave in detectados:
                    continue

                detectados.add(clave)

                observacion = generar_observacion_formal(
                    requisito=fragmento,
                    problema=regla["problema"],
                    solicitud=regla["solicitud"]
                )

                observaciones.append({
                    "pagina": pagina,
                    "observacion": observacion,
                    "estado": "Pendiente de validación jurídica"
                })

                if len(observaciones) >= max_resultados:
                    return observaciones

    return observaciones


# ==================================================
# GENERADOR DE BORRADORES
# ==================================================

def generar_borrador(observacion):

    pagina = observacion.get(
        "pagina",
        "No identificada"
    )

    texto = observacion.get(
        "observacion",
        ""
    )

    return (
        f"PÁGINA: {pagina}\n\n"
        f"OBSERVACIÓN:\n{texto}"
    )
