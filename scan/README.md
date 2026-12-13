# The scan harnesses

Three harnesses that found the twenty-six defects fixed on 7 December 2026, plus the
line counter used on finale day. Run them from this folder with the app serving on
`127.0.0.1:8080`.

| File | What it does |
|---|---|
| `voicelab.py` | Replaces the browser speech engine with one that misbehaves the way real engines do — ending sessions by itself, restating whole sentences, never finalising interim results, throwing `no-speech`, `network` and `not-allowed`. Thirteen scenarios. Writes `voicelab.json`. |
| `interact.py` | Uses the app the way a person in a hurry does: triple-taps Send, presses Enter twice, switches language and business mid-session, opens and closes every sheet, presses the phone's back button, pulls the network out and puts it back. Thirteen cases. Writes `interact.json`. |
| `uxaudit.py` | Crawls every screen across business types and languages, measuring overflow, tap-target size, contrast, offscreen elements, overlap and untranslated keys. Writes `ux.json`. |
| `verify.py` | Targeted element inspection plus screenshots, for checking a specific fix by eye. |
| `offscript.py` | What a mentor types when nobody is watching: fragments, numbers alone, nonsense, emoji, other scripts, injection attempts, 300-character strings — 63 sentences into three shops plus every new read endpoint with bad parameters. Passes when BOS never crashes. Writes `offscript.json`. |
| `count.sh` | What was written since a given ref, by file. Used on finale day against the `finale-start` tag. |

## Running them

    docker compose up -d
    cd scan
    pip install playwright && python3 -m playwright install chromium     # once
    python3 voicelab.py      # 13 scenarios
    python3 interact.py      # 13 cases
    python3 uxaudit.py       # writes ux.json
    python3 offscript.py     # 250 off-script inputs; needs no browser

Results are written next to each script. To use an installed Chrome instead of Playwright's
own browser, set `BOS_CHROME` to its path, e.g. `BOS_CHROME=/usr/bin/google-chrome`.

`uxaudit.py` cannot composite semi-transparent backgrounds, so it reports false contrast
failures on elements whose background is an `rgba()` colour. Check those against a real
screenshot before changing anything.
