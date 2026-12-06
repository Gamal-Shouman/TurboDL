package com.turbodl.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.turbodl.app.R

/** "Signal" tokens, shared with the desktop app: petrol base, amber for speed and the main action. */
@Immutable
data class TurboColors(
    val bg: Color,
    val surface: Color,
    val raised: Color,
    val line: Color,
    val track: Color,
    val text: Color,
    val muted: Color,
    val accent: Color,
    val onAccent: Color,
    val ok: Color,
    val err: Color,
    val paused: Color,
    val dark: Boolean,
)

val DarkTurbo = TurboColors(
    bg = Color(0xFF0B3236), surface = Color(0xFF0F3E43), raised = Color(0xFF145057), line = Color(0xFF1F5D64),
    track = Color(0xFF0A2B2F), text = Color(0xFFE8F1EF), muted = Color(0xFF93B5B1), accent = Color(0xFFFFB627),
    onAccent = Color(0xFF1F1600), ok = Color(0xFF5FD3A5), err = Color(0xFFFF6B5B), paused = Color(0xFFC9A45A), dark = true,
)

val LightTurbo = TurboColors(
    bg = Color(0xFFEAF1EF), surface = Color(0xFFFFFFFF), raised = Color(0xFFE1EBE9), line = Color(0xFFD2E0DD),
    track = Color(0xFFDCE7E5), text = Color(0xFF0D3B40), muted = Color(0xFF5B7C78), accent = Color(0xFFFFB627),
    onAccent = Color(0xFF2A1C00), ok = Color(0xFF1F9E6E), err = Color(0xFFD9483B), paused = Color(0xFFB08A3A), dark = false,
)

val LocalTurbo = staticCompositionLocalOf { DarkTurbo }

object Turbo {
    val colors: TurboColors
        @Composable get() = LocalTurbo.current
}

@OptIn(ExperimentalTextApi::class)
private fun readex(weight: Int) = Font(
    R.font.readex_pro, FontWeight(weight),
    variationSettings = FontVariation.Settings(FontVariation.weight(weight)),
)

val Readex = FontFamily(readex(300), readex(400), readex(500), readex(600), readex(700))

private fun Typography.withFont(f: FontFamily) = Typography(
    displayLarge = displayLarge.copy(fontFamily = f), displayMedium = displayMedium.copy(fontFamily = f),
    displaySmall = displaySmall.copy(fontFamily = f), headlineLarge = headlineLarge.copy(fontFamily = f),
    headlineMedium = headlineMedium.copy(fontFamily = f), headlineSmall = headlineSmall.copy(fontFamily = f),
    titleLarge = titleLarge.copy(fontFamily = f), titleMedium = titleMedium.copy(fontFamily = f),
    titleSmall = titleSmall.copy(fontFamily = f), bodyLarge = bodyLarge.copy(fontFamily = f),
    bodyMedium = bodyMedium.copy(fontFamily = f), bodySmall = bodySmall.copy(fontFamily = f),
    labelLarge = labelLarge.copy(fontFamily = f), labelMedium = labelMedium.copy(fontFamily = f),
    labelSmall = labelSmall.copy(fontFamily = f),
)

@Composable
fun TurboTheme(theme: String = "system", content: @Composable () -> Unit) {
    val dark = when (theme) {
        "dark" -> true
        "light" -> false
        else -> isSystemInDarkTheme()
    }
    val c = if (dark) DarkTurbo else LightTurbo
    val scheme = if (dark) darkColorScheme(
        primary = c.accent, onPrimary = c.onAccent, background = c.bg, onBackground = c.text,
        surface = c.surface, onSurface = c.text, surfaceVariant = c.raised, onSurfaceVariant = c.muted,
        surfaceContainer = c.surface, surfaceContainerHigh = c.raised, surfaceContainerLow = c.surface,
        outline = c.line, outlineVariant = c.line, error = c.err, secondaryContainer = c.raised,
        onSecondaryContainer = c.text,
    ) else lightColorScheme(
        primary = c.accent, onPrimary = c.onAccent, background = c.bg, onBackground = c.text,
        surface = c.surface, onSurface = c.text, surfaceVariant = c.raised, onSurfaceVariant = c.muted,
        surfaceContainer = c.surface, surfaceContainerHigh = c.raised, surfaceContainerLow = c.surface,
        outline = c.line, outlineVariant = c.line, error = c.err, secondaryContainer = c.raised,
        onSecondaryContainer = c.text,
    )
    CompositionLocalProvider(LocalTurbo provides c) {
        MaterialTheme(
            colorScheme = scheme,
            typography = Typography().withFont(Readex),
            shapes = Shapes(
                small = RoundedCornerShape(10.dp), medium = RoundedCornerShape(16.dp),
                large = RoundedCornerShape(22.dp), extraLarge = RoundedCornerShape(28.dp),
            ),
            content = content,
        )
    }
}
