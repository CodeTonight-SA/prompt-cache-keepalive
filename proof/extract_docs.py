#!/usr/bin/env python3
"""Extract visible text from the fetched Anthropic prompt-caching docs page."""
from html.parser import HTMLParser
import re

class T(HTMLParser):
    def __init__(self):
        super().__init__(); self.skip = 0; self.out = []
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "header", "footer"): self.skip += 1
        if tag in ("p", "div", "li", "h1", "h2", "h3", "h4", "pre", "tr", "br"): self.out.append("\n")
    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "header", "footer") and self.skip: self.skip -= 1
    def handle_data(self, d):
        if not self.skip: self.out.append(d)

t = T()
t.feed(open("proof/sources/anthropic_prompt_caching.html", encoding="utf-8", errors="replace").read())
txt = "".join(t.out)
txt = re.sub(r"[ \t]+", " ", txt)
txt = re.sub(r"\n{3,}", "\n\n", txt)
open("proof/sources/anthropic_prompt_caching.txt", "w", encoding="utf-8").write(txt)
q1 = "Cached entries have a minimum lifetime of 5 minutes (standard) or 1 hour (extended)"
q2 = "Check that calls are made within the cache lifetime (5 minutes by default)"
print("chars:", len(txt), "| q1:", q1 in txt, "| q2:", q2 in txt)
