import type { ReactNode } from "react";
import { Fragment, useState } from "react";
import { observer } from "mobx-react";
import { Dialog, Transition } from "@headlessui/react";
import { X } from "lucide-react";
// plane imports
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";

type TProfilePictureViewerProps = {
  isOpen: boolean;
  onClose: () => void;
  /** the picture's address; without one, the first letter of the name stands in */
  src?: string | null;
  name: string;
  subtitle?: string;
};

/**
 * Someone's profile picture, enlarged over a dimmed page, with their name. Closes with the ✕, Esc or a click outside.
 * A dialog of its own, so it also opens on top of another one (the team structure) without closing it.
 */
export function ProfilePictureViewer(props: TProfilePictureViewerProps) {
  const { isOpen, onClose, src, name, subtitle } = props;
  return (
    <Transition.Root show={isOpen} as={Fragment}>
      <Dialog as="div" className="relative z-50" onClose={onClose}>
        <Transition.Child
          as={Fragment}
          enter="ease-out duration-200"
          enterFrom="opacity-0"
          enterTo="opacity-100"
          leave="ease-in duration-150"
          leaveFrom="opacity-100"
          leaveTo="opacity-0"
        >
          <div className="fixed inset-0 bg-black/85 backdrop-blur-sm" />
        </Transition.Child>
        {/* on the page's corner, outside the zooming picture (a click outside closes anyway) */}
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="fixed top-4 right-4 z-10 grid size-11 place-items-center rounded-full bg-white/15 text-white transition-colors hover:bg-white/25"
        >
          <X className="size-5" />
        </button>
        <div className="fixed inset-0 grid place-items-center p-4 sm:p-8">
          <Transition.Child
            as={Fragment}
            enter="ease-out duration-200"
            enterFrom="opacity-0 scale-90"
            enterTo="opacity-100 scale-100"
            leave="ease-in duration-150"
            leaveFrom="opacity-100 scale-100"
            leaveTo="opacity-0 scale-95"
          >
            <Dialog.Panel className="flex flex-col items-center gap-4">
              {src ? (
                <img
                  src={src}
                  alt={name}
                  className="max-h-[80vh] w-auto max-w-[92vw] rounded-2xl object-contain shadow-raised-300 ring-1 ring-white/15 sm:max-w-[min(80vw,52rem)]"
                />
              ) : (
                <span
                  className="grid size-64 place-items-center rounded-full bg-accent-primary text-[7rem] font-semibold text-on-color capitalize shadow-raised-300 ring-4 ring-white/10 sm:size-96 sm:text-[10rem]"
                  aria-label={name}
                >
                  {name.trim()[0] ?? "?"}
                </span>
              )}
              <div className="text-center">
                <Dialog.Title className="text-20 font-semibold text-white">{name}</Dialog.Title>
                {subtitle && <p className="text-13 text-white/70">{subtitle}</p>}
              </div>
            </Dialog.Panel>
          </Transition.Child>
        </div>
      </Dialog>
    </Transition.Root>
  );
}

/** Wraps a member's picture so a click opens it enlarged. */
export const MemberPictureButton = observer(function MemberPictureButton(props: {
  memberId: string;
  subtitle?: string;
  className?: string;
  children: ReactNode;
}) {
  const { memberId, subtitle, className, children } = props;
  const [isOpen, setIsOpen] = useState(false);
  const { getUserDetails } = useMember();
  const user = getUserDetails(memberId);
  const name = user?.display_name ?? "Member";
  return (
    <>
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          setIsOpen(true);
        }}
        aria-label={`See ${name}'s picture`}
        className={cn("flex-shrink-0 cursor-zoom-in rounded-full transition-transform hover:scale-105", className)}
      >
        {children}
      </button>
      <ProfilePictureViewer
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        src={user?.avatar_url ? getFileURL(user.avatar_url) : null}
        name={name}
        subtitle={subtitle}
      />
    </>
  );
});
