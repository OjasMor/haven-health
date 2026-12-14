import { useApp } from "../app/state";
import { Avatar } from "../components/Avatar";
import { Icon } from "../components/Icon";
import { askHaven, href } from "../lib/router";
import { closeSample, hasShell, supportsSource } from "../lib/shell";

export function SampleNotice() {
  return (
    <div className="sample-notice">
      <a href="#/sample"><Icon name="leaf" size={17} />Sample family</a>
      <span>Fictional records. Changes disappear on exit.</span>
      {supportsSource("closeSample") && <button type="button" onClick={closeSample}>End tour <Icon name="close" size={14} /></button>}
    </div>
  );
}

/** Each stop opens the real screen for a record in this temporary vault. */
export function Sample() {
  const { members, membersLoaded, status } = useApp();
  const elena = members.find(m => m.name === "Elena Rivera");
  const daniel = members.find(m => m.name === "Daniel Rivera");
  const rosa = members.find(m => m.name === "Rosa Delgado");
  const stops = [
    { member: elena, title: "Follow Elena’s iron levels", path: "/health/ferritin",
      hint: "Explore five ferritin readings. Check each one against that day’s range." },
    { member: daniel, title: "Check Daniel’s A1c against the report", path: "/health/hba1c",
      hint: "Choose Read report, then select a highlighted line on the page to see what it means." },
    { member: elena, title: "Does Elena sleep longer after more steps?", path: "/health", kind: "patterns",
      hint: "Compare the same weekday in different weeks and check the days that went against the trend." },
    { member: rosa, title: "Prepare for Rosa’s kidney appointment", path: "/health",
      hint: "Select readings, make a report and add a question for her visit." },
  ];
  return <div className="page sample">
    <h1>Meet the Rivera family</h1>
    <p className="sample-intro">Choose a starting point. Select Tour in the sidebar to come back.</p>
    <div className="sample-stops">
      {stops.map(({ member, title, hint, path, kind }) => member && (
        <a key={title} href={href(path, { member: member.id, kind })}>
          <Avatar member={member} size={50} />
          <span><strong>{title}</strong><span>{hint}</span></span>
          <Icon name="arrowRight" size={19} />
        </a>
      ))}
      {membersLoaded && elena && (
        <button type="button" onClick={() => askHaven(elena.id, "How have my ferritin and hemoglobin changed together?")}>
          <Icon name="ask" size={28} />
          <span><strong>Compare two tests in Ask Haven</strong><span>Follow Elena’s ferritin and hemoglobin together. Pick any date to check the numbers.</span></span>
          <Icon name="arrowRight" size={19} />
        </button>
      )}
    </div>
    <div className="sample-foot">
      <a href="#/today" className="btn btn-primary btn-md">See the family dashboard <Icon name="arrowRight" /></a>
      <p className="soft">Keep personal information out of this tour.{!status.ready && " You can compare results here. Open-ended questions need a local model."}
        {!hasShell() && " If you started the tour in Terminal, press Control-C there to end it."}
      </p>
    </div>
  </div>;
}
