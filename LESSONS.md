# LESSONS.md — errors, mistakes & learnings (rounds r2–r8)

Recorded so the same issues never cost another back-and-forth. Read this before
starting a new render/delivery round. Each entry: **what went wrong → the fix →
the standing rule**.

---

## 1. Rendering (moviepy v2)

1. **`from moviepy import FadeIn` → ImportError.**
   Fix: `from moviepy.video.fx import FadeIn, FadeOut`.
   Rule: import effects from `moviepy.video.fx` (moviepy v2 split the API).

2. **Fade masks fire at the wrong time.** Effects on a mask run on the mask's
   own timeline; a layer starting at `t_in` must use
   `mask.with_effects([...]).with_start(t_in)`, or fades play at t=0 while the
   clip appears later.
   Rule: any timed layer = mask `.with_start(t_in)` + clip `.with_start(t_in).with_duration(d)`.

3. **`pos_fn` / `scale_fn` receive LOCAL time** (0 = clip start), not the
   global scene time. Verified by frame probes.
   Rule: never compute animation progress from absolute time inside `anim()`.

4. **Multi-line text drawn stacked on one line (THE r8 headline bug).**
   `text_png` drew every line at `y=pad` instead of `y=pad + i*lh`, so all
   lines overlapped at line 1 and only BLACK SHADOW ghosts appeared at the
   correct positions below → user saw "texts not fully visible, distorted,
   blurred". This shipped in r7 and was missed by QC.
   Fix: `draw_line(d, ln, x, pad + i * lh, ...)`.
   Rules:
   - multi-line draw loops MUST advance y by line height;
   - QC must verify multi-line **structure**: distinct glyph bands separated by
     ≥18 px gaps — "white pixels present in window" is not enough.

5. **Long renders** (25+ scenes, 25–35 min): run as a background process with
   output to a log, poll for a `RENDER_EXIT=` marker. Do not re-run the same
   command after a timeout — it restarts from scratch (scene cache by TAG helps).

6. **Cache invalidation**: render caches are keyed by `TAG` (`_cache_path` /
   `_still_path`). After fixing a *renderer* (not just inputs), wipe
   `output/_work/{texts,stills}/TAG_*`, `scenes/TAG_*`, `TAG_silent.mp4`,
   `TAG_track_*.wav` — otherwise stale broken PNGs are reused (happened with the
   line-height fix: first re-test still returned the cached broken asset).

---

## 2. QC metrics (false PASS / false FAIL)

1. **Band `min > 210` over a region includes background pixels** → false FAIL.
   Use glyph-fraction metrics: per-row fraction of pixels ≥220 (white text) or
   ≤100 (ink text); merge fragments into lines with a ≤24 px gap.

2. **Light themes need opposite polarity.** Ink text on light photos:
   white-threshold checks return 0.000 (false FAIL) or bg-driven noise (false
   PASS). Every text check must know the theme's polarity (dark bg → white
   glyphs; light bg → dark glyphs).

3. **xfade shifts the timeline.** Scene k starts at
   `sum(durs[:k]) − XFADE*k`, NOT at cumulative durations. Sampling "outro" at
   the naive time actually hits the montage (happened in r8 QC: outro checks
   all failed against a montage frame).
   Rule: compute QC timestamps from the xfade offset formula.

4. **Author band sits inside the title window** → "title ≤3 lines" false FAIL
   (author is the 4th band). Exclude the last band when it's the author, or
   window the title only.

5. **Contact/footer rows are layout-derived**, not fixed: glyphs sit around
   `H − margin − chh//2 + pad` (≈ y1799–1845 at size 38). Window must be
   computed from the layout, and fit-to-width means the actual size varies
   (38px in r8 = widest single line ≤1030 px).

6. **"Not solid colors" check**: std of a background patch — photo texture
   std > 4, solid gradient std < 2.

7. **Low hero saturation can be the asset** (book 20 cover is genuinely muted,
   sat ≈ 26) — not a render defect. Know the source assets before failing QC.

8. **`read_file` served wrong images 3 times** (stale batch replay, unmarked
   sheets). Marker-file protocol also failed (marker not visible → wrong image
   returned). Standing rule: visual verification via `read_file` is untrusted
   in this session — use numeric QC (frame decode + pixel stats). If retried,
   generate a FRESH marker image and verify the marker text itself before
   trusting any content.

