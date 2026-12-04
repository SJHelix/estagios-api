# Estágios API

API em FastAPI para coletar e consultar estágios presenciais/híbridos em
**João Pessoa/PB** e estágios **remotos de todo o Brasil**.

## Fontes de vagas

- **CIEE** (padrão): usa a vitrine pública de vagas do CIEE. Não exige chave de API.
- **BNE** (padrão): usa a vitrine pública do BNE. Não exige chave e fornece a data de publicação da vaga.
- **Adzuna** (opcional): só é ativado quando `ADZUNA_APP_ID` e `ADZUNA_APP_KEY` estão configurados. O Adzuna tem plano gratuito para desenvolvedores.
- **Greenhouse** (opcional): ativado por `GREENHOUSE_BOARDS` com tokens de empresas separados por vírgula (ex.: `stone,nubank`). Não exige chave e usa `first_published` como data de publicação.

O Jooble foi removido do projeto.

> O Greenhouse não possui diretório público de boards: cada empresa tem um
> token próprio. O provider só consulta os tokens informados em
> `GREENHOUSE_BOARDS`. Vagas presenciais/híbridas fora de João Pessoa são
> descartadas; vagas remotas são aceitas quando a localização indica uma UF
> brasileira ou o Brasil.

### Data de publicação

A API pública do CIEE não expõe a data de publicação da vaga. Para preencher
`published_at`, a importação também consulta o BNE, cujo HTML traz `ReleaseDate`
(e, como alternativa, `PostDate`). Quando o Adzuna está configurado, o campo
`created` também é usado. Vagas do CIEE permanecem com `published_at` nulo
quando não há outra fonte para a mesma vaga.

## Regra de localização

Para estágios presenciais ou híbridos, a coleta é limitada a:

- Cidade: `João Pessoa`
- UF: `PB`

Vagas remotas podem ser de qualquer cidade/UF do Brasil. O BNE consulta a
vitrine de estágio em João Pessoa e também a vitrine nacional com o filtro
`HomeOffice=True`; as remotas nacionais e as vagas locais são consolidadas no
banco. As demais fontes aplicam a mesma regra ao normalizar os resultados.

`TARGET_CITY` e `TARGET_STATE` podem alterar a cidade usada para as vagas
presenciais/híbridas.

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
CORS_ORIGINS=http://localhost:3000,https://wandilsonfilho.github.io

# Chave do cookie de sessão do painel (se vazio, deriva da senha)
PANEL_SESSION_SECRET=

# Adzuna (opcional)
ADZUNA_APP_ID=
ADZUNA_APP_KEY=
```

> `PANEL_USER` e `PANEL_PASSWORD` protegem o painel por formulário de login.
> Se qualquer uma delas estiver vazia, o painel responde **503** em vez de
> abrir sem proteção. No Render, defina as duas em **Environment** e faça o
> deploy.

## Executar

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Documentação interativa: `http://localhost:8000/docs`

Painel de teste: `http://localhost:8000/painel`

O painel mostra o status da API (com spinner de "acordando" para serviços em
sleep), estatísticas, vagas com filtros, detalhes das vagas e uma área para
pesquisar nas fontes externas.

### Login do painel

O painel (`/`, `/painel` e `/index.html` no navegador) abre uma tela de login
com usuário e senha, usando `PANEL_USER` e `PANEL_PASSWORD`. Após o login, o
servidor grava um cookie de sessão **HttpOnly**, assinado com HMAC, válido por
12 horas. O botão **Sair** no topo do painel encerra a sessão.

A assinatura usa `PANEL_SESSION_SECRET` quando configurado. Se ficar vazio, a
chave é derivada de `PANEL_PASSWORD`; nesse caso, trocar a senha invalida as
sessões existentes.

Acesso via `curl`:

```bash
curl -c cookies.txt -X POST http://localhost:8000/painel/login \
  -d 'username=admin&password=uma-senha-forte'

curl -b cookies.txt http://localhost:8000/painel
```

O `GET /` continua público para clientes de API: sem `Accept: text/html`,
ele retorna o JSON de identificação da API, sem pedir login. As rotas de
leitura (`/vagas`, `/estatisticas`, `/fontes`) e as rotas admin continuam
com o comportamento anterior; as rotas admin seguem exigindo
`X-Admin-Token`.

### Pesquisar nas fontes pelo painel

Depois do login, o painel tem a seção **Pesquisar nas fontes**:

1. Digite a palavra-chave.
2. Marque as fontes desejadas (CIEE, BNE etc.).
3. Clique em **Buscar e atualizar**.

O painel chama `POST /painel/buscar`, autenticado pela **sessão do painel**
(não precisa informar o `X-Admin-Token` no navegador). A rota usa a mesma
lógica do `/admin/buscar`: consulta as fontes, grava/atualiza o banco e
devolve as vagas encontradas. Depois a lista e as estatísticas são
recarregadas automaticamente.

Se a sessão expirar, o painel volta para a tela de login. A coleta continua
sob demanda: nada é executado sem o clique no botão.

## Endpoints

- `GET /vagas` — lista estágios salvos. Por padrão inclui presenciais/híbridos
  de João Pessoa/PB e remotos de todo o Brasil.
- `GET /vagas/{id}` — detalhe de uma vaga salva.
- `GET /estatisticas` — totais por modalidade e área com a mesma regra de
  localização de `/vagas`.
- `GET /fontes` — lista as fontes disponíveis/configuradas.
- `POST /painel/buscar` — busca nas fontes e grava/atualiza. Requer sessão do painel; usado pelo formulário da interface.
- `POST /admin/buscar` — busca nas fontes, grava/atualiza no banco e retorna as vagas encontradas. Requer `X-Admin-Token`.
- `POST /admin/importar` — mesma busca/gravação, mas retorna apenas os contadores. Requer `X-Admin-Token`.

A busca acontece **somente quando você chama** `/painel/buscar`,
`/admin/buscar` ou `/admin/importar`. Não há coleta automática nem
agendamento.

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
