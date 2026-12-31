/* **Harden always, soften never** (ADR #178): `resolved = max(project floor, deployment policy)`.
 *
 * The client's refusal is an affordance; the server's is the control. For the scorer's degeneracy
 * bounds both exist: `scoring.validate_params` refuses out-of-bounds parameters at the API, and
 * `hardeningRefusal` below refuses them before the request is sent, with all four things §6.2
 * requires. `tests/ui/test_ui_invariants.py` demonstrates it red.
 */

/**
 * A floor's direction.
 *   `min`  the submitted value must be >= the floor (raising it is stricter)
 *   `max`  the submitted value must be <= the ceiling (lowering it is stricter)
 */
export const MIN = "min";
export const MAX = "max";

/**
 * **Would this submission loosen a hardening-only value?**
 *
 * Returns `null` when the submission is acceptable, or the four things draft §6.2 requires the UI
 * to show. A bare "rejected" teaches nothing and invites a workaround; `SECURITY-REVIEW-0.6` §4
 * already treats wording as a control for the scorer preview and the same standard applies here.
 *
 * Pure, and deliberately: `tests/ui/test_ui_invariants.py` drives it directly with every bound the
 * server publishes, without a DOM and without a server that would refuse.
 */
export function hardeningRefusal({ label, submitted, floor, direction, why, unit }) {
  const value = Number(submitted);
  if (!Number.isFinite(value)) {
    return {
      label, submitted, floor, direction, why,
      headline: `${label} must be a number.`,
      applied: false,
      stricterIs: direction === MIN ? "a larger value" : "a smaller value",
      unit: unit || "",
    };
  }
  const loosens = direction === MIN ? value < floor : value > floor;
  if (!loosens) return null;
  return {
    label,
    submitted: value,
    floor,
    direction,
    why,
    unit: unit || "",
    applied: false,
    headline:
      direction === MIN
        ? `${label} cannot be lowered below ${floor}${unit ? ` ${unit}` : ""} here.`
        : `${label} cannot be raised above ${floor}${unit ? ` ${unit}` : ""} here.`,
    stricterIs: direction === MIN ? "a larger value" : "a smaller value",
  };
}

/**
 * Every refusal a candidate scorer parameter set would produce, against the bounds **the server
 * published**. There is no client-side copy of a bound anywhere in this UI: `GET /api/scorer`
 * returns them and this reads them, so a bound changed in `scoring.py` moves here with no edit.
 */
export function scorerRefusals(candidate, bounds) {
  const refusals = [];
  const tau = hardeningRefusal({
    label: "tau (temporal decay constant)",
    submitted: candidate.tau_s, floor: bounds.min_tau_s, direction: MIN, unit: "s",
    why: "Below one second the temporal term becomes a step function inside a single engine " +
         "batch, so pairs stop being distinguishable by time at all.",
  }) ?? hardeningRefusal({
    label: "tau (temporal decay constant)",
    submitted: candidate.tau_s, floor: bounds.max_tau_s, direction: MAX, unit: "s",
    why: "Far beyond the correlation window the term stops discriminating between pairs: " +
         "everything looks temporally adjacent and the term contributes nothing.",
  });
  if (tau) refusals.push(tau);

  const weightSum = Number(candidate.w_t) + Number(candidate.w_a) + Number(candidate.w_e);
  const sum = hardeningRefusal({
    label: "the sum of the three weights",
    submitted: weightSum, floor: bounds.min_weight_sum, direction: MIN,
    why: "A vanishing weight sum makes every threshold unreachable, so nothing would ever link " +
         "and the appliance would stop grouping silently rather than visibly.",
  });
  if (sum) refusals.push(sum);

  // Not an independent bound: the threshold's ceiling is derived from the weights the admin just
  // typed. Expressed through the same helper so one refusal shape covers every case.
  const ceiling = weightSum - bounds.threshold_margin;
  const threshold = hardeningRefusal({
    label: "the link threshold",
    submitted: candidate.threshold, floor: Number(ceiling.toFixed(6)), direction: MAX,
    why: `The threshold must stay at least ${bounds.threshold_margin} below the maximum score ` +
         `these weights can produce (${weightSum.toFixed(4)}). Above it, nothing would ever ` +
         `link and every alarm would become its own situation.`,
  });
  if (threshold) refusals.push(threshold);

  return refusals;
}

/** Settings read once at startup. `Settings` is frozen after construction (`settings.py`). */
export const RESTART_REQUIRED = [
  ["database", "NETCORENOC_DATABASE_URL", "Which PostgreSQL database the appliance uses."],
  ["db_schema", "NETCORENOC_DB_SCHEMA", "The schema inside it that holds the appliance's tables."],
  ["trap_host", "NETCORENOC_TRAP_HOST", "The address the trap receiver binds."],
  ["trap_port", "NETCORENOC_TRAP_PORT", "The UDP port the trap receiver binds."],
  ["http_host", "NETCORENOC_HTTP_HOST", "The address the API and this console bind."],
  ["http_port", "NETCORENOC_HTTP_PORT", "The port the API and this console bind."],
  ["audit_retention_days", "NETCORENOC_AUDIT_RETENTION_DAYS", "The outer bound on the audit log's life."],
  ["tls_enabled", "NETCORENOC_TLS_CERT / _TLS_KEY", "Whether the console is served over TLS."],
  ["log_json", "NETCORENOC_LOG_JSON", "Whether the process logs JSON lines instead of text."],
];
