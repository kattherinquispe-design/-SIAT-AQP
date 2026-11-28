from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum

class TipoEmergencia(str, Enum):
    SISMO = "sismo"
    INCENDIO = "incendio"
    DESLIZAMIENTO = "deslizamiento"
    MEDICA = "medica"
    SEGURIDAD = "seguridad"
    SOS_CRITICO = "sos_critico"

class EstadoAlerta(str, Enum):
    ACTIVA = "ACTIVA"
    EN_PROCESO = "EN_PROCESO"
    ARCHIVADA = "ARCHIVADA"

class UsuarioRegistroRequest(BaseModel):
    nombre_completo: str = Field(..., min_length=3)
    telefono: str = Field(..., min_length=6)
    password: str = Field(..., min_length=4)
    distrito: str
    sector_referencia: str
    latitud: float
    longitud: float
    # Ficha Medica de Emergencia y Contactos Familiares
    tipo_sangre: Optional[str] = "O+"
    alergias_condiciones: Optional[str] = "Ninguna"
    persona_vulnerable_hogar: Optional[str] = "Ninguna"
    contactos_emergencia: Optional[str] = ""

class UsuarioLoginRequest(BaseModel):
    telefono: str
    password: str

class UsuarioResponse(BaseModel):
    usuario_id: str
    nombre_completo: str
    telefono: str
    distrito: str
    sector_referencia: str
    latitud: float
    longitud: float
    nodo_guardado: str
    tipo_sangre: Optional[str] = "O+"
    alergias_condiciones: Optional[str] = "Ninguna"
    persona_vulnerable_hogar: Optional[str] = "Ninguna"
    contactos_emergencia: Optional[str] = ""

class AlertaCreate(BaseModel):
    usuario_id: str
    nombre_usuario: Optional[str] = "Vecino Arequipa"
    distrito: Optional[str] = "Arequipa"
    sector_referencia: Optional[str] = ""
    latitud: float = Field(..., ge=-90, le=90)
    longitud: float = Field(..., ge=-180, le=180)
    tipo: TipoEmergencia
    descripcion: Optional[str] = ""
    nivel_bateria: int = Field(..., ge=0, le=100)
    origen_offline_mesh: bool = False
    riesgo_sensor_verificado: bool = True
    # Ficha Medica adjunta al SOS
    tipo_sangre: Optional[str] = "O+"
    alergias_condiciones: Optional[str] = "Ninguna"
    persona_vulnerable_hogar: Optional[str] = "Ninguna"
    contactos_emergencia: Optional[str] = ""
    # Evidencia Multimedia Rapida (Foto + Nota de Voz IA)
    foto_base64: Optional[str] = None
    audio_transcripcion: Optional[str] = None

class AlertaResponse(AlertaCreate):
    alerta_id: str
    estado: EstadoAlerta = EstadoAlerta.ACTIVA
    confianza_ia: float
    nodo_guardado: str
    voluntarios_count: int = 0
    timestamp: datetime
    whatsapp_link: Optional[str] = None
    whatsapp_notificado: bool = False
    telegram_link: Optional[str] = None
    sms_2g_uri: Optional[str] = None
    zona_segura_cercana: Optional[str] = None

class ApoyoVoluntarioRequest(BaseModel):
    voluntario_id: str
    nombre_voluntario: str
    latitud_voluntario: Optional[float] = None
    longitud_voluntario: Optional[float] = None

class MensajeChatRequest(BaseModel):
    remitente_id: str
    nombre_remitente: str
    rol: str = "vecino"  # "afectado" o "vecino"
    mensaje: str = Field(..., min_length=1, max_length=500)
    origen_mesh: bool = False

class DespachoUnidadRequest(BaseModel):
    unidad: str = Field(..., min_length=2, max_length=120)

class WhatsAppIncomingRequest(BaseModel):
    telefono: str = Field(..., min_length=6)
    nombre_remitente: Optional[str] = "Vecino WhatsApp"
    mensaje: str = Field(..., min_length=1, max_length=1000)
    alerta_id: Optional[str] = None
    latitud: Optional[float] = -16.3425
    longitud: Optional[float] = -71.5467
    distrito: Optional[str] = "Cayma"

class NotaVozIaRequest(BaseModel):
    transcripcion_voz: str = Field(..., min_length=2, max_length=1000)
    tipo_sugerido: Optional[str] = "sos_critico"

class EstoyASalvoRequest(BaseModel):
    usuario_id: str
    nombre_usuario: str
    telefono: Optional[str] = ""
    distrito: Optional[str] = "Cayma"
    latitud: float
    longitud: float
    nivel_bateria: int = Field(default=85, ge=0, le=100)
    contactos_emergencia: Optional[str] = ""
    mensaje: Optional[str] = "¡Estoy a salvo y en zona segura!"

class SimulacroSismoIgpRequest(BaseModel):
    magnitud: float = Field(default=5.4, ge=3.0, le=9.5)
    epicentro: str = "18 km SO de Cayma, Arequipa"
    profundidad_km: float = 24.0

class SimulacroFenomenoNaturalRequest(BaseModel):
    tipo_fenomeno: str = Field(default="lluvia_huaico")  # sismo, lluvia_huaico, ceniza_volcanica, tormenta_electrica, helada_viento
    latitud: float = -16.3425
    longitud: float = -71.5467
