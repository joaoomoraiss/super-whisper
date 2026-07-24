# Super Whisper — Contexto para Agentes

> Documento de onboarding rápido para agentes de IA. Descreve **o que é**, **como
> funciona** e **onde mexer** neste projeto. Leia isto antes de editar código.

## O que é

Aplicação **desktop para Windows** (Python 3.10+) com **UI CustomTkinter de 2 abas**:

**Aba "Gravar":**
1. Grava **microfone + áudio do desktop (loopback WASAPI)** simultaneamente,
   **misturados em um único WAV mono**, com medidores de nível ao vivo e botões
   **Gravar / Pausar / Finalizar** + seletores de dispositivo e idioma.
2. Ao **finalizar**, transcreve o áudio **localmente** com **faster-whisper** e
   salva em `Documentos/super-whisper/transcription-NNN/` (`audio.wav` +
   `transcription.md`).

**Aba "Transcrever arquivo":**
3. Escolhe um **arquivo de áudio existente** (wav/mp3/m4a/flac/…), transcreve, exibe
   o texto na própria aba e salva `<arquivo>-transcricao.md` ao lado do original.

Ambas usam o mesmo `ProgressDialog` (popup de progresso real + cancelar) e o mesmo
lançador `MainWindow._launch_transcription`. O modelo Whisper é escolhido
**automaticamente pela RAM** da máquina.

## Decisões de design fixas (não mudar sem pedido)

| Item | Valor |
|---|---|
| Plataforma | **Windows apenas** (loopback via `soundcard`) |
| Faixas de áudio | mic + desktop **misturados em 1 WAV** (não separados) |
| Formato | WAV **mono, 48 kHz, PCM_16** |
| UI | **CustomTkinter**, tema escuro |
| Engine | **faster-whisper**, `device="cpu"`, `compute_type="int8"` |
| Modelo por RAM | `≥30 GiB`→`large-v3`; `≥15 GiB`→`medium`; `<15 GiB`→`small` |
| Momento da transcrição | **depois** de finalizar (não ao vivo) |
| Idioma | UI: padrão **pt-BR**, + detecção automática + inglês |

**Fora de escopo (YAGNI):** transcrição ao vivo, GPU/CUDA, faixas separadas,
macOS/Linux, diarização, formatos comprimidos.

## Mapa de arquivos

```
super_whisper/
├── app.py                    # entry point -> MainWindow().mainloop()
├── config.py                 # TODAS as constantes (taxas, limiares RAM, idiomas, nomes)
├── audio/
│   ├── devices.py            # enumeração de dispositivos (wrapper soundcard)
│   └── recorder.py           # AudioRecorder + funções puras mix_blocks/rms/_to_mono
├── transcription/
│   ├── model_selector.py     # select_model_for_ram / auto_select_model (psutil)
│   ├── model_info.py         # repo/cache/tamanho/is_cached do modelo (para a UI)
│   └── transcriber.py        # WhisperTranscriber (faster-whisper lazy)
├── storage/
│   └── session.py            # pastas Documentos/super-whisper + geração do Markdown
└── ui/
    ├── main_window.py        # MainWindow: CTkTabview (Gravar + Transcrever arquivo)
    ├── progress_dialog.py    # ProgressDialog: barra indeterminada+cronômetro / download% / transcrição%
    └── widgets.py            # LevelMeter
run.py                        # atalho: python run.py
tests/                        # pytest da lógica pura (21 testes)
docs/superpowers/             # spec (design) + plan (implementação)
```

**Regra de dependências:** `audio`, `transcription`, `storage` **não conhecem** a UI.
A `ui` importa os três. A comunicação com a thread da UI é **sempre** marshalada via
`widget.after(...)`.

## Interfaces principais (assinaturas)

