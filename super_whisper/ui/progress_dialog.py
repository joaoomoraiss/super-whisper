"""Popup de progresso da transcrição.

Estados da barra:
- **indeterminado** (animado + cronômetro): enquanto o modelo é preparado/carregado
  na memória — comunica claramente que algo está acontecendo;
- **determinado** (percentual): durante o *download* do modelo (bytes) e durante a
  transcrição (segmentos).

Todos os métodos de atualização são seguros para chamar de outras threads: eles
reagendam a atualização real na thread da UI via ``after``.
"""

from __future__ import annotations

import threading
import time

import customtkinter as ctk


class ProgressDialog(ctk.CTkToplevel):
    """Janela modal de progresso da transcrição."""

    def __init__(self, master, title: str = "Transcrevendo…") -> None:
        super().__init__(master)
        self.title(title)
        self.geometry("560x440")
        self.resizable(False, False)
        self.cancel_event = threading.Event()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        self._status = ctk.CTkLabel(
            self, text="Preparando…", anchor="w", font=ctk.CTkFont(size=14, weight="bold")
        )
        self._status.grid(row=0, column=0, padx=20, pady=(20, 2), sticky="ew")

        self._bar = ctk.CTkProgressBar(self)
        self._bar.grid(row=1, column=0, padx=20, pady=(4, 2), sticky="ew")
        self._bar.set(0.0)

        self._detail = ctk.CTkLabel(self, text="", anchor="w", text_color="#8b8b8b")
        self._detail.grid(row=2, column=0, padx=20, pady=(0, 4), sticky="ew")

        # Painel de informações do modelo (repositório, tamanho, local do cache)
        self._info = ctk.CTkLabel(
            self, text="", anchor="w", justify="left", text_color="#6f6f6f",
            font=ctk.CTkFont(size=11),
        )
        self._info.grid(row=3, column=0, padx=20, pady=(0, 6), sticky="ew")

        self._textbox = ctk.CTkTextbox(self, wrap="word")
        self._textbox.grid(row=4, column=0, padx=20, pady=6, sticky="nsew")
        self._textbox.configure(state="disabled")

        self._cancel_btn = ctk.CTkButton(
            self, text="Cancelar", fg_color="#e5484d", hover_color="#c93c40",
            command=self._on_cancel,
        )
        self._cancel_btn.grid(row=5, column=0, padx=20, pady=(6, 20))

        # Estado interno da barra/cronômetro
        self._indeterminate = False
        self._base_status = "Preparando…"
        self._phase_started = time.monotonic()
        self._done = False

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.transient(master)
        self.after(100, self._raise)

        # Começa já animando, indicando atividade.
        self._go_indeterminate("Preparando…")
        self._tick_elapsed()

    def _raise(self) -> None:
        try:
            self.lift()
            self.grab_set()
        except Exception:
            pass

    # --------------------------------------------------- thread-safe (API)
    def set_status(self, text: str) -> None:
        """Fase 'ocupado' sem percentual — barra indeterminada animada + cronômetro."""
        self.after(0, lambda: self._go_indeterminate(text))

    def set_model_info(self, text: str) -> None:
        """Exibe o bloco de informações do modelo (repositório, tamanho, local)."""
        self.after(0, lambda: self._info.configure(text=text))

    def set_download_progress(self, current: int, total: int) -> None:
        """Progresso real do download do modelo (em bytes)."""
        self.after(0, lambda: self._apply_download(current, total))

    def set_progress(self, fraction: float) -> None:
        """Progresso real da transcrição (0..1)."""
        self.after(0, lambda: self._apply_progress(fraction))

    def append_segment_text(self, text: str) -> None:
        self.after(0, lambda: self._append_text(text))

    def finish(self, message: str) -> None:
        self.after(0, lambda: self._finish(message))

    def close(self) -> None:
        self.after(0, self._safe_destroy)

    # ------------------------------------------------------------- internals
    def _go_indeterminate(self, text: str) -> None:
        self._base_status = text
        self._phase_started = time.monotonic()
        if not self._indeterminate:
            self._bar.configure(mode="indeterminate")
            self._bar.start()
            self._indeterminate = True
        self._detail.configure(text="")
        self._status.configure(text=text)

    def _to_determinate(self) -> None:
        if self._indeterminate:
            self._bar.stop()
            self._bar.configure(mode="determinate")
            self._indeterminate = False

    def _apply_download(self, current: int, total: int) -> None:
        self._to_determinate()
        fraction = (current / total) if total else 0.0
        self._bar.set(max(0.0, min(1.0, fraction)))
        mb = 1024 * 1024
        self._status.configure(text=f"Baixando modelo… {int(fraction * 100)}%")
        self._detail.configure(text=f"{current / mb:.0f} MB / {total / mb:.0f} MB")

    def _apply_progress(self, fraction: float) -> None:
        self._to_determinate()
        self._bar.set(max(0.0, min(1.0, fraction)))
        self._status.configure(text=f"Transcrevendo… {int(fraction * 100)}%")
        self._detail.configure(text="")

    def _append_text(self, text: str) -> None:
        self._textbox.configure(state="normal")
        self._textbox.insert("end", text.strip() + "\n")
        self._textbox.see("end")
        self._textbox.configure(state="disabled")

    def _tick_elapsed(self) -> None:
        """Enquanto indeterminado, mostra o tempo decorrido para provar atividade."""
        if self._done:
            return
        if self._indeterminate:
            elapsed = int(time.monotonic() - self._phase_started)
            mm, ss = divmod(elapsed, 60)
            self._status.configure(text=f"{self._base_status}   ⏱ {mm:02d}:{ss:02d}")
        self.after(500, self._tick_elapsed)

    def _finish(self, message: str) -> None:
        self._done = True
        self._to_determinate()
        self._bar.set(1.0)
        self._status.configure(text=message)
        self._detail.configure(text="")
        self._cancel_btn.configure(
            text="Fechar", state="normal", fg_color="#2fbf71",
            hover_color="#28a862", command=self._safe_destroy,
        )

    def _on_cancel(self) -> None:
        self.cancel_event.set()
        self._base_status = "Cancelando…"
        self._status.configure(text="Cancelando…")
        self._cancel_btn.configure(state="disabled")

    def _safe_destroy(self) -> None:
        self._done = True
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
