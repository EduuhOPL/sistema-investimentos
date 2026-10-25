# Meus Investimentos

Sistema para ver o mercado de hoje, simular decisões (bola de neve, "e se eu comprar?", meta de renda, comparar ativos) e acompanhar a carteira de ações, FIIs, ETFs e BDRs da B3. Cada pessoa entra com e-mail e senha e vê só os próprios dados. **Custo zero**: só fontes de dados gratuitas, e tudo roda no seu computador.

> Estimativas com base em dados passados. Não é recomendação de investimento.

## O que ele faz

| Tela | O que tem |
| --- | --- |
| Início (Mercado hoje) | Resumo do dia em frases simples, bolsa, dólar, juros, inflação, o que mais subiu e caiu, ativos que você acompanha, economia e Tesouro Direto, avisos de alertas e proventos novos |
| Encontrar ativos | Buscas prontas ("Renda todo mês", "Empresas que pagam bem"…) ou filtro próprio, entre os mais negociados |
| Imposto de renda | Se precisa pagar e quanto, guia DARF com vencimento, quanto ainda dá para vender sem imposto, resumo para a declaração |
| Alertas | Aviso quando um preço ou o retorno em proventos chega onde você quer |
| Dicionário | Os termos do mercado em palavras simples |
| Importar carteira | Lê a planilha de negociações da B3 (Área do Investidor) ou CSV/Excel da corretora, evita duplicadas e mostra prévia |
| Ativos dos EUA | Ações e fundos de fora (AAPL, VOO…) com preço em dólar, custo em reais pelo dólar do dia da compra e tudo somado em reais |
| Mercado hoje | Ibovespa, IFIX, dólar, Selic, CDI, IPCA, maiores altas e baixas, ativos que você acompanha |
| Bola de neve | Número mágico, reinvestimento mês a mês, aportes, inflação, cenários, CSV |
| E se eu comprar? | Efeito na renda, no preço médio e no peso da carteira, comparação com o CDI, pontos de atenção |
| Meta de renda | Quanto tempo leva ou quanto aportar para chegar a R$ X por mês |
| Comparar ativos | Até 4 ativos lado a lado, renda com o mesmo valor, gráfico de retorno |
| Visão geral | Patrimônio, valorização, proventos dos últimos 12 meses, renda mensal projetada, alocação por classe, proventos a receber |
| Carteira | Posições com preço médio (com taxas), lançamento de compras, vendas, desdobramentos, grupamentos e bonificações, histórico, comparação com CDI, IPCA e Ibovespa |
| Proventos | Recebidos por mês, a receber, aviso do limite de R$ 50 mil/mês por empresa, cadastro manual e correção de tipo (dividendo/JCP) |
| Renda passiva | Renda projetada por ativo, DY 12 meses, yield on cost, meta "quanto preciso para receber R$ X por mês" |
| Pesquisar ativo | Cotação, gráfico de preço, proventos por ano, P/L, P/VP, ROE, margem, payout, desdobramentos |
| Configurações | Token da brapi, backup e importação em CSV, regras de imposto em uso, registro de falhas das fontes |

## Usar só pelo celular (nuvem, sem computador)

O sistema roda de graça no **Streamlit Community Cloud** e guarda os dados num banco gratuito do **Supabase**. Você acessa por um link, com senha. Tudo abaixo pode ser feito pelo navegador do celular.

### 1. Criar o banco no Supabase

