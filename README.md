# Task 01 — 10,000 Article Scraping

## Overview
This project was completed as Task 01 during my AI/ML pre-internship. It contains the Python scripts and supporting configuration used for a web-scraping workflow intended to collect 10,000 articles.

## Contents
- Python scripts for scraping, discovery, browser checks, processing, and fallback steps
- `requirements.txt` for Python dependencies
- `output/articles_10000_FINAL.csv.csv` — the final collected dataset supplied with the task

## Setup
1. Install Python 3.
2. Create and activate a virtual environment (recommended).
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Review the script configuration before running any scraper.

## Notes
- Respect each website's terms of service, robots.txt, rate limits, and applicable laws.
- The browser profile/session directory is intentionally excluded because it can contain private browser state, cookies, and account information.
- This repository includes the final CSV because it is a core deliverable of the task. Confirm the internship company's data-sharing rules before making the repository public.
- The final CSV is around 30 MB, so GitHub's web upload page may reject it. Use GitHub Desktop or Git from the command line to push the repository, or ask me for upload steps.
