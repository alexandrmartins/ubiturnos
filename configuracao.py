"""Ano, semestre e turnos preferidos, guardados em config/config.json."""
import json
import os
import re
import threading

FICHEIRO = os.environ.get("CONFIG_FILE", "/app/config/config.json")
VAZIA = {"ano": None, "semestre": None, "auto": False, "turnos": {}}

# Exemplo: "17859 - Projeto V/1 (17859-PL3) [FECHADO]"
_TURNO = re.compile(r"\((\d+)-([A-Za-z]+)(\d\w*)\)\s*(?:\[([^\]]+)\])?\s*$")


def analisar_turno(texto):
    m = _TURNO.search(texto)
    if not m:
        return None
    codigo, tipo, numero, estado = m.groups()
    return {"codigo": codigo, "tipo": tipo.upper(), "turno": (tipo + numero).upper(), "livre": estado is None}


def escolher_livres(preferencias, opcoes):
    """Para cada "codigo-tipo", devolve (turno, posição) da melhor preferência livre."""
    livres = {(t["codigo"], t["turno"]) for t in map(analisar_turno, opcoes) if t and t["livre"]}
    resultado = {}
    for chave, turnos in preferencias.items():
        codigo = chave.split("-")[0]
        for posicao, turno in enumerate(turnos, 1):
            if (codigo, turno.upper()) in livres:
                resultado[chave] = (turno.upper(), posicao)
                break
    return resultado


class Configuracao:
    def __init__(self, ficheiro=FICHEIRO):
        self.ficheiro = ficheiro
        self.ultimas_opcoes = []
        self._trinco = threading.RLock()

    def ler(self):
        """Lê sempre do disco, para apanhar alterações feitas à mão."""
        with self._trinco:
            try:
                with open(self.ficheiro, encoding="utf-8") as f:
                    return {**VAZIA, "turnos": {}, **json.load(f)}
            except FileNotFoundError:
                return {**VAZIA, "turnos": {}}

    def alterar(self, funcao):
        with self._trinco:
            dados = self.ler()
            funcao(dados)
            pasta = os.path.dirname(self.ficheiro)
            os.makedirs(pasta, exist_ok=True)
            temporario = self.ficheiro + ".tmp"
            with open(temporario, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
            # O contentor corre como root: entrega o ficheiro ao dono da pasta.
            dono = os.stat(pasta)
            try:
                os.chown(temporario, dono.st_uid, dono.st_gid)
            except PermissionError:
                pass
            os.replace(temporario, self.ficheiro)
            return dados

    def definir_periodo(self, **valores):
        """Muda o ano ou o semestre. Limpa as preferências e desliga a inscrição automática."""
        def f(d):
            if any(d[k] != v for k, v in valores.items()):
                d.update(valores)
                d["turnos"] = {}
                d["auto"] = False
        return self.alterar(f)
