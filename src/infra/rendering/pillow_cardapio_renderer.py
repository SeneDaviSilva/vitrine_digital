import io
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import quote, urlsplit, urlunsplit

import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps

from src.domain.entities.cardapio import ConfiguracaoCardapio, FormatoCardapio, PaletaCores
from src.domain.entities.loja import Loja
from src.domain.entities.produto import Produto
from src.domain.services.cardapio_renderer import CardapioRendererPort


class PillowCardapioRenderer(CardapioRendererPort):
    _FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    _PADDING_LATERAL = 64
    _HEADER_TOP = 52
    _HEADER_BOTTOM = 216
    _FOOTER_HEIGHT = 148
    _FOOTER_BOTTOM_MARGIN = 48

    def __init__(self, timeout_download: float = 3.5) -> None:
        self._timeout = timeout_download
        self._font_regular_path = self._FONTS_DIR / "Lato-Regular.ttf"
        self._font_bold_path = self._FONTS_DIR / "Lato-Bold.ttf"

    def gerar_imagens(
        self,
        loja: Loja,
        produtos: List[Produto],
        config: ConfiguracaoCardapio,
        url_vitrine: str = "",
    ) -> List[bytes]:
        paleta = config.tema.paleta
        largura, altura = config.formato.dimensoes
        max_por_pagina = config.formato.max_itens_por_pagina

        paginas_produtos = [
            produtos[i : i + max_por_pagina]
            for i in range(0, len(produtos), max_por_pagina)
        ]
        total_paginas = len(paginas_produtos)

        cache_imagens = self._precarregar_imagens(loja, produtos)
        logo_url = getattr(loja, "logo_url", None)
        logo_img = cache_imagens.get(logo_url.strip()) if isinstance(logo_url, str) and logo_url.strip() else None

        qr_img: Optional[Image.Image] = None
        if config.exibir_qrcode and url_vitrine:
            qr_img = self._gerar_qrcode(url_vitrine)

        resultados_png: List[bytes] = []
        for idx_pagina, itens_pagina in enumerate(paginas_produtos, start=1):
            canvas = Image.new("RGB", (largura, altura), paleta.fundo)
            draw = ImageDraw.Draw(canvas)

            self._desenhar_cabecalho(
                canvas=canvas,
                draw=draw,
                loja=loja,
                logo_img=logo_img,
                config=config,
                paleta=paleta,
                largura=largura,
            )

            self._desenhar_grid_produtos(
                canvas=canvas,
                draw=draw,
                itens=itens_pagina,
                config=config,
                paleta=paleta,
                largura=largura,
                altura=altura,
                cache_imagens=cache_imagens,
            )

            self._desenhar_rodape(
                canvas=canvas,
                draw=draw,
                loja=loja,
                qr_img=qr_img,
                paleta=paleta,
                largura=largura,
                altura=altura,
                pagina_atual=idx_pagina,
                total_paginas=total_paginas,
            )

            buffer = io.BytesIO()
            canvas.save(buffer, format="PNG", compress_level=2)
            resultados_png.append(buffer.getvalue())

        return resultados_png

    def _precarregar_imagens(
        self,
        loja: Loja,
        produtos: List[Produto],
    ) -> Dict[str, Optional[Image.Image]]:
        urls: Set[str] = set()
        logo_url = getattr(loja, "logo_url", None)
        if isinstance(logo_url, str) and logo_url.strip():
            urls.add(logo_url.strip())

        for produto in produtos:
            foto = self._obter_url_foto(produto)
            if isinstance(foto, str) and foto.strip():
                urls.add(foto.strip())

        if not urls:
            return {}

        cache: Dict[str, Optional[Image.Image]] = {}
        with ThreadPoolExecutor(max_workers=min(6, len(urls))) as executor:
            futuros = {executor.submit(self._baixar_imagem_unica, u): u for u in urls}
            for futuro, url in futuros.items():
                cache[url] = futuro.result()
        return cache

    def _baixar_imagem_unica(self, url_limpa: str) -> Optional[Image.Image]:
        try:
            url_segura = self._normalizar_url(url_limpa)
            req = urllib.request.Request(
                url_segura,
                headers={"User-Agent": "VitrineDigital-CardapioRenderer/1.0"},
            )
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                dados = resp.read()
            return Image.open(io.BytesIO(dados)).convert("RGBA")
        except Exception:
            return None

    @staticmethod
    def _normalizar_url(url: str) -> str:
        partes = urlsplit(url)
        caminho_codificado = quote(partes.path, safe="/%:@!$&'()*+,;=-._~")
        return urlunsplit(
            (partes.scheme, partes.netloc, caminho_codificado, partes.query, partes.fragment)
        )

    def _carregar_fonte(
        self, tamanho: int, negrito: bool = False
    ) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        caminho = self._font_bold_path if negrito else self._font_regular_path
        try:
            if caminho.exists():
                return ImageFont.truetype(str(caminho), size=tamanho)
        except OSError:
            pass
        return ImageFont.load_default()

    @staticmethod
    def _gerar_qrcode(url: str) -> Image.Image:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=1,
        )
        qr.add_data(url)
        qr.make(fit=True)
        return qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")

    @staticmethod
    def _recortar_arredondado(
        img: Image.Image,
        tamanho: Tuple[int, int],
        raio: int,
        cor_fundo_alpha: str,
    ) -> Image.Image:
        ajustada = ImageOps.fit(img.convert("RGBA"), tamanho, method=Image.Resampling.LANCZOS)
        mascara = Image.new("L", tamanho, 0)
        mask_draw = ImageDraw.Draw(mascara)
        mask_draw.rounded_rectangle((0, 0, tamanho[0], tamanho[1]), radius=raio, fill=255)

        base = Image.new("RGBA", tamanho, cor_fundo_alpha)
        base.paste(ajustada, (0, 0), mask=mascara)
        return base.convert("RGB")

    def _desenhar_cabecalho(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        loja: Loja,
        logo_img: Optional[Image.Image],
        config: ConfiguracaoCardapio,
        paleta: PaletaCores,
        largura: int,
    ) -> None:
        x_ini = self._PADDING_LATERAL
        y_ini = self._HEADER_TOP
        logo_size = 118

        if logo_img is not None:
            logo_recortada = self._recortar_arredondado(
                logo_img,
                (logo_size, logo_size),
                raio=logo_size // 2,
                cor_fundo_alpha=paleta.fundo,
            )
            canvas.paste(logo_recortada, (x_ini, y_ini))
            draw.ellipse(
                (x_ini, y_ini, x_ini + logo_size, y_ini + logo_size),
                outline=paleta.borda,
                width=3,
            )
        else:
            draw.ellipse(
                (x_ini, y_ini, x_ini + logo_size, y_ini + logo_size),
                fill=paleta.destaque,
            )
            iniciais = self._extrair_iniciais(loja.nome_loja)
            f_iniciais = self._carregar_fonte(42, negrito=True)
            bbox = draw.textbbox((0, 0), iniciais, font=f_iniciais)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(
                (x_ini + (logo_size - tw) / 2, y_ini + (logo_size - th) / 2 - 4),
                iniciais,
                fill=paleta.texto_destaque,
                font=f_iniciais,
            )

        texto_x = x_ini + logo_size + 28
        max_texto_w = largura - self._PADDING_LATERAL - texto_x

        f_loja = self._carregar_fonte(24, negrito=True)
        f_titulo = self._carregar_fonte(46, negrito=True)
        f_sub = self._carregar_fonte(23, negrito=False)

        nome_loja_fmt = self._truncar_linha(draw, loja.nome_loja.upper(), f_loja, max_texto_w)
        titulo_fmt = self._truncar_linha(draw, config.titulo, f_titulo, max_texto_w)

        if config.subtitulo:
            draw.text((texto_x, y_ini + 2), nome_loja_fmt, fill=paleta.destaque, font=f_loja)
            draw.text((texto_x, y_ini + 34), titulo_fmt, fill=paleta.texto_primario, font=f_titulo)
            sub_fmt = self._truncar_linha(draw, config.subtitulo, f_sub, max_texto_w)
            draw.text((texto_x, y_ini + 92), sub_fmt, fill=paleta.texto_secundario, font=f_sub)
        else:
            draw.text((texto_x, y_ini + 14), nome_loja_fmt, fill=paleta.destaque, font=f_loja)
            draw.text((texto_x, y_ini + 48), titulo_fmt, fill=paleta.texto_primario, font=f_titulo)

        y_linha = self._HEADER_BOTTOM - 16
        draw.line(
            (self._PADDING_LATERAL, y_linha, largura - self._PADDING_LATERAL, y_linha),
            fill=paleta.borda,
            width=2,
        )

    def _desenhar_grid_produtos(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        itens: List[Produto],
        config: ConfiguracaoCardapio,
        paleta: PaletaCores,
        largura: int,
        altura: int,
        cache_imagens: Dict[str, Optional[Image.Image]],
    ) -> None:
        colunas = 2
        linhas_totais = 4 if config.formato == FormatoCardapio.STORIES else 3
        gap_x = 24
        gap_y = 20

        area_top = self._HEADER_BOTTOM + 6
        area_bottom = altura - self._FOOTER_HEIGHT - self._FOOTER_BOTTOM_MARGIN - 22
        area_largura = largura - (2 * self._PADDING_LATERAL)
        area_altura = area_bottom - area_top

        card_w = (area_largura - gap_x) // colunas
        card_h = (area_altura - (gap_y * (linhas_totais - 1))) // linhas_totais

        for idx, produto in enumerate(itens):
            row = idx // colunas
            col = idx % colunas

            cx = self._PADDING_LATERAL + col * (card_w + gap_x)
            cy = area_top + row * (card_h + gap_y)

            self._desenhar_card_produto(
                canvas=canvas,
                draw=draw,
                produto=produto,
                x=cx,
                y=cy,
                w=card_w,
                h=card_h,
                config=config,
                paleta=paleta,
                cache_imagens=cache_imagens,
            )

    def _desenhar_card_produto(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        produto: Produto,
        x: int,
        y: int,
        w: int,
        h: int,
        config: ConfiguracaoCardapio,
        paleta: PaletaCores,
        cache_imagens: Dict[str, Optional[Image.Image]],
    ) -> None:
        draw.rounded_rectangle(
            (x, y, x + w, y + h),
            radius=20,
            fill=paleta.card,
            outline=paleta.borda,
            width=2,
        )

        pad_interno = 18
        img_size = min(168, h - (2 * pad_interno))
        img_x = x + pad_interno
        img_y = y + (h - img_size) // 2

        url_foto = self._obter_url_foto(produto)
        foto_pil = cache_imagens.get(url_foto.strip()) if isinstance(url_foto, str) and url_foto.strip() else None

        if foto_pil is not None:
            foto_pronta = self._recortar_arredondado(
                foto_pil,
                (img_size, img_size),
                raio=14,
                cor_fundo_alpha=paleta.card,
            )
            canvas.paste(foto_pronta, (img_x, img_y))
        else:
            draw.rounded_rectangle(
                (img_x, img_y, img_x + img_size, img_y + img_size),
                radius=14,
                fill=paleta.fundo,
                outline=paleta.borda,
                width=2,
            )
            f_sem_foto = self._carregar_fonte(18, negrito=True)
            rotulo = "SEM FOTO"
            bbox = draw.textbbox((0, 0), rotulo, font=f_sem_foto)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(
                (img_x + (img_size - tw) / 2, img_y + (img_size - th) / 2 - 2),
                rotulo,
                fill=paleta.texto_secundario,
                font=f_sem_foto,
            )

        txt_x = img_x + img_size + 18
        txt_w = (x + w - pad_interno) - txt_x
        cursor_y = y + pad_interno

        f_cat = self._carregar_fonte(16, negrito=True)
        f_nome = self._carregar_fonte(24, negrito=True)
        f_desc = self._carregar_fonte(18, negrito=False)
        f_preco = self._carregar_fonte(23, negrito=True)

        cat_txt = self._truncar_linha(draw, produto.categoria.upper(), f_cat, txt_w)
        draw.text((txt_x, cursor_y), cat_txt, fill=paleta.destaque, font=f_cat)
        cursor_y += 24

        linhas_nome = self._quebrar_linhas(draw, produto.nome, f_nome, txt_w, max_linhas=2)
        for linha in linhas_nome:
            draw.text((txt_x, cursor_y), linha, fill=paleta.texto_primario, font=f_nome)
            cursor_y += 28

        if config.exibir_descricao and produto.descricao:
            cursor_y += 6
            espaco_restante = (y + h - pad_interno - 48) - cursor_y
            max_linhas_desc = 2 if espaco_restante >= 42 else (1 if espaco_restante >= 20 else 0)
            if max_linhas_desc > 0:
                linhas_desc = self._quebrar_linhas(
                    draw,
                    produto.descricao,
                    f_desc,
                    txt_w,
                    max_linhas=max_linhas_desc,
                )
                for linha in linhas_desc:
                    draw.text((txt_x, cursor_y), linha, fill=paleta.texto_secundario, font=f_desc)
                    cursor_y += 22

        preco_str = self._formatar_preco(produto.preco)
        bbox_p = draw.textbbox((0, 0), preco_str, font=f_preco)
        pw = (bbox_p[2] - bbox_p[0]) + 28
        ph = 40
        px = txt_x
        py = y + h - pad_interno - ph

        draw.rounded_rectangle((px, py, px + pw, py + ph), radius=10, fill=paleta.destaque)
        draw.text(
            (px + 14, py + (ph - (bbox_p[3] - bbox_p[1])) / 2 - 3),
            preco_str,
            fill=paleta.texto_destaque,
            font=f_preco,
        )

    def _desenhar_rodape(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        loja: Loja,
        qr_img: Optional[Image.Image],
        paleta: PaletaCores,
        largura: int,
        altura: int,
        pagina_atual: int,
        total_paginas: int,
    ) -> None:
        fx = self._PADDING_LATERAL
        fw = largura - (2 * self._PADDING_LATERAL)
        fh = self._FOOTER_HEIGHT
        fy = altura - self._FOOTER_BOTTOM_MARGIN - fh

        draw.rounded_rectangle(
            (fx, fy, fx + fw, fy + fh),
            radius=22,
            fill=paleta.card,
            outline=paleta.borda,
            width=2,
        )

        f_cta = self._carregar_fonte(23, negrito=True)
        f_whats = self._carregar_fonte(32, negrito=True)
        f_pag = self._carregar_fonte(19, negrito=False)

        whats_fmt = self._formatar_whatsapp(loja.whatsapp)
        texto_x = fx + 28

        if total_paginas > 1:
            draw.text(
                (texto_x, fy + 18),
                "Faça seu pedido pelo WhatsApp:",
                fill=paleta.texto_secundario,
                font=f_cta,
            )
            draw.text((texto_x, fy + 50), whats_fmt, fill=paleta.destaque, font=f_whats)
            draw.text(
                (texto_x, fy + 98),
                f"Aponte a câmera para o QR Code  •  Página {pagina_atual} de {total_paginas}",
                fill=paleta.texto_secundario,
                font=f_pag,
            )
        else:
            draw.text(
                (texto_x, fy + 24),
                "Peça online ou pelo WhatsApp:",
                fill=paleta.texto_secundario,
                font=f_cta,
            )
            draw.text((texto_x, fy + 58), whats_fmt, fill=paleta.destaque, font=f_whats)
            if qr_img is not None:
                draw.text(
                    (texto_x, fy + 102),
                    "Aponte a câmera para abrir a vitrine completa",
                    fill=paleta.texto_secundario,
                    font=f_pag,
                )

        if qr_img is not None:
            box_size = 122
            qx = fx + fw - box_size - 16
            qy = fy + (fh - box_size) // 2

            draw.rounded_rectangle(
                (qx, qy, qx + box_size, qy + box_size),
                radius=14,
                fill="#FFFFFF",
                outline=paleta.borda,
                width=2,
            )
            qr_resized = qr_img.resize((box_size - 14, box_size - 14), Image.Resampling.NEAREST)
            canvas.paste(qr_resized, (qx + 7, qy + 7))

    @staticmethod
    def _obter_url_foto(produto: Produto) -> Optional[str]:
        imagens_url = getattr(produto, "imagens_url", None)
        if isinstance(imagens_url, list) and imagens_url:
            return imagens_url[0]
        imagens = getattr(produto, "imagens", None)
        if isinstance(imagens, list) and imagens:
            return imagens[0]
        return getattr(produto, "imagem_url", None)

    @staticmethod
    def _extrair_iniciais(nome: str) -> str:
        partes = [p[0].upper() for p in (nome or "").split() if p]
        if not partes:
            return "VD"
        return "".join(partes[:2])

    @staticmethod
    def _formatar_preco(valor: float) -> str:
        formatado = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {formatado}"

    @staticmethod
    def _formatar_whatsapp(numero: str) -> str:
        digitos = re.sub(r"\D", "", numero or "")
        if len(digitos) == 13 and digitos.startswith("55"):
            digitos = digitos[2:]
        if len(digitos) == 11:
            return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
        if len(digitos) == 10:
            return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
        return numero or ""

    @staticmethod
    def _truncar_linha(
        draw: ImageDraw.ImageDraw,
        texto: str,
        fonte: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        max_largura: int,
    ) -> str:
        limpo = " ".join((texto or "").split())
        if draw.textlength(limpo, font=fonte) <= max_largura:
            return limpo
        while limpo and draw.textlength(limpo + "...", font=fonte) > max_largura:
            limpo = limpo[:-1].rstrip()
        return f"{limpo}..." if limpo else ""

    def _quebrar_linhas(
        self,
        draw: ImageDraw.ImageDraw,
        texto: str,
        fonte: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        max_largura: int,
        max_linhas: int,
    ) -> List[str]:
        palavras = (texto or "").split()
        if not palavras or max_linhas <= 0:
            return []

        linhas: List[str] = []
        atual = ""

        for palavra in palavras:
            candidata = f"{atual} {palavra}".strip() if atual else palavra
            if draw.textlength(candidata, font=fonte) <= max_largura:
                atual = candidata
            else:
                if atual:
                    linhas.append(atual)
                    if len(linhas) == max_linhas:
                        linhas[-1] = self._truncar_linha(
                            draw, f"{linhas[-1]} {palavra}", fonte, max_largura
                        )
                        return linhas
                    atual = palavra
                else:
                    linhas.append(self._truncar_linha(draw, palavra, fonte, max_largura))
                    if len(linhas) == max_linhas:
                        return linhas
                    atual = ""

        if atual and len(linhas) < max_linhas:
            linhas.append(self._truncar_linha(draw, atual, fonte, max_largura))

        return linhas