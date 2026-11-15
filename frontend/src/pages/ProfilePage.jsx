import React, { useState } from 'react';
import { useProjectStore } from '../store/useProjectStore';
import { User, Mail, Shield, KeyRound, Edit3, CheckCircle2, AlertCircle, Save, X, Activity, Server, Clock } from 'lucide-react';

export default function ProfilePage() {
  const { currentUser, updateProfile } = useProjectStore();

  const [isEditing, setIsEditing] = useState(false);
  const [fullName, setFullName] = useState(currentUser?.fullName || '');
  const [email, setEmail] = useState(currentUser?.email || '');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [successMsg, setSuccessMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const handleSave = async (e) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg('');
    setSuccessMsg('');

    const res = await updateProfile({
      fullName: fullName.trim(),
      email: email.trim(),
      password: password || undefined,
    });

    if (res.success) {
      setSuccessMsg('Operator profile successfully updated.');
      setIsEditing(false);
      setPassword('');
    } else {
      setErrorMsg(res.error || 'Failed to update profile.');
    }
    setLoading(false);
  };

  const handleCancel = () => {
    setIsEditing(false);
    setFullName(currentUser?.fullName || '');
    setEmail(currentUser?.email || '');
    setPassword('');
    setErrorMsg('');
  };

  return (
    <div className="space-y-8 max-w-5xl mx-auto">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-brand-dark-border/40">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <span className="px-2.5 py-0.5 rounded-full bg-primary/10 border border-primary/25 text-primary text-[11px] font-mono font-semibold uppercase tracking-wider">
              Operator Settings // Profile
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-brand-dark-surface border border-brand-dark-border text-xs text-zinc-300 font-mono">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
              Session Authenticated
            </span>
          </div>
          <h1 className="text-3xl font-display font-bold text-white tracking-tight">
            Operator Profile &amp; Credentials
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Manage your authenticated workspace identity, cluster operator credentials, and zero-trust permissions.
          </p>
        </div>

        {!isEditing && (
          <button
            onClick={() => setIsEditing(true)}
            className="btn-genesis-primary px-5 py-2.5 text-xs font-bold inline-flex items-center gap-2 self-start sm:self-auto cursor-pointer"
          >
            <Edit3 className="w-4 h-4 text-white" />
            <span>Edit Details</span>
          </button>
        )}
      </div>

      {/* Alerts */}
      {successMsg && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-sm flex items-center gap-3">
          <CheckCircle2 className="w-5 h-5 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-sm flex items-center gap-3">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Main Profile Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Operator Identity Card */}
        <div className="lg:col-span-1 bg-brand-dark-surface p-6 rounded-2xl border border-brand-dark-border shadow-lg flex flex-col items-center text-center">
          <div className="w-20 h-20 rounded-2xl bg-gradient-to-tr from-primary via-primary-container to-secondary-container p-0.5 shadow-lg mb-4">
            <div className="w-full h-full rounded-[14px] bg-brand-dark-bg flex items-center justify-center font-display font-black text-2xl text-white">
              {(currentUser?.fullName || currentUser?.username || 'OP').slice(0, 2).toUpperCase()}
            </div>
          </div>

          <h2 className="text-lg font-display font-bold text-white">
            {currentUser?.fullName || 'Authorized Operator'}
          </h2>
          <span className="text-xs font-mono text-primary font-semibold mt-0.5">
            @{currentUser?.username || 'operator'}
          </span>

          <div className="mt-4 pt-4 border-t border-brand-dark-border/40 w-full space-y-2.5 text-left text-xs font-mono">
            <div className="flex items-center justify-between text-zinc-400">
              <span>Security Clearance:</span>
              <span className="text-emerald-400 font-semibold flex items-center gap-1">
                <Shield className="w-3.5 h-3.5" /> Level 4 (Full Ops)
              </span>
            </div>
            <div className="flex items-center justify-between text-zinc-400">
              <span>Workspace Role:</span>
              <span className="text-zinc-200 font-medium">Principal Engineer</span>
            </div>
            <div className="flex items-center justify-between text-zinc-400">
              <span>Cluster Node:</span>
              <span className="text-zinc-200 font-medium">us-east-4 #1420</span>
            </div>
          </div>
        </div>

        {/* Right Column: Profile Details or Edit Form */}
        <div className="lg:col-span-2 bg-brand-dark-surface p-6 sm:p-8 rounded-2xl border border-brand-dark-border shadow-lg">
          {!isEditing ? (
            <div className="space-y-6">
              <div className="flex items-center justify-between pb-3 border-b border-brand-dark-border/30">
                <h3 className="text-base font-display font-bold text-white flex items-center gap-2">
                  <User className="w-4 h-4 text-primary" />
                  <span>Personal &amp; Access Information</span>
                </h3>
                <span className="text-xs text-zinc-400 font-mono">Read-Only View</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                <div className="p-4 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40">
                  <span className="text-xs text-zinc-400 font-mono uppercase block mb-1">Full Legal Name</span>
                  <p className="text-sm font-semibold text-white">
                    {currentUser?.fullName || 'Not specified'}
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40">
                  <span className="text-xs text-zinc-400 font-mono uppercase block mb-1">System Username</span>
                  <p className="text-sm font-mono font-semibold text-zinc-200">
                    {currentUser?.username || '-'}
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40 sm:col-span-2">
                  <span className="text-xs text-zinc-400 font-mono uppercase block mb-1">Authenticated Email</span>
                  <p className="text-sm font-semibold text-white flex items-center gap-2">
                    <Mail className="w-4 h-4 text-primary" />
                    <span>{currentUser?.email || '-'}</span>
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40 sm:col-span-2">
                  <span className="text-xs text-zinc-400 font-mono uppercase block mb-1">Password &amp; Credentials</span>
                  <p className="text-sm font-mono text-zinc-300 flex items-center justify-between">
                    <span>••••••••••••••••</span>
                    <span className="text-xs text-emerald-400 font-sans font-semibold">Bcrypt Hashed</span>
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSave} className="space-y-6">
              <div className="flex items-center justify-between pb-3 border-b border-brand-dark-border/30">
                <h3 className="text-base font-display font-bold text-white flex items-center gap-2">
                  <Edit3 className="w-4 h-4 text-primary" />
                  <span>Update Profile Details</span>
                </h3>
                <span className="text-xs text-primary font-mono font-semibold">Editing Active</span>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-mono uppercase tracking-wider text-zinc-300 font-semibold mb-1.5">
                    Full Name
                  </label>
                  <div className="relative">
                    <User className="absolute left-3.5 top-3 w-4 h-4 text-zinc-400" />
                    <input
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-brand-dark-surface border border-brand-dark-border text-sm text-white focus:outline-none focus:border-primary"
                      placeholder="e.g. Dr. Jane Doe"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-mono uppercase tracking-wider text-zinc-300 font-semibold mb-1.5">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail className="absolute left-3.5 top-3 w-4 h-4 text-zinc-400" />
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-brand-dark-surface border border-brand-dark-border text-sm text-white focus:outline-none focus:border-primary"
                      placeholder="e.g. jane@enterprise.org"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-mono uppercase tracking-wider text-zinc-300 font-semibold mb-1.5">
                    Change Password (Optional)
                  </label>
                  <div className="relative">
                    <KeyRound className="absolute left-3.5 top-3 w-4 h-4 text-zinc-400" />
                    <input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-brand-dark-surface border border-brand-dark-border text-sm text-white focus:outline-none focus:border-primary"
                      placeholder="Leave blank to keep existing password"
                      minLength={8}
                    />
                  </div>
                  <p className="text-[11px] text-zinc-400 mt-1 font-mono">
                    Must be at least 8 characters if changing.
                  </p>
                </div>
              </div>

              {/* Actions row */}
              <div className="flex items-center justify-end gap-3 pt-4 border-t border-brand-dark-border/30">
                <button
                  type="button"
                  onClick={handleCancel}
                  className="btn-genesis-secondary px-4 py-2 text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                  <span>Cancel</span>
                </button>

                <button
                  type="submit"
                  disabled={loading}
                  className="btn-genesis-primary px-5 py-2 text-xs font-bold inline-flex items-center gap-2 cursor-pointer disabled:opacity-60"
                >
                  <Save className="w-3.5 h-3.5 text-white" />
                  <span>{loading ? 'Saving...' : 'Save Changes'}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </div>

      {/* Cluster Telemetry & Active Security Sessions */}
      <div className="bg-brand-dark-surface p-6 rounded-2xl border border-brand-dark-border shadow-lg">
        <div className="flex items-center justify-between pb-4 border-b border-brand-dark-border/30">
          <h3 className="text-base font-display font-bold text-white flex items-center gap-2">
            <Server className="w-4 h-4 text-primary" />
            <span>Active Session Telemetry</span>
          </h3>
          <span className="font-code-sm text-code-sm text-secondary font-semibold">TLS 1.3 // Zero-Trust</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-4 text-xs font-mono">
          <div className="p-3.5 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40">
            <div className="flex items-center gap-2 text-zinc-400 mb-1">
              <Clock className="w-3.5 h-3.5 text-primary" />
              <span>Session Duration</span>
            </div>
            <p className="font-semibold text-zinc-200">14-Day Persistent Token</p>
          </div>

          <div className="p-3.5 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40">
            <div className="flex items-center gap-2 text-zinc-400 mb-1">
              <Activity className="w-3.5 h-3.5 text-secondary" />
              <span>Authentication Gate</span>
            </div>
            <p className="font-semibold text-zinc-200">HttpOnly Signed Cookies</p>
          </div>

          <div className="p-3.5 rounded-xl bg-brand-dark-card/60 border border-brand-dark-border/40">
            <div className="flex items-center gap-2 text-zinc-400 mb-1">
              <Shield className="w-3.5 h-3.5 text-emerald-400" />
              <span>Malware &amp; Isolation</span>
            </div>
            <p className="font-semibold text-emerald-400">Quarantine Enforced</p>
          </div>
        </div>
      </div>
    </div>
  );
}
