"""Constantes e configuração da aplicação Super Whisper."""

from __future__ import annotations

# --- Áudio ------------------------------------------------------------------
SAMPLE_RATE = 48_000          # Hz — taxa de amostragem de gravação (mono)
CHANNELS = 1                  # gravamos/mixamos sempre em mono
BLOCK_FRAMES = 2_048          # frames por bloco de captura (~43 ms @ 48 kHz)
WAV_SUBTYPE = "PCM_16"        # 16 bits por amostra no arquivo final
AUDIO_FILENAME = "audio.wav"
TRANSCRIPTION_FILENAME = "transcription.md"

# --- Storage ----------------------------------------------------------------
APP_FOLDER_NAME = "super-whisper"
SESSION_PREFIX = "transcription-"
SESSION_PAD = 3               # transcription-001
# Os modelos Whisper ficam em <Documentos>/super-whisper/models (não no cache do HF).
MODELS_FOLDER_NAME = "models"

# --- Whisper ----------------------------------------------------------------
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "int8"

# Limiares de RAM (em bytes) para escolha do modelo.
GIB = 1024 ** 3
RAM_LARGE_THRESHOLD = 30 * GIB   # >= 30 GiB  -> large-v3
RAM_MEDIUM_THRESHOLD = 15 * GIB  # >= 15 GiB  -> medium
MODEL_LARGE = "large-v3"
MODEL_MEDIUM = "medium"
MODEL_SMALL = "small"

# --- Idioma -----------------------------------------------------------------
# Rótulo exibido na UI -> código passado ao Whisper (None = detecção automática).
LANGUAGE_OPTIONS: dict[str, str | None] = {
    "Português (pt-BR)": "pt",
    "Detecção automática": None,
    "English": "en",
}
DEFAULT_LANGUAGE_LABEL = "Português (pt-BR)"

# Rótulo para "nenhum dispositivo" nos seletores.
NO_DEVICE_LABEL = "(nenhum)"

# --- UI ---------------------------------------------------------------------
APP_TITLE = "Super Whisper"
APPEARANCE_MODE = "dark"
COLOR_THEME = "blue"
LEVEL_REFRESH_MS = 33         # ~30 fps para os medidores de nível
