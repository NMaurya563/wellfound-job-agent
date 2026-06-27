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
│  scraper    │ ──▶ │ job_filter + │ ──▶ │   applier   │ ──▶ │ notifier │
│ (Playwright)│     │ job_matcher  │     │ (Playwright)│     │(Telegram)│
└─────────────┘     │  (Ollama)    │     └─────────────┘     └──────────┘
                    └──────────────┘
                           ▲
                     resume.txt
```

## Requirements

- **macOS** (tested on Mac; browser automation uses system Chrome)
- **Python 3.10+**
- **Google Chrome** — Wellfound blocks Playwright’s bundled Chromium; real Chrome is required
  ```bash
  brew install --cask google-chrome
  ```
- **Ollama** — local LLM server
  ```bash
  brew install ollama
  brew services start ollama
  ollama pull llama3.1
  ```
- A **Wellfound account** (you log in once; the session is saved)

## Quick start

### 1. Clone and install dependencies

```bash
cd wellfound-agent
pip install -r requirements.txt
playwright install chromium   # optional fallback; Chrome is preferred
```

### 2. Add your resume and details

- Put your resume text in **`resume.txt`**
- Edit **`config.py`** with your name, email, and phone

### 3. First run (interactive — required once)

The first run opens Chrome so you can log in to Wellfound and pass any CAPTCHA. Your session is saved in `.wellfound_browser/` for future runs.

```bash
python3 main.py
```

When the browser opens:

1. Log in to Wellfound if prompted
2. Complete any verification/CAPTCHA if shown
3. Press **Enter** in the terminal when the jobs page is visible

### 4. Run again anytime

```bash
python3 main.py
# or
./run.sh
```

---

## Configuration

All main settings live in **`config.py`**:

| Setting | Default | Description |
|---------|---------|-------------|
| `SEARCH_LOCATIONS` | `India`, `Remote` | Locations to search in the Wellfound UI |
| `SORT_ORDER` | `Most recent` | Sort dropdown on the jobs page |
| `MAX_JOB_AGE_DAYS` | `2` | Only consider jobs posted within this many days |
| `MATCH_THRESHOLD` | `5` | Minimum Ollama score (0–10) to apply |
| `OLLAMA_MODEL` | `llama3.1` | Local model name |
| `MAX_JOBS_PER_LOCATION` | `25` | Cap listings scraped per location |

### Environment variables (optional)

Create a `.env` file (copy from `.env.example`):

| Variable | Description |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Bot token from [@BotFather](https://t.me/BotFather) |
| `TELEGRAM_CHAT_ID` | Your Telegram chat ID |
| `WELLFOUND_HEADLESS` | Set to `1` for headless browser (cron mode, after first login) |
| `WELLFOUND_USE_CHROME` | Set to `0` to use Playwright Chromium (not recommended) |

### Telegram setup (optional)

```bash
cp .env.example .env
# 1. Create a bot via @BotFather on Telegram and copy the token into .env
# 2. Open your bot in Telegram and send /start
# 3. Get your chat ID:
python3 get_telegram_chat_id.py
# 4. Add TELEGRAM_CHAT_ID to .env
```

---

## Usage

### Full pipeline (recommended)

```bash
python3 main.py
```

Runs scrape → match → apply in one go. Logs are written to `logs/run_YYYYMMDD_HHMMSS.log`.

### Individual steps

```bash
python3 scraper.py        # Scrape jobs only → scraped_jobs.json
python3 job_matcher.py    # Score scraped jobs against resume
python3 applier.py        # Apply to matched jobs (runs matcher first)
```

### Schedule automatic runs

Install an hourly cron job (runs headless using your saved browser session):

```bash
./setup_scheduler.sh
```

Useful commands:

```bash
crontab -l                      # View scheduled jobs
tail -f logs/cron.log           # Watch cron output
WELLFOUND_HEADLESS=1 python3 main.py   # Test headless mode manually
```

> **Note:** Complete one interactive `python3 main.py` run first so your Wellfound login is saved before enabling cron.

---

## How local LLM matching works

The agent uses the [Ollama Python library](https://github.com/ollama/ollama-python) to talk to Ollama on `http://localhost:11434`. For each technical job, it sends your resume and the job description to **Llama 3.1** and asks for a JSON response:

```json
{"score": 7, "reason": "Strong Python and RAG experience match."}
```

Jobs scoring at or above `MATCH_THRESHOLD` are passed to the applier. If Ollama is not running, those jobs get a score of 0 and are skipped.

---

## Project structure

| File | Purpose |
|------|---------|
| `main.py` | Orchestrates the full pipeline |
| `scraper.py` | Scrapes Wellfound via Playwright + Chrome |
| `job_filter.py` | Regex filter for technical job titles |
| `job_matcher.py` | Ollama resume matching |
| `applier.py` | Submits Wellfound applications |
| `notifier.py` | Telegram and macOS notifications |
| `utils.py` | Browser session, dedup, job age filtering |
| `config.py` | Shared settings |
| `resume.txt` | Your resume (plain text) |
| `applied_jobs.json` | Jobs already applied to (auto-managed) |
| `scraped_jobs.json` | Latest scrape results (auto-managed) |
| `setup_scheduler.sh` | Installs hourly cron job |
| `get_telegram_chat_id.py` | Helper for Telegram setup |

---

## Troubleshooting

### Scraper finds 0 jobs

Wellfound uses **DataDome** bot protection. Common fixes:

1. Ensure **Google Chrome** is installed (not just Playwright Chromium)
2. Run interactively (not headless) and complete any CAPTCHA
3. Reset a bad browser session:
   ```bash
   rm -rf .wellfound_browser
   python3 scraper.py
   ```

### Ollama errors

```bash
brew services start ollama
ollama list          # confirm llama3.1 is installed
ollama pull llama3.1
```

### Cron runs but nothing happens

- Log in once interactively before enabling cron
- Check `logs/cron.log` for errors
- On macOS, cron may need Full Disk Access for Terminal if browser launch fails

### Applications not submitting

Some listings are **external apply only** (redirect to company site) — the agent skips these. Others may need fields the agent cannot fill (e.g. custom questions or resume upload). Check the terminal output and `applied_jobs.json` for what succeeded.

---

## Important notes

- **Use responsibly.** Automating job applications may violate Wellfound’s terms of service. This tool is for personal use at your own risk.
- **Review matches.** The LLM is a helper, not a guarantee — scores can be wrong. Adjust `MATCH_THRESHOLD` or run `job_matcher.py` alone to inspect scores before applying.
- **Your data stays local.** Resume, browser session, and applied-job history are stored only on your machine. Only Telegram notifications (if configured) leave your Mac.

---

## License

Personal project — use and modify as you like.
