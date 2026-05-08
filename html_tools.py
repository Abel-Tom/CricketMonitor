from __future__ import annotations

import html
from html.parser import HTMLParser
from urllib.parse import urljoin


class TextLinkParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.text_parts: list[str] = []
        self.links: list[dict[str, str]] = []
        self._href_stack: list[str | None] = []
        self._current_link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "section"}:
            self.text_parts.append("\n")
        if tag == "a":
            href = dict(attrs).get("href")
            self._href_stack.append(href)
            self._current_link_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href_stack:
            href = self._href_stack.pop()
            label = normalize_space(" ".join(self._current_link_text))
            if href and label:
                self.links.append({"url": urljoin(self.base_url, href), "text": label})
            self._current_link_text = []
        if tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "section"}:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        text = html.unescape(data)
        self.text_parts.append(text)
        if self._href_stack:
            self._current_link_text.append(text)

    @property
    def text(self) -> str:
        return normalize_lines("".join(self.text_parts))


def parse_text_and_links(markup: str, base_url: str) -> tuple[str, list[dict[str, str]]]:
    parser = TextLinkParser(base_url)
    parser.feed(markup)
    return parser.text, parser.links


def normalize_space(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").split())


def normalize_lines(value: str) -> str:
    lines = [normalize_space(line) for line in value.splitlines()]
    return "\n".join(line for line in lines if line)
