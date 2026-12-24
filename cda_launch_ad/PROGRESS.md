# CDA ad: 3D pipeline progress (resumable)

| Shot | Ad frames | Script | Output | Status |
|---|---|---|---|---|
| 1 logo spin | 0-35 | anim/shot01_logo_spin.py | anim/shot01/ (540x960 RGBA) | DONE (24 samples), wired into build_ad.py s1 |
| 3 desk drop | 84-119 | anim/shot03_desk_drop.py | anim/shot03/ (540x960) | DONE, wired into s3 |
| 2, 4-16 | | | | 2D version still in build_ad.py |

Resume: run each shot script again; existing frames are skipped.
Build: python build_ad.py -> python mix_sfx.py -> remux audio (see README).
Blender needs LD_LIBRARY_PATH=/home/user/.localstubs.
