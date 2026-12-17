"""Job de lembretes (GitHub Actions, a cada 15 min). Uso: python -m app.jobs.send_push

Não acessa o banco: pede à API que envie os lembretes devidos. A API guarda em memória
quem tem lembrete e só acorda o banco quando alguém tem lembrete na hora.
Variáveis: API_URL (ex.: https://oratio-api.onrender.com) e JWT_SECRET (o mesmo da API).
"""

import os
import sys

import httpx

from app.core.security import create_job_token


def main() -> None:
    api = os.environ.get("API_URL", "").rstrip("/")
    if not api:
        sys.exit("API_URL não definida")
    r = httpx.post(
        f"{api}/internal/lembretes",
        headers={"Authorization": f"Bearer {create_job_token('lembretes')}"},
        timeout=120,  # a API do plano gratuito pode estar hibernando
    )
    r.raise_for_status()
    print(f"lembretes enviados: {r.json().get('enviados', 0)}")


if __name__ == "__main__":
    main()
