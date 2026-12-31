import logging
import re
import os
import threading
from http.server import BaseHTTPRequestHandler, HHTPServer
from datetime import datetime, timedelta
from collections import defaultdict
from telegram import Update, ChatPermissions, MessageEntity
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ================= НАСТРОЙКИ =================
BOT_TOKEN = "9227129375:AAG76odizEPqVUB5FmdsdzRxQ7a6OTdsJTA"
GROUP_ID = -1005329200978  # ВСТАВЬТЕ ID ВАШЕЙ ГРУППЫ (чата комментариев)

# Настройка антиспама
SPAM_LIMIT = 5       # Максимум сообщений
SPAM_SECONDS = 10    # За сколько секунд
MUTE_MINUTES = 5     # На сколько минут мутить за спам

# Фильтр ссылок (True - удалять, False - разрешить)
DELETE_LINKS = True
DELETE_MENTIONS = True  # Удалять ли упоминания каналов/юзеров через @username
# =============================================

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

user_messages = defaultdict(list)

def has_link(message) -> bool:
    """Проверяет, есть ли в сообщении или подписи к фото/видео ссылки"""
    entities = list(message.entities or []) + list(message.caption_entities or [])
    for entity in entities:
        if entity.type in [MessageEntity.URL, MessageEntity.TEXT_LINK]:
            return True
        if DELETE_MENTIONS and entity.type == MessageEntity.MENTION:
            return True

    text = (message.text or message.caption or "").lower()
    if re.search(r'(https?://|www\.|t\.me/|telegram\.me/)', text):
        return True
    return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    await update.message.reply_text(
        f"👋 Привет, {update.effective_user.first_name}!\n"
        f"Я бот-модератор.\n\n"
        f"Узнать ID чата: /myid"
    )

async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    await update.message.reply_text(
        f"Ваш ID: {update.effective_user.id}\n"
        f"ID этого чата: {update.effective_chat.id}",
        parse_mode="Markdown"
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.from_user:
        return

    chat_id = message.chat_id
    user_id = message.from_user.id

    # Работаем только в указанной группе
    if chat_id == GROUP_ID:
        # Не трогаем самого бота и посты от имени канала
        if user_id == context.bot.id or message.sender_chat:
            return

        # Не трогаем администраторов и создателя чата
        try:
            member = await context.bot.get_chat_member(chat_id, user_id)
            if member.status in ['administrator', 'creator']:
                return
        except Exception as e:
            logging.error(f"Ошибка проверки прав: {e}")

        # 1. ПРОВЕРКА НА ССЫЛКИ
        if DELETE_LINKS and has_link(message):
            try:
                await message.delete()
                await context.bot.send_message(
                    chat_id,
                    f"🚫 {message.from_user.first_name}, ссылки в этом чате запрещены!"
                )
            except Exception as e:
                logging.error(f"Не удалось удалить ссылку: {e}")
            return

        # 2. ПРОВЕРКА НА АНТИСПАМ (ФЛУД)
        now = datetime.now()
        user_messages[user_id] = [
            (t, msg_id) for t, msg_id in user_messages[user_id]
            if now - t < timedelta(seconds=SPAM_SECONDS)
        ]
        user_messages[user_id].append((now, message.message_id))

        if len(user_messages[user_id]) > SPAM_LIMIT:
            for _, msg_id in user_messages[user_id]:
                try:
                    await context.bot.delete_message(chat_id, msg_id)
                except Exception:
                    pass
                    
                    try:
                        await context.bot.restrict_chat_member(
                    chat_id=chat_id,
                    user_id=user_id,
                    permissions=ChatPermissions(can_send_messages=False),
                    until_date=now + timedelta(minutes=MUTE_MINUTES)
                )
                        await context.bot.send_message(
                    chat_id,
                    f"🚨 {message.from_user.first_name} замучен на {MUTE_MINUTES} мин. за спам!"
                )
                    except Exception as e:
                        logging.error(f"Не удалось замутить: {e}")

            user_messages[user_id].clear()

    # В личке подсказываем ID
    elif message.chat.type == 'private':
        await message.reply_text("Я работаю только в привязанной группе. Используйте /myid в группе, чтобы узнать её ID.")
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")

def run_health_server():
    port = int(os.environ.get("PORT", 8000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    server.serve_forever()
def main():
    threading.Thread(target=run_health_server, daemon=True).start()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(MessageHandler(~filters.COMMAND, handle_message))

    print("✅ Бот-модератор запущен!")
    app.run_polling()

main()
