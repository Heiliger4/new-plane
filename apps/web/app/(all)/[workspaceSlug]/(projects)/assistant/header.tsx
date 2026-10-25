import { observer } from "mobx-react";
// plane imports
import { Breadcrumbs, Header } from "@plane/ui";
// components
import { GriffinIcon } from "@/components/ceo-assistant/griffin-icon";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";

export const CEOAssistantHeader = observer(function CEOAssistantHeader() {
  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink label="Griffin · AI assistant" icon={<GriffinIcon className="h-4 w-4 text-tertiary" />} />
            }
          />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});
