# seace_sync.py
import os
import re
import time
from datetime import datetime
from pathlib import Path

import requests
from supabase import create_client

from seace_client import SeaceClient, determinar_etapa_vigente

CARPETA_DESCARGAS = Path("descargas_seace")
BUCKET_DOCUMENTOS = "documentos-seace"
TIMEOUT_DESCARGA = 60
REINTENTOS_DESCARGA = 3


def _obtener_credenciales_supabase():
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_KEY", "").strip()

    if not url or not key:
        try:
            import streamlit as st
            url = url or str(st.secrets.get("SUPABASE_URL", "")).strip()
            key = key or str(st.secrets.get("SUPABASE_KEY", "")).strip()
        except Exception:
            pass

    if not url or not key:
        raise RuntimeError(
            "Faltan SUPABASE_URL o SUPABASE_KEY en variables de entorno o en Streamlit Secrets."
        )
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
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/pdf,application/octet-stream,*/*",
    }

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
    """
    Sube el PDF descargado a Supabase Storage y devuelve la ruta interna
    (storage_path) o cadena vacía si falla.
    """
    try:
        contenido = ruta_local.read_bytes()
        storage_path = f"{codigo}/{nombre_seguro}"
        bucket = sb.storage.from_(BUCKET_DOCUMENTOS)

        try:
            bucket.upload(
                storage_path,
                contenido,
                {"content-type": "application/pdf", "upsert": "true"},
            )
        except Exception:
            bucket.update(
                storage_path,
                contenido,
                {"content-type": "application/pdf"},
            )

        return storage_path
    except Exception:
        return ""


def _guardar_documento_sin_duplicar(
    sb, codigo: str, doc: dict, descargado: bool, ruta_local: str, storage_path: str
):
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


def _registrar_alerta_sin_duplicar(sb, codigo: str, etapa: str, fecha_fin_iso: str, mensaje: str):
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
        sb.table("alertas_proveedor").insert(
            {
                "codigo_procedimiento": codigo,
                "etapa": etapa,
                "fecha_fin": fecha_fin_iso,
                "mensaje": mensaje,
                "atendida": False,
            }
        ).execute()


def sincronizar_seace(
    anio: str = None,
    entidad: str = "",
    descripcion: str = "mantenimiento rutinario caminos",
    objeto: str = "Servicio",
    descargar_documentos: bool = True,
):
    sb = obtener_supabase()
    cliente = SeaceClient()

    procesos = cliente.buscar_procesos(
        anio=anio,
        entidad=entidad,
        descripcion=descripcion,
        objeto=objeto,
        estado="Convocatoria",
        solo_convocatoria=True,
    )

    resumen = {
        "encontrados": len(procesos),
        "guardados": 0,
        "documentos_descargados": 0,
        "documentos_en_storage": 0,
        "alertas_creadas": 0,
    }

    for p in procesos:
        codigo = p["codigo_procedimiento"]

        html_detalle = ""
        if p.get("url_proceso"):
            try:
                r = cliente.sesion.get(p["url_proceso"], timeout=45)
                if r.status_code == 200:
                    html_detalle = r.text
            except Exception:
                html_detalle = ""

        cronograma = cliente.obtener_cronograma(html_detalle) if html_detalle else []
        vigente = determinar_etapa_vigente(cronograma) if cronograma else None
        etapa_actual = vigente["etapa"] if vigente else ""
        etapa_abierta = bool(vigente)

        sb.table("procesos_seace").upsert(
            {
                "codigo_procedimiento": codigo,
                "entidad": p.get("entidad", ""),
                "objeto": objeto,
                "descripcion": p.get("descripcion", ""),
                "estado": p.get("estado", "Convocatoria"),
                "version_seace": "Seace 3",
                "url_proceso": p.get("url_proceso", ""),
                "etapa_actual": etapa_actual,
                "etapa_abierta": etapa_abierta,
                "activo": True,
            },
            on_conflict="codigo_procedimiento",
        ).execute()
        resumen["guardados"] += 1

        for item in cronograma:
            sb.table("cronogramas_seace").upsert(
                {
                    "codigo_procedimiento": codigo,
                    "etapa": item["etapa"],
                    "fecha_inicio": item["fecha_inicio"].isoformat() if item["fecha_inicio"] else None,
                    "fecha_fin": item["fecha_fin"].isoformat() if item["fecha_fin"] else None,
                    "fecha_inicio_texto": item["fecha_inicio_texto"],
                    "fecha_fin_texto": item["fecha_fin_texto"],
                    "vigente": item.get("vigente", False),
                },
                on_conflict="codigo_procedimiento,etapa",
            ).execute()

        docs = cliente.obtener_documentos(html_detalle) if html_detalle else []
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

            _guardar_documento_sin_duplicar(
                sb, codigo, doc, descargado, ruta_local, storage_path
            )

        if etapa_abierta and vigente and "consulta" in vigente["etapa"].lower():
            fecha_fin_iso = vigente["fecha_fin"].isoformat() if vigente["fecha_fin"] else None
            mensaje = (
                f"Etapa abierta para {codigo}: {vigente['etapa']} "
                f"hasta {vigente['fecha_fin_texto']}"
            )
            _registrar_alerta_sin_duplicar(sb, codigo, vigente["etapa"], fecha_fin_iso, mensaje)
            resumen["alertas_creadas"] += 1

    return resumen


def obtener_pdfs_para_analisis(codigo_procedimiento: str):
    """
    Devuelve las rutas locales de los PDFs ya descargados de un procedimiento.
    Si el archivo no está localmente (porque lo descargó GitHub Actions),
    permite en el Paso 4 recuperarlo desde Supabase Storage.
    """
    sb = obtener_supabase()
    filas = (
        sb.table("documentos_seace")
        .select("ruta_local, storage_path, nombre_archivo, descargado")
        .eq("codigo_procedimiento", codigo_procedimiento)
        .eq("descargado", True)
        .execute()
        .data
        or []
    )
    return [
        {
            "ruta_local": f.get("ruta_local", ""),
            "storage_path": f.get("storage_path", ""),
            "nombre_archivo": f.get("nombre_archivo", ""),
        }
        for f in filas
    ]


if __name__ == "__main__":
    resultado = sincronizar_seace()
    print("Sincronizacion finalizada:", resultado)
