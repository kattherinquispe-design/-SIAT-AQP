import random
from fastapi import APIRouter, Request, HTTPException, Query
from fastapi.responses import PlainTextResponse
import httpx
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address
from app.models.schemas import (
    AlertaCreate, AlertaResponse, EstadoAlerta, TipoEmergencia,
    UsuarioRegistroRequest, UsuarioLoginRequest, UsuarioResponse,
    ApoyoVoluntarioRequest, MensajeChatRequest, DespachoUnidadRequest,
    WhatsAppIncomingRequest, NotaVozIaRequest, EstoyASalvoRequest,
    SimulacroSismoIgpRequest, SimulacroFenomenoNaturalRequest
)
from app.services.db_redundancy import db_manager
from app.ml.classifier import ia_classifier
from app.integrations.whatsapp_service import whatsapp_service
from app.integrations.telegram_service import telegram_service
from app.integrations.tomtom_service import tomtom_service
from app.integrations.external_risks import (
    obtener_riesgo_climatico_cayma,
    obtener_fenomenos_naturales_multifuente,
    buscar_centros_salud_tiempo_real,
    esta_en_arequipa_metropolitana,
    encontrar_zona_segura_mas_cercana,
    activar_alerta_sismica_igp,
    desactivar_alerta_sismica_igp,
    activar_simulacro_fenomeno_natural,
    CENTROS_SEGURIDAD_AREQUIPA,
    RUTAS_HISTORIAL_BLOQUEO,
    DISTRITOS_AREQUIPA_METRO
)
from app.core.config import settings

router = APIRouter(prefix="/api/v1/alertas", tags=["Alertas SOS Arequipa"])
limiter = Limiter(key_func=get_remote_address)

