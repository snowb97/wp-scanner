"""List every https: link exposed by a WordPress site's media REST endpoint."""

import html
import json
import re
import sys
import time
from pathlib import Path

import requests

OUTPUT_FILE = Path("output.txt")

# The WordPress REST API returns at most 100 items per page.
PER_PAGE = 100

# Hard stop in case a server keeps answering forever.
MAX_PAGES = 1000

# How many times to wait and retry when the server rate-limits us (HTTP 429).
MAX_RETRIES = 5

# A link starts with "https:" and runs until a whitespace, quote, bracket or angle bracket.
URL_PATTERN = re.compile(r"https:[^\s\"'<>()\[\]{}]+")

# Punctuation that often sticks to the end of a link in plain text.
TRAILING_PUNCTUATION = ".,;:!?"


def get_with_retry(url: str, params: dict) -> requests.Response:
    """GET a URL, waiting and retrying when the server answers HTTP 429."""
    for attempt in range(MAX_RETRIES + 1):
        response = requests.get(url, params=params, timeout=10)
        if response.status_code != 429 or attempt == MAX_RETRIES:
            return response
        retry_after = response.headers.get("Retry-After", "")
        delay = int(retry_after) if retry_after.isdigit() else 2 ** (attempt + 1)
        print(f"Rate limited, retrying in {delay}s...")
        time.sleep(delay)
    return response


def fetch_media_pages(base_url: str, raw_file: Path) -> list:
    """Fetch every page of /wp-json/wp/v2/media and return all media items.

    Each raw JSON response is also appended to raw_file, one response per line.
    """
    endpoint = f"{base_url.rstrip('/')}/wp-json/wp/v2/media"
    raw_file.write_text("", encoding="utf-8")

    items = []
    seen_ids = set()
    total_pages = None
    page = 1

    while page <= MAX_PAGES:
        try:
            response = get_with_retry(endpoint, {"page": page, "per_page": PER_PAGE})
        except requests.exceptions.RequestException as e:
            print(f"Error on page {page}: {e}")
            break

        # WordPress answers 400 (rest_post_invalid_page_number) past the last page.
        if response.status_code in (400, 404):
            break
        if not response.ok:
            print(f"Error on page {page}: HTTP {response.status_code}")
            break

        try:
            data = response.json()
        except ValueError:
            # Not JSON: the REST API is probably disabled or blocked.
            print(f"Page {page} is not JSON, stopping.")
            break

        if not isinstance(data, list) or not data:
            break

        # Stop if the server ignores the page parameter and keeps sending the same items.
        new_items = [item for item in data if item.get("id") not in seen_ids]
        if not new_items:
            print(f"Page {page} only repeats earlier items, stopping.")
            break

        seen_ids.update(item.get("id") for item in new_items)
        items.extend(new_items)

        with raw_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False) + "\n")

        if total_pages is None:
            header = response.headers.get("X-WP-TotalPages", "")
            total_pages = int(header) if header.isdigit() else None

        suffix = f"/{total_pages}" if total_pages else ""
        print(f"Page {page}{suffix} written ({len(new_items)} items)")

        if total_pages is not None and page >= total_pages:
            break
        page += 1

    print(f"Done: {len(items)} media items written to {raw_file}")
    return items


def iter_strings(value):
    """Yield every string found anywhere in a parsed JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from iter_strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_strings(child)


def extract_urls(data) -> list[str]:
    """Return every unique https: link found in the JSON data, in order of appearance."""
    urls = []
    seen = set()
    for text in iter_strings(data):
        # HTML fields (description, caption) encode "&" as "&amp;" inside links.
        text = html.unescape(text)
        for match in URL_PATTERN.finditer(text):
            url = match.group(0).rstrip(TRAILING_PUNCTUATION)
            if url not in seen:
                seen.add(url)
                urls.append(url)
    return urls


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python scanner.py <url> <raw_output.txt>")
        print("URL FORMAT : https://URL/")
        sys.exit(1)

    base_url = sys.argv[1]
    raw_file = Path(sys.argv[2])

    items = fetch_media_pages(base_url, raw_file)
    urls = extract_urls(items)

    OUTPUT_FILE.write_text("\n".join(urls) + ("\n" if urls else ""), encoding="utf-8")
    print(f"{len(urls)} link(s) written to {OUTPUT_FILE}.")


if __name__ == "__main__":
    main()
