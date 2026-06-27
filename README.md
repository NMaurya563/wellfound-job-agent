# Wellfound Job Agent

A local automation agent that finds recent jobs on [Wellfound](https://wellfound.com), scores them against your resume using a **local LLM** (Ollama + Llama 3.1), and applies to good matches — all running on your Mac. No cloud AI API keys required.

## What it does

On each run, the agent:

1. **Finds** recent job listings for India and Remote (sorted by **Most recent** in the Wellfound UI)
2. **Filters** to technical roles only (software, AI/ML, backend, etc.)
3. **Scores** each job against your resume with Ollama (0–10 fit score)
4. **Applies** to jobs that meet the threshold via your saved Wellfound profile
5. **Notifies** you via Telegram (optional) and macOS notifications
6. **Remembers** applied jobs so it never applies twice

```text
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────┐
│   scrape    │ ──▶ │    match     │ ──▶ │    apply    │ ──▶ │  notify  │
│ (Playwright)│     │   (Ollama)   │     │ (Playwright)│     │(Telegram)│
└─────────────┘     └──────────────┘     └─────────────┘     └──────────┘
                           ▲
                     resume.txt
```

## Project structure

```text
wellfound-agent/
├── src/wellfound_agent/       # Application package
│   ├── cli.py                 # CLI entry (run, scrape, match, apply)
│   ├── pipeline.py            # Full scrape → match → apply flow
│   ├── config.py              # Settings and paths
│   ├── browser/               # Playwright + Chrome session
│   ├── scrape/                # Wellfound job scraping
│   ├── match/                 # Title filter + Ollama scoring
│   ├── apply/                 # Auto-submit applications
│   ├── notify/                # Telegram + macOS alerts
│   └── storage/               # Resume, applied jobs, eligibility
├── scripts/
│   ├── run.sh                 # Run the agent
│   ├── setup_scheduler.sh     # Install hourly cron job
│   └── get_telegram_chat_id.py
├── data/                      # Runtime JSON (gitignored)
├── logs/                      # Run logs (gitignored)
├── resume.txt                 # Your resume (plain text)
├── pyproject.toml
└── requirements.txt
```

## Requirements

- **macOS** (browser automation uses system Chrome)
- **Python 3.10+**
- **Google Chrome** — Wellfound blocks Playwright’s bundled Chromium
  ```bash
  brew install --cask google-chrome
  ```
- **Ollama** — local LLM server
  ```bash
  brew install ollama
  brew services start ollama
  ollama pull llama3.1
  ```
- A **Wellfound account** (log in once; session saved in `.wellfound_browser/`)

## Quick start

### 1. Install dependencies

```bash
cd wellfound-agent
pip install -r requirements.txt
# optional: pip install -e .
playwright install chromium   # optional fallback; Chrome is preferred
```

### 2. Configure

- Put your resume in **`resume.txt`**
- Edit applicant details in **`src/wellfound_agent/config.py`**
- Copy **`.env.example`** → **`.env`** for Telegram (optional)

### 3. First run (interactive — required once)

Opens Chrome for Wellfound login and CAPTCHA if needed.

```bash
./run.sh
# or: python -m wellfound_agent run   (from project root with PYTHONPATH=src)
```

When the browser opens, log in, complete any verification, then press **Enter** in the terminal.

### 4. Run again anytime

```bash
./run.sh
```

## Usage

### Commands

| Command | Description |
|---------|-------------|
| `./run.sh` | Full pipeline (default) |
| `./run.sh scrape` | Scrape jobs only → `data/scraped_jobs.json` |
| `./run.sh match` | Score scraped jobs against resume |
| `./run.sh apply` | Match + apply |

Equivalent:

```bash
PYTHONPATH=src python3 -m wellfound_agent run
```

### Schedule hourly runs

Apply early when new jobs are posted:

```bash
./scripts/setup_scheduler.sh
```

Useful commands:

```bash
crontab -l
tail -f logs/cron.log
WELLFOUND_HEADLESS=1 ./run.sh    # test headless mode
```

> Complete one interactive `./run.sh` first so your Wellfound login is saved before enabling cron.

### Telegram setup

```bash
cp .env.example .env
python3 scripts/get_telegram_chat_id.py
```

## Configuration

Settings in **`src/wellfound_agent/config.py`**:

| Setting | Default | Description |
|---------|---------|-------------|
| `SEARCH_LOCATIONS` | `India`, `Remote` | Locations in the Wellfound UI |
| `SORT_ORDER` | `Most recent` | Sort dropdown on the jobs page |
| `MAX_JOB_AGE_DAYS` | `2` | Only jobs posted within N days |
| `MATCH_THRESHOLD` | `5` | Minimum Ollama score (0–10) to apply |
| `OLLAMA_MODEL` | `llama3.1` | Local model name |
| `MAX_JOBS_PER_LOCATION` | `25` | Cap listings per location |

Environment variables (`.env`):

| Variable | Description |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Bot token from [@BotFather](https://t.me/BotFather) |
| `TELEGRAM_CHAT_ID` | Your Telegram chat ID |
| `WELLFOUND_HEADLESS` | `1` for headless browser (cron, after first login) |
| `WELLFOUND_USE_CHROME` | `0` to use Playwright Chromium (not recommended) |

## How local LLM matching works

The [Ollama Python library](https://github.com/ollama/ollama-python) calls Ollama at `http://localhost:11434`. For each technical job, the agent sends your resume and job description to **Llama 3.1** and expects:

```json
{"score": 7, "reason": "Strong Python and RAG experience match."}
```

Jobs at or above `MATCH_THRESHOLD` are passed to the applier.

## Troubleshooting

### Scraper finds 0 jobs

1. Ensure **Google Chrome** is installed
2. Run interactively and complete any CAPTCHA
3. Reset browser session:
   ```bash
   rm -rf .wellfound_browser
   ./run.sh scrape
   ```

### Ollama errors

```bash
brew services start ollama
ollama pull llama3.1
```

### Cron runs but nothing happens

- Log in once interactively before enabling cron
- Check `logs/cron.log`
- On macOS, cron may need Full Disk Access for Terminal

## Important notes

- **Use responsibly.** Automating applications may violate Wellfound’s terms of service.
- **Review matches.** Adjust `MATCH_THRESHOLD` or run `./run.sh match` to inspect scores before applying.
- **Data stays local.** Resume, browser session, and job history live on your machine.

## License

Personal project — use and modify as you like.
