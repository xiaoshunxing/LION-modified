# LION modified lite

This is the lite edition of [LION modified (full edition)](https://github.com/xiaoshunxing/LION-modified/blob/main/src/doc/en/readme.md):
it keeps the single-area, near-original layout of LION and lets you choose between **External PaddleOCR** (the default)
and **Built-in RapidOCR**. It shares the same client as the full edition **3.3.9** (`ocrClient.py`, `builtinParams.py`
and `advancedDialog.py` are copied from the full edition at build time).

## What it does

Press `NVDA+Alt+N` to start or stop. While running it OCRs the configured area every interval and only speaks
text that has changed noticeably. It is meant for subtitles, game dialogue and any text NVDA cannot read directly.

## Differences from the full edition

| | Full edition `LION-modified` | lite `LION-modified-lite` |
|---|---|---|
| OCR method | External PaddleOCR / built-in RapidOCR | Same |
| OCR area | Several areas, checkable and sortable | One area, close to the original |
| De-duplication | Classic / read once when stable / read as it grows / off | Classic similarity |
| Queued speech | Yes | No |
| Settings | Many | Few, close to the original |
| Client | Same: models/endpoints, model list, PaddleOCR-VL text extraction, built-in RapidOCR advanced parameters | Same |

Both add-ons can be installed **at the same time** (different IDs, package names and config sections) and their
settings are independent. They share the default gesture `NVDA+Alt+N`, so rebind one of them.

## OCR method

The first named group in the settings panel, **OCR method**, chooses the OCR backend; exactly one is active.
The drop-down inside is labelled **Method:**.

| Option | Behaviour | Requirements |
|---|---|---|
| **External PaddleOCR** (default) | Connects to a separately running PaddleOCR HTTP service; identical to the previous release | NVDA 2026.1+; you run the service |
| **Built-in RapidOCR** | Calls the rapidocr-nvda add-on inside the NVDA process (service API v1); **fully offline**, no network and no external service | NVDA **2026.3+**; **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)** installed and enabled (open-source project, currently 0.5.0) |

- The panel has five named groups: **OCR method / Current backend / OCR engine parameters / OCR area /
  Speech and filters**. The "Current backend" group shows only the selected backend: "External PaddleOCR service"
  in external mode or "Built-in RapidOCR" in built-in mode; the other group is hidden entirely and the layout
  re-tightens, so **no blank space** is left (it is not merely disabled).
- The two modes **never fall back automatically**: a built-in failure only announces 906/907. Switch back to
  "External PaddleOCR" yourself when you need the external service.
- A switch takes effect as soon as the settings are saved; no NVDA restart is needed.
- lite itself still supports NVDA 2026.1 minimum; the built-in mode needs 2026.3+.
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

- **Change the models and language in Settings → RapidOCR.** LION never writes rapidocr-nvda's configuration and does
  not choose a model per call (in RapidOCR's official usage the model and language are constructor parameters, not
  per-call parameters).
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
  PaddleOCR service or built-in RapidOCR, only one shown) / OCR engine parameters / OCR area / Speech and filters" —
  and NVDA announces the group names; **switching the OCR method shows only the active backend group and hides the
  other one entirely with a re-tightened layout** (not merely disabled, and no blank space is left).
- **Preceding labels**: every input control has a static text label before it, so tabbing reads "label + control type"
  instead of just "edit box".
- **Tabs**: the advanced-parameter dialog uses four tabs; tab names are readable and tab order follows the visual order.
- **Standard dialog buttons**: standard OK/Cancel; **Esc closes and Enter confirms**; the initial focus is the first
  meaningful control.
- **No composite controls**: `wx.SpinCtrlDouble` and `wx.DirPickerCtrl` (whose internal HWND breaks label association)
  are no longer used, and `SetName()` is not used as a label; decimal parameters are text fields validated on save.
- **Mnemonics**: labels carry a shortcut letter (for example "Method:" and "Announce errors once"); the Chinese
  translation shows the letter in brackets, so NVDA reads the letter instead of "Alt+character".
- These rules are guarded by the accessibility static checks run with the full test suite before a release.

## Before use: prepare the external OCR service (External PaddleOCR only)

