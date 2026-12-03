import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional
from uuid import UUID

from src.domain.entities.produto import Produto
from src.domain.exceptions import DadosInvalidosError
from src.domain.repositories.produto_repository import ProdutoRepository


def _normalizar_chave(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return sem_acento.strip().lower()


def _converter_preco(valor_bruto: str) -> Optional[float]:
    limpo = valor_bruto.strip()
    limpo = re.sub(r"^r\$\s*", "", limpo, flags=re.IGNORECASE).strip()
    if not limpo:
        return None

    if "," in limpo and "." in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")

    if not re.fullmatch(r"\d+(\.\d{1,2})?", limpo):
        return None

    return float(limpo)


@dataclass
class _RascunhoProduto:
    nome: str
    preco: Optional[float] = None
    categoria: Optional[str] = None
    descricao: str = ""

    def possui_campos(self) -> bool:
        return self.preco is not None or self.categoria is not None or bool(self.descricao)


class ImportarProdutosUseCase:
    _PREFIXOS_PRECO = ("preco:", "valor:")
    _PREFIXOS_CATEGORIA = ("categoria:", "cat:")
    _PREFIXOS_DESCRICAO = ("descricao:", "desc:")
    _SEPARADORES_BLOCO = re.compile(r"^[-=*_]{3,}$")

    def __init__(self, produto_repo: ProdutoRepository) -> None:
        self._produto_repo = produto_repo

    def executar(self, loja_id: UUID, texto_bruto: str) -> List[Produto]:
        if not texto_bruto or not texto_bruto.strip():
            raise DadosInvalidosError("Cole ao menos um produto para realizar a importação.")

        rascunhos = self._extrair_rascunhos(texto_bruto)
        if not rascunhos:
            raise DadosInvalidosError("Nenhum produto válido foi identificado no texto informado.")

        produtos_validados: List[Produto] = []
        for idx, item in enumerate(rascunhos, start=1):
            if item.preco is None:
                raise DadosInvalidosError(
                    f"Item {idx} ('{item.nome}'): preço inválido ou não informado. Use o formato 'Preço: 19,90'."
                )

            categoria = item.categoria.strip() if item.categoria and item.categoria.strip() else "Geral"
            produto = Produto(
                loja_id=loja_id,
                nome=item.nome.strip(),
                preco=item.preco,
                categoria=categoria,
                descricao=item.descricao.strip(),
            )
            produtos_validados.append(produto)

        inseridos: List[Produto] = []
        for produto in produtos_validados:
            salvo = self._produto_repo.salvar(produto)
            inseridos.append(salvo if salvo is not None else produto)

        return inseridos

    def _extrair_rascunhos(self, texto_bruto: str) -> List[_RascunhoProduto]:
        texto_normalizado = texto_bruto.replace("\r\n", "\n").replace("\r", "\n")
        linhas = texto_normalizado.split("\n")

        rascunhos: List[_RascunhoProduto] = []
        atual: Optional[_RascunhoProduto] = None

        for linha_bruta in linhas:
            linha = linha_bruta.strip()

            if not linha or self._SEPARADORES_BLOCO.match(linha):
                if atual is not None:
                    rascunhos.append(atual)
                    atual = None
                continue

            tipo_campo, valor_campo = self._identificar_campo(linha)

            if tipo_campo is not None:
                if atual is None:
                    raise DadosInvalidosError(
                        f"A linha '{linha}' apareceu antes do nome do produto."
                    )
                if tipo_campo == "preco":
                    preco = _converter_preco(valor_campo)
                    if preco is None:
                        raise DadosInvalidosError(
                            f"Preço inválido em '{atual.nome}': '{valor_campo}'."
                        )
                    atual.preco = preco
                elif tipo_campo == "categoria":
                    atual.categoria = valor_campo.strip()
                elif tipo_campo == "descricao":
                    atual.descricao = (
                        f"{atual.descricao} {valor_campo.strip()}".strip()
                        if atual.descricao
                        else valor_campo.strip()
                    )
                continue

            # Linha não é campo de metadado: inicia novo produto se o atual já tiver dados
            if atual is not None and atual.possui_campos():
                rascunhos.append(atual)
                atual = None

            if atual is None:
                nome_limpo = re.sub(r"^(?:[-*•]+|\d+[.)])\s*", "", linha).strip()
                atual = self._criar_rascunho_de_cabecalho(nome_limpo)
            else:
                # Linha extra logo abaixo do nome sem prefixo (ex.: descrição livre)
                atual.descricao = (
                    f"{atual.descricao} {linha}".strip() if atual.descricao else linha
                )

        if atual is not None:
            rascunhos.append(atual)

        return rascunhos

    def _identificar_campo(self, linha: str) -> tuple[Optional[str], str]:
        if ":" in linha:
            chave, resto = linha.split(":", 1)
            chave_norm = f"{_normalizar_chave(chave)}:"
            if chave_norm in self._PREFIXOS_PRECO:
                return "preco", resto.strip()
            if chave_norm in self._PREFIXOS_CATEGORIA:
                return "categoria", resto.strip()
            if chave_norm in self._PREFIXOS_DESCRICAO:
                return "descricao", resto.strip()

        if re.match(r"^r\$\s*\d", linha, flags=re.IGNORECASE):
            return "preco", linha

        return None, linha

    def _criar_rascunho_de_cabecalho(self, linha_nome: str) -> _RascunhoProduto:
        # Suporta também formato compacto em 1 linha: "Coxinha - R$ 6,50"
        match_inline = re.match(
            r"^(.+?)\s+[-–|]\s+(r\$\s*\d+(?:[.,]\d{1,2})?)$",
            linha_nome,
            flags=re.IGNORECASE,
        )
        if match_inline:
            return _RascunhoProduto(
                nome=match_inline.group(1).strip(),
                preco=_converter_preco(match_inline.group(2)),
            )
        return _RascunhoProduto(nome=linha_nome)