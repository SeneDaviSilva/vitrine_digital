from typing import Dict, List, Optional, Sequence
from uuid import UUID

from src.domain.entities.cardapio import ConfiguracaoCardapio
from src.domain.entities.loja import Loja
from src.domain.entities.produto import Produto
from src.domain.exceptions import DadosInvalidosError
from src.domain.repositories.loja_repository import LojaRepository
from src.domain.repositories.produto_repository import ProdutoRepository
from src.domain.services.cardapio_renderer import CardapioRendererPort


class GerarCardapioUseCase:
    def __init__(
        self,
        loja_repo: LojaRepository,
        produto_repo: ProdutoRepository,
        renderer: CardapioRendererPort,
    ) -> None:
        self._loja_repo = loja_repo
        self._produto_repo = produto_repo
        self._renderer = renderer

    def executar(
        self,
        loja_id: UUID,
        produto_ids: Sequence[UUID],
        config: Optional[ConfiguracaoCardapio] = None,
        url_vitrine: str = "",
    ) -> List[bytes]:
        if not produto_ids:
            raise DadosInvalidosError("Selecione ao menos um produto para gerar o cardápio.")

        loja = self._loja_repo.buscar_por_id(loja_id)
        if not loja:
            raise DadosInvalidosError("Loja não encontrada.")

        ids_desejados = set(produto_ids)
        produtos_ativos = self._produto_repo.listar_por_loja(
            loja_id=loja_id,
            apenas_visiveis=True,
        )
        selecionados = [p for p in produtos_ativos if p.id in ids_desejados]

        if not selecionados:
            raise DadosInvalidosError(
                "Nenhum produto disponível foi encontrado entre os itens selecionados."
            )

        produtos_ordenados = self._ordenar_produtos(loja, selecionados)
        config_final = config or ConfiguracaoCardapio()

        return self._renderer.gerar_imagens(
            loja=loja,
            produtos=produtos_ordenados,
            config=config_final,
            url_vitrine=(url_vitrine or "").strip(),
        )

    @staticmethod
    def _ordenar_produtos(loja: Loja, produtos: List[Produto]) -> List[Produto]:
        por_categoria: Dict[str, List[Produto]] = {}
        for produto in produtos:
            por_categoria.setdefault(produto.categoria, []).append(produto)

        todas_categorias = list(por_categoria.keys())
        if loja.categorias_ordem:
            categorias_ordenadas = [c for c in loja.categorias_ordem if c in por_categoria]
            for cat in sorted(todas_categorias):
                if cat not in categorias_ordenadas:
                    categorias_ordenadas.append(cat)
        else:
            categorias_ordenadas = sorted(todas_categorias)

        resultado: List[Produto] = []
        for cat in categorias_ordenadas:
            itens_cat = sorted(por_categoria[cat], key=lambda item: item.nome.lower())
            resultado.extend(itens_cat)

        return resultado