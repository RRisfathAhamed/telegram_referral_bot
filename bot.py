import asyncio
import csv
import io
import logging
import os
import secrets
import string
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ChatMemberUpdated, BufferedInputFile
)
from aiogram.utils.deep_linking import create_start_link
from dotenv import load_dotenv

from database import Database

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHANNEL_ID_RAW = os.getenv("CHANNEL_ID", "").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "").strip()
ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "").strip()
DB_PATH = os.getenv("DB_PATH", "referrals.sqlite3")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required in environment variables.")
if not CHANNEL_ID_RAW:
    raise RuntimeError("CHANNEL_ID is required (for example: -1001234567890).")

CHANNEL_ID = int(CHANNEL_ID_RAW)
ADMIN_IDS = {int(x.strip()) for x in ADMIN_IDS_RAW.split(",") if x.strip()}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("referral-bot")

bot = Bot(BOT_TOKEN)
dp = Dispatcher()
db = Database(DB_PATH)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔗 My referral link", callback_data="my_link")],
        [InlineKeyboardButton(text="📊 My statistics", callback_data="my_stats")],
        [InlineKeyboardButton(text="🏆 Leaderboard", callback_data="leaderboard")],
        [InlineKeyboardButton(text="✅ Check channel membership", callback_data="check_join")],
    ])


async def user_link(user_id: int) -> str:
    code = db.get_or_create_code(user_id)
    return await create_start_link(bot, code, encode=False)


async def membership_status(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(CHANNEL_ID, user_id)
        return member.status in {
            ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR
        }
    except Exception as exc:
        log.warning("Could not check membership for %s: %s", user_id, exc)
        return False


async def show_home(message: Message, user_id: int, first_name: str = ""):
    db.ensure_user(user_id, first_name)
    code = db.get_or_create_code(user_id)
    link = await user_link(user_id)
    stats = db.get_stats(user_id)
    await message.answer(
        f"👋 Welcome {first_name or 'there'}!\n\n"
        f"Your referral code: <code>{code}</code>\n"
        f"Your referral link:\n{link}\n\n"
        f"📊 <b>Your referral statistics</b>\n"
        f"Invited users: <b>{stats['invited']}</b>\n"
        f"Joined channel: <b>{stats['joined']}</b>\n"
        f"Pending channel joins: <b>{stats['pending']}</b>\n\n"
        "Share your link. A referral is counted as successful after the invited person "
        "starts this bot using your link and then joins the channel.",
        reply_markup=main_keyboard()
    )


@dp.message(CommandStart())
async def start_handler(message: Message):
    if not message.from_user:
        return
    user = message.from_user
    db.ensure_user(user.id, user.full_name)
    args = (message.text or "").split(maxsplit=1)
    if len(args) > 1:
        code = args[1].strip()
        referrer_id = db.user_id_for_code(code)
        if referrer_id and referrer_id != user.id:
            db.set_referral(user.id, referrer_id)
        elif referrer_id == user.id:
            await message.answer("You cannot use your own referral link.")
    await show_home(message, user.id, user.first_name)


@dp.callback_query(F.data == "my_link")
async def my_link_callback(callback: CallbackQuery):
    uid = callback.from_user.id
    db.ensure_user(uid, callback.from_user.full_name)
    link = await user_link(uid)
    await callback.message.answer(f"🔗 Your personal referral link:\n{link}")
    await callback.answer()


@dp.callback_query(F.data == "my_stats")
async def my_stats_callback(callback: CallbackQuery):
    uid = callback.from_user.id
    s = db.get_stats(uid)
    await callback.message.answer(
        f"📊 <b>Your statistics</b>\n"
        f"Invited: <b>{s['invited']}</b>\n"
        f"Joined channel: <b>{s['joined']}</b>\n"
        f"Pending: <b>{s['pending']}</b>"
    )
    await callback.answer()


@dp.callback_query(F.data == "leaderboard")
async def leaderboard_callback(callback: CallbackQuery):
    rows = db.leaderboard(10)
    if not rows:
        text = "No referrals recorded yet."
    else:
        lines = ["🏆 <b>Top referrers</b>"]
        for i, (name, invited, joined) in enumerate(rows, 1):
            lines.append(f"{i}. {name} — {joined} joined / {invited} invited")
        text = "\n".join(lines)
    await callback.message.answer(text)
    await callback.answer()


@dp.callback_query(F.data == "check_join")
async def check_join_callback(callback: CallbackQuery):
    uid = callback.from_user.id
    joined = await membership_status(uid)
    if joined:
        db.mark_joined(uid)
        await callback.message.answer("✅ Membership verified. Your referral conversion is recorded if you were invited.")
    else:
        channel_text = f"\nJoin here: {CHANNEL_URL}" if CHANNEL_URL else ""
        await callback.message.answer("❌ I can't see you in the channel yet." + channel_text)
    await callback.answer()


@dp.message(Command("stats"))
async def stats_command(message: Message):
    uid = message.from_user.id
    s = db.get_stats(uid)
    await message.answer(
        f"📊 Invited: {s['invited']}\n"
        f"✅ Joined: {s['joined']}\n"
        f"⏳ Pending: {s['pending']}"
    )


@dp.message(Command("top"))
async def top_command(message: Message):
    rows = db.leaderboard(10)
    if not rows:
        await message.answer("No referrals recorded yet.")
        return
    lines = ["🏆 <b>Top referrers</b>"]
    for i, (name, invited, joined) in enumerate(rows, 1):
        lines.append(f"{i}. {name} — {joined} joined / {invited} invited")
    await message.answer("\n".join(lines))


@dp.message(Command("admin"))
async def admin_command(message: Message):
    uid = message.from_user.id
    if not is_admin(uid):
        await message.answer("You are not authorized to use the admin dashboard.")
        return
    total_users, total_referrals, total_joined = db.global_stats()
    await message.answer(
        "🛠 <b>Admin dashboard</b>\n\n"
        f"Bot users: <b>{total_users}</b>\n"
        f"Tracked referrals: <b>{total_referrals}</b>\n"
        f"Successful channel joins: <b>{total_joined}</b>\n\n"
        "Commands:\n"
        "/export — download referral CSV\n"
        "/top — top 10 referrers"
    )


@dp.message(Command("export"))
async def export_command(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Not authorized.")
        return
    rows = db.export_rows()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["user_id", "name", "referral_code", "referrer_id", "joined_channel", "created_at"])
    writer.writerows(rows)
    data = output.getvalue().encode("utf-8-sig")
    file = BufferedInputFile(data, filename="referral_report.csv")
    await message.answer_document(file, caption="Referral tracking export")


@dp.chat_member()
async def channel_member_update(event: ChatMemberUpdated):
    if event.chat.id != CHANNEL_ID:
        return
    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status
    active = {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    if old_status not in active and new_status in active:
        new_user_id = event.new_chat_member.user.id
        # Count only users who previously started the bot through a referral link.
        db.mark_joined(new_user_id)


async def main():
    await db.init()
    me = await bot.get_me()
    log.info("Starting @%s", me.username)
    # chat_member updates require the bot to be an administrator in the channel.
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
