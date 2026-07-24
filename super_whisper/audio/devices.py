"""Enumeração de dispositivos de entrada (microfone) e de saída (loopback do desktop).

Usa a biblioteca ``soundcard``, que no Windows expõe o loopback WASAPI dos
alto-falantes como "microfones de loopback" — permitindo capturar o áudio do
desktop sem "Stereo Mix" nem drivers de terceiros.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Device:
    """Dispositivo de áudio identificável."""

    id: str
    name: str


def _import_soundcard():
    import soundcard as sc  # importado sob demanda para não travar a UI se ausente

    return sc


def list_input_devices() -> list[Device]:
    """Microfones/linhas de entrada disponíveis (sem loopbacks)."""
    sc = _import_soundcard()
    devices: list[Device] = []
    for mic in sc.all_microphones(include_loopback=False):
        devices.append(Device(id=str(mic.id), name=mic.name))
    return devices


def list_loopback_devices() -> list[Device]:
    """Saídas (alto-falantes) que podem ser gravadas via loopback do desktop."""
    sc = _import_soundcard()
    devices: list[Device] = []
    for speaker in sc.all_speakers():
        devices.append(Device(id=str(speaker.id), name=speaker.name))
    return devices


def default_input() -> Device | None:
    sc = _import_soundcard()
    try:
        mic = sc.default_microphone()
    except Exception:
        return None
    return Device(id=str(mic.id), name=mic.name) if mic else None


def default_loopback() -> Device | None:
    sc = _import_soundcard()
    try:
        speaker = sc.default_speaker()
    except Exception:
        return None
    return Device(id=str(speaker.id), name=speaker.name) if speaker else None


def get_input_microphone(device_id: str):
    """Objeto ``soundcard`` de microfone (entrada normal) pelo id."""
    sc = _import_soundcard()
    return sc.get_microphone(device_id, include_loopback=False)


def get_loopback_microphone(device_id: str):
    """Objeto ``soundcard`` de microfone de loopback (áudio do desktop) pelo id do speaker."""
    sc = _import_soundcard()
    return sc.get_microphone(device_id, include_loopback=True)