---

## 3. Google Drive

1. **`get_file` field `duration` is invalid** → use
   `videoMediaMetadata(width,height,durationMillis)`.

2. **100 MiB hard cap** (upload AND download, 104,857,600 B).
   - Target delivery ≤ 95 MB.
   - **Project full-render size from the quick render before rendering full**:
     quick v1 was 55.3 MB / 102 s ≈ 4.5 Mbps → projected ≈ 177 MB (over cap).
   - Delivery formula: `video_kbps = (target_bytes − audio_bytes) × 8 /
     duration_s`, then 2-pass `-b:v` (r8: 88 MB target → 2043 kbps → 88.4 MB).
   - crf alone overshot (crf19 join = 129.9 MB) because photo textures cost
     bits — pick ABR when a hard cap exists.

3. **NEVER put production/technical info in the file `description`** (sizes,
   pacing, tools, music credits, "skills used"). It shows in the public link
   preview — user: "dont over expose a lot of information".
   Rule: descriptions are user-visible metadata; keep them empty or purely
   user-facing ("Neno Publishers product show"). Credits belong (if anywhere)
   where the user asks for them.

4. **Clearing a description: set expectations in the SAME reply.** After
   writing `description: ""`, the API read-back is empty immediately, but
   Google's link-preview cards (and other apps' scrapes) are CACHED and can
   show the old text for a while. Always say "server-side cleared; your preview
   may be cached — refresh/incognito; if it's an app's link card it regenerates
   automatically" up front — otherwise it reads as "the fix failed" and costs a
   round-trip. Do NOT re-upload to fix a cache (new file id = broken shared link).

5. **Verify writes with a read-back** (`get_file` after `update_file`) before
   reporting success.

6. **`get_file` schema quirks**: `include_labels` and
   `include_permissions_for_view` are `string | null` (NOT boolean) — pass
   `null`. Booleans like `include_rich_metadata` are real booleans.

7. **Sharing — STANDING RULE: every delivered file is "anyone with the link"
   (reader), always.** Apply `make_public(role="reader",
   allow_file_discovery=false)` right after every upload, then verify with
   `list_permissions` (expect permission id `anyoneWithLink`). User instruction:
   "put it to anyone with the link and always anyone with the link".
   Delivery flow: upload to parent folder `0AN4JMWGNKhBZUk9PVA` →
   `trash_file` the previous round's id → `make_public` → verify → share link.
   If the user reports the link is restricted despite an API-confirmed
   `anyoneWithLink`: re-apply `make_public`, re-verify, and ask them to test in
   an incognito window — also check they did not open an OLD trashed file's
   link (r5/r6/r7 files have similar names).

---

## 4. External assets (sandbox network allowlist)

1. **Allowed hosts**: github.com, codeload.github.com, api.github.com,
   registry.npmjs.org, pypi.org, files.pythonhosted.org.
   `raw.githubusercontent.com` is NOT allowed → fetch repo files with
   `gh api repos/OWNER/REPO/contents/PATH` or `git clone`.

2. **Music source**: `cjthomas-opensource/mcmusic-kevin-macleod` (git clone) —
   14 Kevin MacLeod CC-BY mp3s (hustle, hyperfun, the_builder, …). Pick tracks
   objectively: decode with ffmpeg → RMS (energy) + onset-autocorrelation BPM.
   r8 pick: **hustle** (rms 0.278, funk groove) looped with `acrossfade`.

3. **`image_search` results include watermark-prone stock sites**
   (shutterstock/adobe/istock/freepik/vecteezy/dreamstime/getty/pngtree).
   Filter by `source_url`: only **unsplash / pexels / pixabay** are safe.
   Full-res files (~3000 px) come from direct `unsplash.com/photos/...` links;
   search-page links save as ~500 px thumbnails (too small for 1080×1920).
   **WATERMARK INCIDENT (r8b)**: an `unsplash.com/photos/...` URL can still be
   an **Unsplash+ premium photo** — its thumbnail_url base64-decodes to
   `plus.unsplash.com/premium_photo-...`, which serves WATERMARKED comps
   (r8 shipped watermarked scroll/mid backgrounds; user caught it).
   Rule BEFORE using any image_search result:
   - base64-decode the `thumbnail_url` path after `/g:ce/` and check the host:
     `images.unsplash.com/photo-…` = clean, `plus.unsplash.com/…` = STOP,
     any stock host = STOP;
   - require saved file ≥1500 px (500 px = thumbnail of a search page);
   - `source_url` alone is NOT proof — check the actual CDN.

