"""
X / Twitter Username History Bot
=================================
Uses memory.lol (free, no API key needed) to look up past usernames.

SETUP:
1. Install dependency:
       pip install python-telegram-bot requests

2. Create your bot:
   - Open Telegram → search @BotFather
   - Send /newbot → follow prompts → copy your BOT_TOKEN

3. Paste your token below (BOT_TOKEN = "...") or set env var:
       export BOT_TOKEN="your_token_here"

4. Run:
       python xhistory_bot.py

FREE HOSTING OPTIONS (no credit card):
   - Railway.app  (500 hrs/month free)
   - Render.com   (free tier, spins down when idle)
   - Fly.io       (free allowance)
   - Oracle Cloud (always-free VPS)
   - Your own PC / Raspberry Pi
"""

import os
import re
import requests
from datetime import datetime
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN = os.environ.get("BOT_TOKEN", "PASTE_YOUR_TOKEN_HERE")
MEMORY_LOL_URL = "https://memory.lol/tw/{username}"
# ──────────────────────────────────────────────────────────────────────────────


def clean_handle(raw: str) -> str:
    """Strip @ and whitespace from a username input."""
    return raw.strip().lstrip("@").strip()


def fetch_username_history(username: str) -> dict | None:
    """
    Query memory.lol for historical screen names.
    Returns parsed JSON or None on failure.
    """
    url = MEMORY_LOL_URL.format(username=username)
    headers = {
        "User-Agent": "XHistoryBot/1.0 (Telegram bot; research use)"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json()
        return None
    except requests.RequestException:
        return None


def format_history(username: str, data: dict) -> str:
    """Format the memory.lol JSON response into a readable Telegram message."""
    # memory.lol returns: { "accounts": [ { "id": "...", "screen-names": [...] } ] }
    accounts = data.get("accounts", [])

    if not accounts:
        return (
            f"❌ No history found for *@{username}*\n\n"
            "This could mean:\n"
            "• The account has never changed its username\n"
            "• It's not in memory.lol's archive yet\n"
            "• The username doesn't exist"
        )

    lines = [f"🔍 *Username history for @{username}*\n"]

    for account in accounts:
        account_id = account.get("id", "unknown")
        screen_names = account.get("screen-names", [])

        lines.append(f"🆔 Twitter ID: `{account_id}`")
        lines.append(f"📋 *{len(screen_names)} username(s) found:*\n")

        for entry in screen_names:
            # Each entry is either a string (username) or [username, date_str]
            if isinstance(entry, list) and len(entry) >= 2:
                name, date_raw = entry[0], entry[1]
                # Try to parse and reformat the date
                try:
                    # memory.lol dates are like "2021-03-15"
                    dt = datetime.strptime(date_raw[:10], "%Y-%m-%d")
                    date_fmt = dt.strftime("%b %d, %Y")
                except ValueError:
                    date_fmt = date_raw
                lines.append(f"  • `@{name}` — seen {date_fmt}")
            elif isinstance(entry, str):
                lines.append(f"  • `@{entry}`")

        lines.append("")  # blank line between accounts

    lines.append("_Data source: memory.lol (Wayback Machine + Twitter Stream Grab)_")
    return "\n".join(lines)


# ─── HANDLERS ─────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 *X Username History Bot*\n\n"
        "Look up past usernames of any X (Twitter) account for free.\n\n"
        "*How to use:*\n"
        "• Send any @username or just the handle\n"
        "• Or use: `/lookup @NanosWallet`\n\n"
        "Data is pulled from [memory.lol](https://github.com/travisbrown/memory.lol), "
        "which indexes 500M+ historical screen names from public archives.\n\n"
        "⚡ *Free. No API key needed.*",
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Help*\n\n"
        "*Commands:*\n"
        "`/start` — Welcome message\n"
        "`/lookup @username` — Look up username history\n"
        "`/help` — This message\n\n"
        "*Or just send a username directly:*\n"
        "`@NanosWallet` or `NanosWallet`\n\n"
        "*Limitations:*\n"
        "• Free access covers recent ~60 days without login\n"
        "• Older data may require memory.lol GitHub auth\n"
        "• Private/protected accounts have limited coverage\n\n"
        "*Alternative tools:*\n"
        "• https://memory.lol/tw/{username}\n"
        "• https://twitter.lolarchiver.com/",
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )


async def lookup_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /lookup @username"""
    args = context.args
    if not args:
        await update.message.reply_text(
            "⚠️ Please provide a username.\nExample: `/lookup @NanosWallet`",
            parse_mode="Markdown",
        )
        return
    username = clean_handle(args[0])
    await do_lookup(update, username)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle plain text messages — treat them as username lookups."""
    text = update.message.text.strip()

    # Accept @username or plain username (no spaces, no commands)
    if re.match(r"^@?[A-Za-z0-9_]{1,50}$", text):
        username = clean_handle(text)
        await do_lookup(update, username)
    else:
        await update.message.reply_text(
            "💡 Send me an X username like `@NanosWallet` or use `/lookup @username`",
            parse_mode="Markdown",
        )


async def do_lookup(update: Update, username: str):
    """Core lookup logic shared by both handlers."""
    # Validate username format
    if not re.match(r"^[A-Za-z0-9_]{1,15}$", username):
        await update.message.reply_text(
            f"❌ `{username}` doesn't look like a valid X username.\n"
            "Usernames can only contain letters, numbers, and underscores (max 15 chars).",
            parse_mode="Markdown",
        )
        return

    # Show typing indicator
    await update.message.chat.send_action("typing")

    # Fetch from memory.lol
    loading_msg = await update.message.reply_text(
        f"🔎 Looking up history for *@{username}*...",
        parse_mode="Markdown",
    )

    data = fetch_username_history(username)

    if data is None:
        await loading_msg.edit_text(
            f"⚠️ Could not reach memory.lol for *@{username}*.\n"
            "The service may be temporarily unavailable. Try again in a moment.",
            parse_mode="Markdown",
        )
        return

    result = format_history(username, data)

    await loading_msg.edit_text(
        result,
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main():
    if BOT_TOKEN == "PASTE_YOUR_TOKEN_HERE":
        print("❌ ERROR: Set your BOT_TOKEN first!")
        print("   Edit xhistory_bot.py line 22, or run:")
        print("   export BOT_TOKEN='your_token_here'")
        return

    print("🤖 X History Bot starting...")
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("lookup", lookup_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("✅ Bot is running. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
