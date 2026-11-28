# Lucra+

Lucra+ é uma aplicação web para organizar informações financeiras e operacionais de pequenas lanchonetes. O sistema reúne compras, ingredientes, receitas, produtos, produção, faturamento e despesas para facilitar o acompanhamento de custos e dos registros do negócio.

## Funcionalidades

- **Dashboard:** visão resumida das informações registradas nos módulos.
- **Ingredientes:** cadastro com unidade-base fixa em gramas (`g`), mililitros (`ml`) ou unidades (`un`), além do acompanhamento do custo médio ponderado.
- **Compras:** registro de compras por embalagem. São aceitas unidades compatíveis com o ingrediente, incluindo conversões de quilogramas para gramas e de litros para mililitros. Compras sem unidade confirmada não entram no custo médio.
- **Receitas:** cadastro de preparações e de seus ingredientes, com estimativas calculadas a partir dos custos atuais dos ingredientes.
- **Produtos:** cadastro de produtos e de suas preparações componentes, com estimativa de custo baseada nos custos atuais das receitas.
- **Produção:** registro de quantidades produzidas e descartadas. Os itens guardam snapshots de custo para preservar o valor histórico registrado; o módulo não controla estoque nem dá baixa de ingredientes.
- **Faturamento:** registro de valores por data e forma de pagamento (dinheiro, Pix e cartão). É possível registrar mais de um lançamento no mesmo dia.
- **Despesas:** registro de valores, datas, categorias e formas de pagamento.
- **Relatórios:** consulta de faturamento, despesas, produção e custos, com filtros descritos abaixo.

## Relatórios

A página Relatórios reúne quatro grupos de informações:

1. **Visão geral:** faturamento e despesas registrados, saldo dos lançamentos e custo histórico de produção. O saldo é calculado como faturamento menos despesas; não representa lucro líquido e não desconta o custo de produção.
2. **Faturamento e despesas:** faturamento agrupado por dia e forma de pagamento, além de despesas agrupadas por categoria. O sistema não associa lançamentos de faturamento a produtos vendidos.
3. **Produção:** quantidades produzidas e descartadas por produto, custo histórico dos itens e custo estimado dos descartes. Os custos históricos usam os snapshots registrados na produção, inclusive para produtos que hoje estejam inativos.
4. **Custos:** custo médio atual dos ingredientes e estimativas atuais de receitas e produtos. Esses valores são recalculados a partir das compras confirmadas e da composição atual; não são custos históricos.

Os filtros incluem período, produto, categoria de despesa, forma de pagamento e ingrediente, conforme o grupo de dados. Por padrão, o período vai do primeiro dia do mês atual até hoje. Deixar as duas datas vazias consulta todo o histórico. O período se aplica a faturamento, despesas e produção; as estimativas atuais de custos não são limitadas por data.

Compras sem unidade de conteúdo confirmada são excluídas do custo médio. Quando existem, a página informa que as estimativas podem estar incompletas. Não há dados de vendas por produto, estoque ou itens vendidos; por isso, os relatórios não calculam lucro líquido, margem realizada ou ticket médio. Quantidades de produtos diferentes são apresentadas separadamente.

## Tecnologias

- Python 3.13 (ambiente verificado com Python 3.13.5).
- Django 6.1.3.
- SQLite, usando o suporte incluído no Python.
- Templates Django, HTML, CSS próprio e JavaScript.
- DM Sans, Manrope e Material Icons, carregados do Google Fonts.

As dependências Python e suas versões estão listadas em `requirements.txt`: `Django`, `asgiref`, `sqlparse` e `tzdata`. Materialize não está listado como dependência do projeto; a interface utiliza os estilos CSS mantidos no próprio repositório.

## Estrutura do projeto

