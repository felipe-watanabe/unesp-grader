# unesp-grader

[English](README.md) · [Português](README.pt-BR.md)

Aplicativo desktop local-first e multiplataforma para corrigir **questões abertas da 2ª fase da UNESP (Vunesp)**. Transcreve a resposta manuscrita do aluno e a corrige passo a passo contra um espelho enviado (ou uma resposta derivada por IA), atribuindo crédito parcial proporcional com feedback em pt-BR.

Windows 10/11 · Ubuntu Linux · macOS

---

## Arquitetura

Cliente-servidor estritamente desacoplado, somente loopback (`127.0.0.1`):

| Processo | Endereço | Papel |
| --- | --- | --- |
| Backend FastAPI | `127.0.0.1:8000` | REST versionado (`/api/v1/...`), pipeline de correção, persistência, exportação |
| UI Streamlit | `127.0.0.1:8501` | Cliente HTTP fino (`httpx`), totalmente em pt-BR |
| Orquestrador CLI | — | Sobe os dois como subprocessos, aguarda o health check e abre o navegador |

A **fronteira de importação** proíbe `src/ui/` de importar qualquer pacote do backend, de modo que um cliente Flutter ou Tauri possa substituir a UI no futuro sem reescrever a lógica de negócio.

## Funcionalidades (MVP atual — correção de questões)

- Enviar a resposta do aluno como **PDF ou imagem**
- Fornecer o enunciado de três formas: **texto digitado**, **upload de PDF/imagem** ou **embutido no documento de resposta**
- Transcrição diplomática, linha a linha, fiel ao original (marcadores `[RASURA]` / `[ILEGÍVEL]`)
- Enviar o **espelho de correção** (PDF/imagem) — ou deixar a **IA derivar a resposta** quando não houver
- Correção passo a passo com **crédito parcial** e feedback em pt-BR
- Exportar relatório em **PDF** (`fpdf2`) ou **Markdown**

A correção de redação (rubrica Vunesp, 0–28) é uma **funcionalidade futura, adiada**.

## Stack tecnológica

Python 3.12+ via `uv` · FastAPI + Pydantic v2 · Streamlit · `openai` (AsyncOpenAI) · `httpx` · Pillow + `opencv-python-headless` · `pymupdf` · `fpdf2` · `aiosqlite` · `keyring` · `tenacity` · `platformdirs`

## Início rápido

```bash
# Windows PowerShell, Ubuntu bash ou macOS zsh
uv sync
uv run unesp-grader              # inicia API + UI e abre o navegador
uv run unesp-grader api-only     # apenas o backend (para clientes externos)
uv run unesp-grader set-secrets  # grava as credenciais do gateway com segurança
```

## Configuração dos modelos

Os modelos são definidos no `.env` (veja `.env.example`): `OCR_MODEL` (transcrição), `STEM_GRADER_MODEL` (correção de questões) e `ESSAY_GRADER_MODEL` (redação, futura). O gateway é selecionado via `GATEWAY_PROVIDER`.

**DeepSeek** (provedor de primeira classe):

```env
GATEWAY_PROVIDER=deepseek
GATEWAY_API_KEY=sk-...
OCR_MODEL=deepseek-flash
STEM_GRADER_MODEL=deepseek-flash
```

`deepseek-flash` é capaz de visão (use para OCR e correção); `deepseek-v4-pro` é somente texto. O OpenRouter usa slugs `provedor/modelo`; DeepSeek e provedores genéricos usam nomes de modelo simples.

## Estrutura do projeto

```
src/
├── cli.py              # orquestrador (subprocessos + health gate + shutdown)
├── core/               # configuração + gerenciador de segredos
├── gateway/            # cliente gerenciado do gateway de IA (wrapper do AsyncOpenAI)
├── vision/             # pré-processamento de imagem + PDF (EXIF/resize/CLAHE/rasterização)
├── pipeline/           # transcrição (Estágio 1) + avaliação (Estágio 2)
├── db/                 # repositório SQLite + cache de OCR
├── export/             # geração de relatórios em PDF + Markdown
├── api/                # rotas FastAPI + schemas Pydantic
└── ui/                 # cliente fino Streamlit (pt-BR)
tests/
.specs/                 # artefatos de desenvolvimento spec-driven (veja abaixo)
```

## Testes

`pytest` (unitário + integração), `mypy` (typecheck), `ruff` (lint/format).

```bash
pytest -q                          # executa os testes
python -m compileall -q src tests  # checagem de sintaxe
mypy src tests                     # typecheck
ruff check . && ruff format .      # lint + format
```

## Privacidade (LGPD)

Provas manuscritas são dados pessoais sensíveis sob a LGPD brasileira. Todo o processamento é local-first; os dados de imagem/transcrição só são transmitidos ao gateway de IA configurado durante a correção. Veja a nota de retenção/anonimização nos cabeçalhos dos relatórios gerados.

## Desenvolvimento spec-driven

Requisitos, design e tarefas vivem em `.specs/features/` em pastas numeradas (`NN-nome` = ordem de implementação). Veja `AGENTS.md` para as convenções legíveis por máquina.

---

> Se a tradução divergir, a versão em inglês (`README.md`) é a canônica.
