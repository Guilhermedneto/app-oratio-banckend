"""Lembretes de oração por Web Push.

O job agendado chama a API a cada ~15 min. A API guarda em memória quem tem lembrete
(horário + fuso de quem tem aparelho assinado) e só consulta o banco quando alguém
tem lembrete na hora, para o Neon poder suspender quando ninguém usa o app.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.webpush import PushGone, PushSender, Subscription
from app.repositories import personal as repo

log = logging.getLogger("oratio.push")
WINDOW_MIN = 15  # janela da primeira execução depois que a API reinicia
MAX_WINDOW_MIN = 60  # atraso máximo aceito quando o agendador atrasa


@dataclass(frozen=True)
class Slot:
    user_id: uuid.UUID
    minutes: int  # minutos desde 00:00 no horário local do usuário
    tz: str


class ReminderSchedule:
    """Estado em memória do processo da API."""

    def __init__(self) -> None:
        self.slots: list[Slot] | None = None  # None = ainda não carregado do banco
        self.last_run: datetime | None = None

    def invalidate(self) -> None:
        self.slots = None

    def reset(self) -> None:
        self.slots = None
        self.last_run = None


schedule = ReminderSchedule()


def invalidate() -> None:
    """Chamar depois de qualquer mudança em horário, fuso ou assinaturas."""
    schedule.invalidate()


def is_due_between(minutes: int, tz: str, since: datetime, now: datetime) -> bool:
    """Devido se o horário local `minutes` ocorre no intervalo (since, now]."""
    try:
        zone = ZoneInfo(tz)
    except ZoneInfoNotFoundError:
        return False
    t = since.replace(second=0, microsecond=0) + timedelta(minutes=1)
    while t <= now:
        local = t.astimezone(zone)
        if local.hour * 60 + local.minute == minutes:
            return True
        t += timedelta(minutes=1)
    return False


async def run_reminders(s: AsyncSession, sender: PushSender, now: datetime | None = None) -> int:
    """Envia os lembretes devidos desde a última execução. Só toca no banco se precisar."""
    now = now or datetime.now(UTC)
    since = schedule.last_run or now - timedelta(minutes=WINDOW_MIN)
    since = max(since, now - timedelta(minutes=MAX_WINDOW_MIN))
    if schedule.slots is None:
        rows = await repo.list_reminder_slots(s)
        schedule.slots = [Slot(uid, t.hour * 60 + t.minute, tz) for uid, t, tz in rows]
    due = {sl.user_id for sl in schedule.slots if is_due_between(sl.minutes, sl.tz, since, now)}
    schedule.last_run = now
    if not due:
        return 0
    sent = 0
    removed = False
    for sub in await repo.list_subscriptions_for(s, due):
        try:
            await sender.send(
                Subscription(sub.endpoint, sub.p256dh, sub.auth),
                {"title": "Oratio", "body": "É hora da sua oração de hoje.", "url": "/"},
            )
            sent += 1
        except PushGone:
            await repo.delete_subscription_by_endpoint(s, sub.endpoint)
            removed = True
        except Exception:
            log.exception("falha ao enviar push")
    await s.commit()
    if removed:
        invalidate()
    return sent
