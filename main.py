# GitHub MCP Write Access Test - 2026
import os
import logging
import re

from telegram import Update, LabeledPrice
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    PreCheckoutQueryHandler,
    ContextTypes,
    filters,
)

# =========================
# CONFIG
# =========================

BOT_TOKEN = os.getenv("BOT_TOKEN")

# Telegram Stars uchun hozirgi maksimal invoice miqdori
MAX_STARS = 10_000
MIN_STARS = 1

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable topilmadi!")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# =========================
# HELPERS
# =========================

def extract_amount(text: str):
    """
    Quyidagilarni qabul qiladi:

    /stars 100
    /stars@mybot 100
    100
    5000

    Natija:
        int yoki None
    """

    text = text.strip()

    # /stars 100 yoki /stars@botname 100
    command_match = re.fullmatch(
        r"/stars(?:@\w+)?\s+([0-9]+)",
        text,
        flags=re.IGNORECASE,
    )

    if command_match:
        return int(command_match.group(1))

    # Oddiy son
    if re.fullmatch(r"[0-9]+", text):
        return int(text)

    return None


# =========================
# /start
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Xush kelibsiz! 😊\n\n"
        "Meni qo'llab-quvvatlash uchun qancha Stars o'tkazishni tanlang.\n\n"
        "Miqdorni quyidagicha yuborishingiz mumkin:\n"
        "• /stars 100\n"
        "• yoki shunchaki 100 deb yozing\n\n"
        f"Minimal miqdor: {MIN_STARS} Stars\n"
        f"Maksimal miqdor: {MAX_STARS} Stars"
    )


# =========================
# CREATE INVOICE
# =========================

async def create_invoice(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    amount: int,
):
    chat_id = update.effective_chat.id

    # Telegram limitlarini oldindan tekshiramiz
    if amount < MIN_STARS:
        await update.message.reply_text(
            f"❌ Miqdor kamida {MIN_STARS} Stars bo'lishi kerak."
        )
        return

    if amount > MAX_STARS:
        await update.message.reply_text(
            f"❌ Juda katta miqdor.\n\n"
            f"Telegram Stars invoice uchun maksimal miqdor "
            f"{MAX_STARS:,} Stars.\n\n"
            f"Iltimos, {MIN_STARS}–{MAX_STARS:,} oralig'ida son kiriting."
        )
        return

    # Har bir invoice uchun unique payload
    payload = f"donation:{update.effective_user.id}:{amount}"

    try:
        await context.bot.send_invoice(
            chat_id=chat_id,
            title="Botni qo'llab-quvvatlash ⭐",
            description=f"Botga {amount} Stars donation",
            payload=payload,

            # Telegram Stars uchun provider token kerak emas.
            # python-telegram-bot'da bo'sh string ishlatiladi.
            provider_token="",

            currency="XTR",

            prices=[
                LabeledPrice(
                    label=f"Donation — {amount} Stars",
                    amount=amount,
                )
            ],
        )

    except Exception as e:
        logger.exception("Invoice yaratishda xatolik: %s", e)

        await update.message.reply_text(
            "❌ Invoice yaratishda xatolik yuz berdi.\n"
            "Iltimos, birozdan keyin qayta urinib ko'ring."
        )


# =========================
# /stars COMMAND
# =========================

async def stars_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    # /stars parametrsiz yuborilgan bo'lsa
    if not context.args:
        await update.message.reply_text(
            "⭐ Miqdorni kiriting.\n\n"
            "Masalan:\n"
            "/stars 100"
        )
        return

    # /stars 100 kabi holat
    if len(context.args) != 1:
        await update.message.reply_text(
            "❌ Faqat bitta son kiriting.\n\n"
            "Masalan: /stars 100"
        )
        return

    try:
        amount = int(context.args[0])
    except ValueError:
        await update.message.reply_text(
            "❌ Miqdor faqat butun son bo'lishi kerak.\n\n"
            "Masalan: /stars 100"
        )
        return

    await create_invoice(update, context, amount)


# =========================
# PLAIN NUMBER
# =========================

async def number_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    text = update.message.text.strip()

    # Faqat son bo'lsa invoice yaratamiz
    if not re.fullmatch(r"[0-9]+", text):
        await update.message.reply_text(
            "❌ Tushunmadim.\n\n"
            "Stars miqdorini shunday yuboring:\n"
            "/stars 100\n"
            "yoki shunchaki:\n"
            "100"
        )
        return

    amount = int(text)

    await create_invoice(update, context, amount)


# =========================
# PRE-CHECKOUT
# =========================

async def pre_checkout(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.pre_checkout_query

    # Xavfsizlik uchun invoice payload ichidagi amount'ni
    # Telegram yuborgan real total_amount bilan solishtiramiz.
    payload = query.invoice_payload

    match = re.fullmatch(
        r"donation:(\d+):(\d+)",
        payload,
    )

    if not match:
        await query.answer(
            ok=False,
            error_message="Invoice ma'lumotlari noto'g'ri."
        )
        return

    user_id = int(match.group(1))
    expected_amount = int(match.group(2))

    # Invoice aynan shu user uchun yaratilganini tekshirish
    if user_id != query.from_user.id:
        await query.answer(
            ok=False,
            error_message="Bu invoice boshqa foydalanuvchiga tegishli."
        )
        return

    # Currency tekshiruvi
    if query.currency != "XTR":
        await query.answer(
            ok=False,
            error_message="To'lov valyutasi noto'g'ri."
        )
        return

    # Amount tekshiruvi
    if query.total_amount != expected_amount:
        await query.answer(
            ok=False,
            error_message="To'lov miqdori o'zgargan."
        )
        return

    # Hammasi joyida
    await query.answer(ok=True)


# =========================
# SUCCESSFUL PAYMENT
# =========================

async def successful_payment(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    payment = update.message.successful_payment

    amount = payment.total_amount

    # Qo'shimcha xavfsizlik tekshiruvi
    if payment.currency != "XTR":
        logger.warning(
            "Noma'lum payment currency: %s",
            payment.currency,
        )
        return

    await update.message.reply_text(
        f"Kattakon rahmat! Siz menga {amount} stars "
        f"o'tkazdingiz😊"
    )

    # Log uchun
    logger.info(
        "DONATION: user_id=%s, amount=%s XTR, charge_id=%s",
        update.effective_user.id,
        amount,
        payment.telegram_payment_charge_id,
    )


# =========================
# ERROR HANDLER
# =========================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE,
):
    logger.exception(
        "Update bilan ishlashda xatolik:",
        exc_info=context.error,
    )


# =========================
# MAIN
# =========================

def main():
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    # /start
    application.add_handler(
        CommandHandler("start", start)
    )

    # /stars 100
    application.add_handler(
        CommandHandler("stars", stars_command)
    )

    # Oddiy sonlar: 100, 500, 1000...
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            number_message,
        )
    )

    # Telegram payment flow
    application.add_handler(
        PreCheckoutQueryHandler(pre_checkout)
    )

    application.add_handler(
        MessageHandler(
            filters.SUCCESSFUL_PAYMENT,
            successful_payment,
        )
    )

    application.add_error_handler(error_handler)

    logger.info("Bot ishga tushdi...")

    application.run_polling(
        allowed_updates=Update.ALL_TYPES
    )


if __name__ == "__main__":
    main()
