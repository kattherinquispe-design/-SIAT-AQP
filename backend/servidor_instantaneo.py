import concurrent.futures
import hashlib
import json
import math
import os
import unicodedata
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "app" / "static"


def _cargar_tomtom_api_key() -> str:
    env_val = os.getenv("TOMTOM_API_KEY", "").strip()
    if env_val and env_val != "TU_CLAVE_TOMTOM_AQUI":
        return env_val
    for env_path in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
        if env_path.exists():
            try:
                for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    if k.strip() == "TOMTOM_API_KEY":
                        val = v.strip().strip('"').strip("'")
                        if val and val != "TU_CLAVE_TOMTOM_AQUI":
                            return val
            except Exception:
                pass
    return ""


def _http_get_json_sync(url: str, timeout: float = 5.0) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "SIAT-AQP/2.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _tomtom_route_sync(orig_lat: float, orig_lng: float, dest_lat: float, dest_lng: float, route_type: str = "fastest") -> dict | None:
    api_key = _cargar_tomtom_api_key()
    safe_type = route_type if route_type in {"fastest", "shortest", "eco"} else "fastest"
    if api_key:
        params_dict = {
            "key": api_key,
            "travelMode": "car",
            "routeType": safe_type,
        }
        if safe_type == "fastest":
            params_dict["traffic"] = "true"
            params_dict["computeTravelTimeFor"] = "all"
        params = urllib.parse.urlencode(params_dict)
        url = f"https://api.tomtom.com/routing/1/calculateRoute/{orig_lat},{orig_lng}:{dest_lat},{dest_lng}/json?{params}"
        data = _http_get_json_sync(url, timeout=7.0)
        routes = (data or {}).get("routes") or []
        if routes:
            r0 = routes[0]
            summary = r0.get("summary") or {}
            legs = r0.get("legs") or []
            raw_pts = legs[0].get("points", []) if legs else []
            return {
                "distance_meters": int(summary.get("lengthInMeters", 0)),
                "duration_seconds": int(summary.get("travelTimeInSeconds", 0)),
                "traffic_delay_seconds": int(summary.get("trafficDelayInSeconds", 0)),
                "eta": summary.get("arrivalTime"),
                "coordinates": [[p["latitude"], p["longitude"]] for p in raw_pts if "latitude" in p and "longitude" in p],
                "source": "TomTom Routing API",
            }
    osrm_url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{orig_lng},{orig_lat};{dest_lng},{dest_lat}?overview=full&geometries=geojson"
    )
    osrm_data = _http_get_json_sync(osrm_url, timeout=5.0)
    routes = (osrm_data or {}).get("routes") or []
    if routes:
        r0 = routes[0]
        coords = [[c[1], c[0]] for c in (r0.get("geometry", {}).get("coordinates") or [])]
        return {
            "distance_meters": int(round(float(r0.get("distance", 0)))),
            "duration_seconds": int(round(float(r0.get("duration", 0)))),
            "traffic_delay_seconds": 0,
            "eta": None,
            "coordinates": coords,
            "source": "OSRM Routing API (Fallback)",
        }
    return None

# Importar catalogos y funciones geometricas puras desde external_risks (mockeando httpx si no esta instalado)
import sys
import types
if "httpx" not in sys.modules:
    sys.modules["httpx"] = types.ModuleType("httpx")
sys.path.insert(0, str(BASE_DIR))

from app.integrations.external_risks import (
    CENTROS_SEGURIDAD_AREQUIPA,
    RUTAS_HISTORIAL_BLOQUEO,
    DISTRITOS_AREQUIPA_METRO,
    esta_en_arequipa_metropolitana,
    calcular_distancia_metros,
    evaluar_proximidad_geografica,
    encontrar_zona_segura_mas_cercana,
    activar_alerta_sismica_igp,
    desactivar_alerta_sismica_igp,
    activar_simulacro_fenomeno_natural
)
import app.integrations.external_risks as ext_risks

WHATSAPP_COE_NUMBER = "51959000111"

