import re
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
import json

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Emergency keywords and categories - "gas" requires context to avoid false positives
EMERGENCY_KEYWORDS = [
    "gas smell", "smell gas", "gas leak", "leaking gas", "smoke", "fire", 
    "carbon monoxide", "sparks", "sparking", "burst pipe", "flooding", "flood", 
    "water leak", "no heat", "no AC", "no A/C", "lockout", "locked out", 
    "electrical burning", "burning smell"
]

# Issue category keywords mapping - ordered by priority (Appliance before Plumbing for better classification)
CATEGORY_KEYWORDS = {
    'Appliance': ["dishwasher", "dryer", "washer", "refrigerator", "fridge", "oven", "stove", "microwave"],
    'HVAC': ["\\bac\\b", "a/c", "air conditioning", "no heat", "heater", "furnace", "hvac", "thermostat"],
    'Electrical': ["light", "electric", "outlet", "socket", "circuit", "breaker", "sparks", "wiring"],
    'Plumbing': ["pipe", "leak", "clog", "plumbing", "sink", "toilet", "faucet", "water", "drain"],
    'Pest': ["pest", "bugs", "insect", "cockroach", "rodent", "mice", "rats", "ants"],
    'Lockout': ["lockout", "locked out", "key", "keypad", "door lock"],
    'Other': []
}


def extract_phone(text: str) -> str:
    """Extract phone number from text with improved pattern matching."""
    # Pattern requires phone-like separators (dash, space, parens) to avoid matching dates
    # Matches: 555-123-4567, (555) 123-4567, +1 555 123 4567
    phone_patterns = [
        re.compile(r"\(?\d{3}\)?[\s\-]\d{3}[\s\-]\d{4}"),  # (555) 123-4567 or 555-123-4567
        re.compile(r"\+?1?[\s\-]?\(?\d{3}\)?[\s\-]\d{3}[\s\-]\d{4}"),  # +1 (555) 123-4567
    ]
    for pattern in phone_patterns:
        match = pattern.search(text)
        if match:
            phone = match.group(0).strip()
            logger.debug(f"Extracted phone number: {phone}")
            return phone
    return ""


def extract_unit(text: str) -> str:
    """Extract unit/apartment number from text with expanded pattern matching."""
    # Handles: unit 1A, Unit: 5A, apartment 105, apt 12B, apt. 3C, #205
    # Requires unit to start with a digit to avoid false positives like "apartment is"
    unit_pattern = re.compile(r"(?:unit|apartment|apt\.?|#):?\s*(\d[\w\-]*)", re.IGNORECASE)
    match = unit_pattern.search(text)
    if match:
        unit = match.group(1)
        logger.debug(f"Extracted unit number: {unit}")
        return unit
    return ""


def detect_emergency(text: str) -> bool:
    """Detect if the text contains emergency keywords."""
    text_lower = text.lower()
    is_emergency = any(keyword in text_lower for keyword in EMERGENCY_KEYWORDS)
    if is_emergency:
        logger.info("Emergency keywords detected in text")
    return is_emergency


def classify_category(text: str) -> str:
    """Classify the issue into a category based on keywords."""
    text_lower = text.lower()
    
    for category, keywords in CATEGORY_KEYWORDS.items():
        for k in keywords:
            # Check if keyword starts with \b (word boundary regex)
            if k.startswith("\\b"):
                if re.search(k, text_lower):
                    logger.debug(f"Classified as category: {category}")
                    return category
            elif k in text_lower:
                logger.debug(f"Classified as category: {category}")
                return category
    
    logger.debug("No category match found, defaulting to 'Other'")
    return "Other"


def determine_urgency(text: str) -> str:
    """Determine urgency level based on emergency keywords."""
    return "Emergency" if detect_emergency(text) else "Normal"


def extract_preferred_time(text: str) -> str:
    """Extract preferred access time from text."""
    # Look for times like "after 5pm", "after 5 pm", "before 3pm", "between 2-4pm"
    pattern = re.compile(r"(?:after|before|around)\s*(\d{1,2}\s*(?:am|pm))", re.IGNORECASE)
    match = pattern.search(text)
    if match:
        time_pref = match.group(1)
        logger.debug(f"Extracted preferred time: {time_pref}")
        return time_pref
    return ""


def generate_summary(text: str) -> str:
    """Generate a summary from the text, using the first sentence."""
    if not text or not text.strip():
        return "No description provided"
    
    sentences = re.split(r"[.!?]", text.strip())
    summary = sentences[0].strip() if sentences else ""
    
    if not summary:
        # Fallback to truncated text if no sentence found
        summary = text[:150].strip()
    
    return summary if summary else "No description provided"


