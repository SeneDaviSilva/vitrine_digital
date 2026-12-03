from typing import List, Optional, Set, Tuple
from uuid import UUID, uuid4

import pytest

from src.application.use_cases.cardapio.gerar_cardapio import GerarCardapioUseCase
from src.domain.entities.cardapio import (
    ConfiguracaoCardapio,
    FormatoCardapio,
    TemaCardapio,
)
from src.domain.entities.loja import Loja
from src.domain.entities.produto import Produto
from src.domain.exceptions import DadosInvalidosError
from src.domain.services.cardapio_renderer import CardapioRendererPort


class FakeLojaRepository:
    def __init__(self, lojas: Optional[List[Loja]] = None) -> None:
        self._lojas = {loja.id: loja for loja in (lojas or []) if loja.id}

    def buscar_por_id(self, loja_id: UUID) -> Optional[Loja]:
        return self._lojas.get(loja_id)


class FakeProdutoRepository:
    def __init__(
        self,
        produtos: Optional[List[Produto]] = None,
        ocultos: Optional[Set[UUID]] = None,
    ) -> None:
        self._produtos = produtos or []
        self._ocultos = ocultos or set()

    def listar_por_loja(self, loja_id: UUID, apenas_visiveis: bool = True) -> List[Produto]:
        itens = [p for p in self._produtos if p.loja_id == loja_id]
        if apenas_visiveis:
            itens = [p for p in itens if p.id not in self._ocultos]
        return itens


class FakeCardapioRenderer(CardapioRendererPort):
    def __init__(self) -> None:
        self.chamadas: List[Tuple[Loja, List[Produto], ConfiguracaoCardapio, str]] = []

    def gerar_imagens(
        self,
        loja: Loja,
        produtos: List[Produto],
        config: ConfiguracaoCardapio,
        url_vitrine: str = "",
    ) -> List[bytes]:
        self.chamadas.append((loja, produtos, config, url_vitrine))
        return [b"fake-png-bytes"]


def _criar_loja(categorias_ordem: Optional[List[str]] = None) -> Loja:
    return Loja(
        id=uuid4(),
        vendedor_id=uuid4(),
        nome_loja="Cafeteria Central",
        whatsapp="11999999999",
        categorias_ordem=categorias_ordem or [],
    )


def _criar_produto(
    loja_id: UUID,
    nome: str,
    categoria: str,
    preco: float = 15.0,
) -> Produto:
    return Produto(
        id=uuid4(),
        loja_id=loja_id,
        nome=nome,
        preco=preco,
        categoria=categoria,
        descricao="Descrição de teste",
    )


def test_gerar_cardapio_filtra_e_ordena_por_categorias_da_loja() -> None:
    loja = _criar_loja(categorias_ordem=["Bebidas", "Salgados"])
    assert loja.id is not None

    p_salgado = _criar_produto(loja.id, "Coxinha", "Salgados", 7.50)
    p_bebida_b = _criar_produto(loja.id, "Suco Natural", "Bebidas", 9.00)
    p_bebida_a = _criar_produto(loja.id, "Café Coado", "Bebidas", 5.00)
    p_nao_selecionado = _criar_produto(loja.id, "Bolo de Cenoura", "Doces", 12.00)

    assert p_salgado.id and p_bebida_b.id and p_bebida_a.id and p_nao_selecionado.id

    renderer = FakeCardapioRenderer()
    use_case = GerarCardapioUseCase(
        loja_repo=FakeLojaRepository([loja]),
        produto_repo=FakeProdutoRepository([p_salgado, p_bebida_b, p_bebida_a, p_nao_selecionado]),
        renderer=renderer,
    )

    config = ConfiguracaoCardapio(
        titulo="Cardápio de Hoje",
        formato=FormatoCardapio.FEED,
        tema=TemaCardapio.ESCURO_GOURMET,
    )

    imagens = use_case.executar(
        loja_id=loja.id,
        produto_ids=[p_salgado.id, p_bebida_b.id, p_bebida_a.id],
        config=config,
        url_vitrine="https://vitrine-digital.streamlit.app/?loja=abc",
    )

    assert imagens == [b"fake-png-bytes"]
    assert len(renderer.chamadas) == 1
    _, produtos_renderizados, config_usada, url_usada = renderer.chamadas[0]
    assert [p.nome for p in produtos_renderizados] == ["Café Coado", "Suco Natural", "Coxinha"]
    assert config_usada.titulo == "Cardápio de Hoje"
    assert url_usada == "https://vitrine-digital.streamlit.app/?loja=abc"


def test_gerar_cardapio_falha_quando_lista_produtos_vazia() -> None:
    loja = _criar_loja()
    assert loja.id is not None

    use_case = GerarCardapioUseCase(
        loja_repo=FakeLojaRepository([loja]),
        produto_repo=FakeProdutoRepository([]),
        renderer=FakeCardapioRenderer(),
    )

    with pytest.raises(DadosInvalidosError, match="Selecione ao menos um produto"):
        use_case.executar(loja_id=loja.id, produto_ids=[])


def test_gerar_cardapio_falha_quando_loja_inexistente() -> None:
    use_case = GerarCardapioUseCase(
        loja_repo=FakeLojaRepository([]),
        produto_repo=FakeProdutoRepository([]),
        renderer=FakeCardapioRenderer(),
    )

    with pytest.raises(DadosInvalidosError, match="Loja não encontrada"):
        use_case.executar(loja_id=uuid4(), produto_ids=[uuid4()])


def test_gerar_cardapio_ignora_produtos_indisponiveis() -> None:
    loja = _criar_loja()
    assert loja.id is not None
    p_oculto = _criar_produto(loja.id, "Item Pausado", "Geral")
    assert p_oculto.id is not None

    use_case = GerarCardapioUseCase(
        loja_repo=FakeLojaRepository([loja]),
        produto_repo=FakeProdutoRepository([p_oculto], ocultos={p_oculto.id}),
        renderer=FakeCardapioRenderer(),
    )

    with pytest.raises(DadosInvalidosError, match="Nenhum produto disponível"):
        use_case.executar(loja_id=loja.id, produto_ids=[p_oculto.id])