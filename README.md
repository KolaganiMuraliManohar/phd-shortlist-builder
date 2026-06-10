# PhD Shortlist Builder

An automated, end-to-end AI-driven pipeline to ingest a student profile and generate a ranked, personalized, and filtered shortlist of 50–200 PhD supervisors and programs.

---

## 1. System Architecture

The system operates in a two-stage pipeline:
1. **Retrieval & Filtering (OpenAlex API)**: Searches for recent publications matching the student's research interests, identifies candidate supervisors, and filters out non-PIs and out-of-country universities using fast metadata heuristics.
2. **Semantic Personalization (Local LLM via Ollama)**: Queries a local `qwen2.5:3b` model to perform deep semantic checks, verify match relevance, assign supervisor tiers (Reach, Target, Safety), and generate personalized *why_match* blurbs linking the supervisor's publications to the student's projects and thesis.

---

## 2. Key Features & Data Quality Checks

* **100% Target Country Adherence**: Uses OpenAlex institution mapping to guarantee PIs belong to the student's target countries.
* **Career-Stage Filtering (Challenge 6.2)**: Excludes grad students and postdocs by enforcing thresholds: h-index $\ge 5$, total works $\ge 15$, career span $\ge 5$ years, and prioritizing last authorship.
* **Inactivity & Retirement Filter (Challenge 6.5)**: Verifies that the PI has published at least 2 papers in the last 3 years (2023–2026).
* **Same-Name Collision Handling (Challenge 6.1)**: Validates researcher identity against their historical topic concepts rather than just titles.
* **Closed Feedback Loop (Bonus)**: Ingests email outcome CSVs to blacklist unproductive PIs (e.g. `WRONG_PERSON`, `NOT_RECRUITING`) and boost responsive universities.

---

## 3. Installation & Setup

### Prerequisites
1. **Python 3.8+**
2. **Ollama**: Ensure Ollama is installed and running. If the model is not present, pull it:
   ```bash
   ollama pull qwen2.5:3b
   ```

### Install Dependencies
Install the required Python packages:
```bash
pip install requests
```

---

## 4. How to Run

Run the system end-to-end with a single command:

```bash
python3 main.py sample_student_profile.json
```

The shortlist will be written to `sample_output/std_106419.json` (or `sample_output/<student_id>.json`).

### Running with the Feedback Loop (Bonus)
To ingest historical outcomes and refine future shortlists, run:

```bash
python3 main.py sample_student_profile.json --outcomes path/to/outcomes.csv
```

---

## 5. Project Structure

* **`main.py`**: Entry point orchestrating the retrieval, scoring, LLM matching, and file writing.
* **`src/openalex.py`**: Handles querying, candidate extraction, and heuristic filtering.
* **`src/llm.py`**: Interactivity with the local Ollama instance (`qwen2.5:3b`) for structured JSON matching, tiering, and personalization.
* **`src/feedback.py`**: Implements the feedback database updates from historical CSV outcomes.
* **`src/utils.py`**: Contains helper methods for country code normalization and email generation.
* **`schema.md`**: Specification document for the output JSON schema.
* **`DECISIONS.md`**: Writeup detailing trade-offs and solutions to the data quality challenges.
* **`sample_student_profile.json`**: Input student profile used for verification.