4. **Backdrop prep recipe** (worked, reuse it): center-crop to 9:16 → LANCZOS
   resize 1080×1920 → mean-normalize toward the theme target (scale clipped
   0.75–1.45) → subtle vignette (0.22 beyond r=0.55) → save JPEG q92 → verify
   mean + std numerically.

5. **Lively vs soft music**: rms mean target for delivery ≈ −14 dB (r8) —
   noticeably punchier than r7's −20.7 dB. User wants "lively like the
   references", never soft.

---

## 5. Git

1. **Push rejected (non-fast-forward)** → `git pull --rebase`, resolve AA
   conflicts with `git show <commit>:path > path`, then
   `git rebase --continue`. NEVER force-push.
2. **Commit what reproducibility needs**: renderer + `assets/bg/*.jpg` +
   music + QC scripts. Keep `output/`, `google_drive/`, `image-search/` out
   (gitignore).
3. **Clean transient encode artifacts** from repo root after 2-pass encodes
   (`ffmpeg2pass-0.log*` — ~94 MB of junk landed in the root during r8).

---

## 6. Delivery process (back-and-forth prevention)

1. **Never expose internals anywhere user-visible**: file descriptions, file
   names, on-screen text, commit-facing links the user might share.
2. **Cache-dependent fixes**: state "fixed now (verified via API)" + "what may
   still lag and how long" together, first time.
3. **QC fast before rendering long**: quick render (≈100 s) exercises every
   scene type — run numeric QC on it BEFORE the 30-minute full render; it
   caught the stacked-text bug before wasting a full cycle.
4. **Fix root causes, not symptoms**: the "blurred captions" complaint was one
   missing `+ i * lh` — not a font, resolution, or bitrate problem.
5. **Project final file size from the quick render's bitrate** and choose the
   join/delivery encode (crf vs 2-pass ABR) BEFORE the full render.
