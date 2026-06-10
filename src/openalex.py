import requests
import time
from src.utils import normalize_country_code, generate_heuristic_email

MAILTO = "antigravity@gemini.com"

def fetch_recent_works_for_interest(interest, country_codes, limit=40):
    """
    Search for recent works (since 2022) related to an interest keyword,
    filtered by target country codes.
    """
    url = "https://api.openalex.org/works"
    
    # Construct filters: country code and publication year
    # Country filter can be comma-separated for OR, e.g. institutions.country_code:US|GB|CA
    countries_filter = "|".join([normalize_country_code(c) for c in country_codes])
    filter_str = f"publication_year:>2021,institutions.country_code:{countries_filter}"
    
    params = {
        "search": interest,
        "filter": filter_str,
        "per_page": limit,
        "mailto": MAILTO
    }
    
    try:
        response = requests.get(url, params=params, timeout=15)
        if response.status_code == 200:
            return response.json().get("results", [])
        else:
            print(f"[OpenAlex] Error fetching works for '{interest}': Status {response.status_code}")
            return []
    except Exception as e:
        print(f"[OpenAlex] Exception fetching works for '{interest}': {e}")
        return []

def extract_candidates_from_works(works):
    """
    Extract unique author candidates and compile their matching works as evidence.
    We focus on last authors as they are most likely PIs, but also track other authors
    if they have high prominence.
    """
    candidates = {} # author_id -> {details}
    
    for work in works:
        title = work.get("title")
        pub_year = work.get("publication_year")
        doi = work.get("doi") or work.get("ids", {}).get("doi")
        url = doi or work.get("primary_location", {}).get("landing_page_url") or work.get("id")
        
        if not title:
            continue
            
        evidence_item = {
            "title": title,
            "year": pub_year,
            "url": url
        }
        
        authorships = work.get("authorships", [])
        for auth in authorships:
            author = auth.get("author", {})
            author_id = author.get("id")
            author_name = author.get("display_name")
            author_pos = auth.get("author_position") # "first", "middle", "last"
            
            if not author_id or not author_name:
                continue
                
            # Filter for last author (PI) or first author if they represent a unique lead.
            # In STEM, the PI is almost always the last author.
            # We record all authorship positions but will prioritize last/corresponding authors.
            is_last = (author_pos == "last")
            
            # Extract institution details
            insts = auth.get("institutions", [])
            inst_name = "Unknown Institution"
            inst_country = "Unknown"
            inst_homepage = ""
            
            if insts:
                inst_name = insts[0].get("display_name", inst_name)
                inst_country = insts[0].get("country_code", inst_country)
            
            # Strip OpenAlex URL prefix from ID to get the short ID
            short_id = author_id.split("/")[-1]
            
            if short_id not in candidates:
                candidates[short_id] = {
                    "id": short_id,
                    "name": author_name,
                    "primary_institution": inst_name,
                    "country": inst_country,
                    "is_last_author": is_last,
                    "evidence_pool": [evidence_item],
                    "positions": {author_pos}
                }
            else:
                candidates[short_id]["positions"].add(author_pos)
                if is_last:
                    candidates[short_id]["is_last_author"] = True
                # Check if this evidence is already added
                if not any(e["title"] == title for e in candidates[short_id]["evidence_pool"]):
                    candidates[short_id]["evidence_pool"].append(evidence_item)
                    
    return candidates

def batch_fetch_author_stats(author_ids):
    """
    Fetch full author profiles in batches of 50 to get h-index, works count,
    publishing history, and current affiliation.
    """
    results = {}
    url = "https://api.openalex.org/authors"
    
    # OpenAlex supports batching via pipe separation
    chunk_size = 50
    author_ids_list = list(author_ids)
    
    for i in range(0, len(author_ids_list), chunk_size):
        chunk = author_ids_list[i:i + chunk_size]
        filter_val = "openalex:" + "|".join(chunk)
        
        params = {
            "filter": filter_val,
            "per_page": len(chunk),
            "mailto": MAILTO
        }
        
        try:
            response = requests.get(url, params=params, timeout=15)
            if response.status_code == 200:
                batch_data = response.json().get("results", [])
                for author_data in batch_data:
                    full_id = author_data.get("id", "")
                    short_id = full_id.split("/")[-1] if full_id else ""
                    if short_id:
                        results[short_id] = author_data
            else:
                print(f"[OpenAlex] Batch fetch failed with status {response.status_code}")
            # Respectful delay between requests
            time.sleep(0.1)
        except Exception as e:
            print(f"[OpenAlex] Exception in batch fetch: {e}")
            
    return results

