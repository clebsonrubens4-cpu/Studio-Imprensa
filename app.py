import io
import json
import os
import shutil
import tempfile
import zipfile
from PIL import Image, ImageOps
import streamlit as st
from gerenciador_arquivos import (
    processar_album_calebe,
    resolver_moldura_por_nome,
    sanitizar_nome_pasta,
)
from melhoria_automatica import melhorar_arquivo_foto


def obter_diretorio_base() -> str:
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = obter_diretorio_base()
MOLDURAS_DIR = os.path.join(BASE_DIR, "molduras")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
MASCOTES_PATH = os.path.join(BASE_DIR, "Mascotes Calebe Universal Sorridentes.png")

PROJETOS = [
    "ARTES",
    "AJUDAR FAZ BEM",
    "BEM ESTAR",
    "CALEBE EM AÇÃO",
    "CALEBE EM MOVIMENTO",
    "CALEBE NO EXTERIOR",
    "CARAVANA FAMILIA CALEBE",
    "CULTURA",
    "CONECTADOS",
    "DISCIPULADO",
    "EDUCAR",
    "IMPRENSA",
    "INCLUSIVO",
    "INTERCESSOR",
    "LER E ESCREVER",
    "PONTO DE ORAÇÃO",
    "RODA DE CONVERSA",
    "SECRETÁRIAS",
    "VEM PARA O CALEBE DIGITAL",
    "VEM PARA O CALEBE",
]


def converter_formato_para_tupla(formato_str: str) -> tuple[int, int]:
    try:
        partes = formato_str.lower().strip().split("x")
        if len(partes) == 2:
            largura = int(partes[0])
            altura = int(partes[1])
            if largura > 0 and altura > 0:
                return (largura, altura)
    except Exception:
        pass
    return (1136, 1408)


def carregar_config_base() -> dict:
    padrao = {
        "formato_instagram": "1136x1408",
        "qualidade_jpg": 95,
        "gerar_zip_montadas": True,
        "abrir_pasta_ao_concluir": False,
        "melhoria_automatica": True,
        "projetos_config": {},
    }
    for p in PROJETOS:
        padrao["projetos_config"][p] = {
            "arquivo_moldura": f"{sanitizar_nome_pasta(p).replace(' ', '_')}.png",
            "formato": "1136x1408",
        }

    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                dados = json.load(f)
            padrao.update({k: v for k, v in dados.items() if k != "projetos_config"})
            for p in PROJETOS:
                if p in dados.get("projetos_config", {}):
                    padrao["projetos_config"][p].update(dados["projetos_config"][p])
        except Exception:
            pass

    os.makedirs(MOLDURAS_DIR, exist_ok=True)
    return padrao


def salvar_arquivos_upload(arquivos_upload, pasta_destino: str) -> list[str]:
    os.makedirs(pasta_destino, exist_ok=True)
    caminhos = []
    for idx, arq in enumerate(arquivos_upload, start=1):
        nome_base = os.path.basename(arq.name or f"foto_{idx:02d}.jpg")
        base_sem_ext, ext = os.path.splitext(nome_base)
        ext_lower = ext.lower()

        if ext_lower in {".jpeg", ".jpe"}:
            ext_lower = ".jpg"
        elif not ext_lower:
            ext_lower = ".jpg"

        nome_limpo = sanitizar_nome_pasta(f"{base_sem_ext}{ext_lower}") or f"foto_{idx:02d}.jpg"
        caminho = os.path.join(pasta_destino, nome_limpo)

        conteudo = arq.getvalue()
        if ext_lower == ".jpg":
            try:
                with Image.open(io.BytesIO(conteudo)) as img:
                    corrigida = ImageOps.exif_transpose(img).convert("RGB")
                    corrigida.save(caminho, format="JPEG", quality=96, subsampling=0)
            except Exception:
                with open(caminho, "wb") as f:
                    f.write(conteudo)
        else:
            with open(caminho, "wb") as f:
                f.write(conteudo)

        caminhos.append(caminho)
    return caminhos


