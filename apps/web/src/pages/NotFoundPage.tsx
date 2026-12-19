import { Link } from 'react-router-dom';

export default function NotFoundPage() {
  return (
    <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-lg flex-col items-center justify-center px-4 text-center">
      <div className="rounded-full bg-[#D8EFF0] px-4 py-1 font-[JetBrains_Mono] text-xs font-bold text-[#102F36]">
        404
      </div>
      <h1 className="mt-4 text-3xl font-bold">Page not found</h1>
      <p className="mt-2 text-sm text-[#102F36]/70">
        This SafeRoute AI route doesn’t exist. Return to the interactive road-risk map or home page.
      </p>
      <div className="mt-6 flex gap-3">
        <Link to="/" className="rounded-xl bg-[#102F36] px-5 py-2.5 text-sm font-bold text-[#E6FF58]">
          Home
        </Link>
        <Link to="/dashboard" className="rounded-xl border border-[#102F36]/20 bg-white px-5 py-2.5 text-sm font-semibold">
          Open Risk Map
        </Link>
      </div>
    </div>
  );
}
