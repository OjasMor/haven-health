import type { LabPoint } from "../api/types";
import { pointValue, unitGap } from "../lib/format";
import { measured, reference } from "../lib/labs";
import { FlagMark } from "./FlagMark";
import { RangeBar } from "./Charts";

/** Keep the lab's wording, units and reference interval with the selected value. */
export function ResultMeasure({ point, unit }: { point: LabPoint; unit?: string | null }) {
  const interval = reference(point, unit);
  return <div className="result-measure">
    <div className="result-figure">
      <strong className="num">{point.value == null ? measured(point, unit) : <>
        {pointValue(point, unit)}{unit && <small>{unitGap(unit)}{unit}</small>}
      </>}</strong>
      <FlagMark point={point} />
    </div>
    {interval && point.value != null && (point.ref_low != null || point.ref_high != null) &&
      <RangeBar value={point.value} low={point.ref_low} high={point.ref_high} unit={unit} flag={point.flag} />}
    {interval && <p className="result-reference">
      {point.range_source === "guide" ? "General reference" : "Report range"} <strong>{interval}</strong>
    </p>}
  </div>;
}