class ConnectionManager:
    def __init__(self):
        self.active_connections: list = []

    async def connect(self, websocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                self.disconnect(connection)

ws_manager = ConnectionManager()

@router.post("/auth/registro", response_model=UsuarioResponse)
async def registrar_ciudadano(req: UsuarioRegistroRequest):
    if req.distrito not in DISTRITOS_AREQUIPA_METRO or not esta_en_arequipa_metropolitana(req.latitud, req.longitud):
        raise HTTPException(
            status_code=403,
            detail="Cobertura disponible unicamente en Arequipa Metropolitana (provincia de Arequipa). Otras provincias estaran en la v2."
        )
    existe = await db_manager.usuario_existe(req.telefono)
    if existe:
        raise HTTPException(
            status_code=409,
            detail="Este numero de telefono ya esta registrado. Inicia sesion con tu contrasena."
        )
    usuario = await db_manager.registrar_usuario_dual(req)
    return UsuarioResponse(**{k: v for k, v in usuario.items() if k in UsuarioResponse.model_fields})

@router.post("/auth/login", response_model=UsuarioResponse)
async def iniciar_sesion(req: UsuarioLoginRequest):
    usuario = await db_manager.autenticar_usuario_dual(req.telefono, req.password)
    if not usuario:
        raise HTTPException(status_code=401, detail="Telefono o contrasena incorrectos.")
    return UsuarioResponse(**{k: v for k, v in usuario.items() if k in UsuarioResponse.model_fields})

@router.get("/geodata-arequipa")
async def obtener_geodata_arequipa():
    return {
        "distritos_habilitados": DISTRITOS_AREQUIPA_METRO,
        "centros_seguridad": CENTROS_SEGURIDAD_AREQUIPA,
        "rutas_bloqueo_historico": RUTAS_HISTORIAL_BLOQUEO
    }

@router.get("/fenomenos-naturales")
async def consultar_fenomenos_naturales_en_vivo(
    lat: float = Query(-16.3425),
    lng: float = Query(-71.5467)
):
    """
    Detecta en tiempo real Sismos (IGP/USGS/EMSC), Lluvias/Tormentas/Heladas/Viento/UV (Open-Meteo),
    Caudal Hidrológico del Río Chili y Torrenteras (GloFAS Flood API), Ceniza Volcánica Misti/Sabancaya y SO2
    (CAMS Air Quality API) y Eventos Satelitales (NASA EONET API).
    """
    reporte = await obtener_fenomenos_naturales_multifuente(lat, lng)
    hospitales_cercanos = await buscar_centros_salud_tiempo_real(lat, lng, incluir_apis_externas=False)
    reporte["hospital_mas_cercano"] = hospitales_cercanos.get("hospital_mas_cercano")

    if reporte.get("riesgo_activo_detectado") and reporte.get("alertas_tempranas_activas"):
        primera = reporte["alertas_tempranas_activas"][0]
        hosp = reporte["hospital_mas_cercano"] or {}
        texto_wa = (
            f"⚠️ *ALERTA TEMPRANA DE FENÓMENO NATURAL — AREQUIPA*\n"
            f"• *Fenómeno:* {primera['tipo']} ({primera['severidad']})\n"
            f"• *Detalle:* {primera['titulo']}\n"
            f"• *Acción recomendada:* {primera['accion']}\n"
            f"🏥 *Hospital más cercano:* {hosp.get('nombre', 'Hospital Honorio Delgado')} ({hosp.get('distancia_m', 0)} m)\n"
            f"📡 *Fuente:* {primera['fuente_api']}"
        )
        reporte["whatsapp_alerta_link"] = whatsapp_service.generar_link_whatsapp(texto_wa)

    return reporte

@router.post("/fenomenos-naturales/simular")
async def simular_fenomeno_natural_multiriesgo(req: SimulacroFenomenoNaturalRequest):
    """
    Activa la detección de cualquier fenómeno natural (sismo, lluvia_huaico, ceniza_volcanica,
    tormenta_electrica, helada_viento) y emite el aviso inmediato a todos los usuarios, WebSockets y WhatsApp.
    """
    activar_simulacro_fenomeno_natural(req.tipo_fenomeno)
    reporte = await obtener_fenomenos_naturales_multifuente(req.latitud, req.longitud)
    hospitales = await buscar_centros_salud_tiempo_real(req.latitud, req.longitud, incluir_apis_externas=False)
    reporte["hospital_mas_cercano"] = hospitales.get("hospital_mas_cercano")

    if reporte.get("alertas_tempranas_activas"):
        primera = reporte["alertas_tempranas_activas"][0]
        hosp = reporte["hospital_mas_cercano"] or {}
        texto_wa = (
            f"🚨 *AVISO AUTOMÁTICO DE FENÓMENO NATURAL — AREQUIPA*\n"
            f"• *Tipo:* {primera['tipo']} (Severidad: {primera['severidad']})\n"
            f"• *Detectado:* {primera['titulo']}\n"
            f"• *Protocolo:* {primera['accion']}\n"
            f"🏥 *Centro de Salud cercano:* {hosp.get('nombre', 'Hospital Honorio Delgado')} a {hosp.get('distancia_m', 0)} m\n"
            f"📍 *Mapa Hospital:* {hosp.get('google_maps_url', 'https://maps.google.com')}"
        )
        reporte["whatsapp_alerta_link"] = whatsapp_service.generar_link_whatsapp(texto_wa)

    await ws_manager.broadcast({
        "evento": "FENOMENO_NATURAL_DETECTADO",
        "tipo_fenomeno": req.tipo_fenomeno,
        "reporte": reporte
    })
    return reporte

@router.get("/centros-salud")
async def obtener_centros_salud_y_hospitales(
    lat: float = Query(-16.3425, description="Latitud GPS del ciudadano"),
    lng: float = Query(-71.5467, description="Longitud GPS del ciudadano"),
    distrito: str | None = Query(None, description="Filtrar por distrito de Arequipa"),
    busqueda: str | None = Query(None, description="Buscar por nombre de hospital, clínica o posta"),
    solo_24h: bool = Query(False, description="Solo hospitales y centros con emergencia 24 horas"),
    incluir_osm_vivo: bool = Query(True, description="Consultar también APIs Overpass y Nominatim en tiempo real")
):
    """
    Directorio y Buscador Inteligente de Hospitales, Clínicas, Centros de Salud y Postas Médicas en Arequipa.
    Calcula distancia exacta, tiempo estimado de llegada (OSRM Route API) y enlace de navegación GPS.
    """
    resultado = await buscar_centros_salud_tiempo_real(
        lat_usuario=lat,
        lng_usuario=lng,
        distrito=distrito,
        busqueda=busqueda,
        solo_24h=solo_24h,
        incluir_apis_externas=incluir_osm_vivo
    )
    for c in resultado.get("centros_salud", []):
        texto_wa = (
            f"🏥 *CENTRO DE SALUD / HOSPITAL CERCANO — AREQUIPA*\n"
            f"• *Establecimiento:* {c['nombre']} ({c.get('subtipo', 'Salud')})\n"
            f"• *Distrito:* {c.get('distrito', 'Arequipa')} - {c.get('direccion', '')}\n"
            f"• *Teléfono:* {c.get('telefono', '106 SAMU')}\n"
            f"• *Distancia:* {c['distancia_m']} m (~{c['eta_estimado_min']} min)\n"
            f"📍 *Ruta GPS:* {c['google_maps_url']}"
        )
        c["whatsapp_link"] = whatsapp_service.generar_link_whatsapp(texto_wa)
    return resultado

@router.post("/sos", response_model=AlertaResponse)
@limiter.limit("30/minute")
async def enviar_alerta_sos(request: Request, alerta: AlertaCreate):
    if not esta_en_arequipa_metropolitana(alerta.latitud, alerta.longitud):
        raise HTTPException(
            status_code=403,
            detail="Fuera de zona de cobertura: solo se permiten alertas dentro de Arequipa Ciudad."
        )

    texto_evaluar = f"{alerta.descripcion or ''} {alerta.audio_transcripcion or ''}".strip()
    analisis_ia = ia_classifier.analizar_reporte(texto_evaluar, alerta.tipo.value)
    if not analisis_ia["aprobado"] and analisis_ia["confianza"] < settings.CONFIDENCE_THRESHOLD and not alerta.foto_base64:
        raise HTTPException(
            status_code=422,
            detail=f"Reporte retenido por filtro IA (confianza: {analisis_ia['confianza']})"
        )

    resultado = await db_manager.guardar_alerta_redundante(
        alerta,
        confianza_ia=analisis_ia["confianza"],
        indice_riesgo=analisis_ia["indice_riesgo_calor"]
    )
    wa_notif = await whatsapp_service.enviar_alerta_whatsapp(resultado)
    tg_notif = await telegram_service.publicar_alerta_canal(resultado)
    resultado["whatsapp_link"] = wa_notif["whatsapp_link"]
    resultado["whatsapp_notificado"] = True
    resultado["telegram_link"] = tg_notif["telegram_link"]

    await ws_manager.broadcast({
        "evento": "NUEVA_ALERTA",
        "alerta": resultado,
        "whatsapp": wa_notif,
        "telegram": tg_notif
    })
    return AlertaResponse(**{k: v for k, v in resultado.items() if k in AlertaResponse.model_fields})

@router.post("/{alerta_id}/apoyar")
async def confirmar_ayuda_en_camino(alerta_id: str, body: ApoyoVoluntarioRequest):
    res = await db_manager.registrar_voluntario_en_camino(alerta_id, body.voluntario_id, body.nombre_voluntario)
    await ws_manager.broadcast({
        "evento": "VOLUNTARIO_EN_CAMINO",
        "alerta_id": alerta_id,
        "voluntarios_count": res["voluntarios_count"],
        "nombre_voluntario": body.nombre_voluntario
    })
    return res

@router.get("/{alerta_id}/chat")
async def listar_chat_alerta(alerta_id: str):
    mensajes = await db_manager.obtener_mensajes_chat(alerta_id)
    return {"alerta_id": alerta_id, "mensajes": mensajes}

@router.post("/{alerta_id}/chat")
async def enviar_mensaje_chat(alerta_id: str, body: MensajeChatRequest):
    msg = await db_manager.agregar_mensaje_chat(alerta_id, body.model_dump())
    alertas = await db_manager.obtener_todas_alertas(solo_activas=False)
    alerta_obj = next((a for a in alertas if a.get("alerta_id") == alerta_id), {"alerta_id": alerta_id})
    msg["whatsapp_link"] = whatsapp_service.generar_link_chat(
        alerta_obj,
        mensaje_chat=body.mensaje,
        nombre_remitente=body.nombre_remitente
    )
    await ws_manager.broadcast({
        "evento": "NUEVO_MENSAJE_CHAT",
        "alerta_id": alerta_id,
        "mensaje": msg
    })
    return msg

@router.post("/{alerta_id}/whatsapp/notificar")
async def notificar_alerta_por_whatsapp(alerta_id: str, telefono_destino: str | None = None):
    alertas = await db_manager.obtener_todas_alertas(solo_activas=False)
    alerta_obj = next((a for a in alertas if a.get("alerta_id") == alerta_id), None)
    if not alerta_obj:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    wa_notif = await whatsapp_service.enviar_alerta_whatsapp(alerta_obj, telefono_destino=telefono_destino)
    await ws_manager.broadcast({
        "evento": "WHATSAPP_NOTIFICADO",
        "alerta_id": alerta_id,
        "whatsapp": wa_notif
    })
    return wa_notif

@router.get("/whatsapp/historial")
async def obtener_historial_whatsapp():
    return {
        "numero_coe_whatsapp": settings.WHATSAPP_COE_NUMBER,
        "total_enviados": len(whatsapp_service.historial_notificaciones),
        "historial": list(reversed(whatsapp_service.historial_notificaciones))
    }

@router.get("/whatsapp/webhook")
async def verificar_webhook_whatsapp(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge")
):
    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge or "")
    return {"status": "webhook_whatsapp_activo", "verify_token_configurado": True}

