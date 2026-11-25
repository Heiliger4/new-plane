import Link from "next/link";
import { useParams } from "next/navigation";

// ui
import { useTranslation } from "@plane/i18n";
import { AlertTriangle } from "lucide-react";
import { UserCirclePropertyIcon, CreateIcon, LayerStackIcon } from "@plane/propel/icons";
import type { IUserProfileData } from "@plane/types";
import { Loader, Card, ECardSpacing, ECardDirection } from "@plane/ui";
// types

type Props = {
  userProfile: IUserProfileData | undefined;
};

export function ProfileStats({ userProfile }: Props) {
  const { workspaceSlug, userId } = useParams();

  const { t } = useTranslation();

  const overviewCards = [
    {
      icon: CreateIcon,
      route: "created",
      i18n_title: "profile.stats.created",
      value: userProfile?.created_issues ?? "...",
    },
    {
      icon: UserCirclePropertyIcon,
      route: "assigned",
      i18n_title: "profile.stats.assigned",
      value: userProfile?.assigned_issues ?? "...",
    },
    {
      icon: LayerStackIcon,
      route: "subscribed",
      i18n_title: "profile.stats.subscribed",
      value: userProfile?.subscribed_issues ?? "...",
    },
  ];
  const overdue = userProfile?.overdue_issues ?? 0;

  return (
    <div className="space-y-2">
      <h3 className="text-16 font-medium">{t("profile.stats.overview")}</h3>
      {userProfile ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
          {overviewCards.map((card) => (
            <Link key={card.route} href={`/${workspaceSlug}/profile/${userId}/${card.route}`}>
              <Card direction={ECardDirection.ROW} spacing={ECardSpacing.SM} className="h-full">
                <div className="grid h-11 w-11 place-items-center rounded-sm bg-surface-2">
                  <card.icon className="h-5 w-5" />
                </div>
                <div className="space-y-1">
                  <p className="text-13 text-placeholder">{t(card.i18n_title)}</p>
                  <p className="text-18 font-semibold">{card.value}</p>
                </div>
              </Card>
            </Link>
          ))}
          {/* open work past its due date; opens the list grouped by project */}
          <Link href={`/${workspaceSlug}/profile/${userId}/overdue`}>
            <Card
              direction={ECardDirection.ROW}
              spacing={ECardSpacing.SM}
              className={overdue > 0 ? "h-full border-danger-subtle" : "h-full"}
            >
              <div
                className={
                  overdue > 0
                    ? "grid h-11 w-11 place-items-center rounded-sm bg-danger-subtle text-danger-primary"
                    : "grid h-11 w-11 place-items-center rounded-sm bg-surface-2"
                }
              >
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div className="space-y-1">
                <p className="text-13 text-placeholder">Work items overdue</p>
                <p className={overdue > 0 ? "text-18 font-semibold text-danger-primary" : "text-18 font-semibold"}>
                  {overdue}
                </p>
              </div>
            </Card>
          </Link>
        </div>
      ) : (
        <Loader className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
          <Loader.Item height="80px" />
          <Loader.Item height="80px" />
          <Loader.Item height="80px" />
          <Loader.Item height="80px" />
        </Loader>
      )}
    </div>
  );
}
