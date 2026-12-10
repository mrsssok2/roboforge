export default function FeatureOffNotice({ message }: { message: string }) {
  return (
    <p className="notice" role="status">
      {message}. Turn it on for a run with <code>ROBOFORGE_FLAGS=dashboard docker compose up -d</code>.
    </p>
  );
}
