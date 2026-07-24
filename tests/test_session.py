"""Testes de storage: numeração de pastas e geração do Markdown."""

from dataclasses import dataclass
from datetime import datetime

from super_whisper import config
from super_whisper.storage import session as storage


@dataclass
class FakeSegment:
    start: float
    end: float
    text: str


def test_next_transcription_dir_starts_at_001(tmp_path):
    d = storage.next_transcription_dir(tmp_path)
    assert d.name == "transcription-001"
    assert d.is_dir()


def test_next_transcription_dir_increments(tmp_path):
    first = storage.next_transcription_dir(tmp_path)
    second = storage.next_transcription_dir(tmp_path)
    assert first.name == "transcription-001"
    assert second.name == "transcription-002"


def test_next_transcription_dir_skips_existing_gap(tmp_path):
    (tmp_path / "transcription-005").mkdir()
    d = storage.next_transcription_dir(tmp_path)
    assert d.name == "transcription-006"


def test_next_transcription_dir_ignores_non_numeric(tmp_path):
    (tmp_path / "transcription-abc").mkdir()
    d = storage.next_transcription_dir(tmp_path)
    assert d.name == "transcription-001"


def test_superwhisper_base_created(tmp_path):
    base = storage.superwhisper_base(tmp_path)
    assert base.name == config.APP_FOLDER_NAME
    assert base.is_dir()


def test_models_dir_inside_superwhisper(tmp_path):
    models = storage.models_dir(tmp_path)
    assert models.is_dir()
    assert models.name == config.MODELS_FOLDER_NAME
    assert models.parent.name == config.APP_FOLDER_NAME
    assert models.parent.parent == tmp_path


def test_models_dir_does_not_break_session_numbering(tmp_path):
    base = storage.superwhisper_base(tmp_path)
    storage.models_dir(tmp_path)  # cria a pasta 'models' ao lado das sessões
    first = storage.next_transcription_dir(base)
    assert first.name == "transcription-001"


def test_format_timestamp():
    assert storage.format_timestamp(0) == "00:00:00"
    assert storage.format_timestamp(65) == "00:01:05"
    assert storage.format_timestamp(3661) == "01:01:01"


def test_render_md_contains_header_and_segments():
    meta = storage.TranscriptionMeta(
        title="transcription-001",
        started_at=datetime(2026, 7, 23, 14, 30),
        duration_seconds=125,
        model="large-v3",
        language="pt",
    )
    segments = [FakeSegment(0.0, 5.0, " Olá mundo "), FakeSegment(5.0, 10.0, "segundo trecho")]
    md = storage.render_transcription_md(meta, segments)
    assert "# Transcrição — transcription-001" in md
    assert "2026-07-23 14:30" in md
    assert "00:02:05" in md
    assert "faster-whisper large-v3 (int8)" in md
    assert "[00:00:00 → 00:00:05] Olá mundo" in md
    assert "[00:00:05 → 00:00:10] segundo trecho" in md


def test_render_md_cancelled_flag():
    meta = storage.TranscriptionMeta(
        title="t", started_at=datetime(2026, 7, 23, 1, 2),
        duration_seconds=10, model="medium", language="pt", cancelled=True,
    )
    md = storage.render_transcription_md(meta, [])
    assert "cancelada" in md
    assert "nenhum texto transcrito" in md


def test_write_md_file(tmp_path):
    meta = storage.TranscriptionMeta(
        title="s", started_at=datetime(2026, 7, 23, 1, 2),
        duration_seconds=1, model="small", language="en",
    )
    path = storage.write_transcription_md(tmp_path, meta, [FakeSegment(0, 1, "hi")])
    assert path.name == config.TRANSCRIPTION_FILENAME
    assert "hi" in path.read_text(encoding="utf-8")
