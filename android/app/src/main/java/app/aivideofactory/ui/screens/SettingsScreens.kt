@file:OptIn(ExperimentalMaterial3Api::class)

package app.aivideofactory.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import app.aivideofactory.ui.Load
import app.aivideofactory.ui.LoadView
import app.aivideofactory.ui.LocalContainer
import app.aivideofactory.ui.ScreenFrame
import app.aivideofactory.ui.SectionCard
import app.aivideofactory.ui.fmtBytes
import app.aivideofactory.ui.rememberLoader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

@Composable
fun BackendScreen(nav: NavHostController) {
    val c = LocalContainer.current
    ScreenFrame("Backend connection", onBack = { nav.popBackStack() }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Saved address: ${c.prefs.baseUrl.ifBlank { "not set" }}", style = MaterialTheme.typography.bodyMedium)
            ConnectionForm(onSaved = { nav.popBackStack() })
            SectionCard("How to connect") {
                Text("1. In the backend folder run ./setup.sh once, then ./run.sh.", style = MaterialTheme.typography.bodyMedium)
                Text("2. Backend on this phone (Ubuntu in Termux): use http://127.0.0.1:8000.", style = MaterialTheme.typography.bodyMedium)
                Text("3. Backend on another computer or server: put it behind HTTPS and use that https:// address. Plain http:// to other devices is blocked on purpose.", style = MaterialTheme.typography.bodyMedium)
                Text("4. The API key is in backend/.env (AVF_API_KEY). It is stored here encrypted with the Android Keystore.", style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@Composable
fun ApiSettingsScreen(nav: NavHostController) {
    val loader = rememberLoader { it.health() }
    ScreenFrame("API settings", onBack = { nav.popBackStack() }) {
        LoadView(loader) { h ->
            Column(
                Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                SectionCard("AI provider on the backend") {
                    Text("Current: ${h.provider}${if (h.providerIsMock) " (fake test output)" else ""}", style = MaterialTheme.typography.titleSmall)
                    val help = when (h.provider) {
                        "none" -> "No provider. Set AVF_PROVIDER in backend/.env to ollama or gemini (mock for testing) and restart the backend. Everything except script generation still works."
                        "mock" -> "Mock mode returns labelled fake scripts so you can test the app. Switch to ollama or gemini for real scripts."
                        "ollama" -> "Needs Ollama running where the backend can reach it, with the model pulled (ollama pull <model>). Set AVF_OLLAMA_MODEL to match."
                        "gemini" -> "Needs AVF_GEMINI_API_KEY from Google AI Studio. Free quotas can change or end; a quota error is shown on the failed job."
                        else -> "Unknown provider name."
                    }
                    Text(help, style = MaterialTheme.typography.bodyMedium)
                }
                SectionCard("Where keys live") {
                    Text(
                        "AI and YouTube keys are set in the backend's .env file, never in this app or in source code. Entering them from this screen needs a secure backend endpoint that does not exist yet.",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    Text("YouTube Data API key (AVF_YOUTUBE_API_KEY) is optional: trend discovery uses Google Trends without it.", style = MaterialTheme.typography.bodyMedium)
                }
                OutlinedButton(onClick = loader.reload) { Text("Check again") }
            }
        }
    }
}

private fun dirSize(f: File): Long =
    if (f.isFile) f.length() else (f.listFiles()?.sumOf { dirSize(it) } ?: 0L)

@Composable
fun StorageScreen(nav: NavHostController) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var tick by remember { mutableIntStateOf(0) }
    var cacheBytes by remember { mutableLongStateOf(0L) }
    var filesBytes by remember { mutableLongStateOf(0L) }
    LaunchedEffect(tick) {
        cacheBytes = withContext(Dispatchers.IO) { dirSize(ctx.cacheDir) }
        filesBytes = withContext(Dispatchers.IO) { dirSize(ctx.filesDir) }
    }
    ScreenFrame("Storage", onBack = { nav.popBackStack() }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SectionCard("On this phone") {
                Text("App cache: ${fmtBytes(cacheBytes)}")
                Text("App files: ${fmtBytes(filesBytes)}")
                OutlinedButton(onClick = {
                    scope.launch {
                        withContext(Dispatchers.IO) { ctx.cacheDir.listFiles()?.forEach { it.deleteRecursively() } }
                        tick++
                    }
                }) { Text("Clear app cache") }
            }
            SectionCard("On the backend") {
                Text(
                    "Scripts and (later) videos and audio are stored on the backend, not here. Backend storage management arrives with the video agents.",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
fun SettingsScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val ctx = LocalContext.current
    var message by remember { mutableStateOf<String?>(null) }
    val version = remember {
        try {
            ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "?"
        } catch (e: Exception) {
            "?"
        }
    }
    ScreenFrame("App settings", onBack = { nav.popBackStack() }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SectionCard("Theme") {
                listOf("system" to "Follow system", "light" to "Light", "dark" to "Dark").forEach { (mode, label) ->
                    Row(
                        Modifier.fillMaxWidth().clickable { c.prefs.setThemeMode(mode) },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(selected = c.prefs.themeMode == mode, onClick = null)
                        Text(label, Modifier.padding(start = 8.dp))
                    }
                }
            }
            SectionCard("Connection") {
                Text("Address: ${c.prefs.baseUrl.ifBlank { "not set" }}")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { nav.navigate("backend") }) { Text("Change") }
                    OutlinedButton(onClick = {
                        c.forgetKey()
                        message = "Stored API key removed. Add it again in Backend connection."
                    }) { Text("Forget API key") }
                }
            }
            OutlinedButton(onClick = {
                c.prefs.setOnboardingDone(false)
                nav.navigate("onboarding")
            }) { Text("Show intro again") }
            message?.let { Text(it, color = MaterialTheme.colorScheme.secondary) }
            Text("AI Video Factory $version", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
