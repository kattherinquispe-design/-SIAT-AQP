package com.cayma.alertasos.sensors

import android.content.Context
import android.content.Intent
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.media.ToneGenerator
import android.net.Uri
import android.os.Build
import android.speech.tts.TextToSpeech
import android.telephony.SmsManager
import java.util.Locale
import kotlinx.coroutines.*

class RescateNocturnoManager(private val context: Context) {

    private val cameraManager = context.getSystemService(Context.CAMERA_SERVICE) as? CameraManager
    private var tts: TextToSpeech? = null
    private var ttsListo = false
    private var jobMorse: Job? = null
    var activo: Boolean = false
        private set

    init {
        tts = TextToSpeech(context) { status ->
            if (status == TextToSpeech.SUCCESS) {
                val res = tts?.setLanguage(Locale("es", "PE"))
                if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                    tts?.setLanguage(Locale("es", "ES"))
                }
                ttsListo = true
            }
        }
    }

    /**
     * Asistente de Voz Conversacional Manos Libres:
     * Cuando se detecta un fenomeno fuerte en la ubicacion en tiempo real del usuario,
     * le pregunta en voz alta: "¿Necesitas ayuda? Te encuentras en zona de riesgo."
     */
    fun hablarAlertaZonaDeRiesgo(nombreUsuario: String, fenomenoDetectado: String) {
        if (!ttsListo) return
        val mensajeVoz = "Atención $nombreUsuario. $fenomenoDetectado. Te encuentras en zona de riesgo. ¿Necesitas ayuda? Responde SÍ para enviar tu alerta de emergencia a tus contactos seleccionados."
        tts?.speak(mensajeVoz, TextToSpeech.QUEUE_FLUSH, null, "alerta_voz_sos")
    }

    /**
     * Activa o desactiva el Modo Rescate Nocturno:
     * Parpadea el flash de la camara en Codigo Morse S-O-S (··· --- ···)
     * y emite un pitido agudo de alta frecuencia para ser ubicado bajo escombros o de noche.
     */
    fun alternarRescateNocturno(scope: CoroutineScope, onCambioEstado: (Boolean) -> Unit) {
        if (activo) {
            detener()
            onCambioEstado(false)
            return
        }
        activo = true
        onCambioEstado(true)

        // Patron Morse S-O-S: 3 cortos (180ms), 3 largos (450ms), 3 cortos (180ms)
        val patronMorse = listOf(180L, 180L, 180L, 450L, 450L, 450L, 180L, 180L, 180L)
        jobMorse = scope.launch(Dispatchers.Default) {
            val toneGen = try {
                ToneGenerator(AudioManager.STREAM_ALARM, 100)
            } catch (_: Exception) {
                null
            }
            val camId = try {
                cameraManager?.cameraIdList?.firstOrNull()
            } catch (_: Exception) {
                null
            }

            try {
                while (isActive && activo) {
                    for (duracion in patronMorse) {
                        if (!isActive || !activo) break
                        cambiarLinterna(camId, true)
                        try {
                            toneGen?.startTone(ToneGenerator.TONE_CDMA_EMERGENCY_RINGBACK, duracion.toInt())
                        } catch (_: Exception) {}
                        delay(duracion)
                        cambiarLinterna(camId, false)
                        delay(200L)
                    }
                    delay(650L)
                }
            } finally {
                cambiarLinterna(camId, false)
                try {
                    toneGen?.release()
                } catch (_: Exception) {}
            }
        }
    }

    private fun cambiarLinterna(cameraId: String?, encender: Boolean) {
        if (cameraId == null) return
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                cameraManager?.setTorchMode(cameraId, encender)
            }
        } catch (_: Exception) {}
    }

    fun detener() {
        activo = false
        jobMorse?.cancel()
        jobMorse = null
        val camId = try {
            cameraManager?.cameraIdList?.firstOrNull()
        } catch (_: Exception) {
            null
        }
        cambiarLinterna(camId, false)
    }

    companion object {
        /**
         * Modo 2G sin Internet: Envia SMS de emergencia con coordenadas GPS, bateria y ficha medica
         * a los contactos familiares o al numero receptor del COE cuando colapsan los datos 4G/5G.
         */
        fun enviarSmsEmergencia2G(
            context: Context,
            contactosCsv: String,
            mensajeSms: String,
            abrirAppMensajesSiFalla: Boolean = true
        ): Boolean {
            val destinos = contactosCsv.split(",")
                .map { it.trim().replace(" ", "") }
                .filter { it.length >= 6 }
                .ifEmpty { listOf("51959000111") }

            var enviadoDirecto = false
            try {
                @Suppress("DEPRECATION")
                val smsManager = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    context.getSystemService(SmsManager::class.java) ?: SmsManager.getDefault()
                } else {
                    SmsManager.getDefault()
                }
                for (num in destinos.take(3)) {
                    smsManager.sendTextMessage(num, null, mensajeSms.take(158), null, null)
                }
                enviadoDirecto = true
            } catch (_: Exception) {
                if (abrirAppMensajesSiFalla) {
                    try {
                        val uri = Uri.parse("smsto:${destinos.joinToString(";")}?body=${Uri.encode(mensajeSms)}")
                        val intent = Intent(Intent.ACTION_SENDTO, uri).apply {
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                        context.startActivity(intent)
                    } catch (_: Exception) {}
                }
            }
            return enviadoDirecto
        }
    }
}
