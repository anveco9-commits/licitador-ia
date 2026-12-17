# ==========================================================
# LICITADOR IA
# MÓDULO DE INTELIGENCIA ARTIFICIAL GEMINI
# ==========================================================

import json
import re

from google import genai
from google.genai import types


# ==========================================================
# CONFIGURACIÓN
# ==========================================================

MODELO_GEMINI = "gemini-4-hydrogen"


def crear_cliente(api_key):

    if not api_key:
        raise ValueError(
            "No se encontró la clave API de Gemini."
        )

    return genai.Client(
        api_key=api_key
    )


# ==========================================================
# CONSULTAR GEMINI
# ==========================================================

def consultar_gemini(
    api_key,
    instrucciones,
    contenido
):

    cliente = crear_cliente(api_key)

    respuesta = cliente.models.generate_content(
        model=MODELO_GEMINI,
        contents=contenido,
        config=types.GenerateContentConfig(
            system_instruction=instrucciones,
            temperature=0.1,
            response_mime_type="application/json"
        )
    )

    if not respuesta.text:
        raise ValueError(
            "Gemini no devolvió contenido."
        )

    return json.loads(
        respuesta.text
    )


# ==========================================================
# PREPARAR DOCUMENTO
# ==========================================================

def preparar_documento(paginas):

    if not isinstance(paginas, (list, tuple)):
        raise ValueError(
            "El documento debe contener páginas."
        )

    bloques = []

    for pagina, texto in paginas:

        if not texto.strip():
            continue

        bloques.append(
            f"\n[PÁGINA PDF {pagina}]\n{texto}"
        )

    return "\n".join(bloques)


# ==========================================================
# ANALIZADOR DE REQUISITOS CON IA
# ==========================================================

def analizar_requisitos_ia(
    api_key,
    paginas
):

    instrucciones = """
Eres un analizador documental especializado en
contrataciones públicas del Perú.

Analiza exclusivamente la información proporcionada.

Debes clasificar los requisitos en cuatro apartados:

1. DOCUMENTOS PARA ADMISIÓN DE OFERTAS.

2. DOCUMENTOS PARA ACREDITAR LOS REQUISITOS
   DE CALIFICACIÓN.

3. DOCUMENTACIÓN DE PRESENTACIÓN FACULTATIVA.

4. PERFECCIONAMIENTO DEL CONTRATO.

REGLAS OBLIGATORIAS:

- No mezclar información entre apartados.
- No inventar requisitos.
- No inventar páginas.
- Mantener el texto original del requisito.
- Identificar la página del PDF.
- Si no existe evidencia suficiente, no incluirlo.
- No convertir requisitos facultativos en obligatorios.
- No confundir requisitos de calificación
  con factores de evaluación.

Devuelve exclusivamente JSON válido:

{
  "requisitos": [
    {
      "apartado": 1,
      "pagina": 1,
      "requisito": "Texto del requisito"
    }
  ]
}
"""

    documento = preparar_documento(
        paginas
    )

    return consultar_gemini(
        api_key,
        instrucciones,
        documento
    )


# ==========================================================
# DETECTOR Y GENERADOR DE OBSERVACIONES CON IA
# ==========================================================

def detectar_observaciones_ia(
    api_key,
    paginas,
    referencias_juridicas=""
):

    instrucciones = """
Eres un analizador jurídico documental especializado
en contrataciones públicas del Perú.

Tu tarea es identificar posibles exigencias
restrictivas, contradictorias o desproporcionadas
en las bases de procedimientos de selección.

Considera:

- Ley N.º 32069.
- Reglamento de la Ley N.º 32069.
- Bases estándar aplicables.
- Acuerdos de Sala Plena del Tribunal
  de Contrataciones Públicas.
- Resoluciones pertinentes del Tribunal.
- Pronunciamientos y criterios del OECE.

REGLAS OBLIGATORIAS:

1. No inventar artículos, resoluciones ni precedentes.
2. No afirmar que una exigencia es ilegal sin sustento.
3. Utilizar únicamente referencias jurídicas
   proporcionadas y verificadas.
4. Identificar la página exacta del PDF.
5. No inventar requisitos.
6. No repetir observaciones sobre el mismo requisito.
7. No confundir consultas con observaciones.
8. Redactar una solicitud concreta de modificación,
   supresión o aclaración.
9. No afirmar que el plazo del cronograma está vigente
   si no se ha comprobado.
10. No presentar como jurídicamente validado
    un análisis preliminar.

FORMATO DE SALIDA:

Devuelve exclusivamente JSON válido:

{
  "observaciones": [
    {
      "pagina": 1,
      "observacion": "Texto formal de la observación"
    }
  ]
}

Si no existe evidencia suficiente,
devuelve una lista vacía.
"""

    documento = preparar_documento(
        paginas
    )

    contenido = (
        "DOCUMENTO A ANALIZAR:\n"
        + documento
        + "\n\nREFERENCIAS JURÍDICAS DISPONIBLES:\n"
        + str(referencias_juridicas)
    )

    return consultar_gemini(
        api_key,
        instrucciones,
        contenido
    )


# ==========================================================
# VALIDAR RESULTADOS DE OBSERVACIONES
# ==========================================================

def validar_observaciones_ia(
    resultado,
    paginas
):

    if not isinstance(resultado, dict):
        return []

    observaciones = resultado.get(
        "observaciones",
        []
    )

    paginas_validas = {
        numero
        for numero, texto in paginas
    }

    resultados = []

    vistos = set()

    for elemento in observaciones:

        if not isinstance(elemento, dict):
            continue

        pagina = elemento.get(
            "pagina"
        )

        observacion = elemento.get(
            "observacion",
            ""
        )

        if not isinstance(pagina, int):
            continue

        if pagina not in paginas_validas:
            continue

        if not isinstance(observacion, str):
            continue

        observacion = observacion.strip()

        if len(observacion) < 40:
            continue

        clave = (
            pagina,
            re.sub(
                r"\s+",
                " ",
                observacion.lower()
            )
        )

        if clave in vistos:
            continue

        vistos.add(clave)

        resultados.append({
            "pagina": pagina,
            "observacion": observacion
        })

    return resultados
