import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import database as db

logger = logging.getLogger(__name__)

MOSCOW = pytz.timezone("Europe/Moscow")
_scheduler = AsyncIOScheduler(timezone=MOSCOW)


def setup(bot):
    # Напоминания: каждые 30 мин ищем записи в окне «через ~2 часа»
    _scheduler.add_job(
        _send_reminders, "interval", minutes=30,
        args=[bot], id="reminders", replace_existing=True,
    )
    # Автоотмена СБП: каждые 5 мин проверяем зависшие оплаты
    _scheduler.add_job(
        _check_sbp_timeouts, "interval", minutes=5,
        args=[bot], id="sbp_timeout", replace_existing=True,
    )
    # Автобэкап: каждую ночь в 03:00
    _scheduler.add_job(
        _backup_db, "cron", hour=3, minute=0,
        id="backup", replace_existing=True,
    )
    if not _scheduler.running:
        _scheduler.start()
    logger.info("Планировщик запущен")


# ── Напоминания за 2 часа ────────────────────────────────────────────────────

async def _send_reminders(bot):
    if db.get_setting("reminder_enabled") != "1":
        return
    now = datetime.now(MOSCOW)
    # Окно: от +1ч30м до +2ч30м — покрывает любую запись, которую мы ещё не напомнили
    start = (now + timedelta(hours=1, minutes=30)).strftime("%Y-%m-%d %H:%M")
    end   = (now + timedelta(hours=2, minutes=30)).strftime("%Y-%m-%d %H:%M")
    bookings = db.get_unreminded_upcoming_bookings(start, end)
    sent = 0
    for b in bookings:
        try:
            msg = (
                f"🔔 <b>Напоминание о записи</b>\n\n"
                f"Сегодня в <b>{b['time']}</b> — через ~2 часа!\n"
                f"📅  <b>{db.format_date_full(b['date'])}</b>\n"
            )
            if b.get("master_name"):
                msg += f"👩  Мастер: <b>{b['master_name']}</b>\n"
            if b.get("service_name"):
                msg += f"✨  <b>{b['service_name']}</b>\n"
            msg += "\nБудем ждать! 🤍"
            await bot.send_message(b["user_id"], msg, parse_mode="HTML")
            db.set_reminder_sent(b["id"])
            sent += 1
        except Exception as e:
            logger.warning(f"Напоминание для {b['user_id']}: {e}")
    if sent:
        logger.info(f"Отправлено {sent} напоминаний (окно {start} — {end})")


# ── Автоотмена СБП ───────────────────────────────────────────────────────────

async def _check_sbp_timeouts(bot):
    try:
        timeout = int(db.get_setting("sbp_timeout_minutes") or "60")
    except ValueError:
        timeout = 60
    if timeout == 0:
        return  # 0 = отключено

    bookings = db.get_pending_sbp_payments_for_timeout(timeout)
    if not bookings:
        return

    from config import ADMIN_IDS
    for b in bookings:
        try:
            db.cancel_booking(b["id"])
        except Exception as e:
            logger.error(f"Автоотмена СБП #{b['id']}: {e}")
            continue

        # Уведомить клиента
        try:
            await bot.send_message(
                b["user_id"],
                f"❌ <b>Запись отменена автоматически</b>\n\n"
                f"Оплата СБП не подтверждена в течение {timeout} мин.\n"
                f"🗓  {db.format_date_full(b['date'])}  ·  {b['time']}\n\n"
                "<i>Если вы уже перевели деньги — напишите в поддержку, разберёмся.</i>",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.warning(f"Автоотмена — уведомление клиента {b['user_id']}: {e}")

        # Уведомить всех админов
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(
                    admin_id,
                    f"⏰ <b>Автоотмена СБП  #{b['id']}</b>\n\n"
                    f"👤  {b['name']}  ·  {b['phone']}\n"
                    f"🗓  {db.format_date_full(b['date'])}  ·  {b['time']}\n\n"
                    f"Оплата не подтверждена за {timeout} мин — запись отменена.",
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.error(f"Автоотмена — уведомление админа {admin_id}: {e}")


# ── Автобэкап ────────────────────────────────────────────────────────────────

def _backup_db():
    if db.get_setting("backup_enabled") != "1":
        return
    backup_dir = Path("backups")
    backup_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = backup_dir / f"backup_{ts}.db"
    try:
        shutil.copy(db.DB_PATH, dst)
        logger.info(f"Бэкап сохранён: {dst}")
        backups = sorted(backup_dir.glob("backup_*.db"))
        for old in backups[:-14]:
            old.unlink()
    except Exception as e:
        logger.error(f"Бэкап не удался: {e}")
