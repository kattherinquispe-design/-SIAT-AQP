package com.cayma.alertasos.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Paleta de Colores Neutros, Sobrios y Profesionales para Emergencias
val FondoHielo = Color(0xFFF3F4F6)
val SuperficieBlanca = Color(0xFFFFFFFF)
val CelesteSuave = Color(0xFFF1F5F9)
val CelesteMedio = Color(0xFFE2E8F0)
val AzulPrincipal = Color(0xFF1F2937)
val AzulOscuroTexto = Color(0xFF111827)
val GrisTextoSecundario = Color(0xFF4B5563)
val RojoInfrarrojo = Color(0xFFDC2626)
val RojoFondoSuave = Color(0xFFFEF2F2)
val VerdeAyuda = Color(0xFF0F766E)
val VerdeFondoSuave = Color(0xFFF0FDFA)
val NaranjaAlerta = Color(0xFFD97706)

private val ArequipaNeutralColorScheme = lightColorScheme(
    primary = AzulPrincipal,
    onPrimary = Color.White,
    primaryContainer = CelesteSuave,
    onPrimaryContainer = AzulOscuroTexto,
    secondary = VerdeAyuda,
    onSecondary = Color.White,
    background = FondoHielo,
    onBackground = AzulOscuroTexto,
    surface = SuperficieBlanca,
    onSurface = AzulOscuroTexto,
    surfaceVariant = CelesteSuave,
    onSurfaceVariant = GrisTextoSecundario,
    error = RojoInfrarrojo
)

@Composable
fun AlertaArequipaTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = ArequipaNeutralColorScheme,
        content = content
    )
}
