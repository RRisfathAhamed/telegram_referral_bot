# Telegram Referral Tracking Bot (Python)

A Telegram bot that creates a unique referral code for each user, provides a deep link, tracks referred users, and counts successful channel joins.

## Features

- Unique referral code for each user
- Personal deep link: `https://t.me/BOT_USERNAME?start=REFERRAL_CODE`
- First valid referrer wins; self-referrals are rejected
- Tracks invited, joined, and pending referrals
- Channel membership verification button
- Live channel join tracking through Telegram `chat_member` updates
- Top-10 leaderboard
- Admin dashboard and CSV export
- SQLite persistence

## 1. Create the Telegram bot

1. Open Telegram and message [@BotFather](https://t.me/BotFather).
2. Run `/newbot`, follow the prompts, and copy the bot token.
3. Keep the token private. Never publish it or commit it to Git.

## 2. Add the bot to your channel

1. Add the bot to the target channel.
2. Promote it to an administrator.
3. Enable the permission needed to manage/invite subscribers if Telegram's channel settings require it.
4. The bot must be an admin to receive `chat_member` updates and reliably detect new channel joins.

For a private channel, use its numeric chat ID (commonly like `-1001234567890`) as `CHANNEL_ID`. For a public channel, you can still use its numeric ID and set `CHANNEL_URL` to the public `https://t.me/...` link.

To obtain the numeric channel ID, forward a channel post to a trusted ID lookup bot, or use a Telegram client/API method. Verify the ID before deploying.

## 3. Configure locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:
- `BOT_TOKEN`: token from BotFather
- `CHANNEL_ID`: numeric channel ID
- `CHANNEL_URL`: optional join link
- `ADMIN_IDS`: your numeric Telegram user ID(s), comma-separated

Run:

```bash
python bot.py
```

Open your bot and send `/start`.

## 4. Deploy on Render (24/7 worker)

1. Push this folder to a private GitHub repository.
2. Sign in to Render and create a **Background Worker** from that repository.
3. Render can detect `render.yaml`; alternatively set:
   - Build command: `pip install -r requirements.txt`
   - Start command: `python bot.py`
4. Add the environment variables listed above.
5. Attach a persistent disk mounted at `/var/data` and set `DB_PATH=/var/data/referrals.sqlite3`. This keeps SQLite data across deploys.
6. Deploy and check logs for `Starting @your_bot_username`.

Do not run multiple replicas of this polling bot against the same token. Run one worker only.

## Commands and buttons

- `/start` — register user and show referral link
- `/stats` — show referral totals
- `/top` — leaderboard
- `/admin` — admin overview (allowlisted IDs only)
- `/export` — download CSV (allowlisted IDs only)

## Referral counting rules

A user is attributed when they open the bot with another user's referral deep link. The first valid referral is kept. A conversion is counted when Telegram reports that the referred user newly became a channel member, or when they tap **Check channel membership** and the bot verifies they are currently a member.

The referred person must start the bot before joining for the live join event to be attributed reliably. If they joined the channel before opening the referral link, the bot cannot reliably establish that the referral caused the join, so it does not count that as a successful referral automatically.

A person is counted once. Leaving and rejoining does not add another conversion. Users who join the channel but never start the bot cannot be attributed to a referral.

## Security and production notes

- Keep `.env` and the bot token secret.
- Set `ADMIN_IDS` to your own numeric Telegram ID, not your username.
- Back up the persistent SQLite file.
- For a high-volume bot, move from SQLite to PostgreSQL and add database migrations.
- Telegram membership checks can fail temporarily due to API/network issues; users can press the membership-check button again.
- This bot counts membership, not unique channel views or message reads.