```text
Lucra_plus/
├── core/
│   ├── migrations/          # Migrações do banco
│   ├── static/              # CSS da aplicação e JavaScript
│   ├── templates/core/      # Templates das páginas
│   ├── admin.py              # Configuração do Django Admin
│   ├── auth_views.py         # Tela de login
│   ├── forms.py              # Formulários e validações
│   ├── models.py             # Modelos e regras de domínio
│   ├── report_views.py       # Lógica da página de Relatórios
│   ├── tests.py              # Testes automatizados
│   ├── urls.py               # Rotas da aplicação
│   └── views.py              # Views dos módulos
├── lucra_plus/
│   ├── settings.py           # Configurações Django locais
│   ├── urls.py               # Rotas principais
│   ├── asgi.py
│   └── wsgi.py
├── docs/
│   └── screenshots/          # Capturas de telas da aplicação
├── manage.py
├── requirements.txt
└── README.md
```

O arquivo `db.sqlite3` é o banco SQLite local criado ou utilizado na raiz do projeto. As migrações versionadas ficam em `core/migrations/` e registram as alterações do esquema, incluindo unidades de compra, snapshots de custo da produção e convites de usuários.

## Pré-requisitos

- Windows e Python 3.13 instalado.
- O launcher `py` do Python e `pip`.
- Acesso à internet para baixar dependências na instalação e para carregar as fontes e os ícones hospedados no Google Fonts.

## Instalação no Windows

No PowerShell, acesse a pasta do projeto e crie o ambiente virtual:

```powershell
py -3.13 -m venv .venv
```

Ative o ambiente:

```powershell
.\.venv\Scripts\Activate.ps1
```

Instale as dependências fixadas em `requirements.txt`:

```powershell
python -m pip install -r requirements.txt
```

## Configuração local e banco de dados

As configurações atuais são voltadas ao desenvolvimento local. O projeto usa SQLite no arquivo `db.sqlite3`, idioma `pt-br` e fuso horário `America/Fortaleza`. A chave `DJANGO_SECRET_KEY` deve ser definida no ambiente antes de iniciar os comandos Django. No PowerShell, gere uma chave para a sessão atual:

```powershell
$env:DJANGO_SECRET_KEY = (python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")
```

Mantenha a mesma chave enquanto usar essa sessão do terminal. Para envio local de convites, o backend de e-mail padrão escreve as mensagens no console.

Em ambientes que enviam e-mail, configure por variáveis de ambiente o backend (`EMAIL_BACKEND`), host (`EMAIL_HOST`), porta (`EMAIL_PORT`), usuário (`EMAIL_HOST_USER`), senha (`EMAIL_HOST_PASSWORD`), remetente (`DEFAULT_FROM_EMAIL`) e a opção de segurança adequada (`EMAIL_USE_TLS` ou `EMAIL_USE_SSL`). Não armazene credenciais no código nem no repositório.

As migrações incluídas no repositório criam e atualizam a estrutura do banco. Para aplicá-las:

```powershell
python manage.py migrate
```

Para criar uma conta administrativa local:

```powershell
python manage.py createsuperuser
```

Não compartilhe credenciais da aplicação. A chave secreta é lida de `DJANGO_SECRET_KEY`. A configuração atual é destinada ao desenvolvimento local: `DEBUG = True` e `ALLOWED_HOSTS = []` não devem ser mantidos em ambiente de produção.

## Execução

Com o ambiente virtual ativado, inicie o servidor de desenvolvimento:

```powershell
python manage.py runserver
```

Abra <http://127.0.0.1:8000/> no navegador. Esse servidor é destinado ao desenvolvimento local, não à hospedagem de produção.

## Autenticação e administração

A página inicial (`/`) é pública e apresenta o Lucra+. As páginas internas exigem autenticação; o dashboard fica em `/dashboard/` e o login em `/accounts/login/`. Não há cadastro público: um administrador autenticado com perfil de staff pode enviar convites individuais, válidos por 72 horas e de uso único, pela opção **Convites** no menu. A pessoa convidada define o nome e a própria senha pelo link recebido. Em desenvolvimento, o convite pode ser consultado no console; em outros ambientes, configure o envio de e-mail pelas variáveis descritas acima.

O Django Admin fica em `/admin/` e serve para manutenção dos dados e das contas. O acesso exige uma conta staff ativa, conforme as permissões do Django; usuários comuns não têm acesso ao painel nem veem seu link na interface. A conta criada com `createsuperuser` tem permissões de superusuário.

