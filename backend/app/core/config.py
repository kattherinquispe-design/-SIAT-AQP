from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    APP_NAME: str = "AlertaCayma-API"
    ENVIRONMENT: str = "development"
    FIREBASE_CREDENTIALS_PATH: str = "firebase-adminsdk.json"
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    CONFIDENCE_THRESHOLD: float = 0.80

    # Integracion WhatsApp (Meta Cloud API / Evolution API / CallMeBot / Enlace Directo)
    WHATSAPP_ENABLED: bool = True
    WHATSAPP_API_URL: str = ""          # Ej: https://graph.facebook.com/v20.0/<PHONE_ID>/messages o URL Evolution API
    WHATSAPP_API_TOKEN: str = ""        # Bearer Token de Meta Cloud API o API Key
    WHATSAPP_VERIFY_TOKEN: str = "alerta_cayma_whatsapp_2026"
    WHATSAPP_COE_NUMBER: str = "51959000111"  # Numero receptor de Serenazgo / Red Vecinal Arequipa
    WHATSAPP_CALLMEBOT_APIKEY: str = ""       # Opcional para envio gratuito con CallMeBot

    # Integracion Bot de Telegram + Canal Oficial Alertas Arequipa (100% Gratis)
    TELEGRAM_BOT_TOKEN: str = ""              # Token de @BotFather
    TELEGRAM_CHAT_ID: str = "@AlertaArequipaCOE"  # ID de grupo/canal de Serenazgo y vecinos

    # Integracion TomTom Maps / Routing / Traffic / Search API
    TOMTOM_API_KEY: str = ""                  # Clave de TomTom Developer (https://developer.tomtom.com/)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8-sig", extra="ignore")

settings = Settings()