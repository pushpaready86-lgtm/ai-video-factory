package app.aivideofactory.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val DarkColors = darkColorScheme(
    primary = Color(0xFF8FA8FF),
    onPrimary = Color(0xFF0B1020),
    secondary = Color(0xFF4FD1C5),
    tertiary = Color(0xFFB794F4),
    background = Color(0xFF0B1020),
    onBackground = Color(0xFFE6E9F5),
    surface = Color(0xFF121A30),
    onSurface = Color(0xFFE6E9F5),
    surfaceVariant = Color(0xFF1B2540),
    onSurfaceVariant = Color(0xFFB4BCD6),
    error = Color(0xFFFF8A8A),
    errorContainer = Color(0xFF4A1F28),
    onErrorContainer = Color(0xFFFFD9D9),
)

private val LightColors = lightColorScheme(
    primary = Color(0xFF3B5BDB),
    secondary = Color(0xFF0C8F85),
    tertiary = Color(0xFF7048E8),
    background = Color(0xFFF6F7FB),
    surface = Color.White,
    surfaceVariant = Color(0xFFE9ECF6),
    error = Color(0xFFC92A2A),
)

/** mode is "system", "light" or "dark". */
@Composable
fun AvfTheme(mode: String, content: @Composable () -> Unit) {
    val dark = when (mode) {
        "light" -> false
        "dark" -> true
        else -> isSystemInDarkTheme()
    }
    MaterialTheme(colorScheme = if (dark) DarkColors else LightColors, content = content)
}
