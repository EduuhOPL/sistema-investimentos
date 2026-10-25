import pytest

from investe.autenticacao import ErroAuth, SupabaseAuth


class Resposta:
    def __init__(self, status, corpo):
        self.status_code, self._corpo = status, corpo
        self.content = b"x"

    def json(self):
        return self._corpo


class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas, self.chamadas = list(respostas), []

    def request(self, metodo, url, json=None, params=None, headers=None, timeout=None):
        self.chamadas.append((metodo, url, json, params, headers))
        return self.respostas.pop(0)


def test_entrar_ok_e_cabecalhos():
    s = SessaoFalsa([Resposta(200, {"access_token": "t", "refresh_token": "r", "user": {"id": "u1", "email": "a@b.com"}})])
    sessao = SupabaseAuth("https://x.supabase.co/", "chave", s).entrar(" a@b.com ", "segredo12")
    assert sessao.id == "u1" and sessao.email == "a@b.com"
    metodo, url, corpo, params, headers = s.chamadas[0]
    assert url == "https://x.supabase.co/auth/v1/token" and params == {"grant_type": "password"}
    assert corpo == {"email": "a@b.com", "password": "segredo12"} and headers["apikey"] == "chave"


@pytest.mark.parametrize(
    "corpo, trecho",
    [
        ({"error_code": "invalid_credentials", "msg": "Invalid login credentials"}, "incorretos"),
        ({"error": "invalid_grant", "error_description": "Invalid login credentials"}, "incorretos"),
        ({"error_code": "email_not_confirmed"}, "Confirme"),
        ({"msg": "User already registered"}, "Já existe"),
    ],
)
def test_mensagens_de_erro_em_portugues(corpo, trecho):
    auth = SupabaseAuth("https://x.supabase.co", "k", SessaoFalsa([Resposta(400, corpo)]))
    with pytest.raises(ErroAuth, match=trecho):
        auth.entrar("a@b.com", "x")


def test_cadastro_com_e_sem_confirmacao():
    com_confirmacao = SessaoFalsa([Resposta(200, {"id": "u1", "email": "a@b.com", "confirmation_sent_at": "x"})])
    assert SupabaseAuth("https://x.supabase.co", "k", com_confirmacao).cadastrar("a@b.com", "senha1234", "https://app") is None
    assert com_confirmacao.chamadas[0][3] == {"redirect_to": "https://app"}
    direto = SessaoFalsa([Resposta(200, {"access_token": "t", "user": {"id": "u2", "email": "c@d.com"}})])
    assert SupabaseAuth("https://x.supabase.co", "k", direto).cadastrar("c@d.com", "senha1234").id == "u2"
    with pytest.raises(ErroAuth, match="fraca"):
        SupabaseAuth("https://x.supabase.co", "k", SessaoFalsa([])).cadastrar("a@b.com", "123")


def test_renovar_sessao_com_token_salvo():
    s = SessaoFalsa([Resposta(200, {"access_token": "t2", "refresh_token": "r2", "user": {"id": "u1", "email": "a@b.com"}})])
    sessao = SupabaseAuth("https://x.supabase.co", "k", s).renovar("r1")
    assert (sessao.id, sessao.refresh_token) == ("u1", "r2")
    assert s.chamadas[0][2] == {"refresh_token": "r1"} and s.chamadas[0][3] == {"grant_type": "refresh_token"}
    with pytest.raises(ErroAuth):
        SupabaseAuth("https://x.supabase.co", "k", SessaoFalsa([Resposta(400, {"error_code": "refresh_token_not_found"})])).renovar("x")
