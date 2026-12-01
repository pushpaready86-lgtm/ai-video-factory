@file:OptIn(ExperimentalMaterial3Api::class)

package app.aivideofactory.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import app.aivideofactory.data.FormatPreset
import app.aivideofactory.data.StyleSummary
import app.aivideofactory.ui.BulletList
import app.aivideofactory.ui.LANGUAGES
import app.aivideofactory.ui.Load
import app.aivideofactory.ui.Loader
import app.aivideofactory.ui.LoadView
import app.aivideofactory.ui.LocalContainer
import app.aivideofactory.ui.ScreenFrame
import app.aivideofactory.ui.SectionCard
import app.aivideofactory.ui.Tag
import app.aivideofactory.ui.engineLabel
import app.aivideofactory.ui.parseColor
import app.aivideofactory.ui.rememberLoader

private val FALLBACK_FORMATS = listOf(
    FormatPreset("youtube_shorts", "YouTube Shorts", "9:16", 60),
    FormatPreset("instagram_reels", "Instagram Reels", "9:16", 90),
    FormatPreset("facebook_reels", "Facebook Reels", "9:16", 90),
    FormatPreset("youtube_long", "YouTube Long Video", "16:9", null),
    FormatPreset("square", "Square Video", "1:1", 60),
)

/** Colour card made from the style's palette. It is a template preview, not generated artwork. */
@Composable
fun StylePreview(palette: List<String>, name: String) {
    val colors = palette.map { parseColor(it) }.ifEmpty { listOf(Color.Gray, Color.DarkGray) }
    val brush = Brush.linearGradient(if (colors.size == 1) listOf(colors[0], colors[0]) else colors)
    Box(
        Modifier.fillMaxWidth().height(130.dp).clip(RoundedCornerShape(12.dp)).background(brush),
        contentAlignment = Alignment.BottomStart,
    ) {
        Column(Modifier.padding(12.dp)) {
            Text(name, color = Color.White, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
            Text("Template preview, not AI generated", color = Color.White.copy(alpha = 0.85f), style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
fun StudioScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val styles = rememberLoader { it.styles() }
    val formats = rememberLoader { it.formats() }
    ScreenFrame("Video Style Studio") {
        LoadView(styles) { list ->
            LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item { SelectionCard(formats) }
                items(list, key = { it.id }) { s ->
                    StyleCard(
                        s = s,
                        selected = s.id == c.prefs.styleId,
                        onSelect = { c.prefs.setStyle(s.id, s.name) },
                        onOpen = { nav.navigate("style/${s.id}") },
                    )
                }
            }
        }
    }
}

@Composable
private fun SelectionCard(formats: Loader<List<FormatPreset>>) {
    val c = LocalContainer.current
    val st = formats.state
    val presets = if (st is Load.Ok) st.value else FALLBACK_FORMATS
    SectionCard("Your production settings") {
        Text("Style: ${c.prefs.styleName}", style = MaterialTheme.typography.bodyLarge)
        Text("Format", style = MaterialTheme.typography.labelLarge)
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(presets, key = { it.id }) { p ->
                FilterChip(
                    selected = c.prefs.formatPreset == p.id,
                    onClick = { c.prefs.setFormatPreset(p.id) },
                    label = { Text("${p.label} ${p.aspect}") },
                )
            }
        }
        Text("Narration language", style = MaterialTheme.typography.labelLarge)
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(LANGUAGES, key = { it.first }) { (code, name) ->
                FilterChip(
                    selected = c.prefs.language == code,
                    onClick = { c.prefs.setLanguage(code) },
                    label = { Text(name) },
                )
            }
        }
        Text(
            "These choices are used by the script generator and travel with each script through the pipeline.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun StyleCard(s: StyleSummary, selected: Boolean, onSelect: () -> Unit, onOpen: () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                s.palette.forEach { hex -> Box(Modifier.size(20.dp).clip(CircleShape).background(parseColor(hex))) }
                Text(s.name, Modifier.padding(start = 6.dp), style = MaterialTheme.typography.titleMedium)
            }
            Tag(engineLabel(s.engine), if (s.requiresExternal) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.secondary)
            Text(s.description, style = MaterialTheme.typography.bodyMedium)
            if (s.requiresExternal) {
                Text(
                    "Needs an external generator for new artwork or footage. Until one is set up, this style uses images you supply.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.tertiary,
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onOpen) { Text("Details") }
                Button(onClick = onSelect, enabled = !selected) { Text(if (selected) "Selected" else "Select") }
            }
        }
    }
}

@Composable
fun StyleDetailScreen(nav: NavHostController, id: String) {
    val c = LocalContainer.current
    val loader = rememberLoader(id) { it.styleDetail(id) }
    ScreenFrame("Style details", onBack = { nav.popBackStack() }) {
        LoadView(loader) { d ->
            Column(
                Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                StylePreview(d.summary.palette, d.summary.name)
                Tag(engineLabel(d.summary.engine), if (d.summary.requiresExternal) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.secondary)
                Text(d.summary.description, style = MaterialTheme.typography.bodyLarge)
                SectionCard("Visual theme") { Text(d.summary.visualTheme) }
                SectionCard("What this style can really do") {
                    Text(d.summary.limitation, style = MaterialTheme.typography.bodyMedium)
                    Text("Free fallback: ${d.freeFallback}", style = MaterialTheme.typography.bodyMedium)
                }
                SectionCard("Scene rules") { BulletList(d.sceneRules) }
                SectionCard("Backgrounds") { BulletList(d.backgrounds) }
                SectionCard("Camera movement") { BulletList(d.camera.map { it.replace('_', ' ') }) }
                SectionCard("Transitions") { Text("${d.transitions.joinToString(", ")} (${d.transitionSeconds}s each)") }
                SectionCard("Subtitles") { Text("Animation: ${d.subtitleAnimation}. Position: ${d.subtitlePosition}.") }
                SectionCard("Format") {
                    Text("Aspect ratios: ${d.aspects.joinToString(", ")} (default ${d.summary.defaultAspect})")
                    Text("Resolutions: ${d.resolutions.joinToString(", ")}")
                    Text("Length: ${d.durationMin} to ${d.durationMax} seconds (default ${d.durationDefault})")
                }
                SectionCard("Characters") {
                    Text(
                        if (d.charactersEnabled) "Recurring characters are supported (up to ${d.maxCharacters}). Character profiles exist in the backend; this app cannot edit them yet."
                        else "This style does not use recurring characters.",
                    )
                }
                Button(
                    onClick = {
                        c.prefs.setStyle(d.summary.id, d.summary.name)
                        nav.popBackStack()
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("Use this style") }
            }
        }
    }
}
