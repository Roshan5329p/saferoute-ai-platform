import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import type { VehicleCategory } from '../types/api';

export function LoginPage() {
  const { login } = useApp();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const u = await login(email, password);
      navigate(u.role === 'admin' || u.role === 'authority' ? '/admin' : '/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-md flex-col justify-center px-4 py-12">
      <div className="rounded-3xl border border-[#102F36]/10 bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-bold">Sign in to SafeRoute AI</h1>
        <p className="mt-1 text-sm text-[#102F36]/70">Access reporting, saved vehicles, offline sync, and authority tools.</p>

        {error && (
          <div className="mt-4 rounded-xl border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800">{error}</div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="text-xs font-semibold">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3.5 py-2.5 text-sm outline-none focus:border-[#102F36]"
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label className="text-xs font-semibold">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3.5 py-2.5 text-sm outline-none focus:border-[#102F36]"
              placeholder="••••••••"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-[#102F36] py-2.5 text-sm font-bold text-[#E6FF58] transition hover:opacity-95 disabled:opacity-60"
          >
            {busy ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        {/* Demo quick-fill helper */}
        <div className="mt-6 rounded-2xl bg-[#D8EFF0]/60 p-4 text-xs">
          <div className="font-bold text-[#102F36]">Hackathon Demo Accounts</div>
          <div className="mt-2 flex flex-col gap-1.5">
            <button
              type="button"
              onClick={() => {
                setEmail('user@saferoute.ai');
                setPassword('SafeRouteUser123!');
              }}
              className="rounded-lg bg-white px-2.5 py-1.5 text-left font-[JetBrains_Mono] hover:bg-[#E6FF58]/40"
            >
              Rider: user@saferoute.ai
            </button>
            <button
              type="button"
              onClick={() => {
                setEmail('admin@saferoute.ai');
                setPassword('SafeRouteAdmin123!');
              }}
              className="rounded-lg bg-white px-2.5 py-1.5 text-left font-[JetBrains_Mono] hover:bg-[#C99BFA]/30"
            >
              Authority: admin@saferoute.ai
            </button>
          </div>
        </div>

        <p className="mt-5 text-center text-xs text-[#102F36]/70">
          New to SafeRoute AI?{' '}
          <Link to="/register" className="font-semibold text-[#102F36] underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const { register } = useApp();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [defaultVehicle, setDefaultVehicle] = useState<VehicleCategory>('two_wheeler');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await register(email, password, fullName, defaultVehicle);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-md flex-col justify-center px-4 py-12">
      <div className="rounded-3xl border border-[#102F36]/10 bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-bold">Create your account</h1>
        <p className="mt-1 text-sm text-[#102F36]/70">Save vehicles, report hazards safely, and track journeys.</p>

        {error && (
          <div className="mt-4 rounded-xl border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800">{error}</div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="text-xs font-semibold">Full Name</label>
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3.5 py-2.5 text-sm outline-none focus:border-[#102F36]"
            />
          </div>
          <div>
            <label className="text-xs font-semibold">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3.5 py-2.5 text-sm outline-none focus:border-[#102F36]"
            />
          </div>
          <div>
            <label className="text-xs font-semibold">Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3.5 py-2.5 text-sm outline-none focus:border-[#102F36]"
            />
          </div>
          <div>
            <label className="text-xs font-semibold">Primary Vehicle</label>
            <select
              value={defaultVehicle}
              onChange={(e) => setDefaultVehicle(e.target.value as VehicleCategory)}
              className="mt-1 w-full rounded-xl border border-[#102F36]/20 bg-white px-3.5 py-2.5 text-sm"
            >
              <option value="two_wheeler">Two-Wheeler</option>
              <option value="car">Car</option>
              <option value="heavy_vehicle">Heavy Vehicle (Bus / Truck)</option>
            </select>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-[#102F36] py-2.5 text-sm font-bold text-[#E6FF58] transition hover:opacity-95 disabled:opacity-60"
          >
            {busy ? 'Creating account...' : 'Register'}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-[#102F36]/70">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-[#102F36] underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