@router.post("/whatsapp/webhook")
async def recibir_mensaje_whatsapp(request: Request):
    """
    Webhook bidireccional de WhatsApp:
    - Acepta formato oficial de Meta WhatsApp Cloud API o JSON directo (WhatsAppIncomingRequest).
    - Si indica un alerta_id (o responde con #id / modo chat), agrega el mensaje de WhatsApp en vivo al Chat de la alerta.
    - Si es un reporte nuevo por WhatsApp, crea la alerta SOS en el mapa y la transmite en vivo al COE y a la App.
    """
    raw = await request.json()

    # 1. Extraer datos si viene desde Meta Cloud API oficial
    if "entry" in raw:
        try:
            change_val = raw["entry"][0]["changes"][0]["value"]
            msg_obj = change_val["messages"][0]
            telefono = msg_obj.get("from", "51999999999")
            contactos = change_val.get("contacts", [{}])
            nombre = contactos[0].get("profile", {}).get("name", f"WhatsApp +{telefono}")
            if msg_obj.get("type") == "location":
                loc = msg_obj.get("location", {})
                lat = float(loc.get("latitude", -16.3425))
                lng = float(loc.get("longitude", -71.5467))
                texto = loc.get("name") or "Ubicacion de emergencia enviada por WhatsApp"
            else:
                texto = msg_obj.get("text", {}).get("body", "")
                lat, lng = -16.3425, -71.5467
            req_wa = WhatsAppIncomingRequest(
                telefono=telefono,
                nombre_remitente=nombre,
                mensaje=texto,
                latitud=lat,
                longitud=lng
            )
        except Exception as e:
            return {"procesado": False, "detalle": f"Evento Meta ignorado: {e}"}
    else:
        req_wa = WhatsAppIncomingRequest(**raw)

    texto_msg = req_wa.mensaje.strip()
    alerta_destino_id = req_wa.alerta_id

    # Si el mensaje menciona #<prefijo_id> (ej. "#a1b2c3d4 Ya vamos con ayuda"), vincular a esa alerta
    if not alerta_destino_id and texto_msg.startswith("#"):
        partes = texto_msg.split(maxsplit=1)
        prefijo = partes[0][1:].lower()
        alertas_activas = await db_manager.obtener_todas_alertas(solo_activas=True)
        coincidencia = next((a for a in alertas_activas if str(a.get("alerta_id", "")).lower().startswith(prefijo)), None)
        if coincidencia:
            alerta_destino_id = coincidencia["alerta_id"]
            texto_msg = partes[1] if len(partes) > 1 else texto_msg
    elif not alerta_destino_id and texto_msg.upper().startswith(("CHAT:", "RESPUESTA:", "APOYO:")):
        partes = texto_msg.split(":", 1)
        alertas_activas = await db_manager.obtener_todas_alertas(solo_activas=True)
        if alertas_activas:
            alerta_destino_id = alertas_activas[0]["alerta_id"]
            texto_msg = partes[1].strip() if len(partes) > 1 else texto_msg

    # CASO A: Comunicacion bidireccional hacia una alerta existente (Chat WhatsApp <-> App <-> COE)
    if alerta_destino_id:
        msg_guardado = await db_manager.agregar_mensaje_chat(
            alerta_destino_id,
            {
                "remitente_id": f"wa_{whatsapp_service.limpiar_numero(req_wa.telefono)}",
                "nombre_remitente": f"{req_wa.nombre_remitente} (WhatsApp)",
                "rol": "whatsapp",
                "mensaje": texto_msg,
                "origen_mesh": False
            }
        )
        await ws_manager.broadcast({
            "evento": "NUEVO_MENSAJE_CHAT",
            "canal": "WHATSAPP",
            "alerta_id": alerta_destino_id,
            "mensaje": msg_guardado
        })
        return {
            "modo": "CHAT_BIDIRECCIONAL_WHATSAPP",
            "alerta_id": alerta_destino_id,
            "mensaje_registrado": msg_guardado
        }

    # CASO B: Nuevo reporte SOS enviado por un vecino desde WhatsApp
    analisis_ia = ia_classifier.analizar_reporte(texto_msg, "sos_critico")
    tipo_detectado = analisis_ia.get("tipo_clasificado", "sos_critico")
    try:
        tipo_enum = TipoEmergencia(tipo_detectado)
    except ValueError:
        tipo_enum = TipoEmergencia.SOS_CRITICO

    nueva_alerta = AlertaCreate(
        usuario_id=f"wa_{whatsapp_service.limpiar_numero(req_wa.telefono)}",
        nombre_usuario=f"{req_wa.nombre_remitente} (WhatsApp)",
        distrito=req_wa.distrito or "Cayma",
        sector_referencia=f"Reportado vía WhatsApp (+{whatsapp_service.limpiar_numero(req_wa.telefono)})",
        latitud=req_wa.latitud if esta_en_arequipa_metropolitana(req_wa.latitud or -16.3425, req_wa.longitud or -71.5467) else -16.3425,
        longitud=req_wa.longitud if esta_en_arequipa_metropolitana(req_wa.latitud or -16.3425, req_wa.longitud or -71.5467) else -71.5467,
        tipo=tipo_enum,
        descripcion=f"[WhatsApp] {texto_msg}",
        nivel_bateria=100,
        origen_offline_mesh=False
    )
    resultado = await db_manager.guardar_alerta_redundante(
        nueva_alerta,
        confianza_ia=max(0.88, analisis_ia.get("confianza", 0.90)),
        indice_riesgo=analisis_ia.get("indice_riesgo_calor", 0.90)
    )
    wa_notif = await whatsapp_service.enviar_alerta_whatsapp(resultado, telefono_destino=req_wa.telefono)
    tg_notif = await telegram_service.publicar_alerta_canal(resultado)
    resultado["whatsapp_link"] = wa_notif["whatsapp_link"]
    resultado["whatsapp_notificado"] = True
    resultado["telegram_link"] = tg_notif["telegram_link"]

    await ws_manager.broadcast({
        "evento": "NUEVA_ALERTA",
        "canal": "WHATSAPP",
        "alerta": resultado,
        "whatsapp": wa_notif,
        "telegram": tg_notif
    })
    return {
        "modo": "NUEVA_ALERTA_DESDE_WHATSAPP",
        "alerta": resultado,
        "whatsapp_respuesta": wa_notif
    }

