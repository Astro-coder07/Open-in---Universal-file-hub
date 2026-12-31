// Each ring draws its own line and carries its own dots, so a dot can never leave its orbit.
const RINGS = [
  { size: 30, seconds: 40, dots: 1, offset: 20 },
  { size: 48, seconds: 60, dots: 2, offset: 110 },
  { size: 66, seconds: 80, dots: 2, offset: 45 },
  { size: 84, seconds: 105, dots: 3, offset: 0 },
  { size: 100, seconds: 135, dots: 3, offset: 60 },
];

export default function OrbitField() {
  return (
    <div className="orbit-field" aria-hidden="true">
      {RINGS.map((ring) => (
        <div key={ring.size} className="orbit-ring"
          style={{ width: `${ring.size}%`, height: `${ring.size}%`, animationDuration: `${ring.seconds}s` }}>
          {Array.from({ length: ring.dots }, (_, i) => (
            <div key={i} className="orbit-arm" style={{ transform: `rotate(${ring.offset + (i * 360) / ring.dots}deg)` }}><i /></div>
          ))}
        </div>
      ))}
    </div>
  );
}
