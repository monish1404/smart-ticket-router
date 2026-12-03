# data/

Nothing in this folder is committed to Git except this file.

| File | Where it comes from |
|---|---|
| `all_tickets_processed_improved_v3.csv` | Download from Kaggle: search for **"IT Service Ticket Classification Dataset"** by *adisongoh*. Check the dataset page for its license before redistributing it. |
| `test_set.csv` | Created by `notebooks/01_train_classifier.ipynb` (the 20% held-out test set). The dashboard's "routing quality" table reads it. |
| `incidentiq.db` | The local SQLite database. The backend creates it on first start. It holds the tickets you save, so keep it private. |

Step-by-step download instructions: `docs/step1_guide.md`, Part B.
