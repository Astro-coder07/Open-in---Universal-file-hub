export function loadBitmap(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => { URL.revokeObjectURL(url); resolve(image); };
    image.onerror = () => { URL.revokeObjectURL(url); reject(new Error('Could not open this image.')); };
    image.src = url;
  });
}

function canvasOf(width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(width));
  canvas.height = Math.max(1, Math.round(height));
  return canvas;
}

export async function imageCanvas(file, steps = []) {
  const image = await loadBitmap(file);
  if (image.naturalWidth * image.naturalHeight > 32000000) throw new Error('Please choose an image under 32 megapixels.');
  let canvas = canvasOf(image.naturalWidth, image.naturalHeight);
  canvas.getContext('2d').drawImage(image, 0, 0);
  for (const step of steps) {
    const w = canvas.width;
    const h = canvas.height;
    if (step.type === 'rotate') {
      const next = canvasOf(h, w);
      const ctx = next.getContext('2d');
      ctx.translate(h, 0);
      ctx.rotate(Math.PI / 2);
      ctx.drawImage(canvas, 0, 0);
      canvas = next;
    } else if (step.type === 'crop') {
      const x = Math.max(0, Math.min(w - 1, Math.round(step.x * w)));
      const y = Math.max(0, Math.min(h - 1, Math.round(step.y * h)));
      const cw = Math.max(1, Math.min(w - x, Math.round(step.w * w)));
      const ch = Math.max(1, Math.min(h - y, Math.round(step.h * h)));
      const next = canvasOf(cw, ch);
      next.getContext('2d').drawImage(canvas, x, y, cw, ch, 0, 0, cw, ch);
      canvas = next;
    } else if (step.type === 'background') {
      const ctx = canvas.getContext('2d');
      const pixels = ctx.getImageData(0, 0, w, h);
      const offset = (Math.min(h - 1, Math.floor(step.y * h)) * w + Math.min(w - 1, Math.floor(step.x * w))) * 4;
      const [r, g, b] = pixels.data.slice(offset, offset + 3);
      const tolerance = Number(step.tolerance || 45);
      for (let i = 0; i < pixels.data.length; i += 4) {
        const distance = Math.hypot(pixels.data[i] - r, pixels.data[i + 1] - g, pixels.data[i + 2] - b);
        if (distance <= tolerance) pixels.data[i + 3] = 0;
      }
      ctx.putImageData(pixels, 0, 0);
    } else if (step.type === 'arrow' || step.type === 'highlight') {
      const ctx = canvas.getContext('2d');
      const x1 = step.x * w, y1 = step.y * h, x2 = step.endX * w, y2 = step.endY * h;
      ctx.save();
      if (step.type === 'highlight') {
        ctx.fillStyle = 'rgba(255, 210, 40, 0.48)';
        ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
      } else {
        const angle = Math.atan2(y2 - y1, x2 - x1);
        const size = Math.max(12, Math.min(w, h) * 0.035);
        ctx.strokeStyle = '#ff487d';
        ctx.lineWidth = size / 4;
        ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
        ctx.moveTo(x2 - size * Math.cos(angle - 0.5), y2 - size * Math.sin(angle - 0.5));
        ctx.lineTo(x2, y2);
        ctx.lineTo(x2 - size * Math.cos(angle + 0.5), y2 - size * Math.sin(angle + 0.5));
        ctx.stroke();
      }
      ctx.restore();
    } else if (step.type === 'callout') {
      const ctx = canvas.getContext('2d');
      const size = Math.max(16, Math.round(Math.min(w, h) * 0.045));
      ctx.font = 'bold ' + size + 'px system-ui';
      const label = String(step.text || 'Note').slice(0, 100);
      const x = step.x * w, y = step.y * h;
      ctx.fillStyle = '#231b3b';
      ctx.fillRect(x, y, ctx.measureText(label).width + size, size * 1.7);
      ctx.fillStyle = '#fff';
      ctx.fillText(label, x + size / 2, y + size * 1.2);
    }
  }
  return canvas;
}

export function canvasFile(canvas, originalName, format = 'webp', quality = 0.85) {
  const mime = format === 'jpg' ? 'image/jpeg' : 'image/' + format;
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) return reject(new Error('Could not export this image.'));
      const base = (originalName || 'image').replace(/\.[^.]+$/, '');
      resolve(new File([blob], base + '.' + format, { type: blob.type }));
    }, mime, quality);
  });
}

export async function runImageRecipe(file, steps, format, quality) {
  let current = file;
  let localSteps = [];
  for (const step of steps) {
    if (step.type === 'ai-background') {
      const prepared = await canvasFile(await imageCanvas(current, localSteps), current.name, 'png', 1);
      current = await removeImageBackground(prepared);
      localSteps = [];
    } else localSteps.push(step);
  }
  return canvasFile(await imageCanvas(current, localSteps), file.name, format, quality);
}

export async function removeImageBackground(file) {
  const form = new FormData();
  form.append('file', file);
  const response = await fetch('/media/background', { method: 'POST', body: form });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || 'AI background removal could not finish.');
  }
  const blob = await response.blob();
  return new File([blob], file.name.replace(/\.[^.]+$/, '') + '_cutout.png', { type: 'image/png' });
}

export async function compressImage(file, level = 'medium', targetKb) {
  let canvas = await imageCanvas(file);
  const format = file.type === 'image/jpeg' ? 'jpg' : 'webp';
  const target = Number(targetKb) > 0 ? Number(targetKb) * 1024 : Infinity;
  let quality = { low: .85, medium: .7, high: .5 }[level] || .7;
  let result = await canvasFile(canvas, file.name, format, quality);
  while (result.size > target && quality > .35) {
    quality = Math.max(.3, quality - .1);
    result = await canvasFile(canvas, file.name, format, quality);
  }
  while (result.size > target && Math.max(canvas.width, canvas.height) > 320) {
    const smaller = canvasOf(canvas.width * .8, canvas.height * .8);
    smaller.getContext('2d').drawImage(canvas, 0, 0, smaller.width, smaller.height);
    canvas = smaller;
    result = await canvasFile(canvas, file.name, format, quality);
  }
  return result;
}
