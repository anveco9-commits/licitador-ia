# seace_sync.py
import os
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import requests
from supabase import create_client

from seace_client import SeaceClient, determinar_etapa_vigente

CARPETA_DESCARGAS = Path("descargas_seace")
BUCKET_DOCUMENTOS = "documentos-seace"
TIMEOUT_DESCARGA = 60
REINTENTOS_DESCARGA = 3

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


def _normalizar_texto(valor: str) -> str:
    if not valor:
        return ""
    texto = unicodedata.normalize("NFKD", valor)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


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


def _obtener_credenciales_supabase():
    url = os.environ.get("SUPABASE_URL", "").strip().strip('"').strip("'").rstrip("/")
    key = os.environ.get("SUPABASE_KEY", "").strip().strip('"').strip("'")
    if not url or not key:
        raise RuntimeError("Faltan SUPABASE_URL o SUPABASE_KEY.")
    return url, key


def obtener_supabase():
    url, key = _obtener_credenciales_supabase()
    return create_client(url, key)


def _nombre_archivo_seguro(codigo: str, nombre_original: str) -> str:
    base = Path(nombre_original or "documento.pdf").name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    if not base.lower().endswith(".pdf"):
        base = f"{base}.pdf"
    return f"{codigo}_{base}"[:180]


def descargar_pdf_con_reintentos(url: str, ruta_destino: Path) -> bool:
    headers = {"User-Agent": "Mozilla/5.0"}
    for intento in range(1, REINTENTOS_DESCARGA + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=TIMEOUT_DESCARGA)
            if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                ruta_destino.parent.mkdir(parents=True, exist_ok=True)
                ruta_destino.write_bytes(resp.content)
                return True
        except Exception:
            pass
        if intento < REINTENTOS_DESCARGA:
            time.sleep(2 * intento)
    return False


def subir_pdf_a_storage(sb, codigo: str, ruta_local: Path, nombre_seguro: str) -> str:
    try:
        contenido = ruta_local.read_bytes()
        storage_path = f"{codigo}/{nombre_seguro}"
        bucket = sb.storage.from_(BUCKET_DOCUMENTOS)
        try:
            bucket.upload(storage_path, contenido, {"content-type": "application/pdf", "upsert": "true"})
        except Exception:
            bucket.update(storage_path, contenido, {"content-type": "application/pdf"})
        return storage_path
    except Exception:
        return ""


def _guardar_documento_sin_duplicar(sb, codigo, doc, descargado, ruta_local, storage_path):
    existentes = (
        sb.table("documentos_seace")
        .select("id")
        .eq("codigo_procedimiento", codigo)
        .eq("url_documento", doc["url_documento"])
        .limit(1)
        .execute()
        .data
        or []
    )
    payload = {
        "codigo_procedimiento": codigo,
        "tipo_documento": "PDF",
        "nombre_archivo": doc.get("nombre_archivo") or "documento.pdf",
        "url_documento": doc["url_documento"],
        "descargado": descargado,
        "ruta_local": ruta_local,
        "storage_path": storage_path,
        "fecha_descarga": datetime.now().isoformat() if descargado else None,
    }
    if existentes:
        sb.table("documentos_seace").update(payload).eq("id", existentes[0]["id"]).execute()
    else:
        sb.table("documentos_seace").insert(payload).execute()


