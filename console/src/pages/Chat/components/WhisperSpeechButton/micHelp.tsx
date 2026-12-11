import { Modal } from "antd";
import type { TFunction } from "i18next";

export type MicHelpReason =
  | "permission"
  | "device"
  | "busy"
  | "empty"
  | "generic";

export function classifyMicrophoneError(err: unknown): MicHelpReason {
  const name =
    err && typeof err === "object" && "name" in err
      ? String((err as { name?: string }).name)
      : "";

  if (
    name === "NotAllowedError" ||
    name === "PermissionDeniedError" ||
    name === "SecurityError"
  ) {
    return "permission";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "device";
  }
  if (
    name === "NotReadableError" ||
    name === "TrackStartError" ||
    name === "AbortError"
  ) {
    return "busy";
  }
  return "generic";
}

function titleKey(reason: MicHelpReason): string {
  switch (reason) {
    case "permission":
      return "chat.speech.micHelpPermissionTitle";
    case "device":
      return "chat.speech.micHelpDeviceTitle";
    case "busy":
      return "chat.speech.micHelpBusyTitle";
    case "empty":
      return "chat.speech.micHelpEmptyTitle";
    default:
      return "chat.speech.micHelpTitle";
  }
}

/** Popup that guides the user to check local mic / OS / browser settings. */
export function showMicrophoneHelpModal(
  t: TFunction,
  reason: MicHelpReason = "generic",
): void {
  const steps = [
    t("chat.speech.micHelpStepBrowser"),
    t("chat.speech.micHelpStepOs"),
    t("chat.speech.micHelpStepDevice"),
    t("chat.speech.micHelpStepVolume"),
  ];

  Modal.warning({
    title: t(titleKey(reason)),
    width: 520,
    okText: t("chat.speech.micHelpOk"),
    content: (
      <div>
        <p style={{ marginBottom: 12 }}>
          {reason === "empty"
            ? t("chat.speech.micHelpEmptyHint")
            : t("chat.speech.micHelpIntro")}
        </p>
        <ol style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7 }}>
          {steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </div>
    ),
  });
}
