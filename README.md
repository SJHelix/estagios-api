# Estágios API

API em FastAPI para coletar e consultar estágios **somente em João Pessoa/PB**.

## Fontes de vagas

- **CIEE** (padrão): usa a vitrine pública de vagas do CIEE. Não exige chave de API.
- **BNE** (padrão): usa a vitrine pública do BNE. Não exige chave e fornece a data de publicação da vaga.
- **Adzuna** (opcional): só é ativado quando `ADZUNA_APP_ID` e `ADZUNA_APP_KEY` estão configurados. O Adzuna tem plano gratuito para desenvolvedores.
- **Greenhouse** (opcional): ativado por `GREENHOUSE_BOARDS` com tokens de empresas separados por vírgula (ex.: `stone,nubank`). Não exige chave e usa `first_published` como data de publicação.

O Jooble foi removido do projeto.

> O Greenhouse não possui diretório público de boards: cada empresa tem um
> token próprio. O provider só consulta os tokens informados em
> `GREENHOUSE_BOARDS`. Boards sem vagas em João Pessoa simplesmente não
> retornam resultados.

### Data de publicação

A API pública do CIEE não expõe a data de publicação da vaga. Para preencher
`published_at`, a importação também consulta o BNE, cujo HTML traz `ReleaseDate`
(e, como alternativa, `PostDate`). Quando o Adzuna está configurado, o campo
`created` também é usado. Vagas do CIEE permanecem com `published_at` nulo
quando não há outra fonte para a mesma vaga.

## Localização fixa

A coleta é limitada a:

- Cidade: `João Pessoa`
- UF: `PB`

Esses valores podem ser alterados por `TARGET_CITY` e `TARGET_STATE`, mas o padrão já atende João Pessoa/PB.

## Configuração

Crie um `.env` a partir do exemplo:

```bash
cp .env.example .env
```

Variáveis obrigatórias:

```env
DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/estagios
ADMIN_TOKEN=um-token-secreto
PANEL_USER=admin
PANEL_PASSWORD=uma-senha-forte
```

Variáveis opcionais:

```env
CORS_ORIGINS=http://localhost:3000

# Adzuna (opcional)
ADZUNA_APP_ID=
ADZUNA_APP_KEY=
```

> `PANEL_USER` e `PANEL_PASSWORD` protegem o painel por HTTP Basic. Se
> qualquer uma delas estiver vazia, o painel responde **503** em vez de abrir
> sem proteção. No Render, defina as duas em **Environment** e faça o deploy.

## Executar

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Documentação interativa: `http://localhost:8000/docs`

Painel de teste: `http://localhost:8000/painel`

O painel mostra o status da API (com spinner de "acordando" para serviços em
sleep), estatísticas, vagas com filtros e detalhes das vagas.

### Login do painel

O painel (`/`, `/painel` e `/index.html` no navegador) pede usuário e senha
via HTTP Basic, usando `PANEL_USER` e `PANEL_PASSWORD`. O navegador abre a
janela de login automaticamente.

Acesso via `curl`:

```bash
curl -u admin:uma-senha-forte http://localhost:8000/painel
```

O `GET /` continua público para clientes de API: sem `Accept: text/html`,
ele retorna o JSON de identificação da API, sem pedir login. As rotas de
leitura (`/vagas`, `/estatisticas`, `/fontes`) e as rotas admin continuam
com o comportamento anterior; as rotas admin seguem exigindo
`X-Admin-Token`.

## Endpoints

- `GET /vagas` — lista estágios salvos. Por padrão filtra João Pessoa.
- `GET /vagas/{id}` — detalhe de uma vaga salva.
- `GET /estatisticas` — totais por modalidade e área (somente João Pessoa).
- `GET /fontes` — lista as fontes disponíveis/configuradas.
- `POST /admin/buscar` — busca nas fontes, grava/atualiza no banco e retorna as vagas encontradas. Requer `X-Admin-Token`.
- `POST /admin/importar` — mesma busca/gravação, mas retorna apenas os contadores. Requer `X-Admin-Token`.

A busca acontece **somente quando você chama** `/admin/buscar` ou
`/admin/importar`. Não há coleta automática nem agendamento.

### Fontes disponíveis

```bash
curl http://localhost:8000/fontes
```

```json
{"fontes": ["ciee", "bne"]}
```

### Buscar e atualizar o banco

```bash
curl -X POST http://localhost:8000/admin/buscar \
  -H "Content-Type: application/json" \
  -H "X-Admin-Token: um-token-secreto" \
  -d '{"keywords": "estágio", "page": 1}'
```

Para consultar só o CIEE, use `sources`:

```bash
curl -X POST http://localhost:8000/admin/buscar \
  -H "Content-Type: application/json" \
  -H "X-Admin-Token: um-token-secreto" \
  -d '{"keywords": "estágio", "page": 1, "sources": ["ciee"]}'
```

Cada item retornado tem `status`: `"novo"` ou `"atualizado"`. A resposta também
traz `received`, `inserted`, `updated`, `skipped`, `sources` e `errors`.

### Importar (somente contadores)

```bash
curl -X POST http://localhost:8000/admin/importar \
  -H "Content-Type: application/json" \
  -H "X-Admin-Token: um-token-secreto" \
  -d '{"keywords": "estágio", "page": 1, "sources": ["ciee", "bne"]}'
```

## Testes

```bash
python -m pytest -q
```
