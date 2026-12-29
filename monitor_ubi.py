import os
import re
import time
import threading
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from selenium.webdriver.support.ui import WebDriverWait
from html import escape
from selenium.webdriver.support import expected_conditions as EC

import comandos
from configuracao import Configuracao, analisar_turno, escolher_livres

# --- Configurações ---
URL_LOGIN = "https://minha.ubi.pt/"
URL_REDIRECTOR = "https://academicos.ubi.pt/minhaRedirector.aspx?from=minha"
URL_CAIXA = "https://academicos.ubi.pt/alunos/inscricaoturnos.aspx"
URL_HORARIO = "https://academicos.ubi.pt/alunos/horariopessoal.aspx"
USER = os.environ["UBI_USER"]
PASS = os.environ["UBI_PASS"]
ID_CAIXA = "ContentPlaceHolder1_ddlDisc"
ID_ANO = "ContentPlaceHolder1_ddlAnoLect"
ID_SEMESTRE = "ContentPlaceHolder1_ddlSemestre"
ID_MODULO = "ContentPlaceHolder1_repModulos_"
MINUTOS = 5

# --- Configurações do Telegram ---
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
CHAT_ID_ERROS = os.environ["TELEGRAM_CHAT_ID_ERROS"]

def enviar_telegram(mensagem, chat_id_destino=None):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        payload = {
            "chat_id": chat_id_destino if chat_id_destino else CHAT_ID,
            "text": mensagem,
            "parse_mode": "HTML"
        }
        response = requests.post(url, data=payload, timeout=10)
        
        if response.status_code != 200:
            print(f"[{time.strftime('%H:%M:%S')}] ⚠️ Erro ao enviar para o Telegram (HTTP {response.status_code}): {response.text}")
            
    except requests.exceptions.Timeout:
        print(f"[{time.strftime('%H:%M:%S')}] ⚠️ Erro: Timeout ao tentar contactar a API do Telegram.")
    except Exception as e:
        print(f"[{time.strftime('%H:%M:%S')}] Erro ao enviar para o Telegram: {type(e).__name__}")

def iniciar_browser():
    options = webdriver.ChromeOptions()
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-software-rasterizer')
    options.add_argument('--disable-extensions')
    options.add_argument('--blink-settings=imagesEnabled=false')
    options.add_argument('--headless=new') 
    # O nome do programa varia conforme a distribuição.
    options.binary_location = next(
        (c for c in ('/usr/bin/chromium', '/usr/bin/chromium-browser') if os.path.exists(c)), '')

    driver = webdriver.Chrome(service=Service('/usr/bin/chromedriver'), options=options)
    driver.set_page_load_timeout(30)
    driver.set_script_timeout(30)
    return driver

def fazer_login(driver):
    print(f"[{time.strftime('%H:%M:%S')}] A aceder a: {URL_LOGIN}")
    driver.get(URL_LOGIN)
    time.sleep(6) 
    
    try:
        user_field = driver.find_element(By.ID, "userNameInput")
        pass_field = driver.find_element(By.ID, "passwordInput")
        submit_btn = driver.find_element(By.ID, "submitButton")
        
        user_field.clear()
        user_field.send_keys(USER)
        pass_field.clear()
        pass_field.send_keys(PASS)
        submit_btn.click()
        
        time.sleep(5) 
        print(f"[{time.strftime('%H:%M:%S')}] Login no ADFS efetuado com sucesso!")
        
    except Exception as e:
        print(f"[{time.strftime('%H:%M:%S')}] ERRO: Campos de login não encontrados! A tirar screenshot para debug...")
        driver.save_screenshot("erro_login.png")
        raise e

    print(f"[{time.strftime('%H:%M:%S')}] A passar pelo redirecionador académico...")
    driver.get(URL_REDIRECTOR)
    time.sleep(4)

def formatar_para_telegram(opcoes):
    linhas_telegram = []
    for opt in opcoes:
        opt_escaped = escape(opt)
        if "FECHADO" in opt.upper():
            linhas_telegram.append(f"🔴 <s>{opt_escaped}</s>")
        else:
            linhas_telegram.append(f"🟢 {opt_escaped}")
    return "\n".join(linhas_telegram)

class ErroConfiguracao(Exception):
    """O ano ou semestre pedido não existe no site."""

def escolher_filtro(driver, id_filtro, valor):
    """Escolhe um valor num filtro (ano ou semestre) e espera que a página recarregue."""
    elemento = driver.find_element(By.ID, id_filtro)
    caixa = Select(elemento)
    if caixa.first_selected_option.text.strip() == valor:
        return
    if valor not in [o.text.strip() for o in caixa.options]:
        raise ErroConfiguracao(f"O site não tem a opção '{valor}'.")
    caixa.select_by_visible_text(valor)
    WebDriverWait(driver, 20).until(EC.staleness_of(elemento))
    WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.ID, id_filtro)))

def abrir_pagina(driver):
    driver.get(URL_CAIXA)
    WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, ID_CAIXA)))