The default **External PaddleOCR** method needs a PaddleOCR HTTP service. We recommend running it locally: lower
latency and the token stays on your machine. The examples below use `http://127.0.0.1:23353`; replace the address,
endpoint and token with your own deployment.

Open NVDA menu → Preferences → Settings → **LION modified lite** and fill in:

- **OCR service URL**: example `http://127.0.0.1:23353`, base address only.
- **Model / endpoint**: common examples are `/ocr`, `/ocr-acc` and `/layout-parsing`; use what your service provides.
- **Service token**: obtain it from your service.

The **Test / get models** button performs a health check, reads the model list, verifies the token and runs a
fast-endpoint recognition test in one go.

## Settings

The settings panel is organised into five named groups: **OCR method / Current backend / OCR engine parameters /
OCR area / Speech and filters**. "Current backend" shows only the group of the active OCR method: "External PaddleOCR
service" in external mode or "Built-in RapidOCR" in built-in mode.

### OCR method (choose one)

The drop-down is labelled **Method:**.

- **External PaddleOCR** (default) — uses the external OCR service; identical to the previous release.
- **Built-in RapidOCR** — calls rapidocr-nvda inside NVDA, fully offline; shows the models and readiness read-only,
  can **Refresh status**, and **Advanced...** adjusts the 19 caller parameters.

### Current backend

- **External PaddleOCR service** — see below.
- **Built-in RapidOCR** — see "Built-in RapidOCR" above.

### External PaddleOCR service

1. **OCR service URL** — base address only, for example `http://127.0.0.1:23353`.
2. **Model / endpoint** — `/ocr` initially; `/ocr-acc`, `/layout-parsing`, another path or a full URL also work.
3. **Service token** — empty sends no authorization header.
4. **Image format** — `JPEG` (default) or `PNG`.
5. **Return visualisation image (slow)** — off by default.
6. **Test / get models** — health, model list, token check and a fast-endpoint recognition test in one click.
   The result area below the button starts as "Not tested yet." and the result is shown directly below the button
   (and spoken).

### OCR engine parameters

1. **Minimum score (%)** — initial value 0; the built-in mode passes it to RapidOCR as `textScore`.
2. **Detection longest side (0 = default)** — 0 uses the server configuration (external) or the RapidOCR default (built-in).
3. **Request timeout (ms)** — initial value 15000; in built-in mode it is the maximum wait for one RapidOCR recognition.

### OCR area

**OCR target** (navigator object / whole screen / current window / current control) and
**crop above/below/left/right (%)**; about 70% from above is typical for subtitles.

### Speech and filters

1. **OCR interval (ms)** — initial value 1000.
2. **Text similarity threshold (%)** — initial value 50; text is spoken only when similarity with the previous result is below it.
3. **Regular expression filters** — one regex per line; matches are removed from the result.
4. **Announce errors once** — on by default; a failure is announced once and then only logged.

## Configuration profiles

Starting with NVDA 2026.3, the add-on's settings are always stored in the **base configuration** and no longer
follow configuration profiles; activating a profile no longer saves this add-on's settings into it. The first
start after upgrading registers the config section as base-only — **restart NVDA once more** for it to take
full effect.

NVDA 2026.1/2026.2 has no such mechanism, so settings there are still written to the active profile. We therefore
recommend changing this add-on's settings in the **base configuration**. If your settings appear to be back at
their defaults after upgrading, check whether they were saved in a profile (switch to that profile, then re-enter
the values you need in the base configuration).

## Versioning

The major version follows upstream **3.3** (original LION 3.3.0); releases use **3.3.N** and this release is
**3.3.9**. Packages are distributed through GitHub Releases.

## Licence and credits

- Based on [LION](https://github.com/anmi2004/LION) by Stefan Moisei, Cary-rowen, anmi2004 and hwf1324.
- Distributed under the **GNU General Public License v2 or later** (GPL-2.0-or-later); the full text is in `COPYING.txt` in the bundle or repository.
- Original authorship is fully preserved; lite edition and UI wording by xiaoshunxing.
- Built-in RapidOCR mode uses the separate open-source **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)** add-on (service API v1; see its project for authors).
  It is not bundled with this add-on; LION only calls its public service API.
- This add-on is based on LION; we are not affiliated with NV Access or the original authors.

[![powered by dsh](../dsh-badge.png)](https://github.com/deepseek-ai/deepseek-harness)
