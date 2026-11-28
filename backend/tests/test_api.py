from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/api/v1/alertas/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["ia_modelo_cargado"] is True

def test_envio_alerta_despacho_y_archivo():
    payload = {
        "usuario_id": "test_user_cayma",
        "latitud": -16.3425,
        "longitud": -71.5467,
        "tipo": "deslizamiento",
        "descripcion": "Huaico bajando por la torrentera Chullo en Cayma",
        "nivel_bateria": 85,
        "origen_offline_mesh": False
    }
    response = client.post("/api/v1/alertas/sos", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "alerta_id" in data
    assert data["estado"] == "ACTIVA"
    assert data["whatsapp_notificado"] is True
    assert "https://wa.me/" in (data["whatsapp_link"] or "")
    alerta_id = data["alerta_id"]

    # Probar respuesta entrante desde WhatsApp hacia el chat de la alerta (#prefijo_id)
    res_wa_chat = client.post(
        "/api/v1/alertas/whatsapp/webhook",
        json={
            "telefono": "51959111222",
            "nombre_remitente": "Vecino Cayma",
            "mensaje": f"#{alerta_id[:8]} Ya vamos en camino con cuerdas y linterna"
        }
    )
    assert res_wa_chat.status_code == 200
    assert res_wa_chat.json()["modo"] == "CHAT_BIDIRECCIONAL_WHATSAPP"

    # Probar despacho de unidad (PATCH /despachar)
    res_despacho = client.patch(
        f"/api/v1/alertas/{alerta_id}/despachar",
        json={"unidad": "Serenazgo Cayma #01 (La Tomilla)"}
    )
    assert res_despacho.status_code == 200
    assert res_despacho.json()["estado"] == "EN_PROCESO"

    # Probar archivado de alerta (PATCH /archivar)
    res_archivo = client.patch(f"/api/v1/alertas/{alerta_id}/archivar")
    assert res_archivo.status_code == 200
    assert res_archivo.json()["estado"] == "ARCHIVADA"

def test_mapa_calor():
    response = client.get("/api/v1/alertas/mapa-calor")
    assert response.status_code == 200
    body = response.json()
    assert "puntos" in body
    assert "metricas_coe" in body
    assert "clima_y_torrenteras" in body
    assert "lluvia_mm" in body["clima_y_torrenteras"]

def test_nuevas_funciones_telegram_voz_salvo_igp():
    # 1. Clasificacion de Nota de Voz IA (5s)
    res_voz = client.post(
        "/api/v1/alertas/transcribir-voz",
        json={"transcripcion_voz": "Se esta inundando la avenida y baja huaico por la torrentera Chullo", "tipo_sugerido": "deslizamiento"}
    )
    assert res_voz.status_code == 200
    assert res_voz.json()["tipo_detectado"] == "deslizamiento"

    # 2. Boton Verde Estoy a Salvo (Pase de Lista Familiar)
    res_salvo = client.post(
        "/api/v1/alertas/estoy-a-salvo",
        json={
            "usuario_id": "usr_test_salvo",
            "nombre_usuario": "Lucia Paredes",
            "telefono": "51959111222",
            "distrito": "Cayma",
            "latitud": -16.3425,
            "longitud": -71.5467,
            "nivel_bateria": 90,
            "contactos_emergencia": "51959333444, 51959555666"
        }
    )
    assert res_salvo.status_code == 200
    assert "zona_segura_cercana" in res_salvo.json()
    assert "https://wa.me/" in (res_salvo.json()["whatsapp_familiar_link"] or "")

    # 3. Alerta Sismica Temprana IGP (>= 4.5M) con Ruta a Zona Segura
    res_igp = client.post(
        "/api/v1/alertas/igp/simular-sismo",
        json={"magnitud": 5.4, "epicentro": "18 km SO de Cayma, Arequipa", "profundidad_km": 24.0}
    )
    assert res_igp.status_code == 200
    assert res_igp.json()["hay_sismo_reciente"] is True
    assert "zona_segura_recomendada" in res_igp.json()

    # 4. Monitor Multi-API de Fenomenos Naturales (Sismos, Lluvias, Caudal Rios, Ceniza Volcanica)
    res_fen = client.post(
        "/api/v1/alertas/fenomenos-naturales/simular",
        json={"tipo_fenomeno": "lluvia_huaico", "latitud": -16.3425, "longitud": -71.5467}
    )
    assert res_fen.status_code == 200
    assert res_fen.json()["riesgo_activo_detectado"] is True
    assert len(res_fen.json()["alertas_tempranas_activas"]) >= 1

    # 5. Directorio y Buscador Multi-API de Hospitales y Centros de Salud en Tiempo Real
    res_salud = client.get("/api/v1/alertas/centros-salud?lat=-16.3425&lng=-71.5467&incluir_osm_vivo=false")
    assert res_salud.status_code == 200
    assert res_salud.json()["total_encontrados"] >= 20
    assert res_salud.json()["hospital_mas_cercano"] is not None

    client.post("/api/v1/alertas/igp/desactivar-sismo")


def test_tomtom_endpoints_y_servicio(monkeypatch):
    from app.integrations.tomtom_service import TomTomService

    # 1. Sin API key configurada -> is_configured() es False y endpoints devuelven 503
    servicio_sin_clave = TomTomService(api_key="")
    assert servicio_sin_clave.is_configured() is False

    res_estado = client.get("/api/v1/alertas/tomtom/estado")
    assert res_estado.status_code == 200
    assert "configured" in res_estado.json()

    # 2. Con respuesta simulada de TomTomService en el router
    async def fake_reverse(lat, lon):
        return {
            "formatted": "Av. Cayma 123, Cayma, Arequipa",
            "street": "Av. Cayma",
            "district": "Cayma",
            "city": "Arequipa",
            "country": "Perú",
            "source": "TomTom Reverse Geocode API",
        }

    async def fake_route(orig_lat, orig_lon, dest_lat, dest_lon, route_type="fastest"):
        return {
            "distance_meters": 2450,
            "duration_seconds": 360,
            "traffic_delay_seconds": 60,
            "eta": "2026-11-28T18:10:00-05:00",
            "coordinates": [[orig_lat, orig_lon], [dest_lat, dest_lon]],
            "source": "TomTom Routing API",
        }

    async def fake_flow(lat, lon):
        return {
            "current_speed_kmh": 34,
            "free_flow_speed_kmh": 45,
            "current_travel_time_sec": 42,
            "free_flow_travel_time_sec": 30,
            "confidence": 0.95,
            "road_closure": False,
            "source": "TomTom Traffic Flow API",
        }

    async def fake_pois(lat, lon, poi_type="all", radius=5000, limit=10):
        return [
            {
                "id": "poi-1",
                "name": "Clínica San Juan de Dios",
                "category": "hospital",
                "phone": "(054) 382400",
                "distance_meters": 820,
                "address": "Av. Ejército 1020, Cayma",
                "lat": -16.3869,
                "lng": -71.5468,
                "source": "TomTom Search POI API",
            }
        ]

    from app.api import routes_sos
    monkeypatch.setattr(routes_sos.tomtom_service, "is_configured", lambda: True)
    monkeypatch.setattr(routes_sos.tomtom_service, "reverse_geocode", fake_reverse)
    monkeypatch.setattr(routes_sos.tomtom_service, "calculate_route", fake_route)
    monkeypatch.setattr(routes_sos.tomtom_service, "flow_segment", fake_flow)
    monkeypatch.setattr(routes_sos.tomtom_service, "search_emergency_pois", fake_pois)

    res_geo = client.get("/api/v1/alertas/tomtom/reverse-geocode?lat=-16.3425&lng=-71.5467")
    assert res_geo.status_code == 200
    assert res_geo.json()["district"] == "Cayma"

    res_ruta = client.get("/api/v1/alertas/tomtom/ruta?orig_lat=-16.3425&orig_lng=-71.5467&dest_lat=-16.3989&dest_lng=-71.5350")
    assert res_ruta.status_code == 200
    assert res_ruta.json()["source"] == "TomTom Routing API"
    assert res_ruta.json()["traffic_delay_seconds"] == 60

    res_flow = client.get("/api/v1/alertas/tomtom/trafico?lat=-16.3989&lng=-71.5350")
    assert res_flow.status_code == 200
    assert res_flow.json()["current_speed_kmh"] == 34

    res_pois = client.get("/api/v1/alertas/tomtom/pois?lat=-16.3425&lng=-71.5467&tipo=hospital")
    assert res_pois.status_code == 200
    assert res_pois.json()["total"] == 1