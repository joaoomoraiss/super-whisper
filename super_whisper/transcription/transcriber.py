"""Wrapper do faster-whisper com progresso real e cancelamento cooperativo.

Fluxo de ``transcribe``:
1. ``load`` — garante o modelo em disco (baixando com **progresso real** via
   ``huggingface_hub.snapshot_download`` + ``tqdm`` customizado) e o carrega na
   memória (fase "indeterminada" reportada por ``on_status``);
2. transcreve o áudio reportando progresso por ``seg.end / duração``.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .. import config

StatusCallback = Callable[[str], None]
ProgressCallback = Callable[[float], None]            # 0.0 .. 1.0
DownloadCallback = Callable[[int, int], None]         # (bytes_atuais, bytes_totais)
SegmentCallback = Callable[[object], None]


@dataclass
class TranscriptionResult:
    """Resultado de uma transcrição."""

    segments: list = field(default_factory=list)
    language: str = ""
    duration: float = 0.0
    cancelled: bool = False


def _download_tqdm_class(on_download: DownloadCallback, min_bytes: int = 1_000_000):
    """Cria uma subclasse de tqdm que reporta o progresso de download ao callback.

    Só reporta arquivos grandes (>= ``min_bytes``) para não poluir com arquivos de
    configuração minúsculos — o peso está no ``model.bin``.
    """
    from tqdm.auto import tqdm as _tqdm

    class _ProgressTqdm(_tqdm):  # type: ignore[misc]
        def update(self, n=1):
            displayed = super().update(n)
            try:
                total = self.total
                if total and total >= min_bytes:
                    on_download(int(self.n), int(total))
            except Exception:
                pass
            return displayed

    return _ProgressTqdm


class WhisperTranscriber:
    """Carrega o modelo faster-whisper (lazy) e transcreve um arquivo de áudio."""

    def __init__(
        self,
        model_name: str,
        device: str = config.WHISPER_DEVICE,
        compute_type: str = config.WHISPER_COMPUTE_TYPE,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _repo_id(self) -> str:
        try:
            from faster_whisper.utils import _MODELS  # type: ignore

            return _MODELS[self.model_name]
        except Exception:
            return f"Systran/faster-whisper-{self.model_name}"

    def _ensure_downloaded(
        self, on_download: DownloadCallback | None, on_status: StatusCallback | None
    ) -> None:
        """Baixa o modelo com progresso real. Falhas são ignoradas (o WhisperModel
        cuidará do download/cache por conta própria)."""
        if on_download is None:
            return
        if on_status:
            on_status(f"Verificando/baixando modelo {self.model_name}…")
        from huggingface_hub import snapshot_download

        from . import model_info

        snapshot_download(
            repo_id=self._repo_id(),
            cache_dir=str(model_info.models_root()),
            tqdm_class=_download_tqdm_class(on_download),
        )

    def load(
        self,
        on_status: StatusCallback | None = None,
        on_download: DownloadCallback | None = None,
    ) -> None:
        """Garante o modelo em disco e o carrega na memória (na 1ª vez baixa da rede)."""
        if self._model is not None:
            return
        try:
            self._ensure_downloaded(on_download, on_status)
        except Exception:
            # Sem rede mas com cache, ou API do HF mudou: seguimos para o WhisperModel.
            pass
        if on_status:
            on_status(f"Carregando modelo {self.model_name} na memória…")
        from faster_whisper import WhisperModel

        from . import model_info

        self._model = WhisperModel(
            self.model_name,
            device=self.device,
            compute_type=self.compute_type,
            download_root=str(model_info.models_root()),
        )

    def transcribe(
        self,
        wav_path: str | Path,
        language: str | None,
        on_progress: ProgressCallback | None = None,
        on_segment: SegmentCallback | None = None,
        on_status: StatusCallback | None = None,
        on_download: DownloadCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> TranscriptionResult:
        """Transcreve ``wav_path``.

        - ``language``: ``"pt"``, ``"en"`` ou ``None`` (detecção automática).
        - Reporta progresso via ``seg.end / duração`` a cada segmento.
        - Interrompe a iteração se ``cancel_event`` for sinalizado.
        """
        self.load(on_status=on_status, on_download=on_download)
        if on_status:
            on_status("Analisando o áudio…")

        segments_gen, info = self._model.transcribe(
            str(wav_path),
            language=language,
            beam_size=5,
            vad_filter=True,
        )

        result = TranscriptionResult(
            language=getattr(info, "language", language or "") or "",
            duration=float(getattr(info, "duration", 0.0) or 0.0),
        )

        for segment in segments_gen:
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                break
            result.segments.append(segment)
            if on_segment:
                on_segment(segment)
            if on_progress and result.duration > 0:
                on_progress(min(segment.end / result.duration, 1.0))

        if not result.cancelled and on_progress:
            on_progress(1.0)
        return result
