import HealthStatus from "@/components/HealthStatus";

export default function Home() {
  return (
    <main>
      <h1>RoboForge</h1>
      <p className="muted">Logs + results hub for gurdy2, gurdy3, gurdy4, humanoid, humanoid2. Stage S0: skeleton only.</p>
      <HealthStatus />
    </main>
  );
}
