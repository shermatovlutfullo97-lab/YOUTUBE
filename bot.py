import os
import re
import logging
import tempfile
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)
import yt_dlp

# .env faylidan BOT_TOKEN ni o'qiymiz
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Telegram bot fayl yuborishda 50MB limitga ega (oddiy bot uchun)
MAX_FILE_SIZE_MB = 50

# Loglarni ko'rish uchun
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

URL_REGEX = re.compile(r"https?://\S+")


# /start buyrug'i
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salom! Menga video/audio linkini yuboring "
        "(YouTube, Instagram, TikTok va h.k.), video yoki audio "
        "shaklida yuklab beraman.\n\n/help - yordam"
    )


# /help buyrug'i
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Foydalanish:\n"
        "1. Menga video linkini yuboring\n"
        "2. 'Video' yoki 'Audio' tugmasini tanlang\n"
        "3. Fayl tayyor bo'lganda yuboraman\n\n"
        f"Eslatma: fayl hajmi {MAX_FILE_SIZE_MB}MB dan katta bo'lmasligi kerak."
    )


# Link kelganda - Video/Audio tanlovini chiqarish
async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text or ""
    match = URL_REGEX.search(text)

    if not match:
        await update.message.reply_text(
            "Iltimos, to'g'ri link yuboring (http:// yoki https:// bilan boshlanishi kerak)."
        )
        return

    url = match.group(0)
    # Linkni foydalanuvchi sessiyasida vaqtincha saqlaymiz
    context.user_data["pending_url"] = url

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎥 Video", callback_data="video"),
                InlineKeyboardButton("🎵 Audio", callback_data="audio"),
            ]
        ]
    )
    await update.message.reply_text(
        "Nima shaklida yuklab olay?", reply_markup=keyboard
    )


# Video/Audio tugmasi bosilganda
async def handle_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    choice = query.data  # "video" yoki "audio"
    url = context.user_data.get("pending_url")

    if not url:
        await query.edit_message_text("Link topilmadi. Iltimos, linkni qaytadan yuboring.")
        return

    await query.edit_message_text(f"⏳ {choice.capitalize()} yuklanmoqda, biroz kuting...")

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_template = os.path.join(tmp_dir, "%(title).80s.%(ext)s")

            if choice == "audio":
                ydl_opts = {
                    "format": "bestaudio/best",
                    "outtmpl": out_template,
                    "postprocessors": [
                        {
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": "192",
                        }
                    ],
                    "quiet": True,
                    "noplaylist": True,
                }
            else:
                ydl_opts = {
                    "format": f"best[filesize<{MAX_FILE_SIZE_MB}M]/best",
                    "outtmpl": out_template,
                    "quiet": True,
                    "noplaylist": True,
                }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                filename = ydl.prepare_filename(info)
                # Audio uchun kengaytma mp3 ga o'zgaradi
                if choice == "audio":
                    filename = os.path.splitext(filename)[0] + ".mp3"

            if not os.path.exists(filename):
                await query.message.reply_text("Yuklab bo'lmadi. Faylni topib bo'lmadi.")
                return

            size_mb = os.path.getsize(filename) / (1024 * 1024)
            if size_mb > MAX_FILE_SIZE_MB:
                await query.message.reply_text(
                    f"Fayl juda katta ({size_mb:.1f}MB). "
                    f"Limit: {MAX_FILE_SIZE_MB}MB."
                )
                return

            with open(filename, "rb") as f:
                if choice == "audio":
                    await query.message.reply_audio(audio=f)
                else:
                    await query.message.reply_video(video=f)

    except Exception as e:
        logger.error(f"Yuklashda xatolik: {e}")
        await query.message.reply_text(
            "❌ Yuklashda xatolik yuz berdi. Link to'g'riligini tekshiring "
            "yoki boshqa link bilan urinib ko'ring."
        )
    finally:
        context.user_data.pop("pending_url", None)


# Link bo'lmagan oddiy matnlarga javob
async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Menga video/audio linkini yuboring, men yuklab beraman. "
        "Yordam uchun /help yozing."
    )


def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN topilmadi. .env faylini tekshiring.")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(handle_choice))
    app.add_handler(
        MessageHandler(filters.TEXT & filters.Entity("url"), handle_link)
    )
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, echo)
    )

    logger.info("Bot ishga tushdi...")
    app.run_polling()


if __name__ == "__main__":
    main()
