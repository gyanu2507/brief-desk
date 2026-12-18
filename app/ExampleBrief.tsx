"use client";

import exampleFile from "../lib/example-brief.json";
import { toExampleBriefView } from "../lib/example-brief";
import { BriefEvalPanel } from "./BriefEval";
import { BriefGroundingPanel } from "./BriefGrounding";
import { SafeMarkdown } from "./SafeMarkdown";

const view = toExampleBriefView(exampleFile);

/**
 * A captured real run, shown in the empty chat so a first-time visitor sees
 * what a brief looks like before the backend has woken up. Hidden once the
 * visitor runs or restores anything.
 */
export function ExampleBrief({ onDismiss }: { onDismiss: () => void }) {
  if (!view) return null;
  return (
    <section className="example-brief restored-brief" aria-label="Example brief" data-testid="example-brief">
      <div className="example-brief-head">
        <p className="section-label">Example brief</p>
        <button type="button" className="example-brief-close" onClick={onDismiss} aria-label="Hide example brief">
          Hide
        </button>
      </div>
      <p className="example-brief-caption">
        {view.caption}. Run your own from the panel, or type a question below.
      </p>
      <div className="restored-brief-user">
        <span className="restored-brief-label">You</span>
        <p className="restored-brief-text">{view.question}</p>
      </div>
      <div className="restored-brief-assistant">
        <span className="restored-brief-label">Brief</span>
        <div className="restored-brief-md">
          <SafeMarkdown content={view.markdown} />
        </div>
      </div>
      <BriefGroundingPanel grounding={view.grounding} />
      <BriefEvalPanel evalView={view.evalView} />
    </section>
  );
}