@router.patch("/{alerta_id}/despachar")
async def despachar_unidad_alerta(alerta_id: str, body: DespachoUnidadRequest):
    await db_manager.actualizar_estado_alerta(
        alerta_id,
        nuevo_estado=EstadoAlerta.EN_PROCESO.value,
        unidad=body.unidad
    )
    await ws_manager.broadcast({
        "evento": "UNIDAD_DESPACHADA",
        "alerta_id": alerta_id,
        "estado": EstadoAlerta.EN_PROCESO.value,
        "unidad": body.unidad
    })
    return {"alerta_id": alerta_id, "estado": EstadoAlerta.EN_PROCESO.value, "unidad_asignada": body.unidad}

@router.patch("/{alerta_id}/archivar")
async def archivar_alerta(alerta_id: str):
    await db_manager.actualizar_estado_alerta(
        alerta_id,
        nuevo_estado=EstadoAlerta.ARCHIVADA.value
    )
    await ws_manager.broadcast({
        "evento": "ALERTA_ARCHIVADA",
        "alerta_id": alerta_id,
        "estado": EstadoAlerta.ARCHIVADA.value
    })
    return {"alerta_id": alerta_id, "estado": EstadoAlerta.ARCHIVADA.value}

@router.get("/mapa-calor")
async def obtener_mapa_calor():
    puntos = await db_manager.obtener_puntos_persistentes()
    clima_actual = await obtener_riesgo_climatico_cayma()
    metricas_coe = {
        "total_activos": len(puntos),
        "en_atencion": sum(1 for p in puntos if p.get("estado") == EstadoAlerta.EN_PROCESO.value),
        "zona_critica_o_enjambre": sum(1 for p in puntos if p.get("en_zona_critica") or p.get("enjambre_confirmado")),
        "origen_mesh_offline": sum(1 for p in puntos if p.get("origen_offline_mesh")),
        "vecinos_a_salvo": len(db_manager.vecinos_a_salvo_local)
    }
    return {
        "zona": "Arequipa Metropolitana",
        "clima_y_torrenteras": clima_actual,
        "metricas_coe": metricas_coe,
        "vecinos_a_salvo": db_manager.vecinos_a_salvo_local[:25],
        "centros_seguridad": CENTROS_SEGURIDAD_AREQUIPA,
        "rutas_bloqueo_historico": RUTAS_HISTORIAL_BLOQUEO,
        "total_puntos": len(puntos),
        "puntos": puntos
    }

