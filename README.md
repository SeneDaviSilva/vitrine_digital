# Vitrine Digital

Projeto de Extensão Acadêmica (**PEX III**) do curso de Análise e Desenvolvimento de Sistemas da Descomplica.

Plataforma web multi-lojas de catálogo digital e conversão de pedidos via WhatsApp, desenvolvida para microempreendedores, comerciantes locais e trabalhadores autônomos divulgarem seus produtos de forma simples, profissional e gratuita.

**Aplicação em Produção:** [vitrine-digital.streamlit.app](https://vitrine-digital.streamlit.app)

---

## Funcionalidades

### Vitrine Pública do Cliente (`?loja=<token>`)
* **Catálogo Direto (Zero-Friction):** Exibe imediatamente todos os produtos disponíveis agrupados na ordem de categorias definida pelo lojista, com filtros rápidos por categoria.
* **Carrinho Interativo:** Adição e ajuste ágil de quantidades em formato compacto, cálculo automático de subtotais e total do pedido.
* **Fechamento via WhatsApp:** Geração automática de mensagem estruturada com os itens escolhidos e redirecionamento direto para o WhatsApp da loja.

### Painel Administrativo do Lojista
* **Gestão de Produtos:** Cadastro individual, edição, exclusão, controle de disponibilidade (ativo/pausado) e upload de até 3 imagens por item.
* **Importação em Massa:** Cadastro rápido de múltiplos produtos a partir de blocos de texto colados, com validação automática de preços, categorias e descrições.
* **Gerador de Cardápio em PNG:** Criação de artes promocionais prontas para Status do WhatsApp e Instagram Stories (`1080x1920`) ou Feed (`1080x1350`), com 3 temas de cores, paginação automática, download individual ou em `.zip` e **QR Code** integrado apontando para a vitrine da loja.
* **Personalização da Loja:** Configuração de nome comercial, logotipo, descrição, WhatsApp de atendimento e ordenação personalizada das categorias.

### Administração Global e Operação
* **Painel Admin Master:** Visão consolidada das lojas cadastradas na plataforma para acompanhamento e suporte.
* **Disponibilidade Contínua:** Rotina automatizada via GitHub Actions com Playwright para manter a aplicação web e as conexões com o banco de dados ativas.

---

## Arquitetura do Projeto

O sistema segue os princípios de **Clean Architecture**, **Domain-Driven Design (DDD)** e **SOLID**, isolando as regras de negócio da interface web e dos serviços externos de banco e armazenamento.

```mermaid
flowchart TB
    subgraph Frontend ["Camada de Apresentação (Streamlit)"]
        UI_Vitrine["Vitrine Pública & Carrinho"]
        UI_Lojista["Painel do Lojista & Gerador PNG"]
        UI_Admin["Painel Admin Master & Auth"]
    end

    subgraph Application ["Camada de Aplicação (Use Cases)"]
        UC_Auth["Autenticação & Cadastro"]
        UC_Loja["Gestão da Loja"]
        UC_Prod["CRUD & Importação de Produtos"]
        UC_Cardapio["GerarCardapioUseCase"]
    end

    subgraph Domain ["Camada de Domínio (Núcleo)"]
        Entidades["Entidades & Value Objects\n(Vendedor, Loja, Produto, ConfiguracaoCardapio)"]
        Ports["Interfaces / Ports\n(Repositories, Storage, CardapioRendererPort)"]
    end

    subgraph Infra ["Camada de Infraestrutura (Adapters)"]
        Supabase_DB["Supabase PostgreSQL Repositories"]
        Supabase_Storage["Supabase Storage (Bucket Produtos)"]
        Pillow_Renderer["PillowCardapioRenderer + QRCode"]
        Security["SHA-256 Hasher & TokenVitrineEncoder"]
    end

    Frontend --> Application
    Application --> Domain
    Infra -.->|Implementa| Domain
```

### Fluxo do Cliente e Geração de Cardápio

```mermaid
sequenceDiagram
    actor Lojista
    actor Cliente
    participant App as Vitrine Digital (Streamlit)
    participant Renderer as PillowCardapioRenderer
    participant DB as Supabase (DB & Storage)
    participant WhatsApp

    Lojista->>App: Seleciona produtos, tema e formato
    App->>DB: Consulta loja e produtos ativos
    App->>Renderer: Renderiza páginas PNG + QR Code
    Renderer-->>Lojista: Entrega imagens prontas (.PNG / .ZIP)

    Cliente->>App: Acessa link ou lê QR Code (?loja=token)
    App->>DB: Carrega vitrine e catálogo disponível
    Cliente->>App: Monta carrinho e finaliza pedido
    App->>WhatsApp: Abre conversa com resumo formatado
```

---

## Estrutura de Diretórios

```text
vitrine_digital/
├── .github/
│   ├── scripts/
│   │   └── keep_alive.py              # Script Playwright para manter sessão ativa
│   └── workflows/
│       └── keep_alive.yml             # Agendamento periódico no GitHub Actions
├── src/
│   ├── domain/
│   │   ├── entities/                  # Entidades (Vendedor, Loja, Produto, Cardápio)
│   │   ├── exceptions/                # Exceções de domínio
│   │   ├── repositories/              # Contratos de persistência e storage
│   │   └── services/                  # Interfaces de serviços (CardapioRendererPort)
│   ├── application/
│   │   └── use_cases/                 # Casos de uso (auth, loja, produto, cardapio)
│   ├── infra/
│   │   ├── assets/fonts/              # Fontes estáticas (.ttf) para renderização
│   │   ├── database/                  # Conexão com Supabase
│   │   ├── rendering/                 # Implementação gráfica com Pillow e QRCode
│   │   ├── repositories/              # Repositórios Supabase
│   │   ├── security/                  # Hash de senhas e tokens de vitrine
│   │   └── storage/                   # Upload de imagens no Supabase Storage
│   └── frontend/
│       ├── components/                # Headers, cards e estilos reutilizáveis
│       └── pages/                     # Páginas públicas, de autenticação e administrativas
├── tests/                             # Testes unitários com pytest e repositórios fake
├── main.py                            # Composition Root e roteamento principal
├── pytest.ini                         # Configuração da suíte de testes
└── requirements.txt                   # Dependências da aplicação
```

---

## Tecnologias Utilizadas

* **Linguagem e Framework Web:** Python 3, Streamlit
* **Banco de Dados e Storage:** Supabase (PostgreSQL e Storage Buckets)
* **Processamento Gráfico:** Pillow (`PIL`) e `qrcode`
* **Qualidade e Testes:** `pytest`
* **Automação (CI):** GitHub Actions e Playwright

---

## Execução Local

1. **Clone o repositório e acesse a pasta:**
   ```bash
   git clone [https://github.com/SeneDaviSilva/vitrine_digital.git](https://github.com/SeneDaviSilva/vitrine_digital.git)
   cd vitrine_digital
   ```

2. **Crie um ambiente virtual e instale as dependências:**
   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .venv\Scripts\Activate.ps1
   # Linux/macOS:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

3. **Configure as variáveis de ambiente:**
   Crie o arquivo `.streamlit/secrets.toml` na raiz do projeto com as credenciais do Supabase:
   ```toml
   SUPABASE_URL = "[https://seu-projeto.supabase.co](https://seu-projeto.supabase.co)"
   SUPABASE_KEY = "sua-chave-publica-ou-service-role"
   ADMIN_EMAIL = "admin@vitrinedigital.com"
   ADMIN_PASSWORD = "sua-senha-administrativa"
   ```

4. **Inicie a aplicação:**
   ```bash
   streamlit run main.py
   ```

---

## Testes Automatizados

A camada de aplicação e as regras de negócio contam com testes unitários isolados de banco externo:

```bash
python -m pytest -v
```