def gerar_zip_da_pasta(pasta_album: str) -> bytes:
    buffer = io.BytesIO()
    nome_raiz = os.path.basename(pasta_album.rstrip("/\\"))
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for raiz, _, arquivos in os.walk(pasta_album):
            for arq in arquivos:
                if arq == "Molduras.zip":
                    continue
                caminho_completo = os.path.join(raiz, arq)
                rel_path = os.path.relpath(caminho_completo, pasta_album)
                zf.write(caminho_completo, os.path.join(nome_raiz, rel_path))
    buffer.seek(0)
    return buffer.getvalue()


def processar_pacote_web(
    arquivos_fotos,
    nome_projeto: str,
    nome_igreja: str,
    caminho_moldura: str | None,
    formato_str: str,
    qualidade_jpg: int,
    melhoria_ativa: bool,
) -> tuple[bytes, str, list[str]]:
    logs: list[str] = []
    formato_alvo = converter_formato_para_tupla(formato_str)
    base_temp = tempfile.mkdtemp(prefix="calebe_web_")

    try:
        # Subpasta de entrada simula a pasta de origem que será renomeada por processar_album_calebe
        pasta_entrada = os.path.join(base_temp, "entrada_fotos")
        fotos_originais = salvar_arquivos_upload(arquivos_fotos, pasta_entrada)

        if melhoria_ativa:
            pasta_melhoradas = os.path.join(base_temp, "melhoradas")
            fotos_para_processar = []
            for caminho in fotos_originais:
                nome_arq = os.path.basename(caminho)
                try:
                    caminho_melh, ajustes = melhorar_arquivo_foto(
                        caminho,
                        pasta_melhoradas,
                        formato_alvo=formato_alvo,
                    )
                    fotos_para_processar.append(caminho_melh)
                    logs.append(f"  [Melhoria] {nome_arq}: {', '.join(ajustes)}")
                except Exception as exc:
                    fotos_para_processar.append(caminho)
                    logs.append(f"  [Aviso] {nome_arq}: mantida original ({exc})")

            # Copia fotos melhoradas para dentro de uma pasta temporária de processamento
            # mantendo os arquivos originais intactos para colocar em 'Limpas/'
            pasta_proc = os.path.join(base_temp, "processar")
            os.makedirs(pasta_proc, exist_ok=True)
            lista_trabalho = []
            for caminho_m in fotos_para_processar:
                destino_p = os.path.join(pasta_proc, os.path.basename(caminho_m))
                shutil.copy2(caminho_m, destino_p)
                lista_trabalho.append(destino_p)
        else:
            lista_trabalho = fotos_originais

        def callback_prog(atual, total, nome_arq):
            logs.append(f"  [{atual}/{total}] {nome_arq} -> 'Limpas' e 'Molduras/Molduras_{atual:02d}.jpg'")

        resultado = processar_album_calebe(
            caminhos_fotos=lista_trabalho,
            nome_igreja=nome_igreja,
            nome_projeto=nome_projeto,
            caminho_moldura=caminho_moldura,
            formato_str=formato_str,
            qualidade_jpg=qualidade_jpg,
            gerar_zip_montadas=False,
            callback_progresso=callback_prog,
        )

        pasta_album = resultado["pasta_principal"]

        # Garante que a pasta 'Limpas/' contenha as fotos originais enviadas pelo usuário
        if melhoria_ativa:
            pasta_limpas = os.path.join(pasta_album, "Limpas")
            os.makedirs(pasta_limpas, exist_ok=True)
            for foto_orig in fotos_originais:
                if os.path.exists(foto_orig):
                    shutil.copy2(foto_orig, os.path.join(pasta_limpas, os.path.basename(foto_orig)))

        nome_zip = f"{sanitizar_nome_pasta(f'{nome_projeto} - {nome_igreja}')}.zip"
        zip_bytes = gerar_zip_da_pasta(pasta_album)
        logs.append(f"[CONCLUÍDO] {resultado['total_processadas']} foto(s) prontas em {nome_zip}")
        return zip_bytes, nome_zip, logs
    finally:
        shutil.rmtree(base_temp, ignore_errors=True)


st.set_page_config(
    page_title="Studio Imprensa - GRUPO CALEBE UNIVERSAL",
    layout="wide",
)

if "cfg" not in st.session_state:
    st.session_state.cfg = carregar_config_base()
if "resultado_web" not in st.session_state:
    st.session_state.resultado_web = None

cfg = st.session_state.cfg

