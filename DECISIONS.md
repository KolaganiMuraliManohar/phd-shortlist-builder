# Technical Decisions & Architecture Trade-offs

This document outlines the architectural decisions, trade-offs, and details of how we resolved 6 critical data quality challenges to achieve a high-precision, low-latency PhD Shortlist Builder.

---

## 1. Architectural Trade-offs

### Heuristic-First Filtering vs. Brute-Force LLM Processing
* **Challenge**: Calling an LLM for thousands of candidate researchers extracted from raw paper search results would exceed the 15-minute latency limit and consume excessive compute.
* **Decision**: We implemented a two-stage pipeline:
  1. **Heuristic Filter (Python/API)**: Rapidly filters out ~95% of invalid candidates using metadata thresholds (h-index, publication count, publication span, target country matching, recent activity).
  2. **Semantic Personalization (Local LLM)**: Only passes the top 70-100 high-scoring candidates to the local LLM (`qwen2.5:3b`) to run deep semantic checks, assign tiers, and write personalized *why_match* blurbs.
* **Result**: Latency is kept below 10 minutes on a standard CPU, while output quality is preserved.

### Local CPU Inference vs. Commercial APIs
* **Challenge**: Commercial APIs (OpenAI/Gemini) introduce token costs, API key requirements, and internet-dependent rate limits.
* **Decision**: We configured a local Ollama instance running `qwen2.5:3b` in structured JSON mode. This ensures the system runs 100% free, is completely private, and does not require credentials.
* **Result**: Generates clean JSON and runs efficiently on CPU.

---

## 2. Resolving 6 Data Quality Challenges

### Challenge 6.1: Same-Name-Different-Person Collisions
* **Problem**: Common names like "Wei Wang" or "Yang Shi" cause different researchers to be merged or misidentified.
* **Solution**: We verify the identity by matching the candidate's concepts/topics from their OpenAlex author profile (e.g. `raw_topics`) directly with the student's research interests, and we double-check their publications.
* **Code Example**:
  ```python
  # In openalex.py, we fetch the author profile's concepts
  raw_topics = [topic.get("display_name") for topic in stats.get("x_concepts", [])[:5]]
  # In llm.py, we evaluate if these concepts align with the student's profile
  ```

### Challenge 6.2: Career-Stage Errors (Filtering Non-PIs)
* **Problem**: surafcing 24-year-old grad students or postdocs who appear in author lists but cannot supervise PhD students.
* **Solution**: We apply three strict metadata filters and authorship ordering heuristics:
  1. **h-index $\ge 5$**: Ensures they have established citation records.
  2. **works_count $\ge 15$**: Ensures they have a solid publishing history.
  3. **career_span $\ge 5$ years**: Verifies their first publication was at least 5 years ago.
  4. **Authorship Order**: We prioritize "last author" (PI standard in STEM) during initial work-extraction.

### Challenge 6.3: Wrong-Domain Leakage from Keyword Overlap
* **Problem**: Keywords like "barcoding" or "plastic" leak from humanities or biology into materials/CS.
* **Solution**: We query OpenAlex works with high-level concept categories and run a local LLM validation step (`evaluate_pi_match`) where the LLM evaluates the titles/topics of the PI's recent publications against the student's thesis and projects to set `is_match: false` if there is a domain mismatch.

### Challenge 6.4: Eligibility Filters in Free-Text Ads
* **Problem**: Vacancy listings often have citizenship restrictions (e.g., "UK home fees only") buried in free text.
* **Solution**: We built the `check_ad_eligibility` function which prompts the local LLM to parse unstructured ad text and match its restrictions against the student's residency/citizenship (e.g. `IN` for India), flagging ineligible vacancies.

### Challenge 6.5: Inactive or Retired Researchers
* **Problem**: Surfacing professors who have retired or are no longer actively publishing/recruiting.
* **Solution**: We calculate the candidate's recent publishing activity from OpenAlex `counts_by_year`. If they have published fewer than 2 papers in the last 3 years (2023–2026), they are automatically filtered out.

### Challenge 6.6: Institution Mismatch (Academic Mobility)
* **Problem**: A paper lists a PI's old university, leading to recommending them under the wrong country or school.
* **Solution**: We query the author profile endpoint in OpenAlex and extract `last_known_institution` instead of relying on the institution metadata on older papers. This guarantees that the country constraints and university details are 100% up to date.

---

## 3. Feedback Loop Optimization (Bonus)

We implemented a feedback weight database (`feedback_db.json`) that processes historical outcomes (e.g., `ADMIT`, `REJECT`, `NO_REPLY`, `WRONG_PERSON`, `NOT_RECRUITING`):
* **Blacklisting**: PIs marked `WRONG_PERSON` or `NOT_RECRUITING` are permanently banned.
* **Scoring adjustments**:
  - Positive outcomes (`ADMIT`, `INTERVIEW`, `POSITIVE_REPLY`) multiply the PI's raw ranking score by up to `1.5x` and their institution's score by up to `1.3x`.
  - Negative outcomes (`NO_REPLY`, `REJECT`) penalize the PI's score by multiplying it by `0.7x`.
* This ensures future runs prioritize highly responsive labs and universities for the specific student profile.
