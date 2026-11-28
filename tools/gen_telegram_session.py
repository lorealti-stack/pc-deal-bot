"""Genera TG_SESSION (StringSession) per leggere canali Telegram senza anteprima web.

Uso (sul TUO PC, una sola volta):
    pip install telethon
    python tools/gen_telegram_session.py
Inserisci api_id / api_hash presi da https://my.telegram.org -> API development tools,
poi numero di telefono e codice ricevuto su Telegram.
Copia la stringa stampata nel secret GitHub TG_SESSION. NON condividerla: dà accesso al tuo account.
"""
from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("api_id: ").strip())
api_hash = input("api_hash: ").strip()
with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nTG_SESSION =\n" + client.session.save())
