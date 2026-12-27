"""The properties of a Word file, also copied in its PDF (issue #122).

Word and PDF readers show them to anyone who opens the file. The templates
were made with python-docx, which leaves its own name as the author, a comment,
a date of 2013 and a preview image: a recruiter must not find them in a CV.
"""

from datetime import UTC, datetime

from docxtpl import DocxTemplate

_THUMBNAIL = "/metadata/thumbnail"


def set_properties(template: DocxTemplate, author: str, title: str) -> None:
    """Name `author` and `title` in the rendered `template`, before it is saved."""
    # Never `get_docx()` here: it loads the empty template again.
    document = template.docx
    properties = document.core_properties
    properties.author = author
    properties.last_modified_by = author
    properties.title = title
    properties.comments = ""
    properties.created = properties.modified = datetime.now(UTC)
    relations = document.part.package.rels
    for key in [k for k, rel in relations.items() if rel.reltype.endswith(_THUMBNAIL)]:
        del relations[key]
