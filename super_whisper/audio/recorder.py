"""Gravação simultânea de microfone + áudio do desktop, mixados em um WAV mono.

Modelo de threads:
- uma thread de captura por fonte ativa (microfone e/ou loopback), cada uma
  empurrando blocos mono para sua própria fila;
- uma thread de escrita que consome as filas, mistura os blocos, escreve
  incrementalmente no arquivo WAV e reporta os níveis (RMS) para a UI.

As funções ``mix_blocks`` e ``rms`` são puras e testáveis isoladamente.
"""

from __future__ import annotations

import queue
import threading
from pathlib import Path
from typing import Callable

import numpy as np

from .. import config
from . import devices

LevelCallback = Callable[[float, float], None]      # (mic_rms, desk_rms)
ErrorCallback = Callable[[str, str], None]           # (source, mensagem)


def mix_blocks(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Mistura dois blocos mono float32, com proteção contra clipping em [-1, 1]."""
    mixed = a.astype(np.float32) + b.astype(np.float32)
    return np.clip(mixed, -1.0, 1.0)


def rms(block: np.ndarray) -> float:
    """Valor RMS (0..~1) de um bloco de áudio; 0 para bloco vazio."""
    if block is None or block.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(block.astype(np.float32)))))


def _to_mono(data: np.ndarray) -> np.ndarray:
    """Converte (frames, canais) -> (frames,) fazendo downmix por média."""
    if data.ndim == 1:
        return data.astype(np.float32)
    if data.shape[1] == 1:
        return data[:, 0].astype(np.float32)
    return data.mean(axis=1).astype(np.float32)


class AudioRecorder:
    """Grava mic + loopback do desktop misturados em um único WAV mono."""

    def __init__(
        self,
        sample_rate: int = config.SAMPLE_RATE,
        block_frames: int = config.BLOCK_FRAMES,
        on_level: LevelCallback | None = None,
        on_error: ErrorCallback | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.block_frames = block_frames
        self.on_level = on_level
        self.on_error = on_error

        self._mic_q: queue.Queue | None = None
        self._desk_q: queue.Queue | None = None
        self._threads: list[threading.Thread] = []
        self._sound_file = None

        self._running = False
        self._paused = False
        self._frames_written = 0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ API
    @property
    def is_recording(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return self._paused

    def duration_seconds(self) -> float:
        """Duração já gravada (respeita pausas, pois conta só frames escritos)."""
        with self._lock:
            return self._frames_written / float(self.sample_rate)

    def start(self, wav_path: Path, input_id: str | None, loopback_id: str | None) -> None:
        """Inicia a gravação. Ao menos uma das fontes deve estar presente."""
        if self._running:
            raise RuntimeError("Gravação já em andamento.")
        if input_id is None and loopback_id is None:
            raise ValueError("Selecione ao menos uma fonte de áudio.")

        import soundfile as sf

        self._frames_written = 0
        self._paused = False
        self._running = True
        self._threads = []

        wav_path = Path(wav_path)
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        self._sound_file = sf.SoundFile(
            str(wav_path),
            mode="w",
            samplerate=self.sample_rate,
            channels=config.CHANNELS,
            subtype=config.WAV_SUBTYPE,
        )

        maxsize = 64  # limita backlog por fonte (~1,4 s @ 48 kHz / 2048)
        self._mic_q = queue.Queue(maxsize=maxsize) if input_id is not None else None
        self._desk_q = queue.Queue(maxsize=maxsize) if loopback_id is not None else None

        if input_id is not None:
            self._spawn_capture("mic", input_id, self._mic_q, loopback=False)
        if loopback_id is not None:
            self._spawn_capture("desktop", loopback_id, self._desk_q, loopback=True)

        writer = threading.Thread(target=self._writer_loop, name="sw-writer", daemon=True)
        writer.start()
        self._threads.append(writer)

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def toggle_pause(self) -> bool:
        self._paused = not self._paused
        return self._paused

    def stop(self) -> float:
        """Encerra a gravação, fecha o WAV e retorna a duração final em segundos."""
        if not self._running:
            return self.duration_seconds()
        self._running = False
        for thread in self._threads:
            thread.join(timeout=3.0)
        self._threads = []
        if self._sound_file is not None:
            try:
                self._sound_file.close()
            finally:
                self._sound_file = None
        return self.duration_seconds()

    # -------------------------------------------------------------- internos
    def _spawn_capture(self, source: str, device_id: str, out_q: queue.Queue, loopback: bool) -> None:
        thread = threading.Thread(
            target=self._capture_loop,
            args=(source, device_id, out_q, loopback),
            name=f"sw-capture-{source}",
            daemon=True,
        )
        thread.start()
        self._threads.append(thread)

    def _capture_loop(self, source: str, device_id: str, out_q: queue.Queue, loopback: bool) -> None:
        try:
            if loopback:
                mic = devices.get_loopback_microphone(device_id)
            else:
                mic = devices.get_input_microphone(device_id)
            with mic.recorder(samplerate=self.sample_rate, blocksize=self.block_frames) as rec:
                while self._running:
                    data = rec.record(numframes=self.block_frames)
                    mono = _to_mono(np.asarray(data))
                    try:
                        out_q.put(mono, timeout=0.1)
                    except queue.Full:
                        # descarta o bloco mais antigo para não acumular latência
                        try:
                            out_q.get_nowait()
                            out_q.put_nowait(mono)
                        except (queue.Empty, queue.Full):
                            pass
        except Exception as exc:  # noqa: BLE001 — reportamos qualquer falha de dispositivo
            self._running = False
            if self.on_error:
                self.on_error(source, str(exc))

    def _writer_loop(self) -> None:
        block = self.block_frames
        # A fonte "primária" define o ritmo temporal; a secundária alinha frouxamente.
        while self._running or self._has_pending():
            mic_block = self._pull_primary(self._mic_q)
            desk_block = self._pull_primary(self._desk_q) if self._mic_q is None else self._pull_secondary(self._desk_q, block)
            if self._mic_q is not None:
                # mic é primária -> se veio None (timeout), reinicia o laço
                if mic_block is None:
                    continue
                if self._desk_q is not None and desk_block is None:
                    desk_block = np.zeros(block, dtype=np.float32)
                elif self._desk_q is None:
                    desk_block = np.zeros(block, dtype=np.float32)
            else:
                # somente desktop
                if desk_block is None:
                    continue
                mic_block = np.zeros(len(desk_block), dtype=np.float32)

            self._report_levels(mic_block, desk_block)

            if self._paused:
                continue

            mixed = mix_blocks(mic_block, desk_block)
            if self._sound_file is not None:
                self._sound_file.write(mixed)
                with self._lock:
                    self._frames_written += len(mixed)

    def _pull_primary(self, q: queue.Queue | None):
        if q is None:
            return None
        try:
            return q.get(timeout=0.2)
        except queue.Empty:
            return None

    def _pull_secondary(self, q: queue.Queue | None, block: int):
        if q is None:
            return None
        try:
            return q.get_nowait()
        except queue.Empty:
            return None

    def _report_levels(self, mic_block, desk_block) -> None:
        if self.on_level:
            self.on_level(rms(mic_block), rms(desk_block))

    def _has_pending(self) -> bool:
        for q in (self._mic_q, self._desk_q):
            if q is not None and not q.empty():
                return True
        return False
