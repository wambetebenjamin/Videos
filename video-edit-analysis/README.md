# Video editing analysis

Give your assistant a **video link** and ask for an editing breakdown. This folder provides a small analysis tool using [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) for approximate shot changes and fades, and an optional setup for [VideoLLaMA 3](https://github.com/DAMO-NLP-SG/VideoLLaMA3) visual descriptions.

**The models and their weights are not included in this repository.** PySceneDetect is installed as a Python dependency. The optional model downloads separately and requires a compatible NVIDIA GPU, substantial memory and a working connection to Hugging Face. It is not available automatically in every chat or Codespace.

## Send a video for analysis

Send the assistant a Google Drive file link or a direct link to the video. Make sure the connected account can access it. The assistant can inspect footage and the report when the file can be retrieved; the connected Drive download tool currently limits individual files to 100 MiB, so larger files may need to be split or analysed on your own computer. YouTube watch links are not direct video downloads and are not handled by this script.

You can ask:

> Analyse how this video was edited. Describe the shot pacing, apparent transitions, framing, subtitles, colours and overall style. Separate observations from guesses and include timestamps where possible.

## Run the basic analysis yourself

Requires Python 3.10 or newer. Install the dependencies from this folder:

```bash
cd video-edit-analysis
python -m pip install -r requirements.txt
python analyze.py "path/to/video.mp4" --output my-report
```

Or use a **public direct video file URL**, or a Google Drive file link accessible to `gdown`:

```bash
python analyze.py "https://example.com/video.mp4" --output my-report
```

`my-report` must be a new or empty folder. The script saves `report.md`, `report.json` and sampled frames. Direct URL downloads are limited to 2 GiB. Drive downloads are checked after downloading; they may require sharing permissions and may fail for private files or quota restrictions. The script does not upload the video or report anywhere. Inspect your reports before sharing them; the samples can contain sensitive visual material.

To change the number of frames, add for example `--frames 20` (maximum 60). For a new run, choose another output folder. The script only reads a local source; downloaded sources are temporary and removed afterward. Automatically detected cuts and fades should be checked against the video.

## Optional VideoLLaMA 3 visual analysis

This follows the upstream model's CUDA, bfloat16 and FlashAttention example. A compatible NVIDIA GPU is required; CPU, many cloud machines, and some GPUs will not run this setup. First install PyTorch and torchvision matched to your CUDA version, then follow the [upstream installation instructions](https://github.com/DAMO-NLP-SG/VideoLLaMA3#%EF%B8%8F-requirements-and-installation), including a compatible `flash-attn`. Install this folder's additional dependencies:

```bash
python -m pip install -r requirements-ai.txt
python analyze.py "path/to/video.mp4" --output ai-report --ai
```

The default `DAMO-NLP-SG/VideoLLaMA3-2B` weights and associated code are downloaded on first use. The upstream model uses `trust_remote_code=True`, so running `--ai` executes code from that model repository; review and trust it first. An offline or restricted network will not be able to download it. Up to 180 sampled frames are passed to the model; short edits can be missed. If the model fails, the basic report is kept. This GPU path has not been tested in this environment.

## Limitations and licensing

These tools estimate what is visible. They cannot reconstruct the original editing project or reliably identify the exact font, software, or hidden effects. VideoLLaMA 3's example here analyses visual frames only, not music, speech or sound effects. Its descriptions and timestamps can be wrong. Check any result against the video before using it as a production recipe.

PySceneDetect and VideoLLaMA are separate upstream projects; review their current licences and model terms before use, especially for commercial work. The VideoLLaMA repository describes its service as a research preview for noncommercial use. This folder does not redistribute either upstream model weights or source code.
