# seace_client.py
import re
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


def _limpiar_texto(valor: str) -> str:
    if not valor:
        return ""
    return re.sub(r"\s+", " ", valor).strip()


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
        texto = _limpiar_texto(opt.get_text()).lower()
        valor = (opt.get("value") or "").strip()
        if any(p in texto for p in posibles_textos) and valor:
            return valor
    return None


class SeaceClient:
    def __init__(self, proxy_url: srt = None):
        self .sesion = requests.sesion()
        self .sesion.headers.update(HEADERS_BASE)
        if proxy_url:
            # configura el proxy para HTTP y HTTPS
            self.sesion.proxies = {
                "http":proxy_url,
                "https":proxy_url
            }
        self.view_state = None
        self.form_id = None

    def abrir_buscador(self):
        delf abrir_buscador(self):
        headers_extra = {
            "Referer": SEACE_BASE,
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
        }
        resp = self.sesion.get(SEACE_BUSCADOR, headers=headers_extra, timeout=40)
        resp.raise_for_status()
        sopa = beautifulsoup(resp.tex, "html.parser")
        #...(el resto del metodo se mantiene igual)

    def buscar_procesos(
        self,
        anio: str = None,
        entidad: str = "",
        descripcion: str = "mantenimiento rutinario caminos",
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
                val = _seleccionar_opcion(select, ["seace 3", "seace3", "versión 3", "version 3"])
                if val:
                    datos_post[name] = val
                    continue
            if "anio" in sid or "año" in sid:
                val = _seleccionar_opcion(select, [anio])
                if val:
                    datos_post[name] = val
                    continue
            if "objeto" in sid:
                val = _seleccionar_opcion(select, [objeto.lower()])
                if val:
                    datos_post[name] = val
                    continue
            if "estado" in sid and estado:
                val = _seleccionar_opcion(select, [estado.lower()])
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
            texto = _limpiar_texto(btn.get_text() or btn.get("value") or "").lower()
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
        return self._parsear_tabla_resultados(resp.text, solo_convocatoria=solo_convocatoria)

    def _parsear_tabla_resultados(self, html: str, solo_convocatoria: bool = True):
        sopa = BeautifulSoup(html, "html.parser")
        resultados = []

        for tabla in sopa.find_all("table"):
            encabezados = [_limpiar_texto(th.get_text()).lower() for th in tabla.find_all("th")]
            if not encabezados:
                continue
            if not any("procedimiento" in h or "entidad" in h or "descrip" in h for h in encabezados):
                continue

            for fila in tabla.find_all("tr"):
                celdas = fila.find_all("td")
                if not celdas:
                    continue
                textos = [_limpiar_texto(td.get_text()) for td in celdas]
                if len(textos) < 3:
                    continue

                codigo = ""
                for t in textos:
                    m = re.search(r"[A-Z0-9]+-[A-Z0-9]+-\d{4}-[A-Z0-9]+-\d+", t)
                    if m:
                        codigo = m.group(0)
                        break
                if not codigo:
                    continue

                estado_fila = ""
                for idx, h in enumerate(encabezados):
                    if idx < len(textos) and "estado" in h:
                        estado_fila = textos[idx]
                        break

                if solo_convocatoria and estado_fila and "convocatoria" not in estado_fila.lower():
                    continue

                url_proceso = ""
                for a in fila.find_all("a", href=True):
                    href = a["href"]
                    if "javascript" not in href.lower():
                        url_proceso = urljoin(SEACE_BASE, href)
                        break

                resultados.append(
                    {
                        "codigo_procedimiento": codigo,
                        "entidad": textos[1] if len(textos) > 1 else "",
                        "descripcion": textos[2] if len(textos) > 2 else "",
                        "estado": estado_fila or "Convocatoria",
                        "url_proceso": url_proceso,
                    }
                )
        return resultados

    def obtener_cronograma(self, html_detalle: str):
        sopa = BeautifulSoup(html_detalle, "html.parser")
        cronograma = []
        for tabla in sopa.find_all("table"):
            encabezados = [_limpiar_texto(th.get_text()).lower() for th in tabla.find_all("th")]
            if not any("etapa" in h for h in encabezados):
                continue
            if not any("fecha" in h for h in encabezados):
                continue

            for fila in tabla.find_all("tr"):
                celdas = fila.find_all("td")
                if len(celdas) < 3:
                    continue
                etapa = _limpiar_texto(celdas[0].get_text())
                ini_txt = _limpiar_texto(celdas[1].get_text())
                fin_txt = _limpiar_texto(celdas[2].get_text())
                if not etapa:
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
            tl = texto.lower()
            if any(k in tl for k in ["base", "tdr", "término", "termino", "anexo", "pdf"]):
                if "javascript" in href.lower():
                    continue
                docs.append({"nombre_archivo": texto or "documento.pdf", "url_documento": href})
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
