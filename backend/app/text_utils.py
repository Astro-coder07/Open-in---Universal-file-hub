def decode_text(data: bytes, *, allow_truncated: bool = False) -> str:
    """Decode common text encodings and reject data that looks binary."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as utf8_error:
        if (
            allow_truncated
            and utf8_error.reason == "unexpected end of data"
            and utf8_error.end == len(data)
        ):
            text = data[:utf8_error.start].decode("utf-8-sig")
        elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
            try:
                text = data.decode("utf-16")
            except UnicodeDecodeError as utf16_error:
                if (
                    allow_truncated
                    and utf16_error.reason == "unexpected end of data"
                    and utf16_error.end == len(data)
                ):
                    text = data[:utf16_error.start].decode("utf-16")
                else:
                    raise ValueError(
                        "Text file bytes could not be decoded as UTF-8, UTF-16, or Windows-1252."
                    ) from utf16_error
        else:
            try:
                text = data.decode("cp1252")
            except UnicodeDecodeError as cp1252_error:
                raise ValueError(
                    "Text file bytes could not be decoded as UTF-8, UTF-16, or Windows-1252."
                ) from cp1252_error

    controls = sum(
        (ord(char) < 32 and char not in "\t\n\r\f")
        or 0x7F <= ord(char) <= 0x9F
        for char in text
    )
    if "\x00" in text or (text and controls / len(text) > 0.01):
        raise ValueError("File content is binary, not text.")
    return text
