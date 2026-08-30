interface ErrorBannerProps {
  message: string;
}

export function ErrorBanner({ message }: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="rounded-2xl border border-red-300 bg-red-50 p-4 shadow-sm animate-slide-in"
    >
      <span className="font-semibold text-red-700">Error: </span>
      <span className="text-red-800">{message}</span>
    </div>
  );
}