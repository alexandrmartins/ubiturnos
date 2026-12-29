"""Comandos do Telegram. Só o dono do bot é obedecido."""
import os
import re
import threading
import time
from html import escape

import requests

from configuracao import analisar_turno

AJUDA = """<b>Comandos</b>
/config - ver a configuração
/ano 2026/27 - escolher o ano letivo
/semestre 1 - escolher o semestre
/turnos - ver os turnos da última verificação
/turno 17859 PL2 PL1 - turnos preferidos, por ordem
/remover 17859 - esquecer uma disciplina
/auto on - inscrever automaticamente (/auto off desliga)
/verificar - verificar já"""


def _resumo(d):
    linhas = [f"<b>Ano letivo:</b> {escape(str(d['ano'] or 'o do site'))}",
              f"<b>Semestre:</b> {escape(str(d['semestre'] or 'o do site'))}", f"<b>Inscrição automática:</b> {'LIGADA' if d['auto'] is True else 'desligada'}",
              "<b>Turnos preferidos:</b>"]
    linhas += [f"{escape(c)}: {escape(', '.join(t))}" for c, t in sorted(d["turnos"].items())] or ["nenhum"]
    return "\n".join(linhas)


def executar(texto, config, acordar):
    """Executa um comando e devolve a resposta."""
    partes = texto.strip().split(maxsplit=1)
    comando = partes[0].split("@")[0].lower()
    resto = partes[1].strip() if len(partes) > 1 else ""

    if comando == "/config":
        return _resumo(config.ler())

    if comando == "/ano":
        m = re.fullmatch(r"(20\d\d)(?:\s*/\s*(?:20)?(\d\d))?", resto)
        if not m or (m[2] and int(m[2]) != (int(m[1]) + 1) % 100):
            return "Usa, por exemplo: /ano 2026/27"
        ano = f"{m[1]}/{(int(m[1]) + 1) % 100:02d}"
        d = config.definir_periodo(ano=ano)
        acordar.set()
        return "Guardado. Vou verificar já.\n\n" + _resumo(d)

    if comando == "/semestre":
        if resto not in ("1", "2"):
            return "Usa /semestre 1 ou /semestre 2"
        d = config.definir_periodo(semestre=int(resto))
        acordar.set()
        return "Guardado. Vou verificar já.\n\n" + _resumo(d)

    if comando == "/turnos":
        return "\n".join(escape(o) for o in config.ultimas_opcoes) or "Ainda não há turnos lidos."

    if comando == "/turno":
        codigo, *turnos = re.findall(r"\w+", resto) or [""]
        turnos = list(dict.fromkeys(t.upper() for t in turnos))
        if not codigo.isdigit() or not turnos or not all(re.fullmatch(r"[A-Z]+\d\w*", t) for t in turnos):
            return "Usa, por exemplo: /turno 17859 PL2 PL1\nO código está em /turnos."
        d = config.ler()
        if not d["ano"] or not d["semestre"]:
            return "Escolhe primeiro o /ano e o /semestre."
        # Uma disciplina pode exigir um turno de cada tipo (PL, TP...), com ordem própria.
        por_tipo = {}
        for t in turnos:
            por_tipo.setdefault(re.match(r"[A-Z]+", t)[0], []).append(t)
        d = config.alterar(lambda x: x["turnos"].update({f"{codigo}-{k}": v for k, v in por_tipo.items()}))
        existentes = {(t["codigo"], t["turno"]) for t in map(analisar_turno, config.ultimas_opcoes) if t}
        faltam = [t for t in turnos if (codigo, t) not in existentes]
        aviso = f"\n\n⚠️ Não vi no site: {escape(codigo)} {escape(', '.join(faltam))}" if faltam else ""
        acordar.set()
        return "Guardado.\n\n" + _resumo(d) + aviso

    if comando == "/remover":
        chaves = [c for c in config.ler()["turnos"] if resto and resto.upper() in (c, c.split("-")[0])]
        if not chaves:
            return "Não encontrei. Usa, por exemplo: /remover 17859 ou /remover 17859-PL"
        return "Removido.\n\n" + _resumo(config.alterar(
            lambda x: [x["turnos"].pop(c, None) for c in chaves]))

    if comando == "/auto":
        if resto.lower() not in ("on", "off"):
            return "Usa /auto on ou /auto off"
        ligar = resto.lower() == "on"
        d = config.ler()
        if ligar and not (d["ano"] and d["semestre"] and d["turnos"]):
            return "Escolhe primeiro o /ano, o /semestre e pelo menos um /turno."
        d = config.alterar(lambda x: x.update(auto=ligar))
        acordar.set()
        return ("Vou inscrever-te assim que abrir um destes turnos.\n\n" if ligar else "Só aviso.\n\n") + _resumo(d)

    if comando == "/verificar":
        acordar.set()
        return "Vou verificar já."

    return AJUDA


def iniciar(token, chat_id, config, enviar, acordar):
    # Numa conversa privada, o ID do chat é o do utilizador. Num grupo, tem de vir à parte.
    dono = os.environ.get("TELEGRAM_USER_ID") or ("" if str(chat_id).startswith("-") else str(chat_id))
    if not dono:
        print("Comandos desligados: num grupo é preciso definir TELEGRAM_USER_ID no .env.")
        return
    arranque = time.time()

    def ouvir():
        proximo = 0
        while True:
            try:
                r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=60,
                                 params={"offset": proximo, "timeout": 50, "allowed_updates": '["message"]'})
                if r.status_code != 200:
                    print(f"Telegram getUpdates: HTTP {r.status_code}")
                    time.sleep(15)
                    continue
                for u in r.json()["result"]:
                    proximo = u["update_id"] + 1
                    m = u.get("message", {})
                    texto = m.get("text", "")
                    # Ignora estranhos e comandos antigos, enviados com o bot parado.
                    if str(m.get("from", {}).get("id")) != dono or not texto.startswith("/") or m["date"] < arranque - 60:
                        continue
                    try:
                        resposta = executar(texto, config, acordar)
                    except Exception as e:
                        print(f"Erro no comando: {type(e).__name__}")
                        resposta = "Não consegui executar o comando. Vê se o config.json é válido."
                    enviar(resposta, m["chat"]["id"])
            except Exception as e:
                # Só o tipo: a mensagem do erro pode incluir o URL com o token.
                print(f"Erro a ler comandos: {type(e).__name__}")
                time.sleep(15)

    threading.Thread(target=ouvir, daemon=True).start()
