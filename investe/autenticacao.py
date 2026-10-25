"""Login por e-mail e senha usando o Supabase Auth (gratuito).

As senhas nunca passam pelo nosso banco: quem guarda e confere é o Supabase.
"""

from __future__ import annotations

from dataclasses import dataclass

import requests

SENHA_MINIMA = 8

MENSAGENS = {
    "invalid_credentials": "E-mail ou senha incorretos.",
    "invalid_grant": "E-mail ou senha incorretos.",
    "email_not_confirmed": "Confirme seu e-mail pelo link que enviamos antes de entrar.",
    "user_already_exists": "Já existe uma conta com esse e-mail. Use Entrar ou Esqueci a senha.",
    "email_exists": "Já existe uma conta com esse e-mail. Use Entrar ou Esqueci a senha.",
    "weak_password": f"Senha fraca: use pelo menos {SENHA_MINIMA} caracteres, misturando letras e números.",
    "over_email_send_rate_limit": "Muitos e-mails enviados agora. Tente de novo em alguns minutos.",
    "over_request_rate_limit": "Muitas tentativas. Espere alguns minutos e tente de novo.",
    "email_address_invalid": "E-mail inválido.",
    "validation_failed": "Confira o e-mail e a senha.",
    "signup_disabled": "Novos cadastros estão desativados.",
}


class ErroAuth(Exception):
    """Mensagem já pronta para mostrar na tela."""


@dataclass
class Sessao:
    id: str
    email: str
    access_token: str | None = None
    refresh_token: str | None = None


def _mensagem(resposta: requests.Response) -> str:
    try:
        corpo = resposta.json()
    except ValueError:
        corpo = {}
    codigo = corpo.get("error_code") or corpo.get("error") or ""
    if codigo in MENSAGENS:
        return MENSAGENS[codigo]
    texto = (corpo.get("msg") or corpo.get("error_description") or corpo.get("message") or "").lower()
    if "invalid login" in texto:
        return MENSAGENS["invalid_credentials"]
    if "not confirmed" in texto:
        return MENSAGENS["email_not_confirmed"]
    if "already registered" in texto:
        return MENSAGENS["user_already_exists"]
    if resposta.status_code == 429:
        return MENSAGENS["over_request_rate_limit"]
    return f"Não foi possível concluir agora ({resposta.status_code}). Tente de novo."


class SupabaseAuth:
    def __init__(self, url: str, chave: str, sessao: requests.Session | None = None, timeout: float = 15):
        self.base = url.rstrip("/") + "/auth/v1"
        self.chave = chave
        self.sessao = sessao or requests.Session()
        self.timeout = timeout

    def _req(self, metodo: str, caminho: str, corpo: dict | None = None, params: dict | None = None,
             token: str | None = None) -> dict:
        headers = {"apikey": self.chave, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            r = self.sessao.request(metodo, self.base + caminho, json=corpo, params=params,
                                    headers=headers, timeout=self.timeout)
        except requests.RequestException as e:
            raise ErroAuth("Sem conexão com o serviço de login. Tente de novo em instantes.") from e
        if r.status_code >= 400:
            raise ErroAuth(_mensagem(r))
        try:
            return r.json() if r.content else {}
        except ValueError:
            return {}

    def entrar(self, email: str, senha: str) -> Sessao:
        dados = self._req("POST", "/token", {"email": email.strip(), "password": senha}, {"grant_type": "password"})
        usuario = dados.get("user") or {}
        if not usuario.get("id"):
            raise ErroAuth("Resposta inesperada do serviço de login.")
        return Sessao(usuario["id"], usuario.get("email", email), dados.get("access_token"), dados.get("refresh_token"))

    def renovar(self, refresh_token: str) -> Sessao:
        """Entra de novo sem senha, com o token guardado no aparelho ("manter conectado")."""
        dados = self._req("POST", "/token", {"refresh_token": refresh_token}, {"grant_type": "refresh_token"})
        usuario = dados.get("user") or {}
        if not usuario.get("id"):
            raise ErroAuth("Sessão expirada. Entre de novo.")
        return Sessao(usuario["id"], usuario.get("email", ""), dados.get("access_token"), dados.get("refresh_token"))

    def cadastrar(self, email: str, senha: str, redirecionar: str | None = None) -> Sessao | None:
        """Cria a conta. Devolve a sessão se já puder entrar; None se precisar confirmar o e-mail."""
        if len(senha) < SENHA_MINIMA:
            raise ErroAuth(MENSAGENS["weak_password"])
        params = {"redirect_to": redirecionar} if redirecionar else None
        dados = self._req("POST", "/signup", {"email": email.strip(), "password": senha}, params)
        if dados.get("access_token"):
            u = dados.get("user") or {}
            return Sessao(u["id"], u.get("email", email), dados["access_token"], dados.get("refresh_token"))
        return None

    def recuperar_senha(self, email: str, redirecionar: str | None = None) -> None:
        params = {"redirect_to": redirecionar} if redirecionar else None
        self._req("POST", "/recover", {"email": email.strip()}, params)

    def sair(self, access_token: str | None) -> None:
        if access_token:
            try:
                self._req("POST", "/logout", token=access_token)
            except ErroAuth:
                pass

    def excluir_conta(self, usuario_id: str, chave_servico: str) -> None:
        """Apaga a conta de login. Exige a chave de serviço (só no servidor, nunca no navegador)."""
        headers_chave, self.chave = self.chave, chave_servico
        try:
            self._req("DELETE", f"/admin/users/{usuario_id}", token=chave_servico)
        finally:
            self.chave = headers_chave
