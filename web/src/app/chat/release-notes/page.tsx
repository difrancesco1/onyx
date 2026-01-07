import ReleaseNotesPage from "@/refresh-pages/ReleaseNotesPage";
import * as AppLayouts from "@/layouts/app-layouts";

export default async function Page() {
  return (
    <AppLayouts.Root>
      <ReleaseNotesPage />
    </AppLayouts.Root>
  );
}
