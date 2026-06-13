#!/usr/bin/env python3

# Copyright (C) 2026 Alias454
# Licensed under the Apache License, Version 2.0. See LICENSE file for details.
"""
YATSEE Sound Recorder

A cross-platform GUI utility for real-time audio capture of civic meetings.
Designed for the YATSEE pipeline, it produces high-fidelity FLAC files
while ensuring no audio data is lost during the recording process.

SYSTEM REQUIREMENTS:
- Windows 10/11, macOS, or Linux.
- Python 3.10+ with libraries: customtkinter, sounddevice, soundfile, numpy.

OS-LEVEL MIC BOOST (Hiss Reduction):
A constant background "hiss" or white noise is typically caused by analog gain
multiplication at the OS level. For clean recordings, ensure "Mic Boost" or
"Input Boost" is set to 0.0 dB in your system settings (e.g., 'alsamixer' on
Linux or 'Sound Control Panel' on Windows). This script defaults to 24-bit
(PCM_24) recording to provide superior digital headroom, allowing for clean
amplification later in the pipeline without introducing digital hiss.

WINDOWS-SPECIFIC HARDWARE NOTES (e.g., Shure MV7/USB Mics):
1. Privacy Settings: Ensure 'Allow desktop apps to access your microphone'
   is enabled in Windows Settings > Privacy > Microphone.
2. Host API (WASAPI): For best stability on Windows, select the input device
   entry ending in '(WASAPI)' from the dropdown menu.
3. Exclusive Mode: If recording fails to start, disable 'Allow applications
   to take exclusive control of this device' in the Advanced tab of your
   Microphone Properties in the Windows Sound Control Panel.
4. Auto-Leveling: If using Shure MOTIV software, enabling 'Auto-Level' is
   recommended to handle varying speaker distances in council chambers.

PRODUCTION DEPLOYMENT:
To bundle this script as a standalone Windows executable (.exe):
    pip install pyinstaller
    pyinstaller --noconsole --onefile yatsee_sound_recorder.py

FEATURES:
- Threaded Queue: Captures audio at OS priority to prevent gaps.
- Real-time Disk Write: Streams directly to disk; data is safer even if the
  application exits unexpectedly.
- Custom Browser: Modern, dark-mode folder picker that bypasses legacy OS dialogs.
- FLAC Encoding: Lossless quality at ~50% the file size of WAV.
"""

import os
import platform
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime

import customtkinter as ctk
import sounddevice as sd
import soundfile as sf

# --- GUI Setup ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# Bound the queue so runaway producer behavior does not grow memory forever.
MAX_AUDIO_QUEUE_FRAMES = 256


def safe_open_folder(path: str) -> None:
    """
    Open a folder with minimal shell exposure.

    :param path: Folder path to open.
    :return: None
    """
    if not os.path.isdir(path):
        return

    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", path], check=False)
    else:
        subprocess.run(["xdg-open", path], check=False)