@router.post("/transcribir-voz")
async def clasificar_nota_voz_ia(req: NotaVozIaRequest):
    """
    Evidencia Multimedia Rapida: Clasifica con IA una nota de voz de 5 segundos transcrita desde el celular.
    """
    analisis = ia_classifier.analizar_reporte(req.transcripcion_voz, req.tipo_sugerido or "sos_critico")
    return {
        "transcripcion_voz": req.transcripcion_voz,
        "tipo_detectado": analisis["tipo_clasificado"],
        "confianza_ia": analisis["confianza"],
        "indice_riesgo": analisis["indice_riesgo_calor"],
        "motor_ia": analisis["motor_ia"],
        "accion_inmediata": analisis["accion_inmediata"]
    }

@router.post("/estoy-a-salvo")
async def reportar_estoy_a_salvo(req: EstoyASalvoRequest):
    """
    Boton Verde 'Estoy a Salvo' (Pase de Lista Familiar y Vecinal):
    Notifica a los 3 contactos de confianza por WhatsApp/SMS y registra al vecino en zona segura.
    """
    registro = await db_manager.registrar_vecino_a_salvo(req.model_dump())
    await ws_manager.broadcast({
        "evento": "VECINO_A_SALVO",
        "reporte": registro
    })
    return registro

@router.get("/estoy-a-salvo")
async def listar_vecinos_a_salvo():
    return {
        "total": len(db_manager.vecinos_a_salvo_local),
        "vecinos_a_salvo": db_manager.vecinos_a_salvo_local
    }