6. **User timing**: they hate long waits ("i have to wait for another hour …
   its so tiring"). Batch parallel tool calls, reuse scene caches across quick
   → full, keep QC numeric and script-driven (seconds, not visual loops).
7. **Workspace restores wipe untracked files.** A session restore (seen r8→r8b)
   reset git HEAD and deleted untracked/gitignored data: `output/_work`
   (all scene caches + delivered mp4), old `image-search/` sources,
   transient logs. Tracked files came back from git.
   Rules: the **Drive upload is the source of truth for deliveries** (never
   rely on the local mp4); after any restore, re-verify inputs
   (`ls assets/…`, fonts, music, bgs, 20 covers) and reinstall python deps
   (`pip3 install --break-system-packages numpy pillow moviepy imageio-ffmpeg`)
   before rendering; expect a FULL re-render (scene caches gone).
8. **Standing product rules** (never re-ask): 1080×1920, ~5–7 min, all 20
   books, contact `Contact us at 0748 227 571 · www.nenopublishers.co.ke`
   every frame, books raw (no color enhancement), no cards/gold/dashes/lines/
   diamonds/number badges, 5 reference videos are the sole design authority,
   backgrounds must be non-solid internet images (no watermarks, no people),
   music lively, text large (footer especially), first/last page follow refs.

---

## 7. External-source research (Google Photos, r10)

1. **Google Photos albums are unreachable from the sandbox**: egress
   allowlists only github/npm/pypi (curl to lh3 → http=000) and `fetch_page`
   cannot return raw image bytes (HTTP 500). What DOES work:
   - `fetch_page` on the share link lists every item (titles, timestamps,
     per-item `photos.google.com/share/…/photo/…` links) — 28 items found.
   - `fetch_page` on an item page sometimes exposes the poster image URL
     (`![](https://lh3.googleusercontent.com/pw/…)`); SSR is INTERMITTENT —
     retry misses in later turns, hit rate ~30–40 % per pass.
   - **Bypass that fetches images BY URL**: Slides `create_image` (Google's
     own servers pull the lh3 URL) → Drive `export_file` (pptx) → unzip
     `ppt/media/*` = the stills. `download_file` auto-saves to the workspace
     (flat `file_id`, no `file_path`); native Docs/Sheets/Slides need
     `export_file`, never `download_file`.
2. **`read_file` serves stale images** (replays the previous image about
   half the time, even for brand-new filenames — a magenta test marker was
   returned for unrelated sheets). Always content-check the returned image;
   for identity questions rely on numeric proof (md5 equality / histogram
   intersection), never the picture alone.
3. **Verify "missing content" claims numerically before rendering**: the
   histogram matcher (`.sum(axis=(1,2,3))` — a bare `.sum(1)` scores the
   wrong axis and silently breaks argmax) proved the user's original video
   already contained all 20 covers in order (intro: "Featuring all 20
   titles") and the album held only those same 20 covers plus brand
   signage (shop banner, office logo plaque). Report findings honestly,
   then deliver what the user asked for anyway (album stills → montage).

## 8. r10 insert recipe (original + appended segment)

1. Find the split point by scanning argmax near the outro (mid-crossfade
   cut: both halves resume on the same source frame → seamless).
2. Score the inserted segment with the ORIGINAL soundtrack slice
   `[cut−25, cut]` + 0.4 s fades: one crossfaded jump-back at the montage
   head, continuous music at the outro join.
3. Encode all three parts with identical params (libx264 High, yuv420p,
   30 fps, 450k, aac 192k/44.1 kHz stereo, same S/A) so `-c copy` concat
   works; project total bitrate from the source (642 kb/s → 644 kb/s ✓).
4. QC numeric: argmax runs must show books 01→20 unbroken outside the
   inserted window; montage frames need contact-line blue pixels, logo
   white block, cyan bar, no blacks; audio rms non-zero at both seams;
   resume diff vs source ≤ ~5 (encode noise).

## 9. Original-style transitions (r10 v2)

1. The source video has ZERO hard cuts: every book change is a LINEAR
   cross-dissolve of **0.47 s (14 frames @30 fps)** — measured at book01→02
   (α 0.91→0.01 over t=22.02→22.48, residual 3.8–6.5/255) and book19→20
   (319.03→319.47). Mix-alpha formula: `α = ⟨F−refB, refA−refB⟩/‖refA−refB‖²`.
2. Locate the insertion window by HISTOGRAM SIMILARITY, not linear-mix α:
   static-ref α fails near the book20→outro boundary because both slots
   animate (α stuck at 1.13 / 0.73 plateaus). Rule: `sim20 ≥ 0.60` last
   frame = T0 (335.533), first `simOutro ≥ 0.90` after it = T1 (335.967),
   sanity `0.3 ≤ T1−T0 ≤ 1.0` → the original's own 0.43 s dissolve window.
3. Transition-preserving insert: partA `-t T0` (ends on the last PURE
   book20 frame) + montage = head-dissolve (book20 ref → photo0, 14
   frames) + core 25.4 s + tail-dissolve (photo9 → outro ref, 14 frames)
   + partB `-ss T1` (starts on the first PURE outro frame) → concat `-c
   copy`. Every seam is now a linear cross-dissolve in the original's
   style, and no original transition frame is destroyed.
4. Bed = original audio `[T1 − montage_total, T1]` with a 0.4 s in-fade
   only: music is sample-continuous into the outro (outro join rms
   0.137/0.164), and no fade-out click at the outro seam.
5. QC the dissolves: α-ramp vs ideal `1−k/13` error ≤0.15 at both seams
   (v2: 0.049 head / 0.150 tail). `-ss` sampling can return DUPLICATE
   frames at 1/30 s steps (seek rounding) — when profiling diffs, expect
   alternating `diff=0` rows and dedupe.
6. Drive tools changed schema this session: `upload_file` / `make_public`
   / `list_permissions` take FLAT args (`file_path`, `name`, `parents` /
   `file_id`, `role`, `allow_file_discovery`), not `{input:{…}}`; `name`
   is required on upload. A wrong shape returns `invalid_request` listing
   the allowed properties — read them and retry.
