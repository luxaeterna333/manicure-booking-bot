import time
import logging
from collections import defaultdict
from typing import Callable, Awaitable, Any, Dict

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject

logger = logging.getLogger(__name__)


class AntiSpamMiddleware(BaseMiddleware):
    """
    Rate limiting per user:
    - Messages: max 8 per 10 seconds → 60s block on exceed
    - Callbacks: min 0.5s cooldown between presses
    Admins bypass all limits.
    """

    MSG_LIMIT = 8
    MSG_WINDOW = 10.0
    BLOCK_SECS = 60.0
    CB_COOLDOWN = 0.5

    def __init__(self):
        from config import ADMIN_IDS
        self._admins = set(ADMIN_IDS)
        self._msg_times: dict[int, list[float]] = defaultdict(list)
        self._blocked: dict[int, float] = {}
        self._last_cb: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            uid = event.from_user.id if event.from_user else None
            if uid and uid not in self._admins:
                ok, secs = self._check_msg(uid)
                if not ok:
                    if secs:
                        await event.answer(
                            f"⚠️ Слишком много запросов. Попробуйте через {secs} сек.",
                            parse_mode=None
                        )
                    return

        elif isinstance(event, CallbackQuery):
            uid = event.from_user.id if event.from_user else None
            if uid and uid not in self._admins:
                if not self._check_cb(uid):
                    await event.answer()
                    return

        return await handler(event, data)

    def _check_msg(self, uid: int) -> tuple[bool, int]:
        now = time.monotonic()

        blocked_until = self._blocked.get(uid, 0)
        if now < blocked_until:
            return False, int(blocked_until - now)

        times = self._msg_times[uid]
        self._msg_times[uid] = [t for t in times if now - t < self.MSG_WINDOW]
        self._msg_times[uid].append(now)

        if len(self._msg_times[uid]) > self.MSG_LIMIT:
            self._blocked[uid] = now + self.BLOCK_SECS
            self._msg_times[uid] = []
            logger.warning(f"[AntiSpam] Blocked user {uid} for {self.BLOCK_SECS}s")
            return False, int(self.BLOCK_SECS)

        return True, 0

    def _check_cb(self, uid: int) -> bool:
        now = time.monotonic()
        if now - self._last_cb.get(uid, 0) < self.CB_COOLDOWN:
            return False
        self._last_cb[uid] = now
        return True
