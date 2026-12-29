import os
import time
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from selenium.webdriver.support.ui import WebDriverWait
from html import escape
from selenium.webdriver.support import expected_conditions as EC

# --- Configurações ---
URL_LOGIN = "https://minha.ubi.pt/"
URL_REDIRECTOR = "https://academicos.ubi.pt/minhaRedirector.aspx?from=minha"
URL_CAIXA = "https://academicos.ubi.pt/alunos/inscricaoturnos.aspx"
USER = os.environ["UBI_USER"]
PASS = os.environ["UBI_PASS"]
ID_CAIXA = "ContentPlaceHolder1_ddlDisc" 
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
        print(f"[{time.strftime('%H:%M:%S')}] ⚠️ Erro crítico ao enviar mensagem para o Telegram: {e}")

def iniciar_browser():
    options = webdriver.ChromeOptions()
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-software-rasterizer')
    options.add_argument('--disable-extensions')
    options.add_argument('--blink-settings=imagesEnabled=false')
    options.add_argument('--headless=new') 
    options.binary_location = '/usr/bin/chromium-browser' 
    
    servico = Service('/usr/bin/chromedriver') 
    
    try:
        driver = webdriver.Chrome(service=servico, options=options)
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(30)
        return driver
    except Exception:
        options.binary_location = '/usr/bin/chromium'
        driver = webdriver.Chrome(service=servico, options=options)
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

def monitorizar():
    opcoes_anteriores = None
    falhas_consecutivas = 0

    while True:
        driver = None
        try:
            print(f"[{time.strftime('%H:%M:%S')}] A iniciar o browser invisível...")
            driver = iniciar_browser()
            print(f"[{time.strftime('%H:%M:%S')}] Browser iniciado com sucesso!")
            fazer_login(driver)

            print(f"\n--- Verificação: {time.strftime('%H:%M:%S')} ---")
            driver.get(URL_CAIXA)
            time.sleep(4)

            if "adfs" in driver.current_url.lower() or "public" in driver.current_url.lower():
                print(f"⚠️ Sessão inválida detetada por URL. A refazer login...")
                fazer_login(driver)
                driver.get(URL_CAIXA)
                time.sleep(4)

            try:
                elemento_caixa = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.ID, ID_CAIXA))
                )
                caixa = Select(elemento_caixa)
                opcoes_atuais = [opcao.text for opcao in caixa.options]
            except Exception:
                print(f"⚠️ Elemento '{ID_CAIXA}' não encontrado. Sessão possivelmente expirada. A refazer login...")
                fazer_login(driver)
                driver.get(URL_CAIXA)
                time.sleep(4)
                
                elemento_caixa = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.ID, ID_CAIXA))
                )
                caixa = Select(elemento_caixa)
                opcoes_atuais = [opcao.text for opcao in caixa.options]

            if len(opcoes_atuais) == 0:
                print(f"⚠️ Caixa vazia detetada! A refazer login e a avisar no Telegram...")
                enviar_telegram(f"⚠️ <b>Aviso UBI ({time.strftime('%H:%M:%S')}):</b> Caixa de turnos vazia detetada (sessão expirada). A refazer login automaticamente...", CHAT_ID_ERROS)
                
                fazer_login(driver)
                driver.get(URL_CAIXA)
                time.sleep(4)
                
                caixa = Select(driver.find_element(By.ID, ID_CAIXA))
                opcoes_atuais = [opcao.text for opcao in caixa.options]
                
                lista_recuperada = formatar_para_telegram(opcoes_atuais)
                enviar_telegram(f"✅ Sessão recuperada com sucesso! Opções atuais detetadas:\n{lista_recuperada}")

            lista_consola = "\n".join([f"- {opt}" for opt in opcoes_atuais])
            lista_telegram = formatar_para_telegram(opcoes_atuais)

            if opcoes_anteriores is None:
                opcoes_anteriores = opcoes_atuais
                print(f"✅ Monitorização ativa! Encontradas {len(opcoes_atuais)} opções:\n{lista_consola}")
                enviar_telegram(f"🤖 <b>Bot UBI Iniciado!</b>\nA vigiar a caixa de turnos. Opções iniciais:\n{lista_telegram}")
            
            elif opcoes_atuais != opcoes_anteriores:
                print("\a")
                print(f"🚨 ATENÇÃO: As opções da caixa foram atualizadas! 🚨")
                print(f"Novas opções:\n{lista_consola}")
                
                mensagem_alerta = f"🚨 <b>ATENÇÃO: UBI Atualizada!</b>\nAs opções da caixa de seleção mudaram!\n\nNovas opções:\n{lista_telegram}"
                enviar_telegram(mensagem_alerta)
                
                opcoes_anteriores = opcoes_atuais
            
            else:
                print(f"Status: Nenhuma alteração detetada.")
                print(f"Opções atuais ({len(opcoes_atuais)}):\n{lista_consola}")

            if falhas_consecutivas >= 2:
                enviar_telegram("✅ <b>Site da UBI Recuperado!</b> O site voltou a estar online e a monitorização foi retomada.", CHAT_ID_ERROS)
            
            falhas_consecutivas = 0

        except Exception as e:
            erro_str = str(e)
            falhas_consecutivas += 1
            
            print(f"[{time.strftime('%H:%M:%S')}] Erro detetado (Falha {falhas_consecutivas}): {erro_str}")
            
            if falhas_consecutivas == 1:
                print(f"[{time.strftime('%H:%M:%S')}] Primeira falha. A ignorar o alerta do Telegram para evitar falsos alarmes...")
            elif falhas_consecutivas == 2:
                erro_escapado = escape(erro_str[:150])
                enviar_telegram(f"❌ <b>Erro Crítico UBI ({time.strftime('%H:%M:%S')}):</b> O site falhou 2 vezes seguidas. Possivelmente em baixo.\n\nDetalhe: <code>{erro_escapado}</code>", CHAT_ID_ERROS)
            else:
                print(f"[{time.strftime('%H:%M:%S')}] O site continua em baixo. Alerta do Telegram silenciado para evitar spam.")

        finally:
            if driver:
                try:
                    driver.quit()
                except:
                    pass
                driver = None
                print(f"[{time.strftime('%H:%M:%S')}] Browser encerrado com sucesso. RAM libertada.")

        print(f"A aguardar {MINUTOS} minutos para a próxima verificação...")
        time.sleep(MINUTOS * 60)

if __name__ == "__main__":
    monitorizar()
