"""Resolução de pastas e escrita da transcrição em Markdown.

Responsável por:
- achar a pasta "Documentos" real do usuário no Windows (cobrindo redirecionamento
  para OneDrive ou pastas movidas);
- criar/garantir a pasta base ``super-whisper``;
- alocar a próxima pasta ``transcription-NNN`` livre;
- gerar o arquivo ``transcription.md``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .. import config


def resolve_documents_dir() -> Path:
    """Retorna a pasta Documentos do usuário.

    No Windows, lê a chave ``Personal`` do registro (respeita OneDrive / pastas
    movidas). Em qualquer falha, cai para ``~/Documents``.
    """
    if os.name == "nt":
        try:
            import winreg

            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "Personal")
            expanded = os.path.expandvars(value)
            candidate = Path(expanded)
            if candidate.exists():
                return candidate
        except OSError:
            pass
    return Path.home() / "Documents"


def superwhisper_base(documents_dir: Path | None = None) -> Path:
    """Garante e retorna a pasta base ``<Documentos>/super-whisper``."""
    documents = documents_dir or resolve_documents_dir()
    base = documents / config.APP_FOLDER_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def models_dir(documents_dir: Path | None = None) -> Path:
    """Garante e retorna ``<Documentos>/super-whisper/models``.

    É para lá que os modelos do Whisper são baixados — mantendo tudo do app num
    lugar só, em vez do cache global do Hugging Face.
    """
    path = superwhisper_base(documents_dir) / config.MODELS_FOLDER_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _existing_session_numbers(base: Path) -> list[int]:
    numbers: list[int] = []
    if not base.exists():
        return numbers
    for entry in base.iterdir():
        if entry.is_dir() and entry.name.startswith(config.SESSION_PREFIX):
            suffix = entry.name[len(config.SESSION_PREFIX):]
            if suffix.isdigit():
                numbers.append(int(suffix))
    return numbers


def next_transcription_dir(base: Path) -> Path:
    """Cria e retorna a próxima pasta ``transcription-NNN`` livre dentro de ``base``."""
    base.mkdir(parents=True, exist_ok=True)
    numbers = _existing_session_numbers(base)
    candidate_number = (max(numbers) + 1) if numbers else 1
    while True:
        name = f"{config.SESSION_PREFIX}{candidate_number:0{config.SESSION_PAD}d}"
        target = base / name
        try:
            target.mkdir(parents=False, exist_ok=False)
            return target
        except FileExistsError:
            candidate_number += 1


def create_session_dir(documents_dir: Path | None = None) -> Path:
    """Atalho: garante a base e devolve a próxima pasta de sessão."""
    return next_transcription_dir(superwhisper_base(documents_dir))


@dataclass
class TranscriptionMeta:
    """Metadados exibidos no cabeçalho do Markdown."""

    title: str
    started_at: datetime
    duration_seconds: float
    model: str
    language: str
    cancelled: bool = False


def format_timestamp(seconds: float) -> str:
    """Formata segundos como ``HH:MM:SS``."""
    seconds = max(0, int(round(seconds)))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def render_transcription_md(meta: TranscriptionMeta, segments: Iterable) -> str:
    """Gera o conteúdo Markdown da transcrição.

    ``segments`` é qualquer iterável de objetos com ``.start``, ``.end`` e ``.text``
    (compatível com os segmentos do faster-whisper).
    """
    lines: list[str] = []
    lines.append(f"# Transcrição — {meta.title}")
    lines.append("")
    lines.append(f"- **Data/hora:** {meta.started_at:%Y-%m-%d %H:%M}")
    lines.append(f"- **Duração:** {format_timestamp(meta.duration_seconds)}")
    lines.append(f"- **Modelo:** faster-whisper {meta.model} (int8)")
    lines.append(f"- **Idioma:** {meta.language}")
    if meta.cancelled:
        lines.append("- **Status:** transcrição cancelada (parcial)")
    lines.append("")
    lines.append("---")
    lines.append("")

    has_segment = False
    for segment in segments:
        has_segment = True
        start = format_timestamp(getattr(segment, "start", 0.0))
        end = format_timestamp(getattr(segment, "end", 0.0))
        text = (getattr(segment, "text", "") or "").strip()
        lines.append(f"[{start} → {end}] {text}")

    if not has_segment:
        lines.append("_(nenhum texto transcrito)_")

    lines.append("")
    return "\n".join(lines)


def write_transcription_md(
    session_dir: Path, meta: TranscriptionMeta, segments: Iterable
) -> Path:
    """Escreve ``transcription.md`` na pasta da sessão e retorna o caminho."""
    path = session_dir / config.TRANSCRIPTION_FILENAME
    content = render_transcription_md(meta, segments)
    path.write_text(content, encoding="utf-8")
    return path
