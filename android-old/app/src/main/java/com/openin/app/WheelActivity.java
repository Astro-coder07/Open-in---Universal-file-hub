package com.openin.app;

import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.graphics.pdf.PdfDocument;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.ArrayList;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.regex.Pattern;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDPage;
import com.tom_roush.pdfbox.multipdf.PDFMergerUtility;
import com.tom_roush.pdfbox.text.PDFTextStripper;
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader;

public class WheelActivity extends Activity {
    private final ArrayList<Uri> inputs = new ArrayList<>();
    private final ArrayList<Uri> outputs = new ArrayList<>();
    private boolean busy;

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
        setContentView(scroll);
        return box;
    }

    private void addRow(LinearLayout box, View v) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(260), -2);
        p.topMargin = dp(12);
        box.addView(v, p);
    }

    private TextView label(String text) {
        TextView t = pill(text, 0xFF22221F, null);
        t.setClickable(false);
        return t;
    }

    private void showStart() {
        LinearLayout box = column();
        addRow(box, label("Share a file to Open in, or choose a file here."));
        addRow(box, pill("Choose files", 0xFFA5462C, v -> {
            Intent pick = new Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
                    .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            startActivityForResult(pick, 1);
        }));
        addRow(box, pill("Close", 0xFF44443F, v -> finish()));
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (result != RESULT_OK || data == null) return;
        ClipData clip = data.getClipData();
        if (clip != null) {
            for (int i = 0; i < clip.getItemCount(); i++) inputs.add(clip.getItemAt(i).getUri());
        } else if (data.getData() != null) inputs.add(data.getData());
        if (!inputs.isEmpty()) showWheel();
    }

    private String inputMime() {
        if (inputs.isEmpty()) return "application/octet-stream";
        String mime = getContentResolver().getType(inputs.get(0));
        return mime == null ? "application/octet-stream" : mime.toLowerCase();
    }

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
        String group = inputGroup();
        LinearLayout box = column();
        addRow(box, label(inputs.size() + (inputs.size() == 1 ? " file received" : " files received")));
        addRow(box, label(group + " · processed locally on this device"));

        if (group.equals("Images")) {
            String[] popular = {"Compress", "Convert format", "To PDF", "Resize 50%", "More tools"};
            for (String action : popular) addRow(box, pill(action, 0xFFA5462C, v -> {
                if (action.equals("Convert format")) showImageFormats();
                else if (action.equals("More tools")) showImageMore();
                else run(action);
            }));
        } else if (group.equals("PDF document")) {
            String[] popular = {"Extract text", "Rotate pages 90°", "Split into pages", "More tools"};
            for (String action : popular) addRow(box, pill(action, 0xFFA5462C, v -> {
                if (action.equals("More tools")) showPdfMore(); else run(action);
            }));
        } else if (group.equals("Text document") || group.equals("Office document")) {
            String[] popular = {"Convert document", "Extract text", "More tools"};
            for (String action : popular) addRow(box, pill(action, 0xFFA5462C, v -> {
                if (action.equals("Convert document")) showDocumentFormats();
                else if (action.equals("More tools")) showDocumentMore();
                else run(action);
            }));
        } else {
            addRow(box, label("No offline tools are available for this file type yet."));
        }
        addRow(box, pill("Choose another file", 0xFF44443F, v -> {
            Intent pick = new Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
                    .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            startActivityForResult(pick, 1);
        }));
        addRow(box, pill("Close", 0xFF44443F, v -> finish()));
    }

    private void showImageFormats() {
        LinearLayout box = column(); addRow(box, label("Convert image to"));
        for (String a : new String[]{"To JPG", "To PNG", "To WebP"}) addRow(box, pill(a, 0xFFA5462C, v -> run(a)));
        addRow(box, pill("Back", 0xFF44443F, v -> showWheel()));
    }
    private void showImageMore() {
        LinearLayout box = column(); addRow(box, label("More image tools"));
        for (String a : new String[]{"Rotate 90°", "Crop square", "Grayscale", "Flip horizontal"}) addRow(box, pill(a, 0xFFA5462C, v -> run(a)));
        addRow(box, pill("Back", 0xFF44443F, v -> showWheel()));
    }

    private void showPdfMore() {
        LinearLayout box = column(); addRow(box, label("More PDF tools"));
        for (String a : new String[]{"Merge PDFs (share 2+)", "Extract text", "To HTML", "To Markdown", "Rotate pages 90°", "Split into pages"})
            addRow(box, pill(a, 0xFFA5462C, v -> run(a)));
        addRow(box, pill("Back", 0xFF44443F, v -> showWheel()));
    }

    private void showDocumentFormats() {
        LinearLayout box = column(); addRow(box, label("Available offline document conversions"));
        for (String a : new String[]{"To TXT", "To HTML", "To Markdown", "To PDF"})
            addRow(box, pill(a, 0xFFA5462C, v -> run(a)));
        addRow(box, pill("Back", 0xFF44443F, v -> showWheel()));
    }

    private void showDocumentMore() {
        LinearLayout box = column(); addRow(box, label("More document tools"));
        for (String a : new String[]{"Extract text", "To TXT", "To HTML", "To Markdown", "To PDF"})
            addRow(box, pill(a, 0xFFA5462C, v -> run(a)));
        addRow(box, pill("Back", 0xFF44443F, v -> showWheel()));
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
                else message = runDocumentAction(action);
            } catch (Exception | OutOfMemoryError e) {
                message = "Could not finish: " + (e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
            }
            final String done = message;
            runOnUiThread(() -> showResult(done, action.contains("PDF") || action.equals("Merge PDFs") || action.equals("Split into pages") ? "application/pdf" : action.equals("To JPG") ? "image/jpeg" : action.equals("To PNG") ? "image/png" : action.equals("To WebP") ? "image/webp" : "*/*"));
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
                    "openin_" + System.currentTimeMillis() + "_" + i + "." + ext, mime, bytes::writeTo);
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
                    "openin_edit_" + System.currentTimeMillis() + "_" + i + ".png", "image/png", bytes::writeTo);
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
                    "openin_" + System.currentTimeMillis() + ".pdf", "application/pdf", pdf::writeTo);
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
        if (action.equals("To HTML") || action.equals("To Markdown") || action.equals("To PDF")) return convertTextDocument(action);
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
            saveGeneric("openin_merged_" + System.currentTimeMillis() + ".pdf", "application/pdf", merged::save);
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
                    saveGeneric("openin_page_" + pageNo + "_" + System.currentTimeMillis() + ".pdf", "application/pdf", pageDoc::save);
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
                saveGeneric("openin_rotated_" + System.currentTimeMillis() + ".pdf", "application/pdf", doc::save);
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
        saveGeneric("openin_extracted_" + System.currentTimeMillis() + ".txt", "text/plain", out -> out.write(text.getBytes("UTF-8")));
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
                pdf.finishPage(page); saveGeneric("openin_document_"+System.currentTimeMillis()+".pdf","application/pdf",pdf::writeTo);
            } finally { pdf.close(); }
            return "Created PDF in Downloads/OpenIn.";
        }
        String ext, mime, output;
        if (action.equals("To HTML")) { ext="html"; mime="text/html"; output="<!doctype html><meta charset=\"utf-8\"><pre>"+escapeHtml(text)+"</pre>"; }
        else if (action.equals("To Markdown")) { ext="md"; mime="text/markdown"; output=text; }
        else { ext="txt"; mime="text/plain"; output=text; }
        final byte[] bytes=output.getBytes("UTF-8");
        saveGeneric("openin_converted_"+System.currentTimeMillis()+"."+ext,mime,out->out.write(bytes));
        return "Converted document saved as ."+ext+" in Downloads/OpenIn.";
    }

    private String readText(Uri uri) throws IOException {
        StringBuilder b=new StringBuilder(); try (InputStream in=getContentResolver().openInputStream(uri); BufferedReader r=new BufferedReader(new InputStreamReader(in,"UTF-8"))) { String line; while((line=r.readLine())!=null)b.append(line).append('\n'); } return b.toString();
    }
    private String readDocxText(Uri uri) throws IOException {
        StringBuilder b=new StringBuilder(); try (ZipInputStream zip=new ZipInputStream(getContentResolver().openInputStream(uri))) { ZipEntry e; while((e=zip.getNextEntry())!=null) if(e.getName().equals("word/document.xml")) { ByteArrayOutputStream bytes=new ByteArrayOutputStream(); byte[] buf=new byte[8192]; int n; while((n=zip.read(buf))>0)bytes.write(buf,0,n); String xml=bytes.toString("UTF-8"); xml=xml.replaceAll("(?i)</w:p>","\n").replaceAll("<[^>]+>","").replace("&amp;","&").replace("&lt;","<").replace("&gt;",">").replace("&quot;", "\"").replace("&apos;", "'"); b.append(xml); break; } } return b.toString();
    }
    private String displayName(Uri uri) { String n=uri.getLastPathSegment(); return n==null?"file":n; }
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

    private void showResult(String message, String mime) {
        LinearLayout box = column();
        addRow(box, label(message));
        if (!outputs.isEmpty()) addRow(box, pill("Share", 0xFFA5462C, v -> {
            Intent send = new Intent(outputs.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE).setType(mime);
            if (outputs.size() == 1) send.putExtra(Intent.EXTRA_STREAM, outputs.get(0));
            else send.putParcelableArrayListExtra(Intent.EXTRA_STREAM, outputs);
            ClipData clip = ClipData.newRawUri("", outputs.get(0));
            for (int i = 1; i < outputs.size(); i++) clip.addItem(new ClipData.Item(outputs.get(i)));
            send.setClipData(clip);
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(send, "Share"));
        }));
        addRow(box, pill("Done", 0xFF44443F, v -> finish()));
    }
}
