"""Fetch Google Slides page thumbnails (as Google actually renders them) to verify
layout/fit. python -m scripts.thumb_slides <presentationId> <idx,idx,...>
"""
import sys
import urllib.request

from src.lms_agents.tools.google_library_auth import get_library_services

OUT = "C:/Users/zinka/plansample"


def main():
    pid = sys.argv[1]
    idxs = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else [3, 4]
    _, slides = get_library_services()
    pres = slides.presentations().get(presentationId=pid).execute()
    pages = pres.get("slides", [])
    for idx in idxs:
        if idx >= len(pages):
            continue
        oid = pages[idx]["objectId"]
        thumb = slides.presentations().pages().getThumbnail(
            presentationId=pid, pageObjectId=oid,
            thumbnailProperties_thumbnailSize="LARGE").execute()
        url = thumb["contentUrl"]
        dest = f"{OUT}/thumb_{idx}.png"
        urllib.request.urlretrieve(url, dest)
        print("saved", dest)


if __name__ == "__main__":
    main()
