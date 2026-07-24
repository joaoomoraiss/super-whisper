# Super Whisper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement. Steps use checkbox (`- [ ]`) syntax.

**Goal:** App Windows que grava mic + áudio do desktop misturados, mostra níveis ao vivo numa UI CustomTkinter, e ao finalizar transcreve com faster-whisper local salvando WAV + Markdown.

**Architecture:** Módulos isolados (audio, transcription, storage, ui) comunicando por callbacks e filas thread-safe. GUI na thread principal; captura, mixagem e transcrição em threads de trabalho. Modelo Whisper escolhido pela RAM.

**Tech Stack:** Python 3.10+, customtkinter, soundcard, soundfile, numpy, faster-whisper, psutil, pytest.

## Global Constraints

- Windows apenas (WASAPI loopback via `soundcard`).
- Áudio final: WAV 48000 Hz mono.
- Whisper: faster-whisper, `compute_type="int8"`, `device="cpu"`.
- Modelo por RAM: `>=30 GiB`→`large-v3`; `>=15 GiB`→`medium`; `<15 GiB`→`small`.
- Idioma default `pt`; opções: auto (None) e `en`.
- Saída em `<Documentos>/super-whisper/transcription-NNN/` com `audio.wav` + `transcription.md`.
- Pastas base `super-whisper`; subpastas `transcription-001`, `transcription-002`, ...

---

### Task 1: Config e detecção de modelo por RAM

**Files:** `super_whisper/config.py`, `super_whisper/transcription/model_selector.py`, `tests/test_model_selector.py`

- [ ] `select_model_for_ram(total_bytes) -> str` retorna nome do modelo pelas faixas.
- [ ] Testes: 8GiB→small, 16GiB→medium, 32GiB→large-v3, limites exatos.
- [ ] `config.py`: constantes (SAMPLE_RATE=48000, CHANNELS=1, BLOCK=..., idiomas, thresholds).

### Task 2: Storage / sessão

**Files:** `super_whisper/storage/session.py`, `tests/test_session.py`

- [ ] `resolve_documents_dir() -> Path` (registro Windows Personal, fallback ~/Documents).
- [ ] `next_transcription_dir(base) -> Path` escaneia `transcription-*` e cria a próxima com zero-pad 3.
- [ ] `write_transcription_md(path, meta, segments)` gera o Markdown.
- [ ] Testes com tmp_path: numeração 001→002, pula existentes, formato do md.

### Task 3: Dispositivos de áudio

**Files:** `super_whisper/audio/devices.py`

- [ ] `list_input_devices()` e `list_loopback_devices()` via soundcard; retornam (id, nome).
- [ ] `default_input()`, `default_loopback()`.

### Task 4: Recorder (captura + mixagem + níveis)

**Files:** `super_whisper/audio/recorder.py`, `tests/test_mixing.py`

- [ ] Função pura `mix_blocks(a, b) -> np.ndarray` (soma + clip [-1,1]); testada.
- [ ] `AudioRecorder`: start(mic_id, loopback_id, wav_path), pause/resume, stop; threads de captura por fonte, thread de escrita, callback de níveis `on_level(mic_rms, desk_rms)`.
- [ ] Grava WAV incremental via soundfile; tolera fonte ausente.

### Task 5: Transcriber

**Files:** `super_whisper/transcription/transcriber.py`

- [ ] `WhisperTranscriber(model_name)` carrega faster-whisper lazy.
- [ ] `transcribe(wav_path, language, on_progress, cancel_event) -> segments/info`; itera generator, calcula progresso `seg.end/duration`, checa cancel.
- [ ] Callbacks de status (carregando/baixando modelo, transcrevendo).

### Task 6: UI — widgets de nível

**Files:** `super_whisper/ui/widgets.py`

- [ ] `LevelMeter` (barra animada por RMS), reutilizável para mic e desktop.

### Task 7: UI — janela principal

**Files:** `super_whisper/ui/main_window.py`

- [ ] Seletores de dispositivo de entrada e desktop, seletor de idioma.
- [ ] Botões Gravar/Pausar/Finalizar com estados; timer de duração.
- [ ] Medidores ao vivo alimentados pelo recorder (via `after`).
- [ ] Ao finalizar: abre ProgressDialog e dispara transcrição em thread.

### Task 8: UI — popup de progresso

**Files:** `super_whisper/ui/progress_dialog.py`

- [ ] Barra de progresso, label de status, texto parcial, botão Cancelar (seta cancel_event).

### Task 9: Entry point + empacotamento

**Files:** `super_whisper/app.py`, `super_whisper/__init__.py`, submódulos `__init__.py`, `requirements.txt`, `README.md`, `run.py`

- [ ] `app.py` sobe a MainWindow.
- [ ] requirements, README com instruções, script de execução.

## Self-Review

- Cobre todas as seções do spec: captura (T3,T4), mixagem/WAV (T4), níveis/UI (T6,T7), transcrição+progresso+cancelar (T5,T8), RAM (T1), storage/md (T2), entry (T9). ✔
- Sem placeholders de lógica pura; partes de hardware/GUI descritas por interface. ✔
