@file:OptIn(ExperimentalMaterial3Api::class)

package app.aivideofactory.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import app.aivideofactory.data.UrlPolicy
import app.aivideofactory.ui.LocalContainer
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun SplashScreen(onDone: (Boolean) -> Unit) {
    val c = LocalContainer.current
    LaunchedEffect(Unit) {
        delay(900)
        onDone(c.prefs.onboardingDone && c.api() != null)
    }
    Box(Modifier.fillMaxSize().systemBarsPadding(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("AI VIDEO FACTORY", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
            Text("Video production from a backend you control", style = MaterialTheme.typography.bodyMedium)
        }
    }
}

private val INTRO_PAGES = listOf(
    "Five agents, one pipeline" to
        "Trends, scripts, video, voice, editing and publishing are designed as one chain, with the style you pick carried through every step.\n\n" +
        "In this version, trends, scripts and the Video Style Studio work. Video, voice, editing and publishing arrive in later releases, and this app says so wherever they are missing.",
    "Heavy work runs on your backend" to
        "This phone is the remote control. The backend (Python, FFmpeg) runs on a computer or in Ubuntu on your phone, so the 4 GB of RAM here is not the limit.\n\n" +
        "Nothing is hosted for you and nothing is paid for: you bring your own backend and, optionally, your own free AI keys.",
)

@Composable
fun OnboardingScreen(onFinished: () -> Unit) {
    var page by rememberSaveable { mutableIntStateOf(0) }
    Column(
        Modifier.fillMaxSize().systemBarsPadding().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        if (page < INTRO_PAGES.size) {
            val (title, text) = INTRO_PAGES[page]
            Text(title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(text, style = MaterialTheme.typography.bodyLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { page++ }) { Text("Next") }
                TextButton(onClick = { page = INTRO_PAGES.size }) { Text("Skip") }
            }
        } else {
            Text("Connect your backend", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(
                "Start the backend (backend/setup.sh, then run.sh), then enter its address and the API key that setup created in backend/.env.",
                style = MaterialTheme.typography.bodyMedium,
            )
            ConnectionForm(saveLabel = "Save and continue", onSaved = onFinished)
            TextButton(onClick = {
                onFinished()
            }) { Text("Skip for now") }
        }
    }
}

/** Address + API key form. Saving is only possible after a successful test. The key is stored encrypted. */
@Composable
fun ConnectionForm(onSaved: () -> Unit, saveLabel: String = "Save") {
    val c = LocalContainer.current
    val scope = rememberCoroutineScope()
    var url by rememberSaveable { mutableStateOf(c.prefs.baseUrl.ifBlank { "http://127.0.0.1:8000" }) }
    var key by rememberSaveable { mutableStateOf("") }
    var result by remember { mutableStateOf<String?>(null) }
    var ok by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    val hasSavedKey = remember { c.apiKey() != null }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        OutlinedTextField(
            value = url,
            onValueChange = { url = it; ok = false },
            label = { Text("Backend address") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = key,
            onValueChange = { key = it; ok = false },
            label = { Text(if (hasSavedKey) "API key (saved, type to replace)" else "API key") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                enabled = !busy,
                onClick = {
                    val valid = UrlPolicy.validate(url)
                    val k = key.trim().ifBlank { c.apiKey().orEmpty() }
                    if (valid.isFailure) {
                        result = valid.exceptionOrNull()?.message
                        ok = false
                    } else if (k.isBlank()) {
                        result = "Enter the API key."
                        ok = false
                    } else {
                        busy = true
                        result = "Testing..."
                        scope.launch {
                            val api = c.apiFor(valid.getOrThrow(), k)
                            val h = api.health()
                            if (h.isFailure) {
                                result = h.exceptionOrNull()?.message
                                ok = false
                            } else {
                                // /health is open, so also call a protected route to prove the key works
                                val s = api.stats()
                                if (s.isFailure) {
                                    result = s.exceptionOrNull()?.message
                                    ok = false
                                } else {
                                    val v = h.getOrThrow()
                                    result = "Connected. Backend v${v.version}, AI provider: ${v.provider}."
                                    ok = true
                                }
                            }
                            busy = false
                        }
                    }
                },
            ) { Text("Test connection") }
            Button(
                enabled = ok && !busy,
                onClick = {
                    val valid = UrlPolicy.validate(url)
                    val k = key.trim().ifBlank { c.apiKey().orEmpty() }
                    if (valid.isSuccess && k.isNotBlank()) {
                        c.saveConnection(valid.getOrThrow(), k)
                        c.prefs.setOnboardingDone(true)
                        onSaved()
                    }
                },
            ) { Text(saveLabel) }
        }
        result?.let {
            Text(it, color = if (ok) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.error)
        }
    }
}
