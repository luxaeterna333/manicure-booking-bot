from aiogram.fsm.state import State, StatesGroup


class BookingStates(StatesGroup):
    choosing_master = State()
    choosing_service = State()
    entering_name = State()
    entering_phone = State()
    confirming = State()
    awaiting_payment = State()


class ReviewStates(StatesGroup):
    writing_text = State()
    choosing_rating = State()


class SupportStates(StatesGroup):
    writing_message = State()
    replying_to_ticket = State()  # пользователь пишет ответ в существующий тикет


class AdminStates(StatesGroup):
    # Slots
    waiting_slot_master = State()
    waiting_slot_input = State()
    # Photos
    waiting_photo_category = State()
    waiting_photo = State()
    # Tickets
    waiting_booking_id = State()
    replying_ticket = State()
    # Masters
    adding_master_name = State()
    adding_master_specialty = State()
    # Services
    adding_service_name = State()
    adding_service_price = State()
    adding_service_duration = State()
    editing_service_price = State()
    # Blacklist
    adding_to_blacklist = State()   # expects booking_id stored in data
    # Settings
    editing_setting = State()       # expects setting_key stored in data
