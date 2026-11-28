import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";

export function OverviewPage() {
  return (
    <div>
      <PageHeader
        title="Overview"
        description="Project summary, language distribution, structure, and key metrics for the open repository."
      />
      <EmptyState
        title="No repository indexed"
        description="Open a repository to see its overview. No sample data is shown."
      />
    </div>
  );
}