```python
# transcription/model_selector.py
select_model_for_ram(total_bytes: int) -> str          # "large-v3" | "medium" | "small"
auto_select_model() -> str                              # detecta RAM via psutil

# storage/session.py
resolve_documents_dir() -> Path                         # registro Windows -> fallback ~/Documents
superwhisper_base(documents_dir=None) -> Path           # cria Documentos/super-whisper
next_transcription_dir(base: Path) -> Path              # cria transcription-NNN livre
create_session_dir(documents_dir=None) -> Path          # atalho base + next
format_timestamp(seconds: float) -> str                 # "HH:MM:SS"
TranscriptionMeta(title, started_at, duration_seconds, model, language, cancelled=False)
render_transcription_md(meta, segments) -> str
write_transcription_md(session_dir, meta, segments) -> Path

# audio/devices.py  (Device = dataclass(id: str, name: str))
list_input_devices() -> list[Device]
list_loopback_devices() -> list[Device]                 # speakers graváveis por loopback
default_input() / default_loopback() -> Device | None
get_input_microphone(id) / get_loopback_microphone(id)  # objetos soundcard

# audio/recorder.py
mix_blocks(a, b) -> np.ndarray                           # soma + clip [-1,1]  (PURA)
rms(block) -> float                                      # nível 0..~1        (PURA)
class AudioRecorder(sample_rate, block_frames, on_level, on_error):
    start(wav_path, input_id, loopback_id) -> None       # ao menos 1 fonte != None
    pause() / resume() / toggle_pause()
    stop() -> float                                      # retorna duração (s)
    duration_seconds() -> float                          # conta só frames escritos (respeita pausa)
    is_recording / is_paused (props)
    # on_level(mic_rms, desk_rms); on_error(source, message)

# transcription/transcriber.py
class WhisperTranscriber(model_name, device="cpu", compute_type="int8"):
    load(on_status=None, on_download=None)               # baixa (com progresso) + carrega (lazy)
    transcribe(wav_path, language, on_progress, on_segment, on_status, on_download, cancel_event)
        -> TranscriptionResult(segments, language, duration, cancelled)
    # language: "pt" | "en" | None(auto)
    # on_download(current_bytes, total_bytes): progresso real do download do modelo
    #   via huggingface_hub.snapshot_download + tqdm customizado (_download_tqdm_class)

# ui/progress_dialog.py — ProgressDialog(master, title)  [métodos thread-safe]
#   set_status(text)                  -> barra INDETERMINADA animada + cronômetro
#   set_download_progress(cur, total) -> barra DETERMINADA "Baixando modelo… X%"
#   set_progress(fraction)            -> barra DETERMINADA "Transcrevendo… X%"
#   append_segment_text(text) / finish(msg) / close(); cancel_event (threading.Event)
```

## Fluxo de execução (happy path)

1. `run.py` → `app.main()` → `MainWindow()` (escolhe o modelo por RAM já no `__init__`).
2. `_refresh_devices()` popula os menus (mapas `label -> device_id`; `(nenhum)` → `None`).
3. **Gravar** (`_on_record`): cria `transcription-NNN`, chama
   `recorder.start(wav, input_id, loopback_id)`.
   - Recorder sobe 1 thread de captura por fonte + 1 thread de escrita/mixagem.
   - Capturas empurram blocos mono para filas; a escrita mistura (`mix_blocks`),
     grava no WAV e chama `on_level`.
   - `_tick_ui()` (loop `after` ~30 fps) lê `self._levels` e a `duration_seconds()`
     e atualiza medidores + cronômetro.
4. **Pausar** (`_on_pause`): recorder para de **escrever** (medidores seguem vivos);
   `duration_seconds()` não avança.
5. **Finalizar** (`_on_stop`): `recorder.stop()` fecha o WAV e devolve a duração.
   Se `< 0,5 s`, ignora. Senão chama `_start_transcription`.
6. `_launch_transcription(audio_path, language, md_path, title, known_duration, started_at, result_textbox, on_finally)`
   (compartilhado pelas duas abas): abre `ProgressDialog`, roda
   `WhisperTranscriber.transcribe` numa **thread**. Callbacks atualizam o popup
   (thread-safe via `after`): `on_status`→indeterminada, `on_download`→download%,
   `on_progress`→transcrição%. `dialog.cancel_event` interrompe a iteração.
7. Ao terminar (`_on_transcription_done`, marshalado via `after`): renderiza e escreve
   o `.md` em `md_path`, preenche o textbox de resultado (aba arquivo), atualiza o
   popup e chama `on_finally`. Erro → `_on_transcription_error` (áudio preservado).
   Flag `self._busy` impede transcrições concorrentes.

**Aba "Transcrever arquivo":** `_on_pick_file` (filedialog) define `self._file_path`;
`_on_transcribe_file` chama o mesmo `_launch_transcription` com `md_path =
<arquivo>-transcricao.md` ao lado do original e `result_textbox=True` para exibir o
texto final na aba.

## Modelo de threads (importante)

- **Thread principal:** só a GUI (Tk/CustomTkinter). Nunca bloquear.
- **Threads de captura:** 1 por fonte ativa; leem do dispositivo em blocos.
- **Thread de escrita/mixagem:** consome filas, mistura, escreve WAV, reporta níveis.
  A fonte "primária" (mic se presente, senão desktop) define o ritmo; a secundária
  alinha frouxamente (nowait + zeros no timeout). Filas têm `maxsize` com
  drop-oldest para não acumular latência. Pequeno drift em gravações longas é
  aceito de propósito.
