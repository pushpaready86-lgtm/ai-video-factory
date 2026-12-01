# Test report: Milestones 1 to 3
Sandbox: Python 3.12.3, FFmpeg 6.1.1, Pillow. No network, no FastAPI, no Android SDK.

## Passed in the sandbox (46 tests, `python -m unittest`)
**tests.test_style_studio (17)**: registry, presets, StyleContext, characters, caption timing, all 18 styles render valid H.264+AAC MP4, narration sync in 3 aspects, failure paths leave no file, preview cards.
**tests.test_backend_core (29)**: DB init and rollback; queue claim order, pause, dedupe, retry with backoff, max-attempt stop, cancel (queued and running), manual retry, restart recovery; worker outcomes and background thread; Ollama/Gemini adapters against local fake HTTP servers (success, missing model, unreachable, 429, 400/403, 503, empty reply, key sent in header not URL, key never in errors); RSS and YouTube parsing; exact and fuzzy duplicate detection; mock script generation with style carried into the stored script; bad model output retried; review flags; topic selection; handler to job-status mapping; slot planning with daily limit; scheduler tick (no double queue, never marks published, no publisher means failure); autopilot daily limit; config and .env.

## Not run in the sandbox
- **tests.test_api (8)**: needs real FastAPI and httpx; skipped here. The route functions were exercised through a hand-written stub of FastAPI/pydantic (all returned expected results, including 401-class validations at the logic level), which does **not** prove the real HTTP wiring, request parsing or auth header handling. The GitHub Actions run is the first real test.
- `setup.sh`/`run.sh`: syntax-checked only.
- Real Gemini, Ollama, Google Trends, YouTube Data API.
- Indic-script captions, 720p/1080p speed, low-RAM behaviour.

## Fixed during testing
Documentary default length clashed with the Shorts limit (defaults now shrink to the format). Three tests had wrong expectations (header case, partial first day, similarity threshold); code behaviour was correct.

## Milestone 3 (Android): nothing compiled or executed
The sandbox has no Kotlin compiler, Gradle or Android SDK. What was done instead:
- Heuristic script: brace/parenthesis balance and a missing-import check across all 19 Kotlin files (two false positives, no real hits).
- XML resources and the three workflow YAML files parse.
- Manual review caught and fixed: companion-function references (`Type::from`), untyped `Result.failure`, `Int` vs `Long` in test assertions, a duplicate-key crash risk in a list.
Written but never run: 3 JVM test classes (URL policy, model parsing, backend client against MockWebServer), all Compose screens, Keystore encryption, navigation.
Success criterion: the `android-debug` workflow is green, produces `app-debug.apk`, and `apksigner verify` plus the SHA-256 step pass. Until then, assume compile errors may exist.
Not covered even after a green build: on-device behaviour (Keystore on a Poco M6 Plus, rotation, keyboard handling), accessibility, UI tests.