@router.post("/igp/simular-sismo")
async def disparar_alerta_sismica_igp(req: SimulacroSismoIgpRequest):
    """
    Activa una alerta sismica temprana del IGP (>= 4.5M) en Arequipa y envia a todos los usuarios
    la ruta hacia su zona segura mas cercana.
    """
    evento = activar_alerta_sismica_igp(
        magnitud=req.magnitud,
        epicentro=req.epicentro,
        profundidad_km=req.profundidad_km
    )
    await ws_manager.broadcast({
        "evento": "ALERTA_SISMICA_IGP",
        "sismo": evento
    })
    return evento

@router.post("/igp/desactivar-sismo")
async def limpiar_alerta_sismica_igp():
    desactivar_alerta_sismica_igp()
    await ws_manager.broadcast({"evento": "FIN_ALERTA_SISMICA_IGP"})
    return {"status": "monitoreo_normal"}

@router.get("/telegram/historial")
async def obtener_historial_telegram():
    return {
        "canal_oficial": settings.TELEGRAM_CHAT_ID,
        "total_publicados": len(telegram_service.historial_telegram),
        "historial": list(reversed(telegram_service.historial_telegram))
    }

@router.post("/telegram/webhook")
async def webhook_bot_telegram(request: Request):
    """
    Bot Oficial de Telegram Alerta Arequipa:
    - Procesa botones interactivos inline: [ 🚓 Despachar Unidad ] y [ ✅ Voy en apoyo ]
    - Procesa mensajes enviados al grupo/bot de Telegram.
    """
    raw = await request.json()

    # 1. Clic en botones interactivos del mensaje en Telegram (callback_query)
    if "callback_query" in raw:
        cb = raw["callback_query"]
        data_str = cb.get("data", "")
        usuario_tg = cb.get("from", {}).get("first_name", "Operador Telegram")
        if data_str.startswith("DESPACHAR:"):
            alerta_id = data_str.split(":", 1)[1]
            unidad = f"Patrulla Serenazgo (vía Telegram por {usuario_tg})"
            await db_manager.actualizar_estado_alerta(alerta_id, EstadoAlerta.EN_PROCESO.value, unidad=unidad)
            await ws_manager.broadcast({
                "evento": "UNIDAD_DESPACHADA",
                "canal": "TELEGRAM",
                "alerta_id": alerta_id,
                "unidad": unidad
            })
            return {"modo": "CALLBACK_TELEGRAM_DESPACHO", "alerta_id": alerta_id, "unidad": unidad}

        if data_str.startswith("APOYAR:"):
            alerta_id = data_str.split(":", 1)[1]
            res = await db_manager.registrar_voluntario_en_camino(
                alerta_id,
                voluntario_id=f"tg_{cb.get('from', {}).get('id', 'vecino')}",
                nombre_voluntario=f"{usuario_tg} (Telegram)"
            )
            await ws_manager.broadcast({
                "evento": "VOLUNTARIO_EN_CAMINO",
                "canal": "TELEGRAM",
                "alerta_id": alerta_id,
                "voluntarios_count": res["voluntarios_count"],
                "nombre_voluntario": f"{usuario_tg} (Telegram)"
            })
            return {"modo": "CALLBACK_TELEGRAM_APOYO", "alerta_id": alerta_id, "resultado": res}

    # 2. Mensaje de texto o ubicacion enviado al Bot de Telegram
    msg_tg = raw.get("message", {})
    texto = (msg_tg.get("text") or "").strip()
    autor = msg_tg.get("from", {}).get("first_name", "Vecino Telegram")
    loc = msg_tg.get("location", {})
    lat = float(loc.get("latitude", -16.3425))
    lng = float(loc.get("longitude", -71.5467))

    if not texto:
        return {"procesado": False}

    analisis = ia_classifier.analizar_reporte(texto, "sos_critico")
    try:
        tipo_enum = TipoEmergencia(analisis.get("tipo_clasificado", "sos_critico"))
    except ValueError:
        tipo_enum = TipoEmergencia.SOS_CRITICO

    nueva_alerta = AlertaCreate(
        usuario_id=f"tg_{msg_tg.get('from', {}).get('id', '01')}",
        nombre_usuario=f"{autor} (Telegram)",
        distrito="Cayma",
        sector_referencia="Canal Oficial Telegram Arequipa",
        latitud=lat if esta_en_arequipa_metropolitana(lat, lng) else -16.3425,
        longitud=lng if esta_en_arequipa_metropolitana(lat, lng) else -71.5467,
        tipo=tipo_enum,
        descripcion=f"[Telegram] {texto}",
        nivel_bateria=100
    )
    resultado = await db_manager.guardar_alerta_redundante(
        nueva_alerta,
        confianza_ia=max(0.88, analisis.get("confianza", 0.90)),
        indice_riesgo=analisis.get("indice_riesgo_calor", 0.90)
    )
    tg_notif = await telegram_service.publicar_alerta_canal(resultado)
    wa_notif = await whatsapp_service.enviar_alerta_whatsapp(resultado)
    resultado["telegram_link"] = tg_notif["telegram_link"]
    resultado["whatsapp_link"] = wa_notif["whatsapp_link"]
    resultado["whatsapp_notificado"] = True
    await ws_manager.broadcast({
        "evento": "NUEVA_ALERTA",
        "canal": "TELEGRAM",
        "alerta": resultado,
        "telegram": tg_notif,
        "whatsapp": wa_notif
    })
    return {"modo": "NUEVA_ALERTA_DESDE_TELEGRAM", "alerta": resultado, "telegram": tg_notif}

