# yatsee-recorder

`yatsee-recorder` is a small cross-platform desktop app for recording audio to disk.

It is an optional companion tool for YATSEE. It does not transcribe, diarize, index, summarize, stream, sync, or search audio. It selects an input device, records audio, and writes a lossless FLAC file.

## Scope

This project is intentionally narrow.

It does:

* select an audio input device
* select an output folder
* record audio through a simple GUI
* write audio directly to disk
* produce lossless FLAC output

It does not do:

* speech-to-text
* speaker identification
* audio analysis
* livestream capture
* cloud sync
* YATSEE pipeline execution

## Purpose

The purpose of `yatsee-recorder` is to produce a clean audio artifact for later use by YATSEE or another downstream workflow.

YATSEE can ingest audio from many sources. This recorder is only one possible capture path.

## Features

* cross-platform desktop GUI
* selectable audio input device
* selectable output directory
* live recording timer
* direct-to-disk recording
* lossless FLAC output
* low operational complexity

## Output

Recordings are written as `.flac` files.

Typical filename format:

```text
Meeting_YYYY-MM-DD_HH-MM-SS.flac
```

## Requirements

* Windows, macOS, or Linux
* Python 3.10+
* working audio input device

Runtime dependencies are managed through `pyproject.toml`.

## Installation

Clone the repository:

```bash
git clone https://github.com/YATSEE-Labs/yatsee-recorder.git
cd yatsee-recorder
```

Create a virtual environment.

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Install the app:

```bash
pip install .
```

For development:

```bash
pip install -e .
```

## Usage

Run the recorder:

```bash
yatsee-recorder
```

Or run the module directly:

```bash
python yatsee_sound_recorder.py
```

Basic workflow:

1. Select an input device.
2. Select an output folder.
3. Press `REC`.
4. Press `STOP` when finished.

## Platform notes

### Windows

For best results:

* make sure desktop apps have microphone access
* prefer a `WASAPI` input device when available
* disable microphone exclusive mode if recording fails
* check vendor mic software for auto-leveling or gain controls

### Linux

If recordings contain hiss or excessive noise, check OS-level microphone gain or mic boost settings.

For some distributions, PortAudio or system audio development packages may be required before installing Python audio dependencies.

### macOS

Make sure microphone permission is granted to the terminal or packaged application used to launch the recorder.

## Packaging

Install the optional executable build dependencies:

```bash
pip install ".[exe]"
```

Build a standalone executable with PyInstaller:

```bash
pyinstaller --noconsole --onefile yatsee_sound_recorder.py
```

## Relationship to YATSEE

`yatsee-recorder` is separate from the main YATSEE pipeline.

YATSEE can ingest audio from many sources, including:

* livestream downloads
* external field recordings
* phone recordings
* archival media
* other recorder applications
* `yatsee-recorder`

This tool exists as a simple compatible source of input audio. Nothing more.

## License

Licensed under the Apache License, Version 2.0.

See `LICENSE`.
