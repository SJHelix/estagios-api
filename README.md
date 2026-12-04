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
```

Variáveis opcionais:

```env
CORS_ORIGINS=http://localhost:3000

# Adzuna (opcional)
ADZUNA_APP_ID=
ADZUNA_APP_KEY=
```

## Executar

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Documentação interativa: `http://localhost:8000/docs`

## Endpoints

- `GET /vagas` — lista estágios. Por padrão filtra João Pessoa.
- `GET /vagas/{id}` — detalhe de uma vaga.
- `GET /estatisticas` — totais por modalidade e área (somente João Pessoa).
- `POST /admin/importar` — importa vagas. Requer o header `X-Admin-Token`.

Exemplo de importação:

```bash
curl -X POST http://localhost:8000/admin/importar \
  -H "Content-Type: application/json" \
  -H "X-Admin-Token: um-token-secreto" \
  -d '{"keywords": "estágio", "page": 1}'
```

Para filtrar por uma área específica:

```bash
curl -X POST http://localhost:8000/admin/importar \
  -H "Content-Type: application/json" \
  -H "X-Admin-Token: um-token-secreto" \
  -d '{"keywords": "direito", "page": 1}'
```

## Testes

```bash
python -m pytest -q
```