def _registrar_alerta_sin_duplicar(sb, codigo, etapa, fecha_fin_iso, mensaje):
    existentes = (
        sb.table("alertas_proveedor")
        .select("id")
        .eq("codigo_procedimiento", codigo)
        .eq("etapa", etapa)
        .eq("atendida", False)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not existentes:
        sb.table("alertas_proveedor").insert({
            "codigo_procedimiento": codigo,
            "etapa": etapa,
            "fecha_fin": fecha_fin_iso,
            "mensaje": mensaje,
            "atendida": False,
        }).execute()


def sincronizar_seace(anio=None, entidad="", descargar_documentos=True):
    sb = obtener_supabase()
    cliente = SeaceClient(headless=True)

    resultados_unicos = {}

    try:
        for objeto in OBJETOS_VIA:
            for termino in TERMINOS_BUSQUEDA_VIA:
                try:
                    parciales = cliente.buscar_procesos(
                        anio=anio,
                        entidad=entidad,
                        descripcion=termino,
                        objeto=objeto,
                        estado="Convocatoria",
                        solo_convocatoria=True,
                    )
                    print(f"[DIAGNOSTICO] objeto={objeto} termino='{termino}' resultados={len(parciales)}")
                    for p in parciales:
                        desc = p.get("descripcion", "")
                        if not es_mantenimiento_vial(desc):
                            continue
                        codigo = p["codigo_procedimiento"]
                        if not codigo:
                            continue
                        p["objeto"] = objeto
                        if codigo not in resultados_unicos:
                            resultados_unicos[codigo] = p
                except Exception as e:
                    print(f"Advertencia en objeto='{objeto}', termino='{termino}': {e}")
                time.sleep(1)
    finally:
        cliente.cerrar()

    procesos = list(resultados_unicos.values())
    resumen = {
        "encontrados": len(procesos),
        "guardados": 0,
        "documentos_descargados": 0,
        "documentos_en_storage": 0,
        "alertas_creadas": 0,
    }

    for p in procesos:
        codigo = p["codigo_procedimiento"]
        objeto_proceso = p.get("objeto", "Servicio")
        cronograma = []
        try:
            cronograma = cliente.obtener_cronograma(codigo)
        except Exception as e:
            print(f"Error cronograma {codigo}: {e}")
        vigente = determinar_etapa_vigente(cronograma) if cronograma else None
        etapa_actual = vigente["etapa"] if vigente else ""
        etapa_abierta = bool(vigente)

        sb.table("procesos_seace").upsert({
            "codigo_procedimiento": codigo,
            "entidad": p.get("entidad", ""),
            "objeto": objeto_proceso,
            "descripcion": p.get("descripcion", ""),
            "estado": p.get("estado", "Convocatoria"),
            "version_seace": "Seace 3",
            "url_proceso": p.get("url_proceso", ""),
            "etapa_actual": etapa_actual,
            "etapa_abierta": etapa_abierta,
            "activo": True,
        }, on_conflict="codigo_procedimiento").execute()
        resumen["guardados"] += 1

        for item in cronograma:
            sb.table("cronogramas_seace").upsert({
                "codigo_procedimiento": codigo,
                "etapa": item["etapa"],
                "fecha_inicio": item["fecha_inicio"].isoformat() if item["fecha_inicio"] else None,
                "fecha_fin": item["fecha_fin"].isoformat() if item["fecha_fin"] else None,
                "fecha_inicio_texto": item["fecha_inicio_texto"],
                "fecha_fin_texto": item["fecha_fin_texto"],
                "vigente": item.get("vigente", False),
            }, on_conflict="codigo_procedimiento,etapa").execute()

        docs = []
        try:
            docs = cliente.obtener_documentos(codigo)
        except Exception as e:
            print(f"Error docs {codigo}: {e}")

        for doc in docs:
            descargado = False
            ruta_local = ""
            storage_path = ""
            if descargar_documentos and doc["url_documento"].lower().split("?")[0].endswith(".pdf"):
                nombre_seguro = _nombre_archivo_seguro(codigo, doc["nombre_archivo"])
                ruta = CARPETA_DESCARGAS / nombre_seguro
                if descargar_pdf_con_reintentos(doc["url_documento"], ruta):
                    descargado = True
                    ruta_local = str(ruta)
                    resumen["documentos_descargados"] += 1
                    storage_path = subir_pdf_a_storage(sb, codigo, ruta, nombre_seguro)
                    if storage_path:
                        resumen["documentos_en_storage"] += 1
            _guardar_documento_sin_duplicar(sb, codigo, doc, descargado, ruta_local, storage_path)

        if etapa_abierta and vigente:
            etapa_norm = vigente["etapa"].lower()
            if "consulta" in etapa_norm or "observacion" in etapa_norm:
                fecha_fin_iso = vigente["fecha_fin"].isoformat() if vigente["fecha_fin"] else None
                mensaje = f"Etapa abierta para {codigo}: {vigente['etapa']} hasta {vigente['fecha_fin_texto']}"
                _registrar_alerta_sin_duplicar(sb, codigo, vigente["etapa"], fecha_fin_iso, mensaje)
                resumen["alertas_creadas"] += 1

    return resumen


if __name__ == "__main__":
    resultado = sincronizar_seace()
    print("Sincronizacion finalizada:", resultado)
    Ajusta seace_sync para Playwringht
