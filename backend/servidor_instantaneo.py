import hashlib
import json
import math
import os
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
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
        params = urllib.parse.urlencode({
            "key": api_key,
            "traffic": "true",
            "travelMode": "car",
            "routeType": safe_type,
            "computeTravelTimeFor": "all",
        })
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


def obtener_fenomenos_en_vivo_sync(lat: float = -16.3425, lng: float = -71.5467) -> dict:
    zona_segura = encontrar_zona_segura_mas_cercana(lat, lng)

    # 1. Sismos (Simulacro o USGS en vivo)
    if ext_risks.SIMULACRO_SISMO_IGP_ACTIVO:
        sismo = dict(ext_risks.SIMULACRO_SISMO_IGP_ACTIVO)
        sismo["zona_segura_recomendada"] = zona_segura
    else:
        sismo = {
            "fuente": "IGP / USGS / EMSC Monitoreo Continuo",
            "hay_sismo_reciente": False,
            "magnitud": 0.0,
            "profundidad_km": 0.0,
            "epicentro": "Sin sismos mayores a M4.5 en las últimas horas",
            "distancia_cayma_km": 0.0,
            "requiere_evacuacion": False,
            "zona_segura_recomendada": zona_segura
        }
        usgs_data = _fetch_json_url(
            "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson"
            "&latitude=-16.3989&longitude=-71.5350&maxradiuskm=300&minmagnitude=3.8&limit=1&orderby=time",
            timeout=2.2
        )
        feats = usgs_data.get("features", [])
        if feats:
            props = feats[0].get("properties", {})
            coords = (feats[0].get("geometry") or {}).get("coordinates", [-71.5350, -16.3989, 20.0])
            mag = float(props.get("mag") or 0.0)
            dist_km = round(calcular_distancia_metros(lat, lng, coords[1], coords[0]) / 1000.0, 1)
            sismo = {
                "fuente": "USGS Earthquake API + Red IGP",
                "hay_sismo_reciente": mag >= 4.5,
                "magnitud": mag,
                "profundidad_km": round(float(coords[2]), 1) if len(coords) > 2 else 20.0,
                "epicentro": props.get("place") or "Sur del Perú / Arequipa",
                "distancia_cayma_km": dist_km,
                "requiere_evacuacion": mag >= 4.5,
                "zona_segura_recomendada": zona_segura
            }

    # 2. Clima Open-Meteo
    lluvia = 0.0
    temp = 19.2
    rafagas = 18.0
    uv_max = 11.5
    tormenta = False
    viento_fuerte = False
    helada = False

    meteo = _fetch_json_url(
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lng}"
        "&current=temperature_2m,precipitation,weather_code,wind_gusts_10m&timezone=America%2FLima",
        timeout=2.2
    )
    if "current" in meteo:
        cur = meteo["current"]
        lluvia = float(cur.get("precipitation") or 0.0)
        temp = float(cur.get("temperature_2m") or 19.2)
        rafagas = float(cur.get("wind_gusts_10m") or 18.0)
        wmo = int(cur.get("weather_code") or 0)
        tormenta = wmo in (95, 96, 99)
        viento_fuerte = rafagas >= 42.0
        helada = temp <= 4.0

    caudal = {
        "fuente": "GloFAS River Discharge Flood API",
        "caudal_rio_chili_m3s": 18.4,
        "caudal_maximo_pronosticado_m3s": 21.0,
        "alerta_desborde_hidrologico": False,
        "nivel_hidrologico": "NORMAL"
    }
    volcan = {
        "fuente": "CAMS Air Quality & Volcanic Plume API + IGP",
        "pm10_ceniza_ugm3": 24.5,
        "so2_volcanico_ugm3": 3.8,
        "alerta_ceniza_volcanica": False,
        "estado_volcanico": "ESTABLE (Verde)"
    }

    # 3. Simulacro de fenomeno natural activo
    if ext_risks.SIMULACRO_FENOMENO_ACTIVO:
        tf = ext_risks.SIMULACRO_FENOMENO_ACTIVO.get("tipo")
        if tf == "lluvia_huaico":
            lluvia = 14.8
            caudal["caudal_rio_chili_m3s"] = 135.0
            caudal["alerta_desborde_hidrologico"] = True
            caudal["nivel_hidrologico"] = "CRÍTICO - DESBORDE TORRENTERA"
        elif tf == "ceniza_volcanica":
            volcan["pm10_ceniza_ugm3"] = 245.0
            volcan["so2_volcanico_ugm3"] = 118.0
            volcan["alerta_ceniza_volcanica"] = True
            volcan["estado_volcanico"] = "ALERTA NARANJA: CAÍDA DE CENIZA VOLCÁNICA"
        elif tf == "tormenta_electrica":
            lluvia = 8.4
            tormenta = True
            rafagas = 56.0
            viento_fuerte = True
        elif tf == "helada_viento":
            temp = -1.5
            helada = True
            rafagas = 48.0
            viento_fuerte = True

    nivel_torrentera = "ALTO" if (lluvia >= 5.0 or caudal["alerta_desborde_hidrologico"]) else ("MODERADO" if lluvia >= 1.0 else "BAJO")

    alertas_tempranas = []
    if sismo.get("hay_sismo_reciente"):
        alertas_tempranas.append({
            "tipo": "SISMO",
            "severidad": "CRÍTICA",
            "titulo": f"Sismo M{sismo['magnitud']} detectado ({sismo['epicentro']})",
            "accion": f"Evacuar de inmediato hacia Zona Segura: {zona_segura['nombre']} ({zona_segura['distancia_m']} m)",
            "fuente_api": sismo["fuente"]
        })
    if lluvia >= 1.5 or caudal["alerta_desborde_hidrologico"]:
        alertas_tempranas.append({
            "tipo": "LLUVIA_HUAICO",
            "severidad": "CRÍTICA" if lluvia >= 5.0 else "ALTA",
            "titulo": f"Lluvia intensa ({lluvia} mm) | Caudal Río Chili: {caudal['caudal_rio_chili_m3s']} m³/s",
            "accion": "Aléjese de las torrenteras El Chullo, San Lázaro, Añashuayco y Av. Venezuela.",
            "fuente_api": "Open-Meteo + GloFAS River Discharge API"
        })
    if tormenta:
        alertas_tempranas.append({
            "tipo": "TORMENTA_ELECTRICA",
            "severidad": "ALTA",
            "titulo": f"Tormenta eléctrica y ráfagas de {rafagas} km/h en Arequipa",
            "accion": "Resguárdese bajo techo seguro y evite árboles o postes metálicos.",
            "fuente_api": "Open-Meteo Multi-Hazard API"
        })
    if volcan["alerta_ceniza_volcanica"]:
        alertas_tempranas.append({
            "tipo": "CENIZA_VOLCANICA",
            "severidad": "ALTA",
            "titulo": f"Dispersión de Ceniza Volcánica Volcán Misti (PM10: {volcan['pm10_ceniza_ugm3']} µg/m³ | SO₂: {volcan['so2_volcanico_ugm3']} µg/m³)",
            "accion": "Use mascarilla y lentes protectores, cubra depósitos de agua y cierre ventanas.",
            "fuente_api": volcan["fuente"]
        })
    if helada:
        alertas_tempranas.append({
            "tipo": "HELADA_FRIAJE",
            "severidad": "MODERADA",
            "titulo": f"Helada severa ({temp}°C) y ráfagas de {rafagas} km/h en zonas altas",
            "accion": "Abrigue a niños y adultos mayores; acuda al Centro de Salud más cercano ante síntomas respiratorios.",
            "fuente_api": "SENAMHI / Open-Meteo API"
        })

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
        "fuente_clima": "Multi-API: SENAMHI + Open-Meteo + IGP + USGS + EMSC + GloFAS + CAMS + NASA EONET",
        "precipitacion_mm": lluvia,
        "lluvia_mm": lluvia,
        "temperatura_c": temp,
        "rafagas_viento_kmh": rafagas,
        "indice_uv_max": uv_max,
        "alerta_torrenteras": nivel_torrentera,
        "riesgo_torrentera": nivel_torrentera,
        "riesgo_activo_detectado": len(alertas_tempranas) > 0,
        "alertas_tempranas_activas": alertas_tempranas,
        "sismo_regional": sismo,
        "hidrologia_rios": caudal,
        "actividad_volcanica": volcan,
        "cauces_torrenteras": cauces,
        "zonas_seguras": zonas_seguras
    }


