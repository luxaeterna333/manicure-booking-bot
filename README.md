# Manicure Booking Bot

Telegram-бот для онлайн-записи в маникюрный салон. Полный цикл: выбор мастера и услуги, бронирование слотов, оплата через Telegram Stars, уведомления и интеграция с Google Sheets.

## Возможности

- **Онлайн-запись** — выбор мастера, услуги, даты и времени
- **Оплата Telegram Stars** — встроенные платежи через Telegram
- **Google Sheets** — автоматическая синхронизация записей
- **Портфолио** — галерея работ мастеров
- **Отзывы** — клиенты оставляют отзывы прямо в боте
- **Админ-панель** — управление слотами, мастерами, записями
- **Напоминания** — автоматические уведомления клиентам о предстоящей записи
- **Антиспам** — middleware для защиты от флуда
- **QR-коды** — генерация QR для быстрой записи

## Стек

- **Python 3.12**, asyncio
- **aiogram 3** — Telegram Bot API
- **SQLite** — хранение записей, слотов, отзывов
- **APScheduler** — напоминания и периодические задачи
- **Google Sheets API** — синхронизация данных
- **Telegram Stars** — платежи

## Структура

```
manicure_bot/
├── handlers/
│   ├── start.py        # /start, главное меню
│   ├── booking.py      # Бронирование (мастер → услуга → дата → время → оплата)
│   ├── portfolio.py    # Галерея работ
│   ├── reviews.py      # Отзывы клиентов
│   ├── contact.py      # Контакты салона
│   ├── support.py      # Поддержка
│   └── admin.py        # Админ-панель
├── services/
│   ├── scheduler.py    # Напоминания, периодические задачи
│   ├── sheets.py       # Google Sheets интеграция
│   └── qr.py           # QR-коды
├── bot.py              # Точка входа
├── config.py           # Конфигурация
├── database.py         # SQLite (init, CRUD, слоты)
├── keyboards.py        # Inline-клавиатуры
├── middlewares.py       # AntiSpam middleware
└── states.py           # FSM-состояния
```

## Быстрый старт

```bash
git clone https://github.com/luxaeterna333/manicure-booking-bot.git
cd manicure-booking-bot

pip install -r requirements.txt

cp .env.example .env
# Заполнить BOT_TOKEN, ADMIN_IDS, MASTER_CHAT_ID

python bot.py
```

## Лицензия

MIT
