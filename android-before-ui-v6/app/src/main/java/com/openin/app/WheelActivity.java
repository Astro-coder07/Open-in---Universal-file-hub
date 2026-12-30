package com.openin.app;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.graphics.pdf.PdfDocument;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.media.MediaMetadataRetriever;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.ArrayList;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;
import java.util.zip.Deflater;
import java.util.HashSet;
import java.util.regex.Pattern;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDPage;
import com.tom_roush.pdfbox.multipdf.PDFMergerUtility;
import com.tom_roush.pdfbox.text.PDFTextStripper;
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader;
import com.tom_roush.pdfbox.rendering.PDFRenderer;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;
import com.google.android.gms.tasks.Tasks;
import java.util.regex.Matcher;

public class WheelActivity extends Activity {
    private final ArrayList<Uri> inputs = new ArrayList<>();
    private final ArrayList<Uri> outputs = new ArrayList<>();
    private boolean busy;
    private boolean subPage;
    private static final String BUILD_LABEL = "Open-In Android v7.2 · video routing fix";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        PDFBoxResourceLoader.init(getApplicationContext());
        Intent in = getIntent();
        if (Intent.ACTION_SEND.equals(in.getAction())) {
            Uri u = in.getParcelableExtra(Intent.EXTRA_STREAM);
            if (u == null && in.getClipData() != null && in.getClipData().getItemCount() > 0) {
                u = in.getClipData().getItemAt(0).getUri();
            }
            if (u != null) inputs.add(u);
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(in.getAction())) {
            ArrayList<Uri> list = in.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (list != null) inputs.addAll(list);
        }
        if (inputs.isEmpty()) showStart(); else showWheel();
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private TextView pill(String text, int color, View.OnClickListener click) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(Color.WHITE);
        t.setTextSize(14);
        t.setGravity(Gravity.CENTER);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(48));
        bg.setStroke(dp(1), 0x665B93FF);
        t.setBackground(bg);
        t.setPadding(dp(8), dp(8), dp(8), dp(8));
        t.setOnClickListener(click);
        return t;
    }

    private LinearLayout column() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(24), dp(24), dp(24), dp(24));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(box);
        FrameLayout frame = new FrameLayout(this);
        frame.addView(new ParticleView(this));
        frame.addView(scroll);
        setContentView(frame);
        return box;
    }

    private void addRow(LinearLayout box, View v) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(260), -2);
        p.topMargin = dp(12);
        box.addView(v, p);
    }

    private TextView label(String text) {
        TextView t = pill(text, 0xE6070B14, null);
        t.setClickable(false);
        t.setMaxLines(4); t.setEllipsize(android.text.TextUtils.TruncateAt.END); t.setHorizontallyScrolling(false);
        return t;
    }

    private void showStart() {
        LinearLayout box = column();
        addRow(box, label("Share a file to Open in, or choose a file here."));
        addRow(box, pill("Choose files", 0xFF1766F0, v -> {
            Intent pick = new Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
                    .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            startActivityForResult(pick, 1);
        }));
        addRow(box, pill("Close", 0xE6141A26, v -> finish()));
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (result != RESULT_OK || data == null) return;
        inputs.clear();
        outputs.clear();
        ClipData clip = data.getClipData();
        if (clip != null) {
            for (int i = 0; i < clip.getItemCount(); i++) inputs.add(clip.getItemAt(i).getUri());
        } else if (data.getData() != null) inputs.add(data.getData());
        if (!inputs.isEmpty()) showWheel();
    }

    private String inputMime() {
        if (inputs.isEmpty()) return "application/octet-stream";
        Uri uri = inputs.get(0);
        // Some document providers return a generic or incorrect MIME type. Prefer
        // the real display-name extension for known formats, then fall back to MIME.
        String name = displayName(uri).toLowerCase(Locale.ROOT);
        String extMime = mimeFromExtension(name);
        if (extMime != null) return extMime;
        String mime = getContentResolver().getType(uri);
        if (mime != null && !mime.trim().isEmpty()) return mime.toLowerCase(Locale.ROOT);
        return "application/octet-stream";
    }

    private String mimeFromExtension(String name) {
        if (name.endsWith(".zip")) return "application/zip";
        if (name.endsWith(".mp4") || name.endsWith(".m4v") || name.endsWith(".mp4v")) return "video/mp4";
        if (name.endsWith(".mov") || name.endsWith(".qt")) return "video/quicktime";
        if (name.endsWith(".mkv")) return "video/x-matroska";
        if (name.endsWith(".webm")) return "video/webm";
        if (name.endsWith(".avi")) return "video/x-msvideo";
        if (name.endsWith(".3gp") || name.endsWith(".3gpp") || name.endsWith(".3g2")) return "video/3gpp";
        if (name.endsWith(".ts") || name.endsWith(".m2ts")) return "video/mp2t";
        if (name.endsWith(".mpg") || name.endsWith(".mpeg")) return "video/mpeg";
        if (name.endsWith(".ogv")) return "video/ogg";
        if (name.endsWith(".mp3")) return "audio/mpeg";
        if (name.endsWith(".m4a")) return "audio/mp4";
        if (name.endsWith(".aac")) return "audio/aac";
        if (name.endsWith(".wav")) return "audio/wav";
        if (name.endsWith(".flac")) return "audio/flac";
        if (name.endsWith(".ogg") || name.endsWith(".opus")) return "audio/ogg";
        if (name.endsWith(".pdf")) return "application/pdf";
        if (name.endsWith(".docx")) return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
        if (name.endsWith(".txt")) return "text/plain";
        if (name.endsWith(".md")) return "text/markdown";
        if (name.endsWith(".html") || name.endsWith(".htm")) return "text/html";
        if (name.endsWith(".png")) return "image/png";
        if (name.endsWith(".jpg") || name.endsWith(".jpeg")) return "image/jpeg";
        if (name.endsWith(".webp")) return "image/webp";
        return null;
    }

    private boolean isVideoInput() { return inputMime().toLowerCase(Locale.ROOT).startsWith("video/"); }
    private boolean isAudioInput() { return inputMime().toLowerCase(Locale.ROOT).startsWith("audio/"); }

    private String inputGroup() {
        String mime = inputMime();
        if (mime.startsWith("image/")) return "Images";
        if (mime.equals("application/pdf")) return "PDF document";
        if (mime.startsWith("audio/")) return "Audio";
        if (mime.startsWith("video/")) return "Video";
        if (mime.startsWith("text/")) return "Text document";
        if (mime.contains("word") || mime.contains("officedocument") || mime.contains("opendocument")) return "Office document";
        if (mime.equals("application/zip") || mime.contains("compressed") || mime.contains("archive")) return "Archive";
        return "File";
    }

    private void showWheel() {
        subPage = false;
        String group = inputGroup();
        if (isVideoInput()) group = "Video"; else if (isAudioInput()) group = "Audio";
        String[] actions;
        if (group.equals("Images")) actions = new String[]{"To PDF", "Compress", "Convert format", "Resize 50%", "More"};
        else if (group.equals("PDF document")) actions = new String[]{"To DOCX", "Extract text", "Rotate pages 90°", "More"};
        else if (group.equals("Text document") || group.equals("Office document")) actions = new String[]{"To PDF", "To DOCX", "To TXT", "More"};
        else if (group.equals("Audio")) actions = new String[]{"Audio details", "Trim first 30 seconds", "Audio to M4A (AAC only)", "More"};
        else if (group.equals("Video")) actions = new String[]{"Video details", "Extract audio", "Trim first 30 seconds", "More"};
        else if (group.equals("Archive")) actions = new String[]{"List archive contents", "Extract ZIP", "Create ZIP from selected files", "More"};
        else actions = new String[]{"Create ZIP from selected files"};
        showActionWheel(group, actions, false);
    }

    private void showActionWheel(String group, String[] actions, boolean morePage) {
        if (morePage) subPage = true;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setPadding(dp(18), dp(22), dp(18), dp(18));
        root.setBackgroundColor(Color.BLACK);
        TextView brand = new TextView(this);
        brand.setText("OPEN IN  /  " + group.toUpperCase(Locale.ROOT));
        brand.setTextColor(Color.rgb(238, 238, 238)); brand.setTextSize(12); brand.setLetterSpacing(.18f);
        brand.setGravity(Gravity.CENTER); root.addView(brand, new LinearLayout.LayoutParams(-1, dp(34)));
        TextView file = new TextView(this);
        file.setText(inputs.size() + (inputs.size()==1 ? " FILE READY" : " FILES READY") + "\n" + (inputs.isEmpty()?"Choose a file":displayName(inputs.get(0))));
        file.setTextColor(Color.WHITE); file.setTextSize(15); file.setGravity(Gravity.CENTER); file.setPadding(dp(8),dp(8),dp(8),dp(8));
        root.addView(file, new LinearLayout.LayoutParams(-1, dp(62)));
        ActionWheelView wheel = new ActionWheelView(actions, inputs.isEmpty() ? "Open in" : displayName(inputs.get(0)), (index) -> {
            String a = actions[index];
            if (a.equals("Back")) { showWheel(); return; }
            if (a.equals("More")) { if (group.contains("MORE TOOLS")) showWorkflowTools(); else showMoreWheel(group); return; }
            if (a.equals("Convert format")) { showImageFormats(); return; }
            if (a.equals("Convert document")) { showDocumentFormats(); return; }
            if (a.equals("To PDF") || a.equals("To DOCX") || a.equals("To TXT") || a.equals("To HTML") || a.equals("To Markdown")) { run(a); return; }
            run(a);
        });
        LinearLayout.LayoutParams wp = new LinearLayout.LayoutParams(-1, 0, 1f);
        wp.topMargin = dp(8); wp.bottomMargin = dp(8); root.addView(wheel, wp);
        TextView footer = new TextView(this);
        footer.setText("LOCAL PROCESSING  •  ORIGINAL FILE PRESERVED"); footer.setTextColor(0xFF7185A6); footer.setTextSize(10); footer.setGravity(Gravity.CENTER);
        root.addView(footer, new LinearLayout.LayoutParams(-1, dp(28)));
        LinearLayout controls = new LinearLayout(this); controls.setGravity(Gravity.CENTER); controls.setOrientation(LinearLayout.HORIZONTAL);
        TextView choose = smallControl("CHOOSE FILE", () -> pickFiles());
        TextView close = smallControl("CLOSE", () -> finish());
        controls.addView(choose, new LinearLayout.LayoutParams(0, dp(44), 1));
        controls.addView(close, new LinearLayout.LayoutParams(0, dp(44), 1));
        root.addView(controls, new LinearLayout.LayoutParams(-1, dp(48)));
        setContentView(root);
    }

    private TextView smallControl(String text, Runnable action) {
        TextView v = new TextView(this); v.setText(text); v.setTextColor(0xFFB8C8E4); v.setTextSize(11); v.setGravity(Gravity.CENTER);
        v.setOnClickListener(w -> action.run()); return v;
    }
    private void pickFiles() {
        Intent pick = new Intent(Intent.ACTION_GET_CONTENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        startActivityForResult(pick, 1);
    }

    private void showMoreWheel(String group) {
        String[] a;
        if (group.equals("Images")) a = new String[]{"Rotate 90°", "Crop square", "Grayscale", "Flip horizontal", "OCR image", "Remove image metadata", "More"};
        else if (group.equals("PDF document")) a = new String[]{"Merge PDFs (share 2+)", "OCR scanned PDF", "Remove PDF metadata", "To DOCX", "To HTML", "To Markdown", "Split into pages", "More"};
        else if (group.equals("Text document") || group.equals("Office document")) a = new String[]{"To HTML", "To Markdown", "Summarize text", "Clean text", "Suggest filename", "Back"};
        else if (group.equals("Audio")) a = new String[]{"Audio details", "Trim first 30 seconds", "Audio to M4A (AAC only)", "More"};
        else if (group.equals("Video")) a = new String[]{"Video details", "Extract audio", "Trim first 30 seconds", "More"};
        else a = new String[]{"List archive contents", "Extract ZIP", "Create ZIP from selected files", "More"};
        showActionWheel(group + " · MORE TOOLS", a, true);
    }

    private class ActionWheelView extends ParticleView {
        private static final int WHITE = Color.WHITE;
        private static final int[] TINTS = {
            Color.WHITE, Color.WHITE, Color.WHITE
        };
        private final String[] labels;
        private final String centerLabel;
        private final java.util.function.IntConsumer pick;
        private final float[] bx, by;
        private float radius;
        private int pressed = -1;
        private float downX, downY, angleOffset = 0;

        ActionWheelView(String[] labels, String centerLabel, java.util.function.IntConsumer pick) {
            super(WheelActivity.this);
            this.labels = labels;
            this.centerLabel = centerLabel == null ? "Open in" : centerLabel;
            this.pick = pick;
            bx = new float[labels.length];
            by = new float[labels.length];
        }

        @Override protected void onDraw(Canvas c) {
            super.onDraw(c);
            int n = labels.length;
            float cx = getWidth() / 2f, cy = getHeight() / 2f;
            float orbit = Math.min(getWidth(), getHeight()) * .36f;
            radius = n < 3 ? d * 46 : Math.min(d * 46, orbit * (float) Math.sin(Math.PI / n) - d * 3);
            cluster(c, cx, cy, orbit * .36f, WHITE, 420);
            text(c, centerLabel, cx, cy - d * 2, d * 15, Typeface.DEFAULT_BOLD);
            paint.setTextSize(d * 8); paint.setTextAlign(Paint.Align.CENTER); paint.setColor(0xFFBDBDBD);
            c.drawText("SWIPE TO BROWSE", cx, cy + d * 19, paint);
            for (int i = 0; i < n; i++) {
                double a = -Math.PI / 2 + 2 * Math.PI * i / n + angleOffset;
                bx[i] = cx + (float) Math.cos(a) * orbit;
                by[i] = cy + (float) Math.sin(a) * orbit;
                int tint = TINTS[i % 3];
                paint.setStyle(Paint.Style.FILL);
                paint.setColor(i == pressed ? 0xFF16336B : 0xE6000000);
                c.drawCircle(bx[i], by[i], radius, paint);
                cluster(c, bx[i], by[i], radius * .92f, tint, 130);
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(d);
                paint.setColor(tint);
                c.drawCircle(bx[i], by[i], radius, paint);
                text(c, labels[i], bx[i], by[i], Math.min(d * 11, radius * .28f), Typeface.DEFAULT_BOLD);
            }
        }

        private void text(Canvas c, String s, float x, float y, float size, Typeface face) {
            paint.setStyle(Paint.Style.FILL);
            paint.setTypeface(face);
            paint.setTextSize(size);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setColor(Color.WHITE);
            paint.setShadowLayer(d * 4, 0, 0, Color.BLACK);
            ArrayList<String> lines = new ArrayList<>();
            String line = "";
            for (String word : s.split(" ")) {
                String next = line.isEmpty() ? word : line + " " + word;
                if (!line.isEmpty() && paint.measureText(next) > radius * 1.7f) {
                    lines.add(line);
                    line = word;
                } else line = next;
            }
            lines.add(line);
            float top = y - (lines.size() - 1) * size * .6f + size * .35f;
            for (int i = 0; i < lines.size(); i++) c.drawText(lines.get(i), x, top + i * size * 1.2f, paint);
            paint.clearShadowLayer();
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            int hit = -1;
            for (int i = 0; i < labels.length; i++)
                if (Math.hypot(e.getX() - bx[i], e.getY() - by[i]) <= radius + d * 3) hit = i;
            int action = e.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) { downX = e.getX(); downY = e.getY(); pressed = hit; }
            else if (action == MotionEvent.ACTION_MOVE) {
                float dx = e.getX() - downX, dy = e.getY() - downY;
                if (Math.hypot(dx, dy) > d * 18) { angleOffset += dx / Math.max(d * 180f, 1f); pressed = -1; downX = e.getX(); downY = e.getY(); invalidate(); }
            }
            else if (action == MotionEvent.ACTION_UP) {
                int chosen = pressed;
                if (Math.hypot(e.getX() - downX, e.getY() - downY) > d * 18) chosen = -1;
                pressed = -1;
                if (chosen >= 0 && chosen == hit) {
                    performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
                    pick.accept(chosen);
                }
            } else if (action == MotionEvent.ACTION_CANCEL) pressed = -1;
            invalidate();
            return true;
        }
    }

    private void showImageFormats() { showActionWheel("IMAGE FORMAT", new String[]{"To JPG","To PNG","To WebP","Back"}, true); }
    private void showImageMore() { showMoreWheel("Images"); }
    private void showPdfMore() { showMoreWheel("PDF document"); }
    private void showDocumentFormats() { showActionWheel("DOCUMENT FORMAT", new String[]{"To PDF","To DOCX","To TXT","To HTML","To Markdown","Back"}, true); }
    private void showDocumentMore() { showMoreWheel("Text document"); }
    private void showMediaMore(boolean audio) { showMoreWheel(audio?"Audio":"Video"); }
    private void showArchiveMore() { showMoreWheel("Archive"); }
    private void showWorkflowTools() { showActionWheel("SMART WORKFLOWS", new String[]{"Summarize text","Clean text","Suggest filename","Workflow: Web image","Workflow: Share-ready document","Back"}, true); }

    @Override
    public void onBackPressed() {
        if (busy) return;
        if (subPage) showWheel(); else super.onBackPressed();
    }

    private void run(String action) {
        if (busy) return;
        busy = true;
        addRow(column(), label("Working…"));
        new Thread(() -> {
            String message;
            try {
                if (action.equals("To PDF") && inputMime().startsWith("image/")) message = makePdf();
                else if (action.equals("Compress") || action.equals("To JPG") || action.equals("To PNG") || action.equals("To WebP")) message = convert(action);
                else if (action.equals("Rotate 90°") || action.equals("Resize 50%") || action.equals("Crop square") || action.equals("Grayscale") || action.equals("Flip horizontal")) message = transform(action);
                else if (action.equals("OCR image")) message = ocrImages();
                else if (action.equals("OCR scanned PDF")) message = ocrPdfs();
                else if (action.equals("Remove image metadata")) message = stripImageMetadata();
                else if (action.equals("Audio details") || action.equals("Video details")) message = mediaDetails(action.startsWith("Audio"));
                else if (action.equals("Extract audio")) message = extractAudio();
                else if (action.equals("Trim first 30 seconds")) message = trimMedia();
                else if (action.equals("Audio to M4A (AAC only)")) message = audioToM4a();
                else if (action.equals("List archive contents")) message = listArchive();
                else if (action.equals("Extract ZIP")) message = extractZip();
                else if (action.equals("Create ZIP from selected files")) message = createZip();
                else if (action.equals("Summarize text")) message = summarizeText();
                else if (action.equals("Clean text")) message = cleanText();
                else if (action.equals("Suggest filename")) message = suggestFilename();
                else if (action.equals("Workflow: Web image")) {
                    message = transform("Resize 50%");
                    ArrayList<Uri> resized = new ArrayList<>(outputs);
                    inputs.clear(); inputs.addAll(resized); outputs.clear();
                    message = convert("To WebP");
                    inputs.clear(); inputs.addAll(resized);
                }
                else if (action.equals("Workflow: Share-ready document")) { message = redactSensitiveText(); }
                else message = runDocumentAction(action);
            } catch (Exception | OutOfMemoryError e) {
                message = "Could not finish: " + (e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
            }
            final String done = message;
            runOnUiThread(() -> showResult(done, outputMime()));
        }).start();
    }

    /** Decodes with EXIF rotation applied, shrunk so the long side is at most max pixels. */
    private Bitmap load(Uri uri, int max) throws IOException {
        return ImageDecoder.decodeBitmap(ImageDecoder.createSource(getContentResolver(), uri), (decoder, info, src) -> {
            decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            int w = info.getSize().getWidth(), h = info.getSize().getHeight();
            float scale = Math.min(1f, (float) max / Math.max(w, h));
            decoder.setTargetSize(Math.max(1, (int) (w * scale)), Math.max(1, (int) (h * scale)));
        });
    }

    private Bitmap onWhite(Bitmap source) {
        Bitmap flat = Bitmap.createBitmap(source.getWidth(), source.getHeight(), Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(flat);
        canvas.drawColor(Color.WHITE);
        canvas.drawBitmap(source, 0, 0, null);
        return flat;
    }

    private String convert(String action) throws IOException {
        boolean png = action.equals("To PNG"), webp = action.equals("To WebP"), small = action.equals("Compress");
        String ext = png ? "png" : webp ? "webp" : "jpg";
        String mime = png ? "image/png" : webp ? "image/webp" : "image/jpeg";
        Bitmap.CompressFormat format = png ? Bitmap.CompressFormat.PNG
                : webp ? Bitmap.CompressFormat.WEBP : Bitmap.CompressFormat.JPEG;
        long total = 0;
        for (int i = 0; i < inputs.size(); i++) {
            Bitmap bitmap = load(inputs.get(i), small ? 2048 : 4096);
            if (ext.equals("jpg")) bitmap = onWhite(bitmap);
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            bitmap.compress(format, small ? 70 : 92, bytes);
            save(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_PICTURES,
                    outputName(inputs.get(i), ext, inputs.size() > 1 ? "_" + (i + 1) : ""), mime, bytes::writeTo);
            total += bytes.size();
        }
        return "Saved " + outputs.size() + " file(s), " + Math.max(1, total / 1024) + " KB, in Pictures/OpenIn";
    }

    /** Applies a local, deterministic image edit and writes a PNG result. */
    private String transform(String action) throws IOException {
        long total = 0;
        for (int i = 0; i < inputs.size(); i++) {
            Bitmap source = load(inputs.get(i), 4096);
            Bitmap edited;
            if (action.equals("Resize 50%")) {
                edited = Bitmap.createScaledBitmap(source, Math.max(1, source.getWidth()/2),
                        Math.max(1, source.getHeight()/2), true);
            } else if (action.equals("Rotate 90°")) {
                Matrix m = new Matrix(); m.postRotate(90);
                edited = Bitmap.createBitmap(source, 0, 0, source.getWidth(), source.getHeight(), m, true);
            } else if (action.equals("Crop square")) {
                int side = Math.min(source.getWidth(), source.getHeight());
                int left = (source.getWidth()-side)/2, top = (source.getHeight()-side)/2;
                edited = Bitmap.createBitmap(source, left, top, side, side);
            } else if (action.equals("Flip horizontal")) {
                Matrix m = new Matrix(); m.setScale(-1, 1);
                edited = Bitmap.createBitmap(source, 0, 0, source.getWidth(), source.getHeight(), m, true);
            } else if (action.equals("Grayscale")) {
                edited = Bitmap.createBitmap(source.getWidth(), source.getHeight(), Bitmap.Config.ARGB_8888);
                Canvas c = new Canvas(edited); Paint paint = new Paint();
                paint.setColorFilter(new android.graphics.ColorMatrixColorFilter(new android.graphics.ColorMatrix(new float[]{
                    .213f,.715f,.072f,0,0, .213f,.715f,.072f,0,0, .213f,.715f,.072f,0,0, 0,0,0,1,0
                })));
                c.drawBitmap(source, 0, 0, paint);
            } else throw new IOException("Unsupported image action");
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            edited.compress(Bitmap.CompressFormat.PNG, 100, bytes);
            save(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_PICTURES,
                    outputName(inputs.get(i), "png", inputs.size() > 1 ? "_edited_" + (i + 1) : "_edited"), "image/png", bytes::writeTo);
            total += bytes.size();
            if (edited != source) edited.recycle();
            source.recycle();
        }
        return "Saved " + outputs.size() + " edited PNG file(s), " + Math.max(1, total/1024) + " KB, in Pictures/OpenIn";
    }

    private String makePdf() throws IOException {
        PdfDocument pdf = new PdfDocument();
        try {
            for (int i = 0; i < inputs.size(); i++) {
                Bitmap bitmap = load(inputs.get(i), 1600);
                PdfDocument.Page page = pdf.startPage(
                        new PdfDocument.PageInfo.Builder(bitmap.getWidth(), bitmap.getHeight(), i + 1).create());
                page.getCanvas().drawBitmap(bitmap, 0, 0, null);
                pdf.finishPage(page);
            }
            save(MediaStore.Downloads.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_DOWNLOADS,
                    outputName(inputs.get(0), "pdf", ""), "application/pdf", pdf::writeTo);
        } finally {
            pdf.close();
        }
        return "PDF saved in Download/OpenIn";
    }

    private String runDocumentAction(String action) throws Exception {
        if (action.equals("Merge PDFs (share 2+)") || action.equals("Merge PDFs")) return mergePdfs();
        if (action.equals("Split into pages")) return splitPdfPages();
        if (action.equals("Rotate pages 90°")) return rotatePdf();
        if (action.equals("Extract text") || action.equals("To TXT")) return extractDocumentText();
        if (action.equals("Remove PDF metadata")) return stripPdfMetadata();
        if (action.equals("Redact sensitive text")) return redactSensitiveText();
        if (action.equals("To HTML") || action.equals("To Markdown") || action.equals("To PDF") || action.equals("To DOCX")) return convertTextDocument(action);
        if (action.equals("Summarize text")) return summarizeText();
        if (action.equals("Clean text")) return cleanText();
        if (action.equals("Suggest filename")) return suggestFilename();
        throw new IOException("This conversion is not supported for the selected format.");
    }

    private String mergePdfs() throws Exception {
        if (inputs.size() < 2) throw new IOException("Select at least two PDF files to merge.");
        PDDocument merged = new PDDocument();
        try {
            for (Uri uri : inputs) {
                try (PDDocument part = PDDocument.load(getContentResolver().openInputStream(uri))) {
                    for (PDPage page : part.getPages()) merged.importPage(page);
                }
            }
            saveGeneric(outputName(inputs.get(0), "pdf", "_merged"), "application/pdf", merged::save);
        } finally { merged.close(); }
        return "Merged PDF saved in Downloads/OpenIn.";
    }

    private String splitPdfPages() throws Exception {
        if (inputs.size() != 1) throw new IOException("Select one PDF to split.");
        int count = 0;
        try (PDDocument source = PDDocument.load(getContentResolver().openInputStream(inputs.get(0)))) {
            for (int i=0; i<source.getNumberOfPages(); i++) {
                try (PDDocument pageDoc = new PDDocument()) {
                    pageDoc.importPage(source.getPage(i));
                    final int pageNo = i + 1;
                    saveGeneric(outputName(inputs.get(0), "pdf", "_page_" + pageNo), "application/pdf", pageDoc::save);
                    count++;
                }
            }
        }
        return "Saved " + count + " individual PDF pages in Downloads/OpenIn.";
    }

    private String rotatePdf() throws Exception {
        int count = 0;
        for (Uri uri : inputs) {
            try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                for (PDPage page : doc.getPages()) page.setRotation((page.getRotation() + 90) % 360);
                saveGeneric(outputName(uri, "pdf", "_rotated"), "application/pdf", doc::save);
                count++;
            }
        }
        return "Rotated and saved " + count + " PDF file(s).";
    }

    private String extractDocumentText() throws Exception {
        StringBuilder all = new StringBuilder();
        for (Uri uri : inputs) {
            String name = displayName(uri).toLowerCase(Locale.ROOT);
            if (name.endsWith(".docx")) all.append(readDocxText(uri));
            else if (name.endsWith(".txt") || name.endsWith(".md") || name.endsWith(".html") || name.endsWith(".htm")) all.append(readText(uri));
            else if ("application/pdf".equals(getContentResolver().getType(uri)) || name.endsWith(".pdf")) {
                try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) { all.append(new PDFTextStripper().getText(doc)); }
            } else throw new IOException("Text extraction supports PDF, DOCX, TXT, Markdown and HTML.");
            all.append("\n\n");
        }
        String text = all.toString();
        saveGeneric(outputName(inputs.get(0), "txt", ""), "text/plain", out -> out.write(text.getBytes("UTF-8")));
        return "Extracted text saved as TXT in Downloads/OpenIn.";
    }

    private String convertTextDocument(String action) throws Exception {
        StringBuilder content = new StringBuilder();
        for (Uri uri : inputs) {
            String name = displayName(uri).toLowerCase(Locale.ROOT);
            if (name.endsWith(".docx")) content.append(readDocxText(uri)); else if (name.endsWith(".pdf") || "application/pdf".equals(getContentResolver().getType(uri))) { try (PDDocument doc=PDDocument.load(getContentResolver().openInputStream(uri))) { content.append(new PDFTextStripper().getText(doc)); } } else content.append(readText(uri));
            content.append("\n\n");
        }
        String text = content.toString();
        if (action.equals("To DOCX")) {
            final String docText = text;
            saveGeneric(outputNameFor(inputs.get(0), "docx"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", out -> writeDocx(docText, out));
            return "Created an editable DOCX document in Downloads/OpenIn. PDF layouts, tables and images are converted as extracted text; review formatting in Word.";
        }
        if (action.equals("To PDF")) {
            android.graphics.pdf.PdfDocument pdf = new android.graphics.pdf.PdfDocument();
            try {
                int pageNo=1, y=48; android.graphics.pdf.PdfDocument.Page page = pdf.startPage(new android.graphics.pdf.PdfDocument.PageInfo.Builder(595,842,pageNo).create());
                Canvas canvas = page.getCanvas(); Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG); paint.setTextSize(11); paint.setColor(Color.BLACK);
                for (String line : text.split("\n", -1)) {
                    if (y > 800) { pdf.finishPage(page); pageNo++; y=48; page=pdf.startPage(new android.graphics.pdf.PdfDocument.PageInfo.Builder(595,842,pageNo).create()); canvas=page.getCanvas(); }
                    String remaining=line;
                    while (paint.measureText(remaining)>535 && remaining.length()>1) { int cut=Math.max(1,(int)(remaining.length()*535/paint.measureText(remaining))); canvas.drawText(remaining.substring(0,cut),30,y,paint); remaining=remaining.substring(cut); y+=16; }
                    canvas.drawText(remaining,30,y,paint); y+=16;
                }
                pdf.finishPage(page); saveGeneric(outputNameFor(inputs.get(0), "pdf"),"application/pdf",pdf::writeTo);
            } finally { pdf.close(); }
            return "Created PDF in Downloads/OpenIn.";
        }
        String ext, mime, output;
        if (action.equals("To HTML")) { ext="html"; mime="text/html"; output="<!doctype html><meta charset=\"utf-8\"><pre>"+escapeHtml(text)+"</pre>"; }
        else if (action.equals("To Markdown")) { ext="md"; mime="text/markdown"; output=text; }
        else { ext="txt"; mime="text/plain"; output=text; }
        final byte[] bytes=output.getBytes("UTF-8");
        saveGeneric(outputNameFor(inputs.get(0), ext),mime,out->out.write(bytes));
        return "Converted document saved as ."+ext+" in Downloads/OpenIn.";
    }

    /** On-device OCR using the bundled Latin text-recognition model. No file is uploaded. */
    private String ocrImages() throws Exception {
        TextRecognizer recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
        StringBuilder all = new StringBuilder();
        try {
            for (Uri uri : inputs) {
                InputImage image = InputImage.fromFilePath(this, uri);
                all.append(Tasks.await(recognizer.process(image)).getText()).append("\n\n");
            }
        } finally { recognizer.close(); }
        String result = all.toString();
        if (result.trim().isEmpty()) throw new IOException("No readable text was detected.");
        saveGeneric(outputName(inputs.get(0), "txt", "_ocr"), "text/plain", out -> out.write(result.getBytes("UTF-8")));
        return "Offline OCR complete. Recognized text saved in Downloads/OpenIn.";
    }

    /** Renders each PDF page locally and runs the bundled on-device OCR model. */
    private String ocrPdfs() throws Exception {
        TextRecognizer recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
        StringBuilder all = new StringBuilder();
        int pages = 0;
        try {
            for (Uri uri : inputs) {
                try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                    PDFRenderer renderer = new PDFRenderer(doc);
                    for (int i = 0; i < doc.getNumberOfPages(); i++) {
                        Bitmap bitmap = renderer.renderImage(i, 1.5f);
                        try { all.append("--- Page ").append(i + 1).append(" ---\n").append(Tasks.await(recognizer.process(InputImage.fromBitmap(bitmap, 0))).getText()).append("\n\n"); }
                        finally { bitmap.recycle(); }
                        pages++;
                    }
                }
            }
        } finally { recognizer.close(); }
        String result = all.toString();
        if (result.trim().isEmpty()) throw new IOException("No readable text was detected in the PDF pages.");
        saveGeneric(outputName(inputs.get(0), "txt", "_ocr"), "text/plain", out -> out.write(result.getBytes("UTF-8")));
        return "Offline OCR processed " + pages + " PDF page(s). Text saved in Downloads/OpenIn.";
    }

    /** Re-encodes images, removing EXIF/GPS and other source metadata. */
    private String stripImageMetadata() throws Exception {
        int count = 0;
        for (Uri uri : inputs) {
            Bitmap bitmap = load(uri, 4096);
            try {
                save(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_PICTURES,
                        "openin_clean_" + System.currentTimeMillis() + "_" + count + ".png", "image/png",
                        out -> { if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)) throw new IOException("PNG encoding failed"); });
                count++;
            } finally { bitmap.recycle(); }
        }
        return "Created " + count + " metadata-stripped PNG image(s) in Pictures/OpenIn. Original files were not changed.";
    }

    /** Removes common descriptive PDF metadata fields and XMP metadata. */
    private String stripPdfMetadata() throws Exception {
        int count = 0;
        for (Uri uri : inputs) {
            try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                com.tom_roush.pdfbox.pdmodel.PDDocumentInformation info = doc.getDocumentInformation();
                info.setTitle(""); info.setAuthor(""); info.setSubject(""); info.setKeywords("");
                info.setCreator(""); info.setProducer("");
                info.setCreationDate(null); info.setModificationDate(null);
                doc.getDocumentCatalog().setMetadata(null);
                saveGeneric(outputName(uri, "pdf", "_clean"), "application/pdf", doc::save);
                count++;
            }
        }
        return "Removed standard document metadata from " + count + " PDF file(s). Saved copies in Downloads/OpenIn.";
    }

    /** Redacts common patterns in extracted text and saves a redacted TXT copy. This does not alter PDF page artwork. */
    private String redactSensitiveText() throws Exception {
        StringBuilder all = new StringBuilder();
        for (Uri uri : inputs) {
            String name = displayName(uri).toLowerCase(Locale.ROOT);
            if (name.endsWith(".pdf") || "application/pdf".equals(getContentResolver().getType(uri))) {
                try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) { all.append(new PDFTextStripper().getText(doc)); }
            } else if (name.endsWith(".docx")) all.append(readDocxText(uri));
            else if (name.endsWith(".txt") || name.endsWith(".md") || name.endsWith(".html") || name.endsWith(".htm")) all.append(readText(uri));
            else if (getContentResolver().getType(uri) != null && getContentResolver().getType(uri).startsWith("image/")) {
                TextRecognizer recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
                try { all.append(Tasks.await(recognizer.process(InputImage.fromFilePath(this, uri))).getText()); }
                finally { recognizer.close(); }
            } else throw new IOException("Redaction supports text, DOCX, text-based PDF and images.");
            all.append("\n\n");
        }
        String redacted = all.toString();
        redacted = Pattern.compile("(?i)\\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}\\b").matcher(redacted).replaceAll("[REDACTED EMAIL]");
        redacted = Pattern.compile("(?<!\\d)(?:\\+?\\d[\\d .()\\-]{7,}\\d)(?!\\d)").matcher(redacted).replaceAll("[REDACTED PHONE/NUMBER]");
        redacted = Pattern.compile("(?<!\\d)\\d{12}(?!\\d)").matcher(redacted).replaceAll("[REDACTED 12-DIGIT ID]");
        final byte[] bytes = redacted.getBytes("UTF-8");
        saveGeneric(outputName(inputs.get(0), "txt", "_redacted"), "text/plain", out -> out.write(bytes));
        return "Created a redacted text copy in Downloads/OpenIn. Note: this does not permanently redact the original PDF/image or its visible page content.";
    }


    /** Offline extractive summary: ranks sentences by term frequency; no cloud/model calls. */
    private String summarizeText() throws Exception {
        StringBuilder source = new StringBuilder();
        for (Uri uri : inputs) source.append(readText(uri)).append("\n");
        String text = source.toString().trim();
        if (text.isEmpty()) throw new IOException("Select a TXT, Markdown or HTML text file.");
        String[] sentences = text.replaceAll("(?is)<script.*?</script>|<style.*?</style>", " ")
                .replaceAll("<[^>]+>", " ").split("(?<=[.!?])\\s+");
        if (sentences.length < 2) throw new IOException("The document is too short to summarize.");
        java.util.HashMap<String,Integer> freq = new java.util.HashMap<>();
        for (String sentence : sentences) for (String word : sentence.toLowerCase(Locale.ROOT).split("[^a-z0-9]+"))
            if (word.length() > 3) freq.put(word, freq.getOrDefault(word,0)+1);
        java.util.ArrayList<String> ranked = new java.util.ArrayList<>();
        for (String sentence : sentences) ranked.add(sentence.trim());
        ranked.sort((a,b) -> Integer.compare(sentenceScore(b,freq), sentenceScore(a,freq)));
        int count = Math.max(1, Math.min(5, (sentences.length + 3) / 4));
        java.util.List<String> chosen = new java.util.ArrayList<>(ranked.subList(0, Math.min(count, ranked.size())));
        StringBuilder summary = new StringBuilder("Offline extractive summary\n\n");
        for (String sentence : sentences) if (chosen.contains(sentence.trim())) summary.append(sentence.trim()).append("\n\n");
        byte[] data=summary.toString().getBytes("UTF-8");
        saveGeneric(outputName(inputs.get(0), "txt", "_summary"),"text/plain",out->out.write(data));
        return "Created an offline extractive summary in Downloads/OpenIn. This selects existing sentences; it is not a generative AI model.";
    }
    private int sentenceScore(String sentence, java.util.Map<String,Integer> freq) {
        int score=0; for(String word:sentence.toLowerCase(Locale.ROOT).split("[^a-z0-9]+")) score+=freq.getOrDefault(word,0); return score;
    }
    private String cleanText() throws Exception {
        StringBuilder all=new StringBuilder();
        for(Uri uri:inputs) all.append(readText(uri)).append("\n");
        String cleaned=all.toString().replace("\r\n","\n").replaceAll("[\t ]+"," ").replaceAll("(?m)^\\s+|\\s+$","").replaceAll("\n{3,}","\n\n").trim()+"\n";
        byte[] data=cleaned.getBytes("UTF-8");
        saveGeneric(outputName(inputs.get(0), "txt", ""),"text/plain",out->out.write(data));
        return "Cleaned whitespace and normalized line endings. Saved a TXT copy locally.";
    }
    private String suggestFilename() throws Exception {
        StringBuilder text=new StringBuilder(); for(Uri uri:inputs) text.append(readText(uri)).append(' ');
        String base=text.toString().replaceAll("(?is)<[^>]+>"," ").toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+","-").replaceAll("^-|-$","");
        if(base.length()>48) base=base.substring(0,48).replaceAll("-$","");
        if(base.isEmpty()) base="openin-document";
        byte[] data=(base+".txt\n").getBytes("UTF-8");
        saveGeneric("openin_filename_suggestion_"+System.currentTimeMillis()+".txt","text/plain",out->out.write(data));
        return "Suggested filename: "+base+".txt (saved as a suggestion; original file was not renamed).";
    }

    private String mediaDetails(boolean audio) throws Exception {
        StringBuilder report=new StringBuilder();
        for(Uri uri:inputs) {
            MediaMetadataRetriever r=new MediaMetadataRetriever();
            try {
                r.setDataSource(this,uri);
                report.append(displayName(uri)).append("\nDuration: ").append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)).append(" ms\n")
                    .append("MIME: ").append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE)).append("\n");
                if(!audio) report.append("Resolution: ").append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)).append(" × ").append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)).append("\n");
                report.append("\n");
            } finally { r.release(); }
        }
        byte[] data=report.toString().getBytes("UTF-8");
        saveGeneric("openin_media_info_"+System.currentTimeMillis()+".txt","text/plain",out->out.write(data));
        return "Media information saved as TXT in Downloads/OpenIn.";
    }

    /** Remuxes compatible source tracks locally. No decoding/re-encoding takes place. */
    private String remuxMedia(boolean audioOnly, boolean trim) throws Exception {
        if(inputs.size()!=1) throw new IOException("Choose exactly one media file.");
        Uri uri=inputs.get(0); File temp=new File(getCacheDir(),"openin_"+System.currentTimeMillis()+".mp4");
        MediaExtractor extractor=new MediaExtractor(); MediaMuxer muxer=null; int[] map; int trackCount=0; boolean started=false;
        try {
            extractor.setDataSource(this,uri,null);
            muxer=new MediaMuxer(temp.getAbsolutePath(),MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            map=new int[extractor.getTrackCount()]; java.util.Arrays.fill(map,-1);
            for(int i=0;i<extractor.getTrackCount();i++) {
                MediaFormat f=extractor.getTrackFormat(i); String mime=f.getString(MediaFormat.KEY_MIME);
                boolean isAudio=mime!=null && mime.startsWith("audio/");
                if(audioOnly && !isAudio) continue;
                map[i]=muxer.addTrack(f); trackCount++;
            }
            if(trackCount==0) throw new IOException(audioOnly?"No audio track found.":"No compatible media tracks found.");
            muxer.start(); started=true;
            android.media.MediaCodec.BufferInfo info=new android.media.MediaCodec.BufferInfo();
            long endUs=trim?30_000_000L:Long.MAX_VALUE;
            for(int i=0;i<extractor.getTrackCount();i++) if(map[i]>=0) {
                extractor.selectTrack(i); extractor.seekTo(0,MediaExtractor.SEEK_TO_CLOSEST_SYNC);
                MediaFormat f=extractor.getTrackFormat(i); int max=f.containsKey(MediaFormat.KEY_MAX_INPUT_SIZE)?f.getInteger(MediaFormat.KEY_MAX_INPUT_SIZE):1024*1024;
                java.nio.ByteBuffer buffer=java.nio.ByteBuffer.allocateDirect(Math.max(64*1024,Math.min(max,4*1024*1024)));
                while(true) {
                    buffer.clear(); int size=extractor.readSampleData(buffer,0); if(size<0) break;
                    long time=extractor.getSampleTime(); if(time<0 || time>endUs) break;
                    info.set(0,size,time,extractor.getSampleFlags()); muxer.writeSampleData(map[i],buffer,info);
                    if(!extractor.advance()) break;
                }
                extractor.unselectTrack(i);
            }
            muxer.stop(); started=false;
        } finally {
            extractor.release(); if(muxer!=null){if(started)try{muxer.stop();}catch(Exception ignored){} muxer.release();}
        }
        final String name=outputName(uri, audioOnly ? "m4a" : "mp4", audioOnly ? "_audio" : (trim ? "_trimmed" : "_converted"));
        saveGeneric(name,audioOnly?"audio/mp4":"video/mp4",out->{try(InputStream in=new FileInputStream(temp)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);}});
        temp.delete(); return audioOnly?"Audio track extracted locally (stream copy) and saved as MP4/M4A-compatible audio.":"Saved the first 30 seconds as an MP4 stream-copy. Original codecs are preserved; no re-encoding/compression was performed.";
    }
    private String extractAudio() throws Exception { return remuxMedia(true,false); }
    private String trimMedia() throws Exception { return remuxMedia(false,true); }
    private String audioToM4a() throws Exception {
        if(inputs.size()!=1) throw new IOException("Choose one audio file.");
        String mime=inputMime();
        if(!mime.equals("audio/mp4") && !mime.equals("audio/aac") && !mime.equals("audio/mp4a-latm"))
            throw new IOException("Offline M4A passthrough currently accepts AAC audio in MP4/M4A containers. Other codecs need a decoder/encoder and are not silently relabelled.");
        return remuxMedia(true,false);
    }

    private String listArchive() throws Exception {
        if (inputs.size() != 1) throw new IOException("Choose one ZIP archive.");
        StringBuilder report = new StringBuilder("Archive contents\n\n");
        int count = 0; long total = 0;
        try (ZipInputStream zip = new ZipInputStream(getContentResolver().openInputStream(inputs.get(0)))) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                if (++count > 2000) throw new IOException("Archive has too many entries (limit 2,000).");
                report.append(entry.isDirectory() ? "[Folder] " : "[File]   ")
                    .append(entry.getName()).append(entry.isDirectory() ? "" : "  (" + Math.max(0, entry.getSize()) + " bytes)").append('\n');
                if (entry.getSize() > 0) total += entry.getSize();
            }
        }
        if (count == 0) throw new IOException("This ZIP is empty or could not be read.");
        report.append("\nEntries: ").append(count).append("\nUncompressed size (known): ").append(total).append(" bytes\n");
        byte[] data = report.toString().getBytes("UTF-8");
        saveGeneric("openin_archive_contents_" + System.currentTimeMillis() + ".txt", "text/plain", out -> out.write(data));
        return "Archive listing saved in Downloads/OpenIn. Entries: " + count;
    }

    private String extractZip() throws Exception {
        if (inputs.size() != 1) throw new IOException("Choose exactly one ZIP archive.");
        int count = 0; long total = 0; final long maxTotal = 512L * 1024 * 1024;
        HashSet<String> names = new HashSet<>();
        try (ZipInputStream zip = new ZipInputStream(getContentResolver().openInputStream(inputs.get(0)))) {
            ZipEntry entry; byte[] buffer = new byte[8192];
            while ((entry = zip.getNextEntry()) != null) {
                if (entry.isDirectory()) continue;
                if (++count > 2000) throw new IOException("Archive exceeds the 2,000-file extraction limit.");
                String raw = entry.getName().replace('\\', '/');
                if (raw.startsWith("/") || raw.matches("^[A-Za-z]:.*")) throw new IOException("Unsafe absolute path in archive.");
                String[] parts = raw.split("/");
                for (String part : parts) if (part.equals("..")) throw new IOException("Unsafe path traversal entry blocked.");
                String base = parts.length == 0 ? "file" : parts[parts.length - 1];
                base = base.replaceAll("[^A-Za-z0-9._ -]", "_").trim();
                if (base.isEmpty() || base.equals(".") || base.equals("..")) base = "extracted_file_" + count;
                String unique = base; int suffix = 1;
                while (names.contains(unique.toLowerCase(Locale.ROOT))) unique = suffix++ + "_" + base;
                names.add(unique.toLowerCase(Locale.ROOT));
                final String outputName = "openin_extract_" + unique;
                ByteArrayOutputStream bytes = new ByteArrayOutputStream(); int n;
                while ((n = zip.read(buffer)) != -1) {
                    total += n; if (total > maxTotal) throw new IOException("Extraction stopped: total uncompressed data exceeds 512 MB.");
                    bytes.write(buffer, 0, n);
                }
                byte[] content = bytes.toByteArray();
                String mime = android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(extensionOf(unique));
                if (mime == null) mime = "application/octet-stream";
                final String type = mime;
                saveGeneric(outputName, type, out -> out.write(content));
            }
        }
        if (count == 0) throw new IOException("No files found. This may not be a supported ZIP archive.");
        return "Extracted " + count + " file(s) to Downloads/OpenIn. Total extracted: " + (total / 1024) + " KB.";
    }

    private String createZip() throws Exception {
        if (inputs.isEmpty()) throw new IOException("Select one or more files first.");
        saveGeneric("openin_archive_" + System.currentTimeMillis() + ".zip", "application/zip", out -> {
            try (ZipOutputStream zip = new ZipOutputStream(out)) {
                zip.setLevel(Deflater.DEFAULT_COMPRESSION); byte[] buffer = new byte[8192]; HashSet<String> used = new HashSet<>();
                for (int i = 0; i < inputs.size(); i++) {
                    String name = displayName(inputs.get(i)).replaceAll("[/\\\\]", "_");
                    if (name.isEmpty()) name = "file_" + (i + 1);
                    String candidate = name; int suffix = 1;
                    while (used.contains(candidate.toLowerCase(Locale.ROOT))) candidate = suffix++ + "_" + name;
                    used.add(candidate.toLowerCase(Locale.ROOT)); zip.putNextEntry(new ZipEntry(candidate));
                    try (InputStream in = getContentResolver().openInputStream(inputs.get(i))) {
                        int n; while ((n = in.read(buffer)) != -1) zip.write(buffer, 0, n);
                    }
                    zip.closeEntry();
                }
            }
        });
        return "Created a ZIP archive containing " + inputs.size() + " file(s) in Downloads/OpenIn.";
    }

    private String extensionOf(String name) {
        int dot = name.lastIndexOf('.'); return dot >= 0 && dot < name.length() - 1 ? name.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
    }

    private String readText(Uri uri) throws IOException {
        StringBuilder b=new StringBuilder(); try (InputStream in=getContentResolver().openInputStream(uri); BufferedReader r=new BufferedReader(new InputStreamReader(in,"UTF-8"))) { String line; while((line=r.readLine())!=null)b.append(line).append('\n'); } return b.toString();
    }
    private void writeDocx(String text, OutputStream target) throws IOException {
        try (ZipOutputStream zip = new ZipOutputStream(target)) {
            putZipText(zip, "[Content_Types].xml", "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/></Types>");
            putZipText(zip, "_rels/.rels", "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/></Relationships>");
            StringBuilder xml = new StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body>");
            String[] lines = text.replace("\r", "").split("\n", -1);
            for (String line : lines) xml.append("<w:p><w:r><w:t xml:space=\"preserve\">").append(escapeXml(line)).append("</w:t></w:r></w:p>");
            xml.append("<w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/></w:sectPr></w:body></w:document>");
            putZipText(zip, "word/document.xml", xml.toString());
            zip.finish();
        }
    }
    private void putZipText(ZipOutputStream zip, String name, String value) throws IOException {
        zip.putNextEntry(new ZipEntry(name)); zip.write(value.getBytes("UTF-8")); zip.closeEntry();
    }
    private String escapeXml(String value) {
        return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;").replace("'", "&apos;");
    }

    private String readDocxText(Uri uri) throws IOException {
        StringBuilder b=new StringBuilder(); try (ZipInputStream zip=new ZipInputStream(getContentResolver().openInputStream(uri))) { ZipEntry e; while((e=zip.getNextEntry())!=null) if(e.getName().equals("word/document.xml")) { ByteArrayOutputStream bytes=new ByteArrayOutputStream(); byte[] buf=new byte[8192]; int n; while((n=zip.read(buf))>0)bytes.write(buf,0,n); String xml=bytes.toString("UTF-8"); xml=xml.replaceAll("(?i)</w:p>","\n").replaceAll("<[^>]+>","").replace("&amp;","&").replace("&lt;","<").replace("&gt;",">").replace("&quot;", "\"").replace("&apos;", "'"); b.append(xml); break; } } return b.toString();
    }
    /** Keep the user's original filename stem; only change the extension for converted output. */
    private String outputNameFor(Uri uri, String newExtension) {
        String original = displayName(uri);
        int dot = original.lastIndexOf('.');
        String stem = dot > 0 ? original.substring(0, dot) : original;
        stem = stem.trim().replaceAll("[\\\\/:*?\"<>|]", "_");
        if (stem.isEmpty()) stem = "document";
        return stem + "." + newExtension;
    }

    /** Preserve the user's original filename stem; only change the extension required by the output format. */
    private String outputName(Uri source, String extension, String suffix) {
        String original = displayName(source);
        int dot = original.lastIndexOf('.');
        String stem = dot > 0 ? original.substring(0, dot) : original;
        stem = stem.trim().replaceAll("[/\\\\:*?\"<>|]", "_");
        if (stem.isEmpty()) stem = "file";
        return stem + (suffix == null ? "" : suffix) + "." + extension;
    }

    private String displayName(Uri uri) {
        Cursor cursor = null;
        try {
            cursor = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null);
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (index >= 0) {
                    String value = cursor.getString(index);
                    if (value != null && !value.trim().isEmpty()) return value;
                }
            }
        } catch (Exception ignored) {
        } finally {
            if (cursor != null) cursor.close();
        }
        String n = uri.getLastPathSegment();
        return n == null ? "file" : n;
    }
    private String escapeHtml(String s) { return s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"); }

    private interface GenericWriter { void write(OutputStream out) throws IOException; }
    private void saveGeneric(String name,String mime,GenericWriter writer) throws IOException {
        ContentValues v=new ContentValues(); v.put(MediaStore.MediaColumns.DISPLAY_NAME,name); v.put(MediaStore.MediaColumns.MIME_TYPE,mime); v.put(MediaStore.MediaColumns.RELATIVE_PATH,Environment.DIRECTORY_DOWNLOADS+"/OpenIn");
        Uri u=getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,v); if(u==null)throw new IOException("Unable to create output file");
        try(OutputStream out=getContentResolver().openOutputStream(u)){writer.write(out);} catch(IOException e){getContentResolver().delete(u,null,null);throw e;} outputs.add(u);
    }

    private interface Writer { void write(OutputStream out) throws IOException; }

    private void save(Uri collection, String folder, String name, String mime, Writer writer) throws IOException {
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, folder + "/OpenIn");
        Uri uri = getContentResolver().insert(collection, values);
        if (uri == null) throw new IOException("No storage");
        try (OutputStream out = getContentResolver().openOutputStream(uri)) {
            writer.write(out);
        } catch (IOException e) {
            getContentResolver().delete(uri, null, null);
            throw e;
        }
        outputs.add(uri);
    }

    /** Share type taken from the files actually written. */
    private String outputMime() {
        String common = null;
        for (Uri uri : outputs) {
            String type = getContentResolver().getType(uri);
            if (type == null || (common != null && !common.equals(type))) return "*/*";
            common = type;
        }
        return common == null ? "*/*" : common;
    }

    private void showResult(String message, String mime) {
        busy = false;
        subPage = false;
        LinearLayout box = column();
        addRow(box, label(message));
        if (!outputs.isEmpty()) addRow(box, pill("Share", 0xFF1766F0, v -> {
            Intent send = new Intent(outputs.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE).setType(mime);
            if (outputs.size() == 1) send.putExtra(Intent.EXTRA_STREAM, outputs.get(0));
            else send.putParcelableArrayListExtra(Intent.EXTRA_STREAM, outputs);
            ClipData clip = ClipData.newRawUri("", outputs.get(0));
            for (int i = 1; i < outputs.size(); i++) clip.addItem(new ClipData.Item(outputs.get(i)));
            send.setClipData(clip);
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(send, "Share"));
        }));
        addRow(box, pill("Done", 0xE6141A26, v -> finish()));
    }
}
