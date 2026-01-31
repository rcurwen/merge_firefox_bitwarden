# Firefox & Bitwarden Password Merger

A Python script to intelligently merge Firefox and Bitwarden password exports, removing duplicates and identifying discrepancies.

## Overview

This tool helps you clean up Firefox password exports by removing entries that already exist in Bitwarden. It uses smart fuzzy matching to catch similar entries, reports password mismatches, and provides an interactive mode for reviewing borderline cases.

## Features

### Core Functionality
- **Exact Duplicate Removal** - Automatically removes Firefox entries that exactly match Bitwarden entries (same domain, username, and password)
- **Password Mismatch Detection** - Identifies entries with matching domain/username but different passwords, showing timestamps to help determine which is newer
- **Fuzzy Matching** - Uses similarity algorithms to catch near-duplicates (e.g., `login.example.com` vs `www.example.com`)
- **Domain-Based Matching** - Compares URLs by domain name only, ignoring paths (e.g., `/login` vs `/settings`)

### Smart Matching
- **Two-Tier Threshold System**:
  - High similarity (95%+) → Automatically removed as duplicates
  - Medium similarity (85-95%) → Interactive review or reported for manual checking
  - Low similarity (<85%) → Kept as unique entries
- **Strict Username Matching** - Requires 95%+ similarity to avoid false matches between similar usernames (e.g., `user-a@` vs `user-b@`)
- **Password Comparison** - Shows whether passwords match for fuzzy matches

### Interactive Mode
- Review borderline fuzzy matches one-by-one
- See all details before deciding if entries are the same or different
- Control exactly what gets removed

## Installation

### Requirements
- Python 3.6 or higher
- No external dependencies (uses only standard library)

### Setup
```bash
# Clone or download the script
cd merge_firefox_bitwarden

# The script is ready to use!
python merge_passwords.py --help
```

## Usage

### Basic Usage

```bash
# Remove duplicates with default settings
python merge_passwords.py firefox_passwords.csv bitwarden_export.csv
```

This will:
- Remove exact duplicates
- Auto-remove fuzzy matches with 95%+ similarity
- Keep entries with 85-95% similarity and report them
- Create `firefox_filtered.csv` with unique entries

### Interactive Mode

```bash
# Review borderline matches interactively
python merge_passwords.py firefox_passwords.csv bitwarden_export.csv -i
```

For each fuzzy match, you'll be asked:
```
======================================================================
FUZZY MATCH FOUND - Please review:
======================================================================

Firefox entry:
  URL:      https://login.example.com
  Username: user@email.com
  Password: myPassword123

Possible Bitwarden match(es):

  1. URL:      example.com
     Username: user@email.com
     Password: myPassword123 [✓ SAME]
     Similarity: URL 88.5%, Username 100.0%

----------------------------------------------------------------------
Are these the SAME entry? (y=same/duplicate, n=different/keep):
```

### Custom Thresholds

```bash
# Auto-remove at 90%+, ask about 80-90%
python merge_passwords.py firefox.csv bitwarden.csv -i -t 0.80 -a 0.90
```

### Custom Output File

```bash
# Specify output filename
python merge_passwords.py firefox.csv bitwarden.csv -o cleaned_passwords.csv
```

### Disable Fuzzy Matching

```bash
# Only remove exact duplicates
python merge_passwords.py firefox.csv bitwarden.csv --no-fuzzy
```

## Command-Line Options

| Option | Description | Default |
|--------|-------------|---------|
| `firefox_csv` | Path to Firefox passwords CSV export | Required |
| `bitwarden_csv` | Path to Bitwarden passwords CSV export | Required |
| `-o, --output` | Output file path | `firefox_filtered.csv` |
| `-t, --threshold` | Fuzzy matching threshold (0.0-1.0) | `0.85` |
| `-a, --auto-threshold` | Auto-duplicate threshold (0.0-1.0) | `0.95` |
| `-i, --interactive` | Enable interactive review mode | Disabled |
| `--no-fuzzy` | Disable fuzzy matching | Enabled |

## How to Export Passwords

### Firefox
1. Open Firefox
2. Go to `about:logins`
3. Click the three-dot menu (⋮)
4. Select "Export Logins..."
5. Save as CSV file

