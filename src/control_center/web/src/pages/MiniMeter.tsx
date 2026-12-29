/**
 * @file Render one measured value with a quiet progress bar for the mini.
 */

/**
 * Presentational component that shows a single reading with an optional
 * progress bar. The bar is decorative and does not affect readability.
 */
export function MiniMeter({
  label,
  value,
  detail,
  level,
}: {
  label: string;
  value: string;
  detail?: string;
  level: number | null;
}) {
  const showTrack =
    level !== null && Number.isFinite(level) && level >= 0 && level <= 100;

  return (
    <div className="mini-hw-reading">
      <span className="small muted">{label}</span>
      <strong className="mini-hw-value">{value}</strong>
      {showTrack && (
        <div className="mini-hw-track" aria-hidden="true">
          <div
            className="mini-hw-fill"
            style={{ width: `${level}%` }}
          />
        </div>
      )}
      {detail && <span className="small muted">{detail}</span>}
    </div>
  );
}
