# seace_client.py
import re
import time
import unicodedata
from datetime import datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

SEACE_BASE = "https://prod2.seace.gob.pe"
SEACE_BUSCADOR = f"{SEACE_BASE}/seacebus-uiwd-pub/buscadorPublico/buscadorPublico.xhtml"
TZ_PERU = ZoneInfo("America/Lima")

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


def es_mantenimiento_vial(descripcion: str) -> bool:
    if not descripcion:
        return True
    texto = _normalizar_texto(descripcion)
    terminos_viales = (
        "camino", "carretera", "vial", "vias", "trocha",
        "paviment", "asfalt", "afirmad", "transitable", "rodadura",
    )
    terminos_accion = (
        "mantenimiento", "conservacion", "rutinario", "periodico",
        "rehabilitacion", "mejoramiento", "mano de obra",
        "administracion directa", "servicio de conservacion",
    )
    return any(t in texto for t in terminos_viales) and any(
        t in texto for t in terminos_accion
    )


class SeaceClient:
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.page = None

    def _iniciar_navegador(self):
        if self.browser is None:
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(headless=self.headless)
            self.page = self.browser.new_page()

    def _cerrar_navegador(self):
        if self.browser:
            self.browser.close()
            self.browser = None
        if self.playwright:
            self.playwright.stop()
            self.playwright = None

    def buscar_procesos(
        self,
        anio: str = None,
        entidad: str = "",
        descripcion: str = "mantenimiento",
        objeto: str = "Servicio",
        estado: str = "Convocatoria",
        solo_convocatoria: bool = True,
    ):
        self._iniciar_navegador()
        anio = anio or str(datetime.now(TZ_PERU).year)

        try:
            self.page.goto(SEACE_BUSCADOR, timeout=60000)
            self.page.wait_for_load_state("networkidle", timeout=60000)

            # Seleccionar version Seace 3
            try:
                self.page.select_option("select[id*='version']", label="Seace 3")
            except Exception:
                pass

            # Seleccionar anio
            try:
                self.page.select_option(f"select[id*='anio']", label=anio)
            except Exception:
                pass

            # Seleccionar objeto
            try:
                self.page.select_option("select[id*='objeto']", label=objeto)
            except Exception:
                pass

            # Seleccionar estado
            if estado:
                try:
                    self.page.select_option("select[id*='estado']", label=estado)
                except Exception:
                    pass

            # Llenar entidad si se indica
            if entidad:
                try:
                    self.page.fill("input[id*='entidad']", entidad)
                except Exception:
                    pass

            # Llenar descripcion
            try:
                self.page.fill("input[id*='descripcion']", descripcion)
            except Exception:
                pass

            # Hacer clic en Buscar
            self.page.get_by_role("button", name=re.compile("Buscar", re.I)).click()
            self.page.wait_for_load_state("networkidle", timeout=60000)
            time.sleep(2)

            html = self.page.content()
            return self._parsear_tabla_resultados(html, solo_convocatoria=solo_convocatoria)
        except Exception as e:
            print(f"Error en Playwright buscar_procesos: {e}")
            return []

    def _parsear_tabla_resultados(self, html: str, solo_convocatoria: bool = True):
        sopa = BeautifulSoup(html, "html.parser")
        resultados = []

        for tabla in sopa.find_all("table"):
            filas = tabla.find_all("tr")
            if len(filas) <= 1:
                continue

            for fila in filas:
                celdas = fila.find_all("td")
                if not celdas:
                    continue
                textos = [_limpiar_texto(td.get_text()) for td in celdas]
                if len(textos) < 3:
                    continue

                codigo = ""
                for t in textos:
                    if re.search(r"[A-Z0-9/()_.]+-[A-Z0-9/()_.]+-\d{4}", t):
                        codigo = t
                        break
                if not codigo:
                    continue

                estado_fila = ""
                for t in textos:
                    if "convocatoria" in _normalizar_texto(t):
                        estado_fila = t
                        break

                if solo_convocatoria and estado_fila and "convocatoria" not in estado_fila.lower():
                    continue

                entidad_fila = textos[1] if len(textos) > 1 else ""
                descripcion_fila = textos[2] if len(textos) > 2 else ""

                url_proceso = ""
                for a in fila.find_all("a", href=True):
                    if "javascript" not in a["href"].lower():
                        url_proceso = urljoin(SEACE_BASE, a["href"])
                        break

                resultados.append(
                    {
                        "codigo_procedimiento": codigo,
                        "entidad": entidad_fila,
                        "descripcion": descripcion_fila,
                        "estado": estado_fila or "Convocatoria",
                        "url_proceso": url_proceso,
                    }
                )
        return resultados

    def obtener_cronograma(self, codigo_procedimiento: str):
        if self.page is None:
            return []
        try:
            self.page.goto(SEACE_BUSCADOR, timeout=60000)
            self.page.wait_for_load_state("networkidle", timeout=60000)
            # Aqui se asume que el codigo ya esta en la ficha; se requiere navegar a la ficha
            # Por simplicidad, se busca en el HTML actual (debe ajustarse segun la ficha real)
            html = self.page.content()
            return self._parsear_cronograma(html)
        except Exception as e:
            print(f"Error obteniendo cronograma: {e}")
            return []

    def _parsear_cronograma(self, html: str):
        sopa = BeautifulSoup(html, "html.parser")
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
                    "evaluacion", "buena pro", "contrato",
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

    def obtener_documentos(self, codigo_procedimiento: str):
        if self.page is None:
            return []
        try:
            html = self.page.content()
            sopa = BeautifulSoup(html, "html.parser")
            docs = []
            for a in sopa.find_all("a", href=True):
                texto = _limpiar_texto(a.get_text())
                href = urljoin(SEACE_BASE, a["href"])
                tl = _normalizar_texto(texto)
                if any(k in tl for k in ["base", "tdr", "termino", "anexo", "pdf"]):
                    if "javascript" in href.lower():
                        continue
                    docs.append({"nombre_archivo": texto or "documento.pdf", "url_documento": href})
            return docs
        except Exception as e:
            print(f"Error obteniendo documentos: {e}")
            return []

    def cerrar(self):
        self._cerrar_navegador()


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
    Reemplaza seace_client por Playwright
