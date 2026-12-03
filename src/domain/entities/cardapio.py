from dataclasses import dataclass
from enum import Enum
from typing import Tuple

from src.domain.exceptions import DadosInvalidosError


class FormatoCardapio(Enum):
    STORIES = "stories"
    FEED = "feed"

    @property
    def dimensoes(self) -> Tuple[int, int]:
        if self == FormatoCardapio.STORIES:
            return (1080, 1920)
        return (1080, 1350)

    @property
    def largura(self) -> int:
        return self.dimensoes[0]

    @property
    def altura(self) -> int:
        return self.dimensoes[1]

    @property
    def max_itens_por_pagina(self) -> int:
        if self == FormatoCardapio.STORIES:
            return 8
        return 6

    @property
    def rotulo(self) -> str:
        if self == FormatoCardapio.STORIES:
            return "Stories / Status WhatsApp (1080x1920)"
        return "Feed / Envio Direto (1080x1350)"


@dataclass(frozen=True)
class PaletaCores:
    nome: str
    fundo: str
    card: str
    borda: str
    texto_primario: str
    texto_secundario: str
    destaque: str
    texto_destaque: str


class TemaCardapio(Enum):
    CLARO_MINIMALISTA = "claro_minimalista"
    ESCURO_GOURMET = "escuro_gourmet"
    QUENTE_ALIMENTOS = "quente_alimentos"

    @property
    def paleta(self) -> PaletaCores:
        paletas = {
            TemaCardapio.CLARO_MINIMALISTA: PaletaCores(
                nome="Claro Minimalista",
                fundo="#F8FAFC",
                card="#FFFFFF",
                borda="#E2E8F0",
                texto_primario="#0F172A",
                texto_secundario="#475569",
                destaque="#EA1D2C",
                texto_destaque="#FFFFFF",
            ),
            TemaCardapio.ESCURO_GOURMET: PaletaCores(
                nome="Escuro Gourmet",
                fundo="#121214",
                card="#1E1E24",
                borda="#2E2E36",
                texto_primario="#F8FAFC",
                texto_secundario="#A1A1AA",
                destaque="#F59E0B",
                texto_destaque="#121214",
            ),
            TemaCardapio.QUENTE_ALIMENTOS: PaletaCores(
                nome="Quente / Alimentos",
                fundo="#FFFBEB",
                card="#FFFFFF",
                borda="#FDE68A",
                texto_primario="#1C1917",
                texto_secundario="#57534E",
                destaque="#DC2626",
                texto_destaque="#FFFFFF",
            ),
        }
        return paletas[self]

    @property
    def rotulo(self) -> str:
        return self.paleta.nome


@dataclass
class ConfiguracaoCardapio:
    titulo: str = "Cardápio"
    subtitulo: str = ""
    formato: FormatoCardapio = FormatoCardapio.STORIES
    tema: TemaCardapio = TemaCardapio.CLARO_MINIMALISTA
    exibir_descricao: bool = True
    exibir_qrcode: bool = True

    def __post_init__(self) -> None:
        self.titulo = (self.titulo or "").strip() or "Cardápio"
        if len(self.titulo) > 40:
            raise DadosInvalidosError("O título do cardápio deve ter no máximo 40 caracteres.")

        self.subtitulo = (self.subtitulo or "").strip()
        if len(self.subtitulo) > 60:
            raise DadosInvalidosError("O subtítulo do cardápio deve ter no máximo 60 caracteres.")

        if not isinstance(self.formato, FormatoCardapio):
            raise DadosInvalidosError("Formato de cardápio inválido.")

        if not isinstance(self.tema, TemaCardapio):
            raise DadosInvalidosError("Tema de cardápio inválido.")