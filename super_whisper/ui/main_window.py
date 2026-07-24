"""Janela principal do Super Whisper.

Duas abas:
- **Gravar**: captura mic + desktop, medidores ao vivo, e transcreve ao finalizar.
- **Transcrever arquivo**: escolhe um arquivo de áudio existente e o transcreve.

Ambas compartilham o mesmo lançador de transcrição (``_launch_transcription``) e o
mesmo ``ProgressDialog``.
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .. import config
from ..audio import devices
from ..audio.recorder import AudioRecorder
from ..storage import session as storage
from ..transcription import model_info, model_selector
from ..transcription.transcriber import WhisperTranscriber
from .progress_dialog import ProgressDialog
from .widgets import LevelMeter

# Estados da gravação
STATE_IDLE = "idle"
STATE_RECORDING = "recording"
STATE_PAUSED = "paused"

_AUDIO_FILETYPES = [
    ("Arquivos de áudio", "*.wav *.mp3 *.m4a *.flac *.ogg *.aac *.wma *.mp4"),
    ("Todos os arquivos", "*.*"),
]


class MainWindow(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode(config.APPEARANCE_MODE)
        ctk.set_default_color_theme(config.COLOR_THEME)

        self.title(config.APP_TITLE)
        self.geometry("660x640")
        self.minsize(600, 600)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._state = STATE_IDLE
        self._recorder = AudioRecorder(
            on_level=self._on_level, on_error=self._on_recorder_error
        )
        self._levels = (0.0, 0.0)
        self._session_dir: Path | None = None
        self._started_at: datetime | None = None
        self._model_name = model_selector.auto_select_model()
        self._busy = False  # True enquanto uma transcrição está em andamento

        self._input_map: dict[str, str | None] = {}
        self._loopback_map: dict[str, str | None] = {}
        self._file_path: Path | None = None

        self._build_header()
        self._build_tabs()
        self._build_statusbar()

        self._refresh_devices()
        self._update_model_status()
        self._tick_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------------------------------------------------- modelo/status
    def _update_model_status(self) -> None:
        info = model_info.describe(self._model_name)
        if info.is_cached:
            text = (
                f"Modelo: faster-whisper {info.model_name} (int8) · "
                f"{model_info.human_size(info.size_on_disk)} · ✓ baixado\n"
                f"Local: {info.bin_path or info.cache_dir}"
            )
            self._download_btn.configure(state="disabled", text="✓ Baixado")
        else:
            text = (
                f"Modelo: faster-whisper {info.model_name} (int8) · "
                f"~{model_info.human_size(info.approx_download)} · ainda não baixado\n"
                f"Será baixado de {info.repo_id} para {info.cache_dir}"
            )
            self._download_btn.configure(state="normal", text="⬇ Baixar modelo agora")

    def _on_download_model(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._download_btn.configure(state="disabled")
        dialog = ProgressDialog(self, title="Baixando modelo")
        dialog.set_status(f"Preparando modelo {self._model_name}…")
        dialog.set_model_info(model_info.describe_lines(self._model_name))
        transcriber = WhisperTranscriber(self._model_name)

        def worker() -> None:
            try:
                transcriber.load(
                    on_status=dialog.set_status, on_download=dialog.set_download_progress
                )
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._on_download_error(dialog, exc))
                return
            self.after(0, lambda: self._on_download_done(dialog))

        threading.Thread(target=worker, name="sw-download", daemon=True).start()
        self._set_status("Baixando/carregando modelo…")

    def _on_download_done(self, dialog) -> None:
        dialog.finish("Modelo pronto para uso!")
        self._busy = False
        self._update_model_status()
        self._set_status("Modelo baixado e pronto.")

    def _on_download_error(self, dialog, exc: Exception) -> None:
        dialog.finish("Falha ao baixar o modelo.")
        messagebox.showerror("Erro no download", str(exc))
        self._busy = False
        self._update_model_status()
        self._set_status("Falha ao baixar o modelo.")

    # ------------------------------------------------------------- construção
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=20, pady=(16, 4), sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="Super Whisper", font=ctk.CTkFont(size=22, weight="bold")
        ).grid(row=0, column=0, sticky="w")

        # Painel de status do modelo: nome, tamanho, se já foi baixado, e onde.
        panel = ctk.CTkFrame(header)
        panel.grid(row=1, column=0, pady=(6, 0), sticky="ew")
        panel.grid_columnconfigure(0, weight=1)
        self._model_status_label = ctk.CTkLabel(
            panel, text="", anchor="w", justify="left", text_color="#a9a9a9",
            font=ctk.CTkFont(size=12),
        )
        self._model_status_label.grid(row=0, column=0, padx=12, pady=10, sticky="ew")
        self._download_btn = ctk.CTkButton(
            panel, text="⬇ Baixar modelo agora", width=180, command=self._on_download_model
        )
        self._download_btn.grid(row=0, column=1, padx=12, pady=10)

    def _build_tabs(self) -> None:
        self._tabs = ctk.CTkTabview(self)
        self._tabs.grid(row=1, column=0, padx=20, pady=6, sticky="nsew")
        self._tab_record = self._tabs.add("🎙  Gravar")
        self._tab_file = self._tabs.add("📄  Transcrever arquivo")
        self._build_record_tab(self._tab_record)
        self._build_file_tab(self._tab_file)

    # ---- Aba: Gravar -------------------------------------------------------
    def _build_record_tab(self, parent) -> None:
        parent.grid_columnconfigure(0, weight=1)

        selectors = ctk.CTkFrame(parent)
        selectors.grid(row=0, column=0, padx=6, pady=(10, 8), sticky="ew")
        selectors.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(selectors, text="Entrada (microfone)").grid(
            row=0, column=0, padx=12, pady=(12, 4), sticky="w"
        )
        self._input_menu = ctk.CTkOptionMenu(selectors, values=[config.NO_DEVICE_LABEL])
        self._input_menu.grid(row=0, column=1, padx=12, pady=(12, 4), sticky="ew")

        ctk.CTkLabel(selectors, text="Áudio do desktop").grid(
            row=1, column=0, padx=12, pady=4, sticky="w"
        )
        self._loopback_menu = ctk.CTkOptionMenu(selectors, values=[config.NO_DEVICE_LABEL])
        self._loopback_menu.grid(row=1, column=1, padx=12, pady=4, sticky="ew")

        ctk.CTkLabel(selectors, text="Idioma").grid(
            row=2, column=0, padx=12, pady=(4, 12), sticky="w"
        )
        self._lang_menu = ctk.CTkOptionMenu(selectors, values=list(config.LANGUAGE_OPTIONS.keys()))
        self._lang_menu.set(config.DEFAULT_LANGUAGE_LABEL)
        self._lang_menu.grid(row=2, column=1, padx=12, pady=(4, 12), sticky="ew")

        self._refresh_btn = ctk.CTkButton(
            selectors, text="↻ Atualizar dispositivos", command=self._refresh_devices
        )
        self._refresh_btn.grid(row=3, column=0, columnspan=2, padx=12, pady=(0, 12))

        meters = ctk.CTkFrame(parent)
        meters.grid(row=1, column=0, padx=6, pady=8, sticky="ew")
        meters.grid_columnconfigure(0, weight=1)
        self._mic_meter = LevelMeter(meters, "Microfone")
        self._mic_meter.grid(row=0, column=0, padx=10, pady=(10, 4), sticky="ew")
        self._desk_meter = LevelMeter(meters, "Desktop")
        self._desk_meter.grid(row=1, column=0, padx=10, pady=(4, 10), sticky="ew")

        self._timer_label = ctk.CTkLabel(
            parent, text="00:00:00", font=ctk.CTkFont(size=30, weight="bold")
        )
        self._timer_label.grid(row=2, column=0, pady=(4, 6))

        controls = ctk.CTkFrame(parent, fg_color="transparent")
        controls.grid(row=3, column=0, padx=6, pady=(0, 8), sticky="ew")
        controls.grid_columnconfigure((0, 1, 2), weight=1)
        self._record_btn = ctk.CTkButton(
            controls, text="● Gravar", height=44, fg_color="#2fbf71",
            hover_color="#28a862", command=self._on_record,
        )
        self._record_btn.grid(row=0, column=0, padx=6, sticky="ew")
        self._pause_btn = ctk.CTkButton(
            controls, text="⏸ Pausar", height=44, command=self._on_pause, state="disabled"
        )
        self._pause_btn.grid(row=0, column=1, padx=6, sticky="ew")
        self._stop_btn = ctk.CTkButton(
            controls, text="■ Finalizar", height=44, fg_color="#e5484d",
            hover_color="#c93c40", command=self._on_stop, state="disabled",
        )
        self._stop_btn.grid(row=0, column=2, padx=6, sticky="ew")

    # ---- Aba: Transcrever arquivo -----------------------------------------
    def _build_file_tab(self, parent) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)

        picker = ctk.CTkFrame(parent)
        picker.grid(row=0, column=0, padx=6, pady=(10, 8), sticky="ew")
        picker.grid_columnconfigure(0, weight=1)

        self._file_label = ctk.CTkLabel(
            picker, text="Nenhum arquivo escolhido.", anchor="w", text_color="#8b8b8b"
        )
        self._file_label.grid(row=0, column=0, padx=12, pady=12, sticky="ew")
        self._pick_btn = ctk.CTkButton(
            picker, text="📂 Escolher áudio…", command=self._on_pick_file, width=160
        )
        self._pick_btn.grid(row=0, column=1, padx=12, pady=12)

        options = ctk.CTkFrame(parent)
        options.grid(row=1, column=0, padx=6, pady=8, sticky="ew")
        options.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(options, text="Idioma").grid(row=0, column=0, padx=12, pady=12, sticky="w")
        self._file_lang_menu = ctk.CTkOptionMenu(
            options, values=list(config.LANGUAGE_OPTIONS.keys())
        )
        self._file_lang_menu.set(config.DEFAULT_LANGUAGE_LABEL)
        self._file_lang_menu.grid(row=0, column=1, padx=12, pady=12, sticky="ew")

        self._file_transcribe_btn = ctk.CTkButton(
            parent, text="Transcrever", height=44, command=self._on_transcribe_file,
            state="disabled",
        )
        self._file_transcribe_btn.grid(row=2, column=0, padx=6, pady=(0, 8), sticky="ew")

        result_frame = ctk.CTkFrame(parent)
        result_frame.grid(row=3, column=0, padx=6, pady=(0, 8), sticky="nsew")
        result_frame.grid_columnconfigure(0, weight=1)
        result_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(result_frame, text="Transcrição", anchor="w").grid(
            row=0, column=0, padx=10, pady=(8, 2), sticky="ew"
        )
        self._file_result = ctk.CTkTextbox(result_frame, wrap="word")
        self._file_result.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self._file_result.configure(state="disabled")

    def _build_statusbar(self) -> None:
        self._status = ctk.CTkLabel(self, text="Pronto.", text_color="#8b8b8b", anchor="w")
        self._status.grid(row=2, column=0, padx=20, pady=(4, 14), sticky="ew")

    # -------------------------------------------------------------- devices
    def _refresh_devices(self) -> None:
        try:
            inputs = devices.list_input_devices()
            loopbacks = devices.list_loopback_devices()
            default_in = devices.default_input()
            default_out = devices.default_loopback()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(
                "Erro de áudio",
                f"Não foi possível listar dispositivos de áudio.\n\n{exc}\n\n"
                "Verifique se a biblioteca 'soundcard' está instalada.",
            )
            return

        self._input_map = {config.NO_DEVICE_LABEL: None}
        for dev in inputs:
            self._input_map[dev.name] = dev.id
        self._loopback_map = {config.NO_DEVICE_LABEL: None}
        for dev in loopbacks:
            self._loopback_map[dev.name] = dev.id

        self._input_menu.configure(values=list(self._input_map.keys()))
        self._loopback_menu.configure(values=list(self._loopback_map.keys()))
        self._input_menu.set(default_in.name if default_in and default_in.name in self._input_map
                             else next(iter(self._input_map)))
        self._loopback_menu.set(default_out.name if default_out and default_out.name in self._loopback_map
                                else next(iter(self._loopback_map)))
        self._set_status("Dispositivos atualizados.")

    # -------------------------------------------------------- aba Gravar
    def _on_record(self) -> None:
        if self._state != STATE_IDLE or self._busy:
            return
        input_id = self._input_map.get(self._input_menu.get())
        loopback_id = self._loopback_map.get(self._loopback_menu.get())
        if input_id is None and loopback_id is None:
            messagebox.showwarning("Nenhuma fonte", "Selecione o microfone e/ou o áudio do desktop.")
            return
        try:
            self._session_dir = storage.create_session_dir()
        except OSError as exc:
            messagebox.showerror("Erro", f"Não foi possível criar a pasta da sessão:\n{exc}")
            return

        wav_path = self._session_dir / config.AUDIO_FILENAME
        try:
            self._recorder.start(wav_path, input_id, loopback_id)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Erro ao gravar", str(exc))
            return

        self._started_at = datetime.now()
        self._state = STATE_RECORDING
        self._record_btn.configure(state="disabled")
        self._pause_btn.configure(state="normal", text="⏸ Pausar")
        self._stop_btn.configure(state="normal")
        self._input_menu.configure(state="disabled")
        self._loopback_menu.configure(state="disabled")
        self._set_status(f"Gravando em {self._session_dir.name}…")

    def _on_pause(self) -> None:
        if self._state == STATE_RECORDING:
            self._recorder.pause()
            self._state = STATE_PAUSED
            self._pause_btn.configure(text="▶ Retomar")
            self._set_status("Pausado.")
        elif self._state == STATE_PAUSED:
            self._recorder.resume()
            self._state = STATE_RECORDING
            self._pause_btn.configure(text="⏸ Pausar")
            self._set_status("Gravando…")

    def _on_stop(self) -> None:
        if self._state not in (STATE_RECORDING, STATE_PAUSED):
            return
        duration = self._recorder.stop()
        self._state = STATE_IDLE
        self._pause_btn.configure(state="disabled", text="⏸ Pausar")
        self._stop_btn.configure(state="disabled")
        self._mic_meter.reset()
        self._desk_meter.reset()

        if duration < 0.5 or self._session_dir is None:
            self._set_status("Gravação muito curta — transcrição ignorada.")
            self._reset_record_idle()
            return

        wav_path = self._session_dir / config.AUDIO_FILENAME
        md_path = self._session_dir / config.TRANSCRIPTION_FILENAME
        language = config.LANGUAGE_OPTIONS.get(self._lang_menu.get(), "pt")
        self._launch_transcription(
            audio_path=wav_path, language=language, md_path=md_path,
            title=self._session_dir.name, known_duration=duration,
            started_at=self._started_at, on_finally=self._reset_record_idle,
        )

    # ----------------------------------------------------- aba Arquivo
    def _on_pick_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Escolha um arquivo de áudio", filetypes=_AUDIO_FILETYPES
        )
        if not path:
            return
        self._file_path = Path(path)
        self._file_label.configure(text=self._file_path.name, text_color="#dddddd")
        self._file_transcribe_btn.configure(state="normal")

    def _on_transcribe_file(self) -> None:
        if self._busy:
            return
        if not self._file_path or not self._file_path.exists():
            messagebox.showwarning("Sem arquivo", "Escolha um arquivo de áudio válido.")
            return
        language = config.LANGUAGE_OPTIONS.get(self._file_lang_menu.get(), "pt")
        md_path = self._file_path.with_name(self._file_path.stem + "-transcricao.md")

        self._file_transcribe_btn.configure(state="disabled")
        self._pick_btn.configure(state="disabled")
        self._set_result_text("")
        self._launch_transcription(
            audio_path=self._file_path, language=language, md_path=md_path,
            title=self._file_path.name, known_duration=None,
            started_at=datetime.now(), result_textbox=True,
            on_finally=self._reset_file_idle,
        )

    # --------------------------------------------- lançador compartilhado
    def _launch_transcription(
        self, audio_path: Path, language, md_path: Path, title: str,
        known_duration: float | None, started_at: datetime,
        result_textbox: bool = False, on_finally=None,
    ) -> None:
        self._busy = True
        dialog = ProgressDialog(self, title="Transcrevendo")
        dialog.set_status(f"Preparando modelo {self._model_name}…")
        dialog.set_model_info(model_info.describe_lines(self._model_name))
        transcriber = WhisperTranscriber(self._model_name)

        def worker() -> None:
            try:
                result = transcriber.transcribe(
                    wav_path=audio_path,
                    language=language,
                    on_progress=dialog.set_progress,
                    on_segment=lambda seg: dialog.append_segment_text(seg.text),
                    on_status=dialog.set_status,
                    on_download=dialog.set_download_progress,
                    cancel_event=dialog.cancel_event,
                )
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._on_transcription_error(
                    dialog, exc, audio_path, on_finally))
                return
            self.after(0, lambda: self._on_transcription_done(
                dialog, result, md_path, title, known_duration, started_at,
                result_textbox, on_finally))

        threading.Thread(target=worker, name="sw-transcribe", daemon=True).start()
        self._set_status("Transcrevendo…")

    def _on_transcription_done(
        self, dialog, result, md_path: Path, title: str,
        known_duration: float | None, started_at: datetime,
        result_textbox: bool, on_finally,
    ) -> None:
        duration = known_duration if known_duration is not None else result.duration
        meta = storage.TranscriptionMeta(
            title=title, started_at=started_at, duration_seconds=duration,
            model=self._model_name, language=result.language or "—",
            cancelled=result.cancelled,
        )
        content = storage.render_transcription_md(meta, result.segments)
        try:
            md_path.write_text(content, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Erro ao salvar", f"Não foi possível salvar:\n{exc}")

        if result_textbox:
            full_text = "\n".join((seg.text or "").strip() for seg in result.segments)
            self._set_result_text(full_text or "(nenhum texto transcrito)")

        if result.cancelled:
            dialog.finish("Transcrição cancelada. Transcrição parcial salva.")
            self._set_status(f"Cancelado. Salvo em {md_path.name}")
        else:
            dialog.finish(f"Concluído! Salvo em {md_path.name}")
            self._set_status(f"Pronto! {md_path}")
        self._finish_busy(on_finally)

    def _on_transcription_error(self, dialog, exc: Exception, audio_path: Path, on_finally) -> None:
        dialog.finish("Erro na transcrição.")
        messagebox.showerror(
            "Erro na transcrição", f"{exc}\n\nO áudio foi preservado em:\n{audio_path}"
        )
        self._set_status("Erro na transcrição — áudio preservado.")
        self._finish_busy(on_finally)

    # ----------------------------------------------------------------- laços
    def _tick_ui(self) -> None:
        if self._state in (STATE_RECORDING, STATE_PAUSED):
            self._timer_label.configure(
                text=storage.format_timestamp(self._recorder.duration_seconds())
            )
            mic_rms, desk_rms = self._levels
            self._mic_meter.set_level(mic_rms)
            self._desk_meter.set_level(desk_rms)
        self.after(config.LEVEL_REFRESH_MS, self._tick_ui)

    def _on_level(self, mic_rms: float, desk_rms: float) -> None:
        self._levels = (mic_rms, desk_rms)

    def _on_recorder_error(self, source: str, message: str) -> None:
        self.after(0, lambda: self._set_status(f"Falha na fonte '{source}': {message}"))

    # --------------------------------------------------------------- helpers
    def _finish_busy(self, on_finally) -> None:
        self._busy = False
        self._update_model_status()  # o modelo pode ter acabado de ser baixado
        if on_finally:
            on_finally()

    def _reset_record_idle(self) -> None:
        self._state = STATE_IDLE
        self._levels = (0.0, 0.0)
        self._record_btn.configure(state="normal")
        self._input_menu.configure(state="normal")
        self._loopback_menu.configure(state="normal")
        self._timer_label.configure(text="00:00:00")

    def _reset_file_idle(self) -> None:
        self._pick_btn.configure(state="normal")
        if self._file_path:
            self._file_transcribe_btn.configure(state="normal")

    def _set_result_text(self, text: str) -> None:
        self._file_result.configure(state="normal")
        self._file_result.delete("1.0", "end")
        self._file_result.insert("end", text)
        self._file_result.configure(state="disabled")

    def _set_status(self, text: str) -> None:
        self._status.configure(text=text)

    def _on_close(self) -> None:
        if self._recorder.is_recording:
            if not messagebox.askyesno(
                "Sair", "Uma gravação está em andamento. Deseja parar e sair?"
            ):
                return
            self._recorder.stop()
        self.destroy()
