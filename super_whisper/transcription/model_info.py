"""Informações sobre o modelo faster-whisper: repositório, tamanho, cache e status.

Usado pela UI para mostrar ao usuário **onde** o modelo é baixado, **quanto** ocupa
e **se** já está em cache — antes e durante o download.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Tamanho aproximado de download (model.bin em float16) por modelo, em bytes.
# Serve só para exibição antes de conhecermos o total real vindo do download.
_MIB = 1024 * 1024
APPROX_DOWNLOAD_BYTES: dict[str, int] = {
    "tiny": 75 * _MIB,
    "base": 145 * _MIB,
    "small": 484 * _MIB,
    "medium": 1_530 * _MIB,
    "large-v1": 3_090 * _MIB,
    "large-v2": 3_090 * _MIB,
    "large-v3": 3_090 * _MIB,
}


def repo_id(model_name: str) -> str:
    """Repositório no Hugging Face para o modelo (ex.: Systran/faster-whisper-large-v3)."""
    try:
        from faster_whisper.utils import _MODELS  # type: ignore

        return _MODELS[model_name]
    except Exception:
        return f"Systran/faster-whisper-{model_name}"


def models_root() -> Path:
    """Pasta onde os modelos ficam: ``<Documentos>/super-whisper/models``."""
    from ..storage.session import models_dir

    return models_dir()


def model_cache_dir(model_name: str) -> Path:
    """Pasta específica do modelo dentro de ``models/`` (models--Org--Repo)."""
    folder = "models--" + repo_id(model_name).replace("/", "--")
    return models_root() / folder


def model_bin_path(model_name: str) -> Path | None:
    """Caminho real do ``model.bin`` baixado, ou None se ainda não existe.

    O Hugging Face usa dois layouts: no Linux os arquivos reais ficam em ``blobs/``
    e ``snapshots/`` contém symlinks; no Windows os arquivos costumam ser gravados
    direto em ``snapshots/``. Procuramos nos dois.
    """
    try:
        from huggingface_hub import try_to_load_from_cache  # type: ignore

        result = try_to_load_from_cache(
            repo_id(model_name), "model.bin", cache_dir=str(models_root())
        )
        if isinstance(result, str) and os.path.isfile(result):
            return Path(result)
    except Exception:
        pass
    root = model_cache_dir(model_name)
    if root.exists():
        for candidate in root.rglob("model.bin"):
            if candidate.is_file():
                return candidate
    return None


def is_cached(model_name: str) -> bool:
    """True se o modelo (model.bin) já está baixado no cache."""
    return model_bin_path(model_name) is not None


def size_on_disk(model_name: str) -> int:
    """Tamanho real em disco do modelo em cache, em bytes.

    Soma todos os arquivos regulares ignorando symlinks — assim funciona tanto no
    layout ``blobs/`` (Linux) quanto no layout ``snapshots/`` (Windows), sem contar
    o mesmo arquivo duas vezes.
    """
    root = model_cache_dir(model_name)
    if not root.exists():
        return 0
    total = 0
    for entry in root.rglob("*"):
        try:
            if entry.is_file() and not entry.is_symlink():
                total += entry.stat().st_size
        except OSError:
            continue
    return total


def approx_download_bytes(model_name: str) -> int:
    return APPROX_DOWNLOAD_BYTES.get(model_name, 1_500 * _MIB)


def human_size(num_bytes: float) -> str:
    """Formata bytes como B/KB/MB/GB legível."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit in ("B", "KB") else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


@dataclass
class ModelInfo:
    model_name: str
    repo_id: str
    cache_dir: Path
    bin_path: Path | None
    is_cached: bool
    size_on_disk: int
    approx_download: int


def describe(model_name: str) -> ModelInfo:
    """Coleta todas as informações do modelo em um só objeto."""
    bin_path = model_bin_path(model_name)
    return ModelInfo(
        model_name=model_name,
        repo_id=repo_id(model_name),
        cache_dir=model_cache_dir(model_name),
        bin_path=bin_path,
        is_cached=bin_path is not None,
        size_on_disk=size_on_disk(model_name) if bin_path is not None else 0,
        approx_download=approx_download_bytes(model_name),
    )


def describe_lines(model_name: str) -> str:
    """Bloco multilinha para exibir no popup de download."""
    info = describe(model_name)
    if info.is_cached:
        size = f"{human_size(info.size_on_disk)} (já baixado)"
        local = str(info.bin_path or info.cache_dir)
    else:
        size = f"~{human_size(info.approx_download)} a baixar"
        local = str(info.cache_dir)
    return (
        f"Modelo: faster-whisper {info.model_name} (int8)\n"
        f"Repositório: {info.repo_id}\n"
        f"Tamanho: {size}\n"
        f"Local: {local}"
    )
