import { EaglelionSpinner } from "@plane/propel/icons";

/** The app's loading animation: Eaglelion's mark inside a turning maroon-and-gold ring. */
export function LogoSpinner() {
  return (
    <div className="flex items-center justify-center">
      <EaglelionSpinner size={48} />
    </div>
  );
}

/**
 * The whole screen while the app gets ready (instance, account, workspace, redirects). Every full-page wait uses this
 * one, laid out like the very first page shell, so going from one wait to the next looks like one steady spinner.
 */
export function FullPageLoader() {
  return (
    <div className="relative flex h-screen w-full items-center justify-center bg-canvas">
      <LogoSpinner />
    </div>
  );
}
