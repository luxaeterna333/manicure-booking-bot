import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Tuple

import aiohttp

from database import format_date

logger = logging.getLogger(__name__)


async def _post_impl(payload: dict) -> Tuple[Optional[dict], Optional[str]]:
    """
    Делает POST к Google Apps Script.
    Google возвращает 302/303 → aiohttp конвертирует POST в GET, теряя тело.
    Обходим вручную: следим за редиректами и каждый раз делаем POST заново.
    Возвращает (result_dict | None, error_str | None).
    """
    from config import SHEETS_WEBHOOK_URL
    if not SHEETS_WEBHOOK_URL:
        return None, "SHEETS_WEBHOOK_URL не настроен в .env"

    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    post_headers = {"Content-Type": "application/json"}
    url = SHEETS_WEBHOOK_URL
    use_post = True  # первый запрос — POST; после 302/303 переключается на GET

    try:
        async with aiohttp.ClientSession() as session:
            for hop in range(6):                         # не более 5 редиректов
                if use_post:
                    req = session.post(
                        url, data=raw, headers=post_headers,
                        timeout=aiohttp.ClientTimeout(total=20),
                        allow_redirects=False,
                    )
                else:
                    req = session.get(
                        url,
                        timeout=aiohttp.ClientTimeout(total=20),
                        allow_redirects=False,
                    )
                async with req as resp:
                    status = resp.status
                    if status in (301, 302, 303):
                        # Per HTTP spec: 302/303 → switch to GET for the new URL.
                        # Google Apps Script executes doPost() on the first POST,
                        # then redirects to a result URL that only accepts GET.
                        location = resp.headers.get("Location", "")
                        if not location:
                            return None, f"Редирект без Location (HTTP {status})"
                        logger.debug(f"Sheets hop {hop}: {status} → GET {location[:80]}")
                        url = location
                        use_post = False
                        continue
                    if status in (307, 308):
                        # 307/308 → keep POST (method-preserving redirects)
                        location = resp.headers.get("Location", "")
                        if not location:
                            return None, f"Редирект без Location (HTTP {status})"
                        logger.debug(f"Sheets hop {hop}: {status} → POST {location[:80]}")
                        url = location
                        continue

                    text = await resp.text()
                    logger.info(f"Sheets final [{status}]: {text[:300]}")

                    if status != 200:
                        snippet = text[:300].strip()
                        # Если Google вернул HTML — скрипт не задеплоен / требует авторизацию
                        if "<html" in snippet.lower():
                            return None, (
                                f"HTTP {status}: Google вернул HTML вместо JSON.\n"
                                "Проверьте: скрипт задеплоен с доступом «Все (анонимный)»?"
                            )
                        return None, f"HTTP {status}: {snippet}"

                    try:
                        return json.loads(text), None
                    except json.JSONDecodeError:
                        snippet = text[:300].strip()
                        if "<html" in snippet.lower():
                            return None, (
                                "Google вернул HTML — скрипт не задеплоен или требует авторизацию."
                            )
                        return None, f"Ответ не JSON: {snippet}"

            return None, "Превышено число редиректов (>5)"

    except asyncio.TimeoutError:
        return None, "Таймаут (>20 сек) — сервер не отвечает"
    except aiohttp.ClientConnectorError as e:
        return None, f"Сетевая ошибка подключения: {e}"
    except Exception as e:
        return None, f"Неожиданная ошибка: {e}"


async def _post(payload: dict) -> Optional[dict]:
    """Обёртка для внутреннего использования — логирует ошибки, возвращает None при неудаче."""
    result, error = await _post_impl(payload)
    if error:
        logger.error(f"Sheets: {error}")
    return result


async def test_connection() -> str:
    """Тест соединения для кнопки «Тест таблицы» в панели администратора."""
    from config import SHEETS_WEBHOOK_URL
    if not SHEETS_WEBHOOK_URL:
        return (
            "❌ <b>SHEETS_WEBHOOK_URL не настроен</b>\n\n"
            "Добавьте в <code>.env</code>:\n"
            "<code>SHEETS_WEBHOOK_URL=https://script.google.com/macros/s/.../exec</code>"
        )
    result, error = await _post_impl({"action": "test"})
    if error:
        return f"❌ {error}"
    if result and result.get("status") == "ok":
        rows = result.get("rows", "?")
        return f"✅ Соединение работает\nСтрок в таблице: {rows}"
    return f"⚠️ Неожиданный ответ:\n<code>{result}</code>"


async def append_booking(
    booking_id: int, name: str, phone: str, telegram: str,
    date: str, time: str,
    master_name: Optional[str] = None,
    service_name: Optional[str] = None,
    price: Optional[int] = None,
) -> Optional[int]:
    payload = {
        "action": "append",
        "id": booking_id,
        "name": name,
        "phone": phone,
        "telegram": telegram,
        "date": format_date(date),
        "time": time,
        "status": "✅ подтверждена",
        "created_at": datetime.now().strftime("%d.%m.%Y %H:%M"),
    }
    if master_name:
        payload["master"] = master_name
    if service_name:
        payload["service"] = service_name
        if price is not None:
            payload["price"] = f"{price} ₽"
    result = await _post(payload)
    if result and result.get("status") == "ok":
        return result.get("row")
    if result:
        logger.error(f"Sheets append error: {result}")
    return None


async def update_booking_status_in_sheets(sheets_row: int, status: str):
    result = await _post({"action": "update_status", "row": sheets_row, "status": status})
    if result and result.get("status") != "ok":
        logger.error(f"Sheets status update error: {result}")
