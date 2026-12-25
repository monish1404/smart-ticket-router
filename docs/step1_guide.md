# Step 1 guide: dataset + classifier

This guide walks you through Step 1 and explains every idea you need for interviews.
Read it once before you start, then keep it open while you run the notebook.

---

## Part A. Set up your computer (one time, about 30 minutes)

1. **Install Python 3.12** from https://www.python.org/downloads/
   - On the first installer screen, tick **"Add python.exe to PATH"**. This matters.
2. **Install VS Code** from https://code.visualstudio.com/
   - In VS Code, open the Extensions tab (left sidebar) and install **Python** and **Jupyter** (both by Microsoft).
3. **Open the project:** in VS Code, File > Open Folder > `Desktop\IncidentIQ`.
4. **Create a virtual environment** (a private box of libraries just for this project).
   Open a terminal in VS Code (Terminal > New Terminal) and run:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements-dev.txt
   ```
   You should see `(.venv)` at the start of the terminal line. Every time you work on the project, run `.venv\Scripts\activate` first.

   > If PowerShell says "running scripts is disabled", run this once and try again:
   > `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Part B. Get the dataset (10 minutes)

1. Create a free account at https://www.kaggle.com
2. Search for **"IT Service Ticket Classification Dataset"** (by adisongoh) and click **Download**.
3. Unzip it and put `all_tickets_processed_improved_v3.csv` into `IncidentIQ\data\`.

It has about 47,000 real-style IT tickets, each with a text description (`Document`) and one of 8 categories (`Topic_group`): Hardware, Access, HR Support, Miscellaneous, Storage, Purchase, Internal Project, Administrative rights.

If the file name or column names are different, change the three lines in section 1 of the notebook.

**Why this dataset?** It is large enough to train a real model, it is labeled (every ticket already has a category), and the categories match what an IT help desk actually uses.

## Part C. Run the notebook

Open `notebooks\01_train_classifier.ipynb` in VS Code. At the top right, click **Select Kernel** and choose `.venv`.
Run the cells one at a time with **Shift + Enter**. Read the text above each cell first.

When you finish you'll have two new files in `models\`:
- `classifier.joblib`: the trained model the backend will load in Step 2
- `model_comparison.csv`: the metrics table the dashboard will show in Step 3

**Write down your numbers** (accuracy and macro F1 for both models). You'll quote them in interviews.

---

## Part D. The concepts, in plain English

### Supervised learning
We give the model examples where we already know the answer (ticket text + its category). It learns patterns, then predicts categories for new tickets. "Multiclass" means more than two possible categories.

### Train/test split
We hide 20% of the tickets during training and test on them afterwards. If we tested on the same tickets we trained on, the model could just memorize them and we would think it's better than it is. `stratify` keeps the category mix the same in both parts.

### Data cleaning (section 2 of the notebook)
Each step prints the row count, so nothing disappears silently.
- **Missing values:** drop tickets with no text or no category. There's nothing to learn from them.
- **Normalize text:** lowercase and strip punctuation so "Laptop!!" and "laptop" are the same word. The app must clean user input exactly the same way.
- **Very short tickets:** drop tickets with fewer than 2 words. "help" alone can't tell you the category.
- **Duplicates:** if the same ticket is in both train and test, the model has already seen the answer, so the test score is too high. This is **data leakage**.
- **Conflicting labels:** the same text with two different categories. The model can't get both right, so we show them, then drop them.
- **Baseline (section 3b):** a "lazy" model that always guesses the biggest category. Real models must beat it by a lot.

### TF-IDF
Turns each ticket into numbers. A word gets a high score if it appears a lot in *this* ticket (TF) but is rare across *all* tickets (IDF). So "printer" scores high in a printer ticket, but "please" scores low everywhere. We also use word pairs (bigrams) so phrases like "not working" or "access denied" are captured.

### Logistic Regression
Learns a weight for each word for each category. For a new ticket it adds up the weights per category and converts them into probabilities that sum to 1. Pros: fast, works very well on text, and gives **confidence scores**, which our app needs.

### Linear SVM
Also learns a weight per word, but places the boundary between categories with the widest possible margin. It's often a little more accurate on text, but it gives a "distance from the boundary", not a probability.

### Class imbalance and `class_weight="balanced"`
Some categories (like Hardware) have far more tickets than others (like Administrative rights). Without help, the model would favor the big ones. "Balanced" makes mistakes on small categories cost more during training.

### The metrics
| Metric | Question it answers | Bad value means |
|---|---|---|
| Accuracy | What % of all tickets did we get right? | Model is wrong a lot (but can hide problems with small categories) |
| Precision | When we predict "Access", how often is it really Access? | Too many false alarms |
| Recall | Of all real Access tickets, how many did we catch? | Missing tickets |
| F1 | Balance of precision and recall | One or both is low |

**Macro average** treats every category equally. **Weighted average** gives big categories more say. We pick the best model by **macro F1** so a model can't win by ignoring small categories.

### Confusion matrix
A table of real category vs predicted category. The diagonal is correct. Off-diagonal cells show which categories get mixed up, for example "Miscellaneous" is often confused with others because it's a catch-all.

### Pipeline
Bundles TF-IDF and the model into one object. Guarantees the same text processing at training and prediction time, and lets us save everything in one file.

---

## Part E. Interview questions you should be able to answer

1. **Why TF-IDF and not deep learning (like BERT) for classification?**
   TF-IDF + linear models are fast, cheap, easy to explain, and a strong baseline on text. They train in seconds on a laptop. I'd try a transformer if the baseline wasn't good enough, but I use embeddings for semantic search in this project already.

2. **Why did you use macro F1 to choose the model?**
   The dataset is imbalanced. Accuracy can be high even if small categories are predicted badly. Macro F1 gives every category equal weight.

3. **Which model won and by how much?** (Fill in your own numbers.)
   "Linear SVM got macro F1 of 0.861 and Logistic Regression got 0.858. After tuning, Logistic Regression reached 0.868 and the SVM 0.865."

4. **If SVM was better, why does your app use Logistic Regression?**
   The app shows confidence scores and top-3 alternatives, which need probabilities. Logistic Regression gives them directly. If I wanted SVM, I could wrap it in `CalibratedClassifierCV` to get calibrated probabilities.

5. **What's the difference between precision and recall? Give an example.**
   Precision: of tickets I labeled "Access", how many really were. Recall: of all real "Access" tickets, how many I found. If the model labels almost everything "Access", recall is high but precision is low.

6. **Which categories were hardest and why?** (Look at your classification report and confusion matrix.)
   Usually "Miscellaneous" because it's a catch-all with no distinct vocabulary.

7. **How did you improve the model?**
   I tuned hyperparameters with GridSearchCV using 3-fold cross-validation on the training data only, scoring by macro F1. The biggest win was keeping stop words: the dataset had already removed common words, and scikit-learn's list also deleted words like "not" and "cannot". Accuracy went from about 85.8% to 86.6%. I also tried character n-grams and Naive Bayes, which didn't help. The remaining errors come mostly from the vague Miscellaneous category and inconsistent labels, so the next step would be a fine-tuned transformer such as DistilBERT.

8. **What is overfitting and how did you check for it?**
   When a model memorizes training data and does worse on new data. I measured on a held-out test set the model never saw.

9. **How does the model get used in the app?**
   I save the whole pipeline with joblib. The FastAPI backend loads it once at startup, cleans the incoming text the same way, and calls `predict_proba`.

10. **How did you clean the data, and why remove duplicates?**
   I dropped missing values, normalized the text, removed very short tickets, removed duplicates, and removed texts with conflicting labels, printing the row count after each step. Duplicates matter because one copy can land in train and the other in test. That leaks the answer and makes the test score look better than it is.

11. **What baseline did you compare against?**
   A DummyClassifier that always predicts the most common category. Its accuracy was 0.285 but its macro F1 was only 0.055. My SVM scored 0.858 accuracy and 0.861 macro F1, so the models clearly learned from the text.

12. **What is cross-validation and why use it for tuning?**
   Split the training data into k parts, train on k-1 and validate on the remaining one, rotate, and average. It gives a reliable score for each setting without touching the test set, so the final test score stays honest.
