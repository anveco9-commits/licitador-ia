# seace_client.py
import re
import time
import unicodedata
from datetime import datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

SEACE_BASE = "https://prod2.seace.gob.pe"
SEACE_BUSCADOR = f"{SEACE_BASE}/seacebus-uiwd-pub/buscadorPublico/buscadorPublico.xhtml"
TZ_PERU = ZoneInfo("America/Lima")

HEADERS_BASE = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-PE,es;q=0.9,en;q=0.8",
}

OBJETOS_VIA = ["Servicio", "Obra"]

TERMINOS_BUSQUEDA_VIA = [
    "mantenimiento rutinario",
    "mantenimiento periodico",
    "mantenimiento caminos",
    "mantenimiento carreteras",
    "conservacion vial",
    "mano de obra caminos",
    "mano de obra carreteras",
]


def _limpiar_texto(valor: str) -> str:
    if not valor:
        return ""
    return re.sub(r"\s+", " ", valor).strip()


def _normalizar_texto(valor: str) -> str:
    if not valor:
        return ""
    texto = unicodedata.normalize("NFKD", valor)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def _parsear_fecha_seace(texto: str):
    texto = _limpiar_texto(texto)
    if not texto:
        return None
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, fmt)
        except ValueError:
            continue
    return None


def _buscar_input_por_patron(sopa: BeautifulSoup, patrones_id, patrones_name=None):
    patrones_name = patrones_name or []
    for campo in sopa.find_all(["input", "select", "textarea"]):
        cid = (campo.get("id") or "").lower()
        name = (campo.get("name") or "").lower()
        if any(p in cid for p in patrones_id) or any(p in name for p in patrones_name):
            return campo
    return None


def _seleccionar_opcion(select_tag, posibles_textos):
    if not select_tag:
        return None
    for opt in select_tag.find_all("option"):
        texto = _normalizar_texto(opt.get_text())
        valor = (opt.get("value") or "").strip()
        if any(p in texto for p in posibles_textos) and valor:
            return valor
    return None


def es_mantenimiento_vial(descripcion: str) -> bool:
    if not descripcion:
        return True

    texto = _normalizar_texto(descripcion)

    terminos_viales = (
        "camino",
        "carretera",
        "vial",
        "vias",
        "trocha",
        "paviment",
        "asfalt",
        "afirmad",
        "transitable",
        "rodadura",
    )
    terminos_accion = (
        "mantenimiento",
        "conservacion",
        "rutinario",
        "periodico",
        "rehabilitacion",
        "mejoramiento",
        "mano de obra",
        "administracion directa",
        "servicio de conservacion",
    )

    return any(t in texto for t in terminos_viales) and any(t in texto for t in terminos_accion)


def _extraer_codigo_procedimiento(textos):
    """
    Detecta codigos de procedimiento de SEACE con reglas mas flexibles
    para admitir '/', parentesis, guiones multiples o formatos como MTC/20.
    """
    for t in textos:
        limpio = _limpiar_texto(t)
        if not limpio:
            continue
        # Patron mas flexible: al menos dos segmentos separados por guion y un anio de 4 digitos
        if re.search(r"[A-Za-z0-9/()_.]+(?:-[A-Za-z0-9/()_.]+)+-\d{4}(?:-[A-Za-z0-9/()_.]+)*", limpio):
            return limpio
        if re.search(r"\b\d{4}\b", limpio) and "-" in limpio and len(limpio) <= 120:
            if any(ch.isalpha() for ch in limpio) and any(ch.isdigit() for ch in limpio):
                return limpio
    return ""


