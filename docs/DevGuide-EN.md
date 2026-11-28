# LION modified — Developer Guide (English)

> For whoever continues this work next. After reading this you should be able to reproduce the environment,
> run the tests, change the code, rebuild the package, and know what may and may not be touched.
>
> - Repository root: this repository
> - Artifact: `dist\LION-modified-3.3.9.nvda-addon` (SHA256 in the sibling `.files.txt` or `tests\artifacts\build-report.json`)
> - Upstream references: [LION](https://github.com/anmi2004/LION), [NVDA 2026.3 sources](https://github.com/nvaccess/nvda/tree/release-2026.3)
> - Every number below was measured on this machine (2026-10-16); nothing is estimated. 3.3.9 adds the OCR-method
>   switch and the built-in RapidOCR parameter set.
> - Document order: **original first, fork below** — same convention as the readme and `manifest.ini`.

---

# Part 1: the original LION

The original LION is an NVDA global plugin that OCRs a screen area at a fixed interval and speaks only when the
text changes. It is used for subtitles (YouTube / Netflix / Bilibili / local players / live TV) and for text a
screen reader cannot reach (in-game menus, for example).

Its core design:

| Aspect | Original approach |
|---|---|
| OCR backend | ships `PaddleOCR-json.exe` (296 MB) plus models, talks to it over a `subprocess` pipe |
| Capture area | one area: `target` (navigator object / whole screen / current window / current control) + four percentage crops |
| Deduplication | speaks only when `SequenceMatcher(None, prev, cur).ratio() < threshold` |
| Filtering | regexes remove matched content from the joined text |
| Dependencies | bundled PIL (13.9 MB) |
| Gesture | `NVDA+Alt+N` |
| Licence | GNU GPL v2 or later; authors Stefan Moisei, Cary-rowen, anmi2004, hwf1324 |

The original's main constraints: a 310 MB add-on, a mandatory local engine process, exactly one OCR area, and no
way to hear several areas at once.

---

# Part 2: what this fork changes

## 1. Summary

| | Original LION 3.3.0 | LION modified 3.3.9 |
|---|---|---|
| OCR method | bundled `PaddleOCR-json.exe` over a pipe | **one of two: external PaddleOCR HTTP service (default) / built-in RapidOCR ([rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) inside NVDA)** |
| Capture areas | one | **a list of areas: add/edit/remove/reorder, each with a check box** |
| Speech | always interrupting | optional **queued speech** (`speech.Spri.NEXT`), no interruptions |
| Target per area | one global target | **each area picks its own** (navigator object / whole screen / current window / current control) |
| Deduplication | one global `prevString` | **independent per area** |
| Failure reporting | one announcement globally | **one announcement per area**, isolated |
| Add-on ID | `LION` | `LION-modified` (coexists with the original) |
| Config section | `lion` | `LION-modified` |
| Add-on size | 310.4 MB | **59.4 KB** |
| Third-party payload | bundled PIL 13.9 MB + engine 296.4 MB | none (stdlib + NVDA's own PIL); the built-in mode's optional dependency [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) is a separate open-source add-on and is not bundled |

### Key decisions and why

1. **stdlib `urllib.request`, not `requests`.** NVDA ships `requests`/`urllib3` inside
   `<NVDA install dir>\library.zip`, but those are NVDA's internal, versioned libraries. An add-on should not
   depend on the host's private packaging. The cost: no connection pooling (irrelevant on loopback) and
   hand-written timeout/error classification.

2. **The bundled `PIL/` was deleted.** It lived at `globalPlugins/lion/PIL/` while the code does
   `from PIL import ImageGrab`, which resolves to **NVDA's own PIL** (`library.zip` holds 105 `PIL/*` entries
   plus `PIL._imaging.pyd`). Those 13.9 MB were never used.

3. **The bundled engine was deleted rather than kept behind a switch.** The requirement is an external
   service; keeping a 296 MB second backend would double payload, test surface and configuration. For offline
   use, fall back to the original LION — both add-ons can coexist.

4. **The three capability flags are sent explicitly as `false`.** The server's pipeline config enables
   `use_doc_preprocessor` / `use_textline_orientation` so those capabilities *can* be requested, and PaddleX
   applies config defaults when a field is omitted. Omitting them made every request run UVDoc unwarping:
   measured 146 ms → 329 ms for a 1000×700 region.

5. **The area list is stored as one JSON string.** NVDA's `config.conf.spec` is configobj; with
   `list_values=True` a value containing commas is split into a list, and configobj has no good way to express an
   array of objects. Storing one JSON string makes **each write atomic** — a user can never end up with a
   half-updated area list — and all validation lives in `regions.loadFromJson()`; corrupted config degrades to
   the default instead of raising.

6. **`regions.py` imports no NVDA module.** The area maths (cropping, normalisation, migration) is the most
   error-prone part and the most valuable to test. Base-rectangle resolution is injected through a
   `resolveBase` callback, so 54 pure-logic cases run under plain Python with no NVDA.

7. **Queued speech uses `speech.Spri.NEXT`.** `ui.message(text, speechPriority=...)` supports priorities
   directly, and `NEXT` means exactly "speak after the current utterance finishes" (see NVDA's
   `speech/priorities.py`). No custom threads or sleeps are needed. With queueing off, `NOW` (interrupt) is
   used, which is the old behaviour.

8. **`SequenceMatcher` is constructed with `autojunk=False`.** `difflib` enables "autojunk" for sequences of
   length ≥ 200 and treats elements appearing more than 1% of the time as noise. CJK text has very repetitive
   common characters, so any shift in position or line order makes the similarity score **far too low**
   (measured: a 250-character repeated subtitle shifted by 30 characters scores 0.94 → 0.11). Since `classic`
   speaks when similarity is *below* the threshold, the same line is then spoken again on **every frame**.
   Recognition results are only tens of characters, so disabling the heuristic is accurate and essentially free.

9. **The config section does not follow NVDA configuration profiles.** A normal add-on config section is
   profile-aware: reads aggregate the active profile and writes land in the most recently activated profile
   (including the token and the area list). NVDA 2026.3 adds
   `config.configSections.registerSection(..., isBaseOnly=True)`, which writes the section to
   `customSections.yaml`, loads it before `ConfigManager` on the next start and adds it to
   `BASE_ONLY_SECTIONS`, so reads/writes then go only to the base config. Registration happens in
   `installTasks.py`; a sideloaded/scratchpad copy is caught by `ensureBaseOnlySection()` at import (effective
   on the next restart). NVDA 2026.1/2026.2 have no such API and keep the old behaviour.

10. **Why the threshold is per-area.** `threshold` is the sensitivity of `classic`: the text is spoken when the
    similarity to the last spoken text is **below** it, so a lower value is stricter and a higher value speaks
    more often. Different areas have very different sources (subtitles vs a game HUD), so one global value easily
    makes one area too chatty and another silent. Areas therefore carry an optional
    `classicThreshold` (0–1, `null` = inherit the global default). `commit`/`incremental`/`off` never read it;
    they use fixed constants and their own `dedupHoldMs`.

11. **Why an optional built-in RapidOCR instead of shipping another engine.** The requirement is "works offline",
    but LION should not bundle an engine and models again (rapidocr-nvda's package is about 65 MB). On NVDA 2026.3+,
    rapidocr-nvda exposes a stable service API v1 inside the same process
    (`builtins._rapidOcrService` / `sys.modules["rapid_ocr_service"]`), so LION calls it directly and its package
    size barely changes. External stays the default: 3.3.8 behaviour, configuration and error semantics are
    unchanged, and an old config without `backend` falls back to `service` via `normalizeBackend()`. The two modes
    **never fall back automatically**: a built-in failure returns 906/907 instead of silently switching paths.

12. **Why the built-in advanced parameters are JSON that stores only non-defaults.** rapidocr-nvda exposes 19
    caller parameters; a default of `{}` means "follow everything", keeps the config small and stays
    backward-compatible. `-1` (numbers) and an empty string (switches/enums) mean **not sent**, matching
    rapidocr-nvda's own advanced-parameter semantics; `builtinParams.loadAdvanced()` drops unknown keys,
    out-of-range values and basic items, so a corrupt config degrades to "follow everything". The basic items
    (minimum recognition score, detection longest side) map to `textScore` / `detLimitSideLen`, and the request
    timeout maps to `recognize(..., timeout=)`. Parameters locked by RapidOCR's own advanced settings win (its
    documented behaviour); the model and language are constructor parameters in RapidOCR's official usage, so LION
    does not choose them per call and only shows them read-only.

13. **Why the UI uses named groups and preceding labels.** NVDA uses the `wx.StaticText` immediately before a
    control as its accessible name; `wx.SpinCtrlDouble` / `wx.DirPickerCtrl` are composite windows whose focused
    inner HWND has no label, so they read as "edit box". The settings panel and advanced-parameter tabs therefore
    use `wx.StaticBoxSizer` named groups, and dialogs use standard OK/Cancel
    (`CreateStdDialogButtonSizer` + `SetAffirmativeId`/`SetEscapeId`) plus an initial focus.
    Controls added directly to a `StaticBoxSizer` (whether via `addItem` or a `ButtonHelper`)
    must be parented to `group.staticBox`, not to the panel; otherwise wx may lay them
    outside the group (for example, a checkbox can overlap the previous group).
    After changing a label or calling `Wrap()` on such a child, call the **panel's**
    `self.Layout()`; `StaticBox.Layout()` does not re-run the panel sizer and can leave
    the hint and summary overlapping.
    `tests/test_accessibility.py` locks these rules down with static checks.

14. **Why lite shares the OCR-method and advanced-parameter code.** `ocrClient.py`, `builtinParams.py` and
    `advancedDialog.py` have the full edition as their single source and are copied into the lite staging at build
    time, so the two editions cannot drift apart. lite's confspec also gains `backend` / `builtinAdvanced`
    (19 entries), while its UI stays single-area.

## 2. Layout

```
LION-modified/
├── AGENTS.md                             # maintenance workflow and agent rules (read this first)
├── src/                                  # packaging root: zipped verbatim into the .nvda-addon
│   ├── manifest.ini                      # declaration (original description/log first, fork below)
│   ├── installTasks.py                   # registers the config section as base-only (NVDA 2026.3+)
│   ├── globalPlugins/lion/
│   │   ├── __init__.py                   # GlobalPlugin: confspec, migration, multi-area loop, queued speech
│   │   ├── regions.py                    # area model — parse/normalise/crop geometry/migration/area threshold
│   │   ├── ocrClient.py                  # OCR clients: HttpOcrClient / RapidOcrClient / buildClient
│   │   ├── builtinParams.py              # NEW: built-in RapidOCR advanced-parameter schema and JSON cleaning (no wx)
│   │   ├── advancedDialog.py             # NEW: the Advanced... dialog — four tabs, 19 parameters
│   │   └── lionGui.py                    # settings panel + area editor dialog
│   ├── doc/{zh_CN,en}/readme.md          # original text first, fork section below
│   ├── doc/{zh_CN,en}/readme.html        # generated by scripts/make_readme_html.py
│   ├── doc/dsh-badge.png                 # official PNG copy for the manual badge (rendered at 121×20)
│   ├── doc/style.css
│   └── locale/zh_CN/{manifest.ini,LC_MESSAGES/{nvda.po,nvda.mo}}
├── scripts/
│   ├── build_addon.ps1                   # hygiene → html → zip → re-inspect → SHA256
│   └── make_readme_html.py               # readme.md → readme.html (no markdown library on this host)
├── tests/
│   ├── nvda_stubs.py                     # NVDA environment stubs + configobj resolution
│   ├── vendor/configobj/                 # pure-Python configobj copy (manifest/spec validation)
│   ├── test_ocr_client.py                # HTTP client + built-in RapidOcrClient / buildClient (incl. live service)
│   ├── test_builtin_params.py            # NEW: 19-parameter schema, -1/empty default semantics, JSON cleaning
│   ├── test_accessibility.py             # NEW: UI accessibility static checks (named groups, labels, standard buttons)
│   ├── test_regions.py                   # area model, pure logic (offline)
│   ├── test_dedup.py                     # four dedup strategies (pure logic, virtual time)
│   ├── test_plugin_integration.py        # multi-area loop, queued speech, merged capture, migration, OCR method, live end-to-end
│   ├── test_lite_variant.py              # lite edition source/artifact/translations/plugin lifecycle/shared modules
│   ├── test_manifest_and_config.py       # declaration, confspec, badge, installTasks and the AGENTS.md workflow
│   ├── test_package.py                   # structural validation of the .nvda-addon
│   ├── test_readme_html.py               # readme.html generator image/link support
│   ├── probe_service.py                  # liveness + one real OCR call
│   ├── bench_http.py                     # end-to-end benchmark (area × format)
│   └── artifacts/                        # measured output
├── docs/                                 # this file, the maintenance workflow and the Chinese original
├── rapidocr-nvda/                        # optional third-party add-on source (not part of this repo, not bundled)
└── dist/                                 # LION-modified-3.3.9.nvda-addon + file listing
```

> Per-file case counts grow with every release and are no longer hard-coded here; the baseline is 421 cases, and
> 3.3.9 adds `test_builtin_params.py` and `test_accessibility.py` and extends the client/integration/lite/
> manifest/package cases. Use the `Ran N tests` line from the test run as the source of truth.

## 3. Environment and reproduction

**No new environment and no system changes are needed.** Example test environment:

| Purpose | Path |
|---|---|
| Python for tests/benchmarks | `python` (3.12; `PIL` is optional for the real-capture cases) |
| Target NVDA | `%ProgramFiles%\NVDA` (**2026.3**, Python **3.13**; the add-on requires at least 2026.1) |
| OCR service (external mode) | `http://127.0.0.1:23353`, deployed under `<service-deploy-dir>` |
| Service token (external mode) | `<service-deploy-dir>\config\api_token.txt` |
| [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) (built-in mode, optional) | separate open-source add-on (currently 0.5.0, service API v1); not part of this repo, called only through its public service API |

### Run everything

```powershell
cd <repository-root>
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'        # REQUIRED: otherwise __pycache__ appears under src/ and packaging fails
python -W ignore::ResourceWarning -m unittest discover -s tests -p 'test_*.py'
```

- `PYTHONDONTWRITEBYTECODE=1` is mandatory: the tests import `src/globalPlugins/lion`, and without it
  `src/` gains `__pycache__`, which both `build_addon.ps1` and `test_package.py` reject.
- Most cases are fully offline. Two groups touch the live service:
  `test_ocr_client.LiveServiceTests` and `test_plugin_integration.ServiceProbeTests` (the latter runs the whole
  chain: real capture → real encoding → real HTTP → parsing). Both **skip** when the service is unreachable.
- Fully offline: `$env:LION_SKIP_SERVICE_PROBE = '1'` and `$env:LION_TEST_LIVE = '0'`.
- Retarget with `$env:LION_TEST_URL` / `$env:LION_TEST_TOKEN` / `$env:LION_TEST_TOKEN_FILE`.

### Do not install packages into the conda environment

This project does not require `pip install configobj` (avoid polluting a shared environment).
`tests/vendor/configobj/` holds a pure-Python copy (from
[DiffSK/configobj](https://github.com/DiffSK/configobj), 5.1.0, the same upstream as the
`configobj` 5.1.0 bundled in NVDA 2026.3). `nvda_stubs.loadConfigObj()` prefers an installed
version and falls back to this copy.

### Liveness and benchmarks

```powershell
python tests\probe_service.py
python tests\bench_http.py --repeat 5 --out tests\artifacts\bench_http.json
```

### Rebuild

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\build_addon.ps1 -Variant full -Python python
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\build_addon.ps1 -Variant lite -Python python
```

- `-ExecutionPolicy Bypass` is required when the system execution policy refuses unsigned scripts.
- Choose the interpreter with `-Python` or `$env:LION_PYTHON` (the `python` on PATH may be an unusable Store stub).

**Artifact-directory rule: the build script only overwrites the same-name bundle.** It never deletes other files
in `dist/`; the public repository does not commit `dist/` and release packages are distributed through GitHub
Releases. `test_package.DistHygieneTests` only checks that no build temporaries are left in `dist/`.
The script writes `dist/`, `tests/artifacts/` and (via `make_readme_html.py`) `src/doc/*/readme.html`; a lite
build also creates the `build/lite/` staging directory and copies `ocrClient.py`, `builtinParams.py` and
`advancedDialog.py` from the full edition there (single source). It **never installs the add-on and never touches
NVDA's configuration**.

**Package first, then run the full suite**: the package-level cases (`test_package`, the lite artifact checks)
only run when a bundle is present in `dist/`; they verify the version, the entry list, the size budget and that
"the artifact matches `src/`". Running the tests without packaging silently skips these package cases.

## 4. External service API contract

### Endpoints

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | unauthenticated liveness, returns `{"logId","errorCode":0,"errorMsg":"Healthy"}` |
| GET | `/openapi.json` | unauthenticated OpenAPI document; `paths` lists the mounted endpoints (3.3.6 model-list fallback) |
| POST | `/ocr` | PP-OCRv6 fast profile, screen content → lines + boxes + scores (default endpoint) |
| POST | `/ocr-acc` | accurate profile (medium models); only mounted when the service runs with `-OcrAccurate` |
| POST | `/layout-parsing` | PaddleOCR-VL document parsing → layout blocks + Markdown; ~3 s for a small image, 7–13 s per page (optional endpoint) |

**Model list (3.3.6)**: this service has **no** `/models` endpoint and no `model` field in the request schemas — the
pipeline is chosen at start-up by the yaml. The client probes in order of convention: `GET /models` (OpenAI style,
`data[].{id, endpoint}`) → `GET /v1/models` → falls back to enumerating POST endpoints from `GET /openapi.json`.
The fallback uses endpoint paths as ids and the UI labels the source as "OpenAPI endpoint list" instead of pretending
it is a real model list.

### Authentication

Any one of (case-insensitive); the add-on uses the first:

```http
Authorization: Bearer <token>
X-API-Key: <token>
Token: <token>
```

`/health`, `/docs`, `/openapi.json`, `/redoc`, `/favicon.ico` are exempt. A wrong token yields **HTTP 401 + JSON**:

```json
{"logId":"xxx","errorCode":401,"errorMsg":"Unauthorized: missing or invalid token",
 "hint":"Set header  Authorization: Bearer <token>"}
```


**Fast token check (used by the 3.3.6 "test connection" button)**: the token middleware runs before routing, so a
request body **without `file`** (`{"fileType": 1}`) returns `401` for a bad token and `400/422` for a good one.
No inference is triggered, so it is fast even for PaddleOCR-VL.

### `/ocr` request

`Content-Type: application/json`; `file` is Base64 (an image URL also works).

| Field | Required | Sent by add-on | Meaning |
|---|---|---|---|
| `file` | yes | yes | Base64 image content |
| `fileType` | no | yes (`1`) | `1`=image, `0`=PDF |
| `visualize` | no | yes (`false`) | return the visualisation image; `ocrImage` is absent when false |
| `useDocOrientationClassify` | no | yes (`false`) | document orientation |
| `useDocUnwarping` | no | yes (`false`) | UVDoc unwarping (never for screenshots) |
| `useTextlineOrientation` | no | yes (`false`) | text-line orientation |
| `textDetLimitSideLen` | no | only if setting > 0 | detection longest side; smaller is faster (1280 was not faster here) |
| `textRecScoreThresh` | no | only if setting > 0 | server-side low-score filtering |
| `returnWordBox`, `logId` | no | no | unused |

The field set was verified against `paddlex__inference__serving__schemas__ocr__InferRequest` in `/openapi.json`.

### `/ocr` response (only what is used)

```jsonc
{
  "logId": "...", "errorCode": 0, "errorMsg": "...",
  "result": {
    "ocrResults": [
      {
        "prunedResult": {
          "rec_texts":  ["助力双方交往", ""],     // text; empty strings DO occur at low confidence
          "rec_scores": [0.998, 0.0],
          "rec_polys":  [[[x1,y1],[x2,y2],[x3,y3],[x4,y4]], ...],
          "rec_boxes":  [[x1,y1,x2,y2], ...],
          "textline_orientation_angles": [...],
          "model_settings": {...}
        },
        "ocrImage": "..."        // only when visualize=true
      }
    ]
  }
}
```

**Empty strings must be filtered.** A real 3840×2160 capture returned 126 entries including `""` with
`score=0.0`; leaving them in makes `" ".join(...)` produce runs of spaces, which then register as a
"text change" and trigger speech.

### `/layout-parsing` response (supported since 3.3.6)

```jsonc
{
  "result": {
    "layoutParsingResults": [
      {
        "prunedResult": {
          "parsing_res_list": [
            {"block_label": "text", "block_content": "body text", "block_order": 1, "block_bbox": [x1,y1,x2,y2]},
            {"block_label": "table", "block_content": "<table>…</table>", "block_order": 2}
          ]
        },
        "markdown": {"text": "# title\n…", "images": {...}}
      }
    ]
  }
}
```

The add-on only takes **text**: blocks are sorted by `block_order`, `figure/image/chart/seal` and markup-looking
content (`<table`/`<html`/`<img`/`![…]`) are skipped, and `score` is set to `1.0` (VL has no per-line confidence, so
`scoreThresh` cannot accidentally drop everything). If there are no usable blocks it falls back to splitting
`markdown.text` by lines. A blank page (`parsing_res_list` empty) returns `code 100, data []`, not an error.

### Error semantics and code mapping

| Situation | `code` | Text logged/spoken |
|---|---|---|
| success | `100` | `data` = `[{"text","score"}, ...]` |
| empty/invalid address | `901` | `OCR service address is empty or invalid.` |
| refused / DNS / other OSError | `902` | `Connection failed: <reason>` |
| timeout (incl. `URLError("timed out")`) | `903` | `Request timed out after <n> seconds` |
| HTTP 4xx/5xx (401/400/422/500) | `904` | `Service responded with HTTP status code: <n>. <errorMsg/hint>` |
| response is not JSON | `905` | `Invalid JSON response: <reason>` |
| response `errorCode != 0` | `904` | server `errorMsg` + `hint` |
| response has no `ocrResults` | `905` | `No OCR result found in the response.` |

When `code != 100` the loop calls `reportFailure(label, regionId=...)`: **each area announces only its first
consecutive failure** (gated by `notifyOnError`) and logs the rest; one success resets that area's flag.

### Built-in RapidOCR service contract (3.3.9)

LION neither modifies nor bundles [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda); it only calls the **service API v1** that rapidocr-nvda exposes
inside the NVDA process:

- Service lookup: prefer `builtins._rapidOcrService` (a callable factory), then
  `sys.modules["rapid_ocr_service"].getService()`; if neither exists the add-on counts as not installed and
  `getRapidOcrService()` returns `None`. Every exception is swallowed so the external path is never affected.
- Public surface: `service.apiVersion` (v1), `service.getStatus()`,
  `service.recognize(image, params=..., timeout=...)`.
- `getStatus()` supplies `enabled` / `ready` / `models[]` (`task=det/rec`, `usable`) / `engine.models` selection;
  `rapidOcrInfo()` normalises it to `installed/apiVersion/enabled/ready/statusOk/models/selection/available` —
  read-only and never raises. `statusOk` is `False` when `getStatus()` raised, returned a non-dict or returned an
  empty dict, so the panel can show "Unable to read the RapidOCR status." instead of a wrong "not ready".
- `recognize()` takes a PIL image directly from LION (no encoding, no network) plus optional `params`, and returns
  `lines[{text,score,...}]`.
- Error mapping: `TIMEOUT` → 903; `NOT_READY` → **906** (built-in OCR unavailable);
  `NO_MODEL`/`MODEL_INVALID`/`VERIFY_FAILED` → **907** (built-in model unavailable); anything else → 904.
  A missing service object maps directly to 906.
- The call surface matches `HttpOcrClient` (`runImage` / `runBytes` / `lastError` / `lastErrorBrief`), so the loop
  needs no branch. There is **no automatic fallback**: 906/907 leave the choice of switching back to the user.
- rapidocr-nvda itself (currently 0.5.0, service API v1) is untouched. Models and language are managed in its own
  settings; LION never selects a model per call.

## 5. Code tour

### `dedup.py` (new in 3.3.3: four deduplication strategies, zero NVDA dependencies)

```
MODES = ("classic", "commit", "incremental", "off")     also the drop-down order
DEFAULT_HOLD_MS=1500 / HOLD_MIN_MS=500 / HOLD_MAX_MS=10000
MAX_PENDING_SECONDS=10.0                                safety release when text never settles
BOUNDARY_CHARS                                          punctuation only, never whitespace
SpeechEvent(text, reason)                               reason is logged and asserted in tests
DedupEngine
    observe(regionId, text, mode, holdMs, now, threshold) -> [SpeechEvent]
    reset() / resetRegion(id) / prune(configuredRegions)
    stateFor(regionId)                                  read-only snapshot for tests
```

**Design notes**

- **It never reads the clock.** `now` is passed in by the caller (the plugin uses `time.monotonic()`, the tests
  use virtual time), so the state machine is fully reproducible and the 100-plus cases in `test_dedup.py` run
  in milliseconds.
- **No translation initialisation and no NVDA imports** — deliberate; a test guards against reintroducing
  `import addonHandler`.
- **The classic branch is identical to 3.3.2**: speak only when
  `similarityRatio(lastSpoken, text) < threshold`.
- **The commit branch** records `holdSince` (when the text last changed) and speaks `text[lastSpoken:]` once
  `now - holdSince >= holdMs` and this segment has not been released yet — so a prefix extension only reads the
  new part.
- **The incremental branch** looks for a punctuation boundary and reads up to it, advancing the watermark; with no
  boundary it falls back to the "stable" release.
- **Replacement detection**: when the new text no longer starts with `lastSpoken` it is a different line, so
  `lastSpoken` and `watermark` reset — otherwise a new line would be swallowed as a continuation.
- **Forced release**: `now - unstableSince >= 10` s releases once (`reason="forced"`), so a scrolling or
  animated area cannot silence the feature entirely. `unstableSince` is refreshed only on growth/replace (real
  progress), so a normally long line being typed is not cut short by the 10-second guard.

### Typewriter timeline (virtual time, from `test_dedup.CommitModeTests`)

| Frame | Input | classic | commit (1500 ms) |
|---|---|---|---|
| t=1 | 你 | speaks "你" | silent |
| t=2 | 你好 | skipped | silent |
| t=3 | 你好冒险者 | speaks "你好冒险者" | silent |
| t=4 | 你好冒险者 (unchanged) | skipped | speaks "你好冒险者" |
| t=5 | 你好冒险者 (unchanged) | skipped | silent (segment already released) |

> Conclusion: `classic` emits fragments and never the complete sentence; `commit` speaks the whole line once it
> stops changing.

### `regions.py` (the multi-area core, no dependency on NVDA's UI or config)

```
NAVIGATOR_OBJECT=0 / WHOLE_SCREEN=1 / CURRENT_WINDOW=2 / CURRENT_CONTROL=3   # same values as the original target
TARGET_LABELS / TARGETS                   target names (English msgids) and legal values
DEFAULT_REGION                            whole screen, no crop, enabled, threshold inherits the global default
clampPercent / clampTarget                single-value normalisation
clampOptionalThreshold(value)             area threshold: 0–1 or None (inherit the global default)
resolveClassicThreshold(region, global)   resolve the effective classic threshold (area override first)
normalizeRegion(raw, index)               tolerant normalisation: missing fields, wrong types, out of range, long names; includes classicThreshold
normalizeRegions(items)                   list normalisation + unique ids
loadFromJson(text)                        tolerant parsing; `[]` means "the user really has no areas"
toJson(regions)                           compact JSON (keeps CJK readable)
defaultName(region, index)                falls back to "Area N"
clippedRect(base, crop, minSide, screen)  four-way percentage crop (same maths as the original cropRectLTWH)
unionRect(rects)                          union of several rectangles (the single capture for merge region capture)
regionRect(region, resolveBase, screen)   injected base resolution → the actual capture rectangle
migrateFromLegacy(conf)                   old target+crop keys → one area
pruneState(state, regions)                drop dedup/error state of removed areas
describe(region, index)                   list row text: name | target | top x left x right x bottom x
```

Geometry, unchanged from the original: `left = base.left + int(base.width * cropLeft / 100)`, the size is what
remains after cropping, the result is clamped by `resX - left` / `resY - top`, and the minimum side is 10 px.
A further guarantee: `cropLeft + cropRight ≤ 100` and `cropUp + cropDown ≤ 100` (excess trims right/bottom).

### `ocrClient.py` (HTTP client + built-in client)

```
BACKENDS = ("service", "builtin"); DEFAULT_BACKEND = "service"
CODE_LOCAL_UNAVAILABLE = 906 / CODE_LOCAL_MODEL = 907
normalizeBaseUrl / splitServiceUrl / composeUrl / parseModelList / parseOpenApiModels   # existing since 3.3.5–3.3.6
normalizeBackend(raw) -> "service" | "builtin"        # unknown values fall back to service
getRapidOcrService() -> service | None                # builtins._rapidOcrService / sys.modules["rapid_ocr_service"]
rapidOcrInfo() -> {installed, apiVersion, enabled, ready, statusOk, models, selection, available}
class HttpOcrClient: encodeImage / runImage / runBytes / parseResult / listModels / verifyToken / testConnection
class RapidOcrClient: params() / runImage / runBytes / lastError / isAvailable     # 3.3.9
buildClient(cfg) -> HttpOcrClient | RapidOcrClient    # 3.3.9
```

- `runImage(image)` is the common call surface: the HTTP client encodes and POSTs internally, while the built-in
  client hands the PIL image straight to `service.recognize(image, params=..., timeout=...)`.
- The built-in client never encodes and never touches the network; `params()` merges `builtinAdvanced` with the
  basic items (`textScore`/`detLimitSideLen` are written only when > 0).
- Built-in error mapping: `TIMEOUT` → 903; `NOT_READY` → 906; `NO_MODEL`/`MODEL_INVALID`/`VERIFY_FAILED` → 907;
  anything else → 904; a missing service object → 906.
- `rapidOcrInfo()`'s `statusOk` is `True` when a non-empty status was read; it is `False` (with `installed=True`)
  when `getStatus()` raised, returned a non-dict or returned an empty dict, so the panel can tell "not ready" apart
  from "cannot read the status".
- `buildClient()` is the only selection point: an invalid or missing `backend` falls back to `service`, so old
  configurations keep their behaviour.

### `__init__.py`

- Top: `ctypes` sets DPI awareness (physical pixels) and resolves `resX/resY`; on failure it degrades to `0, 0`.
- `confspec` (17 entries) + `config.conf.spec[CONFIG_SECTION]`; the old `target` and four crop keys are gone.
  3.3.9 adds `backend` (`option('service', 'builtin')`, default `service`) and `builtinAdvanced` (JSON, default `'{}'`).
- `ensureBaseOnlySection()`: on NVDA 2026.3+ and when the section is not yet in `BASE_ONLY_SECTIONS`, calls
  `config.configSections.registerSection(..., isBaseOnly=True)` as a runtime fallback (effective on the next
  restart); on 2026.1/2026.2 or when registration fails it only logs. A normal install does the same registration
  from `installTasks.py`.
- `reportProfileOverrides()`: once base-only is active, logs when an active configuration profile still contains
  this add-on's section, because those values are now ignored.
- `similarityRatio`: kept as a compatibility alias of `dedup.similarityRatio`; the similarity implementation
  exists in one place only, `dedup.py`.
- `ensureRegionsMigrated()`: migrates **only when the config has no `regions` key**, so a user who deleted every
  area in the dialog (written as `[]`) does not get an area resurrected.
- `makeOcrClient()`: hands the config to `ocrClient.buildClient()`, which returns `HttpOcrClient` or
  `RapidOcrClient` according to `backend`.
- `ocrClient()`: caches the client by a signature of the client-related settings (the signature includes `backend`
  and `builtinAdvanced`) and rebuilds it when they change; the polling loop no longer creates one per area per
  frame. The loop calls `runImage(image)` for both clients.
- `registerSettingsPanel()` / `unregisterSettingsPanel()`: **idempotent** registration and removal of the settings
  panel. `__init__` may run more than once on an add-on update or a module reload; the duplicate check stops two
  panels with the same name from appearing in Settings.
- `resolveBaseRect(target)`: returns a plain dict (not `RectLTWH`) to keep `regions` decoupled from NVDA types.
- `getRegionRects()`: `[(index, region, rect), ...]`, checked areas only.
- `captureRegionImage()` / `grabMergedImage()`: merged region capture (`mergeCapture`). When it is on, the union
  of all enabled areas is captured once and then cropped per area locally; a failed union capture or crop falls
  back to per-area captures, so the optimisation never loses text.
- `scanRegions()` → `(changedTexts, failures)`: per area, capture → encode → OCR; an exception or failure in one
  area never affects the others; with `mergeCapture` on and more than one checked area the union is captured only
  once. Each area first resolves its effective threshold with
  `regions.resolveClassicThreshold(region, global threshold)` and passes it to the dedup engine; each area also
  logs one debug line per cycle (mode / effective threshold / text length / event count), which is the fastest way
  to diagnose "one area is never spoken". Results are ordered, filtered and deduplicated.
- `speakTexts(texts)`: `queueSpeech` true → each text with `Spri.NEXT`; false → only the last with `Spri.NOW`.
- `OcrScreen()`: `scanRegions()` → per-area failure announcements → `speakTexts()`.
- `ocrLoop()`: waits between cycles with `threading.Event.wait(interval)` instead of `time.sleep`, so stopping
  wakes it immediately instead of waiting out the whole interval; an HTTP request already in flight still stops
  only after it returns.
- `terminate()`: removes the panel idempotently, sets `active=False`, wakes the wait event, drops the cached
  client and calls `speech.cancelSpeech()`.

### `builtinParams.py` (new in 3.3.9, no wx/NVDA-UI dependency)

```
BASIC_KEYS = frozenset(("textScore", "detLimitSideLen"))     # kept in the settings panel
OFFICIAL_NAMES = {key: "Global.max_side_len", ...}          # 19 keys -> RapidOCR official parameter names
PARAM_GROUPS = (("Image and global", items), ("Text detection", items),
                ("Orientation and recognition", items), ("Engine and threads", items))
PARAM_SPECS / PARAM_KEYS                                    # flat key -> (kind, options)
loadAdvanced(raw) -> dict                                   # clean JSON: unknown keys/basic items/-1/empty/out-of-range dropped
dumpAdvanced(values) -> str                                 # normalise + serialise (non-default values only)
summary(values) -> "All follow RapidOCR" / "N customised"
officialName(key) -> official parameter name
```

- kind: `int` / `float` (options are `(min, max)`), `tristate` (True/False/not sent), `enum` (allowed values).
- A numeric `-1` and an empty string (switches/enums) mean **not sent**; `loadAdvanced()` returns `{}` for any bad
  input and never raises.
- It only describes rapidocr-nvda's **public caller parameters** and has no wx dependency, so it is easy to unit
  test and to share with lite.

### `advancedDialog.py` (new in 3.3.9)

- `BuiltinAdvancedDialog`: titled "Built-in RapidOCR advanced settings"; the header explains the `-1`/"Follow
  official" semantics and where the basic items live.
- **4 tabs** = the `PARAM_GROUPS` titles (Image and global / Text detection / Orientation and recognition /
  Engine and threads), each a named group plus its parameters; labels are `<label> (<official name>)` and the
  official name is not translated.
- Controls: integers use `wx.SpinCtrl`, decimals a right-aligned `wx.TextCtrl` (a `-1` is allowed), switches/enums
  use `wx.Choice` with "Follow official" as the first item; **no `wx.SpinCtrlDouble`** (its composite window breaks
  label association).
- Standard OK/Cancel (`CreateStdDialogButtonSizer` + `SetAffirmativeId`/`SetEscapeId`), Esc cancels and Enter
  confirms, initial focus on the first item; a "Restore all official defaults" button at the bottom.
- The settings panel stores the result in `builtinAdvanced` (via `builtinParams.dumpAdvanced`) and it takes effect
  after the settings are confirmed.

### `lionGui.py`

- `LIONSettingsPanel`: five named groups (`wx.StaticBoxSizer`, in UI order):
  1. OCR method (`OCR method`): drop-down labelled `&Method:`, External PaddleOCR / Built-in RapidOCR, with a
     description line below;
  2. Current backend: `External PaddleOCR service` and `Built-in RapidOCR` — **only one is visible at a time**;
     `_setGroupVisible()` hides the other as a whole via `group.containerSizer.Show(group.sizer, visible)` +
     `Layout()`, **not** `ShowItems(False)` (which leaves about 24 px of blank space);
  3. OCR engine parameters: minimum recognition score, detection longest side, request timeout;
  4. OCR regions (full edition `OCR regions`: `&Region list:` label, add/edit/remove/move buttons, merged capture;
     lite `OCR area`: target + four crops);
  5. Speech and filters (`Speech and filters`): default similarity threshold, OCR interval, regex filters,
     `Announce &errors once`, queue speech (lite has no queue speech).
- `_builtinState(info)` maps `rapidOcrInfo()` to `(state, status, hint)`; the state table:

| state | Trigger | Status line | Hint |
|---|---|---|---|
| `missing` | `installed` is false | Not detected. | Install and enable rapidocr-nvda; Advanced is disabled and the summary hidden |
| `broken` | `statusOk=False` | Unable to read the RapidOCR status. | Check the NVDA log |
| `disabled` | `enabled=False` | RapidOCR is disabled in its settings. | Enable the service in Settings → RapidOCR |
| `no_models` | no usable det/rec and both `available`/`ready` false | Not ready: no usable detection or recognition model. | Import or select models in Settings → RapidOCR |
| `ready` | `available` or `ready` | Ready (detection: ...; recognition: ...). | Change the models and language in Settings → RapidOCR |

  `_applyBuiltinState()` updates the status line and hint, disables **Advanced...** when `missing` and hides the
  parameter summary when `missing`.
- Built-in status texts: "Not detected." / "Unable to read the RapidOCR status." / "RapidOCR is disabled in its
  settings." / "Not ready: no usable detection or recognition model." / "Ready (detection: ...; recognition: ...).";
  the matching next-step hints are documented in the four manuals.
- "Refresh status" (`onRefreshBuiltin`): first sets the status line to `Reading status...` and speaks it with
  `ui.message`, disables the button, reads `rapidOcrInfo()` on a background thread, and returns to the UI thread
  through `wx.CallAfter` → `_applyBuiltinProbeResult()`; a failure shows `Failed to read the RapidOCR status: %s`
  plus a hint to check the NVDA log, and the button is re-enabled.
- "Test / get models" (`onTestAndDiscover`): belongs to the external group only; the result area starts as
  `Not tested yet.`, and `setTestResult()` writes the result directly below the button and speaks it; all network
  probing runs on a **background thread** (2.5 s per step at most, about 10 s worst case).
- The area list uses `nvdaControls.AutoWidthColumnCheckListCtrl` (shipped by NVDA, accessible, Space toggles the
  check box, notifies through `wx.EVT_CHECKLISTBOX`, `CheckedItems` / `CheckItem` read and write state).
- Buttons: Enable all / Disable all / Add… / Edit… / Remove / Move up / Move down; `EVT_LIST_ITEM_ACTIVATED`
  also opens the editor.
- `RegionEditDialog`: named groups (Basic / Crop area / De-duplication): name, target (Choice), four crop spin
  controls, dedup strategy and stable threshold, plus the **classic similarity threshold** ("Use global similarity
  threshold" check box + a 0–100 spin control; editable only for `classic`, greyed out but remembered for the other
  strategies). `onOk()` validates "top+bottom ≤ 100, left+right ≤ 100" and **keeps the dialog open** with a message
  box when invalid; standard OK/Cancel, Esc cancels, Enter confirms, initial focus in the name field.
- `getRegions()` syncs the check boxes into the model before saving; `onSave()` writes the `regions` JSON
  (including each area's `classicThreshold`), `mergeCapture`, `queueSpeech`, `backend` and `builtinAdvanced`; the
  panel's global control is labelled "Default text similarity threshold (%)".
- **Mnemonic rule**: English msgids mark the mnemonic with `&`; in the Chinese `.po` msgstr the `&` must also be
  placed before an ASCII letter (`方式(&M)：`, `区域列表(&R)：`, `错误只提示一次(&E)`), never before a CJK
  character, otherwise NVDA reads "Alt+character".

## 6. Settings and measurements

### Settings (17 entries)

| Key | Type | Default | Notes |
|---|---|---|---|
| `backend` | string | `"service"` | **OCR method**: `service` = external PaddleOCR HTTP service (default) / `builtin` = built-in RapidOCR inside NVDA; unknown values fall back to `service` |
| `builtinAdvanced` | string | `'{}'` | built-in RapidOCR advanced-parameter JSON: **only non -1 / non "Follow official" entries** (below) |
| `serviceUrl` | string | `http://127.0.0.1:23353` | **service base address** (may include a reverse-proxy path, no endpoint) |
| `model` | string | `/ocr` | **model / OCR endpoint**: endpoint path or full URL, combined with `serviceUrl` |
| `serviceToken` | string | `""` | empty means no authorization header |
| `requestTimeout` | float | `15.0` | seconds, 1.0–120.0 |
| `imageFormat` | int | `1` (JPEG) | 0 = PNG |
| `visualize` | bool | `false` | enabling it is a large slowdown |
| `scoreThresh` | float | `0.0` | client-side second filter (the server also has `textRecScoreThresh`) |
| `detLimitSideLen` | int | `0` | 0 = do not send |
| `notifyOnError` | bool | `true` | announce a failure only once per area |
| `regions` | string | `'[]'` | JSON area list (below) |
| `mergeCapture` | bool | `false` | merged region capture: capture the union of all enabled areas once, then crop locally; off by default |
| `queueSpeech` | bool | `false` | true = queued, non-interrupting; false = interrupting |
| `threshold` | float | `0.5` | **global default** classic similarity threshold (0–1): spoken when similarity is below it, so a lower value is stricter; areas may override with `classicThreshold`; `classic` only |
| `interval` | float | `1.0` | seconds, 0.0–10.0 |
| `regexFilters` | string | `""` | regex filtering, applied to every area |

**Built-in RapidOCR parameters (`builtinAdvanced`, 3.3.9)**: 19 rapidocr-nvda public caller parameters arranged in
four tabs (Image and global / Text detection / Orientation and recognition / Engine and threads); the schema lives
in `builtinParams.PARAM_GROUPS`. The config **stores only non-default values**: numeric `-1` and
"Follow official" switches/enums are not written (so the default `{}` means "follow everything"). With
`backend=builtin`, the basic items `scoreThresh`/`detLimitSideLen` map to `textScore`/`detLimitSideLen` and
`requestTimeout` becomes `recognize(..., timeout=)`. If rapidocr-nvda's own advanced parameters lock the same item,
its value wins.

**lite has 19 entries**: the full edition's `regions`/`mergeCapture`/`queueSpeech` are replaced by the single-area
`target` plus four crop keys (`cropUp`/`cropDown`/`cropLeft`/`cropRight`); every other key (including
`backend`/`builtinAdvanced`) is identical.

**Merge region capture (`mergeCapture`, off by default)**: by default each enabled area is captured separately
(N areas = N captures). When it is on and more than one area is checked, the **union** of all areas is captured
once and then cropped per area in memory (1 capture + N crops). This cuts the number of captures from N to 1, but
the union can be much larger than the individual areas put together — the farther apart the areas and the larger
the screen, the slower the single capture — so it is off by default and left to users whose areas are close
together or overlapping. A failed union capture or crop falls back to per-area captures automatically, so no text
is lost.

**First-start migration (3.3.6)**: if the config has no `model` key, the old full `serviceUrl` is split into
`(base, model)`. `splitServiceUrl()` guarantees that "split then compose" equals 3.3.5's `normalizeBaseUrl()` result
(8 round-trip cases lock this), so upgrading users keep exactly the same request URL.

Area object dedup and threshold fields:

| Key | Type | Default | Notes |
|---|---|---|---|
| `dedup` | string | `"classic"` | strategy: `classic` (similarity) / `commit` (speak once stable) / `incremental` (follow and append) / `off` (speak every change) |
| `dedupHoldMs` | int | `1500` | "stable" threshold in ms, 500–10000; only used by `commit`/`incremental` |
| `classicThreshold` | float \| null | `null` | per-area classic threshold override (0–1); `null` = inherit the global `threshold`; `classic` only |

**Per-area threshold (3.3.8)**: `classic` compares each area against its own last spoken text, so the threshold
also applies per area: the area override wins, and `null` (which includes every legacy config) inherits the global
default. `commit`/`incremental`/`off` never read it (they use fixed constants and their own `dedupHoldMs`), so
changing the global threshold does not affect them.

Area object fields:

```jsonc
{"id": 1, "name": "字幕", "enabled": true, "target": 1,
 "cropUp": 70, "cropDown": 0, "cropLeft": 0, "cropRight": 0,
 "dedup": "classic", "dedupHoldMs": 1500, "classicThreshold": null}
```

### End-to-end latency (`tests/artifacts/bench_http.json`, 3840×2160, incl. base64 and HTTP round trip)

| Area | Format | min | **p50** | max | lines |
|---|---|---|---|---|---|
| full 3840×2160 | JPEG | 294.4 | **301.6** | 307.8 | 87 |
| full 3840×2160 | PNG | 446.8 | **472.1** | 1131.2 | 87 |
| 1920×1080 | JPEG | 133.9 | **141.9** | 148.5 | 50 |
| 1920×1080 | PNG | 164.5 | 166.4 | 180.7 | 51 |
| subtitle 3840×540 | JPEG | 75.2 | **79.3** | 92.5 | 22 |
| subtitle 3840×540 | PNG | 101.9 | 102.9 | 104.5 | 23 |
| subtitle 3840×259 | JPEG | 28.0 | **29.7** | 44.3 | 7 |
| subtitle 3840×259 | PNG | 39.9 | 41.7 | 56.3 | 4 |

**With several areas the total is roughly the sum of the parts** (one request in flight at a time). At the
default one-second interval, a "subtitle strip" plus a "chat" area costs about 100–150 ms — plenty of headroom.

## 7. Test system

| File | Coverage |
|---|---|
| `test_ocr_client.py` | URL normalisation/composition/migration split, payload, response parsing (incl. PaddleOCR-VL layout blocks), three-tier model discovery, token verification, all stub-server error paths, `testConnection`, live-service cases; **3.3.9 adds `RapidOcrClient` (parameter assembly, 906/907, timeout) and `buildClient` (backend selection / unknown-value fallback)** |
| `test_builtin_params.py` | **new in 3.3.9**: metadata completeness for 4 groups × 19 parameters, `-1`/empty default semantics, cleaning of unknown keys/out-of-range/basic items, JSON round trip, `summary()`/`officialName()` |
| `test_accessibility.py` | **new in 3.3.9**: UI accessibility static checks (see below) |
| `test_regions.py` | JSON round trip and tolerance, normalisation and bounds, four-way crop geometry, **area union (merged capture)**, **per-area classic threshold (normalise/inherit/resolve)**, base-resolution fallbacks, legacy migration, state pruning, list row text, **dedup field normalisation** |
| `test_dedup.py` | **the four dedup strategies** plus 3.3.5 regressions: typewriter whole-line, stability window, clear-then-repeat, line-by-line append, whole-line replacement, truncated tail, 10 s forced release, punctuation boundaries, English words not split, state lifecycle (virtual time), incremental-jitter regressions, fuzzy anchor, punctuation-only filter, digit changes, **≥200-character repeated-text autojunk regression** |
| `test_lite_variant.py` | lite edition: manifest identity, localised-manifest parsing, isolated config section, **19 settings (incl. `backend`/`builtinAdvanced`)**, no shared-module copy in the source tree, the three staged modules byte-identical to the full edition, model composition, concise wording, translation coverage, bundle checks, **built-in client selection, empty-frame grace, autojunk, plugin lifecycle and idempotent registration, base-only registration, profile documentation, local badge PNG** |
| `test_plugin_integration.py` | config-section independence; area migration and **service-address migration (3.3.6)**; only checked areas captured; per-area crop and target; **different strategies per area**; **per-area threshold override/inherit and "other modes ignore the threshold"**; per-area dedup and failure isolation; queue/non-queue priorities and order; state cleanup after edit/remove; regex filtering and whitespace collapsing; **merged region capture (incl. failure fallback)**; **idempotent settings-panel registration**; **base-only runtime registration and profile detection**; toggle script; loop exit; **3.3.9 built-in backend (906/907 per area and no HTTP fallback; client signature rebuilt on backend/builtinAdvanced changes)**; **live end-to-end cases** |
| `test_manifest_and_config.py` | manifest fields and apiVersion; **original description/log first, fork below**; confspec defaults, out-of-range, booleans, JSON-with-commas not split, **`backend`/`builtinAdvanced` defaults**; **dsh badge policy (no legacy declarations, local PNG for manuals, plain-text attribution in manifests)**; **installTasks SPEC/self-containment/exception swallowing**; **AGENTS.md workflow document (sections/commands/links/badge)**; source hygiene (no engine/PIL/bytecode remnants, `regions.py` free of GUI imports, `dedup.py` free of NVDA imports, translatable strings, .po contents) |
| `test_package.py` | artifact naming, forbidden entries, required entries (incl. `regions.py`/`dedup.py`/`builtinParams.py`/`advancedDialog.py`/`installTasks.py`/`doc/dsh-badge.png`), no original override, size budget, doc references, **readme original sections before the fork section**, **manifest original block first**, **readme.html badge rendering**, translation catalog, artifact matches `src/` file-for-file |
| `test_readme_html.py` | readme.md → readme.html image and linked-image (badge) support, plain links and HTML escaping do not regress |

**Per-file case counts grow with each release**: the baseline was 421 cases; 3.3.9 adds `test_builtin_params.py`
and `test_accessibility.py` and extends the client/integration/lite/manifest/package cases. The `Ran N tests` line
from the test run is the source of truth, so no hard-coded total lives here. Everything runs with a single
`unittest discover` (artifact cases are skipped when there is no `dist/`, live cases when the service is offline).

**Accessibility static checks (`test_accessibility.py`)**: no NVDA/wx runtime is needed; the test reads
`lionGui.py` / `advancedDialog.py` and asserts: no `wx.SpinCtrlDouble`, `wx.DirPickerCtrl` or `.SetName(` used as a
label; the settings panel and advanced-parameter tabs must use `wx.StaticBoxSizer` named groups; the advanced dialog
must have a 4-page `wx.Notebook` + `CreateStdDialogButtonSizer` + `SetAffirmativeId`/`SetEscapeId` + initial focus;
list controls must be preceded by `StaticText`; labels must go through `addLabeledControl`/`associateElements`;
switching the OCR method must use `_setGroupVisible` to hide the inactive backend group (not merely disable it) and
must really collapse it via the stored `group.containerSizer` + `container.Show(group.sizer, visible)`; the group titles must be
`OCR engine parameters` / `Speech and filters` (the old `Recognition parameters` / `Speech` must not come back);
the built-in status model must contain `_builtinState`, `_applyBuiltinState`, `builtinHintText`,
`BUILTIN_STATUS_READING`, `BUILTIN_STATUS_FAILED` and `NOT_TESTED`; the old `_serviceInputs`/`testBuiltin` code must
not come back. It runs with the full suite; there is no separate command.

**Localisation rule check in `test_manifest_and_config.py`**: `testNoMnemonicBeforeChinese` flags any
`msgstr "…&<CJK>"` in either `.po` — the `&` must sit before an ASCII letter (for example `错误只提示一次(&E)`).
The same test also requires the 3.3.9 UI strings (`&Method:`, `&Region list:`, `OCR engine parameters`,
`Speech and filters`, `Not tested yet.`, the five status texts and hints) in both the sources and the `.po`.

**How the plugin is tested without NVDA**: `test_plugin_integration.py` replaces
`gui`/`wx`/`api`/`ui`/`tones`/`speech`/`scriptHandler`/`globalPluginHandler`/`screenCurtain`/`locationHelper`/`PIL`
with `types.ModuleType`/`MagicMock` stubs and loads `__init__.py` as the `lion` package via
`importlib.util.spec_from_file_location`. `ui.message` becomes a collector that also records
`speechPriority`, so "what is spoken, at which priority, in which order" is directly assertable.

**Two traps in the live end-to-end case** (documented in the code):
1. Every other case feeds `FakeImage`, which the server rejects with **422 Invalid input file** — the live case
   must swap in a real screenshot.
2. `PIL` is already stubbed, so Pillow's JPEG save does `import PIL.JpegImagePlugin` and fails (visible as
   `KeyError: 'JPEG'`). `PIL.Image`/`ImageFile`/`JpegImagePlugin`/`PngImagePlugin` must therefore be captured
   *before* the stub is installed and put back for that case.

## 8. Defects fixed / limitations removed

### 8.1 Regex filtering left stray whitespace (fixed in 3.3.1)

Original: `all_text = " ".join(...)` and only then `re.sub`. Line anchors matched nothing, and even a successful
match left extra spaces (`"广告 正文"` → `" 正文"`), which was written back to `prevString` and could make the next,
cleaner text look "changed" — or speak empty content. `filterText()` now collapses whitespace after filtering.

### 8.2 `autojunk` risk in similarity dedup (hardened in 3.3.2)

`difflib.SequenceMatcher` defaults to `autojunk=True`: for sequences of length ≥ 200 it ignores elements that
appear more than 1% of the time. CJK subtitles repeat common characters heavily, so any shift in position or
line order makes the similarity score far too low (a 250-character repeated subtitle shifted by 30 characters
scores 0.94 → 0.11); `classic` speaks when similarity is below the threshold, so the same line is then spoken
again **on every frame**. `similarityRatio()` now passes `autojunk=False`; dedicated tests lock down the dedup
semantics (thresholds 0 and 1, plus a ≥200-character repeated-text regression).

### 8.3 Structural limits of the single-area era (solved in 3.3.2)

- one area only → now several, each with a check box;
- no way to hear several areas → queued speech;
- one global `prevString` → independent per area;
- one failure affecting the whole round → isolated per area.

## 8. 3.3.4 fixes: OCR-jitter duplicates and whole-text re-reads

### 8.1 Bug 1: commit re-announced the same sentence

3.3.3 used an exact whole-string prefix test and overloaded `lastSpoken` as both "what was spoken" and
"the anchor":

```
if state.lastSpoken and not text.startswith(state.lastSpoken):
    state.lastSpoken = ""        # one frame of jitter wipes the memory
    state.watermark = 0
```

Real OCR differs by one character almost every frame, so:

```
t=3  你好冒险者欢迎来到新手村  -> spoken
t=4  你好冒险者欢迎来到新手材  -> prefix mismatch -> record wiped
t=5  你好冒险者欢迎来到新手村  -> hold restarts -> spoken again (duplicate)
```

### 8.2 Bug 2: incremental re-read from the beginning

`watermark` was a *position* anchor, zeroed by the same branch whenever a frame did not extend the
previous frame verbatim. Once it was zero, `findBoundary(text, 0)` returned the last punctuation mark
in the whole box, so speech restarted at the first character.

### 8.3 Bug 3: the 10-second guard cut normal typing

`pendingSince` was refreshed on every change, so a steadily growing line never aged it; at 10 seconds
`forced` fired and spoke half a sentence.

### 8.4 The fix (dedup.py in 3.3.4)

1. **Frame classification** `classifyChange(prev, cur)` → `same / empty / growth / jitter / replace`
   * `growth`: `cur.startswith(prev)` — the typewriter is still appending
   * `jitter`: whitespace-insensitive edit distance ≤ 1, common prefix ≥ 3 chars and ≥ 50% of the
     length (real bounded Levenshtein DP)
   * a difference only in a trailing ASCII digit/letter is `replace` (`frame 1` → `frame 2` is new content)
2. **Jitter never wipes memory**: `jitter`/`same` frames only update `lastSeen`; they do not touch
   `holdSince`, `announced`, and are never used as the spoken text.
3. **Speech uses `stableText`** (the last substantive frame), so jitter content is never spoken.
4. **Content anchor**: `announced` holds the prefix that was actually spoken; incremental computes its
   start with `commonPrefixSpoken(announced, text)` instead of a positional watermark.
5. **`_unspokenTail` ordering**: check truncation / same-length jitter first (return nothing), then
   prefix extension (return the new part), then replacement.
6. **Empty-frame grace**: state resets only after `max(2s, 2×hold)` of consecutive empty frames.
7. **Guard timer** `unstableSince`: reset on growth/replace, not on jitter — normal typing can never be
   cut, while a static-animation box still gets one forced announcement eventually.
8. **Rebuild state on strategy switch**, so a stale `released=True` from `classic` cannot mute `commit`.

### 8.5 Constants

| Constant | Value | Purpose |
|---|---|---|
| `JITTER_EDIT_DISTANCE` | 1 | max edit distance for "same sentence, jittered" |
| `JITTER_MIN_PREFIX` | 3 | min common prefix for jitter |
| `JITTER_MIN_PREFIX_RATIO` | 0.5 | min common-prefix ratio for jitter |
| `ALREADY_ANNOUNCED_RATIO` | 0.90 | fuzzy "we just said this" |
| `EMPTY_GRACE_SECONDS` | 2.0 | grace before an empty frame resets state |
| `MAX_PENDING_SECONDS` | 10.0 | safety release when nothing progresses |
| `MIN_CHUNK_CHARS` | 2 | minimum incremental chunk |
| `PREFIX_CAP` | 160 | prefix comparison scan cap |

### 8.6 New regression tests (`tests/test_dedup.py`)

`OcrJitterRegressionTests`, `BoundaryRegressionTests`, `ChangeClassifierTests`, `EmptyGraceTests`,
`ModeSwitchTests`: single-char misread, trailing punctuation flicker, lost space, one empty frame,
two variants alternating for 60 frames, "a jitter frame is never spoken", incremental never repeating a
prefix, one announcement per sentence, opening brackets are not boundaries, digit changes are new content.

### 8.7 3.3.5: incremental duplicates after stabilisation

After 3.3.4 the `commit` strategy was stable, but `incremental` still re-read the whole passage once the
sentence settled. Two compounding causes:

1. **The jitter test used a common-prefix ratio** (`classifyChange`:
   `prefix / length >= JITTER_MIN_PREFIX_RATIO`). A misread character near the start of a long line gives
   `3/26 = 0.12`, so the frame was classified as `replace`.
2. **`incremental` cleared `announced` on `replace`**, so `findBoundary(source, 0)` hit the first
   punctuation mark and speech restarted at character 0. `commit` already had the
   `ALREADY_ANNOUNCED_RATIO` guard, which is why only the incremental mode showed the bug.

Fix (`dedup.py`):

* `classifyChange` now uses a **length-aware edit distance**:
  `JITTER_EDIT_DISTANCE=1` for short lines, `JITTER_EDIT_DISTANCE_LONG=2` for lines of at least
  `JITTER_LONG_TEXT_LENGTH=12` characters (with `similarityRatio >= JITTER_LONG_MIN_SIMILARITY=0.8`);
  `shortSide < JITTER_MIN_LENGTH=3` is always `replace` (so choices such as `是`/`否` are not swallowed).
* New `differenceSnippet(a, b)` strips the common prefix/suffix; a difference containing an **ASCII digit**
  becomes `replace` (`frame 1`→`frame 2`, `HP: 100`→`HP: 90` are state updates).
* `commonPrefixSpoken` gained a third "**fuzzy anchor**" layer: when exact prefix and position tolerance
  both fail, a `SequenceMatcher` pass is used and, if coverage reaches `ANCHOR_MATCH_RATIO=0.85`, the end
  of the matched blocks becomes the resume point. Only for `len(spoken) >= ANCHOR_MIN_LENGTH=12`
  (short strings lack redundancy and would anchor incorrectly).
* `_incremental` now has the same `similarityRatio(announcedFull, source) >= ALREADY_ANNOUNCED_RATIO`
  guard as `commit`.
* New `hasSpeakableContent()`: punctuation-only fragments are not spoken on their own (the anchor still
  advances, so they are not retried).

New constants:

| Constant | Value | Purpose |
|---|---|---|
| `JITTER_EDIT_DISTANCE` / `JITTER_EDIT_DISTANCE_LONG` | 1 / 2 | jitter tolerance for short/long lines |
| `JITTER_LONG_TEXT_LENGTH` | 12 | "long text" threshold |
| `JITTER_LONG_MIN_SIMILARITY` | 0.8 | similarity floor when 2 edits are allowed |
| `JITTER_MIN_LENGTH` | 3 | too-short strings are never jitter |
| `ANCHOR_MATCH_RATIO` / `ANCHOR_MIN_LENGTH` | 0.85 / 12 | fuzzy anchor thresholds |

New regression tests (`tests/test_dedup.py`: 77 in 3.3.5 → 102, now 103):
`IncrementalJitterRegressionTests` (early/mid/two-char jitter, alternating variants, truncation, multi-sentence
box, genuine new sentence, digit change, punctuation-only, property assertion), `AnchorTests`,
`SpeakableChunkTests`, `DigitDifferenceTests`.

## 9. 3.3.6: custom model (OCR endpoint) and model-list discovery

### 9.1 Why "model" means endpoint

PaddleX serving is "one pipeline per app": the pipeline/model is chosen **at start-up** by the yaml, and neither
`/ocr` nor `/layout-parsing` has a `model` field in its request schema. PaddleX 3.7.2's serving layer only registers
`/health` — there is no `/models` endpoint. The only dimension a client can switch is therefore **which endpoint to
POST to**, which this add-on calls `model`.

`serviceUrl` consequently became a **service base address**:

```ini
serviceUrl = http://127.0.0.1:23353   ; base (a reverse-proxy prefix such as http://host/paddle is allowed)
model      = /ocr                     ; endpoint path, or a full URL (the base is then ignored)
```

Request URL = `composeUrl(serviceUrl, model)`: a full-URL model is used as-is; otherwise `base + "/" + model`;
an empty model falls back to 3.3.5's `normalizeBaseUrl()` behaviour (append `/ocr` when there is no path).

**Migration**: `ensureServiceMigrated()` runs only when the config has no `model` key and splits the old full address
with `splitServiceUrl()`. `splitServiceUrl()` + `composeUrl()` reproduce the old `normalizeBaseUrl()` result exactly
(8 round-trip cases lock this, including a `/paddle/ocr` proxy prefix).

### 9.2 Three-tier model discovery

`HttpOcrClient.listModels()` probes in order of convention and returns `(models, source, error)`:

| Tier | Request | `source` | Notes |
|---|---|---|---|
| 1 | `GET /models` | `models` | OpenAI style; an item may name its real endpoint via `endpoint`/`path`/`url` |
| 2 | `GET /v1/models` | `v1/models` | OpenAI-compatible implementations |
| 3 | `GET /openapi.json` | `openapi` | **fallback**: `paths` entries with `post`, excluding `/restructure-pages` |

`parseModelList()` tolerates `data` and `models` list keys and `id`/`name`/`model` identifier keys. Entries without a
routable endpoint are dropped (Ollama's `/api/tags` is such a shape), because the add-on must know where to POST.
When `source == "openapi"` the settings panel explicitly says "List source: OpenAPI endpoint list" instead of pretending
it is a real model list.

### 9.3 Merged button: test connection + get model list

`lionGui.onTestAndDiscover()` does the following in one click:

1. `listModels()` → refresh the editable combo box (it shows model ids and maps them to request endpoints internally);
2. on failure call `testConnection()` to distinguish "service unreachable" from "service has no model list";
3. `verifyToken()`: POST `{"fileType": 1}` (missing `file`) — 401 means a bad token, 400/422 means a good one, and no
   inference is triggered;
4. for endpoints other than `/layout-parsing`, send an 8×8 white image as a recognition test; skip it for VL and say so
   (a single VL request takes 3 s or more).

`onSave` stores the **request endpoint** (mapped through `modelEndpoints`), so the config semantics stay stable; any
hand-typed path or full URL is stored verbatim.

### 9.4 Text extraction for PaddleOCR-VL

`parseResult()` decides by response shape:

1. `prunedResult.rec_texts` present → PP-OCRv6 path (existing behaviour: drop empty strings and `scoreThresh`);
2. `prunedResult.parsing_res_list` present → sort by `block_order`, take `block_content`, skip
   `figure/image/chart/seal` and content starting with `<table`/`<html`/`<img`/`![`, set `score = 1.0`;
3. no usable blocks → split `markdown.text` by lines;
4. entries exist but carry no text → `100/[]` (a blank screen is not an error); neither structure → `905`.

### 9.5 Files touched

- `ocrClient.py`: `normalizeServiceBase` / `normalizeModel` / `composeUrl` / `splitServiceUrl` /
  `parseModelList` / `parseOpenApiModels` / `openapiUrl` / `_getJson`; `HttpOcrClient(..., model=)`, `listModels()`,
  `verifyToken()`, the VL branch of `parseResult()`. 3.3.9 adds `normalizeBackend()` / `getRapidOcrService()` /
  `rapidOcrInfo()` (with `statusOk`) / `RapidOcrClient` / `buildClient()` and the 906/907 constants.
- `__init__.py`: `model` added to `confspec` (14 entries in 3.3.6), `serviceUrl` default is now a base address,
  `ensureServiceMigrated()`, `makeOcrClient()` passes `model`; 3.3.9 adds `backend`/`builtinAdvanced` and routes
  `makeOcrClient()` through `buildClient()`.
- `lionGui.py`: editable `wx.ComboBox`, merged button `onTestAndDiscover`, `setModelChoices` / `modelTarget`.
- **Unchanged**: `dedup.py` (byte-identical to the 3.3.5 bundle), `regions.py`, the locally deployed server.

### 9.6 Explicit non-goals

- No server-side changes, no `/models` addition, no server patch: the `/models` probe is reserved for other/future
  compatible services.
- No per-pipeline feature work (layout, tables, formulas, charts, seals); only the common "text lines" capability.
- `detLimitSideLen` / `scoreThresh` / `visualize` have no effect on `/layout-parsing` (the server ignores them);
  the settings stay unchanged and this limitation is documented.

## 10. 3.3.7: shorter UI wording and the lite edition

### 10.1 Shorter wording (full edition)

Only strings in `lionGui.py` changed (behaviour, configuration keys and de-duplication are untouched), aiming at the
original add-on's concise style:

- strategy labels drop the long parentheses: `Classic (similarity)` / `Read once when stable` / `Read as it grows` /
  `Off (every change)`;
- shorter setting labels: `Stable after (ms):`, `&Queue speech`, `Service &token:`, `&Model / endpoint:`,
  `Return &visualisation image (slow)`, `Detection longest side (0 = default):`;
- the button is now `&Test / get models` (was "Test connection and get model list");
- shorter status messages: `Source: OpenAPI endpoints`, `Connected; model list unavailable: %s`,
  `Recognition test skipped (PaddleOCR-VL is slow).`.

The `.po` msgid/msgstr pairs were replaced and the `.mo` rebuilt; string assertions in `test_manifest_and_config`
and `test_package` were updated accordingly.

### 10.2 Lite edition (new parallel add-on)

Sources live in `variants/lite/src/` and are based on the single-area, near-original UI of 3.3.1:

| Item | Value |
|---|---|
| Add-on ID / summary | `LION-modified-lite` / "LION 修改版 lite" |
| Internal package | `globalPlugins/lionlite` (must differ from `lion`, otherwise NVDA's namespace collides) |
| Configuration section | `LION-modified-lite` (isolated from `LION-modified` and `lion`) |
| Settings | **19**: the 17 keys of 3.3.7 + `backend`/`builtinAdvanced` (3.3.9); `serviceUrl` defaults to `http://127.0.0.1:23353` |
| Shared modules | the **same sources** as the full edition: `ocrClient.py`, `builtinParams.py`, `advancedDialog.py`; no copy in the lite source tree |
| Behaviour | one area (target + four-way crop), classic similarity de-duplication, no queue, no per-area strategies; OCR method / advanced parameters match the full edition |
| UI | five named groups (OCR method / Current backend / OCR engine parameters / OCR area / Speech and filters) + model/endpoint combo box + "Test / get models" button |

Build with `scripts/build_addon.ps1 -Variant lite`: it copies the full edition's `ocrClient.py`,
`builtinParams.py` and `advancedDialog.py` into a temporary staging (`build/lite/globalPlugins/lionlite/`) before
packaging, producing `dist/LION-modified-lite-<version>.nvda-addon` and
`tests/artifacts/build-report-lite.json`. `make_readme_html.py` gained a `--src` option and reads the version from
the manifest.

### 10.3 Tests

- `tests/test_lite_variant.py` (new): manifest identity, isolated config section, 19 settings, no shared-module copy
  in the source tree, the three staged modules byte-identical to the full edition, model composition, built-in
  client selection, concise-wording assertions, translation coverage, bundled modules identical to the full
  edition;
- `test_package.py`: the full bundle is looked up by exact filename (so the lite bundle is not mistaken for it);
  the dist-hygiene test only checks for build temporaries;
- string assertions in `test_manifest_and_config.py` / `test_package.py` use the new short strings.

### 10.4 Version scheme

The major version follows upstream **3.3** (original LION 3.3.0); fork releases use **3.3.N** and this release is
**3.3.9** for both add-ons. Public versions are 3.3.1–3.3.9; release packages are distributed through GitHub
Releases.

## 11. 3.3.8: profile-global config, per-area threshold and robustness

### 11.1 The config section is fixed to the base configuration (NVDA 2026.3+)

Up to 3.3.7 the config section was a normal profile-aware section: reads aggregate the active configuration
profile and saves land in the most recently activated profile. Changing settings (including the token) while a
profile or trigger is active therefore wrote them into the profile, and switching profiles changed behaviour.

Since 3.3.8:

- `src/installTasks.py` registers
  `config.configSections.registerSection("LION-modified", SPEC, isBaseOnly=True)` after install/update
  (`LION-modified-lite` for the lite edition). `SPEC` is inlined and does not import `globalPlugins.*`; a failed
  registration is only logged and never aborts the installation.
- The registration is written to `%APPDATA%\nvda\customSections.yaml`, loaded **before** `ConfigManager` on the
  next start and added to `BASE_ONLY_SECTIONS`; reads and writes then go only to the base `nvda.ini` and never
  into a profile.
- `ensureBaseOnlySection()` in `__init__.py` is a runtime fallback for sideloaded copies, manual copies into the
  addons directory and the scratchpad; registration takes effect on the next restart. `reportProfileOverrides()`
  logs when an active profile still contains this add-on's section because those values are now ignored.
- **No `onUninstall` and no `unregisterSection`**: on the first start after an upgrade the previous version's
  `onUninstall` would delete the YAML the new version just registered.
- Limitation: NVDA 2026.1/2026.2 has no such API and remains profile-aware; edit settings under the base
  configuration there. Old profile values for this add-on are ignored (the user's profiles are not rewritten).

### 11.2 Per-area classic similarity threshold

- The area object gains `classicThreshold` (0–1, or `null` = inherit the global default);
  `regions.resolveClassicThreshold()` resolves the effective value.
- The area editor gains a "Use global similarity threshold" check box plus a 0–100 spin control; it is editable
  only for `classic` and greyed out (but remembered) for the other strategies.
- The panel's global control is now "Default text similarity threshold (%)"; it is used only when an area does not
  override the value.
- Semantics: `classic` **speaks when similarity is below the threshold, so a lower value is stricter**;
  `commit`/`incremental`/`off` never read it.
- Debugging: `scanRegions()` logs one debug line per area per cycle (mode / effective threshold / characters /
  events), so "one area is never spoken" can be diagnosed after raising the NVDA log level to debug.

### 11.3 Robustness, lite fixes and documentation

- The settings panel's "Test / get models" moved its network probing to a background thread and reports back with
  `wx.CallAfter` (it used to freeze the UI for up to about 10 s); the OCR client is cached by settings signature;
  the polling wait uses `threading.Event.wait`; settings-panel registration and removal are idempotent.
- The full edition gained optional merged region capture (off by default, see §6).
- lite fixes: `autojunk=False`, a 2-second empty-frame grace period, `cancelSpeech()` in `terminate()`, the dead
  whole-screen target branch removed, and idempotent settings-panel registration.
- Documentation: all AI declarations were replaced with the official dsh badge; the docs now cover configuration
  profiles, per-area thresholds and troubleshooting.

## 12. 3.3.9: OCR method, built-in RapidOCR and accessibility

### 12.1 OCR method (`backend`)

- The settings panel gains a named **OCR method** group with a `wx.Choice`: **External PaddleOCR** (`service`,
  default) or **Built-in RapidOCR** (`builtin`).
- `confspec` gains `backend` (`option('service', 'builtin', default='service')`). A config without the key reads
  the default `service`; unknown or hand-edited values fall back to `service` through
  `ocrClient.normalizeBackend()`, so 3.3.8 behaviour is unchanged.
- `__init__.py`'s `makeOcrClient()` now delegates to `ocrClient.buildClient(cfg)`; the `ocrClient()` cache signature
  includes `backend` and `builtinAdvanced`, so switching the method or editing advanced parameters rebuilds it.
- The loop calls `client.runImage(image)` uniformly: the external client encodes and POSTs, the built-in client
  hands the PIL image straight to rapidocr-nvda.
- The two modes **never fall back automatically**; a built-in failure returns 906/907, the panel reports it and the
  user decides whether to switch back.

### 12.2 Built-in RapidOCR (`RapidOcrClient`)

- `getRapidOcrService()` probes `builtins._rapidOcrService`, then
  `sys.modules["rapid_ocr_service"].getService()`; any failure returns `None` and never raises.
- `rapidOcrInfo()` is the read-only status (`installed/apiVersion/enabled/ready/statusOk/models/selection/available`)
  used by the panel; `statusOk=False` means `getStatus()` raised, returned a non-dict or returned an empty dict, so
  the panel shows "Unable to read the RapidOCR status." instead of a false "not ready". It neither writes
  rapidocr-nvda's config nor triggers recognition.
- `RapidOcrClient(timeout, score_thresh, det_limit_side_len, advanced)`: `params()` merges `builtinAdvanced` with the
  basic items (`textScore`/`detLimitSideLen` are written only when > 0) and calls
  `service.recognize(image, params=params or None, timeout=self.timeout)`; exceptions map to 906/907/903/904.
- lite shares this implementation (copied from the full edition at build time).

### 12.3 Advanced parameters (`builtinParams.py` + `advancedDialog.py`)

- 19 public caller parameters in 4 groups/tabs: Image and global / Text detection / Orientation and recognition /
  Engine and threads.
- Numeric `-1` and "Follow official" switches/enums are not written; `loadAdvanced` cleans and `dumpAdvanced`
  serialises; the default is `{}`.
- If RapidOCR's own advanced parameters lock the same item, its value wins; model/language are constructor
  parameters, so LION never selects them per call.
- Advanced-parameter changes can make RapidOCR rebuild its engine (it caches at most 2 instances) and the first model
  load can be slow; the 15-second default request timeout covers it.
- Details in §5 (`builtinParams.py` / `advancedDialog.py`) and the settings table in §6.

### 12.4 UI and accessibility rules

- Settings panel named groups (five, identical in the full edition and lite): OCR method / Current backend (external
  PaddleOCR service or built-in RapidOCR, only one shown) / OCR engine parameters / OCR regions (lite: OCR area) /
  Speech and filters. Control labels: `&Method:`, `&Region list:`.
- **Switching the OCR method hides the inactive backend group as a whole** via `_setGroupVisible()`:
  `group.containerSizer.Show(group.sizer, visible)` + `Layout()` (not `ShowItems(False)`, which leaves about 24 px
  of blank space); the external group keeps "Test / get models" and its result text (initially "Not tested yet."),
  the built-in group keeps "Refresh status" and "Advanced...".
- The five built-in states are mapped by `_builtinState()` to `(state, status, hint)`:
  `missing / broken / disabled / no_models / ready`; `_applyBuiltinState()` controls the status line, the hint, the
  Advanced button (disabled when `missing`) and the parameter summary (hidden when `missing`); a refresh first shows
  and speaks "Reading status..." and a failure shows "Failed to read the RapidOCR status: ...".
- Region editor groups: Basic / Crop area / De-duplication; the advanced-parameter dialog has 4 tabs.
- Every input has a preceding `wx.StaticText` label (`addLabeledControl`/`associateElements`); `SetName()` is not
  used as a label.
- Dialogs use `CreateStdDialogButtonSizer` + `SetAffirmativeId`/`SetEscapeId`: Esc cancels, Enter confirms, initial
  focus on the first item.
- `wx.SpinCtrlDouble`/`wx.DirPickerCtrl` are banned; decimal parameters use `wx.TextCtrl` validated/clamped on save.
- **Mnemonics**: English msgids mark the mnemonic with `&`; in the Chinese `.po` msgstr the `&` must be before an
  ASCII letter (`方式(&M)：`, `区域列表(&R)：`, `错误只提示一次(&E)`), never before a CJK character, otherwise NVDA
  reads "Alt+character".
- `tests/test_accessibility.py` and `test_manifest_and_config.testNoMnemonicBeforeChinese` static-check these rules;
  the four manuals and this guide document them.

### 12.5 rapidocr-nvda is untouched

- [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) is a separate open-source add-on (currently 0.5.0, service API v1): **not part of this repository, not bundled,
  not modified by this release**.
- LION only calls its public service API; it never writes its configuration or models. Models and language are
  changed by the user in Settings → RapidOCR.
- In RapidOCR's official usage the model and language are constructor parameters, not per-call parameters, so
  per-call model selection is not supported here either (the panel only shows the current models read-only).

## 13. Coexistence with the original: mechanism and caveats

- **Unique add-on ID.** NVDA keys add-ons on the manifest `name` (`AddonBase.name` in
  [addonHandler](https://github.com/nvaccess/nvda/blob/release-2026.3/source/addonHandler/__init__.py));
  installation directories are derived from it, so nothing is overwritten.
- **Separate config section**: `LION-modified` vs `lion`.
- **Separate translations**: the `.mo` is loaded from the add-on's own path
  (`Addon.getTranslationsInstance`).
- **Distinguishable panels**: the category label is the panel class's own `title`
  (`SettingsPanel.title` in `gui/settingsDialogs.py`); on a Chinese UI they read "LION" and "LION 修改版".
- ⚠️ **Gesture conflict**: both bind `NVDA+Alt+N`. NVDA's gesture map is a global namespace and
  `scriptHandler._findScript` takes the **first** matching script, so which add-on fires is not predictable.
  The user must either clear the original's `NVDA+Alt+N` in Input gestures, or rebind one of them.
  **This must be stated in the readme and in the delivery notes.**

## 14. Extension points

1. **`/layout-parsing` (document parsing).** `ocrClient.parseResult` already tolerates
   `result.layoutParsingResults[0].prunedResult.rec_texts`. A real "page → Markdown" feature needs a method
   reading `markdown.text` and its own gesture (7–10 s per page rules out the 1 s loop).
2. **Visual area picking.** Areas are still specified by percentages; a helper that previews the resulting
   rectangle (or prefills from the current target) would make setup much easier.
3. **Per-area overrides (partially implemented in 3.3.8).** `classicThreshold` can now be overridden per area;
   `regexFilters` / `interval` are still global, and optional fields in the area object would allow per-area values
   (`loadFromJson` is already an extensible dict structure).
4. **Connection reuse.** Each request opens a new TCP connection; irrelevant on loopback, worth revisiting for a
   remote service.
5. **Backoff.** Failures retry every `interval`; exponential backoff in `reportFailure` would quiet a dead service.
6. **Proxy handling.** `urllib` honours system proxy settings by default; set `no_proxy` if needed.
7. **Config-section registration (implemented in 3.3.8, see §11.1).** `installTasks.py` calls
   `config.configSections.registerSection(..., isBaseOnly=True)` at install time and
   `ensureBaseOnlySection()` is the runtime fallback. The minimum is still 2026.1 (older versions keep the
   `config.conf.spec` assignment and unchanged behaviour). Never call `unregisterSection` for uninstall clean-up:
   on the first start after an upgrade the old version's `onUninstall` would delete the freshly registered YAML.
8. **Module-cache clean-up (NVDA 2026.3, PR #20715, fixup #18971).** Keep `installTasks.py` self-contained: do not
   `import globalPlugins.*` from it, otherwise the first start after upgrading from 2026.1/2026.2 may still hit
   stale modules.

## 15. Known limitations and risks

| Limitation | Detail | Impact |
|---|---|---|
| External mode requires the service | no engine inside the add-on | unusable when the service is down (one announcement per area + logs) |
| Built-in mode requires NVDA 2026.3+ | rapidocr-nvda's minimum NVDA version is also 2026.3 | on 2026.1/2026.2 only the external mode works; the add-on's own minimum stays 2026.1 |
| Built-in mode never falls back | 906/907 are only announced | the user must switch back manually (documented in the UI) |
| Built-in mode depends on a third-party add-on | rapidocr-nvda is not bundled; its models/language live in its settings | users must install/enable it; model problems are diagnosed there |
| Built-in advanced parameters can rebuild the engine | RapidOCR caches at most 2 instances | the first recognition after a change can be slower; the default 15 s timeout covers it |
| Built-in parameters can be locked by RapidOCR | its own advanced settings win | LION cannot override; documented as "RapidOCR wins" |
| Line order is detection order | `rec_texts` order, joined with spaces | no effect on subtitles; whole documents need `/layout-parsing` |
| More areas cost time linearly | one request in flight at a time | only check the areas you need |
| Merged region capture has a cost | the farther apart the areas, the larger the union | off by default; on a large screen or with distant areas it can be slower than per-area captures |
| Computed against the primary screen only | `SetProcessDPIAware` + `GetSystemMetrics(0/1)`; `ImageGrab` does not enable `all_screens` | areas on a secondary display or at negative coordinates may capture the wrong region; single primary-screen use is unaffected |
| Stopping does not clear queued speech | already-queued texts finish playing | documented; disabling the add-on or quitting NVDA calls `cancelSpeech` |
| Profile-global settings only work on NVDA 2026.3+ | 2026.1/2026.2 have no `config.configSections` | older versions remain profile-aware; edit settings under the base configuration there |
| Old profile values for this add-on are ignored | once base-only is active only the base config is read | if settings look "reset" after upgrading, check whether they were saved while a profile was active; save once again |
| 3.3.9 UI and built-in mode need a real NVDA run | the tabbed UI, accessibility behaviour and the rapidocr-nvda integration were verified offline and packaged only | code paths are covered by integration cases + static checks; **after the first real install confirm the OCR-method switch, 906/907 announcements, the advanced dialog and the grouped region editor** |
| Gesture conflict | same default key | must be unbound manually (§13) |
| Token stored in clear text in `nvda.ini` | NVDA config is plain text anyway | mind the config directory permissions on shared machines |
| Service listens on `0.0.0.0` | LAN-reachable, token-only protection | the add-on can target a remote host, but consider the exposure |

## 16. Change checklist

1. Run `python -W ignore::ResourceWarning -m unittest discover -s tests -p 'test_*.py'` (with
   `PYTHONDONTWRITEBYTECODE=1`).
2. New UI string? Add it to `src/locale/zh_CN/LC_MESSAGES/nvda.po` and recompile the `.mo`:
   ```powershell
   python <python-env>\Tools\i18n\msgfmt.py `
     -o src\locale\zh_CN\LC_MESSAGES\nvda.mo src\locale\zh_CN\LC_MESSAGES\nvda.po
   ```
   (`test_package.BundleTranslationTests.testEveryPluginStringHasAnEntry` catches omissions.)
3. Changing a readme? Run `scripts\build_addon.ps1`, which regenerates the HTML.
4. **When editing docs or the manifest, preserve "original first, fork below"** — dedicated cases in
   `test_manifest_and_config` and `test_package` check the ordering.
5. Changing the area model or crop maths? Update `regions.py`, `test_regions.py`, and the expectations of the
   "checked areas only / per-area crop" cases in `test_plugin_integration`.
6. Changing a setting? Update `confspec`, the `lionGui.py` control, `onSave()`, the table in §6, and keep
   `ConfigSectionTests.testSpecHasEveryKey` accurate (17 keys in the full edition / 19 in lite).
7. Changing the OCR method or built-in parameters? Update `ocrClient.buildClient`/`RapidOcrClient`,
   `builtinParams.PARAM_GROUPS`, `advancedDialog.py`, both `confspec`/`SPEC` pairs and the lite staging; extend
   `test_builtin_params.py`, `test_ocr_client.py`, `test_plugin_integration.py`; update the four manuals and this
   guide. **Do not modify rapidocr-nvda itself.**
8. Changing the UI? Follow the accessibility rules in §12.4 (five named groups, preceding labels, standard buttons,
   no composite controls, whole-group show/hide via `containerSizer.Show`, five built-in states), update the `.po`
   (the `&` goes before an ASCII letter) and rebuild the `.mo`, run `tests/test_accessibility.py` /
   `test_manifest_and_config`, and rebuild both bundles.
9. Bumping the version? Update `manifest.ini` `version` (it names the artifact), both manifests, the locale
   manifests, the manuals, README/CHANGELOG/release-notes and `test_package.EXPECTED_VERSION`.
10. After packaging, record the SHA256 and size, and ship `tests/artifacts/build-report.json`.
11. **Attribution rules**: every public document ends with the official dsh badge (Markdown: Shields.io linked
    badge; plugin manuals: the local `../dsh-badge.png` official copy; `manifest.ini`/locale manifest: the plain-text
    line `Powered by dsh — https://github.com/deepseek-ai/deepseek-harness`). Never restore the legacy AI
    declarations. After changing a manual, rerun `scripts/make_readme_html.py` (packaging also regenerates it).
12. Changing the config section or adding a key? Update `SPEC` in `src/installTasks.py` and
    `variants/lite/src/installTasks.py` (`InstallTasksTests` asserts they match the plugin confspec via AST).
13. Changing the process, commands or release boundaries? Update the root `AGENTS.md`,
    `docs/发布流程.md` and this guide, then run the documentation tests.

## 17. Licence and credits

- Original LION: Stefan Moisei, Cary-rowen, anmi2004, hwf1324 (GPL v2 or later).
- This fork: **xiaoshunxing** — external PaddleOCR service integration, multi-area OCR, queued speech,
  settings panel, regex-filter defect fix, packaging slimming and the test system, OCR-method and accessibility
  rebuild.
- Built-in mode depends on **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)**, a separate open-source third-party add-on (service API v1): not part of this
  repository, not bundled, not modified; see its own project for authors.
- Attribution appears in `manifest.ini` `author`, both readmes, and the changelog in
  `locale/zh_CN/manifest.ini`.
- Releases must stay GPL v2+ and must not remove the original authors.

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
