import { useEffect, useRef, useState } from 'react';
import { ArrowRightLeft, File, Minimize2, Pencil, X } from 'lucide-react';

const CENTER = 160;
function point(radius, angle) {
  return [CENTER + radius * Math.cos(angle), CENTER + radius * Math.sin(angle)];
}
function wedge(start, end) {
  const a = point(148, start), b = point(148, end);
  const c = point(58, end), d = point(58, start);
  const large = end - start > Math.PI ? 1 : 0;
  return `M ${a} A 148 148 0 ${large} 1 ${b} L ${c} A 58 58 0 ${large} 0 ${d} Z`;
}

// Compress and Edit first, then conversions. The wheel holds six; the menu lists the rest.
export function wheelActions(options) {
  const main = (option) => option.id === 'compress' || option.id === 'edit';
  return [...options.filter(main), ...options.filter((option) => !main(option))].slice(0, 6);
}

export default function RadialActions({ info, loading, onSelect, onDropFiles }) {
  const [anchor, setAnchor] = useState(null);
  const [selected, setSelected] = useState(0);
  const wheel = useRef(null);
  const actions = wheelActions(info.options);
  const count = actions.length;
  useEffect(() => {
    if (anchor) wheel.current?.focus();
  }, [anchor]);
  function choose(index) {
    if (!actions[index] || loading) return;
    setAnchor(null);
    onSelect(actions[index]);
  }
  function keyDown(event) {
    if (event.key === 'Escape') { setAnchor(null); return; }
    if (!count) return;
    if (['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].includes(event.key)) {
      event.preventDefault();
      const delta = ['ArrowRight', 'ArrowDown'].includes(event.key) ? 1 : -1;
      setSelected((n) => (n + delta + count) % count);
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault(); choose(selected);
    }
  }
  const ring = (
    <div className="wheel-control" tabIndex={0} ref={wheel} onKeyDown={keyDown}
      onWheel={(event) => { if (count) setSelected((n) => (n + (event.deltaY > 0 ? 1 : -1) + count) % count); }}>
      <svg viewBox="0 0 320 320" className="wheel-svg" aria-hidden="true">
        {actions.map((option, index) => {
          const step = Math.PI * 2 / Math.max(count, 2);
          const start = -Math.PI / 2 - step / 2 + index * step;
          return <path key={option.id} d={wedge(start + .018, start + step - .018)}
            className={selected === index ? 'wheel-slice selected' : 'wheel-slice'}
            onMouseEnter={() => setSelected(index)} onClick={() => choose(index)} />;
        })}
      </svg>
      <div className="wheel-hub"><File size={23} /><span>{info.name}</span></div>
      {actions.map((option, index) => {
        const angle = -Math.PI / 2 + index * Math.PI * 2 / Math.max(count, 2);
        const [x, y] = point(103, angle);
        const Icon = option.id === 'compress' ? Minimize2 : option.id === 'edit' ? Pencil : ArrowRightLeft;
        return <button type="button" key={option.id} disabled={loading} className="wheel-label"
          style={{ left: `${x / 3.2}%`, top: `${y / 3.2}%` }}
          onMouseEnter={() => setSelected(index)} onFocus={() => setSelected(index)} onClick={() => choose(index)}>
          <Icon size={16} /><span>{option.id === 'compress' ? 'Compress' : option.id === 'edit' ? 'Edit' : option.label}</span>
        </button>;
      })}
    </div>
  );
  return <div className="radial-stage" onContextMenu={(event) => {
    event.preventDefault(); setSelected(0);
    const size = Math.min(320, window.innerWidth - 16, window.innerHeight - 16);
    setAnchor({ x: Math.max(8, Math.min(event.clientX - size / 2, window.innerWidth - size - 8)),
      y: Math.max(8, Math.min(event.clientY - size / 2, window.innerHeight - size - 8)), size });
  }} onDragOver={(event) => event.preventDefault()} onDrop={(event) => {
    event.preventDefault(); if (event.dataTransfer.files.length) onDropFiles?.(event.dataTransfer.files);
  }}>
    {!anchor && ring}
    {anchor && <div className="wheel-overlay" onClick={() => setAnchor(null)}>
      <div className="wheel-popover" style={{ left: anchor.x, top: anchor.y, width: anchor.size }}
        onClick={(event) => event.stopPropagation()}>
        {ring}
        <button className="wheel-close" aria-label="Close wheel" onClick={() => setAnchor(null)}><X size={16} /></button>
      </div>
    </div>}
  </div>;
}
