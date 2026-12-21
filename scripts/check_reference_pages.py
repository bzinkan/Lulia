"""Compare the read-only page links with the exact adopted PDFs before an update."""
from hashlib import sha256
from pathlib import Path
import argparse

from scripts.standards_ngss import _boxes, _entries
from scripts.standards_vermont_social import _indicators, _PAGES
from src.lms_agents.tools.standards_sources import PUBLICATIONS, canonical_code
from src.lms_agents.tools.standards_reference_pages import reference_pages


def _codes(name, body):
    if name == "vt-social-2017":
        import pymupdf

        with pymupdf.open(stream=body, filetype="pdf") as doc:
            for page in _PAGES:
                blocks = [b[4] for b in doc[page - 1].get_text("blocks")]
                for _, code, _ in _indicators(page, blocks):
                    yield canonical_code(code), page
    else:
        for page, lines in _boxes(body):
            for code, _, _ in _entries(lines):
                yield code, page


def check(directory):
    for name in ("vt-social-2017", "ct-ngss-2015"):
        source = PUBLICATIONS[name]
        body = (directory / (name + ".pdf")).read_bytes()
        if sha256(body).hexdigest() != source.sha256:
            raise ValueError(f"Unexpected PDF for {name}")
        codes = set().union(*source.codes.values())
        pairs = list(_codes(name, body))
        if not pairs or len(pairs) != len(codes) or dict(pairs) != reference_pages(source.sha256, codes):
            raise ValueError(f"Check PDF pages for {name}")
        print(name, len(pairs), "locations confirmed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check(parser.parse_args().directory)
