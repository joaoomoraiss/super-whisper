"""Escolhe o modelo faster-whisper conforme a RAM total da máquina."""

from __future__ import annotations

from .. import config


def select_model_for_ram(total_bytes: int) -> str:
    """Retorna o nome do modelo whisper adequado à quantidade de RAM.

    - >= 30 GiB  -> ``large-v3``
    - >= 15 GiB  -> ``medium``
    - <  15 GiB  -> ``small``
    """
    if total_bytes >= config.RAM_LARGE_THRESHOLD:
        return config.MODEL_LARGE
    if total_bytes >= config.RAM_MEDIUM_THRESHOLD:
        return config.MODEL_MEDIUM
    return config.MODEL_SMALL


def detect_total_ram_bytes() -> int:
    """RAM física total em bytes, via psutil."""
    import psutil

    return int(psutil.virtual_memory().total)


def auto_select_model() -> str:
    """Detecta a RAM e devolve o modelo recomendado."""
    return select_model_for_ram(detect_total_ram_bytes())
