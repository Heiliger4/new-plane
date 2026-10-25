import { GOD_MODE_URL } from "@plane/constants";
// assets
import eagleArt from "@/app/assets/branding/eaglelion-eagle.webp?url";
import lionArt from "@/app/assets/branding/eaglelion-lion.webp?url";
import { EaglelionLockup } from "@/components/branding/eaglelion-lockup";
import DefaultLayout from "@/layouts/default-layout";
import { EaglelionMark } from "@plane/propel/icons";
import { Button } from "@plane/propel/button";

export function InstanceNotReady() {
  return (
    <DefaultLayout>
      <div className="relative z-10 flex h-screen w-screen overflow-hidden">
        {/* Background decorations */}
        <img
          src={eagleArt}
          className="pointer-events-none absolute top-1/2 -left-40 h-[90%] w-auto -translate-y-1/2 opacity-15"
          alt=""
          aria-hidden="true"
        />
        <img
          src={lionArt}
          className="pointer-events-none absolute top-1/2 -right-40 h-[90%] w-auto -translate-y-1/2 opacity-15"
          alt=""
          aria-hidden="true"
        />
        {/* Main content */}
        <div className="flex h-full w-full flex-col items-center px-8 pt-6 pb-10">
          <div className="sticky top-0 flex w-full shrink-0 items-center justify-between gap-6">
            <EaglelionLockup height={28} />
          </div>
          <div className="flex h-full w-full flex-col items-center justify-center gap-7">
            <div className="flex flex-col items-center gap-11">
              <EaglelionMark height={96} />
              <div className="flex max-w-124 flex-col items-center gap-3">
                <h1 className="text-h2-semibold text-primary">Welcome to Eaglelion</h1>
                <p className="text-center text-body-md-regular text-secondary">
                  Set up your instance and create your first workspace to begin managing projects and work.
                </p>
              </div>
            </div>
            <a href={GOD_MODE_URL} className="w-72">
              <Button variant="primary" className="w-full" size="xl">
                Get started
              </Button>
            </a>
          </div>
        </div>
      </div>
    </DefaultLayout>
  );
}
