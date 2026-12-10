import { COLORS, colorsOf } from '../lib/game.js';

export default function ResultDots({ n }) {
  return (
    <span className="dots">
      {colorsOf(n).map((c) => (
        <i key={c} style={{ background: COLORS[c].hex }} title={COLORS[c].label} />
      ))}
    </span>
  );
}
