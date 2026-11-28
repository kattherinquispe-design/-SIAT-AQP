package com.cayma.alertasos.network

import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.*

data class RegistroRequest(
    val nombre_completo: String,
    val telefono: String,
    val password: String,
    val distrito: String,
    val sector_referencia: String,
    val latitud: Double,
    val longitud: Double,
    val tipo_sangre: String = "O+",
    val alergias_condiciones: String = "Ninguna",
    val persona_vulnerable_hogar: String = "Ninguna",
    val contactos_emergencia: String = ""
)

data class LoginRequest(
    val telefono: String,
    val password: String
)

data class UsuarioApiResponse(
    val usuario_id: String,
    val nombre_completo: String,
    val telefono: String,
    val distrito: String,
    val sector_referencia: String,
    val latitud: Double,
    val longitud: Double,
    val nodo_guardado: String,
    val tipo_sangre: String? = "O+",
    val alergias_condiciones: String? = "Ninguna",
    val persona_vulnerable_hogar: String? = "Ninguna",
    val contactos_emergencia: String? = ""
)

data class AlertaRequest(
    val usuario_id: String,
    val nombre_usuario: String,
    val distrito: String,
    val sector_referencia: String,
    val latitud: Double,
    val longitud: Double,
    val tipo: String,
    val descripcion: String,
    val nivel_bateria: Int,
    val origen_offline_mesh: Boolean = false,
    val riesgo_sensor_verificado: Boolean = true,
    val tipo_sangre: String = "O+",
    val alergias_condiciones: String = "Ninguna",
    val persona_vulnerable_hogar: String = "Ninguna",
    val contactos_emergencia: String = "",
    val foto_base64: String? = null,
    val audio_transcripcion: String? = null
)

data class AlertaResponse(
    val alerta_id: String,
    val estado: String,
    val confianza_ia: Double,
    val nodo_guardado: String,
    val voluntarios_count: Int = 0,
    val whatsapp_link: String? = null,
    val whatsapp_notificado: Boolean = false,
    val telegram_link: String? = null,
    val sms_2g_uri: String? = null,
    val zona_segura_cercana: String? = null
)

data class PuntoAlertaMapa(
    val alerta_id: String = "",
    val usuario_id: String = "",
    val nombre_usuario: String = "Vecino Arequipa",
    val distrito: String = "Arequipa",
    val sector_referencia: String = "",
    val lat: Double,
    val lng: Double,
    val intensidad: Double,
    val categoria: String,
    val descripcion: String = "",
    val estado: String = "ACTIVA",
    val origen_offline_mesh: Boolean = false,
    val voluntarios_count: Int = 0,
    val tipo_sangre: String = "O+",
    val alergias_condiciones: String = "Ninguna",
    val persona_vulnerable_hogar: String = "Ninguna",
    val tiene_foto: Boolean = false,
    val audio_transcripcion: String? = null,
    val zona_segura_cercana: String? = null,
    val whatsapp_link: String? = null,
    val telegram_link: String? = null
)

data class ZonaSeguraRecomendadaInfo(
    val nombre: String = "Plaza Principal de Cayma",
    val distrito: String = "Cayma",
    val lat: Double = -16.3418,
    val lng: Double = -71.5459,
    val distancia_m: Double = 0.0
)

data class SismoRegionalInfo(
    val hay_sismo_reciente: Boolean = false,
    val magnitud: Double = 0.0,
    val epicentro: String = "",
    val distancia_cayma_km: Double = 0.0,
    val zona_segura_recomendada: ZonaSeguraRecomendadaInfo? = null
)

data class AlertaFenomenoNaturalDto(
    val tipo: String = "",
    val severidad: String = "ALTA",
    val titulo: String = "",
    val accion: String = "",
    val fuente_api: String = ""
)

data class HidrologiaRiosInfo(
    val caudal_rio_chili_m3s: Double = 18.4,
    val alerta_desborde_hidrologico: Boolean = false,
    val nivel_hidrologico: String = "NORMAL"
)

data class ActividadVolcanicaInfo(
    val pm10_ceniza_ugm3: Double = 24.0,
    val so2_volcanico_ugm3: Double = 3.8,
    val alerta_ceniza_volcanica: Boolean = false,
    val estado_volcanico: String = "ESTABLE (Verde)"
)

data class ClimaInfo(
    val precipitacion_mm: Double = 0.0,
    val temperatura_c: Double = 18.5,
    val rafagas_viento_kmh: Double = 18.0,
    val indice_uv_max: Double = 11.0,
    val alerta_torrenteras: String = "BAJO",
    val riesgo_activo_detectado: Boolean = false,
    val resumen_alerta_activa: String? = null,
    val alertas_tempranas_activas: List<AlertaFenomenoNaturalDto>? = null,
    val sismo_regional: SismoRegionalInfo? = null,
    val hidrologia_rios: HidrologiaRiosInfo? = null,
    val actividad_volcanica: ActividadVolcanicaInfo? = null
)