@router.get("/tomtom/estado")
async def estado_tomtom():
    return {
        "configured": tomtom_service.is_configured(),
        "provider": "TomTom Maps, Routing, Traffic & Search API",
    }


@router.get("/tomtom/reverse-geocode")
async def tomtom_reverse_geocode(
    lat: float = Query(..., description="Latitud GPS"),
    lng: float = Query(..., description="Longitud GPS"),
):
    if not tomtom_service.is_configured():
        raise HTTPException(status_code=503, detail="TOMTOM_API_KEY no configurada en el backend.")
    data = await tomtom_service.reverse_geocode(lat, lng)
    if data is None:
        raise HTTPException(status_code=502, detail="No se pudo obtener la dirección desde TomTom.")
    return data


@router.get("/tomtom/ruta")
async def tomtom_calcular_ruta(
    orig_lat: float = Query(..., description="Latitud de origen"),
    orig_lng: float = Query(..., description="Longitud de origen"),
    dest_lat: float = Query(..., description="Latitud de destino"),
    dest_lng: float = Query(..., description="Longitud de destino"),
    route_type: str = Query("fastest", description="fastest, shortest o eco"),
):
    ruta = await tomtom_service.calculate_route(orig_lat, orig_lng, dest_lat, dest_lng, route_type=route_type)
    if ruta is not None:
        return ruta

    # Fallback automatico a OSRM si TomTom no esta configurado o falla
    url_osrm = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{orig_lng},{orig_lat};{dest_lng},{dest_lat}?overview=full&geometries=geojson"
    )
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url_osrm)
        if resp.status_code == 200:
            routes = resp.json().get("routes") or []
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
    except Exception:
        pass

    raise HTTPException(status_code=502, detail="No se pudo calcular la ruta en TomTom ni en OSRM.")


