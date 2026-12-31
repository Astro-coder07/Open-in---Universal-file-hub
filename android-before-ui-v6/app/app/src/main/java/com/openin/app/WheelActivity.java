package com.openin.app;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.graphics.pdf.PdfDocument;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaMetadataRetriever;
import android.media.MediaMuxer;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.text.Layout;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.Window;
import android.view.animation.DecelerateInterpolator;
import android.webkit.MimeTypeMap;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDDocumentInformation;
import com.tom_roush.pdfbox.pdmodel.PDPage;
import com.tom_roush.pdfbox.rendering.PDFRenderer;
import com.tom_roush.pdfbox.text.PDFTextStripper;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.regex.Pattern;
import java.util.zip.Deflater;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;

public class WheelActivity extends Activity {
    private final ArrayList<Uri> inputs = new ArrayList<>();
    private final ArrayList<Uri> outputs = new ArrayList<>();
    private boolean busy;
    private boolean subPage;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Window w = getWindow();
        if (w != null) {
            w.setStatusBarColor(Color.BLACK);
            w.setNavigationBarColor(Color.BLACK);
        }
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
        if (inputs.isEmpty()) showStart(); else showWheel(true);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private int contentWidth() {
        int screenW = getResources().getDisplayMetrics().widthPixels;
        return Math.max(dp(200), Math.min(screenW - dp(48), dp(340)));
    }

