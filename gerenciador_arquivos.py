import os
import re
import shutil
import unicodedata
import zipfile
from motor_imagem import montar_foto_com_moldura

EXTENSOES_MOLDURA = (".png", ".jpg", ".jpeg", ".webp")


def normalizar_texto_busca(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(ch for ch in sem_acentos if not unicodedata.combining(ch))
    sem_acentos = sem_acentos.lower()
    sem_acentos = re.sub(r"[\W_]+", " ", sem_acentos)
    return re.sub(r"\s+", " ", sem_acentos).strip()


def resolver_moldura_por_nome(
    nome_projeto: str,
    pasta_molduras: str,
    arquivo_configurado: str | None = None
) -> str | None:
    if not pasta_molduras or not os.path.isdir(pasta_molduras):
        return None

    if arquivo_configurado:
        candidato_cfg = os.path.join(pasta_molduras, arquivo_configurado)
        if os.path.isfile(candidato_cfg):
            return candidato_cfg

    alvo_norm = normalizar_texto_busca(nome_projeto)
    tokens_alvo = [
        t for t in alvo_norm.split()
        if t not in {"moldura", "de", "da", "do", "em", "para", "o", "a", "os", "as"}
    ]

    arquivos_candidatos = []
    for raiz, _, arquivos in os.walk(pasta_molduras):
        for arq in arquivos:
            if arq.lower().endswith(EXTENSOES_MOLDURA) and not arq.startswith("."):
                caminho_full = os.path.join(raiz, arq)
                nome_sem_ext = os.path.splitext(arq)[0]
                nome_norm = normalizar_texto_busca(nome_sem_ext)
                arquivos_candidatos.append((caminho_full, arq, nome_norm))

    if not arquivos_candidatos:
        return None

    for caminho_full, _, nome_norm in arquivos_candidatos:
        if nome_norm == alvo_norm:
            return caminho_full

    for caminho_full, _, nome_norm in arquivos_candidatos:
        if alvo_norm and alvo_norm in nome_norm:
            return caminho_full

    melhor_caminho = None
    maior_pontuacao = 0
    for caminho_full, _, nome_norm in arquivos_candidatos:
        palavras_arq = set(nome_norm.split())
        if not tokens_alvo:
            continue
        acertos = sum(1 for tok in tokens_alvo if tok in palavras_arq)
        if acertos == len(tokens_alvo):
            pontuacao = acertos * 10 - len(palavras_arq)
            if pontuacao > maior_pontuacao:
                maior_pontuacao = pontuacao
                melhor_caminho = caminho_full

    return melhor_caminho


def sanitizar_nome_pasta(nome: str) -> str:
    limpo = re.sub(r'[<>:"/\\|?*]+', "-", nome.strip())
    limpo = re.sub(r"\s+", " ", limpo).strip(" .")
    return limpo or "Sem_Nome"


def gerar_caminho_unico(caminho_destino: str) -> str:
    if not os.path.exists(caminho_destino):
        return caminho_destino
    base, ext = os.path.splitext(caminho_destino)
    contador = 1
    while os.path.exists(f"{base}_{contador}{ext}"):
        contador += 1
    return f"{base}_{contador}{ext}"


def processar_album_calebe(
    caminhos_fotos: list[str],
    nome_igreja: str,
    nome_projeto: str,
    caminho_moldura: str | None,
    formato_str: str = "1080x1350",
    qualidade_jpg: int = 95,
    gerar_zip_montadas: bool = True,
    callback_progresso=None
) -> dict:
    if not caminhos_fotos:
        raise ValueError("Nenhuma foto foi selecionada.")

    fotos_existentes = [os.path.abspath(p) for p in caminhos_fotos if os.path.exists(p)]
    if not fotos_existentes:
        raise ValueError("Nenhuma das fotos selecionadas foi encontrada no disco.")

    pasta_origem = os.path.dirname(fotos_existentes[0])
    pasta_pai = os.path.dirname(pasta_origem)

    projeto_limpo = sanitizar_nome_pasta(nome_projeto)
    igreja_limpa = sanitizar_nome_pasta(nome_igreja)

    novo_nome_pasta = f"{projeto_limpo} - {igreja_limpa}"
    pasta_renomeada_alvo = os.path.join(pasta_pai, novo_nome_pasta)

    if os.path.abspath(pasta_origem) != os.path.abspath(pasta_renomeada_alvo):
        pasta_destino_rename = gerar_caminho_unico(pasta_renomeada_alvo)
        os.rename(pasta_origem, pasta_destino_rename)
        pasta_album = pasta_destino_rename
    else:
        pasta_album = pasta_origem

    fotos_na_pasta = []
    for foto_antiga in fotos_existentes:
        nome_arq = os.path.basename(foto_antiga)
        candidato = os.path.join(pasta_album, nome_arq)
        if os.path.exists(candidato):
            fotos_na_pasta.append(candidato)
        elif os.path.exists(foto_antiga):
            fotos_na_pasta.append(foto_antiga)

    pasta_limpas = os.path.join(pasta_album, "Limpas")
    pasta_montadas = os.path.join(pasta_album, "Molduras")

    os.makedirs(pasta_limpas, exist_ok=True)
    os.makedirs(pasta_montadas, exist_ok=True)

    total = len(fotos_na_pasta)
    arquivos_montados = []

    for idx, caminho_foto_orig in enumerate(fotos_na_pasta, start=1):
        nome_base_orig = os.path.basename(caminho_foto_orig)
        destino_limpa = gerar_caminho_unico(os.path.join(pasta_limpas, nome_base_orig))

        shutil.move(caminho_foto_orig, destino_limpa)

        nome_montada = f"Molduras_{idx:02d}.jpg"
        caminho_montada = os.path.join(pasta_montadas, nome_montada)

        montar_foto_com_moldura(
            caminho_foto=destino_limpa,
            caminho_moldura=caminho_moldura,
            caminho_saida=caminho_montada,
            formato_str=formato_str,
            qualidade_jpg=qualidade_jpg
        )
        arquivos_montados.append(caminho_montada)

        if callback_progresso:
            callback_progresso(idx, total, nome_base_orig)

    caminho_zip_saida = None
    if gerar_zip_montadas and arquivos_montados:
        caminho_zip_saida = os.path.join(pasta_album, "Molduras.zip")
        with zipfile.ZipFile(caminho_zip_saida, "w", zipfile.ZIP_DEFLATED) as zf:
            for arq in arquivos_montados:
                zf.write(arq, arcname=os.path.join("Molduras", os.path.basename(arq)))

    return {
        "pasta_principal": pasta_album,
        "pasta_limpas": pasta_limpas,
        "pasta_montadas": pasta_montadas,
        "arquivo_zip": caminho_zip_saida,
        "total_processadas": len(arquivos_montados),
        "moldura_utilizada": caminho_moldura
    }