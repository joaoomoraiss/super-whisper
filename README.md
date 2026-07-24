# Super Whisper 🎙️

Gravador de reuniões para **Windows** que captura **microfone + áudio do desktop**
misturados em um único arquivo e, ao finalizar, gera a **transcrição local** com o
Whisper (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)) — tudo com
uma interface escura e moderna.

## Recursos

- 🎧 Captura simultânea do **microfone** e do **áudio do desktop** (loopback WASAPI,
  sem precisar de "Stereo Mix" nem drivers extras).
- 📊 Interface CustomTkinter com **medidores de nível ao vivo** e controles de
  **Gravar / Pausar / Finalizar**.
- ⚙️ **Seletores** de dispositivo de entrada, de áudio do desktop e de **idioma**
  (padrão pt-BR, com detecção automática e inglês).
- 🧠 **Escolha automática do modelo Whisper pela RAM** da máquina:
  - `≥ 30 GiB` → `large-v3`
  - `≥ 15 GiB` → `medium`
  - `< 15 GiB` → `small`
- 🪟 Popup de progresso **real**: barra **animada com cronômetro** enquanto o modelo
  carrega, **percentual de download** do modelo (MB) na 1ª vez, e **percentual da
  transcrição** — com texto parcial e botão de **cancelar**.
- 📄 Aba **"Transcrever arquivo"**: escolha um áudio já existente
  (wav/mp3/m4a/flac/…), veja o texto na tela e salve um `.md` ao lado do arquivo.
- 💾 Cada gravação vira uma pasta em
  `Documentos/super-whisper/transcription-NNN/` contendo **`audio.wav`** e
  **`transcription.md`**.

## Requisitos

- Windows 10/11
- Python 3.10+

## Instalação

```powershell
cd C:\Projetos\Super-whisper
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> **Primeira execução / download do modelo:** o modelo é baixado para
> **`Documentos/super-whisper/models/`** — junto das suas transcrições, não no cache
> global do Hugging Face. É necessário estar online só nesse primeiro uso de cada
> modelo. O download acontece automaticamente na 1ª transcrição; se preferir baixar
> antes, clique em **"Baixar modelo agora"** no cabeçalho. O painel do cabeçalho e o
> popup mostram **nome, tamanho, se já está baixado e o caminho local** do modelo, e a
> barra exibe o **percentual de download** (MB).

## Gerar o executável (.exe)

```powershell
.\build_exe.ps1
```

Isso gera **`dist\SuperWhisper\SuperWhisper.exe`** (~243 MB na pasta). Basta distribuir
a pasta `SuperWhisper` inteira — o `.exe` depende dos arquivos em `_internal\`.

O build é em **pasta** (one-folder) e não arquivo único de propósito: as dependências
nativas (ctranslate2, onnxruntime, PyAV) somam centenas de MB, e o modo one-file
extrairia tudo em disco a cada execução, deixando a abertura muito lenta.

> O executável **não embute o modelo Whisper** — ele é baixado no primeiro uso para
> `Documentos/super-whisper/models/`, igual à versão em Python.

## Uso

```powershell
python run.py
```

**Aba "Gravar":**

1. Escolha o **microfone** e o **áudio do desktop** (deixe `(nenhum)` para desativar
   uma das fontes).
2. Escolha o **idioma** (padrão Português).
3. Clique em **Gravar**. Os medidores mostram os níveis ao vivo; use **Pausar** e
   **Finalizar** conforme necessário.
4. Ao finalizar, abre o popup de progresso da transcrição. Ao terminar, confira a
   pasta `Documentos/super-whisper/transcription-NNN/`.

**Aba "Transcrever arquivo":**

1. Clique em **Escolher áudio…** e selecione um arquivo.
2. Escolha o idioma e clique em **Transcrever**. O texto aparece na aba e um
   `<arquivo>-transcricao.md` é salvo na mesma pasta do áudio.

## Estrutura do projeto

```
super_whisper/
├── app.py                    # entry point
├── config.py                 # constantes
├── audio/
│   ├── devices.py            # enumeração de dispositivos (soundcard)
│   └── recorder.py           # captura + mixagem + níveis + WAV
├── transcription/
│   ├── model_selector.py     # escolha do modelo por RAM
│   └── transcriber.py        # faster-whisper + progresso + cancelamento
├── storage/
│   └── session.py            # pastas de sessão + geração do Markdown
└── ui/
    ├── main_window.py        # janela principal
    ├── progress_dialog.py    # popup de progresso
    └── widgets.py            # medidor de nível
```

## Testes

A lógica pura (seleção de modelo, numeração de pastas, mixagem, Markdown) tem
cobertura de testes:

```powershell
pip install pytest numpy
python -m pytest -q
```

## Notas técnicas

- **Áudio**: WAV mono 48 kHz, 16 bits. O faster-whisper reamostra para 16 kHz
  internamente, então não há downsample manual.
- **Threads**: GUI na thread principal; uma thread de captura por fonte; uma thread
  de escrita/mixagem; uma thread de transcrição. A comunicação com a UI é sempre
  marshalada via `after`.
- **Pasta Documentos**: resolvida pelo registro do Windows (respeita OneDrive/pastas
  redirecionadas), com fallback para `~/Documents`.

## Fora de escopo (por enquanto)

Transcrição ao vivo, aceleração por GPU, faixas separadas de mic/desktop, macOS/Linux,
diarização de falantes e formatos comprimidos (FLAC/MP3).
