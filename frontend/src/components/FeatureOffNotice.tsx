export default function FeatureOffNotice({ message, flag = "dashboard" }: { message: string; flag?: string }) {
  return (
    <p className="notice" role="status">
      {message}. Turn it on for a run with <code>ROBOFORGE_FLAGS={flag} docker compose up -d</code>.
    </p>
  );
}