### Bitwarden
1. Open Bitwarden (web vault or desktop app)
2. Go to Tools → Export Vault
3. Choose "File Format: .csv"
4. Click "Export Vault"
5. Save the file

## How It Works

### 1. Exact Matching
Compares normalized domain names and usernames:
- `https://example.com/login` → `example.com`
- Usernames are compared case-insensitively
- If URL + username match, checks if passwords match

### 2. Password Mismatch Detection
When URL and username match but passwords differ:
- Reports both passwords for comparison
- Shows Firefox's "last changed" timestamp
- Flags as potentially outdated Bitwarden entry
- Removes from output (since it exists in Bitwarden)

### 3. Fuzzy Matching
Uses `difflib.SequenceMatcher` to calculate similarity:
- **URL similarity**: Domain-based comparison (60% weight)
- **Username similarity**: Strict threshold of 95%+ (40% weight)
- **Combined score**: Weighted average

### 4. Decision Logic
```
Similarity ≥ 95% (auto_threshold)
  → Automatically remove as duplicate

95% > Similarity ≥ 85% (fuzzy_threshold)
  → Interactive review (if -i) or report for manual review

Similarity < 85%
  → Keep as unique entry
```

## Output Example

```
======================================================================
Results:
======================================================================
Exact duplicates found: 45

🔴 PASSWORD MISMATCHES: 3

Same URL/username but different passwords:
----------------------------------------------------------------------

1. URL:      https://github.com
   Username: myusername
   Firefox password:   newPassword2024
   Bitwarden password: oldPassword2023
   Firefox last changed: 2024-12-15 14:30:22
   ⚠ Firefox version may be newer - review manually!

======================================================================
Keeping 85 Firefox entries (including fuzzy matches)

Writing filtered passwords to: firefox_filtered.csv

✓ Done! Created firefox_filtered.csv
  - Original Firefox entries: 150
  - Exact duplicates removed: 45
  - Password mismatches (review!): 3
  - Fuzzy auto-duplicates (high similarity): 12
  - Fuzzy duplicates (user confirmed): 5
  - Total entries in output: 85
```

## Use Cases

1. **Migrating to Bitwarden** - Clean up Firefox passwords before importing remaining entries
2. **Deduplication** - Remove passwords already stored in Bitwarden
3. **Password Audit** - Identify passwords that differ between Firefox and Bitwarden
4. **Sync Verification** - Ensure Bitwarden has your latest passwords

## Security Notes

- ⚠️ **CSV files contain plaintext passwords** - Handle with care
- Delete CSV exports after use
- Don't commit CSV files to version control
- The script runs locally and doesn't send data anywhere

## CSV Format Requirements

### Firefox CSV
Expected columns: `url`, `username`, `password`, `httpRealm`, `formActionOrigin`, `guid`, `timeCreated`, `timeLastUsed`, `timePasswordChanged`

### Bitwarden CSV
Expected columns: `folder`, `favorite`, `type`, `name`, `notes`, `fields`, `reprompt`, `login_uri`, `login_username`, `login_password`, `login_totp`

## Troubleshooting

**"Error: Firefox CSV file not found"**
- Check the file path is correct
- Use absolute paths if relative paths don't work

**"Error: Auto-threshold must be >= threshold"**
- The auto-threshold (-a) must be higher than the fuzzy threshold (-t)
- Default values: -t 0.85 -a 0.95

**Too many/few fuzzy matches**
- Adjust thresholds: `-t 0.90` for stricter matching
- Use `--no-fuzzy` to disable fuzzy matching entirely

## Examples

### Example 1: Conservative Approach
```bash
# Only remove very confident matches, review everything else
python merge_passwords.py firefox.csv bitwarden.csv -i -t 0.90 -a 0.98
```

### Example 2: Aggressive Deduplication
```bash
# Remove more aggressively, less manual review
python merge_passwords.py firefox.csv bitwarden.csv -t 0.80 -a 0.88
```

### Example 3: Manual Review Only
```bash
# Don't auto-remove anything, just report
python merge_passwords.py firefox.csv bitwarden.csv -a 1.0
```

## License

This script is provided as-is for personal use. Feel free to modify and distribute.

## Contributing

Suggestions and improvements are welcome! This is a utility script designed to solve a specific problem - if you have ideas for enhancements, feel free to fork and modify.
