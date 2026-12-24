# CDA Christmas Launch Ad — build notes

**Deliverable:** `out/CDA_Christmas_Launch_Ad_1080x1920_24fps.mp4`
1080x1920, 24 fps, H.264, 684 frames, 28.5 s, AAC stereo.

## Rebuild
`/home/user/.venv/bin/python build_ad.py` (Pillow + numpy render, imageio-ffmpeg encode).
Shot boundaries are multiples of 12 frames (120 BPM). The script asserts this.

## What is in this version (honest scope)
- Rendered as a 2D motion graphics piece in Python. **No Blender 3D models, Cycles renders, or
  After Effects project were produced.** Blender is not installed here, the sandbox has 2 CPUs,
  and there is no AE. The 3D objects are flat 2D drawings, not modelled GLBs.
- Logo: the CDA badge is cropped from the uploaded poster (`assets/cda_logo_badge_from_poster.png`), not redrawn.
- Copy comes only from the uploaded CDA poster.
- Type: DejaVu Sans Bold and DejaVu Serif (the only fonts installed). The script face is a serif
  stand-in, not a true script.
- Music: generated 120 BPM audio (`out/music.wav`) with kick, clap, hats, marimba, sleigh-style
  bells, pad and riser. Peak -3.9 dBFS, mean -20.4 dB, fade to silence at the end.
- **SFX: added from CC0 internet sources** (user asked for internet sourcing). Snowchip SFX pack
  (github.com/fverconvertman-sudo/snowchip-sfx, CC0): bell_ding, sleigh_bells, land, coin, sparkle,
  ui_click, ui_confirm. Mixed by `mix_sfx.py` on impact frames. Not yet synced: landing thuds for
  falling objects in shot 2 (wreath) and shot 3 (objects) because they don't reach their landing
  positions before the cut. That needs a drop-timing fix.
- No voiceover.

## QC (out/CDA_..mp4)
- Duration 28.50 s, 1080x1920, 24 fps, 684 frames.
- Freeze detection: holds of 0.5–1.0 s at shot 2 (Christmas hold), shot 8 (menu hold), and the
  end-card hold. These are intentional holds on static type.
- Audio: max -3.9 dBFS, no clipping.
- Preview contact sheet: `out/preview_contact_sheet_midshot.jpg`.

## Model / asset sources
- No 3D models were downloaded. Blender (bpy 4.2 wheel) is installed in the venv but cannot load: it needs libXrender, and no system package access is available.
- Reachable CC0 models (Khronos glTF-Sample-Assets, github.com/KhronosGroup/glTF-Sample-Assets) have no laptop, phone, or desk items, so they were not used.
- All objects are procedural 2D drawings made in `build_ad.py`.
- Sources folder: `sources/` holds the downloaded retro-sfx-asset-pack (CC0, not used in mix) and snowchip-sfx (CC0, used).

## Blender setup (added)
- bpy 4.2.0 (cp311 wheel) is installed in /home/user/.venv. It needs system libs that are not installed (libXrender, libGL, libXi, libxkbcommon, libSM, libICE, libXxf86vm, libXfixes).
- Workaround: stub .so files in /home/user/.localstubs, built from generated no-op symbols. Run with `export LD_LIBRARY_PATH=/home/user/.localstubs`. CPU Cycles works; GPU/EEVEE and GUI features are not tested.
- Test render: 540x960, 16 samples, about 10 s on 2 CPUs.
- Models: build_models.py writes assets/models_blender/*.glb. CC0 downloads are in assets/models_cc0/ with SOURCES.md.
- Not done yet: the 3D shots, animation, Cycles PNG sequences, and the After Effects project. The MP4 in this folder is still the 2D version.
