from fastapi import APIRouter, Header, HTTPException

from app.core.security import verify_job_token
from app.routers.deps import Sender, Session
from app.services import push

router = APIRouter(tags=["jobs"], include_in_schema=False)


@router.post("/internal/lembretes")
async def run_reminders(
    s: Session, sender: Sender, authorization: str | None = Header(default=None)
) -> dict[str, int]:
    """Chamado pelo job agendado. Só consulta o banco quando há lembrete na hora."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not verify_job_token(token, "lembretes"):
        raise HTTPException(401, "Não autenticado")
    return {"enviados": await push.run_reminders(s, sender)}
