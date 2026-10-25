import { EaglelionSpinner } from "@plane/propel/icons";

/** The app's loading animation: Eaglelion's mark inside a turning maroon-and-gold ring. */
export function LogoSpinner() {
  return (
    <div className="flex items-center justify-center">
      <EaglelionSpinner size={48} />
    </div>
  );
}
