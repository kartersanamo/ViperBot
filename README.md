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
- **Embed editor** (`/embed`) — live **Components V2** preview (updates as you edit) with:
  - Title, description, author, footer, color presets, image/thumbnail, fields, timestamp
  - **Link buttons**, **gallery images**, and **V2 spoiler**
  - **Send Embed** (classic embed + link buttons) or **Send V2** (posts the preview card)
  - Send to another channel, or update a loaded bot message
- **Information hub** (`/send-message Information`) — staff posts a persistent Components V2 welcome panel with:
  - **How to Play** (Java join guide)
  - **Roles** (toggle notification roles from config)
  - **Rules** (reads `assets/rules.json`)
  - Link buttons (Website, Store, Crypto, …)
  - Preview + confirm before posting; optional target channel
- **Rules panel** (`/send-message Rules`) — loads `assets/rules.json`, live V2 preview, edit header/rules before posting
- **Server logs** — posts compact Management-style embeds to `LOGS_CHANNEL_ID` (`Category · Action`, inline Target/Channel fields, Event ID footer) for guild events, slash commands, gateway status, and WARNING+ internal bot logs

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add DISCORD_TOKEN and DISCORD_GUILD_ID
./run.sh
```

Enable these **Privileged Gateway Intents** in the Discord Developer Portal:
- **Message Content Intent** (chat helper + message logs)
- **Server Members Intent** (join/leave/role/nickname logs)

Optional: drop a logo at `assets/Logo.png` for embed thumbnails/footers.

## Config

- `.env` — `DISCORD_TOKEN` and `DISCORD_GUILD_ID` (slash commands sync to this guild only; previously registered global commands must be removed separately)
- `assets/config.json` — helper keywords/replies, channels, staff roles, presence, embed color, `LOGS_CHANNEL_ID`
- `assets/information.json` — Information panel copy, links, how-to guide, and role options (`role_id` required for each selectable role)
- `assets/rules.json` — Discord rules title/body/sections/footer used by `/send-message Rules` and the Information hub Rules button

Leave `HELPER_CHANNELS` empty to reply in all guild channels; otherwise list channel IDs.

Set `LOGS_CHANNEL_ID` to your staff logs channel ID (leave `null` to disable Discord event logging).

## Commands

- `/embed` — open the staff embed editor (optional `message_id` to load/edit)
- `/send-message` — staff-only; `Information` or `Rules` (`option`, optional `channel`)
- `/viper-reload` — reload a cog
- `/viper-sync` — re-sync slash commands