- **Thread de transcrição:** roda o faster-whisper; cancelamento cooperativo por
  `threading.Event` checado a cada segmento.

Qualquer atualização de widget vinda de thread de trabalho **precisa** passar por
`after(...)` (o `ProgressDialog` já embrulha todos os métodos públicos assim).

## Saída em disco

```
Documentos/super-whisper/
└── transcription-001/
    ├── audio.wav          # mono 48kHz PCM_16 (mic+desktop mixados)
    └── transcription.md   # cabeçalho + segmentos [HH:MM:SS → HH:MM:SS] texto
```

Cabeçalho do `.md`: título (nome da pasta), data/hora, duração, modelo, idioma
(detectado ou forçado) e flag de cancelamento se aplicável.

## Onde mudar coisas comuns

| Quero… | Vá em… |
|---|---|
| Ajustar limiares de RAM / nomes de modelo | `config.py` (`RAM_*_THRESHOLD`, `MODEL_*`) |
| Mudar taxa/formato de áudio | `config.py` (`SAMPLE_RATE`, `WAV_SUBTYPE`, `BLOCK_FRAMES`) |
| Adicionar idioma | `config.py` (`LANGUAGE_OPTIONS`) |
| Mexer na lógica de mixagem/níveis | `audio/recorder.py` (`mix_blocks`, `rms`, `_writer_loop`) |
| Trocar engine/params do Whisper | `transcription/transcriber.py` |
| Mudar layout/estados da janela | `ui/main_window.py` (`STATE_*`, `_build_*`) |
| Formato do Markdown | `storage/session.py` (`render_transcription_md`) |
| Local da pasta de saída | `storage/session.py` (`resolve_documents_dir`) |

## Como rodar / testar

```powershell
pip install -r requirements.txt   # customtkinter, SoundCard, soundfile, numpy, faster-whisper, psutil
python run.py                     # abre a UI
python -m pytest -q               # 21 testes de lógica pura (precisa: pytest, numpy)
```

## Armadilhas / notas para o próximo agente

- **1ª execução baixa o modelo** do faster-whisper para
  **`<Documentos>/super-whisper/models/`** (`storage.session.models_dir()` →
  `model_info.models_root()`), **não** no cache global do HF. Isso é feito passando
  `cache_dir=` ao `snapshot_download` e `download_root=` ao `WhisperModel`. Precisa de
  internet só nessa vez. O download é **preguiçoso** (na 1ª transcrição) OU acionável
  pelo botão **"Baixar modelo agora"** no cabeçalho. O painel do cabeçalho
  (`_update_model_status`) mostra nome, tamanho, se já está baixado e o caminho local;
  o popup exibe o mesmo via `dialog.set_model_info(model_info.describe_lines(...))`.
- **Dois layouts de cache do HF:** no Linux os arquivos reais ficam em `blobs/` e
  `snapshots/` tem symlinks; no Windows os arquivos vão direto para `snapshots/`.
  Por isso `model_info.size_on_disk()` soma arquivos regulares **ignorando symlinks**
  (evita contar em dobro) e `model_bin_path()` procura o `model.bin` recursivamente.
  Não voltar a somar só `blobs/` — no Windows daria 0 B.
- **Empacotamento:** `super-whisper.spec` + `build_exe.ps1` geram
  `dist/SuperWhisper/SuperWhisper.exe` (one-folder, ~243 MB). O `onnxruntime` é
  coletado de forma **cirúrgica** (só `collect_dynamic_libs` + dados, sem
  `collect_all`): `onnxruntime.tools.*` incha o build e dispara um bug do módulo `dis`
  do **Python 3.10.0** durante a análise do PyInstaller. Se voltar a falhar com
  `IndexError: tuple index out of range` em `dis.py`, é esse bug — não use
  `collect_all("onnxruntime")`.
- **`soundcard`, `customtkinter`, `faster-whisper` são importados de forma lazy** em
  alguns módulos para não travar quem só usa a lógica pura (por isso os testes rodam
  sem essas libs pesadas).
- **Áudio ao vivo, GUI e transcrição real só podem ser validados numa máquina Windows
  com hardware de áudio** — não em CI headless.
- **Loopback do desktop** usa `soundcard.get_microphone(speaker_id, include_loopback=True)`;
  não depende de "Stereo Mix".
- Não introduzir chamadas de widget fora da thread principal sem `after`.
- O faster-whisper **reamostra para 16 kHz internamente**; por isso gravamos em
  48 kHz sem downsample manual.

## Referências

- Design/spec: `docs/superpowers/specs/2026-07-23-super-whisper-design.md`
- Plano de implementação: `docs/superpowers/plans/2026-07-23-super-whisper.md`
