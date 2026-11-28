# What can this add-on do?
LION is an add-on that performs automatic Optical Character Recognition (OCR) on specific screen areas at predefined intervals.  

Why is it called "smart"? Not because I developed it, nor because the "i" makes a clever acronym.  

Since it performs repeated OCR scans on the same screen area, it would normally read identical text multiple times - which isn't ideal. To solve this, I implemented a mechanism that prevents speech output when newly recognized text closely matches previous results.

# What can I use it for?
My primary purpose for developing this add-on was subtitle reading. Its working principle enables it to read various types of screen-based subtitles, including those on YouTube, Netflix, Bilibili, embedded subtitles in AVI files, and even live TV captions!  

When using, always set videos to full-screen mode as it mimics human visual perception. Larger text yields better recognition results, though accuracy isn't perfect. For optimal performance:  
- Enlarge subtitle fonts when possible  
- Use high-resolution displays  
The OCR engine isn't flawless and may struggle with certain graphics.  

Beyond subtitles, it can monitor screen text that isn't directly accessible, like video game menus. However, it cannot recognize highlighted text selections.

# How do I use it?
To start with default settings: Press <kbd>NVDA+ALT+N</kbd>. LION will perform full-screen OCR every 1 second and only speak when text changes.  

For customization:  
1. Navigate to <menupath>NVDA menu > Preferences > LION Settings</menupath>  
2. Example use case: Video files might display logos in the top-left corner that get read alongside subtitles. The next section explains solutions.  

**Available settings**:  
1. **OCR Interval**: Frequency of OCR operations (0.1-10 seconds)  
2. **OCR Target**: Screen area to scan (Options: Current Control/Current Window/Navigation Object/Full Screen)  
3. **Crop Pixels (Top/Bottom/Right/Left)**: Trims unwanted areas in Full Screen/Current Window modes. Useful for ignoring persistent logos - e.g., cropping 10% from top removes top-left logos. For efficiency, you might crop 70% from top as subtitles typically occupy the lower third.  

# Changelog
## Version 2.0
1. Complete OCR engine overhaul using PaddleOCR-json for improved accuracy  
2. Implemented add-on template for easier compilation  

## Version 1.15
1. Adapted for NVDA 2022.1 compatibility  
2. Completed interface translations  
3. Added shortcut customization in <menuitem>Input Gestures</menuitem> dialog  
4. Added warnings when initiating OCR during screensaver/black screen  
5. Changed default shortcut to <kbd>NVDA+ALT+N</kbd>  

## Version 1.12
1. Ensured compatibility with NVDA 2021.1  
2. Fixed various bugs  
3. Updated activation/deactivation sounds  

## Version 1.11
Fixed a major YouTube full-screen mode bug  

## Version 1.1
1. Crop settings now affect Current Window mode  
2. Added similarity threshold (0-1) for gaming scenarios:  
   - Compares current text with previous output  
   - 0: All texts considered identical (unusable)  
   - 1: Always speaks (even duplicates)  
   - Default: 0.5  

## Version 1.0
Initial release

--------

# Changes in this fork (LION modified 3.3.9)

Choose one of two OCR methods: the default **External PaddleOCR** HTTP service (the add-on ships no OCR engine and
talks to a separately deployed service) or the **Built-in RapidOCR** add-on inside NVDA (fully offline).
The add-on supports several OCR areas, per-area de-duplication, queued speech and a service test — the controls
useful for screen-reader users. 3.3.9 also rebuilds the interface for accessibility.

## Relationship to the original LION

| | Original LION | LION modified |
|---|---|---|
| OCR backend | Bundled PaddleOCR-json.exe subprocess | **External PaddleOCR HTTP service (default) / built-in RapidOCR ([rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda), optional)** |
| Add-on size | about 310 MB | about 100 KB |
| Add-on ID | LION | LION-modified (can be installed **alongside** the original) |
| Config section | lion | LION-modified (no overlap) |
| Default gesture | NVDA+Alt+N | NVDA+Alt+N (see "Gesture conflict") |
| OCR areas | one area | **several areas, each with a check box** |
| De-duplication | similarity only | **four strategies, chosen per area** |
| Speech | interrupting | can be switched to **queued** |

