"""Turn a downloaded public ticket dataset into a clean CSV for the Upload CSV page.

Dataset: "customer-support-tickets" by Tobi-Bueck on Hugging Face (license CC BY-NC 4.0, non-commercial).
Download the file  dataset-tickets-multi-lang-4-20k.csv  from its "Files and versions" tab
and put it in the data folder. Then click Run on this file.

What it does:
  1. keeps only English tickets (our model was trained on English)
  2. joins subject + body into one "text" column (our model reads one text)
  3. keeps the dataset's own labels (queue, type, priority) so you can compare later
  4. takes a random sample of 2,000 tickets and saves data/external_test.csv
"""
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"
SOURCE = DATA_DIR / "dataset-tickets-multi-lang-4-20k.csv"
OUTPUT = DATA_DIR / "external_test.csv"
SAMPLE_SIZE = 2000

if not SOURCE.exists():
    raise SystemExit(f"Put the downloaded file here first: {SOURCE}")

df = pd.read_csv(SOURCE)
print("Rows in the download:", len(df))
print("Languages:", df["language"].value_counts().to_dict())

english = df[df["language"] == "en"].copy()
english["text"] = (english["subject"].fillna("") + ". " + english["body"].fillna("")).str.strip(". ")
english = english[english["text"].str.len() >= 10]

sample = english.sample(n=min(SAMPLE_SIZE, len(english)), random_state=42)
sample[["text", "queue", "type", "priority"]].to_csv(OUTPUT, index=False)

print(f"Saved {len(sample)} English tickets to {OUTPUT}")
print("Their own queues (most common):")
print(sample["queue"].value_counts().head(10).to_string())
