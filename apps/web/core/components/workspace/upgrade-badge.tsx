type TUpgradeBadge = {
  className?: string;
  size?: "sm" | "md";
};

/** Paid-plan ("Pro") pill. This distribution has no paid plans, so it renders nothing. */
export function UpgradeBadge(_props: TUpgradeBadge) {
  return null;
}
