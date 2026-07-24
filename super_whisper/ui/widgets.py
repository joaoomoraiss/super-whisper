"""Widgets reutilizáveis da interface."""

from __future__ import annotations

import customtkinter as ctk


class LevelMeter(ctk.CTkFrame):
    """Medidor de nível horizontal com rótulo, alimentado por valores RMS (0..1)."""

    def __init__(self, master, label: str, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.grid_columnconfigure(1, weight=1)

        self._label = ctk.CTkLabel(self, text=label, width=90, anchor="w")
        self._label.grid(row=0, column=0, padx=(10, 8), pady=8, sticky="w")

        self._bar = ctk.CTkProgressBar(self, height=16)
        self._bar.grid(row=0, column=1, padx=(0, 10), pady=8, sticky="ew")
        self._bar.set(0.0)

    def set_level(self, rms: float) -> None:
        """Atualiza a barra. Aplica um leve ganho para a faixa de voz ficar visível."""
        value = max(0.0, min(1.0, rms * 3.0))
        self._bar.set(value)

        if value > 0.85:
            color = "#e5484d"      # vermelho — perto do clip
        elif value > 0.5:
            color = "#f5a623"      # amarelo
        else:
            color = "#2fbf71"      # verde
        self._bar.configure(progress_color=color)

    def reset(self) -> None:
        self._bar.set(0.0)
