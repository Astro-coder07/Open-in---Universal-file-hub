package com.openin.app;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.view.View;
import java.util.Random;

/** Dark backdrop with restrained cool-color accents, fine particles and thin rings. */
class ParticleView extends View {
    protected final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    protected final float d;
    protected float swirlAngle = 0f;
    protected float swirlBoost = 0f;
    private final float[][] dust = new float[3][140];
    private final float[] points = new float[140];
    private final RectF oval = new RectF();
    private final long start = System.currentTimeMillis();

    ParticleView(Context context) {
        super(context);
        d = getResources().getDisplayMetrics().density;
        Random r = new Random(7);
        for (float[] layer : dust) {
            for (int i = 0; i < layer.length; i += 2) {
                layer[i] = r.nextFloat() * 6.2832f;
                layer[i + 1] = .22f + (float) Math.sqrt(r.nextFloat());
            }
        }
    }

    protected float time() {
        return ValueAnimator.areAnimatorsEnabled() ? (System.currentTimeMillis() - start) / 1000f : 0f;
    }

    @Override
    protected void onDraw(Canvas c) {
        float cx = getWidth() / 2f, cy = getHeight() / 2f, t = time();
        float reach = Math.max(getWidth(), getHeight()) * .62f;
        float boost = Math.min(0.6f, Math.abs(swirlBoost));

        c.drawColor(Color.BLACK);

        // Thin concentric white rings with understated motion arcs
        paint.setStyle(Paint.Style.STROKE);
        float swirlDeg = (float) Math.toDegrees(swirlAngle);
        float sweep = 16f + boost * 14f;
        for (int i = 0; i < 3; i++) {
            float radius = Math.min(getWidth(), getHeight()) * (.48f + i * .17f);
            oval.set(cx - radius, cy - radius, cx + radius, cy + radius);
            paint.setStrokeWidth(d * .6f);
            int ringAlpha = 26 - i * 4;
            paint.setColor((Math.max(10, ringAlpha) << 24) | 0x00FFFFFF);
            c.drawOval(oval, paint);

            paint.setStrokeWidth(d * 1.0f);
            paint.setColor(0x503ABFCB);
            float dir = (i % 2 == 0) ? 1f : -1f;
            c.drawArc(oval, i * 97f + t * 3.5f * dir + swirlDeg * (.12f + i * .03f) * dir,
                    sweep, false, paint);
        }

        // Subtle drifting white particles
        paint.setStrokeCap(Paint.Cap.ROUND);
        int[] layerAlpha = {0x38, 0x4E, 0x66};
        for (int k = 0; k < 3; k++) {
            float layerTwist = swirlAngle * (.05f * (k + 1));
            for (int i = 0; i < points.length; i += 2) {
                float a = dust[k][i] + t * .0025f * (k + 1) + layerTwist;
                float far = dust[k][i + 1] * reach;
                points[i] = cx + (float) Math.cos(a) * far;
                points[i + 1] = cy + (float) Math.sin(a) * far;
            }
            paint.setStrokeWidth(d * (.85f + k * .3f));
            // Keep most particles white; add a small number of muted teal/blue accents.
            paint.setColor((layerAlpha[k] << 24) | 0x00FFFFFF);
            c.drawPoints(points, paint);
            paint.setStrokeWidth(d * (1.0f + k * .25f));
            for (int i = 0; i < points.length; i += 14) {
                int accent = ((i / 14) % 3 == 0) ? 0x663FC7C9 :
                             ((i / 14) % 3 == 1) ? 0x554A91D8 : 0x554D72B8;
                paint.setColor(accent);
                c.drawPoint(points[i], points[i + 1], paint);
            }
        }

        if (ValueAnimator.areAnimatorsEnabled()) postInvalidateOnAnimation();
    }

    /** Subtle rotating cluster of fine white dots inside a circle. */
    protected void cluster(Canvas c, float x, float y, float radius, int count, float opacityScale) {
        float t = time();
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeWidth(d * .95f);
        for (int i = 0; i < count; i++) {
            double h = 1 - 2 * (i + .5) / count;
            double ring = Math.sqrt(1 - h * h);
            double a = i * 2.39996 + t * .22 + swirlAngle * .25;
            int alpha = Math.max(8, Math.min(110, (int) ((24 + 26 * (Math.sin(a) * ring + 1)) * opacityScale)));
            paint.setColor((alpha << 24) | 0x00FFFFFF);
            c.drawPoint(x + (float) (Math.cos(a) * ring) * radius, y + (float) h * radius, paint);
        }
    }
}
