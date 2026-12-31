"""Find supported post links in message text."""

import re
from dataclasses import dataclass
from html import unescape

X = "x"
INSTAGRAM = "instagram"
XIAOHONGSHU = "xiaohongshu"

# Matching whole hosts keeps out lookalikes such as netflix.com.
_LINK = re.compile(
    r"(?<![\w./@-])(?:https?://)?(?:"
    r"(?:(?:www|mobile|m)\.)?(?:twitter|x)\.com/(?:i/web|\w+)/status(?:es)?/(?P<tweet>\d+)"
    r"|(?:www\.)?instagram\.com/(?!share/)(?:[\w.]+/)?(?P<kind>p|reels?|tv)/(?P<post>[\w-]+)"
    r"|(?:www\.)?instagram\.com/share/(?P<share>(?:(?:p|reels?)/)?[\w-]+)"
    r"|(?P<note>(?:www\.)?(?:xiaohongshu|rednote)\.com/(?:explore|discovery/item)/[0-9a-f]+"
    r"(?:\?[\w.~%&=+/@:-]*)?)"
    r"|(?P<short>(?:xhslink\.(?:com|cn)|r\.rednote\.com)/[A-Za-z0-9]+(?:/[A-Za-z0-9]+)*)"
    r")",
    re.IGNORECASE | re.ASCII,
)


@dataclass(frozen=True)
class Link:
    platform: str
    url: str


def find_links(text: str) -> list[Link]:
    """Return supported links in order, without duplicates or tracking parameters."""
    links = []
    for match in _LINK.finditer(unescape(text).replace(r"\/", "/")):
        if match["tweet"]:
            links.append(Link(X, f"https://x.com/i/status/{match['tweet']}"))
        elif match["post"]:
            kind = "reel" if match["kind"].lower().startswith("reel") else "p"
            links.append(Link(INSTAGRAM, f"https://www.instagram.com/{kind}/{match['post']}/"))
        elif match["share"]:
            links.append(Link(INSTAGRAM, f"https://www.instagram.com/share/{match['share']}"))
        else:
            # Xiaohongshu needs the token in the query.
            links.append(Link(XIAOHONGSHU, "https://" + (match["note"] or match["short"])))
    return list(dict.fromkeys(links))
