#!/usr/bin/env python3
"""
Firefox and Bitwarden Password Merger
Removes Firefox passwords that already exist in Bitwarden export
Supports fuzzy matching to find similar entries
"""

import csv
import argparse
from pathlib import Path
from typing import Tuple, List, Dict
from difflib import SequenceMatcher


def load_bitwarden_passwords(bitwarden_file: str) -> Dict[Tuple[str, str], Dict]:
    """
    Load Bitwarden passwords and return a dict with (url, username) as key.

    Bitwarden CSV format typically has: folder, favorite, type, name, notes, fields,
    reprompt, login_uri, login_username, login_password, login_totp
    """
    passwords = {}

    with open(bitwarden_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Get URL and username from Bitwarden export
            url = row.get('login_uri', '').strip().lower()
            username = row.get('login_username', '').strip().lower()
            password = row.get('login_password', '').strip()

            if url or username:  # Only add if at least one field has data
                key = (url, username)
                passwords[key] = {
                    'password': password,
                    'url': url,
                    'username': username
                }

    return passwords


def load_firefox_passwords(firefox_file: str) -> tuple:
    """
    Load Firefox passwords.

    Firefox CSV format: url, username, password, httpRealm, formActionOrigin,
    guid, timeCreated, timeLastUsed, timePasswordChanged
    """
    passwords = []

    with open(firefox_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            passwords.append(row)

    return passwords, fieldnames


def calculate_similarity(str1: str, str2: str) -> float:
    """Calculate similarity ratio between two strings (0.0 to 1.0)."""
    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()


def find_fuzzy_matches(
    firefox_entry: dict,
    bitwarden_passwords: Dict[Tuple[str, str], Dict],
    threshold: float = 0.85
) -> List[Dict]:
    """
    Find fuzzy matches for a Firefox entry in Bitwarden passwords.
    Returns list of match dictionaries with similarity scores and password info.

    Username matching is strict - requires 95%+ similarity.
    URL matching is more lenient to catch domain variations.
    """
    firefox_url = normalize_url(firefox_entry.get('url', ''))
    firefox_username = firefox_entry.get('username', '').strip().lower()
    firefox_password = firefox_entry.get('password', '').strip()

    matches = []
    # Usernames must be very similar (especially for email addresses)
    username_threshold = 0.95

    for (bw_url, bw_username), bw_data in bitwarden_passwords.items():
        # Calculate similarity for URL and username
        url_similarity = calculate_similarity(firefox_url, normalize_url(bw_url))
        username_similarity = calculate_similarity(firefox_username, bw_username)

        # Username must meet strict threshold - different usernames = different accounts
        if username_similarity < username_threshold:
            continue

        # Combined similarity score (weighted average)
        # URL is weighted more heavily as it's typically more distinctive
        combined_score = (url_similarity * 0.6) + (username_similarity * 0.4)

        # Require high URL similarity OR both URL and username to be similar
        if url_similarity >= threshold and username_similarity >= username_threshold:
            password_match = firefox_password == bw_data['password']
            matches.append({
                'url': bw_url,
                'username': bw_username,
                'password': bw_data['password'],
                'similarity': combined_score,
                'url_similarity': url_similarity,
                'username_similarity': username_similarity,
                'password_match': password_match
            })

    # Sort by similarity score, highest first
    matches.sort(key=lambda x: x['similarity'], reverse=True)

    return matches


def normalize_url(url: str) -> str:
    """
    Normalize URL for comparison by extracting just the domain name.
    Removes protocol, path, query parameters, and trailing slashes.

    Examples:
        https://www.example.com/login/page -> www.example.com
        http://example.com/user/profile?id=123 -> example.com
        example.com/path -> example.com
    """
    url = url.lower().strip()

    # Remove common protocols
    for protocol in ['https://', 'http://', 'ftp://', '//']:
        if url.startswith(protocol):
            url = url[len(protocol):]

    # Extract domain by removing path (everything after first /)
    if '/' in url:
        url = url.split('/')[0]

    # Remove port if present
    if ':' in url:
        url = url.split(':')[0]

    # Remove query parameters (shouldn't be here after path removal, but just in case)
    if '?' in url:
        url = url.split('?')[0]

    return url.strip()


def is_duplicate(firefox_entry: dict, bitwarden_passwords: Dict[Tuple[str, str], Dict]) -> Tuple[bool, Dict]:
    """
    Check if a Firefox entry exists in Bitwarden.
    Compares normalized URLs, usernames, and passwords.
    Returns (is_duplicate, match_info) where match_info contains details if found.
    """
    firefox_url = normalize_url(firefox_entry.get('url', ''))
    firefox_username = firefox_entry.get('username', '').strip().lower()
    firefox_password = firefox_entry.get('password', '').strip()

    match_info = None

    # Check exact match
    if (firefox_url, firefox_username) in bitwarden_passwords:
        bw_data = bitwarden_passwords[(firefox_url, firefox_username)]
        match_info = {
            'bw_data': bw_data,
            'password_match': firefox_password == bw_data['password']
        }
        return True, match_info

    # Check with original URL format too
    original_url = firefox_entry.get('url', '').strip().lower()
    if (original_url, firefox_username) in bitwarden_passwords:
        bw_data = bitwarden_passwords[(original_url, firefox_username)]
        match_info = {
            'bw_data': bw_data,
            'password_match': firefox_password == bw_data['password']
        }
        return True, match_info

    return False, None


def parse_firefox_timestamp(timestamp_str: str) -> int:
    """Parse Firefox timestamp (milliseconds since epoch) to integer."""
    try:
        return int(timestamp_str) if timestamp_str else 0
    except (ValueError, TypeError):
        return 0


def review_fuzzy_match_interactive(firefox_entry: dict, matches: List[Dict]) -> bool:
    """
    Interactively review a fuzzy match with the user.
    Returns True if the entry should be kept (different), False if it's a duplicate (same).
    """
    print(f"\n{'='*70}")
    print("FUZZY MATCH FOUND - Please review:")
    print(f"{'='*70}")
    print(f"\nFirefox entry:")
    print(f"  URL:      {firefox_entry.get('url', 'N/A')}")
    print(f"  Username: {firefox_entry.get('username', 'N/A')}")
    print(f"  Password: {firefox_entry.get('password', 'N/A')}")

    print(f"\nPossible Bitwarden match(es):")
    for i, match in enumerate(matches[:3], 1):  # Show top 3 matches
        pwd_status = "✓ SAME" if match['password_match'] else "✗ DIFFERENT"
        print(f"\n  {i}. URL:      {match['url']}")
        print(f"     Username: {match['username']}")
        print(f"     Password: {match['password']} [{pwd_status}]")
        print(f"     Similarity: URL {match['url_similarity']:.1%}, Username {match['username_similarity']:.1%}")

    print(f"\n{'-'*70}")
    while True:
        response = input("Are these the SAME entry? (y=same/duplicate, n=different/keep): ").strip().lower()
        if response in ('y', 'yes', 's', 'same'):
            print("→ Marking as duplicate, will REMOVE from output")
            return False  # Don't keep it
        elif response in ('n', 'no', 'd', 'different', 'k', 'keep'):
            print("→ Marking as different, will KEEP in output")
            return True  # Keep it
        else:
            print("Please answer 'y' (same/duplicate) or 'n' (different/keep)")
            continue


def merge_passwords(
    firefox_file: str,
    bitwarden_file: str,
    output_file: str,
    fuzzy_threshold: float = 0.85,
    show_fuzzy: bool = True,
    interactive: bool = False,
    auto_threshold: float = 0.95
):
    """
    Main function to merge passwords.
    Removes Firefox entries that already exist in Bitwarden.
    Reports password mismatches and newer Firefox entries.

    Similarity above auto_threshold are automatically treated as duplicates.
    Similarity between fuzzy_threshold and auto_threshold are reviewed interactively if enabled.
    """
    print(f"Loading Bitwarden passwords from: {bitwarden_file}")
    bitwarden_passwords = load_bitwarden_passwords(bitwarden_file)
    print(f"Found {len(bitwarden_passwords)} unique entries in Bitwarden")

    print(f"\nLoading Firefox passwords from: {firefox_file}")
    firefox_passwords, fieldnames = load_firefox_passwords(firefox_file)
    print(f"Found {len(firefox_passwords)} entries in Firefox")

    # Filter out duplicates
    print("\nAnalyzing entries...")
    if show_fuzzy:
        print(f"Fuzzy matching threshold: {fuzzy_threshold:.0%}")
        print(f"Auto-duplicate threshold: {auto_threshold:.0%}")
    if interactive:
        print("Interactive mode: borderline matches will require review")

    unique_passwords = []
    exact_duplicates = 0
    password_mismatches: List[Dict] = []
    fuzzy_matches_list: List[Dict] = []
    fuzzy_user_confirmed_duplicates = 0
    fuzzy_auto_duplicates = 0

    for entry in firefox_passwords:
        is_dup, match_info = is_duplicate(entry, bitwarden_passwords)

        if is_dup:
            exact_duplicates += 1

            # Check if passwords match
            if match_info and not match_info['password_match']:
                firefox_time = parse_firefox_timestamp(entry.get('timePasswordChanged', '0'))
                password_mismatches.append({
                    'firefox_entry': entry,
                    'firefox_time': firefox_time,
                    'bw_data': match_info['bw_data']
                })
        else:
            # Check for fuzzy matches
            should_keep = True
            if show_fuzzy:
                fuzzy_matches = find_fuzzy_matches(entry, bitwarden_passwords, fuzzy_threshold)
                if fuzzy_matches:
                    # Check if the best match is above auto threshold
                    best_match = fuzzy_matches[0]
                    if best_match['similarity'] >= auto_threshold:
                        # Automatically treat as duplicate
                        should_keep = False
                        fuzzy_auto_duplicates += 1
                    elif interactive:
                        # Ask user interactively for borderline cases
                        should_keep = review_fuzzy_match_interactive(entry, fuzzy_matches)
                        if not should_keep:
                            fuzzy_user_confirmed_duplicates += 1
                    else:
                        # Just record for reporting
                        fuzzy_matches_list.append({
                            'firefox_entry': entry,
                            'matches': fuzzy_matches
                        })

            if should_keep:
                unique_passwords.append(entry)

    print(f"\n{'='*70}")
    print(f"Results:")
    print(f"{'='*70}")
    print(f"Exact duplicates found: {exact_duplicates}")

    # Report password mismatches
    if password_mismatches:
        print(f"\n🔴 PASSWORD MISMATCHES: {len(password_mismatches)}")
        print(f"\nSame URL/username but different passwords:")
        print(f"{'-'*70}")

        for i, item in enumerate(password_mismatches[:20], 1):
            ff_entry = item['firefox_entry']
            bw_data = item['bw_data']
            ff_time = item['firefox_time']

            print(f"\n{i}. URL:      {ff_entry.get('url', 'N/A')}")
            print(f"   Username: {ff_entry.get('username', 'N/A')}")
            print(f"   Firefox password:   {ff_entry.get('password', 'N/A')}")
            print(f"   Bitwarden password: {bw_data['password']}")

            if ff_time > 0:
                from datetime import datetime
                ff_date = datetime.fromtimestamp(ff_time / 1000).strftime('%Y-%m-%d %H:%M:%S')
                print(f"   Firefox last changed: {ff_date}")
                print(f"   ⚠ Firefox version may be newer - review manually!")
            else:
                print(f"   ⚠ Cannot determine which is newer - review manually!")

        if len(password_mismatches) > 20:
            print(f"\n   ... and {len(password_mismatches) - 20} more password mismatches")

    if show_fuzzy and fuzzy_matches_list:
        print(f"\n⚠ Fuzzy matches found: {len(fuzzy_matches_list)}")
        print(f"\nPotential duplicates (review manually):")
        print(f"{'-'*70}")

        for i, item in enumerate(fuzzy_matches_list[:20], 1):  # Show first 20
            ff_entry = item['firefox_entry']
            print(f"\n{i}. Firefox entry:")
            print(f"   URL:      {ff_entry.get('url', 'N/A')}")
            print(f"   Username: {ff_entry.get('username', 'N/A')}")
            print(f"   Password: {ff_entry.get('password', 'N/A')}")
            print(f"   Possible Bitwarden matches:")

            for match in item['matches'][:3]:  # Show top 3 matches
                pwd_status = "✓ SAME" if match['password_match'] else "✗ DIFFERENT"
                print(f"     - {match['url']} | {match['username']}")
                print(f"       Password: {match['password']} [{pwd_status}]")
                print(f"       URL similarity: {match['url_similarity']:.1%}, Username similarity: {match['username_similarity']:.1%}")
                print(f"       Combined score: {match['similarity']:.1%}")

        if len(fuzzy_matches_list) > 20:
            print(f"\n   ... and {len(fuzzy_matches_list) - 20} more fuzzy matches")

    print(f"\n{'='*70}")
    print(f"Keeping {len(unique_passwords)} Firefox entries (including fuzzy matches)")

    # Write output
    print(f"\nWriting filtered passwords to: {output_file}")
    with open(output_file, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(unique_passwords)

    print(f"\n✓ Done! Created {output_file}")
    print(f"  - Original Firefox entries: {len(firefox_passwords)}")
    print(f"  - Exact duplicates removed: {exact_duplicates}")
    print(f"  - Password mismatches (review!): {len(password_mismatches)}")
    if fuzzy_auto_duplicates > 0:
        print(f"  - Fuzzy auto-duplicates (high similarity): {fuzzy_auto_duplicates}")
    if interactive:
        print(f"  - Fuzzy duplicates (user confirmed): {fuzzy_user_confirmed_duplicates}")
    else:
        print(f"  - Fuzzy matches (kept, review manually): {len(fuzzy_matches_list)}")
    print(f"  - Total entries in output: {len(unique_passwords)}")

    if password_mismatches:
        print(f"\n⚠ IMPORTANT: {len(password_mismatches)} entries have the same URL/username")
        print(f"  but DIFFERENT passwords! Review the list above to ensure")
        print(f"  Bitwarden has the most current passwords.")


def main():
    parser = argparse.ArgumentParser(
        description='Merge Firefox and Bitwarden password exports, removing duplicates.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage - auto-removes high similarity matches (95%+)
  python merge_passwords.py firefox.csv bitwarden.csv

  # Interactive mode - review borderline matches (85-95%)
  python merge_passwords.py firefox.csv bitwarden.csv -i

  # Custom thresholds: auto-remove 90%+, ask about 80-90%
  python merge_passwords.py firefox.csv bitwarden.csv -i -t 0.80 -a 0.90

  # With custom output
  python merge_passwords.py firefox.csv bitwarden.csv -o output.csv

  # Disable fuzzy matching
  python merge_passwords.py firefox.csv bitwarden.csv --no-fuzzy
        """
    )
    parser.add_argument(
        'firefox_csv',
        help='Path to Firefox passwords CSV export'
    )
    parser.add_argument(
        'bitwarden_csv',
        help='Path to Bitwarden passwords CSV export'
    )
    parser.add_argument(
        '-o', '--output',
        default='firefox_filtered.csv',
        help='Output file path (default: firefox_filtered.csv)'
    )
    parser.add_argument(
        '-t', '--threshold',
        type=float,
        default=0.85,
        help='Fuzzy matching similarity threshold 0.0-1.0 (default: 0.85)'
    )
    parser.add_argument(
        '-a', '--auto-threshold',
        type=float,
        default=0.95,
        help='Auto-duplicate threshold - matches above this are automatically removed (default: 0.95)'
    )
    parser.add_argument(
        '--no-fuzzy',
        action='store_true',
        help='Disable fuzzy matching reporting'
    )
    parser.add_argument(
        '-i', '--interactive',
        action='store_true',
        help='Interactive mode: review borderline fuzzy matches (between thresholds)'
    )

    args = parser.parse_args()

    # Validate input files exist
    if not Path(args.firefox_csv).exists():
        print(f"Error: Firefox CSV file not found: {args.firefox_csv}")
        return 1

    if not Path(args.bitwarden_csv).exists():
        print(f"Error: Bitwarden CSV file not found: {args.bitwarden_csv}")
        return 1

    # Validate thresholds
    if not 0.0 <= args.threshold <= 1.0:
        print(f"Error: Threshold must be between 0.0 and 1.0")
        return 1

    if not 0.0 <= args.auto_threshold <= 1.0:
        print(f"Error: Auto-threshold must be between 0.0 and 1.0")
        return 1

    if args.auto_threshold < args.threshold:
        print(f"Error: Auto-threshold ({args.auto_threshold}) must be >= threshold ({args.threshold})")
        return 1

    try:
        merge_passwords(
            args.firefox_csv,
            args.bitwarden_csv,
            args.output,
            fuzzy_threshold=args.threshold,
            show_fuzzy=not args.no_fuzzy,
            interactive=args.interactive,
            auto_threshold=args.auto_threshold
        )
        return 0
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    exit(main())