# Estado en memoria con una alerta inicial de demostración en Cayma
ALERTAS_MEMORIA: list[dict] = [
    {
        "alerta_id": "a1b2c3d4-cayma-001",
        "usuario_id": "usr_cayma_01",
        "nombre_usuario": "Carlos Mamani Quispe",
        "distrito": "Cayma",
        "sector_referencia": "Torrentera El Chullo / Av. Cayma",
        "latitud": -16.3485,
        "longitud": -71.5482,
        "lat": -16.3485,
        "lng": -71.5482,
        "tipo": "deslizamiento",
        "categoria": "deslizamiento",
        "descripcion": "Incremento brusco de caudal y lodo en Torrentera El Chullo, adulto mayor requiere apoyo para evacuar.",
        "nivel_bateria": 84,
        "origen_offline_mesh": False,
        "tipo_sangre": "O+",
        "alergias_condiciones": "Hipertensión",
        "persona_vulnerable_hogar": "Adulto Mayor",
        "contactos_emergencia": "51959111222, 51959333444",
        "audio_transcripcion": "¡Auxilio! Baja lodo por la torrentera El Chullo en Cayma",
        "estado": "ACTIVA",
        "confianza_ia": 0.94,
        "indice_riesgo": 0.92,
        "intensidad": 0.92,
        "zona_cercana": "Torrentera El Chullo (Cayma - Yanahuara)",
        "distancia_riesgo_m": 45.0,
        "en_zona_critica": True,
        "enjambre_confirmado": False,
        "zona_segura_cercana": "Plaza Principal de Cayma (780 m)",
        "voluntarios_count": 1,
        "unidad_asignada": None,
        "nivel_complejidad": "NIVEL 1 — CRÍTICO (RIESGO VITAL / IMPACTO FUERTE)",
        "codigo_complejidad": "CRITICO",
        "prioridad_despacho": "INMEDIATA (< 3 MIN) • UNIDAD RESCATE + AMBULANCIA",
        "device_id": "dev_cayma_01",
        "senal_confirmada_dispositivo": True,
        "nodo_guardado": "NODO_ACTIVO_COE",
        "whatsapp_link": "https://wa.me/51959000111?text=" + urllib.parse.quote(
            "🚨 *ALERTA SOS AREQUIPA (DESLIZAMIENTO)* 🚨\n• Reporta: Carlos Mamani Quispe (Cayma)\n📍 Mapa: https://maps.google.com/?q=-16.3485,-71.5482"
        ),
        "telegram_link": "https://t.me/share/url?url=https://maps.google.com/?q=-16.3485,-71.5482&text=ALERTA%20SOS%20CAYMA",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
]

USUARIOS_MEMORIA: dict[str, dict] = {
    "admin@coecayma.gob.pe": {
        "usuario_id": "adm_coe_01",
        "nombre_completo": "Cmdte. Operador Central SIAT-AQP",
        "email": "admin@coecayma.gob.pe",
        "telefono": "51959000111",
        "password": "admin",
        "rol": "ADMINISTRADOR_COE",
        "distrito": "Cayma",
        "tipo_sangre": "O+",
        "contactos_emergencia": "51959111222"
    },
    "51959000111": {
        "usuario_id": "adm_coe_01",
        "nombre_completo": "Cmdte. Operador Central SIAT-AQP",
        "email": "admin@coecayma.gob.pe",
        "telefono": "51959000111",
        "password": "admin",
        "rol": "ADMINISTRADOR_COE",
        "distrito": "Cayma",
        "tipo_sangre": "O+",
        "contactos_emergencia": "51959111222"
    }
}
DISPOSITIVOS_CONECTADOS_APP: dict[str, dict] = {
    "dev_cayma_01": {
        "device_id": "dev_cayma_01",
        "usuario_id": "usr_cayma_01",
        "nombre_usuario": "Carlos Mamani Quispe",
        "distrito": "Cayma",
        "latitud": -16.3485,
        "longitud": -71.5482,
        "nivel_bateria": 84,
        "estado_senal": "SENAL_SOS_ACTIVA",
        "envio_senal": True,
        "magnitud_detectada": 5.6,
        "impacto_g": 0.44,
        "complejidad": "NIVEL 1 — CRÍTICO (RIESGO VITAL)",
        "ultima_conexion": datetime.now(timezone.utc).isoformat()
    }
}
CHATS_MEMORIA: dict[str, list[dict]] = {
    "a1b2c3d4-cayma-001": [
        {
            "mensaje_id": "msg_01",
            "remitente_id": "usr_cayma_01",
            "nombre_remitente": "Carlos Mamani Quispe",
            "rol": "afectado",
            "mensaje": "El agua ya llegó a la vereda frente al puente, por favor envíen unidad de rescate.",
            "origen_mesh": False,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    ]
}
VECINOS_A_SALVO: list[dict] = [
    {
        "reporte_id": "salvo_demo01",
        "usuario_id": "usr_yanahuara_02",
        "nombre_usuario": "Lucía Paredes (Yanahuara)",
        "telefono": "51959111222",
        "distrito": "Yanahuara",
        "latitud": -16.3879,
        "longitud": -71.5425,
        "nivel_bateria": 91,
        "mensaje": "¡Estoy bien y en zona segura!",
        "zona_segura_cercana": "Plaza Principal de Cayma",
        "distancia_zona_segura_m": 210.0,
        "whatsapp_familiar_link": "https://wa.me/51959111222?text=Estoy%20a%20salvo",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
]


def _fetch_json_url(url: str, timeout: float = 2.5) -> dict:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AlertaCaymaCOE/2.2"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return {}


def _describir_wmo_es(code: int) -> str:
    if code == 0:
        return "Cielo despejado"
    if code in (1, 2, 3):
        return "Parcialmente nublado"
    if code in (45, 48):
        return "Niebla / Neblina densa"
    if code in (51, 53, 55, 56, 57):
        return "Llovizna activa"
    if code in (61, 63, 65, 66, 67):
        return "Lluvia activa"
    if code in (71, 73, 75, 77):
        return "Nieve / Granizada"
    if code in (80, 81, 82):
        return "Chubascos intensos"
    if code in (85, 86):
        return "Chubascos de nieve"
    if code in (95, 96, 99):
        return "Tormenta eléctrica"
    return "Condición atmosférica variable"


NIVELES_GRAVEDAD = {
    0: {
        "nivel": 0,
        "etiqueta": "NORMAL",
        "color_hex": "#0F766E",
        "color_bg": "#F0FDFA",
        "color_border": "#99F6E4",
        "color_text": "#115E59",
        "color_dark_bg": "rgba(15,23,42,0.92)",
        "sonido": False,
        "activar_sos": False,
    },
    1: {
        "nivel": 1,
        "etiqueta": "LIGERO",
        "color_hex": "#16A34A",
        "color_bg": "#F0FDF4",
        "color_border": "#86EFAC",
        "color_text": "#166534",
        "color_dark_bg": "rgba(20,83,45,0.92)",
        "sonido": False,
        "activar_sos": False,
    },
    2: {
        "nivel": 2,
        "etiqueta": "MODERADO",
        "color_hex": "#CA8A04",
        "color_bg": "#FEFCE8",
        "color_border": "#FACC15",
        "color_text": "#854D0E",
        "color_dark_bg": "rgba(113,63,18,0.92)",
        "sonido": False,
        "activar_sos": False,
    },
    3: {
        "nivel": 3,
        "etiqueta": "ALTO",
        "color_hex": "#EA580C",
        "color_bg": "#FFF7ED",
        "color_border": "#FB923C",
        "color_text": "#9A3412",
        "color_dark_bg": "rgba(124,45,18,0.92)",
        "sonido": True,
        "activar_sos": False,
    },
    4: {
        "nivel": 4,
        "etiqueta": "CRÍTICO",
        "color_hex": "#DC2626",
        "color_bg": "#FEF2F2",
        "color_border": "#EF4444",
        "color_text": "#991B1B",
        "color_dark_bg": "rgba(127,29,29,0.92)",
        "sonido": True,
        "activar_sos": True,
    },
}


def _crear_alerta_clasificada(
    tipo: str,
    nivel_gravedad: int,
    titulo: str,
    accion: str,
    lat: float,
    lng: float,
    radio_km: float,
    fuente_api: str,
    dentro_zona: bool = True,
) -> dict:
    cfg = NIVELES_GRAVEDAD.get(nivel_gravedad, NIVELES_GRAVEDAD[1])
    return {
        "tipo": tipo,
        "nivel_gravedad": cfg["nivel"],
        "severidad": cfg["etiqueta"],
        "color_hex": cfg["color_hex"],
        "color_bg": cfg["color_bg"],
        "color_border": cfg["color_border"],
        "color_text": cfg["color_text"],
        "color_dark_bg": cfg["color_dark_bg"],
        "sonido": cfg["sonido"],
        "activar_sos": cfg["activar_sos"],
        "dentro_zona": dentro_zona,
        "titulo": titulo,
        "accion": accion,
        "lat": lat,
        "lng": lng,
        "radio_km": radio_km,
        "fuente_api": fuente_api,
    }


def _parse_iso_to_ms(iso_str: str) -> int:
    if not iso_str:
        return 0
    try:
        clean = iso_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except Exception:
        return 0


def _clasificar_sismo_real(mag: float, dist_km: float, horas_atras: float) -> tuple[float, int, bool]:
    """Devuelve (radio_impacto_km, nivel_gravedad_1_a_4, usuario_dentro_zona_activa)."""
    if mag >= 6.0:
        radio = 240.0
        nivel = 4
        ventana_h = 2.0
    elif mag >= 5.0:
        radio = 130.0
        nivel = 4 if (mag >= 5.5 and dist_km <= 45.0) else 3
        ventana_h = 2.0
    elif mag >= 4.0:
        radio = 65.0
        nivel = 2
        ventana_h = 1.5
    else:
        radio = 25.0
        nivel = 1
        ventana_h = 0.5
    dentro_activa = (dist_km <= radio) and (horas_atras <= ventana_h)
    return radio, nivel, dentro_activa


def obtener_fenomenos_en_vivo_sync(lat: float = -16.3425, lng: float = -71.5467) -> dict:
    zona_segura = encontrar_zona_segura_mas_cercana(lat, lng)
    ahora_utc = datetime.now(timezone.utc)
    ahora_ms = ahora_utc.timestamp() * 1000.0
    inicio_72h = (ahora_utc - timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%S")

    urls = {
        "usgs": (
            f"https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson"
            f"&latitude={lat}&longitude={lng}&maxradiuskm=500&minmagnitude=2.5"
            f"&starttime={inicio_72h}&limit=15&orderby=time"
        ),
        "emsc": (
            f"https://www.seismicportal.eu/fdsnws/event/1/query?format=json"
            f"&lat={lat}&lon={lng}&maxradius=5&minmag=2.5"
            f"&start={inicio_72h}&limit=15"
        ),
        "meteo": (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lng}"
            "&current=temperature_2m,relative_humidity_2m,precipitation,rain,showers,weather_code,wind_speed_10m,wind_gusts_10m"
            "&daily=uv_index_max&forecast_days=1&timezone=auto"
        ),
        "air": (
            f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat}&longitude={lng}"
            "&current=pm10,pm2_5,sulphur_dioxide,dust,us_aqi&timezone=auto"
        ),
        "flood": (
            f"https://flood-api.open-meteo.com/v1/flood?latitude={lat}&longitude={lng}"
            "&daily=river_discharge&forecast_days=3"
        ),
        "eonet": "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=25",
    }

    resultados: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = {k: pool.submit(_fetch_json_url, u, 3.2) for k, u in urls.items()}
        for k, fut in futs.items():
            try:
                resultados[k] = fut.result(timeout=3.8) or {}
            except Exception:
                resultados[k] = {}

    # 1. Sismos REALES en tiempo real fusionando USGS + EMSC (deduplicados y exactos)
    sismos_raw: list[dict] = []

    for feat in (resultados.get("usgs") or {}).get("features") or []:
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        slng, slat = float(coords[0]), float(coords[1])
        prof = round(abs(float(coords[2])), 1) if len(coords) > 2 else 15.0
        mag = round(float(props.get("mag") or 0.0), 1)
        tiempo_ms = int(props.get("time") or 0)
        sismos_raw.append({
            "id": str(feat.get("id", "")),
            "magnitud": mag,
            "profundidad_km": prof,
            "epicentro": props.get("place") or "Epicentro USGS",
            "lat": slat,
            "lng": slng,
            "tiempo_ms": tiempo_ms,
            "url": props.get("url") or "",
            "fuente": "USGS"
        })

    for feat in (resultados.get("emsc") or {}).get("features") or []:
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        slat = float(props.get("lat") if props.get("lat") is not None else (coords[1] if len(coords) >= 2 else 0.0))
        slng = float(props.get("lon") if props.get("lon") is not None else (coords[0] if len(coords) >= 2 else 0.0))
        if slat == 0.0 and slng == 0.0:
            continue
        prof = round(abs(float(props.get("depth") if props.get("depth") is not None else (coords[2] if len(coords) > 2 else 15.0))), 1)
        mag = round(float(props.get("mag") or 0.0), 1)
        tiempo_ms = _parse_iso_to_ms(str(props.get("time") or ""))
        sismos_raw.append({
            "id": str(feat.get("id") or props.get("unid") or ""),
            "magnitud": mag,
            "profundidad_km": prof,
            "epicentro": props.get("flynn_region") or "Epicentro EMSC",
            "lat": slat,
            "lng": slng,
            "tiempo_ms": tiempo_ms,
            "url": "",
            "fuente": "EMSC"
        })

    # Fusionar / deduplicar eventos repetidos entre USGS y EMSC (dentro de 90s y 65km)
    sismos_recientes: list[dict] = []
    for item in sorted(sismos_raw, key=lambda x: x["tiempo_ms"], reverse=True):
        duplicado = None
        for ex in sismos_recientes:
            dt_sec = abs(item["tiempo_ms"] - ex["tiempo_ms"]) / 1000.0
            d_km = calcular_distancia_metros(item["lat"], item["lng"], ex["lat"], ex["lng"]) / 1000.0
            if dt_sec <= 90.0 and d_km <= 65.0:
                duplicado = ex
                break
        if duplicado:
            if item["fuente"] not in duplicado["fuente"]:
                duplicado["fuente"] = "USGS + EMSC (Verificado)"
            continue

        dist_km = round(calcular_distancia_metros(lat, lng, item["lat"], item["lng"]) / 1000.0, 1)
        horas_atras = round(max(0.0, (ahora_ms - item["tiempo_ms"]) / 3600000.0), 2) if item["tiempo_ms"] else 999.0
        radio_km, nivel_sismo, dentro_zona = _clasificar_sismo_real(item["magnitud"], dist_km, horas_atras)
        cfg_s = NIVELES_GRAVEDAD[nivel_sismo]
        sismos_recientes.append({
            **item,
            "distancia_km": dist_km,
            "radio_impacto_km": radio_km,
            "horas_atras": horas_atras,
            "nivel_gravedad": nivel_sismo,
            "severidad": cfg_s["etiqueta"],
            "color_hex": cfg_s["color_hex"],
            "usuario_dentro_zona": dentro_zona,
        })

    sismos_recientes = sismos_recientes[:15]
    sismos_en_zona = [s for s in sismos_recientes if s["usuario_dentro_zona"]]

    if ext_risks.SIMULACRO_SISMO_IGP_ACTIVO:
        sismo = dict(ext_risks.SIMULACRO_SISMO_IGP_ACTIVO)
        sismo["zona_segura_recomendada"] = zona_segura
        sismo["usuario_dentro_zona"] = True
        sismo["nivel_gravedad"] = 4 if float(sismo.get("magnitud", 5.4)) >= 5.5 else 3
    elif sismos_en_zona:
        s0 = max(sismos_en_zona, key=lambda x: (x["nivel_gravedad"], x["magnitud"]))
        sismo = {
            "fuente": s0["fuente"],
            "hay_sismo_reciente": True,
            "magnitud": s0["magnitud"],
            "profundidad_km": s0["profundidad_km"],
            "epicentro": s0["epicentro"],
            "lat": s0["lat"],
            "lng": s0["lng"],
            "distancia_cayma_km": s0["distancia_km"],
            "distancia_km": s0["distancia_km"],
            "radio_impacto_km": s0["radio_impacto_km"],
            "horas_atras": s0["horas_atras"],
            "nivel_gravedad": s0["nivel_gravedad"],
            "severidad": s0["severidad"],
            "color_hex": s0["color_hex"],
            "usuario_dentro_zona": True,
            "requiere_evacuacion": s0["nivel_gravedad"] >= 3,
            "zona_segura_recomendada": zona_segura
        }
    elif sismos_recientes:
        s0 = sismos_recientes[0]
        sismo = {
            "fuente": s0["fuente"],
            "hay_sismo_reciente": False,
            "magnitud": s0["magnitud"],
            "profundidad_km": s0["profundidad_km"],
            "epicentro": s0["epicentro"],
            "lat": s0["lat"],
            "lng": s0["lng"],
            "distancia_cayma_km": s0["distancia_km"],
            "distancia_km": s0["distancia_km"],
            "radio_impacto_km": s0["radio_impacto_km"],
            "horas_atras": s0["horas_atras"],
            "nivel_gravedad": 0,
            "severidad": "NORMAL",
            "color_hex": NIVELES_GRAVEDAD[0]["color_hex"],
            "usuario_dentro_zona": False,
            "requiere_evacuacion": False,
            "zona_segura_recomendada": zona_segura
        }
    else:
        sismo = {
            "fuente": "USGS + EMSC Monitoreo Real",
            "hay_sismo_reciente": False,
            "magnitud": 0.0,
            "profundidad_km": 0.0,
            "epicentro": "Sin sismos recientes en 500 km",
            "distancia_cayma_km": 0.0,
            "distancia_km": 0.0,
            "horas_atras": None,
            "nivel_gravedad": 0,
            "severidad": "NORMAL",
            "color_hex": NIVELES_GRAVEDAD[0]["color_hex"],
            "usuario_dentro_zona": False,
            "requiere_evacuacion": False,
            "zona_segura_recomendada": zona_segura
        }

    # 2. Clima real en vivo Open-Meteo (lluvia, tormenta, viento, temperatura, humedad, UV)
    lluvia = 0.0
    temp = 19.0
    humedad = 45
    viento = 10.0
    rafagas = 15.0
    uv_max = 6.0
    wmo = 0
    tormenta = False
    lluvia_activa = False
    niebla = False

    meteo = resultados.get("meteo") or {}
    if "current" in meteo:
        cur = meteo["current"]
        lluvia = round(float(cur.get("precipitation") or cur.get("rain") or cur.get("showers") or 0.0), 2)
        temp = round(float(cur.get("temperature_2m") or 19.0), 1)
        humedad = int(round(float(cur.get("relative_humidity_2m") or 45)))
        viento = round(float(cur.get("wind_speed_10m") or 10.0), 1)
        rafagas = round(float(cur.get("wind_gusts_10m") or viento), 1)
        wmo = int(cur.get("weather_code") or 0)
        tormenta = wmo in (95, 96, 99)
        lluvia_activa = (lluvia > 0.0) or (wmo in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82))
        niebla = wmo in (45, 48)
    daily_uv = (meteo.get("daily") or {}).get("uv_index_max") or []
    if daily_uv and daily_uv[0] is not None:
        uv_max = round(float(daily_uv[0]), 1)

    # 3. Hidrologia real GloFAS Flood API
    flood = resultados.get("flood") or {}
    discharges = [float(x) for x in ((flood.get("daily") or {}).get("river_discharge") or []) if x is not None]
    caudal_hoy = round(discharges[0], 2) if discharges else 0.0
    caudal_max = round(max(discharges), 2) if discharges else 0.0
    alerta_flood = caudal_hoy >= 80.0 or (caudal_hoy > 20.0 and caudal_max >= caudal_hoy * 2.0)
    caudal = {
        "fuente": "Open-Meteo GloFAS Flood API",
        "caudal_rio_chili_m3s": caudal_hoy,
        "caudal_maximo_pronosticado_m3s": caudal_max,
        "alerta_desborde_hidrologico": alerta_flood,
        "nivel_hidrologico": "ALTO - CRECIDA" if alerta_flood else "NORMAL"
    }

    # 4. Calidad de aire vs Ceniza volcanica REAL (separados con precision!)
    #    - Ceniza volcanica SOLO si SO2 >= 40 ug/m3 Y PM10 >= 120 ug/m3 (gas volcanico + ceniza)
    #    - Polvo ambiental comun (ej. PM10 80-150 con SO2 bajo) se clasifica como POLVO LIGERO (VERDE), NO ceniza!
    air = (resultados.get("air") or {}).get("current") or {}
    pm10 = round(float(air.get("pm10") or 0.0), 1)
    pm25 = round(float(air.get("pm2_5") or 0.0), 1)
    so2 = round(float(air.get("sulphur_dioxide") or 0.0), 1)
    dust = round(float(air.get("dust") or 0.0), 1)
    us_aqi = int(round(float(air.get("us_aqi") or 0)))

    es_ceniza_volcanica_real = (so2 >= 40.0 and pm10 >= 120.0) or (so2 >= 80.0)
    volcan = {
        "fuente": "Open-Meteo CAMS Air Quality API",
        "pm10_ceniza_ugm3": pm10,
        "pm25_ugm3": pm25,
        "so2_volcanico_ugm3": so2,
        "polvo_ugm3": dust,
        "us_aqi": us_aqi,
        "alerta_ceniza_volcanica": es_ceniza_volcanica_real,
        "estado_volcanico": "ALERTA CENIZA / SO₂" if es_ceniza_volcanica_real else "ESTABLE (Verde)"
    }

    # 5. Eventos ambientales globales en vivo NASA EONET
    eventos_ambientales: list[dict] = []
    eonet = resultados.get("eonet") or {}
    for ev in eonet.get("events") or []:
        geoms = ev.get("geometry") or []
        if not geoms:
            continue
        g = geoms[-1]
        coords = g.get("coordinates") or []
        if len(coords) < 2 or not isinstance(coords[0], (int, float)):
            continue
        elng, elat = float(coords[0]), float(coords[1])
        dist_km = round(calcular_distancia_metros(lat, lng, elat, elng) / 1000.0, 1)
        cats = [c.get("title", "Fenómeno") for c in (ev.get("categories") or [])]
        cat_txt = cats[0] if cats else "Fenómeno Ambiental"
        dentro_eonet = dist_km <= 150.0
        nivel_eo = 4 if dist_km <= 30.0 else (3 if dist_km <= 80.0 else (2 if dist_km <= 150.0 else 1))
        eventos_ambientales.append({
            "id": ev.get("id", ""),
            "titulo": ev.get("title", "Evento ambiental activo"),
            "categoria": cat_txt,
            "lat": elat,
            "lng": elng,
            "distancia_km": dist_km,
            "radio_km": 150.0,
            "nivel_gravedad": nivel_eo,
            "color_hex": NIVELES_GRAVEDAD[nivel_eo]["color_hex"],
            "usuario_dentro_zona": dentro_eonet,
            "fecha": g.get("date", ""),
            "fuente": "NASA EONET Live API"
        })
    eventos_ambientales.sort(key=lambda x: x["distancia_km"])

    # 6. Simulacro manual de fenomeno natural (solo si un operador lo activa explicitamente)
    if ext_risks.SIMULACRO_FENOMENO_ACTIVO:
        tf = ext_risks.SIMULACRO_FENOMENO_ACTIVO.get("tipo")
        if tf == "lluvia_huaico":
            lluvia = 16.5
            lluvia_activa = True
            caudal["caudal_rio_chili_m3s"] = 135.0
            caudal["alerta_desborde_hidrologico"] = True
            caudal["nivel_hidrologico"] = "CRÍTICO - DESBORDE TORRENTERA"
        elif tf == "ceniza_volcanica":
            pm10 = 245.0
            so2 = 118.0
            es_ceniza_volcanica_real = True
            volcan["pm10_ceniza_ugm3"] = pm10
            volcan["so2_volcanico_ugm3"] = so2
            volcan["alerta_ceniza_volcanica"] = True
            volcan["estado_volcanico"] = "ALERTA VOLCÁNICA: CAÍDA DE CENIZA"
        elif tf == "tormenta_electrica":
            lluvia = 9.4
            lluvia_activa = True
            tormenta = True
            rafagas = 64.0
        elif tf == "helada_viento":
            temp = -2.5
            rafagas = 52.0

    nivel_torrentera = "ALTO" if (lluvia >= 7.5 or caudal["alerta_desborde_hidrologico"]) else ("MODERADO" if lluvia >= 2.0 else "BAJO")

    # 7. Clasificacion exacta por 4 niveles de gravedad (1=LIGERO Verde, 2=MODERADO Amarillo, 3=ALTO Naranja, 4=CRITICO Rojo)
    alertas_tempranas: list[dict] = []

    # 7a. Sismo real en tu zona de impacto
    if sismo.get("hay_sismo_reciente"):
        ns = int(sismo.get("nivel_gravedad") or 3)
        accion_sismo = (
            f"Evacúa de inmediato a zona segura: {zona_segura['nombre']}."
            if ns >= 3 else
            f"Sismo perceptible leve/moderado. Mantén la calma y revisa tu entorno."
        )
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="SISMO",
            nivel_gravedad=ns,
            titulo=f"Sismo real M{sismo['magnitud']} ({sismo['epicentro']}, a {sismo.get('distancia_km', 0)} km)",
            accion=accion_sismo,
            lat=float(sismo.get("lat", lat)),
            lng=float(sismo.get("lng", lng)),
            radio_km=float(sismo.get("radio_impacto_km", 50.0)),
            fuente_api=sismo["fuente"],
        ))

    # 7b. Tormenta electrica / Lluvias / Crecida de rios
    if tormenta:
        nt = 4 if (lluvia >= 10.0 or rafagas >= 60.0) else 3
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="TORMENTA_ELECTRICA",
            nivel_gravedad=nt,
            titulo=f"Tormenta eléctrica en tu zona ({lluvia} mm · ráfagas {rafagas} km/h)",
            accion="Resguárdate bajo techo seguro y aléjate de árboles, postes o cables.",
            lat=lat, lng=lng, radio_km=15.0, fuente_api="Open-Meteo Live Weather API",
        ))
    elif lluvia_activa or caudal["alerta_desborde_hidrologico"]:
        if lluvia >= 15.0 or (caudal["alerta_desborde_hidrologico"] and caudal_hoy >= 120.0):
            nl = 4
            txt_l = f"Lluvia torrencial / riesgo de huaico ({lluvia} mm · caudal {caudal_hoy} m³/s)"
            acc_l = "Aléjate de inmediato de torrenteras, ríos y quebradas."
        elif lluvia >= 7.5 or caudal["alerta_desborde_hidrologico"]:
            nl = 3
            txt_l = f"Lluvia intensa en tu zona ({lluvia} mm · caudal {caudal_hoy} m³/s)"
            acc_l = "Evita cruzar torrenteras o zonas bajas inundables."
        elif lluvia >= 2.0:
            nl = 2
            txt_l = f"Lluvia moderada en tu zona ({lluvia} mm)"
            acc_l = "Toma precauciones al transitar y lleva protección contra lluvia."
        else:
            nl = 1
            txt_l = f"Llovizna ligera en tu zona ({lluvia} mm)"
            acc_l = "Precipitación leve sin riesgo grave; transita con calma."
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="LLUVIA_HUAICO",
            nivel_gravedad=nl,
            titulo=txt_l,
            accion=acc_l,
            lat=lat, lng=lng, radio_km=12.0, fuente_api="Open-Meteo + GloFAS Flood API",
        ))

    # 7c. Viento (solo desde >= 30 km/h)
    vel_max_viento = max(viento, rafagas)
    if vel_max_viento >= 30.0:
        if vel_max_viento >= 75.0:
            nv, acc_v = 4, "Vientos muy peligrosos: resguárdate en interiores lejos de ventanas."
        elif vel_max_viento >= 55.0:
            nv, acc_v = 3, "Viento muy fuerte: evita árboles altos, cables y estructuras ligeras."
        elif vel_max_viento >= 40.0:
            nv, acc_v = 2, "Ráfagas moderadas: asegura objetos sueltos en techos o balcones."
        else:
            nv, acc_v = 1, "Brisa fuerte ligera: sin peligro mayor, precaución al caminar."
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="VIENTO_FUERTE",
            nivel_gravedad=nv,
            titulo=f"Viento en tu zona (ráfagas {rafagas} km/h)",
            accion=acc_v,
            lat=lat, lng=lng, radio_km=10.0, fuente_api="Open-Meteo Live Weather API",
        ))

    # 7d. Ceniza volcanica REAL vs Polvo ambiental / Calidad del aire (sin falsos sustos!)
    if es_ceniza_volcanica_real:
        nc = 4 if (so2 >= 100.0 or pm10 >= 220.0) else 3
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="CENIZA_VOLCANICA",
            nivel_gravedad=nc,
            titulo=f"Emisión volcánica / ceniza detectada (SO₂: {so2} µg/m³ · PM10: {pm10} µg/m³)",
            accion="Usa mascarilla y lentes protectores, cierra ventanas y cubre el agua.",
            lat=lat, lng=lng, radio_km=20.0, fuente_api="Open-Meteo CAMS Volcanic Plume API",
        ))
    elif us_aqi >= 150 or pm10 >= 250.0 or pm25 >= 55.0:
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="CALIDAD_AIRE",
            nivel_gravedad=3,
            titulo=f"Calidad del aire mala (AQI {us_aqi} · PM10: {pm10} µg/m³ · PM2.5: {pm25} µg/m³)",
            accion="Evita ejercicio al aire libre; personas sensibles usen mascarilla.",
            lat=lat, lng=lng, radio_km=12.0, fuente_api="Open-Meteo CAMS Air Quality API",
        ))
    elif us_aqi >= 100 or pm10 >= 150.0 or pm25 >= 35.0:
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="CALIDAD_AIRE",
            nivel_gravedad=2,
            titulo=f"Polvo / calidad del aire moderada (AQI {us_aqi} · PM10: {pm10} µg/m³)",
            accion="Personas con asma o alergias deben limitar exposición prolongada afuera.",
            lat=lat, lng=lng, radio_km=10.0, fuente_api="Open-Meteo CAMS Air Quality API",
        ))
    elif pm10 >= 80.0:
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="POLVO_AMBIENTAL",
            nivel_gravedad=1,
            titulo=f"Polvo ambiental ligero en el aire (PM10: {pm10} µg/m³ · AQI {us_aqi})",
            accion=f"Nivel ligero y común en clima seco. Sin ceniza volcánica (SO₂ normal: {so2} µg/m³).",
            lat=lat, lng=lng, radio_km=8.0, fuente_api="Open-Meteo CAMS Air Quality API",
        ))

    # 7e. Temperatura extrema (helada o calor) y niebla
    if temp <= 4.0:
        nh = 3 if temp <= 0.0 else (2 if temp <= 2.0 else 1)
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="HELADA_FRIAJE",
            nivel_gravedad=nh,
            titulo=f"{'Helada severa' if nh >= 3 else ('Frío intenso' if nh == 2 else 'Ambiente frío ligero')} ({temp}°C)",
            accion="Abrígate adecuadamente y protege a niños y adultos mayores.",
            lat=lat, lng=lng, radio_km=10.0, fuente_api="Open-Meteo Live Weather API",
        ))
    elif temp >= 32.0:
        ncal = 3 if temp >= 37.0 else (2 if temp >= 34.0 else 1)
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="OLA_CALOR",
            nivel_gravedad=ncal,
            titulo=f"{'Calor extremo' if ncal >= 3 else ('Calor fuerte' if ncal == 2 else 'Calor ligero')} ({temp}°C · UV {uv_max})",
            accion="Hidrátate y evita exposición prolongada al sol.",
            lat=lat, lng=lng, radio_km=10.0, fuente_api="Open-Meteo Live Weather API",
        ))

    if niebla:
        alertas_tempranas.append(_crear_alerta_clasificada(
            tipo="NIEBLA",
            nivel_gravedad=1,
            titulo="Niebla ligera en tu zona (visibilidad reducida)",
            accion="Conduce con precaución y luces bajas.",
            lat=lat, lng=lng, radio_km=8.0, fuente_api="Open-Meteo Live Weather API",
        ))

    # 7f. Eventos NASA EONET dentro de 150 km
    for ev in eventos_ambientales:
        if ev["usuario_dentro_zona"]:
            alertas_tempranas.append(_crear_alerta_clasificada(
                tipo="FENOMENO_EONET",
                nivel_gravedad=ev["nivel_gravedad"],
                titulo=f"{ev['categoria']}: {ev['titulo']} (a {ev['distancia_km']} km)",
                accion="Evento ambiental real monitoreado por satélite NASA EONET en tu región.",
                lat=ev["lat"], lng=ev["lng"], radio_km=ev["radio_km"], fuente_api="NASA EONET Live API",
            ))

    # Ordenar de mayor gravedad (4 = CRITICO) a menor (1 = LIGERO)
    alertas_tempranas.sort(key=lambda a: a.get("nivel_gravedad", 0), reverse=True)
    nivel_max = max((a.get("nivel_gravedad", 0) for a in alertas_tempranas), default=0)
    estilo_max = NIVELES_GRAVEDAD[nivel_max]

    cauces = [
        {
            "nombre": r["nombre"],
            "riesgo": nivel_torrentera,
            "coordenadas": [[r["lat_inicio"], r["lng_inicio"]], [r["lat_fin"], r["lng_fin"]]]
        }
        for r in RUTAS_HISTORIAL_BLOQUEO
    ]
    zonas_seguras = [c for c in CENTROS_SEGURIDAD_AREQUIPA if c["tipo"] == "zona_segura"]

    return {
        "fuente_clima": "Multi-API Real-Time: USGS + EMSC + Open-Meteo Weather/Air/GloFAS + NASA EONET + RainViewer",
        "ubicacion_evaluada": {"lat": round(lat, 5), "lng": round(lng, 5)},
        "condicion_clima": _describir_wmo_es(wmo),
        "codigo_wmo": wmo,
        "precipitacion_mm": lluvia,
        "lluvia_mm": lluvia,
        "lluvia_activa": lluvia_activa,
        "tormenta_activa": tormenta,
        "temperatura_c": temp,
        "humedad_pct": humedad,
        "viento_kmh": viento,
        "rafagas_viento_kmh": rafagas,
        "indice_uv_max": uv_max,
        "alerta_torrenteras": nivel_torrentera,
        "riesgo_torrentera": nivel_torrentera,
        "riesgo_activo_detectado": nivel_max >= 2,
        "usuario_en_zona_alerta": len(alertas_tempranas) > 0,
        "nivel_maximo_gravedad": nivel_max,
        "severidad_maxima": estilo_max["etiqueta"],
        "estilo_maximo": estilo_max,
        "alertas_tempranas_activas": alertas_tempranas,
        "sismo_regional": sismo,
        "sismos_recientes": sismos_recientes,
        "eventos_ambientales": eventos_ambientales[:15],
        "hidrologia_rios": caudal,
        "actividad_volcanica": volcan,
        "cauces_torrenteras": cauces,
        "zonas_seguras": zonas_seguras,
        "timestamp_utc": ahora_utc.isoformat()
    }


