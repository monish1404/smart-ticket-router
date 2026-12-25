# Step 2 guide: LLM classification vs traditional ML

In this step you ask a local LLM to classify tickets and compare it with your TF-IDF models.
The goal isn't to "win". It's to be able to explain **when you'd use each approach, backed by your own numbers.**

---

## Part A. Set up Ollama (one time, about 15 minutes)

1. Download Ollama for Windows from https://ollama.com/download and install it. It runs in the background (look for the llama icon in your system tray).
2. Open a terminal (PowerShell) and download the model, about 2 GB:
   ```
   ollama pull llama3.2:3b
   ```
3. Check it works:
   ```
   ollama run llama3.2:3b "Say hello in five words"
   ```
   Type `/bye` to exit.
4. In VS Code, with `(.venv)` active, install the new library:
   ```
   pip install -r requirements-dev.txt
   ```

**Why llama3.2:3b?** "3b" means 3 billion parameters. It's small enough to run on a normal laptop with about 4 GB of free RAM. Bigger models (8b, 70b) are usually more accurate but much slower and need more memory, or a GPU.

## Part B. Run the notebooks

1. **Run notebook 01 again with Run All.** It now also saves `data/test_set.csv` and `models/svm_classifier.joblib`, which notebook 02 needs.
2. Open `notebooks/02_llm_classification.ipynb`, select the `.venv` kernel, and Run All.
   The LLM part takes about **5 to 20 minutes**. It prints progress every 20 tickets.

If you get a "connection refused" error, Ollama isn't running. Start the Ollama app and try again.

---

## Part C. The concepts, in plain English

### Zero-shot classification
"Zero-shot" means the model gets **zero labeled examples**. We just describe the categories in the prompt and ask it to choose. Compare that with notebook 01, where the models learned from about 38,000 labeled tickets.

(**Few-shot** means putting a few example tickets with their correct categories into the prompt. It usually improves accuracy, and it's a good "next improvement" to mention.)

### Prompt engineering
Writing the instructions so the model does exactly what you need. Ours has a role ("You are an IT help desk assistant"), the allowed categories with a short description of each, and the ticket. The descriptions matter a lot. The LLM has never seen this company's tickets, so the descriptions are all it knows about what "Internal Project" means here.

### Structured output (JSON schema)
We tell Ollama the answer **must** be `{"category": "<one of our 8 names>"}`. Without this, the LLM might reply "I think this is probably a hardware issue because…", which code can't use. This is how real apps get reliable answers from LLMs, and we'll use it again in the backend.

### Temperature
Controls randomness. At temperature 0 the model always picks the most likely answer, so the same ticket always gets the same category. Higher temperatures are for creative writing, not classification.

### Tokens
LLMs read and write in tokens, which are pieces of words (about 3/4 of a word on average). Paid APIs charge per token, separately for input (your prompt) and output (the answer). Our prompt is long, since it includes all 8 category descriptions, and the answer is tiny. So most of the cost is input tokens.

### Latency, throughput, and warm-up
- **Latency:** time for one ticket (ms per ticket).
- **Throughput:** tickets per second.
- **Warm-up:** the first LLM call loads the model into memory, which is slow. We exclude it so the timing is fair.

TF-IDF models process a whole batch at once in a few milliseconds. The LLM handles one ticket at a time and does billions of calculations per ticket.

### Cost
- **Traditional ML:** effectively $0. Runs on any cheap CPU.
- **LLM locally (Ollama):** $0 per ticket, but needs a decent computer and is slow without a GPU.
- **LLM through a paid API:** fast, but you pay per token. The notebook estimates this from your measured token counts and an **example price**. Look up a real current price before quoting a number in an interview.

### Why the test isn't fully fair to the LLM
This dataset's text had stop words removed ("printer not working please help" became something like "printer working help"). LLMs are trained on natural sentences, so broken text hurts them more than it hurts TF-IDF. Mention this. It shows you think critically about your own results.

---

## Part D. Interview questions

1. **Why did you compare an LLM with traditional ML?**
   To find the right tool for each job, with evidence instead of hype. I measured accuracy, speed and cost on the same test tickets.

2. **Which was more accurate, and why?** (Use your numbers.)
   "The SVM got 0.883 macro F1 and the LLM got 0.358 on the same 200 test tickets. The trained models learned this company's specific labeling from 38,000 examples. The LLM only had one-line category descriptions."

3. **How much slower was the LLM?**
   "About 3,556 ms per ticket versus 0.07 ms, so roughly 50,000x slower. A 10,000-ticket CSV upload would take about 593 minutes (10 hours) with the LLM versus under a second with the SVM."

4. **So why use an LLM at all?**
   It needs no labeled data, a new category can be added by editing the prompt, and it can do things a classifier can't: summarize tickets, extract symptoms, suggest fixes. That's why my app uses ML for classification and the LLM for the assistant features.

5. **How did you make sure the LLM returned a valid category?**
   Structured output: a JSON schema with an enum of the 8 categories, plus temperature 0. I also counted invalid answers. There were 0.

6. **How did you estimate cost?**
   I measured the average input and output tokens per ticket from Ollama's response and multiplied by a per-million-token API price. Locally it costs $0 but needs hardware.

7. **How could you make the LLM more accurate?**
   Few-shot examples in the prompt, better category descriptions, a bigger model, using the original (non-preprocessed) text, or fine-tuning.

8. **Why only 200 tickets for the LLM?**
   The LLM takes seconds per ticket, so all 9,568 would take hours. 200 tickets, stratified to keep the category mix, is enough for a fair comparison. All models were scored on the same 200.

9. **What's a hybrid approach?**
   Use the fast classifier for every ticket, and only send tickets where its confidence is low to the LLM (or a human). That keeps speed and cost low while helping on hard cases.

10. **Did few-shot prompting help, and why?** (Section 9 of notebook 02, so use your numbers.)
   "Adding 3 real examples per category (24 total, from the training data only) changed accuracy from 0.365 to 0.435. The examples show the LLM how this company labels tickets, but the prompt grew from about 255 to about 1,147 tokens per ticket, so it got slower and more expensive. It's a trade-off between accuracy, speed and cost."
