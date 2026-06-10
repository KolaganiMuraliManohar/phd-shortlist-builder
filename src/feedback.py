import os
import csv
import json

FEEDBACK_DB_PATH = "feedback_db.json"

def load_feedback_db():
    """Load the feedback database from a JSON file if it exists."""
    if os.path.exists(FEEDBACK_DB_PATH):
        try:
            with open(FEEDBACK_DB_PATH, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"[Feedback] Error loading feedback DB: {e}")
    
    # Return empty default structure
    return {
        "blacklisted_supervisors": {},  # ID -> Reason
        "supervisor_scores": {},         # ID -> Score multiplier
        "institution_scores": {}         # Institution -> Score multiplier
    }

def save_feedback_db(db):
    """Save the feedback database to a JSON file."""
    try:
        with open(FEEDBACK_DB_PATH, "w") as f:
            json.dump(db, f, indent=2)
    except Exception as e:
        print(f"[Feedback] Error saving feedback DB: {e}")

def process_outcomes_csv(csv_path):
    """
    Ingest a CSV containing email outcomes and update the feedback database.
    CSV Columns: student_id, supervisor_id, institution, area, sent_at, outcome
    """
    if not os.path.exists(csv_path):
        print(f"[Feedback] Outcomes CSV file not found: {csv_path}")
        return False
        
    db = load_feedback_db()
    
    # Aggregation dictionaries
    supervisor_counts = {}   # ID -> {positive, negative, total}
    institution_counts = {}  # Inst -> {positive, total}
    
    # Positive outcomes indicate high-quality match and active recruitment
    POSITIVE_OUTCOMES = {"ADMIT", "INTERVIEW", "POSITIVE_REPLY"}
    # Negative outcomes indicate reject or no reply
    NEGATIVE_OUTCOMES = {"REJECT", "NO_REPLY"}
    # Blacklist outcomes indicate they cannot/will not recruit or are wrong people
    BLACKLIST_OUTCOMES = {"WRONG_PERSON", "NOT_RECRUITING"}
    
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            
            # Clean headers (strip spaces)
            reader.fieldnames = [name.strip() if name else "" for name in reader.fieldnames]
            
            for row in reader:
                sup_id = row.get("supervisor_id", "").strip().split("/")[-1] # Extract short ID if full OpenAlex URL is passed
                inst = row.get("institution", "").strip()
                outcome = row.get("outcome", "").strip().upper()
                
                if not sup_id:
                    continue
                    
                # 1. Handle Blacklist Outcomes
                if outcome in BLACKLIST_OUTCOMES:
                    db["blacklisted_supervisors"][sup_id] = outcome
                    continue
                    
                # 2. Track supervisor stats
                if sup_id not in supervisor_counts:
                    supervisor_counts[sup_id] = {"pos": 0, "neg": 0, "total": 0}
                supervisor_counts[sup_id]["total"] += 1
                if outcome in POSITIVE_OUTCOMES:
                    supervisor_counts[sup_id]["pos"] += 1
                elif outcome in NEGATIVE_OUTCOMES:
                    supervisor_counts[sup_id]["neg"] += 1
                    
                # 3. Track institution stats
                if inst:
                    if inst not in institution_counts:
                        institution_counts[inst] = {"pos": 0, "total": 0}
                    institution_counts[inst]["total"] += 1
                    if outcome in POSITIVE_OUTCOMES:
                        institution_counts[inst]["pos"] += 1
                        
        # 4. Calculate score multipliers
        # Supervisor Multipliers
        for sup_id, stats in supervisor_counts.items():
            pos_ratio = stats["pos"] / stats["total"]
            neg_ratio = stats["neg"] / stats["total"]
            
            # Positive boost up to 1.5x, Negative penalty down to 0.7x
            multiplier = 1.0 + (0.5 * pos_ratio) - (0.3 * neg_ratio)
            db["supervisor_scores"][sup_id] = round(max(0.5, min(1.8, multiplier)), 2)
            
        # Institution Multipliers
        for inst, stats in institution_counts.items():
            pos_ratio = stats["pos"] / stats["total"]
            # Institutions with positive responses get a boost up to 1.3x
            multiplier = 1.0 + (0.3 * pos_ratio)
            db["institution_scores"][inst] = round(max(0.8, min(1.5, multiplier)), 2)
            
        # Clear any blacklisted supervisors from scoring multipliers
        for black_id in db["blacklisted_supervisors"]:
            if black_id in db["supervisor_scores"]:
                del db["supervisor_scores"][black_id]
                
        save_feedback_db(db)
        print(f"[Feedback] Ingested outcomes successfully from {csv_path}.")
        print(f"  Total blacklisted supervisors: {len(db['blacklisted_supervisors'])}")
        print(f"  Total supervisor multipliers updated: {len(db['supervisor_scores'])}")
        print(f"  Total institution multipliers updated: {len(db['institution_scores'])}")
        return True
        
    except Exception as e:
        print(f"[Feedback] Error processing outcomes CSV: {e}")
        return False

def get_feedback_adjustments(supervisor_id, institution_name):
    """
    Get the ranking adjustments for a supervisor.
    Returns (is_blacklisted, score_multiplier).
    """
    db = load_feedback_db()
    
    # Check blacklist
    if supervisor_id in db["blacklisted_supervisors"]:
        return True, 0.0
        
    multiplier = 1.0
    
    # Apply supervisor specific boost
    if supervisor_id in db["supervisor_scores"]:
        multiplier *= db["supervisor_scores"][supervisor_id]
        
    # Apply institution specific boost
    if institution_name in db["institution_scores"]:
        multiplier *= db["institution_scores"][institution_name]
        
    return False, multiplier
