import io
from datetime import date

import pandas as pd
import streamlit as st

from investe import __version__, acesso, ui
from investe.carteira import ErroOperacao, calcular_posicoes, validar_operacao
from investe import config
from investe.modelos import novo_ativo, CLASSES, FONTE_MANUAL, TIPOS_OPERACAO, TIPOS_PROVENTO, Ativo, Operacao, Provento, sugerir_classe
from investe.registro import ultimas_linhas
from investe.segredos import segredo

st.title("Configurações")
ui.selo_demo()
banco = ui.obter_banco()

dono_email = segredo("acesso", "email_dono")
administrador = acesso.modo() != "contas" or (
    bool(dono_email) and (acesso.email_atual() or "").lower() == dono_email.lower()
)
dono = ui.usuario()

nomes = ["Minha conta", "Backup", "Regras de imposto"] + (["Sistema"] if administrador else [])
abas = dict(zip(nomes, st.tabs(nomes)))

# ---- Minha conta ----
with abas["Minha conta"]:
    if acesso.modo() == "contas":
        st.write(f"E-mail: {acesso.email_atual()}")
        with st.expander("Excluir meus dados", icon=":material/delete_forever:"):
            st.write(
                "Apaga suas operações, proventos cadastrados, correções e preferências. "
                "Baixe o backup (aba Backup) antes, se quiser guardar uma cópia. Não dá para desfazer."
            )
            confirmacao = st.text_input("Digite EXCLUIR para confirmar")
            if st.button("Excluir meus dados", type="primary", disabled=confirmacao.strip().upper() != "EXCLUIR"):
                banco.excluir_dados_usuario(dono)
                chave_servico = segredo("supabase", "chave_servico")
                if chave_servico:
                    try:
                        acesso.cliente_auth().excluir_conta(dono, chave_servico)
                    except Exception:
                        st.warning("Seus dados foram apagados, mas não consegui apagar o login. Peça ao administrador.")
                acesso.sair()
                st.rerun()
    elif acesso.modo() == "senha":
        st.write("Acesso por senha única (uso individual).")
    else:
        st.write("Uso local, sem login.")
    acesso.botao_sair()

# ---- Backup ----
with abas["Backup"]:
    if banco.nuvem:
        st.write("Seus dados ficam guardados na nuvem. Mesmo assim, baixe uma cópia de vez em quando.")
    else:
        st.write("Seus dados ficam só neste computador. Baixe uma cópia de vez em quando.")
    ops = banco.listar_operacoes(dono)
    classes = {a.ticker: a.classe for a in banco.listar_ativos()}
    df_ops = pd.DataFrame(
        [
            {"data": o.data.isoformat(), "ticker": o.ticker, "classe": classes.get(o.ticker, ""), "tipo": o.tipo,
             "quantidade": o.quantidade, "preco": o.preco, "taxas": o.taxas, "fator": o.fator, "observacao": o.observacao}
            for o in ops
        ],
        columns=["data", "ticker", "classe", "tipo", "quantidade", "preco", "taxas", "fator", "observacao"],
    )
    manuais = [p for p in banco.listar_proventos(dono) if p.fonte == FONTE_MANUAL]
    df_prov = pd.DataFrame(
        [
            {"ticker": p.ticker, "tipo": p.tipo, "data_com": p.data_com.isoformat(),
             "data_pagamento": p.data_pagamento.isoformat() if p.data_pagamento else "", "valor_por_cota": p.valor_por_cota}
            for p in manuais
        ],
        columns=["ticker", "tipo", "data_com", "data_pagamento", "valor_por_cota"],
    )
    c1, c2 = st.columns(2)
    c1.download_button(
        "Baixar operações (CSV)", df_ops.to_csv(index=False).encode("utf-8"),
        file_name=f"operacoes_{date.today().isoformat()}.csv", mime="text/csv", icon=":material/download:",
    )
    c2.download_button(
        "Baixar proventos manuais (CSV)", df_prov.to_csv(index=False).encode("utf-8"),
        file_name=f"proventos_manuais_{date.today().isoformat()}.csv", mime="text/csv", icon=":material/download:",
    )

    with st.expander("Importar operações de um CSV", icon=":material/upload:"):
        st.caption(
            "Mesmo formato do backup: data (AAAA-MM-DD), ticker, classe, tipo, quantidade, preco, taxas, fator, observacao. "
            f"Tipos aceitos: {', '.join(TIPOS_OPERACAO)}. As operações são somadas às que já existem."
        )
        arquivo = st.file_uploader("Arquivo CSV", type="csv", key="csv_ops")
        if arquivo is not None:
            try:
                df = pd.read_csv(io.BytesIO(arquivo.getvalue()), dtype=str).fillna("")
                novas, novos_ativos = [], {}
                for i, l in df.iterrows():
                    tk = l["ticker"].upper().strip()
                    classe = l.get("classe", "").upper().strip() or classes.get(tk) or sugerir_classe(tk)
                    if classe not in CLASSES:
                        raise ValueError(f"linha {i + 2}: classe inválida '{classe}'")
                    op = Operacao(
                        date.fromisoformat(l["data"].strip()), tk, l["tipo"].upper().strip(),
                        float(l.get("quantidade") or 0), float(l.get("preco") or 0), float(l.get("taxas") or 0),
                        float(l["fator"]) if l.get("fator") else None, l.get("observacao") or None,
                    )
                    validar_operacao(op)
                    novas.append(op)
                    novos_ativos[tk] = classe
                calcular_posicoes(ops + novas)  # confere se o histórico continua possível
            except (ValueError, KeyError, ErroOperacao) as e:
                st.error(f"Arquivo não importado: {e}")
            else:
                st.write(f"{len(novas)} operação(ões) prontas para importar.")
                if st.button("Confirmar importação", type="primary"):
                    for tk, cl in novos_ativos.items():
                        if tk not in classes:
                            banco.salvar_ativo(novo_ativo(tk, cl))
                    for op in novas:
                        banco.adicionar_operacao(dono, op)
                    st.toast("Importação concluída.", icon=":material/check_circle:")
                    st.rerun()

    with st.expander("Importar proventos manuais de um CSV", icon=":material/upload:"):
        st.caption(f"Colunas: ticker, tipo ({', '.join(TIPOS_PROVENTO)}), data_com, data_pagamento, valor_por_cota.")
        arq_prov = st.file_uploader("Arquivo CSV", type="csv", key="csv_prov")
        if arq_prov is not None and st.button("Importar proventos"):
            try:
                df = pd.read_csv(io.BytesIO(arq_prov.getvalue()), dtype=str).fillna("")
                lista = [
                    Provento(
                        l["ticker"].upper().strip(), l["tipo"].upper().strip(), date.fromisoformat(l["data_com"].strip()),
                        float(l["valor_por_cota"]), FONTE_MANUAL,
                        data_pagamento=date.fromisoformat(l["data_pagamento"].strip()) if l["data_pagamento"].strip() else None,
                    )
                    for _, l in df.iterrows()
                ]
                if any(p.tipo not in TIPOS_PROVENTO for p in lista):
                    raise ValueError("tipo de provento inválido")
            except (ValueError, KeyError) as e:
                st.error(f"Arquivo não importado: {e}")
            else:
                for p in lista:
                    banco.salvar_provento(p, dono)
                st.toast(f"{len(lista)} provento(s) importado(s).", icon=":material/check_circle:")