    private TextView pill(String text, boolean primary, View.OnClickListener click) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(primary ? Color.BLACK : Color.WHITE);
        t.setTextSize(15);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(dp(48));
        t.setSingleLine(false);
        t.setMaxLines(2);
        t.setHorizontallyScrolling(false);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(primary ? Color.WHITE : 0xFF0A0A0A);
        bg.setCornerRadius(dp(24));
        bg.setStroke(dp(1), primary ? 0xFFFFFFFF : 0x55FFFFFF);
        t.setBackground(bg);
        t.setPadding(dp(24), dp(14), dp(24), dp(14));
        t.setOnClickListener(click);
        return t;
    }

    private TextView card(String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(0xFFFFFFFF);
        t.setTextSize(14);
        t.setLineSpacing(dp(4), 1.05f);
        t.setGravity(Gravity.CENTER);
        t.setSingleLine(false);
        t.setMaxLines(24);
        t.setHorizontallyScrolling(false);
        t.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        t.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0xF2050505);
        bg.setCornerRadius(dp(18));
        bg.setStroke(dp(1), 0x44FFFFFF);
        t.setBackground(bg);
        t.setPadding(dp(22), dp(18), dp(22), dp(18));
        t.setClickable(false);
        return t;
    }

    private LinearLayout column() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(24), dp(32), dp(24), dp(32));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(Color.TRANSPARENT);
        scroll.addView(box, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT));

        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(Color.BLACK);
        frame.addView(new ParticleView(this), new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        frame.addView(scroll, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(frame);
        return box;
    }

    private void addRow(LinearLayout box, View v) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(contentWidth(), LinearLayout.LayoutParams.WRAP_CONTENT);
        p.gravity = Gravity.CENTER_HORIZONTAL;
        p.topMargin = dp(14);
        box.addView(v, p);
    }

    private void showStart() {
        LinearLayout box = column();
        addRow(box, card("Share a file to Open in, or choose a file below."));
        addRow(box, pill("Choose files", true, v -> pickFiles()));
        addRow(box, pill("Close", false, v -> finish()));
    }

    private void pickFiles() {
        Intent pick = new Intent(Intent.ACTION_GET_CONTENT)
                .setType("*/*")
                .addCategory(Intent.CATEGORY_OPENABLE)
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        startActivityForResult(pick, 1);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (result != RESULT_OK || data == null) return;
        inputs.clear();
        outputs.clear();
        ClipData clip = data.getClipData();
        if (clip != null) {
            for (int i = 0; i < clip.getItemCount(); i++) inputs.add(clip.getItemAt(i).getUri());
        } else if (data.getData() != null) {
            inputs.add(data.getData());
        }
        if (!inputs.isEmpty()) showWheel(true);
    }

    private String inputMime() {
        if (inputs.isEmpty()) return "application/octet-stream";
        Uri uri = inputs.get(0);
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

    private String inputGroup() {
        String mime = inputMime();
        if (mime.startsWith("image/")) return "Images";
        if (mime.equals("application/pdf")) return "PDF";
        if (mime.startsWith("audio/")) return "Audio";
        if (mime.startsWith("video/")) return "Video";
        if (mime.startsWith("text/")) return "Text";
        if (mime.contains("word") || mime.contains("officedocument") || mime.contains("opendocument")) return "Document";
        if (mime.equals("application/zip") || mime.contains("compressed") || mime.contains("archive")) return "Archive";
        return "File";
    }

    private void showWheel(boolean animateFileEntry) {
        subPage = false;
        String group = inputGroup();
        String[] actions;
        switch (group) {
            case "Images":
                actions = new String[]{"To PDF", "To JPG", "To PNG", "Compress", "Resize 50%", "More"};
                break;
            case "PDF":
                actions = new String[]{"To DOCX", "Extract text", "Merge PDFs", "Split pages", "Rotate 90°", "More"};
                break;
            case "Text":
            case "Document":
                actions = new String[]{"To PDF", "To DOCX", "To TXT", "To HTML", "To Markdown", "More"};
                break;
            case "Video":
                actions = new String[]{"Extract audio", "Trim 30s", "Video info", "Create ZIP"};
                break;
            case "Audio":
                actions = new String[]{"To M4A", "Trim 30s", "Audio info", "Create ZIP"};
                break;
            case "Archive":
                actions = new String[]{"Extract ZIP", "List contents", "Create ZIP"};
                break;
            default:
                actions = new String[]{"Create ZIP"};
                break;
        }
        showActionWheel(group, actions, false, animateFileEntry);
    }

    private void showMoreWheel(String group) {
        String[] actions;
        switch (group) {
            case "Images":
                actions = new String[]{"To WebP", "Rotate 90°", "Crop square", "Grayscale", "Flip horizontal", "OCR image", "Strip metadata", "Back"};
                break;
            case "PDF":
                actions = new String[]{"OCR PDF", "To HTML", "To Markdown", "Strip metadata", "Redact text", "Back"};
                break;
            case "Text":
            case "Document":
                actions = new String[]{"Extract text", "Clean text", "Redact text", "Back"};
                break;
            default:
                showWheel(false);
                return;
        }
        showActionWheel(group + " · MORE", actions, true, false);
    }

    private String centerFileBadge() {
        if (inputs.isEmpty()) return "FILE";
        if (inputs.size() > 1) return inputs.size() + " FILES";
        String ext = extensionOf(displayName(inputs.get(0))).toUpperCase(Locale.ROOT);
        if (!ext.isEmpty() && ext.length() <= 5) return ext;
        return inputGroup().toUpperCase(Locale.ROOT);
    }

    private String centerFileLabel() {
        if (inputs.isEmpty()) return "No file";
        return displayName(inputs.get(0));
    }

    private void showActionWheel(String group, String[] actions, boolean morePage, boolean animateFileEntry) {
        subPage = morePage;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setPadding(dp(16), dp(20), dp(16), dp(16));
        root.setBackgroundColor(Color.BLACK);

        TextView header = new TextView(this);
        header.setText("OPEN IN  /  " + group.toUpperCase(Locale.ROOT));
        header.setTextColor(0xE6FFFFFF);
        header.setTextSize(12);
        header.setLetterSpacing(.16f);
        header.setGravity(Gravity.CENTER);
        root.addView(header, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(32)));

        ActionWheelView wheel = new ActionWheelView(
                actions,
                centerFileBadge(),
                centerFileLabel(),
                animateFileEntry,
                index -> {
                    String a = actions[index];
                    if (a.equals("Back")) { showWheel(false); return; }
                    if (a.equals("More")) { showMoreWheel(group); return; }
                    run(a);
                }
        );
        LinearLayout.LayoutParams wp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        wp.topMargin = dp(0);
        wp.bottomMargin = dp(2);
        root.addView(wheel, wp);

        LinearLayout controls = new LinearLayout(this);
        controls.setGravity(Gravity.CENTER);
        controls.setOrientation(LinearLayout.HORIZONTAL);
        TextView choose = smallControl("CHOOSE FILE", this::pickFiles);
        TextView close = smallControl("CLOSE", this::finish);
        controls.addView(choose, new LinearLayout.LayoutParams(0, dp(44), 1f));
        controls.addView(close, new LinearLayout.LayoutParams(0, dp(44), 1f));
        root.addView(controls, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(48)));

        setContentView(root);
    }

    private TextView smallControl(String text, Runnable action) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextColor(0xB3FFFFFF);
        v.setTextSize(12);
        v.setLetterSpacing(.08f);
        v.setGravity(Gravity.CENTER);
        v.setOnClickListener(w -> action.run());
        return v;
    }

    private class ActionWheelView extends ParticleView {
        private final String[] labels;
        private final String fileBadge;
        private final String fileLabel;
        private final java.util.function.IntConsumer pick;
        private final float[] bx, by, br;
        private final RectF ringRect = new RectF();
        private final Path clipCircle = new Path();
        private final int touchSlop;

        private float wheelAngle = 0f;
        private float angularVelocity = 0f;
        private float enterProgress = 1f;
        private int focusedIndex = 0;
        private int pressed = -1;

        private boolean dragging = false;
        private float downX, downY, lastX, lastAngle;
        private long lastMoveMs;
        private long lastFrameMs = 0L;

        ActionWheelView(String[] labels, String fileBadge, String fileLabel,
                        boolean animateEntry, java.util.function.IntConsumer pick) {
            super(WheelActivity.this);
            this.labels = labels;
            this.fileBadge = fileBadge;
            this.fileLabel = fileLabel;
            this.pick = pick;
            this.bx = new float[labels.length];
            this.by = new float[labels.length];
            this.br = new float[labels.length];
            this.touchSlop = ViewConfiguration.get(WheelActivity.this).getScaledTouchSlop();

            if (animateEntry && ValueAnimator.areAnimatorsEnabled()) {
                enterProgress = 0f;
                ValueAnimator anim = ValueAnimator.ofFloat(0f, 1f);
                anim.setDuration(380L);
                anim.setInterpolator(new DecelerateInterpolator(2.0f));
                anim.addUpdateListener(a -> {
                    enterProgress = (float) a.getAnimatedValue();
                    invalidate();
                });
                anim.start();
            }
        }

        private float normalizeAngle(float a) {
            while (a > Math.PI) a -= (float) (2.0 * Math.PI);
            while (a < -Math.PI) a += (float) (2.0 * Math.PI);
            return a;
        }

        private void stepPhysics() {
            long now = System.currentTimeMillis();
            float dt = lastFrameMs == 0L ? 0.016f : Math.min(0.05f, (now - lastFrameMs) / 1000f);
            lastFrameMs = now;

            if (!dragging) {
                if (Math.abs(angularVelocity) > 0.002f) {
                    float step = angularVelocity * dt * 60f;
                    wheelAngle += step;
                    swirlAngle += step;
                    angularVelocity *= (float) Math.pow(0.935, dt * 60f);
                } else if (labels.length > 1) {
                    angularVelocity = 0f;
                    float slot = (float) (2.0 * Math.PI / labels.length);
                    float nearest = Math.round(wheelAngle / slot) * slot;
                    float diff = nearest - wheelAngle;
                    if (Math.abs(diff) > 0.001f) {
                        float step = diff * Math.min(1f, dt * 13f);
                        wheelAngle += step;
                        swirlAngle += step * 0.3f;
                    } else {
                        wheelAngle = nearest;
                    }
                }
            }

            float targetBoost = Math.min(0.6f, Math.abs(angularVelocity) * 7f);
            swirlBoost += (targetBoost - swirlBoost) * Math.min(1f, dt * 8f);
        }

        @Override
        protected void onDraw(Canvas c) {
            stepPhysics();
            super.onDraw(c);

            int n = labels.length;
            float cx = getWidth() / 2f;
            float cy = getHeight() / 2f;
            float minDim = Math.min(getWidth(), getHeight());
            float orbit = minDim * .345f;
            float hubRadius = Math.max(d * 48f, Math.min(d * 62f, orbit * .46f));

            // Compute button radius bounded by screen bounds, hub clearance, and neighbor spacing
            float maxByEdge = Math.max(d * 24f, (minDim / 2f - orbit - d * 6f) / 1.05f);
            float maxByHub = Math.max(d * 24f, (orbit - hubRadius - d * 10f) / 1.05f);
            float maxByNeighbors = n < 3
                    ? d * 42f
                    : Math.max(d * 24f, (orbit * (float) Math.sin(Math.PI / n) - d * 4f) / 1.05f);
            float baseRadius = Math.min(d * 42f, Math.min(maxByEdge, Math.min(maxByHub, maxByNeighbors)));

            float ease = 1f - (1f - enterProgress) * (1f - enterProgress);

            // Thin white orbit ring and subtle top focus arc
            ringRect.set(cx - orbit, cy - orbit, cx + orbit, cy + orbit);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(d * .75f);
            paint.setColor(0x2EFFFFFF);
            c.drawOval(ringRect, paint);

            paint.setStrokeWidth(d * 1.25f);
            paint.setColor(0x88FFFFFF);
            c.drawArc(ringRect, -104f, 28f, false, paint);

            // Compute node positions and focus weight near the top (-PI/2)
            int bestIdx = 0;
            float bestDist = Float.MAX_VALUE;
            float[] focusWeight = new float[n];
            for (int i = 0; i < n; i++) {
                float angle = (float) (-Math.PI / 2.0 + 2.0 * Math.PI * i / n) + wheelAngle;
                float distToTop = Math.abs(normalizeAngle(angle + (float) (Math.PI / 2.0)));
                if (distToTop < bestDist) {
                    bestDist = distToTop;
                    bestIdx = i;
                }
                float slotHalf = n > 1 ? (float) (Math.PI / n) : (float) Math.PI;
                focusWeight[i] = Math.max(0f, 1f - distToTop / Math.max(0.45f, slotHalf));

                float currentOrbit = orbit * (0.88f + 0.12f * ease);
                bx[i] = cx + (float) Math.cos(angle) * currentOrbit;
                by[i] = cy + (float) Math.sin(angle) * currentOrbit;
                br[i] = baseRadius * (0.97f + 0.07f * focusWeight[i]) * (0.88f + 0.12f * ease);
            }

            if (bestIdx != focusedIndex && enterProgress >= 0.99f) {
                focusedIndex = bestIdx;
                performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
            }

            // Draw surrounding circular option buttons (monochrome white on pure black)
            for (int i = 0; i < n; i++) {
                float fw = focusWeight[i];
                float r = br[i];

                paint.setStyle(Paint.Style.FILL);
                if (i == pressed) {
                    paint.setColor(0xFF222222);
                } else if (fw > 0.5f) {
                    paint.setColor(0xFF0C0C0C);
                } else {
                    paint.setColor(0xF5000000);
                }
                c.drawCircle(bx[i], by[i], r, paint);

                cluster(c, bx[i], by[i], r * .86f, fw > 0.5f ? 34 : 22, (0.48f + 0.42f * fw) * ease);

                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(d * (0.85f + fw * 0.55f));
                int borderAlpha = (int) ((82 + 162 * fw) * ease);
                paint.setColor((Math.min(248, borderAlpha) << 24) | 0x00FFFFFF);
                c.drawCircle(bx[i], by[i], r, paint);

                float safeR = r * .78f;
                float maxText = Math.min(d * 11.5f, r * .31f);
                float minText = d * 7.5f;
                int textAlpha = (int) ((190 + 65 * fw) * ease);
                int textColor = (Math.min(255, textAlpha) << 24) | 0x00FFFFFF;
                drawConstrainedCircleText(c, labels[i], bx[i], by[i], by[i], safeR,
                        by[i] - safeR, by[i] + safeR, maxText, minText,
                        fw > 0.5f ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT, 3, textColor, false);
            }

            // Draw the selected file cleanly centered in the hub with subtle settle
            float fileY = cy - (1f - ease) * d * 20f;
            drawCenterFileHub(c, cx, fileY, hubRadius, ease);
        }

        private void drawCenterFileHub(Canvas c, float cx, float cy, float r, float alphaFactor) {
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(0xFA000000);
            c.drawCircle(cx, cy, r, paint);

            cluster(c, cx, cy, r * .90f, 48, 0.58f * alphaFactor);

            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(d * 1.1f);
            int ringAlpha = (int) (215 * alphaFactor);
            paint.setColor((ringAlpha << 24) | 0x00FFFFFF);
            c.drawCircle(cx, cy, r, paint);

            // Subtle monochrome file type label near top of hub
            float safeR = r * .80f;
            float badgeSize = Math.min(d * 9.5f, r * .17f);
            float badgeY = cy - safeR * .48f;
            paint.setStyle(Paint.Style.FILL);
            paint.setTypeface(Typeface.DEFAULT_BOLD);
            paint.setTextSize(badgeSize);
            paint.setTextAlign(Paint.Align.CENTER);
            int subAlpha = (int) (155 * alphaFactor);
            paint.setColor((subAlpha << 24) | 0x00FFFFFF);
            Paint.FontMetrics bfm = paint.getFontMetrics();
            String fittedBadge = middleShorten(fileBadge, chordWidthAt(badgeY - cy, safeR * .92f));
            c.drawText(fittedBadge, cx, badgeY - (bfm.ascent + bfm.descent) / 2f, paint);

            // Centered file name automatically shortened to fit cleanly inside the hub
            float nameTop = badgeY + badgeSize * 0.85f;
            float nameBottom = cy + safeR * 0.78f;
            float nameCy = cy + safeR * 0.08f;
            int nameAlpha = (int) (255 * alphaFactor);
            int nameColor = (nameAlpha << 24) | 0x00FFFFFF;
            drawCenterFileName(c, fileLabel, cx, nameCy, cy, safeR,
                    nameTop, nameBottom, Math.min(d * 10.5f, r * .19f), nameColor);
        }

        /** Draws at most two measured lines; every line is ellipsized to the actual circle chord. */
        private void drawCenterFileName(Canvas c, String value, float cx, float textCy,
                                        float circleCy, float safeR, float top, float bottom,
                                        float maxSize, int color) {
            if (value == null || value.trim().isEmpty()) return;
            paint.setStyle(Paint.Style.FILL);
            paint.setTypeface(Typeface.DEFAULT_BOLD);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setColor(color);

            float size = maxSize;
            float minSize = d * 6.5f;
            ArrayList<String> lines = new ArrayList<>();
            float width = 0f;
            while (size >= minSize) {
                paint.setTextSize(size);
                float y1 = textCy - size * .55f;
                float y2 = textCy + size * .62f;
                width = Math.min(chordWidthAt(y1 - circleCy, safeR), chordWidthAt(y2 - circleCy, safeR)) * .90f;
                width = Math.max(d * 18f, width);
                lines = splitFilename(value.trim(), width, 2);
                float lineH = size * 1.16f;
                if (lines.size() <= 2 && linesFitRegion(lines, size, textCy, circleCy,
                        safeR * .96f, top, bottom, bottom - top)) break;
                size -= d * .5f;
            }
            paint.setTextSize(Math.max(minSize, size));
            if (lines.isEmpty()) lines.add(ellipsizeToWidth(value.trim(), width));
            float lineH = paint.getTextSize() * 1.16f;
            float firstY = textCy - ((lines.size() - 1) * lineH) / 2f;
            Paint.FontMetrics fm = paint.getFontMetrics();
            float baselineOffset = -(fm.ascent + fm.descent) / 2f;
            c.save();
            clipCircle.reset();
            clipCircle.addCircle(cx, circleCy, safeR * .94f, Path.Direction.CW);
            c.clipPath(clipCircle);
            for (int i = 0; i < lines.size(); i++) {
                String line = ellipsizeToWidth(lines.get(i), width);
                c.drawText(line, cx, firstY + i * lineH + baselineOffset, paint);
            }
            c.restore();
        }

        private ArrayList<String> splitFilename(String value, float maxWidth, int maxLines) {
            ArrayList<String> out = new ArrayList<>();
            String remaining = value;
            for (int i = 0; i < maxLines && !remaining.isEmpty(); i++) {
                if (paint.measureText(remaining) <= maxWidth) {
                    out.add(remaining);
                    remaining = "";
                    break;
                }
                int count = paint.breakText(remaining, true, maxWidth, null);
                if (count <= 0) break;
                int cut = count;
                if (i < maxLines - 1) {
                    int space = remaining.lastIndexOf(' ', count);
                    if (space > 0) cut = space;
                }
                if (i == maxLines - 1) {
                    out.add(ellipsizeToWidth(remaining, maxWidth));
                    remaining = "";
                } else {
                    out.add(remaining.substring(0, cut).trim());
                    remaining = remaining.substring(cut).trim();
                }
            }
            return out;
        }

        private String ellipsizeToWidth(String value, float maxWidth) {
            if (value == null || value.isEmpty() || maxWidth <= 1f) return "";
            if (paint.measureText(value) <= maxWidth) return value;
            String ellipsis = "…";
            float available = Math.max(1f, maxWidth - paint.measureText(ellipsis));
            int count = paint.breakText(value, true, available, null);
            String result = value.substring(0, Math.max(0, count)).trim() + ellipsis;
            while (result.length() > 1 && paint.measureText(result) > maxWidth) {
                result = result.substring(0, result.length() - 2) + ellipsis;
            }
            return result;
        }

        private float chordWidthAt(float dy, float r) {
            float absDy = Math.abs(dy);
            if (absDy >= r) return 0f;
            return 2f * (float) Math.sqrt(r * r - absDy * absDy);
        }

        /** Shortens long single-token filenames from the middle so extension stays visible. */
        private String middleShorten(String text, float maxWidth) {
            if (text == null || text.isEmpty() || maxWidth <= 1f) return "";
            if (paint.measureText(text) <= maxWidth) return text;
            String ell = "…";
            float ellW = paint.measureText(ell);
            if (ellW >= maxWidth) return ell;

            int dot = text.lastIndexOf('.');
            String tail;
            String headSrc;
            if (dot > 1 && dot >= text.length() - 6 && dot < text.length() - 1) {
                // Keep a couple of characters before the extension plus the extension itself
                int tailStart = Math.max(dot - 2, text.length() - 8);
                tail = text.substring(tailStart);
                headSrc = text.substring(0, tailStart);
            } else {
                int tailLen = Math.min(4, Math.max(2, text.length() / 4));
                tail = text.substring(text.length() - tailLen);
                headSrc = text.substring(0, text.length() - tailLen);
            }

            if (paint.measureText(ell + tail) >= maxWidth) {
                int fit = paint.breakText(text, true, Math.max(1f, maxWidth - ellW), null);
                return text.substring(0, Math.max(1, fit)).trim() + ell;
            }

            float availHead = maxWidth - ellW - paint.measureText(tail);
            int headFit = paint.breakText(headSrc, true, Math.max(1f, availHead), null);
            String head = headSrc.substring(0, Math.max(1, headFit)).trim();
            String candidate = head + ell + tail;
            while (candidate.length() > 2 && paint.measureText(candidate) > maxWidth && head.length() > 1) {
                head = head.substring(0, head.length() - 1);
                candidate = head + ell + tail;
            }
            return candidate;
        }

        private void drawConstrainedCircleText(Canvas c, String text, float cx, float textCy,
                                               float circleCy, float safeR, float topBound, float bottomBound,
                                               float maxSize, float minSize, Typeface face, int maxLines,
                                               int textColor, boolean isFileName) {
            if (text == null || text.isEmpty() || safeR <= 1f || bottomBound <= topBound) return;
            paint.setStyle(Paint.Style.FILL);
            paint.setTypeface(face);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setColor(textColor);

            ArrayList<String> bestLines = null;
            float bestSize = minSize;
            float maxAvailH = bottomBound - topBound;
            float midChord = chordWidthAt(textCy - circleCy, safeR);

            for (float size = maxSize; size >= minSize - 0.1f; size -= d * 0.5f) {
                float trySize = Math.max(minSize, size);
                paint.setTextSize(trySize);
                ArrayList<String> lines = wrapWords(text, Math.max(d * 10f, midChord));
                if (lines.size() > maxLines) continue;
                if (linesFitRegion(lines, trySize, textCy, circleCy, safeR, topBound, bottomBound, maxAvailH)) {
                    bestLines = lines;
                    bestSize = trySize;
                    break;
                }
            }

            if (bestLines == null) {
                bestSize = minSize;
                paint.setTextSize(bestSize);
                if (isFileName) {
                    bestLines = new ArrayList<>();
                    float wTop = chordWidthAt((textCy - bestSize * 0.48f) - circleCy, safeR);
                    float wBot = chordWidthAt((textCy + bestSize * 0.48f) - circleCy, safeR);
                    float availW = Math.max(d * 14f, Math.min(wTop, wBot));
                    bestLines.add(middleShorten(text.trim(), availW));
                } else {
                    bestLines = wrapAndEllipsize(text, bestSize, textCy, circleCy, safeR, maxAvailH, maxLines);
                }
            }

            c.save();
            clipCircle.reset();
            clipCircle.addCircle(cx, circleCy, safeR + d * 1.5f, Path.Direction.CW);
            c.clipPath(clipCircle);

            paint.setTextSize(bestSize);
            float lineHeight = bestSize * 1.18f;
            Paint.FontMetrics fm = paint.getFontMetrics();
            float totalSpan = (bestLines.size() - 1) * lineHeight;
            float firstCenterY = textCy - totalSpan / 2f;
            float baselineOffset = -(fm.ascent + fm.descent) / 2f;

            for (int i = 0; i < bestLines.size(); i++) {
                float lineY = firstCenterY + i * lineHeight;
                c.drawText(bestLines.get(i), cx, lineY + baselineOffset, paint);
            }
            c.restore();
        }

        private boolean linesFitRegion(ArrayList<String> lines, float textSize, float textCy,
                                       float circleCy, float safeR, float topBound, float bottomBound,
                                       float maxAvailH) {
            float lineHeight = textSize * 1.18f;
            float totalH = lines.size() * lineHeight;
            if (totalH > maxAvailH) return false;
            float firstCenterY = textCy - ((lines.size() - 1) * lineHeight) / 2f;
            for (int i = 0; i < lines.size(); i++) {
                float lineCenterY = firstCenterY + i * lineHeight;
                float topEdge = lineCenterY - textSize * 0.48f;
                float botEdge = lineCenterY + textSize * 0.48f;
                if (topEdge < topBound || botEdge > bottomBound) return false;
                float wTop = chordWidthAt(topEdge - circleCy, safeR);
                float wBot = chordWidthAt(botEdge - circleCy, safeR);
                float availW = Math.min(wTop, wBot);
                if (paint.measureText(lines.get(i)) > availW) return false;
            }
            return true;
        }

        private ArrayList<String> wrapWords(String text, float maxWidth) {
            ArrayList<String> lines = new ArrayList<>();
            String[] words = text.trim().split("\\s+");
            String current = "";
            for (String w : words) {
                String candidate = current.isEmpty() ? w : current + " " + w;
                if (!current.isEmpty() && paint.measureText(candidate) > maxWidth) {
                    lines.add(current);
                    current = w;
                } else {
                    current = candidate;
                }
            }
            if (!current.isEmpty()) lines.add(current);
            return lines;
        }

        private ArrayList<String> wrapAndEllipsize(String text, float textSize, float textCy,
                                                   float circleCy, float safeR, float maxAvailH, int maxLines) {
            ArrayList<String> out = new ArrayList<>();
            float lineHeight = textSize * 1.18f;
            int allowedLines = Math.max(1, Math.min(maxLines, (int) Math.floor(maxAvailH / lineHeight)));
            String remaining = text.trim();
            float firstCenterY = textCy - ((allowedLines - 1) * lineHeight) / 2f;

            for (int i = 0; i < allowedLines && !remaining.isEmpty(); i++) {
                float lineCenterY = firstCenterY + i * lineHeight;
                float wTop = chordWidthAt((lineCenterY - textSize * 0.48f) - circleCy, safeR);
                float wBot = chordWidthAt((lineCenterY + textSize * 0.48f) - circleCy, safeR);
                float availW = Math.max(d * 16f, Math.min(wTop, wBot));
                boolean isLast = (i == allowedLines - 1);
                if (paint.measureText(remaining) <= availW) {
                    out.add(remaining);
                    break;
                }
                int count = paint.breakText(remaining, true, availW, null);
                if (count <= 0) break;
                if (!isLast) {
                    int space = remaining.lastIndexOf(' ', count);
                    int cut = space > 0 ? space : count;
                    out.add(remaining.substring(0, cut).trim());
                    remaining = remaining.substring(cut).trim();
                } else {
                    String ellipsis = "…";
                    float ellW = paint.measureText(ellipsis);
                    int fit = paint.breakText(remaining, true, Math.max(1f, availW - ellW), null);
                    out.add(remaining.substring(0, Math.max(1, fit)).trim() + ellipsis);
                    break;
                }
            }
            return out;
        }

        private int hitTest(float x, float y) {
            for (int i = 0; i < labels.length; i++) {
                if (Math.hypot(x - bx[i], y - by[i]) <= br[i] + d * 4f) return i;
            }
            return -1;
        }

        private float angleFromCenter(float x, float y) {
            return (float) Math.atan2(y - getHeight() / 2f, x - getWidth() / 2f);
        }

        @Override
        public boolean onTouchEvent(MotionEvent e) {
            float x = e.getX(), y = e.getY();
            float cx = getWidth() / 2f, cy = getHeight() / 2f;
            int action = e.getActionMasked();

            if (action == MotionEvent.ACTION_DOWN) {
                angularVelocity = 0f;
                dragging = false;
                downX = lastX = x;
                downY = y;
                lastAngle = angleFromCenter(x, y);
                lastMoveMs = e.getEventTime();
                pressed = hitTest(x, y);
                invalidate();
                return true;
            } else if (action == MotionEvent.ACTION_MOVE) {
                if (!dragging && Math.hypot(x - downX, y - downY) > touchSlop) {
                    dragging = true;
                    pressed = -1;
                }
                if (dragging) {
                    float dAngle;
                    float distFromCenter = (float) Math.hypot(x - cx, y - cy);
                    if (distFromCenter > d * 28f) {
                        float curAngle = angleFromCenter(x, y);
                        dAngle = normalizeAngle(curAngle - lastAngle);
                        lastAngle = curAngle;
                    } else {
                        dAngle = (x - lastX) / Math.max(d * 110f, getWidth() * 0.35f);
                        lastAngle = angleFromCenter(x, y);
                    }
                    lastX = x;
                    long now = e.getEventTime();
                    float dtFrames = Math.max(0.5f, (now - lastMoveMs) / 16.6f);
                    lastMoveMs = now;
                    wheelAngle += dAngle;
                    swirlAngle += dAngle;
                    float instVel = dAngle / dtFrames;
                    angularVelocity = angularVelocity * 0.55f + instVel * 0.45f;
                    invalidate();
                }
                return true;
            } else if (action == MotionEvent.ACTION_UP) {
                int chosen = pressed;
                pressed = -1;
                if (!dragging && chosen >= 0 && chosen == hitTest(x, y)) {
                    performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
                    pick.accept(chosen);
                }
                dragging = false;
                invalidate();
                return true;
            } else if (action == MotionEvent.ACTION_CANCEL) {
                pressed = -1;
                dragging = false;
                invalidate();
                return true;
            }
            return super.onTouchEvent(e);
        }
    }

    @Override
    public void onBackPressed() {
        if (busy) return;
        if (subPage) showWheel(false); else super.onBackPressed();
    }

    private void run(String action) {
        if (busy) return;
        busy = true;
        addRow(column(), card("Working…"));
        new Thread(() -> {
            String message;
            try {
                if (action.equals("To PDF") && inputMime().startsWith("image/")) message = makePdf();
                else if (action.equals("Compress") || action.equals("To JPG") || action.equals("To PNG") || action.equals("To WebP")) message = convert(action);
                else if (action.equals("Rotate 90°")) message = inputMime().startsWith("image/") ? transform(action) : rotatePdf();
                else if (action.equals("Resize 50%") || action.equals("Crop square") || action.equals("Grayscale") || action.equals("Flip horizontal")) message = transform(action);
                else if (action.equals("OCR image")) message = ocrImages();
                else if (action.equals("OCR PDF")) message = ocrPdfs();
                else if (action.equals("Strip metadata")) message = inputMime().startsWith("image/") ? stripImageMetadata() : stripPdfMetadata();
                else if (action.equals("Audio info") || action.equals("Video info")) message = mediaDetails(action.startsWith("Audio"));
                else if (action.equals("Extract audio")) message = extractAudio();
                else if (action.equals("Trim 30s")) message = trimMedia();
                else if (action.equals("To M4A")) message = audioToM4a();
                else if (action.equals("List contents")) message = listArchive();
                else if (action.equals("Extract ZIP")) message = extractZip();
                else if (action.equals("Create ZIP")) message = createZip();
                else message = runDocumentAction(action);
            } catch (Exception | OutOfMemoryError e) {
                message = "Could not finish: " + (e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
            }
            final String done = message;
            runOnUiThread(() -> showResult(done, outputMime()));
        }).start();
    }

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
        return "Saved " + outputs.size() + " file(s) (" + Math.max(1, total / 1024) + " KB) in Pictures/OpenIn.";
    }

    private String transform(String action) throws IOException {
        long total = 0;
        for (int i = 0; i < inputs.size(); i++) {
            Bitmap source = load(inputs.get(i), 4096);
            Bitmap edited;
            if (action.equals("Resize 50%")) {
                edited = Bitmap.createScaledBitmap(source, Math.max(1, source.getWidth() / 2),
                        Math.max(1, source.getHeight() / 2), true);
            } else if (action.equals("Rotate 90°")) {
                Matrix m = new Matrix();
                m.postRotate(90);
                edited = Bitmap.createBitmap(source, 0, 0, source.getWidth(), source.getHeight(), m, true);
            } else if (action.equals("Crop square")) {
                int side = Math.min(source.getWidth(), source.getHeight());
                int left = (source.getWidth() - side) / 2, top = (source.getHeight() - side) / 2;
                edited = Bitmap.createBitmap(source, left, top, side, side);
            } else if (action.equals("Flip horizontal")) {
                Matrix m = new Matrix();
                m.setScale(-1, 1);
                edited = Bitmap.createBitmap(source, 0, 0, source.getWidth(), source.getHeight(), m, true);
            } else if (action.equals("Grayscale")) {
                edited = Bitmap.createBitmap(source.getWidth(), source.getHeight(), Bitmap.Config.ARGB_8888);
                Canvas c = new Canvas(edited);
                Paint paint = new Paint();
                paint.setColorFilter(new ColorMatrixColorFilter(new ColorMatrix(new float[]{
                        .213f, .715f, .072f, 0, 0,
                        .213f, .715f, .072f, 0, 0,
                        .213f, .715f, .072f, 0, 0,
                        0, 0, 0, 1, 0
                })));
                c.drawBitmap(source, 0, 0, paint);
            } else {
                throw new IOException("Unsupported image action.");
            }
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            edited.compress(Bitmap.CompressFormat.PNG, 100, bytes);
            save(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_PICTURES,
                    outputName(inputs.get(i), "png", inputs.size() > 1 ? "_edited_" + (i + 1) : "_edited"),
                    "image/png", bytes::writeTo);
            total += bytes.size();
            if (edited != source) edited.recycle();
            source.recycle();
        }
        return "Saved " + outputs.size() + " PNG file(s) (" + Math.max(1, total / 1024) + " KB) in Pictures/OpenIn.";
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
        return "Saved PDF in Downloads/OpenIn.";
    }

    private String runDocumentAction(String action) throws Exception {
        if (action.equals("Merge PDFs")) return mergePdfs();
        if (action.equals("Split pages")) return splitPdfPages();
        if (action.equals("Extract text") || action.equals("To TXT")) return extractDocumentText();
        if (action.equals("Redact text")) return redactSensitiveText();
        if (action.equals("Clean text")) return cleanText();
        if (action.equals("To HTML") || action.equals("To Markdown") || action.equals("To PDF") || action.equals("To DOCX")) {
            return convertTextDocument(action);
        }
        throw new IOException("Unsupported conversion for this file.");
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
            saveDownload(outputName(inputs.get(0), "pdf", "_merged"), "application/pdf", merged::save);
        } finally {
            merged.close();
        }
        return "Saved merged PDF in Downloads/OpenIn.";
    }

    private String splitPdfPages() throws Exception {
        if (inputs.size() != 1) throw new IOException("Select one PDF to split.");
        int count = 0;
        try (PDDocument source = PDDocument.load(getContentResolver().openInputStream(inputs.get(0)))) {
            for (int i = 0; i < source.getNumberOfPages(); i++) {
                try (PDDocument pageDoc = new PDDocument()) {
                    pageDoc.importPage(source.getPage(i));
                    saveDownload(outputName(inputs.get(0), "pdf", "_page_" + (i + 1)), "application/pdf", pageDoc::save);
                    count++;
                }
            }
        }
        return "Saved " + count + " PDF page(s) in Downloads/OpenIn.";
    }

    private String rotatePdf() throws Exception {
        int count = 0;
        for (Uri uri : inputs) {
            try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                for (PDPage page : doc.getPages()) page.setRotation((page.getRotation() + 90) % 360);
                saveDownload(outputName(uri, "pdf", "_rotated"), "application/pdf", doc::save);
                count++;
            }
        }
        return "Saved " + count + " rotated PDF file(s) in Downloads/OpenIn.";
    }

    private String extractDocumentText() throws Exception {
        StringBuilder all = new StringBuilder();
        for (Uri uri : inputs) {
            String name = displayName(uri).toLowerCase(Locale.ROOT);
            if (name.endsWith(".docx")) all.append(readDocxText(uri));
            else if (name.endsWith(".txt") || name.endsWith(".md") || name.endsWith(".html") || name.endsWith(".htm")) all.append(readText(uri));
            else if ("application/pdf".equals(getContentResolver().getType(uri)) || name.endsWith(".pdf")) {
                try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                    all.append(new PDFTextStripper().getText(doc));
                }
            } else {
                throw new IOException("Text extraction supports PDF, DOCX, TXT, Markdown and HTML.");
            }
            all.append("\n\n");
        }
        byte[] data = all.toString().getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", ""), "text/plain", out -> out.write(data));
        return "Saved TXT in Downloads/OpenIn.";
    }

    private String convertTextDocument(String action) throws Exception {
        StringBuilder content = new StringBuilder();
        for (Uri uri : inputs) {
            String name = displayName(uri).toLowerCase(Locale.ROOT);
            if (name.endsWith(".docx")) {
                content.append(readDocxText(uri));
            } else if (name.endsWith(".pdf") || "application/pdf".equals(getContentResolver().getType(uri))) {
                try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                    content.append(new PDFTextStripper().getText(doc));
                }
            } else {
                content.append(readText(uri));
            }
            content.append("\n\n");
        }
        String text = content.toString();
        if (action.equals("To DOCX")) {
            saveDownload(outputName(inputs.get(0), "docx", ""),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    out -> writeDocx(text, out));
            return "Saved DOCX in Downloads/OpenIn.";
        }
        if (action.equals("To PDF")) {
            PdfDocument pdf = new PdfDocument();
            try {
                int pageNo = 1, y = 48;
                PdfDocument.Page page = pdf.startPage(new PdfDocument.PageInfo.Builder(595, 842, pageNo).create());
                Canvas canvas = page.getCanvas();
                Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
                paint.setTextSize(11);
                paint.setColor(Color.BLACK);
                for (String line : text.split("\n", -1)) {
                    String remaining = line;
                    do {
                        if (y > 800) {
                            pdf.finishPage(page);
                            pageNo++;
                            y = 48;
                            page = pdf.startPage(new PdfDocument.PageInfo.Builder(595, 842, pageNo).create());
                            canvas = page.getCanvas();
                        }
                        if (paint.measureText(remaining) > 535 && remaining.length() > 1) {
                            int cut = Math.max(1, paint.breakText(remaining, true, 535, null));
                            canvas.drawText(remaining.substring(0, cut), 30, y, paint);
                            remaining = remaining.substring(cut);
                            y += 16;
                        } else {
                            canvas.drawText(remaining, 30, y, paint);
                            remaining = "";
                            y += 16;
                        }
                    } while (!remaining.isEmpty());
                }
                pdf.finishPage(page);
                saveDownload(outputName(inputs.get(0), "pdf", ""), "application/pdf", pdf::writeTo);
            } finally {
                pdf.close();
            }
            return "Saved PDF in Downloads/OpenIn.";
        }
        String ext, mime, output;
        if (action.equals("To HTML")) {
            ext = "html";
            mime = "text/html";
            output = "<!doctype html><meta charset=\"utf-8\"><pre>" + escapeHtml(text) + "</pre>";
        } else if (action.equals("To Markdown")) {
            ext = "md";
            mime = "text/markdown";
            output = text;
        } else {
            ext = "txt";
            mime = "text/plain";
            output = text;
        }
        byte[] bytes = output.getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), ext, ""), mime, out -> out.write(bytes));
        return "Saved ." + ext + " in Downloads/OpenIn.";
    }

    private String ocrImages() throws Exception {
        TextRecognizer recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
        StringBuilder all = new StringBuilder();
        try {
            for (Uri uri : inputs) {
                InputImage image = InputImage.fromFilePath(this, uri);
                all.append(Tasks.await(recognizer.process(image)).getText()).append("\n\n");
            }
        } finally {
            recognizer.close();
        }
        String result = all.toString();
        if (result.trim().isEmpty()) throw new IOException("No readable text detected.");
        byte[] bytes = result.getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", "_ocr"), "text/plain", out -> out.write(bytes));
        return "Saved OCR text in Downloads/OpenIn.";
    }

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
                        try {
                            all.append("--- Page ").append(i + 1).append(" ---\n")
                                    .append(Tasks.await(recognizer.process(InputImage.fromBitmap(bitmap, 0))).getText())
                                    .append("\n\n");
                        } finally {
                            bitmap.recycle();
                        }
                        pages++;
                    }
                }
            }
        } finally {
            recognizer.close();
        }
        String result = all.toString();
        if (result.trim().isEmpty()) throw new IOException("No readable text detected.");
        byte[] bytes = result.getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", "_ocr"), "text/plain", out -> out.write(bytes));
        return "Saved OCR text (" + pages + " pages) in Downloads/OpenIn.";
    }

    private String stripImageMetadata() throws Exception {
        int count = 0;
        for (Uri uri : inputs) {
            Bitmap bitmap = load(uri, 4096);
            try {
                save(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_PICTURES,
                        outputName(uri, "png", "_clean"), "image/png",
                        out -> {
                            if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)) {
                                throw new IOException("PNG encoding failed.");
                            }
                        });
                count++;
            } finally {
                bitmap.recycle();
            }
        }
        return "Saved " + count + " clean PNG file(s) in Pictures/OpenIn.";
    }

    private String stripPdfMetadata() throws Exception {
        int count = 0;
        for (Uri uri : inputs) {
            try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                PDDocumentInformation info = doc.getDocumentInformation();
                info.setTitle("");
                info.setAuthor("");
                info.setSubject("");
                info.setKeywords("");
                info.setCreator("");
                info.setProducer("");
                info.setCreationDate(null);
                info.setModificationDate(null);
                doc.getDocumentCatalog().setMetadata(null);
                saveDownload(outputName(uri, "pdf", "_clean"), "application/pdf", doc::save);
                count++;
            }
        }
        return "Saved " + count + " clean PDF file(s) in Downloads/OpenIn.";
    }

    private String redactSensitiveText() throws Exception {
        StringBuilder all = new StringBuilder();
        for (Uri uri : inputs) {
            String name = displayName(uri).toLowerCase(Locale.ROOT);
            if (name.endsWith(".pdf") || "application/pdf".equals(getContentResolver().getType(uri))) {
                try (PDDocument doc = PDDocument.load(getContentResolver().openInputStream(uri))) {
                    all.append(new PDFTextStripper().getText(doc));
                }
            } else if (name.endsWith(".docx")) {
                all.append(readDocxText(uri));
            } else if (name.endsWith(".txt") || name.endsWith(".md") || name.endsWith(".html") || name.endsWith(".htm")) {
                all.append(readText(uri));
            } else {
                throw new IOException("Redaction supports PDF, DOCX, TXT, Markdown and HTML.");
            }
            all.append("\n\n");
        }
        String redacted = all.toString();
        redacted = Pattern.compile("(?i)\\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}\\b").matcher(redacted).replaceAll("[REDACTED EMAIL]");
        redacted = Pattern.compile("(?<!\\d)(?:\\+?\\d[\\d .()\\-]{7,}\\d)(?!\\d)").matcher(redacted).replaceAll("[REDACTED PHONE]");
        redacted = Pattern.compile("(?<!\\d)\\d{12}(?!\\d)").matcher(redacted).replaceAll("[REDACTED ID]");
        byte[] bytes = redacted.getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", "_redacted"), "text/plain", out -> out.write(bytes));
        return "Saved redacted text copy in Downloads/OpenIn.";
    }

    private String cleanText() throws Exception {
        StringBuilder all = new StringBuilder();
        for (Uri uri : inputs) all.append(readText(uri)).append("\n");
        String cleaned = all.toString()
                .replace("\r\n", "\n")
                .replaceAll("[\t ]+", " ")
                .replaceAll("(?m)^\\s+|\\s+$", "")
                .replaceAll("\n{3,}", "\n\n")
                .trim() + "\n";
        byte[] data = cleaned.getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", "_clean"), "text/plain", out -> out.write(data));
        return "Saved cleaned TXT in Downloads/OpenIn.";
    }

    private String mediaDetails(boolean audio) throws Exception {
        StringBuilder report = new StringBuilder();
        for (Uri uri : inputs) {
            MediaMetadataRetriever r = new MediaMetadataRetriever();
            try {
                r.setDataSource(this, uri);
                report.append(displayName(uri))
                        .append("\nDuration: ").append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)).append(" ms")
                        .append("\nMIME: ").append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE)).append("\n");
                if (!audio) {
                    report.append("Resolution: ")
                            .append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH))
                            .append(" × ")
                            .append(r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT))
                            .append("\n");
                }
                report.append("\n");
            } finally {
                r.release();
            }
        }
        byte[] data = report.toString().getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", "_info"), "text/plain", out -> out.write(data));
        return "Saved media details in Downloads/OpenIn.";
    }

    private String remuxMedia(boolean audioOnly, boolean trim) throws Exception {
        if (inputs.size() != 1) throw new IOException("Choose one media file.");
        Uri uri = inputs.get(0);
        File temp = new File(getCacheDir(), "openin_" + System.currentTimeMillis() + ".mp4");
        MediaExtractor extractor = new MediaExtractor();
        MediaMuxer muxer = null;
        boolean started = false;
        try {
            extractor.setDataSource(this, uri, null);
            muxer = new MediaMuxer(temp.getAbsolutePath(), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            int[] map = new int[extractor.getTrackCount()];
            Arrays.fill(map, -1);
            int trackCount = 0;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                MediaFormat f = extractor.getTrackFormat(i);
                String mime = f.getString(MediaFormat.KEY_MIME);
                boolean isAudio = mime != null && mime.startsWith("audio/");
                if (audioOnly && !isAudio) continue;
                map[i] = muxer.addTrack(f);
                trackCount++;
            }
            if (trackCount == 0) throw new IOException(audioOnly ? "No audio track found." : "No compatible tracks found.");
            muxer.start();
            started = true;
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            long endUs = trim ? 30_000_000L : Long.MAX_VALUE;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                if (map[i] < 0) continue;
                extractor.selectTrack(i);
                extractor.seekTo(0, MediaExtractor.SEEK_TO_CLOSEST_SYNC);
                MediaFormat f = extractor.getTrackFormat(i);
                int max = f.containsKey(MediaFormat.KEY_MAX_INPUT_SIZE) ? f.getInteger(MediaFormat.KEY_MAX_INPUT_SIZE) : 1024 * 1024;
                ByteBuffer buffer = ByteBuffer.allocateDirect(Math.max(64 * 1024, Math.min(max, 4 * 1024 * 1024)));
                while (true) {
                    buffer.clear();
                    int size = extractor.readSampleData(buffer, 0);
                    if (size < 0) break;
                    long time = extractor.getSampleTime();
                    if (time < 0 || time > endUs) break;
                    info.set(0, size, time, extractor.getSampleFlags());
                    muxer.writeSampleData(map[i], buffer, info);
                    if (!extractor.advance()) break;
                }
                extractor.unselectTrack(i);
            }
            muxer.stop();
            started = false;
        } finally {
            extractor.release();
            if (muxer != null) {
                if (started) try { muxer.stop(); } catch (Exception ignored) {}
                muxer.release();
            }
        }
        String name = outputName(uri, audioOnly ? "m4a" : "mp4", audioOnly ? "_audio" : (trim ? "_30s" : "_out"));
        saveDownload(name, audioOnly ? "audio/mp4" : "video/mp4", out -> {
            try (InputStream in = new FileInputStream(temp)) {
                byte[] b = new byte[8192];
                int n;
                while ((n = in.read(b)) != -1) out.write(b, 0, n);
            }
        });
        temp.delete();
        return audioOnly ? "Saved audio track in Downloads/OpenIn." : "Saved 30s clip in Downloads/OpenIn.";
    }

    private String extractAudio() throws Exception { return remuxMedia(true, false); }
    private String trimMedia() throws Exception { return remuxMedia(false, true); }

    private String audioToM4a() throws Exception {
        if (inputs.size() != 1) throw new IOException("Choose one audio file.");
        String mime = inputMime();
        if (!mime.equals("audio/mp4") && !mime.equals("audio/aac") && !mime.equals("audio/mp4a-latm")) {
            throw new IOException("M4A export supports AAC audio in MP4/M4A containers.");
        }
        return remuxMedia(true, false);
    }

    private String listArchive() throws Exception {
        if (inputs.size() != 1) throw new IOException("Choose one ZIP archive.");
        StringBuilder report = new StringBuilder("Archive contents\n\n");
        int count = 0;
        long total = 0;
        try (ZipInputStream zip = new ZipInputStream(getContentResolver().openInputStream(inputs.get(0)))) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                if (++count > 2000) throw new IOException("Archive exceeds 2,000 entries.");
                report.append(entry.isDirectory() ? "[Folder] " : "[File]   ")
                        .append(entry.getName())
                        .append(entry.isDirectory() ? "" : " (" + Math.max(0, entry.getSize()) + " bytes)")
                        .append('\n');
                if (entry.getSize() > 0) total += entry.getSize();
            }
        }
        if (count == 0) throw new IOException("Empty or unsupported ZIP archive.");
        report.append("\nEntries: ").append(count).append("\nSize: ").append(total).append(" bytes\n");
        byte[] data = report.toString().getBytes(StandardCharsets.UTF_8);
        saveDownload(outputName(inputs.get(0), "txt", "_contents"), "text/plain", out -> out.write(data));
        return "Saved listing (" + count + " entries) in Downloads/OpenIn.";
    }

    private String extractZip() throws Exception {
        if (inputs.size() != 1) throw new IOException("Choose one ZIP archive.");
        int count = 0;
        long total = 0;
        final long maxTotal = 512L * 1024 * 1024;
        HashSet<String> names = new HashSet<>();
        try (ZipInputStream zip = new ZipInputStream(getContentResolver().openInputStream(inputs.get(0)))) {
            ZipEntry entry;
            byte[] buffer = new byte[8192];
            while ((entry = zip.getNextEntry()) != null) {
                if (entry.isDirectory()) continue;
                if (++count > 2000) throw new IOException("Archive exceeds 2,000 files.");
                String raw = entry.getName().replace('\\', '/');
                if (raw.startsWith("/") || raw.matches("^[A-Za-z]:.*")) throw new IOException("Blocked unsafe path in archive.");
                String[] parts = raw.split("/");
                for (String part : parts) if (part.equals("..")) throw new IOException("Blocked unsafe path in archive.");
                String base = parts.length == 0 ? "file" : parts[parts.length - 1];
                base = base.replaceAll("[^A-Za-z0-9._ -]", "_").trim();
                if (base.isEmpty() || base.equals(".") || base.equals("..")) base = "extracted_" + count;
                String unique = base;
                int suffix = 1;
                while (names.contains(unique.toLowerCase(Locale.ROOT))) unique = suffix++ + "_" + base;
                names.add(unique.toLowerCase(Locale.ROOT));
                ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                int n;
                while ((n = zip.read(buffer)) != -1) {
                    total += n;
                    if (total > maxTotal) throw new IOException("Extracted size exceeds 512 MB limit.");
                    bytes.write(buffer, 0, n);
                }
                byte[] content = bytes.toByteArray();
                String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extensionOf(unique));
                saveDownload("openin_" + unique, mime == null ? "application/octet-stream" : mime, out -> out.write(content));
            }
        }
        if (count == 0) throw new IOException("No files found in archive.");
        return "Extracted " + count + " file(s) (" + Math.max(1, total / 1024) + " KB) to Downloads/OpenIn.";
    }

    private String createZip() throws Exception {
        if (inputs.isEmpty()) throw new IOException("Select at least one file.");
        saveDownload(outputName(inputs.get(0), "zip", inputs.size() > 1 ? "_bundle" : ""), "application/zip", out -> {
            try (ZipOutputStream zip = new ZipOutputStream(out)) {
                zip.setLevel(Deflater.DEFAULT_COMPRESSION);
                byte[] buffer = new byte[8192];
                HashSet<String> used = new HashSet<>();
                for (int i = 0; i < inputs.size(); i++) {
                    String name = displayName(inputs.get(i)).replaceAll("[/\\\\]", "_");
                    if (name.isEmpty()) name = "file_" + (i + 1);
                    String candidate = name;
                    int suffix = 1;
                    while (used.contains(candidate.toLowerCase(Locale.ROOT))) candidate = suffix++ + "_" + name;
                    used.add(candidate.toLowerCase(Locale.ROOT));
                    zip.putNextEntry(new ZipEntry(candidate));
                    try (InputStream in = getContentResolver().openInputStream(inputs.get(i))) {
                        int n;
                        while ((n = in.read(buffer)) != -1) zip.write(buffer, 0, n);
                    }
                    zip.closeEntry();
                }
            }
        });
        return "Saved ZIP (" + inputs.size() + " file(s)) in Downloads/OpenIn.";
    }

    private String extensionOf(String name) {
        int dot = name.lastIndexOf('.');
        return dot >= 0 && dot < name.length() - 1 ? name.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
    }

    private String readText(Uri uri) throws IOException {
        StringBuilder b = new StringBuilder();
        try (InputStream in = getContentResolver().openInputStream(uri);
             BufferedReader r = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = r.readLine()) != null) b.append(line).append('\n');
        }
        return b.toString();
    }

    private void writeDocx(String text, OutputStream target) throws IOException {
        try (ZipOutputStream zip = new ZipOutputStream(target)) {
            putZipText(zip, "[Content_Types].xml",
                    "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/></Types>");
            putZipText(zip, "_rels/.rels",
                    "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/></Relationships>");
            StringBuilder xml = new StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body>");
            for (String line : text.replace("\r", "").split("\n", -1)) {
                xml.append("<w:p><w:r><w:t xml:space=\"preserve\">").append(escapeXml(line)).append("</w:t></w:r></w:p>");
            }
            xml.append("<w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/></w:sectPr></w:body></w:document>");
            putZipText(zip, "word/document.xml", xml.toString());
            zip.finish();
        }
    }

    private void putZipText(ZipOutputStream zip, String name, String value) throws IOException {
        zip.putNextEntry(new ZipEntry(name));
        zip.write(value.getBytes(StandardCharsets.UTF_8));
        zip.closeEntry();
    }

    private String escapeXml(String value) {
        return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\"", "&quot;").replace("'", "&apos;");
    }

    private String readDocxText(Uri uri) throws IOException {
        StringBuilder b = new StringBuilder();
        try (ZipInputStream zip = new ZipInputStream(getContentResolver().openInputStream(uri))) {
            ZipEntry e;
            while ((e = zip.getNextEntry()) != null) {
                if (e.getName().equals("word/document.xml")) {
                    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = zip.read(buf)) > 0) bytes.write(buf, 0, n);
                    String xml = bytes.toString(StandardCharsets.UTF_8.name())
                            .replaceAll("(?i)</w:p>", "\n")
                            .replaceAll("<[^>]+>", "")
                            .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                            .replace("&quot;", "\"").replace("&apos;", "'");
                    b.append(xml);
                    break;
                }
            }
        }
        return b.toString();
    }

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

    private String escapeHtml(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
    }

    private interface Writer {
        void write(OutputStream out) throws IOException;
    }

    private void saveDownload(String name, String mime, Writer writer) throws IOException {
        save(MediaStore.Downloads.EXTERNAL_CONTENT_URI, Environment.DIRECTORY_DOWNLOADS, name, mime, writer);
    }

    private void save(Uri collection, String folder, String name, String mime, Writer writer) throws IOException {
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, folder + "/OpenIn");
        Uri uri = getContentResolver().insert(collection, values);
        if (uri == null) throw new IOException("Unable to create output file.");
        try (OutputStream out = getContentResolver().openOutputStream(uri)) {
            writer.write(out);
        } catch (IOException e) {
            getContentResolver().delete(uri, null, null);
            throw e;
        }
        outputs.add(uri);
    }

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
        addRow(box, card(message));
        if (!outputs.isEmpty()) {
            addRow(box, pill("Share", true, v -> {
                Intent send = new Intent(outputs.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE).setType(mime);
                if (outputs.size() == 1) send.putExtra(Intent.EXTRA_STREAM, outputs.get(0));
                else send.putParcelableArrayListExtra(Intent.EXTRA_STREAM, outputs);
                ClipData clip = ClipData.newRawUri("", outputs.get(0));
                for (int i = 1; i < outputs.size(); i++) clip.addItem(new ClipData.Item(outputs.get(i)));
                send.setClipData(clip);
                send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivity(Intent.createChooser(send, "Share"));
            }));
        }
        addRow(box, pill("Done", false, v -> finish()));
    }
}
