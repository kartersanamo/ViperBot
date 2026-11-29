# Viper Discord Bot

Small Discord utility bot for Viper MC, patterned after Minecadia Utilities.

## What it does

- **Chat helper** — auto-replies in configured channels when players mention keywords:
  - `ip` → `play.vipermc.com`
  - `website` → https://vipermc.com
  - `store` → https://vipermc.com/store (with pre-release note)
  - `crypto` → https://vipermc.com/crypto (with pre-release note)
- Replies use Discord **Components V2** (`LayoutView` + accent container, logo thumbnail, link button)
- Staff roles are ignored (same pattern as Minecadia Utilities)
- 180s per-member cooldown on helper replies
- **Embed editor** (`/embed`) — live preview editor with:
  - Title, description, author, footer, color presets, image/thumbnail, fields, timestamp
  - **Link buttons**, **gallery images**, and **V2 spoiler**
  - **Send Embed** (classic embed + link buttons) or **Send V2** (Components V2 card with container, section/thumbnail, separators, media gallery, links)
  - Send to another channel, or update a loaded bot message

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add DISCORD_TOKEN (and optional DISCORD_GUILD_ID)
./run.sh
```

Enable the **Message Content Intent** for the bot in the Discord Developer Portal (required for chat helper).

Optional: drop a logo at `assets/Logo.png` for embed thumbnails/footers.

## Config

- `.env` — `DISCORD_TOKEN`, optional `DISCORD_GUILD_ID`
- `assets/config.json` — helper keywords/replies, channels, staff roles, presence, embed color

Leave `HELPER_CHANNELS` empty to reply in all guild channels; otherwise list channel IDs.

## Commands

- `/embed` — open the staff embed editor (optional `message_id` to load/edit)
- `/viper-reload` — reload a cog
- `/viper-sync` — re-sync slash commands