Both add-ons can be installed together because their IDs, package names and configuration sections differ; the shared default gesture needs rebinding.

## OCR method

The first named group in the settings panel, **OCR method**, chooses the OCR backend; exactly one is active.
The drop-down inside is labelled **Method:**.

| Option | Behaviour | Requirements |
|---|---|---|
| **External PaddleOCR** (default) | Connects to a separately running PaddleOCR HTTP service; identical to 3.3.8 | NVDA 2026.1+; you run the service |
| **Built-in RapidOCR** | Calls the rapidocr-nvda add-on inside the NVDA process (service API v1); **fully offline**, no network and no external service | NVDA **2026.3+**; **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)** installed and enabled (open-source project, currently 0.5.0) |

- The panel has five named groups: **OCR method / Current backend / OCR engine parameters / OCR regions /
  Speech and filters**. The "Current backend" group shows only the selected backend: "External PaddleOCR service"
  in external mode or "Built-in RapidOCR" in built-in mode; the other group is hidden entirely and the layout
  re-tightens, so **no blank space** is left (it is not merely disabled).
- The two modes **never fall back automatically**: a built-in failure only announces 906/907. Switch back to
  "External PaddleOCR" yourself when you need the external service.
- A switch takes effect as soon as the settings are saved; no NVDA restart is needed.
- LION itself still supports NVDA 2026.1 minimum; the built-in mode needs 2026.3+, so on 2026.1/2026.2 only the
  external mode is available.
- **Getting rapidocr-nvda**: the built-in mode depends on the open-source [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)
  add-on (a separate NVDA add-on, not bundled with this one; NVDA 2026.3+ required). Download, installation and model
  import are described in its project.

## Built-in RapidOCR

With **Built-in RapidOCR** selected the group is read-only; there is no model picker:

- **Status line**: exactly one of the five states below, each with a next-step hint:

| Status line | Meaning | Next step |
|---|---|---|
| Not detected. | No rapidocr-nvda service found | Install and enable [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) (NVDA 2026.3+ required) and press **Refresh status**; **Advanced...** is disabled and the parameter summary hidden while missing |
| Unable to read the RapidOCR status. | Reading its status raised an error or returned empty | Press **Refresh status** again; if it persists, check the NVDA log |
| RapidOCR is disabled in its settings. | The service is disabled in rapidocr-nvda's own settings | Enable the service in Settings → RapidOCR and press **Refresh status** |
| Not ready: no usable detection or recognition model. | No usable detection or recognition model | Import or select models in Settings → RapidOCR and press **Refresh status** |
| Ready (detection: ...; recognition: ...). | Ready for offline OCR | Change the models and language in Settings → RapidOCR |

- **Change the models and language in Settings → RapidOCR.** LION never writes rapidocr-nvda's configuration and
  does not choose a model per call (in RapidOCR's official usage the model and language are constructor parameters,
  not per-call parameters).
- **Refresh status** re-reads rapidocr-nvda's readiness and current models. After clicking, the status line shows and
  speaks "Reading status..." and the button is disabled; on success the state and hint above are shown, on failure
  it shows "Failed to read the RapidOCR status: ..." with a hint to check the NVDA log, and the button is re-enabled.
- **Advanced...** opens the advanced-parameter dialog for the 19 caller parameters (see "Advanced parameters").
  It is disabled when rapidocr-nvda is not detected, and the parameter summary is hidden.

Error codes:

| Code | Meaning | What to do |
|---|---|---|
| **906** | Built-in OCR unavailable (rapidocr-nvda missing, not enabled, or disabled in its own settings) | Install/enable [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) and restart NVDA; or switch back to External PaddleOCR |
| **907** | Built-in model unavailable (no usable detection/recognition model, or model verification failed) | Import or select models in Settings → RapidOCR and retry |

