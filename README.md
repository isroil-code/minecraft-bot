# Meme Mobs shop bot

Telegram shop for Minecraft mods, with a Django admin panel.

**Start:** double-click `start.bat`. The first time it asks for the token from @BotFather and lets you make an admin login. Then open the owner link it prints, once, in your own Telegram.
The bot and the panel (http://127.0.0.1:8000/admin/) work while that window is open.

| I want to | Where in the admin panel |
|---|---|
| Add, change or delete a mod | Mods (price and "on sale" can be changed right in the list) |
| Add mobs with pictures | Mobs, or at the bottom of a mod |
| Turn on Click, Payme, ... | Payment methods: fill in the account number, tick "shown to customers" |
| Check a receipt | In Telegram with the buttons, or Top-ups > Approve / Reject |
| Give Stars back | Top-ups > tick it > Refund (return the order first if the money was spent) |
| Take a sale back | Orders > tick it > Take the mod back |
| Give or take balance | Balance changes > Add |
| Star rate, referral %, smallest top-up, terms, close the shop | Shop settings |

- Everything is in `data/` (database, log, 14 daily backups) and `media/` (mod files, pictures). Never share `.env`, `data/` or `media/mods/`.
- All bot texts, in three languages: `shop/texts.py`.
- Tests with a pretend Telegram: `.venv\Scripts\python manage.py test`
- On a server: set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in `.env` and put the panel behind HTTPS.

**Render:** build `pip install -r requirements.txt`, start `python manage.py start`. It needs a paid instance with a disk mounted at `/var/data`.
Environment: `BOT_TOKEN`, `SECRET_KEY` (Generate), `DATA_DIR=/var/data`, `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`, `PYTHONUNBUFFERED=1`.
