from abc import ABC, abstractmethod
from typing import List

from src.domain.entities.cardapio import ConfiguracaoCardapio
from src.domain.entities.loja import Loja
from src.domain.entities.produto import Produto


class CardapioRendererPort(ABC):
    @abstractmethod
    def gerar_imagens(
        self,
        loja: Loja,
        produtos: List[Produto],
        config: ConfiguracaoCardapio,
        url_vitrine: str = "",
    ) -> List[bytes]:
        """Renderiza uma ou mais páginas do cardápio em bytes PNG."""
        raise NotImplementedError