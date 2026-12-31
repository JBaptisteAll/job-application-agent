"""The elements that are open at one point of a page (issue #139).

HTML lets a page leave out some end tags: a `<li>` ends the one before it, and
the end of a list ends its last `<li>`. A reader that waits for `</li>` takes
the rest of the page for the inside of a hidden element, and loses it without a
word. These rules are the ones of the browsers, for the elements that an offer
uses: what a visitor sees is what is read. Tables with misplaced content and
broken forms are left out.
"""

from dataclasses import dataclass

HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Their start ends an open paragraph.
END_A_PARAGRAPH = HEADINGS | {
    "address", "article", "aside", "blockquote", "center", "dd", "details",
    "dialog", "dir", "div", "dl", "dt", "fieldset", "figcaption", "figure",
    "footer", "form", "header", "hgroup", "hr", "li", "main", "menu", "nav",
    "ol", "p", "pre", "search", "section", "summary", "table", "ul",
}  # fmt: skip
TABLE_ROWS = {"tbody", "thead", "tfoot"}
CELLS = {"td", "th", "caption"}
# Nothing outside these elements is ended by what happens inside them.
WALLS = CELLS | {"html", "table", "template", "object", "marquee", "applet"}
# An inline end tag, such as `</span>`, never ends one of these.
BLOCKS = END_A_PARAGRAPH | TABLE_ROWS | WALLS | {
    "body", "button", "head", "iframe", "noscript", "script", "select",
    "style", "textarea", "title", "tr",
}  # fmt: skip
# A browser opens these again after the paragraph that held them.
FORMATTING = {
    "a", "b", "big", "code", "em", "font", "i", "nobr", "s", "small",
    "strike", "strong", "tt", "u",
}  # fmt: skip
# For each start tag: the open elements that it ends, and where to stop.
ENDED_BY = {
    "li": ({"li"}, BLOCKS - {"address", "div", "p"}),
    **dict.fromkeys(("dd", "dt"), ({"dd", "dt"}, BLOCKS - {"address", "div", "p"})),
    **dict.fromkeys(CELLS, (CELLS, {"table", "template"})),
    "tr": ({"tr"} | CELLS, {"table", "template"}),
    **dict.fromkeys(TABLE_ROWS, (TABLE_ROWS | CELLS, {"table", "template"})),
    "option": ({"option"}, WALLS | {"select"}),
}


@dataclass
class Element:
    tag: str
    skipped: bool = False
    hidden: bool = False


class OpenElements:
    """The open elements, from the page itself to the innermost one."""

    def __init__(self) -> None:
        self.stack: list[Element] = []

    @property
    def skipped(self) -> bool:
        return any(element.skipped for element in self.stack)

    @property
    def hidden(self) -> bool:
        return any(element.hidden for element in self.stack)

    @property
    def innermost(self) -> str:
        return self.stack[-1].tag if self.stack else ""

    def start(self, tag: str, skipped: bool = False, hidden: bool = False) -> None:
        """Open an element, after ending the ones that its start tag ends."""
        self.before(tag)
        if tag in ("html", "body") and self.find({tag}, set()) is not None:
            return
        self.stack.append(Element(tag, skipped, hidden))

    def before(self, tag: str) -> None:
        """End what the start of `tag` ends: a paragraph, the former `<li>`…"""
        if tag in ENDED_BY:
            ended, walls = ENDED_BY[tag]
            # The outermost one: a new row ends the cell and the row.
            while (index := self.find(ended, walls)) is not None:
                self.cut(index)
        if tag in END_A_PARAGRAPH:
            index = self.find({"p"}, WALLS | {"button"})
            if index is not None:
                self.cut(index)
        if tag in HEADINGS and self.innermost in HEADINGS:
            self.cut(len(self.stack) - 1)
        if tag == "a":
            self.end("a")

    def end(self, tag: str) -> None:
        """Close an element, and the ones left open inside it."""
        if tag in ("html", "body"):
            return  # What follows is still shown inside the page.
        if tag in FORMATTING:
            self.end_formatting(tag)
            return
        if tag in HEADINGS:
            index = self.find(HEADINGS, WALLS)
        elif tag in CELLS | TABLE_ROWS | {"tr", "table"}:
            index = self.find({tag}, {"table", "template"} - {tag})
        elif tag == "li":
            index = self.find({tag}, WALLS | {"ol", "ul"})
        elif tag in BLOCKS:
            index = self.find({tag}, WALLS - {tag})
        else:
            index = self.find({tag}, BLOCKS)
        if index is not None:
            self.cut(index)

    def end_formatting(self, tag: str) -> None:
        """Close `<b>`, and what is inside it as far as the next block."""
        index = self.find({tag}, WALLS)
        if index is None:
            return
        end = index + 1
        while end < len(self.stack) and self.stack[end].tag not in BLOCKS:
            end += 1
        inside = self.stack[index + 1 : end]
        self.stack[index:end] = [e for e in inside if e.tag in FORMATTING and e.hidden]

    def find(self, tags: set[str], walls: set[str]) -> int | None:
        """The place of the innermost element of `tags`, not beyond a wall."""
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag in tags:
                return index
            if self.stack[index].tag in walls:
                return None
        return None

    def cut(self, index: int) -> None:
        """Close the element at `index`, with everything inside it."""
        inside = self.stack[index + 1 :]
        wall = self.stack[index].tag in WALLS
        del self.stack[index:]
        for element in inside:
            if wall or element.tag in WALLS:
                break
            if element.tag in FORMATTING and element.hidden:
                self.stack.append(element)
