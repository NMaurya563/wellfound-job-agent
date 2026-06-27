#!/bin/bash
# Set up a cron job to run the Wellfound agent every hour.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"
if [[ ! -x "$PYTHON_BIN" ]]; then
    PYTHON_BIN="$(command -v python3)"
fi
RUN_SCRIPT="$SCRIPT_DIR/run.sh"
LOG_DIR="$SCRIPT_DIR/logs"
CRON_LOG="$LOG_DIR/cron.log"
ENV_FILE="$SCRIPT_DIR/.env"

mkdir -p "$LOG_DIR"

# Load .env if present (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, etc.)
ENV_PREFIX=""
if [[ -f "$ENV_FILE" ]]; then
    ENV_PREFIX="set -a && source $ENV_FILE && set +a && "
fi

CRON_LINE="0 * * * * ${ENV_PREFIX}cd $SCRIPT_DIR && WELLFOUND_HEADLESS=1 $PYTHON_BIN main.py >> $CRON_LOG 2>&1"

echo "Wellfound Agent Scheduler Setup"
echo "================================"
echo ""
echo "This will add/update the following cron entry:"
echo "  $CRON_LINE"
echo ""
echo "The agent will run every hour (at :00 each hour)."
echo ""
echo "Notifications:"
echo "  • Telegram message after each run (set TELEGRAM_* in .env)"
echo "  • macOS banner when running on your Mac"
echo ""

read -p "Continue? (y/n) " -n 1 -r
echo ""

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 0
fi

EXISTING=$(crontab -l 2>/dev/null || true)

# Remove any previous Wellfound agent cron lines
FILTERED=$(echo "$EXISTING" | grep -vF "$RUN_SCRIPT" | grep -vF "main.py" | grep -v "Wellfound job automation" || true)

{
    echo "$FILTERED"
    echo ""
    echo "# Wellfound job automation agent — runs every hour"
    echo "$CRON_LINE"
} | crontab -

echo ""
echo "Cron job installed successfully!"
echo ""
echo "Setup Telegram: copy .env.example → .env, then run:"
echo "  python3 get_telegram_chat_id.py"
echo ""
echo "Useful commands:"
echo "  crontab -l          — view scheduled jobs"
echo "  crontab -e          — edit scheduled jobs"
echo "  tail -f $CRON_LOG   — watch cron output"
echo "  python3 main.py  — run manually (same as ./run.sh)"
