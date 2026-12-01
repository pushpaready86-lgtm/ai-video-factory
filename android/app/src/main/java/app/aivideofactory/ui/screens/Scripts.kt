@file:OptIn(ExperimentalMaterial3Api::class)

package app.aivideofactory.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import app.aivideofactory.data.GenerateRequest
import app.aivideofactory.data.ScriptDetail
import app.aivideofactory.ui.LoadView
import app.aivideofactory.ui.LocalContainer
import app.aivideofactory.ui.NOT_CONNECTED
import app.aivideofactory.ui.ScreenFrame
import app.aivideofactory.ui.SectionCard
import app.aivideofactory.ui.Tag
import app.aivideofactory.ui.fmtTime
import app.aivideofactory.ui.languageName
import app.aivideofactory.ui.rememberLoader
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun ScriptsScreen(nav: NavHostController) {
    val loader = rememberLoader { it.scripts() }
    ScreenFrame(
        title = "Script library",
        actions = {
            IconButton(onClick = { nav.navigate("script_generator") }) { Icon(Icons.Filled.Add, contentDescription = "New script") }
        },
    ) {
        LoadView(loader) { list ->
            if (list.isEmpty()) {
                Text("No scripts yet. Tap + to write one.", Modifier.padding(16.dp))
            } else {
                LazyColumn(
                    Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    items(list, key = { it.id }) { s ->
                        Card(Modifier.fillMaxWidth().clickable { nav.navigate("editor/${s.id}") }) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(s.title.ifBlank { s.topic }, style = MaterialTheme.typography.titleMedium)
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Tag(languageName(s.language))
                                    Text(s.styleId, style = MaterialTheme.typography.bodySmall)
                                    if (s.isMock) Tag("MOCK", MaterialTheme.colorScheme.error)
                                    if (s.edited) Tag("Edited", MaterialTheme.colorScheme.tertiary)
                                }
                                Text(fmtTime(s.updatedAt), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun ScriptGeneratorScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val scope = rememberCoroutineScope()
    val initialTopic = remember { c.pendingTopic ?: "" }
    val initialTrend = remember { c.pendingTrendId }
    var topic by rememberSaveable { mutableStateOf(initialTopic) }
    var duration by rememberSaveable { mutableStateOf("") }
    var running by remember { mutableStateOf(false) }
    var jobId by remember { mutableStateOf<Long?>(null) }
    var status by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }

    ScreenFrame("Write a script", onBack = { nav.popBackStack() }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SectionCard("Style and format") {
                Text("Style: ${c.prefs.styleName}")
                Text("Format: ${c.prefs.formatPreset.replace('_', ' ')}")
                Text("Language: ${languageName(c.prefs.language)}")
                OutlinedButton(onClick = { nav.navigate("studio") }, enabled = !running) { Text("Change in Style Studio") }
                if (c.prefs.language != "en") {
                    Text(
                        "Quality in ${languageName(c.prefs.language)} depends on your AI provider and has not been tested yet. Read the script before using it.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            OutlinedTextField(
                value = topic,
                onValueChange = { topic = it.take(300) },
                label = { Text("Topic") },
                minLines = 2,
                enabled = !running,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = duration,
                onValueChange = { duration = it.filter { ch -> ch.isDigit() }.take(4) },
                label = { Text("Length in seconds (optional)") },
                singleLine = true,
                enabled = !running,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                modifier = Modifier.fillMaxWidth(),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    enabled = !running,
                    onClick = {
                        val api = c.api()
                        val dur = duration.trim().toIntOrNull()
                        if (topic.isBlank()) {
                            error = "Type a topic, or pick one in Trend explorer."
                        } else if (duration.isNotBlank() && dur == null) {
                            error = "Length must be a whole number of seconds."
                        } else if (api == null) {
                            error = NOT_CONNECTED
                        } else {
                            running = true
                            error = null
                            status = "Sending request..."
                            val trendToSend = if (initialTrend != null && topic.trim() == initialTopic) initialTrend else null
                            scope.launch {
                                val created = api.generateScript(
                                    GenerateRequest(topic.trim(), trendToSend, c.prefs.styleId, c.prefs.formatPreset, c.prefs.language, dur),
                                )
                                if (created.isFailure) {
                                    error = created.exceptionOrNull()?.message
                                } else {
                                    val id = created.getOrThrow()
                                    jobId = id
                                    val done = api.waitForJob(id, maxPolls = 120) { status = "Job #$id: ${it.status}" }
                                    if (done.isFailure) {
                                        val last = api.job(id).getOrNull()
                                        error = (done.exceptionOrNull()?.message ?: "Did not finish.") +
                                            (last?.error?.let { e -> " Last error: $e" } ?: "")
                                    } else {
                                        val job = done.getOrThrow()
                                        val scriptId = job.result?.optLong("script_id", 0L) ?: 0L
                                        if (job.status == "succeeded" && scriptId > 0L) {
                                            c.pendingTopic = null
                                            c.pendingTrendId = null
                                            nav.navigate("editor/$scriptId") { popUpTo("script_generator") { inclusive = true } }
                                        } else {
                                            error = job.error ?: "Script generation ${job.status}."
                                        }
                                    }
                                }
                                running = false
                                jobId = null
                            }
                        }
                    },
                ) { Text(if (running) "Working..." else "Generate script") }
                val cancelId = jobId
                if (running && cancelId != null) {
                    OutlinedButton(onClick = { scope.launch { c.api()?.cancelJob(cancelId) } }) { Text("Cancel") }
                }
            }
            if (running) {
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(status, style = MaterialTheme.typography.bodySmall)
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
    }
}

@Composable
fun ScriptEditorScreen(nav: NavHostController, id: Long) {
    val loader = rememberLoader(id) { it.script(id) }
    ScreenFrame("Script editor", onBack = { nav.popBackStack() }) {
        LoadView(loader) { s -> EditorForm(s) }
    }
}

@Composable
private fun EditorForm(script: ScriptDetail) {
    val c = LocalContainer.current
    val scope = rememberCoroutineScope()
    val sid = script.summary.id
    var title by remember(sid) { mutableStateOf(script.summary.title) }
    var description by remember(sid) { mutableStateOf(script.description) }
    var hashtags by remember(sid) { mutableStateOf(script.hashtags.joinToString(" ")) }
    var hook by remember(sid) { mutableStateOf(script.hook) }
    var shortScript by remember(sid) { mutableStateOf(script.shortScript) }
    var longScript by remember(sid) { mutableStateOf(script.longScript) }
    var narration by remember(sid) { mutableStateOf(script.narration) }
    var thumb by remember(sid) { mutableStateOf(script.thumbnailPrompt) }
    var saving by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var saved by remember { mutableStateOf(false) }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Tag(languageName(script.summary.language))
            Text(script.summary.styleId, style = MaterialTheme.typography.bodySmall)
            if (script.summary.isMock) Tag("MOCK", MaterialTheme.colorScheme.error)
        }
        if (script.summary.isMock) {
            Text("This is fake test output from the mock provider, not written by an AI model.", color = MaterialTheme.colorScheme.error)
        }
        if (script.generatedBy.isNotBlank()) {
            Text("Generated by: ${script.generatedBy}", style = MaterialTheme.typography.bodySmall)
        }
        if (script.reviewFlags.isNotEmpty()) {
            SectionCard("Check before publishing") {
                script.reviewFlags.forEach { Text("\u2022 $it", style = MaterialTheme.typography.bodyMedium) }
                Text(
                    "These are automatic hints, not a fact check. Verify claims yourself.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        EditorField("Title", title, 1) { title = it; saved = false }
        EditorField("Description", description, 3) { description = it; saved = false }
        EditorField("Hashtags (separated by spaces)", hashtags, 1) { hashtags = it; saved = false }
        EditorField("Opening hook", hook, 2) { hook = it; saved = false }
        EditorField("Short script", shortScript, 4) { shortScript = it; saved = false }
        EditorField("Long script", longScript, 6) { longScript = it; saved = false }
        EditorField("Narration", narration, 4) { narration = it; saved = false }
        EditorField("Thumbnail prompt", thumb, 2) { thumb = it; saved = false }
        SectionCard("Scenes (${script.scenes.size})") {
            script.scenes.forEachIndexed { i, t -> Text("${i + 1}. $t", style = MaterialTheme.typography.bodyMedium) }
            Text(
                "Scene text is generated with the script and is read-only for now.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Button(
            enabled = !saving && !saved,
            modifier = Modifier.fillMaxWidth(),
            onClick = {
                val api = c.api()
                if (api == null) {
                    message = NOT_CONNECTED
                } else {
                    saving = true
                    message = null
                    val tags = hashtags.split(" ", ",", "\n").map { it.trim() }.filter { it.isNotEmpty() }
                        .map { if (it.startsWith("#")) it else "#$it" }
                    val body = JSONObject()
                        .put("title", title)
                        .put("description", description)
                        .put("hashtags", JSONArray(tags))
                        .put("hook", hook)
                        .put("short_script", shortScript)
                        .put("long_script", longScript)
                        .put("narration", narration)
                        .put("thumbnail_prompt", thumb)
                    scope.launch {
                        val r = api.updateScript(sid, body)
                        if (r.isSuccess) {
                            saved = true
                            message = "Saved on the backend."
                        } else {
                            message = r.exceptionOrNull()?.message
                        }
                        saving = false
                    }
                }
            },
        ) { Text(if (saving) "Saving..." else if (saved) "Saved" else "Save changes") }
        message?.let {
            Text(it, color = if (saved) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.error)
        }
    }
}

@Composable
private fun EditorField(label: String, value: String, lines: Int, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        minLines = lines,
        modifier = Modifier.fillMaxWidth(),
    )
}
