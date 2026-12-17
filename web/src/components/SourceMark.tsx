import { Icon, type IconName } from "./Icon";
import android from "../assets/sources/android.png";
import applehealth from "../assets/sources/apple-health.png";
import athena from "../assets/sources/athena.png";
import ecw from "../assets/sources/ecw.webp";
import fmh from "../assets/sources/fmh.webp";
import kaiser from "../assets/sources/kaiser.webp";
import labcorp from "../assets/sources/labcorp.ico";
import meditech from "../assets/sources/meditech.png";
import mychart from "../assets/sources/mychart.png";
import nextgen from "../assets/sources/nextgen.png";
import oracle from "../assets/sources/oracle.webp";
import quest from "../assets/sources/quest.webp";
import stanford from "../assets/sources/stanford.png";
import sutter from "../assets/sources/sutter.png";
import ucsf from "../assets/sources/ucsf.png";
import va from "../assets/sources/va.png";

// Shipped with the app. Looking up a provider never contacts an icon service.
const marks: Record<string, string> = {
  android, "apple-health": applehealth, athena, ecw, fmh, kaiser, labcorp, meditech, mychart, nextgen, oracle, quest, stanford, sutter, ucsf, va,
};

export function SourceMark({ id, icon }: { id: string; icon: IconName }) {
  const src = Object.hasOwn(marks, id) && marks[id];
  return src ? <img className="source-mark" src={src} width="36" height="36" alt="" /> :
    <span className="guide-tile-icon" aria-hidden="true"><Icon name={icon} size={20} /></span>;
}
