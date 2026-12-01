# AI VIDEO FACTORY

**Status: Milestones 1 to 3. The Android app is written but has NOT been compiled yet, so there is no verified APK.**

| Milestone | State |
|---|---|
| 1 Video Style Studio core (18 styles, FFmpeg composer) | built, tested |
| 2 Backend: DB, job queue, scheduler, auth, Agent 1, API | built; core tested; HTTP layer verified only with a stub (see TEST_REPORT.md) |
| 3 Android app (dashboard, Style Studio, trends, scripts, jobs, settings) + CI that builds the debug APK | written, not compiled; first compile = GitHub Actions run |
| 4+ Agents 2 to 5 (video, voice, editor API, publishing) | not started |

## Run the backend (Ubuntu, or Ubuntu inside Termux proot-distro)
    sudo apt install python3 python3-venv ffmpeg
    cd backend && ./setup.sh && ./run.sh
Docs: http://127.0.0.1:8000/docs  Health: http://127.0.0.1:8000/health
`setup.sh` creates `.env` with a generated API key. Every route except `/health` needs `Authorization: Bearer <key>`.
Native Termux (not proot) may fail to build pydantic; use the Ubuntu route.

## Run tests
    pip install -r backend/requirements-dev.txt
    cd backend
    python -m unittest tests.test_style_studio tests.test_backend_core tests.test_api -v
GitHub Actions (`.github/workflows/backend-tests.yml`) runs the same on every push.

## Providers (set AVF_PROVIDER in .env)
- `none` (default): no AI. Style list, trends, schedule, queue and editing all still work; script generation returns a clear error.
- `mock`: fake output, labelled MOCK everywhere. For testing only.
- `ollama`: local model. Needs Ollama running and the model pulled.
- `gemini`: your own key from Google AI Studio. Free quota may change or end; the model name is configurable and unverified.

## Honest limits right now
- Not tested against real Gemini, Ollama, Google Trends or YouTube servers (no network in the build sandbox). Adapters are tested against local fake servers and sample feeds.
- Google Trends feed URL is configurable (`AVF_TRENDS_URL`); verify it works before relying on it.
- Only Agent 1 stages exist. A pipeline run stops after the script and fails with a message naming the first missing stage. Scheduled publish jobs fail with "no handler"; nothing is ever marked published.
- SQLite only. PostgreSQL is not implemented.
- Bind is localhost. For remote access, put it behind an HTTPS reverse proxy.
- Telugu/Hindi/Tamil/Kannada/Malayalam caption fonts untested; the script prompts for those languages are untested with real models.

## Android
See `android/README.md` for how to get the APK from GitHub Actions. Release signing: `android/docs/RELEASE_SIGNING.md`.
