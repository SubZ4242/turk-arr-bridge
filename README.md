# 🇹🇷 Türk ARR Bridge

**A Torznab proxy that automatically translates international series titles into Turkish originals — so Sonarr & Radarr can actually find Turkish torrents.**

[![Docker](https://img.shields.io/badge/Docker-ready-blue?logo=docker)](https://www.docker.com/)
[![Python](https://img.shields.io/badge/Python-3.12-green?logo=python)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Optimized for TürkTorrent](https://img.shields.io/badge/Optimized%20for-TürkTorrent-red)](https://turktorrent.us)

---

## The Problem

Sonarr and Radarr only know Turkish series by their **international title** (as registered on TheTVDB). Turkish torrent indexers — especially **TurkTorrent.us** — list those same series exclusively under the **Turkish original title**.

| Sonarr searches for | TürkTorrent only knows |
|---|---|
| `Deeply` | `İlk ve Son` |
| `Persona` | `Şahsiyet` |
| `Innocent` | `Masum` |
| `Resurrection: Ertuğrul` | `Diriliş: Ertuğrul` |
| `The Pit` | `Çukur` |
| `Family Secrets` | `Yargı` |

**Without this bridge:** 0 results for almost every Turkish series or movie.

---

## The Solution

```
┌──────────┐     ┌──────────────────────┐     ┌─────────┐     ┌──────────────┐
│  Sonarr  │────▶│  Türk ARR Bridge     │────▶│ Jackett │────▶│ TürkTorrent  │
│  Radarr  │     │  Port 9696           │     │         │     │  (or other)  │
└──────────┘     └──────────────────────┘     └─────────┘     └──────────────┘
                  Receives: "Deeply"
                  → expands to:
                    "Deeply"
                    "Ilk Ve Son"      ← ASCII variant
                    "İlk ve Son"      ← Turkish original
```

The bridge:
1. **Intercepts** all Torznab search requests from Sonarr/Radarr
2. **Looks up** the Turkish original title via Sonarr/Radarr API → TVDB
3. **Searches** with all title variants including ASCII transliterations
4. **Learns** new mappings automatically and stores them persistently
5. **BoxSet fallback:** if no season pack is found → searches for complete series BoxSets and sends them directly to qBittorrent
6. **Returns** all merged results as standard Torznab XML

---

## Features

- 🔍 **Automatic title translation** — International ↔ Turkish (via TVDB)
- 🧠 **Self-learning** — learns new titles from TVDB lookups and persists them
- 📦 **BoxSet fallback** — auto-downloads complete series BoxSets via qBittorrent when no season pack exists
- 🔄 **Version-robust qBittorrent WebAPI** — supports legacy responses as well as qBittorrent 5.2+ (`204` responses and port-specific session cookies)
- 🩺 **Sonarr/Radarr indexer self-healing** — safely clears persistent ARR backoff after Jackett/tracker recovery
- 🤖 **Automatic TürkTorrent re-login** — Cloudflare Turnstile is solved by FlareSolverr (≥ 3.5); no manual captcha needed
- 📱 **Tailscale-safe Telegram fallback** — if the automatic login fails, one pinned message with LAN/external links starts a new attempt
- 🎬 **Quality prioritization** — 2160p > 1080p > 720p > SD, H.265 bonus
- ✏️ **Title rewrite** — rewrites torrent titles in XML so Radarr/Sonarr can match Turkish titles
- 📨 **Telegram notifications** — for automatic BoxSet downloads
- 🌐 **Web GUI** — Dashboard, Config, Search tester, Mappings, Logs — with 🇩🇪 🇺🇸 🇹🇷 language switcher
- 💾 **Backup & Restore** — secret-free backup by default; full backup only after re-entering the GUI password
- 🔒 **GUI Auth** — hashed password, random per-install session key, login rate limiting, secrets masked in the GUI
- 🎵 **Header music** — optional background music in the GUI
- 🐳 **Docker-ready** — runs as a container on any NAS or server
- 🇹🇷 **Optimized for TürkTorrent** — built and tested against [turktorrent.us](https://turktorrent.us)

---

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/SubZ4242/turk-arr-bridge.git
cd turk-arr-bridge
```

### 2. Create your configuration

```bash
cp .env.example .env
nano .env   # fill in your URLs and API keys
```

### 3. Start the bridge

```bash
chmod +x deploy.sh
./deploy.sh
```

Or manually (prefix with `sudo` on TrueNAS):
```bash
sudo docker compose up -d --build
```

> 💡 **TrueNAS users:** Always use `sudo docker ...` — the `truenas_admin` user does not have direct Docker socket access.

### Portainer Stack (TrueNAS / NAS)

> ⚠️ Portainer does **not** support `env_file` or `build:` in stacks deployed from a Git URL.  
> You must first build the image directly on the NAS via SSH, then deploy via Portainer.

**Step 1 – build the image on your NAS via SSH:**
```bash
# On TrueNAS and most NAS systems, prefix docker commands with sudo
ssh truenas_admin@your-nas-ip
git clone https://github.com/SubZ4242/turk-arr-bridge.git
cd turk-arr-bridge
sudo docker build -t turk-arr-bridge:latest .
```

**Step 2 – paste this into Portainer → Stacks → Add Stack → Web editor:**

```yaml
version: "3.8"
services:
  turk-arr-bridge:
    image: turk-arr-bridge:latest
    container_name: turk-arr-bridge
    restart: unless-stopped
    ports:
      - "9696:9696"
    environment:
      SONARR_URL: "http://YOUR-NAS:8989"
      SONARR_API_KEY: "your_sonarr_api_key"
      RADARR_URL: "http://YOUR-NAS:7878"
      RADARR_API_KEY: "your_radarr_api_key"
      JACKETT_URL: "http://YOUR-NAS:9117"
      JACKETT_API_KEY: "your_jackett_api_key"
      UPSTREAM_TORZNAB_URL: "http://YOUR-NAS:9117/api/v2.0/indexers/YOUR_INDEXER/results/torznab/"
      QBIT_URL: "http://YOUR-NAS:8080"
      QBIT_USER: "admin"
      QBIT_PASS: "your_password"
      TELEGRAM_BOT_TOKEN: ""
      TELEGRAM_CHAT_ID: ""
      BRIDGE_PORT: "9696"
      CACHE_TTL_SECONDS: "300"
      LOG_LEVEL: "INFO"
    volumes:
      - /your/config/path:/config
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9696/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
```



In Sonarr/Radarr → Settings → Indexers → edit your Torznab indexer:

| Setting | Before | After |
|---|---|---|
| URL | `http://your-nas:9117/api/v2.0/indexers/.../torznab/` | `http://your-nas:9696/torznab` |
| API Key | Jackett API key | **Bridge API key** (see below) |

The Torznab API of the bridge only answers requests that carry the bridge's own API key
(`apikey=` parameter or `X-Api-Key` header). On first start the bridge generates a random key
and stores it as `bridge_api_key` in `/config/bridge_config.json`; you can also set it via
`BRIDGE_API_KEY`. Requests without a valid key get `401 Invalid API Key`. `/mappings` and
`/test/...` are protected the same way (or by a logged-in GUI session).

---

## Configuration

All settings can be configured via:
- **`.env` file** (at startup)
- **Environment variables** (Docker / Portainer)
- **Web GUI** at `http://your-host:9696/gui` (at runtime, saved to `/config/bridge_config.json`)

| Variable | Description | Example |
|---|---|---|
| `SONARR_URL` | Sonarr address | `http://nas:8989` |
| `SONARR_API_KEY` | Sonarr API key | |
| `RADARR_URL` | Radarr address | `http://nas:7878` |
| `RADARR_API_KEY` | Radarr API key | |
| `JACKETT_URL` | Jackett address | `http://nas:9117` |
| `JACKETT_API_KEY` | Jackett API key | |
| `UPSTREAM_TORZNAB_URL` | Full Torznab URL of your indexer | |
| `BRIDGE_API_KEY` | API key Sonarr/Radarr must send to the bridge (auto-generated if empty) | |
| `QBIT_URL` | qBittorrent address | `http://nas:8080` |
| `QBIT_USER` | qBittorrent username | |
| `QBIT_PASS` | qBittorrent password | |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token (optional) | |
| `TELEGRAM_CHAT_ID` | Telegram group/channel ID (optional) | |
| `BRIDGE_PORT` | Bridge port | `9696` |
| `CACHE_TTL_SECONDS` | Cache duration in seconds | `300` |
| `LOG_LEVEL` | Log verbosity | `INFO` |
| `ARR_INDEXER_AUTO_HEAL` | Re-test this bridge's ARR indexers after verified tracker recovery | `true` |
| `ARR_INDEXER_HEAL_INTERVAL_MINUTES` | Self-healing check interval (minimum 5 minutes) | `15` |
| `BRIDGE_EXTERNAL_URL` | Optional URL reachable externally; when set, Telegram sends both automatic LAN and external links | `https://nas.example.ts.net` |
| `TAB_SECRET_KEY` | Optional key for signing GUI sessions (≥ 16 chars, e.g. `openssl rand -hex 32`). If unset, a random key is created once and stored in `/config/.gui_secret_key` | |
| `TAB_COOKIE_SECURE` | Set to `true` if the GUI is only served via HTTPS (reverse proxy) | `false` |

---

## Security

- **Never expose port 9696 directly to the internet** (no router port forward). Use your LAN, Tailscale/WireGuard or a reverse proxy with its own authentication.
- Versions before December 2026 fell back to a session key that was published in this repository whenever `TAB_SECRET_KEY` was unset. Anyone reaching the port could forge a GUI login and read all API keys and passwords. **Update, and if the port was ever reachable from outside, rotate your Sonarr/Radarr/Jackett API keys, qBittorrent and TürkTorrent passwords and the Telegram bot token.**
- The leaked default key is rejected even if it is still set as `TAB_SECRET_KEY`. Existing GUI logins become invalid once after the update – just sign in again.
- The GUI never receives API keys, passwords, the bot token or tracker cookies in clear text (they are shown as `••••••••`; leaving the placeholder unchanged keeps the stored value).
- A plain-text GUI password from older versions is converted to a hash automatically on start.
- Mount `/config` as a volume – it contains `bridge_config.json` and `.gui_secret_key`.

---

## Endpoints

| Endpoint | Description |
|---|---|
| `http://host:9696/torznab` | Torznab proxy (for Sonarr/Radarr) |
| `http://host:9696/gui` | Web GUI |
| `http://host:9696/health` | Health check |
| `http://host:9696/mappings` | All title mappings as JSON |

---

## Web GUI

The bridge ships with a full web interface at `http://your-host:9696/gui`:

- 🏠 **Dashboard** — connection status, statistics
- 🛠️ **Connections** — configure and test Sonarr, Radarr, Jackett, qBittorrent
- 🏛️ **Tuning** — BoxSet strategy and quality settings
- ⚙️ **System** — GUI auth (Basic Auth), Backup & Restore (JSON export/import)
- 📨 **Telegram** — notification settings
- 🔍 **Search tester** — see how a title gets resolved and what results are found
- 📖 **Title Mappings** — browse all known translations
- 🧠 **Learned** — manage auto-learned mappings
- 📋 **Logs** — live log stream
- 🇩🇪 🇺🇸 🇹🇷 **Language switcher** — German, English, Turkish UI

---

## BoxSet Fallback

When Sonarr finds no results for a season, the bridge automatically searches for **complete series BoxSets** (e.g. titles containing "Tüm Sezon", "Komple", "Bütün Bölümler", "S01-S05", "Complete Series"). These are sent directly to qBittorrent — Sonarr receives normal season-pack results if any were found.

**Selection strategy** (configurable in the GUI):
- 🎬 **Quality** (default): 2160p > 1080p > 720p > SD, H.265 bonus
- 🌱 **Seeders**: most seeders first for faster downloads

---

## TürkTorrent Setup

This bridge is specifically optimized for **[TürkTorrent](https://turktorrent.us)** — the largest Turkish torrent tracker. Add TürkTorrent to Jackett, then use the Jackett Torznab URL as your `UPSTREAM_TORZNAB_URL`. The bridge handles all title mismatches automatically.

### Automatic cookie renewal (Cloudflare Turnstile)

TürkTorrent's login form now uses **Cloudflare Turnstile** instead of hCaptcha. Turnstile tokens are bound to the tracker's domain, so they cannot be solved on a page served by the bridge (older versions showed *"hCaptcha could not initialize due to config issue"*). Instead the bridge lets **FlareSolverr ≥ 3.5** solve Turnstile inside its own browser and logs in automatically:

1. Enter TürkTorrent username/password, the FlareSolverr URL and the Jackett admin password in the GUI.
2. Enable *automatic cookie renewal*. When the session expires (or Jackett reports a login error), the bridge logs in by itself and pushes the new cookie into Jackett. Automatic attempts are limited to one every two hours.
3. Only if that fails you get a single pinned Telegram message; its link starts exactly one new attempt and the page shows the result.

If TürkTorrent ever switches back to hCaptcha, the manual Telegram captcha page is still used for that case.

---

## Built-in Title Mappings

The bridge includes a predefined mapping database for popular Turkish series including:

`Diriliş: Ertuğrul`, `Çukur`, `Yargı`, `Masum`, `Şahsiyet`, `Fatih Harbiye`, `Ezel`, `Kurtlar Vadisi`, `İçerde`, `Söz`, `Sen Çal Kapımı`, `Kuruluş: Osman` and many more.

New titles are learned automatically via TVDB lookups.

---

## Requirements

- Docker + Docker Compose
- Sonarr v3+ / Radarr v3+
- Jackett (with a Turkish indexer, e.g. TürkTorrent)
- qBittorrent (optional, for BoxSet auto-download)

The qBittorrent integration keeps the complete cookie session returned by the
WebAPI and verifies it through an authenticated API call. It deliberately does
not depend on a fixed cookie name or on the legacy `Ok.` login response, so
qBittorrent upgrades can change those implementation details without breaking
the bridge.

---

## License

MIT License — see [LICENSE](LICENSE)

---

*Built for the Turkish home cinema setup. Contributions welcome!* 🇹🇷

---