class SeaceClient:
    def __init__(self, proxy_url: str = None):
        self.sesion = requests.Session()
        self.sesion.headers.update(HEADERS_BASE)
        self.proxy_url = proxy_url
        if proxy_url:
            self.sesion.proxies = {
                "http": proxy_url,
                "https": proxy_url,
            }
        self.view_state = None
        self.form_id = None
        self.ultimo_html_respuesta = ""

    def abrir_buscador(self):
        headers_extra = {
            "Referer": SEACE_BASE,
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
        }
        resp = self.sesion.get(SEACE_BUSCADOR, headers=headers_extra, timeout=40)
        resp.raise_for_status()
        self.ultimo_html_respuesta = resp.text
        sopa = BeautifulSoup(resp.text, "html.parser")

        vs = sopa.find("input", {"name": "javax.faces.ViewState"})
        if vs:
            self.view_state = vs.get("value")

        form = sopa.find("form")
        if form:
            self.form_id = form.get("id") or form.get("name")

        return sopa

    def buscar_procesos(
        self,
        anio: str = None,
        entidad: str = "",
        descripcion: str = "mantenimiento",
        objeto: str = "Servicio",
        estado: str = "Convocatoria",
        solo_convocatoria: bool = True,
    ):
        anio = anio or str(datetime.now(TZ_PERU).year)
        sopa = self.abrir_buscador()
        datos_post = {}

        for campo in sopa.find_all("input"):
            name = campo.get("name")
            if not name:
                continue
            tipo = (campo.get("type") or "text").lower()
            if tipo in ("hidden", "text", "search"):
                datos_post[name] = campo.get("value", "")

        for select in sopa.find_all("select"):
            name = select.get("name")
            if not name:
                continue
            sid = (select.get("id") or "").lower()
            if "version" in sid or "seace" in sid:
                val = _seleccionar_opcion(select, ["seace 3", "seace3", "version 3"])
                if val:
                    datos_post[name] = val
                    continue
            if "anio" in sid or "ano" in sid:
                val = _seleccionar_opcion(select, [anio])
                if val:
                    datos_post[name] = val
                    continue
            if "objeto" in sid:
                val = _seleccionar_opcion(select, [_normalizar_texto(objeto)])
                if val:
                    datos_post[name] = val
                    continue
            if "estado" in sid and estado:
                val = _seleccionar_opcion(select, [_normalizar_texto(estado)])
                if val:
                    datos_post[name] = val
                    continue
            seleccionado = select.find("option", selected=True)
            if seleccionado and seleccionado.get("value"):
                datos_post[name] = seleccionado.get("value")

        campo_entidad = _buscar_input_por_patron(
            sopa, ["entidad", "contratante"], ["entidad", "contratante"]
        )
        if campo_entidad and campo_entidad.get("name") and entidad:
            datos_post[campo_entidad.get("name")] = entidad

        campo_desc = _buscar_input_por_patron(
            sopa, ["descripcion", "objeto_desc", "txtdesc"], ["descripcion", "desc"]
        )
        if campo_desc and campo_desc.get("name") and descripcion:
            datos_post[campo_desc.get("name")] = descripcion

        if self.view_state:
            datos_post["javax.faces.ViewState"] = self.view_state

        boton_buscar = None
        for btn in sopa.find_all(["button", "input"]):
            texto = _normalizar_texto(btn.get_text() or btn.get("value") or "")
            bid = (btn.get("id") or "").lower()
            if "buscar" in texto or "buscar" in bid or "consultar" in texto:
                boton_buscar = btn
                break

        headers_post = {
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Referer": SEACE_BUSCADOR,
            "Origin": SEACE_BASE,
        }

        if boton_buscar and boton_buscar.get("name"):
            datos_post[boton_buscar.get("name")] = boton_buscar.get("value") or "Buscar"

        resp = self.sesion.post(
            SEACE_BUSCADOR,
            data=datos_post,
            headers=headers_post,
            timeout=60,
        )
        resp.raise_for_status()
        self.ultimo_html_respuesta = resp.text
        return self._parsear_tabla_resultados(resp.text, solo_convocatoria=solo_convocatoria)

    def buscar_mantenimiento_vial(
        self,
        anio: str = None,
        entidad: str = "",
        estado: str = "Convocatoria",
        pausa_entre_consultas: float = 1.0,
    ):
        resultados_unicos = {}

        for objeto in OBJETOS_VIA:
            for termino in TERMINOS_BUSQUEDA_VIA:
                try:
                    parciales = self.buscar_procesos(
                        anio=anio,
                        entidad=entidad,
                        descripcion=termino,
                        objeto=objeto,
                        estado=estado,
                        solo_convocatoria=True,
                    )
                    print(
                        f"[DIAGNOSTICO] objeto={objeto} termino='{termino}' "
                        f"resultados_parciales={len(parciales)}"
                    )
                    for p in parciales:
                        desc = p.get("descripcion", "")
                        if not es_mantenimiento_vial(desc):
                            continue

                        codigo = p["codigo_procedimiento"]
                        p["objeto"] = objeto
                        p["termino_busqueda"] = termino

                        if codigo not in resultados_unicos:
                            resultados_unicos[codigo] = p
                except Exception as e:
                    print(f"Advertencia en objeto='{objeto}', termino='{termino}': {e}")

                time.sleep(pausa_entre_consultas)

        return list(resultados_unicos.values())

    def _parsear_tabla_resultados(self, html: str, solo_convocatoria: bool = True):
        sopa = BeautifulSoup(html, "html.parser")
        resultados = []

        tablas = sopa.find_all("table")
        filas_analizadas = 0
        filas_con_codigo = 0

        for tabla in tablas:
            filas = tabla.find_all("tr")
            if len(filas) <= 1:
                continue

            for fila in filas:
                celdas = fila.find_all("td")
                if not celdas:
                    continue

                filas_analizadas += 1
                textos = [_limpiar_texto(td.get_text()) for td in celdas]
                if len(textos) < 2:
                    continue

                codigo = _extraer_codigo_procedimiento(textos)
                if not codigo:
                    continue

                filas_con_codigo += 1

                estado_fila = ""
                entidad_fila = ""
                descripcion_fila = ""

                for t in textos:
                    tn = _normalizar_texto(t)
                    if "convocatoria" in tn or "registro de participantes" in tn:
                        estado_fila = t
                    if (
                        "gobierno" in tn
                        or "municipalidad" in tn
                        or "ministerio" in tn
                        or "regional" in tn
                        or "unidad ejecutora" in tn
                        or "provias" in tn
                        or "sencico" in tn
                        or "entidad" in tn
                    ) and len(t) > len(entidad_fila):
                        entidad_fila = t

                # Descripcion: celda mas larga que no sea codigo ni estado ni entidad
                candidatas_desc = [
                    t for t in textos
                    if t != codigo and t != entidad_fila and t != estado_fila and len(t) > 12
                ]
                if candidatas_desc:
                    descripcion_fila = max(candidatas_desc, key=len)

                if solo_convocatoria and estado_fila and "convocatoria" not in estado_fila.lower():
                    continue

                url_proceso = ""
                for a in fila.find_all("a", href=True):
                    href = a["href"]
                    if "javascript" not in href.lower() and href.strip() != "#":
                        url_proceso = urljoin(SEACE_BASE, href)
                        break

                # Si no se detecto descripcion/entidad por cabecera, asignar por posicion
                if not entidad_fila and len(textos) > 1:
                    entidad_fila = textos[1]
                if not descripcion_fila and len(textos) > 2:
                    descripcion_fila = textos[2]

                resultados.append(
                    {
                        "codigo_procedimiento": codigo,
                        "entidad": entidad_fila,
                        "descripcion": descripcion_fila,
                        "estado": estado_fila or "Convocatoria",
                        "url_proceso": url_proceso,
                    }
                )

        print(
            f"[DIAGNOSTICO PARSER] tablas={len(tablas)}, "
            f"filas_analizadas={filas_analizadas}, "
            f"filas_con_codigo={filas_con_codigo}, "
            f"resultados_validos={len(resultados)}"
        )
        if not resultados:
            texto_norm = _normalizar_texto(sopa.get_text(" ", strip=True)[:2000])
            print(f"[DIAGNOSTICO PARSER] extracto HTML: {texto_norm[:300]}")

        return resultados

    def obtener_cronograma(self, html_detalle: str):
        sopa = BeautifulSoup(html_detalle, "html.parser")
        cronograma = []
        for tabla in sopa.find_all("table"):
            filas = tabla.find_all("tr")
            if len(filas) < 2:
                continue

            for fila in filas:
                celdas = fila.find_all("td")
                if len(celdas) < 3:
                    continue
                etapa = _limpiar_texto(celdas[0].get_text())
                ini_txt = _limpiar_texto(celdas[1].get_text())
                fin_txt = _limpiar_texto(celdas[2].get_text())

                etapa_norm = _normalizar_texto(etapa)
                if not any(k in etapa_norm for k in [
                    "convocatoria", "registro", "consulta", "observacion",
                    "absolucion", "integracion", "presentacion", "calificacion",
                    "evaluacion", "buena pro", "contrato"
                ]):
                    continue

                if not (_parsear_fecha_seace(ini_txt) or _parsear_fecha_seace(fin_txt)):
                    continue

                cronograma.append(
                    {
                        "etapa": etapa,
                        "fecha_inicio_texto": ini_txt,
                        "fecha_fin_texto": fin_txt,
                        "fecha_inicio": _parsear_fecha_seace(ini_txt),
                        "fecha_fin": _parsear_fecha_seace(fin_txt),
                    }
                )
        return cronograma

    def obtener_documentos(self, html_detalle: str):
        sopa = BeautifulSoup(html_detalle, "html.parser")
        docs = []
        for a in sopa.find_all("a", href=True):
            texto = _limpiar_texto(a.get_text())
            href = urljoin(SEACE_BASE, a["href"])
            tl = _normalizar_texto(texto)
            if any(k in tl for k in ["base", "tdr", "termino", "anexo", "pdf"]):
                if "javascript" in href.lower():
                    continue
                docs.append(
                    {"nombre_archivo": texto or "documento.pdf", "url_documento": href}
                )
        return docs


def determinar_etapa_vigente(cronograma: list):
    ahora = datetime.now(TZ_PERU).replace(tzinfo=None)
    vigente = None
    for item in cronograma:
        ini = item.get("fecha_inicio")
        fin = item.get("fecha_fin")
        if ini and fin and ini <= ahora <= fin:
            vigente = item
            item["vigente"] = True
        else:
            item["vigente"] = False
    return vigente