data class CentroSaludTiempoRealDto(
    val nombre: String,
    val subtipo: String = "Centro de Salud MINSA",
    val distrito: String = "Arequipa",
    val direccion: String = "",
    val telefono: String = "106 (SAMU)",
    val atencion_24h: Boolean = true,
    val lat: Double,
    val lng: Double,
    val distancia_m: Double = 0.0,
    val distancia_km: Double = 0.0,
    val eta_estimado_min: Int = 5,
    val google_maps_url: String? = null,
    val whatsapp_link: String? = null
)

data class DirectorioSaludResponseDto(
    val total_encontrados: Int = 0,
    val hospital_mas_cercano: CentroSaludTiempoRealDto? = null,
    val centros_salud: List<CentroSaludTiempoRealDto> = emptyList()
)

data class MapaCalorResponse(
    val zona: String,
    val clima_y_torrenteras: ClimaInfo?,
    val total_puntos: Int,
    val puntos: List<PuntoAlertaMapa>
)

data class ApoyoRequest(
    val voluntario_id: String,
    val nombre_voluntario: String,
    val latitud_voluntario: Double?,
    val longitud_voluntario: Double?
)

data class ApoyoResponse(
    val alerta_id: String,
    val voluntarios_count: Int
)

data class MensajeChatDto(
    val mensaje_id: String = "",
    val remitente_id: String,
    val nombre_remitente: String,
    val rol: String,
    val mensaje: String,
    val origen_mesh: Boolean = false,
    val timestamp: String = "",
    val whatsapp_link: String? = null
)

data class ListaChatResponse(
    val alerta_id: String,
    val mensajes: List<MensajeChatDto>
)

data class EstoyASalvoRequestDto(
    val usuario_id: String,
    val nombre_usuario: String,
    val telefono: String,
    val distrito: String,
    val latitud: Double,
    val longitud: Double,
    val nivel_bateria: Int,
    val contactos_emergencia: String,
    val mensaje: String = "¡Estoy a salvo y en zona segura!"
)

data class EstoyASalvoResponseDto(
    val reporte_id: String,
    val zona_segura_cercana: String,
    val distancia_zona_segura_m: Double,
    val whatsapp_familiar_link: String? = null
)

data class NotaVozIaRequestDto(
    val transcripcion_voz: String,
    val tipo_sugerido: String = "sos_critico"
)

data class NotaVozIaResponseDto(
    val tipo_detectado: String,
    val confianza_ia: Double,
    val accion_inmediata: String
)

interface SosApiService {
    @POST("/api/v1/alertas/auth/registro")
    suspend fun registrarUsuario(@Body req: RegistroRequest): UsuarioApiResponse

    @POST("/api/v1/alertas/auth/login")
    suspend fun iniciarSesion(@Body req: LoginRequest): UsuarioApiResponse

    @POST("/api/v1/alertas/sos")
    suspend fun enviarAlerta(@Body alerta: AlertaRequest): AlertaResponse

    @POST("/api/v1/alertas/estoy-a-salvo")
    suspend fun reportarEstoyASalvo(@Body req: EstoyASalvoRequestDto): EstoyASalvoResponseDto

    @POST("/api/v1/alertas/transcribir-voz")
    suspend fun clasificarNotaVoz(@Body req: NotaVozIaRequestDto): NotaVozIaResponseDto

    @GET("/api/v1/alertas/mapa-calor")
    suspend fun obtenerMapaCalor(): MapaCalorResponse

    @GET("/api/v1/alertas/centros-salud")
    suspend fun obtenerCentrosSalud(
        @Query("lat") lat: Double,
        @Query("lng") lng: Double,
        @Query("busqueda") busqueda: String? = null
    ): DirectorioSaludResponseDto

    @POST("/api/v1/alertas/{alertaId}/apoyar")
    suspend fun confirmarAyudaEnCamino(
        @Path("alertaId") alertaId: String,
        @Body req: ApoyoRequest
    ): ApoyoResponse

    @GET("/api/v1/alertas/{alertaId}/chat")
    suspend fun obtenerChat(@Path("alertaId") alertaId: String): ListaChatResponse

    @POST("/api/v1/alertas/{alertaId}/chat")
    suspend fun enviarMensajeChat(
        @Path("alertaId") alertaId: String,
        @Body req: MensajeChatDto
    ): MensajeChatDto

    companion object {
        // 10.0.2.2 apunta a localhost de tu PC desde el emulador Android.
        // Si usas celular fisico por USB/Wi-Fi, cambia por la IP local de tu PC (ej. http://192.168.1.X:8000/)
        private const val BASE_URL = "http://10.0.2.2:8000/"

        fun create(): SosApiService {
            return Retrofit.Builder()
                .baseUrl(BASE_URL)
                .addConverterFactory(GsonConverterFactory.create())
                .build()
                .create(SosApiService::class.java)
        }
    }
}
