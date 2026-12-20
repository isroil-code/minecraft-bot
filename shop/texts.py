"""Everything the bot says: Uzbek, English, Russian."""

TEXTS = {
    # bottom menu
    "menu_mods": ("📦 Modlar", "📦 Mods", "📦 Моды"),
    "menu_mobs": ("👾 Moblar", "👾 Mobs", "👾 Мобы"),
    "menu_orders": ("🛒 Buyurtmalarim", "🛒 My orders", "🛒 Мои заказы"),
    "menu_referral": ("👥 Referal", "👥 Referral", "👥 Реферал"),
    "menu_account": ("👛 Hisobim", "👛 My account", "👛 Мой счёт"),
    "menu_top_up": ("🪙 Hisob To'ldirish", "🪙 Top up", "🪙 Пополнить счёт"),
    "menu_contact": ("📞 Murojaat", "📞 Contact", "📞 Написать нам"),
    "menu_help": ("🎧 Qo'llab-quvvatlash", "🎧 Support", "🎧 Поддержка"),
    "menu_hint": ("Kerakli bo'limni tanlang", "Choose a section", "Выберите раздел"),
    # buttons
    "home": ("🏠 Bosh sahifa", "🏠 Home", "🏠 Главная"),
    "back": ("⬅️ Orqaga", "⬅️ Back", "⬅️ Назад"),
    "add_money": ("🪙 Pul kiritish", "🪙 Add money", "🪙 Пополнить"),
    "get_discount": ("🎖 Chegirma olish", "🎖 Discounts", "🎖 Скидки"),
    "settings": ("⚙️ Sozlamalar", "⚙️ Settings", "⚙️ Настройки"),
    "promo": ("🎟 Promo-Bonus", "🎟 Promo bonus", "🎟 Промо-бонус"),
    "buy": ("🛒 Sotib olish: {price}", "🛒 Buy for {price}", "🛒 Купить за {price}"),
    "get_free": ("⬇️ Bepul olish", "⬇️ Get it free", "⬇️ Получить бесплатно"),
    "download": ("⬇️ Yuklab olish", "⬇️ Download", "⬇️ Скачать"),
    "write": ("✍️ Xabar yozish", "✍️ Write a message", "✍️ Написать сообщение"),
    "share": ("📨 Do'stlarga yuborish", "📨 Send to friends", "📨 Отправить друзьям"),
    # pages
    "welcome": ("👾 <b>{shop}</b> do'koniga xush kelibsiz!\n\nMinecraft uchun real ko'rinishdagi mob va modlar. Har birining o'z animatsiyasi va ovozi bor.\n\nKerakli bo'limni pastdagi menyudan tanlang 👇",
                "👾 Welcome to <b>{shop}</b>!\n\nRealistic mobs and mods for Minecraft, each with its own animations and sounds.\n\nChoose a section from the menu below 👇",
                "👾 Добро пожаловать в <b>{shop}</b>!\n\nРеалистичные мобы и моды для Minecraft, у каждого свои анимации и звуки.\n\nВыберите раздел в меню ниже 👇"),
    "mods": ("📦 <b>Modlar</b>\n\nKerakli modni tanlang.", "📦 <b>Mods</b>\n\nChoose a mod.", "📦 <b>Моды</b>\n\nВыберите мод."),
    "mobs": ("👾 <b>Moblar</b>\n\nHar bir mob mod ichida keladi. Ko'rish uchun tanlang.", "👾 <b>Mobs</b>\n\nEvery mob comes inside a mod. Tap one to see it.", "👾 <b>Мобы</b>\n\nКаждый моб входит в мод. Нажмите, чтобы посмотреть."),
    "empty": ("Hozircha bo'sh.", "Nothing here yet.", "Пока пусто."),
    "free": ("bepul", "free", "бесплатно"),
    "yours": ("✅ sizniki", "✅ yours", "✅ ваш"),
    "mod_inside": ("👾 Ichida {n} ta mob", "👾 Mobs inside: {n}", "👾 Мобов внутри: {n}"),
    "mod_price": ("💵 Narxi: <b>{price}</b>", "💵 Price: <b>{price}</b>", "💵 Цена: <b>{price}</b>"),
    "mod_discount": ("💵 Narxi: <s>{old}</s> <b>{price}</b> (chegirma {percent}%)", "💵 Price: <s>{old}</s> <b>{price}</b> ({percent}% off)", "💵 Цена: <s>{old}</s> <b>{price}</b> (скидка {percent}%)"),
    "your_balance": ("🪙 Hisobingiz: {balance}", "🪙 Your balance: {balance}", "🪙 Ваш баланс: {balance}"),
    "bought_already": ("✅ Bu mod sizda bor.", "✅ You already have this mod.", "✅ Этот мод у вас уже есть."),
    "price_changed": ("ℹ️ <b>Narx hozirgina o'zgardi.</b>", "ℹ️ <b>The price has just changed.</b>", "ℹ️ <b>Цена только что изменилась.</b>"),
    "mob_in": ("📦 <b>{mod}</b> modi ichida keladi.", "📦 Comes with the mod <b>{mod}</b>.", "📦 Входит в мод <b>{mod}</b>."),
    "poor": ("🪙 <b>Mablag' yetarli emas</b>\n\nYana <b>{missing}</b> kerak.", "🪙 <b>Not enough money</b>\n\nYou need <b>{missing}</b> more.", "🪙 <b>Недостаточно средств</b>\n\nНужно ещё <b>{missing}</b>."),
    "delivered": ("🎉 <b>{mod}</b> {version}\n\n1. {game} o'rnating\n2. Faylni <code>.minecraft/mods</code> papkasiga qo'ying\n3. Eski versiyasini o'chiring va o'yinni yoqing",
                  "🎉 <b>{mod}</b> {version}\n\n1. Install {game}\n2. Put this file in <code>.minecraft/mods</code>\n3. Remove the older version there and start the game",
                  "🎉 <b>{mod}</b> {version}\n\n1. Установите {game}\n2. Положите файл в <code>.minecraft/mods</code>\n3. Удалите старую версию и запустите игру"),
    "send_failed": ("Mod sizniki, lekin fayl yuborilmadi. Bir daqiqadan so'ng qayta urinib ko'ring.", "The mod is yours, but the file didn't arrive. Please try again in a minute.", "Мод ваш, но файл не отправился. Попробуйте ещё раз через минуту."),
    "orders": ("🛒 <b>Buyurtmalarim</b>\n\nYuklab olish uchun bosing.", "🛒 <b>My orders</b>\n\nTap one to download it.", "🛒 <b>Мои заказы</b>\n\nНажмите, чтобы скачать."),
    "account": ("🪙 <b>Kabinetingizga xush kelibsiz.</b>\n\n┠ 📋 <b>Ma'lumotlaringiz:</b>\n┠ 👤 ID raqamingiz: <code>{id}</code>\n┠ 🪙 Hisobingiz: <b>{balance}</b>\n┠ 🎖 Chegirmangiz: {percent}%\n┖ 📥 Kiritgan pullaringiz: {deposited}",
                "🪙 <b>Welcome to your account.</b>\n\n┠ 📋 <b>Your details:</b>\n┠ 👤 Your ID: <code>{id}</code>\n┠ 🪙 Balance: <b>{balance}</b>\n┠ 🎖 Discount: {percent}%\n┖ 📥 Topped up in total: {deposited}",
                "🪙 <b>Добро пожаловать в кабинет.</b>\n\n┠ 📋 <b>Ваши данные:</b>\n┠ 👤 Ваш ID: <code>{id}</code>\n┠ 🪙 Баланс: <b>{balance}</b>\n┠ 🎖 Скидка: {percent}%\n┖ 📥 Всего пополнено: {deposited}"),
    "top_up": ("🪙 <b>Hisob to'ldirish</b>\n\nTo'lov usulini tanlang va summani kiriting.", "🪙 <b>Top up</b>\n\nChoose how to pay, then enter the amount.", "🪙 <b>Пополнение счёта</b>\n\nВыберите способ оплаты и введите сумму."),
    "ask_amount": ("{method}\n\nSummani so'mda yozing. Eng kami: <b>{least}</b>.", "{method}\n\nType the amount in so'm. The smallest is <b>{least}</b>.", "{method}\n\nНапишите сумму в сумах. Минимум: <b>{least}</b>."),
    "bad_amount": ("Summani raqam bilan yozing. Eng kami: {least}, eng ko'pi: {most}.", "Type the amount as a number, from {least} to {most}.", "Напишите сумму числом, от {least} до {most}."),
    "pay_stars": ("⭐ {stars} Stars = hisobingizga {amount}. Stars faqat butun sonda bo'ladi.", "⭐ {stars} Stars adds {amount} to your balance. Stars only come in whole numbers.", "⭐ {stars} Stars = {amount} на баланс. Stars бывают только целыми."),
    "invoice_title": ("Hisob to'ldirish", "Top up", "Пополнение счёта"),
    "invoice_text": ("Hisobingizga {amount} qo'shiladi", "Adds {amount} to your balance", "{amount} на ваш баланс"),
    "pay_manual": ("{method}\n\n┠ 💵 Summa: <b>{amount}</b>\n┠ 💳 Hisob: <code>{account}</code>\n┖ 👤 Egasi: {holder}\n\n{note}Aynan shu summani o'tkazing va <b>chek rasmini shu yerga yuboring</b>. To'lov: #{id}",
                   "{method}\n\n┠ 💵 Amount: <b>{amount}</b>\n┠ 💳 Account: <code>{account}</code>\n┖ 👤 Name: {holder}\n\n{note}Send exactly this amount, then <b>send a picture of the receipt here</b>. Payment: #{id}",
                   "{method}\n\n┠ 💵 Сумма: <b>{amount}</b>\n┠ 💳 Счёт: <code>{account}</code>\n┖ 👤 Получатель: {holder}\n\n{note}Переведите точно эту сумму и <b>отправьте сюда фото чека</b>. Платёж: #{id}"),
    "need_receipt": ("Chek rasmini yoki faylini yuboring.", "Please send the receipt as a picture or file.", "Отправьте чек картинкой или файлом."),
    "receipt_sent": ("✅ Chek qabul qilindi. Tekshirilgach, pul hisobingizga tushadi. #{id}", "✅ Receipt received. The money appears on your balance once it has been checked. #{id}", "✅ Чек получен. Деньги появятся на балансе после проверки. #{id}"),
    "too_many": ("Avvalgi cheklaringiz hali tekshirilmoqda. Biroz kuting.", "Your earlier receipts are still being checked. Please wait a little.", "Ваши прошлые чеки ещё проверяются. Немного подождите."),
    "paid": ("✅ Hisobingizga <b>{amount}</b> qo'shildi.\n🪙 Hisobingiz: {balance}", "✅ <b>{amount}</b> added.\n🪙 Your balance: {balance}", "✅ Зачислено <b>{amount}</b>.\n🪙 Ваш баланс: {balance}"),
    "rejected": ("❌ #{id} to'lov tasdiqlanmadi. Savolingiz bo'lsa, \"Murojaat\" orqali yozing.", "❌ Payment #{id} was not confirmed. If you have a question, write to us through Contact.", "❌ Платёж #{id} не подтверждён. Если есть вопрос, напишите нам."),
    "wrong_invoice": ("Bu to'lov endi ishlamaydi. Botda qaytadan oching.", "This invoice no longer works. Please open a new one in the bot.", "Этот счёт больше не действует. Откройте новый в боте."),
    "closed": ("Do'kon hozir yopiq. Keyinroq urinib ko'ring.", "The shop is closed right now. Please try later.", "Магазин сейчас закрыт. Попробуйте позже."),
    "friend_bonus": ("👥 Do'stingiz hisobini to'ldirdi. Sizga <b>{amount}</b> bonus!", "👥 Your friend topped up. You get a bonus of <b>{amount}</b>!", "👥 Ваш друг пополнил счёт. Ваш бонус: <b>{amount}</b>!"),
    "referral": ("👥 <b>Referal</b>\n\nDo'stingiz har safar hisobini to'ldirganda, sizga <b>{percent}%</b> bonus tushadi.\n\n┠ 👤 Taklif qilganlaringiz: {friends}\n┖ 🪙 Ishlab topganingiz: {earned}\n\nHavolangiz:\n{link}",
                 "👥 <b>Referral</b>\n\nEvery time a friend you invited tops up, you get <b>{percent}%</b> of it.\n\n┠ 👤 Friends invited: {friends}\n┖ 🪙 Earned: {earned}\n\nYour link:\n{link}",
                 "👥 <b>Реферал</b>\n\nКаждый раз, когда приглашённый друг пополняет счёт, вы получаете <b>{percent}%</b>.\n\n┠ 👤 Приглашено: {friends}\n┖ 🪙 Заработано: {earned}\n\nВаша ссылка:\n{link}"),
    "discounts": ("🎖 <b>Chegirma olish</b>\n\nQancha ko'p pul kiritsangiz, chegirma shuncha katta.\n\n{levels}\n\n📥 Kiritganingiz: {deposited}\n🎖 Chegirmangiz: <b>{percent}%</b>",
                  "🎖 <b>Discounts</b>\n\nThe more you top up, the bigger your discount.\n\n{levels}\n\n📥 Topped up so far: {deposited}\n🎖 Your discount: <b>{percent}%</b>",
                  "🎖 <b>Скидки</b>\n\nЧем больше вы пополняете, тем больше скидка.\n\n{levels}\n\n📥 Вы пополнили: {deposited}\n🎖 Ваша скидка: <b>{percent}%</b>"),
    "level": ("{mark} {name}: {deposited} dan, {percent}%", "{mark} {name}: from {deposited}, {percent}%", "{mark} {name}: от {deposited}, {percent}%"),
    "ask_promo": ("🎟 Promo-kodni yozing.", "🎟 Type your promo code.", "🎟 Напишите промокод."),
    "promo_ok": ("🎉 Hisobingizga <b>{amount}</b> bonus qo'shildi!", "🎉 A bonus of <b>{amount}</b> was added!", "🎉 Вам начислен бонус <b>{amount}</b>!"),
    "promo_bad": ("❌ Bunday kod yo'q yoki muddati tugagan.", "❌ That code doesn't exist or has ended.", "❌ Такого кода нет или он закончился."),
    "promo_used": ("❌ Siz bu kodni ishlatgansiz.", "❌ You have already used this code.", "❌ Вы уже использовали этот код."),
    "slow_down": ("Juda ko'p urinish. 10 daqiqadan so'ng qayting.", "Too many tries. Come back in 10 minutes.", "Слишком много попыток. Вернитесь через 10 минут."),
    "choose_language": ("⚙️ <b>Sozlamalar</b>\n\nTilni tanlang.", "⚙️ <b>Settings</b>\n\nChoose your language.", "⚙️ <b>Настройки</b>\n\nВыберите язык."),
    "ask_message": ("📞 <b>Murojaat</b>\n\nXabaringizni bitta qilib yozing. Rasm ham yuborsa bo'ladi. To'lov haqida bo'lsa, raqamini ham yozing.",
                    "📞 <b>Contact</b>\n\nWrite everything in one message. A picture works too. For a payment, add its number.",
                    "📞 <b>Написать нам</b>\n\nНапишите всё одним сообщением. Можно картинку. Если вопрос о платеже, укажите номер."),
    "message_sent": ("✅ Yuborildi. Javob shu yerga keladi.", "✅ Sent. The answer will arrive here.", "✅ Отправлено. Ответ придёт сюда."),
    "answer": ("💬 <b>Do'kondan javob:</b>", "💬 <b>Answer from the shop:</b>", "💬 <b>Ответ магазина:</b>"),
    "help": ("🎧 <b>Qo'llab-quvvatlash</b>\n\n1. <b>Hisob To'ldirish</b> orqali pul kiriting.\n2. <b>Modlar</b> bo'limidan modni sotib oling.\n3. Fayl shu yerga keladi va <b>Buyurtmalarim</b> da saqlanadi.\n\n/terms: do'kon qoidalari\n/paysupport: to'lov va pul qaytarish\n\n<i>Rasmiy Minecraft mahsuloti emas. Mojang yoki Microsoft tomonidan tasdiqlanmagan va ular bilan bog'liq emas.</i>",
             "🎧 <b>Support</b>\n\n1. Add money with <b>Top up</b>.\n2. Buy a mod in <b>Mods</b>.\n3. The file arrives here and stays in <b>My orders</b>.\n\n/terms: shop terms\n/paysupport: payments and refunds\n\n<i>Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft.</i>",
             "🎧 <b>Поддержка</b>\n\n1. Пополните баланс в <b>Пополнить счёт</b>.\n2. Купите мод в разделе <b>Моды</b>.\n3. Файл придёт сюда и останется в <b>Мои заказы</b>.\n\n/terms: правила магазина\n/paysupport: платежи и возвраты\n\n<i>Не официальный продукт Minecraft. Не одобрено Mojang или Microsoft и не связано с ними.</i>"),
    "money": ("{n} so'm", "{n} so'm", "{n} сум"),
}
ORDER = ("uz", "en", "ru")


def t(key, language, **values):
    text = TEXTS[key][ORDER.index(language if language in ORDER else "uz")]
    return text.format(**values) if values else text


def money(amount, language="uz"):
    return t("money", language, n=f"{amount:,}".replace(",", " "))


MENU = {label: key[5:] for key, labels in TEXTS.items() if key.startswith("menu_") and key != "menu_hint" for label in labels}


def menu_page(text):
    """Which page a bottom-menu tap means, in any language."""
    return MENU.get(text)
