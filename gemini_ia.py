# ==========================================================
# LICITADOR IA
# MOTOR DE INTELIGENCIA ARTIFICIAL GEMINI
# ==========================================================

import json
import re
import unicodedata

from google import genai
from google.genai import types


MODELO_GEMINI = "gemini-3.8-flash"


# ==========================================================
# NORMALIZACIÓN
# ==========================================================

def normalizar(texto):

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


# ==========================================================
# CLIENTE GEMINI
# ==========================================================

def crear_cliente(api_key):

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY no está configurada."
        )

    return genai.Client(
        api_key=api_key
    )


# ==========================================================
# CONSULTA ESTRUCTURADA
# ==========================================================

def consultar_gemini(
    api_key,
    instrucciones,
    contenido
):

    with crear_cliente(api_key) as cliente:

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
            "Gemini devolvió una respuesta vacía."
        )

    resultado = json.loads(
        respuesta.text
    )

    if not isinstance(resultado, dict):
        raise ValueError(
            "La respuesta no tiene el formato esperado."
        )

    return resultado


# ==========================================================
# PREPARAR PÁGINAS
# ==========================================================

def preparar_documento(paginas):

    bloques = []

    for numero, texto in paginas:

        if not texto.strip():
            continue

        bloques.append(
            f"[PÁGINA PDF {numero}]\n{texto}"
        )

    return "\n\n".join(bloques)


# ==========================================================
# DIVIDIR DOCUMENTO PARA CONTROLAR CUOTAS
# ==========================================================

def dividir_paginas(
    paginas,
    max_caracteres=18000
):

    grupos = []
    actual = []
    longitud = 0

    for numero, texto in paginas:

        if not texto.strip():
            continue

        fragmentos = [
            texto[i:i + max_caracteres]
            for i in range(
                0,
                len(texto),
                max_caracteres
            )
        ]

        for fragmento in fragmentos:

            tamano = len(fragmento)

            if (
                actual
                and longitud + tamano > max_caracteres
            ):

                grupos.append(actual)

                actual = []
                longitud = 0

            actual.append(
                (numero, fragmento)
            )

            longitud += tamano

    if actual:
        grupos.append(actual)

    return grupos


# ==========================================================
# ANALIZADOR DE REQUISITOS CON GEMINI
# ==========================================================

def analizar_requisitos_ia(
    api_key,
    paginas,
    requisitos_previos=None
):

    instrucciones = """
Eres un especialista en análisis documental
de contrataciones públicas del Perú.

Tu tarea es revisar y mejorar la identificación
de requisitos realizada por otro analizador.

Clasifica exclusivamente en:

1. Documentos para admisión de ofertas.
2. Documentos para acreditar requisitos de calificación.
3. Documentación de presentación facultativa.
4. Perfeccionamiento del contrato.

REGLAS:

- No mezclar los cuatro apartados.
- No inventar requisitos.
- No inventar páginas.
- Identificar únicamente requisitos presentes
  en el texto proporcionado.
- Distinguir obligaciones de condiciones facultativas.
- Detectar posibles omisiones del análisis previo.
- Conservar la evidencia documental.
- No presentar interpretaciones como citas literales.

Devuelve JSON:

{
  "requisitos": [
    {
      "apartado": 1,
      "pagina": 1,
      "requisito": "Texto identificado",
      "evidencia": "Fragmento literal del documento"
    }
  ]
}

Si no encuentras requisitos, devuelve una lista vacía.
"""

    resultados = []
    vistos = set()

    grupos = dividir_paginas(paginas)

    for grupo in grupos:

        contenido = preparar_documento(grupo)

        if requisitos_previos:

            paginas_grupo = {
                numero
                for numero, _ in grupo
            }

            previos = [
                requisito
                for requisito in requisitos_previos
                if requisito.get("pagina") in paginas_grupo
            ]

            contenido += (
                "\n\nANÁLISIS PREVIO:\n"
                + json.dumps(
                    previos,
                    ensure_ascii=False
                )
            )

        respuesta = consultar_gemini(
            api_key,
            instrucciones,
            contenido
        )

        elementos = respuesta.get(
            "requisitos",
            []
        )

        if not isinstance(elementos, list):
            continue

        paginas_originales = {}

        for numero, texto in grupo:
            paginas_originales.setdefault(
                numero,
                ""
            )

            paginas_originales[numero] += texto

        for elemento in elementos:

            if not isinstance(elemento, dict):
                continue

            apartado = elemento.get("apartado")
            pagina = elemento.get("pagina")
            requisito = elemento.get("requisito")
            evidencia = elemento.get("evidencia")

            if type(apartado) is not int:
                continue

            if apartado not in (1, 2, 3, 4):
                continue

            if type(pagina) is not int:
                continue

            if pagina not in paginas_originales:
                continue

            if not isinstance(requisito, str):
                continue

            if not isinstance(evidencia, str):
                continue

            if len(evidencia.strip()) < 15:
                continue

            original = normalizar(
                paginas_originales[pagina]
            )

            prueba = normalizar(
                evidencia
            )

            if prueba not in original:
                continue

            clave = (
                apartado,
                pagina,
                prueba
            )

            if clave in vistos:
                continue

            vistos.add(clave)

            resultados.append({
                "apartado": apartado,
                "pagina": pagina,
                "requisito": requisito.strip(),
                "evidencia": evidencia.strip()
            })

    return {
        "requisitos": resultados
    }


