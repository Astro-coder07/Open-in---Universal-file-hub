export const STEP_LABELS = {
  rotate: 'Rotate 90°',
  crop: 'Crop',
  background: 'Remove sampled color',
  arrow: 'Draw arrow',
  highlight: 'Highlight area',
  callout: 'Add callout',
  'ai-background': 'AI background removal',
};
export const RECIPES = [
  { name: 'Web image', steps: [], format: 'webp', quality: 0.8 },
  { name: 'Rotate and export', steps: [{ type: 'rotate' }], format: 'webp', quality: 0.85 },
  { name: 'Center crop', steps: [{ type: 'crop', x: 0.15, y: 0.15, w: 0.7, h: 0.7 }], format: 'png', quality: 1 },
];

export function downloadFile(file) {
  const url = URL.createObjectURL(file);
  const a = document.createElement('a');
  a.href = url;
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