class CustomFolderPicker(ctk.CTkToplevel):
    """
    Simple custom folder picker with basic navigation.

    :param parent: Parent window.
    :param start_path: Initial directory path.
    :param callback: Function called with the selected path.
    """

    def __init__(self, parent, start_path: str, callback):
        super().__init__(parent)
        self.callback = callback

        if not start_path or not os.path.exists(start_path):
            start_path = os.path.expanduser("~")

        self.current_path = os.path.abspath(start_path)

        self.title("Select Save Location")
        self.geometry("600x400")
        self.attributes("-topmost", True)
        self.transient(parent)

        # Wait until the window is viewable before grabbing focus. This avoids
        # grab timing issues on some Linux window managers.
        self.after(100, self.grab_set_safe)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        self.lbl_path = ctk.CTkLabel(
            self.header_frame,
            text=self.truncate(self.current_path),
            font=("Roboto", 14, "bold"),
        )
        self.lbl_path.pack(side="left", padx=5)

        self.nav_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.nav_frame.grid(row=1, column=0, padx=10, pady=(0, 5), sticky="ew")

        self.btn_up = ctk.CTkButton(self.nav_frame, text="⬆ Up", width=60, command=self.go_up)
        self.btn_up.pack(side="left", padx=5)

        drives = self.get_drives()
        self.drives_menu = ctk.CTkOptionMenu(
            self.nav_frame,
            values=drives,
            command=self.change_drive,
            width=100,
        )
        self.drives_menu.pack(side="left", padx=5)

        if platform.system() == "Windows" and len(self.current_path) >= 3:
            self.drives_menu.set(self.current_path[:3].upper())
        else:
            self.drives_menu.set("/")

        self.btn_select = ctk.CTkButton(
            self.nav_frame,
            text="Select This Folder",
            hover_color="#26ad72",
            command=self.confirm_selection,
        )
        self.btn_select.pack(side="right", padx=5)

        self.scroll_frame = ctk.CTkScrollableFrame(self, label_text="Folders")
        self.scroll_frame.grid(row=2, column=0, padx=10, pady=10, sticky="nsew")

        self.refresh_list()

    def grab_set_safe(self) -> None:
        """
        Safely acquire modal grab.

        :return: None
        """
        try:
            self.grab_set()
        except Exception:
            pass

    def truncate(self, path: str) -> str:
        """
        Truncate long paths for display.

        :param path: Path string.
        :return: Possibly truncated path.
        """
        return "..." + path[-52:] if len(path) > 55 else path

    def get_drives(self) -> list[str]:
        """
        Return candidate root locations for folder navigation.

        :return: List of drive or mount root paths.
        """
        system = platform.system()
        drives = [os.path.expanduser("~")]

        if system == "Windows":
            try:
                import ctypes
                import string

                bitmask = ctypes.windll.kernel32.GetLogicalDrives()
                for letter in string.ascii_uppercase:
                    if bitmask & 1:
                        drives.append(f"{letter}:\\")
                    bitmask >>= 1
            except Exception:
                drives = ["C:\\"]
        else:
            drives.append("/")
            login_name = None
            try:
                login_name = os.getlogin()
            except Exception:
                login_name = None

            media_candidates = ["/media", "/mnt"]
            if login_name:
                media_candidates.append(f"/media/{login_name}")

            for mount_point in media_candidates:
                if os.path.exists(mount_point):
                    drives.append(mount_point)

        return sorted(set(drives))

    def change_drive(self, drive: str) -> None:
        """
        Change the current directory root.

        :param drive: New root path.
        :return: None
        """
        self.current_path = os.path.abspath(drive)
        self.refresh_list()

    def go_up(self) -> None:
        """
        Navigate to the parent directory.

        :return: None
        """
        parent = os.path.dirname(self.current_path)
        if parent != self.current_path:
            self.current_path = parent
            self.refresh_list()

    def enter_folder(self, folder_name: str) -> None:
        """
        Enter a child directory if it is readable.

        :param folder_name: Child directory name.
        :return: None
        """
        new_path = os.path.join(self.current_path, folder_name)
        if os.path.isdir(new_path) and os.access(new_path, os.R_OK):
            self.current_path = new_path
            self.refresh_list()

    def refresh_list(self) -> None:
        """
        Rebuild the visible folder list for the current path.

        :return: None
        """
        self.lbl_path.configure(text=self.truncate(self.current_path))
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()

        try:
            items = sorted(os.listdir(self.current_path))
            dirs = [
                d
                for d in items
                if os.path.isdir(os.path.join(self.current_path, d)) and not d.startswith(".")
            ]

            if not dirs:
                ctk.CTkLabel(
                    self.scroll_frame,
                    text="(No accessible subfolders)",
                    text_color="gray",
                ).pack(pady=20)

            for directory_name in dirs:
                ctk.CTkButton(
                    self.scroll_frame,
                    text=f"📁 {directory_name}",
                    anchor="w",
                    fg_color="transparent",
                    hover_color=("gray70", "gray30"),
                    command=lambda f=directory_name: self.enter_folder(f),
                ).pack(fill="x", padx=2, pady=1)
        except Exception:
            ctk.CTkLabel(self.scroll_frame, text="Access Denied", text_color="red").pack()

    def confirm_selection(self) -> None:
        """
        Confirm the selected folder and close the picker.

        :return: None
        """
        self.callback(self.current_path)
        self.destroy()


