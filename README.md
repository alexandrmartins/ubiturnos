<div align="center">

# UBI Turnos

**Vigia a inscrição em turnos da Universidade da Beira Interior e avisa no Telegram quando algo muda.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-Chromium-43B02A?style=flat-square&logo=selenium&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?style=flat-square&logo=telegram&logoColor=white)

</div>

---

## Como funciona

```mermaid
flowchart LR
    A[Abrir o Chromium] --> B[Login na UBI]
    B --> C[Ler a caixa de turnos]
    C --> D{Mudou?}
    D -- Sim --> E[Avisar no Telegram]
    D -- Não --> F[Esperar 5 minutos]
    E --> F
    F --> A
```

- **Avisos de alterações:** envia a lista completa sempre que as opções mudam, com as fechadas riscadas.
- **Sessão expirada:** volta a fazer login automaticamente.
- **Falhas do site:** só avisa à segunda falha seguida, e volta a avisar quando o site recupera.
- **Memória:** fecha o browser no fim de cada verificação.

## Instalação

Precisas do Docker com o Compose e de um bot do Telegram, criado através do [@BotFather](https://t.me/BotFather).

```bash
git clone git@github.com:alexandrmartins/ubiturnos.git
cd ubiturnos
cp .env.example .env
chmod 600 .env
```

Preenche o `.env` e arranca:

```bash
docker compose up -d --build
```

O bot envia uma mensagem com as opções atuais assim que a primeira verificação termina.

## Configuração

| Variável | Descrição |
|---|---|
| `UBI_USER` | Utilizador da UBI |
| `UBI_PASS` | Palavra-passe da UBI |
| `TELEGRAM_TOKEN` | Token do bot |
| `TELEGRAM_CHAT_ID` | Chat que recebe os avisos de turnos |
| `TELEGRAM_CHAT_ID_ERROS` | Chat que recebe os avisos de erros (pode ser o mesmo) |

Todas são obrigatórias. Se um valor tiver caracteres especiais, como `$` ou `#`, põe-no entre plicas: `UBI_PASS='...'`.

### Ano, semestre e turnos

Escolhem-se com comandos no Telegram, sem reiniciar o contentor:

| Comando | O que faz |
|---|---|
| `/config` | Mostra a configuração atual |
| `/ano 2026/27` | Escolhe o ano letivo |
| `/semestre 1` | Escolhe o semestre |
| `/turnos` | Lista os turnos da última verificação |
| `/turno 17859 PL2 PL1` | Define os turnos preferidos, por ordem |
| `/remover 17859` | Esquece uma disciplina |
| `/auto on` | Liga a inscrição automática (`/auto off` desliga) |
| `/verificar` | Verifica já |

O bot avisa quando abre um turno preferido. Mudar de ano ou de semestre limpa as preferências e desliga a inscrição automática.

Tudo fica guardado em `config/config.json`, que também podes editar à mão:

```json
{
  "ano": "2026/27",
  "semestre": 1,
  "auto": false,
  "turnos": {
    "17859-PL": ["PL2", "PL1"]
  }
}
```

### Inscrição automática

Está desligada por omissão: o bot só avisa. Com `/auto on`, inscreve-te no melhor turno preferido que estiver livre.

- Só escolhe turnos da tua lista. Não verifica sobreposições no horário.
- Se já tiveres um turno do mesmo tipo nessa disciplina, não faz nada. Nunca troca nem remove inscrições.
- Depois de inscrever, relê o site e diz-te se a inscrição ficou confirmada.

Só o dono do bot pode dar ordens. Se `TELEGRAM_CHAT_ID` for um grupo, define também `TELEGRAM_USER_ID` no `.env`.

O intervalo entre verificações está na constante `MINUTOS`, em `monitor_ubi.py`.

## Comandos úteis

| Ação | Comando |
|---|---|
| Ver os registos | `docker compose logs -f` |
| Parar | `docker compose down` |
| Aplicar alterações ao código ou ao `.env` | `docker compose up -d --build` |

## Segurança

As credenciais ficam apenas no `.env`, que está excluído do Git e da imagem Docker. Nunca o partilhes nem o adiciones a um commit.

---

<sub>Projeto pessoal, sem ligação oficial à Universidade da Beira Interior.</sub>
