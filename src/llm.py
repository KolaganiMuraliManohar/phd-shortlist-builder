import requests
import json
import concurrent.futures

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "qwen2.5:3b"

def call_ollama_json(prompt):
    """
    Utility to query the local Ollama instance in JSON mode.
    """
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {
            "num_predict": 120,
            "temperature": 0.0
        }
    }
    
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=60)
        if response.status_code == 200:
            result = response.json()
            resp_text = result.get("response", "").strip()
            return json.loads(resp_text)
        else:
            print(f"[LLM] Error calling Ollama: Status {response.status_code}")
            return None
    except Exception as e:
        print(f"[LLM] Exception calling Ollama: {e}")
        return None

def evaluate_pi_match(student_profile, pi_data):
    """
    Evaluate the match between the student's profile and a potential PI.
    Generates a personalized why_match and assigns a tier (reach, target, safety).
    Uses a highly optimized, compact prompt for ultra-fast CPU inference.
    """
    # Format the evidence papers (titles only, no URLs to keep prompt short)
    papers_str = ""
    for idx, paper in enumerate(pi_data.get("evidence", [])):
        papers_str += f"- {paper.get('title')} ({paper.get('year')})\n"
        
    # Build a highly compact student summary
    degree = ""
    institution = ""
    thesis = ""
    if student_profile.get("education_history"):
        edu = student_profile["education_history"][0]
        degree = edu.get("degree", "")
        institution = edu.get("institution", "")
        thesis = edu.get("thesis_title", "")
        
    pub_titles = [p.get("title") for p in student_profile.get("publications", []) if p.get("title")]
    pubs_str = f"'{pub_titles[0]}'" if pub_titles else "None"
    
    student_summary = (
        f"Degree: {degree} from {institution}. "
        f"Thesis: '{thesis}'. "
        f"Publications: {pubs_str}. "
        f"Interests: {', '.join(student_profile.get('research_interests', []))}."
    )

    prompt = f"""
Evaluate the match between this PhD applicant and a prospective supervisor (PI).

### Student Profile:
{student_summary}

### Supervisor:
- Name: {pi_data.get('name')}
- Institution: {pi_data.get('institution')} (h-index: {pi_data.get('h_index')})
- Recent Publications:
{papers_str}

### Tasks:
1. Generate a personalized "why_match" explanation (1-2 sentences, max 30 words) linking the PI's publications to the student's background.
   - Critically important: Be extremely concise. Explicitly link the PI's paper topics to the student's thesis/interests. Avoid generic praise.
2. Assign a "tier" ("reach", "target", "safety") based on:
   - "reach": h-index > 35 or top-tier university.
   - "target": h-index 15-35.
   - "safety": h-index 5-15.

Return ONLY a valid JSON object matching this schema:
{{
  "why_match": "string",
  "tier": "reach" | "target" | "safety"
}}
"""
    result = call_ollama_json(prompt)
    
    # Fallback in case of LLM error, parsing issue, or empty values
    if not result or not isinstance(result, dict) or not result.get("why_match") or result.get("why_match").strip() == "":
        # Determine fallback tier based on h-index
        h = pi_data.get("h_index", 0)
        tier = "safety" if h < 15 else ("reach" if h > 35 else "target")
        # Fallback why_match
        pi_field = pi_data.get("raw_topics", ["research"])[0] if pi_data.get("raw_topics") else "research"
        why = f"Professor {pi_data.get('name')} at {pi_data.get('institution')} has active research in {pi_field}, which matches the student's interest in {student_profile.get('research_interests', ['this field'])[0]}."
        
        result = {
            "why_match": why,
            "tier": tier
        }
        
    return result

def check_ad_eligibility(ad_text, student_profile):
    """
    Check if a PhD vacancy has citizenship/residency restrictions that exclude the student.
    """
    student_residency = student_profile.get("residency", "Unknown")
    
    prompt = f"""
Analyze the unstructured PhD vacancy advertisement text for funding or citizenship/residency restrictions.
Determine if a student residing in/holding citizenship of "{student_residency}" is eligible to apply.

### PhD Vacancy Ad Text:
{ad_text}

### Student Residence/Citizenship:
{student_residency}

### Tasks:
1. Determine if the student is eligible based on the text. Set "eligible" to true or false.
   - If the ad states "UK home students only", "UK/EU only", "US citizens only", etc., and the student is from "{student_residency}" (e.g., India/IN), they are NOT eligible (eligible: false).
   - If there are no restrictions mentioned, set "eligible" to true.
2. Provide a brief "reason" explaining the eligibility status.
3. State the "funding_status" if mentioned (e.g., "Fully Funded", "Home Fees Only", "No Funding", "Unknown").

Return ONLY a valid JSON object matching this schema:
{{
  "eligible": true,
  "reason": "explanation of eligibility/restrictions",
  "funding_status": "funding description"
}}
"""
    result = call_ollama_json(prompt)
    if not result or not isinstance(result, dict):
        result = {
            "eligible": True,
            "reason": "No explicit eligibility restrictions detected in the fallback check.",
            "funding_status": "Unknown"
        }
    return result

def batch_evaluate_pis(student_profile, pi_list, max_workers=1):
    """
    Run LLM evaluations concurrently for a list of PIs using a ThreadPoolExecutor.
    """
    print(f"Starting LLM evaluation for {len(pi_list)} candidate PIs using {max_workers} threads...")
    evaluated_results = []
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all evaluation tasks
        futures = {executor.submit(evaluate_pi_match, student_profile, pi): pi for pi in pi_list}
        
        completed = 0
        for future in concurrent.futures.as_completed(futures):
            pi = futures[future]
            try:
                eval_res = future.result()
                completed += 1
                if completed % 10 == 0 or completed == len(pi_list):
                    print(f"  Completed {completed}/{len(pi_list)} evaluations...")
                
                # Merge evaluation results into the PI dict
                pi_copy = pi.copy()
                pi_copy["why_match"] = eval_res.get("why_match")
                pi_copy["tier"] = eval_res.get("tier", "target").lower()
                evaluated_results.append(pi_copy)
            except Exception as e:
                print(f"Error evaluating PI {pi.get('name')}: {e}")
                
    return evaluated_results
