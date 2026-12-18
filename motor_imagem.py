import os
import cv2
import numpy as np
from PIL import Image, ImageOps


def obter_dimensões_formato(formato_str: str):
    """Converter strings como '1136x1408' ou '1080x1350' em tupla (largura, altura)."""
    tente:
        partes = formato_str.lower().split("x")
        return int(partes[0]), int(partes[1])
    exceto Exceção:
        retornar 1136, 1408


def detectar_centro_foco_pil(foto_rgba: Image.Image):
    """
    Detecte rostos usando Haar Cascade (OpenCV) para encontrar o centro médio
    das pessoas na imagem e evitar cortar cabeças. Se não houver rostos,
    retorna o centro geométrico superior/médio da imagem.
    """
    grande, alt = foto_rgba.size
    tente:
        arr = np.array(foto_rgba.convert("RGB"))
        cinza = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        cinza = cv2.equalizeHist(cinza)
        caminho_cascade = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        detector = cv2.CascadeClassifier(caminho_cascade)
        rostos = detector.detectMultiScale(
            cinza,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(30, 30)
        )
        se len(rostos) > 0:
            soma_x = 0,0
            soma_y = 0.0
            soma_peso = 0,0
            para (x, y, w, h) em rostos:
                peso = float(w * h)
                cx = x + (w / 2,0)
                cy = y + (h * 0,35)
                soma_x += cx * peso
                soma_y += cy * peso
                soma_peso += peso
            se soma_peso > 0:
                return int(soma_x / soma_peso), int(soma_y / soma_peso)
    exceto Exceção:
        passar
    retornar grande // 2, int(alt * 0.40)


def recortar_inteligente(foto_rgba: Image.Image, largura_alvo: int, altura_alvo: int) -> Image.Image:
    """
    Recorte a foto para preencher totalmente o formato do Instagram (largura_alvo x altura_alvo)
    sem criar bordas brancas artificiais ao redor, centrando nos rostos/assunto principal.
    """
    foto_corrigida = ImageOps.exif_transpose(foto_rgba).convert("RGBA")
    larg_orig, alt_orig = foto_corrigida.size

    se larg_orig == 0 ou alt_orig == 0:
        return Image.new("RGBA", (largura_alvo, altura_alvo), (255, 255, 255, 255))

    cx, cy = detectar_centro_foco_pil(foto_corrigida)
    prop_alvo = largura_alvo / float(altura_alvo)
    prop_orig = larg_orig / float(alt_orig)

    se abs(prop_orig - prop_alvo) < 0,005:
        return foto_corrigida.resize((largura_alvo, altura_alvo), Image.Resampling.LANCZOS)

    se prop_orig > prop_alvo:
        nova_larg = int(round(alt_orig * prop_alvo))
        nova_larg = max(1, min(nova_larg, larg_orig))
        nova_alt = alt_orig

        esq = int(round(cx - (nova_larg / 2.0)))
        esq = max(0, min(esq, larg_orig - nova_larg))
        topo = 0
        dir_x = esq + nova_larg
        base_y = nova_alt
    outro:
        nova_larg = larg_orig
        nova_alt = int(round(larg_orig / prop_alvo))
        nova_alt = max(1, min(nova_alt, alt_orig))

        esq = 0
        topo = int(round(cy - (nova_alt * 0.40)))
        topo = max(0, min(topo, alt_orig - nova_alt))
        dir_x = nova_larg
        base_y = topo + nova_alt

    recorte = foto_corrigida.crop((esq, topo, dir_x, base_y))
    return recorte.resize((largura_alvo, altura_alvo), Image.Resampling.LANCZOS)


def montar_foto_com_moldura(
    caminho_foto: str,
    caminho_moldura: str | Nenhum,
    caminho_saida: str,
    formato_str:str = "1136x1408",
    qualidade_jpg: int = 95
):
    """
    Encomenda correta para Instagram:
    1. A foto limpa ocupa 100% do quadro (com corte inteligente por rosto/assunto).
    2. A moldura PNG (com áreas transparentes no centro e arte nos cantos/bordas/rodapé)
       é aplicado POR CIMA da foto, preservando a transparência e o layout da moldura.
    """
    largura_total, altura_total = obter_dimensões_formato(formato_str)

    foto_orig = Image.open(caminho_foto).convert("RGBA")
    canvas = recortar_inteligente(foto_orig, largura_total, altura_total)

    se caminho_moldura e os.path.exists(caminho_moldura):
        moldura_img = ImageOps.exif_transpose(Image.open(caminho_moldura)).convert("RGBA")
        moldura_redim = moldura_img.resize((largura_total, altura_total), Image.Resampling.LANCZOS)
        canvas = Image.alpha_composite(canvas, moldura_redim)

    os.makedirs(os.path.dirname(caminho_saida), exist_ok=True)
    ext = os.path.splitext(caminho_saida)[1].lower()

    se ext estiver em [".jpg", ".jpeg"]:
        canvas.convert("RGB").save(caminho_saida, "JPEG", qualidade=qualidade_jpg, otimizar=True)
    outro:
        canvas.save(caminho_saida, "PNG", optimize=True)

    retornar caminho_saida
