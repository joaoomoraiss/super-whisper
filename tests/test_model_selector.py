"""Testes da seleção de modelo por RAM."""

from super_whisper import config
from super_whisper.transcription.model_selector import select_model_for_ram

GIB = 1024 ** 3


def test_low_ram_selects_small():
    assert select_model_for_ram(8 * GIB) == config.MODEL_SMALL


def test_16gb_selects_medium():
    assert select_model_for_ram(16 * GIB) == config.MODEL_MEDIUM


def test_32gb_selects_large():
    assert select_model_for_ram(32 * GIB) == config.MODEL_LARGE


def test_medium_threshold_exact():
    assert select_model_for_ram(config.RAM_MEDIUM_THRESHOLD) == config.MODEL_MEDIUM
    assert select_model_for_ram(config.RAM_MEDIUM_THRESHOLD - 1) == config.MODEL_SMALL


def test_large_threshold_exact():
    assert select_model_for_ram(config.RAM_LARGE_THRESHOLD) == config.MODEL_LARGE
    assert select_model_for_ram(config.RAM_LARGE_THRESHOLD - 1) == config.MODEL_MEDIUM
