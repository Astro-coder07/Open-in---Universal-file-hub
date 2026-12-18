import { useId } from 'react';

export default function QualityControl({ value, onChange }) {
  const id = useId();
  return (
    <label className="quality-control" htmlFor={id}>
      <span>Quality</span>
      <output htmlFor={id}>{value}%</output>
      <input id={id} type="range" min="20" max="100" value={value}
        onChange={(event) => onChange(Number(event.target.value))} />
    </label>
  );
}
