import fitz


PASSWORD_PROTECTED_PDF_MESSAGE = "This PDF is password-protected. Unlock it first."
DAMAGED_PDF_MESSAGE = "This file appears to be damaged."


class PDFOpenError(ValueError):
    """A PDF could not be opened safely for the requested operation."""


def open_pdf_checked(data: bytes, *, allow_encrypted: bool = False) -> fitz.Document:
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except (fitz.EmptyFileError, fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise PDFOpenError(DAMAGED_PDF_MESSAGE) from exc

    try:
        if doc.needs_pass or doc.is_encrypted:
            if allow_encrypted:
                return doc
            raise PDFOpenError(PASSWORD_PROTECTED_PDF_MESSAGE)
        page_count = doc.page_count
        if page_count == 0:
            raise PDFOpenError(DAMAGED_PDF_MESSAGE)
        for page_number in range(page_count):
            doc.load_page(page_number)
    except PDFOpenError:
        doc.close()
        raise
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        doc.close()
        raise PDFOpenError(DAMAGED_PDF_MESSAGE) from exc
    return doc
