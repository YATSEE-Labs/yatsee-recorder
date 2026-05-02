# yatsee-recorder

`yatsee-recorder` is a small cross-platform desktop utility for recording audio to disk.

It is an optional companion tool for YATSEE. It does not do transcription, diarization, indexing, summarization, or search. It records audio and writes a FLAC file.

## Scope

This project is intentionally narrow.

It does:
- audio input device selection
- folder selection
- live recording
- direct-to-disk file writing
- FLAC output

It does not do:
- speech-to-text
- speaker identification
- audio analysis
- streaming
- cloud sync
- YATSEE pipeline execution

## Purpose

The point of this tool is to produce a simple audio artifact that can be used later by YATSEE or any other downstream workflow.

It is not required for YATSEE. It is just one possible way to capture input audio.

## Features

- cross-platform GUI
- selectable audio input device
- selectable output directory
- real-time timer
- direct-to-disk recording
- lossless FLAC output
- low overhead
- minimal operational complexity

## Output

The recorder writes `.flac` files.

Typical filename format:

```text
Meeting_YYYY-MM-DD_HH-MM-SS.flac
```

## Requirements

- Windows, macOS, or Linux
- Python 3.10+
- a working audio input device

Python dependencies:
- `customtkinter`
- `sounddevice`
- `soundfile`
- `numpy`

## Installation

Clone the repository:

```bash
git clone https://github.com/YATSEE-Labs/yatsee-recorder.git
cd yatsee-recorder
```

Create a virtual environment.

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Windows

```bash
python -m venv .venv
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run the recorder:

```bash
python yatsee_sound_recorder.py
```

Basic use:

1. Select an input device
2. Select an output folder
3. Press `REC`
4. Press `STOP` when finished

## Platform notes

### Windows

For best results:
- make sure desktop apps have microphone access
- prefer a `WASAPI` input device entry when available
- disable exclusive mode on the microphone if recording fails

### Linux

If recordings contain hiss or excessive noise, check OS-level microphone gain or mic boost settings.

### macOS

Make sure microphone permission is granted to the terminal or packaged application used to launch the recorder.

## Packaging

To build a standalone executable with PyInstaller:

```bash
pip install pyinstaller
pyinstaller --noconsole --onefile yatsee_sound_recorder.py
```

## Relationship to YATSEE

`yatsee-recorder` is separate from the main YATSEE pipeline.

YATSEE can ingest audio from many sources, including:
- livestream downloads
- external field recordings
- phone recordings
- archival media
- other recorder applications
- `yatsee-recorder`

This tool exists as a simple compatible source of input audio. Nothing more.

## License

Licensed under the GNU Affero General Public License v3.0.

See `LICENSE`.
