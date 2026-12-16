import { describe, expect, it } from "vitest";
import type { HubOrgSkill } from "../../../api/modules/hub";
import { resolveInstalledSkillSource } from "./orgMarketSource";

const OFFICIAL = new Set(["quanshang-xinxi-fenlei", "shuju-chuli"]);

function orgSkill(patch: Partial<HubOrgSkill>): HubOrgSkill {
  return {
    skill_id: "sk-1",
    name: "quanshang-xinxi-fenlei",
    display_name: "券商类客户信息分类",
    description: "",
    emoji: "",
    visibility: "org",
    listing_kind: "org",
    version_text: "1.0.0",
    owner_user_id: "u-1",
    owner_username: "chenyanan",
    created_at: "",
    updated_at: "",
    installed: true,
    ...patch,
  };
}

describe("resolveInstalledSkillSource", () => {
  it("labels installed org-listed skill as org even when name is in official list", () => {
    expect(
      resolveInstalledSkillSource(
        "quanshang-xinxi-fenlei",
        orgSkill({ listing_kind: "org" }),
        OFFICIAL,
      ),
    ).toBe("org");
  });

  it("labels org-listed skill as org even when org record is not installed locally", () => {
    expect(
      resolveInstalledSkillSource(
        "quanshang-xinxi-fenlei",
        orgSkill({ listing_kind: "org", installed: false }),
        OFFICIAL,
      ),
    ).toBe("org");
  });

  it("labels installed org_official listing as org", () => {
    expect(
      resolveInstalledSkillSource(
        "quanshang-xinxi-fenlei",
        orgSkill({ listing_kind: "org_official" }),
        OFFICIAL,
      ),
    ).toBe("org");
  });

  it("keeps official badge for platform official org listing", () => {
    expect(
      resolveInstalledSkillSource(
        "quanshang-xinxi-fenlei",
        orgSkill({ listing_kind: "platform_official" }),
        OFFICIAL,
      ),
    ).toBe("official");
  });

  it("keeps official badge for bundled official skill without an installed org record", () => {
    expect(
      resolveInstalledSkillSource("shuju-chuli", undefined, OFFICIAL),
    ).toBe("official");
  });

  it("labels non-official skill without org record as other", () => {
    expect(resolveInstalledSkillSource("custom-skill", undefined, OFFICIAL)).toBe(
      "other",
    );
  });
});
