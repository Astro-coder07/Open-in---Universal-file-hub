import { useEffect, useState } from 'react';
import { formatBytes } from '../api';

function useObjectUrl(blob) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    if (!blob) { setUrl(''); return; }
    const next = URL.createObjectURL(blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  return url;
}

export default function ComparePreview({ original, output, outputUrl, outputSize }) {
  const [position, setPosition] = useState(50);
  const before = useObjectUrl(original);
  const after = useObjectUrl(output);
  const result = after || outputUrl;
  const size = output?.size ?? outputSize;
  const image = original && (original.type.startsWith('image/') || /\.(png|jpe?g|webp|gif|avif)$/i.test(original.name));
  if (!image || !before || !result) return null;
  const saving = original.size && size != null ? Math.round((1 - size / original.size) * 100) : null;
  return <section className="compare-preview" aria-label="Original and output comparison">
    <div className="compare-heading"><strong>Before and after</strong>
      {size != null && <span>{formatBytes(original.size)} → {formatBytes(size)}{saving > 0 ? ` (-${saving}%)` : ''}</span>}
    </div>
    <div className="compare-images">
      <img src={before} alt="Original" />
      <div className="compare-result" style={{ clipPath: `inset(0 0 0 ${position}%)` }}><img src={result} alt="Output" /></div>
      <span className="compare-line" style={{ left: `${position}%` }} />
      <input aria-label="Compare original and output" type="range" min="0" max="100" value={position}
        onChange={(event) => setPosition(Number(event.target.value))} />
      <span className="compare-tag left">Original</span><span className="compare-tag right">Output</span>
    </div>
  </section>;
}
