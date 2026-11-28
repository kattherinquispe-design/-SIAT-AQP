import urllib.parse
from datetime import datetime, timezone
import httpx
from app.core.config import settings


class TelegramService:
    """
    Bot de Telegram + Canal Oficial de Alertas Arequipa (100% Gratis e Ilimitado):
    - Publica cada alerta con enlace de mapa interactivo, ficha medica y botones inline:
      [ 🚓 Despachar Unidad ]  [ ✅ Voy en apoyo ]  [ 📍 Mapa GPS ]
    - Procesa callbacks de los botones y mensajes entrantes desde Telegram.
    """

    def __init__(self):
        self.historial_telegram: list[dict] = []

    def formatear_mensaje_telegram(self, alerta: dict) -> str:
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

        tipo_sangre = alerta.get("tipo_sangre") or "No especificado"
        alergias = alerta.get("alergias_condiciones") or "Ninguna"
        vulnerable = alerta.get("persona_vulnerable_hogar") or "Ninguna"
        ficha_txt = f"\n🏥 *Ficha Médica:* Sangre {tipo_sangre} | Vulnerable: {vulnerable} | Alergias: {alergias}"

        extra_media = ""
        if alerta.get("audio_transcripcion"):
            extra_media += f"\n🎙️ *Nota de Voz IA:* \"{alerta['audio_transcripcion']}\""
        if alerta.get("tiene_foto") or alerta.get("foto_base64"):
            extra_media += "\n📸 *Evidencia Fotográfica:* Adjunta en el panel COE"

        return (
            f"🚨 *CANAL OFICIAL ALERTA AREQUIPA — {tipo}* 🚨\n"
            f"• *Código:* `#{alerta_id}`\n"
            f"• *Ciudadano:* {nombre}\n"
            f"• *Ubicación:* {distrito} ({sector})\n"
            f"• *Reporte:* {desc}"
            f"{ficha_txt}"
            f"{extra_media}\n"
            f"• *Batería:* {bateria}%\n"
            f"📍 [Abrir Ubicación Exacta en Google Maps]({maps_url})"
        )

    def generar_link_compartir(self, alerta: dict) -> str:
        lat = alerta.get("latitud", alerta.get("lat", -16.3425))
        lng = alerta.get("longitud", alerta.get("lng", -71.5467))
        maps_url = f"https://maps.google.com/?q={lat},{lng}"
        texto = (
            f"🚨 ALERTA AREQUIPA ({str(alerta.get('tipo', 'SOS')).upper()}) - "
            f"{alerta.get('nombre_usuario', 'Vecino')} en {alerta.get('distrito', 'Cayma')}: "
            f"{alerta.get('descripcion', '')}"
        )
        return f"https://t.me/share/url?url={urllib.parse.quote(maps_url)}&text={urllib.parse.quote(texto)}"

    async def publicar_alerta_canal(self, alerta: dict) -> dict:
        texto = self.formatear_mensaje_telegram(alerta)
        share_link = self.generar_link_compartir(alerta)
        alerta_id = str(alerta.get("alerta_id", ""))
        lat = alerta.get("latitud", alerta.get("lat", -16.3425))
        lng = alerta.get("longitud", alerta.get("lng", -71.5467))

        botones_inline = {
            "inline_keyboard": [
                [
                    {"text": "🚓 Despachar Unidad", "callback_data": f"DESPACHAR:{alerta_id}"},
                    {"text": "✅ Voy en apoyo", "callback_data": f"APOYAR:{alerta_id}"}
                ],
                [
                    {"text": "📍 Ver Mapa Interactivo", "url": f"https://maps.google.com/?q={lat},{lng}"}
                ]
            ]
        }

        estado = "LINK_TELEGRAM_LISTO"
        enviado_api = False

        if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
            api_base = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"
            try:
                async with httpx.AsyncClient(timeout=3.5) as client:
                    resp = await client.post(
                        f"{api_base}/sendMessage",
                        json={
                            "chat_id": settings.TELEGRAM_CHAT_ID,
                            "text": texto,
                            "parse_mode": "Markdown",
                            "reply_markup": botones_inline
                        }
                    )
                    if resp.status_code == 200:
                        estado = "PUBLICADO_EN_CANAL_TELEGRAM"
                        enviado_api = True
                        await client.post(
                            f"{api_base}/sendLocation",
                            json={
                                "chat_id": settings.TELEGRAM_CHAT_ID,
                                "latitude": lat,
                                "longitude": lng
                            }
                        )
            except Exception:
                pass

        registro = {
            "alerta_id": alerta_id,
            "canal": settings.TELEGRAM_CHAT_ID,
            "mensaje": texto,
            "telegram_link": share_link,
            "botones_interactivos": ["🚓 Despachar Unidad", "✅ Voy en apoyo", "📍 Ver Mapa Interactivo"],
            "estado_envio": estado,
            "enviado_automatico": enviado_api,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        self.historial_telegram.append(registro)
        if len(self.historial_telegram) > 100:
            self.historial_telegram = self.historial_telegram[-100:]
        return registro


telegram_service = TelegramService()
