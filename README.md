# Cricket Schedule Monitor

This project is a  Python scraping system for a CREX-like cricket source. 

Uses only the Python standard library.

## Run

python -m cricket_monitor.cli scrape-schedule --data-dir data
python -m cricket_monitor.cli scrape-match --data-dir data "https://crex.com/cricket-live-score/lsg-vs-rcb-50th-match-indian-premier-league-2026-match-updates-118V"
python -m cricket_monitor.cli monitor --data-dir data --schedule-interval 600 --live-interval 30

