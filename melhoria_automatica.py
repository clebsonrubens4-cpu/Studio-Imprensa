import os
import numpy as np
from PIL import Image, ImageEnhance


def analisar_e_melhorar_foto(
    imagem: Image.Image,
    brilho_alvo: float = 122.0,
    contraste_alvo: float = 48.0,
    saturacao_alvo: float = 55.0,
) -> tuple[Image.Image, list[str]]:
    """
    Avalia automaticamente brilho, contraste e saturação de uma imagem RGB
    e aplica correções suaves apenas quando necessário.
    Retorna (imagem_ajustada, lista_de_ajustes_aplicados).
    """
    img_rgb = imagem.convert("RGB")

    cinza = np.asarray(img_rgb.convert("L"), dtype=np.float32)
    brilho_medio = float(np.mean(cinza))
    contraste_atual = float(np.std(cinza))

    hsv = np.asarray(img_rgb.convert("HSV"), dtype=np.float32)
    saturacao_media = float(np.mean(hsv[:, :, 1]))

    ajustes = []
    resultado = img_rgb

    if brilho_medio < 110.0:
        fator_brilho = brilho_alvo / max(brilho_medio, 1.0)
        fator_brilho = float(np.clip(fator_brilho, 1.05, 1.35))
        resultado = ImageEnhance.Brightness(resultado).enhance(fator_brilho)
        ajustes.append(f"brilho x{fator_brilho:.2f}")

    if contraste_atual < 42.0:
        fator_contraste = contraste_alvo / max(contraste_atual, 1.0)
        fator_contraste = float(np.clip(fator_contraste, 1.05, 1.25))
        resultado = ImageEnhance.Contrast(resultado).enhance(fator_contraste)
        ajustes.append(f"contraste x{fator_contraste:.2f}")

    if saturacao_media < 45.0:
        fator_cor = saturacao_alvo / max(saturacao_media, 1.0)
        fator_cor = float(np.clip(fator_cor, 1.05, 1.25))
        resultado = ImageEnhance.Color(resultado).enhance(fator_cor)
        ajustes.append(f"cor x{fator_cor:.2f}")

    if not ajustes:
        ajustes.append("sem necessidade de ajuste")

    return resultado, ajustes


def centralizar_enquadramento(
    imagem: Image.Image,
    formato_alvo: tuple[int, int] = (1136, 1408),
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> tuple[Image.Image, bool]:
    """
    Centraliza e ajusta o enquadramento da imagem à proporção de destino
    (ex.: 1136x1408), aplicando um deslocamento percentual controlado (-1.0 a 1.0)
    dentro da margem disponível sem distorcer a imagem.
    Retorna (imagem_enquadrada, aplicou_centralizacao).
    """
    img_rgb = imagem.convert("RGB")
    largura_orig, altura_orig = img_rgb.size
    largura_alvo, altura_alvo = formato_alvo

    if largura_orig <= 0 or altura_orig <= 0 or largura_alvo <= 0 or altura_alvo <= 0:
        return img_rgb, False

    proporcao_orig = largura_orig / float(altura_orig)
    proporcao_alvo = largura_alvo / float(altura_alvo)

    # Já está bem próximo da proporção alvo e sem deslocamento solicitado
    if abs(proporcao_orig - proporcao_alvo) < 0.01 and offset_x == 0.0 and offset_y == 0.0:
        return img_rgb, False

    if proporcao_orig > proporcao_alvo:
        # Imagem mais larga que o alvo: define altura total e recorta largura centralizada
        alt_recorte = altura_orig
        larg_recorte = int(round(alt_recorte * proporcao_alvo))
        larg_recorte = min(larg_recorte, largura_orig)
    else:
        # Imagem mais alta que o alvo: define largura total e recorta altura centralizada
        larg_recorte = largura_orig
        alt_recorte = int(round(larg_recorte / proporcao_alvo))
        alt_recorte = min(alt_recorte, altura_orig)

    excesso_x = max(0, largura_orig - larg_recorte)
    excesso_y = max(0, altura_orig - alt_recorte)

    fator_x = float(np.clip(offset_x, -1.0, 1.0))
    fator_y = float(np.clip(offset_y, -1.0, 1.0))

    # 0.0 = centro exato; -1.0 puxa para a esquerda/cima; +1.0 puxa para a direita/baixo
    left = int(round((excesso_x / 2.0) * (1.0 + fator_x)))
    top = int(round((excesso_y / 2.0) * (1.0 + fator_y)))

    left = max(0, min(left, excesso_x))
    top = max(0, min(top, excesso_y))
    right = left + larg_recorte
    bottom = top + alt_recorte

    recortada = img_rgb.crop((left, top, right, bottom))
    redimensionada = recortada.resize((largura_alvo, altura_alvo), Image.Resampling.LANCZOS)
    return redimensionada, True


def melhorar_arquivo_foto(
    caminho_foto: str,
    pasta_saida_temp: str,
    formato_alvo: tuple[int, int] = (1136, 1408),
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> tuple[str, list[str]]:
    """
    Abre uma foto do disco, aplica a melhoria automática e a centralização
    do enquadramento numa cópia temporária, sem alterar o arquivo original.
    """
    os.makedirs(pasta_saida_temp, exist_ok=True)
    nome_base = os.path.basename(caminho_foto)
    caminho_temp = os.path.join(pasta_saida_temp, nome_base)

    with Image.open(caminho_foto) as img:
        img_ajustada, ajustes = analisar_e_melhorar_foto(img)
        img_final, centralizou = centralizar_enquadramento(
            img_ajustada,
            formato_alvo=formato_alvo,
            offset_x=offset_x,
            offset_y=offset_y,
        )
        if centralizou:
            if ajustes == ["sem necessidade de ajuste"]:
                ajustes = [f"centralizado {formato_alvo[0]}x{formato_alvo[1]}"]
            else:
                ajustes.append(f"centralizado {formato_alvo[0]}x{formato_alvo[1]}")

        ext = os.path.splitext(nome_base)[1].lower()
        if ext in [".jpg", ".jpeg"]:
            img_final.save(caminho_temp, quality=96, subsampling=0)
        else:
            img_final.save(caminho_temp)

    return caminho_temp, ajustes