1. Entre em [supabase.com](https://supabase.com) → **Start your project** → entre com sua conta do GitHub.
2. **New project**. Nome: `investimentos`. Crie uma **senha do banco só com letras e números** (símbolos quebram o link de conexão) e anote. Região: **South America (São Paulo)**. Toque em **Create new project** e espere uns 2 minutos.
3. No topo do projeto, toque em **Connect** → escolha **Session pooler** → copie a URI.
4. Na URI copiada, troque `[YOUR-PASSWORD]` pela senha do banco. Guarde esse texto: é o `url` do próximo passo.

As tabelas são criadas sozinhas na primeira vez que o sistema abrir.

### 2. Publicar no Streamlit Community Cloud

1. Entre em [share.streamlit.io](https://share.streamlit.io) → **Continue with GitHub** e autorize o acesso aos repositórios privados.
2. **Create app** → **Deploy a public app from GitHub** (o código continua privado; quem protege os dados é a senha).
3. Repositório: `EduuhOPL/sistema-investimentos` · Branch: `main` · Arquivo: `app.py`. Escolha o endereço do app.
4. Toque em **Advanced settings**: Python **3.12** e, em **Secrets**, cole o bloco abaixo preenchido:

```toml
[banco]
url = "a URI do Supabase, com a senha no lugar de [YOUR-PASSWORD]"

[supabase]
url = "Project URL (Project Settings → API)"
chave = "chave anon ou publishable (Project Settings → API)"
url_app = "link do seu app no Streamlit"

[acesso]
email_dono = "seu e-mail"

[brapi]
token = ""
```

No Supabase, em **Authentication → URL Configuration**, coloque o link do app em **Site URL** (é para lá que vão os links de confirmação e de nova senha).

5. Toque em **Deploy** e espere alguns minutos.

### 3. Deixar com cara de aplicativo

Abra o link no navegador do celular → menu → **Adicionar à tela de início**.

### Bom saber

- **Contas:** cada pessoa cria a própria conta em Criar conta e confirma pelo e-mail. Para criar uma conta sem e-mail de confirmação (ex.: teste), use Supabase → Authentication → Users → Add user, marcando Auto Confirm User.
- **Recomendações:** o sistema mostra dados e consequências de cada decisão, mas não diz "compre" ou "venda": recomendar ativos a terceiros exige analista credenciado na CVM.
- **App dormindo:** sem acessos por um tempo, o Streamlit põe o app para dormir. Ao abrir, toque no botão para acordar (leva cerca de 1 minuto).
- **Banco pausado:** no plano gratuito, o Supabase pausa o projeto depois de 7 dias sem uso. Para reativar, entre em supabase.com e toque em **Restore**. Nada se perde.
- **Yahoo na nuvem:** o Yahoo às vezes bloqueia servidores de nuvem. Se cotações e proventos falharem por muito tempo, veja o registro em Configurações.
- **Segredos nunca vão para o GitHub:** ficam só em Settings → Secrets do app. Modelo em `.streamlit/secrets.toml.example`.

## Usar no computador

Você precisa do **Python 3.11 ou mais novo** ([python.org](https://www.python.org/downloads/)). No Windows, marque **"Add Python to PATH"** na instalação.

**Windows:** dê dois cliques em `iniciar_windows.bat`.

**Mac ou Linux:** no terminal, dentro da pasta do projeto:

```bash
./iniciar.sh
```

Na primeira vez ele cria um ambiente Python e instala as bibliotecas (leva alguns minutos). Depois o navegador abre sozinho em `http://localhost:8501`. Para fechar, feche a janela do terminal.

### Quer ver antes de cadastrar nada?

Abra o **modo demonstração**, com dados fictícios e uma pasta separada (não mistura com seus dados):

- Windows: `demonstracao_windows.bat`
- Mac/Linux: `./iniciar.sh demo`

### Celular na mesma rede

Com o sistema aberto no computador, o terminal mostra um endereço **Network URL** (ex.: `http://192.168.0.10:8501`). Abra esse endereço no navegador do celular, **conectado ao mesmo Wi-Fi**. Se o Windows perguntar sobre o firewall, permita o acesso em redes privadas.

## De onde vêm os dados

| Dado | Fonte | Observação |
| --- | --- | --- |
| Cotações B3 | brapi (1ª opção) e Yahoo Finance (2ª) | Cerca de 15 min de atraso |
| Histórico de preços, proventos, indicadores | Yahoo Finance | Gratuito, mas **não oficial** |
| CDI e IPCA | Banco Central (API SGS) | Oficial |

**Token da brapi (opcional):** sem token, a brapi só responde PETR4, VALE3, MGLU3 e ITUB4, e o sistema usa o Yahoo para o resto. Com um token gratuito (crie em brapi.dev), cole em Configurações e a brapi vira a fonte principal de cotações.

**Se uma fonte falhar**, o sistema tenta a próxima. Se todas falharem, mostra o último valor salvo com um aviso. Toda informação mostra a fonte e o horário.

## Limitações que você precisa conhecer

- **Data-com aproximada:** o Yahoo informa a data-ex; o sistema considera data-com = dia útil anterior. Isso decide quem tem direito ao provento.
- **Data de pagamento:** o Yahoo não informa. Proventos sem essa data aparecem com `*` e são agrupados pela data-ex.
- **Dividendo x JCP:** o Yahoo não separa. Ações aparecem como "Dividendo". Corrija para JCP em Proventos → Corrigir (o sistema aplica os 15% e mantém sua correção nas próximas atualizações).
- **Na dúvida, o extrato manda:** um provento cadastrado à mão substitui o automático do mesmo ativo em datas próximas.
- **FIIs:** o Yahoo costuma não ter P/VP e outros indicadores de FII.
- **Desdobramentos e grupamentos** não são lançados sozinhos. A tela Pesquisar ativo avisa quando há um evento não lançado.

## Regras de imposto

Ficam em `config/impostos.toml`, nunca no código. Quando a lei mudar, edite esse arquivo. Hoje (outubro de 2026) a Fase 1 aplica:

- JCP: 15% retido na fonte.
- Dividendos de ações: aviso quando uma empresa (PETR3 + PETR4 contam juntas) passa de R$ 50 mil no mês, com a retenção de 10% estimada (Lei 15.270/2025).
- Rendimentos de FII: tratados como isentos.

A apuração de IR sobre vendas (DARF) está prevista para a Fase 2; as alíquotas já estão no arquivo.

## Backup

No computador, seus dados ficam em `dados_locais/investimentos.db`; na nuvem, no seu banco do Supabase. Em Configurações você baixa as operações e os proventos manuais em CSV, e pode importar de volta. Faça isso de vez em quando.

## Testes

```bash
python -m pytest
# também com Postgres:
TEST_PG_URL=postgresql://usuario@localhost:5432/banco python -m pytest
```

São 82 testes (8 só rodam com Postgres): preço médio, vendas, desdobramentos, proventos por data-com, JCP, limite de dividendos, projeções, comparação com índices, troca de fonte quando uma cai, cada tela aberta no modo demonstração, a tela de senha e o banco em SQLite e em Postgres.

## Estrutura

```
app.py                  entrada e menu
paginas/                uma tela por arquivo
investe/
  carteira.py           posições e preço médio
  proventos.py          quem recebe o quê
  impostos.py           regras de IR sobre proventos
  projecoes.py          renda projetada e meta
  comparacao.py         CDI, IPCA e Ibovespa
  db.py                 banco (SQLite local ou Postgres na nuvem)
  acesso.py             login (e-mail, senha única ou aberto)
  autenticacao.py       Supabase Auth
  simuladores.py        bola de neve, compra, meta, comparação
  segredos.py           leitura dos Secrets
  dados/                fontes (brapi, Yahoo, Banco Central) e agregador com cache
config/impostos.toml    alíquotas e limites
tests/                  testes automáticos
```