class RecorderApp(ctk.CTk):
    """
    Main recorder application.

    Manages device selection, UI state, and background audio recording.

    :return: None
    """

    def __init__(self):
        super().__init__()

        self.title("YATSEE Meeting Recorder")
        self.geometry("700x320")
        self.resizable(False, False)

        self.is_recording = False
        self.start_time: float | None = None
        self.stop_event = threading.Event()
        self.audio_q: queue.Queue = queue.Queue(maxsize=MAX_AUDIO_QUEUE_FRAMES)
        self.recording_thread: threading.Thread | None = None
        self.device_map: dict[str, int] = {}
        self.selected_device_id: int | None = None
        self.last_output_path: str | None = None
        self.last_error_message: str | None = None
        self.stream_warning_seen = False

        default_dir = os.path.join(os.path.expanduser("~"), "recordings")
        os.makedirs(default_dir, exist_ok=True)
        self.output_dir = os.path.abspath(default_dir)

        self.build_ui()
        self.after(100, self.refresh_devices)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_ui(self) -> None:
        """
        Build the main application UI.

        :return: None
        """
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")

        ctk.CTkLabel(left, text="Configuration", font=("Roboto", 16, "bold")).pack(
            anchor="w", pady=(0, 20)
        )

        ctk.CTkLabel(left, text="Audio Input Source:", text_color="gray").pack(anchor="w")
        self.device_menu = ctk.CTkOptionMenu(
            left,
            dynamic_resizing=False,
            values=["Scanning..."],
            command=self.change_device,
            width=280,
        )
        self.device_menu.pack(anchor="w", pady=(0, 20))

        ctk.CTkLabel(left, text="Save Directory:", text_color="gray").pack(anchor="w")
        path_box = ctk.CTkFrame(left, fg_color="transparent")
        path_box.pack(anchor="w", fill="x")

        self.entry_path = ctk.CTkEntry(path_box, width=200)
        self.entry_path.insert(0, self.output_dir)
        self.entry_path.configure(state="disabled")
        self.entry_path.pack(side="left", padx=(0, 10))

        self.btn_browse = ctk.CTkButton(path_box, text="Browse", width=60, command=self.open_custom_picker)
        self.btn_browse.pack(side="left")

        self.btn_open_folder = ctk.CTkButton(
            left,
            text="📂 Open Folder",
            fg_color="transparent",
            border_width=1,
            width=280,
            command=self.open_output_folder,
        )
        self.btn_open_folder.pack(side="bottom", pady=(20, 0))

        right = ctk.CTkFrame(self, fg_color=("gray85", "gray17"))
        right.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")

        self.timer_label = ctk.CTkLabel(
            right,
            text="00:00:00",
            font=("Roboto Medium", 54),
            text_color="gray",
        )
        self.timer_label.pack(pady=(20, 10))

        self.btn_record = ctk.CTkButton(
            right,
            text="REC",
            font=("Roboto", 24, "bold"),
            fg_color="#2CC985",
            hover_color="#26ad72",
            height=120,
            width=120,
            corner_radius=60,
            command=self.toggle_recording,
        )
        self.btn_record.pack(pady=10)

        self.status_label = ctk.CTkLabel(right, text="System Ready", font=("Roboto", 14))
        self.status_label.pack()

    def open_custom_picker(self) -> None:
        """
        Open the custom folder picker.

        :return: None
        """
        CustomFolderPicker(self, self.output_dir, self.set_new_path)

    def set_new_path(self, path: str) -> None:
        """
        Set the output path selected by the user.

        :param path: New output directory path.
        :return: None
        """
        self.output_dir = os.path.abspath(path)
        self.entry_path.configure(state="normal")
        self.entry_path.delete(0, "end")
        self.entry_path.insert(0, self.output_dir)
        self.entry_path.configure(state="disabled")

    def refresh_devices(self) -> None:
        """
        Scan and populate available audio input devices.

        :return: None
        """
        try:
            devices = sd.query_devices()
        except Exception as exc:
            self.status_label.configure(text=f"Audio Error: {exc}", text_color="red")
            return

        self.device_map.clear()
        menu_values: list[str] = []
        default_id = sd.default.device[0] if sd.default.device else None
        default_name = None

        for i, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) > 0:
                name_clean = dev["name"].replace("\n", " ").strip()
                display = f"{name_clean} ({i})"
                self.device_map[display] = i
                menu_values.append(display)
                if i == default_id:
                    default_name = display

        if menu_values:
            self.device_menu.configure(values=menu_values)
            chosen = default_name if default_name else menu_values[0]
            self.device_menu.set(chosen)
            self.selected_device_id = self.device_map[chosen]
        else:
            self.device_menu.configure(values=["No input devices found"])
            self.device_menu.set("No input devices found")
            self.selected_device_id = None
            self.status_label.configure(text="No audio input devices found", text_color="orange")

    def change_device(self, choice: str) -> None:
        """
        Change the selected input device.

        :param choice: Selected display string from the menu.
        :return: None
        """
        self.selected_device_id = self.device_map.get(choice)

    def toggle_recording(self) -> None:
        """
        Toggle between start and stop recording states.

        :return: None
        """
        if not self.is_recording:
            self.start_recording()
        else:
            self.stop_recording()

    def start_recording(self) -> None:
        """
        Start audio recording if a device is selected.

        :return: None
        """
        if self.selected_device_id is None:
            self.status_label.configure(text="No input device selected", text_color="orange")
            return

        self.last_output_path = None
        self.last_error_message = None
        self.stream_warning_seen = False

        # Replace the queue each run so stale data cannot leak across sessions.
        self.audio_q = queue.Queue(maxsize=MAX_AUDIO_QUEUE_FRAMES)

        self.is_recording = True
        self.stop_event.clear()
        self.start_time = time.time()

        self.btn_record.configure(text="STOP", fg_color="#C92C2C", hover_color="#ad2626")
        self.timer_label.configure(text_color="#C92C2C")
        self.status_label.configure(text="● Recording Active", text_color="#C92C2C")

        # Disable settings during recording to avoid mid-stream configuration changes.
        self.device_menu.configure(state="disabled")
        self.btn_browse.configure(state="disabled")
        self.btn_open_folder.configure(state="disabled")

        self.recording_thread = threading.Thread(target=self.record_audio, daemon=False)
        self.recording_thread.start()
        self.update_timer()

    def stop_recording(self) -> None:
        """
        Signal the recorder thread to stop and finalize output.

        :return: None
        """
        if not self.is_recording:
            return

        self.stop_event.set()
        self.status_label.configure(text="Saving...", text_color="orange")

    def update_timer(self) -> None:
        """
        Update the on-screen elapsed time while recording.

        :return: None
        """
        if self.is_recording and self.start_time is not None:
            elapsed = int(time.time() - self.start_time)
            minutes, seconds = divmod(elapsed, 60)
            hours, minutes = divmod(minutes, 60)
            self.timer_label.configure(text=f"{hours:02d}:{minutes:02d}:{seconds:02d}")
            self.after(1000, self.update_timer)

    def finalize_success(self, filepath: str) -> None:
        """
        Restore the idle UI state after a successful recording.

        :param filepath: Saved output path.
        :return: None
        """
        self._restore_idle_ui()

        if self.stream_warning_seen:
            self.status_label.configure(
                text=f"Saved with stream warnings: {os.path.basename(filepath)}",
                text_color="orange",
            )
        else:
            self.status_label.configure(
                text=f"File saved: {os.path.basename(filepath)}",
                text_color="#2CC985",
            )

    def finalize_error(self, message: str) -> None:
        """
        Restore the idle UI state after a failed recording.

        :param message: Error message to show.
        :return: None
        """
        self._restore_idle_ui()
        self.status_label.configure(text=f"Recording failed: {message}", text_color="red")

    def _restore_idle_ui(self) -> None:
        """
        Restore controls to the idle state.

        :return: None
        """
        self.is_recording = False
        self.btn_record.configure(text="REC", fg_color="#2CC985", hover_color="#26ad72")
        self.timer_label.configure(text_color="gray")
        self.device_menu.configure(state="normal")
        self.btn_browse.configure(state="normal")
        self.btn_open_folder.configure(state="normal")
        self.recording_thread = None

    def record_audio(self) -> None:
        """
        Background recording worker.

        Captures audio from the selected device, writes directly to a FLAC file,
        drains the queue on stop, and reports success or failure back to the UI.

        :return: None
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filepath = os.path.join(self.output_dir, f"Meeting_{timestamp}.flac")

        def cb(indata, frames, callback_time, status) -> None:
            """
            Audio stream callback.

            We copy the input buffer immediately because the callback owns the
            original memory only for the duration of the callback.

            :param indata: Incoming audio buffer.
            :param frames: Frame count for the callback.
            :param callback_time: PortAudio time info.
            :param status: PortAudio callback status flags.
            :return: None
            """
            del frames, callback_time

            if status:
                self.stream_warning_seen = True
                print(f"Stream status warning: {status}", file=sys.stderr)

            try:
                self.audio_q.put_nowait(indata.copy())
            except queue.Full:
                self.stream_warning_seen = True
                # Failing loudly is better than silently growing memory forever
                # or pretending the recording is clean when it is not.
                raise sd.CallbackAbort("Audio buffer queue overflow")

        try:
            info = sd.query_devices(self.selected_device_id, "input")
            sample_rate = int(info["default_samplerate"])

            with sf.SoundFile(
                filepath,
                mode="x",
                samplerate=sample_rate,
                channels=1,
                format="FLAC",
                subtype="PCM_24",
            ) as sound_file:
                with sd.InputStream(
                    samplerate=sample_rate,
                    device=self.selected_device_id,
                    channels=1,
                    callback=cb,
                ):
                    while not self.stop_event.is_set():
                        try:
                            data = self.audio_q.get(timeout=0.1)
                            sound_file.write(data)
                        except queue.Empty:
                            continue

                    # Drain any audio already captured before closing the stream.
                    while not self.audio_q.empty():
                        sound_file.write(self.audio_q.get_nowait())

            self.last_output_path = filepath
            self.after(0, lambda: self.finalize_success(filepath))

        except Exception as exc:
            self.last_error_message = str(exc)

            # If file creation started but the session failed, try to remove the
            # partial output so the user does not mistake a broken artifact for
            # a valid recording.
            try:
                if os.path.exists(filepath):
                    os.remove(filepath)
            except Exception:
                pass

            print(f"Error: {exc}", file=sys.stderr)
            self.after(0, lambda: self.finalize_error(str(exc)))

    def open_output_folder(self) -> None:
        """
        Open the configured output folder.

        :return: None
        """
        try:
            safe_open_folder(self.output_dir)
        except Exception:
            pass

    def on_close(self) -> None:
        """
        Handle window close cleanly.

        If a recording is in progress, request stop and give the worker thread a
        brief chance to finish draining and closing the FLAC cleanly before the
        window is destroyed.

        :return: None
        """
        if self.is_recording:
            self.stop_event.set()

            if self.recording_thread and self.recording_thread.is_alive():
                self.status_label.configure(text="Stopping recording...", text_color="orange")
                self.update_idletasks()
                self.recording_thread.join(timeout=3.0)

        self.destroy()


def main() -> int:
    """
    Run the YATSEE recorder GUI.

    :return: Process exit code.
    """
    app = RecorderApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())