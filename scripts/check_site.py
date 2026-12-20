"""Check the exact Pages artifact for missing or wrong-language destinations."""

import argparse
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup


def check_site(output):
    output = output.resolve()
    pages = {}
    references = []
    pdfs = set()
    for source in output.rglob("*.html"):
        page = BeautifulSoup(source.read_text(encoding="utf-8"), "html.parser")
        language = page.html["lang"]
        ids = [tag["id"] for tag in page.select("[id]")]
        if len(set(ids)) != len(ids):
            raise ValueError(f"Duplicate HTML ids on {source}")
        pages[source] = (language, set(ids))
        if page.main:
            if not (page.select_one("details#report-language") and page.select_one("a.pdf[download]")):
                raise ValueError(f"Missing report controls on {source}")
            if len(page.select(".dates a[aria-current]")) != 1:
                raise ValueError(f"Expected exactly one selected report on {source}")
            for anchor in page.select(".dates a"):
                log = page.find(id=anchor.get("aria-describedby"))
                if log is None or not log.get_text(strip=True):
                    raise ValueError(f"Missing research log for {anchor.text} on {source}")
        for tag in page.select("[href], [src], [poster]"):
            for key in ("src", "poster", "href"):
                if key not in tag.attrs:
                    continue
                url = urlsplit(tag[key])
                if url.scheme in ("https", "http", "mailto", "data"):
                    continue
                if url.scheme or url.netloc or url.path.startswith("/"):
                    raise ValueError(f"Non-portable URL {tag[key]} on {source}")
                path = (source.parent / unquote(url.path)).resolve() if url.path else source
                if not path.is_relative_to(output) or not path.is_file():
                    raise ValueError(f"Missing local file {tag[key]} on {source}")
                if path.suffix == ".pdf":
                    pdfs.add(path)
                if path.suffix == ".html":
                    references.append((path, tag.get("hreflang", language), unquote(url.fragment), source))

    for page, language, anchor, source in references:
        actual_language, ids = pages[page]
        if language != actual_language:
            raise ValueError(f"Language mismatch from {source} to {page}")
        if anchor and anchor not in ids:
            raise ValueError(f"Missing section {anchor} on {page}, linked from {source}")
    for path in pdfs:
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError(f"Invalid PDF file {path}")
    if not (output / "index.html" in pages and output / "index.zh-CN.html" in pages and pdfs):
        raise ValueError("Expected both homepages and their PDF downloads.")
    return len(pages), len(references), len(pdfs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    checked = check_site(parser.parse_args().output)
    print("Verified %d HTML files, %d local page references and %d PDFs." % checked)
