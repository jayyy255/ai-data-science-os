import React, { useState } from 'react';
import { useProjectStore } from '../store/useProjectStore';
import {
  User, Mail, Shield, KeyRound, Edit3, CheckCircle2,
  AlertCircle, Save, X, Activity, Server, Clock, Lock
} from 'lucide-react';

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
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-[var(--border)]">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <span className="px-2.5 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--muted)] text-[13px] font-semibold">
              Operator Settings // Profile
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded bg-[var(--surface)] border border-[var(--border)] text-xs text-[var(--ink-secondary)] font-mono">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
              Signed in
            </span>
          </div>
          <h1 className="text-3xl font-display font-bold text-[var(--ink)] tracking-tight">
            Profile
          </h1>
          <p className="text-sm text-[var(--ink-secondary)] mt-1 font-normal">
            Your account details and sign-in settings.
          </p>
        </div>

        {!isEditing && (
          <button
            onClick={() => setIsEditing(true)}
            className="btn-taste-primary text-xs font-semibold h-10 px-5 inline-flex items-center gap-2 cursor-pointer self-start sm:self-auto"
          >
            <Edit3 className="w-4 h-4" />
            <span>Edit Details</span>
          </button>
        )}
      </div>

      {/* Alerts */}
      {successMsg && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-mono flex items-center gap-3">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-400 text-xs font-mono flex items-center gap-3">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Main Profile Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Operator Identity Card */}
        <div className="lg:col-span-1 taste-card p-6 flex flex-col items-center text-center">
          <div className="w-20 h-20 rounded-2xl bg-[var(--surface-subtle)] border border-[var(--border)] flex items-center justify-center font-display font-black text-2xl text-[var(--ink)] shadow-md mb-4">
            {(currentUser?.fullName || currentUser?.username || 'OP').slice(0, 2).toUpperCase()}
          </div>

          <h2 className="text-lg font-display font-bold text-[var(--ink)]">
            {currentUser?.fullName || 'Authorized Operator'}
          </h2>
          <span className="text-xs font-mono text-[var(--muted)] mt-0.5">
            @{currentUser?.username || 'operator'}
          </span>

          <div className="mt-6 pt-5 border-t border-[var(--border)] w-full space-y-3 text-left text-xs font-mono">
            <div className="flex items-center justify-between text-[var(--muted)]">
              <span>Security Clearance:</span>
              <span className="text-emerald-400 font-semibold flex items-center gap-1">
                <Shield className="w-3.5 h-3.5" /> Level 4 (Full Ops)
              </span>
            </div>
            <div className="flex items-center justify-between text-[var(--muted)]">
              <span>Workspace Role:</span>
              <span className="text-[var(--ink-secondary)] font-medium">Principal Engineer</span>
            </div>
            <div className="flex items-center justify-between text-[var(--muted)]">
              <span>Cluster Node:</span>
              <span className="text-[var(--ink-secondary)] font-medium">us-east-4 #1420</span>
            </div>
          </div>
        </div>

        {/* Right Column: Profile Details or Edit Form */}
        <div className="lg:col-span-2 taste-card p-6 sm:p-8">
          {!isEditing ? (
            <div className="space-y-6">
              <div className="flex items-center justify-between pb-3 border-b border-[var(--border)]">
                <h3 className="text-base font-display font-bold text-[var(--ink)] flex items-center gap-2">
                  <User className="w-4 h-4 text-[var(--accent)]" />
                  <span>Personal &amp; Access Information</span>
                </h3>
                <span className="text-xs text-[var(--muted)] font-mono">Read-Only View</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                <div className="p-4 rounded-xl bg-[var(--surface-subtle)] border border-[var(--border)]">
                  <span className="text-[13px] text-[var(--muted)] block mb-1">Full Legal Name</span>
                  <p className="text-sm font-semibold text-[var(--ink)]">
                    {currentUser?.fullName || 'Not specified'}
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-[var(--surface-subtle)] border border-[var(--border)]">
                  <span className="text-[13px] text-[var(--muted)] block mb-1">System Username</span>
                  <p className="text-sm font-mono font-semibold text-[var(--ink-secondary)]">
                    {currentUser?.username || '-'}
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-[var(--surface-subtle)] border border-[var(--border)] sm:col-span-2">
                  <span className="text-[13px] text-[var(--muted)] block mb-1">Authenticated Email</span>
                  <p className="text-sm font-semibold text-[var(--ink)] flex items-center gap-2">
                    <Mail className="w-4 h-4 text-[var(--accent)]" />
                    <span>{currentUser?.email || '-'}</span>
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-[var(--surface-subtle)] border border-[var(--border)] sm:col-span-2">
                  <span className="text-[13px] text-[var(--muted)] block mb-1">Password &amp; Credentials</span>
                  <p className="text-sm font-mono text-[var(--muted)] flex items-center justify-between">
                    <span>••••••••••••••••</span>
                    <span className="text-xs text-emerald-400 font-sans font-semibold">Bcrypt Hashed</span>
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSave} className="space-y-6">
              <div className="flex items-center justify-between pb-3 border-b border-[var(--border)]">
                <h3 className="text-base font-display font-bold text-[var(--ink)] flex items-center gap-2">
                  <Edit3 className="w-4 h-4 text-[var(--accent)]" />
                  <span>Update Profile Details</span>
                </h3>
                <span className="text-xs text-[var(--accent)] font-mono font-semibold">Editing Active</span>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="block text-[13px] text-[var(--muted)] font-semibold mb-1.5">
                    Full Name
                  </label>
                  <div className="relative">
                    <User className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                    <input
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface-subtle)] border border-[var(--border)] text-sm text-[var(--ink)] focus:outline-none"
                      placeholder="e.g. Dr. Jane Doe"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-[13px] text-[var(--muted)] font-semibold mb-1.5">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface-subtle)] border border-[var(--border)] text-sm text-[var(--ink)] focus:outline-none"
                      placeholder="e.g. jane@enterprise.org"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-[13px] text-[var(--muted)] font-semibold mb-1.5">
                    Change Password (Optional)
                  </label>
                  <div className="relative">
                    <KeyRound className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                    <input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface-subtle)] border border-[var(--border)] text-sm text-[var(--ink)] font-mono focus:outline-none"
                      placeholder="Leave blank to keep existing password"
                      minLength={8}
                    />
                  </div>
                  <p className="text-[11px] text-[var(--muted)] mt-1 font-mono">
                    Must be at least 8 characters if changing.
                  </p>
                </div>
              </div>

              {/* Actions row */}
              <div className="flex items-center justify-end gap-3 pt-4 border-t border-[var(--border)]">
                <button
                  type="button"
                  onClick={handleCancel}
                  className="btn-taste-secondary px-4 py-2 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer h-9"
                >
                  <X className="w-3.5 h-3.5" />
                  <span>Cancel</span>
                </button>

                <button
                  type="submit"
                  disabled={loading}
                  className="btn-taste-primary px-5 py-2 text-xs font-semibold inline-flex items-center gap-2 cursor-pointer disabled:opacity-60 h-9"
                >
                  <Save className="w-3.5 h-3.5" />
                  <span>{loading ? 'Saving...' : 'Save Changes'}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
