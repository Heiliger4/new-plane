import { Lock } from "lucide-react";
// plane imports
import type { IKPICatalog } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { SettingsSection, TableHead } from "./common";

const ReadOnlyBadge = () => (
  <span className="flex items-center gap-1 rounded-sm bg-layer-1 px-1.5 py-0.5 text-11 text-secondary">
    <Lock className="h-3 w-3" /> Read-only standard
  </span>
);

const RATING_GUIDANCE: Record<number, string> = {
  100: "Outstanding ownership, peer mentoring and thorough technical documentation",
  80: "Proactive communication, thorough reviews and active collaboration",
  60: "Meets standard expectations and responds to reviews on time",
  40: "Minimal engagement, delayed reviews or sparse documentation",
  20: "Poor communication, unaddressed reviews and lack of ownership",
};

/** The fixed scales every template shares. */
export function KPIStandards(props: { catalog: IKPICatalog }) {
  const { catalog } = props;
  return (
    <div className="space-y-5">
      <SettingsSection
        title="Bug severity config"
        description="Percentage deducted from Testing & QA effectiveness for each escaped bug, by issue tracker severity."
        actions={<ReadOnlyBadge />}
      >
        <div className="overflow-x-auto rounded-md border border-subtle">
          <table className="w-full text-13">
            <TableHead columns={[{ label: "Severity" }, { label: "Deduction" }, { label: "Impact scope" }]} />
            <tbody className="divide-y divide-subtle">
              {catalog.bug_severities.map((item) => (
                <tr key={item.severity}>
                  <td className="px-3 py-2 font-medium text-primary">{item.severity}</td>
                  <td className="px-3 py-2">
                    <span
                      className={cn("rounded-sm px-1.5 py-0.5 text-11 font-medium", {
                        "bg-danger-subtle text-danger-primary": item.deduction >= 20,
                        "bg-warning-subtle text-warning-primary": item.deduction > 0 && item.deduction < 20,
                        "bg-success-subtle text-success-primary": item.deduction === 0,
                      })}
                    >
                      {item.deduction}%
                    </span>
                  </td>
                  <td className="px-3 py-2 text-12 text-secondary">{item.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SettingsSection>

      <SettingsSection
        title="Rating scale"
        description="The five tags leads use for members and directors use for leads, every 15 days, on every rating dimension."
        actions={<ReadOnlyBadge />}
      >
        <div className="overflow-x-auto rounded-md border border-subtle">
          <table className="w-full text-13">
            <TableHead columns={[{ label: "Rating tag" }, { label: "Score" }, { label: "Evaluator guidance" }]} />
            <tbody className="divide-y divide-subtle">
              {catalog.rating_scale.map((item) => (
                <tr key={item.score}>
                  <td className="px-3 py-2 font-medium text-primary">{item.label}</td>
                  <td className="px-3 py-2">
                    <span
                      className={cn("rounded-sm px-1.5 py-0.5 text-11 font-medium", {
                        "bg-success-subtle text-success-primary": item.score >= 80,
                        "bg-warning-subtle text-warning-primary": item.score === 60,
                        "bg-danger-subtle text-danger-primary": item.score <= 40,
                      })}
                    >
                      {item.score}%
                    </span>
                  </td>
                  <td className="px-3 py-2 text-12 text-secondary">{RATING_GUIDANCE[item.score] ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SettingsSection>
    </div>
  );
}