def aplicar_periodo(driver, config):
    """Escolhe o ano e o semestre, e confirma que o site os manteve."""
    # O ano vem primeiro, porque mudá-lo pode alterar o semestre.
    pedido = (config["ano"], config["semestre"] and f"{config['semestre']}º Semestre")
    for id_filtro, valor in zip((ID_ANO, ID_SEMESTRE), pedido):
        if valor:
            escolher_filtro(driver, id_filtro, valor)
    atual = tuple(Select(driver.find_element(By.ID, i)).first_selected_option.text.strip()
                  for i in (ID_ANO, ID_SEMESTRE))
    if any(p and p != a for p, a in zip(pedido, atual)):
        raise RuntimeError("O site não manteve o ano ou o semestre escolhido.")
    return atual

def ler_opcoes(driver, config):
    """Abre a página, aplica os filtros e devolve (ano, semestre, textos da caixa)."""
    try:
        abrir_pagina(driver)
    except Exception:
        print("Caixa não encontrada. Sessão possivelmente expirada. A refazer login...")
        fazer_login(driver)
        abrir_pagina(driver)

    ano, semestre = aplicar_periodo(driver, config)
    textos = [o.text.strip() for o in Select(driver.find_element(By.ID, ID_CAIXA)).options]
    if not textos:
        raise RuntimeError("Caixa de turnos vazia (sessão expirada?).")
    return ano, semestre, [t for t in textos if analisar_turno(t)]

def avisar_preferidos(config, opcoes, ja_avisados):
    """Avisa quando abre um turno preferido. Devolve os que já foram avisados."""
    livres = escolher_livres(config["turnos"], opcoes)
    for chave, (turno, posicao) in livres.items():
        if ja_avisados.get(chave) != turno:
            codigo = chave.split("-")[0]
            enviar_telegram(
                f"🟢 <b>Turno livre: {escape(codigo)} {escape(turno)}</b> ({posicao}ª preferência)\n"
                f"Inscreve-te em {URL_CAIXA}")
    return {c: t for c, (t, _) in livres.items()}

def pode_inscrever(config):
    return config["auto"] is True and bool(config["ano"]) and bool(config["semestre"])

def ler_modulo(driver, texto, codigo, turno):
    """Escolhe um turno na caixa e lê o que a página mostra. None se não mostrar nada."""
    escolher_filtro(driver, ID_CAIXA, texto)
    nomes = driver.find_elements(By.CSS_SELECTOR, f"[id^='{ID_MODULO}lbNome_']")
    if not nomes:
        return None
    if len(nomes) != 1 or nomes[0].text.strip().upper() != f"{codigo}-{turno}":
        raise RuntimeError("A página mostrou um turno diferente do pedido.")
    ler = lambda nome: "".join(e.text.strip() for e in driver.find_elements(By.ID, f"{ID_MODULO}{nome}_0"))
    return {"estado": ler("lblBloq"), "cheio": ler("lblCheio"), "botao": ler("btnInscrever")}

def tipos_no_horario(driver, config):
    """Os "codigo-tipo" do horário pessoal, que inclui os turnos já fechados."""
    driver.get(URL_HORARIO)
    WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, ID_SEMESTRE)))
    aplicar_periodo(driver, config)
    return {f"{c}-{t.upper()}" for c, t in re.findall(r"\b(\d+)-([A-Za-z]+)\d\w*:", driver.page_source)}

def inscrever(driver, config, chave, turno, opcoes):
    """Tenta a inscrição num turno. Devolve (terminado, mensagem).

    O botão de inscrever e o de remover são o mesmo elemento: só o texto muda.
    Por isso, só se carrega nele se disser exatamente "Inscrever".
    """
    codigo, tipo = chave.split("-")
    nome = f"{codigo} {turno}"
    if chave in tipos_no_horario(driver, config):
        return True, f"Já tens um turno {tipo} de {codigo} no horário, por isso não mexi em nada."

    abrir_pagina(driver)
    aplicar_periodo(driver, config)
    # O horário pode demorar a atualizar: confirma também nos turnos do mesmo tipo.
    alvo = None
    for texto in dict.fromkeys(opcoes):
        t = analisar_turno(texto)
        if (t["codigo"], t["tipo"]) != (codigo, tipo):
            continue
        modulo = ler_modulo(driver, texto, codigo, t["turno"])
        if modulo and modulo["botao"] == "Remover":
            return True, f"Já estás inscrito em {codigo} {t['turno']}, por isso não mexi em nada."
        if t["turno"] == turno and t["livre"]:
            alvo = texto

    modulo = alvo and ler_modulo(driver, alvo, codigo, turno)
    if not modulo or modulo["estado"] != "Abertas" or modulo["cheio"] or modulo["botao"] != "Inscrever":
        return False, f"{nome} deixou de estar disponível. Continuo a tentar."

    botao = driver.find_element(By.ID, f"{ID_MODULO}btnInscrever_0")
    print(f"[{time.strftime('%H:%M:%S')}] A inscrever em {nome}...")
    try:
        botao.click()
        WebDriverWait(driver, 20).until(EC.staleness_of(botao))
        # Relê tudo do início: só conta como inscrito se o site o confirmar.
        abrir_pagina(driver)
        aplicar_periodo(driver, config)
        for o in Select(driver.find_element(By.ID, ID_CAIXA)).options:
            t = analisar_turno(o.text.strip())
            if t and (t["codigo"], t["turno"]) == (codigo, turno):
                modulo = ler_modulo(driver, o.text.strip(), codigo, turno)
                if modulo and modulo["botao"] == "Remover":
                    return True, f"✅ <b>Inscrição confirmada: {nome}</b>"
                break
    except Exception as e:
        print(f"Erro depois de inscrever: {type(e).__name__}")
    return True, (f"⚠️ <b>Tentei inscrever-te em {nome}, mas não consegui confirmar.</b>\n"
                  f"Não volto a tentar. Confirma em {URL_CAIXA}")

