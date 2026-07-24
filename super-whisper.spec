# -*- mode: python ; coding: utf-8 -*-
"""Spec do PyInstaller para o Super Whisper.

Gera uma pasta ``dist/SuperWhisper/`` com ``SuperWhisper.exe`` dentro.

Usamos build em **pasta** (one-folder) em vez de arquivo único (one-file) de
propósito: as dependências nativas (ctranslate2, onnxruntime, av) somam centenas
de MB, e o modo one-file teria que extrair tudo em disco a cada execução,
deixando a abertura do app muito lenta.

Build:  pyinstaller super-whisper.spec --noconfirm
"""

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

# Pacotes com dados/binários nativos que o PyInstaller não descobre sozinho.
_PACKAGES = (
    "customtkinter",    # temas e assets .json da UI
    "faster_whisper",   # assets do modelo/tokenizer
    "ctranslate2",      # runtime nativo do Whisper
    "av",               # decodificação de áudio (PyAV/ffmpeg)
    "tokenizers",
    "soundcard",        # captura WASAPI
    "soundfile",        # libsndfile (escrita de WAV)
    "huggingface_hub",  # download do modelo
)

datas, binaries, hiddenimports = [], [], []
for _pkg in _PACKAGES:
    _d, _b, _h = collect_all(_pkg)
    datas += _d
    binaries += _b
    hiddenimports += _h

# onnxruntime: coletamos SÓ o runtime nativo (usado pelo VAD do faster-whisper).
# Um ``collect_all`` aqui arrastaria ``onnxruntime.tools.*`` — centenas de módulos de
# desenvolvimento que não usamos, que incham o build e que ainda por cima disparam um
# bug do módulo ``dis`` no Python 3.10.0 durante a análise do PyInstaller.
binaries += collect_dynamic_libs("onnxruntime")
datas += collect_data_files(
    "onnxruntime",
    excludes=["**/tools/**", "**/transformers/**", "**/quantization/**", "**/datasets/**"],
)
hiddenimports += [
    "onnxruntime",
    "onnxruntime.capi",
    "onnxruntime.capi._pybind_state",
    "onnxruntime.capi.onnxruntime_inference_collection",
]

# soundcard/soundfile usam cffi em tempo de execução.
hiddenimports += ["_cffi_backend"]

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Bibliotecas pesadas que não usamos — cortam bastante do tamanho final.
    excludes=[
        "matplotlib", "pandas", "scipy", "PyQt5", "PyQt6", "PySide2", "PySide6",
        "IPython", "notebook", "torch", "torchaudio", "transformers", "pytest",
        # Ferramentas de dev do onnxruntime — não usadas em runtime (ver nota acima).
        "onnxruntime.tools", "onnxruntime.transformers", "onnxruntime.quantization",
        "onnxruntime.training", "onnxruntime.capi.onnxruntime_validation",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SuperWhisper",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # app de janela: sem console preto atrás
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SuperWhisper",
)
