"""Testes das funções puras de mixagem e nível."""

import numpy as np

from super_whisper.audio.recorder import _to_mono, mix_blocks, rms


def test_mix_sums_blocks():
    a = np.array([0.1, 0.2, -0.1], dtype=np.float32)
    b = np.array([0.1, 0.1, -0.1], dtype=np.float32)
    out = mix_blocks(a, b)
    np.testing.assert_allclose(out, [0.2, 0.3, -0.2], rtol=1e-6)


def test_mix_clips_to_range():
    a = np.array([0.9, -0.9], dtype=np.float32)
    b = np.array([0.9, -0.9], dtype=np.float32)
    out = mix_blocks(a, b)
    np.testing.assert_allclose(out, [1.0, -1.0])
    assert out.max() <= 1.0 and out.min() >= -1.0


def test_rms_of_zeros_is_zero():
    assert rms(np.zeros(1024, dtype=np.float32)) == 0.0


def test_rms_of_empty_is_zero():
    assert rms(np.array([], dtype=np.float32)) == 0.0


def test_rms_of_constant():
    block = np.full(100, 0.5, dtype=np.float32)
    assert abs(rms(block) - 0.5) < 1e-6


def test_to_mono_downmixes_stereo():
    stereo = np.array([[0.2, 0.4], [0.6, 0.8]], dtype=np.float32)
    mono = _to_mono(stereo)
    np.testing.assert_allclose(mono, [0.3, 0.7], rtol=1e-6)


def test_to_mono_passthrough_1d():
    mono = np.array([0.1, 0.2], dtype=np.float32)
    np.testing.assert_allclose(_to_mono(mono), mono)