def monitorizar():
    config = Configuracao()
    acordar = threading.Event()
    comandos.iniciar(TELEGRAM_TOKEN, CHAT_ID, config, enviar_telegram, acordar)

    filtro_anterior = None
    pedido_anterior = None
    opcoes_anteriores = None
    ja_avisados = {}
    resolvidos = set()
    falhas_consecutivas = 0
    erro_config_anterior = None

    try:
        sem_semestre = not config.ler()["semestre"]
    except ValueError:
        sem_semestre = False  # O ciclo avisa que o ficheiro é inválido.
    if sem_semestre:
        enviar_telegram("🤖 <b>Bot UBI iniciado.</b> Ainda não escolheste o ano e o semestre, "
                        "por isso uso os que o site mostra.\n\n" + comandos.AJUDA)

    while True:
        acordar.clear()
        driver = None
        try:
            atual = config.ler()
            filtro = (atual["ano"], atual["semestre"])
            if filtro != filtro_anterior:
                filtro_anterior, opcoes_anteriores, ja_avisados = filtro, None, {}
            pedido = (filtro, atual["turnos"], atual["auto"])
            if pedido != pedido_anterior:
                pedido_anterior, resolvidos = pedido, set()

            driver = iniciar_browser()
            fazer_login(driver)
            ano, semestre, opcoes = ler_opcoes(driver, atual)

            # Se a configuração mudou durante a leitura, este resultado já não interessa.
            novo = config.ler()
            if (novo["ano"], novo["semestre"]) != filtro:
                acordar.set()
                continue

            config.ultimas_opcoes = opcoes
            print(f"[{time.strftime('%H:%M:%S')}] {ano}, {semestre}: {len(opcoes)} turnos")
            lista = formatar_para_telegram(opcoes) or "(nenhum turno)"
            if opcoes_anteriores is None:
                enviar_telegram(f"🤖 <b>A vigiar {escape(ano)}, {escape(semestre)}</b>\n{lista}")
            elif opcoes != opcoes_anteriores:
                enviar_telegram(f"🚨 <b>Os turnos mudaram</b> ({escape(ano)}, {escape(semestre)})\n\n{lista}")
            opcoes_anteriores = opcoes
            novos_avisos = avisar_preferidos(novo, opcoes, ja_avisados)
            for chave, turno in novos_avisos.items():
                # Relê a configuração: /auto off tem de valer até ao último momento.
                if chave in resolvidos or config.ler() != novo or not pode_inscrever(novo):
                    continue
                terminado, mensagem = inscrever(driver, novo, chave, turno, opcoes)
                if terminado:
                    resolvidos.add(chave)
                if terminado or ja_avisados.get(chave) != turno:
                    enviar_telegram(mensagem)
            ja_avisados = novos_avisos

            if falhas_consecutivas >= 2:
                enviar_telegram("✅ <b>Site da UBI recuperado.</b> A monitorização foi retomada.", CHAT_ID_ERROS)
            falhas_consecutivas = 0
            erro_config_anterior = None

        except ErroConfiguracao as e:
            print(f"[{time.strftime('%H:%M:%S')}] Configuração inválida: {e}")
            if str(e) != erro_config_anterior:
                enviar_telegram(f"⚠️ {escape(str(e))} Corrige com /ano ou /semestre.")
                erro_config_anterior = str(e)

        except Exception as e:
            falhas_consecutivas += 1
            print(f"[{time.strftime('%H:%M:%S')}] Falha {falhas_consecutivas}: {e}")
            # Só avisa à segunda falha seguida, para evitar falsos alarmes e spam.
            if falhas_consecutivas == 2:
                enviar_telegram(f"❌ <b>A verificação falhou 2 vezes seguidas.</b>\n"
                                f"<code>{escape(str(e)[:150])}</code>", CHAT_ID_ERROS)

        finally:
            if driver:
                try:
                    driver.quit()
                except Exception:
                    pass

        # Espera pela próxima verificação, ou até um comando pedir uma já.
        acordar.wait(MINUTOS * 60)

if __name__ == "__main__":
    monitorizar()
