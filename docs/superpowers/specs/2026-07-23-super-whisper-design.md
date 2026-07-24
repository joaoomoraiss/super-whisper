# Super Whisper — Design

**Data:** 2026-07-23
**Plataforma:** Windows 10/11 (apenas)
**Linguagem:** Python 3.10+

## Objetivo

Aplicação desktop que grava simultaneamente o **microfone** e o **áudio do desktop
(loopback)**, exibe uma interface bonita mostrando os níveis de áudio ao vivo com
controles de gravar/pausar/finalizar, e ao finalizar transcreve o áudio com um modelo
**Whisper local** (faster-whisper), mostrando um popup de progresso com botão de cancelar.
Cada gravação gera uma pasta com o WAV e um `.md` da transcrição.

## Decisões de design

| Item | Escolha |
|---|---|
| Captura de áudio | Microfone + áudio do desktop **misturados em 1 arquivo WAV** |
| Interface | **CustomTkinter** (tema escuro moderno) |
| Engine Whisper | **faster-whisper** com quantização **int8** |
| Modelo por RAM | ≥30GB → `large-v3`; ≥15GB → `medium`; <15GB → `small` (com aviso) |
| Momento da transcrição | **Após finalizar** a gravação, com popup de progresso + cancelar |
| Idioma | Seletor na UI: **padrão pt-BR**, + detecção automática + inglês |
| Sistema alvo | **Windows apenas** |
| Formato de áudio | **WAV** (48kHz mono) |

## Arquitetura de captura de áudio

No Windows, capturamos **dois streams WASAPI simultâneos** usando a biblioteca
`soundcard`: o microfone selecionado e o **loopback** do dispositivo de saída
(o que sai pelos alto-falantes). O `soundcard` faz loopback nativo, sem exigir
"Stereo Mix" nem drivers de terceiros.

- Cada stream roda em sua **própria thread de captura**, ambos requisitados na mesma
  taxa (48000 Hz, mono).
- Um **mixer** soma as duas fontes com proteção contra clipping (soma e limita a
  [-1, 1]) e grava incrementalmente no arquivo WAV via `soundfile` — sem acumular
  todo o áudio em memória (importante para reuniões longas).
- Em paralelo, calculamos **RMS/pico por bloco** de cada fonte para alimentar os
  medidores de nível da interface ao vivo (~30 fps).
- **Pausar**: para de anexar áudio ao arquivo (os medidores continuam vivos).
- **Finalizar**: fecha o WAV e dispara a transcrição.
- Se uma das fontes estiver indisponível (sem mic, ou loopback não permitido), o
  recorder continua com a fonte disponível e sinaliza o estado para a UI.

O faster-whisper decodifica o WAV internamente (via PyAV, sem exigir ffmpeg instalado
separadamente) e reamostra para 16kHz por conta própria, então gravamos o arquivo final
em 48kHz mono sem downsample manual.

## Estrutura de módulos

```
super_whisper/
├── __init__.py
├── app.py                    # entry point, sobe a GUI
├── config.py                 # constantes e settings persistidos (JSON)
├── audio/
│   ├── __init__.py
│   ├── devices.py            # lista dispositivos de entrada e loopback
│   └── recorder.py           # AudioRecorder: threads, mixagem, WAV, níveis, start/pause/stop
├── transcription/
│   ├── __init__.py
│   ├── model_selector.py     # detecta RAM (psutil) e escolhe o modelo
│   └── transcriber.py        # WhisperTranscriber: faster-whisper + progresso + cancelamento
├── storage/
│   ├── __init__.py
│   └── session.py            # resolve pasta Documentos, cria super-whisper/ e transcription-NNN
└── ui/
    ├── __init__.py
    ├── main_window.py        # janela principal (controles, medidores, seletores)
    ├── progress_dialog.py    # popup de progresso da transcrição + cancelar
    └── widgets.py            # medidor de nível / waveform
```

