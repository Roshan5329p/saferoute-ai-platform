import { Bike, Car, LogOut, Menu, Shield, Truck, User as UserIcon, X } from 'lucide-react';
import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import type { VehicleCategory } from '../types/api';

const VEHICLES: Array<{ id: VehicleCategory; label: string; Icon: typeof Bike }> = [
  { id: 'two_wheeler', label: 'Two-Wheeler', Icon: Bike },
  { id: 'car', label: 'Car', Icon: Car },
  { id: 'heavy_vehicle', label: 'Heavy', Icon: Truck },
];

export function Navbar() {
  const { user, logout, vehicle, setVehicle, isOnline, backendStatus } = useApp();
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();

  const navLinks = [
    { to: '/dashboard', label: 'Risk Map' },
    { to: '/routes', label: 'Route Planner' },
    { to: '/reports', label: 'Hazards' },
    { to: '/analytics', label: 'Analytics' },
  ];

  const isAdmin = user?.role === 'admin' || user?.role === 'authority';

  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-[#102F36] text-[#F4F3E9]">
      <div className="mx-auto flex h-16 max-w-[1600px] items-center justify-between gap-4 px-4 lg:px-6">
        <div className="flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2.5 font-semibold tracking-tight">
            <img src="/icons/icon.svg" alt="SafeRoute AI" className="h-8 w-8 rounded-lg" />
            <div className="leading-none">
              <span className="font-[Space_Grotesk] text-lg font-bold text-[#F4F3E9]">SafeRoute</span>
              <span className="ml-1 rounded bg-[#E6FF58] px-1.5 py-0.5 font-[JetBrains_Mono] text-[10px] font-bold text-[#102F36]">
                AI
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {navLinks.map((l) => (
              <NavLink
                key={l.to}
                to={l.to}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    isActive
                      ? 'bg-white/12 text-[#E6FF58]'
                      : 'text-[#D8EFF0] hover:bg-white/8 hover:text-white'
                  }`
                }
              >
                {l.label}
              </NavLink>
            ))}
            {isAdmin && (
              <NavLink
                to="/admin"
                className={({ isActive }) =>
                  `inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    isActive
                      ? 'bg-[#C99BFA]/20 text-[#C99BFA]'
                      : 'text-[#C99BFA] hover:bg-white/8'
                  }`
                }
              >
                <Shield className="h-3.5 w-3.5" />
                Authority
              </NavLink>
            )}
          </nav>
        </div>

        <div className="hidden items-center gap-3 md:flex">
          {/* Vehicle Selector */}
          <div className="flex items-center rounded-xl bg-black/25 p-1">
            {VEHICLES.map(({ id, label, Icon }) => (
              <button
                key={id}
                onClick={() => setVehicle(id)}
                title={`Switch vehicle profile to ${label}`}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                  vehicle === id
                    ? 'bg-[#E6FF58] text-[#102F36] shadow-sm'
                    : 'text-[#D8EFF0] hover:text-white'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{label}</span>
              </button>
            ))}
          </div>

          {/* Connection status pill */}
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium ${
              !isOnline
                ? 'bg-slate-700 text-slate-200'
                : backendStatus === 'connected'
                  ? 'bg-emerald-950/70 text-emerald-300 border border-emerald-700/50'
                  : 'bg-amber-950/70 text-amber-200 border border-amber-700/50'
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                !isOnline ? 'bg-slate-400' : backendStatus === 'connected' ? 'bg-emerald-400' : 'bg-amber-400'
              }`}
            />
            {!isOnline ? 'Offline' : backendStatus === 'connected' ? 'API Live' : 'Cached'}
          </span>

          {user ? (
            <div className="flex items-center gap-2">
              <Link
                to="/profile"
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 px-3 py-1.5 text-xs font-medium text-[#D8EFF0] hover:bg-white/10"
              >
                <UserIcon className="h-3.5 w-3.5" />
                <span className="max-w-[120px] truncate">{user.full_name.split(' ')[0]}</span>
              </Link>
              <button
                onClick={() => {
                  logout();
                  navigate('/');
                }}
                className="rounded-lg p-1.5 text-[#D8EFF0] hover:bg-white/10 hover:text-white"
                title="Sign out"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <Link
              to="/login"
              className="rounded-lg bg-[#E6FF58] px-3.5 py-1.5 text-xs font-bold text-[#102F36] hover:brightness-95"
            >
              Sign In
            </Link>
          )}
        </div>

        <button className="rounded-lg p-2 md:hidden" onClick={() => setOpen((o) => !o)} aria-label="Menu">
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <div className="border-t border-white/10 bg-[#102F36] px-4 pb-4 pt-2 md:hidden">
          <div className="flex flex-col gap-1">
            {navLinks.map((l) => (
              <NavLink
                key={l.to}
                to={l.to}
                onClick={() => setOpen(false)}
                className="rounded-lg px-3 py-2 text-sm text-[#D8EFF0] hover:bg-white/10"
              >
                {l.label}
              </NavLink>
            ))}
            {isAdmin && (
              <NavLink
                to="/admin"
                onClick={() => setOpen(false)}
                className="rounded-lg px-3 py-2 text-sm text-[#C99BFA] hover:bg-white/10"
              >
                Authority Dashboard
              </NavLink>
            )}
            <Link
              to={user ? '/profile' : '/login'}
              onClick={() => setOpen(false)}
              className="mt-2 rounded-lg bg-[#E6FF58] px-3 py-2 text-center text-sm font-bold text-[#102F36]"
            >
              {user ? `Profile (${user.full_name.split(' ')[0]})` : 'Sign In'}
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
