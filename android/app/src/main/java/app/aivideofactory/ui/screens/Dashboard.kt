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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import app.aivideofactory.data.Health
import app.aivideofactory.data.Stats
import app.aivideofactory.ui.BulletList
import app.aivideofactory.ui.ErrorBox
import app.aivideofactory.ui.Load
import app.aivideofactory.ui.Loader
import app.aivideofactory.ui.ScreenFrame
import app.aivideofactory.ui.SectionCard
import app.aivideofactory.ui.StatCard
import app.aivideofactory.ui.Tag
import app.aivideofactory.ui.rememberLoader

@Composable
fun DashboardScreen() {
    val health = rememberLoader { it.health() }
    val stats = rememberLoader { it.stats() }
    ScreenFrame(
        title = "AI Video Factory",
        actions = {
            IconButton(onClick = { health.reload(); stats.reload() }) { Icon(Icons.Filled.Refresh, contentDescription = "Refresh") }
        },
    ) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            ConnectionCard(health)
            when (val s = stats.state) {
                is Load.Loading -> LinearProgressIndicator(Modifier.fillMaxWidth())
                is Load.Err -> {
                    if (health.state is Load.Ok) ErrorBox(s.message, stats.reload)
                }
                is Load.Ok -> StatsGrid(s.value)
            }
        }
    }
}

@Composable
private fun ConnectionCard(health: Loader<Health>) {
    when (val h = health.state) {
        is Load.Loading -> LinearProgressIndicator(Modifier.fillMaxWidth())
        is Load.Err -> ErrorBox(h.message, health.reload)
        is Load.Ok -> {
            val v = h.value
            SectionCard("Backend") {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Tag(if (v.status == "ok") "Connected" else "Degraded", if (v.status == "ok") MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.error)
                    Text("version ${v.version}", style = MaterialTheme.typography.bodySmall)
                    if (v.queuePaused) Tag("Queue paused", MaterialTheme.colorScheme.error)
                }
                val providerText = when (v.provider) {
                    "none" -> "No AI provider is set on the backend, so script generation will fail until you set one (see API settings)."
                    "mock" -> "Mock provider: scripts are fake test output, labelled MOCK."
                    else -> "AI provider: ${v.provider}"
                }
                Text(providerText, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@Composable
private fun StatsGrid(s: Stats) {
    val items = listOf(
        "Scripts" to s.scripts.toString(),
        "Videos generated" to s.videosGenerated.toString(),
        "Scheduled" to s.videosScheduled.toString(),
        "Published" to s.videosPublished.toString(),
        "Failed jobs" to s.failedJobs.toString(),
        "Active agents" to "${s.activeAgents} of 5",
    )
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        items.chunked(2).forEach { pair ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                pair.forEach { (label, value) -> StatCard(label, value, Modifier.weight(1f)) }
            }
        }
    }
    Text(
        "Videos generated, scheduled and published stay at 0 until the video, voice, editing and publishing agents are built.",
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
}

private data class AgentInfo(
    val name: String,
    val status: String,
    val working: Boolean,
    val text: String,
    val buttons: List<Pair<String, String>>,
)

@Composable
fun AgentsScreen(nav: NavHostController) {
    val agents = listOf(
        AgentInfo(
            "Agent 1: Trends and scripts", "Working", true,
            "Finds trending topics (Google Trends feed, YouTube if you add a key), skips duplicates, and writes scripts in the style you pick. Scripts need an AI provider on the backend.",
            listOf("Trend explorer" to "trends", "Write a script" to "script_generator"),
        ),
        AgentInfo(
            "Agent 2: Video creator", "Not built yet", false,
            "Turns scripts into scenes and visuals.",
            listOf("What is missing" to "notbuilt/video_creator"),
        ),
        AgentInfo(
            "Agent 3: Voice generator", "Not built yet", false,
            "Multilingual text to speech.",
            listOf("What is missing" to "notbuilt/voice"),
        ),
        AgentInfo(
            "Agent 4: Video editor", "Library only", false,
            "A tested FFmpeg composer exists in the backend but is not connected to the app yet.",
            listOf("What is missing" to "notbuilt/editor"),
        ),
        AgentInfo(
            "Agent 5: Social publisher", "Not built yet", false,
            "Official-API publishing to YouTube, Instagram and Facebook.",
            listOf("What is missing" to "notbuilt/social"),
        ),
    )
    ScreenFrame("AI agents", onBack = { nav.popBackStack() }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            agents.forEach { a ->
                SectionCard(a.name) {
                    Tag(a.status, if (a.working) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(a.text, style = MaterialTheme.typography.bodyMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        a.buttons.forEach { (label, route) -> OutlinedButton(onClick = { nav.navigate(route) }) { Text(label) } }
                    }
                }
            }
        }
    }
}

private data class Planned(val title: String, val release: String, val exists: String, val needed: String)

private val PLANNED = mapOf(
    "video_creator" to Planned(
        "Video creator (Agent 2)", "Milestone 4",
        "The style registry, per-style scene prompts and the FFmpeg composer exist in the backend and are tested. Nothing is exposed to this app yet.",
        "A provider adapter for image or video generation (your own key or a local engine) plus API endpoints. Without a generator, styles that need generated visuals can only use images you supply.",
    ),
    "voice" to Planned(
        "Voice generator (Agent 3)", "Milestone 5",
        "Nothing yet.",
        "Piper offline text to speech with voices you download. Each of Telugu, Hindi and English must be tested before this app claims it works.",
    ),
    "editor" to Planned(
        "Video editor and preview (Agent 4)", "Milestone 6",
        "The style-aware FFmpeg composer (transitions, captions, colour grade, narration sync) is tested in the backend library.",
        "An API endpoint and job type for it, background music with a licence record, and the preview screen.",
    ),
    "social" to Planned(
        "Social accounts, publishing and history (Agent 5)", "Milestone 7",
        "A schedule table and a scheduler that queues publish jobs. Those jobs fail with 'no handler', and nothing is ever marked published.",
        "Your own Google Cloud project for the YouTube Data API (unverified projects have upload limits) and a Meta developer app (Instagram and Facebook need a Business or Creator account, permissions and app review). Publishing history appears here once it exists.",
    ),
)

@Composable
fun NotBuiltScreen(nav: NavHostController, key: String) {
    val p = PLANNED[key]
    ScreenFrame(p?.title ?: "Not available", onBack = { nav.popBackStack() }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (p == null) {
                Text("This feature does not exist yet.")
            } else {
                Tag("Not built yet. Planned: ${p.release}", MaterialTheme.colorScheme.error)
                SectionCard("What exists today") { Text(p.exists, style = MaterialTheme.typography.bodyMedium) }
                SectionCard("What it needs") { Text(p.needed, style = MaterialTheme.typography.bodyMedium) }
            }
        }
    }
}

@Composable
fun MoreScreen(nav: NavHostController) {
    val rows = listOf(
        Triple("AI agents", "What works and what does not", "agents"),
        Triple("Publishing calendar", "Scheduled items", "calendar"),
        Triple("Jobs and logs", "Queue, retries, errors", "jobs"),
        Triple("Backend connection", "Address and API key", "backend"),
        Triple("API settings", "AI provider status", "api_settings"),
        Triple("Storage", "App cache", "storage"),
        Triple("App settings", "Theme and stored key", "settings"),
    )
    ScreenFrame("More") {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            rows.forEach { (title, sub, route) ->
                Card(Modifier.fillMaxWidth().clickable { nav.navigate(route) }) {
                    Column(Modifier.padding(16.dp)) {
                        Text(title, style = MaterialTheme.typography.titleMedium)
                        Text(sub, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}
