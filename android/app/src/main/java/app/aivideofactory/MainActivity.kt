package app.aivideofactory

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.CompositionLocalProvider
import app.aivideofactory.ui.AppRoot
import app.aivideofactory.ui.LocalContainer
import app.aivideofactory.ui.theme.AvfTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val container = (application as AvfApp).container
        setContent {
            CompositionLocalProvider(LocalContainer provides container) {
                AvfTheme(container.prefs.themeMode) { AppRoot() }
            }
        }
    }
}