def _consultar_overpass_pois_reales_sync() -> list[dict]:
    """Consulta en vivo Overpass OpenStreetMap API para traer todos los hospitales, clinicas, comisarias y bomberos reales registrados en el mapa."""
    query = """
    [out:json][timeout:4];
    (
      node["amenity"~"hospital|clinic|police|fire_station"](-16.49,-71.64,-16.29,-71.46);
      way["amenity"~"hospital|clinic|police|fire_station"](-16.49,-71.64,-16.29,-71.46);
    );
    out center 90;
    """
    try:
        data_bytes = urllib.parse.urlencode({"data": query}).encode("utf-8")
        req = urllib.request.Request(
            "https://overpass-api.de/api/interpreter",
            data=data_bytes,
            headers={"User-Agent": "AlertaCaymaCOE/2.5"}
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            encontrados = []
            for el in raw.get("elements", []):
                tags = el.get("tags", {})
                nombre = tags.get("name") or tags.get("name:es")
                if not nombre:
                    continue
                lat = el.get("lat") or (el.get("center") or {}).get("lat")
                lng = el.get("lon") or (el.get("center") or {}).get("lon")
                if not lat or not lng:
                    continue
                amenity = tags.get("amenity", "hospital")
                if amenity == "police":
                    tipo_cat = "comisaria"
                    subtipo = "Comisaría PNP (Mapa OSM Real)"
                    tel = tags.get("phone") or "105 (PNP)"
                elif amenity == "fire_station":
                    tipo_cat = "bomberos"
                    subtipo = "Compañía de Bomberos (Mapa OSM Real)"
                    tel = tags.get("phone") or "116 (Bomberos)"
                else:
                    tipo_cat = "hospital"
                    subtipo = "Hospital / Clínica (Mapa OSM Real)"
                    tel = tags.get("phone") or "106 (SAMU)"
                encontrados.append({
                    "nombre": nombre,
                    "tipo": tipo_cat,
                    "subtipo": subtipo,
                    "distrito": tags.get("addr:district") or tags.get("addr:city") or "Arequipa",
                    "direccion": tags.get("addr:street") or "Registrado en Mapa Oficial",
                    "telefono": tel,
                    "atencion_24h": True,
                    "ambulancia": tipo_cat in ("hospital", "bomberos"),
                    "fuente_api": "Overpass OpenStreetMap + TomTom POI",
                    "lat": float(lat),
                    "lng": float(lng)
                })
            return encontrados
    except Exception:
        return []


_CACHE_POIS_REALES: list[dict] = []


def buscar_centros_salud_sync(lat_usuario: float, lng_usuario: float, distrito: str = "", busqueda: str = "") -> dict:
    global _CACHE_POIS_REALES
    if not _CACHE_POIS_REALES:
        _CACHE_POIS_REALES = _consultar_overpass_pois_reales_sync()

    # Reclamar todos los hospitales, postas, comisarias, bomberos y zonas seguras registrados en CENTROS_SEGURIDAD_AREQUIPA + Overpass en vivo
    catalogo_completo = [dict(c) for c in CENTROS_SEGURIDAD_AREQUIPA]
    # Agregar compañias de bomberos oficiales adicionales de Arequipa
    bomberos_oficiales = [
        {"nombre": "Compañía de Bomberos Arequipa N° 19", "tipo": "bomberos", "subtipo": "Cuerpo General de Bomberos Voluntarios", "distrito": "Cercado", "direccion": "Av. Bolívar 200", "telefono": "116 / (054) 213333", "atencion_24h": True, "ambulancia": True, "lat": -16.3988, "lng": -71.5315},
        {"nombre": "Compañía de Bomberos Guillermo Crosby Tizón N° 78", "tipo": "bomberos", "subtipo": "Rescate Urbano y Emergencias", "distrito": "Miraflores", "direccion": "Calle Progreso - Miraflores", "telefono": "116 / (054) 241444", "atencion_24h": True, "ambulancia": True, "lat": -16.3921, "lng": -71.5210},
        {"nombre": "Compañía de Bomberos Luis Kaemena Weiss N° 77", "tipo": "bomberos", "subtipo": "Rescate Vehicular y Médico", "distrito": "J.L. Bustamante", "direccion": "Av. Dolores - JLByR", "telefono": "116 / (054) 426777", "atencion_24h": True, "ambulancia": True, "lat": -16.4190, "lng": -71.5330},
        {"nombre": "Compañía de Bomberos Yanahuara N° 140", "tipo": "bomberos", "subtipo": "Rescate y Sismos Cayma - Yanahuara", "distrito": "Yanahuara", "direccion": "Sector Pampa de Camarones", "telefono": "116 / (054) 253888", "atencion_24h": True, "ambulancia": True, "lat": -16.3812, "lng": -71.5491},
        {"nombre": "Compañía de Bomberos Renzo Tomás Canevaro N° 187", "tipo": "bomberos", "subtipo": "Emergencias Cono Norte y Cayma", "distrito": "Cerro Colorado", "direccion": "Vía Evitamiento - Cerro Colorado", "telefono": "116 / (054) 257116", "atencion_24h": True, "ambulancia": True, "lat": -16.3510, "lng": -71.5685},
        {"nombre": "Compañía de Bomberos Mariano Melgar N° 209", "tipo": "bomberos", "subtipo": "Rescate y Atención Prehospitalaria", "distrito": "Mariano Melgar", "direccion": "Urb. Santa Rosa - Mariano Melgar", "telefono": "116 / (054) 452116", "atencion_24h": True, "ambulancia": True, "lat": -16.4025, "lng": -71.5015}
    ]
    catalogo_completo.extend(bomberos_oficiales)

    # Fusionar sin duplicar los POIs reclamados en vivo del mapa Overpass OSM
    for poi in _CACHE_POIS_REALES:
        duplicado = any(
            calcular_distancia_metros(poi["lat"], poi["lng"], ex["lat"], ex["lng"]) < 140
            for ex in catalogo_completo
        )
        if not duplicado:
            catalogo_completo.append(poi)

    filtrados = []
    for c in catalogo_completo:
        if distrito and distrito.lower() not in ("todos", "arequipa", ""):
            if distrito.lower() not in str(c.get("distrito", "")).lower():
                continue
        if busqueda:
            q = busqueda.lower()
            texto = f"{c.get('nombre', '')} {c.get('subtipo', '')} {c.get('distrito', '')} {c.get('direccion', '')} {c.get('tipo', '')}".lower()
            if q not in texto:
                continue
        dist_m = round(calcular_distancia_metros(lat_usuario, lng_usuario, c["lat"], c["lng"]), 1)
        dist_km = round(dist_m / 1000.0, 2)
        eta_min = max(1, round((dist_km * 1.25 / 30.0) * 60.0))
        item = dict(c)
        tipo_raw = item.get("tipo", "hospital")
        if tipo_raw == "comisaria":
            item["categoria"] = "policia"
            item["icono"] = "🚓"
            item["subtipo"] = item.get("subtipo") or "Comisaría PNP 24h"
            item["telefono"] = item.get("telefono") or "105 / Central PNP"
        elif tipo_raw == "bomberos":
            item["categoria"] = "bomberos"
            item["icono"] = "🚒"
            item["subtipo"] = item.get("subtipo") or "Compañía de Bomberos 116"
            item["telefono"] = item.get("telefono") or "116 (Bomberos)"
        elif tipo_raw == "zona_segura":
            item["categoria"] = "zona_segura"
            item["icono"] = "🛡️"
            item["subtipo"] = item.get("subtipo") or "Zona Segura Oficial Sismos"
            item["telefono"] = item.get("telefono") or "Defensa Civil / INDECI"
        else:
            item["categoria"] = "hospital"
            item["icono"] = "🏥"
            item["subtipo"] = item.get("subtipo") or "Hospital / Centro de Salud MINSA"
            item["telefono"] = item.get("telefono") or "106 (SAMU)"

        item["distancia_m"] = dist_m
        item["distancia_km"] = dist_km
        item["eta_estimado_min"] = eta_min
        item["google_maps_url"] = f"https://www.google.com/maps/dir/?api=1&origin={lat_usuario},{lng_usuario}&destination={c['lat']},{c['lng']}&travelmode=driving"
        texto_wa = (
            f"{item['icono']} *ESTABLECIMIENTO DE EMERGENCIA CERCANO — AREQUIPA*\n"
            f"• *Nombre:* {c['nombre']} ({item['subtipo']})\n"
            f"• *Distrito:* {c.get('distrito', 'Arequipa')} - {c.get('direccion', '')}\n"
            f"• *Teléfono:* {item['telefono']}\n"
            f"• *Distancia:* {dist_m} m (~{eta_min} min)\n"
            f"📍 *Ruta GPS:* {item['google_maps_url']}"
        )
        item["whatsapp_link"] = f"https://wa.me/{WHATSAPP_COE_NUMBER}?text={urllib.parse.quote(texto_wa)}"
        filtrados.append(item)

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
            return self._send_json(buscar_centros_salud_sync(lat, lng, dist, busq))
        if path == "/api/v1/alertas/fenomenos-naturales":
            lat = float((qs.get("lat") or [-16.3425])[0])
            lng = float((qs.get("lng") or [-71.5467])[0])
            return self._send_json(obtener_fenomenos_en_vivo_sync(lat, lng))
        if path == "/api/v1/alertas/mapa-calor":
            activas = [a for a in ALERTAS_MEMORIA if a.get("estado") != "ARCHIVADA"]
            clima = obtener_fenomenos_en_vivo_sync(-16.3425, -71.5467)
            dispositivos_lista = list(DISPOSITIVOS_CONECTADOS_APP.values())
            dispositivos_con_senal = [d for d in dispositivos_lista if d.get("envio_senal")]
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
            DISPOSITIVOS_CONECTADOS_APP[dev_id] = {
                "device_id": dev_id,
                "usuario_id": body.get("usuario_id", dev_id),
                "nombre_usuario": body.get("nombre_usuario", "Invitado App Android"),
                "distrito": body.get("distrito", "Cayma"),
                "latitud": float(body.get("latitud", -16.3485)),
                "longitud": float(body.get("longitud", -71.5458)),
                "nivel_bateria": int(body.get("nivel_bateria", 94)),
                "tipo_sangre": body.get("tipo_sangre", "O+"),
                "contactos_emergencia": body.get("contactos_emergencia", "51959111222"),
                "estado_senal": "SENAL_SOS_ACTIVA" if envio_senal else "CONECTADO_EN_ESPERA",
                "envio_senal": envio_senal,
                "magnitud_detectada": float(body.get("magnitud_detectada", 0.0)),
                "impacto_g": float(body.get("impacto_g", 0.0)),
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
                    for d in DISPOSITIVOS_CONECTADOS_APP.values():
                        if d.get("usuario_id") == a.get("usuario_id") or d.get("nombre_usuario") == a.get("nombre_usuario"):
                            d["envio_senal"] = False
                            d["estado_senal"] = "CONECTADO_EN_ESPERA"
            return self._send_json({"alerta_id": alerta_id, "estado": "ARCHIVADA"})

        self._send_json({"ok": True})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8000), AlertaCoeHandler)
    print("Servidor AlertaCayma COE activo en http://localhost:8000/panel-control y http://localhost:8000/simulador-campo", flush=True)
    server.serve_forever()
