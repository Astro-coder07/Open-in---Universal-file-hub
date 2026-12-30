package com.openin.app;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.view.View;
import java.util.Random;

/** Black particle tunnel: rings, rays and drifting dust. */
class ParticleView extends View {
    static final int WHITE = 0xFFE9EEF7, BLUE = 0xFF5B93FF, TEAL = 0xFF4FD6D2;
    static final int[] TINTS = {TEAL, BLUE, WHITE};
    protected final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    protected final float d;
    private final float[][] dust = new float[3][520];
    private final RectF oval = new RectF();
    private final long start = System.currentTimeMillis();

    ParticleView(Context context) {
        super(context);
        d = getResources().getDisplayMetrics().density;
        Random r = new Random(7);
        for (float[] layer : dust)
            for (int i = 0; i < layer.length; i += 2) {
                layer[i] = r.nextFloat() * 6.2832f;                  // angle
                layer[i + 1] = .28f + (float) Math.sqrt(r.nextFloat()); // distance
            }
    }

    protected float time() {
        return ValueAnimator.areAnimatorsEnabled() ? (System.currentTimeMillis() - start) / 1000f : 0;
    }

    @Override protected void onDraw(Canvas c) {
        float cx = getWidth() / 2f, cy = getHeight() / 2f, t = time();
        float reach = Math.max(getWidth(), getHeight()) * .62f;
        c.drawColor(Color.BLACK);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(d * .6f);
        paint.setColor(0x1A8FB4FF);
        for (int i = 0; i < 28; i++) {
            float a = i * .2244f + t * .01f, x = (float) Math.cos(a), y = (float) Math.sin(a);
            c.drawLine(cx + x * reach * .45f, cy + y * reach * .45f, cx + x * reach * 1.4f, cy + y * reach * 1.4f, paint);
        }
        for (int i = 0; i < 5; i++) {
            float radius = getWidth() * (.46f + i * .14f);
            oval.set(cx - radius, cy - radius, cx + radius, cy + radius);
            paint.setStrokeWidth(d * .8f);
            paint.setColor(TINTS[i % 3] & 0x00FFFFFF | 0x38000000);
            c.drawOval(oval, paint);
            paint.setStrokeWidth(d * 2);
            paint.setColor(0x99E9EEF7);
            c.drawArc(oval, i * 83 + t * (i % 2 == 0 ? 7 : -5), 24, false, paint);
        }
        paint.setStrokeCap(Paint.Cap.ROUND);
        float[] points = new float[dust[0].length];
        for (int k = 0; k < 3; k++) {
            for (int i = 0; i < points.length; i += 2) {
                float a = dust[k][i] + t * .012f * (k + 1), far = dust[k][i + 1] * reach;
                points[i] = cx + (float) Math.cos(a) * far;
                points[i + 1] = cy + (float) Math.sin(a) * far;
            }
            paint.setStrokeWidth(d * (1f + k * .5f));
            paint.setColor(TINTS[k] & 0x00FFFFFF | 0x88000000);
            c.drawPoints(points, paint);
        }
        if (ValueAnimator.areAnimatorsEnabled()) postInvalidateDelayed(33);
    }

    /** A rotating sphere made of dots. */
    protected void cluster(Canvas c, float x, float y, float radius, int color, int count) {
        float t = time();
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeWidth(d * 1.3f);
        for (int i = 0; i < count; i++) {
            double h = 1 - 2 * (i + .5) / count, ring = Math.sqrt(1 - h * h), a = i * 2.39996 + t * .5;
            int alpha = (int) (70 + 60 * (Math.sin(a) * ring + 1));
            paint.setColor(color & 0x00FFFFFF | alpha << 24);
            c.drawPoint(x + (float) (Math.cos(a) * ring) * radius, y + (float) h * radius, paint);
        }
    }
}
