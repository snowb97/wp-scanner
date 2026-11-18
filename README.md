# wpscanner

A small Python tool that lists every media file (images, PDFs, videos, …) a WordPress site exposes publicly through its REST API.

## How it works

WordPress ships with a REST API that is enabled by default. One of its endpoints, `/wp-json/wp/v2/media`, returns JSON metadata for the files uploaded to the site's media library, including their URLs. The API returns results in pages, so a single request does not cover the whole library.

wpscanner works in two steps:

1. **Collect the raw data**
   The script requests the media endpoint page by page, starting at page 1, with 100 items per page (the API maximum). It appends each JSON response to a text file, one response per line. It stops when:
   - it has read the last page announced by the `X-WP-TotalPages` header,
   - the server answers `400` or `404` (no more pages),
   - the response is an empty list, or is not JSON (REST API disabled or blocked),
   - a page only contains items already seen (the server ignores the `page` parameter),
   - an HTTP or network error occurs (timeout, connection refused, …), or
   - it reaches a safety limit of 1000 pages.

   If the server rate-limits the scan (`429 Too Many Requests`), the script waits and retries, up to 5 times. It uses the `Retry-After` header when the server sends one.

2. **Extract the links**
   The script walks through the parsed JSON and pulls out every `https:` link found in any field, including links inside HTML fields such as descriptions and captions:
   - It decodes HTML entities (`&amp;` becomes `&`).
   - It matches links with a regular expression that stops at whitespace, quotes, brackets and angle brackets.
   - It strips trailing punctuation (`.,;:!?`).
   - It drops duplicates and keeps the first occurrence of each link, in order of appearance.

   The final list goes to `output.txt`, one URL per line.

```
WordPress site ──► /wp-json/wp/v2/media?page=N ──► raw JSON file ──► URL extraction ──► output.txt
```

## Files

| File | Role |
|------|------|
| `scanner.py` | Main script: fetches every page of the media endpoint, then extracts the links. |
| `input.txt` | Raw JSON collected from the API. |
| `output.txt` | Final list of extracted URLs. |

## Requirements

- Python 3.9+
- [`requests`](https://pypi.org/project/requests/)

```bash
pip install requests
```

## Usage

```bash
python scanner.py https://example.com/ input.txt
```

- The first argument is the base URL of the WordPress site. It **must end with a trailing slash** (`https://example.com/`).
- The second argument is the file where the raw JSON responses are saved. The script empties this file before it starts.
- The extracted links are written to `output.txt`.

## Notes

- The tool only reads data that the site already serves publicly. Sites that turn off or restrict the REST API will return nothing.
- Only `https:` links are extracted. Plain `http:` links are ignored.
- Use this tool only on sites you own or have permission to scan.
