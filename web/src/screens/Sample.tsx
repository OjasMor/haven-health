import { useApp } from "../app/state";
import { Avatar } from "../components/Avatar";
import { Icon } from "../components/Icon";
import { askHaven, href } from "../lib/router";
import { closeSample, supportsSource } from "../lib/shell";

export function SampleNotice() {
  return (
    <div className="sample-notice">
      <a href="#/sample">Sample family</a>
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
      hint: "Explore five ferritin readings. Compare each one with the range on that day." },
    { member: daniel, title: "Check Daniel’s A1c against the report", path: "/health/hba1c",
      hint: "Open the latest result and follow the source to the original two-page report." },
    { member: rosa, title: "Prepare for Rosa’s kidney appointment", path: "/health",
      hint: "Select readings, make a report and add a question for her visit." },
  ];
  return <div className="page sample">
    <p className="today-date">Explore Haven</p>
    <h1>Meet the Rivera family</h1>
    <p className="sample-intro">Try these three things with a few years of fictional records. Return here from any page by choosing Sample family.</p>
    <div className="sample-stops">
      {stops.map(({ member, title, hint, path }) => member && (
        <a key={path} href={href(path, { member: member.id })}>
          <Avatar member={member} size={50} />
          <span><strong>{title}</strong><span>{hint}</span></span>
          <Icon name="arrowRight" size={19} />
        </a>
      ))}
      {membersLoaded && status.ready && elena && (
        <button type="button" onClick={() => askHaven(elena.id, "How have my ferritin and hemoglobin changed together?", [], false)}>
          <Icon name="ask" size={28} />
          <span><strong>Ask about Elena’s history</strong><span>Edit the question and send it to the medical model on this Mac.</span></span>
          <Icon name="arrowRight" size={19} />
        </button>
      )}
    </div>
    <div className="sample-foot">
      <a href="#/today" className="btn btn-primary">See the family dashboard <Icon name="arrowRight" /></a>
      <p className="soft">Keep personal information out of this tour. {status.ready ? "" : "You can try Ask Haven after setting up a local model in your own window."}
        {!supportsSource("closeSample") && " Stop the sample server with Control-C in Terminal when you’re done."}</p>
    </div>
  </div>;
}