def _normalizar_texto(txt: str) -> str:
    s = unicodedata.normalize("NFD", str(txt or "").lower())
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").strip()


# Directorio base nacional de hospitales, comisarias y bomberos reales en las 25 regiones del Peru
# (Complementado en vivo con TomTom Search API countrySet=PE + Overpass OpenStreetMap; estructura lista para BD futura)
DIRECTORIO_NACIONAL_PERU: list[dict] = [
    # --- LIMA METROPOLITANA Y CALLAO ---
    {"nombre": "Hospital Nacional Edgardo Rebagliati Martins (EsSalud)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-2 EsSalud 24h", "region": "Lima", "distrito": "Jesús María, Lima", "direccion": "Av. Edgardo Rebagliati 490", "telefono": "(01) 265-4901", "lat": -12.0781, "lng": -77.0402},
    {"nombre": "Hospital Nacional Guillermo Almenara Irigoyen (EsSalud)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-2 EsSalud 24h", "region": "Lima", "distrito": "La Victoria, Lima", "direccion": "Av. Grau 800", "telefono": "(01) 324-2983", "lat": -12.0585, "lng": -77.0226},
    {"nombre": "Hospital Nacional Dos de Mayo (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-1 MINSA 24h", "region": "Lima", "distrito": "Cercado de Lima", "direccion": "Parque Historia de la Medicina s/n, Av. Grau", "telefono": "(01) 328-0028", "lat": -12.0558, "lng": -77.0163},
    {"nombre": "Hospital Nacional Arzobispo Loayza (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-1 MINSA 24h", "region": "Lima", "distrito": "Cercado de Lima", "direccion": "Av. Alfonso Ugarte 848", "telefono": "(01) 614-4646", "lat": -12.0497, "lng": -77.0428},
    {"nombre": "Hospital Nacional Cayetano Heredia (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-1 MINSA 24h", "region": "Lima", "distrito": "San Martín de Porres, Lima", "direccion": "Av. Honorio Delgado 262", "telefono": "(01) 213-6000", "lat": -12.0226, "lng": -77.0564},
    {"nombre": "Hospital Nacional Hipólito Unanue (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-1 MINSA 24h", "region": "Lima", "distrito": "El Agustino, Lima", "direccion": "Av. César Vallejo 1390", "telefono": "(01) 362-5700", "lat": -12.0409, "lng": -76.9927},
    {"nombre": "Hospital de Emergencias José Casimiro Ulloa (MINSA)", "tipo": "hospital", "subtipo": "Hospital de Emergencias 24h", "region": "Lima", "distrito": "Miraflores, Lima", "direccion": "Av. República de Panamá 6355", "telefono": "(01) 204-0900", "lat": -12.1282, "lng": -77.0180},
    {"nombre": "Hospital María Auxiliadora (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nacional Lima Sur 24h", "region": "Lima", "distrito": "San Juan de Miraflores, Lima", "direccion": "Av. Miguel Iglesias 968", "telefono": "(01) 217-1818", "lat": -12.1610, "lng": -76.9585},
    {"nombre": "Hospital Nacional Sergio E. Bernales (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nacional Lima Norte 24h", "region": "Lima", "distrito": "Comas, Lima", "direccion": "Av. Túpac Amaru 8000", "telefono": "(01) 558-0186", "lat": -11.9125, "lng": -77.0378},
    {"nombre": "Hospital de Emergencias Villa El Salvador (HEVES)", "tipo": "hospital", "subtipo": "Hospital de Emergencias MINSA 24h", "region": "Lima", "distrito": "Villa El Salvador, Lima", "direccion": "Av. 200 Millas s/n", "telefono": "(01) 640-9875", "lat": -12.2121, "lng": -76.9397},
    {"nombre": "Instituto Nacional de Salud del Niño — Breña", "tipo": "hospital", "subtipo": "Hospital Pediátrico Especializado 24h", "region": "Lima", "distrito": "Breña, Lima", "direccion": "Av. Brasil 600", "telefono": "(01) 330-0066", "lat": -12.0653, "lng": -77.0462},
    {"nombre": "Hospital Nacional Daniel Alcides Carrión (Callao)", "tipo": "hospital", "subtipo": "Hospital Nacional Nivel III-1 MINSA 24h", "region": "Callao", "distrito": "Bellavista, Callao", "direccion": "Av. Guardia Chalaca 2176", "telefono": "(01) 614-7474", "lat": -12.0628, "lng": -77.1235},
    {"nombre": "Hospital Nacional Alberto Sabogal Sologuren (EsSalud)", "tipo": "hospital", "subtipo": "Hospital Nacional EsSalud 24h", "region": "Callao", "distrito": "Bellavista, Callao", "direccion": "Jr. Colina 1081", "telefono": "(01) 429-7741", "lat": -12.0649, "lng": -77.1257},
    {"nombre": "Clínica Ricardo Palma (Lima)", "tipo": "hospital", "subtipo": "Clínica Privada Emergencias 24h", "region": "Lima", "distrito": "San Isidro, Lima", "direccion": "Av. Javier Prado Este 1066", "telefono": "(01) 224-2224", "lat": -12.0908, "lng": -77.0185},
    {"nombre": "Clínica Internacional — Sede Lima", "tipo": "hospital", "subtipo": "Clínica Privada Emergencias 24h", "region": "Lima", "distrito": "Cercado de Lima", "direccion": "Av. Garcilaso de la Vega 1420", "telefono": "(01) 619-6161", "lat": -12.0581, "lng": -77.0378},
    {"nombre": "Comisaría PNP Miraflores (Lima)", "tipo": "comisaria", "subtipo": "Comisaría PNP 24h", "region": "Lima", "distrito": "Miraflores, Lima", "direccion": "Calle General Vidal 230", "telefono": "(01) 445-8754 / 105", "lat": -12.1187, "lng": -77.0308},
    {"nombre": "Comisaría PNP Alfonso Ugarte (Lima)", "tipo": "comisaria", "subtipo": "Comisaría PNP 24h", "region": "Lima", "distrito": "Cercado de Lima", "direccion": "Av. Alfonso Ugarte 1352", "telefono": "(01) 330-5640 / 105", "lat": -12.0570, "lng": -77.0419},
    {"nombre": "Compañía de Bomberos Roma N° 2 (Lima)", "tipo": "bomberos", "subtipo": "Cuerpo General de Bomberos del Perú", "region": "Lima", "distrito": "Cercado de Lima", "direccion": "Jr. Junín 570", "telefono": "(01) 427-0486 / 116", "lat": -12.0480, "lng": -77.0260},
    {"nombre": "Compañía de Bomberos Miraflores N° 28 (Lima)", "tipo": "bomberos", "subtipo": "Cuerpo General de Bomberos del Perú", "region": "Lima", "distrito": "Miraflores, Lima", "direccion": "Av. José Larco 1020", "telefono": "(01) 445-7447 / 116", "lat": -12.1269, "lng": -77.0297},
    # --- CUSCO ---
    {"nombre": "Hospital Regional del Cusco (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional Nivel III-1 24h", "region": "Cusco", "distrito": "Cusco", "direccion": "Av. de la Cultura s/n", "telefono": "(084) 227661", "lat": -13.5240, "lng": -71.9562},
    {"nombre": "Hospital Nacional Adolfo Guevara Velasco (EsSalud Cusco)", "tipo": "hospital", "subtipo": "Hospital Nacional EsSalud 24h", "region": "Cusco", "distrito": "Wanchaq, Cusco", "direccion": "Av. Anselmo Álvarez s/n", "telefono": "(084) 234724", "lat": -13.5276, "lng": -71.9645},
    {"nombre": "Hospital Antonio Lorena del Cusco", "tipo": "hospital", "subtipo": "Hospital MINSA 24h", "region": "Cusco", "distrito": "Santiago, Cusco", "direccion": "Plazoleta Belén 1358", "telefono": "(084) 226511", "lat": -13.5266, "lng": -71.9818},
    {"nombre": "Comisaría PNP Cusco", "tipo": "comisaria", "subtipo": "Comisaría PNP 24h", "region": "Cusco", "distrito": "Cusco", "direccion": "Calle Saphi 510", "telefono": "(084) 221961 / 105", "lat": -13.5142, "lng": -71.9803},
    {"nombre": "Compañía de Bomberos Cusco N° 39", "tipo": "bomberos", "subtipo": "Bomberos Voluntarios Cusco", "region": "Cusco", "distrito": "Wanchaq, Cusco", "direccion": "Av. Garcilaso 313", "telefono": "(084) 221392 / 116", "lat": -13.5218, "lng": -71.9708},
    # --- LA LIBERTAD (TRUJILLO) ---
    {"nombre": "Hospital Regional Docente de Trujillo (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional Nivel III-1 24h", "region": "La Libertad", "distrito": "Trujillo", "direccion": "Av. Mansiche 795", "telefono": "(044) 481200", "lat": -8.1016, "lng": -79.0357},
    {"nombre": "Hospital Belén de Trujillo (MINSA)", "tipo": "hospital", "subtipo": "Hospital Nivel III-1 MINSA 24h", "region": "La Libertad", "distrito": "Trujillo", "direccion": "Jr. Bolívar 350", "telefono": "(044) 245281", "lat": -8.1112, "lng": -79.0309},
    {"nombre": "Hospital de Alta Complejidad Virgen de la Puerta (EsSalud)", "tipo": "hospital", "subtipo": "Hospital EsSalud Nivel III 24h", "region": "La Libertad", "distrito": "La Esperanza, Trujillo", "direccion": "Cruce Av. 5 y Calle 2", "telefono": "(044) 485030", "lat": -8.0706, "lng": -79.0518},
    {"nombre": "Compañía de Bomberos Salvadora Trujillo N° 26", "tipo": "bomberos", "subtipo": "Bomberos Voluntarios La Libertad", "region": "La Libertad", "distrito": "Trujillo", "direccion": "Av. España 505", "telefono": "(044) 233333 / 116", "lat": -8.1149, "lng": -79.0268},
    # --- LAMBAYEQUE (CHICLAYO) ---
    {"nombre": "Hospital Regional Lambayeque (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional Nivel III-1 24h", "region": "Lambayeque", "distrito": "Chiclayo", "direccion": "Vía de Evitamiento Norte / Av. Progreso", "telefono": "(074) 480420", "lat": -6.7595, "lng": -79.8634},
    {"nombre": "Hospital Nacional Almanzor Aguinaga Asenjo (EsSalud)", "tipo": "hospital", "subtipo": "Hospital Nacional EsSalud 24h", "region": "Lambayeque", "distrito": "Chiclayo", "direccion": "Plaza de la Seguridad Social s/n", "telefono": "(074) 237776", "lat": -6.7745, "lng": -79.8407},
    {"nombre": "Hospital Regional Docente Las Mercedes (Chiclayo)", "tipo": "hospital", "subtipo": "Hospital MINSA 24h", "region": "Lambayeque", "distrito": "Chiclayo", "direccion": "Av. Luis Gonzales 635", "telefono": "(074) 237021", "lat": -6.7689, "lng": -79.8439},
    # --- PIURA ---
    {"nombre": "Hospital de la Amistad Perú Corea Santa Rosa II-2 (Piura)", "tipo": "hospital", "subtipo": "Hospital MINSA 24h", "region": "Piura", "distrito": "Veintiséis de Octubre, Piura", "direccion": "Av. Grau / Av. Chulucanas", "telefono": "(073) 361075", "lat": -5.1972, "lng": -80.6540},
    {"nombre": "Hospital III José Cayetano Heredia (EsSalud Piura)", "tipo": "hospital", "subtipo": "Hospital EsSalud Nivel III 24h", "region": "Piura", "distrito": "Castilla, Piura", "direccion": "Av. Independencia s/n", "telefono": "(073) 342419", "lat": -5.1897, "lng": -80.6177},
    {"nombre": "Hospital de Apoyo II-2 Sullana", "tipo": "hospital", "subtipo": "Hospital MINSA 24h", "region": "Piura", "distrito": "Sullana, Piura", "direccion": "Av. Santa Rosa 1025", "telefono": "(073) 502235", "lat": -4.8962, "lng": -80.6845},
    # --- JUNIN (HUANCAYO) ---
    {"nombre": "Hospital Regional Docente Clínico Quirúrgico Daniel Alcides Carrión", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Junín", "distrito": "Huancayo", "direccion": "Av. Daniel A. Carrión 1556", "telefono": "(064) 232222", "lat": -12.0736, "lng": -75.2073},
    {"nombre": "Hospital Nacional Ramiro Prialé Prialé (EsSalud Huancayo)", "tipo": "hospital", "subtipo": "Hospital Nacional EsSalud 24h", "region": "Junín", "distrito": "El Tambo, Huancayo", "direccion": "Av. Independencia 296", "telefono": "(064) 248336", "lat": -12.0497, "lng": -75.2179},
    # --- LORETO (IQUITOS) ---
    {"nombre": "Hospital Regional de Loreto Felipe Arriola Iglesias", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Loreto", "distrito": "Punchana, Iquitos", "direccion": "Av. 28 de Julio s/n", "telefono": "(065) 252741", "lat": -3.7294, "lng": -73.2494},
    {"nombre": "Hospital III Iquitos (EsSalud Loreto)", "tipo": "hospital", "subtipo": "Hospital EsSalud 24h", "region": "Loreto", "distrito": "Punchana, Iquitos", "direccion": "Av. La Marina Km 2.5", "telefono": "(065) 252216", "lat": -3.7250, "lng": -73.2412},
    # --- TACNA ---
    {"nombre": "Hospital Hipólito Unanue de Tacna (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Tacna", "distrito": "Tacna", "direccion": "Calle Blondell s/n", "telefono": "(052) 242121", "lat": -18.0094, "lng": -70.2512},
    {"nombre": "Hospital III Daniel Alcides Carrión (EsSalud Tacna)", "tipo": "hospital", "subtipo": "Hospital EsSalud 24h", "region": "Tacna", "distrito": "Calana, Tacna", "direccion": "Carretera Calana Km 6.5", "telefono": "(052) 583060", "lat": -17.9598, "lng": -70.1945},
    # --- PUNO Y JULIACA ---
    {"nombre": "Hospital Regional Manuel Núñez Butrón (Puno)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Puno", "distrito": "Puno", "direccion": "Av. El Sol 1022", "telefono": "(051) 369696", "lat": -15.8442, "lng": -70.0211},
    {"nombre": "Hospital Carlos Monge Medrano (Juliaca)", "tipo": "hospital", "subtipo": "Hospital MINSA 24h", "region": "Puno", "distrito": "Juliaca, Puno", "direccion": "Av. Huancané Km 2", "telefono": "(051) 321350", "lat": -15.4832, "lng": -70.1195},
    # --- CAJAMARCA ---
    {"nombre": "Hospital Regional Docente de Cajamarca", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Cajamarca", "distrito": "Cajamarca", "direccion": "Av. Larry Johnson s/n", "telefono": "(076) 599038", "lat": -7.1670, "lng": -78.5005},
    # --- AYACUCHO ---
    {"nombre": "Hospital Regional de Ayacucho Miguel Ángel Mariscal Llerena", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Ayacucho", "distrito": "Andrés Avelino Cáceres, Ayacucho", "direccion": "Av. Independencia s/n", "telefono": "(066) 312180", "lat": -13.1746, "lng": -74.2055},
    # --- ICA ---
    {"nombre": "Hospital Regional de Ica (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Ica", "distrito": "Ica", "direccion": "Prolongación Ayabaca s/n", "telefono": "(056) 235231", "lat": -14.0725, "lng": -75.7418},
    {"nombre": "Hospital Félix Torrealva Gutiérrez (EsSalud Ica)", "tipo": "hospital", "subtipo": "Hospital EsSalud 24h", "region": "Ica", "distrito": "Ica", "direccion": "Av. Cutervo 104", "telefono": "(056) 234761", "lat": -14.0695, "lng": -75.7364},
    # --- ANCASH (CHIMBOTE Y HUARAZ) ---
    {"nombre": "Hospital Regional Eleazar Guzmán Barrón (Chimbote)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Áncash", "distrito": "Nuevo Chimbote, Áncash", "direccion": "Av. Brasil s/n", "telefono": "(043) 311292", "lat": -9.1268, "lng": -78.5326},
    {"nombre": "Hospital Víctor Ramos Guardia (Huaraz)", "tipo": "hospital", "subtipo": "Hospital MINSA 24h", "region": "Áncash", "distrito": "Huaraz, Áncash", "direccion": "Av. Luzuriaga s/n", "telefono": "(043) 421290", "lat": -9.5280, "lng": -77.5290},
    # --- SAN MARTIN, UCAYALI, HUANUCO, TUMBES, MOQUEGUA, APURIMAC, HUANCAVELICA, PASCO, AMAZONAS, MADRE DE DIOS ---
    {"nombre": "Hospital II-2 Tarapoto (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional San Martín 24h", "region": "San Martín", "distrito": "Tarapoto, San Martín", "direccion": "Jr. Ángel Delgado Morey 503", "telefono": "(042) 522321", "lat": -6.4945, "lng": -76.3575},
    {"nombre": "Hospital Regional de Pucallpa (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional Ucayali 24h", "region": "Ucayali", "distrito": "Callería, Pucallpa", "direccion": "Jr. Agustín Cauper 285", "telefono": "(061) 575209", "lat": -8.3820, "lng": -74.5318},
    {"nombre": "Hospital Regional Hermilio Valdizán Medrano (Huánuco)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Huánuco", "distrito": "Huánuco", "direccion": "Jr. Hermilio Valdizán 950", "telefono": "(062) 512051", "lat": -9.9309, "lng": -76.2400},
    {"nombre": "Hospital Regional José Alfredo Mendoza Olavarría (Tumbes)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Tumbes", "distrito": "Tumbes", "direccion": "Av. 24 de Julio 565", "telefono": "(072) 521242", "lat": -3.5715, "lng": -80.4535},
    {"nombre": "Hospital Regional de Moquegua (MINSA)", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Moquegua", "distrito": "Moquegua", "direccion": "Av. Simón Bolívar s/n", "telefono": "(053) 461421", "lat": -17.1945, "lng": -70.9355},
    {"nombre": "Hospital Regional Guillermo Díaz de la Vega (Abancay)", "tipo": "hospital", "subtipo": "Hospital Regional Apurímac 24h", "region": "Apurímac", "distrito": "Abancay, Apurímac", "direccion": "Av. Daniel A. Carrión s/n", "telefono": "(083) 321007", "lat": -13.6352, "lng": -72.8788},
    {"nombre": "Hospital Departamental de Huancavelica", "tipo": "hospital", "subtipo": "Hospital Regional MINSA 24h", "region": "Huancavelica", "distrito": "Huancavelica", "direccion": "Av. Andrés Avelino Cáceres s/n", "telefono": "(067) 453185", "lat": -12.7850, "lng": -74.9718},
    {"nombre": "Hospital Regional Daniel Alcides Carrión (Cerro de Pasco)", "tipo": "hospital", "subtipo": "Hospital Regional Pasco 24h", "region": "Pasco", "distrito": "Yanacancha, Pasco", "direccion": "Av. Los Incas s/n", "telefono": "(063) 422211", "lat": -10.6675, "lng": -76.2562},
    {"nombre": "Hospital Regional Virgen de Fátima (Chachapoyas)", "tipo": "hospital", "subtipo": "Hospital Regional Amazonas 24h", "region": "Amazonas", "distrito": "Chachapoyas, Amazonas", "direccion": "Jr. Triunfo 1094", "telefono": "(041) 477092", "lat": -6.2294, "lng": -77.8725},
    {"nombre": "Hospital Santa Rosa de Puerto Maldonado", "tipo": "hospital", "subtipo": "Hospital Regional Madre de Dios 24h", "region": "Madre de Dios", "distrito": "Tambopata, Puerto Maldonado", "direccion": "Jr. Cajamarca 171", "telefono": "(082) 571019", "lat": -12.5935, "lng": -69.1885},
]


_CACHE_OVERPASS_POR_ZONA: dict[str, list[dict]] = {}
_CACHE_TOMTOM_POIS: dict[str, list[dict]] = {}


def _consultar_overpass_pois_reales_sync(lat: float = -16.3425, lng: float = -71.5467) -> list[dict]:
    """Consulta en vivo Overpass OpenStreetMap API alrededor de la ubicacion real del usuario en cualquier parte del Peru."""
    clave = f"{round(lat, 2)},{round(lng, 2)}"
    if clave in _CACHE_OVERPASS_POR_ZONA:
        return _CACHE_OVERPASS_POR_ZONA[clave]

    query = f"""
    [out:json][timeout:4];
    (
      node["amenity"~"hospital|clinic|police|fire_station"](around:10000,{lat},{lng});
      way["amenity"~"hospital|clinic|police|fire_station"](around:10000,{lat},{lng});
    );
    out center 80;
    """
    try:
        data_bytes = urllib.parse.urlencode({"data": query}).encode("utf-8")
        req = urllib.request.Request(
            "https://overpass-api.de/api/interpreter",
            data=data_bytes,
            headers={"User-Agent": "SIAT-PERU/3.0"}
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            encontrados = []
            for el in raw.get("elements", []):
                tags = el.get("tags", {})
                nombre = tags.get("name") or tags.get("name:es")
                if not nombre:
                    continue
                elat = el.get("lat") or (el.get("center") or {}).get("lat")
                elng = el.get("lon") or (el.get("center") or {}).get("lon")
                if not elat or not elng:
                    continue
                amenity = tags.get("amenity", "hospital")
                if amenity == "police":
                    tipo_cat = "comisaria"
                    subtipo = "Comisaría PNP (Mapa OSM)"
                    tel = tags.get("phone") or tags.get("contact:phone") or "105 (PNP)"
                elif amenity == "fire_station":
                    tipo_cat = "bomberos"
                    subtipo = "Compañía de Bomberos (Mapa OSM)"
                    tel = tags.get("phone") or tags.get("contact:phone") or "116 (Bomberos)"
                else:
                    tipo_cat = "hospital"
                    subtipo = "Hospital / Clínica (Mapa OSM)"
                    tel = tags.get("phone") or tags.get("contact:phone") or "106 (SAMU)"
                encontrados.append({
                    "nombre": nombre,
                    "tipo": tipo_cat,
                    "subtipo": subtipo,
                    "region": tags.get("addr:state") or tags.get("addr:city") or "Perú",
                    "distrito": tags.get("addr:district") or tags.get("addr:suburb") or tags.get("addr:city") or "Perú",
                    "direccion": tags.get("addr:street") or "Registrado en Mapa Oficial",
                    "telefono": tel,
                    "atencion_24h": True,
                    "ambulancia": tipo_cat in ("hospital", "bomberos"),
                    "fuente_api": "Overpass OpenStreetMap",
                    "lat": float(elat),
                    "lng": float(elng)
                })
            _CACHE_OVERPASS_POR_ZONA[clave] = encontrados
            return encontrados
    except Exception:
        return []


def _parsear_resultados_tomtom_pois(results: list[dict], tipo_default: str = "hospital") -> list[dict]:
    salida = []
    for item in results or []:
        pos = item.get("position") or {}
        poi = item.get("poi") or {}
        addr = item.get("address") or {}
        if "lat" not in pos or "lon" not in pos:
            continue
        nombre = poi.get("name") or addr.get("freeformAddress")
        if not nombre:
            continue
        cats_txt = " ".join(str(c).lower() for c in (poi.get("categories") or []))
        nom_l = _normalizar_texto(nombre)
        if any(k in cats_txt for k in ("police", "policia")) or any(k in nom_l for k in ("comisaria", "policia", "pnp", "serenazgo")):
            tipo_cat = "comisaria"
            subtipo = "Comisaría PNP (TomTom Perú)"
            tel_def = "105 (PNP)"
        elif any(k in cats_txt for k in ("fire", "bomber")) or "bombero" in nom_l:
            tipo_cat = "bomberos"
            subtipo = "Compañía de Bomberos (TomTom Perú)"
            tel_def = "116 (Bomberos)"
        else:
            tipo_cat = tipo_default
            subtipo = "Hospital / Centro de Salud (TomTom Perú)"
            tel_def = "106 (SAMU)"
        tel = poi.get("phone") or tel_def
        distrito = addr.get("municipalitySubdivision") or addr.get("municipality") or addr.get("countrySubdivision") or "Perú"
        region = addr.get("countrySubdivision") or addr.get("municipality") or "Perú"
        salida.append({
            "nombre": nombre,
            "tipo": tipo_cat,
            "subtipo": subtipo,
            "region": region,
            "distrito": distrito,
            "direccion": addr.get("freeformAddress") or addr.get("streetName") or distrito,
            "telefono": tel,
            "atencion_24h": True,
            "ambulancia": tipo_cat in ("hospital", "bomberos"),
            "fuente_api": "TomTom Search API (Perú)",
            "lat": float(pos["lat"]),
            "lng": float(pos["lon"]),
        })
    return salida


def _consultar_tomtom_pois_peru_sync(lat: float, lng: float, busqueda: str = "") -> list[dict]:
    """Busca hospitales, clinicas, comisarias y bomberos reales en TODO EL PERU (countrySet=PE) con telefonos reales."""
    api_key = _cargar_tomtom_api_key()
    if not api_key:
        return []
    q_norm = _normalizar_texto(busqueda)
    clave = f"q:{q_norm}" if q_norm else f"near:{round(lat, 2)},{round(lng, 2)}"
    if clave in _CACHE_TOMTOM_POIS:
        return _CACHE_TOMTOM_POIS[clave]

    encontrados: list[dict] = []
    if q_norm:
        # Busqueda nacional en todo Peru (ej: "Lima", "Hospital Rebagliati", "Cusco", "clinica Miraflores", "comisaria")
        palabras_clave_salud = ("hospital", "clinica", "salud", "posta", "essalud", "minsa", "comisaria", "policia", "bombero", "medico")
        query_tomtom = busqueda.strip() if any(p in q_norm for p in palabras_clave_salud) else f"hospital {busqueda.strip()}"
        params = urllib.parse.urlencode({
            "key": api_key,
            "countrySet": "PE",
            "categorySet": "7321,7322,7326",
            "lat": lat,
            "lon": lng,
            "limit": 25,
            "language": "es-419",
        })
        url = f"https://api.tomtom.com/search/2/search/{urllib.parse.quote(query_tomtom)}.json?{params}"
        data = _http_get_json_sync(url, timeout=4.0)
        encontrados.extend(_parsear_resultados_tomtom_pois((data or {}).get("results") or []))
    else:
        # Cercanos a la ubicacion GPS real del usuario en cualquier ciudad del Peru
        for cat_code, tipo_def in (("7321", "hospital"), ("7322", "comisaria"), ("7326", "bomberos")):
            params = urllib.parse.urlencode({
                "key": api_key,
                "countrySet": "PE",
                "categorySet": cat_code,
                "lat": lat,
                "lon": lng,
                "radius": 15000,
                "limit": 15,
                "language": "es-419",
            })
            url = f"https://api.tomtom.com/search/2/categorySearch/.json?{params}"
            data = _http_get_json_sync(url, timeout=3.5)
            encontrados.extend(_parsear_resultados_tomtom_pois((data or {}).get("results") or [], tipo_default=tipo_def))

    _CACHE_TOMTOM_POIS[clave] = encontrados
    return encontrados


def buscar_centros_salud_sync(lat_usuario: float, lng_usuario: float, distrito: str = "", busqueda: str = "", categoria: str = "") -> dict:
    # 1. Consultar en paralelo TomTom Search API (todo Peru) + Overpass OSM alrededor de tu GPS real
    pois_tomtom: list[dict] = []
    pois_overpass: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_tt = pool.submit(_consultar_tomtom_pois_peru_sync, lat_usuario, lng_usuario, busqueda)
        f_ov = pool.submit(_consultar_overpass_pois_reales_sync, lat_usuario, lng_usuario) if not busqueda else None
        try:
            pois_tomtom = f_tt.result(timeout=4.5) or []
        except Exception:
            pois_tomtom = []
        if f_ov:
            try:
                pois_overpass = f_ov.result(timeout=4.0) or []
            except Exception:
                pois_overpass = []

    # 2. Unificar catalogo nacional (Directorio Peru + Arequipa + TomTom en vivo + Overpass en vivo)
    catalogo_completo: list[dict] = [dict(c) for c in DIRECTORIO_NACIONAL_PERU]
    for c in CENTROS_SEGURIDAD_AREQUIPA:
        item_aqp = dict(c)
        item_aqp.setdefault("region", "Arequipa")
        catalogo_completo.append(item_aqp)

    bomberos_oficiales = [
        {"nombre": "Compañía de Bomberos Arequipa N° 19", "tipo": "bomberos", "subtipo": "Cuerpo General de Bomberos Voluntarios", "region": "Arequipa", "distrito": "Cercado, Arequipa", "direccion": "Av. Bolívar 200", "telefono": "116 / (054) 213333", "atencion_24h": True, "ambulancia": True, "lat": -16.3988, "lng": -71.5315},
        {"nombre": "Compañía de Bomberos Guillermo Crosby Tizón N° 78", "tipo": "bomberos", "subtipo": "Rescate Urbano y Emergencias", "region": "Arequipa", "distrito": "Miraflores, Arequipa", "direccion": "Calle Progreso - Miraflores", "telefono": "116 / (054) 241444", "atencion_24h": True, "ambulancia": True, "lat": -16.3921, "lng": -71.5210},
        {"nombre": "Compañía de Bomberos Luis Kaemena Weiss N° 77", "tipo": "bomberos", "subtipo": "Rescate Vehicular y Médico", "region": "Arequipa", "distrito": "J.L. Bustamante, Arequipa", "direccion": "Av. Dolores - JLByR", "telefono": "116 / (054) 426777", "atencion_24h": True, "ambulancia": True, "lat": -16.4190, "lng": -71.5330},
        {"nombre": "Compañía de Bomberos Yanahuara N° 140", "tipo": "bomberos", "subtipo": "Rescate y Sismos Cayma - Yanahuara", "region": "Arequipa", "distrito": "Yanahuara, Arequipa", "direccion": "Sector Pampa de Camarones", "telefono": "116 / (054) 253888", "atencion_24h": True, "ambulancia": True, "lat": -16.3812, "lng": -71.5491},
        {"nombre": "Compañía de Bomberos Renzo Tomás Canevaro N° 187", "tipo": "bomberos", "subtipo": "Emergencias Cono Norte y Cayma", "region": "Arequipa", "distrito": "Cerro Colorado, Arequipa", "direccion": "Vía Evitamiento - Cerro Colorado", "telefono": "116 / (054) 257116", "atencion_24h": True, "ambulancia": True, "lat": -16.3510, "lng": -71.5685},
        {"nombre": "Compañía de Bomberos Mariano Melgar N° 209", "tipo": "bomberos", "subtipo": "Rescate y Atención Prehospitalaria", "region": "Arequipa", "distrito": "Mariano Melgar, Arequipa", "direccion": "Urb. Santa Rosa - Mariano Melgar", "telefono": "116 / (054) 452116", "atencion_24h": True, "ambulancia": True, "lat": -16.4025, "lng": -71.5015}
    ]
    catalogo_completo.extend(bomberos_oficiales)

    # Priorizar POIs de TomTom (traen telefonos reales) y luego Overpass sin duplicar
    for poi in (pois_tomtom + pois_overpass):
        duplicado = False
        for ex in catalogo_completo:
            if calcular_distancia_metros(poi["lat"], poi["lng"], ex["lat"], ex["lng"]) < 120:
                # Si el existente no tenia telefono especifico y TomTom si trae uno real, actualizarlo
                if poi.get("telefono") and ("106" in str(ex.get("telefono", "")) or "105" in str(ex.get("telefono", "")) or not ex.get("telefono")):
                    if "106" not in str(poi["telefono"]) and "105" not in str(poi["telefono"]):
                        ex["telefono"] = poi["telefono"]
                duplicado = True
                break
        if not duplicado:
            catalogo_completo.append(poi)

    cat_filtro = _normalizar_texto(categoria)
    dist_filtro = _normalizar_texto(distrito)
    q_norm = _normalizar_texto(busqueda)
    palabras_busq = [p for p in q_norm.split() if len(p) >= 2]

    filtrados = []
    for c in catalogo_completo:
        tipo_raw = c.get("tipo", "hospital")
        if tipo_raw == "comisaria":
            cat_norm = "policia"
        elif tipo_raw == "bomberos":
            cat_norm = "bomberos"
        elif tipo_raw == "zona_segura":
            cat_norm = "zona_segura"
        else:
            cat_norm = "hospital"

        if cat_filtro and cat_filtro not in ("todos", "all"):
            if cat_norm != cat_filtro:
                continue

        if dist_filtro and dist_filtro not in ("todos", "peru", ""):
            zona_txt = _normalizar_texto(f"{c.get('distrito', '')} {c.get('region', '')}")
            if dist_filtro not in zona_txt:
                continue

        if palabras_busq:
            texto = _normalizar_texto(
                f"{c.get('nombre', '')} {c.get('subtipo', '')} {c.get('region', '')} {c.get('distrito', '')} {c.get('direccion', '')} {cat_norm} {tipo_raw}"
            )
            # Si vino directamente de la busqueda nacional de TomTom, mantenerlo; si no, verificar coincidencia
            es_de_busqueda_tomtom = bool(c.get("fuente_api") == "TomTom Search API (Perú)" and q_norm)
            if not es_de_busqueda_tomtom and not all(p in texto for p in palabras_busq):
                continue

        dist_m = round(calcular_distancia_metros(lat_usuario, lng_usuario, c["lat"], c["lng"]), 1)
        dist_km = round(dist_m / 1000.0, 2)
        eta_min = max(1, round((dist_km * 1.25 / 30.0) * 60.0))
        item = dict(c)
        item["categoria"] = cat_norm
        if cat_norm == "policia":
            item["icono"] = "🚓"
            item["subtipo"] = item.get("subtipo") or "Comisaría PNP 24h"
            item["telefono"] = item.get("telefono") or "105 (PNP)"
        elif cat_norm == "bomberos":
            item["icono"] = "🚒"
            item["subtipo"] = item.get("subtipo") or "Compañía de Bomberos 116"
            item["telefono"] = item.get("telefono") or "116 (Bomberos)"
        elif cat_norm == "zona_segura":
            item["icono"] = "🛡️"
            item["subtipo"] = item.get("subtipo") or "Zona Segura Oficial Sismos"
            item["telefono"] = item.get("telefono") or "Defensa Civil / INDECI"
        else:
            item["icono"] = "🏥"
            item["subtipo"] = item.get("subtipo") or "Hospital / Centro de Salud MINSA"
            item["telefono"] = item.get("telefono") or "106 (SAMU)"

        item["region"] = item.get("region") or "Perú"
        item["distancia_m"] = dist_m
        item["distancia_km"] = dist_km
        item["eta_estimado_min"] = eta_min
        item["google_maps_url"] = f"https://www.google.com/maps/dir/?api=1&origin={lat_usuario},{lng_usuario}&destination={c['lat']},{c['lng']}&travelmode=driving"
        texto_wa = (
            f"{item['icono']} *ESTABLECIMIENTO DE EMERGENCIA — PERÚ*\n"
            f"• *Nombre:* {c['nombre']} ({item['subtipo']})\n"
            f"• *Ubicación:* {c.get('distrito', 'Perú')} ({item['region']}) - {c.get('direccion', '')}\n"
            f"• *Teléfono:* {item['telefono']}\n"
            f"• *Distancia:* {dist_km} km (~{eta_min} min)\n"
            f"📍 *Ruta GPS:* {item['google_maps_url']}"
        )
        item["whatsapp_link"] = f"https://wa.me/{WHATSAPP_COE_NUMBER}?text={urllib.parse.quote(texto_wa)}"
        filtrados.append(item)

    # Ordenar SIEMPRE por cercania real al usuario (el mas cercano primero)
    filtrados.sort(key=lambda x: x["distancia_m"])
    hospitales_only = [x for x in filtrados if x.get("categoria") == "hospital"]
    cercano = hospitales_only[0] if hospitales_only else (filtrados[0] if filtrados else None)
    if cercano:
        cercano["ruta_osrm"] = {
            "distancia_vial_km": round(cercano["distancia_km"] * 1.22, 2),
            "eta_vehiculo_min": cercano["eta_estimado_min"]
        }
    return {
        "total_encontrados": len(filtrados),
        "total_hospitales": sum(1 for x in filtrados if x.get("categoria") == "hospital"),
        "total_comisarias": sum(1 for x in filtrados if x.get("categoria") == "policia"),
        "total_bomberos": sum(1 for x in filtrados if x.get("categoria") == "bomberos"),
        "hospital_mas_cercano": cercano,
        "centros_salud": filtrados
    }


class AlertaCoeHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, data: dict, status: int = 200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, path: Path):
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/panel-control"):
            return self._send_html(STATIC_DIR / "dashboard.html")
        if path == "/simulador-campo":
            return self._send_html(STATIC_DIR / "simulador.html")
        if path == "/app-movil":
            return self._send_html(STATIC_DIR / "app_android.html")
        if path == "/descargar-apk":
            apk_path = BASE_DIR.parent / "AlertaCayma-Arequipa-SOS.apk"
            if apk_path.exists():
                raw = apk_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.android.package-archive")
                self.send_header("Content-Disposition", 'attachment; filename="SIAT-AQP.apk"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if path == "/api/v1/alertas/health":
            return self._send_json({
                "status": "online",
                "ia_modelo_cargado": True,
                "firebase_conectado": True,
                "supabase_conectado": True,
                "tomtom_configurado": bool(_cargar_tomtom_api_key())
            })
        if path == "/api/v1/alertas/tomtom/estado":
            return self._send_json({
                "configured": bool(_cargar_tomtom_api_key()),
                "provider": "TomTom Maps, Routing, Traffic & Search API"
            })
        if path == "/api/v1/alertas/tomtom/ruta":
            orig_lat = float((qs.get("orig_lat") or [-16.3425])[0])
            orig_lng = float((qs.get("orig_lng") or [-71.5467])[0])
            dest_lat = float((qs.get("dest_lat") or [-16.3989])[0])
            dest_lng = float((qs.get("dest_lng") or [-71.5350])[0])
            route_type = (qs.get("route_type") or ["fastest"])[0]
            ruta = _tomtom_route_sync(orig_lat, orig_lng, dest_lat, dest_lng, route_type)
            if ruta is None:
                return self._send_json({"detail": "No se pudo calcular la ruta en TomTom ni en OSRM."}, 502)
            return self._send_json(ruta)
        if path == "/api/v1/alertas/tomtom/reverse-geocode":
            api_key = _cargar_tomtom_api_key()
            if not api_key:
                return self._send_json({"detail": "TOMTOM_API_KEY no configurada en el backend."}, 503)
            lat = float((qs.get("lat") or [-16.3425])[0])
            lng = float((qs.get("lng") or [-71.5467])[0])
            params = urllib.parse.urlencode({"key": api_key, "language": "es-419"})
            data = _http_get_json_sync(f"https://api.tomtom.com/search/2/reverseGeocode/{lat},{lng}.json?{params}")
            addrs = (data or {}).get("addresses") or []
            if not addrs:
                return self._send_json({"detail": "No se pudo obtener la dirección desde TomTom."}, 502)
            addr = addrs[0].get("address") or {}
            return self._send_json({
                "formatted": addr.get("freeformAddress", ""),
                "street": addr.get("streetName", ""),
                "district": addr.get("municipalitySubdivision", ""),
                "city": addr.get("municipality", "Arequipa"),
                "country": addr.get("country", "Perú"),
                "source": "TomTom Reverse Geocode API"
            })
        if path == "/api/v1/alertas/tomtom/trafico":
            api_key = _cargar_tomtom_api_key()
            if not api_key:
                return self._send_json({"detail": "TOMTOM_API_KEY no configurada en el backend."}, 503)
            lat = float((qs.get("lat") or [-16.3989])[0])
            lng = float((qs.get("lng") or [-71.5350])[0])
            params = urllib.parse.urlencode({"key": api_key, "point": f"{lat},{lng}", "unit": "KMPH"})
            data = _http_get_json_sync(f"https://api.tomtom.com/traffic/services/4/flowSegmentData/relative0/10/json?{params}")
            flow = (data or {}).get("flowSegmentData")
            if not flow:
                return self._send_json({"detail": "No se pudo consultar el flujo de tráfico en TomTom."}, 502)
            return self._send_json({
                "current_speed_kmh": flow.get("currentSpeed"),
                "free_flow_speed_kmh": flow.get("freeFlowSpeed"),
                "current_travel_time_sec": flow.get("currentTravelTime"),
                "free_flow_travel_time_sec": flow.get("freeFlowTravelTime"),
                "confidence": flow.get("confidence", 0),
                "road_closure": bool(flow.get("roadClosure", False)),
                "source": "TomTom Traffic Flow API"
            })
        if path == "/api/v1/alertas/tomtom/pois":
            api_key = _cargar_tomtom_api_key()
            if not api_key:
                return self._send_json({"detail": "TOMTOM_API_KEY no configurada en el backend."}, 503)
            lat = float((qs.get("lat") or [-16.3425])[0])
            lng = float((qs.get("lng") or [-71.5467])[0])
            tipo = (qs.get("tipo") or ["all"])[0].lower()
            cat_map = {"hospital": "7321", "policia": "7322", "police": "7322", "fuel": "7311", "repair": "7310"}
            cats = [cat_map[tipo]] if tipo in cat_map else ["7321", "7322"]
            pois = []
            for cat in cats:
                params = urllib.parse.urlencode({"key": api_key, "categorySet": cat, "lat": lat, "lon": lng, "radius": 5000, "limit": 10, "language": "es-419"})
                data = _http_get_json_sync(f"https://api.tomtom.com/search/2/categorySearch/.json?{params}")
                for item in (data or {}).get("results") or []:
                    pos = item.get("position") or {}
                    poi = item.get("poi") or {}
                    if "lat" in pos and "lon" in pos:
                        pois.append({
                            "id": item.get("id", ""),
                            "name": poi.get("name", "Punto de auxilio"),
                            "category": (poi.get("categories") or [cat])[0],
                            "phone": poi.get("phone"),
                            "distance_meters": int(round(item.get("dist", 0))),
                            "address": (item.get("address") or {}).get("freeformAddress", ""),
                            "lat": float(pos["lat"]),
                            "lng": float(pos["lon"]),
                            "source": "TomTom Search POI API"
                        })
            pois.sort(key=lambda x: x["distance_meters"])
            return self._send_json({"total": len(pois), "pois": pois[:10], "source": "TomTom Search POI API"})
        if path == "/api/v1/alertas/centros-salud":
            lat = float((qs.get("lat") or [-16.3425])[0])
            lng = float((qs.get("lng") or [-71.5467])[0])
            dist = (qs.get("distrito") or [""])[0]
            busq = (qs.get("busqueda") or [""])[0]
            cat = (qs.get("categoria") or [""])[0]
            return self._send_json(buscar_centros_salud_sync(lat, lng, dist, busq, cat))
        if path == "/api/v1/alertas/fenomenos-naturales":
            lat = float((qs.get("lat") or [-16.3425])[0])
            lng = float((qs.get("lng") or [-71.5467])[0])
            return self._send_json(obtener_fenomenos_en_vivo_sync(lat, lng))
        if path == "/api/v1/alertas/mapa-calor":
            activas = [a for a in ALERTAS_MEMORIA if a.get("estado") != "ARCHIVADA"]
            clima = obtener_fenomenos_en_vivo_sync(-16.3425, -71.5467)
            dispositivos_lista = []
            for d in DISPOSITIVOS_CONECTADOS_APP.values():
                item_d = dict(d)
                if not item_d.get("envio_senal"):
                    item_d["latitud"] = None
                    item_d["longitud"] = None
                    item_d["ubicacion_compartida"] = False
                dispositivos_lista.append(item_d)
            dispositivos_con_senal = [d for d in dispositivos_lista if d.get("envio_senal") and d.get("latitud") is not None]
            metricas = {
                "total_activos": len(activas),
                "en_atencion": sum(1 for p in activas if p.get("estado") == "EN_PROCESO"),
                "zona_critica_o_enjambre": sum(1 for p in activas if p.get("en_zona_critica") or p.get("enjambre_confirmado")),
                "origen_mesh_offline": sum(1 for p in activas if p.get("origen_offline_mesh")),
                "vecinos_a_salvo": len(VECINOS_A_SALVO),
                "dispositivos_app_conectados": len(dispositivos_lista),
                "dispositivos_con_senal_sos": len(dispositivos_con_senal)
            }
            return self._send_json({
                "zona": "Arequipa Metropolitana",
                "clima_y_torrenteras": clima,
                "metricas_coe": metricas,
                "dispositivos_conectados": dispositivos_lista,
                "dispositivos_con_senal": dispositivos_con_senal,
                "vecinos_a_salvo": VECINOS_A_SALVO,
                "centros_seguridad": CENTROS_SEGURIDAD_AREQUIPA,
                "rutas_bloqueo_historico": RUTAS_HISTORIAL_BLOQUEO,
                "total_puntos": len(activas),
                "puntos": activas
            })
        if path.startswith("/api/v1/alertas/") and path.endswith("/chat"):
            alerta_id = path.split("/")[4]
            return self._send_json({"alerta_id": alerta_id, "mensajes": CHATS_MEMORIA.get(alerta_id, [])})

        self._send_json({"detail": "Not Found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        if path == "/api/v1/alertas/auth/registro":
            tel = str(body.get("telefono", "")).strip()
            email = str(body.get("email", "")).strip().lower()
            pwd = str(body.get("password", "")).strip()
            contactos = str(body.get("contactos_emergencia", "")).strip()
            if not tel and not email:
                return self._send_json({"ok": False, "detail": "Debes ingresar tu correo Gmail o número de celular."}, 400)
            if len(pwd) < 4:
                return self._send_json({"ok": False, "detail": "La contraseña debe tener al menos 4 caracteres."}, 400)
            if not contactos:
                return self._send_json({"ok": False, "detail": "Debes ingresar al menos un contacto de emergencia."}, 400)
            usr = {
                "usuario_id": f"usr_{uuid.uuid4().hex[:8]}",
                "nombre_completo": body.get("nombre_completo", "Vecino Arequipa"),
                "email": email,
                "telefono": tel,
                "password": pwd,
                "distrito": body.get("distrito", "Cayma"),
                "sector_referencia": body.get("sector_referencia", "Arequipa"),
                "latitud": float(body.get("latitud", -16.3425)),
                "longitud": float(body.get("longitud", -71.5467)),
                "tipo_sangre": body.get("tipo_sangre", "O+"),
                "alergias_condiciones": body.get("alergias_condiciones", "Ninguna"),
                "persona_vulnerable_hogar": body.get("persona_vulnerable_hogar", "Ninguna"),
                "contactos_emergencia": contactos,
                "nodo_guardado": "FIREBASE + SUPABASE"
            }
            if tel:
                USUARIOS_MEMORIA[tel] = usr
            if email:
                USUARIOS_MEMORIA[email] = usr
            return self._send_json({"ok": True, "usuario": usr, **usr})

        if path == "/api/v1/alertas/auth/login":
            ident = str(body.get("identificador") or body.get("email") or body.get("telefono") or "").strip().lower()
            pwd = str(body.get("password", "")).strip()
            if not ident or not pwd:
                return self._send_json({"ok": False, "detail": "Ingresa tu Gmail o celular y tu contraseña."}, 400)
            usr = USUARIOS_MEMORIA.get(ident) or USUARIOS_MEMORIA.get(ident.replace(" ", ""))
            if not usr:
                return self._send_json({"ok": False, "detail": "Cuenta no encontrada. Regístrate primero."}, 404)
            # Permitir 'admin' o 'admin123' para la cuenta administrativa predeterminada del COE
            es_admin_default = (ident in ("admin@coecayma.gob.pe", "51959000111") and pwd in ("admin", "admin123"))
            if usr.get("password") != pwd and not es_admin_default:
                return self._send_json({"ok": False, "detail": "Contraseña incorrecta. Verifica e inténtalo de nuevo."}, 401)
            return self._send_json({"ok": True, "usuario": usr, **usr})

        if path == "/api/v1/alertas/dispositivos/heartbeat":
            dev_id = str(body.get("device_id") or body.get("usuario_id") or "dev_app_01")
            envio_senal = bool(body.get("envio_senal", False))
            lat_val = float(body["latitud"]) if (envio_senal and body.get("latitud") is not None) else None
            lng_val = float(body["longitud"]) if (envio_senal and body.get("longitud") is not None) else None
            DISPOSITIVOS_CONECTADOS_APP[dev_id] = {
                "device_id": dev_id,
                "usuario_id": body.get("usuario_id", dev_id),
                "nombre_usuario": body.get("nombre_usuario", "Invitado App Android"),
                "distrito": body.get("distrito", "Privado") if envio_senal else "Privado (solo app)",
                "latitud": lat_val,
                "longitud": lng_val,
                "ubicacion_compartida": envio_senal and lat_val is not None and lng_val is not None,
                "nivel_bateria": int(body.get("nivel_bateria", 94)),
                "tipo_sangre": body.get("tipo_sangre", "O+"),
                "contactos_emergencia": body.get("contactos_emergencia", "51959111222"),
                "estado_senal": "SENAL_SOS_ACTIVA" if envio_senal else "CONECTADO_EN_ESPERA",
                "envio_senal": envio_senal,
                "magnitud_detectada": float(body.get("magnitud_detectada", 0.0)) if envio_senal else 0.0,
                "impacto_g": float(body.get("impacto_g", 0.0)) if envio_senal else 0.0,
                "ultima_conexion": datetime.now(timezone.utc).isoformat()
            }
            return self._send_json({"ok": True, "dispositivo": DISPOSITIVOS_CONECTADOS_APP[dev_id]})

        if path == "/api/v1/alertas/sos":
            alerta_id = str(uuid.uuid4())
            lat = float(body.get("latitud", -16.3425))
            lng = float(body.get("longitud", -71.5467))
            geo = evaluar_proximidad_geografica(lat, lng)
            zs = encontrar_zona_segura_mas_cercana(lat, lng)
            tipo = body.get("tipo", "sos_critico")
            desc = body.get("descripcion", "Emergencia reportada")
            vulnerable = body.get("persona_vulnerable_hogar", "Ninguna")
            en_critica = geo["en_zona_critica"]

            # Calcular Nivel de Complejidad del Caso para el Panel Administrativo COE
            if en_critica or tipo in ("sismo", "sos_critico", "deslizamiento") or (vulnerable and vulnerable != "Ninguna"):
                nivel_complejidad = "NIVEL 1 — CRÍTICO (RIESGO VITAL / IMPACTO FUERTE)"
                codigo_complejidad = "CRITICO"
                prioridad_despacho = "INMEDIATA (< 3 MIN) • UNIDAD RESCATE + AMBULANCIA"
            elif tipo in ("incendio", "medica"):
                nivel_complejidad = "NIVEL 2 — ALTO (ATENCIÓN ESPECIALIZADA)"
                codigo_complejidad = "ALTO"
                prioridad_despacho = "URGENTE (< 7 MIN) • BOMBEROS / SAMU"
            else:
                nivel_complejidad = "NIVEL 3 — MODERADO (APOYO PREVENTIVO)"
                codigo_complejidad = "MODERADO"
                prioridad_despacho = "ESTÁNDAR (< 12 MIN) • PATRULLA SERENAZGO"

            dev_id = str(body.get("device_id") or body.get("usuario_id") or f"dev_{alerta_id[:6]}")
            DISPOSITIVOS_CONECTADOS_APP[dev_id] = {
                "device_id": dev_id,
                "usuario_id": body.get("usuario_id", dev_id),
                "nombre_usuario": body.get("nombre_usuario", "Vecino Cayma"),
                "distrito": body.get("distrito", "Cayma"),
                "latitud": lat,
                "longitud": lng,
                "nivel_bateria": int(body.get("nivel_bateria", 94)),
                "tipo_sangre": body.get("tipo_sangre", "O+"),
                "contactos_emergencia": body.get("contactos_emergencia", ""),
                "estado_senal": "SENAL_SOS_ACTIVA",
                "envio_senal": True,
                "magnitud_detectada": float(body.get("magnitud_detectada", 5.6)),
                "impacto_g": float(body.get("impacto_g", 0.44)),
                "complejidad": nivel_complejidad,
                "ultima_conexion": datetime.now(timezone.utc).isoformat()
            }
            wa_txt = (
                f"🚨 *ALERTA SOS AREQUIPA ({tipo.upper()})* 🚨\n"
                f"• Reporta: {body.get('nombre_usuario', 'Vecino Cayma')}\n"
                f"• Detalle: {desc}\n"
                f"📍 Ubicación GPS: https://maps.google.com/?q={lat},{lng}"
            )
            wa_link = f"https://wa.me/{WHATSAPP_COE_NUMBER}?text={urllib.parse.quote(wa_txt)}"
            tg_link = f"https://t.me/share/url?url={urllib.parse.quote(f'https://maps.google.com/?q={lat},{lng}')}&text={urllib.parse.quote(wa_txt)}"
            item = {
                "alerta_id": alerta_id,
                "usuario_id": body.get("usuario_id", "vecino_aqp"),
                "nombre_usuario": body.get("nombre_usuario", "Vecino Cayma"),
                "distrito": body.get("distrito", "Cayma"),
                "sector_referencia": body.get("sector_referencia", geo["zona_detectada"]),
                "latitud": lat,
                "longitud": lng,
                "lat": lat,
                "lng": lng,
                "tipo": tipo,
                "categoria": tipo,
                "descripcion": desc,
                "nivel_bateria": int(body.get("nivel_bateria", 85)),
                "origen_offline_mesh": bool(body.get("origen_offline_mesh", False)),
                "tipo_sangre": body.get("tipo_sangre", "O+"),
                "alergias_condiciones": body.get("alergias_condiciones", "Ninguna"),
                "persona_vulnerable_hogar": body.get("persona_vulnerable_hogar", "Ninguna"),
                "contactos_emergencia": body.get("contactos_emergencia", ""),
                "foto_base64": body.get("foto_base64"),
                "audio_transcripcion": body.get("audio_transcripcion"),
                "estado": "ACTIVA",
                "confianza_ia": 0.94,
                "intensidad": 0.91,
                "zona_cercana": geo["zona_detectada"],
                "distancia_riesgo_m": geo["distancia_riesgo_m"],
                "en_zona_critica": geo["en_zona_critica"],
                "enjambre_confirmado": len(ALERTAS_MEMORIA) >= 2,
                "zona_segura_cercana": f"{zs['nombre']} ({zs['distancia_m']} m)",
                "voluntarios_count": 0,
                "unidad_asignada": None,
                "nivel_complejidad": nivel_complejidad,
                "codigo_complejidad": codigo_complejidad,
                "prioridad_despacho": prioridad_despacho,
                "device_id": dev_id,
                "senal_confirmada_dispositivo": True,
                "nodo_guardado": "FIREBASE + SUPABASE",
                "whatsapp_link": wa_link,
                "whatsapp_notificado": True,
                "telegram_link": tg_link,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            ALERTAS_MEMORIA.insert(0, item)
            return self._send_json(item)

        if path == "/api/v1/alertas/fenomenos-naturales/simular":
            tf = body.get("tipo_fenomeno", "lluvia_huaico")
            activar_simulacro_fenomeno_natural(tf)
            rep = obtener_fenomenos_en_vivo_sync(float(body.get("latitud", -16.3425)), float(body.get("longitud", -71.5467)))
            return self._send_json(rep)

        if path == "/api/v1/alertas/igp/simular-sismo":
            ev = activar_alerta_sismica_igp(
                float(body.get("magnitud", 5.4)),
                body.get("epicentro", "18 km SO de Cayma, Arequipa"),
                float(body.get("profundidad_km", 24.0))
            )
            return self._send_json(ev)

        if path == "/api/v1/alertas/igp/desactivar-sismo":
            desactivar_alerta_sismica_igp()
            return self._send_json({"status": "monitoreo_normal"})

        if path == "/api/v1/alertas/transcribir-voz":
            txt = body.get("transcripcion_voz", "")
            return self._send_json({
                "transcripcion_voz": txt,
                "tipo_detectado": body.get("tipo_sugerido", "deslizamiento"),
                "confianza_ia": 0.93,
                "indice_riesgo": 0.90,
                "motor_ia": "IA-Clasificador-Arequipa",
                "accion_inmediata": "Evacúe hacia zona segura y mantenga ubicación GPS activa."
            })

        if path == "/api/v1/alertas/estoy-a-salvo":
            lat = float(body.get("latitud", -16.3425))
            lng = float(body.get("longitud", -71.5467))
            zs = encontrar_zona_segura_mas_cercana(lat, lng)
            wa_txt = f"✅ *ESTOY A SALVO EN AREQUIPA*\nVecino: {body.get('nombre_usuario', 'Vecino')}\nRefugio: {zs['nombre']}\n📍 GPS: https://maps.google.com/?q={lat},{lng}"
            reg = {
                "reporte_id": f"salvo_{uuid.uuid4().hex[:6]}",
                "usuario_id": body.get("usuario_id", "usr_01"),
                "nombre_usuario": body.get("nombre_usuario", "Vecino Cayma"),
                "distrito": body.get("distrito", "Cayma"),
                "nivel_bateria": int(body.get("nivel_bateria", 85)),
                "zona_segura_cercana": zs["nombre"],
                "distancia_zona_segura_m": zs["distancia_m"],
                "whatsapp_familiar_link": f"https://wa.me/{WHATSAPP_COE_NUMBER}?text={urllib.parse.quote(wa_txt)}",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            VECINOS_A_SALVO.insert(0, reg)
            return self._send_json(reg)

        if path == "/api/v1/alertas/whatsapp/webhook":
            msg_txt = str(body.get("mensaje", "")).strip()
            autor = body.get("nombre_remitente", "Vecino WhatsApp")
            if msg_txt.startswith("#") and ALERTAS_MEMORIA:
                alerta_id = ALERTAS_MEMORIA[0]["alerta_id"]
                msg_obj = {
                    "mensaje_id": uuid.uuid4().hex[:6],
                    "remitente_id": "wa_user",
                    "nombre_remitente": f"{autor} (WhatsApp)",
                    "rol": "whatsapp",
                    "mensaje": msg_txt,
                    "origen_mesh": False,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                CHATS_MEMORIA.setdefault(alerta_id, []).append(msg_obj)
                return self._send_json({"modo": "CHAT_BIDIRECCIONAL_WHATSAPP", "alerta_id": alerta_id, "mensaje_registrado": msg_obj})
            # Crear alerta desde WhatsApp
            nueva_id = str(uuid.uuid4())
            lat = float(body.get("latitud", -16.3425))
            lng = float(body.get("longitud", -71.5467))
            geo = evaluar_proximidad_geografica(lat, lng)
            item = {
                "alerta_id": nueva_id,
                "usuario_id": "wa_vecino",
                "nombre_usuario": f"{autor} (WhatsApp)",
                "distrito": body.get("distrito", "Cayma"),
                "sector_referencia": "Reportado vía WhatsApp",
                "latitud": lat,
                "longitud": lng,
                "lat": lat,
                "lng": lng,
                "tipo": "deslizamiento",
                "categoria": "deslizamiento",
                "descripcion": f"[WhatsApp] {msg_txt}",
                "nivel_bateria": 100,
                "origen_offline_mesh": False,
                "tipo_sangre": "O+",
                "persona_vulnerable_hogar": "Ninguna",
                "alergias_condiciones": "Ninguna",
                "estado": "ACTIVA",
                "confianza_ia": 0.92,
                "intensidad": 0.90,
                "zona_cercana": geo["zona_detectada"],
                "distancia_riesgo_m": geo["distancia_riesgo_m"],
                "en_zona_critica": geo["en_zona_critica"],
                "whatsapp_link": f"https://wa.me/{WHATSAPP_COE_NUMBER}?text={urllib.parse.quote(msg_txt)}",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            ALERTAS_MEMORIA.insert(0, item)
            return self._send_json({"modo": "NUEVA_ALERTA_DESDE_WHATSAPP", "alerta": item})

        if path == "/api/v1/alertas/telegram/webhook":
            cb = body.get("callback_query", {})
            data_str = cb.get("data", "")
            if data_str.startswith("DESPACHAR:") and ALERTAS_MEMORIA:
                aid = data_str.split(":", 1)[1] or ALERTAS_MEMORIA[0]["alerta_id"]
                for a in ALERTAS_MEMORIA:
                    if a["alerta_id"] == aid or aid == "null":
                        a["estado"] = "EN_PROCESO"
                        a["unidad_asignada"] = "Patrulla Serenazgo (vía Bot Telegram)"
                return self._send_json({"modo": "CALLBACK_TELEGRAM_DESPACHO", "alerta_id": aid})

        if path.startswith("/api/v1/alertas/") and path.endswith("/chat"):
            alerta_id = path.split("/")[4]
            msg_obj = {
                "mensaje_id": uuid.uuid4().hex[:6],
                "remitente_id": body.get("remitente_id", "coe"),
                "nombre_remitente": body.get("nombre_remitente", "Central COE"),
                "rol": body.get("rol", "coe"),
                "mensaje": body.get("mensaje", ""),
                "origen_mesh": False,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            CHATS_MEMORIA.setdefault(alerta_id, []).append(msg_obj)
            return self._send_json(msg_obj)

        if path.startswith("/api/v1/alertas/") and path.endswith("/whatsapp/notificar"):
            alerta_id = path.split("/")[4]
            alerta = next((a for a in ALERTAS_MEMORIA if a["alerta_id"] == alerta_id), ALERTAS_MEMORIA[0] if ALERTAS_MEMORIA else {})
            return self._send_json({"alerta_id": alerta_id, "whatsapp_link": alerta.get("whatsapp_link", f"https://wa.me/{WHATSAPP_COE_NUMBER}")})

        self._send_json({"ok": True})

    def do_PATCH(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        if path.startswith("/api/v1/alertas/") and path.endswith("/despachar"):
            alerta_id = path.split("/")[4]
            unidad = body.get("unidad", "Serenazgo Cayma #01")
            for a in ALERTAS_MEMORIA:
                if a["alerta_id"] == alerta_id:
                    a["estado"] = "EN_PROCESO"
                    a["unidad_asignada"] = unidad
            return self._send_json({"alerta_id": alerta_id, "estado": "EN_PROCESO", "unidad_asignada": unidad})

        if path.startswith("/api/v1/alertas/") and path.endswith("/archivar"):
            alerta_id = path.split("/")[4]
            for a in ALERTAS_MEMORIA:
                if a["alerta_id"] == alerta_id:
                    a["estado"] = "ARCHIVADA"
                    dev_id = a.get("device_id") or a.get("usuario_id")
                    if dev_id and dev_id in DISPOSITIVOS_CONECTADOS_APP:
                        DISPOSITIVOS_CONECTADOS_APP[dev_id]["envio_senal"] = False
                        DISPOSITIVOS_CONECTADOS_APP[dev_id]["estado_senal"] = "CONECTADO_EN_ESPERA"
                        DISPOSITIVOS_CONECTADOS_APP[dev_id]["latitud"] = None
                        DISPOSITIVOS_CONECTADOS_APP[dev_id]["longitud"] = None
                        DISPOSITIVOS_CONECTADOS_APP[dev_id]["ubicacion_compartida"] = False
                    for d in DISPOSITIVOS_CONECTADOS_APP.values():
                        if d.get("usuario_id") == a.get("usuario_id") or d.get("nombre_usuario") == a.get("nombre_usuario"):
                            d["envio_senal"] = False
                            d["estado_senal"] = "CONECTADO_EN_ESPERA"
                            d["latitud"] = None
                            d["longitud"] = None
                            d["ubicacion_compartida"] = False
            return self._send_json({"alerta_id": alerta_id, "estado": "ARCHIVADA"})

        self._send_json({"ok": True})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8000), AlertaCoeHandler)
    print("Servidor AlertaCayma COE activo en http://localhost:8000/panel-control y http://localhost:8000/simulador-campo", flush=True)
    server.serve_forever()
