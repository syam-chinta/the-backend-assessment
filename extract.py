"""
Main extraction script for LLM-based email processing.
Processes emails and extracts shipment details using Groq API.
"""
import json
import os
import time
import sys
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from groq import Groq
from schemas import ShipmentExtraction, ExtractionResponse
from prompts import get_system_prompt, get_extraction_prompt

# Load environment variables
load_dotenv()

# Configuration
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = "llama-3.3-70b-versatile"
MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds
RATE_LIMIT_DELAY = 2.5  # seconds to respect rate limits

# File paths
EMAILS_INPUT_FILE = Path(__file__).parent / "emails_input.json"
PORT_REFERENCE_FILE = Path(__file__).parent / "port_codes_reference.json"
OUTPUT_FILE = Path(__file__).parent / "output.json"


def load_emails() -> list[dict]:
    """Load emails from input file."""
    with open(EMAILS_INPUT_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_port_reference() -> dict:
    """Load port reference and create lookup map."""
    with open(PORT_REFERENCE_FILE, 'r', encoding='utf-8') as f:
        ports = json.load(f)
    
    # Create a simple reference string for the prompt
    port_lines = []
    seen_codes = set()
    for port in ports:
        code = port['code']
        name = port['name']
        if code not in seen_codes:  # Avoid duplicates in reference
            port_lines.append(f"  {code}: {name}")
            seen_codes.add(code)
    
    return "\n".join(port_lines)


def extract_email(client: Groq, email: dict, port_reference: str) -> Optional[ShipmentExtraction]:
    """
    Extract shipment details from a single email using Groq API.
    Includes retry logic with exponential backoff.
    """
    email_id = email.get("id", "UNKNOWN")
    subject = email.get("subject", "")
    body = email.get("body", "")
    
    prompt = get_extraction_prompt(email_id, subject, body, port_reference)
    system_prompt = get_system_prompt("v3")
    
    for attempt in range(MAX_RETRIES):
        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                temperature=0  # Required for reproducibility
            )
            
            # Extract JSON from response
            response_text = response.choices[0].message.content.strip()
            
            # Handle markdown code blocks if present
            if response_text.startswith("```"):
                response_text = response_text.split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]
                response_text = response_text.strip()
            
            # Parse JSON
            data = json.loads(response_text)
            
            # Validate with Pydantic
            extraction = ShipmentExtraction(**data)
            return extraction
            
        except json.JSONDecodeError as e:
            print(f"  ⚠️  JSON decode error for {email_id} (attempt {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(RETRY_DELAY * (2 ** attempt))  # Exponential backoff
            continue
        except Exception as e:
            print(f"  ⚠️  Error extracting {email_id} (attempt {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(RETRY_DELAY * (2 ** attempt))
            continue
    
    # Return null extraction if all retries failed
    print(f"  ❌ Failed to extract {email_id} after {MAX_RETRIES} retries")
    return ShipmentExtraction(
        id=email_id,
        product_line=None,
        origin_port_code=None,
        origin_port_name=None,
        destination_port_code=None,
        destination_port_name=None,
        incoterm=None,
        cargo_weight_kg=None,
        cargo_cbm=None,
        is_dangerous=False
    )


def process_emails(limit: Optional[int] = None) -> ExtractionResponse:
    """
    Process all emails and extract shipment details.
    
    Args:
        limit: Optional limit on number of emails to process (for testing)
    
    Returns:
        ExtractionResponse with all extractions
    """
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not set in environment variables")
    
    client = Groq(api_key=GROQ_API_KEY)
    emails = load_emails()
    port_reference = load_port_reference()
    
    # Limit emails if specified
    if limit:
        emails = emails[:limit]
    
    extractions = []
    failed_count = 0
    
    print(f"\n🚀 Starting extraction of {len(emails)} emails...")
    print(f"   Model: {GROQ_MODEL}")
    print(f"   Temperature: 0 (reproducible)")
    print()
    
    for idx, email in enumerate(emails, 1):
        email_id = email.get("id", f"EMAIL_{idx:03d}")
        print(f"[{idx}/{len(emails)}] Processing {email_id}...", end=" ")
        
        # Rate limit to respect Groq API limits (~30 req/min)
        if idx > 1:
            time.sleep(RATE_LIMIT_DELAY)
        
        try:
            extraction = extract_email(client, email, port_reference)
            if extraction:
                extractions.append(extraction)
                print(f"✅")
            else:
                print(f"❌")
                failed_count += 1
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            failed_count += 1
            extractions.append(ShipmentExtraction(
                id=email_id,
                product_line=None,
                origin_port_code=None,
                origin_port_name=None,
                destination_port_code=None,
                destination_port_name=None,
                incoterm=None,
                cargo_weight_kg=None,
                cargo_cbm=None,
                is_dangerous=False
            ))
    
    response = ExtractionResponse(
        extractions=extractions,
        total_count=len(emails),
        failed_count=failed_count
    )
    
    print(f"\n✨ Extraction complete!")
    print(f"   Total processed: {response.total_count}")
    print(f"   Failed: {response.failed_count}")
    print(f"   Success rate: {((response.total_count - response.failed_count) / response.total_count * 100):.1f}%")
    
    return response


def save_output(response: ExtractionResponse) -> Path:
    """Save extraction results to output.json."""
    output_data = [extraction.model_dump(exclude_none=False) for extraction in response.extractions]
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"\n💾 Results saved to: {OUTPUT_FILE}")
    return OUTPUT_FILE


def main():
    """Main entry point."""
    try:
        # Process emails (or limit for testing)
        limit = None
        if len(sys.argv) > 1 and sys.argv[1].isdigit():
            limit = int(sys.argv[1])
            print(f"⚠️  Testing mode: processing only {limit} emails")
        
        response = process_emails(limit=limit)
        save_output(response)
        
        return 0
    
    except KeyboardInterrupt:
        print("\n\n⏸️  Extraction interrupted by user")
        return 1
    
    except Exception as e:
        print(f"\n❌ Fatal error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
