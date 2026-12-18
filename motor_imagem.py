import os
import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps


def obter_dimensoes_formato(formato_str: str):
    """Converte strings como '1136x1408' ou '1080x1350' em tupla (largura, altura)."""
    try:
        partes = formato_str.lower().split("x")
        return int(partes[0]), int(partes[1])
    except Exception:
        return 1136, 1408


def detectar_centro_foco_pil(foto_rgba: Image.Image):
    """
    Detecta rostos usando Haar Cascade (OpenCV) para encontrar o centro médio
    das pessoas na imagem e evitar cortar cabeças.
    """
    larg, alt = foto_rgba.size
    try:
        arr = np.array(foto_rgba.convert("RGB"))
        cinza = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        cinza = cv2.equalizeHist(cinza)
        caminho_cascade = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        detector = cv2.CascadeClassifier(caminho_cascade)
        rostos = detector.detectMultiScale(
            cinza,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(30, 30),
        )
        if len(rostos) > 0:
            soma_x = 0.0
            soma_y = 0.0
            soma_peso = 0.0
            for (x, y, w, h) in rostos:
                peso = float(w * h)
                cx = x + (w / 2.0)
                cy = y + (h * 0.35)
                soma_x += cx * peso
                soma_y += cy * peso
                soma_peso += peso
            if soma_peso > 0:
                return int(soma_x / soma_peso), int(soma_y / soma_peso)
    except Exception:
        pass
    return larg // 2, int(alt * 0.35)


def _criar_fundo_suave(foto_rgb: Image.Image, largura_alvo: int, altura_alvo: int) -> Image.Image:
    """Cria um fundo desfocado/claro a partir da própria foto para evitar barras duras."""
    fundo = foto_rgb.resize((largura_alvo, altura_alvo), Image.Resampling.LANCZOS)
    fundo = fundo.filter(ImageFilter.GaussianBlur(radius=28))
    branco = Image.new("RGB", (largura_alvo, altura_alvo), (244, 241, 238))
    return Image.blend(fundo, branco, alpha=0.72).convert("RGBA")


def encaixar_com_respiro(
    foto_rgba: Image.Image,
    largura_alvo: int,
    altura_alvo: int,
    margem_rodape_ratio: float = 0.10,
    margem_lateral_ratio: float = 0.04,
) -> Image.Image:
    """
    Encaixa a foto inteira dentro da área útil da moldura (sem cortar cabeças
    nem dividir a imagem), reservando espaço para o rodapé da moldura.
    """
    foto_corrigida = ImageOps.exif_transpose(foto_rgba).convert("RGBA")
    larg_orig, alt_orig = foto_corrigida.size
    if larg_orig == 0 or alt_orig == 0:
        return Image.new("RGBA", (largura_alvo, altura_alvo), (244, 241, 238, 255))

    fundo = _criar_fundo_suave(foto_corrigida.convert("RGB"), largura_alvo, altura_alvo)

    pad_x = int(round(largura_alvo * margem_lateral_ratio))
    pad_top = int(round(altura_alvo * 0.03))
    pad_bottom = int(round(altura_alvo * margem_rodape_ratio))

    caixa_larg = max(1, largura_alvo - (pad_x * 2))
    caixa_alt = max(1, altura_alvo - pad_top - pad_bottom)

    escala = min(caixa_larg / float(larg_orig), caixa_alt / float(alt_orig))
    nova_larg = max(1, int(round(larg_orig * escala)))
    nova_alt = max(1, int(round(alt_orig * escala)))

    foto_redim = foto_corrigida.resize((nova_larg, nova_alt), Image.Resampling.LANCZOS)

    x = (largura_alvo - nova_larg) // 2
    y = pad_top + max(0, (caixa_alt - nova_alt) // 2)

    fundo.alpha_composite(foto_redim, (x, y))
    return fundo


def recortar_inteligente(foto_rgba: Image.Image, largura_alvo: int, altura_alvo: int) -> Image.Image:
    """Mantém o recorte de preenchimento total com foco em rostos (quando solicitado)."""
    foto_corrigida = ImageOps.exif_transpose(foto_rgba).convert("RGBA")
    larg_orig, alt_orig = foto_corrigida.size

    if larg_orig == 0 or alt_orig == 0:
        return Image.new("RGBA", (largura_alvo, altura_alvo), (255, 255, 255, 255))

    cx, cy = detectar_centro_foco_pil(foto_corrigida)
    prop_alvo = largura_alvo / float(altura_alvo)
    prop_orig = larg_orig / float(alt_orig)

    if abs(prop_orig - prop_alvo) < 0.005:
        return foto_corrigida.resize((largura_alvo, altura_alvo), Image.Resampling.LANCZOS)

    if prop_orig > prop_alvo:
        nova_larg = max(1, min(int(round(alt_orig * prop_alvo)), larg_orig))
        esq = max(0, min(int(round(cx - (nova_larg / 2.0))), larg_orig - nova_larg))
        recorte = foto_corrigida.crop((esq, 0, esq + nova_larg, alt_orig))
    else:
        nova_alt = max(1, min(int(round(larg_orig / prop_alvo)), alt_orig))
        topo = max(0, min(int(round(cy - (nova_alt * 0.35))), alt_orig - nova_alt))
        recorte = foto_corrigida.crop((0, topo, larg_orig, topo + nova_alt))

    return recorte.resize((largura_alvo, altura_alvo), Image.Resampling.LANCZOS)


def montar_foto_com_moldura(
    caminho_foto: str,
    caminho_moldura: str | None,
    caminho_saida: str,
    formato_str: str = "1136x1408",
    qualidade_jpg: int = 95,
    modo_enquadramento: str = "encaixar",
):
    """
    Montagem com moldura:
    - 'encaixar': preserva a foto inteira com respiro e margem inferior para o rodapé.
    - 'preencher': recorte inteligente para ocupar 100% do quadro.
    """
    largura_total, altura_total = obter_dimensoes_formato(formato_str)

    foto_orig = Image.open(caminho_foto).convert("RGBA")
    if modo_enquadramento == "preencher":
        canvas = recortar_inteligente(foto_orig, largura_total, altura_total)
    else:
        canvas = encaixar_com_respiro(foto_orig, largura_total, altura_total)

    if caminho_moldura and os.path.exists(caminho_moldura):
        moldura_img = ImageOps.exif_transpose(Image.open(caminho_moldura)).convert("RGBA")
        moldura_redim = moldura_img.resize((largura_total, altura_total), Image.Resampling.LANCZOS)
        canvas = Image.alpha_composite(canvas, moldura_redim)

    os.makedirs(os.path.dirname(caminho_saida), exist_ok=True)
    ext = os.path.splitext(caminho_saida)[1].lower()

    if ext in [".jpg", ".jpeg"]:
        canvas.convert("RGB").save(caminho_saida, "JPEG", quality=qualidade_jpg, optimize=True)
    else:
        canvas.save(caminho_saida, "PNG", optimize=True)

    return caminho_saida
