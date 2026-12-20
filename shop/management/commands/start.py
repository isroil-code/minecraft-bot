"""python manage.py start: the bot and the admin panel together, in one window."""
import getpass
import logging
import os
import re
import signal
import sqlite3
import sys
import threading
import time
from datetime import datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from shop.bot import Bot
from shop.models import Customer
from shop.telegram import ApiError, NetworkError, Telegram

log = logging.getLogger("shop")
COMMANDS = {
    "uz": ["Bosh sahifa", "Modlar", "Moblar", "Buyurtmalarim", "Hisobim", "Hisob to'ldirish", "Til", "Do'kon qoidalari", "To'lov bo'yicha yordam", "Yordam"],
    "ru": ["Главная", "Моды", "Мобы", "Мои заказы", "Мой счёт", "Пополнить счёт", "Язык", "Правила магазина", "Помощь с платежами", "Помощь"],
}
COMMAND_NAMES = ["start", "mods", "mobs", "orders", "account", "topup", "language", "terms", "paysupport", "help"]


class Command(BaseCommand):
    help = "Runs the shop: Telegram bot and admin panel."

    def handle(self, **options):
        signal.signal(signal.SIGTERM, signal.default_int_handler)      # a server stops programs this way
        if settings.ON_RENDER and not os.path.ismount(settings.DATA_DIR):
            log.warning("NO DISK at %s: customers, balances and uploaded mods are lost at every restart. Add a Render disk before selling.", settings.DATA_DIR)
        call_command("migrate", verbosity=0)
        api, me = self.connect()
        if not get_user_model().objects.filter(is_superuser=True).exists():
            if os.environ.get("DJANGO_SUPERUSER_USERNAME") and os.environ.get("DJANGO_SUPERUSER_PASSWORD"):
                call_command("createsuperuser", interactive=False, email=os.environ.get("DJANGO_SUPERUSER_EMAIL", ""))
            elif sys.stdin and sys.stdin.isatty():
                self.stdout.write("\nMake your login for the admin panel (the email can stay empty):")
                call_command("createsuperuser")
            else:
                raise CommandError("Set DJANGO_SUPERUSER_USERNAME and DJANGO_SUPERUSER_PASSWORD, so that the admin login can be made.")
        self.serve_admin()
        bot = Bot(api, me["username"])
        admin = f"https://{settings.SITE}" if settings.SITE else f"http://127.0.0.1:{settings.ADMIN_PORT}"
        self.prepare(api)
        self.stdout.write(self.style.SUCCESS(f"\nBot:         https://t.me/{me['username']}"))
        self.stdout.write(self.style.SUCCESS(f"Admin panel: {admin}/admin/"))
        if not Customer.objects.filter(is_owner=True).exists():
            self.stdout.write(self.style.WARNING(f"\nOpen this link once, in your own Telegram, to become the owner:\nhttps://t.me/{me['username']}?start={bot.claim}"))
        self.stdout.write("\nThe shop works while this window is open. Ctrl+C stops it.\n")
        threading.Thread(target=self.backups, daemon=True).start()
        try:
            self.listen(api, bot)
        except KeyboardInterrupt:
            self.stdout.write("Stopping...")
            for worker in bot.workers:
                worker.shutdown()

    def connect(self):
        token = settings.BOT_TOKEN
        while True:
            if not token:
                if not (sys.stdin and sys.stdin.isatty()):
                    raise CommandError("BOT_TOKEN is missing or Telegram does not accept it.")
                token = getpass.getpass("Paste the bot token from @BotFather (it stays invisible) and press Enter: ").strip()
                if not re.fullmatch(r"\d+:[\w-]{30,}", token):
                    self.stdout.write("That doesn't look like a token. Copy it again from @BotFather.")
                    token = ""
                    continue
            api = Telegram(token, settings.TELEGRAM_API)
            try:
                me = api.call("getMe")
            except ApiError as e:
                if e.code not in (401, 404):
                    raise CommandError(str(e))
                self.stdout.write("Telegram doesn't accept this token.")
                token = ""
                continue
            except NetworkError as e:
                self.stdout.write(f"No connection to Telegram ({e}). Trying again in 10 seconds...")
                time.sleep(10)
                continue
            if token != settings.BOT_TOKEN:
                lines = [line for line in settings.ENV_FILE.read_text(encoding="utf-8-sig").splitlines() if not line.startswith("BOT_TOKEN=")]
                settings.ENV_FILE.write_text("\n".join([*lines, f"BOT_TOKEN={token}"]) + "\n", encoding="utf-8")
                settings.BOT_TOKEN = token
            return api, me

    def serve_admin(self):
        from waitress.server import create_server

        from config.wsgi import application
        try:
            server = create_server(application, host=settings.ADMIN_HOST, port=settings.ADMIN_PORT, threads=6,
                                   **({"trusted_proxy": "*", "trusted_proxy_headers": {"x-forwarded-proto"}} if settings.ON_RENDER else {}))
        except OSError:
            raise CommandError(f"Port {settings.ADMIN_PORT} is busy. Is the shop already running in another window?")
        threading.Thread(target=server.run, daemon=True).start()

    def prepare(self, api):
        try:
            api.call("deleteWebhook")
            english = ["Home", "Mods", "Mobs", "My orders", "My account", "Top up", "Language", "Shop terms", "Payment help", "Help"]
            for code, words in [(None, COMMANDS["uz"]), ("ru", COMMANDS["ru"]), ("en", english)]:
                api.call("setMyCommands", commands=[{"command": c, "description": w} for c, w in zip(COMMAND_NAMES, words)], language_code=code)
        except (ApiError, NetworkError) as e:
            log.warning("command menu not updated: %s", e)

    def listen(self, api, bot):
        offset = None
        while True:
            try:
                updates = api.call("getUpdates", _timeout=60, offset=offset, timeout=50, allowed_updates=["message", "callback_query", "pre_checkout_query"])
            except ApiError as e:
                if e.code == 409:
                    log.error("Another program is using this bot token. Close the other bot window.")
                elif e.code == 401:
                    raise CommandError("Telegram no longer accepts the token. Put the new one in .env and start again.")
                else:
                    log.error("getUpdates: %s", e)
                time.sleep(5)
                continue
            except NetworkError as e:
                log.warning("%s", e)
                time.sleep(3)
                continue
            for update in updates:
                while True:
                    try:
                        bot.handle(update)
                        break
                    except Exception:       # only payments run here, and a payment must not be lost
                        log.exception("a payment could not be saved, trying again")
                        time.sleep(3)
                offset = update["update_id"] + 1

    def backups(self):
        folder = settings.DATA_DIR / "backups"
        folder.mkdir(exist_ok=True)
        while True:
            target = folder / f"shop-{datetime.now():%Y%m%d}.sqlite3"
            if not target.exists():
                try:
                    source, copy = sqlite3.connect(settings.DATABASES["default"]["NAME"]), sqlite3.connect(target)
                    with copy:
                        source.backup(copy)
                    source.close()
                    copy.close()
                    for old in sorted(folder.glob("shop-*.sqlite3"))[:-14]:
                        old.unlink()
                except (OSError, sqlite3.Error):
                    log.exception("backup failed")
            time.sleep(3600)