Cada módulo tem responsabilidade única e é testável isoladamente. Áudio, transcrição,
storage e UI não se conhecem diretamente — comunicam-se por callbacks e filas
thread-safe. A UI marshala atualizações vindas de threads para a thread principal via
`widget.after(...)`.

## Modelo de threads

- **Thread principal**: apenas a GUI (CustomTkinter/Tk).
- **Threads de captura**: uma por fonte de áudio (mic, loopback), em tempo real,
  escrevendo em filas.
- **Thread de mixagem/gravação**: consome as filas, mistura, escreve no WAV e emite
  níveis para a UI.
- **Thread de transcrição**: roda o faster-whisper; reporta progresso via fila +
  `after()`. Cancelamento por `threading.Event` verificado a cada segmento.

## Detecção de RAM e escolha de modelo

`model_selector.py` usa `psutil.virtual_memory().total`:

- `>= 30 GiB` → `large-v3`
- `>= 15 GiB` → `medium`
- `<  15 GiB` → `small` (com aviso na UI)

Todos rodam com `compute_type="int8"` e `device="cpu"` por padrão (com detecção
opcional de CUDA no futuro — fora de escopo agora).

## Fluxo de transcrição

1. Ao **Gravar**: cria (se necessário) `Documentos/super-whisper/` e abre a próxima
   pasta livre `transcription-NNN` (escaneando as existentes). O WAV é gravado direto
   nela como `audio.wav`.
2. Ao **Finalizar**: fecha o WAV, abre o **popup de progresso**.
3. O faster-whisper devolve os segmentos como *generator* + `info.duration`. Mostramos
   **barra de progresso real** = `segmento.fim / duração`. O texto parcial pode ser
   exibido conforme os segmentos chegam.
4. **Cancelar** interrompe a iteração via `threading.Event`; a pasta é mantida com o
   WAV, mas sem `.md` (ou com `.md` parcial marcado como cancelado).
5. Ao terminar, `transcription-NNN/` contém `audio.wav` + `transcription.md`.

### Resolução da pasta Documentos

Usa a API de known folders do Windows (via registro
`HKCU\...\Shell Folders\Personal` ou `ctypes`/`SHGetKnownFolderPath`) para achar a
pasta Documentos real, cobrindo casos de redirecionamento (OneDrive, pastas movidas).
Fallback: `Path.home() / "Documents"`.

### Formato do transcription.md

```markdown
# Transcrição — <nome da sessão>

- **Data/hora:** 2026-07-23 14:30
- **Duração:** 00:42:15
- **Modelo:** faster-whisper large-v3 (int8)
- **Idioma:** pt (detectado / forçado)

---

[00:00:00 → 00:00:05] Texto do segmento...
[00:00:05 → 00:00:11] Texto do segmento...
...
```

## Download do modelo

O faster-whisper **baixa o modelo na 1ª execução** (cache em
`~/.cache/huggingface`). A UI mostra status "baixando modelo…" no popup; a app precisa
de internet apenas nesse primeiro uso de cada modelo.

## Dependências

- `customtkinter` — interface
- `soundcard` — captura WASAPI (mic + loopback) no Windows
- `soundfile` — escrita de WAV
- `numpy` — mixagem e cálculo de níveis
- `faster-whisper` — transcrição local
- `psutil` — detecção de RAM

## Fora de escopo (YAGNI)

- Transcrição ao vivo em tempo real
- Aceleração por GPU/CUDA
- Faixas separadas de mic e desktop
- Suporte a macOS/Linux
- Diarização de falantes
- Formatos comprimidos (FLAC/MP3)

## Critérios de sucesso

1. Ao rodar, abre janela com tema escuro, seletores de dispositivo (entrada e desktop),
   seletor de idioma e botões gravar/pausar/finalizar.
2. Durante a gravação, os medidores de nível refletem mic e desktop ao vivo.
3. Ao finalizar, um popup mostra progresso real da transcrição com botão cancelar.
4. `Documentos/super-whisper/transcription-NNN/` contém `audio.wav` + `transcription.md`.
5. O modelo é escolhido automaticamente pela RAM da máquina.
```
