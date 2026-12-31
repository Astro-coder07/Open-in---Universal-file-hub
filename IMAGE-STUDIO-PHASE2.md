# Open in Android — Image Studio Phase 2

This increment extends the native Java image toolset. All listed operations process the selected image URI locally on the Android device.

## Image actions

- Compress (JPEG output, reduced dimensions and quality)
- Convert to JPG
- Convert to PNG
- Convert to WebP
- Convert image collection to PDF
- Resize to 50%
- Rotate 90 degrees clockwise
- Center-crop to a square
- Grayscale
- Flip horizontally

Edited raster outputs are saved under `Pictures/OpenIn`. Image-to-PDF output is saved under `Download/OpenIn`.

## Important scope notes

This is not the complete Open in feature set. PDF editing, document editing, OCR, privacy redaction, local AI, audio and video are not implemented by this increment. The website README states that OCR, background removal and media processing currently use server resources; they require separate on-device engines/models before they can honestly be called offline.

The current Android app still needs a full Android Studio build and physical-device regression test after integrating this increment. No build success is claimed here.
