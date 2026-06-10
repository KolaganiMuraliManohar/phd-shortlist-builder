import re
import urllib.parse

# Mapping of country names to ISO 2-letter codes
COUNTRY_MAP = {
    "united states": "US",
    "usa": "US",
    "united states of america": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "great britain": "GB",
    "canada": "CA",
    "australia": "AU",
    "germany": "DE",
    "france": "FR",
    "india": "IN",
    "singapore": "SG",
    "switzerland": "CH",
    "netherlands": "NL",
    "sweden": "SE",
    "japan": "JP"
}

def normalize_country_code(country_str):
    """Normalize country string to 2-letter ISO code."""
    if not country_str:
        return ""
    c_clean = country_str.strip().lower()
    if c_clean in COUNTRY_MAP:
        return COUNTRY_MAP[c_clean]
    # If it is already a 2-letter uppercase code, return it
    if len(country_str) == 2 and country_str.isalpha():
        return country_str.upper()
    return country_str.upper()

def extract_domain(url_str):
    """Extract domain from institutional homepage URL."""
    if not url_str:
        return "edu"
    try:
        parsed = urllib.parse.urlparse(url_str)
        domain = parsed.netloc
        if domain.startswith("www."):
            domain = domain[4:]
        if domain.startswith("web."):
            domain = domain[4:]
        return domain
    except Exception:
        return "edu"

def generate_heuristic_email(author_name, institution_homepage):
    """Generate a plausible institutional email address for an author."""
    domain = extract_domain(institution_homepage)
    # Clean the author name
    name_clean = re.sub(r'[^a-zA-Z\s]', '', author_name).strip().lower()
    parts = name_clean.split()
    if not parts:
        return f"contact@{domain}"
    if len(parts) == 1:
        return f"{parts[0]}@{domain}"
    
    first = parts[0]
    last = parts[-1]
    # Standard format: first.last@domain
    return f"{first}.{last}@{domain}"