The built-in mode **does not fall back** to the external service; speech announces only the code and a short reason,
details go to the NVDA log.

## Advanced parameters

The **Advanced...** dialog splits the remaining **19** rapidocr-nvda caller parameters into **4 tabs**:

| Tab | Main parameters |
|---|---|
| Image and global | max/min side length, minimum padded height, padding aspect ratio, preprocessing, vertical padding, word boxes |
| Text detection | binarisation threshold, box threshold, box unclip ratio, max candidates, side-limit type, score mode, dilation |
| Orientation and recognition | orientation threshold, orientation batch size, recognition batch size |
| Engine and threads | inference threads, operator threads |

Rules:

- The official RapidOCR parameter name is shown in brackets after each label (for example `Global.max_side_len`);
  official names are not translated so they can be matched against RapidOCR's documentation.
- A value of **-1**, or **"Follow official"** for a switch/enumeration, means **the parameter is not sent**, so RapidOCR
  uses its official default; only non-default values are stored in the configuration.
- The basic items (**minimum recognition score**, **detection longest side**, **request timeout**) live in the settings
  panel and are not repeated here; minimum score and detection longest side apply to both OCR methods (the built-in
  mode passes them to RapidOCR as `textScore` / `detLimitSideLen`), and request timeout is the maximum wait for one
  built-in recognition.
- If RapidOCR's own advanced parameters lock the same item, **RapidOCR wins** (documented public behaviour).
- The dialog has "Restore all official defaults", standard OK/Cancel, **Esc cancels and Enter confirms**, and focuses
  the first item when opened.
- Changing advanced parameters can make RapidOCR rebuild its engine (it caches at most 2 instances), so **the first
  load of a model can be slow**; the 15-second default request timeout normally covers it.

## Interface and accessibility

This release rebuilds every panel around how NVDA screen-reader users actually navigate, following rapidocr-nvda's
accessibility rules:

- **Named groups**: the settings panel is split into five named groups — "OCR method / Current backend (external
  PaddleOCR service or built-in RapidOCR, only one shown) / OCR engine parameters / OCR regions / Speech and
  filters" — and NVDA announces the group names; **switching the OCR method shows only the active backend group and
  hides the other one entirely with a re-tightened layout** (not merely disabled, and no blank space is left); the
  region editor is grouped too (Basic / Crop area / De-duplication).
- **Preceding labels**: every input control has a static text label before it, so tabbing reads "label + control type"
  instead of just "edit box".
- **Tabs**: the advanced-parameter dialog uses four tabs; tab names are readable and tab order follows the visual order.
- **Standard dialog buttons**: standard OK/Cancel; **Esc closes and Enter confirms**; the initial focus is the first
  meaningful control (the name field in the region editor, the first item in the advanced dialog).
- **No composite controls**: `wx.SpinCtrlDouble` and `wx.DirPickerCtrl` (whose internal HWND breaks label association)
  are no longer used, and `SetName()` is not used as a label; decimal parameters are text fields validated on save.
