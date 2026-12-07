import { number } from "../lib/format";
export function BarChart({ items = [], color = "green", label = "Activity" }) {
  const max = Math.max(...items.map((v) => Number(v.value) || 0), 1);
  return items.length ? (
    <div
      className={`bar-chart chart-${color}`}
      role="img"
      aria-label={`${label}: ${items.map((i) => `${i.label} ${number(i.value)}`).join(", ")}`}
    >
      {items.map((item, i) => (
        <div key={`${item.label}-${i}`} className="bar-column">
          <span className="bar-value">{number(item.value)}</span>
          <div className="bar-track">
            <div
              style={{
                height: `${Math.max(2, (Number(item.value) / max) * 100)}%`,
              }}
            />
          </div>
          <span className="bar-label">{item.label}</span>
        </div>
      ))}
    </div>
  ) : (
    <div className="chart-empty">Your chart will grow with your activity.</div>
  );
}
export function HorizontalChart({ items = [], label = "Distribution" }) {
  const max = Math.max(...items.map((v) => Number(v.value) || 0), 1);
  return items.length ? (
    <div className="horizontal-chart" aria-label={label}>
      {items.map((item, i) => (
        <div key={`${item.label}-${i}`}>
          <div>
            <span>{item.label}</span>
            <strong>{number(item.value)}</strong>
          </div>
          <span className="horizontal-track">
            <i
              style={{
                width: `${Math.max(2, (Number(item.value) / max) * 100)}%`,
              }}
            />
          </span>
        </div>
      ))}
    </div>
  ) : (
    <div className="chart-empty">No recorded activity yet.</div>
  );
}
