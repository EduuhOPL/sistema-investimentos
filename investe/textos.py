"""Palavras simples para termos do mercado financeiro.

Cada termo tem: nome simples (o que aparece na tela), explicação curta (aparece
ao tocar no "?") e um exemplo. A tela Dicionário mostra todos.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Termo:
    simples: str
    explicacao: str
    exemplo: str = ""
    tecnico: str = ""  # nome usado no mercado, para quem quiser pesquisar


TERMOS: dict[str, Termo] = {
    "acao": Termo("Ação", "Um pedacinho de uma empresa. Quem tem ações é sócio e pode receber parte do lucro.",
                  "PETR4 é uma ação da Petrobras."),
    "fii": Termo("Fundo imobiliário", "Um fundo que tem imóveis ou títulos ligados a imóveis e divide o aluguel entre os cotistas, "
                 "geralmente todo mês.", "MXRF11 e HGLG11 são fundos imobiliários.", "FII"),
    "etf": Termo("Fundo de índice", "Um fundo que copia um índice, como o Ibovespa. Com uma cota você tem um pouco de várias empresas.",
                 "BOVA11 acompanha o Ibovespa.", "ETF"),
    "bdr": Termo("Ação de fora (BDR)", "Um recibo negociado no Brasil que representa ações de empresas de outros países.",
                 "AAPL34 representa ações da Apple.", "BDR"),
    "cota": Termo("Cota", "A unidade que você compra de um fundo. Funciona como a ação, mas de um fundo.", "Comprar 10 cotas de MXRF11."),
    "provento": Termo("Proventos", "Dinheiro que a empresa ou o fundo deposita na sua conta só por você ter o ativo. "
                      "Inclui dividendos, juros sobre capital próprio e rendimentos de fundos imobiliários.",
                      "Ter 100 cotas que pagam R$ 0,10 cada = R$ 10 na conta."),
    "dividendo": Termo("Dividendo", "Parte do lucro da empresa dividida entre os sócios. Para pessoa física, até R$ 50 mil por mês "
                       "de uma mesma empresa não paga imposto."),
    "jcp": Termo("Juros sobre capital próprio", "Outro jeito de a empresa pagar os sócios. Já vem com 15% de imposto descontado.",
                 "R$ 100 de JCP = R$ 85 na conta.", "JCP"),
    "rendimento_fii": Termo("Rendimento do fundo", "O valor que o fundo imobiliário paga, geralmente todo mês. Para pessoa física, "
                            "normalmente não paga imposto."),
    "dy": Termo("Retorno em proventos", "Quanto o ativo pagou em proventos nos últimos 12 meses, comparado ao preço de hoje.",
                "8% = a cada R$ 100 investidos, cerca de R$ 8 por ano em proventos.", "Dividend yield (DY)"),
    "yoc": Termo("Retorno sobre o que você pagou", "Os proventos dos últimos 12 meses comparados ao preço que VOCÊ pagou, "
                  "e não ao preço de hoje.", "Comprou a R$ 10 e recebeu R$ 1 no ano = 10%.", "Yield on cost"),
    "preco_medio": Termo("Preço médio", "A média do que você pagou por cada ação ou cota, contando todas as compras e as taxas.",
                         "Comprou 10 a R$ 10 e 10 a R$ 12: preço médio de R$ 11."),
    "valorizacao": Termo("Ganho ou perda no preço", "Quanto o preço de hoje está acima (ou abaixo) do que você pagou, "
                         "sem contar os proventos."),
    "patrimonio": Termo("Patrimônio", "Quanto valem hoje todos os seus investimentos, pelo preço atual."),
    "data_com": Termo("Último dia para ter direito", "Quem tem o ativo no fim desse dia recebe o próximo provento, mesmo que venda depois.",
                      "Data-com dia 10: comprou até dia 10, recebe.", "Data-com"),
    "data_ex": Termo("Primeiro dia sem direito", "O dia seguinte à data-com. Quem compra a partir daqui não recebe o provento anunciado.",
                     "", "Data-ex"),
    "pl": Termo("Anos de lucro no preço", "Quantos anos do lucro atual da empresa seriam necessários para pagar o preço da ação. "
                "Número menor indica preço mais baixo em relação ao lucro.", "P/L 5 = o preço equivale a 5 anos de lucro.", "P/L"),
    "pvp": Termo("Preço comparado ao patrimônio", "Compara o preço com o valor contábil do patrimônio. Abaixo de 1, o mercado "
                 "paga menos do que o valor contábil.", "P/VP 0,9 = preço 10% abaixo do valor contábil.", "P/VP"),
    "roe": Termo("Lucro sobre o patrimônio", "Quanto a empresa lucra para cada R$ 100 de patrimônio, por ano.",
                 "ROE 20% = R$ 20 de lucro por ano para cada R$ 100.", "ROE"),
    "payout": Termo("Parte do lucro paga aos sócios", "Quanto do lucro a empresa distribui como proventos.",
                    "Payout 60% = 60% do lucro vira proventos.", "Payout"),
    "ibovespa": Termo("Ibovespa", "O principal índice da bolsa brasileira: a média das maiores empresas. Mostra se a bolsa subiu ou caiu."),
    "ifix": Termo("IFIX", "O índice dos fundos imobiliários. Mostra se esses fundos, no geral, subiram ou caíram."),
    "selic": Termo("Selic", "A taxa básica de juros do país, definida pelo Banco Central. Influencia todos os outros juros."),
    "cdi": Termo("CDI", "A taxa que a renda fixa costuma seguir (CDB, Tesouro Selic). Serve de régua: render \"100% do CDI\" é o básico."),
    "ipca": Termo("Inflação (IPCA)", "Quanto os preços subiram em média. Se um investimento rende menos que a inflação, você perde poder de compra."),
    "igpm": Termo("IGP-M", "Outro índice de preços, muito usado para reajustar aluguéis."),
    "renda_fixa": Termo("Renda fixa", "Investimento em que você empresta dinheiro e sabe a regra do rendimento de antemão (ex.: Tesouro, CDB)."),
    "renda_variavel": Termo("Renda variável", "Investimento cujo valor sobe e desce todo dia, como ações e fundos imobiliários."),
    "tesouro_selic": Termo("Tesouro Selic", "Título do governo que rende perto da Selic. É o que menos oscila; bom para reserva."),
    "tesouro_prefixado": Termo("Tesouro Prefixado", "Título do governo com taxa fixa: você já sabe quanto terá no vencimento."),
    "tesouro_ipca": Termo("Tesouro IPCA+", "Título do governo que rende a inflação mais uma taxa fixa. Protege seu dinheiro da inflação."),
    "day_trade": Termo("Compra e venda no mesmo dia", "Comprar e vender o mesmo ativo no mesmo dia. Paga 20% de imposto sobre o lucro, sem isenção.",
                       "", "Day trade"),
    "swing_trade": Termo("Venda comum", "Vender em um dia diferente do da compra. Ações têm isenção se as vendas do mês somarem até R$ 20 mil.",
                         "", "Swing trade / operação comum"),
    "darf": Termo("Guia de imposto (DARF)", "O boleto do governo para pagar o imposto sobre lucro na bolsa. Vence no último dia útil do mês "
                  "seguinte à venda.", "", "DARF"),
    "prejuizo_compensar": Termo("Perda para abater", "Perdas em vendas passadas podem diminuir o imposto de lucros futuros."),
    "irrf": Termo("Imposto já descontado pela corretora", "Uma pequena antecipação que a corretora desconta nas vendas e que você abate do DARF.",
                  "", "IRRF / dedo-duro"),
    "numero_magico": Termo("Número mágico", "Quantas cotas você precisa para que os proventos de um mês comprem uma cota nova sozinhos."),
    "bola_de_neve": Termo("Efeito bola de neve", "Reinvestir os proventos para ter mais cotas, que pagam mais proventos, que compram mais cotas…"),
    "juros_compostos": Termo("Juros compostos", "Rendimento que rende em cima do rendimento. Com o tempo, faz o dinheiro crescer cada vez mais rápido."),
    "aporte": Termo("Aporte", "Dinheiro novo que você coloca nos investimentos, como uma quantia todo mês."),
    "diversificacao": Termo("Diversificação", "Não colocar todo o dinheiro num ativo só, para uma queda não pesar tanto."),
    "liquidez": Termo("Facilidade de vender", "Quão rápido você consegue vender sem perder no preço. Ativos muito negociados vendem fácil.",
                      "", "Liquidez"),
    "volatilidade": Termo("Sobe e desce", "O quanto o preço varia. Mais oscilação = mais risco no curto prazo.", "", "Volatilidade"),
    "corretora": Termo("Corretora", "A empresa (ou banco) onde você compra e vende na bolsa."),
}


def nome(chave: str) -> str:
    return TERMOS[chave].simples


def ajuda(chave: str) -> str:
    """Texto para o '?' ao lado de um número ou campo."""
    t = TERMOS[chave]
    partes = [t.explicacao]
    if t.exemplo:
        partes.append(f"Exemplo: {t.exemplo}")
    if t.tecnico:
        partes.append(f"No mercado: {t.tecnico}.")
    return "\n\n".join(partes)