def get_pi_shortlist(student_profile, target_count=70):
    """
    Build a filtered list of PIs based on student research interests,
    target countries, and PI career-stage / activity filters.
    """
    interests = student_profile.get("research_interests", [])
    countries = student_profile.get("target_countries", [])
    
    print(f"Starting OpenAlex search for {len(interests)} research interests in {countries}...")
    
    # 1. Fetch works for all interests
    all_works = []
    for interest in interests:
        print(f"  Searching works for: '{interest}'...")
        works = fetch_recent_works_for_interest(interest, countries, limit=50)
        print(f"    Found {len(works)} recent works.")
        all_works.extend(works)
        
    # 2. Extract author candidates
    candidates = extract_candidates_from_works(all_works)
    print(f"Extracted {len(candidates)} unique author candidates.")
    
    # Prioritize candidates who are last authors (PIs) in our search results
    pi_candidates = {k: v for k, v in candidates.items() if v["is_last_author"]}
    print(f"Filtered to {len(pi_candidates)} candidate PIs (last authors on matching papers).")
    
    # If we have too few last authors, fall back to adding other authors who appear frequently
    if len(pi_candidates) < 60:
        print("Too few last authors. Supplementing with middle/first author candidates...")
        for k, v in candidates.items():
            if k not in pi_candidates:
                pi_candidates[k] = v
                if len(pi_candidates) >= 150: # Limit candidate pool size to prevent excessive API calls
                    break
                    
    # Limit candidates to evaluate to top 150 based on count of evidence items to save latency
    sorted_candidate_ids = sorted(
        pi_candidates.keys(),
        key=lambda k: len(pi_candidates[k]["evidence_pool"]),
        reverse=True
    )[:150]
    
    # 3. Batch fetch author stats to filter by h-index, works count, and career length
    print(f"Fetching detailed profiles for {len(sorted_candidate_ids)} candidates in batches...")
    author_stats = batch_fetch_author_stats(sorted_candidate_ids)
    
    filtered_pis = []
    current_year = 2026
    
    for aid in sorted_candidate_ids:
        c = pi_candidates[aid]
        stats = author_stats.get(aid)
        
        if not stats:
            continue
            
        # Career Stage Filters (Heuristics to filter out grad students / postdocs)
        works_count = stats.get("works_count", 0)
        h_index = stats.get("summary_stats", {}).get("h_index", 0)
        
        counts_by_year = stats.get("counts_by_year", [])
        active_years = [item["year"] for item in counts_by_year if item.get("works_count", 0) > 0]
        
        if not active_years:
            continue
            
        first_pub_year = min(active_years)
        last_pub_year = max(active_years)
        career_span = current_year - first_pub_year
        
        # Challenge 6.2 Filter: Career stage check
        # PIs must have h-index >= 5, works_count >= 15, and have been publishing for at least 5 years
        if h_index < 5 or works_count < 15 or career_span < 5:
            continue
            
        # Challenge 6.5 Filter: Inactivity check
        # PI must have published at least 2 papers in the last 3 years (2023-2026)
        recent_works_count = sum(item.get("works_count", 0) for item in counts_by_year if item["year"] in [2023, 2024, 2025, 2026])
        if recent_works_count < 2:
            continue
            
        # Challenge 6.6 Check: Current/Last Known Institution
        last_inst_info = stats.get("last_known_institution")
        inst_name = c["primary_institution"]
        inst_country = c["country"]
        inst_homepage = ""
        
        if last_inst_info:
            inst_name = last_inst_info.get("display_name", inst_name)
            inst_country = last_inst_info.get("country_code", inst_country)
            inst_homepage = last_inst_info.get("homepage_url") or ""
            
        # Hard Country Constraint: 100% adherence to target countries
        target_country_codes = [normalize_country_code(cc) for cc in countries]
        inst_country_normalized = normalize_country_code(inst_country)
        if inst_country_normalized not in target_country_codes:
            continue
            
        # Generate institutional email
        email = generate_heuristic_email(c["name"], inst_homepage)
        
        # Clean evidence to keep up to 3 most relevant / recent papers
        evidence = sorted(c["evidence_pool"], key=lambda e: e["year"], reverse=True)[:3]
        
        filtered_pis.append({
            "id": aid,
            "name": c["name"],
            "institution": inst_name,
            "country": inst_country_normalized,
            "contact_email": email,
            "h_index": h_index,
            "works_count": works_count,
            "career_span": career_span,
            "recent_works_count": recent_works_count,
            "evidence": evidence,
            "raw_topics": [topic.get("display_name") for topic in stats.get("x_concepts", [])[:5]]
        })
        
    print(f"Filtering completed. Surfaces {len(filtered_pis)} qualified active PIs in target countries.")
    return filtered_pis