Os registros da aplicação não são separados por usuário ou por negócio: os usuários autenticados trabalham com os mesmos dados do estabelecimento.

## Testes e verificações

Com o ambiente virtual ativado, execute as verificações do Django:

```powershell
python manage.py check
```

Execute os testes automatizados da aplicação:

```powershell
python manage.py test core.tests
```

O executor de testes do Django utiliza um banco de teste separado do banco local.

## O que aprendi com o projeto

O desenvolvimento do Lucra+ permitiu aprofundar meus conhecimentos em Python e Django, principalmente na construção de uma aplicação web que reúne diferentes módulos e regras de negócio.

Durante o projeto, trabalhei com:

- **Modelagem de dados:** criação de modelos e relacionamentos entre entidades, utilizando chaves estrangeiras para representar as relações entre ingredientes, compras, receitas, produtos e produção.
- **Regras de negócio:** implementação de cálculos e validações para lidar com unidades de medida, conversões de quantidades e custos dos ingredientes.
- **Formulários e validações:** utilização dos formulários do Django para receber, validar e processar informações antes de registrá-las no banco de dados.
- **Lógica de custos:** implementação do custo médio ponderado dos ingredientes e de estimativas de custos para receitas e produtos.
- **Histórico de informações:** utilização de snapshots para preservar os custos registrados no momento da produção, evitando que alterações posteriores modifiquem os valores históricos.
- **Consultas e relatórios:** organização de consultas ao banco de dados, filtros e agrupamentos para apresentar informações de diferentes módulos.
- **Autenticação e controle de acesso:** implementação de login, proteção de páginas e um sistema de convites para controlar a criação de contas.
- **Testes e manutenção:** utilização dos testes automatizados do Django, migrações e verificações para acompanhar alterações e reduzir problemas durante o desenvolvimento.

Além da implementação técnica, o projeto também proporcionou contato com decisões de organização, integração entre funcionalidades e identificação das limitações de um sistema que lida com informações financeiras e operacionais.

## Futuras atualizações
O Lucra+ foi desenvolvido com espaço para evoluir conforme novas necessidades forem identificadas. Algumas possibilidades que pretendo explorar são:

- **Integração com WhatsApp:** desenvolver um bot que permita consultar informações e realizar operações do Lucra+ diretamente por mensagens, como verificar faturamento, consultar despesas e registrar novos lançamentos, com validação e confirmação das ações.
- **Controle de estoque:** acompanhar as quantidades disponíveis de ingredientes e produtos, considerando entradas, consumo na produção e perdas.
- **Registro de vendas por produto:** permitir registrar quais produtos foram vendidos, suas quantidades e valores, relacionando as vendas ao faturamento.
- **Indicadores financeiros mais completos:** utilizar os dados de vendas, custos e despesas para apresentar indicadores como lucro, margem e ticket médio.
- **Melhorias nos relatórios:** ampliar as formas de consulta e comparação dos resultados ao longo do tempo.

## Considerações sobre a versão atual

O Lucra+ está em desenvolvimento contínuo e já está em uso. A versão atual contempla o gerenciamento de ingredientes, compras, receitas, produtos, produção, faturamento e despesas, além de relatórios para acompanhamento dos registros.

Algumas funcionalidades ainda não estão disponíveis:

- **Estoque:** não há acompanhamento automático das quantidades disponíveis de ingredientes nem baixa de insumos durante a produção.
- **Vendas por produto:** o faturamento é registrado por data e forma de pagamento, sem associação direta aos produtos vendidos.
- **Indicadores financeiros:** os relatórios apresentam o saldo entre faturamento e despesas, mas ainda não calculam lucro líquido, margem de lucro ou ticket médio.
- **Custos históricos:** as estimativas de receitas e produtos utilizam os custos atuais dos ingredientes. Os registros de produção preservam os custos existentes no momento em que foram realizados.

Esses pontos representam oportunidades de evolução para tornar o sistema cada vez mais completo e adequado à rotina de pequenos negócios.

## Autora

**Maria Clara Ferreira Alves**

Tecnóloga em Análise e Desenvolvimento de Sistemas em formação.