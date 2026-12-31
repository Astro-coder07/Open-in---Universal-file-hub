# Open in Android — Phase 3: PDF & Document Studio

## Added in this source increment

- Short, context-sensitive action menu: popular actions first, `More tools` for the rest.
- Image format conversion choices moved into a submenu; existing image actions remain available.
- PDF operations powered by PDFBox-Android and run locally:
  - Merge two or more PDFs shared together to Open in.
  - Split a PDF into one-page PDF files.
  - Rotate all pages in PDF files by 90 degrees.
  - Extract text from text-based PDFs into TXT.
  - Convert extracted PDF text to HTML or Markdown.
- Document operations:
  - Extract text from DOCX, TXT, Markdown, HTML and text-based PDF.
  - Convert TXT/Markdown/HTML/DOCX-extracted text to TXT, HTML, Markdown or PDF.
  - Outputs are written to Downloads/OpenIn.

## Important supported-format limits

This is not arbitrary format-to-format conversion. The implemented document conversion path preserves text, not full DOCX layout, tables, images, fonts or pagination. PDF text extraction does not perform OCR on scanned/image-only PDFs. DOCX support is text extraction from `word/document.xml`; legacy DOC is not supported. PDF merging requires multiple PDFs to be shared in one Android share action. These constraints are surfaced rather than silently pretending unsupported conversion works.

## Build dependency

The Android app adds `com.tom-roush:pdfbox-android:2.0.27.0` from Maven Central. The first Gradle sync/build needs internet to download this dependency. PDF processing itself runs on-device after installation.

## Build

Open `android` in Android Studio, sync Gradle, then run:

```powershell
.\gradlew.bat clean assembleDebug
```

The generated APK is `android\app\build\outputs\apk\debug\app-debug.apk`.

This source package has not been built on a Windows Android SDK in this environment; perform a fresh Gradle build before treating it as verified.
