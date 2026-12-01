package app.aivideofactory

import android.app.Application
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.aivideofactory.data.AppPrefs
import app.aivideofactory.data.BackendApi
import app.aivideofactory.data.SecureStore
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit

class AppContainer(context: Context) {
    val prefs = AppPrefs(context)
    val secure = SecureStore(context)

    private val http = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    /** A topic chosen in Trend explorer, waiting to be picked up by the script generator. */
    var pendingTopic by mutableStateOf<String?>(null)
    var pendingTrendId by mutableStateOf<Long?>(null)

    fun apiKey(): String? = secure.getString(KEY_API)

    fun saveConnection(url: String, key: String) {
        prefs.setBaseUrl(url)
        secure.putString(KEY_API, key)
    }

    fun forgetKey() = secure.remove(KEY_API)

    /** Null when the backend address or key has not been saved yet. */
    fun api(): BackendApi? {
        val url = prefs.baseUrl
        val key = apiKey()
        if (url.isBlank() || key.isNullOrBlank()) return null
        return BackendApi(url, key, http)
    }

    fun apiFor(url: String, key: String) = BackendApi(url, key, http)

    companion object {
        const val KEY_API = "backend_api_key"
    }
}

class AvfApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
