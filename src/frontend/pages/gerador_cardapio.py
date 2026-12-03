import io
import math
import re
import zipfile
from typing import Dict, List
from uuid import UUID

import streamlit as st

from src.application.use_cases.cardapio.gerar_cardapio import GerarCardapioUseCase
from src.domain.entities.cardapio import (
    ConfiguracaoCardapio,
    FormatoCardapio,
    TemaCardapio,
)
from src.domain.entities.loja import Loja
from src.domain.entities.produto import Produto
from src.domain.exceptions import DomainError
from src.domain.repositories.produto_repository import ProdutoRepository


def _slug_arquivo(texto: str) -> str:
    limpo = re.sub(r"[^a-zA-Z0-9_-]+", "_", (texto or "cardapio").strip().lower())
    return limpo.strip("_") or "cardapio"


def _criar_zip_paginas(imagens: List[bytes], prefixo: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, png_bytes in enumerate(imagens, start=1):
            zf.writestr(f"{prefixo}_pagina_{idx}.png", png_bytes)
    return buffer.getvalue()


def _ordenar_categorias(loja: Loja, categorias: List[str]) -> List[str]:
    if loja.categorias_ordem:
        ordenadas = [c for c in loja.categorias_ordem if c in categorias]
        for cat in sorted(categorias):
            if cat not in ordenadas:
                ordenadas.append(cat)
        return ordenadas
    return sorted(categorias)


def render_gerador_cardapio(
    loja: Loja,
    produto_repo: ProdutoRepository,
    gerar_cardapio_uc: GerarCardapioUseCase,
    url_vitrine: str = "",
) -> None:
    if not loja.id:
        st.error("Loja inválida.")
        return

    st.markdown("### Gerador de Cardápio (PNG)")
    st.caption(
        "Selecione as categorias e os produtos desejados para gerar imagens prontas "
        "para Status do WhatsApp, Instagram Stories ou envio direto."
    )

    produtos_ativos = produto_repo.listar_por_loja(loja_id=loja.id, apenas_visiveis=True)
    if not produtos_ativos:
        st.info("Cadastre e deixe ativo ao menos um produto na aba de Produtos para gerar o cardápio.")
        return

    por_categoria: Dict[str, List[Produto]] = {}
    for prod in produtos_ativos:
        por_categoria.setdefault(prod.categoria, []).append(prod)

    categorias_ordenadas = _ordenar_categorias(loja, list(por_categoria.keys()))

    st.markdown("**1. Selecione as Categorias**")
    try:
        cats_escolhidas = st.pills(
            "Categorias do cardápio",
            options=categorias_ordenadas,
            default=categorias_ordenadas,
            selection_mode="multi",
            format_func=lambda c: f"{c} ({len(por_categoria[c])})",
            label_visibility="collapsed",
            key=f"cardapio_cats_{loja.id}",
        )
    except AttributeError:
        cats_escolhidas = st.multiselect(
            "Categorias do cardápio",
            options=categorias_ordenadas,
            default=categorias_ordenadas,
            format_func=lambda c: f"{c} ({len(por_categoria[c])})",
            label_visibility="collapsed",
            key=f"cardapio_cats_{loja.id}",
        )

    categorias_filtradas = [c for c in categorias_ordenadas if c in (cats_escolhidas or [])]
    if not categorias_filtradas:
        st.warning("Selecione ao menos uma categoria acima.")
        return

    produtos_disponiveis: List[Produto] = []
    for cat in categorias_filtradas:
        produtos_disponiveis.extend(
            sorted(por_categoria[cat], key=lambda item: item.nome.lower())
        )

    mapa_produtos: Dict[UUID, Produto] = {
        p.id: p for p in produtos_disponiveis if p.id is not None
    }
    todos_ids = list(mapa_produtos.keys())

    st.markdown("**2. Escolha os Produtos**")
    ids_selecionados: List[UUID] = st.multiselect(
        "Produtos incluídos no cardápio",
        options=todos_ids,
        default=todos_ids,
        format_func=lambda pid: (
            f"{mapa_produtos[pid].nome} — R$ {mapa_produtos[pid].preco:.2f} ({mapa_produtos[pid].categoria})"
        ),
        label_visibility="collapsed",
        key=f"cardapio_prods_{loja.id}_{'_'.join(categorias_filtradas)}",
    )

    st.divider()
    st.markdown("**3. Personalize o Visual**")

    c1, c2 = st.columns(2)
    with c1:
        titulo = st.text_input(
            "Título do Cardápio",
            value="Cardápio",
            max_chars=40,
            key=f"cardapio_titulo_{loja.id}",
        )
        formato = st.selectbox(
            "Formato da Imagem",
            options=list(FormatoCardapio),
            format_func=lambda f: f.rotulo,
            key=f"cardapio_formato_{loja.id}",
        )
    with c2:
        subtitulo = st.text_input(
            "Subtítulo (opcional)",
            placeholder="Ex.: Pronta entrega • Encomendas",
            max_chars=60,
            key=f"cardapio_subtitulo_{loja.id}",
        )
        tema = st.selectbox(
            "Tema de Cores",
            options=list(TemaCardapio),
            format_func=lambda t: t.rotulo,
            key=f"cardapio_tema_{loja.id}",
        )

    op1, op2 = st.columns(2)
    with op1:
        exibir_descricao = st.checkbox(
            "Exibir descrição dos produtos",
            value=True,
            key=f"cardapio_desc_{loja.id}",
        )
    with op2:
        exibir_qrcode = st.checkbox(
            "Exibir QR Code da vitrine no rodapé",
            value=bool(url_vitrine),
            disabled=not bool(url_vitrine),
            key=f"cardapio_qr_{loja.id}",
        )

    qtd_selecionados = len(ids_selecionados)
    if qtd_selecionados > 0:
        total_pags = math.ceil(qtd_selecionados / formato.max_itens_por_pagina)
        st.caption(
            f"{qtd_selecionados} produto(s) selecionado(s) • "
            f"Serão geradas **{total_pags} página(s)** (até {formato.max_itens_por_pagina} itens por imagem)."
        )

    chave_estado = f"cardapio_pngs_{loja.id}"

    if st.button("Gerar Cardápio em PNG", type="primary", use_container_width=True):
        try:
            config = ConfiguracaoCardapio(
                titulo=titulo,
                subtitulo=subtitulo,
                formato=formato,
                tema=tema,
                exibir_descricao=exibir_descricao,
                exibir_qrcode=exibir_qrcode and bool(url_vitrine),
            )
            with st.spinner("Renderizando imagens do cardápio..."):
                imagens = gerar_cardapio_uc.executar(
                    loja_id=loja.id,
                    produto_ids=ids_selecionados,
                    config=config,
                    url_vitrine=url_vitrine,
                )
            st.session_state[chave_estado] = {
                "imagens": imagens,
                "prefixo": _slug_arquivo(f"{loja.nome_loja}_{config.titulo}"),
            }
        except DomainError as err:
            st.error(str(err))

    resultado = st.session_state.get(chave_estado)
    if resultado and resultado.get("imagens"):
        imagens_geradas: List[bytes] = resultado["imagens"]
        prefixo_arquivo: str = resultado["prefixo"]

        st.divider()
        st.markdown("#### Pré-visualização e Download")

        if len(imagens_geradas) > 1:
            zip_bytes = _criar_zip_paginas(imagens_geradas, prefixo_arquivo)
            st.download_button(
                label=f"Baixar Todas as {len(imagens_geradas)} Páginas (.ZIP)",
                data=zip_bytes,
                file_name=f"{prefixo_arquivo}.zip",
                mime="application/zip",
                type="primary",
                use_container_width=True,
                key=f"dl_zip_{loja.id}",
            )

        cols = st.columns(min(len(imagens_geradas), 2))
        for idx, png_bytes in enumerate(imagens_geradas, start=1):
            col = cols[(idx - 1) % len(cols)]
            with col:
                st.image(
                    png_bytes,
                    caption=f"Página {idx} de {len(imagens_geradas)}",
                    use_container_width=True,
                )
                st.download_button(
                    label=f"Baixar Página {idx} (.PNG)",
                    data=png_bytes,
                    file_name=f"{prefixo_arquivo}_p{idx}.png",
                    mime="image/png",
                    use_container_width=True,
                    key=f"dl_png_{loja.id}_{idx}",
                )