- **Mnemonics**: labels carry a shortcut letter (for example "Method:", "Region list:" and "Announce errors
  once"); the Chinese translation shows the letter in brackets, so NVDA reads the letter instead of "Alt+character".
- These rules are guarded by the accessibility static checks (`tests/test_accessibility.py`, plus the mnemonic
  check in `tests/test_manifest_and_config.py`) run with the full suite before a release.

## Running the external OCR service (External PaddleOCR only)

The default **External PaddleOCR** method needs a PaddleOCR HTTP service. A local service is recommended: latency is
lower and the token stays local. The examples below use `http://127.0.0.1:23353`; replace these values with those of
the deployment.

The service decides which endpoints exist; these are common examples, not fixed parts of the add-on:

- `/ocr` — fast screen OCR, the usual choice for subtitles.
- `/ocr-acc` — an accurate profile, when the deployment enables it.
- `/layout-parsing` — PaddleOCR-VL document parsing; slower, so raise the request timeout.

Configure the connection under **NVDA menu → Preferences → Settings → LION modified**:

1. **OCR service URL** — base address only, for example `http://127.0.0.1:23353`; do not append an endpoint.
2. **Model / endpoint** — `/ocr` initially; choose a listed endpoint or type another path or full URL.
3. **Service token** — the token issued by the deployment; masked, and empty sends no authorization header.
4. Press **Test / get models** and read the result below the button.

The request URL is the base address plus the endpoint: `http://127.0.0.1:23353` + `/ocr` →
`http://127.0.0.1:23353/ocr`. The same rule applies to `/ocr-acc` and `/layout-parsing`. A full URL in **Model /
endpoint** replaces the base address, so the service can run on another host.

### Test / get models

One button runs four checks and reports each result below it:

1. **Health** on `/health`.
2. **Model list** — `GET /models`, then `GET /v1/models`, then the OpenAPI endpoint list; the source is labelled when the result is not a true model list. The combo box is editable, so an unlisted endpoint can be typed in.
3. **Token** — a request body without `file` returns 401 for a bad token and 400 or 422 for a good one; no inference runs.
4. **Recognition** — an 8×8 white image goes to fast endpoints; skipped for `/layout-parsing`.

### PaddleOCR-VL notes

`/layout-parsing` is a document parser and much slower; raise the timeout (initial 15 s, maximum 120 s). Only text is used,
in layout-block order; tables, formulas, charts and seals are skipped. Detection longest side and minimum recognition score have no effect.

## How to use it

Press `NVDA+Alt+N` to start or stop. Each cycle captures and recognises every checked area once and speaks only text
that counts as changed. With a subtitle area and a chat area checked and queued speech on, both are spoken without
interruption.

### OCR areas

**Settings → LION modified** contains a region list with three columns: region name, target and crop.

- **Check box** — Space or the mouse toggles an area; only checked areas run, and unchecking keeps the settings.
- **Add / Edit / Remove** — use the buttons or Enter; each area has a name, a target and four crop percentages.
- **Order and bulk** — "Move up" / "Move down" set queued speech order; "Enable all" / "Disable all" toggle every area.
- **Target** — navigator object, whole screen, current window or current control.
- **Crop** — percentages of the target rectangle: top and left offset it, bottom and right shrink it. "Whole screen + crop 70% from above" gives the lower 30% strip where subtitles usually sit.
- Top plus bottom, and left plus right, may not exceed 100%; the editor refuses such combinations.

For subtitles, one or two strip areas with about 70% cropped from the top work well: smaller areas are faster and
produce less irrelevant text. Upgrading from an earlier single-area edition, or from the original add-on, converts the
old target and crop values into one area named "Area 1" on first start; the recognised region is unchanged.

## Gesture conflict

The original LION and LION modified both default to `NVDA+Alt+N`; with both enabled the binding is ambiguous. Clear the
key on one add-on, or bind a different shortcut to "Toggle OCR" for either in NVDA's Input Gestures dialog.

## De-duplication

Classic de-duplication assumes text appears complete in one frame, as subtitles do. Typewriter dialogue arrives one
character at a time, so each frame extends the previous one and similarity keeps climbing; after the first character is
spoken, the rest may be judged unchanged. This fork adds strategies for that case, chosen per area.

| Strategy | Best for | Behaviour |
|---|---|---|
| Classic (similarity) **default** | Subtitles, text that appears at once | Speaks when similarity to the previous text is below the threshold; the original behaviour |
| Read once when stable | **RPG dialogue, typewriter effects** | Waits until text stops growing, then speaks the whole line once |
| Read as it grows | Very long dialogue (10 s or more) | Releases phrases at punctuation while text is still being typed |
| Off (every change) | Troubleshooting | Speaks every change |

A strategy is chosen under Settings → LION modified → select an area → Edit…; **Stable after (ms)** defaults to 1500
(range 500–10000). Lower it for fast typing, raise it for slow typing or jittery OCR. For games, **Read once when
stable** at 1500 ms is recommended; for very long dialogue use **Read as it grows**. De-duplication decides **what** is
spoken; queued speech decides **in which order**.

**Per-area classic threshold**: only Classic uses the similarity threshold, and each area has its own value by
default ("Use global similarity threshold" checked, i.e. the panel's default). Uncheck it to set a value from 0 to
100 for that area only. The text is spoken when similarity is **below** the threshold, so a lower value is
stricter and a higher value speaks more often; a digit/template change (for example "Round 1" → "Round 2") is very
similar, so raise that area's threshold if you want to hear it. The other strategies ignore the threshold.

### Behaviour details

- **The box clears, then the same line appears again** (repeated shop dialogue): the line is spoken again by design.
- **Line-by-line append** (line 1, then line 2): only the new line 2 is spoken; line 1 is not repeated.
- **The whole line is replaced**: the new text is spoken in full.
- **Text that never stops changing**: one forced reading happens after at most 10 seconds, so nothing is lost.
- **Two areas cover the same text**: each area de-duplicates on its own, so the text is read twice; keep one.
- **Punctuation-only fragments** (a stray `!`) are not spoken alone, while digit changes (`frame 1` → `frame 2`) count as new content and are never swallowed as jitter.

## Queued speech

**Queue speech** is recommended when several areas are active.

| | Off (default) | On |
|---|---|---|
| Several areas | Each cycle speaks only the last area whose text changed | Every changed area is queued in list order and spoken without interruption |
| Mechanism | NVDA's "speak now" priority, cutting off the previous utterance | NVDA's "speak next" priority, waiting for the previous utterance |

With queued speech on, pressing `NVDA+Alt+N` to stop does not clear texts that are already queued; they finish playing.
Disabling the add-on or quitting NVDA clears the queue.

## Merge region capture (optional)

The settings include a check box: **Merge region capture** (off by default).

| | Off (default) | On |
|---|---|---|
| Captures | Each checked area is captured separately (N areas = N captures) | The union of all areas is captured once and then cropped per area (1 capture) |
| Best for | Areas far apart on a large screen | Areas close together or overlapping (for example a subtitle strip directly above a dialogue box) |
| Cost | The number of captures grows with the number of areas | The union can be much larger than a single area; the farther apart the areas, the slower the single capture |

Recommendation: leave it off; turn it on when you have two or three areas that sit **close together** and capture time seems to be the bottleneck, then compare the actual latency before deciding.
Even with it on, a failed union capture or crop falls back to per-area captures automatically, so no information is lost.

## Configuration profiles

- **NVDA 2026.3 or later**: this add-on's settings are **always stored in the base configuration** and do not follow
  configuration profiles or triggers. Switching a profile does not change speech behaviour, and saving settings
  writes only to the base `nvda.ini`.
- After the first install/upgrade, **restart NVDA** to switch to this global mode. Values this add-on previously
  saved into a profile are ignored; save the settings again if needed.
- **NVDA 2026.1/2026.2**: the API does not exist, so the add-on still follows the active profile; edit settings
  under the base configuration (with no profile active).

## Settings

The settings panel is organised into five named groups: **OCR method / Current backend / OCR engine parameters /
OCR regions / Speech and filters**. "Current backend" shows only the group of the active OCR method: "External
PaddleOCR service" in external mode or "Built-in RapidOCR" in built-in mode.
The OCR method, the built-in status and the advanced parameters are described above; the region list is under
"OCR areas", de-duplication under "De-duplication", queued speech and merged capture in the two sections above, and
profiles in the previous section. The remaining settings are listed here.

### OCR method (choose one)

The drop-down is labelled **Method:**.

- **External PaddleOCR** (default) — uses the external OCR service; identical to 3.3.8.
- **Built-in RapidOCR** — calls rapidocr-nvda inside NVDA, fully offline; the group shows the models and readiness
  read-only, **Refresh status** updates them, and **Advanced...** adjusts the 19 caller parameters (see "Advanced
  parameters").

### Current backend

- **External PaddleOCR service** — see below.
- **Built-in RapidOCR** — see "Built-in RapidOCR" above.

### External PaddleOCR service

1. **OCR service URL** — base address only, for example `http://127.0.0.1:23353`; do not append an endpoint.
2. **Model / endpoint** — `/ocr` initially; choose a listed endpoint or type another path or full URL.
3. **Service token** — the token issued by the deployment; masked, and empty sends no authorization header.
4. **Image format** — `JPEG` (default, smaller and faster) or `PNG` (lossless, larger and slower).
5. **Return visualisation image (slow)** — off by default; drawing and encoding make it substantially slower.
6. **Test / get models** — health, model list, token check and a fast-endpoint recognition test in one click.
   The result area below the button starts as "Not tested yet." and the result is shown directly below the button
   (and spoken).

### OCR engine parameters

1. **Minimum recognition score (%)** — default 0; raising it discards low-confidence text. The external service filters again; the built-in mode passes it to RapidOCR as `textScore`.
2. **Detection longest side (0 = default)** — 0 uses the server configuration (external) or the RapidOCR default (built-in).
3. **Request timeout (ms)** — default 15000; raise it for a slow or busy external service, or for the maximum wait for one built-in RapidOCR recognition.

### OCR regions

The list is preceded by the label **Region list:**; the list, the add/edit/remove and move up/down buttons and
**Merge region capture** are described under "OCR areas" and "Merge region capture".

### Speech and filters

1. **Default text similarity threshold (%)** — default 50; the default for Classic. Each area can override it in the editor (see "De-duplication"). Text is spoken when similarity is **below** the threshold, so a lower value is stricter; it only affects Classic, not "Read once when stable", "Read as it grows" or "Off".
2. **OCR interval (ms)** — 100 ms to 10 s. With several areas the times add up; a cycle that overruns starts the next immediately, and cycles never overlap.
3. **Regular expression filters (one per line)** — matches are removed from the result, for example to suppress a watermark. Lines are joined into one before filtering, so `^` and `$` do not match an individual line; use a plain keyword such as `Sponsored` or `[^\s]*keyword[^\s]*`; leftover whitespace is collapsed.
4. **Announce errors once** — on by default; a failure is announced once per area and then only logged.
5. **Queue speech** — off by default; when on, every changed area is queued in list order (see "Queued speech").

## Performance reference

Reference environment: 3840×2160; the values are indicative and depend on the hardware and service.

| Capture area | Format | End-to-end (p50) |
|---|---|---|
| Full screen | JPEG | **302 ms** |
| Full screen | PNG | 472 ms |
| 1920×1080 area | JPEG | **142 ms** |
| Subtitle strip 3840×540 | JPEG | **79 ms** |
| Subtitle strip 3840×259 | JPEG | **30 ms** |

Area size dominates the cost; with several areas the total is roughly the sum of the parts, and cropping to the subtitle strip remains the largest saving.

These values are for the external PaddleOCR service. The built-in RapidOCR runs inside the NVDA process: its
latency depends on the CPU, the image size and the selected models, and the first call also has to load the
models, so it can be noticeably slower at first.

## Known limitations

- **The external service is required in External PaddleOCR mode** — with the service down, nothing can be recognised;
  each area announces one error and then logs.
- **Built-in mode never falls back** — a built-in RapidOCR failure only announces 906/907; switch to External
  PaddleOCR manually instead of waiting for an automatic fallback.
- **Built-in mode depends on a third-party add-on** — NVDA 2026.3+ plus rapidocr-nvda (currently 0.5.0, service API v1);
  models and language can only be changed in Settings → RapidOCR, and parameters locked by RapidOCR's own advanced
  settings win over LION.
- **Advanced parameters can rebuild the RapidOCR engine** — it caches at most 2 engine instances, so the first model
  load after a change can be slow; the default 15-second request timeout covers it.
- **Text order** — lines are joined in detection order, not guaranteed reading order. Use `/layout-parsing` for whole documents.
- **No document parsing** — whole-page to Markdown is a different pipeline; use `/layout-parsing`.
- **Some parameters do not apply to `/layout-parsing`** — detection longest side and minimum recognition score are
  decided by the server; use what your service provides.
- **More areas cost more time** — each adds its own capture and OCR request; check only the areas needed.

## Troubleshooting

| Symptom | What to do |
|---|---|
| "OCR service unavailable" | Confirm that the service is running and that `http://127.0.0.1:23353/health` returns `Healthy` |
| Unauthorized (HTTP 401) | The token is wrong or malformed; copy it again with no leading or trailing whitespace |
| HTTP 400 from the service | The endpoint does not support a capability in the request; the log has the server hint and supportedFlags |
| Request timed out | The service is busy or the image is too large; raise the timeout, crop the area, or use JPEG |
| Built-in mode announces 906 | rapidocr-nvda is missing, not enabled in NVDA, or disabled in its own settings; install/enable it and restart NVDA, or switch the OCR method to External PaddleOCR |
| Built-in mode announces 907 | Import or select usable detection/recognition models in Settings → RapidOCR; check their verification state |
| Built-in status says "Not detected." | NVDA did not load rapidocr-nvda, or its version is below the requirement (NVDA 2026.3+); **Advanced...** is disabled in that state |
| Built-in status says "RapidOCR is disabled in its settings." | Enable the service in Settings → RapidOCR and press **Refresh status** |
| Built-in status says "Not ready: no usable detection or recognition model." | Import or select detection/recognition models in Settings → RapidOCR, then press **Refresh status** |
| Built-in status says "Unable to read the RapidOCR status." | Press **Refresh status** to retry; if it persists, check the NVDA log (rapidocr-nvda's status call raised an error or returned nothing) |
| Built-in recognition is slow / very slow the first time | Advanced parameter changes rebuild the engine and load models (it caches at most 2 instances); wait and retry, or raise the request timeout (default 15 s) |
| Built-in advanced parameters have no effect | Confirm the value is not `-1`/"Follow official" (those are not sent); parameters locked by RapidOCR win; models and language can only be changed in Settings → RapidOCR |
| Nothing is spoken | Verify that at least one area is **checked**; check that the "Default text similarity threshold" is not **too low** (lower is stricter; 0 speaks almost nothing); confirm that the crop keeps the subtitles |
| One area is never spoken | Check the area's de-duplication strategy: under Classic, a change too similar to the last spoken text is skipped (digit/template changes are common — raise that area's threshold); "Read once when stable"/"Read as it grows" wait for stable text or punctuation; with queued speech off only the last changed area is spoken per cycle. For details, set the NVDA log level to debug; the add-on logs the effective threshold and the decision per area |
| Settings do not follow configuration profiles | Expected from 3.3.8 on NVDA 2026.3+: the add-on stores settings in the base configuration; older versions still follow profiles |
| Only one area is read | With queued speech off, each cycle speaks only the last changed area; turn queued speech on |
| Gesture does nothing | Almost always the gesture conflict described above |
| The add-on asks for the screen curtain to be disabled | NVDA limitation: turn off the screen curtain before using OCR |

## Version

Current version 3.3.9; full changes are in [CHANGELOG.md](https://github.com/xiaoshunxing/LION-modified/blob/main/CHANGELOG.md).

## Licence and credits

- Original LION: Stefan Moisei, Cary-rowen, anmi2004, hwf1324 — https://github.com/anmi2004/LION
- This add-on: **xiaoshunxing** — external PaddleOCR service integration, multi-area OCR, per-area de-duplication, queued speech, settings panel, regex-filter fix, packaging cleanup, OCR method and accessibility rebuild.
- Built-in RapidOCR mode uses the separate open-source **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)** add-on (service API v1; see its project for authors). It is not bundled with this add-on; LION only calls its public service API.
- Licence: GNU GPL v2 or later, the same as the original.
- Feature design and interface come from the original authors; the changes in this fork are the recognition backends, the area model, de-duplication and speech scheduling.

[![powered by dsh](../dsh-badge.png)](https://github.com/deepseek-ai/deepseek-harness)
