from threading import Thread
from flask import Flask
import telebot
from config import PORT
import db
from handlers_user import register_user_handlers
from handlers_admin import register_admin_handlers

BOT_TOKEN = "8925665338:AAHMGcJeQTHtvP7H6CmQmVECvWd7rWMcKCs"

app = Flask(__name__)


@app.route("/")
def health():
    return "OK", 200


def run_flask():
    app.run(host="0.0.0.0", port=PORT)


def main():
    db.init_db()
    bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
    register_user_handlers(bot)
    register_admin_handlers(bot)

    Thread(target=run_flask, daemon=True).start()
    bot.infinity_polling(skip_pending=True)


if __name__ == "__main__":
    main()
    
