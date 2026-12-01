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
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import app.aivideofactory.data.Job
import app.aivideofactory.data.strings
import app.aivideofactory.ui.LoadView
import app.aivideofactory.ui.LocalContainer
import app.aivideofactory.ui.NOT_CONNECTED
import app.aivideofactory.ui.ScreenFrame
import app.aivideofactory.ui.Tag
import app.aivideofactory.ui.fmtTime
import app.aivideofactory.ui.rememberLoader
import kotlinx.coroutines.launch

private fun sourceLabel(s: String): String = when (s) {
    "google_trends" -> "Google Trends"
    "youtube" -> "YouTube"
    else -> s
}

private fun describeRefresh(r: Result<Job>): String {
    if (r.isFailure) return r.exceptionOrNull()?.message ?: "Trend refresh did not finish."
    val job = r.getOrThrow()
    return when (job.status) {
        "succeeded" -> {
            val res = job.result
            val added = res?.optInt("inserted", 0) ?: 0
            val dup = res?.optInt("duplicates", 0) ?: 0
            val notes = ArrayList<String>()
            if (res != null) {
                notes.addAll(res.strings("errors"))
                notes.addAll(res.strings("skipped"))
            }
            "Added $added new, skipped $dup duplicates." + if (notes.isEmpty()) "" else " Notes: " + notes.joinToString("; ")
        }
        "queued" -> "The fetch failed and will retry. Last error: ${job.error ?: "unknown"}"
        else -> job.error ?: "Trend refresh ${job.status}."
    }
}

@Composable
fun TrendsScreen(nav: NavHostController) {
    val container = LocalContainer.current
    val loader = rememberLoader { it.trends() }
    val scope = rememberCoroutineScope()
    var country by rememberSaveable { mutableStateOf("IN") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }

    ScreenFrame("Trend explorer") {
        Column(Modifier.fillMaxSize()) {
            Row(
                Modifier.fillMaxWidth().padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedTextField(
                    value = country,
                    onValueChange = { country = it.take(20) },
                    label = { Text("Countries, e.g. IN,US") },
                    singleLine = true,
                    modifier = Modifier.weight(1f),
                )
                Button(
                    enabled = !busy,
                    onClick = {
                        val codes = country.split(",").map { it.trim().uppercase() }.filter { it.length == 2 }
                        val api = container.api()
                        if (codes.isEmpty()) {
                            message = "Enter 2-letter country codes, like IN or IN,US."
                        } else if (api == null) {
                            message = NOT_CONNECTED
                        } else {
                            busy = true
                            message = "Fetching trends..."
                            scope.launch {
                                val started = api.refreshTrends(codes)
                                if (started.isFailure) {
                                    message = started.exceptionOrNull()?.message
                                } else {
                                    message = describeRefresh(api.waitForJob(started.getOrThrow(), maxPolls = 40))
                                }
                                busy = false
                                loader.reload()
                            }
                        }
                    },
                ) { Text(if (busy) "Working..." else "Refresh") }
            }
            message?.let {
                Text(it, Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall)
            }
            LoadView(loader) { list ->
                if (list.isEmpty()) {
                    Text(
                        "No trends yet. Tap Refresh to fetch them from Google Trends (and YouTube if the backend has a key).",
                        Modifier.padding(16.dp),
                    )
                } else {
                    LazyColumn(
                        Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        items(list, key = { it.id }) { t ->
                            Card(Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(t.title, style = MaterialTheme.typography.titleMedium)
                                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Tag(sourceLabel(t.source))
                                        if (t.country.isNotBlank()) Text(t.country, style = MaterialTheme.typography.bodySmall)
                                        Text("Heuristic score ${t.score.toInt()}", style = MaterialTheme.typography.bodySmall)
                                    }
                                    Text("Found ${fmtTime(t.discoveredAt)}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    OutlinedButton(onClick = {
                                        container.pendingTopic = t.title
                                        container.pendingTrendId = t.id
                                        nav.navigate("script_generator")
                                    }) { Text("Write a script") }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
