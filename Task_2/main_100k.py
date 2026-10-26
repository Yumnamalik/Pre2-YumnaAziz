"""
main_100k.py - Entry point: discovery, then async Phase 1.

Run order for the whole project:
  1. python check_sources.py        (which of the 70 sources are alive?)
  2. python main_100k.py            (this file: discovery + async Phase 1)
  3. python phase2_browser_100k.py  (browser links, in RUN_LIMIT parts)
  4. python finish_fallback100.py   (ONLY at the very end)
  5. python check_100k.py           (audit: CSV parts vs Postgres)
"""
import asyncio

import discover_100k
import phase1_async


def main():
    discover_100k.discover_all()
    print("\nDiscovery done. Starting async Phase 1...\n")
    asyncio.run(phase1_async.main_async())


if __name__ == "__main__":
    main()
