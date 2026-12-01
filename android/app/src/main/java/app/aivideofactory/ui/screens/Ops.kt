@file:OptIn(ExperimentalMaterial3Api::class)

package app.aivideofactory.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import app.aivideofactory.data.Job
import app.aivideofactory.data.LogEntry
import app.aivideofactory.ui.ErrorBox
import app.aivideofactory.ui.Load
import app.aivideofactory.ui.LoadView
import app.aivideofactory.ui.LocalContainer
import app.aivideofactory.ui.ScreenFrame
import app.aivideofactory.ui.SectionCard
import app.aivideofactory.ui.Tag
import app.aivideofactory.ui.fmtTime
import app.aivideofactory.ui.rememberLoader
import kotlinx.coroutines.launch

@Composable
private fun statusColor(status: String): Color = when (status) {
    "succeeded" -> MaterialTheme.colorScheme.secondary
    "failed" -> MaterialTheme.colorScheme.error
    "cancelled" -> MaterialTheme.colorScheme.onSurfaceVariant
    else -> MaterialTheme.colorScheme.primary
}

@Composable
fun JobsScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val scope = rememberCoroutineScope()
    val jobs = rememberLoader { it.jobs() }
    val logs = rememberLoader { it.logs() }
    val health = rememberLoader { it.health() }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var message by remember { mutableStateOf<String?>(null) }

    fun reloadAll() {
        jobs.reload(); logs.reload(); health.reload()
    }

    ScreenFrame("Jobs and logs", onBack = { nav.popBackStack() }) {
        Column(Modifier.fillMaxSize()) {
            Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = tab == 0, onClick = { tab = 0 }, label = { Text("Jobs") })
                FilterChip(selected = tab == 1, onClick = { tab = 1 }, label = { Text("Logs") })
                OutlinedButton(onClick = { reloadAll() }) { Text("Refresh") }
            }
            val h = health.state
            if (h is Load.Ok) {
                Row(
                    Modifier.padding(horizontal = 16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(if (h.value.queuePaused) "Queue is paused" else "Queue is running", style = MaterialTheme.typography.bodyMedium)
                    OutlinedButton(onClick = {
                        val api = c.api()
                        if (api != null) {
                            scope.launch {
                                val r = api.setQueuePaused(!h.value.queuePaused)
                                message = if (r.isFailure) r.exceptionOrNull()?.message else null
                                reloadAll()
                            }
                        }
                    }) { Text(if (h.value.queuePaused) "Resume" else "Pause") }
                }
            }
            message?.let { Text(it, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error) }
            if (tab == 0) {
                LoadView(jobs) { list ->
                    if (list.isEmpty()) {
                        Text("No jobs yet.", Modifier.padding(16.dp))
                    } else {
                        LazyColumn(
                            Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(16.dp),
                            verticalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            items(list, key = { it.id }) { j ->
                                JobCard(j) { action ->
                                    val api = c.api()
                                    if (api != null) {
                                        scope.launch {
                                            val r = if (action == "cancel") api.cancelJob(j.id) else api.retryJob(j.id)
                                            message = if (r.isFailure) r.exceptionOrNull()?.message else null
                                            reloadAll()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            } else {
                LoadView(logs) { list ->
                    if (list.isEmpty()) {
                        Text("No log entries yet.", Modifier.padding(16.dp))
                    } else {
                        LazyColumn(
                            Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(16.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(list) { e -> LogRow(e) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun JobCard(j: Job, onAction: (String) -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("#${j.id} ${j.type}", style = MaterialTheme.typography.titleSmall)
                Tag(j.status, statusColor(j.status))
                Text("attempt ${j.attempts}/${j.maxAttempts}", style = MaterialTheme.typography.bodySmall)
            }
            j.error?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (j.status == "queued" || j.status == "running") OutlinedButton(onClick = { onAction("cancel") }) { Text("Cancel") }
                if (j.status == "failed" || j.status == "cancelled") OutlinedButton(onClick = { onAction("retry") }) { Text("Retry") }
            }
        }
    }
}

@Composable
private fun LogRow(e: LogEntry) {
    val color = when (e.level) {
        "error" -> MaterialTheme.colorScheme.error
        "warning" -> MaterialTheme.colorScheme.tertiary
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Column {
        Text(
            "${fmtTime(e.ts)}  ${e.level.uppercase()}" + (e.jobId?.let { "  job #$it" } ?: ""),
            style = MaterialTheme.typography.labelSmall,
            color = color,
        )
        Text(e.message, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun CalendarScreen(nav: NavHostController) {
    val loader = rememberLoader { it.schedule() }
    ScreenFrame("Publishing calendar", onBack = { nav.popBackStack() }) {
        Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            SectionCard("Publishing is not built yet") {
                Text(
                    "The backend can store a schedule, but no publisher exists. A scheduled item will fail with 'no handler' and is never marked published.",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
            LoadView(loader) { list ->
                if (list.isEmpty()) {
                    Text("Nothing is scheduled.")
                } else {
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(list, key = { it.id }) { s ->
                            Card(Modifier.fillMaxWidth()) {
                                Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Text("${s.platform}: ${s.videoRef}", Modifier.weight(1f))
                                    Text(fmtTime(s.publishAt), style = MaterialTheme.typography.bodySmall)
                                    Tag(s.status)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
