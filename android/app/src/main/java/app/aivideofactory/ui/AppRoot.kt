package app.aivideofactory.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Create
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import app.aivideofactory.ui.screens.AgentsScreen
import app.aivideofactory.ui.screens.ApiSettingsScreen
import app.aivideofactory.ui.screens.BackendScreen
import app.aivideofactory.ui.screens.CalendarScreen
import app.aivideofactory.ui.screens.DashboardScreen
import app.aivideofactory.ui.screens.JobsScreen
import app.aivideofactory.ui.screens.MoreScreen
import app.aivideofactory.ui.screens.NotBuiltScreen
import app.aivideofactory.ui.screens.OnboardingScreen
import app.aivideofactory.ui.screens.ScriptEditorScreen
import app.aivideofactory.ui.screens.ScriptGeneratorScreen
import app.aivideofactory.ui.screens.ScriptsScreen
import app.aivideofactory.ui.screens.SettingsScreen
import app.aivideofactory.ui.screens.SplashScreen
import app.aivideofactory.ui.screens.StorageScreen
import app.aivideofactory.ui.screens.StudioScreen
import app.aivideofactory.ui.screens.StyleDetailScreen
import app.aivideofactory.ui.screens.TrendsScreen

private data class Tab(val route: String, val label: String, val icon: ImageVector)

@Composable
fun AppRoot() {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route
    val tabs = listOf(
        Tab("dashboard", "Home", Icons.Filled.Home),
        Tab("trends", "Trends", Icons.Filled.Search),
        Tab("studio", "Studio", Icons.Filled.Create),
        Tab("scripts", "Scripts", Icons.Filled.Edit),
        Tab("more", "More", Icons.Filled.Menu),
    )
    val showBar = tabs.any { it.route == route }

    CompositionLocalProvider(LocalNav provides nav) {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.background,
            contentWindowInsets = WindowInsets(0, 0, 0, 0),
            bottomBar = {
                if (showBar) {
                    NavigationBar {
                        tabs.forEach { t ->
                            NavigationBarItem(
                                selected = route == t.route,
                                onClick = {
                                    nav.navigate(t.route) {
                                        popUpTo("dashboard") { saveState = true }
                                        launchSingleTop = true
                                        restoreState = true
                                    }
                                },
                                icon = { Icon(t.icon, contentDescription = t.label) },
                                label = { Text(t.label) },
                            )
                        }
                    }
                }
            },
        ) { inner ->
            Box(Modifier.padding(inner).then(if (showBar) Modifier else Modifier.navigationBarsPadding())) {
                NavHost(nav, startDestination = "splash") {
                    composable("splash") {
                        SplashScreen { configured ->
                            nav.navigate(if (configured) "dashboard" else "onboarding") {
                                popUpTo("splash") { inclusive = true }
                            }
                        }
                    }
                    composable("onboarding") {
                        OnboardingScreen {
                            nav.navigate("dashboard") { popUpTo("onboarding") { inclusive = true } }
                        }
                    }
                    composable("dashboard") { DashboardScreen() }
                    composable("trends") { TrendsScreen(nav) }
                    composable("studio") { StudioScreen(nav) }
                    composable("scripts") { ScriptsScreen(nav) }
                    composable("more") { MoreScreen(nav) }
                    composable("script_generator") { ScriptGeneratorScreen(nav) }
                    composable(
                        "editor/{id}",
                        arguments = listOf(navArgument("id") { type = NavType.LongType }),
                    ) { e -> ScriptEditorScreen(nav, e.arguments?.getLong("id") ?: 0L) }
                    composable(
                        "style/{id}",
                        arguments = listOf(navArgument("id") { type = NavType.StringType }),
                    ) { e -> StyleDetailScreen(nav, e.arguments?.getString("id").orEmpty()) }
                    composable(
                        "notbuilt/{key}",
                        arguments = listOf(navArgument("key") { type = NavType.StringType }),
                    ) { e -> NotBuiltScreen(nav, e.arguments?.getString("key").orEmpty()) }
                    composable("agents") { AgentsScreen(nav) }
                    composable("jobs") { JobsScreen(nav) }
                    composable("calendar") { CalendarScreen(nav) }
                    composable("backend") { BackendScreen(nav) }
                    composable("api_settings") { ApiSettingsScreen(nav) }
                    composable("storage") { StorageScreen(nav) }
                    composable("settings") { SettingsScreen(nav) }
                }
            }
        }
    }
}
