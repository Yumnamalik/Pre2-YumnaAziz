"""
storage100.py - One shared writer for BOTH storages of this project.

WHY TWO STORAGES (the trainer's requirement):
1. CSV, split into parts of CSV_PART_SIZE rows each (25,000 -> 4 files
   for 100,000 rows). Small files are easier to open, copy and upload
   than one giant file, and Excel can at least open one part.
2. Postgres, one table with ALL rows. A database is built for
   100,000+ rows: it counts, filters and searches instantly, and a
   UNIQUE url stops the same article being saved twice.

RESUME: load_done_urls() reads every URL already saved (CSV parts
and the database) so a stopped run never re-scrapes finished work.
If Postgres is not reachable, the program still runs on CSV only
and says so loudly - it never pretends the database saved anything.
"""
import csv
import os

from config100 import OUTPUT_DIR, CSV_FIELDS, CSV_PART_SIZE, DB_CONFIG

TABLE_SQL = """
CREATE TABLE IF NOT EXISTS articles (
    id SERIAL PRIMARY KEY,
    source TEXT,
    url TEXT UNIQUE,
    title TEXT,
    content TEXT,
    published_time TEXT,
    author TEXT
);
"""


def part_path(index):
    """index 1 -> output/articles_part1.csv, 2 -> part2, and so on."""
    return os.path.join(OUTPUT_DIR, f"articles_part{index}.csv")


def existing_parts():
    parts = []
    i = 1
    while os.path.exists(part_path(i)):
        parts.append(part_path(i))
        i += 1
    return parts


def count_logical_rows(path):
    """Logical CSV rows in one part file, counted with DictReader.

    v6 fix: article content contains real newlines inside quoted
    fields, so counting physical lines overcounts (v5 created
    articles_part3.csv early for exactly this reason). DictReader
    understands quoted newlines, so this count is the true row count.
    Counting never changes a file - it only reads it.
    """
    with open(path, newline="", encoding="utf-8") as f:
        return sum(1 for _ in csv.DictReader(f))


def count_rows_in_parts():
    total = 0
    for path in existing_parts():
        total += count_logical_rows(path)
    return total


class Store:
    def __init__(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        self.conn = self._connect_db()
        # Which part file are we currently appending to?
        self.part_index = max(1, len(existing_parts()))
        self.part_rows = 0
        if existing_parts():
            # v6: logical rows, not physical lines (see count_logical_rows).
            # Existing parts are never moved or rewritten here - this only
            # decides where FUTURE writes go, so the current part fills
            # up to a true 25,000 rows before rotating.
            self.part_rows = count_logical_rows(part_path(self.part_index))
        self._ensure_header()

    def _connect_db(self):
        """Returns a connection, or None (CSV-only mode) with a warning."""
        try:
            import psycopg2
            conn = psycopg2.connect(**DB_CONFIG)
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute(TABLE_SQL)
            print("Postgres: connected, table 'articles' is ready.")
            return conn
        except Exception as e:
            print(f"Postgres: NOT available ({type(e).__name__}: {str(e)[:120]}).")
            print("Continuing in CSV-only mode. Install/start Postgres and set "
                  "PGPASSWORD, then re-run to fill the database too.")
            return None

    def _ensure_header(self):
        path = part_path(self.part_index)
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            with open(path, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=CSV_FIELDS).writeheader()

    def load_done_urls(self):
        """Every URL already saved, from CSV parts and (if present) the DB."""
        done = set()
        for path in existing_parts():
            with open(path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    done.add(row.get("url", ""))
        if self.conn is not None:
            with self.conn.cursor() as cur:
                cur.execute("SELECT url FROM articles")
                done.update(r[0] for r in cur.fetchall())
        return done

    def db_count(self):
        if self.conn is None:
            return None
        with self.conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM articles")
            return cur.fetchone()[0]

    def write_batch(self, rows):
        """Save a batch of rows to the current CSV part (rotating at
        CSV_PART_SIZE) and to Postgres. Returns how many were new."""
        rows = [r for r in rows if r.get("url")]
        if not rows:
            return 0
        # ---- CSV parts ----
        for row in rows:
            if self.part_rows >= CSV_PART_SIZE:
                self.part_index += 1
                self.part_rows = 0
                self._ensure_header()
            with open(part_path(self.part_index), "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=CSV_FIELDS).writerow(row)
            self.part_rows += 1
        # ---- Postgres (same rows, duplicates ignored by UNIQUE url) ----
        if self.conn is not None:
            with self.conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO articles (source, url, title, content, "
                    "published_time, author) VALUES (%s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (url) DO NOTHING",
                    [(r["source"], r["url"], r["title"], r["content"],
                      r["published_time"], r["author"]) for r in rows])
        return len(rows)

    def csv_is_writable(self):
        """Windows locks a file open in Excel - check before long runs."""
        try:
            with open(part_path(self.part_index), "a", encoding="utf-8"):
                pass
            return True
        except PermissionError:
            return False

    def close(self):
        if self.conn is not None:
            self.conn.close()
