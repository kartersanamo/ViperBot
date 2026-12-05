# Viper Discord Bot

Discord utility + support-ticket bot for Viper MC.

## What it does

- **Chat helper** - auto-replies in configured channels when players mention keywords:
  - `ip` → `play.vipermc.com`
  - `website` → https://vipermc.com
  - `store` → https://vipermc.com/store
  - `crypto` → https://vipermc.com/crypto
- **Embed editor** (`/embed`) - live Components V2 preview and send/edit helpers
- **Information / Tickets panels** (`/send-message`) - Information hub (How to Play, Sync, Rules, Roles) and ticket Open panel
- **Server logs** - management-style embeds to `LOGS_CHANNEL_ID`
- **Tickets**:
  - Components V2 panel with Open buttons - General / HCF / KitMap / Store
  - Intake questions modal, close + transcript, add/remove/rename/move/private
  - Blacklist, ticket logs browser, active tickets, oldest, ticket counts
  - Live `tickets.json` editor (`/manage-tickets`), including Tickets panel + open-ticket message copy

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill DISCORD_TOKEN, DISCORD_GUILD_ID, DB_*
mysql -u ... -p discord_bot < assets/sql/tickets_schema.sql
./run.sh
```

Ticket data uses **Viper-prefixed tables** in MySQL (`viper_tickets`, `viper_blacklists`, `viper_staff_statistics`).

Enable these **Privileged Gateway Intents** in the Discord Developer Portal:

- **Message Content Intent**
- **Server Members Intent**

## Config

- `.env` - `DISCORD_TOKEN`, `DISCORD_GUILD_ID`, MySQL `DB_*`, `SYNC_AUTH` (+ optional `SYNC_API_BASE`), paste host overrides
- `assets/config.json` - branding, staff/admin role **names**, helper replies, and ticket snowflakes:
  - `ROLE_IDS.STAFF_TEAM_ROLE_ID` (required for ticket channels)
  - `ROLE_IDS.ADMINISTRATOR_PERMS_ROLE_ID` (manage-tickets edits)
  - `ROLE_IDS.VERIFIED_ROLE_ID` (sync verified role; also used by tickets when set)
  - `CHANNEL_IDS.*` ticket log / private / management categories
  - `TICKET_CATEGORIES`, `ROLE_HIERARCHY`, `TICKET_ADMIN_ROLE_IDS`
- `assets/tickets.json` - ticket panels/types (Category / Ticket Logs / Roles / Pings / Questions) plus `messages` (panel + open-ticket copy and linked `#Tickets` message ids)
- `assets/information.json` / `assets/rules.json` - information hub (panel, how-to-play, sync copy, linked message ids) + rules sections
- `assets/banners/allowed.png` / `assets/banners/disallowed.png` - rules section banners
- `assets/banners/information.jpg` - information hub banner (same message as the Welcome card)
- `assets/banners/tickets.jpg` - ticket panel banner (same message as the Open-button card)
- `assets/banners/sync.jpg` - sync panel banner (same message as the Components V2 Account Verification card)

Fill Discord category/role/channel IDs in `config.json` and each type in `tickets.json` (or use `/manage-tickets`) before going live.

## Ticket commands

| Command | Purpose |
|---------|---------|
| `/close` | Close ticket + upload transcript |
| `/add` `/remove` | Manage ticket members |
| `/rename` `/move` | Channel lifecycle |
| `/private` `/management` | Elevate privacy / category |
| `/blacklist` `/blacklist-list` | Ticket blacklist |
| `/ticket-logs` `/active-tickets` | Browse tickets |
| `/oldest` `/ticket-count` | Ops helpers |
| `/manage-tickets` | Edit `tickets.json` (types + **Edit Messages** for panel / open-ticket copy) |
| `/clearstaletickets` | Soft-close missing channels |

## Other commands

- `/embed` - staff embed editor
- `/send-message` - Information or Tickets panels
- `/edit-information` - edit the Information hub (or How to Play / Sync / Rules); saves live
- `/viper-reload` - reload a cog
- `/viper-sync` - re-sync slash commands

### Account sync

Players open sync from the Information hub (**Sync Account** next to How to Play). The button replies with the Components V2 layout (full-width banner above the card) plus Sync / Unsync. Players:

1. Join `play.vipermc.com` and run `/sync`
2. Click **Sync Account** and enter the code
3. Bot reads `rank` from the API (e.g. `Highroller`), finds the Discord role with that **exact name** (case-insensitive), assigns it, and sets the IGN nickname when possible

Requires `SYNC_AUTH` in `.env`. Optional `SYNC_API_BASE` overrides the default sync HTTP API host. Discord must have a role matching each possible API rank name.
