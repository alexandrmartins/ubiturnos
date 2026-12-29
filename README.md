# ubiturnosdocker

Vigia a caixa de inscrição em turnos da UBI e avisa no Telegram quando as opções mudam. Verifica de 5 em 5 minutos.

## Utilização

```bash
cp .env.example .env   # preencher com as credenciais
chmod 600 .env
docker compose up -d --build
```

As credenciais ficam só no `.env`, que não é incluído no Git.
