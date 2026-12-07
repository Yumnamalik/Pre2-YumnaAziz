# make_scrap_sample.py -- v1
# Makes a 100-row sample of the raw scraped data for the GitHub upload.
# Run from the project root (F:\AI-ML\news_pipeline_prd) with:
#     py -3.14 make_scrap_sample.py
# It reads Scraper_Data\scrapped_data.csv and writes the first 100 rows to
# the staging folder: ..\NewsFlow-Pipeline\Scraper_Data\scrapped_data_SAMPLE_100rows.csv
# (the staging folder must already be named NewsFlow-Pipeline).

import os

import pandas as pd

SRC = r"F:\AI-ML\news_pipeline_prd\Scraper_Data\scrapped_data.csv"
DST_DIR = r"F:\AI-ML\NewsFlow-Pipeline\Scraper_Data"
DST = os.path.join(DST_DIR, "scrapped_data_SAMPLE_100rows.csv")

df = pd.read_csv(SRC, nrows=100)
os.makedirs(DST_DIR, exist_ok=True)
df.to_csv(DST, index=False)
print(f"Saved {len(df)} rows -> {DST}")