def create_ticket(email: Optional[Dict[str, str]]) -> Dict[str, Any]:
    """Create a maintenance ticket from an email dictionary.
    
    Args:
        email: Dictionary containing email fields (subject, body, from_name, from_email, property)
        
    Returns:
        Dictionary containing the ticket data
        
    Raises:
        ValueError: If email is None or empty
    """
    if not email:
        raise ValueError("Email cannot be None or empty")
    
    body = email.get('body', '')
    subject = email.get('subject', '')
    from_name = email.get('from_name', '')
    from_email = email.get('from_email', '')

    combined_text = subject + " " + body  # Space instead of newline for better text processing
    unit = extract_unit(combined_text)
    category = classify_category(combined_text)
    urgency = determine_urgency(combined_text)
    phone = extract_phone(combined_text)
    preferred_time = extract_preferred_time(combined_text)
    summary = generate_summary(combined_text)

    ticket = {
        'Created At': datetime.now().isoformat(timespec='seconds'),
        'Source': 'Email',
        'From Name': from_name,
        'From Email': from_email,
        'Property': email.get('property', ''),
        'Unit': unit,
        'Issue Category': category,
        'Urgency': urgency,
        'Summary': summary,
        'Tenant Phone': phone,
        'Preferred Access Time': preferred_time,
        'Emergency Flag': urgency == "Emergency",  # Inline instead of redundant variable
        'Original Email Body': body
    }
    
    logger.info(f"Created ticket for {from_email} - Category: {category}, Urgency: {urgency}")
    return ticket


def draft_reply(ticket: Dict[str, Any]) -> str:
    base_lines = []
    if ticket['Urgency'] == 'Emergency':
        base_lines.append("Thank you for contacting us. This appears to be an urgent issue. If you detect gas or danger, please call emergency services immediately.")
        base_lines.append("We are treating this as a priority and will dispatch the appropriate vendor as soon as possible.")
    else:
        base_lines.append("Thank you for your maintenance request.")
        base_lines.append(f"We have logged your issue regarding {ticket['Issue Category']} in unit {ticket['Unit'] or 'your unit'}.")
        if ticket['Preferred Access Time']:
            base_lines.append(f"We will aim to schedule the visit after {ticket['Preferred Access Time']} as requested.")
        else:
            base_lines.append("Please let us know your preferred time for access if you haven't already.")
    # Request missing info
    if not ticket['Unit']:
        base_lines.append("Could you please confirm your unit number?")
    if not ticket['Tenant Phone']:
        base_lines.append("Could you also provide a contact phone number where we can reach you?")

    base_lines.append("We will update you once the work order is assigned.")
    return "\n".join(base_lines)


def process_email(
    subject: str,
    body: str,
    from_name: str = "",
    from_email: str = "",
    property_name: str = ""
) -> Dict[str, Any]:
    """Process a single email and create a ticket with draft reply.
    
    Args:
        subject: Email subject line
        body: Email body content
        from_name: Sender's name
        from_email: Sender's email address
        property_name: Property name/identifier
        
    Returns:
        Dictionary containing the ticket data with draft reply
    """
    email = {
        'subject': subject,
        'body': body,
        'from_name': from_name,
        'from_email': from_email,
        'property': property_name
    }
    ticket = create_ticket(email)
    ticket['Draft Reply'] = draft_reply(ticket)
    logger.info(f"Processed single email from {from_email}")
    return ticket


def process_emails(emails: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Process a list of emails and create tickets for each.
    
    Args:
        emails: List of email dictionaries
        
    Returns:
        List of ticket dictionaries with draft replies
    """
    if not emails:
        logger.warning("No emails provided to process")
        return []
    
    tickets = []
    for i, email in enumerate(emails):
        try:
            ticket = create_ticket(email)
            reply = draft_reply(ticket)
            ticket['Draft Reply'] = reply
            tickets.append(ticket)
        except ValueError as e:
            logger.error(f"Invalid email at index {i}: {e}")
        except Exception as e:
            logger.error(f"Error processing email at index {i}: {e}")
            # Continue processing remaining emails
    
    logger.info(f"Successfully processed {len(tickets)} out of {len(emails)} emails")
    return tickets

if __name__ == '__main__':
    # Sample emails for demonstration
    sample_emails = [
        {
            'subject': 'Dishwasher leaking under the sink',
            'body': "Hello, my dishwasher is leaking water under the sink. It's causing some water accumulation. I'm at home after 5pm.",
            'from_name': 'Jane Doe',
            'from_email': 'jane@example.com',
            'property': 'Pine View Apartments'
        },
        {
            'subject': 'AC not working',
            'body': "Hi, the AC in my apartment is not working and it's 85 degrees inside. Please help!\nThanks,\nJohn",
            'from_name': 'John Smith',
            'from_email': 'john.smith@example.com',
            'property': 'Willow Estates'
        },
        {
            'subject': 'Emergency - Smell gas in kitchen',
            'body': 'I smell gas in the kitchen near the stove. I think there might be a leak. Please assist immediately.',
            'from_name': 'Alice Brown',
            'from_email': 'alice.brown@example.com',
            'property': 'Oak Residence'
        }
    ]

    tickets = process_emails(sample_emails)
    # Print tickets to STDOUT as JSON for demonstration
    print(json.dumps(tickets, indent=2))
