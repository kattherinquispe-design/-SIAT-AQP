package com.cayma.alertasos.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.cayma.alertasos.data.PerfilCiudadano
import com.cayma.alertasos.data.SessionManager
import com.cayma.alertasos.location.ArequipaGeoData
import com.cayma.alertasos.network.LoginRequest
import com.cayma.alertasos.network.RegistroRequest
import com.cayma.alertasos.network.SosApiService
import kotlinx.coroutines.launch
import java.util.UUID

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PantallaAutenticacionArequipa(
    apiService: SosApiService,
    latGpsActual: Double,
    lngGpsActual: Double,
    onAutenticado: (PerfilCiudadano) -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var modoRegistro by remember { mutableStateOf(false) }

    var nombreCompleto by remember { mutableStateOf("") }
    var telefono by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var mostrarPassword by remember { mutableStateOf(false) }
    var distritoSeleccionado by remember { mutableStateOf("Cayma") }
    var sectorReferencia by remember { mutableStateOf("") }
    var expandirDistritos by remember { mutableStateOf(false) }

    // Ficha Medica de Emergencia (Opcional) + 3 Contactos de Confianza
    var tipoSangre by remember { mutableStateOf("O+") }
    var alergiasCondiciones by remember { mutableStateOf("") }
    var personaVulnerableHogar by remember { mutableStateOf("Ninguna") }
    var contactosEmergencia by remember { mutableStateOf("") }

    var cargando by remember { mutableStateOf(false) }
    var mensajeError by remember { mutableStateOf<String?>(null) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(FondoHielo)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp, vertical = 16.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        // =========================================================================
        // CABECERA INSTITUCIONAL PROFESIONAL (COER AREQUIPA / CAYMA)
        // =========================================================================
        Card(
            shape = RoundedCornerShape(20.dp),
            colors = CardDefaults.cardColors(containerColor = AzulOscuroTexto),
            elevation = CardDefaults.cardElevation(defaultElevation = 6.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(bottom = 14.dp)
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(
                        Brush.horizontalGradient(
                            colors = listOf(Color(0xFF07172B), Color(0xFF0F3156))
                        )
                    )
                    .padding(18.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Surface(
                        color = RojoInfrarrojo,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.size(48.dp)
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                imageVector = Icons.Default.Warning,
                                contentDescription = "SOS",
                                tint = Color.White,
                                modifier = Modifier.size(26.dp)
                            )
                        }
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "ALERTA CAYMA • COER AREQUIPA",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.ExtraBold,
                            color = Color.White
                        )
                        Text(
                            text = "Red Oficial de Respuesta Temprana Multi-Riesgo",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFFBAE6FD)
                        )
                    }
                }

                Spacer(Modifier.height(12.dp))

                // Chips de capacidades conectadas
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf(
                        "📲 WhatsApp + Telegram",
                        "📡 Red Mesh & SMS 2G",
                        "🌋 IGP / SENAMHI",
                        "🏥 Ficha Médica SOS"
                    ).forEach { badge ->
                        Surface(
                            color = Color(0xFF1E3A5F),
                            shape = RoundedCornerShape(8.dp),
                            border = BorderStroke(1.dp, Color(0xFF38BDF8).copy(alpha = 0.35f))
                        ) {
                            Text(
                                text = badge,
                                style = MaterialTheme.typography.labelSmall,
                                color = Color(0xFFE0F2FE),
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                            )
                        }
                    }
                }
            }
        }

        // =========================================================================
        // SELECTOR SEGMENTADO PROFESIONAL: INICIAR SESION vs REGISTRO CIUDADANO
        // =========================================================================
        Surface(
            color = SuperficieBlanca,
            shape = RoundedCornerShape(14.dp),
            border = BorderStroke(1.dp, CelesteMedio),
            modifier = Modifier
                .fillMaxWidth()
                .padding(bottom = 14.dp)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(4.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Button(
                    onClick = {
                        modoRegistro = false
                        mensajeError = null
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (!modoRegistro) AzulPrincipal else Color.Transparent,
                        contentColor = if (!modoRegistro) Color.White else GrisTextoSecundario
                    ),
                    shape = RoundedCornerShape(10.dp),
                    elevation = ButtonDefaults.buttonElevation(defaultElevation = 0.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    Icon(Icons.Default.Lock, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Iniciar Sesión", fontWeight = FontWeight.Bold)
                }

                Button(
                    onClick = {
                        modoRegistro = true
                        mensajeError = null
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (modoRegistro) AzulPrincipal else Color.Transparent,
                        contentColor = if (modoRegistro) Color.White else GrisTextoSecundario
                    ),
                    shape = RoundedCornerShape(10.dp),
                    elevation = ButtonDefaults.buttonElevation(defaultElevation = 0.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    Icon(Icons.Default.Person, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Crear Cuenta", fontWeight = FontWeight.Bold)
                }
            }
        }

        // =========================================================================
        // TARJETA PRINCIPAL DE FORMULARIO
        // =========================================================================
        Card(
            colors = CardDefaults.cardColors(containerColor = SuperficieBlanca),
            shape = RoundedCornerShape(18.dp),
            elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(
                modifier = Modifier.padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(10.dp)
                            .background(VerdeAyuda, CircleShape)
                    )
                    Text(
                        text = if (modoRegistro) "1. Datos Personales y Credenciales" else "Acceso de Ciudadanos y Brigadistas",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = AzulOscuroTexto
                    )
                }

                if (modoRegistro) {
                    OutlinedTextField(
                        value = nombreCompleto,
                        onValueChange = { nombreCompleto = it },
                        label = { Text("Nombres y Apellidos Completos") },
                        placeholder = { Text("Ej. Carlos Mamani Quispe") },
                        leadingIcon = { Icon(Icons.Default.Person, null, tint = AzulPrincipal) },
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true
                    )
                }

                OutlinedTextField(
                    value = telefono,
                    onValueChange = { telefono = it },
                    label = { Text("Número de Celular (WhatsApp / SMS)") },
                    placeholder = { Text("Ej. 959123456") },
                    leadingIcon = { Icon(Icons.Default.Phone, null, tint = AzulPrincipal) },
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true
                )

                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text("Contraseña de Seguridad") },
                    leadingIcon = { Icon(Icons.Default.Lock, null, tint = AzulPrincipal) },
                    trailingIcon = {
                        TextButton(onClick = { mostrarPassword = !mostrarPassword }) {
                            Text(
                                text = if (mostrarPassword) "Ocultar" else "Ver",
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold,
                                color = AzulPrincipal
                            )
                        }
                    },
                    visualTransformation = if (mostrarPassword) VisualTransformation.None else PasswordVisualTransformation(),
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true
                )

                if (modoRegistro) {
                    Divider(color = CelesteSuave, thickness = 1.dp, modifier = Modifier.padding(vertical = 4.dp))

                    Text(
                        text = "2. Ubicación Georreferenciada (Arequipa Metropolitana)",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = AzulOscuroTexto
                    )

                    ExposedDropdownMenuBox(
                        expanded = expandirDistritos,
                        onExpandedChange = { expandirDistritos = !expandirDistritos }
                    ) {
                        OutlinedTextField(
                            value = distritoSeleccionado,
                            onValueChange = {},
                            readOnly = true,
                            label = { Text("Distrito de Residencia en Arequipa") },
                            leadingIcon = { Icon(Icons.Default.Place, null, tint = RojoInfrarrojo) },
                            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = expandirDistritos) },
                            shape = RoundedCornerShape(12.dp),
                            modifier = Modifier
                                .menuAnchor()
                                .fillMaxWidth()
                        )
                        ExposedDropdownMenu(
                            expanded = expandirDistritos,
                            onDismissRequest = { expandirDistritos = false }
                        ) {
                            ArequipaGeoData.DISTRITOS_HABILITADOS.forEach { dist ->
                                DropdownMenuItem(
                                    text = { Text(dist, fontWeight = if (dist == distritoSeleccionado) FontWeight.Bold else FontWeight.Normal) },
                                    onClick = {
                                        distritoSeleccionado = dist
                                        expandirDistritos = false
                                    }
                                )
                            }
                        }
                    }

                    OutlinedTextField(
                        value = sectorReferencia,
                        onValueChange = { sectorReferencia = it },
                        label = { Text("Urbanización / Sector / Referencia Exacta") },
                        placeholder = { Text("Ej. Acequia Alta, Av. Cayma cdra. 4 frente a posta") },
                        leadingIcon = { Icon(Icons.Default.Home, null, tint = AzulPrincipal) },
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth()
                    )

                    Divider(color = CelesteSuave, thickness = 1.dp, modifier = Modifier.padding(vertical = 4.dp))

                    // SECCION 3: FICHA MEDICA DE EMERGENCIA
                    Surface(
                        color = RojoFondoSuave.copy(alpha = 0.55f),
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, RojoInfrarrojo.copy(alpha = 0.25f)),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(
                            modifier = Modifier.padding(12.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text(
                                text = "🏥 3. Ficha Médica y Contactos SOS (Para Ambulancias y WhatsApp)",
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.Bold,
                                color = RojoInfrarrojo
                            )

                            Text(
                                text = "Grupo Sanguíneo:",
                                style = MaterialTheme.typography.labelSmall,
                                color = GrisTextoSecundario
                            )
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                listOf("O+", "O-", "A+", "A-", "B+", "AB+").forEach { gs ->
                                    FilterChip(
                                        selected = tipoSangre == gs,
                                        onClick = { tipoSangre = gs },
                                        label = { Text(gs, fontWeight = FontWeight.Bold) }
                                    )
                                }
                            }

                            Text(
                                text = "Atención Especial / Persona Vulnerable en Casa:",
                                style = MaterialTheme.typography.labelSmall,
                                color = GrisTextoSecundario
                            )
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                listOf("Ninguna", "Adulto Mayor", "Silla de Ruedas", "Niños / Gestante").forEach { vuln ->
                                    FilterChip(
                                        selected = personaVulnerableHogar == vuln,
                                        onClick = { personaVulnerableHogar = vuln },
                                        label = { Text(vuln, style = MaterialTheme.typography.labelSmall) }
                                    )
                                }
                            }

                            OutlinedTextField(
                                value = alergiasCondiciones,
                                onValueChange = { alergiasCondiciones = it },
                                label = { Text("Alergias o Condiciones Médicas") },
                                placeholder = { Text("Ej. Hipertensión, diabetes, alergia a penicilina") },
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier.fillMaxWidth(),
                                singleLine = true
                            )

                            OutlinedTextField(
                                value = contactosEmergencia,
                                onValueChange = { contactosEmergencia = it },
                                label = { Text("3 Contactos Familiares (WhatsApp / SMS 2G)") },
                                placeholder = { Text("Ej. 959111222, 959333444, 959555666") },
                                leadingIcon = { Icon(Icons.Default.Call, null, tint = VerdeAyuda) },
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier.fillMaxWidth(),
                                singleLine = true
                            )
                        }
                    }
                }

                if (mensajeError != null) {
                    Surface(
                        color = RojoFondoSuave,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, RojoInfrarrojo),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Row(
                            modifier = Modifier.padding(12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Icon(Icons.Default.Warning, null, tint = RojoInfrarrojo, modifier = Modifier.size(18.dp))
                            Text(
                                text = mensajeError!!,
                                color = RojoInfrarrojo,
                                style = MaterialTheme.typography.bodySmall,
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                }

                Button(
                    onClick = {
                        mensajeError = null
                        if (telefono.trim().length < 6 || password.length < 4) {
                            mensajeError = "Ingresa un número de celular válido (mín. 6 dígitos) y contraseña de al menos 4 caracteres."
                            return@Button
                        }

                        scope.launch {
                            cargando = true
                            val coordsDistrito = ArequipaGeoData.COORDENADAS_DISTRITOS[distritoSeleccionado]
                                ?: Pair(-16.3422, -71.5458)
                            val latFinal = if (ArequipaGeoData.estaEnArequipaMetropolitana(latGpsActual, lngGpsActual) && latGpsActual != 0.0) {
                                latGpsActual
                            } else {
                                coordsDistrito.first
                            }
                            val lngFinal = if (ArequipaGeoData.estaEnArequipaMetropolitana(latGpsActual, lngGpsActual) && lngGpsActual != 0.0) {
                                lngGpsActual
                            } else {
                                coordsDistrito.second
                            }

                            if (modoRegistro) {
                                if (nombreCompleto.isBlank() || sectorReferencia.isBlank()) {
                                    mensajeError = "Completa tu nombre completo y sector de referencia en Arequipa."
                                    cargando = false
                                    return@launch
                                }
                                try {
                                    val resp = apiService.registrarUsuario(
                                        RegistroRequest(
                                            nombre_completo = nombreCompleto.trim(),
                                            telefono = telefono.trim(),
                                            password = password,
                                            distrito = distritoSeleccionado,
                                            sector_referencia = sectorReferencia.trim(),
                                            latitud = latFinal,
                                            longitud = lngFinal,
                                            tipo_sangre = tipoSangre,
                                            alergias_condiciones = alergiasCondiciones.ifBlank { "Ninguna" },
                                            persona_vulnerable_hogar = personaVulnerableHogar,
                                            contactos_emergencia = contactosEmergencia.trim()
                                        )
                                    )
                                    val perfil = PerfilCiudadano(
                                        usuarioId = resp.usuario_id,
                                        nombreCompleto = resp.nombre_completo,
                                        telefono = resp.telefono,
                                        distrito = resp.distrito,
                                        sectorReferencia = resp.sector_referencia,
                                        latitud = resp.latitud,
                                        longitud = resp.longitud,
                                        tipoSangre = resp.tipo_sangre ?: tipoSangre,
                                        alergiasCondiciones = resp.alergias_condiciones ?: alergiasCondiciones.ifBlank { "Ninguna" },
                                        personaVulnerableHogar = resp.persona_vulnerable_hogar ?: personaVulnerableHogar,
                                        contactosEmergencia = resp.contactos_emergencia ?: contactosEmergencia.trim()
                                    )
                                    SessionManager.guardarSesion(context, perfil)
                                    onAutenticado(perfil)
                                } catch (_: Exception) {
                                    // Modo respaldo local sin servidor activo
                                    val perfilLocal = PerfilCiudadano(
                                        usuarioId = "usr_${UUID.randomUUID().toString().take(8)}",
                                        nombreCompleto = nombreCompleto.trim(),
                                        telefono = telefono.trim(),
                                        distrito = distritoSeleccionado,
                                        sectorReferencia = sectorReferencia.trim(),
                                        latitud = latFinal,
                                        longitud = lngFinal,
                                        tipoSangre = tipoSangre,
                                        alergiasCondiciones = alergiasCondiciones.ifBlank { "Ninguna" },
                                        personaVulnerableHogar = personaVulnerableHogar,
                                        contactosEmergencia = contactosEmergencia.trim()
                                    )
                                    SessionManager.guardarSesion(context, perfilLocal)
                                    onAutenticado(perfilLocal)
                                }
                            } else {
                                try {
                                    val resp = apiService.iniciarSesion(LoginRequest(telefono.trim(), password))
                                    val perfil = PerfilCiudadano(
                                        usuarioId = resp.usuario_id,
                                        nombreCompleto = resp.nombre_completo,
                                        telefono = resp.telefono,
                                        distrito = resp.distrito,
                                        sectorReferencia = resp.sector_referencia,
                                        latitud = resp.latitud,
                                        longitud = resp.longitud,
                                        tipoSangre = resp.tipo_sangre ?: "O+",
                                        alergiasCondiciones = resp.alergias_condiciones ?: "Ninguna",
                                        personaVulnerableHogar = resp.persona_vulnerable_hogar ?: "Ninguna",
                                        contactosEmergencia = resp.contactos_emergencia ?: ""
                                    )
                                    SessionManager.guardarSesion(context, perfil)
                                    onAutenticado(perfil)
                                } catch (_: Exception) {
                                    mensajeError = "Credenciales incorrectas o sin conexión al servidor central. Si eres nuevo, selecciona 'Crear Cuenta' o usa el Acceso Rápido."
                                }
                            }
                            cargando = false
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = AzulPrincipal),
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(52.dp),
                    enabled = !cargando
                ) {
                    Icon(
                        imageVector = if (modoRegistro) Icons.Default.CheckCircle else Icons.Default.ArrowForward,
                        contentDescription = null,
                        tint = Color.White
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = if (cargando) "Sincronizando con Firebase + Supabase..." else if (modoRegistro) "REGISTRAR CUENTA Y FICHA MÉDICA" else "INGRESAR AL SISTEMA SOS",
                        fontWeight = FontWeight.ExtraBold,
                        color = Color.White
                    )
                }

                // BOTON DE ACCESO RAPIDO DEMO / EMERGENCIA EN 1 TOQUE
                OutlinedButton(
                    onClick = {
                        val perfilDemo = PerfilCiudadano(
                            usuarioId = "usr_cayma_demo",
                            nombreCompleto = "Brigadista Vecinal Cayma",
                            telefono = "51959123456",
                            distrito = "Cayma",
                            sectorReferencia = "Plaza Principal de Cayma / Av. Ejército",
                            latitud = -16.3422,
                            longitud = -71.5458,
                            tipoSangre = "O+",
                            alergiasCondiciones = "Ninguna",
                            personaVulnerableHogar = "Adulto Mayor",
                            contactosEmergencia = "51959111222, 51959333444"
                        )
                        SessionManager.guardarSesion(context, perfilDemo)
                        onAutenticado(perfilDemo)
                    },
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, VerdeAyuda),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Icon(Icons.Default.Check, contentDescription = null, tint = VerdeAyuda, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(
                        "Ingreso Rápido de Emergencia / Demo (Cayma)",
                        color = VerdeAyuda,
                        fontWeight = FontWeight.Bold,
                        style = MaterialTheme.typography.labelLarge
                    )
                }
            }
        }
    }
}
