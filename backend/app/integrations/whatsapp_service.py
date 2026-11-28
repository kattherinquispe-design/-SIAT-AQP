import urllib.parse
from datetime import datetime, timezone
import httpx
from app.core.config import settings


class WhatsAppService:
    """
    Servicio de integracion bidireccional con WhatsApp para Alerta Arequipa / Cayma:
    1. Genera enlaces universales wa.me con mensaje formateado y pin de Google Maps.
    2. Envia notificaciones automaticas por API (Meta WhatsApp Cloud API, Evolution API o CallMeBot).
    3. Procesa mensajes entrantes desde WhatsApp (Webhook) para crear alertas SOS o responder al chat vecinal.
    """

    def __init__(self):
        self.historial_notificaciones: list[dict] = []

    def limpiar_numero(self, numero: str) -> str:
        solo_digitos = "".join(ch for ch in (numero or "") if ch.isdigit())
        if len(solo_digitos) == 9 and solo_digitos.startswith("9"):
            return f"51{solo_digitos}"
        return solo_digitos or settings.WHATSAPP_COE_NUMBER

    def formatear_mensaje_alerta(self, alerta: dict) -> str:
        tipo = str(alerta.get("tipo", "EMERGENCIA")).upper()
        nombre = alerta.get("nombre_usuario", "Vecino Arequipa")
        distrito = alerta.get("distrito", "Cayma")
        sector = alerta.get("sector_referencia") or alerta.get("zona_cercana") or "Arequipa"
        desc = alerta.get("descripcion") or "Solicito apoyo inmediato"
        lat = alerta.get("latitud", alerta.get("lat", -16.3425))
        lng = alerta.get("longitud", alerta.get("lng", -71.5467))
        bateria = alerta.get("nivel_bateria", 100)
        alerta_id = str(alerta.get("alerta_id", ""))[:8]
        maps_url = f"https://maps.google.com/?q={lat},{lng}"

        return (
            f"🚨 *ALERTA SOS AREQUIPA ({tipo})* 🚨\n"
            f"• *ID:* #{alerta_id}\n"
            f"• *Reporta:* {nombre}\n"
            f"• *Distrito:* {distrito} ({sector})\n"
            f"• *Detalle:* {desc}\n"
            f"• *Batería móvil:* {bateria}%\n"
            f"📍 *Ubicación GPS:* {maps_url}\n"
            f"💬 _Responde a este mensaje para comunicarte con el afectado y el COE._"
        )

    def generar_link_whatsapp(self, texto: str, telefono_destino: str | None = None) -> str:
        destino = self.limpiar_numero(telefono_destino or settings.WHATSAPP_COE_NUMBER)
        encoded = urllib.parse.quote(texto)
        return f"https://wa.me/{destino}?text={encoded}"

    def generar_link_alerta(self, alerta: dict, telefono_destino: str | None = None) -> str:
        texto = self.formatear_mensaje_alerta(alerta)
        return self.generar_link_whatsapp(texto, telefono_destino)

    def generar_link_chat(self, alerta: dict, mensaje_chat: str, nombre_remitente: str, telefono_destino: str | None = None) -> str:
        alerta_id = str(alerta.get("alerta_id", ""))[:8]
        tipo = str(alerta.get("tipo", "SOS")).upper()
        lat = alerta.get("latitud", alerta.get("lat", -16.3425))
        lng = alerta.get("longitud", alerta.get("lng", -71.5467))
        maps_url = f"https://maps.google.com/?q={lat},{lng}"
        texto = (
            f"💬 *CHAT DE EMERGENCIA #{alerta_id} ({tipo})*\n"
            f"*{nombre_remitente}:* {mensaje_chat}\n"
            f"📍 Mapa: {maps_url}"
        )
        return self.generar_link_whatsapp(texto, telefono_destino)

    async def enviar_alerta_whatsapp(self, alerta: dict, telefono_destino: str | None = None) -> dict:
        destino = self.limpiar_numero(telefono_destino or settings.WHATSAPP_COE_NUMBER)
        texto = self.formatear_mensaje_alerta(alerta)
        wa_link = self.generar_link_whatsapp(texto, destino)
        estado_envio = "ENLACE_DIRECTO_LISTO"
        enviado_api = False

        # 1. Envio automatico via Meta WhatsApp Cloud API o Evolution API si esta configurado
        if settings.WHATSAPP_API_URL and settings.WHATSAPP_API_TOKEN:
            try:
                async with httpx.AsyncClient(timeout=3.5) as client:
                    headers = {
                        "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
                        "Content-Type": "application/json"
                    }
                    payload = {
                        "messaging_product": "whatsapp",
                        "to": destino,
                        "type": "text",
                        "text": {"preview_url": True, "body": texto}
                    }
                    resp = await client.post(settings.WHATSAPP_API_URL, json=payload, headers=headers)
                    if resp.status_code in (200, 201):
                        estado_envio = "ENVIADO_CLOUD_API"
                        enviado_api = True
            except Exception:
                pass

        # 2. Envio alternativo gratuito via CallMeBot si se configuro API Key
        if not enviado_api and settings.WHATSAPP_CALLMEBOT_APIKEY:
            try:
                async with httpx.AsyncClient(timeout=3.5) as client:
                    url_cmb = (
                        f"https://api.callmebot.com/whatsapp.php?"
                        f"phone={destino}&text={urllib.parse.quote(texto)}&apikey={settings.WHATSAPP_CALLMEBOT_APIKEY}"
                    )
                    resp = await client.get(url_cmb)
                    if resp.status_code == 200:
                        estado_envio = "ENVIADO_CALLMEBOT"
                        enviado_api = True
            except Exception:
                pass

        registro = {
            "alerta_id": alerta.get("alerta_id"),
            "telefono_destino": destino,
            "mensaje": texto,
            "whatsapp_link": wa_link,
            "estado_envio": estado_envio,
            "enviado_automatico": enviado_api,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        self.historial_notificaciones.append(registro)
        if len(self.historial_notificaciones) > 100:
            self.historial_notificaciones = self.historial_notificaciones[-100:]
        return registro


whatsapp_service = WhatsAppService()
