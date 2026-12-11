import { create } from "zustand";
import { settingsApi } from "../api/modules/language";

interface UploadLimitStore {
  /** Max upload size in MB, or null if unlimited */
  uploadMaxSizeMb: number | null;
  /** Max attachments per message */
  uploadMaxFiles: number;
  fetch: () => Promise<void>;
}

export const useUploadLimitStore = create<UploadLimitStore>((set) => ({
  uploadMaxSizeMb: 100,
  uploadMaxFiles: 10,
  fetch: async () => {
    try {
      const { upload_max_size_mb, upload_max_files } =
        await settingsApi.getUploadLimit();
      set({
        uploadMaxSizeMb: upload_max_size_mb,
        uploadMaxFiles:
          typeof upload_max_files === "number" && upload_max_files > 0
            ? upload_max_files
            : 10,
      });
    } catch {
      // Keep product defaults on failure
    }
  },
}));
