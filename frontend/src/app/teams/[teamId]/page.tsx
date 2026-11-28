import TeamApp from "@/components/team-app";

interface TeamPageProps {
  params: Promise<{
    teamId: string;
  }>;
}

export default async function TeamPage({ params }: TeamPageProps) {
  const { teamId } = await params;

  return <TeamApp initialTeamId={teamId} />;
}