st.markdown(
    """
    <style>
        .stApp { background-color: #F4F1EE; color: #2B1712; }
        div.stButton > button[kind="primary"] {
            background-color: #7A1C17;
            color: #FFFFFF;
            border: none;
        }
        div.stButton > button[kind="primary"]:hover {
            background-color: #5E1410;
            color: #FFFFFF;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

col_titulo, col_logo = st.columns([4.5, 1], vertical_alignment="center")
with col_titulo:
    st.markdown("### Studio Imprensa - GRUPO CALEBE UNIVERSAL")
    st.caption("Ambiente Totalmente Gratuito")
with col_logo:
    if os.path.exists(MASCOTES_PATH):
        st.image(MASCOTES_PATH, use_container_width=True)

st.caption("")

aba1, aba2, aba3, aba4 = st.tabs(
    [
        "Montar Álbum 📸",
        "Evento Especial 🎉",
        "Banco de Molduras 💾",
        "Configurações ⚙️",
    ]
)

with aba1:
    projeto_sel = st.selectbox("1. Selecione o Projeto:", PROJETOS, key="sel_proj_album")
    igreja_sel = st.text_input(
        "2. Agora Informe o Nome da Igreja:",
        placeholder="Ex: Central de Maceió / Farol / Benedito Bentes...",
        key="inp_igreja_album",
    )

    cfg_proj = cfg.get("projetos_config", {}).get(projeto_sel, {})
    caminho_moldura = resolver_moldura_por_nome(
        projeto_sel,
        MOLDURAS_DIR,
        arquivo_configurado=cfg_proj.get("arquivo_moldura"),
    )
    formato_proj = cfg_proj.get("formato", cfg.get("formato_instagram", "1136x1408"))

    if caminho_moldura and os.path.exists(caminho_moldura):
        st.success(f"Moldura identificada: {os.path.basename(caminho_moldura)} | Formato: {formato_proj}")
    else:
        st.warning(f"Aviso: Nenhuma moldura encontrada para '{projeto_sel}' em 'molduras/'.")

    fotos_up = st.file_uploader(
        "3. Selecione as Fotos Limpas e aguarde a Geração do Álbum Molduras 🚀",
        type=["jpg", "jpeg", "jpe", "image/jpeg", "png", "webp"],
        accept_multiple_files=True,
        key="up_fotos_album",
    )

    if st.button("Gerar Álbum (.ZIP)", type="primary", key="btn_album"):
        if not igreja_sel.strip():
            st.error("Digite o nome da Igreja antes de importar as fotos.")
        elif not fotos_up:
            st.error("Selecione pelo menos uma foto para processar.")
        else:
            with st.spinner("Processando álbum..."):
                z_bytes, z_nome, logs = processar_pacote_web(
                    arquivos_fotos=fotos_up,
                    nome_projeto=projeto_sel,
                    nome_igreja=igreja_sel.strip(),
                    caminho_moldura=caminho_moldura,
                    formato_str=formato_proj,
                    qualidade_jpg=int(cfg.get("qualidade_jpg", 95)),
                    melhoria_ativa=bool(cfg.get("melhoria_automatica", True)),
                )
            st.session_state.resultado_web = ("album", z_bytes, z_nome, logs)

    if st.session_state.resultado_web and st.session_state.resultado_web[0] == "album":
        _, z_bytes, z_nome, logs = st.session_state.resultado_web
        st.download_button(
            label=f"Baixar {z_nome}",
            data=z_bytes,
            file_name=z_nome,
            mime="application/zip",
            key="dl_album_zip",
        )
        st.text_area("Histórico de processamento", "\n".join(logs), height=180, key="txt_log_web_1")

with aba2:
    st.subheader("Montagem — Evento Especial Mensal")
    proj_esp = st.text_input(
        "1. Informe o nome do Projeto:",
        placeholder="Ex: BELEZA NÃO TEM IDADE / OUTUBRO ROSA / NOVEMBRO AZUL...",
        key="inp_proj_esp",
    )
    igreja_esp = st.text_input(
        "2. Agora Informe o Nome da Igreja:",
        placeholder="Ex: CATEDRAL / FAROL / SÃO MIGUEL DOS CAMPOS - SEDE...",
        key="inp_igreja_esp",
    )
    moldura_esp_up = st.file_uploader(
        "3. Adicione a Moldura do Evento:",
        type=["png", "jpg", "jpeg", "jpe", "image/jpeg", "webp"],
        accept_multiple_files=False,
        key="up_mold_esp",
    )
    fotos_esp_up = st.file_uploader(
        "4. Selecione as Fotos Limpas e Gerar Álbum do Evento Especial 🚀",
        type=["jpg", "jpeg", "jpe", "image/jpeg", "png", "webp"],
        accept_multiple_files=True,
        key="up_fotos_esp",
    )

    if st.button("Gerar Álbum do Evento Especial (.ZIP)", type="primary", key="btn_esp"):
        if not proj_esp.strip():
            st.error("Informe o nome do Projeto antes de importar as fotos.")
        elif not igreja_esp.strip():
            st.error("Digite o nome da Igreja antes de importar as fotos.")
        elif not moldura_esp_up:
            st.error("Importe a moldura do Evento Especial antes de gerar o álbum.")
        elif not fotos_esp_up:
            st.error("Selecione pelo menos uma foto para processar.")
        else:
            pasta_mold_temp = tempfile.mkdtemp(prefix="calebe_mold_esp_")
            try:
                caminhos_mold = salvar_arquivos_upload([moldura_esp_up], pasta_mold_temp)
                formato_padrao = cfg.get("formato_instagram", "1136x1408")
                with st.spinner("Processando Evento Especial..."):
                    z_bytes, z_nome, logs = processar_pacote_web(
                        arquivos_fotos=fotos_esp_up,
                        nome_projeto=proj_esp.strip(),
                        nome_igreja=igreja_esp.strip(),
                        caminho_moldura=caminhos_mold[0],
                        formato_str=formato_padrao,
                        qualidade_jpg=int(cfg.get("qualidade_jpg", 95)),
                        melhoria_ativa=bool(cfg.get("melhoria_automatica", True)),
                    )
                st.session_state.resultado_web = ("evento", z_bytes, z_nome, logs)
            finally:
                shutil.rmtree(pasta_mold_temp, ignore_errors=True)

    if st.session_state.resultado_web and st.session_state.resultado_web[0] == "evento":
        _, z_bytes, z_nome, logs = st.session_state.resultado_web
        st.download_button(
            label=f"Baixar {z_nome}",
            data=z_bytes,
            file_name=z_nome,
            mime="application/zip",
            key="dl_esp_zip",
        )
        st.text_area("Histórico do Evento Especial", "\n".join(logs), height=180, key="txt_log_web_2")

with aba3:
    st.subheader("Banco de Molduras (20 Projetos)")
    os.makedirs(MOLDURAS_DIR, exist_ok=True)
    for p in PROJETOS:
        cfg_p = cfg.get("projetos_config", {}).get(p, {})
        caminho_m = resolver_moldura_por_nome(p, MOLDURAS_DIR, arquivo_configurado=cfg_p.get("arquivo_moldura"))
        if caminho_m and os.path.exists(caminho_m):
            st.write(f"**{p}** — Identificada: `{os.path.basename(caminho_m)}`")
        else:
            st.write(f"**{p}** — Pendente")

with aba4:
    st.subheader("Configurações Gerais")
    formato_atual = cfg.get("formato_instagram", "1136x1408")
    novo_formato = st.selectbox(
        "Formato padrão Instagram:",
        ["1136x1408", "1080x1080"],
        index=0 if formato_atual == "1136x1408" else 1,
    )
    nova_melhoria = st.checkbox(
        "Aplicar melhoria automática de brilho, contraste e cor antes da moldura",
        value=bool(cfg.get("melhoria_automatica", True)),
    )
    nova_qualidade = st.slider(
        "Qualidade JPG:",
        min_value=70,
        max_value=100,
        value=int(cfg.get("qualidade_jpg", 95)),
    )
    if st.button("Salvar Configurações", key="btn_salvar_web"):
        cfg["formato_instagram"] = novo_formato
        cfg["melhoria_automatica"] = bool(nova_melhoria)
        cfg["qualidade_jpg"] = int(nova_qualidade)
        for p in PROJETOS:
            cfg["projetos_config"][p]["formato"] = novo_formato
        st.session_state.cfg = cfg
        st.success("Configurações atualizadas para a sessão!")
