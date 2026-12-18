# Document conversion

PDF to Word reconstructs editable paragraphs using the PDF's text positions,
font sizes, font names, colors, bold and italic styling. It attempts to infer
headings, alignment, columns and tables, and includes embedded images.
Different page sizes are retained using Word sections.

PDF to Markdown preserves heading levels and emphasis where detectable and
converts detected tables. Markdown and HTML to Word retain common headings,
lists, tables and inline formatting. Word to HTML and PDF retain common
paragraph and run formatting.

Scanned pages are processed with PyMuPDF OCR when English Tesseract data is
available. Otherwise the page image is retained in Word. Word to PDF uses
LibreOffice when installed and falls back to the built-in renderer.

PDFs describe fixed page positions, while Word reflows text. Complex layouts,
unavailable fonts, handwriting, and unusual tables may need manual adjustment.
Plain text cannot retain typography. Markdown supports structure and emphasis,
with limited support for alignment and font styling.
