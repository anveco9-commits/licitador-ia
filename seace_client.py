# seace_client.py
from datetime import datetime
from zoneinfo import ZoneInfo

try:
    from seace_mcp.tools.buscar_procesos import buscar_procesos as mcp_buscar_procesos
    from seace_mcp.tools.ficha_proceso import ficha_proceso as mcp_ficha_proceso
    from seace_mcp.tools.listar_filtros import listar_filtros as mcp_listar_filtros
except ImportError:
    print("ADVERTENCIA: seace-mcp no esta instalado. Verifica el paso de instalacion en el workflow.")
    mcp_buscar_procesos = None
    mcp_ficha_proceso = None
    mcp_listar_filtros = None

TZ_PERU = ZoneInfo("America/Lima")


def _parsear_fecha_seace(texto: str):
    if not texto:
        return None
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, fmt)
        except ValueError:
            continue
    return None


class SeaceClient:
    """
    Cliente basado en seace-mcp (no oficial). Encapsula la busqueda de procesos
    y la extraccion de cronograma.
    """

    def __init__(self, proxy_url: str = None):
        self.proxy_url = proxy_url
        self.sesion = None
        self._sesion_mcp = None

    def buscar_procesos(
        self,
        anio: str = None,
        entidad: str = "",
        descripcion: str = "mantenimiento",
        objeto: str = "Servicio",
        estado: str = "Convocatoria",
        solo_convocatoria: bool = True,
    ):
        if mcp_buscar_procesos is None:
            raise RuntimeError("seace-mcp no esta instalado.")

        anio = anio or str(datetime.now(TZ_PERU).year)

        filtros = {
            "anio": anio,
            "version": "Seace 3",
            "pagina": 1,
            "paginas": 1,
        }
        if entidad:
            filtros["entidad"] = entidad
        if descripcion:
            filtros["descripcion"] = descripcion
        if objeto:
            filtros["objeto"] = objeto

        resultado = mcp_buscar_procesos(**filtros)
        self._sesion_mcp = resultado.get("ses")

        filas = resultado.get("filas", [])

        procesos = []
        for f in filas:
            if solo_convocatoria and estado:
                estado_fila = (f.get("estado") or "").lower()
                if estado.lower() not in estado_fila:
                    continue

            procesos.append(
                {
                    "codigo_procedimiento": f.get("nro_seleccion") or f.get("nomenclatura") or "",
                    "entidad": f.get("entidad") or "",
                    "descripcion": f.get("objeto_descripcion") or "",
                    "estado": f.get("estado") or estado,
                    "url_proceso": f.get("url_ficha") or "",
                }
            )
        return procesos

    def obtener_cronograma(self, codigo_procedimiento: str):
        if mcp_ficha_proceso is None:
            raise RuntimeError("seace-mcp no esta instalado.")

        ficha = mcp_ficha_proceso(
            nro_seleccion=codigo_procedimiento,
            ses=self._sesion_mcp,
        )
        cronograma_raw = ficha.get("cronograma", [])

        cronograma = []
        for item in cronograma_raw:
            etapa = item.get("etapa") or item.get("actividad") or ""
            ini_txt = item.get("fecha_inicio") or item.get("inicio") or ""
            fin_txt = item.get("fecha_fin") or item.get("fin") or ""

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

    def obtener_documentos(self, codigo_procedimiento: str):
        if mcp_ficha_proceso is None:
            raise RuntimeError("seace-mcp no esta instalado.")

        ficha = mcp_ficha_proceso(
            nro_seleccion=codigo_procedimiento,
            ses=self._sesion_mcp,
        )
        documentos_raw = ficha.get("documentos", [])

        docs = []
        for d in documentos_raw:
            nombre = d.get("nombre") or d.get("archivo") or "documento.pdf"
            url = d.get("url") or d.get("url_descarga") or ""
            if url and "javascript" not in url.lower():
                docs.append({"nombre_archivo": nombre, "url_documento": url})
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
