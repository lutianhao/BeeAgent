import type { ReactNode } from "react";
import { Tabs, type TabsProps } from "@agentscope-ai/design";
import { useTranslation } from "react-i18next";
import { useNavigate, useSearchParams, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/PageHeader";
import { useConsoleProfile } from "@/hooks/useConsoleProfile";
import styles from "./index.module.less";

export type MarketplaceSection = "apps" | "plugins" | "skills" | "community";

const SECTION_PATHS: Record<MarketplaceSection, string> = {
  community: "/market?tab=community",
  // Keep Apps on an explicit tab so bare /market can land on org skills.
  apps: "/market?tab=apps",
  plugins: "/market?tab=plugins",
  // BeeAgent: skills market defaults to the org library first.
  skills: "/market?tab=skills&source=beeagent-org",
};

interface MarketplaceHeaderProps {
  activeSection: MarketplaceSection;
  extra?: ReactNode;
}

export function MarketplaceHeader({
  activeSection,
  extra,
}: MarketplaceHeaderProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [searchParams] = useSearchParams();
  const { profile } = useConsoleProfile();
  const hideCommunity = Boolean(profile?.features?.restricted_customer);
  const items: TabsProps["items"] = [
    { key: "apps", label: t("nav.apps", "Apps") },
    { key: "plugins", label: t("nav.plugins", "Plugins") },
    { key: "skills", label: t("nav.skills", "Skills") },
    ...(hideCommunity
      ? []
      : [
          {
            key: "community",
            label: t("communityCompose.nav", "Community"),
          },
        ]),
  ];

  const handleChange = (section: string) => {
    const path = SECTION_PATHS[section as MarketplaceSection].replace(
      "/market",
      pathname.startsWith("/settings/") ? "/settings/marketplace" : "/market",
    );
    const target = searchParams.get("target");
    const targetSuffix =
      target === "pool" || target === "workspace"
        ? `${path.includes("?") ? "&" : "?"}target=${target}`
        : "";
    navigate(`${path}${targetSuffix}`);
  };

  return (
    <PageHeader
      current={t("nav.marketplace", "Extension")}
      center={
        <div className={styles.navigation}>
          <Tabs
            className={styles.sectionSwitch}
            activeKey={activeSection}
            items={items}
            onChange={handleChange}
            type="segmented"
          />
        </div>
      }
      extra={extra}
    />
  );
}