# ==========================================================
# DETECTOR Y GENERADOR DE OBSERVACIONES
# ==========================================================

def detectar_observaciones_ia(
    api_key,
    paginas,
    referencias_juridicas=""
):

    instrucciones = """
Eres un analizador jurídico de contrataciones
públicas del Perú.

Identifica posibles restricciones,
contradicciones y exigencias desproporcionadas
en bases y términos de referencia.

Considera la Ley N.º 32069, su Reglamento
y las bases estándar aplicables.

Los acuerdos y resoluciones del Tribunal
solo pueden citarse cuando estén incluidos
en las referencias jurídicas proporcionadas.

REGLAS:

- No inventar artículos.
- No inventar resoluciones.
- No inventar precedentes.
- No inventar páginas.
- No afirmar ilegalidad sin sustento.
- No confundir consultas con observaciones.
- No repetir observaciones sobre el mismo requisito.
- No afirmar que el cronograma está vigente.
- No presentar borradores como documentos
  jurídicamente validados.

Cada posible observación debe contener:

1. Página exacta del PDF.
2. Observación formal.
3. Evidencia literal que permita comprobar
   la ubicación y el requisito observado.

La observación debe explicar el posible problema,
su fundamento preliminar y la modificación solicitada.

Devuelve JSON:

{
  "observaciones": [
    {
      "pagina": 1,
      "observacion": "Texto formal",
      "evidencia": "Fragmento literal del PDF"
    }
  ]
}

Si no hay evidencia suficiente,
devuelve una lista vacía.
"""

    resultados = []
    vistos = set()

    grupos = dividir_paginas(paginas)

    for grupo in grupos:

        contenido = preparar_documento(grupo)

        contenido += (
            "\n\nREFERENCIAS JURÍDICAS VERIFICADAS:\n"
            + str(referencias_juridicas)
        )

        respuesta = consultar_gemini(
            api_key,
            instrucciones,
            contenido
        )

        elementos = respuesta.get(
            "observaciones",
            []
        )

        if not isinstance(elementos, list):
            continue

        paginas_originales = {}

        for numero, texto in grupo:

            paginas_originales.setdefault(
                numero,
                ""
            )

            paginas_originales[numero] += texto

        for elemento in elementos:

            if not isinstance(elemento, dict):
                continue

            pagina = elemento.get("pagina")
            observacion = elemento.get("observacion")
            evidencia = elemento.get("evidencia")

            if type(pagina) is not int:
                continue

            if pagina not in paginas_originales:
                continue

            if not isinstance(observacion, str):
                continue

            if not isinstance(evidencia, str):
                continue

            if len(observacion.strip()) < 40:
                continue

            if len(evidencia.strip()) < 15:
                continue

            original = normalizar(
                paginas_originales[pagina]
            )

            prueba = normalizar(
                evidencia
            )

            if prueba not in original:
                continue

            clave = (
                pagina,
                prueba
            )

            if clave in vistos:
                continue

            vistos.add(clave)

            resultados.append({
                "pagina": pagina,
                "observacion": observacion.strip()
            })

    return {
        "observaciones": resultados
    }


# ==========================================================
# VALIDACIÓN DE RESULTADOS
# ==========================================================

def validar_observaciones_ia(
    resultado,
    paginas
):

    if not isinstance(resultado, dict):
        return []

    elementos = resultado.get(
        "observaciones",
        []
    )

    if not isinstance(elementos, list):
        return []

    paginas_validas = {
        numero
        for numero, _ in paginas
    }

    validos = []
    vistos = set()

    for elemento in elementos:

        if not isinstance(elemento, dict):
            continue

        pagina = elemento.get("pagina")
        observacion = elemento.get("observacion")

        if type(pagina) is not int:
            continue

        if pagina not in paginas_validas:
            continue

        if not isinstance(observacion, str):
            continue

        if len(observacion.strip()) < 40:
            continue

        clave = (
            pagina,
            normalizar(observacion)
        )

        if clave in vistos:
            continue

        vistos.add(clave)

        validos.append({
            "pagina": pagina,
            "observacion": observacion.strip()
        })

    return validos