@router.get("/tomtom/trafico")
async def tomtom_flujo_trafico(
    lat: float = Query(-16.3989, description="Latitud del tramo vial"),
    lng: float = Query(-71.5350, description="Longitud del tramo vial"),
):
    if not tomtom_service.is_configured():
        raise HTTPException(status_code=503, detail="TOMTOM_API_KEY no configurada en el backend.")
    data = await tomtom_service.flow_segment(lat, lng)
    if data is None:
        raise HTTPException(status_code=502, detail="No se pudo consultar el flujo de tráfico en TomTom.")
    return data


@router.get("/tomtom/incidentes")
async def tomtom_incidentes_trafico(
    bbox: str = Query("-71.6900,-16.5200,-71.3950,-16.2450", description="minLon,minLat,maxLon,maxLat"),
):
    if not tomtom_service.is_configured():
        raise HTTPException(status_code=503, detail="TOMTOM_API_KEY no configurada en el backend.")
    data = await tomtom_service.traffic_incidents(bbox=bbox)
    if data is None:
        raise HTTPException(status_code=502, detail="No se pudieron consultar incidentes viales en TomTom.")
    return {"total": len(data), "incidentes": data, "source": "TomTom Traffic Incidents API"}


@router.get("/tomtom/pois")
async def tomtom_buscar_pois(
    lat: float = Query(-16.3425, description="Latitud GPS"),
    lng: float = Query(-71.5467, description="Longitud GPS"),
    tipo: str = Query("all", description="hospital, policia, fuel, repair o all"),
    radio: int = Query(5000, ge=500, le=30000),
    limite: int = Query(10, ge=1, le=25),
):
    if not tomtom_service.is_configured():
        raise HTTPException(status_code=503, detail="TOMTOM_API_KEY no configurada en el backend.")
    pois = await tomtom_service.search_emergency_pois(lat, lng, poi_type=tipo, radius=radio, limit=limite)
    if pois is None:
        raise HTTPException(status_code=502, detail="No se pudieron consultar POIs en TomTom.")
    return {"total": len(pois), "pois": pois, "source": "TomTom Search POI API"}


@router.get("/health")
async def health_check():
    return {
        "status": "online",
        "ia_modelo_cargado": ia_classifier.fallback_model is not None,
        "firebase_conectado": db_manager.firebase_ready,
        "supabase_conectado": db_manager.supabase_ready,
        "tomtom_configurado": tomtom_service.is_configured(),
    }