# ---- Regras de imposto ----
with abas["Regras de imposto"]:
    st.write(f"Alíquotas e limites ficam no arquivo `{config.CAMINHO_IMPOSTOS.name}` (pasta `config`). Edite-o quando a lei mudar.")
    with st.expander("Ver regras em uso"):
        st.json(ui.regras())

# ---- Sistema (só o dono) ----
if administrador:
    with abas["Sistema"]:
        # ---- Token brapi ----
        st.subheader("Token da brapi (opcional e gratuito)")
        st.write(
            "Sem token, a brapi só responde PETR4, VALE3, MGLU3 e ITUB4 e o sistema usa o Yahoo Finance para o resto. "
            "Com um token gratuito (crie em brapi.dev), a brapi vira a fonte principal de cotações da B3."
        )
        atual = banco.config_ler("brapi_token") or ""
        token = st.text_input("Token", value=atual, type="password")
        if st.button("Salvar token"):
            banco.config_gravar("brapi_token", token.strip() or None)
            banco.cache_limpar()
            st.toast("Token salvo.", icon=":material/check_circle:")
            st.rerun()
        if segredo("brapi", "token"):
            st.caption("Status: token definido nos Secrets do app (tem prioridade sobre o campo acima).")
        else:
            st.caption("Status: token configurado." if atual else "Status: sem token.")

        # ---- Atualização ----
        st.subheader("Dados salvos")
        st.write("Cotações ficam guardadas por 15 minutos, histórico por 6 horas e proventos por 12 horas.")
        if st.button("Forçar atualização de tudo", icon=":material/refresh:"):
            banco.cache_limpar()
            st.toast("Na próxima tela, tudo será buscado de novo nas fontes.")

        st.subheader("Registro das fontes de dados")
        st.subheader("Registro das fontes de dados")
        linhas = ultimas_linhas(config.CAMINHO_LOG, 60)
        if linhas:
            st.code("".join(linhas), language=None)
        else:
            st.caption("Nenhuma falha registrada.")

st.divider()
st.caption(
    f"Versão {__version__}{' · modo demonstração' if config.modo_demo() else ''} · banco: {banco.descricao} · "
    "Fontes: brapi, Yahoo Finance (não oficial), Banco Central (SGS). Uso pessoal; não é recomendação de investimento."
)
